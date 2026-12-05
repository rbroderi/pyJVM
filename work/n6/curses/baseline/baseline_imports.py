import sys

for name in ("_curses", "_curses_panel", "curses", "curses.panel", "curses.ascii", "curses.textpad", "curses.has_key"):
    try:
        __import__(name)
        print("import", name, "ok")
    except BaseException as e:
        print("import", name, type(e).__name__, str(e), getattr(e, "name", None))
print("_curses in builtin_module_names:", "_curses" in sys.builtin_module_names)
print("_curses_panel in builtin_module_names:", "_curses_panel" in sys.builtin_module_names)
print("_curses in stdlib_module_names:", "_curses" in sys.stdlib_module_names)
