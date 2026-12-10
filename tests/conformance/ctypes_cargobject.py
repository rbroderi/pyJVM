"""Q1 T1 (P3): CPython's one CArgObject class (byref and the from_param results), compared with the host CPython of the lane.
Built from work q1 probe_carg.py and the two expression files. No address or id is printed: addresses are compared, and
any 0x... left in a text is masked. The rows that crash CPython (Structure / CFUNCTYPE .from_param of a CArgObject) are in
tests/test_ctypes_pyjvm.py instead."""
import collections.abc
import copy
import gc
import os
import pickle
import re
import sys
import weakref

import ctypes
import _ctypes
from ctypes import (CDLL, CFUNCTYPE, POINTER, Structure, addressof, alignment, byref, c_bool, c_byte, c_char, c_char_p,
                    c_double, c_float, c_int, c_long, c_longlong, c_short, c_size_t, c_ssize_t, c_ubyte, c_uint, c_ulong,
                    c_ulonglong, c_ushort, c_void_p, c_wchar, c_wchar_p, cast, create_string_buffer, memmove, pointer,
                    py_object, resize, sizeof, string_at)

print("os", os.name)
GE314 = sys.version_info >= (3, 14)
_ADDR = re.compile(r"0x[0-9a-fA-F]+")


def show(label, fn):
    try:
        result = fn()
    except BaseException as exc:  # the case records every outcome
        print("%s\t!%s: %s" % (label, type(exc).__name__, _ADDR.sub("0xADDR", str(exc))))
        return
    print("%s\t%s" % (label, _ADDR.sub("0xADDR", ascii(result))))


def raises(fn):
    "only the exception type: the runtime's own __dict__ / weakref / memoryview texts name the type without its module"
    try:
        fn()
    except Exception as exc:
        return type(exc).__name__
    return "no exception"


def ptext(p):
    "C's %p in a cparam repr (glibc prints NULL as (nil))"
    if p == 0 and os.name != "nt":
        return "0x(nil)"
    return ("0x%016X" if os.name == "nt" else "0x%x") % p


A = type(byref(c_int(0)))
x = c_int(5)
bx = byref(x)
px = pointer(x)
s = b"hello"
arr = (c_int * 3)()
LP = POINTER(c_int)


class S(Structure):
    _fields_ = [("a", c_int)]


class SP(Structure):
    _fields_ = [("p", POINTER(c_int)), ("v", c_void_p), ("i", c_int)]


class MyInt(c_int):
    pass


mi = MyInt(3)
fn = CFUNCTYPE(None)(lambda: None)

print("== the class")
show("names", lambda: (A.__name__, A.__qualname__, A.__module__, A.__mro__ == (A, object), type(A) is type))
show("str(A)", lambda: str(A))
show("_ctypes names", lambda: [k for k in vars(_ctypes) if "Arg" in k and not k.startswith("_")])
show("ctypes._CArgObject", lambda: getattr(ctypes, "_CArgObject", None) is A)
show("_obj in dir(A)", lambda: "_obj" in dir(A))
show("A.__doc__", lambda: A.__doc__ is None or A.__doc__ == "")
show("A()", lambda: A())
show("subclass", lambda: type("Sub", (A,), {}))

print("== instances")
show("_obj is x", lambda: bx._obj is x)
show("set _obj", lambda: setattr(bx, "_obj", 3))
show("del _obj", lambda: delattr(bx, "_obj"))
show("set other", lambda: setattr(bx, "foo", 3))
show("get other", lambda: bx.foo)
show("__dict__", lambda: raises(lambda: bx.__dict__))
show("hash", lambda: isinstance(hash(bx), int))
show("eq", lambda: (bx == bx, bx == byref(x), bx != byref(x)))
show("cparam eq", lambda: c_int.from_param(1) == c_int.from_param(1))
show("bool", lambda: (bool(bx), bool(c_int.from_param(0))))
show("isinstance _CData", lambda: isinstance(bx, _ctypes._SimpleCData.__mro__[1]))
show("pickle", lambda: pickle.dumps(bx))
show("copy", lambda: copy.copy(bx))
show("deepcopy", lambda: copy.deepcopy(bx))
show("weakref", lambda: raises(lambda: weakref.ref(bx)))
show("memoryview", lambda: raises(lambda: memoryview(bx)))
show("del other", lambda: delattr(bx, "foo"))
show("contents", lambda: bx.contents)
show("value", lambda: bx.value)
show("cparam value", lambda: c_int.from_param(1).value)
show("char_p cparam value", lambda: c_char_p.from_param(s).value)
# no item, iteration or len() protocol (the runtime's own texts name the type without its module: types only)
show("iter", lambda: raises(lambda: iter(bx)))
show("list", lambda: raises(lambda: list(bx)))
show("star", lambda: raises(lambda: [*bx]))
show("in", lambda: raises(lambda: 1 in bx))
show("reversed", lambda: raises(lambda: reversed(bx)))
show("b[0]", lambda: raises(lambda: bx[0]))
show("len", lambda: raises(lambda: len(bx)))
# (Hashable is left out: pyJVM says False, CPython True, though hash() works; __slots__ shows: PATCHES.md)
show("ABCs", lambda: [n for n in ("Iterable", "Sized", "Container", "Sequence", "Reversible", "Collection")
                      if isinstance(bx, getattr(collections.abc, n))])
