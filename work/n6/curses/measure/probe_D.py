# N6 curses probe D: input, keys, mouse (ticket 5: 9 window methods and 12 module functions).
# Case shape of plan 2.2. Keys are written to the pty master before the read they feed; cbreak, noecho, bounded timeouts.
import os
print(os.name)
if os.name == "posix":
    from probe_util import *
    begin()
    try:
        import curses, _curses
        NS.update(curses=curses, _curses=_curses)

        def rows(title, stmts):
            section(title)
            for s in stmts:
                x(s)

        x("stdscr = _curses.initscr()")
        x("_curses.cbreak()")
        x("_curses.noecho()")
        x("_curses.set_escdelay(25)")
        x("stdscr.keypad(True)")
        x("KUP = _curses.tigetstr('kcuu1')")
        x("KLEFT = _curses.tigetstr('kcub1')")
        x("KF1 = _curses.tigetstr('kf1')")
        rows("D1 getch getkey get_wch", [
            "stdscr.nodelay(True)", "stdscr.getch()", "stdscr.getkey()", "stdscr.get_wch()", "stdscr.nodelay(False)", "stdscr.timeout(2000)",
            "feed(b'a')", "stdscr.getch()", "feed(b'b')", "stdscr.getkey()", "feed('\\u00e9'.encode())", "stdscr.get_wch()", "feed('\\u00e9'.encode())", "stdscr.getch()",
            "stdscr.getch()", "feed('\\u4e2d'.encode())", "stdscr.get_wch()", "feed(b'\\x01')", "stdscr.getkey()", "feed(b'\\n')", "stdscr.getkey()", "feed(b'\\x7f')", "stdscr.getkey()",
            "feed(b'\\x7f')", "stdscr.getch()", "feed(b'\\t')", "stdscr.getkey()", "feed(b' ')", "stdscr.getkey()", "feed(b'\\x1b')", "stdscr.getch()", "feed(b'\\x1b')", "stdscr.getkey()",
            "feed(b'\\x1b')", "stdscr.get_wch()", "feed(b'\\r')", "stdscr.getch()", "feed(b'q')", "stdscr.get_wch()", "feed(b'7')", "stdscr.get_wch()", "feed(b'\\x04')", "stdscr.getch()",
            "feed(b'x')", "stdscr.getch(1, 2)", "stdscr.getyx()", "feed(b'x')", "stdscr.getkey(1, 3)", "stdscr.getyx()", "feed(b'x')", "stdscr.get_wch(1, 4)", "stdscr.getyx()",
            "stdscr.getch(100, 100)", "stdscr.getkey(100, 100)", "stdscr.get_wch(100, 100)", "stdscr.getch(1)", "stdscr.getch(1, 2, 3)", "stdscr.getkey(1)", "stdscr.get_wch(1)", "stdscr.getch('a', 1)",
            "stdscr.getch(-1, 0)",
            "stdscr.timeout(50)", "stdscr.getch()", "stdscr.getkey()", "stdscr.get_wch()", "stdscr.timeout(0)", "stdscr.getch()", "stdscr.getkey()", "stdscr.timeout(-1)",
            "stdscr.timeout(50)", "stdscr.timeout()", "stdscr.timeout('a')", "stdscr.timeout(1, 2)", "stdscr.nodelay()", "stdscr.nodelay(1, 2)", "stdscr.keypad()", "stdscr.keypad('x')",
            "stdscr.notimeout()", "stdscr.notimeout(True)", "stdscr.notimeout(False)",
        ])
        rows("D2 function keys", [
            "stdscr.timeout(2000)", "stdscr.keypad(True)", "feed(KUP)", "stdscr.getch() == _curses.KEY_UP", "feed(KUP)", "stdscr.getkey()", "feed(KUP)", "stdscr.get_wch() == _curses.KEY_UP",
            "feed(KLEFT)", "stdscr.getkey()", "feed(KF1)", "stdscr.getkey()", "feed(KF1)", "stdscr.getch() == _curses.KEY_F1", "feed(KUP + b'z')", "stdscr.getch()", "stdscr.getch()",
            "stdscr.keypad(False)", "feed(KUP)", "stdscr.getch()", "stdscr.getch()", "stdscr.getch()", "feed(KUP)", "stdscr.getkey()", "stdscr.getkey()", "stdscr.getkey()",
            "feed(KUP)", "stdscr.get_wch()", "stdscr.get_wch()", "stdscr.get_wch()", "stdscr.keypad(True)",
            "w = _curses.newwin(5, 20, 3, 3)", "w.timeout(2000)", "feed(b'w')", "w.getch()", "feed(KUP)", "w.getch()", "w.keypad(True)", "feed(KUP)", "w.getch() == _curses.KEY_UP",
            "feed(b'w')", "w.getkey(1, 1)", "w.getyx()", "w.getbegyx()", "feed(b'v')", "w.get_wch(2, 2)", "w.getyx()",
            "w.keypad(False)", "feed(KUP)", "w.getch()", "w.getch()", "w.getch()", "w.keypad(True)",
        ])
        rows("D3 ungetch unget_wch flushinp typeahead", [
            "stdscr.timeout(100)", "_curses.ungetch(65)", "stdscr.getch()", "_curses.ungetch('a')", "stdscr.getch()", "_curses.ungetch(b'a')", "stdscr.getch()",
            "_curses.ungetch(_curses.KEY_LEFT)", "stdscr.getkey()", "_curses.ungetch(_curses.KEY_LEFT)", "stdscr.getch() == _curses.KEY_LEFT",
            "_curses.ungetch(300)", "stdscr.getch()", "_curses.ungetch(2**20)", "stdscr.getch()", "_curses.ungetch(2**40)", "_curses.ungetch(-1)", "stdscr.getch()", "_curses.ungetch('ab')",
            "_curses.ungetch(b'ab')", "_curses.ungetch('')", "_curses.ungetch(1.5)", "_curses.ungetch(None)", "_curses.ungetch()", "_curses.ungetch(65, 66)", "_curses.ungetch('\\u00e9')",
            "stdscr.getch()", "stdscr.getch()",
            "_curses.unget_wch('\\u00e9')", "stdscr.get_wch()", "_curses.unget_wch('\\u4e2d')", "stdscr.get_wch()", "_curses.unget_wch(0x4e2d)", "stdscr.get_wch()",
            "_curses.unget_wch(_curses.KEY_LEFT)", "stdscr.get_wch() == _curses.KEY_LEFT", "_curses.unget_wch(65)", "stdscr.get_wch()", "_curses.unget_wch('a')", "stdscr.getkey()",
            "_curses.unget_wch('ab')", "_curses.unget_wch('')", "_curses.unget_wch(b'a')", "_curses.unget_wch(1.5)", "_curses.unget_wch(-1)", "_curses.unget_wch(0x110000)",
            "_curses.unget_wch(0xd800)", "_curses.unget_wch(2**40)", "_curses.unget_wch(None)", "_curses.unget_wch()", "_curses.unget_wch('a', 'b')",
            "_curses.ungetch(65)", "_curses.ungetch(66)", "stdscr.getch()", "stdscr.getch()",
            "feed(b'zz')", "_curses.flushinp()", "stdscr.getch()", "_curses.ungetch(65)", "_curses.flushinp()", "stdscr.getch()", "_curses.flushinp(1)",
            "_curses.typeahead(-1)", "_curses.typeahead(0)", "_curses.typeahead(-1)", "_curses.typeahead('a')", "_curses.typeahead()", "_curses.typeahead(2**40)", "_curses.typeahead(99999)",
            "_curses.typeahead(-1)",
        ])
        rows("D4 getstr", [
            "stdscr.timeout(2000)", "_curses.echo()", "feed(b'hello\\n')", "stdscr.getstr()", "feed(b'hello\\n')", "stdscr.getstr(3)", "stdscr.getstr(0)", "feed(b'abc\\n')", "stdscr.getstr(1, 0)",
            "feed(b'abc\\n')", "stdscr.getstr(1, 0, 2)", "feed(b'abc\\n')", "stdscr.getstr(100, 0)", "feed(b'abc\\n')", "stdscr.getstr(100, 0, 2)", "stdscr.getstr(-1)", "stdscr.getstr(1, 2, 3, 4)",
            "stdscr.getstr('a')", "stdscr.getstr(2**40)", "stdscr.getstr(1, 'a')", "feed(b'\\n')", "stdscr.getstr()", "feed(b'ab\\x7fc\\n')", "stdscr.getstr()", "feed(b'abcdef\\n')", "stdscr.getstr(4)",
            "stdscr.timeout(100)", "stdscr.getstr()", "stdscr.getstr(5)", "stdscr.getstr(0, 0)", "stdscr.getstr(0, 0, 3)",
            "_curses.noecho()", "stdscr.timeout(2000)", "feed('\\u00e9\\n'.encode())", "stdscr.getstr()", "feed(b'0123456789' * 30 + b'\\n')", "len(stdscr.getstr())", "feed(b'z\\n')", "type(stdscr.getstr()).__name__",
            "feed(b'\\n')", "stdscr.getyx()",
        ])
        rows("D5 keyname unctrl has_key", [
            "_curses.keyname(65)", "_curses.keyname(_curses.KEY_LEFT)", "_curses.keyname(1)", "_curses.keyname(-1)", "_curses.keyname(0)", "_curses.keyname(27)", "_curses.keyname(127)", "_curses.keyname(128)",
            "_curses.keyname(129)", "_curses.keyname(160)", "_curses.keyname(255)", "_curses.keyname(256)", "_curses.keyname(257)", "_curses.keyname(300)", "_curses.keyname(_curses.KEY_MAX)",
            "_curses.keyname(_curses.KEY_MAX + 1)", "_curses.keyname(_curses.KEY_F1)", "_curses.keyname(_curses.KEY_F0 + 20)", "_curses.keyname(0x4e2d)", "_curses.keyname(2**31)", "_curses.keyname(2**40)",
            "_curses.keyname('a')", "_curses.keyname(1.5)", "_curses.keyname()", "_curses.keyname(1, 2)", "_curses.keyname(True)", "type(_curses.keyname(65)).__name__",
            "_curses.unctrl(65)", "_curses.unctrl(1)", "_curses.unctrl('a')", "_curses.unctrl(b'a')", "_curses.unctrl(0x80)", "_curses.unctrl(127)", "_curses.unctrl(255)", "_curses.unctrl(1.5)",
            "_curses.unctrl(_curses.KEY_LEFT)", "_curses.unctrl(-1)", "_curses.unctrl('ab')", "_curses.unctrl('\\u00e9')", "_curses.unctrl(65 | _curses.A_BOLD)", "_curses.unctrl(2**40)",
            "_curses.unctrl()", "_curses.unctrl(None)", "_curses.unctrl(0)", "_curses.unctrl(10)", "_curses.unctrl(27)",
            "_curses.has_key(_curses.KEY_LEFT)", "_curses.has_key(65)", "_curses.has_key(-1)", "_curses.has_key(2**40)", "_curses.has_key('a')", "_curses.has_key(1.5)", "_curses.has_key()",
            "{n: _curses.has_key(getattr(_curses, n)) for n in ('KEY_UP', 'KEY_DOWN', 'KEY_LEFT', 'KEY_RIGHT', 'KEY_F1', 'KEY_F12', 'KEY_HOME', 'KEY_END', 'KEY_DC', 'KEY_IC', 'KEY_NPAGE', 'KEY_PPAGE', 'KEY_BACKSPACE', 'KEY_MOUSE', 'KEY_RESIZE', 'KEY_MIN', 'KEY_MAX', 'KEY_BTAB')}",
            "sum(1 for k in range(0, 600) if _curses.has_key(k))", "[k for k in range(0, 600) if _curses.has_key(k)][:20]",
            "_curses.has_key(_curses.KEY_MAX + 1)", "_curses.has_key(0)", "_curses.has_key(True)",
        ])
        rows("D6 halfdelay and the delay of a window", [
            "stdscr.timeout(-1)", "_curses.halfdelay(1)", "stdscr.getch()", "_curses.halfdelay(2)", "stdscr.getkey()", "_curses.halfdelay(0)", "_curses.halfdelay(256)", "_curses.halfdelay(255) is None",
            "_curses.halfdelay(-1)", "_curses.halfdelay()", "_curses.halfdelay('a')", "_curses.halfdelay(1, 2)", "_curses.halfdelay(2**40)",
            "_curses.halfdelay(1)", "stdscr.timeout(30)", "stdscr.getch()", "stdscr.timeout(-1)", "stdscr.getch()", "_curses.cbreak()", "stdscr.timeout(30)", "stdscr.getch()",
            "_curses.nocbreak()", "_curses.cbreak()", "_curses.raw()", "_curses.noraw()", "_curses.cbreak()",
        ])
        rows("D7 mouse", [
            "stdscr.timeout(2000)", "_curses.mousemask(_curses.ALL_MOUSE_EVENTS)", "_curses.mousemask(0)", "_curses.mousemask(_curses.BUTTON1_CLICKED | _curses.BUTTON2_PRESSED)",
            "_curses.mousemask(_curses.ALL_MOUSE_EVENTS | _curses.REPORT_MOUSE_POSITION)", "_curses.mousemask(2**40)", "_curses.mousemask(-1)", "_curses.mousemask('a')", "_curses.mousemask()",
            "_curses.mousemask(1.5)", "_curses.mousemask(_curses.ALL_MOUSE_EVENTS)",
            "_curses.mouseinterval(200)", "_curses.mouseinterval(-1)", "_curses.mouseinterval(0)", "_curses.mouseinterval(166)", "_curses.mouseinterval(2**20)", "_curses.mouseinterval('a')", "_curses.mouseinterval()",
            "_curses.mouseinterval(2**40)", "_curses.mouseinterval(1, 2)",
            "_curses.getmouse()", "_curses.ungetmouse(0, 10, 20, 0, _curses.BUTTON1_CLICKED)", "stdscr.getch() == _curses.KEY_MOUSE", "_curses.getmouse()", "_curses.getmouse()",
            "_curses.ungetmouse(1, 2, 3, 4, 5)", "stdscr.getch() == _curses.KEY_MOUSE", "_curses.getmouse()", "_curses.ungetmouse(-1, -2, -3, -4, 0)", "stdscr.getkey()", "_curses.getmouse()",
            "_curses.ungetmouse(2**15, 0, 0, 0, 0)", "_curses.ungetmouse(0, 2**31, 0, 0, 0)", "_curses.ungetmouse(0, 0, 0, 0, 2**32)", "_curses.ungetmouse(0, 0, 0, 0, -1)", "_curses.ungetmouse(0, 0, 0)",
            "_curses.ungetmouse()", "_curses.ungetmouse('a', 0, 0, 0, 0)", "_curses.ungetmouse(0, 0, 0, 0, 0, 0)", "_curses.ungetmouse(0, 0, 0, 0, 0)", "stdscr.getch() == _curses.KEY_MOUSE", "_curses.getmouse()",
            "_curses.getmouse(1)", "_curses.ungetmouse(0, 5, 6, 0, _curses.BUTTON1_PRESSED)", "_curses.flushinp()", "stdscr.timeout(50)", "stdscr.getch()", "_curses.getmouse()",
            "w = _curses.newwin(5, 10, 2, 3)", "w.enclose(2, 3)", "w.enclose(6, 12)", "w.enclose(7, 13)", "w.enclose(1, 3)", "w.enclose(2, 2)", "w.enclose(0, 0)", "w.enclose(100, 100)", "w.enclose(-1, -1)",
            "w.enclose('a', 1)", "w.enclose(1)", "w.enclose()", "w.enclose(1, 2, 3)", "stdscr.enclose(0, 0)", "stdscr.enclose(23, 79)", "stdscr.enclose(24, 80)", "w.enclose(2**40, 0)",
        ])
    finally:
        end()
else:
    from probe_util import winrows
    winrows()
