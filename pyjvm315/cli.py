# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

from .compiler import CompileError
from .driver import compile_file
from .ext.paths import module_names
from .classfile import DEFAULT_TARGET, JAVA_TARGETS
from .stackmap import FrameError


def _runtime_class_source() -> Path:
    return Path(__file__).resolve().parent.parent / "runtime" / "pyjvm315" / "runtime" / "PyRuntime.java"


def _runtime_sources() -> list[Path]:
    """Every runtime source file (PyRuntime plus the per-type files split out of it)."""
    return sorted(_runtime_class_source().parent.parent.rglob("*.java"))


# Every Python source pyJVM ships is compiled at build time; nothing shipped compiles at first run (owner rule 2026-12-07,
# N6 ctypes tickets 10b and 10c). An entry is in the ClassCache format (magic, format 1, SHA-256 of the source text,
# length, class bytes); the runtime hands it to ClassCache.bundle, which serves it for exactly that text and file name.
# The class bytes are what the runtime's own compile of the same text and file name returns.
LANE_TAG = f"{sys.version_info.major}{sys.version_info.minor}"

# Module sources copied into the build, by their directory under pyjvm315/runtime/: the file name their loader compiles
# them under. A .py anywhere else fails the build, so a new shipped source cannot slip through uncompiled.
RUNTIME_SOURCES = {
    "ctypes": lambda stem: "<_ctypes>" if stem == "__init__" else f"<_ctypes.{stem}>",   # CtypesSource.module
    "cjk": lambda stem: f"<{stem}>",                                                     # CjkSource.module
}

# Python sources held by runtime classes as string constants: (class, field, entry stem, file name). The text is read from
# the class file javac wrote, so it is exactly what the runtime compiles. Entries: pyjvm315/runtime/embedded/<stem>.py<lane>.cls.
EMBEDDED_SOURCES = (
    ("TypingSource", "TEXT", "_typing", "<_typing>"),                          # ImportSupport.typingModule
    ("JarImport", "HELPER", "pyjvm.jarimport", "<frozen pyjvm.jarimport>"),    # JarImport.loadHelper
)


def _entry(text: str, filename: str, what: str) -> bytes:
    from .exec_compile import compile_for_exec
    from .stdlib_bundle import entry_bytes
    try:
        return entry_bytes(text, compile_for_exec(text, filename, "exec"))
    except Exception as exc:
        raise RuntimeError(f"cannot compile {what} ({filename}): {type(exc).__name__}: {exc}") from exc


def _shipped_sources(output_dir: Path) -> list[Path]:
    """Every ``.py`` the build copied: anything below ``<out>/pyjvm315`` (build_runtime copies every ``.py`` of runtime/)."""
    return sorted((Path(output_dir) / "pyjvm315").rglob("*.py"))


def precompile_runtime_sources(output_dir: Path) -> None:
    """Each copied ``pyjvm315/runtime/<dir>/<stem>.py`` gets ``<stem>.py<major><minor>.cls`` beside it (plan N6 ctypes
    1.10 C3 for ``ctypes/``, ticket 10c for the rest). A file that does not compile, or a shipped ``.py`` anywhere else
    (no loader knows the file name it is compiled under), fails the build."""
    runtime = Path(output_dir) / "pyjvm315" / "runtime"
    for path in _shipped_sources(output_dir):
        inside = path.is_relative_to(runtime)
        rel = path.relative_to(runtime if inside else Path(output_dir))
        namer = RUNTIME_SOURCES.get(rel.parts[0]) if inside and len(rel.parts) == 2 else None
        if namer is None:
            raise RuntimeError(f"runtime source {rel.as_posix()} has no known loader: add its directory to cli.RUNTIME_SOURCES "
                               "(and bundle its entry where it is loaded) so that it is compiled at build time")
        text = path.read_bytes().decode("utf-8")
        entry = _entry(text, namer(path.stem), f"runtime source {rel.as_posix()}")
        path.with_name(f"{path.name}{LANE_TAG}.cls").write_bytes(entry)