show("dunders", lambda: [d for d in ("__getattr__", "__len__", "__iter__", "__getitem__", "__bool__", "__contains__",
                                     "__setitem__", "__weakref__", "__dict__") if hasattr(bx, d)])
show("__class__ = class", lambda: setattr(bx, "__class__", S))
show("__class__ = int", lambda: setattr(bx, "__class__", 1))
show("del __class__", lambda: delattr(bx, "__class__"))
show("set __doc__", lambda: setattr(bx, "__doc__", 1))
show("del __repr__", lambda: delattr(bx, "__repr__"))

print("== functions given a CArgObject")
show("sizeof", lambda: sizeof(bx))
show("alignment", lambda: alignment(bx))
show("addressof", lambda: addressof(bx))
show("addressof cparam", lambda: addressof(c_int.from_param(1)))
show("byref(byref)", lambda: byref(bx))
show("byref(cparam)", lambda: byref(c_int.from_param(1)))
show("pointer(byref)", lambda: pointer(bx))
show("pointer(cparam)", lambda: pointer(c_int.from_param(1)))
show("resize", lambda: resize(bx, 8))
show("sizeof cparam", lambda: sizeof(c_int.from_param(1)))

print("== byref")
show("repr", lambda: repr(bx) == "<cparam 'P' (%s)>" % ptext(addressof(x)))
show("repr off", lambda: repr(byref(x, 4)) == "<cparam 'P' (%s)>" % ptext(addressof(x) + 4))
show("repr neg off", lambda: repr(byref(x, -4)) == "<cparam 'P' (%s)>" % ptext(addressof(x) - 4))
show("off True", lambda: repr(byref(x, True)) == "<cparam 'P' (%s)>" % ptext(addressof(x) + 1))
show("off _obj", lambda: byref(x, 4)._obj is x)
show("off float", lambda: byref(x, 1.5))
show("off str", lambda: byref(x, "a"))
show("off kw", lambda: byref(x, offset=1))
show("no args", lambda: byref())
show("three args", lambda: byref(x, 1, 2))
show("byref(1)", lambda: byref(1))
show("byref(None)", lambda: byref(None))
show("byref(c_int)", lambda: byref(c_int))
for _off in (2**70, -2**70, 2**63, -2**63 - 1, sys.maxsize):  # 3.14+: OverflowError beyond Py_ssize_t; 3.13 clamps
    show("off %d" % _off, lambda o=_off: (cast(byref(x, o), c_void_p).value - addressof(x)) % 2**64)
show("cast off", lambda: cast(byref(x, 4), c_void_p).value - cast(byref(x), c_void_p).value)
show("struct", lambda: type(byref(S())) is A)
show("array", lambda: (type(byref(arr)) is A, byref(arr)._obj is arr))
show("ptr", lambda: (type(byref(px)) is A, byref(px)._obj is px))
show("func", lambda: type(byref(CFUNCTYPE(None)())) is A)
show("charp", lambda: type(byref(c_char_p(b"x"))) is A)
show("MyInt", lambda: (type(byref(mi)) is A, byref(mi)._obj is mi))

print("== from_param of the simple types")
for t in [c_byte, c_ubyte, c_short, c_ushort, c_int, c_uint, c_long, c_ulong, c_longlong, c_ulonglong,
          c_float, c_double, ctypes.c_longdouble, c_bool, c_char, c_wchar]:
    arg = {c_char: b"a", c_wchar: "a", c_bool: True}.get(t, 0)
    show(t.__name__, lambda t=t, arg=arg: (lambda r: (type(r) is A, repr(r)[:12], r._obj))(t.from_param(arg)))
    inst = t(arg)
    show(t.__name__ + " inst", lambda t=t, inst=inst: t.from_param(inst) is inst)
