# N5 ticket 0: tools/run_cpython_test.py with work/c1/regrtest_guard.py as the in-process runner (C1 ticket 18's method).
# usage: PYJVM_TREE=<tree> python run_t0.py [run_cpython_test.py arguments] test_module
import os
import sys
from pathlib import Path

tree = Path(os.environ["PYJVM_TREE"])
sys.path.insert(0, str(tree / "tools"))
sys.path.insert(0, str(tree))
import run_cpython_test as r  # noqa: E402

r.RUNNER = tree / "work" / "c1" / "regrtest_guard.py"
orig = r.run_jvm


def run_jvm(python, env, args, timeout):
    e = dict(env, C1_TOOLS=str(tree / "tools"))
    return orig(python, e, args, timeout)


r.run_jvm = run_jvm
sys.exit(r.main(sys.argv[1:]))
