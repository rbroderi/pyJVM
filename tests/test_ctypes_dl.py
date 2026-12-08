# SPDX-License-Identifier: GPL-3.0-or-later
"""Library loading in ``_pyjvm_rawffi`` and ``sys.dllhandle`` (N6 ctypes plan 1.5, 1.9 B6, 1.10 G7 and C2; ticket 6;
pyJVM only).

``dlopen`` / ``LoadLibrary`` (by name, by an absolute path with a space and non-ASCII characters, the mode and flags
honoured, a missing library, a file that is not a library), ``dlsym`` (by name, by ordinal on Windows, a missing symbol),
``dlclose`` / ``FreeLibrary``, ``dlopen(None)``, ``kernel32`` by name, ``get_libc``, the ``CDLL`` classes and
``alt.CDLL.fromhandle`` (a borrowed library; ticket 7 adds ``getfunc`` to the ``alt`` classes, ``ptr`` to the raw one),
``dllist`` on Linux (3.14 and later only in CPython; here always), ``FormatError`` and ``check_HRESULT`` on Windows, ``sys.dllhandle`` and the two ``nt``
constants, and which classes load. Programs are compiled once per module and run on the 3.15 lane; one smoke program runs
on each other lane found.

Needs the helper in the built runtime (``build_runtime`` installs it with cargo): skipped without it, unless
``PYJVM_REQUIRE_RUST=1`` (then it fails)."""
from __future__ import annotations

import os
import platform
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

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = sys.platform == "win32"
TAG = ("windows" if WINDOWS else "linux") + "-x86_64"
LIB_FILE = "pyjvm_ffi.dll" if WINDOWS else "libpyjvm_ffi.so"
NATIVE_SUB = Path("pyjvm315", "runtime", "native", TAG)
ODD_DIR = "d é \U0001F600 x"            # a space, a non-ASCII character, a non-BMP character
ODD_LIB = "t6 é." + ("dll" if WINDOWS else "so")
HELPER_NAMES = ["abi", "type", "struct_type", "struct_type_free", "cif_new", "cif_free", "call", "errno_get",
                "errno_set", "lasterror_get", "lasterror_set", "closure_new", "closure_free", "alloc", "free",
                "memmove_addr", "memset_addr"]

pytestmark = pytest.mark.skipif(platform.machine().lower() not in ("amd64", "x86_64"), reason="x86_64 layout only")


COMMON_HEAD = ["names", "by name", "dlsym"]
COMMON_MID = ["by path", "path symbol"]
COMMON_TAIL = ["threads", "get_libc", "raw missing", "alt CDLL", "alt missing", "alt by handle", "CDLL missing library", "no ptr",
               "fromhandle", "fromhandle missing", "fromhandle getfunc no ptr", "fromhandle from int only",
               "handle survives the borrowed object"]
EXPECTED = (
    COMMON_HEAD + ["kernel32 case", "load name type", "copy exists", "flags honoured", "kernel32 with flags"] + COMMON_MID
    + ["ordinals", "ordinal missing", "ordinal masked", "name type", "missing library", "missing long name", "not a library",
       "missing symbol", "symbol name errors"] + COMMON_TAIL
    + ["WinDLL", "free once, still loaded", "FreeLibrary returns None", "FreeLibrary arguments", "FormatError", "FormatError unknown",
       "check_HRESULT", "check_HRESULT fails", "nt constants", "dllhandle", "dllhandle is the JVM", "dllhandle has no Py_ names",
       "RTLD constants"]
    if WINDOWS else
    COMMON_HEAD + ["name type", "main program", "RTLD_DEFAULT", "copy exists", "noload before"] + COMMON_MID
    + ["mode honoured", "ordinal refused", "missing library", "not a library", "missing symbol", "symbol name errors"] + COMMON_TAIL[:-1]
    + ["fresh before", "handle survives the borrowed object", "closed only by dlclose"]
    + ["dllist", "dllist arguments", "still loaded after one close", "loaded", "dlclose unloads", "no dllhandle", "RTLD constants"]
)


def _main_program() -> str:
    head = f"WINDOWS = {WINDOWS!r}\nHELPER_NAMES = {['pyjvm_ffi_' + n for n in HELPER_NAMES]!r}\n"
    return head + MAIN_BODY


