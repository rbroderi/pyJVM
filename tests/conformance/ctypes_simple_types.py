"""N6 ticket 11: ctypes simple types, values, from_param, error texts, compared with the host CPython of the lane."""
import gc
import os
import re
import struct
import sys

import ctypes
from ctypes import (alignment, addressof, byref, c_bool, c_byte, c_char, c_char_p, c_double, c_float, c_int, c_long,
                    c_longlong, c_short, c_size_t, c_ubyte, c_uint, c_ulonglong, c_ushort, c_void_p, c_wchar,
                    c_wchar_p, cast, create_string_buffer, create_unicode_buffer, sizeof, string_at, wstring_at,
                    py_object)

print("os", os.name)
_ADDR = re.compile(r"0x[0-9a-fA-F]+")


def show(label, fn):
    try:
        result = fn()
    except BaseException as exc:  # the case records every outcome
        print("%s\t!%s: %s" % (label, type(exc).__name__, ascii(str(exc))))
        return
    print("%s\t%s" % (label, _ADDR.sub("0xADDR", ascii(result))))


print("== sizes")
for name, code in (("c_long", "l"), ("c_ulong", "L"), ("c_size_t", "N"), ("c_void_p", "P"), ("c_longlong", "q"),
                   ("c_double", "d"), ("c_float", "f"), ("c_short", "h"), ("c_int", "i"), ("c_byte", "b"),
                   ("c_bool", "?"), ("c_char", "c"), ("c_char_p", "P"), ("c_wchar_p", "P")):
    cls = getattr(ctypes, name)
    show(name, lambda cls=cls, code=code: (sizeof(cls) == struct.calcsize(code), alignment(cls) == struct.calcsize(code)))
show("c_wchar", lambda: (sizeof(c_wchar), alignment(c_wchar)) == ((2, 2) if os.name == "nt" else (4, 4)))
show("c_longdouble", lambda: sizeof(ctypes.c_longdouble) == (8 if os.name == "nt" else 16))
show("sizeof instance", lambda: sizeof(c_int(1)))

print("== defaults and truncation")
for name in ("c_byte", "c_ubyte", "c_short", "c_int", "c_uint", "c_longlong", "c_float", "c_double", "c_bool",
             "c_char", "c_wchar", "c_char_p", "c_wchar_p", "c_void_p"):
    show(name + "()", lambda name=name: getattr(ctypes, name)().value)
for expr in ("c_byte(200)", "c_byte(-129)", "c_ubyte(-1)", "c_ubyte(256)", "c_short(70000)", "c_ushort(-1)",
             "c_int(2**40+3)", "c_uint(-1)", "c_int(2**31)", "c_longlong(2**64+5)", "c_ulonglong(-1)",
             "c_ulonglong(2**64)", "c_bool(5)", "c_bool('')", "c_bool([])", "c_bool(None)", "c_float(1.1)",
             "c_float(1e40)", "c_float(-1e40)", "c_double(1)", "c_double(True)", "c_int(True)", "c_size_t(-1)",
             "c_int(2.0)", "c_long(-2**31)"):
    show(expr, lambda expr=expr: eval(expr).value)
show("c_double nan", lambda: c_double(float("nan")).value != c_double(float("nan")).value)
show("c_double inf", lambda: c_double(float("inf")).value)
show("c_float nan", lambda: c_float(float("nan")).value != c_float(float("nan")).value)
show("longdouble", lambda: [ctypes.c_longdouble(x).value for x in (1.5, -2.25, 0.0)])

print("== c_char and c_wchar")
for expr in ("c_char(b'a')", "c_char(65)", "c_char(0)", "c_char(255)", "c_char(bytearray(b'z'))", "c_char(b'ab')",
             "c_char(b'')", "c_char('a')", "c_char(256)", "c_char(-1)", "c_char(1.5)", "c_char(None)",
             "c_char(bytearray(b'zz'))", "c_wchar('x')", "c_wchar('xy')", "c_wchar('')", "c_wchar(b'x')",
             "c_wchar(5)", "c_wchar('\\u00e9')", "c_wchar('\\U0001F600')"):
    show(expr, lambda expr=expr: eval(expr).value)
