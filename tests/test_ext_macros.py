# SPDX-License-Identifier: GPL-3.0-or-later
"""R2-04 (Q2 E5): the ``pyjvm`` and ``pyjvm-macros`` crates, through the ``fastmath`` fixture.

``tests/ext/fastmath`` (the sample of ``NATIVE_EXTENSIONS_PLAN.md``, "Functions and a module", character for character,
plus a module exception, ``checked_div`` and ``read_len``) is copied to a temporary directory outside the tree and built
with ``pyjvm315.ext.build.cargo_build`` (offline: the crates patched in from ``rust/``, crates.io replaced by
``rust/vendor``). What is checked:
* the signature strings the macros write, D4's three examples among them; the module's exception;
* the cases ``tests/ext/cases/fastmath_*.py`` pass through the conformance runner against the twin
  ``tests/ext/twins/fastmath.py``; ``fastmath_together.py`` loads ``fastmath`` and ``pyjvm_abifix`` in one process;
* the twin prints the plan's "From Python" results;
* each crate of ``tests/ext/compile_fail`` fails to build with its message;
* no ``target`` directory appears in the repository.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pyjvm315.cli import build_runtime
from pyjvm315.ext import build as ext_build
from pyjvm315.ext.extract import extract
from pyjvm315.hostver import reference_stdlib, reference_version

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests" / "ext"))
import support  # noqa: E402

FIXTURE = ROOT / "tests" / "ext" / "fastmath"
CASES = ROOT / "tests" / "ext" / "cases"
COMPILE_FAIL = ROOT / "tests" / "ext" / "compile_fail"
CASE_NAMES = ["fastmath_basic.py", "fastmath_errors.py", "fastmath_together.py"]

SIGNATURES = {
    # D4's three examples
    "gcd": "(a:i64,b:i64)->i64",
    "mean": "(xs:vec<f64>,*,strict:bool=False)->f64!",
    "crc32": "(data:bytes)->u32",
    # the fixture's own
    "checked_div": "(a:i64,b:i64)->i64!",
    "read_len": "(path:str)->u64!",
}

EXPECTED_ERRORS = {
    "unsupported_type": "pyjvm 0.1 does not support the parameter type `HashMap<String, i64>`",
    "star_args": "`*args` is not supported in pyjvm 0.1",
    "non_literal_default": "the default of `limit` must be a literal",
    "pyo3_signature": "`#[pyo3(...)]` is not supported: pyjvm 0.1 reads these options from `#[pyjvm(...)]`",
    "pyclass": "`#[pyclass]` is not supported in pyjvm 0.1",
    "static_str": "pyjvm 0.1 does not support a named lifetime (`'static`) on a parameter",
    "lifetime_bound": "a lifetime parameter on a #[pyfunction] is not supported in pyjvm 0.1",
}


def _target_dirs() -> set[Path]:
    """The ``target`` directories in the places a cargo build could leave one in the repository."""
    found = {p for p in (ROOT / "target", ROOT / "rust" / "target") if p.exists()}
    for top in (ROOT / "tests", ROOT / "rust", ROOT / "pyjvm315"):
        for dirpath, dirnames, _ in os.walk(top):
            if "target" in dirnames:
                found.add(Path(dirpath) / "target")
            dirnames[:] = [d for d in dirnames if d not in ("target", "vendor", "__pycache__", ".git")]
    return found


def run_tree(cmd: list[str], *, env: dict[str, str], cwd: Path, timeout: int) -> subprocess.CompletedProcess[str]:
    """``subprocess.run`` whose timeout ends the whole process tree (the conformance runner starts java children)."""
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace", env=env,
                         cwd=cwd, stdin=subprocess.DEVNULL, **kw)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, timeout=60)
        elif p.pid > 1:
            os.killpg(p.pid, signal.SIGKILL)   # the child's own session: p.pid is its group id
        p.communicate(timeout=60)
        raise
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """fastmath copied out of the tree and built; the shared cargo target directory, also outside the tree."""
    support.need_cargo()
    before = _target_dirs()
    base = tmp_path_factory.mktemp("fastmath-build")
    assert ROOT not in base.parents, base
    project = base / "fastmath"
    shutil.copytree(FIXTURE, project, ignore=shutil.ignore_patterns("target", "Cargo.lock"))
    targets = base / "cargo-target"
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("CARGO_TARGET_DIR", str(targets))
        lib = ext_build.cargo_build(project, release=False, timeout=900)
    assert targets in lib.parents, lib
    yield {"lib": lib, "base": base, "targets": targets, "before": before}


def test_the_build_is_offline():
    cmd = ext_build.cargo_command(FIXTURE, release=False, cargo=Path("cargo"))
    assert "--offline" in cmd
    assert 'source.crates-io.replace-with="vendored-sources"' in cmd
    assert any(a.startswith("source.vendored-sources.directory=") and "vendor" in a for a in cmd)
    for crate in ext_build.PATCHED:
        assert any(a.startswith(f"patch.crates-io.{crate}.path=") for a in cmd), crate
    online = ext_build.cargo_command(FIXTURE, release=True, online=True, cargo=Path("cargo"))
    assert "--offline" not in online and "--release" in online
    assert not any(a.startswith("source.") for a in online)


def test_the_sample_is_verbatim():
    """The three functions of the plan's sample, character for character; the module function less ``add_class``."""
    plan = (ROOT / "NATIVE_EXTENSIONS_PLAN.md").read_text(encoding="utf-8")
    block = plan.split("**Functions and a module**", 1)[1].split("```rust\n", 1)[1].split("```", 1)[0]
    functions, module = block.split("#[pymodule]\n", 1)
    source = (FIXTURE / "src" / "lib.rs").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert functions in source
    module_lines = [line for line in ("#[pymodule]\n" + module).splitlines() if "add_class" not in line]
    head = "\n".join(module_lines[:-1]) + "\n"   # up to the last add_function line, then the fixture's own lines
    assert head in source, head


