# SPDX-License-Identifier: GPL-3.0-or-later
"""sqlite3 threads, lifetime and GIL-less stress (N6 ticket 10; pyJVM only, vendored library, test hooks on).

Each program runs in its own JVM with an overall time limit, and inside it every thread is joined with a bound and a
watchdog ends the program, so a deadlock fails instead of hanging. Rows are ``label: -> value`` / ``label: !! error``.

* shared: (a) 8 threads x 2,000 operations on one ``check_same_thread=False`` connection (inserts with a Python function,
  selects with a collation, fetches, commits): exact final counts; (h) ``register_adapter`` / ``register_converter`` on
  one thread while others bind and convert; (c) ``interrupt()`` from a second thread ends a long ``select``;
  ``interrupt()`` stress (two interrupting threads against a querying thread; ``interrupt`` racing ``close``); (d)
  ``close()`` while another thread is inside ``execute``, a fetch loop, ``executemany`` or ``executescript``, and two
  closers at once: a clean ``ProgrammingError`` or a clean wait.
* backup: (e) two opposite ``backup`` calls from two threads; ticket 9's paths with a writer thread (another connection
  to the source file holding write transactions; a writer on the source connection itself); the accepted gap (a
  ``backup`` started from a ``row_factory`` while another thread holds a write on the source hangs; xfail).
* lifetime: (f) connections, cursors and blobs dropped on many threads, some in reference cycles, then the 1.8 poll
  (``gc.collect()`` + 50 ms, bound 10 s): handle count back to zero, one ``ResourceWarning`` per dropped connection;
  (g) connections whose creating thread has ended (or is still blocked) are finalized without the thread-check error;
  ``Connection.__init__`` while other threads use blobs and cursors of the old database (the blobs keep the old
  handle; the cursors raise the documented closed-database error; CPython 3.13-3.15 keep fetching (measured): xfail row).

These programs check pyJVM's own guarantees (no GIL: one lock per connection). They are not CPython reference
programs, and CPython is not expected to pass them: on CPython 3.15 they can deadlock with the GIL held (shared),
crash in the re-init section (lifetime) or hang in the opposite file backups (backup).
* workers: (i) 4 Python threads, each with its own connection and ``PRAGMA threads=4``, sorting with a Python collation
  that updates a shared counter under a lock; a variant whose collation raises once: each ``execute`` raises exactly
  once and the connection stays usable; (j) ``close()`` from another thread while SQLite worker threads are inside the
  collation; ``interrupt()`` during a worker-thread sort.

``PYJVM_SQLITE3_STRESS=1`` multiplies the counts."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import build_selfhosted

WINDOWS = sys.platform == "win32"
NATIVE = Path("pyjvm315", "runtime", "native", ("windows" if WINDOWS else "linux") + "-x86_64",
              "pyjvm_sqlite3.dll" if WINDOWS else "libpyjvm_sqlite3.so")
STRESS = os.environ.get("PYJVM_SQLITE3_STRESS") == "1"
CLOSED = "ProgrammingError Cannot operate on a closed database."

COMMON = '''
import _sqlite3
import gc
import os
import random
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import warnings

STRESS = os.environ.get("PYJVM_SQLITE3_STRESS") == "1"
CLOSED = "ProgrammingError Cannot operate on a closed database."
NOT_INIT = "ProgrammingError Base Connection.__init__ not called."

def t(label, f):
    try:
        out = "-> " + repr(f())
    except BaseException as e:
        out = "!! %s %s" % (type(e).__name__, e)
    print(label + ": " + out)
    sys.stdout.flush()

def err(e):
    return "%s %s" % (type(e).__name__, e)

def watchdog(seconds):
    def fire():
        print("WATCHDOG: the program ran over %d s" % seconds)
        sys.stdout.flush()
        os._exit(4)
    timer = threading.Timer(seconds, fire)
    timer.daemon = True
    timer.start()

def run_threads(label, bodies, timeout):
    """Starts one daemon thread per body (called with its index), joins them all within timeout; on a hang the program
    ends at once (a hung thread may hold a connection lock). Returns the exceptions the bodies raised."""
    errors = []
    def wrap(fn, i):
        def body():
            try:
                fn(i)
            except BaseException as e:
                errors.append(err(e))
        return body
    threads = [threading.Thread(target=wrap(fn, i), daemon=True) for i, fn in enumerate(bodies)]
    for th in threads:
        th.start()
    end = time.monotonic() + timeout
    for th in threads:
        th.join(max(0.0, end - time.monotonic()))
    if any(th.is_alive() for th in threads):
        print("HUNG: " + label)
        sys.stdout.flush()
        os._exit(3)
    return errors

def live():
    return _sqlite3._pyjvm_live()

def poll(cond, bound=10.0):
    """Plan 1.8: gc.collect() then 50 ms, until cond() holds; the seconds it took, or None at the bound."""
    start = time.monotonic()
    while True:
        gc.collect()
        if cond():
            return round(time.monotonic() - start, 1) < bound
        if time.monotonic() - start > bound:
            return None
        time.sleep(0.05)
'''

SHARED = COMMON + '''
watchdog(600 if STRESS else 240)
t("start live", live)

# ---- (a) one connection, 8 threads ---------------------------------------------------------------------------------
N = 10000 if STRESS else 2000
con = sqlite3.connect(":memory:", check_same_thread=False)
con.execute("create table t(th, i, v)")
con.create_function("f", 1, lambda x: x * 2)
con.create_collation("rev", lambda a, b: (b > a) - (b < a))
def shared(k):
    for i in range(N):
        m = i % 4
        if m < 2:
            con.execute("insert into t values (?, ?, f(?))", (k, i, i))
        elif m == 2:
            rows = con.execute("select i from t where th = ? order by cast(i as text) collate rev limit 3", (k,)).fetchall()
            if len(rows) != min(3, i // 2 + 1):
                raise AssertionError("rows %r at %d" % (rows, i))
        elif i % 40 == 3:
            con.commit()
        else:
            cur = con.execute("select count(*), sum(v) from t where th = ?", (k,))
            if cur.fetchone()[0] != i // 2 + 1:
                raise AssertionError("count at %d" % i)
t("shared errors", lambda: run_threads("shared", [shared] * 8, 400 if STRESS else 150))
con.commit()
mine = [i for i in range(N) if i % 4 < 2]
t("shared counts", lambda: con.execute("select th, count(*), count(distinct i), sum(v) from t group by th order by th").fetchall()
  == [(k, len(mine), len(mine), 2 * sum(mine)) for k in range(8)])
t("shared total", lambda: con.execute("select count(*) from t").fetchone()[0] == 8 * len(mine))
t("shared integrity", lambda: con.execute("pragma integrity_check").fetchone())
con.close()

# ---- (h) registry races ---------------------------------------------------------------------------------------------
class P:
    def __init__(self, x):
        self.x = x
def a1(p):
    return "a1:%d" % p.x
def a2(p):
    return "a2:%d" % p.x
others = [type("Q%d" % j, (), {}) for j in range(64)]
sqlite3.register_adapter(P, a1)
sqlite3.register_converter("PT", lambda b: b.decode())
stop = threading.Event()
def registrar(_):
    j = 0
    while not stop.is_set():
        sqlite3.register_adapter(P, a1 if j % 2 else a2)
        sqlite3.register_adapter(others[j % 64], str)
        if j % 64 == 63:
            for q in others:
                sqlite3.adapters.pop((q, sqlite3.PrepareProtocol), None)
        sqlite3.register_converter("PT", (lambda b: b.decode()) if j % 2 else (lambda b: str(b, "utf-8")))
        sqlite3.register_converter("OTHER%d" % (j % 64), bytes)
        j += 1
M = 3000 if STRESS else 600
def binder(k):
    c = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
    try:
        c.execute("create table p(v PT)")
        for i in range(M):
            c.execute("insert into p values (?)", (P(i),))
        vals = [r[0] for r in c.execute("select v from p order by rowid")]
        bad = [v for i, v in enumerate(vals) if v not in ("a1:%d" % i, "a2:%d" % i)]
        if bad or len(vals) != M:
            raise AssertionError("bad values %r" % bad[:3])
    finally:
        c.close()
reg = threading.Thread(target=registrar, args=(0,), daemon=True)
reg.start()
t("registry errors", lambda: run_threads("registry", [binder] * 6, 300 if STRESS else 120))
stop.set()
reg.join(30)
t("registry registrar ended", lambda: not reg.is_alive())

# ---- (c) interrupt() ends a long select --------------------------------------------------------------------------
con = sqlite3.connect(":memory:", check_same_thread=False)
started = threading.Event()
res = []
def endless(_):
    started.set()
    try:
        con.execute("with recursive c(x) as (select 1 union all select x + 1 from c) select count(*) from c").fetchone()
        res.append("finished")
    except BaseException as e:
        res.append(err(e))
th = threading.Thread(target=endless, args=(0,), daemon=True)
th.start()
started.wait(30)
end = time.monotonic() + 30
while th.is_alive() and time.monotonic() < end:
    con.interrupt()
    th.join(0.01)
if th.is_alive():
    print("HUNG: interrupt long select")
    os._exit(3)
t("interrupt long select", lambda: res)
t("interrupt usable after", lambda: con.execute("select 1").fetchone())
con.close()

# ---- interrupt() stress: two interrupting threads against a querying thread --------------------------------------
R = 1000 if STRESS else 200
con = sqlite3.connect(":memory:", check_same_thread=False)
con.execute("create table t(x)")
con.executemany("insert into t values (?)", [(i,) for i in range(300)])
counts = {"ok": 0, "interrupted": 0, "other": []}
done = threading.Event()
def querying(_):
    try:
        for r in range(R):
            try:
                n = con.execute("select count(*) from t a, t b where a.x < b.x").fetchone()[0]
                if n != 300 * 299 // 2:
                    counts["other"].append("count %d" % n)
                counts["ok"] += 1
            except sqlite3.OperationalError as e:
                if str(e) == "interrupted" and e.sqlite_errorcode == 9:
                    counts["interrupted"] += 1
                else:
                    counts["other"].append(err(e))
    finally:
        done.set()
def interrupting(k):
    rnd = random.Random(k)
    while not done.is_set():
        con.interrupt()
        time.sleep(rnd.random() * 0.003)
def reading(_):
    while not done.is_set():
        con.in_transaction
        con.total_changes
        time.sleep(0.001)
t("interrupt stress errors", lambda: run_threads("interrupt stress", [querying, interrupting, interrupting, reading], 300 if STRESS else 120))
t("interrupt stress totals", lambda: (counts["ok"] + counts["interrupted"] == R, counts["other"]))
t("interrupt stress exercised", lambda: counts["interrupted"] > 0)
t("interrupt stress usable", lambda: con.execute("select count(*) from t").fetchone())
con.close()

# interrupt() racing close(): None before the close, the closed error after it, nothing else
K = 300 if STRESS else 60
outcomes = set()
for k in range(K):
    c = sqlite3.connect(":memory:", check_same_thread=False)
    c.execute("create table t(x)")
    stop = threading.Event()
    def hammer(_, c=c, stop=stop):
        while not stop.is_set():
            try:
                outcomes.add(repr(c.interrupt()))
            except BaseException as e:
                outcomes.add(err(e))
                return
    h = threading.Thread(target=hammer, args=(0,), daemon=True)
    h.start()
    time.sleep(random.random() * 0.002)
    c.close()
    stop.set()
    h.join(30)
    if h.is_alive():
        print("HUNG: interrupt close race")
        os._exit(3)
t("interrupt close race", lambda: sorted(outcomes))

# ---- (d) close() while another thread is inside execute ----------------------------------------------------------
def race(label, setup, work, rounds):
    seen = set()
    for r in range(rounds):
        c = sqlite3.connect(":memory:", check_same_thread=False)
        setup(c)
        inside = threading.Event()
        out = []
        def body(_):
            try:
                out.append(repr(work(c, inside)))   # a repr, so results and error texts sort together
            except BaseException as e:
                out.append(err(e))
            inside.set()
        w = threading.Thread(target=body, args=(0,), daemon=True)
        w.start()
        inside.wait(30)
        time.sleep(random.random() * 0.01)
        try:
            closed = repr(c.close())
        except BaseException as e:
            closed = err(e)
        w.join(60)
        if w.is_alive():
            print("HUNG: " + label)
            os._exit(3)
        seen.add((closed, out[0]))
        try:
            c.close()
        except BaseException as e:
            seen.add(("second close", err(e)))
    return sorted(seen)

def rows(c):
    c.execute("create table t(x)")
    c.executemany("insert into t values (?)", [(i,) for i in range(20000)])
    c.commit()

def long_count(c, inside):
    inside.set()
    return c.execute("with recursive c(x) as (select 1 union all select x + 1 from c where x < 300000) select count(*) from c").fetchone()
def fetch_loop(c, inside):
    cur = c.execute("select x from t")
    n = 0
    while True:
        inside.set()
        if cur.fetchone() is None:
            return "all %d" % n
        n += 1
def many(c, inside):
    def gen():
        for i in range(5000):
            inside.set()
            yield (i,)
    c.executemany("insert into t values (?)", gen())
    return "all"
def script(c, inside):
    inside.set()
    c.executescript("create table s(x); insert into s select x from t; insert into s select x from t; drop table s;")
    return "all"
ROUNDS = 100 if STRESS else 15
t("close during execute", lambda: race("close during execute", lambda c: None, long_count, ROUNDS))
t("close during fetch loop", lambda: race("close during fetch", rows, fetch_loop, ROUNDS))
t("close during executemany", lambda: race("close during executemany", rows, many, ROUNDS))
t("close during executescript", lambda: race("close during executescript", rows, script, ROUNDS))

# two closers and a fetching thread at once
def three(rounds):
    seen = set()
    for r in range(rounds):
        c = sqlite3.connect(":memory:", check_same_thread=False)
        rows(c)
        go = threading.Event()
        def closer(_):
            go.wait(30)
            try:
                seen.add("close " + repr(c.close()))
            except BaseException as e:
                seen.add("close " + err(e))
        def fetcher(_):
            cur = c.execute("select x from t")
            go.set()
            try:
                while cur.fetchone() is not None:
                    pass
                seen.add("fetch all")
            except BaseException as e:
                seen.add("fetch " + err(e))
        errors = run_threads("two closers", [closer, closer, fetcher], 60)
        if errors:
            seen.add(repr(errors))
    return sorted(seen)
t("two closers and a fetcher", lambda: three(ROUNDS))
t("end live", lambda: poll(lambda: live() == (0, 0)))
print("done")
'''

BACKUP = COMMON + '''
watchdog(600 if STRESS else 240)
hung = False   # before anything that can raise: the finally below reads it
d = tempfile.mkdtemp(prefix="pyjvm-t10-backup-")   # under the pytest's root (TMP, TEMP and TMPDIR point there)
t("temporary directory under root", lambda: os.path.dirname(d) == os.environ["TMPDIR"])
try:
    # ---- (e) two opposite backups between two connections from two threads ------------------------------------------
    R = 60 if STRESS else 15
    for kind in ("memory", "file"):
        p1 = ":memory:" if kind == "memory" else os.path.join(d, "o1.db")
        p2 = ":memory:" if kind == "memory" else os.path.join(d, "o2.db")
        c1 = sqlite3.connect(p1, check_same_thread=False)
        c2 = sqlite3.connect(p2, check_same_thread=False)
        c1.execute("create table a(x)")
        c1.executemany("insert into a values (?)", [(i,) for i in range(1000)])
        c1.commit()
        c2.execute("create table b(x)")
        c2.executemany("insert into b values (?)", [(i,) for i in range(2000)])
        c2.commit()
        def one_way(src, dst):
            def body(_):
                for r in range(R):
                    src.backup(dst, pages=1, sleep=0.001)
            return body
        t("opposite backups %s" % kind, lambda: run_threads("opposite backups", [one_way(c1, c2), one_way(c2, c1)], 300 if STRESS else 120))
        def content(c):
            names = [r[0] for r in c.execute("select name from sqlite_master order by name")]
            n = c.execute("select count(*) from %s" % names[0]).fetchone()[0] if len(names) == 1 else None
            return (names, n, c.execute("pragma integrity_check").fetchone()[0])
        t("opposite backups %s content" % kind, lambda: all(content(c) in ((["a"], 1000, "ok"), (["b"], 2000, "ok")) for c in (c1, c2)))
        c1.close()
        c2.close()

    # ---- a writer on another connection to the source file holds write transactions while backups run ------------
    src_path = os.path.join(d, "src.db")
    src = sqlite3.connect(src_path, check_same_thread=False, timeout=30)
    src.execute("create table t(x)")
    src.executemany("insert into t values (?)", [(i,) for i in range(2000)])
    src.commit()
    W = 200 if STRESS else 40
    wdone = threading.Event()
    def other_writer(_):
        w = sqlite3.connect(src_path, timeout=30, isolation_level=None)
        try:
            for i in range(W):
                w.execute("begin immediate")
                w.executemany("insert into t values (?)", [(i,)] * 20)
                time.sleep(0.002)
                w.execute("commit")
        finally:
            w.close()
            wdone.set()
    copies = []
    def copier(_):
        k = 0
        while not wdone.is_set() or k < 2:
            dst = sqlite3.connect(":memory:")
            try:
                src.backup(dst, pages=4, sleep=0.001)
                copies.append((dst.execute("pragma integrity_check").fetchone()[0], dst.execute("select count(*) from t").fetchone()[0]))
            finally:
                dst.close()
            k += 1
    t("backup beside another writer", lambda: run_threads("backup beside another writer", [other_writer, copier], 300 if STRESS else 120))
    final = 2000 + 20 * W
    t("backup beside another writer copies", lambda: (len(copies) >= 2, all(c[0] == "ok" and 2000 <= c[1] <= final and c[1] % 20 == 0 for c in copies),
                                                        copies[-1][1] == final))

    # ---- a writer thread on the source connection object itself --------------------------------------------------
    wdone.clear()
    def same_writer(_):
        try:
            for i in range(W):
                src.execute("insert into t values (?)", (i,))
                if i % 5 == 4:
                    src.commit()
        finally:
            src.commit()
            wdone.set()
    copies = []
    t("backup beside a writer on the source", lambda: run_threads("backup beside a writer on the source", [same_writer, copier], 300 if STRESS else 120))
    t("backup beside a writer on the source copies", lambda: (len(copies) >= 2, all(c[0] == "ok" for c in copies), copies[-1][1] == final + W))
    src.close()

    # ---- the accepted gap: a backup started from a row_factory while another thread holds a write (last: it hangs) --
    gsrc = sqlite3.connect(os.path.join(d, "gap.db"), check_same_thread=False)
    gsrc.execute("create table t(x)")
    gsrc.commit()
    gdst = sqlite3.connect(":memory:", check_same_thread=False)
    in_tx = threading.Event()
    in_factory = threading.Event()
    gap = {}
    def gap_writer():
        try:
            gsrc.execute("insert into t values (1)")
            in_tx.set()
            # commit only once the copier is inside the row_factory (holding the connection lock), so the gap is
            # always reached; a missed wait (60 s) commits anyway and the xfail then passes, which strict=True reports
            in_factory.wait(60)
            gsrc.commit()
            gap["commit"] = "ok"
        except BaseException as e:
            gap["commit"] = err(e)
    def gap_copier():
        try:
            in_tx.wait(10)
            cur = gsrc.cursor()
            cur.row_factory = lambda cur, row: (in_factory.set(), gsrc.backup(gdst, pages=1, sleep=0.01), row)[2]
            cur.execute("select 1").fetchone()
            gap["backup"] = "ok"
        except BaseException as e:
            gap["backup"] = err(e)
    gap_threads = [threading.Thread(target=gap_writer, daemon=True), threading.Thread(target=gap_copier, daemon=True)]
    for th in gap_threads:
        th.start()
    for th in gap_threads:
        th.join(10)
    hung = any(th.is_alive() for th in gap_threads)
    t("backup from a row_factory beside a writer", lambda: "hung" if hung else (gap.get("backup"), gap.get("commit")))
    if not hung:
        gsrc.close()
        gdst.close()
        t("end live", lambda: poll(lambda: live() == (0, 0)))
finally:
    if not hung:
        shutil.rmtree(d)
print("done")
sys.stdout.flush()
if hung:
    os._exit(0)   # the hung threads hold the connection locks; d lies under the pytest's root, removed with it
'''

LIFETIME = COMMON + '''
watchdog(840 if STRESS else 240)
t("start live", live)
warned = []
unraisable = []
sys.unraisablehook = lambda u: unraisable.append("%s %s" % (type(u.exc_value).__name__, u.exc_value))

# ---- (f), (g) objects dropped on many threads, some in reference cycles; the threads end -----------------------
T = 16 if STRESS else 8
C = 60 if STRESS else 15
dropped = []
def dropper(k):
    for i in range(C):
        con = sqlite3.connect(":memory:")
        con.execute("create table t(x)")
        con.execute("create table b(d)")
        con.executemany("insert into t values (?)", [(j,) for j in range(50)])
        con.execute("insert into b values (zeroblob(8))")
        cur = con.execute("select x from t")
        cur.fetchone()
        blob = con.blobopen("b", "d", 1)
        if i % 4 == 0:
            # close the connection, drop only the cursor and blob (no warning for those)
            cur2 = con.execute("select x from t")
            cur2.fetchone()
            con.close()
            continue
        if i % 3 == 0:
            ring = {"con": con, "cur": cur, "blob": blob}
            ring["self"] = ring
            ring = None
        if i % 5 == 0:
            con.execute("insert into t values (99)")   # an open transaction, rolled back late
        dropped.append(1)
        del con, cur, blob
with warnings.catch_warnings(record=True) as w:
    warnings.simplefilter("always")
    t("dropper errors", lambda: run_threads("dropper", [dropper] * T, 300 if STRESS else 120))
    t("dropped connections", lambda: len(dropped))
    t("dropped released", lambda: poll(lambda: live() == (0, 0) and len([x for x in w if issubclass(x.category, ResourceWarning)]) >= len(dropped)))
    resource = [str(x.message) for x in w if issubclass(x.category, ResourceWarning)]
    t("dropped warnings", lambda: (len(resource) == len(dropped), all(m.startswith("unclosed database in <sqlite3.Connection object at ") for m in resource)))
t("dropped unraisable", lambda: unraisable)

# (g) the creating thread is still alive and blocked when the connection becomes unreachable; it ends later
slot = {}
ready = threading.Event()
go = threading.Event()
def holder(_):
    slot["con"] = sqlite3.connect(":memory:")
    slot["con"].execute("create table t(x)")
    ready.set()
    go.wait(60)
with warnings.catch_warnings(record=True) as w:
    warnings.simplefilter("always")
    th = threading.Thread(target=holder, args=(0,), daemon=True)
    th.start()
    ready.wait(60)
    del slot["con"]
    gc.collect()
    go.set()
    th.join(60)
    t("creator blocked, then ended", lambda: (poll(lambda: live() == (0, 0)), len([x for x in w if issubclass(x.category, ResourceWarning)])))
t("creator blocked unraisable", lambda: unraisable)

# a check_same_thread=False connection dropped on a thread other than its creator while the creator still runs
with warnings.catch_warnings(record=True) as w:
    warnings.simplefilter("always")
    box = [sqlite3.connect(":memory:", check_same_thread=False)]
    def drop_elsewhere(_):
        box[0].execute("create table t(x)")
        box.pop()
        gc.collect()
    t("drop elsewhere errors", lambda: run_threads("drop elsewhere", [drop_elsewhere], 60))
    t("drop elsewhere released", lambda: (poll(lambda: live() == (0, 0)), len([x for x in w if issubclass(x.category, ResourceWarning)])))
t("drop elsewhere unraisable", lambda: unraisable)

# ---- Connection.__init__ while other threads use blobs and cursors of the old database ------------------------
d = tempfile.mkdtemp(prefix="pyjvm-t10-reinit-")
try:
    paths = [os.path.join(d, "r%d.db" % i) for i in range(4)]
    for p in paths:
        c = sqlite3.connect(p)
        c.execute("create table b(d)")
        c.execute("create table t(x)")
        c.executemany("insert into b values (zeroblob(16))", [()] * 8)
        c.executemany("insert into t values (?)", [(i,) for i in range(2000)])
        c.commit()
        c.close()
    con = sqlite3.connect(paths[0], check_same_thread=False)
    stop = threading.Event()
    seen = set()
    # one blob per blob thread opened before any re-init (it keeps the first database open as a zombie), plus one
    # reopened per round on whatever database the connection has then
    first = {k: con.blobopen("b", "d", k + 1) for k in range(3)}
    oks = {"blob": 0, "cursor": 0}
    oks_lock = threading.Lock()
    def progress(kind):
        with oks_lock:
            oks[kind] += 1
    leftover = []
    leftover_lock = threading.Lock()
    def close_leftover():
        with leftover_lock:
            for x in list(leftover):
                try:
                    x.close()
                    leftover.remove(x)
                except sqlite3.ProgrammingError:
                    pass
    def blob_user(k):
        mine = first[k]
        n = 0
        while not stop.is_set():
            data = bytes([k + 1]) * 8
            try:
                close_leftover()
                mine.seek(0)
                mine.write(data)
                mine.seek(0)
                if mine.read(8) != data:
                    seen.add("blob data differs")
                b = con.blobopen("b", "d", k + 5)
                try:
                    b.write(data)
                finally:
                    try:
                        b.close()
                    except sqlite3.ProgrammingError:
                        # close() checks the connection, so inside the re-init window it raises and the blob stays
                        # open on the old handle with its write transaction (RESERVED) until something closes it; here
                        # only the GC would, so keep it and close it once the window is over.
                        with leftover_lock:
                            leftover.append(b)
                        raise
                seen.add("blob ok")
                progress("blob")
            except sqlite3.ProgrammingError as e:
                seen.add("blob " + err(e))
            except sqlite3.OperationalError as e:
                # a round's blob left on a zombie handle can briefly hold a read transaction on the file the new
                # handle writes (SQLite returns BUSY at once on that upgrade deadlock); allowed
                if str(e) != "database is locked":
                    raise
                seen.add("blob busy")
            n += 1
    def cursor_user(k):
        while not stop.is_set():
            try:
                cur = con.execute("select x from t where x < 300")
                n = 0
                while cur.fetchone() is not None:
                    n += 1
                seen.add("cursor ok" if n == 300 else "cursor short %d" % n)
                progress("cursor")
            except sqlite3.ProgrammingError as e:
                seen.add("cursor " + err(e))
    REINITS = 200 if STRESS else 25
    def reinit(_):
        rnd = random.Random(7)
        for r in range(REINITS):
            # paced on progress (bound 2 s): a blob round and a cursor scan completed since the last re-init, so the
            # users are not starved on a slow machine; then a random 0-3 ms so re-init lands inside their operations
            last = dict(oks)
            end = time.monotonic() + 2
            while time.monotonic() < end and not (oks["blob"] > last["blob"] and oks["cursor"] > last["cursor"]):
                time.sleep(0.001)
            time.sleep(rnd.random() * 0.003)
            # never back to paths[0]: the first blobs keep a read transaction open there on the zombie handle, so a
            # write through the new handle would wait for them (SQLITE_BUSY)
            con.__init__(paths[1 + r % 3], check_same_thread=False)
        stop.set()
    t("reinit errors", lambda: run_threads("reinit", [blob_user, blob_user, blob_user, cursor_user, cursor_user, reinit], 500 if STRESS else 120))
    close_leftover()
    t("reinit outcomes", lambda: sorted(seen))
    t("reinit leftover blobs", lambda: len(leftover))
    # the first blobs still hold the first database open (a zombie); their writes reach the first file
    t("reinit first blobs", lambda: [first[k].read(8) if first[k].seek(0) is None else None for k in sorted(first)])
    for k in sorted(first):
        first[k].close()
    con.close()
    t("reinit released", lambda: poll(lambda: live() == (0, 0)))
    check = sqlite3.connect(paths[0])
    t("reinit first file", lambda: [check.execute("select substr(d, 1, 8) from b where rowid = ?", (k + 1,)).fetchone()[0] for k in range(3)])
    check.close()
    # documented difference (T4, T8): a cursor of the old database after re-init; CPython returns the remaining rows
    old = sqlite3.connect(":memory:")
    cur = old.execute("select 1 union all select 2 union all select 3")
    cur.fetchone()
    old.__init__(":memory:")
    t("old cursor after reinit", cur.fetchall)
    old.close()
finally:
    try:
        shutil.rmtree(d)   # on Windows a leaked zombie handle keeps its file open and this fails
        t("reinit files removed", lambda: True)
    except BaseException as e:
        t("reinit files removed", lambda: err(e))
        shutil.rmtree(d, ignore_errors=True)
t("end unraisable", lambda: unraisable)
t("end live", lambda: poll(lambda: live() == (0, 0)))
print("done")
'''

WORKERS = COMMON + '''
watchdog(900 if STRESS else 300)
N = 100000 if STRESS else 20000
d = tempfile.mkdtemp(prefix="pyjvm-t10-workers-")
try:
    def make_db(k):
        c = sqlite3.connect(os.path.join(d, "w%d.db" % k), check_same_thread=False)
        c.execute("pragma threads=4")
        c.execute("pragma cache_size=-256")
        c.execute("create table t(x text)")
        c.execute("with recursive c(i) as (select 1 union all select i+1 from c where i<%d) insert into t select hex(randomblob(16)) from c" % N)
        c.commit()
        return c
    cons = [make_db(k) for k in range(4)]
    expected = [sorted(r[0] for r in c.execute("select x from t")) for c in cons]
    lock = threading.Lock()
    shared = {"calls": 0, "foreign": 0}
    steppers = set()
    def counting(a, b):
        with lock:
            shared["calls"] += 1
            if threading.get_ident() not in steppers:
                shared["foreign"] += 1
        return (a > b) - (a < b)
    for c in cons:
        c.create_collation("py", counting)
    results = {}
    def sorter(k):
        with lock:
            steppers.add(threading.get_ident())
        results[k] = [r[0] for r in cons[k].execute("select x from t order by x collate py").fetchall()] == expected[k]
    # ---- (i) four Python threads, each sorting on its own connection with SQLite worker threads ----------------------
    t("parallel sort errors", lambda: run_threads("parallel sort", [sorter] * 4, 600 if STRESS else 200))
    t("parallel sort correct", lambda: [results.get(k) for k in range(4)])
    t("parallel sort calls counted", lambda: shared["calls"] > 4 * N)
    t("parallel sort worker calls", lambda: shared["foreign"] > 0)

    # a collation that raises once, at a random early call: each execute raises exactly once; usable afterwards
    raised = {}
    def once(k):
        rnd = random.Random(k)
        at = rnd.randint(1, 2000)
        n = [0]
        def coll(a, b):
            with lock:
                n[0] += 1
                hit = n[0] == at
            if hit:
                raise ValueError("raised at call %d" % at)
            return (a > b) - (a < b)
        cons[k].create_collation("py", coll)
        count = 0
        try:
            cons[k].execute("select x from t order by x collate py").fetchall()
        except ValueError as e:
            count += 1
            raised[k] = str(e) == "raised at call %d" % at
        raised["n%d" % k] = count
        raised["after%d" % k] = (cons[k].execute("select count(*) from t").fetchone()[0], len(cons[k].execute("select x from t order by x").fetchall()))
    t("raise once errors", lambda: run_threads("raise once", [once] * 4, 600 if STRESS else 200))
    t("raise once counts", lambda: [raised.get("n%d" % k) for k in range(4)])
    t("raise once texts", lambda: [raised.get(k) for k in range(4)])
    t("raise once usable", lambda: [raised.get("after%d" % k) == (N, N) for k in range(4)])
    t("raise once pending", lambda: _sqlite3._pyjvm_callbacks()[2])

    # ---- (j) close() from another thread while SQLite worker threads are inside the collation ------------------------
    def close_inside(k):
        c = cons[k]
        inside = threading.Event()
        state = {}
        def slow(a, b):
            if threading.get_ident() != state.get("stepper") and not inside.is_set():
                inside.set()
                time.sleep(0.05)
            return (a > b) - (a < b)
        c.create_collation("py", slow)
        out = []
        def body(_):
            state["stepper"] = threading.get_ident()
            try:
                out.append(len(c.execute("select x from t order by x collate py").fetchall()))
            except BaseException as e:
                out.append(err(e))
        w = threading.Thread(target=body, args=(0,), daemon=True)
        w.start()
        if not inside.wait(60):
            w.join(120)
            return "not exercised"
        try:
            closed = repr(c.close())
        except BaseException as e:
            closed = err(e)
        w.join(120)
        if w.is_alive():
            print("HUNG: close inside collation")
            os._exit(3)
        return (closed, out[0] if out[0] == N or out[0] == CLOSED else "unexpected " + str(out[0]))
    t("close inside collation", lambda: close_inside(0))

    # interrupt() during a worker-thread sort
    def interrupt_sort(k):
        c = cons[k]
        c.create_collation("py", lambda a, b: (a > b) - (a < b))
        started = threading.Event()
        out = []
        def body(_):
            started.set()
            try:
                out.append(len(c.execute("select x from t order by x collate py").fetchall()))
            except BaseException as e:
                out.append(err(e))
        w = threading.Thread(target=body, args=(0,), daemon=True)
        w.start()
        started.wait(30)
        end = time.monotonic() + 120
        while w.is_alive() and time.monotonic() < end:
            c.interrupt()
            w.join(0.005)
        if w.is_alive():
            print("HUNG: interrupt sort")
            os._exit(3)
        return (out[0], c.execute("select count(*) from t").fetchone()[0] == N)
    t("interrupt worker sort", lambda: interrupt_sort(1))
    for c in cons[1:]:
        c.close()
    t("end pending", lambda: _sqlite3._pyjvm_callbacks()[2])
    t("end live", lambda: poll(lambda: live() == (0, 0)))
finally:
    shutil.rmtree(d, ignore_errors=True)
print("done")
'''

PROGRAMS = {"shared": SHARED, "backup": BACKUP, "lifetime": LIFETIME, "workers": WORKERS}
LIMITS = {"shared": 300, "backup": 300, "lifetime": 300, "workers": 360}


@pytest.fixture(scope="module")
def jvm():
    with tempfile.TemporaryDirectory(prefix="pyjvm-sqlite3-threads-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        if not (runtime / NATIVE).is_file():
            pytest.skip("no vendored SQLite build (tools/vendor_sqlite.py)")
        cache = {}

        def run(name: str):
            if name in cache:
                return cache[name]
            out = root / name
            src = root / (name + ".py")
            src.write_text(PROGRAMS[name], encoding="utf-8")
            compile_file(src, out, "ConformanceMain")
            shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
            env = os.environ.copy()
            for key in ("PYJVM_SQLITE3", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS"):
                env.pop(key, None)
            env["PYJVM_SQLITE3_REQUIRE"] = "vendored"
            env["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
            env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
            env["PYTHONIOENCODING"] = "utf-8"
            for key in ("TMP", "TEMP", "TMPDIR"):   # every temporary file of the program stays under root
                env[key] = str(root)
            cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
                   "-Dpyjvm.sqlite3.test.hooks=1", "-XX:ErrorFile=" + str(root / ("hs_err_" + name + "_%p.log")),
                   "-cp", str(out) + os.pathsep + str(selfhosted), "ConformanceMain"]
            limit = LIMITS[name] * (3 if STRESS else 1)
            r = subprocess.run(cmd, cwd=root, capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=limit)
            crashes = sorted(p.name for p in root.iterdir() if p.name.startswith(("hs_err", "replay_pid")))
            assert not crashes, crashes
            assert r.returncode == 0, r.stdout + r.stderr
            assert r.stdout.splitlines()[-1] == "done", r.stdout + r.stderr
            cache[name] = dict(line.split(": ", 1) for line in r.stdout.splitlines() if ": " in line)
            return cache[name]

        yield run


@pytest.fixture(scope="module")
def shared(jvm):
    return jvm("shared")


@pytest.fixture(scope="module")
def backup(jvm):
    return jvm("backup")


@pytest.fixture(scope="module")
def lifetime(jvm):
    return jvm("lifetime")


@pytest.fixture(scope="module")
def workers(jvm):
    return jvm("workers")


# ---- shared connection, registries, interrupt, close races ---------------------------------------------------------

def test_shared_connection_eight_threads(shared):
    assert shared["start live"] == "-> (0, 0)"
    assert shared["shared errors"] == "-> []"
    assert shared["shared counts"] == "-> True"
    assert shared["shared total"] == "-> True"
    assert shared["shared integrity"] == "-> ('ok',)"


def test_registry_races(shared):
    assert shared["registry errors"] == "-> []"
    assert shared["registry registrar ended"] == "-> True"


def test_interrupt_ends_long_select(shared):
    assert shared["interrupt long select"] == "-> ['OperationalError interrupted']"
    assert shared["interrupt usable after"] == "-> (1,)"


def test_interrupt_stress(shared):
    assert shared["interrupt stress errors"] == "-> []"
    assert shared["interrupt stress totals"] == "-> (True, [])"
    assert shared["interrupt stress usable"] == "-> (300,)"
    if shared["interrupt stress exercised"] != "-> True":
        pytest.skip("not exercised: no query was interrupted")


def test_interrupt_close_race(shared):
    row = shared["interrupt close race"]
    allowed = {"None", CLOSED}
    assert row.startswith("-> ["), row
    assert set(eval(row[3:])) <= allowed, row


@pytest.mark.parametrize("label, finished", [
    ("close during execute", "(300000,)"),
    ("close during fetch loop", "'all 20000'"),
    ("close during executemany", "'all'"),
    ("close during executescript", "'all'"),
])
def test_close_while_another_thread_executes(shared, label, finished):
    row = shared[label]
    assert row.startswith("-> ["), row
    for closed, outcome in eval(row[3:]):
        assert closed == "None", row   # close() from main never fails, and a second close() adds no entry unless it raises
        assert outcome in (finished, CLOSED), row


def test_two_closers_and_a_fetcher(shared):
    row = shared["two closers and a fetcher"]
    assert set(eval(row[3:])) <= {"close None", "fetch all", "fetch " + CLOSED}, row
    assert shared["end live"] == "-> True"


# ---- backup ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("kind", ["memory", "file"])
def test_opposite_backups(backup, kind):
    assert backup["temporary directory under root"] == "-> True"
    assert backup["opposite backups " + kind] == "-> []"
    assert backup["opposite backups %s content" % kind] == "-> True"


def test_backup_beside_another_writer(backup):
    assert backup["backup beside another writer"] == "-> []"
    assert backup["backup beside another writer copies"] == "-> (True, True, True)"


def test_backup_beside_a_writer_on_the_source(backup):
    assert backup["backup beside a writer on the source"] == "-> []"
    assert backup["backup beside a writer on the source copies"] == "-> (True, True, True)"


@pytest.mark.xfail(reason="accepted gap (ticket 9): backup() started from a row_factory keeps the connection lock through its "
                          "BUSY sleep, so a writer thread on the source cannot commit (the writer waits until the copier is "
                          "inside the row_factory, so the hang is certain)", strict=True)
def test_backup_from_row_factory_beside_writer(backup):
    assert backup["backup from a row_factory beside a writer"] == "-> ('ok', 'ok')"


# ---- lifetime ------------------------------------------------------------------------------------------------------

def test_dropped_on_many_threads(lifetime):
    assert lifetime["start live"] == "-> (0, 0)"
    assert lifetime["dropper errors"] == "-> []"
    assert lifetime["dropped released"] == "-> True"
    assert lifetime["dropped warnings"] == "-> (True, True)"
    assert lifetime["dropped unraisable"] == "-> []"


def test_finalized_after_the_creating_thread(lifetime):
    assert lifetime["creator blocked, then ended"] == "-> (True, 1)"
    assert lifetime["creator blocked unraisable"] == "-> []"
    assert lifetime["drop elsewhere errors"] == "-> []"
    assert lifetime["drop elsewhere released"] == "-> (True, 1)"
    assert lifetime["drop elsewhere unraisable"] == "-> []"


def test_reinit_with_blobs_and_cursors_in_other_threads(lifetime):
    assert lifetime["reinit errors"] == "-> []"
    seen = set(eval(lifetime["reinit outcomes"][3:]))
    assert "blob ok" in seen and "cursor ok" in seen, seen
    # Exactly two ProgrammingError texts, for the re-init race window: a thread that reads the connection's state just as
    # __init__ replaces it gets "Base Connection.__init__ not called." (the connection has no state then) or, when it
    # read the old state before the close and checks it after (Sqlite3Blob checkConnection / blobopen and the other
    # conn-then-lock entry points), "Cannot operate on a closed database." (known message difference, race window only).
    # A cursor also gets the closed text for the documented re-init difference (its statement is finalized).
    race = {"ProgrammingError Base Connection.__init__ not called.", CLOSED}
    assert seen <= {"blob ok", "blob busy", "cursor ok"} | {who + " " + m for who in ("blob", "cursor") for m in race}, seen
    assert lifetime["reinit first blobs"] == "-> [b'\\x01\\x01\\x01\\x01\\x01\\x01\\x01\\x01', b'\\x02\\x02\\x02\\x02\\x02\\x02\\x02\\x02', " \
        "b'\\x03\\x03\\x03\\x03\\x03\\x03\\x03\\x03']"
    assert lifetime["reinit leftover blobs"] == "-> 0"
    assert lifetime["reinit released"] == "-> True"
    assert lifetime["reinit first file"] == lifetime["reinit first blobs"]
    assert lifetime["reinit files removed"] == "-> True"
    assert lifetime["end unraisable"] == "-> []"
    assert lifetime["end live"] == "-> True"


@pytest.mark.xfail(reason="documented difference (tickets 4, 8): close_v2 finalizes the old database's statements at re-init; "
                          "CPython 3.13-3.15 keep fetching from the zombie handle", strict=True)
def test_old_cursor_after_reinit(lifetime):
    assert lifetime["old cursor after reinit"] == "-> [(2,), (3,)]"


# ---- SQLite worker threads ---------------------------------------------------------------------------------------

def test_parallel_worker_thread_sorts(workers):
    assert workers["parallel sort errors"] == "-> []"
    assert workers["parallel sort correct"] == "-> [True, True, True, True]"
    assert workers["parallel sort calls counted"] == "-> True"
    if workers["parallel sort worker calls"] != "-> True":
        pytest.skip("not exercised: no collation call arrived on a SQLite worker thread")


def test_collation_raising_once_per_connection(workers):
    assert workers["raise once errors"] == "-> []"
    assert workers["raise once counts"] == "-> [1, 1, 1, 1]"
    assert workers["raise once texts"] == "-> [True, True, True, True]"
    assert workers["raise once usable"] == "-> [True, True, True, True]"
    assert workers["raise once pending"] == "-> 0"


def test_close_while_workers_inside_collation(workers):
    row = workers["close inside collation"]
    if row == "-> 'not exercised'":
        pytest.skip("not exercised: no worker thread entered the collation")
    assert row in ("-> ('None', %d)" % (100000 if STRESS else 20000), "-> ('None', %r)" % CLOSED), row


def test_interrupt_worker_thread_sort(workers):
    assert workers["interrupt worker sort"] in ("-> ('OperationalError interrupted', True)",
                                                "-> (%d, True)" % (100000 if STRESS else 20000)), workers["interrupt worker sort"]
    assert workers["end pending"] == "-> 0"
    assert workers["end live"] == "-> True"
