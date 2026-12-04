# Spike (h): module dict, star import, sealed uninstantiable class, structseq with module 'curses'.
import sys
import types

import _cursesx as X


def row(label, fn):
    try:
        print("%s -> %r" % (label, fn()))
    except BaseException as e:
        print("%s !! %s: %s" % (label, type(e).__name__, e))


def pubnames(ns):
    return sorted(n for n in ns if not n.startswith("__"))


row("type(X.__dict__).__name__", lambda: type(X.__dict__).__name__)
row("non-dunder names of X.__dict__", lambda: pubnames(X.__dict__))
fake = types.ModuleType("fakecurses")


def star():
    ns = {}
    exec("from _cursesx import *", ns)
    return pubnames(ns)


row("from _cursesx import * (before publish)", star)


def copy_dict():
    for key, value in X.__dict__.items():
        if key.startswith("ACS_") or key in ("LINES", "COLS"):
            setattr(fake, key, value)
    return sorted(n for n in fake.__dict__ if n.startswith("ACS_") or n in ("LINES", "COLS"))


row("curses/__init__ loop over X.__dict__.items() (before publish)", copy_dict)
row("X.publish() (module-level put of LINES, COLS, ACS_ULCORNER from Java)", lambda: X.publish())
row("X.LINES, X.COLS, X.ACS_ULCORNER", lambda: (X.LINES, X.COLS, X.ACS_ULCORNER))
row("'LINES' in X.__dict__", lambda: "LINES" in X.__dict__)
row("curses/__init__ loop over X.__dict__.items() (after publish)", copy_dict)
row("from _cursesx import * (after publish)", star)
row("fake.LINES, fake.COLS", lambda: (fake.LINES, fake.COLS))

row("X.window()", lambda: X.window())
row("class S(X.window)", lambda: type("S", (X.window,), {}))
row("X.window.zzz = 1", lambda: setattr(X.window, "zzz", 1))
row("del X.window.addch", lambda: delattr(X.window, "addch"))
w = X.mkwin(0)
row("type(w) is X.window, __name__, __module__", lambda: (type(w) is X.window, type(w).__name__, type(w).__module__))
row("w.zzz = 1", lambda: setattr(w, "zzz", 1))
row("w.__dict__", lambda: w.__dict__)
row("repr(w) with address masked", lambda: __import__("re").sub("0x[0-9a-f]+", "0xADDR", repr(w)))
row("'__module__' in X.window.__dict__", lambda: "__module__" in X.window.__dict__)
row("type(X.window.addch).__name__", lambda: type(X.window.addch).__name__)
row("type(w.addch).__name__", lambda: type(w.addch).__name__)
row("pickle copy w", lambda: __import__("copy").copy(w))

v = X.ncurses_version
row("type(v).__module__, __name__", lambda: (type(v).__module__, type(v).__name__))
row("repr(v)", lambda: repr(v))
row("v[0], v.minor, tuple(v), v == (6, 4, 20240113)", lambda: (v[0], v.minor, tuple(v), v == (6, 4, 20240113)))
row("isinstance(v, tuple)", lambda: isinstance(v, tuple))
row("type(v)((1,2,3))", lambda: repr(type(v)((1, 2, 3))))
row("type(v).n_fields", lambda: type(v).n_fields)
row("X.error.__module__, issubclass Exception", lambda: (X.error.__module__, issubclass(X.error, Exception)))
row("X.version", lambda: X.version)
row("str(X)", lambda: __import__("re").sub("from .*>", "from ...>", str(X)))
row("X.__name__", lambda: X.__name__)