show("c_int(MyInt inst)", lambda: c_int.from_param(mi) is mi)
show("MyInt(c_int inst)", lambda: MyInt.from_param(c_int(3)))
show("MyInt(3)", lambda: (lambda r: (type(r) is A, repr(r), r._obj))(MyInt.from_param(3)))
show("c_int(c_long inst)", lambda: c_int.from_param(c_long(3)) is not None)
show("c_int(3) _obj", lambda: c_int.from_param(3)._obj)
show("c_double(1.5) _obj", lambda: c_double.from_param(1.5)._obj)
show("c_double(1.5) repr", lambda: repr(c_double.from_param(1.5)))
show("c_float(0.5) repr", lambda: repr(c_float.from_param(0.5)))
show("c_int(None)", lambda: c_int.from_param(None))
show("c_int('x')", lambda: c_int.from_param("x"))
show("c_int(2**40)", lambda: repr(c_int.from_param(2**40)))
show("c_int(-1)", lambda: repr(c_int.from_param(-1)))
show("c_uint(2**32-1)", lambda: repr(c_uint.from_param(2**32 - 1)))
show("c_int(1.5)", lambda: c_int.from_param(1.5))


class AP:
    _as_parameter_ = 7


class AP2:
    _as_parameter_ = c_int(9)


show("c_int(AP)", lambda: (lambda r: (type(r) is A, repr(r), r._obj))(c_int.from_param(AP())))
show("c_int(AP2)", lambda: c_int.from_param(AP2()) is AP2._as_parameter_)
show("c_int be(3)", lambda: (type(c_int.__ctype_be__.from_param(3)) is A, repr(c_int.__ctype_be__.from_param(3))))
def _py_object_row():
    v = []
    r = py_object.from_param(v)
    return type(r) is A, repr(r)[:12], r._obj is v


show("py_object", _py_object_row)
show("py_object(None)", lambda: (lambda r: (repr(r)[:12], r._obj))(py_object.from_param(None)))
show("py_object inst", lambda: (lambda p: py_object.from_param(p) is p)(py_object(3)))
show("reprs", lambda: [repr(t.from_param(v))[:12] for t, v in [(c_bool, True), (c_wchar, "a"), (c_char, 0),
                                                                  (c_char, b"'"), (c_size_t, 3), (c_ssize_t, -3),
                                                                  (ctypes.c_int8, 1), (ctypes.c_uint64, 2**64 - 1),
                                                                  (c_long, -1), (c_ulong, 2**32 - 1)]])
show("c_char reprs", lambda: [repr(c_char.from_param(v)) for v in (b"a", b"'", b"\\", b"\x00", b"\x7f", 65)])

