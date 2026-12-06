# R2-01 final R2-full (ticket 7)

**Tree:** branch `r2` at `d2c2412`, slot A on both OSes: the Windows worktree `E:\pyjvm-work\wt-n5-A` and the WSL clone `~/pyjvm-n5-A`, both clean at `d2c2412` before and after the gates (`git status`, ignoring the lane venvs, printed nothing). The ticket 7 documents (`JVM_BACKEND.md`, `README.md`, `NATIVE_EXTENSIONS_PLAN.md`, `ROADMAP.md`, `work/ctypes_plan.md`, `work/native_modules_plan.md`, this file) were written in `wt-n5-A` on branch `r2-t7` (uncommitted) and **were stashed during the Windows gates and not in either gated tree**; they are documentation only (no test reads them). `STDLIB_STATUS.md` and `tools/stdlib_manifest.json` were not regenerated or touched: no module's importability changes.

**When:** 2026-12-05.
- Linux R2-full: 18:46:25 to 20:16:18 (90 min). Steps: pytest 31 min 15 s, methodsize 4 s, 3.15 18 min 54 s, 3.14 15 min 6 s, 3.13 14 min 48 s, strict 9 min 46 s.
- Windows R2-full: 20:18:12 to 21:30:29 (72 min). Steps: methodsize + pytest 16 min 12 s (pytest 972 s), 3.15 21 min 29 s, 3.14 17 min 25 s, 3.13 17 min 5 s.

Every Linux step took the exclusive run lock (`gate_step.sh`, `PYJVM_LOCK_EXCLUSIVE=1`) and ran under its own timeout; Windows through `wfull.ps1` (pytest killed at 45 min, lanes at 60 min); one step at a time, never two suites at once. Nothing hung. All steps were within 1.15x of the curses final's normal times (Linux pytest 1.05x, Windows pytest 1.18x, lanes 0.8-1.0x).

**Scripts**, in `E:\pyjvm-work\r2\t7\` (copies of `E:\pyjvm-work\n6\curses\t10\` with log paths changed): `lfull.sh`, `gate_step.sh`, `launch_lfull.sh` (Linux), `wfull.ps1` (Windows), `lin_extra.sh` + `trace.py` + `jrun.py` and `wtrace.ps1` (trace lines), `wskips.ps1` (skip reasons), `difflogs.py` (line diff). **Switches are set inside the script text**:
- `gate_step.sh` and `lfull.sh`: `unset PYTHONDONTWRITEBYTECODE PYJVM_SQLITE3 PYJVM_NATIVE_CACHE PYJVM_NATIVE_TRACE`, `export PYJVM_SQLITE3_REQUIRE=vendored PYJVM_REQUIRE_RUST=1`, `export TERM=xterm LANG=C.UTF-8`; pytest runs with `PYTEST_ADDOPTS=--timeout 1200`.
- `wfull.ps1`: `PYJVM_SQLITE3` removed, `PYJVM_SQLITE3_REQUIRE=vendored`, `PYJVM_REQUIRE_RUST=1`, `PYJVM_NATIVE_CACHE` and `PYJVM_NATIVE_TRACE` removed. The Windows venv has no `pytest-timeout`, so the 45 min kill is its limit.
- Before the runs: Linux `lfull.sh` moved the conformance caches (`bc-` and `c-pyjvm-n5-A-conf-31x`) and the strict directories to `*.pre-t7`; the strict log says `0 of 32 units already done`, and q000-q031 all finished with exit 0. Windows: `E:\pyjvm-work\n0\bc-wt-n5-A-31x` and `c-wt-n5-A-31x` moved to `*.pre-t7` by hand (the curses final did not do this on Windows; the lane times stayed within the normal range).

**Comparison:** `E:\pyjvm-work\c1\cc\compare.py` by case name against `work/c1/baseline_cases.tsv`: **`problems: 0`** for the three Linux and the three Windows lane runs (source: the lead's rerun, `E:\pyjvm-work\r2\t7\compare_lead.txt`, problems: 0 for Linux and for Windows). `compare.py` counts 467 cases because the 15 directory cases fold into `main#N`; each log has 482 result lines. Raw logs: Linux `E:\pyjvm-work\r2\t7\linux\` (copied from `~/pyjvm-work/logs/pyjvm-n5-A-d2c2412/`, plus `lfull.out`, `lin_extra.out`), Windows `E:\pyjvm-work\r2\t7\wlogs\`.