show("c_char set", lambda: (lambda c: (setattr(c, "value", b"q"), c.value)[1])(c_char()))
show("c_char set bad", lambda: setattr(c_char(), "value", b"qq"))
show("c_wchar set", lambda: (lambda c: (setattr(c, "value", "w"), c.value)[1])(c_wchar()))
show("c_wchar set bad", lambda: setattr(c_wchar(), "value", 7))
show("c_wchar BMP ord", lambda: ord(c_wchar("€").value))

print("== pointers to text")
show("c_char_p(b'hi')", lambda: c_char_p(b"hi").value)
show("c_char_p(b'')", lambda: c_char_p(b"").value)
show("c_char_p(None)", lambda: c_char_p(None).value)
show("c_char_p(0)", lambda: c_char_p(0).value)
show("c_char_p('x')", lambda: c_char_p("x"))
show("c_char_p(1.5)", lambda: c_char_p(1.5))
show("c_wchar_p('hi')", lambda: c_wchar_p("hi").value)
show("c_wchar_p('')", lambda: c_wchar_p("").value)
show("c_wchar_p(None)", lambda: c_wchar_p(None).value)
show("c_wchar_p(b'x')", lambda: c_wchar_p(b"x"))
show("c_void_p(5)", lambda: c_void_p(5).value)
show("c_void_p(None)", lambda: c_void_p(None).value)
show("c_void_p(0)", lambda: c_void_p(0).value)
show("c_void_p(-1)", lambda: c_void_p(-1).value == 2**(8 * sizeof(c_void_p)) - 1)
show("c_void_p('x')", lambda: c_void_p("x"))
show("c_void_p(b'x')", lambda: c_void_p(b"x"))
show("c_void_p(1.5)", lambda: c_void_p(1.5))
show("c_char_p copy", lambda: (lambda p: c_char_p(p.value).value)(c_char_p(b"copy")))
show("c_char_p reassign", lambda: (lambda p: (setattr(p, "value", b"second"), p.value)[1])(c_char_p(b"first")))
show("c_char_p from address", lambda: c_char_p(ctypes.addressof(create_string_buffer(b"abc"))) is not None)
show("c_char_p objects", lambda: c_char_p(b"hi")._objects)
show("c_wchar_p objects", lambda: c_wchar_p("hi")._objects is not None)
show("c_char_p int objects", lambda: c_char_p(0)._objects)
show("c_char_p none objects", lambda: c_char_p(None)._objects)
show("c_int objects", lambda: c_int(1)._objects)
show("c_void_p objects", lambda: c_void_p(5)._objects)


def _keepalive():
    p = c_char_p(b"x" * 5 + bytes([65]))
    gc.collect()
    q = c_wchar_p("wide" + "str")
    gc.collect()
    return p.value, q.value


show("keep-alive after gc", _keepalive)


def _keepalive_reassign():
    p = c_char_p(b"keepme")
    p.value = b"other" + b"thing"
    gc.collect()
    return p.value


show("keep-alive reassign", _keepalive_reassign)
show("string_at", lambda: string_at(b"abc", 3))
show("string_at 2", lambda: string_at(b"abcdef", 2))
show("wstring_at", lambda: wstring_at(create_unicode_buffer("wide"), 4))
show("cast bytes", lambda: cast(b"abc", c_char_p).value)
show("cast(None)", lambda: cast(None, c_char_p).value)
show("cast int", lambda: cast(0, c_void_p).value)


def _cast_keepalive():
    r = cast(b"abc" + b"def", c_char_p)
    gc.collect()
    return r.value


show("cast keep-alive", _cast_keepalive)

