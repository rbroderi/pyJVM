# A write PRAGMA that returns a row (journal_mode=wal) and is dropped without a fetch must not defer the autocommit
# of later writes: another connection sees them at once, and they survive an exit without close().
import os
import shutil
import sqlite3
import tempfile

d = tempfile.mkdtemp(prefix="pyjvm_pw_")
cons = []


def other(path, q):
    o = sqlite3.connect(path, timeout=0)
    try:
        return o.execute(q).fetchall()
    except sqlite3.Error as e:
        return type(e).__name__, e.sqlite_errorname
    finally:
        o.close()


try:
    # 1. dropped PRAGMA cursor in autocommit mode, then create/insert, seen by a second connection
    p = os.path.join(d, "a.db")
    cx = sqlite3.connect(p, autocommit=True)
    cons.append(cx)
    cx.execute("PRAGMA journal_mode = wal")          # cursor dropped, row never fetched
    cx.execute("CREATE TABLE T(k)")
    cx.execute("INSERT INTO T VALUES (1)")
    print("other sees", other(p, "select count(*) from T"))
    print("in_transaction", cx.in_transaction)

    # 2. the same through dbm.sqlite3 (its _Database.__init__ does exactly that), two handles open together
    import dbm.sqlite3 as ds
    q = os.path.join(d, "b.db")
    a = ds.open(q, "c")
    a[b"k"] = b"v"
    print("raw other sees", other(q, "select count(*) from Dict"))
    b = ds.open(q, "w")
    b[b"k2"] = b"v2"
    print("handles", sorted(a.keys()), sorted(b.keys()), len(a), len(b))
    b.close()
    a.close()

    # 3. description, fetch order, converters, row_factory, rowcount, in_transaction unchanged for a write PRAGMA
    r = os.path.join(d, "c.db")
    cy = sqlite3.connect(r, autocommit=True)
    cons.append(cy)
    cur = cy.execute("PRAGMA journal_mode = wal")
    print("description", cur.description)
    print("rowcount", cur.rowcount, "in_transaction", cy.in_transaction)
    print("fetchall", cur.fetchall(), "again", cur.fetchall(), "one", cur.fetchone())
    cur = cy.execute("PRAGMA journal_mode = delete")
    print("iter", [row for row in cur], cur.rowcount)
    cy.row_factory = sqlite3.Row
    cur = cy.execute("PRAGMA journal_mode = wal")
    row = cur.fetchone()
    print("Row", type(row).__name__, row.keys(), tuple(row), row["journal_mode"])
    cy.row_factory = lambda c, t: ("rf", t)
    cur = cy.execute("PRAGMA journal_mode = delete")
    print("factory", cur.fetchmany(5))
    cy.row_factory = None
    cy.text_factory = bytes
    print("text_factory", cy.execute("PRAGMA journal_mode = wal").fetchall())
    cy.text_factory = str
    # a second execute on the same cursor replaces the buffered rows
    cur = cy.execute("PRAGMA journal_mode = delete")
    cur.execute("select 1, 'x'")
    print("replaced", cur.fetchall(), cur.description[0][0])
    cur = cy.execute("PRAGMA journal_mode = wal")
    cur.close()
    try:
        cur.fetchone()
    except sqlite3.Error as e:
        print("closed", type(e).__name__)

    # 4. a converter on a PRAGMA column (detect_types=PARSE_COLNAMES) runs at fetch time
    sqlite3.register_converter("up", lambda b: b.upper())
    s = os.path.join(d, "e.db")
    ce = sqlite3.connect(s, autocommit=True, detect_types=sqlite3.PARSE_COLNAMES)
    cons.append(ce)
    print("conv", ce.execute("PRAGMA journal_mode = wal").fetchall())
    print("conv sel", ce.execute('select \'ab\' as "x [up]"').fetchall())

    # 5. legacy transaction mode: the PRAGMA does not begin a transaction
    lg = sqlite3.connect(os.path.join(d, "f.db"))
    cons.append(lg)
    lg.execute("PRAGMA journal_mode = wal")
    print("legacy in_transaction", lg.in_transaction)
    lg.execute("CREATE TABLE T(k)")
    lg.execute("INSERT INTO T VALUES (1)")
    print("legacy in_transaction after insert", lg.in_transaction)
    lg.commit()
    print("legacy other sees", other(os.path.join(d, "f.db"), "select count(*) from T"))

    # 6. a read-only PRAGMA and a SELECT keep their live statement (rows fetched lazily)
    cur = cx.execute("PRAGMA table_info(T)")
    print("readonly pragma", cur.fetchall())

    # 7. DML ... RETURNING (a write statement that returns rows) dropped with no fetch: later writes are visible at once
    p7 = os.path.join(d, "g.db")
    cg = sqlite3.connect(p7, autocommit=True)
    cons.append(cg)
    cg.execute("CREATE TABLE T(k INTEGER PRIMARY KEY, v)")
    cg.execute("INSERT INTO T(v) VALUES ('a') RETURNING k")          # dropped, row not fetched
    print("returning other sees", other(p7, "select count(*) from T"))
    cg.execute("INSERT INTO T(v) VALUES ('b')")
    cg.execute("UPDATE T SET v = v || '!' RETURNING k")
    cg.execute("DELETE FROM T WHERE k = 1 RETURNING k, v")
    print("returning other sees", other(p7, "select k, v from T"))
    cg.execute("INSERT INTO T(v) VALUES ('c') RETURNING k")
    print("in_transaction", cg.in_transaction)

    # 8. rowcount / lastrowid / fetch order of RETURNING exactly as CPython: rowcount is set when the last row is fetched
    cg.execute("DELETE FROM T")
    cg.execute("INSERT INTO T(v) VALUES ('a'),('b'),('c')")
    cur = cg.cursor()
    cur.execute("INSERT INTO T(v) SELECT 'x' UNION ALL SELECT 'y' UNION ALL SELECT 'z' RETURNING k, v")
    print("insert after execute", cur.rowcount, cur.lastrowid, cur.description[0][0])
    for _ in range(4):
        r = cur.fetchone()
        print("insert fetchone", r, cur.rowcount, cur.lastrowid)
    cur.execute("UPDATE T SET v = v || '!' WHERE k <= 3 RETURNING k, v")
    print("update after execute", cur.rowcount)
    print("update fetchmany", cur.fetchmany(2), cur.rowcount)
    print("update fetchall", cur.fetchall(), cur.rowcount, cur.fetchall(), cur.rowcount)
    cur.execute("UPDATE T SET v = 'u' WHERE k <= 2 RETURNING k, v")
    print("update fetchall", cur.fetchall(), cur.rowcount)
    cur.execute("DELETE FROM T WHERE k > 100 RETURNING k")
    print("delete none", cur.rowcount, cur.fetchone(), cur.rowcount)
    cur.execute("DELETE FROM T WHERE k > 5 RETURNING k")
    print("delete iter", [r for r in cur], cur.rowcount)
    cg.row_factory = sqlite3.Row
    cur = cg.cursor()
    cur.execute("INSERT INTO T(v) VALUES ('rf') RETURNING k, v")
    r = cur.fetchone()
    print("Row", type(r).__name__, r.keys(), tuple(r), cur.rowcount)
    cg.row_factory = None
    cur = cg.cursor()
    cur.execute("INSERT INTO T(v) VALUES ('t') RETURNING v")
    cur.execute("select count(*) from T")                          # replaces the buffered rows
    print("replaced", cur.fetchall(), cur.rowcount)

    # 9. executemany with RETURNING: more than one parameter set is InterfaceError; one set keeps its rows
    for sql in ("INSERT INTO T(v) VALUES (?) RETURNING k", "UPDATE T SET v = ? WHERE k = 1 RETURNING k"):
        cur = cg.cursor()
        try:
            cur.executemany(sql, [("m1",), ("m2",)])
            print("executemany two ok", cur.fetchall())
        except sqlite3.Error as e:
            print("executemany two", type(e).__name__, e.sqlite_errorname)
        cur = cg.cursor()
        try:
            cur.executemany(sql, [("m3",)])
            print("executemany one", cur.rowcount, cur.fetchall(), cur.rowcount)
        except sqlite3.Error as e:
            print("executemany one", type(e).__name__, e.sqlite_errorname)
    cg.execute("INSERT INTO T(v) VALUES ('last')")
    print("returning other sees", other(p7, "select count(*) from T"))

    # 10. legacy transactions: RETURNING joins the implicit transaction; rollback undoes it, the buffered rows stay fetchable
    p10 = os.path.join(d, "h.db")
    ch = sqlite3.connect(p10)
    cons.append(ch)
    ch.execute("CREATE TABLE T(k INTEGER PRIMARY KEY, v)")
    ch.execute("INSERT INTO T(v) VALUES ('a'),('b')")
    ch.commit()
    cur = ch.execute("INSERT INTO T(v) VALUES ('p'),('q') RETURNING k")
    print("legacy in_transaction", ch.in_transaction, cur.rowcount, cur.lastrowid)
    print("legacy fetchone", cur.fetchone())
    ch.rollback()
    print("legacy after rollback", ch.in_transaction, cur.fetchall(), ch.execute("select count(*) from T").fetchone())
    cur = ch.execute("INSERT INTO T(v) VALUES ('p'),('q') RETURNING k")
    print("legacy fetchall", cur.fetchall())
    ch.commit()
    print("legacy after commit", ch.in_transaction, other(p10, "select count(*) from T"))
    ch.execute("UPDATE T SET v = 'z' RETURNING k")                  # dropped; the commit still commits it
    ch.commit()
    print("legacy committed", other(p10, "select v from T order by k"))

    # 11. a row whose conversion raises stays the current row: the next fetch raises again, and succeeds once the cause is gone
    state = {"fail": True}

    def flaky(b):
        if state["fail"]:
            raise ValueError("flaky " + b.decode())
        return b.upper()

    sqlite3.register_converter("flaky", flaky)
    cv = sqlite3.connect(os.path.join(d, "v.db"), autocommit=True, detect_types=sqlite3.PARSE_COLNAMES)
    cons.append(cv)
    cv.execute("CREATE TABLE T(k INTEGER PRIMARY KEY, v)")
    cur = cv.execute("INSERT INTO T(v) VALUES ('a'),('b') RETURNING v AS \"v [flaky]\"")
    print("flaky execute", cur.rowcount)
    for _ in range(2):
        try:
            cur.fetchone()
        except ValueError as e:
            print("flaky fetchone", type(e).__name__, e, cur.rowcount)
    state["fail"] = False
    print("fixed fetchone", cur.fetchone(), cur.rowcount)
    print("fixed fetchone", cur.fetchone(), cur.rowcount)
    print("fixed fetchone", cur.fetchone(), cur.rowcount)
    state["fail"] = True
    cur = cv.execute("INSERT INTO T(v) VALUES ('c'),('d') RETURNING v AS \"v [flaky]\"")
    for _ in range(2):
        try:
            cur.fetchall()
        except ValueError as e:
            print("flaky fetchall", type(e).__name__, cur.rowcount)
    state["fail"] = False
    print("fixed fetchall", cur.fetchall(), cur.rowcount)
    # invalid UTF-8 text
    cur = cv.execute("INSERT INTO T(v) VALUES (CAST(x'ff61' AS TEXT)), ('ok') RETURNING v")
    for _ in range(2):
        try:
            cur.fetchone()
        except sqlite3.Error as e:
            print("bad utf8", type(e).__name__, e, cur.rowcount)
    cv.text_factory = bytes
    print("bytes text_factory", cur.fetchone(), cur.rowcount)
    print("bytes text_factory", cur.fetchone(), cur.rowcount)
    cv.text_factory = str
    # a row_factory that raises consumes its row (the step to the next row came first)
    cv.row_factory = lambda c, r: 1 / 0
    cur = cv.execute("INSERT INTO T(v) VALUES ('p'),('q') RETURNING v")
    try:
        cur.fetchone()
    except ZeroDivisionError:
        print("row_factory raised", cur.rowcount)
    cv.row_factory = None
    cur.row_factory = None
    print("after row_factory", cur.fetchall(), cur.rowcount)
finally:
    for c in cons:
        try:
            c.close()
        except sqlite3.Error:
            pass
    shutil.rmtree(d, ignore_errors=True)
    print("removed", not os.path.exists(d))
