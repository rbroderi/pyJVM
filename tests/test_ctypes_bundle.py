# SPDX-License-Identifier: GPL-3.0-or-later
"""N6 ctypes ticket 10b (plan 1.10 C3): the compiled ``_ctypes`` package bundled in the build (pyJVM only).

``build_runtime`` compiles every package file and writes ``<stem>.py<major><minor>.cls`` beside the copy; ``CtypesSource``
hands the entry to ``ClassCache.bundle``, and ``ClassCache.lookup`` serves it before anything else, for exactly the digest
of the source text. What is tested: the entries exist, a first import with an empty (or disabled) cache compiles nothing,
a stale or missing entry falls back to the ordinary compile path with the same behaviour, the entries are found inside a
jar, and a package file that does not compile fails the build.

The lane is the one of the building interpreter (the ``.cls`` name and ``PYJVM_LANG_VERSION`` follow it)."""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import pytest

import pyjvm315.cli as cli
from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import build_selfhosted

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = sys.platform == "win32"
TAG = ("windows" if WINDOWS else "linux") + "-x86_64"
LIB_FILE = "pyjvm_ffi.dll" if WINDOWS else "libpyjvm_ffi.so"
NATIVE_SUB = Path("pyjvm315", "runtime", "native", TAG)
PACKAGE_SUB = Path("pyjvm315", "runtime", "ctypes")
SOURCE_PACKAGE = ROOT / "runtime" / "pyjvm315" / "runtime" / "ctypes"
LANE = "%d%d" % reference_version(sys.executable)
COLD = 900     # timeout of a run on an empty cache (the stdlib modules the package imports compile in the JVM)
WARM = 300     # timeout of a run whose cache holds the stdlib modules (one package file compiles at most)

pytestmark = pytest.mark.skipif(platform.machine().lower() not in ("amd64", "x86_64"), reason="x86_64 layout only")

# What the program prints must not depend on the compile path: values from several submodules, and the file names of the
# frames of a traceback that runs through the package ("<_ctypes.sub>").
#
# The package imports a few stdlib modules (types, weakref, struct, os and what they import). On an empty cache those are
# compiled in the JVM like every stdlib module, about a minute on Windows and not what this ticket changes, so the program
# imports them first and times only ``import _ctypes`` (printed on stderr, not compared).
MAIN = '''
import sys, time
import types, weakref, struct, os
t0 = time.perf_counter()
import _ctypes
sys.stderr.write("import-seconds %.2f\\n" % (time.perf_counter() - t0))
print("module", _ctypes.__name__, repr(_ctypes.__package__), _ctypes.basics.__package__)
print("sub", _ctypes.array.__name__, _ctypes.dll.__name__, _ctypes.primitive.__name__)
print("names", [n for n in ("sizeof", "Structure", "Union", "Array", "CFuncPtr", "POINTER", "PyObj_FromPtr") if hasattr(_ctypes, n)])
# since ticket 13 the layout modules load only when a Structure lays out its fields, so the program defines one
class I(_ctypes._SimpleCData):
    _type_ = "i"
class S(_ctypes.Structure):
    _fields_ = [("a", I), ("b", I)]
print("layout", _ctypes.sizeof(S))
try:
    _ctypes.sizeof(5)
except TypeError as e:
    tb, files = e.__traceback__, []
    while tb is not None:
        files.append(tb.tb_frame.f_code.co_filename)
        tb = tb.tb_next
    print("error", e, [f for f in files if f.startswith("<_ctypes")])
'''


def _need_helper(runtime: Path) -> None:
    if not (runtime / NATIVE_SUB / LIB_FILE).is_file():
        if os.environ.get("PYJVM_REQUIRE_RUST") == "1":
            pytest.fail("PYJVM_REQUIRE_RUST=1 but build_runtime did not install the _ctypes helper")
        pytest.skip("the _ctypes helper is not built (no cargo?); set PYJVM_REQUIRE_RUST=1 to make this a failure")


