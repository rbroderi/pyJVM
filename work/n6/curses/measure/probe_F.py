# N6 curses probe F: _curses_panel (ticket 7). Case shape of plan 2.2. Every panel stays referenced; nothing is deleted.
import os
print(os.name)
if os.name == "posix":
    from probe_util import *
    begin()
    try:
        import curses, _curses, _curses_panel, curses.panel
        NS.update(curses=curses, _curses=_curses, P=_curses_panel, cp=curses.panel)

        def rows(title, stmts):
            section(title)
            for s in stmts:
                x(s)

        rows("F1 module surface", [
            "sorted(n for n in dir(P) if not n.startswith('__'))", "P.version", "P.__version__", "type(P.version).__name__", "P.error.__module__", "P.error.__name__", "P.error.__mro__",
            "P.panel.__module__", "P.panel.__name__", "P.panel()", "P.panel.__new__(P.panel)", "type(P.new_panel).__name__", "'_C_API' in dir(P)", "P.__name__",
            "[n for n in ('bottom_panel', 'new_panel', 'top_panel', 'update_panels') if hasattr(cp, n)]", "cp.error is P.error", "cp.panel is P.panel", "[n for n in dir(cp) if not n.startswith('_')]",
            "sorted(n for n in dir(P.panel) if not n.startswith('__'))", "isinstance(P.panel, type)", "P.panel.__basicsize__ > 0", "P.panel.__flags__ & (1 << 10) != 0",
        ])
        x("stdscr = _curses.initscr()")
        x("w1 = _curses.newwin(5, 10, 0, 0)")
        x("w2 = _curses.newwin(5, 10, 2, 4)")
        x("w3 = _curses.newwin(5, 10, 4, 8)")
        rows("F2 creation and the single panel", [
            "P.top_panel()", "P.bottom_panel()", "P.update_panels()", "p1 = P.new_panel(w1)", "type(p1).__name__", "type(p1).__module__", "P.top_panel() is p1", "P.bottom_panel() is p1",
            "p1.above() is None", "p1.below() is None", "p1.hidden()", "p1.window() is w1", "p1.window() is w1", "p1.userptr()", "P.new_panel(5)", "P.new_panel()", "P.new_panel(w1, w2)", "P.new_panel(None)",
            "P.new_panel('a')", "P.new_panel(stdscr) is not None", "P.new_panel(w1) is p1", "P.new_panel(w1).window() is w1", "P.update_panels()", "P.update_panels(1)", "P.top_panel(1)", "P.bottom_panel(1)",
            "p1.above(1)", "p1.below(1)", "p1.hidden(1)", "p1.window(1)", "repr(p1)[:15]", "bool(p1)", "hash(p1) == hash(p1)", "p1 == p1",
        ])
        rows("F3 stack order", [
            "p2 = P.new_panel(w2)", "p3 = P.new_panel(w3)",
            "[P.bottom_panel() is p1, P.top_panel() is p3]", "p3.below() is p2", "p2.below()", "p2.above() is p3", "p1.above()", "p3.above() is None",
            "p1.top()", "[P.top_panel() is p1, p1.above() is None, p1.below() is p3]", "p1.bottom()", "[P.bottom_panel() is p1, p1.below() is None, p1.above() is p2]",
            "p3.bottom()", "[P.bottom_panel() is p3, P.top_panel() is p1]", "p3.top()", "[P.top_panel() is p3, P.bottom_panel() is p1]",
            "p1.top(1)", "p1.bottom(1)", "p1.top()", "p1.bottom()",
        ])
        rows("F4 hide show hidden", [
            "p2.hide()", "p2.hidden()", "p2.above()", "p2.below()", "P.top_panel() is p3", "p1.above() is p3", "p3.below() is p1", "p2.show()", "p2.hidden()", "[p2.above() is not None, p2.below() is not None]",
            "[P.top_panel() is p2]", "p2.hide()", "p2.hide()", "p2.hidden()", "p2.top()", "p2.hidden()", "p2.above() is None", "p2.show()", "p2.hidden()", "p2.show()", "p2.hide(1)", "p2.show(1)",
            "p3.hide()", "P.top_panel() is p2", "p3.hidden()", "p3.bottom()", "p3.hidden()", "p3.show()", "p3.hidden()", "p3.top()",
            "p1.hide()", "p2.hide()", "p3.hide()", "P.top_panel()", "P.bottom_panel()", "p1.show()", "p2.show()", "p3.show()", "[P.bottom_panel() is p1, P.top_panel() is p3]",
        ])
        rows("F5 move", [
            "p1.move(1, 1)", "w1.getbegyx()", "p1.move(0, 0)", "w1.getbegyx()", "p1.move(-1, 0)", "w1.getbegyx()", "p1.move(0, -1)", "p1.move(100, 100)", "w1.getbegyx()", "p1.move(0, 0)", "p1.move(1)", "p1.move()", "p1.move('a', 1)",
            "p1.move(2**40, 1)", "p1.move(1, 2, 3)", "p1.move(0.5, 1)", "p2.hide()", "p2.move(3, 3)", "w2.getbegyx()", "p2.show()", "w2.getbegyx()", "p2.move(2, 4)", "w2.getbegyx()",
            "p1.move(1, 1) is None", "p1.move(0, 0) is None",
        ])
        rows("F6 replace window", [
            "w4 = _curses.newwin(3, 6, 10, 10)", "p1.replace(w4)", "p1.window() is w4", "p1.window() is w1", "w4.getbegyx()", "p1.replace(w1)", "p1.window() is w1", "p1.replace(5)", "p1.replace()", "p1.replace(w1, w2)",
            "p1.replace(None)", "p1.replace(stdscr)", "p1.window() is stdscr", "p1.replace(w1)", "p1.window() is w1", "[P.bottom_panel() is p1, P.top_panel() is p3]", "p2.hide()", "p2.replace(w4)", "p2.hidden()",
            "p2.window() is w4", "p2.replace(w2)", "p2.show()", "p2.window() is w2",
        ])
        rows("F7 userptr", [
            "p1.userptr()", "p1.set_userptr(None)", "p1.userptr()", "o = object()", "p1.set_userptr(o)", "p1.userptr() is o", "p1.set_userptr(5)", "p1.userptr()", "p1.set_userptr('s')", "p1.userptr()",
            "p1.set_userptr(None)", "p1.userptr()", "p1.set_userptr()", "p1.set_userptr(1, 2)", "p1.userptr(1)", "p2.userptr()", "p2.set_userptr([1, 2])", "p2.userptr()", "p2.userptr()", "p3.userptr()",
            "p3.set_userptr(p3)", "p3.userptr() is p3", "p3.set_userptr(None)", "p3.userptr()",
        ])
        rows("F8 update_panels and the screen", [
            "w1.addstr(0, 0, 'one')", "w2.addstr(0, 0, 'two')", "w3.addstr(0, 0, 'three')", "P.update_panels()", "_curses.doupdate()", "P.update_panels() is None", "w1.is_wintouched()", "w2.is_wintouched()",
            "p2.top()", "P.update_panels()", "_curses.doupdate()", "stdscr.instr(2, 4, 3)", "stdscr.instr(4, 8, 5)", "stdscr.instr(0, 0, 3)", "p3.top()", "P.update_panels()", "_curses.doupdate()", "stdscr.instr(4, 8, 5)",
            "p3.hide()", "P.update_panels()", "_curses.doupdate()", "stdscr.instr(4, 8, 5)", "p3.show()", "P.update_panels()", "_curses.doupdate()", "stdscr.instr(4, 8, 5)",
        ])
        rows("F9 panels and window methods", [
            "w1.resize(3, 3)", "w1.getmaxyx()", "p1.window().getmaxyx()", "w1.mvwin(2, 2)", "w1.getbegyx()", "w2.mvwin(1, 1)", "w2.getbegyx()", "p2.move(2, 4)", "w2.getbegyx()",
            "w1.refresh()", "w1.noutrefresh()", "_curses.doupdate()", "w1.clear()", "w1.erase()",
        ])
        rows("F10 curses.panel names and end", [
            "cp.new_panel(w1).window() is w1", "cp.top_panel() is not None", "cp.bottom_panel() is not None", "cp.update_panels()", "type(cp.top_panel()) is P.panel", "cp.top_panel().above()",
            "_curses.endwin()", "P.update_panels()", "p1.hidden()", "p1.top()", "p1.above() is not None",
        ])
    finally:
        end()
else:
    from probe_util import winrows
    winrows()
