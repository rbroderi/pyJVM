# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a crate of the rust/ workspace into the native build cache (the pattern of tools/vendor_sqlite.py).

usage: python tools/native_build.py locate CRATE   print the cached library's path (exit 1 when there is none)
       python tools/native_build.py build CRATE    build it into the cache when it is not there yet, print the path
       python tools/native_build.py test           run the workspace's own cargo tests

The library is built with ``cargo build --release --offline --locked`` (the workspace has no dependencies, so the
network is never needed) into ``~/.cache/pyjvm-native/rust-<crate>-<key>/`` (``PYJVM_NATIVE_CACHE`` names another
cache root). ``<key>`` covers every file under rust/ except target/, the crate name, the profile, ``rustc -vV`` and
``cargo --version``, so a changed input never reuses an old library. Each build runs in a scratch directory inside
the cache root (cargo's target directory too) and the result is renamed into place when complete. Nothing is
written inside the repository. ``PYJVM_RUST_SOURCE`` (a test hook) names another workspace directory. cargo is
``shutil.which("cargo")``, else ``~/.cargo/bin/cargo``.
"""
from __future__ import annotations

import hashlib
import os
import platform
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vendor_sqlite import CACHE_ENV, cache_root  # noqa: E402,F401  (CACHE_ENV is re-exported for the tests)

ROOT = Path(__file__).resolve().parent.parent
SOURCE_ENV = "PYJVM_RUST_SOURCE"
BUILD_TIMEOUT = 900
STALE_SECONDS = 86400
PROFILE = "release"
_OS = {"win32": "windows", "linux": "linux", "darwin": "macos"}
_ARCH = {"amd64": "x86_64", "x86_64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"}
_KEY_ENV = ("RUSTFLAGS", "CARGO_ENCODED_RUSTFLAGS", "RUSTC", "RUSTC_WRAPPER")
_TAGS = {"windows-x86_64", "linux-x86_64", "linux-aarch64", "macos-aarch64"}


class BuildError(Exception):
    """cargo failed, or its output is not where it should be; the message says what."""


class Unavailable(BuildError):
    """A lasting reason (no cargo, unsupported host, no source or crate), as opposed to a failed build."""


def platform_tag() -> str | None:
    """The native directory name of this host (one of the four first-tier tags), or None."""
    os_name = _OS.get(sys.platform)
    arch = _ARCH.get(platform.machine().lower())
    tag = f"{os_name}-{arch}"
    return tag if os_name and arch and tag in _TAGS else None


def lib_file(stem: str) -> str:
    """The file cargo produces for a cdylib whose library name is ``stem``."""
    if sys.platform == "win32":
        return f"{stem}.dll"
    if sys.platform == "darwin":
        return f"lib{stem}.dylib"
    return f"lib{stem}.so"


def find_cargo() -> Path | None:
    found = shutil.which("cargo")
    if found:
        return Path(found)
    exe = "cargo.exe" if sys.platform == "win32" else "cargo"
    fallback = Path.home() / ".cargo" / "bin" / exe
    return fallback if fallback.is_file() else None


def find_rustc(cargo: Path) -> Path | None:
    exe = "rustc.exe" if sys.platform == "win32" else "rustc"
    beside = cargo.parent / exe
    if beside.is_file():
        return beside
    found = shutil.which("rustc")
    return Path(found) if found else None


def source_dir() -> Path:
    return Path(os.environ.get(SOURCE_ENV) or ROOT / "rust")


def _run(args: list[str], timeout: int, cwd: Path | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ, CARGO_TERM_COLOR="never")
    return subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=timeout, env=env,
                          cwd=cwd, stdin=subprocess.DEVNULL)


def _version_line(args: list[str], cwd: Path) -> str:
    r = _run(args, 120, cwd=cwd.resolve())
    if r.returncode or not r.stdout.strip():
        raise Unavailable(f"{' '.join(args)} failed (exit {r.returncode})")
    return r.stdout.strip()


def _tools(cwd: Path) -> tuple[Path, str, str]:
    """(cargo, ``rustc -vV``, ``cargo --version``) as seen from the workspace directory ``cwd`` (the build's own
    cwd, so a rustup override in the caller's directory cannot make key and build disagree), or Unavailable."""
    cargo = find_cargo()
    if cargo is None:
        raise Unavailable("no cargo found (not on PATH, and no ~/.cargo/bin/cargo)")
    rustc = find_rustc(cargo)
    if rustc is None:
        raise Unavailable("no rustc found next to cargo or on PATH")
    try:
        return (cargo, _version_line([str(rustc), "-vV"], cwd), _version_line([str(cargo), "--version"], cwd))
    except (OSError, subprocess.SubprocessError) as exc:
        raise Unavailable(f"cannot run the Rust toolchain ({type(exc).__name__}: {exc})") from exc


def _source_files(src: Path) -> list[Path]:
    """Every file under src except a top-level target directory, sorted by relative POSIX path."""
    files = []
    for path in src.rglob("*"):
        rel = path.relative_to(src)
        if rel.parts[0] == "target" or not path.is_file():
            continue
        files.append(path)
    return sorted(files, key=lambda p: p.relative_to(src).as_posix())


def cache_key(crate: str, rustc_v: str, cargo_v: str, src: Path | None = None) -> str:
    src = src or source_dir()
    h = hashlib.sha256(b"pyjvm-native-build-rust-1\0")
    for path in _source_files(src):
        data = path.read_bytes().replace(b"\r\n", b"\n")
        h.update(path.relative_to(src).as_posix().encode() + b"\0" + hashlib.sha256(data).digest())
    for part in (crate, PROFILE, rustc_v, cargo_v, *_env_lines()):
        h.update(part.encode() + b"\0")
    return h.hexdigest()[:12]


def _env_lines() -> list[str]:
    """``name=value`` for every build-affecting variable present, sorted (absent ones contribute nothing)."""
    names = {n for n in os.environ if n.upper().startswith("CARGO_BUILD_")}
    names.update(n for n in _KEY_ENV if n in os.environ)
    return [f"{n}={os.environ[n]}" for n in sorted(names)]


def _plan(crate: str) -> tuple[Path, Path, Path]:
    """(cargo, source dir, the cached library's path), or Unavailable naming what is missing."""
    if platform_tag() is None:
        raise Unavailable(f"unsupported host {sys.platform}-{platform.machine()}")
    src = source_dir()
    if not (src / "Cargo.toml").is_file() or not (src / crate / "Cargo.toml").is_file():
        raise Unavailable(f"no crate {crate} in {src}")
    cargo, rustc_v, cargo_v = _tools(src)
    key = cache_key(crate, rustc_v, cargo_v, src)
    lib = cache_root() / f"rust-{crate}-{key}" / lib_file(crate.replace("-", "_"))
    return cargo, src, lib


def locate(crate: str) -> Path | None:
    """The cached library for the current source and toolchain, or None (nothing is built)."""
    try:
        lib = _plan(crate)[2]
    except (BuildError, OSError, subprocess.SubprocessError):
        return None
    return lib if lib.is_file() else None


def _remove_stale(root: Path) -> None:
    """Scratch directories of builds that were killed, older than a day."""
    limit = time.time() - STALE_SECONDS
    for old in root.glob(".rust-*.tmp"):
        try:
            if old.is_dir() and old.stat().st_mtime < limit:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass


def _publish(tmp: Path, final: Path, libname: str) -> None:
    """Rename a finished build into place. A complete entry already there (another process won) is used and never
    touched. An entry without its library is moved aside first (a unique sibling name, then removed), so a
    complete entry is never deleted."""
    if (final / libname).is_file():
        shutil.rmtree(tmp, ignore_errors=True)
        return
    aside = None
    if final.exists() and not (final / libname).is_file():
        aside = final.with_name(f"{final.name}.damaged-{os.getpid()}-{secrets.token_hex(4)}")
        try:
            os.replace(final, aside)
        except OSError:
            aside = None
            if not (final / libname).is_file():
                raise
    try:
        os.rename(tmp, final)
    except OSError:
        if not (final / libname).is_file():
            raise
        shutil.rmtree(tmp, ignore_errors=True)
    finally:
        if aside is not None:
            shutil.rmtree(aside, ignore_errors=True)


def _cargo(cargo: Path, verb: str, manifest: Path, target: Path, extra: list[str]) -> subprocess.CompletedProcess:
    cmd = [str(cargo), verb, *extra, "--offline", "--locked", "--manifest-path", str(manifest),
           "--target-dir", str(target)]
    try:
        return _run(cmd, BUILD_TIMEOUT, cwd=manifest.resolve().parent)
    except subprocess.TimeoutExpired:
        raise BuildError(f"cargo {verb} timed out after {BUILD_TIMEOUT} s") from None


def build(crate: str) -> Path:
    """The cached library, built first when it is not there yet. Unavailable for a lasting reason, BuildError when
    cargo failed (the last 4000 characters of each stream go to stderr)."""
    try:
        cargo, src, lib = _plan(crate)
    except BuildError:
        raise
    except (OSError, subprocess.SubprocessError) as exc:
        raise BuildError(f"{type(exc).__name__}: {exc}") from exc
    if lib.is_file():
        return lib
    final = lib.parent
    work = final.parent / f".{final.name}.{os.getpid()}.tmp"
    try:
        final.parent.mkdir(parents=True, exist_ok=True)
        _remove_stale(final.parent)
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        try:
            start = time.monotonic()
            r = _cargo(cargo, "build", src / "Cargo.toml", work / "target", ["--release", "-p", crate])
            seconds = time.monotonic() - start
            built = work / "target" / PROFILE / lib.name
            if r.returncode or not built.is_file():
                sys.stderr.write(r.stdout[-4000:] + r.stderr[-4000:])
                raise BuildError(f"cargo build failed (exit {r.returncode}) or produced no {lib.name}")
            out = work / "out"
            out.mkdir()
            os.replace(built, out / lib.name)
            (out / "BUILD.txt").write_text(
                f"crate {crate}\n{_version_line([str(find_rustc(cargo)), '-vV'], src)}\n"
                f"{_version_line([str(cargo), '--version'], src)}\nseconds {seconds:.1f}\n", encoding="utf-8")
            _publish(out, final, lib.name)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    except OSError as exc:
        raise BuildError(f"cannot write the native build cache {final}: {type(exc).__name__}: {exc}") from exc
    if not lib.is_file():
        raise BuildError(f"native build cache entry {final} exists but holds no {lib.name}; delete it")
    return lib


def run_tests() -> int:
    """``cargo test --offline --locked`` for the workspace, with a scratch target directory; cargo's exit code."""
    src = source_dir()
    if not (src / "Cargo.toml").is_file():
        raise Unavailable(f"no workspace in {src}")
    cargo, _, _ = _tools(src)
    root = cache_root()
    root.mkdir(parents=True, exist_ok=True)
    _remove_stale(root)
    work = root / f".rust-test.{os.getpid()}.tmp"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        r = _cargo(cargo, "test", src / "Cargo.toml", work / "target", ["--workspace"])
        sys.stdout.write(r.stdout[-4000:])
        sys.stderr.write(r.stderr[-4000:])
        return r.returncode
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv: list[str]) -> int:
    try:
        if len(argv) == 2 and argv[0] == "locate":
            lib = locate(argv[1])
            print(lib if lib else "not built")
            return 0 if lib else 1
        if len(argv) == 2 and argv[0] == "build":
            print(build(argv[1]))
            return 0
        if argv == ["test"]:
            return run_tests()
    except (BuildError, OSError) as exc:
        print(f"pyjvm: native build failed: {exc}", file=sys.stderr)
        return 1
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
