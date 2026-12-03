# The seven iso2022 codecs through the incremental objects: every split point, getstate/setstate, reset, pending
# overflow, state and pending after an exception, setstate validation.
import codecs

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
    if isinstance(r, int) and not isinstance(r, bool):
        return hex(r)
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


def steps(obj, calls):
    """Run calls (functions of obj) in order; each result or exception, then getstate()."""
    out = []
    for c in calls:
        try:
            out.append(show(c(obj)))
        except Exception as e:  # noqa: BLE001
            out.append(exc(e))
        out.append("st=" + show(obj.getstate()))
    return " | ".join(out)


codecs.register_error("n5.str", lambda e: ("あ", e.end) if isinstance(e, UnicodeEncodeError) else ("<%d:%d>" % (e.start, e.end), e.end))


codecs.register_error("n5.back", lambda e: ("?", e.start + 1))


def dec(n, errors="strict"):
    return codecs.getincrementaldecoder(n)(errors)


def enc(n, errors="strict"):
    return codecs.getincrementalencoder(n)(errors)


TEXTS = {
    "iso2022_jp": "aあ¥b\nい漢‾c",
    "iso2022_jp_1": "a丂é¥\nあb",
    "iso2022_jp_2": "a가啊é\nあα¥b",
    "iso2022_jp_2004": "aか゚æ̀丂\nあ俱b",
    "iso2022_jp_3": "aか゚æ̀丂\nあb",
    "iso2022_jp_ext": "aｱｲ丂¥\nあb",
    "iso2022_kr": "a가b\n가나c",
}
# extra decoder-only bytes: escapes the encoder never writes
EXTRA = {
    "iso2022_jp": ESC + b"$@0!" + ESC + b"&@" + ESC + b"$B0!" + ESC + b"(B" + ESC + b"x" + b"AB" + ESC + b"(Ja",
    "iso2022_jp_1": ESC + b"$D0!" + ESC + b"$(B0!" + ESC + b")J" + ESC + b"(Bb",
    "iso2022_jp_2": ESC + b".A" + ESC + b"Ni" + ESC + b".F" + ESC + b"Na" + ESC + b"$(C0!" + ESC + b"(Bz",
    "iso2022_jp_2004": ESC + b"$(Q\x24\x77" + ESC + b"$(P!\"" + ESC + b"(Bz",
    "iso2022_jp_3": ESC + b"$(O\x24\x77" + ESC + b"$(P!\"" + ESC + b"(Bz",
    "iso2022_jp_ext": ESC + b"(I12" + ESC + b"(Bz",
    "iso2022_kr": ESC + b"$)C\x0e0!\x0fa\x0e0!\n0!" + ESC + b"$(C0!",
}

print("== initial states")
for n in NAMES:
    row("init %s" % n, lambda n=n: (dec(n).getstate(), enc(n).getstate()))

print("== decode split at every position")
for n in NAMES:
    data = TEXTS[n].encode(n) + EXTRA[n]
    whole = data.decode(n)
    print("data", n, data.hex(), ascii(whole))
    for i in range(len(data) + 1):
        d = dec(n)
        a = d.decode(data[:i])
        st = d.getstate()
        b = d.decode(data[i:], True)
        print("split", n, i, ascii(a), show(st), a + b == whole)
    d = dec(n)
    parts = []
    for i in range(len(data)):
        parts.append(d.decode(data[i:i + 1]))
        st = d.getstate()
        d2 = dec(n)                       # setstate round trip into a fresh object
        d2.setstate(st)
        rest = d2.decode(data[i + 1:], True)
        print("byte", n, i, ascii(parts[-1]), show(st), "".join(parts) + rest == whole)
    print("byte final", n, ascii(d.decode(b"", True)), show(d.getstate()))

print("== encode character by character")
for n in NAMES:
    text = TEXTS[n]
    whole = text.encode(n)
    e = enc(n)
    out = b""
    for i, ch in enumerate(text):
        piece = e.encode(ch)
        out += piece
        st = e.getstate()
        e2 = enc(n)                       # setstate round trip into a fresh object
        e2.setstate(st)
        rest = e2.encode(text[i + 1:], True)
        print("char", n, i, ascii(ch), piece.hex(), hex(st), out + rest == whole)
    fin = e.encode("", True)
    print("char final", n, fin.hex(), hex(e.getstate()), out + fin == whole)
    e = enc(n)
    row("final twice %s" % n, lambda e=e, text=text: [e.encode(text, True), e.encode("", True), e.getstate()])

print("== reset")
if "iso2022_kr" in NAMES:
    row("dec kr reset keeps G1", lambda: steps(dec("iso2022_kr"), [lambda d: d.decode(b"ab" + ESC + b"$)C\x0e\x30\x21"),
                                                                    lambda d: d.reset(),
                                                                    lambda d: d.decode(b"\x30\x21\x0e\x30\x21", True)]))
    row("dec kr reset after SO", lambda: steps(dec("iso2022_kr"), [lambda d: d.decode(ESC + b"$)C\x0e"), lambda d: d.reset()]))
    row("enc kr reset keeps G1", lambda: steps(enc("iso2022_kr"), [lambda e: e.encode("가"), lambda e: e.reset(),
                                                                    lambda e: e.encode("가", True)]))
    row("enc kr reset twice", lambda: steps(enc("iso2022_kr"), [lambda e: e.reset(), lambda e: e.encode("a가"), lambda e: e.reset(),
                                                                 lambda e: e.reset(), lambda e: e.encode("", True)]))
