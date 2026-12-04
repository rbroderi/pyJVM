# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the vendored SQLite amalgamation (third_party/sqlite) into the shared library the _sqlite3 runtime module loads.

usage: python tools/vendor_sqlite.py locate        print the cached library's path (exit 1 when there is none)
       python tools/vendor_sqlite.py build         compile it into the cache when it is not there yet, print the path
       python tools/vendor_sqlite.py install DIR   what build_runtime does: copy it under DIR/pyjvm315/runtime/native/

The library is compiled with the host C compiler (cc on Linux; MSVC found through vswhere.exe and vcvars64.bat on
Windows, never assumed on PATH) into a cache outside the repository: ``~/.cache/pyjvm-native/sqlite-<release>-<key>/``
(``PYJVM_NATIVE_CACHE`` names another cache root). ``<key>`` covers the two source files, the compiler flags and the
compiler's version line, so a changed input never reuses an old library. Each build happens in a scratch directory
inside the cache root and is renamed into place when complete. Nothing is written inside the repository.
``PYJVM_SQLITE_SOURCE`` (a test hook) names another source directory; a directory without ``sqlite3.c`` hides the
source.
"""
from __future__ import annotations

import functools
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_ENV = "PYJVM_SQLITE_SOURCE"
CACHE_ENV = "PYJVM_NATIVE_CACHE"
COMPILE_TIMEOUT = 900
NOTICE = "pyjvm: vendored SQLite not built ({reason}); import _sqlite3 will fail unless PYJVM_SQLITE3 is set"

# Plan N6 1.2: exactly these, on both operating systems; every other setting keeps the amalgamation's default.
OPTIONS = (
    "SQLITE_ENABLE_DBSTAT_VTAB",
    "SQLITE_ENABLE_FTS3",
    "SQLITE_ENABLE_FTS3_PARENTHESIS",
    "SQLITE_ENABLE_FTS4",
    "SQLITE_ENABLE_FTS5",
    "SQLITE_ENABLE_GEOPOLY",
    "SQLITE_ENABLE_MATH_FUNCTIONS",
    "SQLITE_ENABLE_PERCENTILE",
    "SQLITE_ENABLE_RTREE",
    "SQLITE_THREADSAFE=1",
    "SQLITE_OMIT_AUTOINIT",
)
_CC_FLAGS = ("-O2", "-fPIC", "-shared", "-fvisibility=hidden", '-DSQLITE_API=__attribute__((visibility("default")))',
             "-Wl,-Bsymbolic", "-Wl,-soname,libpyjvm_sqlite3.so")
_CC_LIBS = ("-lm", "-ldl", "-lpthread")
_MSVC_FLAGS = ("/nologo", "/O2", "/LD", "/MD", "/DSQLITE_API=__declspec(dllexport)")
_LIB_NAMES = {"windows": "pyjvm_sqlite3.dll", "linux": "libpyjvm_sqlite3.so"}
# Characters cmd.exe would interpret inside the vcvars64.bat path it is handed.
_CMD_SPECIAL = set('&|<>^%!"')


class VendorError(Exception):
    """The vendored library cannot be built here; the message is the reason the build_runtime notice prints."""


class Unavailable(VendorError):
    """A lasting reason (unsupported host, no source, no compiler), as opposed to a failed build that may succeed later."""


# Failed builds of this process, by library path: the reason is returned again instead of compiling again.
_FAILED: dict[str, str] = {}
STALE_SECONDS = 86400


@dataclass(frozen=True)
class Compiler:
    kind: str                 # "cc" or "msvc"
    exe: Path
    version: str              # the compiler's version line (part of the cache key)
    vcvars: Path | None = None


def host() -> tuple[str, str] | None:
    """(os, arch) as the runtime names its native directory, or None for an unsupported host."""
    os_name = {"win32": "windows", "linux": "linux"}.get(sys.platform)
    arch = {"amd64": "x86_64", "x86_64": "x86_64"}.get(platform.machine().lower())
    return (os_name, arch) if os_name and arch else None


def source_dir() -> Path:
    return Path(os.environ.get(SOURCE_ENV) or ROOT / "third_party" / "sqlite")


def cache_root() -> Path:
    env = os.environ.get(CACHE_ENV)
    return Path(env) if env else Path.home() / ".cache" / "pyjvm-native"


def _text_bytes(path: Path) -> bytes:
    """A source file's bytes with CRLF folded to LF (a Windows checkout may hold CRLF), so the key is checkout-neutral."""
    return path.read_bytes().replace(b"\r\n", b"\n")


def release(src: Path | None = None) -> str:
    """The release named by VERSION ("release: 3.53.1")."""
    for line in ((src or source_dir()) / "VERSION").read_text(encoding="utf-8").splitlines():
        if line.startswith("release:"):
            return line.split(":", 1)[1].strip()
    raise Unavailable("third_party/sqlite/VERSION names no release")


