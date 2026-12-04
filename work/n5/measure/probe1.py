# N5 planning probe (CPython only): iso2022 state layout, charset choice, lane differences.
import codecs, hashlib, sys, io

NAMES = ["iso2022_jp", "iso2022_jp_1", "iso2022_jp_2", "iso2022_jp_2004", "iso2022_jp_3", "iso2022_jp_ext", "iso2022_kr"]
ESC = b"\x1b"
print("version", sys.version.split()[0])


def t(label, fn):
    try:
        r = fn()
    except Exception as e:  # noqa: BLE001
        extra = ""
        if isinstance(e, UnicodeError) and hasattr(e, "start"):
            extra = " [%s:%s %s]" % (e.start, e.end, e.reason)
        r = "EXC %s: %s%s" % (type(e).__name__, str(e)[:90], extra)
    print(label, "->", r if isinstance(r, str) else repr(r))


print("== A initial and reset states")
for n in NAMES:
    d = codecs.getincrementaldecoder(n)()
    e = codecs.getincrementalencoder(n)()
    print(n, "dec0", d.getstate()[0], hex(d.getstate()[1]), "enc0", hex(e.getstate()))

print("== B decoder state after sequences (hex of the int)")
SEQ = {
    "iso2022_jp": [ESC + b"$B", ESC + b"$@", ESC + b"(J", ESC + b"$B$", ESC, ESC + b"$", ESC + b"x", ESC + b"xyzA", ESC + b"&@", ESC + b"&@" + ESC + b"$B", b"\x0e", ESC + b")J"],
    "iso2022_jp_2": [ESC + b"$A", ESC + b"$(C", ESC + b".A", ESC + b".F", ESC + b"N", ESC + b".A" + ESC + b"N", ESC + b"$(D", ESC + b"(A", ESC + b".J"],
    "iso2022_jp_2004": [ESC + b"$(Q", ESC + b"$(P", ESC + b"$(O"],
    "iso2022_jp_3": [ESC + b"$(O", ESC + b"$(P", ESC + b"$(Q"],
    "iso2022_jp_ext": [ESC + b"(I", ESC + b"$(D"],
    "iso2022_kr": [ESC + b"$)C", ESC + b"$)C\x0e", ESC + b"$)C\x0e\x30", ESC + b"$)C\x0e\x30\x21\n", ESC + b"$(C", ESC + b"$C", b"\x0e"],
}
for n, seqs in SEQ.items():
    for s in seqs:
        d = codecs.getincrementaldecoder(n)()
        def run(d=d, s=s):
            out = d.decode(s)
            st = d.getstate()
            return "%r pend=%s st=%#x" % (out, st[0].hex(), st[1])
        t("%s %s" % (n, s.hex()), run)

print("== C decoder reset / final")
d = codecs.getincrementaldecoder("iso2022_kr")()
d.decode(ESC + b"$)C\x0e")
d.reset(); print("kr after reset", hex(d.getstate()[1]))
d = codecs.getincrementaldecoder("iso2022_jp_2")()
d.decode(ESC + b".A" + ESC + b"$B" + ESC + b"x")
print("jp_2 before reset", hex(d.getstate()[1])); d.reset(); print("jp_2 after reset", hex(d.getstate()[1]))
d = codecs.getincrementaldecoder("iso2022_jp")()
d.decode(ESC + b"$B", True); print("jp after final", hex(d.getstate()[1]))
d = codecs.getincrementaldecoder("iso2022_jp")()
d.decode(ESC + b"$"); t("jp reset with pending", lambda: (d.reset(), d.getstate())[1])
d = codecs.getincrementaldecoder("iso2022_jp")()
t("jp setstate garbage", lambda: (d.setstate((b"", 0x7FFF)), d.decode(b"ab"), hex(d.getstate()[1]))[1:])
d = codecs.getincrementaldecoder("iso2022_jp")()
t("jp setstate G0=0 then decode", lambda: (d.setstate((b"", 0)), d.decode(b"ab"), hex(d.getstate()[1]))[1:])
d = codecs.getincrementaldecoder("iso2022_jp")()
t("jp setstate unknown dbcs charset", lambda: (d.setstate((b"", 0xC1)), d.decode(b"!!"))[1:])

