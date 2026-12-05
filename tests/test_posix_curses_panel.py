# SPDX-License-Identifier: GPL-3.0-or-later
"""The lifetime of panels and the loader of pyJVM's ``_curses_panel`` (N6 curses plan 1.8 and Q6, ticket 7; pyJVM only,
no CPython comparison; Linux only).

- A panel nobody refers to any more leaves the stack once the collector has run: it is ``del_panel``ed by the Cleaner, or
  at once by the next ``top_panel()`` / ``above()`` walk that meets its cleared entry. The conformance case keeps every
  panel referenced (CPython removes a dropped panel at once, pyJVM at the next collection: plan Q6). Here the polling rule
  of plan 1.8 applies (``gc.collect()``, then 50 ms, at most 10 s). The program evaluates no expression on a panel
  before it drops it (``P.top_panel() is p2`` in any frame leaves a compiled temporary that keeps the panel alive).
- ``del_panel`` runs exactly once per panel (a test-only system property makes each one print a line), and before the
  ``delwin`` of the panel's window: a panel keeps its window object alive, the window is freed only after the panel.
- 1,000 short-lived panels, each with its own window, and a panel that is its own user object are freed the same way.
- With the panel library missing or without the panel functions, ``import _curses_panel`` is an ImportError with
  ``name='_curses_panel'`` (a test-only system property replaces the library name) and the import can be tried again.

Each child runs through ``tools/pty_run.py``: a private pseudo-terminal (master and slave opened with ``O_NOCTTY``, so
the runner never gains a terminal), the child in its own session with the slave as its controlling terminal. The JVM
runs under ``/bin/sh`` on that pty, which prints ``stty -g`` before the JVM starts and after it exited. No signal is
sent. Every run has a timeout and is checked for a JVM crash log; files live in a temporary directory removed at the end."""
from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import build_selfhosted

pytestmark = pytest.mark.skipif(sys.platform != "linux" or platform.machine().lower() not in ("amd64", "x86_64"),
                                reason="the system ncursesw and libpanelw are bound on Linux x86-64 only")

LIFETIME = '''
import gc
import sys
import time
import weakref
import _curses
import _curses_panel as P


def wait(pred, what):
    end = time.monotonic() + 10
    while not pred():
        if time.monotonic() > end:
            print("TIMEOUT", what, flush=True)
            sys.exit(2)
        gc.collect()
        time.sleep(0.05)


def settle():
    for _ in range(20):
        gc.collect()
        time.sleep(0.05)


scr = _curses.initscr()
# phase 1: a panel nobody refers to leaves the stack; its window is still ours and stays
w1 = _curses.newwin(3, 5, 0, 0)
w2 = _curses.newwin(3, 5, 1, 1)
p1 = P.new_panel(w1)
p2 = P.new_panel(w2)
del p2
wait(lambda: P.top_panel() is p1, "dropped panel")
w2.addstr(0, 0, "w2 usable")
print("phase1 done", w2.instr(0, 0, 9), flush=True)
# phase 2: the panel alone keeps its window alive; the window is freed after the panel
w = _curses.newwin(4, 6, 2, 2)
p = P.new_panel(w)
rw = weakref.ref(w)
del w
settle()
print("window kept", rw() is not None, flush=True)
p.window().addstr(0, 0, "kept")
print("kept text", p.window().instr(0, 0, 4), flush=True)
del p
wait(lambda: rw() is None, "window")
settle()
print("phase2 done", flush=True)
# phase 3: a thousand panels with their windows, dropped as they come
for k in range(1000):
    w = _curses.newwin(2, 3, k % 20, k % 70)
    q = P.new_panel(w)
    if k % 100 == 99:
        gc.collect()
del w, q
wait(lambda: P.top_panel() is p1, "many panels")
settle()
print("phase3 done", flush=True)
# phase 4: a panel that is its own user object
c = P.new_panel(_curses.newwin(2, 2, 0, 0))
c.set_userptr(c)
c.set_userptr([c, c])
print("userptr", c.userptr() is not None, flush=True)
del c
wait(lambda: P.top_panel() is p1, "self userptr")
settle()
print("phase4 done", flush=True)
_curses.endwin()
'''

IMPORT = '''
import sys
try:
    import _curses_panel
except ImportError as e:
    print("first", type(e).__name__, e.name, e, flush=True)
try:
    import _curses_panel
except ImportError as e:
    print("second", type(e).__name__, e.name, flush=True)
print("module absent", "_curses_panel" in sys.modules, flush=True)
print("alive", flush=True)
'''

