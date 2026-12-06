# SPDX-License-Identifier: GPL-3.0-or-later
"""NativeLoader (R2-01 tickets 3 and 4): ``runtime/pyjvm315/runtime/NativeLoader.java`` and its extraction cache
``NativeLibCache.java`` compiled with the probe ``tests/native/NativeLoaderProbe.java`` alone, with the Rust test
library beside the classes (directory mode) or inside a jar of them (jar mode: the extraction cache).

The file needs javac, java and cargo (through ``tools/native_build.py``); it neither builds nor imports the pyJVM
runtime, so it runs on every platform. Without cargo the tests skip, unless PYJVM_REQUIRE_RUST=1 (then they fail).
Every JVM is a small probe (-Xmx64m -Xss1m, timeout 120 s, -XX:ErrorFile in the test's own directory), and every
test sets PYJVM_NATIVE_CACHE (or user.home and java.io.tmpdir) to a directory of its own: the user's native cache is
never touched, which the last test checks.
"""
import getpass
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import zipfile
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import native_build  # noqa: E402

CRATE = "pyjvm-testlib"
STEM = "pyjvm_testlib"
WINDOWS = sys.platform == "win32"
LOADER = ROOT / "runtime" / "pyjvm315" / "runtime" / "NativeLoader.java"
CACHE_SRC = ROOT / "runtime" / "pyjvm315" / "runtime" / "NativeLibCache.java"
PROBE = ROOT / "tests" / "native" / "NativeLoaderProbe.java"
MAIN = "pyjvm315.runtime.NativeLoaderProbe"
FLAG = "--enable-native-access=ALL-UNNAMED"
TAGS = "linux-x86_64, linux-aarch64, macos-aarch64, windows-x86_64"
EMOJI = "\U0001F600"
WARN_THIRD = "WARNING: Use --enable-native-access=ALL-UNNAMED to avoid a warning for callers in this module"
DENY_TEXT = ("native access is disabled for pyJVM: run java with --enable-native-access=ALL-UNNAMED, "
             "or put 'Enable-Native-Access: ALL-UNNAMED' in the manifest of the application jar")
TRACE_HEAD = "pyjvm: native library "
LOSER_HEAD = "pyjvm: native cache entry "
CODE_PAGE = "characters outside the system code page"
DAY = 86400
# The user's real extraction cache: it must neither appear nor change while this file runs (last test).
REAL_EXTRACTED = Path.home() / ".cache" / "pyjvm-native" / "extracted"
# Every Popen this file starts; the last test checks that none is still alive.
CHILDREN = []


def _real_cache_state():
    if not REAL_EXTRACTED.exists():
        return None
    return sorted((p.relative_to(REAL_EXTRACTED).as_posix(), p.stat().st_mtime_ns) for p in REAL_EXTRACTED.rglob("*"))


REAL_CACHE_BEFORE = _real_cache_state()


class Kit:
    def __init__(self, root: Path, classes: Path, tag: str, lib: Path, libname: str):
        self.root, self.classes, self.tag, self.lib, self.libname = root, classes, tag, lib, libname
        self.in_tree = classes / "pyjvm315" / "runtime" / "native" / tag / libname


def _need_cargo():
    if native_build.find_cargo() is None:
        if os.environ.get("PYJVM_REQUIRE_RUST") == "1":
            pytest.fail("PYJVM_REQUIRE_RUST=1 but no cargo was found")
        pytest.skip("no cargo found (set PYJVM_REQUIRE_RUST=1 to make this a failure)")


@pytest.fixture(scope="module")
def kit(tmp_path_factory):
    _need_cargo()
    for tool in ("java", "javac"):
        if shutil.which(tool) is None:
            pytest.skip(tool + " is not on PATH")
    root = tmp_path_factory.mktemp("nativeloader")
    try:
        with pytest.MonkeyPatch.context() as mp:
            mp.setenv(native_build.CACHE_ENV, str(root / "build-cache"))
            mp.delenv(native_build.SOURCE_ENV, raising=False)
            lib = native_build.build(CRATE)
        tag = native_build.platform_tag()
        assert tag is not None, "this host has no native library tag"
        classes = root / "classes"
        subprocess.run(["javac", "--release", "25", "-nowarn", "-d", str(classes), str(LOADER), str(CACHE_SRC),
                        str(PROBE)], check=True, timeout=300)
        libname = native_build.lib_file(STEM)
        k = Kit(root, classes, tag, lib, libname)
        k.in_tree.parent.mkdir(parents=True)
        shutil.copyfile(lib, k.in_tree)
        yield k
    finally:
        shutil.rmtree(root, ignore_errors=True)


