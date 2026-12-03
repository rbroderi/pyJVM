# SPDX-License-Identifier: GPL-3.0-or-later
# sqlite3 backup, serialize / deserialize and interrupt (N6 ticket 9, plan 3.7): Connection.backup with pages, progress,
# name and sleep, to memory and to a temporary file; the argument, same-connection, busy-target and raising-progress rows;
# serialize / deserialize round trips with bytes, bytearray, memoryview and str, the empty-buffer MemoryError, junk data
# (NOTADB at the next statement); interrupt from another thread; closed, thread and uninitialised rows. SQLite's own
# wording is not printed (errors from SQLite show class, extended code and name).
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import warnings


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
            out = "!! %s no code: %s" % (type(e).__name__, re.sub(r"\d+", "N", str(e)))
    except BaseException as e:
        out = "!! %s: %s" % (type(e).__name__, e)
    print("%-36s %s" % (label, out))


def in_thread(fn):
    res = []

    def run():
        try:
            res.append("-> " + repr(fn()))
        except BaseException as e:
            res.append("!! %s: %s" % (type(e).__name__, re.sub(r"\d+", "N", str(e))))

    th = threading.Thread(target=run)
    th.start()
    th.join(60)
    return res[0] if res else "TIMEOUT"


def fresh():
    c = sqlite3.connect(":memory:")
    c.executescript("create table t(a integer primary key, b text, c blob, d real); insert into t values (1, 'x''y', x'00ff', 1.5);"
                    "insert into t values (2, null, null, null); create index i on t(b);"
                    "create table big(x); insert into big values (zeroblob(30000));")
    c.commit()
    return c


