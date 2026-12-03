# SPDX-License-Identifier: GPL-3.0-or-later
# Messages worded by SQLite itself (N6 plan 2.2): printed only when the library is the pinned 3.53 line, so this case is
# the canary that pyJVM runs on the vendored SQLite. Sections B and J of the probe, as far as ticket 4 goes.
import os
import pathlib
import shutil
import sqlite3
import tempfile

print(sqlite3.sqlite_version_info[:2] == (3, 53))


def t(label, f, *a):
    try:
        out = "-> " + repr(f(*a))
    except sqlite3.Error as e:
        out = "!! %s %s %s: %s" % (type(e).__name__, getattr(e, "sqlite_errorcode", "no code"), getattr(e, "sqlite_errorname", ""), e)
    print("%-28s %s" % (label, out))


if sqlite3.sqlite_version_info[:2] == (3, 53):
    con = sqlite3.connect(":memory:")
    con.execute("create table u(a unique, b not null, c check (c > 0))")
    con.execute("insert into u values (1, 1, 1)")
    t("syntax", con.execute, "selec 1")
    t("syntax call", con, "selec 1")
    t("incomplete", con.execute, "select (1")
    t("missing table", con.execute, "select * from nope")
    t("missing column", con.execute, "select nope from u")
    t("unique", con.execute, "insert into u values (1, 2, 1)")
    t("not null", con.execute, "insert into u values (2, null, 1)")
    t("check", con.execute, "insert into u values (3, 3, 0)")
    t("missing function", con.execute, "select nofunc(1)")
    t("unknown database", con.execute, "select * from nope.u")
    t("script incomplete", con.executescript, "select 1; select (")
    t("script error", con.executescript, "insert into u values (5, 5, 5); insert into u values (5, 5, 5);")
    t("after script error", lambda: con.execute("select a from u order by a").fetchall())
    t("wrong arg count", con.execute, "select abs(1, 2)")
    t("too many terms", con.execute, "select * from u union select 1")
    con.close()
    d = tempfile.mkdtemp()
    try:
        t("cannot open", sqlite3.connect, os.path.join(d, "no", "x.db"))
        p = os.path.join(d, "j.db")
        a = sqlite3.connect(p, timeout=0)
        b = sqlite3.connect(p, timeout=0)
        a.execute("create table j(x)")
        a.execute("begin immediate")
        a.execute("insert into j values (1)")
        t("locked", b.execute, "insert into j values (2)")
        a.execute("rollback")
        t("after unlock", lambda: b.execute("insert into j values (3)").rowcount)
        a.close()
        b.close()
        uri = pathlib.Path(p).as_uri()
        r = sqlite3.connect(uri + "?mode=ro", uri=True)
        t("readonly", r.execute, "insert into j values (4)")
        r.close()
        t("uri bad mode", lambda: sqlite3.connect(uri + "?mode=nope", uri=True))
        with open(os.path.join(d, "junk.db"), "wb") as f:
            f.write(b"x" * 4096)
        j = sqlite3.connect(os.path.join(d, "junk.db"))
        t("not a database", j.execute, "select * from sqlite_master")
        j.close()
    finally:
        shutil.rmtree(d)
print("done")
