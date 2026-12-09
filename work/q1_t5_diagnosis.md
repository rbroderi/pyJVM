<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Q1 T5a: `threading_imports` race, diagnosis (and the T5b fix)

Measured 2026-12-09 on slot A (`q1-t5`, cut from `followups` at `0e30d7e`), WSL clone `~/pyjvm-n5-A` and Windows worktree
`E:\pyjvm-work\wt-n5-A`. Reproducers, runner and raw per-run output: `E:\pyjvm-work\q1\t5\` (`race_plain.py`,
`race_wide.py`, `race_list.py`, `race_runner.py`, `out/<config>/`). Every run is a fresh JVM (one compile, then one
`java` process per run, the conformance runner's flags), timeout 300 s (later runs 3x the first, at least 30 s), under
the shared run lock. No run hung.

## Rates before the fix

| config | failures / runs | failure |
|---|---|---|
| `race_plain.py` (the case's 8 threads), Linux 3.13 | 0 / 100 | none |
| `race_wide.py` (32 threads, Barrier, 26 modules), Linux 3.13 | 92 / 100 | 120 x `KeyError('')` |
| `race_wide.py`, Linux 3.14 | 37 / 50 | 34+ x `KeyError('')` |
| `race_wide.py`, Linux 3.15 | 8 / 50 | 8 x `KeyError('')` |
| `race_wide.py`, Windows 3.13 | 24 / 50 | 28 x `KeyError('')` |
| `race_list.py` (the new stress program, below), Linux 3.13 | 5 / 5 | about 1800 `KeyError('')` per run |

The wide reproducer fails on every lane and both OSes, so the race is not 3.13- or Linux-only: the plain case is just too
small to hit it often. The taskset/64-thread and `6bb9378` fallbacks of step 3 were not needed.

## The one distinct failure

Python traceback (all lanes, both OSes; 3.15 line numbers differ above `acquire`):

```
  File "<frozen importlib._bootstrap>", line 1366, in _find_and_load
  File "<frozen importlib._bootstrap>", line 418, in __enter__
  File "<frozen importlib._bootstrap>", line 345, in acquire
  File "<frozen importlib._bootstrap>", line 293, in has_deadlock
  File "<frozen importlib._bootstrap>", line 218, in _has_deadlocked
KeyError: ''
```

Line 218 (3.13) is `edges = [lock.owner for lock in candidate_blocking_on]`, where `candidate_blocking_on` is
`_blocking_on[tid]`: the `_List` of module locks *another* thread is waiting on. That thread's
`_BlockingOnManager.__exit__` runs `self.blocked_on.remove(self.lock)` at the same time.

Java stack (`PYJVM_FOREIGN_TRACE=1`, `out/trace313/`, 23 of 23 `NoSuchElementException` lifts in 10 runs end here):

```
pyjvm: foreign exception java.util.NoSuchElementException on thread Thread-32
java.util.NoSuchElementException
	at pyjvm315.runtime.PyListIterator.next(PyListIterator.java:34)
	at pyjvm315.runtime.PyRuntime.iterNext(PyRuntime.java:2067)
	at ... (the inlined comprehension in _has_deadlocked) ... PyRuntime.withEnter ... ImportSupport.doImport(ImportSupport.java:277)
