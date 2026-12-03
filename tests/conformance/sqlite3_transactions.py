# SPDX-License-Identifier: GPL-3.0-or-later
# sqlite3 transactions (N6 ticket 5, plan 3.5): the implicit BEGIN of legacy mode, isolation_level, the three autocommit
# modes with executescript, commit / rollback / with-blocks, in_transaction and total_changes, rollback visibility between
# two connections on one temporary file (timeout=0), argument, closed, uninitialised and thread rows. SQLite's own wording
# is not printed (errors from SQLite show class, extended code and name).
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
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
            out = "!! %s no code: %s" % (type(e).__name__, re.sub(r"\d+", "N", str(e)))
        if e.__context__ is not None and not isinstance(e.__context__, KeyError):
            c = e.__context__
            out += " ctx=%s %s" % (type(c).__name__, getattr(c, "sqlite_errorname", "no code"))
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


# ---- legacy mode on :memory: (probe section E) ----------------------------------------------------------------------------
ct = sqlite3.connect(":memory:")
t("legacy begin", lambda: (ct.execute("create table t(a)") and None, ct.in_transaction, ct.execute("insert into t values (1)") and None,
                           ct.in_transaction, ct.commit(), ct.in_transaction))
t("legacy select no begin", lambda: (ct.execute("select 1") and None, ct.in_transaction))
t("legacy update/delete/replace/other", lambda: [(ct.execute(s) and None, ct.in_transaction, ct.rollback())[1] for s in (
    "update t set a=a", "delete from t where 0", "replace into t values (5)", "  /* c */ insert into t values (6)",
    "with x as (select 1) insert into t select * from x", "create table z1(a)", "pragma user_version=1", "-- c\nINSERT into t values (7)")])
t("legacy executescript commits", lambda: (ct.execute("insert into t values (2)") and None, ct.in_transaction,
                                           ct.executescript("select 1") and None, ct.in_transaction))
t("legacy executescript no tx", lambda: (ct.executescript("select 1") and None, ct.in_transaction))
t("legacy executemany begins", lambda: (ct.executemany("insert into t values (?)", [(10,), (11,)]) and None, ct.in_transaction, ct.rollback()))
t("legacy executemany empty", lambda: (ct.executemany("insert into t values (?)", []) and None, ct.in_transaction))
t("legacy failed insert", lambda: ct.execute("insert into nope values (1)"))
t("legacy after failed insert", lambda: (ct.in_transaction, ct.rollback(), ct.in_transaction))
t("isolation set", lambda: [(setattr(ct, "isolation_level", v), ct.isolation_level)[1] for v in ("", "DEFERRED", "immediate", "Exclusive", None)])
t("isolation None commits", lambda: (setattr(ct, "isolation_level", ""), ct.execute("insert into t values (3)") and None, ct.in_transaction,
                                     setattr(ct, "isolation_level", None), ct.in_transaction))
t("isolation bad", lambda: setattr(ct, "isolation_level", "x"))
t("isolation int", lambda: setattr(ct, "isolation_level", 1))
t("isolation bytes", lambda: setattr(ct, "isolation_level", b""))
t("isolation space", lambda: setattr(ct, "isolation_level", "immediate "))
t("isolation nul", lambda: setattr(ct, "isolation_level", "A\0"))
t("isolation surrogate", lambda: setattr(ct, "isolation_level", "\ud800"))
t("isolation None no begin", lambda: (ct.execute("insert into t values (4)") and None, ct.in_transaction))
ct.isolation_level = ""
t("del isolation_level", lambda: delattr(ct, "isolation_level"))
t("del autocommit", lambda: delattr(ct, "autocommit"))
t("set in_transaction", lambda: setattr(ct, "in_transaction", 1))
t("set total_changes", lambda: setattr(ct, "total_changes", 1))
t("del in_transaction", lambda: delattr(ct, "in_transaction"))
t("del total_changes", lambda: delattr(ct, "total_changes"))
t("with commit", lambda: (ct.__enter__() is ct, ct.execute("insert into t values (5)") and None, ct.__exit__(None, None, None), ct.in_transaction))
t("with rollback", lambda: (ct.execute("insert into t values (6)") and None, ct.__exit__(ValueError, ValueError(), None), ct.in_transaction,
                            ct.execute("select count(*) from t where a=6").fetchone()))
