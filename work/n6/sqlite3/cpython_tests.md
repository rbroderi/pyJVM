# N6 ticket 11: CPython's sqlite3 tests under pyJVM

Tree: slot A (`~/pyjvm-n5-A`, n6 `7bf16c0` plus the fix-round-1 runtime change: `Sqlite3Cursor.java`, `Sqlite3Statement.java`, `Sqlite3Types.java`). Lane: Linux 3.15 (CPython 3.15.2 reference, corpus `~/cpython/Lib`).
The counts below are from the first run for the modules the fix did not touch (`test_userfunctions`, `test_types`, `test_transactions`, `test_hooks`, `test_factory`, `test_cli`,
`test_backup`, `test_dump`) and from the rerun after the fix (`r-r2/`) for `test_dbapi`, `test_regression`, `test_dbm_sqlite3` and `test_dbm`.
Method (ticket 0): `tools/run_cpython_test.py` through `work/n5/baseline/run_t0.py`, which substitutes `work/c1/regrtest_guard.py` as the runner
(`network` and `urlfetch` refused; `use_resources=audio,console,curses,largefile,decimal,subprocess,gui,walltime`). One module per invocation,
`--timeout 1800` inside `timeout -k 20 3700`, one run-lock slot per module, stdin `/dev/null`, a fresh `PYJVM_BUILD_CACHE`.
Library: `PYJVM_SQLITE3` unset, `PYJVM_SQLITE3_REQUIRE=vendored`; trace line `pyjvm: _sqlite3 library .../libpyjvm_sqlite3.so 3.53.1 vendored`
(Windows: `pyjvm_sqlite3.dll 3.53.1 vendored`). Raw outputs: `~/pyjvm-work/n6/sqlite/t11/r-r1/` (WSL), script `E:\pyjvm-work\n6\sqlite\t11\lin_cpy.sh`.
No test is deselected and no skip was added to a corpus file; the skips below are CPython's own and are the same on both lanes. No `hs_err*` file.

## Counts

"Differ" is the number of test ids whose status differs from CPython's. Every one is labelled below (36 in all; 41 before the fix, which made 5 ids pass).

| Module | CPython (run / skipped) | pyJVM (run / fail / error / skipped) | Differ |
| --- | --- | --- | --- |
| `test_sqlite3.test_dbapi` | 204 / 2 | 204 / 2 / 3 / 2 | 5 |
| `test_sqlite3.test_userfunctions` | 74 / 2 | 74 / 3 (2 ids) / 0 / 2 | 2 |
| `test_sqlite3.test_types` | 48 / 2 | 48 / 2 / 2 / 2 | 4 |
| `test_sqlite3.test_transactions` | 47 / 0 | 47 / 0 / 1 / 0 | 1 |
| `test_sqlite3.test_regression` | 38 / 0 | 38 / 0 / 2 / 0 | 2 |
| `test_sqlite3.test_hooks` | 32 / 1 | 32 / 1 / 0 / 1 | 1 |
| `test_sqlite3.test_factory` | 27 / 0 | 27 / 0 / 0 / 0 | 0 |
| `test_sqlite3.test_cli` | 19 / 1 | 19 / 0 / 0 / 1 | 0 |
| `test_sqlite3.test_backup` | 15 / 0 | 15 / 0 / 0 / 0 | 0 |
| `test_sqlite3.test_dump` | 8 / 0 | 8 / 0 / 0 / 0 | 0 |
| `test_dbm_sqlite3` | 30 / 1 | 30 / 0 / 0 / 1 | 0 |
| `test_dbm` | 55 / 4 | 38 / 0 / 3 / 1 | 21 |
| total | 597 | 580 run | 36 |

Label counts: `gc-timing` 3, `core` 12, `subprocess` 2, `other` 19, `cli` 0. Passing after the fix: the 3 `test_dbm_sqlite3` ids and the 2 `test_dbm` `TestCase_sqlite3` reorganize ids (rerun, same corpus).

