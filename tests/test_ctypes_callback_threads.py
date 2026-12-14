# SPDX-License-Identifier: GPL-3.0-or-later
"""Q1c C1: ctypes callbacks and the multi-threaded flag (``SyncSupport.MT``), through compiled programs (pyJVM only).

- ``flag``: the flag stays false after ``import ctypes``, after loading a library and calling C, and after making a
  function pointer from an address; it is true after the first ``CFUNCTYPE(...)(python_callable)``.
- ``sync``: a callback called synchronously by C (``qsort``) from module level, from a ``_thread`` thread and nested
  inside a callback on a C thread leaves that thread's state alone: ``sys._current_frames()``,
  ``traceback.extract_stack()`` and ``sys.gettrace()`` still work afterwards (the foreign-thread cleanup never runs on
  the main thread or on a ``_thread`` thread, and only at the outermost callback of a C thread).
- ``many``: 200 C threads each run one callback (every other one raises) and end; afterwards no frame stack of theirs is
  left (``_pyjvm_rawffi._thread_states()``) and ``len(sys._current_frames())`` is 1.

Threads are made with ``CreateThread`` (Windows) or ``pthread_create`` (Linux); every callback stays referenced until
its thread has been joined.
"""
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

WINDOWS = sys.platform == "win32"
TAG = ("windows" if WINDOWS else "linux") + "-x86_64"
LIB_FILE = "pyjvm_ffi.dll" if WINDOWS else "libpyjvm_ffi.so"
NATIVE_SUB = Path("pyjvm315", "runtime", "native", TAG)

pytestmark = pytest.mark.skipif(platform.machine().lower() not in ("amd64", "x86_64"), reason="x86_64 layout only")

