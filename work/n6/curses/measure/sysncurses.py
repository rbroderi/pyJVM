# SPDX-License-Identifier: GPL-3.0-or-later
"""sysncurses.py: the system ncurses libraries (libncursesw.so.6, libtinfo.so.6, libpanelw.so.6) through ctypes.

Ticket 0 of the N6 `_curses` plan: proof for rows that differ between the reference interpreters (static ncurses 6.5) and
pyJVM (the system ncurses 6.4). Run it with a reference interpreter under `setsid -w` with stdin from /dev/null:

    setsid -w ~/pyjvm-n5-A/.venv315/bin/python sysncurses.py [REF_PROBE_A_OUTPUT] < /dev/null

It never touches descriptors 0 to 2: the screen is created with newterm() on a private pty pair (os.openpty opens the
slave with O_NOCTTY), a thread drains the master, and everything is closed at the end. Nothing is written to disk. No
signal is sent; the signal rows only query dispositions (sigaction with a NULL new action).

Rows: library versions and the file each symbol comes from (dladdr), the data symbols (U4: where newscr lives), the
ACS_* table of plan 1.4 against the reference values (U11), the KEY_* names, terminfo (tigetstr with -1, tparm), struct
sizes by guard bytes (MEVENT, cchar_t), setcchar before and after newterm, signal dispositions before and after newterm.
"""
import ast
import ctypes
import os
import select
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
REF = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "ref", "probe_A-lin-315.txt")
LINES = []


def out(s):
    LINES.append(s)


def row(label, fn):
    try:
        out("%s -> %r" % (label, fn()))
    except BaseException as e:
        out("%s !! %s: %s" % (label, type(e).__name__, e))


class DlInfo(ctypes.Structure):
    _fields_ = [("fname", ctypes.c_char_p), ("fbase", ctypes.c_void_p), ("sname", ctypes.c_char_p), ("saddr", ctypes.c_void_p)]


class SigAction(ctypes.Structure):
    _fields_ = [("handler", ctypes.c_void_p), ("mask", ctypes.c_ubyte * 128), ("flags", ctypes.c_int), ("restorer", ctypes.c_void_p)]


class MEvent(ctypes.Structure):
    _fields_ = [("id", ctypes.c_short), ("x", ctypes.c_int), ("y", ctypes.c_int), ("z", ctypes.c_int), ("bstate", ctypes.c_uint32)]


