# SPDX-License-Identifier: GPL-3.0-or-later
# N3 ticket 7: the resolver functions of _socket (getaddrinfo, getnameinfo, gethostbyname, gethostbyname_ex,
# gethostbyaddr) on CPython and pyJVM. Output is compared line by line.
# SAFETY (n3_plan 2.3 A2): NO DNS. Every host is numeric, "localhost" with AF_INET (answered by /etc/hosts) or used with
# AI_NUMERICHOST (getnameinfo forces it); reverse lookups only for 127.0.0.1 and ::1; no socket is created and no packet
# is sent; no malformed or invalid name is ever passed to a resolver without AI_NUMERICHOST. Known gaps, so not here:
# non-ASCII host names (pyJVM has no idna codec: unicodedata) and the UnicodeError CPython raises for an over-long ASCII
# label. The host name is never printed.
import os
import signal
import sys

if os.name != "posix" or os.getuid() == 0:
    raise SystemExit("posix, not root")
signal.alarm(120)
import _socket

I4, I6, UX = _socket.AF_INET, _socket.AF_INET6, _socket.AF_UNIX
ST, DG, NH = _socket.SOCK_STREAM, _socket.SOCK_DGRAM, _socket.AI_NUMERICHOST
G, N = _socket.getaddrinfo, _socket.getnameinfo
NN = _socket.NI_NUMERICHOST | _socket.NI_NUMERICSERV


def w(label, f, *a, **k):
    try:
        print(label, "->", repr(f(*a, **k)))
    except BaseException as e:
        print(label, "!!", type(e).__name__, getattr(e, "errno", None), e.args)


print("== getaddrinfo")
w("gai 127.0.0.1 80", G, "127.0.0.1", 80)
w("gai stream", G, "127.0.0.1", 80, 0, ST)
w("gai kw", lambda: G(host="127.0.0.1", port=80, family=I4, type=DG, proto=17, flags=NH))
w("gai kw order", lambda: G(port=80, host="127.0.0.1", type=ST))
w("gai ::1", G, "::1", 80, 0, ST)
w("gai ::1 scope", G, "fe80::1%lo", 80, 0, ST, 0, NH)
w("gai None passive", G, None, 80, 0, ST, 0, _socket.AI_PASSIVE)
w("gai None", G, None, 80, 0, ST)
w("gai None v4 passive", G, None, 80, I4, ST, 0, _socket.AI_PASSIVE)
w("gai localhost v4", G, "localhost", 80, I4, ST)
w("gai port str", G, "127.0.0.1", "80", 0, ST)
w("gai port http", G, "127.0.0.1", "http", 0, ST)
w("gai port bytes", G, "127.0.0.1", b"80", 0, ST)
w("gai port None", G, "127.0.0.1", None, 0, ST)
w("gai port bad svc", G, "127.0.0.1", "nosuchsvc", 0, ST)
w("gai port numeric str nul", G, "127.0.0.1", "80\0x", 0, ST)
w("gai port float", G, "127.0.0.1", 1.5)
w("gai port bytearray", G, "127.0.0.1", bytearray(b"80"))
w("gai port list", G, "127.0.0.1", [80])
w("gai port -1", G, "127.0.0.1", -1, 0, ST)
w("gai port 70000", G, "127.0.0.1", 70000, 0, ST)
w("gai port 2**70", G, "127.0.0.1", 2**70, 0, ST)
w("gai port 0", G, "127.0.0.1", 0, 0, ST)
w("gai host bytes", G, b"127.0.0.1", 80, 0, ST)
w("gai host bytearray", G, bytearray(b"127.0.0.1"), 80)
w("gai host int", G, 5, 80)
w("gai host list", G, ["127.0.0.1"], 80)
w("gai both None", G, None, None)
w("gai host empty", G, "", 80, 0, ST, 0, NH)
w("gai host bytes empty", G, b"", 80, 0, ST, 0, NH)
w("gai numeric fail", G, "no.such.invalid", 80, 0, ST, 0, NH)
w("gai family mismatch", G, "127.0.0.1", 80, I6, ST, 0, NH)
w("gai v6 on v4", G, "::1", 80, I4, ST, 0, NH)
w("gai bad family", G, "127.0.0.1", 80, 999)
w("gai unix family", G, "127.0.0.1", 80, UX)
w("gai bad socktype", G, "127.0.0.1", 80, 0, 999)
w("gai bad flags", G, "127.0.0.1", 80, 0, 0, 0, 2**20)
w("gai canonname", G, "127.0.0.1", 80, 0, ST, 0, _socket.AI_CANONNAME | NH)
w("gai canonname v6", G, "::1", 80, 0, ST, 0, _socket.AI_CANONNAME | NH)
w("gai nul", G, "127.0.0.1\0", 80)
w("gai numericserv", G, "127.0.0.1", "80", 0, ST, 0, _socket.AI_NUMERICSERV)
w("gai numericserv name", G, "127.0.0.1", "http", 0, ST, 0, _socket.AI_NUMERICSERV)
w("gai 0 args", G)
w("gai 1 arg", G, "127.0.0.1")
w("gai 7 args", G, "127.0.0.1", 80, 0, 0, 0, 0, 0)
w("gai bad kw", lambda: G("127.0.0.1", 80, bogus=1))
w("gai dup kw", lambda: G("127.0.0.1", 80, host="x"))
w("gai family str", G, "127.0.0.1", 80, "x")
w("gai family float", G, "127.0.0.1", 80, 1.5)
w("gai family big", G, "127.0.0.1", 80, 2**40)
w("gai type big", G, "127.0.0.1", 80, 0, -(2**40))
w("gai family None", G, "127.0.0.1", 80, None)
r = G("127.0.0.1", 80, 0, ST)
print("gai result types", type(r).__name__, [type(v).__name__ for v in r[0]], [type(v).__name__ for v in r[0][4]])
r = G("::1", 80, 0, ST)
print("gai v6 types", [type(v).__name__ for v in r[0][4]])
e = None
try:
    G("no.such.invalid", 80, 0, ST, 0, NH)