print("== errors and keywords")
for expr in ("c_int('a')", "c_int(1.5)", "c_int(None)", "c_int([])", "c_double('a')", "c_double(None)",
             "c_int(1, 2)", "c_int(1, 2, 3)", "c_float('a')", "c_bool(x=1)"):
    show(expr, lambda expr=expr: eval(expr))
show("c_int(x=1)", lambda: c_int(x=1).value)
show("c_int(1, x=2)", lambda: c_int(1, x=2).value)
x = c_int(1)
show("set", lambda: (setattr(x, "value", 7), x.value)[1])
show("set str", lambda: setattr(x, "value", "a"))
show("set big", lambda: (setattr(x, "value", 2**33 + 9), x.value)[1])
show("del value", lambda: delattr(x, "value"))
show("del value c_char_p", lambda: delattr(c_char_p(), "value"))

print("== reprs and protocols")
for expr in ("c_int(3)", "c_byte(-1)", "c_double(1.5)", "c_float(2.5)", "c_char(b'a')", "c_char(b'\\x01')",
             "c_wchar('a')", "c_bool(1)", "c_bool(0)", "c_ubyte(255)", "c_void_p(0)", "c_void_p(None)",
             "c_void_p(255)", "c_ushort(65535)"):
    show("repr " + expr, lambda expr=expr: repr(eval(expr)))
show("repr c_char_p(None)", lambda: repr(c_char_p(None)))
show("repr c_char_p(0)", lambda: repr(c_char_p(0)))
show("repr c_wchar_p(None)", lambda: repr(c_wchar_p(None)))
show("repr c_char_p(b'x')", lambda: re.sub(r"[0-9]+", "N", repr(c_char_p(b"x"))))
show("repr c_wchar_p('x')", lambda: re.sub(r"[0-9]+", "N", repr(c_wchar_p("x"))))


class MyInt(c_int):
    pass


class MyChars(c_char_p):
    pass


show("MyInt(3).value", lambda: MyInt(3).value)
show("repr MyInt", lambda: repr(MyInt(3)).split(" at ")[0])
show("MyInt mro", lambda: [c.__name__ for c in MyInt.__mro__][1:])
show("MyChars", lambda: MyChars(b"sub").value)
show("repr c_int class", lambda: repr(c_int))
show("c_int class attrs", lambda: (c_int.__module__, type(c_int).__name__, c_int.__bases__[0].__name__,
                                    c_int.__bases__[0].__module__, type(c_int).__module__))
show("bool", lambda: (bool(c_int(0)), bool(c_int(2)), bool(c_double(0.0)), bool(c_double(0.5)), bool(c_double(-0.0)),
                      bool(c_bool(False)), bool(c_bool(True)), bool(c_char(b"\0")), bool(c_char(b"a"))))
show("bool pointers", lambda: (bool(c_void_p()), bool(c_char_p()), bool(c_char_p(b"")), bool(c_wchar_p("")),
                               bool(c_void_p(3)), bool(c_char_p(0))))
show("eq", lambda: (c_int(3) == c_int(3), c_int(3) != c_int(3)))
show("hash", lambda: hash(c_int(3)))
show("sizeof instance classes", lambda: (sizeof(MyInt), sizeof(MyInt(3)), alignment(MyInt), alignment(MyInt(1))))
show("_b_base_ etc", lambda: (c_int()._b_base_, c_int()._objects))
show("_type_ attrs", lambda: (c_char_p._type_, c_wchar_p._type_, c_void_p._type_, c_char._type_, c_bool._type_,
                              c_double._type_, c_float._type_))
show("__ctypes_from_outparam__", lambda: (c_int(4).__ctypes_from_outparam__(), repr(MyInt(4).__ctypes_from_outparam__())
                                          .split(" at ")[0]))
