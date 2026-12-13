# SPDX-License-Identifier: GPL-3.0-or-later
"""R1-02 (Q2 E2): the extension descriptor, the signature strings, the converter table and the array calls.

Java side (``ExtJson``, ``ExtDescriptor``, ``ExtSignature``, ``ExtConvert``, ``NativeFunction.ofArray``) is driven through
``tests/native/ExtConvertProbe.java``, compiled against the built runtime; the Python side is
``pyjvm315/ext/descriptor.py``. What is compared:

* conversions: for every row of D7, the text the probe prints equals the text listed here (typed by hand from the table);
* binding: a function made with ``ofArray`` called in many wrong and right ways prints exactly what a plain ``def`` of the
  same shape prints on this lane's CPython (the oracle is generated, never typed);
* descriptors and signature strings: Java and Python refuse the same documents with the same ``<path>: <what>`` and the
  same offset, and accept and read the same ones;
* ``ExtDescriptor.find`` (D2): class path first, then ``PYJVM_EXT_PATH``;
* when ``jsonschema`` can be imported, the schema file agrees with ``validate``.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import pytest

from pyjvm315.classfile import DEFAULT_TARGET
from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.ext import descriptor
from pyjvm315.hostver import reference_stdlib, reference_version

ROOT = Path(__file__).resolve().parent.parent
PROBE_SOURCE = ROOT / "tests" / "native" / "ExtConvertProbe.java"
SCHEMA = ROOT / "pyjvm315" / "ext" / "schema" / "descriptor-0.schema.json"
JAVA_FLAGS = ["--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8"]


class Kit:
    def __init__(self, base: Path, runtime: Path, probe: Path):
        self.base, self.runtime, self.probe = base, runtime, probe
        self.lane = sys.executable
        self.stdlib = os.environ.get("PYJVM_STDLIB") or reference_stdlib(self.lane)
        self.count = 0

    def env(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        env = {**os.environ, "PYJVM_STDLIB": self.stdlib, "PYJVM_LANG_VERSION": "%d.%d" % reference_version(self.lane),
               "XDG_CACHE_HOME": str(self.base / "user-cache"), "PYJVM_NATIVE_CACHE": str(self.base / "native-cache"),
               "PYTHONIOENCODING": "utf-8"}
        for key in ("JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "PYJVM_EXT_PATH", "PYJVM_NATIVE_TRACE", "PYJVM_HOME", "PYJVM_PYTHON"):
            env.pop(key, None)
        env.update(extra or {})
        return env

    def java(self, args: list[str], *, extra_class_path: list[Path] = (), env: dict[str, str] | None = None,
             program: Path | None = None) -> subprocess.CompletedProcess[str]:
        parts = ([program] if program else []) + [self.probe, self.runtime] + list(extra_class_path)
        proc = subprocess.run(["java", *JAVA_FLAGS, "-cp", os.pathsep.join(map(str, parts)), "pyjvm315.runtime.ExtConvertProbe", *args],
                              capture_output=True, encoding="utf-8", errors="replace", cwd=self.base, env=self.env(env), timeout=600)
        return proc

    def run_python_program(self, source: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        """Compile ``source`` (it may ``import extprobe``) and run it with the probe's ``py`` mode."""
        self.count += 1
        out = self.base / f"prog{self.count}"
        src = out.with_suffix(".py")
        src.write_text(source, encoding="utf-8")
        out.mkdir()
        compile_file(src, out, "ConformanceMain", target=DEFAULT_TARGET, ext_modules={"extprobe": "probe"})
        shutil.copytree(self.runtime / "pyjvm315", out / "pyjvm315")
        return self.java(["py"], program=out, env=env)


@pytest.fixture(scope="module")
def kit():
    with tempfile.TemporaryDirectory(prefix="pyjvm-extdesc-test-") as td:
        base = Path(td)
        runtime = base / "runtime"
        build_runtime(runtime)
        probe = base / "probe"
        subprocess.run(["javac", "--release", "25", "-nowarn", "-cp", str(runtime), "-d", str(probe), str(PROBE_SOURCE)],
                       check=True, timeout=600)
        yield Kit(base, runtime, probe)


# ---- conversions (D7) ---------------------------------------------------------------------------------------------------

