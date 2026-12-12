# SPDX-License-Identifier: GPL-3.0-or-later
"""R3-01 (Q2 E6): the ``pyjvm-ext`` command, and M1 end to end.

Everything runs in temporary directories outside the tree, with ``PYJVM_NATIVE_CACHE``, ``CARGO_TARGET_DIR``,
``PYJVM_BUILD_CACHE`` and ``XDG_CACHE_HOME`` pointing into them, so the user's ``~/.cache`` is not touched and the
repository gets no ``target`` directory. Builds are offline (the crates patched in from ``rust/``, crates.io replaced by
``rust/vendor``). Checked:
* ``new demo``, then ``test`` (a debug build, the test file run on the JVM), then ``build --release``: a jar whose
  descriptor validates and whose only native entry is the host's, byte for byte the release library of that build;
* ``new`` on an existing directory or a bad name, ``build --target``, a failing and a timed-out test file, and a failed
  cargo build (which leaves neither a jar nor a dev layout) each exit non-zero with their message;
* M1 end to end: ``tests/ext/fastmath`` copied out of the tree, ``pyjvm-ext build --release``, then
  ``pyjvm315 app.py -o out -c App --ext-path <jar>`` and ``java -cp out;jar App`` print what the twin prints on CPython,
  the library loaded from inside the jar (``PYJVM_NATIVE_TRACE=1``).
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

from pyjvm315.ext import descriptor as ext_descriptor
from pyjvm315.ext import scaffold
from pyjvm315.ext.cli import run_tree
from pyjvm315.hostver import reference_stdlib, reference_version

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests" / "ext"))
import support  # noqa: E402

FIXTURE = ROOT / "tests" / "ext" / "fastmath"
CASES = ROOT / "tests" / "ext" / "cases"
TWINS = ROOT / "tests" / "ext" / "twins"
STRIP = ("JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "PYJVM_EXT_PATH", "PYJVM_NATIVE_TRACE", "PYJVM_HOME", "PYJVM_PYTHON",
         "PYJVM_ABIFIX_FAIL_INIT", "PYJVM_BUILD_CACHE", "PYJVM_CONFORMANCE_CACHE", "PYJVM_STDLIB", "PYJVM_LANG_VERSION")


def _target_dirs() -> set[Path]:
    found = {p for p in (ROOT / "target", ROOT / "rust" / "target") if p.exists()}
    for top in (ROOT / "tests", ROOT / "rust", ROOT / "pyjvm315"):
        for dirpath, dirnames, _ in os.walk(top):
            if "target" in dirnames:
                found.add(Path(dirpath) / "target")
            dirnames[:] = [d for d in dirnames if d not in ("target", "vendor", "__pycache__", ".git")]
    return found


@pytest.fixture(scope="module")
def sandbox(tmp_path_factory):
    """A directory outside the tree and the environment that confines every cache and build output to it."""
    support.need_cargo()
    for tool in ("java", "javac"):
        if shutil.which(tool) is None:
            pytest.skip(tool + " is not on PATH")
    before = _target_dirs()
    base = tmp_path_factory.mktemp("ext-cli")
    assert ROOT not in base.parents and "rust" not in base.parts, base
    env = {k: v for k, v in os.environ.items() if k not in STRIP}
    env.update({"PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8", "PYJVM_NATIVE_CACHE": str(base / "native-cache"),
                "CARGO_TARGET_DIR": str(base / "cargo-target"), "PYJVM_BUILD_CACHE": str(base / "build-cache"),
                "XDG_CACHE_HOME": str(base / "xdg"), "CARGO_NET_OFFLINE": "true"})
    work = base / "work"
    work.mkdir()
    yield {"base": base, "work": work, "env": env, "before": before}
    assert _target_dirs() == before, sorted(_target_dirs() - before)


def _popen(cmd: list[str], env: dict[str, str], cwd: Path) -> subprocess.Popen:
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace",
                            env=env, cwd=cwd, stdin=subprocess.DEVNULL, **kw)


def _terminate(proc: subprocess.Popen) -> None:
    """Ask the CLI to stop as a user would (SIGTERM; Ctrl+Break on Windows) so that it can stop its own children."""
    if proc.poll() is None:
        proc.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGTERM)


def _kill(proc: subprocess.Popen) -> None:
    """Last resort, for a process this test started: its whole tree."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=60,
                       stdin=subprocess.DEVNULL)
    elif proc.pid > 1:
        try:
            os.killpg(proc.pid, signal.SIGKILL)   # the child's own session
        except ProcessLookupError:
            pass


