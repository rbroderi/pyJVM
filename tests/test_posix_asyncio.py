# SPDX-License-Identifier: GPL-3.0-or-later
"""asyncio on the POSIX selector event loop over kernel sockets (N3 ticket 10): Ctrl-C ends ``asyncio.run`` promptly,
``loop.add_signal_handler`` delivers through the wakeup socketpair, many echo connections leave no descriptor behind, a
refused connection is ``ConnectionRefusedError``, ``loop.sock_sendfile``/``loop.sendfile`` deliver a 1 MiB file (the
``send`` fallback where ``os.sendfile`` is absent), an ``EpollSelector`` holds 500 socketpair ends, and ``asyncio.run``
works twice in a row and in a non-main thread; and the hash rule asyncio's signal table needs (an IntEnum member hashes
as its int: the builtin base comes before Enum in C3 order). Each test runs a script under pyJVM and under the reference CPython of the
lane; the outputs must be equal and match fixed expectations.

SAFETY (n3_plan 2.3): loopback (127.0.0.1) and socketpairs only; port 0 only (the refused check connects to a port the
script bound and closed a moment earlier); no name is resolved; the only signals are SIGINT and SIGTERM sent with
``os.kill(os.getpid(), ...)`` after the script's handler is installed (asyncio.run's SIGINT handler, the loop's SIGTERM
handler); every await that waits for a peer, a thread or a signal is inside ``asyncio.wait_for``, every run inside
``asyncio.wait_for(main(), <= 60)``; threads are joined with a timeout; every socket and the temporary directory are
closed or removed; every subprocess has a timeout. Signals: the SIGINT and SIGTERM to the own pid in (a) and (b) follow
ticket 10, which names them, and override the SIGUSR1/SIGALRM list of plan item D2 for this file."""
from __future__ import annotations

import os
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

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the POSIX selector loop is Linux-only")


@pytest.fixture(scope="module")
def jvm_kit():
    with tempfile.TemporaryDirectory(prefix="pyjvm-posix-asyncio-") as td:
        runtime = Path(td) / "runtime"
        build_runtime(runtime)
        yield runtime, build_selfhosted(Path(td) / "selfhosted")


def _run_pyjvm(kit, main: Path) -> subprocess.CompletedProcess[str]:
    """Compile ``main`` and run it under pyJVM (the pattern of test_posix_socket_io), with a timeout."""
    runtime, selfhosted = kit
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
                          timeout=600, stdin=subprocess.DEVNULL, start_new_session=True)


def _same_as_cpython(kit, tmp_path: Path, script: str) -> str:
    """Run ``script`` under the reference CPython and under pyJVM; both must exit 0 with equal output."""
    main = tmp_path / "main.py"
    main.write_text(script, encoding="utf-8")
    ref = subprocess.run([sys.executable, str(main)], capture_output=True, encoding="utf-8", timeout=180,
                         stdin=subprocess.DEVNULL, cwd=tmp_path, start_new_session=True)
    assert ref.returncode == 0, ref.stderr
    proc = _run_pyjvm(kit, main)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == ref.stdout
    return ref.stdout


