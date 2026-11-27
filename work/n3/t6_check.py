# SPDX-License-Identifier: GPL-3.0-or-later
# N3 ticket 6 check: stream and datagram I/O of the POSIX _socket. Run under CPython and pyJVM on each lane; the outputs
# must be equal. Part 1 is the draft case tests/conformance/socket_posix_basic.py without its getsockopt/setsockopt lines
# (those need ticket 8) and without its hasattr(_socket, "CAPI") column (plan 1.1: CAPI is absent in N3); part 2 is sections C, D, E and F of work/n3/measure/m2.py, adapted to 2.3 as noted there.
# SAFETY (n3_plan 2.3): loopback (127.0.0.1, ::1) and AF_UNIX paths in a directory made with tempfile, abstract names
# with this script's pid; no name needs DNS (numeric hosts, "localhost" with AF_INET; the scoped "%lo" hosts of m2 are
# left out); every bind uses port 0; the only connections to a port not held are the refused checks against ports this
# script bound and closed a moment earlier; wildcard and broadcast binds are on sockets that never listen and are closed
# at once; every socket that can block has a timeout of at most 10 s; descriptors given to fileno=, dup and close are
# this script's own (9999 only after checking this process does not hold it); every socket is closed; signal.alarm
# backstop. Not to be run as root.
import os
import sys
if os.getuid() == 0: sys.exit("do not run as root")
import signal
signal.alarm(150)
import _socket
import errno
import re
import select
import socket
import struct
import tempfile
import time

def w(label, f, *a, **k):
    try:
        print(label, repr(f(*a, **k)))
    except BaseException as e:
        print(label, type(e).__name__, getattr(e, "errno", None), str(e)[:80])

def fdn(text):
    return re.sub(r"fd=\d+", "fd=N", text)

def ws(label, sock, name, *a):
    try:
        w(label, getattr(sock, name), *a)
    finally:
        sock.close()

def closed_fd(n):
    # 2.3 D3: 9999 only shows EBADF; refuse to go on if this process holds it.
    try: os.fstat(n)
    except OSError: return n
    raise SystemExit("descriptor %d is open here; refusing to use it" % n)

print("== part 1: socket_posix_basic without options")
tmp = tempfile.mkdtemp(prefix="pyjvm-sock")

# constants and module shape
print(socket.AF_UNIX, socket.AF_INET, socket.AF_INET6, socket.SOCK_STREAM, socket.SOCK_DGRAM, socket.SOCK_NONBLOCK, socket.SOCK_CLOEXEC,
      socket.SOL_SOCKET, socket.SO_REUSEADDR, socket.SO_ERROR, socket.SO_TYPE, socket.SOMAXCONN, socket.IPPROTO_TCP, socket.TCP_NODELAY,
      socket.MSG_PEEK, socket.MSG_DONTWAIT, socket.MSG_NOSIGNAL, socket.SCM_RIGHTS, socket.SHUT_RDWR, socket.has_ipv6)
print(socket.timeout is TimeoutError, socket.error is OSError, _socket.socket is _socket.SocketType, issubclass(socket.gaierror, OSError),
      socket.gaierror.__module__, socket.herror.__name__, socket.getdefaulttimeout())
print(repr(socket.AF_UNIX), repr(socket.SOCK_DGRAM), hasattr(socket, "AF_PACKET"))

# creation, attributes, repr, close
s = socket.socket()
print(s.family, s.type, s.proto, s.gettimeout(), s.getblocking(), s.fileno() > 2, os.get_inheritable(s.fileno()), s.getsockname())
print(fdn(repr(s)))
r = _socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
print(fdn(repr(r)), r.getsockname())
r.close()
print(repr(r), r.fileno())
s.close()
s.close()
print(repr(s), s.fileno(), s._closed)
w("recv closed", s.recv, 1)
n = socket.socket(socket.AF_INET, socket.SOCK_STREAM | socket.SOCK_NONBLOCK)
print(n.type == socket.SOCK_STREAM, n.gettimeout(), n.getblocking(), os.get_blocking(n.fileno()))
n.close()
w("family 999", socket.socket, 999)
w("type 999", socket.socket, socket.AF_INET, 999)
w("fileno -1", socket.socket, fileno=-1)
w("fileno closed", socket.socket, fileno=closed_fd(9999))
pr, pw = os.pipe()
w("fileno pipe", socket.socket, fileno=pr)
os.close(pr)
os.close(pw)

