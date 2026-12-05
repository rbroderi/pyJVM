# SPDX-License-Identifier: GPL-3.0-or-later
"""Threads, lifetime, signals and exits under pyJVM's ``_curses`` (N6 curses plan 1.7 and 1.8, ticket 8; Linux only).

- Four threads draw into their own windows (each checks with ``instr`` that it reads back what it wrote) while a fifth
  reads keys with ``timeout(100)``; every thread ends, nothing is lost or mixed up.
- Windows, sub-windows and panels are created on four threads, some are dropped by a fifth thread, a sixth walks the
  panel stack, with collections in between; afterwards only the kept panel is on the stack, and ``del_panel`` ran once
  per panel (a test-only system property makes each ``del_panel`` and ``delwin`` print one line).
- ``endwin`` from the main thread while another thread waits in a blocking ``getch``: the terminal is in shell mode
  until the read returns the key, and a later ``refresh`` goes back to program mode (the same program on CPython 3.15
  gives the same records, as do 3.13 and 3.14; ticket 8's scratch driver runs it).
- ``SIGTERM`` while the main thread waits in a blocking ``getch`` (alone, and with a thread that keeps drawing): the
  JVM's exit status 143, the ``atexit`` callbacks ran, and the terminal is as it was before the program started (the
  shutdown step of 1.8). ``SIGINT`` and ``SIGHUP`` without a Python handler: 130 and 129 (the JVM's statuses; plan
  section 8, ticket 1), the terminal restored, also with a thread that keeps drawing (the shutdown step keeps the lock
  after its ``endwin``, so no draw can follow it). CPython restores the terminal only after SIGTERM (ncurses' handler).
- ``sys.exit`` while a daemon thread sits in ``getstr`` (it holds the lock: the shutdown step waits 500 ms, then calls
  ``endwin`` anyway) or in a blocking ``getch``: the status is the program's, the terminal is restored, and the exit
  takes well under 5 s.
- ``curses.wrapper`` with an exception raised inside: the exception passes through, the terminal is back in shell mode
  when it arrives, and an uncaught one ends the program with status 1 and its traceback.

Stress counts (ten times the draws and the churn) run with ``PYJVM_CURSES_STRESS=1``.

Each child is a JVM on a private pseudo-terminal opened here (master with ``posix_openpt(O_RDWR | O_NOCTTY)``, the
slave with ``O_NOCTTY``, so the runner never gains a terminal); the child runs in its own session with the slave as its
controlling terminal (``TIOCSCTTY`` in the child only, as ``tools/pty_run.py`` does). Unlike ``pty_run``, the runner
keeps its own slave descriptor until the child is gone, so it reads the terminal's state (``tcgetattr``) before the
child starts and after it ended, and it sends a signal a fixed time after a marker appeared in the child's output (not
at a fixed time after the start). Signals go to the pid of the JVM child the test started, never to a process group;
every run has a time limit, after which the child is killed and reaped; every program has its own watchdog thread and
joins every thread with a timeout. Files live in a temporary directory removed at the end."""
from __future__ import annotations

import os
import platform
import re
import select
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

STRESS = os.environ.get("PYJVM_CURSES_STRESS") == "1"
DRAWS = 2000 if STRESS else 200        # per drawing thread
CHURN = 2500 if STRESS else 250        # windows with a panel, per churning thread
# Limits of the draw4 and churn programs (measured: the whole file takes about 52 s, 92 s in stress mode; churn about
# 62 s in stress mode): each join of a working thread, the program's watchdog, and the runner's limit, which stays below
# pytest's --timeout (300 s or more) so that a hang shows the runner's message with the child's output and the runner
# kills and reaps the child.
JOIN_S, WATCHDOG_S, LIMIT_S = (240, 270, 290) if STRESS else (120, 135, 150)