The skips that both lanes share: `test_cli.Completion` (class skipped: no `readline`), the `too_large` / `overflow` tests that need a 2 GiB object
(`test_blob_get_item_error_bigint`, `test_blob_seek_overflow_error`, `test_too_large_blob`, `test_too_large_string`,
`test_func_return_too_large_blob`, `test_func_return_too_large_text`, `test_authorizer_concurrent_mutation_with_overflown_value`),
`test_dbm_sqlite3.URI.test_uri_windows`. `test_dbm` skips `test_whichdb_ndbm` on pyJVM (CPython runs it).
`test_dbm` ids on the JVM lane are named `__main__.*` for the generated classes; the table above matches them to `test.test_dbm.*` by class and method.

## Every differing id

### Fixed in fix round 1 (5 ids, now passing; rerun again after the RETURNING extension: same counts)
`dbm.sqlite3.open()` runs `self._cx.execute("PRAGMA journal_mode = wal")` and drops the cursor with a row unfetched. That PRAGMA is a write statement, so SQLite
does not autocommit later writes until the statement is reset, and pyJVM reset a dropped cursor only from the Cleaner. This was a data-loss bug, not a timing difference:
open "c", set a key, exit without `close()` lost the table and data (CPython keeps them), and a second connection got SQLITE_BUSY. Fix (`Sqlite3Cursor.execute`): a non-DML,
non-readonly statement that returns a row has all its rows copied out and the statement is reset at once; `fetch*` converts the buffered rows (converters, `text_factory`,
`row_factory`) at fetch time. Case `sqlite3_pragma_write` fails before the fix and passes after (3 lanes x 2 OSes). Ids: `test_dbm_sqlite3.ReadWrite.test_readwrite_unique_key`,
`ReadWrite.test_readwrite_delete`, `Misuse.test_misuse_double_create`; `test_dbm.TestCase_sqlite3.test_anydbm_reorganize_decreased_size`, `test_anydbm_reorganize_not_changed_content`.

### gc-timing (needs refcount-time release; 3)
These need a dropped object released by refcount at once. `gc.collect()` does not drain the Cleaner (it runs on its own thread), so these can still fail.
- `test_dbapi.ConnectionTests.test_connection_resource_warning`: the `ResourceWarning` of a dropped connection arrives after the three `gc_collect()` calls only
  some of the time (`rw_probe4.py`: the same body passes after a 0.5 s sleep). A cycle-free `del cx` is delivered by the Cleaner thread, not synchronously.
