# SPDX-License-Identifier: GPL-3.0-or-later
"""``pyjvm-ext``: create, build and test a native extension module (R3-01, design D2, D9 and D10 of ``work/q2_plan.md``).

* ``new <name>``      a project with a ``gcd`` function, a test and ``pyjvm-ext.toml``;
* ``develop``         a debug build laid out as a directory, ``.pyjvm-ext/dev`` (prints its path);
* ``build [--release] [--online]``  a build, then ``dist/<name>-<version>.jar`` for this host (prints the jar's path);
* ``test [--timeout N]``  ``develop``, then each ``tests/*.py`` compiled with the extension's name and run on the JVM
  with ``PYJVM_EXT_PATH`` set to the dev layout; one line per file; non-zero when any fails or times out.

Every cargo and JVM child has a timeout and is stopped with its process tree when it expires. An error is a line on
stderr and exit status 2 (cargo's own diagnostics follow that line; a failing test file exits 1). Run it from a checkout:
``uv run --no-project --python <lane> -m pyjvm315.ext <command>`` (the project is not installable yet; M1 works from a
repository checkout only, D9).
"""
from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from . import build as _build
from . import layout as _layout
from . import scaffold as _scaffold
from .extract import ExtractError, extract

ROOT = Path(__file__).resolve().parents[2]
CONFIG = "pyjvm-ext.toml"
DEV_DIR = Path(".pyjvm-ext") / "dev"
BUILD_TIMEOUT = 900
TEST_TIMEOUT = 300
RUNTIME_BUILD_TIMEOUT = 900
_VERSION_CHARS = frozenset("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.+-_")


class CliError(RuntimeError):
    """A failure the user can act on; the message is one line."""


@dataclass(frozen=True)
class Project:
    directory: Path
    module: str
    version: str


def _native_build():
    from ..cli import _tool
    return _tool("native_build", ROOT / "runtime")


def host_tag() -> str:
    tag = _native_build().platform_tag()
    if tag is None:
        raise CliError("this host has no native library tag (the first-tier platforms are linux-x86_64, "
                       "windows-x86_64, linux-aarch64 and macos-aarch64)")
    return tag


def load_project(directory: str | os.PathLike[str]) -> Project:
    """The project at ``directory``: its module from ``pyjvm-ext.toml`` and its version from ``Cargo.toml``."""
    directory = Path(directory).resolve()
    config, cargo = directory / CONFIG, directory / "Cargo.toml"
    for path in (config, cargo):
        if not path.is_file():
            raise CliError(f"{path} not found (run this in an extension project, or create one with 'pyjvm-ext new <name>')")

    def read(path: Path, table: str, key: str, example: str):
        try:
            return tomllib.loads(path.read_text(encoding="utf-8"))[table][key]
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
            raise CliError(f"cannot read {path}: {exc}") from None
        except (KeyError, TypeError):
            raise CliError(f"{path} has no {key!r} in [{table}] (expected {example})") from None

    module = read(config, "extension", "module", '[extension] module = "<name>"')
    version = read(cargo, "package", "version", '[package] version = "<x.y.z>"')
    if not isinstance(module, str) or not _scaffold.NAME.fullmatch(module):
        raise CliError(f"{config}: module {module!r} is not a module name (letters, digits and '_', not starting with a digit)")
    if not isinstance(version, str) or not version or not set(version) <= _VERSION_CHARS:
        raise CliError(f"{cargo}: [package] version must be a plain string such as \"0.1.0\" (got {version!r})")
    return Project(directory, module, version)


def _build_lib(project: Project, *, release: bool, online: bool) -> Path:
    return _build.cargo_build(project.directory, release=release, online=online, timeout=BUILD_TIMEOUT)


def _descriptor_for(project: Project, lib: Path) -> dict:
    return _layout.make_descriptor(project.module, extract(lib, project.module), {host_tag(): lib.name})


def develop(project: Project, *, online: bool = False) -> Path:
    """Debug build, then the layout directory ``<project>/.pyjvm-ext/dev``; returns it. An earlier layout is removed first,
    so a failed build leaves none."""
    dev = project.directory / DEV_DIR
    shutil.rmtree(dev, ignore_errors=True)
    if dev.exists():
        raise CliError(f"cannot remove the old layout {dev}")
    lib = _build_lib(project, release=False, online=online)
    return _layout.write_layout(dev, _descriptor_for(project, lib), {host_tag(): lib})


