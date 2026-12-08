# SPDX-License-Identifier: GPL-3.0-or-later
"""N6 ctypes ticket 10c: every Python source pyJVM ships is compiled at build time (pyJVM only).

``build_runtime`` writes ``pyjvm315/runtime/stdlib/stdlib<major><minor>.jar`` (the building interpreter's Lib and importlib's
frozen modules, ``pyjvm315.stdlib_bundle``), ``pyjvm315/runtime/build.key``, a ``.py<major><minor>.cls`` beside every runtime
``.py`` it copies (``ctypes/``, ``cjk/``) and ``embedded/<name>.py<major><minor>.cls`` for the sources held in runtime classes
(``_typing``, the jar finder's helper). What is tested: the build tree, a cold process with an empty cache compiles nothing
shipped (``[pyjvm-cache] miss`` never names a shipped source), a function of a precompiled module has its real file name,
both compiler backends use the entries, the runtime packed into one jar still finds the archive, a different Lib file, a
foreign build key and a missing archive fall back to compiling, ``PYJVM_STDLIB_JAR`` still comes first, and the build fails
when a shipped source has no class. The lane is the one of the building interpreter."""
from __future__ import annotations

import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import time
import zipfile
from pathlib import Path

import pytest

import pyjvm315.cli as cli
from pyjvm315 import stdlib_bundle
from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.exec_compile import compile_for_exec
from pyjvm315.hostver import reference_version
from pyjvm315.jarbuild import build_jar
from pyjvm315.selfhost import build_selfhosted

ROOT = Path(__file__).resolve().parent.parent
LANE = "%d%d" % sys.version_info[:2]
LIB = Path(sysconfig.get_path("stdlib"))
RUNTIME_SUB = Path("pyjvm315", "runtime")
JAR_SUB = RUNTIME_SUB / "stdlib" / f"stdlib{LANE}.jar"
FAST = 120      # timeout of a run that compiles nothing
SLOW = 900      # timeout of a run that falls back to compiling in the JVM

pytestmark = pytest.mark.skipif(platform.machine().lower() not in ("amd64", "x86_64"), reason="x86_64 layout only")

# The shipped sources a cold `import ctypes`, a CJK codec and print() reach; the program prints values from them and the
# file names of a frame of a precompiled module, which must be that file's real path (the build's placeholder replaced).
MAIN = '''
import sys
print(1)
import ctypes, encodings.cp932, json.decoder, textwrap
print("ctypes", ctypes.sizeof(ctypes.c_int) == 4, "cp932", "\\u3042".encode("cp932"))
print("textwrap", textwrap.fill("a b c", 3).splitlines())
code = json.decoder.JSONDecoder.decode.__code__
print("file", code.co_filename == json.decoder.__file__, code.co_filename.endswith("decoder.py"))
try:
    json.loads("{")
except json.JSONDecodeError as e:
    tb, files = e.__traceback__, []
    while tb is not None:
        files.append(tb.tb_frame.f_code.co_filename)
        tb = tb.tb_next
    decoder = [f for f in files if f.endswith("decoder.py")]
    print("traceback", len(decoder) > 0 and all(f == json.decoder.__file__ for f in decoder))
'''


def _shipped_miss(stderr: str, lib: Path) -> list[str]:
    """``miss`` notes for a shipped source: a file of the Lib in use, a frozen module, or a runtime module (``<_name>``:
    ``<_ctypes...>``, ``<_codecs_jp>``, ``<_multibytecodec>``, ``<_typing>``)."""
    out = []
    for line in stderr.splitlines():
        if line.startswith("[pyjvm-cache] miss "):
            name = line[len("[pyjvm-cache] miss "):]
            if name.startswith(("<frozen ", "<_", str(lib))):
                out.append(name)
    return out


@pytest.fixture(scope="module")
def kit():
    with tempfile.TemporaryDirectory(prefix="pyjvm-stdlib-bundle-") as td:
        root = Path(td)
        runtime = root / "runtime"
        start = time.monotonic()
        build_runtime(runtime)
        print(f"build_runtime {time.monotonic() - start:.1f} s")
        selfhosted = build_selfhosted(root / "selfhosted")
        src = root / "src" / "bundlemain.py"
        src.parent.mkdir()
        src.write_text(MAIN, encoding="utf-8")
        out = root / "out" / "main"
        compile_file(src, out, "ConformanceMain")
        shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
        yield runtime, out, selfhosted, root


