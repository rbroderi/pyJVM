# N6 curses final N6c-full (ticket 10)

**Tree:** branch `n6-c10` at `573f709` (`n6` with curses tickets 2-9 merged), slot A on both OSes: the Windows worktree `E:\pyjvm-work\wt-n5-A` and the WSL clone `~/pyjvm-n5-A`, both clean at `573f709` before and after the gates (`git status`, ignoring the lane venvs, printed nothing). The ticket 10 documents (`JVM_BACKEND.md`, `ROADMAP.md`, `STDLIB_STATUS.md`, `tools/stdlib_manifest.json`, `work/native_modules_plan.md`, this file) were written in `wt-n5-B` (detached at `573f709`) and are **not in the gated tree**; they are documentation and data only. The status files were regenerated in `~/pyjvm-n5-B` (also at `573f709`).

**When:** 2026-12-05.
- Status regeneration (WSL): 07:15:36 to 07:34:13 (3.13 lane 8 min 30 s, 3.15 lane 10 min 7 s).
- Linux N6c-full: 07:35:54 to 09:03:50 (88 min). Steps: pytest 29 min 44 s, methodsize 3 s, 3.15 18 min 47 s, 3.14 14 min 59 s, 3.13 14 min 43 s, strict 9 min 40 s.
- Windows N6c-full: 09:05:00 to 10:14:24 (69 min). Steps: methodsize + pytest 13 min 47 s (pytest 822 s), 3.15 15 min 16 s, 3.14 18 min 40 s, 3.13 21 min 41 s.

Every Linux step took the exclusive run lock (`gate_step.sh` with `PYJVM_LOCK_EXCLUSIVE=1`) and ran under its own timeout; the Windows steps took it through `wfull.ps1`; one step at a time, nothing else ran. Nothing hung. All steps were within the sqlite3 final's normal times except Linux pytest, 29 min 44 s against about 27 min (1.1x).

