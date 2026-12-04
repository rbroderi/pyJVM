# N6 sqlite3 planning probe 1: CPython reference behaviour. Prints one row per fact; no addresses, no versions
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


# ---------------------------------------------------------------- A surface
section("A surface")
kinds = {}
for n in sorted(dir(_sqlite3)):
    v = getattr(_sqlite3, n)
    k = type(v).__name__
    if isinstance(v, int) and not isinstance(v, bool):
        k = "int=%d" % v
    kinds[n] = k
print("names", len(kinds))
for n, k in kinds.items():
    if not k.startswith("int="):
        print("  ", n, k)
import hashlib
print("int-table sha", hashlib.sha256(repr(sorted((n, k) for n, k in kinds.items() if k.startswith("int="))).encode()).hexdigest()[:16],
      sum(1 for k in kinds.values() if k.startswith("int=")))
for T in (sqlite3.Connection, sqlite3.Cursor, sqlite3.Row, sqlite3.Blob, sqlite3.PrepareProtocol):
    print(T.__name__, T.__module__, T.__qualname__, repr(T), [b.__name__ for b in T.__mro__],
          "basetype", bool(T.__flags__ & (1 << 10)), "immutable", bool(T.__flags__ & (1 << 8)), "heap", bool(T.__flags__ & (1 << 9)))
    print("   ", [n for n in sorted(T.__dict__)])
for E in ("Warning", "Error", "InterfaceError", "DatabaseError", "DataError", "OperationalError", "IntegrityError",
          "InternalError", "ProgrammingError", "NotSupportedError"):
    c = getattr(sqlite3, E)
    print(E, c.__module__, c.__qualname__, [b.__name__ for b in c.__mro__], sorted(n for n in c.__dict__))
row("exc pickle", lambda: pickle.loads(pickle.dumps(sqlite3.OperationalError("x"))).args)
row("exc class attr set", lambda: setattr(sqlite3.Error, "zzz", 1))
row("Connection attr set", lambda: setattr(sqlite3.Connection, "zzz", 1))
row("Blob()", lambda: sqlite3.Blob())
row("Row()", lambda: sqlite3.Row())
row("PrepareProtocol()", lambda: type(sqlite3.PrepareProtocol()).__name__)
row("Cursor()", lambda: sqlite3.Cursor())
row("Cursor(1)", lambda: sqlite3.Cursor(1))
row("Connection()", lambda: sqlite3.Connection())
row("connect(1)", lambda: sqlite3.connect(1))
row("connect(None)", lambda: sqlite3.connect(None))
row("connect nul", lambda: sqlite3.connect("a\0b"))
row("connect bytes", lambda: sqlite3.connect(b":memory:").close())
row("connect baddir", lambda: sqlite3.connect(os.path.join(tempfile.gettempdir(), "n6-no-such-dir", "x.db")))
row("connect 2 pos", lambda: sqlite3.connect(":memory:", 5.0).close())
row("connect timeout str", lambda: sqlite3.connect(":memory:", timeout="x"))
row("connect detect str", lambda: sqlite3.connect(":memory:", detect_types="x"))
row("connect iso bad", lambda: sqlite3.connect(":memory:", isolation_level="X"))
row("connect iso int", lambda: sqlite3.connect(":memory:", isolation_level=1))
row("connect iso nul", lambda: sqlite3.connect(":memory:", isolation_level="DEFERRED\0"))
row("connect autocommit 2", lambda: sqlite3.connect(":memory:", autocommit=2))
row("connect cached -1", lambda: sqlite3.connect(":memory:", cached_statements=-1))
row("connect cached 0", lambda: sqlite3.connect(":memory:", cached_statements=0).execute("select 1").fetchone())
row("connect bad kw", lambda: sqlite3.connect(":memory:", nope=1))
row("connect factory", lambda: type(sqlite3.connect(":memory:", factory=type("F", (sqlite3.Connection,), {}))).__name__)
row("connect uri", lambda: sqlite3.connect("file:n6mem?mode=memory", uri=True).execute("select 1").fetchone())
row("module repr", lambda: (_sqlite3.__name__, type(_sqlite3.connect).__name__, _sqlite3.connect.__module__, _sqlite3.adapt.__name__))
row("adapters/converters", lambda: (type(_sqlite3.adapters).__name__, type(_sqlite3.converters).__name__))
row("sqlite3 py names", lambda: sorted(set(dir(sqlite3)) - set(dir(_sqlite3)) - {"__builtins__", "__cached__", "__path__", "__file__"}))
row("sqlite3.version", lambda: sqlite3.version)
row("sqlite3.version_info", lambda: sqlite3.version_info)
row("dbapi2 conv keys", lambda: sorted(sqlite3.converters))
row("dbapi2 adapters", lambda: sorted((k[0].__name__, k[1].__name__) for k in sqlite3.adapters))
row("keywords", lambda: (len(_sqlite3.SQLITE_KEYWORDS), type(_sqlite3.SQLITE_KEYWORDS).__name__, _sqlite3.SQLITE_KEYWORDS[:3]))

