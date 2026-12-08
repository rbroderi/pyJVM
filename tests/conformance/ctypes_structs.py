"""N6 ticket 13: structures and unions, compared with the host CPython of the lane (3.13, 3.14, 3.15).
Layouts (sizes, alignments, offsets, bit-fields, _pack_, _align_, _layout_), CField, buffer_info, the _fields_ and
_anonymous_ rules, inheritance, __init__, byte order, field values and the error texts. No addresses are printed; no
_pack_ structure is passed by value (amendment C1); memoryview formats and from_buffer of a bytearray belong to ticket 16."""
import ctypes
import os
import sys
import _ctypes
from ctypes import (POINTER, BigEndianStructure, LittleEndianStructure, Structure, Union, alignment, c_bool, c_byte,
                    c_char, c_char_p, c_double, c_float, c_int, c_long, c_longdouble, c_longlong, c_short, c_ubyte,
                    c_uint, c_ulong, c_ushort, c_wchar, pointer, sizeof)

GE314 = sys.version_info >= (3, 14)
V313 = sys.version_info < (3, 14)
print("os", os.name)


def show(label, fn):
    try:
        r = fn()
    except BaseException as exc:
        r = "!%s: %s" % (type(exc).__name__, exc)
    print(label, "\t", r, flush=True)


def make(base, fields, **attrs):
    return type("T", (base,), dict(_fields_=fields, **attrs))


def layout(cls):
    names = [f[0] for f in cls._fields_]
    return (sizeof(cls), alignment(cls), [(getattr(cls, n).offset, getattr(cls, n).size) for n in names])


class Sample(Structure):
    _fields_ = [("a", c_char), ("b", c_int), ("c", c_short, 3), ("d", c_short, 5), ("e", c_double)]


