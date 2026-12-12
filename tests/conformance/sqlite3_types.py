# SPDX-License-Identifier: GPL-3.0-or-later
# sqlite3 types (N6 ticket 6, plan 1.4 and 3.2): parameter adaptation (register_adapter, __conform__, adapt, which types
# skip the adapters), detect_types with PARSE_DECLTYPES and PARSE_COLNAMES (converters, the description cut), the default
# date and datetime adapters and converters with their DeprecationWarning texts, text_factory, row_factory on connection
# and cursor. Messages worded by SQLite are not printed (sqlite3_library_text).
import datetime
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
        out = "!! %s %s %s: %s" % (type(e).__name__, getattr(e, "sqlite_errorcode", "no code"), getattr(e, "sqlite_errorname", ""), ascii(str(e)))
        if e.__cause__ is not None:
            out += " cause=%s" % type(e.__cause__).__name__
    except BaseException as e:
        out = "!! %s: %s" % (type(e).__name__, ascii(str(e)))
    print("%-36s %s" % (label, out))


def drop(*types):
    for ty in types:
        sqlite3.adapters.pop((ty, sqlite3.PrepareProtocol), None)


con = sqlite3.connect(":memory:")
cur = con.cursor()


def one(sql, *params):
    return con.execute(sql, params).fetchone()


# ---- adapt, register_adapter, __conform__ ----------------------------------------------------------------------------
class P:
    def __init__(self, x):
        self.x = x

    def __conform__(self, proto):
        if proto is sqlite3.PrepareProtocol:
            return "P%d" % self.x


class Q:
    pass


class Bad:
    def __conform__(self, proto):
        raise TypeError("nope")


class Bad2:
    def __conform__(self, proto):
        raise ZeroDivisionError("conform")


class NoneConform:
    def __conform__(self, proto):
        return None


class Proto:
    @staticmethod
    def __adapt__(obj):
        if isinstance(obj, Q):
            return "from-proto"
        return None


class MyInt(int):
    pass


class MyStr(str):
    pass


class MyFloat(float):
    pass


class MyBytes(bytes):
    pass


t("conform", one, "select ?", P(3))
t("adapt conform", sqlite3.adapt, P(4))
t("adapt int", sqlite3.adapt, 5)
t("adapt Q", sqlite3.adapt, Q())
t("adapt Q alt", sqlite3.adapt, Q(), sqlite3.PrepareProtocol, "alt")
t("adapt alt None", sqlite3.adapt, Q(), sqlite3.PrepareProtocol, None)
t("adapt other proto", sqlite3.adapt, 5, str)
t("adapt no args", sqlite3.adapt)
t("adapt kw", lambda: sqlite3.adapt(obj=5))
t("adapt __adapt__ on proto", sqlite3.adapt, Q(), Proto)
t("adapt __adapt__ returns None", sqlite3.adapt, 5, Proto, "fallback")
t("conform TypeError is ignored", sqlite3.adapt, Bad(), sqlite3.PrepareProtocol, "ignored")
t("conform other error", sqlite3.adapt, Bad2(), sqlite3.PrepareProtocol, "x")
t("conform returns None", sqlite3.adapt, NoneConform(), sqlite3.PrepareProtocol, "alt2")
t("conform bind Bad", one, "select ?", Bad())
t("bind Q unadapted", one, "select ?", Q())
t("bind Q in dict", lambda: con.execute("select :a", {"a": Q()}).fetchone())
t("bind Q second param", one, "select ?, ?", 1, Q())
sqlite3.register_adapter(Q, lambda q: "QQ")
t("register_adapter", lambda: (one("select ?", Q()), sqlite3.adapt(Q()), (Q, sqlite3.PrepareProtocol) in sqlite3.adapters))
t("adapter in dict", lambda: con.execute("select :a, :b", {"a": Q(), "b": 2}).fetchone())
t("adapter exact type only", one, "select ?", type("Q2", (Q,), {})())
sqlite3.register_adapter(Q, lambda q: 1 / 0)
t("adapter raises", one, "select ?", Q())
sqlite3.register_adapter(Q, lambda q: object())
t("adapter returns object", one, "select ?", Q())
sqlite3.register_adapter(Q, lambda q: [1, 2])
t("adapter returns list", one, "select ?", Q())
sqlite3.register_adapter(Q, lambda q: None)
t("adapter returns None", one, "select ?", Q())
sqlite3.register_adapter(Q, lambda q: 2 ** 70)
t("adapter returns big int", one, "select ?", Q())
sqlite3.register_adapter(Q, lambda q: Q())
t("adapter returns Q (not re-adapted)", one, "select ?", Q())
sqlite3.register_adapter(Q, lambda q: b"\x00\x01")
t("adapter returns bytes", one, "select ?", Q())
sqlite3.register_adapter(Q, lambda q: MyStr("sub"))
t("adapter returns str subclass", one, "select ?, typeof(?)", Q(), Q())
t("register_adapter bad", sqlite3.register_adapter, 5, 5)
t("register_adapter args", sqlite3.register_adapter, int)
t("register_adapter kw", lambda: sqlite3.register_adapter(int, adapter=str))
t("adapters registry is live", lambda: ((Q, sqlite3.PrepareProtocol) in sqlite3.adapters, sqlite3.adapters.pop((Q, sqlite3.PrepareProtocol)) is not None, one("select ?", P(9))))
drop(Q, 5)

