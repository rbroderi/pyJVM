# SPDX-License-Identifier: GPL-3.0-or-later
# sqlite3 core (N6 ticket 4): connect, Connection, Cursor, Statement without factories or transactions. Every storage
# class in and out, qmark and named placeholders, executemany with a generator and with dicts, executescript, the fetch
# family, description, rowcount, lastrowid, the connection shortcuts, a cursor factory, two cursors on one SQL, file
# databases opened by str, bytes and Path, uri=True. Messages worded by SQLite are not printed here (sqlite3_library_text).
import array
import os
import pathlib
import shutil
import sqlite3
import sys
import tempfile


def t(label, f, *a, **k):
    try:
        out = "-> " + repr(f(*a, **k))
    except sqlite3.Error as e:
        out = "!! %s %s %s" % (type(e).__name__, getattr(e, "sqlite_errorcode", "no code"), getattr(e, "sqlite_errorname", ""))
    except Exception as e:
        out = "!! %s: %s" % (type(e).__name__, e)
    print("%-36s %s" % (label, out))


con = sqlite3.connect(":memory:")
print("types", type(con).__name__, type(con).__module__, type(con.cursor()).__name__)
cur = con.cursor()
print("fresh cursor", cur.arraysize, cur.description, cur.lastrowid, cur.rowcount, cur.row_factory, cur.connection is con)
print("defaults", con.row_factory, con.text_factory is str)
t("create", lambda: cur.execute("create table t(i integer, r real, s text, b blob, n)") is cur)
print("after ddl", cur.rowcount, cur.description, cur.lastrowid)

# Every storage class, both placeholder styles.
cur.execute("insert into t values (?, ?, ?, ?, ?)", (1, 1.5, "x", b"\x00\xff", None))
print("insert qmark", cur.rowcount, cur.lastrowid)
cur.execute("insert into t values (:i, :r, :s, :b, :n)", {"i": 2**63 - 1, "r": -0.0, "s": "a\x00b", "b": bytearray(b"ba"), "n": None})
print("insert named", cur.rowcount, cur.lastrowid)
cur.execute("insert into t values (?1, ?2, ?3, ?4, ?5)", (-2**63, float("inf"), "é€😀", memoryview(b"mv"), True))
print("insert numbered", cur.rowcount, cur.lastrowid)
cur.execute("insert into t values (@i, $r, :s, :b, :n)", {"i": 3, "r": 2.5, "s": "at", "b": None, "n": 1})
print("insert @ and $", cur.rowcount, cur.lastrowid)
cur.execute("insert into t values (?, ?, ?, ?, ?)", [0, float("nan"), "", b"", array.array("B", [1, 2])])
print("insert list", cur.rowcount, cur.lastrowid)
for row in con.execute("select i, r, s, b, n, typeof(i), typeof(r), typeof(s), typeof(b), typeof(n) from t order by rowid"):
    print("row", ascii(row))

# executemany: a generator, dicts, an empty sequence.
cur.execute("create table m(a, b)")
cur.executemany("insert into m values (?, ?)", ((i, str(i)) for i in range(5)))
print("executemany gen", cur.rowcount, cur.lastrowid, cur.description)
cur.executemany("insert into m(a) values (:a)", [{"a": 10}, {"a": 11}])
print("executemany dicts", cur.rowcount)
cur.executemany("insert into m(a) values (?)", [])
print("executemany empty", cur.rowcount)
cur.execute("update m set b = 'u' where a < 3")
print("update", cur.rowcount, cur.lastrowid)
cur.execute("delete from m where a >= 10")
print("delete", cur.rowcount)
cur.execute("replace into m values (99, 'r')")
print("replace", cur.rowcount, cur.lastrowid)
cur.execute("insert into m values (100, 'x') returning a as r, b")
print("returning", cur.description, cur.rowcount, cur.fetchall(), cur.rowcount)

# The fetch family.
cur.execute("select a, b from m order by a")
print("description", cur.description)
print("fetchone", cur.fetchone())
print("fetchmany()", cur.fetchmany())
cur.arraysize = 2
print("fetchmany arraysize", cur.fetchmany())
print("fetchmany size=", cur.fetchmany(size=1))
print("fetchmany 0", cur.fetchmany(0))
print("fetchall", cur.fetchall())
print("exhausted", cur.fetchone(), cur.fetchall(), cur.fetchmany(5), cur.description is not None, cur.rowcount)
t("next exhausted", next, cur)
print("iterate", [r for r in con.execute("select a from m where a < 3 order by a")])
print("__iter__ is self", cur.__iter__() is cur)   # builtin iter() of a runtime instance is a wrapper in pyJVM (all classes)
print("select rowcount", con.execute("select 1").rowcount, con.execute("select 1").lastrowid)
print("empty statement", con.execute("").fetchall(), con.execute("-- c").description, con.execute("  /* c */ ").rowcount)
print("trailing comment", con.execute("select 1 -- x").fetchall(), con.execute("select 2; /* y */").fetchall())

