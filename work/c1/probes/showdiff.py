# SPDX-License-Identifier: GPL-3.0-or-later
"""Print the conformance JSON of a probe as a line diff: CPython line, then the pyJVM line, for lines that differ."""
import ast
import json
import re
import sys

text = open(sys.argv[1], encoding="utf-8").read()
data = json.loads(text[text.index("{"):])


def key(line):
    return line.split(" ->", 1)[0]


for r in data["results"]:
    print("=====", r["name"], r["status"])
    detail = r.get("detail") or ""
    m = re.search(r"CPython: (?P<py>'.*?'|\".*?\")\nJVM:     (?P<jvm>'.*?'|\".*?\")\nJVM stderr: (?P<err>.*)\Z", detail, re.S)
    if not m:
        print(detail[:3000])
        continue
    py = ast.literal_eval(m.group("py")).splitlines()
    jvm = ast.literal_eval(m.group("jvm")).splitlines()
    err = m.group("err")
    jmap = {}
    for line in jvm:
        jmap.setdefault(key(line), []).append(line)
    same = 0
    for line in py:
        k = key(line)
        got = jmap.get(k, [])
        if line in got:
            same += 1
            continue
        print("C:", line)
        for g in got or ["<missing>"]:
            print("J:", g)
    pykeys = {key(p) for p in py}
    extra = [l for l in jvm if key(l) not in pykeys]
    print("same lines:", same, "of", len(py), "| pyJVM-only lines:", len(extra))
    for l in extra[:40]:
        print("J+", l)
    print("STDERR tail:", err[-700:])
