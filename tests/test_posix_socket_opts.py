# SPDX-License-Identifier: GPL-3.0-or-later
"""Socket options of the POSIX ``_socket`` module (N3 ticket 8): ``getsockopt`` and ``setsockopt``. The script covers
every line of ``work/n3/measure/m2.py`` section G and the argument, range and ordering rules measured on the three lanes
(3.13, 3.14 and 3.15 differ in the texts of ``setsockopt``); pyJVM and the reference CPython of the lane must print the
same lines, warnings included. Further tests: ``buflen`` of 1, 4 and 1024 never returns bytes past the length the kernel
reported, a value longer than the scratch buffer reaches the kernel whole, and threads do not share option buffers.

SAFETY (n3_plan 2.3): only fresh, unbound, unconnected sockets and ``socketpair`` ends; nothing is bound, connected,
listened on or sent; no name is resolved; every socket is closed; every subprocess has a timeout."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pyjvm315.cli import build_runtime
from pyjvm315.conformance import compare_file
from pyjvm315.selfhost import build_selfhosted

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the POSIX _socket module is Linux-only")


@pytest.fixture(scope="module")
def jvm_kit():
    with tempfile.TemporaryDirectory(prefix="pyjvm-posix-socket-opts-test-") as td:
        runtime = Path(td) / "runtime"
        build_runtime(runtime)
        yield runtime, build_selfhosted(Path(td) / "selfhosted")


def _compare(kit, tmp_path: Path, monkeypatch, script: str) -> None:
    """Run ``script`` under pyJVM and the reference CPython; the outputs must be identical."""
    runtime, selfhosted = kit
    main = tmp_path / "main.py"
    main.write_text(script, encoding="utf-8")
    # compare_file starts CPython and the JVM without a timeout: give every subprocess of this test one
    real_run = subprocess.run
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: real_run(*a, **{"timeout": 900, **k}))
    result = compare_file(main, sys.executable, runtime_cache=runtime, selfhosted=selfhosted)
    assert result.status == "PASS", result.detail


def _run(kit, main: Path, script: str) -> subprocess.CompletedProcess[str]:
    """Run ``script`` under pyJVM only (the pattern of the other POSIX socket tests), with a timeout."""
    from pyjvm315.driver import compile_file
    from pyjvm315.hostver import reference_stdlib, reference_version

    runtime, selfhosted = kit
    main.write_text(script, encoding="utf-8")
    out = main.parent / "out"
    compile_file(main, out, "ConformanceMain")
    shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
    full = os.environ.copy()
    full["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    full["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    full.setdefault("PYTHONIOENCODING", "utf-8")
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-cp", str(out) + os.pathsep + str(selfhosted), "ConformanceMain"]
    return subprocess.run(cmd, cwd=main.parent, capture_output=True, encoding="utf-8", errors="replace", env=full,
                          timeout=600, stdin=subprocess.DEVNULL)


# Section G of m2 and the probes of ticket 8 (E:\pyjvm-work\n3\t8\probe*.py). Raw string: the script has \0 and \1 escapes.
OPTIONS = r'''
import os, sys, signal, struct, warnings, array, _socket
if os.getuid() == 0: raise SystemExit("do not run as root")
signal.alarm(120)
S = _socket.socket
SOL = _socket.SOL_SOCKET
RE = _socket.SO_REUSEADDR
TYPE = _socket.SO_TYPE
NG = (_socket.IPPROTO_TCP, _socket.TCP_NODELAY)
ALL = []
def mk(*a):
    s = S(*a); ALL.append(s); return s
class Idx:
    def __index__(self): return 1
class IntSub(int): pass
def w(label, f, *a, **k):
    with warnings.catch_warnings(record=True) as rec:
        warnings.simplefilter("always")
        try:
            r = f(*a, **k)
            line = "%s -> %r" % (label, r)
        except BaseException as e:
            line = "%s !! %s errno=%r args=%r" % (label, type(e).__name__, getattr(e, "errno", None), e.args)
    print(line, [(x.category.__name__, str(x.message)) for x in rec] or "")
try:
    o = mk(); pa, pb = _socket.socketpair(); ALL += [pa, pb]
    # m2 section G
    w("SO_TYPE", o.getsockopt, SOL, TYPE); w("SO_DOMAIN", o.getsockopt, SOL, _socket.SO_DOMAIN)
    w("SO_PROTOCOL", o.getsockopt, SOL, _socket.SO_PROTOCOL); w("SO_ERROR", o.getsockopt, SOL, _socket.SO_ERROR)
    w("REUSEADDR default", o.getsockopt, SOL, RE); w("set REUSEADDR", o.setsockopt, SOL, RE, 1); w("  get", o.getsockopt, SOL, RE)
    w("set True", o.setsockopt, SOL, _socket.SO_KEEPALIVE, True); w("  get", o.getsockopt, SOL, _socket.SO_KEEPALIVE)
    w("set bytes", o.setsockopt, SOL, _socket.SO_LINGER, struct.pack("ii", 1, 7))
    w("  get buf", o.getsockopt, SOL, _socket.SO_LINGER, 8); w("  get buf 100", lambda: len(o.getsockopt(SOL, _socket.SO_LINGER, 100)))
    # buflen: int form, 1, 2, 4, 8, 1024, out of range
    for n in (0, 1, 2, 4, 8, 1024, -1, 1025, -2**31, 2**31, 2**70):
        w("get TYPE buflen %d" % n, o.getsockopt, SOL, TYPE, n)
    w("get TYPE buflen True", o.getsockopt, SOL, TYPE, True)
    w("get TYPE buflen 1.0", o.getsockopt, SOL, TYPE, 1.0)
    w("get TYPE buflen None", o.getsockopt, SOL, TYPE, None)
    w("get TYPE buflen str", o.getsockopt, SOL, TYPE, "x")
    w("get len 1024", lambda: len(o.getsockopt(SOL, TYPE, 1024))); w("get len 1024 linger", lambda: len(o.getsockopt(SOL, _socket.SO_LINGER, 1024)))
    w("get linger 4", o.getsockopt, SOL, _socket.SO_LINGER, 4); w("get linger int", o.getsockopt, SOL, _socket.SO_LINGER)
    w("get bad opt", o.getsockopt, SOL, 9999); w("get bad level", o.getsockopt, 9999, 1); w("get bad opt buf", o.getsockopt, SOL, 9999, 1024)
    w("get 0 args", o.getsockopt); w("get 1 arg", o.getsockopt, SOL); w("get str", o.getsockopt, "a", 1); w("get 4 args", o.getsockopt, SOL, 1, 4, 5)
    w("get float level", o.getsockopt, 1.0, RE); w("get bool level", o.getsockopt, True, RE); w("get idx level", o.getsockopt, Idx(), RE)
    w("get 2**31 level", o.getsockopt, 2**31, RE); w("get -2**31-1 level", o.getsockopt, -2**31 - 1, RE); w("get 2**70 level", o.getsockopt, 2**70, RE)
    w("get 2**40 opt", o.getsockopt, SOL, 2**40); w("get opt -1", o.getsockopt, SOL, -1)
    w("get kw", lambda: o.getsockopt(level=SOL, option=RE)); w("get kw 3", lambda: o.getsockopt(SOL, RE, buflen=4)); w("get 2 + kw", lambda: o.getsockopt(SOL, option=RE))
    # set: errors of the third argument, the argument count and the order of the checks (per lane)
    w("set bad opt", o.setsockopt, SOL, 9999, 1); w("set bad level", o.setsockopt, 9999, RE, 1)
    w("set str val", o.setsockopt, SOL, RE, "x"); w("set float", o.setsockopt, SOL, RE, 1.5)
    for n in (0, 1, 2, 5): w("set %d args" % n, o.setsockopt, *((SOL, RE, 1, 2, 3)[:n] if n < 3 else (SOL, RE, 1, 2, 3)))
    w("set big int", o.setsockopt, SOL, RE, 2**40); w("set neg big", o.setsockopt, SOL, RE, -2**40); w("set 2**31", o.setsockopt, SOL, RE, 2**31)
    w("set 2**70", o.setsockopt, SOL, RE, 2**70); w("set -2**70", o.setsockopt, SOL, RE, -2**70)
    w("set 2**31-1", o.setsockopt, SOL, RE, 2**31 - 1); w("set -2**31", o.setsockopt, SOL, RE, -2**31); w("set neg", o.setsockopt, SOL, RE, -1)
    w("  get after neg", o.getsockopt, SOL, RE)
    w("set bool", o.setsockopt, SOL, RE, True); w("set Idx", o.setsockopt, SOL, RE, Idx()); w("set IntSub", o.setsockopt, SOL, RE, IntSub(1))
    w("set None optlen 0", o.setsockopt, *NG, None, 0); w("set None no len", o.setsockopt, SOL, RE, None)
    w("set int with len", o.setsockopt, SOL, RE, 1, 4); w("set bytes with len", o.setsockopt, SOL, RE, b"\1\0\0\0", 4)
    w("set bytearray 4 args", o.setsockopt, SOL, RE, bytearray(4), 0); w("set str 4 args", o.setsockopt, SOL, RE, "x", 1)
    w("set float 4 args", o.setsockopt, SOL, RE, 1.5, 4)
    w("set None len 1", o.setsockopt, *NG, None, 1); w("set None len 4", o.setsockopt, *NG, None, 4)
    for v in (-1, -2**31, -2**31 - 1, 2**31, 2**32 - 1, 2**32, 2**33, -2**40, 2**64, 2**70, True, 1.0, "x"):
        w("set None len %r" % (v,), o.setsockopt, *NG, None, v)
    w("set None 4 args bad level", o.setsockopt, "a", RE, None, 1); w("set None 4 args big level", o.setsockopt, 2**40, RE, None, 1)
    w("set bytes+None len", o.setsockopt, SOL, RE, b"1", None)
    w("order str level None 3", o.setsockopt, "a", RE, None); w("order str opt None 3", o.setsockopt, SOL, "a", None)
    w("order str level str val", o.setsockopt, "a", RE, "x"); w("order str opt str val", o.setsockopt, SOL, "a", "x")
    w("set bytearray", o.setsockopt, SOL, RE, bytearray(struct.pack("i", 1))); w("set bytes short", o.setsockopt, SOL, RE, b"\1")
    w("set empty bytes", o.setsockopt, SOL, RE, b""); w("set bytes 8", o.setsockopt, SOL, RE, b"\1\0\0\0\0\0\0\0")
    w("set memoryview", o.setsockopt, SOL, RE, memoryview(struct.pack("i", 1))); w("set array", o.setsockopt, SOL, RE, array.array("i", [1]))
    # values around and beyond the 1040-byte scratch: the kernel reads the first 4 bytes, so the new buffer size shows the call arrived
    for n, size in ((1036, 8192), (1040, 9000), (1041, 10000), (2000, 12000)):
        w("set RCVBUF with %d bytes" % n, lambda: (o.setsockopt(SOL, _socket.SO_RCVBUF, struct.pack("i", size) + bytes(n - 4)), o.getsockopt(SOL, _socket.SO_RCVBUF)))
    w("set kw", lambda: o.setsockopt(level=SOL, option=2, value=1)); w("set kw 3", lambda: o.setsockopt(SOL, RE, value=1))
    w("set kw 4", lambda: o.setsockopt(SOL, RE, None, optlen=1))
    w("set opt -1", o.setsockopt, SOL, -1, 1); w("set 1 level float", o.setsockopt, 1.0, RE, 1); w("set opt str", o.setsockopt, SOL, "a", 1)
    # values read back
    w("TCP_NODELAY", lambda: (o.setsockopt(_socket.IPPROTO_TCP, _socket.TCP_NODELAY, 1), o.getsockopt(_socket.IPPROTO_TCP, _socket.TCP_NODELAY)))
    w("RCVBUF", lambda: (o.setsockopt(SOL, _socket.SO_RCVBUF, 32768), o.getsockopt(SOL, _socket.SO_RCVBUF)))
    w("SNDBUF", lambda: (o.setsockopt(SOL, _socket.SO_SNDBUF, 4096), o.getsockopt(SOL, _socket.SO_SNDBUF)))
    w("RCVTIMEO buf", lambda: (o.setsockopt(SOL, _socket.SO_RCVTIMEO, struct.pack("ll", 1, 500000)), struct.unpack("ll", o.getsockopt(SOL, _socket.SO_RCVTIMEO, 16))))
    w("REUSEPORT", lambda: (o.setsockopt(SOL, _socket.SO_REUSEPORT, 1), o.getsockopt(SOL, _socket.SO_REUSEPORT)))
    w("ACCEPTCONN", o.getsockopt, SOL, _socket.SO_ACCEPTCONN)
    w("linger set/get", lambda: (o.setsockopt(SOL, _socket.SO_LINGER, struct.pack("ii", 0, 0)), struct.unpack("ii", o.getsockopt(SOL, _socket.SO_LINGER, 8))))
    w("linger 4 bytes", o.setsockopt, SOL, _socket.SO_LINGER, b"\1\0\0\0")
    w("V6ONLY", lambda: (lambda z: (z.getsockopt(_socket.IPPROTO_IPV6, _socket.IPV6_V6ONLY), z.setsockopt(_socket.IPPROTO_IPV6, _socket.IPV6_V6ONLY, 1), z.getsockopt(_socket.IPPROTO_IPV6, _socket.IPV6_V6ONLY)))(mk(_socket.AF_INET6, _socket.SOCK_STREAM)))
    w("UDP BROADCAST", lambda: (lambda u: (u.getsockopt(SOL, _socket.SO_BROADCAST), u.setsockopt(SOL, _socket.SO_BROADCAST, 1), u.getsockopt(SOL, _socket.SO_BROADCAST), u.getsockopt(SOL, TYPE), u.getsockopt(SOL, _socket.SO_PROTOCOL)))(mk(_socket.AF_INET, _socket.SOCK_DGRAM)))
    # socketpair ends (AF_UNIX): peer credentials (own ids), pid never printed
    w("PEERCRED", lambda: (lambda t: (t[0] == os.getpid(), t[1] == os.getuid(), t[2] == os.getgid()))(struct.unpack("3i", pa.getsockopt(SOL, _socket.SO_PEERCRED, 12))))
    w("PEERCRED lens", lambda: (len(pa.getsockopt(SOL, _socket.SO_PEERCRED, 4)), len(pa.getsockopt(SOL, _socket.SO_PEERCRED, 12)), len(pa.getsockopt(SOL, _socket.SO_PEERCRED, 1024))))
    w("pair TYPE DOMAIN", lambda: (pa.getsockopt(SOL, TYPE), pa.getsockopt(SOL, _socket.SO_DOMAIN)))
    w("pair SNDTIMEO", lambda: (pa.setsockopt(SOL, _socket.SO_SNDTIMEO, struct.pack("ll", 2, 0)), struct.unpack("ll", pa.getsockopt(SOL, _socket.SO_SNDTIMEO, 16))))
    w("pair PEEK_OFF int", pa.getsockopt, SOL, 42); w("pair PEEK_OFF buf", pa.getsockopt, SOL, 42, 4)   # -1 (negative ints are signed)
    w("pair PASSCRED",lambda: (pa.setsockopt(SOL, _socket.SO_PASSCRED, 1), pa.getsockopt(SOL, _socket.SO_PASSCRED)))
    w("pair TCP_NODELAY", pa.getsockopt, *NG)
    # a timeout socket and a socket that is not the object's own mode
    w("timeout socket", lambda: (lambda t: (t.settimeout(1.0), t.getsockopt(SOL, TYPE), t.gettimeout()))(mk()))
    # closed sockets, objects without __init__, wrong self
    c = mk(); c.close()
    w("closed get", c.getsockopt, SOL, RE); w("closed get 4", c.getsockopt, SOL, RE, 4); w("closed set", c.setsockopt, SOL, RE, 1)
    w("closed bad buflen", c.getsockopt, SOL, RE, 2000); w("closed bad arg", c.getsockopt, "a", RE); w("closed set bad val", c.setsockopt, SOL, RE, "x")
    w("no init get", lambda: S.__new__(S).getsockopt(SOL, RE)); w("no init set", lambda: S.__new__(S).setsockopt(SOL, RE, 1))
    # wrong self: only the type is compared (the text is the socket object's, PosixSocketModule.sock)
    for f, a in ((S.getsockopt, (3, SOL, RE)), (S.setsockopt, ("x", SOL, RE, 1))):
        try: f(*a)
        except Exception as e: print("wrong self", type(e).__name__)
    # the Python subclass of socket.py
    import socket
    sp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); ALL.append(sp)
    w("socket.socket", lambda: (sp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1), sp.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR), sp.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE)))
    # AF_VSOCK: the option is one uint64_t (a fresh socket only: no bind, connect or traffic)
    try:
        vs = mk(_socket.AF_VSOCK, _socket.SOCK_STREAM)
    except (OSError, AttributeError) as e:
        print("vsock unavailable")
    else:
        VL, VO = _socket.AF_VSOCK, _socket.SO_VM_SOCKETS_BUFFER_SIZE
        for n in (0, -1, 1, 4, 1025, True): w("vsock get buflen %r" % (n,), vs.getsockopt, VL, VO, n)
        w("vsock get", vs.getsockopt, VL, VO); w("vsock get bad opt", vs.getsockopt, VL, 9999); w("vsock get 1 arg", vs.getsockopt, VL)
        w("vsock set 4096", lambda: (vs.setsockopt(VL, VO, 4096), vs.getsockopt(VL, VO)))
        w("vsock set 2**40", lambda: (vs.setsockopt(VL, VO, 2**40), vs.getsockopt(VL, VO)))
        for v in (2**64 - 1, 2**64, 2**65, -1, -2**63, -2**64, True): w("vsock set %r" % (v,), vs.setsockopt, VL, VO, v)
        for v in (None, 1.5, "x", b"12345678", Idx()): w("vsock set a %s" % type(v).__name__, vs.setsockopt, VL, VO, v)
        w("vsock set 2 args", vs.setsockopt, VL, VO); w("vsock set 4 args", vs.setsockopt, VL, VO, 1, 4)
        w("vsock set 4 args None", vs.setsockopt, VL, VO, None, 0); w("vsock set 5 args", vs.setsockopt, VL, VO, 1, 4, 5)
        w("vsock set bad opt", vs.setsockopt, VL, 9999, 1); w("vsock set level str", vs.setsockopt, "a", VO, 1)
        w("vsock set other level", lambda: (vs.setsockopt(SOL, RE, 1), vs.getsockopt(SOL, RE)))
finally:
    for s in ALL: s.close()
'''


def test_section_g_and_probes_match_cpython(jvm_kit, tmp_path, monkeypatch):
    """Every line of the option script (results, exception types and texts, warnings) equals CPython's, on this lane."""
    _compare(jvm_kit, tmp_path, monkeypatch, OPTIONS)


