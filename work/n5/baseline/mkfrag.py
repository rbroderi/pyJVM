# Builds the per-module id listing for work/n5/baseline.md section (c): differing ids grouped by class, short names.
import collections
import os
import sys

d = sys.argv[1]
mods = sys.argv[2:]


def load(n, lane):
    r = {}
    for line in open(os.path.join(d, "%s.%s.out" % (n, lane)), encoding="utf-8", errors="replace"):
        if line.startswith("RESULT "):
            _, i, st = line.rstrip("\n").split(" ", 2)
            r[i] = st
    return r


def counts(r):
    k = collections.Counter(r.values())
    return "%d/%d/%d/%d" % (k["ok"], k["FAIL"], k["ERROR"], k["skipped"])


print("| module | pyJVM ok/FAIL/ERROR/skipped | CPython ok/FAIL/ERROR/skipped | ids | match | differ |")
print("|---|---|---|---|---|---|")
rows = {}
for n in mods:
    c, j = load(n, "cpython"), load(n, "jvm")
    ids = sorted(set(c) | set(j))
    diff = [i for i in ids if c.get(i) != j.get(i)]
    rows[n] = (c, j, diff)
    print("| `%s` | %s | %s | %d | %d | %d |" % (n, counts(j), counts(c), len(ids), len(ids) - len(diff), len(diff)))
print()
for n in mods:
    c, j, diff = rows[n]
    print("### %s: %d differing ids" % (n, len(diff)))
    if not diff:
        continue
    by = collections.OrderedDict()
    for i in diff:
        parts = i.split(".")
        mod, cls, meth = parts[1], parts[2], ".".join(parts[3:])
        by.setdefault((cls, c.get(i), j.get(i)), []).append(meth)
    for (cls, cs, js), ms in by.items():
        print("- `%s` (CPython %s, pyJVM %s), %d: %s" % (cls, cs, js, len(ms), ", ".join("`%s`" % m for m in ms)))
    print()
