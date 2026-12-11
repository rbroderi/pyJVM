"""N6 ticket 16: buffers, pickling, audit events and PEP 3118 views of ctypes objects, compared with the host CPython of the
lane (3.13, 3.14, 3.15). memoryview of every kind of ctypes object (format, shape, ndim, itemsize, strides, tolist, item
access, slices, cast, eq, toreadonly, release), bytes(), readinto, from_buffer and from_buffer_copy (offsets, errors, the
order of the checks per lane), pickling and __setstate__, the audit events the module raises, and memoryview_at.
Not here: the pyJVM-only text for a bytearray or mmap source of from_buffer (tests/test_ctypes_pyjvm.py), an array.array
source (ctypes_from_buffer_array.py), and no address is printed."""
import array
import ctypes
import io
import operator
import os
import pickle
import sys
import _ctypes
from ctypes import (POINTER, Structure, Union, addressof, c_bool, c_char, c_char_p, c_double, c_int, c_short, c_ubyte,
                    c_ushort, c_void_p, c_wchar, pointer, py_object, sizeof)

GE314 = sys.version_info >= (3, 14)
V313 = sys.version_info < (3, 14)
print("os", os.name)


def show(label, fn):
    try:
        r = fn()
    except BaseException as exc:
        r = "!%s: %s" % (type(exc).__name__, exc)
    print(label, "\t", r, flush=True)


class Sample(Structure):
    _fields_ = [("a", c_char), ("b", c_int), ("c", c_short, 3), ("d", c_short, 5), ("e", c_double)]


class Two(Structure):
    _fields_ = [("x", c_ubyte), ("y", c_ubyte)]


class Pt(Structure):
    _fields_ = [("x", c_int), ("y", c_int)]


class Inner(Structure):
    _fields_ = [("a", c_short)]


class Outer(Structure):
    _fields_ = [("i", Inner), ("n", c_int)]


class U(Union):
    _fields_ = [("i", c_int), ("b", c_ubyte * 4)]


class WithPtr(Structure):
    _fields_ = [("p", POINTER(c_int))]


def mk_cint():
    return c_int(5)


def mk_cubyte():
    return c_ubyte(200)


def mk_cdouble():
    return c_double(1.5)


def mk_cchar():
    return c_char(b"a")


def mk_cbool():
    return c_bool(True)


def mk_cwchar():
    return c_wchar("x")


def mk_cvoidp():
    return c_void_p(0)


def mk_arr_int3():
    return (c_int * 3)(1, 2, 3)


def mk_arr_ubyte3():
    return (c_ubyte * 3)(1, 2, 3)


def mk_arr_char4():
    return (c_char * 4)(b"a", b"b")


def mk_arr_double2():
    return (c_double * 2)(1.5, 2.5)


def mk_arr_2x2():
    return ((c_int * 2) * 2)()


def mk_arr_empty():
    return (c_int * 0)()


def mk_two():
    return Two(1, 2)


def mk_sample():
    return Sample(b"k", 3, 2, 7, 0.5)


def mk_union():
    return U(5)


SUBJECTS = [
    ("c_int", mk_cint), ("c_ubyte", mk_cubyte), ("c_double", mk_cdouble), ("c_char", mk_cchar), ("c_bool", mk_cbool),
    ("c_wchar", mk_cwchar), ("c_void_p", mk_cvoidp), ("c_int*3", mk_arr_int3), ("c_ubyte*3", mk_arr_ubyte3),
    ("c_char*4", mk_arr_char4), ("c_double*2", mk_arr_double2), ("(c_int*2)*2", mk_arr_2x2), ("c_int*0", mk_arr_empty),
    ("Two", mk_two), ("Sample", mk_sample), ("U", mk_union),
]


