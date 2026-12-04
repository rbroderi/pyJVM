# SPDX-License-Identifier: GPL-3.0-or-later
# sqlite3 callbacks with tracebacks off (N6 ticket 7, plan 1.7 and 3.6): user functions (argument and result types,
# failures), aggregates, window functions, collations, authorizer, progress handler, trace callback, the argument
# errors of the seven registration methods per lane, and a function that queries its own connection. Errors that
# SQLite words print class, code and code name only; the texts CPython words (callback failures) print in full.
import sqlite3
import sys
import warnings

LANE = sys.version_info[:2]


def t(label, f, *a, **k):
    try:
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            r = f(*a, **k)
        out = "-> " + ascii(r)
        for x in w:
            out += " [%s: %s]" % (x.category.__name__, x.message)
    except sqlite3.Error as e:
        text = str(e)
        cpython_worded = text.startswith(("user-defined ", "unable to ", "Error ", "'", "User-defined ", "create_window_function"))
        if hasattr(e, "sqlite_errorcode"):
            out = "!! %s %s %s%s" % (type(e).__name__, e.sqlite_errorcode, e.sqlite_errorname, (": " + text) if cpython_worded else "")
        else:
            out = "!! %s no code: %s" % (type(e).__name__, text)
    except BaseException as e:
        out = "!! %s: %s" % (type(e).__name__, e)
    print("%-34s %s" % (label, out))


sqlite3.enable_callback_tracebacks(False)
con = sqlite3.connect(":memory:")
con.execute("create table t(a)")
con.executemany("insert into t values (?)", [(1,), (2,), (3,)])


def q(sql, *params):
    return lambda: con.execute(sql, params).fetchall()


# ---- functions: argument types, result types, failures
con.create_function("f", 1, lambda x: x)
t("fn types", lambda: con.execute("select f(1), f(1.5), f('x'), f(x'00'), f(null), f(''), f(x'')").fetchone())
con.create_function("ty", 1, lambda x: type(x).__name__)
t("fn arg classes", lambda: con.execute("select ty(1), ty(1.5), ty('x'), ty(x'00'), ty(null)").fetchone())
con.create_function("f", -1, lambda *a: len(a))
t("fn varargs", q("select f(), f(1), f(1, 2, 3)"))
results = [("none", None), ("int", 7), ("neg", -2 ** 63), ("float", 2.5), ("str", "hé"), ("bytes", b"\x00\x01"),
           ("bytearray", bytearray(b"ab")), ("memoryview", memoryview(b"ab")), ("bool", True), ("int max", 2 ** 63 - 1)]
for name, value in results:
    con.create_function("r", 0, lambda value=value: value)
    t("fn returns " + name, lambda: con.execute("select r(), typeof(r())").fetchone())


class Weird:
    pass


failures = [("raises", lambda: 1 / 0), ("bad type", lambda: object()), ("user type", lambda: Weird()),
            ("list", lambda: [1]), ("big int", lambda: 2 ** 70), ("min int", lambda: -2 ** 63 - 1),
            ("surrogate", lambda: "\ud800"), ("memory", lambda: (_ for _ in ()).throw(MemoryError())),
            ("overflow", lambda: (_ for _ in ()).throw(OverflowError("x"))),
            ("keyboard", lambda: (_ for _ in ()).throw(KeyboardInterrupt("kb"))),
            ("sysexit", lambda: (_ for _ in ()).throw(SystemExit(3)))]
for name, fn in failures:
    con.create_function("f", 0, fn)
    t("fn " + name, q("select f()"))
con.create_function("f", 0, None)
t("fn None", q("select f()"))
con.create_function("f", 0, 5)
t("fn not callable", q("select f()"))
con.create_function("f", 1, lambda: 1)
t("fn wrong argc", q("select f(1)"))
con.create_function("f", 0, lambda: 1)
t("fn removed arity", q("select f(1)"))
con.create_function("f", 1, lambda x: x * 2, deterministic=True)
t("fn deterministic", q("select f(21)"))
con.create_function("f", 1, lambda x: x * 3, deterministic=False)
t("fn replaced", q("select f(2)"))
con.create_function("F", 1, lambda x: x * 4)
t("fn case insensitive", q("select f(2)"))
con.create_function("fé", 0, lambda: "nonascii")
t("fn nonascii name", q("select fé()"))
con.create_function("f", 0, lambda: con.execute("select count(*) from t").fetchone()[0])
t("fn re-enters connection", q("select f()"))
con.create_function("f", 0, lambda: [r[0] for r in con.execute("select a from t order by a")])
t("fn re-enters, bad result", q("select f()"))


