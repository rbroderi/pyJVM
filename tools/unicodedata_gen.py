# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate runtime/pyjvm315/runtime/ucd/ucd-<unidata_version>.bin, the tables of pyJVM's ``unicodedata`` (Q2 G2-7).

Run by each lane's own CPython (3.13 writes 15.1.0, 3.14 16.0.0, 3.15 17.0.0): every value comes from that interpreter's
``unicodedata`` and ``unicodedata.ucd_3_2_0``, read for all 0x110000 code points, so the tables match the lane's
Unicode version exactly. The JDK's ``Character`` data and ICU are not used. Nothing is typed by hand:

* properties: category, bidirectional, combining, mirrored, east_asian_width, decomposition, decimal, digit, numeric
  (and on 3.15 grapheme_cluster_break, indic_conjunct_break, extended_pictographic, isxidstart, isxidcontinue), each a
  value list with a two-level index; the normalization quick-check bits are derived per code point from the host's
  ``normalize``;
* the 3.2.0 view: for each property, runs of code points whose ``ucd_3_2_0`` value differs from the current one;
* composition pairs: the two-character canonical decompositions whose recomposition the host keeps
  (``normalize("NFC", normalize("NFD", c)) == c``; the others are the composition exclusions); the 3.2.0
  normalization corrections are found by comparing a model of the runtime's algorithm with the host;
* names: stored once; names of the form ``<PREFIX>-<HEX>`` become range rules (found from the data) and Hangul
  syllables are algorithmic with jamo short names derived from the host's syllable names; aliases and named sequences
  come from NameAliases.txt and NamedSequences.txt of the same Unicode version (a dev-time download, not committed;
  ``--ucd`` or ``PYJVM_UCD``, default ``<PYJVM_WORK>/ucd/<version>``), each entry kept only when the host's ``lookup``
  agrees;
* blocks (3.15): runs of ``unicodedata.block``.

Before writing, the generator checks its own tables against the host: a Python model of the runtime's normalizer
must give the host's four normal forms (both views) for every code point, and every name rule must reproduce
``name`` and ``lookup``. Any disagreement stops it.