## Totals

| OS | Gate | R2 final | curses final | Change | Raw log |
| --- | --- | --- | --- | --- | --- |
| Linux | pytest | 431 passed, 28 skipped, 2 xfailed (31:15) | 384 passed (after licence fix), 28 skipped, 2 xfailed | +47 passed | `linux\pytest.log` |
| Linux | methodsize | 6760 methods, 0 over 8000 bytes | 6728 | +32 methods | `linux\methodsize.log` |
| Linux | 3.15 | 476 passed, 3 failed, 3 skipped | 476 / 3 / 3 | equal | `linux\conf315.log` |
| Linux | 3.14 | 462 passed, 2 failed, 18 skipped | 462 / 2 / 18 | equal | `linux\conf314.log` |
| Linux | 3.13 | 453 passed, 2 failed, 27 skipped | 453 / 2 / 27 | equal | `linux\conf313.log` |
| Linux | strict (3.15) | PASS 808, FAIL 0, ERROR 0, UNSUPPORTED 0 (32 of 32 units fresh) | PASS 808 | equal | `linux\strict.log` |
| Windows | pytest | 267 passed, 195 skipped, 2 xfailed (16:12) | 221 passed, 194 skipped, 2 xfailed | +46 passed, +1 skipped | `wlogs\wfull-pytest.log` |
| Windows | methodsize | 6760 methods, 0 over 8000 bytes | 6728 | +32 methods | `wlogs\wfull-pytest.log` (top) |
| Windows | 3.15 | 479 passed, 0 failed, 3 skipped | 479 / 0 / 3 | equal | `wlogs\wfull-conf315.log` |
| Windows | 3.14 | 464 passed, 0 failed, 18 skipped | 464 / 0 / 18 | equal | `wlogs\wfull-conf314.log` |
| Windows | 3.13 | 455 passed, 0 failed, 27 skipped | 455 / 0 / 27 | equal | `wlogs\wfull-conf313.log` |

