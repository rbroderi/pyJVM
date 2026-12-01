# SPDX-License-Identifier: GPL-3.0-or-later
# N3 ticket 6 measurement: stream and datagram I/O details m2.py does not pin (argument texts of the fifteen methods,
# connect/connect_ex on a timeout, connect and sendall interrupted by signal handlers, MSG_WAITALL, sendto argument
# order, audit positions, accept woken by shutdown). CPython only; run under each reference interpreter.
# SAFETY (n3_plan 2.3): loopback 127.0.0.1 and AF_UNIX socketpairs only; every bind uses port 0; no name is resolved;
# the only connections are to listeners this script holds (a full accept queue makes the timeouts); every socket that
# can block has a timeout of at most 10 s, or is a blocking socket that timer threads of this script unblock within
# 1.5 s (signal.alarm bounds the script); signals: SIGUSR1 to this process's own main thread with a handler installed
# first; threads joined with a timeout; every socket is closed. Not to be run as root.
# Run: setsid timeout 120 python t6m.py < /dev/null
import sys, os, signal, time, errno, threading, re
if os.getuid() == 0: sys.exit("do not run as root")
signal.alarm(100)
import _socket, socket
S = _socket.socket
ALL = []
PORTS = set()
I4, UX, ST, DG = _socket.AF_INET, _socket.AF_UNIX, _socket.SOCK_STREAM, _socket.SOCK_DGRAM
def mk(*a, **k):
    s = S(*a, **k); ALL.append(s); return s
def norm(t):
    t = re.sub(r"fd=\d+", "fd=N", t)
    for p in sorted(PORTS, reverse=True): t = t.replace(str(p), "PORT")
    return t
def w(label, f, *a, **k):
    try:
        r = f(*a, **k)
        print(norm("%s -> %r" % (label, r)))
        return r
    except BaseException as e:
        print(norm("%s !! %s errno=%r args=%r" % (label, type(e).__name__, getattr(e, "errno", None), e.args)))
def sec(t): print("==", t)
def later(delay, fn):
    t = threading.Timer(delay, fn); t.start(); return t
def usr1_main(): signal.pthread_kill(threading.main_thread().ident, signal.SIGUSR1)
print("VERSION", sys.version_info[:2])

sec("A argument texts")
a, b = _socket.socketpair(); ALL += [a, b]; a.settimeout(2); b.settimeout(2)
u = mk(I4, DG); u.bind(("127.0.0.1", 0)); PORTS.add(u.getsockname()[1]); u.settimeout(2); ua = u.getsockname()
calls = [
    ("bind", ()), ("bind", (1, 2)), ("bind", ("x",), {"x": 1}),
    ("listen", (1, 2)), ("listen", (), {"backlog": 1}), ("listen", (2**63,)), ("listen", (-2**40,)),
    ("_accept", (1,)), ("_accept", (), {"x": 1}),
    ("connect", ()), ("connect", (1, 2)), ("connect_ex", ()), ("connect_ex", (1, 2)),
    ("getsockname", (1,)), ("getpeername", (1,)), ("getsockname", (), {"x": 1}),
    ("send", ()), ("send", (b"x", 0, 1)), ("send", (b"x",), {"flags": 0}), ("send", (b"x", "f")), ("send", (b"x", 2**40)), ("send", (b"x", 1.5)), ("send", (None,)),
    ("sendall", ()), ("sendall", (b"x", 0, 1)), ("sendall", (b"x", "f")), ("sendall", ("x",)),
    ("sendto", ()), ("sendto", (b"x", 0, ua, 1, 2)), ("sendto", (b"x",), {"flags": 0}),
    ("recv", (1, 0, 1)), ("recv", (2**63,)), ("recv", (1, 2**40)), ("recv", (1, "f")), ("recv", (None,)),
    ("recv_into", ()), ("recv_into", (bytearray(1), 1, 0, 1)), ("recv_into", (bytearray(1),), {"foo": 1}), ("recv_into", (memoryview(b"ro"),)),
    ("recv_into", ("str",)), ("recv_into", (bytearray(1), "n")), ("recv_into", (bytearray(1), 1, "f")), ("recv_into", (bytearray(2),), {"nbytes": 3}), ("recv_into", (bytearray(1),), {"buffer": bytearray(1)}),
    ("recvfrom", ()), ("recvfrom", (1, 0, 1)), ("recvfrom", (1,), {"flags": 0}), ("recvfrom", ("n",)),
    ("recvfrom_into", ()), ("recvfrom_into", (b"ro",)), ("recvfrom_into", (bytearray(1), 1, 0, 1)), ("recvfrom_into", (bytearray(1),), {"foo": 1}),
    ("shutdown", ()), ("shutdown", (1, 2)), ("shutdown", (2**40,)), ("shutdown", (), {"how": 1}), ("shutdown", (1.5,)),
]
for c in calls:
    name, args = c[0], c[1]; kw = c[2] if len(c) > 2 else {}
    target = u if name in ("sendto", "recvfrom", "recvfrom_into") else a
    shown = tuple("ADDR" if x == ua else "memoryview" if isinstance(x, memoryview) else x for x in args)
    # keyword texts here come through f(*a, **k) (CPython's tp_call path: short method name); a direct call
    # "s.recv(1, flags=0)" says "socket.recv() takes no keyword arguments" (m2 section E), which is what pyJVM matches
    w("%s%r%s" % (name, shown, " " + repr(kw) if kw else ""), getattr(target, name), *args, **kw)

