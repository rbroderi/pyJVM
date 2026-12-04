# N6 sqlite3 probe section F (split from probe1.py); runnable alone: python probe_F.py
from probe_util import *

# ---------------------------------------------------------------- F callbacks
section("F callbacks")
cb = sqlite3.connect(":memory:")
cb.execute("create table t(a)")
cb.executemany("insert into t values (?)", [(1,), (2,), (3,)])
cb.commit()
unraisable = []
old_hook = sys.unraisablehook
sys.unraisablehook = lambda u: unraisable.append((type(u.exc_value).__name__, str(u.exc_value), u.err_msg and clean(u.err_msg), clean(repr(u.object))[:60]))


def urow(label, fn):
    del unraisable[:]
    row(label, fn)
    for u in unraisable:
        print("      unraisable", u)


for tb in (False, True):
    sqlite3.enable_callback_tracebacks(tb)
    print("-- tracebacks", tb)
    cb.create_function("f", 1, lambda x: (type(x).__name__, x) and x)
    urow("fn types", lambda: cb.execute("select f(1), f(1.5), f('x'), f(x'00'), f(null)").fetchone())
    cb.create_function("f", 0, lambda: 1 / 0)
    urow("fn raises", lambda: cb.execute("select f()").fetchone())
    cb.create_function("f", 0, lambda: object())
    urow("fn bad type", lambda: cb.execute("select f()").fetchone())
    cb.create_function("f", 0, lambda: 2 ** 70)
    urow("fn big int", lambda: cb.execute("select f()").fetchone())
    cb.create_function("f", 0, lambda: "\ud800")
    urow("fn surrogate", lambda: cb.execute("select f()").fetchone())
    cb.create_function("f", 0, lambda: bytearray(b"ab"))
    urow("fn bytearray", lambda: cb.execute("select f()").fetchone())
    cb.create_function("f", 0, lambda: memoryview(b"ab"))
    urow("fn memoryview", lambda: cb.execute("select f()").fetchone())
    cb.create_function("f", 0, lambda: True)
    urow("fn bool", lambda: cb.execute("select f(), typeof(f())").fetchone())

    def kbi():
        raise KeyboardInterrupt("kb")
    cb.create_function("f", 0, kbi)
    urow("fn KeyboardInterrupt", lambda: cb.execute("select f()").fetchone())

    def sysexit():
        raise SystemExit(3)
    cb.create_function("f", 0, sysexit)
    urow("fn SystemExit", lambda: cb.execute("select f()").fetchone())

    class AggInit:
        def __init__(self):
            1 / 0

        def step(self, x):
            pass

        def finalize(self):
            return 1

    class AggStep:
        def __init__(self):
            pass

        def step(self, x):
            1 / 0

        def finalize(self):
            return 1

    class AggFin:
        def __init__(self):
            pass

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

    for name, klass in (("init", AggInit), ("step", AggStep), ("finalize", AggFin), ("nostep", AggNoStep), ("nofin", AggNoFin), ("badret", AggBadRet)):
        cb.create_aggregate("agg", 1, klass)
        urow("agg " + name, lambda: cb.execute("select agg(a) from t").fetchone())
        urow("agg " + name + " empty", lambda: cb.execute("select agg(a) from t where 0").fetchone())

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

    def win_variant(**over):
        return type("W", (Win,), over)

    def boom(*a):
        1 / 0
    cb.create_window_function("w", 1, Win)
    urow("win ok", lambda: cb.execute("select w(a) over (order by a rows between 1 preceding and current row) from t").fetchall())
    urow("win as agg", lambda: cb.execute("select w(a) from t").fetchall())
    for meth in ("step", "inverse", "value", "finalize"):
        cb.create_window_function("w", 1, win_variant(**{meth: boom}))
        urow("win %s raises" % meth, lambda: cb.execute("select w(a) over (order by a rows between 1 preceding and current row) from t").fetchall())
    for meth in ("inverse", "value"):
        W = type("W2", (), {k: v for k, v in Win.__dict__.items() if k != meth and not k.startswith("__") or k == "__init__"})
        cb.create_window_function("w", 1, W)
        urow("win no %s" % meth, lambda: cb.execute("select w(a) over (order by a rows between 1 preceding and current row) from t").fetchall())
    cb.create_window_function("w", 1, None)
    urow("win removed", lambda: cb.execute("select w(a) over () from t").fetchall())
    cb.create_collation("c", lambda a, b: (a > b) - (a < b))
    urow("coll ok", lambda: cb.execute("select a from t order by cast(a as text) collate c desc").fetchall())
    cb.create_collation("c", lambda a, b: 1 / 0)
    urow("coll raises", lambda: cb.execute("select a from t order by cast(a as text) collate c").fetchall())
    cb.create_collation("c", lambda a, b: "x")
    urow("coll bad ret", lambda: cb.execute("select a from t order by cast(a as text) collate c").fetchall())
    cb.create_collation("c", lambda a, b: 2 ** 70)
    urow("coll big ret", lambda: cb.execute("select a from t order by cast(a as text) collate c").fetchall())
    cb.create_collation("c", None)
    urow("coll removed", lambda: cb.execute("select a from t order by cast(a as text) collate c").fetchall())
    seen = []
    cb.set_authorizer(lambda *a: (seen.append(a), sqlite3.SQLITE_OK)[1])
    urow("auth ok", lambda: (cb.execute("select a from t").fetchall(), seen[:3]))
    cb.set_authorizer(lambda *a: sqlite3.SQLITE_DENY)
    urow("auth deny", lambda: cb.execute("select a from t").fetchall())
    cb.set_authorizer(lambda *a: sqlite3.SQLITE_IGNORE)
    urow("auth ignore", lambda: cb.execute("select a from t").fetchall())
    cb.set_authorizer(lambda *a: 1 / 0)
    urow("auth raises", lambda: cb.execute("select a from t").fetchall())
    cb.set_authorizer(lambda *a: "x")
    urow("auth bad ret", lambda: cb.execute("select a from t").fetchall())
    cb.set_authorizer(lambda *a: 2 ** 40)
    urow("auth big ret", lambda: cb.execute("select a from t").fetchall())
    cb.set_authorizer(lambda *a: 77)
    urow("auth 77", lambda: cb.execute("select a from t").fetchall())
    cb.set_authorizer(None)
    urow("auth none", lambda: cb.execute("select a from t").fetchall())
    n = [0]
    cb.set_progress_handler(lambda: n.__setitem__(0, n[0] + 1), 1)
    urow("progress ok", lambda: (cb.execute("select a from t").fetchall(), n[0] > 0))
    cb.set_progress_handler(lambda: 1, 1)
    urow("progress nonzero", lambda: cb.execute("select a from t").fetchall())
    cb.set_progress_handler(lambda: 1 / 0, 1)
    urow("progress raises", lambda: cb.execute("select a from t").fetchall())
    cb.set_progress_handler(lambda: "x", 1)
    urow("progress str", lambda: cb.execute("select a from t").fetchall())
    cb.set_progress_handler(lambda: "", 1)
    urow("progress empty str", lambda: cb.execute("select a from t").fetchall())
    cb.set_progress_handler(None, 1)
    cb.set_progress_handler(lambda: 1, 0)
    urow("progress n=0", lambda: cb.execute("select a from t").fetchall())
    cb.set_progress_handler(lambda: 1, -5)
    urow("progress n=-5", lambda: cb.execute("select a from t").fetchall())
    tr = []
    cb.set_trace_callback(tr.append)
    urow("trace", lambda: (cb.execute("select a from t where a = ?", (2,)).fetchall(), cb.execute("insert into t values (?)", ("it's",)) and None, cb.rollback(), tr))
    cb.set_trace_callback(lambda s: 1 / 0)
    urow("trace raises", lambda: cb.execute("select 1").fetchall())
    cb.set_trace_callback(None)