def op_len(m): return len(m)
def op_tolist(m): return m.tolist()
def op_get0(m): return m[0]
def op_getempty(m): return m[()]
def op_getneg(m): return m[-1]
def op_list(m): return list(m)
def op_slice(m): s = m[0:2]; return (type(s).__name__, s.nbytes)
def op_slice_info(m): s = m[0:2]; return (s.format, s.shape, s.nbytes)
def op_tobytes(m): return m.tobytes()
def op_hex(m): return m.hex()
def op_strides(m): return m.strides
def op_suboffsets(m): return m.suboffsets
def op_contig(m): return (m.c_contiguous, m.f_contiguous, m.contiguous)
def op_cast_B(m): c = m.cast("B"); return (c.format, c.shape, c.itemsize, c.tolist())
def op_cast_b(m): return m.cast("b").tolist()
def op_cast_c(m): return m.cast("c").tolist()
def op_cast_i(m): return m.cast("i").tolist()
def op_cast_shape(m): return m.cast("B", (m.nbytes,)).shape
def op_eq_bytes(m): return m == m.tobytes()
def op_eq_self(m): return m == m
def op_hash(m): return hash(m)
def op_toreadonly(m): r = m.toreadonly(); return (r.readonly, r.format, r.shape, r.itemsize)
def op_setitem0(m): return operator.setitem(m, 0, 1)
def op_setslice(m): return operator.setitem(m, slice(0, 1), b"\x01")
def op_bytes(m): return bytes(m)
def op_repr(m): return repr(m).split(" at ")[0]
def op_iter(m): return next(iter(m))
def op_mv_of_mv(m): x = memoryview(m); return (x.format, x.shape, x.itemsize, x.ndim, x.readonly, x.nbytes)
def op_mv_of_ro(m): x = memoryview(m.toreadonly()); return (x.format, x.shape, x.readonly)
def op_ro_slice(m): x = m.toreadonly()[0:1] if m.ndim else None; return None if x is None else (x.readonly, x.format)
def op_ro_cast(m): x = m.toreadonly().cast("B"); return (x.readonly, x.format)
def op_ro_eq(m): return m.toreadonly() == m
def op_ro_write(m): return operator.setitem(m.toreadonly(), slice(0, 1), b"x")
def op_release(m): m.release(); return m.release()
def op_info(m): return (m.nbytes, m.itemsize, m.ndim, m.format, m.shape, m.readonly)
def op_obj_type(m): return type(m.obj).__name__
def op_contains(m): return 1 in m
def op_reversed(m): return list(reversed(m))
def op_bytes_slice(m): return bytes(m[0:1]) if m.ndim else None


OPS = [
    ("len", op_len), ("tolist", op_tolist), ("m[0]", op_get0), ("m[()]", op_getempty), ("m[-1]", op_getneg),
    ("list", op_list), ("m[0:2]", op_slice), ("m[0:2] info", op_slice_info), ("tobytes", op_tobytes), ("hex", op_hex),
    ("strides", op_strides), ("suboffsets", op_suboffsets), ("contiguous", op_contig), ("cast B", op_cast_B),
    ("cast b", op_cast_b), ("cast c", op_cast_c), ("cast i", op_cast_i), ("cast B shape", op_cast_shape),
    ("eq bytes", op_eq_bytes), ("eq self", op_eq_self), ("hash", op_hash), ("toreadonly", op_toreadonly),
    ("setitem 0", op_setitem0), ("slice assign", op_setslice), ("bytes()", op_bytes), ("repr", op_repr),
    ("iter", op_iter), ("memoryview of view", op_mv_of_mv), ("memoryview of readonly", op_mv_of_ro),
    ("readonly slice", op_ro_slice), ("readonly cast", op_ro_cast), ("readonly eq", op_ro_eq),
    ("readonly write", op_ro_write), ("release twice", op_release), ("info", op_info), ("obj type", op_obj_type),
    ("contains", op_contains), ("reversed", op_reversed), ("bytes of slice", op_bytes_slice),
]


def run_op(make, op):
    m = memoryview(make())
    return op(m)


print("== memoryview of ctypes objects")
for sname, make in SUBJECTS:
    print("--", sname)
    for oname, op in OPS:
        show(sname + " " + oname, lambda: run_op(make, op))


def get_ro_bytes_info():
    r = memoryview(b"abc").toreadonly()
    return (r.readonly, r.format, r.tobytes())


def get_ro_bytearray_info():
    b = bytearray(b"abc")
    r = memoryview(b).toreadonly()
    return (r.readonly, len(b), r.obj is b, r.tobytes())


def get_ro_bytearray_write():
    b = bytearray(b"abc")
    r = memoryview(b).toreadonly()
    return operator.setitem(r, 0, 1)


def get_ro_bytearray_shares():
    b = bytearray(b"abc")
    r = memoryview(b).toreadonly()
    b[0] = 120
    return r.tobytes()


def get_ro_released():
    m = memoryview(c_int(1))
    m.release()
    return m.toreadonly()


def get_ro_slice_cast():
    r = memoryview(bytearray(b"abcd"))[1:3].toreadonly()
    return (r.readonly, r.tobytes())


def get_ro_cast_h():
    r = memoryview(bytearray(b"abcd")).cast("H").toreadonly()
    return (r.readonly, r.format, r.tolist())


def get_ro_array_info():
    r = memoryview((c_int * 3)()).toreadonly()
    return (r.readonly, r.format, r.shape, r.nbytes)


def get_ro_from_buffer():
    return c_int.from_buffer(memoryview(bytearray(4)).toreadonly())


def get_ro_from_buffer_copy():
    return c_int.from_buffer_copy(memoryview(b"\x07\0\0\0").toreadonly()).value


