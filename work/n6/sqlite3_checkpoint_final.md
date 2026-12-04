# N6 sqlite3 final N6-full (ticket 12)

**Tree:** branch `n6` at `c56620e` (tickets 0-11 merged), slot A on both OSes: the Windows worktree `E:\pyjvm-work\wt-n5-A` and the WSL clone `~/pyjvm-n5-A`, both clean at `c56620e`. The ticket 12 documents (`JVM_BACKEND.md`, `ROADMAP.md`, `STDLIB_STATUS.md`, `tools/stdlib_manifest.json`, `work/native_modules_plan.md`, this file) were written in `wt-n5-B` and were **not in the gated tree**; they are documentation and data only, so no runtime, test or case differs from what ran. The status files were regenerated in `~/pyjvm-n5-B` (also at `c56620e`).

**When:** 2026-12-04.
- Status regeneration (WSL): 11:14:50 to 11:34:53 (3.13 lane 9 min 10 s, 3.15 lane 10 min 53 s; N5: 10 and 12 min).
- Linux N6-full: 11:37:27 to 12:54:39 (77 min). Steps: pytest 26 min 34 s, methodsize 3 s, 3.15 19 min 47 s, 3.14 15 min 26 s, 3.13 15 min 20 s, strict instant (reused N5 units; rerun fresh 14:24:43 to 14:35:03, see below).
- Windows N6-full: 12:54:48 to 14:08:00 (73 min). Steps: methodsize + pytest 17 min 2 s, 3.15 21 min 39 s, 3.14 17 min 26 s, 3.13 17 min 3 s.

Every step took the exclusive run lock (Linux `gate_step.sh`; Windows `wfull.ps1`) and ran under its own timeout, one after another; nothing else ran at the same time. Nothing hung. Normal times are N5's (Linux pytest 22 min, lanes 15-20 min; Windows pytest 18.5 min, 3.15 21 min): all within them, Linux pytest 1.2x.