# AF_UNIX stream pair
a, b = socket.socketpair()
a.settimeout(10)
b.settimeout(10)
print(type(a).__name__, a.family, a.type, a.proto, repr(a.getsockname()), repr(a.getpeername()), os.get_inheritable(a.fileno()))
print(a.send(b"hello"), b.recv(100))
a.sendall(b"abc" * 3)
buf = bytearray(20)
k = b.recv_into(buf)
print(k, bytes(buf[:k]))
w("recv negative", a.recv, -1)
w("send str", a.send, "x")
w("recv_into bytes", a.recv_into, b"xx")
print(a.send(b"peek"), b.recv(2, socket.MSG_PEEK), b.recv(10))
w("MSG_DONTWAIT", b.recv, 10, socket.MSG_DONTWAIT)

# timeouts and non-blocking mode
b.setblocking(False)
print(b.gettimeout(), b.getblocking(), os.get_blocking(b.fileno()))
w("recv would block", b.recv, 10)
b.settimeout(0.05)
print(b.gettimeout(), b.getblocking(), os.get_blocking(b.fileno()))
t0 = time.monotonic()
w("recv timeout", b.recv, 10)
print(0.04 <= time.monotonic() - t0 < 5)
b.settimeout(None)
print(b.gettimeout(), b.getblocking(), os.get_blocking(b.fileno()))
w("settimeout -1", b.settimeout, -1)
w("settimeout nan", b.settimeout, float("nan"))
socket.setdefaulttimeout(2.5)
try:
    d = socket.socket()
    print(d.gettimeout(), socket.getdefaulttimeout())
    d.close()
finally:
    socket.setdefaulttimeout(None)
w("setdefaulttimeout -1", socket.setdefaulttimeout, -1)

# select and shutdown
b.settimeout(10)
print(select.select([a, b], [a, b], [], 0) == ([], [a, b], []))
a.send(b"!")
print(select.select([a, b], [], [], 5) == ([b], [], []), b.recv(5))
a.shutdown(socket.SHUT_WR)
print(b.recv(10), b.recv(10))
w("send after SHUT_WR", a.send, b"x")
print(b.send(b"back"), a.recv(10))
w("shutdown bad", a.shutdown, 9)

# dup, detach, fromfd, fileno=
c = b.dup()
print(type(c).__name__, c.fileno() != b.fileno(), c.family == b.family, c.gettimeout(), os.get_inheritable(c.fileno()))
fd = c.detach()
print(c.fileno(), fd > 2)
e = socket.socket(fileno=fd)
print(e.family, e.type, e.proto)
f = socket.fromfd(e.fileno(), socket.AF_UNIX, socket.SOCK_STREAM)
print(f.fileno() != e.fileno(), f.send(b"dup"), a.recv(10))
for x in (a, b, e, f):
    x.close()
w("dup bad", _socket.dup, closed_fd(9999))
w("close bad", _socket.close, closed_fd(9999))

# AF_UNIX: path, abstract namespace, datagrams
path = os.path.join(tmp, "srv")
us = socket.socket(socket.AF_UNIX)
us.bind(path)
us.listen()
us.settimeout(10)
print(us.getsockname() == path, os.path.exists(path))
ws("bind in use", socket.socket(socket.AF_UNIX), "bind", path)
uc = socket.socket(socket.AF_UNIX)
uc.settimeout(10)
uc.connect(path)
ua, peer = us.accept()
ua.settimeout(10)
print(repr(peer), repr(uc.getsockname()), uc.getpeername() == path, ua.gettimeout(), uc.send(b"unix"), ua.recv(10))
for x in (uc, ua, us):
    x.close()
ws("connect missing", socket.socket(socket.AF_UNIX), "connect", os.path.join(tmp, "missing"))
ws("connect not listening", socket.socket(socket.AF_UNIX), "connect", path)
ws("path too long", socket.socket(socket.AF_UNIX), "bind", os.path.join(tmp, "x" * 120))
ws("bind tuple", socket.socket(socket.AF_UNIX), "bind", ("x", 1))
ab = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
name = b"\0pyjvm-sock-%d" % os.getpid()
ab.bind(name)
ab.settimeout(10)
print(ab.getsockname() == name, type(ab.getsockname()).__name__)
ud = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
print(ud.sendto(b"dgram", name), ab.recvfrom(100))
ud.bind(os.path.join(tmp, "dg"))
print(ud.sendto(b"named", name), ab.recvfrom(100)[1] == os.path.join(tmp, "dg"))
ab.close()
ud.close()
p, q = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
p.settimeout(10)
q.settimeout(10)
print(p.type, p.send(b"one"), p.send(b"two"), q.recv(100), q.recv(100))
p.close()
q.close()
w("socketpair inet", socket.socketpair, socket.AF_INET)

