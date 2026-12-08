"""N6 ticket 14: calling C library functions through ctypes, compared with the host CPython of the lane.
The library is ucrtbase on Windows (msvcrt for _snprintf) and CDLL(None) on Linux. Only functions with fixed results are
called. No address, handle or library path is printed."""
import ctypes
import gc
import os
import sys
import weakref
from ctypes import (CDLL, CFUNCTYPE, POINTER, Structure, byref, c_char, c_char_p, c_double, c_int, c_long, c_longlong,
                    c_size_t, c_ssize_t, c_void_p, c_wchar_p, cast, create_string_buffer, create_unicode_buffer, get_errno,
                    memset, set_errno, sizeof, string_at, wstring_at)

NT = os.name == "nt"
GE314 = sys.version_info >= (3, 14)


def show(label, fn):
    try:
        r = fn()
    except BaseException as exc:
        r = "!%s: %s" % (type(exc).__name__, exc)
    print(label, "\t", r, flush=True)


c = CDLL("ucrtbase") if NT else CDLL(None)

print("== argtypes and restype")
c.strlen.argtypes = [c_char_p]
c.strlen.restype = c_size_t
show("strlen", lambda: c.strlen(b"hello"))
show("strlen(5)", lambda: c.strlen(5))
show("strlen('x')", lambda: c.strlen("x"))
show("strlen()", lambda: c.strlen())
show("strlen(b'a', b'b')", lambda: c.strlen(b"a", b"b"))
show("strlen restype", lambda: (c.strlen.restype.__name__ == c_size_t.__name__, c.strlen.argtypes[0].__name__))
show("restype bad", lambda: setattr(c.strlen, "restype", 5))
show("argtypes bad", lambda: setattr(c.strlen, "argtypes", [5]))
show("argtypes not a sequence", lambda: setattr(c.strlen, "argtypes", 5))
show("argtypes too many", lambda: setattr(c.strlen, "argtypes", [c_int] * 1025))
show("argtypes tuple kept", lambda: (setattr(c.strlen, "argtypes", (c_char_p,)), c.strlen(b"abc"))[1])
show("del argtypes", lambda: (delattr(c.strlen, "argtypes"), c.strlen.argtypes)[1])
c.strlen.argtypes = [c_char_p]
show("restype None", lambda: (setattr(c.strlen, "restype", None), c.strlen.restype, c.strlen(b"abc"))[1:])
show("restype int", lambda: (setattr(c.strlen, "restype", int), c.strlen.restype is int, c.strlen(b"abcd"))[1:])
show("restype callable", lambda: (setattr(c.strlen, "restype", lambda n: ("n", n)), c.strlen(b"ab"))[1])
c.strlen.restype = c_size_t

print("== default conversions")
show("abs", lambda: c.abs(-5))
show("abs(c_int(-7))", lambda: c.abs(c_int(-7)))
show("abs(True)", lambda: c.abs(True))
show("abs(1.5)", lambda: c.abs(1.5))
show("abs(2**40)", lambda: c.abs(2**40))
show("abs(-2**40)", lambda: c.abs(-(2**40)))
show("abs(2**70)", lambda: c.abs(2**70))
show("abs(object())", lambda: c.abs(object()))
show("abs(1, 2.5) third", lambda: c.abs(1, 2, 2.5))


class AsParam:
    _as_parameter_ = -9


show("abs(_as_parameter_)", lambda: c.abs(AsParam()))
show("atoi(bytes)", lambda: c.atoi(b"123"))
show("atoi default restype", lambda: c.atoi.restype is c_int)
show("toupper", lambda: c.toupper(ord("a")))
c.labs.restype = c_long
show("labs", lambda: c.labs(-100000))
c.llabs.argtypes = [c_longlong]
c.llabs.restype = c_longlong
show("llabs", lambda: c.llabs(-(2**40)))
c.strchr.restype = c_char_p
c.strchr.argtypes = [c_char_p, c_int]
show("strchr", lambda: c.strchr(b"hello", ord("l")))
show("strchr miss", lambda: c.strchr(b"hello", ord("z")))
c.memcmp.argtypes = [c_void_p, c_void_p, c_size_t]
show("memcmp bytes", lambda: c.memcmp(b"abc", b"abd", 3) < 0)
show("memcmp buffers", lambda: c.memcmp(create_string_buffer(b"xyz"), b"xyz", 3))
c.strtod.restype = c_double
c.strtod.argtypes = [c_char_p, POINTER(c_char_p)]
show("strtod None endptr", lambda: c.strtod(b"2.5", None))
end = c_char_p()


