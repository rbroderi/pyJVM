# SPDX-License-Identifier: GPL-3.0-or-later
# sqlite3 thread rules (N6 ticket 10, plan 3.8): every Connection, Cursor and Blob operation called from another thread
# with check_same_thread=True (which raise the ProgrammingError, which do not) and the same operations with
# check_same_thread=False; objects created in a worker thread and used on the main thread and on a third thread; the
# message format (thread ids printed as N, checked against threading.get_ident). Every thread is joined (with a bound);
# SQLite's own wording is not printed (errors from SQLite show class, extended code and name).
import re
import sqlite3
import threading


def fmt(fn):
    try:
        r = fn()
        if isinstance(r, (sqlite3.Connection, sqlite3.Cursor, sqlite3.Blob)):
            return "-> " + type(r).__name__
        return "-> " + repr(r)
    except sqlite3.Error as e:
        if hasattr(e, "sqlite_errorcode"):
            return "!! %s %s %s" % (type(e).__name__, e.sqlite_errorcode, e.sqlite_errorname)
        return "!! %s: %s" % (type(e).__name__, re.sub(r"\d+", "N", str(e)))
    except BaseException as e:
        return "!! %s: %s" % (type(e).__name__, re.sub(r"\d+", "N", str(e)))


def in_thread(fn):
    res = []
    th = threading.Thread(target=lambda: res.append(fn()))
    th.start()
    th.join(60)
    return res[0] if res else "TIMEOUT"


def setup(check):
    con = sqlite3.connect(":memory:", check_same_thread=check)
    con.execute("create table t(a)")
    con.execute("create table b(d)")
    con.executemany("insert into t values (?)", [(1,), (2,), (3,)])
    con.execute("insert into b values (zeroblob(4))")
    con.commit()
    cur = con.execute("select a from t order by a")
    blob = con.blobopen("b", "d", 1)
    return con, cur, blob


def blob_and_close(con):
    b = con.blobopen("b", "d", 1)
    n = len(b)
    b.close()
    return n


def ops(con, cur, blob, other):
    """(label, callable) in an order that keeps the objects usable; close() of each comes last."""
    return [
        ("con.cursor", lambda: con.cursor()),
        ("con.execute", lambda: con.execute("select count(*) from t").fetchone()),
        ("con.executemany", lambda: con.executemany("insert into t values (?)", [(9,)]).rowcount),
        ("con.executescript", lambda: con.executescript("delete from t where a = 9")),
        ("con.call", lambda: type(con("select 1")).__name__),
        ("con.commit", con.commit),
        ("con.rollback", con.rollback),
        ("con.in_transaction", lambda: con.in_transaction),
        ("con.total_changes", lambda: con.total_changes),
        ("con.isolation_level", lambda: con.isolation_level),
        ("con.set isolation_level", lambda: setattr(con, "isolation_level", "DEFERRED")),
        ("con.set isolation_level None", lambda: setattr(con, "isolation_level", None)),
        ("con.autocommit", lambda: con.autocommit),
        ("con.set autocommit", lambda: setattr(con, "autocommit", sqlite3.LEGACY_TRANSACTION_CONTROL)),
        ("con.row_factory", lambda: con.row_factory),
        ("con.set row_factory", lambda: setattr(con, "row_factory", None)),
        ("con.text_factory", lambda: con.text_factory.__name__),
        ("con.set text_factory", lambda: setattr(con, "text_factory", str)),
        ("con.enter", lambda: con.__enter__() is con),
        ("con.exit", lambda: con.__exit__(None, None, None)),
        ("con.create_function", lambda: con.create_function("f", 0, lambda: 1)),
        ("con.create_aggregate", lambda: con.create_aggregate("g", 1, None)),
        ("con.create_window_function", lambda: con.create_window_function("w", 1, None)),
        ("con.create_collation", lambda: con.create_collation("k", None)),
        ("con.set_authorizer", lambda: con.set_authorizer(None)),
        ("con.set_progress_handler", lambda: con.set_progress_handler(None, 0)),
        ("con.set_trace_callback", lambda: con.set_trace_callback(None)),
        ("con.iterdump", lambda: len(list(con.iterdump()))),
        ("con.backup", lambda: con.backup(other)),
        ("con.serialize", lambda: con.serialize()[:16]),
        ("con.deserialize", lambda: con.deserialize(con.serialize())),
        ("con.getlimit", lambda: con.getlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH)),
        ("con.setlimit", lambda: con.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 1000000000)),
        ("con.getconfig", lambda: con.getconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_TRIGGER)),
        ("con.setconfig", lambda: con.setconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_TRIGGER, True)),
        ("con.enable_load_extension", lambda: con.enable_load_extension(False)),
        ("con.blobopen", lambda: blob_and_close(con)),
        ("con.repr", lambda: type(repr(con)).__name__),
        ("cur.execute", lambda: cur.execute("select a from t order by a") is cur),
        ("cur.fetchone", cur.fetchone),
        ("cur.fetchmany", lambda: cur.fetchmany(1)),
        ("cur.next", lambda: next(cur)),
        ("cur.fetchall", cur.fetchall),
        ("cur.executemany", lambda: cur.executemany("insert into t values (?)", [(8,)]) is cur),
        ("cur.executescript", lambda: cur.executescript("delete from t where a = 8") is cur),
        ("cur.description", lambda: cur.description),
        ("cur.rowcount", lambda: cur.rowcount),
        ("cur.lastrowid", lambda: type(cur.lastrowid).__name__),
        ("cur.arraysize", lambda: cur.arraysize),
        ("cur.set arraysize", lambda: setattr(cur, "arraysize", 2)),
        ("cur.row_factory", lambda: cur.row_factory),
        ("cur.connection", lambda: cur.connection is con),
        ("cur.setinputsizes", lambda: cur.setinputsizes(None)),
        ("cur.setoutputsize", lambda: cur.setoutputsize(1)),
        ("blob.len", lambda: len(blob)),
        ("blob.read", lambda: blob.read(2)),
        ("blob.tell", blob.tell),
        ("blob.seek", lambda: blob.seek(0)),
        ("blob.write", lambda: blob.write(b"ab")),
        ("blob.getitem", lambda: blob[0]),
        ("blob.setitem", lambda: blob.__setitem__(1, 66)),
        ("blob.enter", lambda: blob.__enter__() is blob),
        ("blob.close", blob.close),
        ("con.interrupt", con.interrupt),
        ("cur.close", cur.close),
        ("con.close", con.close),
    ]