@pytest.fixture(scope="module")
def kit():
    """The built runtime, the compiler, and the program compiled with the runtime copied in."""
    with tempfile.TemporaryDirectory(prefix="pyjvm-ctypes-bundle-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        src = root / "main.py"
        src.write_text(MAIN, encoding="utf-8")
        out = root / "out" / "main"
        compile_file(src, out, "ConformanceMain")
        shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
        yield runtime, out, selfhosted, root


def _java(cp: str, cwd: Path, cache: str, timeout: int) -> tuple[subprocess.CompletedProcess, float]:
    full = os.environ.copy()
    # PYTHONDONTWRITEBYTECODE would stop the runs from filling the cache that the fallback tests start from
    for key in ("PYJVM_CTYPES_TRACE", "PYJVM_NATIVE_CACHE", "PYJVM_NATIVE_TRACE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS",
                "PYTHONDONTWRITEBYTECODE"):
        full.pop(key, None)
    # a run from a jar extracts the helper: into a cache of this run, never the user's ~/.cache/pyjvm-native (whose entry a
    # hit re-stamps once a day, which test_native_loader::test_zz_no_leftovers caught)
    full["PYJVM_NATIVE_CACHE"] = str(cwd / "native-cache")
    full["PYJVM_CACHE"] = cache
    full["PYJVM_CACHE_VERBOSE"] = "1"
    full["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    full["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    full["PYTHONIOENCODING"] = "utf-8"
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xmx1g", "-Xss64m", "-Dstdout.encoding=UTF-8",
           "-Dstderr.encoding=UTF-8", "-Dfile.encoding=UTF-8", "-Dsun.jnu.encoding=UTF-8",
           "-XX:ErrorFile=" + str(cwd / "hs_err_%p.log"), "-cp", cp, "ConformanceMain"]
    start = time.monotonic()
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, encoding="utf-8", errors="replace", env=full, timeout=timeout)
    elapsed = time.monotonic() - start
    assert not list(cwd.glob("hs_err_*.log")), "JVM crash: " + str(list(cwd.glob("hs_err_*.log")))
    assert r.returncode == 0, r.stdout + r.stderr
    return r, elapsed


def _notes(stderr: str, word: str) -> list[str]:
    """The cache notes that start with ``word`` and name a ``_ctypes`` module."""
    return [line for line in stderr.splitlines() if line.startswith("[pyjvm-cache] " + word + " <_ctypes")]


def _package_stems() -> list[str]:
    return sorted(p.stem for p in SOURCE_PACKAGE.glob("*.py"))


def _loaded_stems() -> list[str]:
    """The package modules a run that defines a Structure imports: all but _layout313 on 3.14+ (it is the 3.13 layout; ticket 13)."""
    return [s for s in _package_stems() if not (s == "_layout313" and LANE != "313")]


def _module_names() -> list[str]:
    return sorted("<_ctypes>" if s == "__init__" else "<_ctypes." + s + ">" for s in _loaded_stems())


def test_tree_holds_one_entry_per_package_file(kit):
    runtime = kit[0]
    package = runtime / PACKAGE_SUB
    assert _package_stems(), "the package sources are missing"
    for stem in _package_stems():
        entry = package / f"{stem}.py{LANE}.cls"
        data = entry.read_bytes()
        assert data[:8] == bytes.fromhex("50594A43") + (1).to_bytes(4, "big"), entry
        assert int.from_bytes(data[40:44], "big") == len(data) - 44 and data[44:48] == bytes.fromhex("CAFEBABE"), entry
    assert sorted(p.name for p in package.glob("*.cls")) == sorted(f"{s}.py{LANE}.cls" for s in _package_stems())


def _seconds(stderr: str) -> float:
    lines = [line for line in stderr.splitlines() if line.startswith("import-seconds ")]
    assert len(lines) == 1, stderr
    return float(lines[0].split()[1])


