# SPDX-License-Identifier: GPL-3.0-or-later
# N3 ticket 3 measurement (CPython only): the socket object's creation edges that m2.py does not pin.
# SAFETY (n3_plan 2.3): only socketpair and unbound/unconnected sockets; nothing is bound, connected, sent to the network
# or listened on; no name is resolved; fileno=False/True (descriptors 0 and 1) run only in a child process whose 0 and 1
# are pipes this script made (timeout 30 s); dup/close/fileno= otherwise get only the script's own descriptors or
# values the kernel rejects (negative); every socket is closed; signal.alarm backstop. Not as root.
import sys, os, signal, stat
if os.getuid() == 0: sys.exit("do not run as root")
signal.alarm(60)
if any(stat.S_ISSOCK(os.fstat(i).st_mode) for i in range(3)): sys.exit("run with stdin/stdout/stderr that are not sockets")
import _socket, socket
S = _socket.socket

def nfds(): return len(os.listdir("/proc/self/fd"))
def w(label, f, *a, **k):
    try:
        r = f(*a, **k)
        print("%s -> %r" % (label, r))
        return r
    except BaseException as e:
        print("%s !! %s errno=%r args=%r" % (label, type(e).__name__, getattr(e, "errno", None), e.args))

print("VERSION", sys.version_info[:2])
EV = []
sys.addaudithook(lambda ev, args: EV.append((ev, args[1:])) if ev == "socket.__new__" else None)

print("== second __init__")
q = S(); old = q.fileno(); n0 = nfds()
q.__init__(_socket.AF_INET6, _socket.SOCK_DGRAM)
print("same number", q.fileno() == old, "count delta", nfds() - n0, "family", q.family, q.type)
try: os.fstat(old); print("old number open", True, "is new", old == q.fileno())
except OSError: print("old number open", False)
oldsock_still = []
q.close(); print("after close delta", nfds() - n0)
try: os.fstat(old); print("old after close open", True); os.close(old)
except OSError: print("old after close open", False)
# a failing second __init__
q = S(); old = q.fileno(); n0 = nfds()
w("init fail", q.__init__, 999)
print("after failed init", q.fileno() == old, nfds() - n0, q.family)
q.close()
try: os.fstat(old); print("old after failed-init close open", True); os.close(old)
except OSError: print("old after failed-init close open", False)
# __init__ with fileno on a live object
q = S(); a, b = _socket.socketpair(); fa = os.dup(a.fileno()); old = q.fileno(); n0 = nfds()
q.__init__(fileno=fa)
print("init fileno", q.fileno() == fa, q.family, nfds() - n0)
try: os.fstat(old); print("old after init fileno open", True); os.close(old)
except OSError: print("old after init fileno open", False)
q.close(); a.close(); b.close()
# __init__ on an object created by __new__ only, and on a closed one
o = S.__new__(S); w("new then init", lambda: (o.__init__(), o.family, o.fileno() > 2, o.close())[1:3])
o = S(); o.close(); w("closed then init", lambda: (o.__init__(_socket.AF_UNIX), o.family, o.fileno() > 2, o.close())[1:3])

print("== fileno= edge values")
n0 = nfds()
w("fileno bytes", S, fileno=b"x")
w("fileno bytearray", S, fileno=bytearray(b"x"))
# fileno=False/True reach descriptors 0 and 1: only in a child whose 0 and 1 are pipes this script made
import subprocess
CHILD = ("import sys, _socket\n"
         "for v in (False, True):\n"
         "    try: r = repr(_socket.socket(fileno=v).detach())\n"
         "    except BaseException as e: r = '!! %s errno=%r args=%r' % (type(e).__name__, getattr(e, 'errno', None), e.args)\n"
         "    sys.stderr.write('fileno %s (child, 0 and 1 are pipes) %s\\n' % (v, r))\n")
c = subprocess.run([sys.executable, "-c", CHILD], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   timeout=30, text=True)
print(c.stderr, end="")
w("fileno 2**31", S, fileno=2**31)
pr_, pw_ = os.pipe()   # own descriptors: 2**32 + n must truncate to n (a pipe gives ENOTSOCK, nothing else is touched)
w("fileno 2**32+own pipe", S, fileno=2**32 + pr_)
os.close(pr_); os.close(pw_)
w("fileno 2**63", S, fileno=2**63)
w("fileno 2**70", S, fileno=2**70)
w("fileno -2**70", S, fileno=-2**70)
w("fileno None", lambda: (lambda x: (x.family, x.fileno() > 2, x.close()))(S(fileno=None)))
w("family None", S, None)
w("family 1.5", S, 1.5)
print("count delta", nfds() - n0)
# fileno= on a non-socket with the family given: which error; on an unbound AF_UNIX socket
a, b = _socket.socketpair(); fa = os.dup(a.fileno())
w("fileno pair end", lambda: (lambda x: (x.family, x.type, x.proto, x.fileno() == fa, x.detach() == fa))(S(fileno=fa)))
w("fileno pair end type given", lambda: (lambda x: (x.family, x.type, x.proto, x.detach() == fa))(S(-1, 5, -1, fa)))
os.close(fa); a.close(); b.close()
u = S(_socket.AF_UNIX, _socket.SOCK_DGRAM); fu = os.dup(u.fileno())
w("fileno unbound unix", lambda: (lambda x: (x.family, x.type, x.proto, x.detach() == fu))(S(fileno=fu)))
os.close(fu); u.close()
x = S(_socket.AF_INET, _socket.SOCK_STREAM | _socket.SOCK_NONBLOCK); fx = os.dup(x.fileno())
w("fileno nonblocking", lambda: (lambda y: (y.type, y.gettimeout(), os.get_blocking(fx), y.detach() == fx))(S(fileno=fx)))
os.close(fx); x.close()
w("fileno repr type", lambda: (lambda y: (y.type, y.close()))(S(_socket.AF_INET, _socket.SOCK_STREAM | _socket.SOCK_CLOEXEC | _socket.SOCK_NONBLOCK)))

