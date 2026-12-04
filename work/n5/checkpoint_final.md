# N5 final N5-full (ticket 8)

**Tree:** branch `n5-t8` cut from `n5` at `db89808` (tickets 0-7 and 6b merged; all seven iso2022 codecs enabled), plus the uncommitted ticket 8 documents (`JVM_BACKEND.md`, `STDLIB_STATUS.md`, `tools/stdlib_manifest.json`, this file). The same diff was applied to the WSL clone `~/pyjvm-n5-A` (the regenerated files there have the same SHA-256 as the copies in the Windows worktree), so both OSes ran identical content.

**When:** 2026-12-02 evening to 2026-12-03 early morning.
- Status regeneration (WSL): 21:25 to 21:47 (3.13 lane 10 min, 3.15 lane 12 min).
- Linux N5-full: 21:47 to 23:09.
- Windows N5-full: 23:09 to 00:22.

Every step took the exclusive run lock (all three slots) and ran under its own timeout, one after another. Nothing else ran at the same time. Nothing hung, but several steps were slower than C1's: Windows pytest 18:30 against 13:11 (1.4x), Windows 3.15 21.3 min against 12.5 (1.7x), Linux lanes 18.9 / 14.8 / 14.7 min against 6.3 / 8.9 / 9.0 (Linux 3.15 at 3.0x); Linux pytest 22 min against 21, strict 11 min. The likely reason is that every lane here ran with cold caches, while C1's checkpoint marks only its strict lane as fresh. The JVM watch saw no JVM past 32 minutes.

