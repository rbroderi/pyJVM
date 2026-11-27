# SPDX-License-Identifier: GPL-3.0-or-later
"""Stream and datagram I/O of the POSIX socket (N3 ticket 6): signal handlers run during a blocking recv, accept and
sendall on the main thread (a raising handler interrupts, a returning one lets the call go on, a timeout socket keeps its
deadline); the same recv in another thread returns the data; nothing leaks over many connect/accept/close rounds; a socket
closed by another thread during a sliced wait fails promptly with EBADF; buffers above the per-thread scratch size take the
malloc path; relative AF_UNIX paths follow the emulated working directory; a connected socket passes to a child through
``pass_fds``. Each test runs a script under pyJVM and under the reference CPython of the lane; the outputs must be equal,
except the lines a test names as pyJVM-only, and the key lines are also checked against fixed expectations.

SAFETY (n3_plan 2.3): loopback (127.0.0.1) and AF_UNIX (socketpair, or paths in a directory the script made with tempfile)
only; port 0 only; no name is resolved; signals are SIGUSR1 (pthread_kill to this process's main thread) and SIGALRM (its
own setitimer), each with a handler installed first; threads are joined with join(10); descriptors closed are the script's
own; every subprocess has a timeout. The blocking sockets of the signal and sendall tests always have a peer thread that
sends or reads within a second; the subprocess timeout bounds the rest."""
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

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the POSIX socket I/O is Linux-only")


@pytest.fixture(scope="module")
def jvm_kit():
    with tempfile.TemporaryDirectory(prefix="pyjvm-posix-socket-io-") as td:
        runtime = Path(td) / "runtime"
        build_runtime(runtime)
        yield runtime, build_selfhosted(Path(td) / "selfhosted")


def _run_pyjvm(kit, main: Path) -> subprocess.CompletedProcess[str]:
    """Compile ``main`` and run it under pyJVM (the pattern of test_posix_socket_core), with a timeout."""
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


def _both(kit, tmp_path: Path, script: str) -> tuple[str, str]:
    """Run ``script`` under the reference CPython and under pyJVM; both must exit 0. Returns (CPython, pyJVM) output."""
    main = tmp_path / "main.py"
    main.write_text(script, encoding="utf-8")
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


# (a) m2 section L on the main thread: a returning SIGUSR1 handler during a blocking recv, a raising handler (the recv is
# interrupted early and the data stays queued), a handler during a timeout recv (the deadline holds); (b) the same
# blocking recv in another thread returns the data; (d) a blocking accept survives a returning handler and accepts.
SIGNALS = '''
import os, signal, threading, time, _socket
MAIN = threading.main_thread().ident
timers = []
def later(delay, fn):
    t = threading.Timer(delay, fn); timers.append(t); t.start()
def kick(): signal.pthread_kill(MAIN, signal.SIGUSR1)
def watchdog(sock):
    # 2.3 B1: a blocking call with no timeout gets a 20 s backstop; shutdown ends it (and the output then differs)
    t = threading.Timer(20, lambda: sock.shutdown(_socket.SHUT_RDWR)); t.daemon = True; t.start(); return t
calls = []
sa, sb = _socket.socketpair(); sa.settimeout(None); sb.settimeout(10)
signal.signal(signal.SIGUSR1, lambda *a: calls.append(time.monotonic()))
later(0.15, kick); later(0.45, lambda: sb.send(b"done"))
wd = watchdog(sa)
try:
    t0 = time.monotonic(); r = sa.recv(10)
finally:
    wd.cancel()
print("blocking recv survives handler", r, len(calls), 0.4 <= time.monotonic() - t0 < 3, bool(calls) and calls[0] - t0 < 0.4)
def boom(*a): raise RuntimeError("from handler")
signal.signal(signal.SIGUSR1, boom); later(0.15, kick); later(0.6, lambda: sb.send(b"late"))
t0 = time.monotonic(); wd = watchdog(sa)
try:
    sa.recv(10); print("recv with raising handler: no exception")
except RuntimeError as e:
    print("recv with raising handler", e, time.monotonic() - t0 < 0.5)
finally:
    wd.cancel()
time.sleep(0.7)
wd = watchdog(sa)
try:
    print("data still there", sa.recv(10))
finally:
    wd.cancel()
sa.settimeout(1.0); signal.signal(signal.SIGUSR1, lambda *a: calls.append(1)); n = len(calls); later(0.2, kick)
t0 = time.monotonic()
try:
    sa.recv(10); print("timeout recv: no exception")
except TimeoutError as e:
    print("timeout recv with handler", e, len(calls) - n, 0.9 <= time.monotonic() - t0 < 3)
sa.settimeout(None); got = []; signal.signal(signal.SIGUSR1, lambda *a: calls.append(time.monotonic()))
th = threading.Thread(target=lambda: got.append(sa.recv(10)), daemon=True); th.start()
later(0.1, kick); later(0.3, lambda: sb.send(b"thread"))
th.join(10)
if th.is_alive():
    sa.shutdown(_socket.SHUT_RDWR); raise SystemExit("helper thread's recv did not return")
print("thread recv", got, th.is_alive())
srv = _socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(); srv.settimeout(None)
cl = _socket.socket(); cl.settimeout(10); n = len(calls)
later(0.15, kick); later(0.4, lambda: cl.connect(srv.getsockname()))
wd = watchdog(srv)
try:
    t0 = time.monotonic(); fd, addr = srv._accept(); dt = time.monotonic() - t0
finally:
    wd.cancel()
time.sleep(0.05)
# only handlers that ran during the accept count: pyJVM runs the handler of the kick sent during th.join above only when
# the main thread next checks (at the start of this accept), CPython during the join
print("accept survives handler", len([c for c in calls[n:] if c > t0 + 0.1]), addr == cl.getsockname(), 0.3 <= dt < 3)
_socket.close(fd)
for t in timers: t.join(10)
signal.signal(signal.SIGUSR1, signal.SIG_DFL)
for s in (sa, sb, srv, cl): s.close()
'''


