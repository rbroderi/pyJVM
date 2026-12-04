# Spike (d): signal dispositions (sigaction through FFM) before and after initscr. argv[1] = nosig | sig | winch_before | winch_after
import os
import struct
import sys
import time

import _cursesx as X

variant = sys.argv[1]
rows = []
NAMES = {1: "HUP", 2: "INT", 3: "QUIT", 15: "TERM", 20: "TSTP", 28: "WINCH"}


def r(*a):
    rows.append(" ".join(str(x) for x in a))


def dispo(label):
    buf = X.alloc(152)
    out = []
    handlers = {}
    for n, nm in NAMES.items():
        X.poke(buf, b"\0" * 152)
        rc = X.call("sigaction", "i|ipp", n, 0, buf)
        raw = X.peek(buf, 152)
        h, = struct.unpack("<Q", raw[:8])
        handlers[n] = h
        fl, = struct.unpack("<i", raw[136:140])
        kind = "DFL" if h == 0 else "IGN" if h == 1 else "handler@%x" % h
        out.append("%s=%s/flags=%#x" % (nm, kind, fl))
        if rc != 0:
            out.append("rc%d" % rc)
    r(label, " ".join(out))
    return handlers


calls = []
try:
    if variant != "nosig":
        import signal
        r("signal imported; SIGINT py handler", signal.getsignal(signal.SIGINT), "SIGWINCH", signal.getsignal(signal.SIGWINCH))

        def h(s, f):
            calls.append(s)
    X.dl("libncursesw.so.6")
    X.dl("libtinfo.so.6")
    before = dispo("before initscr (%s)" % variant)
    if variant == "winch_before":
        signal.signal(signal.SIGWINCH, h)
        dispo("after signal.signal(SIGWINCH) (before initscr)")
    err = X.alloc(8)
    X.call("setupterm", "i|pip", b"xterm", 1, err)
    X.call("initscr", "p|")
    after = dispo("after initscr (%s)" % variant)
    r("changed by initscr:", [NAMES[n] for n in NAMES if before[n] != after[n]])
    if variant == "winch_after":
        signal.signal(signal.SIGWINCH, h)
        dispo("after signal.signal(SIGWINCH) (after initscr)")
    if variant in ("winch_before", "winch_after"):
        os.kill(os.getpid(), signal.SIGWINCH)
        t0 = time.time()
        while not calls and time.time() - t0 < 2:
            time.sleep(0.05)
        r("python handler ran for self-sent SIGWINCH:", calls)
    r("endwin", X.call("endwin", "i|"))
    dispo("after endwin")
except BaseException as e:
    r("EXC", type(e).__name__, e)
    try:
        X.call("endwin", "i|")
    except BaseException:
        pass
finally:
    print("\n===ROWS===")
    for x in rows:
        print("ROW", x)
    print("===END===")
    sys.stdout.flush()