print("== toreadonly and misc")
show("released attribute", lambda: (lambda m: (m.release(), m.format)[1])(memoryview(c_int(1))))
show("released toreadonly", get_ro_released)
show("toreadonly bytes", get_ro_bytes_info)
show("toreadonly bytearray", get_ro_bytearray_info)
show("toreadonly write", get_ro_bytearray_write)
show("toreadonly of readonly", lambda: memoryview(b"abc").toreadonly().readonly)
show("toreadonly hash", lambda: hash(memoryview(bytearray(b"abc")).toreadonly()))
show("toreadonly args", lambda: memoryview(b"abc").toreadonly(1))
show("toreadonly shares", get_ro_bytearray_shares)
show("toreadonly sliced", get_ro_slice_cast)
show("toreadonly cast H", get_ro_cast_h)
show("toreadonly array", get_ro_array_info)
show("toreadonly from_buffer", get_ro_from_buffer)
show("toreadonly from_buffer_copy", get_ro_from_buffer_copy)


def at_info(readonly):
    a = (c_int * 3)(1, 2, 3)
    m = ctypes.memoryview_at(addressof(a), 12, readonly=readonly)
    return (m.readonly, m.format, m.shape, m.nbytes)


def at_write():
    a = (c_int * 3)(1, 2, 3)
    m = ctypes.memoryview_at(addressof(a), 12)
    m.cast("B")[0] = 9
    return a[0]


def at_write_readonly():
    a = (c_int * 3)(1, 2, 3)
    m = ctypes.memoryview_at(addressof(a), 12, readonly=True)
    return operator.setitem(m.cast("B"), 0, 9)


if GE314:
    print("== memoryview_at")
    show("readonly", lambda: at_info(True))
    show("writable", lambda: at_info(False))
    show("write through B", at_write)
    show("readonly write", at_write_readonly)


# bytes(), readinto, from_buffer, from_buffer_copy
def rd_into(target):
    n = io.BytesIO(b"\x01\x00\x00\x00\x02\x00\x00\x00\x03\x00\x00\x00extra").readinto(target)
    return (n, list(target))


def fb_value(source, offset=0):
    a = source()
    v = c_int.from_buffer(a, offset)
    return v.value


def fb_shares():
    a = (c_int * 2)(1, 2)
    v = c_int.from_buffer(a, 4)
    v.value = 9
    return list(a)


def fb_struct():
    a = (c_int * 2)(7, 8)
    p = Pt.from_buffer(a)
    p.y = 10
    return (p.x, p.y, list(a))


def fb_array():
    a = (c_int * 3)(1, 2, 3)
    v = (c_int * 2).from_buffer(a, 4)
    return list(v)


def fb_keeps():
    a = (c_int * 2)(1, 2)
    v = c_int.from_buffer(a)
    return type(v._objects).__name__


def fb_of_ctypes_object():
    return c_int.from_buffer(c_int(7)).value


def fbc_value(data, offset=0):
    return c_int.from_buffer_copy(data, offset).value


def fbc_isolated():
    a = (c_int * 2)(1, 2)
    v = c_int.from_buffer_copy(a, 4)
    v.value = 5
    return (v.value, list(a))


def fbc_struct():
    p = Pt.from_buffer_copy(b"\x01\x00\x00\x00\x02\x00\x00\x00\x03")
    return (p.x, p.y)


def fbc_array():
    return list((c_int * 2).from_buffer_copy(b"\x01\x00\x00\x00\x02\x00\x00\x00"))


def buf_obj():
    return (c_int * 3)(1, 2, 3)


print("== bytes and readinto")
show("bytes c_int", lambda: bytes(c_int(5)))
show("bytes array", lambda: bytes(buf_obj()))
show("bytes struct", lambda: bytes(Pt(1, 2)))
show("bytes union", lambda: bytes(U(5)))
show("bytes char array", lambda: bytes((c_char * 3)(b"a", b"b", b"c")))
show("bytearray of array", lambda: bytearray(buf_obj()))
show("memoryview.tobytes", lambda: memoryview(buf_obj()).tobytes())
show("readinto array", lambda: rd_into(buf_obj()))
show("readinto c_int", lambda: rd_into(c_int(0)))
show("readinto struct", lambda: rd_into(Pt()))
show("sizeof memoryview", lambda: sizeof(c_int) == memoryview(c_int(1)).nbytes)