CLEAN_KEYS = ("PYJVM_CURSES_TRACE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "TERMINFO", "TERMINFO_DIRS", "LINES", "COLUMNS")
FREE = "-Dpyjvm.test.curses.free=1"
PANEL_LIB = "-Dpyjvm.test.curses.panellib="


@pytest.fixture(scope="module")
def kit():
    """The runtime, the self-hosted compiler and the compiled programs, in a temporary directory."""
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-panel-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        progs = {}
        for prog, text in (("lifetime", LIFETIME), ("import", IMPORT)):
            src = root / f"{prog}.py"
            src.write_text(text, encoding="utf-8")
            out = root / "progs" / prog
            compile_file(src, out, "ConformanceMain")
            shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
            progs[prog] = out
        yield {"selfhosted": selfhosted, "progs": progs}


@pytest.fixture
def work():
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-panel-run-") as td:
        yield Path(td)


def _pty_run_module():
    path = Path(__file__).resolve().parent.parent / "tools" / "pty_run.py"
    spec = importlib.util.spec_from_file_location("pyjvm_tools_pty_run", path)
    module = importlib.util.module_from_spec(spec)
    # dataclasses (with "from __future__ import annotations", 3.13 and 3.14) look the module up in sys.modules
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


PTY_RUN = _pty_run_module() if os.name == "posix" else None

WRAP = ('echo "STTY-BEFORE $(stty -g)"; "$@"; rc=$?; echo "STTY-AFTER $(stty -g)"; exit $rc')


def _run(kit, work: Path, prog: str, java_opts=(), timeout=300):
    env = os.environ.copy()
    for key in CLEAN_KEYS:
        env.pop(key, None)
    env["TERM"] = "xterm"
    env["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = ["/bin/sh", "-c", WRAP, "sh",
           "java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-XX:ErrorFile=" + str(work / "hs_err_%p.log"), *java_opts,
           "-cp", str(kit["progs"][prog]) + os.pathsep + str(kit["selfhosted"]), "ConformanceMain"]
    res = PTY_RUN.run(cmd, timeout=timeout, log=str(work / "pty.log"), env=env, cwd=str(work))
    out = res.output.decode("utf-8", "replace").replace("\r", "")
    assert not res.timed_out, out
    crashes = list(work.glob("hs_err*"))
    if crashes:
        head = "\n".join(crashes[0].read_text(errors="replace").splitlines()[:60])
        raise AssertionError("JVM crash log in %s\n%s\npty output:\n%s" % (work, head, out[-1500:]))
    states = {}
    lines = []
    for line in out.splitlines():
        for key in ("STTY-BEFORE ", "STTY-AFTER "):
            if key in line:
                states[key.strip()] = line.split(key, 1)[1].strip()
                break
        else:
            lines.append(line)
    assert set(states) == {"STTY-BEFORE", "STTY-AFTER"}, out
    return res.returncode, "\n".join(lines), states["STTY-BEFORE"], states["STTY-AFTER"]


def _events(out: str):
    """The trace lines of the two Cleaners and the markers of the program, in output order."""
    events = []
    for line in out.splitlines():
        if "pyjvm: _curses_panel del_panel " in line:
            events.append(("del_panel", line.split("del_panel ", 1)[1].split()[0]))
        elif "pyjvm: _curses delwin " in line:
            events.append(("delwin", line.split("delwin ", 1)[1].split()[1]))
        else:
            for marker in ("phase1 done", "phase2 done", "phase3 done", "phase4 done"):
                if marker in line:
                    events.append(("mark", marker.split()[0]))
    return events


def test_dropped_panels_are_freed_once_and_before_their_windows(kit, work):
    rc, out, before, after = _run(kit, work, "lifetime", java_opts=(FREE,))
    assert rc == 0, out
    assert "TIMEOUT" not in out, out
    for marker in ("phase1 done b'w2 us'", "window kept True", "kept text b'kept'", "phase2 done",
                   "phase3 done", "userptr True", "phase4 done"):
        assert marker in out, out
    events = _events(out)
    # one del_panel per dropped panel: p2, the phase-2 panel, 1000 of phase 3, the self-referring one; p1 stays
    deleted = [rc_ for kind, rc_ in events if kind == "del_panel"]
    assert deleted == ["rc=0"] * 1003, (len(deleted), out[-3000:])
    # a window is freed only after its panel: at every point there are at least as many del_panel as delwin lines
    seen = {"del_panel": 0, "delwin": 0}
    for kind, _ in events:
        if kind in seen:
            seen[kind] += 1
            assert seen["delwin"] <= seen["del_panel"], (events[:40], out[-3000:])
    # phase 2 in particular: its del_panel comes before its delwin
    start = events.index(("mark", "phase1"))
    stop = events.index(("mark", "phase2"))
    phase2 = [kind for kind, _ in events[start + 1:stop]]
    assert phase2 == ["del_panel", "delwin"], (phase2, out[-3000:])
    # the windows of the 1000 panels and of the last one are freed too (the Cleaner may still be running at the end)
    assert seen["delwin"] >= 1000, (seen, out[-3000:])
    assert before == after


def test_missing_panel_library_is_an_import_error_and_can_be_tried_again(kit, work):
    rc, out, before, after = _run(kit, work, "import", java_opts=(PANEL_LIB + "libnosuchpanel.so.9",))
    assert rc == 0, out
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    first = next(line for line in lines if line.startswith("first "))
    assert first.startswith("first ImportError _curses_panel _curses_panel: cannot load libnosuchpanel.so.9 ("), out
    assert first.endswith("); install the package that provides it (Debian/Ubuntu: libncursesw6)"), out
    assert "second ImportError _curses_panel" in lines, out
    assert "module absent False" in lines and "alive" in lines, out
    assert before == after


def test_a_library_without_the_panel_functions_is_an_import_error(kit, work):
    rc, out, before, after = _run(kit, work, "import", java_opts=(PANEL_LIB + "libncursesw.so.6",))
    assert rc == 0, out
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    assert "first ImportError _curses_panel _curses_panel: libncursesw.so.6 has no function new_panel" in lines, out
    assert "second ImportError _curses_panel" in lines, out
    assert "alive" in lines, out
    assert before == after
