# SPDX-License-Identifier: GPL-3.0-or-later
"""R1-01 (Q2 E1): ``ExtensionRegistry`` is the one table of the runtime's own modules.

The set of built-in modules must be exactly what it was before the registry (the golden lists of ticket T0,
``work/q2/builtin_names_<os>.txt``), every one of them must import on this OS, another OS's module must raise the same
``ModuleNotFoundError`` as before, and building the table must not load a class of another OS. A program compiled with
an extension module (``ext_modules``) imports it through ``PyRuntime.importNative``; until extension modules can be
loaded (Q2 E3) that raises ``ModuleNotFoundError``.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

import pytest

from pyjvm315.classfile import DEFAULT_TARGET
from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import build_selfhosted

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = sys.platform == "win32"
GOLDEN = ROOT / "work" / "q2" / ("builtin_names_windows.txt" if WINDOWS else "builtin_names_linux.txt")
OTHER_OS_MODULE = "fcntl" if WINDOWS else "winreg"
# The classes behind the names the registry registers only on the other OS (PosixModule is shared: nt uses it).
OTHER_OS_CLASSES = (
    ("PosixSocketModule", "PosixSubprocessModule", "PosixFcntlModule", "PosixAccounts", "PosixResourceModule",
     "PosixTermiosModule", "PosixCursesModule", "PosixCursesPanel") if WINDOWS else
    ("WindowsSocketModule", "WindowsNtModule", "WindowsRegModule", "WindowsWinApiModule", "WindowsMsvcrtModule",
     "WindowsOverlappedModule"))


class Kit:
    def __init__(self, runtime: Path, selfhosted: Path, base: Path):
        self.runtime, self.selfhosted, self.base = runtime, selfhosted, base
        self.lane = sys.executable
        self.stdlib = os.environ.get("PYJVM_STDLIB") or reference_stdlib(self.lane)
        self.count = 0

    def program(self, source: str, ext_modules: dict[str, str] | None = None) -> Path:
        self.count += 1
        out = self.base / f"prog{self.count}"
        src = out.with_suffix(".py")
        src.write_text(textwrap.dedent(source), encoding="utf-8")
        out.mkdir()
        compile_file(src, out, "ConformanceMain", target=DEFAULT_TARGET, ext_modules=ext_modules)
        shutil.copytree(self.runtime / "pyjvm315", out / "pyjvm315")
        return out

    def run(self, program: Path, *, class_log: bool = False) -> subprocess.CompletedProcess[str]:
        env = {**os.environ, "PYJVM_STDLIB": self.stdlib, "PYJVM_LANG_VERSION": "%d.%d" % reference_version(self.lane),
               "XDG_CACHE_HOME": str(self.base / "user-cache"), "PYJVM_NATIVE_CACHE": str(self.base / "native-cache"),
               "PYTHONIOENCODING": "utf-8"}
        env.pop("JDK_JAVA_OPTIONS", None)
        if class_log:   # relative path: the JVM runs in the program's directory, and a drive letter in -Xlog output is fragile
            env["JDK_JAVA_OPTIONS"] = "-Xlog:class+load:file=classload.log"
        classpath = os.pathsep.join([str(program), str(self.selfhosted)])
        return subprocess.run(["java", "--enable-native-access=ALL-UNNAMED", "-Xverify:all", "-Xss64m", "-Dstdout.encoding=UTF-8",
                               "-cp", classpath, "ConformanceMain"],
                              capture_output=True, encoding="utf-8", errors="replace", cwd=program, env=env, timeout=900)


@pytest.fixture(scope="module")
def kit():
    with tempfile.TemporaryDirectory(prefix="pyjvm-extreg-test-") as td:
        runtime = Path(td) / "runtime"
        build_runtime(runtime)
        selfhosted = build_selfhosted(Path(td) / "selfhosted")
        base = Path(td) / "work"
        base.mkdir()
        yield Kit(runtime, selfhosted, base)


EVERY_NAME = """
    import sys, _imp
    import importlib.machinery
    names = sorted(sys.builtin_module_names)
    print("NAMES " + " ".join(names))
    for n in names:
        try:
            spec = importlib.machinery.BuiltinImporter.find_spec(n)
            created = _imp.create_builtin(spec)
            m = __import__(n) if "." not in n else sys.modules[n]
            print("IMPORT", n, _imp.is_builtin(n), spec.origin, created is sys.modules[n], m is created, created.__name__ == n)
        except BaseException as e:
            print("FAILED", n, type(e).__name__, e)
    for n in ("math", "fastmath", "%(other)s"):
        print("IS_BUILTIN", n, _imp.is_builtin(n))
    try:
        import %(other)s
    except ModuleNotFoundError as e:
        print("OTHER", type(e).__name__, e, e.name)
    else:
        print("OTHER imported")