def _check_all_bundled(r: subprocess.CompletedProcess) -> None:
    bundled = _notes(r.stderr, "bundled")
    assert sorted(line.split()[-1] for line in bundled) == _module_names(), r.stderr
    assert len(bundled) == len(_loaded_stems()), r.stderr          # one note per module
    assert not _notes(r.stderr, "miss") and not _notes(r.stderr, "bundled-stale"), r.stderr


@pytest.fixture(scope="module")
def cold(kit, tmp_path_factory):
    """The first run, on an empty cache: its result, and the cache it leaves behind (stdlib entries only: a bundled hit stores nothing)."""
    _, out, selfhosted, _ = kit
    cache = tmp_path_factory.mktemp("cold-cache")
    cwd = tmp_path_factory.mktemp("cold-cwd")
    r, elapsed = _java(str(out) + os.pathsep + str(selfhosted), cwd, str(cache), COLD)
    return r, elapsed, cache


def test_cold_package_modules_are_bundled(cold):
    """Empty cache, the stdlib modules the package needs already imported: the package's own modules are all bundled hits.
    ``package_import_seconds`` is the ``import _ctypes`` statement then; it is printed, not bounded."""
    r, elapsed, _cache = cold
    _check_all_bundled(r)
    lines = r.stdout.splitlines()
    assert lines[0] == "module _ctypes '' _ctypes" and lines[-1].startswith("error "), r.stdout
    assert "['<_ctypes" in lines[-1], r.stdout      # a traceback through the package names "<_ctypes.sub>"
    print(f"cold: process_seconds {elapsed:.1f}, package_import_seconds {_seconds(r.stderr):.2f}")


# No stdlib module is imported first: this is the cold cost a user sees (the stdlib modules come precompiled; ticket 10c).
COLD_CTYPES = '''
import sys, time
t0 = time.perf_counter()
import _ctypes
t1 = time.perf_counter()
import ctypes
t2 = time.perf_counter()
sys.stderr.write("import-seconds %.2f\\n" % (t1 - t0))
sys.stderr.write("ctypes-seconds %.2f\\n" % (t2 - t0))
print("imported", ctypes.__name__)
class S(ctypes.Structure):   # the layout modules load lazily (ticket 13): a Structure brings them in
    _fields_ = [("a", ctypes.c_int)]
'''


def test_cold_whole_process_import_ctypes(kit, tmp_path):
    """Empty cache, nothing imported first. Measures and prints; asserts only that every package module is bundled."""
    runtime, _, selfhosted, _ = kit
    src = tmp_path / "coldctypes.py"
    src.write_text(COLD_CTYPES, encoding="utf-8")
    out = tmp_path / "coldctypes"
    compile_file(src, out, "ConformanceMain")
    shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    r, elapsed = _java(str(out) + os.pathsep + str(selfhosted), cwd, str(tmp_path / "empty-cache"), COLD)
    _check_all_bundled(r)
    assert r.stdout.splitlines() == ["imported ctypes"], r.stdout + r.stderr
    ctypes_line = [line for line in r.stderr.splitlines() if line.startswith("ctypes-seconds ")]
    print(f"cold whole process: process_seconds {elapsed:.1f}, import_ctypes_statement_seconds {ctypes_line[0].split()[1]}, "
          f"import__ctypes_statement_seconds {_seconds(r.stderr):.2f}")


def test_cache_off_package_modules_are_bundled(kit, cold, tmp_path):
    """PYJVM_CACHE=off: the package's modules are still bundled hits."""
    _, out, selfhosted, _ = kit
    r, elapsed = _java(str(out) + os.pathsep + str(selfhosted), tmp_path, "off", COLD)
    _check_all_bundled(r)
    assert r.stdout == cold[0].stdout
    print(f"cache off: process_seconds {elapsed:.1f}, package_import_seconds {_seconds(r.stderr):.2f}")


def _fallback_run(kit, cold, tmp_path, name: str):
    """A copy of the program tree and of the cold cache; the caller breaks the copy before the run (``prepare``)."""
    _, out, selfhosted, _ = kit
    tree = tmp_path / name
    shutil.copytree(out, tree)
    cache = tmp_path / (name + "-cache")
    shutil.copytree(cold[2], cache)
    return tree, selfhosted, cache


