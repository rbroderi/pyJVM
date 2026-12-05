# Spike (b): the JVM's libc locale and wide output, with or without the plan-1.5 LC_CTYPE coercion. argv[1] = coerce | none
import os
import struct
import sys

import _cursesx as X

mode = sys.argv[1] if len(sys.argv) > 1 else "none"
rows = []


def r(*a):
    rows.append(" ".join(str(x) for x in a))


def c(name, sig, *a):
    return X.call(name, sig, *a)


def W(s):
    return s.encode("utf-32-le") + b"\0\0\0\0"


def locname(cat):
    p = c("setlocale", "p|ip", cat, 0)
    b = X.cstr(p)
    return None if b is None else b.decode()


try:
    r("env LANG", os.environ.get("LANG"), "LC_ALL", os.environ.get("LC_ALL"), "LC_CTYPE", os.environ.get("LC_CTYPE"), "mode", mode)
    r("setlocale(LC_CTYPE,NULL) at start", locname(0), "LC_ALL", locname(6), "LC_COLLATE", locname(3), "LC_MESSAGES", locname(5))
    r("nl_langinfo(CODESET) at start", X.cstr(c("nl_langinfo", "p|i", 14)))
    nc = X.dl("libncursesw.so.6")
    ti = X.dl("libtinfo.so.6")
    if mode in ("coerce", "force"):
        cur = locname(0)
        if cur in ("C", "POSIX") and (mode == "force" or (not os.environ.get("LC_ALL") and os.environ.get("PYTHONCOERCECLOCALE") != "0")):
            for cand in (b"C.UTF-8", b"C.utf8", b"UTF-8"):
                got = c("setlocale", "p|ip", 0, cand)
                if got:
                    r("coerced LC_CTYPE to", cand.decode(), "->", X.cstr(got).decode())
                    break
            else:
                r("coercion: no candidate accepted")
        else:
            r("coercion: not needed", cur)
        r("after: LC_CTYPE", locname(0), "CODESET", X.cstr(c("nl_langinfo", "p|i", 14)))
    err = X.alloc(8)
    r("setupterm", c("setupterm", "i|pip", b"xterm", 1, err))
    scr = c("initscr", "p|")
    text = "aé中z"   # a, e-acute, CJK, z
    rc = c("mvwaddwstr", "i|piip", scr, 1, 2, W(text))
    r("mvwaddwstr rc", rc, "cury,curx", c("getcury", "i|p", scr), c("getcurx", "i|p", scr))
    buf = X.alloc(64)
    n = c("mvwinnstr", "i|piipi", scr, 1, 2, buf, 20)
    r("mvwinnstr n", n, "bytes", X.peek(buf, max(n, 0)))
    for col, label in ((2, "a"), (3, "e-acute"), (4, "CJK")):
        cc = X.alloc(28 + 16)
        X.poke(cc, b"\0" * 44)
        c("mvwin_wch", "i|piip", scr, 1, col, cc)
        wc = X.alloc(32)
        at = X.alloc(8)
        pr = X.alloc(8)
        k = c("getcchar", "i|ppppp", cc, wc, at, pr, 0)
        r("cell", label, "getcchar", k, "wchar", struct.unpack("<2I", X.peek(wc, 8)))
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