print("== layouts")
show("Sample", lambda: layout(Sample))
show("empty struct", lambda: layout(make(Structure, [])))
show("char,short,int,double", lambda: layout(make(Structure, [("a", c_char), ("b", c_short), ("c", c_int), ("d", c_double)])))
show("double,char", lambda: layout(make(Structure, [("a", c_double), ("b", c_char)])))
show("pack 1", lambda: layout(make(Structure, [("a", c_char), ("b", c_int), ("c", c_short)], _pack_=1)))
show("pack 2", lambda: layout(make(Structure, [("a", c_char), ("b", c_int), ("c", c_double)], _pack_=2)))
show("pack 4", lambda: layout(make(Structure, [("a", c_char), ("b", c_int), ("c", c_double)], _pack_=4)))
show("pack 3", lambda: make(Structure, [("a", c_char)], _pack_=3))
show("pack -1", lambda: make(Structure, [("a", c_char)], _pack_=-1))
show("pack 'x'", lambda: make(Structure, [("a", c_char)], _pack_="x"))
show("pack 2**40", lambda: make(Structure, [("a", c_int)], _pack_=2 ** 40))
show("pack 1.0", lambda: make(Structure, [("a", c_int)], _pack_=1.0))
show("array field", lambda: layout(make(Structure, [("a", c_char), ("b", c_int * 3), ("c", c_char)])))
show("nested struct", lambda: layout(make(Structure, [("a", c_char), ("b", Sample), ("c", c_char)])))
show("pointer field", lambda: layout(make(Structure, [("a", c_char), ("b", POINTER(c_int)), ("c", c_char_p)])))
show("longdouble", lambda: layout(make(Structure, [("a", c_char), ("b", c_longdouble)])))
show("c_long/c_wchar", lambda: layout(make(Structure, [("a", c_char), ("b", c_long), ("c", c_wchar), ("d", c_ulong)])))
show("bit-fields int", lambda: layout(make(Structure, [("a", c_int, 3), ("b", c_int, 5), ("c", c_int, 30), ("d", c_int)])))
show("bit-fields mixed", lambda: layout(make(Structure, [("a", c_byte, 3), ("b", c_int, 3), ("c", c_short, 3), ("d", c_byte, 2)])))
show("bit-fields packed", lambda: layout(make(Structure, [("a", c_char), ("b", c_int, 3), ("c", c_short, 3), ("d", c_int, 30)], _pack_=1)))
show("bit-field zero width", lambda: layout(make(Structure, [("a", c_int, 0)])))
show("bit-field too wide", lambda: make(Structure, [("a", c_int, 40)]))
show("bit-field 2**40", lambda: make(Structure, [("a", c_int, 2 ** 40)]))
show("bit-field 1.5", lambda: make(Structure, [("a", c_int, 1.5)]))
show("bit-field of char_p", lambda: make(Structure, [("a", c_char_p, 4)]))
show("bit-field of float", lambda: make(Structure, [("a", c_float, 4)]))
show("bit-field of array", lambda: make(Structure, [("a", c_int * 2, 4)]))
show("bit-field of c_wchar", lambda: make(Structure, [("a", c_wchar, 3)]))
show("bit-field of c_char", lambda: make(Structure, [("a", c_char, 3)]))
show("bit-field bool", lambda: layout(make(Structure, [("a", c_bool, 1), ("b", c_bool, 1)])))
show("union", lambda: layout(make(Union, [("a", c_char), ("b", c_int), ("c", c_double)])))
show("union with array", lambda: layout(make(Union, [("a", c_char * 9), ("b", c_int)])))
show("union packed", lambda: layout(make(Union, [("a", c_char * 9), ("b", c_int)], _pack_=1)))
show("union bit-fields", lambda: layout(make(Union, [("a", c_int, 3), ("b", c_int, 5), ("c", c_short, 2), ("d", c_int)])))
show("union bit-fields 2", lambda: layout(make(Union, [("a", c_int, 3), ("b", c_char), ("c", c_int, 4)])))
show("struct with union", lambda: layout(make(Structure, [("a", c_char), ("u", make(Union, [("x", c_int), ("y", c_short)]))])))
show("big-endian struct", lambda: layout(make(BigEndianStructure, [("a", c_char), ("b", c_int), ("c", c_short)])))
show("big-endian bit-fields", lambda: layout(make(BigEndianStructure, [("a", c_int, 3), ("b", c_int, 5), ("c", c_short, 4)])))
show("little-endian struct", lambda: layout(make(LittleEndianStructure, [("a", c_char), ("b", c_int)])))
show("big-endian union", lambda: layout(make(ctypes.BigEndianUnion, [("a", c_char), ("b", c_int)])))
show("little-endian union", lambda: layout(make(ctypes.LittleEndianUnion, [("a", c_int), ("b", c_short)])))
show("big-endian with pointer", lambda: make(BigEndianStructure, [("a", POINTER(c_int))]))
show("_swappedbytes_", lambda: getattr(make(BigEndianStructure, [("a", c_int)]), "_swappedbytes_", "absent"))
if GE314:
    show("_layout_ ms", lambda: layout(make(Structure, [("a", c_char), ("b", c_int), ("c", c_short, 3)], _layout_="ms")))
    show("_layout_ gcc-sysv", lambda: layout(make(Structure, [("a", c_char), ("b", c_int), ("c", c_short, 3)], _layout_="gcc-sysv")))
    show("_layout_ bad", lambda: make(Structure, [("a", c_char)], _layout_="x"))
    show("_align_ 16", lambda: layout(make(Structure, [("a", c_char), ("b", c_int)], _align_=16)))
    show("_align_ 3", lambda: make(Structure, [("a", c_char)], _align_=3))
    show("_align_ -1", lambda: make(Structure, [("a", c_int)], _align_=-1))
    show("_align_ 'x'", lambda: make(Structure, [("a", c_int)], _align_="x"))
    show("_align_ with pack", lambda: layout(make(Structure, [("a", c_char), ("b", c_int)], _align_=8, _pack_=1)))

print("== CField")
show("repr b", lambda: repr(Sample.b))
show("repr c", lambda: repr(Sample.c))
show("bit-field sizes", lambda: (Sample.c.size, Sample.d.size, Sample.c.offset, Sample.d.offset))
show("class", lambda: (type(Sample.b).__name__, type(Sample.b).__qualname__, type(Sample.b).__module__,
                       [c.__name__ for c in type(Sample.b).__mro__]))