CONVERSION_DRIVER = '''
import extprobe

class Idx:
    def __init__(self, v): self.v = v
    def __index__(self): return self.v
class RaisingIdx:
    def __index__(self): raise ValueError("boom")
class SubErr(ValueError): pass
class RaisingSub:
    def __index__(self): raise SubErr("sub")
class RaisingKey:
    def __index__(self): raise KeyError("k")
class OnlyInt:
    def __int__(self): return 5
class OnlyFloat:
    def __float__(self): return 2.5
class IdxOnly:
    def __index__(self): return 4
class MyInt(int): pass
class MyStr(str): pass
class MyFloat(float): pass

def show(label, type_, value, fname="f", pname="p"):
    try:
        r = extprobe.conv(type_, value, fname, pname)
    except BaseException as e:
        r = type(e).__name__ + ": " + str(e)
        if e.__cause__ is not None:
            r += " | cause " + type(e.__cause__).__name__
    print(label + ": " + r)

def show_utf8(label, raw):
    try:
        r = repr(extprobe.fromutf8(raw))
    except BaseException as e:
        r = type(e).__name__ + ": " + str(e)
    print(label + ": " + r)

for name, bits, signed in [("i8", 8, True), ("i16", 16, True), ("i32", 32, True), ("i64", 64, True), ("isize", 64, True),
                           ("u8", 8, False), ("u16", 16, False), ("u32", 32, False), ("u64", 64, False), ("usize", 64, False)]:
    lo = -(1 << (bits - 1)) if signed else 0
    hi = (1 << (bits - 1)) - 1 if signed else (1 << bits) - 1
    show(name + ".min", name, lo)
    show(name + ".max", name, hi)
    show(name + ".min-1", name, lo - 1)
    show(name + ".max+1", name, hi + 1)
    show(name + ".-1", name, -1)

show("i64.true", "i64", True)
show("i64.index", "i64", Idx(7))
show("i64.index_big", "i64", Idx(2 ** 70))
show("i64.index_raises", "i64", RaisingIdx())
show("i64.float", "i64", 1.0)
show("i64.int_only", "i64", OnlyInt())
show("i64.none", "i64", None)
show("i64.str", "i64", "5")
show("i64.subclass", "i64", MyInt(5))
show("i64.2**70", "i64", 2 ** 70)
show("u8.true", "u8", True)
show("u32.index", "u32", Idx(5))
show("u64.2**63", "u64", 2 ** 63)
show("u64.index", "u64", Idx(2 ** 64 - 1))
show("u64.-2**70", "u64", -2 ** 70)

show("f64.float", "f64", 1.5)
show("f64.int", "f64", 3)
show("f64.true", "f64", True)
show("f64.neg0", "f64", -0.0)
show("f64.2**70", "f64", 2 ** 70)
show("f64.10**400", "f64", 10 ** 400)
show("f64.-10**400", "f64", -10 ** 400)
show("f64.2**1024-1", "f64", 2 ** 1024 - 1)
show("f64.float_obj", "f64", OnlyFloat())
show("f64.index_obj", "f64", IdxOnly())
show("f64.str", "f64", "1.5")
show("f64.none", "f64", None)
show("f64.nan", "f64", float("nan"))
show("f64.inf", "f64", float("inf"))
show("f64.subclass", "f64", MyFloat(1.25))
show("f32.1e40", "f32", 1e40)
show("f32.0.1", "f32", 0.1)
show("f32.int", "f32", 16777217)
show("f32.10**400", "f32", 10 ** 400)

show("bool.true", "bool", True)
show("bool.false", "bool", False)
show("bool.one", "bool", 1)
show("bool.none", "bool", None)
show("bool.str", "bool", "True")

show("str.ascii", "str", "abc")
show("str.empty", "str", "")
show("str.accent", "str", "h\\u00e9llo")
show("str.astral", "str", "\\U0001F600")
show("str.lone_surrogate", "str", "\\ud800")
show("str.subclass", "str", MyStr("ab"))
show("str.int", "str", 5)
show("str.bytes", "str", b"x")
show("str.none", "str", None)

show("bytes.bytes", "bytes", b"ab")
show("bytes.bytearray", "bytes", bytearray(b"\\xff"))
show("bytes.memoryview", "bytes", memoryview(b"xy"))
show("bytes.empty", "bytes", b"")
show("bytes.str", "bytes", "x")
show("bytes.int", "bytes", 5)
show("bytes.none", "bytes", None)

show("vec<i64>.list", "vec<i64>", [1, 2, 3])
show("vec<i64>.tuple", "vec<i64>", (4, 5))
show("vec<i64>.range", "vec<i64>", range(3))
show("vec<i64>.generator", "vec<i64>", (i * 2 for i in range(3)))
show("vec<i64>.empty", "vec<i64>", [])
show("vec<i64>.empty_generator", "vec<i64>", (i for i in []))
show("vec<i64>.str", "vec<i64>", "abc")
show("vec<i64>.bytes", "vec<i64>", b"ab")
show("vec<i64>.bytearray", "vec<i64>", bytearray(b"ab"))
show("vec<i64>.str_subclass", "vec<i64>", MyStr("ab"))
show("vec<i64>.int", "vec<i64>", 5)
show("vec<i64>.none", "vec<i64>", None)
show("vec<i64>.bad_item_3", "vec<i64>", [1, 2, 3, "x", 5])
show("vec<i64>.big_item_3", "vec<i64>", [1, 2, 3, 2 ** 70])
show("vec<i64>.float_item", "vec<i64>", [1.5])
show("vec<i64>.item_raises", "vec<i64>", [1, RaisingIdx()])
show("vec<i64>.item_subclass", "vec<i64>", [1, RaisingSub()])
show("vec<i64>.item_keyerror", "vec<i64>", [1, RaisingKey()])
show("vec<i64>.bool_items", "vec<i64>", [True, False])
show("vec<i8>.ok", "vec<i8>", [127, -128])
show("vec<i8>.big_item_3", "vec<i8>", [0, 0, 0, 128])
show("vec<u16>.ok", "vec<u16>", [0, 65535])
show("vec<u32>.negative_item_1", "vec<u32>", [1, -1])
show("vec<u64>.ok", "vec<u64>", [0, 2 ** 64 - 1])
show("vec<f64>.mixed", "vec<f64>", [1, 2.5, True])
show("vec<f64>.bad_item_1", "vec<f64>", [1.0, "x"])
show("vec<f32>.ok", "vec<f32>", [0.1])

show("opt<i64>.none", "opt<i64>", None)
show("opt<i64>.five", "opt<i64>", 5)
show("opt<i64>.str", "opt<i64>", "x")
show("opt<f64>.int", "opt<f64>", 2)
show("opt<bool>.none", "opt<bool>", None)
show("opt<bool>.int", "opt<bool>", 0)
show("opt<str>.none", "opt<str>", None)
show("opt<str>.x", "opt<str>", "x")
show("opt<bytes>.none", "opt<bytes>", None)
show("opt<vec<i64>>.none", "opt<vec<i64>>", None)
show("opt<vec<i64>>.list", "opt<vec<i64>>", [1])
show("opt<vec<i64>>.str", "opt<vec<i64>>", "x")

show_utf8("result.utf8_ok", b"ok")
show_utf8("result.utf8_astral", b"\\xf0\\x9f\\x98\\x80")
show_utf8("result.utf8_invalid", b"\\xff")
show_utf8("result.utf8_surrogate", b"\\xed\\xa0\\x80")
show_utf8("result.utf8_overlong", b"\\xc0\\x80")
show_utf8("result.utf8_truncated", b"\\xe2\\x82")
'''

I = "OverflowError: Python int too large to convert to "
NEG = "OverflowError: can't convert negative int to unsigned"
NOT_INT = "TypeError: '%s' object cannot be interpreted as an integer"
NO_REAL = "TypeError: must be real number, not %s"

