# SPDX-License-Identifier: GPL-3.0-or-later
"""Q2 G2-7: pyJVM's ``unicodedata`` gives the lane CPython's answer for every code point.

Per lane, one compiled program walks all 0x110000 code points and hashes (SHA-256, ``_sha2``) the ``ascii()`` of every
property in the current and the 3.2.0 view (category, bidirectional, combining, mirrored, east_asian_width,
decomposition, decimal, digit, numeric, name, the lookup of the name), the four normal forms and ``is_normalized``
answers in both views, and on 3.15 block, grapheme_cluster_break, indic_conjunct_break, extended_pictographic,
isxidstart and isxidcontinue. The lane's CPython runs the same program; the digests must match. The program imports
only ``sys``, ``unicodedata`` and ``_sha2`` (native modules), so lanes 313 and 314 compile nothing at run time.

The committed tables must also be what ``tools/unicodedata_gen.py`` makes from that CPython (``--check`` compares the
decompressed sections: zlib builds may compress differently). That check needs the NameAliases.txt and
NamedSequences.txt of the lane's Unicode version (a dev-time download, PYJVM_UCD or <PYJVM_WORK>/ucd/<version>); it is
skipped when they are absent."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import build_selfhosted

ROOT = Path(__file__).resolve().parent.parent
GEN = ROOT / "tools" / "unicodedata_gen.py"
UCD_DIR = ROOT / "runtime" / "pyjvm315" / "runtime" / "ucd"
VERSIONS = {(3, 13): "15.1.0", (3, 14): "16.0.0", (3, 15): "17.0.0"}

PROGRAM = r'''
import sys
import unicodedata as U
import _sha2

O = U.ucd_3_2_0
FORMS = ("NFC", "NFD", "NFKC", "NFKD")
EXTRA = hasattr(U, "iter_graphemes")


def props(db, c):
    n = db.name(c, None)
    try:
        back = n is not None and db.lookup(n) == c
    except KeyError:
        back = "KeyError"
    return (db.category(c), db.bidirectional(c), db.combining(c), db.mirrored(c), db.east_asian_width(c),
            db.decomposition(c), db.decimal(c, None), db.digit(c, None), db.numeric(c, None), n, back)


def forms(db, c):
    return tuple(db.normalize(f, c) for f in FORMS) + tuple(db.is_normalized(f, c) for f in FORMS)


def extra(c):
    return (U.block(c), U.grapheme_cluster_break(c), U.indic_conjunct_break(c), U.extended_pictographic(c),
            U.isxidstart(c), U.isxidcontinue(c))


hs = {k: _sha2.sha256() for k in ("props", "props32", "forms", "forms32", "extra")}
for start in range(0, 0x110000, 4096):
    parts = {k: [] for k in hs}
    for cp in range(start, start + 4096):
        c = chr(cp)
        parts["props"].append(ascii(props(U, c)))
        parts["props32"].append(ascii(props(O, c)))
        parts["forms"].append(ascii(forms(U, c)))
        parts["forms32"].append(ascii(forms(O, c)))
        if EXTRA:
            parts["extra"].append(ascii(extra(c)))
    for k, h in hs.items():
        h.update("\n".join(parts[k]).encode("ascii"))
print(U.unidata_version, O.unidata_version)
for k in sorted(hs):
    print(k, hs[k].hexdigest())
'''


def _lanes() -> list[str]:
    found: dict[tuple[int, int], str] = {}
    # the lane venvs first (the first interpreter found for a version is used), then this one, then PATH
    candidates: list[str | None] = []
    for base in (ROOT, Path(os.environ.get("PYJVM_MAIN", ROOT))):
        for ver in ("313", "314", "315"):
            for rel in ("Scripts/python.exe", "bin/python"):
                candidates.append(str(base / (".venv" + ver) / rel))
    candidates += [sys.executable, shutil.which("python3.13"), shutil.which("python3.14"), shutil.which("python3.15")]
    for exe in candidates:
        if not exe or not Path(exe).exists():
            continue
        try:
            found.setdefault(reference_version(exe), exe)
        except (subprocess.CalledProcessError, OSError):
            continue
    return [exe for version, exe in sorted(found.items()) if version >= (3, 13)]


@pytest.fixture(scope="module")
def jvm_kit():
    with tempfile.TemporaryDirectory(prefix="pyjvm-ucd-test-") as td:
        runtime = Path(td) / "runtime"
        build_runtime(runtime)
        yield runtime, build_selfhosted(Path(td) / "selfhosted")


def _run_jvm(classes: Path, selfhosted: Path, python_exe: str) -> list[str]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(python_exe)
    env["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(python_exe)
    cp = os.pathsep.join([str(classes), str(selfhosted)])
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-cp", cp, "UcdMain"]
    proc = subprocess.run(cmd, cwd=classes, env=env, capture_output=True, encoding="utf-8", errors="replace",
                          timeout=900)
    assert proc.returncode == 0, proc.stderr[-3000:]
    return proc.stdout.replace("\r\n", "\n").splitlines()


@pytest.mark.parametrize("python_exe", _lanes())
def test_every_code_point_matches_the_lane_cpython(python_exe, jvm_kit, tmp_path):
    runtime, selfhosted = jvm_kit
    src = tmp_path / "ucd_sweep.py"
    src.write_text(PROGRAM, encoding="utf-8")
    want = subprocess.run([python_exe, str(src)], capture_output=True, encoding="ascii", timeout=900, check=True)
    classes = tmp_path / "classes"
    compile_file(src, classes, "UcdMain")
    shutil.copytree(runtime / "pyjvm315", classes / "pyjvm315", dirs_exist_ok=True)
    got = _run_jvm(classes, selfhosted, python_exe)
    assert got == want.stdout.replace("\r\n", "\n").splitlines()
    assert got[0] == VERSIONS[reference_version(python_exe)] + " 3.2.0"


@pytest.mark.parametrize("python_exe", _lanes())
def test_committed_tables_are_the_generators_output(python_exe):
    version = VERSIONS[reference_version(python_exe)]
    table = UCD_DIR / ("ucd-%s.bin" % version)
    assert table.is_file(), table
    if os.environ.get("PYJVM_UCD"):
        ucd = Path(os.environ["PYJVM_UCD"]) / version
    else:
        work = os.environ.get("PYJVM_WORK") or ("E:/pyjvm-work" if os.name == "nt" else "/mnt/e/pyjvm-work")
        ucd = Path(work) / "ucd" / version
    if not (ucd / "NameAliases.txt").is_file() or not (ucd / "NamedSequences.txt").is_file():
        pytest.skip("the Unicode %s alias files are not on this machine (%s)" % (version, ucd))
    proc = subprocess.run([python_exe, str(GEN), "--ucd", str(ucd), "--check", str(table)], capture_output=True,
                          encoding="utf-8", errors="replace", timeout=900)
    assert proc.returncode == 0, proc.stderr[-3000:]


def test_only_the_three_lane_tables_are_bundled():
    assert sorted(p.name for p in UCD_DIR.iterdir()) == ["ucd-%s.bin" % v for v in sorted(VERSIONS.values())]