def make_tree(kit: Kit, dest: Path, place=None) -> Path:
    """A copy of the classes without the library; ``place(path)`` creates whatever should stand in its place."""
    shutil.copytree(kit.classes, dest, ignore=shutil.ignore_patterns("native"))
    target = dest / "pyjvm315" / "runtime" / "native" / kit.tag / kit.libname
    if place is not None:
        target.parent.mkdir(parents=True)
        place(target)
    return dest


def _env(tmp: Path, extra: dict | None):
    env = os.environ.copy()
    for key in ("JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "PYJVM_NATIVE_TRACE", "PYJVM_NATIVE_CACHE"):
        env.pop(key, None)
    env["PYJVM_NATIVE_CACHE"] = str(tmp / "jvm-native-cache")
    if sys.platform.startswith("linux"):
        env["LC_ALL"] = "C.UTF-8"
    if extra:
        env.update(extra)
    return {k: v for k, v in env.items() if v is not None}   # a None value removes the variable


def _cmd(tmp: Path, classpath, flag: bool, jopts, args, props, jar=False):
    cmd = ["java"]
    if flag:
        cmd.append(FLAG)
    cmd += ["-Xmx64m", "-Xss1m", "-XX:ErrorFile=" + str(tmp / "hs_err_%p.log"), *jopts]
    cmd += ["-jar", str(classpath)] if jar else ["-cp", str(classpath), MAIN]
    if props:
        pfile = tmp / "props.txt"
        pfile.write_text("".join("%s=%s\n" % kv for kv in props.items()), encoding="utf-8")
        cmd += ["--props", str(pfile)]
    return cmd + [str(a) for a in args]


def kv(stdout: str) -> dict:
    out = {}
    for line in stdout.splitlines():
        if "=" in line:
            key, _, value = line.partition("=")
            out.setdefault(key, value)
    return out


def run(tmp: Path, classpath, *args, flag=True, jopts=(), props=None, env=None, expect=0, jar=False):
    """One probe JVM; returns (CompletedProcess, key/value dict of stdout). No hs_err file may appear."""
    r = subprocess.run(_cmd(tmp, classpath, flag, jopts, args, props, jar), cwd=tmp, capture_output=True,
                       encoding="utf-8", errors="replace", env=_env(tmp, env), timeout=120, stdin=subprocess.DEVNULL)
    assert not list(tmp.glob("hs_err*")), "hs_err file written: " + r.stdout + r.stderr
    if flag:
        assert "WARNING:" not in r.stderr, r.stderr
    assert r.returncode == expect, "exit %d (wanted %d)\nstdout: %s\nstderr: %s" % (r.returncode, expect, r.stdout, r.stderr)
    return r, kv(r.stdout)


def assert_results(values: dict, bump: str = "1"):
    assert (values["abi"], values["add"], values["sum"], values["apply"], values["bump"]) == ("1", "5", "60", "42", bump)


def warnings(stderr: str) -> list:
    return [line for line in stderr.splitlines() if line.startswith("WARNING:")]


def test_platform_tag_matches_build_tool(kit, tmp_path):
    r, values = run(tmp_path, kit.classes, "platform")
    assert values["platform"] == kit.tag == native_build.platform_tag()
    assert values["jnu"]
    assert r.stderr == ""


def test_directory_mode(kit, tmp_path):
    r, values = run(tmp_path, kit.classes, "load", "native", STEM)
    assert values["mode"] == "in-place"
    assert Path(values["path"]).samefile(kit.in_tree)
    assert Path(values["expected"]).samefile(kit.in_tree)
    assert_results(values)
    assert r.stderr == "" and "WARNING" not in r.stderr
    assert Path(values["path"]).resolve().is_relative_to(kit.classes.resolve())


def test_absent_resource(kit, tmp_path):
    r, values = run(tmp_path, kit.classes, "load", "native", "pyjvm_nothing")
    assert values["path"] == "absent" and values["mode"] == "absent"
    name = "pyjvm_nothing.dll" if WINDOWS else ("libpyjvm_nothing.dylib" if kit.tag.startswith("macos") else "libpyjvm_nothing.so")
    assert Path(values["expected"]) == kit.in_tree.parent / name
    assert "abi" not in values and r.stderr == ""
    r2, values2 = run(tmp_path, kit.classes, "twice", "native", "pyjvm_nothing")
    assert values2["path"] == "absent" and "bump1" not in values2 and r2.stderr == ""


def test_directory_in_place_of_the_library_is_absent(kit, tmp_path):
    tree = make_tree(kit, tmp_path / "tree", lambda p: p.mkdir())
    _, values = run(tmp_path, tree, "load", "native", STEM)
    assert values["path"] == "absent" and "abi" not in values


def test_text_file_in_place_of_the_library(kit, tmp_path):
    tree = make_tree(kit, tmp_path / "tree", lambda p: p.write_text("this is not a library\n", encoding="utf-8"))
    r, values = run(tmp_path, tree, "load", "native", STEM, expect=3)
    placed = tree / "pyjvm315" / "runtime" / "native" / kit.tag / kit.libname
    m = re.fullmatch(r"cannot load (.+) \(Cannot open library: (.+)\)", values["failure"])
    assert m, values["failure"]
    assert Path(m.group(1)).samefile(placed) and Path(m.group(2)).samefile(placed)
    assert "Exception in thread" not in r.stderr


def test_no_native_access_flag_warns_once(kit, tmp_path):
    r, values = run(tmp_path, kit.classes, "load", "native", STEM, flag=False)
    assert_results(values)
    lines = warnings(r.stderr)
    assert len(lines) == 4, r.stderr
    assert lines[2] == WARN_THIRD
    assert all(line == "" or line.startswith("WARNING:") for line in r.stderr.splitlines()), r.stderr
    r2, values2 = run(tmp_path, kit.classes, "twice", "native", STEM, flag=False)
    assert (values2["bump1"], values2["bump2"]) == ("1", "2")
    assert len(warnings(r2.stderr)) == 4, r2.stderr


def test_deny_without_the_flag_is_a_failure_not_a_stack_trace(kit, tmp_path):
    r, values = run(tmp_path, kit.classes, "load", "native", STEM, flag=False,
                    jopts=("--illegal-native-access=deny",), expect=3)
    assert values["failure"] == DENY_TEXT
    assert "Exception in thread" not in r.stderr and "IllegalCallerException" not in r.stderr
    assert warnings(r.stderr) == []
    _, ok = run(tmp_path, kit.classes, "load", "native", STEM, jopts=("--illegal-native-access=deny",))
    assert_results(ok)


def _open_in(kit, tmp: Path, dirname: str, expect=0, **kw):
    d = tmp / dirname
    d.mkdir()
    target = d / kit.libname
    shutil.copyfile(kit.lib, target)
    pfile = tmp / "path.txt"
    pfile.write_text(str(target), encoding="utf-8")
    return run(tmp, kit.classes, "open", pfile, expect=expect, **kw) + (target,)


def _jnu(kit, tmp):
    return run(tmp, kit.classes, "platform")[1]["jnu"]


def test_open_under_a_path_with_characters_outside_the_code_page(kit, tmp_path):
    jnu = _jnu(kit, tmp_path)
    if WINDOWS and jnu != "UTF-8":
        r, values, target = _open_in(kit, tmp_path, "lib " + EMOJI, expect=3)
        failure = values["failure"]
        assert "outside the system code page" in failure and "?" not in failure and EMOJI in failure
        assert failure.startswith("cannot load " + str(target) + ": on Windows the JDK cannot open a library")
        name =re.search(r"\(([^)]+)\); move it to a path without such characters$", failure).group(1)
        if jnu == "Cp1252":
            assert name == "windows-1252"
        assert "Exception in thread" not in r.stderr
    else:
        _, values, _ = _open_in(kit, tmp_path, "lib " + EMOJI)
        assert_results(values)


def test_open_under_a_path_inside_the_code_page(kit, tmp_path):
    jnu = _jnu(kit, tmp_path)
    if WINDOWS and jnu not in ("Cp1252", "UTF-8"):
        pytest.skip("system code page " + jnu + " is not the one this test was measured with")
    _, values, _ = _open_in(kit, tmp_path, "sp ace éü")
    assert_results(values)


def test_code_page_helper_follows_the_properties(kit, tmp_path):
    ascii_props = {"os.name": "Windows 11", "sun.jnu.encoding": "US-ASCII"}
    _, values, _ = _open_in(kit, tmp_path, "a é", expect=3, props=ascii_props)
    assert "outside the system code page (US-ASCII)" in values["failure"]
    # unknown sun.jnu.encoding: native.encoding is used
    t2 = tmp_path / "second"
    t2.mkdir()
    fallback = {"os.name": "Windows 11", "sun.jnu.encoding": "no-such-charset", "native.encoding": "US-ASCII"}
    _, values, _ = _open_in(kit, t2, "b é", expect=3, props=fallback)
    assert "outside the system code page (US-ASCII)" in values["failure"]
    # neither names a charset: no check, and the library loads (the JDK takes all of Linux and this code page)
    t3 = tmp_path / "third"
    t3.mkdir()
    if WINDOWS and _jnu(kit, t3) not in ("Cp1252", "UTF-8"):
        pytest.skip("system code page does not hold U+00E9")
    neither = {"os.name": "Windows 11", "sun.jnu.encoding": "no-such-charset", "native.encoding": "none-either"}
    _, values, _ = _open_in(kit, t3, "c é", props=neither)
    assert_results(values)


@pytest.mark.parametrize("override", ["-Dos.arch=riscv64", "-Dos.name=FreeBSD"])
def test_unsupported_host(kit, tmp_path, override):
    for args in (("platform",), ("load", "native", STEM)):
        r, values = run(tmp_path, kit.classes, *args, jopts=(override,), expect=3)
        failure = values["failure"]
        assert failure.startswith("unsupported host ") and failure.endswith("pyJVM native libraries exist for " + TAGS)
        assert override.split("=")[1] in failure
        assert "Exception in thread" not in r.stderr


def test_twice_returns_one_path_and_one_instance(kit, tmp_path):
    r, values = run(tmp_path, kit.classes, "twice", "native", STEM)
    assert values["same_path"] == "true"
    assert (values["bump1"], values["bump2"]) == ("1", "2")
    assert r.stderr == ""


def test_trace_prints_one_line_per_first_resolution(kit, tmp_path):
    r, _ = run(tmp_path, kit.classes, "twice", "native", STEM, env={"PYJVM_NATIVE_TRACE": "1"})
    lines = [line for line in r.stderr.splitlines() if line]
    assert len(lines) == 1, r.stderr
    assert lines[0].startswith("pyjvm: native library ") and lines[0].endswith(" in-place")
    assert Path(lines[0][len("pyjvm: native library "):-len(" in-place")]).samefile(kit.in_tree)
    r2, _ = run(tmp_path, kit.classes, "twice", "native", STEM)
    assert r2.stderr == ""
    r3, _ = run(tmp_path, kit.classes, "twice", "native", STEM, env={"PYJVM_NATIVE_TRACE": "0"})
    assert r3.stderr == ""


def test_loader_loads_no_runtime_class(kit, tmp_path):
    run(tmp_path, kit.classes, "load", "native", STEM, jopts=("-Xlog:class+load:file=classload.log",))
    log = (tmp_path / "classload.log").read_text(encoding="utf-8", errors="replace")
    assert "pyjvm315.runtime.NativeLoader " in log and "pyjvm315.runtime.NativeLoaderProbe " in log
    for forbidden in ("pyjvm315.runtime.Posix", "pyjvm315.runtime.Windows", "pyjvm315.runtime.PyRuntime",
                      "pyjvm315.runtime.ImportSupport"):
        assert forbidden not in log, forbidden


def test_hold_keeps_the_library_until_stdin_closes(kit, tmp_path):
    cmd = _cmd(tmp_path, kit.classes, True, (), ("hold", "native", STEM), None)
    p = subprocess.Popen(cmd, cwd=tmp_path, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         env=_env(tmp_path, None))
    timer = threading.Timer(60, p.kill)
    timer.start()
    try:
        lines = []
        while True:
            line = p.stdout.readline().decode("utf-8", errors="replace").strip()
            if not line:
                break
            lines.append(line)
            if line == "ready":
                break
        assert lines and lines[-1] == "ready", lines
        assert p.poll() is None
        p.stdin.close()
        assert p.wait(timeout=30) == 0
        assert p.stdout.read().decode("utf-8", errors="replace").strip() == ""
        assert p.stderr.read().decode("utf-8", errors="replace") == ""
    finally:
        timer.cancel()
        if p.poll() is None:
            p.kill()
            p.wait(timeout=30)
        p.stdout.close()
        p.stderr.close()
    assert not list(tmp_path.glob("hs_err*"))


# ---- jar mode: the extraction cache (ticket 4) ------------------------------------------------------------------

def make_jar(classes: Path, jar: Path, compression=zipfile.ZIP_DEFLATED, manifest=None) -> Path:
    with zipfile.ZipFile(jar, "w", compression) as z:
        if manifest is not None:
            z.writestr("META-INF/MANIFEST.MF", manifest)
        for f in sorted(classes.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(classes).as_posix())
    return jar


@pytest.fixture(scope="module")
def jars(kit):
    """The classes tree with the library, zipped once stored and once deflated (two jars, the same library)."""
    return {"stored": make_jar(kit.classes, kit.root / "probe-stored.jar", zipfile.ZIP_STORED),
            "deflated": make_jar(kit.classes, kit.root / "probe-deflated.jar", zipfile.ZIP_DEFLATED)}


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def entry_of(kit: Kit, root: Path) -> Path:
    return root / "extracted" / sha256_of(kit.lib)[:32] / kit.libname


def jar_env(cache, trace=True):
    env = {"PYJVM_NATIVE_CACHE": None if cache is None else str(cache)}
    if trace:
        env["PYJVM_NATIVE_TRACE"] = "1"
    return env


def traces(stderr: str) -> list:
    """The resolution lines of PYJVM_NATIVE_TRACE as (path, kind)."""
    out = []
    for line in stderr.splitlines():
        if line.startswith(TRACE_HEAD):
            path, _, kind = line[len(TRACE_HEAD):].rpartition(" ")
            out.append((path, kind))
    return out


def no_temp_files(root: Path) -> bool:
    return not list(root.rglob(".pyjvm-*.tmp"))


def user_dir() -> str:
    """The temp-root name the loader derives from user.name (assumed equal to the login name Python sees)."""
    return "pyjvm-native-" + re.sub(r"[^A-Za-z0-9._-]", "_", getpass.getuser())


def spawn(tmp: Path, classpath, args, env=None, stdin=subprocess.DEVNULL):
    p = subprocess.Popen(_cmd(tmp, classpath, True, (), args, None), cwd=tmp, stdin=stdin, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, env=_env(tmp, env))
    CHILDREN.append(p)
    return p


def finish(p, timeout=120):
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate(timeout=30)
        raise
    return p.returncode, out.decode("utf-8", errors="replace"), err.decode("utf-8", errors="replace")


@pytest.mark.parametrize("compression", ["stored", "deflated"])
def test_jar_mode_extracts_once_then_reuses(kit, jars, tmp_path, compression):
    cache = tmp_path / "cache"
    want = entry_of(kit, cache)
    r, values = run(tmp_path, jars[compression], "load", "native", STEM, env=jar_env(cache))
    assert values["mode"] == "cache" and Path(values["path"]) == want
    assert traces(r.stderr) == [(str(want), "extracted")], r.stderr
    assert_results(values)
    assert sha256_of(want) == sha256_of(kit.lib)
    assert values["expected"] == "pyjvm315/runtime/native/%s/%s" % (kit.tag, kit.libname)
    mtime = want.stat().st_mtime_ns
    r2, values2 = run(tmp_path, jars[compression], "load", "native", STEM, env=jar_env(cache))
    assert values2["mode"] == "cache" and Path(values2["path"]) == want
    assert traces(r2.stderr) == [(str(want), "cached")], r2.stderr
    assert_results(values2)
    assert want.stat().st_mtime_ns == mtime
    assert sorted(p.name for p in (cache / "extracted").iterdir()) == [want.parent.name]
    assert no_temp_files(cache)
    # twice in one process: one resolution, one trace line, one instance
    r3, values3 = run(tmp_path, jars[compression], "twice", "native", STEM, env=jar_env(cache))
    assert values3["same_path"] == "true" and (values3["bump1"], values3["bump2"]) == ("1", "2")
    assert traces(r3.stderr) == [(str(want), "cached")], r3.stderr


def test_race_of_eight_jvms_on_an_empty_cache(kit, jars, tmp_path):
    """Plan test 2. How many JVMs report extracted is not asserted (amendment A4); the Windows move failures
    (another JVM holds the DLL loaded, then the existing file verifies) are counted and printed."""
    want_sha = sha256_of(kit.lib)
    kinds, losers = Counter(), 0
    for rnd in range(5):
        cache = tmp_path / ("cache%d" % rnd)
        procs = [spawn(tmp_path, jars["stored"], ("load", "native", STEM), jar_env(cache)) for _ in range(8)]
        try:
            results = [finish(p) for p in procs]
        finally:
            for p in procs:
                if p.poll() is None:
                    p.kill()
                    p.wait(timeout=30)
        paths = set()
        for code, out, err in results:
            assert code == 0, out + err
            assert "WARNING:" not in err and "Exception in thread" not in err, err
            for line in err.splitlines():
                assert not line or line.startswith(TRACE_HEAD) or line.startswith(LOSER_HEAD), err
            values = kv(out)
            assert_results(values)
            paths.add(values["path"])
            found = traces(err)
            assert len(found) == 1 and found[0][1] in ("extracted", "cached"), err
            kinds[found[0][1]] += 1
            losers += sum(1 for line in err.splitlines() if line.startswith(LOSER_HEAD))
        want = entry_of(kit, cache)
        assert paths == {str(want)}
        assert [p.name for p in (cache / "extracted").iterdir()] == [want.parent.name]
        assert [p.name for p in want.parent.iterdir()] == [kit.libname]
        assert sha256_of(want) == want_sha
        assert no_temp_files(cache)
    assert not list(tmp_path.glob("hs_err*"))
    print("\nrace: %s; move failed then verified: %d" % (dict(kinds), losers))


def test_held_entry_is_reused_by_other_jvms(kit, jars, tmp_path):
    """Plan test 3: a holder keeps the entry loaded; a second JVM (same jar) and a third (a second jar holding the
    same library) both use it (on Windows the loaded DLL cannot be replaced, so anything but a verified hit fails)."""
    cache = tmp_path / "cache"
    want = entry_of(kit, cache)
    holder = spawn(tmp_path, jars["stored"], ("hold", "native", STEM), jar_env(cache), stdin=subprocess.PIPE)
    timer = threading.Timer(90, holder.kill)
    timer.start()
    try:
        lines = []
        while True:
            line = holder.stdout.readline().decode("utf-8", errors="replace").strip()
            if not line:
                break
            lines.append(line)
            if line == "ready":
                break
        assert lines and lines[-1] == "ready", lines
        assert kv("\n".join(lines))["path"] == str(want)
        for jar in (jars["stored"], jars["deflated"]):
            r, values = run(tmp_path, jar, "load", "native", STEM, env=jar_env(cache))
            assert Path(values["path"]) == want and traces(r.stderr) == [(str(want), "cached")], r.stderr
            assert_results(values)
        assert holder.poll() is None
        holder.stdin.close()
        assert holder.wait(timeout=30) == 0
        err = holder.stderr.read().decode("utf-8", errors="replace")
        assert traces(err) == [(str(want), "extracted")], err
    finally:
        timer.cancel()
        if holder.poll() is None:
            holder.kill()
            holder.wait(timeout=30)
        holder.stdout.close()
        holder.stderr.close()
    assert sha256_of(want) == sha256_of(kit.lib) and no_temp_files(cache)
    assert not list(tmp_path.glob("hs_err*"))


@pytest.mark.parametrize("damage", ["truncated", "same-size"])
def test_damaged_cache_entry_is_replaced_never_loaded(kit, jars, tmp_path, damage):
    """Plan test 4, the proof of the verify-before-load invariant (A2): a truncated library crashes the JVM on Linux
    if it reaches dlopen, so a loader that trusted size, mtime or presence would fail here with an hs_err file."""
    cache = tmp_path / "cache"
    want = entry_of(kit, cache)
    run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(cache))
    if damage == "truncated":
        with open(want, "r+b") as f:
            f.truncate(4096)
    else:
        data = bytearray(want.read_bytes())
        data[len(data) // 2] ^= 0xFF
        want.write_bytes(bytes(data))
    assert sha256_of(want) != sha256_of(kit.lib)
    r, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(cache))
    assert traces(r.stderr) == [(str(want), "extracted")], r.stderr
    assert_results(values)
    assert sha256_of(want) == sha256_of(kit.lib) and no_temp_files(cache)
    assert not list(tmp_path.glob("hs_err*"))