# executemany and named parameters go through the same adaptation.
cur.execute("create table a(x)")
sqlite3.register_adapter(Q, lambda q: "adapted")
cur.executemany("insert into a values (?)", [(Q(),), (P(1),), (3,), (None,), (True,), (b"b",)])
t("executemany adapted", lambda: con.execute("select x, typeof(x) from a").fetchall())
cur.execute("delete from a")
cur.executemany("insert into a values (:v)", [{"v": Q()}, {"v": P(2)}])
t("executemany dicts adapted", lambda: con.execute("select x from a").fetchall())
drop(Q)

# Which types skip the adapters: exact int, float, str and bytearray, unless an adapter exists for one of them.
sqlite3.register_adapter(bool, lambda b: "yes" if b else "no")
sqlite3.register_adapter(bytes, lambda b: b.hex())
sqlite3.register_adapter(type(None), lambda n: "none")
sqlite3.register_adapter(memoryview, lambda m: "mv")
t("adapters for bool bytes None memoryview", one, "select ?, ?, ?, ?", True, b"\x01", None, memoryview(b"x"))
drop(bool, bytes, type(None), memoryview)
t("bool binds as int", one, "select ?, typeof(?)", True, False)
sqlite3.register_adapter(MyInt, lambda i: "myint")
sqlite3.register_adapter(MyStr, lambda s: "mystr")
sqlite3.register_adapter(MyFloat, lambda f: "myfloat")
sqlite3.register_adapter(MyBytes, lambda b: "mybytes")
t("adapters for subclasses", one, "select ?, ?, ?, ?", MyInt(1), MyStr("s"), MyFloat(1.5), MyBytes(b"b"))
drop(MyInt, MyStr, MyFloat, MyBytes)
t("subclasses bind natively when unadapted", one, "select ?, ?, ?, ?, typeof(?), typeof(?)", MyInt(7), MyStr("s"), MyFloat(1.5), MyBytes(b"b"), MyInt(7), MyBytes(b"b"))
sqlite3.register_adapter(int, lambda i: "i%d" % i)
sqlite3.register_adapter(float, lambda f: "f%s" % f)
sqlite3.register_adapter(str, lambda s: s + "!")
sqlite3.register_adapter(bytearray, lambda b: bytes(b) + b"!")
t("adapters for the four exact types", one, "select ?, ?, ?, ?, ?", 5, 1.5, "s", bytearray(b"b"), True)
t("adapted int in dict", lambda: con.execute("select :a", {"a": 3}).fetchone())
t("adapter for int, big value", one, "select ?", 2 ** 70)
drop(int, float, str, bytearray)
t("after drop", one, "select ?, ?, ?, ?", 5, 1.5, "s", bytearray(b"b"))
sqlite3.register_adapter(int, lambda i: 2 ** 80)
t("adapter makes int too big", one, "select ?", 1)
drop(int)
t("int too large", one, "select ?", 2 ** 63)
t("int min", one, "select ?", -2 ** 63)
t("int below min", one, "select ?", -2 ** 63 - 1)

