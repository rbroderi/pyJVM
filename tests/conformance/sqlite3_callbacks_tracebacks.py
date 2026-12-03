# SPDX-License-Identifier: GPL-3.0-or-later
# sqlite3 callback failures with enable_callback_tracebacks(True) (N6 ticket 7, plan 1.7 and 3.6): each row prints the
# outcome, then what a recording sys.unraisablehook got: exception type and text, err_msg (addresses replaced; None on
# 3.13) and the type of the hook's object (the callable on 3.13, None from 3.14). Errors that SQLite words print class,
# code and code name only.
import re
import sqlite3
import sys

ADDR = re.compile(r"0x[0-9A-Fa-f]+")
got = []


def hook(u):
    text = str(u.exc_value)
    if isinstance(u.exc_value, TypeError) and "positional argument" in text:
        text = "arity"  # the call's own arity text, worded by the interpreter's call path rather than by sqlite3
    got.append((type(u.exc_value).__name__, text, u.err_msg and ADDR.sub("0xADDR", u.err_msg), type(u.object).__name__))


def t(label, f):
    del got[:]
    try:
        out = "-> " + repr(f())
    except sqlite3.Error as e:
        text = str(e)
        worded = text.startswith(("user-defined ", "unable to "))
        out = "!! %s %s %s%s" % (type(e).__name__, e.sqlite_errorcode, e.sqlite_errorname, (": " + text) if worded else "")
    except BaseException as e:
        out = "!! %s: %s" % (type(e).__name__, e)
    print("%-30s %s" % (label, out))
    for g in got:
        print("      unraisable", g)


sys.unraisablehook = hook
print("enable", sqlite3.enable_callback_tracebacks(True))
con = sqlite3.connect(":memory:")
con.execute("create table t(a)")
con.executemany("insert into t values (?)", [(1,), (2,), (3,)])


def q(sql):
    return lambda: con.execute(sql).fetchall()


def kbi():
    raise KeyboardInterrupt("kb")


def sysexit():
    raise SystemExit(3)


def throw(e):
    def f(*a):
        raise e
    return f


for name, fn in (("raises", lambda: 1 / 0), ("bad type", lambda: object()), ("big int", lambda: 2 ** 70), ("surrogate", lambda: "\ud800"),
                 ("memory", throw(MemoryError())), ("overflow", throw(OverflowError("o"))), ("keyboard", kbi), ("sysexit", sysexit),
                 ("ok", lambda: 1), ("None callable", None), ("not callable", 5)):
    con.create_function("f", 0, fn)
    t("fn " + name, q("select f()"))
con.create_function("f", 1, lambda: 1)
t("fn wrong argc", q("select f(1)"))


class AggInit:
    def __init__(self):
        1 / 0

    def step(self, x):
        pass

    def finalize(self):
        return 1


class AggStep:
    def step(self, x):
        1 / 0

    def finalize(self):
        return 1


class AggFin:
    def step(self, x):
        pass

    def finalize(self):
        1 / 0


class AggNoStep:
    def finalize(self):
        return 1


class AggNoFin:
    def step(self, x):
        pass


class AggBadRet:
    def step(self, x):
        pass

    def finalize(self):
        return object()


for klass in (AggInit, AggStep, AggFin, AggNoStep, AggNoFin, AggBadRet, None):
    con.create_aggregate("agg", 1, klass)
    t("agg %s" % getattr(klass, "__name__", None), q("select agg(a) from t"))


class Win:
    def __init__(self):
        self.s = 0

    def step(self, x):
        self.s += x

    def inverse(self, x):
        self.s -= x

    def value(self):
        return self.s

    def finalize(self):
        return self.s


WQ = "select w(a) over (order by a rows between 1 preceding and current row) from t"
for meth in ("step", "inverse", "value", "finalize"):
    con.create_window_function("w", 1, type("W", (Win,), {meth: throw(ZeroDivisionError("w"))}))
    t("win %s raises" % meth, q(WQ))
for meth in ("inverse", "value"):
    con.create_window_function("w", 1, type("W2", (), {k: v for k, v in Win.__dict__.items() if k != meth and (not k.startswith("__") or k == "__init__")}))
    t("win no %s" % meth, q(WQ))
con.create_window_function("w", 1, type("W3", (Win,), {"value": lambda self: object()}))
t("win value bad type", q(WQ))

for name, fn in (("raises", lambda a, b: 1 / 0), ("bad ret", lambda a, b: "x"), ("keyboard", throw(KeyboardInterrupt("kc")))):
    con.create_collation("c", fn)
    t("coll " + name, q("select a from t order by cast(a as text) collate c"))
con.create_collation("c", None)

for name, fn in (("raises", lambda *a: 1 / 0), ("bad ret", lambda *a: "x"), ("big ret", lambda *a: 2 ** 40), ("sysexit", throw(SystemExit(4)))):
    con.set_authorizer(fn)
    t("auth " + name, q("select a from t"))
con.set_authorizer(None)


class BadBool:
    def __bool__(self):
        raise ValueError("bool")


for name, fn in (("raises", lambda: 1 / 0), ("bool fails", lambda: BadBool()), ("not callable", 5)):
    con.set_progress_handler(fn, 1)
    t("progress " + name, q("select a from t"))
con.set_progress_handler(None, 0)

for name, fn in (("raises", lambda s: 1 / 0), ("not callable", 5), ("keyboard", throw(KeyboardInterrupt("kt")))):
    con.set_trace_callback(fn)
    t("trace " + name, q("select 1"))
con.set_trace_callback(None)

sqlite3.enable_callback_tracebacks(False)
con.create_function("f", 0, lambda: 1 / 0)
t("fn raises, tracebacks off", q("select f()"))
con.close()
sys.unraisablehook = sys.__unraisablehook__
print("done")