def library_state() -> str:
    """The vendored library's state for the runtime build key, building it first when needed: ``built: <cache dir>``,
    ``unavailable: <lasting reason>``, or ``failed: <cache dir>`` after a failed build. A failing machine thus reuses one
    runtime without the library; each new process retries the build once, and a later success gives a new key."""
    try:
        lib = build()
    except Unavailable as exc:
        return f"unavailable: {exc}"
    except VendorError:
        try:
            return f"failed: {_plan()[3].parent.name}"
        except (VendorError, OSError, subprocess.SubprocessError) as exc:
            return f"failed: {type(exc).__name__}"
    return f"built: {lib.parent.name}"


def key_material() -> bytes:
    """What selfhost.build_key adds for the vendored library: VERSION's bytes, the option list and library_state()."""
    version = source_dir() / "VERSION"
    data = _text_bytes(version) if version.is_file() else b"no VERSION"
    return data + b"\0" + "\0".join(OPTIONS).encode() + b"\0" + library_state().encode()


def _run_capture(args: list[str], timeout: int = 120, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=timeout, env=env,
                          stdin=subprocess.DEVNULL)


def _find_msvc() -> Compiler | None:
    base = os.environ.get("ProgramFiles(x86)") or os.environ.get("ProgramFiles")
    if not base:
        return None
    vswhere = Path(base) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vswhere.is_file():
        return None
    r = _run_capture([str(vswhere), "-latest", "-products", "*", "-requires",
                      "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"])
    lines = r.stdout.strip().splitlines()
    if r.returncode or not lines:
        return None
    build = Path(lines[0].strip()) / "VC" / "Auxiliary" / "Build"
    vcvars = build / "vcvars64.bat"
    default = build / "Microsoft.VCToolsVersion.default.txt"
    if not vcvars.is_file() or not default.is_file():
        return None
    tools = default.read_text(encoding="utf-8").strip()
    cl = build.parent.parent / "Tools" / "MSVC" / tools / "bin" / "Hostx64" / "x64" / "cl.exe"
    if not cl.is_file():
        return None
    banner = _run_capture([str(cl)])       # cl alone prints its banner on stderr and exits non-zero
    version = next((ln.strip() for ln in banner.stderr.splitlines() if ln.strip()), "")
    return Compiler("msvc", cl, version, vcvars) if version else None


def _find_cc() -> Compiler | None:
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc:
        return None
    r = _run_capture([cc, "--version"])
    lines = r.stdout.strip().splitlines()
    return Compiler("cc", Path(cc), lines[0].strip()) if r.returncode == 0 and lines else None


@functools.lru_cache(maxsize=None)
def find_compiler() -> Compiler | None:
    """The host C compiler, or None. Looked up once per process."""
    if sys.platform == "win32":
        return _find_msvc()
    return _find_cc()


def _flags(compiler: Compiler) -> list[str]:
    if compiler.kind == "msvc":
        return [*_MSVC_FLAGS, *("/D" + o for o in OPTIONS)]
    return [*_CC_FLAGS, *("-D" + o for o in OPTIONS)]


def _command(compiler: Compiler, src: Path, lib: str) -> list[str]:
    """The compile command as a list (never a shell string)."""
    if compiler.kind == "msvc":
        return [str(compiler.exe), *_flags(compiler), str(src / "sqlite3.c"), "/Fe:" + lib]
    return [str(compiler.exe), *_flags(compiler), str(src / "sqlite3.c"), "-o", lib, *_CC_LIBS]


def cache_key(compiler: Compiler, src: Path) -> str:
    h = hashlib.sha256(b"pyjvm-vendor-sqlite-1\0")
    for name in ("sqlite3.c", "sqlite3.h"):
        h.update(name.encode() + b"\0" + hashlib.sha256(_text_bytes(src / name)).digest())
    for part in (*_flags(compiler), *(_CC_LIBS if compiler.kind == "cc" else ()), compiler.kind, compiler.version):
        h.update(part.encode() + b"\0")
    return h.hexdigest()[:12]


def _plan() -> tuple[tuple[str, str], Path, Compiler, Path]:
    """(host, source dir, compiler, the cached library's path), or VendorError naming what is missing."""
    h = host()
    if h is None:
        raise Unavailable(f"unsupported host {sys.platform}-{platform.machine()}")
    src = source_dir()
    if not (src / "sqlite3.c").is_file() or not (src / "sqlite3.h").is_file() or not (src / "VERSION").is_file():
        raise Unavailable(f"no source in {src}")
    compiler = find_compiler()
    if compiler is None:
        raise Unavailable("no C compiler found")
    lib = cache_root() / f"sqlite-{release(src)}-{cache_key(compiler, src)}" / _LIB_NAMES[h[0]]
    return h, src, compiler, lib


def locate() -> Path | None:
    """The cached library for the current source, options and compiler, or None (nothing is compiled)."""
    try:
        lib = _plan()[3]
    except (VendorError, OSError, subprocess.SubprocessError):
        return None
    return lib if lib.is_file() else None