# ---- aggregates
class AggSum:
    def __init__(self):
        self.s = 0

    def step(self, *a):
        self.s += sum(x for x in a if x is not None)

    def finalize(self):
        return self.s


class AggInit:
    def __init__(self):
        1 / 0

    def step(self, x):
        pass

    def finalize(self):
        return 1


class AggStep(AggSum):
    def step(self, x):
        1 / 0


class AggFin(AggSum):
    def finalize(self):
        1 / 0


class AggNoStep:
    def finalize(self):
        return 1


class AggNoFin:
    def step(self, x):
        pass


class AggBadRet(AggSum):
    def finalize(self):
        return object()


class AggBigRet(AggSum):
    def finalize(self):
        return 2 ** 70


class AggFinAttr(AggSum):
    def finalize(self):
        raise AttributeError("inside")


class AggStepProp(AggSum):
    @property
    def step(self):
        raise ValueError("lookup")


con.create_aggregate("agg", 1, AggSum)
t("agg ok", q("select agg(a) from t"))
t("agg group", q("select a % 2, agg(a) from t group by a % 2 order by 1"))
t("agg empty", q("select agg(a) from t where 0"))
con.create_aggregate("agg", -1, AggSum)
t("agg varargs", q("select agg(a, a) from t"))
for name, klass in (("init", AggInit), ("step", AggStep), ("finalize", AggFin), ("nostep", AggNoStep), ("nofin", AggNoFin),
                    ("badret", AggBadRet), ("bigret", AggBigRet), ("fin attr", AggFinAttr), ("step lookup", AggStepProp)):
    con.create_aggregate("agg", 1, klass)
    t("agg " + name, q("select agg(a) from t"))
    t("agg " + name + " empty", q("select agg(a) from t where 0"))
con.create_aggregate("agg", 1, None)
t("agg None", q("select agg(a) from t"))
t("agg None empty", q("select agg(a) from t where 0"))


# ---- window functions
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


def boom(*a):
    1 / 0


WQ = "select w(a) over (order by a rows between 1 preceding and current row) from t"
con.create_window_function("w", 1, Win)
t("win ok", q(WQ))
t("win as agg", q("select w(a) from t"))
for meth in ("step", "inverse", "value", "finalize"):
    con.create_window_function("w", 1, type("W", (Win,), {meth: boom}))
    t("win %s raises" % meth, q(WQ))
for meth in ("inverse", "value"):
    con.create_window_function("w", 1, type("W2", (), {k: v for k, v in Win.__dict__.items() if k != meth and (not k.startswith("__") or k == "__init__")}))
    t("win no %s" % meth, q(WQ))
con.create_window_function("w", 1, type("W3", (Win,), {"value": lambda self: object()}))
t("win value bad type", q(WQ))
con.create_window_function("w", 1, None)
t("win removed", q("select w(a) over () from t"))
t("win removed again", lambda: con.create_window_function("w", 1, None))

# ---- collations
con.create_collation("c", lambda a, b: (a > b) - (a < b))
CQ = "select a from t order by cast(a as text) collate c"
t("coll ok", q(CQ + " desc"))
con.create_collation("rev", lambda a, b: (b > a) - (b < a))
t("coll reverse", q("select a from t order by cast(a as text) collate rev"))
for name, fn in (("raises", lambda a, b: 1 / 0), ("bad ret", lambda a, b: "x"), ("big ret", lambda a, b: 2 ** 70),
                 ("neg big ret", lambda a, b: -2 ** 70), ("float ret", lambda a, b: 1.5), ("none ret", lambda a, b: None),
                 ("bool ret", lambda a, b: True), ("args", lambda a, b: (type(a).__name__ == "str") - 1)):
    con.create_collation("c", fn)
    t("coll " + name, q(CQ))
