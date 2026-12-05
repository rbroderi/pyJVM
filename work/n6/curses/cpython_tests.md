# N6 curses ticket 9: CPython's `test_curses` under pyJVM

Tree: slot A (`~/pyjvm-n5-A`, n6 `1f4a1bf`, curses tickets 2-8 merged) plus the ticket 9 diff and its fix round 1 (`tools/run_cpython_test.py --pty`; window and panel methods get `__qualname__` and
`__doc__`; the shutdown step skips `endwin` on a non-tty). Lane: Linux 3.15 (CPython 3.15.2 reference, corpus `~/cpython/Lib`). Library: the system ncurses 6.4 for pyJVM, the static 6.5 of the reference
build for CPython.
Method (baseline.md (c)): `tools/run_cpython_test.py` through `work/n5/baseline/run_t0.py`, which substitutes `work/c1/regrtest_guard.py` as the runner (`network` and `urlfetch` refused;
`use_resources=audio,console,curses,largefile,decimal,subprocess,gui,walltime`). `setsid -w` own session (the driver script refuses to run outside one), stdin `/dev/null`, `--timeout 1800` inside
`timeout -k 20 3700`, one run-lock slot, `TERM=xterm`, `LANG=C.UTF-8`, `PYJVM_SQLITE3` unset and `PYJVM_SQLITE3_REQUIRE=vendored`, no network. Script `E:\pyjvm-work\n6\curses\t9\cpy.sh`
(mode `nopty` = pipes, no terminal; mode `pty` = `--pty`), counts from `analyze.py`; raw outputs of the final runs `logs/f1-nopty.*` and `logs/f2-pty.*`; the first-round runs (`logs/r3-nopty.*`,
`logs/r2-pty.*`) are kept for the before/after figures.
No test is deselected (the guard's default deselections name only `test_socket`, `test_events` and `test_selectors` tests), no skip was added to a corpus file, no `hs_err*` file appeared in the tree or scratch.
The test run itself takes 10 s ("Ran 112 tests in 10.6s").

## `--pty`

`python tools/run_cpython_test.py --pty ...` runs each lane's child (the CPython lane and the java process) with stdin, stdout and stderr on a private pty through `tools/pty_run.py` (master opened with
`O_NOCTTY`, the child in its own session with the slave as controlling terminal), `TERM=xterm`, 24x80. The two streams arrive as one, and `RESULT` / `SUMMARY` are parsed from the drained bytes. In this
mode the keywords are searched inside each line, because a pty adds carriage returns and curses can leave terminal bytes in front of a line: the first `RESULT` or `SUMMARY` in a line wins and its
status is the rest of that line (the pattern's `(.*)` is greedy). When the JVM produced no results, the tail of the drained output is printed (stderr is empty in this mode). **Without `--pty` nothing
changes** (the old `parse` and `subprocess.run` calls are the same code): `test_sqlite3.test_backup` through the unchanged path gives 15 tests match, 0 differ, as in the sqlite3 ticket 11 run
(`logs/sq-nopty.txt`).

## Counts (after fix round 1)

CPython's own results are the reference; "differ" counts test ids whose status differs from CPython's. Every id is read by the old parser in both modes (112 `RESULT` lines at the start of a line).

| Mode | CPython ok / skipped | pyJVM ok / skipped / error | Differ |
| --- | --- | --- | --- |
| no terminal (stdin `/dev/null`, stdout a pipe) | 108 / 4 | 107 / 5 / 0 | 1 (tool: "111 tests match, 1 differ") |
| `--pty` | 111 / 1 | 110 / 2 / 0 | 1 (tool: "111 tests match, 1 differ") |

CPython's skips: no terminal: `test_endwin`, `test_prog_mode`, `test_wrapper` (they need a terminal) and `test_init_color` (the terminal cannot change colours; `xterm`); with `--pty`: `test_init_color` only.
pyJVM skips the same ones plus `test_disallow_instantiation` (label `other`, below).

Before fix round 1 (raw `RESULT` lines at the start of a line, `logs/r3-nopty.jvm.out`): no terminal, pyJVM 103 ok / 5 skipped / 3 ERROR = 111 lines; the 112th id,
`test_has_extended_color_support`, was not among them: its `RESULT` line was glued behind terminal bytes. The tool printed `JVM=None` for it and "107 tests match, 5 differ". With that line
counted, pyJVM had 104 ok / 5 / 3 (the first version of this note said 105 ok, which counted that id twice). With `--pty` (`logs/r2-pty.jvm.out`): 106 ok / 2 skipped / 3 ERROR at the start of a line, plus one glued line.

**Cause of the old `JVM=None`: the shutdown step, not the tool.** `PosixCursesScreen.shutdownStep` called `endwin` at exit whenever `initscr` had been called. With stdout a pipe, `endwin` wrote the
terminal-restore bytes (`ESC[?1049l` ...) into the pipe, so the output that followed did not start on a fresh line. Fix round 1 tested `isatty(1)` only, which was wrong: ncurses
restores termios through fd 0 or 2 when stdout is a pipe, so a pty on stdin/stderr was left at ECHO=0 ICANON=0. Round 2: `endwin` runs unless none of fds 0, 1 and 2 is a tty; the LOCK handling from
ticket 8 is unchanged. The no-terminal pyJVM output contains no `ESC[?1049l` and the old parser reads all 112 ids (`logs/h1-nopty.*`).

**Known difference (lane 3.13 and 3.14), not fixable in PosixCurses*:** a bound panel method's `__doc__` is None on CPython (builtin_method / PyCMethod) while pyJVM returns the docstring (all 12 panel
methods). On 3.15 they are equal, and window methods are equal on every lane. The case `curses_stdlib` checks the row on 3.15 only.

