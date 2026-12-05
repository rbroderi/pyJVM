# SPDX-License-Identifier: GPL-3.0-or-later
"""Blocking input under pyJVM's ``_curses``: the slice loop of the N6 curses plan 1.7 (ticket 5; pyJVM only, no CPython
comparison; Linux only).

- ``SIGINT`` during a blocking ``getch`` (cooked mode, no delay) raises ``KeyboardInterrupt`` within 1 s, and the
  window's delay is unchanged afterwards: the next ``getch`` blocks until a line arrives.
- A ``SIGINT`` handler that raises: the exception leaves the blocking ``getch`` within 1 s; the next ``getch`` blocks.
- End of file (``/dev/null`` on descriptor 0): a blocking ``getch`` returns -1 at once and uses under 100 ms of CPU
  (``time.process_time`` is the calling thread's CPU time under pyJVM, so a spinning loop shows); ``getkey`` and
  ``get_wch`` raise ``_curses.error`` with their "no input" texts.
- A new size on the pty, then ``SIGWINCH`` from outside: a blocking ``getch`` returns ``KEY_RESIZE`` and the screen has
  the new size (``getmaxyx``; ``LINES`` / ``COLS`` through ``update_lines_cols`` on 3.13 and 3.14, which on 3.15 imports
  the ``curses`` package and needs ticket 6's ``start_color``).
- A second thread draws 100 times while the main thread waits in ``getch``, then a line written to the pty ends the
  wait (each draw waits for at most about one 50 ms slice); ``getch`` on a non-main thread gets a line written to the
  pty; ``halfdelay(3)`` makes ``getch`` return -1 after about 300 ms.
- Cooked mode as in CPython (measured): ``initscr`` leaves the tty non-canonical, so "ab" without Enter ends a
  ``timeout(3000)`` read when "a" arrives, and "ab", erase, "c", Enter reads as five keys (the erase as 127); slicing
  loses no line editing.
- ``timeout(100)`` from another thread while a thread waits in ``getch``: the running read keeps blocking (as in
  CPython), and the new delay applies from the next read.

cbreak / noecho are ticket 6's, so the blocking reads run in cooked mode, as after ``initscr``.

Each child is a JVM started through ``tools/pty_run.py`` directly on a private pseudo-terminal (master and slave opened
with ``O_NOCTTY``, so the runner never gains a terminal; the child in its own session with the slave as its controlling
terminal). Signals go to that child's pid only, through ``pty_run``'s ``signal_spec``; every run has a timeout; files
live in a temporary directory removed at the end. Tests that check Ctrl-C install ``signal.default_int_handler`` first."""
from __future__ import annotations

import importlib.util
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import build_selfhosted

pytestmark = pytest.mark.skipif(sys.platform != "linux" or platform.machine().lower() not in ("amd64", "x86_64"),
                                reason="the system ncursesw is bound on Linux x86-64 only")

# Seconds after the child started at which pty_run sends the signal; the child must be waiting by then (checked). The JVM
# child reaches its blocking getch in about 1 s when the machine is idle; 8 s was measured to be too short under the load
# of a parallel slot (no output at all by then), so the margin is wide.
SIG_AT = 20.0

PRELUDE = '''
import os
import sys
import time
import _curses


def say(text):
    os.write(1, ("\\n@@ " + text + " @@\\n").encode())
'''

INTERRUPT = PRELUDE + '''
import signal


class Boom(Exception):
    pass


def raising(signum, frame):
    raise Boom("raised by the handler")


how = os.environ["CURSES_INPUT_HOW"]
signal.signal(signal.SIGINT, signal.default_int_handler if how == "default" else raising)
scr = _curses.initscr()
scr.nodelay(True)
scr.getch()                      # loads the input classes before the clock starts
scr.nodelay(False)
say("READY %.3f" % time.time())
try:
    r = scr.getch()
    say("RETURNED %d" % r)
except KeyboardInterrupt:
    say("CAUGHT KeyboardInterrupt %.3f" % time.time())
except Boom as e:
    say("CAUGHT Boom %.3f %s" % (time.time(), e))
say("AFTER")
t1 = time.monotonic()
r = scr.getch()
say("SECOND %d %.3f" % (r, time.monotonic() - t1))
_curses.endwin()
'''