The largest method is 7089 bytes, `PyRuntime.getattrRaw` (`linux\methodsize.log:4`), unchanged; 0 methods over 8000 bytes on both OSes (the ticket expected 6728 plus `NativeLoader`'s methods; 6760 matches the ticket 5 gate).

## Changed cases

None. `E:\pyjvm-work\r2\t7\difflogs.py` diffed the sorted PASS / FAIL / SKIP / ERROR / UNSUPPORTED lines of each of the six conformance logs against the curses final's log of the same lane and OS (`E:\pyjvm-work\n6\curses\t10\linux\`, `...\wlogs\`): **0 lines only in the old, 0 only in the new, 482 lines each**. The failing sets are the curses final's: Linux 3.15 `socket_posix_names`, `time_struct_time_and_strftime`, `zlib_streams`; Linux 3.14 and 3.13 the first two; Windows none. R2-01 adds no conformance case (no Python-visible surface).

## pytest

Both totals are the curses final after its licence fix (Linux 384 passed, Windows 221 passed) plus **47 new tests**: `tests/test_native_build.py` 16, `tests/test_native_loader.py` 29, `tests/test_sqlite3_loader.py` +1 (`test_vendored_from_jar`; 15 now), `tests/test_licenses.py` +1 (`test_rust_sources_declare_license`). Per-file counts are from `pytest --collect-only` on Windows (16 / 29 / 15; the sqlite3 file had 14 before); Linux was not collected separately, and its +47 equals the Windows +46 passed plus the one POSIX-only test below.
- Linux: 384 + 47 = 431 passed; skipped 28 and xfailed 2 unchanged; none of the new tests skipped.
- Windows: 221 + 46 = 267 passed, plus 1 skipped: `tests/test_native_loader.py:551` "POSIX permissions and ownership" (ticket 4 test 5, a POSIX-only test; the attribution comes from `wlogs\wskips.out`, a 3-file rerun of the new files: 59 passed, 1 skipped in 4 min 18 s, not from the full run's log, which has no `-rs`). The ticket said "none skipped on either OS": this one skip on Windows is by design.
- `test_windows_never_loads_posix_ffm` passed in the Windows gate (it is not among the failures; the log has no failure line). No test failed on either OS.

## Native library loader traces

Both from one 3.15 run of `import sqlite3` and `sqlite3.connect(':memory:')`, on the gate trees, with `PYJVM_NATIVE_TRACE=1`, `PYJVM_SQLITE3_TRACE=1`, `PYJVM_SQLITE3_REQUIRE=vendored` (`lin_extra.sh`, `wtrace.ps1`; raw: `linux\lin_extra.out`, `wlogs\wtrace.out.err`). A directory build, so the mode is `in-place` and nothing is extracted; the jar mode (`extracted` / `cached`) is covered by `test_vendored_from_jar` and `tests/test_native_loader.py`.

```
Linux:   pyjvm: native library /tmp/t2-1hjg_fyg/pyjvm315/runtime/native/linux-x86_64/libpyjvm_sqlite3.so in-place
Linux:   pyjvm: _sqlite3 library /tmp/t2-1hjg_fyg/pyjvm315/runtime/native/linux-x86_64/libpyjvm_sqlite3.so 3.53.1 vendored
Windows: pyjvm: native library C:\Users\richa\AppData\Local\Temp\t2-eat3cy59\pyjvm315\runtime\native\windows-x86_64\pyjvm_sqlite3.dll in-place
Windows: pyjvm: _sqlite3 library C:\Users\richa\AppData\Local\Temp\t2-eat3cy59\pyjvm315\runtime\native\windows-x86_64\pyjvm_sqlite3.dll 3.53.1 vendored
```

The sqlite3 line is equal in shape to `work/n6/sqlite3_checkpoint_final.md`'s.

## Leftover check

After the last step:
- no `java`, `pytest` or `python` process on Windows or in WSL;
- `hs_err*`: none from these runs. The only file found is `~/pyjvm-work/r2/t1/out/hs_err_600825.log`, the deliberate truncated-ELF case of ticket 1 (plan section 8);
- the run lock files are gone (`E:\pyjvm-work\run.lock*` does not exist);
- `git status` of `wt-n5-A` (before the doc edits were restored) and `~/pyjvm-n5-A` (ignoring the lane venvs) is clean; no `rust/target`, `.dll`, `.so`, jar or database in either tree;
- `~/.cache/pyjvm-native` holds only `sqlite-3.53.1-<key>` on both OSes; `extracted/` does not exist (WSL checked by `ls`; Windows `~/.cache/pyjvm-native` listing shows no `extracted`), so the tests did not touch the real cache.

## CI

pending: lead opens the PR.

## Not run / not verified

- `linux-aarch64` and `macos-aarch64`: only the CI jobs of the pull request can show them (the Java probe, not the Python runtime). Not run locally.
- The four `native / loader` jobs and the `compatibility` result: pending the PR (U2, U3, U8: cargo on the arm image, the pre-existing `compatibility` failures, a copied signed `.dylib`).
- A `noexec` cache location, a Windows machine with a UTF-8 ANSI code page, 8.3 short names, a network file system for the cache (JVM_BACKEND.md says so).
- Per-file Linux test counts (totals only); the Windows-only `losers > 0` assertion for the race test was rejected as flaky (ticket 4).
- `tools/vendor_sqlite.py install` still copies non-atomically (Q11, follow-up outside R2-01); directory-mode libraries are not hash-checked.
- With umask 002 an existing group-writable `~/.cache/pyjvm-native` silently sends the loader to `/tmp/pyjvm-native-<user>` (documented in JVM_BACKEND.md).
- U13: `test_import_runtime` once took 870 s on Windows (ticket 0); the cause was never looked into.
- U2 and U3 (R2-01 plan section 0.3) are still open until the pull request's CI runs.
- R1-01 is not done; R2-02 still depends on it.

## Verdict

R2-full passes on its own terms: no conformance line changed on either OS; `compare.py` `problems: 0` on all six lane runs; methodsize 0 over 8000 (6760); strict 808 PASS with 32 of 32 units fresh; pytest totals equal the curses final plus the 47 new tests (one by-design POSIX-only skip on Windows); both traces captured. The CI part is open.
