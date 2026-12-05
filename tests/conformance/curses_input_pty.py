# N6 curses ticket 5: input, keys and the mouse on a private pty. The "must call initscr() first" rows of the twelve module
# functions (arguments are parsed first), then the reads: cooked mode right after initscr (whole lines), then half-delay
# mode (halfdelay sets cbreak; cbreak and noecho are ticket 6's, so the reads here run with the library's echo on and
# every read is bounded by the half-delay time: 2 s with input written before the read, 100 ms for the rows without
# input). getch / getkey / get_wch with plain keys, a non-ASCII character, an arrow key with keypad(True) from the bytes
# of tigetstr("kcuu1") and the same bytes with keypad(False); nodelay and timeout rows and their lane texts; ungetch,
# unget_wch, flushinp, typeahead; getstr of lines ending in a newline (all argument forms); keyname, unctrl, has_key;
# halfdelay; mousemask, mouseinterval, ungetmouse + getmouse; enclose. Plan 2.2: the pty prologue is copied unchanged
# from curses_window_pty.py; never printed: terminal bytes, ncurses_version values, addresses, a whole dir(). Windows:
# the ImportError rows.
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
        # a lone ESC resolves after 25 ms instead of the library's default second (set_escdelay is ticket 6's)
        os.environ["ESCDELAY"] = "25"
        NS["feed"] = lambda b: os.write(m, b)
        exec("import _curses\nimport warnings\n"
             "def warned(f, *a):\n"
             "    with warnings.catch_warnings(record=True) as w:\n"
             "        warnings.simplefilter('always')\n"
             "        r = f(*a)\n"
             "    return r, [(x.category.__name__, str(x.message)) for x in w]\n", NS)
        # ---- before initscr: the arguments are parsed first, then the precondition ----
        for src in ("_curses.ungetch(65)", "_curses.ungetch()", "_curses.ungetch(1.5)", "_curses.unget_wch('a')", "_curses.unget_wch('ab')",
                    "_curses.halfdelay(1)", "_curses.halfdelay(-1)", "_curses.halfdelay(256)", "_curses.halfdelay('a')", "_curses.flushinp()",
                    "_curses.flushinp(1)", "_curses.typeahead(-1)", "_curses.typeahead('a')", "_curses.has_key(65)", "_curses.has_key(2**40)",
                    "_curses.keyname(65)", "_curses.keyname(-1)", "_curses.keyname('a')", "_curses.unctrl(65)", "_curses.unctrl(1.5)",
                    "_curses.getmouse()", "_curses.getmouse(1)", "_curses.ungetmouse(0, 0, 0, 0, 0)", "_curses.ungetmouse(0)",
                    "_curses.ungetmouse('a', 0, 0, 0, 0)", "_curses.mousemask(0)", "_curses.mousemask('a')", "_curses.mouseinterval(0)",
                    "_curses.mouseinterval('a')", "_curses.ungetch(x=1)", "_curses.flushinp(x=1)",
                    "sorted(n for n in ('ungetch', 'unget_wch', 'halfdelay', 'flushinp', 'typeahead', 'has_key', 'keyname', 'unctrl', "
                    "'getmouse', 'ungetmouse', 'mousemask', 'mouseinterval') if getattr(_curses, n).__module__ != '_curses')",
                    "sorted(n for n in ('get_wch', 'getch', 'getkey', 'getstr', 'keypad', 'nodelay', 'notimeout', 'timeout', 'enclose') "
                    "if not hasattr(_curses.window, n))"):
            row(src)
        # ---- cooked mode (right after initscr): whole lines ----
        for src in ("stdscr = _curses.initscr()", "stdscr.timeout(2000)", "feed(b'ab\\n')", "stdscr.getch()", "stdscr.getch()", "stdscr.getch()",
                    "feed(b'line\\n')", "stdscr.getstr()", "feed(b'xy\\n')", "stdscr.getkey()", "stdscr.get_wch()", "stdscr.getkey()",
                    "stdscr.timeout(50)", "stdscr.getch()", "stdscr.getkey()", "stdscr.get_wch()", "stdscr.nodelay(True)", "stdscr.getch()",
                    "stdscr.nodelay(False)", "stdscr.timeout(-1)"):
            row(src)
        # ---- half-delay mode: getch, getkey, get_wch ----
        for src in ("stdscr.keypad(True)", "KUP = _curses.tigetstr('kcuu1')", "KLEFT = _curses.tigetstr('kcub1')", "KF1 = _curses.tigetstr('kf1')",
                    "_curses.halfdelay(1)", "stdscr.nodelay(True)", "stdscr.getch()", "stdscr.getkey()", "stdscr.get_wch()", "stdscr.nodelay(False)",
                    "stdscr.getch()", "stdscr.timeout(50)", "stdscr.getch()", "stdscr.getkey()", "stdscr.get_wch()", "stdscr.timeout(0)",
                    "stdscr.getch()", "stdscr.timeout(-1)", "stdscr.getch(100, 100)", "stdscr.getkey(100, 100)", "stdscr.get_wch(100, 100)",
                    "stdscr.getch(-1, 0)", "_curses.halfdelay(20)",
                    "feed(b'a')", "stdscr.getch()", "feed(b'b')", "stdscr.getkey()", "feed('\\u00e9'.encode())", "stdscr.get_wch()",
                    "feed('\\u00e9'.encode())", "stdscr.getch()", "stdscr.getch()", "feed('\\u4e2d'.encode())", "stdscr.get_wch()",
                    "feed(b'\\x01')", "stdscr.getkey()", "feed(b'\\n')", "stdscr.getkey()", "feed(b'\\x7f')", "stdscr.getkey()", "feed(b'\\x7f')",
                    "stdscr.getch()", "feed(b'\\t')", "stdscr.getkey()", "feed(b' ')", "stdscr.getkey()", "feed(b'\\x1b')", "stdscr.getch()",
                    "feed(b'\\x1b')", "stdscr.getkey()", "feed(b'\\x1b')", "stdscr.get_wch()", "feed(b'\\r')", "stdscr.getch()", "feed(b'q')",
                    "stdscr.get_wch()", "feed(b'\\x04')", "stdscr.getch()", "feed(b'x')", "stdscr.getch(1, 2)", "stdscr.getyx()", "feed(b'x')",
                    "stdscr.getkey(1, 3)", "stdscr.getyx()", "feed(b'x')", "stdscr.get_wch(1, 4)", "stdscr.getyx()", "feed(b'\\xff')", "stdscr.getkey()",
                    "stdscr.getch(1)", "stdscr.getch(1, 2, 3)", "stdscr.getkey(1)", "stdscr.get_wch(1)", "stdscr.getch('a', 1)", "stdscr.getch(2**40, 0)",
                    "stdscr.getch(y=1, x=2)", "stdscr.get_wch(x=1)", "stdscr.getkey(1, 2.5)",
                    "stdscr.timeout()", "stdscr.timeout('a')", "stdscr.timeout(1, 2)", "stdscr.timeout(2**40)", "stdscr.timeout(delay=1)",
                    "stdscr.nodelay()", "stdscr.nodelay(1, 2)", "stdscr.nodelay('x')", "stdscr.keypad()", "stdscr.keypad('x')", "stdscr.keypad(2**40)",
                    "stdscr.notimeout()", "stdscr.notimeout(True)", "stdscr.notimeout(False)", "stdscr.keypad(flag=1)"):
            row(src)
        # ---- function keys ----
        for src in ("feed(KUP)", "stdscr.getch() == _curses.KEY_UP", "feed(KUP)", "stdscr.getkey()", "feed(KUP)", "stdscr.get_wch() == _curses.KEY_UP",
                    "feed(KLEFT)", "stdscr.getkey()", "feed(KF1)", "stdscr.getkey()", "feed(KF1)", "stdscr.getch() == _curses.KEY_F1",
                    "feed(KUP + b'z')", "stdscr.getch()", "stdscr.getch()", "stdscr.keypad(False)", "feed(KUP)", "stdscr.getch()", "stdscr.getch()",
                    "stdscr.getch()", "feed(KUP)", "stdscr.getkey()", "stdscr.getkey()", "stdscr.getkey()", "feed(KUP)", "stdscr.get_wch()",
                    "stdscr.get_wch()", "stdscr.get_wch()", "stdscr.keypad(True)",
                    "w = _curses.newwin(5, 20, 3, 3)", "feed(b'w')", "w.getch()", "feed(KUP)", "w.getch()", "w.getch()", "w.getch()", "w.keypad(True)",
                    "feed(KUP)", "w.getch() == _curses.KEY_UP", "feed(b'w')", "w.getkey(1, 1)", "w.getyx()", "w.getbegyx()", "feed(KLEFT)",
                    "w.get_wch(2, 2) == _curses.KEY_LEFT", "w.getyx()"):
            row(src)
        # ---- ungetch, unget_wch, flushinp, typeahead (half-delay 100 ms: the rows without input end quickly) ----
        for src in ("_curses.halfdelay(1)", "_curses.ungetch(65)", "stdscr.getch()", "_curses.ungetch('a')", "stdscr.getch()", "_curses.ungetch(b'a')",
                    "stdscr.getch()", "_curses.ungetch(_curses.KEY_LEFT)", "stdscr.getkey()", "_curses.ungetch(_curses.KEY_LEFT)",
                    "stdscr.getch() == _curses.KEY_LEFT", "_curses.ungetch(300)", "stdscr.getch()", "_curses.ungetch(2**20)", "stdscr.getch()",
                    "_curses.ungetch(2**40)", "_curses.ungetch(-1)", "_curses.ungetch('ab')", "_curses.ungetch(b'ab')", "_curses.ungetch('')",
                    "_curses.ungetch(1.5)", "_curses.ungetch(None)", "_curses.ungetch(True)", "_curses.ungetch()", "_curses.ungetch(65, 66)",
                    "_curses.ungetch('\\u00e9')", "stdscr.getch()",
                    "_curses.unget_wch('\\u00e9')", "stdscr.get_wch()", "_curses.unget_wch('\\u4e2d')", "stdscr.get_wch()", "_curses.unget_wch(20013)",
                    "stdscr.get_wch()", "_curses.unget_wch(_curses.KEY_LEFT)", "stdscr.get_wch() == _curses.KEY_LEFT", "_curses.unget_wch(65)",
                    "stdscr.get_wch()", "_curses.unget_wch('a')", "stdscr.getkey()", "_curses.unget_wch('ab')", "_curses.unget_wch('')",
                    "_curses.unget_wch(b'a')", "_curses.unget_wch(1.5)", "_curses.unget_wch(True)", "_curses.unget_wch(-1)",
                    "_curses.unget_wch(2**31)", "_curses.unget_wch(-2**31 - 1)", "_curses.unget_wch(2**40)", "_curses.unget_wch(2**70)",
                    "_curses.unget_wch(None)", "_curses.unget_wch()", "_curses.unget_wch('a', 'b')", "stdscr.get_wch()",
                    "_curses.ungetch(65)", "_curses.ungetch(66)", "stdscr.getch()", "stdscr.getch()",
                    "feed(b'zz')", "_curses.flushinp()", "stdscr.getch()", "_curses.ungetch(65)", "_curses.flushinp()", "stdscr.getch()",
                    "_curses.flushinp(1)", "_curses.typeahead(-1)", "_curses.typeahead(0)", "_curses.typeahead('a')", "_curses.typeahead()",
                    "_curses.typeahead(2**40)", "_curses.typeahead(99999)", "_curses.typeahead(-1)"):
            row(src)
        # ---- getstr (the window's delay bounds it; the library's echo is on) ----
        for src in ("stdscr.timeout(2000)", "feed(b'hello\\n')", "stdscr.getstr()", "feed(b'hello\\n')", "stdscr.getstr(3)", "feed(b'abc\\n')",
                    "stdscr.getstr(1, 0)", "stdscr.getyx()", "feed(b'abc\\n')", "stdscr.getstr(1, 0, 2)", "feed(b'abc\\n')", "stdscr.getstr(100, 0)",
                    "stdscr.getstr()", "stdscr.getstr(-1)", "stdscr.getstr(1, 2, 3, 4)", "stdscr.getstr('a')", "stdscr.getstr(2**40)", "stdscr.getstr(1, 'a')",
                    "stdscr.getstr(n=3)", "feed(b'\\n')", "stdscr.getstr()", "feed(b'ab\\x7fc\\n')", "stdscr.getstr()", "feed(b'abcdef\\n')",
                    "stdscr.getstr(4)", "feed('\\u00e9\\n'.encode())", "stdscr.getstr()", "feed(b'0123456789' * 120 + b'\\n')",
                    "len(stdscr.getstr())", "feed(b'0123456789' * 30 + b'\\n')", "len(stdscr.getstr(5000))", "feed(b'z\\n')",
                    "type(stdscr.getstr()).__name__", "stdscr.timeout(100)", "stdscr.getstr()", "stdscr.getstr(5)", "stdscr.getstr(0, 0)",
                    "stdscr.getstr(0, 0, 3)", "stdscr.getstr(100, 0, 2)"):
            row(src)
        # ---- keyname, unctrl, has_key ----
        for src in ("_curses.keyname(65)", "_curses.keyname(_curses.KEY_LEFT)", "_curses.keyname(1)", "_curses.keyname(-1)", "_curses.keyname(0)",
                    "_curses.keyname(27)", "_curses.keyname(127)", "_curses.keyname(128)", "_curses.keyname(129)", "_curses.keyname(160)",
                    "_curses.keyname(255)", "_curses.keyname(256)", "_curses.keyname(300)", "_curses.keyname(_curses.KEY_F1)",
                    "_curses.keyname(_curses.KEY_F0 + 20)", "_curses.keyname(20013)", "_curses.keyname(2**31)", "_curses.keyname(2**40)",
                    "_curses.keyname('a')", "_curses.keyname(1.5)", "_curses.keyname()", "_curses.keyname(1, 2)", "_curses.keyname(True)",
                    "type(_curses.keyname(65)).__name__",
                    "_curses.unctrl(65)", "_curses.unctrl(1)", "_curses.unctrl('a')", "_curses.unctrl(b'a')", "_curses.unctrl(128)", "_curses.unctrl(127)",
                    "_curses.unctrl(255)", "_curses.unctrl(1.5)", "_curses.unctrl(_curses.KEY_LEFT)", "_curses.unctrl(-1)", "_curses.unctrl('ab')",
                    "_curses.unctrl('\\u00e9')", "_curses.unctrl(65 | _curses.A_BOLD)", "_curses.unctrl(2**40)", "_curses.unctrl()",
                    "_curses.unctrl(None)", "_curses.unctrl(0)", "_curses.unctrl(10)", "_curses.unctrl(27)",
                    "_curses.has_key(_curses.KEY_LEFT)", "_curses.has_key(65)", "_curses.has_key(-1)", "_curses.has_key(2**40)", "_curses.has_key('a')",
                    "_curses.has_key(1.5)", "_curses.has_key()", "_curses.has_key(True)", "_curses.has_key(0)",
                    "{n: _curses.has_key(getattr(_curses, n)) for n in ('KEY_UP', 'KEY_DOWN', 'KEY_LEFT', 'KEY_RIGHT', 'KEY_F1', 'KEY_HOME', "
                    "'KEY_DC', 'KEY_IC', 'KEY_NPAGE', 'KEY_PPAGE', 'KEY_BACKSPACE', 'KEY_MIN')}"):
            row(src)
        # ---- halfdelay ----
        for src in ("_curses.halfdelay(1)", "stdscr.getch()", "_curses.halfdelay(2)", "stdscr.getkey()", "_curses.halfdelay(0)",
                    "_curses.halfdelay(256)", "_curses.halfdelay(255) is None", "_curses.halfdelay(-1)", "_curses.halfdelay()",
                    "_curses.halfdelay('a')", "_curses.halfdelay(1, 2)", "_curses.halfdelay(2**40)", "_curses.halfdelay(2**70)",
                    "_curses.halfdelay(True)", "_curses.halfdelay(1)", "stdscr.timeout(30)", "stdscr.getch()", "stdscr.timeout(-1)",
                    "stdscr.getch()"):
            row(src)
        # ---- mouse ----
        for src in ("_curses.mousemask(_curses.ALL_MOUSE_EVENTS)[1]", "_curses.mousemask(0)[1] == _curses.ALL_MOUSE_EVENTS",
                    "_curses.mousemask(_curses.BUTTON1_CLICKED | _curses.BUTTON2_PRESSED)",
                    "_curses.mousemask(_curses.ALL_MOUSE_EVENTS)[1]", "_curses.mousemask('a')", "_curses.mousemask()", "_curses.mousemask(1.5)",
                    "_curses.mousemask(None)", "_curses.mousemask(1, 2)", "_curses.mousemask(True)[1] == _curses.ALL_MOUSE_EVENTS",
                    "warned(_curses.mousemask, 2**40)", "warned(_curses.mousemask, -1)[1]", "warned(_curses.mousemask, 2**64)[1]",
                    "warned(_curses.mousemask, -2**63)[1]", "warned(_curses.mousemask, -2**63 - 1)[1]",
                    "_curses.mouseinterval(200)", "_curses.mouseinterval(-1)", "_curses.mouseinterval(0)", "_curses.mouseinterval(166)",
                    "_curses.mouseinterval('a')", "_curses.mouseinterval()", "_curses.mouseinterval(2**40)", "_curses.mouseinterval(1, 2)",
                    "_curses.getmouse()", "_curses.ungetmouse(0, 10, 20, 0, _curses.BUTTON1_CLICKED)", "stdscr.getch() == _curses.KEY_MOUSE",
                    "_curses.getmouse()", "_curses.getmouse()", "_curses.ungetmouse(1, 2, 3, 4, 5)", "stdscr.getch() == _curses.KEY_MOUSE",
                    "_curses.getmouse()", "_curses.ungetmouse(-1, -2, -3, -4, 0)", "stdscr.getkey()", "_curses.getmouse()",
                    "_curses.ungetmouse(2**15, 0, 0, 0, 0)", "_curses.ungetmouse(-2**15 - 1, 0, 0, 0, 0)", "_curses.ungetmouse(0, 2**31, 0, 0, 0)",
                    "_curses.ungetmouse(0, 0, 0, 0, 2**32 + 7)", "stdscr.get_wch() == _curses.KEY_MOUSE", "_curses.getmouse()",
                    "warned(_curses.ungetmouse, 0, 0, 0, 0, 2**64 + 3)", "stdscr.getch() == _curses.KEY_MOUSE", "_curses.getmouse()",
                    "_curses.ungetmouse(0, 0, 0, 0, -1)", "stdscr.getch() == _curses.KEY_MOUSE", "_curses.getmouse()",
                    "_curses.ungetmouse(0, 0, 0)", "_curses.ungetmouse()", "_curses.ungetmouse('a', 0, 0, 0, 0)", "_curses.ungetmouse(0, 0, 0, 0, 0, 0)",
                    "_curses.ungetmouse(0, 0, 0, 0, 'a')", "_curses.ungetmouse(0, 0, 0, 0, 1.5)", "_curses.ungetmouse(0, 0, 0, 0, None)",
                    "_curses.ungetmouse(0, 0, 0, 0, True)", "stdscr.getch() == _curses.KEY_MOUSE", "_curses.getmouse()",
                    "_curses.ungetmouse(0, 0, 0, 0, x=0)", "_curses.getmouse(1)", "_curses.ungetmouse(0, 5, 6, 0, _curses.BUTTON1_PRESSED)",
                    "_curses.flushinp()", "stdscr.getch()", "_curses.getmouse()", "_curses.mousemask(0)[0] == 0"):
            row(src)
        # ---- enclose ----
        for src in ("w = _curses.newwin(5, 10, 2, 3)", "w.enclose(2, 3)", "w.enclose(6, 12)", "w.enclose(7, 13)", "w.enclose(1, 3)",
                    "w.enclose(2, 2)", "w.enclose(0, 0)", "w.enclose(100, 100)", "w.enclose(-1, -1)", "w.enclose('a', 1)", "w.enclose(1)",
                    "w.enclose()", "w.enclose(1, 2, 3)", "w.enclose(y=1, x=2)", "w.enclose(2**40, 0)", "w.enclose(True, 3)",
                    "stdscr.enclose(0, 0)", "stdscr.enclose(23, 79)", "stdscr.enclose(24, 80)", "type(w.enclose(2, 3)).__name__"):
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
