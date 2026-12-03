# N6 sqlite3 probe section C (split from probe1.py); runnable alone: python probe_C.py
from probe_util import *
replay(globals(), 'B')

# ---------------------------------------------------------------- C text / factories
section("C text and row factories")
cur.execute("create table bad(a)")
cur.execute("insert into bad values (cast(x'61ff62' as text))")
row("bad utf8", lambda: cur.execute("select a as col from bad").fetchone())
row("bad utf8 long", lambda: cur.execute("select cast(? as text) as c", (b"\xff" * 300,)).fetchone())
con.text_factory = bytes
row("text_factory bytes", lambda: cur.execute("select 'x', a from bad").fetchone())
con.text_factory = bytearray
row("text_factory bytearray", lambda: cur.execute("select 'x'").fetchone())
con.text_factory = lambda b: (type(b).__name__, b)
row("text_factory callable", lambda: cur.execute("select 'x'").fetchone())
con.text_factory = sqlite3.OptimizedUnicode if hasattr(sqlite3, "OptimizedUnicode") else str
con.text_factory = lambda b: 1 / 0
row("text_factory raises", lambda: cur.execute("select 'x'").fetchone())
con.text_factory = 5
row("text_factory 5", lambda: cur.execute("select 'x'").fetchone())
con.text_factory = str
row("text nul", lambda: cur.execute("select cast(x'610062' as text)").fetchone())
con.row_factory = sqlite3.Row
r = con.execute("select 1 as a, 2 as B, 3 as a").fetchone()
row("Row basics", lambda: (type(r).__name__, len(r), r[0], r["a"], r["A"], r["b"], r[-1], r[0:2], r.keys(), tuple(r), list(r)))
row("Row repr", lambda: repr(r))
row("Row idx err", lambda: r[5])
row("Row -idx err", lambda: r[-5])
row("Row key err", lambda: r["zz"])
row("Row type err", lambda: r[1.5])
row("Row big idx", lambda: r[2 ** 70])
row("Row nonascii key", lambda: con.execute("select 1 as Ä").fetchone()["ä"])
row("Row eq/hash", lambda: (r == con.execute("select 1 as a, 2 as B, 3 as a").fetchone(), hash(r) == hash(con.execute("select 1 as a, 2 as B, 3 as a").fetchone()), r == (1, 2, 3), r != 5, r == con.execute("select 1 as x, 2 as B, 3 as a").fetchone()))
row("Row lt", lambda: r < r)
row("Row new bad cursor", lambda: sqlite3.Row(5, (1,)))
row("Row new bad data", lambda: sqlite3.Row(cur, [1]))
row("Row new kw", lambda: sqlite3.Row(cursor=cur, data=(1,)))
row("Row new ok", lambda: tuple(sqlite3.Row(con.execute("select 1 as z"), (9,))))
row("Row new keys mismatch", lambda: sqlite3.Row(con.execute("select 1 as z"), (9, 8)).keys())
row("Row no desc", lambda: sqlite3.Row(con.cursor(), (9,)).keys())
row("Row pickle", lambda: pickle.dumps(r))
row("Row subclass", lambda: type("R", (sqlite3.Row,), {})(con.execute("select 1 as z"), (9,))["z"])
row("Row contains/reversed", lambda: (2 in r, list(reversed(r))))
con.row_factory = lambda c, t: (type(c).__name__, t)
row("row_factory fn", lambda: con.execute("select 1").fetchone())
cur2 = con.cursor()
cur2.row_factory = None
row("cursor row_factory None", lambda: cur2.execute("select 1").fetchone())
con.row_factory = lambda c, t: 1 / 0
row("row_factory raises", lambda: con.execute("select 1").fetchone())
con.row_factory = 5
row("row_factory 5", lambda: con.execute("select 1").fetchone())
con.row_factory = None
