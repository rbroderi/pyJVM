# SPDX-License-Identifier: GPL-3.0-or-later
"""Exhaustive CJK codec check: the running CPython against runtime/pyjvm315/runtime/CjkCodec.java.

Usage: python tools/cjk_check.py [--dump DIR] [--work DIR] [codec ...]      (run it under each lane's interpreter)

Both sides sweep the same domains and print a SHA-256 per sweep ("dec", "enc"); any difference is reported, and with
--dump the lines of both sides are written for diffing. Needs javac on PATH. --work DIR is where the temporary
directory (classes, inputs file) is made (default: the system temporary directory).

The stateless codecs and hz: both sides enumerate the domains (see tools/CjkCheck.java for their definition).
The ISO-2022 codecs (inputs-file protocol): the domain is defined here only. This side writes every input as a line
"<mode> <payload>" into an inputs file, computes the running CPython's result for it, and runs
"CjkCheck <codec> --inputs FILE [--trunc16] [DUMP]", which reads the same file. A result line is
"<mode> <payload> <result>". Modes (payload: bytes as hex for d/r/n, code points as dot-separated hex for e/q/f):
  d  bytes.decode(codec) strict              -> "o" + code points (comma-separated hex) | error
  r  bytes.decode(codec, "replace")          -> "o" + code points | error
  n  a fresh incremental decoder, decode(data) (not final) -> "o<code points>|<pending hex>|<state hex>" | error
  e  str.encode(codec) strict                -> bytes hex | error
  q  str.encode(codec, "replace")            -> bytes hex | error
  f  a fresh incremental encoder, encode(s) (not final)    -> "<bytes hex>|<getstate() hex>" | error
An error is "e<start>,<end>,<k>" (k: i incomplete, c illegal, p pending buffer overflow) or "x" (RuntimeError, the
codec's internal error). --trunc16 is passed when the running CPython is 3.13 (plan 3.5).
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cjk_gen  # noqa: E402
import cjk_tables  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RT = ROOT / "runtime" / "pyjvm315" / "runtime"
FOURTH = [0x2F, 0x30, 0x31, 0x32, 0x33, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0x3A, 0x7F, 0x80, 0xFF]


def dec_line(name: str, d: bytes) -> tuple[str, str]:
    try:
        r = "o" + ",".join("%x" % ord(c) for c in d.decode(name))
        inc = False
    except UnicodeDecodeError as e:
        inc = e.reason == cjk_gen.INCOMPLETE
        r = "e%d,%d,%s" % (e.start, e.end, "i" if inc else "c")
    return d.hex() + " " + r, inc


def decode_lines(name: str):
    for a in range(256):
        yield dec_line(name, bytes([a]))[0]
    for a in range(256):
        for b in range(256):
            yield dec_line(name, bytes([a, b]))[0]
    three = []
    for a in range(256):
        for b in range(256):
            if not dec_line(name, bytes([a, b]))[1]:
                continue
            for c in range(256):
                line, inc = dec_line(name, bytes([a, b, c]))
                yield line
                if inc:
                    three.append((a, b, c))
    for a, b, c in three:
        for x in FOURTH:
            yield dec_line(name, bytes([a, b, c, x]))[0]
    if name == "hz":        # inside a ~{ ... } run
        for a in range(256):
            yield dec_line(name, b"~{" + bytes([a]))[0]
        for a in range(256):
            for b in range(256):
                yield dec_line(name, b"~{" + bytes([a, b]))[0]
    if name == "euc_kr":    # the eight-byte Hangul make-up sequences
        l, f = 0xA4, 0xD4
        for x in range(0xA0, 256):
            for y in range(0xA0, 256):
                for z in range(0xA0, 256):
                    yield dec_line(name, bytes([l, f, l, x, l, y, l, z]))[0]
        base = [l, f, l, 0xA1, l, 0xBF, l, 0xA1]
        for mark in range(-1, 3):
            b = list(base)
            if mark >= 0:
                b[2 + 2 * mark] = 0xA5
            for k in range(2, 9):
                yield dec_line(name, bytes(b[:k]))[0]


def enc_line(name: str, s: str) -> str:
    try:
        return s.encode(name).hex()
    except UnicodeEncodeError as e:
        return "e%d,%d" % (e.start, e.end)


def encode_lines(name: str, table: dict | None):
    for cp in range(0x110000):
        yield "%x %s" % (cp, enc_line(name, chr(cp)))
    if name == "hz":
        for cp in range(0x110000):
            c = chr(cp)
            for s in (c + "a", "a" + c, c + c):
                yield "s%s %s" % ("".join("%x." % ord(x) for x in s), enc_line(name, s))
    if table:
        firsts, seconds = [], []
        for a, b in table["pairs"]:
            if a not in firsts:
                firsts.append(a)
            if b not in seconds:
                seconds.append(b)
        for a in firsts:
            A = chr(a)
            high = [b + 0x10000 for b in seconds] + [0x10000, 0x20000]      # followers above U+FFFF (plan 3.5)
            strs = [A + chr(b) for b in seconds + [0x41, 0x3042, a] + high] + [A, "A" + A, A + "ÿ"]
            for s in strs:
                yield "s%s %s" % ("".join("%x." % ord(c) for c in s), enc_line(name, s))


# ---------------------------------------------------------------------------------------------------------------------
# ISO-2022 codecs: the inputs-file protocol (plan 3.6)
# ---------------------------------------------------------------------------------------------------------------------
ESC = b"\x1b"
NO_SHIFT, USE_G2, USE_JISX0208_EXT = 1, 2, 4
SET16 = bytes([0x00, 0x0A, 0x0E, 0x0F, 0x1B, 0x20, 0x21, 0x30, 0x41, 0x5C, 0x7E, 0x7F, 0x80, 0xA1, 0xFE, 0xFF])
REASONS = {cjk_gen.INCOMPLETE: "i", cjk_gen.ILLEGAL: "c", "pending buffer overflow": "p"}


def _cps(s: str) -> str:
    return ",".join("%x" % ord(c) for c in s)


def _err(e: UnicodeError) -> str:
    return "e%d,%d,%s" % (e.start, e.end, REASONS.get(e.reason, "?"))


def iso_prefixes(cfg: dict) -> list:
    """Every accepted designation escape of a codec (plan 3.2), from its iso2022.bin record; with SO/SI active also
    each escape followed by SO and by SO 30 21 SI (and SO, SO 30 21 SI alone)."""
    g2, ext = cfg["flags"] & USE_G2, cfg["flags"] & USE_JISX0208_EXT
    forms = [ESC + b"(B", ESC + b")B"] + ([ESC + b".B"] if g2 else [])
    for d in cfg["designations"]:
        f = bytes([d["mark"] & 0x7F])
        if d["width"] == 1:
            forms += [ESC + b"(" + f, ESC + b")" + f] + ([ESC + b"." + f] if g2 else [])
        else:
            forms += [ESC + b"$" + f, ESC + b"$(" + f, ESC + b"$)" + f]
    if ext:
        forms.append(ESC + b"&@" + ESC + b"$B")
    forms = list(dict.fromkeys(forms))
    if not cfg["flags"] & NO_SHIFT:
        forms += [p + t for t in (b"\x0e", b"\x0e\x30\x21\x0f") for p in [b""] + forms]
    return forms


def iso_decode_inputs(name: str, cfg: dict):
    for a in range(256):
        yield bytes([a])
    for a in range(256):
        for b in range(256):
            yield bytes([a, b])
    for head in (ESC, ESC + b"$", ESC + b"&@"):
        for a in range(256):
            for b in range(256):
                yield head + bytes([a, b])
    for a in range(256):
        yield ESC + b"&@" + ESC + b"$" + bytes([a])
    for k in range(21):
        yield ESC + b"$" + b"1" * k
        yield ESC + b"$" + b"1" * k + b"B"
    for a in range(256):
        for b in range(256):
            yield ESC + b"x" + bytes([a, b])
    for p in iso_prefixes(cfg):
        for a in range(256):
            d = p + bytes([a])
            yield d
            try:
                d.decode(name)
                inc = False
            except UnicodeDecodeError as e:
                inc = e.reason == cjk_gen.INCOMPLETE
            except RuntimeError:
                inc = False
            for b in range(256):
                yield d + bytes([b])
            if inc:
                for b in SET16:
                    for c in SET16:
                        yield d + bytes([b, c])
    if cfg["flags"] & USE_G2:       # the single shift: G2 holding nothing / ISO 8859-1 / ISO 8859-7 / ASCII / JIS X 0201 Roman
        for g in (b"", ESC + b".A", ESC + b".F", ESC + b".B", ESC + b".J"):
            yield g + ESC + b"N"
            for a in range(256):
                yield g + ESC + b"N" + bytes([a])
                for b in range(256):
                    yield g + ESC + b"N" + bytes([a, b])


def _mixed() -> list:
    """2000 fixed mixed strings (seeded) over ASCII, controls, mapped and unmapped characters of every class."""
    import random
    pool = ["a", "Z", " ", "\n", "\r", "\x00", "\x0e", "\x0f", "\x1b", "~", "\\", "\x7f", "\x80", "\xa5", "\xe9", "\xff",
            "‾", "あ", "カ", "゚", "가", "丂", "亜", "啊", "ｱ", "＼", "∥",
            "æ", "̀", "\ud800", "\udc80", "\U0001f600", "\U00020089", "　", "№", "￿"]
    rnd = random.Random(20261202)
    return ["".join(rnd.choice(pool) for _ in range(rnd.randint(1, 12))) for _ in range(2000)]


def iso_lines(name: str, cfg: dict, inputs):
    """Write the inputs file lines to ``inputs`` and yield (sweep, result line) for every input."""
    import codecs
    dec_cls, enc_cls = codecs.getincrementaldecoder(name), codecs.getincrementalencoder(name)

    def dec(d: bytes, errors: str) -> str:
        try:
            return "o" + _cps(d.decode(name, errors))
        except UnicodeDecodeError as e:
            return _err(e)
        except RuntimeError:
            return "x"

    def dec_n(d: bytes) -> str:
        o = dec_cls()
        try:
            t = o.decode(d)
        except UnicodeDecodeError as e:
            return _err(e)
        except RuntimeError:
            return "x"
        p, s = o.getstate()
        return "o%s|%s|%x" % (_cps(t), p.hex(), s)

    def enc(s: str, errors: str) -> str:
        try:
            return s.encode(name, errors).hex()
        except UnicodeEncodeError as e:
            return _err(e)
        except RuntimeError:
            return "x"

    def enc_f(s: str) -> str:
        o = enc_cls()
        try:
            b = o.encode(s)
        except UnicodeEncodeError as e:
            return _err(e)
        except RuntimeError:
            return "x"
        return "%s|%x" % (b.hex(), o.getstate())

    def put(mode: str, payload: str, result: str):
        inputs.write(mode + " " + payload + "\n")
        return mode + " " + payload + " " + result

    for d in iso_decode_inputs(name, cfg):
        h = d.hex()
        yield "dec", put("d", h, dec(d, "strict"))
        yield "dec", put("r", h, dec(d, "replace"))
        yield "dec", put("n", h, dec_n(d))
    X = "가" if name in ("iso2022_kr", "iso2022_jp_2") else "あ"
    for cp in range(0x110000):
        c = chr(cp)
        p = "%x" % cp
        yield "enc", put("e", p, enc(c, "strict"))
        yield "enc", put("f", p, enc_f(c))
    for cp in range(0x110000):
        c = chr(cp)
        for s in (X + c, c + "a", c + c):
            yield "enc", put("e", ".".join("%x" % ord(x) for x in s), enc(s, "strict"))
    bodies = list(dict.fromkeys(p[0] for p in cfg["pairenc"]))
    mods = list(dict.fromkeys(p[1] for p in cfg["pairenc"]))
    for x in bodies:     # pairs (plan 3.5, 3.6): each body alone and before every kind of follower, incl. above U+FFFF
        follows = mods + [m + 0x10000 for m in mods] + [0, 0x10000, 0x20000, 0x61, 0x3042, x, 0x1F600, 0xD800]
        for s in [chr(x)] + [chr(x) + chr(y) for y in follows]:
            p = ".".join("%x" % ord(t) for t in s)
            yield "enc", put("e", p, enc(s, "strict"))
            yield "enc", put("f", p, enc_f(s))
            yield "enc", put("q", p, enc(s, "replace"))
    for s in _mixed():
        yield "enc", put("q", ".".join("%x" % ord(x) for x in s), enc(s, "replace"))


def check_iso(n: str, work: Path, dump: Path | None) -> tuple[bool, dict, dict]:
    cfg = cjk_tables.parse_iso2022((RT / "cjk" / "iso2022.bin").read_bytes())["codecs"][n]
    inp = work / f"{n}.inputs.txt"
    hs = {"dec": hashlib.sha256(), "enc": hashlib.sha256()}
    f = open(dump / f"{n}.py.txt", "w", encoding="utf-8", newline="\n") if dump else None
    with open(inp, "w", encoding="ascii", newline="\n") as inputs:
        for which, line in iso_lines(n, cfg, inputs):
            hs[which].update((line + "\n").encode())
            if f:
                f.write(line + "\n")
    if f:
        f.close()
    res = {k: v.hexdigest() for k, v in hs.items()}
    cmd = ["java", "-cp", str(work), "pyjvm315.runtime.CjkCheck", n, "--inputs", str(inp)]
    if sys.version_info < (3, 14):
        cmd.append("--trunc16")
    if dump:
        cmd.append(str(dump / f"{n}.java.txt"))
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.split()
    inp.unlink()
    jres = dict(zip(out[::2], out[1::2]))
    return jres == res, res, jres


def main() -> int:
    args = sys.argv[1:]
    dump = base = None
    while args[:1] in (["--dump"], ["--work"]):
        if args[0] == "--dump":
            dump = Path(args[1]); dump.mkdir(parents=True, exist_ok=True)
        else:
            base = args[1]
        args = args[2:]
    names = args or cjk_gen.STATELESS
    work = Path(tempfile.mkdtemp(prefix="cjkcheck", dir=base))
    try:
        subprocess.run(["javac", "-d", str(work), str(RT / "CjkCodec.java"), str(RT / "CjkStateful.java"),
                        str(RT / "CjkIso2022.java"), str(ROOT / "tools" / "CjkCheck.java")], check=True)
        shutil.copytree(RT / "cjk", work / "pyjvm315" / "runtime" / "cjk")
        bad = 0
        for n in names:
            if n.startswith("iso2022"):
                ok, res, jres = check_iso(n, work, dump)
                bad += not ok
                print(f"{n}: {'OK' if ok else 'DIFFERENT ' + str({k: (res[k][:8], jres.get(k, '')[:8]) for k in res if res[k] != jres.get(k)})}", flush=True)
                continue
            table = cjk_tables.parse((RT / "cjk" / f"{n}.bin").read_bytes()) if n in cjk_gen.STATELESS else None
            res = {}
            for which, gen in (("dec", decode_lines(n)), ("enc", encode_lines(n, table))):
                h = hashlib.sha256()
                f = open(dump / f"{n}.py.{which}.txt", "w", encoding="utf-8", newline="\n") if dump else None
                for line in gen:
                    h.update((line + "\n").encode())
                    if f:
                        f.write(line + "\n")
                if f:
                    f.close()
                res[which] = h.hexdigest()
            cmd = ["java", "-cp", str(work), "pyjvm315.runtime.CjkCheck", n] + (["--trunc16"] if sys.version_info < (3, 14) else [])
            cmd += [str(dump / f"{n}.java")] if dump else []
            out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.split()
            jres = dict(zip(out[::2], out[1::2]))
            ok = jres == res
            bad += not ok
            print(f"{n}: {'OK' if ok else 'DIFFERENT ' + str({k: (res[k][:8], jres.get(k, '')[:8]) for k in res if res[k] != jres.get(k)})}", flush=True)
        return 1 if bad else 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