EXPECTED_CONVERSIONS = {
    # integers: Java form (the width's signed type holding the bit pattern) and the Python object it comes back as
    "i8.min": "Byte -128 -> -128", "i8.max": "Byte 127 -> 127", "i8.min-1": I + "i8", "i8.max+1": I + "i8", "i8.-1": "Byte -1 -> -1",
    "i16.min": "Short -32768 -> -32768", "i16.max": "Short 32767 -> 32767", "i16.min-1": I + "i16", "i16.max+1": I + "i16",
    "i16.-1": "Short -1 -> -1",
    "i32.min": "Integer -2147483648 -> -2147483648", "i32.max": "Integer 2147483647 -> 2147483647", "i32.min-1": I + "i32",
    "i32.max+1": I + "i32", "i32.-1": "Integer -1 -> -1",
    "i64.min": "Long -9223372036854775808 -> -9223372036854775808", "i64.max": "Long 9223372036854775807 -> 9223372036854775807",
    "i64.min-1": I + "i64", "i64.max+1": I + "i64", "i64.-1": "Long -1 -> -1",
    "isize.min": "Long -9223372036854775808 -> -9223372036854775808", "isize.max": "Long 9223372036854775807 -> 9223372036854775807",
    "isize.min-1": I + "isize", "isize.max+1": I + "isize", "isize.-1": "Long -1 -> -1",
    "u8.min": "Byte 0 -> 0", "u8.max": "Byte -1 -> 255", "u8.min-1": NEG, "u8.max+1": I + "u8", "u8.-1": NEG,
    "u16.min": "Short 0 -> 0", "u16.max": "Short -1 -> 65535", "u16.min-1": NEG, "u16.max+1": I + "u16", "u16.-1": NEG,
    "u32.min": "Integer 0 -> 0", "u32.max": "Integer -1 -> 4294967295", "u32.min-1": NEG, "u32.max+1": I + "u32", "u32.-1": NEG,
    "u64.min": "Long 0 -> 0", "u64.max": "Long -1 -> 18446744073709551615", "u64.min-1": NEG, "u64.max+1": I + "u64", "u64.-1": NEG,
    "usize.min": "Long 0 -> 0", "usize.max": "Long -1 -> 18446744073709551615", "usize.min-1": NEG, "usize.max+1": I + "usize",
    "usize.-1": NEG,
    "i64.true": "Long 1 -> 1",
    "i64.index": "Long 7 -> 7",
    "i64.index_big": I + "i64",
    "i64.index_raises": "ValueError: boom",
    "i64.float": NOT_INT % "float",
    "i64.int_only": NOT_INT % "OnlyInt",
    "i64.none": NOT_INT % "NoneType",
    "i64.str": NOT_INT % "str",
    "i64.subclass": "Long 5 -> 5",
    "i64.2**70": I + "i64",
    "u8.true": "Byte 1 -> 1",
    "u32.index": "Integer 5 -> 5",
    "u64.2**63": "Long -9223372036854775808 -> 9223372036854775808",
    "u64.index": "Long -1 -> 18446744073709551615",
    "u64.-2**70": NEG,
    # floats
    "f64.float": "Double 1.5 -> 1.5",
    "f64.int": "Double 3.0 -> 3.0",
    "f64.true": "Double 1.0 -> 1.0",
    "f64.neg0": "Double -0.0 -> -0.0",
    "f64.2**70": "Double 1.1805916207174113E21 -> 1.1805916207174113e+21",
    "f64.10**400": "OverflowError: int too large to convert to float",
    "f64.-10**400": "OverflowError: int too large to convert to float",
    "f64.2**1024-1": "OverflowError: int too large to convert to float",
    "f64.float_obj": "Double 2.5 -> 2.5",
    "f64.index_obj": "Double 4.0 -> 4.0",
    "f64.str": NO_REAL % "str",
    "f64.none": NO_REAL % "NoneType",
    "f64.nan": "Double NaN -> nan",
    "f64.inf": "Double Infinity -> inf",
    "f64.subclass": "Double 1.25 -> 1.25",
    "f32.1e40": "Float Infinity -> inf",
    "f32.0.1": "Float 0.1 -> 0.10000000149011612",
    "f32.int": "Float 1.6777216E7 -> 16777216.0",
    "f32.10**400": "OverflowError: int too large to convert to float",
    # bool
    "bool.true": "Boolean true -> True",
    "bool.false": "Boolean false -> False",
    "bool.one": "TypeError: f() argument 'p' must be bool, not int",
    "bool.none": "TypeError: f() argument 'p' must be bool, not NoneType",
    "bool.str": "TypeError: f() argument 'p' must be bool, not str",
    # str (UTF-8 bytes as Java signed bytes)
    "str.ascii": "[97, 98, 99] -> 'abc'",
    "str.empty": "[] -> ''",
    "str.accent": "[104, -61, -87, 108, 108, 111] -> 'h\u00e9llo'",
    "str.astral": "[-16, -97, -104, -128] -> '\U0001F600'",
    "str.lone_surrogate": "UnicodeEncodeError: 'utf-8' codec can't encode character '\\ud800' in position 0: surrogates not allowed",
    "str.subclass": "[97, 98] -> 'ab'",
    "str.int": "TypeError: f() argument 'p' must be str, not int",
    "str.bytes": "TypeError: f() argument 'p' must be str, not bytes",
    "str.none": "TypeError: f() argument 'p' must be str, not NoneType",
    # bytes
    "bytes.bytes": "[97, 98] -> b'ab'",
    "bytes.bytearray": "[-1] -> b'\\xff'",
    "bytes.memoryview": "[120, 121] -> b'xy'",
    "bytes.empty": "[] -> b''",
    "bytes.str": "TypeError: a bytes-like object is required, not 'str'",
    "bytes.int": "TypeError: a bytes-like object is required, not 'int'",
    "bytes.none": "TypeError: a bytes-like object is required, not 'NoneType'",
    # vec<T>
    "vec<i64>.list": "[1, 2, 3] -> [1, 2, 3]",
    "vec<i64>.tuple": "[4, 5] -> [4, 5]",
    "vec<i64>.range": "[0, 1, 2] -> [0, 1, 2]",
    "vec<i64>.generator": "[0, 2, 4] -> [0, 2, 4]",
    "vec<i64>.empty": "[] -> []",
    "vec<i64>.empty_generator": "[] -> []",
    "vec<i64>.str": "TypeError: f() argument 'p' must be a sequence of numbers, not str",
    "vec<i64>.bytes": "TypeError: f() argument 'p' must be a sequence of numbers, not bytes",
    "vec<i64>.bytearray": "TypeError: f() argument 'p' must be a sequence of numbers, not bytearray",
    "vec<i64>.str_subclass": "TypeError: f() argument 'p' must be a sequence of numbers, not MyStr",
    "vec<i64>.int": "TypeError: 'int' object is not iterable",
    "vec<i64>.none": "TypeError: 'NoneType' object is not iterable",
    # an item's TypeError, ValueError or OverflowError: the same built-in type, text prefixed, the original as __cause__
    "vec<i64>.bad_item_3": "TypeError: item 3: 'str' object cannot be interpreted as an integer | cause TypeError",
    "vec<i64>.big_item_3": "OverflowError: item 3: Python int too large to convert to i64 | cause OverflowError",
    "vec<i64>.float_item": "TypeError: item 0: 'float' object cannot be interpreted as an integer | cause TypeError",
    "vec<i64>.item_raises": "ValueError: item 1: boom | cause ValueError",
    "vec<i64>.item_subclass": "ValueError: item 1: sub | cause SubErr",
    "vec<i64>.item_keyerror": "KeyError: 'k'",
    "vec<i64>.bool_items": "[1, 0] -> [1, 0]",
    "vec<i8>.ok": "[127, -128] -> [127, -128]",
    "vec<i8>.big_item_3": "OverflowError: item 3: Python int too large to convert to i8 | cause OverflowError",
    "vec<u16>.ok": "[0, -1] -> [0, 65535]",
    "vec<u32>.negative_item_1": "OverflowError: item 1: can't convert negative int to unsigned | cause OverflowError",
    "vec<u64>.ok": "[0, -1] -> [0, 18446744073709551615]",
    "vec<f64>.mixed": "[1.0, 2.5, 1.0] -> [1.0, 2.5, 1.0]",
    "vec<f64>.bad_item_1": "TypeError: item 1: must be real number, not str | cause TypeError",
    "vec<f32>.ok": "[0.1] -> [0.10000000149011612]",
    # opt<T>
    "opt<i64>.none": "absent -> None",
    "opt<i64>.five": "Long 5 -> 5",
    "opt<i64>.str": NOT_INT % "str",
    "opt<f64>.int": "Double 2.0 -> 2.0",
    "opt<bool>.none": "absent -> None",
    "opt<bool>.int": "TypeError: f() argument 'p' must be bool, not int",
    "opt<str>.none": "absent -> None",
    "opt<str>.x": "[120] -> 'x'",
    "opt<bytes>.none": "absent -> None",
    "opt<vec<i64>>.none": "absent -> None",
    "opt<vec<i64>>.list": "[1] -> [1]",
    "opt<vec<i64>>.str": "TypeError: f() argument 'p' must be a sequence of numbers, not str",
    # results that can fail
    "result.utf8_ok": "'ok'",
    "result.utf8_astral": "'\U0001F600'",
    "result.utf8_invalid": "SystemError: extension function extprobe.fromutf8 returned invalid UTF-8",
    "result.utf8_surrogate": "SystemError: extension function extprobe.fromutf8 returned invalid UTF-8",
    "result.utf8_overlong": "SystemError: extension function extprobe.fromutf8 returned invalid UTF-8",
    "result.utf8_truncated": "SystemError: extension function extprobe.fromutf8 returned invalid UTF-8",
}


def test_conversions_match_table_d7(kit):
    proc = kit.run_python_program(CONVERSION_DRIVER)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    got = {}
    for line in proc.stdout.splitlines():
        label, _, text = line.partition(": ")
        assert label not in got, f"label printed twice: {label}"
        got[label] = text
    assert sorted(got) == sorted(EXPECTED_CONVERSIONS)
    wrong = {label: (got[label], want) for label, want in EXPECTED_CONVERSIONS.items() if got[label] != want}
    assert not wrong, "\n".join(f"{label}\n  got  {g!r}\n  want {w!r}" for label, (g, w) in wrong.items())


