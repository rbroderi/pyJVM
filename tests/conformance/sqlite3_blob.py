# SPDX-License-Identifier: GPL-3.0-or-later
# sqlite3.Blob and Connection.blobopen (N6 ticket 8, plan 3.7, probe section G): every row of the probe, argument checks
# (count, keywords, types, overflow), read / write / seek / tell, index and slice get and set (positive steps; the
# negative-step rule of each lane), deletion, protocols, expiry after the row changed, closed blob, closed connection,
# a re-initialised connection, other threads, attached databases, a larger blob. Messages worded by SQLite are not printed
# (class and code only); texts the binding words itself are.
import copy
import pickle
import sqlite3
import sys
import threading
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
        code = getattr(e, "sqlite_errorcode", None)
        if code is None:
            out = "!! %s no code: %s" % (type(e).__name__, ascii(str(e)))
        else:
            out = "!! %s %s %s" % (type(e).__name__, code, e.sqlite_errorname)
    except BaseException as e:
        out = "!! %s: %s" % (type(e).__name__, ascii(str(e)))
    print("%-34s %s" % (label, out))


def kind(label, f, *a, **k):
    """Only the exception class (texts of the core's own protocols differ by lane)."""
    try:
        r = f(*a, **k)
        out = "-> " + ascii(r)
    except BaseException as e:
        out = "!! " + type(e).__name__
    print("%-34s %s" % (label, out))


def sysmsg(label, f, *a, **k):
    """As t, but a SystemError's text is not printed: CPython words 'returned NULL without setting an exception' or 'error
    return without exception set' by how often the call site has run (the specialised interpreter skips the first check)."""
    try:
        r = f(*a, **k)
        out = "-> " + ascii(r)
    except SystemError as e:
        out = "!! SystemError" + (" (no exception set)" if "without" in str(e) else "")
    except sqlite3.Error as e:
        out = "!! %s %s %s" % (type(e).__name__, getattr(e, "sqlite_errorcode", None), getattr(e, "sqlite_errorname", None))
    except BaseException as e:
        out = "!! %s: %s" % (type(e).__name__, ascii(str(e)))
    print("%-34s %s" % (label, out))


def fresh(size=10):
    c = sqlite3.connect(":memory:")
    c.execute("create table b(id integer primary key, d blob)")
    c.execute("insert into b values (1, zeroblob(%d))" % size)
    return c