def cli(box, *args: str, cwd: Path | None = None, timeout: int = 900):
    """``python -m pyjvm315.ext <args>`` on this lane; returns (status, stdout, stderr). On expiry the CLI gets SIGTERM
    first and 10 s to reap its children, then its tree is killed."""
    proc = _popen([sys.executable, "-m", "pyjvm315.ext", *args], box["env"], cwd or box["work"])
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _terminate(proc)
        try:
            out, err = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            _kill(proc)
            out, err = proc.communicate(timeout=60)
        pytest.fail(f"pyjvm-ext {' '.join(args)} timed out\n{out[-2000:]}\n{err[-2000:]}")
    return proc.returncode, out, err


def new_project(box, name: str) -> Path:
    code, out, err = cli(box, "new", name)
    assert code == 0, err
    return box["work"] / name


def release_lib(box, module: str) -> Path:
    return Path(box["env"]["CARGO_TARGET_DIR"]) / "release" / support.native_build.lib_file(module)


def debug_lib(box, module: str) -> Path:
    return Path(box["env"]["CARGO_TARGET_DIR"]) / "debug" / support.native_build.lib_file(module)


def check_jar(jar: Path, module: str, version: str, lib: Path) -> dict:
    """The jar's entries: manifest, a valid descriptor and the host's library only (the bytes of ``lib``)."""
    tag = support.host_tag()
    with zipfile.ZipFile(jar) as z:
        names = sorted(z.namelist())
        text = z.read(f"META-INF/pyjvm/extensions/{module}.json").decode("ascii")
        d = ext_descriptor.loads(text)
        ext_descriptor.validate(d)
        assert names == sorted(["META-INF/MANIFEST.MF", f"META-INF/pyjvm/extensions/{module}.json",
                                f"META-INF/pyjvm/native/{tag}/{lib.name}"]), names
        assert list(d["libraries"]) == [tag] and d["module"] == module
        assert z.read(f"META-INF/pyjvm/native/{tag}/{lib.name}") == lib.read_bytes()
    return d


# ---- new, develop, test, build -------------------------------------------------------------------------------------

def test_new_writes_the_project(sandbox):
    project = new_project(sandbox, "demo")
    assert sorted(p.relative_to(project).as_posix() for p in project.rglob("*") if p.is_file()) == [
        ".gitignore", "Cargo.toml", "pyjvm-ext.toml", "src/lib.rs", "tests/test_demo.py"]
    assert (project / ".gitignore").read_text() == "target/\n.pyjvm-ext/\ndist/\n"
    cargo = (project / "Cargo.toml").read_text()
    assert 'crate-type = ["cdylib"]' in cargo and 'pyjvm = "0.1"' in cargo and 'name = "demo"' in cargo
    assert (project / "pyjvm-ext.toml").read_text() == '[extension]\nmodule = "demo"\n'
    test = (project / "tests" / "test_demo.py").read_text()
    assert "gcd(12, 18)" in test and "== 6" in test
    assert "fn demo(m: &Bound<'_, PyModule>)" in (project / "src" / "lib.rs").read_text()


def test_new_refuses_an_existing_directory_and_bad_names(sandbox):
    existing = sandbox["work"] / "taken"
    existing.mkdir()
    (existing / "keep.txt").write_text("x")
    code, out, err = cli(sandbox, "new", "taken")
    assert code == 2 and "already exists" in err and err.startswith("pyjvm-ext: error:"), (out, err)
    assert [p.name for p in existing.iterdir()] == ["keep.txt"]
    for bad in ("1abc", "a.b", "a-b", "fn", "class", "math", "pyjvm", "gcd"):
        code, out, err = cli(sandbox, "new", bad)
        assert code == 2 and err.startswith("pyjvm-ext: error:") and len(err.strip().splitlines()) == 1, (bad, out, err)
        assert not (sandbox["work"] / bad).exists(), bad
    for good in ("_x", "a1", "Mixed_Case"):
        scaffold.check_name(good)


def test_build_refuses_a_cross_target(sandbox):
    project = new_project(sandbox, "crossy")
    code, out, err = cli(sandbox, "build", "--target", "x", cwd=project)
    assert code == 2 and "cross targets arrive with R3-02" in err, (out, err)
    assert not (project / "dist").exists() and not (project / "target").exists()


def test_a_directory_that_is_not_a_project(sandbox):
    empty = sandbox["work"] / "empty"
    empty.mkdir()
    for command in ("develop", "build", "test"):
        code, out, err = cli(sandbox, command, cwd=empty)
        assert code == 2 and "pyjvm-ext.toml" in err, (command, err)


