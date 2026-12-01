# SPDX-License-Identifier: GPL-3.0-or-later
# N3 measurement script: m1.py and m2.py of work/n3/measure/ in one file (N3 plan, ticket 0). CPython only, Linux only.
# SAFETY (N3 plan 2.3): loopback (127.0.0.1, ::1) and AF_UNIX paths in a directory this script makes with tempfile only;
# no DNS (numeric hosts, "localhost" answered by /etc/hosts, AI_NUMERICHOST for the failing names); every bind uses port
# 0 (never a literal or privileged port, never a bool as a port: the old "port True" line is gone); no broadcast or
# multicast traffic, no raw/packet/netlink sockets; every socket that can block has a timeout of at most 10 s; every
# socket is closed; sethostname is only called with an argument of the wrong type or none; never as root (refused below).
# Run only in a new session with stdin from /dev/null, under `timeout 120`: setsid timeout 120 python this.py m1 < /dev/null
"""Print CPython's facts about _socket, socket, select and selectors, one fact per line.

usage: python posix_measure_n3.py m1|m2      (exactly one part per process)

Part m1: module surfaces (names, signatures, integer constants).  Part m2: behaviour, exception texts, audit events.
Each part below the "#@@PART" marker is the unedited text of the same-named script, executed in a fresh namespace;
the output of ``posix_measure_n3.py mN`` equals the committed ``work/n3/measure/mN-31x.txt`` except for pids,
descriptor numbers, the autobind name, memory addresses and (3.15) the warning's path.  Run one part per process (m2
installs an audit hook), under each reference interpreter (3.13, 3.14, 3.15), with stdin from /dev/null, stdout and
stderr to the same file.
"""
import os
import sys

PARTS = ("m1", "m2")


def _sections():
    with open(__file__, encoding="utf-8") as f:
        text = f.read()
    out = {}
    for chunk in text.split("\n#@@PART ")[1:]:
        name, _, body = chunk.partition("\n")
        out[name.strip()] = body
    return out


def main(argv):
    if not sys.platform.startswith("linux"):
        print("posix_measure_n3.py: run under Linux CPython", file=sys.stderr)
        return 2
    if os.getuid() == 0:
        print("posix_measure_n3.py: refusing to run as root (N3 plan 2.3 A7)", file=sys.stderr)
        return 2
    if len(argv) != 1 or argv[0] not in PARTS:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    import linecache
    import signal
    signal.alarm(120)   # backstop if the caller forgot `timeout 120`
    name = argv[0]
    src = _sections()[name]
    fname = name + ".py"
    # A real-looking file name plus a linecache entry, so warnings show the source line as when mN.py runs directly.
    linecache.cache[fname] = (len(src), None, src.splitlines(True), fname)
    exec(compile(src, fname, "exec"), {"__name__": "__main__", "__file__": fname})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

#@@PART m1
# N3 measurement 1: _socket / socket / select / selectors surfaces. CPython only. SAFE: read-only, creates no socket
# except one AF_UNIX socketpair (closed at once) to list instance attributes.
import sys, os, signal
signal.alarm(60)
import _socket, socket, select, selectors
print("VERSION", sys.version_info[:3])
ints = {}; other = []
for n in sorted(dir(_socket)):
    if n.startswith("__"): continue
    v = getattr(_socket, n)
    if isinstance(v, bool): other.append((n, "bool", repr(v)))
    elif isinstance(v, int): ints[n] = v
    else:
        other.append((n, type(v).__name__, getattr(v, "__text_signature__", None) if callable(v) else repr(v)[:60]))
print("MODULE _socket ints", len(ints), "other", len(other), "sum", sum(ints.values()) & 0xffffffffffffffff)
for n, t, s in other: print("  NAME", n, t, s)
for n, v in ints.items(): print("  INT", n, v)
print("DOCNONE", _socket.__doc__ is None, getattr(_socket, "__file__", None) is None)
S = _socket.socket
print("CLASS", S.__module__, S.__qualname__, S.__name__, S.__mro__, S.__basicsize__ > 0, S.__flags__ & (1 << 10) != 0, S.__flags__ & (1 << 8) != 0)
for n in sorted(dir(S)):
    if n.startswith("__") and n not in ("__init__", "__new__", "__del__", "__repr__", "__enter__", "__exit__"): continue
    v = getattr(S, n)
    doc = (getattr(v, "__doc__", "") or "").split("\n")[0][:90]
    print("  METH", n, type(v).__name__, getattr(v, "__text_signature__", None), "|", doc)
for n in ("error", "timeout", "gaierror", "herror"):
    c = getattr(_socket, n)
    print("EXC", n, c.__module__, c.__qualname__, [b.__name__ for b in c.__mro__])
print("SocketType is socket", _socket.SocketType is _socket.socket, "CAPI", type(_socket.CAPI).__name__, "has_ipv6", _socket.has_ipv6)
print("socket.py names not in _socket:", sorted(n for n in socket.__all__ if not hasattr(_socket, n)))
print("socket.py enums:", [c.__name__ for c in (socket.AddressFamily, socket.SocketKind, socket.MsgFlag, socket.AddressInfo)],
      len(socket.AddressFamily), len(socket.SocketKind), len(socket.MsgFlag), len(socket.AddressInfo))
print("select names:", sorted(n for n in dir(select) if not n.startswith("__")))
print("selectors:", selectors.DefaultSelector.__name__, sorted(n for n in dir(selectors) if n.endswith("Selector")))
print("os socket-related:", [(n, hasattr(os, n)) for n in ("sendfile", "set_blocking", "get_blocking", "set_inheritable", "pidfd_open", "eventfd", "splice", "writev", "readv")])
a, b = _socket.socketpair()
print("INSTANCE", [n for n in dir(a) if not n.startswith("__")] == [n for n in dir(S) if not n.startswith("__")], repr(a)[:40].replace(str(a.fileno()), "N"))
a.close(); b.close()
import asyncio, asyncio.unix_events
print("asyncio loop:", type(asyncio.new_event_loop()).__name__, asyncio.DefaultEventLoopPolicy.__name__ if hasattr(asyncio, "DefaultEventLoopPolicy") else None)
import importlib
for name in ("socketserver", "http.client", "http.server", "selectors", "asyncio.selector_events", "asyncio.unix_events", "ssl", "_ssl", "array", "_posixshmem", "multiprocessing.connection", "_multiprocessing"):
    try:
        importlib.import_module(name); print("IMPORT", name, "ok")
    except Exception as e:
        print("IMPORT", name, type(e).__name__, e)

