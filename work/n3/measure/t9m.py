# SPDX-License-Identifier: GPL-3.0-or-later
# N3 ticket 9 measurement: sendmsg / recvmsg / recvmsg_into / CMSG_LEN / CMSG_SPACE details m2.py does not pin.
# CPython only (also runnable under pyJVM to compare).
# SAFETY (n3_plan 2.3): AF_UNIX socketpairs, AF_UNIX datagram sockets in a mkdtemp directory and UDP on 127.0.0.1 port 0
# only; no name is resolved; every socket has a timeout of at most 5 s; only descriptors this script created (os.pipe,
# socketpair) are passed; every socket and every received descriptor is closed. Not to be run as root.
# Run: setsid timeout 120 python t9m.py < /dev/null
import sys, os, signal, struct, array, re, tempfile, shutil, warnings
if os.getuid() == 0: sys.exit("do not run as root")
signal.alarm(100)
import _socket, socket
ALL = []
PORTS = set()
TMP = tempfile.mkdtemp(prefix="pyjvm-t9m")
SOL, RIGHTS, CREDS = socket.SOL_SOCKET, socket.SCM_RIGHTS, socket.SCM_CREDENTIALS
def norm(t):
    t = re.sub(r"fd=\d+", "fd=N", t)
    t = t.replace(TMP, "TMP")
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
def nfds(): return len(os.listdir("/proc/self/fd"))
def pair(t=socket.SOCK_STREAM):
    a, b = _socket.socketpair(socket.AF_UNIX, t); ALL.extend([a, b]); a.settimeout(5); b.settimeout(5); return a, b