# The runtime fix of ticket 10 (PyRuntime.hash): an instance of a class with a builtin base hashes with the builtin's
# __hash__ when C3 puts the builtin before the class that defines __hash__ (IntEnum(int, ReprEnum): int.__hash__, not
# Enum.__hash__). asyncio's add_signal_handler depends on it: it looks up the signal number (an int read from the wakeup
# socket) in a dict keyed by signal.Signals members. Pure Python, no I/O.
HASH = '''
import enum, signal
class E:
    def __hash__(self): return 7
class B(int, E): pass
class EFirst(E, int): pass
class Own(int):
    def __hash__(self): return 99
class OwnB(B):
    def __hash__(self): return 98
class Mixin(object): pass
class Z(Mixin, Own): pass
class Color(enum.IntEnum):
    RED = 1
class Perm(enum.IntFlag):
    R = 4
class Name(enum.StrEnum):
    A = "a"
class Plain(enum.Enum):
    A = 1
class FS(frozenset, E): pass
class S(str, E): pass
class By(bytes, E): pass
print("B", hash(B(3)), {3: "x"}.get(B(3)), {B(3): "y"}.get(3))
print("E first", hash(EFirst(3)), "own", hash(Own(3)), hash(OwnB(3)), hash(Z(3)))
print("IntEnum", hash(Color.RED) == hash(1), {1: "one"}.get(Color.RED), {Color.RED: "r"}.get(1))
print("IntFlag", hash(Perm.R) == hash(4), {4: "four"}.get(Perm.R), {Perm.R: "r"}.get(4))
print("StrEnum", hash(Name.A) == hash("a"), {"a": 1}.get(Name.A), {Name.A: 2}.get("a"))
print("Enum", hash(Plain.A) == hash("A"))
print("frozenset", hash(FS({1, 2})) == hash(frozenset({1, 2})), {frozenset({1, 2}): 1}.get(FS({1, 2})))
print("str", hash(S("q")) == hash("q"), {"q": 1}.get(S("q")), "bytes", hash(By(b"q")) == hash(b"q"))
print("Signals", hash(signal.SIGUSR1) == hash(10), {signal.SIGUSR1: "h"}.get(10), 10 in {signal.SIGUSR1: "h"})
def h(make):
    try:
        return hash(make())
    except TypeError:
        return "TypeError"
class A(int): pass
class B2(int):
    def __hash__(self): return 42
class D(A, B2): pass                 # C3: D, A, B2, int -> B2.__hash__
class B3(int, E): pass
class D2(A, B3): pass                # C3: D2, A, B3, int, E -> int
class Bi(int, E): pass
class C(Bi): pass
class N:
    __hash__ = None
class Nn(int, N): pass
class NFirst(N, int): pass
class NoneSub(int):
    __hash__ = None
class Eq(int):
    def __eq__(self, o): return False
class EqE(int, E):
    def __eq__(self, o): return False
class L1(list, E): pass
class L2(E, list): pass
print("multi", h(lambda: D(3)), h(lambda: D2(3)), h(lambda: C(3)), h(lambda: Nn(3)), h(lambda: NFirst(3)))
print("unhashable", h(lambda: NoneSub(3)), h(lambda: Eq(3)), h(lambda: EqE(3)), h(lambda: L1()), h(lambda: L2()))
'''


def test_hash_follows_builtin_base_in_c3_order(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, HASH)
    assert out == ("B 3 x y\nE first 7 own 99 98 99\nIntEnum True one r\nIntFlag True four r\nStrEnum True 1 2\n"
                   "Enum True\nfrozenset True 1\nstr True 1 bytes True\nSignals True h True\n"
                   "multi 42 3 3 3 TypeError\nunhashable TypeError TypeError TypeError TypeError 7\n")


# (a) Ctrl-C: SIGINT to the own pid 0.3 s into a 30 s sleep (sent from a timer thread started inside the coroutine, so
# asyncio.run's SIGINT handler is installed first) ends asyncio.run with KeyboardInterrupt within 2 s.
# (b) loop.add_signal_handler(SIGTERM): a SIGTERM to the own pid sent from the loop thread, and one sent from another
# thread while the loop waits in epoll (woken through the wakeup socketpair), both run the callback; removing the last
# handler restores SIG_DFL and the wakeup fd.
SIGNALS = '''
import asyncio, os, signal, threading, time
if signal.getsignal(signal.SIGINT) is signal.SIG_IGN:   # inherited from a background runner: give it Python's handler
    signal.signal(signal.SIGINT, signal.default_int_handler)
sent = []
timers = []
async def sleeper():
    def kick():
        sent.append(time.monotonic()); os.kill(os.getpid(), signal.SIGINT)
    t = threading.Timer(0.3, kick); timers.append(t); t.start()
    await asyncio.sleep(30)
try:
    asyncio.run(sleeper())
    print("no KeyboardInterrupt")
except KeyboardInterrupt:
    print("KeyboardInterrupt", bool(sent) and time.monotonic() - sent[0] < 2)
async def terms():
    loop = asyncio.get_running_loop()
    got = []
    ev = asyncio.Event()
    def on_term():
        got.append(time.monotonic()); ev.set()
    loop.add_signal_handler(signal.SIGTERM, on_term)
    os.kill(os.getpid(), signal.SIGTERM)
    await asyncio.wait_for(ev.wait(), 10)
    print("SIGTERM from the loop", len(got))
    ev.clear()
    t = threading.Timer(0.2, lambda: (sent.append(time.monotonic()), os.kill(os.getpid(), signal.SIGTERM)))
    timers.append(t); t.start()
    await asyncio.wait_for(ev.wait(), 10)
    print("SIGTERM from a thread", len(got), got[-1] - sent[-1] < 2)
    print("removed", loop.remove_signal_handler(signal.SIGTERM), signal.getsignal(signal.SIGTERM) == signal.SIG_DFL,
          signal.set_wakeup_fd(-1))
asyncio.run(asyncio.wait_for(terms(), 60))
for t in timers: t.join(10)
'''