print("== from_buffer")
show("array", lambda: fb_value(buf_obj))
show("array offset 4", lambda: fb_value(buf_obj, 4))
show("array offset 8", lambda: fb_value(buf_obj, 8))
show("array offset 9", lambda: fb_value(buf_obj, 9))
show("shares", fb_shares)
show("struct", fb_struct)
show("array type", fb_array)
show("_objects", fb_keeps)
show("ctypes object", fb_of_ctypes_object)
show("memoryview of array", lambda: fb_value(lambda: memoryview(buf_obj())))
show("not a buffer int", lambda: c_int.from_buffer(5))
show("not a buffer str", lambda: c_int.from_buffer("abcd"))
show("not a buffer None", lambda: c_int.from_buffer(None))
show("offset str", lambda: c_int.from_buffer(buf_obj(), "a"))
show("offset float", lambda: c_int.from_buffer(buf_obj(), 1.5))
show("offset negative", lambda: c_int.from_buffer(buf_obj(), -1))
show("readonly source", lambda: c_int.from_buffer(b"abcd"))
show("readonly source negative", lambda: c_int.from_buffer(b"abcd", -1))
show("readonly memoryview", lambda: c_int.from_buffer(memoryview(b"abcd")))
show("small buffer", lambda: c_int.from_buffer((c_char * 2)()))
show("strided", lambda: c_int.from_buffer(memoryview(buf_obj()).cast("B")[::2]))
show("abstract", lambda: _ctypes._SimpleCData.from_buffer(buf_obj()))
show("abstract negative", lambda: _ctypes._SimpleCData.from_buffer(buf_obj(), -1))
show("abstract not a buffer", lambda: _ctypes._SimpleCData.from_buffer(5))
show("struct reaching past", lambda: Sample.from_buffer((c_char * 8)()))
show("struct exact", lambda: Sample.from_buffer((c_char * sizeof(Sample))()).a)

print("== from_buffer_copy")
show("bytes", lambda: fbc_value(b"\x07\x00\x00\x00"))
show("bytes offset", lambda: fbc_value(b"\x00\x07\x00\x00\x00", 1))
show("bytes short", lambda: fbc_value(b"\x07"))
show("offset too big", lambda: fbc_value(b"abcd", 2))
show("offset negative", lambda: fbc_value(b"abcd", -1))
show("offset str", lambda: fbc_value(b"abcd", "a"))
show("bytearray", lambda: fbc_value(bytearray(b"\x07\x00\x00\x00")))
show("memoryview", lambda: fbc_value(memoryview(b"\x07\x00\x00\x00")))
show("str", lambda: fbc_value("abcd"))
show("int", lambda: fbc_value(5))
show("None", lambda: fbc_value(None))
show("strided", lambda: fbc_value(memoryview(b"abcdefgh")[::2]))
show("ctypes array", fbc_isolated)
show("struct", fbc_struct)
show("array type", fbc_array)
show("abstract", lambda: _ctypes._SimpleCData.from_buffer_copy(b"abcd"))
show("abstract negative", lambda: _ctypes._SimpleCData.from_buffer_copy(b"abcd", -1))
show("copy is owned", lambda: c_int.from_buffer_copy(b"abcd")._b_needsfree_)
show("from_buffer is not owned", lambda: c_int.from_buffer(buf_obj())._b_needsfree_)


# pickling
def roundtrip(obj, protocol):
    return pickle.loads(pickle.dumps(obj, protocol))


def pickled_points():
    out = []
    for protocol in range(0, pickle.HIGHEST_PROTOCOL + 1):
        p = roundtrip(Pt(3, 4), protocol)
        out.append((p.x, p.y))
    return out


def pickled_nested():
    o = roundtrip(Outer(Inner(3), 4), 2)
    return (o.i.a, o.n)


class Arr3(ctypes.Array):
    _type_ = c_int
    _length_ = 3


def pickled_array():
    return list(roundtrip(Arr3(1, 2, 3), 2))


def pickled_attrs():
    x = c_int(5)
    x.extra = [1, 2]
    y = roundtrip(x, 2)
    return (y.value, y.extra, "_buffer" in vars(y) and False)


def pickled_union():
    u = roundtrip(U(5), 2)
    return (u.i, list(u.b))


def pickled_simple():
    return [roundtrip(c_int(-5), 2).value, roundtrip(c_double(2.5), 2).value, roundtrip(c_bool(True), 2).value,
            roundtrip(c_char(b"z"), 2).value]


def pickled_is_new():
    x = c_int(5)
    y = roundtrip(x, 2)
    return (y is x, y._b_needsfree_)


def reduce_shape(obj):
    r = obj.__reduce__()
    return (r[0].__module__, r[0].__name__, r[1][0].__name__, type(r[1][1]).__name__, type(r[1][1][1]).__name__)


def setstate_value(obj, *args):
    r = obj.__setstate__(*args)
    return (r, obj.value if hasattr(obj, "value") else list(obj))


def setstate_struct():
    p = Pt()
    p.__setstate__({}, b"\x01\x00\x00\x00\x02\x00\x00\x00")
    return (p.x, p.y)


def setstate_dict():
    x = c_int(0)
    x.__setstate__({"foo": 3}, b"\x01\x00\x00\x00")
    return (x.foo, x.value)


