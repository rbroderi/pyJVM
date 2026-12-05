# Spike (c): the plan-2.2 pty prologue under pyJVM with FFM curses; stdout of the JVM is a pipe, no controlling terminal.
import os

print(os.name)
print("pre-prologue line, not flushed by the script")
import probe_util as P

if os.name == "posix":
    import struct

    import _cursesx as X

    def W(s):
        return s.encode("utf-32-le") + b"\0\0\0\0"

    P.begin()
    P.out("ttyname(0)==ttyname(1): %s" % (os.ttyname(0) == os.ttyname(1)))
    P.out("isatty(0), isatty(1): %s %s" % (os.isatty(0), os.isatty(1)))
    try:
        X.dl("libncursesw.so.6")
        X.dl("libtinfo.so.6")
        err = X.alloc(8)
        P.out("setupterm %s" % X.call("setupterm", "i|pip", b"xterm", 1, err))
        scr = X.call("initscr", "p|")
        P.out("initscr nonnull %s" % bool(scr))
        P.out("mvwaddwstr %s" % X.call("mvwaddwstr", "i|piip", scr, 2, 3, W("café 中")))
        P.out("wrefresh %s" % X.call("wrefresh", "i|p", scr))
        P.out("LINES COLS %s %s" % struct.unpack("<ii", X.peek(X.sym("LINES"), 4) + X.peek(X.sym("COLS"), 4)))
        print("this line goes to the pty while curses is active (must not reach the pipe)")
        P.out("endwin %s" % X.call("endwin", "i|"))
    except BaseException as e:
        P.out("EXC %s %s" % (type(e).__name__, e))
        try:
            X.call("endwin", "i|")
        except BaseException:
            pass
    finally:
        P.end()
    print("after-prologue line")
    print(os.ttyname(1) if os.isatty(1) else "stdout restored: not a tty")
else:
    print("not posix")