def test_signature_strings(built):
    table = extract(built["lib"], "fastmath")
    assert table["abi"] == "0.1" and table["version"] == "0.1.0"
    assert {f["name"]: f["signature"] for f in table["functions"]} == SIGNATURES
    assert all(f["path"] == "direct" for f in table["functions"])
    docs = {f["name"]: f["doc"] for f in table["functions"]}
    assert docs["gcd"] == "Greatest common divisor of two integers."
    assert docs["mean"] is None
    assert table["exceptions"] == [{"name": "FastMathError", "base": "ValueError", "doc": None}]


@pytest.fixture(scope="module")
def kit(built, tmp_path_factory):
    for tool in ("java", "javac"):
        if shutil.which(tool) is None:
            pytest.skip(tool + " is not on PATH")
    abifix = support.build("pyjvm-abifix", tmp_path_factory.mktemp("abifix-build"))
    with tempfile.TemporaryDirectory(prefix="pyjvm-extmacros-test-") as td:
        base = Path(td)
        runtime = base / "runtime"
        build_runtime(runtime)
        (runtime / ".built").write_text("ok", encoding="ascii")   # the runner reuses this runtime build
        fastmath = support.lay_out(base / "fastmath-tree", "fastmath", built["lib"])
        pair = support.lay_out(base / "abifix-tree", "pyjvm_abifix", abifix)
        errors = base / "crash-files"
        errors.mkdir()
        yield {"base": base, "runtime": runtime, "fastmath": fastmath, "abifix": pair, "errors": errors}
        assert not list(errors.glob("hs_err*"))