def _msvc_env(vcvars: Path) -> dict[str, str]:
    """The environment vcvars64.bat sets up (INCLUDE, LIB, PATH for cl and link)."""
    if _CMD_SPECIAL & set(str(vcvars)):
        raise VendorError(f"vcvars64.bat path has a character cmd.exe would interpret: {vcvars}")
    cmd = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32" / "cmd.exe"
    r = _run_capture([str(cmd), "/d", "/c", "call", str(vcvars), "&&", "set"], timeout=300)
    if r.returncode:
        raise VendorError(f"vcvars64.bat failed (exit {r.returncode})")
    env = {}
    for line in r.stdout.splitlines():
        name, sep, value = line.partition("=")
        if sep and name:
            env[name] = value
    if "INCLUDE" not in env or "LIB" not in env:
        raise VendorError("vcvars64.bat set no INCLUDE / LIB")
    return env


def _publish(tmp: Path, final: Path) -> None:
    """Rename a finished build into place; a build another process finished first wins."""
    try:
        os.rename(tmp, final)
    except OSError:
        if not final.exists():
            raise
        shutil.rmtree(tmp, ignore_errors=True)


def build() -> Path:
    """The cached library, compiled first when it is not there yet. Unavailable for a lasting reason, VendorError
    when the build failed (remembered for this process: the same reason comes back without compiling again)."""
    try:
        _, src, compiler, lib = _plan()
    except VendorError:
        raise
    except (OSError, subprocess.SubprocessError) as exc:
        raise VendorError(f"{type(exc).__name__}: {exc}") from exc
    if lib.is_file():
        return lib
    if str(lib) in _FAILED:
        raise VendorError(_FAILED[str(lib)])
    try:
        _compile(src, compiler, lib)
    except VendorError as exc:
        _FAILED[str(lib)] = str(exc)
        raise
    except (OSError, subprocess.SubprocessError) as exc:
        _FAILED[str(lib)] = f"{type(exc).__name__}: {exc}"
        raise VendorError(_FAILED[str(lib)]) from exc
    return lib


def _remove_stale(root: Path) -> None:
    """Scratch directories of builds that were killed, older than a day."""
    limit = time.time() - STALE_SECONDS
    for old in root.glob(".sqlite-*.tmp"):
        try:
            if old.is_dir() and old.stat().st_mtime < limit:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass


def _compile(src: Path, compiler: Compiler, lib: Path) -> None:
    final = lib.parent
    final.parent.mkdir(parents=True, exist_ok=True)
    _remove_stale(final.parent)
    work = final.parent / f".{final.name}.{os.getpid()}.tmp"
    shutil.rmtree(work, ignore_errors=True)
    (work / "obj").mkdir(parents=True)
    try:
        env = _msvc_env(compiler.vcvars) if compiler.kind == "msvc" else None
        cmd = _command(compiler, src.resolve(), lib.name)
        start = time.monotonic()
        try:
            r = subprocess.run(cmd, cwd=work / "obj", env=env, capture_output=True, text=True, errors="replace",
                               timeout=COMPILE_TIMEOUT, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            raise VendorError(f"compile timed out after {COMPILE_TIMEOUT} s") from None
        seconds = time.monotonic() - start
        built = work / "obj" / lib.name
        if r.returncode or not built.is_file():
            sys.stderr.write(r.stdout[-4000:] + r.stderr[-4000:])
            raise VendorError(f"compile failed (exit {r.returncode})")
        out = work / "out"
        out.mkdir()
        os.replace(built, out / lib.name)
        (out / "BUILD.txt").write_text(
            f"release {release(src)}\ncompiler {compiler.version}\nseconds {seconds:.1f}\n"
            f"command {' '.join(cmd)}\n", encoding="utf-8")
        _publish(out, final)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def install(output_dir: Path) -> str | None:
    """Copy the library (building it when needed) to output_dir/pyjvm315/runtime/native/<os>-<arch>/; an identical
    copy already there is left alone. Returns None when the library is in place, else the reason it is not (the
    caller prints NOTICE)."""
    try:
        lib = locate() or build()
    except VendorError as exc:
        return str(exc)
    os_name, arch = host()
    dest = Path(output_dir) / "pyjvm315" / "runtime" / "native" / f"{os_name}-{arch}" / lib.name
    try:
        body = lib.read_bytes()
        if dest.is_file() and dest.stat().st_size == len(body) and dest.read_bytes() == body:
            return None
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(lib, dest)
    except OSError as exc:
        return f"cannot copy the library to {dest} ({type(exc).__name__}: {exc})"
    return None


def main(argv: list[str]) -> int:
    if argv == ["locate"]:
        lib = locate()
        print(lib if lib else "not built")
        return 0 if lib else 1
    if argv == ["build"]:
        try:
            print(build())
        except VendorError as exc:
            print(NOTICE.format(reason=exc), file=sys.stderr)
            return 1
        return 0
    if len(argv) == 2 and argv[0] == "install":
        reason = install(Path(argv[1]))
        if reason:
            print(NOTICE.format(reason=reason), file=sys.stderr)
            return 1
        return 0
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