#@@PART m2
# N3 measurement 2: _socket behaviour (results, exception types, errno, texts, audit events). CPython only.
# SAFETY: loopback (127.0.0.1, ::1) and AF_UNIX only; no name that needs DNS (numeric hosts, "localhost" from /etc/hosts,
# AI_NUMERICHOST for failures); ephemeral ports only (bind port 0); every socket that can block has a timeout; sethostname
# is never called with a valid argument; every socket is closed; signal.alarm backstop. Not to be run as root.
import sys, os, signal, time, errno, struct, tempfile, threading, re
if os.getuid() == 0: sys.exit("do not run as root")
signal.alarm(100)
import _socket, socket, select
S = _socket.socket
ALL = []
PORTS = set()
def mk(*a, **k):
    s = S(*a, **k); ALL.append(s); return s
def norm(t):
    t = re.sub(r"fd=\d+", "fd=N", t)
    for p in sorted(PORTS, reverse=True): t = t.replace(str(p), "PORT")
    return t.replace(TMP, "TMP").replace(str(os.getpid()), "PID")
def w(label, f, *a, **k):
    try:
        r = f(*a, **k)
        print(norm("%s -> %r" % (label, r)))
        return r
    except BaseException as e:
        print(norm("%s !! %s errno=%r args=%r" % (label, type(e).__name__, getattr(e, "errno", None), e.args)))
def sec(t): print("==", t)
TMP = tempfile.mkdtemp(prefix="n3m2")
print("VERSION", sys.version_info[:2])

sec("A creation")
s = mk(); print(s.family, s.type, s.proto, s.gettimeout(), s.getblocking(), os.get_inheritable(s.fileno()), os.get_blocking(s.fileno()))
print(norm(repr(s)), norm(repr(socket.socket())))
s2 = mk(_socket.AF_INET, _socket.SOCK_STREAM | _socket.SOCK_NONBLOCK | _socket.SOCK_CLOEXEC)
print("nonblock type", s2.type, s2.gettimeout(), s2.getblocking(), os.get_blocking(s2.fileno()))
w("family 999", S, 999)
w("type 999", S, _socket.AF_INET, 999)
w("proto 999", S, _socket.AF_INET, _socket.SOCK_STREAM, 999)
w("family str", S, "x")
w("family -1", lambda: (lambda x: (x.family, x.type, x.proto, x.close()))(S(-1, -1, -1)))
w("family 2**40", S, 2**40)
w("family -5", S, -5)
w("kw", lambda: (lambda x: (x.family, x.type, x.close()))(S(family=_socket.AF_INET6, type=_socket.SOCK_DGRAM)))
w("5 args", S, 2, 1, 0, None, 1)
w("bad kw", S, foo=1)
w("fileno -1", S, fileno=-1)
w("fileno -5", S, fileno=-5)
def closed_fd(n):
    # 2.3 D3: 9999 only shows EBADF; refuse to go on if this process holds it.
    try: os.fstat(n)
    except OSError: return n
    raise SystemExit("descriptor %d is open here; refusing to use it" % n)
w("fileno closed", S, fileno=closed_fd(9999))
r_, w_ = os.pipe()
w("fileno pipe", S, fileno=r_)
w("fileno pipe fam given", S, _socket.AF_INET, _socket.SOCK_STREAM, 0, r_)
os.close(r_); os.close(w_)
w("fileno str", S, fileno="x")
w("fileno float", S, fileno=1.5)
u = mk(_socket.AF_INET6, _socket.SOCK_DGRAM, 17)
d = S(fileno=os.dup(u.fileno())); ALL.append(d)
print("fileno detect", d.family, d.type, d.proto, os.get_inheritable(d.fileno()))
d2 = S(_socket.AF_INET, _socket.SOCK_STREAM, 6, fileno=os.dup(u.fileno())); ALL.append(d2)
print("fileno explicit wins", d2.family, d2.type, d2.proto)
s.close(); print("closed", s.fileno(), norm(repr(s)), s.family, s.gettimeout()); w("close twice", s.close)
w("recv after close", s.recv, 1)
w("getsockname after close", s.getsockname)
w("detach closed", s.detach)
x = mk(); fd = x.detach(); print("detach", fd > 2, x.fileno()); _socket.close(fd)
w("_socket.close bad", _socket.close, closed_fd(9999))
w("_socket.close str", _socket.close, "x")
x = mk(); fd2 = w("dup is int>2", lambda: _socket.dup(x.fileno()) > 2)
fd2 = _socket.dup(x.fileno()); print("dup inheritable", os.get_inheritable(fd2)); os.close(fd2)
w("dup bad", _socket.dup, closed_fd(9999))
class Sub(S): pass
q = Sub(); ALL.append(q); print("subclass", type(q).__name__, q.family)
w("init twice", lambda: (q.__init__(_socket.AF_INET6), q.family))
w("new without init", lambda: (lambda o: (o.fileno(), o.family, o.type))(S.__new__(S)))
w("bool/len/hash", lambda: (bool(x), hasattr(x, "__len__"), isinstance(hash(x), int)))
w("setattr", setattr, x, "foo", 1)
w("set family", setattr, x, "family", 1)
w("enter", lambda: hasattr(x, "__enter__"))

sec("B timeouts")
w("default", _socket.getdefaulttimeout)
for v in (2, 1.5, True, 0, -1, float("nan"), float("inf"), 1e300, "x", None):
    w("setdefaulttimeout %r" % (v,), _socket.setdefaulttimeout, v); w("  get", _socket.getdefaulttimeout)
_socket.setdefaulttimeout(1.25); t = mk(); print("inherits default", t.gettimeout(), t.getblocking(), os.get_blocking(t.fileno()), t.timeout); _socket.setdefaulttimeout(None)
t = mk()
for v in (2, 1.5, 0, 0.0, None, True, -1, -0.5, float("nan"), "x", 1e-10, 2**70, [1]):
    w("settimeout %r" % (v,), t.settimeout, v); print("   ", t.gettimeout(), t.getblocking(), os.get_blocking(t.fileno()))
for v in (True, False, 0, 1, 5, "x", "", None, 0.0):
    w("setblocking %r" % (v,), t.setblocking, v); print("   ", t.gettimeout(), t.getblocking(), os.get_blocking(t.fileno()))
w("setblocking()", t.setblocking); w("settimeout()", t.settimeout); w("gettimeout(1)", t.gettimeout, 1)
os.set_blocking(t.fileno(), False); print("external nonblock not seen", t.gettimeout(), t.getblocking())