def _java(cp: str, cwd: Path, cache: str, timeout: int, *, lib: Path = LIB, extra: dict | None = None) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYJVM_")}
    for key in ("JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "PYTHONDONTWRITEBYTECODE"):
        env.pop(key, None)
    env.update(PYJVM_CACHE=cache, PYJVM_CACHE_VERBOSE="1", PYJVM_LANG_VERSION="%d.%d" % reference_version(sys.executable),
               PYJVM_STDLIB=str(lib), PYTHONIOENCODING="utf-8")
    # a run from a jar extracts the native helpers (import ctypes): into the test's own directory, never the user's
    # ~/.cache/pyjvm-native, which test_native_loader::test_zz_no_leftovers checks
    env["PYJVM_NATIVE_CACHE"] = str(cwd / "native-cache")
    env.update(extra or {})
    cwd.mkdir(parents=True, exist_ok=True)
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xmx1g", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-XX:ErrorFile=" + str(cwd / "hs_err_%p.log"), "-cp", cp, "ConformanceMain"]
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=timeout)
    assert not list(cwd.glob("hs_err_*.log")), "JVM crash"
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def _expected() -> str:
    r = subprocess.run([sys.executable, "-c", MAIN], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return r.stdout


def _bundled(stderr: str) -> list[str]:
    return [line.split(" ", 2)[2] for line in stderr.splitlines() if line.startswith("[pyjvm-cache] bundled ")]


def test_build_tree(kit):
    runtime = kit[0]
    rt = runtime / RUNTIME_SUB
    key = (rt / "build.key").read_text(encoding="ascii").strip()
    with zipfile.ZipFile(runtime / JAR_SUB) as z:
        manifest = z.read(stdlib_bundle.MANIFEST).decode("utf-8").splitlines()
        names = set(z.namelist())
        entry = z.read("lib/os.py.cls")
    assert manifest[:3] == ["pyjvm-stdlib\t1", "lang\t%d.%d" % sys.version_info[:2], f"build\t{key}"]
    for wanted in ("frozen/importlib._bootstrap.cls", "frozen/importlib._bootstrap_external.cls", "lib/os.py.cls",
                   "lib/encodings/cp932.py.cls", "lib/ctypes/__init__.py.cls", "lib/json/decoder.py.cls"):
        assert wanted in names
    assert not any(n.startswith("lib/test/") for n in names)
    assert entry[:8] == bytes.fromhex("50594A43") + (1).to_bytes(4, "big")
    assert entry[8:40] == hashlib.sha256((LIB / "os.py").read_bytes()).digest()
    # every module of the library is either in the archive or listed with its reason
    files, _ = stdlib_bundle.sources(LIB)
    listed = {line.split("\t")[1] for line in manifest if line.startswith("module\t")}
    not_compiled = {line[len("# not compiled "):].split(":")[0] for line in manifest if line.startswith("# not compiled ")}
    assert {f"lib/{f}" for f in files} == (listed | not_compiled) - {"frozen/importlib._bootstrap", "frozen/importlib._bootstrap_external"}
    for py in rt.rglob("*.py"):
        assert py.with_name(f"{py.name}{LANE}.cls").is_file(), py
    assert sorted(p.name for p in (rt / "embedded").iterdir()) == sorted([f"_typing.py{LANE}.cls", f"pyjvm.jarimport.py{LANE}.cls"])


def test_placeholder_rename_gives_the_bytes_of_a_direct_compile():
    """The runtime replaces the one file-name constant; the same replacement in Python gives a direct compile's bytes."""
    for rel in ("json/decoder.py", "textwrap.py", "encodings/cp932.py"):
        text = (LIB / rel).read_bytes().decode("utf-8")
        real = str(LIB / rel)
        direct = compile_for_exec(text, real, "exec")
        bundled = compile_for_exec(text, stdlib_bundle.PLACEHOLDER + rel, "exec")
        old, new = (stdlib_bundle.PLACEHOLDER + rel).encode("utf-8"), real.encode("utf-8")
        marker = b"\x01" + len(old).to_bytes(2, "big") + old
        assert bundled.count(marker) == 1, rel
        assert bundled.replace(marker, b"\x01" + len(new).to_bytes(2, "big") + new) == direct, rel


@pytest.fixture(scope="module")
def cold(kit, tmp_path_factory):
    _, out, selfhosted, _ = kit
    cache = tmp_path_factory.mktemp("cold-cache")
    start = time.monotonic()
    r = _java(str(out) + os.pathsep + str(selfhosted), tmp_path_factory.mktemp("cold-cwd"), str(cache), FAST)
    return r, time.monotonic() - start


def test_cold_process_compiles_no_shipped_source(cold):
    r, elapsed = cold
    assert r.stdout == _expected(), r.stdout + r.stderr
    assert _shipped_miss(r.stderr, LIB) == [], r.stderr
    bundled = _bundled(r.stderr)
    for name in ("<frozen importlib._bootstrap>", "<frozen importlib._bootstrap_external>", "<_ctypes>", "<_codecs_jp>",
                 "<_multibytecodec>", str(LIB / "encodings" / "cp932.py"), str(LIB / "json" / "decoder.py")):
        assert name in bundled, (name, r.stderr)
    print(f"cold process {elapsed:.1f} s")


def test_cache_off_and_host_backend_use_the_entries(kit, cold, tmp_path):
    """PYJVM_CACHE=off; then the host-Python backend (no stage 1 on the class path): the shipped modules come from the
    build there too. The host interpreter is still needed for code made at run time (namedtuple's ``eval``)."""
    _, out, selfhosted, _ = kit
    r = _java(str(out) + os.pathsep + str(selfhosted), tmp_path / "off", "off", FAST)
    assert r.stdout == cold[0].stdout and _shipped_miss(r.stderr, LIB) == []
    r = _java(str(out), tmp_path / "host", str(tmp_path / "host-cache"), SLOW,
              extra={"PYJVM_COMPILER": "host", "PYJVM_HOME": str(ROOT), "PYJVM_PYTHON": sys.executable})
    assert r.stdout == cold[0].stdout and _shipped_miss(r.stderr, LIB) == [], r.stderr
    for name in ("<frozen importlib._bootstrap>", "<_ctypes>", "<_codecs_jp>", str(LIB / "json" / "decoder.py")):
        assert name in _bundled(r.stderr), (name, r.stderr)


def test_runtime_packed_in_one_jar(kit, cold, tmp_path):
    _, out, selfhosted, _ = kit
    jar = tmp_path / "app.jar"
    seen: set[str] = set()
    with zipfile.ZipFile(jar, "w", zipfile.ZIP_DEFLATED) as z:
        for tree in (out, selfhosted):
            for p in sorted(tree.rglob("*")):
                rel = p.relative_to(tree).as_posix()
                if p.is_file() and rel not in seen:
                    seen.add(rel)
                    z.write(p, rel)
    r = _java(str(jar), tmp_path / "cwd", str(tmp_path / "cache"), FAST)
    assert r.stdout == cold[0].stdout and _shipped_miss(r.stderr, LIB) == [], r.stderr
    assert str(LIB / "json" / "decoder.py") in _bundled(r.stderr)


def _copy_program(kit, tmp_path: Path) -> Path:
    tree = tmp_path / "prog"
    shutil.copytree(kit[1], tree)
    return tree


def test_foreign_build_key_is_ignored(kit, cold, tmp_path):
    tree = _copy_program(kit, tmp_path)
    (tree / RUNTIME_SUB / "build.key").write_text("0123456789abcdef\n", encoding="ascii")
    r = _java(str(tree) + os.pathsep + str(kit[2]), tmp_path / "cwd", str(tmp_path / "cache"), SLOW)
    assert r.stdout == cold[0].stdout
    assert "pyjvm: ignoring the bundled standard library" in r.stderr and "another runtime build" in r.stderr
    assert "[pyjvm-cache] miss <frozen importlib._bootstrap>" in r.stderr.splitlines()


def test_missing_archive_falls_back_to_compiling(kit, cold, tmp_path):
    tree = _copy_program(kit, tmp_path)
    (tree / JAR_SUB).unlink()
    r = _java(str(tree) + os.pathsep + str(kit[2]), tmp_path / "cwd", str(tmp_path / "cache"), SLOW)
    assert r.stdout == cold[0].stdout
    assert f"[pyjvm-cache] miss {LIB / 'json' / 'decoder.py'}" in r.stderr.splitlines()
    assert "<_ctypes>" in _bundled(r.stderr)          # the runtime's own modules still come from the build


def test_changed_library_file_is_compiled(kit, cold, tmp_path):
    """A Lib whose textwrap.py and importlib/_bootstrap.py differ from the build's: those two compile, the rest is bundled."""
    lib = tmp_path / "Lib"
    shutil.copytree(LIB, lib, ignore=shutil.ignore_patterns(*stdlib_bundle.EXCLUDED_DIRS, "tkinter", "*.pyc"))
    for rel in ("textwrap.py", "importlib/_bootstrap.py"):
        (lib / rel).write_bytes((lib / rel).read_bytes() + b"\n# changed\n")
    r = _java(str(kit[1]) + os.pathsep + str(kit[2]), tmp_path / "cwd", str(tmp_path / "cache"), SLOW, lib=lib)
    assert r.stdout == cold[0].stdout
    stale = [line.split(" ", 2)[2] for line in r.stderr.splitlines() if line.startswith("[pyjvm-cache] bundled-stale ")]
    assert sorted(stale) == sorted(["<frozen importlib._bootstrap>", str(lib / "textwrap.py")]), r.stderr
    assert sorted(_shipped_miss(r.stderr, lib)) == sorted(["<frozen importlib._bootstrap>", str(lib / "textwrap.py")]), r.stderr
    assert str(lib / "json" / "decoder.py") in _bundled(r.stderr)


def test_stdlib_jar_variable_still_comes_first(kit, cold, tmp_path):
    jar = tmp_path / "user.jar"
    build_jar(jar, [LIB], skip={n for n in (p.stem for p in LIB.glob("*.py")) if n != "textwrap"} | {
        p.name for p in LIB.iterdir() if p.is_dir()})
    tree = kit[1]
    src = tmp_path / "which.py"
    src.write_text("import textwrap\nprint('user.jar' in textwrap.__file__, textwrap.fill('a b', 1))\n", encoding="utf-8")
    out = tmp_path / "which"
    compile_file(src, out, "ConformanceMain")
    shutil.copytree(tree / "pyjvm315", out / "pyjvm315")
    r = _java(str(out) + os.pathsep + str(kit[2]), tmp_path / "cwd", str(tmp_path / "cache"), FAST,
              extra={"PYJVM_STDLIB_JAR": str(jar)})
    assert r.stdout == "True a\nb\n", r.stdout + r.stderr
    assert f"[pyjvm-cache] bundled {LIB / 'textwrap.py'}" not in r.stderr.splitlines()


# ---- the build fails when a shipped source cannot be precompiled -----------------------------------------------------

def test_runtime_source_in_an_unknown_directory_fails(tmp_path):
    rt = tmp_path / RUNTIME_SUB / "newpkg"
    rt.mkdir(parents=True)
    (rt / "mod.py").write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match=r"newpkg/mod\.py has no known loader"):
        cli.precompile_runtime_sources(tmp_path)