# ---------------------------------------------------------------- B core
section("B core")
con = sqlite3.connect(":memory:")
cur = con.cursor()
row("con repr", lambda: repr(con))
row("cur repr", lambda: repr(cur))
row("con defaults", lambda: (con.isolation_level, con.autocommit, con.in_transaction, con.row_factory, con.text_factory, con.total_changes))
row("cur defaults", lambda: (cur.arraysize, cur.description, cur.lastrowid, cur.rowcount, cur.row_factory, cur.connection is con))
row("execute ret", lambda: cur.execute("create table t(a, b)") is cur)
row("con.execute ret", lambda: type(con.execute("select 1")).__name__)
row("insert rowcount", lambda: (cur.execute("insert into t values (1, 'x')").rowcount, cur.lastrowid, con.in_transaction, con.total_changes))
row("executemany", lambda: (cur.executemany("insert into t values (?, ?)", iter([(2, "y"), (3, "z")])).rowcount, cur.lastrowid))
row("select desc", lambda: cur.execute("select a, b as bee, a+1 from t").description)
row("select rowcount", lambda: cur.rowcount)
row("fetchone", lambda: cur.fetchone())
row("fetchmany", lambda: cur.fetchmany())
row("fetchmany(5)", lambda: cur.fetchmany(5))
row("fetchmany size kw", lambda: cur.execute("select a from t").fetchmany(size=2))
row("fetchall", lambda: cur.fetchall())
row("fetchone done", lambda: cur.fetchone())
row("desc after done", lambda: cur.description)
row("iter", lambda: list(cur.execute("select a from t order by a")))
row("next exhausted", lambda: next(cur))
row("types", lambda: cur.execute("select 1, 1.5, 'x', x'00ff', null, 9223372036854775807, -9223372036854775808").fetchone())
row("bind types", lambda: cur.execute("select ?, ?, ?, ?, ?, ?", (1, 1.5, "x", b"\0\xff", None, True)).fetchone())
row("bind bytearray/mv", lambda: cur.execute("select ?, ?", (bytearray(b"ab"), memoryview(b"cd"))).fetchone())
row("bind typeof", lambda: cur.execute("select typeof(?), typeof(?), typeof(?), typeof(?), typeof(?)", (1, 1.5, "x", b"", None)).fetchone())
row("bind int subclass", lambda: cur.execute("select ?", (type("I", (int,), {})(5),)).fetchone())
row("bind str subclass", lambda: cur.execute("select ?", (type("S", (str,), {})("s"),)).fetchone())
row("bind float nan/inf", lambda: cur.execute("select ?, ?", (float("nan"), float("inf"))).fetchone())
row("bind 2**63", lambda: cur.execute("select ?", (2 ** 63,)))
row("bind -2**63-1", lambda: cur.execute("select ?", (-2 ** 63 - 1,)))
row("bind object", lambda: cur.execute("select ?", (object(),)))
row("bind object named", lambda: cur.execute("select :a", {"a": object()}))
row("bind surrogate", lambda: cur.execute("select ?", ("\ud800",)))
row("bind nonbmp", lambda: [hex(ord(c)) for c in cur.execute("select ?", ("a\U0001F600é",)).fetchone()[0]])
row("bind str nul", lambda: cur.execute("select ?, length(?)", ("a\0b", "a\0b")).fetchone())
row("named", lambda: cur.execute("select :a, :b, :a", {"a": 1, "b": 2}).fetchone())
row("named @ $", lambda: cur.execute("select @a, $b", {"a": 1, "b": 2}).fetchone())
row("named missing", lambda: cur.execute("select :a", {}))
row("named with seq", lambda: cur.execute("select :a", (1,)).fetchone())
row("named ?1 with seq", lambda: cur.execute("select ?1, ?2", (1, 2)).fetchone())
row("qmark with dict", lambda: cur.execute("select ?", {"a": 1}))
row("too few", lambda: cur.execute("select ?, ?", (1,)))
row("too many", lambda: cur.execute("select ?", (1, 2)))
row("params str", lambda: cur.execute("select ?", "x").fetchone())
row("params int", lambda: cur.execute("select ?", 1))
row("params set", lambda: cur.execute("select ?", {1}))
row("params list", lambda: cur.execute("select ?", [1]).fetchone())
row("params generator", lambda: cur.execute("select ?", (x for x in [1])))
row("params dict subclass", lambda: cur.execute("select :a", type("D", (dict,), {"__missing__": lambda s, k: 7})()).fetchone())
row("params kw", lambda: cur.execute("select ?", parameters=(1,)))
row("sql int", lambda: cur.execute(1))
row("sql bytes", lambda: cur.execute(b"select 1"))
row("sql nul", lambda: cur.execute("select 1\0"))
row("sql surrogate", lambda: cur.execute("select '\ud800'"))
row("sql empty", lambda: (cur.execute("").fetchall(), cur.description, cur.rowcount))
row("sql comment only", lambda: cur.execute("-- hi").fetchall())
row("sql two stmts", lambda: cur.execute("select 1; select 2"))
row("sql trailing ws/comment", lambda: cur.execute("select 1; -- c\n  /* d */ ").fetchall())
row("sql trailing semi junk", lambda: cur.execute("select 1;;").fetchall())
row("syntax error", lambda: cur.execute("selec 1"))
row("no table", lambda: cur.execute("select * from nope"))
row("constraint", lambda: (cur.execute("create table u(a unique)"), cur.execute("insert into u values (1)"), cur.execute("insert into u values (1)")))
row("constraint notnull", lambda: (cur.execute("create table nn(a not null)"), cur.execute("insert into nn values (null)")))
row("executemany select", lambda: cur.executemany("select ?", [(1,)]))
row("executemany dml returning", lambda: cur.executemany("insert into t values (?, ?) returning a", [(8, 8)]).fetchall())
row("executemany not iterable", lambda: cur.executemany("insert into t values (?, ?)", 5))
row("executemany str sql int", lambda: cur.executemany(5, []))
row("executemany empty", lambda: cur.executemany("insert into t values (?, ?)", []).rowcount)
row("executescript", lambda: (cur.executescript("create table s(a); insert into s values (1); insert into s values (2);") is cur, cur.rowcount, cur.description))
row("executescript nul", lambda: cur.executescript("select 1\0"))
row("executescript int", lambda: cur.executescript(1))
row("executescript err", lambda: cur.executescript("select 1; selec 2;"))
row("executescript incomplete", lambda: cur.executescript("select 1; select"))
row("rowcount select after dml", lambda: (cur.execute("update t set b = b").rowcount, cur.execute("select 1").rowcount))
row("rowcount returning", lambda: (cur.execute("update t set b = b returning a").rowcount, cur.fetchall() and None, cur.rowcount))
row("rowcount create", lambda: cur.execute("create table rc(a)").rowcount)
row("rowcount delete", lambda: cur.execute("delete from s").rowcount)
row("lastrowid replace", lambda: (cur.execute("insert or replace into u values (1)").lastrowid, cur.execute("select 1").lastrowid))
row("lastrowid fresh cursor", lambda: con.cursor().lastrowid)
row("arraysize set", lambda: (setattr(cur, "arraysize", 3), cur.arraysize, cur.execute("select a from t").fetchmany()))
row("arraysize -1", lambda: setattr(cur, "arraysize", -1))
row("arraysize 2**32", lambda: setattr(cur, "arraysize", 2 ** 32))
row("arraysize str", lambda: setattr(cur, "arraysize", "x"))
row("fetchmany -1", lambda: cur.execute("select a from t").fetchmany(-1))
row("fetchmany 2**32", lambda: cur.execute("select a from t").fetchmany(2 ** 32))
row("fetchmany 0", lambda: cur.execute("select a from t").fetchmany(0))
cur.arraysize = 1
row("setinputsizes", lambda: (cur.setinputsizes(1), cur.setoutputsize(1), cur.setoutputsize(1, 2)))
row("complete_statement", lambda: (sqlite3.complete_statement("select 1;"), sqlite3.complete_statement("select 1"), sqlite3.complete_statement(statement=";")))
row("complete_statement int", lambda: sqlite3.complete_statement(1))
row("con call", lambda: type(con("select 1")).__name__)
row("con call 2", lambda: con("select 1; select 2"))
row("con call int", lambda: con(1))
row("cursor factory", lambda: type(con.cursor(type("C", (sqlite3.Cursor,), {}))).__name__)
row("cursor factory bad", lambda: con.cursor(lambda c: 5))
row("cursor factory kw", lambda: type(con.cursor(factory=sqlite3.Cursor)).__name__)
row("cur.connection set", lambda: setattr(cur, "connection", None))
row("cur.description set", lambda: setattr(cur, "description", None))
row("cur.rowcount set", lambda: setattr(cur, "rowcount", 5))
row("cur.lastrowid set", lambda: setattr(cur, "lastrowid", 5))
row("con.total_changes set", lambda: setattr(con, "total_changes", 5))
row("con.in_transaction set", lambda: setattr(con, "in_transaction", 5))
row("con extra attr", lambda: setattr(con, "zzz", 5))
row("cur extra attr", lambda: setattr(cur, "zzz", 5))
row("del con.isolation_level", lambda: delattr(con, "isolation_level"))
row("del con.row_factory", lambda: delattr(con, "row_factory"))
row("del con.autocommit", lambda: delattr(con, "autocommit"))