print("== pickle")
show("points all protocols", pickled_points)
show("nested", pickled_nested)
show("array", pickled_array)
show("attributes", pickled_attrs)
show("union", pickled_union)
show("simple types", pickled_simple)
show("a copy", pickled_is_new)
show("reduce shape", lambda: reduce_shape(c_int(5)))
show("reduce args", lambda: c_int(5).__reduce__(1))
show("reduce_ex", lambda: type(c_int(5).__reduce_ex__(2)).__name__)
show("reduce attrs", lambda: (lambda x: (setattr(x, "foo", 1), x.__reduce__()[1][1][0])[1])(c_int(5)))
show("reduce pointer", lambda: pointer(c_int(1)).__reduce__())
show("reduce struct with pointer", lambda: WithPtr().__reduce__())
show("reduce c_char_p", lambda: c_char_p().__reduce__())
show("reduce c_void_p", lambda: c_void_p().__reduce__())
show("reduce array of pointers", lambda: (POINTER(c_int) * 2)().__reduce__())
show("reduce py_object", lambda: py_object(1).__reduce__())
show("dumps pointer", lambda: pickle.dumps(pointer(c_int(1))))
show("dumps c_char_p", lambda: pickle.dumps(c_char_p(b"x")))
show("_unpickle", lambda: _ctypes._unpickle(c_int, ({}, b"\x05\x00\x00\x00")).value)
show("_unpickle not tuple", lambda: _ctypes._unpickle(c_int, 5))
show("_unpickle list", lambda: _ctypes._unpickle(c_int, [{}, b"\x05\x00\x00\x00"]))
show("_unpickle one argument", lambda: _ctypes._unpickle(c_int))
show("_unpickle empty tuple", lambda: _ctypes._unpickle(c_int, ()))
show("_unpickle abstract", lambda: _ctypes._unpickle(_ctypes._SimpleCData, ({}, b"")))
show("_unpickle name", lambda: (_ctypes._unpickle.__name__, _ctypes._unpickle.__module__))
show("setstate no arguments", lambda: c_int(0).__setstate__())
show("setstate one argument", lambda: c_int(0).__setstate__(({}, b"")))
show("setstate ok", lambda: setstate_value(c_int(0), {}, b"\x07\x00\x00\x00"))
show("setstate three arguments", lambda: c_int(0).__setstate__({}, b"", 1))
show("setstate dict is int", lambda: c_int(0).__setstate__(1, b"x"))
show("setstate dict is list", lambda: c_int(0).__setstate__([], b"x"))
show("setstate data int", lambda: c_int(0).__setstate__({}, 5))
show("setstate data str", lambda: c_int(0).__setstate__({}, "ab"))
show("setstate data bytearray", lambda: c_int(0).__setstate__({}, bytearray(b"ab")))
show("setstate data memoryview", lambda: c_int(0).__setstate__({}, memoryview(b"ab")))
show("setstate short data", lambda: setstate_value(c_int(0x01020304), {}, b"\x07"))
show("setstate long data", lambda: setstate_value(c_int(0), {}, b"\x07\x00\x00\x00\x09\x09"))
show("setstate dict update", setstate_dict)
show("setstate array", lambda: setstate_value((c_int * 2)(), {}, b"\x01\x00\x00\x00\x02\x00\x00\x00"))
show("setstate struct", setstate_struct)
show("setstate keywords", lambda: c_int(0).__setstate__(a=1))
show("setstate data array.array", lambda: c_int(0).__setstate__({}, array.array("i", [7])))
show("setstate data ctypes int", lambda: setstate_value(c_int(0), {}, c_int(3)))
show("setstate data ctypes array", lambda: setstate_value(c_int(0), {}, (c_int * 2)(3, 4)))
show("setstate data None", lambda: c_int(0).__setstate__({}, None))


# fix round 1: strided and reversed slices, the exporter, wide byte items, 0-dim writes, the dunder methods
class UW(Union):
    _fields_ = [("a", c_ushort), ("b", c_ubyte)]


def sv():
    return memoryview((c_char * 8)(*b"abcdefgh"))


def ua_make():
    ua = (UW * 3)()
    ua[1].a = 0x605
    return ua


def ua_info():
    m = memoryview(ua_make())
    return (m.format, m.shape, m.itemsize, m.strides, m.nbytes)


def ua_set():
    ua = ua_make()
    m = memoryview(ua)
    m[2] = 7
    return (m.tolist(), ua[2].a)


def ua_readonly_set():
    m = memoryview(ua_make()).toreadonly()
    m[0] = 1


def ua_bad_value():
    m = memoryview(ua_make())
    m[0] = 300


def ua_bad_index():
    return memoryview(ua_make())[3]