except _socket.gaierror as x:
    e = x
print("gaierror", type(e).__mro__[1].__name__, type(e).__name__, type(e).__module__, e.errno, e.strerror, e.filename, str(e))
print("gaierror is", _socket.gaierror.__mro__[1].__name__, _socket.herror.__mro__[1].__name__, _socket.herror.__module__)

print("== getnameinfo")
w("gni numeric", N, ("127.0.0.1", 80), NN)
w("gni v6", N, ("::1", 80, 0, 0), NN)
w("gni v6 2-tuple", N, ("::1", 80), NN)
w("gni v6 3-tuple", N, ("::1", 80, 5), NN)
w("gni service name", N, ("127.0.0.1", 80), _socket.NI_NUMERICHOST)
w("gni host name", N, ("127.0.0.1", 80), _socket.NI_NUMERICSERV)
w("gni both names", N, ("127.0.0.1", 80), 0)
w("gni port 0", N, ("127.0.0.1", 0), NN)
w("gni dgram service", N, ("127.0.0.1", 53), _socket.NI_NUMERICHOST | _socket.NI_DGRAM)
w("gni scope", N, ("fe80::1", 80, 0, 1), NN)
w("gni scope big", N, ("fe80::1", 80, 0, 2**31), NN)
w("gni flowinfo ok", N, ("::1", 80, 2**20 - 1, 0), NN)
w("gni flowinfo", N, ("::1", 80, 2**20, 0), NN)
w("gni bad tuple", N, ("127.0.0.1",), NN)
w("gni empty tuple", N, (), NN)
w("gni 5 tuple", N, ("::1", 80, 0, 0, 0), NN)
w("gni not tuple", N, "x", NN)
w("gni list", N, ["127.0.0.1", 80], NN)
w("gni 1 arg", N, ("127.0.0.1", 80))
w("gni 3 args", N, ("127.0.0.1", 80), NN, 0)
w("gni kw", lambda: N(("127.0.0.1", 80), flags=NN))
w("gni 0 args", N)
w("gni flags str", N, ("127.0.0.1", 80), "x")
w("gni flags big", N, ("127.0.0.1", 80), 2**40)
w("gni str port", N, ("127.0.0.1", "80"), NN)
w("gni float port", N, ("127.0.0.1", 80.5), NN)
w("gni big port", N, ("127.0.0.1", 2**40), NN)
w("gni neg port", N, ("127.0.0.1", -1), NN)
w("gni port 70000", N, ("127.0.0.1", 70000), NN)
w("gni host bytes", N, (b"127.0.0.1", 80), NN)
w("gni host int", N, (5, 80), NN)
w("gni host nul", N, ("127.0.0.1\0", 80), NN)
w("gni bad host", N, ("no.such.invalid", 80), NN)
w("gni bad flags", N, ("127.0.0.1", 80), 2**20)
w("gni v4 with 4", N, ("127.0.0.1", 80, 0, 0), NN)
w("gni v4 with 3", N, ("127.0.0.1", 80, 0), NN)
w("gni flow str", N, ("::1", 80, "x"), NN)

