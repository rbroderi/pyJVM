# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate the CJK codec tables (runtime/pyjvm315/runtime/cjk/*.bin) by probing the running CPython.

Usage: python tools/cjk_gen.py OUTDIR [codec ...]     (run once per lane; see tools/cjk_check.py for the comparison)
       python tools/cjk_gen.py --iso2022 OUTDIR       (writes only OUTDIR/iso2022.bin; see the --iso2022 block below)

The tables describe CPython's stateless multi-byte codecs exactly as observed through ``bytes.decode`` /
``str.encode``: for every first byte the result (character, illegal, or "needs more"), for every lead byte the
256 results of the second byte (and for the three-byte leads the third), the characters that decode to two code
points (JIS X 0213, Big5-HKSCS combining pairs), the GB18030 four-byte ranges, and the full code point -> bytes map.
Nothing is typed by hand: the file is derived from the interpreter, so each lane gets its own tables.

Entry values (decode rows): >= 0 a code point; >= COMBO a combining pair (index into the pair list);
-1..-4 illegal sequence of that many bytes; NEED3 / NEED4 the sequence needs a third / fourth byte.
Binary layout: zlib-compressed stream of LEB128 varints (signed values zigzag, rows delta-coded).
"""
from __future__ import annotations

import sys
import zlib
from pathlib import Path

STATELESS = ["gb2312", "gbk", "gb18030", "big5hkscs", "big5", "cp950", "cp932", "euc_jis_2004", "euc_jisx0213", "euc_jp",
             "shift_jis", "shift_jis_2004", "shift_jisx0213", "cp949", "euc_kr", "johab"]
COMBO = 0x200000
NEED3, NEED4, NEED8 = -10, -11, -12
LEAD = -9
ILLEGAL = "illegal multibyte sequence"
INCOMPLETE = "incomplete multibyte sequence"


def probe(name: str, data: bytes):
    try:
        return data.decode(name)
    except UnicodeDecodeError as e:
        assert e.start == 0, (name, data, e)
        return (e.end, e.reason)


def classify(name: str, data: bytes, pairs: list):
    r = probe(name, data)
    if isinstance(r, str):
        if len(r) == 1:
            return ord(r)
        assert len(r) == 2, (name, data, r)
        key = (ord(r[0]), ord(r[1]))
        if key not in pairs:
            pairs.append(key)
        return COMBO + pairs.index(key)
    end, reason = r
    if reason == INCOMPLETE:
        assert end == len(data)
        return LEAD
    assert reason == ILLEGAL and 1 <= end <= 4, (name, data, r)
    return -end


class Writer:
    def __init__(self):
        self.b = bytearray()

    def u(self, v: int):
        assert v >= 0
        while v >= 0x80:
            self.b.append(v & 0x7F | 0x80)
            v >>= 7
        self.b.append(v)

    def s(self, v: int):
        self.u((v << 1) ^ (v >> 63) if v >= 0 else ((-v) << 1) - 1)

    def row(self, vals):
        prev = 0
        for v in vals:
            self.s(v - prev)
            prev = v


def gen(name: str) -> bytes:
    pairs: list = []
    w = Writer()
    dec1 = [classify(name, bytes([b]), pairs) for b in range(256)]
    leads = [b for b in range(256) if dec1[b] == LEAD]
    rows2, rows3 = {}, {}
    gb4 = False
    jamo = None
    for l in leads:
        row = []  # noqa
        for b2 in range(256):
            v = classify(name, bytes([l, b2]), pairs)
            if v == LEAD:
                third = {classify(name, bytes([l, b2, x]), pairs) for x in range(256)}
                if third == {LEAD}:
                    if classify(name, bytes([l, b2, 0xA4, 0x30]), pairs) == LEAD:
                        v = NEED8        # EUC-KR 0xA4D4: eight-byte Hangul make-up sequence
                        jamo = (l, b2)
                    else:
                        v = NEED4
                        gb4 = True
                else:
                    v = NEED3
                    rows3[(l, b2)] = [classify(name, bytes([l, b2, x]), pairs) for x in range(256)]
                    assert LEAD not in rows3[(l, b2)]
            row.append(v)
        rows2[l] = row
    w.u(1)
    w.row(dec1)
    w.u(len(leads))
    for l in leads:
        w.u(l)
        w.row(rows2[l])
    w.u(len(rows3))
    for (l, b2), row in sorted(rows3.items()):
        w.u(l); w.u(b2)
        w.row(row)
    w.u(len(pairs))
    for a, b in pairs:
        w.u(a); w.u(b)
    # EUC-KR make-up sequences: 0xA4D4, then three 0xA4xx jamo (initial, medial, final or the 0xD4 filler). The three
    # jamo code -> index tables are read back from the decoder (255 = not valid in that position).
    w.u(1 if jamo else 0)
    jamo_cps = set()
    if jamo:
        l, f = jamo
        def jam(i, x, y, z):
            r = probe(name, bytes([l, f, l, x, l, y, l, z]))
            return ord(r) if isinstance(r, str) else None
        cho = [(jam(0, x, 0xBF, f) or 0xAC00 - 588) - 0xAC00 for x in range(0xA1, 0xBF)]
        jung = [(jam(0, 0xA1, y, f) or 0xAC00 - 28) - 0xAC00 for y in range(0xBF, 0xD4)]
        jong = [(jam(0, 0xA1, 0xBF, z) or 0xAC00 - 1) - 0xAC00 for z in range(0xA1, 0xBF)]
        cho = [255 if c < 0 else c // 588 for c in cho]
        jung = [255 if c < 0 else c // 28 for c in jung]
        jong = [255 if c < 0 else c for c in jong]
        jbad = set()
        for t in (cho, jung, jong):
            w.u(len(t)); [w.u(x) for x in t]
        for x in range(0xA1, 0xBF):
            for y in range(0xBF, 0xD4):
                for z in [0xD4] + list(range(0xA1, 0xBF)):
                    r = probe(name, bytes([l, f, l, x, l, y, l, z]))
                    c, v_, t_ = cho[x - 0xA1], jung[y - 0xBF], 0 if z == 0xD4 else jong[z - 0xA1]
                    if 255 in (c, v_, t_):
                        assert not isinstance(r, str) and r[1] == ILLEGAL, (x, y, z, r)
                        jbad.add(r[0])
                    else:
                        assert r == chr(0xAC00 + c * 588 + v_ * 28 + t_), (x, y, z, r)
        assert len(jbad) == 1, jbad
        w.u(jbad.pop())      # length reported for a make-up sequence with an invalid jamo
        for cp in range(0xAC00, 0xD7A4):
            b = chr(cp).encode(name)
            if len(b) == 8:
                jamo_cps.add(cp)
                ci, vi, ti = (cp - 0xAC00) // 588, (cp - 0xAC00) % 588 // 28, (cp - 0xAC00) % 28
                cb, vb = 0xA1 + cho.index(ci), 0xBF + jung.index(vi)
                tb = 0xD4 if ti == 0 else 0xA1 + jong.index(ti)
                assert b == bytes([l, f, l, cb, l, vb, l, tb]), (cp, b)
    # GB18030 four-byte section: runs (first linear index, first code point, count); the four-byte rules are verified
    # below and implemented in the Java engine.
    w.u(1 if gb4 else 0)
    if gb4:
        runs = []
        bad_len = set()
        for b1 in range(0x81, 0xFF):
            for b2 in range(0x30, 0x3A):
                for b3 in range(0x81, 0xFF):
                    for b4 in range(0x30, 0x3A):
                        lin = (((b1 - 0x81) * 10 + b2 - 0x30) * 126 + b3 - 0x81) * 10 + b4 - 0x30
                        r = probe(name, bytes([b1, b2, b3, b4]))
                        if isinstance(r, str):
                            assert len(r) == 1
                            cp = ord(r)
                            if runs and runs[-1][0] + runs[-1][2] == lin and runs[-1][1] + runs[-1][2] == cp:
                                runs[-1][2] += 1
                            else:
                                runs.append([lin, cp, 1])
                        else:
                            bad_len.add(r)
        assert bad_len <= {(4, ILLEGAL), (1, ILLEGAL)}, bad_len
        w.u(len(bad_len)); [w.u(x[0]) for x in sorted(bad_len)]
        w.u(len(runs))
        pl = pc = 0
        for lin, cp, n in runs:
            w.s(lin - pl); w.s(cp - pc); w.u(n)
            pl, pc = lin + n, cp + n
    # encode map
    enc = []
    for cp in range(0x110000):
        try:
            b = chr(cp).encode(name)
        except UnicodeEncodeError as e:
            assert (e.start, e.end, e.reason) == (0, 1, ILLEGAL), (name, cp, e)
            continue
        if len(b) > 4:
            assert len(b) == 8 and cp in jamo_cps, (name, cp, b)
            continue
        enc.append((cp, int.from_bytes(b, "big"), len(b)))
    w.u(len(enc))
    pc = pv = 0
    for cp, v, n in enc:
        w.u(n)
        w.s(cp - pc); w.s(v - pv)
        pc, pv = cp, v
    # combining-pair encodings: a two-character string whose encoding is not the concatenation
    w.u(len(pairs))
    for a, b in pairs:
        e = (chr(a) + chr(b)).encode(name)
        w.u(len(e)); w.u(int.from_bytes(e, "big"))
    return zlib.compress(bytes(w.b), 9)


# ---------------------------------------------------------------------------------------------------------------------
# --iso2022 mode: the tables of the seven ISO-2022 codecs (iso2022.bin), probed through the running CPython's own
# iso2022 codecs. The only hand-typed data is the configuration below (Modules/cjkcodecs/_codecs_iso2022.c:1088-1128:
# flags, and each codec's designation list in the order the encoder tries them); every assertion in gen_iso2022
# checks it against the interpreter. File layout (zlib stream of varints, signed values zigzag):
#   version (1); pair count, (first, second) code points; grid count, per grid: width (1 or 2), cells delta-coded
#   (width 1: 96 cells for 0x20..0x7F; width 2: 94 x 94 cells row by row for 0x21..0x7E; a cell is -1, a code
#   point, or COMBO + pair index); codec count, per codec: name (length, UTF-8), flags, designation count, per
#   designation: mark (final byte, | 0x80 for a double-byte set), plane (G0..G2), width, grid id, pair-only flag
#   (the entry whose encoder only accepts a pair body + modifier); single encode map: count, (cp delta, designation
#   index, code); pair encode map: count, (body, modifier, designation index, code).
# ---------------------------------------------------------------------------------------------------------------------
NO_SHIFT, USE_G2, USE_JISX0208_EXT = 1, 2, 4
ESC = b"\x1b"
RESET_JP = ESC + b"(B"
# codec -> (flags, [(escape final byte, plane, width, pair-only)])
ISO2022 = {
    "iso2022_jp": (NO_SHIFT | USE_JISX0208_EXT, [("B", 0, 2, False), ("J", 0, 1, False), ("@", 0, 2, False)]),
    "iso2022_jp_1": (NO_SHIFT | USE_JISX0208_EXT, [("B", 0, 2, False), ("D", 0, 2, False), ("J", 0, 1, False),
                                                   ("@", 0, 2, False)]),
    "iso2022_jp_2": (NO_SHIFT | USE_G2 | USE_JISX0208_EXT,
                     [("B", 0, 2, False), ("D", 0, 2, False), ("C", 0, 2, False), ("A", 0, 2, False),
                      ("J", 0, 1, False), ("@", 0, 2, False), ("A", 2, 1, False), ("F", 2, 1, False)]),
    "iso2022_jp_2004": (NO_SHIFT | USE_JISX0208_EXT, [("Q", 0, 2, True), ("B", 0, 2, False), ("Q", 0, 2, False),
                                                      ("P", 0, 2, False)]),
    "iso2022_jp_3": (NO_SHIFT | USE_JISX0208_EXT, [("O", 0, 2, True), ("B", 0, 2, False), ("O", 0, 2, False),
                                                   ("P", 0, 2, False)]),
    "iso2022_jp_ext": (NO_SHIFT | USE_JISX0208_EXT, [("B", 0, 2, False), ("D", 0, 2, False), ("J", 0, 1, False),
                                                     ("I", 0, 1, False), ("@", 0, 2, False)]),
    "iso2022_kr": (0, [("C", 1, 2, False)]),
}


def _mark(final: str, width: int) -> int:
    return ord(final) | (0x80 if width == 2 else 0)


def _dec(name: str, data: bytes, start: int, width: int):
    """Decode ``data`` (a designation prefix of ``start`` bytes + ``width`` data bytes): a tuple of code points, or None
    when the sequence is illegal (asserted to be exactly the data bytes)."""
    try:
        return tuple(map(ord, data.decode(name)))
    except UnicodeDecodeError as e:
        assert (e.start, e.end, e.reason) == (start, start + width, ILLEGAL), (name, data, e)
        return None


def check_config(name: str, flags: int, des: list) -> None:
    """Assert the typed flags and designation list against the interpreter (accepted escapes, SO/SI, ESC & @)."""
    one = {f for f, _, w, _ in des if w == 1}
    two = {f for f, _, w, _ in des if w == 2}
    ends = [chr(c) for c in range(ord("A"), ord("Z") + 1)] + ["@"]
    g2 = bool(flags & USE_G2)
    forms = []
    for x in ends:
        forms += [("(" + x, x == "B" or x in one), (")" + x, x == "B" or x in one),
                  ("." + x, g2 and (x == "B" or x in one)),
                  ("$" + x, x in two), ("$(" + x, x in two), ("$)" + x, x in two)]
    for seq, expect in forms:
        data = ESC + seq.encode("ascii")
        try:
            got = data.decode(name)
            assert got == "" and expect, (name, seq, "accepted by CPython, not by the configuration", got)
        except UnicodeDecodeError as e:
            assert not expect, (name, seq, "rejected by CPython, accepted by the configuration", e)
            assert (e.start, e.end, e.reason) == (0, len(data), ILLEGAL), (name, seq, e)
    ext = bool(flags & USE_JISX0208_EXT)
    try:
        got = (ESC + b"&@" + ESC + b"$B").decode(name)
        assert got == "" and ext, (name, "ESC & @ ESC $ B accepted", got)
    except UnicodeDecodeError:
        assert not ext, (name, "ESC & @ ESC $ B rejected")
    assert (b"\x0e".decode(name) == "\x0e") == bool(flags & NO_SHIFT), (name, "NO_SHIFT")


def _header(b: bytes):
    """Split the designation escape at the start of ``b``: (mark, plane, header length)."""
    assert b[:1] == ESC, b
    if b[1:2] == b"(":
        return b[2], 0, 3
    if b[1:2] == b")":
        return b[2], 1, 3
    assert b[1:2] == b"$", b
    if b[2:3] == b"(":
        return b[3] | 0x80, 0, 4
    if b[2:3] == b")":
        return b[3] | 0x80, 1, 4
    return b[2] | 0x80, 0, 3


def gen_iso2022(config: dict | None = None):
    import codecs
    config = config or ISO2022
    pairs: list = []
    grids: list = []        # (width, cells)
    grid_ids: dict = {}
    codec_recs = []
    stats = {"grids": {}, "enc": {}, "pairs": {}}
    for name, (flags, des) in config.items():
        check_config(name, flags, des)
        recs = []
        for final, plane, width, paironly in des:
            if name == "iso2022_kr":
                prefix = ESC + b"$)C\x0e"
            elif width == 1:
                prefix = ESC + b"(" + final.encode()
            else:
                prefix = ESC + b"$(" + final.encode()
            cells = []
            if width == 1:
                for a in range(0x20, 0x80):
                    cells.append(_dec(name, prefix + bytes([a]), len(prefix), 1))
            else:
                for a in range(0x20, 0x80):
                    for b in range(256):
                        r = _dec(name, prefix + bytes([a, b]), len(prefix), 2)
                        if r is not None:
                            assert 0x21 <= a <= 0x7E and 0x21 <= b <= 0x7E, (name, final, a, b, r)
                            if 0x21 <= a <= 0x7E and 0x21 <= b <= 0x7E:
                                cells.append(r)
                        elif 0x21 <= a <= 0x7E and 0x21 <= b <= 0x7E:
                            cells.append(None)
            assert len(cells) == (96 if width == 1 else 94 * 94), (name, final, len(cells))
            vals = []
            for c in cells:
                if c is None:
                    vals.append(-1)
                elif len(c) == 1:
                    vals.append(c[0])
                else:
                    assert len(c) == 2, (name, final, c)
                    if c not in pairs:
                        pairs.append(c)
                    vals.append(COMBO + pairs.index(c))
            key = (width, tuple(vals))
            if key not in grid_ids:
                grid_ids[key] = len(grids)
                grids.append((width, vals))
            gid = grid_ids[key]
            if width == 1 and plane == 2:
                assert all(v == -1 for v in vals), (name, final)       # G2 sets decode by formula, not by a grid
            recs.append((_mark(final, width), plane, width, gid, 1 if paironly else 0))
        codec_recs.append((name, flags, recs))
    # encode maps
    out_codecs = []
    for name, flags, recs in codec_recs:
        look = {}
        for i, (mark, plane, width, gid, po) in enumerate(recs):
            if not po and plane != 2:
                assert (mark, plane) not in look, (name, mark)
                look[(mark, plane)] = i
        po_idx = [i for i, r in enumerate(recs) if r[4]]
        assert len(po_idx) <= 1
        kr = name == "iso2022_kr"
        single = []
        bad_inverse = 0
        for cp in range(0x80, 0x110000):
            try:
                b = chr(cp).encode(name)
            except UnicodeEncodeError as e:
                assert (e.start, e.end, e.reason) == (0, 1, ILLEGAL), (name, cp, e)
                continue
            if kr:
                assert b[:4] == ESC + b"$)C" and b[4] == 0x0E and b[-1] == 0x0F and len(b) == 8, (cp, b)
                mark, plane, code = 0xC3, 1, int.from_bytes(b[5:7], "big")
            else:
                assert b[-3:] == RESET_JP, (name, cp, b)
                body = b[:-3]
                mark, plane, hl = _header(body)
                assert len(body) - hl == (2 if mark & 0x80 else 1), (name, cp, b)
                code = int.from_bytes(body[hl:], "big")
            assert (mark, plane) in look, (name, cp, b, "escape names no listed designation")
            idx = look[(mark, plane)]
            width, gid = recs[idx][2], recs[idx][3]
            cell = grids[gid][1][code - 0x20] if width == 1 else grids[gid][1][((code >> 8) - 0x21) * 94 + (code & 0xFF) - 0x21]
            if cell != cp:
                bad_inverse += 1
            single.append((cp, idx, code))
        stats["enc"][name] = (len(single), bad_inverse)
        # bodies: characters the incremental encoder keeps pending
        e = codecs.getincrementalencoder(name)()
        bodies = []
        for cp in range(0x80, 0x110000):
            try:
                o = e.encode(chr(cp))
            except UnicodeEncodeError:
                e.reset()
                continue
            if o == b"" and e.getstate() & 0xFF:
                bodies.append(cp)
            e.reset()
        pairenc = []
        grid_pairs = set()
        if po_idx:
            gp = grids[recs[po_idx[0]][3]][1]
            for i, v in enumerate(gp):
                if v >= COMBO:
                    grid_pairs.add((pairs[v - COMBO], (i // 94 + 0x21) << 8 | (i % 94 + 0x21)))
        mods = sorted({p[1] for p in pairs})
        for bd in bodies:
            for md in mods:
                try:
                    b = (chr(bd) + chr(md)).encode(name)
                except UnicodeEncodeError:
                    continue
                assert b[-3:] == RESET_JP, (name, bd, md, b)
                body = b[:-3]
                mark, plane, hl = _header(body)
                if len(body) - hl != (2 if mark & 0x80 else 1):
                    continue                    # two codes: the modifier was encoded on its own
                assert po_idx and (mark, plane) == (recs[po_idx[0]][0], recs[po_idx[0]][1]), (name, bd, md, b)
                pairenc.append((bd, md, po_idx[0], int.from_bytes(body[hl:], "big")))
        assert {((a, b), c) for a, b, _, c in pairenc} == grid_pairs, (name, "pair encode map != pair cells of the grid")
        assert sorted(bodies) == sorted({p[0] for p, _ in grid_pairs}), (name, "bodies", bodies)
        stats["pairs"][name] = (len(bodies), len(pairenc))
        out_codecs.append((name, flags, recs, single, pairenc))
    w = Writer()
    w.u(1)
    w.u(len(pairs))
    for a, b in pairs:
        w.u(a); w.u(b)
    w.u(len(grids))
    for width, vals in grids:
        w.u(width)
        w.row(vals)
        stats["grids"][len(stats["grids"])] = (width, sum(v != -1 for v in vals), sum(v >= COMBO for v in vals))
    w.u(len(out_codecs))
    for name, flags, recs, single, pairenc in out_codecs:
        nb = name.encode()
        w.u(len(nb)); w.b += nb
        w.u(flags)
        w.u(len(recs))
        for r in recs:
            for v in r:
                w.u(v)
        w.u(len(single))
        pc = 0
        for cp, idx, code in single:
            w.u(cp - pc); w.u(idx); w.u(code)
            pc = cp
        w.u(len(pairenc))
        for bd, md, idx, code in pairenc:
            w.u(bd); w.u(md); w.u(idx); w.u(code)
    return zlib.compress(bytes(w.b), 9), stats


def main_iso2022(outdir: str) -> None:
    out = Path(outdir).resolve()
    cjk = (Path(__file__).resolve().parent.parent / "runtime" / "pyjvm315" / "runtime" / "cjk").resolve()
    assert out != cjk, "refusing to write into the shipped cjk directory: use a scratch OUTDIR and copy the file"
    out.mkdir(parents=True, exist_ok=True)
    blob, stats = gen_iso2022()
    (out / "iso2022.bin").write_bytes(blob)
    print("iso2022", len(blob), "bytes")
    for k, v in stats["grids"].items():
        print("grid", k, "width", v[0], "cells", v[1], "pairs", v[2])
    for n in ISO2022:
        print(n, "single", stats["enc"][n][0], "not-inverse", stats["enc"][n][1], "bodies/pairs", stats["pairs"][n])


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--iso2022":
        main_iso2022(sys.argv[2])
        return
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    names = sys.argv[2:] or STATELESS
    for n in names:
        blob = gen(n)
        (out / f"{n}.bin").write_bytes(blob)
        print(n, len(blob), flush=True)


if __name__ == "__main__":
    main()
