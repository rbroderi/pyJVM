# SPDX-License-Identifier: GPL-3.0-or-later
"""Extreme integer arguments and corrupt window blobs for the terminal functions (N6 curses plan ticket 6; pyJVM only,
no CPython comparison; Linux only).

Ticket 6 explored every int-taking terminal function with INT_MIN, INT_MAX and short extremes under the reference
CPython. One crashes ncurses: ``set_tabsize(n)`` with bit 15 of n set (``(short) n`` negative), then a tab written and
the window refreshed, makes the column negative in the tab expansion (SIGSEGV in ``wnoutrefresh``; CPython dies the same
way). pyJVM hands ncurses 32767 for such sizes (every other size unchanged: 65536 and 65544 are in the conformance case)
and ``get_tabsize()`` still returns the size asked for. Here every extreme input runs under pyJVM:
the program finishes with status 0, no ``hs_err`` file appears and the terminal state is restored. ``resize_term``
with huge dimensions is left out on purpose (it can exhaust memory in CPython as well)."""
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

EXTREMES = '''
import io
import re
import _curses

MAX, MIN = 2**31 - 1, -2**31
SMAX, SMIN = 32767, -32768
R = []


def say(*a):
    R.append(" ".join(str(x) for x in a))
    with open("result.txt", "w") as f:
        f.write(chr(10).join(R) + chr(10))


def tolerant(name, call):
    try:
        say(name, "ok", call())
    except BaseException as e:
        say(name, type(e).__name__)


w = _curses.initscr()
tolerant("resize_term neg", lambda: _curses.resize_term(SMIN, 5))
tolerant("resizeterm neg", lambda: _curses.resizeterm(SMIN, 5))
tolerant("resize_term zero", lambda: _curses.resize_term(0, 5))
for size in (MAX, 2000000000, 100000, 98304, 65544, 65536, 40000, 32769, 32768, 32767, 1000, 100):
    tolerant("tabsize %d" % size, lambda size=size: (_curses.set_tabsize(size), _curses.get_tabsize(),
                                                      w.addstr(0, 0, "a" + chr(9) + "x"), w.getyx(), w.refresh(),
                                                      w.addstr(5, 70, "a" + chr(9) + "x" + chr(9) + "y"), w.getyx(),
                                                      w.refresh()))
tolerant("tabsize 1", lambda: (_curses.set_tabsize(1), w.addstr(0, 0, "a" + chr(9) + "b"), w.getyx()))
tolerant("escdelay max", lambda: (_curses.set_escdelay(MAX), _curses.get_escdelay()))
tolerant("setsyx max", lambda: (_curses.setsyx(MAX, MAX), _curses.getsyx()))
tolerant("setsyx min", lambda: (_curses.setsyx(MIN, MIN), _curses.getsyx()))
tolerant("setsyx mixed", lambda: (_curses.setsyx(MIN, MAX), _curses.getsyx(), w.refresh()))
tolerant("setsyx 100", lambda: (_curses.setsyx(100, 100), _curses.getsyx(), w.refresh()))
tolerant("setsyx -2", lambda: (_curses.setsyx(-2, -2), _curses.getsyx(), w.refresh()))
tolerant("curs_set max", lambda: _curses.curs_set(MAX))
tolerant("curs_set min", lambda: _curses.curs_set(MIN))
tolerant("delay_output min", lambda: _curses.delay_output(MIN))
tolerant("delay_output neg", lambda: _curses.delay_output(-5))
tolerant("is_term_resized min", lambda: _curses.is_term_resized(MIN, MIN))
tolerant("is_term_resized max", lambda: _curses.is_term_resized(MAX, MAX))
tolerant("color_pair", lambda: (_curses.color_pair(MAX), _curses.color_pair(MIN), _curses.pair_number(MAX),
                                _curses.pair_number(MIN)))
tolerant("napms min", lambda: _curses.napms(MIN))
tolerant("meta min", lambda: (_curses.meta(MIN), _curses.intrflush(MIN)))
tolerant("start_color", lambda: _curses.start_color())
tolerant("init_pair max", lambda: _curses.init_pair(MAX, 1, 1))
tolerant("init_pair big", lambda: _curses.init_pair(1000000, 1, 1))
tolerant("init_pair color max", lambda: _curses.init_pair(1, MAX, 1))
tolerant("pair_content max", lambda: _curses.pair_content(MAX))
tolerant("init_color max", lambda: _curses.init_color(1, MAX, MAX, MAX))
tolerant("color_content max", lambda: _curses.color_content(MAX))
if hasattr(_curses, "assume_default_colors"):
    tolerant("assume max", lambda: _curses.assume_default_colors(MAX, MAX))
    tolerant("assume min", lambda: _curses.assume_default_colors(MIN, MIN))
    tolerant("assume neg", lambda: (_curses.assume_default_colors(-5, -7), _curses.pair_content(0)))
    tolerant("assume big", lambda: _curses.assume_default_colors(100000, 3))
blob = io.BytesIO()
w.putwin(blob)
good = blob.getvalue()


def fld(*pairs):
    data = good
    for key, val in zip(pairs[0::2], pairs[1::2]):
        data = re.sub(b"_" + key.encode() + b"=-?[0-9]+", b"_" + key.encode() + b"=" + str(val).encode(), data)
    return data


assert b"_maxy=23" in good and b"_maxx=79" in good, good[:80]
for name, data in (("garbage", b"garbage" * 100), ("zero", bytes(200)), ("ff", b"\\xff" * 4096), ("trunc 40", good[:40]),
                   ("trunc 200", good[:200]), ("maxy -5", fld("maxy", -5)), ("maxy 3", fld("maxy", 3)),
                   ("maxy 999", fld("maxy", 999)), ("maxy huge", fld("maxy", MAX)), ("maxx -5", fld("maxx", -5)),
                   ("maxx 999", fld("maxx", 999)), ("maxx 3", fld("maxx", 3)), ("maxx 32767", fld("maxx", 32767)),
                   ("both -5", fld("maxx", -5, "maxy", -5)), ("both huge", fld("maxx", MAX, "maxy", MAX)),
                   ("both min", fld("maxx", MIN, "maxy", MIN))):
    def use(data=data):
        c = _curses.getwin(io.BytesIO(data))
        r = [c.getmaxyx()]
        for f in (lambda: c.addstr(0, 0, "hi"), lambda: c.refresh(), lambda: c.instr(0, 0, 2), lambda: c.erase()):
            try:
                f()
            except BaseException as e:
                r.append(type(e).__name__)
        return r
    tolerant("getwin " + name, use)
_curses.endwin()
say("alive")
'''

