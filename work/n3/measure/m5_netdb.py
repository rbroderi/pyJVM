# N3 ticket 5 measurement: the local databases of _socket (gethostname, sethostname, getservbyname, getservbyport,
# getprotobyname, if_nameindex, if_nametoindex, if_indextoname): results, exception types and texts, audit events.
# SAFETY: no network traffic and no name resolution at all (these functions read /etc/services, /etc/protocols and the
# interface list only); sethostname is called ONLY with a wrong type or with no argument (never a str or bytes, so the
# kernel call can never be reached); signal.alarm backstop. Not to be run as root. Output carries no host name.
import sys, os, signal, re
if os.getuid() == 0: sys.exit("do not run as root")
signal.alarm(120)
import _socket

def norm(t): return re.sub(r"0x[0-9a-f]+", "0xADDR", t)
def w(label, f, *a, **k):
    try:
        r = f(*a, **k)
        print(norm("%s -> %r" % (label, r)))
        return r
    except BaseException as e:
        print(norm("%s !! %s errno=%r args=%r" % (label, type(e).__name__, getattr(e, "errno", None), e.args)))

print("VERSION", sys.version_info[:2])
EV = []
def hook(ev, args):
    if ev.startswith("socket."): EV.append(norm("%s %r" % (ev, args)))
sys.addaudithook(hook)
def mark(t):
    EV.append(norm("-- " + t))

class Idx:
    def __index__(self): return 1
    def __repr__(self): return "Idx()"
class Path:
    def __fspath__(self): return "lo"
    def __repr__(self): return "Path()"
class BadPath:
    def __fspath__(self): return 5
    def __repr__(self): return "BadPath()"

print("== gethostname")
def kernel_hostname():
    with open("/proc/sys/kernel/hostname") as f: return f.read().strip()   # os.uname() is not available under pyJVM
w("gethostname", lambda: (type(_socket.gethostname()).__name__, _socket.gethostname() == kernel_hostname(), len(_socket.gethostname()) > 0))
w("gethostname(1)", _socket.gethostname, 1)
w("gethostname(x=1)", _socket.gethostname, x=1)
print("== sethostname (wrong types only)")
w("sethostname()", _socket.sethostname)
for v in (5, None, 1.5, [], object(), (1,), True):
    w("sethostname %s" % type(v).__name__, _socket.sethostname, v)
w("sethostname(5, 6)", _socket.sethostname, 5, 6)
w("sethostname(name=5)", _socket.sethostname, name=5)
w("sethostname BadPath", _socket.sethostname, BadPath())

print("== getservbyname")
G = _socket.getservbyname
for a in (("http",), ("http", "tcp"), ("http", "udp"), ("https", "tcp"), ("domain", "udp"), ("domain", "tcp"), ("domain",), ("nosuchsvc",), ("http", "zzz"), ("",), ("80",), ("http", ""),
          ("HTTP",), ("é",), (5,), (None,), (b"http",), (bytearray(b"http"),), ("http", 5), ("http", None), ("http", b"tcp"), (), ("a", "b", "c"), ("a\0b",), ("http", "t\0cp"), ("\udc80",), ("http", "\udc80")):
    mark("getservbyname %r" % (a,)); w("getservbyname %r" % (a,), G, *a)
w("getservbyname kw name", G, name="http"); w("getservbyname kw both", G, name="http", protocolname="tcp"); w("getservbyname 1+kw", G, "http", protocolname="tcp"); w("getservbyname bad kw", G, "http", foo=1)

print("== getservbyport")
P = _socket.getservbyport
for a in ((80,), (80, "tcp"), (80, "udp"), (53, "udp"), (443,), (0,), (65535,), (1, "zzz"), (-1,), (65536,), (2**31,), (2**31 - 1,), (-2**31 - 1,), (2**40,), (2**70,), (1.5,), ("80",), (None,), (b"80",), (Idx(),),
          (80, 5), (80, None), (80, b"tcp"), (80, "t\0"), (), (80, "tcp", 1), (80, "\udc80"), (22,), (25,)):
    mark("getservbyport %r" % (a,)); w("getservbyport %r" % (a,), P, *a)
w("getservbyport kw port", P, port=80); w("getservbyport kw both", P, port=80, protocolname="tcp"); w("getservbyport 1+kw", P, 80, protocolname="tcp"); w("getservbyport bad kw", P, 80, foo=1)
print("round trip", [P(G(n)) for n in ("http", "domain", "ssh")])

print("== getprotobyname")
B = _socket.getprotobyname
for a in (("tcp",), ("udp",), ("icmp",), ("ip",), ("TCP",), ("zzz",), ("",), (5,), (None,), (b"tcp",), (), ("a", "b"), ("t\0cp",), ("\udc80",), ("é",)):
    mark("getprotobyname %r" % (a,)); w("getprotobyname %r" % (a,), B, *a)
w("getprotobyname kw", B, name="tcp")

print("== if_nameindex")
w("if_nameindex(1)", _socket.if_nameindex, 1); w("if_nameindex(x=1)", _socket.if_nameindex, x=1)
L = _socket.if_nameindex()
print("if_nameindex shape", type(L).__name__, all(type(t) is tuple and len(t) == 2 and type(t[0]) is int and type(t[1]) is str for t in L), len(L) >= 1, (1, "lo") in L,
      len(set(i for i, n in L)) == len(L), len(set(n for i, n in L)) == len(L), L == sorted(L))
print("if_nameindex roundtrip", all(_socket.if_nametoindex(n) == i and _socket.if_indextoname(i) == n for i, n in L))
print("== if_nametoindex")
T = _socket.if_nametoindex
for a in (("lo",), (b"lo",), (Path(),), ("nosuchif0",), ("",), ("a" * 100,), (5,), (None,), (bytearray(b"lo"),), (memoryview(b"lo"),), (), ("lo", "x"), ("l\0o",), (b"l\0o",), ("\udc80",), (BadPath(),), ("é",)):
    mark("if_nametoindex %r" % (a,)); w("if_nametoindex %r" % (a,), T, *a)
w("if_nametoindex kw", T, name="lo")
print("== if_indextoname")
I = _socket.if_indextoname
for a in ((1,), (0,), (9999,), (-1,), (2**31,), (2**32 - 1,), (2**32,), (2**40,), (2**70,), ("x",), (1.5,), (None,), (True,), (Idx(),), (b"1",), (), (1, 2), (-2**70,)):
    mark("if_indextoname %r" % (a,)); w("if_indextoname %r" % (a,), I, *a)
w("if_indextoname kw", I, index=1)

print("== audit")
for e in EV: print("EV", e)