def test_signals_during_blocking_calls(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, SIGNALS)
    assert out == ("blocking recv survives handler b'done' 1 True True\n"
                   "recv with raising handler from handler True\n"
                   "data still there b'late'\n"
                   "timeout recv with handler timed out 1 True\n"
                   "thread recv [b'thread'] False\n"
                   "accept survives handler 1 True True\n")


# (c) a main-thread sendall of 64 MiB to a peer that starts reading after 0.3 s, while a setitimer(0.1) SIGALRM handler
# counts: the handler ran before the peer started reading, and every byte arrives (blocking and timeout socket).
SENDALL = '''
import signal, threading, time, _socket
N = 64 << 20
data = b"s" * N
signal.signal(signal.SIGALRM, lambda *x: calls.append(time.monotonic()))
for timeout in (None, 10.0):
    calls = []; start = []; got = [0]
    a, b = _socket.socketpair(); a.settimeout(timeout); b.settimeout(10)
    def reader():
        time.sleep(0.3); start.append(time.monotonic())
        while got[0] < N:
            d = b.recv(1 << 20)
            if not d: break
            got[0] += len(d)
    th = threading.Thread(target=reader, daemon=True); th.start()
    signal.setitimer(signal.ITIMER_REAL, 0.1)
    # 2.3 B1: a 20 s backstop for the blocking sendall; shutdown ends it with EPIPE (the output then differs)
    wd = threading.Timer(20, lambda: a.shutdown(_socket.SHUT_RDWR)); wd.daemon = True; wd.start()
    try:
        r = a.sendall(data)
    finally:
        wd.cancel()
        signal.setitimer(signal.ITIMER_REAL, 0)
    th.join(10)
    if th.is_alive():
        b.shutdown(_socket.SHUT_RDWR); raise SystemExit("reader thread did not finish")
    print("sendall", timeout, r, len(calls), bool(calls) and bool(start) and calls[0] < start[0], got[0] == N, th.is_alive())
    a.close(); b.close()
signal.signal(signal.SIGALRM, signal.SIG_DFL)
'''


def test_sendall_with_timer_signal(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, SENDALL)
    assert out == "sendall None None 1 True True False\nsendall 10.0 None 1 True True False\n"