def test_shipped_source_outside_the_runtime_directories_fails(tmp_path):
    """build_runtime copies every .py of runtime/: one directly under pyjvm315/ (or pyjvm315/runtime/) has no loader."""
    for rel in ("pyjvm315/foo.py", "pyjvm315/runtime/bar.py"):
        out = tmp_path / rel.replace("/", "_")
        (out / rel).parent.mkdir(parents=True)
        (out / rel).write_text("x = 1\n", encoding="utf-8")
        with pytest.raises(RuntimeError, match=r"has no known loader"):
            cli.precompile_runtime_sources(out)
        with pytest.raises(RuntimeError, match=re.escape(rel)):
            cli.check_precompiled(out)
    # a .py directly in runtime/ (beside pyjvm315/) is refused when the resources are copied; nothing is copied
    rt_root = tmp_path / "src-runtime"
    (rt_root / "pyjvm315" / "runtime" / "cjk").mkdir(parents=True)
    (rt_root / "pyjvm315" / "runtime" / "cjk" / "x.bin").write_bytes(b"\0")
    (rt_root / "stray.py").write_text("x = 1\n", encoding="utf-8")
    dest = tmp_path / "copied"
    with pytest.raises(RuntimeError, match=r"outside runtime/pyjvm315 .*: stray\.py"):
        cli.copy_runtime_resources(rt_root, dest)
    assert not dest.exists()
    (rt_root / "stray.py").unlink()
    cli.copy_runtime_resources(rt_root, dest)
    assert (dest / "pyjvm315" / "runtime" / "cjk" / "x.bin").read_bytes() == b"\0"