**Scripts**, in `E:\pyjvm-work\n6\curses\t10\` (copies of `E:\pyjvm-work\n6\sqlite\t12\` with log paths changed; tree paths unchanged): `lfull.sh`, `gate_step.sh`, `launch_lfull.sh` (Linux), `wfull.ps1` (Windows), `stdlib12.sh` and `launch_stdlib12.sh` (status), `lin_extra.sh`, `jrun.py`, `trace.py` (trace lines). **The switches are set inside the script text**, not in the caller's environment:
- `gate_step.sh` and `lfull.sh`: `unset PYTHONDONTWRITEBYTECODE PYJVM_SQLITE3`, `export PYJVM_SQLITE3_REQUIRE=vendored`, `export TERM=xterm LANG=C.UTF-8`.
- `stdlib12.sh`: `unset ... PYJVM_SQLITE3`, `export PYJVM_SQLITE3_REQUIRE=vendored PYJVM_SQLITE3_TRACE=1`, `export TERM=xterm LANG=C.UTF-8`.
- `wfull.ps1`: `Remove-Item Env:PYJVM_SQLITE3 -ErrorAction SilentlyContinue`, `$env:PYJVM_SQLITE3_REQUIRE = 'vendored'` (Windows has no `TERM`/`LANG` in the gate, as in baseline.md; the cases set `TERM` themselves). There is no curses switch to require (plan 1.2).
- Before the Linux run `lfull.sh` moved aside the conformance caches (`bc-` and `c-pyjvm-n5-A-conf-31x` to `*.pre-c10`) and the strict directories (`strict-units-pyjvm-n5-A` and `strict-build-pyjvm-n5-A` to `*.pre-c10`); the strict log says `strict: 0 of 32 units already done, 32 to run`, and all units q000-q031 finished with exit 0.
- Status regeneration: own session (`setsid -w`, the script refuses otherwise), stdin `/dev/null`, one lock slot, `-j 1`, fresh `--work` and build cache outside the repository (`~/pyjvm-work/n6/curses/t10/stdlib`), `all` on lanes 3.13 and 3.15 (reference interpreters 3.13.18 and 3.15.2; 548 and 609 modules, unchanged), then `manifest` and `report`; full runs, no `--only`, never on Windows.

**Comparison:** C1's `compare.py` (`E:\pyjvm-work\c1\cc\compare.py`) by case name against `work/c1/baseline_cases.tsv`: **`problems: 0`** for the three Linux and the three Windows lane runs (`compare_summary.txt`). Logs: Linux `E:\pyjvm-work\n6\curses\t10\linux\` (from `~/pyjvm-work/logs/pyjvm-n5-A-573f709/`, plus `lfull.out`, `stdlib12.out`, the status logs), Windows `E:\pyjvm-work\n6\curses\t10\wlogs\`.

## Totals

"Passed" is the conformance log's own total (it includes the 15 directory cases; `compare.py` prints it without them).

| OS | Gate | N6 curses final | sqlite3 final | Change |
| --- | --- | --- | --- | --- |
| Linux | pytest (full) | 382 passed, 2 failed, 28 skipped, 2 xfailed (29:44) | 327 passed, 28 skipped, 2 xfailed | +57 new tests, 2 license failures (below) |
| Linux | methodsize | 6728 methods, 0 over 8000 bytes | 6235, 0 over | |
| Linux | 3.15 | 476 passed, 3 failed, 3 skipped | 468 / 3 / 3 | +8 passed |
| Linux | 3.14 | 462 passed, 2 failed, 18 skipped | 454 / 2 / 18 | +8 passed |
| Linux | 3.13 | 453 passed, 2 failed, 27 skipped | 445 / 2 / 27 | +8 passed |
| Linux | strict (3.15) | PASS 808, FAIL 0, ERROR 0, UNSUPPORTED 0 (32 of 32 units run fresh) | PASS 808 | equal |
| Windows | pytest (full) | 219 passed, 2 failed, 194 skipped, 2 xfailed (13:42) | 221 passed, 137 skipped, 2 xfailed | +57 skips (new files), 2 license failures |
| Windows | methodsize | 6728 methods, 0 over 8000 bytes | 6235, 0 over | |
| Windows | 3.15 | 479 passed, 0 failed, 3 skipped | 471 / 0 / 3 | +8 passed |
| Windows | 3.14 | 464 passed, 0 failed, 18 skipped | 456 / 0 / 18 | +8 passed |
| Windows | 3.13 | 455 passed, 0 failed, 27 skipped | 447 / 0 / 27 | +8 passed |

The largest method is still `PyRuntime.getattrRaw` at 7089 bytes (then `PosixLibcConsts.<clinit>` 4711); 0 methods over 8000 bytes on both OSes. The `compare.py` pass counts without directory cases are Linux 461 / 447 / 438 and Windows 464 / 449 / 440 for 3.15 / 3.14 / 3.13.

## Changed cases

Diffing the sorted PASS / FAIL / SKIP lines of each of the six conformance logs against the sqlite3 final's log of the same lane and OS gives **exactly eight added lines, all `PASS`, and nothing else**: `curses_module_surface`, `curses_terminfo`, `curses_window_pty`, `curses_window_output`, `curses_input_pty`, `curses_colors_modes`, `curses_panel_pty`, `curses_stdlib`. They pass on all six lane runs (on Windows they print the `ModuleNotFoundError` row). The failing sets are the sqlite3 final's: Linux 3.15 `socket_posix_names`, `time_struct_time_and_strftime`, `zlib_streams`; Linux 3.14 and 3.13 the first two; Windows none. No regression.

## pytest

Totals = sqlite3 final plus the new tests. The curses test files are `tests/test_posix_curses_core.py` 7, `_input.py` 9, `_loader.py` 21, `_output.py` 1, `_panel.py` 3, `_stdlib.py` 1, `_stress.py` 14, `_term.py` 1: **57 tests** (`pytest --collect-only`, a parametrized test counts once). Linux: 327 + 57 = 384 = 382 passed + 2 failed; skipped 28 and xfailed 2 unchanged. Windows: the 57 new tests skip (137 + 57 = 194 skipped), 221 = 219 passed + 2 failed. `test_windows_never_loads_posix_ffm` passed in the Windows gate (it is not among the failures, and was rerun alone afterwards: 1 passed).

**The two failures are real and are not in the ticket's files: `tests/test_licenses.py::test_runtime_java_files_carry_linking_exception` and `::test_other_compiler_and_tool_files_are_plain_gpl`**, on both OSes, from ticket 9's new files:
- `runtime/pyjvm315/runtime/PosixCursesDocs.java` has no `// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception` first line (the test checks the first three lines);
- `tools/gen_curses_docs.py` has no `# SPDX-License-Identifier: GPL-3.0-or-later` first line.
Ticket 10 does not own those files and the gates were not rerun after a fix, so the gate result stands as measured: pytest 2 failed on both OSes. The fix is one header line in each file, after which the totals become Linux 384 passed and Windows 221 passed (the sqlite3 final plus 57).

## Status regeneration (`STDLIB_STATUS.md`, `tools/stdlib_manifest.json`)

Bytes copied to `wt-n5-B` exactly (SHA-256 `90827d72...` for the report, `97bc3605...` for the manifest). **Manifest diff: 28 lines (+14 / -14), 14 module rows**, all as plan 2.6 predicts or explained:
- Plan 2.6, expected: `curses`, `curses.ascii`, `curses.has_key`, `curses.panel`, `curses.textpad` (both lanes) went from `compiles` / `missing-native: _curses` to `smoke`; the six `profiling.sampling.live_collector*` modules (3.15) went to `smoke` (U10 answered: they import and pass the smoke run).
- 3.13 `_pyrepl.curses` and `_pyrepl.unix_eventqueue` went from `missing-native: _ctypes` to `smoke`; `_pyrepl.unix_console` (3.13) moved from `missing-native: _ctypes` to `missing-native: unicodedata`, the same blocker its 3.15 row already had. `_pyrepl._minimal_curses` stays at `_ctypes`.
- Nothing else changed: `readline`, `rlcompleter`, `termios`, `tty`, `pty`, `getpass` and the `_ctypes` / `unicodedata` modules keep their rows.