def test_test_then_build_release(sandbox):
    project = new_project(sandbox, "demo2")
    started = time.monotonic()
    code, out, err = cli(sandbox, "test", cwd=project)
    assert code == 0, (out, err)
    assert out.splitlines()[-1] == "PASS tests/test_demo2.py", out
    dev = project / ".pyjvm-ext" / "dev"
    assert dev.is_dir() and not (project / "dist").exists()
    d = ext_descriptor.loads((dev / "META-INF" / "pyjvm" / "extensions" / "demo2.json").read_text(encoding="ascii"))
    ext_descriptor.validate(d)
    tag = support.host_tag()
    assert (dev / "META-INF" / "pyjvm" / "native" / tag / debug_lib(sandbox, "demo2").name).read_bytes() == debug_lib(
        sandbox, "demo2").read_bytes()
    assert not release_lib(sandbox, "demo2").exists()
    # develop prints the layout directory
    code, out, err = cli(sandbox, "develop", cwd=project)
    assert code == 0 and Path(out.strip()) == dev, (out, err)
    # build --release: the jar holds the release library of this build, not the debug one
    code, out, err = cli(sandbox, "build", "--release", cwd=project)
    assert code == 0, (out, err)
    jar = project / "dist" / "demo2-0.1.0.jar"
    assert Path(out.strip()) == jar, out
    check_jar(jar, "demo2", "0.1.0", release_lib(sandbox, "demo2"))
    assert release_lib(sandbox, "demo2").read_bytes() != debug_lib(sandbox, "demo2").read_bytes()
    assert time.monotonic() - started < 1800


def test_a_failed_build_leaves_no_jar_and_no_layout(sandbox):
    project = new_project(sandbox, "demo3")
    code, out, err = cli(sandbox, "build", "--release", cwd=project)
    assert code == 0, (out, err)
    jar = project / "dist" / "demo3-0.1.0.jar"
    code, out, err = cli(sandbox, "develop", cwd=project)
    assert code == 0 and jar.is_file() and (project / ".pyjvm-ext" / "dev").is_dir()
    with (project / "src" / "lib.rs").open("a", encoding="utf-8") as f:
        f.write("\nfn broken( {\n")
    code, out, err = cli(sandbox, "build", "--release", cwd=project)
    assert code == 2 and err.startswith("pyjvm-ext: error: cargo build of") and "failed" in err.splitlines()[0], (out, err)
    assert not jar.exists(), "a jar of an earlier run survived a failed build"
    code, out, err = cli(sandbox, "test", cwd=project)
    assert code == 2 and "PASS" not in out and "failed" in err, (out, err)
    assert not (project / ".pyjvm-ext" / "dev").exists(), "a dev layout of an earlier run survived a failed build"


def test_failing_and_timed_out_test_files(sandbox):
    project = new_project(sandbox, "demo4")
    (project / "tests" / "test_a_fail.py").write_text("import demo4\nassert demo4.gcd(4, 6) == 3\n", encoding="utf-8")
    code, out, err = cli(sandbox, "test", "--timeout", "120", cwd=project)
    lines = [line for line in out.splitlines() if line[:4] in ("PASS", "FAIL")]
    assert code == 1, (out, err)
    assert lines[0].startswith("FAIL tests/test_a_fail.py (exit status 1)"), lines
    assert lines[1] == "PASS tests/test_demo4.py", lines
    assert "AssertionError" in out


def test_a_timed_out_test_file_is_a_failure(sandbox):
    project = new_project(sandbox, "demo5")
    for f in (project / "tests").iterdir():
        f.unlink()
    (project / "tests" / "test_slow.py").write_text("import demo5\nimport time\ntime.sleep(25)\nprint('late')\n",
                                                    encoding="utf-8")
    started = time.monotonic()
    code, out, err = cli(sandbox, "test", "--timeout", "10", cwd=project)
    assert code == 1, (out, err)
    assert [line for line in out.splitlines() if line[:4] in ("PASS", "FAIL")] == [
        "FAIL tests/test_slow.py (timed out after 10 s)"], out
    assert "late" not in out
    assert time.monotonic() - started < 600


def _pid_alive(pid: int) -> bool:
    if os.name == "nt":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.OpenProcess.restype = ctypes.c_void_p
        handle = kernel32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        ok = kernel32.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code))
        kernel32.CloseHandle(ctypes.c_void_p(handle))
        return bool(ok) and code.value == 259   # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:   # a zombie (not yet reaped by its parent) is gone for our purposes
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return True


