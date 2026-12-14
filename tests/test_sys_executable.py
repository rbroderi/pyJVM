# SPDX-License-Identifier: GPL-3.0-or-later
"""Q2 G2-2: ``sys.executable`` and ``sys._base_executable`` are the ``pyjvm.executable`` system property when it is set,
else the empty string (CPython's value when it cannot find its own executable); ``platform.libc_ver()`` and
``sysconfig`` still work with the empty value.

Lanes 313 and 314 compile every stdlib module they import at run time (the build holds only the 3.15 jar), so the program
that runs on every lane imports only ``sys``; the ``platform``/``sysconfig`` program runs once, on the host lane."""
from __future__ import annotations

import os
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

SYS_PROGRAM = textwrap.dedent('''
    import sys
    print(repr(sys.executable))
    print(repr(sys._base_executable))
''').lstrip("\n")

PLATFORM_PROGRAM = textwrap.dedent('''
    import platform, sysconfig
    print(platform.libc_ver())
    try:
        print(sysconfig.get_config_var("BINDIR") is not None)
    except ModuleNotFoundError as exc:
        print("no", exc.name)
''').lstrip("\n")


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
    with tempfile.TemporaryDirectory(prefix="pyjvm-sysexe-test-") as td:
        runtime = Path(td) / "runtime"
        build_runtime(runtime)
        yield runtime, build_selfhosted(Path(td) / "selfhosted")


def _compile(jvm_kit, tmp_path: Path, name: str, text: str) -> Path:
    runtime, _ = jvm_kit
    src = tmp_path / (name + ".py")
    src.write_text(text, encoding="utf-8")
    classes = tmp_path / ("classes-" + name)
    compile_file(src, classes, "SysExeMain")
    shutil.copytree(runtime / "pyjvm315", classes / "pyjvm315", dirs_exist_ok=True)
    return classes


def _run_jvm(classes: Path, selfhosted: Path, python_exe: str, props: list[str]) -> list[str]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(python_exe)
    env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(python_exe)
    cp = os.pathsep.join([str(classes), str(selfhosted)])
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", *props,
           "-cp", cp, "SysExeMain"]
    proc = subprocess.run(cmd, cwd=classes, env=env, capture_output=True, encoding="utf-8", errors="replace",
                          timeout=600)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.replace("\r\n", "\n").splitlines()


@pytest.mark.parametrize("python_exe", _lanes())
def test_executable_empty_unless_property_set(python_exe, jvm_kit, tmp_path):
    classes = _compile(jvm_kit, tmp_path, "prog_sys", SYS_PROGRAM)
    selfhosted = jvm_kit[1]
    # no property: both names are the empty string
    assert _run_jvm(classes, selfhosted, python_exe, []) == ["''", "''"]
    # the property wins when set, for both names
    fake = tmp_path / "fake-pyjvm-launcher"
    fake.write_bytes(b"")
    shown = repr(str(fake))
    assert _run_jvm(classes, selfhosted, python_exe, ["-Dpyjvm.executable=" + str(fake)]) == [shown, shown]


def test_libc_ver_and_sysconfig_with_empty_executable(jvm_kit, tmp_path):
    python_exe = sys.executable
    classes = _compile(jvm_kit, tmp_path, "prog_platform", PLATFORM_PROGRAM)
    libc, config = _run_jvm(classes, jvm_kit[1], python_exe, [])
    if sys.platform == "win32":
        assert libc == "('', '')"
        # sysconfig's _init_non_posix imports the C module _sysconfig, which pyJVM does not have yet (a gap outside
        # this ticket, whatever sys.executable is). The allowance must not outlive the gap.
        assert config != "True", "_sysconfig is importable now: remove the Windows allowance for 'no _sysconfig' here"
        assert config == "no _sysconfig"
    else:
        ref = subprocess.run([python_exe, "-c", "import platform; print(platform.libc_ver())"], capture_output=True,
                             encoding="utf-8", timeout=120)
        assert ref.returncode == 0, ref.stderr
        assert libc == ref.stdout.strip()
        assert config == "True"
