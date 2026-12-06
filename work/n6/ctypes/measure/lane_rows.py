# SPDX-License-Identifier: GPL-3.0-or-later
# Builds lane_rows.tsv: every probe/error row whose result differs between the lanes 3.13, 3.14, 3.15 on the same OS.
# usage: <python> lane_rows.py <measure-dir>      (reads probe_X.<os>-<lane>.out and errors-<os>-<lane>.tsv there)
# The "cause" column is filled from causes.tsv (regex on the row label -> CPython source reference); rows with no entry
# there say "UNEXPLAINED" so that a reviewer sees them.
import os
import re
import sys

root = sys.argv[1]
LANES = ("313", "314", "315")
causes = []
cpath = os.path.join(root, "causes.tsv")
if os.path.exists(cpath):
    for line in open(cpath, encoding="utf-8"):
        line = line.rstrip("\n")
        if line and not line.startswith("#"):
            pat, cause = line.split("\t", 1)
            causes.append((re.compile(pat), cause))


def load(path):
    rows = {}
    if not os.path.exists(path):
        return rows
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith("#") or line.startswith("==") or "\t" not in line:
            continue
        label, value = line.split("\t", 1)
        rows[label] = value
    return rows


out = ["file\tos\trow\t3.13\t3.14\t3.15\tcause"]
count = 0
for osname in ("win", "linux"):
    names = ["probe_%s" % p for p in "ABCDEFGH"] + ["errors"]
    for name in names:
        data = {}
        for lane in LANES:
            if name == "errors":
                data[lane] = load(os.path.join(root, "errors-%s-%s.tsv" % (osname, lane)))
            else:
                data[lane] = load(os.path.join(root, "%s.%s-%s.out" % (name, osname, lane)))
        labels = []
        for lane in LANES:
            for k in data[lane]:
                if k not in labels:
                    labels.append(k)
        for label in labels:
            vals = [data[lane].get(label, "<row absent>") for lane in LANES]
            if len(set(vals)) > 1:
                cause = "UNEXPLAINED"
                for pat, text in causes:
                    if pat.search(label) or pat.search(name + ":" + label):
                        cause = text
                        break
                out.append("\t".join([name, osname, label] + [v[:160] for v in vals] + [cause]))
                count += 1
open(os.path.join(root, "lane_rows.tsv"), "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
print("rows differing between lanes:", count, "unexplained:", sum(1 for r in out if r.endswith("UNEXPLAINED")))
