# Spike (i), CPython side (run by the lane interpreter under setsid -w, private pty prologue): the same loop with the real _curses.
import os
import sys
import time

import probe_util as P

P.begin()
try:
    import curses

    scr = curses.initscr()
    N = 100000
    for rep in range(3):
        t0 = time.perf_counter()
        for i in range(N):
            scr.addch((i // 80) % 23, i % 80, 65 + (i & 15))
            if i % 1000 == 999:
                scr.noutrefresh()
        dt = time.perf_counter() - t0
        P.out("CPython %s.%s python loop of scr.addch(y, x, ch) + scr.noutrefresh() per 1000, rep %d: %.1f ms = %.0f ns/call" % (sys.version_info[0], sys.version_info[1], rep, dt * 1000, dt / N * 1e9))
    curses.doupdate()
    curses.endwin()
except BaseException as ex:
    P.out("EXC %s %s" % (type(ex).__name__, ex))
finally:
    P.end()