def test_ctrl_c_and_signal_handlers(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, SIGNALS)
    assert out == ("KeyboardInterrupt True\nSIGTERM from the loop 1\nSIGTERM from a thread 2 True\n"
                   "removed True True -1\n")


# (c) 200 sequential and 50 concurrent echo connections through asyncio streams: all answered, descriptor count back to
# where it was; (e) asyncio.open_connection to a port the script bound and closed -> ConnectionRefusedError.
ECHO = '''
import asyncio, os, socket
T = 10
def nfds(): return len(os.listdir("/proc/self/fd"))
async def handle(r, w):
    try:
        while True:
            line = await asyncio.wait_for(r.readline(), T)
            if not line: break
            w.write(line.upper()); await asyncio.wait_for(w.drain(), T)
    finally:
        w.close(); await asyncio.wait_for(w.wait_closed(), T)
async def client(port, i):
    r, w = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), T)
    try:
        w.write(b"msg %d\\n" % i); await asyncio.wait_for(w.drain(), T)
        return await asyncio.wait_for(r.readline(), T)
    finally:
        w.close(); await asyncio.wait_for(w.wait_closed(), T)
async def main():
    n0 = nfds()
    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    async with server:
        seq = [await client(port, i) for i in range(200)]
        print("sequential", seq == [b"MSG %d\\n" % i for i in range(200)])
        conc = await asyncio.wait_for(asyncio.gather(*(client(port, i) for i in range(50))), 60)
        print("concurrent", conc == [b"MSG %d\\n" % i for i in range(50)])
    print("fds after server", nfds() - n0)
    s = socket.socket(); s.bind(("127.0.0.1", 0)); closed = s.getsockname()[1]; s.close()
    try:
        await asyncio.wait_for(asyncio.open_connection("127.0.0.1", closed), T)
        print("refused: connected")
    except ConnectionRefusedError as e:
        print("refused", type(e).__name__, e.errno)
    print("fds at end", nfds() - n0)
asyncio.run(asyncio.wait_for(main(), 60))
'''


def test_echo_connections_and_refused(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, ECHO)
    assert out == ("sequential True\nconcurrent True\nfds after server 0\nrefused ConnectionRefusedError 111\n"
                   "fds at end 0\n")


# (d) loop.sock_sendfile (whole file, then an offset and count) and loop.sendfile on a stream transport, 1 MiB over
# loopback; without os.sendfile both take asyncio's send fallback. The file position follows what was sent.
SENDFILE = '''
import asyncio, os, shutil, socket, tempfile
T = 30
N = 1 << 20
d = tempfile.mkdtemp(prefix="pyjvm-t10-")
path = os.path.join(d, "f")
data = bytes(range(256)) * (N // 256)
with open(path, "wb") as f: f.write(data)
async def main():
    loop = asyncio.get_running_loop()
    srv = socket.create_server(("127.0.0.1", 0)); srv.setblocking(False)
    c = socket.socket(); c.setblocking(False)
    acc = asyncio.ensure_future(loop.sock_accept(srv))
    await asyncio.wait_for(loop.sock_connect(c, srv.getsockname()), T)
    conn, _ = await asyncio.wait_for(acc, T)
    async def take(n):
        buf = bytearray()
        while len(buf) < n:
            chunk = await asyncio.wait_for(loop.sock_recv(conn, 1 << 16), T)
            if not chunk: break
            buf += chunk
        return bytes(buf)
    try:
        with open(path, "rb") as f:
            sent, got = await asyncio.wait_for(asyncio.gather(loop.sock_sendfile(c, f), take(N)), T)
            print("sock_sendfile", sent, got == data, f.tell())
        with open(path, "rb") as f:
            sent, got = await asyncio.wait_for(asyncio.gather(loop.sock_sendfile(c, f, 1000, 5000), take(5000)), T)
            print("sock_sendfile offset", sent, got == data[1000:6000], f.tell())
    finally:
        for x in (c, conn, srv): x.close()
    received = loop.create_future()
    async def handle(r, w):
        try:
            received.set_result(await asyncio.wait_for(r.readexactly(N), T))
        finally:
            w.close(); await asyncio.wait_for(w.wait_closed(), T)
    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    async with server:
        r, w = await asyncio.wait_for(asyncio.open_connection(*server.sockets[0].getsockname()), T)
        try:
            with open(path, "rb") as f:
                sent = await asyncio.wait_for(loop.sendfile(w.transport, f), T)
                print("loop.sendfile", sent, await asyncio.wait_for(received, T) == data, f.tell())
        finally:
            w.close(); await asyncio.wait_for(w.wait_closed(), T)
try:
    asyncio.run(asyncio.wait_for(main(), 60))
finally:
    shutil.rmtree(d, ignore_errors=True)
'''


