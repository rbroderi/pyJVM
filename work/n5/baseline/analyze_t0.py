# N5 t0: per-module counts (ok/FAIL/ERROR/skipped/other) for the CPython and pyJVM lanes, match/differ, and the differing ids.
# usage: python analyze_t0.py DIR module...   (DIR holds <module>.cpython.out and <module>.jvm.out)
import collections
import os
import sys

d = sys.argv[1]


def load(n, lane):
    r = {}
    p = os.path.join(d, "%s.%s.out" % (n, lane))
    if not os.path.exists(p):
        return r
    for line in open(p, encoding="utf-8", errors="replace"):
        if line.startswith("RESULT "):
            _, i, st = line.rstrip("\n").split(" ", 2)
            r[i] = st
    return r


def fmt(r):
    k = collections.Counter(r.values())
    other = {x: v for x, v in k.items() if x not in ("ok", "FAIL", "ERROR", "skipped")}
    return "%d ok/%d FAIL/%d ERROR/%d skipped%s (ids %d)" % (k["ok"], k["FAIL"], k["ERROR"], k["skipped"], " other=%s" % other if other else "", len(r))


for n in sys.argv[2:]:
    c, j = load(n, "cpython"), load(n, "jvm")
    ids = sorted(set(c) | set(j))
    diff = [i for i in ids if c.get(i) != j.get(i)]
    print("## %s: pyJVM %s | CPython %s | match %d of %d, differ %d" % (n, fmt(j), fmt(c), len(ids) - len(diff), len(ids), len(diff)))
    if "-q" not in sys.argv:
        for i in diff:
            print("  %s: CPython=%s pyJVM=%s" % (i, c.get(i), j.get(i)))