# date and datetime default adapters
t("date adapters", one, "select ?, ?", datetime.date(2020, 1, 2), datetime.datetime(2020, 1, 2, 3, 4, 5, 6))
t("datetime without microseconds", one, "select ?", datetime.datetime(2020, 1, 2, 3, 4, 5))
t("adapt date", sqlite3.adapt, datetime.date(2021, 3, 4))
t("adapt datetime", sqlite3.adapt, datetime.datetime(2021, 3, 4, 5, 6, 7))
t("Binary etc", lambda: (sqlite3.Binary is memoryview, sqlite3.Date(2020, 1, 2), sqlite3.Time(1, 2, 3), sqlite3.Timestamp(2020, 1, 2, 3, 4, 5), sqlite3.apilevel, sqlite3.paramstyle, sqlite3.threadsafety, type(sqlite3.sqlite_version_info).__name__))
t("Binary binds a blob", one, "select typeof(?), ?", sqlite3.Binary(b"ab"), sqlite3.Binary(b"ab"))

# ---- converters --------------------------------------------------------------------------------------------------------
t("register_converter", lambda: (sqlite3.register_converter("MyT", lambda b: ("conv", b)), sorted(k for k in sqlite3.converters if k.startswith("MY"))))
t("register_converter int", sqlite3.register_converter, 5, 5)
t("register_converter args", sqlite3.register_converter, "x")
t("converters registry is live", lambda: (sqlite3.converters["MYT"](b"z"), sqlite3.converters.pop("MYT") is not None, sqlite3.register_converter("myt", lambda b: ("conv", b))))
cd = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES)
cd.execute("create table d(a myt, b MYT(10), c integer, d \"myt x\", e date, f timestamp, g, h MyT not null)")
cd.execute("insert into d values ('x', 5, 6, 1.5, '2020-01-02', '2020-01-02 03:04:05.5', 7, 'h')")
t("decltypes", lambda: cd.execute("select a, b, c, d from d").fetchone())
t("decltypes more", lambda: cd.execute("select g, h from d").fetchone())
t("decltypes date", lambda: cd.execute("select e, f from d").fetchone())
t("decltypes description", lambda: [x[0] for x in cd.execute("select a, b from d").description])
t("colnames", lambda: cd.execute("select c as \"x [myt]\", c as \"y[myt]\", c as \"z [nope]\", 1 as \"w [myt]\", null as \"n [myt]\" from d").fetchone())
t("colnames description", lambda: cd.execute("select c as \"x [myt]\", c as \"y[myt]\"from d").description)
t("colnames wins over decltypes", lambda: cd.execute("select a as \"a [date]\" from d").fetchone())
t("colnames last bracket", lambda: cd.execute("select c as \"[nope] [myt]\" from d").fetchone())
t("colnames unclosed", lambda: cd.execute("select c as \"x [myt\" from d").fetchone())
t("colnames bracket first", lambda: (cd.execute("select c as \"[myt]\" from d").fetchone(), cd.execute("select c as \"[myt]\" from d").description[0][0]))
t("colnames unknown falls to decltype", lambda: cd.execute("select a as \"x [nope]\" from d").fetchone())
t("colnames case", lambda: cd.execute("select c as \"x [MyT]\", c as \"x [mYt]\" from d").fetchone())
t("converter for NULL, empty, blob", lambda: (cd.execute("select null as \"a [myt]\", '' as \"b [myt]\", x'' as \"c [myt]\", x'00' as \"d [myt]\", 'a' as \"e [myt]\"").fetchone()))
t("converter gets the text of numbers", lambda: cd.execute("select 1 as \"a [myt]\", 1.5 as \"b [myt]\", -0.0 as \"c [myt]\", 9223372036854775807 as \"d [myt]\"").fetchone())
t("converter gets bytes of text", lambda: cd.execute("select cast(x'61ff62' as text) as \"a [myt]\", cast(x'610062' as text) as \"b [myt]\"").fetchone())
sqlite3.register_converter("types", lambda b: (type(b).__name__, len(b)))
t("converter argument type", lambda: cd.execute("select 'héllo' as \"a [types]\", x'0102' as \"b [types]\"").fetchone())
sqlite3.register_converter("noneconv", None)
t("converter None is not called", lambda: cd.execute("select 5 as \"a [noneconv]\"").fetchone())
sqlite3.register_converter("boom", lambda b: 1 / 0)
t("converter raises", lambda: cd.execute("select 1 as \"x [boom]\"").fetchone())
t("converter raises on 2nd row", lambda: cd.execute("select case when value = 2 then 'boom' else 'ok' end as \"x [boom]\" from (select 1 as value union all select 2)").fetchall())
t("converter not called for other column", lambda: cd.execute("select 1 as \"x [boom]\", 2").description)
sqlite3.register_converter("one", lambda b: 1)
sqlite3.register_converter("tuple", lambda b: (b, b))
t("converter results", lambda: cd.execute("select 'q' as \"a [one]\", 'q' as \"b [tuple]\"").fetchone())
sqlite3.register_converter("nonecall", lambda b: None)
t("converter returns None", lambda: cd.execute("select 1 as \"a [nonecall]\"").fetchone())
sqlite3.register_converter("notcallable", 5)
t("converter not callable", lambda: cd.execute("select 1 as \"a [notcallable]\"").fetchone())
t("converter with text_factory bytes", lambda: (setattr(cd, "text_factory", bytes), cd.execute("select 'a' as \"a [types]\", 'b'").fetchone(), setattr(cd, "text_factory", str))[1])
t("converter and executemany returning", lambda: cd.executemany("insert into d(a, h) values (?, 'h') returning a", [("r1",)]).fetchall())
c2 = cd.cursor()
t("converter on a fresh execute", lambda: (c2.execute("select a from d where a = 'x'").fetchall(), c2.execute("select a as plain from d where a = 'x'").fetchall()))
t("converter by decltype again", lambda: (c2.execute("select a from d where a = 'x'").fetchall(), c2.execute("select 1").fetchall()))
t("converters in iteration", lambda: list(cd.execute("select a from d where a = 'x'")))
t("converters in fetchmany", lambda: cd.execute("select a, b from d where a = 'x'").fetchmany(5))
def decl_only_names():
    c = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
    try:
        return [x[0] for x in c.execute("select 1 as \"x [myt]\"").description]
    finally:
        c.close()

