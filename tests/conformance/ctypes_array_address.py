"""N6 ctypes ticket 21: a crash and a hang found by CPython's own test_ctypes, and the float-overflow row of the same file.

1. ``ctypes.<type>.from_address(array.array(...).buffer_info()[0])`` (test_numbers ``test_*_from_address``) read a made-up
   address and ended the JVM. The address is now the array's real (native) element storage: writes through the ctypes
   object show in the array and the other way round, and the array keeps working after it handed out its address.
   As in CPython, the address stays when the array keeps its size or shrinks (slice assignment, del, pop, remove).
2. An object whose ``_as_parameter_`` is itself (test_as_parameter ``test_recursive_as_param``) looped forever in a call
   without argtypes. It raises RecursionError now (``from_param``) and ArgumentError naming RecursionError (a call).
3. ``c_double(int beyond the double range)`` (test_numbers ``test_float_overflow``) stored inf; it raises OverflowError.
   The test's ``int(sys.float_info.max)`` itself was wrong: ``int()`` of a float clamped to the 64-bit range.

Every row prints what CPython prints on the same lane. CPython's own message of the call path carries a C stack size
(3.14+), so only its prefix is printed; CPython 3.13 has no check on that path and dies of a stack overflow, so the
undeclared-call rows run on 3.14+ only.
"""
import array
import ctypes
import struct
import sys

NT = sys.platform == "win32"
LANE = sys.version_info[:2]


def err(fn):
    try:
        r = fn()
    except BaseException as e:
        return (type(e).__name__, str(e))
    return ("ok", r)


# ---- 1. from_address over an array's buffer ---------------------------------------------------------------------------
print("empty buffer_info", array.array("i").buffer_info())

CODES = [("b", ctypes.c_byte), ("B", ctypes.c_ubyte), ("h", ctypes.c_short), ("H", ctypes.c_ushort),
         ("i", ctypes.c_int), ("I", ctypes.c_uint), ("l", ctypes.c_long), ("L", ctypes.c_ulong),
         ("q", ctypes.c_longlong), ("Q", ctypes.c_ulonglong)]
for code, t in CODES:
    a = array.array(code, [100])
    addr, n = a.buffer_info()
    v = t.from_address(addr)
    row = [code, n, addr != 0, v.value == a[0], type(v) is t]
    a[0] = 42
    row.append(v.value)
    v.value = 7
    row.append(a[0])
    print("int", row)

for code, t in (("f", ctypes.c_float), ("d", ctypes.c_double)):
    a = array.array(code, [3.14])
    v = t.from_address(a.buffer_info()[0])
    row = [code, v.value == a[0], type(v) is t]
    a[0] = 2.3456e17
    row.append(v.value == a[0])
    v.value = 0.5
    row.append(a[0])
    print("float", row)

a = array.array("b", [0])
a[0] = ord("x")
v = ctypes.c_char.from_address(a.buffer_info()[0])
print("char", v.value, type(v) is ctypes.c_char)
a[0] = ord("?")
print("char after", v.value)

# a whole array of doubles, both directions, and the alignment of the storage (malloc's 16 on 64-bit hosts)
a = array.array("d", [1.5, 2.5])
addr = a.buffer_info()[0]
print("align16", addr % 16)
v = (ctypes.c_double * 2).from_address(addr)
v[1] = 7.0
print("write through ctypes", a.tolist())
a[0] = 3.0
print("write through array", list(v))
a.byteswap()
a.byteswap()
a.reverse()
print("after byteswap and reverse", list(v), a.buffer_info()[0] == addr)

b = array.array("b", b"xyz")
baddr = b.buffer_info()[0]
print("string_at", ctypes.string_at(baddr, 3))
ctypes.memmove(baddr, b"ABC", 3)
print("memmove into array", b.tobytes())
print("addressof", ctypes.addressof(ctypes.c_char.from_address(baddr + 1)) == baddr + 1)

# the array keeps working after it gave out its address (every method that moves or copies elements)
a = array.array("i", range(10))
a.buffer_info()
a.insert(3, 99)
a.pop(0)
a.remove(99)
a.extend(array.array("i", [10, 11]))
a.extend([12])
a[1:3] = array.array("i", [7, 7, 7])
del a[::2]
a.frombytes(array.array("i", [20]).tobytes())
a.fromlist([21])
a.append(22)
print("methods", a.tolist(), a[2:5].tolist(), (a + a).tolist()[:3], (a * 2).tolist()[-2:], a.tobytes()[:4])
a *= 2
print("imul", len(a), a.index(20), a.count(7), a == array.array("i", a.tolist()), a.buffer_info()[1])
c = array.array("i", a)
c.reverse()
print("copy", c.tolist()[:3], bytes(memoryview(a))[:4])
a.clear()
print("clear", a.tolist(), a.buffer_info()[1])
a.append(5)
v = ctypes.c_int.from_address(a.buffer_info()[0])
print("after clear", v.value)
if not NT:   # 'w' items are 4 bytes, Linux's wchar_t
    u = array.array("w", "hi")
    print("unicode", ctypes.wstring_at(u.buffer_info()[0], 2))
