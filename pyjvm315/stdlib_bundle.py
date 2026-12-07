# SPDX-License-Identifier: GPL-3.0-or-later
"""The precompiled standard library that every runtime build ships (N6 ctypes ticket 10c).

``build_runtime`` calls :func:`build` to write ``pyjvm315/runtime/stdlib/stdlib<major><minor>.jar``: every importable
module of the building interpreter's own ``Lib`` (the directories in :data:`EXCLUDED_DIRS` are not part of the library)
and importlib's two frozen modules, compiled by the host compiler with the same entry point the runtime uses for
``compile()``. At run time ``ClassCache.lookup`` asks ``StdlibBundle`` first, so a cold process compiles none of them.

Archive layout (the runtime reads it, ``StdlibBundle.java``):

* ``META-INF/pyjvm-stdlib.txt``: ``pyjvm-stdlib<TAB>1``, ``lang<TAB><major>.<minor>``, ``build<TAB><build key>`` (the
  runtime uses the archive only when this equals its own ``pyjvm315/runtime/build.key``), ``compiler<TAB><key>``, then one
  ``module<TAB><entry>`` line per entry and one ``# not compiled <path>: <reason>`` line per module the compiler rejects.
* ``lib/<path relative to Lib>.cls`` and ``frozen/<module>.cls``: the ``ClassCache`` entry format (magic, format 1,
  SHA-256 of the source text, length, class bytes), so an entry is used only for exactly the text it was made from.
  A library file is compiled under the file name ``PLACEHOLDER + <relative path>``; the runtime replaces that one
  constant with the importing file's path, which gives the bytes a compile of that file in the process gives.

Compiled entries are kept in a build cache under ``stdlib-<lane>-<compiler key>/``, one file per source digest, so a
rebuild only compiles what changed: the first build after a compiler change compiles the whole library (about 150 s of
CPU, spread over worker processes). The cache root is ``PYJVM_STDLIB_CACHE`` when set, else the native build cache root
(``PYJVM_NATIVE_CACHE``, default ``~/.cache/pyjvm-native``). The test suite (``tests/conftest.py``) and the gate scripts
set ``PYJVM_STDLIB_CACHE`` to the repository's git-ignored ``.pyjvm-cache/stdlib``, so they never write the home cache.
"""
from __future__ import annotations

import hashlib
import os
import struct
import subprocess
import sys
import sysconfig
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER = "\x01pyjvm-stdlib\x01/"      # must equal StdlibBundle.PLACEHOLDER
MANIFEST = "META-INF/pyjvm-stdlib.txt"
CACHE_ENV = "PYJVM_STDLIB_CACHE"           # root of the build cache of compiled entries (cli.build_stdlib)
FORMAT = 1
MAGIC = 0x50594A43                         # the ClassCache entry format
# Directories of Lib that are not part of the importable library (tools/stdlib_status.py tags the same ones "excluded").
EXCLUDED_DIRS = {
    "test": "CPython's own regression suite",
    "tests": "test suite of a package",
    "idle_test": "test suite of a package",
    "idlelib": "IDLE (needs tkinter)",
    "turtledemo": "turtle demo programs (need tkinter)",
    "__phello__": "frozen-module test package",
    "site-packages": "not part of the library",
    "__pycache__": "not source",
    "_bundled": "wheel files",
}
# importlib's bootstrap, run by ImportSupport.ensureBootstrap from Lib under these file names
FROZEN = (("importlib._bootstrap", "importlib/_bootstrap.py"), ("importlib._bootstrap_external", "importlib/_bootstrap_external.py"))


def lane() -> str:
    return "%d%d" % sys.version_info[:2]


def jar_name() -> str:
    return f"stdlib{lane()}.jar"


def library() -> Path:
    """The building interpreter's own standard library (a runtime build belongs to one lane, as selfhost.build_key says)."""
    lib = Path(sysconfig.get_path("stdlib"))
    if not (lib / "importlib" / "_bootstrap.py").is_file():
        raise RuntimeError(f"cannot build the precompiled standard library: {lib} has no importlib/_bootstrap.py")
    return lib


