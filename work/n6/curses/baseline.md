# N6 `_curses` baseline (ticket 0)

Tree: branch `n6` at `6c6a161` (the plan), slot A (Windows worktree `E:\pyjvm-work\wt-n5-A`, branch `n6-c0`; WSL clone `~/pyjvm-n5-A`). Reference interpreters: 3.13.18, 3.14.10, 3.15.2 (Windows `E:\pyjvm\.venv31x`, Linux `~/pyjvm-n5-A/.venv31x`). Evidence is in `work/n6/curses/measure/` (sources `src/`, probes `probe_A.py` to `probe_G.py`, outputs `ref/`, `preconditions.tsv`, `errnames-313/314/315.tsv`, `sysncurses.py` and `sysncurses-out.txt`, `check_rows.py`, `spotcheck_errnames.py`, `cmp.py`, the runners) and `work/n6/curses/baseline/` (the scripts and logs of this file). Tool: `tools/pty_run.py`.

## 0. What the probes show against plan 3.3 and 3.4

Probe outputs (rows per lane 313 / 314 / 315): A 164 / 165 / 165, B 95 x3, C 673 x3, D 410 x3, E 346 / 357 / 357, F 253 x3, G 197 x3; Windows: 7 ImportError rows and 2 name rows per lane (all three lanes equal). Every probe ran under `setsid -w`, stdin `/dev/null`, a private pty, a `timeout -k 5 300`; no crash, no `hs_err*` file.

`measure/check_rows.py ref` checks 74 claims on 3.13 and 3.14 and 75 on 3.15 (the rows of 3.3 and the lane rows of 3.4 that a probe can show; lane rows count only on their lanes): **73 hold on each of 3.13 and 3.14 and 74 on 3.15. One claim misses on all three lanes:**

- Plan 3.3 says `has_key(KEY_LEFT)` is false for `xterm`. The reference returns **True** on the three lanes (`_curses.has_key(_curses.KEY_LEFT) -> True`, probe D row 305). Ticket 5 must use True. (`has_key(65)`, `has_key(-1)` are False.)

Findings that correct or extend the plan, each from a row in `ref/`:
- Second `setupterm` (3.4 last rows): the source row "3.13 calls the library again" is **wrong in effect**: probe B5 shows all three lanes skip the call once the flag is set (`setupterm('vt100')` after `setupterm('xterm')` keeps the xterm capabilities on every lane). Probe B label says so.
- `termattrs()` is `2164260608` on 3.13 and 3.14 and `-2130706688` on 3.15 (as 3.4 says); the system library 6.4 gives `2164195328` / `-2130771968` (`sysncurses-out.txt`), so the value differs by the library as well: a `library` row, to print `termattrs() & A_BOLD` rather than the number.
- `init_pair(64, 1, 2)` succeeds on all lanes although `COLOR_PAIRS` is 64 (the extended-pair call has no such limit; only 99999999 raises "Color pair is greater than COLOR_PAIRS-1 (63)."). `init_pair(0, 1, 2)` and `init_pair(1, -1, -1)` before `use_default_colors()` raise `_curses.error: init_extended_pair() returned ERR` (3.13, 3.14) or `init_extended_pair() (called by init_pair()) returned ERR` (3.15); after `use_default_colors()` the second succeeds. See probe E2.
- `curses.ACS_*` is absent from `curses` until `curses.initscr()` (probe G1); `curses.LINES` / `COLS` likewise; `curses.__version__` does not exist (only `_curses.__version__`).
- `tigetstr` of an unknown capability returns `None` (C `(char *)-1` and `NULL` both map to `None`; `sysncurses.py` S7 shows the library returns `-1` for an unknown name).
- Panel `p1.move(-1, 0)` is `move_panel() returned ERR` on 3.13 and 3.14, `move_panel() (called by move()) returned ERR` on 3.15 (probe F5).

Lane diffs between the outputs (`cmp.py`, differing lines): A 313-314 27, 314-315 0; B 0, 0; C 48, 94; D 32, 26; E 11, 10; F 0, 42; G 0, 2. All are explained by 3.4 and the tables.

