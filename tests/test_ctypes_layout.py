# SPDX-License-Identifier: GPL-3.0-or-later
"""N6 ctypes ticket 13: structure and union layouts against the host CPython of the lane.

A seeded generator writes 500 structures and 200 unions (mixed scalar types, arrays, nesting, pointers, bit-fields,
``_pack_`` 1/2/4/8, both byte orders) to a JSON file; one program builds every type from that file and prints its size,
alignment and every field's offset and size (or the exception the type statement raised). The program's output under
pyJVM must equal its output under the CPython running pytest (the lane's host). Layout only: nothing is passed by value
(plan amendment C1). The specs live in a data file because a program text with 700 class statements would not fit the
JVM's method and constant limits."""
from __future__ import annotations

import json
import os
import platform
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import build_selfhosted

WINDOWS = sys.platform == "win32"
TAG = ("windows" if WINDOWS else "linux") + "-x86_64"
LIB_FILE = "pyjvm_ffi.dll" if WINDOWS else "libpyjvm_ffi.so"
TIMEOUT = 600
SEED = 13
STRUCTS = 500
UNIONS = 200

pytestmark = pytest.mark.skipif(platform.machine().lower() not in ("amd64", "x86_64"), reason="x86_64 layout only")

INTS = ["c_byte", "c_ubyte", "c_short", "c_ushort", "c_int", "c_uint", "c_long", "c_ulong", "c_longlong",
        "c_ulonglong", "c_int8", "c_uint16", "c_int32", "c_uint64"]
SCALARS = INTS + ["c_bool", "c_char", "c_wchar", "c_float", "c_double", "c_longdouble", "c_void_p", "c_char_p",
                  "c_wchar_p", "c_size_t"]
BITS = {"c_byte": 8, "c_ubyte": 8, "c_short": 16, "c_ushort": 16, "c_int": 32, "c_uint": 32, "c_longlong": 64,
        "c_ulonglong": 64, "c_int8": 8, "c_uint16": 16, "c_int32": 32, "c_uint64": 64, "c_bool": 8,
        "c_long": 32 if WINDOWS else 64, "c_ulong": 32 if WINDOWS else 64}
SWAPPABLE = [n for n in SCALARS if n not in ("c_void_p", "c_char_p", "c_wchar_p")]

PROGRAM = '''
import ctypes, json, sys
specs = json.load(open("specs.json", encoding="utf-8"))
made = []


def ftype(t):
    kind = t[0]
    if kind == "s":
        return getattr(ctypes, t[1])
    if kind == "a":
        return ftype(t[1]) * t[2]
    if kind == "p":
        return ctypes.POINTER(ftype(t[1]))
    return made[t[1]]


for i, spec in enumerate(specs):
    base = {("s", ""): ctypes.Structure, ("u", ""): ctypes.Union, ("s", "be"): ctypes.BigEndianStructure,
            ("s", "le"): ctypes.LittleEndianStructure, ("u", "be"): ctypes.BigEndianUnion,
            ("u", "le"): ctypes.LittleEndianUnion}[spec["kind"], spec["endian"]]
    try:
        fields = [(f[0], ftype(f[1])) + tuple(f[2:]) for f in spec["fields"]]
        ns = {"_fields_": fields}
        if spec["pack"]:
            ns["_pack_"] = spec["pack"]
            if sys.version_info >= (3, 14) and spec["ms"]:
                ns["_layout_"] = "ms"
        cls = type("T%d" % i, (base,), ns)
    except Exception as e:
        made.append(None)
        print(i, "!", type(e).__name__, e)
        continue
    made.append(cls)
    rows = [(getattr(cls, f[0]).offset, getattr(cls, f[0]).size) for f in spec["fields"]]
    print(i, ctypes.sizeof(cls), ctypes.alignment(cls), rows)
print("done", len(specs))
'''


def _ftype(rng: random.Random, native: list[int], endian: str, depth: int = 0):
    """A field type spec: a scalar, an array, a pointer or (native byte order only) an earlier native type."""
    r = rng.random()
    names = SWAPPABLE if endian else SCALARS
    if r < 0.6 or depth > 1:
        return ["s", rng.choice(names)]
    if r < 0.8:
        return ["a", _ftype(rng, native, endian, depth + 1), rng.randint(1, 5)]
    if r < 0.9 and not endian:
        return ["p", ["s", rng.choice(SCALARS)]]
    if native and not endian:
        return ["n", rng.choice(native)]
    return ["s", rng.choice(names)]


