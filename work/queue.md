# pyJVM work queue

The owner's order of work after N6 (set 2026-12-08). Work top to bottom. Each group gets a ticket plan (`/team` flow), one branch, a push after each ticket, and a PR to main when the group is done. Mark an item done with the date and the PR.

## Q1: N6 ctypes follow-ups (branch `followups`)

Open items left by N6 and ticket 21; details in the last HANDOFF entries and `JVM_BACKEND.md` (ctypes section).

1. **CArgObject type identity (P3).** CPython `test_numbers` `test_byref` and `test_from_param` fail because pyJVM's `byref()`/`from_param` results do not have CPython's `CArgObject` type. Needs a redesign of the argument objects in `runtime/pyjvm315/runtime/ctypes/`. Done when `test_numbers` passes and is pinned in `tests/test_ctypes_cpython.py` on both OSes.
2. **`float()` of a huge int.** The runtime returns `inf`; CPython raises `OverflowError("int too large to convert to float")`. Also check `int.__float__`, `float(x)` with `__index__`, arithmetic that converts (`int / int`, `math` functions) against CPython 3.13-3.15.
3. **Array buffer exports.**
   - A memoryview of an `array.array` must report the array's item format and itemsize, not `'B'`.
   - Resizing an array while a buffer is exported must raise `BufferError("cannot resize an array that is exporting buffers")`, as CPython does (append, extend, insert, pop, remove, slice resize, `+=`, `*=`, frombytes, fromlist, clear).
4. **`threading_imports` race on 3.13 Linux.** About 2 failures in 30 runs, predating N6 (seen on base 6bb9378). Find the race and fix it; done when 100 runs pass.

5. **Exact `math.sumprod` port.** pyJVM's `sumprod` with ints beyond 64 bits mixed with floats matches CPython on about 97.5% of random inputs (Q1 T2 review, `E:\pyjvm-work\q1\t2r\sp.py`); the rest comes from CPython's int and float fast-path accumulators (`math_sumprod` in `Modules/mathmodule.c`). Port that algorithm exactly; done when the random sample matches 100% on 3.13-3.15.

## Q2: Phase 4, native module replacement layer

See `ROADMAP.md` (Phase 4) and `NATIVE_EXTENSIONS_PLAN.md`.

1. **Module audit.** Check every Tier A-D module in the roadmap table against the Phase 4 exit gate (imports, own `Lib/test` file meets the pass-rate floor; Tier E raises a clear `ImportError`). List the gaps as tickets.
2. **Native extensions, M1 (first Rust module):** R1-01 (lead-run), R1-02, R2-02, R2-03, R2-04, R3-01. R2-01 is done.
3. **M2 (PyO3 parity):** R1-03, R1-04, R2-05, R2-06, R2-07, R3-02, R3-03.
4. **M3 (first C extension):** C-01 onward, after R2-02 and R2-07.
5. **M4-M6** as the plan orders them (abi3 wheels, C and Cython from source, integration).

## Q3: Phase 5, full Lib/test execution

See `ROADMAP.md` (Phase 5).

1. libregrtest running on pyJVM itself.
2. Tag files `tools/regrtest_tags/<module>.txt` (test id, status, reason, ticket); a tag without a reason or ticket fails.
3. Nightly full run with per-module pass rates; PR runs use touched modules plus a smoke set.
4. The ratchet: a test passing on main that fails on a PR blocks the merge.
5. Weekly triage of the top 20 failure groups into tickets.
6. Exit gate: 95% of non-`impl-detail` tests across Tier A-D modules, 100% on the language and builtin core.

Note: CI is down (no `workflow` scope on the token, Actions storage used up), so CI-based items run locally until that is fixed.
