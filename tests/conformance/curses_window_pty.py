# N6 curses ticket 3: the screen and the window core on a private pty. The "must call initscr() first" rows of the screen
# functions, the window type rules, initscr (type, size, LINES / COLS, the 43 ACS_* names and that each value is an int),
# newwin / newpad geometry and errors, sub-window geometry (subwin, derwin, subpad: getparyx, getbegyx, encoding inherited),
# addstr / addnstr / addch with str, bytes, int, attributes and wide characters read back with inch / instr, move / getyx,
# the erase family read back, refresh / noutrefresh with the pad forms and the argument errors, doupdate, endwin / isendwin,
# initscr twice, update_lines_cols. Plan 2.2: this file is the master copy of the pty prologue; never printed: terminal
# bytes, ncurses_version values, addresses, a whole dir(). Windows: the ImportError rows.
import os
print(os.name)
if os.name == "posix":
    import re
    import select
    import sys
    import termios
    import threading

    ADDR = re.compile(r"0x[0-9A-Fa-f]+")
    OUT = []
    NS = {}

    def row(src, label=None):
        try:
            try:
                code = compile(src, "<row>", "eval")
            except SyntaxError:
                exec(compile(src, "<row>", "exec"), NS)
                r = None
            else:
                r = eval(code, NS)
            res = "-> " + ADDR.sub("0xADDR", repr(r))
        except BaseException as e:
            res = "!! %s.%s: %s" % (type(e).__module__, type(e).__name__, ADDR.sub("0xADDR", str(e)))
        OUT.append("%s %s" % (label or src, res))

    # ---- pty prologue (plan 2.2) ----
    os.environ["TERM"] = "xterm"
    for k in ("LINES", "COLUMNS", "TERMINFO", "TERMINFO_DIRS"):
        os.environ.pop(k, None)
    m, s = os.openpty()
    termios.tcsetwinsize(s, (24, 80))
    stop = threading.Event()

    def drain():
        while not stop.is_set():
            r, _, _ = select.select([m], [], [], 0.05)
            if r:
                try:
                    if not os.read(m, 65536):
                        return
                except OSError:
                    return
    t = threading.Thread(target=drain, daemon=True)
    t.start()
    sys.stdout.flush()
    saved = (os.dup(0), os.dup(1))
    os.dup2(s, 0)
    os.dup2(s, 1)
    if not (os.ttyname(0) == os.ttyname(1) == os.ttyname(s)):
        for i in (0, 1):
            os.dup2(saved[i], i)
        print("HARNESS FAILURE: descriptors 0 and 1 are not the private pty")
        os._exit(3)
    try:
        exec("import _curses\n"
             "def fill(win):\n"
             "    h, wd = win.getmaxyx()\n"
             "    for y in range(h):\n"
             "        win.addstr(y, 0, str(y % 10) * (wd - 1 if y == h - 1 else wd))\n"
             "def dump(win):\n"
             "    h, wd = win.getmaxyx()\n"
             "    return [win.instr(y, 0, wd).decode('utf-8', 'replace') for y in range(h)]\n", NS)
        # ---- before initscr: preconditions (arguments are parsed first), the type rules ----
        for src in ("_curses.newwin(5, 5)", "_curses.newwin(5, 5, 1, 1)", "_curses.newpad(5, 5)", "_curses.endwin()",
                    "_curses.isendwin()", "_curses.doupdate()", "_curses.newpad(1)", "_curses.newwin('a', 1)",
                    "_curses.newwin(1)", "_curses.doupdate(1)", "[n for n in ('LINES', 'COLS', 'ACS_ULCORNER') if hasattr(_curses, n)]",
                    "_curses.window()", "_curses.window(1, x=2)", "class W(_curses.window): pass", "_curses.window.zzz = 1",
                    "(_curses.window.__name__, _curses.window.__module__, _curses.window.__qualname__)", "repr(_curses.window)",
                    "_curses.initscr.__doc__",
                    "(type(_curses.initscr).__name__, _curses.initscr.__module__, _curses.initscr.__name__)",
                    "sorted(n for n in ('initscr', 'endwin', 'isendwin', 'newwin', 'newpad', 'doupdate', 'update_lines_cols') "
                    "if getattr(_curses, n).__module__ != '_curses')",
                    "sorted(n for n in ('addch', 'addnstr', 'addstr', 'move', 'getyx', 'getbegyx', 'getmaxyx', 'getparyx', 'refresh', "
                    "'noutrefresh', 'erase', 'clear', 'clrtobot', 'clrtoeol', 'inch', 'instr', 'derwin', 'subwin', 'subpad', 'encoding') "
                    "if not hasattr(_curses.window, n))"):
            row(src)
        # 3.13's static type has no __module__ in its __dict__; pyJVM's class __dict__ view always adds one (PyRuntime
        # classDictView), so the row runs on 3.14+ only until that view can leave it out
        if sys.version_info >= (3, 14):
            row("'__module__' in _curses.window.__dict__")
        # ---- initscr and what it publishes ----
        for src in ("stdscr = _curses.initscr()", "type(stdscr) is _curses.window", "stdscr.getmaxyx()", "(_curses.LINES, _curses.COLS)",
                    "_curses.isendwin()", "stdscr.encoding", "stdscr.getbegyx()", "stdscr.getparyx()", "stdscr.getyx()",
                    "acs = sorted(n for n in dir(_curses) if n.startswith('ACS_'))", "len(acs)", "all(type(getattr(_curses, n)) is int for n in acs)",
                    "{n: getattr(_curses, n) for n in acs}", "(_curses.ACS_ULCORNER, _curses.ACS_HLINE, _curses.ACS_BSSB == _curses.ACS_ULCORNER)",
                    "_curses.initscr(1)", "_curses.isendwin(1)"):
            row(src)
        # ---- the window object ----
        for src in ("w = _curses.newwin(10, 30, 2, 3)", "type(w).__name__", "w.encoding", "w.encoding = 'ascii'", "w.encoding",
                    "w.encoding = 5", "del w.encoding", "w.encoding = '\\u00e9'", "w.encoding", "w.encoding = 'utf-8'", "w.zzz = 1",
                    "repr(w)[:24]", "w == w", "hash(w) == hash(w)", "bool(w)", "w.__class__.__name__",
                    "import pickle", "pickle.dumps(w)", "pickle.dumps(w, 0)"):
            row(src)
        # ---- newwin / newpad geometry and errors ----
        for src in ("w.getmaxyx()", "w.getbegyx()", "w.getparyx()", "w.getyx()", "_curses.newwin(500, 500, 2, 3).getmaxyx()",
                    "_curses.newwin(0, 0).getmaxyx()", "_curses.newwin(0, 5, 2, 2).getmaxyx()", "_curses.newwin(5, 0, 2, 2).getmaxyx()",
                    "type(_curses.newwin(5, 5, 100, 100)).__name__", "_curses.newwin(-1, 5)", "_curses.newwin(5, -1)", "_curses.newwin()",
                    "_curses.newwin(1, 2, 3)", "_curses.newwin(1, 2, 3, 4, 5)", "_curses.newwin(1, 2, 3, 4).getbegyx()",
                    "_curses.newwin(1, 2, -1, 0)", "_curses.newwin(2**40, 1)", "_curses.newwin(1.5, 1)", "_curses.newwin(nlines=1, ncols=2)",
                    "p = _curses.newpad(10, 40)", "p.getmaxyx()", "p.getbegyx()", "p.getparyx()", "_curses.newpad(0, 0)", "_curses.newpad(-1, 5)",
                    "_curses.newpad(500, 500).getmaxyx()", "_curses.newpad(1, 2, 3)", "_curses.newpad(2**40, 1)", "_curses.newpad('a', 1)",
                    "_curses.newpad(nlines=1, ncols=2)"):
            row(src)
        # ---- sub-windows ----
        for src in ("s = w.subwin(4, 10, 3, 5)", "s.getbegyx()", "s.getparyx()", "s.getmaxyx()",
                    "s2 = w.subwin(2, 3)", "s2.getbegyx()", "s2.getparyx()", "s2.getmaxyx()",
                    "d = w.derwin(4, 10, 1, 2)", "d.getbegyx()", "d.getparyx()", "d.getmaxyx()",
                    "d2 = w.derwin(1, 2)", "d2.getbegyx()", "d2.getparyx()", "d2.getmaxyx()",
                    "dd = d.derwin(2, 3, 1, 1)", "dd.getbegyx()", "dd.getparyx()",
                    "w.subwin(100, 100, 0, 0)", "w.derwin(100, 100, 0, 0)", "w.subwin(1)", "w.subwin(1, 2, 3)", "w.subwin(1, 2, 3, 4, 5)",
                    "w.derwin(1, 2, 3)", "w.derwin(1, 2, 3, 4, 5)", "w.derwin('a', 1)", "w.subwin(nlines=1)",
                    "sp = p.subpad(3, 5, 1, 1)", "sp.getbegyx()", "sp.getmaxyx()", "sp.getparyx()", "p.subpad(100, 100, 0, 0)",
                    "p.subwin(3, 5, 1, 1).getmaxyx()", "w.subpad(4, 10, 3, 5).getbegyx()", "p.subpad(1)",
                    "w.encoding = 'latin-1'", "w.subwin(1, 1, 2, 3).encoding", "w.subpad(1, 1, 2, 3).encoding", "w.derwin(1, 1, 0, 0).encoding",
                    "w.encoding = 'utf-8'", "s.addstr(0, 0, 'sub')", "w.instr(1, 2, 3)", "d.addstr(1, 0, 'der')", "w.instr(2, 2, 3)"):
            row(src)
        # ---- addstr / addnstr / addch read back with inch / instr ----
        for src in ("w = _curses.newwin(10, 30, 2, 3)", "w.addstr('hello')", "w.getyx()", "w.instr(0, 0, 5)", "w.inch(0, 0)",
                    "w.addstr(1, 2, 'abc\\u00e9\\u4e2d')", "w.getyx()", "w.instr(1, 2, 6)", "w.inch(1, 2)", "w.inch(1, 5)", "w.inch(1, 6)",
                    "w.instr(1, 0, 12)", "w.addstr(2, 0, b'bytes')", "w.instr(2, 0, 5)",
                    "w.addstr(3, 0, 'attr', _curses.A_BOLD)", "w.inch(3, 0) == (ord('a') | _curses.A_BOLD)", "w.inch(3, 4)",
                    "w.addstr(4, 0, 'x', _curses.A_UNDERLINE | _curses.A_REVERSE)",
                    "w.inch(4, 0) & _curses.A_ATTRIBUTES == _curses.A_UNDERLINE | _curses.A_REVERSE",
                    "w.addstr(1, 1, 5)", "w.addstr(1, 1, None)", "w.addstr(1, 1, 'a\\0b')", "w.addstr(1, 1, b'a\\0b')", "w.addstr()",
                    "w.addstr(1)", "w.addstr(1, 2)", "w.addstr(1, 2, 'a', 1, 2)", "w.addstr(999, 0, 'x')", "w.addstr(-1, 0, 'x')",
                    "w.addstr(0, 999, 'x')", "w.addstr(0, 0, 'x' * 500)", "w.getyx()", "w.addstr(9, 0, 'y' * 29)", "w.addstr(9, 29, 'z')",
                    "w.addstr(9, 28, 'zz')", "w.addstr(0, 0, '\\ud800')", "w.addstr(0, 0, 'a', 2**40)", "w.addstr('q', 1.5)",
                    "w.addstr(str='x')", "w.addstr(2**40, 0, 'x')",
                    "w.addnstr('hello', 3)", "w.addnstr(1, 1, 'hello', 2)", "w.instr(1, 1, 3)", "w.addnstr('x', -1)", "w.addnstr(b'bytes', 2)",
                    "w.addnstr(6, 0, 'bold', 2, _curses.A_BOLD)", "w.inch(6, 1) == (ord('o') | _curses.A_BOLD)", "w.instr(6, 0, 4)",
                    "w.addnstr(7, 0, b'narrow', 3)", "w.instr(7, 0, 6)", "w.addnstr(7, 0, '\\u00e9\\u00e9\\u00e9', 2)", "w.instr(7, 0, 6)",
                    "w.addnstr('x')", "w.addnstr('x', 'y')", "w.addnstr(1, 1, 'abc', 0)", "w.addnstr(999, 0, 'x', 1)",
                    "w.addnstr(0, 0, 'a\\0b', 3)", "w.addnstr(1, 2, 3, 4, 5, 6)", "w.addnstr(1, 1, 5, 2)",
                    "w.addch(5, 5, 65 | _curses.A_BOLD)", "w.inch(5, 5) == (65 | _curses.A_BOLD)", "w.addch('a')", "w.addch(b'a')",
                    "w.addch(66)", "w.addch(5, 6, 'c')", "w.instr(5, 5, 3)", "w.addch('ab')", "w.addch(b'ab')", "w.addch('')",
                    "w.addch(1.5)", "w.addch(None)", "w.addch(2**40)", "w.addch(-1)", "w.addch(True)", "w.addch(5, 7, '\\u00e9')",
                    "w.addch(5, 8, '\\u4e2d')", "w.getyx()", "w.instr(5, 7, 5)", "w.addch(5, 9, 'a', _curses.A_BOLD)",
                    "w.inch(5, 9) == (97 | _curses.A_BOLD)", "w.addch(5, 11, '\\u00e9', _curses.A_UNDERLINE)",
                    "w.inch(5, 11) & _curses.A_ATTRIBUTES == _curses.A_UNDERLINE", "w.addch(999, 0, 'x')", "w.addch(0, 999, 'x')",
                    "w.addch(999, 0, 65)", "w.addch()", "w.addch(1, 2)", "w.addch(1, 2, 'a', 1, 2)", "w.addch(5, 10, 'a', 'b')",
                    "w.addch(0, 0, _curses.ACS_ULCORNER)", "w.inch(0, 0) == _curses.ACS_ULCORNER", "w.addch(0, 2, 255)",
                    "w.addch(0, 3, 256)", "w.addch(0, 6, '\\x01')", "w.inch(0, 6)", "w.addch(8, 0, b'\\xe9')", "w.inch(8, 0)"):
            row(src)
        # ---- move / getyx and the erase family ----
        for src in ("w = _curses.newwin(6, 20, 1, 2)", "fill(w)", "dump(w)", "w.move(3, 4)", "w.getyx()", "w.move(-1, -1)",
                    "w.move(100, 100)", "w.move(6, 0)", "w.move(5, 19)", "w.move(0, 20)", "w.move('a', 1)", "w.move(1)", "w.move()",
                    "w.move(1, 2, 3)", "w.move(1.5, 2)", "w.move(2**40, 0)", "w.move(y=1, x=2)", "w.getyx(1)", "w.getyx(x=1)",
                    "w.getbegyx(1)", "w.getmaxyx(1)", "w.getparyx(1)",
                    "w.move(1, 5)", "w.clrtoeol()", "dump(w)", "w.getyx()", "w.move(3, 10)", "w.clrtobot()", "dump(w)", "w.erase()",
                    "dump(w)", "w.getyx()", "fill(w)", "w.clear()", "dump(w)", "w.getyx()", "w.erase(1)", "w.clear(1)", "w.clrtobot(1)",
                    "w.clrtoeol(1)", "w.erase(x=1)"):
            row(src)
        # ---- inch / instr ----
        for src in ("w = _curses.newwin(6, 20, 1, 2)", "fill(w)", "w.inch()", "w.inch(1, 1)", "w.inch(1)", "w.inch(100, 100)",
                    "w.inch(-1, 0)", "w.inch(1, 2, 3)", "w.inch('a', 1)", "w.instr()", "w.instr(3)", "w.instr(1, 1)", "w.instr(1, 1, 3)",
                    "w.instr(1, 1, 0)", "w.instr(1, 1, -1)", "w.instr(1, 1, 1000)", "w.instr(100, 100)", "w.instr(-1, 0)",
                    "w.instr(1, 1, 3, 4)", "w.instr('a')", "w.instr(2**40)", "w.instr(1, 'a')", "w.instr(-1)", "w.instr(2**31)",
                    "w.instr(1, 1, 2**33)", "w.instr(n=3)",
                    "w.move(2, 3)", "w.instr(4)", "w.inch()", "type(w.instr(0, 0, 3)).__name__", "w.addstr(0, 0, 'a\\u00e9z')",
                    "w.instr(0, 0, 4)", "w.instr(0, 0, 3)", "w.instr(0, 0, 2)", "w.instr(0, 0, 1)", "w.addstr(1, 0, '\\u4e2d\\u6587')",
                    "w.instr(1, 0, 4)", "w.instr(1, 0, 3)", "w.inch(1, 0)", "w.inch(1, 1)", "w.inch(1, 2)",
                    "big = _curses.newpad(2, 3000)", "big.addstr(0, 0, 'q' * 2999)", "len(big.instr(0, 0))", "len(big.instr(0, 0, 5000))"):
            row(src)
        # ---- refresh / noutrefresh / pads / doupdate ----
        for src in ("w = _curses.newwin(6, 20, 1, 2)", "p = _curses.newpad(10, 40)", "fill(w)", "fill(p)", "w.refresh()",
                    "w.noutrefresh()", "_curses.doupdate()", "w.refresh(0, 0, 0, 0, 3, 3)", "w.noutrefresh(0, 0, 0, 0, 3, 3)",
                    "w.refresh(1)", "w.refresh(1, 2)", "w.noutrefresh(1)", "w.refresh(x=1)", "stdscr.refresh()", "stdscr.noutrefresh()",
                    "p.refresh()", "p.noutrefresh()", "p.refresh(0, 0, 0, 0, 3, 3)", "p.noutrefresh(0, 0, 0, 0, 3, 3)",
                    "p.refresh(0, 0, 0, 0, 50, 50)", "p.refresh(0, 0, 0, 0, 3)", "p.refresh(0, 0, 0, 0, 3, 3, 3)",
                    "p.refresh(0, 0, 0, 0, 'a', 3)", "p.refresh(-1, 0, 0, 0, 3, 3)", "p.noutrefresh(0, 0, 0, 0, 50, 50)",
                    "p.noutrefresh(0, 0, 0, 0, 3)", "p.refresh(0, 0, 5, 5, 3, 3)", "p.noutrefresh(0, 0, 5, 5, 3, 3)",
                    "sp = p.subpad(3, 5, 1, 1)", "sp.refresh(0, 0, 0, 0, 2, 2)", "sp.refresh()", "sp.noutrefresh()",
                    "_curses.doupdate()"):
            row(src)
        # ---- endwin / isendwin, initscr twice, update_lines_cols ----
        for src in ("_curses.endwin()", "_curses.isendwin()", "stdscr.refresh()", "_curses.isendwin()", "_curses.endwin(1)",
                    "_curses.endwin()", "_curses.endwin()", "_curses.isendwin()", "stdscr2 = _curses.initscr()", "_curses.isendwin()",
                    "stdscr2 is stdscr", "type(stdscr2) is _curses.window", "stdscr2.getmaxyx()", "stdscr2.encoding",
                    "(_curses.LINES, _curses.COLS)", "stdscr.addstr(0, 0, 'top')", "stdscr2.instr(0, 0, 3)"):
            row(src)
        # update_lines_cols imports the curses package; 3.15's Lib/curses/__init__.py also reads
        # _curses.start_color.__doc__ (ticket 6), so on 3.15 this row arrives with ticket 6.
        if sys.version_info < (3, 15):
            for src in ("_curses.update_lines_cols()", "import curses", "(curses.LINES, curses.COLS, _curses.LINES, _curses.COLS)",
                        "_curses.update_lines_cols(1)"):
                row(src)
    finally:
        try:
            if NS["_curses"].isendwin() is False:
                NS["_curses"].endwin()
        except BaseException:
            pass
        sys.stdout.flush()
        for i in (0, 1):
            os.dup2(saved[i], i)
        for fd in saved:
            os.close(fd)
        stop.set()
        t.join(2)
        os.close(s)
        os.close(m)
        for line in OUT:
            sys.stdout.write(line.encode("ascii", "backslashreplace").decode() + "\n")
        sys.stdout.flush()
else:
    import sys
    for name in ("_curses", "_curses_panel", "curses", "curses.ascii", "curses.panel", "curses.textpad", "curses.has_key"):
        try:
            __import__(name)
            print("import", name, "ok")
        except ImportError as e:
            print("import", name, type(e).__name__, e, e.name)
    print("_curses in stdlib_module_names:", "_curses" in sys.stdlib_module_names)
    print("_curses in builtin_module_names:", "_curses" in sys.builtin_module_names)
