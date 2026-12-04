# SPDX-License-Identifier: GPL-3.0-or-later
"""sqlite3 core rows that cannot be conformance rows (N6 ticket 4; pyJVM only, vendored library).

* A cursor whose statement ``close()`` or a re-``__init__`` finalized (plan 1.8: every statement is finalized at
  close) raises ``ProgrammingError("Cannot operate on a closed database.")`` and lets go of the statement; CPython
  returns the remaining rows (documented difference).
* Python code run during binding (``__getitem__``, ``__missing__``, the ``executemany`` iterator) that closes the
  connection: ``ProgrammingError`` (CPython 3.13-3.15 crash here, so there is no reference output).
Both used to end in a bare ``RuntimeError`` from a NullPointerException."""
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
CLOSED = "ProgrammingError Cannot operate on a closed database."

PROGRAM = '''
import sqlite3

def t(label, f):
    try:
        out = "-> " + repr(f())
    except Exception as e:
        out = "!! %s %s" % (type(e).__name__, e)
    print(label + ": " + out)

con = sqlite3.connect(":memory:")
c = con.execute("select 1 union all select 2 union all select 3")
c.fetchone()
con.__init__(":memory:")
t("reinit fetchone", c.fetchone)
t("reinit fetchall", c.fetchall)
t("reinit execute", lambda: c.execute("select 5").fetchall())
con.close()

con = sqlite3.connect(":memory:")
c = con.execute("select 1 union all select 2")
c.fetchone()
con.close()
con.__init__(":memory:")
t("close and reinit fetchall", c.fetchall)
con.close()

con = sqlite3.connect(":memory:")
class Seq:
    def __len__(self):
        return 2
    def __getitem__(self, i):
        if i == 1:
            con.close()
        return i
t("close in __getitem__", lambda: con.execute("select ?, ?", Seq()).fetchall())

con2 = sqlite3.connect(":memory:")
class Missing(dict):
    def __missing__(self, key):
        con2.close()
        return 1
t("close in __missing__", lambda: con2.execute("select :a, :b", Missing()).fetchall())

con3 = sqlite3.connect(":memory:")
con3.execute("create table t(a)")
def gen():
    yield (1,)
    con3.close()
    yield (2,)
t("close in executemany iterator", lambda: con3.executemany("insert into t values (?)", gen()))
t("closed after", lambda: con3.execute("select 1"))
print("done")
'''

EXPECTED = {
    "reinit fetchone": "!! " + CLOSED,
    "reinit fetchall": "-> []",
    "reinit execute": "-> [(5,)]",
    "close and reinit fetchall": "!! " + CLOSED,
    "close in __getitem__": "!! " + CLOSED,
    "close in __missing__": "!! " + CLOSED,
    "close in executemany iterator": "!! " + CLOSED,
    "closed after": "!! " + CLOSED,
}


@pytest.fixture(scope="module")
def output():
    with tempfile.TemporaryDirectory(prefix="pyjvm-sqlite3-core-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        out = root / "prog"
        src = root / "core.py"
        src.write_text(PROGRAM, encoding="utf-8")
        compile_file(src, out, "ConformanceMain")
        shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
        if not (out / NATIVE).is_file():
            pytest.skip("no vendored SQLite build (tools/vendor_sqlite.py)")
        env = os.environ.copy()
        for key in ("PYJVM_SQLITE3", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS"):
            env.pop(key, None)
        env["PYJVM_SQLITE3_REQUIRE"] = "vendored"
        env["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
        env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
        env["PYTHONIOENCODING"] = "utf-8"
        cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
               "-XX:ErrorFile=" + str(root / "hs_err_%p.log"), "-cp", str(out) + os.pathsep + str(selfhosted), "ConformanceMain"]
        r = subprocess.run(cmd, cwd=root, capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=300)
        assert r.returncode == 0, r.stdout + r.stderr
        assert r.stdout.splitlines()[-1] == "done", r.stdout + r.stderr
        yield dict(line.split(": ", 1) for line in r.stdout.splitlines() if ": " in line), r.stderr


@pytest.mark.parametrize("label", sorted(EXPECTED))
def test_row(output, label):
    rows, _ = output
    assert rows[label] == EXPECTED[label]


def test_no_null_pointer(output):
    rows, stderr = output
    assert not any("RuntimeError" in v or "NullPointer" in v for v in rows.values())
    assert "NullPointerException" not in stderr