print("== c_char_p and c_wchar_p")
show("bytes", lambda: (lambda r: (type(r) is A, r._obj is s, repr(r)[:11]))(c_char_p.from_param(s)))
show("None", lambda: c_char_p.from_param(None))
cp = c_char_p(b"x")
show("inst", lambda: c_char_p.from_param(cp) is cp)
show("wchar_p inst", lambda: c_char_p.from_param(c_wchar_p("x")))
show("void_p inst", lambda: c_char_p.from_param(c_void_p(1)))
buf = create_string_buffer(4)
show("array", lambda: c_char_p.from_param(buf) is buf)
show("pointer(c_char)", lambda: (lambda p: c_char_p.from_param(p) is p)(pointer(c_char(b"a"))))
show("pointer(c_byte)", lambda: c_char_p.from_param(pointer(c_byte(1))))
show("c_byte array", lambda: c_char_p.from_param((c_byte * 2)()))
show("c_ubyte array", lambda: c_char_p.from_param((c_ubyte * 2)()))
show("c_wchar array", lambda: c_char_p.from_param((c_wchar * 2)()))
CC = type("CC", (c_char,), {})
show("subclass array", lambda: (lambda a: c_char_p.from_param(a) is a)((CC * 2)()))
show("byref(c_char)", lambda: (lambda r: c_char_p.from_param(r) is r)(byref(c_char(b"a"))))
show("byref(CC)", lambda: (lambda r: c_char_p.from_param(r) is r)(byref(CC(b"a"))))
show("byref(c_int)", lambda: c_char_p.from_param(byref(c_int(1))))
show("byref(c_byte)", lambda: c_char_p.from_param(byref(c_byte(1))))
show("byref(c_ubyte)", lambda: c_char_p.from_param(byref(c_ubyte(1))))
show("byref(char array)", lambda: c_char_p.from_param(byref(create_string_buffer(2))))
show("int", lambda: c_char_p.from_param(3))
show("str", lambda: c_char_p.from_param("x"))
show("bytearray", lambda: c_char_p.from_param(bytearray(b"x")))
CP = type("CP", (c_char_p,), {})
show("subclass refuses c_char_p", lambda: CP.from_param(c_char_p(b"x")))
show("subclass bytes", lambda: (type(CP.from_param(b"x")) is A, CP.from_param(CP(b"x")) is not None))
show("subclass inst", lambda: c_char_p.from_param(CP(b"x")) is not None)
show("as_parameter bytes", lambda: repr(c_char_p.from_param(type("APB", (), {"_as_parameter_": b"xyz"})()))[:11])
show("cparam z", lambda: c_char_p.from_param(c_char_p.from_param(s)))
show("cparam P", lambda: c_char_p.from_param(c_void_p.from_param(1)))
show("cparam i", lambda: c_char_p.from_param(c_int.from_param(1)))
show("wchar_p str", lambda: (lambda r: (type(r) is A, r._obj is not None, repr(r)[:11]))(c_wchar_p.from_param("hi")))
show("wchar_p byref(c_wchar)", lambda: type(c_wchar_p.from_param(byref(c_wchar("a")))) is A)
show("wchar_p byref(c_int)", lambda: c_wchar_p.from_param(byref(c_int(1))))
show("wchar_p bytes", lambda: c_wchar_p.from_param(b"x"))
show("wchar_p wchar array", lambda: c_wchar_p.from_param((c_wchar * 2)()) is not None)
show("wchar_p char array", lambda: c_wchar_p.from_param((c_char * 2)()))
show("wchar_p pointer", lambda: c_wchar_p.from_param(pointer(c_wchar("a"))) is not None)
show("wchar_p cparam z", lambda: c_wchar_p.from_param(c_char_p.from_param(s)))
show("POINTER(c_char) cparam z", lambda: POINTER(c_char).from_param(c_char_p.from_param(s)))
show("POINTER(c_char) byref(c_char)", lambda: POINTER(c_char).from_param(byref(c_char(b"a"))) is not None)
show("POINTER(c_char) bytes", lambda: POINTER(c_char).from_param(b"abc") is not None)
show("POINTER(c_char) byref(array)", lambda: POINTER(c_char).from_param(byref(create_string_buffer(2))))

print("== c_void_p")
show("int", lambda: (lambda r: (type(r) is A, repr(r) == "<cparam 'P' (%s)>" % ptext(18), r._obj))(c_void_p.from_param(18)))
show("neg int", lambda: repr(c_void_p.from_param(-1)) == "<cparam 'P' (%s)>" % ptext(2 ** (8 * sizeof(c_void_p)) - 1))
show("big int", lambda: repr(c_void_p.from_param(2**64 + 5)) == "<cparam 'P' (%s)>" % ptext(5))
show("True", lambda: repr(c_void_p.from_param(True)) == "<cparam 'P' (%s)>" % ptext(1))
show("None", lambda: c_void_p.from_param(None))
show("bytes", lambda: (lambda r: (type(r) is A, repr(r)[:11], r._obj is s))(c_void_p.from_param(s)))
show("str", lambda: (lambda r: (type(r) is A, repr(r)[:11], r._obj is not None))(c_void_p.from_param("s")))
vp = c_void_p(3)
show("inst", lambda: c_void_p.from_param(vp) is vp)
def _void_p_of(cp):
    r = c_void_p.from_param(cp)
    return type(r) is A, repr(r)[:11], r._obj is cp, repr(r) == "<cparam 'Z' (%s)>" % ptext(cast(cp, c_void_p).value)