show("__reduce__", lambda: c_int(3).__reduce__()[1][0].__name__)
show("pickle copy", lambda: __import__("copy").copy(c_int(7)).value)
show("pickle", lambda: __import__("pickle").loads(__import__("pickle").dumps(c_short(-7))).value)
show("pickle pointer", lambda: __import__("pickle").dumps(c_char_p(b"x")))
show("py_object", lambda: (py_object().value if False else py_object([1, 2]).value, repr(py_object(5))))
show("py_object NULL", lambda: py_object().value)
show("py_object None", lambda: py_object(None).value)
show("py_object bool", lambda: (bool(py_object()), bool(py_object(0))))
show("bytes(c_int)", lambda: (bytes(c_int(1)), bytes(c_short(-2)), bytes(c_char(b"z"))))
show("bytes(c_double)", lambda: bytes(c_double(1.0)))

print("== from_param")


class AP:
    _as_parameter_ = 7


class APBytes:
    _as_parameter_ = b"viaap"


show("c_int.from_param(5)", lambda: repr(c_int.from_param(5)))
show("c_int.from_param(c_int(5))", lambda: repr(c_int.from_param(c_int(5))))
show("c_int.from_param(MyInt(5))", lambda: repr(c_int.from_param(MyInt(5))).split(" at ")[0])
show("c_int.from_param('a')", lambda: c_int.from_param("a"))
show("c_int.from_param(1.5)", lambda: c_int.from_param(1.5))
show("c_int.from_param(None)", lambda: c_int.from_param(None))
show("c_int.from_param(2**40)", lambda: repr(c_int.from_param(2**40)))
show("c_int.from_param(AP())", lambda: repr(c_int.from_param(AP())))
show("c_int.from_param(True)", lambda: repr(c_int.from_param(True)))
show("c_ubyte.from_param(255)", lambda: repr(c_ubyte.from_param(255)))
show("c_short.from_param(-3)", lambda: repr(c_short.from_param(-3)))
show("c_double.from_param(1)", lambda: repr(c_double.from_param(1)))
show("c_float.from_param(1.5)", lambda: repr(c_float.from_param(1.5)))
show("c_char.from_param(b'a')", lambda: repr(c_char.from_param(b"a")))
show("c_char.from_param(1)", lambda: repr(c_char.from_param(1)))
show("c_ulonglong.from_param(2**63)", lambda: repr(c_ulonglong.from_param(2**63)))
show("c_longlong.from_param(-5)", lambda: repr(c_longlong.from_param(-5)))
show("c_void_p.from_param(None)", lambda: repr(c_void_p.from_param(None)))
show("c_void_p.from_param(5)", lambda: repr(c_void_p.from_param(5)))
show("c_void_p.from_param(c_void_p(3))", lambda: repr(c_void_p.from_param(c_void_p(3))))
show("c_void_p.from_param(1.5)", lambda: c_void_p.from_param(1.5))
show("c_void_p.from_param(b'ab') type", lambda: repr(c_void_p.from_param(b"ab"))[:14])
show("c_void_p.from_param('ab') type", lambda: repr(c_void_p.from_param("ab"))[:14])
show("c_char_p.from_param(b'ab')", lambda: repr(c_char_p.from_param(b"ab"))[:14])
show("c_char_p.from_param(None)", lambda: repr(c_char_p.from_param(None)))
show("c_char_p.from_param('a')", lambda: c_char_p.from_param("a"))
show("c_char_p.from_param(5)", lambda: c_char_p.from_param(5))
show("c_char_p.from_param(c_char_p(b'z'))", lambda: c_char_p.from_param(c_char_p(b"z")).value)
show("c_char_p.from_param(buffer)", lambda: c_char_p.from_param(create_string_buffer(b"buf")) is not None)
show("c_wchar_p.from_param('a')", lambda: repr(c_wchar_p.from_param("a"))[:14])
show("c_wchar_p.from_param(b'a')", lambda: c_wchar_p.from_param(b"a"))
show("c_wchar_p.from_param(None)", lambda: repr(c_wchar_p.from_param(None)))
show("c_bool.from_param(3)", lambda: repr(c_bool.from_param(3))[:16])
show("c_wchar.from_param('a')", lambda: repr(c_wchar.from_param("a"))[:16])
show("c_int.from_param(c_short(1))", lambda: c_int.from_param(c_short(1)))
show("from_param instance is value", lambda: (lambda v: c_int.from_param(v) is v)(c_int(5)))
show("abstract from_param", lambda: ctypes._SimpleCData.from_param(1))

