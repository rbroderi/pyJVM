"""N6 ticket 15: ctypes callbacks made from Python callables (CFUNCTYPE, WINFUNCTYPE, PYFUNCTYPE), called from C (qsort,
bsearch) and from Python, compared with the host CPython of the lane. No address, handle or library path is printed.
Every callback stays referenced in a variable until the C call that uses it has returned; a bytes object whose native copy
must outlive a call is held in a variable too."""
import gc
import os
import re
import sys
import warnings
import weakref
import ctypes
from ctypes import (CDLL, CFUNCTYPE, POINTER, PYFUNCTYPE, Structure, Union, c_bool, c_byte, c_char, c_char_p, c_double,
                    c_float, c_int, c_long, c_longlong, c_short, c_size_t, c_ubyte, c_uint, c_ulong, c_ulonglong,
                    c_ushort, c_void_p, c_wchar, c_wchar_p, cast, get_errno, pointer, py_object, set_errno, sizeof)

NT = os.name == "nt"
GE314 = sys.version_info >= (3, 14)
if NT:
    from ctypes import WINFUNCTYPE


def show(label, fn):
    try:
        r = fn()
    except BaseException as exc:
        r = "!%s: %s" % (type(exc).__name__, exc)
    print(label, "\t", r, flush=True)


c = CDLL("ucrtbase") if NT else CDLL(None)


def warned(fn):
    """(result, [(warning category, message)]) of fn()."""
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        r = fn()
    return r, [(x.category.__name__, str(x.message)) for x in w]


def qs(proto):
    """A fresh qsort function object whose last argument is a callback of type proto."""
    fn = c["qsort"]
    fn.argtypes = [c_void_p, c_size_t, c_size_t, proto]
    fn.restype = None
    return fn

cerr = CDLL("ucrtbase", use_errno=True) if NT else CDLL(None, use_errno=True)

captured = []


def hook(u):
    captured.append(u)


old_hook = sys.unraisablehook
sys.unraisablehook = hook  # every report of a failed callback is collected, none reaches stderr


def scrub(msg, *objs):
    """The message with the repr of each given object replaced by <name>, so the text proves which object it names."""
    for name, o in objs:
        msg = msg.replace(repr(o), "<%s>" % name)
    return re.sub(r"0x[0-9a-fA-F]{4,}", "0xADDR", msg)


def msg_of(u, *objs):
    return scrub(u.err_msg, *objs), type(u.exc_value).__name__, u.object is None


print("== qsort and bsearch with callbacks")
CMP = CFUNCTYPE(c_int, POINTER(c_int), POINTER(c_int))
calls = []


def cmp_(a, b):
    calls.append((type(a).__name__, type(b).__name__))
    return a[0] - b[0]


vals = (c_int * 6)(5, 2, 9, 1, 7, 3)
c.qsort.argtypes = [c_void_p, c_size_t, c_size_t, CMP]
c.qsort.restype = None
cb1 = CMP(cmp_)
show("qsort", lambda: (c.qsort(vals, len(vals), sizeof(c_int), cb1), list(vals), len(calls) > 0)[1:])
show("callback argument types", lambda: sorted(set(calls))[0])
cb2 = CMP(lambda a, b: b[0] - a[0])
show("qsort descending", lambda: (c.qsort(vals, len(vals), sizeof(c_int), cb2), list(vals))[1])
cb3 = cast(cb1, CMP)
show("qsort with cast of callback", lambda: (c.qsort(vals, 6, 4, cb3), list(vals))[1])
show("cast callback is same type", lambda: type(cb3) is CMP)
show("qsort with a plain function", lambda: c.qsort(vals, 6, 4, cmp_))
show("qsort with None", lambda: c.qsort(vals, 0, 4, None))
show("qsort with an int address", lambda: c.qsort(vals, 0, 4, cast(cb1, c_void_p).value))
CMPV = CFUNCTYPE(c_int, c_void_p, c_void_p)
seen = []


def cmpv(a, b):
    seen.append((type(a).__name__, a is not None))
    return c_int.from_address(a).value - c_int.from_address(b).value