show("c_char_p inst", lambda: _void_p_of(c_char_p(b"x")))
show("c_wchar_p inst", lambda: _void_p_of(c_wchar_p("x")))
show("c_char_p None inst", lambda: repr(c_void_p.from_param(c_char_p())) == "<cparam 'Z' (%s)>" % ptext(0))
show("int 0", lambda: repr(c_void_p.from_param(0)) == "<cparam 'P' (%s)>" % ptext(0))
show("byref", lambda: c_void_p.from_param(bx) is bx)
show("array", lambda: c_void_p.from_param(arr) is arr)
show("pointer", lambda: c_void_p.from_param(px) is px)
show("func", lambda: (lambda r: (type(r) is A, repr(r) == "<cparam 'P' (%s)>" % ptext(cast(fn, c_void_p).value),
                                 r._obj is fn))(c_void_p.from_param(fn)))
show("cparam P of int", lambda: (lambda r: c_void_p.from_param(r) is r)(c_void_p.from_param(18)))
show("cparam P of func", lambda: (lambda r: c_void_p.from_param(r) is r)(c_void_p.from_param(fn)))
show("cparam z", lambda: c_void_p.from_param(c_void_p.from_param(b"abc")))
show("cparam z of char_p", lambda: c_void_p.from_param(c_char_p.from_param(s)))
show("cparam i", lambda: c_void_p.from_param(c_int.from_param(1)))
show("c_char inst", lambda: c_void_p.from_param(c_char(b"a")))
show("c_int inst", lambda: c_void_p.from_param(c_int(1)))
show("float", lambda: c_void_p.from_param(1.5))
show("struct", lambda: c_void_p.from_param(S()))
show("as_parameter int", lambda: repr(c_void_p.from_param(type("API", (), {"_as_parameter_": 5})())) == "<cparam 'P' (%s)>" % ptext(5))
VP = type("VP", (c_void_p,), {})
show("subclass int", lambda: (type(VP.from_param(18)) is A, repr(VP.from_param(18)) == "<cparam 'P' (%s)>" % ptext(18)))
show("subclass refuses c_void_p", lambda: VP.from_param(vp))

print("== POINTER, array, structure")
show("LP inst", lambda: (lambda r: (type(r) is A, r._obj is x, repr(r) == repr(bx)))(LP.from_param(x)))
show("LP None", lambda: LP.from_param(None))
show("LP ptr", lambda: LP.from_param(px) is px)
show("LP byref", lambda: LP.from_param(bx) is bx)
show("LP byref short", lambda: LP.from_param(byref(c_short(1))))
show("LP byref MyInt", lambda: type(LP.from_param(byref(mi))) is A)
show("LP(MyInt) byref c_int", lambda: POINTER(MyInt).from_param(bx))
show("LP array", lambda: LP.from_param(arr) is arr)
show("LP short array", lambda: LP.from_param((c_short * 2)()))
show("LP int", lambda: LP.from_param(3))
show("LP c_short", lambda: LP.from_param(c_short(1)))
show("LP c_void_p", lambda: LP.from_param(c_void_p(1)))
show("LP cparam", lambda: LP.from_param(c_int.from_param(1)))
show("LP LP byref ptr", lambda: (lambda r: POINTER(LP).from_param(r) is r)(byref(px)))
show("LP LP byref int", lambda: POINTER(LP).from_param(bx))
show("Arr inst", lambda: (c_int * 3).from_param(arr) is arr)
show("Arr byref arr", lambda: (c_int * 3).from_param(byref(arr)))
show("Arr byref item", lambda: (lambda r: (c_int * 3).from_param(r) is r)(byref(c_int(1))))
show("Arr tuple", lambda: (c_int * 3).from_param((1, 2, 3)))
show("Arr list", lambda: (c_int * 3).from_param([1, 2]))
show("Arr None", lambda: (c_int * 3).from_param(None))
CA = c_char * 3
WA = c_wchar * 3
show("char Arr byref c_char", lambda: (lambda r: CA.from_param(r) is r)(byref(c_char(b"a"))))
show("char Arr byref c_int", lambda: CA.from_param(byref(c_int(1))))
show("char Arr byref arr", lambda: CA.from_param(byref(CA())))
show("char Arr bytes", lambda: CA.from_param(b"ab"))
show("char Arr str", lambda: CA.from_param("ab"))
show("char Arr cparam c", lambda: CA.from_param(c_char.from_param(b"a")))
show("wchar Arr byref c_wchar", lambda: (lambda r: WA.from_param(r) is r)(byref(c_wchar("a"))))
show("wchar Arr str", lambda: WA.from_param("ab"))
show("wchar Arr bytes", lambda: WA.from_param(b"ab"))