EOF = PRELUDE + '''
scr = _curses.initscr()
scr.timeout(10)
scr.getch()                      # loads the input classes and the poll handle before the clock starts
scr.timeout(-1)
fd = os.open("/dev/null", os.O_RDONLY)
os.dup2(fd, 0)
os.close(fd)
c0, t0 = time.process_time(), time.monotonic()
r = scr.getch()
say("EOF %d %.3f %.3f" % (r, time.monotonic() - t0, time.process_time() - c0))
for name in ("getkey", "get_wch"):
    t0 = time.monotonic()
    try:
        say("%s RETURNED %r" % (name, getattr(scr, name)()))
    except _curses.error as e:
        say("%s ERROR %s %.3f" % (name, e, time.monotonic() - t0))
_curses.endwin()
'''

WINCH = PRELUDE + '''
import termios
scr = _curses.initscr()
say("SIZE0 %d %d" % scr.getmaxyx())
termios.tcsetwinsize(0, (30, 100))
t0 = time.monotonic()
r = scr.getch()
say("FIRST %d %d %d %.3f" % ((r,) + scr.getmaxyx() + (time.monotonic() - t0,)))
say("READY %.3f" % time.time())
r = scr.getch()
say("SECOND %d %d %d %.3f" % ((r,) + scr.getmaxyx() + (time.time(),)))
say("KEY_RESIZE %d" % _curses.KEY_RESIZE)
if sys.version_info < (3, 15):
    _curses.update_lines_cols()
    say("LINESCOLS %d %d" % (_curses.LINES, _curses.COLS))
_curses.endwin()
'''

DRAWER = PRELUDE + '''
import threading
scr = _curses.initscr()
scr.nodelay(True)
scr.getch()
scr.nodelay(False)
# a second thread draws while the main thread waits in a blocking getch; the line written to the pty after its last
# draw ends the wait (an ungetch from another thread does not wake a blocking read in CPython either)
w = _curses.newwin(3, 30, 5, 5)
count = [0]
spent = [0.0]


def drawer():
    time.sleep(0.2)
    t0 = time.monotonic()
    for i in range(100):
        w.addstr(0, 0, "draw %3d" % i)
        w.refresh()
        count[0] += 1
        time.sleep(0.005)
    spent[0] = time.monotonic() - t0
    say("DRAWN")


th = threading.Thread(target=drawer)
th.start()
r = scr.getch()
th.join(20)
say("DRAWER %d %d %.3f %s" % (r, count[0], spent[0], th.is_alive()))
_curses.endwin()
'''

MISC = PRELUDE + '''
import threading
scr = _curses.initscr()
scr.nodelay(True)
scr.getch()
scr.nodelay(False)
# getch on a non-main thread: the line written to the pty after the marker
res = {}


def reader():
    res["r"] = scr.getch()


th = threading.Thread(target=reader)
th.start()
time.sleep(0.3)
say("THREAD-WAITING")
th.join(20)
say("THREAD %r %s" % (res.get("r"), th.is_alive()))
_curses.flushinp()
# halfdelay(3): about 300 ms, also when the window's delay is longer
_curses.halfdelay(3)
t0 = time.monotonic()
r = scr.getch()
say("HALFDELAY %d %.3f" % (r, time.monotonic() - t0))
scr.timeout(5000)
t0 = time.monotonic()
r = scr.getch()
say("HALFDELAY-TIMEOUT %d %.3f" % (r, time.monotonic() - t0))
_curses.endwin()
'''

