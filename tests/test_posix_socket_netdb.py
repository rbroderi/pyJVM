# SPDX-License-Identifier: GPL-3.0-or-later
"""The local databases of the POSIX ``_socket`` module (N3 ticket 5): ``gethostname``, ``sethostname``,
``getservbyname``, ``getservbyport``, ``getprotobyname``, ``if_nameindex``, ``if_nametoindex``, ``if_indextoname``.
Each test runs pyJVM on a script and compares the output with the reference CPython of the lane.

SAFETY (n3_plan 2.3): nothing is resolved through DNS and no packet is sent (these functions read ``/etc/services``,
``/etc/protocols`` and the interface list); ``sethostname`` is called only with a wrong type or with no argument, never
with a str, bytes or path-like object, so the kernel call cannot be reached."""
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

M5 = Path(__file__).resolve().parents[1] / "work" / "n3" / "measure" / "m5_netdb.py"


@pytest.fixture(scope="module")
def jvm_kit():
    with tempfile.TemporaryDirectory(prefix="pyjvm-posix-socket-netdb-test-") as td:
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


def _run(kit, main: Path, script: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Run ``script`` under pyJVM with ``env`` added; stdout is returned."""
    from pyjvm315.driver import compile_file
    from pyjvm315.hostver import reference_stdlib, reference_version

    runtime, selfhosted = kit
    main.write_text(script, encoding="utf-8")
    out = main.parent / "out"
    compile_file(main, out, "ConformanceMain")
    shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
    full = os.environ.copy()
    full.update(env)
    full["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    full["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    full.setdefault("PYTHONIOENCODING", "utf-8")
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-cp", str(out) + os.pathsep + str(selfhosted), "ConformanceMain"]
    return subprocess.run(cmd, cwd=main.parent, capture_output=True, encoding="utf-8", errors="replace", env=full, timeout=600)


def test_sethostname_never_gets_a_name():
    """The shared script and this file pass ``sethostname`` nothing but wrong types (never a str, bytes or path)."""
    import re

    for text in (M5.read_text(encoding="utf-8"), Path(__file__).read_text(encoding="utf-8")):
        uses = re.findall(r"socket\.sethostname\b(.{0,14})", text)
        assert uses, "sethostname must be exercised"
        for after in uses:
            assert "'" not in after and '"' not in after, after
    assert "for v in (5, None, 1.5, [], object(), (1,), True):" in M5.read_text(encoding="utf-8")


def test_names_match_cpython(jvm_kit, tmp_path, monkeypatch):
    """Every line of ``work/n3/measure/m5_netdb.py`` (results, exception types and texts, audit events) equals CPython's."""
    _compare(jvm_kit, tmp_path, monkeypatch, M5.read_text(encoding="utf-8"))


def test_lookup_buffer_growth(jvm_kit, tmp_path):
    """A 1-byte first buffer (test hook pyjvm.test.netdbbuf, via JAVA_TOOL_OPTIONS) forces ERANGE doubling; same output."""
    script = M5.read_text(encoding="utf-8")
    (tmp_path / "a").mkdir()
    normal = _run(jvm_kit, tmp_path / "a" / "main.py", script, {})
    assert normal.returncode == 0, normal.stderr
    assert "getservbyname ('http',) -> 80" in normal.stdout and "getprotobyname ('tcp',) -> 6" in normal.stdout
    (tmp_path / "b").mkdir()
    small = _run(jvm_kit, tmp_path / "b" / "main.py", script, {"JAVA_TOOL_OPTIONS": "-Dpyjvm.test.netdbbuf=1"})
    assert small.returncode == 0, small.stderr
    assert small.stdout == normal.stdout


THREADS = '''
import _socket, os, signal, threading
if os.getuid() == 0: raise SystemExit("do not run as root")
signal.alarm(120)
bad = []
HN = open("/proc/sys/kernel/hostname").read().strip()   # os.uname() is not available under pyJVM
def work():
    for _ in range(200):
        if _socket.getservbyname("http") != 80: bad.append("getservbyname")
        if _socket.getservbyname("domain", "udp") != 53: bad.append("getservbyname udp")
        if _socket.getservbyport(80, "tcp") != "http": bad.append("getservbyport")
        if _socket.getprotobyname("udp") != 17: bad.append("getprotobyname")
        if _socket.if_nametoindex("lo") != 1: bad.append("if_nametoindex")
        if _socket.if_indextoname(1) != "lo": bad.append("if_indextoname")
        if _socket.gethostname() != HN: bad.append("gethostname")
        if (1, "lo") not in _socket.if_nameindex(): bad.append("if_nameindex")
ts = [threading.Thread(target=work) for _ in range(8)]
for t in ts: t.start()
for t in ts: t.join(60)
print("alive", sum(t.is_alive() for t in ts), "bad", sorted(set(bad)))
'''


def test_threads(jvm_kit, tmp_path):
    """8 threads x 200 rounds of every lookup: no wrong answer, no hang. Not compared with CPython: its
    ``getservbyname``/``getservbyport``/``getprotobyname`` call the non-reentrant libc functions without the GIL and
    give wrong answers under threads (measured: 'bad' lists all three); the ``_r`` functions used here do not."""
    proc = _run(jvm_kit, tmp_path / "main.py", THREADS, {})
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "alive 0 bad []\n", (proc.stdout, proc.stderr)
    assert proc.stderr == ""


WRAPPERS = '''
import os, signal, socket
if os.getuid() == 0: raise SystemExit("do not run as root")
signal.alarm(120)
print("hostname", socket.gethostname() == open("/proc/sys/kernel/hostname").read().strip())
print("serv", socket.getservbyname("http"), socket.getservbyport(80), socket.getprotobyname("tcp"))
L = socket.if_nameindex()
# Assumes the loopback interface is "lo" with index 1, as on ordinary Linux hosts and WSL (the same line prints on both).
print("if", type(L).__name__, (1, "lo") in L, socket.if_nametoindex("lo"), socket.if_indextoname(1))
print("proto-qualified",socket.getservbyname("https", "tcp"), socket.getservbyport(53, "udp"))
for f, a in ((socket.sethostname, ()), (socket.sethostname, (5,)), (socket.getservbyname, ("nosuchsvc",)), (socket.getservbyport, (65536,)),
             (socket.getprotobyname, ("nosuchproto",)), (socket.if_nametoindex, ("nosuchif0",)), (socket.if_indextoname, (9999,))):
    try:
        f(*a)
    except Exception as e:
        print(f.__name__, type(e).__name__, e.args)
'''


def test_socket_module_wrappers(jvm_kit, tmp_path, monkeypatch):
    """The names as ``socket`` re-exports them, and their failures."""
    _compare(jvm_kit, tmp_path, monkeypatch, WRAPPERS)
