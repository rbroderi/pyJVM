# SPDX-License-Identifier: GPL-3.0-or-later
"""The resolver functions of the POSIX ``_socket`` module (N3 ticket 7): ``getaddrinfo``, ``getnameinfo``,
``gethostbyname``, ``gethostbyname_ex``, ``gethostbyaddr``. Each comparing test runs pyJVM on a script and checks that the
output equals the reference CPython's of the lane.

SAFETY (n3_plan 2.3 A): nothing is resolved through DNS. Every host is numeric, ``localhost`` with ``AF_INET`` (answered by
``/etc/hosts``) or used with ``AI_NUMERICHOST`` (``getnameinfo`` forces it); reverse lookups only for 127.0.0.1 and ::1; no
malformed or invalid name reaches the resolver without ``AI_NUMERICHOST``. The two tests that need a working socket
(``create_connection`` to a loopback server, ``create_server``) use loopback and port 0 only, a timeout on every socket, and
close everything; they skip while ``_socket.socket`` cannot be created (it needs tickets 3 and 6)."""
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
from pyjvm315.conformance import compare_file
from pyjvm315.selfhost import build_selfhosted

linux_only = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the POSIX _socket module is Linux-only")

ROOT = Path(__file__).resolve().parents[1]
M7 = ROOT / "work" / "n3" / "measure" / "m7_resolver.py"
CASE = ROOT / "tests" / "conformance" / "socket_posix_names.py"