class NoInit(sqlite3.Cursor):
    def __init__(self, c):
        pass


row("cursor no init", lambda: NoInit(con).execute("select 1"))
row("cursor no init close", lambda: NoInit(con).close())
row("cursor no init fetch", lambda: NoInit(con).fetchone())


class ConNoInit(sqlite3.Connection):
    def __init__(self, *a):
        pass


row("con no init", lambda: ConNoInit(":memory:").cursor())
row("con no init close", lambda: ConNoInit(":memory:").close())
row("con no init attr", lambda: ConNoInit(":memory:").isolation_level)
row("con no init in_tx", lambda: ConNoInit(":memory:").in_transaction)
row("con reinit", lambda: (con2 := sqlite3.connect(":memory:"), con2.execute("create table q(a)"), con2.__init__(":memory:"), con2.execute("select * from q"))[-1])


def recursive():
    c = con.cursor()

    def gen():
        c.execute("select 1")
        yield (1, 1)
    c.executemany("insert into t values (?, ?)", gen())


row("recursive cursor", recursive)


def recursive2():
    c = con.cursor()
    con.create_function("recur", 0, lambda: c.execute("select 1").fetchone()[0])
    return c.execute("select recur()").fetchone()


row("recursive via function", recursive2)
c3 = con.cursor()
c3.close()
row("closed cursor execute", lambda: c3.execute("select 1"))
row("closed cursor fetchone", lambda: c3.fetchone())
row("closed cursor close", lambda: c3.close())
row("closed cursor iter", lambda: next(iter(c3)))
row("closed cursor desc", lambda: (c3.description, c3.rowcount, c3.arraysize))
row("closed cursor executescript", lambda: c3.executescript("select 1"))