cbv = CMPV(cmpv)
vals2 = (c_int * 5)(4, 8, 1, 9, 3)
show("qsort with c_void_p arguments", lambda: (qs(CMPV)(vals2, 5, 4, cbv), list(vals2), seen[0])[1:])
CMPS = CFUNCTYPE(c_int, POINTER(c_char_p), POINTER(c_char_p))
words = (c_char_p * 4)(b"pear", b"apple", b"fig", b"banana")
cbs = CMPS(lambda a, b: (a[0] > b[0]) - (a[0] < b[0]))
show("qsort of strings", lambda: (qs(CMPS)(words, 4, sizeof(c_char_p), cbs), list(words))[1])
c.bsearch.restype = c_void_p
c.bsearch.argtypes = [c_void_p, c_void_p, c_size_t, c_size_t, CMPV]
key = c_int(8)
show("bsearch hit", lambda: c.bsearch(pointer(key), vals2, 5, 4, cbv) is not None)
key2 = c_int(100)
show("bsearch miss", lambda: c.bsearch(pointer(key2), vals2, 5, 4, cbv))
show("callback result narrower than int", lambda: (qs(CMPV)(vals2, 5, 4, CMPV(lambda a, b: -1 if c_int.from_address(a).value > c_int.from_address(b).value else 1)), list(vals2))[1])
show("callback result is a ctypes instance", lambda: (qs(CMPV)(vals2, 5, 4, CMPV(lambda a, b: c_int(c_int.from_address(a).value - c_int.from_address(b).value))), "done")[1])
show("callback result is None for c_int", lambda: (qs(CMPV)(vals2, 5, 4, CMPV(lambda a, b: None)), "done")[1])
show("callback result is a float for c_int", lambda: (qs(CMPV)(vals2, 5, 4, CMPV(lambda a, b: 1.5)), "done")[1])

print("== callbacks called from Python")
for rt, val in ((c_byte, -3), (c_ubyte, 200), (c_short, -300), (c_ushort, 60000), (c_int, -70000), (c_uint, 4000000000),
                (c_longlong, -(2**40)), (c_ulonglong, 2**63 + 5), (c_float, 1.5), (c_double, -2.25), (c_bool, True),
                (c_char, b"q"), (c_wchar, "w"), (c_size_t, 12345), (c_void_p, 4096), (c_long, -5), (c_ulong, 7)):
    proto = CFUNCTYPE(rt, rt)
    show("round trip " + rt.__name__, lambda proto=proto, val=val: proto(lambda x: x)(val))
show("round trip c_char_p None", lambda: warned(lambda: CFUNCTYPE(c_char_p, c_char_p)(lambda x: x)(None)))
bs = b"hello"
show("round trip c_char_p", lambda: warned(lambda: CFUNCTYPE(c_char_p, c_char_p)(lambda x: x)(bs)))
show("round trip c_void_p None", lambda: CFUNCTYPE(c_void_p, c_void_p)(lambda x: x)(None))
show("c_void_p callback returns None", lambda: CFUNCTYPE(c_void_p)(lambda: None)())
show("c_void_p callback returns int", lambda: CFUNCTYPE(c_void_p)(lambda: 12)())
show("restype None", lambda: CFUNCTYPE(None, c_int)(lambda x: 5)(1))
show("many args", lambda: CFUNCTYPE(c_int, *([c_int] * 8))(lambda *a: sum(a))(1, 2, 3, 4, 5, 6, 7, 8))
show("mixed args", lambda: CFUNCTYPE(c_double, c_int, c_double, c_char, c_float)(lambda a, b, ch, f: a + b + ord(ch) + f)(1, 2.5, b"A", 0.5))
show("arg is pointer", lambda: CFUNCTYPE(c_int, POINTER(c_int))(lambda p: p[0] + p[1])((c_int * 2)(3, 4)))
show("arg is c_char_p", lambda: CFUNCTYPE(c_int, c_char_p)(lambda s: len(s))(bs))
types_seen = []
show("arg types seen", lambda: (CFUNCTYPE(c_int, c_int, c_double, c_char_p, c_void_p)(lambda *a: types_seen.append([type(x).__name__ for x in a]) or 0)(1, 2.0, bs, 5), types_seen[0])[1])