# The cases whose text or value CPython itself decides, and differs per lane: the driver runs on the JVM through the probe and,
# unchanged, on the lane's CPython (``PyFloat_AsDouble`` and ``operator.index``); the outputs must be equal.
FLOAT_INDEX_DRIVER = '''
import warnings
try:
    import extprobe
    HAVE_PROBE = True
except ImportError:
    HAVE_PROBE = False
    import ctypes, operator
    _as_double = ctypes.pythonapi.PyFloat_AsDouble
    _as_double.restype = ctypes.c_double
    _as_double.argtypes = [ctypes.py_object]

def to_f64(v):
    return extprobe.conv("f64", v, "f", "p").rpartition(" -> ")[2] if HAVE_PROBE else repr(_as_double(v))

def to_i64(v):
    return extprobe.conv("i64", v, "f", "p").rpartition(" -> ")[2] if HAVE_PROBE else repr(operator.index(v))

class Idx:
    def __init__(self, v): self.v = v
    def __index__(self): return self.v
class Flt:
    def __init__(self, v): self.v = v
    def __float__(self): return self.v
class Both:
    def __float__(self): return 1.5
    def __index__(self): return 7
class MyFloat(float):
    def __float__(self): return 99.0
class SubF(float): pass
class SubI(int): pass
class I(int):
    def __index__(self): return 9
class J(int):
    def __float__(self): return 4.5
class Raises:
    def __float__(self): raise ValueError("boom")

def run(label, fn, v):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            r = fn(v)
        except BaseException as e:
            r = type(e).__name__ + ": " + str(e)
        for w in seen:
            r += " [W " + w.category.__name__ + ": " + str(w.message) + " @" + str(w.lineno) + "]"
    print(label + ": " + r)

for name, v in [("float", 1.5), ("myfloat", MyFloat(2.5)), ("int", 3), ("bool", True), ("big", 2 ** 70), ("huge", 10 ** 400),
                ("intsub_index", I(2)), ("intsub_float", J(3)), ("idx", Idx(7)), ("idx_str", Idx("1.5")), ("idx_float", Idx(2.5)),
                ("idx_big", Idx(10 ** 400)), ("idx_bool", Idx(True)), ("idx_intsub", Idx(SubI(5))), ("flt", Flt(2.5)),
                ("flt_int", Flt(7)), ("flt_str", Flt("x")), ("flt_floatsub", Flt(SubF(3.5))), ("flt_none", Flt(None)),
                ("both", Both()), ("raises", Raises()), ("str", "1.5"), ("none", None), ("bytes", b"1")]:
    run("f64." + name, to_f64, v)
for name, v in [("int", 5), ("bool", True), ("idx", Idx(7)), ("idx_str", Idx("x")), ("idx_float", Idx(2.5)), ("idx_bool", Idx(True)),
                ("idx_intsub", Idx(SubI(5))), ("intsub", SubI(4)), ("float", 1.5), ("none", None), ("str", "5")]:
    run("i64." + name, to_i64, v)
'''


def test_float_and_index_conversions_equal_cpython(kit):
    # the warnings module needs eval(): PYJVM_HOME and PYJVM_PYTHON let the program use the lane's interpreter as its compiler
    proc = kit.run_python_program(FLOAT_INDEX_DRIVER, env={"PYJVM_HOME": str(ROOT), "PYJVM_PYTHON": sys.executable})
    assert proc.returncode == 0, proc.stdout + proc.stderr
    oracle_file = kit.base / "float_index_oracle.py"
    oracle_file.write_text(FLOAT_INDEX_DRIVER, encoding="utf-8")
    oracle = subprocess.run([sys.executable, str(oracle_file)], capture_output=True, encoding="utf-8", timeout=120, cwd=kit.base)
    assert oracle.returncode == 0, oracle.stderr
    got, want = proc.stdout.splitlines(), oracle.stdout.splitlines()
    bad = [(g, w) for g, w in zip(got, want) if g != w]
    assert not bad and len(got) == len(want), "\n".join(f"got  {g}\nwant {w}" for g, w in bad)
    text = "\n".join(want)
    # not vacuous: the lane-specific texts, the warnings, and the subclass cases are all in the oracle's output
    assert ("must return a float, not int" if sys.version_info >= (3, 15) else "returned non-float (type int)") in text
    assert ("must return an int, not str" if sys.version_info >= (3, 15) else "__index__ returned non-int (type str)") in text
    assert text.count("[W DeprecationWarning") == 5
    assert "f64.intsub_index: 2.0" in text and "f64.intsub_float: 4.5" in text and "f64.myfloat: 2.5" in text and "f64.idx_str: TypeError" in text


DEPLOYED_DRIVER = '''
import extprobe

class Flt:
    def __init__(self, v): self.v = v
    def __float__(self): return self.v
class Idx:
    def __init__(self, v): self.v = v
    def __index__(self): return self.v
class SubF(float): pass
class SubI(int): pass

def show(label, type_, v):
    print(label, extprobe.conv(type_, v, "f", "p").rpartition(" -> ")[2])

show("f64.flt_floatsub", "f64", Flt(SubF(3.5)))
show("f64.idx_bool", "f64", Idx(True))
show("f64.idx_intsub", "f64", Idx(SubI(5)))
show("i64.idx_bool", "i64", Idx(True))
show("i64.idx_intsub", "i64", Idx(SubI(5)))
show("vec<f64>.items", "vec<f64>", [Flt(SubF(3.5)), Idx(True)])
'''


def test_deprecated_results_work_without_a_host_interpreter(kit):
    """No PYJVM_HOME and no PYJVM_PYTHON (``Kit.env`` removes them): the warning is issued natively, so no eval is needed."""
    proc = kit.run_python_program(DEPLOYED_DRIVER)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.splitlines() == ["f64.flt_floatsub 3.5", "f64.idx_bool 1.0", "f64.idx_intsub 5.0", "i64.idx_bool 1", "i64.idx_intsub 5",
                                        "vec<f64>.items [3.5, 1.0]"]
    new = sys.version_info >= (3, 15)
    float_text = "Flt.__float__() must return a float, not SubF" if new else "Flt.__float__ returned non-float (type SubF)"
    index_text = "Idx.__index__() must return an int, not bool" if new else "__index__ returned non-int (type bool)"
    assert f"DeprecationWarning: {float_text}.  The ability to return an instance of a strict subclass of float is deprecated" in proc.stderr, proc.stderr
    assert f"DeprecationWarning: {index_text}.  The ability to return an instance of a strict subclass of int is deprecated" in proc.stderr, proc.stderr
    assert "NotImplementedError" not in proc.stderr


# ---- binding (D7, last paragraph) ---------------------------------------------------------------------------------------

# name -> (signature string, source of the equivalent Python function; it returns the bound parameters as a list)
SHAPES = {
    "ab": ("(a:i64,b:i64)->i64", "def ab(a, b): return [a, b]"),
    "abd": ("(a:i64,b:i64=2)->i64", "def abd(a, b=2): return [a, b]"),
    "po": ("(a:i64,/,b:i64)->i64", "def po(a, /, b): return [a, b]"),
    "kwo": ("(xs:obj,*,strict:bool=False)->unit", "def kwo(xs, *, strict=False): return [xs, strict]"),
    "nil": ("()->unit", "def nil(): return []"),
    "abc": ("(a:i64,b:i64=2,c:i64=3)->i64", "def abc(a, b=2, c=3): return [a, b, c]"),
    "req": ("(*,a:i64,b:i64,c:i64)->i64", "def req(*, a, b, c): return [a, b, c]"),
    "po2": ("(a:i64,b:i64,/,c:i64)->i64", "def po2(a, b, /, c): return [a, b, c]"),
    "mix": ("(a:i64,*,x:i64,y:i64=1)->i64", "def mix(a, *, x, y=1): return [a, x, y]"),
    "sug": ("(a:i64,/,size:i64,*,mode:i64=0)->i64", "def sug(a, /, size, *, mode=0): return [a, size, mode]"),
    "opt": ('(a:opt<i64>=None,s:str="x y")->unit', "def opt(a=None, s='x y'): return [a, s]"),
    "dflt": ('(n:u64=18446744073709551615,f:f64=0.5,t:bool=True,s:str="q\\u00e9",k:i8=-3)->unit',
             "def dflt(n=18446744073709551615, f=0.5, t=True, s='q\\u00e9', k=-3): return [n, f, t, s, k]"),
    "one": ("(only:i64)->i64", "def one(only): return [only]"),
    "pos1": ("(a:i64,/)->i64", "def pos1(a, /): return [a]"),
}