def strtod_inline():
    # end points into the literal: the code object's one constant keeps it alive (ticket 14c), also after gc and allocation
    r = c.strtod(b"1.25xyz", byref(end))
    for _ in range(3):
        gc.collect()
    junk = [create_string_buffer(b"Q" * 8) for _ in range(3000)]
    del junk
    gc.collect()
    return r, end.value


show("strtod byref endptr", strtod_inline)
c.fabs.restype = c_double
c.fabs.argtypes = [c_double]
show("fabs", lambda: c.fabs(-1.5))
show("fabs('x')", lambda: c.fabs("x"))

print("== from_param(None) and NULL")
show("c_char_p.from_param(None)", lambda: c_char_p.from_param(None))
show("c_wchar_p.from_param(None)", lambda: c_wchar_p.from_param(None))
show("c_void_p.from_param(None)", lambda: c_void_p.from_param(None))
show("cast(None, c_char_p).value", lambda: cast(None, c_char_p).value)
show("cast(None, c_void_p).value", lambda: cast(None, c_void_p).value)
c.strtol.argtypes = [c_char_p, c_void_p, c_int]
c.strtol.restype = c_long
show("strtol NULL endptr", lambda: c.strtol(b"12", None, 10))

print("== variadic")
if NT:
    fmt = CDLL("msvcrt")._snprintf
else:
    fmt = c.snprintf
fmt.argtypes = [c_char_p, c_size_t, c_char_p]
fmt.restype = c_int
buf = create_string_buffer(64)
show("snprintf ints", lambda: (fmt(buf, 64, b"%d-%d", 42, -7), buf.value))
show("snprintf mixed", lambda: (fmt(buf, 64, b"%s|%.2f|%ld", b"xy", c_double(2.5), c_long(9)), buf.value))
show("snprintf str arg", lambda: (fmt(buf, 64, b"%ls", "wide"), buf.value))
show("snprintf bad extra", lambda: fmt(buf, 64, b"%d", 1.5))

print("== callbacks")
CMP = CFUNCTYPE(c_int, POINTER(c_int), POINTER(c_int))
calls = []


def compare(a, b):
    calls.append(1)
    return a[0] - b[0]


cmp = CMP(compare)
arr = (c_int * 6)(5, 1, 4, 2, 6, 3)
c.qsort.restype = None
c.qsort.argtypes = [c_void_p, c_size_t, c_size_t, CMP]
show("qsort", lambda: (c.qsort(arr, len(arr), sizeof(c_int), cmp), list(arr))[1])
show("qsort called back", lambda: len(calls) > 0)
twice = CFUNCTYPE(c_int, c_int)(lambda x: x * 2)
show("callback from Python", lambda: twice(21))
show("callback too few", lambda: twice())
show("callback too many", lambda: twice(1, 2))
show("callback bad argument", lambda: twice("x"))
five = CFUNCTYPE(c_int)(lambda: 5)
show("callback restype int", lambda: (setattr(five, "restype", int), five(), five.restype is int)[1:])
show("callback restype callable", lambda: (setattr(five, "restype", lambda n: ("n", n)), five())[1])

print("== errno")
ce = CDLL("ucrtbase", use_errno=True) if NT else CDLL(None, use_errno=True)
ce.strtol.argtypes = [c_char_p, c_void_p, c_int]
ce.strtol.restype = c_long
show("set_errno returns old", lambda: (set_errno(3), set_errno(0))[1])
show("strtol ERANGE", lambda: (set_errno(0), ce.strtol(b"99999999999999999999999999", None, 10), get_errno())[2])
show("errno private copy", lambda: (set_errno(77), ce.strtol(b"5", None, 10), get_errno())[2])
show("errno without use_errno", lambda: (set_errno(5), c.strtol(b"1", None, 10), get_errno())[2])
show("set_errno('a')", lambda: set_errno("a"))
show("set_errno(1.5)", lambda: set_errno(1.5))
show("set_errno(2**31)", lambda: set_errno(2**31))
show("set_errno(-2**31-1)", lambda: set_errno(-(2**31) - 1))
show("set_errno(2**63)", lambda: set_errno(2**63))
set_errno(0)

print("== errcheck")
show("errcheck tuple", lambda: (setattr(c.strlen, "errcheck", lambda r, f, a: (r, a, f is c.strlen)), c.strlen(b"abc"))[1])
show("errcheck = None", lambda: setattr(c.strlen, "errcheck", None))
show("errcheck not callable", lambda: setattr(c.strlen, "errcheck", 5))
show("errcheck returns args", lambda: (setattr(c.strlen, "errcheck", lambda r, f, a: a), c.strlen(b"abcd"))[1])
show("errcheck raises", lambda: (setattr(c.strlen, "errcheck", lambda r, f, a: 1 / 0), c.strlen(b"abc"))[1])
del c.strlen.errcheck
show("errcheck deleted", lambda: (c.strlen.errcheck, c.strlen(b"ab")))

