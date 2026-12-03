# SPDX-License-Identifier: GPL-3.0-or-later
"""sqlite3 callback rows that cannot be conformance rows (N6 ticket 7; pyJVM only, vendored library, test hooks on).

* ``close()`` or ``__init__`` from inside a callback raises ``ProgrammingError`` and the connection stays usable
  (CPython 3.13-3.15 crash on the close, so there is no reference output).
* Ownership: 10,000 replacements of one function name leave one context; a failed ``create_collation`` leaves none;
  an aggregate instance whose statement is abandoned mid-way is dropped once the cursor is collected.
* The Cleaner's reset of a collected cursor runs no Python: an abandoned aggregate's ``finalize`` is not called.
* SQLite's background merge threads call the collation between steps: an exception they leave is dropped by the
  cursor's close or the Cleaner's reset, and ``close()`` is allowed while a worker is inside the collation.
* A callback that raises ``RecursionError``.
* SQLite worker threads (``PRAGMA threads=4``, ``cache_size=-256``, 200,000 rows, ``ORDER BY`` and ``CREATE INDEX``): a
  Python collation sorts correctly with calls on other threads; a collation that raises on every call, only on worker
  threads or only on the stepping thread surfaces exactly one exception of the raised type and leaves the connection
  usable with nothing pending (plan 1.6; CPython drops worker-thread exceptions, U14); a collation that hits
  ``RecursionError`` on a worker thread surfaces it.
Each program runs in its own JVM with its own time limit."""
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
from pyjvm315.selfhost import build_selfhosted

WINDOWS = sys.platform == "win32"
NATIVE = Path("pyjvm315", "runtime", "native", ("windows" if WINDOWS else "linux") + "-x86_64",
              "pyjvm_sqlite3.dll" if WINDOWS else "libpyjvm_sqlite3.so")
WITHIN = "ProgrammingError Cannot close the database connection from within a callback"

COMMON = '''
import _sqlite3
import gc
import sqlite3
import sys
import time

def t(label, f):
    try:
        out = "-> " + repr(f())
    except BaseException as e:
        out = "!! %s %s" % (type(e).__name__, e)
    print(label + ": " + out)
    sys.stdout.flush()

def ctxs():
    return _sqlite3._pyjvm_callbacks()[0]

def instances():
    return _sqlite3._pyjvm_callbacks()[1]

def pending():
    return _sqlite3._pyjvm_callbacks()[2]
'''