COOKED = PRELUDE + '''
import termios
import threading
scr = _curses.initscr()
scr.nodelay(True)
scr.getch()
scr.nodelay(False)
say("ICANON %d" % bool(termios.tcgetattr(0)[3] & termios.ICANON))
# the marker comes from a timer thread once getch waits, so the fed bytes arrive during the wait
threading.Timer(0.3, lambda: say("WAITING")).start()
if os.environ["CURSES_COOKED"] == "partial":
    # "ab" without Enter during a timed read: initscr leaves the tty non-canonical, so "a" comes back when it arrives
    scr.timeout(3000)
    t0 = time.monotonic()
    r = scr.getch()
    el = time.monotonic() - t0
    say("PARTIAL %d %.3f %d" % (r, el, scr.getch()))
else:
    # "ab", erase, "c", Enter: one key at a time, no line editing
    got = []
    while len(got) < 8:
        got.append(scr.getch())
        if got[-1] in (10, -1):
            break
    say("EDIT " + " ".join(map(str, got)))
_curses.endwin()
'''

DELAY = PRELUDE + '''
import threading
scr = _curses.initscr()
scr.nodelay(True)
scr.getch()
scr.nodelay(False)
# a thread waits in a blocking getch; the main thread sets timeout(100) meanwhile. The running read keeps its old delay
# (CPython: ncurses read the delay when the read started), so it still blocks 1 s later, when the line is written to the
# pty after the marker, and returns "q"; the new delay applies from the next read.
res = {}


def reader():
    res["r"] = scr.getch()


th = threading.Thread(target=reader, daemon=True)
th.start()
time.sleep(0.5)
scr.timeout(100)
time.sleep(1.0)
say("CHANGED %s" % th.is_alive())
th.join(20)
# the new delay persists: read until -1, which must take about 100 ms
seen = []
for i in range(5):
    t0 = time.monotonic()
    r = scr.getch()
    el = time.monotonic() - t0
    seen.append(r)
    if r == -1:
        break
say("DELAY %r %s %s %.3f" % (res.get("r"), th.is_alive(), ",".join(map(str, seen)), el))
_curses.endwin()
'''

# Run once by the kit fixture, without a terminal: the first import of a stdlib module on a lane compiles it, which took
# over 20 s for signal (it imports enum) on 3.13 / 3.14, so the first timed program missed its signal time.
WARM = PRELUDE + '''
import signal
import termios
import threading
say("WARM %d" % signal.SIGINT)
'''

PROGRAMS = {"interrupt": INTERRUPT, "eof": EOF, "winch": WINCH, "drawer": DRAWER, "misc": MISC, "cooked": COOKED,
            "delay": DELAY, "warm": WARM}

CLEAN_KEYS = ("PYJVM_CURSES_TRACE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "TERMINFO", "TERMINFO_DIRS", "LINES", "COLUMNS",
              "ESCDELAY")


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


@pytest.fixture(scope="module")
def kit():
    """The runtime, the self-hosted compiler and the compiled programs, in a temporary directory."""
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-input-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        progs = {}
        for prog, text in PROGRAMS.items():
            src = root / f"{prog}.py"
            src.write_text(text, encoding="utf-8")
            out = root / "progs" / prog
            compile_file(src, out, "ConformanceMain")
            shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
            progs[prog] = out
        kit = {"selfhosted": selfhosted, "progs": progs}
        warm = subprocess.run(_cmd(kit, "warm", root), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, env=_env(), cwd=str(root), timeout=300, start_new_session=True)
        assert b"@@ WARM 2 @@" in warm.stdout, warm.stdout.decode("utf-8", "replace")
        assert not list(root.glob("hs_err*")), "JVM crash log in " + str(root)
        yield kit


@pytest.fixture
def work():
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-run-") as td:
        yield Path(td)


