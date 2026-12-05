# Spike (i), pyJVM side: 100,000 addch + one noutrefresh per 1,000. Three timings: Java loop (FFM+lock only), Python loop calling a
# window method of the sealed native class (the real call path), and, for the toolbox, the generic X.call path (not representative).
import os
import sys
import time

import probe_util as P
import _cursesx as X

P.begin()
try:
    X.dl("libncursesw.so.6")
    X.dl("libtinfo.so.6")
    e = X.alloc(8)
    X.call("setupterm", "i|pip", b"xterm", 1, e)
    scr = X.call("initscr", "p|")
    w = X.mkwin(scr)
    N = 100000
    for rep in range(3):
        ns = X.bench_loop(scr, N, 1000)
        P.out("java loop (mvwaddch + lock, no Python dispatch), rep %d: %.1f ms for %d calls = %.0f ns/call" % (rep, ns / 1e6, N, ns / N))
    for rep in range(3):
        t0 = time.perf_counter()
        for i in range(N):
            w.addch((i // 80) % 23, i % 80, 65 + (i & 15))
            if i % 1000 == 999:
                w.noutrefresh()
        dt = time.perf_counter() - t0
        P.out("python loop of w.addch(y, x, ch) + w.noutrefresh() per 1000, rep %d: %.1f ms = %.0f ns/call" % (rep, dt * 1000, dt / N * 1e9))
    t0 = time.perf_counter()
    for i in range(20000):
        X.call("mvwaddch", "i|piii", scr, (i // 80) % 24, i % 80, 65)
    dt = time.perf_counter() - t0
    P.out("generic X.call path (string-keyed handle, boxed args), 20000 calls: %.0f ns/call (not representative of the planned code)" % (dt / 20000 * 1e9))
    X.call("doupdate", "i|")
    X.call("endwin", "i|")
except BaseException as ex:
    P.out("EXC %s %s" % (type(ex).__name__, ex))
    try:
        X.call("endwin", "i|")
    except BaseException:
        pass
finally:
    P.end()
