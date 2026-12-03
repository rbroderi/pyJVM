# The seven iso2022 codecs: round trips, the encoder's charset choice, decode errors, error handlers.
import codecs

import _codecs_iso2022

ALL = ["iso2022_jp", "iso2022_jp_1", "iso2022_jp_2", "iso2022_jp_2004", "iso2022_jp_3", "iso2022_jp_ext", "iso2022_kr"]
NAMES = ALL
JP = [n for n in NAMES if n != "iso2022_kr"]
ESC = b"\x1b"


def show(r):
    if isinstance(r, (bytes, bytearray)):
        return "b:" + bytes(r).hex()
    if isinstance(r, tuple):
        return "(" + ", ".join(show(x) for x in r) + ")"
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


codecs.register_error("n5.str", lambda e: ("あ", e.end) if isinstance(e, UnicodeEncodeError) else ("<%d:%d>" % (e.start, e.end), e.end))
codecs.register_error("n5.bytes", lambda e: (b"\x1b(J\\", e.end))
codecs.register_error("n5.unenc", lambda e: ("\U0001f600", e.end))
codecs.register_error("n5.kor", lambda e: ("가", e.end))
HANDLERS = ["strict", "replace", "ignore", "backslashreplace", "xmlcharrefreplace", "namereplace", "surrogateescape",
            "n5.str", "n5.bytes", "n5.unenc"]

print("== round trips")
SAMPLES = {
    "iso2022_jp": "日本語テキスト abc ¥‾ あい\nｶ? 漢字\n",
    "iso2022_jp_1": "日本語 丂 é ¥\n漢字 abc\n",
    "iso2022_jp_2": "日本語 가나 啊 丂 é ∥ ¥\nαβ abc\n",
    "iso2022_jp_2004": "日本語 か゚ æ̀ 丂 俱 ∥\nabc か\n",
    "iso2022_jp_3": "日本語 か゚ æ̀ 丂 ˩˥\nabc か\n",
    "iso2022_jp_ext": "日本語 ｱｲｳ 丂 ¥ abc\nｶﾅ\n",
    "iso2022_kr": "한국어 텍스트 가a\n가 abc\n",
}
for n in NAMES:
    text = SAMPLES[n]
    row("rt %s" % n, lambda n=n, text=text: text.encode(n, "replace"))
    enc = text.encode(n, "replace")
    row("rt %s back" % n, lambda n=n, enc=enc: enc.decode(n))
    row("rt %s lookup" % n, lambda n=n: (codecs.lookup(n).name, codecs.lookup(n.replace("_", "-")).name))
    row("rt %s codec" % n, lambda n=n: _codecs_iso2022.getcodec(n).encode("aあ"))
    row("rt %s codec dec" % n, lambda n=n: _codecs_iso2022.getcodec(n).decode(ESC + b"$B0!" + ESC + b"(Bz"))

print("== charset choice (encode, strict)")
CH = ["a", "\xa5", "‾", "\\", "~", "あ", "ｱ", "丂", "\xe9", "α", "가", "一", "啊", "＼", "∥", "‖",
      "か", "か゚", "\xe6", "\xe6̀", "˩˥", "˩", "\U00020089", "俱", "\U0002000b", "鷗", "剝", "€", "\x80", "\xff", "\ud800",
      "\x00", "\x0e", "\x1b", "\n", "\x7f"]
for n in NAMES:
    for c in CH:
        row("enc %s %s" % (n, ascii(c)), lambda n=n, c=c: c.encode(n))
SEQS = ["あaあ", "あ\nあ", "a¥あa", "¥\n", "가a가\n가", "x가", "か", "かあ", "か̀", "か\x00", "æ̀", "æ", "ｱあｱ", "丂a"]
for n in NAMES:
    for s in SEQS:
        row("seq %s %s" % (n, ascii(s)), lambda n=n, s=s: s.encode(n))

print("== encode error handlers")
BAD = ["あ\U0001f600x", "あ\U0001f600あ", "가\xffz", "a\udc80", "¥\U0001f600a", "あéあ", "가\U0001f600가", "\udcff",
       "\U0001f600"]
for n in NAMES:
    for h in HANDLERS:
        for s in BAD:
            if h == "namereplace" and any(0xac00 <= ord(c) <= 0xd7a3 or 0xd800 <= ord(c) <= 0xdfff for c in s):
                continue   # namereplace names come from Java's Character.getName (CodecErrors.java), outside N5
            row("eh %s %s %s" % (n, h, ascii(s)), lambda n=n, h=h, s=s: s.encode(n, h))
for n in NAMES:
    row("eh %s n5.kor in run" % n, lambda n=n: "가\U0001f600가".encode(n, "n5.kor"))
    row("eh %s xmlcharref in run" % n, lambda n=n: "あ\U0001f600あ".encode(n, "xmlcharrefreplace"))
    row("eh %s handler str in run" % n, lambda n=n: "あ\U0001f600あ".encode(n, "n5.str"))
    row("eh %s handler str in SO run" % n, lambda n=n: "가\U0001f600가".encode(n, "n5.str"))
    row("eh %s handler bytes in run" % n, lambda n=n: "あ\U0001f600あ".encode(n, "n5.bytes"))
    row("eh %s unknown handler" % n, lambda n=n: "\U0001f600".encode(n, "n5.nosuch"))