@pytest.mark.parametrize("how", ["terminate"] if os.name == "nt" else ["terminate", "hangup"])
def test_a_signalled_cli_stops_its_cargo(sandbox, how):
    """A fake ``cargo`` that records its pid and sleeps 25 s stands in for a long build; signalling the CLI (SIGTERM or
    SIGHUP; Ctrl+Break on Windows) must stop that process within 10 s, not leave it running."""
    project = new_project(sandbox, "demo6" + how[:3])
    bindir = sandbox["base"] / ("fakebin-" + how)
    bindir.mkdir()
    pidfile = bindir / "cargo.pid"
    sleeper = f"import os,time; open({str(pidfile)!r}, 'w').write(str(os.getpid())); time.sleep(25)"
    if os.name == "nt":
        (bindir / "cargo.cmd").write_text(f'@echo off\r\n"{sys.executable}" -c "{sleeper}"\r\n', encoding="ascii")
    else:
        fake = bindir / "cargo"
        fake.write_text(f'#!/bin/sh\n"{sys.executable}" -c "{sleeper}"\n', encoding="utf-8")
        fake.chmod(0o755)
    env = dict(sandbox["env"], PATH=str(bindir) + os.pathsep + sandbox["env"].get("PATH", os.environ.get("PATH", "")))
    proc = _popen([sys.executable, "-m", "pyjvm315.ext", "build", "--release"], env, project)
    child = None
    try:
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline and proc.poll() is None:
            if pidfile.exists() and pidfile.read_text().strip():
                child = int(pidfile.read_text())
                break
            time.sleep(0.1)
        assert child is not None, "the fake cargo never started"
        assert _pid_alive(child)
        if os.name == "nt":
            proc.send_signal(signal.CTRL_BREAK_EVENT)   # Ctrl+C is off in a new process group
        else:
            proc.send_signal(signal.SIGTERM if how == "terminate" else signal.SIGHUP)
        out, err = proc.communicate(timeout=10)
        assert proc.returncode != 0 and ("terminated by signal" in err or "interrupted" in err), (proc.returncode, err)
        end = time.monotonic() + 10
        while _pid_alive(child) and time.monotonic() < end:
            time.sleep(0.1)
        assert not _pid_alive(child), "the fake cargo outlived the CLI"
    finally:
        if proc.poll() is None:
            _kill(proc)
            proc.communicate(timeout=60)
        if child is not None and _pid_alive(child) and child > 1:
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(child)], capture_output=True, timeout=60)
            else:
                os.kill(child, signal.SIGKILL)


# ---- M1 end to end -------------------------------------------------------------------------------------------------

def test_m1_end_to_end_fastmath(sandbox):
    base = sandbox["base"] / "m1"
    base.mkdir()
    project = base / "fastmath"
    assert ROOT not in project.parents and "rust" not in project.parts
    shutil.copytree(FIXTURE, project, ignore=shutil.ignore_patterns("target", "Cargo.lock", "dist", ".pyjvm-ext"))
    (project / "pyjvm-ext.toml").write_text('[extension]\nmodule = "fastmath"\n', encoding="utf-8")
    code, out, err = cli(sandbox, "build", "--release", cwd=project)
    assert code == 0, (out, err)
    jar = project / "dist" / "fastmath-0.1.0.jar"
    assert Path(out.strip()) == jar
    check_jar(jar, "fastmath", "0.1.0", release_lib(sandbox, "fastmath"))

    app = base / "app.py"
    shutil.copyfile(CASES / "fastmath_basic.py", app)
    lane = sys.executable
    env = dict(sandbox["env"])
    # CPython: the twin of the extension
    twin_env = {**env, "PYTHONPATH": str(TWINS)}
    expected = subprocess.run([lane, str(app)], capture_output=True, encoding="utf-8", errors="replace", cwd=base,
                              env=twin_env, timeout=300, stdin=subprocess.DEVNULL)
    assert expected.returncode == 0, expected.stderr[-3000:]
    assert "gcd(12, 18) ok int 6" in expected.stdout
    # pyjvm315 app.py -o out -c App --ext-path jar
    out_dir = base / "out"
    code, stdout, stderr = run_tree([lane, "-m", "pyjvm315.cli", str(app), "-o", str(out_dir), "-c", "App", "--ext-path",
                                     str(jar)], env=env, cwd=base, timeout=900)
    assert code == 0, (stdout[-2000:], stderr[-3000:])
    # java -cp out<sep>jar App, the library loaded from inside the jar
    env.update({"PYJVM_STDLIB": reference_stdlib(lane), "PYJVM_LANG_VERSION": "%d.%d" % reference_version(lane),
                "PYJVM_HOME": str(ROOT), "PYJVM_PYTHON": lane, "PYJVM_NATIVE_TRACE": "1"})
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-cp", os.pathsep.join([str(out_dir), str(jar)]), "App"]
    code, stdout, stderr = run_tree(cmd, env=env, cwd=base, timeout=600)
    assert code == 0, (stdout[-2000:], stderr[-3000:])
    assert stdout.replace("\r\n", "\n") == expected.stdout.replace("\r\n", "\n")
    assert "extracted" in stderr or "cached" in stderr, stderr[-2000:]
    cache = Path(env["PYJVM_NATIVE_CACHE"])
    assert any(p.is_file() and p.name == release_lib(sandbox, "fastmath").name and "extracted" in p.parts
               for p in cache.rglob("*")), sorted(p.as_posix() for p in cache.rglob("*") if p.is_file())[:20]
