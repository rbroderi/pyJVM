# SPDX-License-Identifier: GPL-3.0-or-later
"""N6 ticket 10: the vendored PyPy ``_ctypes`` package served as a builtin package (pyJVM only; the CPython comparisons are
the conformance cases ctypes_import and ctypes_surface).

What is tested here: the names (``_pyjvm_rawffi`` and ``__pypy__`` are hidden, every package file is a builtin name), that
nothing of ctypes loads before the import, the import from one jar with the helper from the extraction cache, the import
without the helper (the plan 1.4 ImportError, and ``import sqlite3`` still works), the names pyJVM deliberately lacks, int
library handles, and the ``__package__`` values.

Until the cold-start work of ticket 10b lands the first import compiles the package text in the JVM (up to a few minutes),
so every run uses a persistent ``PYJVM_CACHE`` (the environment's, or a folder under the temp directory) and allows 600 s."""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import pytest

from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import build_selfhosted
from test_import_runtime import POSIX_FFM_CLASSES   # the one list of POSIX FFM classes (Windows must load none)

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = sys.platform == "win32"
TAG = ("windows" if WINDOWS else "linux") + "-x86_64"
LIB_FILE = "pyjvm_ffi.dll" if WINDOWS else "libpyjvm_ffi.so"
NATIVE_SUB = Path("pyjvm315", "runtime", "native", TAG)
PACKAGE_DIR = ROOT / "runtime" / "pyjvm315" / "runtime" / "ctypes"
TIMEOUT = 600

pytestmark = pytest.mark.skipif(platform.machine().lower() not in ("amd64", "x86_64"), reason="x86_64 layout only")

NO_IMPORT = '''
import sys
print("stdlib", "_pyjvm_rawffi" in sys.stdlib_module_names, "__pypy__" in sys.stdlib_module_names,
      "_rawffi" in sys.stdlib_module_names)
for n in ("__pypy__", "_rawffi"):
    try:
        __import__(n)
    except ImportError as e:
        print("ImportError", n, e.name)
    else:
        print("imported", n)
print("builtin", "_ctypes" in sys.builtin_module_names, "_pyjvm_rawffi" in sys.builtin_module_names)
print("names", sorted(n for n in sys.builtin_module_names if n == "_ctypes" or n.startswith("_ctypes.")))
print("loaded", sorted(n for n in sys.modules if n.startswith(("_ctypes", "ctypes", "_pyjvm"))))
'''

MAIN = '''
import os, sys
import ctypes, _ctypes
print("imported", ctypes.__name__, _ctypes.__name__)
print("absent", hasattr(_ctypes, "PyObj_FromPtr"), hasattr(_ctypes, "set_conversion_mode"))
lib = ctypes.CDLL("kernel32" if os.name == "nt" else "libc.so.6")
print("handle", type(lib._handle).__name__, type(lib._handle) is int, lib._handle != 0)
print("package", repr(_ctypes.__package__), repr(_ctypes.basics.__package__), _ctypes.basics.__name__)
print("spec-parent", repr(_ctypes.__spec__.parent), repr(_ctypes.basics.__spec__.parent))
print("path", _ctypes.__path__)
print("loaded", sorted(n for n in sys.modules if n.startswith("_ctypes")))
print("size", ctypes.sizeof(ctypes.c_int), ctypes.sizeof(ctypes.c_void_p))
'''

NO_HELPER = '''
import sys
for attempt in range(2):
    try:
        import ctypes
    except ImportError as e:
        print("ImportError", repr(e.name), str(e))
    else:
        print("imported")
    print("left", sorted(n for n in sys.modules if n.startswith(("_ctypes", "ctypes"))))
import sqlite3
con = sqlite3.connect(":memory:")
print("sqlite3", con.execute("select 1 + 1").fetchone())
con.close()
'''

