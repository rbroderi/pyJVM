# SPDX-License-Identifier: GPL-3.0-or-later
import os

# Kernel sockets on POSIX (_socket on libc): creation, AF_UNIX, TCP and UDP on loopback, timeouts, options, errors.
# POSIX only: on Windows both interpreters print just the first line (socket_loopback_basic covers Winsock).
# SAFETY: loopback and AF_UNIX only, ephemeral ports (bind port 0), a timeout on every socket that can block, every
# socket closed. Ports, descriptors and temporary paths are never printed.
# Departures from the N3 draft (work/n3/cases/socket_posix_basic.py), and only these: fdn's regex is fd=\d+ (the draft's
# lost its backslash); descriptor 9999 goes through closed_fd (2.3 D3); the hasattr(_socket, "CAPI") column is dropped
# (plan 1.1: CAPI is absent in N3).
print(os.name)

if os.name == "posix":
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
        # 9999 only shows EBADF; refuse to go on if this process holds it.
        try:
            os.fstat(n)
        except OSError:
            return n
        raise SystemExit("descriptor %d is open here; refusing to use it" % n)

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
    print(struct.unpack("3i", a.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)) == (os.getpid(), os.getuid(), os.getgid()))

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
    d = socket.socket()
    print(d.gettimeout(), socket.getdefaulttimeout())
    d.close()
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
    print(us.getsockname() == path, os.path.exists(path), us.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN))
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
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    print(srv.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR))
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
    cl.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    print(cl.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY), cl.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE),
          cl.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR), len(cl.getsockopt(socket.SOL_SOCKET, socket.SO_LINGER, 8)))
    w("getsockopt bad", cl.getsockopt, socket.SOL_SOCKET, 9999)
    w("getsockopt buflen", cl.getsockopt, socket.SOL_SOCKET, socket.SO_TYPE, 2000)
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
    print(select.select([], [nb], [], 10)[1] == [nb], nb.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR))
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
    print(v6.getsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY))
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
    print("done")
