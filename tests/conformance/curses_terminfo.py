# N6 curses ticket 2: the terminfo layer of _curses without a screen (setupterm, tigetflag, tigetnum, tigetstr, tparm,
# putp): plan 3.3 rows and probe B's rows, setupterm twice, the argument errors. setupterm gets fd = the slave of an
# os.openpty() pair (never 0-2). Plan 2.2 case shape and pty prologue; never printed: terminal bytes, addresses.
# Windows: the ImportError rows.
import os
print(os.name)
if os.name == "posix":
    import io
    import re
    import select
    import sys
    import termios
    import threading

    ADDR = re.compile(r"0x[0-9A-Fa-f]+")
    OUT = []
    NS = {}

    def row(src, label=None):
        try:
            try:
                code = compile(src, "<row>", "eval")
            except SyntaxError:
                exec(compile(src, "<row>", "exec"), NS)
                r = None
            else:
                r = eval(code, NS)
            res = "-> " + ADDR.sub("0xADDR", repr(r))
        except BaseException as e:
            res = "!! %s.%s: %s" % (type(e).__module__, type(e).__name__, ADDR.sub("0xADDR", str(e)))
        OUT.append("%s %s" % (label or src, res))

    def with_stdout(value, call):
        """call() with sys.stdout replaced by value; restored at once (nothing is printed meanwhile)."""
        old = sys.stdout
        sys.stdout = value
        try:
            return call()
        finally:
            sys.stdout = old

    # ---- pty prologue (plan 2.2) ----
    os.environ["TERM"] = "xterm"
    for k in ("LINES", "COLUMNS", "TERMINFO", "TERMINFO_DIRS"):
        os.environ.pop(k, None)
    m, s = os.openpty()
    termios.tcsetwinsize(s, (24, 80))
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
    t = threading.Thread(target=drain, daemon=True)
    t.start()
    sys.stdout.flush()
    saved = (os.dup(0), os.dup(1))
    os.dup2(s, 0)
    os.dup2(s, 1)
    if not (os.ttyname(0) == os.ttyname(1) == os.ttyname(s)):
        for i in (0, 1):
            os.dup2(saved[i], i)
        print("HARNESS FAILURE: descriptors 0 and 1 are not the private pty")
        os._exit(3)
    try:
        import _curses
        fd = s
        NS.update(_curses=_curses, sys=sys, io=io, fd=fd, with_stdout=with_stdout)
        CAPS = ["cup", "clear", "bold", "sgr0", "kcuu1", "kcud1", "kf1", "smkx", "rmkx", "setaf", "setab", "colors", "am",
                "xenl", "bce", "cols", "lines", "it", "pairs", "ccc", "km", "no-such-cap", "mc5i", "u9"]
        NS["CAPS"] = CAPS
        OUT.append("== setupterm errors before the first success")
        row("_curses.setupterm('no-such-term-xyz', fd)")
        row("_curses.setupterm(5, fd)")
        row("_curses.setupterm(b'xterm', fd)")
        row("_curses.setupterm(bytearray(b'xterm'), fd)")
        row("_curses.setupterm('xterm', 'x')")
        row("_curses.setupterm('xterm', 1.5)")
        row("_curses.setupterm('xterm', None)")
        row("_curses.setupterm('xterm', fd, 1)")
        row("_curses.setupterm('xte\\0rm', fd)")
        row("_curses.setupterm('\\udc80', fd)")
        row("_curses.setupterm(bogus=1)")
        row("_curses.setupterm('xterm', term='xterm')")
        row("_curses.setupterm('xterm', 2**40)")
        row("_curses.setupterm('xterm', -2**40)")
        row("with_stdout(None, lambda: _curses.setupterm('xterm'))", "setupterm() with sys.stdout None")
        row("with_stdout(object(), lambda: _curses.setupterm('xterm'))", "setupterm() with a sys.stdout without fileno")
        row("with_stdout(io.StringIO(), lambda: _curses.setupterm('xterm'))", "setupterm() with a StringIO sys.stdout")
        row("_curses.tigetstr('cup')", "tigetstr after failed setupterm calls")
        OUT.append("== setupterm")
        row("_curses.setupterm('xterm', fd)")
        row("_curses.setupterm('xterm', fd)", "setupterm second call")
        row("_curses.setupterm(term='xterm', fd=fd)", "setupterm keywords")
        row("_curses.setupterm()", "setupterm with defaults (stdout is the pty)")
        row("_curses.setupterm(None, fd)")
        row("_curses.setupterm('no-such-term-xyz', fd)", "unknown terminal after a success")
        row("_curses.setupterm('vt100', fd)", "another terminal after a success")
        row("_curses.setupterm('xterm', 99999)")
        row("_curses.setupterm('xterm', -2)")
        row("_curses.setupterm('xterm', True)")
        row("_curses.setupterm('xterm', 2**40)", "fd overflow after a success")
        row("_curses.setupterm(5, fd)", "bad term after a success")
        row("with_stdout(None, lambda: _curses.setupterm('xterm'))", "setupterm() with sys.stdout None after a success")
        row("with_stdout(io.StringIO(), lambda: _curses.setupterm('xterm'))", "setupterm() with a StringIO sys.stdout after a success")
        row("class S(str): pass")
        row("_curses.setupterm(S('xterm'), fd)", "str subclass term")
        OUT.append("== tigetflag tigetnum tigetstr")
        row("{c: _curses.tigetstr(c) for c in CAPS}", "tigetstr by capability")
        row("{c: _curses.tigetnum(c) for c in CAPS}", "tigetnum by capability")
        row("{c: _curses.tigetflag(c) for c in CAPS}", "tigetflag by capability")
        row("_curses.tigetstr('cup') == b'\\x1b[%i%p1%d;%p2%dH'")
        row("_curses.tigetnum('colors')")
        row("_curses.tigetflag('am')")
        row("[type(_curses.tigetstr(c)).__name__ for c in ('cup', 'colors', 'am', 'no-such-cap')]", "tigetstr result types")
        row("[type(_curses.tigetnum(c)).__name__ for c in ('cup', 'colors', 'am', 'no-such-cap')]", "tigetnum result types")
        row("[type(_curses.tigetflag(c)).__name__ for c in ('cup', 'colors', 'am', 'no-such-cap')]", "tigetflag result types")
        row("_curses.tigetstr(5)")
        row("_curses.tigetstr(b'cup')")
        row("_curses.tigetstr(None)")
        row("_curses.tigetstr('cup', 1)")
        row("_curses.tigetstr()")
        row("_curses.tigetstr('')")
        row("_curses.tigetstr('a\\0b')")
        row("_curses.tigetstr('\\udc80')")
        row("_curses.tigetstr(S('cup'))")
        row("_curses.tigetnum(None)")
        row("_curses.tigetnum('')")
        row("_curses.tigetnum('colors', 1)")
        row("_curses.tigetnum('a\\0b')")
        row("_curses.tigetflag(None)")
        row("_curses.tigetflag('')")
        row("_curses.tigetflag(1.5)")
        row("_curses.tigetflag()")
        row("_curses.tigetstr(capname='cup')")
        row("_curses.tigetnum(capname='cols')")
        row("_curses.tigetstr('\\u00e9')")
        OUT.append("== tparm")
        row("_curses.tparm(_curses.tigetstr('cup'), 3, 5)")
        row("_curses.tparm(_curses.tigetstr('cup'))")
        row("_curses.tparm(_curses.tigetstr('cup'), 3)")
        row("_curses.tparm(_curses.tigetstr('setaf'), 1)")
        row("_curses.tparm(_curses.tigetstr('setab'), 7)")
        row("_curses.tparm(_curses.tigetstr('sgr0'))")
        row("_curses.tparm(b'%p1%d', 7)")
        row("_curses.tparm(b'%p1%d%p2%d', 7, 8)")
        row("_curses.tparm(b'%p1%p2%+%d', 7, 8)")
        row("_curses.tparm(b'%p1%d', -1)")
        row("_curses.tparm(b'%p1%d', True)")
        row("_curses.tparm(b'%p1%d', 2**31 - 1)")
        row("_curses.tparm(b'%p1%d', -2**31)")
        row("_curses.tparm(b'x')")
        row("_curses.tparm(b'')")
        row("_curses.tparm('x')")
        row("_curses.tparm()")
        row("_curses.tparm(None)")
        row("_curses.tparm(5)")
        row("_curses.tparm(bytearray(b'%p1%d'), 4)")
        row("_curses.tparm(memoryview(b'%p1%d'), 4)")
        row("_curses.tparm(b'%p1%d', 'x')")
        row("_curses.tparm(b'%p1%d', 1.5)")
        row("_curses.tparm(b'%p1%d', None)")
        row("_curses.tparm(b'%p1%d', 2**31)")
        row("_curses.tparm(b'%p1%d', 2**40)")
        row("_curses.tparm(b'%p1%d', 2**63)")
        row("_curses.tparm(b'%p1%d', 2**70)")
        row("_curses.tparm(b'%p1%d', -2**31 - 1)")
        row("_curses.tparm(b'%p1%d', -2**70)")
        row("_curses.tparm(b'%p1%d%p2%d%p3%d%p4%d%p5%d%p6%d%p7%d%p8%d%p9%d', 1, 2, 3, 4, 5, 6, 7, 8, 9)")
        row("_curses.tparm(b'x', 1, 2, 3, 4, 5, 6, 7, 8, 9)")
        row("_curses.tparm(b'x', 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)")
        row("_curses.tparm(b'x', 1, 2, 3, 4, 5, 6, 7, 8, 'y')")
        row("_curses.tparm(b'a\\0b')")
        row("_curses.tparm(str=b'x')")
        row("_curses.tparm(b'x', i1=1)")
        row("class B(bytes): pass")
        row("_curses.tparm(B(b'%p1%d'), 3)")
        row("class I(int): pass")
        row("_curses.tparm(b'%p1%d', I(4))")
        row("class X:\n    def __index__(self): return 6")
        row("_curses.tparm(b'%p1%d', X())")
        row("_curses.tparm(b'%p1%s', 5)")
        OUT.append("== putp")
        row("_curses.putp()")
        row("_curses.putp(5)")
        row("_curses.putp('x')")
        row("_curses.putp(None)")
        row("_curses.putp(bytearray(b''))")
        row("_curses.putp(memoryview(b''))")
        row("_curses.putp(b'')")
        row("_curses.putp(B(b''))")
        row("_curses.putp(b'a\\0b')")
        row("_curses.putp(b'', b'')")
        row("_curses.putp(string=b'')")
        OUT.append("== state after the calls")
        row("(_curses.tigetnum('cols'), _curses.tigetnum('lines'), _curses.tigetstr('kcuu1'))")
        row("[hasattr(_curses, n) for n in ('LINES', 'COLS')]", "LINES and COLS are not published by setupterm")
    finally:
        sys.stdout.flush()
        for i in (0, 1):
            os.dup2(saved[i], i)
        for fd in saved:
            os.close(fd)
        stop.set()
        t.join(2)
        os.close(s)
        os.close(m)
        for line in OUT:
            sys.stdout.write(line.encode("ascii", "backslashreplace").decode() + "\n")
        sys.stdout.flush()
else:
    import sys
    for name in ("_curses", "curses"):
        try:
            __import__(name)
            print("import", name, "ok")
        except ImportError as e:
            print("import", name, type(e).__name__, e, e.name)