PYAPI = '''
import os, ctypes
from ctypes import PYFUNCTYPE, CFUNCTYPE, c_int, c_void_p
lib = ctypes.CDLL("ucrtbase" if os.name == "nt" else None)
def show(label, fn):
    try:
        r = fn()
    except BaseException as exc:
        r = "!%s: %s" % (type(exc).__name__, exc)
    print(label, r)
show("by name", lambda: PYFUNCTYPE(c_int, c_int)(("abs", lib))(-3))
addr = ctypes.cast(lib.abs, c_void_p).value
try:
    PYFUNCTYPE(c_int, c_int)(addr)(-3)
except NotImplementedError as e:
    print("address refused", str(e) == "pyJVM has no CPython C API: the function at 0x%x cannot be called through ctypes" % addr)
show("cdecl still works", lambda: CFUNCTYPE(c_int, c_int)(addr)(-3))
api = ctypes.pythonapi
print("pythonapi", type(api).__name__, api._func_flags_ == ctypes._FUNCFLAG_PYTHONAPI | ctypes._FUNCFLAG_CDECL)
show("pythonapi missing", lambda: type(api.Py_GetVersion).__name__)
show("PyDLL abs", lambda: ctypes.PyDLL("ucrtbase" if os.name == "nt" else None).abs(-4))
show("python callable", lambda: PYFUNCTYPE(c_int, c_int)(lambda x: x + 1)(2))
show("cast helper", lambda: ctypes.cast(ctypes.c_char_p(b"ab"), c_void_p).value != 0)
show("cast helper raises", lambda: ctypes.cast(1, int))
show("string_at helper", lambda: ctypes.string_at(b"abc", 2))
show("string_at helper raises", lambda: ctypes.string_at(b"abc", -2))
show("wstring_at helper", lambda: ctypes.wstring_at("abc"))
class S(ctypes.Structure):
    _fields_ = [("a", c_int)]
F = CFUNCTYPE(c_int)
show("Structure.from_param(byref)", lambda: S.from_param(ctypes.byref(S())))
show("CFUNCTYPE.from_param(byref)", lambda: F.from_param(ctypes.byref(F(lambda: 0))))
'''

FROMBUF = '''
import array
import ctypes
from ctypes import c_int, c_char
try:
    import mmap
except ImportError:
    mmap = None
def show(label, fn):
    try:
        r = fn()
    except BaseException as exc:
        r = "!%s: %s" % (type(exc).__name__, exc)
    print(label, r)
def with_mmap():
    if mmap is None:
        return "!TypeError: pyJVM cannot share the memory of 'mmap' with ctypes; use from_buffer_copy()"
    m = mmap.mmap(-1, 16)
    try:
        return c_int.from_buffer(m)
    finally:
        try:
            m.close()
            print("mmap closed after the refusal")
        except BufferError as exc:
            print("mmap close after the refusal !BufferError: %s" % exc)
def shared_value():
    a = (c_int * 2)(1, 2)
    c_int.from_buffer(a, 4).value = 9
    return a[1]
show("bytearray", lambda: c_int.from_buffer(bytearray(8)))
show("bytearray offset", lambda: c_int.from_buffer(bytearray(8), 4))
show("array.array", lambda: c_int.from_buffer(array.array("i", [1, 2])).value)
show("mmap", with_mmap)
show("memoryview of bytearray", lambda: c_int.from_buffer(memoryview(bytearray(8))))
show("memoryview slice of bytearray", lambda: c_int.from_buffer(memoryview(bytearray(8))[2:]))
show("readonly bytes", lambda: c_int.from_buffer(b"abcd"))
show("readonly memoryview", lambda: c_int.from_buffer(memoryview(b"abcd")))
show("readonly view of bytearray", lambda: c_int.from_buffer(memoryview(bytearray(8)).toreadonly()))
show("too small is checked first", lambda: c_int.from_buffer(bytearray(2)))
show("copy of bytearray", lambda: c_int.from_buffer_copy(bytearray(b"\\x07\\x00\\x00\\x00")).value)
show("copy of array", lambda: c_int.from_buffer_copy(array.array("i", [7])).value)
show("ctypes array shares", shared_value)
show("ctypes char array", lambda: c_int.from_buffer((c_char * 8)()).value)
'''

PROGRAMS = (("noimport", NO_IMPORT), ("main", MAIN), ("nohelper", NO_HELPER), ("pyapi", PYAPI), ("frombuf", FROMBUF))