@pytest.mark.skipif(WINDOWS, reason="POSIX permissions and ownership")
def test_posix_modes_and_refused_directories(kit, jars, tmp_path):
    cache = tmp_path / "cache"
    want = entry_of(kit, cache)
    run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(cache))
    modes = [stat.S_IMODE(p.stat().st_mode) for p in (cache, cache / "extracted", want.parent, want)]
    assert modes == [0o700, 0o700, 0o700, 0o600], [oct(m) for m in modes]
    # a group-writable entry directory
    want.parent.chmod(0o770)
    try:
        _, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(cache), expect=3)
        assert values["failure"] == ("refusing native cache directory %s: it is group- or world-writable; "
                                     "set PYJVM_NATIVE_CACHE" % want.parent)
        assert "abi" not in values
    finally:
        want.parent.chmod(0o700)
    # extracted is a symbolic link
    cache2, real = tmp_path / "cache2", tmp_path / "real"
    cache2.mkdir(mode=0o700)
    real.mkdir(mode=0o700)
    (cache2 / "extracted").symlink_to(real, target_is_directory=True)
    _, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(cache2), expect=3)
    assert values["failure"] == ("refusing native cache directory %s: it is a symbolic link; set PYJVM_NATIVE_CACHE"
                                 % (cache2 / "extracted"))
    assert "abi" not in values and list(real.iterdir()) == []
    # the temp-directory fallback root must be this user's and not writable by others
    tdir, nohome = tmp_path / "t", tmp_path / "nohome"
    nohome.write_text("a file, so the home candidate cannot be created\n", encoding="utf-8")
    shared = tdir / user_dir()
    shared.mkdir(parents=True)
    shared.chmod(0o777)
    props = {"user.home": str(nohome / "x"), "java.io.tmpdir": str(tdir)}
    _, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(None), props=props, expect=3)
    assert values["failure"] == ("refusing native cache directory %s: it is group- or world-writable; "
                                 "set PYJVM_NATIVE_CACHE" % shared)
    assert list(shared.iterdir()) == []
    # a group-writable PYJVM_NATIVE_CACHE root: refused by name, no fall-through
    shared_root = tmp_path / "shared-root"
    shared_root.mkdir()
    shared_root.chmod(0o770)
    props = {"user.home": str(tmp_path / "home"), "java.io.tmpdir": str(tmp_path / "t2")}
    _, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(shared_root), props=props, expect=3)
    assert values["failure"] == "PYJVM_NATIVE_CACHE=%s cannot be used: it is group- or world-writable" % shared_root
    assert list(shared_root.iterdir()) == [] and not (tmp_path / "home").exists() and not (tmp_path / "t2").exists()
    # a group-writable home root: skipped, the temp root is used
    home_root = tmp_path / "home3" / ".cache" / "pyjvm-native"
    home_root.mkdir(parents=True)
    home_root.chmod(0o775)
    t3 = tmp_path / "t3"
    t3.mkdir()
    props = {"user.home": str(tmp_path / "home3"), "java.io.tmpdir": str(t3)}
    _, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(None), props=props)
    assert Path(values["path"]) == entry_of(kit, t3 / user_dir())
    assert_results(values)
    assert list(home_root.iterdir()) == []


