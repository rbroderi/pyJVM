# N6 curses: shared helpers of the per-section probes (ticket 0). Reference behaviour of CPython's _curses; one row per fact.
# Every probe has the case shape of plan 2.2: `import os`, `print(os.name)`, the body under `if os.name == "posix":`, the
# ImportError rows otherwise. The body runs between begin() and end(): begin() is the pty prologue (TERM=xterm, a private
# 24x80 pty opened by os.openpty(), descriptors 0 and 1 redirected to it after a ttyname check, a drain thread that
# discards what ncurses writes); end() restores the descriptors and only then prints the collected rows.
# Print rules: return values, queried state, exception class and text. Never printed: terminal bytes, ncurses_version
# values, addresses (masked as 0xADDR), a whole dir().
import os
import re
import sys

ADDR = re.compile(r"0x[0-9A-Fa-f]+")
OUT = []
NS = {}
_ST = {}


def clean(s):
    return ADDR.sub("0xADDR", s)


def out(line):
    OUT.append(line)


def section(name):
    out("== " + name)


def row(label, fn):
    try:
        r = fn()
        res = "-> " + clean(repr(r))
    except BaseException as e:
        res = "!! %s.%s: %s" % (type(e).__module__, type(e).__name__, clean(str(e)))
        if isinstance(e, ImportError):
            res += " name=%r" % (e.name,)
    out("%s %s" % (clean(label), res))


def x(src, label=None):
    """Evaluate (or, for a statement, execute) src in the shared namespace NS and print one row."""
    def f():
        try:
            code = compile(src, "<row>", "eval")
        except SyntaxError:
            exec(compile(src, "<row>", "exec"), NS)
            return None
        return eval(code, NS)
    row(label or src, f)


def names(label, objname, wanted):
    """Row per fixed list: which of the wanted names exist on NS[objname], and how many do not."""
    obj = eval(objname, NS)
    have = [n for n in wanted if hasattr(obj, n)]
    miss = [n for n in wanted if not hasattr(obj, n)]
    out("%s present %d missing %s" % (label, len(have), miss))


def begin():
    """The pty prologue (plan 2.2). Returns nothing; end() undoes it. Prints a harness failure and exits when the check fails."""
    import select
    import termios
    import threading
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
    _ST.update(m=m, s=s, stop=stop, t=t, saved=saved)
    NS.update(feed=feed, os=os, sys=sys)


def feed(data):
    """Bytes the program under test will read as keyboard input (written to the master)."""
    os.write(_ST["m"], data)
    return len(data)


def end():
    """endwin when curses started, restore descriptors 0 and 1, close everything, print the rows."""
    try:
        import _curses
        if _curses.isendwin() is False:
            _curses.endwin()
    except BaseException:
        pass
    sys.stdout.flush()
    for i in (0, 1):
        os.dup2(_ST["saved"][i], i)
    for fd in _ST["saved"]:
        os.close(fd)
    _ST["stop"].set()
    _ST["t"].join(2)
    os.close(_ST["s"])
    os.close(_ST["m"])
    for line in OUT:
        sys.stdout.write(line.encode("ascii", "backslashreplace").decode() + "\n")
    sys.stdout.flush()


def winrows():
    """Windows branch: every curses import is ModuleNotFoundError naming _curses (CPython supports curses on POSIX only)."""
    for name in ("_curses", "_curses_panel", "curses", "curses.ascii", "curses.panel", "curses.textpad", "curses.has_key"):
        try:
            __import__(name)
            print("import", name, "ok")
        except BaseException as e:
            print("import", name, type(e).__name__, e, getattr(e, "name", None))
    print("_curses in stdlib_module_names:", "_curses" in sys.stdlib_module_names)
    print("_curses in builtin_module_names:", "_curses" in sys.builtin_module_names)


__all__ = [n for n in dir() if not n.startswith("__")]
