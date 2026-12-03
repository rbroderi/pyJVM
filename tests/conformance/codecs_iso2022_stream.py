# The seven iso2022 codecs through StreamReader / StreamWriter / TextIOWrapper (streams are io.BytesIO).
import codecs
import importlib
import io

ALL = ["iso2022_jp", "iso2022_jp_1", "iso2022_jp_2", "iso2022_jp_2004", "iso2022_jp_3", "iso2022_jp_ext", "iso2022_kr"]
NAMES = ALL
ESC = b"\x1b"


def show(r):
    if isinstance(r, (bytes, bytearray)):
        return "b:" + bytes(r).hex()
    if isinstance(r, tuple):
        return "(" + ", ".join(show(x) for x in r) + ")"
    if isinstance(r, list):
        return "[" + ", ".join(show(x) for x in r) + "]"
    return ascii(r)


def exc(e):
    if isinstance(e, UnicodeError) and hasattr(e, "start"):
        obj = e.object.hex() if isinstance(e.object, bytes) else ascii(e.object)
        return "EXC %s [%s:%s %s] %s" % (type(e).__name__, e.start, e.end, e.reason, obj)
    return "EXC %s: %s" % (type(e).__name__, e)


def row(label, fn):
    try:
        r = show(fn())
    except Exception as e:  # noqa: BLE001
        r = exc(e)
    print(label, "->", r)


class Chunked(io.BytesIO):
    """A stream that returns at most one byte per read call."""
    def read(self, n=-1):
        return super().read(1 if (n is None or n < 0) else min(n, 1))


def calls(obj, cs):
    out = []
    for c in cs:
        try:
            out.append(show(c(obj)))
        except Exception as e:  # noqa: BLE001
            out.append(exc(e))
    return out


def drain(r, fn, limit=200):
    out = []
    for _ in range(limit):
        try:
            x = fn(r)
        except Exception as e:  # noqa: BLE001
            out.append(exc(e))
            continue
        if not x:
            break
        out.append(x)
    return out


TEXTS = {
    "iso2022_jp": "あい\n漢字abc\n¥‾x\nう",
    "iso2022_jp_1": "あ丂\né¥\nabc",
    "iso2022_jp_2": "가나\n啊é\nαβ¥\nz",
    "iso2022_jp_2004": "か゚\næ̀丂\n俱b",
    "iso2022_jp_3": "か゚\næ̀丂\nb",
    "iso2022_jp_ext": "ｱｲ\n丂¥\nabc",
    "iso2022_kr": "가나\nab가\n\n다c",
}

print("== reader")
for n in NAMES:
    data = TEXTS[n].encode(n)
    print("data", n, data.hex())
    for sname, sc in (("bio", io.BytesIO), ("chunk", Chunked)):
        reader = codecs.getreader(n)
        row("read() %s %s" % (n, sname), lambda: reader(sc(data)).read())
        for size in (1, 2, 3, 5, 100):
            row("read(%d) %s %s" % (size, n, sname), lambda size=size: drain(reader(sc(data)), lambda r: r.read(size)))
        row("readline %s %s" % (n, sname), lambda: drain(reader(sc(data)), lambda r: r.readline()))
        row("readline(1) %s %s" % (n, sname), lambda: drain(reader(sc(data)), lambda r: r.readline(1)))
        row("readline(4) %s %s" % (n, sname), lambda: drain(reader(sc(data)), lambda r: r.readline(4)))
        row("readlines %s %s" % (n, sname), lambda: reader(sc(data)).readlines())
        row("readlines(3) %s %s" % (n, sname), lambda: calls(reader(sc(data)), [lambda r: r.readlines(3)] * 3))
        row("iter %s %s" % (n, sname), lambda: list(reader(sc(data))))
        row("mixed %s %s" % (n, sname), lambda: calls(reader(sc(data)), [lambda r: r.read(2), lambda r: r.readline(),
                                                                         lambda r: r.readlines(), lambda r: r.read()]))
        row("read(0) %s %s" % (n, sname), lambda: calls(reader(sc(data)), [lambda r: r.read(0), lambda r: r.readline(0),
                                                                          lambda r: r.read(-1)]))
    row("reset %s" % n, lambda: calls(codecs.getreader(n)(io.BytesIO(data)), [lambda r: r.read(3), lambda r: r.reset(),
                                                                              lambda r: r.read()]))

print("== reader errors")
TAILS = [b"ab" + ESC + b"$", ESC + b"$B0", ESC + b"$B0!" + ESC + b"(Bc", b"a" + ESC, ESC + b"$B0\x80" + b"0!",
         b"a" + ESC + b"$1234567890", ESC + b"$)C\x0e0", ESC + b"$)C\x0e0\x80" + b"0!"]
for n in NAMES:
    for d in TAILS:
        for sname, sc in (("bio", io.BytesIO), ("chunk", Chunked)):
            for lab, cs in [("read()", [lambda r: r.read(), lambda r: r.read()]), ("read(1)", [lambda r: r.read(1)] * 6),
                            ("read(4)", [lambda r: r.read(4)] * 3), ("read(100) read()", [lambda r: r.read(100), lambda r: r.read()]),
                            ("readline", [lambda r: r.readline()] * 2), ("readlines", [lambda r: r.readlines()])]:
                row("rerr %s %s %s %s" % (n, d.hex(), lab, sname),
                    lambda n=n, d=d, sc=sc, cs=cs: calls(codecs.getreader(n)(sc(d)), cs))
        row("rerr %s %s replace" % (n, d.hex()), lambda n=n, d=d: codecs.getreader(n)(io.BytesIO(d), "replace").read())
        row("rerr %s %s ignore read(1)" % (n, d.hex()),
            lambda n=n, d=d: calls(codecs.getreader(n)(io.BytesIO(d), "ignore"), [lambda r: r.read(1)] * 6))