if "iso2022_jp_2" in NAMES:
    row("dec jp_2 reset keeps G2 and ESC mode", lambda: steps(dec("iso2022_jp_2"), [
        lambda d: d.decode(ESC + b".A" + ESC + b"$B" + ESC + b"x"), lambda d: d.reset(), lambda d: d.decode(b"ab@" + ESC + b"Ni")]))
for n in NAMES:
    row("dec %s reset drops pending" % n, lambda n=n: steps(dec(n), [lambda d: d.decode(ESC + b"$B" + ESC + b"$"),
                                                                    lambda d: d.reset(), lambda d: d.decode(b"0!", True)]))
    row("dec %s final does not reset" % n, lambda n=n: steps(dec(n), [lambda d: d.decode(ESC + b"$B", True),
                                                                     lambda d: d.decode(b"0!", True)]))
    row("dec %s ESC-throughout reset" % n, lambda n=n: steps(dec(n), [lambda d: d.decode(ESC + b"x"), lambda d: d.reset(),
                                                                     lambda d: d.decode(b"ab", True)]))
    row("enc %s reset" % n, lambda n=n: steps(enc(n), [lambda e: e.encode("あ"), lambda e: e.reset(), lambda e: e.encode("a¥"),
                                                     lambda e: e.encode("", True)]))
    row("enc %s final empty after yen" % n, lambda n=n: steps(enc(n), [lambda e: e.encode("¥"), lambda e: e.encode("", True),
                                                                      lambda e: e.encode("", True)]))
    row("enc %s pending body then reset" % n, lambda n=n: steps(enc(n), [lambda e: e.encode("か"), lambda e: e.reset(),
                                                                        lambda e: e.encode("゚", True)]))

print("== pending overflow")
for n in NAMES:
    for s in [ESC + b"$1234567", ESC + b"$12345678", ESC + b"$123456", ESC + b"$1234567890123"]:
        row("ovf %s %s" % (n, s.hex()), lambda n=n, s=s: steps(dec(n), [lambda d: d.decode(s), lambda d: d.decode(b"B0!", True)]))
    row("ovf %s split" % n, lambda n=n: steps(dec(n, "replace"), [lambda d: d.decode(ESC + b"$1111"), lambda d: d.decode(b"1111"),
                                                                 lambda d: d.decode(b"11111B", True)]))
    row("ovf %s split 2" % n, lambda n=n: steps(dec(n), [lambda d: d.decode(ESC + b"$11111"), lambda d: d.decode(b"11"),
                                                        lambda d: d.decode(b"1"), lambda d: d.decode(b"B", True)]))
    row("ovf %s overlong split replace" % n, lambda n=n: steps(dec(n, "replace"), [lambda d: d.decode(ESC + b"$11111"),
                                                                                  lambda d: d.decode(b"11111111abc", True)]))

print("== after an exception")
for n in NAMES:
    lead = ESC + b"$)C\x0e" if n == "iso2022_kr" else ESC + b"$B"
    row("exc dec %s pending then illegal" % n, lambda n=n, lead=lead: steps(dec(n), [
        lambda d: d.decode(lead + b"\x30"), lambda d: d.decode(b"\x80"), lambda d: d.decode(b"0!"), lambda d: d.decode(b"", True)]))
    row("exc dec %s final incomplete keeps old pending" % n, lambda n=n, lead=lead: steps(dec(n), [
        lambda d: d.decode(lead + b"\x30"), lambda d: d.decode(b"", True), lambda d: d.decode(b"!", True)]))
    row("exc dec %s final incomplete with new bytes" % n, lambda n=n: steps(dec(n), [
        lambda d: d.decode(ESC + b"$"), lambda d: d.decode(b"B0", True), lambda d: d.decode(b"B0!", True)]))
    row("exc dec %s illegal escape" % n, lambda n=n: steps(dec(n), [
        lambda d: d.decode(b"a" + ESC + b"$"), lambda d: d.decode(b"(Z"), lambda d: d.decode(b"b", True)]))
    row("exc dec %s handler raises" % n, lambda n=n: steps(dec(n, "n5.nosuch"), [
        lambda d: d.decode(ESC + b"$B0"), lambda d: d.decode(b"\x80"), lambda d: d.decode(b"0!", True)]))
    row("exc enc %s unencodable" % n, lambda n=n: steps(enc(n), [
        lambda e: e.encode("あ"), lambda e: e.encode("\U0001f600"), lambda e: e.encode("a"), lambda e: e.encode("", True)]))
    row("exc enc %s pending then unencodable" % n, lambda n=n: steps(enc(n), [
        lambda e: e.encode("か"), lambda e: e.encode("\U0001f600"), lambda e: e.encode("゚"), lambda e: e.encode("", True)]))
    row("exc enc %s SO run unencodable" % n, lambda n=n: steps(enc(n), [
        lambda e: e.encode("가"), lambda e: e.encode("a\U0001f600"), lambda e: e.encode("가", True)]))
    row("exc enc %s handler str" % n, lambda n=n: steps(enc(n, "n5.str"), [
        lambda e: e.encode("a\xff"), lambda e: e.encode("b"), lambda e: e.encode("", True)]))
    row("exc enc %s replace" % n, lambda n=n: steps(enc(n, "replace"), [
        lambda e: e.encode("あ\U0001f600"), lambda e: e.encode("あ", True)]))
    # multibytecodec.c:1217-1230: a handler that rewinds on the final incomplete error does not loop; the rest is pending
    row("exc dec %s final incomplete rewind" % n, lambda n=n: steps(dec(n, "n5.back"), [
        lambda d: d.decode(ESC + b"$", True), lambda d: d.getstate(), lambda d: d.decode(b"", True)]))
    row("exc dec %s final incomplete rewind after text" % n, lambda n=n: steps(dec(n, "n5.back"), [
        lambda d: d.decode(b"ab" + ESC + b"$"), lambda d: d.decode(b"", True), lambda d: d.getstate()]))
    row("exc dec %s non-final incomplete not an error" % n, lambda n=n: steps(dec(n, "n5.back"), [
        lambda d: d.decode(ESC + b"$"), lambda d: d.getstate()]))