con.create_collation("c", None)
t("coll removed", q(CQ))
t("coll removed again", lambda: con.create_collation("c", None))
con.create_collation("cé", lambda a, b: 0)
t("coll nonascii name", q("select a from t order by cast(a as text) collate \"cé\""))

# ---- authorizer
seen = []
con.set_authorizer(lambda *a: (seen.append(a), sqlite3.SQLITE_OK)[1])
t("auth ok", lambda: (con.execute("select a from t").fetchall(), seen[:3]))
for name, fn in (("deny", lambda *a: sqlite3.SQLITE_DENY), ("ignore", lambda *a: sqlite3.SQLITE_IGNORE), ("raises", lambda *a: 1 / 0),
                 ("bad ret", lambda *a: "x"), ("float ret", lambda *a: 0.0), ("big ret", lambda *a: 2 ** 40), ("77", lambda *a: 77),
                 ("true", lambda *a: True), ("false", lambda *a: False), ("none ret", lambda *a: None)):
    con.set_authorizer(fn)
    t("auth " + name, q("select a from t"))
con.set_authorizer(lambda action, arg1, arg2, dbname, source: sqlite3.SQLITE_DENY if arg2 == "a" and action == sqlite3.SQLITE_READ else 0)
t("auth column deny", q("select a from t"))
con.set_authorizer(None)
t("auth none", q("select a from t"))
t("set_authorizer 5", lambda: (con.set_authorizer(5), con.execute("select 1").fetchall()))
con.set_authorizer(None)

# ---- progress handler
n = []
con.set_progress_handler(lambda: n.append(1), 1)
t("progress ok", lambda: (con.execute("select a from t").fetchall(), len(n) > 0))
for name, fn, k in (("nonzero", lambda: 1, 1), ("raises", lambda: 1 / 0, 1), ("str", lambda: "x", 1), ("empty str", lambda: "", 1),
                    ("n=0", lambda: 1, 0), ("n=-5", lambda: 1, -5), ("bool fails", lambda: Weird2(), 1)):
    class Weird2:
        def __bool__(self):
            1 / 0
    con.set_progress_handler(fn, k)
    t("progress " + name, q("select a from t"))
con.set_progress_handler(None, 1)
t("progress none", q("select a from t"))
t("progress not callable", lambda: (con.set_progress_handler(5, 1), con.execute("select a from t").fetchall()))
con.set_progress_handler(None, 0)

# ---- trace callback, on an autocommit=True connection with explicit BEGIN / ROLLBACK (the implicit statements of
# legacy mode and autocommit=False belong to the transaction case)
ac = sqlite3.connect(":memory:", autocommit=True)
ac.execute("create table t(a)")
tr = []
ac.set_trace_callback(tr.append)
t("trace", lambda: (ac.execute("select a from t where a = ?", (2,)).fetchall(), ac.execute("BEGIN ") and None,
                    ac.execute("insert into t values (?)", ("it's",)) and None, ac.execute("ROLLBACK") and None,
                    ac.execute("select ?, ?, ?", (1.5, None, b"\x01")).fetchall(), tr))
ac.set_trace_callback(lambda s: 1 / 0)
t("trace raises", lambda: ac.execute("select 1").fetchall())
ac.set_trace_callback(5)
t("trace not callable", lambda: ac.execute("select 1").fetchall())
tr2 = []
ac.set_trace_callback(tr2.append)
t("trace script", lambda: (ac.executescript("select 1; select 2;") and None, tr2))
ac.set_trace_callback(None)
t("trace none", lambda: (ac.execute("select 1").fetchall(), len(tr2)))
ac.close()

