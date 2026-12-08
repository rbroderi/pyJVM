"""N6 ticket 12: pointers, arrays and the memory functions of ctypes, compared with the host CPython of the lane.
No addresses are printed. The rows that belong to other tickets (byref, addressof, the element conversion texts of the
primitive types, cast error texts that travel through a Python-API callback) are not here."""
import ctypes
import gc
import sys
import weakref
from ctypes import (Array, POINTER, Structure, c_char, c_char_p, c_int, c_void_p, c_wchar, cast, create_string_buffer,
                    create_unicode_buffer, memmove, memset, pointer, resize, sizeof, string_at, wstring_at)

GE314 = sys.version_info >= (3, 14)


def show(label, fn):
    try:
        r = fn()
    except BaseException as exc:
        r = "!%s: %s" % (type(exc).__name__, exc)
    print(label, "\t", r, flush=True)


print("== arrays")
show("c_int*1.5", lambda: c_int * 1.5)
show("c_int*'a'", lambda: c_int * "a")
show("c_int*-1", lambda: c_int * -1)
show("c_int*True", lambda: (c_int * True)._length_)
show("arr['a']", lambda: (c_int * 3)()["a"])
show("arr[1.0]", lambda: (c_int * 3)()[1.0])
show("arr['a']=1", lambda: (c_int * 3)().__setitem__("a", 1))
show("del arr[0]", lambda: (c_int * 3)().__delitem__(0))
show("arr[2**70]", lambda: (c_int * 3)()[2**70])
show("arr[::0]", lambda: (c_int * 3)()[::0])
show("arr[:]=5", lambda: (c_int * 3)().__setitem__(slice(None), 5))
show("arr[3]", lambda: (c_int * 3)()[3])
show("arr[-4]", lambda: (c_int * 3)()[-4])
show("arr[::-1]", lambda: (c_int * 3)(1, 2, 3)[::-1])
show("arr[2:1]", lambda: (c_int * 3)(1, 2, 3)[2:1])
show("arr slice assign step", lambda: (lambda a: (a.__setitem__(slice(None, None, 2), [9, 8]), list(a))[1])((c_int * 3)(1, 2, 3)))
show("arr slice assign short", lambda: (c_int * 3)().__setitem__(slice(0, 2), [5]))
show("arr slice assign tuple", lambda: (lambda a: (a.__setitem__(slice(0, 2), (7, 6)), list(a))[1])((c_int * 3)(1, 2, 3)))
show("arr iter", lambda: list(iter((c_int * 3)(1, 2, 3))))
show("arr[int] repr", lambda: repr((c_int * 3)[int]))
show("Array subclass", lambda: type("X", (Array,), {"_type_": c_int, "_length_": 2})()[1])
show("Array no len", lambda: type("X", (Array,), {"_type_": c_int}))
show("Array len str", lambda: type("X", (Array,), {"_type_": c_int, "_length_": "a"}))
show("Array len neg", lambda: type("X", (Array,), {"_type_": c_int, "_length_": -1}))
show("Array no type", lambda: type("X", (Array,), {"_length_": 2}))
show("Array bad type", lambda: type("X", (Array,), {"_type_": int, "_length_": 2}))
show("Array()", lambda: Array())
show("arr _b_needsfree_", lambda: (c_int * 2)()._b_needsfree_)
show("arr module", lambda: (c_int * 2).__module__)

print("== char and wchar arrays")
show("raw set long", lambda: setattr((c_char * 4)(), "raw", b"abcde"))
show("raw set str", lambda: setattr((c_char * 4)(), "raw", "ab"))
show("value set bytearray", lambda: setattr((c_char * 4)(), "value", bytearray(b"ab")))
show("value set int", lambda: setattr((c_char * 4)(), "value", 5))
show("wchar value set bytes", lambda: setattr((c_wchar * 4)(), "value", b"a"))
show("value full", lambda: (lambda a: (setattr(a, "value", b"abcd"), a.value, a.raw)[1:])((c_char * 4)()))
show("value del", lambda: delattr((c_char * 4)(), "value"))
show("char slice step", lambda: (c_char * 4)(b"a", b"b", b"c", b"d")[::2])
show("wchar slice step", lambda: (c_wchar * 4)("a", "b", "c", "d")[::2])