if "iso2022_jp_2" in NAMES:
    for h in ["strict", "replace"]:
        row("exc dec jp_2 internal error drops pending %s" % h, lambda h=h: steps(dec("iso2022_jp_2", h), [
            lambda d: d.decode(ESC + b".J" + ESC + b"N"), lambda d: d.decode(b"a"), lambda d: d.decode(b"b", True)]))

print("== setstate errors")
for n in NAMES:
    for lab, st in [("neg", (b"", -1)), ("2**64", (b"", 2 ** 64)), ("2**64-1", (b"", 2 ** 64 - 1)), ("pend9", (b"x" * 9, 0)),
                    ("pend8", (b"x" * 8, 0x424242)), ("str pend", ("", 0)), ("1-tuple", (b"",)), ("3-tuple", (b"", 0, 0)),
                    ("int", 5), ("list", [b"", 0]), ("float", (b"", 1.5)), ("bytearray", (bytearray(b"a"), 0)),
                    ("bool", (b"", True)), ("esc", (ESC + b"$", 0x424242))]:
        row("dset %s %s" % (n, lab), lambda n=n, st=st: steps(dec(n), [lambda d: d.setstate(st), lambda d: d.decode(b"B0!", True)]))
    for lab, st in [("neg", -1), ("wide18", 1 << 144), ("wide17", 1 << 135), ("len9", 9), ("len8", 8), ("len2 bad utf8", 0xffff02),
                    ("len1 ok", 0x6101), ("bytes", b"x"), ("None", None), ("zero", 0), ("surrogate", 0xa0ed03),
                    ("len0 hi", 0x120000), ("float", 1.5), ("bool", True), ("kana", 0x4242428b81e303),
                    ("jp", 0x42c200), ("kr so", 0x10000c34200)]:
        row("eset %s %s" % (n, lab), lambda n=n, st=st: steps(enc(n), [lambda e: e.setstate(st), lambda e: e.encode("", True)]))

print("== errors attribute")
for n in NAMES:
    for mk in (enc, dec):
        row("errors %s %s" % (n, mk.__name__), lambda n=n, mk=mk: mk(n, "replace").errors)
        row("errors %s %s set" % (n, mk.__name__), lambda n=n, mk=mk: steps(mk(n), [
            lambda o: setattr(o, "errors", "ignore"), lambda o: o.errors, lambda o: setattr(o, "errors", 3),
            lambda o: setattr(o, "errors", "n5.nosuch"), lambda o: o.errors, lambda o: delattr(o, "errors"), lambda o: o.errors]))
    row("errors %s None" % n, lambda n=n: codecs.getincrementalencoder(n)(None))
    row("errors %s kw" % n, lambda n=n: codecs.getincrementaldecoder(n)(errors="ignore").errors)
    row("errors %s change mid stream" % n, lambda n=n: steps(enc(n), [
        lambda e: e.encode("あ"), lambda e: setattr(e, "errors", "replace"), lambda e: e.encode("\U0001f600a", True)]))
    row("types %s" % n, lambda n=n: steps(enc(n), [lambda e: e.encode(b"x"), lambda e: e.encode(5, True)]))
    row("types %s dec" % n, lambda n=n: steps(dec(n), [lambda d: d.decode("x"), lambda d: d.decode(bytearray(b"ab")),
                                                       lambda d: d.decode(b"c", final=1)]))