def test_script_is_loopback_free():
    """Safety (n3_plan 2.3): the script opens sockets and calls their option methods, nothing else."""
    for banned in (".bind(", ".connect(", ".listen(", ".sendto(", ".accept(", "getaddrinfo", "gethostby", "create_connection"):
        assert banned not in OPTIONS and banned not in SIZES and banned not in THREADS, banned


# Sizes: the bytes returned are exactly those the kernel reported, never more (the buffer is larger and holds stale bytes).
SIZES = r'''
import os, signal, struct, _socket
if os.getuid() == 0: raise SystemExit("do not run as root")
signal.alarm(120)
SOL = _socket.SOL_SOCKET
a, b = _socket.socketpair()
try:
    # a 1024-byte linger read returns 8 bytes, a type read 4, peercred 12, whatever the scratch held before
    a.setsockopt(SOL, _socket.SO_LINGER, struct.pack("ii", 1, 7))
    for opt, n, want in ((_socket.SO_LINGER, 1024, 8), (_socket.SO_TYPE, 1024, 4), (_socket.SO_PEERCRED, 1024, 12),
                         (_socket.SO_LINGER, 8, 8), (_socket.SO_LINGER, 4, 4), (_socket.SO_LINGER, 1, 1), (_socket.SO_TYPE, 1, 1)):
        a.setsockopt(SOL, _socket.SO_SNDBUF, 1 << 14)           # ordinary traffic through the same scratch
        r = a.getsockopt(SOL, opt, n)
        print(opt, n, len(r), len(r) == want, type(r).__name__)
    print(a.getsockopt(SOL, _socket.SO_LINGER, 8) == struct.pack("ii", 1, 7), a.getsockopt(SOL, _socket.SO_LINGER, 4) == struct.pack("i", 1))
    print(a.getsockopt(SOL, _socket.SO_TYPE), a.getsockopt(SOL, _socket.SO_TYPE, 0), a.getsockopt(SOL, _socket.SO_TYPE, 1) == b"\x01")
    for n in (-1, 1025, 2**31 - 1):
        try: a.getsockopt(SOL, _socket.SO_TYPE, n)
        except OSError as e: print(n, e.args)
    # values around and beyond the 1040-byte scratch are sent with their own length: the kernel takes the first 8 bytes
    # (a struct linger) when optlen >= 8 and refuses a shorter one, so the value read back shows what arrived
    for n in (7, 8, 9, 1040, 1041, 4096):
        payload = (struct.pack("ii", 1, n) + bytes(max(0, n - 8)))[:n]
        try: a.setsockopt(SOL, _socket.SO_LINGER, payload); print("set", n, "ok", struct.unpack("ii", a.getsockopt(SOL, _socket.SO_LINGER, 8)))
        except OSError as e: print("set", n, e.errno)
finally:
    a.close(); b.close()
'''