print("== buffers")
show("create_string_buffer(3).raw", lambda: create_string_buffer(3).raw)
show("create_string_buffer(b'ab').raw", lambda: create_string_buffer(b"ab").raw)
show("create_string_buffer(b'ab', 5).value", lambda: create_string_buffer(b"ab", 5).value)
show("create_string_buffer(b'abc', 3).raw", lambda: create_string_buffer(b"abc", 3).raw)
show("create_string_buffer('a')", lambda: create_string_buffer("a"))
show("create_string_buffer(None)", lambda: create_string_buffer(None))
show("create_unicode_buffer('ab')", lambda: (len(create_unicode_buffer("ab")), create_unicode_buffer("ab").value))
show("create_unicode_buffer(3).value", lambda: create_unicode_buffer(3).value)
show("create_unicode_buffer(b'a')", lambda: create_unicode_buffer(b"a"))
show("buffer.value set", lambda: (lambda b: (setattr(b, "value", b"xy"), b.raw)[1])(create_string_buffer(4)))
show("buffer.value full", lambda: (lambda b: (setattr(b, "value", b"xy"), b.value, b.raw)[1:])(create_string_buffer(2)))
show("buffer.raw set", lambda: (lambda b: (setattr(b, "raw", b"1234"), b.value)[1])(create_string_buffer(4)))
show("unicode buffer set", lambda: (lambda b: (setattr(b, "value", "uv"), b.value)[1])(create_unicode_buffer(4)))
show("buffer len", lambda: len(create_string_buffer(b"abc")))
show("buffer index", lambda: (create_string_buffer(b"abc")[1], create_unicode_buffer("abc")[2]))

print("== byte-swapped")
show("c_int be", lambda: bytes(c_int.__ctype_be__(1)))
show("c_int le", lambda: bytes(c_int.__ctype_le__(1)))
show("c_short be value", lambda: c_short.__ctype_be__(258).value)
show("c_ushort be bytes", lambda: bytes(c_ushort.__ctype_be__(0x1234)))
show("c_uint be bytes", lambda: bytes(c_uint.__ctype_be__(0x01020304)))
show("c_longlong be bytes", lambda: bytes(c_longlong.__ctype_be__(0x0102030405060708)))
show("c_longlong be value", lambda: c_longlong.__ctype_be__(-2).value)
show("c_double be", lambda: bytes(c_double.__ctype_be__(1.5)))
show("c_double be value", lambda: c_double.__ctype_be__(1.5).value)
show("c_float be", lambda: bytes(c_float.__ctype_be__(1.5)))
show("c_float be value", lambda: c_float.__ctype_be__(-2.5).value)
show("c_char be is c_char", lambda: c_char.__ctype_be__ is c_char)
show("c_bool be", lambda: hasattr(c_bool, "__ctype_be__"))
show("c_wchar be", lambda: hasattr(c_wchar, "__ctype_be__"))
show("c_char_p be", lambda: hasattr(c_char_p, "__ctype_be__"))
show("c_void_p be", lambda: hasattr(c_void_p, "__ctype_be__"))
show("c_int be name", lambda: (c_int.__ctype_be__.__name__, c_int.__ctype_le__ is c_int, c_int.__ctype_be__.__ctype_be__ is c_int.__ctype_be__))
show("be repr", lambda: repr(c_short.__ctype_be__(4)))
show("be set value", lambda: (lambda v: (setattr(v, "value", 0x0102), bytes(v), v.value)[1:])(c_short.__ctype_be__()))
show("be sizeof", lambda: (sizeof(c_int.__ctype_be__), alignment(c_int.__ctype_be__)))