def class_string_constant(class_file: Path, field: str) -> str:
    """The value of the ``static final String`` constant ``field`` (its ConstantValue attribute) in a class file."""
    data = class_file.read_bytes()

    def u2(at: int) -> int:
        return int.from_bytes(data[at:at + 2], "big")

    if data[:4] != b"\xca\xfe\xba\xbe":
        raise RuntimeError(f"{class_file} is not a class file")
    count, pos, i = u2(8), 10, 1
    utf8: dict[int, bytes] = {}
    strings: dict[int, int] = {}
    sizes = {3: 4, 4: 4, 5: 8, 6: 8, 7: 2, 8: 2, 9: 4, 10: 4, 11: 4, 12: 4, 15: 3, 16: 2, 17: 4, 18: 4, 19: 2, 20: 2}
    while i < count:
        tag = data[pos]
        pos += 1
        if tag == 1:
            length = u2(pos)
            utf8[i] = data[pos + 2:pos + 2 + length]
            pos += 2 + length
        else:
            if tag == 8:
                strings[i] = u2(pos)
            pos += sizes[tag]
            if tag in (5, 6):
                i += 1
        i += 1
    pos += 6                       # access flags, this class, super class
    pos += 2 + 2 * u2(pos)         # interfaces
    fields = u2(pos)
    pos += 2
    for _ in range(fields):        # access flags, name, descriptor, attribute count, attributes
        name, attrs = utf8[u2(pos + 2)], u2(pos + 6)
        pos += 8
        for _ in range(attrs):
            attr, length = utf8[u2(pos)], int.from_bytes(data[pos + 2:pos + 6], "big")
            if name == field.encode() and attr == b"ConstantValue":
                raw = utf8[strings[u2(pos + 6)]]
                # modified UTF-8: NUL as C0 80, supplementary characters as two encoded surrogates
                text = raw.replace(b"\xc0\x80", b"\x00").decode("utf-8", "surrogatepass")
                return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le")
            pos += 6 + length
    raise RuntimeError(f"{class_file} has no string constant {field}")


def precompile_embedded(output_dir: Path) -> None:
    runtime = Path(output_dir) / "pyjvm315" / "runtime"
    for cls, field, stem, filename in EMBEDDED_SOURCES:
        text = class_string_constant(runtime / f"{cls}.class", field)
        entry = _entry(text, filename, f"{cls}.{field}")
        dest = runtime / "embedded" / f"{stem}.py{LANE_TAG}.cls"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(entry)


def check_precompiled(output_dir: Path) -> None:
    """Fails when a shipped source has no precompiled entry: a copied ``.py`` without its ``.cls``, an embedded source,
    or the standard library archive (whose frozen modules ``stdlib_bundle.build`` already requires)."""
    from .stdlib_bundle import jar_name
    runtime = Path(output_dir) / "pyjvm315" / "runtime"
    missing = [p.relative_to(Path(output_dir)).as_posix() for p in _shipped_sources(output_dir)
               if not p.with_name(f"{p.name}{LANE_TAG}.cls").is_file()]
    missing += [f"embedded/{stem}.py{LANE_TAG}.cls" for _, _, stem, _ in EMBEDDED_SOURCES
                if not (runtime / "embedded" / f"{stem}.py{LANE_TAG}.cls").is_file()]
    if not (runtime / "stdlib" / jar_name()).is_file():
        missing.append("stdlib/" + jar_name())
    if missing:
        raise RuntimeError("shipped Python sources without a precompiled class: " + ", ".join(missing))