# ---- the rows of probe section G ---------------------------------------------------------------------------------------
bcon = sqlite3.connect(":memory:")
bcon.execute("create table b(id integer primary key, d blob)")
bcon.execute("insert into b values (1, zeroblob(10))")
bcon.execute("insert into b values (2, 'text')")
bcon.execute("insert into b values (3, null)")
bl = bcon.blobopen("b", "d", 1)
t("blob type", lambda: (type(bl).__name__, len(bl), bl.tell(), repr(bl)[:22]))
t("blob write/read", lambda: (bl.write(b"hello"), bl.tell(), bl.seek(0), bl.read(3), bl.read(), bl.read(), bl.tell()))
t("blob read(-5)", lambda: (bl.seek(0), bl.read(-5)))
t("blob read(0)", lambda: (bl.seek(0), bl.read(0)))
t("blob read(100)", lambda: (bl.seek(5), bl.read(100)))
t("blob read str", lambda: bl.read("x"))
t("blob read 2**70", lambda: bl.read(2 ** 70))
t("blob write too long", lambda: (bl.seek(8), bl.write(b"abc")))
t("blob write str", lambda: bl.write("x"))
t("blob write mv/bytearray", lambda: (bl.seek(0), bl.write(memoryview(b"ab")), bl.write(bytearray(b"cd")), bl[0:4]))
t("blob seek", lambda: (bl.seek(2), bl.tell(), bl.seek(2, 1), bl.tell(), bl.seek(-1, 2), bl.tell(), bl.seek(10), bl.tell()))
t("blob seek 11", lambda: bl.seek(11))
t("blob seek -1", lambda: bl.seek(-1))
t("blob seek origin 3", lambda: bl.seek(0, 3))
t("blob seek overflow", lambda: bl.seek(2 ** 62, 1))
t("blob seek 2**70", lambda: bl.seek(2 ** 70))
t("blob getitem", lambda: (bl[0], bl[-1], bl[1:3], bl[::2], bl[5:2], bl[:]))
t("blob getitem 10", lambda: bl[10])
t("blob getitem -11", lambda: bl[-11])
t("blob getitem str", lambda: bl["a"])
t("blob getitem 2**70", lambda: bl[2 ** 70])
t("blob neg step", lambda: bl[::-1])
t("blob setitem", lambda: (bl.__setitem__(0, 65), bl.__setitem__(slice(1, 3), b"BC"), bl.__setitem__(slice(4, 10, 2), b"xyz"), bl[:]))
t("blob setitem 256", lambda: bl.__setitem__(0, 256))
t("blob setitem -1 val", lambda: bl.__setitem__(0, -1))
t("blob setitem str", lambda: bl.__setitem__(0, "a"))
t("blob setitem bytes", lambda: bl.__setitem__(0, b"a"))
t("blob setitem slice len", lambda: bl.__setitem__(slice(0, 2), b"abc"))
t("blob setitem neg step", lambda: bl.__setitem__(slice(None, None, -1), b"0123456789"))
t("blob setitem idx 10", lambda: bl.__setitem__(10, 1))
t("blob delitem", lambda: bl.__delitem__(0))
t("blob delslice", lambda: bl.__delitem__(slice(0, 1)))
t("blob iter", lambda: iter(bl))
t("blob contains", lambda: 65 in bl) if False else kind("blob contains", lambda: 65 in bl)
kind("blob bool", lambda: bool(bl))
t("blob bytes", lambda: bytes(bl))
t("blob enter/exit", lambda: (bl.__enter__() is bl, bl.__exit__(None, None, None), bl.read()))
t("blob closed read", lambda: bl.read())
t("blob closed len", lambda: len(bl))
t("blob closed close", lambda: bl.close())
t("blob closed enter", lambda: bl.__enter__())
t("blob closed getitem", lambda: bl[0])
t("blobopen text", lambda: bcon.blobopen("b", "d", 2).read())
t("blobopen null", lambda: bcon.blobopen("b", "d", 3))
t("blobopen norow", lambda: bcon.blobopen("b", "d", 99))
t("blobopen notable", lambda: bcon.blobopen("zz", "d", 1))
t("blobopen kw", lambda: bcon.blobopen("b", "d", 1, readonly=True, name="main").write(b"x"))
t("blobopen kw row", lambda: bcon.blobopen("b", "d", row=1))
t("blobopen readonly pos", lambda: bcon.blobopen("b", "d", 1, True))
t("blobopen row str", lambda: bcon.blobopen("b", "d", "x"))
t("blobopen row 2**70", lambda: bcon.blobopen("b", "d", 2 ** 70))
b2 = bcon.blobopen("b", "d", 1)
bcon.execute("update b set d = zeroblob(4) where id = 1")
t("blob expired", lambda: b2.read())
t("blob expired len", lambda: len(b2))
b3 = bcon.blobopen("b", "d", 1)
bcon.close()
t("blob after con close", lambda: b3.read())
t("blob after con close 2", lambda: b3.close())

# ---- more after-connection-close and after-close rows -----------------------------------------------------------------
for name, call in [("len", lambda: len(b3)), ("tell", lambda: b3.tell()), ("seek", lambda: b3.seek(0)), ("write", lambda: b3.write(b"x")),
                   ("getitem", lambda: b3[0]), ("setitem", lambda: b3.__setitem__(0, 1)), ("delitem", lambda: b3.__delitem__(0)),
                   ("enter", lambda: b3.__enter__()), ("exit", lambda: b3.__exit__(None, None, None))]:
    t("con closed " + name, call)
