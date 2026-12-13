# SPDX-License-Identifier: GPL-3.0-or-later
"""The CPython twin of the extension fixture ``fastmath`` (``tests/ext/fastmath``, ticket Q2 E5).

One plain ``def`` per function, with the parameters of its signature string; the arguments are converted by table D7
(``_twinconv``), then the function does what its Rust body does (``%`` and ``/`` of ``i64`` round toward zero; the sum of
``mean`` adds left to right). Errors: the function's own ``PyErr``; an ``io::Error`` becomes ``<OSError subclass>(errno,
message)`` through ``err_set_os``, so it has no filename.
"""
import binascii as _binascii
import os as _os

import _twinconv as _c

__all__ = ["FastMathError"]

_I64_MIN = -(1 << 63)


class FastMathError(ValueError):
    pass


def _trunc_div(a, b):
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def _rem(a, b):
    return a - b * _trunc_div(a, b)


def gcd(a, b):
    """Greatest common divisor of two integers."""
    a = _c.arg("i64", a, "gcd", "a")
    b = _c.arg("i64", b, "gcd", "b")
    while b != 0:
        a, b = b, _rem(a, b)
    return abs(a)


def mean(xs, *, strict=False):
    xs = _c.arg("vec<f64>", xs, "mean", "xs")
    strict = _c.arg("bool", strict, "mean", "strict")
    if not xs:
        if strict:
            raise ValueError("mean of empty sequence")
        return 0.0
    total = 0.0
    for x in xs:
        total += x
    return total / float(len(xs))


def crc32(data):
    """CRC-32 of any bytes-like object. Runs on the direct path: no handles, no callbacks."""
    return _binascii.crc32(_c.arg("bytes", data, "crc32", "data"))


def checked_div(a, b):
    """a / b rounded toward zero, as Rust's i64 division; FastMathError for a zero divisor."""
    a = _c.arg("i64", a, "checked_div", "a")
    b = _c.arg("i64", b, "checked_div", "b")
    if b == 0:
        raise FastMathError("division by zero")
    if a == _I64_MIN and b == -1:
        raise OverflowError("checked_div overflows i64")
    return _trunc_div(a, b)


def read_len(path):
    """The size in bytes of the file at `path`."""
    path = _c.arg("str", path, "read_len", "path")
    try:
        return _os.stat(path).st_size
    except OSError as e:
        raise type(e)(e.errno, e.strerror) from None