t("exit partial None", lambda: (ct.execute("insert into t values (66)") and None, ct.__exit__(None, 2, None), ct.in_transaction,
                                ct.execute("select count(*) from t where a=66").fetchone()))
t("with statement", lambda: [ct.execute("insert into t values (70)"), None][1])


def with_block(fail):
    try:
        with ct as c:
            c.execute("insert into t values (71)")
            if fail:
                raise KeyError("boom")
    except KeyError:
        pass
    return ct.execute("select count(*) from t where a=71").fetchone()[0], ct.in_transaction


t("with block ok", lambda: with_block(False))
t("with block raises", lambda: with_block(True))
t("with does not close", lambda: (ct.execute("select 1").fetchone(), ct.in_transaction))
t("commit no tx", lambda: (ct.commit(), ct.rollback()))
t("total_changes", lambda: ct.total_changes)
t("total_changes grows", lambda: (ct.execute("update t set a=a where a=71") and None, ct.total_changes))
t("total_changes after rollback", lambda: (ct.execute("update t set a=a where a=71") and None, ct.rollback(), ct.total_changes))
t("total_changes executemany", lambda: (ct.executemany("insert into t values (?)", [(90,), (91,), (92,)]) and None, ct.commit(), ct.total_changes))
t("total_changes select/ddl", lambda: (ct.execute("select * from t") and None, ct.execute("create table z2(a)") and None, ct.total_changes))
ct.close()

# ---- autocommit modes on :memory: -----------------------------------------------------------------------------------------
am = sqlite3.connect(":memory:")
am.execute("create table t(a)")
am.commit()
t("autocommit get/set", lambda: [(setattr(am, "autocommit", v), am.autocommit, am.in_transaction)[1:] for v in (
    True, False, True, sqlite3.LEGACY_TRANSACTION_CONTROL, False)])
t("autocommit False commit", lambda: (am.commit(), am.in_transaction, am.rollback(), am.in_transaction))
t("autocommit False executescript", lambda: (am.executescript("insert into t values (7)") and None, am.in_transaction))
t("autocommit False exit", lambda: (am.__exit__(None, None, None), am.in_transaction))
t("autocommit False exit raises", lambda: (am.__exit__(ValueError, ValueError(), None), am.in_transaction))
t("autocommit False execute", lambda: (am.execute("insert into t values (8)") and None, am.in_transaction, am.execute("select count(*) from t").fetchone()))
t("autocommit False isolation None", lambda: (setattr(am, "isolation_level", None), am.isolation_level, am.in_transaction))
t("autocommit False isolation set", lambda: (setattr(am, "isolation_level", "EXCLUSIVE"), am.isolation_level, am.in_transaction))
t("autocommit None", lambda: setattr(am, "autocommit", None))
t("autocommit 0", lambda: setattr(am, "autocommit", 0))
t("autocommit 2", lambda: setattr(am, "autocommit", 2))
t("autocommit str", lambda: setattr(am, "autocommit", "x"))
t("autocommit 1", lambda: setattr(am, "autocommit", 1))
t("autocommit -1", lambda: (setattr(am, "autocommit", -1), am.autocommit, type(am.autocommit).__name__))
t("autocommit True commit", lambda: (setattr(am, "autocommit", True), am.commit(), am.rollback(), am.execute("insert into t values (9)") and None, am.in_transaction))
t("autocommit True explicit begin", lambda: (am.execute("begin") and None, am.in_transaction, am.__exit__(None, None, None), am.in_transaction,
                                             am.execute("rollback") and None))
t("autocommit True explicit rollback", lambda: (am.execute("begin") and None, am.in_transaction, am.rollback(), am.in_transaction,
                                                am.execute("rollback") and None, am.in_transaction))
t("autocommit True executescript", lambda: (am.executescript("begin; insert into t values (12);") and None, am.in_transaction, am.rollback(),
                                            am.in_transaction))