class MyInt(c_int):
    pass


class MyP(c_void_p):
    pass


sub_seen = []
show("arg of a simple subclass type", lambda: (CFUNCTYPE(c_int, MyInt)(lambda x: sub_seen.append(type(x).__name__) or 0)(MyInt(3)), sub_seen[0])[1])
show("arg of a simple subclass: value", lambda: CFUNCTYPE(c_int, MyInt)(lambda x: x.value)(4))
show("restype of a simple subclass type", lambda: type(CFUNCTYPE(MyInt, c_int)(lambda x: x)(5)).__name__)
show("restype of a simple subclass value", lambda: CFUNCTYPE(MyInt, c_int)(lambda x: x + 1)(5).value)
show("result too big wraps", lambda: CFUNCTYPE(c_byte, c_int)(lambda x: x)(300))
show("arguments of the wrong type", lambda: CFUNCTYPE(c_int, c_int)(lambda x: x)("a"))
show("arguments of the wrong type, pointer", lambda: CFUNCTYPE(c_int, POINTER(c_int))(lambda x: 1)(5))
show("too few arguments", lambda: CFUNCTYPE(c_int, c_int, c_int)(lambda x, y: x)(1))
show("too many arguments", lambda: CFUNCTYPE(c_int, c_int)(lambda x: x)(1, 2))
show("keyword arguments", lambda: CFUNCTYPE(c_int, c_int)(lambda x: x)(x=1))
show("callback with defaults", lambda: CFUNCTYPE(c_int, c_int)(lambda x, y=10: x + y)(1))


class Pt(Structure):
    _fields_ = [("x", c_int), ("y", c_int)]


pt_seen = []
show("structure by value argument", lambda: (CFUNCTYPE(c_int, Pt)(lambda p: pt_seen.append((type(p).__name__, p.x + p.y)) or 0)(Pt(3, 4)), pt_seen[0])[1])
show("structure by value result", lambda: (lambda r: (type(r).__name__, r.x, r.y))(CFUNCTYPE(Pt, c_int)(lambda n: Pt(n, n + 1))(5)))
show("structure result from a tuple", lambda: (lambda r: (r.x, r.y))(CFUNCTYPE(Pt)(lambda: (7, 8))()))
show("pointer result", lambda: CFUNCTYPE(POINTER(c_int), POINTER(c_int))(lambda p: p)(pointer(c_int(6)))[0])
show("pointer result None", lambda: CFUNCTYPE(POINTER(c_int))(lambda: None)())
iarr = (c_int * 3)(1, 2, 3)
show("pointer argument is a copy that survives", lambda: [CFUNCTYPE(c_int, POINTER(c_int))(lambda p: p[1])(iarr), list(iarr)])
saved = []
CFUNCTYPE(None, POINTER(c_int))(lambda p: saved.append(p))(iarr)
show("pointer argument used after the call", lambda: (saved[0][0], saved[0][2]))

print("== callbacks called through their code address (the C-called path)")


keep_cbs = []  # every callback made for a via_c row stays referenced for the rest of the run


def via_c(cb):
    """A function object over the callback's code address: calling it goes through the native trampoline."""
    keep_cbs.append(cb)
    return type(cb)(cast(cb, c_void_p).value)