CALLS = [
    # the five shapes of the ticket: too many, too few, unknown keyword, duplicate, positional-only by keyword, keyword-only by position
    ("ab", (1, 2), {}), ("ab", (1, 2, 3), {}), ("ab", (1, 2, 3, 4), {}), ("ab", (1,), {}), ("ab", (), {}),
    ("ab", (1,), {"b": 2}), ("ab", (), {"b": 2, "a": 1}), ("ab", (1,), {"c": 3}), ("ab", (1,), {"bb": 2}), ("ab", (), {"a": 1, "c": 2}),
    ("ab", (1, 2), {"a": 3}), ("ab", (1,), {"b": 2, "a": 3}), ("ab", (1, 2, 3), {"a": 3}), ("ab", (), {"x": 1, "y": 2}),
    ("abd", (1,), {}), ("abd", (1, 5), {}), ("abd", (1, 2, 3), {}), ("abd", (), {}), ("abd", (), {"b": 1}), ("abd", (1, 2, 3, 4), {}),
    ("abd", (), {"a": 1}), ("abd", (), {"a": 1, "b": 9}),
    ("po", (1, 2), {}), ("po", (1,), {}), ("po", (1,), {"b": 2}), ("po", (), {"a": 1, "b": 2}), ("po", (1, 2), {"a": 3}),
    ("po", (1, 2, 3), {}), ("po", (), {"b": 2}), ("po", (1,), {"a": 1, "b": 2, "c": 3}), ("po", (1,), {"c": 3}),
    ("kwo", ([1],), {}), ("kwo", ([1],), {"strict": True}), ("kwo", ([1], True), {}), ("kwo", ([1], True), {"strict": True}),
    ("kwo", (), {}), ("kwo", (), {"strict": 1}), ("kwo", ([1],), {"stric": 1}), ("kwo", ([1], 2, 3), {"strict": 1}),
    ("kwo", ([1],), {"xs": 1}),
    ("nil", (), {}), ("nil", (1,), {}), ("nil", (1, 2), {}), ("nil", (), {"a": 1}), ("nil", (1,), {"a": 1}),
    ("abc", (1,), {}), ("abc", (1, 2, 3, 4), {}), ("abc", (), {}), ("abc", (), {"b": 1, "c": 2}), ("abc", (1,), {"c": 9}),
    ("req", (), {}), ("req", (), {"a": 1}), ("req", (), {"a": 1, "b": 2, "c": 3}), ("req", (1,), {"a": 1, "b": 2, "c": 3}),
    ("req", (1, 2), {}), ("req", (), {"a": 1, "b": 2}), ("req", (), {"a": 1, "b": 2, "c": 3, "d": 4}),
    ("po2", (1, 2, 3), {}), ("po2", (1, 2), {"c": 3}), ("po2", (1,), {"c": 3}), ("po2", (), {"a": 1, "b": 2, "c": 3}),
    ("po2", (1,), {"b": 2, "c": 3}), ("po2", (1, 2), {"a": 1, "b": 2, "c": 3}), ("po2", (), {"c": 3}),
    ("mix", (1,), {"x": 2}), ("mix", (1,), {}), ("mix", (1, 2), {"x": 2}), ("mix", (1, 2, 3), {"x": 2, "y": 4}), ("mix", (), {"x": 2}),
    ("mix", (1,), {"x": 2, "y": 3, "z": 4}), ("mix", (1,), {"a": 1, "x": 2}),
    ("sug", (1, 2), {}), ("sug", (1,), {"size": 2}), ("sug", (1,), {"sze": 2}), ("sug", (1,), {"sizes": 2}), ("sug", (1, 2), {"mod": 3}),
    ("sug", (1, 2), {"mode": 3}), ("sug", (1,), {"a": 2, "size": 2}), ("sug", (1,), {"size": 2, "modes": 1}),
    ("sug", (1, 2), {"zzzzzzzzzzzzzzzz": 3}),
    ("opt", (), {}), ("opt", (5,), {}), ("opt", (None, "z"), {}), ("opt", (), {"s": "w"}), ("opt", (1, "a", 3), {}),
    ("dflt", (), {}), ("dflt", (1,), {"k": 4}), ("dflt", (1, 2, 3, 4, 5, 6), {}),
    ("one", (), {}), ("one", (1, 2), {}), ("one", (), {"only": 3}), ("one", (), {"onl": 3}),
    ("pos1", (1,), {}), ("pos1", (), {"a": 1}), ("pos1", (), {}), ("pos1", (1, 2), {}), ("pos1", (1,), {"a": 1}),
]

BINDING_DRIVER = '''
import sys
try:
    import extprobe
    HAVE_PROBE = True
except ImportError:
    HAVE_PROBE = False

SHAPES = %(shapes)r
CALLS = %(calls)r

def build(name):
    sig, src = SHAPES[name]
    if HAVE_PROBE:
        return extprobe.make(name, sig)
    ns = {}
    exec(src, ns)
    return ns[name]

FUNCS = {name: build(name) for name in SHAPES}
for name, args, kw in CALLS:
    try:
        r = FUNCS[name](*args, **kw)
    except TypeError as e:
        r = "TypeError: " + str(e)
    print(name, args, kw, "->", r)
'''


def _binding_source() -> str:
    return BINDING_DRIVER % {"shapes": SHAPES, "calls": CALLS}


def test_binding_texts_equal_cpython(kit):
    proc = kit.run_python_program(_binding_source())
    assert proc.returncode == 0, proc.stdout + proc.stderr
    oracle_file = kit.base / "binding_oracle.py"
    oracle_file.write_text(_binding_source(), encoding="utf-8")
    oracle = subprocess.run([sys.executable, str(oracle_file)], capture_output=True, encoding="utf-8", timeout=120, cwd=kit.base)
    assert oracle.returncode == 0, oracle.stderr
    got, want = proc.stdout.splitlines(), oracle.stdout.splitlines()
    assert len(want) == len(CALLS)
    bad = [(g, w) for g, w in zip(got, want) if g != w]
    assert not bad and len(got) == len(want), "\n".join(f"got  {g}\nwant {w}" for g, w in bad[:10])
    # the oracle is not vacuous: every kind of binding error is in it
    text = "\n".join(want)
    for fragment in ("takes 2 positional arguments but 3 were given", "takes from 1 to 2 positional arguments but 3 were given",
                     "missing 1 required positional argument: 'b'", "missing 2 required positional arguments: 'a' and 'b'",
                     "missing 3 required keyword-only arguments: 'a', 'b', and 'c'", "got an unexpected keyword argument 'c'",
                     "got multiple values for argument 'a'", "got some positional-only arguments passed as keyword arguments: 'a'",
                     "'a, b'", "positional arguments (and 1 keyword-only argument) were given", "takes 0 positional arguments but 1 was given",
                     "Did you mean 'size'?", "missing 1 required keyword-only argument: 'x'"):
        assert fragment in text, fragment
    assert "[1, 2] -> " not in text and "ab (1, 2) {} -> [1, 2]" in text and "abd (1,) {} -> [1, 2]" in text
    assert "dflt () {} -> [18446744073709551615, 0.5, True, 'q\u00e9', -3]" in text


