# SPDX-License-Identifier: GPL-3.0-or-later
"""The primitive module ``_pyjvm_rawffi`` (N6 ctypes plan 1.4, 1.5, 1.9; ticket 4; pyJVM only).

Loading the helper (the trace line; a missing helper is the 1.4 ImportError with ``name == '_ctypes'``, retried on the
next import), the type-code table, store and load of every code against values computed here with ``struct`` (and an
independent x87 encoder for Linux ``g``), raw arrays (bounds, slices, ``fromaddress``, ``byptr``, ``free``, the
Cleaner), the ``py_object`` table, the string helpers, ``memoryview`` over raw memory (``newmemoryview``,
``raw_address``, ``share_address`` (Q1b T8), ``readinto``; a ``bytearray`` view stays writable), ``write_unraisable``, and which classes load.
Programs are compiled once per module and run on the 3.15 lane; one smoke program runs on each other lane found.

Needs the helper in the built runtime (``build_runtime`` installs it with cargo): skipped without it, unless
``PYJVM_REQUIRE_RUST=1`` (then it fails)."""
from __future__ import annotations

import math
import os
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

import pytest

from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import build_selfhosted

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = sys.platform == "win32"
TAG = ("windows" if WINDOWS else "linux") + "-x86_64"
LIB_FILE = "pyjvm_ffi.dll" if WINDOWS else "libpyjvm_ffi.so"
NATIVE_SUB = Path("pyjvm315", "runtime", "native", TAG)

pytestmark = pytest.mark.skipif(platform.machine().lower() not in ("amd64", "x86_64"), reason="x86_64 layout only")

# ---- the code table (work/n6/ctypes/measure/codes-<os>-31x.tsv) -------------------------------------------------------

SIZES = {"c": 1, "b": 1, "B": 1, "?": 1, "h": 2, "H": 2, "v": 2, "i": 4, "I": 4, "f": 4, "q": 8, "Q": 8, "d": 8,
         "P": 8, "z": 8, "Z": 8, "O": 8, "s": 8}
SIZES.update({"l": 4, "L": 4, "u": 2, "g": 8, "X": 8} if WINDOWS else {"l": 8, "L": 8, "u": 4, "g": 16})
ALIGN = dict(SIZES)
UNKNOWN = ["F", "D", "G", "w", "x", "e", "Zf"] + ([] if WINDOWS else ["X"])

SIGNED = "bhilq"
UNSIGNED = "BHILQ"
POINTERS = "PzZOs" + ("X" if WINDOWS else "")
INT_VALUES = [0, 1, -1, 127, 128, 255, 256, -129, 2**15, 2**31 - 1, 2**31, 2**32 + 5, 2**63 - 1, 2**63, 2**64 - 1,
              -2**63, 2**70 + 3, -(2**70) - 3]
FLOAT_VALUES = [0.0, -0.0, 1.5, -2.25, 1e-3, 3.0e38, 1e-40, float("inf"), float("-inf"), float("nan")]
DOUBLE_VALUES = FLOAT_VALUES + [1e300, 5e-324, 1e-310, 1.7976931348623157e308]
# plan S6: the Linux long double values
X87_VALUES = [0.0, 1.5, -2.25, 1.7976931348623157e308, 4.9e-324, 1e-310, float("inf"), float("nan")]


def _struct_int(code: str, v: int) -> tuple[int, str]:
    """C's truncation of v to code, read back with struct (native sizes: this host is the target OS)."""
    size = SIZES[code]
    raw = (v % (1 << (8 * size))).to_bytes(size, sys.byteorder)
    fmt = "P" if code in POINTERS else code
    assert struct.calcsize(fmt) == size, code
    return struct.unpack(fmt, raw)[0], raw.hex()


def _int_rows() -> list:
    rows = []
    for code in SIGNED + UNSIGNED + POINTERS:
        loads, raws = zip(*(_struct_int(code, v) for v in INT_VALUES))
        rows.append((code, SIZES[code], INT_VALUES, list(loads), "".join(raws)))
    return rows


def _float_rows() -> list:
    rows = []
    codes = [("f", FLOAT_VALUES), ("d", DOUBLE_VALUES)] + ([("g", DOUBLE_VALUES)] if WINDOWS else [])
    for code, values in codes:
        fmt = "f" if code == "f" else "d"
        raw = b"".join(struct.pack(fmt, v) for v in values)
        loads = [struct.pack("<d", struct.unpack(fmt, struct.pack(fmt, v))[0]).hex() for v in values]
        rows.append((code, SIZES[code], values, loads, raw.hex()))
    return rows


def _x87(v: float) -> bytes:
    """An independent double -> x87 80-bit encoder (exact: every double is an 80-bit value), padded to 16 bytes."""
    sign = 0x8000 if math.copysign(1.0, v) < 0 else 0
    if math.isnan(v):
        mant, exp = 0xC000000000000000, 0x7FFF
    elif math.isinf(v):
        mant, exp = 0x8000000000000000, 0x7FFF
    elif v == 0.0:
        mant, exp = 0, 0
    else:
        m, e = math.frexp(abs(v))            # abs(v) = m * 2**e, 0.5 <= m < 1
        mant = int(Fraction(m) * 2**64)       # exact: m has at most 53 significant bits
        exp = e - 1 + 16383
    return mant.to_bytes(8, "little") + (sign | exp).to_bytes(2, "little") + bytes(6)


def _x87_narrow_rows() -> list:
    """80-bit values that are not doubles, with the correctly rounded double computed with Fraction."""
    rows = []
    for mant, exp in [(0xAAAAAAAAAAAAAAAB, 16382), (0x8000000000000400, 16383), (0x8000000000000C00, 16383),
                      (0xFFFFFFFFFFFFFFFF, 16383 + 1023), (0x8000000000000000, 16383 + 1024),
                      (0xC000000000000001, 16383 - 1060), (0x8000000000000000, 16383 - 1075),
                      (0x8000000000000001, 16383 - 1075), (0xFFFFFFFFFFFFF800, 16383 - 1023)]:
        exact = Fraction(mant, 1 << 63) * Fraction(2) ** (exp - 16383)
        try:
            expected = float(exact)
        except OverflowError:
            expected = float("inf")
        raw = mant.to_bytes(8, "little") + exp.to_bytes(2, "little") + bytes(6)
        rows.append((raw.hex(), struct.pack("<d", expected).hex()))
    return rows


def _main_program() -> str:
    data = {
        "WINDOWS": WINDOWS, "SIZES": SIZES, "ALIGN": ALIGN, "UNKNOWN": UNKNOWN, "INT_ROWS": _int_rows(),
        "FLOAT_ROWS": _float_rows(), "X87": [(v, _x87(v).hex()) for v in X87_VALUES], "X87_NARROW": _x87_narrow_rows(),
    }
    # repr() writes infinities and NaN as the names inf and nan
    head = "inf = float('inf')\nnan = float('nan')\n" + "".join(f"{k} = {v!r}\n" for k, v in data.items())
    return head + MAIN_BODY