def test_cache_variable_naming_an_unusable_place(kit, jars, tmp_path):
    """Plan test 6: no fall-through to another root."""
    props = {"user.home": str(tmp_path / "home"), "java.io.tmpdir": str(tmp_path / "t")}
    afile = tmp_path / "afile"
    afile.write_text("not a directory\n", encoding="utf-8")
    _, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(afile), props=props, expect=3)
    assert values["failure"].startswith("PYJVM_NATIVE_CACHE=%s cannot be used: cannot create it (" % afile)
    assert "abi" not in values
    if not WINDOWS:
        ro = tmp_path / "ro"
        ro.mkdir()
        ro.chmod(0o500)
        try:
            _, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(ro), props=props, expect=3)
            assert values["failure"] == "PYJVM_NATIVE_CACHE=%s cannot be used: it is not writable" % ro
            assert list(ro.iterdir()) == []
        finally:
            ro.chmod(0o700)
    assert not (tmp_path / "home").exists() and not (tmp_path / "t").exists()


def test_default_root_then_temp_fallback(kit, jars, tmp_path):
    """Plan test 7: <user.home>/.cache/pyjvm-native, then <java.io.tmpdir>/pyjvm-native-<user>."""
    home, tdir = tmp_path / "home", tmp_path / "t"
    props = {"user.home": str(home), "java.io.tmpdir": str(tdir)}
    want = entry_of(kit, home / ".cache" / "pyjvm-native")
    r, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(None), props=props)
    assert Path(values["path"]) == want and traces(r.stderr) == [(str(want), "extracted")]
    assert_results(values)
    assert not tdir.exists()
    nohome = tmp_path / "nohome"
    nohome.write_text("a file, so <user.home>/.cache cannot be created\n", encoding="utf-8")
    tdir.mkdir()
    props = {"user.home": str(nohome / "x"), "java.io.tmpdir": str(tdir)}
    want = entry_of(kit, tdir / user_dir())
    r, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(None), props=props)
    assert Path(values["path"]) == want and traces(r.stderr) == [(str(want), "extracted")]
    assert_results(values)