File format (big-endian): magic ``PJUCD\\0\\1\\0``, str8 version, u8 section count, then per section a 4-byte tag,
u32 offset, u32 compressed length, u32 raw length; each section is a zlib stream. ``--check FILE`` prints nothing and
exits 1 when FILE's version and raw sections differ from what this interpreter generates (zlib output itself can
differ between zlib builds, so the comparison is on the raw sections). The output is deterministic.
"""
from __future__ import annotations

import argparse
import os
import re
import struct
import sys
import unicodedata
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "runtime" / "pyjvm315" / "runtime" / "ucd"
MAGIC = b"PJUCD\x00\x01\x00"
NCP = 0x110000
SBASE, LBASE, VBASE, TBASE = 0xAC00, 0x1100, 0x1161, 0x11A7
LCOUNT, VCOUNT, TCOUNT = 19, 21, 28
NCOUNT = VCOUNT * TCOUNT
SCOUNT = LCOUNT * NCOUNT
U = unicodedata
O = unicodedata.ucd_3_2_0
HAS315 = hasattr(U, "iter_graphemes")
# derived-name prefixes of later Unicode versions, asked of the host for lookup-only names (see names_section)
LOOKUP_CANDIDATES = ["TANGUT IDEOGRAPH-", "EGYPTIAN HIEROGLYPH-"]
OLD_PROPS = ["category", "bidirectional", "combining", "mirrored", "east_asian_width", "decomposition", "decimal",
             "digit", "numeric"]


class GenError(Exception):
    pass


def check(cond: bool, what: str) -> None:
    if not cond:
        raise GenError(what)


# ---- encoding helpers ----------------------------------------------------------------------------------------------

def u8(v: int) -> bytes:
    return struct.pack(">B", v)


def u16(v: int) -> bytes:
    return struct.pack(">H", v)


def u32(v: int) -> bytes:
    return struct.pack(">I", v)


def str8(s: str) -> bytes:
    b = s.encode("ascii")
    check(len(b) < 256, "str8 too long: " + s)
    return u8(len(b)) + b


def str16(s: str) -> bytes:
    b = s.encode("utf-8")
    return u16(len(b)) + b


def varint(v: int) -> bytes:
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


# ---- property values -------------------------------------------------------------------------------------------------

def opt(v) -> str:
    return "" if v is None else repr(v)


def is_hangul(cp: int) -> bool:
    return SBASE <= cp < SBASE + SCOUNT


def hangul_decomposition(cp: int) -> str:
    s = cp - SBASE
    l, v, t = LBASE + s // NCOUNT, VBASE + (s % NCOUNT) // TCOUNT, TBASE + s % TCOUNT
    return "%04X %04X %04X" % (l, v, t) if t != TBASE else "%04X %04X" % (l, v)


def prop_funcs(db) -> dict:
    """The per-code-point string value of each property of a view (module or ucd_3_2_0)."""
    def decomposition(c: str) -> str:
        d = db.decomposition(c)
        if is_hangul(ord(c)):
            check(d == hangul_decomposition(ord(c)), "Hangul decomposition rule fails at %04X" % ord(c))
            return ""       # algorithmic in the runtime
        return d
    return {
        "category": db.category,
        "bidirectional": db.bidirectional,
        "combining": lambda c: str(db.combining(c)),
        "mirrored": lambda c: str(db.mirrored(c)),
        "east_asian_width": db.east_asian_width,
        "decomposition": decomposition,
        "decimal": lambda c: opt(db.decimal(c, None)),
        "digit": lambda c: opt(db.digit(c, None)),
        "numeric": lambda c: opt(db.numeric(c, None)),
    }


def column(func) -> list[str]:
    return [func(chr(cp)) for cp in range(NCP)]


def two_level(idx: list[int]) -> tuple[int, list[int], list[int]]:
    best = None
    for shift in range(4, 10):
        bs = 1 << shift
        blocks: dict[tuple, int] = {}
        i1: list[int] = []
        i2: list[int] = []
        for start in range(0, NCP, bs):
            blk = tuple(idx[start:start + bs])
            j = blocks.get(blk)
            if j is None:
                j = len(blocks)
                blocks[blk] = j
                i2.extend(blk)
            i1.append(j)
        if best is None or len(i1) + len(i2) < len(best[1]) + len(best[2]):
            best = (shift, i1, i2)
    check(len(best[2]) // (1 << best[0]) < 65536, "too many index blocks")
    return best


def encode_prop(name: str, col: list[str]) -> bytes:
    values: dict[str, int] = {}
    idx = []
    for v in col:
        j = values.get(v)
        if j is None:
            j = values[v] = len(values)
        idx.append(j)
    check(len(values) < 65536, "too many values for " + name)
    shift, i1, i2 = two_level(idx)
    out = bytearray(str8(name) + u16(len(values)))
    for v in values:
        out += str16(v)
    out += u8(shift) + u32(len(i1)) + struct.pack(">%dH" % len(i1), *i1) + u32(len(i2)) + struct.pack(">%dH" % len(i2), *i2)
    return bytes(out)


def runs(cur: list[str], old: list[str]) -> list[tuple[int, int, str]]:
    out: list[list] = []
    for cp in range(NCP):
        if old[cp] == cur[cp]:
            continue
        if out and out[-1][0] + out[-1][1] == cp and out[-1][2] == old[cp]:
            out[-1][1] += 1
        else:
            out.append([cp, 1, old[cp]])
    return [tuple(r) for r in out]


def encode_runs(name: str, rs) -> bytes:
    values: dict[str, int] = {}
    for _, _, v in rs:
        values.setdefault(v, len(values))
    out = bytearray(str8(name) + u16(len(values)))
    for v in values:
        out += str16(v)
    out += u32(len(rs))
    for start, length, v in rs:
        out += u32(start) + u32(length) + u16(values[v])
    return bytes(out)


# ---- normalization model (the runtime's algorithm, a port of CPython's unicodedata.c) -----------------------------------

class Model:
    def __init__(self, ccc: list[int], decomp: list[str], pairs: dict, corrections: dict):
        self.ccc = ccc
        self.decomp = decomp            # the view's decomposition strings ("" for Hangul: algorithmic)
        self.pairs = pairs
        self.firsts = {a for a, _ in pairs}
        self.lasts = {b for _, b in pairs}
        self.corr = corrections

    def nfd(self, s: list[int], k: bool) -> list[int]:
        out: list[int] = []
        for ch in s:
            stack = [ch]
            while stack:
                code = stack.pop()
                if is_hangul(code):
                    si = code - SBASE
                    out.append(LBASE + si // NCOUNT)
                    out.append(VBASE + (si % NCOUNT) // TCOUNT)
                    if si % TCOUNT:
                        out.append(TBASE + si % TCOUNT)
                    continue
                if code in self.corr:
                    stack.append(self.corr[code])
                    continue
                d = self.decomp[code]
                compat = d.startswith("<")
                if not d or (compat and not k):
                    out.append(code)
                    continue
                parts = d.split()[1:] if compat else d.split()
                stack.extend(int(p, 16) for p in reversed(parts))
        # canonical ordering: a stable sort of each run of nonzero combining classes
        i = 0
        while i < len(out):
            if self.ccc[out[i]] == 0:
                i += 1
                continue
            j = i
            while j < len(out) and self.ccc[out[j]] != 0:
                j += 1
            out[i:j] = sorted(out[i:j], key=lambda c: self.ccc[c])
            i = j
        return out

    def nfc(self, s: list[int], k: bool) -> list[int]:
        d = self.nfd(s, k)
        n = len(d)
        skipped = [False] * n
        out: list[int] = []
        i = 0
        while i < n:
            if skipped[i]:
                i += 1
                continue
            code = d[i]
            if LBASE <= code < LBASE + LCOUNT and i + 1 < n and VBASE <= d[i + 1] < VBASE + VCOUNT:
                code = SBASE + ((code - LBASE) * VCOUNT + d[i + 1] - VBASE) * TCOUNT
                i += 2
                if i < n and TBASE < d[i] < TBASE + TCOUNT:
                    code += d[i] - TBASE
                    i += 1
                out.append(code)
                continue
            if code not in self.firsts:
                out.append(code)
                i += 1
                continue
            cur = code
            i1 = i + 1
            comb = 0
            while i1 < n:
                code1 = d[i1]
                comb1 = self.ccc[code1]
                if comb:
                    if comb1 == 0:
                        break
                    if comb >= comb1:
                        i1 += 1
                        continue
                composite = self.pairs.get((cur, code1)) if code1 in self.lasts else None
                if composite is None:
                    if comb1 == 0:
                        break
                    comb = comb1
                    i1 += 1
                    continue
                cur = composite
                skipped[i1] = True
                i1 += 1
                if cur not in self.firsts:
                    break
            out.append(cur)
            i += 1
        return out


def forms(model: Model, cp: int) -> list[str]:
    s = [cp]
    return ["".join(map(chr, f)) for f in (model.nfc(s, False), model.nfd(s, False), model.nfc(s, True),
                                               model.nfd(s, True))]


FORMS = ("NFC", "NFD", "NFKC", "NFKD")


def host_forms(db, cp: int) -> list[str]:
    c = chr(cp)
    return [db.normalize(f, c) for f in FORMS]


# ---- names -----------------------------------------------------------------------------------------------------------

DERIVED = re.compile(r"^(.+-)([0-9A-F]{4,6})$")


def names_section(version: str, ucd_dir: Path, cat32: list[str]) -> tuple[bytes, dict]:
    names = [U.name(chr(cp), None) for cp in range(NCP)]
    # Hangul syllables: jamo short names derived from the host's syllable names
    hangul = [names[cp] for cp in range(SBASE, SBASE + SCOUNT)]
    check(all(n and n.startswith("HANGUL SYLLABLE ") for n in hangul), "Hangul syllable names")
    check(names[SBASE - 1] is None or not names[SBASE - 1].startswith("HANGUL SYLLABLE "), "Hangul range start")
    def syl(l, v, t):
        return names[SBASE + (l * VCOUNT + v) * TCOUNT + t][16:]
    jl = []
    for l in range(LCOUNT):
        heads = [syl(l, v, 0) for v in range(VCOUNT)]
        p = heads[0]
        while not all(h.startswith(p) for h in heads):
            p = p[:-1]
        jl.append(p)
    jv = [syl(0, v, 0)[len(jl[0]):] for v in range(VCOUNT)]
    jt = [""] + [syl(0, 0, t)[len(syl(0, 0, 0)):] for t in range(1, TCOUNT)]
    for l in range(LCOUNT):
        for v in range(VCOUNT):
            for t in range(TCOUNT):
                check(syl(l, v, t) == jl[l] + jv[v] + jt[t], "Hangul name rule fails at L%d V%d T%d" % (l, v, t))
    # derived <PREFIX>-<HEX> names, found from the data
    prefixes = ["HANGUL SYLLABLE "]
    ranges: list[list[int]] = [[SBASE, SBASE + SCOUNT - 1, 0]]
    explicit: list[tuple[int, str]] = []
    for cp in range(NCP):
        n = names[cp]
        if n is None or is_hangul(cp):
            continue
        m = DERIVED.match(n)
        if m and int(m.group(2), 16) == cp and m.group(2) == "%04X" % cp:
            p = m.group(1)
            if p not in prefixes:
                prefixes.append(p)
            pid = prefixes.index(p)
            last = max((r for r in ranges if r[2] == pid), default=None, key=lambda r: r[1])
            if last is not None and last[1] == cp - 1:
                last[1] = cp
            else:
                ranges.append([cp, cp, pid])
        else:
            explicit.append((cp, n))
    # Lookup-only names: CPython 3.13 and 3.14 resolve "TANGUT IDEOGRAPH-<HEX>" in lookup() although name() gives
    # None for those characters (3.15 names them). Such a prefix cannot be found from the names, so candidates are
    # asked of the host: every derived prefix, plus the ones later Unicode versions derive. Each code point that the
    # host's lookup resolves under a prefix but does not name becomes a lookup-only range (prefix id | 0x80).
    candidates = prefixes[1:] + [p for p in LOOKUP_CANDIDATES if p not in prefixes]
    named = {(r[2], cp) for r in ranges for cp in range(r[0], r[1] + 1)}
    for p in candidates:
        only = []
        for cp in range(NCP):
            try:
                ok = U.lookup(p + "%04X" % cp) == chr(cp)
            except KeyError:
                ok = False
            pid = prefixes.index(p) if p in prefixes else None
            if ok and (pid is None or (pid, cp) not in named):
                only.append(cp)
            if not ok and pid is not None:
                check((pid, cp) not in named, "lookup of the derived name of %04X fails" % cp)
        if not only:
            continue
        if p not in prefixes:
            prefixes.append(p)
        pid = prefixes.index(p)
        for cp in only:
            check(names[cp] is None, "lookup-only %04X has a name" % cp)
            if ranges[-1][2] == pid | 0x80 and ranges[-1][1] == cp - 1:
                ranges[-1][1] = cp
            else:
                ranges.append([cp, cp, pid | 0x80])
    ranges.sort()
    upper_prefixes = [p.upper() for p in prefixes]
    for a in upper_prefixes:
        for b in upper_prefixes:
            check(a == b or not b.startswith(a), "derived prefix %r is a prefix of %r" % (a, b))
    for _, n in explicit:
        check(not any(n.upper().startswith(p) for p in upper_prefixes), "explicit name with a derived prefix: " + n)
    check(len(prefixes) < 128, "too many derived prefixes")
    # aliases and named sequences: P3's files, each entry confirmed by the host's lookup
    aliases, seqs, rejected = [], [], []
    for line in (ucd_dir / "NameAliases.txt").read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        cp_s, alias, _kind = line.split(";")
        cp = int(cp_s, 16)
        try:
            ok = U.lookup(alias) == chr(cp)
        except KeyError:
            ok = False
        (aliases if ok else rejected).append((cp, alias))
    for line in (ucd_dir / "NamedSequences.txt").read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        name, codes = line.split(";")
        seq = [int(x, 16) for x in codes.split()]
        try:
            ok = U.lookup(name) == "".join(map(chr, seq))
        except KeyError:
            ok = False
        (seqs if ok else rejected).append((name, seq))
    check(not rejected, "alias or named sequence entries the host rejects: %r" % rejected[:5])
    # the runtime, like CPython's _getcode, stops at the first matching derived prefix: no other name may start with one
    for other in [a for _, a in aliases] + [n for n, _ in seqs]:
        check(not any(other.upper().startswith(p) for p in upper_prefixes), "alias or sequence with a derived prefix: " + other)
    check(len(set(n for _, n in explicit) | set(a for _, a in aliases) | set(n for n, _ in seqs))
          == len(explicit) + len(aliases) + len(seqs), "a name is both a character name, an alias or a sequence")
    out = bytearray()
    for lst in (jl, jv, jt):
        out += u8(len(lst)) + b"".join(str8(s) for s in lst)
    out += u8(len(prefixes)) + b"".join(str8(p) for p in prefixes)
    out += u16(len(ranges)) + b"".join(u32(a) + u32(b) + u8(p) for a, b, p in ranges)
    out += u32(len(explicit))
    prev = 0
    for cp, n in explicit:
        out += varint(cp - prev) + str8(n)
        prev = cp
    out += u16(len(aliases)) + b"".join(u32(cp) + str8(a) for cp, a in aliases)
    out += u16(len(seqs)) + b"".join(str8(n) + u8(len(s)) + b"".join(u32(c) for c in s) for n, s in seqs)
    # self-check of the rules against the host: name() for both views, lookup() of every name
    def rule_name(cp: int):
        for a, b, p in ranges:
            if a <= cp <= b:
                if p & 0x80:
                    return None
                if p == 0:
                    s = cp - SBASE
                    return prefixes[0] + jl[s // NCOUNT] + jv[(s % NCOUNT) // TCOUNT] + jt[s % TCOUNT]
                return prefixes[p] + "%04X" % cp
        return None
    table = dict(explicit)
    for cp in range(NCP):
        want = names[cp]
        got = table.get(cp) or rule_name(cp)
        check(got == want, "name rule fails at %04X: %r != %r" % (cp, got, want))
        old = O.name(chr(cp), None)
        check(old == (None if cat32[cp] == "Cn" else want), "3.2.0 name rule fails at %04X" % cp)
        if want is not None:
            check(U.lookup(want) == chr(cp) and U.lookup(want.lower()) == chr(cp), "lookup fails for " + want)
    stats = {"explicit": len(explicit), "ranges": len(ranges), "prefixes": len(prefixes), "aliases": len(aliases),
             "sequences": len(seqs)}
    return bytes(out), stats


# ---- main ------------------------------------------------------------------------------------------------------------

def default_ucd(version: str) -> Path:
    if os.environ.get("PYJVM_UCD"):
        return Path(os.environ["PYJVM_UCD"]) / version
    work = os.environ.get("PYJVM_WORK") or ("E:/pyjvm-work" if os.name == "nt" else "/mnt/e/pyjvm-work")
    return Path(work) / "ucd" / version


def generate(ucd_dir: Path, log=print) -> tuple[list[tuple[str, bytes]], dict]:
    version = U.unidata_version
    for f in ("NameAliases.txt", "NamedSequences.txt"):
        if not (ucd_dir / f).is_file():
            raise GenError("missing %s (Unicode %s alias files, lead pre-step P3): give --ucd or PYJVM_UCD" % (ucd_dir / f, version))
        head = (ucd_dir / f).read_text(encoding="utf-8").splitlines()[0]
        check(version in head, "%s is not the Unicode %s file: %r" % (ucd_dir / f, version, head))
    cur = {name: column(fn) for name, fn in prop_funcs(U).items()}
    old = {name: column(fn) for name, fn in prop_funcs(O).items()}
    log("properties read")
    ccc = [int(v) for v in cur["combining"]]
    # composition pairs: two-character canonical decompositions minus the exclusions (asked of the host)
    pairs: dict[tuple[int, int], int] = {}
    excluded = 0
    for cp in range(NCP):
        d = cur["decomposition"][cp]
        if not d or d.startswith("<") or len(d.split()) != 2:
            continue
        a, b = (int(x, 16) for x in d.split())
        c = chr(cp)
        if U.normalize("NFC", U.normalize("NFD", c)) == c:
            pairs[(a, b)] = cp
        else:
            excluded += 1
    lasts = {b for _, b in pairs}
    # 3.2.0 normalization corrections: where the model (with the 3.2.0 decomposition view) disagrees with the host
    corr: dict[int, int] = {}
    m_old = Model(ccc, old["decomposition"], pairs, corr)
    m_cur = Model(ccc, cur["decomposition"], pairs, {})
    for cp in range(NCP):
        if old["decomposition"][cp] or is_hangul(cp) or old["category"][cp] != "Cn" or cur["decomposition"][cp]:
            want = O.normalize("NFD", chr(cp))
            if "".join(map(chr, m_old.nfd([cp], False))) != want:
                check(len(want) == 1, "3.2.0 NFD of %04X is not one character" % cp)
                corr[cp] = ord(want)
    # the model must reproduce the host for every code point, in both views
    qc = []
    for cp in range(NCP):
        trivial = (not cur["decomposition"][cp] and not is_hangul(cp) and cp not in lasts
                   and not (VBASE <= cp < VBASE + VCOUNT) and not (TBASE < cp < TBASE + TCOUNT))
        hc = host_forms(U, cp)
        if trivial:
            check(hc == [chr(cp)] * 4, "unexpected normal form of %04X" % cp)
        else:
            check(forms(m_cur, cp) == hc, "normalization model differs from the host at %04X" % cp)
        if old["decomposition"][cp] or cp in corr or is_hangul(cp) or not trivial:
            check(forms(m_old, cp) == host_forms(O, cp), "3.2.0 normalization model differs at %04X" % cp)
        else:
            check(host_forms(O, cp) == [chr(cp)] * 4, "unexpected 3.2.0 normal form of %04X" % cp)
        # quick check (CPython's bit layout: NFD bits 0-1, NFKD 2-3, NFC 4-5, NFKC 6-7; YES 0, MAYBE 1, NO 2)
        maybe = cp in lasts or VBASE <= cp < VBASE + VCOUNT or TBASE < cp < TBASE + TCOUNT
        nfc, nfd, nfkc, nfkd = (h != chr(cp) for h in hc)
        bits = (2 if nfd else 0) | (2 if nfkd else 0) << 2 | (2 if nfc else (1 if maybe else 0)) << 4 \
            | (2 if nfkc else (1 if maybe else 0)) << 6
        for f, h in zip(FORMS, hc):
            check(U.is_normalized(f, chr(cp)) == (h == chr(cp)), "is_normalized differs at %04X" % cp)
        qc.append(str(bits))
    log("normalization checked")
    props = dict(cur)
    props["quickcheck"] = qc
    if HAS315:
        props["grapheme_cluster_break"] = column(U.grapheme_cluster_break)
        props["indic_conjunct_break"] = column(U.indic_conjunct_break)
        props["extended_pictographic"] = column(lambda c: str(int(U.extended_pictographic(c))))
        props["isxidstart"] = column(lambda c: str(int(U.isxidstart(c))))
        props["isxidcontinue"] = column(lambda c: str(int(U.isxidcontinue(c))))
    prop = u8(len(props)) + b"".join(encode_prop(n, c) for n, c in props.items())
    oldsec = u8(len(OLD_PROPS)) + b"".join(encode_runs(n, runs(cur[n], old[n])) for n in OLD_PROPS)
    comp = u32(len(pairs)) + b"".join(u32(a) + u32(b) + u32(c) for (a, b), c in sorted(pairs.items()))
    comp += u16(len(corr)) + b"".join(u32(a) + u32(b) for a, b in sorted(corr.items()))
    names, stats = names_section(version, ucd_dir, old["category"])
    log("names checked")
    sections = [("PROP", prop), ("OLD ", oldsec), ("COMP", comp), ("NAME", names)]
    if HAS315:
        blocks: list[list] = []
        for cp in range(NCP):
            b = U.block(chr(cp))
            if b == "No_Block":
                continue
            if blocks and blocks[-1][1] == cp - 1 and blocks[-1][2] == b:
                blocks[-1][1] = cp
            else:
                blocks.append([cp, cp, b])
        sections.append(("BLCK", u16(len(blocks)) + b"".join(u32(a) + u32(b) + str8(n) for a, b, n in blocks)))
        stats["blocks"] = len(blocks)
    stats.update(pairs=len(pairs), exclusions=excluded, corrections=len(corr))
    return sections, stats


def pack(version: str, sections: list[tuple[str, bytes]]) -> bytes:
    bodies = [zlib.compress(raw, 9) for _, raw in sections]
    head = MAGIC + str8(version) + u8(len(sections))
    offset = len(head) + 16 * len(sections)
    out = bytearray(head)
    for (tag, raw), body in zip(sections, bodies):
        out += tag.encode("ascii") + u32(offset) + u32(len(body)) + u32(len(raw))
        offset += len(body)
    for body in bodies:
        out += body
    return bytes(out)


def unpack(data: bytes) -> tuple[str, list[tuple[str, bytes]]]:
    check(data[:8] == MAGIC, "bad magic")
    n = data[8]
    version = data[9:9 + n].decode("ascii")
    pos = 9 + n
    count = data[pos]
    pos += 1
    sections = []
    for _ in range(count):
        tag = data[pos:pos + 4].decode("ascii")
        off, clen, rlen = struct.unpack(">III", data[pos + 4:pos + 16])
        pos += 16
        raw = zlib.decompress(data[off:off + clen])
        check(len(raw) == rlen, "raw length of " + tag)
        sections.append((tag, raw))
    return version, sections


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ucd", type=Path, help="folder with NameAliases.txt and NamedSequences.txt of this Unicode version")
    ap.add_argument("--out", type=Path, help="output file (default runtime/pyjvm315/runtime/ucd/ucd-<version>.bin)")
    ap.add_argument("--check", type=Path, help="compare FILE with what this interpreter generates; write nothing")
    args = ap.parse_args(argv)
    version = U.unidata_version
    ucd_dir = args.ucd or default_ucd(version)
    quiet = args.check is not None
    try:
        sections, stats = generate(ucd_dir, log=(lambda *_: None) if quiet else print)
    except GenError as e:
        print("unicodedata_gen: " + str(e), file=sys.stderr)
        return 2
    if args.check:
        got_version, got = unpack(args.check.read_bytes())
        if got_version != version or got != sections:
            diff = [t for (t, a), (_, b) in zip(sections, got) if a != b] if len(got) == len(sections) else "count"
            print("%s differs from the generator's output for Unicode %s (sections: %s)" % (args.check, version, diff),
                  file=sys.stderr)
            return 1
        return 0
    out = args.out or OUT_DIR / ("ucd-%s.bin" % version)
    out.parent.mkdir(parents=True, exist_ok=True)
    data = pack(version, sections)
    out.write_bytes(data)
    print("%s: %d bytes; %s" % (out, len(data), ", ".join("%s %d" % kv for kv in sorted(stats.items()))))
    for tag, raw in sections:
        print("  %s raw %d" % (tag, len(raw)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