PRELUDE = '''
import os
import sys
import threading
import time
import _curses


def say(text):
    os.write(1, ("\\n@@ " + text + " @@\\n").encode())


def watchdog(seconds):
    """Ends a program that hangs, after saying which threads were still alive (the runner's limit is the backstop)."""
    def bark():
        say("WATCHDOG " + ",".join(t.name for t in threading.enumerate()))
        os._exit(97)
    t = threading.Timer(seconds, bark)
    t.daemon = True
    t.start()
    return t


def lflags():
    import termios
    lf = termios.tcgetattr(0)[3]
    return "echo=%d icanon=%d" % (bool(lf & termios.ECHO), bool(lf & termios.ICANON))
'''

DRAW4 = PRELUDE + '''
N = int(os.environ["CURSES_STRESS_N"])
dog = watchdog(float(os.environ["CURSES_STRESS_WATCHDOG"]))
scr = _curses.initscr()
_curses.cbreak()
_curses.noecho()
scr.refresh()
wins = [_curses.newwin(3, 30, 1 + 4 * i, 2) for i in range(4)]
go = threading.Event()
stop = threading.Event()
done = [0, 0, 0, 0]
bad = []
keys = []


def drawer(i):
    w = wins[i]
    go.wait(30)
    for k in range(N):
        text = "thread %d draw %6d" % (i, k)
        w.addstr(1, 1, text)
        got = w.instr(1, 1, len(text))
        if got != text.encode():
            bad.append((i, k, got))
        w.refresh()
        done[i] += 1


def reader():
    scr.timeout(100)
    say("READING")
    while not stop.is_set():
        r = scr.getch()
        if r != -1:
            keys.append(r)


drawers = [threading.Thread(target=drawer, args=(i,), name="drawer%d" % i) for i in range(4)]
rd = threading.Thread(target=reader, name="reader")
rd.start()
for t in drawers:
    t.start()
t0 = time.monotonic()
go.set()
for t in drawers:
    t.join(float(os.environ["CURSES_STRESS_JOIN"]))
spent = time.monotonic() - t0
stop.set()
rd.join(30)
alive = [t.name for t in drawers + [rd] if t.is_alive()]
say("DRAW4 %s %s %d %s %.3f" % (",".join(map(str, done)), "".join(map(chr, keys)) or "-", len(bad), ",".join(alive) or "-",
                                spent))
if bad:
    say("BAD %r" % (bad[:3],))
dog.cancel()
_curses.endwin()
'''

CHURN_PROG = PRELUDE + '''
import gc
import queue
import _curses_panel as P

N = int(os.environ["CURSES_STRESS_N"])
dog = watchdog(float(os.environ["CURSES_STRESS_WATCHDOG"]))
scr = _curses.initscr()
base = P.new_panel(_curses.newwin(1, 1, 23, 79))
made = [0, 0, 0, 0]
subs = [0, 0, 0, 0]
errors = []
handoff = queue.Queue()
stop = threading.Event()
walks = [0]


def churn(i):
    try:
        for k in range(N):
            w = _curses.newwin(2, 3, (k + i) % 20, (k * 3 + i) % 70)
            w.addstr(0, 0, "ab")
            s = None
            if k % 3 == 0:
                s = w.derwin(1, 2, 0, 0)
                s.addch(0, 0, "z")
                subs[i] += 1
            p = P.new_panel(w)
            if k % 2:
                p.top()
            else:
                p.bottom()
            if k % 5 == 0:
                handoff.put((w, s, p))       # dropped by the dropper thread
            if k % 25 == 0:
                P.update_panels()
                gc.collect()
            made[i] += 1
            del w, s, p
    except Exception as e:
        errors.append("churn%d %r" % (i, e))


def dropper():
    try:
        k = 0
        while True:
            item = handoff.get(timeout=60)
            if item is None:
                return
            item[2].hide()
            del item
            k += 1
            if k % 50 == 0:
                gc.collect()
    except Exception as e:
        errors.append("dropper %r" % (e,))


def walker():
    try:
        while not stop.is_set():
            p = P.top_panel()
            n = 0
            while p is not None and n < 100000:
                p = p.below()
                n += 1
            walks[0] += 1
            del p
            time.sleep(0.002)
    except Exception as e:
        errors.append("walker %r" % (e,))


threads = [threading.Thread(target=churn, args=(i,), name="churn%d" % i) for i in range(4)]
dt = threading.Thread(target=dropper, name="dropper")
wt = threading.Thread(target=walker, name="walker")
for t in threads + [dt, wt]:
    t.start()
for t in threads:
    t.join(float(os.environ["CURSES_STRESS_JOIN"]))
handoff.put(None)
dt.join(float(os.environ["CURSES_STRESS_JOIN"]))
stop.set()
wt.join(60)
alive = [t.name for t in threads + [dt, wt] if t.is_alive()]
end = time.monotonic() + 10
while not (P.top_panel() is base and base.below() is None and base.above() is None):
    if time.monotonic() > end:
        say("TIMEOUT stack")
        break
    gc.collect()
    time.sleep(0.05)
for _ in range(40):
    gc.collect()
    time.sleep(0.05)
say("CHURN %d %d %s %s %s %s" %(sum(made), sum(subs), ",".join(alive) or "-", P.top_panel() is base,
                                 base.below() is None, walks[0] > 0))
for e in errors[:5]:
    say("ERROR " + e)
dog.cancel()
_curses.endwin()
'''

