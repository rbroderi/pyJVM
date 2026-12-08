# N6 ctypes ticket 18: threads, lifetime and stress

The tests are `tests/test_ctypes_threads.py`, one pytest item per section (`test_stress[<section>]`).
Each item runs one JVM with its own timeout, cwd and `-XX:ErrorFile`, and fails if an `hs_err*` file appears.
`PYJVM_CTYPES_STRESS_LOOPS=10` runs each section 10 times inside the item, and `PYJVM_CTYPES_STRESS_LOG`
collects the INFO lines quoted below. Everything goes through `ctypes` and the Rust `pyjvm-testlib`.

## Sections

| Section | What it does | Timeout per JVM run |
| --- | --- | --- |
| types | 16 threads (a barrier start), 10 rounds: `c_int * 7`, `S * 3`, `POINTER(S)`, `POINTER(Tag)`, `CFUNCTYPE(...)` at once | 300 s |
| calls | 16 threads x 1500 x (strlen, `pyjvm_testlib_apply` with a callback, `pyjvm_testlib_set_errno` + its own `get_errno`), qsort every 100 | 300 s |
| loader | 16 threads race `LibraryLoader(CDLL)` attributes and `lib.strlen`; the caches must be stable after the race | 300 s |
| gcthread | 4 workers x 10000 `pyjvm_testlib_call_on_thread(CB)` (callback on a foreign thread) while the main thread loops `gc.collect()` | 300 s |
| million | 1,000,000 iterations of `strlen(c_char_p(b"hello"))` and `tsum(byref(c_int(...)), 4)`, 10 samples of heap and `_live_blocks()` | 900 s |
| structdrop | 1000 structures holding a callback and a pointer, dropped; `_live_closures()` must fall back to the base | 300 s |
| keepalive | a kept callback, 100 collections with junk callbacks in between, called by `apply` and `call_on_thread` after each | 300 s |

No section skips: a timeout is a failure.

## Results

| Run | Result | Wall time |
| --- | --- | --- |
| Windows 3.15, 10 loops | 7 passed | 1444.9 s |
| Windows 3.14, once | 7 passed | 175 s |
| Windows 3.13, once (after the POINTER fix) | 7 passed | 151 s |
| Linux 3.15, 10 loops | 7 passed | 1404.7 s |
| Linux 3.14, once | 7 passed | 165.4 s |
| Linux 3.13, once | 7 passed | 156.7 s |

No `hs_err*` file appeared in any run.

Times per section and loop (Windows 3.15 x10 / Linux 3.15 x10):

| Section | Windows | Linux |
| --- | --- | --- |
| types | 0.4-0.6 s | 0.4 s |
| calls | 1.5-1.7 s | 1.6-1.8 s |
| loader | 0.1-0.2 s | 0.2 s |
| gcthread | 5.6-6.5 s, 13-15 collections | 4.6-5.5 s, 11-13 collections |
| million | 64.9-77.0 s (62.1-74.1 us per call of the loop body) | 67.5-70.2 s (64.6-67.3 us) |
| structdrop | 15.4-15.5 s | 15.0-15.1 s |
| keepalive | 44.8-45.2 s | 42.8-42.9 s |

3.13 and 3.14: million 59.8 us and 66.3 us per iteration on Windows, 63.9 us and 70.6 us on Linux; other
sections within the 3.15 ranges.

Million calls, every lane and OS: `_live_blocks()` over the base peaks at 435-4293 blocks between collections
and is 0 after the poll (gc.collect plus 50 ms sleeps, bound 10 s); used heap over the base stays at
0.1-0.3 MB at all 10 samples and at the end (bound 32 MB). No growth with the iteration count.

Structdrop: 2 closures over the base just before the poll (not yet collected), 0 after it, on every run.

## Races found and fixed

1. Array types (`runtime/ctypes/array.py`, `create_array_type`). 16 threads asking for `c_int * 7` at once got
   up to 16 different types: the cache check and the store are separate steps. Fixed with a lock around
   `ARRAY_CACHE.setdefault`, so the first type stored wins and every racing thread returns it, as CPython does
   (it fills this cache in C under the GIL). The type is still built outside the lock. After the fix:
   `array: 0` extra types in every run.
2. 3.13 `POINTER` (`runtime/ctypes/pointer.py`, the 3.13 branch only). Same shape and the same up-to-16 types;
   same fix with `_pointer_type_cache.setdefault` under a lock. After the fix: `pointer: 0` on 3.13.

Neither lock is held around a foreign call. No Java changed.

## Expected differences (not races to fix)

- 3.14+ `POINTER` and every lane's `CFUNCTYPE` are Python code in `Lib/ctypes` on CPython too, with an
  unlocked check-then-store, so racing threads can get different but equivalent types there as well. The test
  only requires that every type handed out works and that the cache ends with one of them. Extra types per 10
  rounds: pointer 77-105 (Windows) / 42-63 (Linux) on 3.14+, 0 on 3.13; function 68-97 / 35-64.
- `LibraryLoader.__getattr__` and `CDLL.__getattr__` are unlocked on CPython as well (CPython 3.15 showed
  28 extra libraries and 40 extra function objects in the same test). pyJVM: 33-77 libraries and 79-138
  function objects per 10 rounds. Again only stability after the race is required.

## Runtime observation (not fixed here)

In straight-line code a pyJVM frame keeps the object made at every call site reachable until the frame
returns, not just the last one: `del` or rebinding the name does not free it. Three rebinds of
`c = CB(...)` followed by `del c` leave 3 closures live, and `__del__` of plain objects made that way runs only
after the frame returns. Inside a loop the call site's slot is reused, so earlier iterations' objects are freed
(ten `CB(...)` in a loop followed by `del` leave no extra closure, and five plain objects made in a loop all
have `__del__` run before the frame returns).
The review probes are `E:\pyjvm-work\n6\ctypes\t18\review\probe_frame.py` and `probe_frame2.py`.

This affects user code that expects `del cb` to free a callback's closure (its native thunk) while the
function that made it is still running, for example a long-running main function that makes and drops
callbacks in straight-line code. The first structdrop version measured the drop inside the creating frame and
saw 1 (sometimes 15) closures left; the section now does the work in a helper and polls after it returns.
This is general runtime behaviour, outside the files ticket 18 may change.

## Not verified

- CPython was compared only for the loader counts, only on 3.15. The 3.14+ POINTER/CFUNCTYPE race on CPython
  follows from its `Lib/ctypes` source (unlocked check-then-store), not from a measured run of this test.
- The unlocked first read of `ARRAY_CACHE` / `_pointer_type_cache` before the lock relies on pyJVM dict
  operations being individually thread-safe; that is assumed from the runtime's synchronized dict, not
  tested on its own.
- Only the 3.15 lane ran 10 loops; 3.13 and 3.14 ran once per OS.
