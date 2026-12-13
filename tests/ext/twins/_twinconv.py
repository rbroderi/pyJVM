# SPDX-License-Identifier: GPL-3.0-or-later
"""Table D7 of ``work/q2_plan.md`` by hand: the conversions an extension function applies to its arguments and results,
with the runtime's error texts (``runtime/pyjvm315/runtime/ExtConvert.java``). This is the executable form of the table:
the twin modules (``tests/ext/twins/<module>.py``) convert through it, so a case prints on CPython what the runtime does.

Each ``to_<type>(value, fname, pname)`` returns the Python value the extension sees (an ``int``, a ``float``, a
``bool``, the ``str`` itself after its UTF-8 check, ``bytes``, a ``list`` for a ``vec``) or raises D7's error.
``f32`` narrows as Java's ``(float)`` does: round to nearest, too large is an infinity, never an error.
"""
import math as _math
import operator as _operator
import struct as _struct
import sys as _sys
import warnings as _warnings

INT_TYPES = {
    "i8": (8, True), "i16": (16, True), "i32": (32, True), "i64": (64, True), "isize": (64, True),
    "u8": (8, False), "u16": (16, False), "u32": (32, False), "u64": (64, False), "usize": (64, False),
}


def _tname(x):
    return type(x).__name__


# ---- integers ---------------------------------------------------------------------------------------------------------

def to_int(x, t):
    """``int`` (and ``bool``) or an object with ``__index__``; the range of ``t``. Never ``__int__``, never a float."""
    bits, signed = INT_TYPES[t]
    n = _operator.index(x)   # TypeError: '<T>' object cannot be interpreted as an integer
    if not signed and n < 0:
        raise OverflowError("can't convert negative int to unsigned")
    lo, hi = (-(1 << (bits - 1)), (1 << (bits - 1)) - 1) if signed else (0, (1 << bits) - 1)
    if not lo <= n <= hi:
        raise OverflowError("Python int too large to convert to " + t)
    return n


# ---- floats -----------------------------------------------------------------------------------------------------------

def _float_result_text(owner, got):
    if _sys.version_info >= (3, 15):
        return "%s.__float__() must return a float, not %s" % (_tname(owner), _tname(got))
    return "%s.__float__ returned non-float (type %s)" % (_tname(owner), _tname(got))


def to_f64(x):
    """``PyFloat_AsDouble``: a float by value; else the type's ``__float__`` (its result must be a float); an int by its
    value (``OverflowError: int too large to convert to float``); else ``__index__``; else
    ``TypeError: must be real number, not <T>``."""
    if isinstance(x, float):
        return float.__float__(x)
    dunder = getattr(type(x), "__float__", None)
    if dunder is not None:
        r = dunder(x)
        if type(r) is float:
            return r
        if isinstance(r, float):
            _warnings.warn(_float_result_text(x, r) + ".  The ability to return an instance of a strict subclass of float is "
                           "deprecated, and may be removed in a future version of Python.", DeprecationWarning, stacklevel=2)
            return float.__float__(r)
        raise TypeError(_float_result_text(x, r))
    if isinstance(x, int):
        return int.__float__(x)
    if getattr(type(x), "__index__", None) is not None:
        return int.__float__(_operator.index(x))
    raise TypeError("must be real number, not " + _tname(x))


def to_f32(x):
    d = to_f64(x)
    try:
        return _struct.unpack("<f", _struct.pack("<f", d))[0]
    except OverflowError:
        # C's (float), as Java's: a finite double beyond float's range rounds to an infinity
        return _math.copysign(_math.inf, d)


# ---- bool, str, bytes -------------------------------------------------------------------------------------------------

def to_bool(x, fname, pname):
    if isinstance(x, bool):
        return x
    raise TypeError("%s() argument '%s' must be bool, not %s" % (fname, pname, _tname(x)))


def to_str(x, fname, pname):
    """A ``str`` (or subclass) as the extension sees it: its UTF-8 (a lone surrogate is ``s.encode('utf-8')``'s error)."""
    if not isinstance(x, str):
        raise TypeError("%s() argument '%s' must be str, not %s" % (fname, pname, _tname(x)))
    return str.encode(x, "utf-8").decode("utf-8")


def to_bytes(x):
    """Any bytes-like object, as ``bytes``."""
    try:
        view = memoryview(x)
    except TypeError:
        raise TypeError("a bytes-like object is required, not '%s'" % _tname(x)) from None
    with view:
        return view.tobytes()


# ---- vec<T> -----------------------------------------------------------------------------------------------------------

_WRAPPED = (TypeError, ValueError, OverflowError)


def _builtin_base(e):
    for c in type(e).__mro__:
        if c.__module__ == "builtins":
            return c
    return BaseException


def to_vec(x, t, fname, pname):
    """Any iterable except ``str``, ``bytes`` and ``bytearray``; each item by the scalar rule of ``t``. A TypeError,
    ValueError or OverflowError of item i (or of a subclass) is raised again as that built-in type with the text
    ``item <i>: <text>``, the original as ``__cause__``; any other exception passes through."""
    if isinstance(x, (str, bytes, bytearray)):
        raise TypeError("%s() argument '%s' must be a sequence of numbers, not %s" % (fname, pname, _tname(x)))
    items = list(x)   # TypeError: '<T>' object is not iterable
    out = []
    for i, item in enumerate(items):
        try:
            out.append(scalar(t, item, fname, pname))
        except BaseException as e:
            base = _builtin_base(e)
            if base not in _WRAPPED:
                raise
            raise base("item %d: %s" % (i, e)) from e
    return out


# ---- by type ----------------------------------------------------------------------------------------------------------

def scalar(t, x, fname, pname):
    if t in INT_TYPES:
        return to_int(x, t)
    if t == "f64":
        return to_f64(x)
    if t == "f32":
        return to_f32(x)
    if t == "bool":
        return to_bool(x, fname, pname)
    if t == "str":
        return to_str(x, fname, pname)
    if t == "bytes":
        return to_bytes(x)
    raise AssertionError("no scalar type " + t)


def arg(t, x, fname, pname):
    """One argument of signature type ``t`` (``i64``, ``vec<f64>``, ``opt<str>``, ...); None for an absent ``opt``."""
    if t.startswith("opt<"):
        if x is None:
            return None
        t = t[4:-1]
    if t.startswith("vec<"):
        return to_vec(x, t[4:-1], fname, pname)
    return scalar(t, x, fname, pname)
