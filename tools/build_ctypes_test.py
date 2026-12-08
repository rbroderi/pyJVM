# SPDX-License-Identifier: GPL-3.0-or-later
"""Build CPython's ``_ctypes_test`` for the test_ctypes run (N6 ctypes ticket 19): a test-only C build, never shipped.

usage: python tools/build_ctypes_test.py locate [--tag TAG]    print the cached library's path (exit 1 when there is none)
       python tools/build_ctypes_test.py build [--tag TAG]     compile it into the cache when it is not there yet, print the path
       python tools/build_ctypes_test.py corpus [--tag TAG]    extract the tag's Lib/test/test_ctypes (and what it imports) into
                                                               the cache, print the Lib directory (the --corpus of
                                                               tools/run_cpython_test.py)

``Modules/_ctypes/_ctypes_test.c`` of the tag (and ``_ctypes_test.h`` and ``_ctypes_test_generated.c.h`` where the tag has
them) are read with ``git show`` from a CPython checkout (``PYJVM_CPYTHON_SRC``, else ``E:/cpython`` on Windows and
``~/cpython`` elsewhere) and compiled UNMODIFIED against the stub ``Python.h`` and ``pyconfig.h`` in
tests/native/ctypes_test_stub/ (every Python C-API function in the stub aborts: the library is only ever loaded by
ctypes as a plain C library). The compiler is the one tools/vendor_sqlite.py finds. The output lives in the native build
cache (never in the repository, never in a runtime build)::

    <cache_root()>/ctypes-test-<tag>-<key>/_ctypes_test.dll | lib_ctypes_test.so
                                          /_ctypes_test.py      what ``import _ctypes_test`` finds
                                          /BUILD.txt

The Linux file is not named ``_ctypes_test.so``: an import of ``_ctypes_test`` would take that for an extension module
(its ``PyInit__ctypes_test`` is a stub that aborts) before it reaches ``_ctypes_test.py``.

``_ctypes_test.py`` sets ``__file__`` to the library's path (the tests pass it to ``CDLL``) and defines ``func`` and
``func_si`` (the module methods that do nothing after parsing their arguments). The directory goes on ``sys.path`` for the
test run. ``<tag>`` defaults to the running interpreter's ``v<major>.<minor>.<micro>``; ``<key>`` covers the source files,
the stubs, the compiler flags, the compiler's version line and the text of ``_ctypes_test.py``.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vendor_sqlite as vs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STUB_DIR = ROOT / "tests" / "native" / "ctypes_test_stub"
STUB_FILES = ("Python.h", "pyconfig.h")
SOURCE_ENV = "PYJVM_CPYTHON_SRC"
GIT_TIMEOUT = 300
# the test_ctypes corpus: the `test` package files the run needs (test_ctypes imports test.support; regrtest_guard imports
# test.support too)
CORPUS_PATHS = ("Lib/test/__init__.py", "Lib/test/support", "Lib/test/libregrtest", "Lib/test/test_ctypes")
SOURCE_FILES = ("_ctypes_test.c", "_ctypes_test.h", "_ctypes_test_generated.c.h")
LIB_NAMES = {"windows": "_ctypes_test.dll", "linux": "lib_ctypes_test.so"}
_CC_FLAGS = ("-O2", "-fPIC", "-shared")
_CC_LIBS = ("-lm",)
_MSVC_FLAGS = ("/nologo", "/O2", "/LD", "/MD", "/std:c11")
_MSVC_LIBS = ("ole32.lib", "oleaut32.lib")

MODULE_TEXT = '''\
# The Python-visible part of CPython's _ctypes_test for the pyJVM test_ctypes run, written by tools/build_ctypes_test.py.
# The library itself is C (compiled unmodified from CPython's Modules/_ctypes/_ctypes_test.c); the tests only pass its path
# to CDLL. The two functions below are the module methods that do nothing after parsing their arguments.
__file__ = {path!r}


def func():
    return None


def func_si(name, i):
    return None
'''


class BuildError(Exception):
    """The test library cannot be built here; the message is the reason."""


def default_tag() -> str:
    return "v%d.%d.%d" % sys.version_info[:3]


def source_checkout() -> Path:
    env = os.environ.get(SOURCE_ENV)
    if env:
        return Path(env)
    return Path("E:/cpython") if sys.platform == "win32" else Path.home() / "cpython"


def _git(checkout: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(checkout), *args], capture_output=True, timeout=GIT_TIMEOUT,
                          stdin=subprocess.DEVNULL)


def fetch_sources(tag: str) -> dict[str, bytes]:
    """The tag's _ctypes_test files, byte for byte as git stores them (``git show``)."""
    checkout = source_checkout()
    if not (checkout / ".git").exists():
        raise BuildError(f"no CPython checkout at {checkout} (set {SOURCE_ENV})")
    found = {}
    for name in SOURCE_FILES:
        r = _git(checkout, "show", f"{tag}:Modules/_ctypes/{name}")
        if r.returncode == 0:
            found[name] = r.stdout
        elif name == "_ctypes_test.c":
            raise BuildError(f"git show {tag}:Modules/_ctypes/{name} failed in {checkout}: "
                             + r.stderr.decode("utf-8", "replace").strip())
    return found