def test_cache_paths_with_non_ascii_characters(kit, jars, tmp_path):
    """Plan test 8, the five cases of amendment A1. Paths go through the environment (Unicode on Windows) and the
    probe's --props file; results are read from the probe's UTF-8 stdout, never from the trace on stderr."""
    jnu = _jnu(kit, tmp_path)
    refuses = WINDOWS and jnu != "UTF-8"
    # 1. an ANSI-encodable PYJVM_NATIVE_CACHE works (on Windows only measured with Cp1252 or UTF-8)
    if not WINDOWS or jnu in ("Cp1252", "UTF-8"):
        c1 = tmp_path / "sp ace é"
        _, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(c1, trace=False))
        assert Path(values["path"]) == entry_of(kit, c1)
        assert_results(values)
    home, tdir = tmp_path / "home", tmp_path / "t"
    props = {"user.home": str(home), "java.io.tmpdir": str(tdir)}
    # 2. an unencodable PYJVM_NATIVE_CACHE is refused by name, with no fall-through
    c2 = tmp_path / ("c " + EMOJI)
    if refuses:
        _, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(c2, trace=False), props=props,
                        expect=3)
        m = re.fullmatch(re.escape("PYJVM_NATIVE_CACHE=%s cannot be used: on Windows the JDK cannot open a library "
                                   "whose path has %s (" % (c2, CODE_PAGE)) + r"([^)]+)\)", values["failure"])
        assert m, values["failure"]
        assert jnu != "Cp1252" or m.group(1) == "windows-1252"
        assert not c2.exists() and not home.exists() and not tdir.exists()
    else:
        _, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(c2, trace=False))
        assert Path(values["path"]) == entry_of(kit, c2)
        assert_results(values)
    # 3. an unencodable home: Windows falls back to the temp root; Linux uses the home
    home3, t3 = tmp_path / ("home " + EMOJI), tmp_path / "t3"
    t3.mkdir()
    props3 = {"user.home": str(home3), "java.io.tmpdir": str(t3)}
    _, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(None, trace=False), props=props3)
    if refuses:
        assert Path(values["path"]) == entry_of(kit, t3 / user_dir())
        assert not home3.exists()
    else:
        assert Path(values["path"]) == entry_of(kit, home3 / ".cache" / "pyjvm-native")
    assert_results(values)
    # 4. both unencodable (Windows): no usable directory, by name
    if refuses:
        home4, t4 = tmp_path / ("home4 " + EMOJI), tmp_path / ("t4 " + EMOJI)
        props4 = {"user.home": str(home4), "java.io.tmpdir": str(t4)}
        _, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(None, trace=False),
                        props=props4, expect=3)
        head = "no usable native cache directory: %s and %s have %s (" % (
            home4 / ".cache" / "pyjvm-native", t4 / user_dir(), CODE_PAGE)
        m = re.fullmatch(re.escape(head) + r"([^)]+)" + re.escape(
            "); set PYJVM_NATIVE_CACHE to a directory without such characters"), values["failure"])
        assert m, values["failure"]
        assert not home4.exists() and not t4.exists()


