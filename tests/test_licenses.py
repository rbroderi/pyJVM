# SPDX-License-Identifier: GPL-3.0-or-later
"""Every source file declares its license; runtime files carry the linking exception."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pyjvm315.selfhost import CORE  # noqa: E402
RUNTIME_ID = "SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception"
COMPILER_ID = "SPDX-License-Identifier: GPL-3.0-or-later"


def _head(path: Path) -> str:
    return "".join(path.read_text(encoding="utf-8").splitlines(keepends=True)[:3])


VENDOR_JAVA = ROOT / "runtime" / "pyjvm315" / "vendor"


def test_runtime_java_files_carry_linking_exception():
    """Every runtime .java file but the vendored third-party ones (runtime/pyjvm315/vendor/, checked below)."""
    bad = [str(p) for p in (ROOT / "runtime").rglob("*.java")
           if VENDOR_JAVA not in p.parents and RUNTIME_ID not in _head(p)]
    assert not bad, bad


def test_vendored_java_sources_are_marked():
    """Each library under runtime/pyjvm315/vendor/ (plan q2g2 D5) has VERSION and PATCHES; VERSION lists every .java
    file (in any subdirectory); each file keeps its original license header and says it was changed; THIRD_PARTY_LICENSES names the release
    and the archive's SHA-256."""
    if not VENDOR_JAVA.is_dir():
        return
    text = (ROOT / "THIRD_PARTY_LICENSES").read_text(encoding="utf-8")
    for lib in sorted(d for d in VENDOR_JAVA.iterdir() if d.is_dir()):
        assert (lib / "PATCHES").is_file(), lib.name
        keys: dict[str, str] = {}
        files = []
        for line in (lib / "VERSION").read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition(":")
            if sep and not line[:1].isspace():
                if key == "file":
                    files.append(value.strip().rsplit("/", 1)[-1])
                else:
                    keys.setdefault(key, value.strip())
        java = sorted(lib.rglob("*.java"))   # subpackages keep their directories
        assert java and sorted(p.name for p in java) == sorted(files), lib.name
        notice = f"// Changed for pyJVM from {keys['library']} {keys['release']} by tools/vendor_java.py"
        bad = []
        for p in java:
            src = p.read_text(encoding="utf-8")
            at = src.find(notice)
            # the notice follows the original leading comment, which holds the header phrase when VERSION gives one
            if at < 0 or "header" in keys and keys["header"] not in src[:at]:
                bad.append(p.relative_to(lib).as_posix())
        assert not bad, (lib.name, bad)
        assert f"{keys['library']} {keys['release']}" in text and keys["archive-sha256"] in text, lib.name


def test_inprocess_compiler_modules_carry_linking_exception():
    bad = [m for m in CORE if RUNTIME_ID not in _head(ROOT / "pyjvm315" / f"{m}.py")]
    assert not bad, bad


def test_other_compiler_and_tool_files_are_plain_gpl():
    core = {ROOT / "pyjvm315" / f"{m}.py" for m in CORE}
    paths = (list((ROOT / "pyjvm315").rglob("*.py")) + list((ROOT / "tools").glob("*.py"))
             + list((ROOT / "tests").glob("*.py")))
    bad = [str(p) for p in paths if p not in core
           and (COMPILER_ID not in _head(p) or "AdditionRef" in _head(p))]
    assert not bad, bad


def _skipped(relative: Path) -> bool:
    """A path (relative to rust/) that is build output or a vendored third-party crate."""
    return "target" in relative.parts or relative.parts[0] == "vendor"


def test_rust_sources_declare_license():
    rust = ROOT / "rust"
    sources = [p for p in rust.rglob("*.rs") if not _skipped(p.relative_to(rust))]
    assert sources, "no Rust sources found"
    bad = [str(p) for p in sources if COMPILER_ID not in _head(p) and RUNTIME_ID not in _head(p)]
    assert not bad, bad
    for manifest in rust.rglob("Cargo.toml"):
        if _skipped(manifest.relative_to(rust)):
            continue
        text = manifest.read_text(encoding="utf-8")
        if "[package]" in text:
            assert "license = " in text or "license.workspace = true" in text, str(manifest)