print("== gethostby*")
H = (_socket.gethostbyname, _socket.gethostbyname_ex, _socket.gethostbyaddr)
w("gethostbyname ip", H[0], "127.0.0.1")
w("gethostbyname localhost", H[0], "localhost")
w("gethostbyname empty", H[0], "")
w("gethostbyname bcast", H[0], "<broadcast>")
w("gethostbyname 255", H[0], "255.255.255.255")
w("gethostbyname bytes", H[0], b"127.0.0.1")
w("gethostbyname bytearray", H[0], bytearray(b"127.0.0.1"))
w("gethostbyname v6", H[0], "::1")
w("gethostbyname short", H[0], "127.1")
w("gethostbyname int", H[0], 5)
w("gethostbyname None", H[0], None)
w("gethostbyname list", H[0], ["127.0.0.1"])
w("gethostbyname memoryview", H[0], memoryview(b"127.0.0.1"))
w("gethostbyname nul", H[0], "127.0.0.1\0")
w("gethostbyname bytes nul", H[0], b"127.0.0.1\0")
w("gethostbyname 0 args", H[0])
w("gethostbyname 2 args", H[0], "127.0.0.1", "x")
w("gethostbyname kw", lambda: H[0](name="127.0.0.1"))
w("gethostbyname_ex localhost", H[1], "localhost")
w("gethostbyname_ex ip", H[1], "127.0.0.1")
w("gethostbyname_ex bytes", H[1], b"127.0.0.1")
w("gethostbyname_ex v6", H[1], "::1")
w("gethostbyname_ex int", H[1], 5)
w("gethostbyname_ex None", H[1], None)
w("gethostbyname_ex nul", H[1], "127.0.0.1\0")
w("gethostbyname_ex 0 args", H[1])
w("gethostbyname_ex kw", lambda: H[1](host="127.0.0.1"))
w("gethostbyaddr 127.0.0.1", H[2], "127.0.0.1")
w("gethostbyaddr ::1", lambda: (type(H[2]("::1")[0]).__name__, H[2]("::1")[2]))
w("gethostbyaddr bytes", H[2], b"127.0.0.1")
w("gethostbyaddr empty", H[2], "")        # getaddrinfo(NULL, "0", AI_PASSIVE) gives two addresses: an error before any lookup
w("gethostbyaddr int", H[2], 5)
w("gethostbyaddr None", H[2], None)
w("gethostbyaddr nul", H[2], "127.0.0.1\0")
w("gethostbyaddr 0 args", H[2])
w("gethostbyaddr kw", lambda: H[2](ip_address="127.0.0.1"))
w("getfqdn", lambda: type(__import__("socket").getfqdn("127.0.0.1")).__name__)

print("== audit")
events = []
sys.addaudithook(lambda ev, args: events.append((ev, args)) if ev.startswith("socket.") else None)
G("127.0.0.1", 80, 0, ST)
G(b"127.0.0.1", "80", I4, ST, 6, NH)
try:
    G(None, None, 0, 0, 0, 0)
except _socket.gaierror:
    pass
try:
    G(5, 80)
except TypeError:
    pass
try:
    G("127.0.0.1", 1.5)
except OSError:
    pass
H[0]("127.0.0.1")
H[0](b"127.0.0.1")
H[1]("127.0.0.1")
H[2]("127.0.0.1")
N(("127.0.0.1", 80), NN)
N(("::1", 80, 0, 0), NN)
try:
    N(("127.0.0.1", 80, 2**21, 0), NN)
except OverflowError:
    pass
try:
    N("x", NN)
except TypeError:
    pass
try:
    H[0](5)
except TypeError:
    pass
for ev, args in events:
    print("AUDIT", ev, args)
print("done")
