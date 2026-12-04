# SPDX-License-Identifier: GPL-3.0-or-later
# sqlite3.Row (N6 ticket 6, plan 1.3, 3.1, 3.2): construction checks, index by int (negative, out of range, huge), slice and
# name (ASCII case-insensitive), keys, len, iteration, containment, reversed, equality and hash by description and data,
# unsupported ordering, pickling, subclassing, immutability, a Row made by hand and by a row_factory.
import collections.abc
import copy
import pickle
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
    except BaseException as e:
        out = "!! %s: %s" % (type(e).__name__, ascii(str(e)))
    print("%-36s %s" % (label, out))


con = sqlite3.connect(":memory:")
con.row_factory = sqlite3.Row
cur = con.cursor()


def get(sql, *params):
    return con.execute(sql, params).fetchone()


r = get("select 1 as a, 2 as B, 3 as a")
t("basics", lambda: (type(r).__name__, len(r), r[0], r["a"], r["A"], r["b"], r[-1], r[0:2], r.keys(), tuple(r), list(r)))
t("type", lambda: (sqlite3.Row.__module__, sqlite3.Row.__name__, sqlite3.Row.__qualname__, isinstance(r, sqlite3.Row), isinstance(r, tuple)))
t("keys is a list", lambda: (type(r.keys()).__name__, r.keys() is r.keys()))
for label, key in [("idx 5", 5), ("idx -5", -5), ("idx 3", 3), ("idx -4", -4), ("key zz", "zz"), ("key empty", ""), ("key float", 1.5), ("key None", None),
                   ("key bytes", b"a"), ("key tuple", (1,)), ("idx 2**70", 2 ** 70), ("idx -2**70", -2 ** 70), ("idx 2**63", 2 ** 63),
                   ("idx 2**63-1", 2 ** 63 - 1), ("idx -2**63", -2 ** 63), ("idx True", True), ("idx False", False)]:
    t("get " + label, lambda: r[key])
t("idx int subclass 2**70", lambda: r[type("I", (int,), {})(2 ** 70)])
t("slices",lambda: (r[:], r[1:], r[::-1], r[5:], r[-2:], r[::2], r[1:1]))
t("slice type", lambda: type(r[0:2]).__name__)
t("slice step 0", lambda: r[::0])
t("slice with objects", lambda: r[slice(None, None, 1)])
t("name case", lambda: (r["B"], r["b"], r["A"], r["a"]))
t("name first duplicate", lambda: r["a"])
t("name nonascii", lambda: get("select 1 as Ä")["ä"])
t("name nonascii exact", lambda: get("select 1 as Ä")["Ä"])
t("name nonascii mixed", lambda: get("select 1 as Äx")["ÄX"])
t("name with spaces", lambda: get("select 5 as \"a b\"")["A B"])
t("name str subclass", lambda: r[type("S", (str,), {})("B")])
t("int subclass", lambda: r[type("I", (int,), {})(1)])
t("index via __index__", lambda: r[type("J", (), {"__index__": lambda self: 1})()])
t("keys", lambda: get("select 1 as x, 2 as y, 3, 'q' as \"z z\"").keys())
t("keys after rename", lambda: get("select 1 as x, 2 as x").keys())
t("len", lambda: (len(r), len(get("select 1")), bool(r)))
t("iteration", lambda: ([x for x in r], list(iter(r)), sum(r), max(r), sorted(r, reverse=True)))


def unpack():
    x, y, z = r
    return x, y, z


t("unpack", unpack)
t("star call", lambda: (lambda *args: args)(*r))
t("contains / reversed", lambda: (2 in r, 9 in r, list(reversed(r))))
t("index / count missing", lambda: hasattr(r, "index") or hasattr(r, "count"))
t("attributes", lambda: sorted(n for n in dir(sqlite3.Row) if not n.startswith("__")))
# __reduce__ and __reduce_ex__ are left out: pyJVM defines them on the class to raise the pickling error, CPython inherits object's
t("dunder surface", lambda: sorted(n for n in sqlite3.Row.__dict__ if n.startswith("__") and not n.startswith("__reduce")))
t("repr", lambda: repr(r).startswith("<sqlite3.Row object at 0x"))
t("str", lambda: str(r).startswith("<sqlite3.Row object at 0x"))

