# Compares the _socket integer tables of the three m1 outputs (no sockets, reads text files only).
import re, sys, os
d = os.path.dirname(os.path.abspath(__file__))
t = {}
for v in ("313", "314", "315"):
    t[v] = dict((m.group(1), int(m.group(2))) for m in re.finditer(r"^  INT (\w+) (-?\d+)$", open(os.path.join(d, "m1-%s.txt" % v)).read(), re.M))
    print(v, len(t[v]), "sum", sum(t[v].values()))
for a, b in (("313", "314"), ("314", "315")):
    print(a, "->", b, "removed", sorted(set(t[a]) - set(t[b])), "changed", sorted(n for n in t[a] if n in t[b] and t[a][n] != t[b][n]))
    print("   added", sorted(set(t[b]) - set(t[a])))
fam = sorted((n, x) for n, x in t["315"].items() if n.startswith("AF_"))
print("AF_", fam)
print("SOCK_", sorted((n, x) for n, x in t["315"].items() if n.startswith("SOCK_")))
print("big values", sorted((n, x) for n, x in t["315"].items() if abs(x) >= 2**31))
print("negative", sorted((n, x) for n, x in t["315"].items() if x < 0))
pref = {}
for n in t["315"]: pref[n.split("_")[0]] = pref.get(n.split("_")[0], 0) + 1
print("prefix counts", sorted(pref.items(), key=lambda kv: -kv[1]))