# ---------------------------------------------------------------- C text / factories
section("C text and row factories")
cur.execute("create table bad(a)")
cur.execute("insert into bad values (cast(x'61ff62' as text))")
row("bad utf8", lambda: cur.execute("select a as col from bad").fetchone())
row("bad utf8 long", lambda: cur.execute("select cast(? as text) as c", (b"\xff" * 300,)).fetchone())
con.text_factory = bytes
row("text_factory bytes", lambda: cur.execute("select 'x', a from bad").fetchone())
con.text_factory = bytearray
row("text_factory bytearray", lambda: cur.execute("select 'x'").fetchone())
con.text_factory = lambda b: (type(b).__name__, b)
row("text_factory callable", lambda: cur.execute("select 'x'").fetchone())
con.text_factory = sqlite3.OptimizedUnicode if hasattr(sqlite3, "OptimizedUnicode") else str
con.text_factory = lambda b: 1 / 0
row("text_factory raises", lambda: cur.execute("select 'x'").fetchone())
con.text_factory = 5
row("text_factory 5", lambda: cur.execute("select 'x'").fetchone())
con.text_factory = str
row("text nul", lambda: cur.execute("select cast(x'610062' as text)").fetchone())
con.row_factory = sqlite3.Row
r = con.execute("select 1 as a, 2 as B, 3 as a").fetchone()
row("Row basics", lambda: (type(r).__name__, len(r), r[0], r["a"], r["A"], r["b"], r[-1], r[0:2], r.keys(), tuple(r), list(r)))
row("Row repr", lambda: repr(r))
row("Row idx err", lambda: r[5])
row("Row -idx err", lambda: r[-5])
row("Row key err", lambda: r["zz"])
row("Row type err", lambda: r[1.5])
row("Row big idx", lambda: r[2 ** 70])
row("Row nonascii key", lambda: con.execute("select 1 as Ä").fetchone()["ä"])
row("Row eq/hash", lambda: (r == con.execute("select 1 as a, 2 as B, 3 as a").fetchone(), hash(r) == hash(con.execute("select 1 as a, 2 as B, 3 as a").fetchone()), r == (1, 2, 3), r != 5, r == con.execute("select 1 as x, 2 as B, 3 as a").fetchone()))
row("Row lt", lambda: r < r)
row("Row new bad cursor", lambda: sqlite3.Row(5, (1,)))
row("Row new bad data", lambda: sqlite3.Row(cur, [1]))
row("Row new kw", lambda: sqlite3.Row(cursor=cur, data=(1,)))
row("Row new ok", lambda: tuple(sqlite3.Row(con.execute("select 1 as z"), (9,))))
row("Row new keys mismatch", lambda: sqlite3.Row(con.execute("select 1 as z"), (9, 8)).keys())
row("Row no desc", lambda: sqlite3.Row(con.cursor(), (9,)).keys())
row("Row pickle", lambda: pickle.dumps(r))
row("Row subclass", lambda: type("R", (sqlite3.Row,), {})(con.execute("select 1 as z"), (9,))["z"])
row("Row contains/reversed", lambda: (2 in r, list(reversed(r))))
con.row_factory = lambda c, t: (type(c).__name__, t)
row("row_factory fn", lambda: con.execute("select 1").fetchone())
cur2 = con.cursor()
cur2.row_factory = None
row("cursor row_factory None", lambda: cur2.execute("select 1").fetchone())
con.row_factory = lambda c, t: 1 / 0
row("row_factory raises", lambda: con.execute("select 1").fetchone())
con.row_factory = 5
row("row_factory 5", lambda: con.execute("select 1").fetchone())
con.row_factory = None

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

