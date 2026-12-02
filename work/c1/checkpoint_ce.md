# C1 checkpoint C-E (after waves D-E)

**Tree:** `c1` at `22c9653`. Tickets 10, 11, 12, 13, 13b and 14 have merged since C-C (`4dab6ad`).

**When:** 2026-12-02.
- Linux: 04:51 to 06:09.
- Windows: 06:09 to 07:15.

Every step took the exclusive run lock and ran under its own timeout, one after another. Nothing hung, and the JVM watch reported no JVM past 32 minutes.

**Scripts:**
- Linux: `E:\pyjvm-work\c1\cc\lfull.sh` + `gate_step.sh`, run on clone `~/pyjvm-c1-A`.
- Windows: `E:\pyjvm-work\c1\ce\wfull.ps1`, run on worktree `wt-c1-A`. It is C-C's script with its own log directory and lock label.

**Comparison:** C-C's `compare.py`. It matches each case by name against `work/c1/baseline_cases.tsv` and counts the 15 directory cases separately.

**Logs:**
- Linux: `~/pyjvm-work/logs/pyjvm-c1-A-22c9653/`, copied to `E:\pyjvm-work\c1\ce\linux2\`, with `compare.txt`.
- Windows: `E:\pyjvm-work\c1\ce\wlogs\`, with `compare.txt`.
- First Linux run (see below): `E:\pyjvm-work\c1\ce\linux\`.

## First run: a regression, fixed by ticket 13b

The first Linux run was on `b07e940`, after ticket 10 merged. `code_object_flags` passed at C-C but failed on all three lanes in that run:
- **Cause:** ticket 13 made user `__setattr__` hooks run, so mock's `NonCallableMock.__setattr__` now runs. With `spec_set=types.CodeType`, that hook rejects names missing from `dir(CodeType)`. pyJVM listed no `co_*` names there, so `AsyncMock`'s `code_mock.co_flags = ...` failed.
- **Assessment:** ticket 13's behaviour matches CPython; it exposed an older gap in `dir()`.
- **Fix:** ticket 13b (`d11b723`, `8a1b3b7`) gives the code type CPython's `dir()` names and adds case `code_type_dir`. It had a fresh review and fix round.
- **Verification:** this checkpoint was then rerun in full on the final tree, `22c9653`. The tables below come from that rerun.

## Strict lane cache (C1-F8)

`work/n0/linux_gates.sh` keeps strict units per clone (`strict-units-<clone>`, `strict-build-<clone>`). Its `step()` skips any step whose log already ends in DONE.
- On the first C-E run, the strict lane printed "skip strict (done)" and reused cached results.
- For the rerun, the cache directories and the old `strict.log` were moved aside (`*.ce1-b07e940`).
- The strict lane then ran fresh, ending at 06:09 with 808 PASS.

C1-F8 in `work/c1_plan.md` section 7 records the fix this needs: before each checkpoint, move the cache and stale logs aside.

## Totals

| OS | Gate | C-E | C-C | Baseline |
| --- | --- | --- | --- | --- |
| Linux | pytest (full) | 243 passed, 3 skipped (21:17) | 243 / 3 | 236 / 3 |
| Linux | methodsize | 5691 methods, 0 over 8000 bytes | 5606, 0 over | 5459, 0 over |
| Linux | 3.15 | 446 passed, 3 failed, 3 skipped | 437 / 3 / 3 | 423 / 3 / 3 |
| Linux | 3.14 | 432 passed, 2 failed, 18 skipped | 423 / 2 / 18 | 409 / 2 / 18 |
| Linux | 3.13 | 423 passed, 2 failed, 27 skipped | 414 / 2 / 27 | 400 / 2 / 27 |
| Linux | strict (3.15) | PASS 808, FAIL 0, ERROR 0 | PASS 808 | PASS 808 |
| Windows | pytest (full) | 138 passed, 111 skipped (13:06) | 138 / 111 | 138 / 104 |
| Windows | methodsize | 5691 methods, 0 over 8000 bytes | 5606, 0 over | 5459, 0 over |
| Windows | 3.15 | 449 passed, 0 failed, 3 skipped | 440 / 0 / 3 | 426 / 0 / 3 |
| Windows | 3.14 | 434 passed, 0 failed, 18 skipped | 425 / 0 / 18 | 411 / 0 / 18 |
| Windows | 3.13 | 425 passed, 0 failed, 27 skipped | 416 / 0 / 27 | 402 / 0 / 27 |

`compare.py` reports `problems: 0` for all six lane runs.

## Comparison with the baseline, by case name

**Regressions:** on every lane of both systems, no case that passed at the baseline fails or is missing, and no case changed status.

**Failing sets:** exactly the baseline's.
- Linux 3.15: `socket_posix_names`, `time_struct_time_and_strftime`, `zlib_streams`.
- Linux 3.14 and 3.13: the first two of those.
- Windows: none.

**Directory cases:** all 15 pass on every lane and system.

**New cases:** all 23 cases new in C1 pass on all three lanes on both systems. That is C-C's 14 plus the 9 below:

| Case | Ticket | Windows |
| --- | --- | --- |
| `pickle_default_reduce` | T10 (6b98369) | portable, passes |
| `generator_names`, `default_reprs` | T11 (d3416d1) | portable, pass |
| `descriptor_subclass_init`, `type_call_keywords`, `class_keywords_rejected` | T12 (7d6fbba) | portable, pass |
| `attr_hooks_setattr_delattr` | T13 (407e14f) | portable, passes |
| `code_type_dir` | T13b (d11b723) | portable, passes |
| `warnings_native_frame` | T14 (f014658) | portable. It tests 3.13 only and prints the same skip line as CPython on 3.14+, where `warnings.warn` is the Python implementation. |

**pytest:** both systems have the same counts as at C-C. Waves D-E added no pytest files.

## Windows changes (owner Q6)

**No change in baseline results.** Every Windows case that passed before still passes, and a pass means the output equals the lane's CPython. So no existing Windows case changed its output.

**No `Windows*` file changed in C1:** `git diff 0cc3f40~1 HEAD -- runtime/pyjvm315/runtime/Windows*` is empty.

**The wave D-E fixes are all portable.** They change object-model behaviour that both systems share. Each reaches Windows only through the new cases above, which pass against CPython on Windows 3.13-3.15:
- T10: object `__reduce_ex__`, `__reduce__` and `__getstate__`.
- T11: generator `__name__`/`__qualname__` and the default reprs.
- T12: descriptor subclasses and type-call keywords.
- T13: user `__setattr__`/`__delattr__` and `__repr__` hooks.
- T13b: `dir()` of the code type.
- T14: warnings stack levels skip native frames.

**Each ticket's HANDOFF entry** gives the before and after behaviour and the CPython reference.

**POSIX isolation:** `test_windows_never_loads_posix_ffm` passed again in the Windows pytest run.

## Verdict

C-E passes. Waves F (T15, T16, T17), G (T19) and H (T18 with C-full) may start.
