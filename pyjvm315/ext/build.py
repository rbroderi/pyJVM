# SPDX-License-Identifier: GPL-3.0-or-later
"""Build an extension crate with cargo (R2-04, design D9 of ``work/q2_plan.md``).

An extension's ``Cargo.toml`` depends on ``pyjvm = "0.1"``. The crates ``pyjvm``, ``pyjvm-macros`` and ``pyjvm-sys`` are not
on crates.io yet, so the build points cargo at this repository's copies with ``--config patch.crates-io.<crate>.path=...``.
By default the build is offline: ``--offline`` and a source replacement of crates.io by the repository's vendored crates
(``rust/vendor``: ``syn``, ``quote``, ``proc-macro2``, ``unicode-ident``, ...). ``online=True`` drops both, so cargo may
fetch the extension's other dependencies from crates.io.

The build writes to the project's own ``target`` directory unless ``CARGO_TARGET_DIR`` is set.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

RUST_DIR = Path(__file__).resolve().parents[2] / "rust"
PATCHED = ("pyjvm", "pyjvm-macros", "pyjvm-sys")
_LIB_SUFFIXES = (".dll", ".so", ".dylib")


class CargoBuildError(RuntimeError):
    """The build failed or timed out; ``stdout`` holds cargo's JSON messages, ``stderr`` the rendered diagnostics."""

    def __init__(self, message: str, stdout: str = "", stderr: str = "") -> None:
        super().__init__(message if not stderr else f"{message}\n{stderr.rstrip()}")
        self.stdout = stdout
        self.stderr = stderr


def find_cargo() -> Path | None:
    """``cargo`` on PATH, else ``~/.cargo/bin/cargo``."""
    found = shutil.which("cargo")
    if found:
        return Path(found)
    fallback = Path.home() / ".cargo" / "bin" / ("cargo.exe" if sys.platform == "win32" else "cargo")
    return fallback if fallback.is_file() else None


def _toml_string(value: str) -> str:
    # a TOML basic string; JSON's escapes are valid TOML ones for these characters
    return json.dumps(value)


def cargo_command(project: Path, *, release: bool, online: bool = False, cargo: Path | None = None) -> list[str]:
    """The cargo command line ``cargo_build`` runs."""
    if cargo is None:
        cargo = find_cargo()
        if cargo is None:
            raise CargoBuildError("cargo was not found (on PATH or in ~/.cargo/bin)")
    args = [str(cargo), "build", "--manifest-path", str(Path(project) / "Cargo.toml"), "--lib",
            "--message-format=json-render-diagnostics"]
    if release:
        args.append("--release")
    for crate in PATCHED:
        args += ["--config", f"patch.crates-io.{crate}.path={_toml_string(str(RUST_DIR / crate))}"]
    if not online:
        args += ["--offline",
                 "--config", 'source.crates-io.replace-with="vendored-sources"',
                 "--config", f"source.vendored-sources.directory={_toml_string(str(RUST_DIR / 'vendor'))}"]
    return args


def _kill_tree(proc: subprocess.Popen) -> None:
    """Stops cargo and the compilers it started (only this child's tree)."""
    if proc.pid <= 1:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=60,
                       stdin=subprocess.DEVNULL)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)  # the child leads its own group (start_new_session)
        except (ProcessLookupError, PermissionError):
            proc.kill()


def communicate(proc: subprocess.Popen, timeout: float) -> tuple[str, str]:
    """``proc.communicate(timeout=timeout)`` in slices of 0.25 s. On Windows a blocking wait does not return to run a Python
    signal handler (Ctrl+Break), so a long wait is cut up; ``TimeoutExpired`` after ``timeout`` as before."""
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        try:
            return proc.communicate(timeout=max(0.0, min(0.25, remaining)))
        except subprocess.TimeoutExpired:
            if remaining <= 0.25:
                raise


def _library(stdout: str, manifest: Path) -> Path | None:
    found = None
    for line in stdout.splitlines():
        if not line.startswith("{"):
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if msg.get("reason") != "compiler-artifact" or "cdylib" not in msg.get("target", {}).get("kind", []):
            continue
        if Path(msg.get("manifest_path", "")).resolve() != manifest:
            continue
        for name in msg.get("filenames", []):
            if name.endswith(_LIB_SUFFIXES):
                found = Path(name)
    return found


def cargo_build(project: Path, *, release: bool, online: bool = False, timeout: int = 900) -> Path:
    """Builds the extension crate at ``project`` (a ``cdylib``) and returns the built library. Raises
    ``CargoBuildError`` when cargo fails, times out (its process tree is stopped) or builds no library."""
    project = Path(project).resolve()
    manifest = (project / "Cargo.toml").resolve()
    if not manifest.is_file():
        raise CargoBuildError(f"{project} has no Cargo.toml")
    if not (RUST_DIR / "pyjvm" / "Cargo.toml").is_file():
        raise CargoBuildError(f"the pyjvm crates were not found in {RUST_DIR}")
    args = cargo_command(project, release=release, online=online)
    env = dict(os.environ, CARGO_TERM_COLOR="never")
    kwargs: dict = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {"start_new_session": True}
    proc = subprocess.Popen(args, cwd=project, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, errors="replace", **kwargs)
    try:
        stdout, stderr = communicate(proc, timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        stdout, stderr = proc.communicate(timeout=60)
        raise CargoBuildError(f"cargo build of {project} timed out after {timeout} s", stdout, stderr) from None
    except BaseException:
        # an interrupt or a signal handler's exception in this process: cargo leads its own session, so stop its tree here
        _kill_tree(proc)
        try:
            proc.wait(timeout=30)
        except Exception:
            pass
        raise
    if proc.returncode != 0:
        raise CargoBuildError(f"cargo build of {project} failed (exit {proc.returncode})", stdout, stderr)
    lib = _library(stdout, manifest)
    if lib is None or not lib.is_file():
        raise CargoBuildError(f"cargo build of {project} produced no cdylib (is crate-type = [\"cdylib\"] set?)",
                              stdout, stderr)
    return lib