def _need_helper(runtime: Path) -> None:
    if not (runtime / NATIVE_SUB / LIB_FILE).is_file():
        if os.environ.get("PYJVM_REQUIRE_RUST") == "1":
            pytest.fail("PYJVM_REQUIRE_RUST=1 but build_runtime did not install the _ctypes helper")
        pytest.skip("the _ctypes helper is not built (no cargo?); set PYJVM_REQUIRE_RUST=1 to make this a failure")


@pytest.fixture(scope="module")
def pycache():
    path = os.environ.get("PYJVM_CACHE") or str(Path(tempfile.gettempdir()) / "pyjvm-ctypes-t10-cache")
    Path(path).mkdir(parents=True, exist_ok=True)
    return path


@pytest.fixture(scope="module")
def kit():
    """Each program compiled once in its own tree with the built runtime copied in; ``nohelper`` has no helper library."""
    with tempfile.TemporaryDirectory(prefix="pyjvm-ctypes-t10-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        _need_helper(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        trees = {}
        for prog, text in PROGRAMS:
            src = root / f"{prog}.py"
            src.write_text(text, encoding="utf-8")
            out = root / "out" / prog
            compile_file(src, out, "ConformanceMain")
            ignore = shutil.ignore_patterns(LIB_FILE) if prog == "nohelper" else None
            shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True, ignore=ignore)
            trees[prog] = out
        assert not (trees["nohelper"] / NATIVE_SUB / LIB_FILE).exists()
        yield trees, selfhosted


def _java(cp: str, cwd: Path, pycache: str, env: dict[str, str] | None = None, java_opts: tuple[str, ...] = ()):
    full = os.environ.copy()
    for key in ("PYJVM_CTYPES_TRACE", "PYJVM_NATIVE_CACHE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS"):
        full.pop(key, None)
    full.update(env or {})
    full["PYJVM_CACHE"] = pycache
    full["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    full["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    full["PYTHONIOENCODING"] = "utf-8"
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xmx1g", "-Xss64m", "-Dstdout.encoding=UTF-8",
           "-Dstderr.encoding=UTF-8", "-Dfile.encoding=UTF-8", "-Dsun.jnu.encoding=UTF-8",
           "-XX:ErrorFile=" + str(cwd / "hs_err_%p.log"), *java_opts, "-cp", cp, "ConformanceMain"]
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, encoding="utf-8", errors="replace", env=full, timeout=TIMEOUT)
    assert not list(cwd.glob("hs_err_*.log")), "JVM crash: " + str(list(cwd.glob("hs_err_*.log")))
    return r


def _run(kit, prog: str, tmp_path: Path, pycache: str, env: dict[str, str] | None = None, java_opts: tuple[str, ...] = ()):
    trees, selfhosted = kit
    r = _java(str(trees[prog]) + os.pathsep + str(selfhosted), tmp_path, pycache, env, java_opts)
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def _package_names() -> list[str]:
    stems = sorted(p.stem for p in PACKAGE_DIR.glob("*.py") if p.stem != "__init__")
    return ["_ctypes"] + [f"_ctypes.{s}" for s in stems]


def test_package_files_and_native_names_agree():
    """Every package file is served under its _ctypes.<stem> name, and CtypesSource and ExtensionRegistry list nothing else."""
    runtime = ROOT / "runtime" / "pyjvm315" / "runtime"
    source = (runtime / "CtypesSource.java").read_text(encoding="utf-8")
    support = (runtime / "ExtensionRegistry.java").read_text(encoding="utf-8")
    stems = [n.split(".", 1)[1] for n in _package_names()[1:]]
    for stem in stems:
        assert f'"{stem}"' in source, stem
        assert f'"_ctypes.{stem}"' in support, stem
    listed = {w for w in support.replace(",", " ").replace('"', " ").split() if w.startswith("_ctypes.")}
    assert listed == {f"_ctypes.{s}" for s in stems}


