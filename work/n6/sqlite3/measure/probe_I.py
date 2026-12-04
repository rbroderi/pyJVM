# N6 sqlite3 probe section I (split from probe1.py); runnable alone: python probe_I.py
from probe_util import *

# ---------------------------------------------------------------- I threads / audit / warnings
section("I threads audit warnings")


def in_thread(fn):
    res = []

    def run():
        try:
            res.append("-> %r" % (fn(),))
        except BaseException as e:
            res.append("!! %s: %s" % (type(e).__name__, re.sub(r"\d+", "N", str(e))))
    t = threading.Thread(target=run)
    t.start(); t.join()
    return res[0]


tc = sqlite3.connect(":memory:")
tcur = tc.cursor()
tbl = None
for label, fn in (("con.cursor", lambda: tc.cursor()), ("con.execute", lambda: tc.execute("select 1")), ("con.commit", tc.commit), ("con.close", tc.close),
                  ("con.interrupt", tc.interrupt), ("con.in_transaction", lambda: tc.in_transaction), ("con.total_changes", lambda: tc.total_changes),
                  ("con.isolation_level", lambda: tc.isolation_level), ("con.autocommit", lambda: tc.autocommit), ("con.row_factory", lambda: tc.row_factory),
                  ("con.set row_factory", lambda: setattr(tc, "row_factory", None)), ("con.set isolation", lambda: setattr(tc, "isolation_level", None)),
                  ("con.set autocommit", lambda: setattr(tc, "autocommit", True)),
                  ("con.create_function", lambda: tc.create_function("f", 0, lambda: 1)), ("con.enter", tc.__enter__), ("con.exit", lambda: tc.__exit__(None, None, None)),
                  ("con.call", lambda: tc("select 1")), ("con.iterdump", lambda: list(tc.iterdump())), ("con.backup", lambda: tc.backup(tc)),
                  ("con.getlimit", lambda: tc.getlimit(0)), ("con.serialize", lambda: len(tc.serialize()) >= 0), ("con.blobopen", lambda: tc.blobopen("a", "b", 1)),
                  ("con.repr", lambda: type(repr(tc)).__name__), ("con.set_trace", lambda: tc.set_trace_callback(None)),
                  ("cur.execute", lambda: tcur.execute("select 1")), ("cur.fetchone", tcur.fetchone), ("cur.close", tcur.close), ("cur.description", lambda: tcur.description),
                  ("cur.iter", lambda: next(iter(tcur))), ("cur.arraysize", lambda: tcur.arraysize), ("cur.rowcount", lambda: tcur.rowcount), ("cur.lastrowid", lambda: tcur.lastrowid)):
    print("%-34s %s" % ("thread " + label, in_thread(fn)))
tc2 = sqlite3.connect(":memory:", check_same_thread=False)
print("%-34s %s" % ("thread nocheck", in_thread(lambda: tc2.execute("select 1").fetchone())))
tc.close(); tc2.close()

events = []
sys.addaudithook(lambda ev, args: events.append((ev, tuple(clean(repr(a))[:40] for a in args))) if ev.startswith("sqlite3") else None)
ac = sqlite3.connect(":memory:")
ac.enable_load_extension(True)
try:
    ac.load_extension("n6-no-such-ext")
except Exception:
    pass
try:
    ac.load_extension("n6-no-such-ext", entrypoint="ep")
except Exception:
    pass
ac.close()
for e in events:
    print("audit", e)


def unclosed():
    c = sqlite3.connect(":memory:")
    del c
    gc.collect()


row("ResourceWarning unclosed", unclosed)


def unclosed_cursor():
    c = sqlite3.connect(":memory:")
    k = c.execute("select 1")
    del k
    gc.collect()
    c.close()


row("unclosed cursor", unclosed_cursor)


def unclosed_blob():
    c = sqlite3.connect(":memory:")
    c.execute("create table b(d)"); c.execute("insert into b values (zeroblob(2))")
    b = c.blobopen("b", "d", 1)
    del b
    gc.collect()
    c.close()


row("unclosed blob", unclosed_blob)