# TCP on loopback
srv = socket.socket()
srv.bind(("127.0.0.1", 0))
host, port = srv.getsockname()
print(host, 1024 <= port <= 65535)
w("accept before listen", srv.accept)
srv.listen(5)
srv.settimeout(0.05)
w("accept timeout", srv.accept)
srv.settimeout(10)
cl = socket.socket()
cl.settimeout(10)
cl.connect(("127.0.0.1", port))
conn, addr = srv.accept()
conn.settimeout(10)
print(type(conn).__name__, addr == cl.getsockname(), conn.getpeername() == addr, conn.getsockname() == (host, port), conn.gettimeout(),
      conn.family, conn.type, conn.proto, os.get_inheritable(conn.fileno()))
print(fdn(repr(conn)).replace("%d)" % port, "P)").replace("%d)" % addr[1], "Q)"))
cl.sendall(b"x" * 200000)
got = 0
while got < 200000:
    got += len(conn.recv(65536))
print(got)
w("connect again", cl.connect_ex, ("127.0.0.1", port))
rf = conn.makefile("rb")
wf = cl.makefile("wb")
wf.write(b"line one\nline two\n")
wf.flush()
print(rf.readline(), rf.readline())
rf.close()
wf.close()
cl.close()
print(conn.recv(10))
conn.close()

# non-blocking connect and accept with select
nb = socket.socket()
nb.setblocking(False)
print(nb.connect_ex(("127.0.0.1", port)) in (0, errno.EINPROGRESS))
print(select.select([], [nb], [], 10)[1] == [nb])
print(select.select([srv], [], [], 10)[0] == [srv])
srv.setblocking(False)
conn, addr = srv.accept()
print(conn.getblocking(), conn.gettimeout())
w("accept would block", srv.accept)
conn.close()
nb.close()

# refused, context managers
srv.close()
rc = socket.socket()
rc.settimeout(10)
w("connect refused", rc.connect, ("127.0.0.1", port))
print(rc.connect_ex(("127.0.0.1", port)) == errno.ECONNREFUSED)
rc.close()
with socket.socket() as cs:
    cs.bind(("127.0.0.1", 0))
    cs.listen()
    cs.settimeout(10)
    with socket.socket() as cc:
        cc.settimeout(10)
        cc.connect(cs.getsockname())
        sc, _ = cs.accept()
        with sc:
            sc.settimeout(10)
            cc.sendall(b"created")
            print(sc.recv(10), cc.gettimeout())
print(cs.fileno(), cc.fileno())
ws("bind bad tuple", socket.socket(), "bind", ("127.0.0.1",))
ws("bind bad port", socket.socket(), "bind", ("127.0.0.1", 70000))
ws("bind str", socket.socket(), "bind", "127.0.0.1")
ws("bind v6 on v4", socket.socket(), "bind", ("::1", 0))
ws("send unconnected", socket.socket(), "send", b"x")
ws("recv unconnected", socket.socket(), "recv", 1)

# UDP on loopback, IPv4 and IPv6
u1 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
u2 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
u1.bind(("127.0.0.1", 0))
u2.bind(("127.0.0.1", 0))
u1.settimeout(10)
u2.settimeout(10)
print(u1.sendto(b"ping", u2.getsockname()), u2.recvfrom(100) == (b"ping", u1.getsockname()))
print(u1.sendto(b"flags", 0, u2.getsockname()), u2.recvfrom(2)[0])
bb = bytearray(8)
u1.sendto(b"into", u2.getsockname())
k, src = u2.recvfrom_into(bb)
print(k, bytes(bb[:k]), src == u1.getsockname())
u1.connect(u2.getsockname())
print(u1.send(b"conn"), u2.recv(10), u1.getpeername() == u2.getsockname())
w("sendto 1 arg", u2.sendto, b"x")
w("sendto bad addr", u2.sendto, b"x", "nope")
w("send unconnected udp", u2.send, b"x")
w("sendto too big", u2.sendto, b"x" * 70000, u1.getsockname())
u2.settimeout(0.05)
w("recvfrom timeout", u2.recvfrom, 10)
u1.close()
u2.close()
v1 = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
v2 = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
v1.bind(("::1", 0))
v1.settimeout(10)
print(len(v1.getsockname()), v1.getsockname()[0], v1.getsockname()[2:], v2.sendto(b"six", v1.getsockname()), v1.recvfrom(10)[0])
v6 = socket.socket(socket.AF_INET6)
w("flowinfo", v6.bind, ("::1", 0, 2**20))
for x in (v1, v2, v6):
    x.close()