t("blobopen on closed con", lambda: bcon.blobopen("b", "d", 1))

# ---- expiry: a blob left past its end, an expired write, a deleted row ------------------------------------------------------
c = fresh()
b = c.blobopen("b", "d", 1)
b.seek(5)
c.execute("update b set d = zeroblob(4) where id = 1")
t("expired read 1", b.read)
t("expired len", lambda: len(b))
t("expired tell", b.tell)
t("expired read again (offset 5)", b.read)
t("expired read(0)", lambda: b.read(0))
t("expired read(3)", lambda: b.read(3))
t("expired write", lambda: b.write(b"x"))
t("expired write empty", lambda: b.write(b""))
t("expired seek 0", lambda: b.seek(0))
t("expired seek 1", lambda: b.seek(1))
t("expired getitem 0", lambda: b[0])
t("expired slice", lambda: b[0:3])
t("expired setitem", lambda: b.__setitem__(0, 1))
t("expired set empty slice", lambda: b.__setitem__(slice(0, 0), b""))
t("expired close", b.close)
t("expired closed read", b.read)
c.close()

c = fresh()
b = c.blobopen("b", "d", 1)
c.execute("update b set d = zeroblob(4) where id = 1")
t("fresh-expired write", lambda: b.write(b"x"))
t("fresh-expired len", lambda: len(b))
t("fresh-expired write empty", lambda: b.write(b""))
b.close()
c.close()

c = fresh()
b = c.blobopen("b", "d", 1)
c.execute("update b set d = zeroblob(4) where id = 1")
t("fresh-expired write empty first", lambda: b.write(b""))
b.close()
c.close()

c = fresh()
b = c.blobopen("b", "d", 1)
c.execute("delete from b")
t("deleted-row getitem", lambda: b[0])
t("deleted-row len", lambda: len(b))
b.close()
c.close()

c = fresh()
b = c.blobopen("b", "d", 1)
c.execute("update b set d = zeroblob(10) where id = 1")
t("same-size update read", b.read)
b.close()
c.close()

# ---- an empty blob ------------------------------------------------------------------------------------------------------
c = sqlite3.connect(":memory:")
c.execute("create table b(d blob)")
c.execute("insert into b values (zeroblob(0))")
b = c.blobopen("b", "d", 1)
t("empty len", lambda: len(b))
t("empty read", b.read)
t("empty write empty", lambda: b.write(b""))
t("empty write 1", lambda: b.write(b"x"))
t("empty seek 0", lambda: b.seek(0))
t("empty seek 1", lambda: b.seek(1))
t("empty getitem 0", lambda: b[0])
t("empty slice", lambda: b[:])
t("empty neg slice", lambda: b[::-1])
t("empty set slice", lambda: b.__setitem__(slice(None), b""))
b.close()
c.close()