def _env(extra=None):
    env = os.environ.copy()
    for key in CLEAN_KEYS:
        env.pop(key, None)
    env["TERM"] = "xterm"
    env.update(extra or {})
    env["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def launch(cmd, work: Path, env, timeout=90, **kw):
    """Runs cmd on a private pty; returns (Result, the '@@ ... @@' records in order, wall-clock start time)."""
    start = time.time()
    res = PTY_RUN.run(cmd, timeout=timeout, log=str(work / "pty.log"), env=env, cwd=str(work), **kw)
    out = res.output.decode("utf-8", "replace")
    assert not res.timed_out, out
    assert not list(work.glob("hs_err*")), "JVM crash log in " + str(work)
    return res, re.findall(r"@@ ([^@\r\n]*) @@", out), start


def _cmd(kit, prog: str, work: Path):
    return ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
            "-XX:ErrorFile=" + str(work / "hs_err_%p.log"),
            "-cp", str(kit["progs"][prog]) + os.pathsep + str(kit["selfhosted"]), "ConformanceMain"]


def _run(kit, work: Path, prog: str, env_extra=None, **kw):
    return launch(_cmd(kit, prog, work), work, _env(env_extra), **kw)


def record(recs, key):
    """The fields of the first record that starts with key (the key's own words removed)."""
    for r in recs:
        if r == key or r.startswith(key + " "):
            return r[len(key):].split()
    raise AssertionError("no record %r in %r" % (key, recs))


# ---- the checks (shared with the CPython calibration run of the ticket's scratch driver) -------------------------------

def check_interrupt(res, recs, start, how):
    assert res.signal_sent, recs
    ready = float(record(recs, "READY")[0])
    assert ready < start + SIG_AT, ("the child was not waiting in getch when the signal came", ready - start, recs)
    caught = record(recs, "CAUGHT")
    assert caught[0] == ("KeyboardInterrupt" if how == "default" else "Boom"), recs
    late = float(caught[1]) - (start + SIG_AT)
    assert -0.05 < late < 1.0, ("the exception left getch %.3f s after the signal" % late, recs)
    second = record(recs, "SECOND")
    assert int(second[0]) == ord("z"), recs
    assert float(second[1]) > 1.0, ("the next getch did not wait for the line: the delay changed", recs)
    assert res.returncode == 0, recs
    return late


def check_eof(res, recs):
    r, wall, cpu = record(recs, "EOF")
    assert int(r) == -1, recs
    assert float(wall) < 0.5, recs
    assert float(cpu) < 0.1, ("CPU time of the blocking getch at end of file", recs)
    for name in ("getkey", "get_wch"):
        rec = record(recs, name)
        assert rec[0] == "ERROR" and "no input" in " ".join(rec), recs
        assert float(rec[-1]) < 0.5, recs
    assert res.returncode == 0, recs
    return float(wall), float(cpu)


def check_winch(res, recs, start):
    assert res.signal_sent, recs
    key_resize = int(record(recs, "KEY_RESIZE")[0])
    assert record(recs, "SIZE0") == ["24", "80"], recs
    first = record(recs, "FIRST")
    assert [int(v) for v in first[:3]] == [key_resize, 30, 100], recs
    ready = float(record(recs, "READY")[0])
    assert ready < start + SIG_AT, ("the child was not waiting in getch when the signal came", ready - start, recs)
    second = record(recs, "SECOND")
    assert [int(v) for v in second[:3]] == [key_resize, 30, 100], recs
    late = float(second[3]) - (start + SIG_AT)
    assert -0.05 < late < 1.0, ("KEY_RESIZE came %.3f s after SIGWINCH" % late, recs)
    if sys.version_info < (3, 15) or "LINESCOLS" in " ".join(recs):
        assert record(recs, "LINESCOLS") == ["30", "100"], recs
    assert res.returncode == 0, recs
    return late


def check_drawer(res, recs):
    """100 draws with a 5 ms pause each. By design (plan 1.7) a draw waits for the reader's current slice, up to 50 ms, so
    100 draws take about 100 x 55 ms = 5.5 s under pyJVM (measured 6.2 to 9.0 s on a loaded machine; CPython: 0.5 s). A
    draw that waited for more than about two slices each time (a starved drawer) would exceed 12 s."""
    r, count, spent, alive = record(recs, "DRAWER")
    assert int(r) == ord("k") and int(count) == 100 and alive == "False", recs
    assert float(spent) < 12.0, ("100 draws while the main thread waited took %s s" % spent, recs)
    assert res.returncode == 0, recs
    return float(spent)