"""


def test_builtin_modules_are_unchanged_and_import(kit):
    if reference_version(kit.lane) != (3, 15):
        pytest.skip("the golden lists (work/q2/builtin_names_*.txt) are of the 3.15 lane")
    golden = GOLDEN.read_text(encoding="utf-8").split()
    assert golden == sorted(golden) and len(golden) > 60
    program = kit.program(EVERY_NAME % {"other": OTHER_OS_MODULE})
    proc = kit.run(program, class_log=True)
    assert proc.returncode == 0, proc.stderr
    lines = proc.stdout.splitlines()
    assert lines[0] == "NAMES " + " ".join(golden)
    imported = [line for line in lines if line.startswith(("IMPORT ", "FAILED "))]
    assert imported == [f"IMPORT {n} 1 built-in True True True" for n in golden], [line for line in imported if not line.endswith(" True True True")]
    assert [line for line in lines if line.startswith("IS_BUILTIN")] == [
        "IS_BUILTIN math 1", "IS_BUILTIN fastmath 0", f"IS_BUILTIN {OTHER_OS_MODULE} 0"]
    assert lines[-1] == f"OTHER ModuleNotFoundError No module named '{OTHER_OS_MODULE}' {OTHER_OS_MODULE}"
    log = (program / "classload.log").read_text(encoding="utf-8", errors="replace")
    assert "pyjvm315.runtime.ExtensionRegistry " in log      # proves the log covers the runtime
    loaded = re.findall(r"pyjvm315\.runtime\.(\w+)[ $]", log)
    other = "Posix" if WINDOWS else "Windows"
    wrong = sorted({c for c in loaded if c in OTHER_OS_CLASSES or (not WINDOWS and c.startswith(other))})
    assert not wrong, f"classes of the other OS loaded: {wrong}"


STATIC_IMPORTS = """
    import sys
    for attempt in ("import", "from"):
        try:
            if attempt == "import":
                import fastmath
            else:
                from fastmath import gcd
        except ModuleNotFoundError as e:
            print(attempt, type(e).__name__, e, e.name, "fastmath" in sys.modules)
    try:
        import %(other)s
    except ModuleNotFoundError as e:
        print("other", type(e).__name__, e, e.name)
    import math
    print(math.gcd(12, 18))
"""


def test_extension_module_compiled_with_ext_modules_is_not_found_until_loadable(kit, tmp_path):
    """``import fastmath`` compiled to ``importNative`` reaches the registry, which does not know it (until E3); an other
    OS's built-in name compiled the same way gets the registry's error, the text CPython gives for a missing module."""
    archive = str(tmp_path / "fastmath.jar")
    program = kit.program(STATIC_IMPORTS % {"other": OTHER_OS_MODULE}, {"fastmath": archive, OTHER_OS_MODULE: archive})
    proc = kit.run(program)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        "import ModuleNotFoundError No module named 'fastmath' fastmath False",
        "from ModuleNotFoundError No module named 'fastmath' fastmath False",
        f"other ModuleNotFoundError No module named '{OTHER_OS_MODULE}' {OTHER_OS_MODULE}",
        "6",
    ]