`measure/spotcheck_errnames.py ref`: per lane the first 20 distinct C-named error texts of the probe outputs against `errnames-31x.tsv`: **20 of 20 found on each lane** (an earlier run found 19 of 20 on 3.14 and 3.15: the table lacked `window.chgat` because the extractor did not read a method-table entry split over two lines; fixed, tables regenerated, 74 window methods per lane, module functions 79 / 80 / 80, `preconditions.tsv` 509 rows).

`sysncurses.py` (system ncurses 6.4.20240113 through ctypes, reference interpreter 3.15, private pty, `setsid -w`): all 43 `ACS_*` values equal the reference (U11 holds: base table plus the 11 aliases, `A_ALTCHARSET` bit only); `newscr`, `curscr`, `stdscr`, `LINES`, `COLS`, `TABSIZE`, `acs_map` are data symbols of **libtinfo.so.6** (U4: `newscr` is exported there, reached through libncursesw as well), `ESCDELAY`, `COLORS`, `COLOR_PAIRS` of **libncursesw.so.6**; `keyname` names agree with the constants except `KEY_Fn` -> `KEY_F(n)` (64 names), `KEY_MIN` -> `KEY_BREAK`, `KEY_MAX` -> NULL; `tigetstr('colors')` is `(char *)-1`; `tparm` with too few arguments reads garbage (`b'\x1b[4;3174637H'`), so the port must pass nine integers; `MEVENT` is 20 bytes (`getmouse` wrote 20); `cchar_t` is 28 bytes (`setcchar` wrote 28 for one, two and six characters, return 0 before and after `newterm`); `setcchar` works before `newterm` (U4, second half); signals after `newterm`: `SIGTERM`, `SIGTSTP`, `SIGWINCH` get handlers, `SIGHUP`, `SIGQUIT` stay default, `SIGINT` keeps the interpreter's handler.

## (a) Today's failure for `import _curses`, `_curses_panel`, `curses`

Scratch case `work/n6/curses/baseline/baseline_imports.py` through `pyjvm315.conformance --selfhosted`, with run locks (`lin_imports.sh`, `win_imports.ps1`; logs `imports_lin.log`, `imports_win.log`).

| OS | Lane | CPython | pyJVM today |
| --- | --- | --- | --- |
| Linux | 3.15, 3.14, 3.13 | every import `ok`; `_curses` and `_curses_panel` in `builtin_module_names` | FAIL: `import _curses`, `curses`, `curses.panel`, `curses.ascii`, `curses.textpad`, `curses.has_key`: `ModuleNotFoundError: No module named '_curses'` (`name == '_curses'`); `import _curses_panel`: `No module named '_curses_panel'` (`name == '_curses_panel'`); neither in `builtin_module_names`; `_curses in stdlib_module_names` True |
| Windows | 3.15, 3.14, 3.13 | the same `ModuleNotFoundError` rows (curses is POSIX only) | PASS: output identical to CPython on all three lanes (nothing to do on Windows) |

## (b) `STDLIB_STATUS.md` rows of plan 2.6 (at `6c6a161`; the file has the lanes 3.13 and 3.15 only)

Lane 3.13 (section "Top blockers, lane 3.13", lines 40 and 43, and the detail table):
- `| 14 | missing-native: _ctypes | `_pyrepl._minimal_curses`, `_pyrepl.curses`, `_pyrepl.unix_console`, `_pyrepl.unix_eventqueue`, `ctypes`, ... |`
- `| 5 | missing-native: _curses | `curses`, `curses.ascii`, `curses.has_key`, `curses.panel`, `curses.textpad` |`
- detail rows 103, 108, 116, 117: `_pyrepl._minimal_curses`, `_pyrepl.curses`, `_pyrepl.unix_console`, `_pyrepl.unix_eventqueue`: `compiles | missing-native: _ctypes`; rows 136-140: `curses`, `curses.ascii`, `curses.has_key`, `curses.panel`, `curses.textpad`: `compiles | missing-native: _curses`.