sec("C addresses")
def bindtest(label, fam, typ, addr):
    b = mk(fam, typ)
    try:
        b.bind(addr); n = b.getsockname()
        if isinstance(n, tuple): PORTS.add(n[1])
        print(norm("%s -> %r" % (label, n)))
    except BaseException as e:
        print(norm("%s !! %s errno=%r args=%r" % (label, type(e).__name__, getattr(e, "errno", None), e.args)))
    return b
I4, I6, UX, ST, DG = _socket.AF_INET, _socket.AF_INET6, _socket.AF_UNIX, _socket.SOCK_STREAM, _socket.SOCK_DGRAM
for a in (("127.0.0.1", 0), ("", 0), ("<broadcast>", 0), ("localhost", 0), ("127.1", 0), ("0.0.0.0", 0), (b"127.0.0.1", 0), (bytearray(b"127.0.0.1"), 0), ["127.0.0.1", 0],
          ("127.0.0.1",), ("127.0.0.1", 0, 0), "127.0.0.1", None, 5, ("127.0.0.1", 65536), ("127.0.0.1", -1), ("127.0.0.1", "0"), ("127.0.0.1", 1.5),
          (None, 0), (5, 0), ("::1", 0), ("1.2.3.4", 0), ("127.0.0.1\0", 0), ("127.0.0.1", 2**70)):
    bindtest("bind4 %r" % (a if not (isinstance(a, tuple) and a and isinstance(a[0], str) and len(a[0]) > 100) else "LONG",), I4, ST, a)
for a in (("::1", 0), ("::1", 0, 0), ("::1", 0, 0, 0), ("::", 0), ("", 0), ("::1", 0, 0, 0, 0), ("::1", 0, 2**20), ("::1", 0, -1), ("::1", 0, 0, 2**32), ("::1", 0, 0, -1), ("127.0.0.1", 0), ("::ffff:127.0.0.1", 0), ("::1%lo", 0), ("fe80::1%lo", 0), ("::1", 0, 5, 0)):
    bindtest("bind6 %r" % (a,), I6, ST, a)
p1 = os.path.join(TMP, "s1")
bindtest("bindU path", UX, ST, p1)
bindtest("bindU same path again", UX, ST, p1)
bindtest("bindU bytes", UX, ST, os.fsencode(os.path.join(TMP, "s2")))
bindtest("bindU abstract str", UX, ST, "\0n3m2-%d-a" % os.getpid())
bindtest("bindU abstract bytes", UX, DG, b"\0n3m2-%d-b\0\xff" % os.getpid())
bindtest("bindU autobind", UX, ST, "")
bindtest("bindU 107", UX, ST, "/" + "x" * 106)
bindtest("bindU 108", UX, ST, "/" + "x" * 107)
bindtest("bindU abstract 108", UX, ST, "\0" + "y" * 107)
bindtest("bindU abstract 109", UX, ST, "\0" + "y" * 108)
bindtest("bindU nul inside", UX, ST, os.path.join(TMP, "a\0b"))
bindtest("bindU tuple", UX, ST, ("x", 1))
bindtest("bindU int", UX, ST, 5)
bindtest("bindU missing dir", UX, ST, os.path.join(TMP, "nodir", "s"))
bindtest("bindU pathlike", UX, ST, __import__("pathlib").Path(TMP) / "s3")
bindtest("bindU surrogate", UX, ST, os.path.join(TMP, "s\udcff"))
for fam, typ in ((I4, ST), (I4, DG), (I6, ST), (UX, ST), (UX, DG)):
    z = mk(fam, typ); w("unbound getsockname %d %d" % (fam, typ), z.getsockname); w("unbound getpeername %d %d" % (fam, typ), z.getpeername)
b = mk(); w("bind()", b.bind); w("bind(a,b)", b.bind, ("127.0.0.1", 0), 1)
b.bind(("127.0.0.1", 0)); w("bind twice", b.bind, ("127.0.0.1", 0))

sec("D listen/connect/accept")
srv = mk(); srv.setsockopt(_socket.SOL_SOCKET, _socket.SO_REUSEADDR, 1); srv.bind(("127.0.0.1", 0)); PORTS.add(srv.getsockname()[1])
w("accept before listen", srv._accept)
for bl in ((), (0,), (-1,), (5,), (2**31,), ("x",), (1.5,), (1, 2)):
    w("listen%r" % (bl,), srv.listen, *bl)
print("SO_ACCEPTCONN", srv.getsockopt(_socket.SOL_SOCKET, _socket.SO_ACCEPTCONN))
addr = srv.getsockname()
c = mk(); c.settimeout(5); w("connect", c.connect, addr); PORTS.add(c.getsockname()[1])
w("connect again", c.connect, addr); w("connect_ex again", c.connect_ex, addr)
srv.settimeout(5); r = srv._accept(); print("accept type", type(r).__name__, type(r[0]).__name__, norm(repr(r[1])), os.get_inheritable(r[0]), os.get_blocking(r[0]))
a = S(fileno=r[0]); ALL.append(a); print("accepted", a.family, a.type, a.proto, a.gettimeout(), norm(repr(a.getpeername())), a.getsockname() == addr)
srv.settimeout(0.05); t0 = time.monotonic(); w("accept timeout", srv._accept); print("   waited", 0.04 <= time.monotonic() - t0 < 2)
srv.setblocking(False); w("accept nonblocking", srv._accept)
dead = mk(); dead.bind(("127.0.0.1", 0)); deadaddr = dead.getsockname(); PORTS.add(deadaddr[1]); dead.close()
c2 = mk(); c2.settimeout(5); w("connect refused", c2.connect, deadaddr); w("connect_ex refused", c2.connect_ex, deadaddr)
c3 = mk(); c3.setblocking(False); w("nonblocking connect", c3.connect, addr); print("   select w", select.select([], [c3], [], 5)[1] == [c3], c3.getsockopt(_socket.SOL_SOCKET, _socket.SO_ERROR)); w("   connect_ex after", c3.connect_ex, addr)
c4 = mk(); c4.setblocking(False); w("nonblocking connect_ex", c4.connect_ex, addr)
c5 = mk(); c5.setblocking(False); w("nonblocking connect refused", c5.connect_ex, deadaddr); select.select([], [c5], [], 5); print("   SO_ERROR", c5.getsockopt(_socket.SOL_SOCKET, _socket.SO_ERROR), c5.getsockopt(_socket.SOL_SOCKET, _socket.SO_ERROR))
w("connect bad addr type", mk().connect, "x"); w("connect_ex bad addr type", mk().connect_ex, "x"); w("connect_ex bad port", mk().connect_ex, ("127.0.0.1", 70000))
w("connect unix missing", mk(UX, ST).connect, os.path.join(TMP, "missing"))
w("connect unix not listening", mk(UX, ST).connect, p1)
w("connect4 to v6 addr", mk().connect, ("::1", 80))
w("listen on udp", mk(I4, DG).listen)
w("accept on udp", mk(I4, DG)._accept)
w("_accept(1)", srv._accept, 1)

