# SPDX-License-Identifier: GPL-3.0-or-later
"""The standard library's own users of ``_curses`` under pyJVM (N6 curses plan ticket 9; Linux only).

Only 3.13 has ``_pyrepl.curses``, which prefers ``_curses`` and falls back to ``_pyrepl._minimal_curses`` (that needs
``_ctypes``); 3.14 and 3.15 replaced it with the pure-Python ``_pyrepl.terminfo`` and never import ``_curses``. The plan
says 3.13 and 3.14 both; the lane's own ``Lib/_pyrepl`` decides. The program imports the modules that can reach
``_curses`` (and ``curses``), prints one line per import and, where ``_pyrepl.curses`` exists, whether its four names are the
``_curses`` objects. The same program runs under the lane's CPython (the interpreter running pytest) for the expected
lines; on 3.13 the identities must also be true and ``_pyrepl._minimal_curses`` must not have been loaded.
``_pyrepl.unix_console`` and ``_pyrepl.unix_eventqueue`` are left out on purpose: under pyJVM they stop at the missing
``unicodedata`` module (lanes 3.14 and 3.15 and, for ``unix_console``, 3.13), which has nothing to do with curses.
Nothing is drawn: the imports touch no terminal. Every run has a timeout, stdin is /dev/null, files live in a temporary
directory removed at the end."""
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

pytestmark = pytest.mark.skipif(sys.platform != "linux" or platform.machine().lower() not in ("amd64", "x86_64"),
                                reason="the system ncursesw is bound on Linux x86-64 only")

PROGRAM = '''
import sys


def imp(name):
    try:
        __import__(name)
    except ImportError as e:
        return "%s %s" % (type(e).__name__, e.name)
    return "ok"


print("_curses", imp("_curses"))
print("curses", imp("curses"))
for name in ("_pyrepl.curses", "_pyrepl.terminfo"):
    print(name, imp(name))
if "_pyrepl.curses" in sys.modules:
    pc = sys.modules["_pyrepl.curses"]
    import _curses
    print("uses _curses", [getattr(pc, n) is getattr(_curses, n) for n in ("setupterm", "tigetstr", "tparm", "error")])
    print("minimal loaded", "_pyrepl._minimal_curses" in sys.modules)
print("end")
'''

CLEAN_KEYS = ("PYJVM_CURSES_TRACE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "TERMINFO", "TERMINFO_DIRS", "LINES", "COLUMNS")


@pytest.fixture(scope="module")
def kit():
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-stdlib-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        src = root / "pyrepl.py"
        src.write_text(PROGRAM, encoding="utf-8")
        out = root / "prog"
        compile_file(src, out, "ConformanceMain")
        shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
        yield {"selfhosted": selfhosted, "prog": out, "src": src}


def _env():
    env = os.environ.copy()
    for key in CLEAN_KEYS:
        env.pop(key, None)
    env["TERM"] = "xterm"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def test_pyrepl_and_curses_imports_match_the_lane_reference(kit):
    ref = subprocess.run([sys.executable, str(kit["src"])], env=_env(), stdin=subprocess.DEVNULL, capture_output=True,
                         text=True, timeout=120)
    assert ref.returncode == 0, ref.stderr
    env = _env()
    env["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-stdlib-run-") as td:
        cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
               "-XX:ErrorFile=" + str(Path(td) / "hs_err_%p.log"),
               "-cp", str(kit["prog"]) + os.pathsep + str(kit["selfhosted"]), "ConformanceMain"]
        jvm = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=240, cwd=td)
        assert not list(Path(td).glob("hs_err*"))
    assert jvm.returncode == 0, jvm.stderr[-1500:]
    assert jvm.stdout == ref.stdout, "pyJVM:\n%s\nreference:\n%s" % (jvm.stdout, ref.stdout)
    lines = jvm.stdout.splitlines()
    assert lines[0] == "_curses ok" and lines[-1] == "end"
    if sys.version_info[:2] == (3, 13):
        assert "uses _curses [True, True, True, True]" in lines
        assert "minimal loaded False" in lines
    else:
        assert "_pyrepl.curses ModuleNotFoundError _pyrepl.curses" in lines
