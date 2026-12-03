# N6 sqlite3 shared helpers of the per-section probes (split from probe1.py by ticket 0).
# probe1.py (the planner's single file): CPython reference behaviour. Prints one row per fact; no addresses, no versions
# except on the first line. Run under each lane's CPython; diff the outputs across lanes and OSes.
import sys, os, io, gc, threading, warnings, tempfile, pickle, re
import sqlite3, _sqlite3

sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace", line_buffering=True)
SKIP = set(os.environ.get("N6_SKIP", "").split(","))
print("version", sys.version_info[:3], sys.platform, sqlite3.sqlite_version)
warnings.simplefilter("always")
ADDR = re.compile(r"0x[0-9A-Fa-f]+")


def clean(s):
    return ADDR.sub("0xADDR", s)


def row(label, fn):
    if label in SKIP:
        print("%-34s SKIPPED (crashes CPython)" % label)
        return
    sys.stdout.flush()
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        try:
            r = fn()
            out = "-> " + clean(repr(r))
        except BaseException as e:
            extra = ""
            if hasattr(e, "sqlite_errorname"):
                extra = " [%s %s]" % (e.sqlite_errorcode, e.sqlite_errorname)
            out = "!! %s.%s: %s%s" % (type(e).__module__, type(e).__name__, clean(str(e)), extra)
            if e.__cause__ is not None:
                out += " cause=%s: %s" % (type(e.__cause__).__name__, e.__cause__)
            if e.__context__ is not None and e.__context__ is not e.__cause__:
                out += " ctx=%s: %s" % (type(e.__context__).__name__, e.__context__)
    for x in w:
        out += " | W %s: %s" % (x.category.__name__, clean(str(x.message)))
    print("%-34s %s" % (label, out))


def section(name):
    print("== " + name)


_HERE = os.path.dirname(os.path.abspath(__file__))


def replay(g, *names):
    """Run earlier sections' code silently in the caller's globals, for sections that use the state they leave."""
    real = sys.stdout
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
    try:
        for n in names:
            path = os.path.join(_HERE, "probe_%s.py" % n)
            with open(path, encoding="utf-8") as f:
                exec(compile(f.read(), path, "exec"), g)
    finally:
        sys.stdout.close()
        sys.stdout = real


# "import *" in the section probes must also bring in the underscore names (_sqlite3, _HERE)
__all__ = [n for n in dir() if not n.startswith("__")]