PROGRAM = r'''
import os, sys
import _pyjvm_rawffi as R

def check(name, ok, detail=""):
    print(("OK " if ok else "FAIL ") + name + ("" if ok else ": " + repr(detail)))
    sys.stdout.flush()

SECTION = os.environ["C1_SECTION"]
if SECTION == "flag":
    check("flag: false at start", R._multi_threaded() is False)
import ctypes
from ctypes import CDLL, CFUNCTYPE, POINTER, byref, c_char_p, c_int, c_size_t, c_uint32, c_ulong, c_void_p, cast, sizeof
import threading, traceback, _thread

NT = os.name == "nt"
if NT:
    from ctypes import WINFUNCTYPE, WinDLL
    k32 = WinDLL("kernel32")
    PROTO = WINFUNCTYPE(c_uint32, c_void_p)
    k32.CreateThread.restype = c_void_p
    k32.CreateThread.argtypes = [c_void_p, c_size_t, PROTO, c_void_p, c_uint32, c_void_p]
    k32.WaitForSingleObject.restype = c_uint32
    k32.WaitForSingleObject.argtypes = [c_void_p, c_uint32]
    k32.CloseHandle.argtypes = [c_void_p]
    crt = CDLL("msvcrt")

    def start(cb):
        h = k32.CreateThread(None, 0, cb, None, 0, None)
        assert h, "CreateThread failed"
        return h

    def join(h):
        r = k32.WaitForSingleObject(h, 30000)
        k32.CloseHandle(h)
        return r == 0
else:
    crt = CDLL(None)
    PROTO = CFUNCTYPE(c_void_p, c_void_p)
    crt.pthread_create.restype = c_int
    crt.pthread_create.argtypes = [POINTER(c_ulong), c_void_p, PROTO, c_void_p]
    crt.pthread_join.restype = c_int
    crt.pthread_join.argtypes = [c_ulong, c_void_p]

    def start(cb):
        tid = c_ulong()
        rc = crt.pthread_create(byref(tid), None, cb, None)
        assert rc == 0, "pthread_create failed %d" % rc
        return tid

    def join(tid):
        return crt.pthread_join(tid, None) == 0

CMP = CFUNCTYPE(c_int, POINTER(c_int), POINTER(c_int))
crt.qsort.restype = None

def qsort(values, hook=None):
    def cmp(a, b):
        if hook is not None:
            hook()
        return (a[0] > b[0]) - (a[0] < b[0])
    cb = CMP(cmp)
    arr = (c_int * len(values))(*values)
    crt.qsort(arr, len(arr), sizeof(c_int), cb)
    return list(arr)

UNRAISABLE = []
sys.unraisablehook = lambda args: UNRAISABLE.append(type(args.exc_value).__name__)

def tracer(frame, event, arg):
    return None

def section_flag():
    check("flag: false after import ctypes", R._multi_threaded() is False)
    crt.strlen.restype = c_size_t
    crt.strlen.argtypes = [c_char_p]
    check("flag: C call works", crt.strlen(b"abc") == 3)
    if NT:
        k32.GetCurrentThreadId.restype = c_uint32
        check("flag: WinDLL call works", k32.GetCurrentThreadId() != 0)
    check("flag: false after loading libraries and calling C", R._multi_threaded() is False)
    addr = cast(crt.strlen, c_void_p).value
    f = CFUNCTYPE(c_size_t, c_char_p)(addr)
    check("flag: function pointer from an address works", f(b"abcd") == 4)
    check("flag: false after CFUNCTYPE(...)(address)", R._multi_threaded() is False)
    check("flag: no Python thread was started", threading.active_count() == 1)
    cb = CFUNCTYPE(c_int)(lambda: 7)
    check("flag: true after the first CFUNCTYPE(...)(callable)", R._multi_threaded() is True)
    check("flag: the callback works", cb() == 7)
    del cb
    check("flag: still true after the callback is dropped", R._multi_threaded() is True)

def poll(cond, bound=10.0):
    import time
    end = time.monotonic() + bound
    while not cond() and time.monotonic() < end:
        time.sleep(0.01)
    return cond()

def frames_ok(where, caller):
    """The calling thread's frames: frames_ok itself, then caller."""
    me = threading.get_ident()
    frames = sys._current_frames()
    check(where + ": sys._current_frames() has this thread", me in frames, sorted(frames))
    names = []
    f = frames.get(me)
    while f is not None and len(names) < 2:
        names.append(f.f_code.co_name)
        f = f.f_back
    check(where + ": its innermost frames", names == ["frames_ok", caller], names)
    stack = [s.name for s in traceback.extract_stack()]
    check(where + ": traceback.extract_stack()", stack[-2:] == [caller, "frames_ok"], stack)
    check(where + ": sys.gettrace() kept", sys.gettrace() is tracer, sys.gettrace())

def section_sync():
    base = R._thread_states()
    check("module: qsort at module level", MODULE_SORTED == [1, 2, 3], MODULE_SORTED)
    check("module: the callback saw the module frame", bool(MODULE_SEEN) and set(MODULE_SEEN) == {"<module>"},
          MODULE_SEEN)
    sys.settrace(tracer)
    check("main: qsort in a function", qsort([6, 4, 5]) == [4, 5, 6])
    frames_ok("main", "section_sync")
    sys.settrace(None)
    check("main: no thread state left or made", R._thread_states() == base, (base, R._thread_states()))

    done = _thread.allocate_lock()
    done.acquire()
    def body():
        try:
            sys.settrace(tracer)
            check("_thread: qsort", qsort([5, 4, 6]) == [4, 5, 6])
            frames_ok("_thread", "body")
            sys.settrace(None)
        finally:
            done.release()
    _thread.start_new_thread(body, ())
    check("_thread: finished", done.acquire(timeout=60))

    seen = {}
    def outer(arg):
        try:
            sys.settrace(tracer)
            seen["sorted"] = qsort([9, 7, 8])
            me = threading.get_ident()
            seen["frames"] = me in sys._current_frames() and sys._current_frames()[me].f_code.co_name == "outer"
            seen["stack"] = traceback.extract_stack()[-1].name
            seen["trace"] = sys.gettrace() is tracer
            sys.settrace(None)
        except BaseException as e:
            seen["err"] = repr(e)
        return 0
    cb = PROTO(outer)
    h = start(cb)
    check("C thread: joined", join(h))
    del cb
    check("C thread: no error", "err" not in seen, seen.get("err"))
    check("C thread: nested qsort", seen.get("sorted") == [7, 8, 9], seen)
    check("C thread: frames after the nested callback", seen.get("frames") is True, seen)
    check("C thread: extract_stack after the nested callback", seen.get("stack") == "outer", seen)
    check("C thread: gettrace after the nested callback", seen.get("trace") is True, seen)
    # the _thread thread drops its own state just after it released the lock
    check("C thread: its state is gone after the join", poll(lambda: R._thread_states() == base),
          (base, R._thread_states()))

def section_many():
    base = R._thread_states()
    ran = []
    def body(arg):
        ran.append(sys._getframe().f_code.co_name)
        if len(ran) % 2 == 0:
            raise ValueError("every other callback raises")
        return 0
    bad = 0
    for i in range(200):
        cb = PROTO(body)
        h = start(cb)
        if not join(h):
            bad += 1
        del cb
    check("many: every thread joined", bad == 0, bad)
    check("many: 200 callbacks ran", len(ran) == 200 and set(ran) == {"body"}, len(ran))
    check("many: every other one raised (unraisable)", UNRAISABLE == ["ValueError"] * 100, UNRAISABLE[:3])
    check("many: no thread state left", R._thread_states() == base, (base, R._thread_states()))
    check("many: len(sys._current_frames()) is 1", len(sys._current_frames()) == 1, len(sys._current_frames()))

if SECTION == "sync":   # a synchronous callback from module-level code of the main thread
    MODULE_SEEN = []
    sys.settrace(tracer)
    MODULE_SORTED = qsort([3, 1, 2], lambda: MODULE_SEEN.append(traceback.extract_stack()[0].name))
    frames_ok("module", "<module>")
    sys.settrace(None)
{"flag": section_flag, "sync": section_sync, "many": section_many}[SECTION]()
print("DONE")
'''