ENDWIN = PRELUDE + '''
dog = watchdog(60)
scr = _curses.initscr()
scr.refresh()
res = {}


def reader():
    res["r"] = scr.getch()
    res["ended"] = _curses.isendwin()


th = threading.Thread(target=reader, name="reader")
th.start()
time.sleep(0.5)
say("BEFORE %s %s" % (_curses.isendwin(), lflags()))
_curses.endwin()
first = _curses.isendwin()
time.sleep(0.5)
say("ENDED %s %s %s" % (first, lflags(), th.is_alive()))
th.join(20)
say("READER %r %r %s %s %s" % (res.get("r"), res.get("ended"), _curses.isendwin(), lflags(), th.is_alive()))
scr.refresh()
say("AGAIN %s %s" % (_curses.isendwin(), lflags()))
_curses.endwin()
dog.cancel()
'''

SIGNALLED = PRELUDE + '''
import atexit
how = os.environ["CURSES_STRESS_HOW"]
dog = watchdog(60)
atexit.register(lambda: say("ATEXIT"))
scr = _curses.initscr()
scr.refresh()
scr.nodelay(True)
scr.getch()
scr.nodelay(False)
drawn = [0]


def drawer():
    w = _curses.newwin(3, 30, 5, 5)
    while True:
        w.addstr(1, 1, "draw %8d" % drawn[0])
        w.refresh()
        drawn[0] += 1


if how == "draw":
    threading.Thread(target=drawer, name="drawer", daemon=True).start()
    time.sleep(0.3)
say("READY %s" % lflags())
r = scr.getch()
say("RETURNED %d" % r)
'''

EXIT_WAITING = PRELUDE + '''
import atexit
how = os.environ["CURSES_STRESS_HOW"]
dog = watchdog(60)
atexit.register(lambda: say("ATEXIT"))
scr = _curses.initscr()
scr.refresh()
scr.nodelay(True)
scr.getch()
scr.nodelay(False)
res = {}


def reader():
    if how == "draw":                    # not a reader: a thread that keeps drawing
        w = _curses.newwin(3, 30, 5, 5)
        k = 0
        while True:
            w.addstr(1, 1, "draw %8d" % k)
            w.refresh()
            k += 1
    res["r"] = scr.getstr() if how == "getstr" else scr.getch()


th = threading.Thread(target=reader, name="reader", daemon=True)
th.start()
time.sleep(0.5)
say("EXITING %s %.3f" % (th.is_alive(), time.time()))
sys.exit(3)
'''

WRAPPER = PRELUDE + '''
import curses
how = os.environ["CURSES_STRESS_HOW"]
dog = watchdog(60)


def body(scr):
    scr.addstr(0, 0, "inside the wrapper")
    scr.refresh()
    say("INSIDE %s %s" % (curses.isendwin(), lflags()))
    raise ValueError("raised inside the wrapper")


if how == "caught":
    try:
        curses.wrapper(body)
    except ValueError as e:
        say("CAUGHT %s %s %s" % (e, curses.isendwin(), lflags()))
    dog.cancel()
    say("DONE")
else:
    dog.cancel()
    curses.wrapper(body)
'''