def un_set_tuple():
    u = UW()
    u.a = 0x0102
    m = memoryview(u)
    m[()] = 7
    return u.a


def un_set_ellipsis():
    u = UW()
    u.a = 0x0102
    m = memoryview(u)
    m[...] = 9
    return u.a


def un_ellipsis_is_self():
    m = memoryview(UW())
    return m[...] is m


def un_readonly_set():
    m = memoryview(UW()).toreadonly()
    m[()] = 1


def un_bad_value():
    m = memoryview(UW())
    m[()] = 300


def int_ellipsis_is_self():
    m = memoryview(c_int(5))
    return m[...] is m


def int_ellipsis_set():
    memoryview(c_int(5))[...] = 4


def arr_ellipsis():
    return memoryview((c_int * 3)(1, 2, 3))[...]


def exporter_is_object():
    x = c_int(1)
    return memoryview(x).obj is x


def exporter_of_slice():
    x = (c_int * 3)(1, 2, 3)
    return memoryview(x)[0:2].obj is x


def dunder_set():
    x = c_int(0)
    memoryview(x).cast("B").__setitem__(0, 9)
    return x.value


def dunder_get():
    return memoryview(b"abc").__getitem__(1)


def dunder_len():
    return memoryview(b"abc").__len__()


def dunder_released():
    m = memoryview(b"abc")
    m.release()
    return m.__len__()


show("strided [::2]", lambda: bytes(sv()[::2]))
show("strided [::2][1:3]", lambda: bytes(sv()[::2][1:3]))
show("strided [::2][1:3] contiguous", lambda: sv()[::2][1:3].c_contiguous)
show("strided [::2][1:3] strides", lambda: sv()[::2][1:3].strides)
show("strided [::2][1:]", lambda: bytes(sv()[::2][1:]))
show("strided [::2][-1:]", lambda: bytes(sv()[::2][-1:]))
show("strided [::2] len", lambda: (len(sv()[::2]), sv()[::2].nbytes))
show("reversed", lambda: bytes(sv()[::-1]))
show("reversed [0:2]", lambda: bytes(sv()[::-1][0:2]))
show("reversed [0:2] strides", lambda: sv()[::-1][0:2].strides)
show("reversed [0:8] contiguous", lambda: sv()[::-1][0:8].c_contiguous)
show("reversed twice", lambda: bytes(sv()[::-1][::-1]))
show("reversed twice contiguous", lambda: sv()[::-1][::-1].c_contiguous)
show("[::3][::-1]", lambda: bytes(sv()[::3][::-1]))
show("cast of strided", lambda: sv()[::2].cast("B"))
show("from_buffer reversed", lambda: c_char.from_buffer(sv()[::-1][0:8], 7))
show("from_buffer strided", lambda: c_char.from_buffer(sv()[::2], 0))
show("from_buffer one strided item", lambda: c_char.from_buffer(sv()[::2][0:1], 0).value)
show("from_buffer_copy strided", lambda: (c_char * 2).from_buffer_copy(sv()[::2]))
show("from_buffer_copy reversed", lambda: (c_char * 2).from_buffer_copy(sv()[::-1]))
show("exporter is the object", exporter_is_object)
show("exporter of a slice", exporter_of_slice)
show("union array info", ua_info)
show("union array item", lambda: memoryview(ua_make())[1])
show("union array tolist", lambda: memoryview(ua_make()).tolist())
show("union array list", lambda: list(memoryview(ua_make())))
show("union array contains", lambda: (5 in memoryview(ua_make()), 9 in memoryview(ua_make())))
show("union array set item", ua_set)
show("union array readonly set", ua_readonly_set)
show("union array bad value", ua_bad_value)
show("union array bad index", ua_bad_index)
show("union array eq", lambda: memoryview(ua_make()) == memoryview(ua_make()))
show("union set [()]", un_set_tuple)
show("union set [...]", un_set_ellipsis)
show("union [...] is self", un_ellipsis_is_self)
show("union readonly set", un_readonly_set)
show("union bad value", un_bad_value)
show("c_int [...] is self", int_ellipsis_is_self)
show("c_int [...] set", int_ellipsis_set)
show("array [...]", arr_ellipsis)
show("memoryview __setitem__", dunder_set)
show("memoryview __getitem__", dunder_get)
show("memoryview __len__", dunder_len)
show("memoryview __len__ released", dunder_released)


# audit events
EVENTS = []


def hook(event, args):
    if event.startswith("ctypes."):
        EVENTS.append((event, args))


def describe(value):
    if isinstance(value, tuple):
        return tuple(describe(v) for v in value)
    if isinstance(value, int):
        return "int"
    if isinstance(value, (str, bytes)):
        return value
    return type(value).__name__


def events_of(fn):
    del EVENTS[:]
    r = fn()
    return [(e, describe(a)) for e, a in EVENTS]