Lane 3.15 (line 73 and the detail table):
- `| 11 | missing-native: _curses | `curses`, `curses.ascii`, `curses.has_key`, `curses.panel`, `curses.textpad`, ... |`
- detail rows 264-268: the five `curses*` modules, `compiles | missing-native: _curses`; rows 313-318: `profiling.sampling.live_collector`, `.collector`, `.constants`, `.display`, `.trend_tracker`, `.widgets`: `compiles | missing-native: _curses`; rows 229-230: `_pyrepl.unix_console`, `_pyrepl.unix_eventqueue`: `compiles | missing-native: unicodedata`.
- `readline`, `rlcompleter`, `termios`, `tty`, `pty`, `getpass` are not in the "not at smoke" tables (already `smoke`, as 2.6 says).

## (c) `test_curses` through `work/c1/regrtest_guard.py`, Linux 3.15

Script `baseline/t0_test_curses.sh` (own session, `timeout -k 20 700`, stdin `/dev/null`, `PYJVM_CPYTHON_LIB=~/cpython/Lib`, no network; the pty mode runs the same command under `tools/pty_run.py`). Outputs in `baseline/test_curses_term_xterm/`, `baseline/test_curses_term_default/`, `baseline/test_curses_jvm/`.

| Run | TERM | ok | skipped | skipped tests |
| --- | --- | --- | --- | --- |
| CPython, no terminal | `xterm` | **108** | **4** | `test_endwin`, `test_prog_mode`, `test_wrapper` (requires terminal), `test_init_color` (cannot change color) |
| CPython, private pty | `xterm` | **111** | **1** | `test_init_color` |
| CPython, no terminal | `xterm-256color` (the `wsl -e` default) | 109 | 3 | the three "requires terminal" tests |
| CPython, private pty | `xterm-256color` | 112 | 0 | none |
| pyJVM today (`run_cpython_test.py` through `work/n5/baseline/run_t0.py --jvm-only`, one run-lock slot, cold caches, 12 minutes wall) | | | | `test_curses` is `skipped-module No module named '_curses'` (not an error line; the module skips) |

The plan's numbers reproduce with `TERM=xterm`. **The counts depend on `TERM`** (`xterm-256color` can change colours, so `test_init_color` runs): ticket 9 must set `TERM=xterm` for its runs or compare against the `TERM` actually in use.

## (d) Gate baseline

`work/n6/sqlite3_checkpoint_final.md` (N6-full on `c56620e`: every lane N5 final plus the 15 sqlite cases, compare problems 0 on six lane runs, strict 808 PASS, methodsize 6235 with 0 over 8000, Linux pytest 327 / 28 / 2 xfailed, 3.15 468 / 3 / 3, 3.14 454 / 2 / 18, 3.13 445 / 2 / 27; Windows pytest 221 / 137 / 2, 3.15 471 / 0 / 3, 3.14 456 / 0 / 18, 3.13 447 / 0 / 27).

`git diff --stat c56620e n6 -- runtime pyjvm315 tests tools`:

```
 tools/stdlib_manifest.json | 12 ++++++------
 1 file changed, 6 insertions(+), 6 deletions(-)
```

(Only the regenerated manifest, the six sqlite rows of ticket 12; nothing under `runtime`, `pyjvm315`, `tests`. After this ticket the diff adds the new `tools/pty_run.py` only.) Commits since `c56620e`: `c8a2ea7` (ticket 12), `905581c`, merge `e5009bb`, `6c6a161` (the plan).

## (e) U5: the environment the gate scripts give a case