for check in (True, False):
    con, cur, blob = setup(check)
    other = sqlite3.connect(":memory:")
    other.execute("create table o(x)")
    other.commit()
    for label, fn in ops(con, cur, blob, other):
        print("%-6s %-30s %s" % ("check" if check else "nochk", label, in_thread(lambda: fmt(fn))))
    # whatever the thread could not close
    print("%-6s %-30s %s" % ("check" if check else "nochk", "main blob.close", fmt(blob.close)))
    print("%-6s %-30s %s" % ("check" if check else "nochk", "main cur.close", fmt(cur.close)))
    print("%-6s %-30s %s" % ("check" if check else "nochk", "main con.close", fmt(con.close)))
    print("%-6s %-30s %s" % ("check" if check else "nochk", "closed in_transaction", in_thread(lambda: fmt(lambda: con.in_transaction))))
    other.close()

# the message format: the creating thread's id and the calling thread's id
main_id = threading.get_ident()
con = sqlite3.connect(":memory:")
seen = []


def grab():
    try:
        con.execute("select 1")
    except sqlite3.ProgrammingError as e:
        seen.append((str(e), threading.get_ident()))


th = threading.Thread(target=grab)
th.start()
th.join(60)
text, tid = seen[0]
ids = [int(x) for x in re.findall(r"thread id (\d+)", text)]
print("message", re.sub(r"\d+", "N", text))
print("message ids", ids == [main_id, tid], main_id != tid)
con.close()

# created in a worker thread: unusable on the main thread and on a third thread; the worker closes it at the end
made = {}
ready = threading.Event()
go = threading.Event()


def make():
    c = sqlite3.connect(":memory:")
    c.execute("create table t(a)")
    made["con"] = c
    made["cur"] = c.execute("select 1")
    made["tid"] = threading.get_ident()
    ready.set()
    go.wait(60)
    made["cur"].close()
    made["closed"] = fmt(c.close)


th = threading.Thread(target=make)
th.start()
ready.wait(60)
wc = made["con"]
print("worker-made on main execute", fmt(lambda: wc.execute("select 1")))
print("worker-made on main cur.fetchone", fmt(made["cur"].fetchone))
print("worker-made on main close", fmt(wc.close))
print("worker-made on third execute", in_thread(lambda: fmt(lambda: wc.execute("select 1"))))
print("worker-made on main interrupt", fmt(wc.interrupt))
print("worker-made on main in_transaction", fmt(lambda: wc.in_transaction))
try:
    wc.cursor()
except sqlite3.ProgrammingError as e:
    print("worker-made ids", [int(x) for x in re.findall(r"thread id (\d+)", str(e))] == [made["tid"], main_id])
go.set()
th.join(60)
print("worker-made closed by its thread", made.get("closed"))
# a check_same_thread=False connection made in a thread that has ended works anywhere
made2 = {}


def make2():
    made2["con"] = sqlite3.connect(":memory:", check_same_thread=False)
    made2["con"].execute("create table t(a)")


th = threading.Thread(target=make2)
th.start()
th.join(60)
nc = made2["con"]
print("nochk worker-made on main", fmt(lambda: nc.execute("insert into t values (1)").rowcount))
print("nochk worker-made on third", in_thread(lambda: fmt(lambda: nc.execute("select count(*) from t").fetchone())))
print("nochk worker-made close", fmt(nc.close))

# a closed connection from another thread: the thread check comes first with check_same_thread=True
cc = sqlite3.connect(":memory:")
cc.close()
print("closed check other thread execute", in_thread(lambda: fmt(lambda: cc.execute("select 1"))))
print("closed check other thread close", in_thread(lambda: fmt(cc.close)))
print("closed check other thread interrupt", in_thread(lambda: fmt(cc.interrupt)))
print("done")
