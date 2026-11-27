# SPDX-License-Identifier: GPL-3.0-or-later
import os

# sendmsg / recvmsg / recvmsg_into, descriptor passing (SCM_RIGHTS, socket.send_fds / recv_fds) and audit events of
# _socket on POSIX. POSIX only. SAFETY: AF_UNIX pairs and loopback UDP only, a timeout on every socket, every socket
# and every passed descriptor closed.
# Departures from the N3 draft (work/n3/cases/socket_posix_msg.py), and only these: the two sockets that only send
# (the AF_UNIX datagram sender y and the UDP sender c) get settimeout(10) like the others (2.3 B1: a datagram send can
# block when the receiver's queue is full). The draft has no backslash and no literal descriptor number to fix.
print(os.name)

if os.name == "posix":
    import socket
    import struct
    import sys
    import tempfile

    def w(label, f, *a, **k):
        try:
            print(label, repr(f(*a, **k)))
        except BaseException as e:
            print(label, type(e).__name__, getattr(e, "errno", None), str(e)[:90])

    a, b = socket.socketpair()
    a.settimeout(10)
    b.settimeout(10)
    w("sendmsg", a.sendmsg, [b"ab", bytearray(b"cd"), memoryview(b"ef")])
    w("recvmsg", b.recvmsg, 100)
    a.send(b"xyz")
    w("recvmsg peek", b.recvmsg, 1, 0, socket.MSG_PEEK)
    w("recv", b.recv, 10)
    b1 = bytearray(2)
    b2 = bytearray(5)
    a.send(b"12345")
    w("recvmsg_into", b.recvmsg_into, [b1, b2])
    print(bytes(b1), bytes(b2))
    w("sendmsg empty", a.sendmsg, [])
    w("sendmsg str", a.sendmsg, "x")
    w("sendmsg int", a.sendmsg, 5)
    w("sendmsg bad anc", a.sendmsg, [b"x"], [(1, 2)])
    w("recvmsg -1", b.recvmsg, -1)
    w("recvmsg anc -1", b.recvmsg, 1, -1)
    w("recvmsg_into ro", b.recvmsg_into, [b"ro"])

    # one descriptor through SCM_RIGHTS
    r, wr = os.pipe()
    w("sendmsg rights", a.sendmsg, [b"fd"], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", wr))])
    data, anc, flags, addr = b.recvmsg(10, socket.CMSG_SPACE(4))
    level, kind, cdata = anc[0]
    nfd = struct.unpack("i", cdata)[0]
    print(data, len(anc), level == socket.SOL_SOCKET, kind == socket.SCM_RIGHTS, len(cdata), flags, addr, nfd not in (r, wr), os.get_inheritable(nfd))
    os.write(nfd, b"via passed fd")
    os.close(nfd)
    print(os.read(r, 100))

    # two descriptors, room for one: truncated control data
    a.sendmsg([b"fd"], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("ii", r, wr))])
    data, anc, flags, addr = b.recvmsg(10, socket.CMSG_LEN(4))
    print(data, [(lv, ty, len(cd)) for lv, ty, cd in anc], flags & socket.MSG_CTRUNC != 0)
    for lv, ty, cd in anc:
        for i in range(len(cd) // 4):
            os.close(struct.unpack_from("i", cd, i * 4)[0])

    # socket.send_fds / recv_fds
    print(socket.send_fds(a, [b"msg"], [r, wr]))
    msg, fds, flags, addr = socket.recv_fds(b, 10, 2)
    print(msg, len(fds), flags, addr, all(os.get_inheritable(f) is False for f in fds))
    os.write(fds[1], b"again")
    print(os.read(fds[0], 10))
    for f in fds + [r, wr]:
        os.close(f)
    a.close()
    b.close()

    # datagrams with an address
    tmp = tempfile.mkdtemp(prefix="pyjvm-msg")
    x = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    y = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    x.bind(os.path.join(tmp, "x"))
    y.bind(os.path.join(tmp, "y"))
    x.settimeout(10)
    y.settimeout(10)
    print(y.sendmsg([b"to", b"-x"], [], 0, os.path.join(tmp, "x")))
    data, anc, flags, addr = x.recvmsg(10)
    print(data, anc, flags, addr == os.path.join(tmp, "y"))
    y.sendto(b"0123456789", os.path.join(tmp, "x"))
    data, anc, flags, addr = x.recvmsg(4)
    print(data, flags & socket.MSG_TRUNC != 0)
    x.close()
    y.close()
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)

    # audit events
    events = []

    def hook(event, args):
        if event.startswith("socket."):
            events.append((event, len(args), [v for v in args if isinstance(v, (int, str, type(None)))]))

    sys.addaudithook(hook)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    s.settimeout(10)
    c = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    c.settimeout(10)
    c.sendto(b"x", s.getsockname())
    c.connect(s.getsockname())
    c.sendmsg([b"y"], [], 0, s.getsockname())
    socket.getaddrinfo("127.0.0.1", 80, 0, socket.SOCK_STREAM)
    socket.gethostbyname("127.0.0.1")
    socket.gethostname()
    socket.getnameinfo(("127.0.0.1", 80), socket.NI_NUMERICHOST | socket.NI_NUMERICSERV)
    socket.getservbyname("http")
    socket.getservbyport(80, "tcp")
    p, q = socket.socketpair()
    for z in (s, c, p, q):
        z.close()
    for ev in events:
        print(ev)
    print("done")