sec("B sendto argument order")
w("sendto(data, addr, flags)", u.sendto, b"x", ua, 0)
w("sendto(data, 0)", u.sendto, b"x", 0)
w("sendto(addr, data)", u.sendto, ua, b"x")
w("sendto(data, None, addr)", u.sendto, b"x", None, ua)
w("sendto(str, 'f', 'bad')", u.sendto, "x", "f", "bad")
w("sendto(data, 'f', 'bad')", u.sendto, b"x", "f", "bad")
w("sendto(data, 2**40, addr)", u.sendto, b"x", 2**40, ua)
w("sendto(data, 0, 5)", u.sendto, b"x", 0, 5)
w("sendto(data, 0, (host, 2**70))", u.sendto, b"x", 0, ("127.0.0.1", 2**70))
time.sleep(0.05)
u.setblocking(False)
got = []
while True:
    try: got.append(u.recvfrom(10)[0])
    except BlockingIOError: break
print("datagrams arrived", got)
u.settimeout(2)

sec("C audit positions")
EV = []
def hook(ev, args):
    if ev.startswith("socket."): EV.append(norm("%s %r" % (ev, (args[1:] if args and isinstance(args[0], S) else args))))
sys.addaudithook(hook)
w("connect_ex bad", mk().connect_ex, ("127.0.0.1", 2**70))
w("connect bad", mk().connect, ("::1", 0))
w("bind ok", mk().bind, ("127.0.0.1", 0))
w("sendto bad data", u.sendto, "x", ua)
w("sendto bad flags", u.sendto, b"x", "f", ua)
w("sendto bad addr", u.sendto, b"x", 0, ("127.0.0.1",))
w("sendto ok", u.sendto, b"x", ua); time.sleep(0.05); u.recvfrom(10)
for e in EV: print("AUDIT", e)
del EV[:]

sec("D connect and connect_ex on a timeout")
# a listener with backlog 0 whose queue this script fills: later SYNs are dropped and connects stay in progress
srv = mk(); srv.bind(("127.0.0.1", 0)); srv.listen(0); addr = srv.getsockname(); PORTS.add(addr[1])
fill = []
for i in range(4):
    f = mk(); f.settimeout(0.3)
    r = w("fill %d" % i, lambda f=f: f.connect_ex(addr) == 0)
    fill.append(f)
    if not r: break