show("set foo", lambda: setattr(Sample.b, "foo", 1))
show("del foo", lambda: delattr(Sample.b, "foo"))
show("set offset", lambda: setattr(Sample.b, "offset", 1))
show("del offset", lambda: delattr(Sample.b, "offset"))
show("set size", lambda: setattr(Sample.b, "size", 1))
show("__get__ None", lambda: Sample.b.__get__(None, Sample) is Sample.b)
show("__get__ None None", lambda: Sample.b.__get__(None))
show("__get__ 5", lambda: Sample.b.__get__(5))
show("__set__ 5", lambda: Sample.b.__set__(5, 1))
show("__delete__ 5", lambda: Sample.b.__delete__(5))
show("__delete__ inst", lambda: Sample.b.__delete__(Sample()))
show("del inst.b", lambda: delattr(Sample(), "b"))
if GE314:
    show("members", lambda: [(f, getattr(Sample.c, f)) for f in ("name", "byte_offset", "byte_size", "bit_offset",
                                                                  "bit_size", "is_bitfield", "is_anonymous")])
    show("type", lambda: Sample.b.type.__name__)
    show("set name", lambda: setattr(Sample.b, "name", 1))
    show("del name", lambda: delattr(Sample.b, "name"))
    show("set bit_size", lambda: setattr(Sample.b, "bit_size", 1))
    show("del is_anonymous", lambda: delattr(Sample.b, "is_anonymous"))
    show("CField()", lambda: ctypes.CField())
    base = dict(name="a", type=c_int, byte_size=4, byte_offset=0, index=0, _internal_use=True)
    show("CField not internal", lambda: ctypes.CField(**dict(base, _internal_use=False)))
    show("CField ok", lambda: (lambda f: (repr(f), f.bit_size, f.size, f.is_bitfield))(ctypes.CField(**base)))
    for kw in [dict(byte_size=-1), dict(type=5), dict(byte_size=2), dict(type=c_float, bit_size=2, bit_offset=0),
               dict(bit_size=0, bit_offset=0), dict(bit_size=3, bit_offset=300), dict(bit_size=30, bit_offset=3),
               dict(bit_offset=3), dict(type=c_char, byte_size=1, bit_size=1, bit_offset=0),
               dict(bit_size=3, bit_offset=2)]:
        show("CField %s" % sorted(kw.items()), lambda kw=kw: repr(ctypes.CField(**dict(base, **kw))))
else:
    show("CField name absent", lambda: hasattr(ctypes, "CField"))
    show("CField()", lambda: type(Sample.b)())
    show("CField attrs", lambda: [hasattr(Sample.b, n) for n in ("name", "type", "byte_offset")])

print("== buffer_info")
show("int", lambda: _ctypes.buffer_info(5))
show("Structure", lambda: _ctypes.buffer_info(Structure))
show("Sample", lambda: _ctypes.buffer_info(Sample))
show("Sample()", lambda: _ctypes.buffer_info(Sample()))
show("c_int", lambda: _ctypes.buffer_info(c_int))
show("array", lambda: _ctypes.buffer_info((c_int * 2) * 3))
show("pointer", lambda: _ctypes.buffer_info(POINTER(c_int)))
show("c_char_p", lambda: _ctypes.buffer_info(c_char_p))
show("be int", lambda: _ctypes.buffer_info(c_int.__ctype_be__))
show("_SimpleCData", lambda: _ctypes.buffer_info(_ctypes._SimpleCData))
show("empty", lambda: _ctypes.buffer_info(type("E", (Structure,), {})))
show("functype", lambda: _ctypes.buffer_info(ctypes.CFUNCTYPE(c_int)))

print("== instances")
s = Sample(b"x", 7, 3, 9, 1.5)
show("values", lambda: (s.a, s.b, s.c, s.d, s.e))
show("bit-field wrap", lambda: (setattr(s, "c", 5), s.c, setattr(s, "d", 40), s.d)[1::2])
show("kwargs", lambda: (lambda t: (t.b, t.e))(Sample(b=3, e=2.0)))
show("too many", lambda: Sample(1, 2, 3, 4, 5, 6))
show("unknown kw", lambda: type(Sample(zz=1)).__name__)
show("duplicate", lambda: Sample(7, a=b"y"))
show("positional and other kw", lambda: (lambda t: (t.a, t.b))(Sample(7, b=1)))
show("bad type", lambda: Sample(b"x", "y"))
show("no attribute", lambda: s.zz)
show("sizeof(s)", lambda: sizeof(s))
show("bytes(s)", lambda: bytes(s)[0:4])
show("from_buffer_copy", lambda: Sample.from_buffer_copy(bytes(Sample(b"z", 5, 1, 2, 3.0))).b)


