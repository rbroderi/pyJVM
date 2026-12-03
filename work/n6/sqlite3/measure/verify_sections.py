"""verify_sections.py [measure dir]: the per-section probe outputs in ref/ (probe_A..J, one file each) against probe1's output
for the same OS and lane. Each probe starts with the same "version" line, which is dropped after the first; probe1 ends with
"done" (printed by section J). Prints, per OS and lane, whether the concatenation equals probe1 and every differing line."""
import difflib
import os
import re
import sys

# Not rows of the probe: stderr noise that ends up in the same file (ResourceWarnings of dropped connections, printed by
# the interpreter wherever the collection happens), and values that differ per run (addresses, temp directory names).
NOISE = re.compile(r"^(<sys>:0:|[A-Za-z]:.*probe_util\.py:\d+: ResourceWarning|ResourceWarning: Enable|  exec\()")
ADDR = re.compile(r"0x[0-9A-Fa-f]+")
TMP = re.compile(r"n6probe\w+")


WARN_LINE = re.compile(r"^\S.*:\d+: ResourceWarning: unclosed database")
WARN_ROW = re.compile(r" \| W ResourceWarning: unclosed database in <[^>]*>")


def norm(lines):
    out = []
    skip_source = False
    for l in lines:
        if skip_source and l.startswith("  "):
            skip_source = False
            continue
        skip_source = False
        if NOISE.match(l):
            continue
        if WARN_LINE.match(l):
            skip_source = True
            continue
        # which dropped connections are reported where depends on what earlier sections left for the collector
        l = WARN_ROW.sub("", TMP.sub("n6probeTMP", ADDR.sub("0xADDR", l)))
        out.append(l)
    return out


here = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
bad = 0
for osn in ("win", "lin"):
    for lane in ("313", "314", "315"):
        parts = []
        for s in "ABCDEFGHIJ":
            p = os.path.join(here, "ref", "probe_%s-%s-%s.txt" % (s, osn, lane))
            lines = open(p, encoding="utf-8", errors="replace").read().replace("\r", "").splitlines()
            parts.append(lines if s == "A" else [l for l in lines if not l.startswith("version ")])
        got = norm([l for part in parts for l in part])
        want = norm(open(os.path.join(here, "probe1-%s-%s.txt" % (osn, lane)), encoding="utf-8", errors="replace").read().replace("\r", "").splitlines())
        diff = [l for l in difflib.unified_diff(want, got, lineterm="", n=0) if not l.startswith(("---", "+++", "@@"))]
        print("%s %s: probe1 %d rows, sections %d rows, differing %d" % (osn, lane, len(want), len(got), len(diff)))
        for l in diff:
            print("   ", l[:300].encode("ascii", "backslashreplace").decode())
        bad += len(diff)
print("total differing lines:", bad)