MAIN_BODY = r'''
import gc, struct, sys, time
import _pyjvm_rawffi as R

FAILS = []
def check(name, ok, detail=""):
    print(("OK " if ok else "FAIL ") + name + ("" if ok else ": " + repr(detail)))

def raises(fn, exc, text=None):
    try:
        fn()
    except exc as e:
        return text is None or str(e) == text or (str(e), text)
    except BaseException as e:
        return ("other", type(e).__name__, str(e))
    return "no exception"

def poll(cond):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        if cond():
            return True
        gc.collect()
        time.sleep(0.05)
    return cond()

# sizes
check("sizes", all(R.sizeof(c) == n for c, n in SIZES.items()), {c: R.sizeof(c) for c in SIZES})
check("alignments", all(R.alignment(c) == n for c, n in ALIGN.items()))
check("unknown", all(raises(lambda c=c: R.sizeof(c), ValueError,
                            "Expecting string of length one" if len(c) != 1 else "Unknown type specification " + c) is True
                     for c in UNKNOWN), [raises(lambda c=c: R.sizeof(c), ValueError) for c in UNKNOWN])
check("unknown letter", raises(lambda: R.Array("w"), ValueError, "Unknown type letter w") is True)

# integers and pointers: store, load, raw bytes
for code, size, values, loads, raw in INT_ROWS:
    a = R.Array(code)(len(values))
    for i, v in enumerate(values):
        a[i] = v
    got = [a[i] for i in range(len(values))]
    mem = bytes(memoryview(a))[:size * len(values)].hex()
    check("int " + code, got == loads and mem == raw, (got, loads, mem, raw))

for code, size, values, loads, raw in FLOAT_ROWS:
    a = R.Array(code)(len(values), values)
    got = [struct.pack("<d", a[i]).hex() for i in range(len(values))]
    mem = bytes(memoryview(a))[:size * len(values)].hex()
    check("float " + code, got == loads and mem == raw and all(type(a[i]) is float for i in range(len(values))),
          (got, loads, mem, raw))
check("float type error", raises(lambda: R.Array("d")(1, ["1.5"]), TypeError) is True)
check("int type error", raises(lambda: R.Array("i")(1, [1.5]), TypeError) is True)

if not WINDOWS:
    a = R.Array("g")(len(X87))
    for i, (v, hx) in enumerate(X87):
        a[i] = v
    mem = bytes(memoryview(a))
    ok = all(mem[16 * i:16 * i + 16].hex() == hx for i, (v, hx) in enumerate(X87) if v == v)
    back = all((a[i] == v) if v == v else (a[i] != a[i]) for i, (v, hx) in enumerate(X87))
    nan_bits = mem[16 * 7 + 8:16 * 7 + 10] == b"\xff\x7f"
    check("x87 store", ok and nan_bits, [mem[16 * i:16 * i + 16].hex() for i in range(len(X87))])
    check("x87 round trip", back, [a[i] for i in range(len(X87))])
    n = R.Array("g")(len(X87_NARROW))
    view = memoryview(n)
    for i, (hx, _) in enumerate(X87_NARROW):
        view[16 * i:16 * i + 16] = bytes.fromhex(hx)
    got = [struct.pack("<d", n[i]).hex() for i in range(len(X87_NARROW))]
    check("x87 narrow", got == [e for _, e in X87_NARROW], (got, [e for _, e in X87_NARROW]))

# bool, VARIANT_BOOL, char
a = R.Array("?")(6, [0, 2, "", "x", None, -1])
check("bool", [a[i] for i in range(6)] == [False, True, False, True, False, True]
      and bytes(memoryview(a))[:6] == b"\x00\x01\x00\x01\x00\x01")
a = R.Array("v")(3, [True, 0, 5])
check("vbool", [a[i] for i in range(3)] == [-1, 0, -1] and bytes(memoryview(a))[:6] == b"\xff\xff\x00\x00\xff\xff")
a = R.Array("c")(3, [b"x", 65, 255])
check("char", [a[i] for i in range(3)] == [b"x", b"A", b"\xff"])
check("char range", raises(lambda: a.__setitem__(0, 256), ValueError, "byte must be in range(0, 256)") is True)
check("char length", raises(lambda: a.__setitem__(0, b"ab"), TypeError, "Expected bytes of length one as character") is True)

# wide characters, u and Z, non-BMP
a = R.Array("u")(4, ["A", "\xe9", "￿"])
check("wchar", [a[i] for i in range(3)] == ["A", "\xe9", "￿"])
check("wchar length", raises(lambda: a.__setitem__(0, "ab"), TypeError,
                             "Expected unicode string of length one as wide character") is True)
smile = "\U0001F600"
if WINDOWS:
    check("wchar non-BMP", raises(lambda: a.__setitem__(3, smile), TypeError,
                                  "the string '\\U0001f600' cannot be converted to a single wchar_t character") is True)
    units = ("A" + smile).encode("utf-16-le") + b"\0\0"
else:
    a[3] = smile
    check("wchar non-BMP", a[3] == smile and bytes(memoryview(a))[12:16] == b"\x00\xf6\x01\x00")
    units = ("A" + smile).encode("utf-32-le") + b"\0\0\0\0"
w = R.Array("c")(len(units))
memoryview(w)[:] = units
check("wcharp2unicode non-BMP", R.wcharp2unicode(w.buffer) == "A" + smile, R.wcharp2unicode(w.buffer))
nunits = 3 if WINDOWS else 2
check("wcharp2rawunicode", R.wcharp2rawunicode(w.buffer, nunits) == "A" + smile and R.wcharp2unicode(w.buffer, 1) == "A")
z = R.Array("Z")(1, [w.buffer])
check("Z holds the address", z[0] == w.buffer and R.wcharp2unicode(z[0]) == "A" + smile)
check("wcharp2unicode NULL", R.wcharp2unicode(0) is None)
if not WINDOWS:
    big = R.Array("I")(2, [0x110000, 0])
    check("wchar out of range", raises(lambda: R.wcharp2unicode(big.buffer), ValueError,
                                       "character U+110000 is not in range [U+0000; U+10ffff]") is True)

# pointer codes take a raw instance
p = R.Array("P")(1)
p[0] = w
check("pointer from instance", p[0] == w.buffer)

# py_object table
class K: pass
o = K()
h = R.handle_of(o)
oa = R.Array("O")(1, [h])
check("object round trip", R.handle_of(o) == h and R.object_of(oa[0]) is o and h != 0)
check("object None", R.object_of(R.handle_of(None)) is None)
check("object id 0", raises(lambda: R.object_of(0), ValueError, "PyObject is NULL") is True)
check("object unknown", raises(lambda: R.object_of(10**12), ValueError, "PyObject is NULL") is True)
def dead_id():
    k = K()
    return R.handle_of(k)
d = dead_id()
check("object dead", poll(lambda: raises(lambda: R.object_of(d), ValueError, "PyObject is NULL") is True))

# shapes
I = R.Array("i")
check("shape cache", R.Array("i") is I and R.Array((I, 1)) is I)
A3 = R.Array((I, 3))
check("shape tuple", R.Array((I, 3)) is A3 and A3.size_alignment() == (12, 4) and A3.size_alignment(2) == (24, 4))
check("shape repr", repr(I) == "<_rawffi.Array 'i' (4, 4)>" and I.size_alignment(3) == (12, 4))
check("shape bad", raises(lambda: R.Array((I, 1, 2)), ValueError) is True and raises(lambda: R.Array(3), TypeError) is True)
x = A3(2)
check("aggregate array", len(x) == 2 and bytes(memoryview(x)) == bytes(24)
      and raises(lambda: x[0], TypeError, "cannot directly read value") is True)

# bounds, slices
a = I(3, [1, 2, 3])
check("len", len(a) == 3)
check("index high", raises(lambda: a[3], IndexError) is True)
check("index negative", raises(lambda: a[-1], IndexError) is True)
check("index type", raises(lambda: a["x"], TypeError, "index must be int or slice") is True)
check("too many", raises(lambda: I(2, [1, 2, 3]), ValueError, "too many items for specified array length") is True)
check("slice only c", raises(lambda: a[0:1], TypeError, "only 'c' arrays support slicing") is True)
c = R.Array("c")(5, [b"a", b"b", b"c", b"d", b"e"])
c[1:3] = b"XY"
check("c slice", c[0:5] == b"aXYde" and c[:2] == b"aX" and c[3:] == b"de")
check("slice bounds", raises(lambda: c[2:9], ValueError, "slice out of bounds") is True)
check("slice resize", raises(lambda: c.__setitem__(slice(0, 2), b"abc"), ValueError, "cannot resize array") is True)
check("slice step", raises(lambda: c[0:4:2], ValueError, "no step support") is True)

# fromaddress, itemaddress, byptr
b = I.fromaddress(a.buffer, 3)
b[2] = 99
check("fromaddress shares", a[2] == 99 and b.buffer == a.buffer and a.itemaddress(1) == a.buffer + 4)
pp = a.byptr()
check("byptr", len(pp) == 1 and pp[0] == a.buffer and pp.shape is R.Array("P"))
check("instance repr", repr(a) == "<_rawffi array %x of length 3>" % a.buffer)

# free, autofree, the Cleaner
f = I(2)
n0 = R._live_blocks()
f.free()
n1 = R._live_blocks()
check("free", n1 == n0 - 1 and raises(lambda: f[0], RuntimeError, "_pyjvm_rawffi: use of freed memory") is True
      and raises(lambda: memoryview(f), RuntimeError) is True and f.buffer == 0)
f.free()
check("double free", R._live_blocks() == n1)
check("autofree has no free", not hasattr(I(1, autofree=True), "free") and hasattr(I(1), "free"))
check("borrowed free", raises(lambda: b.free(), RuntimeError) is True and a[0] == 1)
base = R._live_blocks()
for i in range(10000):
    I(4, autofree=(i % 2 == 0))
check("cleaner", poll(lambda: R._live_blocks() <= base + 100), (base, R._live_blocks()))

# resize
r = R.Array("c")(4, [b"a", b"b", b"c", b"d"])
check("resize minimum", raises(lambda: r.resize(2), ValueError, "minimum size is 4") is True)
r.resize(64)
check("resize", bytes(memoryview(r))[:5] == b"abcd\x00" and memoryview(r).nbytes == 64)
rb = R.Array("c").fromaddress(r.buffer, 4)
check("resize borrowed", raises(lambda: rb.resize(4), ValueError,
                                "Memory cannot be resized because this object doesn't own it") is True)

# a value conversion that frees or resizes the block: the value is converted first, the block checked afterwards
class Hook:
    def __init__(self, act, value):
        self.act, self.value = act, value
    def __index__(self):
        self.act()
        return self.value
    def __float__(self):
        self.act()
        return float(self.value)
    def __bool__(self):
        self.act()
        return bool(self.value)
for code in "id?":
    t = R.Array(code)(2)
    n0 = R._live_blocks()
    got = raises(lambda: t.__setitem__(1, Hook(t.free, 7)), RuntimeError, "_pyjvm_rawffi: use of freed memory")
    check("convert then free " + code, got is True and R._live_blocks() == n0 - 1 and t.buffer == 0, got)
t = R.Array("i")(2, [1, 2])
t[1] = Hook(lambda: t.resize(4096), 77)
check("convert then resize", t[1] == 77 and t[0] == 1 and bytes(memoryview(t))[:8] == struct.pack("=ii", 1, 77)
      and memoryview(t).nbytes == 4096)
c = R.Array("c")(4, [b"a", b"b", b"c", b"d"])
got = raises(lambda: c.__setitem__(slice(Hook(c.free, 1), 3), b"XY"), RuntimeError, "_pyjvm_rawffi: use of freed memory")
check("slice convert then free", got is True and c.buffer == 0, got)
c = R.Array("c")(4, [b"a", b"b", b"c", b"d"])
c[Hook(lambda: c.resize(4096), 1):3] = b"XY"
check("slice convert then resize", c[0:4] == b"aXYd" and memoryview(c).nbytes == 4096, c[0:4])

# strings
s = R.Array("c")(6)
R.rawstring2charp(s.buffer, b"hello")
check("rawstring2charp", R.charp2string(s.buffer) == b"hello" and R.charp2string(s.buffer, 2) == b"he")
R.rawstring2charp(s.buffer, bytearray(b"XYZ"), 1, 1)
check("rawstring2charp offset", R.charp2rawstring(s.buffer, 6) == b"Yello\x00")
R.rawstring2charp(s.buffer, memoryview(b"Q"))
check("rawstring2charp view", R.charp2string(s.buffer) == b"Qello" and R.charp2rawstring(s.buffer) == b"Qello")
check("charp NULL", R.charp2string(0) is None and R.charp2rawstring(0, 0) == b""
      and raises(lambda: R.charp2rawstring(0, 3), ValueError, "NULL pointer access") is True)

# memoryview over raw memory
m = R.Array("B")(8)
mv = memoryview(m)
mv[0] = 7
# shape (8,): since ticket 16 the shape () makes a 0-dim view, which refuses an index as CPython does
nm = R.newmemoryview(mv, 1, "B", (8,))
m2 = memoryview(nm)
m2[1] = 9
z = memoryview(R.newmemoryview(mv, 1, "B", ()))
check("memoryview writable", not mv.readonly and not m2.readonly and m[0] == 7 and m[1] == 9
      and raises(lambda: z.__setitem__(1, 9), TypeError, "invalid indexing of 0-dim memory") is True)
check("bytes of view", bytes(nm)[:3] == b"\x07\x09\x00" and bytes(m) == b"\x07\x09" + bytes(6))
with open("t4_readinto.bin", "wb") as fh:
    fh.write(b"hello")
with open("t4_readinto.bin", "rb") as fh:
    got = fh.readinto(m2)
check("readinto raw", got == 5 and bytes(m)[:5] == b"hello")
ba = bytearray(b"abc")
bv = memoryview(ba)
bv[0] = ord("z")
with open("t4_readinto.bin", "rb") as fh:
    got2 = fh.readinto(ba)
check("bytearray view writable", not bv.readonly and got2 == 3 and ba == bytearray(b"hel"))

# raw_address
check("raw_address", R.raw_address(memoryview(m)) == m.buffer and R.raw_address(memoryview(m)[2:]) == m.buffer + 2)
check("raw_address bytearray", raises(lambda: R.raw_address(memoryview(bytearray(3))), ValueError, "no raw address") is True)
check("raw_address strided", raises(lambda: R.raw_address(memoryview(m)[::2]), ValueError, "no raw address") is True)
# Q1b T8: share_address (from_buffer) also takes an array; raw_address (from_buffer_copy) does not, so a copy leaves the
# array's storage where it is; an array without storage shares one static non-NULL empty buffer, its buffer_info stays 0
import array as _arr
ha = _arr.array("i", [1, 2, 3])
check("raw_address array", raises(lambda: R.raw_address(memoryview(ha)), ValueError, "no raw address") is True)
hv = memoryview(ha)
check("share_address array", R.share_address(hv[1:]) == ha.buffer_info()[0] + 4)
hv.release()
check("share_address ctypes", R.share_address(memoryview(m)) == m.buffer)
check("share_address bytearray", raises(lambda: R.share_address(memoryview(bytearray(3))), ValueError, "no raw address") is True)
e1, e2 = _arr.array("i"), _arr.array("d")
v1, v2 = memoryview(e1), memoryview(e2)
check("share_address empty", R.share_address(v1) != 0 and R.share_address(v1) == R.share_address(v2) and e1.buffer_info() == (0, 0))
v1.release(); v2.release()

# write_unraisable
seen = []
def hook(args):
    seen.append((args.err_msg, args.object, type(args.exc_value).__name__, str(args.exc_value)))
old = sys.unraisablehook
sys.unraisablehook = hook
marker = object()
try:
    raise KeyError("k")
except KeyError as e:
    R.write_unraisable("Exception ignored on calling ctypes callback function", e, marker)
sys.unraisablehook = old
check("write_unraisable", seen == [("Exception ignored on calling ctypes callback function", marker, "KeyError", "'k'")], seen)

# errno, last error, constants
R.set_errno(5)
R.set_last_error(7)
check("errno", R.get_errno() == 5 and R.get_last_error() == 7)
R.set_errno(0)
R.set_last_error(0)
check("constants", R.FUNCFLAG_CDECL == 1 and R.FUNCFLAG_HRESULT == 2 and R.FUNCFLAG_PYTHONAPI == 4
      and R.FUNCFLAG_USE_ERRNO == 8 and R.FUNCFLAG_USE_LASTERROR == 16 and R.SIZEOF_TIME_T == 8
      and R.CTYPES_MAX_ARGCOUNT == 1024 and hasattr(R, "FUNCFLAG_STDCALL") == WINDOWS)
check("mem functions", isinstance(R.memmove_addr, int) and R.memmove_addr > 0 and R.memset_addr > 0
      and R.memmove_addr != R.memset_addr)
print("DONE")
'''

NO_IMPORT = '''
import sys
print("before", "_pyjvm_rawffi" in sys.modules)
'''

MISSING = '''
import os
helper = os.environ["T4_HELPER"]
os.rename(helper, helper + ".away")
try:
    import _pyjvm_rawffi
except ImportError as e:
    print("ImportError", repr(e.name), str(e))
else:
    print("loaded without the helper")
os.rename(helper + ".away", helper)
import _pyjvm_rawffi as R
print("loaded", R.sizeof("i"))
'''

SMOKE = '''
import sys
import _pyjvm_rawffi as R
a = R.Array("i")(3, [1, -2, 2**33 + 7])
print("smoke", sys.version_info[:2] >= (3, 13), [a[i] for i in range(3)], bytes(memoryview(a))[:4].hex(), R.sizeof("q"))
'''
SMOKE_OUT = "smoke True [1, -2, 7] 01000000 8"


def _need_helper(runtime: Path) -> None:
    if not (runtime / NATIVE_SUB / LIB_FILE).is_file():
        if os.environ.get("PYJVM_REQUIRE_RUST") == "1":
            pytest.fail("PYJVM_REQUIRE_RUST=1 but build_runtime did not install the _ctypes helper")
        pytest.skip("the _ctypes helper is not built (no cargo?); set PYJVM_REQUIRE_RUST=1 to make this a failure")