**Report diff (consequences):** lane summary `smoke` 446 to 453 (3.13, +7) and 462 to 473 (3.15, +11); `compiles` 73 to 66 and 114 to 103. The blocker tables lose the "5 / 11 modules, missing-native: _curses" lines; `_ctypes` 14 to 11, `unicodedata` 9 to 10 (3.13 `_pyrepl.unix_console`); one table's last row now shows `encodings.utf_7` (`runtime-error: AttributeError: module 'codecs' has no attribute 'utf_7_encode'`, a row that was already in the manifest, moved up) and "3 further reasons" instead of 4. The two collapsed lane sections lose 7 and 11 rows (102 to 95 and 147 to 136 modules).

## methodsize

6728 methods checked, 0 over 8000 bytes, on both OSes (sqlite3 final: 6235).

## Trace lines (Linux gate tree `~/pyjvm-n5-A`, one 3.15 run of `import _curses` and `sqlite3.connect(':memory:')`, `PYJVM_CURSES_TRACE=1`, `PYJVM_SQLITE3_TRACE=1`, `PYJVM_SQLITE3_REQUIRE=vendored`, `TERM=xterm`, `LANG=C.UTF-8`)

```
pyjvm: _curses libraries libncursesw.so.6 ncurses 6.4.20240113 tinfo=yes
pyjvm: _sqlite3 library /tmp/t2-vlc6byb5/pyjvm315/runtime/native/linux-x86_64/libpyjvm_sqlite3.so 3.53.1 vendored
```

These come from a separate run after the gate (`lin_extra.sh`), as the sqlite3 final's did; the gate steps set the same switches in their scripts.

## Leftover check

After the last step and the trace and test reruns:
- no `java`, `pytest` or `stdlib_status` process on Windows or in WSL;
- no `hs_err*` or `replay_pid*` file in `wt-n5-A`, `~/pyjvm-n5-A`, `~/pyjvm-n5-B`, the scratch directory or `/tmp`;
- the run lock files are gone;
- `git status` of `wt-n5-A` and `~/pyjvm-n5-A` (ignoring the lane venvs) is clean; no database file, `.dll`, `.so` or jar in either tree.

## Not run / not verified

- The by-hand checklist on a real terminal (owner answer Q8 skipped it): resize by a window manager, Ctrl-Z, the mouse.
- Any host other than Ubuntu 24.04 with ncurses 6.4.20240113 (another distribution, ABI 5, a reentrant build, another `TERM` than `xterm` and `xterm-256color`).
- CPython's `test_curses` on 3.13 and 3.14 (the corpus imports only on 3.15) and on Windows (no curses there).
- `PYJVM_CURSES_STRESS=1` runs of `tests/test_posix_curses_stress.py` (ticket 8 ran them three times); the default counts ran in the gate.
- Windows `TERM`/`LANG` were not set (the Windows gate has none; the cases set their own).

## Not done in the phase (known differences, all in `JVM_BACKEND.md`)

- Unsliced `getstr`; half-delay lock hold up to tenths * 100 ms; a draw waits about 55 ms while `getch` waits; `addch` about 9.5x CPython.
- Count clamps (`hline` / `vline`, `scroll` / `insdelln`, `set_tabsize` with bit 15), where ncurses and CPython crash.
- Late panel removal and the `is`-temporary; the mutable panel type on 3.13 / 3.14 (`PyClass.mutableType`); panel method docstrings on 3.13 / 3.14.
- Terminal restore and exit statuses (SIGTERM 143, SIGINT 130 without a handler, SIGHUP 129), the endwin bytes in a pipe, the residual shutdown risks.
- Runtime-wide differences (`__flags__` bit 10, no `__basicsize__`, short type names in AttributeError texts, no `__text_signature__`, argument evaluation before method lookup), no `_C_API`, `locale.setlocale` returning `'C'`, native windows freed at a collection, `_curses.error` from `initscr` with an unusable `TERM`.

## Verdict

N6c-full passes on its own terms: no regression by case name on either OS; the eight curses cases pass on all six lane runs; every other case has the sqlite3 final's result; `compare.py` `problems: 0` on all six; methodsize 0 over 8000; the strict lane ran 32 of 32 units fresh with PASS 808; the status manifest changes only the curses-related rows of plan 2.6; the Linux and Windows pytest equal the sqlite3 final plus the 57 new tests, **except the two `test_licenses.py` failures** that ticket 9's two files cause (a header line each; see above) and that must be fixed before the group's PR.
