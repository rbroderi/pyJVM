# N5 planning probe 2 (CPython only): shape and size of generated iso2022 tables; encoder pair behaviour.
import codecs, hashlib, sys, zlib, struct

ESC = b"\x1b"
MARKS = {"iso2022_jp": ["$B", "(J", "$@"], "iso2022_jp_1": ["$B", "$(D", "(J", "$@"], "iso2022_jp_2": ["$B", "$(D", "$(C", "$A", "(J", "$@", "(A", "(F"],
         "iso2022_jp_2004": ["$(Q", "$B", "$(P"], "iso2022_jp_3": ["$(O", "$B", "$(P"], "iso2022_jp_ext": ["$B", "$(D", "(J", "(I", "$@"], "iso2022_kr": ["$)C\x0e"]}
print("version", sys.version.split()[0])
grids = {}
for n, marks in MARKS.items():
    for m in marks:
        pre = ESC + m.encode("latin-1")
        width = 2 if "$" in m else 1
        cells = []
        lo2 = hi2 = None
        odd = 0
        for a in range(0x20, 0x80):
            if width == 1:
                try:
                    cells.append(tuple(map(ord, (pre + bytes([a])).decode(n))))
                except UnicodeDecodeError as e:
                    assert (e.start, e.end) == (len(pre), len(pre) + 1), (n, m, a, e)
                    cells.append(None)
                continue
            for b in range(256):
                try:
                    r = tuple(map(ord, (pre + bytes([a, b])).decode(n)))
                    if not (0x21 <= a <= 0x7e and 0x21 <= b <= 0x7e):
                        odd += 1
                    cells.append(r)
                except UnicodeDecodeError as e:
                    assert (e.start, e.end, e.reason[:3]) == (len(pre), len(pre) + 2, "ill"), (n, m, a, b, e)
                    cells.append(None)
        key = hashlib.sha256(repr(cells).encode()).hexdigest()[:12]
        mapped = sum(c is not None for c in cells)
        pairs = sum(c is not None and len(c) == 2 for c in cells)
        astral = sum(c is not None and c[0] > 0xFFFF for c in cells)
        grids.setdefault(key, []).append((n, m.replace("\x0e", "+SO")))
        print(n, m.replace("\x0e", "+SO"), "width", width, "grid", key, "mapped", mapped, "pairs", pairs, "astral", astral, "outside-94x94", odd)
print("unique grids", len(grids))
for k, v in grids.items():
    print("  ", k, v)

print("== encode maps")
total = 0
for n in MARKS:
    kinds = {}
    blob = bytearray()
    for cp in range(0x80, 0x110000):
        try:
            b = chr(cp).encode(n)
        except UnicodeEncodeError:
            continue
        if n == "iso2022_kr":
            assert b[:5] == ESC + b"$)C\x0e" and b[-1:] == b"\x0f" and len(b) == 8, (cp, b)
            esc, code = "$)C", b[5:7]
        else:
            assert b[-3:] == ESC + b"(B", (cp, b)
            body = b[:-3]
            k = 3 if body[1:2] in (b"(",) or body[1:3] in (b"$B", b"$@", b"$A") else 4
            esc, code = body[1:k].decode(), body[k:]
        kinds[(esc, len(code))] = kinds.get((esc, len(code)), 0) + 1
        blob += struct.pack("<IH", cp, int.from_bytes(code, "big"))
    z = len(zlib.compress(bytes(blob), 9))
    total += z
    print(n, sorted(kinds.items()), "raw-zlib", z)
print("encode zlib total (naive)", total)

print("== pair bodies and followers (jp_2004, jp_3)")
for n in ("iso2022_jp_2004", "iso2022_jp_3"):
    inc_pending = []
    for cp in range(0x80, 0x30000):
        e = codecs.getincrementalencoder(n)()
        try:
            out = e.encode(chr(cp))
        except UnicodeEncodeError:
            continue
        if out == b"" and e.getstate() & 0xFF:
            inc_pending.append(cp)
    print(n, "bodies", len(inc_pending), " ".join("%x" % c for c in inc_pending))
    for body in inc_pending:
        B = chr(body)
        row = []
        for f in ["゚", "̀", "́", "˥", "˩", "a", "あ", B, "\x00", "\U00020089", "가", "\ud800"]:
            try:
                row.append((B + f).encode(n).hex())
            except UnicodeEncodeError as ex:
                row.append("E%d:%d" % (ex.start, ex.end))
        try:
            alone = B.encode(n).hex()
        except UnicodeEncodeError as ex:
            alone = "E%d:%d" % (ex.start, ex.end)
        print("  %x alone %s | %s" % (body, alone, " ".join(row)))
    e = codecs.getincrementalencoder(n)()
    print(n, "split body+bad", e.encode("か").hex(), end=" ")
    try:
        print(e.encode("\U0001f600").hex())
    except UnicodeEncodeError as ex:
        print("EXC", ex.start, ex.end, ascii(ex.object), "state after %#x" % e.getstate())
    e = codecs.getincrementalencoder(n)("ignore")
    print(n, "ignore body+bad", e.encode("か").hex(), e.encode("\U0001f600").hex(), hex(e.getstate()), e.encode("", True).hex())

print("== failed decode keeps what")
d = codecs.getincrementaldecoder("iso2022_jp")()
d.decode(ESC + b"$B\x30")
try:
    d.decode(b"\x80")
except UnicodeDecodeError as ex:
    print("exc", ex.start, ex.end, ex.object.hex(), "state", d.getstate())
d = codecs.getincrementaldecoder("iso2022_jp")()
try:
    d.decode(ESC + b"$B\x30\x21" + ESC + b"(B\x80")
except UnicodeDecodeError as ex:
    print("exc", ex.start, ex.end, "state", d.getstate()[0], hex(d.getstate()[1]))
e = codecs.getincrementalencoder("iso2022_jp")()
try:
    e.encode("あ가")
except UnicodeEncodeError as ex:
    print("enc exc", ex.start, ex.end, "state %#x" % e.getstate())
print("== setstate round trips")
d = codecs.getincrementaldecoder("iso2022_kr")()
d.decode(ESC + b"$)C\x0e\x30")
st = d.getstate(); d2 = codecs.getincrementaldecoder("iso2022_kr")(); d2.setstate(st); print(st, ascii(d2.decode(b"\x21")), d2.getstate())
e = codecs.getincrementalencoder("iso2022_jp_2004")(); e.encode("aか"); st = e.getstate()
e2 = codecs.getincrementalencoder("iso2022_jp_2004")(); e2.setstate(st); print(hex(st), e2.encode("゚", True).hex())
d = codecs.getincrementaldecoder("iso2022_jp")()
for bad in [(b"", -1), (b"", 2**64), (b"", 2**63), (b"x" * 9, 0), ("", 0), (b"",), 5]:
    try:
        d.setstate(bad); print("setstate", bad if len(str(bad)) < 40 else "...", "ok", d.getstate())
    except Exception as ex:  # noqa: BLE001
        print("setstate", str(bad)[:40], type(ex).__name__, str(ex)[:80])
e = codecs.getincrementalencoder("iso2022_jp")()
for bad in [-1, 2**200, 0, 9 | (0x41 << 8), b"", 0x4242 << 8 | 3 | (0xFFFFFF << 8)]:
    try:
        e.setstate(bad); print("enc setstate", hex(bad) if isinstance(bad, int) else bad, "ok", hex(e.getstate()))
    except Exception as ex:  # noqa: BLE001
        print("enc setstate", str(bad)[:40], type(ex).__name__, str(ex)[:80])