GENERAL = COMMON + '''
con = sqlite3.connect(":memory:")
con.execute("create table t(a)")
con.executemany("insert into t values (?)", [(i,) for i in range(10)])

def closer():
    try:
        con.close()
    except BaseException as e:
        return "%s %s" % (type(e).__name__, e)
    return "closed"
con.create_function("closer", 0, closer)
t("close in function", lambda: con.execute("select closer()").fetchone()[0])
t("usable after function", lambda: con.execute("select count(*) from t").fetchone())

def reinit():
    try:
        con.__init__(":memory:")
    except BaseException as e:
        return "%s %s" % (type(e).__name__, e)
    return "reinitialised"
con.create_function("reinit", 0, reinit)
t("init in function", lambda: con.execute("select reinit()").fetchone()[0])
t("usable after init", lambda: con.execute("select count(*) from t").fetchone())

closed = []
def closing_collation(a, b):
    if not closed:
        try:
            con.close()
        except BaseException as e:
            closed.append("%s %s" % (type(e).__name__, e))
    return (a > b) - (a < b)
con.create_collation("cc", closing_collation)
t("close in collation", lambda: (con.execute("select a from t order by cast(a as text) collate cc").fetchall()[:2], closed[0]))
progress = []
def closing_progress():
    if not progress:
        try:
            con.close()
        except BaseException as e:
            progress.append("%s %s" % (type(e).__name__, e))
    return 0
con.set_progress_handler(closing_progress, 1)
t("close in progress", lambda: (con.execute("select count(*) from t").fetchone(), progress[0]))
con.set_progress_handler(None, 0)
t("usable at the end", lambda: con.execute("select count(*) from t").fetchone())

base = ctxs()
for i in range(10000):
    con.create_function("same", 1, lambda x, i=i: x + i)
t("replace cycles", lambda: (ctxs() - base, con.execute("select same(1)").fetchone()))
con.create_function("same", 1, None)

con.create_collation("busy", lambda a, b: 0)
cur = con.execute("select a from t")
cur.fetchone()
before = ctxs()
t("failed create_collation", lambda: con.create_collation("busy", lambda a, b: 1))
t("failed create_collation entries", lambda: ctxs() - before)
cur.fetchall()
del cur

import threading
names = set()
finalized = []

class Win:
    def __init__(self):
        names.add(threading.current_thread().name)
        self.s = 0
    def step(self, x):
        names.add(threading.current_thread().name)
        self.s += x
    def inverse(self, x):
        names.add(threading.current_thread().name)
        self.s -= x
    def value(self):
        names.add(threading.current_thread().name)
        return self.s
    def finalize(self):
        names.add(threading.current_thread().name)
        finalized.append(threading.current_thread().name)
        return self.s
con.create_window_function("w", 1, Win)
abandoned = con.execute("select w(a) over (order by a rows between 2 preceding and current row) from t")
t("abandoned first row", abandoned.fetchone)
t("abandoned live instance", lambda: instances() > 0)
del abandoned

def drained():
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        gc.collect()
        if instances() == 0:
            return True
        time.sleep(0.05)
    return instances()
t("abandoned instance dropped", drained)
t("abandoned finalize calls", lambda: finalized)
t("abandoned python threads", lambda: sorted(names))

def rec(*a):
    return rec(*a)
con.create_function("rec", 0, rec)
t("recursion in function", lambda: con.execute("select rec()").fetchone())
seen = []
sys.unraisablehook = lambda u: seen.append(type(u.exc_value).__name__)
sqlite3.enable_callback_tracebacks(True)
t("recursion in function, tracebacks", lambda: (con.execute("select rec()").fetchone(), seen))
t("recursion unraisable", lambda: seen)
sqlite3.enable_callback_tracebacks(False)
con.create_collation("rec", lambda a, b: rec())
t("recursion in collation", lambda: con.execute("select a from t order by cast(a as text) collate rec").fetchall())
t("usable after recursion", lambda: con.execute("select count(*) from t").fetchone())
con.close()
t("contexts after close", lambda: ctxs())
print("done")
'''

