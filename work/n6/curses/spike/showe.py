# showe.py LOGDIR: EVT / ROW lines of the e-* logs, with the SIGINT latency computed from the .t0 file
import glob
import os
import re
import sys

d = sys.argv[1]
for p in sorted(glob.glob(os.path.join(d, "e*.log"))):
    name = os.path.basename(p)[:-4]
    data = open(p, "rb").read().decode("utf-8", "replace")
    print("==", name, "(%d bytes)" % len(data.encode()))
    rcf = p[:-4] + ".rc"
    print("   rc:", open(rcf).read().strip())
    evs = []
    for line in re.split(r"[\r\n]+", data):
        m = re.search(r"(EVT .*|ROW .*|EXC .*|eof getch.*|resize.*|thread_.*|  draw.*|  feed.*|LINES COLS.*)", line)
        if m and not line.startswith("\x1b[?") and "t_getch" not in m.group(1)[:0]:
            print("   ", m.group(1)[:200])
            evs.append(m.group(1))
    t0f = p[:-4] + ".t0"
    if os.path.exists(t0f) and name in ("e-intA", "e-intB"):
        t0 = float(open(t0f).read())
        for e in evs:
            m = re.match(r"EVT KeyboardInterrupt at ([\d.]+)", e)
            if m:
                print("    SIGINT sent no earlier than t0+4 = %.2f; KeyboardInterrupt at %s: upper bound on latency %.2fs" % (t0 + 4, m.group(1), float(m.group(1)) - (t0 + 4)))