show("via C: int", lambda: via_c(CFUNCTYPE(c_int, c_int)(lambda x: x * 2))(21))
show("via C: negative short", lambda: via_c(CFUNCTYPE(c_short, c_short)(lambda x: x - 1))(-300))
show("via C: unsigned long long", lambda: via_c(CFUNCTYPE(c_ulonglong, c_ulonglong)(lambda x: x + 1))(2**63))
show("via C: double", lambda: via_c(CFUNCTYPE(c_double, c_double, c_int)(lambda x, n: x * n))(1.25, 4))
show("via C: float", lambda: via_c(CFUNCTYPE(c_float, c_float)(lambda x: x / 2))(3.0))
show("via C: bool", lambda: via_c(CFUNCTYPE(c_bool, c_bool)(lambda x: not x))(True))
show("via C: char", lambda: via_c(CFUNCTYPE(c_char, c_char)(lambda x: x.upper()))(b"q"))
show("via C: restype None", lambda: via_c(CFUNCTYPE(None, c_int)(lambda x: 5))(1))
show("via C: c_void_p result None", lambda: via_c(CFUNCTYPE(c_void_p)(lambda: None))())
show("via C: c_void_p result int", lambda: via_c(CFUNCTYPE(c_void_p)(lambda: 12))())
show("via C: c_void_p argument None", lambda: via_c(CFUNCTYPE(c_void_p, c_void_p)(lambda x: x))(None))
show("via C: c_void_p argument", lambda: via_c(CFUNCTYPE(c_void_p, c_void_p)(lambda x: x))(4096))
class ViaInt(c_int):
    pass


class ViaDbl(c_double):
    pass


vc_ws = "wide"
show("via C: c_char_p result", lambda: warned(lambda: via_c(CFUNCTYPE(c_char_p)(lambda b=bs: b))()))
show("via C: c_wchar_p result", lambda: warned(lambda: via_c(CFUNCTYPE(c_wchar_p)(lambda w=vc_ws: w))()))
show("via C: c_char_p result None", lambda: warned(lambda: via_c(CFUNCTYPE(c_char_p)(lambda: None))()))
show("via C: c_wchar_p result None", lambda: warned(lambda: via_c(CFUNCTYPE(c_wchar_p)(lambda: None))()))
show("via C: c_wchar", lambda: via_c(CFUNCTYPE(c_wchar, c_wchar)(lambda x: x.upper()))("w"))
show("via C: c_bool result 0", lambda: via_c(CFUNCTYPE(c_bool)(lambda: 0))())
show("via C: c_float result int", lambda: via_c(CFUNCTYPE(c_float)(lambda: 2))())
show("via C: c_double result int", lambda: via_c(CFUNCTYPE(c_double)(lambda: 3))())
show("via C: simple subclass result", lambda: (lambda r: (type(r).__name__, r.value))(via_c(CFUNCTYPE(ViaInt)(lambda: 5))()))
show("via C: simple subclass double result", lambda: (lambda r: (type(r).__name__, r.value))(via_c(CFUNCTYPE(ViaDbl)(lambda: 2.5))()))
# a failed callback gives a zeroed result of the restype's type (only the type is shown: the value of a failed result is
# not defined on every lane)
for vc_rt in (c_int, c_double, c_float, c_bool, ViaInt, ViaDbl, c_char):  # c_wchar: Linux CPython gives an unconvertible character
    show("failed callback result type, raising: " + vc_rt.__name__, lambda vc_rt=vc_rt: type(CFUNCTYPE(vc_rt)(lambda: 1 / 0)()).__name__)
    show("failed callback result type, bad result: " + vc_rt.__name__, lambda vc_rt=vc_rt: type(CFUNCTYPE(vc_rt)(lambda: object())()).__name__)
