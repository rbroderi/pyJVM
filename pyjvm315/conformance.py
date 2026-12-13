# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import shutil

from .compiler import CompileError
from .driver import compile_file
from .ext.paths import module_names
from .cli import build_runtime
from .classfile import DEFAULT_TARGET, JAVA_TARGETS
from .hostver import python_below, reference_stdlib, reference_version, required_python


@dataclass
class Result:
    name: str
    status: str
    detail: str = ""


def _run(cmd: list[str], *, cwd: Path | None = None, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update(extra_env or {})
    env.setdefault("PYTHONHASHSEED", "0")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    # Both sides write UTF-8 (PYTHONIOENCODING, -Dstdout.encoding); decode it as such rather than with the host's locale
    # codec, which is cp1252 on a Windows host below 3.15 (no UTF-8 mode by default).
    return subprocess.run(cmd, cwd=cwd, encoding="utf-8", errors="replace", capture_output=True, env=env)


def _stdout(proc: subprocess.CompletedProcess[str]) -> str:
    return proc.stdout.replace("\r\n", "\n")


def _python_exception(stderr: str) -> str | None:
    lines = [line.strip() for line in stderr.replace("\r\n", "\n").splitlines() if line.strip()]
    for line in reversed(lines):
        match = re.match(r"([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception))(?::.*)?$", line)
        if match:
            return match.group(1)
    return None


def _jvm_exception(stderr: str) -> str | None:
    lines = [line.strip() for line in stderr.replace("\r\n", "\n").splitlines() if line.strip()]
    for line in lines:
        line = re.sub(r'^Exception in thread "[^"]+"\s+', "", line)
        # PyRuntime.PyException renders its Python exception type in the message.
        match = re.search(r"(?:^|\s)([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception))(?::|$)", line)
        if match:
            return match.group(1)
        # Map common uncaught JVM implementation exceptions to Python categories.
        if "ArithmeticException" in line:
            return "ZeroDivisionError"
        if "IndexOutOfBoundsException" in line:
            return "IndexError"
        if "NoSuchElementException" in line:
            return "KeyError"
        if "IllegalArgumentException" in line or "ClassCastException" in line:
            return "TypeError"
    return None


def compare_file(source: Path, python_exe: str, java_exe: str = "java", runtime_cache: Path | None = None, *,
                 target: int = DEFAULT_TARGET, selfhosted: Path | None = None, ext_path: list[str] = (),
                 twin_path: list[str] = ()) -> Result:
    """``ext_path``: jars or layout directories of extension modules, given to the compiler (``--ext-path``) and put on
    the JVM's class path; ``twin_path``: directories put in front of CPython's ``PYTHONPATH`` (the twin modules, design
    D8). Neither reaches the other side."""
    source = source.resolve()
    needed = required_python(source.read_text(encoding="utf-8"))
    if needed is not None and reference_version(python_exe) < needed:
        return Result(source.name, "SKIP", "requires python >= %d.%d" % needed)
    below = python_below(source.read_text(encoding="utf-8"))
    if below is not None and reference_version(python_exe) >= below:
        return Result(source.name, "SKIP", "requires python < %d.%d" % below)
    py_env = None
    if twin_path:
        py_env = {"PYTHONPATH": os.pathsep.join([*twin_path, *([os.environ["PYTHONPATH"]] if os.environ.get("PYTHONPATH") else [])])}
    py = _run([python_exe, str(source)], cwd=source.parent, extra_env=py_env)

    with tempfile.TemporaryDirectory(prefix="pyjvm315-") as td:
        out = Path(td)
        try:
            compile_file(source, out, "ConformanceMain", target=target,
                         ext_modules=module_names(list(ext_path)) if ext_path else None)
            if runtime_cache is None:
                build_runtime(out)
            else:
                cached_pkg = runtime_cache / "pyjvm315"
                if cached_pkg.exists():
                    shutil.copytree(cached_pkg, out / "pyjvm315", dirs_exist_ok=True)
        except CompileError as exc:
            return Result(source.name, "UNSUPPORTED", str(exc))
        except Exception as exc:
            return Result(source.name, "ERROR", f"build failed: {exc}")
        # exec()/eval()/compile() compile through the host-Python backend (until the compiler is self-hosted)
        backend_env = {"PYJVM_LANG_VERSION": "%d.%d" % reference_version(python_exe)}
        # run-time imports read importlib and the stdlib from the reference interpreter's own library (PYJVM_STDLIB overrides)
        backend_env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(python_exe)
        classpath = os.pathsep.join([str(out), *ext_path])
        if selfhosted is not None:
            # the compiler runs in-process from its own class files: the JVM is given no host Python at all
            classpath += os.pathsep + str(selfhosted)
        else:
            backend_env.update(PYJVM_HOME=str(Path(__file__).resolve().parent.parent), PYJVM_PYTHON=python_exe)
        jvm = _run([java_exe, "--enable-native-access=ALL-UNNAMED", "-Xverify:all", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8", "-cp", classpath, "ConformanceMain"],
                   cwd=source.parent, extra_env=backend_env)

    if _stdout(jvm) != _stdout(py):
        return Result(source.name, "FAIL", f"stdout differs\nCPython: {py.stdout!r}\nJVM:     {jvm.stdout!r}\nJVM stderr: {jvm.stderr!r}")

    if py.returncode == 0:
        if jvm.returncode != 0:
            return Result(source.name, "FAIL", f"JVM exited {jvm.returncode}: {jvm.stderr.strip()}")
        return Result(source.name, "PASS")

    if jvm.returncode == 0:
        return Result(source.name, "FAIL", "CPython raised but JVM completed successfully")

    py_exc = _python_exception(py.stderr)
    jvm_exc = _jvm_exception(jvm.stderr)
    if py_exc is None or jvm_exc is None:
        return Result(source.name, "FAIL", f"could not normalize exception\nCPython: {py.stderr!r}\nJVM: {jvm.stderr!r}")
    if py_exc != jvm_exc:
        return Result(source.name, "FAIL", f"exception differs: CPython={py_exc}, JVM={jvm_exc}")
    return Result(source.name, "PASS", f"matched exception {py_exc}")


def run_suite(path: Path, python_exe: str, java_exe: str = "java", *,
              target: int = DEFAULT_TARGET, selfhosted: bool = False, ext_path: list[str] = (),
              twin_path: list[str] = ()) -> list[Result]:
    """``ext_path`` and ``twin_path``: as for ``compare_file`` (design D8), for every case."""
    if path.is_file():
        files = [path]
    else:
        candidates = sorted(path.rglob("*.py"))
        # A directory with main.py is a multi-file conformance case; helper
        # modules and package __init__.py files are dependencies, not separate
        # executable cases.
        def inside_case(f: Path) -> bool:
            return any((d / "main.py").exists() for d in f.parents if d != path and path in d.parents)
        files = [f for f in candidates if f.name != "__init__.py" and not (f.name != "main.py" and inside_case(f))]
    # javac startup dominated the old runner because the tiny support runtime was
    # rebuilt for every file. Build it once per suite and copy the class package
    # into each isolated test output directory.
    shared = os.environ.get("PYJVM_CONFORMANCE_CACHE")
    if shared:
        # Opt-in persistent cache of the built runtime and self-hosted compiler (keyed by the caller; wipe it when the
        # sources change). Lets many short invocations share one build.
        runtime_cache = Path(shared)
        classes = None
        if not (runtime_cache / ".built").exists():
            runtime_cache.mkdir(parents=True, exist_ok=True)
            build_runtime(runtime_cache)
            if selfhosted:
                from .selfhost import build_selfhosted
                build_selfhosted(runtime_cache / "selfhosted")
            (runtime_cache / ".built").write_text("ok")
        if selfhosted:
            classes = runtime_cache / "selfhosted" / "stage1"
        return [compare_file(f, python_exe, java_exe, runtime_cache, target=target, selfhosted=classes, ext_path=ext_path,
                             twin_path=twin_path) for f in files]
    keyed = os.environ.get("PYJVM_BUILD_CACHE")
    if keyed:
        # Persistent builds keyed by a hash of the compiler and runtime sources (rebuilt automatically when they change)
        from .selfhost import cached_build
        runtime_cache, classes = cached_build(Path(keyed), selfhosted)
        return [compare_file(f, python_exe, java_exe, runtime_cache, target=target, selfhosted=classes, ext_path=ext_path,
                             twin_path=twin_path) for f in files]
    with tempfile.TemporaryDirectory(prefix="pyjvm315-runtime-") as td:
        runtime_cache = Path(td)
        build_runtime(runtime_cache)
        classes = None
        if selfhosted:
            from .selfhost import build_selfhosted
            classes = build_selfhosted(Path(td) / "selfhosted")
        return [compare_file(f, python_exe, java_exe, runtime_cache, target=target, selfhosted=classes, ext_path=ext_path,
                             twin_path=twin_path) for f in files]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Differential CPython -> JVM conformance runner")
    ap.add_argument("path", type=Path, help="A .py file or directory of .py cases")
    ap.add_argument("--python", default=sys.executable, help="Reference CPython executable (its version selects version-gated cases; 3.13 is the minimum)")
    ap.add_argument("--java", default="java")
    ap.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    ap.add_argument("--unsupported-summary", action="store_true", help="Group unsupported cases by compiler reason")
    ap.add_argument("--target", type=int, choices=JAVA_TARGETS, default=DEFAULT_TARGET)
    ap.add_argument("--selfhosted", action="store_true",
                    help="run exec/eval/compile through the self-hosted compiler on the JVM (no host Python)")
    ap.add_argument("--ext-path", action="append", default=[], metavar="PATHS",
                    help=f"Jars or layout directories of extension modules, separated by {os.pathsep!r}; may be repeated. "
                         "Given to the compiler as extension modules and put on the JVM class path (not seen by CPython)")
    ap.add_argument("--twin-path", action="append", default=[], metavar="PATHS",
                    help=f"Directories of twin modules, separated by {os.pathsep!r}; may be repeated. Put in front of "
                         "CPython's PYTHONPATH only (not seen by the JVM)")
    ns = ap.parse_args(argv)
    ext_path = [str(Path(p).resolve()) for value in ns.ext_path for p in value.split(os.pathsep) if p]
    twin_path = [str(Path(p).resolve()) for value in ns.twin_path for p in value.split(os.pathsep) if p]
    try:
        module_names(ext_path)
    except ValueError as exc:
        ap.error(f"--ext-path: {exc}")
    for p in twin_path:
        if not Path(p).is_dir():
            ap.error(f"--twin-path: {p} is not a directory")
    # The program is compiled on this interpreter (its ast.parse grammar, its annotation semantics), so a lane is
    # only tested faithfully when the reference is the same version: run each lane under its own CPython.
    host, ref = tuple(sys.version_info[:2]), tuple(reference_version(ns.python))
    if host != ref:
        ap.error("--python is CPython %d.%d but this runner is %d.%d; run the conformance runner under the lane's "
                 "own interpreter (e.g. python3.13 -m pyjvm315.conformance ... --python python3.13)" % (ref + host))
    results = run_suite(ns.path, ns.python, ns.java, target=ns.target, selfhosted=ns.selfhosted, ext_path=ext_path,
                        twin_path=twin_path)

    passed = sum(r.status == "PASS" for r in results)
    unsupported = sum(r.status == "UNSUPPORTED" for r in results)
    failed = sum(r.status in {"FAIL", "ERROR"} for r in results)
    skipped = sum(r.status == "SKIP" for r in results)

    if ns.json:
        print(json.dumps({
            "summary": {"passed": passed, "unsupported": unsupported, "failed": failed, "skipped": skipped},
            "results": [asdict(r) for r in results],
        }, indent=2))
    else:
        for r in results:
            print(f"{r.status:11} {r.name}" + (f" - {r.detail}" if r.detail else ""))
        print(f"\n{passed} passed, {unsupported} unsupported, {failed} failed" + (f", {skipped} skipped (version-gated)" if skipped else ""))
        if ns.unsupported_summary and unsupported:
            print("\nUnsupported feature summary:")
            reasons = Counter(r.detail for r in results if r.status == "UNSUPPORTED")
            for reason, count in reasons.most_common():
                print(f"  {count:4}  {reason}")
    return 1 if (failed or unsupported) else 0


if __name__ == "__main__":
    raise SystemExit(main())