```

**Cause: C3 (with C2's container underneath).** A compiled loop calls `iterHasNext` then `iterNext`. In the old
`PyListIterator`, `hasNext` checked `at < size()` and `next` checked again under the list's monitor and threw
`NoSuchElementException` when the list had shrunk in between. The shared object is the other thread's `_blocking_on` list;
the two racing operations are this thread's `list_iterator` has-next/next pair and the other thread's `list.remove`
(`ListMethods.call`, under the same list monitor). The exception left the loop, was lifted to `KeyError` with Java's empty
message at the function boundary (`PyFunction.invokeStatic`), and is why no frame of the list code appears. CPython's
`listiter_next` checks the index and fetches in one step, so there the loop just ends.

The trace switch as planned (in `ExceptionGroupSupport.instanceForForeign` only) printed nothing: the exception is
lifted to a `PyException` at the first function boundary (`PyFunction` lines 143/187, `PyGenerator`, `liftForeign`)
before any `except` sees it. The switch therefore lives in `PyRuntime.exceptionValue`, which every lift site and
`instanceForForeign` call (one line; the helper and the flag are in `ExceptionGroupSupport`).

## Fix (T5b) and rates after

`PyListIterator.hasNext`, once a second thread exists (`SyncSupport.MT`), takes the element it reports for the calling
thread (a per-thread claim) and that thread's `next` returns it, so the pair is atomic; all iterator state is touched only
under the list's monitor (the one `ListMethods` takes, so there is one lock and no lock order). Threads sharing one
iterator therefore get every element exactly once and a clean loop end (review round 1: the first version kept one
unsynchronised claim slot and lost, duplicated and invented elements on a shared iterator,
`E:\pyjvm-work\q1\t5r\shared_iter.py`). The single-thread path is unchanged. Cost: a tight loop over a list after a
thread has started is about 15-30% slower than at the base (`perf_iter.py`, Windows 3.13: MT loop 28.4 -> 33.9 ms,
MT comprehension 15.1 -> 19.6 ms per million elements; single-thread unchanged).

The rates below are from the first version of the fix; round 1's reruns are in the next table.

| config | before | after |
|---|---|---|
| `race_wide.py`, Linux 3.13 | 92 / 100 | 0 / 100 |
| `threading_imports` case, Linux 3.13 | (0 / 100 as `race_plain`) | 0 / 100 |
| `threading_imports_wide` case, Linux 3.13 | n/a | 0 / 100 |
| `race_wide.py` / `threading_imports` / `threading_imports_wide`, Linux 3.14 | 37 / 50 | 0 / 30, 0 / 30, 0 / 30 |
| same, Linux 3.15 | 8 / 50 | 0 / 30, 0 / 30, 0 / 30 |
| same, Windows 3.13 | 24 / 50 | 0 / 30, 0 / 30, 0 / 30 |
| `race_list.py`, Linux 3.13 | 5 / 5 | 0 / 20 |

Round 1 (per-thread claims under the list's monitor), failures / runs:

| config | base `0e30d7e` | first fix | round 1 |
|---|---|---|---|
| `shared_iter.py` (8 threads, one iterator, 5 rounds), Windows 3.13 | 5 / 5 (end-of-loop `KeyError('')`) | 5 / 5 (lost, duplicated, `None`) | 0 / 5 |
| `shared_iter.py`, Linux 3.13 | not run | not run | 0 / 5 |
| `threading_imports` / `threading_imports_wide`, Linux 3.13 | | 0 / 100, 0 / 100 | 0 / 100, 0 / 100 |
| same, Linux 3.14, Linux 3.15, Windows 3.13 | | 0 / 30 each | 0 / 30 each |
| `mut_iter.py` (single thread, before and after a thread started), Windows 3.13 | | | output equals CPython's |

## Other suspect sites (not changed)

- `PyByteArray.iterator()`: the same split (`hasNext` unlocked, `next` throws when the bytearray shrank meanwhile).
- `PySetIterator.next0`: after a same-size mutation it re-walks the live set and can throw `NoSuchElementException`
  when the set is shorter than `position`.
- `PyLazyIterator` (map, zip, enumerate, filter, array and deque iterators) shared by two threads pulling one iterator:
  its buffered element is per iterator, so at the end one thread's `next` can find nothing after the other took the
  buffer (a loud `KeyError('')`, as at the base).
- `WeakrefDelivery.deliver` catches only `PyException` and `StackOverflowError` from a callback; a foreign Java exception
  from a weakref callback would escape into the unrelated function entry that polled.
- Seen once (3.15, `out/wide315/run013.err`, only on the failure path): `traceback.format_exc` lazily imported
  `_colorize`, whose `dataclasses` use found `typing` in `sys.modules` partially initialised
  (`AttributeError: ... 'typing' has no attribute 'ClassVar'`). `dataclasses._is_classvar` reads `sys.modules` without the
  module lock, so CPython can likely hit this too; not reproduced after the fix (0 / 90 wide runs on 3.15).
