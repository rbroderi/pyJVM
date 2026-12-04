# N6 curses probe A: module surface (names by kind from fixed lists, integers, type rules, "must call" rows).
# Runs under CPython (reference) and, later, pyJVM; Windows lanes print the ImportError rows only (case shape of plan 2.2).
import os
print(os.name)
if os.name == "posix":
    from probe_util import *
    begin()
    try:
        import curses, _curses
        NS.update(curses=curses, _curses=_curses, io=__import__("io"))
        T2 = "setupterm tigetflag tigetnum tigetstr tparm putp".split()
        T3 = "initscr endwin isendwin newwin newpad doupdate update_lines_cols".split()
        T5 = "ungetch unget_wch halfdelay flushinp typeahead has_key keyname unctrl getmouse ungetmouse mousemask mouseinterval".split()
        T6 = ("assume_default_colors baudrate beep can_change_color cbreak color_content color_pair curs_set def_prog_mode "
              "def_shell_mode delay_output echo erasechar filter flash get_escdelay get_tabsize getsyx getwin has_colors "
              "has_extended_color_support has_ic has_il init_color init_pair intrflush is_term_resized killchar longname meta "
              "napms nl nocbreak noecho nonl noqiflush noraw pair_content pair_number qiflush raw reset_prog_mode "
              "reset_shell_mode resetty resize_term resizeterm savetty set_escdelay set_tabsize setsyx start_color termattrs "
              "termname use_default_colors use_env").split()
        W3 = "addch addnstr addstr move getyx getbegyx getmaxyx getparyx refresh noutrefresh erase clear clrtobot clrtoeol inch instr derwin subwin subpad".split()
        W4 = ("attroff attron attrset bkgd bkgdset border box chgat clearok cursyncup delch deleteln echochar getbkgd hline "
              "idcok idlok immedok insch insdelln insertln insnstr insstr is_linetouched is_wintouched leaveok mvderwin mvwin "
              "overlay overwrite putwin redrawln redrawwin resize scroll scrollok setscrreg standend standout syncdown syncok "
              "syncup touchline touchwin untouchwin vline").split()
        W5 = "get_wch getch getkey getstr keypad nodelay notimeout timeout enclose".split()
        A_NAMES = ("A_ALTCHARSET A_ATTRIBUTES A_BLINK A_BOLD A_CHARTEXT A_COLOR A_DIM A_HORIZONTAL A_INVIS A_ITALIC A_LEFT A_LOW "
                   "A_NORMAL A_PROTECT A_REVERSE A_RIGHT A_STANDOUT A_TOP A_UNDERLINE A_VERTICAL").split()
        COLORS = ["COLOR_" + c for c in "BLACK RED GREEN YELLOW BLUE MAGENTA CYAN WHITE".split()]
        BUTTONS = (["BUTTON%d_%s" % (b, k) for b in (1, 2, 3, 4, 5) for k in
                    "PRESSED RELEASED CLICKED DOUBLE_CLICKED TRIPLE_CLICKED".split()] + ["BUTTON_SHIFT", "BUTTON_CTRL", "BUTTON_ALT"])
        FIXED = ["ERR", "OK"] + A_NAMES + COLORS + BUTTONS + ["ALL_MOUSE_EVENTS", "REPORT_MOUSE_POSITION"]
        NS.update(T2=T2, T3=T3, T5=T5, T6=T6, W3=W3, W4=W4, W5=W5, FIXED=FIXED)
        section("A1 names before setupterm")
        x("len(dir(_curses))")
        x("sum(1 for v in vars(_curses).values() if type(v) is int)", "integer count")
        x("len(FIXED)")
        names("T2 functions", "_curses", T2)
        names("T3 functions", "_curses", T3)
        names("T5 functions", "_curses", T5)
        names("T6 functions", "_curses", T6)
        names("window T3 methods", "_curses.window", W3)
        names("window T4 methods", "_curses.window", W4)
        names("window T5 methods", "_curses.window", W5)
        x("len(T2 + T3 + T5 + T6)", "function list length")
        x("len(W3 + W4 + W5)", "window method list length")
        x("sorted(n for n in dir(_curses.window) if not n.startswith('__') and n not in W3 + W4 + W5)", "window other names")
        x("sorted(n for n in dir(_curses) if not n.startswith('__') and not callable(getattr(_curses, n)) and type(getattr(_curses, n)) is not int)",
          "non-callable non-int names")
        x("sorted(n for n in dir(_curses) if not n.startswith('__') and callable(getattr(_curses, n)) and n not in T2 + T3 + T5 + T6)",
          "other callables")
        x("hasattr(_curses, '_C_API')", "_C_API")
        x("hasattr(_curses, 'assume_default_colors')", "assume_default_colors")
        x("{n: getattr(_curses, n) for n in FIXED}", "fixed integers")
        x("sorted(n for n, v in vars(_curses).items() if type(v) is int and n not in FIXED and not n.startswith('KEY_'))",
          "integers outside FIXED and KEY_")
        x("(_curses.KEY_MIN, _curses.KEY_MAX)")
        x("sum(1 for n in vars(_curses) if n.startswith('KEY_') and n not in ('KEY_MIN', 'KEY_MAX'))", "KEY_ names")
        x("sorted((n, v) for n, v in vars(_curses).items() if n.startswith('KEY_'))", "KEY_ dictionary")
        x("[hasattr(_curses, n) for n in ('LINES', 'COLS', 'COLORS', 'COLOR_PAIRS', 'ACS_ULCORNER')]", "published names before initscr")
        section("A2 type rules")
        x("(_curses.window.__name__, _curses.window.__module__, _curses.window.__qualname__)")
        x("'__module__' in _curses.window.__dict__")
        x("repr(_curses.window)")
        x("_curses.window()")
        x("class W(_curses.window): pass")
        x("_curses.window.zzz = 1")
        x("type(_curses.window.encoding).__name__", "encoding descriptor type")
        x("(_curses.error.__name__, _curses.error.__module__, _curses.error.__mro__ == (_curses.error, Exception, BaseException, object))")
        x("_curses.error('x').args")
        x("(_curses.version, _curses.__version__, type(_curses.version).__name__)")
        x("(type(_curses.ncurses_version).__name__, type(_curses.ncurses_version).__module__, len(_curses.ncurses_version), "
          "[type(v).__name__ for v in _curses.ncurses_version])", "ncurses_version type")
        x("type(_curses.ncurses_version).__mro__[1].__name__", "ncurses_version base")
        x("_curses.ncurses_version.__class__.__name__")
        x("tuple(_curses.ncurses_version) == (_curses.ncurses_version.major, _curses.ncurses_version.minor, _curses.ncurses_version.patch)")
        x("(type(_curses.initscr).__name__, _curses.initscr.__module__, _curses.initscr.__name__, _curses.initscr.__qualname__)")
        x("(type(_curses.setupterm).__name__, _curses.setupterm.__module__)")
        x("{n: getattr(_curses, n).__module__ for n in T2 + T3 + T5 + T6 if getattr(getattr(_curses, n), '__module__', None) != '_curses'}",
          "functions with another __module__")
        x("_curses.initscr.__text_signature__")
        x("_curses.newwin.__text_signature__")
        x("_curses.tigetstr.__text_signature__")
        x("_curses.setupterm.__text_signature__")
        x("_curses.__name__")
        x("_curses.__spec__.name")
        x("_curses.__spec__.origin")
        x("'_curses' in sys.builtin_module_names")
        x("'_curses' in sys.stdlib_module_names")
        x("'_curses_panel' in sys.stdlib_module_names")
        x("__import__('_curses') is _curses")
        x("type(_curses)")
        section("A3 must-call rows before setupterm and initscr")
        x("_curses.tigetstr('cup')")
        x("_curses.tigetflag('am')")
        x("_curses.tigetnum('colors')")
        x("_curses.tparm(b'x')")
        BEFORE = ["newwin(5, 5)", "newwin(5, 5, 1, 1)", "newpad(5, 5)", "color_pair(1)", "endwin()", "isendwin()", "termname()",
                  "baudrate()", "has_colors()", "keyname(65)", "unctrl(65)", "napms(1)", "getwin(None)", "doupdate()", "beep()",
                  "flash()", "cbreak()", "cbreak(False)", "nocbreak()", "echo()", "echo(False)", "noecho()", "nl()", "nl(False)",
                  "nonl()", "raw()", "raw(False)", "noraw()", "curs_set(1)", "def_prog_mode()", "def_shell_mode()",
                  "reset_prog_mode()", "reset_shell_mode()", "savetty()", "resetty()", "delay_output(1)", "erasechar()",
                  "flushinp()", "getmouse()", "getsyx()", "halfdelay(1)", "has_ic()", "has_il()", "has_key(65)",
                  "intrflush(True)", "is_term_resized(24, 80)", "longname()", "meta(True)", "mouseinterval(10)",
                  "mousemask(0)", "noqiflush()", "qiflush()", "qiflush(False)", "pair_content(1)", "pair_number(1)",
                  "resize_term(24, 80)", "resizeterm(24, 80)", "setsyx(0, 0)", "start_color()", "termattrs()", "typeahead(0)",
                  "unget_wch('a')", "ungetch(65)", "ungetmouse(0, 0, 0, 0, 0)", "use_default_colors()",
                  "can_change_color()", "color_content(1)", "init_color(1, 0, 0, 0)", "init_pair(1, 1, 1)"]
        for c in BEFORE:
            x("_curses." + c)
        if hasattr(_curses, "assume_default_colors"):
            x("_curses.assume_default_colors(-1, -1)")
        section("A4 locale of the process (reference: LC_CTYPE only)")
        x("__import__('locale').setlocale(__import__('locale').LC_CTYPE)", "LC_CTYPE")
        x("[__import__('locale').setlocale(c) for c in (__import__('locale').LC_COLLATE, __import__('locale').LC_TIME, __import__('locale').LC_NUMERIC, __import__('locale').LC_MONETARY, __import__('locale').LC_MESSAGES)]",
          "other categories")
        x("__import__('locale').nl_langinfo(__import__('locale').CODESET)", "CODESET")
        section("A5 after initscr")
        x("stdscr = _curses.initscr()")
        x("type(stdscr).__name__")
        x("(_curses.LINES, _curses.COLS)")
        x("len(dir(_curses))", "len(dir(_curses)) after initscr")
        x("sum(1 for v in vars(_curses).values() if type(v) is int)", "integer count after initscr")
        x("sorted(n for n, v in vars(_curses).items() if type(v) is int and n not in FIXED and not n.startswith('KEY_'))",
          "integers outside FIXED and KEY_ after initscr")
        x("{n: type(getattr(_curses, n)).__name__ for n in vars(_curses) if n.startswith('ACS_')} == {n: 'int' for n in vars(_curses) if n.startswith('ACS_')}",
          "every ACS_ is an int")
        x("sum(1 for n in vars(_curses) if n.startswith('ACS_'))", "ACS_ names")
        x("sorted(n for n in vars(_curses) if n.startswith('ACS_'))", "ACS_ list")
        x("{n: getattr(_curses, n) for n in vars(_curses) if n.startswith('ACS_')}", "ACS_ values")
        x("(_curses.ACS_ULCORNER, _curses.ACS_HLINE)")
        x("[hasattr(_curses, n) for n in ('COLORS', 'COLOR_PAIRS')]", "COLORS before start_color")
        x("stdscr.encoding")
        x("_curses.termname()")
        x("_curses.longname()")
        x("stdscr2 = _curses.initscr()")
        x("stdscr2 is stdscr", "second initscr is the same object")
        x("stdscr2.getmaxyx() == stdscr.getmaxyx()")
        x("len(dir(curses))", "len(dir(curses)) before curses.initscr")
        x("stdscr3 = curses.initscr()")
        x("stdscr3 is stdscr", "curses.initscr() is stdscr")
        x("(curses.LINES, curses.COLS)")
        x("len(dir(curses))", "len(dir(curses)) after curses.initscr")
        x("sum(1 for n in vars(curses) if n.startswith('ACS_'))", "curses.ACS_ names")
        x("curses.ACS_ULCORNER == _curses.ACS_ULCORNER")
        x("_curses.start_color()")
        x("(_curses.COLORS, _curses.COLOR_PAIRS)")
        x("len(dir(_curses))", "len(dir(_curses)) after start_color")
        x("_curses.endwin()")
        x("_curses.isendwin()")
    finally:
        end()
else:
    from probe_util import winrows
    winrows()