# executescript.
c2 = con.cursor()
print("script returns", c2.executescript("create table s(a); insert into s values (1); insert into s values (2);") is c2)
print("script attrs", c2.rowcount, c2.description, c2.lastrowid)
c2.execute("select a from s order by a")
c2.executescript("insert into s values (3);")
print("script keeps rows", c2.description, c2.fetchall())
print("script empty", con.executescript("").rowcount, con.executescript("-- only").description)
print("con.executescript", type(con.executescript("select 1;")).__name__)

# Connection shortcuts and __call__.
print("con.execute", type(con.execute("select 1")).__name__, con.execute("select ?", (5,)).fetchone())
print("con.executemany", con.executemany("insert into s values (?)", [(7,), (8,)]).rowcount)
st = con("select 1")
print("statement", type(st).__name__, type(st).__module__)

# Cursor factory, row_factory and text_factory stored.
class MyCursor(sqlite3.Cursor):
    pass

print("cursor factory", type(con.cursor(MyCursor)).__name__, type(con.cursor(factory=MyCursor)).__name__)
con.row_factory = tuple
print("row_factory stored", con.row_factory, con.cursor().row_factory)
con.row_factory = None
con.text_factory = bytes
print("text_factory stored", con.text_factory)
con.text_factory = str
print("Row exported", sqlite3.Row.__module__, sqlite3.Row.__name__)

# Two cursors on the same SQL iterate independently (the cached statement is busy: a fresh one is prepared).
a = con.execute("select a from s order by a")
b = con.execute("select a from s order by a")
print("two cursors", a.fetchone(), b.fetchall(), a.fetchall())

# Statement cache sizes.
for size in (0, -1, 1, 128):
    c = sqlite3.connect(":memory:", cached_statements=size)
    print("cached_statements", size, [c.execute("select ?", (n,)).fetchone() for n in range(3)],
          [c.execute(q).fetchone() for q in ("select 1", "select 2", "select 1")])
    c.close()

# Parameters as sequences of other kinds.
class Seq:
    def __len__(self):
        return 2
    def __getitem__(self, i):
        return (i + 1) * 10

class Missing(dict):
    def __missing__(self, key):
        return key.upper()

print("str params", con.execute("select ?, ?", "ab").fetchone())
print("custom seq", con.execute("select ?, ?", Seq()).fetchone())
print("tuple subclass", con.execute("select ?", type("T", (tuple,), {})((4,))).fetchone())
print("dict __missing__", con.execute("select :x, :y", Missing(x=1)).fetchone())
print("bool binds", con.execute("select ?, ?", (True, False)).fetchone())
print("int subclass", con.execute("select ?", (type("I", (int,), {})(7),)).fetchone())

# Closing.
cur.close()
print("closed cursor attrs", cur.description,cur.rowcount, cur.arraysize)
print("close again", cur.close())
con.close()
print("close con again", con.close())

# File databases by str, bytes and Path; uri=True.
d = tempfile.mkdtemp()
try:
    p = os.path.join(d, "f.db")
    c = sqlite3.connect(p, isolation_level=None)   # autocommit: transactions are ticket 5 (sqlite3_transactions)
    c.execute("create table f(a)")
    c.execute("insert into f values (1)")
    c.close()
    for opened in (p, os.fsencode(p), pathlib.Path(p)):
        c = sqlite3.connect(opened)
        print("file", type(opened).__name__, c.execute("select a from f").fetchall())
        c.close()
    uri = pathlib.Path(p).as_uri()
    c = sqlite3.connect(uri + "?mode=ro", uri=True)
    print("uri ro", c.execute("select count(*) from f").fetchone())
    t("uri ro write", c.execute, "insert into f values (2)")
    c.close()
    c = sqlite3.connect("file:mem1?mode=memory&cache=shared", uri=True)
    print("uri memory", c.execute("select 3").fetchone())
    c.close()
    print("file exists", sorted(os.listdir(d)))
finally:
    shutil.rmtree(d)
print("done")