def test_runtime_source_that_does_not_compile_fails(tmp_path):
    package = tmp_path / RUNTIME_SUB / "cjk"
    package.mkdir(parents=True)
    (package / "_codecs_xx.py").write_text("def f(:\n    pass\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match=r"cjk/_codecs_xx\.py"):
        cli.precompile_runtime_sources(tmp_path)


def test_check_names_every_shipped_source_without_a_class(tmp_path):
    rt = tmp_path / RUNTIME_SUB
    (rt / "cjk").mkdir(parents=True)
    (rt / "cjk" / "a.py").write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(RuntimeError) as info:
        cli.check_precompiled(tmp_path)
    text = str(info.value)
    assert "cjk/a.py" in text and f"embedded/_typing.py{LANE}.cls" in text and f"stdlib/stdlib{LANE}.jar" in text


def _fake_lib(root: Path, bootstrap: str) -> Path:
    lib = root / "Lib"
    (lib / "importlib").mkdir(parents=True)
    (lib / "importlib" / "__init__.py").write_text("", encoding="utf-8")
    (lib / "importlib" / "_bootstrap.py").write_text(bootstrap, encoding="utf-8")
    (lib / "importlib" / "_bootstrap_external.py").write_text("y = 2\n", encoding="utf-8")
    (lib / "good.py").write_text("z = 3\n", encoding="utf-8")
    (lib / "bad.py").write_text("def f(:\n", encoding="utf-8")
    (lib / "test").mkdir()
    (lib / "test" / "t.py").write_text("q = 1\n", encoding="utf-8")
    return lib


def test_library_module_that_does_not_compile_is_listed(tmp_path):
    lib = _fake_lib(tmp_path, "x = 1\n")
    out = tmp_path / "out.jar"
    count, failed, excluded = stdlib_bundle.build(out, "k" * 16, tmp_path / "cache", lib=lib, jobs=2, log=lambda s: None)
    assert count == 6           # 2 frozen + importlib's 3 files + good.py
    assert list(failed) == ["bad.py"] and "SyntaxError" in failed["bad.py"] and "test" in excluded
    manifest = zipfile.ZipFile(out).read(stdlib_bundle.MANIFEST).decode("utf-8")
    assert "# not compiled lib/bad.py: SyntaxError" in manifest and "module\tlib/good.py" in manifest
    # a second build takes every entry from the cache: nothing is compiled
    said: list[str] = []
    assert stdlib_bundle.build(out, "k" * 16, tmp_path / "cache", lib=lib, jobs=2, log=said.append)[0] == 6
    assert not any("compiling" in s for s in said)


def test_frozen_module_that_does_not_compile_fails_the_build(tmp_path):
    lib = _fake_lib(tmp_path, "def broken(:\n")
    with pytest.raises(RuntimeError, match=r"frozen/importlib\._bootstrap"):
        stdlib_bundle.build(tmp_path / "out.jar", "k" * 16, tmp_path / "cache", lib=lib, jobs=1, log=lambda s: None)
    assert not (tmp_path / "out.jar").exists()