t("detect_types only DECLTYPES keeps names", decl_only_names)
cdt = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
cdt.execute("create table z(a myt)")
cdt.execute("insert into z values ('v')")
t("DECLTYPES ignores brackets", lambda: cdt.execute("select a as \"x [types]\" from z").fetchone())
cdc = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_COLNAMES)
cdc.execute("create table z(a myt)")
cdc.execute("insert into z values ('v')")
t("COLNAMES ignores decltypes", lambda: (cdc.execute("select a from z").fetchone(), cdc.execute("select a as \"x [types]\" from z").fetchone()))
t("no detect_types", lambda: con.execute("select 1 as \"x [myt]\"").description)
t("detect_types bad", lambda: sqlite3.connect(":memory:", detect_types="x"))


# the cast map is built by execute (after its first step), not by the fetch
def late_register():
    cur = cd.execute('select 1 as "a [late]"')
    sqlite3.register_converter("late", lambda b: ("late", b))
    return cur.fetchone()


def late_remove():
    sqlite3.register_converter("gone", lambda b: ("gone", b))
    cur = cd.execute('select 1 as "a [gone]"')
    del sqlite3.converters["GONE"]
    return cur.fetchone()


def swap_midway():
    sqlite3.register_converter("swap", lambda b: ("v1", b))
    cur = cd.execute('select 1 as "a [swap]" union all select 2')
    first = cur.fetchone()
    sqlite3.register_converter("swap", lambda b: ("v2", b))
    return first, cur.fetchone()