print("== decode errors")
D_JP = [b"a\x80b", ESC + b"$Ba", ESC + b"$B\x21", ESC + b"$B\x7f\x21", ESC + b"$B\x20\x21", ESC + b"$B\x21\x1b",
        ESC + b"$B\x21\n", ESC + b"$(D", ESC + b"(I", ESC + b"$", ESC, ESC + b"$" + b"1234567890123456789",
        ESC + b"$12345678901234", ESC + b"$1234567890123", ESC + b"(B" + ESC + b"(@", ESC + b"&@" + ESC + b"$B\x30\x21",
        ESC + b"&@" + ESC + b"$A", ESC + b"&@a", ESC + b"&A", ESC + b"x12Ab", ESC + b"\x1b$B\x30\x21",
        ESC + b"$B\x30\x21\n\x30\x21", b"\x0e\x0f", ESC + b"(Ja\\~", ESC + b".A", ESC + b"(J\x5c\x7e\n\x5c",
        ESC + b"x\x80\xff@\x80", ESC + b"$B\x30\x21\x80\x30\x21\x30", ESC + b"$B\x30\x21\x7f\x21" + ESC + b"(I1",
        ESC + b"$(Q\x24\x77", ESC + b"$(O\x2b\x44", ESC + b"$(P\x21\x22", ESC + b"(I\x31", ESC + b"$@\x30\x21",
        ESC + b"$(C\x30\x21", ESC + b"$A\x30\x21", ESC + b"$)C\x0e\x30\x21"]
D_JP2 = [ESC + b".J" + ESC + b"Na", ESC + b"N\xe1", ESC + b".A" + ESC + b"Ni", ESC + b".A" + ESC + b"N\xe9",
         ESC + b".F" + ESC + b"Na" + ESC + b"N\x24", ESC + b".A" + ESC + b"N", ESC + b"(Aa", ESC + b".B" + ESC + b"Na",
         ESC + b"-A", ESC + b".A" + ESC + b"$B\x30\x21" + ESC + b"Nh"]
D_KR = [ESC + b"$)C\x0e\x30\x21\x0f\x30", b"\x0e\x30\x21", ESC + b"$)C\x0e\x30", ESC + b"$)C\x0e\x30\x21\n\x30\x21",
        ESC + b"$)C\x0e\x7e\x7e", ESC + b"$)C\x0e \x21", ESC + b"$(C\x30\x21", ESC + b"(J", ESC + b"$)A",
        ESC + b"$)C\x0e\x30\x21" + ESC + b"(B\x30\x21\x0f\x30\x21", ESC + b"$(C\x30\x21\x0e\x30\x21\x0fa",
        ESC + b"$)C\x0e\x30\n\x21", ESC + ESC + b"$)Ca", ESC + b"$)A\x0e\x30\x21\x0f\xc0", ESC + b"&@" + ESC + b"$B0!"]
CASES = [(n, s) for n in JP for s in D_JP] + [("iso2022_jp_2", s) for s in D_JP2 if "iso2022_jp_2" in NAMES]
CASES += [("iso2022_kr", s) for s in D_KR if "iso2022_kr" in NAMES]
for n, s in CASES:
    for h in HANDLERS:
        row("dec %s %s %s" % (n, s.hex(), h), lambda n=n, s=s, h=h: s.decode(n, h))

print("== internal codec error")
if "iso2022_jp_2" in NAMES:
    for h in HANDLERS:
        row("internal %s" % h, lambda h=h: (ESC + b".J" + ESC + b"Na").decode("iso2022_jp_2", h))
        row("internal after text %s" % h, lambda h=h: (b"ab" + ESC + b".J" + ESC + b"N!").decode("iso2022_jp_2", h))
    d = codecs.getincrementaldecoder("iso2022_jp_2")("replace")
    row("internal inc", lambda: d.decode(ESC + b".J" + ESC + b"Na"))
    row("internal inc state", lambda: d.getstate())

print("== getcodec")
for arg in ["iso2022_jp", "iso2022_kr", "nosuch", "ISO2022_JP", "iso2022-jp", "euc_jp", 5, b"iso2022_jp", None]:
    row("getcodec %s" % ascii(arg), lambda arg=arg: type(_codecs_iso2022.getcodec(arg)).__name__)
c = _codecs_iso2022.getcodec("iso2022_jp")
row("codec encode errors=5", lambda: c.encode("a", 5))
row("codec encode non-str", lambda: c.encode(12))
row("codec decode str", lambda: c.decode("abc"))
row("codec decode bytearray", lambda: c.decode(bytearray(ESC + b"$B0!")))
row("codec decode empty", lambda: c.decode(b""))
row("codec encode empty", lambda: c.encode(""))
