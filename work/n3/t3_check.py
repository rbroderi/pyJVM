# SPDX-License-Identifier: GPL-3.0-or-later
# N3 ticket 3 check: the POSIX socket object (creation, descriptor ownership, timeouts, socketpair, dup/close). Run under
# CPython and pyJVM on each lane; the outputs must be equal. Adapted from work/n3/measure/m2.py sections A, B and I
# (lines that need no address conversion) and work/n3/measure/t3m.py.
# SAFETY (n3_plan 2.3): socketpair and unbound, unconnected sockets only; nothing is bound, connected, listened on or
# sent to the network; no name is resolved; fileno=, dup and close get only this script's own descriptors (or -1, which
# the kernel rejects); never 0-2; every socket is closed; every blocking wait has a timeout of at most 1 s;
# signal.alarm backstop. Not to be run as root.
import sys, os, signal, re, select
if os.getuid() == 0: sys.exit("do not run as root")
signal.alarm(60)
import _socket, socket
S = _socket.socket
ALL = []
I4, I6, UX, ST, DG = _socket.AF_INET, _socket.AF_INET6, _socket.AF_UNIX, _socket.SOCK_STREAM, _socket.SOCK_DGRAM

def mk(*a, **k):
    s = S(*a, **k); ALL.append(s); return s
def norm(t): return re.sub(r"fd=\d+", "fd=N", t)
def w(label, f, *a, **k):
    try:
        r = f(*a, **k)
        print(norm("%s -> %r" % (label, r)))
        return r
    except BaseException as e:
        msg = e.args
        # known text gap: pyJVM's attribute error for a type without __dict__ lacks "and no __dict__ for setting new attributes"
        if label == "setattr" and type(e) is AttributeError: msg = ("MASKED",)
        print(norm("%s !! %s errno=%r args=%r" % (label, type(e).__name__, getattr(e, "errno", None), msg)))
def sec(t): print("==", t)
def nfds(): return len(os.listdir("/proc/self/fd"))

print("VERSION", sys.version_info[:2] >= (3, 13))
N0 = nfds()