print("== class definitions")
show("_SimpleCData()", lambda: ctypes._SimpleCData())
show("class without _type_", lambda: type("NoType", (ctypes._SimpleCData,), {}))
for code in ("y", "ab", "s", "N", "w", "", "cc"):  # not the complex codes ("F", "Zf"): they stay unsupported on pyJVM (plan 1.5)
    def _mk(code=code):
        cls = type("T_" + str(len(code)), (ctypes._SimpleCData,), {"_type_": code})
        return cls._type_, sizeof(cls)
    show("class _type_ %r" % code, _mk)
show("class _type_ 5", lambda: type("Bad", (ctypes._SimpleCData,), {"_type_": 5}))
show("class _type_ b'i'", lambda: type("Bad", (ctypes._SimpleCData,), {"_type_": b"i"}))
show("class _type_ None", lambda: type("Bad", (ctypes._SimpleCData,), {"_type_": None}))
show("class _type_ i", lambda: type("Good", (ctypes._SimpleCData,), {"_type_": "i"})(5).value)
for code in "cbB?hHiIlLqQfdgPuvzZO":
    show("code %s" % code, lambda code=code: (lambda cls: (sizeof(cls) > 0, alignment(cls) > 0))(
        type("C_" + code, (ctypes._SimpleCData,), {"_type_": code})))
show("code X", lambda: sizeof(type("CX", (ctypes._SimpleCData,), {"_type_": "X"})) > 0)
show("code s", lambda: (lambda cls: (sizeof(cls) > 0, cls(b"ab").value))(type("CS", (ctypes._SimpleCData,), {"_type_": "s"})))
show("code s bad", lambda: type("CS2", (ctypes._SimpleCData,), {"_type_": "s"})(5))
show("subclass of c_int", lambda: type("Sub", (c_int,), {})(6).value)
show("subclass keeps _type_", lambda: type("Sub2", (c_int,), {})._type_ == c_int._type_)
show("subclass of c_char_p", lambda: type("Sub3", (c_char_p,), {})(b"zz").value)
show("c_int.from_address", lambda: (lambda b: c_int.from_address(addressof(b)).value)(c_int(31)))
show("c_int.from_address('a')", lambda: c_int.from_address("a"))
if os.name == "nt":  # on Linux CPython's text is dlerror(), which names the interpreter's path
    show("c_int.in_dll bad", lambda: c_int.in_dll(ctypes.CDLL("ucrtbase"), "no_such_symbol_xyz"))

print("== module-level functions")
show("sizeof(1)", lambda: sizeof(1))
show("sizeof('a')", lambda: sizeof("a"))
show("sizeof(None)", lambda: sizeof(None))
show("sizeof(c_int)", lambda: sizeof(c_int))
show("alignment(1)", lambda: alignment(1))
show("alignment(c_double)", lambda: alignment(c_double) == struct.calcsize("d"))
show("alignment(c_char)", lambda: alignment(c_char))
show("addressof(1)", lambda: addressof(1))
show("addressof(None)", lambda: addressof(None))
show("addressof(c_int) type", lambda: isinstance(addressof(c_int(1)), int))
show("addressof(byref)", lambda: addressof(byref(c_int(1))))
show("addressof twice", lambda: (lambda v: addressof(v) == addressof(v))(c_int(1)))
show("byref(1)", lambda: byref(1))
show("byref('a')", lambda: byref("a"))
show("byref(c_int)", lambda: byref(c_int))
show("byref(c_int(1), 'a')", lambda: byref(c_int(1), "a"))
show("byref(c_int(1), 1.5)", lambda: byref(c_int(1), 1.5))
show("byref type", lambda: type(byref(c_int(1))).__name__)
show("byref repr", lambda: repr(byref(c_int(1), 4))[:15])
show("byref(c_int(1), -4) repr", lambda: repr(byref(c_int(1), -4)).split(" ")[0])
show("byref offset", lambda: (lambda x: (ctypes.cast(byref(x, 4), c_void_p).value - ctypes.cast(byref(x), c_void_p).value))(c_int(1)))
show("c_int * 'a'", lambda: c_int * "a")
show("c_int * None", lambda: c_int * None)
show("c_int * 1.5", lambda: c_int * 1.5)
show("errno", lambda: (ctypes.set_errno(5), ctypes.get_errno(), ctypes.set_errno(0))[1])