print("== pointers")
x = c_int(5)
p = pointer(x)
show("p['a']", lambda: p["a"])
show("p[::0]", lambda: p[0:1:0])
show("p[:2:-1]", lambda: p[:2:-1])
show("p[:]", lambda: p[:])
show("del p[0]", lambda: p.__delitem__(0))
show("del p.contents", lambda: delattr(p, "contents"))
show("POINTER(c_int)(5)", lambda: POINTER(c_int)(5))
show("POINTER(c_int)().contents", lambda: POINTER(c_int)().contents)
show("POINTER(c_int)()[0]", lambda: POINTER(c_int)()[0])
show("POINTER(c_int)()[0]=1", lambda: POINTER(c_int)().__setitem__(0, 1))
show("POINTER(c_int)() bool", lambda: bool(POINTER(c_int)()))
show("pointer(x) bool", lambda: bool(p))
show("pointer(x)._objects", lambda: sorted(p._objects))
show("POINTER(c_int)()._objects", lambda: POINTER(c_int)()._objects)
show("p.contents = 5", lambda: setattr(p, "contents", 5))
show("p.contents is p.contents", lambda: p.contents is p.contents)
show("p.contents base", lambda: p.contents._b_base_ is p)
show("p _b_needsfree_", lambda: p._b_needsfree_)
show("POINTER cache", lambda: POINTER(c_int) is POINTER(c_int))
show("POINTER(None)", lambda: POINTER(None))
show("POINTER(c_int * 2) name", lambda: POINTER(c_int * 2).__name__)
show("pointer(arr) type", lambda: type(pointer((c_int * 2)(5, 6))).__name__)
show("p[0] = c_int", lambda: (p.__setitem__(0, c_int(4)), x.value)[1])
show("p.contents = arr", lambda: (lambda a: (setattr(p, "contents", a), p[0]))((c_int * 2)(5, 6)))
show("sizeof(POINTER(c_char))", lambda: sizeof(POINTER(c_char)) == sizeof(c_void_p))
show("pointer class without _type_", lambda: type("P", (ctypes._Pointer,), {})())
show("pointer class bad _type_", lambda: type("P", (ctypes._Pointer,), {"_type_": 5}))
show("POINTER type module", lambda: POINTER(c_int).__module__)
if GE314:
    show("__pointer_type__", lambda: c_int.__pointer_type__ is POINTER(c_int))

print("== slices through a pointer to an array")
arr = (c_int * 3)(1, 2, 3)
ap = cast(arr, POINTER(c_int))
show("ap[0..2]", lambda: (ap[0], ap[1], ap[2]))
show("ap[:3]", lambda: ap[:3])
show("ap[3:1]", lambda: ap[3:1])
show("ap[2:0:-1]", lambda: ap[2:0:-1])
show("ap[0:3:2]", lambda: ap[0:3:2])
show("ap[2:2:2]", lambda: ap[2:2:2])
show("ap[1] = 9", lambda: (ap.__setitem__(1, 9), list(arr))[1])
buf = create_string_buffer(b"xyz")
show("pchar[:2]", lambda: cast(buf, POINTER(c_char))[:2])
show("pchar[0:3:2]", lambda: cast(buf, POINTER(c_char))[0:3:2])
ub = create_unicode_buffer("xyz")
show("pwchar[:2]", lambda: cast(ub, POINTER(c_wchar))[:2])