WORKERS = COMMON + '''
import os
import shutil
import tempfile
import threading

N = 200000
d = tempfile.mkdtemp(prefix="pyjvm-t7-")
try:
    path = os.path.join(d, "w.db")
    con = sqlite3.connect(path)
    con.execute("pragma threads=4")
    con.execute("pragma cache_size=-256")
    con.execute("create table t(x text)")
    con.execute("with recursive c(i) as (select 1 union all select i+1 from c where i<%d) insert into t select hex(randomblob(16)) from c" % N)
    expected = sorted(r[0] for r in con.execute("select x from t"))
    main = threading.get_ident()
    lock = threading.Lock()
    calls = {"worker": 0, "main": 0}

    def make(when):
        def coll(a, b):
            on_worker = threading.get_ident() != main
            with lock:
                calls["worker" if on_worker else "main"] += 1
            if when(on_worker):
                raise ValueError("raised on a worker" if on_worker else "raised on the stepping thread")
            return (a > b) - (a < b)
        return coll

    def sort():
        return [r[0] for r in con.execute("select x from t order by x collate py").fetchall()]

    def index():
        try:
            con.execute("create index i on t(x collate py)")
            return con.execute("pragma integrity_check").fetchone()[0]
        finally:
            con.execute("drop index if exists i")

    def after():
        return (con.execute("select count(*) from t").fetchone()[0], con.execute("select 1").fetchone()[0])

    con.create_collation("py", make(lambda w: False))
    t("sort correct", lambda: sort() == expected)
    t("index correct", index)
    t("worker calls", lambda: calls["worker"] > 0)
    t("main calls", lambda: calls["main"] > 0)
    for name, when in (("every", lambda w: True), ("workers", lambda w: w), ("stepping", lambda w: not w)):
        con.create_collation("py", make(when))
        for what, f in (("sort", sort), ("index", index)):
            t("%s %s raises" % (name, what), lambda: f() and "no error")
            t("%s %s after" % (name, what), after)

    # SQLite's background merge threads run the collation between steps: an exception they raise after the last step
    # is dropped by the cursor's close (or the Cleaner's reset of a collected cursor), never raised by a later execute
    armed = []
    raised = []
    def late(a, b):
        if armed and threading.get_ident() != main:
            with lock:
                raised.append(1)
            raise ValueError("late worker")
        return (a > b) - (a < b)
    con.create_collation("py", late)

    def between_steps(cur):
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            armed.append(1)
            time.sleep(0.002)
            del armed[:]
            if raised:
                break
            try:
                if cur.fetchone() is None:
                    break
            except ValueError:
                return False   # the worker raised just as the step ran: raised by that step, not left behind
        return bool(raised)

    def stale(drop):
        del raised[:]
        cur = con.execute("select x from t order by x collate py")
        cur.fetchone()
        if not between_steps(cur):
            return "not exercised"
        left = pending()
        if drop:
            del cur
            deadline = time.monotonic() + 10
            while pending() and time.monotonic() < deadline:
                gc.collect()
                time.sleep(0.05)
        else:
            cur.close()
        return (left, pending(), con.execute("select 1").fetchone()[0])
    t("late worker, cursor closed", lambda: stale(False))
    t("late worker, cursor collected", lambda: stale(True))
    t("late worker after", after)

    # close() while a worker thread is inside the collation: allowed; the finalize waits for the worker
    def close_inside():
        con2 = sqlite3.connect(path, check_same_thread=False)
        con2.execute("pragma threads=4")
        con2.execute("pragma cache_size=-256")
        state = {"armed": False, "left": False}
        entered = threading.Event()
        def blocking(a, b):
            if state["armed"] and threading.get_ident() != main and not entered.is_set():
                entered.set()
                time.sleep(2)
                state["left"] = True
            return (a > b) - (a < b)
        con2.create_collation("py", blocking)
        cur2 = con2.execute("select x from t order by x collate py")
        cur2.fetchone()
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            state["armed"] = True
            if entered.wait(0.002):
                break
            state["armed"] = False
            if cur2.fetchone() is None:
                break
        if not entered.is_set():
            con2.close()
            return "not exercised"
        inside = not state["left"]
        t0 = time.monotonic()
        con2.close()
        return ("closed", inside, time.monotonic() - t0 < 10)
    t("close while a worker is inside", close_inside)

    def deep(k):
        return deep(k + 1)
    hit = []
    def recursing(a, b):
        if threading.get_ident() != main and not hit:
            hit.append(1)
            deep(0)
        return (a > b) - (a < b)
    con.create_collation("py", recursing)
    t("worker recursion", lambda: sort() and "no error")
    t("worker recursion hit", lambda: bool(hit))
    t("worker recursion after", after)
    con.close()
    t("contexts after close", lambda: ctxs())
finally:
    shutil.rmtree(d, ignore_errors=True)
print("done")
'''