def _env(kit: dict) -> dict[str, str]:
    lane = sys.executable
    env = {**os.environ, "PYJVM_STDLIB": os.environ.get("PYJVM_STDLIB") or reference_stdlib(lane),
           "PYJVM_LANG_VERSION": "%d.%d" % reference_version(lane), "XDG_CACHE_HOME": str(kit["base"] / "user-cache"),
           "PYJVM_NATIVE_CACHE": str(kit["base"] / "native-cache"), "PYTHONIOENCODING": "utf-8"}
    for key in ("JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "PYJVM_EXT_PATH", "PYJVM_NATIVE_TRACE", "PYJVM_HOME", "PYJVM_PYTHON",
                "PYJVM_ABIFIX_FAIL_INIT", "PYJVM_BUILD_CACHE", "PYJVM_CONFORMANCE_CACHE"):
        env.pop(key, None)
    env.update({"PYJVM_CONFORMANCE_CACHE": str(kit["runtime"]), "PYTHONPATH": str(ROOT),
                "JDK_JAVA_OPTIONS": "-XX:ErrorFile=" + str(kit["errors"] / "hs_err_pid%p.log")})
    return env


def test_the_cases_are_the_three():
    assert sorted(p.name for p in CASES.glob("fastmath_*.py")) == CASE_NAMES


@pytest.mark.parametrize("case", CASE_NAMES)
def test_cases_pass_through_the_conformance_runner(kit, case):
    ext = [kit["fastmath"]] + ([kit["abifix"]] if case == "fastmath_together.py" else [])
    cmd = [sys.executable, "-m", "pyjvm315.conformance", str(CASES / case), "--python", sys.executable,
           "--ext-path", os.pathsep.join(map(str, ext)), "--twin-path", str(support.TWINS), "--json"]
    proc = run_tree(cmd, env=_env(kit), cwd=ROOT, timeout=900)
    assert proc.stdout.strip(), proc.stderr[-3000:]
    report = json.loads(proc.stdout)
    statuses = {r["name"]: (r["status"], r["detail"][:3000]) for r in report["results"]}
    assert list(statuses) == [case], statuses
    assert statuses[case] == ("PASS", ""), statuses
    assert proc.returncode == 0, proc.stderr[-3000:]


def test_the_twin_prints_the_plans_results():
    """The plan's "From Python" block, on CPython against the twin (the runner compares pyJVM's output with this)."""
    env = {**os.environ, "PYTHONPATH": str(support.TWINS), "PYTHONIOENCODING": "utf-8"}
    lines = []
    for case in ("fastmath_basic.py", "fastmath_errors.py"):
        proc = subprocess.run([sys.executable, str(CASES / case)], capture_output=True, encoding="utf-8", errors="replace",
                              cwd=CASES, env=env, timeout=120, stdin=subprocess.DEVNULL)
        assert proc.returncode == 0, proc.stderr[-3000:]
        lines += proc.stdout.splitlines()
    for expected in ("gcd(12, 18) ok int 6",
                     "mean([], strict=True) raise ValueError: mean of empty sequence",
                     "gcd('a', 1) raise TypeError: 'str' object cannot be interpreted as an integer",
                     "gcd(2**70, 1) raise OverflowError: Python int too large to convert to i64",
                     "crc32(b'hello') ok int 907060870"):
        assert expected in lines, (expected, lines)


@pytest.mark.parametrize("name", sorted(EXPECTED_ERRORS))
def test_compile_fail(built, name):
    project = built["base"] / "compile-fail" / name
    shutil.copytree(COMPILE_FAIL / name, project, ignore=shutil.ignore_patterns("target", "Cargo.lock"))
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("CARGO_TARGET_DIR", str(built["targets"]))
        with pytest.raises(ext_build.CargoBuildError) as info:
            ext_build.cargo_build(project, release=False, timeout=900)
    stderr = info.value.stderr
    assert "error" in stderr and EXPECTED_ERRORS[name] in stderr, stderr[-4000:]
    assert "pyjvm 0.1" in stderr, stderr[-4000:]


def test_the_compile_fail_crates_are_the_listed_ones():
    assert sorted(p.name for p in COMPILE_FAIL.iterdir() if p.is_dir()) == sorted(EXPECTED_ERRORS)


def test_no_target_directory_in_the_repository(built):
    # none at all, whether this test's builds made it or not
    assert not _target_dirs(), sorted(_target_dirs())
    assert not (FIXTURE / "target").exists() and not (FIXTURE / "Cargo.lock").exists()