tmp = tempfile.mkdtemp(prefix="pyjvm-n6t9-")
try:
    src = fresh()
    dst = sqlite3.connect(":memory:")
    prog = []
    t("backup", lambda: (src.backup(dst, pages=1, progress=lambda s, r, n: prog.append((s, r >= 0, n > 0))),
                         dst.execute("select count(*) from t").fetchone(), len(prog) > 1, prog[-1][0], prog[0][0]))
    t("backup copy equal", lambda: dst.execute("select a, b, c, d from t order by a").fetchall())
    t("backup copy index", lambda: dst.execute("select name from sqlite_master order by name").fetchall())
    d2 = sqlite3.connect(":memory:")
    t("backup default args", lambda: (src.backup(d2), d2.execute("select count(*) from t").fetchone()))
    d2.close()
    d3 = sqlite3.connect(":memory:")
    prog2 = []
    t("backup keyword all", lambda: (src.backup(target=d3, pages=2, progress=lambda *a: prog2.append(a), name="main", sleep=0.0),
                                     len(prog2) > 1, all(len(a) == 3 for a in prog2)))
    d3.close()
    path = os.path.join(tmp, "target.db")
    fdb = sqlite3.connect(path)
    t("backup to file", lambda: (src.backup(fdb), fdb.execute("select count(*) from t").fetchone()))
    fdb.close()
    fdb = sqlite3.connect(path)
    t("backup file reopened", lambda: fdb.execute("select a, b from t order by a").fetchall())
    back = sqlite3.connect(":memory:")
    t("backup from file", lambda: (fdb.backup(back), back.execute("select count(*) from t").fetchone()))
    back.close()
    fdb.close()
    t("backup pos target only", lambda: src.backup(dst, 1))
    t("backup self", lambda: src.backup(src))
    t("backup non-con", lambda: src.backup(5))
    t("backup none target", lambda: src.backup(None))
    t("backup no args", lambda: src.backup())
    t("backup unknown kw", lambda: src.backup(dst, nope=1))
    t("backup progress 5", lambda: src.backup(dst, progress=5))
    t("backup progress none", lambda: src.backup(dst, progress=None))
    t("backup progress raises", lambda: src.backup(dst, pages=1, progress=lambda *a: 1 / 0))
    t("backup after raise", lambda: (src.backup(dst), dst.execute("select count(*) from t").fetchone()))
    t("backup name bad", lambda: src.backup(dst, name="nope"))
    t("backup name int", lambda: src.backup(dst, name=5))
    t("backup name nul", lambda: src.backup(dst, name="a\0b"))
    t("backup pages 0", lambda: src.backup(dst, pages=0))
    t("backup pages -1", lambda: src.backup(dst, pages=-1))
    t("backup pages str", lambda: src.backup(dst, pages="1"))
    t("backup pages big", lambda: src.backup(dst, pages=2 ** 40))
    t("backup sleep", lambda: src.backup(dst, pages=-1, sleep=0.0))
    t("backup sleep int", lambda: src.backup(dst, sleep=0))
    t("backup sleep str", lambda: src.backup(dst, sleep="x"))
    t("backup sleep nan", lambda: src.backup(dst, sleep=float("nan")))
    dst.execute("begin immediate")
    dst.execute("insert into t values (99, 1, 1, 1)")
    t("backup target in tx", lambda: src.backup(dst))
    dst.rollback()
    t("backup after rollback", lambda: src.backup(dst))
    for x in (dst, src):
        x.close()

    # ---- closed connections --------------------------------------------------------------------------------------------
    a, b = fresh(), sqlite3.connect(":memory:")
    a.close()
    t("backup closed source", lambda: a.backup(b))
    b2 = fresh()
    b.close()
    t("backup closed target 2", lambda: b2.backup(b))
    t("serialize closed", lambda: a.serialize())
    t("deserialize closed", lambda: a.deserialize(b"x"))
    t("interrupt closed", lambda: a.interrupt())
    t("backup closed self", lambda: a.backup(a))

    # ---- uninitialised connection --------------------------------------------------------------------------------------
    class Bare(sqlite3.Connection):
        def __init__(self):
            pass

    bare = Bare()
    t("bare backup", lambda: bare.backup(b2))
    t("bare backup target", lambda: b2.backup(bare))
    t("bare serialize", lambda: bare.serialize())
    t("bare deserialize", lambda: bare.deserialize(b"x"))
    t("bare interrupt", lambda: bare.interrupt())

    # ---- threads -------------------------------------------------------------------------------------------------------
    s = fresh()
    d = sqlite3.connect(":memory:")
    print("thread backup source   ", in_thread(lambda: s.backup(d)))
    def backup_into_new():
        m = sqlite3.connect(":memory:")
        try:
            return m.backup(s)
        finally:
            m.close()

    print("thread backup target   ", in_thread(backup_into_new))
    print("thread serialize       ", in_thread(lambda: s.serialize()))
    print("thread deserialize     ", in_thread(lambda: d.deserialize(b"x")))
    print("thread interrupt       ", in_thread(lambda: s.interrupt()))
    shared = sqlite3.connect(":memory:", check_same_thread=False)
    shared.executescript("create table t(a); insert into t values (1);")
    print("shared thread serialize", in_thread(lambda: len(shared.serialize()) > 0))
    def shared_backup():
        m = sqlite3.connect(":memory:", check_same_thread=False)
        try:
            shared.backup(m)
            return "ok"
        finally:
            m.close()

    print("shared thread backup   ", in_thread(shared_backup))
    d.close()

    # ---- backup while another thread holds a write transaction on the source ---------------------------------------------
    # SQLite answers BUSY until that thread commits; the backup must not keep the commit from running.
    bsrc = sqlite3.connect(":memory:", check_same_thread=False)
    bsrc.executescript("create table t(a); insert into t values (1);")
    bsrc.commit()
    bdst = sqlite3.connect(":memory:", check_same_thread=False)
    in_tx, saw_busy, bout = threading.Event(), threading.Event(), {}

    def progress_busy(status, remaining, total):
        if status in (5, 6):
            saw_busy.set()

    def writer():
        try:
            bsrc.execute("insert into t values (2)")
            in_tx.set()
            bout["busy seen"] = saw_busy.wait(10)
            bsrc.commit()
            bout["commit"] = "ok"
        except BaseException as e:
            bout["commit"] = type(e).__name__

    def copier():
        try:
            in_tx.wait(10)
            bsrc.backup(bdst, pages=1, progress=progress_busy, sleep=0.01)
            bout["backup"] = "ok"
        except BaseException as e:
            bout["backup"] = type(e).__name__

    ws = [threading.Thread(target=writer, daemon=True), threading.Thread(target=copier, daemon=True)]
    for th in ws:
        th.start()
    for th in ws:
        th.join(10)
    print("backup beside writer   ", "backup %s, commit %s, busy seen %s, hung %s" % (
        bout.get("backup"), bout.get("commit"), bout.get("busy seen"), any(th.is_alive() for th in ws)))
    if not any(th.is_alive() for th in ws):
        print("backup beside writer rows", bsrc.execute("select count(*) from t").fetchone(), bdst.execute("select count(*) from t").fetchone())
        bdst.close()
        bsrc.close()

    # ---- serialize / deserialize ---------------------------------------------------------------------------------------
    src = fresh()
    t("serialize", lambda: (type(src.serialize()).__name__, src.serialize()[:16], len(src.serialize()) % 4096))
    t("serialize twice equal", lambda: src.serialize() == src.serialize())
    t("serialize name main", lambda: src.serialize(name="main") == src.serialize())
    t("serialize temp", lambda: type(src.serialize(name="temp")).__name__)
    t("serialize name bad", lambda: src.serialize(name="nope"))
    t("serialize name int", lambda: src.serialize(name=5))
    t("serialize name nul", lambda: src.serialize(name="a\0b"))
    t("serialize pos", lambda: src.serialize("main"))
    t("serialize kw bad", lambda: src.serialize(nope=1))
    blob = src.serialize()
    dst = sqlite3.connect(":memory:")
    t("deserialize", lambda: (dst.deserialize(blob), dst.execute("select count(*) from t").fetchone()))
    t("deserialize rows", lambda: dst.execute("select a, b, c, d from t order by a").fetchall())
    t("deserialize writable", lambda: (dst.execute("insert into t values (3, 'new', null, null)") and None, dst.execute("select count(*) from t").fetchone()))
    t("deserialize source untouched", lambda: src.execute("select count(*) from t").fetchone())
    t("deserialize grows", lambda: (dst.execute("insert into big values (zeroblob(200000))") and None, dst.commit(),
                                    dst.execute("select count(*) from big").fetchone(), len(dst.serialize()) > len(blob)))
    t("deserialize again", lambda: (dst.deserialize(blob), dst.execute("select count(*) from t").fetchone()))
    dst.close()
    dst = sqlite3.connect(":memory:")
    t("deserialize bytearray", lambda: (dst.deserialize(bytearray(blob)), dst.execute("select count(*) from t").fetchone()))
    dst.close()
    dst = sqlite3.connect(":memory:")
    t("deserialize memoryview", lambda: (dst.deserialize(memoryview(blob)), dst.execute("select count(*) from t").fetchone()))
    dst.close()
    dst = sqlite3.connect(":memory:")
    t("deserialize str", lambda: dst.deserialize("x"))
    t("deserialize str usable", lambda: dst.execute("select 1").fetchall())
    dst.close()
    dst = sqlite3.connect(":memory:")
    t("deserialize junk", lambda: (dst.deserialize(b"junk" * 300), dst.execute("select 1 from sqlite_master").fetchall()))
    dst.close()
    dst = sqlite3.connect(":memory:")
    t("deserialize empty", lambda: (dst.deserialize(b""), dst.execute("select 1").fetchall()))
    t("deserialize empty then", lambda: dst.execute("select 1").fetchall())
    t("deserialize int", lambda: dst.deserialize(5))
    t("deserialize none", lambda: dst.deserialize(None))
    t("deserialize list", lambda: dst.deserialize([1, 2]))
    t("deserialize no args", lambda: dst.deserialize())
    t("deserialize kw data", lambda: dst.deserialize(data=blob))
    t("deserialize name int", lambda: dst.deserialize(blob, name=5))
    t("deserialize name nul", lambda: dst.deserialize(blob, name="a\0b"))
    t("deserialize pos name", lambda: dst.deserialize(blob, "main"))
    dst.close()
    dst = sqlite3.connect(":memory:")
    dst.executescript("create table keep(a)")
    t("deserialize in tx", lambda: (dst.execute("begin immediate") and None, dst.in_transaction, dst.deserialize(blob), dst.in_transaction))
    t("deserialize name bad in tx", lambda: dst.deserialize(blob, name="nope"))
    dst.rollback()
    t("deserialize after rollback", lambda: (dst.deserialize(blob), dst.execute("select count(*) from t").fetchone()))
    dst.close()
    dst = sqlite3.connect(":memory:")
    cur = dst.execute("select 1")
    t("deserialize with cursor", lambda: (dst.deserialize(blob), dst.execute("select count(*) from t").fetchone()))
    dst.close()
    fpath = os.path.join(tmp, "ser.db")
    fc = sqlite3.connect(fpath)
    fc.executescript("create table t(a); insert into t values (1), (2), (3)")
    fc.commit()
    t("serialize file db", lambda: (type(fc.serialize()).__name__, len(fc.serialize()) % 4096, fc.serialize()[:15]))
    def file_roundtrip():
        m = sqlite3.connect(":memory:")
        try:
            return m.deserialize(fc.serialize()), m.execute("select count(*) from t").fetchone()
        finally:
            m.close()

    t("file serialize deserialize", file_roundtrip)
    fc.close()

    # ---- interrupt -----------------------------------------------------------------------------------------------------
    ic = sqlite3.connect(":memory:", check_same_thread=False)
    t("interrupt idle", lambda: ic.interrupt())
    t("interrupt after idle", lambda: ic.execute("select 1").fetchall())
    t("interrupt args", lambda: ic.interrupt(1))
    t("interrupt kw", lambda: ic.interrupt(x=1))
    started = threading.Event()
    ic.create_function("started", 0, lambda: started.set() or 1)
    out = []

    def worker():
        try:
            out.append(("rows", ic.execute("with recursive c(x) as (select 1 union all select x + 1 from c where x < 1000000000 and started())"
                                           " select count(*) from c").fetchall()))
        except sqlite3.Error as e:
            out.append((type(e).__name__, e.sqlite_errorcode, e.sqlite_errorname))
        except BaseException as e:
            out.append((type(e).__name__, str(e)))

    th = threading.Thread(target=worker)
    th.start()
    ok = started.wait(60)
    ic.interrupt()
    th.join(120)
    print("interrupt running      ", ok, th.is_alive(), out)
    t("interrupt then usable", lambda: ic.execute("select 1").fetchall())
    ic.close()
    t("interrupt closed again", lambda: ic.interrupt())
    for c in (src, dst, s, shared, b2):
        try:
            c.close()
        except sqlite3.Error:
            pass
finally:
    shutil.rmtree(tmp, ignore_errors=True)