# ---------------------------------------------------------------- E transactions
section("E transactions")
ct = sqlite3.connect(":memory:")
row("legacy begin", lambda: (ct.execute("create table t(a)") and None, ct.in_transaction, ct.execute("insert into t values (1)") and None, ct.in_transaction, ct.commit(), ct.in_transaction))
row("legacy select no begin", lambda: (ct.execute("select 1") and None, ct.in_transaction))
row("legacy update/delete/replace", lambda: [(ct.execute(s) and None, ct.in_transaction, ct.rollback())[1] for s in ("update t set a=a", "delete from t where 0", "replace into t values (5)", "  /* c */ insert into t values (6)", "with x as (select 1) insert into t select * from x", "create table z1(a)", "pragma user_version=1")])
row("legacy executescript commits", lambda: (ct.execute("insert into t values (2)") and None, ct.in_transaction, ct.executescript("select 1") and None, ct.in_transaction))
row("isolation set", lambda: [(setattr(ct, "isolation_level", v), ct.isolation_level)[1] for v in ("", "DEFERRED", "immediate", "Exclusive", None)])
row("isolation None commits", lambda: (setattr(ct, "isolation_level", ""), ct.execute("insert into t values (3)") and None, ct.in_transaction, setattr(ct, "isolation_level", None), ct.in_transaction))
row("isolation bad", lambda: setattr(ct, "isolation_level", "x"))
row("isolation int", lambda: setattr(ct, "isolation_level", 1))
row("isolation None no begin", lambda: (ct.execute("insert into t values (4)") and None, ct.in_transaction))
ct.isolation_level = ""
row("with commit", lambda: (ct.__enter__() is ct, ct.execute("insert into t values (5)") and None, ct.__exit__(None, None, None), ct.in_transaction))
row("with rollback", lambda: (ct.execute("insert into t values (6)") and None, ct.__exit__(ValueError, ValueError(), None), ct.in_transaction, ct.execute("select count(*) from t where a=6").fetchone()))
row("autocommit get/set", lambda: [(setattr(ct, "autocommit", v), ct.autocommit, ct.in_transaction)[1:] for v in (True, False, True, sqlite3.LEGACY_TRANSACTION_CONTROL, False)])
row("autocommit False commit", lambda: (ct.commit(), ct.in_transaction, ct.rollback(), ct.in_transaction))
row("autocommit False executescript", lambda: (ct.executescript("insert into t values (7)") and None, ct.in_transaction))
row("autocommit False exit", lambda: (ct.__exit__(None, None, None), ct.in_transaction))
row("autocommit False isolation", lambda: (setattr(ct, "isolation_level", None), ct.isolation_level, ct.in_transaction))
row("autocommit bad", lambda: setattr(ct, "autocommit", 2))
row("autocommit str", lambda: setattr(ct, "autocommit", "x"))
row("autocommit 1", lambda: (setattr(ct, "autocommit", 1), ct.autocommit))
row("autocommit True commit", lambda: (setattr(ct, "autocommit", True), ct.commit(), ct.rollback(), ct.execute("insert into t values (8)") and None, ct.in_transaction))
row("autocommit True explicit begin", lambda: (ct.execute("begin") and None, ct.in_transaction, ct.__exit__(None, None, None), ct.in_transaction, ct.execute("rollback") and None))
row("autocommit False close", lambda: (c := sqlite3.connect(":memory:", autocommit=False), c.in_transaction, c.close())[1])
row("commit no tx", lambda: (ct.commit(), ct.rollback()))
ct.close()
row("closed commit", lambda: ct.commit())
row("closed rollback", lambda: ct.rollback())
row("closed cursor()", lambda: ct.cursor())
row("closed execute", lambda: ct.execute("select 1"))
row("closed close", lambda: ct.close())
row("closed attrs", lambda: (ct.isolation_level, ct.autocommit, ct.row_factory))
row("closed in_transaction", lambda: ct.in_transaction)
row("closed total_changes", lambda: ct.total_changes)
row("closed set isolation", lambda: setattr(ct, "isolation_level", None))
row("closed set autocommit", lambda: setattr(ct, "autocommit", True))
row("closed enter", lambda: ct.__enter__())
row("closed exit", lambda: ct.__exit__(None, None, None))
row("closed interrupt", lambda: ct.interrupt())
row("closed create_function", lambda: ct.create_function("f", 0, lambda: 1))
row("closed backup", lambda: ct.backup(con))
row("closed iterdump", lambda: list(ct.iterdump()))
row("closed getlimit", lambda: ct.getlimit(0))
row("closed serialize", lambda: ct.serialize())
row("closed call", lambda: ct("select 1"))
row("closed repr", lambda: repr(ct))
cc = sqlite3.connect(":memory:")
ccur = cc.execute("select 1 union select 2")
cc.close()
row("cursor of closed con fetch", lambda: ccur.fetchone())
row("cursor of closed con exec", lambda: ccur.execute("select 1"))
row("cursor of closed con close", lambda: ccur.close())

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

