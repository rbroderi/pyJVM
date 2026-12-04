import re
import sys

for f in sys.argv[1:]:
    lane = None
    for line in open(f, encoding="utf-8", errors="replace"):
        if line.startswith("==="):
            lane = line.split()[1]
        if line.startswith("JVM:"):
            s = eval(line[4:].strip())
            rows = [r for r in s.split("\n") if r]
            bad = [r for r in rows if not r.endswith("LookupError: no such codec is supported.")]
            print(f, lane, "rows", len(rows), "LookupError", len(rows) - len(bad), "other", bad)