def build(project: Project, *, release: bool, online: bool = False) -> Path:
    """Build, then ``dist/<module>-<version>.jar`` from the library of that build; returns the jar. A jar of that name left
    by an earlier run is deleted before cargo starts, so a failed build leaves no jar."""
    jar = project.directory / "dist" / f"{project.module}-{project.version}.jar"
    if jar.exists():
        jar.unlink()
    lib = _build_lib(project, release=release, online=online)
    return _layout.write_jar(jar, _descriptor_for(project, lib), {host_tag(): lib})


def run_tree(cmd: list[str], *, env: dict[str, str], cwd: Path, timeout: float) -> tuple[int | None, str, str]:
    """Runs ``cmd``; on expiry its whole process tree is stopped and the status is None. Returns (status, stdout, stderr)."""
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace",
                            env=env, cwd=cwd, stdin=subprocess.DEVNULL, **kw)
    try:
        out, err = _build.communicate(proc, timeout)
    except subprocess.TimeoutExpired:
        _build._kill_tree(proc)
        out, err = proc.communicate(timeout=60)
        return None, out, err
    except BaseException:
        # an interrupt or a signal handler's exception in this process: the child leads its own session, so stop its tree
        _build._kill_tree(proc)
        try:
            proc.wait(timeout=30)
        except Exception:
            pass
        raise
    return proc.returncode, out, err


def _runtime_dir() -> Path:
    """The cached runtime build (keyed by the sources, built on first use). ``PYJVM_BUILD_CACHE`` names the cache root."""
    from ..selfhost import cached_build
    root = os.environ.get("PYJVM_BUILD_CACHE")
    if not root:
        cache_home = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
        root = str(Path(cache_home) / "pyjvm-ext" / "build")
    try:
        home, _ = cached_build(Path(root), timeout=RUNTIME_BUILD_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise CliError(f"building the runtime (javac) took longer than {RUNTIME_BUILD_TIMEOUT} s") from None
    return home


def run_tests(project: Project, dev: Path, timeout: float, out=None) -> int:
    """Compiles and runs each ``tests/*.py`` against the layout ``dev``; 0 when all pass, else 1."""
    from ..compiler import CompileError
    from ..driver import compile_file
    from ..hostver import reference_stdlib, reference_version
    from .paths import module_names
    out = out or sys.stdout
    tests = sorted((project.directory / "tests").glob("*.py"))
    if not tests:
        raise CliError(f"no tests found: {project.directory / 'tests' / '*.py'}")
    java = shutil.which("java")
    if java is None:
        raise CliError("java was not found on PATH (Java 25 or later is needed to run the tests)")
    runtime = _runtime_dir()
    lane = sys.executable
    env = {**os.environ, "PYJVM_EXT_PATH": str(dev), "PYJVM_STDLIB": os.environ.get("PYJVM_STDLIB") or reference_stdlib(lane),
           "PYJVM_LANG_VERSION": "%d.%d" % reference_version(lane), "PYJVM_HOME": str(ROOT), "PYJVM_PYTHON": lane,
           "PYTHONIOENCODING": "utf-8"}
    ext_modules = module_names([str(dev)])
    failures = 0
    for test in tests:
        rel = test.relative_to(project.directory).as_posix()
        detail = ""
        with tempfile.TemporaryDirectory(prefix="pyjvm-ext-test-") as td:
            try:
                compile_file(test, Path(td), "PyjvmExtTest", ext_modules=ext_modules)
            except CompileError as exc:
                status, detail = "FAIL", f"compile error: {exc}"
            else:
                cmd = [java, "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8",
                       "-Dstderr.encoding=UTF-8", "-cp", os.pathsep.join([td, str(runtime)]), "PyjvmExtTest"]
                code, stdout, stderr = run_tree(cmd, env=env, cwd=project.directory, timeout=timeout)
                if code is None:
                    status, detail = "FAIL", f"timed out after {timeout:g} s"
                elif code != 0:
                    status, detail = "FAIL", f"exit status {code}\n{stdout.rstrip()}\n{stderr.rstrip()}".rstrip()
                else:
                    status = "PASS"
        first, _, rest = detail.partition("\n")
        print(f"{status} {rel}" + (f" ({first})" if first else ""), file=out)
        if rest.strip():
            print("\n".join("    " + line for line in rest.strip().splitlines()[-40:]), file=out)
        failures += status != "PASS"
    return 1 if failures else 0


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="pyjvm-ext", description="Create, build and test a pyJVM native extension module.")
    sub = ap.add_subparsers(dest="command", required=True, metavar="{new,develop,build,test}")

    def project_arg(p: argparse.ArgumentParser) -> None:
        p.add_argument("--project", default=".", metavar="DIR", help="the project directory (default: the current one)")

    p = sub.add_parser("new", help="create a project")
    p.add_argument("name", help="the module name (letters, digits and '_')")
    p = sub.add_parser("develop", help="debug build into .pyjvm-ext/dev")
    project_arg(p)
    p.add_argument("--online", action="store_true", help="let cargo fetch the crate's own dependencies")
    p = sub.add_parser("build", help="build dist/<name>-<version>.jar for this host")
    project_arg(p)
    p.add_argument("--release", action="store_true", help="a release build")
    p.add_argument("--online", action="store_true", help="let cargo fetch the crate's own dependencies")
    p.add_argument("--target", metavar="TRIPLE", help="not supported yet")
    p = sub.add_parser("test", help="develop, then run tests/*.py on the JVM")
    project_arg(p)
    p.add_argument("--online", action="store_true", help="let cargo fetch the crate's own dependencies")
    p.add_argument("--timeout", type=float, default=TEST_TIMEOUT, metavar="SECONDS",
                   help=f"limit for each test file (default {TEST_TIMEOUT})")
    return ap