t("autocommit True ->False ->True", lambda: [(setattr(am, "autocommit", v), am.in_transaction)[1] for v in (False, True)])
am.close()
t("connect autocommit=False", lambda: (c := sqlite3.connect(":memory:", autocommit=False), (c.in_transaction, c.autocommit), c.close())[1])
t("connect autocommit=True", lambda: (c := sqlite3.connect(":memory:", autocommit=True), (c.in_transaction, c.autocommit), c.close())[1])
t("connect default", lambda: (c := sqlite3.connect(":memory:"), (c.in_transaction, c.autocommit, c.isolation_level, c.total_changes), c.close())[1])
t("connect isolation_level=None", lambda: (c := sqlite3.connect(":memory:", isolation_level=None), (c.isolation_level, c.in_transaction), c.close())[1])
t("connect isolation_level=EXCLUSIVE", lambda: (c := sqlite3.connect(":memory:", isolation_level="exclusive"), c.isolation_level, c.close())[1])
t("connect isolation_level bad", sqlite3.connect, ":memory:", isolation_level="X")
t("connect autocommit bad", sqlite3.connect, ":memory:", autocommit=2)

# ---- two connections on one temporary file, timeout=0 ----------------------------------------------------------------------
d = tempfile.mkdtemp()
path = os.path.join(d, "txn.db")
opened = []


def conn(**kw):
    kw.setdefault("timeout", 0)
    c = sqlite3.connect(path, **kw)
    opened.append(c)
    return c


def count(c):
    cur = c.execute("select count(*) from t")
    try:
        return cur.fetchone()[0]
    finally:
        cur.close()