**Scripts** (copies of C1's, paths changed to the N5 slots; the C1 copies are untouched), in `E:\pyjvm-work\n5\t8\`:
- Linux: `lfull.sh` + `gate_step.sh` on `~/pyjvm-n5-A`. Before the run the old conformance caches (`bc-`/`c-pyjvm-n5-A-conf-*`) were moved aside (`*.pre-t8`), so the lanes ran with cold caches. The strict directories did not exist, so the strict lane ran fresh.
- Windows: `wfull.ps1` on `wt-n5-A`; the old caches `E:\pyjvm-work\n0\bc-wt-n5-A-*` and `c-wt-n5-A-*` were moved aside (`*.pre-t8`) first.
- Status regeneration: `stdlib8.sh` (own session, exclusive lock, `-j 1`, fresh `--work` outside the repo, `all` on each lane, then `manifest` and `report`; full runs, no `--only`).

**Comparison:** C1's `compare.py`, by case name against `work/c1/baseline_cases.tsv`.

**Logs:** Linux `E:\pyjvm-work\n5\t8\linux\` (from `~/pyjvm-work/logs/pyjvm-n5-A-db89808/`), Windows `E:\pyjvm-work\n5\t8\wlogs\`, each with `compare.txt`.

## Totals

| OS | Gate | N5 final | C1 final | Baseline |
| --- | --- | --- | --- | --- |
| Linux | pytest (full) | 245 passed, 27 skipped (22:21) | 244 / 3 | 236 / 3 |
| Linux | methodsize | 5763 methods, 0 over 8000 bytes | 5718, 0 over | 5459, 0 over |
| Linux | 3.15 | 453 passed, 3 failed, 3 skipped | 450 / 3 / 3 | 423 / 3 / 3 |
| Linux | 3.14 | 439 passed, 2 failed, 18 skipped | 436 / 2 / 18 | 409 / 2 / 18 |
| Linux | 3.13 | 430 passed, 2 failed, 27 skipped | 426 / 3 / 27 | 400 / 2 / 27 |
| Linux | strict (3.15) | PASS 808, FAIL 0, ERROR 0 | PASS 808 | PASS 808 |
| Windows | pytest (full) | 139 passed, 136 skipped (18:30) | 138 / 112 | 138 / 104 |
| Windows | methodsize | 5763 methods, 0 over 8000 bytes | 5718, 0 over | 5459, 0 over |
| Windows | 3.15 | 456 passed, 0 failed, 3 skipped | 453 / 0 / 3 | 426 / 0 / 3 |
| Windows | 3.14 | 441 passed, 0 failed, 18 skipped | 438 / 0 / 18 | 411 / 0 / 18 |
| Windows | 3.13 | 432 passed, 0 failed, 27 skipped | 428 / 1 / 27 | 402 / 0 / 27 |

`compare.py` reports `problems: 0` for all three Linux lanes and all three Windows lanes.

## pytest

The default pytest gains exactly what ticket 7 predicted: one passed and 24 skipped on each OS.
- The new tests are all in `tests/test_cjk_sweep.py` (275 tests collected against 250 before): the one that passes by default is the `iso2022.bin` count check, and the 24 skipped are the sweeps that run only with `PYJVM_CJK_FULL=1`.
- Linux: 245 passed, 27 skipped (C1: 244 / 3). Windows: 139 passed, 136 skipped (C1: 138 / 112).
- The full sweeps were not part of this gate; they ran in ticket 7 (all 25 pass on both OSes and three lanes, 243-363 s per lane).

## Comparison with the baseline and C1 final, by case name

**Regressions:** none. No case that passed at the baseline or at C1 final fails or is missing, on any lane of either system.

**Changed results against C1 final:**
- **Three new cases, passing on all six lane runs (three lanes on each OS):** `codecs_iso2022_basic`, `codecs_iso2022_incremental`, `codecs_iso2022_stream` (ticket 6; the jp_2004 and jp_3 sections run since ticket 5). Each lane's count rises by 3 against C1 final; this accounts for every increase in the table except the 3.13 rows below.
- **`threading_imports` on 3.13 passed on both OSes** (C1 final failed it on both with the known race, so Linux 3.13 went from 3 failed to 2 and Windows 3.13 from 1 failed to 0). This is not a change by N5: nothing in N5 touches threads or import locking. The race is intermittent (C1 measured 10 of 10 passes when run alone), so no rerun was needed: the case never failed in this run.
  - Linux 3.13: 426 + 3 new + 1 race case = 430. Windows 3.13: 428 + 3 + 1 = 432.
- **No other case changed result.** The failing sets are exactly C1 final's:
  - Linux 3.15: `socket_posix_names`, `time_struct_time_and_strftime`, `zlib_streams`;
  - Linux 3.14 and 3.13: the first two;
  - Windows: none.

**Directory cases:** all 15 pass on every lane and system.

**New cases since the baseline:** 30 on every lane of both systems (C1's 27 plus the three above), all passing.

**Windows behaviour:** no `Windows*` file changed in N5, and `test_windows_never_loads_posix_ffm` passed within the Windows pytest. The three new cases are portable and pass against CPython on Windows 3.13-3.15.

## Status regeneration (`STDLIB_STATUS.md`, `tools/stdlib_manifest.json`)

Regenerated in WSL only, full runs, fresh `--work` outside the repository (`~/pyjvm-work/n5/t8/stdlib`), reference interpreters 3.13.18 and 3.15.2, module counts unchanged (548 on 3.13, 609 on 3.15). Bytes were copied back to the Windows worktree exactly (SHA-256 `1c46da34...` for the report, `182135d2...` for the manifest); the committed files, the index and the Windows working copies all use LF (`git ls-files --eol`: `i/lf w/lf`), so the diff is identical on both sides.

**Manifest diff: 7 lines (+7/-7), the 7 `encodings.iso2022_*` rows (14 lane entries) and nothing else.** Each of `iso2022_jp`, `_jp_1`, `_jp_2`, `_jp_2004`, `_jp_3`, `_jp_ext`, `iso2022_kr` went from `compiles` / `runtime-error: LookupError: no such codec is supported.` to `smoke` on both lanes.

**Report diff (consequences of those rows):**
- Lane summary: `smoke` 434 to 441 (3.13) and 449 to 456 (3.15); `compiles` 85 to 78 and 127 to 120.
- The "7 modules, LookupError: no such codec" blocker line disappears from both lanes' top-blocker tables. The entries below it move up: 3.13 now shows `venv.__main__` (`SystemExit: 2`, one module) and 3.15 shows `encodings.oem` (`missing-native: codecs.oem_encode`); these rows were already in the manifest.
- The two collapsed lane sections lose 7 rows each (114 to 107 and 160 to 153 modules).

No other row changed.

## methodsize

5763 methods checked, 0 over 8000 bytes, on both OSes (C1 final: 5718). The largest is `PyRuntime.getattrRaw` at 7089 bytes. The iso2022 tables are data in `iso2022.bin`, not code.

## Leftover check

After the last step:
- no `java` process on Windows or in WSL, and no pytest, `cjk_check` or `stdlib_status` process in WSL;
- no `hs_err*`, `replay_pid*` or `*.hprof` file in either tree, in the scratch directories or in `/tmp`;
- the run lock files are gone;
- `git status` of `wt-n5-A` and of `~/pyjvm-n5-A` (ignoring the lane venvs) shows only the three modified files plus this file (the clone does not hold this file); no scratch dump, jar or class file in either tree.

## Not run

- The 3.13 `threading_imports` rerun loop (10 times) was not needed: the case passed in both 3.13 runs.
- CPython's own test modules were not rerun here (ticket 7 ran them; ticket 6b merged after that run, and no CPython test exercises the rewind rows).
- The CJK sweeps (`PYJVM_CJK_FULL=1`) were not rerun here.

## Verdict

N5-full passes. No new failure by case name on either OS. The three new iso2022 cases pass on all six lane runs, methodsize is 0 over 8000, pytest equals C1 final plus one passed and 24 skipped, the status manifest changes only the 14 iso2022 rows, and nothing was left behind.