def _tool(name: str, rt_root: Path):
    """tools/<name>.py, loaded once."""
    mod = sys.modules.get(name)
    if mod is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location(name, rt_root.parent / "tools" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


def build_stdlib(output_dir: Path, rt_root: Path) -> None:
    """The precompiled standard library (ticket 10c) and the build key the runtime checks it against."""
    from . import stdlib_bundle
    from .selfhost import build_key
    key = build_key()
    runtime = Path(output_dir) / "pyjvm315" / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    (runtime / "build.key").write_text(key + "\n", encoding="ascii")
    # PYJVM_STDLIB_CACHE names the build cache of compiled entries (the test suite and the gate scripts point it at the
    # repository's git-ignored .pyjvm-cache/stdlib); by default it is the native build cache root.
    cache = os.environ.get(stdlib_bundle.CACHE_ENV) or _tool("vendor_sqlite", rt_root).cache_root()
    _, failed, _ = stdlib_bundle.build(runtime / "stdlib" / stdlib_bundle.jar_name(), key, Path(cache))
    for rel, reason in sorted(failed.items()):
        print(f"pyjvm: standard library module not precompiled (it compiles at run time like any source): {rel}: {reason}",
              file=sys.stderr)


def copy_runtime_resources(rt_root: Path, output_dir: Path) -> None:
    """Non-Java runtime resources (CJK codec tables and module sources) go beside the classes that load them. Every
    shipped ``.py`` must be below ``pyjvm315/``, where the precompile step and check_precompiled look; one elsewhere in
    runtime/ fails the build before anything is copied."""
    resources = sorted(res for res in rt_root.rglob("*") if res.is_file() and res.suffix in (".bin", ".py"))
    stray = [res.relative_to(rt_root).as_posix() for res in resources
             if res.suffix == ".py" and res.relative_to(rt_root).parts[0] != "pyjvm315"]
    if stray:
        raise RuntimeError("runtime sources outside runtime/pyjvm315 have no loader and would ship uncompiled: " + ", ".join(stray))
    for res in resources:
        dest = output_dir / res.relative_to(rt_root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(res, dest)


def build_runtime(output_dir: Path, timeout: float | None = None) -> None:
    """``timeout``: seconds allowed for the javac run (``subprocess.TimeoutExpired`` after that); None waits for it."""
    source = _runtime_class_source()
    if not source.exists():
        raise RuntimeError(f"Runtime source not found: {source}")
    javac = shutil.which("javac")
    if not javac:
        raise RuntimeError("javac is required once to build the pyjvm315 runtime support class")
    subprocess.run([javac, "--release", "25", "-d", str(output_dir), *map(str, _runtime_sources())], check=True,
                   timeout=timeout)
    rt_root = _runtime_class_source().parent.parent.parent
    copy_runtime_resources(rt_root, Path(output_dir))
    precompile_runtime_sources(Path(output_dir))
    precompile_embedded(Path(output_dir))
    # The vendored SQLite library (plan N6 1.2) goes to pyjvm315/runtime/native/<os>-<arch>/, compiled into a cache
    # outside the repository on first use; without a source or a compiler the runtime is still built, with a notice.
    vendor = _tool("vendor_sqlite", rt_root)
    reason = vendor.install(Path(output_dir))
    if reason:
        print(vendor.NOTICE.format(reason=reason), file=sys.stderr)
    # The _ctypes helper (plan N6 ctypes 1.4): prebuilt copies when present, else built offline from rust/ with cargo
    # into a cache outside the repository; never built at import. Without it the runtime is built, with a notice.
    native = _tool("native_build", rt_root)
    reason = native.install("pyjvm-ffi", Path(output_dir))
    if reason:
        print(f'pyjvm: the _ctypes helper library was not installed ({reason}); "import ctypes" will raise ImportError',
              file=sys.stderr)
    # After the libraries: the build key covers their state.
    build_stdlib(Path(output_dir), rt_root)
    check_precompiled(Path(output_dir))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pyjvm315", description="Python (3.13+) AST -> JVM classfile transpiler")
    parser.add_argument("source", help="Python source file")
    parser.add_argument("-o", "--output", default="build/jvm", help="Output directory")
    parser.add_argument("-c", "--class-name", help="Generated JVM class name, e.g. demo.Main")
    parser.add_argument("--no-runtime", action="store_true", help="Do not build runtime support class")
    parser.add_argument("--target", type=int, choices=JAVA_TARGETS, default=DEFAULT_TARGET,
                        help="Java classfile target (25 only; runtime requires Java 25+)")
    parser.add_argument("--trace", action="store_true",
                        help="Instrumented mode: line/handler events for sys.settrace, setprofile and sys.monitoring "
                             "(also PYJVM_TRACE=1; modules mentioning settrace/setprofile/monitoring are instrumented automatically)")
    parser.add_argument("--ext-path", action="append", default=[], metavar="PATHS",
                        help=f"Jars or directories of extension modules (META-INF/pyjvm/extensions/<module>.json), separated "
                             f"by {os.pathsep!r}; may be repeated. Imports of those modules compile to the runtime's native import")
    ns = parser.parse_args(argv)

    try:
        ext_modules = module_names([p for value in ns.ext_path for p in value.split(os.pathsep) if p])
    except ValueError as exc:
        print(f"pyjvm315: error: --ext-path: {exc}", file=sys.stderr)
        return 2
    out = Path(ns.output)
    out.mkdir(parents=True, exist_ok=True)
    try:
        class_file = compile_file(ns.source, out, ns.class_name, target=ns.target, trace=ns.trace, ext_modules=ext_modules)
        if not ns.no_runtime:
            build_runtime(out)
    except (CompileError, FrameError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"pyjvm315: error: {exc}", file=sys.stderr)
        return 2

    print(class_file)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
