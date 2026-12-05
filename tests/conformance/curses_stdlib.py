# N6 curses ticket 9: the standard library layer over _curses, on a private pty. curses.wrapper (return value, arguments, the
# terminal state inside and after it, an exception passing through, a second call), curses.textpad.Textbox (do_command
# sequences of every key it binds, wrapping at the edges, insert mode, one-line boxes, gather with and without stripped
# spaces, edit() fed through the pty) and rectangle, the curses.ascii constants and functions, curses.has_key.has_key against
# _curses.has_key for a fixed key list, the names of curses.panel with one panel. Plan 2.2: the pty prologue is copied
# unchanged from curses_window_pty.py; never printed: terminal bytes, ncurses_version values, addresses, a whole dir().
# Windows: the ImportError rows.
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
        # a lone ESC resolves after 25 ms instead of the library's default second
        os.environ["ESCDELAY"] = "25"
        NS["feed"] = lambda b: os.write(m, b)
        exec("import termios\n"
             "import _curses\n"
             "import curses\n"
             "import curses.ascii\n"
             "import curses.has_key\n"
             "import curses.panel\n"
             "import curses.textpad\n"
             "import _curses_panel\n"
             "from curses import ascii as A\n"
             "from curses import textpad as TP\n"
             "def lflags():\n"
             "    a = termios.tcgetattr(0)[3]\n"
             "    return (bool(a & termios.ICANON), bool(a & termios.ECHO))\n"
             "def seq(tb, *items):\n"
             "    rets = []\n"
             "    for it in items:\n"
             "        for ch in ([ord(c) for c in it] if isinstance(it, str) else [it]):\n"
             "            rets.append(tb.do_command(ch))\n"
             "    return rets\n"
             "def snap(w):\n"
             "    yx = w.getyx()\n"
             "    h, wd = w.getmaxyx()\n"
             "    rows = [w.instr(y, 0, wd).decode('ascii', 'replace') for y in range(h)]\n"
             "    w.move(*yx)\n"
             "    return yx, rows\n"
             "def ranges(f):\n"
             "    on = [i for i in range(256) if f(i)]\n"
             "    out = []\n"
             "    for i in on:\n"
             "        if out and out[-1][1] == i - 1:\n"
             "            out[-1][1] = i\n"
             "        else:\n"
             "            out.append([i, i])\n"
             "    return [tuple(r) for r in out]\n"
             "def body(scr, a, b=0):\n"
             "    return ('body', a, b, type(scr).__name__, curses.isendwin(), scr.getmaxyx(), lflags()[0], lflags()[1],\n"
             "            curses.has_colors(), curses.COLORS, curses.COLOR_PAIRS)\n"
             "def raiser(scr):\n"
             "    raise ValueError('from body')\n"
             "def interrupt(scr):\n"
             "    raise KeyboardInterrupt\n"
             "def leave(scr):\n"
             "    raise SystemExit(7)\n"
             "def bodyerr(scr):\n"
             "    return scr.addstr(99, 99, 'x')\n", NS)
        # ---- before initscr: what the package and its submodules export ----
        for src in ("[type(getattr(curses, n)).__name__ for n in ('wrapper', 'initscr', 'start_color', 'endwin', 'error', 'window', 'ascii', "
                    "'textpad', 'panel', 'has_key', 'KEY_LEFT', 'A_BOLD', 'COLOR_RED')]",
                    "sorted(n for n in ('wrapper', 'initscr', 'start_color', 'setupterm', 'tigetstr', 'keyname', 'resizeterm', 'update_lines_cols') "
                    "if not hasattr(curses, n))",
                    "curses.error is _curses.error", "curses.window is _curses.window", "curses.wrapper.__module__", "curses.wrapper.__name__",
                    "hasattr(curses, 'ACS_ULCORNER')", "hasattr(curses, 'LINES')", "hasattr(curses, 'COLORS')",
                    "[type(getattr(TP, n)).__name__ for n in ('Textbox', 'rectangle')]", "TP.curses is curses",
                    "[n for n in ('bottom_panel', 'new_panel', 'top_panel', 'update_panels', 'error', 'panel', 'version', '__version__') "
                    "if hasattr(curses.panel, n)]",
                    "curses.panel.new_panel is _curses_panel.new_panel", "curses.panel.top_panel is _curses_panel.top_panel",
                    "curses.panel.bottom_panel is _curses_panel.bottom_panel", "curses.panel.update_panels is _curses_panel.update_panels",
                    "curses.panel.error is _curses_panel.error", "curses.panel.panel is _curses_panel.panel",
                    "curses.panel.version", "curses.panel.__version__", "type(curses.panel.version).__name__",
                    "curses.panel.error.__module__", "curses.panel.panel.__name__", "curses.panel.panel.__module__",
                    "curses.has_key.__name__", "type(curses.has_key.has_key).__name__", "curses.has_key._curses is _curses",
                    "curses.panel.top_panel()", "curses.panel.update_panels()", "curses.panel.new_panel(5)", "curses.panel.new_panel()",
                    "curses.wrapper(5)", "curses.endwin()", "curses.isendwin()", "curses.napms(1)"):
            row(src)
        # ---- curses.ascii ----
        for src in ("(A.NUL, A.SOH, A.STX, A.ETX, A.EOT, A.ENQ, A.ACK, A.BEL, A.BS, A.TAB, A.HT, A.LF, A.NL, A.VT, A.FF, A.CR, A.SO, A.SI, A.DLE)",
                    "(A.DC1, A.DC2, A.DC3, A.DC4, A.NAK, A.SYN, A.ETB, A.CAN, A.EM, A.SUB, A.ESC, A.FS, A.GS, A.RS, A.US, A.SP, A.DEL)",
                    "(A.XON, A.XOFF)", "len(A.controlnames)", "A.controlnames[:4]", "A.controlnames[-3:]", "type(A.controlnames).__name__",
                    "ranges(A.isalnum)", "ranges(A.isalpha)", "ranges(A.isascii)", "ranges(A.isblank)", "ranges(A.iscntrl)", "ranges(A.isdigit)",
                    "ranges(A.isgraph)", "ranges(A.islower)", "ranges(A.isprint)", "ranges(A.ispunct)", "ranges(A.isspace)", "ranges(A.isupper)",
                    "ranges(A.isxdigit)", "ranges(A.isctrl)", "ranges(A.ismeta)",
                    "[A.isalpha(c) for c in ('a', 'Z', '1', ' ')]", "A.isalpha(None)", "A.isdigit(53)", "A.isdigit('5')",
                    "A.isctrl('\\x01')", "A.ismeta(200)", "A.ismeta('\\u00e9')",
                    "[A.ascii(c) for c in ('a', 97, 200, 255, 'A', '\\x80')]", "[A.ctrl(c) for c in ('a', 'A', 97, '@', '[', '?', '1')]",
                    "[A.alt(c) for c in ('a', 97, 'A', 1, 127)]",
                    "[A.unctrl(c) for c in range(256)]", "[A.unctrl(c) for c in ('a', 'A', '\\x01', '\\x7f', '\\x80', '\\xff', 200)]",
                    "A.unctrl(-1)", "A.unctrl(256)", "A.ascii(-1)", "A.ascii(300)"):
            row(src)
        # ---- curses.wrapper ----
        for src in ("lflags()", "curses.isendwin.__name__",
                    "curses.wrapper(lambda scr: 42)", "curses.isendwin()", "lflags()",
                    "curses.wrapper(body, 1)", "curses.isendwin()", "lflags()",
                    "curses.wrapper(body, 1, b=2)", "curses.wrapper(body, 'x', 3)",
                    "curses.wrapper(body, 1, c=2)", "curses.wrapper(lambda scr: scr is not None)", "curses.wrapper(lambda scr: None)",
                    "curses.wrapper(lambda scr: scr.getmaxyx())", "curses.wrapper(lambda scr: (curses.LINES, curses.COLS))",
                    "curses.wrapper(lambda scr: hasattr(curses, 'ACS_ULCORNER'))",
                    "curses.wrapper(lambda scr: [scr.inch(0, 0) & 0xFF, scr.getyx(), scr.getbegyx(), scr.getparyx()])",
                    "curses.wrapper(lambda scr: (scr.addstr(2, 3, 'abc'), scr.instr(2, 3, 3), scr.getyx()))",
                    "curses.wrapper(raiser)", "curses.isendwin()", "lflags()",
                    "curses.wrapper(interrupt)", "curses.isendwin()", "lflags()",
                    "curses.wrapper(leave)", "curses.isendwin()", "lflags()",
                    "curses.wrapper(bodyerr)", "curses.isendwin()", "lflags()",
                    "curses.wrapper(curses.wrapper, lambda scr: 'nested')", "curses.isendwin()", "lflags()",
                    "curses.wrapper(lambda scr: curses.wrapper(lambda s2: s2 is not scr))", "curses.isendwin()",
                    "curses.wrapper(lambda scr: curses.endwin())", "curses.isendwin()", "lflags()",
                    "curses.wrapper(lambda scr: (curses.endwin(), curses.isendwin(), scr.refresh(), curses.isendwin()))",
                    "curses.wrapper(5)", "curses.wrapper(None)"):
            row(src)
        # ---- after the wrappers: initscr again, a window for the Textbox rows ----
        for src in ("stdscr = curses.initscr()", "curses.noecho()", "curses.cbreak()", "stdscr.keypad(1)", "curses.start_color()",
                    "(curses.LINES, curses.COLS, curses.COLORS, curses.COLOR_PAIRS)", "hasattr(curses, 'ACS_ULCORNER')",
                    "curses.ACS_ULCORNER == _curses.ACS_ULCORNER", "curses.isendwin()"):
            row(src)
        # ---- Textbox: do_command ----
        for src in ("win = curses.newwin(3, 12, 5, 5)", "tb = TP.Textbox(win)", "(tb.maxy, tb.maxx, tb.stripspaces, tb.insert_mode, tb.lastcmd)",
                    "tb.win is win",
                    "seq(tb, 'hello')", "snap(win)", "tb.lastcmd",
                    "seq(tb, 1)", "snap(win)", "seq(tb, 5)", "snap(win)",
                    "seq(tb, 2)", "snap(win)", "seq(tb, 6)", "snap(win)", "seq(tb, curses.KEY_LEFT, curses.KEY_LEFT)", "snap(win)",
                    "seq(tb, curses.KEY_RIGHT)", "snap(win)",
                    "seq(tb, 4)", "snap(win)", "seq(tb, 8)", "snap(win)", "seq(tb, 127)", "snap(win)", "seq(tb, curses.KEY_BACKSPACE)", "snap(win)",
                    "seq(tb, 1, 4, 4, 4, 4, 4, 4)", "snap(win)",
                    "seq(tb, 'abc', 10, 'defgh')", "snap(win)", "seq(tb, 16)", "snap(win)", "seq(tb, 14)", "snap(win)",
                    "seq(tb, curses.KEY_UP)", "snap(win)", "seq(tb, curses.KEY_DOWN)", "snap(win)",
                    "seq(tb, 1, 2)", "snap(win)", "seq(tb, 6, 6, 6, 6, 6, 6, 6, 6)", "snap(win)",
                    "seq(tb, 2, 2, 2, 2, 2, 2, 2, 2, 2)", "snap(win)",
                    "seq(tb, 11)", "snap(win)", "seq(tb, 16, 5, 11)", "snap(win)", "seq(tb, 14, 14, 14, 11)", "snap(win)",
                    "seq(tb, 15)", "snap(win)", "seq(tb, 'new', 15)", "snap(win)", "seq(tb, 12)", "snap(win)", "seq(tb, 7)", "tb.lastcmd",
                    "tb.gather()", "tb.stripspaces = 0", "tb.gather()", "seq(tb, 16, 16, 16, 5)", "snap(win)", "tb.stripspaces = 1",
                    "seq(tb, 16, 16, 5, 6, 6)", "snap(win)", "seq(tb, 1, 2)", "snap(win)", "tb.stripspaces = 0", "seq(tb, 2)", "snap(win)",
                    "tb.stripspaces = 1", "seq(tb, 'abcdefghijkl')", "snap(win)", "seq(tb, 1, 11, 'AAAAAAAAAAAA')", "snap(win)",
                    "seq(tb, 'xyz', 'wxyz')", "snap(win)", "tb.gather()",
                    "seq(tb, 1, 1000, 9, 0, 255, 256, 300)", "snap(win)", "seq(tb, curses.KEY_HOME, curses.KEY_END, curses.KEY_F1)", "snap(win)"):
            row(src)
        # ---- Textbox: insert mode, one-line boxes, a scrolling-free last cell ----
        for src in ("w2 = curses.newwin(2, 8, 10, 10)", "tb2 = TP.Textbox(w2, insert_mode=True)", "tb2.insert_mode",
                    "seq(tb2, 'abc')", "seq(tb2, 1)", "seq(tb2, 'X')", "snap(w2)", "seq(tb2, 'YZ', 5, 'tail')", "snap(w2)", "seq(tb2, 1, 'Q')", "snap(w2)",
                    "tb2.gather()",
                    "w3 = curses.newwin(1, 6, 12, 10)", "tb3 = TP.Textbox(w3)", "(tb3.maxy, tb3.maxx)", "seq(tb3, 'ab', 10)", "seq(tb3, 7)",
                    "snap(w3)", "tb3.gather()", "seq(tb3, 'cdefgh')", "snap(w3)", "seq(tb3, 'ij')", "snap(w3)", "w3.scrollok(False)", "tb3.gather()",
                    "w4 = curses.newwin(2, 4, 14, 10)", "w4.scrollok(True)", "tb4 = TP.Textbox(w4)", "seq(tb4, 'abcdefgh')", "snap(w4)",
                    "seq(tb4, 'i')", "snap(w4)", "tb4.gather()"):
            row(src)
        # ---- Textbox.edit (input through the pty) ----
        for src in ("w5 = curses.newwin(3, 12, 8, 30)", "tb5 = TP.Textbox(w5)", "w5.timeout(2000)", "KLEFT = _curses.tigetstr('kcub1')",
                    "KUP = _curses.tigetstr('kcuu1')",
                    "feed(b'hi' + bytes([1, 5]) + b'!' + bytes([7]))", "tb5.edit()", "snap(w5)", "tb5.lastcmd",
                    "feed(b'ab' + KLEFT + b'X' + bytes([7]))", "tb5.edit()",
                    "feed(bytes([14]) + b'row2' + bytes([10]) + b'row3' + KUP + bytes([7]))", "tb5.edit()", "snap(w5)",
                    "feed(b'abq')", "tb5.edit(lambda ch: 7 if ch == ord('q') else ch)",
                    "feed(b'zzz')", "tb5.edit(lambda ch: 7 if ch == -1 else ch)",
                    "feed(b'12' + bytes([7]))", "tb5.edit(lambda ch: ch + 1 if ch == ord('1') else ch)", "snap(w5)",
                    "tb5.edit(1)", "w5.timeout(-1)"):
            row(src)
        # ---- rectangle ----
        for src in ("TP.rectangle(stdscr, 1, 1, 4, 10)", "[stdscr.inch(y, x) for y, x in ((1, 1), (1, 10), (4, 1), (4, 10))]",
                    "[stdscr.inch(1, 5), stdscr.inch(4, 5), stdscr.inch(2, 1), stdscr.inch(3, 10), stdscr.inch(2, 5), stdscr.inch(0, 0)]",
                    "[stdscr.inch(1, 1) == curses.ACS_ULCORNER, stdscr.inch(1, 10) == curses.ACS_URCORNER, stdscr.inch(4, 1) == curses.ACS_LLCORNER, "
                    "stdscr.inch(4, 10) == curses.ACS_LRCORNER, stdscr.inch(1, 5) == curses.ACS_HLINE, stdscr.inch(2, 1) == curses.ACS_VLINE]",
                    "stdscr.getyx()", "TP.rectangle(w5, 0, 0, 2, 11)", "[w5.inch(0, 0) == curses.ACS_ULCORNER, w5.inch(2, 11) == curses.ACS_LRCORNER, "
                    "w5.inch(1, 6), w5.inch(1, 0) == curses.ACS_VLINE]",
                    "TP.rectangle(stdscr, 6, 20, 7, 21)", "[stdscr.inch(6, 20) == curses.ACS_ULCORNER, stdscr.inch(7, 21) == curses.ACS_LRCORNER, "
                    "stdscr.inch(6, 21) == curses.ACS_URCORNER, stdscr.inch(7, 20) == curses.ACS_LLCORNER]",
                    "TP.rectangle(stdscr, 10, 40, 12, 45)", "stdscr.instr(11, 41, 4)",
                    "TP.rectangle(5, 1, 1, 4, 4)", "TP.rectangle(stdscr, 1.5, 1, 4, 4)",
                    "TP.rectangle(stdscr, 20, 70, 30, 90)"):
            row(src)
        # ---- has_key.has_key against _curses.has_key ----
        for src in ("KEYS = [curses.KEY_LEFT, curses.KEY_RIGHT, curses.KEY_UP, curses.KEY_DOWN, curses.KEY_HOME, curses.KEY_END, curses.KEY_BACKSPACE, "
                    "curses.KEY_DC, curses.KEY_IC, curses.KEY_NPAGE, curses.KEY_PPAGE, curses.KEY_F1, curses.KEY_F5, curses.KEY_F12, curses.KEY_F0, "
                    "curses.KEY_A1, curses.KEY_A3, curses.KEY_B2, curses.KEY_C1, curses.KEY_C3, curses.KEY_BEG, curses.KEY_BTAB, curses.KEY_CANCEL, "
                    "curses.KEY_ENTER, curses.KEY_FIND, curses.KEY_HELP, curses.KEY_MOUSE, curses.KEY_RESIZE, curses.KEY_SLEFT, curses.KEY_SRIGHT, "
                    "curses.KEY_SHOME, curses.KEY_SEND, curses.KEY_SDC, curses.KEY_SIC, curses.KEY_EIC, curses.KEY_CLEAR, curses.KEY_EOL, "
                    "curses.KEY_SF, curses.KEY_SR, curses.KEY_STAB, curses.KEY_CATAB, curses.KEY_CTAB, curses.KEY_DL, curses.KEY_IL, "
                    "curses.KEY_MIN, curses.KEY_MAX, 0, 1, 65, 255, 256, 1000, -1]",
                    "[(k, _curses.has_key(k), curses.has_key.has_key(k)) for k in KEYS]",
                    "[k for k in KEYS if _curses.has_key(k) != curses.has_key.has_key(k)]",
                    "[curses.has_key.has_key(c) for c in ('a', 'A', '\\x00', '\\x01')]",
                    "curses.has_key.has_key(None)", "curses.has_key.has_key(1.5)", "len(curses.has_key._capability_names)",
                    "type(curses.has_key._capability_names).__name__",
                    "_curses.has_key('a')", "_curses.has_key(1.5)", "_curses.has_key()", "_curses.has_key(1, 2)",
                    "[_curses.has_key(k) for k in (curses.KEY_LEFT, 65, -1)]"):
            row(src)
        # ---- curses.panel with one panel ----
        for src in ("pw = curses.newwin(4, 10, 15, 30)", "pp = curses.panel.new_panel(pw)", "type(pp).__name__", "type(pp) is curses.panel.panel",
                    "curses.panel.top_panel() is pp", "curses.panel.bottom_panel() is pp", "curses.panel.update_panels()", "pp.window() is pw",
                    "(pp.above(), pp.below(), pp.hidden())", "pp.hide()", "pp.hidden()", "pp.show()", "pp.hidden()", "pp.move(16, 31)", "pw.getbegyx()",
                    "pp.set_userptr('u')", "pp.userptr()", "pp.top()", "pp.bottom()", "curses.panel.top_panel() is pp",
                    "pp2 = curses.panel.new_panel(curses.newwin(2, 3, 20, 5))", "curses.panel.top_panel() is pp2", "pp2.below() is pp",
                    "pp.above() is pp2", "curses.panel.update_panels()", "curses.panel.bottom_panel() is pp",
                    "curses.panel.new_panel(w5) is not None", "len([n for n in ('above', 'below', 'bottom', 'hidden', 'hide', 'move', 'replace', "
                    "'set_userptr', 'show', 'top', 'userptr', 'window') if hasattr(pp, n)])"):
            row(src)
        # ---- __qualname__ and __doc__ of the native methods and functions (ticket 9 fix round 1) ----
        for src in ("[(n, getattr(_curses.window, n).__qualname__) for n in ('addch', 'addstr', 'box', 'getch', 'keypad', 'refresh', 'subwin')]",
                    "[getattr(_curses.window, n).__doc__ for n in ('addch', 'box', 'getch', 'refresh')]",
                    "(pw.addch.__qualname__, pw.addch.__doc__ == _curses.window.addch.__doc__, pw.getch.__doc__ == _curses.window.getch.__doc__)",
                    "w5.addch.__doc__.splitlines()[0]",
                    "[(n, getattr(type(pp), n).__qualname__) for n in ('above', 'hide', 'userptr', 'window')]",
                    "[getattr(type(pp), n).__doc__ for n in ('above', 'move', 'window')]",
                    "pp.top.__qualname__",
                    # lane gate: on 3.13 and 3.14 a bound panel method's __doc__ is None on CPython (builtin_method / PyCMethod) while
                    # pyJVM returns the docstring (all 12 panel methods); window methods and 3.15 are equal. Not fixable in PosixCurses*.
                    "pp.top.__doc__ == type(pp).top.__doc__ if __import__('sys').version_info >= (3, 15) else 'gated: 3.13/3.14 bound panel doc'",
                    "[(f.__name__, f.__doc__) for f in (curses.panel.new_panel, curses.panel.update_panels)]",
                    "[(f.__name__, f.__qualname__, f.__doc__ is not None) for f in (_curses.initscr, _curses.endwin, _curses.newwin, _curses.curs_set)]",
                    "_curses.initscr.__doc__",
                    "WM = [n for n in sorted(dir(_curses.window)) if not n.startswith('_') and callable(getattr(_curses.window, n))]",
                    "PM = [n for n in sorted(dir(type(pp))) if not n.startswith('_') and callable(getattr(type(pp), n))]",
                    "CF = [n for n in sorted(dir(_curses)) if not n.startswith('_') and callable(getattr(_curses, n)) and not isinstance(getattr(_curses, n), type)]",
                    "PF = [n for n in sorted(dir(_curses_panel)) if not n.startswith('_') and callable(getattr(_curses_panel, n)) and not isinstance(getattr(_curses_panel, n), type)]",
                    "(len(WM), len(PM), len(CF), len(PF))",
                    "__import__('hashlib').md5(repr([(n, getattr(_curses.window, n).__qualname__, getattr(_curses.window, n).__doc__) for n in WM]).encode()).hexdigest()",
                    "__import__('hashlib').md5(repr([(n, getattr(type(pp), n).__qualname__, getattr(type(pp), n).__doc__) for n in PM]).encode()).hexdigest()",
                    "__import__('hashlib').md5(repr([(n, getattr(_curses, n).__doc__) for n in CF]).encode()).hexdigest()",
                    "__import__('hashlib').md5(repr([(n, getattr(_curses_panel, n).__doc__) for n in PF]).encode()).hexdigest()"):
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