SECTIONS = ["flag", "sync", "many"]


@pytest.fixture(scope="module")
def pycache():
    path = os.environ.get("PYJVM_CACHE") or str(Path(tempfile.gettempdir()) / "pyjvm-ctypes-c1-cache")
    Path(path).mkdir(parents=True, exist_ok=True)
    return path


@pytest.fixture(scope="module")
def kit():
    """The program compiled once, with the built runtime (and so the ctypes helper) copied in."""
    with tempfile.TemporaryDirectory(prefix="pyjvm-ctypes-c1-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        if not (runtime / NATIVE_SUB / LIB_FILE).is_file():
            if os.environ.get("PYJVM_REQUIRE_RUST") == "1":
                pytest.fail("PYJVM_REQUIRE_RUST=1 but build_runtime did not install the _ctypes helper")
            pytest.skip("the _ctypes helper is not built (no cargo?); set PYJVM_REQUIRE_RUST=1 to make this a failure")
        selfhosted = build_selfhosted(root / "selfhosted")
        src = root / "c1.py"
        src.write_text(PROGRAM, encoding="utf-8")
        out = root / "out"
        compile_file(src, out, "ConformanceMain")
        shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
        yield str(out) + os.pathsep + str(selfhosted)


@pytest.mark.parametrize("section", SECTIONS)
def test_section(kit, tmp_path, pycache, section):
    env = os.environ.copy()
    for key in ("PYJVM_CTYPES_TRACE", "PYJVM_NATIVE_CACHE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS"):
        env.pop(key, None)
    env["C1_SECTION"] = section
    env["PYJVM_CACHE"] = pycache
    env["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xmx1g", "-Xss64m", "-Dstdout.encoding=UTF-8",
           "-Dstderr.encoding=UTF-8", "-Dfile.encoding=UTF-8", "-Dsun.jnu.encoding=UTF-8",
           "-XX:ErrorFile=" + str(tmp_path / "hs_err_%p.log"), "-cp", kit, "ConformanceMain"]
    r = subprocess.run(cmd, cwd=tmp_path, capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=240)
    assert not list(tmp_path.glob("hs_err_*.log")), "JVM crash: " + str(list(tmp_path.glob("hs_err_*.log")))
    lines = r.stdout.splitlines()
    assert r.returncode == 0 and lines and lines[-1] == "DONE", r.stdout + r.stderr
    fails = [line for line in lines[:-1] if not line.startswith("OK ")]
    assert not fails, "\n".join(fails) + "\n" + r.stderr