try:
    a = conn()
    b = conn()
    a.execute("create table t(a)")
    a.commit()
    t("file: write invisible before commit", lambda: (a.execute("insert into t values (1)") and None, a.in_transaction, count(b)))
    t("file: visible after commit", lambda: (a.commit(), a.in_transaction, count(b)))
    t("file: rollback discards", lambda: (a.execute("insert into t values (2)") and None, count(a), a.rollback(), count(a), count(b)))
    t("file: second writer is busy", lambda: (a.execute("insert into t values (3)") and None, b.execute("insert into t values (4)")))
    t("file: busy writer is in a transaction", lambda: (b.in_transaction, b.rollback(), b.in_transaction))
    t("file: first writer commits", lambda: (a.commit(), count(b)))
    t("file: with-block rollback", lambda: (a.__enter__() is a, a.execute("insert into t values (5)") and None,
                                            a.__exit__(KeyError, KeyError(), None), count(a), count(b)))
    # commit blocked by another connection's active read: the error surfaces, with stays consistent
    def hold_read():
        cur = b.execute("select a from t")
        cur.fetchone()
        return cur

    def blocked_with():
        with a:
            a.execute("insert into t values (6)")

    reader = hold_read()
    t("file: with commit blocked", blocked_with)
    t("file: after blocked with", lambda: (a.in_transaction, count(a)))
    reader.close()
    reader = hold_read()
    t("file: legacy commit blocked", lambda: (a.execute("insert into t values (7)") and None, a.commit()))
    t("file: still in transaction", lambda: (a.in_transaction,))
    reader.close()
    t("file: commit after release", lambda: (a.commit(), a.in_transaction, count(b)))
    reader = hold_read()
    t("file: executescript commit blocked", lambda: (a.execute("insert into t values (8)") and None, a.executescript("select 1")))
    t("file: executescript stays in tx", lambda: (a.in_transaction,))
    reader.close()
    t("file: executescript commits", lambda: (a.executescript("select 1") and None, a.in_transaction, count(b)))
    a.rollback()
    b.rollback()

    # the implicit BEGIN fails: the error surfaces and the statement does not run
    hold = conn(isolation_level=None)
    hold.execute("begin immediate")
    imm = conn(isolation_level="IMMEDIATE")
    before = count(imm)
    t("file: implicit BEGIN IMMEDIATE busy", lambda: imm.execute("insert into t values (100)"))
    t("file: statement did not run", lambda: (imm.in_transaction, count(imm) == before))
    dfr = conn(isolation_level="DEFERRED")
    t("file: DEFERRED begins, write busy", lambda: dfr.execute("insert into t values (101)"))
    t("file: DEFERRED left a transaction", lambda: (dfr.in_transaction, dfr.rollback(), dfr.in_transaction))
    t("file: executemany BEGIN busy", lambda: (imm.executemany("insert into t values (?)", [(102,), (103,)]), imm.in_transaction))
    hold.execute("rollback")
    t("file: IMMEDIATE works after release", lambda: (imm.execute("insert into t values (100)") and None, imm.in_transaction, imm.commit(), count(b)))
    # EXCLUSIVE blocks readers, DEFERRED does not
    ex = conn(isolation_level="EXCLUSIVE")
    t("file: EXCLUSIVE locks readers out", lambda: (ex.execute("insert into t values (110)") and None, count(b)))
    ex.rollback()
    df2 = conn(isolation_level="DEFERRED")
    t("file: DEFERRED lets readers in", lambda: (df2.execute("insert into t values (111)") and None, count(b) >= 0))
    df2.rollback()

    # autocommit=False on a file: commit and rollback re-open, close rolls back, executescript does not commit
    f = conn(autocommit=False)
    t("file ac=False: in tx at connect", lambda: (f.in_transaction, f.autocommit))
    t("file ac=False: insert invisible", lambda: (f.execute("insert into t values (200)") and None, count(b) < count(f)))
    t("file ac=False: commit re-opens", lambda: (f.commit(), f.in_transaction, count(b) == count(f)))
    t("file ac=False: rollback re-opens", lambda: (f.execute("insert into t values (201)") and None, f.rollback(), f.in_transaction, count(b) == count(f)))
    t("file ac=False: executescript no commit", lambda: (f.executescript("insert into t values (202)") and None, f.in_transaction, count(b) < count(f)))
    n_before = count(b)
    t("file ac=False: close rolls back", lambda: (f.close(), count(b) == n_before, f.close()))
    g = conn(autocommit=False)
    t("file ac=False: with commits", lambda: (g.__enter__() is g, g.execute("insert into t values (203)") and None, g.__exit__(None, None, None),
                                              g.in_transaction, count(b) == count(g)))
    t("file ac=False: with rolls back", lambda: (g.execute("insert into t values (204)") and None, g.__exit__(KeyError, KeyError(), None),
                                                 g.in_transaction, count(b) == count(g)))
    g.close()
    # autocommit=True on a file
    h = conn(autocommit=True)
    t("file ac=True: no implicit tx", lambda: (h.execute("insert into t values (300)") and None, h.in_transaction, count(b) == count(h)))
    t("file ac=True: explicit tx and with", lambda: (h.execute("begin") and None, h.execute("insert into t values (301)") and None, h.in_transaction,
                                                    count(b) < count(h), h.__exit__(None, None, None), h.in_transaction, count(b) == count(h)))
    t("file ac=True: switch to False opens", lambda: (setattr(h, "autocommit", False), h.in_transaction, setattr(h, "autocommit", True), h.in_transaction))
    t("file ac=True: switch to False keeps explicit tx open", lambda: (h.execute("begin") and None, h.execute("insert into t values (302)") and None,
                                                           setattr(h, "autocommit", False), h.in_transaction, count(b) == count(h)))
    h.rollback()
    t("file ac=False->-1 keeps tx", lambda: (setattr(h, "autocommit", sqlite3.LEGACY_TRANSACTION_CONTROL), h.in_transaction))
    h.rollback()
finally:
    for c in opened:
        try:
            c.close()
        except sqlite3.Error:
            pass
    shutil.rmtree(d)

# ---- argument errors ------------------------------------------------------------------------------------------------------
x = sqlite3.connect(":memory:")
t("commit(1)", lambda: x.commit(1))
t("commit(k=1)", lambda: x.commit(k=1))
t("rollback(1)", lambda: x.rollback(1))
t("rollback(k=1)", lambda: x.rollback(k=1))
t("__enter__(1)", lambda: x.__enter__(1))
t("__enter__(k=1)", lambda: x.__enter__(k=1))
t("__exit__()", lambda: x.__exit__())
t("__exit__(1)", lambda: x.__exit__(1))
t("__exit__(1,2,3,4)", lambda: x.__exit__(1, 2, 3, 4))
t("__exit__(k=1)", lambda: x.__exit__(None, None, None, k=1))
t("__exit__ keywords", lambda: x.__exit__(type=None, value=None, traceback=None))
t("__exit__(1,2,3)", lambda: x.__exit__(1, 2, 3))
t("__exit__(ValueError,None,None)", lambda: x.__exit__(ValueError, None, None))
t("__exit__(None,None,3)", lambda: x.__exit__(None, None, 3))
x.close()