# Run once by the kit fixture, without a terminal: the first import of a stdlib module on a lane compiles it (over 20 s
# for some on 3.13 / 3.14), which would otherwise land inside a timed program.
WARM = PRELUDE + '''
import atexit
import curses
import gc
import queue
import signal
import termios
import _curses_panel
say("WARM %d" % signal.SIGTERM)
'''

PROGRAMS = {"draw4": DRAW4, "churn": CHURN_PROG, "endwin": ENDWIN, "signalled": SIGNALLED, "exit_waiting": EXIT_WAITING,
            "wrapper": WRAPPER, "warm": WARM}

CLEAN_KEYS = ("PYJVM_CURSES_TRACE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "TERMINFO", "TERMINFO_DIRS", "LINES", "COLUMNS",
              "ESCDELAY")
FREE = "-Dpyjvm.test.curses.free=1"


# ---- the runner -------------------------------------------------------------------------------------------------------

class Run:
    """What a child did: status (negative for a signal, as subprocess), output, termios before and after, the time the
    signal went out and the time the child was seen gone (wall clock), the '@@ ... @@' records in order."""

    def __init__(self, returncode, output, before, after, signal_at, gone_at):
        self.returncode = returncode
        self.output = output
        self.text = output.decode("utf-8", "replace").replace("\r", "")
        self.before = before
        self.after = after
        self.signal_at = signal_at
        self.gone_at = gone_at
        self.records = re.findall(r"@@ ([^@\n]*) @@", self.text)

    def record(self, key):
        """The fields of the first record that starts with key (the key's own words removed)."""
        for r in self.records:
            if r == key or r.startswith(key + " "):
                return r[len(key):].split()
        raise AssertionError("no record %r in %r\n%s" % (key, self.records, self.text[-3000:]))

    def restored(self):
        return self.before == self.after


def run_on_pty(argv, env, cwd, timeout, feed=b"", feed_after=b"", sig=None, sig_after=b"", sig_delay=0.5):
    """Runs argv on a private pty (see the module text) and returns a Run. The feed is written once feed_after appeared
    in the output; the signal (a number) goes to the child's pid sig_delay seconds after sig_after appeared."""
    import fcntl
    import termios

    def make_controlling():          # in the child, after setsid: descriptor 0 is the slave
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)

    master = os.posix_openpt(os.O_RDWR | os.O_NOCTTY)
    keep = -1
    proc = None
    chunks = []
    seen = b""
    signal_at = None
    marker_at = None
    gone_at = None
    before = after = None
    deadline = time.monotonic() + timeout
    try:
        os.grantpt(master)
        os.unlockpt(master)
        os.set_blocking(master, False)
        keep = os.open(os.ptsname(master), os.O_RDWR | os.O_NOCTTY)
        termios.tcsetwinsize(keep, (24, 80))
        before = termios.tcgetattr(keep)
        proc = subprocess.Popen(list(argv), stdin=keep, stdout=keep, stderr=keep, close_fds=True, start_new_session=True,
                                preexec_fn=make_controlling, env=env, cwd=cwd)
        pending = bytes(feed)
        quiet_since = None
        while True:
            now = time.monotonic()
            alive = proc.poll() is None
            if alive and now >= deadline:
                proc.kill()
                proc.wait(timeout=10)
                raise AssertionError("time limit of %ss reached; output:\n%s" % (
                    timeout, b"".join(chunks).decode("utf-8", "replace")[-3000:]))
            if not alive and gone_at is None:
                gone_at = time.time()
            if alive and sig is not None and signal_at is None and sig_after in seen:
                if marker_at is None:
                    marker_at = now
                elif now - marker_at >= sig_delay and proc.pid > 1:
                    os.kill(proc.pid, sig)
                    signal_at = time.time()
            want_write = bool(pending) and alive and feed_after in seen
            r, w, _ = select.select([master], [master] if want_write else [], [], 0.02)
            if w:
                try:
                    pending = pending[os.write(master, pending[:4096]):]
                except (BlockingIOError, InterruptedError):
                    pass
            data = None
            if r:
                try:
                    data = os.read(master, 65536)
                except (BlockingIOError, InterruptedError):
                    data = None
            if data:
                chunks.append(data)
                seen = (seen + data)[-65536:]
                quiet_since = None
            elif not alive:
                # the runner still holds a slave descriptor, so there is no end of file: stop after 0.2 s of quiet
                quiet_since = quiet_since or now
                if now - quiet_since >= 0.2 or now >= deadline + 5:
                    break
        returncode = proc.wait(timeout=10)
        after = termios.tcgetattr(keep)
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
        if keep >= 0:
            os.close(keep)
        os.close(master)
    return Run(returncode, b"".join(chunks), before, after, signal_at, gone_at)