def sources(lib: Path) -> tuple[list[str], dict[str, str]]:
    """(the library's module files relative to ``lib``, {excluded directory: reason})."""
    found: list[str] = []
    excluded: dict[str, str] = {}
    for path in sorted(lib.rglob("*.py")):
        rel = path.relative_to(lib)
        bad = next((p for p in rel.parts[:-1] if p in EXCLUDED_DIRS), None)
        if bad is not None:
            excluded[bad] = EXCLUDED_DIRS[bad]
            continue
        parts = list(rel.with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        if parts and all(p.isidentifier() for p in parts):    # anything else cannot be imported
            found.append(rel.as_posix())
    return found, excluded


def compiler_key() -> str:
    """What the class bytes depend on besides the source text: the compiler's sources and the host interpreter."""
    h = hashlib.sha256(f"pyjvm-stdlib-{FORMAT} {sys.version}".encode())
    for path in sorted((ROOT / "pyjvm315").glob("*.py")):
        h.update(path.name.encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()[:16]


def entry_bytes(text: str, data: bytes) -> bytes:
    return struct.pack(">ii", MAGIC, FORMAT) + hashlib.sha256(text.encode("utf-8")).digest() + struct.pack(">i", len(data)) + data


def _compile(path: str, filename: str) -> tuple[bytes | None, str]:
    """(entry bytes or None, the reason it is None) for one source file."""
    from .compiler import CompileError
    from .exec_compile import compile_for_exec
    from .stackmap import FrameError
    try:
        # the bytes as importlib passes them to compile(): no newline translation
        text = Path(path).read_bytes().decode("utf-8")
        return entry_bytes(text, compile_for_exec(text, filename, "exec")), ""
    except (SyntaxError, CompileError, FrameError, RecursionError, UnicodeDecodeError, ValueError) as exc:
        return None, (f"{type(exc).__name__}: {exc}".splitlines() or [type(exc).__name__])[0][:300]


def worker(jobs_file: str) -> int:
    """A compile worker (a plain subprocess, not multiprocessing: that would re-run the caller's ``__main__``). Each line of
    ``jobs_file`` is ``source<TAB>file name<TAB>entry path<TAB>failure path``; each result is written atomically."""
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
    for line in Path(jobs_file).read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        source, filename, ok, fail = line.split("\t")
        data, reason = _compile(source, filename)
        if data is not None:
            _write_atomically(Path(ok), data)
        else:
            _write_atomically(Path(fail), reason.encode("utf-8"))
    return 0


WORKER_BOOT = "import sys;sys.path.insert(0,sys.argv[1]);from pyjvm315.stdlib_bundle import worker;raise SystemExit(worker(sys.argv[2]))"
COMPILE_TIMEOUT = 1800


def _write_atomically(dest: Path, data: bytes) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".pyjvm-", suffix=".tmp", dir=dest.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, dest)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


KEEP = 4


def _evict(current: Path) -> None:
    """Marks ``current`` as used and removes this lane's cache directories beyond the KEEP most recently used ones."""
    import shutil
    try:
        current.mkdir(parents=True, exist_ok=True)
        os.utime(current)
        dirs = sorted(current.parent.glob(f"stdlib-{lane()}-*"), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return
    for old in dirs[KEEP:]:
        if old != current:
            shutil.rmtree(old, ignore_errors=True)


def _compile_all(todo: list[str], cache: Path, jobs: int | None, say) -> None:
    """Compiles the job lines in worker subprocesses (round robin; the big modules are spread), bounded by COMPILE_TIMEOUT."""
    start = time.monotonic()
    workers = jobs or max(1, min(16, (os.cpu_count() or 2) // 2, len(todo)))
    say(f"pyjvm: compiling {len(todo)} standard library modules ({workers} processes) into {cache}")
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pyjvm-stdlib-jobs-") as td:
        procs = []
        for w in range(workers):
            jobs_file = Path(td) / f"jobs{w}.txt"
            jobs_file.write_text("\n".join(todo[w::workers]) + "\n", encoding="utf-8")
            with open(Path(td) / f"err{w}.txt", "wb") as err:
                procs.append(subprocess.Popen([sys.executable, "-I", "-c", WORKER_BOOT, str(ROOT), str(jobs_file)],
                                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err))
        errors = []
        try:
            for w, p in enumerate(procs):
                p.wait(timeout=max(1.0, COMPILE_TIMEOUT - (time.monotonic() - start)))
                if p.returncode != 0:
                    tail = (Path(td) / f"err{w}.txt").read_bytes().decode("utf-8", "replace").strip()[-500:]
                    errors.append(f"exit {p.returncode}: {tail}")
        except subprocess.TimeoutExpired:
            errors.append(f"timed out after {COMPILE_TIMEOUT} s")
        finally:
            for p in procs:
                if p.poll() is None:
                    p.kill()
                    p.wait(timeout=30)
    if errors:
        raise RuntimeError("compiling the standard library failed: " + "; ".join(errors))
    say(f"pyjvm: standard library compiled in {time.monotonic() - start:.1f} s")


def build(out: Path, build_key: str, cache_root: Path, *, lib: Path | None = None, jobs: int | None = None,
          log=None) -> tuple[int, dict[str, str], dict[str, str]]:
    """Write the archive ``out`` for this runtime build; returns (entries, {path: reason not compiled}, {dir: reason excluded}).

    A frozen module that does not compile fails the build (``RuntimeError``); a library module that does not compile is
    left out (it compiles at run time like any source the compiler rejects, and fails there the same way) and reported."""
    lib = lib or library()
    say = log or (lambda s: print(s, file=sys.stderr))
    files, excluded = sources(lib)
    ckey = compiler_key()
    cache = cache_root / f"stdlib-{lane()}-{ckey}"
    todo: list[str] = []
    plan: list[tuple[str, Path, Path]] = []        # (entry name, cached entry, cached failure note)
    wanted = [(f"frozen/{name}", rel, f"<frozen {name}>") for name, rel in FROZEN] + [(f"lib/{rel}", rel, PLACEHOLDER + rel) for rel in files]
    for entry, rel, filename in wanted:
        source = lib / rel
        digest = hashlib.sha256(source.read_bytes()).hexdigest()[:24]
        base = cache / (entry + "." + digest)
        ok, fail = base.with_name(base.name + ".cls"), base.with_name(base.name + ".fail")
        plan.append((entry, ok, fail))
        if not ok.is_file() and not fail.is_file():
            todo.append("\t".join((str(source), filename, str(ok), str(fail))))
    if todo:
        _compile_all(todo, cache, jobs, say)
    _evict(cache)
    failed: dict[str, str] = {}
    lines = [f"pyjvm-stdlib\t{FORMAT}", "lang\t%d.%d" % sys.version_info[:2], f"build\t{build_key}", f"compiler\t{ckey}"]
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".pyjvm-", suffix=".tmp", dir=out.parent)
    os.close(fd)
    count = 0
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
            for entry, ok, fail in plan:
                if ok.is_file():
                    zf.writestr(entry + ".cls", ok.read_bytes())
                    lines.append(f"module\t{entry}")
                    count += 1
                else:
                    failed[entry] = fail.read_text(encoding="utf-8")
            for entry, reason in failed.items():
                lines.append(f"# not compiled {entry}: {reason}")
            for d, reason in sorted(excluded.items()):
                lines.append(f"# excluded directory {d}: {reason}")
            zf.writestr(MANIFEST, "\n".join(lines) + "\n")
        os.replace(tmp, out)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    frozen_failed = sorted(e for e in failed if e.startswith("frozen/"))
    if frozen_failed:
        out.unlink(missing_ok=True)
        raise RuntimeError("cannot compile importlib's frozen modules: " + "; ".join(f"{e}: {failed[e]}" for e in frozen_failed))
    return count, {e[4:]: r for e, r in failed.items()}, excluded