# descriptors are ordinary kernel descriptors
a, b = socket.socketpair()
import stat
print(stat.S_ISSOCK(os.fstat(a.fileno()).st_mode), os.write(a.fileno(), b"raw"), os.read(b.fileno(), 10))
os.set_blocking(b.fileno(), False)
w("os.read nonblocking", os.read, b.fileno(), 10)
a.close()
b.close()
import shutil
shutil.rmtree(tmp, ignore_errors=True)
print("part 1 done")

# ---- part 2: m2.py sections C-F ----------------------------------------------------------------------------------
S = _socket.socket
ALL = []
PORTS = set()
def mk(*a, **k):
    s = S(*a, **k); ALL.append(s); return s
def norm(t):
    t = re.sub(r"fd=\d+", "fd=N", t)
    for p in sorted(PORTS, reverse=True): t = t.replace(str(p), "PORT")
    return t.replace(TMP, "TMP").replace(str(os.getpid()), "PID")
def mw(label, f, *a, **k):
    try:
        r = f(*a, **k)
        print(norm("%s -> %r" % (label, r)))
        return r
    except BaseException as e:
        print(norm("%s !! %s errno=%r args=%r" % (label, type(e).__name__, getattr(e, "errno", None), e.args)))
def sec(t): print("==", t)
TMP = tempfile.mkdtemp(prefix="n3t6")

sec("C addresses")
def bindtest(label, fam, typ, addr, show=None):
    # closed at once: wildcard and broadcast binds never listen (2.3 A1)
    b = S(fam, typ)
    try:
        b.bind(addr); n = b.getsockname()
        if isinstance(n, tuple): PORTS.add(n[1])
        print(norm("%s -> %r" % (label, show(n) if show else n)))
    except BaseException as e:
        print(norm("%s !! %s errno=%r args=%r" % (label, type(e).__name__, getattr(e, "errno", None), e.args)))
    finally:
        b.close()
I4, I6, UX, ST, DG = _socket.AF_INET, _socket.AF_INET6, _socket.AF_UNIX, _socket.SOCK_STREAM, _socket.SOCK_DGRAM
for a in (("127.0.0.1", 0), ("", 0), ("<broadcast>", 0), ("localhost", 0), ("127.1", 0), ("0.0.0.0", 0), (b"127.0.0.1", 0), (bytearray(b"127.0.0.1"), 0), ["127.0.0.1", 0],
          ("127.0.0.1",), ("127.0.0.1", 0, 0), "127.0.0.1", None, 5, ("127.0.0.1", 65536), ("127.0.0.1", -1), ("127.0.0.1", "0"), ("127.0.0.1", 1.5),
          (None, 0), (5, 0), ("::1", 0), ("1.2.3.4", 0), ("127.0.0.1\0", 0), ("127.0.0.1", 2**70)):
    bindtest("bind4 %r" % (a,), I4, ST, a)
for a in (("::1", 0), ("::1", 0, 0), ("::1", 0, 0, 0), ("::", 0), ("", 0), ("::1", 0, 0, 0, 0), ("::1", 0, 2**20), ("::1", 0, -1), ("::1", 0, 0, 2**32), ("::1", 0, 0, -1), ("127.0.0.1", 0), ("::ffff:127.0.0.1", 0), ("::1", 0, 5, 0)):
    bindtest("bind6 %r" % (a,), I6, ST, a)
p1 = os.path.join(TMP, "s1")
hold = mk(UX, ST); hold.bind(p1)
print(norm("bindU path -> %r" % (hold.getsockname(),)))
bindtest("bindU same path again", UX, ST, p1)
bindtest("bindU bytes", UX, ST, os.fsencode(os.path.join(TMP, "s2")))
bindtest("bindU abstract str", UX, ST, "\0n3t6-%d-a" % os.getpid())
bindtest("bindU abstract bytes", UX, DG, b"\0n3t6-%d-b\0\xff" % os.getpid())
bindtest("bindU autobind", UX, ST, "", show=lambda n: (type(n).__name__, len(n), n[:1]))
fill = 107 - len(os.fsencode(TMP)) - 1
bindtest("bindU 107", UX, ST, os.path.join(TMP, "x" * fill), show=lambda n: len(os.fsencode(n)))
bindtest("bindU 108", UX, ST, os.path.join(TMP, "y" * (fill + 1)))
ab108 = ("\0n3t6-%d-" % os.getpid()).ljust(108, "z")
bindtest("bindU abstract 108", UX, ST, ab108, show=lambda n: (len(n), n == os.fsencode(ab108)))
bindtest("bindU abstract 109", UX, ST, ab108 + "z")
bindtest("bindU nul inside", UX, ST, os.path.join(TMP, "a\0b"))
bindtest("bindU tuple", UX, ST, ("x", 1))
bindtest("bindU int", UX, ST, 5)
bindtest("bindU missing dir", UX, ST, os.path.join(TMP, "nodir", "s"))
class PathLike:
    # m2 used pathlib.Path; a minimal os.PathLike gives the same TypeError without importing pathlib
    def __fspath__(self): return os.path.join(TMP, "s3")