# ---- closed connection ---------------------------------------------------------------------------------------------------
t("closed commit", x.commit)
t("closed rollback", x.rollback)
t("closed enter", x.__enter__)
t("closed exit", lambda: x.__exit__(None, None, None))
t("closed exit raising", lambda: x.__exit__(ValueError, ValueError(), None))
t("closed isolation_level get", lambda: x.isolation_level)
t("closed autocommit get", lambda: x.autocommit)
t("closed in_transaction", lambda: x.in_transaction)
t("closed total_changes", lambda: x.total_changes)
t("closed set isolation None", lambda: setattr(x, "isolation_level", None))
t("closed set isolation 'DEFERRED'", lambda: setattr(x, "isolation_level", "DEFERRED"))
t("closed set isolation bad", lambda: setattr(x, "isolation_level", "zzz"))
t("closed set autocommit", lambda: setattr(x, "autocommit", True))
t("closed set autocommit bad", lambda: setattr(x, "autocommit", 7))
t("closed close", x.close)


# ---- uninitialised connection ----------------------------------------------------------------------------------------------
class NoInit(sqlite3.Connection):
    def __init__(self):
        pass


n = NoInit()
for name in ("commit", "rollback", "__enter__"):
    t("noinit " + name, getattr(n, name))
t("noinit __exit__", lambda: n.__exit__(None, None, None))
for name in ("isolation_level", "autocommit", "in_transaction", "total_changes"):
    t("noinit get " + name, lambda: getattr(n, name))
    t("noinit set " + name, lambda: setattr(n, name, None))
t("noinit set isolation_level valid string", lambda: setattr(n, "isolation_level", "DEFERRED"))
t("noinit set isolation_level invalid string", lambda: setattr(n, "isolation_level", "zzz"))
t("noinit set isolation_level int", lambda: setattr(n, "isolation_level", 1))
t("noinit del isolation_level",lambda: delattr(n, "isolation_level"))
t("noinit del autocommit", lambda: delattr(n, "autocommit"))

# ---- other thread (check_same_thread=True) -----------------------------------------------------------------------------------
tc = sqlite3.connect(":memory:")
tc.execute("create table t(a)")
for label, fn in (("commit", tc.commit), ("rollback", tc.rollback), ("__enter__", lambda: type(tc.__enter__()).__name__),
                  ("__exit__", lambda: tc.__exit__(None, None, None)), ("get isolation_level", lambda: tc.isolation_level),
                  ("set isolation_level 'DEFERRED'", lambda: setattr(tc, "isolation_level", "DEFERRED")),
                  ("set isolation_level None", lambda: setattr(tc, "isolation_level", None)),
                  ("get autocommit", lambda: tc.autocommit), ("set autocommit", lambda: setattr(tc, "autocommit", True)),
                  ("in_transaction", lambda: tc.in_transaction), ("total_changes", lambda: tc.total_changes)):
    print("%-36s %s" % ("thread " + label, in_thread(fn)))
tc.close()
tn = sqlite3.connect(":memory:", check_same_thread=False)
print("%-36s %s" % ("thread nocheck", in_thread(lambda: (tn.execute("create table t(a)") and None, tn.in_transaction, tn.commit(), tn.in_transaction))))
tn.close()

# ---- a Python subclass keeps the behaviour --------------------------------------------------------------------------------------
class Sub(sqlite3.Connection):
    pass


s = Sub(":memory:")
t("subclass with", lambda: (s.__enter__() is s, s.execute("create table t(a)") and None, s.execute("insert into t values (1)") and None,
                            s.in_transaction, s.__exit__(None, None, None), s.in_transaction, s.total_changes))
t("subclass attrs", lambda: (s.isolation_level, s.autocommit))
s.close()