captured.clear()
via_seen = []
show("via C: argument types", lambda: (via_c(CFUNCTYPE(c_int, c_int, c_double, c_char_p, c_void_p)(lambda *a: via_seen.append([type(x).__name__ for x in a]) or 0))(1, 2.0, bs, 5), via_seen[0])[1])
show("via C: c_char_p argument", lambda: via_c(CFUNCTYPE(c_int, c_char_p)(lambda s: len(s)))(bs))
via_pt = []
show("via C: structure by value argument", lambda: (via_c(CFUNCTYPE(c_int, Pt)(lambda p: via_pt.append((type(p).__name__, p.x, p.y)) or 0))(Pt(3, 4)), via_pt[0])[1])
show("via C: structure argument is a copy", lambda: (via_c(CFUNCTYPE(None, Pt)(lambda p: via_pt.append(p)))(Pt(5, 6)), (via_pt[-1].x, via_pt[-1].y))[1])
show("via C: pointer argument", lambda: via_c(CFUNCTYPE(c_int, POINTER(c_int))(lambda p: p[0] + p[1]))((c_int * 2)(3, 4)))
via_saved = []
via_arr = (c_int * 3)(7, 8, 9)
show("via C: pointer argument used after the call", lambda: (via_c(CFUNCTYPE(None, POINTER(c_int))(lambda p: via_saved.append(p)))(via_arr), gc.collect(), (via_saved[0][0], via_saved[0][2]))[2])
show("via C: void pointer argument of a subclass type", lambda: via_c(CFUNCTYPE(c_int, MyP)(lambda p: type(p).__name__ == "MyP"))(MyP(5)))
show("via C: many arguments", lambda: via_c(CFUNCTYPE(c_int, *([c_int] * 8))(lambda *a: sum(a)))(1, 2, 3, 4, 5, 6, 7, 8))
show("via C: mixed arguments", lambda: via_c(CFUNCTYPE(c_double, c_int, c_double, c_char, c_float)(lambda a, b, ch, f: a + b + ord(ch) + f))(1, 2.5, b"A", 0.5))
if NT:
    show("via C: WINFUNCTYPE", lambda: via_c(WINFUNCTYPE(c_int, c_int, c_int)(lambda a, b: a - b))(10, 3))
captured.clear()
vc_boom = lambda x: 1 / 0
show("via C: exception is reported, not raised", lambda: (via_c(CFUNCTYPE(None, c_int)(vc_boom))(1), msg_of(captured[-1], ("vc_boom", vc_boom)))[1])
vc_res = lambda x: "text"
show("via C: bad result is reported", lambda: (via_c(CFUNCTYPE(c_int, c_int)(vc_res))(1) and None, msg_of(captured[-1], ("vc_res", vc_res)))[1])
vc_exit = lambda x: sys.exit(5)
show("via C: SystemExit is reported", lambda: (via_c(CFUNCTYPE(None, c_int)(vc_exit))(1), msg_of(captured[-1], ("vc_exit", vc_exit)))[1])
show("via C: use_errno", lambda: (set_errno(31), via_c(CFUNCTYPE(c_int, use_errno=True)(lambda: get_errno()))(), get_errno())[1:])

print("== callback identity and shape")
f = CMP(cmp_)
show("bool(f)", lambda: bool(f))
show("type(f).__name__", lambda: type(f).__name__)
show("type(f) is CMP", lambda: type(f) is CMP)
show("CMP.__mro__ names", lambda: [t.__name__ for t in CMP.__mro__])
show("CFUNCTYPE cache", lambda: CMP is CFUNCTYPE(c_int, POINTER(c_int), POINTER(c_int)))
show("CFUNCTYPE cache with flags", lambda: CFUNCTYPE(c_int, use_errno=True) is CFUNCTYPE(c_int, use_errno=True))
show("CFUNCTYPE flags differ", lambda: CFUNCTYPE(c_int, use_errno=True) is not CFUNCTYPE(c_int))
show("CFUNCTYPE bad flag", lambda: CFUNCTYPE(c_int, bogus=True))
show("CFUNCTYPE bad restype", lambda: CFUNCTYPE(5))
show("CFUNCTYPE bad argtype", lambda: CFUNCTYPE(c_int, 5))
show("_argtypes_/_restype_", lambda: (CMP._argtypes_ == (POINTER(c_int), POINTER(c_int)), CMP._restype_ is c_int))
show("_flags_ cdecl", lambda: CFUNCTYPE(c_int)._flags_ & 1)
show("address nonzero", lambda: cast(f, c_void_p).value > 0)
show("two callbacks differ", lambda: cast(CMP(cmp_), c_void_p).value != cast(CMP(cmp_), c_void_p).value or "same")
show("sizeof", lambda: sizeof(f) == sizeof(c_void_p))
show("callable required", lambda: type(CMP(5)).__name__)
show("callable required, str", lambda: CMP("x"))
show("two arguments", lambda: CMP(cmp_, 1))
show("no argument", lambda: bool(CMP()))
show("wrong arg count to proto", lambda: CMP(cmp_)(1))
show("from address", lambda: CMP(cast(f, c_void_p).value)(pointer(c_int(5)), pointer(c_int(2))))
show("from address, restype", lambda: CMP(cast(f, c_void_p).value).restype is None)
show("same code address after cast", lambda: cast(cast(f, c_void_p), CMP)(pointer(c_int(9)), pointer(c_int(4))))
show("argtypes attribute", lambda: f.argtypes == (POINTER(c_int), POINTER(c_int)))
show("restype attribute", lambda: f.restype is c_int)
show("set restype on a callback", lambda: (setattr(f, "restype", c_long), f.restype is c_long, setattr(f, "restype", c_int))[1])
show("PYFUNCTYPE cache", lambda: PYFUNCTYPE(c_int) is PYFUNCTYPE(c_int))
show("PYFUNCTYPE flags", lambda: PYFUNCTYPE(c_int)._flags_ & 4 != 0)
show("PYFUNCTYPE callback", lambda: PYFUNCTYPE(c_int, c_int)(lambda x: x * 2)(21))
show("PYFUNCTYPE py_object", lambda: PYFUNCTYPE(py_object, py_object)(lambda x: [x])(5))
show("CFUNCTYPE py_object", lambda: CFUNCTYPE(py_object, py_object)(lambda x: [x])(5))