# ---- slices -------------------------------------------------------------------------------------------------------------
c = fresh()
b = c.blobopen("b", "d", 1)
b[:] = b"0123456789"
t("step 3", lambda: b[::3])
t("step 100", lambda: b[::100])
t("step 2**62", lambda: b[::2 ** 62])
t("step 2**70", lambda: b[::2 ** 70])
t("step zero", lambda: b[::0])
t("neg step 1 elem", lambda: b[5:4:-1])
t("neg step empty", lambda: b[4:5:-1])
t("slice str", lambda: b["a":"b"])
t("slice float", lambda: b[1.0:2])
t("slice 2**70 stop", lambda: b[0:2 ** 70])
t("slice -2**70 start", lambda: b[-2 ** 70:3])
t("slice bounds", lambda: (b[-3:], b[:-3], b[3:-3], b[8:20], b[20:], b[-20:2], b[2:8:3], b[::5]))
t("set step 3", lambda: (b.__setitem__(slice(0, 10, 3), b"ABCD"), b[:]))
t("set step 2**62", lambda: (b.__setitem__(slice(1, 10, 2 ** 62), b"Z"), b[:]))
t("set neg step 1", lambda: b.__setitem__(slice(5, 4, -1), b"q"))
t("set neg step empty", lambda: b.__setitem__(slice(4, 5, -1), b""))
t("set neg step wrong size", lambda: b.__setitem__(slice(5, 4, -1), b"qq"))
t("set slice str", lambda: b.__setitem__(slice(0, 1), "a"))
t("set slice list", lambda: b.__setitem__(slice(0, 1), [1]))
t("set slice memoryview", lambda: (b.__setitem__(slice(0, 2), memoryview(b"xy")), b[:2]))
t("set slice non-contiguous", lambda: b.__setitem__(slice(0, 2), memoryview(b"abcd")[::2]))
t("set slice None", lambda: b.__setitem__(slice(0, 1), None))
t("set slice whole", lambda: (b.__setitem__(slice(None), b"0123456789"), b[:]))
t("set slice bytearray", lambda: (b.__setitem__(slice(2, 5), bytearray(b"abc")), b[:]))
t("setitem idx True", lambda: (b.__setitem__(True, 66), b[1]))
t("setitem val True", lambda: (b.__setitem__(0, True), b[0]))
t("setitem val 2**70", lambda: b.__setitem__(0, 2 ** 70))
t("setitem val None", lambda: b.__setitem__(0, None))
t("setitem val float", lambda: b.__setitem__(0, 1.0))
t("setitem val 255 / 0", lambda: (b.__setitem__(0, 255), b.__setitem__(1, 0), b[:2]))
t("getitem True", lambda: b[True])
t("getitem float", lambda: b[1.0])
t("getitem None", lambda: b[None])
t("getitem tuple", lambda: b[(1,)])
t("setitem idx str", lambda: b.__setitem__("a", 1))
t("setitem idx float", lambda: b.__setitem__(1.0, 1))
t("delitem str", lambda: b.__delitem__("a"))
t("delitem float", lambda: b.__delitem__(1.0))
t("delitem True", lambda: b.__delitem__(True))


class Idx:
    def __index__(self):
        return 2


t("getitem __index__", lambda: b[Idx()])
t("setitem __index__", lambda: (b.__setitem__(Idx(), 90), b[2]))
t("read __index__", lambda: (b.seek(0), b.read(Idx())))
t("seek __index__", lambda: (b.seek(Idx()), b.tell()))
t("slice __index__", lambda: b[Idx():4])
t("getitem int subclass", lambda: b[type("I", (int,), {})(2)])

# ---- argument checks ----------------------------------------------------------------------------------------------------
t("read None", lambda: b.read(None))
t("read True", lambda: (b.seek(0), b.read(True)))
t("read float", lambda: b.read(1.0))
t("read kw", lambda: b.read(length=1))
t("read 2 args", lambda: b.read(1, 2))
t("write kw", lambda: b.write(data=b"x"))
t("write 0 args", lambda: b.write())
t("write 2 args", lambda: b.write(b"x", b"y"))
t("write list", lambda: b.write([1, 2]))
t("write None", lambda: b.write(None))
t("write non-contiguous", lambda: b.write(memoryview(b"abcd")[::2]))
t("write empty at end", lambda: (b.seek(10), b.write(b""), b.tell()))
t("seek 0 args", lambda: b.seek())
t("seek 3 args", lambda: b.seek(0, 0, 0))
t("seek kw", lambda: b.seek(0, origin=1))
t("seek float", lambda: b.seek(1.0))
t("seek None", lambda: b.seek(None))
t("seek origin str", lambda: b.seek(0, "x"))
t("seek INT_MAX cur", lambda: (b.seek(3), b.seek(2 ** 31 - 1, 1)))
t("seek INT_MAX end", lambda: b.seek(2 ** 31 - 1, 2))
t("seek INT_MIN", lambda: b.seek(-2 ** 31))
t("seek 2**31", lambda: b.seek(2 ** 31))
t("seek -n end", lambda: (b.seek(-10, 2), b.tell(), b.seek(-3, 1) if False else b.tell()))
t("seek origin -1", lambda: b.seek(0, -1))
t("tell arg", lambda: b.tell(1))
t("tell kw", lambda: b.tell(x=1))
t("close arg", lambda: b.close(1))
t("close kw", lambda: b.close(x=1))
t("enter arg", lambda: b.__enter__(1))
t("exit 2 args", lambda: b.__exit__(1, 2))
t("exit 4 args", lambda: b.__exit__(1, 2, 3, 4))
t("exit kw", lambda: b.__exit__(type=1, val=2, tb=3))
t("exit result", lambda: (lambda b2: (b2.__exit__(1, 2, 3), b2.read()))(c.blobopen("b", "d", 1)))
t("len type", lambda: (type(len(b)), b.__len__()))
t("bool", lambda: bool(b))
t("repr", lambda: repr(b).startswith("<sqlite3.Blob object at 0x"))

