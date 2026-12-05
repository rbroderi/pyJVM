# N6 curses ticket 2: the _curses module surface without a screen (names by kind from fixed lists, the 60 fixed integers,
# KEY_MIN / KEY_MAX and the KEY_* names, the error class, version, ncurses_version's type, the "must call setupterm()
# first" rows of the functions that exist from this ticket on, `import curses` on 3.13 and 3.14). Plan 2.2 case shape and pty prologue;
# never printed: terminal bytes, ncurses_version values, addresses, a whole dir(). Windows: the ImportError rows.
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
        import _curses
        NS.update(_curses=_curses, sys=sys)
        T2 = "setupterm tigetflag tigetnum tigetstr tparm putp".split()
        A_NAMES = ("A_ALTCHARSET A_ATTRIBUTES A_BLINK A_BOLD A_CHARTEXT A_COLOR A_DIM A_HORIZONTAL A_INVIS A_ITALIC A_LEFT "
                   "A_LOW A_NORMAL A_PROTECT A_REVERSE A_RIGHT A_STANDOUT A_TOP A_UNDERLINE A_VERTICAL").split()
        COLORS = ["COLOR_" + c for c in "BLACK RED GREEN YELLOW BLUE MAGENTA CYAN WHITE".split()]
        BUTTONS = (["BUTTON%d_%s" % (b, k) for b in (1, 2, 3, 4, 5)
                    for k in "PRESSED RELEASED CLICKED DOUBLE_CLICKED TRIPLE_CLICKED".split()]
                   + ["BUTTON_SHIFT", "BUTTON_CTRL", "BUTTON_ALT"])
        FIXED = ["ERR", "OK"] + A_NAMES + COLORS + BUTTONS + ["ALL_MOUSE_EVENTS", "REPORT_MOUSE_POSITION"]
        NS.update(T2=T2, FIXED=FIXED)
        # names by kind
        row("len(FIXED)")
        row("[n for n in T2 if not hasattr(_curses, n)]", "T2 functions missing")
        row("[(n, type(getattr(_curses, n)).__name__, getattr(_curses, n).__module__, getattr(_curses, n).__name__) for n in T2]",
            "T2 function kinds")
        row("sorted(n for n in ('error', 'version', '__version__', 'ncurses_version') if hasattr(_curses, n))", "data names")
        row("[hasattr(_curses, n) for n in ('LINES', 'COLS', 'COLORS', 'COLOR_PAIRS', 'ACS_ULCORNER')]",
            "published names before initscr")
        # integers
        row("{n: getattr(_curses, n) for n in FIXED}", "fixed integers")
        row("[type(getattr(_curses, n)).__name__ for n in FIXED] == ['int'] * 60", "fixed integers are int")
        row("list(n for n in vars(_curses) if n in FIXED) == FIXED", "fixed integers in insertion order")
        row("sum(1 for v in vars(_curses).values() if type(v) is int)", "integer count")
        row("sorted(n for n, v in vars(_curses).items() if type(v) is int and n not in FIXED and not n.startswith('KEY_'))",
            "integers outside FIXED and KEY_")
        row("(_curses.KEY_MIN, _curses.KEY_MAX)")
        row("sum(1 for n in vars(_curses) if n.startswith('KEY_') and n not in ('KEY_MIN', 'KEY_MAX'))", "KEY_ names")
        row("sorted((n, v) for n, v in vars(_curses).items() if n.startswith('KEY_'))", "KEY_ dictionary")
        row("[n for n in vars(_curses) if n.startswith('KEY_')][:3]", "first KEY_ names in insertion order")
        row("[n for n in vars(_curses) if n.startswith('KEY_')][-3:]", "last KEY_ names in insertion order")
        row("(_curses.KEY_F0, _curses.KEY_F12, _curses.KEY_F63, hasattr(_curses, 'KEY_F64'))")
        row("(_curses.KEY_RESIZE, _curses.KEY_MOUSE, _curses.KEY_BREAK, _curses.KEY_LEFT)")
        # error, version, ncurses_version
        row("(_curses.error.__name__, _curses.error.__module__, _curses.error.__qualname__)")
        row("_curses.error.__mro__ == (_curses.error, Exception, BaseException, object)", "error MRO")
        row("_curses.error('x').args")
        row("repr(_curses.error('x'))")
        row("issubclass(_curses.error, Exception) and not issubclass(_curses.error, OSError)")
        row("(_curses.version, _curses.__version__, type(_curses.version).__name__, _curses.version is _curses.__version__)")
        row("(type(_curses.ncurses_version).__name__, type(_curses.ncurses_version).__module__, len(_curses.ncurses_version), "
            "[type(v).__name__ for v in _curses.ncurses_version])", "ncurses_version type")
        row("type(_curses.ncurses_version).__mro__[1].__name__", "ncurses_version base")
        row("tuple(_curses.ncurses_version) == (_curses.ncurses_version.major, _curses.ncurses_version.minor, "
            "_curses.ncurses_version.patch)", "ncurses_version fields")
        row("_curses.ncurses_version >= (6, 1, 0)", "ncurses_version at least 6.1")
        row("type(_curses.ncurses_version).n_fields")
        # the module object
        row("(_curses.__name__, type(_curses).__name__)")
        row("'_curses' in sys.builtin_module_names")
        row("'_curses' in sys.stdlib_module_names")
        row("__import__('_curses') is _curses")
        # "must call setupterm() first" (the argument is parsed first: a bad argument is a TypeError even then)
        row("_curses.tigetstr('cup')")
        row("_curses.tigetflag('am')")
        row("_curses.tigetnum('colors')")
        row("_curses.tparm(b'x')")
        row("_curses.tparm(b'%p1%d', 1, 2, 3, 4, 5, 6, 7, 8, 9)")
        row("_curses.tigetstr(5)")
        row("_curses.tigetnum()")
        row("_curses.tparm('x')")
        row("_curses.tparm()")
        # the stdlib package on top of it. 3.13 and 3.14's Lib/curses/__init__.py only does `from _curses import *` at
        # import; 3.15's also reads _curses.initscr.__doc__ and _curses.start_color.__doc__. Ticket 3 provides initscr;
        # start_color comes with ticket 6, so on 3.15 these rows arrive with ticket 6.
        if sys.version_info < (3, 15):
            row("import curses")
            row("(curses.ERR, curses.OK, curses.A_BOLD, curses.KEY_LEFT, curses.version, curses.error is _curses.error)")
            row("curses.tigetstr is _curses.tigetstr")
            row("import curses.ascii")
            row("(curses.ascii.isalpha('a'), curses.ascii.ctrl('a'), curses.ascii.unctrl(1))")
            row("import curses.has_key")
            row("'curses.has_key' in sys.modules")
    finally:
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