class BoomKey(str):
    def __hash__(self):
        return hash("BOOMK")

    def __eq__(self, other):
        raise ZeroDivisionError("eq")


def build_failure():
    sqlite3.converters[BoomKey("BOOMK")] = lambda b: b
    cur = cd.cursor()
    try:
        cur.execute('select 1 as "a [boomk]"')
    except sqlite3.Error as e:
        return type(e).__name__, str(e), type(e.__cause__).__name__, cur.rowcount, cur.description
    finally:
        for k in [k for k in sqlite3.converters if type(k) is BoomKey]:
            del sqlite3.converters[k]
    return "no error", cur.rowcount


t("converter registered after execute", late_register)
t("converter removed after execute", late_remove)
t("converter replaced between rows", swap_midway)
t("map build failure from execute", build_failure)
t("execute works after a map failure", lambda: cd.execute("select 1 as a").fetchone())
for name in ("LATE", "GONE", "SWAP"):
    sqlite3.converters.pop(name, None)
for conn in (cd, cdt, cdc):
    conn.close()

# ---- text_factory ------------------------------------------------------------------------------------------------------
cur.execute("create table bad(a)")
cur.execute("insert into bad values (cast(x'61ff62' as text))")
t("bad utf8", lambda: cur.execute("select a as col from bad").fetchone())
t("bad utf8 long", lambda: cur.execute("select cast(? as text) as c", (b"\xff" * 300,)).fetchone())
t("bad utf8 nul", lambda: cur.execute("select cast(x'6100ff62' as text) as c").fetchone())
t("bad utf8 fetchall", lambda: cur.execute("select 'ok' union all select cast(x'ff' as text)").fetchall())
con.text_factory = bytes
t("text_factory bytes", lambda: cur.execute("select 'x', a from bad").fetchone())
con.text_factory = bytearray
t("text_factory bytearray", lambda: cur.execute("select 'x', 1, x'01'").fetchone())
con.text_factory = lambda b: (type(b).__name__, b)
t("text_factory callable", lambda: cur.execute("select 'x', a, 1, x'01' from bad").fetchone())
con.text_factory = lambda b: b.decode("latin-1")
t("text_factory latin-1", lambda: cur.execute("select a from bad").fetchone())
con.text_factory = lambda b: b[:1]
t("text_factory slice", lambda: cur.execute("select 'abc'").fetchone())
con.text_factory = lambda b: 1 / 0
t("text_factory raises", lambda: cur.execute("select 'x'").fetchone())
t("text_factory not used for numbers", lambda: cur.execute("select 1, 1.5, null, x'0a'").fetchone())
con.text_factory = 5
t("text_factory 5", lambda: cur.execute("select 'x'").fetchone())
con.text_factory = None
t("text_factory None", lambda: cur.execute("select 'x'").fetchone())
con.text_factory = str
t("text nul", lambda: cur.execute("select cast(x'610062' as text)").fetchone())
t("text_factory str again", lambda: (con.text_factory is str, cur.execute("select 'é'").fetchone()))
t("text_factory bytes then fetch order", lambda: (setattr(con, "text_factory", bytes), con.execute("select 'a', 'b'").fetchall(), setattr(con, "text_factory", str))[1])
other = sqlite3.connect(":memory:")
other.text_factory = bytes
t("text_factory is per connection", lambda: (other.execute("select 'a'").fetchone(), con.execute("select 'a'").fetchone()))
other.close()

