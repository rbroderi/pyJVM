# N6 `_curses` ticket 1: spike under the JVM (2026-12-04)

Slot B (Windows worktree `E:\pyjvm-work\wt-n5-B`, WSL clone `~/pyjvm-n5-B`), branch `n6` at `9346899` (the slot was refreshed from `6c6a161` first), Linux 3.15 lane, Ubuntu 24.04, system ncurses 6.4.20240113. All files below are in `E:\pyjvm-work\n6\curses\t1\` (logs in `logs\`). Nothing was committed; `t1.patch` is the throwaway diff (`PosixCursesX.java`, one `ImportSupport` case, `AtexitModule.atShutdownLate`).

## Method

- `PosixCursesX.java` is a throwaway module `_cursesx`: a generic FFM toolbox driven from Python (`dl`, `sym`, `call(name, "ret|args[|firstVariadic]", ...)`, `alloc`, `peek`, `poke`, `cstr`) plus the code under test (`getch` = the slice loop of plan 1.7 with the EOF rule, `late_endwin` = the late shutdown step, a sealed `window` class, a `curses.ncurses_version` structseq, `publish`, `bench_loop`). The experiments are Python scripts `spike_a.py` to `spike_i.py`.
- `jrun.py` compiles a script with the slot's compiler and `exec`s the JVM (same pid, so a signal to the child reaches the JVM). `common.sh` has `jpty` (a `tools/pty_run.py` run under a run-lock slot, with a timeout); `batch_*.sh` run each group under `setsid -w timeout ... < /dev/null`. `drv_f.py` is a copy of the `pty_run` safety rules that also reads the pty's termios through the master after the child exits.
- Every JVM run took a run-lock slot and had a timeout. No signal went anywhere but the child's own pid or the JVM's own pid. One run (`e-thread_blocking`, first version, a bug in my test: the key was fed by the thread that was blocked on the lock) ran to its 120 s limit and was killed by `pty_run`; no stray process was left.

## Answers

### a. FFM lookups, data symbols, variadic, `setcchar`, `MEVENT` (`logs/a1.log`)

- `SymbolLookup.libraryLookup("libncursesw.so.6" | "libtinfo.so.6" | "libpanelw.so.6", Arena.global())` all load. `dlsym` through one handle also finds the symbols of the libraries it depends on: `curses_version`, `setupterm`, `tigetstr`, `tparm` resolve through all three handles; `waddwstr` and `wgetdelay` through ncursesw and panelw; `update_panels` and `new_panel` only through panelw. Searching ncursesw first and then tinfo, as plan 1.2 says, finds everything.
- Data symbols: `LINES COLS TABSIZE stdscr acs_map ttytype cur_term newscr curscr` resolve through tinfo (and through ncursesw); `COLORS COLOR_PAIRS ESCDELAY` only through ncursesw. After `initscr`: `LINES, COLS, TABSIZE = 24, 80, 8`; the `stdscr` variable equals the pointer `initscr` returned; `newscr` and `curscr` are non-NULL; `acs_map['l'] == 4194412`; `ESCDELAY == 1000`; after `start_color` `COLORS == 8`, `COLOR_PAIRS == 64`. `getsyx` and `setsyx` are absent (macros), `getmaxy`/`getcurx`/`getcury` exist as functions.
- `curses_version()` is `ncurses 6.4.20240113`.
- `tparm` declared with `Linker.Option.firstVariadicArg(1)` and nine `long`s: `tparm(cup, 3, 5, 0...) == b'\x1b[4;6H'`.
- `tigetstr("cup")` returns the string; a non-string capability (`colors`) and an unknown name both return the address `-1`; an absent string capability (`pln`) returns NULL. `tigetnum("colors") == 8`, `tigetflag("am") == 1`, `setupterm("xterm", 1, &err)` gives `0` and `err == 1`.
- `setcchar` works before and after `initscr`, for one and for five characters: it writes at most the 28 bytes (the last non-zero byte is 24, `ext_color`), the 16 guard bytes after the buffer are intact, the colour pair lands in the attr bits. A 36-byte buffer with guards around `getmouse` after `mousemask` + `ungetmouse`: 20 bytes written, guard intact, fields round trip (`id,x,y,z,bstate`); a second `getmouse` gives `ERR`.

### b. U2: locale and wide text (`logs/b-*.log`, `b2-*.log`)

- The JVM process is already in the environment's locale: with `LANG=C.UTF-8` `setlocale(LC_CTYPE, NULL)` is `C.UTF-8` and `nl_langinfo(CODESET)` is `UTF-8` before anything of ours runs, so the launcher calls `setlocale(LC_ALL, "")`. With `LANG` unset, `LANG=POSIX` or `LC_ALL=C` it is `C` and the codeset `ANSI_X3.4-1968`.
- Wide output: `mvwaddwstr` of `a`, e-acute, a CJK character, `z`: in `C.UTF-8` the cursor ends at column 7, `mvwinnstr` gives `a\xc3\xa9\xe4\xb8\xadz`, the terminal received the UTF-8 bytes. In the `C` locale (LANG unset, or `LC_ALL=C`) the non-ASCII characters are dropped: the cursor ends at column 6, `mvwinnstr` gives `az`, no UTF-8 bytes reach the terminal, and the call still returns 0.
- With the plan-1.5 step (`setlocale(LC_CTYPE, "C.UTF-8")` when the locale is `C` or `POSIX`, `LC_ALL` unset): LANG unset and `LANG=POSIX` both give the UTF-8 result (`b2-langunset-coerce`, `b2-langposix-coerce`), `LANG=C.UTF-8` needs nothing (`b-langutf8-coerce`). With `LC_ALL=C` the plan's rule does not coerce (the non-ASCII text is dropped, as in CPython); forcing `setlocale(LC_CTYPE, "C.UTF-8")` over it also works (`b2-lcallC-force`), for information only. Plan 1.5 holds as written.
- Harness trap: the lane interpreter (3.15) itself coerces by exporting `LC_CTYPE=C.UTF-8` (PEP 538) when `LANG` is unset. A pytest that starts the JVM from Python with `LANG` unset therefore hands the JVM an already-coerced environment; a test of the `C` branch must set `PYTHONCOERCECLOCALE=0` (my first run, `b-langunset-*`, showed this and was redone as `b2-*`).

### c. The pty prologue under pyJVM (`logs/c1..c3.out`, `cpipe.out`)

`spike_c.py` (the `probe_util.begin()` / `end()` prologue, JVM stdout a file or a pipe, stdin `/dev/null`, own session, no controlling terminal): `os.dup2` onto 0 and 1, `ttyname(0) == ttyname(1)`, FFM `setupterm` / `initscr` / `mvwaddwstr` / `wrefresh` / `endwin`, descriptors restored. A `print` made while curses was active went to the pty (drained), the lines before and after reached the pipe complete and in order. Four runs (file three times, a real pipe once) are byte-identical. No stop.

### d. U3: signal dispositions (`logs/d-*.log`, read with `showd.py`)

- The JVM's HotSpot installs one handler (`SA_SIGINFO|SA_RESTART|SA_ONSTACK`) for `HUP INT QUIT TERM`; `TSTP` and `WINCH` are at their default before `initscr`, with and without `import signal`.
- `initscr` replaces `TSTP` and `WINCH` only (its own handlers); the four HotSpot signals keep the HotSpot handler. `endwin` restores nothing (the handlers stay).
- After `signal.signal(SIGWINCH, h)` before `initscr`, `WINCH` is the JVM's `sun.misc.Signal` hook and `initscr` leaves it alone (ncurses takes it only from the default); a self-sent `SIGWINCH` then runs `h`. After `initscr`, `signal.signal(SIGWINCH, h)` replaces ncurses's handler and `h` runs. As in CPython.
- `SIGWINCH` is always at its default at start-up, ncurses never replaces a HotSpot handler. No stop.

### e. The slice loop (`logs/e-*.log`, `e2-*.log`, read with `showe.py`)

- **Ctrl-C.** With `signal.signal(SIGINT, signal.default_int_handler)` called, an external `SIGINT` (pty_run, the child's pid) gives `KeyboardInterrupt` in the blocked `getch` within 0.08 s (upper bound), wgetch ran 67 slices. **Without any `signal.signal(SIGINT, ...)` the JVM simply exits with status 130:** `SignalModule` hooks the OS signal only inside `signal.signal`, although `signal.getsignal(SIGINT)` already reports `default_int_handler`. That is a pre-existing pyJVM gap, not a curses one (see "Design changes"). A self-sent `os.kill(getpid(), SIGINT)` gave `KeyboardInterrupt` in 16 ms, but pyJVM's `os.kill` to its own pid is an in-process emulation (`PosixOsProc` kill, `SignalModule.kill`): no OS signal.
- **End of file.** After the pty master was closed, `getch` with no timeout returned -1 in 8 ms the first time and 0 ms the second, 2 `wgetch` calls each, process CPU 8 ms: no spin. After EOF with `wtimeout(300)` it also returns at once.
- **Resize.** `tcsetwinsize(slave, (30, 100))` + a real `SIGWINCH` to the JVM's own pid (libc `kill` through FFM) gives `KEY_RESIZE` (410) in 1 to 2 ms, `LINES, COLS` become `30, 100`, with and without `import signal`. A first version that used `os.kill` got no `KEY_RESIZE` for the reason above (the 2 s timeout ran out and returned -1).
- **Second thread.** While the main thread waits in the sliced `getch` (no key for 2.5 s), a second thread's draw calls (`mvwaddwstr`, `wnoutrefresh`, `doupdate` under the same lock) took 16, 44 and 2 ms. With one blocking `wgetch` under the lock, the first draw took 2.01 s (until the key arrived). So slicing works and a draw is at most about one 50 ms slice late.

### f. Exit (`logs/f-*.log`, `drv_f.py`; the pty's termios was read through the master before and after)

- Without the late step the terminal is left with `ICANON` and `ECHO` off (cbreak + noecho) in all five scenarios. With the late step registered the whole termios state (iflag, oflag, cflag, lflag, cc) is identical to the start in: an uncaught exception after `initscr` (exit 1, the traceback prints while curses is still active, then the atexit callback, then the late step); `sys.exit(5)` in the main thread; `sys.exit(3)` in another thread (it only ends that thread, `getch` times out, the process ends normally and the step runs); `SIGTERM` to the child (exit 143, HotSpot's hook runs the shutdown); `SIGTERM` with a Python handler that calls `sys.exit(7)` (exit 7); and a daemon thread holding the curses lock while main exits (`tryLock(500 ms)` fails, `endwin` still runs, terminal restored, no crash).
- Order seen on the pty: `atexit callback ran`, then `late step: endwin -> 0 lock=true|false`.
- **Where the late registry goes:** `AtexitModule.shutdown()` (called from `orderedShutdown()`, which both JVM hooks, `pyjvm-atexit` and `pyjvm-flush-std` of `IoStd`, call under `synchronized`). In the spike, `shutdown()` runs `runExitFuncs()`, then the late steps, then `IoStd.flushAtExit()` and the stream flush in the `finally`. Steps are copied and cleared under their own lock, so the second hook runs none. `atShutdownLate` installs the `pyjvm-atexit` hook if `atexit.register` never did (`hookInstalled`). That is the diff in `t1.patch`.

### g. `initscr` with an unusable `TERM` (`logs/g-*.log`)

- `initscr` directly with `TERM=no-such-term` (or `TERM` unset): ncurses prints `Error opening terminal: no-such-term.` (`unknown` when unset) and the process ends with status 1, no Python traceback, no `hs_err*`.
- The pre-check of plan 1.6 prevents it: `setupterm(getenv("TERM") or "unknown", 1, &err)` returns `-1` with `err == 0` for both, so the Java code raises and never calls `initscr`. With `TERM=xterm` it returns 0 and `initscr` works.

### h. Module dict, sealed class, structseq (`logs/h.out`)

- `_cursesx.__dict__.items()` works (a `dict`); a name put by Java into `m.attrs` after creation (`publish`: `LINES`, `COLS`, `ACS_ULCORNER`) is visible as an attribute, in `__dict__`, in a later `from _cursesx import *` and to the loop of `Lib/curses/__init__.py` (it picks up `ACS_*`, `LINES`, `COLS`). Before the publication the loop finds nothing.
- Sealed class: `window()` is `TypeError: cannot create '_cursesx.window' instances`; subclassing: `type '_cursesx.window' is not an acceptable base type`; `X.window.zzz = 1`: `cannot set 'zzz' attribute of immutable type '_cursesx.window'`; an instance: `'_cursesx.window' object has no attribute 'zzz' and no __dict__ for setting new attributes`; `repr` is `<_cursesx.window object at 0x...>`; `'__module__' in window.__dict__` is true; copy and pickle raise `cannot pickle '_cursesx.window' object`. Differences from CPython seen: `w.__dict__` says `'window' object has no attribute '__dict__'` (no module prefix), and `type(window.addch).__name__` is `function` (CPython: `method_descriptor`).
- `PosixStructSeq.define("curses", "ncurses_version", ...)`: `type(v).__module__ == 'curses'`, `repr(v) == 'curses.ncurses_version(major=6, minor=4, patch=20240113)'`, a tuple subclass, constructible from a 3-sequence, `n_fields == 3`.

### i. Cost (`logs/i2-jvm.log`, `i2-ref313/314/315.out`)

100,000 `addch(y, x, ch)` plus one `noutrefresh()` per 1,000 on a 24x80 pty, three repetitions each:
- CPython 3.13 / 3.14 / 3.15: 132 / 133 / 136 ns per call (13.2 / 13.3 / 13.6 ms).
- pyJVM, a window method of the sealed native class (`NativeTypes.method`, static final `MethodHandle`s, `ReentrantLock` per call): 2494, 1312, 642 ns per call (249, 131, 64 ms); warm about 640 ns, about 5 times CPython, JIT warm-up in the first two repetitions.
- The same calls in a Java loop (lock + `invokeExact`, no Python dispatch): 116, 56, 33 ns per call, so the native downcall plus lock is about 35 to 55 ns; the rest is pyJVM's Python-to-native method dispatch, as for any native method.
- The generic `X.call` toolbox path (string-keyed handle, boxed arguments) costs 1.7 to 2.2 us per call; the planned code (static final handles per method) must not use that style.
- Conclusion: a screen update costs at most a few milliseconds more than CPython; not a blocker.

## Stop conditions

None fired. (a) all data symbols are readable; (b) wide text works in every UTF-8 setting and in the C locale after the plan's coercion; (c) the prologue works; (d) ncurses takes only `TSTP` and `WINCH`, `WINCH` starts at its default; (e) Ctrl-C is delivered once the program installs a SIGINT handler (see below), end of file does not spin; (g) the pre-check prevents the exit.

## Design changes and notes for later tickets

1. **Ctrl-C without `signal.signal(SIGINT, ...)`** ends the JVM (status 130) instead of raising `KeyboardInterrupt`. Plan 1.7 and ticket 8 assume `KeyboardInterrupt` from the slice loop's `dispatchPending()`. That holds when the program has called `signal.signal(SIGINT, ...)` (CPython always has `default_int_handler` installed, pyJVM does not hook the OS signal until then). Options for the planner: (a) tests call `signal.signal(SIGINT, signal.default_int_handler)` first and the difference is documented; (b) a core change so `_signal` hooks `SIGINT` at import (not a curses ticket). With the late step the terminal is restored either way (not run for SIGINT; the HotSpot path is the same as for `SIGTERM`).
2. **`os.kill(os.getpid(), sig)` does not send an OS signal in pyJVM.** Tests that need ncurses to see `SIGWINCH` must send it from outside (`pty_run --signal WINCH@s`, or `os.kill(child.pid, ...)`), or use libc `kill` through FFM in a spike. Conformance cases cannot test `KEY_RESIZE` through `os.kill`.
3. Late registry: as in f above (`AtexitModule.shutdown`, between `runExitFuncs()` and `IoStd.flushAtExit()`); the step must tolerate the lock being held (`tryLock(500 ms)`, then `endwin` anyway), and runs once.
4. `libtinfo.so.6` need not be loaded separately for symbol lookup (a dependency of ncursesw, found through its handle); loading it is harmless and keeps the trace's `tinfo=yes`.
5. The slice loop: a draw from another thread is up to about one slice (50 ms) late; `wgetdelay`, `wtimeout`, `poll` all work as in plan 1.7, EOF: two `wgetch` calls then `-1`.
6. pytest cases of the C-locale branch must run with `PYTHONCOERCECLOCALE=0` for the harness Python (it exports `LC_CTYPE=C.UTF-8` itself when `LANG` is unset).
7. `NativeTypes` differences from CPython, below the plan's attention but real: `w.__dict__` text without the module name, `window.addch` is a `function` not a `method_descriptor`.

## Not verified

- Only Linux 3.15 under pyJVM; the 3.13 and 3.14 lanes and Windows were not run (nothing of `_cursesx` was loaded on Windows; the `ImportSupport` edit is gone).
- `SIGINT` as an exit path with the late step; `SIGHUP`; `kill -9`; `os._exit` / `Runtime.halt` paths (`SignalModule.defaultAction` halts for a default-disposition signal that was hooked and reset); the real-terminal behaviour (resize by a window manager, Ctrl-Z, the mouse).
- Only `xterm`; only ncurses 6.4; narrow `LANG=C.UTF-8`/`C`/`POSIX` and not other UTF-8 locales.
- `resize` was exercised through a prologue pty the script itself sized, not through the runner's pty.
- Cost measured once per interpreter on a busy host (run lock slots allow three concurrent JVM runs).
- No `hs_err*` file appeared in the tree, the WSL clone or the scratch folder.