bindtest("bindU pathlike", UX, ST, PathLike())
bindtest("bindU surrogate", UX, ST, os.path.join(TMP, "s\udcff"))
for fam, typ in ((I4, ST), (I4, DG), (I6, ST), (UX, ST), (UX, DG)):
    z = mk(fam, typ); mw("unbound getsockname %d %d" % (fam, typ), z.getsockname); mw("unbound getpeername %d %d" % (fam, typ), z.getpeername)
b = mk(); mw("bind()", b.bind); mw("bind(a,b)", b.bind, ("127.0.0.1", 0), 1)
b.bind(("127.0.0.1", 0)); PORTS.add(b.getsockname()[1]); mw("bind twice", b.bind, ("127.0.0.1", 0))
mw("getsockname(1)", b.getsockname, 1); mw("getpeername(1)", b.getpeername, 1)

sec("D listen/connect/accept")
srv = mk(); srv.bind(("127.0.0.1", 0)); PORTS.add(srv.getsockname()[1])
mw("accept before listen", srv._accept)
for bl in ((), (0,), (-1,), (5,), (2**31,), (-2**40,), (2**63,), ("x",), (1.5,), (1, 2)):
    mw("listen%r" % (bl,), srv.listen, *bl)
addr = srv.getsockname()
c = mk(); c.settimeout(5); mw("connect", c.connect, addr); PORTS.add(c.getsockname()[1])
mw("connect again", c.connect, addr); mw("connect_ex again", c.connect_ex, addr)
srv.settimeout(5); r = srv._accept(); print("accept type", type(r).__name__, type(r[0]).__name__, norm(repr(r[1])), os.get_inheritable(r[0]), os.get_blocking(r[0]))
a = S(fileno=r[0]); ALL.append(a); print("accepted", a.family, a.type, a.proto, a.gettimeout(), norm(repr(a.getpeername())), a.getsockname() == addr)
srv.settimeout(0.05); t0 = time.monotonic(); mw("accept timeout", srv._accept); print("   waited", 0.04 <= time.monotonic() - t0 < 2)
srv.setblocking(False); mw("accept nonblocking", srv._accept)
dead = mk(); dead.bind(("127.0.0.1", 0)); deadaddr = dead.getsockname(); PORTS.add(deadaddr[1]); dead.close()
c2 = mk(); c2.settimeout(5); mw("connect refused", c2.connect, deadaddr); mw("connect_ex refused", c2.connect_ex, deadaddr)
c3 = mk(); c3.setblocking(False); mw("nonblocking connect", c3.connect, addr); print("   select w", select.select([], [c3], [], 5)[1] == [c3]); mw("   connect_ex after", c3.connect_ex, addr)
c4 = mk(); c4.setblocking(False); mw("nonblocking connect_ex", c4.connect_ex, addr)
c5 = mk(); c5.setblocking(False); mw("nonblocking connect refused", c5.connect_ex, deadaddr); print("   select w", select.select([], [c5], [], 5)[1] == [c5]); mw("   connect_ex after refused", c5.connect_ex, deadaddr)
mw("connect bad addr type", mk().connect, "x"); mw("connect_ex bad addr type", mk().connect_ex, "x"); mw("connect_ex bad port", mk().connect_ex, ("127.0.0.1", 70000))
mw("connect unix missing", mk(UX, ST).connect, os.path.join(TMP, "missing"))
mw("connect unix not listening", mk(UX, ST).connect, p1)
mw("connect4 to v6 addr", mk().connect, ("::1", 0))
mw("listen on udp", mk(I4, DG).listen)
mw("accept on udp", mk(I4, DG)._accept)
for fam, typ in ((I4, DG), (I4, ST)):
    # timeout socket that is not listening: CPython waits first (a datagram socket never becomes readable: TimeoutError;
    # an unconnected stream socket reports POLLHUP at once: EINVAL)
    z = mk(fam, typ); z.settimeout(0.2); t0 = time.monotonic(); mw("accept timeout socket not listening %d" % typ, z._accept)
    print("   waited", 0.15 <= time.monotonic() - t0 < 2 if typ == DG else time.monotonic() - t0 < 1.0)
