# SPDX-License-Identifier: GPL-3.0-or-later
"""Count arguments of the window output methods that crash ncurses (N6 curses plan 2.3 item 5, ticket 4 fix round 1;
pyJVM only, no CPython comparison; Linux only).

ncurses' ``whline``, ``wvline``, ``wscrl`` and ``winsdelln`` do not range-test their count: ``hline(.., -1)`` at column 0
corrupts the heap (glibc later aborts with ``free(): invalid pointer``), ``hline`` / ``vline`` with INT_MAX and
``scroll`` / ``insdelln`` with INT_MIN give SIGSEGV. CPython crashes the same way. pyJVM clamps those counts to the
window (``hline`` / ``vline`` to [0, cells to the edge], ``scroll`` / ``insdelln`` to [-height, height]), which draws,
scrolls and returns what ncurses does for every count that does not crash it. Here every crashing input runs under pyJVM:
the program finishes with status 0, no ``hs_err`` file appears and the terminal state is restored. 200 windows hit with
``hline(.., -1)`` are dropped and collected (the heap repro of the review).

Each child runs through ``tools/pty_run.py`` as in ``test_posix_curses_core.py``."""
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

COUNTS = '''
import gc
import _curses


def dump(win):
    h, wd = win.getmaxyx()
    return [win.instr(y, 0, wd).decode("utf-8", "replace") for y in range(h)]


MAX, MIN = 2**31 - 1, -2**31
R = []


def say(*a):
    R.append(" ".join(str(x) for x in a))


def fill(win):
    for y in range(6):
        win.addstr(y, 0, str(y) * (11 if y == 5 else 12))


scr = _curses.initscr()
w = _curses.newwin(6, 12, 1, 1)
w.move(5, 0)
say("hline -1 at col 0", w.hline("-", -1), w.getyx(), dump(w)[5].strip() == "")
w.refresh()
w.move(2, 5)
say("hline -1 mid", w.hline("-", -1), dump(w)[2].strip() == "")
w.refresh()
say("hline min", w.hline(3, 4, "-", MIN), dump(w)[3].strip() == "")
say("hline max", w.hline(4, 3, "+", MAX), dump(w)[4])
w.refresh()
say("hline max col 0", w.hline(0, 0, "=", MAX), dump(w)[0])
say("vline -1", w.vline(0, 0, "|", -1), w.vline(0, 0, "|", MIN))
w.refresh()
say("vline max", w.vline(2, 3, "!", MAX), [row[3] for row in dump(w)])
say("vline max col", w.vline(0, 11, "#", MAX), [row[11] for row in dump(w)])
w.refresh()
keep = dump(w)
say("hline 0", w.hline(1, 1, "*", 0), dump(w) == keep)
w.erase()
fill(w)
w.scrollok(True)
say("scroll min", w.scroll(MIN), dump(w))
fill(w)
say("scroll max", w.scroll(MAX), dump(w))
fill(w)
w.move(2, 0)
say("insdelln min", w.insdelln(MIN), dump(w))
fill(w)
w.move(2, 0)
say("insdelln max", w.insdelln(MAX), dump(w))
w.scrollok(False)
for name, call in (("scroll", lambda: w.scroll(MIN)), ("scroll max", lambda: w.scroll(MAX))):
    try:
        call()
    except _curses.error as e:
        say(name, "error", e)
w.refresh()
w = None
say("collected", gc.collect() >= 0)
ws = [_curses.newwin(5, 5, i % 10, i % 50) for i in range(200)]
for x in ws:
    x.move(0, 0)
    x.hline("-", -1)
    x.vline("|", MIN)
    x.refresh()
ws = None
say("collected", gc.collect() >= 0)
scr.refresh()
_curses.doupdate()
_curses.endwin()
open("result.txt", "w").write(chr(10).join(R) + chr(10) + "alive" + chr(10))
'''

CLEAN_KEYS = ("PYJVM_CURSES_TRACE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "TERMINFO", "TERMINFO_DIRS", "LINES", "COLUMNS")


@pytest.fixture(scope="module")
def kit():
    """The runtime, the self-hosted compiler and the compiled program, in a temporary directory."""
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-out-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        progs = {}
        for prog, text in (("counts", COUNTS),):
            src = root / f"{prog}.py"
            src.write_text(text, encoding="utf-8")
            out = root / "progs" / prog
            compile_file(src, out, "ConformanceMain")
            shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
            progs[prog] = out
        yield {"selfhosted": selfhosted, "progs": progs}


@pytest.fixture
def work():
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-out-run-") as td:
        yield Path(td)


def _pty_run_module():
    path = Path(__file__).resolve().parent.parent / "tools" / "pty_run.py"
    spec = importlib.util.spec_from_file_location("pyjvm_tools_pty_run", path)
    module = importlib.util.module_from_spec(spec)
    # registered first: on 3.13 / 3.14 @dataclass looks its module up in sys.modules (None otherwise)
    sys.modules.setdefault(spec.name, module)
    spec.loader.exec_module(module)
    return module


PTY_RUN = _pty_run_module() if os.name == "posix" else None

WRAP = ('echo "STTY-BEFORE $(stty -g)"; "$@"; rc=$?; echo "STTY-AFTER $(stty -g)"; exit $rc')


def _run(kit, work: Path, prog: str, timeout=240):
    env = os.environ.copy()
    for key in CLEAN_KEYS:
        env.pop(key, None)
    env["TERM"] = "xterm"
    env["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = ["/bin/sh", "-c", WRAP, "sh",
           "java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-XX:ErrorFile=" + str(work / "hs_err_%p.log"),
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


def test_crashing_counts_are_clamped(kit, work):
    rc, out, before, after = _run(kit, work, "counts")
    assert rc == 0, out
    lines = (work / "result.txt").read_text().splitlines()
    # n <= 0 draws nothing and returns None; a huge n stops at the window edge
    assert "hline -1 at col 0 None (5, 0) True" in lines, out
    assert "hline -1 mid None True" in lines, out
    assert "hline min None True" in lines, out
    assert "hline max None    +++++++++" in lines, out
    assert "hline max col 0 None ============" in lines, out
    assert "hline 0 None True" in lines, out
    assert "vline max col None ['#', '#', '#', '#', '#', '#']" in lines, out
    assert "vline -1 None None" in lines, out
    assert "vline max None ['=', ' ', '!', '!', '!', '!']" in lines, out
    assert "vline max col None ['#', '#', '#', '#', '#', '#']" in lines, out
    blank = "['" + "            ', '" * 5 + "            ']"
    # a window height or more clears the window (every row blank), the same for either sign
    for name in ("scroll min", "scroll max"):
        assert "%s None %s" % (name, blank) in lines, out
    # insdelln from row 2: rows 0 and 1 stay, the rest is cleared
    keep = "['000000000000', '111111111111', " + "'            ', " * 3 + "'            ']"
    for name in ("insdelln min", "insdelln max"):
        assert "%s None %s" % (name, keep) in lines, out
    assert any(line.startswith("scroll error ") and line.endswith("returned ERR") for line in lines), out
    assert lines.count("collected True") == 2, out
    assert lines[-1] == "alive", out
    assert before == after, (before, after, out)