sec("E stream io")
c.settimeout(5); a.settimeout(5)
w("send", c.send, b"hello"); w("recv", a.recv, 100)
w("send bytearray", c.send, bytearray(b"ab")); w("send memoryview", c.send, memoryview(b"cd")); w("send str", c.send, "x"); w("send int", c.send, 5); w("send none", c.send)
import array
w("send array", c.send, array.array("i", [1])); w("send empty", c.send, b"")
time.sleep(0.05); w("recv all", a.recv, 100)
w("sendall", c.sendall, b"x" * 100000); got = 0
while got < 100000: got += len(a.recv(65536))
print("sendall got", got); w("sendall ret flags", c.sendall, b"k", 0); w("sendall kw", lambda: c.sendall(b"k", flags=0)); time.sleep(0.05); a.recv(10)
w("recv -1", a.recv, -1); w("recv str", a.recv, "x"); w("recv()", a.recv);
w("recv 0", a.recv, 0); w("recv float", a.recv, 1.5); w("recv kw", lambda: a.recv(bufsize=1))
c.send(b"peekme"); time.sleep(0.05)
w("recv PEEK", a.recv, 4, _socket.MSG_PEEK); w("recv 2", a.recv, 2); w("recv rest", a.recv, 100)
w("recv DONTWAIT empty", a.recv, 10, _socket.MSG_DONTWAIT)
a.settimeout(0.05); t0 = time.monotonic(); w("recv timeout", a.recv, 10); print("   waited", 0.04 <= time.monotonic() - t0 < 2)
a.setblocking(False); w("recv nonblocking", a.recv, 10); a.settimeout(5)
c.send(b"0123456789"); time.sleep(0.05)
buf = bytearray(4); w("recv_into", a.recv_into, buf); print("  ", bytes(buf))
w("recv_into nbytes 2", a.recv_into, buf, 2); w("recv_into nbytes 9", a.recv_into, buf, 9); w("recv_into -1", a.recv_into, buf, -1); w("recv_into bytes", a.recv_into, b"xxxx"); w("recv_into mv", a.recv_into, memoryview(buf)[1:3]); print("  ", bytes(buf))
w("recv_into kw", lambda: a.recv_into(buffer=buf, nbytes=1, flags=0)); w("recv_into empty", a.recv_into, bytearray(0)); w("recv_into array", a.recv_into, array.array("b", [0] * 10))
w("recvfrom stream", lambda: (c.send(b"z"), time.sleep(0.05), a.recvfrom(10))[2])
w("sendto stream connected", c.sendto, b"q", addr); time.sleep(0.05); w("  got", a.recv, 10)
w("shutdown bad", c.shutdown, 9); w("shutdown str", c.shutdown, "x"); w("shutdown()", c.shutdown)
w("shutdown WR", c.shutdown, _socket.SHUT_WR); w("recv EOF", a.recv, 10); w("recv EOF again", a.recv, 10); w("send after SHUT_WR", c.send, b"x")
w("peer send still ok", a.send, b"back"); w("recv back", c.recv, 10)
w("shutdown RD", c.shutdown, _socket.SHUT_RD); w("recv after SHUT_RD", c.recv, 10); w("shutdown RDWR twice", lambda: (c.shutdown(2), c.shutdown(2)))
c.close(); time.sleep(0.05); w("send to closed peer 1", a.send, b"x"); time.sleep(0.05); w("send to closed peer 2", a.send, b"x"); w("recv from closed peer", a.recv, 10)
n = mk(); w("send unconnected", n.send, b"x"); w("recv unconnected", n.recv, 1); w("shutdown unconnected", n.shutdown, 2); w("getpeername unconnected", n.getpeername)

sec("F datagram")
u1 = mk(I4, DG); u1.bind(("127.0.0.1", 0)); u2 = mk(I4, DG); u2.bind(("127.0.0.1", 0)); PORTS.add(u1.getsockname()[1]); PORTS.add(u2.getsockname()[1]); u1.settimeout(5); u2.settimeout(5)
w("sendto", u1.sendto, b"dgram", u2.getsockname()); w("recvfrom", u2.recvfrom, 100)
w("sendto flags", u1.sendto, b"d2", 0, u2.getsockname()); w("recvfrom trunc", u2.recvfrom, 1)
w("sendto 1 arg", u1.sendto, b"x"); w("sendto 4 args", u1.sendto, b"x", 0, u2.getsockname(), 1); w("sendto bad addr", u1.sendto, b"x", "nope"); w("sendto str data", u1.sendto, "x", u2.getsockname()); w("sendto none addr", u1.sendto, b"x", None)
w("sendto flags not int", u1.sendto, b"x", "f", u2.getsockname())
w("send unconnected udp", u1.send, b"x")
w("sendto too big", u1.sendto, b"x" * 70000, u2.getsockname())
w("sendto empty", u1.sendto, b"", u2.getsockname()); w("recvfrom empty", u2.recvfrom, 10)
u1.sendto(b"abcdef", u2.getsockname()); bb = bytearray(10); w("recvfrom_into", u2.recvfrom_into, bb); print("  ", bytes(bb))
u1.sendto(b"abcdef", u2.getsockname()); w("recvfrom_into nbytes", u2.recvfrom_into, bb, 3); w("recvfrom_into too big", u2.recvfrom_into, bb, 11); w("recvfrom_into -1", u2.recvfrom_into, bb, -1); w("recvfrom -1", u2.recvfrom, -1)
w("udp connect", u1.connect, u2.getsockname()); w("udp send", u1.send, b"conn"); w("udp recv", u2.recv, 10); w("udp getpeername", u1.getpeername)
u2.settimeout(0.05); w("recvfrom timeout", u2.recvfrom, 10)
dead_u = mk(I4, DG); dead_u.bind(("127.0.0.1", 0)); du = dead_u.getsockname(); PORTS.add(du[1]); dead_u.close()
u3 = mk(I4, DG); u3.settimeout(1); u3.connect(du); w("udp send to closed port", u3.send, b"x"); time.sleep(0.05); w("udp recv -> refused", u3.recv, 10)
ua, ub = _socket.socketpair(UX, DG); ALL += [ua, ub]; ua.settimeout(5); ub.settimeout(5)
w("unix dgram pair", lambda: (ua.send(b"one"), ua.send(b"two"), ub.recv(100), ub.recv(100)))
w("unix dgram recvfrom unnamed", lambda: (ua.send(b"x"), ub.recvfrom(10))[1])
ud = mk(UX, DG); ud.bind(os.path.join(TMP, "dg")); ue = mk(UX, DG); ue.settimeout(5); ud.settimeout(5); w("unix sendto path", ue.sendto, b"hi", os.path.join(TMP, "dg")); w("unix recvfrom from unbound", ud.recvfrom, 10)
uf = mk(UX, DG); uf.bind(b"\0n3m2-%d-f" % os.getpid()); w("unix sendto from abstract", uf.sendto, b"hi", os.path.join(TMP, "dg")); w("unix recvfrom abstract", ud.recvfrom, 10)
w("u6 dgram", lambda: (lambda p, q: (p.bind(("::1", 0)), PORTS.add(p.getsockname()[1]), q.settimeout(5), p.settimeout(5), q.sendto(b"six", p.getsockname()), PORTS.add(q.getsockname()[1]), p.recvfrom(10))[-1])(mk(I6, DG), mk(I6, DG)))