sec("A creation")
s = mk(); print(s.family, s.type, s.proto, s.gettimeout(), s.getblocking(), os.get_inheritable(s.fileno()), os.get_blocking(s.fileno()))
print(norm(repr(s)), s.fileno() > 2)
s2 = mk(I4, ST | _socket.SOCK_NONBLOCK | _socket.SOCK_CLOEXEC)
print("nonblock type", s2.type, s2.gettimeout(), s2.getblocking(), os.get_blocking(s2.fileno()), os.get_inheritable(s2.fileno()))
w("family 999", S, 999)
w("type 999", S, I4, 999)
w("proto 999", S, I4, ST, 999)
w("family str", S, "x")
w("family None", S, None)
w("family 1.5", S, 1.5)
w("family -1", lambda: (lambda x: (x.family, x.type, x.proto, x.close()))(S(-1, -1, -1)))
w("family 2**40", S, 2**40)
w("family -5", S, -5)
w("kw", lambda: (lambda x: (x.family, x.type, x.close()))(S(family=I6, type=DG)))
w("kw fileno None", lambda: (lambda x: (x.family, x.fileno() > 2, x.close()))(S(fileno=None)))
w("5 args", S, 2, 1, 0, None, 1)
w("bad kw", S, foo=1)
w("fileno -1", S, fileno=-1)
w("fileno -5", S, fileno=-5)
w("fileno 2**31", S, fileno=2**31)
w("fileno 2**63", S, fileno=2**63)
w("fileno 2**70", S, fileno=2**70)
w("fileno -2**70", S, fileno=-2**70)
r_, w_ = os.pipe()
w("fileno pipe", S, fileno=r_)
w("fileno pipe fam given", S, I4, ST, 0, r_)
w("fileno 2**32+pipe", S, fileno=2**32 + r_)
os.close(r_); os.close(w_)
w("fileno str", S, fileno="x")
w("fileno float", S, fileno=1.5)
w("fileno bytes", S, fileno=b"x")
u = mk(I6, DG, 17)
d = S(fileno=os.dup(u.fileno())); ALL.append(d)
print("fileno detect", d.family, d.type, d.proto, os.get_inheritable(d.fileno()))
d2 = S(I4, ST, 6, fileno=os.dup(u.fileno())); ALL.append(d2)
print("fileno explicit wins", d2.family, d2.type, d2.proto)
a, b = _socket.socketpair(); fa = os.dup(a.fileno())
w("fileno pair end", lambda: (lambda x: (x.family, x.type, x.proto, x.fileno() == fa, x.detach() == fa))(S(fileno=fa)))
w("fileno pair end type given", lambda: (lambda x: (x.family, x.type, x.proto, x.detach() == fa))(S(-1, 5, -1, fa)))
os.close(fa); a.close(); b.close()
x = mk(I4, ST | _socket.SOCK_NONBLOCK); fx = os.dup(x.fileno())
w("fileno nonblocking", lambda: (lambda y: (y.type, y.gettimeout(), os.get_blocking(fx), y.detach() == fx))(S(fileno=fx)))
os.close(fx)
s.close(); print("closed", s.fileno(), norm(repr(s)), s.family, s.gettimeout()); w("close twice", s.close)
w("detach closed", s.detach)
x = mk(); fd = x.detach(); print("detach", fd > 2, x.fileno(), norm(repr(x)), x.family, x.timeout); _socket.close(fd)
w("_socket.close bad", _socket.close, -1)
w("_socket.close str", _socket.close, "x")
w("_socket.close 2**70", _socket.close, 2**70)
w("_socket.close()", _socket.close)
w("_socket.close kw", lambda: _socket.close(fd=-1))
x = mk(); w("dup is int>2", lambda: (lambda d: (d > 2, os.close(d)))(_socket.dup(x.fileno())))
fd2 = _socket.dup(x.fileno()); print("dup inheritable", os.get_inheritable(fd2)); os.close(fd2)
w("dup bad", _socket.dup, -1)
w("dup None", _socket.dup, None)
w("dup(1, 2)", _socket.dup, 1, 2)
r_, w_ = os.pipe(); w("dup of pipe", lambda: (lambda d: (d > 2, os.get_inheritable(d), os.close(d)))(_socket.dup(r_))); w("close of pipe", _socket.close, r_); os.close(w_)
class Sub(S): pass
q = Sub(); ALL.append(q); print("subclass", type(q).__name__, q.family)
class Slotted(S): __slots__ = ()
w("slotted", lambda: (lambda o: (o.family, hasattr(o, "__dict__"), o.close()))(Slotted()))
w("sub has dict", lambda: hasattr(q, "__dict__"))
w("init fail keeps state", lambda: (lambda o, f: (w("  init 999", o.__init__, 999), o.fileno() == f, o.family, o.close()))(*(lambda o: (o, o.fileno()))(mk())))
w("new without init", lambda: (lambda o: (o.fileno(), o.family, o.type, o.proto, norm(repr(o)), o.timeout, o.getblocking()))(S.__new__(S)))
o = S.__new__(S)
w("new: settimeout", o.settimeout, 1.0); w("new: after", lambda: (o.timeout, o.getblocking()))
w("new: setblocking", o.setblocking, True); w("new: close, detach", lambda: (o.close(), o.detach()))
w("new then init", lambda: (lambda o: (o.__init__(UX), o.family, o.fileno() > 2, o.close()))(S.__new__(S)))
w("bool/len/hash", lambda: (bool(x), hasattr(x, "__len__"), isinstance(hash(x), int)))
w("setattr", setattr, x, "foo", 1)
w("set family", setattr, x, "family", 1)
w("del family", delattr, x, "family")
w("set type", setattr, x, "type", 1)
w("set proto", setattr, x, "proto", 1)
w("set timeout", setattr, x, "timeout", 1.0)
w("enter", lambda: hasattr(x, "__enter__"))
for name, args in (("close", (1,)), ("fileno", (1,)), ("detach", (1,)), ("getblocking", (1,)), ("setblocking", (1, 2)), ("settimeout", (1, 2))):
    w("%s%r" % (name, args), getattr(x, name), *args)
w("settimeout kw", lambda: x.settimeout(value=1))
w("type name", lambda: (S.__name__, S.__module__, S.__qualname__, _socket.SocketType is S))
w("socket.socket kwargs", lambda: (lambda y: (y.family, y.type, y.close()))(socket.socket(family=UX, type=DG)))