c = mk(); c.settimeout(0.2); t0 = time.monotonic(); w("connect_ex timeout", c.connect_ex, addr); print("   waited", 0.15 <= time.monotonic() - t0 < 2)
w("   connect_ex again", c.connect_ex, addr)
c = mk(); c.settimeout(0.2); w("connect timeout", c.connect, addr)
w("   connect again", c.connect, addr)
c = mk(); c.setblocking(False); w("nonblocking connect_ex full", c.connect_ex, addr)

sec("E connect interrupted")
calls = []
signal.signal(signal.SIGUSR1, lambda *a: calls.append(1))
def drain():
    srv.settimeout(1)
    try:
        while True: n, _ = srv._accept(); os.close(n)
    except OSError: pass
for mode in (None, 3.0):
    del calls[:]
    c = mk(); c.settimeout(mode)
    t1 = later(0.1, usr1_main); t2 = later(0.3, drain)
    t0 = time.monotonic(); w("connect %r returning handler" % mode, c.connect, addr); print("   handler ran", len(calls), "elapsed<5", time.monotonic() - t0 < 5)
    t1.join(5); t2.join(5)
    for f in fill: f.close()
    fill = []
    for i in range(4):
        f = mk(); f.settimeout(0.3); ok = f.connect_ex(addr) == 0; fill.append(f)
        if not ok: break
def boom(*a): raise RuntimeError("from handler")
signal.signal(signal.SIGUSR1, boom)
for mode in (None, 3.0):
    c = mk(); c.settimeout(mode)
    t1 = later(0.1, usr1_main)
    t0 = time.monotonic(); w("connect %r raising handler" % mode, c.connect, addr); print("   early", time.monotonic() - t0 < 1)
    t1.join(5)
    c2 = mk(); c2.settimeout(mode)
    t1 = later(0.1, usr1_main)
    t0 = time.monotonic(); w("connect_ex %r raising handler" % mode, c2.connect_ex, addr); print("   early", time.monotonic() - t0 < 1)
    t1.join(5)
    c.close(); c2.close()
signal.signal(signal.SIGUSR1, signal.SIG_DFL)
for f in fill: f.close()
srv.close()

sec("F sendall interrupted")
p, q = _socket.socketpair(); ALL += [p, q]; q.settimeout(5)
signal.signal(signal.SIGUSR1, boom)
t1 = later(0.2, usr1_main)
t0 = time.monotonic()
try:
    p.sendall(b"x" * (16 << 20)); print("sendall raising handler: returned")
except RuntimeError as e: print("sendall raising handler: raised", type(e).__name__, e.args, "early", time.monotonic() - t0 < 2)
t1.join(5)
p.close(); q.close()
p, q = _socket.socketpair(); ALL += [p, q]; q.settimeout(5)
calls = []
signal.signal(signal.SIGUSR1, lambda *a: calls.append(1))
total = [0]
def reader():
    time.sleep(0.3)
    while total[0] < (8 << 20):
        d = q.recv(1 << 20)
        if not d: break
        total[0] += len(d)
rt = threading.Thread(target=reader); rt.start(); t1 = later(0.1, usr1_main)
w("sendall returning handler", p.sendall, b"y" * (8 << 20)); rt.join(10); t1.join(5); print("   handler ran", len(calls), "received", total[0])
signal.signal(signal.SIGUSR1, signal.SIG_DFL)
p.close(); q.close()
p, q = _socket.socketpair(); ALL += [p, q]; p.settimeout(0.2)
w("sendall timeout", p.sendall, b"z" * (16 << 20))
p.close(); q.close()