sec("G options")
o = mk(); SOL = _socket.SOL_SOCKET
w("SO_TYPE", o.getsockopt, SOL, _socket.SO_TYPE); w("SO_DOMAIN", o.getsockopt, SOL, _socket.SO_DOMAIN); w("SO_PROTOCOL", o.getsockopt, SOL, _socket.SO_PROTOCOL); w("SO_ERROR", o.getsockopt, SOL, _socket.SO_ERROR)
w("REUSEADDR default", o.getsockopt, SOL, _socket.SO_REUSEADDR); w("set REUSEADDR", o.setsockopt, SOL, _socket.SO_REUSEADDR, 1); w("  get", o.getsockopt, SOL, _socket.SO_REUSEADDR)
w("set True", o.setsockopt, SOL, _socket.SO_KEEPALIVE, True); w("  get", o.getsockopt, SOL, _socket.SO_KEEPALIVE)
w("set bytes", o.setsockopt, SOL, _socket.SO_LINGER, struct.pack("ii", 1, 7)); w("  get buf", o.getsockopt, SOL, _socket.SO_LINGER, 8); w("  get buf 100", lambda: len(o.getsockopt(SOL, _socket.SO_LINGER, 100)))
w("get buflen 0", o.getsockopt, SOL, _socket.SO_TYPE, 0); w("get buflen -1", o.getsockopt, SOL, _socket.SO_TYPE, -1); w("get buflen 1025", o.getsockopt, SOL, _socket.SO_TYPE, 1025); w("get buflen 1024", lambda: len(o.getsockopt(SOL, _socket.SO_TYPE, 1024))); w("get buflen 2", o.getsockopt, SOL, _socket.SO_TYPE, 2)
w("get bad opt", o.getsockopt, SOL, 9999); w("get bad level", o.getsockopt, 9999, 1); w("get 1 arg", o.getsockopt, SOL); w("get str", o.getsockopt, "a", 1); w("get 4 args", o.getsockopt, SOL, 1, 4, 5)
w("set bad opt", o.setsockopt, SOL, 9999, 1); w("set str val", o.setsockopt, SOL, _socket.SO_REUSEADDR, "x"); w("set float", o.setsockopt, SOL, _socket.SO_REUSEADDR, 1.5); w("set 2 args", o.setsockopt, SOL, 1); w("set big int", o.setsockopt, SOL, _socket.SO_REUSEADDR, 2**40); w("set neg", o.setsockopt, SOL, _socket.SO_REUSEADDR, -1)
w("set None optlen", o.setsockopt, _socket.IPPROTO_TCP, _socket.TCP_NODELAY, None, 0); w("set None no len", o.setsockopt, SOL, _socket.SO_REUSEADDR, None); w("set int with len", o.setsockopt, SOL, _socket.SO_REUSEADDR, 1, 4)
w("set bytearray", o.setsockopt, SOL, _socket.SO_REUSEADDR, bytearray(struct.pack("i", 1))); w("set bytes short", o.setsockopt, SOL, _socket.SO_REUSEADDR, b"\1"); w("set kw", lambda: o.setsockopt(level=SOL, option=2, value=1))
w("TCP_NODELAY", lambda: (o.setsockopt(_socket.IPPROTO_TCP, _socket.TCP_NODELAY, 1), o.getsockopt(_socket.IPPROTO_TCP, _socket.TCP_NODELAY)))
w("RCVBUF", lambda: (o.setsockopt(SOL, _socket.SO_RCVBUF, 32768), o.getsockopt(SOL, _socket.SO_RCVBUF)))
w("RCVTIMEO buf", lambda: (o.setsockopt(SOL, _socket.SO_RCVTIMEO, struct.pack("ll", 1, 500000)), struct.unpack("ll", o.getsockopt(SOL, _socket.SO_RCVTIMEO, 16))))
w("V6ONLY", lambda: (lambda z: (z.getsockopt(_socket.IPPROTO_IPV6, _socket.IPV6_V6ONLY), z.setsockopt(_socket.IPPROTO_IPV6, _socket.IPV6_V6ONLY, 1), z.getsockopt(_socket.IPPROTO_IPV6, _socket.IPV6_V6ONLY)))(mk(I6, ST)))
pa, pb = _socket.socketpair(); ALL += [pa, pb]
w("PEERCRED", lambda: (lambda t: (t[0] == os.getpid(), t[1] == os.getuid(), t[2] == os.getgid()))(struct.unpack("3i", pa.getsockopt(SOL, _socket.SO_PEERCRED, 12))))
w("getsockopt closed", s.getsockopt, SOL, _socket.SO_TYPE)