s = array.array("B", bytes(4))
s.buffer_info()
struct.pack_into("<I", s, 0, 0x01020304)
print("struct pack_into", s.tolist())

# the storage stays where it is when the array keeps its size or shrinks a little (CPython's array_resize keeps
# ob_item then), so a from_address view still sees the elements; after growth only the new address is used
a = array.array("i", [0, 1, 2, 3, 4, 5, 6, 7])
addr = a.buffer_info()[0]
v = (ctypes.c_int * 8).from_address(addr)


def same(what):
    print("keeps", what, a.buffer_info()[0] == addr, list(v)[:len(a)] == a.tolist(), a.tolist())


a[1:3] = array.array("i", [80, 90])
same("slice same size")
a[:] = array.array("i", [10, 11, 12, 13, 14, 15, 16, 17])
same("whole slice")
a[::2] = array.array("i", [20, 21, 22, 23])
same("extended slice")
del a[1:3]
same("del slice")
a[0:2] = array.array("i", [30])
same("smaller slice")
a.pop()
same("pop")
a.remove(30)
same("remove")
del a[0]
same("del item")
a.extend(range(100))
g = (ctypes.c_int * len(a)).from_address(a.buffer_info()[0])
print("grown", list(g) == a.tolist(), len(a))


# ---- 1b. an int beyond the double range in a float type (test_numbers.test_float_overflow) -----------------------------
# the test's big_int is int(sys.float_info.max) * 2: int() of a float past the 64-bit range clamped to it before ticket 21
print("int(float)", int(1e19), int(-1e19), int(9.3e18), int(-2.5), int(1e300).bit_length(), int(sys.float_info.max).bit_length(),
      int(sys.float_info.max) == 2 ** 1024 - 2 ** 971, type(int(3.0)).__name__)
print("int(inf)", err(lambda: int(float("inf"))), err(lambda: int(float("-inf"))), err(lambda: int(float("nan"))))
big = int(sys.float_info.max) * 2


class SD(ctypes.Structure):
    _fields_ = [("d", ctypes.c_double)]


for t in (ctypes.c_float, ctypes.c_double, ctypes.c_longdouble, ctypes.c_double.__ctype_be__,
          ctypes.c_float.__ctype_le__):
    print("overflow", t.__name__, err(lambda: t(big)), err(lambda: t(-big))[0], err(lambda: setattr(t(), "value", big))[0])
print("overflow field", err(lambda: SD(big)))
print("overflow array", err(lambda: (ctypes.c_double * 1)(big)))
print("overflow from_param", err(lambda: ctypes.c_double.from_param(big)))
print("float(1e300) in c_float", ctypes.c_float(1e300).value, ctypes.c_double(2 ** 1000).value == float(2 ** 1000))


# ---- 2. a recursive _as_parameter_------------------------------------------------------------------------------------
class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int)]


class A:
    pass


rec = A()
rec._as_parameter_ = rec
for t in (ctypes.c_wchar_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int, POINT, ctypes.POINTER(ctypes.c_int),
          ctypes.c_int * 2):
    print("from_param", t.__name__, err(lambda: t.from_param(rec))[0])

lib = ctypes.CDLL("ucrtbase") if NT else ctypes.CDLL(None)
labs = lib.labs
labs.restype = ctypes.c_long


def call(x):
    r = err(lambda: labs(x))
    if r[0] == "ArgumentError":
        return (r[0], r[1].split(": ")[:2])
    return r


class W:
    def __init__(self, p):
        self._as_parameter_ = p


def chain(n, x=-5):
    for _ in range(n):
        x = W(x)
    return x


labs.argtypes = [ctypes.c_long]
print("declared recursive", call(rec))
print("declared chain 3", call(chain(3)))
labs.argtypes = None
print("undeclared chain 3", call(chain(3)))
if LANE >= (3, 14):
    print("undeclared recursive", call(rec))
    print("undeclared chain 20000", call(chain(20000)))
    print("call after", labs(-9))
