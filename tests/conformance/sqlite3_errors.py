# SPDX-License-Identifier: GPL-3.0-or-later
# sqlite3 errors worded by CPython (N6 ticket 4, plan 3.2 as far as ticket 4 goes): construction and argument errors,
# parameters, attributes, closed and uninitialised objects, lane rows, and the class, sqlite_errorcode and
# sqlite_errorname of errors from SQLite (syntax, missing table, unique, not-null). SQLite's own wording is not printed.
import os
import shutil
import sqlite3
import sys
import tempfile
import warnings

LANE = sys.version_info[:2]


def t(label, f, *a, **k):
    try:
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            r = f(*a, **k)
        out = "-> " + (type(r).__name__ if isinstance(r, (sqlite3.Connection, sqlite3.Cursor)) else repr(r))
        for x in w:
            out += " [%s: %s]" % (x.category.__name__, x.message)
    except sqlite3.Error as e:
        if hasattr(e, "sqlite_errorcode"):
            out = "!! %s %s %s" % (type(e).__name__, e.sqlite_errorcode, e.sqlite_errorname)
        else:
            out = "!! %s no code: %s" % (type(e).__name__, e)
    except BaseException as e:
        out = "!! %s: %s" % (type(e).__name__, e)
    print("%-34s %s" % (label, out))


con = sqlite3.connect(":memory:")
con.execute("create table u(a unique, b not null)")
cur = con.cursor()

# Errors from SQLite: class, extended code and its name.
t("syntax", con.execute, "selec 1")
t("missing table", con.execute, "select * from nope")
con.execute("insert into u values (1, 1)")
t("unique", con.execute, "insert into u values (1, 2)")
t("not null", con.execute, "insert into u values (2, null)")
t("unique executemany", con.executemany, "insert into u values (?, ?)", [(5, 5), (5, 5)])
t("script error", con.executescript, "insert into u values (3, 3); insert into u values (3, 3);")
t("call syntax", con, "selec 1")
d = tempfile.mkdtemp()
try:
    t("cannot open", sqlite3.connect, os.path.join(d, "no", "such", "x.db"))
finally:
    shutil.rmtree(d)

# Construction.
t("Connection()", sqlite3.Connection)
t("connect()", sqlite3.connect)
t("connect(1)", sqlite3.connect, 1)
t("connect nul str", sqlite3.connect, "a\x00b")
t("connect nul bytes", sqlite3.connect, b"a\x00b")
t("connect kw nope", sqlite3.connect, ":memory:", nope=1)
t("connect kw typo", sqlite3.connect, ":memory:", timout=1)
t("connect dup database", sqlite3.Connection, ":memory:", database=":memory:")
t("timeout str", sqlite3.connect, ":memory:", timeout="x")
t("detect_types str", sqlite3.connect, ":memory:", detect_types="x")
t("detect_types big", sqlite3.connect, ":memory:", detect_types=2**40)
t("cached str", sqlite3.connect, ":memory:", cached_statements="x")
t("isolation X", sqlite3.connect, ":memory:", isolation_level="X")
t("isolation 1", sqlite3.connect, ":memory:", isolation_level=1)
t("isolation nul", sqlite3.connect, ":memory:", isolation_level="a\x00")
t("isolation surrogate", sqlite3.connect, ":memory:", isolation_level="\ud800")
for v in (2, "x", 1, -1.0, 2**70):
    t("autocommit %r" % (v,), sqlite3.connect, ":memory:", autocommit=v)


class PathBad:
    def __fspath__(self):
        return 1


t("pathlike bad", sqlite3.connect, PathBad())
t("factory not class", sqlite3.connect, ":memory:", factory=lambda *a, **k: 5)
if LANE >= (3, 15):
    t("connect 2 positional", sqlite3.connect, ":memory:", 5.0)
    t("Connection 2 positional", sqlite3.Connection, ":memory:", 5.0)
else:
    t("Connection 2 positional", lambda: sqlite3.Connection(":memory:", 5.0).close())

# Cursor and Row construction.
t("Cursor()", sqlite3.Cursor)
t("Cursor(1)", sqlite3.Cursor, 1)
t("Cursor(con, 1)", sqlite3.Cursor, con, 1)
t("Cursor(con=)", lambda: sqlite3.Cursor(con=con))
t("Row()", sqlite3.Row)
t("Row(1, ())", sqlite3.Row, 1, ())
t("Row(cur, [])", sqlite3.Row, cur, [])
t("Row kw", lambda: sqlite3.Row(cur, (), x=1))
t("cursor factory int", con.cursor, lambda c: 5)
t("cursor 2 args", con.cursor, 1, 2)
t("cursor bad kw", lambda: con.cursor(fac=1))
t("cursor None", con.cursor, None)