class SA(Structure):
    _fields_ = [("c", c_char * 3), ("w", c_wchar * 3), ("t", c_int * 2), ("p", POINTER(c_int))]


def _array_stores():
    sa = SA()
    sa.c = b"ab"
    sa.w = "xy"
    sa.t = (4, 5)
    sa.p = pointer(c_int(3))
    sa.p = None
    nested = (c_int * 2 * 2)()
    nested[1] = (6, 7)
    return sa.c, sa.w, list(sa.t), bool(sa.p), list(nested[1])


show("array and pointer stores", _array_stores)
show("char Arr long store", lambda: setattr(SA(), "c", b"abcdef"))
st = S()
show("S inst", lambda: S.from_param(st) is st)
show("S int", lambda: S.from_param(3))
show("S None", lambda: S.from_param(None))
show("c_int byref", lambda: c_int.from_param(bx))
show("c_int cparam", lambda: c_int.from_param(c_int.from_param(1)))
show("c_double byref", lambda: c_double.from_param(bx))

print("== storing a CArgObject")
show("pointer item", lambda: (POINTER(c_int) * 1)().__setitem__(0, bx))
show("pointer item inst", lambda: (POINTER(c_int) * 1)().__setitem__(0, c_int(5)))
show("pointer field", lambda: setattr(SP(), "p", bx))
show("pointer field inst", lambda: setattr(SP(), "p", c_int(5)))
show("c_void_p field", lambda: setattr(SP(), "v", bx))
show("int field", lambda: setattr(SP(), "i", c_int.from_param(3)))
show("SP(byref)", lambda: SP(bx))
show("c_void_p(byref)", lambda: c_void_p(bx))
show("LP(byref)", lambda: LP(bx))
show("c_int(cparam)", lambda: c_int(c_int.from_param(3)))
show("contents = byref", lambda: setattr(pointer(px), "contents", bx))
show("c_int item", lambda: (c_int * 1)().__setitem__(0, bx))

print("== cast, string_at, memmove")
show("cast(byref)", lambda: (lambda p: (type(p).__name__, p[0]))(cast(bx, LP)))
show("cast(byref off)", lambda: cast(byref(arr, sizeof(c_int)), c_void_p).value - addressof(arr))
show("cast(cparam int)", lambda: cast(c_int.from_param(3), LP))
show("cast(cparam z)", lambda: cast(c_char_p.from_param(s), c_char_p).value)
show("cast(cparam P)", lambda: cast(c_void_p.from_param(18), c_void_p).value)
show("cast(c_char_p) to void", lambda: (lambda cp: cast(cp, c_void_p).value == cast(cp, c_void_p).value)(c_char_p(b"q")))
show("string_at(byref)", lambda: string_at(byref(create_string_buffer(b"abc")), 3))
show("string_at(byref off)", lambda: string_at(byref(create_string_buffer(b"abcd"), 1), 3))
show("memmove(byref)", lambda: (lambda d: (memmove(byref(d), byref(c_int(7)), sizeof(c_int)) is not None, d.value))(c_int()))