codecs.register_error("n5.back", lambda e: ("?", e.start + 1))   # rewinds on the final incomplete error (:1514-1525)
for n in NAMES:
    for d in (ESC + b"$", b"ab" + ESC + b"$"):
        for lab, cs in [("read()", [lambda r: r.read(), lambda r: r.read()]), ("read(1)", [lambda r: r.read(1)] * 5),
                        ("readline", [lambda r: r.readline()] * 3)]:
            row("rback %s %s %s" % (n, d.hex(), lab), lambda n=n, d=d, cs=cs: calls(codecs.getreader(n)(io.BytesIO(d), "n5.back"), cs))
row("rerr stream returns str", lambda: codecs.getreader("iso2022_jp")(io.StringIO("abc")).read())
row("rerr size not int", lambda: codecs.getreader("iso2022_jp")(io.BytesIO(b"abc")).read(1.5))
row("rerr readline kw", lambda: codecs.getreader("iso2022_jp")(io.BytesIO(b"abc")).readline(keepends=False))
row("rerr readline 2 args", lambda: codecs.getreader("iso2022_jp")(io.BytesIO(b"abc")).readline(1, False))

print("== writer")
for n in NAMES:
    def wsteps(steps, n=n, errors="strict"):
        b = io.BytesIO()
        w = codecs.getwriter(n)(b, errors)
        out = []
        for kind, arg in steps:
            try:
                if kind == "w":
                    w.write(arg)
                elif kind == "l":
                    w.writelines(arg)
                else:
                    w.reset()
                out.append("%s ok %s" % (kind, b.getvalue().hex()))
            except Exception as e:  # noqa: BLE001
                out.append("%s %s | %s" % (kind, exc(e), b.getvalue().hex()))
        return out
    row("w %s write reset" % n, lambda: wsteps([("w", "あ"), ("w", "a"), ("w", "あ"), ("r", None), ("r", None)]))
    row("w %s writelines" % n, lambda: wsteps([("l", ["가", "b", "가"]), ("r", None), ("w", "x")]))
    row("w %s text" % n, lambda: wsteps([("w", TEXTS[n]), ("r", None)]))
    row("w %s bad" % n, lambda: wsteps([("w", "あ"), ("w", "\U0001f600"), ("w", "a"), ("r", None), ("w", "か"), ("r", None), ("r", None)]))
    row("w %s pending body" % n, lambda: wsteps([("r", None), ("w", "か"), ("w", "゚"), ("r", None), ("w", "か"), ("r", None),
                                                 ("w", "か"), ("w", "\U0001f600"), ("r", None)]))
    row("w %s writelines bad" % n, lambda: wsteps([("l", ["か", "\U0001f600", "a"]), ("r", None), ("w", "あ"), ("r", None)]))
    row("w %s replace" % n, lambda: wsteps([("w", "あ\U0001f600あ"), ("r", None)], errors="replace"))
    row("w %s types" % n, lambda: wsteps([("w", b"x"), ("w", 5), ("l", "ab"), ("l", 5), ("l", ("c", b"d"))]))
    row("w %s attrs" % n, lambda: (lambda w: [w.errors, type(w.stream).__name__])(codecs.getwriter(n)(io.BytesIO(), "ignore")))

print("== TextIOWrapper")
for n in NAMES:
    def tio(n=n):
        b = io.BytesIO()
        t = io.TextIOWrapper(b, encoding=n, newline="\n")
        t.write(TEXTS[n])
        t.write("\nend")
        t.flush()
        raw = b.getvalue().hex()
        t.seek(0)
        back = t.read()
        t.seek(0)
        first = t.readline()
        return [raw, back, first]
    row("tio %s" % n, tio)
    row("tio %s read" % n, lambda n=n: io.TextIOWrapper(io.BytesIO(TEXTS[n].encode(n)), encoding=n, newline="\n").readlines())

print("== StreamReaderWriter")
for n in NAMES:
    def srw(n=n):
        b = io.BytesIO()
        ci = codecs.lookup(n)
        s = codecs.StreamReaderWriter(b, ci.streamreader, ci.streamwriter)
        s.write("あa\n")
        s.write("가")
        s.reset()
        raw = b.getvalue().hex()
        b.seek(0)
        return [raw, s.read()]
    row("srw %s" % n, srw)

print("== encodings modules")
for n in NAMES:
    def mod(n=n):
        m = importlib.import_module("encodings." + n)
        ci = m.getregentry()
        return [ci.name, ci.incrementalencoder.__name__, [c.__name__ for c in ci.incrementalencoder.__mro__[1:]],
                [c.__name__ for c in ci.streamreader.__mro__[1:]], type(m.codec).__name__, ci.encode("aあ")]
    row("mod %s" % n, mod)