def _stub_bytes(name: str) -> bytes:
    return (STUB_DIR / name).read_bytes().replace(b"\r\n", b"\n")


def _flags(compiler: vs.Compiler) -> list[str]:
    return list(_MSVC_FLAGS if compiler.kind == "msvc" else _CC_FLAGS)


def cache_key(compiler: vs.Compiler, sources: dict[str, bytes]) -> str:
    h = hashlib.sha256(b"pyjvm-ctypes-test-1\0")
    for name in sorted(sources):
        h.update(name.encode() + b"\0" + hashlib.sha256(sources[name]).digest())
    for name in STUB_FILES:
        h.update(name.encode() + b"\0" + hashlib.sha256(_stub_bytes(name)).digest())
    h.update(hashlib.sha256(MODULE_TEXT.encode()).digest())
    h.update(b"\0".join(n.encode() for n in sorted(LIB_NAMES.values())) + b"\0")
    for part in (*_flags(compiler), *(_MSVC_LIBS if compiler.kind == "msvc" else _CC_LIBS), compiler.kind, compiler.version):
        h.update(part.encode() + b"\0")
    return h.hexdigest()[:12]


def _plan(tag: str) -> tuple[Path, vs.Compiler, dict[str, bytes], Path]:
    """(host os name, compiler, sources, the cached library's path), or BuildError."""
    host = vs.host()
    if host is None:
        raise BuildError(f"unsupported host {sys.platform}")
    for name in STUB_FILES:
        if not (STUB_DIR / name).is_file():
            raise BuildError(f"stub header {STUB_DIR / name} is missing")
    compiler = vs.find_compiler()
    if compiler is None:
        raise BuildError("no C compiler found")
    sources = fetch_sources(tag)
    lib = vs.cache_root() / f"ctypes-test-{tag}-{cache_key(compiler, sources)}" / LIB_NAMES[host[0]]
    return Path(host[0]), compiler, sources, lib


def locate(tag: str | None = None) -> Path | None:
    """The cached library, or None (nothing is compiled)."""
    try:
        lib = _plan(tag or default_tag())[3]
    except (BuildError, OSError, subprocess.SubprocessError):
        return None
    return lib if lib.is_file() else None


def _command(compiler: vs.Compiler, src: Path, lib_name: str) -> list[str]:
    if compiler.kind == "msvc":
        return [str(compiler.exe), *_flags(compiler), "/I" + str(STUB_DIR), str(src / "_ctypes_test.c"),
                "/Fe:" + lib_name, "/link", *_MSVC_LIBS]
    return [str(compiler.exe), *_flags(compiler), "-I" + str(STUB_DIR), str(src / "_ctypes_test.c"), "-o", lib_name, *_CC_LIBS]


