# SPDX-License-Identifier: GPL-3.0-or-later
"""sendmsg, recvmsg, recvmsg_into and ancillary data of the POSIX socket (N3 ticket 9): descriptors passed through
SCM_RIGHTS (1, 2 and 100 at a time) arrive adopted, so ``os.closerange`` closes them, and inheritable as in CPython; a
control buffer with room for one of two descriptors gives MSG_CTRUNC and leaks nothing; recvmsg_into fills three buffers in
order from a short message; 2000 descriptor-passing rounds keep the descriptor count and RSS steady; SO_PASSCRED gives the
process's own pid, uid and gid in SCM_CREDENTIALS. Review additions: MSG_TRUNC on a datagram for recv, recvfrom,
recv_into, recvfrom_into and recvmsg_into (lengths and types as CPython; recvmsg's 3.15 ValueError closes the received
descriptor); two windows of 50 000 recvmsg rounds after a warm-up (native memory steady); the lenient control walk (the
one pinned deviation). Each test runs a script under pyJVM and under the reference CPython of
the lane; the outputs must be equal (except a line a test names as pyJVM-only), and the key lines are also checked against
fixed expectations.

SAFETY (n3_plan 2.3): socketpair only; no address, no name resolved; a 10 s timeout on every socket; every socket closed;
the only descriptors passed or closed are the script's own pipes and the copies it received of them; no script runs as
root; every subprocess has a timeout and its own session."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import build_selfhosted

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the POSIX socket is Linux-only")


@pytest.fixture(scope="module")
def jvm_kit():
    with tempfile.TemporaryDirectory(prefix="pyjvm-posix-socket-msg-") as td:
        runtime = Path(td) / "runtime"
        build_runtime(runtime)
        yield runtime, build_selfhosted(Path(td) / "selfhosted")


def _run_pyjvm(kit, main: Path, jvm_opts: tuple[str, ...] = ()) -> subprocess.CompletedProcess[str]:
    """Compile ``main`` and run it under pyJVM (the pattern of test_posix_socket_io), with a timeout."""
    runtime, selfhosted = kit
    out = main.parent / "out"
    compile_file(main, out, "ConformanceMain")
    shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
    full = os.environ.copy()
    full["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    full["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    full.setdefault("PYTHONIOENCODING", "utf-8")
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Xmx256m", *jvm_opts, "-Dstdout.encoding=UTF-8",
           "-Dstderr.encoding=UTF-8", "-cp", str(out) + os.pathsep + str(selfhosted), "ConformanceMain"]
    return subprocess.run(cmd, cwd=main.parent, capture_output=True, encoding="utf-8", errors="replace", env=full,
                          timeout=600, stdin=subprocess.DEVNULL, start_new_session=True)


def _both(kit, tmp_path: Path, script: str) -> tuple[str, str]:
    """Run ``script`` under the reference CPython and under pyJVM; both must exit 0. Returns (CPython, pyJVM) output."""
    main = tmp_path / "main.py"
    main.write_text(PRELUDE + script, encoding="utf-8")
    ref = subprocess.run([sys.executable, str(main)], capture_output=True, encoding="utf-8", timeout=120,
                         stdin=subprocess.DEVNULL, cwd=tmp_path, start_new_session=True)
    assert ref.returncode == 0, ref.stderr
    proc = _run_pyjvm(kit, main)
    assert proc.returncode == 0, proc.stderr
    return ref.stdout, proc.stdout


def _same_as_cpython(kit, tmp_path: Path, script: str) -> str:
    ref, jvm = _both(kit, tmp_path, script)
    assert jvm == ref
    return ref


# Shared by every script: the socketpair (10 s timeouts), pipes the script owns, an SCM_RIGHTS item, and the descriptors
# found in received ancillary data.
PRELUDE = '''
import array, gc, os, socket, struct
if os.getuid() == 0: raise SystemExit("do not run as root")
def nfds(): return len(os.listdir("/proc/self/fd"))
def pair():
    a, b = socket.socketpair()
    a.settimeout(10); b.settimeout(10)
    return a, b
def pipes(n):
    fds = []
    for i in range(n): fds.extend(os.pipe())
    return fds
def rights(fds): return [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", fds))]
def got(anc):
    out = []
    for lv, ty, cd in anc:
        if lv == socket.SOL_SOCKET and ty == socket.SCM_RIGHTS:
            out.extend(struct.unpack("%di" % (len(cd) // 4), cd[:len(cd) - len(cd) % 4]))
    return out
def closed(fd):
    try:
        os.fstat(fd)
        return False
    except OSError as e:
        return e.errno == 9
'''

# (a) send_fds / recv_fds with 1, 2 and 100 descriptors; each received copy is a new number for the same pipe end.
FDS = '''
a, b = pair()
n0 = nfds()
for n in (1, 2, 100):
    own = pipes((n + 1) // 2)
    mine = own[:n]
    print(n, socket.send_fds(a, [b"m"], mine))
    msg, fds, flags, addr = socket.recv_fds(b, 10, n)
    same = len(fds) == n and all(os.fstat(x).st_ino == os.fstat(y).st_ino for x, y in zip(mine, fds))
    print(n, msg, len(fds), flags, addr, len(set(fds) & set(own)), same)
    for f in fds + own: os.close(f)
print("left", nfds() - n0)
a.close(); b.close()
'''


def test_send_and_receive_1_2_100_descriptors(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, FDS)
    assert out == ("1 1\n1 b'm' 1 0 None 0 True\n2 1\n2 b'm' 2 0 None 0 True\n100 1\n100 b'm' 100 0 None 0 True\n"
                   "left 0\n")


# (b) a received descriptor is adopted (os.closerange, which skips descriptors pyJVM does not own, closes it) through
# recvmsg, recvmsg with MSG_CMSG_CLOEXEC, recvmsg_into and socket.recv_fds; inheritable as CPython has it.
ADOPT = '''
a, b = pair()
r, w = os.pipe()
n0 = nfds()
def check(label, fd, *rest):
    inh = os.get_inheritable(fd)
    os.closerange(fd, fd + 1)
    print(label, *rest, inh, "closerange closed", closed(fd))
a.sendmsg([b"x"], rights([w]))
data, anc, flags, addr = b.recvmsg(10, socket.CMSG_SPACE(4))
check("recvmsg", got(anc)[0], data, flags)
a.sendmsg([b"y"], rights([w]))
data, anc, flags, addr = b.recvmsg(10, socket.CMSG_SPACE(4), socket.MSG_CMSG_CLOEXEC)
check("cloexec", got(anc)[0], data, flags == socket.MSG_CMSG_CLOEXEC)
a.sendmsg([b"z"], rights([w]))
buf = bytearray(4)
n, anc, flags, addr = b.recvmsg_into([buf], socket.CMSG_SPACE(4))
check("recvmsg_into", got(anc)[0], n, bytes(buf[:n]), flags)
socket.send_fds(a, [b"q"], [w])
msg, fds, flags, addr = socket.recv_fds(b, 10, 1)
check("recv_fds", fds[0], msg)
print("left", nfds() - n0)
os.close(r); os.close(w); a.close(); b.close()
'''


def test_received_descriptors_are_adopted(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, ADOPT)
    lines = out.splitlines()
    assert lines[0] == "recvmsg b'x' 0 True closerange closed True"
    assert lines[1] == "cloexec b'y' True False closerange closed True"
    assert lines[2] == "recvmsg_into 1 b'z' 0 True closerange closed True"
    assert lines[3].startswith("recv_fds b'q' ") and lines[3].endswith(" closerange closed True")
    assert lines[4] == "left 0"


# (c) truncated control data: two descriptors with room for one (recvmsg and recvmsg_into), and one descriptor with no room
# at all. MSG_CTRUNC is set; the descriptor that fits arrives (and is closed by the script); the kernel discards the rest,
# so the count goes back to where it was. CPython measured: one descriptor received, none left over, on every lane.
TRUNC = '''
a, b = pair()
r, w = os.pipe()
n0 = nfds()
a.sendmsg([b"t"], rights([r, w]))
data, anc, flags, addr = b.recvmsg(10, socket.CMSG_LEN(4))
fds = got(anc)
print("one of two", data, [(lv, ty, len(cd)) for lv, ty, cd in anc], flags & socket.MSG_CTRUNC != 0, len(fds), nfds() - n0)
for f in fds: os.close(f)
buf = bytearray(3)
a.sendmsg([b"u"], rights([r, w]))
n, anc, flags, addr = b.recvmsg_into([buf], socket.CMSG_LEN(4))
fds = got(anc)
print("into one of two", n, bytes(buf[:n]), len(anc), flags & socket.MSG_CTRUNC != 0, len(fds), nfds() - n0)
for f in fds: os.close(f)
a.sendmsg([b"v"], rights([r]))
data, anc, flags, addr = b.recvmsg(10, 12)
print("no room", data, anc, flags & socket.MSG_CTRUNC != 0, nfds() - n0)
print("left", nfds() - n0)
os.close(r); os.close(w); a.close(); b.close()
'''


def test_truncated_control_data_leaks_nothing(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, TRUNC)
    assert out == ("one of two b't' [(1, 1, 4)] True 1 1\ninto one of two 1 b'u' 1 True 1 1\nno room b'v' [] True 0\n"
                   "left 0\n")


# (d) recvmsg_into with three buffers of different kinds and a message shorter than their total; then a message with a
# descriptor spread over three buffers.
INTO = '''
a, b = pair()
b1, b2, b3 = bytearray(3), bytearray(4), array.array("b", bytes(5))
a.send(b"abcdef")
print(b.recvmsg_into([b1, memoryview(b2), b3]))
print(bytes(b1), bytes(b2), b3.tobytes())
a.send(b"12")
print(b.recvmsg_into([b1, b2, b3], 0, 0))
print(bytes(b1), bytes(b2), b3.tobytes())
r, w = os.pipe()
c1, c2, c3 = bytearray(2), bytearray(2), bytearray(9)
a.sendmsg([b"xyz", b"12"], rights([w]))
n, anc, flags, addr = b.recvmsg_into([c1, c2, c3], socket.CMSG_SPACE(4))
fds = got(anc)
print(n, bytes(c1), bytes(c2), bytes(c3), len(fds), flags, addr)
for f in fds + [r, w]: os.close(f)
a.close(); b.close()
'''


def test_recvmsg_into_three_buffers(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, INTO)
    assert out.splitlines()[:2] == ["(6, [], 0, None)", "b'abc' b'def\\x00' b'\\x00\\x00\\x00\\x00\\x00'"]
    assert out.splitlines()[4] == "5 b'xy' b'z1' b'2\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00' 1 0 None"


# PEP 688: an object whose class defines __buffer__ is a buffer for sendmsg (data and ancillary data, flags 0) and
# recvmsg_into (flags 1, the view must be writable); __release_buffer__ runs after the call with the same view, an error
# from it goes to sys.unraisablehook. Includes CPython's ReentrantMutationTests (__buffer__ clears the list being read).
BUFFER = '''
import sys
log = []
class Buf:
    def __init__(self, view, release=True): self.view, self.release = view, release
    def __buffer__(self, flags):
        log.append(("buffer", flags))
        return self.view
class Rel(Buf):
    def __release_buffer__(self, view):
        log.append(("release", view is self.view))
        if not self.release: raise ValueError("release failed")
def unraisable(u): log.append(("unraisable", u.err_msg, u.exc_type.__name__, str(u.exc_value), u.object))
sys.unraisablehook = unraisable
a, b = pair()
print(a.sendmsg([Rel(memoryview(b"ab")), Buf(memoryview(b"cd")), b"e"]), log); log.clear()
print(b.recv(100))
r, w = os.pipe()
anc = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, Rel(memoryview(struct.pack("i", r))))]
print(a.sendmsg([Rel(memoryview(b"x"), release=False)], anc), log); log.clear()
msg, anc2, flags, addr = b.recvmsg(10, socket.CMSG_SPACE(4))
fds = got(anc2)
print(msg, len(fds), flags)
for f in fds + [r, w]: os.close(f)
buf = bytearray(4)
a.send(b"hello!")
print(b.recvmsg_into([Rel(memoryview(buf)), bytearray(2)]), buf, log); log.clear()
for label, obj in [("readonly", Rel(memoryview(b"abcd"))), ("not a view", Rel(b"abcd")),
                   ("non-contiguous", Rel(memoryview(bytearray(8))[::2]))]:
    try: b.recvmsg_into([obj])
    except TypeError as e: print(label, "TypeError", e, log)
    log.clear()
class Boom:
    def __buffer__(self, flags): raise KeyError("boom")
try: b.recvmsg_into([Boom()])
except TypeError as e: print("recvmsg_into raises", e)
try: a.sendmsg([Boom()])
except KeyError as e: print("sendmsg raises KeyError", e)
try: a.sendmsg([Rel(b"abcd")])
except TypeError as e: print("sendmsg", e, log)
log.clear()
seq = []
class MutBuffer:
    def __buffer__(self, flags):
        seq.clear()
        return memoryview(b"Hello")
seq[:] = [MutBuffer(), b"World", b"Test"]
a.sendmsg(seq)
print(b.recv(1024))
buf1 = bytearray(100)
class MutInto:
    def __buffer__(self, flags):
        seq.clear()
        return memoryview(buf1)
seq[:] = [MutInto(), bytearray(100), bytearray(100)]
a.send(b"Hello World!")
print(b.recvmsg_into(seq)[0], bytes(buf1).rstrip(b"\\x00"))
a.close(); b.close()
'''


def test_buffer_protocol_objects(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, BUFFER).splitlines()
    assert out[0] == "5 [('buffer', 0), ('buffer', 0), ('release', True)]"
    assert out[-2:] == ["b'HelloWorldTest'", "12 b'Hello World!'"]


# (e) 2000 rounds of passing two descriptors, alternating recvmsg with a truncating control buffer and a 512 KiB payload
# buffer (the arena path) and recvmsg_into with room for both and a 2 MiB buffer (the malloc path), after a warm-up of 500.
# The descriptor count must not change; the RSS line is pyJVM-only. A leaked native buffer would add about 2.5 GiB; the
# measured growth is 20-24 MiB on every lane (Java heap, -Xmx256m), so the limit is 256 MiB to leave the heap room to grow.
ROUNDS = '''
a, b = pair()
r, w = os.pipe()
big = bytearray(2 << 20)
def rss_kb():
    for line in open("/proc/self/status"):
        if line.startswith("VmRSS:"): return int(line.split()[1])
def rounds(k):
    for i in range(k):
        a.sendmsg([b"r"], rights([r, w]))
        if i % 2:
            data, anc, flags, addr = b.recvmsg(512 << 10, socket.CMSG_LEN(4))
        else:
            n, anc, flags, addr = b.recvmsg_into([big], socket.CMSG_SPACE(8))
        for f in got(anc): os.close(f)
rounds(500)
gc.collect()
n0 = nfds()
m0 = rss_kb()
rounds(2000)
gc.collect()
print("fds", nfds() - n0)
print("rss_growth_kb", rss_kb() - m0)
os.close(r); os.close(w); a.close(); b.close()
'''


def test_2000_rounds_steady(jvm_kit, tmp_path):
    ref, jvm = _both(jvm_kit, tmp_path, ROUNDS)
    assert ref.splitlines()[0] == jvm.splitlines()[0] == "fds 0"
    m = re.fullmatch(r"rss_growth_kb (-?\d+)", jvm.splitlines()[1])
    assert m, jvm
    print("pyJVM RSS growth over 2000 rounds (kB):", m.group(1))
    assert int(m.group(1)) < 256 * 1024, jvm


# (f) SO_PASSCRED: the kernel attaches SCM_CREDENTIALS with this process's pid, uid and gid; an explicit item with the
# same values is accepted; credentials and SCM_RIGHTS arrive together.
CREDS = '''
a, b = pair()
b.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
own = (os.getpid(), os.getuid(), os.getgid())
def show(label, data, anc, flags):
    creds = [struct.unpack("iII", cd) for lv, ty, cd in anc if lv == socket.SOL_SOCKET and ty == socket.SCM_CREDENTIALS]
    print(label, data, len(anc), creds == [own], flags)
a.sendmsg([b"c"])
data, anc, flags, addr = b.recvmsg(10, socket.CMSG_SPACE(12))
show("kernel", data, anc, flags)
a.sendmsg([b"e"], [(socket.SOL_SOCKET, socket.SCM_CREDENTIALS, struct.pack("iII", *own))])
data, anc, flags, addr = b.recvmsg(10, socket.CMSG_SPACE(12))
show("explicit", data, anc, flags)
r, w = os.pipe()
a.sendmsg([b"f"], rights([w]))
data, anc, flags, addr = b.recvmsg(10, socket.CMSG_SPACE(12) + socket.CMSG_SPACE(4))
fds = got(anc)
show("with rights", data, anc, flags)
print(sorted(ty for lv, ty, cd in anc) == sorted([socket.SCM_RIGHTS, socket.SCM_CREDENTIALS]), len(fds))
for f in fds + [r, w]: os.close(f)
a.close(); b.close()
'''


def test_scm_credentials(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, CREDS)
    assert out == "kernel b'c' 1 True 0\nexplicit b'e' 1 True 0\nwith rights b'f' 2 True 0\nTrue 1\n"



def _pyjvm_only(kit, tmp_path: Path, script: str, jvm_opts: tuple[str, ...] = ()) -> str:
    """Run ``script`` (after the prelude) under pyJVM only; it must exit 0. Returns its output."""
    main = tmp_path / "main.py"
    main.write_text(PRELUDE + script, encoding="utf-8")
    proc = _run_pyjvm(kit, main, jvm_opts)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


# Review 1: MSG_TRUNC on an AF_UNIX datagram pair reports the datagram's full length (6 or 70000) with a smaller buffer.
# recv/recvfrom: 3.15 raises ValueError, 3.13/3.14 return the full length (CPython's tail past bufsize is uninitialised,
# pyJVM's is zeroed: only lengths, types and the bytes actually received are compared). recv_into/recvfrom_into/
# recvmsg_into write min(r, n) bytes and return r. CPython measured in work/n3/measure/t9r.py.
TRUNC_IO = '''
a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
a.settimeout(10); b.settimeout(10)
T = socket.MSG_TRUNC
def shape(r):
    if isinstance(r, bytes): return ("bytes", len(r), r[:2])
    if isinstance(r, tuple): return tuple(shape(x) for x in r)
    return r
def w(label, f, *args):
    try:
        print(label, shape(f(*args)))
    except Exception as e:
        print(label, type(e).__name__, str(e)[:80])
a.send(b"abcdef"); w("recv", b.recv, 2, T)
a.send(b"abcdef"); w("recvfrom", b.recvfrom, 2, T)
a.send(b"x" * 70000); w("recv 2 of 70000", b.recv, 2, T)
a.send(b"x" * 70000); w("recv 2 MiB of 70000", b.recv, 2 << 20, T)
for label, f, nb in (("recv_into", b.recv_into, 2), ("recvfrom_into", b.recvfrom_into, 2), ("recv_into nb0", b.recv_into, 0)):
    buf = bytearray(4)
    a.send(b"abcdef"); w(label, f, buf, nb, T); print(" buf", bytes(buf))
buf = bytearray(4)
a.send(b"abcdef"); w("recvmsg_into", b.recvmsg_into, [buf], 0, T); print(" buf", bytes(buf))
a.close(); b.close()
'''


def test_msg_trunc_on_a_datagram(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, TRUNC_IO)
    lines = out.splitlines()
    if sys.version_info >= (3, 15):
        assert lines[0] == "recv ValueError size larger than allocated size"
    else:
        assert lines[0] == "recv ('bytes', 6, b'ab')"
    assert lines[4:] == ["recv_into 6", " buf b'ab\\x00\\x00'", "recvfrom_into (6, None)", " buf b'ab\\x00\\x00'",
                         "recv_into nb0 6", " buf b'abcd'", "recvmsg_into (6, [], 32, None)", " buf b'abcd'"]


# Review 3: the error path. Six bytes and one descriptor, recvmsg(2, CMSG_SPACE(4), MSG_TRUNC): 3.15 raises ValueError and
# closes the received descriptor (count unchanged); 3.13/3.14 return two bytes and the descriptor.
ERRPATH = '''
a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
a.settimeout(10); b.settimeout(10)
r, w = os.pipe()
n0 = nfds()
a.sendmsg([b"abcdef"], rights([w]))
try:
    data, anc, flags, addr = b.recvmsg(2, socket.CMSG_SPACE(4), socket.MSG_TRUNC)
    fds = got(anc)
    print("returned", data, len(fds), flags, addr, "fd delta", nfds() - n0)
    for f in fds: os.close(f)
except ValueError as e:
    print("ValueError", e, "fd delta", nfds() - n0)
print("left", nfds() - n0)
os.close(r); os.close(w); a.close(); b.close()
'''


def test_recvmsg_error_path_closes_descriptors(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, ERRPATH)
    if sys.version_info >= (3, 15):
        assert out == "ValueError size larger than allocated size fd delta 0\nleft 0\n"
    else:
        assert out == "returned b'ab' 1 32 None fd delta 1\nleft 0\n"


# Review 2: native memory per call (the ticket 7 pattern). 20 000 warm-up rounds of a 1-byte payload with one descriptor
# and CMSG_SPACE(4), alternating recvmsg and recvmsg_into and closing each received descriptor; then two windows of 50 000
# rounds. With a fixed, pre-touched heap the second window must grow RSS by under 4 MiB (measured: 0-512 kB): a 200-byte
# native leak per call added 8.4-9.5 MiB per window (shown once in scratch with an Arena.global() allocation per call).
LEAK = '''
import signal, time
signal.alarm(540)
a, b = pair()
r, w = os.pipe()
SP = socket.CMSG_SPACE(4)
buf = bytearray(1)
def rss_kb():
    for line in open("/proc/self/status"):
        if line.startswith("VmRSS:"): return int(line.split()[1])
def rounds(k):
    for i in range(k):
        a.sendmsg([b"x"], rights([w]))
        if i % 2:
            data, anc, flags, addr = b.recvmsg(1, SP)
        else:
            n, anc, flags, addr = b.recvmsg_into([buf], SP)
        for f in got(anc): os.close(f)
t0 = time.monotonic()
rounds(20000)
gc.collect()
m0 = rss_kb(); n0 = nfds(); t1 = time.monotonic()
rounds(50000)
gc.collect()
m1 = rss_kb(); t2 = time.monotonic()
rounds(50000)
gc.collect()
m2 = rss_kb(); t3 = time.monotonic()
print("growth_kb", m1 - m0, m2 - m1, "fds", nfds() - n0, "secs", round(t1 - t0), round(t2 - t1), round(t3 - t2))
os.close(r); os.close(w); a.close(); b.close()
'''


def test_native_memory_two_windows(jvm_kit, tmp_path):
    out = _pyjvm_only(jvm_kit, tmp_path, LEAK, ("-Xms256m", "-Xmx256m", "-XX:+AlwaysPreTouch"))
    m = re.fullmatch(r"growth_kb (-?\d+) (-?\d+) fds (-?\d+) secs (\d+) (\d+) (\d+)\n", out)
    assert m, out
    print("RSS growth per window of 50000 recvmsg rounds (kB):", m.group(1), m.group(2), "seconds:", m.group(4),
          m.group(5), m.group(6))
    assert m.group(3) == "0", out
    assert int(m.group(2)) < 4 * 1024, out


# Review 5: the one pinned deviation. With SO_PASSCRED and an ancbufsize of 52 the kernel writes the credentials (32
# bytes) and a one-descriptor SCM_RIGHTS item (20 bytes). CPython's CMSG_NXTHDR also wants the item's padded length (24)
# to fit, so it drops the item and the descriptor stays open in the process (measured: t9r.py "walk52"); pyJVM returns
# the item and adopts the descriptor, so the script can close it.
WALK52 = '''
a, b = pair()
b.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
r, w = os.pipe()
n0 = nfds()
a.sendmsg([b"p"], rights([w]))
data, anc, flags, addr = b.recvmsg(10, 52)
fds = got(anc)
print("walk52", data, [(lv, ty, len(cd)) for lv, ty, cd in anc], flags, len(fds), nfds() - n0)
for f in fds: os.close(f)
print("left", nfds() - n0)
os.close(r); os.close(w); a.close(); b.close()
'''


def test_lenient_walk_returns_the_descriptor(jvm_kit, tmp_path):
    ref, jvm = _both(jvm_kit, tmp_path, WALK52)
    assert ref == "walk52 b'p' [(1, 2, 12)] 0 0 1\nleft 1\n"          # CPython: the descriptor leaks
    assert jvm == "walk52 b'p' [(1, 2, 12), (1, 1, 4)] 0 1 1\nleft 0\n"   # pyJVM-only (documented deviation)
