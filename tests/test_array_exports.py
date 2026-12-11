# SPDX-License-Identifier: GPL-3.0-or-later
"""Q1 ticket T4: the export record of ``array.array`` on pyJVM (pyJVM-only rows; the conformance case
``array_export_resize`` holds the rows that match CPython).

- ``helper``: a view made in a function that returned, and never released, stops locking the array once the collector
  has seen it (polled up to 10 s; CPython unlocks at once by reference counting). A live view locks; ``release()``
  unlocks at once; 20000 views made and released one after another leave the array resizable; a released slice of a
  temporary view unlocks once the temporary is collected.
- ``threads``: 8 threads make and release views of one array while a ninth appends under ``try/except BufferError``
  for 2 s: no other exception, and the final length is the number of appends that succeeded.
- ``readers``: 4 threads make a view, read every item and check that the view's length is the array's while it lives,
  against a writer that clears and refills the array for 2 s (a new export and a resize never interleave).
- ``ctypes`` (Q1b T8): 4 threads make ``(c_int * 4).from_buffer(a)`` objects of one array, read and write through them
  and drop them, while a fifth appends under ``try/except BufferError`` for 2 s: no other exception, no crash, every
  shared read sees the array's elements, and the final length is the number of appends that succeeded.
- ``switch`` (Q1b T8 review): a thread writes 1 into every item of a fresh zeroed array (``a[i] = 1`` on 'B' and 'i',
  64-item slice assignments on 'B', 64-item memoryview slice assignments on 'i') while the main thread calls ``from_buffer``
  once, which moves the storage to native memory mid-write; 40 rounds: no write is lost and the shared bytes are the array's.

Each section is one JVM run under its own timeout; the program also runs under CPython, which checks its expectations.
``PYJVM_ARRAY_EXPORTS_LOOPS`` (default 1) repeats every section as that many tests; acceptance is 10.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import cached_build

PROGRAM = r'''
import array, gc, os, threading, time

def check(name, ok, detail=""):
    print(("OK " if ok else "FAIL ") + name + (" " + detail if detail else ""))

def poll(cond, bound=10.0):
    end = time.monotonic() + bound
    while True:
        if cond():
            return True
        if time.monotonic() > end:
            return False
        gc.collect()
        time.sleep(0.05)

def can_append(a):
    try:
        a.append(1)
        return True
    except BufferError:
        return False

def made_in_helper(a):
    m = memoryview(a)
    return len(m)

def section_helper():
    a = array.array("i", [1, 2, 3])
    m = memoryview(a)
    check("a live view locks", not can_append(a))
    check("the array is unchanged", a.tolist() == [1, 2, 3])
    m.release()
    check("release unlocks at once", can_append(a))
    made_in_helper(a)
    check("a view dropped in a helper that returned unlocks after a collection", poll(lambda: can_append(a)))
    for i in range(20000):
        v = memoryview(a)
        v.release()
    check("views made and released in a loop leave it resizable", can_append(a))
    n = len(a)
    with memoryview(a)[1:] as s:   # the parent view is a temporary, never released by name
        check("a slice locks", not can_append(a))
    # the slice's release and the parent's collection unlock (polled: a running frame may still hold the temporary)
    check("the end of with unlocks after a collection", poll(lambda: can_append(a)) and len(a) == n + 1)
    with memoryview(a) as m:
        check("a view locks", not can_append(a))
    check("the end of with of a named view unlocks at once", can_append(a) and len(a) == n + 2)

def section_threads():
    a = array.array("i")
    stop = threading.Event()
    errors = []
    done = [0]

    def viewer():
        try:
            while not stop.is_set():
                m = memoryview(a)
                m.release()
                time.sleep(0.001)   # gaps with no view, so that some appends succeed
        except BaseException as e:
            errors.append("viewer " + repr(e))

    def appender():
        end = time.monotonic() + 2.0
        try:
            while time.monotonic() < end:
                try:
                    a.append(1)
                    done[0] += 1
                except BufferError:
                    pass
        except BaseException as e:
            errors.append("appender " + repr(e))

    viewers = [threading.Thread(target=viewer) for _ in range(8)]
    for t in viewers:
        t.start()
    ap = threading.Thread(target=appender)
    ap.start()
    ap.join(60)
    stop.set()
    for t in viewers:
        t.join(60)
    check("threads ended", not ap.is_alive() and not any(t.is_alive() for t in viewers))
    check("no exception but BufferError", not errors, "; ".join(errors[:3]))
    check("final length is the successful appends", len(a) == done[0], "%d %d" % (len(a), done[0]))
    print("INFO appended", done[0])
    check("resizable after the threads", can_append(a))

def section_readers():
    a = array.array("i", range(64))
    stop = threading.Event()
    errors = []
    counts = {"reads": 0, "clears": 0}

    def reader():
        try:
            while not stop.is_set():
                m = memoryview(a)
                try:
                    n = len(m)
                    s = 0
                    for i in range(n):
                        s += m[i]
                    if len(m) != len(a) or n != len(a):
                        errors.append("reader: view length %d, array length %d" % (n, len(a)))
                    counts["reads"] += 1
                finally:
                    m.release()
        except BaseException as e:
            errors.append("reader " + repr(e))

    def writer():
        end = time.monotonic() + 2.0
        try:
            while time.monotonic() < end:
                try:
                    a.clear()
                    counts["clears"] += 1
                    a.extend(range(64))
                except BufferError:
                    pass
        except BaseException as e:
            errors.append("writer " + repr(e))

    readers = [threading.Thread(target=reader) for _ in range(4)]
    for t in readers:
        t.start()
    w = threading.Thread(target=writer)
    w.start()
    w.join(60)
    stop.set()
    for t in readers:
        t.join(60)
    check("threads ended", not w.is_alive() and not any(t.is_alive() for t in readers))
    check("a view's length is the array's while it lives", not errors, "; ".join(errors[:3]))
    print("INFO reads", counts["reads"], "clears", counts["clears"])

def section_ctypes():
    import ctypes
    a = array.array("i", [7, 7, 7, 7])
    stop = threading.Event()
    errors = []
    done = [0]
    made = [0]

    def sharer():
        try:
            while not stop.is_set():
                x = (ctypes.c_int * 4).from_buffer(a)
                if list(x) != [7, 7, 7, 7]:
                    errors.append("sharer read %r" % (list(x),))
                x[0] = 7   # a write through the shared memory, which must still be the array's
                made[0] += 1
                del x
                time.sleep(0.001)
        except BaseException as e:
            errors.append("sharer " + repr(e))

    def appender():
        end = time.monotonic() + 2.0
        try:
            while time.monotonic() < end:
                try:
                    a.append(1)
                    done[0] += 1
                except BufferError:
                    pass
        except BaseException as e:
            errors.append("appender " + repr(e))

    sharers = [threading.Thread(target=sharer) for _ in range(4)]
    for t in sharers:
        t.start()
    ap = threading.Thread(target=appender)
    ap.start()
    ap.join(60)
    stop.set()
    for t in sharers:
        t.join(60)
    check("threads ended", not ap.is_alive() and not any(t.is_alive() for t in sharers))
    check("no exception but BufferError", not errors, "; ".join(errors[:3]))
    check("final length is the successful appends", len(a) == 4 + done[0], "%d %d" % (len(a), done[0]))
    check("the elements", a[:4].tolist() == [7, 7, 7, 7] and a.count(1) == done[0])
    print("INFO appended", done[0], "shared", made[0])
    check("resizable after the threads", poll(lambda: can_append(a)))

def section_switch():
    import ctypes
    lost = []
    for rnd in range(40):
        code, n, how = [("B", 256 * 1024, "item"), ("i", 64 * 1024, "item"), ("B", 256 * 1024, "slice"),
                        ("i", 64 * 1024, "view")][rnd % 4]
        a = array.array(code, bytes(n * array.array(code).itemsize))
        started = threading.Event()

        def writer():
            started.set()
            if how == "item":
                for i in range(n):
                    a[i] = 1
            elif how == "slice":
                one = array.array(code, [1] * 64)
                for i in range(0, n, 64):
                    a[i:i + 64] = one
            else:
                one = array.array(code, [1] * 64)
                with memoryview(a) as m:
                    for i in range(0, n, 64):
                        m[i:i + 64] = one

        w = threading.Thread(target=writer)
        w.start()
        started.wait()
        x = (ctypes.c_ubyte * (n * a.itemsize)).from_buffer(a)   # the one switch to native storage, mid-write
        w.join(60)
        missing = n - a.count(1)
        if w.is_alive() or missing:
            lost.append("round %d %s/%s: %d items lost" % (rnd, code, how, missing))
        elif bytes(x) != a.tobytes():
            lost.append("round %d: shared bytes differ" % rnd)
        del x
    check("no write lost to the switch to native storage", not lost, "; ".join(lost[:3]))

{"helper": section_helper, "threads": section_threads, "readers": section_readers,
 "ctypes": section_ctypes, "switch": section_switch}[os.environ["T4_SECTION"]]()
print("DONE")
'''

SECTIONS = {"helper": 100, "threads": 100, "readers": 100, "ctypes": 100, "switch": 200}
LOOPS = int(os.environ.get("PYJVM_ARRAY_EXPORTS_LOOPS") or "1")
ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def kit():
    """The program compiled once, with the runtime copied in (the keyed build of PYJVM_BUILD_CACHE when it is set)."""
    with tempfile.TemporaryDirectory(prefix="pyjvm-array-exports-") as td:
        root = Path(td)
        out = root / "out"
        src = root / "t4.py"
        src.write_text(PROGRAM, encoding="utf-8")
        compile_file(src, out, "ConformanceMain")
        keyed = os.environ.get("PYJVM_BUILD_CACHE")
        if keyed:
            runtime, _ = cached_build(Path(keyed), False)
            shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
        else:
            build_runtime(out)
        yield str(out)


def _java(cp: str, cwd: Path, section: str, timeout: int):
    env = os.environ.copy()
    for key in ("JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS"):
        env.pop(key, None)
    env["T4_SECTION"] = section
    env["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    env["PYJVM_HOME"] = str(ROOT)   # imports compile through the host Python backend (no self-hosted compiler needed)
    env["PYJVM_PYTHON"] = sys.executable
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-XX:ErrorFile=" + str(cwd / "hs_err_%p.log"), "-cp", cp, "ConformanceMain"]
    # A run past its timeout is a failure (subprocess.TimeoutExpired kills the JVM), never a skip.
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=timeout)
    assert not list(cwd.glob("hs_err_*.log")), "JVM crash: " + str(list(cwd.glob("hs_err_*.log")))
    return r


@pytest.mark.parametrize("loop", range(LOOPS))
@pytest.mark.parametrize("section", list(SECTIONS))
def test_array_exports(kit, tmp_path, section, loop):
    r = _java(kit, tmp_path, section, SECTIONS[section])
    lines = r.stdout.splitlines()
    assert r.returncode == 0 and lines and lines[-1] == "DONE", r.stdout + r.stderr
    fails = [line for line in lines[:-1] if not line.startswith(("OK ", "INFO "))]
    assert not fails, "\n".join(fails) + "\n" + r.stderr