print("== callback exceptions")
captured.clear()


def boom(x):
    raise ValueError("boom")


try:
    CBX = CFUNCTYPE(None, c_int)
    cbx = CBX(boom)
    show("raising callback runs", lambda: (cbx(1), len(captured))[1])
    show("unraisable message", lambda: msg_of(captured[-1], ("boom", boom)))
    show("unraisable names the user's callable", lambda: repr(boom) in captured[-1].err_msg)
    show("unraisable exception text", lambda: str(captured[-1].exc_value))
    show("unraisable traceback", lambda: captured[-1].exc_traceback is not None)
    pyf = lambda: 1 / 0
    show("PYFUNCTYPE callback exception is reported", lambda: (PYFUNCTYPE(c_int)(pyf)(), msg_of(captured[-1], ("pyf", pyf)))[1])
    lam = lambda x: "notint"
    show("result conversion failure", lambda: (CFUNCTYPE(c_int, c_int)(lam)(1), msg_of(captured[-1], ("lam", lam)))[1])
    show("result conversion exc type", lambda: captured[-1].exc_type.__name__)
    n = len(captured)
    div = lambda a, b: 1 / 0
    cbd = CMP(div)
    show("raising in a qsort callback keeps going", lambda: (c.qsort(vals, 6, 4, cbd), len(captured) - n >= 1)[1])
    show("qsort callback message", lambda: msg_of(captured[-1], ("div", div)))
    show("qsort callback exception type", lambda: type(captured[-1].exc_value).__name__)
    n = len(captured)

    def bad_result(a, b):
        return "x"

    cbb = CMP(bad_result)
    show("bad result in a qsort callback", lambda: (c.qsort(vals, 6, 4, cbb), len(captured) - n >= 1)[1])
    show("bad result message", lambda: msg_of(captured[-1], ("bad_result", bad_result)))
    show("bad result exception type", lambda: type(captured[-1].exc_value).__name__)
    n = len(captured)
    cbk = CMP(lambda a, b: (_ for _ in ()).throw(KeyboardInterrupt()))
    show("KeyboardInterrupt in a callback", lambda: (c.qsort(vals, 6, 4, cbk), len(captured) - n >= 1, type(captured[-1].exc_value).__name__)[1:])

    # SystemExit: reported, never ends the process (probe E rows)
    def sysexit_cmp(a, b):
        raise SystemExit(4)

    n = len(captured)
    cbse = CMP(sysexit_cmp)
    show("SystemExit in a C-called callback", lambda: (c.qsort(vals, 6, 4, cbse), "returned", len(captured) - n > 0)[1:])
    show("SystemExit in a C-called callback, message", lambda: msg_of(captured[-1], ("sysexit_cmp", sysexit_cmp)))
    show("SystemExit in a C-called callback, type", lambda: type(captured[-1].exc_value).__name__)
    show("SystemExit in a C-called callback, code", lambda: captured[-1].exc_value.code)

    def sysexit(x):
        raise SystemExit(3)

    n = len(captured)
    cbse2 = CFUNCTYPE(None, c_int)(sysexit)
    show("SystemExit in a Python-called callback", lambda: cbse2(1))
    show("SystemExit in a Python-called callback, reported", lambda: len(captured) - n)
    show("SystemExit in a Python-called callback, message", lambda: msg_of(captured[-1], ("sysexit", sysexit)))
    show("SystemExit in a Python-called callback, type", lambda: type(captured[-1].exc_value).__name__)
    show("process alive after SystemExit", lambda: "alive")
    # an exception raised for a bad argument conversion is raised to the caller, not reported
    n = len(captured)
    show("argument conversion error is raised", lambda: CFUNCTYPE(None, c_int)(lambda x: None)("a"))
    show("argument conversion error is not reported", lambda: len(captured) - n)