# ---- the type -----------------------------------------------------------------------------------------------------------
t("Blob()", lambda: sqlite3.Blob())
t("type(b)()", lambda: type(b)())
t("subclass", lambda: type("X", (sqlite3.Blob,), {}))
t("setattr", lambda: setattr(b, "zzz", 1))
t("class setattr", lambda: setattr(sqlite3.Blob, "zzz", 1))
t("class names", lambda: (sqlite3.Blob.__module__, sqlite3.Blob.__name__, sqlite3.Blob.__qualname__, sqlite3.Blob.__mro__ == (sqlite3.Blob, object)))
kind("no __dict__", lambda: b.__dict__)  # the core words the message with the bare class name
t("pickle", lambda: pickle.dumps(b))
t("copy", lambda: copy.copy(b))
t("hash/eq", lambda: (type(hash(b)).__name__, b == b, b == 1))
t("public names", lambda: sorted(n for n in dir(b) if not n.startswith("_")))
t("protocol names", lambda: sorted(n for n in dir(b) if n in ("__len__", "__getitem__", "__setitem__", "__delitem__",
                                                           "__enter__", "__exit__", "__next__", "__bool__", "__buffer__")))
t("Blob in module", lambda: (sqlite3.Blob is type(b), "Blob" in dir(sqlite3)))
kind("iter", lambda: iter(b))
kind("list", lambda: list(b))
kind("tuple", lambda: tuple(b))
kind("enumerate", lambda: enumerate(b))
kind("reversed", lambda: reversed(b))
kind("bytes", lambda: bytes(b))
kind("bytearray", lambda: bytearray(b))
kind("memoryview", lambda: memoryview(b))
t("in", lambda: 65 in b)
kind("sum", lambda: sum(b))
kind("bind as parameter", lambda: c.execute("select ?", (b,)))  # Sqlite3Statement words the type without its module
t("with", lambda: (lambda: [v for v in [None]])())


def with_block():
    with c.blobopen("b", "d", 1) as w:
        w.write(b"WITH")
        got = w[:4]
    return got, w.read if False else None


t("with block", with_block)


def with_closed():
    with c.blobopen("b", "d", 1) as w:
        w.close()


t("with closed inside", with_closed)


def with_raises():
    try:
        with c.blobopen("b", "d", 1) as w:
            raise KeyError("x")
    except KeyError as e:
        return "KeyError passes", w.tell() if False else None


t("with raises", with_raises)

