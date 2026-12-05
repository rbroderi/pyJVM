# SPDX-License-Identifier: GPL-3.0-or-later
"""spotcheck_errnames.py REF_DIR: per lane, take the first 20 distinct `_curses.error` / `_curses_panel.error` texts of the
probe outputs that name a C function ("name() returned ..."), and check that the name occurs in errnames-31x.tsv.
Prints one line per lane: how many of the 20 were found, and the ones that were not."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PAT = re.compile(r" !! _curses(?:_panel)?\.error: (\w+)\(\)(?: \(called by (\w+)\(\)\))? returned")

for lane in ("313", "314", "315"):
    with open(os.path.join(HERE, "errnames-%s.tsv" % lane), encoding="utf-8") as f:
        table = f.read()
    seen = {}
    for probe in "ABCDEFG":
        with open("%s/probe_%s-lin-%s.txt" % (sys.argv[1], probe, lane), encoding="utf-8") as f:
            for line in f:
                m = PAT.search(line)
                if m and (m.group(1), m.group(2)) not in seen:
                    seen[(m.group(1), m.group(2))] = line.split(" !! ")[0]
    picked = list(seen.items())[:20]
    bad = [(k, v) for k, v in picked if k[0] not in table]
    print("lane %s: distinct named texts %d, checked %d, found %d, not found %s" % (lane, len(seen), len(picked), len(picked) - len(bad), bad))