MAIN_BODY = r'''
import gc, os, sys, threading
import _pyjvm_rawffi as R

HERE = os.environ["T6_COPY"]          # a copy of the helper library in a directory with odd characters
TEXT = os.environ["T6_TEXT"]          # a text file that is not a library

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

alt = R.alt
CDLL, ACDLL = R.CDLL, alt.CDLL
sysname = "kernel32" if WINDOWS else "libc.so.6"


def sym(handle, name):
    """The address of a symbol (or ordinal) through a borrowed library object: the only lookup that exists on both OSes."""
    return ACDLL.fromhandle(handle).getaddressindll(name)


# the surface
check("names", all(hasattr(R, n) for n in ("CDLL", "get_libc", "alt")) and hasattr(R, "dlsym") == (not WINDOWS)
      and hasattr(R, "LoadLibrary") == WINDOWS and hasattr(R, "FreeLibrary") == WINDOWS
      and hasattr(R, "FormatError") == WINDOWS and hasattr(R, "check_HRESULT") == WINDOWS
      and hasattr(R, "dlopen") == (not WINDOWS) and hasattr(R, "dlclose") == (not WINDOWS)
      and hasattr(R, "dllist") == (not WINDOWS) and hasattr(alt, "WinDLL") == WINDOWS
      and hasattr(alt, "get_libc") and hasattr(alt.CDLL, "fromhandle"))
opener = R.LoadLibrary if WINDOWS else R.dlopen
closer = R.FreeLibrary if WINDOWS else R.dlclose

# a library by name: an int handle, and the same library is the same handle
h = opener(sysname)
check("by name", type(h) is int and h != 0 and opener(sysname) == h, h)
check("dlsym", type(sym(h, "GetCurrentProcessId" if WINDOWS else "strlen")) is int
      and sym(h, "GetCurrentProcessId" if WINDOWS else "strlen") != 0)
if WINDOWS:
    check("kernel32 case", opener("KERNEL32.DLL") == h and opener("kernel32.dll") == h)
    check("load name type", raises(lambda: R.LoadLibrary(5), TypeError, "LoadLibrary() argument 1 must be str, not int") is True
          and raises(lambda: R.LoadLibrary(None), TypeError) is True
          and raises(lambda: R.LoadLibrary("a\0b"), ValueError, "embedded null character") is True)
else:
    check("name type", raises(lambda: R.dlopen(5, 0), TypeError, "expected str, bytes or os.PathLike object, not int") is True
          and raises(lambda: R.dlopen("a\0b", 0), ValueError) is True and R.dlopen(b"libc.so.6", 0) == h)

# the main program
if not WINDOWS:
    m = R.dlopen(None, 0)
    check("main program", type(m) is int and m != 0 and R.dlsym(m, "strlen") == R.dlsym(h, "strlen"))
    check("RTLD_DEFAULT", R.dlsym(0, "strlen") == R.dlsym(h, "strlen"))

# by an absolute path with odd characters
p = os.path.join(HERE, "d é \U0001F600 x", "t6 é." + ("dll" if WINDOWS else "so"))
check("copy exists", os.path.isfile(p), p)
p2 = os.path.join(HERE, "d é \U0001F600 x", "t6b é." + ("dll" if WINDOWS else "so"))   # loaded only for the mode / unload checks
if WINDOWS:
    d2 = R.LoadLibrary(p2, 0x2)          # LOAD_LIBRARY_AS_DATAFILE: the low bit of the handle marks it
    check("flags honoured", d2 & 3 == 1, d2)
    R.FreeLibrary(d2)
    check("kernel32 with flags", R.LoadLibrary("kernel32", 0x800) == h)  # LOAD_LIBRARY_SEARCH_SYSTEM32
else:
    check("noload before", raises(lambda: R.dlopen(p2, R.RTLD_NOLOAD), OSError) is True)
c = opener(p)
check("by path", type(c) is int and c != 0 and c != h)
a1 = sym(c, "pyjvm_ffi_abi")
check("path symbol", a1 != 0 and opener(p) == c)
if not WINDOWS:
    check("mode honoured", R.dlopen(p, R.RTLD_NOLOAD) == c and R.dlopen(p, R.RTLD_LAZY | R.RTLD_NOLOAD) == c)

# ordinals (Windows) and names
if WINDOWS:
    byname = {sym(c, n) for n in HELPER_NAMES}
    byord = {sym(c, i) for i in range(1, len(HELPER_NAMES) + 1)}
    check("ordinals", byname == byord and len(byname) > 1, (len(byname), len(byord)))
    e = raises(lambda: sym(c, 5000), ValueError)
    check("ordinal missing", e is True, e)
    # CPython masks: PyLong_AsUnsignedLongMask(obj) & 0xFFFF, so 65537 and -65535 are ordinal 1, 70000 is 4464, -1 is 0xFFFF
    check("ordinal masked", sym(c, 65537) == sym(c, 1) and sym(c, -65535) == sym(c, 1) and sym(c, 2 ** 64 + 3) == sym(c, 3)
          and sym(c, 65536 * 7 + 17) == sym(c, 17) and raises(lambda: sym(c, 70000), ValueError) is True
          and raises(lambda: sym(c, -1), ValueError) is True and raises(lambda: sym(c, 0), ValueError) is True)
    check("name type", raises(lambda: sym(c, 1.5), TypeError, "function name must be string or integer") is True)
else:
    check("ordinal refused", raises(lambda: R.dlsym(c, 1), TypeError) is True)

# a missing library
if WINDOWS:
    msg = "Could not find module 'no_such_lib_xyz_12345' (or one of its dependencies). Try using the full path with constructor syntax."
    try:
        R.LoadLibrary("no_such_lib_xyz_12345")
    except FileNotFoundError as e:
        check("missing library", e.args == (msg,) and e.errno is None and e.winerror is None and e.filename is None, (e.args, e.errno))
    else:
        check("missing library", False, "no exception")
    longname = "x" * 600
    try:
        R.LoadLibrary(longname)
    except FileNotFoundError as e:
        check("missing long name", e.args == ("Could not find module '" + "x" * 500 + "' (or one of its dependencies). "
                                              "Try using the full path with constructor syntax.",), e.args)
    else:
        check("missing long name", False, "no exception")
    try:
        R.LoadLibrary(TEXT)
    except OSError as e:
        check("not a library", type(e) is OSError and e.winerror == 193 and e.errno == 8 and e.args[0] == 8, (type(e), e.args))
    else:
        check("not a library", False, "no exception")
else:
    try:
        R.dlopen("no_such_lib_xyz_12345", 0)
    except OSError as e:
        check("missing library", type(e) is OSError and e.args == ("no_such_lib_xyz_12345: cannot open shared object file: No such file or directory",)
              and e.errno is None, e.args)
    else:
        check("missing library", False, "no exception")
    try:
        R.dlopen(TEXT, 0)
    except OSError as e:
        check("not a library", str(e).startswith(TEXT + ": ") and "file too short" in str(e), str(e))
    else:
        check("not a library", False, "no exception")

# a missing symbol
if WINDOWS:
    check("missing symbol", raises(lambda: sym(h, "NoSuchFunctionXyz"), ValueError, "No symbol NoSuchFunctionXyz found in library <handle 0x%x>" % h) is True)
else:
    try:
        R.dlsym(h, "no_such_function_xyz")
    except OSError as e:
        check("missing symbol", type(e) is OSError and "undefined symbol: no_such_function_xyz" in str(e), str(e))
    else:
        check("missing symbol", False, "no exception")
check("symbol name errors", raises(lambda: sym(h, "a\0b"), ValueError, "embedded null character") is True)

# dlerror is read on the failing thread: texts never cross between threads
bad = []
def worker(i):
    for j in range(150):
        n = "no_such_lib_%d_%d" % (i, j)
        try:
            (R.LoadLibrary if WINDOWS else (lambda x: R.dlopen(x, 0)))(n)
        except OSError as e:
            if n not in str(e):
                bad.append((n, str(e)))
        else:
            bad.append((n, "no exception"))
ts = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
for t in ts: t.start()
for t in ts: t.join()
check("threads", not bad, bad[:3])

# the C library, the CDLL classes
libc = R.get_libc()
check("get_libc", type(libc) is CDLL and libc.getaddressindll("memmove") != 0 and libc.getaddressindll("strlen") != 0
      and type(alt.get_libc()) is ACDLL and alt.get_libc().getaddressindll("memmove") != 0)
check("raw missing", raises(lambda: libc.getaddressindll("no_such_function_xyz"), ValueError, "Cannot find symbol no_such_function_xyz") is True)
lib = ACDLL(sysname)
check("alt CDLL", type(int(lib)) is int and int(lib) == h and lib.getidentifier() == h
      and lib.getaddressindll("GetCurrentProcessId" if WINDOWS else "strlen") == sym(h, "GetCurrentProcessId" if WINDOWS else "strlen"))
check("alt missing", raises(lambda: lib.getaddressindll("no_such_function_xyz"), ValueError,
                            "No symbol no_such_function_xyz found in library " + sysname) is True)
check("alt by handle", int(ACDLL("ignored", -1, h)) == h)
check("CDLL missing library", raises(lambda: CDLL("no_such_lib_xyz_12345"), OSError) is True)
# ticket 7 added getfunc to the alt classes and ptr to the raw CDLL; neither crosses over
check("no ptr", not hasattr(lib, "ptr") and callable(lib.getfunc) and callable(libc.ptr) and not hasattr(libc, "getfunc"))

# fromhandle: a borrowed library
b = ACDLL.fromhandle(h)
check("fromhandle", type(b) is ACDLL and int(b) == h and b.getaddressindll("GetCurrentProcessId" if WINDOWS else "strlen") == sym(h, "GetCurrentProcessId" if WINDOWS else "strlen"))
check("fromhandle missing", raises(lambda: b.getaddressindll("no_such_function_xyz"), ValueError) is True)
check("fromhandle getfunc no ptr", callable(b.getfunc) and not hasattr(b, "ptr"))   # ticket 7 added getfunc to the alt classes
check("fromhandle from int only", raises(lambda: ACDLL.fromhandle("x"), TypeError) is True)
del b
p3 = os.path.join(HERE, "d é \U0001F600 x", "t6c é." + ("dll" if WINDOWS else "so"))     # a library no other check loads
if not WINDOWS:
    check("fresh before", raises(lambda: R.dlopen(p3, R.RTLD_NOLOAD), OSError) is True)
h3 = opener(p3)
b3 = ACDLL.fromhandle(h3)
addr3 = b3.getaddressindll("pyjvm_ffi_abi")
del b3
for _ in range(5):
    gc.collect()
again = None if WINDOWS else R.dlopen(p3, R.RTLD_NOLOAD)        # RTLD_NOLOAD takes a reference of its own
check("handle survives the borrowed object", sym(h3, "pyjvm_ffi_abi") == addr3 and addr3 != 0 and (WINDOWS or again == h3))
if not WINDOWS:
    R.dlclose(again)
    R.dlclose(h3)
    check("closed only by dlclose", raises(lambda: R.dlopen(p3, R.RTLD_NOLOAD), OSError) is True)
else:
    R.FreeLibrary(h3)
if WINDOWS:
    check("WinDLL", type(alt.WinDLL("kernel32")) is alt.WinDLL and alt.WinDLL.fromhandle(h).getaddressindll("GetCurrentProcessId") != 0)

# unloading
if WINDOWS:
    c2 = R.LoadLibrary(p)
    R.FreeLibrary(c2)
    check("free once, still loaded", c2 == c and sym(c, "pyjvm_ffi_abi") == a1)
    check("FreeLibrary returns None", R.FreeLibrary(R.LoadLibrary(p2)) is None)
    check("FreeLibrary arguments", raises(lambda: R.FreeLibrary("x"), TypeError) is True)
else:
    names = R.dllist()
    check("dllist", type(names) is list and all(type(n) is str for n in names) and names[0] == ""
          and any("libc.so" in n for n in names) and p in names, names[:3])
    check("dllist arguments", raises(lambda: R.dllist(1), TypeError) is True)
    c2 = R.dlopen(p, 0)
    R.dlclose(c2)
    check("still loaded after one close", R.dlsym(c, "pyjvm_ffi_abi") == a1)
    c3 = R.dlopen(p2, 0)
    check("loaded", R.dlsym(c3, "pyjvm_ffi_abi") != 0 and p2 in R.dllist())
    R.dlclose(c3)
    check("dlclose unloads", raises(lambda: R.dlopen(p2, R.RTLD_NOLOAD), OSError) is True and p2 not in R.dllist())

# FormatError, check_HRESULT, the nt constants, sys.dllhandle
if WINDOWS:
    import nt
    check("FormatError", R.FormatError(5) == "Access is denied." and R.FormatError(code=2) == "The system cannot find the file specified."
          and isinstance(R.FormatError(), str) and R.FormatError(0) == R.FormatError())
    check("FormatError unknown", R.FormatError(0x7FFFFFF0) == "<no description>")
    check("check_HRESULT", R.check_HRESULT(0) == 0 and R.check_HRESULT(5) == 5)
    try:
        R.check_HRESULT(-2147467259)
    except OSError as e:
        check("check_HRESULT fails", e.args == (22, "Unspecified error", None, -2147467259, None) and e.winerror == -2147467259, e.args)
    else:
        check("check_HRESULT fails", False, "no exception")
    check("nt constants", nt._LOAD_LIBRARY_SEARCH_DEFAULT_DIRS == 0x1000 and nt._LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR == 0x100)
    d = sys.dllhandle
    check("dllhandle", type(d) is int and d != 0)
    check("dllhandle is the JVM", ACDLL.fromhandle(d).getaddressindll("JNI_CreateJavaVM") != 0)
    check("dllhandle has no Py_ names", raises(lambda: ACDLL.fromhandle(d).getaddressindll("Py_GetVersion"), ValueError) is True)
    check("RTLD constants", R.RTLD_LOCAL == 0 and R.RTLD_GLOBAL == 0)
else:
    check("no dllhandle", not hasattr(sys, "dllhandle"))
    check("RTLD constants", (R.RTLD_LAZY, R.RTLD_NOW, R.RTLD_GLOBAL, R.RTLD_LOCAL, R.RTLD_NODELETE, R.RTLD_NOLOAD) == (1, 2, 256, 0, 4096, 4))
print("DONE")
'''