def test_names_and_nothing_loads_before_import(kit, tmp_path, pycache):
    r = _run(kit, "noimport", tmp_path, pycache, java_opts=("-Xlog:class+load:file=classload.log",))
    lines = r.stdout.splitlines()
    assert lines[0] == "stdlib False False False", r.stdout + r.stderr
    assert lines[1:3] == ["ImportError __pypy__ __pypy__", "ImportError _rawffi _rawffi"], r.stdout
    assert lines[3] == "builtin True True"
    assert lines[4] == "names " + repr(sorted(_package_names())), r.stdout
    assert lines[5] == "loaded []", r.stdout
    log = (tmp_path / "classload.log").read_text(encoding="utf-8", errors="replace")
    assert "pyjvm315.runtime.ImportSupport " in log        # the log covers the runtime
    # CtypesSource itself loads (PyRuntime.importNative asks it `handles(name)` for every native import, as it does
    # CjkSource); nothing else of ctypes may: CtypesRawModule, CtypesNative, CtypesMem, CtypesCall, ...
    loaded = {w for line in log.splitlines() for w in line.split() if w.startswith("pyjvm315.runtime.Ctypes")}
    assert loaded <= {"pyjvm315.runtime.CtypesSource"}, loaded
    if WINDOWS:   # PosixModule itself is shared by both OSes; the FFM classes must never load on Windows
        assert not _posix_ffm_loaded(log), _posix_ffm_loaded(log)
    else:
        assert "pyjvm315.runtime.Windows" not in log


def _posix_ffm_loaded(log: str) -> list[str]:
    """The full list of test_import_runtime.py (the POSIX FFM classes), as found in a class-load log."""
    return [name for name in POSIX_FFM_CLASSES if f"pyjvm315.runtime.{name} " in log]


def test_import_main_program(kit, tmp_path, pycache):
    r = _run(kit, "main", tmp_path, pycache, env={"PYJVM_CTYPES_TRACE": "1"}, java_opts=("-Xlog:class+load:file=classload.log",))
    lines = r.stdout.splitlines()
    assert lines[0] == "imported ctypes _ctypes", r.stdout + r.stderr
    assert lines[1] == "absent False False"
    assert lines[2] == "handle int True True"
    assert lines[3] == "package '' '_ctypes' _ctypes.basics"
    assert lines[4] == "spec-parent '' '_ctypes'", lines[4]
    assert lines[5] == "path []"
    loaded = eval(lines[6][len("loaded "):])
    assert "_ctypes" in loaded and "_ctypes.basics" in loaded and set(loaded) <= set(_package_names()), lines[6]
    assert lines[7] == "size 4 8"
    assert "pyjvm: _ctypes helper " in r.stderr and "abi=1" in r.stderr
    log = (tmp_path / "classload.log").read_text(encoding="utf-8", errors="replace")
    assert "pyjvm315.runtime.CtypesSource " in log
    if WINDOWS:
        assert not _posix_ffm_loaded(log), _posix_ffm_loaded(log)
        assert "pyjvm315.runtime.WindowsCtypesDl " in log
    else:
        assert "pyjvm315.runtime.Windows" not in log


def test_without_the_helper(kit, tmp_path, pycache):
    r = _run(kit, "nohelper", tmp_path, pycache)
    lines = r.stdout.splitlines()
    head = "ImportError '_ctypes' _ctypes: the helper library was not found (looked for "
    tail = f"); this pyJVM build has no ctypes support for {TAG}"
    assert len(lines) == 5, r.stdout + r.stderr
    for i in (0, 2):
        assert lines[i].startswith(head) and lines[i].endswith(tail), lines[i]
        assert lines[i + 1] == "left []", lines[i + 1]      # a failed import leaves nothing half-initialized behind
    assert lines[4] == "sqlite3 (2,)", r.stdout + r.stderr


def test_python_api_functions(kit, tmp_path, pycache):
    """N6 ticket 14 (plan 1.5, B7): a FUNCFLAG_PYTHONAPI function of a library is refused when called; the PYFUNCTYPE
    helpers of ctypes (cast, string_at, wstring_at) work, and their errors propagate as CPython's C functions raise them."""
    r = _run(kit, "pyapi", tmp_path, pycache)
    refused = "!NotImplementedError: pyJVM has no CPython C API: abs cannot be called through ctypes"
    lines = r.stdout.splitlines()
    assert lines[:4] == ["by name " + refused, "address refused True", "cdecl still works 3", "pythonapi PyDLL True"], \
        r.stdout + r.stderr
    assert lines[4].startswith("pythonapi missing !AttributeError: "), lines[4]
    assert lines[5:] == ["PyDLL abs " + refused, "python callable 3", "cast helper True",
                         "cast helper raises !TypeError: cast() argument 2 must be a pointer type",
                         "string_at helper b'ab'",
                         "string_at helper raises !SystemError: Negative size passed to PyBytes_FromStringAndSize",
                         "wstring_at helper abc",
                         # Q1 T1: CPython crashes on these two (its from_param reads a CArgObject as a CDataObject)
                         "Structure.from_param(byref) !TypeError: expected S instance instead of pointer to S",
                         "CFUNCTYPE.from_param(byref) !TypeError: expected CFunctionType instance instead of pointer "
                         "to CFunctionType"], r.stdout + r.stderr


