# SPDX-License-Identifier: GPL-3.0-or-later
"""N6 ctypes ticket 19: the files of CPython's own ``test_ctypes`` that pass completely on pyJVM (3.15 lane), as a
regression list.

Each pinned file runs in its own JVM through ``tools/run_cpython_test.py --jvm-only`` with ``work/c1/regrtest_guard.py`` as
the in-process runner (the ``network`` resource stays off), the corpus of tag ``v<running version>`` extracted by
``tools/build_ctypes_test.py corpus``, and the directory of the ``_ctypes_test.py`` that ``tools/build_ctypes_test.py build``
makes on the path (CPython's ``_ctypes_test.c`` compiled unmodified against stub headers, in the native build cache). A
file passes when none of its tests fails or errors, no test is hidden by a skip beyond the pinned count, and the number of
tests that ran is the pinned one. Every run has a timeout.

The tests skip, with a reason, when the corpus or the C compiler is missing (the corpus is read from a CPython checkout:
``PYJVM_CPYTHON_SRC``, else ``E:/cpython`` or ``~/cpython``) and on lanes other than 3.15 (the corpus imports only there).
``PYJVM_REQUIRE_CTYPES_TEST=1`` (the full gate sets it) turns those skips into failures.

pyJVM's Windows build has no ``sys.getwindowsversion``, which ``test.support.os_helper`` calls when it is imported; the
runner this test writes defines it (``platform == 2``, the only field read) in front of the guard, guarded by ``hasattr``,
until the runtime has it (``work/n6/ctypes/cpython_tests.md``, W1).
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = sys.platform == "win32"
OS = "win" if WINDOWS else "linux"
REQUIRE = os.environ.get("PYJVM_REQUIRE_CTYPES_TEST") == "1"
JVM_TIMEOUT = 1800        # run_cpython_test's own --timeout, per file

# file -> {os: (ok, skipped)}: the numbers of one complete run; a file's tests all ran and none failed.
PINNED: dict[str, dict[str, tuple[int, int]]] = {
    "test_anon": {"win": (4, 1), "linux": (4, 1)},
    "test_array_in_pointer": {"win": (2, 0), "linux": (2, 0)},
    "test_buffers": {"linux": (5, 0)},           # Windows: test_create_unicode_buffer_non_bmp errors (cpython_tests.md)
    "test_cast": {"win": (7, 0), "linux": (7, 0)},
    "test_errno": {"linux": (1, 1)},             # Windows: test_open fails (CPython skips it)
    "test_find": {"linux": (6, 8)},              # Windows: test_shell_injection errors
    "test_incomplete": {"win": (3, 0), "linux": (3, 0)},
    "test_init": {"win": (1, 0), "linux": (1, 0)},
    "test_keeprefs": {"win": (8, 0), "linux": (8, 0)},
    "test_macholib": {"win": (1, 3), "linux": (1, 3)},
    "test_numbers": {"win": (17, 2), "linux": (17, 2)},    # Q1 T1: byref() gives the one CArgObject class
    "test_parameters": {"win": (13, 2), "linux": (13, 2)},  # Q1 T1: cparam results; POINTER(T).from_param(None) is None
    "test_prototypes": {"win": (13, 0), "linux": (13, 0)},  # Q1 T1: c_char_p / c_void_p from_param of byref, arrays
    "test_repr": {"win": (2, 0), "linux": (2, 0)},
    "test_sizes": {"win": (7, 0), "linux": (7, 0)},
    "test_slicing": {"win": (6, 0), "linux": (6, 0)},      # group (ii): needs _ctypes_test (HAVE_WCHAR_H build)
    "test_unicode": {"win": (7, 0), "linux": (7, 0)},      # group (ii): my_wcslen
    "test_as_parameter": {"win": (40, 0), "linux": (40, 0)},   # group (ii); ticket 21: test_recursive_as_param (4) no longer loops

    "test_unaligned_structures": {"win": (2, 0), "linux": (2, 0)},
    "test_varsize_struct": {"win": (3, 0), "linux": (3, 0)},
    "test_win32_com_foreign_func": {"win": (7, 0)},
    "test_wintypes": {"win": (2, 0), "linux": (2, 0)},
}

SHIM = (
    "import sys\n"
    "if sys.platform == 'win32' and not hasattr(sys, 'getwindowsversion'):\n"
    "    import types\n"
    "    sys.getwindowsversion = lambda: types.SimpleNamespace(platform=2)\n"
)


def _load(name: str, path: Path):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


def _unavailable(reason: str):
    if REQUIRE:
        pytest.fail(reason + " (PYJVM_REQUIRE_CTYPES_TEST=1)")
    pytest.skip(reason)


def _lane_python() -> Path | None:
    """The 3.15 lane's interpreter, whatever interpreter pytest itself runs under (the full gates use the 3.13 venv): the
    ``.venv315`` of this checkout, else of the main checkout (``PYJVM_MAIN``, else the parent of git's common dir)."""
    sub = Path("Scripts", "python.exe") if WINDOWS else Path("bin", "python")
    roots = [ROOT]
    if os.environ.get("PYJVM_MAIN"):
        roots.append(Path(os.environ["PYJVM_MAIN"]))
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        if r.returncode == 0 and r.stdout.strip():
            roots.append(Path(r.stdout.strip()).parent)
    except (OSError, subprocess.SubprocessError):
        pass
    for root in roots:
        cand = root / ".venv315" / sub
        if cand.is_file():
            return cand
    return None


@pytest.fixture(scope="module")
def setup(tmp_path_factory):
    lane = _lane_python()
    if lane is None:
        _unavailable("no .venv315 (the 3.15 lane) found: CPython's test_ctypes imports only on 3.15")
    try:
        tag = subprocess.run([str(lane), "-c", "import sys; print('v%d.%d.%d' % sys.version_info[:3])"], capture_output=True,
                             text=True, timeout=120, stdin=subprocess.DEVNULL).stdout.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        _unavailable(f"the 3.15 lane interpreter {lane} does not run: {exc}")
    if not tag.startswith("v3.15."):
        _unavailable(f"{lane} is not a 3.15 interpreter ({tag!r})")
    build = _load("build_ctypes_test", ROOT / "tools" / "build_ctypes_test.py")
    try:
        lib = build.build(tag)
        lib_dir = lib.parent
        lib_dir_text = str(lib_dir)
        corpus = build.corpus(tag)
    except build.BuildError as exc:
        _unavailable(f"_ctypes_test or the test_ctypes corpus cannot be made here: {exc}")
    runner_dir = tmp_path_factory.mktemp("t19-runner")
    guard = (ROOT / "work" / "c1" / "regrtest_guard.py").read_text(encoding="utf-8")
    runner = runner_dir / "regrtest_guard.py"
    runner.write_text(SHIM + guard, encoding="utf-8", newline="\n")
    driver = runner_dir / "driver.py"
    driver.write_text(DRIVER, encoding="utf-8", newline="\n")
    return {"lane": str(lane), "corpus": corpus, "ctest": lib_dir_text, "runner": runner, "driver": driver, "work": runner_dir}


# Runs in a child interpreter (the lane's own python): run_cpython_test with the guard runner and the extra path.
DRIVER = '''\
import os, sys
from pathlib import Path
root, runner, ctest, errfile = sys.argv[1:5]
sys.path.insert(0, os.path.join(root, "tools"))
sys.path.insert(0, root)
import run_cpython_test as r
r.RUNNER = Path(runner)
orig = r.run_jvm
def run_jvm(python, env, args, timeout):
    env = dict(env, C1_TOOLS=os.path.join(root, "tools"), JAVA_TOOL_OPTIONS="-XX:ErrorFile=" + errfile,
               PYTHONPATH=env["PYTHONPATH"] + os.pathsep + ctest)
    return orig(python, env, args, timeout)
r.run_jvm = run_jvm
sys.exit(r.main(sys.argv[5:]))
'''


def _results(text: str) -> dict[str, str]:
    results = {}
    for line in text.splitlines():
        if line.startswith("RESULT "):
            _, test_id, status = line.split(" ", 2)
            results[test_id] = status
    return results


@pytest.mark.parametrize("name", sorted(PINNED))
def test_cpython_test_ctypes_file(name, setup):
    expected = PINNED[name].get(OS)
    if expected is None:
        pytest.skip(f"{name} is not pinned on this OS")
    work = setup["work"]
    errfile = str(work / "hs_err_%p.log")
    save = work / name
    cmd = [setup["lane"], str(setup["driver"]), str(ROOT), str(setup["runner"]), setup["ctest"], errfile,
           "--jvm-only", "--python", setup["lane"], "--corpus", str(setup["corpus"]), "--timeout", str(JVM_TIMEOUT),
           "--save", str(save), f"test.test_ctypes.{name}"]
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONDONTWRITEBYTECODE", "PYJVM_SQLITE3", "PYJVM_NATIVE_TRACE")}
    env["PYJVM_REQUIRE_RUST"] = "1"
    env["PYJVM_SQLITE3_REQUIRE"] = "vendored"
    env["PYJVM_CPYTHON_LIB"] = str(setup["corpus"])      # the guard's `test` package
    env["PYTHONPATH"] = str(ROOT)
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, errors="replace", timeout=JVM_TIMEOUT + 900,
                          stdin=subprocess.DEVNULL, cwd=str(work))
    out = Path(str(save) + ".jvm.out")
    err = Path(str(save) + ".jvm.err")
    assert out.exists(), proc.stdout[-3000:] + proc.stderr[-3000:]
    results = _results(out.read_text(encoding="utf-8", errors="replace"))
    bad = {t: s for t, s in results.items() if s not in ("ok", "skipped")}
    assert not bad, "\n".join(f"{t}: {s}" for t, s in sorted(bad.items())[:20]) + "\n" + (
        err.read_text(encoding="utf-8", errors="replace")[-3000:] if err.exists() else "")
    ok = sum(1 for s in results.values() if s == "ok")
    skipped = sum(1 for s in results.values() if s == "skipped")
    assert (ok, skipped) == expected, f"{name}: ok/skipped {(ok, skipped)}, pinned {expected}"
    assert not list(work.glob("hs_err*")), "the JVM left a crash log"