def test_non_string_keyword_is_refused(kit):
    source = '''
import extprobe
f = extprobe.make("f", "(a:i64)->i64")
try:
    f(1, **{1: 2})
except TypeError as e:
    print("TypeError:", e)
'''
    proc = kit.run_python_program(source)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    oracle = subprocess.run([sys.executable, "-c", "def f(a): pass\ntry:\n    f(1, **{1: 2})\nexcept TypeError as e:\n    print('TypeError:', e)\n"],
                            capture_output=True, encoding="utf-8", timeout=60, cwd=kit.base)
    assert proc.stdout.strip() == oracle.stdout.strip() == "TypeError: keywords must be strings"


# ---- signature strings (D4) ---------------------------------------------------------------------------------------------

GOOD_SIGNATURES = [
    "()->unit",
    "(a:i64,b:i64)->i64",
    "(xs:vec<f64>,*,strict:bool=False)->f64!",
    "(data:bytes)->u32",
    "(a:i64,/,b:opt<str>=None)->opt<f64>",
    "(n:u64=18446744073709551615)->unit",
    '(s:str="a,b)c")->str',
    "(*,k:i8=-5)->obj",
    "(x:f64=1e+22,y:f64=-inf,z:f32=nan)->f32",
    "(a:opt<vec<i16>>=None)->vec<u32>",
    "(a:i64=0,/,b:i64=1,*,c:i64,d:i64=2)->unit!",
    '(s:str="\\u00e9\\n\\"")->bytes',
    "(a:obj,b:opt<usize>=7)->opt<vec<isize>>!",
    "(a:u8=255,b:i16=-32768)->unit",
    "(f:f64=1.0,g:f64=0.0,h:f64=-2.5e-07)->unit",
]

# (signature, offset of the first bad character, as the runtime and the build tool both report it)
BAD_SIGNATURES = [
    ("", 0), ("(a:i64)", 7), ("(a:i64)->", 9), ("(a i64)->i64", 2), ("(a:i64, b:i64)->i64", 7), ("(a:i65)->i64", 3),
    ("(a:vec<u8>)->i64", 7), ("(a:i64,a:i64)->i64", 7), ("(a:i64=1.5)->i64", 7), ("(a:i8=300)->i8", 6), ("(a:i64=1,b:i64)->i64", 9),
    ("(*)->i64", 2), ("(a:i64,/,/)->i64", 9), ("(*args)->i64", 2), ("(a:i64)->i64 ", 12), ("(a:i64)->i64!!", 13),
    ("(a:opt<obj>)->unit", 7), ("(\u00e9:i64)->i64", 1), ("(a:i64=None)->i64", 7), ('(a:str="x)->i64', 15), ("(/)->i64", 1),
    ("(a:i64,*,)->i64", 9), ("(*,a:i64,/)->i64", 9), ("(a:i64,*,*,b:i64)->i64", 9), ("(a:vec<bool>)->i64", 7), ("(a:opt<opt<i64>>)->i64", 7),
    ("(a:i64=01)->i64", 7), ("(a:f64=1)->i64", 7), ("(a:f64=1.)->i64", 7), ("(a:bool=true)->i64", 8), ('(a:str="\\x")->i64', 9),
    ('(a:str="\u00e9")->i64', 8), ("(a:i64)=>i64", 7), ("(a:vec<i64)->i64", 10), ("a:i64)->i64", 0), ("(a:i64,)->i64", 7),
    ("(a:unit)->i64", 3), ("(a:i64)->vec<>", 13), ("(\U0001F600)->i64", 1), ('(a:str="\U0001F600")->i64', 8), ("(a:i64)->\U0001F600", 9),("(a:f64=1e999)->i64", 7), ("(a:u8=-1)->i64", 6),
]


def _summary(sig: "descriptor.Signature") -> str:
    out = "ok "
    for p in sig.params:
        out += ("P" if p.positional_only else "K" if p.keyword_only else "N") + f":{p.name}:{p.type.text}"
        if p.has_default:
            out += "=" + repr(p.default)
        out += " "
    return out + "-> " + (sig.ret.text if sig.ret is not None else "unit") + (" !" if sig.raises else "")


def _java_signatures(kit, texts: list[str]) -> list[str]:
    path = kit.base / "signatures.txt"
    path.write_text("\n".join(texts) + "\n", encoding="utf-8", newline="\n")
    proc = kit.java(["sig", str(path)])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    lines = proc.stdout.splitlines()
    assert len(lines) == len(texts), proc.stdout
    return lines


def test_signature_strings_java_and_python_agree(kit):
    texts = GOOD_SIGNATURES + [t for t, _ in BAD_SIGNATURES]
    assert all("\n" not in t for t in texts)
    java = _java_signatures(kit, texts)
    for text, line in zip(GOOD_SIGNATURES, java):
        assert line == _summary(descriptor.parse_signature(text)), text
    wrong = []
    for (text, offset), line in zip(BAD_SIGNATURES, java[len(GOOD_SIGNATURES):]):
        try:
            descriptor.parse_signature(text)
        except descriptor.SignatureError as exc:
            if exc.offset != offset or line != f"bad {offset} {exc.what}":
                wrong.append(f"{text!r}: want offset {offset}; python {exc.offset} {exc.what!r}; java {line!r}")
        else:
            wrong.append(f"{text!r}: python accepted it")
    assert not wrong, "\n".join(wrong)


def test_good_signatures_have_the_expected_shape(kit):
    sig = descriptor.parse_signature("(a:i64,/,b:opt<str>=None,*,c:vec<f64>,d:bool=True)->opt<u64>!")
    assert [(p.name, p.positional_only, p.keyword_only, p.has_default, p.type.text) for p in sig.params] == [
        ("a", True, False, False, "i64"), ("b", False, False, True, "opt<str>"), ("c", False, True, False, "vec<f64>"),
        ("d", False, True, True, "bool")]
    assert sig.ret.text == "opt<u64>" and sig.raises
    assert descriptor.parse_signature("(n:u64=18446744073709551615)->unit").params[0].default == 2 ** 64 - 1
    assert descriptor.parse_signature('(s:str="\\u00e9\\n")->unit').params[0].default == "\u00e9\n"


# ---- JSON ---------------------------------------------------------------------------------------------------------------

DEEP_OK = "[" * 64 + "]" * 64
DEEP_BAD = "[" * 65 + "]" * 65
JSON_GOOD = ['{}', '[]', '0', '-0', '1.5e3', '"x"', 'true', 'null', ' {"a": [1, 2, {"b": null}]} ', '"\\u00e9\\ud83d\\ude00"', '9223372036854775807',
             '-9223372036854775808', '1e-400', DEEP_OK, '{"a":1,"A":2}', '"\\/"']
JSON_BAD = ['', ' ', '{"a":1,"a":2}', '{} x', '{}{}', '[1,]', '{"a":1,}', "{'a':1}", 'NaN', 'Infinity', '-Infinity', '01', '1.', '.5', '-',
            '1e', '9223372036854775808', '-9223372036854775809', '1e999', DEEP_BAD, '"a\nb"', '"\\x"', '"\\u12"', '[1 2]', '{"a" 1}',
            '\ufeff{}', 'tru', '{"a":1', '"abc', '[', '{"a":{"b":1,"b":2}}']