@pytest.fixture(scope="module")
def kit():
    """The programs, compiled once, each in its own tree with the built runtime (and so the helper) copied in."""
    with tempfile.TemporaryDirectory(prefix="pyjvm-ctypes-raw-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        _need_helper(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        trees = {}
        for prog, text in (("main", _main_program()), ("noimport", NO_IMPORT), ("missing", MISSING), ("smoke", SMOKE)):
            src = root / f"{prog}.py"
            src.write_text(text, encoding="utf-8")
            out = root / "out" / prog
            compile_file(src, out, "ConformanceMain")
            shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
            trees[prog] = out
        yield trees, selfhosted


def _run(kit, prog: str, tmp_path: Path, env: dict[str, str] | None = None, java_opts: tuple[str, ...] = (),
         python_exe: str = sys.executable):
    trees, selfhosted = kit
    full = os.environ.copy()
    for key in ("PYJVM_CTYPES_TRACE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "T4_HELPER"):
        full.pop(key, None)
    full.update(env or {})
    full["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(python_exe)
    full["PYJVM_STDLIB"] = (os.environ.get("PYJVM_STDLIB") if python_exe == sys.executable else None) \
        or reference_stdlib(python_exe)
    full["PYTHONIOENCODING"] = "utf-8"
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-XX:ErrorFile=" + str(tmp_path / "hs_err_%p.log"), *java_opts,
           "-cp", str(trees[prog]) + os.pathsep + str(selfhosted), "ConformanceMain"]
    r = subprocess.run(cmd, cwd=tmp_path, capture_output=True, encoding="utf-8", errors="replace", env=full, timeout=300)
    assert not list(tmp_path.glob("hs_err_*.log")), "JVM crash: " + str(list(tmp_path.glob("hs_err_*.log")))
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def _helper(kit, prog: str) -> Path:
    return kit[0][prog] / NATIVE_SUB / LIB_FILE


def test_main_program(kit, tmp_path):
    """Everything of the module on the 3.15 lane, with the trace line and the class-load log."""
    r = _run(kit, "main", tmp_path, {"PYJVM_CTYPES_TRACE": "1"}, java_opts=("-Xlog:class+load:file=classload.log",))
    lines = r.stdout.splitlines()
    assert lines and lines[-1] == "DONE", r.stdout + r.stderr
    fails = [line for line in lines if not line.startswith("OK ") and line != "DONE"]
    assert not fails, "\n".join(fails)
    assert len(lines) > 60
    trace = [line for line in r.stderr.splitlines() if line.startswith("pyjvm: _ctypes helper ")]
    assert trace == [f"pyjvm: _ctypes helper {_helper(kit, 'main')} abi=1"], r.stderr
    log = (tmp_path / "classload.log").read_text(encoding="utf-8", errors="replace")
    assert "pyjvm315.runtime.CtypesNative " in log and "pyjvm315.runtime.CtypesMem " in log
    if WINDOWS:   # PosixModule itself is shared by both OSes; the FFM classes must never load on Windows
        assert "pyjvm315.runtime.PosixNative " not in log and "pyjvm315.runtime.PosixFds " not in log
        assert "pyjvm315.runtime.PosixCtypes" not in log
    else:
        assert "pyjvm315.runtime.Windows" not in log


def test_nothing_loads_before_import(kit, tmp_path):
    r = _run(kit, "noimport", tmp_path, java_opts=("-Xlog:class+load:file=classload.log",))
    assert r.stdout.split() == ["before", "False"]
    log = (tmp_path / "classload.log").read_text(encoding="utf-8", errors="replace")
    assert "pyjvm315.runtime.ImportSupport " in log        # the log covers the runtime
    # CtypesSource loads at startup (importNative asks it about every native import, as test_ctypes_pyjvm allows); no other Ctypes* class
    loaded = {w for line in log.splitlines() for w in line.split() if w.startswith("pyjvm315.runtime.Ctypes")}
    assert loaded <= {"pyjvm315.runtime.CtypesSource"}, loaded
    if not WINDOWS:
        assert "pyjvm315.runtime.Windows" not in log


def test_missing_helper_is_import_error_and_retried(kit, tmp_path):
    helper = _helper(kit, "missing")
    r = _run(kit, "missing", tmp_path, {"T4_HELPER": str(helper)})
    lines = r.stdout.splitlines()
    platform_tag = TAG
    message = (f"_ctypes: the helper library was not found (looked for {helper}); this pyJVM build has no ctypes "
               f"support for {platform_tag}")
    assert lines == [f"ImportError '_ctypes' {message}", "loaded 4"], r.stdout + r.stderr
    assert helper.is_file()


def _lane_python(lane: str) -> str | None:
    xy = lane.replace(".", "")
    bases = [ROOT]
    try:
        common = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, text=True, timeout=30).stdout.strip()
        if common:
            bases.append(Path(common).parent)
    except (OSError, subprocess.TimeoutExpired):
        pass
    candidates = [shutil.which(f"python{lane}")]
    for base in bases:
        candidates += [base / f".venv{xy}" / "Scripts" / "python.exe", base / f".venv{xy}" / "bin" / "python"]
    for c in candidates:
        if c and Path(c).is_file():
            try:
                if reference_version(str(c)) == tuple(int(p) for p in lane.split(".")):
                    return str(c)
            except (subprocess.CalledProcessError, OSError):
                continue
    return None


@pytest.mark.parametrize("lane", ["3.13", "3.14", "3.15"])
def test_lane_smoke(kit, tmp_path, lane):
    exe = sys.executable if "%d.%d" % reference_version(sys.executable) == lane else _lane_python(lane)
    if exe is None:
        pytest.skip(f"no Python {lane} interpreter found for the lane")
    r = _run(kit, "smoke", tmp_path, python_exe=exe)
    assert r.stdout.splitlines() == [SMOKE_OUT], r.stdout + r.stderr


# --- T5 ---
# Ticket 5: Structure shapes in their three forms, instances, bit-fields, nested structures and arrays, and the libffi
# descriptor of every structure (element lists as CPython's stgdict.c builds them; read back from native memory; a
# pyjvm_ffi_cif_new status for each). Per plan 1.10 C1 the packed structure is only checked for its cif status: no
# structure is passed by value here (the call engine is ticket 7).

T5_LETTERS = {"i": "c_int", "d": "c_double", "c": "c_char", "h": "c_short", "q": "c_longlong", "f": "c_float",
              "b": "c_byte", "Q": "c_ulonglong", "H": "c_ushort"}
T5_LAYOUT_CASES = [[("a", "i"), ("b", "d"), ("c", "c")], [("c", "c"), ("h", "h"), ("q", "q"), ("f", "f")],
                   [("x", "b"), ("y", "Q"), ("z", "H")], [("p", "c"), ("q", "c")]]


def _t5_ctypes_layouts() -> list:
    """The C layout of each case, from the host CPython's ctypes (plain fields only: no layout rule is in doubt)."""
    import ctypes
    rows = []
    for fields in T5_LAYOUT_CASES:
        cls = type("S", (ctypes.Structure,), {"_fields_": [(n, getattr(ctypes, T5_LETTERS[c])) for n, c in fields]})
        rows.append((fields, [getattr(cls, n).offset for n, _ in fields], ctypes.sizeof(cls), ctypes.alignment(cls)))
    return rows


def _t5_bool_bits() -> dict:
    """c_bool bit-fields on the host CPython: the setter writes the whole unit, the getter reads the whole unit."""
    import ctypes
    two = type("B2", (ctypes.Structure,), {"_fields_": [("a", ctypes.c_bool, 1), ("b", ctypes.c_bool, 1)]})
    s = two()
    s.b = True
    pre = two.from_buffer_copy(b"\x02")
    mixed = type("BM", (ctypes.Structure,), {"_fields_": [("u", ctypes.c_ubyte, 3), ("t", ctypes.c_bool, 1)]})
    m = mixed()
    m.t = 2
    m.u = 13
    return {"two": (bytes(s).hex(), s.a, s.b), "pre": (pre.a, pre.b),
            "mixed": (bytes(m).hex(), m.t, m.u), "offsets": (two.b.offset, mixed.t.offset)}


def _t5_bit_rows() -> list:
    """Bit-field rows: (letter, width, bit offset, prefill, value, read of prefill, read after store, storage after)."""
    rows = []
    for letter in "bBhHiIlLqQ":
        bits = 8 * SIZES[letter]
        signed = letter.islower()
        prefill = int.from_bytes(bytes.fromhex("a5c3f00f5a3c0ff0")[:SIZES[letter]], "little")
        values = [-1, 0x123456789ABCDEF0123, 0, 5]
        for width in range(1, bits + 1):
            for off in sorted({0, bits - width, (bits - width) // 2}):
                mask = (1 << width) - 1
                for value in (values[(width + off) % 4], (1 << (width - 1)) + values[(width + off + 1) % 4]):
                    def extract(storage):
                        v = (storage >> off) & mask
                        return v - (1 << width) if signed and v >> (width - 1) else v
                    after = (prefill & ~(mask << off)) | ((value & mask) << off)
                    rows.append((letter, width, off, prefill, value, extract(prefill), extract(after),
                                 after.to_bytes(SIZES[letter], "little").hex()))
    return rows


def _t5_program() -> str:
    import json
    data = {"WINDOWS": WINDOWS, "SIZES": SIZES, "LAYOUTS": _t5_ctypes_layouts(), "BOOL_BITS": _t5_bool_bits()}
    head = "".join(f"{k} = {v!r}\n" for k, v in data.items())
    # the corpus as JSON in string pieces: one literal of it would exceed the JVM's method and constant limits
    text = json.dumps(_t5_bit_rows())
    pieces = [text[i:i + 20000] for i in range(0, len(text), 20000)]
    return head + "import json\nBIT_ROWS = json.loads(''.join([\n" + "".join(f"    {p!r},\n" for p in pieces) + "]))\n" + T5_BODY


T5_BODY = r'''
import gc, struct, sys, time
import _pyjvm_rawffi as R

def check(name, ok, detail=""):
    print(("OK " if ok else "FAIL ") + name + ("" if ok else ": " + repr(detail)))

def raises(fn, exc, text=None):
    try:
        fn()
    except exc as e:
        return text is None or str(e) == text or (str(e), text)
    except BaseException as e:
        return ("other", type(e).__name__, str(e))
    return "no exception"

def poll(cond):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        if cond():
            return True
        gc.collect()
        time.sleep(0.05)
    return cond()

S = R.Structure

# PyPy's field-list form against the host's C layouts
for fields, offsets, size, align in LAYOUTS:
    st = S(fields)
    got = ([st.fieldoffset(n) for n, _ in fields], st.size, st.alignment, [st.fieldsize(n) for n, _ in fields])
    check("layout " + "".join(c for _, c in fields), got == (offsets, size, align, [SIZES[c] for _, c in fields]),
          (got, offsets, size, align))
check("size_alignment", S([("a", "i"), ("b", "c")]).size_alignment(3) == (24, 4))
pk = S([("c", "c"), ("i", "i"), ("d", "d")], 0, 1)
pk2 = S([("c", "c"), ("i", "i"), ("d", "d")], pack=2)
check("pack", ([pk.fieldoffset(n) for n in "cid"], pk.size, pk.alignment) == ([0, 1, 5], 13, 1)
      and ([pk2.fieldoffset(n) for n in "cid"], pk2.size, pk2.alignment) == ([0, 2, 6], 14, 2))
u = S([("a", "i"), ("b", "d"), ("c", "c")], 1)
check("union", (u.fieldoffset("a"), u.fieldoffset("b"), u.fieldoffset("c"), u.size, u.alignment) == (0, 0, 0, 8, 8))
bf = S([("a", "i", 3), ("b", "i", 5), ("c", "i", 30), ("d", "h")])
check("pypy bit-fields", [(bf.fieldoffset(n), bf.fieldsize(n)) for n in "abcd"]
      == [(0, 3 << 16), (0, (5 << 16) + 3), (4, 30 << 16), (8, 2)] and bf.size == 12, [(bf.fieldoffset(n), bf.fieldsize(n)) for n in "abcd"])
op = S((24, 8))
check("opaque", (op.size, op.alignment) == (24, 8) and repr(op) == "<_rawffi.Structure  (24, 8)>"
      and raises(lambda: op.fieldoffset("a"), AttributeError, "C Structure has no attribute a") is True)
check("shape repr", repr(S([("a", "i"), ("b", "c")])) == "<_rawffi.Structure 'a' 'b' (8, 4)>")

# errors of the shape forms
check("err tuple size", raises(lambda: S([("a",)]), ValueError, "Expected list of 2- or 3-size tuples") is True)
check("err name", raises(lambda: S([(1, "i")]), TypeError, "structure field name must be string not int") is True)
check("err ascii", raises(lambda: S([("\xe9", "i")]), TypeError, "non-ascii field name") is True)
check("err duplicate", raises(lambda: S([("a", "i"), ("a", "c")]), ValueError, "duplicate field name a") is True)
check("err bit type", raises(lambda: S([("a", "d", 3)]), TypeError, "bit fields not allowed for type") is True)
check("err bit count", raises(lambda: S([("a", "i", 33)]), ValueError, "number of bits invalid for bit field") is True
      and raises(lambda: S([("a", "i", 0)]), ValueError, "number of bits invalid for bit field") is True)
check("err pack", raises(lambda: S([("a", "i")], 0, -1), ValueError, "_pack_ must be a non-negative integer") is True)
check("err letter", raises(lambda: S([("a", "w")]), ValueError, "Unknown type letter w") is True)
check("err layout fit", raises(lambda: S(layout=[("a", "q", 4, 0, 0)], size=8, alignment=8), ValueError) is True)
check("err layout overflow", raises(lambda: S(layout=[("a", "q", 2**63 - 1, 0, 0)], size=8, alignment=8), ValueError) is True
      and raises(lambda: S(layout=[("a", "q", -1, 0, 0)], size=8, alignment=8), ValueError) is True
      and raises(lambda: S(layout=[("a", "q", 0, 0, 0)], size=4, alignment=4), ValueError) is True)
check("err layout bits",raises(lambda: S(layout=[("a", "i", 0, 30, 3)], size=4, alignment=4), ValueError) is True)
check("err layout args", raises(lambda: S(layout=[], size=0), TypeError) is True
      and raises(lambda: S([("a", "i")], layout=[]), TypeError) is True)

# the explicit layout form, read back
lay = S(layout=[("a", "i", 0, 0, 0), ("b", "d", 8, 0, 0), ("c", "c", 16, 0, 0), ("f", "I", 20, 4, 9)], size=24, alignment=8)
check("layout form", ([lay.fieldoffset(n) for n in "abcf"], [lay.fieldsize(n) for n in "abcf"], lay.size, lay.alignment)
      == ([0, 8, 16, 20], [4, 8, 1, (9 << 16) + 4], 24, 8))
x = lay()
x.a, x.b, x.c, x.f = -7, 2.5, b"z", 300
mem = bytes(memoryview(x))
check("layout store", (x.a, x.b, x.c, x.f) == (-7, 2.5, b"z", 300)
      and mem == struct.pack("<i4xdc3xI", -7, 2.5, b"z", 300 << 4), mem.hex())
lu = S(layout=[("i", "i", 0, 0, 0), ("d", "d", 0, 0, 0)], size=8, alignment=8, is_union=True)
v = lu()
v.d = 1.0
check("layout union", v.i == struct.unpack("<ii", struct.pack("<d", 1.0))[0] and lu.size == 8)

# instances
check("instance attrs", x.shape is lay and x.buffer > 0 and x.fieldaddress("b") == x.buffer + 8
      and repr(x) == "<_rawffi struct %x>" % x.buffer)
check("no attribute", raises(lambda: x.zz, AttributeError, "C Structure has no attribute zz") is True
      and raises(lambda: setattr(x, "zz", 1), AttributeError, "C Structure has no attribute zz") is True)
check("isinstance", isinstance(x, R.StructureInstance) and isinstance(lay(autofree=True), R.StructureInstanceAutoFree))
check("no direct instances", raises(lambda: R.StructureInstance(), TypeError) is True)
y = lay.fromaddress(x.buffer)
y.a = 41
check("fromaddress shares", x.a == 41 and y.buffer == x.buffer)
pp = x.byptr()
check("byptr", len(pp) == 1 and pp[0] == x.buffer and pp.shape is R.Array("P"))
mv = memoryview(x)
mv[0] = 9
check("memoryview", not mv.readonly and mv.nbytes == 24 and x.a == 9 and R.raw_address(mv) == x.buffer)
ptrs = S([("p", "P"), ("q", "P")])()
ptrs.p = x
ptrs.q = 2**64 + 5
check("pointer field", ptrs.p == x.buffer and ptrs.q == 5)
check("aggregate field", raises(lambda: S([("s", (lay, 1))])().s, TypeError, "cannot directly read value") is True)

# free, autofree, the Cleaner, resize
f = lay()
n0 = R._live_blocks()
f.free()
check("free", R._live_blocks() == n0 - 1 and f.buffer == 0
      and raises(lambda: f.a, RuntimeError, "_pyjvm_rawffi: use of freed memory") is True
      and raises(lambda: setattr(f, "a", 1), RuntimeError, "_pyjvm_rawffi: use of freed memory") is True
      and raises(lambda: memoryview(f), RuntimeError) is True)
f.free()
check("double free", R._live_blocks() == n0 - 1)
check("autofree has no free", not hasattr(lay(autofree=True), "free") and hasattr(lay(), "free"))
check("borrowed free", raises(lambda: y.free(), RuntimeError) is True and x.a == 9)
check("NULL", raises(lambda: lay.fromaddress(0).a, ValueError, "NULL pointer access") is True)
base = R._live_blocks()
for i in range(4000):
    lay(autofree=(i % 2 == 0))
check("cleaner", poll(lambda: R._live_blocks() <= base + 100), (base, R._live_blocks()))
r = lay()
r.a = 5
check("resize minimum", raises(lambda: r.resize(8), ValueError, "minimum size is 24") is True)
r.resize(256)
check("resize", r.a == 5 and memoryview(r).nbytes == 256)

# a value conversion that frees or resizes the block: converted first, the block checked afterwards
class Hook:
    def __init__(self, act, value):
        self.act, self.value = act, value
    def __index__(self):
        self.act()
        return self.value
    def __float__(self):
        self.act()
        return float(self.value)
    def __bool__(self):
        self.act()
        return bool(self.value)
hs = S(layout=[("i", "i", 0, 0, 0), ("d", "d", 8, 0, 0), ("t", "?", 16, 0, 0), ("bits", "i", 20, 3, 5)], size=24, alignment=8)
for name in ("i", "d", "t", "bits"):
    t = hs()
    n0 = R._live_blocks()
    got = raises(lambda: setattr(t, name, Hook(t.free, 1)), RuntimeError, "_pyjvm_rawffi: use of freed memory")
    check("convert then free " + name, got is True and R._live_blocks() == n0 - 1 and t.buffer == 0, got)
t = hs()
t.i = 11
t.bits = Hook(lambda: t.resize(4096), 9)
check("convert then resize", t.i == 11 and t.bits == 9 and memoryview(t).nbytes == 4096
      and bytes(memoryview(t))[20:24] == struct.pack("<I", 9 << 3))

# bit-field corpus: one structure per letter, every (width, offset) a field of its own over the same storage unit
shapes = {}
for letter in "bBhHiIlLqQ":
    names = sorted({(w, o) for l, w, o, *_ in BIT_ROWS if l == letter})
    shapes[letter] = S(layout=[("f%d_%d" % wo, letter, 0, wo[1], wo[0]) for wo in names], size=SIZES[letter], alignment=SIZES[letter])
insts = {letter: shapes[letter]() for letter in shapes}
bad = []
for letter, w, o, prefill, value, read0, read1, after in BIT_ROWS:
    inst = insts[letter]
    memoryview(inst)[:] = prefill.to_bytes(SIZES[letter], "little")
    name = "f%d_%d" % (w, o)
    got0 = getattr(inst, name)
    setattr(inst, name, value)
    got1 = getattr(inst, name)
    raw = bytes(memoryview(inst)).hex()
    if (got0, got1, raw) != (read0, read1, after):
        bad.append((letter, w, o, value, (got0, read0), (got1, read1), (raw, after)))
check("bit-field corpus (%d rows)" % len(BIT_ROWS), not bad and len(BIT_ROWS) > 1000, bad[:5])
check("bit-field 64", [shapes[l].fieldsize("f64_0") for l in "qQ"] == [64 << 16, 64 << 16])
# ? and v bit-fields use the whole storage unit, as CPython's bool_set/bool_get and v_set/v_get do (BOOL_BITS: host ctypes)
two = S(layout=[("a", "?", 0, 0, 1), ("b", "?", 0, 1, 1)], size=1, alignment=1)
bb = two()
bb.b = True
check("bool bit-fields", (bytes(memoryview(bb)).hex(), bb.a, bb.b) == tuple(BOOL_BITS["two"])
      and BOOL_BITS["offsets"] == (0, 0), (bytes(memoryview(bb)).hex(), bb.a, bb.b, BOOL_BITS))
memoryview(bb)[0] = 2
check("bool bit-field read", (bb.a, bb.b) == tuple(BOOL_BITS["pre"]), (bb.a, bb.b, BOOL_BITS))
bm = S(layout=[("u", "B", 0, 0, 3), ("t", "?", 0, 3, 1)], size=1, alignment=1)()
bm.t = 2
bm.u = 13
check("bool bit-field mixed", (bytes(memoryview(bm)).hex(), bm.t, bm.u) == tuple(BOOL_BITS["mixed"]),
      (bytes(memoryview(bm)).hex(), bm.t, bm.u, BOOL_BITS))
vb = S(layout=[("v", "v", 0, 4, 1)], size=2, alignment=2)()
memoryview(vb)[:] = b"\x02\x00"
r0 = vb.v
vb.v = 1
check("variant bool bit-field", (r0, vb.v, bytes(memoryview(vb))) == (2, -1, b"\xff\xff"), (r0, vb.v))

# nested structures and arrays share memory
inner = S([("x", "i"), ("y", "i")])
H3 = R.Array("h")
outer = S([("p", "c"), ("s", (inner, 1)), ("arr", (H3, 3))])
check("nested layout", ([outer.fieldoffset(n) for n in ("p", "s", "arr")], outer.size, outer.alignment,
                        outer.fieldsize("s"), outer.fieldsize("arr")) == ([0, 4, 12], 20, 4, 8, 6))
o = outer()
sub = inner.fromaddress(o.fieldaddress("s"))
sub.y = -3
arr = H3.fromaddress(o.fieldaddress("arr"), 3)
arr[2] = 77
o.p = b"q"
check("nested shares", bytes(memoryview(o)) == struct.pack("<c3xii4h", b"q", 0, -3, 0, 0, 77, 0)
      and inner.fromaddress(o.fieldaddress("s")).y == -3)
AS = R.Array((inner, 1))
check("array of structures", AS.size_alignment(2) == (16, 4) and R.Array((inner, 1)) is AS)

# descriptors: read the ffi_type back (size_t size; unsigned short alignment, type; ffi_type **elements)
def descr(addr):
    size = R.Array("Q").fromaddress(addr, 1)[0]
    alignment, typ = R.Array("H").fromaddress(addr + 8, 2)[0], R.Array("H").fromaddress(addr + 8, 2)[1]
    els = R.Array("P").fromaddress(addr + 16, 1)[0]
    elements = []
    if els:
        p = R.Array("P").fromaddress(els, 64)
        while p[len(elements)]:
            elements.append(p[len(elements)])
    return size, alignment, typ, elements
T = R._ffi_type
STRUCT = 13
div_t = S([("quot", "i"), ("rem", "i")])
check("descr div_t", descr(T(div_t)) == (8, 4, STRUCT, [T("i"), T("i")]), descr(T(div_t)))
small = S([("a", "c"), ("arr", (H3, 3))])
sd = descr(T(small))
check("descr small array", sd[:3] == (8, 2, STRUCT) and sd[3][0] == T("c")
      and descr(sd[3][1]) == (6, 2, STRUCT, [T("h")] * 3), sd)
big = S([("arr", (R.Array("i"), 5))])
check("descr big array", descr(T(big)) == (20, 4, STRUCT, [T("P")]))
P2 = S([("x", "c"), ("y", "c")])
aos = S([("s", (R.Array((P2, 1)), 3))])
ad = descr(T(aos))
check("descr array of structures", ad[:3] == (6, 1, STRUCT) and descr(ad[3][0]) == (6, 1, STRUCT, [T(P2)] * 3), ad)
aoa = S([("m", (R.Array((R.Array("c"), 2)), 2))])
md = descr(T(aoa))
check("descr array of arrays", md[:3] == (4, 1, STRUCT) and descr(md[3][0]) == (16, 8, STRUCT, [T("P")] * 2), md)
nest = S([("p", "c"), ("s", (div_t, 1))])
check("descr nested", descr(T(nest)) == (12, 4, STRUCT, [T("c"), T(div_t)]))
bits2 = S([("a", "i", 3), ("b", "i", 5)])   # named: a temporary shape's descriptor could be freed before the read
check("descr bit-fields", descr(T(bits2)) == (4, 4, STRUCT, [T("i"), T("i")]))
del bits2
check("descr union", descr(T(u)) == (8, 8, STRUCT, [T("i"), T("d"), T("c")]))
check("descr packed", descr(T(pk)) == (13, 1, STRUCT, [T("c"), T("i"), T("d")]))
check("descr opaque", descr(T(op)) == (24, 8, STRUCT, []))
check("descr (shape, 1)", T((div_t, 1)) == T(div_t) and T(None) != T("i"))

# a nested descriptor stays valid while its parent lives, though nothing else names the child shape
def parent():
    child = S([("a", "d"), ("b", "i")])
    return S([("c", (child, 1)), ("x", "c")])
par = parent()
for _ in range(5):
    gc.collect()
    time.sleep(0.02)
cd = descr(descr(T(par))[3][0])
check("child kept alive", cd == (16, 8, STRUCT, [T("d"), T("i")]), cd)

# pyjvm_ffi_cif_new status (0 = FFI_OK) with each descriptor as result and as argument
for name, st in (("div_t", div_t), ("small", small), ("big", big), ("aos", aos), ("nest", nest), ("union", u),
                 ("bits", bf), ("packed", pk)):
    check("cif " + name, R._cif_status(st, ["i", "i"]) == 0 and R._cif_status("i", [st, "d", st]) == 0
          and R._cif_status(None, [(st, 1)]) == 0)
print("DONE")
'''


@pytest.fixture(scope="module")
def kit5(kit):
    """The T5 program, compiled once, in its own tree with the runtime of the ticket 4 kit copied in."""
    trees, selfhosted = kit
    with tempfile.TemporaryDirectory(prefix="pyjvm-ctypes-t5-") as td:
        root = Path(td)
        src = root / "t5.py"
        src.write_text(_t5_program(), encoding="utf-8")
        out = root / "out" / "t5"
        compile_file(src, out, "ConformanceMain")
        shutil.copytree(trees["main"] / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
        yield {"t5": out}, selfhosted


def _t5_check(r) -> list[str]:
    lines = r.stdout.splitlines()
    assert lines and lines[-1] == "DONE", r.stdout + r.stderr
    fails = [line for line in lines if not line.startswith("OK ") and line != "DONE"]
    assert not fails, "\n".join(fails)
    return lines


def test_t5_structures(kit5, tmp_path):
    """Every T5 check on the 3.15 lane, with the class-load log."""
    r = _run(kit5, "t5", tmp_path, java_opts=("-Xlog:class+load:file=classload.log",))
    assert len(_t5_check(r)) > 60
    log = (tmp_path / "classload.log").read_text(encoding="utf-8", errors="replace")
    assert "pyjvm315.runtime.CtypesRawStruct " in log
    if WINDOWS:
        assert "pyjvm315.runtime.PosixNative " not in log and "pyjvm315.runtime.PosixCtypes" not in log
    else:
        assert "pyjvm315.runtime.Windows" not in log


@pytest.mark.parametrize("lane", ["3.13", "3.14"])
def test_t5_lanes(kit5, tmp_path, lane):
    """The same checks on the other lanes (the descriptor's array rule reads the lane)."""
    exe = _lane_python(lane)
    if exe is None:
        pytest.skip(f"no Python {lane} interpreter found for the lane")
    _t5_check(_run(kit5, "t5", tmp_path, python_exe=exe))


# --- T7 ---
# Ticket 7: the call engine. alt.types, alt.FuncPtr (fromaddr, getfunc, Python values), the raw FuncPtr and CDLL.ptr
# (length-1 arrays and structure instances), results per type, the cif cache, the variadic split, the errno and last
# error flags, the FUNCFLAG_PYTHONAPI refusal and CTYPES_MAX_ARGCOUNT. C functions from the C library and from
# pyjvm-testlib (built here into a temporary cache, as test_ctypes_helper.py does). Per plan 1.10 C1 the packed
# structure is passed by value on Windows only.

T7_BODY = r'''
import gc, math, os, struct, sys, threading, time
import _pyjvm_rawffi as R
from _pyjvm_rawffi import alt

T = alt.types

def check(name, ok, detail=""):
    print(("OK " if ok else "FAIL ") + name + ("" if ok else ": " + repr(detail)))

def raises(fn, exc, text=None):
    try:
        fn()
    except exc as e:
        return text is None or str(e) == text or (str(e), text)
    except BaseException as e:
        return ("other", type(e).__name__, str(e))
    return "no exception"

def err(name, fn, exc, text=None):
    r = raises(fn, exc, text)
    check(name, r is True, r)

def same(a, b):
    return type(a) is type(b) and (repr(a) == repr(b) if isinstance(a, float) else a == b)

libc = alt.get_libc()
rlibc = R.get_libc()
test = alt.CDLL(os.environ["T7_TESTLIB"])
rtest = R.CDLL(os.environ["T7_TESTLIB"])
SIZE_T = T.ulonglong
LONG_MAX = 2**31 - 1 if WINDOWS else 2**63 - 1

# ---- alt.types ---------------------------------------------------------------------------------------------------
NAMES = ["slong", "sint", "sshort", "sbyte", "slonglong", "ulong", "uint", "ushort", "ubyte", "ulonglong", "char",
         "unichar", "double", "float", "void", "void_p", "char_p", "unichar_p", "longdouble"]
check("types names", [getattr(T, n).name for n in NAMES] == NAMES)
check("types repr", repr(T.sint) == "<ffi type sint>" and repr(T.char_p) == "<ffi type char_p>", repr(T.sint))
SIZEOF = {"slong": 4 if WINDOWS else 8, "sint": 4, "sshort": 2, "sbyte": 1, "slonglong": 8, "ulong": 4 if WINDOWS else 8,
          "uint": 4, "ushort": 2, "ubyte": 1, "ulonglong": 8, "char": 1, "unichar": 2 if WINDOWS else 4, "double": 8,
          "float": 4, "void": 1, "void_p": 8, "char_p": 8, "unichar_p": 8, "longdouble": 8 if WINDOWS else 16}
check("types sizeof", {n: getattr(T, n).sizeof() for n in NAMES} == SIZEOF, {n: getattr(T, n).sizeof() for n in NAMES})
check("Pointer(char)", T.Pointer(T.char) is T.char_p and T.Pointer(T.unichar) is T.unichar_p)
pint = T.Pointer(T.sint)
check("Pointer cached", pint is T.Pointer(T.sint) and pint.name == "(pointer to sint)" and pint.sizeof() == 8)
check("deref_pointer", pint.deref_pointer() is T.sint and T.char_p.deref_pointer() is T.char and T.sint.deref_pointer() is None)
check("Pointer of Pointer", T.Pointer(pint).name == "(pointer to (pointer to sint))")
err("Pointer of int", lambda: T.Pointer(5), TypeError, "expected FFIType, got int object")
err("no FFIType()", lambda: type(T.sint)(), TypeError)
err("no FuncPtr()", lambda: alt.FuncPtr(), TypeError)

# ---- get_ffi_type ------------------------------------------------------------------------------------------------
div_t = R.Structure([("quot", "i"), ("rem", "i")])
dt = div_t.get_ffi_type()
check("get_ffi_type", dt is div_t.get_ffi_type() and repr(dt) == "<ffi type <unknown>>" and dt.sizeof() == 8
      and dt.deref_pointer() is None, repr(dt))
check("get_ffi_type descriptor", R._ffi_type(div_t) != 0)

# ---- every scalar type as argument and result (pyjvm-testlib echo functions) -------------------------------------
F32 = lambda v: struct.unpack("f", struct.pack("f", v))[0]
LONGW, ULONGW, WCH = ("i32", "u32", "u16") if WINDOWS else ("i64", "u64", "u32")
ECHO = [
    ("i8", "sbyte", [(-128, -128), (127, 127), (255, -1), (-1, -1), (True, 1)]),
    ("u8", "ubyte", [(0, 0), (255, 255), (256, 0), (-1, 255)]),
    ("i16", "sshort", [(-32768, -32768), (32767, 32767), (65535, -1)]),
    ("u16", "ushort", [(65535, 65535), (65536, 0), (-1, 65535)]),
    ("i32", "sint", [(-2**31, -2**31), (2**31 - 1, 2**31 - 1), (2**32 + 5, 5), (2**31, -2**31)]),
    ("u32", "uint", [(2**32 - 1, 2**32 - 1), (-1, 2**32 - 1), (2**32, 0)]),
    ("i64", "slonglong", [(-2**63, -2**63), (2**63 - 1, 2**63 - 1), (2**64 - 1, -1), (2**64 + 3, 3)]),
    ("u64", "ulonglong", [(2**64 - 1, 2**64 - 1), (-1, 2**64 - 1), (2**63, 2**63), (0, 0)]),
    (LONGW, "slong", [(-5, -5), (2**31 - 1, 2**31 - 1)] + ([(2**40, 2**40)] if not WINDOWS else [(2**32 - 1, -1)])),
    (ULONGW, "ulong", [(2**32 - 1, 2**32 - 1)] + ([(2**64 - 1, 2**64 - 1)] if not WINDOWS else [(2**32, 0)])),
    ("ptr", "void_p", [(0, 0), (2**64 - 1, 2**64 - 1), (None, 0), (-1, 2**64 - 1)]),
    ("u8", "char", [(b"A", b"A"), ("\xff", b"\xff"), (b"\x00", b"\x00")]),
    (WCH, "unichar", [("A", "A"), ("\xe9", "\xe9"), ("￿", "￿")] + ([] if WINDOWS else [("\U0001F600", "\U0001F600")])),
    ("f32", "float", [(1.5, 1.5), (-0.0, -0.0), (3.0e38, F32(3.0e38)), (1e-40, F32(1e-40)), (math.inf, math.inf), (2, 2.0)]),
    ("f64", "double", [(1.5, 1.5), (5e-324, 5e-324), (1.7976931348623157e308, 1.7976931348623157e308), (-math.inf, -math.inf), (7, 7.0)]),
]
for fname, tname, pairs in ECHO:
    t = getattr(T, tname)
    f = test.getfunc("pyjvm_testlib_echo_" + fname, [t], t)
    got = [f(a) for a, _ in pairs]
    check("echo " + tname, all(same(g, w) for g, (_, w) in zip(got, pairs)), list(zip(got, [w for _, w in pairs])))
nanf = test.getfunc("pyjvm_testlib_echo_f64", [T.double], T.double)(math.nan)
check("echo nan", math.isnan(nanf))
check("echo float is 4 bytes", test.getfunc("pyjvm_testlib_echo_f32", [T.float], T.float)(0.1) == F32(0.1))
arr = R.Array("i")(1)
check("echo raw instance as pointer", test.getfunc("pyjvm_testlib_echo_ptr", [T.void_p], T.void_p)(arr) == arr.buffer)

MIXT = [T.sbyte, T.ushort, T.sint, T.float, T.double, T.slonglong, T.ubyte, T.double, T.sshort, T.float, T.ulonglong, T.double]
MIXV = [1, 2, 3, 0.5, 0.25, -4, 200, 1.5, -7, 2.5, 2**40, -0.125]
mix = test.getfunc("pyjvm_testlib_mix", MIXT, T.double)
check("twelve mixed arguments", mix(*MIXV) == sum(float(v) * (i + 1) for i, v in enumerate(MIXV)), mix(*MIXV))

# ---- the C library -----------------------------------------------------------------------------------------------
strlen = libc.getfunc("strlen", [T.char_p], SIZE_T)
check("strlen", [strlen(b"hello"), strlen(b""), strlen(b"a\x00bc")] == [5, 0, 1])
strlen.free_temp_buffers()
check("getaddr", strlen.getaddr() == libc.getaddressindll("strlen"))
c_abs = libc.getfunc("abs", [T.sint], T.sint)
check("abs", [c_abs(-5), c_abs(7), c_abs(-2**31 + 1)] == [5, 7, 2**31 - 1])
labs = libc.getfunc("labs", [T.slong], T.slong)
check("labs", labs(-70000) == 70000 and (labs(2**32 - 7) == 7 if WINDOWS else labs(-2**40) == 2**40))
strchr = libc.getfunc("strchr", [T.char_p, T.sint], T.char_p)
p = strchr(b"hello", ord("l"))
check("strchr", p != 0 and R.charp2string(p) == b"llo", p)
check("strchr missing", strchr(b"hello", ord("z")) == 0)
strchr.free_temp_buffers()
atoi = libc.getfunc("atoi", [T.char_p], T.sint)
check("atoi", [atoi(b"-123"), atoi(b"42abc"), atoi(b"x")] == [-123, 42, 0])
atoi.free_temp_buffers()
memcmp = libc.getfunc("memcmp", [T.void_p, T.void_p, SIZE_T], T.sint)
ma = R.Array("c")(3, [b"a", b"b", b"c"])
mb = R.Array("c")(3, [b"a", b"b", b"d"])
check("memcmp", memcmp(ma, mb, 3) < 0 and memcmp(mb, ma, 3) > 0 and memcmp(ma, mb, 2) == 0 and memcmp(ma.buffer, ma, 3) == 0
      and memcmp(None, None, 0) == 0)
wcslen = libc.getfunc("wcslen", [T.unichar_p], SIZE_T)
check("wcslen units", wcslen("a\U0001F600b") == (4 if WINDOWS else 3) and wcslen("") == 0)
wcslen.free_temp_buffers()

class AsPointer:
    seen = []
    def __init__(self, target):
        self.target = target
    def _as_ffi_pointer_(self, ffitype):
        AsPointer.seen.append(ffitype)
        return self.target
hello = R.Array("c")(6, [b"h", b"e", b"l", b"l", b"o", b"\x00"])
strlen_v = libc.getfunc("strlen", [T.void_p], SIZE_T)
check("_as_ffi_pointer_", strlen_v(AsPointer(hello)) == 5 and strlen_v(AsPointer(hello.buffer)) == 5
      and AsPointer.seen == [T.void_p, T.void_p], AsPointer.seen)
check("char_p takes a raw instance", strlen(hello) == 5)

# a later argument's conversion frees an earlier argument's block: the address is read only at the call
class Hook:
    def __init__(self, fn, v):
        self.fn, self.v = fn, v
    def __index__(self):
        self.fn()
        return self.v
mc = R.Array("c")(3, [b"a", b"b", b"c"])
err("freed before the call", lambda: memcmp(mc, mb, Hook(mc.free, 3)), RuntimeError, "_pyjvm_rawffi: use of freed memory")

# a bytes argument's copy lives as long as the bytes object (CPython passes the object's own buffer): a pointer the
# callee returns into it stays valid after the call and after free_temp_buffers; one copy serves every call
strtol0 = libc.getfunc("strtol", [T.char_p, T.void_p, T.sint], T.slong)
src = b"12" + b"abc"
endp = R.Array("P")(1)
v = strtol0(src, endp, 10)
strtol0.free_temp_buffers()
gc.collect()
check("strtol end pointer after the call", v == 12 and R.charp2string(endp[0]) == b"abc", (v, endp[0]))
strchr_v = libc.getfunc("strchr", [T.char_p, T.sint], T.void_p)
hay = b"hay" + b"stack"
p = strchr_v(hay, ord("s"))
a1 = R.charp2string(p)
strchr_v.free_temp_buffers()
gc.collect()
a2 = R.charp2string(p)
check("strchr void_p result after the call", a1 == a2 == b"stack" and strchr_v(hay, ord("h")) == p - 3, (a1, a2))
check("one copy per bytes object", strtol0(src, endp, 10) == 12 and R.charp2string(endp[0]) == b"abc"
      and strchr_v(src, ord("a")) == endp[0])

# 10,000 distinct bytes arguments, dropped: the Cleaner frees their copies
gc.collect()
time.sleep(0.2)
n0 = R._live_blocks()
for i in range(10000):
    strlen(b"%d" % i)
deadline = time.monotonic() + 60
while R._live_blocks() - n0 > 100 and time.monotonic() < deadline:
    gc.collect()
    time.sleep(0.1)
check("dropped bytes copies freed", R._live_blocks() - n0 <= 100, (n0, R._live_blocks()))

# a str argument's copy lives for its call only, freed even when a later argument fails
wcslen2 = alt.FuncPtr.fromaddr(wcslen.getaddr(), "wcslen", [T.unichar_p, T.sint], SIZE_T)
word = "w" * 3 + "ord"
n3 = R._live_blocks()
ok = wcslen2(word, 0) == 6
n4 = R._live_blocks()
err("failed call", lambda: wcslen2(word, "x"), TypeError)
check("str copies freed after the call", ok and n4 <= n3 and R._live_blocks() <= n3, (n3, n4, R._live_blocks()))

# ---- snprintf: the declared variadic split (and CPython's undeclared form on Windows) ----------------------------
fmt_lib = alt.CDLL("msvcrt") if WINDOWS else libc
SNPRINTF = "_snprintf" if WINDOWS else "snprintf"
buf = R.Array("c")(64)
snp = fmt_lib.getfunc(SNPRINTF, [T.void_p, SIZE_T, T.char_p, T.sint, T.char_p, T.double], T.sint, variadic_args=3)
n = snp(buf, 64, b"%d %s %.2f", 7, b"x", 1.5)
snp.free_temp_buffers()
check("snprintf declared", n == 8 and buf[0:8] == b"7 x 1.50", (n, buf[0:12]))
if WINDOWS:
    buf2 = R.Array("c")(64)
    und = fmt_lib.getfunc(SNPRINTF, [T.void_p, SIZE_T, T.char_p, T.sint, T.char_p, T.double], T.sint, variadic_args=6)
    n = und(buf2, 64, b"%d %s %.2f", 7, b"x", 1.5)
    und.free_temp_buffers()
    check("_snprintf undeclared", n == 8 and buf2[0:8] == b"7 x 1.50", (n, buf2[0:12]))
err("variadic_args range", lambda: fmt_lib.getfunc(SNPRINTF, [T.void_p], T.sint, variadic_args=2), ValueError,
    "variadic_args must be in range(0, 2), not 2")

# ---- structures by value ------------------------------------------------------------------------------------------
cdiv = libc.getfunc("div", [T.sint, T.sint], dt)
r = cdiv(-7, 2)
check("div", type(r).__name__ == "StructureInstanceAutoFree" and (r.quot, r.rem) == (-3, -1) and r.shape is div_t, (r.quot, r.rem))
tdiv = test.getfunc("pyjvm_testlib_div", [T.sint, T.sint], dt)
check("testlib div", [(x.quot, x.rem) for x in (tdiv(-7, 2), tdiv(2**31 - 1, -1), tdiv(1, 0))] == [(-3, -1), (-(2**31 - 1), 0), (0, 0)])
Big = R.Structure([("a", "q"), ("b", "q"), ("c", "q")])
big = test.getfunc("pyjvm_testlib_big", [], Big.get_ffi_type())
r = big()
check("testlib big", (r.a, r.b, r.c) == (1, -2, 3))
Dd = R.Structure([("x", "d"), ("y", "d")])
dd = test.getfunc("pyjvm_testlib_dd", [Dd.get_ffi_type()], T.double)
d = Dd()
d.x, d.y = 1.5, 0.25
check("testlib dd", dd(d) == 15.25 and (d.x, d.y) == (1.5, 0.25))
err("struct of the wrong size", lambda: dd(div_t()), TypeError,
    "Argument 1 should be a structure of size 16 and alignment 8, got instead size 8 and alignment 4")
err("struct argument not a struct", lambda: dd(1.5), TypeError, "expected StructureInstance, got float object")
if WINDOWS:   # plan 1.10 C1: a packed structure by value (by reference on Win64); never on Linux
    P5 = R.Structure([("c", "B"), ("i", "i")], 0, 1)
    makep5 = test.getfunc("pyjvm_testlib_makep5", [T.ubyte, T.sint], P5.get_ffi_type())
    r = makep5(9, 70000)
    check("packed result", (P5.size, P5.alignment) == (5, 1) and (r.c, r.i) == (9, 70000), (r.c, r.i))
    sump5 = test.getfunc("pyjvm_testlib_sump5", [P5.get_ffi_type()], T.sint)
    q = P5()
    q.c, q.i = 3, -5
    check("packed argument", sump5(q) == 2995 and sump5(makep5(1, 2)) == 1002)

# ---- long double ------------------------------------------------------------------------------------------------
if WINDOWS:   # long double is double on Windows
    lfabs = libc.getfunc("fabs", [T.longdouble], T.longdouble)
    check("longdouble", lfabs(-2.25) == 2.25)
else:
    libm = alt.CDLL("libm.so.6")
    lfabs = libm.getfunc("fabsl", [T.longdouble], T.longdouble)
    ldexpl = libm.getfunc("ldexpl", [T.longdouble, T.sint], T.longdouble)
    check("longdouble", [lfabs(-2.25), lfabs(1.7976931348623157e308), ldexpl(1.5, 3), ldexpl(5e-324, 1)]
          == [2.25, 1.7976931348623157e308, 12.0, 1e-323])
    rf = R.CDLL("libm.so.6").ptr("fabsl", ["g"], "g")
    check("raw longdouble", rf(R.Array("g")(1, [-1.5]))[0] == 1.5)

# ---- argument errors ----------------------------------------------------------------------------------------------
err("argument count", lambda: strlen(b"a", b"b"), TypeError, "strlen() takes exactly 1 argument (2 given)")
err("argument count plural", lambda: memcmp(), TypeError, "memcmp() takes exactly 3 arguments (0 given)")
err("void argument", lambda: alt.FuncPtr.fromaddr(strlen.getaddr(), "f", [T.void], T.sint), TypeError, "void is not a valid argument type")
err("int argument from str", lambda: c_abs("x"), TypeError)
err("int argument from float", lambda: c_abs(1.5), TypeError)
err("double argument from str", lambda: test.getfunc("pyjvm_testlib_echo_f64", [T.double], T.double)("1.5"), TypeError,
    "must be real number, not str")
echo_c = test.getfunc("pyjvm_testlib_echo_u8", [T.char], T.char)
err("char from int", lambda: echo_c(65), TypeError, "ord() expected string of length 1, but int found")
err("char of length 2", lambda: echo_c(b"ab"), TypeError, "ord() expected a character, but string of length 2 found")
err("argtypes not FFIType", lambda: alt.FuncPtr.fromaddr(1, "f", ["i"], T.sint), TypeError, "expected FFIType, got str object")
err("name not str", lambda: alt.FuncPtr.fromaddr(1, 5, [], T.sint), TypeError)
if WINDOWS:
    err("getfunc missing", lambda: libc.getfunc("no_such_function_t7", [], T.sint), AttributeError, "function 'no_such_function_t7' not found")
    err("getfunc missing ordinal", lambda: libc.getfunc(2**16 + 65535, [], T.sint), AttributeError, "function ordinal 65535 not found")
else:
    try:
        libc.getfunc("no_such_function_t7", [], T.sint)
        text = "no exception"
    except AttributeError as e:
        text = str(e)
    check("getfunc missing", text.endswith("undefined symbol: no_such_function_t7"), text)

# ---- errno and last error flags -----------------------------------------------------------------------------------
USE_ERRNO = R.FUNCFLAG_CDECL | R.FUNCFLAG_USE_ERRNO
strtol = libc.getfunc("strtol", [T.char_p, T.void_p, T.sint], T.slong, flags=USE_ERRNO)
R.set_errno(0)
v = strtol(b"99999999999999999999999", None, 10)
strtol.free_temp_buffers()
mine = R.get_errno()
other = []
th = threading.Thread(target=lambda: other.append(R.get_errno()))
th.start()
th.join()
check("strtol errno flag", v == LONG_MAX and mine == 34 and other == [0], (v, mine, other))
seterr = test.getfunc("pyjvm_testlib_set_errno", [T.sint], T.void, flags=USE_ERRNO)
R.set_errno(0)
check("errno copied out", seterr(7) is None and R.get_errno() == 7)
seterr_noflag = test.getfunc("pyjvm_testlib_set_errno", [T.sint], T.void)
R.set_errno(0)
seterr_noflag(9)
check("no errno flag, no swap", R.get_errno() == 0)
seterr_addr = alt.FuncPtr.fromaddr(seterr.getaddr(), "set_errno", [T.sint], T.void, USE_ERRNO)
seterr_addr(11)
check("errno flag through fromaddr", R.get_errno() == 11)
R.set_errno(0)
if WINDOWS:
    USE_LE = R.FUNCFLAG_USE_LASTERROR
    k32 = alt.WinDLL("kernel32")
    SetLastError = k32.getfunc("SetLastError", [T.uint], T.void, flags=USE_LE)
    GetLastError = k32.getfunc("GetLastError", [], T.uint, flags=USE_LE)
    R.set_last_error(0)
    SetLastError(1234)
    a1 = R.get_last_error()
    R.set_last_error(4321)
    a2 = GetLastError()
    SetLastError_nf = k32.getfunc("SetLastError", [T.uint], T.void)
    SetLastError_nf(55)
    a3 = R.get_last_error()
    check("SetLastError round trip", (a1, a2, a3) == (1234, 4321, 4321), (a1, a2, a3))
    R.set_last_error(0)

# ---- the cif cache ------------------------------------------------------------------------------------------------
TEN = [T.sbyte, T.ubyte, T.sshort, T.ushort, T.sint, T.uint, T.slonglong, T.ulonglong, T.float, T.double]
addr = c_abs.getaddr()
def signatures():
    for i in range(1000):
        args = [TEN[i // 100], TEN[i // 10 % 10], TEN[i % 10], T.double, T.ushort, T.sbyte, T.float, T.ubyte]
        alt.FuncPtr.fromaddr(addr, "sig", args, T.sshort)
base = R._cif_cache_size()
signatures()
first = R._cif_cache_size() - base
signatures()
second = R._cif_cache_size() - base
check("cif cache", (first, second) == (1000, 1000), (first, second))

# ---- CTYPES_MAX_ARGCOUNT, FUNCFLAG_PYTHONAPI ----------------------------------------------------------------------
err("1025 arguments", lambda: alt.FuncPtr.fromaddr(addr, "abs", [T.sint] * 1025, T.sint), TypeError,
    "too many arguments (1025), maximum is 1024")
err("1025 raw arguments", lambda: R.FuncPtr(addr, ["i"] * 1025, "i"), TypeError, "too many arguments (1025), maximum is 1024")
wide = alt.FuncPtr.fromaddr(addr, "abs", [T.sint] * 1024, T.sint)
check("1024 arguments", wide(-9, *([0] * 1023)) == 9)
api = alt.FuncPtr.fromaddr(addr, "Py_IncRef", [T.void_p], T.void, R.FUNCFLAG_CDECL | R.FUNCFLAG_PYTHONAPI)
err("PYTHONAPI refused", lambda: api(0), NotImplementedError, "pyJVM has no CPython C API: Py_IncRef cannot be called through ctypes")
anon = alt.FuncPtr.fromaddr(addr, "", [T.sint], T.sint, R.FUNCFLAG_PYTHONAPI)
err("PYTHONAPI refused unnamed", lambda: anon(1), NotImplementedError,
    "pyJVM has no CPython C API: the function at 0x%x cannot be called through ctypes" % addr)
err("raw PYTHONAPI refused", lambda: R.FuncPtr(addr, ["i"], "i", R.FUNCFLAG_PYTHONAPI)(R.Array("i")(1)), NotImplementedError)

# ---- the raw FuncPtr and CDLL.ptr --------------------------------------------------------------------------------
I = R.Array("i")
rabs = R.FuncPtr(rlibc.getaddressindll("abs"), ["i"], "i")
r = rabs(I(1, [-42]))
check("raw call", type(r).__name__ == "ArrayInstanceAutoFree" and len(r) == 1 and r[0] == 42)
check("raw buffer", rabs.buffer == rlibc.getaddressindll("abs") and rabs.byptr()[0] == rabs.buffer)
err("raw count", lambda: rabs(), TypeError, "Wrong number of arguments: expected 1, got 0")
err("raw length", lambda: rabs(I(2)), TypeError, "Argument 1 should be an array of length 1, got length 2")
err("raw typecode", lambda: rabs(R.Array("h")(1)), TypeError, "Argument 1 should be typecode i, got h")
err("raw not an array", lambda: rabs(5), TypeError, "expected ArrayInstance, got int object")
rstrlen = rlibc.ptr("strlen", ["P"], "Q")
check("raw pointer letters mix", rstrlen(R.Array("z")(1, [hello.buffer]))[0] == 5 and rstrlen(R.Array("P")(1, [hello.buffer]))[0] == 5)
rdiv = rlibc.ptr("div", ["i", "i"], (div_t, 1))
r = rdiv(I(1, [-7]), I(1, [2]))
check("raw struct result", type(r).__name__ == "StructureInstanceAutoFree" and (r.quot, r.rem) == (-3, -1))
rdd = R.FuncPtr(rtest.getaddressindll("pyjvm_testlib_dd"), [(Dd, 1)], "d")
check("raw struct argument", rdd(d)[0] == 15.25)
err("raw struct mismatch", lambda: rdd(div_t()), TypeError,
    "Argument 1 should be a structure of size 16 and alignment 8, got instead size 8 and alignment 4")
rseterr = R.FuncPtr(rtest.getaddressindll("pyjvm_testlib_set_errno"), ["i"], None, R.FUNCFLAG_CDECL | R.FUNCFLAG_USE_ERRNO)
R.set_errno(0)
check("raw void result and errno flag", rseterr(I(1, [5])) is None and R.get_errno() == 5)
R.set_errno(0)
RAW_ECHO = [("i8", "b", -1, -1), ("u8", "B", 255, 255), ("i16", "h", -2, -2), ("u16", "H", 65535, 65535),
            ("i32", "i", -3, -3), ("u32", "I", 2**32 - 1, 2**32 - 1), ("i64", "q", -2**63, -2**63),
            ("u64", "Q", 2**64 - 1, 2**64 - 1), ("f32", "f", 0.1, F32(0.1)), ("f64", "d", 0.1, 0.1),
            ("u8", "c", b"Z", b"Z"), ("u8", "?", True, True), ("ptr", "P", 2**64 - 1, 2**64 - 1)]
bad = []
for fname, letter, value, want in RAW_ECHO:
    f = rtest.ptr("pyjvm_testlib_echo_" + fname, [letter], letter)
    got = f(R.Array(letter)(1, [value]))[0]
    if not same(got, want):
        bad.append((letter, got, want))
check("raw echo", not bad, bad)
err("raw missing symbol", lambda: rlibc.ptr("no_such_function_t7", [], "i"), AttributeError)
err("raw unknown letter", lambda: R.FuncPtr(addr, ["w"], "i"), ValueError, "Unknown type letter w")
print("DONE")
'''

T7_THREADS = r'''
import threading, time
import _pyjvm_rawffi as R
from _pyjvm_rawffi import alt
T = alt.types
strlen = alt.get_libc().getfunc("strlen", [T.char_p], T.ulonglong)
N = 100000
results = [None] * 8
def work(k):
    s = b"y" * (k + 1)
    total = 0
    for _ in range(N):
        total += strlen(s)
        strlen.free_temp_buffers()
    results[k] = total
threads = [threading.Thread(target=work, args=(k,)) for k in range(8)]
t0 = time.monotonic()
for t in threads:
    t.start()
for t in threads:
    t.join()
ok = results == [(k + 1) * N for k in range(8)]
print(("OK" if ok else "FAIL") + " 8 threads x %d strlen calls" % N + ("" if ok else ": " + repr(results)), round(time.monotonic() - t0, 1))
print("DONE")
'''


def _t7_testlib(tmp_path_factory) -> Path:
    sys.path.insert(0, str(ROOT / "tools"))
    import native_build
    if native_build.find_cargo() is None:
        if os.environ.get("PYJVM_REQUIRE_RUST") == "1":
            pytest.fail("PYJVM_REQUIRE_RUST=1 but no cargo was found")
        pytest.skip("no cargo found (set PYJVM_REQUIRE_RUST=1 to make this a failure)")
    cache = tmp_path_factory.mktemp("t7-native-cache")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv(native_build.CACHE_ENV, str(cache))
        mp.delenv(native_build.SOURCE_ENV, raising=False)
        return native_build.build("pyjvm-testlib")


@pytest.fixture(scope="module")
def kit7(kit, tmp_path_factory):
    """The T7 programs, compiled once, with the runtime of the ticket 4 kit; and the test library's path."""
    trees, selfhosted = kit
    testlib = _t7_testlib(tmp_path_factory)
    with tempfile.TemporaryDirectory(prefix="pyjvm-ctypes-t7-") as td:
        root = Path(td)
        out = {}
        for prog, text in (("t7", f"WINDOWS = {WINDOWS!r}\n" + T7_BODY), ("t7threads", T7_THREADS)):
            src = root / f"{prog}.py"
            src.write_text(text, encoding="utf-8")
            out[prog] = root / "out" / prog
            compile_file(src, out[prog], "ConformanceMain")
            shutil.copytree(trees["main"] / "pyjvm315", out[prog] / "pyjvm315", dirs_exist_ok=True)
        yield (out, selfhosted), testlib


def test_t7_calls(kit7, tmp_path):
    """Every T7 check on the 3.15 lane, with the class-load log."""
    k, testlib = kit7
    r = _run(k, "t7", tmp_path, {"T7_TESTLIB": str(testlib)}, java_opts=("-Xlog:class+load:file=classload.log",))
    assert len(_t5_check(r)) > 70
    log = (tmp_path / "classload.log").read_text(encoding="utf-8", errors="replace")
    assert "pyjvm315.runtime.CtypesCall " in log and "pyjvm315.runtime.CtypesCallArgs " in log
    if WINDOWS:
        assert "pyjvm315.runtime.PosixNative " not in log and "pyjvm315.runtime.PosixCtypes" not in log
    else:
        assert "pyjvm315.runtime.Windows" not in log


@pytest.mark.parametrize("lane", ["3.13", "3.14"])
def test_t7_lanes(kit7, tmp_path, lane):
    exe = _lane_python(lane)
    if exe is None:
        pytest.skip(f"no Python {lane} interpreter found for the lane")
    k, testlib = kit7
    _t5_check(_run(k, "t7", tmp_path, {"T7_TESTLIB": str(testlib)}, python_exe=exe))


def test_t7_threads(kit7, tmp_path):
    """8 threads calling strlen 100,000 times each through one alt.FuncPtr (threads only, no processes)."""
    k, _ = kit7
    r = _run(k, "t7threads", tmp_path)
    _t5_check(r)


# --- T8 ---
# Ticket 8: the callback engine. _pyjvm_rawffi.CallbackPtr (libffi closures on one FFM upcall stub): arguments as PyPy
# passes them (slot addresses, structure instances), results per type with the ffi_arg widening (read through the
# _invoke_upcall test hook, since libffi narrows the slot again on the way back), the unraisable texts per lane, the
# zeroed slot, errno and last error through the closure flags (plan 1.10 C2), calls from a foreign OS thread,
# re-entrancy, free and the Cleaner. Per plan 1.10 C1 every structure here is aligned.

T8_BODY = r'''
import gc, math, os, struct, sys, threading, time
import _pyjvm_rawffi as R
from _pyjvm_rawffi import alt

T = alt.types

def check(name, ok, detail=""):
    print(("OK " if ok else "FAIL ") + name + ("" if ok else ": " + repr(detail)))

def raises(fn, exc, text=None):
    try:
        fn()
    except exc as e:
        return text is None or str(e) == text or (str(e), text)
    except BaseException as e:
        return ("other", type(e).__name__, str(e))
    return "no exception"

def err(name, fn, exc, text=None):
    r = raises(fn, exc, text)
    check(name, r is True, r)

def poll(cond):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        if cond():
            return True
        gc.collect()
        time.sleep(0.05)
    return cond()

def settle():
    # lets the Cleaner finish with every unreachable callback, so the live count is stable while a check runs
    last, same_for = -1, 0
    end = time.monotonic() + 10
    while same_for < 3 and time.monotonic() < end:
        gc.collect()
        time.sleep(0.05)
        n = R._live_closures()
        same_for = same_for + 1 if n == last else 0
        last = n

SHAPES = {}
def val(letter, addr):
    if letter not in SHAPES:
        SHAPES[letter] = R.Array(letter)
    return SHAPES[letter].fromaddress(addr, 1)[0]

F32 = lambda v: struct.unpack("f", struct.pack("f", v))[0]
NEW = sys.version_info >= (3, 14)
CALLING = "Exception ignored " + ("while calling" if NEW else "on calling") + " ctypes callback function"
CONVERTING = "Exception ignored " + ("while converting result of" if NEW else "on converting result of") + " ctypes callback function"
CDECL = R.FUNCFLAG_CDECL
libc = alt.get_libc()
test = alt.CDLL(os.environ["T8_TESTLIB"])
apply = test.getfunc("pyjvm_testlib_apply", [T.void_p, T.slonglong], T.slonglong)
on_thread = test.getfunc("pyjvm_testlib_call_on_thread", [T.void_p, T.slonglong], T.slonglong)

seen = []
def hook(args):
    seen.append((args.err_msg, args.object, type(args.exc_value).__name__, str(args.exc_value)))
sys.unraisablehook = hook

# ---- apply: the CallbackPtr object and its code address as the pointer argument ----------------------------------
def plus1(a):
    return val("q", a) + 1
cb = R.CallbackPtr(plus1, ["q"], "q")
check("type", type(cb).__name__ == "CallbackPtr" and type(cb).__module__ == "_pyjvm_rawffi", type(cb))
check("buffer", isinstance(cb.buffer, int) and cb.buffer != 0)
check("apply object", apply(cb, 41) == 42)
check("apply address", apply(cb.buffer, -2**63 + 5) == -2**63 + 6)
bp = cb.byptr()
check("byptr", bp[0] == cb.buffer and len(bp) == 1, bp[0])
live0 = R._live_closures()
check("live closures", live0 >= 1 and R._callback_map_size() >= 1, (live0, R._callback_map_size()))

# ---- qsort: two pointer arguments, an int result ----------------------------------------------------------------
def cmp(a, b):
    x, y = val("i", val("P", a)), val("i", val("P", b))
    return (x > y) - (x < y)
qcb = R.CallbackPtr(cmp, ["P", "P"], "i")
qsort = libc.getfunc("qsort", [T.void_p, T.ulonglong, T.ulonglong, T.void_p], T.void)
arr = R.Array("i")(7, [5, -3, 9, 1, 7, 2**31 - 1, -2**31])
qsort(arr, 7, 4, qcb)
check("qsort", [arr[i] for i in range(7)] == sorted([5, -3, 9, 1, 7, 2**31 - 1, -2**31]), [arr[i] for i in range(7)])
qsort(arr, 7, 4, qcb.buffer)
check("qsort address", [arr[i] for i in range(7)] == sorted([5, -3, 9, 1, 7, 2**31 - 1, -2**31]))

# ---- every scalar argument type -----------------------------------------------------------------------------------
got_args = []
def many(*addrs):
    got_args.append([val(l, a) for l, a in zip("bBhHiIqQfdcP", addrs)])
    return 0
ARGT = [T.sbyte, T.ubyte, T.sshort, T.ushort, T.sint, T.uint, T.slonglong, T.ulonglong, T.float, T.double, T.char, T.void_p]
ARGV = [-128, 255, -32768, 65535, -2**31, 2**32 - 1, -2**63, 2**64 - 1, 0.1, 1e300, b"Z", 2**64 - 1]
mcb = R.CallbackPtr(many, list("bBhHiIqQfdcP"), "i")
mf = alt.FuncPtr.fromaddr(mcb.buffer, "many", ARGT, T.sint)
check("twelve scalar arguments", mf(*ARGV) == 0 and got_args == [ARGV[:8] + [F32(0.1)] + ARGV[9:]], got_args)

# ---- every scalar result type through a libffi call ---------------------------------------------------------------
RES = [("b", T.sbyte, -5, -5), ("B", T.ubyte, 250, 250), ("h", T.sshort, -300, -300), ("H", T.ushort, 65000, 65000),
       ("i", T.sint, -70000, -70000), ("I", T.uint, 2**32 - 1, 2**32 - 1), ("q", T.slonglong, -2**63, -2**63),
       ("Q", T.ulonglong, 2**64 - 1, 2**64 - 1), ("f", T.float, 0.1, F32(0.1)), ("d", T.double, 0.1, 0.1),
       ("c", T.char, b"\xfe", b"\xfe"), ("P", T.void_p, 2**64 - 8, 2**64 - 8), ("i", T.sint, 2**32 + 5, 5),
       ("l", T.slong, -9, -9), ("L", T.ulong, 7, 7), ("u", T.unichar, "\xe9", "\xe9")]
bad = []
for letter, t, value, want in RES:
    c = R.CallbackPtr(lambda value=value: value, [], letter)
    g = alt.FuncPtr.fromaddr(c.buffer, "r" + letter, [], t)()
    if type(g) is not type(want) or g != want:
        bad.append((letter, g, want))
check("scalar results", not bad, bad)
vcb = R.CallbackPtr(lambda: 123, [], None)
check("void result", alt.FuncPtr.fromaddr(vcb.buffer, "v", [], T.void)() is None)

# ---- long double: x87 80-bit on Linux (X87 store and load), double on Windows -------------------------------------
LD = [1.5, -2.25, 1.7976931348623157e308, 5e-324, 0.1]
ld_seen = []
def ldcb(a, b):
    x = val("g", a)
    ld_seen.append(x)
    return x * val("i", b)
gcb = R.CallbackPtr(ldcb, ["g", "i"], "g")
gf = alt.FuncPtr.fromaddr(gcb.buffer, "ld", [T.longdouble, T.sint], T.longdouble)
got = [gf(v, 1) for v in LD]
check("long double argument and result", got == LD and ld_seen == LD, (got, ld_seen))
check("long double result arithmetic", gf(1.5, -4) == -6.0)
gret = R.Array("g")(2, [7.0, 7.0])
R._invoke_upcall(R.CallbackPtr(lambda: -0.5, [], "g"), gret.buffer, R.Array("P")(1).buffer)
check("long double slot", gret[0] == -0.5 and gret[1] == 7.0, (gret[0], gret[1]))

# ---- the ffi_arg widening, read through _invoke_upcall ------------------------------------------------------------
FILL = 0xAAAAAAAAAAAAAAAA
def slot(letter, value, size=8):
    c = R.CallbackPtr(lambda: value, [], letter)
    ret = R.Array("Q")(2, [FILL, FILL])
    args = R.Array("P")(1)
    R._invoke_upcall(c, ret.buffer, args.buffer)
    return ret[0], ret[1]
WIDE = [("b", -5, 2**64 - 5), ("b", 127, 127), ("B", 250, 250), ("B", -1, 255), ("h", -300, 2**64 - 300),
        ("H", 65000, 65000), ("i", -7, 2**64 - 7), ("i", 2**31 - 1, 2**31 - 1), ("I", 2**32 - 1, 2**32 - 1),
        ("I", -1, 2**32 - 1), ("c", b"\xff", 255), ("?", 5, 1), ("?", 0, 0), ("v", True, 2**64 - 1),
        ("u", "A", 65), ("q", -1, 2**64 - 1), ("P", 2**63, 2**63)]
WIDE += [("l", -2, 2**64 - 2), ("L", 2**32 - 1, 2**32 - 1)] if WINDOWS else [("l", -2, 2**64 - 2), ("L", 2**64 - 1, 2**64 - 1)]
bad = []
for letter, value, want in WIDE:
    w, after = slot(letter, value)
    if w != want or after != FILL:
        bad.append((letter, value, hex(w), hex(after)))
check("ffi_arg widening", not bad, bad)
w, _ = slot("f", 1.5)
check("float result is 4 bytes", w & 0xFFFFFFFF == struct.unpack("I", struct.pack("f", 1.5))[0]
      and w >> 32 == 0xAAAAAAAA, hex(w))
w, _ = slot("d", -0.5)
check("double result", w == struct.unpack("Q", struct.pack("d", -0.5))[0], hex(w))
vret = R.Array("Q")(1, [FILL])
R._invoke_upcall(vcb, vret.buffer, R.Array("P")(1).buffer)
check("void result leaves the slot", vret[0] == FILL)

# ---- exceptions: reported, the slot zeroed --------------------------------------------------------------------------
def boom(a):
    raise KeyError("boom")
bcb = R.CallbackPtr(boom, ["q"], "q")
del seen[:]
r = apply(bcb, 5)
check("raising callback result", r == 0, r)
check("raising callback report", seen == [(CALLING + " " + repr(boom), None, "KeyError", "'boom'")], seen)
ret = R.Array("Q")(1, [FILL])
del seen[:]
qarg = R.Array("q")(1, [3])
argv = R.Array("P")(1, [qarg.buffer])
R._invoke_upcall(bcb, ret.buffer, argv.buffer)
check("raising callback zeroes the slot", ret[0] == 0 and len(seen) == 1, (hex(ret[0]), seen))

class Named:
    def __repr__(self):
        return "<the named report>"
rep = Named()
rcb = R.CallbackPtr(boom, ["q"], "q", CDECL, rep)
del seen[:]
apply(rcb, 1)
check("report object", seen == [(CALLING + " <the named report>", None, "KeyError", "'boom'")], seen)

class BadRepr:
    def __repr__(self):
        raise ValueError("no repr")
brcb = R.CallbackPtr(boom, ["q"], "q", CDECL, BadRepr())
del seen[:]
check("report repr fails", apply(brcb, 1) == 0 and len(seen) == 1 and seen[0][2] == "KeyError", seen)

def wrong(a):
    return "not a number"
wcb = R.CallbackPtr(wrong, ["q"], "q")
del seen[:]
r = apply(wcb, 1)
check("wrong result type", r == 0 and len(seen) == 1 and seen[0][0] == CONVERTING + " " + repr(wrong)
      and seen[0][1] is None and seen[0][2] == "TypeError", seen)
w, _ = slot("i", "nope")
check("wrong result zeroes the slot", w == 0, hex(w))

def deep(n):
    return deep(n + 1)
dcb = R.CallbackPtr(lambda a: deep(0), ["q"], "q")
del seen[:]
r = apply(dcb, 1)
check("recursion reported", r == 0 and len(seen) == 1 and seen[0][2] == "RecursionError", seen)
check("still works after recursion", apply(cb, 1) == 2)

def exits(a):
    raise SystemExit(3)
del seen[:]
check("SystemExit reported, not raised", apply(R.CallbackPtr(exits, ["q"], "q"), 1) == 0 and len(seen) == 1
      and seen[0][2] == "SystemExit", seen)

# ---- structures (aligned only, plan 1.10 C1) ----------------------------------------------------------------------
div_t = R.Structure([("quot", "i"), ("rem", "i")])
Dd = R.Structure([("x", "d"), ("y", "d")])
Big = R.Structure([("a", "q"), ("b", "q"), ("c", "q")])
def sarg(s):
    return s.quot * 100 + s.rem
scb = R.CallbackPtr(sarg, [(div_t, 1)], "i")
d = div_t()
d.quot, d.rem = -3, 7
check("structure argument", alt.FuncPtr.fromaddr(scb.buffer, "s", [div_t.get_ffi_type()], T.sint)(d) == -293)
ddcb = R.CallbackPtr(lambda s: s.x * 10 + s.y, [(Dd, 1)], "d")
e = Dd()
e.x, e.y = 1.5, 0.25
check("16-byte structure argument", alt.FuncPtr.fromaddr(ddcb.buffer, "dd", [Dd.get_ffi_type()], T.double)(e) == 15.25)
# a structure argument is a copy (CPython memcpys it): it stays valid after the callback returns and the slot is reused
saved = []
def keepit(s):
    saved.append(s)
    return 0
kcb = R.CallbackPtr(keepit, [(Big, 1)], "i")
kf = alt.FuncPtr.fromaddr(kcb.buffer, "keep", [Big.get_ffi_type()], T.sint)
for n in range(3):
    b = Big()
    b.a, b.b, b.c = n, -n, 2**40 + n
    kf(b)
    b.a = b.b = b.c = 99          # the caller's copy changes; the saved one must not
junk = [R.Array("q")(64) for _ in range(20)]
for n in range(50):
    apply(cb, n)
check("structure argument kept after return", [(s.a, s.b, s.c) for s in saved] == [(n, -n, 2**40 + n) for n in range(3)]
      and len({s.buffer for s in saved}) == 3, [(s.a, s.b, s.c) for s in saved])
check("structure argument is owned", type(saved[0]).__name__ == "StructureInstanceAutoFree", type(saved[0]).__name__)
del junk
def mkbig():
    b = Big()
    b.a, b.b, b.c = 1, -2, 2**62
    return b
bigcb = R.CallbackPtr(mkbig, [], Big)
r = alt.FuncPtr.fromaddr(bigcb.buffer, "big", [], Big.get_ffi_type())()
check("structure result", (r.a, r.b, r.c) == (1, -2, 2**62), (r.a, r.b, r.c))
def mkdiv(a, b):
    s = div_t()
    s.quot, s.rem = val("i", a), val("i", b)
    return s
dvcb = R.CallbackPtr(mkdiv, ["i", "i"], div_t)
r = alt.FuncPtr.fromaddr(dvcb.buffer, "div", [T.sint, T.sint], div_t.get_ffi_type())(-4, 9)
check("8-byte structure result", (r.quot, r.rem) == (-4, 9))
wbig = R.CallbackPtr(lambda: div_t(), [], Big)
del seen[:]
r = alt.FuncPtr.fromaddr(wbig.buffer, "wbig", [], Big.get_ffi_type())()
check("wrong structure result", (r.a, r.b, r.c) == (0, 0, 0) and len(seen) == 1 and seen[0][0].startswith(CONVERTING)
      and seen[0][3] == "expected a structure of size 24 and alignment 8, got instead size 8 and alignment 4", seen)

# ---- a foreign OS thread, re-entrancy, many calls -----------------------------------------------------------------
check("call on a foreign thread", on_thread(cb, 99) == 100)
del seen[:]
check("raising on a foreign thread", on_thread(bcb, 1) == 0 and len(seen) == 1 and seen[0][2] == "KeyError", seen)
names = []
tcb = R.CallbackPtr(lambda a: names.append(threading.current_thread() is not threading.main_thread()) or 0, ["q"], "q")
on_thread(tcb, 0)
check("foreign thread is not the main thread", names == [True], names)
inner = R.CallbackPtr(lambda a: val("q", a) * 3, ["q"], "q")
outer = R.CallbackPtr(lambda a: apply(inner, val("q", a) + 1) * 2, ["q"], "q")
check("re-entrant", apply(outer, 4) == 30)
check("re-entrant on a foreign thread", on_thread(outer, 1) == 12)
total = 0
t0 = time.monotonic()
for i in range(100000):
    total += apply(cb, i)
check("100,000 calls", total == sum(range(100000)) + 100000, total)
print("time 100k", round(time.monotonic() - t0, 2), file=sys.stderr)

# ---- errno and last error through the closure flags (plan 1.10 C2) ------------------------------------------------
USE_ERRNO = CDECL | R.FUNCFLAG_USE_ERRNO
apply_e = test.getfunc("pyjvm_testlib_apply", [T.void_p, T.slonglong], T.slonglong, flags=USE_ERRNO)
inside = []
def errcb(a):
    inside.append(R.get_errno())
    R.set_errno(77)
    return 0
ecb = R.CallbackPtr(errcb, ["q"], "q", USE_ERRNO)
R.set_errno(5)
apply_e(ecb, 0)
check("errno into and out of a callback", inside == [5] and R.get_errno() == 77, (inside, R.get_errno()))
# Without the flag on the callback nothing is swapped around it: the private value it sets is the one the outer call
# swapped out (CPython swaps, it does not copy), and the outer call swaps the real errno (still 5) back in.
necb = R.CallbackPtr(errcb, ["q"], "q")
R.set_errno(5)
apply_e(necb, 0)
check("no errno flag on the callback", R.get_errno() == 5, R.get_errno())
del inside[:]
R.set_errno(6)
apply_e(ecb, 0)
check("errno flag again", inside == [6] and R.get_errno() == 77, (inside, R.get_errno()))
R.set_errno(0)
if WINDOWS:
    USE_LE = CDECL | R.FUNCFLAG_USE_LASTERROR
    apply_le = test.getfunc("pyjvm_testlib_apply", [T.void_p, T.slonglong], T.slonglong, flags=USE_LE)
    def lecb(a):
        inside.append(R.get_last_error())
        R.set_last_error(4242)
        return 0
    del inside[:]
    R.set_last_error(17)
    apply_le(R.CallbackPtr(lecb, ["q"], "q", USE_LE), 0)
    check("last error into and out of a callback", inside == [17] and R.get_last_error() == 4242, (inside, R.get_last_error()))
    del inside[:]
    R.set_last_error(17)
    apply_le(R.CallbackPtr(lecb, ["q"], "q"), 0)
    check("no last error flag on the callback", R.get_last_error() == 17, R.get_last_error())
    R.set_last_error(0)

# ---- free -------------------------------------------------------------------------------------------------------------
settle()
n_live, n_map = R._live_closures(), R._callback_map_size()
fcb = R.CallbackPtr(plus1, ["q"], "q")
check("one more closure", R._live_closures() == n_live + 1 and R._callback_map_size() == n_map + 1)
fbp = fcb.byptr()
fcb.free()
check("free", fcb.buffer == 0 and R._live_closures() == n_live and R._callback_map_size() == n_map,
      (fcb.buffer, R._live_closures(), n_live, R._callback_map_size(), n_map))
fcb.free()
check("double free", R._live_closures() == n_live)
err("byptr after free", lambda: fcb.byptr(), RuntimeError, "_pyjvm_rawffi: use of a freed callback")
err("pointer argument after free", lambda: apply(fcb, 1), RuntimeError, "_pyjvm_rawffi: use of a freed callback")
ret = R.Array("Q")(1, [FILL])
del seen[:]
R._invoke_upcall(fcb, ret.buffer, R.Array("P")(1).buffer)
check("a late call zeroes the slot, no report", ret[0] == 0 and seen == [], (hex(ret[0]), seen))
check("byptr made before free still holds the address", fbp[0] != 0)
del fbp

# ---- argument errors ----------------------------------------------------------------------------------------------
err("unknown argument letter", lambda: R.CallbackPtr(plus1, ["w"], "q"), ValueError, "Unknown type letter w")
err("unknown result letter", lambda: R.CallbackPtr(plus1, [], "w"), ValueError, "Unknown type letter w")
err("bad argument shape", lambda: R.CallbackPtr(plus1, [5], "q"), TypeError,
    "expected a type letter or a (Structure, 1) tuple, got int")
err("too many arguments", lambda: R.CallbackPtr(plus1, ["i"] * 1025, "q"), TypeError, "too many arguments (1025), maximum is 1024")
err("no arguments", lambda: R.CallbackPtr(), TypeError)
err("no CallbackPtr subclassing", lambda: type("X", (R.CallbackPtr,), {}), TypeError)
check("keyword arguments", R.CallbackPtr(callable=plus1, argshapes=["q"], resshape="q", flags=CDECL, report=None).buffer != 0)

# ---- lifetime: a callable that refers to its own callback is collected -------------------------------------------
settle()
base = R._live_closures()
class Holder:
    def __init__(self):
        self.cb = R.CallbackPtr(self.f, ["q"], "q")
    def f(self, a):
        return val("q", a)
hs = []   # a loop, not a list comprehension: pyJVM keeps a module-level comprehension's list in a frame slot
for _ in range(50):
    hs.append(Holder())
check("holders work", apply(hs[7].cb, 8) == 8)
del hs
check("self-referencing callbacks collected", poll(lambda: R._live_closures() <= base), (base, R._live_closures()))
sys.unraisablehook = sys.__unraisablehook__
print("DONE")
'''

T8_THREADS = r'''
import gc, os, threading, time
import _pyjvm_rawffi as R
from _pyjvm_rawffi import alt
T = alt.types
test = alt.CDLL(os.environ["T8_TESTLIB"])
apply = test.getfunc("pyjvm_testlib_apply", [T.void_p, T.slonglong], T.slonglong)
on_thread = test.getfunc("pyjvm_testlib_call_on_thread", [T.void_p, T.slonglong], T.slonglong)
Q = R.Array("q")
N = 20000
results = [None] * 8
errors = []
stop = []
def work(k):
    try:
        cb = R.CallbackPtr(lambda a: Q.fromaddress(a, 1)[0] + k, ["q"], "q")
        total = 0
        for i in range(N):
            total += apply(cb, i)
            if i % 1000 == 0:
                total += on_thread(cb, i)
                tmp = R.CallbackPtr(lambda a: 1, ["q"], "q")
                total += apply(tmp, 0)
                tmp.free()
        results[k] = total
    except BaseException as e:
        errors.append(repr(e))
def collector():
    while not stop:
        gc.collect()
        time.sleep(0.01)
gcth = threading.Thread(target=collector)
gcth.start()
threads = [threading.Thread(target=work, args=(k,)) for k in range(8)]
t0 = time.monotonic()
for t in threads:
    t.start()
for t in threads:
    t.join()
stop.append(1)
gcth.join()
want = []
for k in range(8):
    extra = 0
    for i in range(0, N, 1000):
        extra += i + k + 1
    want.append(sum(range(N)) + N * k + extra)
ok = results == want and not errors
print(("OK" if ok else "FAIL") + " 8 threads x %d callback calls" % N + ("" if ok else ": " + repr((results, want, errors))),
      round(time.monotonic() - t0, 1))
print("DONE")
'''

T8_CYCLES = r'''
import gc, os, time
import _pyjvm_rawffi as R
from _pyjvm_rawffi import alt
T = alt.types
test = alt.CDLL(os.environ["T8_TESTLIB"])
apply = test.getfunc("pyjvm_testlib_apply", [T.void_p, T.slonglong], T.slonglong)
Q = R.Array("q")
def f(a):
    return Q.fromaddress(a, 1)[0] * 2
def poll(cond):
    end = time.monotonic() + 20
    while time.monotonic() < end:
        if cond():
            return True
        gc.collect()
        time.sleep(0.05)
    return cond()
def state():
    return R._live_closures(), R._callback_map_size(), R._live_blocks()
gc.collect()
base = state()
calls_ok = True
t0 = time.monotonic()
for i in range(10000):
    c = R.CallbackPtr(f, ["q"], "q")
    if i % 500 == 0:
        calls_ok = calls_ok and apply(c, i) == 2 * i
    c.free()
del c
after = state()
print(("OK" if after == base and calls_ok else "FAIL") + " 10,000 create and free cycles" +
      ("" if after == base and calls_ok else ": " + repr((base, after, calls_ok))), round(time.monotonic() - t0, 1))
keep = []   # a loop, not a list comprehension: pyJVM keeps a module-level comprehension's list in a frame slot
for _ in range(1000):
    keep.append(R.CallbackPtr(f, ["q"], "q"))
grown = R._live_closures()
check_sum = 0
for i in range(0, 1000, 100):
    check_sum += apply(keep[i], i)
del keep
back = poll(lambda: R._live_closures() <= base[0] and R._callback_map_size() <= base[1])
ok = grown == base[0] + 1000 and check_sum == 2 * sum(range(0, 1000, 100)) and back
print(("OK" if ok else "FAIL") + " 1000 dropped callbacks freed by the Cleaner" +
      ("" if ok else ": " + repr((base, grown, check_sum, state()))))
print("DONE")
'''


@pytest.fixture(scope="module")
def kit8(kit, tmp_path_factory):
    """The T8 programs, compiled once, with the runtime of the ticket 4 kit; and the test library's path."""
    trees, selfhosted = kit
    testlib = _t7_testlib(tmp_path_factory)
    with tempfile.TemporaryDirectory(prefix="pyjvm-ctypes-t8-") as td:
        root = Path(td)
        out = {}
        for prog, text in (("t8", f"WINDOWS = {WINDOWS!r}\n" + T8_BODY), ("t8threads", T8_THREADS), ("t8cycles", T8_CYCLES)):
            src = root / f"{prog}.py"
            src.write_text(text, encoding="utf-8")
            out[prog] = root / "out" / prog
            compile_file(src, out[prog], "ConformanceMain")
            shutil.copytree(trees["main"] / "pyjvm315", out[prog] / "pyjvm315", dirs_exist_ok=True)
        yield (out, selfhosted), {"T8_TESTLIB": str(testlib)}


def test_t8_callbacks(kit8, tmp_path):
    """Every T8 check on the 3.15 lane, with the class-load log."""
    k, env = kit8
    r = _run(k, "t8", tmp_path, env, java_opts=("-Xlog:class+load:file=classload.log",))
    assert len(_t5_check(r)) > 50
    log = (tmp_path / "classload.log").read_text(encoding="utf-8", errors="replace")
    assert "pyjvm315.runtime.CtypesCallback " in log
    if WINDOWS:
        assert "pyjvm315.runtime.PosixNative " not in log and "pyjvm315.runtime.PosixCtypes" not in log
    else:
        assert "pyjvm315.runtime.Windows" not in log


@pytest.mark.parametrize("lane", ["3.13", "3.14"])
def test_t8_lanes(kit8, tmp_path, lane):
    """The unraisable texts of callbacks.c differ between 3.13 and 3.14+."""
    exe = _lane_python(lane)
    if exe is None:
        pytest.skip(f"no Python {lane} interpreter found for the lane")
    k, env = kit8
    _t5_check(_run(k, "t8", tmp_path, env, python_exe=exe))


def test_t8_threads(kit8, tmp_path):
    """8 Python threads with their own callbacks, calls from foreign OS threads, a gc thread (threads only)."""
    k, env = kit8
    _t5_check(_run(k, "t8threads", tmp_path, env))


def test_t8_cycles(kit8, tmp_path):
    """10,000 create-and-free cycles leave nothing behind; 1000 dropped callbacks are freed by the Cleaner."""
    k, env = kit8
    _t5_check(_run(k, "t8cycles", tmp_path, env))