def test_vendored_crates_carry_licenses():
    """Every crate directory under rust/vendor/ has a licence file or a `license` key in its Cargo.toml."""
    vendor = ROOT / "rust" / "vendor"
    if not vendor.is_dir():
        return
    bad = []
    for crate in sorted(d for d in vendor.iterdir() if d.is_dir()):
        names = [f.name.upper() for f in crate.iterdir() if f.is_file()]
        has_file = any(n.startswith(("LICENSE", "LICENCE", "COPYING")) for n in names)
        manifest = crate / "Cargo.toml"
        has_key = manifest.is_file() and any(
            line.strip().startswith(("license =", "license-file =", "license=", "license-file="))
            for line in manifest.read_text(encoding="utf-8").splitlines())
        if not (has_file or has_key):
            bad.append(crate.name)
    assert not bad, bad


def test_third_party_lists_vendored_crates():
    """THIRD_PARTY_LICENSES names every crate under rust/vendor/ with its version, and the libffi version that
    libffi-sys carries (from its configure.ac)."""
    vendor = ROOT / "rust" / "vendor"
    if not vendor.is_dir():
        return
    text = (ROOT / "THIRD_PARTY_LICENSES").read_text(encoding="utf-8")
    missing = []
    for crate in sorted(d for d in vendor.iterdir() if d.is_dir()):
        name, _, version = crate.name.rpartition("-")
        if f"{name} {version}" not in text:
            missing.append(f"{name} {version}")
        configure = crate / "libffi" / "configure.ac"
        if configure.is_file():
            match = re.search(r"AC_INIT\(\[libffi\],\s*\[([^\]]+)\]", configure.read_text(encoding="utf-8"))
            assert match, str(configure)
            if f"libffi {match.group(1)}" not in text:
                missing.append(f"libffi {match.group(1)}")
    assert not missing, missing


def test_vendored_ctypes_sources_are_marked():
    """Each file of the vendored PyPy _ctypes package starts with its SPDX line and an origin line (MIT, PyPy tag and
    path); the two in-house files carry the runtime id; PATCHES.md exists; THIRD_PARTY_LICENSES has PyPy's notice."""
    folder = ROOT / "runtime" / "pyjvm315" / "runtime" / "ctypes"
    in_house = {"_lane.py", "_compat.py", "_cfield.py", "_layout_pyjvm.py"}
    from_cpython = {"_layout313.py": "# From CPython v3.14.10, Lib/ctypes/_layout.py; modified for pyJVM"}
    files = sorted(folder.glob("*.py"))
    assert {p.name for p in files} >= {"__init__.py", "basics.py", "function.py", "_lane.py", "_compat.py"}
    bad = []
    for p in files:
        lines = p.read_text(encoding="utf-8").splitlines()[:2]
        if p.name in in_house:
            ok = RUNTIME_ID in lines[0]
        elif p.name in from_cpython:
            ok = lines[0] == "# SPDX-License-Identifier: PSF-2.0" and lines[1].startswith(from_cpython[p.name])
        else:
            ok = (lines[0] == "# SPDX-License-Identifier: MIT"
                  and lines[1].startswith("# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/" + p.name))
        if not ok:
            bad.append(p.name)
    assert not bad, bad
    assert (folder / "PATCHES.md").is_file()
    text = (ROOT / "THIRD_PARTY_LICENSES").read_text(encoding="utf-8")
    assert "5. PyPy lib_pypy/_ctypes (MIT)" in text and "The MIT License" in text and "Armin Rigo" in text


def test_license_files_present():
    for name in ("LICENSE", "LICENSE-EXCEPTION", "THIRD_PARTY_LICENSES", "CLA.md", "CONTRIBUTING.md", "runtime/LICENSE"):
        assert (ROOT / name).is_file(), name