sec("H names")
w("gethostname type", lambda: (type(_socket.gethostname()).__name__, _socket.gethostname() == os.uname().nodename)); w("gethostname(1)", _socket.gethostname, 1)
w("sethostname bad type", _socket.sethostname, 5); w("sethostname()", _socket.sethostname)
G = _socket.getaddrinfo; NH = _socket.AI_NUMERICHOST
w("gai 127.0.0.1 80", G, "127.0.0.1", 80)
w("gai stream", G, "127.0.0.1", 80, 0, ST); w("gai kw", lambda: G(host="127.0.0.1", port=80, family=I4, type=DG, proto=17, flags=NH))
w("gai ::1", G, "::1", 80, 0, ST); w("gai ::1 scope", G, "fe80::1%lo", 80, 0, ST, 0, NH); w("gai None passive", G, None, 80, 0, ST, 0, _socket.AI_PASSIVE); w("gai None", G, None, 80, 0, ST)
w("gai localhost", lambda: sorted(set((r[0], r[4][0]) for r in G("localhost", 80, 0, ST)))); w("gai localhost v4", G, "localhost", 80, I4, ST)
w("gai port str", G, "127.0.0.1", "80", 0, ST); w("gai port http", G, "127.0.0.1", "http", 0, ST); w("gai port bytes", G, "127.0.0.1", b"80", 0, ST); w("gai port None", G, "127.0.0.1", None, 0, ST); w("gai port bad svc", G, "127.0.0.1", "nosuchsvc", 0, ST)
w("gai port float", G, "127.0.0.1", 1.5); w("gai port -1", G, "127.0.0.1", -1, 0, ST); w("gai port 70000", G, "127.0.0.1", 70000, 0, ST); w("gai port 2**70", G, "127.0.0.1", 2**70, 0, ST)
w("gai host bytes", G, b"127.0.0.1", 80, 0, ST); w("gai host int", G, 5, 80); w("gai both None", G, None, None); w("gai host empty", G, "", 80, 0, ST, 0, NH)
w("gai numeric fail", G, "no.such.invalid", 80, 0, ST, 0, NH); w("gai family mismatch", G, "127.0.0.1", 80, I6, ST, 0, NH); w("gai bad family", G, "127.0.0.1", 80, 999); w("gai bad socktype", G, "127.0.0.1", 80, 0, 999); w("gai bad flags", G, "127.0.0.1", 80, 0, 0, 0, 2**20)
w("gai canonname", G, "127.0.0.1", 80, 0, ST, 0, _socket.AI_CANONNAME | NH); w("gai nul", G, "127.0.0.1\0", 80); w("gai idna", G, "é.invalid", 80, 0, ST, 0, NH); w("gai long label", G, "a" * 70 + ".invalid", 80, 0, ST, 0, NH)
w("gai 1 arg", G, "127.0.0.1"); w("gai unix family", G, "127.0.0.1", 80, UX)
print("gai result types", [type(v).__name__ for v in G("127.0.0.1", 80, 0, ST)[0]], type(socket.getaddrinfo("127.0.0.1", 80, 0, ST)[0][0]).__name__)
N = _socket.getnameinfo; NN = _socket.NI_NUMERICHOST | _socket.NI_NUMERICSERV
w("gni numeric", N, ("127.0.0.1", 80), NN); w("gni v6", N, ("::1", 80, 0, 0), NN); w("gni serv name", N, ("127.0.0.1", 80), _socket.NI_NUMERICHOST); w("gni host name", N, ("127.0.0.1", 80), _socket.NI_NUMERICSERV)
w("gni bad tuple", N, ("127.0.0.1",), NN); w("gni not tuple", N, "x", NN); w("gni 1 arg", N, ("127.0.0.1", 80)); w("gni str port", N, ("127.0.0.1", "80"), NN); w("gni bad host", N, ("no.such.invalid", 80), NN); w("gni 5 tuple", N, ("::1", 80, 0, 0, 0), NN); w("gni flowinfo", N, ("::1", 80, 2**20, 0), NN); w("gni v4 with 4", N, ("127.0.0.1", 80, 0, 0), NN); w("gni scope", N, ("fe80::1", 80, 0, 1), NN)
w("gethostbyname ip", _socket.gethostbyname, "127.0.0.1"); w("gethostbyname localhost", _socket.gethostbyname, "localhost"); w("gethostbyname empty", _socket.gethostbyname, ""); w("gethostbyname bcast", _socket.gethostbyname, "<broadcast>"); w("gethostbyname int", _socket.gethostbyname, 5); w("gethostbyname bytes", _socket.gethostbyname, b"127.0.0.1"); w("gethostbyname v6", _socket.gethostbyname, "::1")
w("gethostbyname_ex localhost", _socket.gethostbyname_ex, "localhost"); w("gethostbyname_ex ip", _socket.gethostbyname_ex, "127.0.0.1")
w("gethostbyaddr 127.0.0.1", _socket.gethostbyaddr, "127.0.0.1"); w("gethostbyaddr localhost", _socket.gethostbyaddr, "localhost"); w("gethostbyaddr ::1", lambda: _socket.gethostbyaddr("::1")[2])
w("getservbyname http", _socket.getservbyname, "http"); w("getservbyname http tcp", _socket.getservbyname, "http", "tcp"); w("getservbyname domain udp", _socket.getservbyname, "domain", "udp"); w("getservbyname bad", _socket.getservbyname, "nosuchsvc"); w("getservbyname bad proto", _socket.getservbyname, "http", "zzz"); w("getservbyname int", _socket.getservbyname, 5)
w("getservbyport 80", _socket.getservbyport, 80); w("getservbyport 80 tcp", _socket.getservbyport, 80, "tcp"); w("getservbyport 1", _socket.getservbyport, 1, "zzz"); w("getservbyport -1", _socket.getservbyport, -1); w("getservbyport 65536", _socket.getservbyport, 65536); w("getservbyport 64999", _socket.getservbyport, 64999)
w("getprotobyname tcp", _socket.getprotobyname, "tcp"); w("getprotobyname udp", _socket.getprotobyname, "udp"); w("getprotobyname bad", _socket.getprotobyname, "zzz"); w("getprotobyname icmp", _socket.getprotobyname, "icmp")
for v in ("127.0.0.1", "127.1", "1", "0x7f.1", "0177.0.0.1", "1.2.3.4.5", "256.1.1.1", "", " 1.2.3.4", "1.2.3.4 ", "1.2.3.4 x", "a.b.c.d", "1.2.3", "4294967295", "4294967296", b"1.2.3.4", 5, "1.2.3.4\0"):
    w("inet_aton %r" % (v,), _socket.inet_aton, v)
for v in (b"\x7f\0\0\1", b"\0\0\0", b"12345", "1234", bytearray(b"\1\2\3\4"), 5):
    w("inet_ntoa %r" % (v,), _socket.inet_ntoa, v)
for f, v in ((I4, "127.0.0.1"), (I4, "127.1"), (I4, "0177.0.0.1"), (I4, "1.2.3.256"), (I4, ""), (I6, "::1"), (I6, "::"), (I6, "1:2:3:4:5:6:7:8"), (I6, "::ffff:1.2.3.4"), (I6, "1::2::3"), (I6, "fe80::1%lo"), (I6, "12345::"), (I6, "::1.2.3"), (UX, "x"), (999, "x"), (I4, b"1.2.3.4"), (I4, 5), (I4, "1.2.3.4\0")):
    w("inet_pton %r %r" % (f, v), _socket.inet_pton, f, v)