**Scripts**, in `E:\pyjvm-work\n6\sqlite\t12\` (copies of N5 t8's `lfull.sh`, `gate_step.sh`, `wfull.ps1`, `stdlib8.sh` with log paths changed; `stdlib12.sh` for the status run):
- Linux: `lfull.sh` + `gate_step.sh` on `~/pyjvm-n5-A`; the old conformance caches were moved aside (`*.pre-t12`) so the lanes ran with cold caches.
- Windows: `wfull.ps1` on `wt-n5-A`.
- Status regeneration: `stdlib12.sh` (own session, one lock slot, `-j 1`, fresh `--work` and build cache outside the repo, `all` on each lane, then `manifest` and `report`; full runs, no `--only`; `PYJVM_SQLITE3` unset, `PYJVM_SQLITE3_REQUIRE=vendored`).
- Trace and skip reasons: `win_extra.ps1`, `lin_extra.sh`, `jrun.py`, `show_trace.py`.

**Comparison:** C1's `compare.py` (`E:\pyjvm-work\c1\cc\compare.py`), by case name against `work/c1/baseline_cases.tsv`. Logs: Linux `E:\pyjvm-work\n6\sqlite\t12\linux\` (from `~/pyjvm-work/logs/pyjvm-n5-A-c56620e/`), Windows `E:\pyjvm-work\n6\sqlite\t12\wlogs\`, each with `compare.txt`.

## The library that ran

**`PYJVM_SQLITE3_REQUIRE=vendored` was not set in the N6-full steps** (`gate_step.sh`, `lfull.sh`, `launch_lfull.sh` and `wfull.ps1` do not set it, and neither did the environment); `PYJVM_SQLITE3` was unset. Only `stdlib12.sh` and the trace runs below set `REQUIRE`. This departs from plan 2.2, which wants the switch in every gate. What the code guarantees without it (`Sqlite3Native.java`): with `PYJVM_SQLITE3` unset (`overridden` is false, lines 59-61) the `else` branch at line 77 loads only the vendored `native/<os>-<arch>/` library or raises `ImportError` (line 80); the system library (`libsqlite3.so.0`, `winsqlite3.dll`, lines 68 and 96) loads only inside the `if (overridden)` branch, that is with `PYJVM_SQLITE3=system`. `REQUIRE` only adds a guard against an inherited `PYJVM_SQLITE3` (line 65). The canary `sqlite3_library_text` passed on all six lane runs: on Linux that rules out the system 3.45.1; on Windows it cannot tell the vendored build from `winsqlite3.dll`, so the Windows evidence is the loader path above plus the trace run. One `PYJVM_SQLITE3_TRACE=1` run of `import sqlite3; sqlite3.connect(':memory:').close()` on the 3.15 lane per OS (`jrun.py`, as ticket 2 did, in slot A, one lock slot; the path is the runtime directory of that run):
- Windows: `pyjvm: _sqlite3 library C:\Users\richa\AppData\Local\Temp\t2-hg1o6kmr\pyjvm315\runtime\native\windows-x86_64\pyjvm_sqlite3.dll 3.53.1 vendored`
- Linux: `pyjvm: _sqlite3 library /tmp/t2-utkllhaj/pyjvm315/runtime/native/linux-x86_64/libpyjvm_sqlite3.so 3.53.1 vendored`

The gate's own `sqlite3_library_text` case (the canary, which prints rows only when `sqlite_version_info[:2] == (3, 53)`) passes on all six lane runs. The trace lines come from separate runs after the gate (with `REQUIRE=vendored`), not from the gate steps themselves.

## Totals

"Passed" is the conformance log's own total, which includes the 15 directory cases (`compare.py` prints it without them: N5 438 / 424 / 415 on Linux, N6 453 / 439 / 430).

| OS | Gate | N6 final | N5 final | Baseline |
| --- | --- | --- | --- | --- |
| Linux | pytest (full) | 327 passed, 28 skipped, 2 xfailed (26:33) | 245 / 27 | 236 / 3 |
| Linux | methodsize | 6235 methods, 0 over 8000 bytes | 5763, 0 over | 5459, 0 over |
| Linux | 3.15 | 468 passed, 3 failed, 3 skipped | 453 / 3 / 3 | 423 / 3 / 3 |
| Linux | 3.14 | 454 passed, 2 failed, 18 skipped | 439 / 2 / 18 | 409 / 2 / 18 |
| Linux | 3.13 | 445 passed, 2 failed, 27 skipped | 430 / 2 / 27 | 400 / 2 / 27 |
| Linux | strict (3.15) | PASS 808, FAIL 0, ERROR 0 (fresh rerun, 32 of 32 units run; see below) | PASS 808 | PASS 808 |
| Windows | pytest (full) | 221 passed, 137 skipped, 2 xfailed (16:55) | 139 / 136 | 138 / 104 |
| Windows | methodsize | 6235 methods, 0 over 8000 bytes | 5763, 0 over | 5459, 0 over |
| Windows | 3.15 | 471 passed, 0 failed, 3 skipped | 456 / 0 / 3 | 426 / 0 / 3 |
| Windows | 3.14 | 456 passed, 0 failed, 18 skipped | 441 / 0 / 18 | 411 / 0 / 18 |
| Windows | 3.13 | 447 passed, 0 failed, 27 skipped | 432 / 0 / 27 | 402 / 0 / 27 |

Every lane is N5 final plus 15 passed (not "equal to N5 final"); the failed and skipped counts equal N5's. `compare.py` reports `problems: 0` for all three Linux lanes and all three Windows lanes. The largest method is still `PyRuntime.getattrRaw` at 7089 bytes.

**The strict lane was not run.** `lfull.sh` ran `strict` but the output is `strict: 32 of 32 units already done, 0 to run`. The unit directory `~/pyjvm-work/strict-units-pyjvm-n5-A` still held N5 final's results (unit files written 2026-12-02 22:58-23:09, only `summary.json` rewritten, at 12:54:39 on 2026-12-04), and the resumable runner did not invalidate them although the tree had changed. So the 808 PASS is **N5 final's result on `db89808`, restated, not a measurement of `c56620e`**. It was not rerun here (it needs about 10 minutes and a fresh unit directory); the fresh rerun under "Strict lane rerun" below replaces it.

## Comparison with the baseline and N5 final, by case name

**Regressions:** none. For each of the six conformance logs, every status line (PASS, FAIL, SKIP, by case file) other than the sqlite ones is identical to N5 final's log of the same lane and OS (checked by diffing the sorted lines).

**Changed results against N5 final:**
- **15 new cases, passing on all six lane runs:** `sqlite3_backup_serialize`, `sqlite3_basic`, `sqlite3_blob`, `sqlite3_callbacks`, `sqlite3_callbacks_tracebacks`, `sqlite3_dump_limits`, `sqlite3_errors`, `sqlite3_library_text`, `sqlite3_module_surface`, `sqlite3_pragma_write`, `sqlite3_row`, `sqlite3_threads`, `sqlite3_transactions`, `sqlite3_types` and `dbm_sqlite3_basic`. The plan said 14: `dbm_sqlite3_basic` (ticket 11) is the fifteenth. Each lane's count rises by 15; this accounts for every increase in the table.
- **No other case changed result.** The failing sets are N5 final's: Linux 3.15 `socket_posix_names`, `time_struct_time_and_strftime`, `zlib_streams`; Linux 3.14 and 3.13 the first two; Windows none. `threading_imports` passed on 3.13 on both OSes.

**Directory cases:** all 15 pass on every lane and system.

**New cases since the baseline:** 45 on every lane of both systems (N5's 30 plus the 15 above), all passing.

## pytest

Plan: totals = N5 final plus the new tests. The five new files are all new in `git diff --stat c802650 c56620e -- tests/` (6395 lines in 20 files: the 15 cases and these five); no existing test file changed. Collected tests per file (`pytest --collect-only`): `test_sqlite3_callbacks.py` 25, `test_sqlite3_core.py` 9, `test_sqlite3_loader.py` 14, `test_sqlite3_threads.py` 23, `test_sqlite3_vendor.py` 14: **85 tests**. Run alone with `-rsx` on each OS (vendored library, `E:\pyjvm-work\n6\sqlite\t12\wlogs\rs.out` and `~/pyjvm-work/n6/sqlite/t12/rs.out`): 82 passed, 1 skipped, 2 xfailed on both, 162 s (Windows) and 255 s (Linux).

| OS | N5 final | + new | N6 final |
| --- | --- | --- | --- |
| Linux | 245 passed, 27 skipped | +82 passed, +1 skipped, +2 xfailed | 327 passed, 28 skipped, 2 xfailed |
| Windows | 139 passed, 136 skipped | +82 passed, +1 skipped, +2 xfailed | 221 passed, 137 skipped, 2 xfailed |

Deltas match exactly (245+82 = 327, 27+1 = 28, 139+82 = 221, 136+1 = 137; 85 tests in all).

**The skips:** one new skip per OS, each by a `skipif`, not an environment accident.
- Linux: `test_sqlite3_loader.py:288`, "only Windows has paths Path.of rejects that an environment variable can hold".
- Windows: `test_sqlite3_vendor.py:265`, "Linux with nm only" (the symbol-export check of the Linux library).

**The two xfails** are strict, in `tests/test_sqlite3_threads.py`: `test_backup_from_row_factory_beside_writer` (accepted gap, ticket 9) and `test_old_cursor_after_reinit` (documented difference, ticket 10). The default run does not set `PYJVM_SQLITE3_STRESS`, so the stress counts did not run here.

## Status regeneration (`STDLIB_STATUS.md`, `tools/stdlib_manifest.json`)

Regenerated in WSL only, full runs, fresh `--work` (`~/pyjvm-work/n6/sqlite/t12/stdlib`), reference interpreters 3.13.18 and 3.15.2, module counts unchanged (548 on 3.13, 609 on 3.15). Bytes were copied to `wt-n5-B` exactly (SHA-256 `54b2cb26...` for the report, `ad7712bd...` for the manifest).

**Manifest diff: 12 lines (+6/-6), the six `sqlite3` modules and nothing else.** `dbm.sqlite3`, `sqlite3`, `sqlite3.__main__`, `sqlite3.dbapi2` and `sqlite3.dump` (both lanes) and `sqlite3._completer` (3.15) went from `compiles` / `missing-native: _sqlite3` to `smoke`. `sqlite3._completer` is `smoke` although `readline` is missing: the module imports without it (the CLI's completion class is the part that needs `readline`).

**Report diff (consequences of those rows):**
- Lane summary: `smoke` 441 to 446 (3.13) and 456 to 462 (3.15); `compiles` 78 to 73 and 120 to 114.
- The "5 / 6 modules, missing-native: _sqlite3" lines disappear from both lanes' blocker tables. Entries below them move up: one line in a table now shows `unittest.__main__` (`SystemExit: 5`) and another shows `multiprocessing.popen_spawn_win32` (`missing-native: msvcrt`) with 4 further reasons; these rows were already in the manifest.
- The two collapsed lane sections lose 5 and 6 rows (107 to 102 and 153 to 147 modules).

No other row changed.

## methodsize

6235 methods checked, 0 over 8000 bytes, on both OSes (N5 final: 5763).

## Leftover check

After the last step and the trace and skip-reason runs:
- no `java` process on Windows or in WSL, and no pytest or `stdlib_status` process;
- no `hs_err*` or `replay_pid*` file in `wt-n5-A`, `~/pyjvm-n5-A`, `~/pyjvm-n5-B`, the scratch directory or `/tmp`;
- the run lock files are gone;
- `git status` of `wt-n5-A` and `~/pyjvm-n5-A` (ignoring the lane venvs) is clean; no database file, `.dll`, `.so` or jar in either tree (the vendored library lives in the cache outside the repository).

## Not run

- The strict lane in the gate itself reused N5 results; it was rerun fresh afterwards (below).
- CPython's own test modules were not rerun here (ticket 11 ran them on Linux 3.15 only: `work/n6/sqlite3/cpython_tests.md`).
- `PYJVM_SQLITE3_STRESS=1` runs of `tests/test_sqlite3_threads.py` (ticket 10 ran them on both OSes).
- The 3.13 `threading_imports` rerun loop was not needed: the case passed in both 3.13 runs.
- `PYJVM_SQLITE3_REQUIRE=vendored` in the N6-full scripts (above): future gates must set it in the scripts.

## Strict lane rerun

Rerun on `~/pyjvm-n5-A` at `c56620e`, strict step only, with `PYJVM_SQLITE3` unset and `PYJVM_SQLITE3_REQUIRE=vendored`, under the step script's exclusive lock and a 35-minute limit. Before it, `strict-units-pyjvm-n5-A` and `strict-build-pyjvm-n5-A` were moved aside (`*.pre-t12`), and the old `strict.log` was moved to `strict.log.pre-rerun` (the gate skips a step whose log ends in DONE). 14:24:43 to 14:35:03 (10 min 20 s). The log says `strict: 0 of 32 units already done, 32 to run`; all units q000-q031 finished with exit 0. Totals: PASS 808, FAIL 0, ERROR 0, UNSUPPORTED 0, equal to N5 final. Log: `~/pyjvm-work/logs/pyjvm-n5-A-c56620e/strict.log`. Afterwards there was no java process, no `hs_err*` or `replay_pid*` file and no lock file.

## Not done in the phase (known differences and gaps, all in `JVM_BACKEND.md`)

- The `backup()` started from a `row_factory`, converter or adapter hangs while another thread holds a write on the source (accepted gap, strict xfail).
- The re-init message race: a thread can get "Cannot operate on a closed database." where CPython says "Base Connection.__init__ not called.".
- `in_transaction` and `total_changes` wait for the connection lock during a long step.
- A blob whose `close()` failed in the re-init window keeps its lock until GC.
- The fix for an old cursor after `Connection.__init__` re-initialisation was declined (strict xfail).
- Collation calls under `PRAGMA threads` are not serialised; CPython's tests ran on Linux 3.15 only (36 ids differ); completing in the CLI needs `readline`.

## Verdict

N6-full passes. No new failure by case name on either OS; the 15 new sqlite cases pass on all six lane runs; every other case has N5 final's result; methodsize is 0 over 8000; pytest equals N5 final plus the 85 new tests (82 passed, 1 skipped, 2 xfailed); the status manifest changes only the sqlite rows; the vendored 3.53.1 library loads by the code path and ran in the trace runs on both OSes (`REQUIRE=vendored` was not set in the gate steps themselves); nothing was left behind. The strict lane was not run in the gate itself (it reused N5's units); a fresh rerun afterwards gave PASS 808, FAIL 0 on `c56620e`.
