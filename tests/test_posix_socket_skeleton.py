# SPDX-License-Identifier: GPL-3.0-or-later
"""The skeleton of the POSIX ``_socket`` module (N3 ticket 2): the generated constants, the exception classes, the
registration and the imports that depend on them. Each test runs pyJVM on a small script and compares the output with the
reference CPython of the lane; the names that the later N3 tickets add are checked as "absent under pyJVM" (the script
prints the same line on both interpreters).

SAFETY (n3_plan 2.3): no socket is created, no name is resolved and nothing is sent or listened on."""
from __future__ import annotations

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
    with tempfile.TemporaryDirectory(prefix="pyjvm-posix-socket-test-") as td:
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


IMPORTS = '''
import sys
import _socket
import socket, selectors, asyncio, socketserver, http.client, http.server
import asyncio.selector_events, asyncio.unix_events
# (the event loop itself needs socketpair, which ticket 3 adds)
print("imports ok", selectors.DefaultSelector.__name__, asyncio.DefaultEventLoopPolicy.__name__)
print(hasattr(http.server, "ThreadingHTTPServer"), hasattr(socketserver, "ThreadingTCPServer"), hasattr(http.client, "HTTPConnection"))
'''


def test_imports(jvm_kit, tmp_path, monkeypatch):
    """socket, selectors, asyncio, socketserver, http.client and http.server import on the new module."""
    _compare(jvm_kit, tmp_path, monkeypatch, IMPORTS)


CONSTANTS = '''
import sys
import _socket
import socket

ints = {n: getattr(_socket, n) for n in dir(_socket)
        if isinstance(getattr(_socket, n), int) and not isinstance(getattr(_socket, n), bool)}
print("integer names", len(ints), "sum", sum(ints.values()))
print("sorted names equal", sorted(ints) == sorted(set(ints)))
print("big", ints["INADDR_BROADCAST"], ints["SOMAXCONN"], ints["SOCK_CLOEXEC"], ints["MSG_CMSG_CLOEXEC"])
for cls in (socket.AddressFamily, socket.SocketKind, socket.MsgFlag, socket.AddressInfo):
    print(cls.__name__, len(cls), sorted((m.name, int(m.value)) for m in cls))
print("types", {type(v).__name__ for v in ints.values()})
'''


def test_constants_match_cpython(jvm_kit, tmp_path, monkeypatch):
    """Count and sum of the integer names of ``_socket`` on this lane, and the members of the four ``socket`` enums."""
    _compare(jvm_kit, tmp_path, monkeypatch, CONSTANTS)


EXCEPTIONS = '''
import sys
import _socket
import socket

for n in ("error", "timeout", "gaierror", "herror"):
    c = getattr(_socket, n)
    print(n, c.__module__, c.__qualname__, [b.__name__ for b in c.__mro__])
print(socket.gaierror is _socket.gaierror, socket.herror is _socket.herror, socket.error is OSError, socket.timeout is TimeoutError)
print(_socket.error is OSError, _socket.timeout is TimeoutError, _socket.has_ipv6, _socket.SocketType is _socket.socket)
print(_socket.socket.__module__, _socket.socket.__qualname__, _socket.socket.__mro__)
print(issubclass(socket.socket, _socket.socket), socket.socket.__mro__)
e = socket.gaierror(-2, "x")
print(e.args, e.errno, e.strerror, isinstance(e, OSError))
e = socket.herror(1, "y")
print(e.args, e.errno, e.strerror, isinstance(e, OSError))
'''


def test_exception_classes(jvm_kit, tmp_path, monkeypatch):
    """``gaierror``/``herror`` are classes of module ``socket`` with base OSError; ``error`` and ``timeout`` are builtins."""
    _compare(jvm_kit, tmp_path, monkeypatch, EXCEPTIONS)


ABSENT = '''
import sys
import _socket

cpython = sys.implementation.name == "cpython"
# The names the later N3 tickets install are absent under pyJVM for now (no placeholder answers anything); every one of
# them exists on CPython, so the line printed is True on both.
MODULE_NAMES = ("gethostname", "sethostname", "getdefaulttimeout", "setdefaulttimeout", "getaddrinfo", "getnameinfo",
                "gethostbyname", "gethostbyname_ex", "gethostbyaddr", "getservbyname", "getservbyport", "getprotobyname",
                "htons", "ntohs", "htonl", "ntohl", "inet_aton", "inet_ntoa", "inet_pton", "inet_ntop", "socketpair",
                "dup", "close", "if_nameindex", "if_nametoindex", "if_indextoname", "CMSG_LEN", "CMSG_SPACE")
METHOD_NAMES = ("bind", "listen", "_accept", "connect", "connect_ex", "getsockname", "getpeername", "send", "sendall",
                "sendto", "recv", "recv_into", "recvfrom", "recvfrom_into", "shutdown", "getsockopt", "setsockopt",
                "sendmsg", "recvmsg", "recvmsg_into")
print("module names absent", all(hasattr(_socket, n) == cpython for n in MODULE_NAMES))
print("method names absent", all(hasattr(_socket.socket, n) == cpython for n in METHOD_NAMES))
print("CAPI and sendmsg_afalg absent", hasattr(_socket, "CAPI") == cpython, hasattr(_socket.socket, "sendmsg_afalg") == cpython)
'''


def test_unimplemented_names_are_absent(jvm_kit, tmp_path, monkeypatch):
    """No fake ``gethostname``/timeouts any more: what a later ticket implements is absent until then."""
    _compare(jvm_kit, tmp_path, monkeypatch, ABSENT)
