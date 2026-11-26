# SPDX-License-Identifier: GPL-3.0-or-later
import os

# Name and address functions of _socket on POSIX: getaddrinfo, getnameinfo, gethostby*, getservby*, inet_*, if_*.
# POSIX only. SAFETY: no DNS query is made: hosts are numeric, "localhost" (from /etc/hosts) or looked up with
# AI_NUMERICHOST; services come from /etc/services. No socket is created. The host name is never printed.
print(os.name)

if os.name == "posix":
    import _socket
    import socket

    def w(label, f, *a, **k):
        try:
            print(label, repr(f(*a, **k)))
        except BaseException as e:
            print(label, type(e).__name__, getattr(e, "errno", None), e.args)

    ST, DG, NH = socket.SOCK_STREAM, socket.SOCK_DGRAM, socket.AI_NUMERICHOST
    G = socket.getaddrinfo
    w("gai v4", G, "127.0.0.1", 80)
    w("gai v4 stream", G, "127.0.0.1", 80, 0, ST)
    w("gai kw", lambda: G(host="127.0.0.1", port=80, family=socket.AF_INET, type=DG, proto=17, flags=NH))
    w("gai v6", G, "::1", 80, 0, ST)
    w("gai scope", G, "fe80::1%lo", 80, 0, ST, 0, NH)
    w("gai passive", G, None, 80, 0, ST, 0, socket.AI_PASSIVE)
    w("gai None", G, None, 80, 0, ST)
    w("gai localhost v4", G, "localhost", 80, socket.AF_INET, ST)
    w("gai port str", G, "127.0.0.1", "80", 0, ST)
    w("gai port name", G, "127.0.0.1", "http", 0, ST)
    w("gai port bytes", G, "127.0.0.1", b"80", 0, ST)
    w("gai port None", G, "127.0.0.1", None, 0, ST)
    w("gai host bytes", G, b"127.0.0.1", 80, 0, ST)
    w("gai canonname", G, "127.0.0.1", 80, 0, ST, 0, socket.AI_CANONNAME | NH)
    w("gai bad service", G, "127.0.0.1", "nosuchsvc", 0, ST)
    w("gai port float", G, "127.0.0.1", 1.5)
    w("gai host int", G, 5, 80)
    w("gai both None", G, None, None)
    w("gai numeric fail", G, "no.such.invalid", 80, 0, ST, 0, NH)
    w("gai family mismatch", G, "127.0.0.1", 80, socket.AF_INET6, ST, 0, NH)
    w("gai bad family", G, "127.0.0.1", 80, 999)
    w("gai bad socktype", G, "127.0.0.1", 80, 0, 999)
    w("gai bad flags", G, "127.0.0.1", 80, 0, 0, 0, 2**20)
    w("gai idna", G, "é.invalid", 80, 0, ST, 0, NH)
    w("gai 1 arg", _socket.getaddrinfo, "127.0.0.1")
    r = G("127.0.0.1", 80, 0, ST)[0]
    print([type(v).__name__ for v in r], [type(v).__name__ for v in _socket.getaddrinfo("127.0.0.1", 80, 0, ST)[0]])
    e = None
    try:
        G("no.such.invalid", 80, 0, ST, 0, NH)
    except socket.gaierror as x:
        e = x
    print(type(e).__mro__[1].__name__, e.errno == socket.EAI_NONAME, e.strerror, e.filename, str(e))

    N = socket.getnameinfo
    NN = socket.NI_NUMERICHOST | socket.NI_NUMERICSERV
    w("gni numeric", N, ("127.0.0.1", 80), NN)
    w("gni v6", N, ("::1", 80, 0, 0), NN)
    w("gni service", N, ("127.0.0.1", 80), socket.NI_NUMERICHOST)
    w("gni host", N, ("127.0.0.1", 80), socket.NI_NUMERICSERV)
    w("gni scope", N, ("fe80::1", 80, 0, 1), NN)
    w("gni bad tuple", N, ("127.0.0.1",), NN)
    w("gni not tuple", N, "x", NN)
    w("gni bad host", N, ("no.such.invalid", 80), NN)
    w("gni flowinfo", N, ("::1", 80, 2**20, 0), NN)
    w("gni v4 4-tuple", N, ("127.0.0.1", 80, 0, 0), NN)

    w("gethostname", lambda: (type(socket.gethostname()).__name__, socket.gethostname() == os.uname().nodename))
    w("gethostbyname ip", socket.gethostbyname, "127.0.0.1")
    w("gethostbyname localhost", socket.gethostbyname, "localhost")
    w("gethostbyname empty", socket.gethostbyname, "")
    w("gethostbyname broadcast", socket.gethostbyname, "<broadcast>")
    w("gethostbyname v6", socket.gethostbyname, "::1")
    w("gethostbyname int", socket.gethostbyname, 5)
    w("gethostbyname_ex", socket.gethostbyname_ex, "localhost")
    w("gethostbyaddr", socket.gethostbyaddr, "127.0.0.1")
    w("getfqdn", socket.getfqdn, "127.0.0.1")
    w("getservbyname", socket.getservbyname, "http")
    w("getservbyname proto", socket.getservbyname, "domain", "udp")
    w("getservbyname bad", socket.getservbyname, "nosuchsvc")
    w("getservbyport", socket.getservbyport, 80)
    w("getservbyport proto", socket.getservbyport, 80, "tcp")
    w("getservbyport range", socket.getservbyport, 65536)
    w("getservbyport none", socket.getservbyport, 64999)
    w("getprotobyname", lambda: (socket.getprotobyname("tcp"), socket.getprotobyname("udp"), socket.getprotobyname("icmp")))
    w("getprotobyname bad", socket.getprotobyname, "zzz")

    for v in ("127.0.0.1", "127.1", "1", "0x7f.1", "0177.0.0.1", "1.2.3.4.5", "256.1.1.1", "", " 1.2.3.4", "1.2.3.4 x", "1.2.3", "4294967295", "4294967296", b"1.2.3.4", "1.2.3.4\0"):
        w("inet_aton %r" % (v,), socket.inet_aton, v)
    for v in (b"\x7f\0\0\1", b"\0\0\0", "1234", bytearray(b"\1\2\3\4")):
        w("inet_ntoa %r" % (v,), socket.inet_ntoa, v)
    for f, v in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET, "127.1"), (socket.AF_INET, "0177.0.0.1"), (socket.AF_INET, ""), (socket.AF_INET6, "::1"), (socket.AF_INET6, "::"),
                 (socket.AF_INET6, "1:2:3:4:5:6:7:8"), (socket.AF_INET6, "::ffff:1.2.3.4"), (socket.AF_INET6, "1::2::3"), (socket.AF_INET6, "fe80::1%lo"), (socket.AF_INET6, "12345::"),
                 (socket.AF_UNIX, "x"), (999, "x"), (socket.AF_INET, b"1.2.3.4"), (socket.AF_INET, "1.2.3.4\0")):
        w("inet_pton %d %r" % (f, v), socket.inet_pton, f, v)
    for f, v in ((socket.AF_INET, b"\x7f\0\0\1"), (socket.AF_INET, b"\0" * 5), (socket.AF_INET6, b"\0" * 15 + b"\1"), (socket.AF_INET6, b"\0" * 16), (socket.AF_INET6, bytes(range(16))),
                 (socket.AF_INET6, b"\0" * 10 + b"\xff\xff\1\2\3\4"), (socket.AF_INET6, b"\0" * 12 + b"\1\2\3\4"), (socket.AF_INET6, bytes.fromhex("20010db8000000000000000000000001")),
                 (socket.AF_INET6, bytes.fromhex("00010000000000010000000000000001")), (socket.AF_INET6, bytes.fromhex("00010000000000000001000000000001")), (socket.AF_INET6, b"\0" * 4),
                 (socket.AF_UNIX, b"x"), (socket.AF_INET, "abcd"), (socket.AF_INET, bytearray(4))):
        w("inet_ntop %d %r" % (f, v), socket.inet_ntop, f, v)

    w("if_nameindex", lambda: (1, "lo") in socket.if_nameindex())
    w("if_nametoindex", socket.if_nametoindex, "lo")
    w("if_nametoindex bad", socket.if_nametoindex, "nosuchif0")
    w("if_indextoname", socket.if_indextoname, 1)
    w("if_indextoname bad", socket.if_indextoname, 9999)
    w("CMSG", lambda: [(socket.CMSG_LEN(n), socket.CMSG_SPACE(n)) for n in (0, 1, 4, 12)])
    w("CMSG_LEN -1", socket.CMSG_LEN, -1)
    w("byte order", lambda: (socket.htons(1), socket.ntohs(0x0100), socket.htonl(1), socket.ntohl(0x01000000), socket.htons(0xffff), socket.htonl(0xffffffff)))
    for f in (socket.htons, socket.htonl):
        for v in (-1, 65536, 2**32, "x"):
            w("%s %r" % (f.__name__, v), f, v)
    print("done")
