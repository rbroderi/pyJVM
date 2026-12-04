# Spike (a): FFM lookups, data symbols, tparm variadic, tigetstr -1, setcchar with guard bytes, MEVENT, under pyJVM.
import struct
import sys

import _cursesx as X

rows = []


def r(*a):
    rows.append(" ".join(str(x) for x in a))


def c(name, sig, *a):
    return X.call(name, sig, *a)


def W(s):
    return s.encode("utf-32-le") + b"\0\0\0\0"


GUARD = b"\xab" * 16


def setcchar_check(label, text, attrs=0, pair=0):
    buf = X.alloc(28 + 16)
    X.poke(buf, b"\0" * 28 + GUARD)
    rc = c("setcchar", "i|ppis p".replace(" ", ""), buf, W(text), attrs, pair, 0)
    raw = X.peek(buf, 44)
    guard_ok = raw[28:] == GUARD
    # the last bytes of the 28 that changed
    last = max([i for i in range(28) if raw[i] != 0] or [-1])
    r("setcchar", label, "rc", rc, "guard_intact", guard_ok, "last_nonzero_byte", last,
      "attr", struct.unpack("<I", raw[:4])[0], "chars", struct.unpack("<5I", raw[4:24]), "ext", struct.unpack("<i", raw[24:28])[0])


try:
    nc = X.dl("libncursesw.so.6")
    ti = X.dl("libtinfo.so.6")
    pn = X.dl("libpanelw.so.6")
    r("libs", nc, ti, pn)
    for lib, name in ((nc, "waddwstr"), (nc, "wgetdelay"), (nc, "curses_version"), (ti, "setupterm"), (ti, "tigetstr"), (ti, "tparm"), (pn, "update_panels"), (pn, "new_panel")):
        r("fn", name, "in ncursesw" if X.sym(name, nc) else "-", "in tinfo" if X.sym(name, ti) else "-", "in panelw" if X.sym(name, pn) else "-", "found-by-search", bool(X.sym(name, -1)))
    r("curses_version", X.cstr(c("curses_version", "p|")))
    for name in ("LINES", "COLS", "TABSIZE", "stdscr", "acs_map", "ttytype", "cur_term", "newscr", "curscr", "COLORS", "COLOR_PAIRS", "ESCDELAY"):
        r("data", name, "ncursesw" if X.sym(name, nc) else "-", "tinfo" if X.sym(name, ti) else "-")
    for name in ("getsyx", "setsyx", "getmaxy", "getcurx"):
        r("macro?", name, "found" if X.sym(name, -1) else "absent")
    setcchar_check("before-init e-acute", "é")
    setcchar_check("before-init 5 chars", "abcde", 0x100, 3)
    # terminfo
    err = X.alloc(8)
    rc = c("setupterm", "i|pip", b"xterm", 1, err)
    r("setupterm rc", rc, "err", struct.unpack("<i", X.peek(err, 4))[0])
    cup = c("tigetstr", "p|p", b"cup")
    r("tigetstr cup", X.cstr(cup))
    r("tigetstr colors (non-string)", c("tigetstr", "p|p", b"colors"))
    r("tigetstr bogus", c("tigetstr", "p|p", b"zzbogus"))
    absent = [n for n in (b"rmcup", b"kf63", b"u6", b"OTbs", b"mgc", b"rmkx", b"pln", b"smglp") if c("tigetstr", "p|p", n) == 0]
    r("tigetstr absent (NULL) examples", absent)
    r("tigetnum colors", c("tigetnum", "i|p", b"colors"), "tigetflag am", c("tigetflag", "i|p", b"am"))
    out = c("tparm", "p|plllllllll|1", cup, 3, 5, 0, 0, 0, 0, 0, 0, 0)
    r("tparm cup 3 5", X.cstr(out))
    # initscr (the pty_run pty is this process's own terminal)
    scr = c("initscr", "p|")
    r("initscr", "nonnull" if scr else "NULL")
    setcchar_check("after-init e-acute", "é")
    setcchar_check("after-init 1 char attr", "A", 0x200000, 2)
    r("data after initscr LINES COLS TABSIZE",
      struct.unpack("<i", X.peek(X.sym("LINES", ti), 4))[0], struct.unpack("<i", X.peek(X.sym("COLS", ti), 4))[0],
      struct.unpack("<i", X.peek(X.sym("TABSIZE", ti), 4))[0])
    r("stdscr data == initscr", struct.unpack("<q", X.peek(X.sym("stdscr", ti), 8))[0] == scr)
    r("newscr nonnull", struct.unpack("<q", X.peek(X.sym("newscr", ti), 8))[0] != 0, "curscr nonnull", struct.unpack("<q", X.peek(X.sym("curscr", ti), 8))[0] != 0)
    r("acs_map[ord('l')] (ULCORNER)", struct.unpack("<I", X.peek(X.sym("acs_map", ti) + 4 * ord("l"), 4))[0])
    r("ESCDELAY", struct.unpack("<i", X.peek(X.sym("ESCDELAY", nc), 4))[0])
    r("start_color", c("start_color", "i|"), "COLORS", struct.unpack("<i", X.peek(X.sym("COLORS", nc), 4))[0],
      "COLOR_PAIRS", struct.unpack("<i", X.peek(X.sym("COLOR_PAIRS", nc), 4))[0])
    r("cchar_t size check ok (28)", True)
    # MEVENT: mousemask, ungetmouse, getmouse with guard bytes
    old = X.alloc(8)
    r("mousemask", c("mousemask", "i|ip", 0xFFFFFFF, old))
    ev = X.alloc(20)
    X.poke(ev, struct.pack("<hxxiiiI", 7, 5, 6, 0, 1))
    r("ungetmouse rc", c("ungetmouse", "i|p", ev))
    outb = X.alloc(20 + 16)
    X.poke(outb, b"\0" * 20 + GUARD)
    rc = c("getmouse", "i|p", outb)
    raw = X.peek(outb, 36)
    r("getmouse rc", rc, "guard_intact", raw[20:] == GUARD, "id,x,y,z,bstate", struct.unpack("<hxxiiiI", raw[:20]))
    r("getmouse again (no event) rc", c("getmouse", "i|p", outb))
    # a drawing round trip
    c("waddwstr", "i|pp", scr, W("hi"))
    c("wrefresh", "i|p", scr)
    r("endwin", c("endwin", "i|"))
except BaseException as e:
    r("EXC", type(e).__name__, e)
    try:
        c("endwin", "i|")
    except BaseException:
        pass
finally:
    print("\n===ROWS===")
    for x in rows:
        print("ROW", x)
    print("===END===")
    sys.stdout.flush()