def ev_from_buffer():
    a = (c_int * 2)(1, 2)
    del EVENTS[:]
    c_int.from_buffer(a, 4)
    return [(e, tuple("int" if isinstance(v, int) else v for v in a_)) for e, a_ in EVENTS]


def ev_from_buffer_values():
    a = (c_int * 2)(1, 2)
    del EVENTS[:]
    c_int.from_buffer(a, 4)
    return [a_[1:] for e, a_ in EVENTS if e == "ctypes.cdata/buffer"]


def ev_copy_values():
    del EVENTS[:]
    c_int.from_buffer_copy(b"abcdefgh", 4)
    return [a_[1:] for e, a_ in EVENTS if e == "ctypes.cdata/buffer"]


def ev_addressof():
    x = c_int(1)
    del EVENTS[:]
    addressof(x)
    return [(e, a_[0] is x) for e, a_ in EVENTS]


def ev_from_address():
    x = c_int(1)
    del EVENTS[:]
    r = c_int.from_address(addressof(x))
    return [(e, a_[0] == addressof(x)) for e, a_ in EVENTS if e == "ctypes.cdata"]


def ev_refused_negative():
    del EVENTS[:]
    try:
        c_int.from_buffer(bytearray(0), -1)
    except Exception:
        pass
    return len(EVENTS)


def ev_refused_small():
    a = (c_int * 1)()
    del EVENTS[:]
    try:
        c_int.from_buffer(a, 4)
    except ValueError:
        pass
    return len(EVENTS)


def ev_copy_small():
    del EVENTS[:]
    try:
        c_int.from_buffer_copy(b"ab")
    except ValueError:
        pass
    return len(EVENTS)


def ev_pointer_ops():
    x = c_int(1)
    p = pointer(x)
    del EVENTS[:]
    p.contents
    p[0]
    return len(EVENTS)


def ev_array_new():
    del EVENTS[:]
    (c_int * 2)(1, 2)
    c_int(3)
    Pt(1, 2)
    return len(EVENTS)


def ev_dlopen():
    name = "kernel32" if os.name == "nt" else None
    del EVENTS[:]
    ctypes.CDLL(name)
    return [(e, a_) for e, a_ in EVENTS if e == "ctypes.dlopen"]


def ev_dlopen_missing():
    del EVENTS[:]
    try:
        ctypes.CDLL("no_such_library_pyjvm_t16")
    except OSError:
        pass
    return [(e, a_) for e, a_ in EVENTS if e == "ctypes.dlopen"]


def ev_raising_hook():
    x = c_int(1)

    def deny(event, args):
        if event == "ctypes.addressof":
            raise RuntimeError("denied")
    sys.addaudithook(deny)
    return addressof(x)


def libc_function():
    lib = ctypes.CDLL("msvcrt" if os.name == "nt" else None)
    return lib, lib.abs


def ev_dlsym_attr():
    lib = ctypes.CDLL("msvcrt" if os.name == "nt" else None)
    del EVENTS[:]
    lib.abs
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_dlsym_item():
    lib = ctypes.CDLL("msvcrt" if os.name == "nt" else None)
    del EVENTS[:]
    lib["abs"]
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_dlsym_prototype():
    lib = ctypes.CDLL("msvcrt" if os.name == "nt" else None)
    proto = ctypes.CFUNCTYPE(c_int, c_int)
    del EVENTS[:]
    proto(("abs", lib))
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_dlsym_bytes_name():
    lib = ctypes.CDLL("msvcrt" if os.name == "nt" else None)
    proto = ctypes.CFUNCTYPE(c_int, c_int)
    del EVENTS[:]
    proto((b"abs", lib))
    return [(e, a_[1]) for e, a_ in EVENTS]


def ev_dlsym_missing():
    lib = ctypes.CDLL("msvcrt" if os.name == "nt" else None)
    del EVENTS[:]
    try:
        lib.no_such_function_pyjvm_t16
    except AttributeError:
        pass
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_dlsym_in_dll():
    lib = ctypes.CDLL("msvcrt" if os.name == "nt" else None)
    del EVENTS[:]
    try:
        c_int.in_dll(lib, "no_such_variable_pyjvm_t16")
    except ValueError:
        pass
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_call_function():
    lib, f = libc_function()
    del EVENTS[:]
    f(-5)
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_call_function_argtypes():
    lib, f = libc_function()
    f.argtypes = [c_int]
    f.restype = c_int
    del EVENTS[:]
    f(-5)
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_call_function_ctypes_arg():
    lib, f = libc_function()
    del EVENTS[:]
    f(c_int(-5))
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_call_function_two():
    lib, f = libc_function()
    del EVENTS[:]
    f(-5, 2, 3)
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_call_function_pointer():
    lib, f = libc_function()
    proto = ctypes.CFUNCTYPE(c_int, c_int)
    g = proto(ctypes.cast(f, c_void_p).value)
    del EVENTS[:]
    g(-5)
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_call_function_callback():
    proto = ctypes.CFUNCTYPE(c_int, c_int)
    g = proto(abs)
    del EVENTS[:]
    g(-5)
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_call_function_raises():
    lib, f = libc_function()

    def deny(event, args):
        if event == "ctypes.call_function":
            raise RuntimeError("denied call")
    sys.addaudithook(deny)
    try:
        return f(-5)
    finally:
        DENY.append(deny)


