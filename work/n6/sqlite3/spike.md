# N6 sqlite3 ticket 1: spike results

Scratch only. Throwaway module `_sqlite3x` (Sqlite3X.java) built in slot B, run on the 3.15 lane of Windows and WSL Linux; (h) on 3.13, 3.14 and 3.15 on both OSes. All evidence files are in this directory. No stop condition fired. No `hs_err*` file was produced anywhere.

Source of the spike module: slot B `runtime/pyjvm315/runtime/Sqlite3X.java` plus a two-line change to `ImportSupport.java`; saved as `t1.patch` here (the Java file is inside the patch). Slot B has been reset afterwards.

## a. Exceptions via classCreate: OK
Evidence: `t_ac-jvm-win-315.txt`, `t_ac-jvm-lin-315.txt`, `ac-cpy-win-315.txt` (CPython reference).
Module name `sqlite3`, repr `<class 'sqlite3.OperationalError'>`, hierarchy right, `except Error` catches a subclass raised from Java, `sqlite_errorcode` / `sqlite_errorname` set from Java survive pickle and copy, classes stay mutable. Windows and Linux output identical.

## b. U3 Java `__del__` on a native class: OK (no stop)
Evidence: `t_b-jvm-{win,lin}-315.txt`, `t_b2-jvm-win-315.txt`.
- Instances (and Python subclasses) are GcFinalizable; `del c; gc.collect()` delivers `__del__` on the creating thread.
- `ResourceWarning("unclosed database in <repr>")` is seen under `catch_warnings(record=True)`; not under the default filter, not for a closed connection.
- Under an error filter it goes to `sys.unraisablehook` with `err_msg=None` and the bound `__del__` as object (slightly unlike CPython's form).
- An instance whose creating thread has ended is delivered on the main thread.
- CAVEAT: cycles are delivered only after time. Five rapid `gc.collect()` calls did not deliver; polling with sleeps (up to 5 s) did. Plan 1.8 "gc.collect() delivers everything pending" is not guaranteed; tests must poll.

## c. Type rules (plan 1.3): OK, one workaround
- immutable type, no `__dict__`, subclassable: work.
- `PyManagedProperty` with refusing setter/deleter gives every CPython read-only text (precedent: `PosixSocketModule`).
- The text "'sqlite3.Connection' object has no attribute 'zzz' and no __dict__ for setting new attributes" is only produced by the runtime for sealed classes. It needs a Java `__setattr__` override calling `PyRuntime.setattrRaw` (snippet `connSetattr` in Sqlite3X.java). No core change. Subclasses still get a dict.
- Sealed `Blob`: `cannot create 'sqlite3.Blob' instances`, `type 'sqlite3.Blob' is not an acceptable base type`.
- Subclass that skips `__init__`: `Base Connection.__init__ not called.` from the state accessor.
- `Cursor()` needs a variadic `__init__` and a local check for `Cursor expected 1 argument, got 0`.

## d. NativeArgs.parse vs CPython TypeError texts
Evidence: `t_ac-jvm-win-315.txt` vs `ac-cpy-win-315.txt`.
Matches CPython: missing required argument (`... (pos 1)`), unexpected keyword, `argument for X() given by name ('x') and position (1)`, `takes at most N argument(s) (M given)` for clinic-keyword functions (`fetchmany`, `complete_statement`).
Needs a local helper: positional-only functions (`execute expected at least/at most N arguments, got M`, `Connection.execute() takes no keyword arguments`), `adapt`, `enable_callback_tracebacks` (`takes exactly one argument (n given)`), `connect()` own `takes at most 1 positional arguments (12 given)`, missing-vs-unexpected-keyword check order (`complete_statement(nope=1)`), `argument 1 must be str, not int`.

## e. Registration in NATIVE_NAMES only: OK (no stop)
Evidence: `t_e-jvm-{win,lin}-315.txt`, `t_e_star-jvm-*.txt`, `conf-win-315.log`, `conf-lin-315.log`.
- `import _sqlite3x` and `from _sqlite3x import Name` work from a compiled main.
- `from _sqlite3x import *` works in run-time-compiled modules and package chains (the `sqlite3/__init__` -> `dbapi2` -> `_sqlite3` pattern).
- Star import in the AOT-compiled main fails with CompileError; `_socket` behaves identically (general rule, harmless for real use).
- `sys.builtin_module_names` gains the name, stays sorted.
- Conformance with the change on 3.15, both OSes: `native_stdlib_modules`, `sys_attrs`, `operator_native`, `import_runtime_sysmodules` (7 sub-cases) all pass.

## f. Python upcalls through FFM incl. U5 recursion: OK (no stop)
Evidence: `t_f-jvm-*-315.txt`, `t_f_rec-{default,deep}-jvm-*-315.txt`.
One global upcall stub with an id as user data; Python exception becomes `OperationalError: user-defined function raised exception`; nested downcall inside an upcall works; upcall on a second Python thread runs there; 100,000 upcalls fine; `xDestroy` fires. Unbounded recursion inside the upcall (default limit and `setrecursionlimit(10**7)`): the runtime turns StackOverflowError into RecursionError, the JVM survives, caller gets OperationalError, connection stays usable.

## g. U4 SQLite worker threads calling collations: OK (no stop)
Evidence: `t_g-{java,python}-jvm-*-315.txt`, `t_g2-jvm-*`, `t_g2-deep-jvm-*`.
With `PRAGMA threads=4`, `cache_size=-256`, 200,000 rows: about 82% of collation callbacks (2.75M of 3.36M for ORDER BY, 2.91M of 3.45M for CREATE INDEX) arrive on 60-100 distinct native-created `Thread-N` threads. Same on both OSes. A Python collation on them does not crash, sorts correctly, sees `_DummyThread`. A Python exception raised there is surfaced after the step via a static `pending` field. RecursionError is caught on those threads even at limit 10M.
DESIGN CHANGE: plan 1.6 ("no Python on a foreign thread; byte-wise compare plus pending ProgrammingError") is unnecessary. Run Python, store the first exception atomically in `pending`, re-raise on the stepping thread.

## h. Stdlib imports on three lanes: OK
Evidence: `t_h-jvm-{win,lin}-{313,314,315}.txt`.
`datetime`, `time`, `collections.abc`, `argparse`, `code`, `pathlib`, `contextlib` and 39 others import on all six lane/OS combinations; `code.InteractiveConsole` and `argparse` work. Only `readline` and `_csv` are missing; sqlite3 does not need them.

## i. Per-row cost, 1,000,000 rows x 4 columns
Evidence: `t_i-jvm-{win,lin}-315.txt`, `t_i_cpy-{win,lin}-315.txt`.
| Case | Windows | Linux |
| --- | --- | --- |
| Java loop reading 4 columns | 0.23-0.28 s | 0.22-0.38 s |
| Java loop plus PyTuple rows | 0.25-0.28 s | 0.36-0.58 s |
| CPython `fetchall` | 0.43-0.51 s | 0.53-0.63 s |
pyJVM is at or below CPython on both OSes, so the per-row design has headroom.

## Runner scripts
`jrun.py`, `wrun.ps1`, `wconf.ps1`, `lrun.sh`, `lin_all.sh`, `refresh_b.sh`, `apply_patch.sh`; build caches `bc-*`, `bcc-*`, `cc-*`, `jc` are disposable.