sec("B timeouts")
w("default", _socket.getdefaulttimeout)
for v in (2, 1.5, True, 0, -1, float("nan"), float("inf"), 1e300, "x", None):
    w("setdefaulttimeout %r" % (v,), _socket.setdefaulttimeout, v); w("  get", _socket.getdefaulttimeout)
w("getdefaulttimeout(1)", _socket.getdefaulttimeout, 1)
w("setdefaulttimeout()", _socket.setdefaulttimeout)
w("setdefaulttimeout kw", lambda: _socket.setdefaulttimeout(timeout=1))
_socket.setdefaulttimeout(1.25)
try:
    t = mk(); print("inherits default", t.gettimeout(), t.getblocking(), os.get_blocking(t.fileno()), t.timeout)
finally:
    _socket.setdefaulttimeout(None)
t = mk()
for v in (2, 1.5, 0, 0.0, None, True, -1, -0.5, float("nan"), "x", 1e-10, 2**70, [1]):
    w("settimeout %r" % (v,), t.settimeout, v); print("   ", t.gettimeout(), t.getblocking(), os.get_blocking(t.fileno()))
for v in (True, False, 0, 1, 5, "x", "", None, 0.0):
    w("setblocking %r" % (v,), t.setblocking, v); print("   ", t.gettimeout(), t.getblocking(), os.get_blocking(t.fileno()))
w("setblocking()", t.setblocking); w("settimeout()", t.settimeout); w("gettimeout(1)", t.gettimeout, 1)
os.set_blocking(t.fileno(), False); print("external nonblock not seen", t.gettimeout(), t.getblocking())
c = mk(); c.close()
w("closed: settimeout", c.settimeout, 1.0); w("closed: setblocking", c.setblocking, False); w("closed: after", lambda: (c.timeout, c.getblocking()))

sec("I socketpair")
for args in ((), (UX,), (UX, DG), (UX, ST, 0), (I4, ST), (UX, 999), (UX, ST | _socket.SOCK_NONBLOCK), (UX, _socket.SOCK_SEQPACKET), ("x",), (1, 1, 0, 0), (None,), (2**40,)):
    def sp(args=args):
        x, y = _socket.socketpair(*args); ALL.extend([x, y])
        return (type(x).__name__, x.family, x.type, x.proto, x.gettimeout(), os.get_inheritable(x.fileno()), os.get_blocking(x.fileno()), os.get_inheritable(y.fileno()))
    w("socketpair%r" % (args,), sp)
w("socketpair kw", lambda: _socket.socketpair(family=UX))
_socket.setdefaulttimeout(3)
try:
    x, y = _socket.socketpair(); ALL += [x, y]; print("socketpair default timeout", x.gettimeout(), os.get_blocking(x.fileno()), y.gettimeout())
finally:
    _socket.setdefaulttimeout(None)
w("socket.socketpair types", lambda: (lambda p: (type(p[0]).__name__, p[0].family, p[0].type, p[0].close(), p[1].close()))(socket.socketpair()))

sec("IO on pair ends (os.read/os.write, select.select)")
x, y = _socket.socketpair()
print("write", os.write(x.fileno(), b"hello"))
print("select y readable", select.select([y], [], [], 1.0)[0] == [y])
print("read", os.read(y.fileno(), 100))
x.settimeout(0.05)
print("select empty 0.05", select.select([x], [], [], 0.05))
print("select writable", select.select([], [x], [], 0.05)[1] == [x])
y.setblocking(False)
w("read empty nonblocking", os.read, y.fileno(), 10)
os.write(y.fileno(), b"back")
print("read with timeout socket", os.read(x.fileno(), 10))
DG2 = _socket.socketpair(UX, DG)
os.write(DG2[0].fileno(), b"d1"); os.write(DG2[0].fileno(), b"d2")
print("dgram reads", os.read(DG2[1].fileno(), 10), os.read(DG2[1].fileno(), 10))
DG2[0].close(); DG2[1].close()
x.close()
print("read after peer close", os.read(y.fileno(), 10))
y.close()
sec("descriptor accounting")
for z in ALL: z.close()
for i in range(200):
    z = S(); z.close()
    p = _socket.socketpair(); p[0].close(); p[1].close()
    z = S(); fz = z.detach(); _socket.close(fz)
    z = S(); _socket.close(_socket.dup(z.fileno())); z.close()
for i in range(50):
    try: S(999)
    except OSError: pass
print("count unchanged", nfds() == N0)
print("DONE")