def test_stale_entry_falls_back(kit, cold, tmp_path):
    tree, selfhosted, cache = _fallback_run(kit, cold, tmp_path, "stale")
    target = tree / PACKAGE_SUB / "array.py"
    target.write_bytes(target.read_bytes() + b"\n# one byte more\n")
    r, _ = _java(str(tree) + os.pathsep + str(selfhosted), tmp_path, str(cache), WARM)
    assert [line.split()[-1] for line in _notes(r.stderr, "bundled-stale")] == ["<_ctypes.array>"], r.stderr
    assert [line.split()[-1] for line in _notes(r.stderr, "miss")] == ["<_ctypes.array>"], r.stderr
    assert len(_notes(r.stderr, "bundled")) == len(_loaded_stems()) - 1, r.stderr
    assert r.stdout == cold[0].stdout, r.stdout + r.stderr


def test_missing_entry_falls_back(kit, cold, tmp_path):
    tree, selfhosted, cache = _fallback_run(kit, cold, tmp_path, "missing")
    (tree / PACKAGE_SUB / f"dll.py{LANE}.cls").unlink()
    r, _ = _java(str(tree) + os.pathsep + str(selfhosted), tmp_path, str(cache), WARM)
    assert [line.split()[-1] for line in _notes(r.stderr, "miss")] == ["<_ctypes.dll>"], r.stderr
    assert not _notes(r.stderr, "bundled-stale"), r.stderr
    assert len(_notes(r.stderr, "bundled")) == len(_loaded_stems()) - 1, r.stderr
    assert r.stdout == cold[0].stdout, r.stdout + r.stderr


def test_entries_are_read_from_a_jar(kit, cold, tmp_path):
    _, out, selfhosted, _ = kit
    jar = tmp_path / "app.jar"
    seen: set[str] = set()
    with zipfile.ZipFile(jar, "w", zipfile.ZIP_DEFLATED) as z:
        for tree in (out, selfhosted):
            for p in sorted(tree.rglob("*")):
                rel = p.relative_to(tree).as_posix()
                if not p.is_dir() and rel not in seen:
                    seen.add(rel)
                    z.write(p, rel)
    assert f"pyjvm315/runtime/ctypes/__init__.py{LANE}.cls" in seen
    cache = tmp_path / "jar-cache"
    shutil.copytree(cold[2], cache)
    r, _ = _java(str(jar), tmp_path, str(cache), WARM)
    _check_all_bundled(r)
    assert r.stdout == cold[0].stdout


def test_precompile_names_the_file_that_does_not_compile(tmp_path):
    package = tmp_path / PACKAGE_SUB
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("x = 1\n", encoding="utf-8")
    (package / "broken.py").write_text("def f(:\n    pass\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match=r"broken\.py"):
        cli.precompile_runtime_sources(tmp_path)


def test_build_runtime_fails_on_a_package_file_that_does_not_compile(tmp_path, monkeypatch):
    """A fake source tree (one stub Java file, a broken package file) with javac stubbed out: the build stops at the step."""
    runtime_pkg = tmp_path / "src" / "pyjvm315" / "runtime"
    (runtime_pkg / "ctypes").mkdir(parents=True)
    (runtime_pkg / "PyRuntime.java").write_text("package pyjvm315.runtime; final class PyRuntime {}\n", encoding="utf-8")
    (runtime_pkg / "ctypes" / "__init__.py").write_text("import (\n", encoding="utf-8")
    monkeypatch.setattr(cli, "_runtime_class_source", lambda: runtime_pkg / "PyRuntime.java")
    monkeypatch.setattr(cli.shutil, "which", lambda name: "javac")
    monkeypatch.setattr(cli.subprocess, "run", lambda *a, **k: None)
    out = tmp_path / "out"
    with pytest.raises(RuntimeError, match=r"__init__\.py"):
        build_runtime(out)
    assert not list(out.rglob("*.cls"))