finally:
    sys.unraisablehook = old_hook

print("== callbacks and errno")
CBE = CFUNCTYPE(c_int, POINTER(c_int), POINTER(c_int), use_errno=True)
inside = []


def cmp_errno(a, b):
    inside.append(get_errno())
    set_errno(77)
    return a[0] - b[0]


cberr = CBE(cmp_errno)
cerr.qsort.argtypes = [c_void_p, c_size_t, c_size_t, CBE]
cerr.qsort.restype = None
vals3 = (c_int * 3)(3, 1, 2)
set_errno(41)
show("errno seen inside a use_errno callback", lambda: (cerr.qsort(vals3, 3, 4, cberr), inside[0])[1])
show("errno after the call", lambda: get_errno())
show("sorted", lambda: list(vals3))
CBN = CFUNCTYPE(c_int, c_int, use_errno=True)


def seterr(x):
    set_errno(x)
    return get_errno()


show("errno set inside a Python-called callback", lambda: (CBN(seterr)(9), get_errno())[0])
show("errno flag cache", lambda: CBN is CFUNCTYPE(c_int, c_int, use_errno=True))
if NT:
    from ctypes import get_last_error, set_last_error
    CBL = WINFUNCTYPE(c_int, c_int, use_last_error=True)
    show("last error inside a Python-called callback", lambda: CBL(lambda x: (set_last_error(x), get_last_error())[1])(11))

print("== callbacks as structure fields and as arguments")
CB1 = CFUNCTYPE(c_int, c_int)


class WithCb(Structure):
    _fields_ = [("cb", CB1), ("n", c_int)]


w = WithCb(CB1(lambda x: x * 2), 5)
show("field call", lambda: w.cb(21))
show("field type", lambda: type(w.cb).__name__)
show("field bool", lambda: bool(w.cb))
show("empty field bool", lambda: bool(WithCb().cb))
show("field assignment", lambda: (setattr(w, "cb", CB1(lambda x: x + 1)), w.cb(1))[1])
show("field assigned a plain function", lambda: setattr(w, "cb", lambda x: x))
show("field assigned None", lambda: (setattr(w, "cb", None), bool(w.cb))[1])
show("field assigned an int", lambda: (setattr(w, "cb", 0), bool(w.cb))[1])
show("field assigned a wrong callback type", lambda: setattr(w, "cb", CFUNCTYPE(c_int, c_double)(lambda x: 1)))
show("structure initialised with a function", lambda: WithCb(lambda x: x, 1))
cbs0 = CB1(lambda x: x + 100)
w2 = WithCb(cbs0, 2)
show("field shares the code address", lambda: cast(w2.cb, c_void_p).value == cast(cbs0, c_void_p).value)
show("field read twice", lambda: (w2.cb(1), w2.cb(2)))
show("field survives gc", lambda: (gc.collect(), w2.cb(3))[1])


class WithCbArr(Structure):
    _fields_ = [("cbs", CB1 * 2)]


wa = WithCbArr()
wa.cbs[0] = CB1(lambda x: x + 1)
wa.cbs[1] = CB1(lambda x: x + 2)
show("array of callbacks", lambda: (wa.cbs[0](10), wa.cbs[1](10)))


