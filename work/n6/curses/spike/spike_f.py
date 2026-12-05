# Spike (f): exit paths after initscr. argv[1] scenario, argv[2] = L (register the late endwin step) or N (not)
import atexit
import os
import sys
import threading
import time

import _cursesx as X

scen, late = sys.argv[1], sys.argv[2] == "L"


def c(name, sig, *a):
    return X.call(name, sig, *a)


def err(s):
    os.write(2, (s + "\n").encode())


X.dl("libncursesw.so.6")
X.dl("libtinfo.so.6")
e = X.alloc(8)
c("setupterm", "i|pip", b"xterm", 1, e)
scr = c("initscr", "p|")
c("cbreak", "i|")
c("noecho", "i|")
c("keypad", "i|pi", scr, 1)
if late:
    X.late_endwin()
atexit.register(lambda: err("EVT atexit callback ran"))
err("EVT READY %s %s" % (scen, "late-step-registered" if late else "no-late-step"))

if scen == "uncaught":
    raise RuntimeError("boom")
elif scen == "exit_main":
    sys.exit(5)
elif scen == "exit_thread":
    def t():
        time.sleep(1.0)
        err("EVT thread calls sys.exit(3)")
        sys.exit(3)
    threading.Thread(target=t).start()
    c("wtimeout", "v|pi", scr, 3000)
    k = X.getch(scr, 0)
    err("EVT main getch returned %s after the thread's sys.exit; main ends normally" % k)
elif scen == "exit_main_lockheld":
    def t():
        X.lock()
        err("EVT thread holds the curses lock")
        time.sleep(30)
    th = threading.Thread(target=t, daemon=True)
    th.start()
    time.sleep(0.5)
    sys.exit(0)
elif scen in ("sigterm", "sigterm_py"):
    if scen == "sigterm_py":
        import signal

        def h(s, f):
            err("EVT python SIGTERM handler -> sys.exit(7)")
            sys.exit(7)
        signal.signal(signal.SIGTERM, h)
    k = X.getch(scr, 0)     # unlimited: waits for the signal
    err("EVT getch returned %s (unexpected)" % k)
