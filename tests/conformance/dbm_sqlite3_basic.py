# SPDX-License-Identifier: GPL-3.0-or-later
# dbm.sqlite3 (N6 ticket 11): open with flags c, n, r and w, store / get / delete / iterate / len, the write error of a
# read-only database, an invalid flag, dbm.open choosing dbm.sqlite3, dbm.whichdb naming it, the context manager, close and
# re-initialisation errors, reopen. A temporary directory, removed at the end. Messages worded by SQLite are not printed.
import dbm
import dbm.sqlite3 as ds
import os
import shutil
import sqlite3
import tempfile


def t(label, f, *a, **k):
    try:
        out = "-> " + repr(f(*a, **k))
    except ds.error as e:
        out = "!! dbm.sqlite3.error (OSError subclass: %s)" % isinstance(e, OSError)
    except sqlite3.Error as e:
        out = "!! %s %s" % (type(e).__name__, getattr(e, "sqlite_errorname", "no code"))
    except Exception as e:
        out = "!! %s: %s" % (type(e).__name__, e)
    print("%-34s %s" % (label, out))


def snapshot(db):
    return len(db), sorted(db.keys()), sorted(db), [(k, v[:12], len(v)) for k, v in sorted(db.items())]


d = tempfile.mkdtemp(prefix="pyjvm_dbm_sqlite3_")
try:
    p = os.path.join(d, "one.db")
    print("module", ds.__name__, ds.error.__mro__[1].__name__, ds.open.__name__)

    # c: create, then store, get, delete, iterate, len
    db = ds.open(p, "c")
    print("type", type(db).__name__, len(db), list(db), db.keys())
    db[b"a"] = b"1"
    db[b"b"] = b"2"
    db["str-key"] = "str-value"
    db[b"bytes-key"] = bytearray(b"\x00\xff\x01")
    db[b"a"] = b"1b"
    print("snapshot", snapshot(db))
    print("get", db[b"a"], db[b"b"], db["str-key"], db[b"str-key"], db[b"bytes-key"], db.get(b"zz"), db.get(b"zz", b"dflt"))
    print("contains", b"a" in db, b"zz" in db, "str-key" in db)
    t("missing key", lambda: db[b"zz"])
    t("del missing", lambda: db.__delitem__(b"zz"))
    del db[b"b"]
    print("after del", snapshot(db))
    print("pop", db.pop(b"a"), db.pop(b"nope", b"d"), len(db))
    print("setdefault", db.setdefault(b"k", b"v"), db.setdefault(b"k", b"w"))
    db.update({b"u1": b"x", b"u2": b"y"})
    print("update", snapshot(db))
    # popitem() and clear() are not used: popitem() abandons a suspended iterator, whose open SELECT would block the
    # VACUUM below until the iterator is collected (refcounting on CPython, a later collection on pyJVM).
    for k in list(db):
        del db[k]
    print("deleted all", snapshot(db))
    db[b"empty"] = b""
    print("empty value", db[b"empty"], len(db))
    big = bytes(range(256)) * 400
    db[b"big"] = big
    print("big", db[b"big"] == big, len(db[b"big"]))
    print("has reorganize", hasattr(db, "reorganize"))
    if hasattr(db, "reorganize"):  # 3.15 and later
        db.reorganize()
    print("after reorganize", snapshot(db)[0])
    db.close()
    db.close()
    t("closed getitem", lambda: db[b"a"])
    t("closed len", lambda: len(db))
    t("closed setitem", lambda: db.__setitem__(b"a", b"b"))
    t("closed iter", lambda: list(db))
    try:
        db["x"] = "y"
    except ds.error as e:
        print("closed message", e)
    try:
        db.__init__(p, flag="r", mode=0o666)
    except ds.error as e:
        print("reinit message", e)

    # reopen with r: contents persist, writes fail with the dbm error class
    db = ds.open(p)
    print("reopen r", snapshot(db))
    t("r setitem", lambda: db.__setitem__(b"w", b"1"))
    t("r delitem", lambda: db.__delitem__(b"big"))
    print("still", len(db))
    db.close()

    # w: existing database, read and write
    db = ds.open(p, "w")
    db[b"w"] = b"1"
    print("reopen w", snapshot(db)[:2])
    db.close()
    db = ds.open(p, "r")
    print("w persisted", db[b"w"], len(db))
    db.close()

    # c keeps the data, n starts empty
    db = ds.open(p, "c")
    print("reopen c", len(db))
    db.close()
    db = ds.open(p, "n")
    print("reopen n", snapshot(db))
    db[b"fresh"] = b"1"
    db.close()

    # missing file: r and w fail, c and n create it
    m = os.path.join(d, "missing.db")
    t("r missing", ds.open, m, "r")
    t("w missing", ds.open, m, "w")
    print("missing exists", os.path.exists(m))
    t("flag x", ds.open, m, "x")
    t("flag none", ds.open, m, None)
    db = ds.open(m, "c")
    print("c created", os.path.exists(m), len(db))
    db.close()
    os.remove(m)
    db = ds.open(m, "n")
    print("n created", os.path.exists(m), len(db))
    db.close()

    # not a database
    junk = os.path.join(d, "junk.db")
    with open(junk, "wb") as f:
        f.write(b"this is not an sqlite database" * 10)
    db = ds.open(junk, "r")
    t("junk r len", len, db)
    t("junk r get", lambda: db[b"k"])
    db.close()

    # a name with a space and a hash-free unicode name, and a Path and bytes name
    import pathlib
    for name in ("with space.db", "café.db"):
        q = os.path.join(d, name)
        db = ds.open(q, "c")
        db[b"k"] = name.encode()
        db.close()
        db = ds.open(q)
        print("name", ascii(name), db[b"k"])
        db.close()
    db = ds.open(pathlib.Path(d) / "pathobj.db", "c")
    db[b"p"] = b"1"
    db.close()
    db = ds.open(os.fsencode(os.path.join(d, "pathobj.db")), "r")
    print("path and bytes names", db[b"p"])
    db.close()

    # context manager
    with ds.open(os.path.join(d, "ctx.db"), "c") as db:
        db[b"c"] = b"1"
        print("ctx inside", len(db), db._cx is not None)
    print("ctx closed", db._cx)
    t("ctx use after", lambda: db[b"c"])
    with ds.open(os.path.join(d, "ctx.db"), "r") as db2:
        print("ctx reopen", db2[b"c"])
    try:
        with ds.open(os.path.join(d, "ctx.db"), "w") as db3:
            db3[b"x"] = b"1"
            raise RuntimeError("boom")
    except RuntimeError as e:
        print("ctx exception", e, db3._cx)

    # dbm.open chooses dbm.sqlite3; whichdb names it
    q = os.path.join(d, "viadbm.db")
    db = dbm.open(q, "c")
    print("dbm.open type", type(db).__module__, type(db).__name__)
    db[b"k1"] = b"v1"
    db["k2"] = "v2"
    print("dbm.open data", snapshot(db))
    db.close()
    print("whichdb", dbm.whichdb(q), dbm.whichdb(p), dbm.whichdb(junk), dbm.whichdb(os.path.join(d, "nothing")))
    db = dbm.open(q, "r")
    print("dbm.open r", type(db).__module__, snapshot(db)[:2])
    t("dbm.open r write", lambda: db.__setitem__(b"x", b"y"))
    db.close()
    with dbm.open(q, "w") as db:
        db[b"k3"] = b"v3"
        print("dbm.open w", sorted(db.keys()))
    with dbm.open(q, "n") as db:
        print("dbm.open n", len(db))
    print("dbm names", dbm._names[0], "dbm.sqlite3" in dbm._names)
    t("dbm.open missing r", dbm.open, os.path.join(d, "nofile"), "r")

    # the raw table the module writes
    q = os.path.join(d, "raw.db")
    with ds.open(q, "c") as db:
        db[b"k"] = b"v"
        db[1] = 2
    cx = sqlite3.connect(q)
    try:
        print("raw", cx.execute("select typeof(key), typeof(value), key, value from Dict order by key").fetchall())
        print("schema", [r[0] for r in cx.execute("select name from sqlite_master where type='table'")])
    finally:
        cx.close()

    # two handles open at once on one database, each writing while the other is open
    q2 = os.path.join(d, "two.db")
    h1 = ds.open(q2, "c")
    h1[b"a"] = b"1"
    h2 = ds.open(q2, "w")
    h2[b"b"] = b"2"
    h1[b"c"] = b"3"
    print("two handles", snapshot(h1)[1], snapshot(h2)[1], len(h1), len(h2), h2[b"a"], h1[b"b"])
    del h1[b"a"]
    print("after delete", sorted(h2.keys()))
    h2.close()
    h1.close()
finally:
    shutil.rmtree(d, ignore_errors=True)
print("removed", not os.path.exists(d))