- `test_regression.RegressionTests.test_table_lock_cursor_dealloc`, `test_table_lock_cursor_non_readonly_select`: `drop table t` after dropping a cursor
  raises "database table is locked" (the cursor's statement is still active).

Also fixed in the same round: DML (INSERT/UPDATE/DELETE/REPLACE) `... RETURNING` had the same loss. Before the fix, with the cursor dropped and not fetched, a later insert and exit
without `close()` (`returning_probe.py`, autocommit connection), CPython kept both rows (count 2, visible to a second connection at once) and pyJVM 3.15 showed 0 and lost both (the
earlier committed table survived). Now the DML's rows are buffered and the statement reset at once, the same as the PRAGMA; the probe prints the CPython values. Values measured on CPython
3.13, 3.14 and 3.15 (identical, `ret_measure.py`): `lastrowid` is final at `execute`; `rowcount` is 0 at `execute` and until the fetch that returns the last row (`fetchone` / `fetchmany` /
`fetchall` / iteration), then `sqlite3_changes`; nothing changes at the final `None`. The buffer reports exactly that. `executemany` with RETURNING: more than one parameter set is
`InterfaceError` ("bad parameter or other API misuse") on all three lanes, matched (the rows are buffered only for the last parameter set, so the second bind still hits the active
statement); one parameter set keeps its rows like `execute`. Legacy mode: the RETURNING statement joins the implicit transaction, `rollback()` undoes it and the buffered rows stay fetchable
(as in CPython), a dropped one is committed by `commit()`.

Remaining difference (new, from buffering, not covered by a corpus test): in legacy mode `commit()` while a write RETURNING / write PRAGMA cursor still has unfetched rows raises
`OperationalError: cannot commit transaction - SQL statements in progress` on CPython (all three lanes, the transaction stays open); pyJVM has already reset the statement, so the
commit succeeds. The case avoids it. The cursor's remaining rows are the same either way. No data is lost, but code that catches that error and then rolls back keeps the insert on
pyJVM (CPython's rollback would undo it). Known difference.

Known limit (buffering): a huge RETURNING is buffered on the Java heap, about 1M rows of 100 characters per 256 MB. If the heap runs out, `execute` raises `RuntimeError` even though the write
was already applied (and committed in autocommit mode), so a retry would insert twice. CPython keeps those rows in native SQLite memory.

A buffered row whose conversion raises (a converter, invalid UTF-8 text) stays the current row, as in CPython: the next fetch raises again, and returns that row once the cause is fixed
(a converter fixed, or `text_factory = bytes`). `rowcount` for a DML is set only when the last row is returned. A raising `row_factory` consumes its row (CPython steps first). Case rows 11.
Remaining data-loss exposure: none known for a dropped write-statement cursor (DML, DML with RETURNING, write PRAGMA). Cursors of readonly statements (SELECT, read PRAGMA) keep their live
statement until the Cleaner runs: that blocks later writes and DDL ("database table is locked", VACUUM) for a while but loses no data (a dropped SELECT: count 3 on both). A cursor whose iteration is
abandoned half-way (`popitem()`, `clear()`) is a readonly SELECT. `executescript` (its own stepping loop) was checked by the reviewer and matches CPython.

The case `dbm_sqlite3_basic` now runs `reorganize()` and two open handles on one file with no polling. It still avoids `popitem()` / `clear()`
(they abandon a suspended iterator whose open SELECT blocks later writes until it is collected); that is commented in the case.

### core (12; minimal repros are plain Python, no sqlite3 unless said)
Scripts in `E:\pyjvm-work\n6\sqlite\t11\`: `core_repro.py`, `core_repro2.py`, `core_repro4.py`.
- `test_dbapi.BlobTests.test_blob_sequence_not_supported`: `object() + object()` raises "numeric operand required: object" (`PyRuntime.number`), CPython "unsupported operand type(s) for +".
  `Blob` has no `__add__` / `__mul__`, so it falls into the same path. (Same for `_thread.allocate_lock() * 5`, `re.compile("a") + re.compile("b")`.)
- `test_dbapi.ConnectionTests.test_connection_signature`: `inspect.signature(len)` and `inspect.signature([].append)` raise "not supported by signature" (CPython `(obj, /)`,
  `(object, /)`); native methods carry no `__text_signature__`. `signature(connection)` goes through `Connection.__call__`.
- `test_userfunctions.FunctionTests.test_param_surrogates`: `len(chr(0xD803) + chr(0xDE6D))` is 1 (a Java string joins the pair; CPython 2), so
  `con.execute("select ?", (that,))` binds U+10E6D instead of raising `UnicodeEncodeError`. Lone surrogates do raise.
- `test_userfunctions.WindowFunctionTests.test_win_exception_in_method` (subtest `meth='__init__'`; 2 failure records, 1 id): `patch.object(A, "__init__", side_effect=ValueError)`
  followed by `A()` does not call the patched `__init__` (a class attribute set after class creation is ignored by instantiation). `Sqlite3Callbacks` already words
  "'__init__' method raised error"; the plain-class aggregate test passes.
- `test_types.DeclTypesTests.test_number1`, `test_number2`: the converter is `float`; `float(b"5")` raises "numeric operand required: bytes" (CPython 5.0; also `float(bytearray(b"5"))`).
- `test_types.DateTimeTests.test_sqlite_date`, `test_sqlite_timestamp`: the deprecated default adapter / converter warn with `stacklevel=2`; the warning is attributed to
  `<native>` instead of the caller's file, because a native-type method (`NativeTypes`, filename `<native>`) counts as a stack frame. Repro (`core_repro4.py`, sqlite3):
  a Python function registered with `create_function` that calls `warnings.warn("w", DeprecationWarning, stacklevel=2)`, run from `con.execute("select f(1)")`: `x.filename` is `'<native>'`.
  (`sorted(key=cb)` and `map(cb, ...)` are attributed correctly.)
- `test_hooks.TraceCallbackTests.test_trace_handler_invalid_signature`: a lambda called with too few arguments reports `__py_lambda_71() missing required positional argument: 'y'`
  where CPython says `<lambda>() missing 6 required positional arguments: ...` (name and count format; `core_repro.py` / `core_repro2.py`; already in section 7, ticket 7).
- `test_dbm.WhichDBTestCase.test_whichdb`, `test_whichdb_sqlite3`, `test_whichdb_sqlite3_existing_db`: `setUp` calls `_imp._override_frozen_modules_for_tests`,
  which pyJVM's `_imp` lacks (`AttributeError`). Not sqlite-related; pre-existing (baseline.md (c)).

### subprocess (needs `sys.executable`; 2)
`sys.executable` is `pyjvm`, which is not an executable on `PATH`, so `subprocess.Popen([sys.executable, ...])` raises `FileNotFoundError: 'pyjvm'`.
- `test_dbapi.MultiprocessTests.test_ctx_mgr_rollback_if_commit_failed` (`subprocess.Popen` at test_dbapi.py:1962).
- `test_transactions.AutocommitAttribute.test_autocommit_disabled_implicit_shutdown` (`assert_python_ok` -> `interpreter_requires_environment` -> `subprocess.check_call([sys.executable, '-E', ...])`).

### other (19)
- `test_dbapi.ConnectionTests.test_connection_reinit` (1): documented difference of ticket 10 (plan section 7, ticket 10 and 4): an old cursor after `Connection.__init__` re-initialisation
  raises `ProgrammingError("Cannot operate on a closed database.")` on `fetchall()`; CPython keeps fetching from the zombie database. Strict xfail in `tests/test_sqlite3_threads.py`; the lead declined the fix.
- `test_dbm.TestCase_ndbm` (17 ids: 13 ok + 4 skipped on CPython) and `test_dbm.WhichDBTestCase.test_whichdb_ndbm` (CPython ok, pyJVM skipped; 18 in all): pyJVM has no `dbm.ndbm` / `_dbm` module, so the class is not generated and the whichdb test skips. Not sqlite-related.
  (`TestCase_dumb` 17 and `TestCase_sqlite3` 17 ids all exist on pyJVM; the two `reorganize` ids of `TestCase_sqlite3` that once differed now pass (see "Fixed in fix round 1").)

### cli (U9; 0)
`test_sqlite3.test_cli` passes completely (19 run, 1 skipped on both lanes: `Completion`, no `readline`). The tests call `sqlite3.__main__.main` in process (the `InteractiveSession` class, marked `requires_subprocess`, is run because
the guard enables the `subprocess` resource, and it passes). Beyond the tests, `E:\pyjvm-work\n6\sqlite\t11\cli_probe.py` drives `runpy.run_module("sqlite3", run_name="__main__")` with
`--version`, an SQL argument, errors, a bad flag, a stdin session with `.help`, `.version`, `.quit`, an unknown dot command and a continued line: the output is identical to CPython 3.15.2's
except the platform text "CTRL-Z" (Windows reference) against "CTRL-D" (Linux run) in the banner. The interactive completer (`sqlite3._completer`) needs `readline`, which pyJVM lacks; untested.

## Notes
- `test_dbm_sqlite3` takes 35 s on pyJVM (the other modules 0.1-11 s); the cause was not investigated.
- The T10 differences (old cursor after re-init, the re-init message race, a failed-close blob keeping its lock until GC, `in_transaction` / `total_changes` waiting for the lock) are not fixed here; only the first shows in a corpus test.
- The only runtime change is the fix-round-1/2 one above (buffering of write-statement rows); every remaining difference is outside `Sqlite3*.java` (core, gc-timing, subprocess) or a documented decision (re-init).
