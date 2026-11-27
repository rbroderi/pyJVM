# SPDX-License-Identifier: GPL-3.0-or-later
"""``inet_aton``, ``inet_ntoa``, ``inet_pton``, ``inet_ntop`` and the byte-order functions of the POSIX ``_socket`` module
(N3 ticket 4). Each test runs pyJVM on a small script and compares the output with the reference CPython of the lane; the
lines are those of ``work/n3/measure/m2-31x.txt`` section H and ``addr-probe3-31x.txt``.

``PosixSockAddr.encode``/``decode`` (address tuples, ``AF_UNIX`` paths, ``setipaddr``) cannot be reached from Python
before ticket 6: they are reviewed by reading and tested there. When they can be, ticket 6 also asserts, for a non-ASCII
``str`` host, only ``TypeError('encoding of hostname failed')`` under pyJVM and skips the CPython comparison for those
lines: the ``idna`` codec needs ``unicodedata``, which pyJVM does not have yet (known gap, owner decision of N3 ticket 4).

SAFETY (n3_plan 2.3): no socket is created and no name is resolved."""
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
    with tempfile.TemporaryDirectory(prefix="pyjvm-posix-socket-addr-test-") as td:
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


PRELUDE = '''
import _socket
from array import array


def t(label, f):
    try:
        print(label, "->", repr(f()))
    except BaseException as e:
        print(label, "!!", type(e).__name__, e.args)


def lab(x):
    return repr(x) if type(x) in (int, str, bytes, float, bool, type(None)) else type(x).__name__


class S(str):
    pass


class Idx:
    def __index__(self):
        return 3
'''

INET = PRELUDE + '''
for s in ["127.0.0.1", "127.1", "1", "0x7f.1", "0177.0.0.1", "1.2.3.4.5", "256.1.1.1", "", " 1.2.3.4", "1.2.3.4 ", "1.2.3.4 x",
          "a.b.c.d", "1.2.3", "4294967295", "4294967296", "1.2.3.4\\x00", "1.2.3.\\u00e9", "1.2.3.4\\ud800", "0.0.0.0", "255.255.255.255"]:
    t("inet_aton %s" % lab(s), lambda: _socket.inet_aton(s))
t("inet_aton bytes", lambda: _socket.inet_aton(b"1.2.3.4"))
t("inet_aton int", lambda: _socket.inet_aton(5))
t("inet_aton str subclass", lambda: _socket.inet_aton(S("1.2.3.4")))
t("inet_aton none", lambda: _socket.inet_aton(None))

for b in [b"\\x7f\\x00\\x00\\x01", b"\\x00\\x00\\x00", b"12345", b"", bytearray(b"\\x01\\x02\\x03\\x04"), memoryview(b"1234"),
          array("B", [1, 2, 3, 4]), "1234", 5, None, [1, 2, 3, 4]]:
    t("inet_ntoa %s" % type(b).__name__, lambda: _socket.inet_ntoa(b))

AF4, AF6 = 2, 10
for af, s in [(AF4, "127.0.0.1"), (AF4, "127.1"), (AF4, "0177.0.0.1"), (AF4, "1.2.3.256"), (AF4, ""), (AF4, "1.2.3.4 "),
              (AF6, "::1"), (AF6, "::"), (AF6, "1:2:3:4:5:6:7:8"), (AF6, "::ffff:1.2.3.4"), (AF6, "1::2::3"), (AF6, "fe80::1%lo"),
              (AF6, "12345::"), (AF6, "::1.2.3"), (AF6, "0::1"), (AF6, "::01"), (AF6, "1:2:3:4:5:6:7:8:9"), (AF6, "1.2.3.4"),
              (1, "x"), (999, "x"), (0, "1.2.3.4"), (-1, "1.2.3.4"), (True, "x"),
              (AF4, "1.2.3.4\\x00"), (AF4, "1.2.3.\\u00e9"), (AF6, "::\\u00e9"), (AF4, b"1.2.3.4"), (AF4, 5), (AF4, None),
              ("x", "1.2.3.4"), (1.5, "1.2.3.4"), (None, "1.2.3.4"), (2**40, "1.2.3.4"), (-2**40, "1.2.3.4"), (2**31, "x"),
              (-2**31, "x"), (2**31 - 1, "x"), (Idx(), "x"), (S("2"), "1.2.3.4")]:
    t("inet_pton %s %s" % (lab(af), lab(s)), lambda: _socket.inet_pton(af, s))

for af, b in [(AF4, b"\\x7f\\x00\\x00\\x01"), (AF4, b"\\x00\\x00\\x00"), (AF4, b"\\x00" * 5), (AF4, bytearray(4)), (AF4, memoryview(b"1234")),
              (AF4, array("B", [1, 2, 3, 4])), (AF4, "abcd"), (AF4, 5), (AF4, None),
              (AF6, bytes(16)), (AF6, bytes(15) + b"\\x01"), (AF6, bytes(range(16))), (AF6, bytes(10) + b"\\xff\\xff\\x01\\x02\\x03\\x04"),
              (AF6, bytes(12) + b"\\x01\\x02\\x03\\x04"), (AF6, b" \\x01\\r\\xb8" + bytes(11) + b"\\x01"),
              (AF6, b"\\x00\\x01\\x00\\x00\\x00\\x00\\x00\\x01\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x01"),
              (AF6, b"\\x00\\x01" * 8), (AF6, bytes(4)), (AF6, b""),
              (1, b"x"), (999, b"abcd"), (0, b""), (-1, b""), ("x", b"1234"), (1.5, b"1234"), (2**40, b"1234"), (-2**40, b"1234"),
              (5, 5), (None, b"1234"), (True, b"1234")]:
    t("inet_ntop %s %s" % (lab(af), lab(b)), lambda: _socket.inet_ntop(af, b))

for ip in ["0.0.0.0", "127.0.0.1", "255.255.255.255", "1.2.3.4"]:
    t("roundtrip %s" % ip, lambda: _socket.inet_ntoa(_socket.inet_aton(ip)) == ip)
for ip in ["::", "::1", "2001:db8::1", "1:0:0:1::1", "::ffff:1.2.3.4", "1:2:3:4:5:6:7:8", "fe80::"]:
    t("roundtrip6 %s" % ip, lambda: _socket.inet_ntop(10, _socket.inet_pton(10, ip)))
'''