# ---------------------------------------------------------------- G blob
section("G blob")
bcon = sqlite3.connect(":memory:")
bcon.execute("create table b(id integer primary key, d blob)")
bcon.execute("insert into b values (1, zeroblob(10))")
bcon.execute("insert into b values (2, 'text')")
bcon.execute("insert into b values (3, null)")
bl = bcon.blobopen("b", "d", 1)
row("blob type", lambda: (type(bl).__name__, len(bl), bl.tell(), repr(bl)[:22]))
row("blob write/read", lambda: (bl.write(b"hello"), bl.tell(), bl.seek(0), bl.read(3), bl.read(), bl.read(), bl.tell()))
row("blob read(-5)", lambda: (bl.seek(0), bl.read(-5)))
row("blob read(0)", lambda: (bl.seek(0), bl.read(0)))
row("blob read(100)", lambda: (bl.seek(5), bl.read(100)))
row("blob read str", lambda: bl.read("x"))
row("blob read 2**70", lambda: bl.read(2 ** 70))
row("blob write too long", lambda: (bl.seek(8), bl.write(b"abc")))
row("blob write str", lambda: bl.write("x"))
row("blob write mv/bytearray", lambda: (bl.seek(0), bl.write(memoryview(b"ab")), bl.write(bytearray(b"cd")), bl[0:4]))
row("blob seek", lambda: (bl.seek(2), bl.tell(), bl.seek(2, 1), bl.tell(), bl.seek(-1, 2), bl.tell(), bl.seek(10), bl.tell()))
row("blob seek 11", lambda: bl.seek(11))
row("blob seek -1", lambda: bl.seek(-1))
row("blob seek origin 3", lambda: bl.seek(0, 3))
row("blob seek overflow", lambda: bl.seek(2 ** 62, 1))
row("blob seek 2**70", lambda: bl.seek(2 ** 70))
row("blob getitem", lambda: (bl[0], bl[-1], bl[1:3], bl[::2], bl[5:2], bl[:]))
row("blob getitem 10", lambda: bl[10])
row("blob getitem -11", lambda: bl[-11])
row("blob getitem str", lambda: bl["a"])
row("blob getitem 2**70", lambda: bl[2 ** 70])
row("blob neg step", lambda: bl[::-1])
row("blob setitem", lambda: (bl.__setitem__(0, 65), bl.__setitem__(slice(1, 3), b"BC"), bl.__setitem__(slice(4, 10, 2), b"xyz"), bl[:]))
row("blob setitem 256", lambda: bl.__setitem__(0, 256))
row("blob setitem -1 val", lambda: bl.__setitem__(0, -1))
row("blob setitem str", lambda: bl.__setitem__(0, "a"))
row("blob setitem bytes", lambda: bl.__setitem__(0, b"a"))
row("blob setitem slice len", lambda: bl.__setitem__(slice(0, 2), b"abc"))
row("blob setitem neg step", lambda: bl.__setitem__(slice(None, None, -1), b"0123456789"))
row("blob setitem idx 10", lambda: bl.__setitem__(10, 1))
row("blob delitem", lambda: bl.__delitem__(0))
row("blob delslice", lambda: bl.__delitem__(slice(0, 1)))
row("blob iter", lambda: iter(bl))
row("blob contains", lambda: 65 in bl)
row("blob bool/buffer", lambda: (bool(bl), bytes(bl)))
row("blob enter/exit", lambda: (bl.__enter__() is bl, bl.__exit__(None, None, None), bl.read()))
row("blob closed read", lambda: bl.read())
row("blob closed len", lambda: len(bl))
row("blob closed close", lambda: bl.close())
row("blob closed enter", lambda: bl.__enter__())
row("blob closed getitem", lambda: bl[0])
row("blobopen text", lambda: bcon.blobopen("b", "d", 2).read())
row("blobopen null", lambda: bcon.blobopen("b", "d", 3))
row("blobopen norow", lambda: bcon.blobopen("b", "d", 99))
row("blobopen notable", lambda: bcon.blobopen("zz", "d", 1))
row("blobopen kw", lambda: bcon.blobopen("b", "d", 1, readonly=True, name="main").write(b"x"))
row("blobopen kw row", lambda: bcon.blobopen("b", "d", row=1))
row("blobopen readonly pos", lambda: bcon.blobopen("b", "d", 1, True))
row("blobopen row str", lambda: bcon.blobopen("b", "d", "x"))
row("blobopen row 2**70", lambda: bcon.blobopen("b", "d", 2 ** 70))
b2 = bcon.blobopen("b", "d", 1)
bcon.execute("update b set d = zeroblob(4) where id = 1")
row("blob expired", lambda: b2.read())
row("blob expired len", lambda: len(b2))
b3 = bcon.blobopen("b", "d", 1)
bcon.close()
row("blob after con close", lambda: b3.read())
row("blob after con close 2", lambda: b3.close())

# ---------------------------------------------------------------- H backup / serialize / dump / limits
section("H backup serialize dump limits")
src = sqlite3.connect(":memory:")
src.executescript("create table t(a integer primary key, b text, c blob, d real); insert into t values (1, 'x''y', x'00ff', 1.5); insert into t values (2, null, null, null); create index i on t(b); create view v as select * from t; create trigger tr after insert on t begin select 1; end; create table \"we ird\"(\"a b\"); insert into \"we ird\" values ('q');")
src.commit()
dst = sqlite3.connect(":memory:")
prog = []
row("backup", lambda: (src.backup(dst, pages=1, progress=lambda s, r, t: prog.append((s, r > 0 or r == 0, t > 0))), dst.execute("select count(*) from t").fetchone(), len(prog) > 1, prog[-1][0]))
row("backup pos target only", lambda: src.backup(dst, 1))
row("backup self", lambda: src.backup(src))
row("backup non-con", lambda: src.backup(5))
row("backup progress 5", lambda: src.backup(dst, progress=5))
row("backup progress raises", lambda: src.backup(dst, pages=1, progress=lambda *a: 1 / 0))
row("backup name bad", lambda: src.backup(dst, name="nope"))
row("backup pages 0", lambda: src.backup(dst, pages=0))
row("backup sleep", lambda: src.backup(dst, pages=-1, sleep=0.0))
row("backup sleep str", lambda: src.backup(dst, sleep="x"))
dst.execute("begin immediate"); dst.execute("insert into t values (99, 1, 1, 1)")
row("backup target in tx", lambda: src.backup(dst))
dst.rollback()
row("serialize", lambda: (type(src.serialize()).__name__, src.serialize()[:16], len(src.serialize()) % 4096))
row("serialize name", lambda: src.serialize(name="nope"))
row("serialize pos", lambda: src.serialize("main"))
row("deserialize", lambda: (dst.deserialize(src.serialize()), dst.execute("select count(*) from t").fetchone()))
row("deserialize str", lambda: dst.deserialize("x"))
row("deserialize junk", lambda: (dst.deserialize(b"junk" * 300), dst.execute("select 1 from sqlite_master").fetchall()))
row("deserialize empty", lambda: (dst.deserialize(b""), dst.execute("select 1").fetchall()))
dst.close()
dst = sqlite3.connect(":memory:")
row("deserialize bytearray", lambda: (dst.deserialize(bytearray(src.serialize())), dst.execute("select count(*) from t").fetchone()))
row("deserialize memoryview", lambda: (dst.deserialize(memoryview(src.serialize())), dst.execute("select count(*) from t").fetchone()))
row("deserialize in tx", lambda: (dst.execute("begin immediate") and None, dst.in_transaction, dst.deserialize(src.serialize()), dst.in_transaction))
row("deserialize name bad", lambda: dst.deserialize(src.serialize(), name="nope"))
row("deserialize pos name", lambda: dst.deserialize(src.serialize(), "main"))
dst.close()
dst = sqlite3.connect(":memory:")
print("iterdump:")
for line in src.iterdump():
    print("   " + line)
