# SPDX-License-Identifier: GPL-3.0-or-later
"""NativeLoader (R2-01 ticket 3): ``runtime/pyjvm315/runtime/NativeLoader.java`` compiled with the probe
``tests/native/NativeLoaderProbe.java`` alone, with the Rust test library beside the classes.

The file needs javac, java and cargo (through ``tools/native_build.py``); it neither builds nor imports the pyJVM
runtime, so it runs on every platform. Without cargo the tests skip, unless PYJVM_REQUIRE_RUST=1 (then they fail).
Every JVM is a small probe (-Xmx64m -Xss1m, timeout 120 s, -XX:ErrorFile in the test's own directory), and every
test sets PYJVM_NATIVE_CACHE to a directory of its own: the user's native cache is never touched.
"""
import os
import re
import shutil
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import native_build  # noqa: E402

CRATE = "pyjvm-testlib"
STEM = "pyjvm_testlib"
WINDOWS = sys.platform == "win32"
LOADER = ROOT / "runtime" / "pyjvm315" / "runtime" / "NativeLoader.java"
PROBE = ROOT / "tests" / "native" / "NativeLoaderProbe.java"
MAIN = "pyjvm315.runtime.NativeLoaderProbe"
FLAG = "--enable-native-access=ALL-UNNAMED"
TAGS = "linux-x86_64, linux-aarch64, macos-aarch64, windows-x86_64"
EMOJI = "\U0001F600"
WARN_THIRD = "WARNING: Use --enable-native-access=ALL-UNNAMED to avoid a warning for callers in this module"
DENY_TEXT = ("native access is disabled for pyJVM: run java with --enable-native-access=ALL-UNNAMED, "
             "or put 'Enable-Native-Access: ALL-UNNAMED' in the manifest of the application jar")
ARCHIVE_TAIL = " is inside an archive; this build cannot load a native library from an archive"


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
        subprocess.run(["javac", "--release", "25", "-nowarn", "-d", str(classes), str(LOADER), str(PROBE)],
                       check=True, timeout=300)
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
    return env


def _cmd(tmp: Path, classpath, flag: bool, jopts, args, props):
    cmd = ["java"]
    if flag:
        cmd.append(FLAG)
    cmd += ["-Xmx64m", "-Xss1m", "-XX:ErrorFile=" + str(tmp / "hs_err_%p.log"), *jopts, "-cp", str(classpath), MAIN]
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


def run(tmp: Path, classpath, *args, flag=True, jopts=(), props=None, env=None, expect=0):
    """One probe JVM; returns (CompletedProcess, key/value dict of stdout). No hs_err file may appear."""
    r = subprocess.run(_cmd(tmp, classpath, flag, jopts, args, props), cwd=tmp, capture_output=True,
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


def test_resource_inside_an_archive_is_refused(kit, tmp_path):
    jar = tmp_path / "probe.jar"
    with zipfile.ZipFile(jar, "w", zipfile.ZIP_DEFLATED) as z:
        for f in kit.classes.rglob("*"):
            if f.is_file():
                z.write(f, f.relative_to(kit.classes).as_posix())
    r, values = run(tmp_path, jar, "load", "native", STEM, expect=3)
    failure = values["failure"]
    assert failure.startswith("jar:") and failure.endswith(ARCHIVE_TAIL)
    assert "pyjvm315/runtime/native/%s/%s" % (kit.tag, kit.libname) in failure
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