@pytest.fixture(scope="module")
def jvm_kit():
    with tempfile.TemporaryDirectory(prefix="pyjvm-posix-socket-resolver-test-") as td:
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
    """Run ``script`` under pyJVM only; stdout and stderr are returned."""
    from pyjvm315.driver import compile_file
    from pyjvm315.hostver import reference_stdlib, reference_version

    runtime, selfhosted = kit
    main.parent.mkdir(parents=True, exist_ok=True)
    main.write_text(script, encoding="utf-8")
    out = main.parent / "out"
    compile_file(main, out, "ConformanceMain")
    shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
    full = os.environ.copy()
    full["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    full["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    full.setdefault("PYTHONIOENCODING", "utf-8")
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Xmx256m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-cp", str(out) + os.pathsep + str(selfhosted), "ConformanceMain"]
    return subprocess.run(cmd, cwd=main.parent, capture_output=True, encoding="utf-8", errors="replace", env=full, timeout=600)


def test_every_host_is_safe():
    """Rule 2.3 A2, checked statically on the scripts of this ticket: the only name that is not numeric or ``localhost`` is
    ``no.such.invalid``, and each line that uses it forces ``AI_NUMERICHOST`` (``NH``) or calls ``getnameinfo`` (which does)."""
    host_like = re.compile(r"""["']([A-Za-z0-9<>_.-]*[A-Za-z][A-Za-z0-9<>_.-]*\.[A-Za-z0-9.-]*[A-Za-z][A-Za-z0-9.-]*)["']""")
    allowed = {"no.such.invalid", "localhost"}
    call_host = re.compile(r"""\b(?:G|N|H\[\d\]|gethostby\w*|getfqdn|getaddrinfo|getnameinfo)\b(?:\(|,)\s*\(?\s*[bB]?(["'])((?:(?!\1).)*)\1""")
    numeric = re.compile(r"([0-9]+(\.[0-9]+){0,3}|[0-9a-fA-F:.%a-z0-9]*:[0-9a-fA-F:.%a-z0-9]*)(\\0)?")   # (\\0: a NUL test)
    for path in (M7, CASE, Path(__file__)):
        for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith("#") or "host_like" in line or "allowed" in line or "in line:" in line:
                continue
            for name in host_like.findall(line):
                if name in allowed or name.startswith(("socket.", "os.", "sys.", "_socket.")):
                    continue
                if re.fullmatch(r"[A-Za-z_]+(\.[a-z_]+)+", name) or name.endswith((".py", ".txt", ".java")):
                    continue                                          # a dotted Python name or a file name, not a host
                raise AssertionError(f"{path.name}:{no}: unexpected host-like string {name!r}")
            marked = re.search(r"\bNH\b|AI_NUMERICHOST|\bN\(|getnameinfo|NN", line)
            if "no.such.invalid" in line:
                assert marked, f"{path.name}:{no}: {line.strip()}"
            # the first string literal of every resolver call (also a single-label name such as "x") is numeric, "",
            # "<broadcast>", "localhost", or the line forces AI_NUMERICHOST
            for _quote, lit in call_host.findall(line):
                if numeric.fullmatch(lit) or lit in ("", "<broadcast>", "localhost"):
                    continue
                assert marked, f"{path.name}:{no}: non-numeric host {lit!r} without AI_NUMERICHOST: {line.strip()}"


@linux_only
def test_resolver_matches_cpython(jvm_kit, tmp_path, monkeypatch):
    """Every line of ``work/n3/measure/m7_resolver.py`` (results, exception types and texts, audit events) equals CPython's."""
    _compare(jvm_kit, tmp_path, monkeypatch, M7.read_text(encoding="utf-8"))


NON_ASCII = '''
import _socket, signal
signal.alarm(60)
# Since Q2 G2-7 pyJVM has unicodedata, so the idna codec imports and works as in CPython: the host is converted and, with
# AI_NUMERICHOST, no resolver is asked, so getaddrinfo reports gaierror -2 as CPython does (before G2-7 it was a TypeError
# 'encoding of hostname failed' and the gethostby* calls raised LookupError, the gap this test used to record).
try:
    _socket.getaddrinfo("\\u00e9.invalid", 80, 0, 1, 0, _socket.AI_NUMERICHOST)
    print("no error")
except Exception as e:
    print(type(e).__name__, e.args)
# gethostby*: "et" with the idna encoding, the codec's own exception comes through. CPython: UnicodeEncodeError (see
# work/n3/measure/m7_surrogate.txt); pyJVM now matches. A lone surrogate never reaches a resolver.
for f in (_socket.gethostbyname, _socket.gethostbyname_ex, _socket.gethostbyaddr):
    try:
        f("\\udc80")
        print("no error")
    except Exception as e:
        print(type(e).__name__)
'''


@linux_only
def test_non_ascii_host_goes_through_the_idna_codec(jvm_kit, tmp_path):
    proc = _run(jvm_kit, tmp_path / "main.py", NON_ASCII)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "gaierror (-2, 'Name or service not known')\n" + "UnicodeEncodeError\n" * 3, (proc.stdout, proc.stderr)


THREADS = '''
import _socket, os, signal, threading
if os.getuid() == 0: raise SystemExit("do not run as root")
signal.alarm(120)
G, N = _socket.getaddrinfo, _socket.getnameinfo
ST = _socket.SOCK_STREAM
bad = []
def work(i):
    for j in range(200):
        if G("127.0.0.1", 80, 0, ST) != [(2, 1, 6, "", ("127.0.0.1", 80))]: bad.append("getaddrinfo v4")
        if G("::1", 80, 0, ST) != [(10, 1, 6, "", ("::1", 80, 0, 0))]: bad.append("getaddrinfo v6")
        if G(b"127.0.0.1", "80", _socket.AF_INET, ST, 0, _socket.AI_NUMERICHOST)[0][4] != ("127.0.0.1", 80): bad.append("getaddrinfo flags")
        if N(("127.0.0.1", 80), 3) != ("127.0.0.1", "80"): bad.append("getnameinfo")
        if _socket.gethostbyname("127.0.0.1") != "127.0.0.1": bad.append("gethostbyname")
        if _socket.gethostbyname_ex("127.0.0.1") != ("127.0.0.1", [], ["127.0.0.1"]): bad.append("gethostbyname_ex")
ts = [threading.Thread(target=work, args=(i,)) for i in range(8)]
for t in ts: t.start()
for t in ts: t.join(60)
print("alive", sum(t.is_alive() for t in ts), "bad", sorted(set(bad)))
'''


@linux_only
def test_threads(jvm_kit, tmp_path):
    """8 threads x 200 rounds of numeric lookups: no wrong answer, no hang, nothing on stderr."""
    proc = _run(jvm_kit, tmp_path / "main.py", THREADS)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "alive 0 bad []\n", (proc.stdout, proc.stderr)
    assert proc.stderr == ""


RSS = '''
import _socket, gc, os, signal
if os.getuid() == 0: raise SystemExit("do not run as root")
signal.alarm(540)
def rss_kb():
    for line in open("/proc/self/status"):
        if line.startswith("VmRSS:"): return int(line.split()[1])
G = _socket.getaddrinfo
for i in range(20000): G("127.0.0.1", 80)       # warm up: JIT, caches, heap
gc.collect()
a = rss_kb()
for i in range(100000): G("127.0.0.1", 80)
gc.collect()
b = rss_kb()
for i in range(100000): G("127.0.0.1", 80)
gc.collect()
c = rss_kb()
print("growth_kb", b - a, c - b)
'''


@linux_only
def test_rss_after_220000_getaddrinfo(jvm_kit, tmp_path):
    """After a warm-up, two windows of 100 000 ``getaddrinfo("127.0.0.1", 80)`` calls: the second grows RSS by under 10 MiB.
    A leaked ``addrinfo`` list (about 240 bytes a call) would add about 24 MiB per window."""
    proc = _run(jvm_kit, tmp_path / "main.py", RSS)
    assert proc.returncode == 0, proc.stderr
    m = re.fullmatch(r"growth_kb (-?\d+) (-?\d+)\n", proc.stdout)
    assert m, (proc.stdout, proc.stderr)
    print("RSS growth over two windows of 100000 getaddrinfo calls (kB):", m.group(1), m.group(2))
    assert int(m.group(2)) < 10 * 1024, proc.stdout


SOCKET_PROBE = '''
import _socket
try:
    _socket.socket().close()
except Exception:
    print("NO-SOCKET")
    raise SystemExit(0)
'''

CONNECT = SOCKET_PROBE + '''
import os, signal, socket
if os.getuid() == 0: raise SystemExit("do not run as root")
signal.alarm(120)
def closing(*socks):
    for s in socks:
        if s is not None:
            s.close()
srv = c = conn = None
try:
    srv = socket.create_server(("127.0.0.1", 0), backlog=1)
    srv.settimeout(10)
    port = srv.getsockname()[1]
    print("server", srv.family.name, srv.type.name, srv.getsockname()[0], srv.gettimeout())
    c = socket.create_connection(("127.0.0.1", port), timeout=5)
    conn, addr = srv.accept()
    conn.settimeout(5)
    print("client", c.family.name, c.type.name, c.gettimeout(), c.getpeername()[0], c.getsockname()[0], addr[0])
    c.sendall(b"ping")
    print(conn.recv(10))
    conn.sendall(b"pong")
    print(c.recv(10))
finally:
    closing(c, conn, srv)
# a port that was bound and closed a moment ago: refused (the only connection to a port this script does not hold)
t = socket.create_server(("127.0.0.1", 0))
port = t.getsockname()[1]
t.close()
try:
    socket.create_connection(("127.0.0.1", port), timeout=5)
except OSError as e:
    print("refused", type(e).__name__, e.errno)
# resolver errors seen through create_connection / create_server
for f, a, k in ((socket.create_connection, (("127.0.0.1", "nosuchsvc"),), {"timeout": 5}), (socket.create_server, (("::1", 0),), {"family": socket.AF_INET})):
    try:
        f(*a, **k).close()
        print(f.__name__, "no error")
    except Exception as e:
        print(f.__name__, type(e).__name__, e.args)
'''


@linux_only
def test_create_connection_and_create_server(jvm_kit, tmp_path, monkeypatch):
    """``socket.create_server`` and ``socket.create_connection`` on loopback (they call ``getaddrinfo``); same output as CPython.
    Skipped while ``_socket.socket`` cannot be created (tickets 3 and 6)."""
    proc = _run(jvm_kit, tmp_path / "jvm" / "main.py", CONNECT)
    if proc.stdout.startswith("NO-SOCKET"):
        pytest.skip("_socket.socket cannot be created yet: needs tickets 3 and 6")
    assert proc.returncode == 0, proc.stderr
    ref = tmp_path / "ref.py"
    ref.write_text(CONNECT, encoding="utf-8")
    cp = subprocess.run([sys.executable, str(ref)], capture_output=True, encoding="utf-8", errors="replace", timeout=120, stdin=subprocess.DEVNULL)
    assert cp.returncode == 0, cp.stderr
    assert proc.stdout == cp.stdout


def test_socket_probe_is_what_skips():
    """The skip is decided by the probe line only, so a working ``_socket.socket`` can never be skipped by accident."""
    assert CONNECT.startswith(SOCKET_PROBE)