def test_sendfile(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, SENDFILE)
    assert out == ("sock_sendfile 1048576 True 1048576\nsock_sendfile offset 5000 True 6000\n"
                   "loop.sendfile 1048576 True 1048576\n")


# (f) an EpollSelector with 500 registered socketpair ends: idle, then exactly the ends with data are readable, then all
# 500 writable after modify; descriptor count back afterwards. (g) asyncio.run twice in a row, and in a non-main thread
# (its loop does socket I/O and is woken by call_soon_threadsafe from the main thread).
EPOLL_RUNS = '''
import asyncio, os, selectors, socket, threading, time
def nfds(): return len(os.listdir("/proc/self/fd"))
n0 = nfds()
pairs = [socket.socketpair() for _ in range(250)]
sel = selectors.EpollSelector()
try:
    for i, (a, b) in enumerate(pairs):
        a.setblocking(False); b.setblocking(False)
        sel.register(a, selectors.EVENT_READ, ("a", i)); sel.register(b, selectors.EVENT_READ, ("b", i))
    print("registered", len(sel.get_map()), sel.select(0))
    want = [("a", i) for i in range(0, 250, 7)]
    for i in range(0, 250, 7): pairs[i][1].send(b"x")
    got = set(); deadline = time.monotonic() + 10
    while len(got) < len(want) and time.monotonic() < deadline:
        got |= {k.data for k, ev in sel.select(1)}
    print("readable", sorted(got) == want)
    for i in range(0, 250, 7): pairs[i][0].recv(10)
    for a, b in pairs:
        sel.modify(a, selectors.EVENT_WRITE, "w"); sel.modify(b, selectors.EVENT_WRITE, "w")
    ready = sel.select(5)
    print("writable", len(ready), {ev for k, ev in ready} == {selectors.EVENT_WRITE})
    for a, b in pairs:
        sel.unregister(a); sel.unregister(b)
    print("empty", len(sel.get_map()))
finally:
    sel.close()
    for a, b in pairs: a.close(); b.close()
print("fds", nfds() - n0)
async def work(tag):
    loop = asyncio.get_running_loop()
    doubled = await asyncio.wait_for(loop.run_in_executor(None, lambda: tag * 2), 10)
    a, b = socket.socketpair(); a.setblocking(False); b.setblocking(False)
    try:
        await asyncio.wait_for(loop.sock_sendall(a, tag.encode()), 10)
        echoed = await asyncio.wait_for(loop.sock_recv(b, 10), 10)
    finally:
        a.close(); b.close()
    return type(loop).__name__, doubled, echoed
loops = []
async def grab(tag):
    loops.append(asyncio.get_running_loop())
    return await work(tag)
print(asyncio.run(asyncio.wait_for(grab("x"), 30)))
print(asyncio.run(asyncio.wait_for(grab("y"), 30)), loops[0] is not loops[1], loops[0].is_closed())
res = []; holder = []; ready = threading.Event()
async def in_thread():
    loop = asyncio.get_running_loop()
    fut = loop.create_future(); holder.append((loop, fut)); ready.set()
    woken = await asyncio.wait_for(fut, 10)
    return woken, await work("t")
def thread_main():
    try:
        res.append(asyncio.run(asyncio.wait_for(in_thread(), 30)))
    except BaseException as e:
        res.append(repr(e))
th = threading.Thread(target=thread_main); th.start()
if ready.wait(10):
    loop, fut = holder[0]; time.sleep(0.1); loop.call_soon_threadsafe(fut.set_result, "woken")
th.join(60)
print("thread", res, th.is_alive())
'''


def test_epoll_500_and_repeated_runs(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, EPOLL_RUNS)
    assert out == ("registered 500 []\nreadable True\nwritable 500 True\nempty 0\nfds 0\n"
                   "('_UnixSelectorEventLoop', 'xx', b'x')\n"
                   "('_UnixSelectorEventLoop', 'yy', b'y') True True\n"
                   "thread [('woken', ('_UnixSelectorEventLoop', 'tt', b't'))] False\n")