# ---- blobopen arguments -------------------------------------------------------------------------------------------------
t("blobopen name nope", lambda: c.blobopen("b", "d", 1, name="nope"))
t("blobopen nul table", lambda: c.blobopen("b\0", "d", 1))
t("blobopen nul col", lambda: c.blobopen("b", "d\0", 1))
t("blobopen nul name", lambda: c.blobopen("b", "d", 1, name="m\0"))
t("blobopen surrogate", lambda: c.blobopen("b\ud800", "d", 1))
t("blobopen table int", lambda: c.blobopen(1, "d", 1))
t("blobopen col int", lambda: c.blobopen("b", 1, 1))
t("blobopen name int", lambda: c.blobopen("b", "d", 1, name=1))
t("blobopen row float", lambda: c.blobopen("b", "d", 1.0))
t("blobopen row True", lambda: c.blobopen("b", "d", True).read(3))
t("blobopen row -2**63", lambda: c.blobopen("b", "d", -2 ** 63))
t("blobopen row 2**63", lambda: c.blobopen("b", "d", 2 ** 63))
t("blobopen row 2**63-1", lambda: c.blobopen("b", "d", 2 ** 63 - 1))
t("blobopen row None", lambda: c.blobopen("b", "d", None))
t("blobopen unexpected kw", lambda: c.blobopen("b", "d", 1, readonli=True))
t("blobopen kw table", lambda: c.blobopen(table="b", column="d", rowid=1))
t("blobopen no args", lambda: c.blobopen())
t("blobopen 4 positional", lambda: c.blobopen("b", "d", 1, False, "main"))
t("blobopen readonly 0", lambda: c.blobopen("b", "d", 1, readonly=0).write(b"x"))
t("blobopen readonly obj", lambda: c.blobopen("b", "d", 1, readonly=[1]).write(b"x"))
t("blobopen readonly False write", lambda: c.blobopen("b", "d", 1, readonly=False).write(b"ok"))
t("blobopen rowid column", lambda: c.blobopen("b", "id", 1))
t("blobopen no column", lambda: c.blobopen("b", "nope", 1))
t("blobopen case", lambda: c.blobopen("B", "D", 1).read(2))
t("blobopen str subclass", lambda: c.blobopen(type("S", (str,), {})("b"), "d", 1).read(2))
t("blobopen int subclass", lambda: c.blobopen("b", "d", type("I", (int,), {})(1)).read(2))
t("blobopen same blob twice", lambda: (c.blobopen("b", "d", 1).read(1), c.blobopen("b", "d", 1).read(1)))
uc = sqlite3.connect(":memory:")
t("blobopen unicode names", lambda: uc.execute("create table ä(ü blob)").connection.blobopen("ä", "ü", 1))
uc.close()
b.close()
c.close()

# ---- an attached database, the temp database, a view, a value written through the blob ---------------------------------
c = sqlite3.connect(":memory:")
c.execute("attach ':memory:' as aux")
c.execute("create table aux.a(id integer primary key, d blob)")
c.execute("insert into aux.a values (7, x'00112233')")
c.execute("create temp table tt(d blob)")
c.execute("insert into tt values (zeroblob(3))")
c.execute("create table main.m(d blob)")
c.execute("insert into m values (x'ff')")
c.execute("create view v as select d from m")
x = c.blobopen("a", "d", 7, name="aux")
t("aux read", x.read)
t("aux write", lambda: (x.seek(1), x.write(b"\xaa\xbb"), c.execute("select hex(d) from aux.a").fetchone()))
t("aux main has no a", lambda: c.blobopen("a", "d", 7))
y = c.blobopen("tt", "d", 1, name="temp")
t("temp write", lambda: (y.write(b"abc"), c.execute("select d from temp.tt").fetchone()))
t("view", lambda: c.blobopen("v", "d", 1))
t("value through blob", lambda: (c.blobopen("m", "d", 1).read(), c.execute("select typeof(d) from m").fetchone()))
x.close()
y.close()
c.close()

