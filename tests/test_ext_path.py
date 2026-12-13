# SPDX-License-Identifier: GPL-3.0-or-later
"""R1-01 (Q2 E1): ``--ext-path`` gives the compiler the names of extension modules, and nothing else.

An import of a name on the extension path compiles to ``PyRuntime.importNative`` (as for a built-in module) instead of
the run-time ``ImportSupport.importName``; with no extension modules the compiler's output is byte for byte what it was.
Host-side only: no JVM runs here (``tests/test_extension_registry.py`` runs the programs).
"""
from __future__ import annotations

import os
import zipfile
from pathlib import Path

import pytest

from pyjvm315 import cli
from pyjvm315.compiler import CompileError, compile_source
from pyjvm315.driver import compile_file
from pyjvm315.ext.paths import module_names
from pyjvm315.methodsize import _read_pool

CONFORMANCE = Path(__file__).parent / "conformance"


def _utf8_constants(class_bytes: bytes) -> set[str]:
    assert class_bytes[:4] == b"\xca\xfe\xba\xbe"
    pool, _ = _read_pool(memoryview(class_bytes), 8)
    return {entry[1] for entry in pool if entry and entry[0] == "utf8"}


def _compile(tmp_path: Path, source: str, ext_modules: dict[str, str] | None) -> bytes:
    src = tmp_path / "main.py"
    src.write_text(source, encoding="utf-8")
    out = tmp_path / ("out-ext" if ext_modules else "out-plain")
    compile_file(src, out, "ConformanceMain", ext_modules=ext_modules)
    return (out / "ConformanceMain.class").read_bytes()


IMPORTS = {
    "import": "import fastmath\nprint(fastmath.gcd(12, 18))\n",
    "import_as": "import fastmath as fm\nprint(fm.gcd(12, 18))\n",
    "from_import": "from fastmath import gcd\nprint(gcd(12, 18))\n",
    "from_import_as": "from fastmath import gcd as g, lcm\nprint(g(12, 18), lcm(4, 6))\n",
}


@pytest.mark.parametrize("case", sorted(IMPORTS))
def test_extension_import_compiles_to_import_native(case, tmp_path):
    with_ext = _utf8_constants(_compile(tmp_path, IMPORTS[case], {"fastmath": str(tmp_path / "fastmath.jar")}))
    assert "importNative" in with_ext and "importName" not in with_ext, sorted(c for c in with_ext if c.startswith("import"))
    assert "fastmath" in with_ext
    plain = _utf8_constants(_compile(tmp_path, IMPORTS[case], None))
    assert "importName" in plain and "importNative" not in plain, sorted(c for c in plain if c.startswith("import"))


def _sources() -> list[Path]:
    picked = sorted(p for p in CONFORMANCE.glob("*.py"))[:40]
    picked += sorted(CONFORMANCE.glob("*/main.py"))[:10]
    assert len(picked) >= 20, "the conformance corpus is missing"
    return picked


def test_empty_ext_modules_is_byte_identical():
    """The default, an explicit empty set, and a set of names the program does not import all give the same bytes."""
    compiled = 0
    for path in _sources():
        text = path.read_text(encoding="utf-8")
        variants = (frozenset(), frozenset({"fastmath", "zz_unused"}))
        try:
            base = compile_source(text, "ConformanceMain", str(path))
        except (CompileError, SyntaxError) as exc:   # a case about a compile-time error: the same error either way
            for ext in variants:
                with pytest.raises(type(exc)) as again:
                    compile_source(text, "ConformanceMain", str(path), ext_modules=ext)
                assert str(again.value) == str(exc), path
            continue
        compiled += 1
        for ext in variants:
            assert compile_source(text, "ConformanceMain", str(path), ext_modules=ext) == base, path
    assert compiled >= 20


def test_compile_file_without_ext_modules_matches_compile_source(tmp_path):
    source = IMPORTS["from_import_as"]
    plain = _compile(tmp_path, source, None)
    (tmp_path / "out-plain" / "ConformanceMain.class").unlink()
    assert _compile(tmp_path, source, {}) == plain
    assert compile_source(source, "ConformanceMain", str(tmp_path / "main.py")) == plain


def _descriptor_tree(root: Path, names: list[str]) -> Path:
    folder = root / "META-INF" / "pyjvm" / "extensions"
    folder.mkdir(parents=True)
    for name in names:
        (folder / name).write_text("{}", encoding="utf-8")
    return root