# ---- the kit ----------------------------------------------------------------------------------------------------------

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


def _cmd(kit, prog: str, work: Path, java_opts=()):
    return ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
            "-XX:ErrorFile=" + str(work / "hs_err_%p.log"), *java_opts,
            "-cp", str(kit["progs"][prog]) + os.pathsep + str(kit["selfhosted"]), "ConformanceMain"]


@pytest.fixture(scope="module")
def kit():
    """The runtime, the self-hosted compiler and the compiled programs, in a temporary directory."""
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-stress-") as td:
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
        assert b"@@ WARM 15 @@" in warm.stdout, warm.stdout.decode("utf-8", "replace")
        assert not list(root.glob("hs_err*")), "JVM crash log in " + str(root)
        yield kit


@pytest.fixture
def work():
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-stress-run-") as td:
        yield Path(td)


def _run(kit, work: Path, prog: str, env_extra=None, java_opts=(), timeout=120, **kw) -> Run:
    res = run_on_pty(_cmd(kit, prog, work, java_opts), _env(env_extra), str(work), timeout, **kw)
    crashes = list(work.glob("hs_err*"))
    if crashes:
        head = "\n".join(crashes[0].read_text(errors="replace").splitlines()[:60])
        raise AssertionError("JVM crash log in %s\n%s\npty output:\n%s" % (work, head, res.text[-1500:]))
    assert "WATCHDOG" not in res.text, res.text[-3000:]
    return res


# ---- the checks (shared with the CPython run of the ticket's scratch driver) --------------------------------------------

def check_draw4(res: Run, n: int):
    done, keys, bad, alive, spent = res.record("DRAW4")
    assert done == ",".join([str(n)] * 4), res.records
    assert keys == "abcdefgh", res.records
    assert bad == "0" and alive == "-", res.records
    assert res.returncode == 0 and res.restored(), res.records
    return float(spent)


def check_churn(res: Run, n: int, traced: bool):
    made, subs, alive, top, below, walked = res.record("CHURN")
    assert [made, alive, top, below, walked] == [str(4 * n), "-", "True", "True", "True"], res.records
    assert not any(r.startswith(("ERROR", "TIMEOUT")) for r in res.records), res.records
    assert res.returncode == 0 and res.restored(), res.records
    if traced:
        lines = res.text.splitlines()
        panels = [ln.split("del_panel ", 1)[1].split()[0] for ln in lines if "pyjvm: _curses_panel del_panel " in ln]
        wins = [ln.split("delwin ", 1)[1].split()[1] for ln in lines if "pyjvm: _curses delwin " in ln]
        # every dropped panel exactly once (the kept one stays); every window at most once, each delwin succeeds
        assert panels == ["rc=0"] * (4 * n), (len(panels), res.text[-2000:])
        assert set(wins) <= {"rc=0"} and len(wins) <= 4 * n + int(subs), (len(wins), res.text[-2000:])
        return len(wins)
    return None


def check_endwin(res: Run):
    """CPython 3.13, 3.14 and 3.15 give the same records (scratch driver of ticket 8): shell mode while the read waits,
    and once the key came the read has put the terminal back into program mode (isendwin false, echo and icanon off)."""
    assert res.record("BEFORE") == ["False", "echo=0", "icanon=0"], res.records
    assert res.record("ENDED") == ["True", "echo=1", "icanon=1", "True"], res.records
    assert res.record("READER") == [str(ord("e")), "False", "False", "echo=0", "icanon=0", "False"], res.records
    assert res.record("AGAIN") == ["False", "echo=0", "icanon=0"], res.records
    assert res.returncode == 0 and res.restored(), res.records


