# Spike (e): the slice loop of plan 1.7 under pyJVM. argv[1] = intA | intB | eof | resize_nosig | resize_sig | thread_sliced | thread_blocking
import os
import sys
import time

import _cursesx as X

scen = sys.argv[1]


def c(name, sig, *a):
    return X.call(name, sig, *a)


def evt(*a):
    sys.stdout.write("EVT " + " ".join(str(x) for x in a) + "\n")
    sys.stdout.flush()


def start_curses():
    X.dl("libncursesw.so.6")
    X.dl("libtinfo.so.6")
    err = X.alloc(8)
    c("setupterm", "i|pip", b"xterm", 1, err)
    scr = c("initscr", "p|")
    c("cbreak", "i|")
    c("noecho", "i|")
    c("keypad", "i|pi", scr, 1)
    return scr


if scen in ("intA", "intB", "intB_self"):
    import signal
    if scen != "intA":
        signal.signal(signal.SIGINT, signal.default_int_handler)
    scr = start_curses()
    if scen == "intB_self":
        import threading

        def killer():
            time.sleep(1.0)
            evt("kill(self, SIGINT) at", time.time())
            os.kill(os.getpid(), 2)
        threading.Thread(target=killer, daemon=True).start()
    evt("READY scen", scen, "t_getch_start", time.time())
    try:
        k = X.getch(scr, 0)
        evt("getch returned", k, "at", time.time())
    except KeyboardInterrupt:
        evt("KeyboardInterrupt at", time.time())
    finally:
        evt("endwin", c("endwin", "i|"))
    evt("slices", X.slices())
else:
    import probe_util as P
    P.begin()
    rows = P.out
    try:
        if scen.startswith("resize_sig"):
            import signal
        scr = start_curses()
        if scen == "eof":
            P._ST["stop"].set()
            P._ST["t"].join(2)
            os.close(P._ST["m"])
            P._ST["m"] = os.open("/dev/null", os.O_RDONLY)   # end() closes it
            for i in range(2):
                s0, cpu0, t0 = X.slices(), time.process_time(), time.time()
                k = X.getch(scr, 0)
                dt, dcpu, ds = time.time() - t0, time.process_time() - cpu0, X.slices() - s0
                rows("eof getch #%d: returned %s in %.3fs, process cpu %.3fs, wgetch calls %d" % (i + 1, k, dt, dcpu, ds))
            # for contrast: a window timeout of 300 ms after EOF still returns at once
            c("wtimeout", "v|pi", scr, 300)
            t0 = time.time()
            k = X.getch(scr, 0)
            rows("eof getch with wtimeout(300): returned %s in %.3fs" % (k, time.time() - t0))
        elif scen.startswith("resize"):
            import termios
            c("wtimeout", "v|pi", scr, 2000)
            termios.tcsetwinsize(P._ST["s"], (30, 100))
            # SIGWINCH to our own pid only, through libc kill(2) (pyJVM's os.kill(own pid) is an in-process emulation: no OS signal)
            rows("libc kill(getpid, SIGWINCH) -> %s" % X.call("kill", "i|ii", X.call("getpid", "i|"), 28))
            t0 = time.time()
            k = X.getch(scr, 0)
            rows("%s: getch after tcsetwinsize(30,100) + SIGWINCH: %s (KEY_RESIZE is 410) in %.3fs" % (scen, k, time.time() - t0))
            import struct
            ti = X.dl("libtinfo.so.6")
            rows("LINES COLS now %s" % (struct.unpack("<ii", X.peek(X.sym("LINES"), 4) + X.peek(X.sym("COLS"), 4)),))
        elif scen.startswith("thread"):
            import threading
            lat = []
            T0 = time.time()

            def worker():
                time.sleep(0.5)
                for i in range(3):
                    t1 = time.time()
                    X.call("mvwaddwstr", "i|piip", scr, 3 + i, 0, ("draw %d" % i).encode("utf-32-le") + b"\0\0\0\0")
                    X.call("wnoutrefresh", "i|p", scr)
                    X.call("doupdate", "i|")
                    lat.append("draw%d started %.2fs took %.3fs" % (i, t1 - T0, time.time() - t1))
                    time.sleep(0.3)

            def feeder():
                time.sleep(2.5)
                lat.append("feed key at %.2fs" % (time.time() - T0))
                P.feed(b"x")

            th = threading.Thread(target=worker)
            th.start()
            threading.Thread(target=feeder, daemon=True).start()
            if scen == "thread_sliced":
                k = X.getch(scr, 0)
            else:
                k = c("wgetch", "i|p", scr)    # one blocking library call under the lock
            rows("%s: main getch returned %s (x is 120) at %.2fs" % (scen, k, time.time() - T0))
            th.join(5)
            for x in lat:
                rows("  " + x)
    except BaseException as e:
        rows("EXC %s %s" % (type(e).__name__, e))
    finally:
        try:
            c("endwin", "i|")
        except BaseException:
            pass
        P.end()