def close_rights(anc):
    n = 0
    for lv, ty, cd in anc:
        if lv == SOL and ty == RIGHTS:
            for i in range(len(cd) // 4):
                os.close(struct.unpack_from("i", cd, i * 4)[0]); n += 1
    return n
print("VERSION", sys.version_info[:2])

sec("A CMSG_LEN / CMSG_SPACE")
for f in (socket.CMSG_LEN, socket.CMSG_SPACE):
    n = f.__name__
    for v in (0, 1, 4, 7, 8, 12, 2**31 - 25, 2**31 - 24, 2**31 - 17, 2**31 - 16, 2**31, -1, 2**63, True):
        w("%s(%r)" % (n, v), f, v)
    w(n + "('x')", f, "x"); w(n + "(1.0)", f, 1.0); w(n + "()", f); w(n + "(1,2)", f, 1, 2); w(n + "(x=1)", lambda: f(x=1))

sec("B argument texts")
a, b = pair()
w("sendmsg()", a.sendmsg); w("sendmsg 5 args", a.sendmsg, [b"x"], [], 0, None, 1); w("sendmsg kw", lambda: a.sendmsg([b"x"], flags=0))
w("recvmsg 4 args", b.recvmsg, 1, 0, 0, 0); w("recvmsg kw", lambda: b.recvmsg(1, flags=0)); w("recvmsg('x')", b.recvmsg, "x"); w("recvmsg(1.0)", b.recvmsg, 1.0)
w("recvmsg(1, 'x')", b.recvmsg, 1, "x"); w("recvmsg(1, 0, 'x')", b.recvmsg, 1, 0, "x"); w("recvmsg(1, 0, 2**31)", b.recvmsg, 1, 0, 2**31)
w("recvmsg(-1, 'x')", b.recvmsg, -1, "x"); w("recvmsg(2**63)", b.recvmsg, 2**63); w("recvmsg(1, 2**31)", b.recvmsg, 1, 2**31)
w("recvmsg(1, 2**20) timeout", lambda: (b.settimeout(0.05), b.recvmsg(1, 2**20))[1]); b.settimeout(5)
w("recvmsg_into()", b.recvmsg_into); w("recvmsg_into 4 args", b.recvmsg_into, [], 0, 0, 0); w("recvmsg_into kw", lambda: b.recvmsg_into([bytearray(1)], flags=0))
w("recvmsg_into([1])", b.recvmsg_into, [1]); w("recvmsg_into(bytearray)", b.recvmsg_into, bytearray(3)); w("recvmsg_into([ba], -1)", b.recvmsg_into, [bytearray(1)], -1)
w("recvmsg_into([ba], 'x')", b.recvmsg_into, [bytearray(1)], "x"); w("recvmsg_into(5, -1)", b.recvmsg_into, 5, -1)
w("sendmsg([b'x'], [], 'x')", a.sendmsg, [b"x"], [], "x"); w("sendmsg([b'x'], [], 2**31)", a.sendmsg, [b"x"], [], 2**31)
w("sendmsg([b'x'], None)", a.sendmsg, [b"x"], None); w("sendmsg([b'x'], 5)", a.sendmsg, [b"x"], 5)
w("sendmsg([memoryview non-contig])", a.sendmsg, [memoryview(b"abcd")[::2]])
w("sendmsg(['x'], [], 'y')", a.sendmsg, ["x"], [], "y")             # which converts first: flags or data
w("sendmsg(5, [(1,2)])", a.sendmsg, 5, [(1, 2)])                    # data or ancillary first
w("sendmsg([b'x'], [(1,2)], 0, 'bad addr')", a.sendmsg, [b"x"], [(1, 2)], 0, ("bad", "addr"))
w("sendmsg([b'x'], [], 0, None)", a.sendmsg, [b"x"], [], 0, None); w("  recv", b.recv, 10)
w("sendmsg gen", a.sendmsg, (x for x in [b"g", b"en"])); w("  recv", b.recv, 10)
w("sendmsg array", a.sendmsg, [array.array("i", [1])]); w("  recv", b.recv, 10)
w("sendmsg tuple of bufs", a.sendmsg, (b"t", b"u")); w("  recv", b.recv, 10)
w("sendmsg anc tuple", a.sendmsg, [b"x"], ()); w("  recv", b.recv, 10)
w("sendmsg anc gen", a.sendmsg, [b"x"], (x for x in [])); w("  recv", b.recv, 10)

sec("C ancillary item forms")
r1, w1 = os.pipe()
fdb = struct.pack("i", w1)
for label, anc in [("list item", [[SOL, RIGHTS, fdb]]), ("int item", [5]), ("str item", ["abc"]), ("4-tuple", [(SOL, RIGHTS, fdb, 1)]),
                   ("level str", [("a", RIGHTS, fdb)]), ("type 2**40", [(SOL, 2**40, fdb)]), ("level 2**31", [(2**31, RIGHTS, fdb)]),
                   ("data int", [(SOL, RIGHTS, 5)]), ("data bytearray", [(SOL, RIGHTS, bytearray(fdb))]), ("data memoryview", [(SOL, RIGHTS, memoryview(fdb))]),
                   ("data array", [(SOL, RIGHTS, array.array("i", [w1]))]), ("tuple subclass", [type("T", (tuple,), {})((SOL, RIGHTS, fdb))]),
                   ("level float", [(1.0, RIGHTS, fdb)]), ("bad level", [(9999, 1, b"")]), ("empty data", [(SOL, RIGHTS, b"")]),
                   ("bad second item", [(SOL, RIGHTS, fdb), (1, 2)])]:
    before = nfds()
    res = w("sendmsg anc " + label, a.sendmsg, [b"z"], anc)
    if res is not None:
        b.settimeout(0.2)
        try:
            data, ranc, fl, ad = b.recvmsg(10, 256)
            print("  got", data, [(lv, ty, len(cd)) for lv, ty, cd in ranc], fl, ad)
            close_rights(ranc)
        except BaseException as e:
            print("  recv !!", type(e).__name__, e.args)
        b.settimeout(5)
    print("  fd delta", nfds() - before)
os.close(r1); os.close(w1)

sec("D recvmsg control buffer sizes (one descriptor sent)")
for anc in (1, 8, 15, 16, 17, 19, 20, 21, 23, 24, 1000):
    r1, w1 = os.pipe()
    before = nfds()
    a.sendmsg([b"q"], [(SOL, RIGHTS, struct.pack("i", w1))])
    try:
        data, ranc, fl, ad = b.recvmsg(10, anc)
        print("anc %d -> %r %r ctrunc=%s" % (anc, data, [(lv, ty, len(cd)) for lv, ty, cd in ranc], fl & socket.MSG_CTRUNC != 0), "fl", fl)
        n = close_rights(ranc)
    except BaseException as e:
        print("anc %d !! %s %r" % (anc, type(e).__name__, e.args))
    print("  fd delta after closing received", nfds() - before)
    os.close(r1); os.close(w1)

sec("E two and three descriptors, truncation")
for k, anc in ((2, socket.CMSG_LEN(4)), (2, socket.CMSG_LEN(4) + 3), (2, socket.CMSG_SPACE(4)), (2, socket.CMSG_LEN(8)), (3, socket.CMSG_LEN(8)), (3, socket.CMSG_SPACE(12))):
    ps = [os.pipe() for _ in range(k)]
    fds = [p[1] for p in ps]
    before = nfds()
    a.sendmsg([b"m"], [(SOL, RIGHTS, struct.pack("%di" % k, *fds))])
    data, ranc, fl, ad = b.recvmsg(10, anc)
    got = [(lv, ty, len(cd)) for lv, ty, cd in ranc]
    inh = [os.get_inheritable(struct.unpack_from("i", cd, i * 4)[0]) for lv, ty, cd in ranc for i in range(len(cd) // 4)]
    close_rights(ranc)
    print("k=%d anc=%d -> %r %r flags=%d inheritable=%r delta=%d" % (k, anc, data, got, fl, inh, nfds() - before))
    for p in ps: os.close(p[0]); os.close(p[1])

sec("F MSG_CMSG_CLOEXEC, MSG_PEEK with descriptors, two items in one message")
r1, w1 = os.pipe()
a.sendmsg([b"c"], [(SOL, RIGHTS, struct.pack("i", w1))])
data, ranc, fl, ad = b.recvmsg(10, 64, socket.MSG_CMSG_CLOEXEC)
nfd = struct.unpack("i", ranc[0][2])[0]
print("cloexec flags", fl, fl == socket.MSG_CMSG_CLOEXEC, "inheritable", os.get_inheritable(nfd)); os.close(nfd)
before = nfds()
a.sendmsg([b"pk"], [(SOL, RIGHTS, struct.pack("i", w1))])
data, ranc, fl, ad = b.recvmsg(1, 64, socket.MSG_PEEK)
print("peek", data, [(lv, ty, len(cd)) for lv, ty, cd in ranc], fl); close_rights(ranc)
data, ranc, fl, ad = b.recvmsg(10, 64)
print("after peek", data, [(lv, ty, len(cd)) for lv, ty, cd in ranc], fl); close_rights(ranc)
print("  delta", nfds() - before)
cred = struct.pack("3i", os.getpid(), os.getuid(), os.getgid())
w("sendmsg creds+rights", a.sendmsg, [b"two"], [(SOL, CREDS, cred), (SOL, RIGHTS, struct.pack("i", w1))])
b.setsockopt(SOL, socket.SO_PASSCRED, 1)
a.send(b"pc")
data, ranc, fl, ad = b.recvmsg(10, 256)
print("passcred", data, [(lv, ty, len(cd), struct.unpack("3i", cd) == (os.getpid(), os.getuid(), os.getgid()) if ty == CREDS else None) for lv, ty, cd in ranc], fl)
data, ranc, fl, ad = b.recvmsg(10, 256)
print("creds+rights (sent before SO_PASSCRED)", data, [(lv, ty, len(cd)) for lv, ty, cd in ranc], fl); close_rights(ranc)
w("sendmsg creds+rights 2", a.sendmsg, [b"two"], [(SOL, CREDS, cred), (SOL, RIGHTS, struct.pack("i", w1))])
data, ranc, fl, ad = b.recvmsg(10, 256)
print("creds+rights", data, [(lv, ty, len(cd)) for lv, ty, cd in ranc], fl); close_rights(ranc)
for anc in (20, 28, 32, 40, 52, 56):
    a.sendmsg([b"s"], [(SOL, RIGHTS, struct.pack("i", w1))])
    before = nfds()
    data, ranc, fl, ad = b.recvmsg(10, anc)
    print("passcred+rights anc %d" % anc, [(lv, ty, len(cd)) for lv, ty, cd in ranc], fl, "fds", close_rights(ranc), "delta", nfds() - before)
b.setsockopt(SOL, socket.SO_PASSCRED, 0)
w("sendmsg foreign pid creds", a.sendmsg, [b"x"], [(SOL, CREDS, struct.pack("3i", 1, os.getuid(), os.getgid()))])
os.close(r1); os.close(w1)

sec("G recvmsg_into")
a.send(b"0123456789")
bufs = [bytearray(3), memoryview(bytearray(4)), array.array("b", [0] * 2)]
w("into 3 bufs", b.recvmsg_into, bufs); print("  ", [bytes(x) for x in bufs])
a.send(b"ab")
bufs = [bytearray(3), bytearray(4)]
w("into short", b.recvmsg_into, bufs); print("  ", [bytes(x) for x in bufs])
w("  rest", b.recv, 10)
same = bytearray(3); a.send(b"xyzw")
w("into same twice", b.recvmsg_into, [same, same]); print("  ", bytes(same))
w("into empty list", lambda: (b.settimeout(0.2), b.recvmsg_into([]))[1]); b.settimeout(5)
a.send(b"q"); w("into zero-length buf", b.recvmsg_into, [bytearray(0)]); w("  rest", b.recv, 10)
w("into mv readonly", b.recvmsg_into, [memoryview(b"ab")]); w("into bytes", b.recvmsg_into, [b"ab"])
w("into gen", lambda: (a.send(b"gg"), b.recvmsg_into(x for x in [bytearray(2)]))[1])
w("recvmsg(0) with data", lambda: (a.send(b"z"), b.recvmsg(0))[1]); w("  rest", b.recv, 10)
w("recvmsg(0, 0) no data timeout", lambda: (b.settimeout(0.1), b.recvmsg(0))[1]); b.settimeout(5)

sec("H datagrams, addresses, connected sockets")
ux = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM); ALL.append(ux); ux.bind(os.path.join(TMP, "x")); ux.settimeout(5)
uy = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM); ALL.append(uy); uy.settimeout(5)
w("unbound sender", uy.sendmsg, [b"u"], [], 0, os.path.join(TMP, "x")); w("  recvmsg", ux.recvmsg, 10)
w("unbound sender into", lambda: (uy.sendmsg([b"uu"], [], 0, os.path.join(TMP, "x")), ux.recvmsg_into([bytearray(1)]))[1])
w("dgram trunc into", lambda: (uy.sendmsg([b"abcdef"], [], 0, os.path.join(TMP, "x")), ux.recvmsg_into([bytearray(2), bytearray(2)]))[1])
w("dgram MSG_TRUNC flag", lambda: (uy.sendmsg([b"abcdef"], [], 0, os.path.join(TMP, "x")), ux.recvmsg(2, 0, socket.MSG_TRUNC))[1])
w("bad address type", uy.sendmsg, [b"u"], [], 0, 5)
w("address to missing path", uy.sendmsg, [b"u"], [], 0, os.path.join(TMP, "missing"))
w("no address unconnected dgram", uy.sendmsg, [b"u"])
a2, b2 = pair()
w("stream pair with address", a2.sendmsg, [b"u"], [], 0, os.path.join(TMP, "x"))
w("stream pair with None address", a2.sendmsg, [b"u"], [], 0, None)
w("  recvmsg", b2.recvmsg, 10)
d1, d2 = pair(socket.SOCK_DGRAM)
w("dgram pair with address", d1.sendmsg, [b"u"], [], 0, os.path.join(TMP, "x")); w("  ux recvmsg", lambda: (ux.settimeout(0.2), ux.recvmsg(10))[1]); ux.settimeout(5)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); ALL.append(s); s.bind(("127.0.0.1", 0)); PORTS.add(s.getsockname()[1]); s.settimeout(5)
t = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); ALL.append(t); t.bind(("127.0.0.1", 0)); PORTS.add(t.getsockname()[1]); t.settimeout(5)
c = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); ALL.append(c); c.bind(("127.0.0.1", 0)); PORTS.add(c.getsockname()[1]); c.settimeout(5)
c.connect(s.getsockname())
w("udp connected + other address", c.sendmsg, [b"o"], [], 0, t.getsockname()); w("  t recvmsg", t.recvmsg, 10)
w("udp connected no address", c.sendmsg, [b"n"]); w("  s recvmsg", s.recvmsg, 10)
w("udp recvmsg_into address", lambda: (c.sendmsg([b"ri"]), s.recvmsg_into([bytearray(4)]))[1])
w("udp ipv6 address on v4", c.sendmsg, [b"o"], [], 0, ("::1", 0, 0, 0))
s6 = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM); ALL.append(s6); s6.bind(("::1", 0)); PORTS.add(s6.getsockname()[1]); s6.settimeout(5)
w("udp6 sendmsg/recvmsg", lambda: (s6.sendmsg([b"6"], [], 0, s6.getsockname()), s6.recvmsg(10))[1])