def test_inet_functions_match_cpython(jvm_kit, tmp_path, monkeypatch):
    """``inet_aton``, ``inet_ntoa``, ``inet_pton`` and ``inet_ntop``: results, texts and argument conversions."""
    _compare(jvm_kit, tmp_path, monkeypatch, INET)


COUNTS = PRELUDE + '''
t("inet_aton()", lambda: _socket.inet_aton())
t("inet_aton(1,2)", lambda: _socket.inet_aton("1", "2"))
t("inet_aton(kw)", lambda: _socket.inet_aton(x="1"))
t("inet_ntoa()", lambda: _socket.inet_ntoa())
t("inet_ntoa(1,2)", lambda: _socket.inet_ntoa(b"1234", 1))
t("inet_ntoa(kw)", lambda: _socket.inet_ntoa(x=b"1234"))
t("inet_pton()", lambda: _socket.inet_pton())
t("inet_pton(1)", lambda: _socket.inet_pton(2))
t("inet_pton(3)", lambda: _socket.inet_pton(2, "1.2.3.4", 1))
t("inet_pton(kw)", lambda: _socket.inet_pton(2, string="1.2.3.4"))
t("inet_ntop()", lambda: _socket.inet_ntop())
t("inet_ntop(1)", lambda: _socket.inet_ntop(2))
t("inet_ntop(3)", lambda: _socket.inet_ntop(2, b"1234", 1))
t("inet_ntop(kw)", lambda: _socket.inet_ntop(2, packed=b"1234"))
for n in ("htons", "ntohs", "htonl", "ntohl"):
    f = getattr(_socket, n)
    t(n + "()", lambda: f())
    t(n + "(1,2)", lambda: f(1, 2))
    t(n + "(kw)", lambda: f(x=1))
'''


def test_argument_counts_match_cpython(jvm_kit, tmp_path, monkeypatch):
    """Wrong argument counts and keywords: the texts of ``socketmodule.c`` (module prefix on some, none on others)."""
    _compare(jvm_kit, tmp_path, monkeypatch, COUNTS)


BYTE_ORDER = PRELUDE + '''
VALUES = [0, 1, 255, 256, 4660, 65535, 65536, 65537, 2**31 - 1, 2**31, 2**32 - 1, 2**32, 2**32 + 1, 2**33, 2**63 - 1, 2**63,
          2**64 - 1, 2**64, 2**100, -1, -2, -2**15, -2**31, -2**31 - 1, -2**40, -2**63, -2**64,
          True, False, 1.5, 1.0, "x", "", None, b"1", (), [], Idx(), type("J", (int,), {})(5), type("K", (int,), {})(2**20)]
for name in ("htons", "ntohs", "htonl", "ntohl"):
    f = getattr(_socket, name)
    for v in VALUES:
        t("%s %s" % (name, lab(v)[:30]), lambda: f(v))
for v in [0, 1, 255, 256, 4660, 65535]:
    t("htons twice %d" % v, lambda: _socket.ntohs(_socket.htons(v)) == v)
for v in [0, 1, 255, 65536, 4660, 2**32 - 1, 0x01020304]:
    t("htonl twice %d" % v, lambda: _socket.ntohl(_socket.htonl(v)) == v)
'''


def test_byte_order_functions_match_cpython(jvm_kit, tmp_path, monkeypatch):
    """``htons``/``ntohs``/``htonl``/``ntohl`` on values, bools, floats, strings and big ints (the texts change with the lane)."""
    _compare(jvm_kit, tmp_path, monkeypatch, BYTE_ORDER)