Lines that export or scrub the environment (none of them sets or unsets `TERM`, `LANG`, `LC_ALL` or `LC_CTYPE`):
- `work/n0/conf_cases.sh` (under `kmin.sh`, `linux_gates.sh`): `. ~/pyjvm-env.sh`; `export PYTHONPATH="$TREE"`; `export PYJVM_BUILD_CACHE=$W/bc-$N-conf-$lane PYJVM_CACHE=$W/c-$N-conf-$lane`; the run is `perl -e '$SIG{INT}="DEFAULT"; exec @ARGV' "$PYX" -m pyjvm315.conformance ...`.
- `work/c1/kmin.sh`: `. ~/pyjvm-env.sh`; `unset PYTHONDONTWRITEBYTECODE`; `export PYTHONPATH="$TREE" PYJVM_TREE="$TREE"`; its own start line asks for `setsid -w perl -e '$SIG{HUP}=$SIG{QUIT}="DEFAULT"; exec @ARGV' ...`.
- `work/n0/linux_gates.sh`: `export JAVA_HOME`, `export PATH`, `export PYTHONPATH`, `export PYJVM_LOCK=/mnt/e/pyjvm-work/run.lock`, `export PYJVM_BUILD_CACHE ... PYJVM_CACHE`, `unset PYJVM_BUILD_CACHE PYJVM_CACHE`.
- N6 gate wrappers (`E:\pyjvm-work\n6\sqlite\t12\gate_step.sh`, `lfull.sh`): `unset PYTHONDONTWRITEBYTECODE`; `export PYJVM_LOCK_EXCLUSIVE=1`; `export PYJVM_TREE=$HOME/pyjvm-n5-A`; `export PYTEST_ADDOPTS="--timeout 1200"` for pytest.
- `work/n0/run_cases_n0.ps1` (under `wmin.ps1`, `wfull.ps1`): `$env:PYTHONPATH = $Tree`; `Remove-Item Env:PYTHONDONTWRITEBYTECODE`; `$env:Path = "$HOME\.local\bin;" + $env:Path`; `$env:PYJVM_BUILD_CACHE`, `$env:PYJVM_CACHE`.
- `work/c1/wmin.ps1`: `$env:PYJVM_WORK`, `$env:PYJVM_MAIN`, `Remove-Item Env:PYTHONDONTWRITEBYTECODE`, `$env:Path = ...Machine + User`; `E:\pyjvm-work\n6\sqlite\t12\wfull.ps1`: the same plus `$env:PYJVM_LOCK_EXCLUSIVE = '1'` and `$env:PYTHONPATH = $tree`.
- `~/pyjvm-env.sh`: `JAVA_HOME`, `PATH`, `PYTHONPATH`, `PYJVM_LOCK`.

Values a case sees (temporary case `tests/conformance/zz_n6c_env.py`, printing `os.environ.get` of 10 names, run through `conf_cases.sh` under `setsid -w perl ...` from a `wsl -e` shell, and through `run_cases_n0.ps1`; the file was removed from both trees afterwards, `git status` shows no `tests` change):

| OS | Interpreter | `TERM` | `LANG` | `LC_ALL` | `LC_CTYPE`, `LANGUAGE`, `COLUMNS`, `LINES`, `TERMINFO`, `TERMINFO_DIRS` |
| --- | --- | --- | --- | --- | --- |
| Linux, lanes 3.15 / 3.14 / 3.13 | CPython | `xterm-256color` | `C.UTF-8` | unset | unset |
| Linux, lanes 3.15 / 3.14 / 3.13 | pyJVM | `xterm-256color` | `C.UTF-8` | unset | unset |
| Windows, lanes 3.15 / 3.14 / 3.13 | CPython | unset | unset | unset | unset |
| Windows, lanes 3.15 / 3.14 / 3.13 | pyJVM | unset | unset | unset | unset |

The values are inherited from the calling shell, not set by any gate script, so a case must set `TERM=xterm` itself (the prologue of 2.2 does: `probe_util.begin()`), and the locale step of 1.5 must not rely on `LANG`. Stdin is not a tty for the JVM in either OS; under CPython on Windows stdin is inherited (tty True in the agent shell), stdout is a pipe on both.

## Tools and notes
- `tools/pty_run.py` self-test (first round, WSL, `setsid -w`; the fix-round tests are `measure/test_pty_run.py`): `--signal TERM@1 -- sleep 20` exit 143 after 1.03 s; `--timeout 2 -- sleep 20` exit 124 after 2.04 s and the child reaped; `--feed 68690a -- head -n 1` echoes `hi`; `--rows 30 --cols 100 -- stty size` prints `30 100`; `-- sh -c 'tty; exit 7'` prints a `/dev/pts/N` and exits 7; no `sleep` left over. It also ran the whole `test_curses` guard run above (32060 bytes, 0.70 s, exit 0).
- `tests/test_licenses.py`: 4 passed with `tools/pty_run.py` in place (GPL header; `work/` is not scanned).
- Running a curses probe that reads input without `cbreak()` hangs (cooked mode waits for a newline): probe G first hung in `Textbox.edit`; fixed by `cbreak()` and `noecho()` rows; `measure/dbg_hang.sh` (faulthandler dump after 25 s) found it. Every lane run has `timeout -k 5 300`.