# non-BMP and other strings, printed as code points
s = "a\U0001F600b€é\u0000z"
t("round trip", lambda: [hex(ord(ch)) for ch in one("select ?", s)[0]])
t("round trip stored", lambda: (cur.execute("create table u(s)"), cur.execute("insert into u values (?)", (s,)), [hex(ord(ch)) for ch in cur.execute("select s from u").fetchone()[0]])[2])
t("length in sqlite", one, "select length(?), length(cast(? as blob))", s, s)
t("lone surrogate", one, "select ?", "\ud800")
t("lone surrogate in dict", lambda: con.execute("select :a", {"a": "x\udfff"}).fetchone())
t("surrogate as text_factory input", lambda: (setattr(con, "text_factory", bytes), con.execute("select cast(x'eda080' as text)").fetchone(), setattr(con, "text_factory", str))[1])
t("overlong utf8", lambda: con.execute("select cast(x'c080' as text) as c").fetchone())

# ---- row_factory ---------------------------------------------------------------------------------------------------------
con.row_factory = lambda c, r: (type(c).__name__, r)
t("row_factory fn", lambda: con.execute("select 1").fetchone())
t("row_factory per new cursor", lambda: (con.cursor().row_factory is con.row_factory, con.cursor().execute("select 2").fetchone()))
cur2 = con.cursor()
cur2.row_factory = None
t("cursor row_factory None", lambda: cur2.execute("select 1").fetchone())
cur2.row_factory = lambda c, r: list(r)
t("cursor row_factory list", lambda: cur2.execute("select 1, 2").fetchall())
t("connection factory unchanged", lambda: con.execute("select 3").fetchone())
con.row_factory = None
t("old cursor keeps factory", lambda: (cur2.execute("select 1").fetchone(), con.execute("select 4").fetchone()))
con.row_factory = lambda c, r: 1 / 0
t("row_factory raises", lambda: con.execute("select 1").fetchone())
t("row_factory raises fetchall", lambda: con.execute("select 1 union all select 2").fetchall())
con.row_factory = 5
t("row_factory 5", lambda: con.execute("select 1").fetchone())
con.row_factory = lambda c, r: None
t("row_factory returns None", lambda: con.execute("select 1 union all select 2").fetchall())
t("row_factory returns None, fetchone", lambda: con.execute("select 1").fetchone())


def dict_factory(c, r):
    return {d[0]: v for d, v in zip(c.description, r)}


con.row_factory = dict_factory
t("dict factory", lambda: con.execute("select 1 as a, 'b' as b").fetchall())
t("dict factory iteration", lambda: list(con.execute("select 1 as a union all select 2")))
t("dict factory fetchmany", lambda: con.execute("select 1 as a union all select 2 union all select 3").fetchmany(2))
t("dict factory insert returning", lambda: con.execute("insert into a values (7) returning x").fetchall())
con.row_factory = None
con.row_factory = sqlite3.Row
r = con.execute("select 1 as a, 'x' as b").fetchone()
t("Row factory", lambda: (type(r).__name__, r["a"], r[1], tuple(r)))
cur3 = con.cursor()
t("cursor Row factory", lambda: (type(cur3.execute("select 1").fetchone()).__name__, cur3.row_factory is sqlite3.Row))
con.row_factory = None
t("no factory", lambda: (cur.row_factory, type(con.execute("select 1").fetchone()).__name__))
t("row_factory delete", lambda: delattr(con, "row_factory"))
t("cursor row_factory delete", lambda: delattr(cur, "row_factory"))
t("text_factory delete", lambda: delattr(con, "text_factory"))
cur.close()
con.close()
