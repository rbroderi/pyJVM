# SPDX-License-Identifier: GPL-3.0-or-later
"""N5 ticket 7: the exhaustive CJK codec sweep (tools/cjk_check.py) under pytest.

The default run only checks that runtime/pyjvm315/runtime/cjk/iso2022.bin parses and has the counts of N5 ticket 2.
The sweeps themselves (24 codecs: 16 stateless, hz, 7 ISO-2022) take about 3 to 4 minutes for the seven ISO-2022
codecs alone and 4 to 6 minutes for all 24 (per-codec times measured in N5 tickets 3, 4 and 7; the plan's 3-minute
bar for running the seven by default is not met), so they run only with
PYJVM_CJK_FULL=1 (they carry the marker `cjksweep`, so `-m cjksweep` selects them and `-m "not cjksweep"` drops them).

Each sweep runs `tools/cjk_check.py <codec>` with the interpreter that runs pytest (the running CPython is the oracle,
so run pytest under each lane's interpreter), in its own scratch directory (--work, a pytest tmp dir), under a
timeout; nothing is written inside the repository tree. Needs javac and java on PATH, else the sweeps are skipped.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
BIN = ROOT / "runtime" / "pyjvm315" / "runtime" / "cjk" / "iso2022.bin"

STATELESS = ["gb2312", "gbk", "gb18030", "big5hkscs", "big5", "cp950", "cp932", "euc_jis_2004", "euc_jisx0213", "euc_jp",
             "shift_jis", "shift_jis_2004", "shift_jisx0213", "cp949", "euc_kr", "johab"]
STATEFUL = ["hz"]
ISO2022 = ["iso2022_jp", "iso2022_jp_1", "iso2022_jp_2", "iso2022_jp_2004", "iso2022_jp_3", "iso2022_jp_ext", "iso2022_kr"]
CODECS = STATELESS + STATEFUL + ISO2022

# Ticket 2's counts: encode map sizes per codec (code points >= 0x80 with a single-character encoding).
ENCODE_MAP_SIZES = {"iso2022_jp": 6881, "iso2022_jp_1": 12947, "iso2022_jp_2": 18600, "iso2022_jp_2004": 11207,
                    "iso2022_jp_3": 11197, "iso2022_jp_ext": 13010, "iso2022_kr": 8226}
SWEEP_TIMEOUT = 1800        # seconds per codec (plan 2.3: sweeps under timeout 1800)


def test_iso2022_bin_parses():
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True      # importing tools/cjk_tables must not leave a __pycache__ in the tree
    sys.path.insert(0, str(TOOLS))
    try:
        import cjk_tables
        t = cjk_tables.parse_iso2022(BIN.read_bytes())
    finally:
        sys.path.remove(str(TOOLS))
        sys.dont_write_bytecode = old
    assert len(t["grids"]) == 10
    assert len(t["pairs"]) == 25
    assert sorted(t["codecs"]) == sorted(ISO2022)
    assert {n: len(c["enc"]) for n, c in t["codecs"].items()} == ENCODE_MAP_SIZES


@pytest.mark.cjksweep
@pytest.mark.parametrize("codec", CODECS)
def test_cjk_sweep(codec, tmp_path):
    if os.environ.get("PYJVM_CJK_FULL") != "1":
        pytest.skip("set PYJVM_CJK_FULL=1 to run the exhaustive CJK sweeps")
    if not (shutil.which("javac") and shutil.which("java")):
        pytest.skip("javac / java not on PATH")
    work = tmp_path / "work"
    work.mkdir()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    try:
        p = subprocess.run([sys.executable, "-B", str(TOOLS / "cjk_check.py"), "--work", str(work), codec],
                           capture_output=True, text=True, timeout=SWEEP_TIMEOUT, env=env, cwd=str(tmp_path))
    except subprocess.TimeoutExpired as e:
        # run() kills cjk_check.py only: a java child it started may keep running to its end, and the work dir
        # (under tmp_path, outside the repo) is left for pytest's tmp cleanup.
        pytest.fail(f"{codec}: sweep timed out after {SWEEP_TIMEOUT} s\n{e.stdout or ''}")
    assert p.returncode == 0 and f"{codec}: OK" in p.stdout, f"{codec} rc={p.returncode}\n{p.stdout}\n{p.stderr[-2000:]}"