sqlite3.enable_callback_tracebacks(False)
row("enable_callback_tracebacks ret", lambda: (sqlite3.enable_callback_tracebacks(0), sqlite3.enable_callback_tracebacks("x")))
row("enable_callback_tracebacks kw", lambda: sqlite3.enable_callback_tracebacks(enable=True))
sqlite3.enable_callback_tracebacks(False)
row("create_function kw", lambda: cb.create_function(name="k", narg=0, func=lambda: 1))
row("create_function det", lambda: (cb.create_function("k", 0, lambda: 1, deterministic=True), cb.execute("select k()").fetchone()))
row("create_function det pos", lambda: cb.create_function("k", 0, lambda: 1, True))
row("create_function None", lambda: (cb.create_function("k", 0, None), cb.execute("select k()").fetchone()))
row("create_function narg -1", lambda: (cb.create_function("v", -1, lambda *a: len(a)), cb.execute("select v(), v(1,2,3)").fetchone()))
row("create_function narg -2", lambda: cb.create_function("v", -2, lambda *a: len(a)))
row("create_function narg 128", lambda: cb.create_function("v", 128, lambda *a: len(a)))
row("create_function narg 1001", lambda: cb.create_function("v", 1001, lambda *a: len(a)))
row("create_function name int", lambda: cb.create_function(1, 0, lambda: 1))
row("create_function name nul", lambda: cb.create_function("a\0b", 0, lambda: 1))
row("create_function not callable", lambda: (cb.create_function("nc", 0, 5), cb.execute("select nc()").fetchone()))
row("create_function wrong argc", lambda: (cb.create_function("k1", 1, lambda: 1), cb.execute("select k1(1)").fetchone()))
row("create_aggregate kw", lambda: cb.create_aggregate(name="k", n_arg=0, aggregate_class=Win))
row("create_aggregate narg -2", lambda: cb.create_aggregate("k", -2, Win))
row("create_aggregate None", lambda: cb.create_aggregate("k", 1, None))
row("create_window kw", lambda: cb.create_window_function(name="k", num_params=0, aggregate_class=Win))
row("create_window -2", lambda: cb.create_window_function("k", -2, Win))
row("create_collation kw", lambda: cb.create_collation(name="k", callback=None))
row("create_collation not callable", lambda: cb.create_collation("k", 5))
row("create_collation name int", lambda: cb.create_collation(1, None))
row("create_collation name surrogate", lambda: cb.create_collation("\ud800", None))
row("create_collation nonascii", lambda: cb.create_collation("ä", lambda a, b: 0))
row("set_authorizer kw", lambda: cb.set_authorizer(authorizer_callback=None))
row("set_progress kw", lambda: cb.set_progress_handler(progress_handler=None, n=1))
row("set_progress n str", lambda: cb.set_progress_handler(None, "x"))
row("set_trace kw", lambda: cb.set_trace_callback(trace_callback=None))
row("set_authorizer 5", lambda: (cb.set_authorizer(5), cb.execute("select 1").fetchall()))
cb.set_authorizer(None)
row("interrupt", lambda: cb.interrupt())


def interrupting():
    cb.set_progress_handler(lambda: cb.interrupt(), 1)
    try:
        return cb.execute("select a from t").fetchall()
    finally:
        cb.set_progress_handler(None, 1)


row("interrupt from handler", interrupting)


def fn_reenter():
    cb.create_function("re", 0, lambda: cb.execute("select count(*) from t").fetchone()[0])
    return cb.execute("select re()").fetchone()


row("fn re-enters connection", fn_reenter)


def fn_close():
    c = sqlite3.connect(":memory:")
    c.create_function("cl", 0, lambda: c.close())
    return c.execute("select cl()").fetchone()


row("fn closes connection", fn_close)
sys.unraisablehook = old_hook
cb.close()
