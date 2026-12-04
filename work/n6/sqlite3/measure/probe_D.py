# N6 sqlite3 probe section D (split from probe1.py); runnable alone: python probe_D.py
from probe_util import *
replay(globals(), 'B', 'C')

# ---------------------------------------------------------------- D adapters / converters
section("D adapters and converters")


class P:
    def __init__(self, x):
        self.x = x

    def __conform__(self, proto):
        if proto is sqlite3.PrepareProtocol:
            return "P%d" % self.x


class Q:
    pass


row("conform", lambda: con.execute("select ?", (P(3),)).fetchone())
row("adapt conform", lambda: sqlite3.adapt(P(4)))
row("adapt int", lambda: sqlite3.adapt(5))
row("adapt Q", lambda: sqlite3.adapt(Q()))
row("adapt Q alt", lambda: sqlite3.adapt(Q(), sqlite3.PrepareProtocol, "alt"))
row("adapt proto", lambda: sqlite3.adapt(5, str))
row("adapt no args", lambda: sqlite3.adapt())
row("adapt kw", lambda: sqlite3.adapt(obj=5))
sqlite3.register_adapter(Q, lambda q: "QQ")
row("register_adapter", lambda: (con.execute("select ?", (Q(),)).fetchone(), sqlite3.adapt(Q()), (Q, sqlite3.PrepareProtocol) in sqlite3.adapters))
sqlite3.register_adapter(Q, lambda q: 1 / 0)
row("adapter raises", lambda: con.execute("select ?", (Q(),)).fetchone())
sqlite3.register_adapter(Q, lambda q: object())
row("adapter returns object", lambda: con.execute("select ?", (Q(),)).fetchone())
row("register_adapter int", lambda: (sqlite3.register_adapter(int, lambda i: str(i * 2)), con.execute("select ?", (5,)).fetchone(), sqlite3.adapters.pop((int, sqlite3.PrepareProtocol)) and None, con.execute("select ?", (5,)).fetchone()))
row("register_adapter bad", lambda: sqlite3.register_adapter(5, 5))
row("register_converter", lambda: (sqlite3.register_converter("MyT", lambda b: ("conv", b)), sorted(k for k in sqlite3.converters if k.startswith("MY"))))
row("register_converter int", lambda: sqlite3.register_converter(5, 5))
cd = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES)
cd.execute("create table d(a myt, b MYT(10), c integer, d \"myt x\", e date, f timestamp)")
cd.execute("insert into d values ('x', 5, 6, 1.5, '2020-01-02', '2020-01-02 03:04:05.5')")
row("decltypes", lambda: cd.execute("select a, b, c, d from d").fetchone())
row("decltypes date", lambda: cd.execute("select e, f from d").fetchone())
row("colnames", lambda: (cd.execute("select c as \"x [myt]\", c as \"y[myt]\", c as \"z [nope]\", 1 as \"w [myt]\", null as \"n [myt]\" from d").fetchone(), cd.execute("select c as \"x [myt]\", c as \"y[myt]\"from d").description))
row("colnames desc no detect", lambda: con.execute("select 1 as \"x [myt]\"").description)
row("converter raises", lambda: (sqlite3.register_converter("boom", lambda b: 1 / 0), cd.execute("select 1 as \"x [boom]\"").fetchone()))
row("date adapters", lambda: (__import__("datetime"), con.execute("select ?, ?", (__import__("datetime").date(2020, 1, 2), __import__("datetime").datetime(2020, 1, 2, 3, 4, 5, 6))).fetchone())[1])
row("Binary etc", lambda: (sqlite3.Binary is memoryview, sqlite3.Date(2020, 1, 2), sqlite3.apilevel, sqlite3.paramstyle, sqlite3.threadsafety, type(sqlite3.sqlite_version_info).__name__))
cd.close()
