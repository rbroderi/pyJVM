# SPDX-License-Identifier: GPL-3.0-or-later
"""The screen's start and end and the windows' lifetime under pyJVM's ``_curses`` (N6 curses plan 1.6 and 1.8, ticket 3;
pyJVM only, no CPython comparison; Linux only).

- ``initscr`` with an unusable ``TERM`` raises ``_curses.error: setupterm: could not find terminal`` (pyJVM's pre-check;
  ncurses' own ``initscr`` would exit the process) and the program goes on.
- After ``initscr``, an uncaught exception and ``sys.exit`` leave the pty's termios state as it was before the program
  started (the shutdown step of 1.8 runs ``endwin`` after the ``atexit`` callbacks). ``os._exit`` runs no shutdown step,
  so there the state stays changed: the control that shows the comparison can fail.
- Sub-windows dropped before their parent and after it are freed by the Cleaner, each once, every child before its
  parent (a test-only system property makes each ``delwin`` print one line); a weak reference to each window object is
  polled with the rule of 1.8 (``gc.collect()``, then 50 ms, at most 10 s). 10,000 short-lived windows run to the end,
  and 300 full-screen windows dropped without any ``gc.collect()`` do too.

Each child runs through ``tools/pty_run.py``: a private pseudo-terminal (master and slave opened with ``O_NOCTTY``, so
the runner never gains a terminal), the child in its own session with the slave as its controlling terminal. The JVM
runs under ``/bin/sh`` on that pty, which prints ``stty -g`` before the JVM starts and after it exited. No signal is
sent. Every run has a timeout; files live in a temporary directory removed at the end."""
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
                                reason="the system ncursesw is bound on Linux x86-64 only")

BADTERM = '''
import _curses
try:
    _curses.initscr()
except _curses.error as e:
    print("error", e)
else:
    print("no error")
try:
    _curses.newwin(1, 1)
except _curses.error as e:
    print("after", e)
print("alive")
'''

EXITS = '''
import atexit
import os
import sys
import _curses
scr = _curses.initscr()
scr.addstr(0, 0, "hello")
scr.refresh()
atexit.register(lambda: os.write(2, b"atexit callback ran\\n"))
how = os.environ["CURSES_CORE_HOW"]
if how == "raise":
    raise RuntimeError("boom")
if how == "exit":
    sys.exit(5)
if how == "os_exit":
    os._exit(6)
'''

LIFETIME = '''
import gc
import sys
import time
import weakref
import _curses


def wait(ref, what):
    end = time.monotonic() + 10
    while ref() is not None:
        if time.monotonic() > end:
            print("TIMEOUT", what)
            sys.exit(2)
        gc.collect()
        time.sleep(0.05)


def settle():
    for _ in range(20):
        gc.collect()
        time.sleep(0.05)


scr = _curses.initscr()
# children first: derwin of a subwin of a newwin, each dropped and collected before the next
w = _curses.newwin(6, 20, 1, 1)
s = w.subwin(3, 5, 2, 2)
d = s.derwin(1, 2, 1, 1)
d.addstr(0, 0, "d")
rw, rs, rd = weakref.ref(w), weakref.ref(s), weakref.ref(d)
del d
wait(rd, "derwin")
del s
wait(rs, "subwin")
w.addstr(0, 0, "still usable")
del w
wait(rw, "newwin")
settle()
print("phase1 done", flush=True)
# parent first: the sub-window keeps its parent object; both go together
p = _curses.newpad(10, 40)
sp = p.subpad(3, 5, 1, 1)
w = _curses.newwin(6, 20, 1, 1)
s = w.subwin(3, 5, 2, 2)
rp, rw = weakref.ref(p), weakref.ref(w)
del p, w
settle()
print("parents kept", rp() is not None, rw() is not None, flush=True)
sp.addstr(0, 0, "x")
s.addstr(0, 0, "y")
print("children read", sp.instr(0, 0, 1), s.instr(0, 0, 1), flush=True)
rsp, rs = weakref.ref(sp), weakref.ref(s)
del sp, s
for r, what in ((rsp, "subpad"), (rs, "subwin2"), (rp, "pad"), (rw, "newwin2")):
    wait(r, what)
settle()
print("phase2 done", flush=True)
_curses.endwin()
'''

MANY = '''
import gc
import _curses
scr = _curses.initscr()
n = 0
for k in range(10000):
    w = _curses.newwin(2, 3, k % 20, k % 70)
    w.addstr(0, 0, "ab")
    if k % 3 == 0:
        s = w.derwin(1, 2, 0, 0)   # addch into a window's last cell returns ERR (the cursor cannot advance)
        s.addch(0, 0, "z")
    n += 1
    if k % 1000 == 999:
        gc.collect()
_curses.endwin()
print("made", n)
'''

NOGC = '''
import _curses
scr = _curses.initscr()
size = None
for k in range(300):
    w = _curses.newwin(0, 0)
    w.addstr(k % 24, 0, "full screen %d" % k)
    d = w.derwin(2, 10, 1, 1)
    d.addstr(0, 0, "d")
    w.noutrefresh()
    size = w.getmaxyx()
_curses.doupdate()
_curses.endwin()
print("made", k + 1, size)
'''