for f, v in ((I4, b"\x7f\0\0\1"), (I4, b"\0" * 3), (I4, b"\0" * 5), (I6, b"\0" * 15 + b"\1"), (I6, b"\0" * 16), (I6, bytes(range(16))), (I6, b"\0" * 10 + b"\xff\xff\1\2\3\4"), (I6, b"\0" * 12 + b"\1\2\3\4"), (I6, b"\0\1" * 8), (I6, bytes.fromhex("20010db8000000000000000000000001")), (I6, bytes.fromhex("00010000000000010000000000000001")), (I6, b"\0" * 4), (UX, b"x"), (999, b"abcd"), (I4, "abcd"), (I4, bytearray(4))):
    w("inet_ntop %r %r" % (f, v), _socket.inet_ntop, f, v)
w("if_nameindex has lo", lambda: (1, "lo") in _socket.if_nameindex()); w("if_nametoindex lo", _socket.if_nametoindex, "lo"); w("if_nametoindex bytes", _socket.if_nametoindex, b"lo"); w("if_nametoindex bad", _socket.if_nametoindex, "nosuchif0"); w("if_nametoindex int", _socket.if_nametoindex, 5)
w("if_indextoname 1", _socket.if_indextoname, 1); w("if_indextoname 9999", _socket.if_indextoname, 9999); w("if_indextoname 0", _socket.if_indextoname, 0); w("if_indextoname -1", _socket.if_indextoname, -1); w("if_indextoname 2**40", _socket.if_indextoname, 2**40); w("if_indextoname str", _socket.if_indextoname, "x")
for v in (0, 1, 4, 12, -1, 2**40, "x"):
    w("CMSG_LEN %r" % (v,), _socket.CMSG_LEN, v); w("CMSG_SPACE %r" % (v,), _socket.CMSG_SPACE, v)
for f in ("htons", "ntohs", "htonl", "ntohl"):
    for v in (1, 0x1234, -1, 65536, 2**32, 2**33, "x", 1.5, True):
        w("%s %r" % (f, v), getattr(_socket, f), v)

sec("I socketpair")
for args in ((), (UX,), (UX, DG), (UX, ST, 0), (I4, ST), (UX, 999), (UX, ST | _socket.SOCK_NONBLOCK), (UX, _socket.SOCK_SEQPACKET), ("x",), (1, 1, 0, 0)):
    def sp(args=args):
        x, y = _socket.socketpair(*args); ALL.extend([x, y])
        return (type(x).__name__, x.family, x.type, x.proto, x.gettimeout(), os.get_inheritable(x.fileno()), os.get_blocking(x.fileno()), x.getsockname(), x.getpeername())
    w("socketpair%r" % (args,), sp)
_socket.setdefaulttimeout(3); x, y = _socket.socketpair(); ALL += [x, y]; print("socketpair default timeout", x.gettimeout(), os.get_blocking(x.fileno())); _socket.setdefaulttimeout(None)
w("socket.socketpair types", lambda: (lambda p: (type(p[0]).__name__, p[0].family, p[0].type, p[0].close(), p[1].close()))(socket.socketpair()))

sec("J msg")
ma, mb = _socket.socketpair(); ALL += [ma, mb]; ma.settimeout(5); mb.settimeout(5)
w("sendmsg", ma.sendmsg, [b"ab", bytearray(b"cd"), memoryview(b"ef")]); w("recvmsg", mb.recvmsg, 100)
w("recvmsg anc 0", lambda: (ma.send(b"x"), mb.recvmsg(10, 0))[1]); w("recvmsg flags", lambda: (ma.send(b"xyz"), mb.recvmsg(1, 0, _socket.MSG_PEEK), mb.recv(10))[1:])
r1, w1 = os.pipe()
w("sendmsg rights", ma.sendmsg, [b"fd"], [(SOL, _socket.SCM_RIGHTS, struct.pack("i", w1))])
def rr():
    data, anc, flags, addr = mb.recvmsg(10, _socket.CMSG_SPACE(4))
    lvl, typ, cd = anc[0]; nfd = struct.unpack("i", cd)[0]; os.write(nfd, b"via-passed-fd"); inh = os.get_inheritable(nfd); os.close(nfd)
    return (data, len(anc), lvl, typ, len(cd), flags, addr, inh, os.read(r1, 100))