# ---- a larger blob, several blobs, a cursor in use ----------------------------------------------------------------------
c = fresh(100000)
b = c.blobopen("b", "d", 1)
data = bytes(i % 251 for i in range(100000))
t("large write", lambda: (b.write(data), b.tell()))
t("large read back", lambda: (b.seek(0), b.read() == data, b.tell()))
t("large slice", lambda: (b[::997] == data[::997], b[12345:54321:7] == data[12345:54321:7], b[-1] == data[-1]))
t("large set step", lambda: (b.__setitem__(slice(10, 90000, 1000), bytes(range(90))), c.execute("select hex(substr(d, 11, 1)), length(d) from b").fetchone()))
t("large read in pieces", lambda: [len(b.read(40000)) for _ in range(4)] if b.seek(0) is None else None)
cur = c.execute("select d from b")
t("select while open", lambda: (len(cur.fetchone()[0]), len(b)))
cur.close()
b2 = c.blobopen("b", "d", 1)
t("two blobs", lambda: (b2.write(b"\x01\x02"), b.seek(0), b.read(2)))
b.close()
t("one closed one open", lambda: (b2.read(2), b.tell() if False else None))
t("close twice", lambda: (b.close(), b.close()))
many = [c.blobopen("b", "d", 1) for _ in range(300)]
t("many blobs", lambda: len(many))
c.close()
t("after con.close, all blobs", lambda: b2.read())

# ---- a re-initialised connection, other threads -------------------------------------------------------------------------
c = fresh()
b = c.blobopen("b", "d", 1)
sqlite3.Connection.__init__(c, ":memory:")
# the replaced database lives on (a zombie handle) until its blobs close: the old blob stays usable
t("re-init: old blob len, tell", lambda: (len(b), b.tell()))
t("re-init: old blob write, read", lambda: (b.write(b"xy"), b.seek(0), b.read(3)))
t("re-init: old blob close", b.close)
t("re-init: old blob read after close", b.read)
t("re-init: blobopen without table", lambda: c.blobopen("b", "d", 1))
c.close()

import os
import shutil
import tempfile

rd = tempfile.mkdtemp()
try:
    def rfile(name, value):
        p = os.path.join(rd, name)
        k = sqlite3.connect(p)
        k.execute("create table t(b)")
        k.execute("insert into t values (?)", (value,))
        k.commit()
        k.close()
        return p

    p1 = rfile("a.db", b"AAAA")
    p2 = rfile("b.db", b"BBBBBBBB")

    # the old blob after re-init to another file: every method, and the write reaches the old file
    c = sqlite3.connect(p1, isolation_level=None)
    b = c.blobopen("t", "b", 1)
    t("reinit file: before", lambda: (len(b), b.read(1), b.tell()))
    sqlite3.Connection.__init__(c, p2)
    t("reinit file: len", lambda: len(b))
    t("reinit file: tell", b.tell)
    t("reinit file: read", lambda: b.read(2))
    t("reinit file: seek, read all", lambda: (b.seek(0), b.read()))
    t("reinit file: slice, index", lambda: (b[1:3], b[0], b[-1]))
    t("reinit file: write", lambda: b.write(b"ZZ"))
    t("reinit file: write empty", lambda: b.write(b""))
    t("reinit file: write too long", lambda: b.write(b"123456"))
    t("reinit file: setitem", lambda: (b.__setitem__(3, 65), b.__setitem__(slice(0, 2), b"pq")))
    t("reinit file: the new connection", lambda: c.execute("select b from t").fetchall())
    t("reinit file: blob again", lambda: (b.seek(0), b.read()))
    t("reinit file: enter, exit", lambda: (b.__enter__() is b, b.__exit__(None, None, None)))
    t("reinit file: read after exit", b.read)
    t("reinit file: close again", b.close)
    chk = sqlite3.connect(p1)
    t("reinit file: the old file", lambda: chk.execute("select b from t").fetchall())
    chk.close()
    c.close()

    # the new connection closed: the old blob refuses like a blob of a closed connection, and closes after a further re-init
    c = sqlite3.connect(p1)
    b = c.blobopen("t", "b", 1)
    sqlite3.Connection.__init__(c, p1)
    t("reinit same file: read", lambda: b.read(2))
    c.close()
    t("reinit closed: read", b.read)
    t("reinit closed: len", lambda: len(b))
    t("reinit closed: close", b.close)
    c.__init__(p2)
    t("reinit again: close", b.close)
    t("reinit again: read", b.read)
    c.close()

    # an old blob next to a cursor of the old database (the cursor's own survival of a re-init is not a Blob matter)
    c = sqlite3.connect(p2)
    cur = c.cursor()
    cur.execute("select b from t")
    b = c.blobopen("t", "b", 1)
    c.__init__(":memory:")
    t("reinit cursor: blob read", lambda: b.read(2))
    b.close()
    cur.close()
    c.close()

    # a blob whose row changed through the same connection before the re-init
    c = sqlite3.connect(p2, isolation_level=None)
    b = c.blobopen("t", "b", 1)
    t("expired: read before", lambda: b.read(1))
    c.execute("update t set b = zeroblob(2)")
    sqlite3.Connection.__init__(c, p1)
    sysmsg("expired reinit: read", b.read)
    t("expired reinit: len", lambda: len(b))
    t("expired reinit: read again", b.read)
    t("expired reinit: write", lambda: b.write(b"x"))
    t("expired reinit: getitem", lambda: b[0])
    t("expired reinit: close", b.close)
    t("expired reinit: read closed", b.read)
    c.close()

    # a blob that expired without being used: the first native call after the re-init reports it
    ops = [("write", lambda b: b.write(b"x")), ("read", lambda b: b.read(1)), ("getitem", lambda b: b[0]),
           ("setitem", lambda b: b.__setitem__(0, 1)), ("slice", lambda b: b[0:2]),
           ("setslice", lambda b: b.__setitem__(slice(0, 2), b"ab"))]
    for name, op in ops:
        c = sqlite3.connect(p2, isolation_level=None)
        b = c.blobopen("t", "b", 1)
        c.execute("update t set b = zeroblob(8)")
        sqlite3.Connection.__init__(c, ":memory:")
        sysmsg("fresh expired reinit: " + name, lambda: op(b))
        t("  then len", lambda: len(b))
        b.close()
        c.close()