CLEAN_KEYS = ("PYJVM_CURSES_TRACE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "TERMINFO", "TERMINFO_DIRS", "LINES", "COLUMNS")


@pytest.fixture(scope="module")
def kit():
    """The runtime, the self-hosted compiler and the compiled programs, in a temporary directory."""
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-core-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        progs = {}
        for prog, text in (("badterm", BADTERM), ("exits", EXITS), ("lifetime", LIFETIME), ("many", MANY),
                           ("nogc", NOGC)):
            src = root / f"{prog}.py"
            src.write_text(text, encoding="utf-8")
            out = root / "progs" / prog
            compile_file(src, out, "ConformanceMain")
            shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
            progs[prog] = out
        yield {"selfhosted": selfhosted, "progs": progs}


@pytest.fixture
def work():
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-run-") as td:
        yield Path(td)


def _pty_run_module():
    """tools/pty_run.py (N6 curses ticket 0), loaded by path: the child gets the pty slave as its controlling terminal."""
    path = Path(__file__).resolve().parent.parent / "tools" / "pty_run.py"
    spec = importlib.util.spec_from_file_location("pyjvm_tools_pty_run", path)
    module = importlib.util.module_from_spec(spec)
    # registered first: on 3.13 / 3.14 @dataclass looks its module up in sys.modules (None otherwise)
    sys.modules.setdefault(spec.name, module)
    spec.loader.exec_module(module)
    return module


PTY_RUN = _pty_run_module() if os.name == "posix" else None

# The JVM runs under /bin/sh on the same pty, so the terminal state can be read on that pty before the JVM starts and
# after it exited (pty_run closes its master when it returns): `stty -g` prints iflag:oflag:cflag:lflag:cc... in hex.
WRAP = ('echo "STTY-BEFORE $(stty -g)"; "$@"; rc=$?; echo "STTY-AFTER $(stty -g)"; exit $rc')


def _run(kit, work: Path, prog: str, env_extra=None, java_opts=(), timeout=240):
    env = os.environ.copy()
    for key in CLEAN_KEYS:
        env.pop(key, None)
    env["TERM"] = "xterm"
    env.update(env_extra or {})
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
    assert not list(work.glob("hs_err*")), "JVM crash log in " + str(work)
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


def _echo_on(state: str) -> bool:
    import termios

    return bool(int(state.split(":")[3], 16) & termios.ECHO)


def test_bad_term_raises_and_the_program_goes_on(kit, work):
    rc, out, before, after = _run(kit, work, "badterm", env_extra={"TERM": "no-such-term"})
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    assert rc == 0, out
    assert lines == ["error setupterm: could not find terminal", "after must call initscr() first", "alive"], out
    assert before == after


@pytest.mark.parametrize("how, status, marker", [("raise", 1, "RuntimeError: boom"), ("exit", 5, None)])
def test_exit_paths_restore_the_terminal(kit, work, how, status, marker):
    rc, out, before, after = _run(kit, work, "exits", env_extra={"CURSES_CORE_HOW": how})
    assert rc == status, out
    assert "atexit callback ran" in out, out
    if marker:
        assert marker in out, out
    assert _echo_on(before), "the fresh pty echoes"
    assert before == after, (before, after, out)


def test_os_exit_runs_no_shutdown_step(kit, work):
    """The control: os._exit halts the JVM without the step, so initscr's terminal modes stay (ECHO off)."""
    rc, out, before, after = _run(kit, work, "exits", env_extra={"CURSES_CORE_HOW": "os_exit"})
    assert rc == 6, out
    assert "atexit callback ran" not in out, out
    assert before != after
    assert not _echo_on(after)


def test_sub_windows_are_freed_children_first(kit, work):
    rc, out, _, _ = _run(kit, work, "lifetime", java_opts=("-Dpyjvm.test.curses.free=1",))
    assert rc == 0, out
    assert "TIMEOUT" not in out, out
    for marker in ("phase1 done", "parents kept True True", "children read b'x' b'y'", "phase2 done"):
        assert marker in out, out
    frees = [line.split("delwin ", 1)[1].split()[:2] for line in out.splitlines() if "pyjvm: _curses delwin " in line]
    first = out.split("phase1 done", 1)[0]
    phase1 = [line.split("delwin ", 1)[1].split()[:2] for line in first.splitlines() if "pyjvm: _curses delwin " in line]
    # phase 1 frees the derwin, the subwin, then the newwin, one at a time; each delwin succeeds
    assert phase1 == [["sub", "rc=0"], ["sub", "rc=0"], ["top", "rc=0"]], out
    phase2 = frees[len(phase1):]
    # phase 2: two sub-windows and their two parents; a parent only after its child
    assert sorted(map(tuple, phase2)) == [("sub", "rc=0"), ("sub", "rc=0"), ("top", "rc=0"), ("top", "rc=0")], out
    kinds = [k for k, _ in phase2]
    assert all(kinds[:i].count("top") <= kinds[:i].count("sub") for i in range(1, len(kinds) + 1)), out


def test_ten_thousand_short_lived_windows(kit, work):
    rc, out, before, after = _run(kit, work, "many", timeout=400)
    assert rc == 0, out
    assert "made 10000" in out, out
    assert before == after


def test_full_screen_windows_without_collecting(kit, work):
    """No gc.collect(): 300 full-screen windows (and as many derwins) are dropped and left to the JVM's own collector
    and the Cleaner; the program ends well inside its limit and the terminal is restored."""
    rc, out, before, after = _run(kit, work, "nogc", timeout=180)
    assert rc == 0, out
    assert "made 300 (24, 80)" in out, out
    assert before == after
