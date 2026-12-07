# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys

from .compiler import CompileError
from .driver import compile_file
from .classfile import DEFAULT_TARGET, JAVA_TARGETS
from .stackmap import FrameError


def _runtime_class_source() -> Path:
    return Path(__file__).resolve().parent.parent / "runtime" / "pyjvm315" / "runtime" / "PyRuntime.java"


def _runtime_sources() -> list[Path]:
    """Every runtime source file (PyRuntime plus the per-type files split out of it)."""
    return sorted(_runtime_class_source().parent.parent.rglob("*.java"))


def precompile_ctypes(output_dir: Path) -> None:
    """Compiles the copied ``_ctypes`` package files (plan N6 ctypes 1.10 C3) so that the first import compiles nothing.

    Each ``pyjvm315/runtime/ctypes/<stem>.py`` gets ``<stem>.py<major><minor>.cls`` beside it, in the ClassCache entry
    format (magic, format 1, SHA-256 of the source text, length, class bytes); ``CtypesSource`` hands it to
    ``ClassCache.bundle``. The class bytes are what the runtime's own compile of the same text and file name returns.
    A file that does not compile fails the build."""
    import hashlib
    import struct
    from .exec_compile import compile_for_exec
    package = output_dir / "pyjvm315" / "runtime" / "ctypes"
    for path in sorted(package.glob("*.py")):
        text = path.read_bytes().decode("utf-8")
        name = "_ctypes" if path.stem == "__init__" else "_ctypes." + path.stem
        try:
            data = compile_for_exec(text, "<" + name + ">", "exec")
        except Exception as exc:
            raise RuntimeError(f"cannot compile {path.name} of the _ctypes package ({name}): {type(exc).__name__}: {exc}") from exc
        entry = struct.pack(">ii", 0x50594A43, 1) + hashlib.sha256(text.encode("utf-8")).digest() + struct.pack(">i", len(data)) + data
        path.with_name(f"{path.name}{sys.version_info.major}{sys.version_info.minor}.cls").write_bytes(entry)


def build_runtime(output_dir: Path) -> None:
    source = _runtime_class_source()
    if not source.exists():
        raise RuntimeError(f"Runtime source not found: {source}")
    javac = shutil.which("javac")
    if not javac:
        raise RuntimeError("javac is required once to build the pyjvm315 runtime support class")
    subprocess.run([javac, "--release", "25", "-d", str(output_dir), *map(str, _runtime_sources())], check=True)
    # Non-Java runtime resources (CJK codec tables and module sources) sit beside the classes that load them.
    rt_root = _runtime_class_source().parent.parent.parent
    for res in rt_root.rglob("*"):
        if res.is_file() and res.suffix in (".bin", ".py"):
            dest = output_dir / res.relative_to(rt_root)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(res, dest)
    precompile_ctypes(Path(output_dir))
    # The vendored SQLite library (plan N6 1.2) goes to pyjvm315/runtime/native/<os>-<arch>/, compiled into a cache
    # outside the repository on first use; without a source or a compiler the runtime is still built, with a notice.
    vendor = sys.modules.get("vendor_sqlite")
    if vendor is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("vendor_sqlite", rt_root.parent / "tools" / "vendor_sqlite.py")
        vendor = importlib.util.module_from_spec(spec)
        sys.modules["vendor_sqlite"] = vendor
        spec.loader.exec_module(vendor)
    reason = vendor.install(Path(output_dir))
    if reason:
        print(vendor.NOTICE.format(reason=reason), file=sys.stderr)
    # The _ctypes helper (plan N6 ctypes 1.4): prebuilt copies when present, else built offline from rust/ with cargo
    # into a cache outside the repository; never built at import. Without it the runtime is built, with a notice.
    native = sys.modules.get("native_build")
    if native is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("native_build", rt_root.parent / "tools" / "native_build.py")
        native = importlib.util.module_from_spec(spec)
        sys.modules["native_build"] = native
        spec.loader.exec_module(native)
    reason = native.install("pyjvm-ffi", Path(output_dir))
    if reason:
        print(f'pyjvm: the _ctypes helper library was not installed ({reason}); "import ctypes" will raise ImportError',
              file=sys.stderr)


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
    ns = parser.parse_args(argv)

    out = Path(ns.output)
    out.mkdir(parents=True, exist_ok=True)
    try:
        class_file = compile_file(ns.source, out, ns.class_name, target=ns.target, trace=ns.trace)
        if not ns.no_runtime:
            build_runtime(out)
    except (CompileError, FrameError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"pyjvm315: error: {exc}", file=sys.stderr)
        return 2

    print(class_file)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