mw("_accept(1)", srv._accept, 1)
mw("connect()", c.connect); mw("connect_ex(1, 2)", c.connect_ex, 1, 2)
z = mk(); z.close(); mw("connect closed", z.connect, addr); mw("connect_ex closed", z.connect_ex, addr); mw("bind closed", z.bind, ("127.0.0.1", 0)); mw("listen closed", z.listen)
mw("accept closed", z._accept); mw("getsockname closed", z.getsockname); mw("shutdown closed", z.shutdown, 2); mw("send closed", z.send, b"x"); mw("sendall closed", z.sendall, b"x")
mw("recv(0) closed", z.recv, 0); mw("recv_into(empty) closed", z.recv_into, bytearray(0)); mw("recvfrom closed", z.recvfrom, 1); mw("sendto closed", z.sendto, b"x", addr)

sec("E stream io")
c.settimeout(5); a.settimeout(5)
mw("send", c.send, b"hello"); mw("recv", a.recv, 100)
mw("send bytearray", c.send, bytearray(b"ab")); mw("send memoryview", c.send, memoryview(b"cd")); mw("send str", c.send, "x"); mw("send int", c.send, 5); mw("send none", c.send)
import array
mw("send array", c.send, array.array("i", [1])); mw("send empty", c.send, b"")
time.sleep(0.05); mw("recv all", a.recv, 100)
mw("send flags str", c.send, b"x", "f"); mw("send flags float", c.send, b"x", 1.5); mw("send None", c.send, None); mw("sendall str", c.sendall, "x"); mw("sendall flags str", c.sendall, b"x", "f")
mw("sendall", c.sendall, b"x" * 100000); got = 0
while got < 100000: got += len(a.recv(65536))
print("sendall got", got); mw("sendall ret flags", c.sendall, b"k", 0); mw("sendall kw", lambda: c.sendall(b"k", flags=0)); time.sleep(0.05); a.recv(10)
mw("send kw", lambda: c.send(b"k", flags=0))
mw("recv -1", a.recv, -1); mw("recv str", a.recv, "x"); mw("recv()", a.recv);
mw("recv 0", a.recv, 0); mw("recv float", a.recv, 1.5); mw("recv kw", lambda: a.recv(bufsize=1))
mw("recv 3 args", a.recv, 1, 0, 1); mw("recv 2**63", a.recv, 2**63); mw("recv flags 2**40", a.recv, 1, 2**40); mw("recv flags str", a.recv, 1, "f"); mw("recv None", a.recv, None)
c.send(b"peekme"); time.sleep(0.05)
mw("recv PEEK", a.recv, 4, _socket.MSG_PEEK); mw("recv 2", a.recv, 2); mw("recv rest", a.recv, 100)
mw("recv DONTWAIT empty", a.recv, 10, _socket.MSG_DONTWAIT)
a.settimeout(0.05); t0 = time.monotonic(); mw("recv timeout", a.recv, 10); print("   waited", 0.04 <= time.monotonic() - t0 < 2)
a.setblocking(False); mw("recv nonblocking", a.recv, 10); a.settimeout(5)
c.send(b"0123456789"); time.sleep(0.05)
buf = bytearray(4); mw("recv_into", a.recv_into, buf); print("  ", bytes(buf))
mw("recv_into nbytes 2", a.recv_into, buf, 2); mw("recv_into nbytes 9", a.recv_into, buf, 9); mw("recv_into -1", a.recv_into, buf, -1); mw("recv_into bytes", a.recv_into, b"xxxx"); mw("recv_into mv", a.recv_into, memoryview(buf)[1:3]); print("  ", bytes(buf))
mw("recv_into kw", lambda: a.recv_into(buffer=buf, nbytes=1, flags=0)); mw("recv_into empty", a.recv_into, bytearray(0)); mw("recv_into array", a.recv_into, array.array("b", [0] * 10))
mw("recv_into()", a.recv_into); mw("recv_into 4 args", a.recv_into, buf, 1, 0, 1); mw("recv_into bad kw", lambda: a.recv_into(buf, foo=1)); mw("recv_into ro mv", a.recv_into, memoryview(b"ro"))
mw("recv_into str", a.recv_into, "str"); mw("recv_into nbytes str", a.recv_into, buf, "n"); mw("recv_into flags str", a.recv_into, buf, 1, "f"); mw("recv_into nbytes kw big", lambda: a.recv_into(bytearray(2), nbytes=3))
mw("recv_into buffer twice", lambda: a.recv_into(buf, buffer=buf))
mw("recvfrom stream", lambda: (c.send(b"z"), time.sleep(0.05), a.recvfrom(10))[2])
mw("sendto stream connected", c.sendto, b"q", addr); time.sleep(0.05); mw("  got", a.recv, 10)
mw("shutdown bad", c.shutdown, 9); mw("shutdown str", c.shutdown, "x"); mw("shutdown()", c.shutdown); mw("shutdown big", c.shutdown, 2**40); mw("shutdown float", c.shutdown, 1.5)
mw("shutdown WR", c.shutdown, _socket.SHUT_WR); mw("recv EOF", a.recv, 10); mw("recv EOF again", a.recv, 10); mw("send after SHUT_WR", c.send, b"x")
mw("peer send still ok", a.send, b"back"); mw("recv back", c.recv, 10)
mw("shutdown RD", c.shutdown, _socket.SHUT_RD); mw("recv after SHUT_RD", c.recv, 10); mw("shutdown RDWR twice", lambda: (c.shutdown(2), c.shutdown(2)))
c.close(); time.sleep(0.05); mw("send to closed peer 1", a.send, b"x"); time.sleep(0.05); mw("send to closed peer 2", a.send, b"x"); mw("recv from closed peer", a.recv, 10)
n = mk(); mw("send unconnected", n.send, b"x"); mw("recv unconnected", n.recv, 1); mw("shutdown unconnected", n.shutdown, 2); mw("getpeername unconnected", n.getpeername)
pa, pb = _socket.socketpair(); ALL += [pa, pb]; pb.close()
mw("unix send to closed 1", pa.send, b"x"); mw("unix sendall to closed", pa.sendall, b"x"); mw("unix recv closed", pa.recv, 10)
pa, pb = _socket.socketpair(); ALL += [pa, pb]
mw("blocking recv DONTWAIT", pa.recv, 10, _socket.MSG_DONTWAIT); mw("blocking recvfrom DONTWAIT", pa.recvfrom, 10, _socket.MSG_DONTWAIT); mw("blocking recv_into DONTWAIT", pa.recv_into, bytearray(4), 0, _socket.MSG_DONTWAIT)
pb.send(b"ok"); time.sleep(0.05); mw("blocking recv DONTWAIT data", pa.recv, 10, _socket.MSG_DONTWAIT)
pa.setblocking(False); mw("nonblocking send big", lambda: pa.send(b"q" * (4 << 20)) < (4 << 20)); mw("nonblocking send full", lambda: [pa.send(b"q" * 65536) for i in range(1000)])
mw("nonblocking sendall full", pa.sendall, b"r" * 65536)
pa.settimeout(0.2); mw("sendall timeout", pa.sendall, b"z" * (4 << 20))
pa.close(); pb.close()
pa, pb = _socket.socketpair(); ALL += [pa, pb]; pa.settimeout(5); pb.settimeout(5)
pb.send(b"abcdefghij"); time.sleep(0.05); mw("recv WAITALL available", pa.recv, 10, _socket.MSG_WAITALL)
pb.send(b"xyz"); pb.shutdown(_socket.SHUT_WR); mw("recv WAITALL then EOF timeout socket", pa.recv, 10, _socket.MSG_WAITALL)
pa.close(); pb.close()