def _jar(path: Path, entries: list[str]) -> Path:
    with zipfile.ZipFile(path, "w") as jar:
        for entry in entries:
            jar.writestr(entry, "{}")
    return path


def test_module_names_jar_and_directory(tmp_path):
    jar = _jar(tmp_path / "ext.jar", ["META-INF/pyjvm/extensions/fastmath.json", "META-INF/pyjvm/extensions/_other2.json",
                                      "META-INF/pyjvm/extensions/sub/nested.json", "META-INF/pyjvm/extensions/notes.txt",
                                      "META-INF/pyjvm/native/linux-x86_64/libfastmath.so", "fastmath.json"])
    assert module_names([str(jar)]) == {"fastmath": str(jar), "_other2": str(jar)}
    directory = _descriptor_tree(tmp_path / "layout", ["fastmath.json", "slowmath.json", "readme.txt"])
    (directory / "META-INF" / "pyjvm" / "extensions" / "sub").mkdir()
    assert module_names([str(directory)]) == {"fastmath": str(directory), "slowmath": str(directory)}
    # the first entry that has a name wins, as on the JVM class path
    assert module_names([str(directory), str(jar)]) == {"fastmath": str(directory), "slowmath": str(directory), "_other2": str(jar)}
    assert module_names([str(jar), str(directory)]) == {"fastmath": str(jar), "slowmath": str(directory), "_other2": str(jar)}
    empty = tmp_path / "empty"
    empty.mkdir()
    assert module_names([str(empty)]) == {}
    assert module_names([]) == {}


def test_module_names_errors(tmp_path):
    missing = tmp_path / "nowhere.jar"
    with pytest.raises(ValueError, match="nowhere.jar does not exist"):
        module_names([str(missing)])
    text = tmp_path / "plain.txt"
    text.write_text("not a jar", encoding="utf-8")
    with pytest.raises(ValueError, match="plain.txt is neither a directory nor a jar"):
        module_names([str(text)])
    for i, bad in enumerate(("1fast.json", "fast.math.json", "fast-math.json", ".json")):
        jar = _jar(tmp_path / f"bad{i}.jar", [f"META-INF/pyjvm/extensions/{bad}"])
        with pytest.raises(ValueError, match="does not name a valid extension module") as info:
            module_names([str(jar)])
        assert bad in str(info.value) and str(jar) in str(info.value)
        layout = _descriptor_tree(tmp_path / f"bad{i}-dir", [bad])
        with pytest.raises(ValueError, match="does not name a valid extension module") as info:
            module_names([str(layout)])
        assert bad in str(info.value)


def test_source_module_and_extension_module_is_a_compile_error(tmp_path):
    (tmp_path / "fastmath.py").write_text("def gcd(a, b):\n    return a\n", encoding="utf-8")
    src = tmp_path / "main.py"
    src.write_text(IMPORTS["import"], encoding="utf-8")
    archive = str(tmp_path / "fm.jar")
    with pytest.raises(CompileError) as info:
        compile_file(src, tmp_path / "out", "ConformanceMain", ext_modules={"fastmath": archive})
    assert str(info.value) == f"module 'fastmath' is both a source module ({tmp_path / 'fastmath.py'}) and an extension module ({archive})"
    # without the extension the local module is compiled as before
    compile_file(src, tmp_path / "out", "ConformanceMain")
    assert (tmp_path / "out" / "pyjvm315" / "imports" / "fastmath.class").exists()


def test_cli_ext_path(tmp_path, capsys):
    jar = _jar(tmp_path / "ext.jar", ["META-INF/pyjvm/extensions/fastmath.json"])
    layout = _descriptor_tree(tmp_path / "layout", ["slowmath.json"])
    src = tmp_path / "main.py"
    src.write_text("import fastmath\nfrom slowmath import f\nimport json\n", encoding="utf-8")
    out = tmp_path / "out"
    assert cli.main([str(src), "-o", str(out), "-c", "ConformanceMain", "--no-runtime",
                     "--ext-path", f"{jar}{os.pathsep}", "--ext-path", str(layout)]) == 0
    constants = _utf8_constants((out / "ConformanceMain.class").read_bytes())
    assert {"importNative", "fastmath", "slowmath"} <= constants
    assert "importName" in constants   # json is still imported at run time
    capsys.readouterr()
    assert cli.main([str(src), "-o", str(out), "--no-runtime", "--ext-path", str(tmp_path / "missing")]) == 2
    err = capsys.readouterr().err
    assert "--ext-path" in err and "missing does not exist" in err