print("== D decode errors")
for n, s in [("iso2022_jp", b"a\x80b"), ("iso2022_jp", ESC + b"$Ba"), ("iso2022_jp", ESC + b"$B\x21"), ("iso2022_jp", ESC + b"$B\x7f\x21"),
             ("iso2022_jp", ESC + b"$B\x20\x21"), ("iso2022_jp", ESC + b"$B\x21\x1b"), ("iso2022_jp", ESC + b"$B\x21\n"),
             ("iso2022_jp", ESC + b"$(D"), ("iso2022_jp", ESC + b"(I"), ("iso2022_jp", ESC + b"$"), ("iso2022_jp", ESC),
             ("iso2022_jp", ESC + b"$" + b"1234567890123456789"), ("iso2022_jp", ESC + b"$12345678901234"), ("iso2022_jp", ESC + b"$1234567890123"),
             ("iso2022_jp", ESC + b"(B" + ESC + b"(@"), ("iso2022_jp", ESC + b"&@" + ESC + b"$B\x30\x21"), ("iso2022_jp", ESC + b"&@" + ESC + b"$A"),
             ("iso2022_jp", ESC + b"&@a"), ("iso2022_jp", ESC + b"&A"), ("iso2022_jp", ESC + b"x12Ab"), ("iso2022_jp", ESC + b"\x1b$B\x30\x21"),
             ("iso2022_jp", ESC + b"$B\x30\x21\n\x30\x21"), ("iso2022_jp", b"\x0e\x0f"), ("iso2022_jp", ESC + b"(Ja\\~"),
             ("iso2022_jp_2", ESC + b".J" + ESC + b"Na"), ("iso2022_jp_2", ESC + b"N\xe1"), ("iso2022_jp_2", ESC + b".A" + ESC + b"Ni"),
             ("iso2022_jp_2", ESC + b".A" + ESC + b"N\xe9"), ("iso2022_jp_2", ESC + b".F" + ESC + b"Na" + ESC + b"N\x24"), ("iso2022_jp_2", ESC + b".A" + ESC + b"N"),
             ("iso2022_jp_2", ESC + b"(Aa"), ("iso2022_jp_2", ESC + b".B" + ESC + b"Na"), ("iso2022_jp_2", ESC + b"-A"), ("iso2022_jp", ESC + b".A"),
             ("iso2022_kr", ESC + b"$)C\x0e\x30\x21\x0f\x30"), ("iso2022_kr", b"\x0e\x30\x21"), ("iso2022_kr", ESC + b"$)C\x0e\x30"),
             ("iso2022_kr", ESC + b"$)C\x0e\x30\x21\n\x30\x21"), ("iso2022_kr", ESC + b"$)C\x0e\x7e\x7e"), ("iso2022_kr", ESC + b"$)C\x0e \x21"),
             ("iso2022_kr", ESC + b"$(C\x30\x21"), ("iso2022_kr", ESC + b"(J"), ("iso2022_kr", ESC + b"$)A")]:
    t("%s %s" % (n, s.hex()), lambda: repr(s.decode(n)))
    for eh in ("replace", "ignore", "backslashreplace"):
        t("   %s" % eh, lambda: ascii(s.decode(n, eh)))

print("== E pending overflow (incremental decode)")
for s in [ESC + b"$1234567", ESC + b"$12345678", ESC + b"$123456", ESC + b"$1234567890123"]:
    d = codecs.getincrementaldecoder("iso2022_jp")()
    t("inc %s" % s.hex(), lambda: (d.decode(s), d.getstate()))
d = codecs.getincrementaldecoder("iso2022_jp")()
t("bytewise esc", lambda: [d.decode(bytes([b])) for b in ESC + b"$B\x30\x21" + ESC + b"(Ba"] + [hex(d.getstate()[1])])
sr = codecs.getreader("iso2022_jp")(io.BytesIO(ESC + b"$1234567890"))
t("stream overflow", lambda: sr.read(4))

print("== F charset choice (encode)")
CH = ["a", "\xa5", "‾", "\\", "~", "あ", "ｱ", "丂", "\xe9", "α", "가", "一", "啊", "＼", "∥", "‖",
      "か", "か゚", "\xe6", "\xe6̀", "˩˥", "˩", "\U00020089", "俱", "\U0002000b", "鷗", "剝", "€", "\x80", "\xff", "\ud800"]
for n in NAMES:
    row = []
    for c in CH:
        try:
            row.append(c.encode(n).hex())
        except UnicodeEncodeError as e:
            row.append("E%d:%d" % (e.start, e.end))
    print(n, " ".join(row))
print("== G sequences and state (incremental encoder)")
for n, parts in [("iso2022_jp", ["あ", "a", "\xa5", "あ", ""]), ("iso2022_kr", ["가", "a", "가", "\n", "가"]),
                 ("iso2022_jp_2", ["가", "啊", "丂", "あ"]), ("iso2022_jp_2004", ["か", "゚", "か", "a", "か"]),
                 ("iso2022_jp_3", ["\xe6", "̀", "\xe6"]), ("iso2022_jp_ext", ["ｱ", "あ"])]:
    e = codecs.getincrementalencoder(n)()
    row = []
    for p in parts:
        row.append("%s:%#x" % (e.encode(p).hex(), e.getstate()))
    row.append("FIN %s:%#x" % (e.encode("", True).hex(), e.getstate()))
    print(n, " | ".join(row))
e = codecs.getincrementalencoder("iso2022_kr")()
e.encode("가"); print("kr enc before reset", hex(e.getstate())); e.reset(); print("after", hex(e.getstate()), e.encode("가").hex())
e = codecs.getincrementalencoder("iso2022_jp_2004")()
e.encode("か"); print("2004 pending", hex(e.getstate())); e.reset(); print("after reset", hex(e.getstate()))
e = codecs.getincrementalencoder("iso2022_jp_2004")()
t("2004 final flush of pending body", lambda: (e.encode("か").hex(), e.encode("", True).hex()))
print("whole kr", "가a가\n가".encode("iso2022_kr").hex(), "x가".encode("iso2022_kr").hex())