print("== prototypes")
show("CFUNCTYPE is cached", lambda: CFUNCTYPE(c_int, c_int) is CFUNCTYPE(c_int, c_int))
show("CFUNCTYPE name", lambda: CFUNCTYPE(c_int, c_int).__name__)
show("CFUNCTYPE bad restype", lambda: CFUNCTYPE(5))
show("CFUNCTYPE bad argtype", lambda: CFUNCTYPE(c_int, 5))
show("CFUNCTYPE too many", lambda: CFUNCTYPE(c_int, *([c_int] * 1025)))
show("no _flags_", lambda: type("F", (ctypes._CFuncPtr,), {}))
show("CFuncPtr(callable)", lambda: ctypes._CFuncPtr(lambda: 0))
strlen_addr = cast(c.strlen, c_void_p).value
show("prototype(address)", lambda: CFUNCTYPE(c_size_t, c_char_p)(strlen_addr)(b"abcd"))
show("prototype((name, dll))", lambda: CFUNCTYPE(c_size_t, c_char_p)(("strlen", c))(b"abcde"))
show("prototype((bytes name, dll))", lambda: CFUNCTYPE(c_size_t, c_char_p)((b"strlen", c))(b"ab"))
show("prototype bad tuple", lambda: CFUNCTYPE(c_int)((5, 6)))
show("prototype short tuple", lambda: CFUNCTYPE(c_int)(("strlen",)))
show("prototype name type", lambda: CFUNCTYPE(c_int)((1.5, c)))
show("prototype bad handle", lambda: CFUNCTYPE(c_int)(("strlen", type("D", (), {"_handle": "x"})())))
show("prototype three args", lambda: CFUNCTYPE(c_int)(("strlen", c), None, 3))
show("prototype bad type", lambda: CFUNCTYPE(c_int)("x"))
show("prototype two args", lambda: CFUNCTYPE(c_int)(lambda: 0, 1) if not NT else "skipped")
show("prototype missing", lambda: CFUNCTYPE(c_int)(("no_such_function_xyz", c)) if NT else "skipped")
show("NULL function bool", lambda: bool(CFUNCTYPE(c_int)()))
show("function bool", lambda: bool(c.strlen))
show("repr", lambda: repr(CFUNCTYPE(c_int)(strlen_addr)).startswith("<CFunctionType object at 0x"))
show("repr dll function", lambda: repr(c.strlen).startswith("<_FuncPtr object at 0x"))

print("== paramflags")
proto = CFUNCTYPE(c_size_t, c_char_p)
show("names", lambda: proto(("strlen", c), ((1, "s"),))(s=b"xyz"))
show("positional", lambda: proto(("strlen", c), ((1, "s"),))(b"xy"))
show("missing", lambda: proto(("strlen", c), ((1, "s"),))())
show("missing unnamed", lambda: proto(("strlen", c), ((1,),))())
show("default", lambda: proto(("strlen", c), ((1, "s", b"dflt"),))())
show("too many", lambda: proto(("strlen", c), ((1, "s"),))(b"a", b"b"))
show("unknown keyword", lambda: proto(("strlen", c), ((1, "s"),))(b"a", t=1))
show("bad flag", lambda: CFUNCTYPE(c_int, c_int)(("abs", c), ((4, "x"),)))
show("bad shape", lambda: CFUNCTYPE(c_int, c_int)(("abs", c), (1,)))
show("bad name type", lambda: CFUNCTYPE(c_int, c_int)(("abs", c), ((1, 5),)))
show("not a tuple", lambda: CFUNCTYPE(c_int, c_int)(("abs", c), [(1, "x")]))
show("wrong count", lambda: CFUNCTYPE(c_int, c_int)(("abs", c), ()))
show("lcid flag", lambda: CFUNCTYPE(c_int, c_int)(("abs", c), ((5, "x"),)) is not None)
show("out not a pointer", lambda: CFUNCTYPE(c_int, c_int)(("abs", c), ((2, "x"),)))
modf = CFUNCTYPE(c_double, c_double, POINTER(c_double))(("modf", c), ((1, "x"), (2, "ip")))
show("out", lambda: modf(2.75))
show("out keyword", lambda: modf(x=-1.5))
show("out errcheck", lambda: (setattr(modf, "errcheck", lambda r, f, a: (r, a[1].value)), modf(3.25))[1])
modf2 = CFUNCTYPE(c_double, c_double, POINTER(c_double))(("modf", c), ((1, "x"), (3, "ip")))
show("in-out", lambda: (lambda d: (type(modf2(4.5, byref(d))).__name__, d.value))(c_double()))
show("in-out value", lambda: (lambda r: type(r).__name__)(modf2(4.5, byref(c_double()))))
out_void = CFUNCTYPE(c_int, c_void_p)(("abs", c), ((2, "p"),))
show("out c_void_p", lambda: out_void())