print("== byref is no pointer")
_bx = c_int(5)


class _SP(ctypes.Structure):
    _fields_ = [("p", ctypes.POINTER(c_int))]


def _store(obj, name, value):
    setattr(obj, name, value)
    return getattr(obj, name)


def _item_store(array, value):
    array[0] = value
    return array[0]


def _del_item(obj):
    obj[0] = 1


show("struct pointer field = byref", lambda: _store(_SP(), "p", byref(_bx)))
show("pointer array item = byref", lambda: _item_store((ctypes.POINTER(c_int) * 2)(), byref(_bx)))
show("byref.contents", lambda: byref(_bx).contents)
def _exc_type(fn):  # Q1 T1: CArgObject has no item / len() methods, as CPython; the runtime's texts omit '_ctypes.'
    try:
        fn()
    except Exception as exc:
        return type(exc).__name__
    return "no exception"


show("byref[0]", lambda: _exc_type(lambda: byref(_bx)[0]))
show("byref[0] = 1", lambda: _exc_type(lambda: _del_item(byref(_bx))))
show("len(byref)", lambda: _exc_type(lambda: len(byref(_bx))))
show("bool(byref)", lambda: bool(byref(_bx)))
show("sizeof(byref)", lambda: sizeof(byref(_bx)))
show("alignment(byref)", lambda: alignment(byref(_bx)))
show("POINTER(c_int).from_param(byref(c_short))", lambda: ctypes.POINTER(c_int).from_param(byref(c_short())))
show("POINTER(c_int).from_param(byref(c_int)) repr", lambda: repr(ctypes.POINTER(c_int).from_param(byref(c_int())))[:12])
show("c_int.from_param(byref)", lambda: c_int.from_param(byref(_bx)))
show("c_double.from_param(byref)", lambda: c_double.from_param(byref(_bx)))
show("c_char_p.from_param(byref)", lambda: c_char_p.from_param(byref(_bx)))
show("c_void_p.from_param(byref) repr", lambda: repr(c_void_p.from_param(byref(_bx)))[:7])
show("c_int(byref)", lambda: c_int(byref(_bx)))

print("== stores of c_char_p, c_wchar_p and c_void_p")


class _SV(ctypes.Structure):
    _fields_ = [("v", c_void_p)]


class _SC(ctypes.Structure):
    _fields_ = [("s", c_char_p)]


class _SW(ctypes.Structure):
    _fields_ = [("s", c_wchar_p)]