class BF(Structure):
    _fields_ = [("a", c_int, 3), ("b", c_uint, 3), ("c", c_bool, 1), ("d", c_longlong, 40), ("e", c_ubyte, 2)]


x = BF()
x.a = 5
x.b = 9
x.c = 2
x.d = -1
x.e = 7
show("bit-field values", lambda: (x.a, x.b, x.c, x.d, x.e, bytes(x).hex()))
show("bit-field negative", lambda: (setattr(x, "a", -4), x.a)[1])
show("bit-field str", lambda: setattr(x, "a", "s"))
show("bit-field float", lambda: setattr(x, "a", 1.5))
show("bit-field big", lambda: (setattr(x, "d", 2 ** 40 + 3), x.d)[1])


class BE(BigEndianStructure):
    _fields_ = [("a", c_int, 3), ("b", c_ushort, 12), ("c", c_short)]


y = BE()
y.a = -2
y.b = 0xABC
y.c = 0x102
show("big-endian values", lambda: (y.a, hex(y.b), y.c, bytes(y).hex(), repr(BE.a), repr(BE.b)))
show("big-endian bytes", lambda: bytes(make(BigEndianStructure, [("a", c_int), ("b", c_short)])(1, 2)))
show("little-endian bytes", lambda: bytes(make(LittleEndianStructure, [("a", c_int), ("b", c_short)])(1, 2)))
SB = make(BigEndianStructure, [("a", c_int, 3), ("b", c_int, 5), ("c", c_short, 4)])
show("big-endian bit-field bytes", lambda: (lambda v: (setattr(v, "a", 3), setattr(v, "b", 7), setattr(v, "c", 5),
                                                       bytes(v).hex(), v.a, v.b, v.c)[3:])(SB()))

print("== field stores")


class S2(Structure):
    _fields_ = [("a", c_char * 4), ("w", c_wchar * 3), ("p", c_char_p)]


s2 = S2()
show("char array", lambda: (setattr(s2, "a", b"abcd"), s2.a, bytes(s2)[:4])[1:])
show("char array short", lambda: (setattr(s2, "a", b"x"), s2.a, bytes(s2)[:4])[1:])
show("char array long", lambda: setattr(s2, "a", b"abcde"))
show("char array instance", lambda: setattr(s2, "a", (c_char * 4)()))
show("wchar array", lambda: (setattr(s2, "w", "hi"), repr(s2.w), s2._objects)[1:])
show("wchar array long", lambda: setattr(s2, "w", "hiya"))
show("wchar array bytes", lambda: setattr(s2, "w", b"x"))
show("c_char_p field", lambda: (lambda o: (o.p, o._objects))(make(Structure, [("p", c_char_p)])(b"hi")))


class SI(Structure):
    _fields_ = [("a", c_int), ("b", c_int, 3)]


class T2(Structure):
    _fields_ = [("s", SI), ("p", POINTER(c_int)), ("c", c_char)]