finally:
    # CPython keeps the files of a re-initialised connection open on Windows (a measured leak), so a removal may fail
    shutil.rmtree(rd, ignore_errors=True)

for same in (True, False):
    c = sqlite3.connect(":memory:", check_same_thread=same)
    c.execute("create table b(d blob)")
    c.execute("insert into b values (zeroblob(6))")
    b = c.blobopen("b", "d", 1)
    out = {}

    def work():
        for name, call in [("read", lambda: b.read(1)), ("write", lambda: b.write(b"z")), ("seek", lambda: b.seek(0)), ("tell", lambda: b.tell()),
                           ("len", lambda: len(b)), ("getitem", lambda: b[0]), ("setitem", lambda: b.__setitem__(0, 1)),
                           ("enter", lambda: b.__enter__() is b), ("blobopen", lambda: c.blobopen("b", "d", 1).close()),
                           ("close", lambda: b.close())]:
            try:
                out[name] = ascii(call())
            except BaseException as e:
                out[name] = type(e).__name__ + (" thread" if "same thread" in str(e) else "")

    th = threading.Thread(target=work)
    th.start()
    th.join()
    t("other thread, check_same_thread=%s" % same, lambda: out)
    t("then main thread", lambda: (b.tell(), len(b)) if not same else b.read(1))
    c.close()

# ---- a file database: the blob writes through, the data is there after reopening ---------------------------------------
import os
import shutil
import tempfile

d = tempfile.mkdtemp()
try:
    p = os.path.join(d, "blob.db")
    c = sqlite3.connect(p)
    c.execute("create table b(d blob)")
    c.execute("insert into b values (zeroblob(8))")
    c.commit()
    b = c.blobopen("b", "d", 1)
    b.write(b"persist!")
    b.close()
    c.close()
    c = sqlite3.connect(p)
    t("file: persisted", lambda: c.execute("select d from b").fetchone())
    ro = c.blobopen("b", "d", 1, readonly=True)
    t("file: readonly read", ro.read)
    t("file: readonly write", lambda: ro.write(b"x"))
    t("file: readonly setitem", lambda: ro.__setitem__(0, 1))
    ro.close()
    c.close()
finally:
    shutil.rmtree(d)
print("done")