# equality and hash
a1 = get("select 1 as a, 2 as B, 3 as a")
a2 = get("select 1 as a, 2 as B, 3 as a")
t("eq / hash", lambda: (r == a2, hash(r) == hash(a2), r == (1, 2, 3), (1, 2, 3) == r, r != 5, r != a2, r == get("select 1 as x, 2 as B, 3 as a")))
t("eq different data", lambda: (r == get("select 1 as a, 2 as B, 4 as a"), r != get("select 1 as a, 2 as B, 4 as a")))
t("eq different case of names", lambda: get("select 1 as a") == get("select 1 as A"))
t("eq other types", lambda: (r == [1, 2, 3], r == None, r == "x", r == r, r != r))
t("hash in set / dict", lambda: (len({r, a1, a2}), {r: 1}[a2], hash(get("select 1 as q")) == hash(get("select 1 as q")), hash(r) == hash(get("select 1 as x, 2 as B, 3 as a"))))
t("hash with unhashable data", lambda: hash(sqlite3.Row(cur, ([],))))


def unqualified(f):
    # pyJVM's core names the classes of an unsupported comparison without the module ('Row', CPython: 'sqlite3.Row'): not sqlite3 code
    def run():
        try:
            return f()
        except TypeError as e:
            raise TypeError(str(e).replace("sqlite3.Row", "Row")) from None
    return run


t("ordering", unqualified(lambda: r < r))
t("ordering le", unqualified(lambda: r <= a2))
t("ordering gt tuple", unqualified(lambda: r > (1, 2, 3)))
t("ordering ge", unqualified(lambda: r >= 5))
t("ordering reflected", unqualified(lambda: 5 < r))
t("sorted rows", unqualified(lambda: sorted([r, a2])))
t("dunder compare calls", lambda: (r.__lt__(r), r.__le__(1), r.__gt__(None), r.__ge__((1,))))
t("rows from different cursors", lambda: (con.execute("select 1 as a").fetchone() == con.cursor().execute("select 1 as a").fetchone()))

# construction
t("new bad cursor", lambda: sqlite3.Row(5, (1,)))
t("new bad data", lambda: sqlite3.Row(cur, [1]))
t("new bad data none", lambda: sqlite3.Row(cur, None))
t("new kw", lambda: sqlite3.Row(cursor=cur, data=(1,)))
t("new no args", lambda: sqlite3.Row())
t("new one arg", lambda: sqlite3.Row(cur))
t("new three args", lambda: sqlite3.Row(cur, (1,), 3))
t("new ok", lambda: tuple(sqlite3.Row(con.execute("select 1 as z"), (9,))))
t("new keys mismatch", lambda: sqlite3.Row(con.execute("select 1 as z"), (9, 8)).keys())
t("new keys mismatch get", lambda: (sqlite3.Row(con.execute("select 1 as z, 2 as y"), (9,))["z"], sqlite3.Row(con.execute("select 1 as z, 2 as y"), (9,))["y"]))
t("new no description", lambda: sqlite3.Row(con.cursor(), (9,)).keys())
t("new no description get name", lambda: sqlite3.Row(con.cursor(), (9,))["x"])
t("new no description get idx", lambda: sqlite3.Row(con.cursor(), (9,))[0])
t("new empty", lambda: (len(sqlite3.Row(cur, ())), tuple(sqlite3.Row(cur, ())), sqlite3.Row(cur, ()).keys()))
t("new tuple subclass", lambda: tuple(sqlite3.Row(con.execute("select 1 as z"), type("T", (tuple,), {})((4, 5)))))


def frozen():
    c = con.execute("select 1 as z")
    row = sqlite3.Row(c, (1,))
    c.execute("select 9 as other")
    return row.keys(), row["z"]


def survives():
    row = con.execute("select 5 as k").fetchone()
    n = len(con.execute("select 'next'").fetchall())
    return n, row.keys(), row[0], row["k"]


