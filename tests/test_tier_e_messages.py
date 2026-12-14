# SPDX-License-Identifier: GPL-3.0-or-later
"""Q2 G2-12: the ``ModuleNotFoundError`` of a tier E module (``_testinternalcapi``, ``_tkinter``, ``readline``,
``_testcapi``) keeps CPython's type and ``name`` and says why pyJVM lacks the module. The hook is
``UnsupportedModules.java``, a wrapper of importlib's ``_find_and_load``: only the message changes, on the same
exception object; everything else passes through.

Lanes 313 and 314 compile every stdlib module they import at run time (the build holds only the 3.15 jar), so the
programs that run on every lane import only ``sys``; the ones that need ``importlib``, ``tkinter`` or ``traceback`` run
once, on the host lane."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

import pytest

from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import build_selfhosted

ROOT = Path(__file__).resolve().parent.parent
JAVA_SOURCE = ROOT / "runtime" / "pyjvm315" / "runtime" / "UnsupportedModules.java"

REASONS = {
    "_testinternalcapi": "it exposes internals of the C interpreter that pyJVM does not have",
    "_tkinter": "pyJVM has no Tcl/Tk binding",
    "readline": "no line-editing library is bound yet; planned over JLine",
    "_testcapi": "the C API test module; C extensions are track C of the native-extensions plan",
}
NAMES = sorted(REASONS)
MARKERS = ("cpython", "implementation detail", "refcount")


def _text(name: str) -> str:
    return "No module named '%s' (not supported on pyJVM: %s)" % (name, REASONS[name])


COMMON = '''
import sys

def check(form, name, text, e):
    got = (type(e).__name__, e.args == (text,), e.msg == text, str(e) == text, e.name == name, e.path is None,
           isinstance(e, ImportError))
    want = ("ModuleNotFoundError", True, True, True, True, True, True)
    print(name, form, "ok" if got == want else got, flush=True)
'''

PROGRAM_FORMS = COMMON + '''
for name, text in %(pairs)s:
    try:
        exec("import " + name)
    except ModuleNotFoundError as e:
        check("import", name, text, e)
    try:
        exec("from " + name + " import something")
    except ImportError as e:
        check("from", name, text, e)
    try:
        __import__(name)
    except ImportError as e:
        check("__import__", name, text, e)
    try:
        exec("import " + name + ".sub")
    except ModuleNotFoundError as e:
        check("dotted", name, text, e)
    try:
        exec("import " + name + " as alias")
    except ModuleNotFoundError as e:
        check("as", name, text, e)
    assert name not in sys.modules
try:
    import nosuchmodule_xyz
except ModuleNotFoundError as e:
    print("plain", e.args == ("No module named 'nosuchmodule_xyz'",), e.name, e.path, str(e))
try:
    import nosuchmodule_xyz.sub
except ModuleNotFoundError as e:
    print("plain-dotted", e.name, str(e))
'''

PROGRAM_PATH = '''
import sys
sys.path.insert(0, %(root)r)
for name in %(names)r:
    m = __import__(name)
    print(name, m.MARK, m.__name__)
'''

PROGRAM_HOST = COMMON + '''
import importlib, importlib.util
for name, text in %(pairs)s:
    try:
        importlib.import_module(name)
    except ModuleNotFoundError as e:
        check("import_module", name, text, e)
    print(name, "find_spec", importlib.util.find_spec(name))
try:
    import tkinter
except ModuleNotFoundError as e:
    check("tkinter", "_tkinter", %(tk)r, e)
try:
    importlib.import_module("nosuchmodule_xyz")
except ModuleNotFoundError as e:
    print("plain", str(e))

import traceback
for name, text in %(pairs)s:
    try:
        __import__(name)
    except ModuleNotFoundError as e:
        # 3.15's traceback replaces the message of a missing standard library module with the text of
        # _missing_stdlib_info; 3.13 and 3.14 print str(e). The line is the same on every lane.
        print("traceback", name, traceback.format_exception_only(e) == ["ModuleNotFoundError: " + text + "\\n"])
if sys.version_info >= (3, 15):
    import _missing_stdlib_info
    print("info", _missing_stdlib_info._MISSING_STDLIB_MODULE_MESSAGES == dict(%(pairs)s))
'''

PROGRAM_FRAMES = '''
import sys

def names(tb):
    out = []
    while tb is not None:
        out.append(tb.tb_frame.f_code.co_name)
        tb = tb.tb_next
    return out

try:
    import nosuchmodule_xyz
except ModuleNotFoundError as e:
    print("frames", names(e.__traceback__))
try:
    exec("import nosuchmodule_xyz")
except ModuleNotFoundError as e:
    print("frames", names(e.__traceback__))
'''


def _lanes() -> list[str]:
    found: dict[tuple[int, int], str] = {}
    candidates = [sys.executable, shutil.which("python3.13"), shutil.which("python3.14"), shutil.which("python3.15")]
    for base in (ROOT, Path(os.environ.get("PYJVM_MAIN", ROOT))):
        for ver in ("313", "314", "315"):
            for rel in ("Scripts/python.exe", "bin/python"):
                candidates.append(str(base / (".venv" + ver) / rel))
    for exe in candidates:
        if not exe or not Path(exe).exists():
            continue
        try:
            found.setdefault(reference_version(exe), exe)
        except (subprocess.CalledProcessError, OSError):
            continue
    return [exe for version, exe in sorted(found.items()) if version >= (3, 13)]


@pytest.fixture(scope="module")
def jvm_kit():
    with tempfile.TemporaryDirectory(prefix="pyjvm-tiere-test-") as td:
        runtime = Path(td) / "runtime"
        build_runtime(runtime)
        yield runtime, build_selfhosted(Path(td) / "selfhosted")


def _compile(jvm_kit, tmp_path: Path, name: str, text: str) -> Path:
    runtime, _ = jvm_kit
    src = tmp_path / (name + ".py")
    src.write_text(text, encoding="utf-8")
    classes = tmp_path / ("classes-" + name)
    compile_file(src, classes, "TierEMain")
    shutil.copytree(runtime / "pyjvm315", classes / "pyjvm315", dirs_exist_ok=True)
    return classes


def _run_jvm(classes: Path, selfhosted: Path, python_exe: str) -> list[str]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(python_exe)
    env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(python_exe)
    cp = os.pathsep.join([str(classes), str(selfhosted)])
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-cp", cp, "TierEMain"]
    proc = subprocess.run(cmd, cwd=classes, env=env, capture_output=True, encoding="utf-8", errors="replace",
                          timeout=900)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.replace("\r\n", "\n").splitlines()


def _pairs() -> str:
    return repr([(n, _text(n)) for n in NAMES])


@pytest.mark.parametrize("python_exe", _lanes())
def test_every_import_form_carries_the_reason(python_exe, jvm_kit, tmp_path):
    classes = _compile(jvm_kit, tmp_path, "prog_forms", PROGRAM_FORMS % {"pairs": _pairs()})
    lines = _run_jvm(classes, jvm_kit[1], python_exe)
    forms = ["import", "from", "__import__", "dotted", "as"]
    assert lines[: len(NAMES) * len(forms)] == ["%s %s ok" % (n, f) for n in NAMES for f in forms]
    assert lines[len(NAMES) * len(forms):] == [
        "plain True nosuchmodule_xyz None No module named 'nosuchmodule_xyz'",
        "plain-dotted nosuchmodule_xyz No module named 'nosuchmodule_xyz'",
    ]


@pytest.mark.parametrize("python_exe", _lanes())
def test_a_module_of_that_name_on_sys_path_imports(python_exe, jvm_kit, tmp_path):
    root = tmp_path / "shadow"
    root.mkdir()
    for n in NAMES:
        (root / (n + ".py")).write_text("MARK = 'from-path'\n", encoding="utf-8")
    classes = _compile(jvm_kit, tmp_path, "prog_path", PROGRAM_PATH % {"root": str(root), "names": NAMES})
    lines = _run_jvm(classes, jvm_kit[1], python_exe)
    assert lines == ["%s from-path %s" % (n, n) for n in NAMES]


def test_import_module_find_spec_tkinter_and_traceback(jvm_kit, tmp_path):
    python_exe = sys.executable
    program = PROGRAM_HOST % {"pairs": _pairs(), "tk": _text("_tkinter")}
    classes = _compile(jvm_kit, tmp_path, "prog_host", program)
    lines = _run_jvm(classes, jvm_kit[1], python_exe)
    want = []
    for n in NAMES:
        want += ["%s import_module ok" % n, "%s find_spec None" % n]
    want += ["_tkinter tkinter ok", "plain No module named 'nosuchmodule_xyz'"]
    want += ["traceback %s True" % n for n in NAMES]
    if sys.version_info >= (3, 15):
        want += ["info True"]
    assert lines == want


@pytest.mark.parametrize("python_exe", _lanes())
def test_traceback_of_an_ordinary_failed_import_is_unchanged(python_exe, jvm_kit, tmp_path):
    # the frame list was measured on the base commit cce7d66, before the hook existed (the hook adds no frame)
    classes = _compile(jvm_kit, tmp_path, "prog_frames", PROGRAM_FRAMES)
    lines = _run_jvm(classes, jvm_kit[1], python_exe)
    inner = ["__import__", "_gcd_import", "_find_and_load", "_find_and_load_unlocked"]
    assert lines[0] == "frames " + repr(["<module>"] + inner)
    assert lines[1] == lines[0]


def test_table_is_the_confirmed_tier_e_names():
    source = JAVA_SOURCE.read_text(encoding="utf-8")
    table = dict(re.findall(r'"([A-Za-z_]+)",\s*"([^"]+)"', source[source.index("Map.of("):]))
    assert table == REASONS
    for reason in table.values():
        assert not any(m in reason.lower() for m in MARKERS), reason
    rows = [json.loads(line.rstrip(",")) for line in
            (ROOT / "tools" / "phase4_modules.json").read_text(encoding="utf-8").splitlines()
            if line.startswith('{"module"')]
    tier_e = {i for r in rows if r["tier"] == "E" and not r.get("proposed") for i in r["imports"]}
    # `tkinter` is a pure-Python package: its import fails on `_tkinter`, which is the table's name
    assert set(table) == tier_e - {"tkinter"}