row("iterdump filter", lambda: list(src.iterdump(filter="we%")))
row("iterdump pos", lambda: list(src.iterdump("t")))
row("getlimit", lambda: [src.getlimit(i) for i in range(12)])
row("getlimit 99", lambda: src.getlimit(99))
row("getlimit -1", lambda: src.getlimit(-1))
row("getlimit str", lambda: src.getlimit("x"))
row("setlimit", lambda: (src.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 100), src.getlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH), src.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, -1), src.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 2 ** 31 - 1)))
row("setlimit 99", lambda: src.setlimit(99, 1))
row("setlimit big", lambda: src.setlimit(0, 2 ** 40))
row("setlimit sql too long", lambda: (src.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 20), src.execute("select 1 as aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")))
row("setlimit sql too long script", lambda: src.executescript("select 1 as aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"))
row("setlimit sql too long call", lambda: src("select 1 as aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"))
src.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 10 ** 9)
row("getconfig", lambda: [(n, src.getconfig(getattr(sqlite3, n))) for n in sorted(dir(sqlite3)) if n.startswith("SQLITE_DBCONFIG_")])
row("setconfig", lambda: (src.setconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_FKEY), src.getconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_FKEY), src.setconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_FKEY, False), src.getconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_FKEY)))
row("setconfig 9999", lambda: src.setconfig(9999))
row("getconfig 9999", lambda: src.getconfig(9999))
row("setconfig kw", lambda: src.setconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_FKEY, enable=True))
row("load_extension disabled", lambda: src.load_extension("n6-no-such-ext"))
row("enable_load_extension", lambda: (src.enable_load_extension(True), src.enable_load_extension(False)))
row("enable_load_extension str", lambda: src.enable_load_extension("x"))
row("load_extension missing", lambda: (src.enable_load_extension(True), src.load_extension("n6-no-such-ext"))[1] if True else None)
row("load_extension entrypoint pos", lambda: src.load_extension("n6-no-such-ext", "ep"))
row("load_extension int", lambda: src.load_extension(5))
src.enable_load_extension(False)

# ---------------------------------------------------------------- I threads / audit / warnings
section("I threads audit warnings")


def in_thread(fn):
    res = []

    def run():
        try:
            res.append("-> %r" % (fn(),))
        except BaseException as e:
            res.append("!! %s: %s" % (type(e).__name__, re.sub(r"\d+", "N", str(e))))
    t = threading.Thread(target=run)
    t.start(); t.join()
    return res[0]


tc = sqlite3.connect(":memory:")
tcur = tc.cursor()
tbl = None
for label, fn in (("con.cursor", lambda: tc.cursor()), ("con.execute", lambda: tc.execute("select 1")), ("con.commit", tc.commit), ("con.close", tc.close),
                  ("con.interrupt", tc.interrupt), ("con.in_transaction", lambda: tc.in_transaction), ("con.total_changes", lambda: tc.total_changes),
                  ("con.isolation_level", lambda: tc.isolation_level), ("con.autocommit", lambda: tc.autocommit), ("con.row_factory", lambda: tc.row_factory),
                  ("con.set row_factory", lambda: setattr(tc, "row_factory", None)), ("con.set isolation", lambda: setattr(tc, "isolation_level", None)),
                  ("con.set autocommit", lambda: setattr(tc, "autocommit", True)),
                  ("con.create_function", lambda: tc.create_function("f", 0, lambda: 1)), ("con.enter", tc.__enter__), ("con.exit", lambda: tc.__exit__(None, None, None)),
                  ("con.call", lambda: tc("select 1")), ("con.iterdump", lambda: list(tc.iterdump())), ("con.backup", lambda: tc.backup(tc)),
                  ("con.getlimit", lambda: tc.getlimit(0)), ("con.serialize", lambda: len(tc.serialize()) >= 0), ("con.blobopen", lambda: tc.blobopen("a", "b", 1)),
                  ("con.repr", lambda: type(repr(tc)).__name__), ("con.set_trace", lambda: tc.set_trace_callback(None)),
                  ("cur.execute", lambda: tcur.execute("select 1")), ("cur.fetchone", tcur.fetchone), ("cur.close", tcur.close), ("cur.description", lambda: tcur.description),
                  ("cur.iter", lambda: next(iter(tcur))), ("cur.arraysize", lambda: tcur.arraysize), ("cur.rowcount", lambda: tcur.rowcount), ("cur.lastrowid", lambda: tcur.lastrowid)):
    print("%-34s %s" % ("thread " + label, in_thread(fn)))