print("== calls")
lib = ctypes.cdll.msvcrt if os.name == "nt" else CDLL(None)
show("undeclared abs(cparam)", lambda: lib.abs(c_int.from_param(-3)))
strlen = lib.strlen
strlen.restype = c_size_t
show("undeclared strlen(cparam z)", lambda: strlen(c_char_p.from_param(b"abcd")))
show("undeclared strlen(byref buf)", lambda: strlen(byref(create_string_buffer(b"abc"))))
show("undeclared strlen(byref buf off)", lambda: strlen(byref(create_string_buffer(b"abcd"), 1)))
show("undeclared strlen(cparam z of void_p)", lambda: strlen(c_void_p.from_param(b"abcdef")))
show("undeclared strlen(byref int)", lambda: strlen(byref(c_int(0x414141))))
strlen.argtypes = [c_char_p]
show("char_p strlen(byref buf)", lambda: strlen(byref(create_string_buffer(b"abc"))))
show("char_p strlen(byref c_int)", lambda: strlen(byref(c_int(1))))
show("char_p strlen(cparam z)", lambda: strlen(c_char_p.from_param(b"abcde")))
show("char_p strlen(void_p cparam bytes)", lambda: strlen(c_void_p.from_param(b"abcdef")))
show("char_p strlen(int cparam)", lambda: strlen(c_int.from_param(1)))
_cbuf = create_string_buffer(b"ab")
show("char_p strlen(byref c_char)", lambda: strlen(byref(c_char.from_address(addressof(_cbuf)))))
strlen.argtypes = [c_void_p]
show("void_p strlen(cparam z)", lambda: strlen(c_char_p.from_param(b"ab")))
show("void_p strlen(byref buf)", lambda: strlen(byref(create_string_buffer(b"abc"))))
show("void_p strlen(byref buf off)", lambda: strlen(byref(create_string_buffer(b"abc"), 2)))
show("void_p strlen(cparam P)", lambda: (lambda b: strlen(c_void_p.from_param(addressof(b))))(create_string_buffer(b"abcd")))
show("void_p strlen(c_char_p inst)", lambda: strlen(c_char_p(b"xyz")))
show("void_p strlen(bytes)", lambda: strlen(b"wxyz"))
strlen.argtypes = [POINTER(c_char)]
show("LPc strlen(byref buf)", lambda: strlen(byref(create_string_buffer(b"abc"))))
show("LPc strlen(cparam z)", lambda: strlen(c_char_p.from_param(b"ab")))
show("LPc strlen(bytes)", lambda: strlen(b"abcde"))
labs = lib.labs
labs.argtypes = [c_long]
show("labs(cparam c_long)", lambda: labs(c_long.from_param(-3)))
show("labs(byref)", lambda: labs(bx))
show("labs(cparam c_double)", lambda: labs(c_double.from_param(-3.0)))
show("labs(cparam MyInt)", lambda: labs(MyInt.from_param(4)))

print("== callbacks called from Python")
show("LP byref", lambda: CFUNCTYPE(c_int, LP)(lambda p: p[0])(byref(c_int(41))))
show("LP inst", lambda: CFUNCTYPE(c_int, LP)(lambda p: p[0])(c_int(42)))
show("LP None", lambda: CFUNCTYPE(c_int, LP)(lambda p: bool(p))(None))
show("LP None type", lambda: CFUNCTYPE(py_object, LP)(lambda p: (type(p).__name__, bool(p)))(None))
show("void_p byref", lambda: CFUNCTYPE(c_int, c_void_p)(lambda p: p == addressof(x))(bx))
show("void_p byref off", lambda: CFUNCTYPE(c_int, c_void_p)(lambda p: p - addressof(x))(byref(x, 4)))
show("void_p cparam", lambda: CFUNCTYPE(c_int, c_void_p)(lambda p: p)(c_void_p.from_param(18)))
show("void_p bytes", lambda: CFUNCTYPE(c_int, c_void_p)(lambda p: string_at(p, 3) == b"abc")(b"abc"))
def _callback_char_p_as_void_p():
    cp = c_char_p(b"abc")
    want = cast(cp, c_void_p).value
    return CFUNCTYPE(c_int, c_void_p)(lambda p: p == want)(cp)


show("void_p c_char_p", _callback_char_p_as_void_p)
show("char_p bytes", lambda: CFUNCTYPE(c_int, c_char_p)(lambda p: len(p))(b"abc"))
show("char_p byref(c_char)", lambda: CFUNCTYPE(c_int, c_char_p)(lambda p: len(p))(byref(c_char.from_address(addressof(_cbuf)))))
show("int cparam", lambda: CFUNCTYPE(c_int, c_int)(lambda p: p)(c_int.from_param(4)))
show("int as_parameter", lambda: CFUNCTYPE(c_int, c_int)(lambda p: p)(AP()))
show("py_object byref", lambda: CFUNCTYPE(py_object, py_object)(lambda p: (type(p).__name__, p is bx))(bx))
show("py_object cparam", lambda: CFUNCTYPE(py_object, py_object)(lambda p: type(p).__name__)(c_int.from_param(1)))

print("== keep-alive")


class C2(c_int):
    pass


def _keep():
    o = C2(77)
    w = weakref.ref(o)
    r = byref(o)
    del o
    gc.collect()
    return w() is not None and r._obj is w(), cast(r, POINTER(C2))[0].value


show("byref keeps obj", _keep)


def _keep_call():
    strlen.argtypes = None
    r = byref(create_string_buffer(b"keepalive"))
    gc.collect()
    return strlen(r)


show("byref of a temporary through a call", _keep_call)


def _keep_cparam():
    r = c_char_p.from_param(b"xyzzy" + bytes(3))
    gc.collect()
    return strlen(r), r._obj


show("cparam z through a call", _keep_cparam)