# SQL arguments.
t("execute(1)", cur.execute, 1)
t("execute()", cur.execute)
t("execute 3 args", cur.execute, "select 1", (), 3)
t("execute kw", lambda: cur.execute("select ?", parameters=(1,)))
t("executemany(1, [])", cur.executemany, 1, [])
t("executemany 1 arg", cur.executemany, "select 1")
t("executemany kw", lambda: cur.executemany("select 1", seq_of_parameters=[]))
t("executescript(1)", cur.executescript, 1)
t("executescript()", cur.executescript)
t("executescript kw", lambda: cur.executescript(sql_script=""))
t("executescript bytes", cur.executescript, b"select 1")
t("executescript nul", cur.executescript, "select 1;\x00")
t("executescript surrogate", cur.executescript, "select '\ud800'")
t("con.execute(1)", con.execute, 1)
t("con.execute kw", lambda: con.execute("select 1", parameters=()))
t("con.executemany kw", lambda: con.executemany("select 1", x=[]))
t("con.executescript(1)", con.executescript, 1)
t("con.executescript kw", lambda: con.executescript(sql_script=""))
t("con(1)", con, 1)
t("con(b'')", con, b"select 1")
t("con()", con)
t("con(a, b)", con, "a", "b")
t("con kw", lambda: con(sql="select 1"))
t("query nul", cur.execute, "select 1\x00")
t("call nul", con, "select 1\x00")
t("two statements", cur.execute, "select 1; select 2")
t("double semicolon", cur.execute, "select 1;;")
t("executemany select", cur.executemany, "select ?", [(1,)])
t("executemany not iterable", cur.executemany, "insert into u values (?, ?)", 5)
t("query surrogate", cur.execute, "select '\ud800'")

# Parameters.
t("too few", cur.execute, "select ?, ?", (1,))
t("too many", cur.execute, "select ?", (1, 2))
t("missing named", cur.execute, "select :a", {"b": 1})
t("dict for qmark", cur.execute, "select ?", {"a": 1})
t("int params", cur.execute, "select ?", 1)
t("set params", cur.execute, "select ?", {1})
t("gen params", cur.execute, "select ?", (x for x in [1]))
t("None params", cur.execute, "select 1", None)
t("unsupported", cur.execute, "select ?", (object(),))
t("unsupported named", cur.execute, "select :a", {"a": object()})
t("int too large", cur.execute, "select ?", (2**63,))
t("int too small", cur.execute, "select ?", (-2**63 - 1,))
t("surrogate param", cur.execute, "select ?", ("\ud800",))
t("named with sequence", lambda: cur.execute("select :a", (1,)).fetchall())
t("executemany named seq", lambda: cur.executemany("insert into u values (:a, :b)", [(7, 7)]).rowcount)


class GetitemErr:
    def __len__(self):
        return 1
    def __getitem__(self, i):
        1 / 0


class LenErr:
    def __len__(self):
        1 / 0
    def __getitem__(self, i):
        return 1


class DictErr(dict):
    def __getitem__(self, k):
        1 / 0


class KeyErrSub(dict):
    def __missing__(self, k):
        raise KeyError(k)


t("seq getitem error", cur.execute, "select ?", GetitemErr())
t("seq len error", cur.execute, "select ?", LenErr())
t("dict getitem error", cur.execute, "select :a", DictErr())
t("dict KeyError", cur.execute, "select :a", KeyErrSub())

# Recursive use.
c3 = con.cursor()


def rec():
    yield (1, 1)
    c3.execute("select 1")
    yield (2, 2)


t("recursive use", c3.executemany, "insert into u values (?, ?)", rec())

# Attributes.
t("set connection", setattr, cur, "connection", con)
t("set description", setattr, cur, "description", None)
t("set rowcount", setattr, cur, "rowcount", 1)
t("set lastrowid", setattr, cur, "lastrowid", 1)
t("del rowcount", delattr, cur, "rowcount")
t("del arraysize", delattr, cur, "arraysize")
t("del cur.row_factory", delattr, cur, "row_factory")
t("del row_factory", delattr, con, "row_factory")
t("del text_factory", delattr, con, "text_factory")
t("set con.Error", setattr, con, "Error", 1)
t("del con.Error", delattr, con, "Error")
t("con.Error is", lambda: (con.Error is sqlite3.Error, con.ProgrammingError is sqlite3.ProgrammingError))
t("new attr con", setattr, con, "zzz", 1)
t("new attr cur", setattr, cur, "zzz", 1)
t("class attr", setattr, sqlite3.Connection, "zzz", 1)
for v in (True, 0, 2**32 - 1, 2**32, 2**64, -1, "x", 2.0, None):
    t("arraysize %r" % (v,), setattr, cur, "arraysize", v)
cur.arraysize = 1
cur.execute("select 1")
for v in (2**32, 2**64, -1, "x"):
    t("fetchmany %r" % (v,), cur.fetchmany, v)
