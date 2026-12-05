# N6 curses ticket 7: _curses_panel and curses.panel on a private pty. The module surface and the panel type rules, the
# state checks before initscr, new_panel (type check, windows of every kind), three panels kept referenced and their order
# through above / below / top_panel / bottom_panel after top, bottom, hide, show, hidden, window() identity, move,
# replace, userptr, update_panels with the windows' content on the screen, the argument errors of every method (positional
# and keyword), the curses.panel re-exports. Every panel stays referenced and none is deleted (a dropped panel leaves the
# stack at a collection in pyJVM, at once in CPython: plan 1.8). Plan 2.2 case shape and pty prologue (copy of
# curses_window_pty.py); never printed: terminal bytes, ncurses_version values, addresses, a whole dir(). Windows: the
# ImportError rows.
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

    def rows(title, stmts):
        OUT.append("== " + title)
        for s in stmts:
            row(s)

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
        import curses
        import _curses
        import _curses_panel
        import curses.panel
        import copy
        import pickle
        NS.update(curses=curses, _curses=_curses, P=_curses_panel, cp=curses.panel, copy=copy, pickle=pickle)

        rows("F1 module surface", [
            "sorted(n for n in dir(P) if not n.startswith('__'))", "P.version", "P.__version__", "type(P.version).__name__",
            "P.error.__module__", "P.error.__name__", "P.error.__mro__", "P.error.__doc__ is None", "P.panel.__module__",
            "P.panel.__name__", "P.panel.__qualname__", "P.panel.__mro__", "P.panel.__bases__", "P.panel()",
            "P.panel.__new__(P.panel)", "type(P.new_panel).__name__", "type(P.top_panel).__name__", "'_C_API' in dir(P)",
            "P.__name__", "P.new_panel.__module__", "P.new_panel.__name__", "P.update_panels.__module__",
            "[n for n in ('bottom_panel', 'new_panel', 'top_panel', 'update_panels') if hasattr(cp, n)]",
            "cp.error is P.error", "cp.panel is P.panel", "[n for n in dir(cp) if not n.startswith('_')]",
            "sorted(n for n in dir(P.panel) if not n.startswith('__'))", "isinstance(P.panel, type)",
            "issubclass(P.error, Exception)",
            "class Sub(P.panel): pass", "P.error('x').args", "str(P.error('x'))",
        ])
        rows("F1c type mutability", [
            "P.panel.zzz = 1", "hasattr(P.panel, 'zzz')", "getattr(P.panel, 'zzz', None)", "del P.panel.zzz", "hasattr(P.panel, 'zzz')",
            "class Sub2(P.panel): pass", "_curses.window.zzz = 1", "del _curses.window.addch",
            "hasattr(_curses.window, 'zzz')", "hasattr(P.panel, 'above')",
        ])
        rows("F0 before initscr", [
            "P.top_panel()", "P.bottom_panel()", "P.update_panels()", "P.new_panel(5)", "P.new_panel()", "P.top_panel(1)",
            "_curses.isendwin()",
        ])
        rows("F1b screen", [
            "stdscr = _curses.initscr()", "w1 = _curses.newwin(5, 10, 0, 0)", "w2 = _curses.newwin(5, 10, 2, 4)",
            "w3 = _curses.newwin(5, 10, 4, 8)",
        ])
        rows("F2 creation and the single panel", [
            "P.top_panel()", "P.bottom_panel()", "P.update_panels()", "p1 = P.new_panel(w1)", "type(p1).__name__",
            "type(p1).__module__", "type(p1) is P.panel", "isinstance(p1, P.panel)", "P.top_panel() is p1",
            "P.bottom_panel() is p1", "P.top_panel() is P.top_panel()", "p1.above() is None", "p1.below() is None",
            "p1.hidden()", "p1.window() is w1", "p1.window() is w1", "p1.userptr()", "P.new_panel(5)", "P.new_panel()",
            "P.new_panel(w1, w2)", "P.new_panel(None)", "P.new_panel('a')", "P.new_panel(win=w1)", "P.new_panel(w1, win=w1)", "P.new_panel(w1, x=1)", "P.top_panel(1, x=1)",
            "P.update_panels()", "P.update_panels(1)", "P.update_panels(x=1)", "P.top_panel(1)", "P.top_panel(x=1)",
            "P.bottom_panel(1)", "P.bottom_panel(x=1)", "p1.above(1)", "p1.below(1)", "p1.hidden(1)", "p1.window(1)",
            "p1.above(x=1)", "p1.hidden(x=1)", "p1.window(x=1)", "repr(p1)[:15]", "str(p1) == repr(p1)", "bool(p1)",
            "hash(p1) == hash(p1)", "p1 == p1", "p1 != p1", "p1.__class__ is P.panel", "hasattr(p1, '__dict__')",
            "hasattr(p1, 'zzz')", "setattr(p1, 'zzz', 1)", "copy.copy(p1)", "pickle.dumps(p1)", "pickle.dumps(p1, 0)",
            "pickle.dumps(p1, 1)", "pickle.dumps(p1, 2)", "pickle.dumps(p1, 5)",
        ])
        rows("F3 stack order", [
            "p2 = P.new_panel(w2)", "p3 = P.new_panel(w3)", "[P.bottom_panel() is p1, P.top_panel() is p3]",
            "p3.below() is p2", "p2.below() is p1", "p2.above() is p3", "p1.above() is p2", "p3.above() is None",
            "p1.below() is None", "p1.top()", "[P.top_panel() is p1, p1.above() is None, p1.below() is p3]", "p1.bottom()",
            "[P.bottom_panel() is p1, p1.below() is None, p1.above() is p2]", "p3.bottom()",
            "[P.bottom_panel() is p3, P.top_panel() is p2]", "p3.top()", "[P.top_panel() is p3, P.bottom_panel() is p1]",
            "p1.top(1)", "p1.bottom(1)", "p1.top(x=1)", "p1.bottom(x=1)", "p1.top(1, x=1)", "p1.top()", "p1.bottom()",
            "[P.bottom_panel() is p1, P.top_panel() is p3]",
        ])
        rows("F4 hide show hidden", [
            "p2.hide()", "p2.hidden()", "p2.above()", "p2.below()", "P.top_panel() is p3", "p1.above() is p3",
            "p3.below() is p1", "p2.show()", "p2.hidden()", "[p2.above() is None, p2.below() is p3]",
            "[P.top_panel() is p2]", "p2.hide()", "p2.hide()", "p2.hidden()", "p2.top()", "p2.hidden()", "p2.above() is None",
            "p2.show()", "p2.hidden()", "p2.show()", "p2.hide(1)", "p2.show(1)", "p2.hide(x=1)", "p2.show(x=1)", "p3.hide()",
            "P.top_panel() is p2", "p3.hidden()", "p3.bottom()", "p3.hidden()", "p3.show()", "p3.hidden()", "p3.top()",
            "p1.hide()", "p2.hide()", "p3.hide()", "P.top_panel()", "P.bottom_panel()", "p1.show()", "p2.show()", "p3.show()",
            "[P.bottom_panel() is p1, P.top_panel() is p3]", "[p1.above() is p2, p2.above() is p3, p3.above() is None]",
        ])
        rows("F5 move", [
            "p1.move(1, 1)", "w1.getbegyx()", "p1.move(0, 0)", "w1.getbegyx()", "p1.move(-1, 0)", "w1.getbegyx()",
            "p1.move(0, -1)", "p1.move(100, 100)", "w1.getbegyx()", "p1.move(0, 0)", "p1.move(1)", "p1.move()",
            "p1.move('a', 1)", "p1.move(2**40, 1)", "p1.move(1, 2, 3)", "p1.move(0.5, 1)", "p1.move(y=1, x=1)",
            "p1.move(1, x=1)", "p1.move(1, 2, x=3)", "p1.move(1, 2, y=3, x=4)", "p2.hide()", "p2.move(3, 3)", "w2.getbegyx()", "p2.show()", "w2.getbegyx()", "p2.move(2, 4)",
            "w2.getbegyx()", "p1.move(1, 1) is None", "p1.move(0, 0) is None", "p1.move(True, False)", "w1.getbegyx()",
            "p1.move(0, 0)",
        ])
        rows("F6 replace window", [
            "w4 = _curses.newwin(3, 6, 10, 10)", "p1.replace(w4)", "p1.window() is w4", "p1.window() is w1",
            "w4.getbegyx()", "p1.replace(w1)", "p1.window() is w1", "p1.replace(5)", "p1.replace()", "p1.replace(w1, w2)",
            "p1.replace(None)", "p1.replace(win=w1)", "p1.replace(w1, win=w1)", "p1.replace(w1, x=1)", "p1.replace(stdscr)",
            "p1.window() is stdscr", "p1.replace(w1)", "p1.window() is w1",
            "[P.bottom_panel() is p1, P.top_panel() is p3]", "p2.hide()", "p2.replace(w4)", "p2.hidden()",
            "p2.window() is w4", "p2.replace(w2)", "p2.show()", "p2.window() is w2", "p1.replace(p1)", "p1.replace('w')",
        ])
        rows("F7 userptr", [
            "p1.userptr()", "p1.set_userptr(None)", "p1.userptr()", "o = object()", "p1.set_userptr(o)", "p1.userptr() is o",
            "p1.set_userptr(5)", "p1.userptr()", "p1.set_userptr('s')", "p1.userptr()", "p1.set_userptr(None)",
            "p1.userptr()", "p1.set_userptr()", "p1.set_userptr(1, 2)", "p1.set_userptr(obj=1)", "p1.set_userptr(1, x=2)", "p1.set_userptr(x=2)", "p1.userptr(1)",
            "p1.userptr(x=1)", "p2.userptr()", "p2.set_userptr([1, 2])", "p2.userptr()", "p2.userptr()", "p3.userptr()",
            "p3.set_userptr(p3)", "p3.userptr() is p3", "p3.set_userptr(None)", "p3.userptr()", "p1.set_userptr(p2)",
            "p1.userptr() is p2", "p1.userptr().userptr()", "p1.set_userptr(None)",
        ])
        rows("F8 update_panels and the screen", [
            "w1.addstr(0, 0, 'one')", "w2.addstr(0, 0, 'two')", "w3.addstr(0, 0, 'three')", "P.update_panels()",
            "_curses.doupdate()", "P.update_panels() is None", "w1.is_wintouched()", "w2.is_wintouched()", "p2.top()",
            "P.update_panels()", "_curses.doupdate()", "stdscr.instr(2, 4, 3)", "stdscr.instr(4, 8, 5)",
            "stdscr.instr(0, 0, 3)", "p3.top()", "P.update_panels()", "_curses.doupdate()", "stdscr.instr(4, 8, 5)",
            "p3.hide()", "P.update_panels()", "_curses.doupdate()", "stdscr.instr(4, 8, 5)", "p3.show()", "P.update_panels()",
            "_curses.doupdate()", "stdscr.instr(4, 8, 5)",
        ])
        rows("F9 panels and window methods", [
            "w1.resize(3, 3)", "w1.getmaxyx()", "p1.window().getmaxyx()", "w1.mvwin(2, 2)", "w1.getbegyx()",
            "w2.mvwin(1, 1)", "w2.getbegyx()", "p2.move(2, 4)", "w2.getbegyx()", "w1.refresh()", "w1.noutrefresh()",
            "_curses.doupdate()", "w1.clear()", "w1.erase()", "P.update_panels()", "_curses.doupdate()",
        ])
        rows("F11 other windows", [
            "pad = _curses.newpad(6, 12)", "sub = w3.subwin(2, 4, 5, 9)", "der = w3.derwin(2, 4, 1, 1)",
            "pp = P.new_panel(pad)", "pp.window() is pad", "ps = P.new_panel(sub)", "ps.window() is sub",
            "ps.move(6, 6)", "sub.getbegyx()", "pd = P.new_panel(der)", "pd.window() is der", "pd.move(7, 7)",
            "der.getbegyx()", "P.top_panel() is pd", "pd.below() is ps", "ps.below() is pp", "pp.below() is p3",
            "p2.replace(pad)", "p2.window() is pad", "p2.replace(w2)", "p2.window() is w2", "P.update_panels()",
            "_curses.doupdate()",
        ])
        rows("F10 curses.panel names and end", [
            "q1 = P.new_panel(w1)", "q1 is p1", "q1.window() is w1", "q2 = P.new_panel(stdscr)", "q2 is not None",
            "q2.window() is stdscr", "q3 = cp.new_panel(w1)", "q3.window() is w1", "cp.top_panel() is q3",
            "cp.bottom_panel() is p1", "cp.update_panels()", "type(cp.top_panel()) is P.panel", "cp.top_panel().above()",
            "[n.window() is w1 for n in (q1, q3)]", "_curses.endwin()", "P.update_panels()", "p1.hidden()", "p1.top()",
            "p1.above() is not None", "P.top_panel() is p1", "P.bottom_panel() is not None", "p1.userptr()",
        ])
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
    print("_curses_panel in stdlib_module_names:", "_curses_panel" in sys.stdlib_module_names)
    print("_curses_panel in builtin_module_names:", "_curses_panel" in sys.builtin_module_names)
