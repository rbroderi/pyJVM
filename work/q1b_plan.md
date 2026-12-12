<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Q1b plan: Q1 items 5, 6, 7 (branch `followups`)

Planner output, 2026-12-10. Base: `followups` `8b39fa8` (same sources as main `3cd1879`). Source of the items: `work/queue.md`,
section Q1, items 5-7; `work/q1_t5_diagnosis.md`; the last `HANDOFF.md` entries (Q1 T2-T6).
Nothing in the repo was built or edited. Every "CPython" statement was measured on the three lane interpreters on Windows
(`E:\pyjvm\.venv313` 3.13.18, `.venv314` 3.14.10, `.venv315` 3.15.2); item 5 was also measured on the three WSL lane interpreters
(`~/pyjvm-n5-A/.venv31x`). "pyJVM today" statements marked *measured* come from running the probe through the conformance runner
on the already built slot-A tree (`E:\pyjvm-work\wt-n5-A`, `861473b`, the same runtime and compiler sources as the base) on the
**3.13 lane only**: that is the only lane whose build cache matches the head (the 3.14 and 3.15 caches are from `0f81573` and
would have rebuilt). The other statements come from reading the sources. Probe scripts, CPython outputs (`cpy_out\`), pyJVM logs
(`pyjvm*_313.log`) and their diffs against CPython (`pyjvm*_313.diff.txt`, made by `logdiff.py`) are in `E:\pyjvm-work\q1b\`.
The conformance harness compares each lane with its own CPython on each OS, so a Linux difference the planner did not measure
shows up as a case failure in the ticket.

## Tickets

| id | title | tier | depends on | may run in parallel with |
|---|---|---|---|---|
| T1 | `math.sumprod`: exact port of CPython's accumulators (item 5) | sonnet | none | T2, T3, T6, T10 |
| T2 | Iterators: one-step protocol for compiled loops, per-thread claims (item 6, bullets 1-5) | opus | none | T1, T10 |
| T3 | `WeakrefDelivery`: Java exceptions from native callbacks (item 6, bullet 6) | sonnet | none | T1, T6, T10 |
| T4 | Builtin iterator types: names, repr, `__next__`; shared pulls of the remaining iterators (item 7; found by the item 6 probe) | opus | T2 | T1, T10 |
| T5 | Compiler: closures of lambdas outside functions (item 7) | sonnet | T2 merged first (both edit `compiler.py`) | T1, T3, T10 |
| T6 | `bytearray` and `list`: in-place and item special methods as attributes (item 7) | sonnet | none | T1, T3, T10 |
| T7 | `array.array`: subclass `__buffer__`, pickle bytes, slice-index texts (item 7) | sonnet | T6 merged first (both touch `PyRuntime.java` attribute code) | T1, T10 |
| T8 | ctypes `from_buffer(array)` (item 7) | opus | T7 | T1, T10 |
| T9 | Byte consumers refuse non-contiguous memoryviews (item 7) | sonnet | T6 (bytearray methods), T4 (memoryview iteration) | T1, T10 |
| T10 | `sqlite3_types` case: close the leaked connection (item 7) | haiku | none | any |
| T12 | `bytearray` refuses resize while exported (BufferError), added by the lead 2026-12-11 from the T6 review | opus | T9 | none |
| T13 | find and remove the Windows single-threaded list-comprehension cost of T4 (about +6%), added 2026-12-11 by owner decision. CLOSED 2026-12-11: no code fix; cause is G1 heap timing (gone with GC pinned), see HANDOFF | opus | T4 | T7, T8 |
| T11 | docs, queue marks, full gates, group PR | sonnet | all | none |

Order for one slot: T1, T2, T3, T4, T5, T6, T7, T8, T9, T10, T11. "Parallel" needs a second slot (B: `E:\pyjvm-work\wt-n5-B`,
`~/pyjvm-n5-B`); the run lock still serialises every JVM run, so the gain is only in editing time. T2 and T5 change the code
generator: after each of them every build cache rebuilds (about one full build per lane and OS). Push after each ticket; one PR to
main after T11.

## Status (2026-12-11)

All tickets are done and merged on `followups` (5dd67d8); the group PR to main is opened by the lead. Details: `HANDOFF.md`, Q1b entries.

| id | done | result |
|---|---|---|
| T1 | 2026-12-10 | `math.sumprod` ported to CPython's accumulators; `math_sumprod`, `math_sumprod_sample` pass on all lanes, both OSes |
| T2 | 2026-12-10 | one-step `iterStep` loops, per-thread claims; `threading_shared_iterators` 20/20 on 3.13; MT list loops back within 2.5% of pre-T5 |
| T3 | 2026-12-10 | `WeakrefDelivery.deliver` reports Java failures of native callbacks as unraisable; `weakref_ref` gained 8 rows |
| T4 | 2026-12-11 | named builtin iterators with claims; `iterator_types` passes; Windows ST comprehension +5% (T13), MT tuple/str +8-10% |
| T5 | 2026-12-10 | closures of lambdas outside functions; `lambda_nested_closures` passes; comprehension-with-lambda leftovers queued |
| T6 | 2026-12-10 | `__iadd__`/`__imul__`/item dunders as attributes on bytearray and list; `inplace_method_attributes` passes; other dunders queued |
| T7 | 2026-12-11 | array subclass `__buffer__`, byte-equal pickles, slice-index texts, `float(bytes)`; `array_subclass_buffer` passes |
| T8 | 2026-12-11 | ctypes `from_buffer(array)` shares the array block; `ctypes_from_buffer_array` passes; `test_frombuffer` not pinnable (P9) |
| T9 | 2026-12-11 | byte consumers refuse non-contiguous memoryviews; `memoryview_noncontiguous` 8 shapes x 49 consumers |
| T10 | 2026-12-10 | `sqlite3_types` closes its leaked connection; 20/20 on Windows 3.13 |
| T12 | 2026-12-11 | bytearray BufferError on resize while exported; `bytearray_export_resize` passes, 20/20 repeats on each OS |
| T13 | 2026-12-11 | closed, no code change: the cost is G1 heap timing, gone with GC pinned |
| T11 | 2026-12-11 | docs, queue marks, full gates on both OSes (numbers in the `HANDOFF.md` T11 entry) |
| T14 | 2026-12-12 | regression from T4 fixed: `in` on keys/items views is a lookup (no iteration), `PyDict.find` restarts only as CPython; `dict_view_contains_mutation` passes; strict `test_dictitems_contains_use_after_free` passes on Linux |

## Rules for every brief (copy into each)

- Work in the slot: Windows worktree `E:\pyjvm-work\wt-n5-A`, WSL clone `~/pyjvm-n5-A` (refresh with
  `bash /mnt/e/pyjvm-work/n6/refresh_one.sh A win/followups` after each push from the Windows side). Branch `followups`.
- Run lock: every JVM run (build, case, pytest, gate, probe) holds the shared run lock. In PowerShell set `$work='E:\pyjvm-work'`,
  `$env:PYJVM_WORK='E:\pyjvm-work'` and `$env:PYJVM_MAIN='E:\pyjvm'` first, then dot-source `E:\pyjvm\work\n0\RunLock.ps1`, and
  wrap the run: `$h = Enter-RunLock "<ticket> <what>"; try { ... } finally { Exit-RunLock $h }`. **Pass `$h` to `Exit-RunLock`**;
  without it the lock file stays and blocks everyone (this happened in Q1 T4). Do this inside every script you write, too.
  `E:\pyjvm-work\q1b\run_probe.ps1` is a working example (lock, per-run timeout, tree kill).
- Gates: `work/c1/wmin.ps1` (W-min), `work/c1/kmin.sh` (K-min, in WSL), `work/n0/run_cases_n0.ps1` (cases; lanes `315,314,313`).
  Read each script's header before the first run.
- methodsize: no method over 8000 bytes (`PyRuntime.getattrRaw` is at 7233; do not add to it).
- Windows never loads a `Posix*` class and Linux never a `Windows*` class (`tests/test_import_runtime.py` checks it).
- Every changed or added line in `runtime/pyjvm315/runtime/ctypes/*.py` carries a `# pyJVM:` marker, and `PATCHES.md` gets a row.
- Every new `.java` file starts with the header the neighbouring runtime files have
  (`// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception`); `tests/test_licenses.py` checks it.
- No placeholders, no TODO stubs. Never commit jars, classes or native libraries.
- Timeouts: every long run has one (pytest `--timeout`, `timeout` in WSL, `WaitForExit` plus tree kill in PowerShell). A run past
  3x its normal time is hung: stop it and find the stuck test. Never run two full suites on one checkout.
- SAFETY: send signals only to your own children. Never run `test_preexec_fork_failure`.
- Python through `uv` (`uv run --no-project`) or the lane venvs, never a bare `python3`/`pip`. Create files with the Write/Edit
  tools, not through Bash (no heredocs, `tee`, `cat >`).
- A new conformance case must print the same text on CPython on both OSes for its lane: no addresses, no `id()`, no timing, no
  thread-order-dependent text; OS- or lane-specific rows go under `os.name` / `sys.version_info` guards as the existing cases do.
- Append a dated note to `HANDOFF.md` when the ticket is done (what changed, gates, what is open). `HANDOFF.md` is append-only.
- A ticket ends with: commit, push, one Opus review of the diff against this plan's checklist, a fix round if needed.

---

## T1. `math.sumprod`: exact port of CPython's accumulators

**Tier: sonnet.** The algorithm is given below line by line and as a runnable Python model that already matches CPython on
80,000 inputs on six interpreters; the work is a faithful transcription, and the case catches any slip.

### Reference behaviour (measured)

Source: `Modules/mathmodule.c`, `math_sumprod_impl` and its helpers (`dl_sum`, `dl_mul`, `tl_fma`, `tl_to_d`,
`_check_long_mult_overflow`, `long_add_would_overflow`), read from the local checkout `E:\cpython` (branches `origin/3.13`,
`origin/3.14`, `origin/3.15`; copies in `E:\pyjvm-work\q1b\cpy\`). **The function and the helpers are the same on the three
branches** (the only diff is a docstring line), so there is no per-lane behaviour. **There is per-OS behaviour**: the integer
accumulator is a C `long`, 32 bits on Windows and 64 bits on Linux, and where it overflows decides which later float pairs get
extended precision.

The algorithm, one loop over the two iterators (state: `total` = Python int 0; `int_path` and `flt_path` both enabled;
`int_total` a C long 0 with a flag `int_used`; `flt_total` a triple `(hi, lo, tiny)` of doubles, all 0.0, with a flag `flt_used`):

1. Get the iterators: `iter(p)` first, then `iter(q)`.
2. Each round: pull the next item of `p`, **then** the next item of `q` (both are pulled even when `p` just ended). If exactly
   one ended: `ValueError("Inputs are not the same length")`. `finished` = both ended.
3. If `int_path`: when not finished and both items are exactly `int` (not `bool`, not a subclass), and both fit a C long, and
   their product fits a C long, and `int_total + product` fits a C long: add the product, set `int_used`, next round. Otherwise
   (finished, a non-int, or any of the three overflows): `int_path` is off **for the rest of the call**; if `int_used`,
   `total = total + int_total` (Python addition) and clear it. Fall through to 4 with the same pair.
4. If `flt_path`: when not finished and the pair is (float, float), (float, int-or-bool) or (int-or-bool, float), with "float"
   and "int" exact types and "bool" exactly `bool`: convert the int or bool with `PyLong_AsDouble` (an int too large for a
   double ends the float path, see below); compute `new = tl_fma(x, y, flt_total)`; if `new.hi` is finite: `flt_total = new`, set
   `flt_used`, next round. Otherwise (finished, another type pair, conversion overflow, or a non-finite `hi`): `flt_path` is off
   **for the rest of the call**; if `flt_used`, `total = total + tl_to_d(flt_total)` (Python addition) and clear it. Fall
   through to 5 with the same pair.
5. If finished: return `total`. Else `total = total + (p_i * q_i)` with the language's `*` and `+` (so `__mul__`, `__rmul__`,
   `__add__`, `__radd__`, `Fraction`, `Decimal`, `complex`, and their TypeErrors and OverflowErrors all apply).

Helpers (all in IEEE double, round to nearest even, no extended precision):

- `dl_sum(a, b)`: `x = a + b; z = x - a; y = (a - (x - z)) + (b - z); return (x, y)`.
- `dl_mul(x, y)`: `z = x * y; zz = fma(x, y, -z); return (z, zz)`.
- `tl_fma(x, y, (hi, lo, tiny))`: `pr = dl_mul(x, y); sm = dl_sum(hi, pr.z); r1 = dl_sum(lo, pr.zz); r2 = dl_sum(r1.x, sm.y);
  return (sm.x, r2.x, tiny + r1.y + r2.y)`.
- `tl_to_d((hi, lo, tiny))`: `last = dl_sum(lo, hi); return tiny + last.y + last.x`.

Consequences that the probes pin (`sp_edges.py`, outputs `cpy_out\sp_edges_31x.out`, identical on the three lanes on Windows):

- A (bool, int) or (int subclass, int) pair ends both paths at once (the int path needs exact ints, the float path needs a float).
- On Windows `sumprod([2**31, 0.1, 0.1, 0.1], [1, 3.0, 3.0, 3.0])` is `2147483648.9000006` (the first pair overflows the 32-bit
  long, which ends both paths, so the floats are added one by one); on Linux the int path takes `2**31`, the float path takes the
  rest, and the result is the correctly rounded `2147483648.9`.
- After the float path ends once (an (int, int) pair after floats, `inf`, `nan`, an overflowing product) every later float pair is
  plain arithmetic: `sumprod([1e308, 1e308, -1e308], [1.0, 1.0, 1.0])` is `inf`; `sumprod([5e-324, 5e-324], [0.5, 1.0])` is `5e-324`.
- Results keep `total`'s Python type: `sumprod([], [])` is int `0`; ints give an int; `sumprod([-0.0], [1.0])` is `0.0`.
- Arguments: `sumprod()` / one / three arguments: `TypeError: sumprod expected 2 arguments, got N`; keywords:
  `TypeError: math.sumprod() takes no keyword arguments`.
- Pull order is `p1, q1, p2, q2` (`pull order` row); after a length error the longer iterator has lost one item
  (`consumed` rows: `(2, 4)` leaves `[3]` in `q`).
- A type error in round k wins over a length error in round k+1 (`len after bad type`).

Model and sample: `E:\pyjvm-work\q1b\sp_model.py` is the algorithm above in Python (`sumprod_model(p, q, long_bits)`).
`sp_check.py` compares it with `math.sumprod` on three seeded families: `sp` (the Q1 T2 review sample of
`E:\pyjvm-work\q1\t2r\sp.py`, 20,000 inputs, unfiltered), `wide` (40,000: ints around `2**31`, `2**63`, `2**64`, `2**1024`,
bools, `inf`, `nan`, `-0.0`, subnormals, lengths 0-8) and `flt` (20,000 ill-conditioned float dot products). Results
(`sp_check_win_31x.out`, `sp_check_lin_31x.out`): on Windows the 32-bit model matches 20,000 / 40,000 / 20,000 on 3.13, 3.14
and 3.15 and the 64-bit model misses 54 of `wide`; on Linux the 64-bit model matches everything and the 32-bit model misses 54.
The model uses an exact range test where C uses `_check_long_mult_overflow` (an approximate double comparison); the sample
contains the boundary products (`46340**2`, `46341**2`, `3037000499**2`, `3037000500**2`, `2**31 * 1`, `2**63 * 1`) and they
match, and the C test can only differ from the exact one when the wrapped product is within 1/32 of the true product, which a
wrap by a multiple of `2**32` or `2**64` never is.

### pyJVM today

`MathModule.java` line 228, the `sumprod` lambda (read): it drains both iterables into lists first, then picks one of five
strategies by scanning the types (generic Python arithmetic, exact `BigInteger`, Python arithmetic when an int beyond 64 bits
is present, plain double sum when a value is not finite, exact `BigDecimal` sum otherwise).
Measured on the 3.13 lane (`sp_sample.py`, digests per 200 inputs, `pyjvm_313.diff.txt`): `flt` 100 of 100 blocks equal, `wide`
198 of 200, `sp` 1 of 100 (about 2.5% of the `sp` inputs differ, enough to touch almost every block). `sp_edges.py` differs in:
the two Windows-long rows above, `overflow then cancel` (`1e308` instead of `inf`), `tiny` (`1e-323` instead of `5e-324`), the
argument-count and keyword errors (Java `IndexError`, and three arguments are accepted), `len after bad type`, the `consumed`
rows, the pull order (`p1 p2 q3 q4`), and the TypeError texts of unsupported operand pairs (`numeric operand required: str`).

### Design (all decided)

1. Replace the body of the `sumprod` lambda by a call to a new `private static Object sumprod(List<Object> a, Map<Object,
   Object> k)` in `MathModule.java` (keep each method small; put the four helpers next to it as private static methods that
   work on a `double[3]` total or on three local doubles; no allocation per pair on the float path).
2. Argument check first: keywords present -> `TypeError("math.sumprod() takes no keyword arguments")`; `a.size() != 2` ->
   `TypeError("sumprod expected 2 arguments, got " + a.size())`.
3. `Object pIt = PyRuntime.iter(a.get(0)); Object qIt = PyRuntime.iter(a.get(1));` then the loop of the reference section,
   pulling with `PyLazyIterator.pull` (`NoSuchElementException` = ended; any other exception propagates). No draining.
4. Type tests: exact int = `o instanceof Long || o instanceof BigInteger`; exact bool = `o instanceof Boolean`; exact float =
   `o instanceof Double`. A subclass instance is none of these (it is a `PyInstance`), as in CPython.
5. C long width: `static final int CLONG_BITS = ImportSupport.WINDOWS ? 32 : 64` (the same rule `ArrayData.CLONG_MIN/MAX`
   uses). Int path: a `BigInteger` operand, or a `Long` outside the C long range, is the overflow case. Product and sum: for 64
   bits use `Math.multiplyHigh` plus the low product (or `Math.multiplyExact` semantics without throwing on the common path)
   and the standard add-overflow test; for 32 bits compute in `long` and range-test against `Integer.MIN_VALUE..MAX_VALUE`.
   `int_total` is flushed with `PyRuntime.add(total, (Object) Long)`.
6. Float path: int or bool to double: `Boolean` -> 1.0/0.0; `Long` -> `(double)`; `BigInteger` -> `doubleValue()`, and an
   infinite result is the conversion overflow (ends the float path; step 5 of the reference then raises the language's
   `OverflowError: int too large to convert to float` through `PyRuntime.mul`). `fma` is `Math.fma` (correctly rounded, like the
   C library's). `isfinite` is `Double.isFinite`. The flush is `PyRuntime.add(total, (Object) Double)`.
7. Generic step: `total = PyRuntime.add(total, PyRuntime.mul(p_i, q_i))`, the entry points the compiler emits for `+` and `*`
   (`compiler.py` line 4017).
8. Delete what the old body alone used (`exact(Object)` if nothing else calls it; keep `drain`, `dist` uses it).
9. Not changed: every other `math` function; `IntFloat`.

### Files and symbols

- `runtime/pyjvm315/runtime/MathModule.java`: the `sumprod` registration (line 228), new `sumprod`, `dlSum`/`tlFma`/`tlToD`
  helpers, `exact`.
- `tests/conformance/math_sumprod.py` (exists): append the rows of `sp_edges.py`, each printed as `label -> type repr` or
  `label !! Type: message`. The two rows that depend on the C long (`2**31 then floats`, `46341**2 then floats`) stay: the case
  runs against each OS's own CPython. Rows whose TypeError text comes from `PyRuntime.add`/`mul` (`str int`, `str str`, `list
  int`, `None`, `str iter`, `decimal float`) are kept only if they match after the port; the ones that do not are left out and
  listed in the `HANDOFF.md` note as operator-text gaps (not fixed here).
- New `tests/conformance/math_sumprod_sample.py`: `E:\pyjvm-work\q1b\sp_sample.py` as it is (three families, one digest line
  per 200 inputs, plus a digest of the inputs so a `random` difference is told apart from a `sumprod` difference).
- `JVM_BACKEND.md`: the `math` paragraph that describes `sumprod` (if one says "exact" or "replays", replace it by "CPython's
  accumulators, C long width per OS").

### Acceptance

- `math_sumprod` and `math_sumprod_sample` PASS on 315, 314, 313 on Windows and on Linux (the queue's "random sample matches
  100% on 3.13-3.15": 80,000 inputs per lane and OS, of which 20,000 are the `sp.py` family).
- Still PASS: `float_int_overflow`, `math_*`, `statistics*` (it calls `sumprod`), `fractions*`, `decimal*` cases.
- W-min and K-min pass; methodsize 0 over 8000 (report the size of the new `sumprod`).
- Time: `math_sumprod_sample` under 60 s per lane on pyJVM (it took 8 s with the old implementation, `pyjvm_313.log`).

### Review checklist (silent failures)

- The C long width taken from the wrong place (a constant 64, or the JVM's `long`): the Windows lanes then fail only the 54
  `wide` inputs; check the `wide` digests on Windows specifically.
- `bool` accepted by the int path (CPython's int path wants exact ints; `True * 3` pairs must end both paths).
- A path re-enabled after it ended (both flags only ever go true -> false).
- The pair that ends a path dropped or processed twice (it must fall through to the next stage in the same round).
- `q` not pulled in the round where `p` ended, or `p` and `q` drained up front (the `consumed` and `pull order` rows).
- `tl_to_d` or `tl_fma` "simplified" algebraically (`tiny + r1.y + r2.y` is evaluated left to right; `(a - (x - z)) + (b - z)`
  keeps its parentheses).
- `-0.0`: `sumprod([-0.0], [1.0])` must be `0.0` and `sumprod([0.0], [-1.0])` what CPython prints (`result -0.0 total` row).
- A huge int meeting a float raising from the conversion inside the float path instead of from the generic multiply (the
  message is the same, but `sumprod([2**2000], [0.0])` must still raise).
- Exceptions used for control flow on the hot path (a `try` around every multiply).

---

## T2. Iterators: one-step protocol for compiled loops, per-thread claims

**Tier: opus.** Lock-free-versus-locked state in the hottest loop of the runtime, shared between threads, plus a change of
the code every compiled loop runs.

### Reference behaviour (measured, `it_shared.py`, `it_set.py`; outputs `cpy_out\it_shared_31x.out`, `cpy_out\it_set_31x.out`)

CPython 3.13-3.15 (GIL builds): one iterator pulled by 8 threads with `for` loops delivers every element exactly once and no
thread sees an exception (list, tuple, range, map, zip, enumerate, filter, array, deque, set, dict, dict items, str, bytes,
bytearray, memoryview, `itertools.islice(count())`, `itertools.chain`, `reversed(list)`): every row prints 0 lost, 0 duplicated,
0 errors. A container iterated by one thread while another shrinks and regrows it (list, bytearray, set, dict, deque, array)
ends the loop or raises `RuntimeError` (set, dict, deque size changes), never anything else.

### pyJVM today

Read: compiled loops call `PyRuntime.iterHasNext` then `PyRuntime.iterNext` (`compiler.py` lines 2221-2222, 2829-2830,
3342-3343). `PyListIterator` (Q1 T5) makes the pair atomic per thread with claims under the list's monitor: two monitor
entries per element once `SyncSupport.MT` is set. `PyLazyIterator` keeps one buffered element per iterator.
`PyByteArray.iterator()` is an anonymous class with an unlocked `hasNext`. `PySetIterator` locks each call on the set but
not the pair.

Measured on the 3.13 lane (`pyjvm_313.diff.txt`, section `it_shared.py`; one run, counts vary):

| row | pyJVM |
|---|---|
| shared list | clean (Q1 T5) |
| shared map, zip, enumerate, filter, array, deque, `islice(count())`, `chain` | 1 to 11 threads end with `KeyError('')` |
| shared set, dict, dict items, str, bytearray | `KeyError('')` in 3 to 11 threads |
| shared tuple, `reversed(list)` | 23,207 and 49,038 elements delivered twice, no error |
| shared range | 11 lost, 200,689 delivered twice, `KeyError('')` |
| shared bytes, memoryview | thousands of extra pulls, `KeyError('')` for bytes |
| mutated bytearray (bullet 1) | `KeyError('')` |
| mutated list, set (same size and swap), dict, deque, array | clean |

Bullet 2 of the queue item (`PySetIterator.next0` after a same-size mutation) **did not reproduce**: `it_set.py`, 60,000
iterations of a set that three threads mutate (swap with new keys, discard/add of one key, pop/add), 0 errors
(`pyjvm2_313.log`). By reading, the throw needs the set to be shorter than `position` while `checkSize` passed under the same
monitor, which cannot happen while every mutation holds the set's monitor. The **shared** set iterator does fail (table), and
this ticket's claim for `PySetIterator` removes both the measured failure and the theoretical one.
The rows for tuple, range, reversed, bytes, memoryview, str and dict iterators are not in the queue item; they are plain Java
iterators without a class of their own and are fixed in T4, which builds on this ticket.

### Design (all decided)

**The speed choice: one next-or-end call from compiled loops** (not the owner-thread fast path). Reasons:

- The owner fast path keeps two calls per element and needs a volatile `owner` written twice per element (set in `hasNext`,
  cleared in `next`); on x86 a volatile store costs about what the monitor entry it replaces costs, so it would win back well
  under half of the +20-28%, and only for list iterators.
- With one call the check and the fetch are one step by construction (as CPython's `tp_iternext`), so a compiled loop needs
  no claim at all: one monitor entry per element under `MT`, which is what the code before Q1 T5 paid. Expected cost after
  this ticket: multi-threaded list loops back within 5% of the pre-T5 base (`perf_iter.py`: 28.4 ms loop, 15.1 ms
  comprehension per million elements on the Windows 3.13 lane), single-threaded loops equal or slightly faster (one static
  call per element instead of two). It also makes every `PyLazyIterator` loop atomic and removes one exception per loop end
  for list loops.
- Price: three code-generation sites change, so every compiled class changes (all caches and the shipped precompiled jars
  rebuild), and the gates for this ticket are the full case set.
- The Q1 T5 per-thread claim stays for every caller that still uses the `hasNext`/`next` pair (Java code in the runtime),
  so its guarantee is kept, and this ticket gives the same claim to the other iterator classes.

1. **Runtime entry.** `PyRuntime`: `public static final Object ITER_END` (an instance of a private final class with no
   state) and

   ```java
   public static Object iterStep(Object it) {
       if (it instanceof PyLazyIterator l) return l.step();
       if (it instanceof PySetIterator s) return s.step();
       Iterator<?> i = (Iterator<?>) it;
       return i.hasNext() ? i.next() : ITER_END;
   }
   ```

   `iterHasNext` and `iterNext` stay (class files compiled before this ticket keep working).
2. **Compiler.** At the three sites replace the `iterHasNext` / `ifeq` / `iterNext` sequence by: load the iterator;
   `invokestatic PyRuntime.iterStep(Object)Object`; `dup`; `getstatic PyRuntime.ITER_END`; `if_acmpeq L_pop`; store the
   target as today. `L_pop` is a new label placed where it is not fallen into: `pop`, then `goto` the loop's existing end
   label (`normal_end` / `end`). The element is never kept in an extra local (a temp slot would pin the last element for
   the garbage collector while the loop body runs, see `work/n6/ctypes/stress.md`). If `CodeBuilder` has no `if_acmpeq`
   (opcode 0xA5, pops two references), add it to `classfile.py` together with its entry in the frame analyser. The value
   `ITER_END` must never reach `_store_target`.
3. **`PyLazyIterator`** (base class of map, zip, enumerate, filter, array, deque, itertools, struct and `callable_iterator`
   iterators): replace `buffered`/`hasBuffered` by the claim representation of `PyListIterator`: `Thread owner; Object
   claimed; HashMap<Thread, Object> moreClaims; boolean done`.
   - `hasNext()`: under `MT`, `synchronized (this)`: if the calling thread holds a claim, true; if `done`, false; else
     `compute()`; on a value, record it as the caller's claim and return true; on `NoSuchElementException` or a
     `StopIteration` `PyException`, `done = true`, false. Without `MT` the same code runs without the monitor and uses only
     `owner`/`claimed` (it records `Thread.currentThread()`, so a claim made before the first thread start still belongs to
     its thread afterwards).
   - `next()`: the caller's claim if it holds one; else if `done` throw `NoSuchElementException`; else `compute()` (its
     `NoSuchElementException` sets `done` and propagates). Same locking rule.
   - New `Object step()`: the caller's claim if it holds one; else if `done`, `ITER_END`; else `compute()`, mapping
     `NoSuchElementException` and a `StopIteration` `PyException` to `done = true; return ITER_END`. Same locking rule.
   - `compute()` still runs under the iterator's own monitor under `MT`, exactly as `hasNext0` does today (no new lock is
     held while Python code runs, and no lock is dropped that is held today).
4. **`PyListIterator`**: add `@Override Object step()`: without `MT`, the index test and fetch of today's `next()` returning
   `ITER_END` instead of throwing; under `MT`, `synchronized (src) { ... }` with `take`'s logic returning `ITER_END` at the
   end (the caller's own claim first, then a direct fetch). `hasNext`, `next`, `claim`, `take` are not changed.
5. **`PySetIterator`**: keep the class (the attribute and type-name dispatch in `PyRuntime` lines 116, 4370, 4874 test for
   it). Add a final field for the set as the monitor (today `source` becomes null at the end), the same three claim fields,
   and `step()`. `hasNext()` under `MT` (monitor = the set): the caller's claim, else `checkSize()` and fetch one element
   with today's `ConcurrentModificationException` re-walk; when the re-walk finds nothing the iterator is exhausted and
   `hasNext` returns false (no exception); the fetched element becomes the caller's claim. `next()`: the caller's claim, else
   a direct fetch (`NoSuchElementException` at the end). `step()`: the caller's claim, else a direct fetch or `ITER_END`.
   `position` counts fetched elements, claimed ones included, so `lengthHint()` stays `expectedSize - position`. Without
   `MT`: today's code paths, plus `step()` as fetch-or-`ITER_END`.
6. **`PyByteArray.iterator()`** returns a new top-level `final class PyByteArrayIterator extends PyLazyIterator`
   (`pyTypeName()` `"bytearray_iterator"`): fields `PyByteArray src; int at`; `compute()`: `synchronized (src)` when `MT`
   (the monitor `PyByteArray`'s own methods take), `if (at >= src.data.size()) throw new NoSuchElementException(); return
   (long) (src.data.get(at++) & 0xff);`. The base class gives it claims, `done` (once exhausted it stays exhausted, as
   CPython's) and `step()`.
7. Audit, no behaviour change intended: every Java caller of `hasNext()`/`next()` on a `PyLazyIterator` or `PySetIterator`
   that calls `next()` on one thread after `hasNext()` on another (none is expected; list what was checked in the HANDOFF
   note), and every `compute()` that takes a container monitor (`ArrayModule.ArrIter`, the deque iterator in
   `CollectionsModule` line 278): the order is always iterator monitor, then container monitor; confirm no container method
   pulls from an iterator while holding its own monitor (`extend`, `update`, constructors must drain first or already do).
8. Not changed: generators (`PyGenerator` goes through the `hasNext`/`next` fallback of `iterStep`), `protocolIterator`,
   `next_` (the `next()` builtin calls `Iterator.next()`, which is the direct fetch), the tuple/str/bytes/range/dict/
   memoryview iterators (T4).

### Files and symbols

- `pyjvm315/compiler.py`: the three loop heads (generator-function `for` near 2221, comprehension loop near 2829, statement
  `for` near 3342); `pyjvm315/classfile.py`: `if_acmpeq` and the analyser, if missing.
- `runtime/pyjvm315/runtime/PyRuntime.java`: `ITER_END`, `iterStep`. `PyLazyIterator.java`, `PyListIterator.java`,
  `PySetIterator.java`, `PyByteArray.java` (`iterator`), new `PyByteArrayIterator.java`.
- New `tests/conformance/threading_shared_iterators.py`: from `E:\pyjvm-work\q1b\it_shared.py`, the rows list, map, zip,
  enumerate, filter, array, deque, set, `islice(count())`, `chain`, bytearray (count form), and all `mutated` rows. Each row
  prints its name and the four counters; on CPython all are 0. Keep `N = 100000`, `T = 8`, 3 rounds.
- `tests/test_threads_stress.py`: one program per fixed class (shared map, shared set iterator, shared bytearray iterator,
  bytearray shrunk while iterated), in the file's existing style.
- `JVM_BACKEND.md`: the "shared list iterators" paragraph written in Q1 T6: say what holds for which iterator classes after
  this ticket, and the cost.

### Acceptance

- `threading_shared_iterators`: PASS in 20 runs in a row on Linux 3.13 and on Windows 3.13, and in 10 runs on each of the
  other four lane/OS pairs; fresh JVM per run, each run with a timeout (normal time is a few seconds; 300 s limit).
- `threading_imports` and `threading_imports_wide`: 30 runs each on Linux 3.13 and Windows 3.13, 0 failures (the Q1 T5 result
  must hold).
- `E:\pyjvm-work\q1\t5r\shared_iter.py` and `mut_iter.py`: 5 runs each on Windows 3.13 and Linux 3.13, clean / equal to CPython.
- Speed, Windows 3.13 and Linux 3.13, `E:\pyjvm-work\q1\t5r\perf_iter.py`, best of three process runs each, measured in one
  session for three builds: the pre-T5 base (`0e30d7e`, cache `E:\pyjvm-work\q1\t5r\bc-base-313` on Windows), the branch head
  before this ticket, and this ticket. Required: "MT loop" and "MT comp" within 5% of the pre-T5 base; "ST loop" and "ST comp"
  not more than 3% slower than the head before this ticket. Put the table in the HANDOFF note and in `JVM_BACKEND.md`.
- The whole conformance set on 315, 314, 313 on both OSes (the code generator changed): no case lost against the T6 numbers
  in `HANDOFF.md` (2026-12-10). W-min and K-min; `tests/test_threads_stress.py` on both OSes; methodsize 0 over 8000;
  `tests/test_import_runtime.py`.

### Review checklist (silent failures)

- `ITER_END` stored into a loop target, yielded, or returned from `next()`/`__next__` (it must exist only between `iterStep`
  and the `if_acmpeq`); search the runtime for other callers of `step()`.
- A loop that ends through `L_pop` with a non-empty operand stack in a `for ... else`, in a generator `for` (the generator's
  saved state), or in a nested comprehension: run the verifier (`-Xverify:all` is on in the runner) over cases with `else`,
  `break`, `continue`, `try/finally` inside loops, and generator loops.
- `step()` taking another thread's claim, or ignoring the caller's own claim (a Java `hasNext()` followed by a compiled
  loop on the same thread must not skip an element).
- An iterator that reports the end once and later yields again (`done` must be sticky; list iterators stay exhausted after
  the list grows).
- `PyLazyIterator` state touched outside the monitor under `MT`; the single-thread path taking a monitor.
- A claim left by a thread that died between `hasNext` and `next`: the element is lost for the others (accepted: CPython
  loses nothing because it has no pair; say so in the docs) but must not leak memory beyond the map entry.
- `StopIteration` raised by Python code inside `compute()` (`map(f, ...)` where `f` raises it) treated as today (the end).
- Lock order: no path takes a container monitor and then an iterator monitor.
- The fallback of `iterStep` used for a class that should have a `step()` (measure: a list loop must not go through
  `hasNext`/`next`).
- Old caches: nothing in the build still emits `iterHasNext` (grep the compiler).

---

## T3. `WeakrefDelivery`: Java exceptions from native callbacks

**Tier: sonnet.** One catch clause and one case.

### Reference behaviour (measured, `wr_foreign.py`, `cpy_out\wr_foreign_31x.out`)

A weakref callback that raises is reported through `sys.unraisablehook` and nothing reaches the code that happened to
trigger the collection. With native callables as callbacks (`[].pop`, `int`, `float`, `len`, `operator.index`, ..., 27
candidates) CPython reports one unraisable `TypeError` each and `gc.collect()` returns normally.

### pyJVM today (measured, `pyjvm3_313.log`, 3.13 lane, `PYJVM_FOREIGN_TRACE=1`)

For four of the 27 candidates (`[].pop`, `int`, `float`, `len`) the callback throws a Java exception that is not a
`PyException`; `WeakrefDelivery.deliver` (lines 118-124) catches only `PyException` and `StackOverflowError`, so the exception
leaves `gc.collect()` as `TypeError: integer operand required: ReferenceType` (and the like) in the caller, the hook is not
called, and the remaining tasks of that pass are skipped. A callback written in Python never does this: `PyFunction` lifts
at its own boundary.

### Design (all decided)

1. In `deliver`, after the `PyException` clause add `catch (RuntimeException e)`: build the Python exception the function
   boundary would have built (`BuiltinsExtra.liftForeign(e)`, the helper `PyFunction` uses; it passes through
   `PyRuntime.exceptionValue`, so `PYJVM_FOREIGN_TRACE` still prints) and hand it to `unraisable(t.what(), t.subject(), ...)`.
   If `liftForeign` does not return a `PyException`, wrap with `new PyException(PyRuntime.pythonExceptionType(e),
   e.getMessage())`.
2. `Error`s other than `StackOverflowError` (`OutOfMemoryError`, `LinkageError`) still propagate.
3. `PyGeneratorEnd` and any other runtime control-flow throwable that extends `RuntimeException`: list the runtime's
   `RuntimeException` subclasses (`grep "extends RuntimeException"`) and name in the HANDOFF note which can reach this
   catch; a control-flow throwable is reported as unraisable too (a callback has no caller to deliver it to).
4. The same clause in every other place of `WeakrefDelivery` that runs a task outside `deliver` (read the file; `collect`
   calls `deliver`).

### Files

`runtime/pyjvm315/runtime/WeakrefDelivery.java`; `tests/conformance/weakref_ref.py`: append the four leaking candidates and
four that already work (`operator.index`, `[].remove`, `{}.popitem`, `chr`) in `wr_foreign.py`'s form (object made in a
helper function, three `gc.collect()` calls, print `dead`, the number of hook calls, and `escaped`), with a local
`sys.unraisablehook` restored afterwards.

### Acceptance

`weakref_ref`, `weakref_containers`, `weakref_proxy`, `weakref_slots`, `gc_*` and `finalizer*`/`del_*` cases PASS on 315, 314,
313, both OSes; W-min and K-min; methodsize 0 over 8000.

### Review checklist

- The tasks after a failing one in the same pass still run (the loop continues), and `busy[0]` is reset.
- The unraisable report shows the Python exception type CPython shows (`TypeError`), not a Java class name.
- A failure inside `unraisable` itself is still contained (its own `catch (RuntimeException failure)`).
- `SystemExit`/`KeyboardInterrupt` raised by a Python callback: unchanged from today.

---

## T4. Builtin iterator types: names, repr, `__next__`; shared pulls of the remaining iterators

**Tier: opus.** It replaces the iterator objects behind `for` over tuple, str, bytes, range and dict (hot paths) and
extends T2's thread guarantees to them.

### Reference behaviour (measured, `g3_itername.py`, `cpy_out\g3_itername_31x.out`; identical on the three lanes)

`type(it).__name__` / `__qualname__`, `__module__`, `iter(it) is it`, has `__next__`, has `__length_hint__`:

| source | name | module | `__length_hint__` |
|---|---|---|---|
| `iter(memoryview)` (also cast, also of an array) | `memory_iterator` | builtins | no |
| `iter(bytes)` / `iter(bytearray)` | `bytes_iterator` / `bytearray_iterator` | builtins | yes |
| `iter(str)` ASCII / non-ASCII | `str_ascii_iterator` / `str_iterator` | builtins | yes |
| `iter(tuple)` / `iter(list)` / `reversed(list)` | `tuple_iterator` / `list_iterator` / `list_reverseiterator` | builtins | yes |
| `iter(range)` / `reversed(range)` / range beyond 64 bits | `range_iterator` / `range_iterator` / `longrange_iterator` | builtins | yes |
| `iter(set)`, `iter(frozenset)` | `set_iterator` | builtins | yes |
| `iter(dict)`, `.keys()` / `.values()` / `.items()` / `reversed(dict)` | `dict_keyiterator` / `dict_valueiterator` / `dict_itemiterator` / `dict_reversekeyiterator` | builtins | yes |
| `reversed(tuple)`, `reversed(str)`, `reversed(bytes)`, `reversed(memoryview)` | `reversed` | builtins | yes |
| `iter(obj with __getitem__)` / `iter(callable, sentinel)` | `iterator` / `callable_iterator` | builtins | yes / no |
| `iter(array)` / `iter(deque)` | `arrayiterator` / `_deque_iterator` | `array` / `collections` | no / yes |
| enumerate, zip, map, filter, generator | their own names | builtins | no |

`repr(it)` is `<NAME object at 0x...>` for all of them. `next()` past the end raises `StopIteration`;
`iter(m).__length_hint__` raises `AttributeError: 'memory_iterator' object has no attribute '__length_hint__'`; `next()` on
the iterator of a released memoryview raises `ValueError: operation forbidden on released memoryview object`.

### pyJVM today (measured, `pyjvm_313.diff.txt`, section `g3_itername.py`)

- Empty name, no `__next__` attribute: iterators of memoryview, bytes, bytearray, range, dict items, every `reversed(...)`,
  the sequence-protocol iterator, `iter(callable, sentinel)`. They are anonymous Java classes (`PyMemoryView$2`, `$3`,
  `PyBytes$1`, `PyByteArray$1`, `PyRange$1`, `PyRuntime$2`).
- Java names: str and tuple iterators are `java.util.ArrayList$Itr` (`'Itr'`), dict keys and values are `KeyIterator` /
  `ValueIterator`; `reversed(dict)` returns a list.
- Right name, wrong details: `arrayiterator` and the deque iterator report module `builtins`, and the deque iterator's name
  is `_collections._deque_iterator`; `list_iterator` has no `__length_hint__`.
- `repr` of every iterator, the correct ones included, is the Java `Class@hash` text.
- `next()` on the iterator of a released memoryview returns an element.
- Shared pulls (T2's table): tuple, range, reversed, bytes, memoryview, str and dict iterators lose or duplicate elements
  or raise `KeyError('')`.

### Design (all decided)

1. **One wrapper for iterators without a hot path**: new `final class PyNamedIterator extends PyLazyIterator` with fields
   `String name; Iterator<?> inner; java.util.function.LongSupplier hint` (null = no `__length_hint__`). `compute()`:
   `if (!inner.hasNext()) throw new NoSuchElementException(); return inner.next();`. Used for: dict key, value, item and
   reverse-key iterators (wrapping the iterators the dict classes return today, so "dictionary changed size during
   iteration" keeps its present source), `reversed(...)` of tuple/str/bytes/memoryview/list/range (`PyRuntime` near line
   2025; names per the table), the sequence-protocol iterator, `iter(callable, sentinel)` if it is not already the
   `callable_iterator` class of `SreModule` line 375's kind, and `reversed(dict)` (iterate a snapshot of the keys in reverse;
   it must be an iterator, not a list).
2. **Index-based classes for the hot ones**, each a small final subclass of `PyLazyIterator` that overrides `hasNext`,
   `next` and `step` the way `PyListIterator` does without `MT` (index test and fetch, no buffering, no exception at the end
   in `step`) and under `MT` synchronises on the iterator itself with the base class's claims:
   - `PySeqIterator` over an immutable `List<Object>` or `Object[]` with a name: tuple (`tuple_iterator`) and str
     (`str_ascii_iterator` when every char is below 128, else `str_iterator`). The source is what `iterable(value)` hands out
     today; do not copy it again.
   - `PyBytesIterator` over the `byte[]` of a `PyBytes` (`bytes_iterator`).
   - `PyMemoryIterator` (`memory_iterator`) replacing `PyMemoryView$2` and `$3`: the item fetch of today's anonymous classes,
     plus `checkReleased()` on every pull; it is the class Python sees (`iter(m)`, `for x in m`). `PyMemoryView.iterator()`
     as used by Java byte consumers (raw bytes, Q1 T3) keeps its present meaning: give the Python-facing iterator its own
     factory (`items()` exists) and leave `iterator()` returning raw bytes.
   - `PyRangeIterator` replacing `PyRange$1`: `long` fast path when start, stop and step fit, `BigInteger` otherwise; name
     `range_iterator`, or `longrange_iterator` when the range does not fit 64-bit arithmetic.
3. **Attributes for every `PyLazyIterator`** (`PyRuntime` lines 4366 and 4875 already give `__iter__` and `__next__`): add
   `__length_hint__` when the object has a hint (`PyNamedIterator.hint`, the index classes, `PyListIterator`: remaining count,
   0 when exhausted; not for `memory_iterator`, `arrayiterator`, `callable_iterator`, map/zip/filter/enumerate), and make
   `repr()` of any `PyLazyIterator` and of `PySetIterator` `<NAME object at 0xID>` with the same id text other builtin objects
   use. Put this in the existing branches (or one small helper they call), not in `getattrRaw`.
4. **Type objects**: `type(it)` goes through `builtinType(typeName(it))`; `__module__` of a builtin type is `builtins` except
   that `arrayiterator` reports `array` and the deque iterators report `collections` with names `_deque_iterator` /
   `_deque_reverse_iterator` (fix `CollectionsModule` line 279 and the `__module__` branch at `PyRuntime` line 4894 with a
   two-entry table).
5. `iterStep`'s fallback now serves only generators, `protocolIterator` and foreign `Iterator`s. No change to T2's classes.
6. Out of scope: `__reduce__`/pickling and `__setstate__` of iterators, `__sizeof__`, making the iterator types
   uninstantiable, `dir()` of the iterator types.

### Files and symbols

`PyNamedIterator.java`, `PySeqIterator.java`, `PyBytesIterator.java`, `PyMemoryIterator.java`, `PyRangeIterator.java` (new);
`PyRuntime.java` (`iterable`/`iter` where tuple and str iterators are made, `reversed` near 2025, `typeName` line 128 needs no
change, attribute branches 4366/4875, the `__module__` branch 4894, `repr`); `PyBytes.java`, `PyMemoryView.java`,
`PyRange.java`, `PyDict` and its view classes (`iterator()` of keys/values/items), `CollectionsModule.java` line 279,
`ArrayModule.java` (`ArrIter` module). New `tests/conformance/iterator_types.py` from `g3_itername.py` (the `repr` rows print
the text before ` at `). `tests/conformance/threading_shared_iterators.py`: add the rows tuple, range, `reversed(list)`, str,
bytes, memoryview, dict, dict items from `it_shared.py`. `JVM_BACKEND.md`: iterator paragraph.

### Acceptance

- `iterator_types` PASS on 315, 314, 313, both OSes. `threading_shared_iterators` (now with all rows): 20 runs in a row on
  Linux 3.13 and Windows 3.13, 10 on the other four lane/OS pairs.
- Speed (same method as T2, add loops over `range(1000000)`, a tuple of a million ints, a million-char str, and
  `dict.fromkeys(range(1000000))` to a copy of `perf_iter.py` kept in `E:\pyjvm-work\q1b\`): single-threaded, none more than 3%
  slower than before this ticket; report the multi-threaded numbers.
- The whole conformance set on the three lanes on both OSes: no case lost. W-min, K-min, `tests/test_threads_stress.py`,
  methodsize 0 over 8000.

### Review checklist

- Dict iteration semantics changed by the wrapper (size-change `RuntimeError`, order, a dict mutated to the same size).
- `for x in memoryview` (items) and Java byte consumers of a view (raw bytes) swapped: rerun the Q1 T3 byte-consumer rows
  (`array_memoryview`, `memoryview_*`).
- A str iterator that iterates UTF-16 units instead of code points for non-BMP text.
- Range with a negative step, an empty range, a range that ends at `Long.MAX_VALUE` (overflow of the index).
- `reversed(dict)` seeing later mutations (CPython raises on size change; print what the case shows and match it).
- Unpacking, `zip`, `list()`, `tuple()`, `sum()`, `in`, `min`/`max`, star-args: all consumers still accept the new classes
  (they are `Iterator`s; check code that tested `instanceof` on the old anonymous types or on `ArrayList` iterators).
- `__length_hint__` wrong after partial consumption or after the end.
- The wrapper used where an index class was specified (tuple, str, bytes, range must not go through `PyNamedIterator`).

---

## T5. Compiler: closures of lambdas outside functions

**Tier: sonnet.** The cause is located and the rule to copy exists three screens above it; the gate is the whole case set.

### Reference behaviour (measured, `g1_lambda.py` and the 24 one-shape files in `lam\`; CPython prints the obvious values)

A lambda nested in another lambda reads the outer lambda's parameters wherever the outer lambda is written: at module level,
in a class body, as a call argument. `f = 9; (lambda: (lambda f: (lambda w: (w, f))(2))(1))()` is `(2, 1)`.

### pyJVM today (measured, `pyjvm2_313.log`: 9 shapes pass, 13 are refused, 2 give a wrong result)

- **Refused at compile time** (`UNSUPPORTED ... Name 'f' referenced before assignment`): a lambda that is not inside a `def`
  and whose body contains another lambda (or a comprehension with one) that reads its parameter: shapes a, b, e, g, m, n, o,
  p, q, r, t, u, v. This is what Q1 T3 saw (there as a NameError; the T3 case was rewritten with a `def` to avoid it).
- **Silently wrong**: shape k, the same code when a module global has the parameter's name: prints `(2, 9)` (the inner
  lambda reads the global). Shape w, a generator expression inside such a lambda: `NameError: free variable 'f' is not defined`.
- Fine: the same shapes inside a `def` or class body method (h, i, x), one level (c), inner reads only its own parameter
  (d), the value passed as a default (f), a class-body lambda (j), a loop variable that is a module global (s).

Cause (read, `compiler.py` `_lambda_info`, line 2572): `env_mode` of a lambda is `bool(scope.env_mode) or is_generator`, so a
lambda outside any environment-mode scope keeps its parameters in JVM slots, where an inner closure cannot reach them. A
`def` decides this with `has_nested` (line 1024).

### Design (all decided)

1. In `_lambda_info`: compute `has_nested = any(isinstance(x, (ast.Lambda, ast.GeneratorExp, ast.ListComp, ast.SetComp,
   ast.DictComp)) for x in ast.walk(node.body))` and pass `bool(scope.env_mode) or is_generator or has_nested` as the
   `env_mode` argument of `FunctionInfo`. The comprehension types are included because `_emit_comprehension` (line 2790)
   only builds a capturable scope when its enclosing scope is in environment mode.
2. `_emit_lambda` passes the parent environment only when the enclosing scope has one (`scope.env_slot`), else null: a
   module-level lambda in environment mode then gets a root environment through `envChild(null)`, as a module-level `def`
   with nested functions does today. Confirm by reading `PyRuntime.envChild` and `makeFunctionEx` that a null parent with
   `env_mode` true is the path such a `def` takes; if `makeFunctionEx` needs the flag and the environment to agree, pass
   what the `def` path passes.
3. The same test for the other two closure-less places that the case shows failing after step 1 (the case below has rows
   for a module-level comprehension and a module-level generator expression that contain lambdas reading the loop variable):
   apply the rule of step 1 at that node kind; if a row fails for another reason, leave it out of the case and record it in
   the HANDOFF note with its message.
4. Not changed: scoping of `def`, class bodies, `nonlocal`, the walrus rules.

### Files

`pyjvm315/compiler.py` (`_lambda_info`, `_emit_lambda`). New `tests/conformance/lambda_nested_closures.py`: the 24 shapes of
`E:\pyjvm-work\q1b\mk_lam.py` in one file (each printed with a label), plus: `[(lambda: i)() for i in range(3)]` and
`[f() for f in [lambda: i for i in range(3)]]` at module level, a generator expression with a lambda at module level, a
lambda with a nested lambda as a default argument value, as a dict value, as a decorator argument, and inside an f-string;
`(lambda: (lambda: __name__)())()`; a nested lambda that reads a builtin (`len`) and one that reads a global assigned later.
`tests/conformance/array_memoryview.py`: put the `BufferedWriter` row back into its nested-lambda form (the T3 workaround).

### Acceptance

- `lambda_nested_closures`, `lambdas`, `closures`, `closure_cells`, `comprehension_closures`, `class_body_closures`,
  `local_class_closures`, `array_memoryview` PASS on 315, 314, 313, both OSes.
- The whole conformance set on the three lanes on both OSes (compiler change): no case lost; strict set on Linux unchanged
  (808/0 in the T6 note). W-min and K-min; the self-hosted build still builds (the compiler compiles itself).
- Speed: `benchmarks/` lambda-heavy numbers are not required; state in the note that only lambdas containing a nested
  lambda, comprehension or generator expression changed mode.

### Review checklist

- A lambda that needed no environment now pays for one (the test must look at the lambda's own body only, and only for
  the five node types).
- `has_nested` true but the parent scope is a class body (`scope.namespace_slot`): class-body lambdas keep working (shape j,
  plus a class-body lambda with a nested lambda that reads a class attribute name: CPython reads the global, not the class
  attribute; add the row).
- Default values evaluated in the wrong scope after the change (shape f).
- A module global with the parameter's name still shadowed correctly (shape k) and assignable afterwards.
- The frame's `f_locals`/argument environment for tracebacks (`frameSetArgumentEnv`) unchanged for plain lambdas.

---

## T6. `bytearray` and `list`: in-place and item special methods as attributes

**Tier: sonnet.** Dispatch entries that forward to operators that already work.

### Reference behaviour (measured, `g2_iadd.py`, `g2b_dunders.py`; identical on the three lanes)

For bytearray, list, set, dict, array and deque, `x.__iadd__(y)`, `type(x).__iadd__(x, y)` (and `__imul__`, `__ior__`,
`__iand__`, `__isub__`, `__ixor__` where the type has them) work and return `x`. `bytearray(b'a').__iadd__('x')` raises
`TypeError: can't concat str to bytearray` (int likewise); with an export alive, or with itself as the argument, `BufferError:
Existing exports of data: object cannot be re-sized`; `__imul__('x')` raises `TypeError: 'str' object cannot be interpreted as an
integer`. `ba.__setitem__(0, 65)`, `ba.__setitem__(slice(0, 1), b'xy')`, `ba.__delitem__(0)`, `ba.__getitem__(0)`,
`bytearray.__setitem__(ba, 0, 66)`, `l.__setitem__(0, 9)`, `l.__delitem__(0)` work. bytes, tuple and str have no `__iadd__`.

### pyJVM today (measured, `pyjvm_313.diff.txt` section `g2_iadd.py`, `pyjvm2_313.diff.txt` section `g2b_dunders.py`)

- `hasattr(bytearray(), '__iadd__')` is True, but **calling** it raises `AttributeError: 'bytearray' object has no attribute
  '__iadd__'`; the same for `__imul__`, `__setitem__`, `__delitem__`, `__getitem__` on bytearray and for `__iadd__`,
  `__imul__`, `__setitem__`, `__delitem__` on list. The type-level call (`bytearray.__iadd__(x, y)`) works. Set, dict, array
  and deque work both ways.
- `dir()` of the builtin types lists almost nothing (`dir(bytearray)` has 6 names against CPython's 90): **not fixed here**,
  see owner question 4.
- Also seen: `pickle.dumps(1.5, 0)` inside a list raises `TypeError: numeric operand required: bytes` (protocol 0 float
  pickling); fixed in T7 because the array pickle rows need it.

### Design (all decided)

1. `PyByteArrayMethods.call` (line 26): add cases `__iadd__` -> `PyRuntime.iadd(self, arg)`, `__imul__` ->
   `PyRuntime.imul(self, arg)`, `__getitem__` -> `PyRuntime.getitem`, `__setitem__` -> `PyRuntime.setitem` (returns None),
   `__delitem__` -> `PyRuntime.delitem` (returns None), each with the arity check the neighbouring cases use (CPython's text:
   `expected 1 argument, got N` / `expected 2 arguments, got N`, with the lane rule `BufferProtocol.arity` implements: reuse it
   or its pattern). The operators already raise the measured texts for bad operands and for a live export
   (`PyRuntime.iadd` line 909); if a text differs from the case, fix it at the operator.
2. `ListMethods.call` (line 35): the same five cases.
3. First step of the ticket: run `g2b_dunders.py`'s `instance-missing` rows after the change and extend the two `call`
   switches until those rows print nothing for bytearray and list; then, for the other types of that probe (dict, set,
   bytes, str, tuple, memoryview, range), add a row to the case for each name in `WANT` that fails when called through the
   instance and fix it the same way **only if** the type's method switch needs one forwarding case; anything larger is
   recorded in the HANDOFF note.
4. Not changed: `dir()`, the attribute lookup code in `PyRuntime.getattrRaw`.

### Files

`PyByteArrayMethods.java`, `ListMethods.java`; new `tests/conformance/inplace_method_attributes.py` from `g2_iadd.py` (all
rows except the two `repr` rows, which print wrapper type names) and the call rows of `g2b_dunders.py` (not the `dir` rows,
not the pickle rows).

### Acceptance

`inplace_method_attributes`, `bytearray_*`, `list_*`, `array_methods`, `deque*` cases PASS on 315, 314, 313, both OSes; W-min
and K-min; methodsize 0 over 8000 (report the sizes of the two `call` methods before and after).

### Review checklist

- `x.__iadd__(y)` returning a new object, or `None`, instead of `x`.
- `ba.__iadd__(ba)` and an exported `ba` (must raise `BufferError`, not grow).
- A subclass instance (`class B(bytearray)`) with the same calls: `NativeSubclassMethods` line 435 already handles the
  in-place names; the new cases must not shadow a Python override.
- The 8000-byte limit of the two `call` methods.

---

## T7. `array.array`: subclass `__buffer__`, pickle bytes, slice-index texts

**Tier: sonnet.** Four small defects with exact reference output.

### Reference behaviour (measured, `g6_array_subbuffer.py`, `g5_array_misc.py` sections B and C, `g7_pickle_memo.py`)

- A subclass whose `__buffer__` returns `super().__buffer__(flags)` (or `array.array.__buffer__(self, flags)`): `memoryview(s)`
  calls it once and gives the array's view (`format 'i'`, right length); the export locks the array until the view is
  released; `bytes(s)`, `bytearray(s)` work and leave no export; `s.__buffer__(0)` is a format-`B` view; with a
  `__release_buffer__` that calls `super().__release_buffer__(view)` the calls alternate `buffer, release`;
  `array('i').frombytes(s)` raises `TypeError: a bytes-like object is required` (this subclass path is refused by CPython);
  a `__buffer__` that returns another object's view is used as is; one that returns `5` raises (3.13, 3.14) `TypeError:
  __buffer__ returned non-memoryview object`, (3.15) `TypeError: Bad.__buffer__() must return a memoryview, not int`.
- Pickle, protocols 0-5, for `i`, `d`, `B`, `u`, `q`, `H`: sizes in `cpy_out\g5_array_misc_31x.out` (for `array('i', [1, 2,
  3])`: 49, 42, 43, 81, 89, 89), every round trip equal. `a.__reduce_ex__(3)` is `(array._array_reconstructor, (array.array,
  'i', <mformat>, <bytes>), None)`; below protocol 3 it is `(array.array, ('i', [1, 2, 3]), None)`, for `u` with a **list of
  one-char strings**. `array._array_reconstructor.__module__` is `'array'`, `__name__` and `__qualname__`
  `'_array_reconstructor'`. In the protocol 4 stream the four strings `array`, `_array_reconstructor`, `array`, `array` are
  written in full (no `BINGET`): the module name of the function, the class's `__module__` and the class's `__qualname__` are
  three distinct string objects. `[collections.deque(), collections.OrderedDict()]` writes `collections` twice; `[int, str]`
  writes `builtins` once.
- Texts: `a['x']`, `a[1.0]`, `a[None]`, `a[1, 2]` (get, set, del): `TypeError: array indices must be integers`. `a['x':]`,
  `a[1.0:]`, `a[::'x']` (get, set, del, also while exported): 3.13 and 3.14 `TypeError: slice indices must be integers or None or
  have an __index__ method`; 3.15 `TypeError: slice indices must be integers or have an __index__ method`. `a * 10**30`,
  `a *= 10**30` (empty or not): `OverflowError: cannot fit 'int' into an index-sized integer`.

### pyJVM today (measured, 3.13 lane: `pyjvm_g6_313.log`, `pyjvm_313.diff.txt` section `g5_array_misc.py`, `pyjvm2_313.diff.txt`)

- Every row of the subclass probe for the three classes fails with `RecursionError`: `BufferProtocol.exportSelf` calls
  `PyRuntime.memoryview1(self)`, whose first step is the PEP 688 dispatch back into the Python `__buffer__`.
- Pickle protocols 4 and 5 are 12 bytes shorter (the pickler memoises `array` and reuses it twice: the class's `moduleName`,
  its name and the module key are one Java string); `u` below protocol 3 is 12 bytes shorter (`tounicode` string instead of a
  list); `__reduce_ex__(3)` rows fail because a builtin function has no `__module__` (nor `__self__`); protocol 0 of a float
  (`pickle.dumps([1.5], 0)`, `array('d')` at protocol 0) raises `TypeError: numeric operand required: bytes`.
- Slice texts are `'str' object cannot be interpreted as an integer`; `a * 10**30` is `MemoryError` (the in-place forms
  already match).

### Design (all decided)

1. **Recursion.** `BufferProtocol.exportSelf`: build the view from the native payload, never through the PEP 688 dispatch:
   `Object raw = NativeSubclass.unwrap(self)`; for a `PyMemoryView`, `PyByteSequence` or array payload create the view exactly
   as `memoryview1` does after its first line (move those three lines of `memoryview1` into a package-private
   `PyRuntime.memoryviewNative(Object value, Object exporter)` and call it from both; the exporter recorded for an array is
   `self`, so `v.obj is s`). The export registration of Q1 T4 happens inside `PyMemoryView.ofArray` and is kept.
   `releaseSelf` already compares against the native source. A `__buffer__` result that is not a memoryview keeps the texts
   of `BufferProtocol.acquire`.
2. **`u` reduce.** `ArrayMethods.reduceEx`: in the `proto < 3 || mf < 0` branch always use `tolist(a)`.
3. **Builtin function attributes.** `NativeFunction` gets a nullable `Object module` field. `NativeTypes.fn(PyModule m, ...)`
   sets it to the module's `__name__` object (the same object every time); functions of the builtins namespace report
   `'builtins'`. Attribute lookup on a `NativeFunction`: `__module__` -> the field (None when unset), `__self__` -> the module
   object when known, `__name__`/`__qualname__` unchanged. Put it where `NativeFunction` attributes are resolved today; if
   that is `getattrRaw`, add a helper call, not inline code.
4. **Distinct name objects.** In `NativeTypes.define(module, name, ...)`: store `new String(module)` as the class's module
   name unless the module is `builtins` (one shared constant), and `new String(name)` as its qualified name, so each native
   class has its own two string objects (what the measured pickles show for C types). Check that nothing compares these
   fields with `==` (grep `moduleName ==`, `qualname ==`).
5. **Protocol 0 floats.** Reproduce with `pickle.dumps(1.5, 0)` and `pickle.dumps([1.5], 0)` first (the first works, the second
   does not): find the failing expression in `Lib/pickle.py` `save_float` / `save_list` as pyJVM runs it and fix the runtime
   operation that raises (a `bytes + bytes`-shaped operand error), not `pickle.py`.
6. **Texts.** `ArrayOps` get/set/del with a slice whose member is not an int, not None and has no `__index__`: raise the
   lane's slice text (one helper, `LangVersion.atLeast(3, 15)` picks the wording; if a shared slice-index helper already
   has these texts for lists, call it). `ArrayOps` repeat (`a * n`): an `n` that does not fit a 64-bit signed index raises
   the `OverflowError` text before any size computation, as `imul` does.
7. Not changed: export tracking, `from_buffer` (T8).

### Files

`BufferProtocol.java` (`exportSelf`), `PyRuntime.java` (`memoryview1`, `memoryviewNative`), `ArrayMethods.java` (`reduceEx`),
`ArrayOps.java` (slice index, `mul`), `NativeFunction.java`, `NativeTypes.java` (`fn`, `define`), the runtime file step 5
finds. New `tests/conformance/array_subclass_buffer.py` (`g6_array_subbuffer.py` without its `setrecursionlimit` line);
`tests/conformance/array_export_resize.py` or `array_methods.py`: append section C of `g5_array_misc.py`;
`tests/conformance/pickle_builtin_types.py`: append section B of `g5_array_misc.py` and the first eight lines of
`g7_pickle_memo.py` (opcode lists; the `is` rows are left out except the three `reconstructor` attribute rows).
`JVM_BACKEND.md`: remove the pickle-size and recursion lines from the array gaps.

### Acceptance

`array_subclass_buffer`, `array_export_resize`, `array_memoryview`, `array_methods`, `array_buffers`, `pickle_*`,
`copy*`, `functools*` cases PASS on 315, 314, 313, both OSes; `tests/test_array_exports.py` 5 runs, both OSes (`--timeout
120`); W-min and K-min; methodsize 0 over 8000.

### Review checklist

- A subclass `__buffer__` that does **not** call super is still honoured by `memoryview(s)` (the dispatch in `memoryview1`
  stays first).
- `__release_buffer__` of the subclass called once per view (rows `R calls`).
- `new String(...)` breaking an identity assumption: class lookup by module name, `sys.modules` keys, the import system's
  caches (they must use `equals`).
- `__module__` of functions defined by Python code unchanged; a native function without a module prints `None`, not an error.
- Pickles made before the change still load (the reconstructor is found by name).
- The slice text applied to list or bytearray slices by accident (only if their texts were already these).

---

## T8. ctypes `from_buffer(array)`

**Tier: opus.** Two objects share native memory; the lifetime rule decides between a correct program and a dangling pointer.

### Reference behaviour (measured, `g5_array_misc.py` section A; identical on the three lanes)

`x = (c_int * 3).from_buffer(a)` for `a = array('i', [1, 2, 3])`: `list(x) == [1, 2, 3]`; writes through `x` are seen by `a`
and the reverse; `addressof(x) == a.buffer_info()[0]`; `x._objects` is not None; while `x` lives `a.append(1)` raises
`BufferError: cannot resize an array that is exporting buffers`; after `del x` and a collection the array resizes again.
`from_buffer(array('i', [1, 2, 3]))` for a 16-byte type: `ValueError: Buffer size too small (12 instead of at least 16 bytes)`;
an offset selects later items; a negative offset: `ValueError: offset cannot be negative`; `c_int.from_buffer(array('i',
[5])).value == 5`; a `c_char` array over `array('B')`, a Structure over `array('d')`, `from_buffer(memoryview(array))`, and a
zero-length array type over an empty array all work. `from_buffer(bytearray)` works in CPython too.

### pyJVM today

Measured: every `from_buffer` of an array or of a view of one raises `TypeError: pyJVM cannot share the memory of 'array'
with ctypes; use from_buffer_copy()`. Read: `basics.py` `from_buffer` (lines 149-200) refuses owners whose type's module is
`array` or `mmap` before looking at the buffer, and `_rawffi.raw_address(view)` (`CtypesRawModule.rawAddress`) knows only
views whose source is a `CtypesMem`. Since Q1 T3/T4 an array view is writable and registers an export; `ArrayData.address()`
moves the storage to a native block once and returns its address (what `buffer_info()` uses). `bytearray` has no native
storage (`ArrayList<Byte>`): its refusal stays.

### Design (all decided)

1. `CtypesRawModule.rawAddress`: add the case `view.source instanceof ArrayData arr && view.contiguous()`: `checkReleased()`,
   then `arr.address() + view.start` as unsigned 64. An array that never had storage (`address() == 0`) with a zero-length
   view returns 0; with a non-zero length it cannot occur (a non-empty array has storage).
2. `basics.py` `from_buffer`: remove `'array'` from the early refusal (keep `'mmap'`); the rest of the function already
   checks writability, contiguity and size, takes the address, and stores the memoryview in the result's `_objects` (key
   `'ffffffff'`) or `_objects` itself for a simple type. That stored view **is** the export: it keeps the array locked
   against resizing (Q1 T4) for as long as the ctypes object is reachable, which is what keeps the address valid, because
   `ArrayData` moves its block only when it grows.
3. The view that is stored must be the one whose export is registered on the array: when `obj` is a memoryview the code
   stores `obj` itself (existing lines); when `obj` is the array, `buf` is the registered view. Do not release `buf`.
4. `from_buffer_copy` is not changed. The comment above the refusal and the `PATCHES.md` rows for plan 1.7 are updated; every
   touched line carries `# pyJVM:`.
5. Documented difference (stays): after the ctypes object is dropped without an explicit release, the array stays locked
   until the collector has seen the view, with Q1 T4's "collect first" rule on the next resize; and `from_buffer(bytearray)`
   and `from_buffer(mmap)` are still refused.

### Files

`runtime/pyjvm315/runtime/CtypesRawModule.java` (`rawAddress`), `runtime/pyjvm315/runtime/ctypes/basics.py` (`from_buffer`),
`runtime/pyjvm315/runtime/ctypes/PATCHES.md`, `tests/test_ctypes_pyjvm.py` (the `array.array` row at line 149 now succeeds;
keep the bytearray and mmap rows), new `tests/conformance/ctypes_from_buffer_array.py` (section A of `g5_array_misc.py`; the
`from_buffer(bytearray)` row is left out; the `c_long_Array_3` name row prints `type(memoryview(x).obj).__name__` only on
Windows or uses `c_int` spelled by `ctypes.c_int.__name__`), `tests/test_ctypes_cpython.py` `PINNED` (rerun; add any file
that now passes completely, with three clean runs), `work/n6/ctypes/cpython_tests.md`, `JVM_BACKEND.md` lines 1509-1512 and 1606.

### Acceptance

- `ctypes_from_buffer_array` and the existing `ctypes_*`, `array_*` cases PASS on 315, 314, 313, both OSes.
- `tests/test_ctypes_cpython.py` (both OSes, 3.15 lane child): no pinned file lost, no `hs_err` file; `test_ctypes_pyjvm.py`,
  `test_ctypes_raw.py`, `test_ctypes_threads.py`, `tests/test_array_exports.py` with `--timeout`.
- A stress row in `tests/test_array_exports.py`: 4 threads create and drop `from_buffer` objects of one array for 2 s while a
  fifth appends under `try/except BufferError`; no Java exception, no crash, final length equals the successful appends.
- W-min and K-min; methodsize 0 over 8000.

### Review checklist

- A path where the ctypes object outlives the registered export (the stored view released, or a different, unregistered view
  stored): the array could grow and free the block under a live pointer. Check `c_int.from_buffer` (simple type, `_objects`
  is the view) and a Structure.
- A heap-backed array (never asked for its address) handed to C through a stale `byte[]`: after `address()` every later
  read and write of the array must use the native block (Q1 T3's review item).
- The offset applied twice or not at all (`from_buffer offset` row), and `view.start` ignored for a sliced view.
- A read-only view of an array (`toreadonly()`) still refused with CPython's text.
- `mmap` still refused; nothing else newly accepted.

---

## T9. Byte consumers refuse non-contiguous memoryviews

**Tier: sonnet.** One existing check applied at a list of call sites; the case is the worklist.

### Reference behaviour (measured, `g9_noncontig.py`, `cpy_out\g9_noncontig_31x.out`)

For `m[::2]`, `m[::-1]` (plain, writable, and typed views) and an empty strided view:

- Work on the logical bytes: `bytes(m)`, `bytearray(m)`, `m.tobytes()`, `list(m)`, `m.hex()`, `hash(m)`, `b == m`,
  `array('B', m)`, `memoryview(m)`, `ba[0:1] = m`.
- `BufferError: memoryview: underlying buffer is not C-contiguous`: `bytes.find`, `in`, `startswith`, `replace`, `translate`,
  `codecs.decode`, `codecs.latin_1_decode`, `hashlib` constructors and `update`, `zlib.crc32`/`adler32`/`compress`,
  `binascii.hexlify`/`b2a_base64`, `base64.b64encode`, `struct.unpack`/`unpack_from`, `BytesIO.write`, `BytesIO(m)`, file
  `write`, `os.write`, `socket.send`, `array.frombytes`; `int.from_bytes` on 3.14 and 3.15 (3.13 accepts it).
- `TypeError` with the consumer's own text: `b'x' + m` and `bytes.fromhex(..) + m` (`can't concat memoryview to bytes`),
  `ba += m` (`can't concat memoryview to bytearray`), `ba.extend(m)` (`can't set bytearray slice from memoryview`),
  `b'-'.join([m])` (`sequence item 0: expected a bytes-like object, memoryview found`), `str(m, enc)` (`decoding to str: need
  a bytes-like object, memoryview found`), `readinto`/`recv_into`/`pack_into` (`... must be read-write bytes-like object, not
  memoryview`, wording per lane), `m.cast('B')` (`memoryview: casts are restricted to C-contiguous views`).
- A one-item reversed view is contiguous and accepted everywhere.

### pyJVM today (measured, `pyjvm_313.diff.txt` section `g9_noncontig.py`)

Already refuse: zlib, binascii, base64, struct unpack, `BytesIO.write`/`BytesIO()`, file write, `os.write`, `socket.send`
(they go through `IoUtil.bytesLike`, which has the check). **Accept and use the bytes**: `bytes +`, `bytearray +=`,
`bytes.join`, `find`, `in`, `startswith`, `replace`, `translate`, `bytes.fromhex(..) +`, `str(m, enc)`, `codecs.decode`,
`latin_1_decode`, `array.frombytes`, and for a writable strided view `struct.pack_into`, `BytesIO.readinto`,
`BufferedReader.readinto`, file `readinto`, `socket.recv_into` (they write through the stride). `hashlib` refuses with the
wrong error (`TypeError: object supporting the buffer API required`). Unrelated rows of the probe that also differ and are
**not** part of this ticket: `int(m)`, `float(m)`, `compile(m, ...)`, the 3.13 wording of the `readinto` text for a
read-only view, `bytearray.__setitem__` (T6).

### Design (all decided)

1. One check, already in the tree: `IoUtil.bytesLike` line 45 and `BufferProtocol.copy(obj, SIMPLE, true)`. Add
   `static void PyMemoryView.requireContiguous(Object o)` that throws the `BufferError` text when `o` (after
   `NativeSubclass.unwrap`) is a `PyMemoryView` that is not `contiguous()`, and make `IoUtil.bytesLike` use it.
2. Call it (or switch the site to `IoUtil.bytesLike`) at the argument conversion of each consumer in the "accept" list:
   bytes and bytearray `find`/`index`/`count`/`rfind`/`rindex`/`in`/`startswith`/`endswith`/`replace`/`translate`/`split`
   family/`strip` family/`partition` (one shared argument helper in `BytesSupport` if there is one; `PyRuntime.requireBytesLike`
   line 2257 gets the check), `Codecs.bytesOf` (line 145), `HashArgs.bytes` (line 51, replacing its TypeError for this
   case), `ArrayMethods.frombytes`, `int.from_bytes` for 3.14 and later only.
3. Consumers that reword the error: `bytes + m`, `bytearray += m`, `bytearray.extend(m)`, `str(m, enc)` use
   `BufferProtocol.copyOr(obj, before, after)` semantics (line 156: any buffer error becomes `before + typename + after`);
   route the memoryview payload case through the same rule so a strided view gives the measured TypeError; `bytes.join`
   raises its `sequence item N: expected a bytes-like object, memoryview found`.
4. Writers (`readinto`, `recv_into`, `pack_into`): the writable-buffer helper they share (`BufferProtocol.acquireWritable`
   already returns null for a strided PEP 688 view) must treat a strided `PyMemoryView` payload as "not a read-write
   bytes-like object" and raise the consumer's existing TypeError text.
5. The consumers in the "work on the logical bytes" list are not touched. Typed views: the same rules (contiguity is about
   the stride, not the format).
6. Anything of the case that still differs and is not a contiguity decision is left out of the case and listed in the
   HANDOFF note.

### Files

`PyMemoryView.java`, `IoUtil.java`, `PyRuntime.java` (`requireBytesLike`, the `+`/`+=` bytes paths), `BytesSupport.java`,
`Codecs.java`, `HashArgs.java`, `ArrayMethods.java`, `StructModule.java` (`pack_into`), `IoBuffered.java` / the `readinto`
helper, the socket `recv_into` helpers (`PosixSocketIo.java` on Linux, the Windows counterpart: each OS's own file only).
`tests/conformance/memoryview_noncontiguous.py` (exists): append `g9_noncontig.py`'s rows for the consumers above over the
eight view shapes, with `sys.version_info` guards for `int.from_bytes` and the lane-worded texts; no socket rows unless
`socket.socketpair()` rows already exist in a case on both OSes. `JVM_BACKEND.md`: remove the "byte consumers accept a
non-contiguous memoryview" gap.

### Acceptance

`memoryview_noncontiguous`, `memoryview_core`, `array_memoryview`, `bytes_*`, `bytearray_*`, `hashlib*`, `codecs*`,
`struct_*`, `io_*`, `socket_*` cases PASS on 315, 314, 313, both OSes; W-min and K-min; methodsize 0 over 8000.

### Review checklist

- A contiguous view (`m[2:6]`, a one-item reversed view, a cast view) newly refused anywhere.
- An empty strided view: CPython refuses it for the `BufferError` consumers (rows `empty step2`); match the rows, do not
  special-case length 0.
- The check placed after the bytes were already copied or, for writers, after a partial write.
- PEP 688 exporters (`__buffer__` classes) still take `BufferProtocol.copy` first and keep their texts.
- Linux-only or Windows-only socket files edited on the wrong side (`tests/test_import_runtime.py`).

---

## T10. `sqlite3_types` case: close the leaked connection

**Tier: haiku.** One row of one test file.

### Reference behaviour (measured, `g4_sqlite_warn.py`, `g4_sqlite_warn_31x.out`; identical on the three lanes)

A connection that is dropped without `close()` is collected by the cyclic collector, not at once, and its
`ResourceWarning: unclosed database in <sqlite3.Connection object at 0x...>` is delivered to whatever `warnings` context is
active when a collection happens to run. So the case's row at line 235 (a temporary `sqlite3.connect(...)` inside a lambda,
never closed) plants a warning that a later `t()` step may record, on CPython as well as on pyJVM; pyJVM passes the probe.
The flake is in the case, not in the runtime.

### Decision

Close the connection (not "record only the step's own warnings": a warning raised by a collection during a step cannot be
told from the step's own).

### Design

`tests/conformance/sqlite3_types.py` line 235: replace the lambda by a helper defined just above it,

```python
def decl_only_names():
    c = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
    try:
        return [x[0] for x in c.execute("select 1 as \"x [myt]\"").description]
    finally:
        c.close()
```

and `t("detect_types only DECLTYPES keeps names", decl_only_names)`. It is the only connection of the file that is never
closed (`con`, `cd`, `cdt`, `cdc`, `other` are closed at lines 299, 332, 387; line 245 raises before a connection exists).
Check the other `sqlite3_*.py` cases for the same shape (`grep -n "sqlite3.connect(" tests/conformance/sqlite3_*.py`, look for
a `connect(` inside a `lambda` or without a later `close()`), and fix each the same way.

### Acceptance

`sqlite3_types` on Windows 3.13: 20 runs in a row PASS (it failed 1 in 5 and 3 in 10 before); one PASS on each other lane and
on Linux; the other `sqlite3_*` cases PASS once on the three lanes on both OSes.

### Review checklist

The row's printed text is unchanged; no `gc.collect()` or warning filter was added to hide the warning.

---

## T11. Docs, queue marks, full gates, PR

**Tier: sonnet.** Mechanical but it reads logs and must not overstate.

- `JVM_BACKEND.md`: the `math` section (sumprod), the free-threading section (iterator guarantees and the measured cost
  table of T2 and T4), the memoryview gaps (non-contiguous consumers), the array and ctypes sections (`from_buffer(array)`,
  what is still refused), the iterator type names, the lambda scoping fix; every gap line that a ticket closed is removed
  and every difference a ticket decided to keep is listed.
- `work/queue.md`: mark items 5, 6, 7 done with the date and the PR number; add the open findings the tickets recorded
  (operator TypeError texts, `dir()` of builtin types, anything left out of a case) as a new item list under Q1 or as a
  note, in the owner's wording style. `HANDOFF.md`: one closing entry.
- Full gates once on the final head, both OSes (the set of the 2026-12-10 entry: conformance on three lanes, pytest with
  `PYJVM_REQUIRE_CTYPES_TEST=1`, strict, methodsize), each with its overall timeout and under an exclusive run lock
  (`$env:PYJVM_LOCK_EXCLUSIVE='1'`); compare with that entry's numbers: every lane gains the new cases and loses none;
  `compare.py` problems 0 on both OSes; `sqlite3_types` on Windows 3.13 passes in the full run.
- Then the PR `followups` -> main.
- Review checklist: every number in the docs is in a log of this run; no claim about aarch64, macOS or CI.

---

## T12. `bytearray`: BufferError on resize while exported (added 2026-12-11)

Found by the T6 review: with `m = memoryview(ba)` alive, `ba.append`, `ba.extend`, `ba += b'x'`, `ba *= 2`, `del ba[0]`, slice
assignment that changes the length, `ba.__iadd__`, `ba.__imul__`, `ba.__delitem__`, `ba.clear()`, `ba.pop()`, `ba.remove()`,
`ba.insert()` all succeed on pyJVM; CPython raises `BufferError: Existing exports of data: object cannot be re-sized`.
`PyByteArray` has no export tracking (`PyRuntime.java` around line 909 only checks `ba += ba`).

Design (decided): copy Q1 T4's `array.array` design (`ArrayData.prepareResize`; see that HANDOFF entry and `JVM_BACKEND.md`):
a weak export registry on `PyByteArray` that `memoryview(ba)`, `__buffer__` and every other exporter register in, released on
`m.release()`/context exit; before a resize, if an unreleased export remains, run `System.gc()` outside the monitor, purge, then
recheck and mutate under the bytearray's monitor; no Python code runs under the monitor. Every resize site gets the check
(PyByteArrayMethods, PyRuntime iadd/imul/setitem/delitem slices, NativeSubclass, IoBytes, StructModule: grep for
`data.add`/`remove`/`clear`/`addAll`/`subList` on bytearray storage). Size-preserving writes stay allowed. Measure CPython's
exact message per lane first. Decide by measurement whether `BytesIO(ba)` and `bytes.join` export.

Acceptance: new case `bytearray_export_resize.py` (every resize method above, with a live view, a released view, a view in a
`with`, a view dropped without release, nested views) passes on 315/314/313 on both OSes; `array_export_resize`,
`bytearray_*`, `memoryview*`, `inplace_method_attributes` still pass; 20 repeat runs of the new case on 3.13 each OS.

Review checklist: false BufferError after a view was dropped (the GC step), resize under the monitor racing another thread,
Python code under the monitor, a missed resize site, export counting of views of views and slices, cost of the check on the
no-export path.

## T13. Windows single-threaded list-comprehension cost of T4 (added 2026-12-11)

Owner decision: T4 was merged with a measured +5-7% Windows single-threaded list-comprehension cost (`perf_iter_t4.py`, best
and median of 10, alternating order, against `051692d`; Linux +1.7%). The T4 reviewer showed it is not in `PyListIterator.step`
or in `iterStep` dispatch (both reverted: no change). Bisect the T4 diff of `PyRuntime.java` (and the other changed files) with
the same benchmark to find the change that costs it, then remove the cost without changing behaviour. Acceptance: ST
comprehension within 3% of `051692d` on Windows (best of 10, ABBA), no other row worse, all T4 cases still pass. If no fix exists,
report the cause and the numbers; the lead brings it to the owner.

## Owner answers (2026-12-10)

1. T1: match each OS's CPython (32-bit accumulator on Windows, 64-bit on Linux). As planned.
2. T2: the code-generator change is accepted. As planned.
3. T4: fix all unnamed/unsafe builtin iterators. As planned.
4. T6 `dir()`: not asked; lead's default: not in this group, queued as a new item after Q1.
5. T8: not asked; lead's default: arrays only, `from_buffer(bytearray)` stays refused. As planned.
6. T7: yes, byte-equal pickles (own name string objects per native class). As planned.

## Questions for the owner (each changes a design above)

1. **T1, per-OS results.** CPython's `sumprod` depends on the width of a C long, so 54 of the 40,000 `wide` inputs give a
   different float on Windows and on Linux (for example `sumprod([2**31, 0.1, 0.1, 0.1], [1, 3.0, 3.0, 3.0])`). The plan
   reproduces each OS's CPython exactly (32 bits on Windows). Say so if pyJVM should instead behave the same on both OSes
   (64 bits everywhere), which fails those inputs on the Windows lanes.
2. **T2, the code generator.** The chosen speed design changes the loop code every compiled class contains (all caches and
   shipped jars rebuild; old class files keep working through the retained `iterHasNext`/`iterNext`). If a code-generator
   change is not wanted in this group, the alternative is the owner-thread fast path in `PyListIterator` only (smaller,
   expected to win back less than half of the slowdown, and the other iterator classes then get claims without a speed fix).
3. **T4, scope.** The queue asks for the name of the memoryview iterator; the probe shows that about twenty builtin iterator
   kinds have no name, no `__next__` attribute and a Java `repr`, and that tuple, range, str, bytes, memoryview, dict and
   `reversed` iterators lose or duplicate elements when two threads share one. The plan fixes all of them in T4 because the
   same new classes solve both. Say so if T4 should be cut to the memoryview iterator's name only (the shared-iterator
   failures of the other kinds then stay open and go to the queue).
4. **T6, `dir()`.** `dir(bytearray)` lists 6 names on pyJVM and 90 on CPython, and the other builtin types are the same. The
   plan fixes calling the special methods, not `dir()`. Say so if `dir()` of the builtin types should be a ticket of this group.
5. **T8, bytearray.** `from_buffer(bytearray)` stays refused (a bytearray has no native storage). Confirm that only arrays are
   wanted here.
6. **T7, name objects.** To make pickles byte-equal to CPython's, each native class gets its own string objects for
   `__module__` and `__qualname__` (so `array.array.__module__ is array.__name__` becomes False, as in CPython). Say so if
   byte-equal pickle sizes are not worth that change; the size rows then leave the case.
