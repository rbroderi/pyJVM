# SPDX-License-Identifier: GPL-3.0-or-later
"""N3 ticket 14: tools/run_cpython_test.py with reg14.py as the in-process runner (network resource off).

usage: T14_TREE=<tree> T14_TOOLS=<tree>/tools python run14.py [run_cpython_test.py arguments] test_module
"""
import os
import sys
from pathlib import Path

tree = Path(os.environ["T14_TREE"])
sys.path.insert(0, str(tree / "tools"))
sys.path.insert(0, str(tree))
import run_cpython_test as r  # noqa: E402

os.environ.setdefault("T14_DESELECT_FILE", str(Path(__file__).resolve().with_name("deselect14.txt")))
r.RUNNER =Path(__file__).resolve().with_name("reg14.py")
sys.exit(r.main(sys.argv[1:]))