def build(tag: str | None = None) -> Path:
    """The cached library, compiled first when it is not there yet."""
    tag = tag or default_tag()
    try:
        _, compiler, sources, lib = _plan(tag)
    except (OSError, subprocess.SubprocessError) as exc:
        raise BuildError(f"{type(exc).__name__}: {exc}") from exc
    if lib.is_file():
        return lib
    final = lib.parent
    final.parent.mkdir(parents=True, exist_ok=True)
    work = final.parent / f".{final.name}.{os.getpid()}.tmp"
    shutil.rmtree(work, ignore_errors=True)
    (work / "src").mkdir(parents=True)
    (work / "obj").mkdir()
    try:
        for name, data in sources.items():
            (work / "src" / name).write_bytes(data)
        try:
            env = vs._msvc_env(compiler.vcvars) if compiler.kind == "msvc" else None
        except vs.VendorError as exc:
            raise BuildError(str(exc)) from exc
        cmd = _command(compiler, work / "src", lib.name)
        start = time.monotonic()
        try:
            r = subprocess.run(cmd, cwd=work / "obj", env=env, capture_output=True, text=True, errors="replace",
                               timeout=vs.COMPILE_TIMEOUT, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            raise BuildError(f"compile timed out after {vs.COMPILE_TIMEOUT} s") from None
        seconds = time.monotonic() - start
        built = work / "obj" / lib.name
        if r.returncode or not built.is_file():
            text = r.stdout + r.stderr
            sys.stderr.write(text if len(text) <= 8000 else text[:4000] + "\n...\n" + text[-4000:])
            raise BuildError(f"compile failed (exit {r.returncode})")
        out = work / "out"
        out.mkdir()
        os.replace(built, out / lib.name)
        (out / "_ctypes_test.py").write_text(MODULE_TEXT.format(path=str(lib)), encoding="utf-8", newline="\n")
        digests = "".join(f"sha256 {n} {hashlib.sha256(d).hexdigest()}\n" for n, d in sorted(sources.items()))
        (out / "BUILD.txt").write_text(
            f"tag {tag}\ncompiler {compiler.version}\nseconds {seconds:.1f}\n{digests}command {' '.join(cmd)}\n",
            encoding="utf-8", newline="\n")
        vs._publish(out, final)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if not lib.is_file():
        raise BuildError(f"{final} exists without {lib.name}")
    return lib


def corpus(tag: str | None = None) -> Path:
    """The ``Lib`` directory of the tag's test corpus (``Lib/test/test_ctypes`` and the files it imports), extracted into
    the cache once (``git archive``, in memory, no files written outside the cache)."""
    tag = tag or default_tag()
    checkout = source_checkout()
    if not (checkout / ".git").exists():
        raise BuildError(f"no CPython checkout at {checkout} (set {SOURCE_ENV})")
    key = hashlib.sha256(b"pyjvm-ctypes-corpus-1\0" + "\0".join(CORPUS_PATHS).encode()).hexdigest()[:12]
    final = vs.cache_root() / f"ctypes-test-corpus-{tag}-{key}"
    if (final / "Lib" / "test" / "test_ctypes" / "__init__.py").is_file():
        return final / "Lib"
    r = _git(checkout, "archive", "--format=tar", tag, *CORPUS_PATHS)
    if r.returncode:
        raise BuildError(f"git archive {tag} failed in {checkout}: " + r.stderr.decode("utf-8", "replace").strip())
    final.parent.mkdir(parents=True, exist_ok=True)
    work = final.parent / f".{final.name}.{os.getpid()}.tmp"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    try:
        with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tar:
            tar.extractall(work, filter="data")
        vs._publish(work, final)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return final / "Lib"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=("locate", "build", "corpus"))
    ap.add_argument("--tag", default=None, help="CPython tag (default: the running interpreter's vX.Y.Z)")
    ns = ap.parse_args(argv)
    try:
        if ns.command == "locate":
            lib = locate(ns.tag)
            print(lib if lib else "not built")
            return 0 if lib else 1
        print(build(ns.tag) if ns.command == "build" else corpus(ns.tag))
    except BuildError as exc:
        print(f"build_ctypes_test: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
