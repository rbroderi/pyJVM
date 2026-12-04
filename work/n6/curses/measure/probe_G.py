# N6 curses probe G: the Lib/curses layer over _curses (ticket 10: wrapper, ascii, has_key, textpad, panel names).
# Case shape of plan 2.2. wrapper() is called with initscr already done by the probe prologue's own call order: the probe
# calls curses.wrapper directly, which runs initscr itself, so no row calls _curses.initscr() before it.
import os
print(os.name)
if os.name == "posix":
    from probe_util import *
    begin()
    try:
        import curses, _curses, curses.ascii, curses.has_key, curses.textpad, curses.panel, io
        NS.update(curses=curses, _curses=_curses, ascii=curses.ascii, hk=curses.has_key, tp=curses.textpad, io=io)

        def rows(title, stmts):
            section(title)
            for s in stmts:
                x(s)

        DEFS = '''
CALLS = []
def good(scr, *a, **k):
    CALLS.append(("good", type(scr).__name__, a, sorted(k)))
    CALLS.append(("state", _curses.isendwin(), curses.COLORS, curses.COLOR_PAIRS))
    CALLS.append(("keypad", scr.getbkgd()))
    return ("ret", a)
def bad(scr):
    raise ValueError("boom")
def interrupt(scr):
    raise KeyboardInterrupt
'''
        exec(DEFS, NS)
        rows("G1 names", [
            "sorted(n for n in dir(curses) if not n.startswith('_') and n not in dir(_curses))", "curses.wrapper.__module__", "curses.wrapper.__name__", "curses.version is _curses.version",
            "curses.__version__ is _curses.__version__", "curses.error is _curses.error", "curses.ACS_ULCORNER", "curses.KEY_UP == _curses.KEY_UP", "hasattr(curses, 'LINES')", "hasattr(curses, 'COLORS')",
            "sorted(n for n in dir(curses.ascii) if not n.startswith('_'))", "sorted(n for n in dir(curses.textpad) if not n.startswith('_'))", "sorted(n for n in dir(curses.has_key) if not n.startswith('_'))",
            "[n for n in dir(curses.panel) if not n.startswith('_')]", "curses.panel.__name__", "curses.__name__", "curses.__path__ == curses.__path__", "'curses.panel' in __import__('sys').modules",
        ])
        rows("G2 wrapper", [
            "curses.wrapper(good, 1, 2, k=3)", "CALLS", "curses.wrapper(good)", "_curses.isendwin()", "curses.wrapper(bad)", "_curses.isendwin()", "curses.wrapper(interrupt)", "_curses.isendwin()",
            "curses.wrapper()", "curses.wrapper(good, 1)", "curses.wrapper(5)", "_curses.isendwin()", "curses.wrapper(lambda s: s.getmaxyx())", "curses.wrapper(lambda s: (_curses.has_colors(), _curses.COLORS))",
            "curses.wrapper(lambda s: [hasattr(_curses, n) for n in ('COLORS', 'COLOR_PAIRS', 'LINES', 'COLS')])", "curses.wrapper(lambda s: (curses.LINES, curses.COLS))",
            "curses.wrapper(lambda s: s.getkey)", "curses.wrapper(lambda s: [s.getbkgd(), s.encoding])", "curses.wrapper(lambda s: _curses.isendwin())", "_curses.isendwin()", "curses.wrapper(good, 1)", "CALLS[-3:]",
            "curses.wrapper(lambda s: s.addstr('x') or s.instr(0, 0, 1))", "curses.wrapper(lambda s: (s.keypad(0), s.getbkgd())[1])",
        ])
        rows("G3 ascii", [
            "[curses.ascii.isalpha(c) for c in ('a', 'A', '1', ' ', 97, 65, 49)]", "[curses.ascii.isdigit(c) for c in ('a', '1', 49, 97)]", "[curses.ascii.isalnum(c) for c in ('a', '1', '_', 97)]",
            "[curses.ascii.isupper(c) for c in ('a', 'A', 65)]", "[curses.ascii.islower(c) for c in ('a', 'A', 97)]", "[curses.ascii.isspace(c) for c in (' ', '\\t', '\\n', 'a', 32)]",
            "[curses.ascii.ispunct(c) for c in ('!', 'a', ' ', 33)]", "[curses.ascii.isprint(c) for c in ('a', ' ', '\\x01', 127, 32)]", "[curses.ascii.isgraph(c) for c in ('a', ' ', '\\x01', 126)]",
            "[curses.ascii.iscntrl(c) for c in ('a', '\\x01', 127, 0, 31, 32)]", "[curses.ascii.isctrl(c) for c in ('a', '\\x01', 1, 31, 32)]", "[curses.ascii.isascii(c) for c in ('a', '\\xe9', 127, 128)]",
            "[curses.ascii.ismeta(c) for c in ('a', '\\xe9', 127, 128, 255)]", "[curses.ascii.isblank(c) for c in (' ', '\\t', 'a', 9)]", "[curses.ascii.isxdigit(c) for c in ('a', 'g', 'F', '9', 70)]",
            "[curses.ascii.ascii(c) for c in ('a', 200, 'a')]", "[curses.ascii.ctrl(c) for c in ('a', 'A', '@', 1, 97, '?')]", "[curses.ascii.alt(c) for c in ('a', 97, 200)]",
            "[curses.ascii.unctrl(c) for c in ('a', '\\x01', 1, 127, 128, 129, 255, 32, '\\x7f', 200)]", "curses.ascii.unctrl('ab')", "curses.ascii.unctrl(256)", "curses.ascii.unctrl(-1)", "curses.ascii.isalpha('ab')",
            "curses.ascii.isalpha('')", "curses.ascii.isalpha(None)", "curses.ascii.ctrl('ab')", "curses.ascii.ctrl('')", "curses.ascii.alt('ab')", "curses.ascii.ascii('ab')", "curses.ascii.ascii(1.5)",
            "[curses.ascii.NUL, curses.ascii.ESC, curses.ascii.DEL, curses.ascii.SP, curses.ascii.TAB, curses.ascii.NL, curses.ascii.CR, curses.ascii.BS, curses.ascii.BEL]",
            "curses.ascii.controlnames[:5]", "len(curses.ascii.controlnames)", "type(curses.ascii.controlnames).__name__", "curses.ascii.controlnames[27]", "curses.ascii.controlnames[32]",
        ])
        rows("G4 has_key", [
            "len(hk._capability_names)", "hk._capability_names[_curses.KEY_UP]", "hk._capability_names[_curses.KEY_F1]", "hk.has_key(_curses.KEY_UP)", "hk.has_key(_curses.KEY_F1)", "hk.has_key(_curses.KEY_BACKSPACE)",
            "hk.has_key(-1)", "hk.has_key(97)", "hk.has_key('a')", "hk.has_key()", "hk.has_key(10**6)", "hk.has_key(None)",
            "_curses.has_key(_curses.KEY_UP)", "_curses.has_key(97)", "_curses.has_key(-1)", "_curses.has_key(10**6)", "_curses.has_key('a')", "_curses.has_key()", "_curses.has_key(2**40)",
            "_curses.has_key(1, 2)",
            "[hk.has_key(k) == bool(_curses.has_key(k)) for k in (_curses.KEY_UP, _curses.KEY_DOWN, _curses.KEY_LEFT, _curses.KEY_RIGHT, _curses.KEY_HOME, _curses.KEY_END, _curses.KEY_NPAGE, _curses.KEY_PPAGE, _curses.KEY_IC, _curses.KEY_DC, _curses.KEY_F1, _curses.KEY_F12, _curses.KEY_BTAB, _curses.KEY_MOUSE, _curses.KEY_RESIZE)]",
            "[_curses.has_key(k) for k in (_curses.KEY_UP, _curses.KEY_DOWN, _curses.KEY_LEFT, _curses.KEY_RIGHT, _curses.KEY_HOME, _curses.KEY_END, _curses.KEY_NPAGE, _curses.KEY_PPAGE, _curses.KEY_IC, _curses.KEY_DC, _curses.KEY_F1, _curses.KEY_F12, _curses.KEY_BTAB, _curses.KEY_MOUSE, _curses.KEY_RESIZE)]",
        ])
        x("scr = _curses.initscr()")
        x("_curses.start_color()")
        x("scr.keypad(True)")
        x("_curses.cbreak()")
        x("_curses.noecho()")
        rows("G5 textpad", [
            "tp.rectangle(scr, 0, 0, 4, 10)", "[scr.instr(y, 0, 11) for y in range(5)]", "[scr.inch(0, 0) == _curses.ACS_ULCORNER, scr.inch(0, 10) == _curses.ACS_URCORNER, scr.inch(4, 0) == _curses.ACS_LLCORNER, scr.inch(4, 10) == _curses.ACS_LRCORNER]",
            "scr.inch(0, 5) == _curses.ACS_HLINE", "scr.inch(2, 0) == _curses.ACS_VLINE", "tp.rectangle(scr, 6, 0, 6, 3)", "tp.rectangle(scr, 8, 0, 7, 3)", "tp.rectangle(scr, 0, 0, 100, 100)", "tp.rectangle(scr)", "tp.rectangle(5, 0, 0, 1, 1)",
            "win = _curses.newwin(1, 20, 10, 0)", "tb = tp.Textbox(win)", "tb.stripspaces", "tb.maxy", "tb.maxx", "tb.lastcmd", "type(tb.win) is type(win)", "tb.do_command(ord('h'))", "tb.do_command(ord('i'))",
            "tb.gather()", "tb.do_command(1)", "tb.do_command(5)", "tb.do_command(2)", "tb.do_command(6)", "tb.do_command(8)", "tb.gather()", "tb.do_command(11)", "tb.gather()", "tb.do_command(7)", "tb.do_command(10)",
            "tb.do_command(_curses.KEY_BACKSPACE)", "tb.do_command(_curses.KEY_LEFT)", "tb.do_command(_curses.KEY_RIGHT)", "tb.do_command(ord('x'))", "tb.do_command(12)", "tb.do_command(4)", "tb.do_command(15)", "tb.do_command(14)",
            "tb.do_command(16)", "tb.do_command(0)", "tb.do_command(21)", "tb.do_command(127)", "tb.do_command('z')", "tb.do_command(300)", "tb.gather()", "tb.lastcmd",
            "win.erase()", "tb2 = tp.Textbox(win, insert_mode=True)", "tb2.insert_mode", "[tb2.do_command(c) for c in (97, 98, 99, 1, 100)]", "tb2.gather()", "win.getyx()",
            "win.erase()", "tb3 = tp.Textbox(win)", "tb3.stripspaces = False", "[tb3.do_command(c) for c in (97, 98)]", "len(tb3.gather())", "tb3.gather()[:3]", "tb3.stripspaces = True", "tb3.gather()",
            "tp.Textbox()", "tp.Textbox(5)", "tp.Textbox(win, 1, 2)", "win.erase()", "feed(b'hi\\x07')", "tp.Textbox(win).edit()", "win.erase()", "feed(b'ab\\n')", "tp.Textbox(win).edit()", "win.erase()", "feed(b'xyz!')",
            "tp.Textbox(win).edit(lambda ch: 7 if ch == ord('!') else ch)", "win.erase()", "feed(b'q')", "tp.Textbox(win).edit(lambda ch: 7)",
        ])
        rows("G6 panel and end", [
            "curses.panel.new_panel(win).window() is win", "curses.panel.top_panel().window() is win", "curses.panel.update_panels()", "_curses.endwin()",
            "[n for n in ('has_key', 'ascii', 'panel', 'textpad') if hasattr(curses, n)]", "curses.has_key.has_key.__module__", "curses.textpad.Textbox.__module__", "curses.ascii.isalpha.__module__",
            "curses.panel.__file__ is not None", "curses.__file__ is not None",
        ])
    finally:
        end()
else:
    from probe_util import winrows
    winrows()
