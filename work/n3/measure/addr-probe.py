# CPython-only probe for N3 ticket 4. DO NOT RERUN AS IT IS: the block "idna errors" binds malformed ASCII names
# ("a"*70, "a"*64+".b", "a..b", ".", "x"*64). CPython does not send an ASCII str through the idna codec, so these reached
# getaddrinfo (results EAI_NONAME, and EAI_AGAIN for "."): a possible resolver query, a breach of n3_plan 2.3 A2 (recorded in
# the ticket 4 report). The "order" block does the same (`run("o", A4, ("a" * 70, 70000))`, gaierror -2). Also against
# 2.3 A1: the unix block binds abstract names without the pid (b"\0", b"\0" + b"z"*107), and two AF_INET sockets bind
# "<broadcast>" / "255.255.255.255" (no traffic, but not loopback). Kept unedited as the record of what produced the
# -31x.txt outputs. New probes: only numeric literals, "localhost" with AF_INET, "" or AI_NUMERICHOST; bind only to
# loopback (wildcard only on a socket closed at once); abstract names contain the pid.
import os, signal, socket, sys, warnings, array

if os.getuid() == 0:
    sys.exit(0)
signal.alarm(60)
V = sys.version_info[:2]
print("lane", V)


def run(label, family, addr):
    s = socket.socket(family, socket.SOCK_DGRAM)
    s.settimeout(5)
    try:
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            try:
                s.bind(addr)
                r = s.getsockname()
                out = "ok " + repr(r[:1] + r[2:] if len(r) > 2 else r[:1])
            except BaseException as e:
                out = "!! %s %r" % (type(e).__name__, e.args)
            ws = [(x.category.__name__, str(x.message)) for x in w]
        print(label, repr(addr)[:80], out, ws if ws else "")
    finally:
        s.close()


A4, A6 = socket.AF_INET, socket.AF_INET6
print("--- scope_id")
for v in [0, 1, 2**31 - 1, 2**31, 2**32 - 1, 2**32, -1, -2**31, -2**31 - 1, -2**32, 2**64, 2**100]:
    run("scope", A6, ("::1", 0, 0, v))
print("--- flowinfo")
for v in [0, 1048575, 1048576, 2**31, 2**32, 2**32 + 1, -1, -2**31 - 1, 2**64, 2**100]:
    run("flow", A6, ("::1", 0, v, 0))
print("--- port")
for v in [0, 2**31 - 1, 2**31, 2**32, -2**31, -2**31 - 1, 70000, 2**63, 2**64]:
    run("port", A4, ("127.0.0.1", v))
for v in [2**31 - 1, 2**31, 70000, 2**64, -1]:
    run("port6", A6, ("::1", v))
print("--- host types")
run("h", A4, (b"127.0.0.1", 0))
run("h", A4, (bytearray(b"127.0.0.1"), 0))
run("h", A4, (memoryview(b"127.0.0.1"), 0))
run("h", A4, (array.array("B", b"127.0.0.1"), 0))
run("h", A4, (b"127.0.0.1\0", 0))
run("h", A4, (bytearray(b"1\0"), 0))
run("h", A4, ("1\0", 0))


class S(str):
    pass


class B(bytes):
    pass