t("fetchmany kw bad", lambda: cur.fetchmany(nope=1))
t("fetchmany 2 args", cur.fetchmany, 1, 2)
t("fetchone arg", cur.fetchone, 1)
t("fetchone kw", lambda: cur.fetchone(x=1))
t("fetchall arg", cur.fetchall, 1)
t("close arg", cur.close, 1)
t("con.close arg", con.close, 1)
t("setinputsizes()", cur.setinputsizes)
t("setinputsizes(1)", cur.setinputsizes, 1)
t("setoutputsize()", cur.setoutputsize)
t("setoutputsize(1, 2)", cur.setoutputsize, 1, 2)
t("setoutputsize 3", cur.setoutputsize, 1, 2, 3)
t("setoutputsize kw", lambda: cur.setoutputsize(size=1))

# Statement objects.
st = con("select 1")
t("Statement()", type(st))
t("Statement subclass", type, "S", (type(st),), {})
t("Statement attr", setattr, st, "x", 1)

# Closed cursor and closed connection.
c4 = con.cursor()
c4.execute("select 1")
c4.close()
t("closed cursor execute", c4.execute, "select 1")
t("closed cursor executescript", c4.executescript, "")
t("closed cursor fetchone", c4.fetchone)
t("closed cursor iter", lambda: list(c4))
t("closed cursor close", c4.close)
t("closed cursor attrs", lambda: (c4.description, c4.rowcount, c4.arraysize))
c5 = con.cursor()
c5.execute("select 1")
cur.close()
con.close()
t("closed con close", con.close)
t("closed con cursor", con.cursor)
t("closed con execute", con.execute, "select 1")
t("closed con executemany", con.executemany, "select 1", [])
t("closed con executescript", con.executescript, "")
t("closed con call", con, "select 1")
t("closed con row_factory", lambda: con.row_factory)
t("closed con text_factory", lambda: con.text_factory is str)
t("closed con Error", lambda: con.Error is sqlite3.Error)
t("closed con set row_factory", setattr, con, "row_factory", None)
t("cursor of closed fetchone", c5.fetchone)
t("cursor of closed execute", c5.execute, "select 1")
t("cursor of closed close", c5.close)
# A cursor mid-iteration when its connection is closed and initialised again: it can execute anew. Fetching the old
# rows is a documented difference (pyJVM finalizes every statement at close, plan 1.8: ProgrammingError; CPython
# returns the remaining rows), tested in tests/test_sqlite3_core.py.
con_r = sqlite3.connect(":memory:")
c_r = con_r.execute("select 1 union all select 2")
c_r.fetchone()
con_r.close()
t("mid-iteration fetch after close", c_r.fetchone)
con_r.__init__(":memory:")
t("execute after close and __init__", lambda: c_r.execute("select 5").fetchall())
con_r.close()
t("cursor of closed attrs", lambda: (c5.description, c5.rowcount, c5.arraysize))
t("Cursor(closed con)", lambda: type(sqlite3.Cursor(con)).__name__)

# Uninitialised objects: base __init__ not called.


class ConNoInit(sqlite3.Connection):
    def __init__(self, *a):
        pass


class CurNoInit(sqlite3.Cursor):
    def __init__(self, *a):
        pass


nc = ConNoInit()
t("noinit close", nc.close)
t("noinit cursor", nc.cursor)
t("noinit execute", nc.execute, "select 1")
t("noinit executemany", nc.executemany, "select 1", [])
t("noinit executescript", nc.executescript, "")
t("noinit call", nc, "select 1")
if LANE >= (3, 15):   # CPython 3.13.18 and 3.14.10 crash on a Cursor of an uninitialised Connection (measured)
    t("noinit Cursor()", lambda: type(sqlite3.Cursor(nc)).__name__)
    t("noinit Cursor execute", lambda: sqlite3.Cursor(nc).execute("select 1"))
live = sqlite3.connect(":memory:")
ncur = CurNoInit(live)
t("cur noinit execute", ncur.execute, "select 1")
t("cur noinit executemany", ncur.executemany, "select 1", [])
t("cur noinit executescript", ncur.executescript, "")
t("cur noinit fetchone", ncur.fetchone)
t("cur noinit fetchall", ncur.fetchall)
t("cur noinit next", next, ncur)
t("cur noinit close", ncur.close)
t("cur noinit iter", lambda: ncur.__iter__() is ncur)
t("cur noinit setinputsizes", ncur.setinputsizes, 1)
t("cur noinit setoutputsize", ncur.setoutputsize, 1)

# Re-initialisation: bad arguments keep the old database; a failed open leaves the object uninitialised.
r = sqlite3.connect(":memory:")
r.execute("create table k(a)")
t("reinit bad kw", r.__init__, ":memory:", nope=1)
t("after bad kw", lambda: r.execute("select * from k").fetchall())
t("reinit bad path type", r.__init__, 1)
t("after bad path", lambda: r.execute("select * from k").fetchall())
t("reinit new db", r.__init__, ":memory:")
t("after reinit", r.execute, "select * from k")
d = tempfile.mkdtemp()
try:
    t("reinit open error", r.__init__, os.path.join(d, "no", "x.db"))
finally:
    shutil.rmtree(d)
t("after failed open", r.execute, "select 1")
t("after failed open close", r.close)
live.close()
print("done")