t2 = T2()
show("set bit-field str", lambda: SI.b.__set__(SI(), "x"))
show("set c_short", lambda: SI.a.__set__(SI(), c_short(3)))
show("set 2**70", lambda: (lambda v: (SI.a.__set__(v, 2 ** 70), v.a)[1])(SI()))
show("struct from 5", lambda: setattr(t2, "s", 5))
show("struct from c_int", lambda: setattr(t2, "s", c_int(1)))
show("struct from tuple", lambda: (setattr(t2, "s", (1, 2)), t2.s.a, t2.s.b)[1:])
show("struct from long tuple", lambda: setattr(t2, "s", (1, 2, 3, 4)))
show("pointer from 5", lambda: setattr(t2, "p", 5))
show("pointer from None", lambda: (setattr(t2, "p", None), bool(t2.p))[1])
show("char from 5", lambda: setattr(t2, "c", 5))
show("char from str", lambda: setattr(t2, "c", "x"))
show("nested assignment copies", lambda: (lambda o: (setattr(o, "b", Sample(b"q", 1)), o.b.b)[1])(make(Structure, [("a", c_int), ("b", Sample)])()))
show("nested view", lambda: (lambda o: (setattr(o.b, "b", 11), o.b.b, o.b._b_base_ is o)[1:])(make(Structure, [("a", c_int), ("b", Sample)])()))
show("array field values", lambda: (lambda o: (o.v[1], list(o.v)))(make(Structure, [("v", c_int * 3)])((1, 2, 3))))
show("pointer field value", lambda: (lambda v: make(Structure, [("p", POINTER(c_int))])(pointer(v)).p.contents.value)(c_int(6)))

print("== _fields_ rules")
show("final", lambda: setattr(Sample, "_fields_", []))
show("not a list", lambda: make(Structure, 5))
show("item not tuple", lambda: make(Structure, [5]))
show("item a list", lambda: make(Structure, [["a", c_int]]))
show("tuple of tuples", lambda: layout(make(Structure, (("a", c_int),))))
show("empty dict", lambda: sizeof(make(Structure, {})))
show("dict", lambda: sizeof(make(Structure, {"a": c_int})))
show("dict union", lambda: sizeof(make(Union, {})))
show("abstract pack -1", lambda: setattr(type("A", (Structure,), {"_abstract_": 1, "_pack_": -1}), "_fields_", [("a", c_int)]))
show("abstract fields", lambda: setattr(type("A", (Structure,), {"_abstract_": 1}), "_fields_", [("a", c_int)]))
show("abstract not a sequence", lambda: setattr(type("A", (Structure,), {"_abstract_": 1}), "_fields_", 5))


def grown_anonymous(extra):
    inner = make(Structure, [("x", c_int)])
    inner._fields_.append(extra)   # the list object stays the class attribute; MakeFields reads it again
    return type("Outer", (Structure,), {"_anonymous_": ("i",), "_fields_": [("i", inner)]}).x.offset


show("anonymous member pair of one", lambda: grown_anonymous(("r",)))
show("anonymous member pair of four", lambda: grown_anonymous(("r", c_int, 1, 2)))
show("anonymous member empty pair", lambda: grown_anonymous(()))
show("item bad length", lambda: make(Structure, [("a",)]))
show("name not str", lambda: make(Structure, [(5, c_int)]))
show("name bytes", lambda: make(Structure, [(b"a", c_int)]))
show("name non-ascii", lambda: make(Structure, [("\xe9", c_int)]).__dict__["\xe9"].offset)
show("type not a type", lambda: make(Structure, [("a", 5)]))
show("type Structure", lambda: make(Structure, [("a", Structure)]))
show("duplicate names", lambda: layout(make(Structure, [("a", c_int), ("a", c_char)])))
show("abstract field", lambda: make(Structure, [("a", type("A", (Structure,), {"_abstract_": 1}))]))
show("abstract instance", lambda: type("A", (Structure,), {"_abstract_": 1})())
show("incomplete instance", lambda: sizeof(type("E4", (Structure,), {})()))
show("empty later", lambda: (lambda c: (setattr(c, "_fields_", []), sizeof(c))[1])(type("E", (Structure,), {})))
E2 = type("E2", (Structure,), {})
show("first", lambda: setattr(E2, "_fields_", [("a", c_int)]))
show("second", lambda: setattr(E2, "_fields_", [("b", c_int)]))
show("instance before fields", lambda: (lambda c: (c(), setattr(c, "_fields_", [("a", c_int)])))(type("E3", (Structure,), {})))
Self = type("Self", (Structure,), {})
show("self field", lambda: setattr(Self, "_fields_", [("s", Self)]))
show("self pointer", lambda: (lambda N: (setattr(N, "_fields_", [("v", c_int), ("next", POINTER(N))]),
                                        N(3).next.__class__.__name__)[1])(type("N", (Structure,), {})))