show("c_void_p field = b'abc'", lambda: _store(_SV(), "v", b"abc"))
show("c_void_p field = 'abc'", lambda: _store(_SV(), "v", "abc"))
show("c_void_p field = 5", lambda: _store(_SV(), "v", 5))
show("c_void_p field = None", lambda: _store(_SV(), "v", None))
show("c_void_p field = c_void_p(7)", lambda: _store(_SV(), "v", c_void_p(7)))
show("c_void_p field = 1.5", lambda: _store(_SV(), "v", 1.5))
show("c_void_p field = byref", lambda: _store(_SV(), "v", byref(_bx)))
show("c_char_p field = 0", lambda: _store(_SC(), "s", 0))
show("c_char_p field = 'abc'", lambda: _store(_SC(), "s", "abc"))
show("c_char_p field = b'abc'", lambda: _store(_SC(), "s", b"abc"))
show("c_char_p field = None", lambda: _store(_SC(), "s", None))
show("c_char_p field = c_char_p", lambda: _store(_SC(), "s", c_char_p(b"q")))
show("c_wchar_p field = 0", lambda: _store(_SW(), "s", 0))
show("c_wchar_p field = b'abc'", lambda: _store(_SW(), "s", b"abc"))
show("c_wchar_p field = 'abc'", lambda: _store(_SW(), "s", "abc"))
show("c_void_p item = b'abc'", lambda: _item_store((c_void_p * 2)(), b"abc"))
show("c_char_p item = 0", lambda: _item_store((c_char_p * 2)(), 0))
show("c_char_p item = 'abc'", lambda: _item_store((c_char_p * 2)(), "abc"))
show("c_wchar_p item = b'abc'", lambda: _item_store((c_wchar_p * 2)(), b"abc"))
show("(c_char_p * 2)(b'a', 0)", lambda: tuple((c_char_p * 2)(b"a", 0)))
show("(c_void_p * 2)(b'a')", lambda: tuple((c_void_p * 2)(b"a")))

print("== ctypes instances of another type")


class _SI(ctypes.Structure):
    _fields_ = [("v", c_void_p), ("s", c_char_p), ("w", c_wchar_p), ("i", c_int), ("d", c_double), ("c", c_char)]


_others = (("pointer", ctypes.pointer(_bx)), ("buffer", create_string_buffer(b"ab")), ("c_short", c_short(3)),
           ("c_char_p", c_char_p(b"q")), ("c_void_p", c_void_p(3)), ("c_wchar_p", c_wchar_p("q")), ("c_double", c_double(1.5)))
for _fname in ("v", "s", "w", "i", "d", "c"):
    for _oname, _ov in _others:
        show("field %s = %s" % (_fname, _oname), lambda f=_fname, v=_ov: (_store(_SI(), f, v), "ok")[1])
for _tp in (c_void_p, c_char_p, c_int, c_double):
    for _oname, _ov in _others[:4]:
        show("item %s = %s" % (_tp.__name__, _oname), lambda t=_tp, v=_ov: (_item_store((t * 2)(), v), "ok")[1])
show("c_int field = c_int", lambda: _store(_SI(), "i", c_int(3)))
show("c_int field = MyInt", lambda: _store(_SI(), "i", MyInt(4)))
show("c_void_p field = subclass", lambda: _store(_SI(), "v", type("MyVoid", (c_void_p,), {})(9)))

print("== cparam reprs")
for _ch in (b"'", b"\\", b"a", b" ", b"~", b"\x7f", b"\x00", b'"'):
    show("c_char.from_param(%r)" % _ch, lambda ch=_ch: repr(c_char.from_param(ch)))
for _tp, _v in ((ctypes.c_long, 1), (ctypes.c_short, -2), (ctypes.c_ushort, 7), (ctypes.c_double, 1.5)):
    show("%s be from_param" % _tp.__name__, lambda tp=_tp, v=_v: repr(tp.__ctype_be__.from_param(v)))
    show("%s le from_param" % _tp.__name__, lambda tp=_tp, v=_v: repr(tp.__ctype_le__.from_param(v)))
show("repr MyInt address shape", lambda: re.sub(r"0x[0-9a-fA-F]+", lambda m: "0x" + str(len(m.group(0)) - 2 >= 8), repr(MyInt(3))))
if sys.version_info >= (3, 14):  # the code 's' exists from 3.14
    show("code s too long", lambda: type("CS3", (ctypes._SimpleCData,), {"_type_": "s"})(b"a" * 20))
    show("code s exact", lambda: type("CS4", (ctypes._SimpleCData,), {"_type_": "s"})(b"a" * sizeof(c_void_p)).value)