def test_cleanup_after_a_miss_only(kit, jars, tmp_path):
    """Plan test 9: after an extraction, entry directories idle for 30 days and day-old temp files go; nothing else
    (younger entries, other names, links out of extracted/) is touched; a hit deletes nothing."""
    cache = tmp_path / "cache"
    ext = cache / "extracted"
    want = entry_of(kit, cache)
    ext.mkdir(parents=True, mode=0o700)
    cache.chmod(0o700)
    now = time.time()

    def aged(path: Path, days: float, link=False):
        if link:
            os.utime(path, (now - days * DAY, now - days * DAY), follow_symlinks=False)
        else:
            os.utime(path, (now - days * DAY, now - days * DAY))
        return path

    def planted(name: str, days: float) -> Path:
        d = ext / name
        d.mkdir(mode=0o700)
        (d / "libold.so").write_bytes(b"old")
        return aged(d, days)

    old, young = planted("a" * 32, 31), planted("b" * 32, 29)
    keep = ext / "sqlite-keep"
    keep.mkdir(mode=0o700)
    aged(keep, 31)
    want.parent.mkdir(mode=0o700)
    stale = want.parent / ".pyjvm-x.tmp"
    stale.write_bytes(b"x")
    aged(stale, 2)
    fresh = want.parent / ".pyjvm-y.tmp"
    fresh.write_bytes(b"y")
    outside = tmp_path / "outside"
    if not WINDOWS:
        outside.mkdir()
        (outside / "precious").write_text("must stay\n", encoding="utf-8")
        link = ext / ("c" * 32)
        link.symlink_to(outside, target_is_directory=True)
        aged(link, 31, link=True)
    r, values = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(cache))
    assert traces(r.stderr) == [(str(want), "extracted")]
    assert_results(values)
    assert not old.exists() and not stale.exists()
    assert young.exists() and (young / "libold.so").exists() and keep.exists() and fresh.exists()
    if not WINDOWS:
        assert link.is_symlink() and (outside / "precious").exists()
    old2 = planted("d" * 32, 31)
    r, _ = run(tmp_path, jars["stored"], "load", "native", STEM, env=jar_env(cache))
    assert traces(r.stderr) == [(str(want), "cached")]
    assert old2.exists() and fresh.exists()
    fresh.unlink()   # planted on purpose; the last test looks for any temp file left behind