class _Terminated(BaseException):
    """Raised by the signal handlers so that ``finally`` blocks stop the live cargo or java tree before the CLI exits."""

    def __init__(self, signum: int) -> None:
        super().__init__(signum)
        self.signum = signum


def _raise_terminated(signum, frame) -> None:
    raise _Terminated(signum)


def _termination_signals() -> list[int]:
    names = ("SIGTERM", "SIGHUP") if os.name != "nt" else ("SIGBREAK",)
    return [getattr(signal, n) for n in names if hasattr(signal, n)]


def main(argv: Sequence[str] | None = None) -> int:
    """The command line. SIGTERM and SIGHUP (POSIX) or Ctrl+Break (Windows) and Ctrl+C stop the running cargo or java
    tree and end the command with status 128 + the signal number (130 for Ctrl+C)."""
    ns = _parser().parse_args(argv)
    saved: dict[int, object] = {}
    if threading.current_thread() is threading.main_thread():
        for signum in _termination_signals():
            saved[signum] = signal.signal(signum, _raise_terminated)
    try:
        return _main(ns)
    except _Terminated as exc:
        print(f"pyjvm-ext: terminated by signal {exc.signum}", file=sys.stderr)
        return 128 + exc.signum
    except KeyboardInterrupt:
        print("pyjvm-ext: interrupted", file=sys.stderr)
        return 130
    finally:
        for signum, handler in saved.items():
            signal.signal(signum, handler)


def _main(ns: argparse.Namespace) -> int:
    try:
        if ns.command == "new":
            print(_scaffold.create(ns.name, Path.cwd()))
            return 0
        if ns.command == "build" and ns.target is not None:
            raise CliError("cross targets arrive with R3-02")
        if ns.command == "test" and not ns.timeout > 0:
            raise CliError("--timeout must be positive")
        project = load_project(ns.project)
        if ns.command == "develop":
            print(develop(project, online=ns.online))
        elif ns.command == "build":
            print(build(project, release=ns.release, online=ns.online))
        else:
            return run_tests(project, develop(project, online=ns.online), ns.timeout)
        return 0
    except _build.CargoBuildError as exc:
        print(f"pyjvm-ext: error: {str(exc).splitlines()[0]}", file=sys.stderr)
        if exc.stderr.strip():
            print(exc.stderr.rstrip(), file=sys.stderr)
        return 2
    except (CliError, _scaffold.ScaffoldError, ExtractError, ValueError, OSError, subprocess.SubprocessError,
            RuntimeError) as exc:
        print(f"pyjvm-ext: error: {' '.join(str(exc).split())}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
