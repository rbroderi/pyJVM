# SPDX-License-Identifier: GPL-3.0-or-later
"""The primitive module ``_pyjvm_rawffi`` (N6 ctypes plan 1.4, 1.5, 1.9; ticket 4; pyJVM only).

Loading the helper (the trace line; a missing helper is the 1.4 ImportError with ``name == '_ctypes'``, retried on the
next import), the type-code table, store and load of every code against values computed here with ``struct`` (and an
independent x87 encoder for Linux ``g``), raw arrays (bounds, slices, ``fromaddress``, ``byptr``, ``free``, the
Cleaner), the ``py_object`` table, the string helpers, ``memoryview`` over raw memory (``newmemoryview``,
``raw_address``, ``readinto``; a ``bytearray`` view stays writable), ``write_unraisable``, and which classes load.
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
nm = R.newmemoryview(mv, 1, "B", ())
m2 = memoryview(nm)
m2[1] = 9
check("memoryview writable", not mv.readonly and not m2.readonly and m[0] == 7 and m[1] == 9)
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
    assert "pyjvm315.runtime.Ctypes" not in log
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