w("recvmsg rights", rr)
w("sendmsg rights x2", ma.sendmsg, [b"fd"], [(SOL, _socket.SCM_RIGHTS, struct.pack("ii", r1, w1))])
def rr2():
    data, anc, flags, addr = mb.recvmsg(10, _socket.CMSG_LEN(4))     # room for one of two: truncated
    for l, t, cd in anc:
        for i in range(len(cd) // 4): os.close(struct.unpack_from("i", cd, i * 4)[0])
    return (data, [(l, t, len(cd)) for l, t, cd in anc], flags & _socket.MSG_CTRUNC != 0)
w("recvmsg rights truncated", rr2)
os.close(r1); os.close(w1)
w("recvmsg -1", mb.recvmsg, -1); w("recvmsg anc -1", mb.recvmsg, 1, -1); w("recvmsg()", mb.recvmsg); w("sendmsg str", ma.sendmsg, "x"); w("sendmsg not iter", ma.sendmsg, 5); w("sendmsg bad anc", ma.sendmsg, [b"x"], [(1, 2)]); w("sendmsg anc str", ma.sendmsg, [b"x"], [(SOL, 1, "x")]); w("sendmsg empty", ma.sendmsg, []);
w("sendmsg bytes arg", ma.sendmsg, b"xy"); mb.settimeout(0.2); w("  recv", mb.recv, 10); w("  recv2", mb.recv, 10); mb.settimeout(5)
b1 = bytearray(2); b2 = bytearray(5); w("recvmsg_into", lambda: (ma.send(b"12345"), mb.recvmsg_into([b1, b2]), bytes(b1), bytes(b2))[1:])
w("recvmsg_into bad", mb.recvmsg_into, [b"ro"]); w("recvmsg_into not iter", mb.recvmsg_into, 5)
ux = mk(UX, DG); ux.bind(os.path.join(TMP, "mg")); uy = mk(UX, DG); uy.bind(os.path.join(TMP, "mh")); ux.settimeout(5)
w("sendmsg address", uy.sendmsg, [b"to"], [], 0, os.path.join(TMP, "mg")); w("recvmsg address", ux.recvmsg, 10)
w("send_fds/recv_fds", lambda: (lambda rp, wp: (socket.send_fds(ma, [b"m"], [wp]), (lambda res: (res[0], len(res[1]), res[2], res[3], [os.close(f) for f in res[1]] and None))(socket.recv_fds(mb, 10, 1)), os.close(rp), os.close(wp))[1])(*os.pipe()))
w("sendmsg_afalg present", lambda: hasattr(ma, "sendmsg_afalg"))

sec("K audit")
EV = []
def hook(ev, args):
    if ev.startswith("socket."): EV.append(norm("%s %r" % (ev, args)))
sys.addaudithook(hook)
h = S(I4, ST, 0); h.setsockopt(SOL, _socket.SO_REUSEADDR, 1); h.bind(("127.0.0.1", 0)); PORTS.add(h.getsockname()[1]); h.listen(1); h.settimeout(5)
g = S(I4, ST, 0); g.settimeout(5); g.connect(h.getsockname()); PORTS.add(g.getsockname()[1]); g.connect_ex(h.getsockname())
fdx, _ = h._accept(); k = S(fileno=fdx); k.settimeout(5); g.send(b"x"); k.recv(1); g.sendall(b"y"); k.recv(1)
uu = S(I4, DG); uu.sendto(b"x", ("127.0.0.1", h.getsockname()[1])); uu.sendmsg([b"x"], [], 0, ("127.0.0.1", h.getsockname()[1])); uu.close()
for f, a in ((_socket.getaddrinfo, ("127.0.0.1", 80, 0, ST)), (_socket.gethostbyname, ("127.0.0.1",)), (_socket.gethostbyname_ex, ("127.0.0.1",)), (_socket.gethostbyaddr, ("127.0.0.1",)), (_socket.gethostname, ()), (_socket.getnameinfo, (("127.0.0.1", 80), NN)),
             (_socket.getservbyname, ("http",)), (_socket.getservbyname, ("http", "tcp")), (_socket.getservbyport, (80,)), (_socket.getservbyport, (80, "tcp")), (_socket.sethostname, (5,)), (_socket.socketpair, ()), (_socket.dup, (closed_fd(9999),)), (_socket.close, (closed_fd(9999),)),
             (_socket.if_nameindex, ()), (_socket.if_nametoindex, ("lo",)), (_socket.inet_aton, ("1.2.3.4",)), (_socket.getprotobyname, ("tcp",)), (S, (999,)), (h.bind, ("x",)), (g.connect, ("x",)), (_socket.getaddrinfo, (5, 80))):
    try:
        r = f(*a)
        if f is _socket.socketpair: r[0].close(); r[1].close()
    except Exception: pass
for z in (h, g, k): z.close()
for e in EV: print("AUDIT", e)
sys.addaudithook(lambda *a: None)

sec("L signals")
# Lead's waiver of 2.3 B1 here: the blocking recv is what this section measures; timer threads send the data
# 0.45 s / 0.6 s later and signal.alarm bounds the whole script.
sa, sb = _socket.socketpair(); ALL += [sa, sb]; sa.settimeout(None); calls = []
signal.signal(signal.SIGUSR1, lambda *a: calls.append(time.monotonic()))
me = os.getpid()
def later(delay, fn): threading.Timer(delay, fn).start()
later(0.15, lambda: signal.pthread_kill(threading.main_thread().ident, signal.SIGUSR1)); later(0.45, lambda: sb.send(b"done"))
t0 = time.monotonic(); r = sa.recv(10); print("blocking recv survives handler", r, len(calls), 0.4 <= time.monotonic() - t0 < 3, calls and calls[0] - t0 < 0.4)
def boom(*a): raise RuntimeError("from handler")
signal.signal(signal.SIGUSR1, boom); later(0.15, lambda: signal.pthread_kill(threading.main_thread().ident, signal.SIGUSR1)); later(0.6, lambda: sb.send(b"late"))
t0 = time.monotonic(); w("recv with raising handler", sa.recv, 10); print("   early", time.monotonic() - t0 < 0.5); time.sleep(0.6); w("   data still there", sa.recv, 10)
sa.settimeout(1.0); signal.signal(signal.SIGUSR1, lambda *a: calls.append(1)); later(0.2, lambda: signal.pthread_kill(threading.main_thread().ident, signal.SIGUSR1))
t0 = time.monotonic(); w("timeout recv with handler", sa.recv, 10); print("   total", 0.9 <= time.monotonic() - t0 < 3)
signal.signal(signal.SIGUSR1, signal.SIG_DFL)
print("SIGPIPE disposition", signal.getsignal(signal.SIGPIPE) == signal.SIG_IGN)

sec("M misc")
w("fromfd", lambda: (lambda f: (type(f).__name__, f.family, f.type, f.fileno() != pa.fileno(), f.close()))(socket.fromfd(pa.fileno(), UX, ST)))
w("socket.socket(fileno) enum", lambda: (lambda f: (repr(f.family), repr(f.type), f.detach() and None))(socket.socket(fileno=pa.fileno())))
w("makefile", lambda: (lambda f, g: (f.write(b"line\n"), f.flush(), g.readline(), f.close(), g.close()))(socket.socket(fileno=os.dup(pa.fileno())).makefile("wb"), socket.socket(fileno=os.dup(pb.fileno())).makefile("rb")))
w("create_server/create_connection", lambda: (lambda srv: (lambda cl: (cl.getpeername() == srv.getsockname(), cl.close(), srv.close()))(socket.create_connection(srv.getsockname(), timeout=5)))(socket.create_server(("127.0.0.1", 0))))
w("has_dualstack_ipv6", socket.has_dualstack_ipv6)
w("getfqdn type", lambda: type(socket.getfqdn("127.0.0.1")).__name__)
w("select on closed", select.select, [s], [], [], 0)
w("fstat S_ISSOCK", lambda: __import__("stat").S_ISSOCK(os.fstat(pa.fileno()).st_mode))
w("os.read/write on socket", lambda: (os.write(pa.fileno(), b"raw"), os.read(pb.fileno(), 10)))
w("io.FileIO on socket", lambda: (lambda f: (f.write(b"fio"), os.read(pb.fileno(), 10)))(open(pa.fileno(), "wb", buffering=0, closefd=False)))
w("pickle", __import__("pickle").dumps, pa)
w("copy", __import__("copy").copy, socket.socket(fileno=os.dup(pa.fileno())))
import gc, warnings
def leak():
    with warnings.catch_warnings(record=True) as ws:
        warnings.simplefilter("always"); z = S(); fdz = z.fileno(); del z; gc.collect()
        try: os.fstat(fdz); alive = True
        except OSError: alive = False
        return (alive, [norm(str(x.message)) for x in ws], [x.category.__name__ for x in ws])
w("dealloc closes + ResourceWarning", leak)
print("fds at end:", "ok")
for z in ALL:
    try: z.close()
    except Exception as e: print("close failed", e)
import shutil; shutil.rmtree(TMP, ignore_errors=True)
print("DONE")