def test_manifest_enables_native_access_under_deny(kit, tmp_path):
    """Plan test 10 (amendment A3): Enable-Native-Access: ALL-UNNAMED in the jar's manifest, java -jar, no flag."""
    head = "Manifest-Version: 1.0\r\nMain-Class: %s\r\n" % MAIN
    with_attr = make_jar(kit.classes, tmp_path / "app.jar", manifest=head + "Enable-Native-Access: ALL-UNNAMED\r\n\r\n")
    plain = make_jar(kit.classes, tmp_path / "plain.jar", manifest=head + "\r\n")
    deny = ("--illegal-native-access=deny",)
    env = jar_env(tmp_path / "cache", trace=False)
    r, values = run(tmp_path, with_attr, "load", "native", STEM, flag=False, jopts=deny, env=env, jar=True)
    assert_results(values)
    assert values["mode"] == "cache" and "WARNING" not in r.stderr and r.stderr == ""
    r, values = run(tmp_path, plain, "load", "native", STEM, flag=False, jopts=deny, env=env, jar=True, expect=3)
    assert values["failure"] == DENY_TEXT
    assert "Exception in thread" not in r.stderr and "WARNING" not in r.stderr


def test_zz_no_leftovers(tmp_path_factory):
    """Plan test 11, after the whole file: no temp file in any test cache, no hs_err file, no java child alive, and
    the user's real ~/.cache/pyjvm-native/extracted neither created nor changed."""
    base = tmp_path_factory.getbasetemp()
    assert not list(base.rglob(".pyjvm-*.tmp"))
    assert not list(base.rglob("hs_err*"))
    assert all(p.poll() is not None for p in CHILDREN)
    assert _real_cache_state() == REAL_CACHE_BEFORE