# (e) 500 connect/accept/close rounds on loopback and 500 on AF_UNIX (plus refused connects and accept timeouts) leave
# the descriptor count unchanged; (g) recv(2 MiB) and recv_into of a 2 MiB buffer (above the per-thread scratch size).
LEAK_BIG = '''
import os, shutil, tempfile, threading, _socket
def nfds(): return len(os.listdir("/proc/self/fd"))
d = tempfile.mkdtemp(prefix="pyjvm-t6-")
srv = _socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(); srv.settimeout(10); addr = srv.getsockname()
us = _socket.socket(_socket.AF_UNIX); us.bind(os.path.join(d, "s")); us.listen(); us.settimeout(10)
n0 = nfds()
for i in range(500):
    c = _socket.socket(); c.settimeout(10); c.connect(addr); fd, _ = srv._accept(); _socket.close(fd); c.close()
print("inet rounds", nfds() - n0)
for i in range(500):
    c = _socket.socket(_socket.AF_UNIX); c.settimeout(10); c.connect(os.path.join(d, "s")); fd, _ = us._accept(); _socket.close(fd); c.close()
print("unix rounds", nfds() - n0)
fails = 0
for i in range(50):
    c = _socket.socket(_socket.AF_UNIX); c.settimeout(10)
    fails += c.connect_ex(os.path.join(d, "missing")) != 0; c.close()
srv.settimeout(0.001)
for i in range(20):
    try: srv._accept()
    except TimeoutError: fails += 1
print("failures", fails, nfds() - n0)
srv.close(); us.close()
N = 2 << 20
data = bytes(range(256)) * (N // 256)
a, b = _socket.socketpair(); a.settimeout(10); b.settimeout(10)
th = threading.Thread(target=lambda: (a.sendall(data), a.sendall(data)), daemon=True); th.start()
buf = bytearray()
while len(buf) < N: buf += b.recv(N - len(buf) if buf else N)
print("recv 2 MiB", bytes(buf) == data)
target = bytearray(N); mv = memoryview(target); pos = 0
while pos < N: pos += b.recv_into(mv[pos:])
th.join(10)
print("recv_into 2 MiB", target == data, th.is_alive())
a.close(); b.close()
shutil.rmtree(d, ignore_errors=True)
print("end", nfds() - n0)
'''


def test_no_leak_and_large_buffers(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, LEAK_BIG)
    assert out == ("inet rounds 0\nunix rounds 0\nfailures 70 0\nrecv 2 MiB True\nrecv_into 2 MiB True False\n"
                   "end -2\n")


# (f) a socket closed by another thread during a sliced wait raises OSError(EBADF) on the main thread within a second
# (CPython waits out the timeout: pyJVM-only); (h) a relative AF_UNIX path after os.chdir: bind creates the file in the
# new directory and connect by the same name works (both interpreters); getsockname() is the absolute path (pyJVM-only:
# CPython returns the relative name).
CLOSE_REL = '''
import os, shutil, signal, tempfile, threading, time, _socket   # importing signal makes main-thread waits sliced
d = tempfile.mkdtemp(prefix="pyjvm-t6-")
os.chdir(d)
s = _socket.socket(_socket.AF_UNIX); s.bind("rel.sock"); s.listen(); s.settimeout(10)
print("file in cwd", os.path.exists(os.path.join(d, "rel.sock")))
c = _socket.socket(_socket.AF_UNIX); c.settimeout(10); c.connect("rel.sock"); fd, peer = s._accept()
print("connected", c.getpeername() == s.getsockname(), c.send(b"rel"), os.read(fd, 10))
print("ONLY name", s.getsockname() == os.path.join(os.getcwd(), "rel.sock"), s.getsockname() == "rel.sock")
_socket.close(fd); c.close(); s.close()
os.chdir("/"); shutil.rmtree(d, ignore_errors=True)
for what in ("recv", "accept"):
    if what == "recv":
        a, b = _socket.socketpair(); op = lambda: a.recv(10)
    else:
        a = _socket.socket(); a.bind(("127.0.0.1", 0)); a.listen(); b = None; op = a._accept
    a.settimeout(5)
    t = threading.Timer(0.3, a.close); t.start(); t0 = time.monotonic()
    try:
        op(); print("ONLY", what, "no exception")
    except OSError as e:
        print("ONLY", what, type(e).__name__, e.errno, time.monotonic() - t0 < 1.3)
    t.join(10)
    if b is not None: b.close()
'''


def test_close_during_wait_and_relative_unix_path(jvm_kit, tmp_path):
    ref, jvm = _both(jvm_kit, tmp_path, CLOSE_REL)
    shared = lambda out: [line for line in out.splitlines() if not line.startswith("ONLY")]
    assert shared(jvm) == shared(ref) == ["file in cwd True", "connected True 3 b'rel'"]
    assert "ONLY name False True" in ref
    only = [line for line in jvm.splitlines() if line.startswith("ONLY")]
    assert only == ["ONLY name True False", "ONLY recv OSError 9 True", "ONLY accept OSError 9 True"], jvm


# (i) a child given a connected socket through pass_fds reads what the parent sent (sh -c 'cat <&N' with the socket's
# own number N), under a subprocess timeout.
PASS_FDS = '''
import subprocess, _socket
a, b = _socket.socketpair(); a.settimeout(10); b.settimeout(10)
a.sendall(b"through the socket\\n"); a.close()
p = subprocess.run(["sh", "-c", "exec cat <&%d" % b.fileno()], pass_fds=[b.fileno()], capture_output=True,
                   stdin=subprocess.DEVNULL, timeout=10)
print(p.returncode, p.stdout, p.stderr)
b.close()
'''


def test_socket_through_pass_fds(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, PASS_FDS)
    assert out == "0 b'through the socket\\n' b''\n"