# ---- argument errors of the registration methods (lane rows)
t("create_function kw", lambda: con.create_function(name="g", narg=0, func=lambda: 1))
t("create_function det", lambda: (con.create_function("g", 1, lambda x: x, deterministic=True), con.execute("select g(1)").fetchone()))
t("create_function det pos", lambda: con.create_function("g", 1, lambda x: x, True))
t("create_function det bad", lambda: con.create_function("g", 1, lambda x: x, deterministic=Weird2()))
t("create_function narg -1", lambda: (con.create_function("g", -1, lambda *a: len(a)), con.execute("select g(), g(1, 2, 3)").fetchone()))
t("create_function narg -2", lambda: con.create_function("g", -2, lambda: 1))
t("create_function narg 1000", lambda: con.create_function("g", 1000, lambda *a: 1))
t("create_function narg 1001", lambda: con.create_function("g", 1001, lambda: 1))
t("create_function narg big", lambda: con.create_function("g", 2 ** 40, lambda: 1))
t("create_function narg str", lambda: con.create_function("g", "1", lambda: 1))
t("create_function name int", lambda: con.create_function(1, 0, lambda: 1))
t("create_function name nul", lambda: con.create_function("a\0b", 0, lambda: 1))
t("create_function name surrogate", lambda: con.create_function("\ud800", 0, lambda: 1))
t("create_function few", lambda: con.create_function("g", 0))
t("create_function many", lambda: con.create_function("g", 0, None, True, 1))
t("create_function bad kw", lambda: con.create_function("g", 0, None, determinstic=True))
t("create_aggregate kw", lambda: con.create_aggregate(name="g", n_arg=1, aggregate_class=AggSum))
t("create_aggregate narg -2", lambda: con.create_aggregate("g", -2, AggSum))
t("create_aggregate name int", lambda: con.create_aggregate(1, 1, AggSum))
t("create_aggregate few", lambda: con.create_aggregate("g", 1))
t("create_window kw", lambda: con.create_window_function(name="g", num_params=1, aggregate_class=Win))
t("create_window -2", lambda: con.create_window_function("g", -2, Win))
t("create_window name int", lambda: con.create_window_function(1, 1, Win))
t("create_window few", lambda: con.create_window_function("g", 1))
t("create_collation kw", lambda: con.create_collation(name="g", callable=None))
t("create_collation not callable", lambda: con.create_collation("g", 5))
t("create_collation name int", lambda: con.create_collation(1, None))
t("create_collation name nul", lambda: con.create_collation("a\0b", None))
t("create_collation name surrogate", lambda: con.create_collation("\ud800", None))
t("create_collation nonascii", lambda: con.create_collation("é", None))
t("set_authorizer kw", lambda: con.set_authorizer(authorizer_callback=None))
t("set_authorizer none args", lambda: con.set_authorizer())
t("set_progress kw", lambda: con.set_progress_handler(progress_handler=None, n=1))
t("set_progress n kw", lambda: con.set_progress_handler(None, n=1))
t("set_progress n str", lambda: con.set_progress_handler(None, "1"))
t("set_progress n big", lambda: con.set_progress_handler(None, 2 ** 40))
t("set_progress few", lambda: con.set_progress_handler(None))
t("set_trace kw", lambda: con.set_trace_callback(trace_callback=None))
t("set_trace many", lambda: con.set_trace_callback(None, None))

# ---- registration while a statement is active, closed and uninitialised connections
cur = con.execute("select a from t")
cur.fetchone()
t("replace fn while active", lambda: con.create_function("f", 0, lambda: 2))
t("replace coll while active", lambda: con.create_collation("rev", None))
cur.fetchall()
closed = sqlite3.connect(":memory:")
closed.close()
for name, f in (("create_function", lambda c: c.create_function("f", 0, None)), ("create_aggregate", lambda c: c.create_aggregate("f", 0, None)),
                ("create_window_function", lambda c: c.create_window_function("f", 0, None)), ("create_collation", lambda c: c.create_collation("f", None)),
                ("set_authorizer", lambda c: c.set_authorizer(None)), ("set_progress_handler", lambda c: c.set_progress_handler(None, 1)),
                ("set_trace_callback", lambda c: c.set_trace_callback(None))):
    t(name + " closed", f, closed)
    t(name + " uninit", f, sqlite3.Connection.__new__(sqlite3.Connection))
con.close()
print("done")