sec("I modes and errors")
w("recvmsg timeout", lambda: (b.settimeout(0.05), b.recvmsg(10))[1]); b.settimeout(5)
b.setblocking(False); w("recvmsg nonblocking", b.recvmsg, 10); w("recvmsg_into nonblocking", b.recvmsg_into, [bytearray(1)]); b.settimeout(5)
b.settimeout(None); w("recvmsg MSG_DONTWAIT blocking", b.recvmsg, 10, 0, socket.MSG_DONTWAIT); b.settimeout(5)
w("recvmsg MSG_DONTWAIT timeout", lambda: (b.settimeout(0.05), b.recvmsg(10, 0, socket.MSG_DONTWAIT))[1]); b.settimeout(5)
z1, z2 = pair(); z2.close()
w("sendmsg to closed peer", z1.sendmsg, [b"x"]); z1.close()
w("sendmsg closed", z1.sendmsg, [b"x"]); w("recvmsg closed", z1.recvmsg, 1); w("recvmsg_into closed", z1.recvmsg_into, [bytearray(1)])
w("sendmsg closed bad data", z1.sendmsg, 5)
w("recvmsg big bufsize closed", z1.recvmsg, 2**62)
e1, e2 = pair(); e2.shutdown(socket.SHUT_WR)
w("recvmsg at EOF", e1.recvmsg, 10, 64); w("recvmsg_into at EOF", e1.recvmsg_into, [bytearray(1)])
lst = [b"li"]
class Evil:
    def __buffer__(self, flags): lst.append(b"!"); return memoryview(b"ev")