sec("F datagram")
u1 = mk(I4, DG); u1.bind(("127.0.0.1", 0)); u2 = mk(I4, DG); u2.bind(("127.0.0.1", 0)); PORTS.add(u1.getsockname()[1]); PORTS.add(u2.getsockname()[1]); u1.settimeout(5); u2.settimeout(5)
mw("sendto", u1.sendto, b"dgram", u2.getsockname()); mw("recvfrom", u2.recvfrom, 100)
mw("sendto flags", u1.sendto, b"d2", 0, u2.getsockname()); mw("recvfrom trunc", u2.recvfrom, 1)
mw("sendto 1 arg", u1.sendto, b"x"); mw("sendto 4 args", u1.sendto, b"x", 0, u2.getsockname(), 1); mw("sendto bad addr", u1.sendto, b"x", "nope"); mw("sendto str data", u1.sendto, "x", u2.getsockname()); mw("sendto none addr", u1.sendto, b"x", None)
mw("sendto flags not int", u1.sendto, b"x", "f", u2.getsockname())
mw("sendto()", u1.sendto); mw("sendto kw", lambda: u1.sendto(b"x", flags=0))
ua2 = u2.getsockname()
mw("sendto(data, addr, flags)", u1.sendto, b"x", ua2, 0); mw("sendto(data, 0)", u1.sendto, b"x", 0); mw("sendto(addr, data)", u1.sendto, ua2, b"x"); mw("sendto(data, None, addr)", u1.sendto, b"x", None, ua2)
mw("sendto(str, 'f', 'bad')", u1.sendto, "x", "f", "bad"); mw("sendto(data, 'f', 'bad')", u1.sendto, b"x", "f", "bad"); mw("sendto(data, 2**40, addr)", u1.sendto, b"x", 2**40, ua2); mw("sendto(data, 0, 5)", u1.sendto, b"x", 0, 5)
mw("sendto(data, 0, (host, 2**70))", u1.sendto, b"x", 0, ("127.0.0.1", 2**70))
mw("send unconnected udp", u1.send, b"x")
mw("sendto too big", u1.sendto, b"x" * 70000, u2.getsockname())
mw("sendto empty", u1.sendto, b"", u2.getsockname()); mw("recv(0) leaves the datagram", u2.recv, 0); mw("recvfrom empty", u2.recvfrom, 10)
u1.sendto(b"abcdef", u2.getsockname()); bb = bytearray(10); mw("recvfrom_into", u2.recvfrom_into, bb); print("  ", bytes(bb))
u1.sendto(b"abcdef", u2.getsockname()); mw("recvfrom_into nbytes", u2.recvfrom_into, bb, 3); mw("recvfrom_into too big", u2.recvfrom_into, bb, 11); mw("recvfrom_into -1", u2.recvfrom_into, bb, -1); mw("recvfrom -1", u2.recvfrom, -1)
mw("recvfrom()", u2.recvfrom); mw("recvfrom 3 args", u2.recvfrom, 1, 0, 1); mw("recvfrom kw", lambda: u2.recvfrom(1, flags=0)); mw("recvfrom str", u2.recvfrom, "n")
mw("recvfrom_into()", u2.recvfrom_into); mw("recvfrom_into bytes", u2.recvfrom_into, b"ro"); mw("recvfrom_into 4 args", u2.recvfrom_into, bb, 1, 0, 1); mw("recvfrom_into bad kw", lambda: u2.recvfrom_into(bb, foo=1))
mw("udp connect", u1.connect, u2.getsockname()); mw("udp send", u1.send, b"conn"); mw("udp recv", u2.recv, 10); mw("udp getpeername", u1.getpeername)
u2.settimeout(0.05); mw("recvfrom timeout", u2.recvfrom, 10)
dead_u = mk(I4, DG); dead_u.bind(("127.0.0.1", 0)); du = dead_u.getsockname(); PORTS.add(du[1]); dead_u.close()
u3 = mk(I4, DG); u3.settimeout(1); u3.connect(du); mw("udp send to closed port", u3.send, b"x"); time.sleep(0.05); mw("udp recv -> refused", u3.recv, 10)
ua, ub = _socket.socketpair(UX, DG); ALL += [ua, ub]; ua.settimeout(5); ub.settimeout(5)
mw("unix dgram pair", lambda: (ua.send(b"one"), ua.send(b"two"), ub.recv(100), ub.recv(100)))
mw("unix dgram recvfrom unnamed", lambda: (ua.send(b"x"), ub.recvfrom(10))[1])
ud = mk(UX, DG); ud.bind(os.path.join(TMP, "dg")); ue = mk(UX, DG); ue.settimeout(5); ud.settimeout(5); mw("unix sendto path", ue.sendto, b"hi", os.path.join(TMP, "dg")); mw("unix recvfrom from unbound", ud.recvfrom, 10)
uf = mk(UX, DG); uf.bind(b"\0n3t6-%d-f" % os.getpid()); mw("unix sendto from abstract", uf.sendto, b"hi", os.path.join(TMP, "dg")); mw("unix recvfrom abstract", ud.recvfrom, 10)
mw("u6 dgram", lambda: (lambda p, q: (p.bind(("::1", 0)), PORTS.add(p.getsockname()[1]), q.settimeout(5), p.settimeout(5), q.sendto(b"six", p.getsockname()), PORTS.add(q.getsockname()[1]), p.recvfrom(10))[-1])(mk(I6, DG), mk(I6, DG)))
big = mk(UX, DG); big.settimeout(5); bigr = mk(UX, DG); bigr.bind(os.path.join(TMP, "big")); bigr.settimeout(5)
mw("unix dgram sendto 100000", big.sendto, b"B" * 100000, os.path.join(TMP, "big")); mw("   recvfrom it", lambda: (lambda d: (len(d[0]), d[1]))(bigr.recvfrom(200000)))

for z in ALL:
    try: z.close()
    except Exception as e: print("close failed", e)
shutil.rmtree(TMP, ignore_errors=True)
print("DONE")