@pytest.fixture(scope="module")
def jvm():
    with tempfile.TemporaryDirectory(prefix="pyjvm-sqlite3-callbacks-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        if not (runtime / NATIVE).is_file():
            pytest.skip("no vendored SQLite build (tools/vendor_sqlite.py)")

        def run(name: str, program: str, timeout: int):
            out = root / name
            src = root / (name + ".py")
            src.write_text(program, encoding="utf-8")
            compile_file(src, out, "ConformanceMain")
            shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
            env = os.environ.copy()
            for key in ("PYJVM_SQLITE3", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS"):
                env.pop(key, None)
            env["PYJVM_SQLITE3_REQUIRE"] = "vendored"
            env["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
            env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
            env["PYTHONIOENCODING"] = "utf-8"
            cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
                   "-Dpyjvm.sqlite3.test.hooks=1", "-XX:ErrorFile=" + str(root / ("hs_err_" + name + "_%p.log")),
                   "-cp", str(out) + os.pathsep + str(selfhosted), "ConformanceMain"]
            r = subprocess.run(cmd, cwd=root, capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=timeout)
            crashes = sorted(p.name for p in root.iterdir() if p.name.startswith(("hs_err", "replay_pid")))
            assert not crashes, crashes
            assert r.returncode == 0, r.stdout + r.stderr
            assert r.stdout.splitlines()[-1] == "done", r.stdout + r.stderr
            return dict(line.split(": ", 1) for line in r.stdout.splitlines() if ": " in line)

        yield run


@pytest.fixture(scope="module")
def general(jvm):
    return jvm("general", GENERAL, 300)


@pytest.fixture(scope="module")
def workers(jvm):
    return jvm("workers", WORKERS, 900)


@pytest.mark.parametrize("label", ["close in function", "init in function"])
def test_close_within_callback(general, label):
    assert general[label] == "-> " + repr(WITHIN)


@pytest.mark.parametrize("label", ["close in collation", "close in progress"])
def test_close_within_other_callbacks(general, label):
    assert general[label].endswith(repr(WITHIN) + ")"), general[label]


@pytest.mark.parametrize("label", ["usable after function", "usable after init", "usable at the end", "usable after recursion"])
def test_usable_after(general, label):
    assert general[label] == "-> (10,)"


def test_replace_cycles_keep_one_context(general):
    assert general["replace cycles"] == "-> (1, (10000,))"


def test_failed_create_collation_leaves_no_entry(general):
    assert general["failed create_collation"].startswith("!! OperationalError ")
    assert general["failed create_collation entries"] == "-> 0"


def test_abandoned_aggregate_instance_dropped(general):
    assert general["abandoned first row"] == "-> (0,)"
    assert general["abandoned live instance"] == "-> True"
    assert general["abandoned instance dropped"] == "-> True"


def test_abandoned_aggregate_runs_no_python_on_the_cleaner(general):
    # the Cleaner's reset drops the instance without calling finalize (plan 1.8: no Python code on the Cleaner thread)
    assert general["abandoned finalize calls"] == "-> []"
    assert general["abandoned python threads"] == "-> ['MainThread']"


def test_recursion_error(general):
    assert general["recursion in function"] == "!! OperationalError user-defined function raised exception"
    assert general["recursion unraisable"] == "-> ['RecursionError']"
    assert general["recursion in collation"].startswith("!! RecursionError "), general["recursion in collation"]


def test_contexts_forgotten_at_close(general, workers):
    assert general["contexts after close"] == "-> 0"
    assert workers["contexts after close"] == "-> 0"


def exercised(workers):
    if workers["worker calls"] != "-> True":
        pytest.skip("not exercised: no collation call arrived on a SQLite worker thread")


def test_worker_threads_sort_correctly(workers):
    assert workers["sort correct"] == "-> True"
    assert workers["index correct"] == "-> 'ok'"
    exercised(workers)


@pytest.mark.parametrize("mode", ["every", "workers", "stepping"])
@pytest.mark.parametrize("what", ["sort", "index"])
def test_worker_thread_exception_surfaces_once(workers, mode, what):
    exercised(workers)
    if mode == "stepping" and workers["main calls"] != "-> True":
        pytest.skip("not exercised: no collation call on the stepping thread")
    assert workers["%s %s raises" % (mode, what)].startswith("!! ValueError raised on "), workers["%s %s raises" % (mode, what)]
    assert workers["%s %s after" % (mode, what)] == "-> (200000, 1)"


@pytest.mark.parametrize("how", ["closed", "collected"])
def test_late_worker_exception_is_dropped(workers, how):
    exercised(workers)
    row = workers["late worker, cursor " + how]
    if row.startswith("-> 'not exercised"):
        pytest.skip("not exercised: no worker raised between steps")
    # one exception was left pending between steps; the reset dropped it; the next execute succeeds
    assert row == "-> (1, 0, 1)", row
    assert workers["late worker after"] == "-> (200000, 1)"


def test_close_while_worker_inside_collation(workers):
    exercised(workers)
    row = workers["close while a worker is inside"]
    if row == "-> 'not exercised'":
        pytest.skip("not exercised: no worker entered the collation between steps")
    assert row == "-> ('closed', True, True)", row


def test_worker_thread_recursion(workers):
    exercised(workers)
    assert workers["worker recursion hit"] == "-> True"
    assert workers["worker recursion"].startswith("!! RecursionError "), workers["worker recursion"]
    assert workers["worker recursion after"] == "-> (200000, 1)"