print("== by-value structures")


class DivT(Structure):
    _fields_ = [("quot", c_int), ("rem", c_int)]


class LDivT(Structure):
    _fields_ = [("quot", c_long), ("rem", c_long)]


c.div.restype = DivT
c.div.argtypes = [c_int, c_int]
c.ldiv.restype = LDivT
c.ldiv.argtypes = [c_long, c_long]
show("div", lambda: (lambda r: (type(r).__name__, r.quot, r.rem))(c.div(17, 5)))
show("ldiv", lambda: (lambda r: (r.quot, r.rem))(c.ldiv(-17, 5)))

print("== memory helpers through function types")
b = create_string_buffer(b"abcdef")
ints = (c_int * 2)(1, 2)
show("memset text", lambda: memset(b, "a", 1))
show("memset ok", lambda: (memset(b, 65, 2), b.value)[1])
show("cast(1, int)", lambda: cast(1, int))
show("cast(arr, c_int)", lambda: cast(ints, c_int))
show("cast(arr, 5)", lambda: cast(ints, 5))
show("cast('x', c_char_p)", lambda: cast("x", c_char_p) and "ok")
show("string_at(buf, -2)", lambda: string_at(b, -2))
show("string_at('x')", lambda: string_at(1.5))
show("wstring_at(1.5)", lambda: wstring_at(1.5))
if GE314:
    show("memoryview_at(buf, -1)", lambda: ctypes.memoryview_at(b, -1))
    show("memoryview_at(buf, 'x')", lambda: ctypes.memoryview_at(b, "x"))
    show("memoryview_at(1.5, 1)", lambda: ctypes.memoryview_at(1.5, 1))
    show("memoryview_at ok", lambda: bytes(ctypes.memoryview_at(b, 3)))

print("== keep-alive of converted parameters")


def strings(n):
    ok = 0
    for i in range(n):
        s = ("k%03d" % i) * 5
        if string_at(s.encode()) == s.encode() and wstring_at(s) == s and string_at(s.encode(), 4) == s[:4].encode():
            ok += 1
        if c.strlen(s.encode()) == len(s):
            ok += 1
        gc.collect()
    return ok


show("string_at/wstring_at/strlen with gc", lambda: strings(40))
show("wstring_at size", lambda: wstring_at(create_unicode_buffer("hello"), 3))

print("== pointers into bytes arguments, used after the call")
text = b"hello world, this is a test string of some length"


def churn():
    "collects, then allocates and frees many blocks of the size of text, so freed memory is reused"
    n = 0
    for fill in (b"Z", b"Y"):
        for _ in range(3):
            gc.collect()
        n += len([create_string_buffer(fill * len(text)) for _ in range(3000)])
    return n


def after_call(fn, *args):
    p = fn(*args)
    return string_at(p)[:20], churn()


strchr_p = c.strchr
strchr_p.restype = c_void_p
show("strchr c_char_p arg, c_void_p result", lambda: after_call(strchr_p, text, ord("w")))
c.memchr.argtypes = [c_void_p, c_int, c_size_t]
c.memchr.restype = c_void_p
show("memchr c_void_p arg", lambda: after_call(c.memchr, text, ord("t"), len(text)))
c.strpbrk.restype = c_void_p
show("strpbrk undeclared bytes arg", lambda: after_call(c.strpbrk, text, b"s"))


def strtod_end():
    s = b"1.25xyz and some more text after it"
    end = c_char_p()
    r = c.strtod(s, byref(end))
    n = churn()
    return r, end.value, n


show("strtod endptr after gc", strtod_end)


class FreshPointer:
    "_as_parameter_ is a new pointer each time: c_void_p.from_param's result must keep it alive"
    refs = []

    @property
    def _as_parameter_(self):
        p = ctypes.pointer(c_int(5))
        self.refs.append(weakref.ref(p))
        return p


def from_param_keeps():
    r = c_void_p.from_param(FreshPointer())
    for _ in range(3):
        gc.collect()
    p = FreshPointer.refs[-1]()
    return p is not None and p.contents.value


show("c_void_p.from_param(_as_parameter_ pointer) after gc", from_param_keeps)