sec("G MSG_WAITALL")
p, q = _socket.socketpair(); ALL += [p, q]
t1 = later(0.1, lambda: q.send(b"abc")); t2 = later(0.3, lambda: q.send(b"defghij"))
w("recv WAITALL blocking", p.recv, 10, _socket.MSG_WAITALL); t1.join(5); t2.join(5)
p.settimeout(5)
t1 = later(0.1, lambda: q.send(b"abc")); t2 = later(0.3, lambda: q.send(b"defghij"))
w("recv WAITALL timeout", p.recv, 10, _socket.MSG_WAITALL); t1.join(5); t2.join(5); time.sleep(0.3); w("   rest", p.recv, 10)
p.settimeout(None)
t1 = later(0.1, lambda: (q.send(b"xyz"), q.shutdown(_socket.SHUT_WR)))
w("recv WAITALL then EOF", p.recv, 10, _socket.MSG_WAITALL); t1.join(5)
buf = bytearray(6); p2, q2 = _socket.socketpair(); ALL += [p2, q2]
t1 = later(0.1, lambda: q2.send(b"12")); t2 = later(0.3, lambda: q2.send(b"3456"))
w("recv_into WAITALL", p2.recv_into, buf, 0, _socket.MSG_WAITALL); print("  ", bytes(buf)); t1.join(5); t2.join(5)
for z in (p, q, p2, q2): z.close()

sec("H MSG_DONTWAIT and blocking sockets")
p, q = _socket.socketpair(); ALL += [p, q]
t0 = time.monotonic(); w("blocking recv DONTWAIT", p.recv, 10, _socket.MSG_DONTWAIT); print("   at once", time.monotonic() - t0 < 0.5)
w("blocking recvfrom DONTWAIT", p.recvfrom, 10, _socket.MSG_DONTWAIT)
w("blocking recv_into DONTWAIT", p.recv_into, bytearray(4), 0, _socket.MSG_DONTWAIT)
q.send(b"ok"); w("blocking recv DONTWAIT data", p.recv, 10, _socket.MSG_DONTWAIT)
p.setblocking(False); w("nonblocking send big", lambda: p.send(b"q" * (4 << 20)) < (4 << 20))
w("nonblocking send full", lambda: [p.send(b"q" * 65536) for i in range(1000)])
w("nonblocking sendall full", p.sendall, b"r" * 65536)
p.close(); q.close()

sec("I accept woken by shutdown, close")
srv = mk(); srv.bind(("127.0.0.1", 0)); srv.listen(); PORTS.add(srv.getsockname()[1]); srv.settimeout(5)
t1 = later(0.2, lambda: srv.shutdown(_socket.SHUT_RDWR))
t0 = time.monotonic(); w("accept woken by shutdown", srv._accept); print("   early", time.monotonic() - t0 < 2); t1.join(5)
srv.close()
w("accept closed", srv._accept)

sec("J AF_UNIX stream to closed peer")
p, q = _socket.socketpair(); ALL += [p, q]; q.close()
w("unix send to closed 1", p.send, b"x"); w("unix send to closed 2", p.send, b"x"); w("unix recv closed", p.recv, 10)
w("unix sendall to closed", p.sendall, b"x")
p.close()

sec("K zero-length receives")
p, q = _socket.socketpair(); ALL += [p, q]; p.settimeout(2)
for label, f in (("recv(0)", lambda: p.recv(0)), ("recv_into(empty)", lambda: p.recv_into(bytearray(0))), ("recv_into(buf, 0) nbytes 0", lambda: p.recv_into(bytearray(0), 0)),
                 ("recvfrom(0)", lambda: p.recvfrom(0)), ("recvfrom_into(empty)", lambda: p.recvfrom_into(bytearray(0)))):
    t0 = time.monotonic(); w(label + " timeout socket, no data", f); print("   at once", time.monotonic() - t0 < 1)
p.setblocking(False); w("recv(0) nonblocking", p.recv, 0)
p.close(); w("recv(0) closed", p.recv, 0); w("recv_into(empty) closed", p.recv_into, bytearray(0))
q.close()
u2 = mk(I4, DG); u2.bind(("127.0.0.1", 0)); PORTS.add(u2.getsockname()[1]); u2.settimeout(2)
w("udp send 0 bytes", u.sendto, b"", u2.getsockname())
t0 = time.monotonic(); w("udp recv(0) of empty datagram", u2.recv, 0); print("   at once", time.monotonic() - t0 < 1)
w("udp recvfrom(5) after", u2.recvfrom, 5)

for z in ALL:
    try: z.close()
    except Exception as e: print("close failed", e)
print("DONE")
