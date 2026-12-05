# N6 curses ticket 4: window output and attributes on a private pty. The 46 window methods of plan 3.2 (T4): attribute and
# background (attroff attron attrset bkgd bkgdset getbkgd standend standout chgat), drawing (border box hline vline echochar),
# editing (delch deleteln insch insdelln insertln insnstr insstr), flags (clearok idcok idlok immedok leaveok scrollok syncok),
# touch and redraw (is_linetouched is_wintouched redrawln redrawwin touchline touchwin untouchwin), geometry and scrolling
# (mvderwin mvwin resize scroll setscrreg), tree sync (cursyncup syncdown syncup), copying (overlay overwrite putwin). Each
# method is read back with inch / instr / getbkgd / is_linetouched / getyx / getmaxyx; argument groups, wide and narrow
# branches and the lane's error texts are rows. Counts that crash ncurses (hline at column 0 with n < 0, any hline / vline n
# of INT_MAX, scroll / insdelln of INT_MIN) are not rows: CPython aborts or dies on them; pyJVM clamps them
# (tests/test_posix_curses_output.py). The pty prologue is a copy of curses_window_pty.py (plan 2.2). Never printed:
# terminal bytes, the bytes putwin writes (length and type only), addresses. Windows: the ImportError rows.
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
             "    return [win.instr(y, 0, wd).decode('utf-8', 'replace') for y in range(h)]\n"
             "def attrs(win, y, x):\n"
             "    return win.inch(y, x) & _curses.A_ATTRIBUTES\n"
             "def touched(win):\n"
             "    return [win.is_linetouched(y) for y in range(win.getmaxyx()[0])]\n", NS)
        row("stdscr = _curses.initscr()")
        # ---- the 46 methods exist, on the type, with a docstring ----
        names = ("attroff attron attrset bkgd bkgdset getbkgd standend standout chgat border box hline vline echochar delch "
                 "deleteln insch insdelln insertln insnstr insstr clearok idcok idlok immedok leaveok scrollok syncok "
                 "is_linetouched is_wintouched redrawln redrawwin touchline touchwin untouchwin mvderwin mvwin resize scroll "
                 "setscrreg cursyncup syncdown syncup overlay overwrite putwin").split()
        row("names = %r" % (names,))
        row("len(names)")
        row("[n for n in names if not hasattr(_curses.window, n)]")
        row("[n for n in names if not callable(getattr(_curses.window, n, None))]")
        # ---- attributes: attron / attroff / attrset / standout / standend, read back with inch ----
        for src in ("w = _curses.newwin(8, 30, 1, 1)", "w.attron(_curses.A_BOLD)", "w.addstr(0, 0, 'ab')", "attrs(w, 0, 0) == _curses.A_BOLD",
                    "w.attron(_curses.A_UNDERLINE)", "w.addstr(1, 0, 'c')", "attrs(w, 1, 0) == _curses.A_BOLD | _curses.A_UNDERLINE",
                    "w.attroff(_curses.A_BOLD)", "w.addstr(2, 0, 'd')", "attrs(w, 2, 0) == _curses.A_UNDERLINE",
                    "w.attrset(_curses.A_REVERSE)", "w.addstr(3, 0, 'e')", "attrs(w, 3, 0) == _curses.A_REVERSE",
                    "w.attrset(0)", "w.addstr(4, 0, 'f')", "attrs(w, 4, 0)",
                    "w.standout()", "w.addstr(5, 0, 'g')", "attrs(w, 5, 0) == _curses.A_STANDOUT", "w.standend()", "w.addstr(6, 0, 'h')",
                    "attrs(w, 6, 0)", "w.attron(0)", "w.attroff(0)", "w.attrset(2**40)", "w.attron(2**70)", "w.attron(-1)", "w.attroff(-1)",
                    "w.attrset(-1)", "w.attron('a')", "w.attroff(1.5)", "w.attrset(None)", "w.attron()", "w.attroff()", "w.attrset()",
                    "w.attron(1, 2)", "w.attroff(1, 2)", "w.attrset(1, 2)", "w.attron(x=1)", "w.attroff(attr=1)", "w.attrset(attr=1)",
                    "w.standout(1)", "w.standend(1)", "w.standout(x=1)", "w.standend(x=1)", "w.attron(True)", "w.attroff(True)"):
            row(src)
        # ---- bkgd / bkgdset / getbkgd ----
        for src in ("w = _curses.newwin(4, 12, 1, 1)", "w.getbkgd()", "w.bkgd(' ', _curses.A_UNDERLINE)", "w.getbkgd() == (32 | _curses.A_UNDERLINE)",
                    "w.addstr(0, 0, 'ab')", "attrs(w, 0, 0) == _curses.A_UNDERLINE", "w.bkgd('.')", "w.getbkgd()", "w.instr(1, 0, 4)",
                    "w.bkgd(b'-', _curses.A_BOLD)", "w.getbkgd() == (45 | _curses.A_BOLD)", "w.bkgd(65)", "w.getbkgd()",
                    "w.bkgd(66 | _curses.A_BOLD)", "w.getbkgd() == (66 | _curses.A_BOLD)", "w.bkgd(' ')", "w.getbkgd()",
                    "w.bkgdset('x')", "w.getbkgd()", "w.erase()", "w.instr(2, 0, 3)", "w.bkgdset('y', _curses.A_BOLD)",
                    "w.getbkgd() == (121 | _curses.A_BOLD)", "w.bkgdset(b'z')", "w.getbkgd()", "w.bkgdset(67)", "w.getbkgd()",
                    "w.bkgdset(' ')", "w.bkgd('\\u00e9')", "w.getbkgd()", "w.bkgd('\\u4e2d')", "w.getbkgd()",
                    "w.bkgd(' ')",
                    "w.bkgd()", "w.bkgdset()", "w.bkgd(1, 2, 3)", "w.bkgdset(1, 2, 3)", "w.bkgd('ab')", "w.bkgdset('ab')", "w.bkgd('')",
                    "w.bkgd(1.5)", "w.bkgd(None)", "w.bkgd(2**40)", "w.bkgd('a', 2**40)", "w.bkgd('a', 'b')", "w.bkgdset('a', 'b')",
                    "w.bkgd(ch='a')", "w.bkgdset(attr=1)", "w.getbkgd(1)", "w.getbkgd(x=1)", "w.bkgd(-1)", "w.bkgdset(-1)"):
            row(src)
        # ---- border / box ----
        for src in ("w = _curses.newwin(5, 8, 1, 1)", "w.border()", "dump(w)", "w.inch(0, 0) == _curses.ACS_ULCORNER",
                    "w.inch(0, 3) == _curses.ACS_HLINE", "w.inch(2, 0) == _curses.ACS_VLINE", "w.inch(4, 7) == _curses.ACS_LRCORNER",
                    "w.erase()", "w.border('|', '|', '-', '-', '+', '+', '+', '+')", "dump(w)", "w.erase()",
                    "w.border(b'a', b'b', b'c', b'd', b'e', b'f', b'g', b'h')", "dump(w)", "w.erase()",
                    "w.border(65, 66, 67, 68, 69, 70, 71, 72)", "dump(w)", "w.erase()", "w.border('|')", "dump(w)", "w.erase()",
                    "w.border(0, 0, 0, 0)", "w.inch(0, 0) == _curses.ACS_ULCORNER", "w.erase()",
                    "w.border('|', '|', '-', '-', '+', '+', '+', '+', 'x')", "w.border('ab')", "w.border('')", "w.border(1.5)", "w.border(None)",
                    "w.border(2**40)", "w.border(ls='|')", "w.border('\\u00e9', '\\u00e9', '\\u4e2d', '\\u4e2d')", "dump(w)", "w.erase()",
                    "w.border(_curses.ACS_VLINE | _curses.A_BOLD)", "attrs(w, 2, 0) == _curses.A_BOLD", "w.erase()",
                    "w.box()", "dump(w)", "w.erase()", "w.box('|', '-')", "dump(w)", "w.erase()", "w.box(b'|', b'-')", "dump(w)", "w.erase()",
                    "w.box(65, 66)", "dump(w)", "w.erase()", "w.box('|')", "w.box('|', '-', '+')", "w.box('ab', '-')", "w.box('|', 'ab')",
                    "w.box(1.5, 1)", "w.box(None, None)", "w.box(x=1)", "w.box('\\u00e9', '-')", "dump(w)", "w.erase()",
                    "w.move(2, 2)", "w.box()", "w.getyx()", "w.border(0, 0, 0, 0, 0, 0, 0, 0)", "w.getyx()"):
            row(src)
        # ---- hline / vline ----
        for src in ("w = _curses.newwin(6, 12, 1, 1)", "w.hline('-', 5)", "dump(w)[0]", "w.getyx()", "w.hline(1, 2, '=', 4)", "dump(w)[1]",
                    "w.hline(2, 0, b'#', 3)", "dump(w)[2]", "w.hline(3, 0, 66, 2)", "dump(w)[3]", "w.hline(4, 0, 'x', 100)", "dump(w)[4]",
                    "w.hline(_curses.ACS_HLINE, 3)", "w.inch(0, 0) == _curses.ACS_HLINE", "w.hline(5, 0, '-', 0)", "dump(w)[5]",
                    "w.hline(5, 3, '-', -1)", "dump(w)[5]", "w.hline('-', 3, _curses.A_BOLD)", "attrs(w, 0, 0) == _curses.A_BOLD",
                    "w.hline(2, 2, '-', 3, _curses.A_UNDERLINE)", "attrs(w, 2, 2) == _curses.A_UNDERLINE", "w.hline('-', 3, 2**40)",
                    "w.hline(99, 0, '-', 3)", "w.hline(0, 99, '-', 3)", "w.hline(-1, 0, '-', 3)", "w.hline()", "w.hline('-')", "w.hline('ab', 3)",
                    "w.hline('', 3)", "w.hline('-', 'a')", "w.hline('-', 1.5)", "w.hline(1, 2, '-')", "w.hline(1, 2, 3, 4, 5, 6)",
                    "w.hline('-', 2**40)", "w.hline(n=3)", "w.hline('\\u00e9', 3)", "w.hline(1, 1, '\\u4e2d', 2)",
                    "w.erase()", "w.vline('|', 4)", "[l[0] for l in dump(w)]", "w.getyx()", "w.vline(0, 2, '!', 3)", "[l[2] for l in dump(w)]",
                    "w.vline(1, 4, b'#', 3)", "[l[4] for l in dump(w)]", "w.vline(0, 6, 66, 2)", "[l[6] for l in dump(w)]",
                    "w.vline(0, 7, 'x', 100)", "[l[7] for l in dump(w)]", "w.vline(_curses.ACS_VLINE, 2)", "w.inch(0, 0) == _curses.ACS_VLINE",
                    "w.vline('|', 2, _curses.A_BOLD)", "attrs(w, 0, 0) == _curses.A_BOLD", "w.vline(99, 0, '|', 3)", "w.vline(0, 99, '|', 3)",
                    "w.vline()", "w.vline('|')", "w.vline('ab', 3)", "w.vline('', 3)", "w.vline('|', 'a')", "w.vline(1, 2, '|')",
                    "w.vline(1, 2, 3, 4, 5, 6)", "w.vline(n=3)", "w.vline('\\u00e9', 3)", "w.vline(0, 8, '|', 0)", "w.vline(0, 8, '|', -1)"):
            row(src)
        # ---- echochar ----
        for src in ("w = _curses.newwin(4, 12, 1, 1)", "w.echochar('a')", "w.getyx()", "w.instr(0, 0, 3)", "w.echochar(b'b')", "w.echochar(67)",
                    "w.instr(0, 0, 3)", "w.echochar('d', _curses.A_BOLD)", "attrs(w, 0, 3) == _curses.A_BOLD", "w.getyx()",
                    "w.echochar(69 | _curses.A_UNDERLINE)", "attrs(w, 0, 4) == _curses.A_UNDERLINE", "w.echochar('\\u00e9')", "w.instr(0, 0, 7)",
                    "w.echochar('\\u4e2d')", "w.getyx()", "w.echochar()", "w.echochar('ab')", "w.echochar('')", "w.echochar(1.5)", "w.echochar(None)",
                    "w.echochar(2**40)", "w.echochar('a', 'b')", "w.echochar('a', 2**40)", "w.echochar('a', 1, 2)", "w.echochar(ch='a')",
                    "w.echochar(-1)", "w.move(3, 11)", "w.echochar('z')", "w.getyx()", "w.echochar('y')",
                    "p = _curses.newpad(4, 20)", "p.echochar('p')", "p.getyx()", "p.instr(0, 0, 2)", "p.echochar('q', _curses.A_BOLD)"):
            row(src)
        # ---- delch / deleteln / insertln / insdelln ----
        for src in ("w = _curses.newwin(5, 10, 1, 1)", "fill(w)", "w.delch(0, 2)", "w.instr(0, 0, 10)", "w.move(1, 3)", "w.delch()",
                    "w.instr(1, 0, 10)", "w.getyx()", "w.delch(2, 0)", "w.instr(2, 0, 10)", "w.delch(2, 99)", "w.delch(99, 0)", "w.delch(-1, 0)",
                    "w.delch(1)", "w.delch(1, 2, 3)", "w.delch('a', 1)", "w.delch(1.5, 1)", "w.delch(y=1, x=1)", "w.delch(2**40, 0)",
                    "fill(w)", "w.move(1, 0)", "w.deleteln()", "dump(w)", "w.getyx()", "w.deleteln()", "dump(w)", "w.deleteln(1)", "w.deleteln(x=1)",
                    "w.move(4, 0)", "w.deleteln()", "dump(w)", "fill(w)", "w.move(2, 0)", "w.insertln()", "dump(w)", "w.getyx()", "w.insertln(1)",
                    "w.insertln(x=1)", "fill(w)", "w.move(1, 0)", "w.insdelln(2)", "dump(w)", "fill(w)", "w.move(1, 0)", "w.insdelln(-2)", "dump(w)",
                    "fill(w)", "w.move(1, 0)", "w.insdelln(0)", "dump(w)", "w.insdelln(100)", "dump(w)", "fill(w)", "w.insdelln(-100)", "dump(w)",
                    "w.insdelln()", "w.insdelln(1, 2)", "w.insdelln('a')", "w.insdelln(1.5)", "w.insdelln(2**40)", "w.insdelln(nlines=1)",
                    "w.insdelln(None)"):
            row(src)
        # ---- insch ----
        for src in ("w = _curses.newwin(4, 12, 1, 1)", "w.addstr(0, 0, 'abcdef')", "w.insch(0, 2, 'X')", "w.instr(0, 0, 8)", "w.getyx()",
                    "w.move(0, 0)", "w.insch('Y')", "w.instr(0, 0, 8)", "w.getyx()", "w.insch(0, 1, b'Z')", "w.instr(0, 0, 9)",
                    "w.insch(0, 0, 65)", "w.instr(0, 0, 10)", "w.insch(1, 0, 'a', _curses.A_BOLD)", "attrs(w, 1, 0) == _curses.A_BOLD",
                    "w.insch('b', _curses.A_UNDERLINE)", "attrs(w, 0, 0) == _curses.A_UNDERLINE", "w.insch(2, 0, 66 | _curses.A_BOLD)",
                    "attrs(w, 2, 0) == _curses.A_BOLD", "w.insch(3, 0, '\\u00e9')", "w.instr(3, 0, 4)", "w.insch(3, 0, '\\u4e2d')", "w.instr(3, 0, 6)",
                    "w.insch(3, 0, '\\u00e9', _curses.A_BOLD)", "attrs(w, 3, 0) == _curses.A_BOLD", "w.insch(3, 0, b'\\xe9')", "w.inch(3, 0)",
                    "w.insch(3, 0, 200)", "w.insch(99, 0, 'x')", "w.insch(0, 99, 'x')", "w.insch(-1, 0, 'x')", "w.insch()", "w.insch(1, 2)",
                    "w.insch(1, 2, 'a', 1, 2)", "w.insch('ab')", "w.insch('')", "w.insch(1.5)", "w.insch(None)", "w.insch(2**40)", "w.insch(-1)",
                    "w.insch('a', 'b')", "w.insch('a', 2**40)", "w.insch(ch='a')", "w.insch(0, 0, _curses.ACS_ULCORNER)", "w.insch(0, 0, 0)"):
            row(src)
        # ---- insstr / insnstr ----
        for src in ("w = _curses.newwin(4, 12, 1, 1)", "w.addstr(0, 0, 'abcdef')", "w.insstr(0, 2, 'XY')", "w.instr(0, 0, 8)", "w.getyx()",
                    "w.move(0, 0)", "w.insstr('12')", "w.instr(0, 0, 10)", "w.getyx()", "w.insstr(1, 0, b'bytes')", "w.instr(1, 0, 5)",
                    "w.insstr(2, 0, 'bold', _curses.A_BOLD)", "attrs(w, 2, 0) == _curses.A_BOLD", "w.instr(2, 0, 4)", "w.insstr('uu', _curses.A_UNDERLINE)",
                    "attrs(w, 0, 0) == _curses.A_UNDERLINE", "w.getyx()", "attrs(w, 0, 2)", "w.insstr(3, 0, '\\u00e9\\u4e2d')", "w.instr(3, 0, 6)",
                    "w.insstr(3, 0, '\\u00e9', _curses.A_BOLD)", "attrs(w, 3, 0) == _curses.A_BOLD", "w.insstr(3, 0, 'x' * 30)", "w.instr(3, 0, 12)",
                    "w.insstr(99, 0, 'x')", "w.insstr(0, 99, 'x')", "w.insstr()", "w.insstr(1)", "w.insstr(1, 2)", "w.insstr(1, 2, 'a', 1, 2)",
                    "w.insstr(5)", "w.insstr(None)", "w.insstr('a\\0b')", "w.insstr(b'a\\0b')", "w.insstr('\\ud800')", "w.insstr('a', 2**40)",
                    "w.insstr('a', 'b')", "w.insstr(str='x')", "w.insstr(1, 'a', 1.5)", "w.erase()",
                    "w.insnstr('hello', 3)", "w.instr(0, 0, 6)", "w.getyx()", "w.insnstr(1, 0, 'hello', 2)", "w.instr(1, 0, 4)", "w.insnstr(2, 0, b'bytes', 2)",
                    "w.instr(2, 0, 4)", "w.insnstr(3, 0, 'bold', 2, _curses.A_BOLD)", "attrs(w, 3, 0) == _curses.A_BOLD", "w.instr(3, 0, 4)",
                    "w.insnstr('abc', -1)", "w.instr(0, 0, 8)", "w.insnstr('abc', 0)", "w.insnstr(0, 0, '\\u00e9\\u00e9\\u00e9', 2)", "w.instr(0, 0, 8)",
                    "w.insnstr(0, 0, '\\u4e2d\\u6587', 1)", "w.instr(0, 0, 8)", "w.insnstr(99, 0, 'x', 1)", "w.insnstr(0, 99, 'x', 1)",
                    "w.insnstr()", "w.insnstr('x')", "w.insnstr(1, 2, 'x')", "w.insnstr('x', 'y')", "w.insnstr('x', 1.5)", "w.insnstr(1, 2, 3, 4, 5, 6)",
                    "w.insnstr(1, 1, 5, 2)", "w.insnstr(None, 1)", "w.insnstr('a\\0b', 3)", "w.insnstr('a', 1, 2**40)", "w.insnstr('a', 1, 'b')",
                    "w.insnstr(str='x', n=1)"):
            row(src)
        # ---- window flags ----
        for src in ("w = _curses.newwin(4, 12, 1, 1)", "w.clearok(True)", "w.clearok(False)", "w.clearok(1)", "w.clearok(0)", "w.clearok(2)",
                    "w.clearok('a')", "w.clearok(None)", "w.clearok(1.5)", "w.clearok()", "w.clearok(1, 2)", "w.clearok(flag=1)",
                    "w.idcok(True)", "w.idcok(False)", "w.idcok(0)", "w.idcok('a')", "w.idcok()", "w.idcok(1, 2)", "w.idcok(flag=1)",
                    "w.idlok(True)", "w.idlok(False)", "w.idlok(1)", "w.idlok('a')", "w.idlok()", "w.idlok(1, 2)", "w.idlok(flag=1)",
                    "w.immedok(True)", "w.immedok(False)", "w.immedok(1)", "w.immedok('a')", "w.immedok()", "w.immedok(1, 2)", "w.immedok(flag=1)",
                    "w.leaveok(True)", "w.leaveok(False)", "w.leaveok(1)", "w.leaveok('a')", "w.leaveok()", "w.leaveok(1, 2)", "w.leaveok(flag=1)",
                    "w.scrollok(True)", "w.scrollok(False)", "w.scrollok(1)", "w.scrollok('a')", "w.scrollok()", "w.scrollok(1, 2)", "w.scrollok(flag=1)",
                    "w.syncok(True)", "w.syncok(False)", "w.syncok(1)", "w.syncok('a')", "w.syncok()", "w.syncok(1, 2)", "w.syncok(flag=1)",
                    "w.scrollok(True)", "w.move(3, 11)", "w.addstr('x')", "w.getyx()", "w.addstr('yy')", "w.getyx()", "w.instr(0, 0, 3)",
                    "w.scrollok(False)", "w.move(3, 11)", "w.addstr('zz')", "w.getyx()",
                    "p = _curses.newpad(4, 10)", "p.clearok(True)", "p.idlok(True)", "p.leaveok(True)", "p.scrollok(True)", "p.syncok(True)",
                    "stdscr.clearok(True)", "stdscr.clearok(False)", "stdscr.idlok(False)", "stdscr.leaveok(False)", "stdscr.scrollok(False)"):
            row(src)
        # ---- touch and redraw ----
        for src in ("w = _curses.newwin(5, 10, 1, 1)", "w.refresh()", "touched(w)", "w.is_wintouched()", "w.touchwin()", "touched(w)",
                    "w.is_wintouched()", "w.refresh()", "touched(w)", "w.is_wintouched()", "w.touchline(1, 2)", "touched(w)", "w.is_wintouched()",
                    "w.refresh()", "w.touchline(2, 2, False)", "touched(w)", "w.touchline(0, 5, True)", "touched(w)", "w.refresh()",
                    "w.touchline(1, 1, True)", "touched(w)", "w.refresh()", "w.touchline(1, 2, 0)", "touched(w)", "w.touchline(1, 2, 1)", "touched(w)",
                    "w.refresh()", "w.touchline(1, 2, 'x')", "touched(w)", "w.refresh()", "w.touchline(99, 1)", "w.touchline(-1, 1)",
                    "w.touchline(0, 99)", "w.touchline(0, 0)", "w.touchline()", "w.touchline(1)", "w.touchline(1, 2, 3, 4)", "w.touchline('a', 1)",
                    "w.touchline(1, 'a')", "w.touchline(1.5, 1)", "w.touchline(1, 2, changed=True)", "w.touchline(start=1, count=2)",
                    "w.refresh()", "w.untouchwin()", "touched(w)", "w.is_wintouched()", "w.untouchwin(1)", "w.touchwin(1)", "w.is_wintouched(1)",
                    "w.touchwin(x=1)", "w.untouchwin(x=1)", "w.is_wintouched(x=1)",
                    "w.is_linetouched(0)", "w.is_linetouched(4)", "w.is_linetouched(5)", "w.is_linetouched(-1)", "w.is_linetouched(99)",
                    "w.is_linetouched()", "w.is_linetouched(1, 2)", "w.is_linetouched('a')", "w.is_linetouched(1.5)", "w.is_linetouched(None)",
                    "w.is_linetouched(2**40)", "w.is_linetouched(line=1)",
                    "w.refresh()", "w.redrawln(1, 2)", "touched(w)", "w.redrawln(0, 5)", "touched(w)", "w.redrawln(0, 0)", "w.redrawln(-1, 2)",
                    "w.redrawln(99, 2)", "w.redrawln()", "w.redrawln(1)", "w.redrawln(1, 2, 3)", "w.redrawln('a', 1)", "w.redrawln(1.5, 1)",
                    "w.redrawln(beg=1, num=2)", "w.redrawwin()", "touched(w)", "w.redrawwin(1)", "w.redrawwin(x=1)",
                    "w.refresh()", "w.addstr(2, 0, 'x')", "touched(w)", "w.is_wintouched()", "w.refresh()", "touched(w)",
                    "stdscr.touchwin()", "stdscr.is_wintouched()", "stdscr.untouchwin()", "stdscr.is_wintouched()", "stdscr.redrawwin()"):
            row(src)
        # ---- geometry: mvwin / mvderwin / resize ----
        for src in ("w = _curses.newwin(5, 10, 2, 3)", "w.mvwin(4, 6)", "w.getbegyx()", "w.getmaxyx()", "w.mvwin(0, 0)", "w.getbegyx()",
                    "w.mvwin(19, 70)", "w.getbegyx()", "w.mvwin(20, 70)", "w.getbegyx()", "w.mvwin(0, 71)", "w.mvwin(-1, 0)", "w.mvwin(0, -1)",
                    "w.mvwin(100, 100)", "w.mvwin()", "w.mvwin(1)", "w.mvwin(1, 2, 3)", "w.mvwin('a', 1)", "w.mvwin(1.5, 1)", "w.mvwin(2**40, 0)",
                    "w.mvwin(y=1, x=1)", "w.mvwin(2, 3)", "w.getbegyx()",
                    "fill(w)", "w.resize(3, 6)", "w.getmaxyx()", "dump(w)", "w.resize(7, 14)", "w.getmaxyx()", "dump(w)", "w.resize(1, 1)",
                    "w.getmaxyx()", "w.resize(0, 5)", "w.resize(5, 0)", "w.resize(-1, 5)", "w.resize(5, -1)", "w.getmaxyx()", "w.resize(100, 100)",
                    "w.getmaxyx()", "w.resize()", "w.resize(1)", "w.resize(1, 2, 3)", "w.resize('a', 1)", "w.resize(1.5, 1)", "w.resize(2**40, 1)",
                    "w.resize(lines=1, columns=1)", "w.resize(5, 10)",
                    "parent = _curses.newwin(10, 30, 1, 1)", "fill(parent)", "d = parent.derwin(3, 5, 1, 1)", "d.getparyx()", "d.mvderwin(3, 4)",
                    "d.getparyx()", "d.getbegyx()", "d.instr(0, 0, 5)", "d.mvderwin(0, 0)", "d.getparyx()", "d.instr(0, 0, 5)", "d.mvderwin(8, 0)",
                    "d.mvderwin(-1, 0)", "d.mvderwin(0, 26)", "d.mvderwin(7, 25)", "d.getparyx()", "d.mvderwin()", "d.mvderwin(1)", "d.mvderwin(1, 2, 3)",
                    "d.mvderwin('a', 1)", "d.mvderwin(1.5, 1)", "d.mvderwin(y=1, x=1)", "parent.mvderwin(0, 0)", "parent.getparyx()",
                    "stdscr.mvderwin(0, 0)", "stdscr.mvwin(0, 0)", "stdscr.resize(24, 80)", "stdscr.getmaxyx()"):
            row(src)
        # ---- scroll / setscrreg ----
        for src in ("w = _curses.newwin(5, 10, 1, 1)", "fill(w)", "w.scroll()", "dump(w)", "w.scrollok(True)", "w.scroll()", "dump(w)", "fill(w)",
                    "w.scroll(2)", "dump(w)", "fill(w)", "w.scroll(-2)", "dump(w)", "fill(w)", "w.scroll(0)", "dump(w)", "w.scroll(100)", "dump(w)",
                    "fill(w)", "w.scroll(-100)", "dump(w)", "w.getyx()", "w.scroll(1, 2)", "w.scroll('a')", "w.scroll(1.5)", "w.scroll(None)",
                    "w.scroll(2**40)", "w.scroll(lines=1)", "fill(w)", "w.setscrreg(1, 3)", "w.move(4, 0)", "w.scroll()", "dump(w)", "fill(w)",
                    "w.scroll(-1)", "dump(w)", "fill(w)", "w.setscrreg(0, 4)", "w.scroll()", "dump(w)", "w.setscrreg(2, 2)", "w.setscrreg(3, 2)",
                    "w.setscrreg(-1, 2)", "w.setscrreg(0, 5)", "w.setscrreg(0, 99)", "w.setscrreg(99, 99)", "w.setscrreg()", "w.setscrreg(1)",
                    "w.setscrreg(1, 2, 3)", "w.setscrreg('a', 1)", "w.setscrreg(1, 'a')", "w.setscrreg(1.5, 2)", "w.setscrreg(top=0, bottom=1)",
                    "w.setscrreg(2**40, 3)", "fill(w)", "w.scrollok(True)", "w.setscrreg(1, 2)", "w.move(2, 9)", "w.addstr('xy')", "dump(w)", "w.getyx()",
                    "p = _curses.newpad(6, 8)", "fill(p)", "p.scrollok(True)", "p.scroll()", "dump(p)", "p.setscrreg(0, 5)"):
            row(src)
        # ---- chgat ----
        for src in ("w = _curses.newwin(4, 10, 1, 1)", "fill(w)", "w.chgat(_curses.A_BOLD)", "[attrs(w, 0, x) == _curses.A_BOLD for x in (0, 5, 9)]",
                    "attrs(w, 1, 0)", "w.getyx()", "w.move(1, 2)", "w.chgat(3, _curses.A_UNDERLINE)", "[attrs(w, 1, x) == _curses.A_UNDERLINE for x in range(10)]",
                    "w.chgat(2, 0, _curses.A_REVERSE)", "[attrs(w, 2, x) == _curses.A_REVERSE for x in range(10)]", "w.chgat(3, 5, 2, _curses.A_STANDOUT)",
                    "[attrs(w, 3, x) == _curses.A_STANDOUT for x in range(10)]", "w.chgat(0, 0, -1, 0)", "attrs(w, 0, 0)", "w.chgat(0, 0, 100, _curses.A_BOLD)",
                    "attrs(w, 0, 9) == _curses.A_BOLD", "w.chgat(0, 0, 0, _curses.A_UNDERLINE)", "attrs(w, 0, 0) == _curses.A_BOLD",
                    "w.chgat(1, 2, 4, 0)", "attrs(w, 1, 3)", "w.chgat(99, 0, _curses.A_BOLD)", "w.chgat(0, 99, _curses.A_BOLD)", "w.chgat(-1, 0, _curses.A_BOLD)",
                    "w.chgat()", "w.chgat(1, 2, 3, 4, 5)", "w.chgat('a')", "w.chgat(1.5)", "w.chgat(None)", "w.chgat(1, 'a')", "w.chgat(1, 2, 'a')",
                    "w.chgat(1, 2, 3, 'a')", "w.chgat(2**70)", "w.chgat(attr=1)", "w.chgat(1, 2, 3)", "w.chgat(1, 2)",
                    "w.move(0, 0)", "w.chgat(2, 2**40)", "attrs(w, 0, 0)"):
            row(src)
        # ---- sync family and the window tree ----
        for src in ("parent = _curses.newwin(8, 20, 1, 1)", "fill(parent)", "child = parent.derwin(3, 6, 2, 2)", "child.addstr(0, 0, 'abc')",
                    "parent.instr(2, 2, 3)", "child.syncup()", "parent.instr(2, 2, 3)", "child.touchwin()", "child.syncup()", "parent.instr(2, 2, 3)",
                    "parent.addstr(3, 3, 'ZZ')", "child.instr(1, 1, 2)", "parent.syncdown()", "child.instr(1, 1, 2)", "child.addstr(2, 0, 'q')",
                    "child.cursyncup()", "parent.getyx()", "child.getyx()", "child.syncok(True)", "child.addstr(0, 0, 'xyz')", "parent.instr(2, 2, 3)",
                    "child.syncok(False)", "child.syncup(1)", "child.syncdown(1)", "child.cursyncup(1)", "child.syncup(x=1)", "child.syncdown(x=1)",
                    "child.cursyncup(x=1)", "parent.syncup()", "parent.syncdown()", "parent.cursyncup()", "stdscr.syncup()", "stdscr.syncdown()",
                    "stdscr.cursyncup()"):
            row(src)
        # ---- overlay / overwrite ----
        for src in ("src = _curses.newwin(4, 8, 0, 0)", "dst = _curses.newwin(4, 8, 0, 0)", "src.addstr(0, 0, 'ab  cd')", "src.addstr(1, 0, 'efghijkl')",
                    "dst.addstr(0, 0, '12345678')", "dst.addstr(1, 0, '87654321')", "src.overlay(dst)", "dump(dst)[:2]", "dst.addstr(0, 0, '12345678')",
                    "dst.addstr(1, 0, '87654321')", "src.overwrite(dst)", "dump(dst)[:2]",
                    "dst.addstr(0, 0, '12345678')", "src.overlay(dst, 0, 0, 0, 0, 1, 3)", "dump(dst)[:2]", "dst.addstr(0, 0, '12345678')",
                    "src.overwrite(dst, 0, 0, 0, 0, 1, 3)", "dump(dst)[:2]", "dst.erase()", "src.overwrite(dst, 0, 1, 2, 2, 3, 6)", "dump(dst)",
                    "dst.erase()", "src.overlay(dst, 0, 1, 2, 2, 3, 6)", "dump(dst)", "src.overlay(dst, 0, 0, 0, 0, 9, 9)", "src.overwrite(dst, 0, 0, 0, 0, 9, 9)",
                    "src.overlay(dst, 9, 0, 0, 0, 1, 1)", "src.overwrite(dst, 0, 9, 0, 0, 1, 1)", "src.overlay(dst, -1, 0, 0, 0, 1, 1)",
                    "src.overlay(dst, 0, 0, 5, 5, 6, 6)", "src.overlay(dst, 1, 2, 3)", "src.overwrite(dst, 1, 2, 3, 4, 5)", "src.overlay(dst, 1, 2, 3, 4, 5, 6, 7)",
                    "src.overlay()", "src.overwrite()", "src.overlay(5)", "src.overwrite(5)", "src.overlay(None)", "src.overlay('x')", "src.overlay(dst, 'a', 0, 0, 0, 1, 1)",
                    "src.overwrite(dst, 0, 0, 0, 0, 1, 1.5)", "src.overlay(win=dst)", "src.overlay(dst, 0, 0, 0, 0, 1, 1, 1)",
                    "src.overlay(stdscr)", "src.overwrite(stdscr)", "stdscr.overlay(dst)", "stdscr.overwrite(dst)",
                    "src.attron(_curses.A_BOLD)", "src.addstr(2, 0, 'bb')", "src.attrset(0)", "dst.erase()", "src.overwrite(dst)", "attrs(dst, 2, 0) == _curses.A_BOLD",
                    "dst.erase()", "src.overlay(dst)", "attrs(dst, 2, 0) == _curses.A_BOLD"):
            row(src)
        # ---- putwin ----
        for src in ("import io", "w = _curses.newwin(4, 8, 1, 1)", "w.addstr(0, 0, 'abc')", "f = io.BytesIO()", "n = w.putwin(f)", "type(n).__name__",
                    "n > 0", "len(f.getvalue()) > 0", "n <= len(f.getvalue())", "f.getvalue()[:4] != b''",
                    "g = io.BytesIO()", "p = _curses.newpad(40, 300)", "p.addstr(0, 0, 'x' * 250)", "m2 = p.putwin(g)", "len(g.getvalue()) > 8192", "type(m2).__name__",
                    "class Chunks:\n    def __init__(self): self.sizes = []\n    def write(self, b): self.sizes.append(len(b)); return len(b)\n",
                    "c = Chunks()", "r = p.putwin(c)", "r == c.sizes[-1]", "sum(c.sizes) == len(g.getvalue())", "max(c.sizes) <= 8192", "len(c.sizes) > 1",
                    "class Nothing:\n    def write(self, b): return None\n", "w.putwin(Nothing())",
                    "class Bad:\n    def write(self, b): raise ValueError('boom')\n", "w.putwin(Bad())",
                    "class Str:\n    def write(self, b): return b.decode()\n", "w.putwin(Str())", "w.putwin(5)", "w.putwin(None)", "w.putwin()", "w.putwin(f, 1)",
                    "w.putwin(file=f)", "w.putwin(object())", "w.putwin('x')", "w.putwin(sys.stdout)"):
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
