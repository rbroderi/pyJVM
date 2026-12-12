# SPDX-License-Identifier: GPL-3.0-or-later
"""The CPython twin of the extension fixture ``pyjvm_abifix`` (``rust/pyjvm-abifix``; ticket Q2 E3, grown in E4).

Each function does in plain Python what the Rust function does through the pyJVM extension ABI, with the texts the
runtime gives (design D5, D7). ``tests/test_ext_abi.py`` runs one driver program twice, on pyJVM against the real
extension and on CPython against this file, and compares the output.
"""
import operator as _operator

__all__ = ["AbiFixError"]

_BASES = (BaseException, Exception, TypeError, ValueError, OverflowError, ZeroDivisionError, ArithmeticError, RuntimeError,
          NotImplementedError, KeyError, IndexError, LookupError, AttributeError, NameError, AssertionError, BufferError,
          EOFError, ImportError, MemoryError, StopIteration, OSError, FileNotFoundError, FileExistsError, PermissionError,
          TimeoutError, InterruptedError, IsADirectoryError, NotADirectoryError, BrokenPipeError, ConnectionError,
          SystemError)
_FIRST_OWN_ID = 4096
_STALE = "stale or foreign pyJVM handle"
_NOTHING = object()
_stored = _NOTHING
_stashed = _NOTHING


class AbiFixError(ValueError):
    """Raised by raise_own."""


def _type(x):
    return type(x).__name__


def _int(x, bits, signed):
    n = _operator.index(x)
    if not signed and n < 0:
        raise OverflowError("can't convert negative int to unsigned")
    lo, hi = (-(1 << (bits - 1)), (1 << (bits - 1)) - 1) if signed else (0, (1 << bits) - 1)
    if not lo <= n <= hi:
        raise OverflowError("Python int too large to convert to %s%d" % ("i" if signed else "u", bits))
    return n


def _f64(x):
    if isinstance(x, (int, float)) or hasattr(type(x), "__float__") or hasattr(type(x), "__index__"):
        return float(x)
    raise TypeError("must be real number, not " + _type(x))


def _str(x):
    if not isinstance(x, str):
        raise TypeError("str_as_utf8() argument must be str, not " + _type(x))
    return x.encode("utf-8").decode("utf-8")


def _bytes(x):
    if isinstance(x, (bytes, bytearray, memoryview)):
        return bytes(x)
    raise TypeError("a bytes-like object is required, not '%s'" % _type(x))


def rt_none(x):
    return None


def rt_bool(x):
    """bool(x) through is_true and bool_new."""
    return bool(x)


def rt_int_i64(x):
    """x through int_as_i64 and int_from_i64."""
    return _int(x, 64, True)


def rt_int_u64(x):
    """x through int_as_u64 and int_from_u64."""
    return _int(x, 64, False)


def rt_float(x):
    """x through float_as_f64 and float_new."""
    return _f64(x)


def rt_str(x):
    """x through str_as_utf8 and str_new."""
    return _str(x)


def rt_bytes(x):
    """x through bytes_as and bytes_new."""
    return _bytes(x)


def type_of(x):
    """type(x).__name__"""
    return _type(x)


def repr_str(x):
    """(repr(x), str(x))"""
    return repr(x), str(x)


def attr_get(o, name):
    return getattr(o, _str(name))


def attr_set(o, name, value):
    setattr(o, _str(name), value)


def call1(f, x):
    """f(x)"""
    return f(x)


def seq_len(s):
    return len(s)


def seq_item(s, i):
    return s[_int(i, 64, True)]


def make_list(s):
    return [s[i] for i in range(len(s))]


def make_tuple(s):
    return tuple(s[i] for i in range(len(s)))


def truth(x):
    """is_true(x) as an int."""
    return int(bool(x))


def dup_drop(x):
    return x


def global_roundtrip(x):
    global _stored
    if x is not None:
        _stored = x
        return None
    if _stored is _NOTHING:
        raise RuntimeError("global_roundtrip: nothing stored")
    x, _stored = _stored, _NOTHING
    return x


def stash(x, then):
    global _stashed
    _stashed = x
    return None if then is None else then()


def use_stashed(op):
    if _stashed is _NOTHING:
        raise RuntimeError("use_stashed: nothing stashed")
    if _str(op) in ("type", "drop", "dup", "global", "repr"):
        raise SystemError(_STALE)
    raise ValueError("use_stashed: op must be type, drop, dup, global or repr")


def _kind(k, what):
    k = _int(k, 64, False)
    if k > 0xFFFF_FFFF:
        raise OverflowError(what + ": kind does not fit in u32")
    return k


def raise_kind(kind, msg):
    k = _kind(kind, "raise_kind")
    text = _str(msg)
    if 1 <= k <= len(_BASES):
        raise _BASES[k - 1](text)
    if k == _FIRST_OWN_ID:
        raise AbiFixError(text)
    raise SystemError("extension raised unknown exception kind %d" % k)


def raise_os(kind, errno, msg):
    k = _kind(kind, "raise_os")
    e = _int(errno, 64, True)
    if not -(1 << 31) <= e < (1 << 31):
        raise OverflowError("raise_os: errno does not fit in i32")
    text = _str(msg)
    if not 21 <= k <= 30:
        raise SystemError("extension raised kind %d through err_set_os, which takes an OSError kind (21 to 30)" % k)
    raise _BASES[k - 1](e, text)


def raise_object(exc):
    raise exc


def fetch_and_reraise(f, x):
    try:
        return f(x)
    except BaseException as e:
        raise e


def fail_silently():
    raise SystemError("extension function pyjvm_abifix.fail_silently returned an error without setting an exception")


def ok_with_error():
    raise SystemError("extension function pyjvm_abifix.ok_with_error returned a result with an exception set") \
        from ValueError("set by ok_with_error")


def raise_own(msg):
    """Raises AbiFixError(msg)."""
    raise AbiFixError(_str(msg))


def typed_args(a, b="x", *, flag=False):
    a = _int(a, 64, True)
    if not isinstance(b, str):
        raise TypeError("typed_args() argument 'b' must be str, not " + _type(b))
    b.encode("utf-8")
    if not isinstance(flag, bool):
        raise TypeError("typed_args() argument 'flag' must be bool, not " + _type(flag))
    return "%s|%s|%s" % (a, b, flag)


def no_result_obj():
    return None


def no_result_opt():
    return None


def no_result_i64():
    raise SystemError("extension function pyjvm_abifix.no_result_i64 returned no value for a result of type i64")


def misaligned_out(x):
    raise SystemError("java.lang.IllegalArgumentException: Misaligned access")


def str_bad_utf8():
    return b"a\xffb".decode("utf-8")
