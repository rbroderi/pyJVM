# CPython-only probe 3 for N3 ticket 4. SAFETY: no resolver is reached: hosts are numeric literals that fail with
# EAI_ADDRFAMILY (a v6 literal on AF_INET, a v4 literal on AF_INET6) or fail in argument conversion first.
import os, signal, socket, sys, _socket

if os.getuid() == 0:
    sys.exit(0)
signal.alarm(60)
print("lane", sys.version_info[:2])


def t(label, f):
    try:
        print(label, "->", repr(f()))
    except BaseException as e:
        print(label, "!!", type(e).__name__, e.args)


print("--- port threshold: where does the huge-port OverflowError sit relative to the gaierror (numeric host, no lookup)")
for v in [2**15, 2**31 - 1, 2**31, 2**32 - 1, 2**32, 2**40, 2**63 - 1, 2**63, 2**64, -2**63, -2**63 - 1, -1, 65536]:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    t("p4 %d" % v, lambda: s.bind(("::1", v)))
    s.close()
    s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
    t("p6 %d" % v, lambda: s.bind(("127.0.0.1", v)))
    s.close()
print("--- argument counts")
t("inet_aton()", lambda: _socket.inet_aton())
t("inet_aton(1,2)", lambda: _socket.inet_aton("1", "2"))
t("inet_aton(kw)", lambda: _socket.inet_aton(x="1"))
t("inet_ntoa()", lambda: _socket.inet_ntoa())
t("inet_ntoa(1,2)", lambda: _socket.inet_ntoa(b"1234", 1))
t("inet_pton(1)", lambda: _socket.inet_pton(2))
t("inet_pton(3)", lambda: _socket.inet_pton(2, "1.2.3.4", 1))
t("inet_pton(kw)", lambda: _socket.inet_pton(2, string="1.2.3.4"))
t("inet_ntop(1)", lambda: _socket.inet_ntop(2))
t("inet_ntop(3)", lambda: _socket.inet_ntop(2, b"1234", 1))
t("inet_pton('x', s)", lambda: _socket.inet_pton("x", "1.2.3.4"))
t("inet_pton(2**40, s)", lambda: _socket.inet_pton(2**40, "1.2.3.4"))
t("inet_pton(-2**40, s)", lambda: _socket.inet_pton(-2**40, "1.2.3.4"))
t("inet_pton(1.5, s)", lambda: _socket.inet_pton(1.5, "1.2.3.4"))
t("inet_pton(True, s)", lambda: _socket.inet_pton(True, "x"))
t("inet_ntop(2**40, b)", lambda: _socket.inet_ntop(2**40, b"1234"))
t("inet_ntop('x', b)", lambda: _socket.inet_ntop("x", b"1234"))
t("inet_ntop(2, 5)", lambda: _socket.inet_ntop(2, 5))
t("inet_ntop(5, 5)", lambda: _socket.inet_ntop(5, 5))
t("inet_ntop(2, memoryview)", lambda: _socket.inet_ntop(2, memoryview(b"1234")))
t("inet_ntoa(memoryview)", lambda: _socket.inet_ntoa(memoryview(b"1234")))
t("inet_ntoa(array)", lambda: _socket.inet_ntoa(__import__("array").array("B", [1, 2, 3, 4])))
t("inet_aton(str subclass)", lambda: _socket.inet_aton(type("S", (str,), {})("1.2.3.4")))
t("inet_aton(surrogate)", lambda: _socket.inet_aton("1.2.3.4\ud800"))
t("inet_aton(non-ascii)", lambda: _socket.inet_aton("1.2.3.é"))
t("inet_pton(non-ascii)", lambda: _socket.inet_pton(2, "1.2.3.é"))
t("inet_pton(10, '::1' bytes len)", lambda: len(_socket.inet_pton(10, "::")))
t("inet_pton(0, x)", lambda: _socket.inet_pton(0, "1.2.3.4"))
t("inet_pton(-1, x)", lambda: _socket.inet_pton(-1, "1.2.3.4"))
t("htons()", lambda: _socket.htons())
t("htons(1,2)", lambda: _socket.htons(1, 2))
t("htons(x=1)", lambda: _socket.htons(x=1))
t("htonl()", lambda: _socket.htonl())
t("htons(-2**40)", lambda: _socket.htons(-2**40))
t("htons(2**63)", lambda: _socket.htons(2**63))
t("htons(-2**31)", lambda: _socket.htons(-2**31))
t("htons(65535)", lambda: _socket.htons(65535))
t("htons(None)", lambda: _socket.htons(None))
t("htonl(-2**40)", lambda: _socket.htonl(-2**40))
t("htonl(2**32-1)", lambda: _socket.htonl(2**32 - 1))
t("htonl(2**64)", lambda: _socket.htonl(2**64))
t("htonl(None)", lambda: _socket.htonl(None))
t("htonl(False)", lambda: _socket.htonl(False))
class I:
    def __index__(self): return 3
t("htons(__index__)", lambda: _socket.htons(I()))
t("htonl(__index__)", lambda: _socket.htonl(I()))
t("htonl(int subclass)", lambda: _socket.htonl(type("J", (int,), {})(5)))
