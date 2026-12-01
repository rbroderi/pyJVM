# CPython-only probe 2 for N3 ticket 4. SAFETY: nothing here reaches a resolver: hosts are numeric literals that fail
# with EAI_ADDRFAMILY before any lookup (v4 literal on AF_INET6 etc.), None/()/failing idna encodings, or loopback binds.
import os, signal, socket, sys, warnings

if os.getuid() == 0:
    sys.exit(0)
signal.alarm(60)
print("lane", sys.version_info[:2])


def run(label, family, addr, prefix=""):
    s = socket.socket(family, socket.SOCK_DGRAM)
    s.settimeout(5)
    try:
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            try:
                s.bind(addr)
                out = "ok"
            except BaseException as e:
                out = "!! %s %r cause=%r ctx=%r" % (type(e).__name__, e.args, e.__cause__, e.__context__)
            ws = [(x.category.__name__, str(x.message)) for x in w]
        print(label, repr(addr)[:60], out, ws if ws else "")
    finally:
        s.close()


A4, A6 = socket.AF_INET, socket.AF_INET6
print("--- type errors vs resolution failure (v6 literal on AF_INET -> EAI_ADDRFAMILY, no lookup)")
run("t", A4, ("::1", "x"))
run("t", A4, ("::1", None))
run("t", A4, ("::1", 1.5))
run("t", A4, ("::1", 2**70))
run("t", A6, ("127.0.0.1", "x"))
run("t", A6, ("127.0.0.1", 0, "x"))
run("t", A6, ("127.0.0.1", 0, 0, "x"))
run("t", A6, ("127.0.0.1", 0, 0, None))
run("t", A6, ("127.0.0.1", 70000, 1048576, 1.5))
run("t", A6, ("127.0.0.1", 0, 2**70, 0))
run("t", A6, ("::1", 0, 2**70, 0))
run("t", A6, ("127.0.0.1", 0, 1048576, 2**70))
run("t", A6, ["::1", 0])
run("t", A4, "x")
run("t", A6, None)
run("t", A6, 5)
print("--- idna failures (all non-ASCII, all fail in the codec)")
run("i", A4, ("é" * 70, 0))
run("i", A4, ("é..a", 0))
run("i", A4, ("\ud800", 0))
run("i", A4, ("é\ud800", 0))
run("i", A6, ("é" * 70, 0))
print("--- bytes-ish hosts")
run("b", A4, (bytearray(b"127.0.0.1"), 0))
run("b", A4, (b"127.0.0.1", 0))