def check_misc(res, recs):
    assert record(recs, "THREAD") == [str(ord("t")), "False"], recs
    r, el3 = record(recs, "HALFDELAY")
    assert int(r) == -1 and 0.25 <= float(el3) <= 0.8, recs
    r, el4 = record(recs, "HALFDELAY-TIMEOUT")
    assert int(r) == -1 and 0.25 <= float(el4) <= 0.8, recs
    assert res.returncode == 0, recs
    return float(el3), float(el4)


def check_cooked_partial(res, recs):
    """CPython 3.15 measured: 'a' about 0.3 s into the read (when it arrived), then 'b'."""
    assert record(recs, "ICANON") == ["0"], recs
    r, el, nxt = record(recs, "PARTIAL")
    assert int(r) == ord("a") and int(nxt) == ord("b"), recs
    assert 0.2 <= float(el) <= 1.5, ("the read returned %s s after it started" % el, recs)
    assert res.returncode == 0, recs
    return float(el)


def check_cooked_edit(res, recs):
    """CPython 3.15 measured: no line editing, the erase character comes back as 127."""
    assert record(recs, "ICANON") == ["0"], recs
    assert record(recs, "EDIT") == [str(ord("a")), str(ord("b")), "127", str(ord("c")), "10"], recs
    assert res.returncode == 0, recs


def check_delay(res, recs):
    """CPython 3.15 measured: the reader still waits 1 s after timeout(100) and gets "q"; then newline, and -1 after
    100 ms."""
    assert record(recs, "CHANGED") == ["True"], ("the running read ended at the new timeout", recs)
    r, alive, seen, el = record(recs, "DELAY")
    assert r == str(ord("q")) and alive == "False", recs
    assert seen == "10,-1", recs
    assert 0.05 <= float(el) <= 1.0, ("the last getch after timeout(100) took %s s" % el, recs)
    assert res.returncode == 0, recs
    return float(el)


# ---- the tests --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("how", ["default", "raise"])
def test_sigint_leaves_a_blocking_getch(kit, work, how):
    res, recs, start = _run(kit, work, "interrupt", env_extra={"CURSES_INPUT_HOW": how}, signal_spec="INT@%g" % SIG_AT,
                            feed=b"z\n", feed_after=b"@@ AFTER @@", feed_delay=SIG_AT + 2)
    check_interrupt(res, recs, start, how)


def test_end_of_file_returns_at_once(kit, work):
    res, recs, _ = _run(kit, work, "eof")
    check_eof(res, recs)


def test_sigwinch_gives_key_resize(kit, work):
    res, recs, start = _run(kit, work, "winch", signal_spec="WINCH@%g" % SIG_AT)
    check_winch(res, recs, start)


def test_a_second_thread_draws_while_getch_waits(kit, work):
    res, recs, _ = _run(kit, work, "drawer", feed=b"k\n", feed_after=b"@@ DRAWN @@")
    check_drawer(res, recs)


def test_getch_on_a_thread_and_halfdelay(kit, work):
    res, recs, _ = _run(kit, work, "misc", feed=b"t\n", feed_after=b"@@ THREAD-WAITING @@")
    check_misc(res, recs)


def test_cooked_mode_returns_keys_as_they_arrive(kit, work):
    res, recs, _ = _run(kit, work, "cooked", env_extra={"CURSES_COOKED": "partial"}, feed=b"ab",
                        feed_after=b"@@ WAITING @@")
    check_cooked_partial(res, recs)


def test_cooked_mode_has_no_line_editing(kit, work):
    res, recs, _ = _run(kit, work, "cooked", env_extra={"CURSES_COOKED": "edit"}, feed=b"ab\x7fc\n",
                        feed_after=b"@@ WAITING @@")
    check_cooked_edit(res, recs)


def test_delay_changed_during_a_wait_persists(kit, work):
    res, recs, _ = _run(kit, work, "delay", feed=b"q\n", feed_after=b"@@ CHANGED ", timeout=60)
    check_delay(res, recs)