print("== cast and keep-alive")
show("cast(b'abc', c_char_p).value", lambda: cast(b"abc", c_char_p).value)
show("cast(b'abc', POINTER(c_char))[:3]", lambda: cast(b"abc", POINTER(c_char))[:3])
c = cast(b"hello", c_char_p)
gc.collect()
show("cast(bytes) after gc", lambda: c.value)
show("cast(None, c_char_p).value", lambda: cast(None, c_char_p).value)
show("cast(0, c_void_p).value", lambda: cast(0, c_void_p).value)
show("cast(arr, POINTER(c_char))[0]", lambda: cast(arr, POINTER(c_char))[0])
show("cast(0, POINTER(c_int)).contents", lambda: cast(0, POINTER(c_int)).contents)
keep = (c_int * 2)(7, 8)
cp = cast(keep, POINTER(c_int))
del keep
gc.collect()
show("cast keeps the array", lambda: (cp[0], cp[1]))
show("cast _objects values", lambda: sorted(type(v).__name__ for v in cp._objects.values()))

print("== memory functions")
buf = create_string_buffer(8)
show("memset", lambda: (memset(buf, 65, 4), buf.raw)[1])
show("memmove", lambda: (memmove(buf, b"xy", 2), buf.raw)[1])
buf2 = create_string_buffer(b"zzzz")
show("memmove buffer", lambda: (memmove(buf, buf2, 4), buf.raw)[1])
show("string_at(buf, 3)", lambda: string_at(buf, 3))
show("string_at(buf)", lambda: string_at(buf))
show("string_at(buf, 0)", lambda: string_at(buf, 0))
show("string_at(buf, -1)", lambda: string_at(create_string_buffer(b"abc"), -1))
show("string_at(bytes, 2)", lambda: string_at(b"abc", 2))
show("wstring_at(ub, 2)", lambda: wstring_at(ub, 2))
show("wstring_at(ub)", lambda: wstring_at(ub))
show("wstring_at(buf, -1)", lambda: wstring_at(create_unicode_buffer("abc"), -1))
show("string_at(arr, 4)", lambda: string_at(arr, 4))
# ctypes.memoryview_at errors (3.14+) are not exercised here: it is a PYFUNCTYPE wrapper, and function.py (not this ticket's)
# swallows the exceptions of a Python-API callable, as it does for the cast() errors. The success path is below.
if GE314:
    mbuf = create_string_buffer(b"abcd")
    mv = ctypes.memoryview_at(mbuf, 3)
    show("memoryview_at", lambda: (mv.format, mv.itemsize, mv.shape, mv.readonly, bytes(mv)))
    def mv_write():
        mv[0] = 66
        return mbuf.raw

    show("memoryview_at write", mv_write)

print("== resize")
r = c_int(1)
show("resize bigger", lambda: (resize(r, 16), r.value)[1])
show("resize smaller", lambda: resize(c_int(1), 2))
show("resize non-owned", lambda: resize(p.contents, 16))
show("resize(5, 4)", lambda: resize(5, 4))
ra = (c_int * 3)(1, 2, 3)
show("resize array", lambda: (resize(ra, 24), list(ra))[1])
rc = (c_char * 2)()
resize(rc, 64)
show("resize char raw", lambda: len(rc.raw))
show("resize char raw set", lambda: (setattr(rc, "raw", b"x" * 10), rc.raw[:12])[1])
show("resize char value", lambda: (setattr(rc, "value", b"hello world"), rc.value, rc.raw[10:13])[1:])
show("resize char value too long", lambda: setattr(rc, "value", b"x" * 65))
rw = (c_wchar * 2)()
resize(rw, 4 * sizeof(c_wchar))
show("resize wchar value", lambda: (setattr(rw, "value", "abc"), rw.value)[1])
show("resize wchar value too long", lambda: setattr(rw, "value", "abcde"))

print("== indexes, bool and stores through pointers")
barr = (c_int * 3)(1, 2, 3)
show("arr[True]", lambda: barr[True])
show("arr[True] = 9", lambda: (barr.__setitem__(True, 9), list(barr))[1])
bp = cast(barr, POINTER(c_int))
show("p[True]", lambda: bp[True])


def store(index, value):
    bp[index] = value


show("p['a'] = 1", lambda: store("a", 1))
show("p[1.0] = 1", lambda: store(1.0, 1))
show("p[0:1] = [1]", lambda: store(slice(0, 1), [1]))
show("p[True] = 5", lambda: (store(True, 5), list(barr))[1])
show("p[2**70] = 1", lambda: store(2**70, 1))

