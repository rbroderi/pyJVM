# SPDX-License-Identifier: GPL-3.0-or-later
"""N6 ctypes ticket 18: threads, native lifetime and stress, through ``ctypes`` itself (pyJVM only).

Each test runs one section of one JVM program under its own timeout:

- ``types``: 16 threads create the same pointer, array and function types at once. The array types and the 3.13
  pointer types come from the package's own caches, which CPython fills in C under the GIL, so every thread must get
  the same object. 3.14+ ``POINTER`` and ``CFUNCTYPE`` are Python code in ``Lib/ctypes`` that can hand two threads two
  types on CPython too: there the rule is no exception, and afterwards the cache holds one of the types handed out.
- ``calls``: 16 threads call ``strlen``, a callback-taking function (the test library's ``apply`` and ``qsort``) and an
  errno-setting function (``use_errno``), each checking its own ``get_errno()``.
- ``loader``: ``LibraryLoader`` and ``CDLL`` attribute caches raced by 16 threads.
- ``gcthread``: callbacks called from new OS threads (``pyjvm_testlib_call_on_thread``) while the main thread runs
  ``gc.collect()`` in a loop.
- ``million``: 1,000,000 short calls with temporaries (``byref``, ``c_char_p(bytes)``), with the live native blocks and
  the heap sampled; after the poll rule of plan 1.8 nothing has grown.
- ``structdrop``: structures holding a callback and a pointer to another structure, dropped; the closure count falls.
- ``keepalive``: a callback the program keeps survives 100 collections and is called from C after each.

The program also runs under CPython (the ``_pyjvm_rawffi`` counters are then skipped), which is how its expectations
were checked. ``PYJVM_CTYPES_STRESS_LOOPS`` (default 1) runs every section that many times, each run under its own
timeout; acceptance is 10 loops. ``PYJVM_CTYPES_STRESS_LOG`` names a file that collects the INFO lines (counts, times).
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

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = sys.platform == "win32"
TAG = ("windows" if WINDOWS else "linux") + "-x86_64"
LIB_FILE = "pyjvm_ffi.dll" if WINDOWS else "libpyjvm_ffi.so"
NATIVE_SUB = Path("pyjvm315", "runtime", "native", TAG)
LOOPS = int(os.environ.get("PYJVM_CTYPES_STRESS_LOOPS") or "1")

pytestmark = pytest.mark.skipif(platform.machine().lower() not in ("amd64", "x86_64"), reason="x86_64 layout only")

PROGRAM = r'''
import gc, os, sys, threading, time
import ctypes
from ctypes import (CDLL, CFUNCTYPE, POINTER, LibraryLoader, Structure, byref, c_char_p, c_int, c_longlong, c_size_t,
                    c_uint64, c_void_p, pointer, sizeof)
try:
    import _pyjvm_rawffi as R   # only the test counters _live_blocks() and _live_closures(); every call goes through ctypes
except ImportError:
    R = None                    # CPython: the counters are pyJVM's

WINDOWS = os.name == "nt"
V313 = sys.version_info < (3, 14)
LIBC_NAME = "ucrtbase" if WINDOWS else "libc.so.6"
NTHREADS = 16
CB = CFUNCTYPE(c_longlong, c_longlong)
CMP = CFUNCTYPE(c_int, POINTER(c_int), POINTER(c_int))

def check(name, ok, detail=""):
    print(("OK " if ok else "FAIL ") + name + ("" if ok else ": " + repr(detail)))
    sys.stdout.flush()

def info(text):
    print("INFO " + text)
    sys.stdout.flush()

UNRAISABLE = []
def hook(args):
    UNRAISABLE.append("%s: %s: %s" % (args.err_msg, type(args.exc_value).__name__, args.exc_value))
sys.unraisablehook = hook

def poll(cond, bound=10.0):
    # plan 1.8: gc.collect() then a 50 ms sleep until the condition holds, bound 10 s
    end = time.monotonic() + bound
    while time.monotonic() < end:
        if cond():
            return True
        gc.collect()
        time.sleep(0.05)
    return cond()

def run_threads(target, n=NTHREADS, limit=240):
    barrier = threading.Barrier(n)
    results = [None] * n
    errors = []
    def body(k):
        try:
            barrier.wait(limit)
            results[k] = target(k)
        except BaseException as e:
            errors.append("thread %d: %s: %s" % (k, type(e).__name__, e))
    threads = []
    for k in range(n):
        threads.append(threading.Thread(target=body, args=(k,), daemon=True))
    for t in threads:
        t.start()
    deadline = time.monotonic() + limit
    for t in threads:
        t.join(max(0.0, deadline - time.monotonic()))
    stuck = 0
    for t in threads:
        if t.is_alive():
            stuck += 1
    if stuck:
        errors.append("%d threads still running after %d s" % (stuck, limit))
    return results, errors

def distinct(objs):
    seen = []
    for o in objs:
        if not any(o is s for s in seen):
            seen.append(o)
    return seen

def one_of(obj, objs):
    return any(obj is o for o in objs)

def testlib(use_errno=False):
    return CDLL(os.environ["T18_TESTLIB"], use_errno=use_errno)

def live_closures():
    return R._live_closures() if R is not None else 0

def live_blocks():
    return R._live_blocks() if R is not None else 0

def heap():
    gc.collect()
    return sys.getallocatedblocks() * 64 if R is not None else 0   # pyJVM: used heap / 64 (SysExtras)

# ---- types: 16 threads create the same types at once --------------------------------------------------------------
def section_types():
    counts = {"pointer": 0, "array": 0, "function": 0}
    for rnd in range(10):
        class S(Structure):
            _fields_ = [("a", c_int), ("b", c_longlong)]
        class Tag(c_int):   # a new argument type each round, so CFUNCTYPE's cache key is new
            pass
        n = 100 + rnd
        def make(k):
            p = POINTER(S)
            arr = S * 3
            iarr = c_int * n
            f = CFUNCTYPE(c_int, Tag)
            pp = POINTER(p)
            s = S(k, -k)
            ps = pointer(s)
            ok = (p(s).contents.a == k and arr(s, s, s)[2].b == -k and len(iarr()) == n and f(lambda x: 7)(Tag(1)) == 7
                  and ps.contents.b == -k and pp(p(s)).contents.contents.a == k and sizeof(arr) == 3 * sizeof(S))
            return p, arr, iarr, f, pp, ok
        results, errors = run_threads(make)
        check("types round %d: no exception" % rnd, not errors, errors)
        if errors:
            continue
        check("types round %d: every type works in its thread" % rnd, all(r[5] for r in results))
        arrays, iarrays = distinct([r[1] for r in results]), distinct([r[2] for r in results])
        check("types round %d: one structure array type" % rnd, len(arrays) == 1 and arrays[0] is S * 3, len(arrays))
        check("types round %d: one int array type" % rnd, len(iarrays) == 1 and iarrays[0] is c_int * n, len(iarrays))
        pointers, functions = distinct([r[0] for r in results]), distinct([r[3] for r in results])
        if V313:   # 3.13: _ctypes.POINTER (C in CPython, so atomic under the GIL)
            check("types round %d: one pointer type" % rnd, len(pointers) == 1 and pointers[0] is POINTER(S), len(pointers))
        else:      # 3.14+: Lib/ctypes POINTER (Python); the type it caches is one of those handed out
            winner = POINTER(S)
            check("types round %d: pointer cache holds one of the types" % rnd,
                  winner is POINTER(S) and winner is S.__pointer_type__ and one_of(winner, pointers), len(pointers))
        winner = CFUNCTYPE(c_int, Tag)
        check("types round %d: function cache holds one of the types" % rnd,
              winner is CFUNCTYPE(c_int, Tag) and one_of(winner, functions), len(functions))
        check("types round %d: pointer to pointer is stable" % rnd, POINTER(POINTER(S)) is POINTER(POINTER(S)))
        counts["pointer"] += len(pointers) - 1
        counts["array"] += len(arrays) + len(iarrays) - 2
        counts["function"] += len(functions) - 1
    info("types: extra types handed out over 10 rounds: %r" % (counts,))

# ---- calls: strlen, callbacks and errno from 16 threads -----------------------------------------------------------
def section_calls():
    libc = CDLL(LIBC_NAME)
    strlen = libc.strlen
    strlen.argtypes = [c_char_p]
    strlen.restype = c_size_t
    qsort = libc.qsort
    qsort.argtypes = [c_void_p, c_size_t, c_size_t, CMP]
    qsort.restype = None
    tl = testlib(use_errno=True)
    apply = tl.pyjvm_testlib_apply
    apply.argtypes = [CB, c_longlong]
    apply.restype = c_longlong
    seterr = tl.pyjvm_testlib_set_errno
    seterr.argtypes = [c_int]
    seterr.restype = None
    M = 1500
    def cmp(a, b):
        return (a[0] > b[0]) - (a[0] < b[0])
    def work(k):
        cb = CB(lambda v: v * 3 + k)
        qcb = CMP(cmp)
        data = []
        for j in range(17):
            data.append(b"x" * j)
        bad = []
        ctypes.set_errno(0)
        for i in range(M):
            j = (i + k) % 17
            if strlen(data[j]) != j:
                bad.append(("strlen", i))
            if apply(cb, i) != i * 3 + k:
                bad.append(("apply", i))
            want = k * 100000 + i + 1
            seterr(want)
            got = ctypes.get_errno()
            if got != want:
                bad.append(("errno", i, want, got))
            if i % 100 == 0:
                arr = (c_int * 7)(5, k, -3, i, 9, -k, 1)
                qsort(arr, 7, sizeof(c_int), qcb)
                if list(arr) != sorted([5, k, -3, i, 9, -k, 1]):
                    bad.append(("qsort", i, list(arr)))
        return bad
    ctypes.set_errno(4242)
    t0 = time.monotonic()
    results, errors = run_threads(work)
    took = time.monotonic() - t0
    check("calls: no exception", not errors, errors)
    check("calls: every result and errno right", not errors and all(r == [] for r in results),
          [r[:3] for r in results if r])
    check("calls: the main thread's errno is its own", ctypes.get_errno() == 4242, ctypes.get_errno())
    info("calls: 16 threads x %d x (strlen, apply, set_errno) + qsort every 100: %.1f s" % (M, took))

# ---- loader: LibraryLoader and CDLL attribute races ---------------------------------------------------------------
def section_loader():
    extra_libs = extra_funcs = 0
    for rnd in range(10):
        ld = LibraryLoader(CDLL)
        def use(k):
            lib = ld[LIBC_NAME]          # LibraryLoader.__getattr__ loads and caches the library on the loader
            f = lib.strlen               # CDLL.__getattr__ makes and caches the function on the library
            g = lib["strlen"]            # __getitem__ makes a new function object each time
            return lib, f, f(b"abc") == 3 and g(b"abcd") == 4 and getattr(lib, "strlen")(b"") == 0
        results, errors = run_threads(use)
        check("loader round %d: no exception" % rnd, not errors, errors)
        if errors:
            continue
        check("loader round %d: every function works" % rnd, all(r[2] for r in results))
        libs, funcs = distinct([r[0] for r in results]), distinct([r[1] for r in results])
        lib = ld[LIBC_NAME]
        check("loader round %d: the loader caches one of the libraries" % rnd,
              lib is ld[LIBC_NAME] and lib is getattr(ld, LIBC_NAME) and one_of(lib, libs), len(libs))
        check("loader round %d: the library caches one function" % rnd,
              lib.strlen is lib.strlen and lib.strlen(b"ab") == 2)
        extra_libs += len(libs) - 1
        extra_funcs += len(funcs) - 1
    info("loader: extra libraries %d, extra function objects %d over 10 rounds" % (extra_libs, extra_funcs))

# ---- gcthread: callbacks from new OS threads while the main thread collects ---------------------------------------
def section_gcthread():
    tl = testlib()
    on_thread = tl.pyjvm_testlib_call_on_thread
    on_thread.argtypes = [CB, c_longlong]
    on_thread.restype = c_longlong
    N, W = 10000, 4
    results = [None] * W
    errors = []
    def work(k):
        try:
            bad = []
            for i in range(N):
                cb = CB(lambda v, i=i: v * 2 + i + k)   # a new closure each call; the last one becomes garbage
                r = on_thread(cb, i)
                if r != 3 * i + k:
                    bad.append((i, r))
            results[k] = bad
        except BaseException as e:
            errors.append("worker %d: %s: %s" % (k, type(e).__name__, e))
    threads = []
    for k in range(W):
        threads.append(threading.Thread(target=work, args=(k,), daemon=True))
    t0 = time.monotonic()
    for t in threads:
        t.start()
    collections = 0
    deadline = t0 + 240
    while any(t.is_alive() for t in threads) and time.monotonic() < deadline:
        gc.collect()
        collections += 1
    took = time.monotonic() - t0
    stuck = sum(1 for t in threads if t.is_alive())
    check("gcthread: workers finished", stuck == 0, stuck)
    check("gcthread: no exception", not errors, errors)
    check("gcthread: every foreign-thread result right", all(r == [] for r in results), [r[:3] for r in results if r])
    check("gcthread: main thread collected while they ran", collections > 0, collections)
    info("gcthread: %d workers x %d foreign-thread callbacks, %d collections: %.1f s" % (W, N, collections, took))

# ---- million: short calls with temporaries ------------------------------------------------------------------------
def section_million():
    iterations = int(os.environ.get("T18_ITERATIONS") or "500000")   # two calls each
    libc = CDLL(LIBC_NAME)
    strlen = libc.strlen
    strlen.argtypes = [c_char_p]
    strlen.restype = c_size_t
    tl = testlib()
    tsum = tl.pyjvm_testlib_sum
    tsum.argtypes = [POINTER(c_int), c_size_t]
    tsum.restype = c_uint64
    for _ in range(2000):   # warm up: types, converters and the JIT
        strlen(c_char_p(b"hello"))
        tsum(byref(c_int(0x01020304)), 4)
    gc.collect()
    poll(lambda: False, 0.5)
    base_blocks, base_heap = live_blocks(), heap()
    samples = []
    bad = 0
    step = max(1, iterations // 10)
    t0 = time.monotonic()
    for i in range(iterations):
        if strlen(c_char_p(b"hello")) != 5:
            bad += 1
        if tsum(byref(c_int(0x01020304)), 4) != 10:
            bad += 1
        if i % step == step - 1:
            samples.append((live_blocks() - base_blocks, heap() - base_heap))
    took = time.monotonic() - t0
    check("million: every result right", bad == 0, bad)
    settled = poll(lambda: live_blocks() <= base_blocks + 100)
    end_blocks, end_heap = live_blocks() - base_blocks, heap() - base_heap
    check("million: no live native blocks left after the poll rule", R is None or settled, (base_blocks, end_blocks))
    check("million: no heap growth after the poll rule", R is None or end_heap < 32 * 1024 * 1024, (end_heap, samples))
    # Growth across the run: the later samples against the first (taken after 10% of the iterations). Every lane and
    # OS measured a flat 0.1-0.3 MB at all samples, so 4 MB is far above noise yet catches a leak of about 8 B per
    # iteration (0.9 x 500000 iterations x 8 B = 3.6 MB), which the absolute 32 MB bound alone would miss below 64 B.
    growth = max(s[1] for s in samples[1:]) - samples[0][1] if len(samples) > 1 else 0
    check("million: heap does not grow across the samples", R is None or growth < 4 * 1024 * 1024, (growth, samples))
    peak = max(s[0] for s in samples)
    info("million: %d calls in %.1f s (%.1f us per call); live blocks over base, peak %d, at the end %d; "
         "heap over base at the samples (MB) %s, at the end %.1f"
         % (2 * iterations, took, took * 1e6 / (2 * iterations), peak, end_blocks,
            [round(s[1] / 1048576, 1) for s in samples], end_heap / 1048576))

# ---- structdrop: a structure holding a callback and a pointer to another structure --------------------------------
class Inner(Structure):
    _fields_ = [("v", c_int)]

class Outer(Structure):
    _fields_ = [("cb", CB), ("p", POINTER(Inner))]

def section_structdrop():
    tl = testlib()
    apply = tl.pyjvm_testlib_apply
    apply.argtypes = [CB, c_longlong]
    apply.restype = c_longlong
    poll(lambda: False, 0.5)
    base = live_closures()
    def one(i):
        o = Outer(CB(lambda v: v + i), pointer(Inner(i)))   # the structure is the only owner of both
        return o
    def work():
        # In a function of its own: pyJVM keeps the last object a frame created reachable until that frame returns
        # (`c = CB(f); del c` leaves its closure live until the function returns), so the drop is measured after it.
        bad = []
        for i in range(1000):
            o = one(i)
            if i % 100 == 0:
                gc.collect()
            if apply(o.cb, 1) != i + 1 or o.cb(2) != i + 2 or o.p.contents.v != i or o.p[0].v != i:
                bad.append(i)
        check("structdrop: every structure's callback and pointer work", not bad, bad[:5])
        held = one(7)
        for _ in range(20):
            gc.collect()
        check("structdrop: the structure keeps its callback and target alive",
              apply(held.cb, 5) == 12 and held.p.contents.v == 7)
        return live_closures() - base
    grown = work()
    fell = poll(lambda: live_closures() <= base)
    check("structdrop: the closure count falls back", R is None or fell, (base, grown, live_closures()))
    info("structdrop: 1000 structures dropped; closures over base before the poll %d, after %d"
         % (grown, live_closures() - base))

# ---- keepalive: a kept callback survives 100 collections ----------------------------------------------------------
def section_keepalive():
    tl = testlib()
    apply = tl.pyjvm_testlib_apply
    apply.argtypes = [CB, c_longlong]
    apply.restype = c_longlong
    on_thread = tl.pyjvm_testlib_call_on_thread
    on_thread.argtypes = [CB, c_longlong]
    on_thread.restype = c_longlong
    base = live_closures()
    keep = CB(lambda v: v * 7 - 1)
    addr = ctypes.cast(keep, c_void_p).value
    bad = []
    for i in range(100):
        gc.collect()
        junk = []                 # garbage between collections
        for j in range(200):
            junk.append(CB(lambda v: v))
        del junk
        if apply(keep, i) != i * 7 - 1 or on_thread(keep, i) != i * 7 - 1:
            bad.append(i)
        if ctypes.cast(keep, c_void_p).value != addr:
            bad.append(("moved", i))
    check("keepalive: 100 collections, called from C after each", not bad, bad[:5])
    check("keepalive: its closure is still live", R is None or live_closures() >= base + 1)
    fell = poll(lambda: live_closures() <= base + 1)
    check("keepalive: the garbage closures were freed", R is None or fell, (base, live_closures()))
    check("keepalive: still callable", apply(keep, 3) == 20)

SECTIONS = {"types": section_types, "calls": section_calls, "loader": section_loader, "gcthread": section_gcthread,
            "million": section_million, "structdrop": section_structdrop, "keepalive": section_keepalive}
start = time.monotonic()
SECTIONS[os.environ["T18_SECTION"]]()
check("no unraisable exception", not UNRAISABLE, UNRAISABLE[:3])
info("section %s took %.1f s" % (os.environ["T18_SECTION"], time.monotonic() - start))
print("DONE")
'''

# Each section's own timeout (seconds) for one JVM run; normal times are in work/n6/ctypes/stress.md.
SECTIONS = {"types": 300, "calls": 300, "loader": 300, "gcthread": 300, "million": 900, "structdrop": 300,
            "keepalive": 300}


def _need_helper(runtime: Path) -> None:
    if not (runtime / NATIVE_SUB / LIB_FILE).is_file():
        if os.environ.get("PYJVM_REQUIRE_RUST") == "1":
            pytest.fail("PYJVM_REQUIRE_RUST=1 but build_runtime did not install the _ctypes helper")
        pytest.skip("the _ctypes helper is not built (no cargo?); set PYJVM_REQUIRE_RUST=1 to make this a failure")


def _testlib(tmp_path_factory) -> Path:
    sys.path.insert(0, str(ROOT / "tools"))
    import native_build
    if native_build.find_cargo() is None:
        if os.environ.get("PYJVM_REQUIRE_RUST") == "1":
            pytest.fail("PYJVM_REQUIRE_RUST=1 but no cargo was found")
        pytest.skip("no cargo found (set PYJVM_REQUIRE_RUST=1 to make this a failure)")
    cache = tmp_path_factory.mktemp("t18-native-cache")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv(native_build.CACHE_ENV, str(cache))
        mp.delenv(native_build.SOURCE_ENV, raising=False)
        return native_build.build("pyjvm-testlib")


@pytest.fixture(scope="module")
def pycache():
    path = os.environ.get("PYJVM_CACHE") or str(Path(tempfile.gettempdir()) / "pyjvm-ctypes-t18-cache")
    Path(path).mkdir(parents=True, exist_ok=True)
    return path


@pytest.fixture(scope="module")
def kit(tmp_path_factory):
    """The program compiled once with the built runtime (and so the helper) copied in, and the test library's path."""
    testlib = _testlib(tmp_path_factory)
    with tempfile.TemporaryDirectory(prefix="pyjvm-ctypes-t18-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        _need_helper(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        src = root / "t18.py"
        src.write_text(PROGRAM, encoding="utf-8")
        out = root / "out"
        compile_file(src, out, "ConformanceMain")
        shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
        yield str(out) + os.pathsep + str(selfhosted), testlib


def _java(cp: str, cwd: Path, pycache: str, env: dict[str, str], timeout: int):
    full = os.environ.copy()
    for key in ("PYJVM_CTYPES_TRACE", "PYJVM_NATIVE_CACHE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "T18_ITERATIONS"):
        full.pop(key, None)
    full.update(env)
    full["PYJVM_CACHE"] = pycache
    full["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    full["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    full["PYTHONIOENCODING"] = "utf-8"
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xmx1g", "-Xss64m", "-Dstdout.encoding=UTF-8",
           "-Dstderr.encoding=UTF-8", "-Dfile.encoding=UTF-8", "-Dsun.jnu.encoding=UTF-8",
           "-XX:ErrorFile=" + str(cwd / "hs_err_%p.log"), "-cp", cp, "ConformanceMain"]
    # A run past its timeout is a failure (subprocess.TimeoutExpired kills the JVM), never a skip.
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, encoding="utf-8", errors="replace", env=full, timeout=timeout)
    assert not list(cwd.glob("hs_err_*.log")), "JVM crash: " + str(list(cwd.glob("hs_err_*.log")))
    return r


@pytest.mark.parametrize("section", list(SECTIONS))
def test_stress(kit, tmp_path, pycache, section):
    cp, testlib = kit
    for loop in range(LOOPS):
        cwd = tmp_path / f"run{loop}"
        cwd.mkdir()
        r = _java(cp, cwd, pycache, {"T18_SECTION": section, "T18_TESTLIB": str(testlib)}, SECTIONS[section])
        lines = r.stdout.splitlines()
        assert r.returncode == 0 and lines and lines[-1] == "DONE", f"loop {loop}:\n" + r.stdout + r.stderr
        fails = [line for line in lines[:-1] if not line.startswith(("OK ", "INFO "))]
        assert not fails, f"loop {loop}:\n" + "\n".join(fails) + "\n" + r.stderr
        log = os.environ.get("PYJVM_CTYPES_STRESS_LOG")
        if log:
            with open(log, "a", encoding="utf-8") as f:
                for line in lines:
                    if line.startswith("INFO "):
                        f.write(f"{reference_version(sys.executable)} {section} loop {loop}: {line[5:]}\n")