F = type("F", (Structure,), {})
show("failed setattr", lambda: setattr(F, "_fields_", [("a", 5)]))
# B9: on 3.13 a failed setattr of _fields_ still replaces _fields_ (CPython sets the attribute before the layout)
show("after failed setattr", lambda: F.__dict__.get("_fields_", "unset"))
for t in (Structure, Union):
    show("sizeof " + t.__name__, lambda t=t: sizeof(t))
    show("alignment " + t.__name__, lambda t=t: alignment(t))
show("Structure()", lambda: sizeof(Structure()))
show("from_address abstract", lambda: Structure.from_address(0))

print("== inheritance")
Base = make(Structure, [("a", c_int)])
Derived = type("D", (Base,), {"_fields_": [("b", c_char)]})
show("derived layout", lambda: (sizeof(Derived), Derived.a.offset, Derived.b.offset, [f[0] for f in Derived._fields_]))
show("derived values", lambda: (lambda d: (d.a, d.b))(Derived(1, b"z")))
show("derived isinstance", lambda: isinstance(Derived(), Base))
show("derived mro", lambda: [c.__name__ for c in Derived.__mro__])
show("base final", lambda: setattr(Base, "_fields_", [("x", c_int)]))
Plain = type("Plain", (Base,), {})
show("plain subclass", lambda: (sizeof(Plain), alignment(Plain), repr(Plain.a)))
show("plain subclass fields", lambda: (setattr(Plain, "_fields_", [("x", c_int)]), sizeof(Plain), Plain.x.offset)[1:])
show("union subclass layout", lambda: (lambda U: (sizeof(U), U.b.offset))(type("U2", (type("U1", (Union,), {"_fields_": [("a", c_int)]}),), {"_fields_": [("b", c_double)]})))
P = make(Structure, [("x", c_int), ("y", c_int)])
Q = type("Q", (P,), {"_fields_": [("z", c_int)]})
show("init inherited", lambda: (lambda q: (q.x, q.y, q.z))(Q(1, 2, 3)))
show("init too many", lambda: Q(1, 2, 3, 4))
show("init duplicate", lambda: Q(1, x=2))
show("init mixed", lambda: (lambda q: (q.x, q.y, q.z))(Q(1, z=5)))
show("derived offsets", lambda: (Q.z.offset, Q.x.offset, sizeof(Q), [f[0] for f in Q._fields_]))
show("derived pack", lambda: layout(type("DP", (make(Structure, [("a", c_char)], _pack_=1),), {"_fields_": [("b", c_int)]})))
show("derived bit-fields", lambda: layout(type("DB", (make(Structure, [("a", c_char), ("b", c_int, 3)], _pack_=1),), {"_fields_": [("e", c_char)]})))
show("array of struct", lambda: (sizeof(Base * 2), (Base * 2)._type_.__name__))
show("from_param tuple", lambda: type(Base.from_param((1,))).__name__)
show("from_param long tuple", lambda: Base.from_param((1, 2)))
show("from_param int", lambda: Base.from_param(5))
show("from_param None", lambda: Base.from_param(None))
show("module of type()", lambda: type("Q", (Structure,), {}).__module__ == __name__)