def check_signalled(res: Run, status: int, how: str):
    assert res.record("READY") == ["echo=0", "icanon=0"], res.records
    assert res.signal_at is not None, res.records
    assert not any(r.startswith("RETURNED") for r in res.records), res.records
    assert res.returncode == status, (res.returncode, res.records, res.text[-2000:])
    assert "ATEXIT" in res.records, res.records
    assert res.restored(), ("the terminal was left changed", how, res.before, res.after, res.records)
    return res.gone_at - res.signal_at


def check_exit_waiting(res: Run):
    alive, at = res.record("EXITING")
    assert alive == "True", res.records
    assert res.returncode == 3, (res.returncode, res.records, res.text[-2000:])
    assert "ATEXIT" in res.records, res.records
    assert res.restored(), ("the terminal was left changed", res.before, res.after, res.records)
    took = res.gone_at - float(at)
    assert took < 5.0, ("the exit took %.3f s" % took, res.records)
    return took


def check_wrapper(res: Run, how: str):
    assert res.record("INSIDE") == ["False", "echo=0", "icanon=0"], res.records
    if how == "caught":
        assert res.record("CAUGHT") == ["raised", "inside", "the", "wrapper", "True", "echo=1", "icanon=1"], res.records
        assert "DONE" in res.records and res.returncode == 0, res.records
    else:
        assert res.returncode == 1, (res.returncode, res.text[-2000:])
        assert "ValueError: raised inside the wrapper" in res.text, res.text[-2000:]
    assert res.restored(), (res.before, res.after, res.records)


# ---- the tests --------------------------------------------------------------------------------------------------------

def _limits(n):
    return {"CURSES_STRESS_N": str(n), "CURSES_STRESS_JOIN": str(JOIN_S), "CURSES_STRESS_WATCHDOG": str(WATCHDOG_S)}


def test_four_drawing_threads_and_a_reader(kit, work):
    res = _run(kit, work, "draw4", env_extra=_limits(DRAWS), timeout=LIMIT_S, feed=b"abcdefgh",
               feed_after=b"@@ READING @@")
    check_draw4(res, DRAWS)


def test_windows_and_panels_churn_on_threads(kit, work):
    res = _run(kit, work, "churn", env_extra=_limits(CHURN), java_opts=(FREE,), timeout=LIMIT_S)
    check_churn(res, CHURN, traced=True)


def test_endwin_while_another_thread_waits_in_getch(kit, work):
    res = _run(kit, work, "endwin", feed=b"e\n", feed_after=b"@@ ENDED ")
    check_endwin(res)


@pytest.mark.parametrize("sig, status, how", [(15, 143, "wait"), (15, 143, "draw"), (2, 130, "wait"), (2, 130, "draw"),
                                              (1, 129, "wait"), (1, 129, "draw")],
                         ids=["SIGTERM-wait", "SIGTERM-draw", "SIGINT-wait", "SIGINT-draw", "SIGHUP-wait", "SIGHUP-draw"])
def test_a_signal_during_a_slice_restores_the_terminal(kit, work, sig, status, how):
    res = _run(kit, work, "signalled", env_extra={"CURSES_STRESS_HOW": how}, sig=sig, sig_after=b"@@ READY ")
    check_signalled(res, status, how)


@pytest.mark.parametrize("how", ["getstr", "getch", "draw"])
def test_exit_while_a_thread_waits_for_input(kit, work, how):
    res = _run(kit, work, "exit_waiting", env_extra={"CURSES_STRESS_HOW": how})
    check_exit_waiting(res)


@pytest.mark.parametrize("how", ["caught", "uncaught"])
def test_wrapper_with_an_exception_inside(kit, work, how):
    res = _run(kit, work, "wrapper", env_extra={"CURSES_STRESS_HOW": how})
    check_wrapper(res, how)