## The differing id (the same one in both modes)

| Id | CPython | pyJVM | Label | Evidence |
| --- | --- | --- | --- | --- |
| `TestCurses.test_disallow_instantiation` | ok | skipped `implementation detail specific to cpython` | `other` | below |

- **`other`: `@cpython_only`.** The test is decorated with `cpython_only`, so under pyJVM (`sys.implementation.name == 'pyjvm'`) it is skipped by the decorator before any curses call
  (`-v -k test_disallow_instantiation` prints the skip text, `logs/skip-pty.jvm.out`). The behaviour it checks (a panel cannot be instantiated; `new` too) is covered by the conformance case `curses_panel_pty`
  (`cannot create '_curses_panel.panel' instances`).

No difference is labelled `library` (the 6.4 / 6.5 rows of the baseline do not occur in this test), `gc-timing`, `core` or a crash.

### Fixed in round 1 (first reported as `core`)

`test_issue21088` (`stdscr.addch.__doc__`), `test_output_string` and `test_output_string_attr_restored` (`func.__qualname__` of a window method) failed with `AttributeError: function has no attribute
'__doc__'` / `'__qualname__'`: NativeTypes registers native methods as PyFunction and PyRuntime serves a function's `metadata` entries, which were empty. Now `PosixCursesDocs` puts `__qualname__`
(`window.<name>`, `panel.<name>`) and CPython's own `__doc__` into the metadata of every window and panel method at registration, and `__doc__` on the `_curses` and `_curses_panel` module functions.
The texts are generated per lane by `tools/gen_curses_docs.py` from the running CPython (3.13: 169 entries, 3.14 and 3.15: 170) into `runtime/pyjvm315/runtime/curses/docs_<lane>.bin`, a resource read at
install (no bytecode growth). NativeTypes and PyRuntime are unchanged. The conformance case `curses_stdlib` compares `__qualname__` and `__doc__` of a sample and an md5 over all window methods, all panel
methods and all module functions on 3 lanes.

The general gap remains for other native classes (`_thread.allocate_lock().acquire`, `collections.deque().append`, `_io.BytesIO().read`, `_sqlite3` methods have no `__qualname__` or `__doc__` on pyJVM;
`E:\pyjvm-work\n6\curses\t9\repro_qualname2.py`); that is a NativeTypes change and was not made.

## Found on the way (not test differences)

- **`core`: the attribute of a method call is looked up after the arguments are evaluated.** `(5).foo(boom())` raises `AttributeError: 'int' object has no attribute 'foo'` on CPython and
  the error of `boom()` on pyJVM (`repro_order.py`). Visible through `curses.textpad.rectangle(1, 1, 2, 3, 4)`: CPython says `'int' object has no attribute 'vline'`, pyJVM
  `module 'curses' has no attribute 'ACS_VLINE'` (the argument `curses.ACS_VLINE` is read before `win.vline`). Not in `test_curses`; the conformance case keeps `rectangle(5, ...)` only after `initscr`, where both agree.
- Pure-Python error texts of the standard library differ in pyJVM's core (`ord() requires one character` against `ord() expected a character, but string of length 2 found`, `missing required positional
  argument: 'a'` against `missing 1 required positional argument: 'a'`, `integer operand required: float` against `unsupported operand type(s) for &`, `__py_nested_0___init__()` for `Textbox.__init__()`).
  They are not curses behaviour; the case `curses_stdlib` has no row that prints them.