class UCb(Union):
    _fields_ = [("cb", CB1), ("p", c_void_p)]


u = UCb()
u.cb = CB1(lambda x: -x)
show("union field", lambda: (u.cb(4), u.p is not None))
show("callback in argtypes: wrong object", lambda: setattr(c.qsort, "argtypes", [c_void_p, c_size_t, c_size_t, CMP]) or c.qsort(vals, 0, 4, CB1(lambda x: x)))
show("callback as in-arg through a function pointer", lambda: CFUNCTYPE(c_int, CB1, c_int)(lambda g, v: g(v))(CB1(lambda x: x + 7), 3))
show("callback created inside a callback", lambda: CFUNCTYPE(c_int, c_int)(lambda v: CB1(lambda x, v=v: x + v)(1))(10))

print("== lifetime")
show("weakref to a callback", lambda: weakref.ref(CMP(cmp_)) is not None)
show("gc keeps a registered callback", lambda: (gc.collect(), cb1(pointer(c_int(2)), pointer(c_int(1))))[1])
holder = [CMP(cmp_) for _ in range(20)]
show("many callbacks", lambda: sum(h(pointer(c_int(i)), pointer(c_int(0))) for i, h in enumerate(holder)))
del holder
gc.collect()
show("after dropping many", lambda: "ok")
show("the callable stays alive with its callback", lambda: (lambda g, cbl: (cbl(1), gc.collect(), cbl(2))[2])(None, CB1((lambda k: (lambda x, k=k: x + k))(5))))
show("callback calling its own proto", lambda: (lambda: CB1(lambda x: x)(1))())


def deep(n):
    return CB1(lambda x: deep_cb(x))(n)


def deep_cb(x):
    return x if x <= 0 else deep(x - 1) + 1


show("nested callbacks through Python", lambda: deep(20))

print("== OS-specific")
if NT:
    show("WINFUNCTYPE callback", lambda: WINFUNCTYPE(c_int, c_int)(lambda x: x + 1)(4))
    show("WINFUNCTYPE is not CFUNCTYPE", lambda: WINFUNCTYPE(c_int, c_int) is not CFUNCTYPE(c_int, c_int))
    show("WINFUNCTYPE cache", lambda: WINFUNCTYPE(c_int, c_int) is WINFUNCTYPE(c_int, c_int))
    show("WINFUNCTYPE flags", lambda: WINFUNCTYPE(c_int)._flags_ & 0x3)
    show("WINFUNCTYPE structure by value", lambda: WINFUNCTYPE(c_int, Pt)(lambda p: p.x * p.y)(Pt(6, 7)))
    show("WINFUNCTYPE too many arguments", lambda: WINFUNCTYPE(c_int, c_int)(lambda x: x)(1, 2))
else:
    show("WINFUNCTYPE absent", lambda: hasattr(ctypes, "WINFUNCTYPE"))


def _util():
    import ctypes.util
    return ctypes.util


def _dllist():
    import ctypes.util
    if not GE314:
        return "lane<3.14: dllist is %s" % ("present" if hasattr(ctypes.util, "dllist") else "absent")
    names = ctypes.util.dllist()
    return (isinstance(names, list), all(isinstance(x, str) for x in names), len(names) > 0)


show("dllist", _dllist)
show("dllist has the C library", lambda: any(("ucrtbase" if NT else "libc") in os.path.basename(n).lower() for n in _util().dllist()) if GE314 else "lane<3.14")
if GE314 and not NT:
    show("dllist is also _ctypes.dllist", lambda: _util().dllist is __import__("_ctypes").dllist)
    show("dllist takes no arguments", lambda: __import__("_ctypes").dllist(1))
    show("dllist takes no keywords", lambda: __import__("_ctypes").dllist(a=1))
    show("dllist lists the main program first", lambda: _util().dllist()[0])
    show("dllist is stable", lambda: _util().dllist() == _util().dllist())
    show("dllist after loading a library", lambda: (lambda before: (CDLL("libm.so.6"), len(_util().dllist()) >= len(before))[1])(_util().dllist()))