print("== owners dropped, then gc")


def make_pointer():
    return pointer(c_int(42))


def make_slicer():
    return cast((c_int * 3)(7, 8, 9), POINTER(c_int))


contents = make_pointer().contents
gc.collect()
show("contents after the pointer is dropped", lambda: contents.value)
show("contents base kept", lambda: type(contents._b_base_).__name__)
slicer = make_slicer()
gc.collect()
show("slice after the cast source is dropped", lambda: (slicer[0:3], slicer[2:0:-1]))
show("p.contents of a cast", lambda: slicer.contents.value)
chars = cast(b"keepme", POINTER(c_char))
gc.collect()
show("char slice of a cast bytes", lambda: chars[0:6])

print("== in_dll")
if sys.platform == "win32":
    dll_lib, dll_sym = ctypes.CDLL("msvcrt"), "_fmode"
else:
    dll_lib, dll_sym = ctypes.CDLL(None), "optind"
dll_var = c_int.in_dll(dll_lib, dll_sym)
show("in_dll type", lambda: (type(dll_var).__name__, isinstance(dll_var.value, int), sizeof(dll_var)))
show("in_dll through a pointer", lambda: pointer(dll_var)[0] == dll_var.value)
# (a missing symbol's text is the loader's own message, with the host path on Linux: not compared; dll.py is not this ticket's)

if GE314:
    print("== __pointer_type__")

    class Marked(c_int):
        pass

    show("no pointer type yet", lambda: hasattr(Marked, "__pointer_type__"))
    show("POINTER sets it", lambda: POINTER(Marked) is Marked.__pointer_type__)
    # (vars(c_int) is not compared: on pyJVM the value sits in the type's own __dict__, listed in PATCHES.md)
    show("subclass does not inherit", lambda: (POINTER(c_int), hasattr(type("Sub", (c_int,), {}), "__pointer_type__"))[1])

    class Reg(Structure):
        _fields_ = [("a", c_int)]

    Registered = POINTER(c_int)
    Reg.__pointer_type__ = Registered
    show("user registration", lambda: POINTER(Reg) is Registered)
    show("user registration read back", lambda: Reg.__pointer_type__ is Registered)

    class Reg2(Structure):
        _fields_ = [("a", c_int)]

    class LPReg2(ctypes._Pointer):
        _type_ = Reg2

    show("class with _type_ registers itself", lambda: Reg2.__pointer_type__ is LPReg2 and POINTER(Reg2) is LPReg2)

# Registering through the pointer type cache: a dict on 3.13, a Lib/ctypes object on 3.14+ (it is deprecated there, the
# warning goes to stderr)
import warnings
warnings.simplefilter("ignore")


class ViaCache(c_int):
    pass


class LPViaCache(ctypes._Pointer):
    _type_ = c_int


ctypes._pointer_type_cache[ViaCache] = LPViaCache
show("registration through _pointer_type_cache", lambda: POINTER(ViaCache) is LPViaCache)
show("_pointer_type_cache lookup", lambda: ctypes._pointer_type_cache[ViaCache] is LPViaCache)
show("_pointer_type_cache has c_int", lambda: c_int in ctypes._pointer_type_cache)


def dropped_type():
    class Tmp(Structure):
        _fields_ = [("a", c_int)]

    POINTER(Tmp)
    return weakref.ref(Tmp)


dropped = dropped_type()
gc.collect()
show("dropped type collected", lambda: dropped() is None)


class BadIndex:
    def __index__(self):
        return "s"


class BadIndex2:
    def __index__(self):
        return 1.5


bi = (c_int * 3)()
show("arr[bad __index__]", lambda: bi[BadIndex()])
show("arr[bad __index__ float]", lambda: bi[BadIndex2()])
show("arr[bad __index__] = 1", lambda: bi.__setitem__(BadIndex(), 1))
show("c_int * bad __index__", lambda: c_int * BadIndex())
show("p[bad __index__]", lambda: bp[BadIndex()])