def test_json_reader_agrees_with_python_loads(kit):
    files = []
    for i, text in enumerate(JSON_GOOD + JSON_BAD):
        path = kit.base / f"json{i}.json"
        path.write_bytes(text.encode("utf-8"))
        files.append(str(path))
    proc = kit.java(["json", *files])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    lines = proc.stdout.splitlines()
    assert len(lines) == len(files)
    for text, line in zip(JSON_GOOD, lines):
        assert line == "ok", text
        descriptor.loads(text)
    for text, line in zip(JSON_BAD, lines[len(JSON_GOOD):]):
        assert line.startswith("bad "), text
        with pytest.raises(ValueError):
            descriptor.loads(text)


# ---- descriptors (D3) ---------------------------------------------------------------------------------------------------

def good(**changes):
    d = {
        "schema": 0, "module": "fastmath", "kind": "pyjvm", "abi": "0.1", "version": "0.1.0", "doc": "Fast math.",
        "libraries": {"linux-x86_64": "META-INF/pyjvm/native/linux-x86_64/libfastmath.so",
                      "windows-x86_64": "META-INF/pyjvm/native/windows-x86_64/fastmath.dll"},
        "functions": [
            {"name": "gcd", "signature": "(a:i64,b:i64)->i64", "doc": "Greatest common divisor.", "path": "direct"},
            {"name": "dot", "signature": "(xs:vec<f64>,ys:vec<f64>,*,strict:bool=False)->f64!", "doc": None, "path": "direct"},
            {"name": "describe", "signature": "(x:obj)->obj!", "doc": None, "path": "handle"},
        ],
        "exceptions": [{"name": "MathError", "base": "ValueError", "doc": None}],
    }
    d.update(changes)
    return d


def _without(key):
    d = good()
    del d[key]
    return d


def _fn(**changes):
    f = {"name": "gcd", "signature": "(a:i64,b:i64)->i64", "doc": None, "path": "direct"}
    f.update(changes)
    return good(functions=[f])


# (id, document, text of the rule the message must contain)
BAD_DESCRIPTORS = [
    ("not-an-object", [], "$: must be a JSON object"),
    ("unknown-key", {**good(), "extra": 1}, "$: unknown key 'extra'"),
    ("missing-key", _without("doc"), "$: missing key 'doc'"),
    ("schema", good(schema=1), "$.schema: must be the integer 0"),
    ("schema-float", good(schema=0.0), "$.schema: must be the integer 0"),
    ("schema-bool", good(schema=False), "$.schema: must be the integer 0"),
    ("module-name", good(module="1bad"), "$.module: must be a module name"),
    ("module-type", good(module=5), "$.module: must be a module name"),
    ("kind", good(kind="ctypes"), "$.kind: must be 'pyjvm'"),
    ("abi", good(abi="0.x"), "$.abi: must be '<major>.<minor>'"),
    ("version-empty", good(version=""), "$.version: must be a non-empty string"),
    ("doc-type", good(doc=5), "$.doc: must be a string or null"),
    ("libraries-empty", good(libraries={}), "$.libraries: must name at least one library"),
    ("libraries-tag", good(libraries={"plan9-x86_64": "META-INF/pyjvm/native/plan9-x86_64/x.so"}), "$.libraries: unknown platform tag 'plan9-x86_64'"),
    ("libraries-path", good(libraries={"linux-x86_64": "native/libfastmath.so"}),
     '$.libraries["linux-x86_64"]: must be a path \'META-INF/pyjvm/native/linux-x86_64/<file>\''),
    ("libraries-traversal", good(libraries={"linux-x86_64": "META-INF/pyjvm/native/linux-x86_64/../x.so"}), '$.libraries["linux-x86_64"]: must be a path'),
    ("function-name", _fn(name="not a name"), "$.functions[0].name: must be an identifier"),
    ("function-duplicate", good(functions=[good()["functions"][0], good()["functions"][0]]), "$.functions[1].name: duplicate name 'gcd'"),
    ("function-vs-exception", good(exceptions=[{"name": "gcd", "base": "ValueError", "doc": None}]), "$.exceptions[0].name: duplicate name 'gcd'"),
    ("function-signature", _fn(signature="(a:i64)"), "$.functions[0].signature: bad signature: expected '->', found end of text at offset 7"),
    ("function-path", _fn(path="fast"), "$.functions[0].path: must be 'direct' or 'handle'"),
    ("direct-obj", _fn(signature="(a:obj)->i64"), "$.functions[0].signature: a 'direct' function cannot use the type obj"),
    ("direct-obj-result", _fn(signature="(a:i64)->obj"), "$.functions[0].signature: a 'direct' function cannot use the type obj"),
    ("function-key", good(functions=[{"name": "f", "signature": "()->unit", "doc": None, "path": "direct", "x": 1}]), "$.functions[0]: unknown key 'x'"),
    ("functions-type", good(functions={}), "$.functions: must be a JSON array"),
    ("exception-base", good(exceptions=[{"name": "E", "base": "Foo", "doc": None}]), "$.exceptions[0].base: must be one of BaseException, Exception"),
    ("exception-name", good(exceptions=[{"name": "", "base": "Exception", "doc": None}]), "$.exceptions[0].name: must be an identifier"),
]

# JSON-level refusals: no path to name, only that the text is not accepted
BAD_DESCRIPTOR_TEXTS = [
    ("duplicate-key", '{"schema": 0, "schema": 0}'),
    ("trailing-text", json.dumps(good()) + " x"),
    ("nan", json.dumps(good()).replace('"schema": 0', '"schema": NaN')),
    ("empty", ""),
]


def _good_variants():
    return [
        ("full", good()),
        ("minimal", good(doc=None, libraries={"linux-aarch64": "META-INF/pyjvm/native/linux-aarch64/libx.so"}, functions=[], exceptions=[])),
        ("exceptions-only", good(module="_m2", version="2.0.0-rc.1", abi="0.0", functions=[],
                                 exceptions=[{"name": "A", "base": "OSError", "doc": "a"}, {"name": "B", "base": "BaseException", "doc": None}])),
    ]


def _java_descriptors(kit, name: str, texts: list[str]) -> list[str]:
    files = []
    for i, text in enumerate(texts):
        path = kit.base / f"{name}{i}.json"
        path.write_bytes(text.encode("utf-8"))
        files.append(str(path))
    proc = kit.java(["desc", *files])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    lines = proc.stdout.splitlines()
    assert len(lines) == len(texts), proc.stdout
    return [line.replace(f, "<origin>") for line, f in zip(lines, files)]


def test_bad_descriptors_are_refused_by_java_and_python(kit):
    assert len(BAD_DESCRIPTORS) >= 12
    texts = [json.dumps(doc) for _, doc, _ in BAD_DESCRIPTORS]
    java = _java_descriptors(kit, "bad", texts)
    for (name, doc, rule), text, line in zip(BAD_DESCRIPTORS, texts, java):
        with pytest.raises(ValueError) as exc:
            descriptor.validate(descriptor.loads(text))
        assert str(exc.value).startswith(rule), (name, str(exc.value))
        assert line == "ImportError: bad extension descriptor <origin>: " + str(exc.value), name
    java_text = _java_descriptors(kit, "badtext", [t for _, t in BAD_DESCRIPTOR_TEXTS])
    for (name, text), line in zip(BAD_DESCRIPTOR_TEXTS, java_text):
        assert line.startswith("ImportError: bad extension descriptor <origin>: $: invalid JSON: "), (name, line)
        with pytest.raises(ValueError, match="invalid JSON"):
            descriptor.validate(descriptor.loads(text))


