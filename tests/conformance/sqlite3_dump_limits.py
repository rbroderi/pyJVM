# SPDX-License-Identifier: GPL-3.0-or-later
# sqlite3 iterdump, limits, database configuration and extension loading (N6 ticket 9, plan 3.7): the dump of a schema with
# a table, an index, a view, a trigger and a quoted name, the filtered dump; getlimit / setlimit round trips, the
# "query string is too large" rows for execute, executescript and the connection call; getconfig / setconfig with every
# SQLITE_DBCONFIG_ constant, the unknown-op and keyword rows; enable_load_extension / load_extension in the disabled and
# missing-library states (no extension is built or loaded; the operating system's wording is not printed); closed, thread
# and uninitialised rows. SQLite's own wording is not printed (errors from SQLite show class, extended code and name).
import re
import sqlite3
import sys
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


def kind(label, f):
    """The class (and whether it carries a SQLite code) only: for messages worded by SQLite or the operating system."""
    try:
        r = f()
        out = "-> " + repr(r)
    except BaseException as e:
        out = "!! %s %s" % (type(e).__name__, "code" if hasattr(e, "sqlite_errorcode") else "no code")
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


src = sqlite3.connect(":memory:")
src.executescript("create table t(a integer primary key, b text, c blob, d real); insert into t values (1, 'x''y', x'00ff', 1.5);"
                  "insert into t values (2, null, null, null); create index i on t(b); create view v as select * from t;"
                  "create trigger tr after insert on t begin select 1; end;"
                  "create table \"we ird\"(\"a b\"); insert into \"we ird\" values ('q');")
src.commit()

# ---- iterdump --------------------------------------------------------------------------------------------------------
print("iterdump:")
for line in src.iterdump():
    print("   " + line)
t("iterdump type", lambda: type(src.iterdump()).__name__)
t("iterdump filter", lambda: list(src.iterdump(filter="we%")))
t("iterdump filter none", lambda: len(list(src.iterdump(filter=None))))
t("iterdump filter nomatch", lambda: list(src.iterdump(filter="zzz%")))
t("iterdump pos", lambda: list(src.iterdump("t")))
t("iterdump kw bad", lambda: list(src.iterdump(nope=1)))
t("iterdump twice", lambda: list(src.iterdump()) == list(src.iterdump()))
t("iterdump restores", lambda: (src.execute("select count(*) from t").fetchone(), src.in_transaction))
dumped = list(src.iterdump())
copy = sqlite3.connect(":memory:")
t("iterdump replay", lambda: (copy.executescript("\n".join(dumped)) and None, copy.execute("select a, b, c, d from t order by a").fetchall(),
                              copy.execute("select name from sqlite_master order by name").fetchall()))
copy.close()
a = sqlite3.connect(":memory:")
a.close()
t("iterdump closed", lambda: list(a.iterdump()))


class Bare(sqlite3.Connection):
    def __init__(self):
        pass


bare = Bare()
t("bare iterdump", lambda: list(bare.iterdump()))
t("bare getlimit", lambda: bare.getlimit(0))
t("bare setlimit", lambda: bare.setlimit(0, 1))
t("bare getconfig", lambda: bare.getconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_FKEY))
t("bare setconfig", lambda: bare.setconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_FKEY))