tc2 = sqlite3.connect(":memory:", check_same_thread=False)
print("%-34s %s" % ("thread nocheck", in_thread(lambda: tc2.execute("select 1").fetchone())))
tc.close(); tc2.close()

events = []
sys.addaudithook(lambda ev, args: events.append((ev, tuple(clean(repr(a))[:40] for a in args))) if ev.startswith("sqlite3") else None)
ac = sqlite3.connect(":memory:")
ac.enable_load_extension(True)
try:
    ac.load_extension("n6-no-such-ext")
except Exception:
    pass
try:
    ac.load_extension("n6-no-such-ext", entrypoint="ep")
except Exception:
    pass
ac.close()
for e in events:
    print("audit", e)


def unclosed():
    c = sqlite3.connect(":memory:")
    del c
    gc.collect()


row("ResourceWarning unclosed", unclosed)


def unclosed_cursor():
    c = sqlite3.connect(":memory:")
    k = c.execute("select 1")
    del k
    gc.collect()
    c.close()


row("unclosed cursor", unclosed_cursor)


def unclosed_blob():
    c = sqlite3.connect(":memory:")
    c.execute("create table b(d)"); c.execute("insert into b values (zeroblob(2))")
    b = c.blobopen("b", "d", 1)
    del b
    gc.collect()
    c.close()


row("unclosed blob", unclosed_blob)
section("J files locks cache")
td = tempfile.mkdtemp(prefix="n6probe")
path = os.path.join(td, "a.db")
f1 = sqlite3.connect(path, timeout=0)
f2 = sqlite3.connect(path, timeout=0)
f1.execute("create table t(a)"); f1.commit()
f1.execute("insert into t values (1)")
row("locked write", lambda: f2.execute("insert into t values (2)"))
row("in tx after failed write", lambda: (f2.in_transaction, f2.rollback(), f2.in_transaction))
fc = f2.execute("select count(*) from t")
row("uncommitted invisible", lambda: fc.fetchone())
row("commit blocked by open cursor", lambda: f1.commit())
row("cursor drained", lambda: fc.fetchone())
row("commit after drain", lambda: f1.commit())
row("committed visible", lambda: f2.execute("select count(*) from t").fetchall())
row("begin exclusive", lambda: f2.execute("begin exclusive") and None)
row("locked read", lambda: f1.execute("select count(*) from t").fetchall())
row("locked commit", lambda: (f1.execute("insert into t values (3)") if False else None, f1.commit()))
f2.rollback()
row("pathlike", lambda: sqlite3.connect(__import__("pathlib").Path(path)).execute("select count(*) from t").fetchone())
row("database kw", lambda: sqlite3.connect(database=path).execute("select count(*) from t").fetchone())
row("uri ro", lambda: sqlite3.connect("file:" + path.replace(os.sep, "/") + "?mode=ro", uri=True).execute("insert into t values (9)"))
row("uri off", lambda: sqlite3.connect("file:n6nouri?mode=memory", uri=False).close() or os.path.exists("file:n6nouri?mode=memory") or os.path.exists("file"))
for junk in ("file:n6nouri?mode=memory", "file"):
    if os.path.exists(junk):
        os.remove(junk)
row("same sql two cursors", lambda: (a := f1.execute("select a from t order by a"), b := f1.execute("select a from t order by a"), a.fetchone(), b.fetchone(), a.fetchone(), b.fetchall())[2:])
row("cursor survives commit", lambda: (a := f1.execute("select a from t order by a"), a.fetchone(), f1.commit(), a.fetchall())[1:])
row("cursor after rollback", lambda: (f1.execute("insert into t values (5)") and None, a := f1.execute("select a from t order by a"), a.fetchone(), f1.rollback(), a.fetchall())[2:])
row("ddl in legacy tx", lambda: (f1.execute("insert into t values (6)") and None, f1.in_transaction, f1.execute("create table z(a)") and None, f1.in_transaction, f1.rollback(), f1.execute("select count(*) from sqlite_master").fetchone()))
row("insert returning desc", lambda: (c := f1.execute("insert into t values (7) returning a as r"), c.description, c.rowcount, c.fetchall(), c.rowcount, f1.rollback())[1:5])
row("executemany dicts", lambda: (f1.executemany("insert into t values (:a)", [{"a": 1}, {"a": 2, "b": 3}]).rowcount, f1.rollback()))
row("executemany mixed bad", lambda: f1.executemany("insert into t values (?)", [(1,), 5]))
row("big values", lambda: [type(x).__name__ + ":" + str(len(x)) for x in f1.execute("select ?, ?", ("x" * 100000, b"y" * 100000)).fetchone()])
row("float repr", lambda: f1.execute("select ?, 0.1 + 0.2, 1e308 * 10, -0.0", (0.1,)).fetchone())
row("total_changes", lambda: f1.total_changes > 0)
f1.close(); f2.close()
row("remove after close", lambda: (os.remove(path), os.rmdir(td)))
row("with con no close", lambda: (c := sqlite3.connect(":memory:"), c.__enter__(), c.__exit__(None, None, None), c.execute("select 1").fetchone(), c.close())[3])
row("dbm.sqlite3", lambda: (d := __import__("dbm.sqlite3", fromlist=["x"]), sorted(n for n in dir(d) if not n.startswith("__")))[1])
print("done")