print("== anonymous")
Inner = make(Union, [("x", c_int), ("y", c_float)])
Outer = type("Outer", (Structure,), {"_anonymous_": ("u",), "_fields_": [("tag", c_int), ("u", Inner)]})
show("access", lambda: (lambda o: (setattr(o, "x", 5), o.u.x, o.x)[1:])(Outer()))
show("offsets", lambda: (Outer.x.offset, Outer.u.offset, sizeof(Outer)))
show("missing", lambda: type("Bad", (Structure,), {"_anonymous_": ("nope",), "_fields_": [("a", c_int)]}))
show("before fields", lambda: type("Bad2", (Structure,), {"_anonymous_": ("u",)}).__name__)
show("non-aggregate", lambda: layout(type("Bad3", (Structure,), {"_anonymous_": ("a",), "_fields_": [("a", c_int)]})))
show("int", lambda: type("Q", (Structure,), {"_anonymous_": 5}))
show("int with fields", lambda: type("Q", (Structure,), {"_anonymous_": 5, "_fields_": [("a", c_int)]}))
show("int name", lambda: type("Q", (Structure,), {"_fields_": [("a", c_int)], "_anonymous_": [5]}))
show("str", lambda: type("Q", (Structure,), {"_fields_": [("a", c_int)], "_anonymous_": "a"}))
show("class attribute", lambda: type("Q", (Structure,), {"_anonymous_": ["a"], "_fields_": [("a", c_int), ("b", c_int)], "a": 1}))
In = make(Structure, [("p", c_int), ("q", c_short)])
Mid = type("Mid", (Union,), {"_anonymous_": ["i"], "_fields_": [("i", In), ("r", c_double)]})
Top = type("Top", (Structure,), {"_anonymous_": ("m",), "_fields_": [("t", c_char), ("m", Mid)]})
show("nested anonymous", lambda: (repr(Top.p), repr(Top.q), repr(Top.r), repr(Top.m), hasattr(Top, "i")))
show("nested values", lambda: (lambda o: (setattr(o, "p", 7), setattr(o, "q", 3), o.p, o.m.i.p, o.q, o._objects)[2:])(Top()))
if GE314:
    show("is_anonymous", lambda: (Top.m.is_anonymous, Top.p.is_anonymous))

print("== unions")
U = make(Union, [("i", c_int), ("c", c_char * 4), ("d", c_double)])
show("assignment", lambda: (lambda u: (setattr(u, "i", 0x01020304), bytes(u.c), sizeof(u))[1:])(U()))
show("kwargs", lambda: U(i=5).i)
show("positional", lambda: U(7).i)
show("positional too many", lambda: type(U(7, b"abcd")).__name__)
UB = make(Union, [("a", c_byte, 4), ("b", c_longlong, 2)])  # 3.13 on Linux: b's type is wider than the union
# 3.13 on Linux puts b at offset -1, so CPython stores its bits before the union; byte 0 differs (PATCHES.md).
show("union wide bit-field", lambda: (lambda u: (setattr(u, "b", 3), setattr(u, "a", -2), u.a, u.b,
                                                 bytes(u)[1:].hex(), sizeof(u))[2:])(UB()))
show("union wide bit-field 2", lambda: (lambda u: (setattr(u, "a", 5), setattr(u, "b", -1), u.a, u.b,
                                                   bytes(u)[1:].hex())[2:])(UB()))
U1s = make(Union, [("a", c_char * 16)])
U2s = make(U1s, [("i", c_int)])  # smaller than its base: every write below stays inside CPython's 16-byte inline buffer
show("union subclass smaller", lambda: (sizeof(U2s), U2s.a.size, U2s.i.size))
show("union subclass write a", lambda: (lambda u: (setattr(u, "a", b"x" * 16), u.a, u.i, bytes(u), sizeof(u))[1:])(U2s()))
show("union subclass resize", lambda: (lambda u: (setattr(u, "a", b"y" * 15), ctypes.resize(u, 8), u.a, sizeof(u),
                                                  bytes(u))[2:])(U2s()))
show("union subclass array", lambda: (lambda a: (setattr(a[0], "a", b"z" * 16), a[0].a, a[1].i, a[2].i,
                                                 sizeof(a))[1:])((U2s * 3)()))
show("union subclass member", lambda: (lambda s: (setattr(s.u, "a", b"w" * 16), s.u.a, s.u.i,
                                                  sizeof(s))[1:])(make(Structure, [("u", U2s)])()))
show("union subclass copy", lambda: (lambda u: (u.a, u.i))(U2s.from_buffer_copy(b"q" * 4)))
show("union bit-field",lambda: repr(make(Union, [("a", c_int, 3), ("b", c_int, 5)]).b))

print("== classes")
show("modules", lambda: (Structure.__module__, Union.__module__, type(Structure).__name__, type(Union).__name__))
show("docs", lambda: (Structure.__doc__, Union.__doc__, type(Structure).__doc__, type(Union).__doc__))
show("mros", lambda: ([c.__name__ for c in Structure.__mro__], [c.__name__ for c in type(Structure).__mro__],
                      [c.__name__ for c in Union.__mro__], [c.__name__ for c in type(Union).__mro__]))
show("struct field is CField", lambda: type(Sample.a).__name__)
