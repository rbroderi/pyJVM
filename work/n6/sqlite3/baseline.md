# N6 sqlite3: baseline (ticket 0)

Tree: `E:\pyjvm-work\wt-n5-A` (slot A), branch `n6-t0` cut from `n6` at `dc60761`; WSL clone `~/pyjvm-n5-A` at `dc60761` (`win/n6`). Written 2026-12-03. Scratch and logs: `E:\pyjvm-work\n6\sqlite\t0\`. No runtime, test, tool or compiler file changed.

## (a) Today's failure under pyJVM

Case `E:\pyjvm-work\n6\sqlite\t0\baseline_imports.py` (tries `__import__` of each name, prints the exception), run through `pyjvm315.conformance --selfhosted` (CPython reference and pyJVM, same interpreter) on each lane. Logs: `imports_win.log`, `imports_lin.log`.

| Name | CPython 3.13 / 3.14 / 3.15, Windows and Linux | pyJVM, 3.13 / 3.14 / 3.15, Windows and Linux (six runs, identical) |
| --- | --- | --- |
| `import _sqlite3` | ok | `ModuleNotFoundError: No module named '_sqlite3'` (`name='_sqlite3'`) |
| `import sqlite3` | ok | the same error (raised by `from _sqlite3 import *` in `sqlite3.dbapi2`) |
| `import dbm.sqlite3` | ok | the same error |

## (b) `STDLIB_STATUS.md` rows (at `dc60761`)

Lane 3.13 (5 modules, "Top blockers" table, line 44): `| 5 | missing-native: _sqlite3 | `dbm.sqlite3`, `sqlite3`, `sqlite3.__main__`, `sqlite3.dbapi2`, `sqlite3.dump` |`
Lane 3.15 (6 modules, line 77): `| 6 | missing-native: _sqlite3 | `dbm.sqlite3`, `sqlite3`, `sqlite3.__main__`, `sqlite3._completer`, `sqlite3.dbapi2`, ... |` (the sixth is `sqlite3.dump`)
"Modules that are not at `smoke`", all `compiles | missing-native: _sqlite3`: lane 3.13 lines 144 (`dbm.sqlite3`), 177 (`sqlite3`), 178 (`sqlite3.__main__`), 179 (`sqlite3.dbapi2`), 180 (`sqlite3.dump`); lane 3.15 lines 277 (`dbm.sqlite3`), 336 (`sqlite3`), 337 (`sqlite3.__main__`), 338 (`sqlite3._completer`), 339 (`sqlite3.dbapi2`), 340 (`sqlite3.dump`). (`sqlite3._completer` is in the 3.15 rows only, although `_completer.py` exists in the 3.13 tag too: not explained here.) The same ticket 12 regenerates these rows.

## (c) CPython's tests under pyJVM today (Linux, 3.15 lane)

`~/pyjvm-n5-A`, one module per invocation, `tools/run_cpython_test.py` through `work/n5/baseline/run_t0.py` (wrapper that substitutes `work/c1/regrtest_guard.py` as the runner; the guard refuses `network` / `urlfetch`), `--timeout 1800` inside `timeout -k 20 2400`, run-lock slot per module, stdin `/dev/null`, corpus `~/cpython/Lib`. Script `lin_cpy.sh`, outputs `E:\pyjvm-work\n6\sqlite\t0\r1\`. The first module took 5 min (cold build of the self-hosted compiler), the others 16-40 s. No `hs_err*` or `replay_pid*` file.

Every `test_sqlite3.*` module and `test_dbm_sqlite3`: pyJVM result `skipped-module No module named '_sqlite3'` (one row per module), CPython 3.15.2 gives these counts (the "differ" count of the tool is tests + the module row):

| Module | CPython | pyJVM |
| --- | --- | --- |
| `test_sqlite3.test_dbapi` | 204 (202 ok, 2 skipped) | skipped-module |
| `test_sqlite3.test_userfunctions` | 74 | skipped-module |
| `test_sqlite3.test_types` | 48 | skipped-module |
| `test_sqlite3.test_transactions` | 47 | skipped-module |
| `test_sqlite3.test_regression` | 38 | skipped-module |
| `test_sqlite3.test_hooks` | 32 | skipped-module |
| `test_sqlite3.test_factory` | 27 | skipped-module |
| `test_sqlite3.test_cli` | 19 | skipped-module |
| `test_sqlite3.test_backup` | 15 | skipped-module |
| `test_sqlite3.test_dump` | 8 | skipped-module |
| `test_dbm_sqlite3` | 30 (29 ok, 1 skipped) | skipped-module |

`test_dbm`: CPython 55 run (51 ok, 4 skipped); pyJVM 21 run (17 ok, 3 skipped, 1 error). CPython's 55 are `TestCase_dumb` 17, `TestCase_ndbm` 17 (13 ok, 4 skipped), `TestCase_sqlite3` 17 and `WhichDBTestCase` 4. pyJVM is 34 short: the 17 `TestCase_sqlite3` tests do not exist (the class is not generated without `dbm.sqlite3`), and the 17 `TestCase_ndbm` tests do not exist either (no `_dbm`; not sqlite-related); and `test_whichdb_sqlite3` and `test_whichdb_sqlite3_existing_db` are skipped (3 skipped in total: those two and `test_whichdb_ndbm`). The 1 error, `WhichDBTestCase.test_whichdb` (`_imp` has no attribute `_override_frozen_modules_for_tests`), is unrelated to sqlite3 and pre-existing.

## (d) Gate baseline

`git diff --stat 2519bc3 n6 -- runtime pyjvm315 tests tools` is empty (the only change from `2519bc3` to `n6` is `work/n6_sqlite3_plan.md`, 468 lines). The N5 final (`work/n5/checkpoint_final.md`) is the baseline: Linux pytest 245 passed / 27 skipped, 3.15 453 / 3 / 3, 3.14 439 / 2 / 18, 3.13 430 / 2 / 27, strict 808 PASS; Windows pytest 139 / 136, 3.15 456 / 0 / 3, 3.14 441 / 0 / 18, 3.13 432 / 0 / 27; methodsize 5763, 0 over 8000.

## (e) Environment (U6)

Scripts that touch the environment (nothing removes a `PYJVM_*` variable, so `PYJVM_SQLITE3*` set by the caller reaches the JVM):
- `work/c1/kmin.sh:24` `unset PYTHONDONTWRITEBYTECODE`; `:27` `export PYTHONPATH="$TREE" PYJVM_TREE="$TREE"`.
- `work/n0/conf_cases.sh:8` `export PYTHONPATH="$TREE"`; `:18` `export PYJVM_BUILD_CACHE=$W/bc-$N-conf-$lane PYJVM_CACHE=$W/c-$N-conf-$lane`.
- `work/n0/run_cases_n0.ps1:13` `$env:PYTHONPATH = $Tree`; `:15` `Remove-Item Env:PYTHONDONTWRITEBYTECODE`; `:16` `$env:Path = "$HOME\.local\bin;" + $env:Path`; `:20-21` `PYJVM_BUILD_CACHE`, `PYJVM_CACHE`.
- `work/c1/wmin.ps1:14-18` `PYJVM_WORK`, `PYJVM_MAIN`, removes `PYTHONDONTWRITEBYTECODE`, rebuilds `Path` from Machine + User; `:51` `PYTHONPATH`; `:112-113` the two caches.
- The conformance driver `pyjvm315/conformance.py:30-37` (`_run`): `env = os.environ.copy(); env.update(extra_env)`, plus `setdefault` of `PYTHONHASHSEED=0`, `PYTHONIOENCODING=utf-8`; the JVM's extra variables are `PYJVM_LANG_VERSION`, `PYJVM_STDLIB` (and `PYJVM_HOME`, `PYJVM_PYTHON` when not self-hosted). So both the CPython and the JVM side inherit everything exported by the caller. `kmin.sh` and `wmin.ps1` call these scripts and inherit the same way. The `tests/test_import_runtime.py` pytest runs `compare_file` with the pytest process's environment.

`'_sqlite3' in sys.builtin_module_names` on the six references (case output above): **Windows 3.13 / 3.14 / 3.15: False** (separate `_sqlite3.pyd`); **Linux 3.13 / 3.14 / 3.15: True** (built into the interpreter). pyJVM today: False on all six. `ImportSupport.java:500-501` builds the tuple from `NATIVE_NAMES` (a sorted `TreeSet`), so adding `_sqlite3` makes it True on pyJVM Windows too, where CPython says False.

Existing cases or pytests that print or test `sys.builtin_module_names` (none lists it or tests `_sqlite3`, so adding `_sqlite3` to `NATIVE_NAMES` changes no compared output):
- `tests/conformance/import_runtime_sysmodules/main.py:90` (tuple equals its sorted self; `"sys" in`);
- `tests/conformance/operator_native.py:40` (`'_operator' in`);
- `tests/conformance/sys_attrs.py:6` (tuple type; `"sys"`, `"builtins" in`).
`tests/conformance/native_stdlib_modules/main.py` (run by `test_native_stdlib_modules_match_cpython` in `tests/test_import_runtime.py:118`) prints no native module list: only itertools, math, errno, time, contextvars and collections behaviour. `SysExtras.java:225,238` lists `_sqlite3` and `sqlite3` in the `sys.stdlib_module_names` table already.

## Other facts for later tickets
- Slots: `E:\pyjvm-work\n6\mkslots.sh` and `refresh_one.sh` (changed from the N5 copies only by `win/n5` to `win/n6`, an optional slot list for `mkslots.sh` and an optional ref argument for `refresh_one.sh`). Slot A (WSL `refresh_one.sh A win/n6`, `mkslots.sh A`) refreshes to `dc60761`; `codecs_cjk_basic` passes from slot A on Windows (`run_cases_n0.ps1`, lane 315) and Linux (`conf_cases.sh`, lane 315). Slot B was not touched: it already sits at `dc60761` on both OSes (read-only check).
- Archive `E:\pyjvm-work\n6\sqlite_dl\sqlite-amalgamation-3530100.zip` is in place (the lead had already moved it).
- `tests/test_licenses.py` (4 tests) passes with `work/n6/sqlite3/measure/src/` present: it scans only `runtime/`, `pyjvm315/`, `tools/` and `tests/`, so the CPython sources stay committed under `work/`.
