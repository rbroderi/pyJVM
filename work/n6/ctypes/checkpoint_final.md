<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# N6 ctypes final N6t-full (ticket 20)

**Tree:** branch `ctypes-t20` at `4bb1fd7` (the `ctypes` tip: tickets 1-19, ticket 20a and its HANDOFF entry) plus the ticket 20 documentation (6 files, uncommitted during the gates: `JVM_BACKEND.md`, `README.md`, `ROADMAP.md`, `NATIVE_EXTENSIONS_PLAN.md`, `work/native_modules_plan.md`, `work/ctypes_plan.md`). Slot A on both OSes: the Windows worktree `E:\pyjvm-work\wt-n5-A` and the WSL clone `~/pyjvm-n5-A`. The same patch (`E:\pyjvm-work\n6\ctypes\t20\t20b.patch`) was applied to both; `git status` (ignoring the lane venvs) lists exactly those 6 files before and after the gates; no `.dll`, `.so`, jar, class file or database is in either diff; no `rust/target`.

**CI:** no CI result was awaited and none is claimed. Nothing here says anything about `linux-aarch64`, `macos-aarch64` or the pull request's jobs.

## This is the second run

The first N6t-full (tip `8b1d211` plus the same docs, Dec 7 22:53 to Dec 8 01:20) failed, and ticket 20a (`aaf95f7`, HANDOFF `4bb1fd7`) fixed what it found. First-run numbers, kept in `E:\pyjvm-work\n6\ctypes\t20\wlogs.run1\` (Windows) and `~/pyjvm-work/logs/pyjvm-n5-A-8b1d211/` (Linux):

| OS | Step | First run (8b1d211) | Cause |
| --- | --- | --- | --- |
| Linux | pytest | 14 failed, 523 passed, 30 skipped, 2 xfailed (38:18) | see below |
| Linux | 3.15 / 3.14 / 3.13 | 489/4/3, 475/3/18, 466/3/27 (passed/failed/skipped) | `operator_native` on all lanes, plus the 3 baseline failures |
| Windows | pytest | 14 failed, 358 passed, 198 skipped, 2 xfailed (29:08) | the same 14 tests |
| Windows | 3.15 / 3.14 / 3.13 | 492/1/3, 477/1/18, 468/1/27 | `operator_native` only |
| Both | strict, methodsize | 808 PASS; 7272 methods, 0 over 8000 | no problem |

- `operator_native` (all lanes, both OSes): ticket 16 made every `memoryview.cast` to a shape raise `NotImplementedError`; the case calls `memoryview(bytes(range(6))).cast('B', (2, 3))`.
- The 14 pytest failures (same names on both OSes): `test_class_cache` 2, `test_ctypes_bundle` 6, `test_ctypes_dl` 2, `test_ctypes_raw` 2, `test_native_build` 1 and `test_native_loader::test_zz_no_leftovers`. Thirteen were tests left stale by tickets 4, 7, 10c, 13 and 16 (for example the bundle tests expected `_layout313` and `_layout_pyjvm` to be loaded at import, which ticket 13 made lazy). I reran them alone on Linux and 13 failed again, so they were not state problems. The 14th, `test_zz_no_leftovers`, saw the real `~/.cache/pyjvm-native/extracted/<hash>/` directory change (mtime 22:58:08 Dec 7) during the first full pytest; ticket 20a moved the bundle tests to a temporary cache.
- None of this is in the second run: `operator_native` passes on all six lanes, pytest has no failure, and the `extracted` directory mtime did not move during the second run on either OS (Linux still 22:58:08 Dec 7, Windows 12/6 9:57 PM).

## When, and how

- Linux, second run: 02:05:03 to 03:20:39 on Dec 8 (75 min 36 s). Steps: pytest 37 min 51 s, methodsize 7 s, 3.15 9 min 58 s, 3.14 9 min 41 s, 3.13 9 min 34 s, strict 8 min 25 s.
- Windows, second run: 03:22:23 to 04:24:44 on Dec 8 (62 min 21 s). Steps: methodsize plus pytest 27 min 47 s (pytest 1650 s), 3.15 11 min 51 s, 3.14 11 min 31 s, 3.13 11 min 11 s.
- Every Linux step went through `gate_step.sh` under the exclusive run lock (`PYJVM_LOCK_EXCLUSIVE=1`) with its own timeout (pytest 9000 s, methodsize 900 s, lanes 3600 s, strict 2400 s; pytest with `--timeout 1200` per test); Windows through `wfull.ps1` (pytest killed at 100 min, lanes at 66 min), each step taking all three run-lock slots. One OS at a time, one step at a time. Nothing hung and nothing was killed.
- The switches are in the script text: `PYJVM_SQLITE3` unset, `PYJVM_SQLITE3_REQUIRE=vendored`, `PYJVM_REQUIRE_RUST=1`, `PYJVM_REQUIRE_CTYPES_TEST=1`, `PYJVM_NATIVE_CACHE` and `PYJVM_NATIVE_TRACE` unset, `PYTHONDONTWRITEBYTECODE` unset (Linux also `TERM=xterm`, `LANG=C.UTF-8`). The `PYJVM_REQUIRE_CTYPES_TEST=1` makes the `_ctypes_test` build a hard requirement instead of a skip.
- Before the runs: the conformance caches (`bc-` and `c-` `...-n5-A-conf-31x`) and the strict directories were moved to `*.pre-t20b` on Linux (`strict: 0 of 32 units already done, 32 to run`), and the Windows caches `E:\pyjvm-work\n0\bc-wt-n5-A-31x` and `c-wt-n5-A-31x` likewise.
- Scripts: `E:\pyjvm-work\n6\ctypes\t20\` (`lfull.sh`, `gate_step.sh`, `launch_lfull.sh`, `wfull.ps1`, `lin_extra.sh`, `wtrace.ps1`, `trace.py`, `jrun.py`, `race.sh`, `rerun_threading.sh`, `rerun14.sh`, `bisect_cache.sh`). Raw logs: Linux `~/pyjvm-work/logs/pyjvm-n5-A-4bb1fd7/*.log`, Windows `E:\pyjvm-work\n6\ctypes\t20\wlogs\`.

## Totals (R2-full is the baseline: the ctypes branch base `6bb9378` equals R2-full)

| OS | Gate | R2-full | This run | Change |
| --- | --- | --- | --- | --- |
| Linux | pytest | 431 passed, 28 skipped, 2 xfailed (31:15) | 537 passed, 30 skipped, 2 xfailed (37:50) | +106 passed, +2 skipped |
| Linux | methodsize | 6760 methods, 0 over 8000 | 7284 methods, 0 over 8000 | +524 methods |
| Linux | 3.15 | 476 passed, 3 failed, 3 skipped | 490 / 3 / 3 | +14 passed |
| Linux | 3.14 | 462 / 2 / 18 | 476 / 2 / 18 | +14 passed |
| Linux | 3.13 | 453 / 2 / 27 | 466 / 3 / 27 | +13 passed, +1 failed (the race below) |
| Linux | strict (3.15) | 808 PASS, 0 FAIL (32 of 32 units) | 808 PASS, 0 FAIL, 0 ERROR, 0 UNSUPPORTED (32 of 32 fresh) | equal |
| Windows | pytest | 267 passed, 195 skipped, 2 xfailed (16:12) | 372 passed, 198 skipped, 2 xfailed (27:30) | +105 passed, +3 skipped |
| Windows | methodsize | 6760 methods, 0 over 8000 | 7284 methods, 0 over 8000 | +524 methods |
| Windows | 3.15 | 479 / 0 / 3 | 493 / 0 / 3 | +14 passed |
| Windows | 3.14 | 464 / 0 / 18 | 478 / 0 / 18 | +14 passed |
| Windows | 3.13 | 455 / 0 / 27 | 469 / 0 / 27 | +14 passed |

The largest method is 7233 bytes, `PyRuntime.getattrRaw` (R2-full: 7089), `methodsize.log:4`; no method is over 8000 bytes on either OS. The 524 added methods are the `_ctypes` support, memoryview and constant-identity code of tickets 1-20a.

## Conformance: every difference from R2-full, down to the case

`E:\pyjvm-work\n6\ctypes\t20\difflogs_t20.txt` (made with `E:\pyjvm-work\r2\t7\difflogs.py` against the R2-full logs in `E:\pyjvm-work\r2\t7\`) diffs the sorted PASS / FAIL / SKIP lines of each lane:
- On five of the six lane runs: nothing removed, **14 lines added, all PASS**: `const_identity` (ticket 14c) and the 13 `ctypes_*` cases `ctypes_buffers`, `ctypes_callbacks`, `ctypes_consumers`, `ctypes_dllhandle`, `ctypes_import`, `ctypes_libc_calls`, `ctypes_pointers_arrays`, `ctypes_posix`, `ctypes_runtime_gaps`, `ctypes_simple_types`, `ctypes_structs`, `ctypes_surface`, `ctypes_windows`. Skips are unchanged (3, 18, 27 on 3.15, 3.14, 3.13).
- On Linux 3.13: the same 14 added PASS lines and one change, `threading_imports.py` PASS to FAIL. See the race section: it is an old intermittent failure, not caused by N6.
- The failures that remain on Linux are the R2-full ones: `socket_posix_names` and `time_struct_time_and_strftime` on all three lanes and `zlib_streams` on 3.15 only; none on Windows. `operator_native` passes everywhere.

`E:\pyjvm-work\c1\cc\compare.py` against `work/c1/baseline_cases.tsv` (`E:\pyjvm-work\n6\ctypes\t20\compare_t20.txt`): **`problems: 0`** for the three Windows lanes; **`problems: 1`** for Linux, which is the 3.13 `threading_imports` flake (`CHANGED threading_imports: PASS -> FAIL`). The tool counts a directory case (`main.py`) separately (15, none failing), which is why its PASS totals are 15 below the gate's.

## pytest: where the +108 tests come from

Collection (`pytest --collect-only -q`, before and after) is 464 tests in R2-full and 572 now on Windows; Linux 461 and 569 (three tests are Windows-only on both sides). The 108 new tests, by file (`collect_win_base.txt` against `collect_win_now.txt`):
- new files, 92 tests: `test_ctypes_bundle.py` 9, `test_ctypes_cpython.py` 18, `test_ctypes_dl.py` 6, `test_ctypes_helper.py` 10, `test_ctypes_layout.py` 2, `test_ctypes_pyjvm.py` 7, `test_ctypes_raw.py` 18, `test_ctypes_threads.py` 7, `test_stdlib_bundle.py` 15;
- more tests in existing files, 16: `test_native_build.py` 16 to 29 (+13), `test_licenses.py` 5 to 8 (+3).
- `test_benchmarks.py` (7) is in both collections; the archive of the base used for the "before" count lacked it, so the count above adds it back: 457 + 7 = 464.

Passed and skipped:
- Windows: 372 passed = 267 + 108 - 3 skipped; skipped 198 = 195 + 3. The 3 are `test_ctypes_cpython.py` `test_buffers`, `test_errno`, `test_find` ("is not pinned on this OS": Windows pins 15 of CPython's 58 test_ctypes files, Linux 17). The Windows run used `-rfEs`, so the reason lines are in `wlogs\wfull-pytest.log`.
- Linux: 537 passed = 431 + 108 - 2; skipped 30 = 28 + 2. The two are, from reruns of the new files alone, one skip in `test_ctypes_cpython.py` (17 passed, 1 skipped) and one in `test_ctypes_helper.py` (9 passed, 1 skipped). The Linux gate runs with `-rfE`, so the reason lines are not in its log; I did not capture them. This is an attribution from the per-file reruns, not from the gate log.
- No test failed on either OS. `test_zz_no_leftovers` passes on both.
- 2 xfailed, unchanged from R2-full.
- Time: Linux 37:50 against 31:15 and Windows 27:30 against 16:12; the new files include `test_ctypes_cpython.py` (about 4 min on Linux alone) and `test_ctypes_threads.py` (about 3 min per loop).

## Native helper traces

One 3.15 run of `import ctypes` on the gate trees with `PYJVM_CTYPES_TRACE=1` (`lin_extra.sh`, `wtrace.ps1`; `trace.py` prints `4 True`; raw: the console of `lin_extra.sh`, `wlogs\wtrace.out` and `wtrace.out.err`):

```
Linux:   pyjvm: _ctypes helper /tmp/t2-oamrz3f8/pyjvm315/runtime/native/linux-x86_64/libpyjvm_ffi.so abi=1
Windows: pyjvm: _ctypes helper C:\Users\richa\AppData\Local\Temp\t2-nj6bd508\pyjvm315\runtime\native\windows-x86_64\pyjvm_ffi.dll abi=1
```

Windows never loaded a `Posix*` class and Linux never a `Windows*` class (checked by the pytest tests `test_windows_never_loads_posix_ffm` and `test_dllhandle_without_ctypes`, both passing; the helper is the one under the runtime's own `native/<tag>/` directory, found in place).

## The `threading_imports` race on 3.13

`threading_imports.py` failed once, on Linux 3.13 in the second run (`["KeyError('')"] 7 1 1 OrderedDict` where CPython prints `[] 8 1 1 OrderedDict`): eight threads import the same modules at once and one sees a `KeyError`. It passed in R2-full, the first run, and both Windows runs. Whether it is old: the same case alone on 3.13, 30 runs each, one at a time under the run lock, each with a 600 s timeout (`race.sh`):
- the pre-N6 base (`git archive 6bb9378`, scratch tree `~/t20-base`): **2 failures in 30**, runs 3 and 11, with the identical output;
- `4bb1fd7` plus docs: 0 failures in 30 (and 1 in 15 in an earlier solo series, plus the gate's own 1: 2 in 46 in all);
- 3.15: 0 in 3.

So the race is older than N6; this ticket neither introduced nor fixed it. The cause is not diagnosed. It is an intermittent concurrent-import race in the runtime; fixing it is a separate ticket.

## Leftover check (end of the second run)

- No `java`, `pytest` or Python test process on Windows or in WSL; no run-lock file (`E:\pyjvm-work\run.lock*` does not exist).
- `hs_err*`: none from these runs. Files still present in WSL, all older: `~/pyjvm-work/n1/t7/` (3, Nov 24), `~/pyjvm-work/r2/t1/out/` (1, the deliberate truncated-ELF case of R2 ticket 1), `~/pyjvm-work/n6/ctypes/t1/hs/` (1) and `~/pyjvm-work/n6/ctypes/t19/hs-old/` (4, ticket 19's `from_address` crashes). None on Windows in the tree, scratch or `%TEMP%` newer than two days.
- `git status` of `wt-n5-A` and `~/pyjvm-n5-A`: only the 6 documentation files. No `.dll`, `.so`, jar, class or database in either tree; no `rust/target` (the only `target` directory found is the vendored crate source `rust/vendor/cc-1.13.0/src/target`, which is tracked).
- `extracted/` in `~/.cache/pyjvm-native` (both OSes) is unchanged by the second run (see above). Both caches hold the `stdlib-*`, `ctypes-test-*` and `rust-pyjvm-ffi-*` entries the gates build.
- Scratch left in WSL (not in any tree): `~/t20-base` (the pre-N6 source archive), `~/pyjvm-work/t20-race-*`, `~/pyjvm-work/t20-bc-315`, and the `*.pre-t20` and `*.pre-t20b` directories of the moved caches. Windows: `E:\pyjvm-work\n6\ctypes\t20\t20-bc-315` and the `*.pre-t20b` caches.

## CI

pending: the lead opens the group pull request from `ctypes` to main. No CI result was awaited and none is claimed; nothing in this file or in the documentation says anything about `linux-aarch64`, `macos-aarch64` or any CI job.

## Not run / not verified

- `linux-aarch64` and `macos-aarch64`: not run; only the pull request's CI jobs can show them. CI itself: pending, as above.
- AddressSanitizer for the Rust side (needs a nightly toolchain); no released, prebuilt pyJVM yet (every user builds the runtime from a checkout, or copies `prebuilt/` made by `dist`).
- `test_ctypes` on 3.13 and 3.14 (CPython's corpus imports only on 3.15); closures with structure or float results.
- `VCRUNTIME140.dll` on a clean Windows host (one without it already loaded); the ANSI code page path: a Windows machine whose ANSI code page is UTF-8, and 8.3 short names (`JVM_BACKEND.md`, "Windows code-page limit").
- A Linux system with glibc older than 2.38 (the helper needs 2.38, owner decision Q9; documented in `JVM_BACKEND.md`), Windows on ARM, and a `noexec` cache directory.
- The cause of the `threading_imports` race (only that it predates N6).
- The two Linux skips in pytest are attributed from reruns, not from the gate log (see above).
- Per-file Linux test counts come from the Windows collection plus the Linux totals; the Linux per-file collection was not run.

## Verdict

N6t-full passes on both OSes on `4bb1fd7` plus the ticket 20 documentation: pytest has no failure (Linux 537 passed, Windows 372 passed), every conformance lane gains exactly the 14 expected PASS cases and loses none, strict is unchanged at 808 PASS, no method is over 8000 bytes, the leftover check is clean, and no `hs_err` came from these runs. The one deviation from the expected numbers is `threading_imports` on Linux 3.13, an intermittent import race that the pre-N6 base shows as well (2 of 30 solo runs there); it is not caused by N6 and not fixed here. The first run found the ticket 20a regressions, which 20a fixed. Not covered: CI, `linux-aarch64`, `macos-aarch64` and the other items above. Ready for the group pull request from `ctypes` to main; no CI result was awaited.