run("h", A4, (S("127.0.0.1"), 0))
run("h", A4, (B(b"127.0.0.1"), 0))
run("h", A4, (1.5, 0))
run("h", A4, ((), 0))
print("--- idna errors (fail inside the codec, before any lookup)")
run("i", A4, ("a" * 70, 0))
run("i", A4, ("a" * 64 + ".b", 0))
run("i", A4, ("a..b", 0))
run("i", A4, (".", 0))
run("i", A4, ("é" * 70, 0))
run("i", A4, ("é" * 70 + ".x", 0))
run("i", A4, ("x" * 64, 0))
run("i", A6, ("a" * 70, 0))
run("i", A4, ("127.0.0.1", 0))
print("--- order")
run("o", A4, ("::1", 70000))          # host failure (gaierror -9, no DNS) vs port range
run("o", A4, (None, 70000))
run("o", A4, ("a" * 70, 70000))
run("o", A4, ("127.0.0.1", "x"))
run("o", A4, (5, "x"))
run("o", A4, ("127.0.0.1", 1.0))
run("o", A6, ("::1", 0, 1048576, "x"))
run("o", A6, ("::1", 0, "x"))
run("o", A6, ("::1", 0, 0, "x"))
run("o", A6, ("::1", 0, 0, 1.5))
run("o", A6, ("::1", 0, 1.5))
run("o", A6, ("127.0.0.1", 70000))
run("o", A6, ("127.0.0.1", 0, 1048576))
run("o", A6, (None, 0, 1048576))
run("o", A6, ("::1", 70000, 1048576))
run("o", A6, ("::1", 0, 1048576, 2**40))
run("o", A6, ((), 0))
run("o", A6, ("::1", 0, None))
run("o", A6, ("::1",))
print("--- special forms")
run("s", A4, ("<broadcast>", 0))
run("s", A6, ("<broadcast>", 0))
run("s", A4, ("255.255.255.255", 0))
run("s", A6, ("255.255.255.255", 0))
run("s", A6, ("", 0))
run("s", A4, ("", 0))
run("s", A4, ("0.0.0.0", 0))
run("s", A4, (b"", 0))
print("--- numeric forms through getaddrinfo (AI_NUMERICHOST: no DNS)")
for h in ["127.000.000.001", "0127.0.0.1", "127.1", "0x7f.0.0.1", "2130706433", "127.0.0.1.", " 127.0.0.1", "127.0.0.1 ", "127.0.0.01", "00127.0.0.1", "+127.0.0.1", "127.0.0.1x", "::ffff:127.0.0.1", "[::1]", "::1 ", " ::1", "::01", "0::1"]:
    try:
        r = socket.getaddrinfo(h, None, socket.AF_INET, 0, 0, socket.AI_NUMERICHOST)
        o4 = r[0][4]
    except BaseException as e:
        o4 = (type(e).__name__, e.args)
    try:
        r = socket.getaddrinfo(h, None, socket.AF_INET6, 0, 0, socket.AI_NUMERICHOST)
        o6 = r[0][4]
    except BaseException as e:
        o6 = (type(e).__name__, e.args)
    try:
        import _socket
        p = _socket.inet_pton(socket.AF_INET, h)
    except BaseException as e:
        p = type(e).__name__
    print("num", repr(h), "gai4", o4, "gai6", o6, "pton4", p)
print("--- unix")
import tempfile, shutil
d = tempfile.mkdtemp(prefix="n3t4-")
try:
    os.chdir(d)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.bind("rel")
    print("rel ->", repr(s.getsockname()), s.getsockname() == "rel")
    s.close()
    for lab, a in [("pathlike-bytes-nul", b"x\0y"), ("empty-bytes", b""), ("memoryview", memoryview(b"mv")), ("bytearray", bytearray(b"ba")), ("str", "str1"), ("emptystr", "")]:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            s.bind(a)
            n = s.getsockname()
            print(lab, "->", repr(n)[:60])
        except BaseException as e:
            print(lab, "!!", type(e).__name__, e.args)
        s.close()
    # 107-byte relative name inside d
    for n in (50, 100, 106, 107, 108):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        name = "q" * n
        try:
            s.bind(name)
            print("len", n, "ok", len(s.getsockname()))
        except BaseException as e:
            print("len", n, "!!", type(e).__name__, e.args)
        s.close()
    # embedded NUL in a path, trailing bytes, sendto / connect of non-bound path (no listener)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:
        s.connect("nonexistent\0zzz")
    except BaseException as e:
        print("connect nul", type(e).__name__, e.args)
    try:
        s.connect(("x", 1))
    except BaseException as e:
        print("connect tuple", type(e).__name__, e.args)
    try:
        s.connect(None)
    except BaseException as e:
        print("connect None", type(e).__name__, e.args)
    s.close()
    # abstract: sizes
    pid = os.getpid()
    for lab, a in [("abs-empty-name", b"\0"), ("abs-str", "\0n3t4-%d-s" % pid), ("abs-nul-end", b"\0n3t4-%d-e\0\0" % pid),
                   ("abs-107", b"\0" + b"z" * 107), ("abs-108", b"\0" + b"z" * 108), ("path-107", "w" * 107), ("path-108", "w" * 108),
                   ("surrogate", "sur\udcff"), ("nonascii", "é€"), ("badsur", "a\ud800")]:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            s.bind(a)
            n = s.getsockname()
            print(lab, "->", repr(n)[:70])
        except BaseException as e:
            print(lab, "!!", type(e).__name__, e.args)
        s.close()
    # recvfrom address forms: unbound sender, empty-bound? , abstract sender
    r = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    r.settimeout(5)
    r.bind("recv1")
    for lab, mk in [("unbound", None), ("path", "send1"), ("abstract", b"\0n3t4-%d-snd" % pid), ("abs-nul", b"\0n3t4-%d-a\0b\0" % pid)]:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        s.settimeout(5)
        if mk is not None:
            s.bind(mk)
        s.sendto(b"x", "recv1")
        data, addr = r.recvfrom(10)
        print("from", lab, repr(addr).replace(str(pid), "PID"))
        s.close()
    r.close()
    # autobind
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.bind("")
    n = s.getsockname()
    print("autobind", type(n).__name__, len(n), n[:1])
    s.close()
finally:
    os.chdir("/")
    shutil.rmtree(d, ignore_errors=True)
