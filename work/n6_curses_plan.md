# N6 phase 2 plan: `_curses` and `_curses_panel` (FFM binding to the system ncursesw), exact with CPython on 3.13 / 3.14 / 3.15 on Linux, absent on Windows as in CPython

Written 2026-12-04 by a planning agent. Parents: `native_modules_plan.md` (phase N6, decisions 3-5) and `curses_plan.md` (the sketch of 2026-11-16, which this plan replaces: 0.3 lists what changed; its two owner decisions stand). Model: `n6_sqlite3_plan.md`. Branch `n6` at `905581c` (the `_sqlite3` group is finished). The module is POSIX-only: every new class is a `Posix*` class, and Windows must never load one.

Executors: one implementer agent per ticket, of the tier on the ticket's "Implementer tier" line (never Fable). After an implementer reports, a Haiku agent reruns the ticket's acceptance commands and the mechanical checks (N6c-min, W-min, methodsize, checklist items 1, 2, 9, 10) and hands the logs to the reviewer; then a fresh Opus agent reviews the diff (the ticket's checklist plus section 4); fix loop; the lead appends the HANDOFF entry, makes one local commit on `n6`, and pushes as the owner's rule of 2026-12-04 says (`n6` after each ticket, a PR to `main` after the group). Every design choice is made here. An implementer who finds a fact that contradicts this plan stops and reports; they do not pick an alternative.

## Fixed constraints
- Both OSes, three lanes (3.13, 3.14, 3.15). On Linux the module works; on Windows it is absent and every gate still runs.
- No placeholders: an unimplemented method is absent (`AttributeError`), never a stub.
- No method over 8000 bytes (`python -m pyjvm315.methodsize --runtime`).
- Windows must never load a `Posix*` class.
- No jar, class file, native library or database committed.
- Python only via uv (or the lane venv interpreters by full path).
- Every long run gets a timeout; a run past 3x its normal time is hung: stop it and find the stuck test.
- Gates are serialised under run locks (`E:\pyjvm-work\wt-n5-A\work\n0\RunLock.ps1`, `work/n0/run_lock.sh`, lock `E:\pyjvm-work\run.lock`).
- Slots: Windows worktrees `E:\pyjvm-work\wt-n5-A` and `-B`; WSL clones `~/pyjvm-n5-A` and `-B`.

## 0. How this plan was checked (and what was not)

### 0.1 Measured on 2026-12-04
The planner's probe scripts lived in the session scratch directory and are **not kept**; ticket 0 re-creates them as committed probes and must reproduce every number below before ticket 2 starts. All WSL probes ran in their own session (`setsid -w`), under `timeout`, stdin from `/dev/null`, on a private pty opened with `O_NOCTTY`, files in an own `mkdtemp`.
- **Windows references** (`E:\pyjvm\.venv313`, `.venv314`, `.venv315`: 3.13.18, 3.14.10, 3.15.2): `import _curses`, `_curses_panel` raise `ModuleNotFoundError` with `name` equal to the module; `import curses`, `curses.ascii`, `curses.panel`, `curses.textpad`, `curses.has_key` all raise `ModuleNotFoundError: No module named '_curses'` (`name == '_curses'`); `'_curses' in sys.stdlib_module_names` is true, in `sys.builtin_module_names` false. CPython supports curses on POSIX only.
- **WSL host:** Ubuntu 24.04.2, x86-64. Packages `libncursesw6`, `libtinfo6`, `ncurses-base`, `ncurses-bin`, all `6.4+20240113-1ubuntu2.2`. Files in `/usr/lib/x86_64-linux-gnu`: `libncursesw.so.6 -> .6.4`, `libtinfo.so.6 -> .6.4`, `libpanelw.so.6 -> .6.4` (soname = file name; `libncursesw` needs `libtinfo`; `libpanelw` needs both). **No development headers** (`curses.h`, `panel.h` are not installed). Terminfo: `/usr/share/terminfo` (41 entries, among them `xterm`, `xterm-256color`, `linux`, `vt100`, `dumb`, `ansi`, `screen`) and `/etc/terminfo`; no `/lib/terminfo`, no `~/.terminfo`. Environment of a `wsl -e` shell: `TERM=xterm-256color`, `LANG=C.UTF-8`; locales `C`, `C.utf8`, `POSIX` only. **A `wsl -e` shell has a controlling terminal (`pts/0`)**, so `/dev/tty` opens there unless the command runs under `setsid`.
- **Reference interpreters on Linux** (`~/pyjvm-n5-A/.venv31x`, uv builds): `_curses` and `_curses_panel` are builtin; they link their **own static ncurses 6.5.20240427** (`curses.ncurses_version == (6, 5, 20240427)`), which searches `/etc/terminfo:/lib/terminfo:/usr/share/terminfo`, that is the system database. So the reference and pyJVM use different ncurses builds (6.5 against 6.4) over the same terminfo files.
- **System library through `ctypes`** (a stand-in for FFM, inside the 3.15 reference on a private pty): `curses_version()` is `ncurses 6.4.20240113`; the 154 `KEY_*` names and values CPython derives from `keyname()` are **identical** to the reference's; data symbols `LINES`, `COLS`, `TABSIZE`, `stdscr`, `acs_map`, `ttytype`, `cur_term` live in `libtinfo`, `COLORS`, `COLOR_PAIRS`, `ESCDELAY` in `libncursesw` (plain data: not a reentrant build); `cchar_t` is 28 bytes and `MEVENT` 20 bytes (round trips with guard bytes); `tigetstr` returns `(char*)-1` for a non-string capability and NULL for an absent one; `tparm` with nine integer arguments works; the 32 distinct `ACS_*` values of the reference are all in the system `acs_map`; every function CPython's module calls resolves in one of the three libraries **except `getsyx` and `setsyx`, which are macros** (1.6); `initscr()` installs handlers for `SIGTERM`, `SIGTSTP` and `SIGWINCH` (default before) and leaves `SIGINT` (already handled), `SIGHUP`, `SIGQUIT`, `SIGPIPE` alone.
- **Surface per lane** (section 3): 307 module names before `initscr` (306 on 3.13), 352 after; 216 integers before, 261 after, **equal values on the three lanes**; 74 window methods plus `encoding`; 4 panel functions and 12 panel methods. All `KEY_*` exist before `initscr` (the sketch said after).
- **CPython's `test_curses`** (3.15.2 through `work/c1/regrtest_guard.py`, corpus `~/cpython/Lib`, 0.3 s): 112 tests (`TestCurses` 95, `TextboxTest` 8, `TestAscii` 6, `MiscTests` 3). With no terminal (stdin `/dev/null`, stdout and stderr files, no controlling terminal): 108 ok, 4 skipped (`test_endwin`, `test_prog_mode`, `test_wrapper`: "requires terminal"; `test_init_color`: "cannot change color"). With stdin and stdout on a private pty: 111 ok, 1 skipped (`test_init_color`). The test itself replaces descriptor 1 with `os.dup2` and tries to open `/dev/tty`.
- **C sources** read with `git show <tag>:Modules/_cursesmodule.c` from `E:\cpython` (`v3.13.18` 5255 lines, `v3.14.10` 5580, `v3.15.2` 5883; `_curses_panel.c` 802 / 802 / 886). `Lib/curses/*.py` has the same line counts on the three tags. `~/cpython` in WSL is a sparse checkout: it has `Lib/test/test_curses.py` and `Lib/curses` but not `Modules/`.
- **Runtime at `905581c`** (read, not run): `ImportSupport.java:33` `POSIX_ONLY`, `:36` `NATIVE_NAMES` (`platformNames` adds `POSIX_ONLY` on POSIX), `:62` (another OS's module is `ModuleNotFoundError`), `:85-87` `createNative`; `tests/test_import_runtime.py:146` `POSIX_FFM_CLASSES` and `test_windows_never_loads_posix_ffm` (class-load log); `sys.stdout` is `FileIO` on descriptor 1 (`IoStd.java`), so there is no Java-side output buffer; `_locale.setlocale` is a Java stub that never reaches libc (`LocaleModule.java:41`); `AtexitModule.orderedShutdown` is the one shutdown hook; `PosixFds.awaitReady` and `SignalModule.dispatchPending` / `isMain` / `active` are the slicing tools; `PosixStructSeq.define` makes structseqs; `NativeTypes.seal` / `immutable` make static-type classes.

### 0.2 Not verified (flagged again where used)
- U1. **Nothing ran under pyJVM or through FFM.** The system-library facts come from `ctypes` inside CPython. Ticket 1 is the spike.
- U2. The libc locale of the JVM process (the launcher is believed to call `setlocale(LC_ALL, "")`), and therefore whether ncursesw accepts non-ASCII text without help (1.5).
- U3. Signal dispositions inside the JVM before and after `initscr` (HotSpot owns `SIGINT`, `SIGTERM`, `SIGHUP`; expected: ncurses takes only `SIGTSTP` and `SIGWINCH`), and whether pyJVM's `_signal` leaves `SIGWINCH` at its default.
- U4. Where `newscr` is exported (needed for `getsyx` / `setsyx`), and whether `setcchar` works before `initscr`.
- U5. Which variables (`TERM`, `LANG`, `LINES`, `COLUMNS`) the gate scripts (`kmin.sh`, `wmin.ps1`, `conf_cases.sh`, the full-gate scripts) pass to the JVM. Cases set what they need themselves (2.2), but the locale cannot be set from Python.
- U6. Behaviour differences between ncurses 6.4 and 6.5 beyond the items of 0.1 (print rule in 2.2).
- U7. Any other host: only Ubuntu 24.04 with 6.4.20240113 was looked at. A distribution without a separate `libtinfo.so.6`, an ABI-5 or a reentrant library were not.
- U8. A real terminal: resize by the window manager, Ctrl-Z, the mouse. By hand only (ticket 8).
- U9. `test_curses` on 3.13 and 3.14 (the corpus imports only on 3.15, as in C1 and N5).
- U10. What `profiling.sampling.live_collector*` (3.15) and `_pyrepl.curses` / `unix_console` / `unix_eventqueue` (3.13) do once `_curses` exists (2.6).
- U11. The `ACS_*` name-to-character table of 1.4 is written from memory of `curses.h` (no header on disk); ticket 0 checks it against the reference values.
- U12. The per-function precondition and error-name tables (which function needs `setupterm` / `initscr` / `start_color`; which C name each error text carries): ticket 0 extracts them from the three sources; only the rows of 3.3 were measured.
- U13. Whether Ubuntu's `/usr/bin/python3` (3.12, linked against the system 6.4) is usable as a same-library oracle: not run (Python is uv-only); question Q5.

### 0.3 What changed against `curses_plan.md`
1. The references link ncurses 6.5 statically and read the system terminfo: measured, not assumed.
2. `KEY_*` are present before `initscr`; `A_*` are 20, not 21; the module has 80 functions on 3.14+ and 79 on 3.13 (confirmed).
3. Pad `refresh()` without arguments is `_curses.error` on 3.13 **and 3.14**, `TypeError` only on 3.15 (the sketch said 3.14).
4. New lane rows: `termattrs()` is signed on 3.15; the panel `userptr` text; `window.__module__` in the type dict.
5. The terminal strategy is decided (2.2): cases redirect their own descriptors 0 and 1 to a pty they open; pytest starts the JVM on a pty; nothing opens `/dev/tty`.
6. Blocking input is sliced with an explicit end-of-file rule (1.7); the sketch's loop would spin for ever on end of file.
7. `initscr` with an unusable terminal: ncurses calls `exit()`; pyJVM checks first and raises (1.6).
8. `sys.stdout` needs no flush hook (it is unbuffered on the Java side since N0).
9. `getsyx` / `setsyx` are macros and are written in Java.
10. Files are split into ten classes so that tickets 4-7 run in parallel.

## 1. Design

### 1.1 Files
New, all in `runtime/pyjvm315/runtime/`, all `Posix*`:

| File | Content | Ticket |
| --- | --- | --- |
| `PosixCursesNative.java` | library lookup (1.2), `fn`, `has`, data-symbol readers, the global lock, the three state flags, `halfdelayTenths`, locale step (1.5), string helpers, trace line | 2 |
| `PosixCursesConsts.java` | the 60 fixed integers as a text block, the `ACS_*` table, `KEY_*` generation from `keyname()` | 2 |
| `PosixCursesArgs.java` | CPython's argument forms: the optional `[y, x,]` group, `chtype` / `cchar_t` / string converters, integer range errors, texts `NativeArgs` does not produce | 2 |
| `PosixCursesModule.java` | module object, `error`, `version`, `ncurses_version`, the six terminfo functions, error helpers per lane, `create()` | 2 |
| `PosixCursesScreen.java` | `initscr`, `endwin`, `isendwin`, `newwin`, `newpad`, `doupdate`, `update_lines_cols`, publication of `LINES` / `COLS` / `ACS_*`, the shutdown step | 3 |
| `PosixCursesWindow.java` | the `window` type, `WinState`, lifetime, 19 core methods and `encoding` | 3 |
| `PosixCursesWinOut.java` | 46 window methods (output, attributes, geometry changes, `putwin`) | 4 |
| `PosixCursesInput.java` | 9 window methods and 12 module functions (input, keys, mouse), the slice loop | 5 |
| `PosixCursesTerm.java` | 55 module functions (colours, modes, terminal queries, `getwin`, `napms`) | 6 |
| `PosixCursesPanel.java` | `_curses_panel` | 7 |

Ticket 3 creates `PosixCursesWinOut`, `PosixCursesInput`, `PosixCursesTerm` as **shells**: each has `static void install(PyModule module, PyClass window)` that registers nothing. A method that is not implemented yet is absent. Tickets 4-6 fill one file each and edit no other runtime file. Each class resolves its own `MethodHandle`s (`private static final`, through `PosixCursesNative.fn`).
Changed: `ImportSupport.java` (ticket 2: `"_curses"` in `POSIX_ONLY`, one `case` in `createNative`; ticket 7: the same two edits for `"_curses_panel"`), `AtexitModule.java` (ticket 3: a generic late-step registry, 1.8), `tests/test_import_runtime.py` (ticket 2: all ten class names in `POSIX_FFM_CLASSES`; absent classes are simply not in the log, as the existing comment says), `tests/conformance/os_platform.py` (tickets 2 and 7), `tools/run_cpython_test.py` (ticket 9: `--pty`). **`compiler.py` is not changed** (run-time native module, as `_sqlite3`). `LocaleModule.java` is not changed. No `Windows*` file changes. `SysExtras.java:220` already lists both names in `stdlib_module_names`.

### 1.2 The native library: the system ncursesw, nothing vendored (owner decision of 2026-11-16)
- Loaded at `import _curses`, in the class initialiser of `PosixCursesNative`, never earlier: `SymbolLookup.libraryLookup("libncursesw.so.6", Arena.global())`, then `"libtinfo.so.6"`. A symbol is searched in ncursesw first, then tinfo. A missing `libtinfo.so.6` is not an error (some distributions build one library; U7); a symbol found in neither is. `libpanelw.so.6` is loaded by `PosixCursesPanel` at `import _curses_panel`.
- Only the wide-character ABI-6 library is bound. `libncurses.so.6` (narrow), ABI 5 and `libncursesw.so.5` are never tried. There is no path override and no fallback, so there is no `REQUIRE` switch.
- Failures, all `ImportError` with `name='_curses'` (or `'_curses_panel'`): the library is missing (`_curses: cannot load libncursesw.so.6 (<loader message>); install the package that provides it (Debian/Ubuntu: libncursesw6)`); `curses_version()` is below 6.1 (extended colours, `wgetdelay`); the data symbol `LINES` is missing (a reentrant build); the host is not Linux x86-64 glibc (`PosixNative.requireSupportedHost()`). These texts are pyJVM's own: pytest, never a case.
- At the first `initscr`: the `cchar_t` self-check (a `setcchar` round trip into 28 bytes plus guard bytes); a failure raises `_curses.error` naming the layout.
- `PYJVM_CURSES_TRACE=1` prints one line on stderr at load: `pyjvm: _curses libraries <path or soname> <curses_version()> tinfo=<yes|no>`. Every ticket report quotes it.
- Licence: nothing of ncurses is distributed (dynamic binding to an MIT-style library); `THIRD_PARTY_LICENSES` gets no entry; `JVM_BACKEND.md` names the run-time dependency (ticket 10).

### 1.3 Types
- `_curses.window`: `__module__ == '_curses'`, repr `<_curses.window object at 0x...>`, sealed (`NativeTypes.seal`: `type '_curses.window' is not an acceptable base type`, `cannot set 'zzz' attribute of immutable type '_curses.window'`), `_curses.window()` raises `TypeError: cannot create '_curses.window' instances`, instances have no `__dict__` (`'_curses.window' object has no attribute 'zzz' and no __dict__ for setting new attributes`). `encoding` is a managed property: set to a `str`; a non-string raises `TypeError: setting encoding to a non-string`; delete raises `TypeError: encoding may not be deleted`. On 3.13 the type dict has no `__module__` entry (3.4).
- `_curses.error`: class `error`, module `_curses`, base `Exception`, one per process. `_curses_panel.error` likewise with module `_curses_panel`; `_curses_panel.panel` is sealed, `cannot create '_curses_panel.panel' instances`.
- `ncurses_version`: `PosixStructSeq.define("curses", "ncurses_version", {"major", "minor", "patch"})`, filled from `curses_version()` (so pyJVM shows the system library's version; cases never print the values).
- `version` and `__version__` are `b'2.2'`; the panel module's are the `str` `'2.1'`.
- **`_C_API` is absent** (there is no C API; the panel module shares Java state). Documented difference (Q4); cases print names from a list, never a whole `dir()`.
- Functions are `builtin_function_or_method` with `__module__ == '_curses'`.

### 1.4 Constants
- 60 fixed integers in a text block parsed at class init (no generated method): `ERR`, `OK`, 20 `A_*`, 8 `COLOR_*`, 28 `BUTTON*`, `ALL_MOUSE_EVENTS`, `REPORT_MOUSE_POSITION`. Generated by `tools/gen_curses_consts.py` (ticket 2, committed) from the reference module; its output must be the same on the three lanes (measured: no value differs).
- `KEY_MIN`, `KEY_MAX` and the `KEY_*` names: at module creation, CPython's loop over `keyname(k)` for `k` in 0o401..0o777 (skip NULL and `UNKNOWN KEY`; `KEY_F(n)` becomes `KEY_Fn`). 154 names on the system library, equal to the reference.
- After `initscr`: `LINES`, `COLS` (read from the data symbols at each update, never cached) and 43 `ACS_*` = `acs_map[ch]` with (U11) `ULCORNER l`, `LLCORNER m`, `URCORNER k`, `LRCORNER j`, `LTEE t`, `RTEE u`, `BTEE v`, `TTEE w`, `HLINE q`, `VLINE x`, `PLUS n`, `S1 o`, `S9 s`, `DIAMOND` backquote, `CKBOARD a`, `DEGREE f`, `PLMINUS g`, `BULLET ~`, `LARROW ,`, `RARROW +`, `DARROW .`, `UARROW -`, `BOARD h`, `LANTERN i`, `BLOCK 0`, `S3 p`, `S7 r`, `LEQUAL y`, `GEQUAL z`, `PI {`, `NEQUAL |`, `STERLING }`, and the aliases `BSSB`=`ULCORNER`, `SSBB`=`LLCORNER`, `BBSS`=`URCORNER`, `SBBS`=`LRCORNER`, `SBSS`=`RTEE`, `SSSB`=`LTEE`, `SSBS`=`BTEE`, `BSSS`=`TTEE`, `BSBS`=`HLINE`, `SBSB`=`VLINE`, `SSSS`=`PLUS`. After `start_color`: `COLORS`, `COLOR_PAIRS`.

### 1.5 Calls, data and the locale
- Types (ABI 6, LP64, measured sizes): `chtype`, `attr_t`, `mmask_t` 32-bit unsigned; `wchar_t` and `wint_t` 32-bit; `cchar_t` `{attr_t attr; wchar_t chars[5]; int ext_color}` 28 bytes; `MEVENT` `{short id; int x, y, z; mmask_t bstate}` 20 bytes; `WINDOW*`, `PANEL*`, `FILE*` are opaque addresses. `tparm` is declared with `Linker.Option.firstVariadicArg(1)` and always gets nine `long`s. No errno capture for ncurses calls (they report through return values); libc calls go through `PosixNative.fn`.
- Text follows CPython's `HAVE_NCURSESW` branches exactly: a `str` goes to the wide functions (`waddwstr`, `waddnwstr`, `wins_wstr`, `wins_nwstr`, `wadd_wch`, `wecho_wchar`, `wbkgrnd` and so on, through a NUL-terminated 32-bit array of code points; an embedded NUL is `ValueError: embedded null character`); `bytes` go to the narrow functions; an `int` is a `chtype`. The converters are ports of `PyCurses_ConvertToChtype`, `PyCurses_ConvertToCchar_t` and `PyCurses_ConvertToString` of each tag. Strings ncurses returns (`tigetstr`, `keyname`, `longname`, `termname`, `unctrl`, `tparm`) point into library memory and are copied at once. Confined arenas per call; `Arena.global()` only for the lookups.
- `window.encoding` defaults to libc `nl_langinfo(CODESET)` (through FFM; `"utf-8"` when NULL or empty), as in C.
- **Locale.** ncursesw draws non-ASCII text only when libc's `LC_CTYPE` is a UTF-8 locale. CPython sets `LC_CTYPE` from the environment at start-up and coerces `C` / `POSIX` to `C.UTF-8` (PEP 538); the reference reports `LC_CTYPE=C.UTF-8`. pyJVM's `locale.setlocale` never reaches libc. Decision: at `PosixCursesNative` class init, read `setlocale(LC_CTYPE, NULL)`; when it is `C` or `POSIX`, `LC_ALL` is not set and `PYTHONCOERCECLOCALE` is not `0`, try `setlocale(LC_CTYPE, ...)` with `C.UTF-8`, `C.utf8`, `UTF-8` in that order (CPython's list) and stop at the first that works. Only `LC_CTYPE` is touched, only then, only once. Ticket 1 measures the JVM's state (U2); if the JVM is already in the environment's locale the step does nothing on the gate host (`LANG=C.UTF-8`). Q2.
- The module never flushes `sys.stdout` for the user (CPython does not either; `sys.stdout` has no Java-side buffer).

### 1.6 Module state and preconditions
- Three flags in `PosixCursesNative`: `setuptermCalled`, `initscrCalled`, `startColorCalled`. Each function checks what its C original checks (table from ticket 0, U12) and raises `_curses.error` with the lane's text (3.3).
- `setupterm(term=None, fd=-1)`: `fd == -1` means `sys.stdout.fileno()` (the C code's `lost sys.stdout` paths ported); **always** called with an `errret` pointer (with NULL ncurses prints and exits); errors `setupterm: could not find terminal` (0), `setupterm: could not find terminfo database` (-1), `setupterm: unknown error`. On 3.14+ a second call returns without calling the library; on 3.13 it calls it again.
- `initscr()`: when already initialised, `wrefresh(stdscr)` and a **new** window object for the same `WINDOW*` (measured: not the same object). Otherwise: ncurses' own `initscr` calls `exit()` when the terminal cannot be opened, which would end the JVM without a traceback. So pyJVM first calls `setupterm(getenv("TERM") or "unknown", 1, &err)`; on failure it raises `_curses.error` with the `setupterm` text and does not call `initscr`. CPython's process exits there instead (documented difference, pytest only; Q3; `curses.initscr()` of `Lib/curses` already calls `setupterm` first, so ordinary programs see no difference). Then `initscr`, the flags, publication (1.4) into the `_curses` module dict, the `cchar_t` check, and the shutdown step (1.8).
- `getsyx()` / `setsyx(y, x)`: Java ports of the macros over `newscr` (`is_leaveok`, `getcury` / `getcurx`, `leaveok`, `wmove`).
- `update_lines_cols`, `resizeterm`, `resize_term` update `LINES` / `COLS` in the `_curses` dict and, as the C code does, in the `curses` module when it is imported.
- `getwin(file)` / `putwin(file)`: libc `tmpfile` (made close-on-exec at once, as CPython does), `fwrite` / `fread` / `fseek` / `fclose` through FFM; the Python `file.read()` / `file.write()` calls happen outside the lock.
- `_curses` is one cached module per process: importing it again returns the same object (3.14+ CPython raises `ImportError: module 'curses' can only be loaded once per process` for a second load; not reproduced, documented).

### 1.7 Threads, the lock, blocking input and signals
- ncurses has global state and is not thread-safe. **One global `ReentrantLock`** (`PosixCursesNative.LOCK`) is held around every curses and panel call, in a `try` / `finally`. No Python code runs under it (there are no upcalls; `file.read` / `file.write` of 1.6 are outside).
- CPython releases the GIL around `wgetch`, `wget_wch`, `wgetnstr`, `napms` and the refresh calls. pyJVM releases the lock only in the two places below; refreshes stay under it.
- **Slice loop** for `getch`, `getkey`, `get_wch` (with or without `y, x`; the move is done once, before the loop), on any thread:
  1. Under the lock: `d = wgetdelay(win)`. `d == 0` (nodelay): one call, return.
  2. Budget: `d` ms when `d > 0`; else `halfdelayTenths * 100` ms when half-delay mode is on (`PosixCursesNative.halfdelayTenths`, set by `halfdelay`, cleared by `cbreak`, `nocbreak`, `raw`, `noraw`); the smaller when both; else unlimited.
  3. Loop: take the lock; `wtimeout(win, min(50, remaining))`; call; `wtimeout(win, d)` in a `finally`; release the lock. A result other than `ERR` returns. On the main thread with `_signal` active, `SignalModule.dispatchPending()` (a `KeyboardInterrupt` propagates; the delay is already restored). Budget used up: return `ERR`.
  4. **End of file or error:** after an `ERR`, `poll(0, POLLIN, 0)` on descriptor 0. When it reports anything, call once more; a second `ERR` is returned to the caller (end of file, a closed or invalid descriptor). Without this rule a blocking `getch` on `/dev/null` would spin for ever; CPython returns -1 at once.
  `KEY_RESIZE`, the escape-sequence timer (`ESCDELAY`) and the `ungetch` queue work inside each call as ncurses implements them. Other threads can draw between slices (at most 50 ms late).
- `napms(ms)`: outside the lock, in slices of at most 50 ms with `dispatchPending` on the main thread.
- **`getstr` is one `wgetnstr` call under the lock, not sliced** (a port of the library's line editor was rejected as hand-rolling). Until the user ends the line, no other thread can call curses and a Python signal handler does not run; Ctrl-C raises `KeyboardInterrupt` when the call returns. Documented; Q1.
- Signals: the module installs nothing. ncurses takes `SIGWINCH` and `SIGTSTP` at `initscr` when they are at their default (U3); `signal.signal(SIGWINCH, h)` replaces it, as in CPython. HotSpot keeps `SIGINT`, `SIGTERM`, `SIGHUP`.
- No thread check (CPython has none).

### 1.8 Lifetime
- `WinState` (Java, never references a Python object): the `WINDOW*`, `isStdscr`, the parent `WinState` (for `subwin`, `derwin`, `subpad`), `children` (count), `pendingFree`, `freed`. The Python instance's state holds the `WinState` and, for a sub-window, a strong reference to the **parent Python object** (on all lanes; CPython does so from 3.14).
- A shared daemon `Cleaner` on the window instance runs, under the lock: nothing for `stdscr` or a freed state; when `children > 0`, set `pendingFree`; else `delwin`, then decrement the parent's count and free the parent when it was pending (upwards). `delwin` errors are ignored (3.15 reports them to `sys.unraisablehook`; not reproduced). The Cleaner thread runs no Python code. Windows are never freed at exit.
- CPython frees at refcount zero; pyJVM at a later collection. Visible only as memory, and for panels (below).
- **Shutdown** (owner decision of 2026-11-16: approved). `AtexitModule` gets `static void atShutdownLate(Runnable step)`: steps run after the Python `atexit` callbacks inside `orderedShutdown`, and registering one installs the shutdown hook when it is not installed yet. `AtexitModule` references no `Posix*` class. `PosixCursesScreen` registers one step at the first `initscr`: when `initscrCalled` and `isendwin()` is false, `endwin()`, after `LOCK.tryLock(500 ms)` and also when the lock was not obtained (the process is leaving; a terminal left in raw mode is the worse outcome). It covers `sys.exit`, an uncaught exception and `SIGTERM`; not `kill -9` or a JVM crash.
- Panels: the Python instance's state holds the `PANEL*`, the window object and the user object. A weak-valued map (`PANEL*` address to instance) serves `above`, `below`, `top_panel`, `bottom_panel`; a cleared entry met during a walk is `del_panel`ed at once (marked freed) and skipped. The Cleaner removes the entry and calls `del_panel` under the lock. **Documented difference:** CPython removes a panel from the stack the moment its last reference goes; pyJVM at a collection, so a dropped panel can stay visible until then. Cases keep every panel referenced and delete nothing.
- **Rule for every test that waits for finalization:** poll (`gc.collect()` then a 50 ms sleep) until the condition holds, bound 10 s, fail at the bound. Cases never depend on finalization.

### 1.9 Out of scope
`readline`; `_pyrepl` beyond importing; `LocaleModule` reaching libc; `newterm` / several screens (CPython has none); forms and menus; a Windows curses; aarch64, musl, macOS (`ImportError` from the host check); `_C_API`.

## 2. Environment and workflow

### 2.1 Trees
Repo `E:\pyjvm`, branch `n6`. The N5 slot names are reused (2.1 of the sqlite3 plan): Windows `E:\pyjvm-work\wt-n5-A`, `wt-n5-B`; WSL `~/pyjvm-n5-A`, `~/pyjvm-n5-B`; refreshed with `E:\pyjvm-work\n6\mkslots.sh` and `refresh_one.sh`. A ticket works on a branch `n6-cu-tN` cut from the current `n6` in its slot. Scratch: `E:\pyjvm-work\n6\curses\tN\` and `~/pyjvm-work/n6/curses/tN/` (reviewers `tNr`). Evidence is committed under `work/n6/curses/`.

### 2.2 Rules for every ticket
The 2.2 rules of N0, N2, N3, C1, N5 and the sqlite3 plan apply (WSL commands as script files, reviewer gets ticket text + diff + logs, "not run" said explicitly, gates in their own session with stdin from `/dev/null`). For this phase:
- **Python only through uv** or the lane venv interpreters by full path. **Never write files through the Bash tool** (Write / Edit only); avoid backslashes in Bash commands; from Git Bash call WSL as `MSYS_NO_PATHCONV=1 wsl -e bash /mnt/e/...script.sh` and filter lines containing "bogus".
- **Timeouts** on every run; never two full suites on one checkout; every JVM run takes a run-lock slot.
- **Terminal strategy: no test ever touches the runner's terminal.**
  - *Conformance cases and probes* (run by the driver under both interpreters, stdout a pipe) use the **pty prologue**, written once by ticket 3 in `curses_window_pty.py` and copied unchanged into every later pty case: `os.environ["TERM"] = "xterm"`; remove `LINES`, `COLUMNS`, `TERMINFO`, `TERMINFO_DIRS` from `os.environ`; `m, s = os.openpty()`; `termios.tcsetwinsize(s, (24, 80))`; a daemon thread that drains `m` through `select` until told to stop; `sys.stdout.flush()`; `saved = (os.dup(0), os.dup(1))`; `os.dup2(s, 0)`; `os.dup2(s, 1)`; **check `os.ttyname(0) == os.ttyname(1) == os.ttyname(s)` and stop with a printed harness failure when it does not hold**; the curses part inside `try`, collecting results in a list; in `finally`: `curses.endwin()` when initialised, `os.dup2(saved[i], i)`, close everything; then print the list. Input is written to `m` before the read it feeds, after `cbreak()` and `noecho()`; every read is bounded with `win.timeout(2000)`.
  - *pytest* for pyJVM-only behaviour starts the JVM with stdin and stdout on a private pty through `tools/pty_run.py` (ticket 0): `os.posix_openpt(O_RDWR | O_NOCTTY)`, the slave opened with `O_NOCTTY`, `start_new_session=True`, a drain loop, a time limit, signals only to the child it started.
  - Nothing opens `/dev/tty`. `curses` calls are never made on descriptors that were not redirected to a pty the test opened. `test_curses` itself opens `/dev/tty`, so it only runs through scripts that use `setsid -w` (2.3).
- **Print rules for cases.** Never print: the bytes ncurses writes to the terminal (the drain thread discards them), `ncurses_version` values, addresses, a whole `dir()`. Printed: return values, queried state (`getyx`, `inch`, `instr`, `getbkgd`, `getmaxyx`), exception class and text. A row that differs between the reference (6.5) and pyJVM (6.4) **because of the library** is moved to pytest and listed in `JVM_BACKEND.md`; the implementer proves the cause by running the same calls against the system library with `work/n6/curses/measure/sysncurses.py` (ticket 0, `ctypes` in the reference interpreter).
- **Case shape.** `tests/conformance/curses_*.py`: first `import os` and `print(os.name)`; under `if os.name == "posix":` the body; otherwise print the class and `name` of the `ImportError` of `import curses`. So every case runs and passes on Windows on three lanes. Deterministic, under 10 s on CPython. Lane rows behind `sys.version_info` branches.
- **Gates** (existing scripts, reused):
  - **N6c-min (Linux, per ticket):** `KMIN_STEPS="javac methodsize new lmin" PYJVM_TREE=~/pyjvm-n5-X bash work/c1/kmin.sh <the ticket's cases> <all earlier curses cases> native_stdlib_modules os_platform termios_pty`. A ticket that edits a file outside the `PosixCurses*` set (tickets 2, 3, 7, 9) runs the full K-min.
  - **W-min (Windows, per ticket):** `work\c1\wmin.ps1 -Tree E:\pyjvm-work\wt-n5-X -NewCases '<the ticket's cases>,<all earlier curses cases>'` (javac, methodsize, `tests/test_import_runtime.py` including `test_windows_never_loads_posix_ffm`, the Windows cases).
  - **Probe replay (per ticket):** the ticket's probe sections (`work/n6/curses/measure/probe_<X>.py`) under pyJVM on three lanes, diffed with `cmp.py` against the CPython output of the same lane; the report lists every differing row with its cause.
  - **N6c-full (ticket 10 only):** the sqlite3 full-gate scripts copied from `E:\pyjvm-work\n6\sqlite\t12\`; see ticket 10.
  - Every gate and acceptance run has `PYJVM_SQLITE3` unset and `PYJVM_SQLITE3_REQUIRE=vendored`; **the full-gate scripts set both inside the scripts** (the sqlite3 final gate did not; `HANDOFF.md` 2026-12-04).
- **Every new case and pytest is first run alone under `timeout 300`, three times on 3.15**, before it joins a set.
- **Implementers do not edit `HANDOFF.md` and do not commit.** No jar, class file, `.so`, `.dll` or database in a diff.
- `PyRuntime.getattrRaw` is at 7089 of 8000 bytes: no ticket adds a branch to `PyRuntime.getattr*`; a core change needed for curses is a stop-and-report.

### 2.3 SAFETY
The owner's rules, verbatim. They bind every ticket, probe, case and test:
- Signals only to your own pid and to children you created. Never send to pid ≤1, pid 0, negative pids, pgid 0/1, or the runner's process group.
- Every child sleeps ≤30 s and is reaped.
- Subprocess calls get timeouts.
- Never touch the runner's tty or fds 0-2.
- Ptys only with O_NOCTTY.
- Never lower a hard limit.
- No network.
- Files only inside an own mkdtemp, removed in a finally.
- Do not shut down WSL. Do not touch the `domain-factory` job.
- Never write files through the Bash tool. Use Write/Edit, and avoid backslashes in Bash commands.

What they mean here:
1. "The runner's fds 0-2" are those of the agent's shell and of the gate driver. A case redirects **its own process's** descriptors 0 and 1 to its own pty and restores them (2.2); it never writes terminal control bytes to the pipe it was given, and it checks `ttyname` before `initscr`.
2. Every WSL command that can reach curses runs as a script under `setsid -w timeout ...` with stdin from `/dev/null` (a `wsl -e` shell has a controlling terminal: 0.1). `test_curses` runs only that way.
3. `os.openpty()` is safe on both interpreters (glibc and pyJVM open the slave with `O_NOCTTY`); `tools/pty_run.py` uses `posix_openpt` with `O_NOCTTY` explicitly. No `pty.fork`, `pty.spawn`, `os.login_tty`, `script(1)`.
4. `SIGINT`, `SIGWINCH`, `SIGTERM` in tests go to the pid of the JVM child the test started, never to a process group. The child is killed at its limit and reaped.
5. A wrong `FunctionDescriptor`, a freed `WINDOW*` or ncurses calling `exit()` ends the JVM without a Python traceback. Every report says "no `hs_err*` file in the tree or scratch"; a crash is a finding with its log, never retried away.
6. CPython's tests run only through `tools/run_cpython_test.py` with `work/c1/regrtest_guard.py` as the runner (the method of `work/n6/sqlite3/baseline.md` (c): `work/n5/baseline/run_t0.py`), `--timeout 1800` inside an outer `timeout`.
7. A reviewer rejects a diff that violates these rules without running it.

### 2.4 Common brief for every implementer (`E:\pyjvm-work\n6\curses\brief_common.md`; ticket 0 writes it with this text)
- Spec: `work/n6_curses_plan.md`: read "Fixed constraints", sections 1, 2 (**2.2 rules, 2.3 SAFETY**), 3, 4 and your ticket. Reference: `work/n6/curses/measure/` (CPython's C sources per lane in `src/`, the probes and their reference outputs, the tables `preconditions.tsv` and `errnames-31x.tsv`). Latest state: the end of `HANDOFF.md`.
- You own exactly the files your ticket lists. Do not edit `ImportSupport.java`, `AtexitModule.java`, `LocaleModule.java`, `compiler.py`, `PyRuntime*.java`, `HANDOFF.md`, any `Windows*` file, any `Sqlite3*` file or another ticket's file unless your ticket lists it; if you need a change elsewhere, stop and report.
- Work in your slot (worktree `E:\pyjvm-work\wt-n5-X`, WSL clone `~/pyjvm-n5-X`, scratch `E:\pyjvm-work\n6\curses\tN\`). Do NOT commit or push. Move your diff to WSL as a patch (`git add -N <new files>; git diff --binary --output=E:/pyjvm-work/n6/curses/tN/tN.patch; git reset`, then `git apply` in the clone).
- Python only through uv / the lane venvs. Never write files through the Bash tool; avoid backslashes in Bash commands.
- Every long run gets a timeout; past 3x its normal time it is hung: stop it. Never two full suites on one checkout. Every JVM run takes a run-lock slot.
- The SAFETY list of 2.3, in full. No test touches a terminal it did not open; every curses run in WSL is under `setsid -w` with stdin from `/dev/null`.
- Every new class is `PosixCurses*`; no shared class may reference one except `ImportSupport.createNative`. Windows must never load a `Posix*` class.
- No jar, class file, native library or database in the diff. No method over 8000 bytes.
- No placeholders: a method that is not implemented is absent. Nothing returns an approximate value.
- Report under 400 words: files changed, what each acceptance item showed (counts per lane and OS, the `PYJVM_CURSES_TRACE` line), deviations and why, anything not done or not verified, whether any `hs_err*` file appeared, and the dated HANDOFF entry text.

### 2.5 Order
| Wave | Slot A | Slot B | Then |
| --- | --- | --- | --- |
| A | T0 evidence, tools, baseline (sonnet) | T1 spike under the JVM (sonnet) | merge T0; the lead reads T1, fills section 8, stops for the planner if a stop condition fired |
| B | T2 loader, foundation, terminfo (opus) | | merge |
| C | T3 screen and window core (opus) | | merge |
| D | T4 window output (sonnet) | T5 input (opus) | merge one by one; rerun all curses cases |
| E | T6 colours, modes, terminal (sonnet) | T7 panels (sonnet) | merge one by one; rerun all curses cases |
| F | T8 threads, lifetime, signals (opus) | | merge |
| G | T9 CPython's tests, stdlib layer, cost (sonnet) | | merge |
| H | T10 docs and N6c-full (sonnet; Haiku runs the gates), alone | | |

Tickets 4, 5, 6 and 7 own disjoint files (1.1) and may run in any pairing after T3; T7 is the only one of them that edits `ImportSupport.java`.

### 2.6 Stdlib modules whose status changes (status files are generated in WSL, lanes 3.13 and 3.15)
- Leave `missing-native: _curses`, expected `smoke`: `curses`, `curses.ascii`, `curses.has_key`, `curses.panel`, `curses.textpad` (both lanes).
- 3.15 only: the six `profiling.sampling.live_collector*` modules leave `missing-native: _curses`; their next state is unknown (U10) and is reported, not fixed.
- 3.13 only: `_pyrepl.curses`, `_pyrepl.unix_console`, `_pyrepl.unix_eventqueue` stop at `_ctypes` today because `_pyrepl.curses` falls back to `_minimal_curses`; with `_curses` present they are expected to move (to `smoke` or to another blocker; U10). `_pyrepl._minimal_curses` stays at `_ctypes`.
- Unchanged: `readline`, `rlcompleter`, everything stopped at `unicodedata` or `_ctypes`, `termios`, `tty`, `pty`, `getpass` (already `smoke`), every Windows-only module. On Windows nothing changes: the curses modules stay `ModuleNotFoundError`, as in CPython.

## 3. Reference data (measured on the Linux references 3.13.18 / 3.14.10 / 3.15.2 unless marked)

### 3.1 Module surface
- Functions (80; 79 on 3.13, which lacks `assume_default_colors`), with the owning ticket: **T2** `setupterm tigetflag tigetnum tigetstr tparm putp`; **T3** `initscr endwin isendwin newwin newpad doupdate update_lines_cols`; **T5** `ungetch unget_wch halfdelay flushinp typeahead has_key keyname unctrl getmouse ungetmouse mousemask mouseinterval`; **T6** `assume_default_colors baudrate beep can_change_color cbreak color_content color_pair curs_set def_prog_mode def_shell_mode delay_output echo erasechar filter flash get_escdelay get_tabsize getsyx getwin has_colors has_extended_color_support has_ic has_il init_color init_pair intrflush is_term_resized killchar longname meta napms nl nocbreak noecho nonl noqiflush noraw pair_content pair_number qiflush raw reset_prog_mode reset_shell_mode resetty resize_term resizeterm savetty set_escdelay set_tabsize setsyx start_color termattrs termname use_default_colors use_env`.
- Data: `error`, `window`, `version`, `__version__`, `ncurses_version`, `_C_API` (absent in pyJVM), the integers of 1.4.
- `curses` (the package) has 312 names before `initscr` (311 on 3.13).

### 3.2 Window and panel surface
- Window methods (74) by ticket: **T3** `addch addnstr addstr move getyx getbegyx getmaxyx getparyx refresh noutrefresh erase clear clrtobot clrtoeol inch instr derwin subwin subpad` and the attribute `encoding`; **T4** `attroff attron attrset bkgd bkgdset border box chgat clearok cursyncup delch deleteln echochar getbkgd hline idcok idlok immedok insch insdelln insertln insnstr insstr is_linetouched is_wintouched leaveok mvderwin mvwin overlay overwrite putwin redrawln redrawwin resize scroll scrollok setscrreg standend standout syncdown syncok syncup touchline touchwin untouchwin vline`; **T5** `get_wch getch getkey getstr keypad nodelay notimeout timeout enclose`.
- `_curses_panel`: `bottom_panel`, `new_panel`, `top_panel`, `update_panels`, `error`, `panel`, `version`, `__version__`; panel methods `above below bottom hidden hide move replace set_userptr show top userptr window`.

### 3.3 Measured rows (same on the three lanes unless 3.4 says otherwise; `TERM=xterm`, 24x80 pty, `LANG=C.UTF-8`)
- Before `setupterm`: `tigetstr` raises the 3.4 text. Before `initscr`: `newwin`, `color_pair`, `endwin`, `isendwin`, `termname`, `baudrate`, `has_colors`, `keyname`, `unctrl`, `napms`, `getwin` raise `_curses.error: must call initscr() first`.
- `setupterm("no-such-term-xyz", fd)`: `_curses.error: setupterm: could not find terminal`; `setupterm(5, fd)`: `TypeError: setupterm() argument 'term' must be str or None, not int`; a second `setupterm` returns `None`.
- `tigetstr("cup") == b'\x1b[%i%p1%d;%p2%dH'`; absent capability: `tigetstr` `None`, `tigetnum` -2, `tigetflag` -1; `tigetnum("colors") == 8`; `tigetflag("am") == 1`; `tparm(tigetstr("cup"), 3, 5) == b'\x1b[4;6H'`; `tparm("x")`: `TypeError: a bytes-like object is required, not 'str'`; eleven arguments: `TypeError: tparm() takes at most 10 arguments (11 given)`.
- After `initscr`: `LINES, COLS == 24, 80`; `stdscr.encoding == 'UTF-8'`; `termname() == b'xterm'`; `longname() == b'xterm terminal emulator (X Window System)'`; `baudrate() == 38400`; `erasechar() == b'\x7f'`; `killchar() == b'\x15'`; `curses.initscr() is stdscr` is false.
- `addstr(1, 2, "abc" + e-acute + a CJK character)` then `getyx() == (1, 8)`; `instr(1, 2, 6) == b'abc\xc3\xa9'`; `inch(1, 2) == 97`; `inch(y, x) == (65 | A_BOLD)` after `addch(y, x, 65 | A_BOLD)`; `addstr(1, 1, 5)`: `TypeError: expect bytes or str, got int`; `addstr(1, 1, "a\0b")`: `ValueError: embedded null character`; `move(-1, -1)`: `_curses.error: wmove() returned ERR`; `newwin(500, 500, 2, 3)` succeeds.
- Input with `nodelay(True)` and nothing queued: `getch() == -1`; `getkey()` and `get_wch()` raise the 3.4 text; `ungetch(65)` then `getch() == 65`; `unget_wch(e-acute)` then `get_wch()` returns it; `ungetch(KEY_LEFT)` then `getkey() == 'KEY_LEFT'`; `keyname(KEY_LEFT) == b'KEY_LEFT'`; `keyname(1) == b'^A'`; `keyname(-1)`: `ValueError: invalid key number`; `has_key(KEY_LEFT)` is **true** for `xterm` (corrected by ticket 0, measured on all three lanes; `has_key(65)` and `has_key(-1)` are false).
- Colours: `has_colors()` true, `can_change_color()` false; after `start_color`: `COLORS == 8`, `COLOR_PAIRS == 64`, `has_extended_color_support()` true; `init_pair(1, 1, 2)`, `pair_content(1) == (1, 2)`, `color_pair(1) == 256`, `pair_number(256) == 1`; `init_pair(99999999, 1, 2)`: `ValueError: Color pair is greater than COLOR_PAIRS-1 (63).`; `color_content(1) == (680, 0, 0)`.
- Other: `ACS_ULCORNER == 4194412`, `ACS_HLINE == 4194417`; `mousemask(ALL_MOUSE_EVENTS) == (268435455, 0)`; `getmouse()` with no event: `_curses.error: getmouse() returned ERR`; `curs_set(1) == 1`; `get_escdelay() == 1000`; `get_tabsize() == 8`; `is_term_resized(24, 80)` false; `refresh(0, 0, 0, 0, 3, 3)` on a window: `TypeError: refresh() takes no arguments (6 given)`.
- Panels: `type(p).__name__ == 'panel'`; one panel: `top_panel() is p`, `bottom_panel() is p`, `p.above() is None`, `p.below() is None`, `p.hidden()` false, `p.window() is w`; `new_panel(5)`: `TypeError: new_panel() argument must be _curses.window, not int`.
- Start-up locale of the reference: `LC_CTYPE=C.UTF-8`, every other category `C`; `nl_langinfo(CODESET) == 'UTF-8'`.

### 3.4 Lane differences (measured unless marked)
| Item | 3.13 | 3.14 | 3.15 |
| --- | --- | --- | --- |
| `assume_default_colors` | absent | present | present |
| before `setupterm` | `must call (at least) setupterm() first` | `must call setupterm() first` | as 3.14 |
| `addstr(999, 0, "x")` | `addwstr() returned ERR` | `addwstr() returned ERR` | `mvwaddwstr() (called by addstr()) returned ERR` |
| `getkey()` / `get_wch()` without input | `no input` | `no input` | `wgetch() (called by getkey()): no input` / `wget_wch() (called by get_wch()): no input` |
| pad `refresh()` without arguments (`refresh() for a pad requires 6 arguments`) | `_curses.error` | `_curses.error` | `TypeError` |
| `chgat` with five arguments | `chgat requires 1 to 4 arguments` | `_curses.window.chgat requires 1 to 4 arguments` | as 3.14 |
| `termattrs()` (`xterm`) | 2164260608 (unsigned) | 2164260608 | -2130706688 (signed) |
| panel `userptr()` when unset | `no userptr set` | `no userptr set` | `panel_userptr() (called by userptr()) returned NULL` |
| `'__module__' in _curses.window.__dict__` | false | true | true |
| second `setupterm` | skipped | skipped | skipped (corrected by ticket 0, probe B5: after `setupterm('xterm')`, `setupterm('vt100')` and `setupterm('dumb')` keep the xterm capabilities on every lane) |
| error text of a failing curses call (source) | per call site | `%s() returned ERR` | `%s() returned %s` or `%s() (called by %s()) returned %s` |

Every other lane difference comes from ticket 0's tables (U12) and probes; nothing is version-gated that is not in this table or in those tables.

## 4. Review checklist that applies to every ticket (Opus)
1. **Ownership.** The diff contains only files the ticket owns; no `Windows*` or `Sqlite3*` file; no shared class references a `PosixCurses*` class except `ImportSupport.createNative`; no jar, class, native library or database file; no `HANDOFF.md`.
2. **No placeholders.** A method outside the ticket is absent; nothing returns a made-up value; no `catch` that turns a failure into a default.
3. **Native safety.** For every downcall the reviewer reads the `FunctionDescriptor` beside the prototype (the ncurses manual page quoted in the ticket report; there is no header on the host): argument count, `int` against `short` against `chtype`, pointer against value, variadic option. Every returned string is copied before the next call. No call can reach a freed `WINDOW*` or `PANEL*` (state check under the lock). `setupterm` always gets an `errret` pointer. Buffers for `winnstr`, `wgetnstr`, `getcchar`, `MEVENT` have the size the function may write.
4. **Lock.** Every entry point takes `LOCK` in a `try` / `finally`; no Python code runs under it; the only waits that release it are the slice loop and `napms`; the window delay is restored in a `finally`.
5. **Preconditions.** Each function checks exactly what `preconditions.tsv` says, before touching the library.
6. **Errors.** Every text equals section 3 or the lane's `errnames` table character for character.
7. **Lanes.** Every lane switch goes through `LangVersion.atLeast` and is a row of 3.4 or of ticket 0's tables.
8. **Terminal.** Every case uses the prologue of 2.2 unchanged (byte-equal to `curses_window_pty.py`'s), checks `ttyname` before `initscr`, restores descriptors in a `finally`, prints nothing ncurses wrote.
9. **Gates.** N6c-min and W-min logs exist; methodsize 0 over 8000; each new case ran alone under `timeout` three times first; the report quotes the trace line; no `hs_err*` file.
10. **SAFETY 2.3** read in the diff and in every script the ticket ran.

## 5. Tickets

### Ticket 0. Evidence, tools, baseline (no runtime change)
Implementer tier: **sonnet**. Mechanical measurement work with clear outputs. Wave A, slot A. Owns: `work/n6/curses/**`, new `tools/pty_run.py`, `E:\pyjvm-work\n6\curses\brief_common.md`.
Do:
1. Slots: refresh the four slot trees to `n6` with the existing `E:\pyjvm-work\n6\mkslots.sh` / `refresh_one.sh`; run one existing case (`termios_pty`) from a slot on both OSes.
2. `work/n6/curses/measure/src/`: `Modules/_cursesmodule.c`, `Modules/_curses_panel.c`, `Modules/clinic/_cursesmodule.c.h`, `Modules/clinic/_curses_panel.c.h`, `Include/py_curses.h`, `Lib/curses/*.py`, `Lib/test/test_curses.py` for `v3.13.18`, `v3.14.10`, `v3.15.2`, taken with `git show` from `E:\cpython` by a committed `getsrc.sh`, unedited, with a `README` naming the tags and the PSF licence (check `tests/test_licenses.py` accepts the directory, else keep `src/` in scratch and commit only `getsrc.sh`).
3. `tools/pty_run.py` (GPL header; runs under the reference CPython only): `pty_run.py --timeout N --log FILE [--rows R --cols C] [--feed HEX] [--signal NAME@SECONDS] -- cmd ...`: private pty per 2.2, own session, drains the master into `FILE`, optional input bytes and one signal to the child's pid, kills and reaps at the limit, exit status of the child. Importable (`run(argv, ...)`) for pytest.
4. Probes `probe_A.py` (surface: names by kind from fixed lists, integers, type rules) ... `probe_G.py` (B terminfo, C window output, D input, E colours and modes, F panels, G `Lib/curses` layer), each in the case shape of 2.2 with the pty prologue, about 400 rows in all, every row a `try` that prints class and text. Run on the three Linux references into `measure/ref/`; `cmp.py` and the section runner adapted from `work/n6/sqlite3/measure/`. Every row of 3.3 and 3.4 must be reproduced; a row that is not is reported to the lead before ticket 2.
5. `preconditions.tsv` (function, lane, required state) and `errnames-313.tsv` / `-314.tsv` / `-315.tsv` (Python function, branch, C function name in the error text), extracted from the sources by a committed script; spot-checked against 20 probe rows per lane.
6. `sysncurses.py`: the `ctypes` binding of the system libraries used in 0.1 (key names, globals, struct round trips, signal dispositions before and after `initscr`), rerun; its output committed. It also checks the `ACS_*` table of 1.4 against the reference values (U11) and finds `newscr` (U4).
7. `baseline.md`: (a) today's failure under pyJVM per lane and OS for `import _curses`, `_curses_panel`, `curses`; (b) the `STDLIB_STATUS.md` rows of 2.6 quoted; (c) on the Linux 3.15 lane `test_curses` through the guard under CPython in both modes (expected 108 / 4 and 111 / 1) and under pyJVM today (expected: import error); (d) the gate baseline is the sqlite3 final (`work/n6/sqlite3_checkpoint_final.md`), with the `git diff --stat c56620e n6 -- runtime pyjvm315 tests tools` shown; (e) U5: the lines of the gate scripts that export or scrub the environment, and the values of `TERM`, `LANG`, `LC_ALL` a case sees under each gate script on both interpreters.
8. Write `brief_common.md` with the text of 2.4.
Acceptance: evidence committed; `baseline.md` has (a)-(e); the 0.1 numbers reproduced or the difference reported; nothing under `runtime/`, `tests/`, `pyjvm315/` changed.
Review checklist: every curses run was under `setsid -w` and a timeout; `pty_run.py` opens with `O_NOCTTY`, signals only its child, removes nothing outside its own temporary directory; the probes follow the print rules.

### Ticket 1. Spike under the JVM (scratch only)
Implementer tier: **sonnet**. Throwaway experiments with a fixed question list. Wave A, slot B. Owns: scratch `E:\pyjvm-work\n6\curses\t1\` and `spike.md` there (the lead commits it as `work/n6/curses/spike.md`). The slot may be edited for the experiments and is reset afterwards.
Build a throwaway `_cursesx` native module (one Java file registered in the slot's `ImportSupport`) and answer on the Linux 3.15 lane:
a. FFM lookups of the three libraries; a function from each; the data symbols of 0.1 and `newscr`; `tparm` with `firstVariadicArg(1)`; `tigetstr`'s `-1`; `setcchar` before and after `initscr` with guard bytes; `MEVENT`.
b. U2: `setlocale(LC_CTYPE, NULL)` and `nl_langinfo(CODESET)` in the JVM with `LANG=C.UTF-8`, with `LANG` unset, with `LC_ALL=C`; then wide output (`waddwstr` of e-acute and a CJK character, `winnstr` read back) in each, with and without the coercion of 1.5.
c. The pty prologue of 2.2 under pyJVM: `os.dup2` onto 0 and 1, `ttyname` check, FFM `initscr` / `waddwstr` / `wrefresh` / `endwin`, descriptors restored, `print` works afterwards and its text is not lost or reordered.
d. U3: `sigaction` query through FFM for `INT`, `TERM`, `HUP`, `QUIT`, `TSTP`, `WINCH` before and after `initscr`, with and without `import signal`, and after `signal.signal(SIGWINCH, h)`.
e. The slice loop of 1.7 in a JVM child on a pty (`tools/pty_run.py`): `SIGINT` to the child gives `KeyboardInterrupt` within 1 s; master closed (end of file) makes a blocking `getch` return -1 at once without spinning (CPU time measured); a new window size plus `SIGWINCH` to the child gives `KEY_RESIZE`; a second thread draws while the main thread waits.
f. Exit: an uncaught exception after `initscr` without `endwin`, `sys.exit` from another thread during a slice, `SIGTERM` to the child: is the pty's termios state (read through the master) restored by a shutdown step placed after the `atexit` callbacks; read `AtexitModule.shutdown` and say exactly where the late registry of 1.8 goes.
g. `initscr` with `TERM=no-such-term` in a scratch JVM child: confirm that ncurses ends the process and that the `setupterm` pre-check of 1.6 prevents it.
h. `_cursesx.__dict__.items()` from Python (what `Lib/curses/__init__.py` does); a sealed class that cannot be instantiated; `PosixStructSeq` with module `curses`.
i. Cost: 100,000 `waddch` + one `wnoutrefresh` per 1,000, against CPython.
Stop and report to the planner if: (a) a data symbol cannot be read; (b) wide text fails in every setting; (c) the prologue cannot work under pyJVM; (d) ncurses replaces a handler HotSpot needs, or `SIGWINCH` is never at its default; (e) Ctrl-C cannot be delivered or end of file spins; (g) the pre-check does not prevent the exit.
Acceptance: `spike.md` answers a-i with file names; the slot is reset; no file outside scratch; no `hs_err*` left unexplained.

### Ticket 2. Loader, module foundation, terminfo layer
Implementer tier: **opus**. The loader, the lock and the argument helpers every later ticket builds on, plus shared registration files and the Windows guard. Wave B. Owns: new `PosixCursesNative.java`, `PosixCursesConsts.java`, `PosixCursesArgs.java`, `PosixCursesModule.java`; `ImportSupport.java` (two edits); `tests/test_import_runtime.py` (the class list); `tests/conformance/os_platform.py` (add `_curses` and `curses` to the Windows loop); new `tools/gen_curses_consts.py`; new `tests/test_posix_curses_loader.py`; new cases `curses_module_surface`, `curses_terminfo`.
Do:
1. `PosixCursesNative` per 1.1, 1.2, 1.5, 1.7. API fixed here for all later tickets: `static MethodHandle fn(String name, FunctionDescriptor d, Linker.Option... o)` (a Java error naming the symbol when missing), `static boolean has(String name)`, `static MemorySegment data(String name, long size)`, `static int intGlobal(String name)`, `static final ReentrantLock LOCK`, `static volatile boolean setuptermCalled, initscrCalled, startColorCalled`, `static volatile int halfdelayTenths`, `static String cstr(MemorySegment p)` and `static byte[] cbytes(MemorySegment p)` (copy to the NUL), `static MemorySegment wide(Arena a, String s)`, `static RuntimeException rethrow(Throwable t)`.
2. `PosixCursesConsts` per 1.4 and the generator.
3. `PosixCursesArgs`: the optional `[y, x,]` group parser with CPython's arity texts per lane, the three converters of 1.5, C `int` / `short` / `long` range checks with CPython's `OverflowError` texts, `attr` parsing. Texts from the three sources; no lane logic outside ticket 0's tables.
4. `PosixCursesModule.create()`: constants, `error`, `version`, `__version__`, `ncurses_version`, the `window` type is **absent** until ticket 3, error helpers (`raiseErr(cFunc, pyFunc)` producing the lane's text, `requireSetupterm`, `requireInitscr`, `requireStartColor`), and `setupterm`, `tigetflag`, `tigetnum`, `tigetstr`, `tparm`, `putp` (1.6). `Lib/curses/__init__.py` imports with this alone (`from _curses import *`), so `import curses`, `curses.ascii`, `curses.has_key` work from this ticket on; `curses.panel` and `curses.textpad` wait for tickets 7 and 3.
5. Registration: `"_curses"` in `POSIX_ONLY`, `case "_curses" -> PosixCursesModule.create()`. On Windows the name then takes the existing "another OS's module" path (`ImportSupport.java:62`).
6. `tests/test_posix_curses_loader.py` (Linux only; pyJVM-only behaviour): nothing of ncurses loads before `import _curses` (class-load log); the trace line; the version floor and the missing-library and reentrant errors through test-hook system properties (`pyjvm.test.curses.lib`, `pyjvm.test.curses.version`) that only the test sets; the locale step with `LANG` unset in a child JVM.
7. Cases. `curses_module_surface`: names by kind from lists in the case (per lane), the 60 integers, `KEY_MIN` / `KEY_MAX` and the `KEY_*` dict, `error` MRO and module, `ncurses_version` type and length (not values), every "must call ... first" row of probe A for functions that exist now, and (Windows branch) the `ImportError` rows. `curses_terminfo`: 3.3's terminfo rows with `fd` = the slave of an `os.openpty()` pair (never 0-2), `setupterm` twice, the argument errors.
Acceptance: both cases equal CPython on three lanes on Linux and pass on Windows three lanes; probe sections A and B rows that need no screen; the loader pytest; `os_platform` on both OSes; **full K-min and W-min**; methodsize 0 over.
Review checklist: section 4 items 2, 3, 5; `PosixCursesNative` has no static initialiser reachable without the import; `test_windows_never_loads_posix_ffm` lists all ten names and passes; the test hooks cannot be reached without the system property; the locale step touches only `LC_CTYPE`.
Depends on: T0, T1.

### Ticket 3. Screen and window core
Implementer tier: **opus**. Ownership of native windows, the Cleaner order and the shutdown step are decided here for every later ticket. Wave C. Owns: new `PosixCursesScreen.java`, `PosixCursesWindow.java`, the shells `PosixCursesWinOut.java`, `PosixCursesInput.java`, `PosixCursesTerm.java`; `PosixCursesModule.java` (`create()` only: the install calls and the `window` export); `AtexitModule.java` (the late registry of 1.8); new case `curses_window_pty`; new `tests/test_posix_curses_core.py`.
Do:
1. `initscr` (1.6, including the pre-check and a second call), `endwin`, `isendwin`, publication, `update_lines_cols`, `doupdate`, `newwin` (both arities), `newpad`.
2. The `window` type (1.3), `WinState` and the Cleaner (1.8), the 19 core methods of 3.2, `encoding`. `refresh` and `noutrefresh` include the pad forms (six arguments, `prefresh` / `pnoutrefresh`) and the lane's error class (3.4).
3. `AtexitModule.atShutdownLate` and the `endwin` step (1.8).
4. Case `curses_window_pty` with the pty prologue (2.2; this file is the master copy): `initscr` type and size, `LINES` / `COLS` / the 43 `ACS_*` names and that each value is an `int`, `newwin` geometry, `addstr` / `addnstr` / `addch` with `str`, `bytes`, `int`, attributes and wide characters, read back with `inch` / `instr`, `move` / `getyx`, the erase family read back, sub-window geometry (`getparyx`, `getbegyx`), pad refresh forms and errors, `refresh` argument errors, `endwin` / `isendwin`, `initscr` twice.
5. `tests/test_posix_curses_core.py` (JVM child on a pty through `tools/pty_run.py`): the pre-check error with `TERM=no-such-term` (the JVM survives); an uncaught exception after `initscr` leaves the pty's termios restored (read through the master); `sys.exit` likewise; sub-windows dropped before and after their parent, collected with the polling rule, no crash; 10,000 short-lived windows.
Acceptance: the case equals CPython on three lanes on Linux and passes on Windows; probe section C rows for the core methods; the pytest three times in a row; `curses_module_surface` and `curses_terminfo` still pass; **full K-min and W-min** (`AtexitModule` changed: `atexit` cases and pytest must be unchanged); methodsize 0 over.
Review checklist: section 4 items 3, 4, 8; `AtexitModule` names no `Posix*` class and behaves as before when no late step is registered; `delwin` is never called for `stdscr`, never twice, never for a parent with live children; the Cleaner action holds no Python object; the shutdown step cannot throw.
Depends on: T2.

### Ticket 4. Window output and attributes
Implementer tier: **sonnet**. Many small ports of C functions onto an API that exists. Wave D, slot A. Owns: `PosixCursesWinOut.java`; new case `curses_window_output`.
Do: the 46 methods of 3.2 (T4), each a port of the C function of each tag (argument groups, the wide and narrow branches, the error names of the lane). `putwin(file)` per 1.6. `overlay` / `overwrite` with and without the six coordinates (`copywin`). `border` and `box` with `chtype` and one-character arguments. `resize`, `mvwin`, `mvderwin` keep `WinState` valid (the `WINDOW*` does not change).
Case `curses_window_output`: each method once with read-back through `inch` / `instr` / `getbkgd` / `is_linetouched` / `getyx` / `getmaxyx`, the argument errors of probe C, `chgat`'s lane text, `putwin` into `io.BytesIO` (length greater than zero and type only: the dump format is the library's).
Acceptance: the case on three lanes (Linux) and Windows; probe section C in full; N6c-min and W-min; all earlier curses cases.
Review checklist: section 4 items 3, 6; every `[y, x,]` method moves and acts as the C code does (`mvw*` against `w*` names in errors); no method outside the 46.
Depends on: T3. Parallel with T5, T6, T7.

### Ticket 5. Input, keys, mouse
Implementer tier: **opus**. The lock is released here and signals meet a blocking native read; a mistake is a hang or a race no ordinary test shows. Wave D, slot B. Owns: `PosixCursesInput.java`; new case `curses_input_pty`; new `tests/test_posix_curses_input.py`.
Do: the 9 window methods and 12 module functions of 3.1 / 3.2 (T5); the slice loop of 1.7 exactly, including the end-of-file rule; `getstr` unsliced (all argument forms, result `bytes`, `b''` on `ERR`); `halfdelay` sets `halfdelayTenths`; `getmouse` / `ungetmouse` with the 20-byte `MEVENT`; `has_key` bound to the library function.
Case `curses_input_pty` (keys written to the master before each read; `cbreak`, `noecho`, `timeout(2000)`): plain keys through `getch`, `getkey`, `get_wch`; a non-ASCII character through `get_wch`; an arrow key with `keypad(True)` using the bytes of `tigetstr("kcuu1")`; the same bytes with `keypad(False)`; `nodelay` rows and their lane texts; `timeout(50)` expiring; `ungetch` / `unget_wch` / `ungetmouse` + `getmouse`; `keyname`, `unctrl`, `flushinp`, `getstr` of a line ending in a newline; `mousemask`, `mouseinterval`.
pytest (JVM child on a pty): `SIGINT` during a blocking `getch` raises `KeyboardInterrupt` within 1 s and the window's delay is unchanged afterwards; end of file returns -1 at once and uses under 100 ms of CPU; `SIGWINCH` after a size change gives `KEY_RESIZE` and new `LINES` / `COLS`; `halfdelay(3)` returns after about 300 ms; a second thread draws 100 times while the main thread waits; `getch` on a non-main thread; a signal handler that raises.
Acceptance: the case on three lanes (Linux) and Windows; probe section D; the pytest ten times in a row on 3.15 and once on 3.13 and 3.14; N6c-min and W-min; all earlier curses cases.
Review checklist: section 4 item 4; the delay is restored on every path, including a raising handler; no path can loop without a deadline, a result or the end-of-file check; the lock is not held across `dispatchPending`; `getstr`'s buffer is the size passed to `wgetnstr` plus one.
Depends on: T3 (and T1 e). Parallel with T4, T6, T7.

### Ticket 6. Colours, modes, terminal functions
Implementer tier: **sonnet**. Fifty-five mostly one-call functions with tabled preconditions. Wave E, slot A. Owns: `PosixCursesTerm.java`; new case `curses_colors_modes`.
Do: the 55 functions of 3.1 (T6). Colours through the extended functions (`init_extended_pair`, `init_extended_color`, `extended_pair_content`, `extended_color_content`), with CPython's range errors per lane; `start_color` publishes `COLORS` / `COLOR_PAIRS` and sets the flag; `cbreak`, `nocbreak`, `raw`, `noraw` clear `halfdelayTenths`; `napms` per 1.7; `getsyx` / `setsyx` per 1.6; `getwin` per 1.6; `resizeterm` / `resize_term` update `LINES` / `COLS`; `termattrs` signed on 3.15 (3.4); `assume_default_colors` only on 3.14+; `filter` and `use_env` before `initscr` only as the C code allows.
Case `curses_colors_modes`: the colour rows of 3.3 and their errors; each mode function's return value with the flag argument forms; `curs_set`, `savetty` / `resetty`, `def_prog_mode` / `reset_prog_mode`, `resize_term` then `LINES` / `COLS` / `getmaxyx`, `is_term_resized`, `getsyx` / `setsyx` round trip, `get/set_escdelay`, `get/set_tabsize`, `putwin` + `getwin` round trip of a window's text (only when ticket 4 is merged; else the row waits in probe E), `termattrs` type and sign.
Acceptance: the case on three lanes (Linux) and Windows; probe section E; N6c-min and W-min; all earlier curses cases.
Review checklist: section 4 items 5, 6; nothing changes the mode of a terminal other than through ncurses; no function outside the 55.
Depends on: T3. Parallel with T4, T5, T7.

### Ticket 7. `_curses_panel`
Implementer tier: **sonnet**. A small module on the lifetime rules ticket 3 fixed. Wave E, slot B. Owns: new `PosixCursesPanel.java`; `ImportSupport.java` (two edits: `"_curses_panel"` in `POSIX_ONLY`, one `case`); `tests/conformance/os_platform.py` (add `_curses_panel`); new case `curses_panel_pty`; new `tests/test_posix_curses_panel.py`.
Do: the module and type of 3.2 per 1.3 and 1.8; `libpanelw.so.6` loaded at import (`ImportError` naming it when missing); `new_panel` type check; `replace`, `move`, `set_userptr` / `userptr` with the lane text; the weak map and the walk rule.
Case: three panels kept referenced: order through `above` / `below` / `top_panel` / `bottom_panel` after `top`, `bottom`, `hide`, `show`; `hidden`; `window()` identity; `move`; `replace`; `userptr` rows; `update_panels`; `curses.panel` re-exports. pytest: a dropped panel disappears from `top_panel()` after the polling rule; 1,000 panels created and dropped; a panel outliving its window reference keeps the window alive.
Acceptance: the case on three lanes (Linux) and Windows; probe section F; the pytest; **full K-min and W-min** (`ImportSupport` changed); all earlier curses cases.
Review checklist: section 4 items 3, 4; `del_panel` exactly once per panel; the window is never freed while a panel holds it.
Depends on: T3. Parallel with T4, T5, T6.

### Ticket 8. Threads, lifetime, signals, a real terminal
Implementer tier: **opus**. Finds what the per-feature tickets cannot: races, exits, and the difference between a pty and a terminal. Wave F. Owns: new `tests/test_posix_curses_stress.py`, `work/n6/curses/manual.md`; fixes only in `PosixCurses*.java` and only after naming the file to the lead.
Do (JVM children on ptys, bounded joins, a watchdog, per-run limits; stress counts behind `PYJVM_CURSES_STRESS=1`): four threads drawing into separate windows and one reading; windows and panels created and dropped from several threads with collections in between; `endwin` from one thread while another waits in `getch`; `SIGTERM` during a slice (terminal restored, exit status as the JVM's); exit while a thread sits in `getstr` (the 500 ms rule of 1.8); `curses.wrapper` raising inside. `manual.md`: the by-hand checklist for a real terminal, run **by the owner**, not by an agent: resize, Ctrl-C in `getch` and in `getstr`, Ctrl-Z and `fg`, the mouse, non-ASCII text, exit by exception, `kill -9` (terminal not restored: expected).
Acceptance: the pytest ten times in a row on 3.15 on Linux, once on 3.13 and 3.14, the stress run three times; skipped cleanly on Windows; no `hs_err*`; N6c-min and W-min when a runtime file changed.
Review checklist: every thread is joined with a timeout; no test sends a signal to anything but its own child; claims of "as in CPython" are backed by a CPython run of the same program.
Depends on: T4-T7.

### Ticket 9. CPython's tests, the stdlib layer, cost
Implementer tier: **sonnet**. Triage against a fixed reference with labels. Wave G. Owns: `tools/run_cpython_test.py` (new option `--pty`), new `work/n6/curses/cpython_tests.md`, `work/n6/curses/perf.md`, new case `curses_stdlib`; fixes only in `PosixCurses*.java` after naming the file to the lead.
Do:
1. `--pty` (POSIX only): each lane's child gets stdin and stdout on a private pty as `tools/pty_run.py` does, `RESULT` and `SUMMARY` lines are parsed from the drained bytes; without the option nothing changes.
2. Linux 3.15 lane, the guard as runner, `setsid -w`, `--timeout 1800` inside `timeout 3700`: `test_curses` without a terminal (CPython: 108 ok, 4 skipped) and with `--pty` (CPython: 111 ok, 1 skipped). Target: every test id has CPython's status. Each difference is fixed or named in `cpython_tests.md` with a label: `library` (6.4 against 6.5, proved with `sysncurses.py`), `gc-timing`, `core` (with a minimal repro), `other`. No test is deselected without being named.
3. Case `curses_stdlib`: `curses.wrapper` (return value, terminal state calls, an exception passing through), `curses.textpad.Textbox` (`do_command` sequences and `gather`) and `rectangle`, `curses.ascii` functions, `curses.has_key.has_key` against `_curses.has_key` for a fixed key list, `curses.panel` names. A pytest row per lane: `import _pyrepl.curses` on 3.13 and 3.14 uses `_curses`.
4. `perf.md`: 100,000 `addch`, 10,000 `addstr` of 40 characters, 1,000 `refresh`, 100,000 `nodelay` `getch`, against CPython (seconds, ratio). No optimisation unless a ratio is above 20: then report first.
Acceptance: `cpython_tests.md` with counts for both modes and every differing id labelled; the case on three lanes (Linux) and Windows; **full K-min and W-min** (a tool changed); existing users of `run_cpython_test.py` unchanged (one sqlite3 module rerun).
Review checklist: both runs used the guard, `setsid` and timeouts; labels are backed by a repro or a source line; no skip was added to a corpus file.
Depends on: T8.

### Ticket 10. Documentation and final gates
Implementer tier: **sonnet** (a Haiku agent runs the gates). Wave H, alone. Owns: `STDLIB_STATUS.md`, `tools/stdlib_manifest.json`, `JVM_BACKEND.md`, `ROADMAP.md` (line 135), `work/native_modules_plan.md` (the N6 status bullet for `_curses`), `work/n6/curses_checkpoint_final.md`, the HANDOFF entry text.
Do:
- Regenerate the status files **in WSL only, with full runs** (`stdlib12.sh` as model: `all` on lanes 3.13 and 3.15, fresh `--work` and build cache outside the repo, then `manifest` and `report`; never `--only`, never on Windows), under `setsid -w` with stdin from `/dev/null`. Expected: 2.6; every other changed row is explained.
- `JVM_BACKEND.md`: a section "curses (N6: `_curses` and `_curses_panel` over FFM)": the classes, the three system libraries and the errors when they are missing, the trace switch, the locale step, the lock and the slice loop, unsliced `getstr`, signals, lifetime and the panel difference, the shutdown step, the `initscr` pre-check, `_C_API`, the single cached module, the 6.4 / 6.5 note and every `library` row, Windows absence, the rules for anyone writing tests (2.2, 2.3); update the "missing native modules" row at line 163.
- **N6c-full:** copy `lfull.sh`, `gate_step.sh`, `launch_lfull.sh`, `wfull.ps1`, `stdlib12.sh` from `E:\pyjvm-work\n6\sqlite\t12\` to `E:\pyjvm-work\n6\curses\t10\`, log paths changed, tree paths unchanged. **Inside `gate_step.sh`, `lfull.sh`, `wfull.ps1` and the status script add: unset `PYJVM_SQLITE3`, set `PYJVM_SQLITE3_REQUIRE=vendored`, and on Linux `TERM=xterm` and `LANG=C.UTF-8`** (no curses switch exists to require: 1.2). Before the run, move aside the conformance caches **and the strict unit and build directories** (`strict-units-pyjvm-n5-A`, `strict-build-pyjvm-n5-A`): the sqlite3 gate silently reused old strict units. Exclusive lock, one step at a time, each under its own timeout; normal times are the sqlite3 final's (Linux pytest 27 min, lanes 15-20 min, strict 10 min; Windows pytest 17 min, lanes 17-22 min).
- `curses_checkpoint_final.md` in the shape of `work/n6/sqlite3_checkpoint_final.md`: tree, times, scripts with the lines that set the switches quoted, totals per OS and lane against the sqlite3 final (Linux pytest 327 / 28 / 2 xfailed, 3.15 468 / 3 / 3, 3.14 454 / 2 / 18, 3.13 445 / 2 / 27, strict 808 PASS; Windows pytest 221 / 137 / 2, 3.15 471 / 0 / 3, 3.14 456 / 0 / 18, 3.13 447 / 0 / 27; methodsize 6235, 0 over 8000), every changed case explained (expected: the 8 new cases `curses_module_surface`, `curses_terminfo`, `curses_window_pty`, `curses_window_output`, `curses_input_pty`, `curses_colors_modes`, `curses_panel_pty`, `curses_stdlib` pass on all six lane runs; nothing else changes), pytest totals = sqlite3 final + the new tests listed per file (on Windows the new files skip), the status diff, methodsize, one `PYJVM_CURSES_TRACE=1` line and one `PYJVM_SQLITE3_TRACE=1` line from the Linux gate tree, the leftover check (no `java` process of ours, no `hs_err*`, no stray pty-holding child, lock files gone, clean trees).
Acceptance: `compare.py` reports `problems: 0` on six lane runs; methodsize 0 over 8000; the strict lane ran all 32 units fresh; status rows changed only as 2.6 or explained; no leftover.
Review checklist: every number recomputed from the raw logs; the switches are set in the script text, not in the caller's environment; the HANDOFF entry lists what is not done; `test_windows_never_loads_posix_ffm` passed in the Windows gate.
Depends on: T9.

## 6. Rollback
- Each ticket is one commit on `n6`: `git revert` of a ticket's commit removes it; tickets 4-7 revert independently (one file and one case each), ticket 7 also takes its two `ImportSupport` lines.
- **Switching the module off without removing code:** revert ticket 2's two `ImportSupport` edits (and ticket 7's). `import _curses` is then `ModuleNotFoundError` again on every OS, no `PosixCurses*` class can load, and the eight cases must be removed or reverted with it (they would fail on Linux). The status files go back with ticket 10's commit.
- The only shared-code changes are `ImportSupport` (four lines), `AtexitModule.atShutdownLate` (inert without a registered step; it may stay after a rollback), the class list in `tests/test_import_runtime.py`, `os_platform.py`, and `--pty` in `tools/run_cpython_test.py` (inert without the option). Nothing in the sqlite3 group, the POSIX layer or Windows depends on any of it.
- A ticket that fails review twice is not merged; its slot is reset; the tickets after it in 2.5 wait. Nothing is pushed half-reviewed.
- Before ticket 2 merges, the lead tags the tree (`n6-pre-curses`), so the group can be dropped as a whole with one reset of the unpushed part or one revert range of the pushed part.

## 7. Risks
1. **Different ncurses in the oracle (6.5) and in pyJVM (6.4).** A case row can differ for a reason that is neither side's defect. Mitigation: print rules (2.2), `sysncurses.py` as proof, label `library`; key names, `ACS` values, struct sizes and the terminfo database were measured equal.
2. **JVM death instead of a Python error:** a wrong descriptor, a freed window, ncurses calling `exit()`. Mitigation: `errret` always, the `initscr` pre-check, state checks under one lock, review item 3, `hs_err` reporting.
3. **Two owners of signals and of the terminal** (HotSpot and ncurses). Unverified in the JVM (U3); ticket 1 (d) has a stop condition.
4. **The slice loop:** up to 50 ms latency for keys seen by other threads' drawing and for Ctrl-C, idle wake-ups every 50 ms, and the end-of-file rule resting on `poll`. `getstr` is not interruptible (Q1).
5. **The locale** (U2): if the JVM's libc locale is not UTF-8 and coercion fails, non-ASCII output differs from CPython; the gate host has `C.UTF-8`, others may not.
6. **Late finalization:** dropped panels stay on screen until a collection; native window memory lives until then. Documented; cases avoid it.
7. **In-case descriptor redirection:** a case that dies between `dup2` and the restore loses its output (it fails, loudly). The `ttyname` check keeps a broken `dup2` from ever reaching a real terminal.
8. **Host coverage:** one distribution, one library build (U7). Another host can fail at import with a clear error, or behave differently in ways no gate here sees.
9. **`test_curses` writes to descriptor 1 and opens `/dev/tty`:** safe only under `setsid` (2.3). A run started by hand from a terminal without it would draw on that terminal.
10. **Size:** about 4,300 lines of Java in ten files; tickets 4 and 6 are wide (46 and 55 entry points). If a diff passes 1,500 lines the implementer stops at a method boundary and reports; the lead splits the rest into a follow-up on the same file.
11. **Core gaps** surfacing through `Lib/curses`, `textpad` or `unittest` (label `core`): reported, not fixed here.

## 8. Notes filled in by tickets 0 and 1 (gaps found)
Planner's findings so far: the references' static ncurses 6.5 over the system terminfo; `getsyx` / `setsyx` being macros; a `wsl -e` shell having a controlling terminal; `test_curses` opening `/dev/tty`; ncurses `initscr` exiting the process on an unusable terminal; `_locale.setlocale` never reaching libc; the 3.14 pad-refresh error class; `termattrs` signed on 3.15; no curses headers on the gate host.
(Tickets 0 and 1 append here.)

Ticket 0 (2026-12-04, done; Opus review one fix round, merge). Evidence is in `work/n6/curses/measure/` and `baseline.md`. Notes for later tickets:
- **Plan rows corrected:** `has_key(KEY_LEFT)` is true for xterm (3.3), and a second `setupterm` is skipped on all lanes (3.4). check_rows: 73/73/74 of the 3.3/3.4 claims hold.
- **Library facts** (`sysncurses.py`, system ncurses 6.4):
  - all 43 ACS values equal the reference (U11);
  - `newscr` is in `libtinfo.so.6` (U4);
  - `setcchar` works before `newterm`;
  - `tparm` must get nine integers, because with fewer it reads garbage;
  - `termattrs` differs by library (6.4 gives 2164195328, the 6.5 reference 2164260608). Label that row `library`.
- **TERM:** gates inherit `TERM=xterm-256color` and `LANG=C.UTF-8` on Linux, and nothing on Windows. `test_curses` counts depend on TERM: 108/4 and 111/1 with xterm; 109/3 and 112/0 with xterm-256color. Cases pin `TERM=xterm` in their prologue. pytest callers of `pty_run.run` get `TERM=xterm` by default, and an explicit `env` is used as given.
- **`tools/pty_run.py`:**
  - private O_NOCTTY pty;
  - the child gets its own session, and the slave becomes the child's controlling tty through `TIOCSCTTY` in a `preexec_fn`, lead-approved, so a fed `^C` sends SIGINT;
  - non-blocking feed, with `--feed-delay` and `--feed-after`;
  - every loop is bounded by the deadline;
  - the log is written in `finally`.
- **Open notes on `pty_run.py`:**
  - `preexec_fn` is safe only when no other thread runs. Pytest callers must not call `run()` while other threads are running; ticket 8 must respect this.
  - A child that exits normally exactly at the deadline can report 124 and lose its tail, a narrow race at `pty_run.py` ~116-118. Fix it if a ticket hits it.
- **Windows:** pyJVM already matches CPython there (`ModuleNotFoundError` for `_curses`, `_curses_panel` and `curses` on 3 lanes).

Ticket 1 (2026-12-04, done; spike, scratch only, no code merged; evidence in `work/n6/curses/spike.md` and `spike/`). All nine questions were answered on Linux 3.15, no stop condition fired, and no `hs_err*` file appeared. Facts and decisions for later tickets:
- **FFM:** finding the libraries ncursesw-first resolves every symbol, and `libtinfo` is reached through it. `tparm` works with `firstVariadicArg(1)`. `setcchar` and `getmouse` write 28 and 20 bytes. `getsyx` and `setsyx` are macros (implement them in Java from `getyx` / `wmove` on `newscr`, as ncurses' macros do).
- **Locale:** the JVM follows `LANG`. The 1.5 coercion fixes `LANG` unset and `POSIX`. `LC_ALL=C` is not coerced, as in CPython. Pytest tests of the C-locale branch must set `PYTHONCOERCECLOCALE=0`, because the lane Python exports `LC_CTYPE=C.UTF-8`.
- **Signals:** HotSpot owns HUP, INT, QUIT and TERM. `initscr` takes only TSTP and WINCH.
  - `os.kill(os.getpid(), sig)` is an in-process emulation, so SIGWINCH tests must send the signal from outside (`pty_run --signal`).
  - **Lead decision:** with no `signal.signal(SIGINT, ...)` call, Ctrl-C ends the pyJVM process with status 130 instead of raising `KeyboardInterrupt`. This is a pre-existing core gap in `_signal` and is not fixed in N6. Curses cases and tests that check Ctrl-C first install `signal.signal(signal.SIGINT, signal.default_int_handler)`. `JVM_BACKEND.md` documents the gap in ticket 10.
- **Slice loop:** `KeyboardInterrupt` arrives in under 0.1 s. Blocking `getch` at end of input returns -1 without spinning. `KEY_RESIZE` updates `LINES` and `COLS`. A second thread's draw waits about 50 ms at most.
- **Shutdown step** (ticket 3): it goes in `AtexitModule.shutdown()`, after `runExitFuncs()` and before `IoStd.flushAtExit()`. It runs once, takes `tryLock(500 ms)`, then calls `endwin` either way. It restores termios after an uncaught exception, `sys.exit`, SIGTERM and a held lock. The SIGINT, SIGHUP and `os._exit` paths are unverified, and ticket 8 checks them.
- **Bad TERM:** the `setupterm` pre-check returns -1 with errret 0, so `initscr` is never reached. A raw `initscr` would exit the JVM with status 1.
- **Cost:** about 640 ns per `addch` against CPython's 135 ns, from dispatch; the native call itself is 35-55 ns. This is not a blocker.
- **Core differences, not fixed here:** the `w.__dict__` text lacks the module name, and `window.addch` is a `function`, not a `method_descriptor`.
- **Not verified in the spike:** the 3.13, 3.14 and Windows lanes under pyJVM, and a real terminal.

**Ticket 2 (2026-12-04, bbcfc84, done after 2 review rounds).**
- **Plan item 4 corrected:** `import curses`, `curses.ascii` and `curses.has_key` work on 3.13 and 3.14 from T2 on. On 3.15 they wait for both `initscr` (T3) and `start_color` (T6), because Lib/curses/__init__.py reads `_curses.initscr.__doc__` and `_curses.start_color.__doc__` at import.
  - **Lead decision, 2026-12-04:** `start_color` stays in T6, so **T6** adds the 3.15 rows for `import curses`, `curses.ascii` and `curses.has_key` to `curses_module_surface`. T3 only corrects the case comment at line 124 to say "ticket 6".
- **Loading** happens in a synchronized `PosixCursesNative.load()`, retried on each import, not in a class initialiser (plan 1.2). A failed import therefore gives the same ImportError again, instead of NoClassDefFoundError. Each failed import keeps an `Arena.global()` library reference, which is accepted.
- **Lazy terminfo handles:** they use `PosixCursesNative.Fn`, so a missing symbol fails only its own function. Each call costs one volatile read, so hot paths in T4 and T5 (`addch` and similar) use plan 1.1's `private static final MethodHandle`.
- **`PosixCursesArgs`** has the `[y, x,]` group parser (`group()` / `Group`) for T3-T6.
  - `parseTuple` accepts `;message` formats: a wrong argument count raises `TypeError(message)`, and a `y` unit swaps in the message only for a read-only buffer.
  - The `;` texts come from getargs.c and were not measured: the reference builds have no `_testcapi`, and no `;` format is reachable without a screen.
- **Known differences, not fixed here:** `locale.setlocale(LC_CTYPE)` gives `'C'` where CPython gives `'C.UTF-8'`, because LocaleModule does not reach libc. `__text_signature__` is missing on functions, a pyJVM-wide gap. `_curses` appears in `sys.builtin_module_names` on Linux, as `_sqlite3` does.

**Ticket 3 (2026-12-04, c505177, done after 1 review round).**
- **Shutdown step:** `AtexitModule` has a late-step registry, and `PosixCursesScreen.shutdownStep` calls `endwin` after the atexit callbacks. It still calls `endwin` without the lock on a timeout or an interrupt.
  - With no late step registered, exits are unchanged: `atexit_basic`, `thread_exit`, `sys_hooks` and `threading_excepthook` pass on 3 Linux lanes and on Windows 3.15. `atexit_basic` is not in K-min core, so tickets that touch exit code run it themselves.
- **Shells for T4-T6:** `PosixCursesWinOut`, `PosixCursesInput` and `PosixCursesTerm` exist; T4-T6 fill them in. Hot handles live in nested holders `H` as `static final`.
- **`tests/test_posix_curses_core.py`** uses `tools/pty_run.py`, loaded by path. `pty_run` closes the master before returning, so termios is compared through `stty -g`, printed by `/bin/sh -c` on the same pty before and after java. The `os._exit` control proves the comparison catches a terminal that was not restored. Later tickets reuse this pattern.
- **Probe C replay:** every remaining difference follows a later-ticket call (insch/insstr, border/box/hline, scrollok/setscrreg, resize/mvderwin/mvwin, overlay, putwin/getwin). That is 28 core rows per lane, or 43 counting the follow-on rows, plus the known `w.__dict__` text gap.
- **Open, core:** `PyRuntime.classDictView` (PyRuntime.java:3893) always adds `__module__`, while CPython 3.13 has none in `_curses.window.__dict__`. The case row runs on 3.14+ only. On 3.15, `update_lines_cols` waits for T6, because it imports `curses`.
- **Known gaps:**
  - native windows are freed only when the GC runs (plan 1.8), and the no-collect test covers only about 16 MB;
  - the 1x1 derwin test became 1x2, because `addch` into a window's last cell returns ERR in ncurses.

**Ticket 4 (2026-12-04, 7360376, done after 1 review round).**
- **Lead decision, count guards:** ncurses 6.4, and therefore CPython, crashes or corrupts the heap on some count arguments, so pyJVM clamps them.
  - The crashes: `hline` with ±INT_MAX or INT_MIN gives SIGSEGV in whline. `hline(-1)` at x=0 corrupts the heap, and glibc aborts at the later delwin. `scroll(INT_MIN)`, `insdelln(INT_MIN)` and `insdelln(INT_MAX)` crash in wscrl.
  - The clamps: hline/vline n to [0, cells from the cursor to the edge]; scroll/insdelln n to [-height, height], keeping the scrollok-off ERR.
  - The reviewer compared them row by row against CPython 3.15 on non-crashing inputs, and they are exact.
  - `tests/test_posix_curses_output.py` (lead-approved) runs the crashing inputs.
  - Ticket 10 lists this as a JVM_BACKEND.md difference.
- **`is_linetouched`:** the line is range-checked first, erroring for `line < 0 || line > getmaxy`, which matches CPython. The system ncurses returns false where the reference builds raise. `line == height` reads False on CPython too.
- **Not guarded:** chgat, touchline, redrawln, insnstr and setscrreg survived every crash input tried.
- **Ticket 6 (2026-12-05, 675a242, done after 1 review round):**
  - `PosixCursesTerm` has 55 functions (54 on 3.13). `import curses` works on 3.15, and the 3.15 gates are gone.
  - **`set_tabsize`:** ncurses computes the tab column as `(short)T`, so it crashes, and CPython with it, when bit 15 of T is set. pyJVM replaces only those sizes with 32767. Every other size reaches ncurses unchanged, so 65536 and 65544 match CPython. `get_tabsize` returns the size asked for. This is a JVM_BACKEND.md difference for ticket 10.
  - **`update_lines_cols`:** fixed in T3's file. It uses `setattr` on every lane, because `attrs.put` missed compiled `curses` globals on 3.14+.
  - **`resize_term`** with huge sizes only uses memory (clinic `short` caps sizes at 32767; ncurses returns ERR when allocation fails), so it is left unclamped, as in CPython.
- **Ticket 5 (2026-12-05, f21e837, done after 2 review rounds):**
  - **Cooked mode:** ncurses 6.4 `initscr` leaves the tty non-canonical (ICANON 0, measured on CPython), so a cooked `getch` returns keys as they arrive, with no line editing, on both CPython and pyJVM. Slicing loses nothing. The reviewer's finding was withdrawn after measurement.
  - **Half-delay:** ncurses ignores wtimeout/nodelay there, so a slice holds the lock for up to tenths*100 ms instead of 50 ms. This is accepted (CPython also blocks in C for that long) and goes in JVM_BACKEND.md in ticket 10.
  - **Draws during getch:** a draw from another thread waits about 55 ms while getch waits (100 draws take 6-9 s, against 0.5 s on CPython). This is within plan 1.7, and ticket 10 documents it.
  - **Delay changes:** a running read keeps its starting delay. A timeout/nodelay set by another thread applies from the next read, as in CPython. A `halfdelay`/`cbreak` from another thread during a read is not picked up by the running read; that race is unsynchronised in CPython too.
  - **Test loaders:** the T3 and T4 tests now register pty_run in `sys.modules`, so they collect on 3.13/3.14.
- **Ticket 7 (2026-12-05, 6cddcc0, done after 1 review round):**
  - **Mutable panel type:** the panel type is a mutable type on 3.13/3.14 (CPython lacks Py_TPFLAGS_IMMUTABLETYPE there) and immutable on 3.15. It cannot be subclassed on any lane.
  - **New runtime field:** the new `PyClass.mutableType` field relaxes only the class setattr/delattr checks. Only PosixCursesPanel sets it. Plan line 89's "sealed" is superseded for 3.13/3.14.
  - **Runtime-wide differences:** the following rows were dropped from the case as runtime-wide differences, for JVM_BACKEND.md in ticket 10:
    - `__flags__` bit 10 is set on every PyClass;
    - there is no `__basicsize__`;
    - AttributeError texts use the short type name, and `del` of a missing class attribute says "attribute not found";
    - panel functions have no docstrings;
    - after a rename, the base-type error says `_curses_panel.q` where CPython says `q`.
  - **Q6 caveat:** the temporary from an `is` comparison keeps its object alive for the rest of the frame, so `if top_panel() is p:` can keep a dropped panel on screen until that frame ends.
- **Ticket 8 (2026-12-05, 192e4a8, done after 1 review round):**
  - **Shutdown step:** it keeps LOCK after endwin when tryLock succeeds. Before this, a drawing daemon thread's refresh re-entered program mode after endwin (3 of 3 failures on SIGTERM-draw and on sys.exit-draw).
  - **No hang:** the late step runs after `ThreadModule.mainExit` on every Python exit path, and nothing after it takes LOCK.
  - **manual.md:** not written (Q8).
  - **For JVM_BACKEND.md (ticket 10):**
    - pyJVM restores the terminal on sys.exit, SIGINT and SIGHUP, where CPython does not.
    - SIGTERM exits 143 where CPython exits 1, and SIGINT/SIGHUP give 130/129 where CPython gives -2/-1.
    - **Accepted residual risks:** a tight drawing loop can rarely out-barge the 500 ms tryLock (LOCK is non-fair). A curses-backed Python stream dirtied during exit can draw after endwin. After SIG_DFL, or after os.kill of its own pid with the default action, the terminal is not restored, the same as CPython.
- **Ticket 9 (2026-12-05, f98ccf6, done after 2 review rounds):**
  - **test_curses on 3.15:** without a terminal pyJVM gives 107 ok / 5 skipped against CPython's 108/4; with `--pty` it gives 110/2 against 111/1. The only differing id is the `@cpython_only` test_disallow_instantiation (label `other`).
  - **Docs:** window and panel methods get `__qualname__` and CPython's `__doc__` from per-lane `curses/docs_31x.bin` resources (made by tools/gen_curses_docs.py).
  - **Shutdown step:** it skips endwin only when none of fds 0-2 is a tty. Round 1's `isatty(1)` lost the restore when the terminal was on fds 0/2.
  - **perf:** addch is about 9.5x CPython (still warming up), and every other ratio is 2x or less.
  - **For JVM_BACKEND.md (ticket 10):**
    - bound panel methods return the docstring on 3.13/3.14, where CPython returns None (all 12 panel methods);
    - with fd 1 a pipe and fd 0/2 a tty, exit restores the terminal and writes about 71 endwin bytes into the pipe, where CPython writes none and does not restore;
    - a method call evaluates its arguments before looking up the attribute, a core runtime trait;
    - the old non-pty parser of run_cpython_test.py takes the first status match on a line.
- **Ticket 10 (2026-12-05, a8fa59f, done):**
  - **N6c-full on tree 573f709:**
    - Linux: 476/3/3, 462/2/18, 453/2/27, strict 808 PASS.
    - Windows: 479/0/3, 464/0/18, 455/0/27.
    - compare.py `problems: 0`, methodsize 6728 with 0 over 8000.
  - **Gate failures:** two test_licenses failures (missing SPDX lines in two ticket 9 files), fixed in the same commit.
  - **Group complete.**
- **Method registration:** `PosixCursesWindow.method` binds the window class's own methods. T5 and T6 register theirs with `NativeTypes.methodVarKw(window, <their class>.class, ...)`.

## 9. Questions for the owner
- Q1. `getstr` is one unsliced library call under the lock: Ctrl-C acts only when the line ends, and other threads cannot draw meanwhile. Accept, or pay for a Java port of ncurses' line editor on the sliced `getch` (about 200 lines, hand-rolled library logic)?
- Q2. May `import _curses` set libc's `LC_CTYPE` to `C.UTF-8` when the JVM process is in the `C` locale (CPython's start-up coercion, 1.5)? The alternative is to leave the locale alone and document that non-ASCII text needs a UTF-8 `LANG`.
- Q3. `_curses.initscr()` with an unusable `TERM`: pyJVM raises `_curses.error`; CPython's process exits with ncurses' message. Accept the difference?
- Q4. `_curses._C_API` is absent (no C API). Accept as documented?
- Q5. May tickets use Ubuntu's own `/usr/bin/python3` (3.12, linked against the system ncurses 6.4) as a read-only same-library cross-check, although Python is otherwise uv-only? Without it, `sysncurses.py` (`ctypes`) is the only proof for a `library` label.
- Q6. A panel dropped without a reference stays in the stack until a collection (1.8). Accept as documented, or force a collection inside `update_panels()` (cost on every call)?
- Q7. Does the curses group start on `n6` before the sqlite3 PR to `main` is merged, or after?
- Q8. The by-hand checklist on a real terminal (ticket 8, `manual.md`) needs a person: will the owner run it before the group's PR?

**Answers (2026-12-04).**
- Q1: the owner accepts an unsliced `getstr`. Document it as a difference.
- Q2: the owner says yes, coerce `LC_CTYPE` to `C.UTF-8` only when it is C/POSIX. Document this.
- Q5: the owner allows `/usr/bin/python3` as a read-only cross-check for the same library. It is never used to install or run the project.
- Q8: the owner skips the by-hand checklist. The group PR merges on the automated pty tests, and `manual.md` stays listed as not done.
- Lead defaults, from the recommendations:
  - Q3: accept `_curses.error`.
  - Q4: accept `_C_API` absent, documented.
  - Q6: accept late panel removal, documented; no forced collection.
  - Q7: start now. The sqlite3 PR has merged to `main` (e5009bb), and `n6` is fast-forwarded to it.
- Owner rules for the curses group:
  - Merge and push `n6` after each ticket.
  - After the group, open a PR from `n6` to `main` and merge it.