CLEAN_KEYS = ("PYJVM_CURSES_TRACE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "TERMINFO", "TERMINFO_DIRS", "LINES", "COLUMNS")


@pytest.fixture(scope="module")
def kit():
    """The runtime, the self-hosted compiler and the compiled program, in a temporary directory."""
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-term-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        progs = {}
        for prog, text in (("extremes", EXTREMES),):
            src = root / f"{prog}.py"
            src.write_text(text, encoding="utf-8")
            out = root / "progs" / prog
            compile_file(src, out, "ConformanceMain")
            shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
            progs[prog] = out
        yield {"selfhosted": selfhosted, "progs": progs}


@pytest.fixture
def work():
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-term-run-") as td:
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
    crashes = list(work.glob("hs_err*"))
    if crashes:
        head = "\n".join(crashes[0].read_text(errors="replace").splitlines()[:60])
        done = (work / "result.txt").read_text() if (work / "result.txt").exists() else "(no result.txt)"
        raise AssertionError("JVM crash log in %s\n%s\nlast results:\n%s\npty output:\n%s" % (work, head, done, out[-1500:]))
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


def test_extreme_arguments_do_not_crash(kit, work):
    rc, out, before, after = _run(kit, work, "extremes")
    assert rc == 0, out
    lines = (work / "result.txt").read_text().splitlines()
    assert lines[-1] == "alive", out
    # every probe ran and gave a result or a Python exception, never a hang or a crash
    assert len(lines) >= 30, lines
    # get_tabsize returns the size asked for even where ncurses got the clamped one
    assert any(line.startswith("tabsize 2147483647 ok (None, 2147483647, ") for line in lines), lines
    assert any(line.startswith("tabsize 32768 ok (None, 32768, ") for line in lines), lines
    assert any(line.startswith("getwin garbage") for line in lines), lines
    assert before == after, (before, after, out)
