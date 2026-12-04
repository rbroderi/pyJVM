# Spike (g): initscr with an unusable TERM. argv[1] = raw (call initscr directly) | pre (the plan-1.6 setupterm pre-check first)
import os
import struct
import sys

import _cursesx as X

mode = sys.argv[1]


def err(s):
    os.write(2, (s + "\n").encode())


X.dl("libncursesw.so.6")
X.dl("libtinfo.so.6")
term = os.environ.get("TERM")
err("EVT mode %s TERM=%r" % (mode, term))
if mode == "pre":
    e = X.alloc(8)
    rc = X.call("setupterm", "i|pip", (term or "unknown").encode(), 1, e)
    code = struct.unpack("<i", X.peek(e, 4))[0]
    err("EVT setupterm rc=%d errret=%d" % (rc, code))
    if rc != 0:
        err("EVT pre-check failed -> would raise _curses.error('setupterm: could not find terminal'); initscr NOT called")
        raise SystemExit(0)
err("EVT calling initscr")
scr = X.call("initscr", "p|")
err("EVT initscr returned %s (reached only when the terminal is usable)" % bool(scr))
X.call("endwin", "i|")