def main():
    libc = ctypes.CDLL(None, use_errno=True)
    tinfo = ctypes.CDLL("libtinfo.so.6")
    ncw = ctypes.CDLL("libncursesw.so.6")
    pan = ctypes.CDLL("libpanelw.so.6")
    libs = (("ncursesw", ncw), ("tinfo", tinfo), ("panelw", pan))
    libc.dladdr.argtypes = [ctypes.c_void_p, ctypes.POINTER(DlInfo)]

    def where(lib, name):
        addr = ctypes.cast(getattr(lib, name), ctypes.c_void_p).value
        di = DlInfo()
        libc.dladdr(addr, ctypes.byref(di))
        return os.path.basename(di.fname.decode()) if di.fname else None

    def data_where(lib, name):
        sym = ctypes.c_void_p.in_dll(lib, name)
        addr = ctypes.addressof(sym)
        di = DlInfo()
        libc.dladdr(addr, ctypes.byref(di))
        return os.path.basename(di.fname.decode()) if di.fname else None

    out("== S1 libraries")
    ncw.curses_version.restype = ctypes.c_char_p
    row("curses_version()", lambda: ncw.curses_version().decode())
    for n, lib in libs:
        row("library %s" % n, lambda lib=lib: os.path.basename(where(lib, "curses_version" if lib is not pan else "new_panel")))
    for fn, lib in (("initscr", ncw), ("newterm", ncw), ("waddwstr", ncw), ("wget_wch", ncw), ("setcchar", ncw), ("getcchar", ncw), ("keyname", ncw), ("tigetstr", ncw),
                    ("tparm", ncw), ("setupterm", ncw), ("tigetstr", tinfo), ("tparm", tinfo), ("setupterm", tinfo), ("curses_version", ncw), ("wgetdelay", ncw), ("init_extended_pair", ncw),
                    ("update_panels", pan), ("panel_userptr", pan), ("getmouse", ncw), ("ungetmouse", ncw), ("mousemask", ncw), ("resize_term", ncw), ("assume_default_colors", ncw),
                    ("get_escdelay", ncw), ("set_escdelay", ncw), ("key_defined", ncw), ("has_key", ncw), ("slk_init", ncw)):
        row("function %s from %s lib is in" % (fn, "ncursesw" if lib is ncw else "tinfo" if lib is tinfo else "panelw"), lambda fn=fn, lib=lib: where(lib, fn))

    out("== S2 data symbols (U4)")
    for name in ("stdscr", "curscr", "newscr", "LINES", "COLS", "TABSIZE", "ESCDELAY", "COLORS", "COLOR_PAIRS", "acs_map", "ttytype", "cur_term", "SP", "_nc_screen_chain"):
        def find(name=name):
            res = []
            for n, lib in libs:
                try:
                    res.append("%s:%s" % (n, data_where(lib, name)))
                except ValueError:
                    pass
            return res
        row("data symbol %s" % name, find)

    # a private pty pair; the slave is opened by openpty() with O_NOCTTY
    m, s = os.openpty()
    stop = threading.Event()

    def drain():
        while not stop.is_set():
            r, _, _ = select.select([m], [], [], 0.05)
            if r:
                try:
                    if not os.read(m, 65536):
                        return
                except OSError:
                    return
    th = threading.Thread(target=drain, daemon=True)
    th.start()
    import fcntl
    import struct
    import termios
    fcntl.ioctl(s, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
    libc.fdopen.restype = ctypes.c_void_p
    libc.fdopen.argtypes = [ctypes.c_int, ctypes.c_char_p]
    s_in = os.dup(s)
    fout = libc.fdopen(s, b"w")
    fin = libc.fdopen(s_in, b"r")
    libc.setlocale.restype = ctypes.c_char_p
    libc.setlocale(0, b"C.UTF-8")

    sigs = (("SIGHUP", 1), ("SIGINT", 2), ("SIGQUIT", 3), ("SIGTERM", 15), ("SIGTSTP", 20), ("SIGWINCH", 28))

    def disp(num):
        old = SigAction()
        if libc.sigaction(num, None, ctypes.byref(old)) != 0:
            return "sigaction failed"
        return "SIG_DFL" if old.handler in (None, 0) else "SIG_IGN" if old.handler == 1 else "handler"

    def guarded(fn, size=64):
        """Call fn(pointer to a buffer of `size` bytes filled with 0xAA); return (result, bytes changed from the start, index of the last changed byte)."""
        buf = (ctypes.c_ubyte * size)(*([0xAA] * size))
        res = fn(buf)
        last = max([i for i in range(size) if buf[i] != 0xAA] or [-1])
        return res, last + 1

    scr = None
    try:
        out("== S3 setcchar and signals before newterm")
        ncw.setcchar.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_short, ctypes.c_void_p]
        row("setcchar(buf, 'a', 0, 0, NULL) before newterm: (return, bytes written)", lambda: guarded(lambda b: ncw.setcchar(b, "a", 0, 0, None)))
        row("setcchar(buf, 'e-acute', 0, 0, NULL) before newterm", lambda: guarded(lambda b: ncw.setcchar(b, "é", 0, 0, None)))
        for n, num in sigs:
            row("disposition %s before newterm" % n, lambda num=num: disp(num))
        ncw.newterm.restype = ctypes.c_void_p
        ncw.newterm.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_void_p]
        scr = ncw.newterm(b"xterm", fout, fin)
        out("== S4 after newterm")
        row("newterm returned a screen", lambda: scr is not None and scr != 0)
        if not scr:
            return
        row("stdscr, curscr, newscr are non-NULL", lambda: [bool(ctypes.c_void_p.in_dll(ncw, n).value) for n in ("stdscr", "curscr", "newscr")])
        row("stdscr, curscr, newscr are distinct", lambda: len({ctypes.c_void_p.in_dll(ncw, n).value for n in ("stdscr", "curscr", "newscr")}) == 3)
        row("LINES, COLS", lambda: (ctypes.c_int.in_dll(ncw, "LINES").value, ctypes.c_int.in_dll(ncw, "COLS").value))
        row("TABSIZE, ESCDELAY", lambda: (ctypes.c_int.in_dll(ncw, "TABSIZE").value, ctypes.c_int.in_dll(ncw, "ESCDELAY").value))
        ncw.get_escdelay.restype = ctypes.c_int
        row("get_escdelay()", lambda: ncw.get_escdelay())
        ncw.termname.restype = ctypes.c_char_p
        ncw.longname.restype = ctypes.c_char_p
        row("termname(), longname()", lambda: (ncw.termname(), ncw.longname()))
        row("baudrate()", lambda: ncw.baudrate())
        ncw.erasechar.restype = ctypes.c_char
        ncw.killchar.restype = ctypes.c_char
        row("erasechar(), killchar()", lambda: (ncw.erasechar(), ncw.killchar()))
        row("termattrs() as unsigned and as signed 32 bit", lambda: (ctypes.c_uint(ncw.termattrs()).value, ctypes.c_int(ncw.termattrs()).value))
        for n, num in sigs:
            row("disposition %s after newterm" % n, lambda num=num: disp(num))

        out("== S5 ACS table against the reference (U11)")
        ncw.start_color.restype = ctypes.c_int
        acs = (ctypes.c_uint * 256).in_dll(ncw, "acs_map")
        table = {"ULCORNER": "l", "LLCORNER": "m", "URCORNER": "k", "LRCORNER": "j", "LTEE": "t", "RTEE": "u", "BTEE": "v", "TTEE": "w", "HLINE": "q", "VLINE": "x", "PLUS": "n",
                 "S1": "o", "S9": "s", "DIAMOND": "`", "CKBOARD": "a", "DEGREE": "f", "PLMINUS": "g", "BULLET": "~", "LARROW": ",", "RARROW": "+", "DARROW": ".", "UARROW": "-",
                 "BOARD": "h", "LANTERN": "i", "BLOCK": "0", "S3": "p", "S7": "r", "LEQUAL": "y", "GEQUAL": "z", "PI": "{", "NEQUAL": "|", "STERLING": "}"}
        aliases = {"BSSB": "ULCORNER", "SSBB": "LLCORNER", "BBSS": "URCORNER", "SBBS": "LRCORNER", "SBSS": "RTEE", "SSSB": "LTEE", "SSBS": "BTEE", "BSSS": "TTEE", "BSBS": "HLINE",
                   "SBSB": "VLINE", "SSSS": "PLUS"}
        mine = {}
        for k, c in table.items():
            mine["ACS_" + k] = acs[ord(c)]
        for k, v in aliases.items():
            mine["ACS_" + k] = mine["ACS_" + v]
        row("table size (32 base names + 11 aliases)", lambda: len(mine))
        ref = None
        with open(REF, encoding="utf-8") as f:
            for line in f:
                if line.startswith("ACS_ values -> "):
                    ref = ast.literal_eval(line[len("ACS_ values -> "):].strip())
        out("reference rows read from %s: %s" % (os.path.basename(REF), "ACS_ values" if ref else "missing"))
        if ref:
            row("names in the reference not in the table", lambda: sorted(set(ref) - set(mine)))
            row("names in the table not in the reference", lambda: sorted(set(mine) - set(ref)))
            row("values that differ (name, system, reference)", lambda: [(k, mine[k], ref[k]) for k in sorted(ref) if k in mine and mine[k] != ref[k]])
            row("values that agree", lambda: sum(1 for k in ref if k in mine and mine[k] == ref[k]))
        row("A_ALTCHARSET bit in the ACS values", lambda: sorted({v & 0xFFFF0000 for v in mine.values()}))

        out("== S6 KEY names against the reference")
        keys = None
        with open(REF, encoding="utf-8") as f:
            for line in f:
                if line.startswith("KEY_ dictionary -> "):
                    keys = ast.literal_eval(line[len("KEY_ dictionary -> "):].strip())
        if keys:
            ncw.keyname.restype = ctypes.c_char_p
            ncw.keyname.argtypes = [ctypes.c_int]
            diffs = []
            for name, val in keys:
                got = ncw.keyname(val)
                got = got.decode() if got else None
                if got != name:
                    diffs.append((name, val, got))
            fkeys = [d for d in diffs if d[0].startswith("KEY_F") and d[0][5:].isdigit() and d[2] == "KEY_F(%s)" % d[0][5:]]
            row("KEY_* names read: %d; keyname(value) differs from the constant's name: total, of the form KEY_Fn -> KEY_F(n)" % len(keys), lambda: (len(diffs), len(fkeys)))
            row("every other difference (name, value, keyname)", lambda: [d for d in diffs if d not in fkeys])
            row("keyname(KEY_F(1)), keyname(KEY_LEFT), keyname(1), keyname(-1), keyname(300000)", lambda: [ncw.keyname(v) for v in (265, 260, 1, -1, 300000)])

        out("== S7 terminfo and tparm")
        tinfo.tigetstr.restype = ctypes.c_void_p
        tinfo.tigetstr.argtypes = [ctypes.c_char_p]
        row("tigetstr('cup') text", lambda: ctypes.string_at(tinfo.tigetstr(b"cup")))
        row("tigetstr('colors') is (char*)-1", lambda: tinfo.tigetstr(b"colors") == ctypes.c_void_p(-1).value)
        row("tigetstr('zzz') raw (None is NULL, 18446744073709551615 is (char*)-1)", lambda: tinfo.tigetstr(b"zzz"))
        row("tigetstr('mc5i'), tigetstr('u9'), tigetstr('kcuu1') are strings or NULL", lambda: [tinfo.tigetstr(c) is None or tinfo.tigetstr(c) != ctypes.c_void_p(-1).value for c in (b"mc5i", b"u9", b"kcuu1")])
        tinfo.tigetnum.argtypes = [ctypes.c_char_p]
        tinfo.tigetflag.argtypes = [ctypes.c_char_p]
        row("tigetnum('colors'), tigetnum('zzz'), tigetnum('cup'), tigetflag('am'), tigetflag('zzz'), tigetflag('cols')",
            lambda: [tinfo.tigetnum(b"colors"), tinfo.tigetnum(b"zzz"), tinfo.tigetnum(b"cup"), tinfo.tigetflag(b"am"), tinfo.tigetflag(b"zzz"), tinfo.tigetflag(b"cols")])
        tinfo.tparm.restype = ctypes.c_char_p
        cup = ctypes.string_at(tinfo.tigetstr(b"cup"))
        row("tparm(cup, 3, 5) with long arguments", lambda: tinfo.tparm(cup, ctypes.c_long(3), ctypes.c_long(5)))
        row("tparm(cup, 3) one argument", lambda: tinfo.tparm(cup, ctypes.c_long(3)))
        row("tparm('%p1%d', -1)", lambda: tinfo.tparm(b"%p1%d", ctypes.c_long(-1)))

        out("== S8 structure sizes by guard bytes")
        ncw.mousemask.restype = ctypes.c_uint
        ncw.mousemask.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        row("mousemask(ALL_MOUSE_EVENTS 0xfffffff, NULL)", lambda: ncw.mousemask(0xFFFFFFF, None))
        row("sizeof(MEVENT) as modelled", lambda: ctypes.sizeof(MEvent))
        ev = MEvent(5, 11, 12, 13, 0x2)
        row("ungetmouse(&ev)", lambda: ncw.ungetmouse(ctypes.byref(ev)))
        row("getmouse(buf): (return, bytes written)", lambda: guarded(lambda b: ncw.getmouse(b), 48))
        row("ungetmouse then getmouse into MEvent: fields", lambda: (ncw.ungetmouse(ctypes.byref(ev)), (lambda o: (ncw.getmouse(ctypes.byref(o)), o.id, o.x, o.y, o.z, o.bstate))(MEvent())))
        row("setcchar(buf, 'a', A_BOLD, 0, NULL) after newterm: (return, bytes written)", lambda: guarded(lambda b: ncw.setcchar(b, "a", 0x200000, 0, None)))
        row("setcchar(buf, 'e-acute') after newterm", lambda: guarded(lambda b: ncw.setcchar(b, "é", 0, 0, None)))
        row("setcchar with a combining pair 'e' + U+0301", lambda: guarded(lambda b: ncw.setcchar(b, "é", 0, 0, None)))
        row("setcchar with six wide characters", lambda: guarded(lambda b: ncw.setcchar(b, "abcdef", 0, 0, None)))
        ncw.getcchar.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        cc = (ctypes.c_ubyte * 64)(*([0xAA] * 64))
        ncw.setcchar(cc, "é", 0x200000, 0, None)
        wbuf = (ctypes.c_wchar * 8)()
        attrs = ctypes.c_uint()
        pair = ctypes.c_short()
        row("getcchar length query (wch NULL)", lambda: ncw.getcchar(cc, None, None, None, None))
        row("getcchar fields: (return, text, attrs, pair)", lambda: (ncw.getcchar(cc, wbuf, ctypes.byref(attrs), ctypes.byref(pair), None), wbuf.value, attrs.value, pair.value))
        row("setcchar attribute bits are kept: attrs == A_BOLD", lambda: attrs.value & 0xFFFF0000 == 0x200000)

        out("== S9 panels over the system libpanelw")
        pan.new_panel.restype = ctypes.c_void_p
        pan.new_panel.argtypes = [ctypes.c_void_p]
        pan.panel_userptr.restype = ctypes.c_void_p
        pan.panel_userptr.argtypes = [ctypes.c_void_p]
        pan.panel_window.restype = ctypes.c_void_p
        pan.panel_window.argtypes = [ctypes.c_void_p]
        pan.top_panel.restype = ctypes.c_void_p
        pan.top_panel.argtypes = [ctypes.c_void_p]
        pan.panel_above.restype = ctypes.c_void_p
        pan.panel_above.argtypes = [ctypes.c_void_p]
        ncw.newwin.restype = ctypes.c_void_p
        ncw.newwin.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        w = ncw.newwin(5, 10, 0, 0)
        p = pan.new_panel(w)
        row("new_panel(win) not NULL, panel_window(p) == win", lambda: (bool(p), pan.panel_window(p) == w))
        row("panel_userptr(p) when unset", lambda: pan.panel_userptr(p))
        row("panel_above(p) when alone", lambda: pan.panel_above(p))
        pan.del_panel.argtypes = [ctypes.c_void_p]
        row("del_panel(p)", lambda: pan.del_panel(p))
        ncw.delwin.argtypes = [ctypes.c_void_p]
        row("delwin(win)", lambda: ncw.delwin(w))
    finally:
        try:
            ncw.endwin()
        except BaseException as e:
            out("endwin !! %s" % e)
        if scr:
            ncw.delscreen.argtypes = [ctypes.c_void_p]
            ncw.delscreen(scr)
        libc.fclose.argtypes = [ctypes.c_void_p]
        libc.fclose(fout)
        libc.fclose(fin)
        stop.set()
        th.join(2)
        os.close(m)
    print("\n".join(LINES))


main()