print("== socketpair keywords")
for kw in ({"family": _socket.AF_UNIX}, {"type": _socket.SOCK_DGRAM}, {"proto": 0}, {"family": 1, "type": 1, "proto": 0}, {"foo": 1}, {"family": "x"}):
    def sp(kw=kw):
        x, y = _socket.socketpair(**kw)
        r = (x.family, x.type, x.proto); x.close(); y.close(); return r
    w("socketpair %r" % (kw,), sp)
w("socketpair(None)", lambda: (lambda p: ((p[0].family, p[0].type), p[0].close(), p[1].close())[0])(_socket.socketpair(None)))
w("socketpair(1, None)", lambda: (lambda p: ((p[0].family, p[0].type), p[0].close(), p[1].close())[0])(_socket.socketpair(1, None)))
w("socketpair(1, 1, None)", lambda: (lambda p: ((p[0].family, p[0].type), p[0].close(), p[1].close())[0])(_socket.socketpair(1, 1, None)))
w("socketpair(2**40)", _socket.socketpair, 2**40)

print("== dup/close edge values")
n0 = nfds()
for f in ("dup", "close"):
    for v in (-1, -5, 2**31, 2**70, "x", 1.5, None):
        w("%s %r" % (f, v), getattr(_socket, f), v)
    pr_, pw_ = os.pipe()   # own descriptors only: 2**32 + n truncates to n
    w("%s 2**32+own pipe" % f, lambda f=f: (lambda r: (r if r is None else r > 2, None if r is None else os.close(r)))(getattr(_socket, f)(2**32 + pr_)))
    if f == "dup": os.close(pr_)
    os.close(pw_)
    w("%s()" % f, getattr(_socket, f))
    w("%s(3, 4)" % f, getattr(_socket, f), 3, 4)
    w("%s kw" % f, lambda f=f: getattr(_socket, f)(fd=3))
x = S(); fx = x.detach(); w("dup not socket ok", lambda: (lambda d: (d != fx, os.get_inheritable(d), os.close(d)))(_socket.dup(fx))); _socket.close(fx)
r_, w_ = os.pipe(); w("dup of pipe", lambda: (lambda d: (d > 2, os.close(d)))(_socket.dup(r_))); w("close of pipe", _socket.close, r_); os.close(w_)
print("count delta", nfds() - n0)

print("== methods and attributes")
x = S()
for name, args in (("close", (1,)), ("fileno", (1,)), ("detach", (1,)), ("getblocking", (1,)), ("setblocking", (1, 2)), ("settimeout", (1, 2))):
    w("%s%r" % (name, args), getattr(x, name), *args)
w("settimeout kw", lambda: x.settimeout(value=1))
w("set timeout attr", setattr, x, "timeout", 1.0)
w("del family", delattr, x, "family")
w("set type", setattr, x, "type", 1)
w("set proto", setattr, x, "proto", 1)
w("getdefaulttimeout(1)", _socket.getdefaulttimeout, 1)
w("setdefaulttimeout()", _socket.setdefaulttimeout)
w("setdefaulttimeout kw", lambda: _socket.setdefaulttimeout(timeout=1))
dx = x.detach()
w("detach then repr", lambda: (dx > 2, repr(x), x.family, x.timeout))
os.close(dx)
o = S.__new__(S)
w("new: repr, timeout, blocking", lambda: (repr(o), o.timeout, o.getblocking(), o.gettimeout()))
w("new: settimeout", o.settimeout, 1.0)
w("new: after settimeout", lambda: (o.timeout, o.getblocking()))
w("new: setblocking", o.setblocking, True)
w("new: close, detach", lambda: (o.close(), o.detach()))
c = S(); c.close()
w("closed: settimeout", c.settimeout, 1.0)
w("closed: setblocking", c.setblocking, False)
w("closed: after", lambda: (c.timeout, c.getblocking()))
w("type name", lambda: (S.__name__, S.__module__, S.__qualname__, _socket.SocketType is S))
w("socket.socket kwargs", lambda: (lambda y: (y.family, y.type, y.close()))(socket.socket(family=_socket.AF_UNIX, type=_socket.SOCK_DGRAM)))
for ev, args in EV[:12]: print("AUDIT", ev, args)
print("audit count", len(EV))
print("DONE")