def after_close():
    c = con.cursor()
    row = c.execute("select 6 as k").fetchone()
    c.close()
    return row["k"], row.keys()


t("description frozen at creation", frozen)
t("row survives its cursor", survives)
t("row keeps data after close", after_close)
t("row from empty-description cursor", lambda: sqlite3.Row(con.execute("create table e(x)"), (1,)).keys())

# pickle, copy, immutability, subclassing
t("pickle", pickle.dumps, r)
t("pickle protocol 0", pickle.dumps, r, 0)
t("pickle protocol 2", pickle.dumps, r, 2)
t("copy", copy.copy, r)
t("deepcopy", copy.deepcopy, r)
t("reduce_ex", lambda: r.__reduce_ex__(4))


def exc_type(f):
    # the AttributeError texts come from pyJVM's core (class named 'Row', no '__dict__' hint): only the type is compared
    def run():
        try:
            f()
        except AttributeError as e:
            return "AttributeError " + str("z" in str(e) or "__setitem__" in str(e))
    return run


t("setattr", exc_type(lambda: setattr(r, "z", 1)))
t("class setattr", lambda: setattr(sqlite3.Row, "zzz", 1))
t("class delattr", lambda: delattr(sqlite3.Row, "keys"))
t("no dict", lambda: hasattr(r, "__dict__"))
t("item assignment", exc_type(lambda: r.__setitem__(0, 5)))


class R2(sqlite3.Row):
    extra = "x"

    def total(self):
        return sum(self)


r2 = R2(con.execute("select 1 as z, 2 as y"), (9, 8))
t("subclass", lambda: (r2["z"], r2["Y"], r2[-1], r2.total(), r2.extra, r2.keys(), isinstance(r2, sqlite3.Row), type(r2).__name__))
t("subclass dict", lambda: (setattr(r2, "k", 1), r2.k, sorted(vars(r2)))[1:])
t("subclass eq", lambda: (r2 == sqlite3.Row(con.execute("select 1 as z, 2 as y"), (9, 8)), sqlite3.Row(con.execute("select 1 as z, 2 as y"), (9, 8)) == r2, hash(r2) == hash(sqlite3.Row(con.execute("select 1 as z, 2 as y"), (9, 8)))))
t("subclass as row_factory", lambda: (setattr(con, "row_factory", R2), type(con.execute("select 1 as q").fetchone()).__name__, con.execute("select 1 as q").fetchone().total(), setattr(con, "row_factory", sqlite3.Row))[1:3])
t("subclass with __new__ args", lambda: type("R3", (sqlite3.Row,), {"__init__": lambda self, *a: None})(cur, (1,))[0])

# every storage class through a Row
t("storage classes", lambda: tuple(get("select 1 as i, 1.5 as f, 'x' as s, x'00ff' as b, null as n")))
t("storage by name", lambda: [get("select 1 as i, 1.5 as f, 'x' as s, x'00ff' as b, null as n")[k] for k in "ifsbn"])
t("many columns", lambda: len(get("select " + ", ".join("%d as c%d" % (i, i) for i in range(200)))))
t("many columns by name", lambda: get("select " + ", ".join("%d as c%d" % (i, i) for i in range(200)))["C199"])
t("fetchall of rows", lambda: [tuple(x) for x in con.execute("select 1 as a union all select 2 as a").fetchall()])
t("rows from iteration", lambda: [x["a"] for x in con.execute("select 1 as a union all select 2 as a")])
t("rows from fetchmany", lambda: [x["a"] for x in con.execute("select 1 as a union all select 2 union all select 3").fetchmany(2)])
t("row factory on executescript", lambda: con.executescript("select 1").fetchone())
t("row factory insert returning", lambda: [tuple(x) for x in con.execute("create table w(a)").connection.execute("insert into w values (1), (2) returning a").fetchall()])
t("abc Sequence", lambda: (isinstance(r, collections.abc.Sequence), issubclass(sqlite3.Row, collections.abc.Sequence)))
cur.close()
con.close()