DENY = []


def ev_string_at():
    buf = ctypes.create_string_buffer(b"abc")
    del EVENTS[:]
    ctypes.string_at(buf, 2)
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_string_at_default():
    buf = ctypes.create_string_buffer(b"abc")
    del EVENTS[:]
    ctypes.string_at(buf)
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_wstring_at():
    buf = ctypes.create_unicode_buffer("abc")
    del EVENTS[:]
    ctypes.wstring_at(buf, 2)
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_memoryview_at():
    buf = ctypes.create_string_buffer(b"abcd")
    del EVENTS[:]
    ctypes.memoryview_at(buf, 3)
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_memoryview_at_values():
    buf = ctypes.create_string_buffer(b"abcd")
    del EVENTS[:]
    ctypes.memoryview_at(buf, 3, readonly=True)
    return [a_[1:] for e, a_ in EVENTS if e == "ctypes.memoryview_at"]


def ev_memoryview_at_negative():
    buf = ctypes.create_string_buffer(b"abcd")
    del EVENTS[:]
    try:
        ctypes.memoryview_at(buf, -1)
    except ValueError:
        pass
    return [e for e, a_ in EVENTS if e.startswith("ctypes.memoryview_at")]


def ev_errno():
    del EVENTS[:]
    ctypes.get_errno()
    ctypes.set_errno(0)
    return [(e, describe(a_)) for e, a_ in EVENTS]


def ev_errno_values():
    del EVENTS[:]
    ctypes.set_errno(7)
    ctypes.set_errno(0)
    return [a_ for e, a_ in EVENTS]


def ev_errno_refused():
    del EVENTS[:]
    try:
        ctypes.set_errno("x")
    except TypeError:
        pass
    return len(EVENTS)


def ev_errno_in_call():
    lib, f = libc_function()
    del EVENTS[:]
    f(-5)
    return [e for e, a_ in EVENTS if "errno" in e]


def ev_last_error():
    del EVENTS[:]
    ctypes.get_last_error()
    ctypes.set_last_error(0)
    return [(e, describe(a_)) for e, a_ in EVENTS]


sys.addaudithook(hook)
print("== audit events")
show("addressof", ev_addressof)
show("from_address", ev_from_address)
show("from_buffer", ev_from_buffer)
show("from_buffer values", ev_from_buffer_values)
show("from_buffer_copy", lambda: events_of(lambda: c_int.from_buffer_copy(b"abcdefgh", 4)))
show("from_buffer_copy values", ev_copy_values)
show("from_buffer refused negative", ev_refused_negative)
show("from_buffer refused small", ev_refused_small)
show("from_buffer_copy refused small", ev_copy_small)
show("pointer access", ev_pointer_ops)
show("construction", ev_array_new)
show("dlopen", ev_dlopen)
show("dlopen of a missing library", ev_dlopen_missing)
show("dlsym attribute", ev_dlsym_attr)
show("dlsym item", ev_dlsym_item)
show("dlsym prototype", ev_dlsym_prototype)
show("dlsym bytes name", ev_dlsym_bytes_name)
show("dlsym missing", ev_dlsym_missing)
show("dlsym in_dll", ev_dlsym_in_dll)
show("call_function", ev_call_function)
show("call_function argtypes", ev_call_function_argtypes)
show("call_function ctypes argument", ev_call_function_ctypes_arg)
show("call_function three arguments", ev_call_function_two)
show("call_function from an address", ev_call_function_pointer)
show("call_function of a callback", ev_call_function_callback)
show("string_at", ev_string_at)
show("string_at default size", ev_string_at_default)
show("wstring_at", ev_wstring_at)
show("errno", ev_errno)
show("errno values", ev_errno_values)
show("errno refused", ev_errno_refused)
show("errno in a call", ev_errno_in_call)
if os.name == "nt":
    show("last error", ev_last_error)
if GE314:
    show("memoryview_at", ev_memoryview_at)
    show("memoryview_at values", ev_memoryview_at_values)
    show("memoryview_at negative", ev_memoryview_at_negative)
show("hook that raises", ev_raising_hook)
show("call_function hook that raises", ev_call_function_raises)