def test_good_descriptors_round_trip(kit):
    variants = _good_variants()
    texts = [descriptor.dump(doc) for _, doc in variants]
    java = _java_descriptors(kit, "good", texts)
    for (name, doc), text, line in zip(variants, texts, java):
        assert text.endswith("}\n") and text == json.dumps(doc, sort_keys=True, indent=2) + "\n"
        loaded = descriptor.loads(text)
        assert loaded == doc
        descriptor.validate(loaded)
        assert descriptor.dump(loaded) == text, name
        want = (f"ok {doc['module']} {doc['version']} {doc['abi']} libs={','.join(doc['libraries'])} functions="
                + "".join(f"{f['name']}:{f['path']};" for f in doc["functions"]) + " exceptions="
                + "".join(f"{e['name']}/{e['base']};" for e in doc["exceptions"]))
        assert line == want, name


def test_dump_refuses_an_invalid_descriptor():
    with pytest.raises(ValueError, match=r"\$\.kind: must be 'pyjvm'"):
        descriptor.dump(good(kind="x"))


# ---- ExtDescriptor.find (D2) --------------------------------------------------------------------------------------------

def _norm(url: str) -> str:
    """java.net.URL prints ``file:/C:/x`` where ``Path.as_uri`` gives ``file:///C:/x``; compare them alike."""
    return re.sub(r"file:/+", "file:/", url)


def _extension_tree(root: Path, module: str, doc: str = "{}") -> Path:
    folder = root / "META-INF" / "pyjvm" / "extensions"
    folder.mkdir(parents=True)
    (folder / f"{module}.json").write_text(doc, encoding="utf-8")
    return root


def _extension_jar(path: Path, module: str) -> Path:
    with zipfile.ZipFile(path, "w") as jar:
        jar.writestr(f"META-INF/pyjvm/extensions/{module}.json", "{}")
    return path


def test_find_searches_class_path_then_ext_path(kit, tmp_path):
    on_class_path = _extension_tree(tmp_path / "cp", "alpha")
    ext_dir = _extension_tree(tmp_path / "extdir", "beta")
    ext_dir_alpha = _extension_tree(tmp_path / "extdir2", "alpha")
    ext_jar = _extension_jar(tmp_path / "gamma.jar", "gamma")
    jar_beta = _extension_jar(tmp_path / "beta.jar", "beta")
    ext_path = os.pathsep.join(["", str(tmp_path / "missing"), str(tmp_path / "cp"), str(ext_dir), str(ext_dir_alpha), str(ext_jar), str(jar_beta)])
    env = {"PYJVM_EXT_PATH": ext_path}

    def find(module: str, trace: bool = False):
        proc = kit.java(["find", module], extra_class_path=[on_class_path], env={**env, **({"PYJVM_NATIVE_TRACE": "1"} if trace else {})})
        assert proc.returncode == 0, proc.stdout + proc.stderr
        return _norm(proc.stdout.strip()), proc.stderr

    url, _ = find("alpha")
    assert url == _norm((on_class_path / "META-INF" / "pyjvm" / "extensions" / "alpha.json").as_uri())   # the class path wins
    url, _ = find("beta")
    assert url == _norm((ext_dir / "META-INF" / "pyjvm" / "extensions" / "beta.json").as_uri())          # first PYJVM_EXT_PATH entry wins
    url, _ = find("gamma")
    assert url == f"jar:{_norm(ext_jar.as_uri())}!/META-INF/pyjvm/extensions/gamma.json"
    assert find("nosuch")[0] == "none"
    assert find("not a module")[0] == "none" and find("../x")[0] == "none"
    # the ignored second hits are told, once each, only with PYJVM_NATIVE_TRACE=1
    assert "also found" not in find("alpha")[1]
    trace = [line for line in find("alpha", trace=True)[1].splitlines() if "also found" in line]
    assert len(trace) == 1 and trace[0].startswith("pyjvm: extension module alpha also found at ") and "extdir2" in trace[0] and "ignored" in trace[0], trace
    trace = [line for line in find("beta", trace=True)[1].splitlines() if "also found" in line]
    assert len(trace) == 1 and "beta.jar" in trace[0]
    skipped = [line for line in find("alpha", trace=True)[1].splitlines() if "does not exist" in line]
    assert len(skipped) == 1 and "missing" in skipped[0]


def test_find_reads_the_variable_at_call_time_and_refuses_a_builtin_name(kit, tmp_path):
    math_tree = _extension_tree(tmp_path / "mathcp", "math")
    proc = kit.java(["find", "math"], env={"PYJVM_EXT_PATH": str(math_tree)})
    url = (math_tree / "META-INF" / "pyjvm" / "extensions" / "math.json").as_uri()
    assert _norm(proc.stdout.strip()) == f"ImportError: extension module 'math' at {_norm(url)} has the name of a built-in module", proc.stdout + proc.stderr
    assert kit.java(["find", "math"]).stdout.strip() == "none"
    # a file that is not a jar is skipped, not an error
    not_a_jar = tmp_path / "notajar.txt"
    not_a_jar.write_text("x", encoding="utf-8")
    proc = kit.java(["find", "alpha"], env={"PYJVM_EXT_PATH": str(not_a_jar), "PYJVM_NATIVE_TRACE": "1"})
    assert proc.stdout.strip() == "none" and "is not a jar or directory" in proc.stderr


# ---- the schema file ----------------------------------------------------------------------------------------------------

def _schema_samples():
    """(name, document, expressible): whether the schema can say the rule; if not, it may accept what validate refuses."""
    out = [(name, doc, True) for name, doc in _good_variants()]
    # what a schema cannot say: 0.0 equals the constant 0, names unique across two arrays, and a type rule between two keys
    skip_schema = {"schema-float", "function-duplicate", "function-vs-exception", "direct-obj", "direct-obj-result"}
    for name, doc, _ in BAD_DESCRIPTORS:
        out.append((name, doc, name not in skip_schema))
    return out


def test_schema_file_agrees_with_validate():
    try:
        import jsonschema
    except ImportError:
        if os.environ.get("PYJVM_REQUIRE_JSONSCHEMA") == "1":
            pytest.fail("PYJVM_REQUIRE_JSONSCHEMA=1 but jsonschema cannot be imported")
        pytest.skip("jsonschema is not installed (the F1 gate runs this with uv --with jsonschema)")
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    validator = jsonschema.Draft202012Validator(schema)
    checked_bad = 0
    for name, doc, expressible in _schema_samples():
        try:
            descriptor.validate(doc)
            valid = True
        except ValueError:
            valid = False
        schema_ok = validator.is_valid(doc)
        if valid:
            assert schema_ok, f"{name}: validate accepts, the schema refuses: {[e.message for e in validator.iter_errors(doc)]}"
        elif expressible:
            assert not schema_ok, f"{name}: validate refuses, the schema accepts"
            checked_bad += 1
        # an inexpressible rule: the schema is allowed to accept, never to be stricter (checked above)
    assert checked_bad >= 15
    # the enumerations in the schema are the ones the code has
    assert schema["properties"]["exceptions"]["items"]["properties"]["base"]["enum"] == list(descriptor.BASES)
    assert schema["properties"]["libraries"]["propertyNames"]["enum"] == list(descriptor.TAGS)