def test_buflen_sizes(jvm_kit, tmp_path, monkeypatch):
    """buflen 1, 4, 8 and 1024 give the kernel's length; out-of-range values raise; long set values reach the kernel."""
    _compare(jvm_kit, tmp_path, monkeypatch, SIZES)
    (tmp_path / "x").mkdir()
    proc = _run(jvm_kit, tmp_path / "x" / "main.py", SIZES)
    assert proc.returncode == 0, proc.stderr
    lines = proc.stdout.splitlines()
    assert any(l.endswith("1024 8 True bytes") for l in lines), proc.stdout
    assert not any("False" in l for l in lines), proc.stdout
    assert "set 4096 ok (1, 4096)" in lines and "set 1041 ok (1, 1041)" in lines, proc.stdout


THREADS = r'''
import os, signal, struct, threading, _socket
if os.getuid() == 0: raise SystemExit("do not run as root")
signal.alarm(120)
SOL = _socket.SOL_SOCKET
bad = []
def work(i):
    s = _socket.socket(); p = _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM)
    try:
        for k in range(300):
            s.setsockopt(SOL, _socket.SO_LINGER, struct.pack("ii", 1, i * 1000 + k))
            if struct.unpack("ii", s.getsockopt(SOL, _socket.SO_LINGER, 8)) != (1, i * 1000 + k): bad.append("linger")
            p.setsockopt(SOL, _socket.SO_BROADCAST, k & 1)
            if p.getsockopt(SOL, _socket.SO_BROADCAST) != (k & 1): bad.append("broadcast")
            if s.getsockopt(SOL, _socket.SO_TYPE) != 1 or p.getsockopt(SOL, _socket.SO_TYPE, 4) != b"\x02\0\0\0": bad.append("type")
    finally:
        s.close(); p.close()
ts = [threading.Thread(target=work, args=(i,)) for i in range(8)]
for t in ts: t.start()
for t in ts: t.join(60)
print("alive", sum(t.is_alive() for t in ts), "bad", sorted(set(bad)))
'''


def test_threads(jvm_kit, tmp_path):
    """8 threads x 300 rounds on their own sockets: the per-thread option buffers never mix values up."""
    proc = _run(jvm_kit, tmp_path / "main.py", THREADS)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "alive 0 bad []\n", (proc.stdout, proc.stderr)