# ---- limits ----------------------------------------------------------------------------------------------------------
t("getlimit", lambda: [src.getlimit(i) for i in range(12)])
t("getlimit 99", lambda: src.getlimit(99))
t("getlimit -1", lambda: src.getlimit(-1))
t("getlimit str", lambda: src.getlimit("x"))
t("getlimit none", lambda: src.getlimit(None))
t("getlimit float", lambda: src.getlimit(1.5))
t("getlimit bool", lambda: src.getlimit(True))
t("getlimit big", lambda: src.getlimit(2 ** 40))
t("getlimit no args", lambda: src.getlimit())
t("getlimit two args", lambda: src.getlimit(0, 1))
t("getlimit kw", lambda: src.getlimit(category=0))
L = sqlite3.SQLITE_LIMIT_SQL_LENGTH
t("limit constants", lambda: [getattr(sqlite3, n) for n in sorted(dir(sqlite3)) if n.startswith("SQLITE_LIMIT_")])
t("setlimit", lambda: (src.setlimit(L, 100), src.getlimit(L), src.setlimit(L, -1), src.setlimit(L, 2 ** 31 - 1)))
t("setlimit 99", lambda: src.setlimit(99, 1))
t("setlimit big", lambda: src.setlimit(0, 2 ** 40))
t("setlimit str", lambda: src.setlimit(0, "x"))
t("setlimit one arg", lambda: src.setlimit(0))
t("setlimit kw", lambda: src.setlimit(0, new_limit=1))
t("setlimit no args", lambda: src.setlimit())
t("setlimit sql too long", lambda: (src.setlimit(L, 20), src.execute("select 1 as aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")))
t("setlimit sql too long script", lambda: src.executescript("select 1 as aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"))
t("setlimit sql too long call", lambda: src("select 1 as aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"))
t("setlimit sql too long many", lambda: src.executemany("select 1 as aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", []))
t("setlimit short sql ok", lambda: src.execute("select 1").fetchall())
src.setlimit(L, 10 ** 9)
t("setlimit variable number", lambda: (src.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 2), src.execute("select ?, ?", (1, 2)).fetchall()))
t("setlimit variable number over", lambda: src.execute("select ?, ?, ?", (1, 2, 3)))
src.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 32766)
t("setlimit length value", lambda: (src.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 10), src.execute("select zeroblob(100)")))
t("setlimit length value read", lambda: src.execute("select zeroblob(100)").fetchall())
src.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 10 ** 9)
t("getlimit restored", lambda: [src.getlimit(i) for i in range(12)])
t("getlimit closed", lambda: a.getlimit(0))
t("setlimit closed", lambda: a.setlimit(0, 1))
print("thread getlimit        ", in_thread(lambda: src.getlimit(0)))
print("thread setlimit        ", in_thread(lambda: src.setlimit(0, 1)))
print("thread iterdump        ", in_thread(lambda: len(list(src.iterdump()))))

# ---- configuration ---------------------------------------------------------------------------------------------------
names = sorted(n for n in dir(sqlite3) if n.startswith("SQLITE_DBCONFIG_"))
t("config constant count", lambda: len(names))
t("config constant values", lambda: [(n, getattr(sqlite3, n)) for n in names])
t("getconfig", lambda: [(n, src.getconfig(getattr(sqlite3, n))) for n in names])
FK = sqlite3.SQLITE_DBCONFIG_ENABLE_FKEY
t("setconfig", lambda: (src.setconfig(FK), src.getconfig(FK), src.setconfig(FK, False), src.getconfig(FK)))
t("setconfig truthy", lambda: (src.setconfig(FK, "yes"), src.getconfig(FK), src.setconfig(FK, 0), src.getconfig(FK)))
t("setconfig fk effect", lambda: (src.setconfig(FK, True), src.execute("pragma foreign_keys").fetchall(), src.setconfig(FK, False),
                                  src.execute("pragma foreign_keys").fetchall()))
t("setconfig every", lambda: [(n, src.setconfig(getattr(sqlite3, n), src.getconfig(getattr(sqlite3, n)))) for n in names])
t("setconfig dqs", lambda: (src.setconfig(sqlite3.SQLITE_DBCONFIG_DQS_DML, False), src.getconfig(sqlite3.SQLITE_DBCONFIG_DQS_DML),
                            src.execute("select count(*) from t where b = \"nothing\"")))
