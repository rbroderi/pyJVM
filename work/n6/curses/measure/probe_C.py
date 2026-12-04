# N6 curses probe C: window creation, geometry and output (tickets 3 and 4: the core methods and the 46 output methods).
# Case shape of plan 2.2. Read-back through inch / instr / getbkgd / is_linetouched / getyx / getmaxyx.
import os
print(os.name)
if os.name == "posix":
    from probe_util import *
    begin()
    try:
        import curses, _curses, io
        NS.update(curses=curses, _curses=_curses, io=io)
        DEFS = '''
def fill(win):
    h, wd = win.getmaxyx()
    for y in range(h):
        win.addstr(y, 0, str(y % 10) * (wd - 1 if y == h - 1 else wd))
def dump(win):
    h, wd = win.getmaxyx()
    return [win.instr(y, 0, wd).decode("utf-8", "replace") for y in range(h)]
'''
        exec(DEFS, NS)
        x("stdscr = _curses.initscr()")
        x("_curses.start_color()")

        def rows(title, stmts):
            section(title)
            for s in stmts:
                x(s)

        rows("C1 geometry", [
            "stdscr.getmaxyx()", "stdscr.getyx()", "stdscr.getbegyx()", "stdscr.getparyx()",
            "w = _curses.newwin(10, 30, 2, 3)", "w.getmaxyx()", "w.getbegyx()", "w.getparyx()", "w.getyx()",
            "_curses.newwin(500, 500, 2, 3).getmaxyx()", "_curses.newwin(0, 0).getmaxyx()", "_curses.newwin(0, 5, 2, 2).getmaxyx()",
            "_curses.newwin(5, 0, 2, 2).getmaxyx()", "_curses.newwin(5, 5, 100, 100)", "_curses.newwin(-1, 5)", "_curses.newwin(5, -1)",
            "_curses.newwin()", "_curses.newwin(1)", "_curses.newwin(1, 2, 3)", "_curses.newwin(1, 2, 3, 4, 5)", "_curses.newwin('a', 1)",
            "_curses.newwin(1, 2, 3, 4).getbegyx()", "_curses.newwin(1, 2, -1, 0)", "_curses.newwin(2**40, 1)",
            "p = _curses.newpad(10, 40)", "p.getmaxyx()", "p.getbegyx()", "_curses.newpad(0, 0)", "_curses.newpad(-1, 5)", "_curses.newpad(500, 500).getmaxyx()",
            "_curses.newpad(1)", "_curses.newpad(1, 2, 3)",
            "s = w.subwin(4, 10, 3, 5)", "s.getbegyx()", "s.getparyx()", "s.getmaxyx()",
            "s2 = w.subwin(2, 3)", "s2.getbegyx()", "s2.getparyx()", "s2.getmaxyx()",
            "d = w.derwin(4, 10, 1, 2)", "d.getbegyx()", "d.getparyx()", "d.getmaxyx()",
            "d2 = w.derwin(1, 2)", "d2.getbegyx()", "d2.getparyx()", "d2.getmaxyx()",
            "w.subwin(100, 100, 0, 0)", "w.derwin(100, 100, 0, 0)", "w.subwin(1)", "w.subwin(1, 2, 3)", "w.derwin(1, 2, 3)", "w.derwin(1, 2, 3, 4, 5)",
            "sp = p.subpad(3, 5, 1, 1)", "sp.getbegyx()", "sp.getmaxyx()", "p.subpad(100, 100, 0, 0)",
            "type(w).__name__", "w.encoding", "w.encoding = 'ascii'", "w.encoding", "w.encoding = 5", "del w.encoding", "w.encoding = 'utf-8'",
            "w.zzz = 1", "w.__dict__", "repr(w)[:24]", "w == w", "hash(w) == hash(w)", "bool(w)", "w.__class__.__name__",
        ])
        rows("C2 addstr addnstr addch", [
            "w = _curses.newwin(10, 30, 2, 3)",
            "w.addstr('hello')", "w.getyx()", "w.instr(0, 0, 5)", "w.inch(0, 0)",
            "w.addstr(1, 2, 'abc\\u00e9\\u4e2d')", "w.getyx()", "w.instr(1, 2, 6)", "w.inch(1, 2)", "w.inch(1, 5)", "w.inch(1, 6)", "w.instr(1, 0, 12)",
            "w.addstr(2, 0, b'bytes')", "w.instr(2, 0, 5)", "w.addstr(3, 0, 'attr', _curses.A_BOLD)", "w.inch(3, 0) == (ord('a') | _curses.A_BOLD)",
            "w.addstr(4, 0, 'x', _curses.A_UNDERLINE | _curses.A_REVERSE)", "w.inch(4, 0) & _curses.A_ATTRIBUTES == _curses.A_UNDERLINE | _curses.A_REVERSE",
            "w.addstr(1, 1, 5)", "w.addstr(1, 1, None)", "w.addstr(1, 1, 'a\\0b')", "w.addstr(1, 1, b'a\\0b')", "w.addstr()", "w.addstr(1)",
            "w.addstr(1, 2)", "w.addstr(1, 2, 'a', 1, 2)", "w.addstr(999, 0, 'x')", "w.addstr(-1, 0, 'x')", "w.addstr(0, 999, 'x')",
            "w.addstr(0, 0, 'x' * 500)", "w.getyx()", "w.addstr(9, 0, 'y' * 29)", "w.addstr(9, 29, 'z')", "w.addstr(9, 28, 'zz')",
            "w.addstr(0, 0, '\\ud800')", "w.addstr(0, 0, 'a', 2**40)", "w.addstr('q', 1.5)",
            "w.addnstr('hello', 3)", "w.addnstr(1, 1, 'hello', 2)", "w.instr(1, 1, 3)", "w.addnstr('x', -1)", "w.addnstr(b'bytes', 2)",
            "w.addnstr('x')", "w.addnstr('x', 'y')", "w.addnstr(1, 1, 'abc', 0)", "w.addnstr(999, 0, 'x', 1)", "w.addnstr(0, 0, 'a\\0b', 3)",
            "w.addch(5, 5, 65 | _curses.A_BOLD)", "w.inch(5, 5) == (65 | _curses.A_BOLD)", "w.addch('a')", "w.addch(b'a')", "w.addch(66)", "w.addch(5, 6, 'c')",
            "w.instr(5, 5, 3)", "w.addch('ab')", "w.addch(b'ab')", "w.addch('')", "w.addch(1.5)", "w.addch(None)", "w.addch(2**40)", "w.addch(-1)",
            "w.addch(5, 7, '\\u00e9')", "w.addch(5, 8, '\\u4e2d')", "w.getyx()", "w.addch(5, 9, 'a', _curses.A_BOLD)", "w.inch(5, 9) == (97 | _curses.A_BOLD)",
            "w.addch(999, 0, 'x')", "w.addch(0, 999, 'x')", "w.addch()", "w.addch(1, 2)", "w.addch(1, 2, 'a', 1, 2)", "w.addch(5, 10, 'a', 'b')",
            "w.addch(0, 0, _curses.ACS_ULCORNER)", "w.inch(0, 0) == _curses.ACS_ULCORNER", "w.addch(0, 1, 0x80)", "w.inch(0, 1)", "w.addch(0, 2, 255)",
            "w.addch(0, 3, 256)", "w.addch(0, 4, '\\n')", "w.addch(0, 5, '\\t')", "w.getyx()", "w.addch(0, 6, '\\x01')", "w.inch(0, 6)",
            "w.echochar('e')", "w.echochar(65 | _curses.A_BOLD)", "w.echochar('ab')", "w.echochar()", "w.echochar(b'z')", "w.echochar('\\u00e9')",
            "w.echochar(1, 2, 'a')",
        ])
        rows("C3 move getyx erase family", [
            "w = _curses.newwin(6, 20, 1, 2)", "fill(w)", "dump(w)",
            "w.move(3, 4)", "w.getyx()", "w.move(-1, -1)", "w.move(100, 100)", "w.move(6, 0)", "w.move(5, 19)", "w.move(0, 20)", "w.move('a', 1)",
            "w.move(1)", "w.move()", "w.move(1, 2, 3)", "w.move(1.5, 2)", "w.move(2**40, 0)",
            "w.move(1, 5)", "w.clrtoeol()", "dump(w)", "w.getyx()", "w.move(3, 10)", "w.clrtobot()", "dump(w)",
            "w.erase()", "dump(w)", "w.getyx()", "fill(w)", "w.clear()", "dump(w)", "w.getyx()",
            "w.erase(1)", "w.clear(1)", "w.clrtobot(1)", "w.clrtoeol(1)",
            "fill(w)", "w.move(0, 0)", "w.deleteln()", "dump(w)", "w.insertln()", "dump(w)", "w.insdelln(2)", "dump(w)", "w.insdelln(-2)", "dump(w)",
            "w.insdelln(0)", "w.insdelln('a')", "w.insdelln()", "w.deleteln(1)", "w.insertln(1)",
            "fill(w)", "w.move(1, 3)", "w.delch()", "w.instr(1, 0, 8)", "w.delch(2, 2)", "w.instr(2, 0, 8)", "w.delch(100, 100)", "w.delch(1, 2, 3)", "w.delch('a')",
            "w.insch('X')", "w.instr(1, 0, 8)", "w.insch(2, 2, 'Y', _curses.A_BOLD)", "w.inch(2, 2) == (89 | _curses.A_BOLD)", "w.insch(b'b')", "w.insch(66)",
            "w.insch('\\u00e9')", "w.insch(100, 100, 'x')", "w.insch()", "w.insch('ab')", "w.insch(1, 2)", "w.insch(1, 2, 'a', 1, 2)",
            "w.insstr('abc')", "w.insstr(3, 0, 'xyz')", "w.instr(3, 0, 6)", "w.insstr(3, 0, 'xyz', _curses.A_BOLD)", "w.insstr(b'by')", "w.insstr(5)",
            "w.insstr('a\\0b')", "w.insstr()", "w.insstr(100, 0, 'x')", "w.insstr(1, 2)", "w.insstr('\\u4e2d')",
            "w.insnstr('abcdef', 3)", "w.insnstr(4, 0, 'abcdef', 2)", "w.instr(4, 0, 4)", "w.insnstr(4, 0, 'abcdef', 2, _curses.A_BOLD)", "w.insnstr('x', -1)",
            "w.insnstr('x')", "w.insnstr()", "w.insnstr(100, 0, 'x', 1)", "w.insnstr(b'xy', 1)",
        ])
        rows("C4 inch instr", [
            "w = _curses.newwin(6, 20, 1, 2)", "fill(w)",
            "w.inch()", "w.inch(1, 1)", "w.inch(1)", "w.inch(100, 100)", "w.inch(-1, 0)", "w.inch(1, 2, 3)", "w.inch('a', 1)",
            "w.instr()", "w.instr(3)", "w.instr(1, 1)", "w.instr(1, 1, 3)", "w.instr(1, 1, 0)", "w.instr(1, 1, -1)", "w.instr(1, 1, 1000)",
            "w.instr(100, 100)", "w.instr(-1, 0)", "w.instr(1, 1, 3, 4)", "w.instr('a')", "w.instr(2**40)", "w.instr(1, 'a')",
            "w.move(2, 3)", "w.instr(4)", "w.inch()", "type(w.instr(0, 0, 3)).__name__",
            "w.addstr(0, 0, 'a\\u00e9z')", "w.instr(0, 0, 4)", "w.instr(0, 0, 3)", "w.instr(0, 0, 2)", "w.instr(0, 0, 1)",
            "w.addstr(1, 0, '\\u4e2d\\u6587')", "w.instr(1, 0, 4)", "w.instr(1, 0, 3)", "w.inch(1, 0)", "w.inch(1, 1)", "w.inch(1, 2)",
        ])
        rows("C5 refresh noutrefresh pads doupdate", [
            "w = _curses.newwin(6, 20, 1, 2)", "p = _curses.newpad(10, 40)", "fill(w)",
            "w.refresh()", "w.noutrefresh()", "_curses.doupdate()", "w.refresh(0, 0, 0, 0, 3, 3)", "w.noutrefresh(0, 0, 0, 0, 3, 3)",
            "w.refresh(1)", "w.refresh(1, 2)", "w.noutrefresh(1)", "stdscr.refresh()", "stdscr.noutrefresh()",
            "p.refresh()", "p.noutrefresh()", "p.refresh(0, 0, 0, 0, 3, 3)", "p.noutrefresh(0, 0, 0, 0, 3, 3)", "p.refresh(0, 0, 0, 0, 50, 50)",
            "p.refresh(0, 0, 0, 0, 3)", "p.refresh(0, 0, 0, 0, 3, 3, 3)", "p.refresh(0, 0, 0, 0, 'a', 3)", "p.refresh(-1, 0, 0, 0, 3, 3)",
            "p.noutrefresh(0, 0, 0, 0, 50, 50)", "p.noutrefresh(0, 0, 0, 0, 3)", "p.refresh(0, 0, 5, 5, 3, 3)",
            "sp = p.subpad(3, 5, 1, 1)", "sp.refresh(0, 0, 0, 0, 2, 2)", "sp.refresh()",
            "w.redrawwin()", "w.redrawln(0, 2)", "w.redrawln(0)", "w.redrawln(0, 100)", "w.redrawln(-1, 2)", "w.redrawln('a', 2)", "w.redrawwin(1)",
            "_curses.doupdate(1)",
            "w.touchwin()", "w.is_wintouched()", "w.untouchwin()", "w.is_wintouched()", "w.touchline(0, 2)", "w.is_linetouched(0)", "w.is_linetouched(5)",
            "w.is_linetouched(3)", "w.is_linetouched(100)", "w.is_linetouched(-1)", "w.is_linetouched()", "w.is_linetouched('a')",
            "w.touchline(0, 2, False)", "w.is_linetouched(0)", "w.touchline(0, 2, True)", "w.is_linetouched(1)", "w.touchline(0)", "w.touchline(100, 2)",
            "w.touchline(0, 100)", "w.touchline()", "w.touchline(0, 1, 2, 3)", "w.touchwin(1)", "w.untouchwin(1)", "w.is_wintouched(1)",
            "w.refresh()", "w.is_wintouched()", "w.is_linetouched(0)",
        ])
        rows("C6 attributes and background", [
            "w = _curses.newwin(6, 20, 1, 2)",
            "w.attron(_curses.A_BOLD)", "w.addch(0, 0, 'a')", "w.inch(0, 0) == (97 | _curses.A_BOLD)", "w.attroff(_curses.A_BOLD)", "w.addch(0, 1, 'b')", "w.inch(0, 1)",
            "w.attrset(_curses.A_UNDERLINE)", "w.addch(0, 2, 'c')", "w.inch(0, 2) == (99 | _curses.A_UNDERLINE)", "w.attrset(0)", "w.attrset(2**40)", "w.attron('a')", "w.attroff()",
            "w.attron(1.5)", "w.attrset(_curses.A_BOLD, 1)", "w.attron(-1)", "w.attroff(2**70)",
            "w.standout()", "w.addch(1, 0, 'a')", "w.inch(1, 0) == (97 | _curses.A_STANDOUT)", "w.standend()", "w.addch(1, 1, 'b')", "w.inch(1, 1)", "w.standout(1)", "w.standend(1)",
            "w.bkgd(' ', _curses.A_BOLD)", "w.getbkgd() == (32 | _curses.A_BOLD)", "w.bkgd('x')", "w.getbkgd()", "w.bkgd(b'y')", "w.getbkgd()", "w.bkgd(65, _curses.A_REVERSE)",
            "w.getbkgd() == (65 | _curses.A_REVERSE)", "w.bkgd('\\u00e9')", "w.getbkgd()", "w.bkgd('ab')", "w.bkgd()", "w.bkgd(1.5)", "w.bkgd(' ', 'a')", "w.bkgd(' ', 1, 2)",
            "w.bkgdset(' ', _curses.A_BOLD)", "w.getbkgd() == (32 | _curses.A_BOLD)", "w.bkgdset('z')", "w.getbkgd()", "w.bkgdset(b'q')", "w.getbkgd()", "w.bkgdset('\\u00e9')",
            "w.getbkgd()", "w.bkgdset('ab')", "w.bkgdset()", "w.bkgdset(1.5)", "w.bkgd(0)", "w.getbkgd()", "w.getbkgd(1)",
            "w.addstr(2, 0, 'chgat test')", "w.chgat(2, 0, 4, _curses.A_BOLD)", "w.inch(2, 0) == (ord('c') | _curses.A_BOLD)", "w.inch(2, 4)",
            "w.chgat(_curses.A_UNDERLINE)", "w.chgat(2, 0, _curses.A_REVERSE)", "w.chgat(2, 0, 3, _curses.A_BOLD, 7)", "w.chgat(2, 0, 3, _curses.A_BOLD | _curses.color_pair(1))",
            "w.chgat(3, 0, 3)", "w.chgat()", "w.chgat(1, 2, 3, 4, 5)", "w.chgat(100, 0, 3, 1)", "w.chgat('a')", "w.chgat(2, 0, -1, _curses.A_BOLD)", "w.chgat(2, 0, 1000, _curses.A_BOLD)",
            "w.chgat(1, 2, 3, 4, 5, 6)", "w.chgat(1, 2)",
            "w.border()", "w.border(0, 0, 0, 0, 0, 0, 0, 0)", "w.border('|', '|', '-', '-', '+', '+', '+', '+')", "w.inch(0, 0)", "w.inch(0, 5)", "w.inch(3, 0)",
            "w.border(b'|')", "w.border(_curses.ACS_VLINE, _curses.ACS_VLINE, _curses.ACS_HLINE, _curses.ACS_HLINE)", "w.inch(0, 0)", "w.inch(0, 5) == _curses.ACS_HLINE",
            "w.border('ab')", "w.border(1.5)", "w.border(1, 2, 3, 4, 5, 6, 7, 8, 9)", "w.border('\\u00e9')", "w.inch(0, 0)", "w.border(None)",
            "w.box()", "w.box(0, 0)", "w.box('|', '-')", "w.inch(0, 0)", "w.box('ab', '-')", "w.box(1)", "w.box(1, 2, 3)", "w.box(b'|', b'-')", "w.box('\\u00e9', '\\u00e9')",
            "w.hline('-', 5)", "w.hline(1, 1, '-', 5)", "w.instr(1, 0, 8)", "w.hline(2, 1, _curses.ACS_HLINE, 3)", "w.inch(2, 1) == _curses.ACS_HLINE", "w.hline(b'=', 3)",
            "w.hline('ab', 3)", "w.hline('-')", "w.hline()", "w.hline(100, 0, '-', 3)", "w.hline('-', -1)", "w.hline('-', 1000)", "w.hline('\\u00e9', 2)", "w.hline(0, 0, '-', 2, 3)",
            "w.vline('|', 3)", "w.vline(1, 1, '|', 3)", "w.inch(2, 1)", "w.vline(1, 5, _curses.ACS_VLINE, 2)", "w.inch(2, 5) == _curses.ACS_VLINE", "w.vline(b'!', 2)",
            "w.vline('ab', 3)", "w.vline('|')", "w.vline()", "w.vline(100, 0, '|', 3)", "w.vline('|', -1)", "w.vline('\\u00e9', 2)", "w.vline(0, 0, '|', 2, 3)",
        ])
        rows("C7 window flags and tree calls", [
            "w = _curses.newwin(6, 20, 1, 2)",
            "w.clearok(True)", "w.clearok(0)", "w.clearok()", "w.clearok('a')", "w.clearok(1, 2)", "w.idcok(False)", "w.idcok(True)", "w.idcok()", "w.idlok(True)", "w.idlok(False)",
            "w.idlok()", "w.immedok(True)", "w.immedok(False)", "w.immedok()", "w.leaveok(True)", "w.leaveok(False)", "w.leaveok()", "w.scrollok(True)", "w.scrollok(False)",
            "w.scrollok()", "w.scrollok('x')", "w.syncok(True)", "w.syncok(False)", "w.syncok()", "w.keypad(True)", "w.nodelay(True)", "w.nodelay(False)", "w.notimeout(True)",
            "w.notimeout(False)", "w.timeout(100)", "w.timeout(-1)", "w.timeout()", "w.timeout('x')",
            "w.scrollok(True)", "fill(w)", "w.scroll()", "dump(w)", "w.scroll(2)", "dump(w)", "w.scroll(-1)", "dump(w)", "w.scroll(0)", "w.scroll(1, 2)", "w.scroll('a')",
            "w.scrollok(False)", "w.scroll()", "w.scroll(1)", "w.scrollok(True)",
            "w.setscrreg(1, 3)", "w.move(3, 0)", "w.scroll()", "dump(w)", "w.setscrreg(0, 100)", "w.setscrreg(3, 1)", "w.setscrreg(-1, 2)", "w.setscrreg(1)", "w.setscrreg()", "w.setscrreg(0, 5)",
            "w.addstr(5, 0, 'abc')", "w.addstr(5, 19, 'z')",
            "p = _curses.newpad(10, 10)", "fill(p)", "q = p.subpad(3, 3, 2, 2)", "q.addstr(0, 0, 'ab')", "p.cursyncup()", "p.syncup()", "p.syncdown()", "q.cursyncup()", "q.syncup()", "q.syncdown()",
            "q.syncok(True)", "p.cursyncup(1)", "p.syncup(1)", "p.syncdown(1)",
            "w2 = _curses.newwin(6, 20, 1, 2)", "w2.resize(4, 10)", "w2.getmaxyx()", "w2.resize(8, 25)", "w2.getmaxyx()", "w2.resize(0, 0)", "w2.resize(-1, 5)", "w2.resize(1)", "w2.resize()",
            "w2.resize('a', 5)", "w2.resize(500, 500)", "w2.getmaxyx()", "w2.resize(5, 5)",
            "w2.mvwin(3, 4)", "w2.getbegyx()", "w2.mvwin(100, 100)", "w2.mvwin(-1, 0)", "w2.mvwin(1)", "w2.mvwin()", "w2.mvwin(0, 0)", "w2.getbegyx()",
            "w3 = _curses.newwin(10, 30, 2, 3)", "d = w3.derwin(4, 10, 1, 2)", "d.mvderwin(2, 3)", "d.getparyx()", "d.mvderwin(0, 0)", "d.getparyx()", "d.mvderwin(100, 100)", "d.mvderwin(1)",
            "w3.mvderwin(0, 0)", "stdscr.mvderwin(0, 0)", "d.mvwin(5, 5)", "d.getbegyx()", "s = w3.subwin(3, 5, 4, 6)", "s.mvwin(5, 7)", "s.getbegyx()", "s.getparyx()",
        ])
        rows("C8 overlay overwrite copywin putwin", [
            "a = _curses.newwin(5, 10, 0, 0)", "b = _curses.newwin(5, 10, 6, 0)", "fill(a)", "b.addstr(0, 0, 'xx yy')",
            "a.overlay(b)", "dump(b)", "b.erase()", "b.addstr(0, 0, 'xx  yy')", "a.overwrite(b)", "dump(b)",
            "a.overlay(b, 0, 0, 0, 0, 2, 3)", "a.overwrite(b, 1, 1, 1, 1, 3, 4)", "dump(b)", "a.overlay(b, 0, 0, 0, 0, 100, 100)", "a.overwrite(b, 0, 0, 0, 0, 100, 100)",
            "a.overlay(b, 0, 0, 0, 0)", "a.overlay(b, 0, 0, 0, 0, 1, 1, 1)", "a.overlay()", "a.overlay(5)", "a.overlay(b, 'a', 0, 0, 0, 1, 1)", "a.overwrite()", "a.overwrite(5)",
            "a.overwrite(b, 0, 0, 0, 0)", "a.overlay(b, -1, 0, 0, 0, 1, 1)", "a.overlay(a)", "a.overwrite(a)",
            "bio = io.BytesIO()", "a.putwin(bio)", "len(bio.getvalue()) > 0", "type(bio.getvalue()).__name__", "a.putwin()", "a.putwin(5)", "a.putwin(None)",
            "a.putwin(io.StringIO())", "a.putwin(open(os.devnull, 'rb'))",
            "c = _curses.getwin(io.BytesIO(bio.getvalue()))", "type(c).__name__", "c.getmaxyx()", "dump(c) == dump(a)", "_curses.getwin(io.BytesIO(b'garbage'))", "_curses.getwin(io.BytesIO(b''))",
            "_curses.getwin(5)", "_curses.getwin()", "_curses.getwin(io.StringIO('x'))",
        ])
        rows("C9 stdscr and pad specifics", [
            "stdscr.erase()", "stdscr.addstr(0, 0, 'top')", "stdscr.instr(0, 0, 3)", "stdscr.getyx()", "stdscr.move(23, 79)", "stdscr.addch(23, 79, 'x')", "stdscr.inch(23, 79)",
            "stdscr.addstr(23, 78, 'ab')", "stdscr.getyx()", "stdscr.scrollok(True)", "stdscr.addstr(23, 79, 'yz')", "stdscr.getyx()", "stdscr.insertln()",
            "p = _curses.newpad(5, 5)", "p.addstr(0, 0, 'padpad')", "p.getyx()", "p.instr(0, 0, 5)", "p.addstr(4, 4, 'z')", "p.addstr(5, 0, 'x')",
            "p.erase()", "p.refresh(0, 0, 0, 0, 2, 2)", "p.noutrefresh(0, 0, 0, 0, 2, 2)", "_curses.doupdate()",
            "_curses.endwin()", "_curses.isendwin()", "stdscr.refresh()", "_curses.isendwin()", "stdscr.addstr(0, 0, 'after endwin')", "stdscr.instr(0, 0, 5)",
        ])
    finally:
        end()
else:
    from probe_util import winrows
    winrows()