def make_specs(seed: int = SEED, structs: int = STRUCTS, unions: int = UNIONS) -> list[dict]:
    rng = random.Random(seed)
    kinds = ["s"] * structs + ["u"] * unions
    rng.shuffle(kinds)
    specs, native = [], []
    for i, kind in enumerate(kinds):
        endian = rng.choice(["", "", "", "be", "le"])
        pack = rng.choice([0, 0, 1, 2, 4, 8])
        fields = []
        for j in range(rng.randint(1, 8)):
            if rng.random() < 0.3:
                t = rng.choice([n for n in BITS if not endian or n in SWAPPABLE])
                fields.append([f"f{j}", ["s", t], rng.randint(1, BITS[t])])
            else:
                fields.append([f"f{j}", _ftype(rng, native, endian)])
        specs.append({"kind": kind, "endian": endian, "pack": pack, "ms": rng.random() < 0.5, "fields": fields})
        if not endian:
            native.append(i)
    return specs


def _need_helper(runtime: Path) -> None:
    if not (runtime / "pyjvm315" / "runtime" / "native" / TAG / LIB_FILE).is_file():
        if os.environ.get("PYJVM_REQUIRE_RUST") == "1":
            pytest.fail("PYJVM_REQUIRE_RUST=1 but build_runtime did not install the _ctypes helper")
        pytest.skip("the _ctypes helper is not built (no cargo?); set PYJVM_REQUIRE_RUST=1 to make this a failure")


def test_generator_is_deterministic_and_covers_the_kinds():
    a, b = make_specs(), make_specs()
    assert a == b and len(a) == STRUCTS + UNIONS
    assert sum(s["kind"] == "u" for s in a) == UNIONS
    assert {s["pack"] for s in a} == {0, 1, 2, 4, 8} and {s["endian"] for s in a} == {"", "be", "le"}
    flat = [f for s in a for f in s["fields"]]
    assert any(len(f) == 3 for f in flat)                        # bit-fields
    assert {f[1][0] for f in flat} == {"s", "a", "p", "n"}       # scalars, arrays, pointers, nesting


def test_layouts_match_the_host_cpython(tmp_path):
    src = tmp_path / "layout_main.py"
    src.write_text(PROGRAM, encoding="utf-8")
    (tmp_path / "specs.json").write_text(json.dumps(make_specs()), encoding="utf-8")

    host = subprocess.run([sys.executable, str(src)], cwd=tmp_path, capture_output=True, encoding="utf-8",
                          timeout=TIMEOUT)
    assert host.returncode == 0, host.stderr
    assert host.stdout.splitlines()[-1] == "done %d" % (STRUCTS + UNIONS)

    with tempfile.TemporaryDirectory(prefix="pyjvm-ctypes-t13-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        _need_helper(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        out = root / "out"
        compile_file(src, out, "ConformanceMain")
        shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
        env = os.environ.copy()
        for key in ("PYJVM_CTYPES_TRACE", "PYJVM_NATIVE_CACHE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS"):
            env.pop(key, None)
        env["PYJVM_CACHE"] = os.environ.get("PYJVM_CACHE") or str(root / "cache")
        env["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
        env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
        env["PYTHONIOENCODING"] = "utf-8"
        cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xmx1g", "-Xss64m", "-Dstdout.encoding=UTF-8",
               "-Dstderr.encoding=UTF-8", "-Dfile.encoding=UTF-8", "-Dsun.jnu.encoding=UTF-8",
               "-XX:ErrorFile=" + str(tmp_path / "hs_err_%p.log"),
               "-cp", str(out) + os.pathsep + str(selfhosted), "ConformanceMain"]
        r = subprocess.run(cmd, cwd=tmp_path, capture_output=True, encoding="utf-8", errors="replace", env=env,
                           timeout=TIMEOUT)
    assert not list(tmp_path.glob("hs_err_*.log")), "JVM crash"
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-4000:]
    want, got = host.stdout.splitlines(), r.stdout.splitlines()
    diff = [(w, g) for w, g in zip(want, got) if w != g]
    assert not diff and len(want) == len(got), "%d rows differ (of %d), first: %r" % (len(diff), len(want), diff[:5])