NO_IMPORT = '''
import sys
print("before", "_pyjvm_rawffi" in sys.modules, type(getattr(sys, "dllhandle", None)).__name__)
'''

SMOKE = '''
import os, sys
import _pyjvm_rawffi as R
n = "kernel32" if os.name == "nt" else "libc.so.6"
h = R.alt.CDLL(n)
print("smoke", sys.version_info[:2] >= (3, 13), int(h) != 0,
      h.getaddressindll("GetCurrentProcessId" if os.name == "nt" else "strlen") != 0)
'''
SMOKE_OUT = "smoke True True True"


def _need_helper(runtime: Path) -> None:
    if not (runtime / NATIVE_SUB / LIB_FILE).is_file():
        if os.environ.get("PYJVM_REQUIRE_RUST") == "1":
            pytest.fail("PYJVM_REQUIRE_RUST=1 but build_runtime did not install the _ctypes helper")
        pytest.skip("the _ctypes helper is not built (no cargo?); set PYJVM_REQUIRE_RUST=1 to make this a failure")


@pytest.fixture(scope="module")
def kit():
    """The programs, compiled once, each in its own tree with the built runtime (and so the helper) copied in."""
    with tempfile.TemporaryDirectory(prefix="pyjvm-ctypes-dl-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        _need_helper(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        trees = {}
        for prog, text in (("main", _main_program()), ("noimport", NO_IMPORT), ("smoke", SMOKE)):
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
    for key in ("PYJVM_CTYPES_TRACE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS"):
        full.pop(key, None)
    full.update(env or {})
    full["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(python_exe)
    full["PYJVM_STDLIB"] = (os.environ.get("PYJVM_STDLIB") if python_exe == sys.executable else None) \
        or reference_stdlib(python_exe)
    full["PYTHONIOENCODING"] = "utf-8"
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-Dfile.encoding=UTF-8", "-Dsun.jnu.encoding=UTF-8",
           "-XX:ErrorFile=" + str(tmp_path / "hs_err_%p.log"), *java_opts,
           "-cp", str(trees[prog]) + os.pathsep + str(selfhosted), "ConformanceMain"]
    r = subprocess.run(cmd, cwd=tmp_path, capture_output=True, encoding="utf-8", errors="replace", env=full, timeout=300)
    assert not list(tmp_path.glob("hs_err_*.log")), "JVM crash: " + str(list(tmp_path.glob("hs_err_*.log")))
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def _odd_copy(kit, tmp_path: Path) -> dict[str, str]:
    """A copy of the helper under a directory with odd characters, and a text file that is not a library."""
    copy = tmp_path / "copy"
    (copy / ODD_DIR).mkdir(parents=True)
    for name in (ODD_LIB, ODD_LIB.replace("t6 ", "t6b "), ODD_LIB.replace("t6 ", "t6c ")):
        shutil.copyfile(kit[0]["main"] / NATIVE_SUB / LIB_FILE, copy / ODD_DIR / name)
    text = tmp_path / "not_a_library.txt"
    text.write_text("this is not a library\n", encoding="utf-8")
    return {"T6_COPY": str(copy), "T6_TEXT": str(text)}


def test_main_program(kit, tmp_path):
    """Everything on the 3.15 lane, with the class-load log."""
    r = _run(kit, "main", tmp_path, _odd_copy(kit, tmp_path), java_opts=("-Xlog:class+load:file=classload.log",))
    lines = r.stdout.splitlines()
    assert lines and lines[-1] == "DONE", r.stdout + r.stderr
    fails = [line for line in lines if not line.startswith("OK ") and line != "DONE"]
    assert not fails, "\n".join(fails)
    assert [line[3:] for line in lines if line.startswith("OK ")] == EXPECTED
    log = (tmp_path / "classload.log").read_text(encoding="utf-8", errors="replace")
    assert "pyjvm315.runtime.CtypesDl " in log
    if WINDOWS:   # PosixModule itself is shared by both OSes; the FFM classes must never load on Windows
        assert "pyjvm315.runtime.PosixNative " not in log and "pyjvm315.runtime.PosixFds " not in log
        assert "pyjvm315.runtime.PosixCtypes" not in log and "pyjvm315.runtime.WindowsCtypesDl " in log
    else:
        assert "pyjvm315.runtime.Windows" not in log and "pyjvm315.runtime.PosixCtypesDl " in log


def test_dllhandle_without_ctypes(kit, tmp_path):
    """``sys.dllhandle`` exists on Windows only, is set when sys is built, and loads no ctypes class."""
    r = _run(kit, "noimport", tmp_path, java_opts=("-Xlog:class+load:file=classload.log",))
    assert r.stdout.split() == ["before", "False", "int" if WINDOWS else "NoneType"], r.stdout + r.stderr
    log = (tmp_path / "classload.log").read_text(encoding="utf-8", errors="replace")
    assert "pyjvm315.runtime.ImportSupport " in log        # the log covers the runtime
    # CtypesSource loads at startup (importNative asks it about every native import, as test_ctypes_pyjvm allows); no other Ctypes* class
    loaded = {w for line in log.splitlines() for w in line.split() if w.startswith("pyjvm315.runtime.Ctypes")}
    assert loaded <= {"pyjvm315.runtime.CtypesSource"}, loaded
    assert "pyjvm315.runtime.WindowsCtypesDl" not in log
    assert "pyjvm315.runtime.PosixCtypesDl" not in log
    if WINDOWS:
        assert "pyjvm315.runtime.WindowsNative " in log
    else:
        assert "pyjvm315.runtime.Windows" not in log


def test_no_errno_or_last_error_calls_for_ctypes():
    """Plan 1.10 C2: the loader never calls GetLastError / SetLastError / errno accessors of its own."""
    banned = ("SetLastError(", "GetLastError(", "_errno(", "__errno_location(", "\"_errno\"", "\"__errno_location\"",
              "captureCallState", "PosixNative.errno(", "PosixNative.fn(")
    for name in ("CtypesDl", "PosixCtypesDl", "WindowsCtypesDl"):
        text = (ROOT / "runtime" / "pyjvm315" / "runtime" / f"{name}.java").read_text(encoding="utf-8")
        hits = [b for b in banned if b in text]
        assert not hits, f"{name}.java: {hits}"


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
