# SPDX-License-Identifier: GPL-3.0-or-later
# CPython `-X importtime -c "import ctypes"` for comparison with pyJVM's first import (ticket 2).
# usage: <driver python> importtime.py <out-dir> <python-313> <python-314> <python-315>
# Writes importtime-<os>-<lane>.txt: the ctypes-related rows of the best of 5 runs (microseconds: self, cumulative).
import os
import subprocess
import sys

out_dir = sys.argv[1]
osname = "win" if os.name == "nt" else "linux"
for exe in sys.argv[2:]:
    lane = subprocess.run([exe, "-c", "import sys;print('%d%d' % sys.version_info[:2])"], capture_output=True, text=True, timeout=60).stdout.strip()
    best = None
    for _ in range(5):
        r = subprocess.run([exe, "-X", "importtime", "-c", "import ctypes"], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        rows = [l for l in r.stderr.splitlines() if "|" in l and "ctypes" in l.split("|")[-1]]
        total = 0
        for l in rows:
            if l.split("|")[-1].strip() == "ctypes":
                total = int(l.split("|")[1])
        if best is None or total < best[0]:
            best = (total, rows)
    with open(os.path.join(out_dir, "importtime-%s-%s.txt" % (osname, lane)), "w", encoding="utf-8", newline="\n") as f:
        f.write("# python -X importtime -c 'import ctypes', best of 5, %s %s (import time: self [us] | cumulative | imported package)\n" % (osname, lane))
        f.write("\n".join(best[1]) + "\n")
    print(osname, lane, "ctypes cumulative us:", best[0])