print("== H pair modifier lane behaviour")
for n in ("iso2022_jp_2004", "iso2022_jp_3", "euc_jisx0213", "euc_jis_2004", "shift_jisx0213", "shift_jis_2004"):
    for s in ["か\U0001309a", "か\U00010000", "か\x00", "か゚", "\xe6\U00010300", "\xe6\U00010000", "\xe6\x00"]:
        t("%s %s" % (n, ascii(s)), lambda: s.encode(n).hex())

print("== I encode error handlers")
def kanji(exc):
    return ("あ", exc.end)
def kor(exc):
    return ("가", exc.end)
def byt(exc):
    return (b"\xff\x1b", exc.end)
codecs.register_error("n5.kanji", kanji); codecs.register_error("n5.kor", kor); codecs.register_error("n5.byt", byt)
for n in ("iso2022_jp", "iso2022_kr", "hz"):
    for eh in ("strict", "replace", "ignore", "xmlcharrefreplace", "backslashreplace", "namereplace", "n5.kanji", "n5.kor", "n5.byt", "surrogateescape"):
        for s in ["あ\U0001f600x", "あ\U0001f600あ", "가\xffz", "a\udc80"]:
            t("%s %s %s" % (n, eh, ascii(s)), lambda: s.encode(n, eh).hex())
e = codecs.getincrementalencoder("iso2022_jp")("n5.kanji")
t("inc jp n5.kanji", lambda: (e.encode("a\xff").hex(), hex(e.getstate()), e.encode("b").hex(), e.encode("", True).hex()))
e = codecs.getincrementalencoder("hz")("n5.kanji")
t("inc hz n5.kanji", lambda: (e.encode("a\xff").hex(), hex(e.getstate()), e.encode("b").hex(), e.encode("", True).hex()))
e = codecs.getincrementalencoder("iso2022_jp")("replace")
t("inc jp replace", lambda: (e.encode("あ\xff").hex(), hex(e.getstate()), e.encode("あ", True).hex()))

print("== J stream")
buf = io.BytesIO(); w = codecs.getwriter("iso2022_jp")(buf)
w.write("あ"); a = buf.getvalue().hex(); w.write("a"); b = buf.getvalue().hex(); w.write("あ"); w.reset(); print("writer", a, b, buf.getvalue().hex())
buf = io.BytesIO(); w = codecs.getwriter("iso2022_kr")(buf); w.writelines(["가", "b", "가"]); c1 = buf.getvalue().hex(); w.reset(); print("kr writer", c1, buf.getvalue().hex())
data = ("あい\n" * 3 + "abc\nう").encode("iso2022_jp")
for size in (None, 1, 2, 3, 5, 100):
    r = codecs.getreader("iso2022_jp")(io.BytesIO(data))
    out = []
    while True:
        x = r.read(size) if size else r.read()
        if not x:
            break
        out.append(x)
    print("read", size, ascii(out))
r = codecs.getreader("iso2022_jp")(io.BytesIO(data)); print("readline", ascii([r.readline(), r.readline(1), r.readline(), r.readlines()]))

print("== K sweep digests")
MARKS = {"iso2022_jp": ["$B", "(J", "$@"], "iso2022_jp_1": ["$B", "$(D", "(J", "$@"], "iso2022_jp_2": ["$B", "$(D", "$(C", "$A", "(J", "$@", "(A", "(F"],
         "iso2022_jp_2004": ["$B", "$(Q", "$(P"], "iso2022_jp_3": ["$B", "$(O", "$(P"], "iso2022_jp_ext": ["$B", "$(D", "(J", "(I", "$@"], "iso2022_kr": ["$)C\x0e", "$(C"]}
for n in NAMES:
    h = hashlib.sha256(); cnt = 0
    for m in MARKS[n]:
        pre = ESC + m.encode("latin-1")
        for a in range(0x20, 0x80):
            for b in ([None] + list(range(256))):
                s = pre + bytes([a]) + (b"" if b is None else bytes([b]))
                try:
                    r = "o" + s.decode(n)
                    cnt += 1
                except UnicodeDecodeError as ex:
                    r = "e%d,%d,%s" % (ex.start, ex.end, ex.reason[:3])
                h.update((s.hex() + r + "\n").encode("utf-8", "surrogatepass"))
    g = hashlib.sha256(); ok = 0
    for cp in range(0x110000):
        try:
            r = chr(cp).encode(n).hex(); ok += 1
        except UnicodeEncodeError as ex:
            r = "e"
        g.update(("%x %s\n" % (cp, r)).encode())
    print(n, "dec", h.hexdigest()[:16], cnt, "enc", g.hexdigest()[:16], ok)