src.setconfig(sqlite3.SQLITE_DBCONFIG_DQS_DML, True)
t("setconfig 9999", lambda: src.setconfig(9999))
t("getconfig 9999", lambda: src.getconfig(9999))
t("setconfig 0", lambda: src.setconfig(0))
t("getconfig 1001", lambda: src.getconfig(1001))
t("getconfig 1018", lambda: src.getconfig(1018))
t("setconfig neg", lambda: src.setconfig(-5))
t("setconfig kw", lambda: src.setconfig(FK, enable=True))
t("setconfig kw op", lambda: src.setconfig(op=FK))
t("getconfig kw", lambda: src.getconfig(op=FK))
t("setconfig no args", lambda: src.setconfig())
t("getconfig no args", lambda: src.getconfig())
t("setconfig three args", lambda: src.setconfig(FK, True, 1))
t("getconfig two args", lambda: src.getconfig(FK, 1))
t("setconfig str", lambda: src.setconfig("x"))
t("getconfig str", lambda: src.getconfig("x"))
t("getconfig big", lambda: src.getconfig(2 ** 40))
t("getconfig closed", lambda: a.getconfig(FK))
t("setconfig closed", lambda: a.setconfig(FK))
print("thread getconfig       ", in_thread(lambda: src.getconfig(FK)))
print("thread setconfig       ", in_thread(lambda: src.setconfig(FK)))
def per_connection_config():
    o = sqlite3.connect(":memory:")
    try:
        return (o.setconfig(FK, True), o.getconfig(FK), src.getconfig(FK))
    finally:
        o.close()

t("getconfig per connection", per_connection_config)

# ---- extensions ------------------------------------------------------------------------------------------------------
t("has load_extension", lambda: (hasattr(src, "enable_load_extension"), hasattr(src, "load_extension")))
t("getconfig load ext initial", lambda: src.getconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_LOAD_EXTENSION))
kind("load_extension disabled", lambda: src.load_extension("n6-no-such-ext"))
t("enable_load_extension", lambda: (src.enable_load_extension(True), src.getconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_LOAD_EXTENSION),
                                    src.enable_load_extension(False), src.getconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_LOAD_EXTENSION)))
t("enable_load_extension str", lambda: src.enable_load_extension("x"))
t("enable_load_extension empty", lambda: src.enable_load_extension(""))
t("enable_load_extension none", lambda: src.enable_load_extension(None))
t("enable_load_extension no args", lambda: src.enable_load_extension())
t("enable_load_extension kw", lambda: src.enable_load_extension(onoff=True))
t("enable_load_extension two", lambda: src.enable_load_extension(True, False))
src.enable_load_extension(False)
kind("load_extension missing", lambda: (src.enable_load_extension(True), src.load_extension("n6-no-such-ext"))[1])
kind("load_extension missing ep", lambda: src.load_extension("n6-no-such-ext", entrypoint="ep"))
kind("load_extension missing ep none", lambda: src.load_extension("n6-no-such-ext", entrypoint=None))
t("load_extension entrypoint pos", lambda: src.load_extension("n6-no-such-ext", "ep"))
t("load_extension int", lambda: src.load_extension(5))
t("load_extension none", lambda: src.load_extension(None))
t("load_extension bytes", lambda: src.load_extension(b"x"))
t("load_extension nul", lambda: src.load_extension("a\0b"))
t("load_extension ep int", lambda: src.load_extension("n6-no-such-ext", entrypoint=5))
t("load_extension ep nul", lambda: src.load_extension("n6-no-such-ext", entrypoint="a\0b"))
t("load_extension no args", lambda: src.load_extension())
t("load_extension kw path", lambda: src.load_extension(path="x"))
t("load_extension unknown kw", lambda: src.load_extension("x", nope=1))
src.enable_load_extension(False)
events = []


def hook(event, args):
    if event.startswith("sqlite3."):
        events.append((event, type(args[0]).__name__, args[1:]))


sys.addaudithook(hook)
kind("audit enable", lambda: src.enable_load_extension(True))
kind("audit load", lambda: src.load_extension("n6-no-such-ext"))
src.enable_load_extension(False)
kind("audit load disabled", lambda: src.load_extension("n6-no-such-ext2"))
print("audit events           ", [e for e in events if e[0].endswith("extension")])
t("enable_load_extension closed", lambda: a.enable_load_extension(True))
t("load_extension closed", lambda: a.load_extension("x"))
t("bare enable_load_extension", lambda: bare.enable_load_extension(True))
t("bare load_extension", lambda: bare.load_extension("x"))
print("thread enable_load_ext ", in_thread(lambda: src.enable_load_extension(False)))
print("thread load_extension  ", in_thread(lambda: src.load_extension("x")))
src.close()