def test_from_buffer_shares_only_ctypes_memory(kit, tmp_path, pycache):
    """N6 ticket 16 (plan 1.7): a bytearray (or a view of one) has no raw address in pyJVM, so from_buffer says
    so and points at from_buffer_copy; a read-only source keeps CPython's text; ctypes memory is shared, and since Q1b T8
    an array.array's elements are too (tests/conformance/ctypes_from_buffer_array.py)."""
    r = _run(kit, "frombuf", tmp_path, pycache)
    refused = "!TypeError: pyJVM cannot share the memory of '%s' with ctypes; use from_buffer_copy()"
    readonly = "!TypeError: underlying buffer is not writable"
    assert r.stdout.splitlines() == [
        "bytearray " + refused % "bytearray",
        "bytearray offset " + refused % "bytearray",
        "array.array 1",
        # Since Q2 G2-8 `mmap` exists. from_buffer still refuses it by design (ticket 16: no raw address), so the memory
        # cannot be shown shared here (CPython shares it). Known gap: the refused call leaves a buffer export on the
        # mmap, so close() raises BufferError (CPython: close works, nothing was refused). The program prints the close
        # result first because its `finally` ran before the TypeError was shown.
        "mmap close after the refusal !BufferError: cannot close exported pointers exist",
        "mmap " + refused % "mmap",
        "memoryview of bytearray " + refused % "bytearray",
        "memoryview slice of bytearray " + refused % "bytearray",
        "readonly bytes " + readonly,
        "readonly memoryview " + readonly,
        "readonly view of bytearray " + readonly,
        "too small is checked first !ValueError: Buffer size too small (2 instead of at least 4 bytes)",
        "copy of bytearray 7",
        "copy of array 7",
        "ctypes array shares 9",
        "ctypes char array 0",
    ], r.stdout + r.stderr


def _zip_trees(jar: Path, trees: list[Path]) -> None:
    seen: set[str] = set()
    with zipfile.ZipFile(jar, "w", zipfile.ZIP_DEFLATED) as z:
        for tree in trees:
            for p in sorted(tree.rglob("*")):
                rel = p.relative_to(tree).as_posix()
                if p.is_dir() or rel in seen:
                    continue
                seen.add(rel)
                z.write(p, rel)


def test_import_from_one_jar_with_the_cache(kit, tmp_path, pycache):
    """The runtime in one jar: the helper comes from the extraction cache (PYJVM_NATIVE_CACHE) and ``import ctypes`` works."""
    trees, selfhosted = kit
    cache = tmp_path / "native-cache"
    env = {"PYJVM_NATIVE_CACHE": str(cache), "PYJVM_CTYPES_TRACE": "1"}
    d = _java(str(trees["main"]) + os.pathsep + str(selfhosted), tmp_path, pycache, {"PYJVM_CTYPES_TRACE": "1"})
    assert d.returncode == 0, d.stdout + d.stderr
    assert not cache.exists()
    jar = tmp_path / "app.jar"
    _zip_trees(jar, [trees["main"], selfhosted])
    for _ in range(2):
        r = _java(str(jar), tmp_path, pycache, env)
        assert r.returncode == 0, r.stdout + r.stderr
        assert r.stdout == d.stdout, r.stdout + r.stderr
        trace = [line for line in r.stderr.splitlines() if line.startswith("pyjvm: _ctypes helper ")]
        assert len(trace) == 1 and "abi=1" in trace[0], r.stderr
        path = Path(trace[0][len("pyjvm: _ctypes helper "):].rsplit(" ", 1)[0])
        assert path.is_relative_to(cache) and path.name == LIB_FILE, trace
    assert not list(tmp_path.glob("hs_err*"))