w("sendmsg __buffer__", a.sendmsg, [Evil()]); w("  recv", b.recv, 10)
w("sendmsg anc data str", a.sendmsg, [b"x"], [(SOL, RIGHTS, "x")])
w("sendmsg huge iovec count", a.sendmsg, [b""] * 2000)
w("recvmsg_into huge iovec count", lambda: (a.send(b"h"), b.recvmsg_into([bytearray(1)] * 2000))[1])
w("  drain", lambda: (b.settimeout(0.1), b.recv(10))[1]); b.settimeout(5)

sec("J audit")
events = []
def hook(ev, args):
    if ev.startswith("socket."): events.append((ev, len(args), [v if isinstance(v, (int, str, type(None))) else type(v).__name__ for v in args]))
sys.addaudithook(hook)
a.sendmsg([b"1"]); b.recv(10)
a.sendmsg([b"2"], [], 0, None); b.recv(10)
w("audit then bad data", a.sendmsg, 5)
w("audit then bad anc", a.sendmsg, [b"x"], [(1, 2)])
w("bad flags no audit", a.sendmsg, [b"x"], [], "f")
w("bad address no audit", uy.sendmsg, [b"x"], [], 0, 5)
uy.sendmsg([b"3"], [], 0, os.path.join(TMP, "x")); ux.recv(10)
b.recvmsg_into  # no event expected
a.send(b"4"); b.recvmsg(10); a.send(b"5"); b.recvmsg_into([bytearray(2)])
socket.CMSG_LEN(1); socket.CMSG_SPACE(1)
evs = list(events)
for e in evs: print(norm(repr(e)))

sec("K end")
for z in ALL:
    try: z.close()
    except OSError: pass
shutil.rmtree(TMP, ignore_errors=True)
print("done")
