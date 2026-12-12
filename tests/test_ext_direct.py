# SPDX-License-Identifier: GPL-3.0-or-later
"""R2-03 (Q2 E4): the direct call path of the pyJVM extension ABI v0.1 (design D6) and the conversion table D7.

The fixture is ``rust/pyjvm-abifix`` (its direct-path functions), built with ``tools/native_build.py`` and laid out
under a temporary directory. What is checked:
* the five cases ``tests/ext/cases/*.py`` pass through the conformance runner, with ``--ext-path`` the fixture and
  ``--twin-path`` ``tests/ext/twins`` (the oracle, design D8); the runner keeps the two paths apart; the ordinary
  ``tests/conformance`` listing does not pick the cases up;
* ``tests/native/ExtAbiProbe.java``: a successful direct call makes no upcall (``ExtAbi.UPCALLS`` unchanged over 1,000
  calls of each function) and one ``fail`` makes exactly one; 8 threads x 20,000 mixed calls leave no frame open and no
  ``hs_err`` file; a 64 MiB ``bytes`` and a 1,000,000-item ``vec<f64>`` round-trip.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pyjvm315 import conformance
from pyjvm315.classfile import DEFAULT_TARGET
from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.ext import layout
from pyjvm315.ext.extract import extract
from pyjvm315.ext.paths import module_names
from pyjvm315.hostver import reference_stdlib, reference_version

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests" / "ext"))
import support  # noqa: E402

MODULE = "pyjvm_abifix"
CRATE = "pyjvm-abifix"
CASES = ROOT / "tests" / "ext" / "cases"
CASE_NAMES = ["ext_binding.py", "ext_convert_floats.py", "ext_convert_ints.py", "ext_convert_text.py", "ext_convert_vec_opt.py"]
PROBE_SOURCE = ROOT / "tests" / "native" / "ExtAbiProbe.java"
JAVA_FLAGS = ["--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8"]


def run_tree(cmd: list[str], *, env: dict[str, str], cwd: Path, timeout: int) -> subprocess.CompletedProcess[str]:
    """``subprocess.run`` whose timeout ends the whole process tree (the conformance runner starts java children)."""
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace", env=env,
                         cwd=cwd, **kw)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, timeout=60)
        else:
            os.killpg(p.pid, signal.SIGKILL)   # the child's own session: p.pid is its group id
        p.communicate(timeout=60)
        raise
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)


class Kit:
    def __init__(self, base: Path, runtime: Path, probe: Path, lib: Path):
        self.base, self.runtime, self.probe, self.lib = base, runtime, probe, lib
        self.lane = sys.executable
        self.stdlib = os.environ.get("PYJVM_STDLIB") or reference_stdlib(self.lane)
        self.tag = support.host_tag()
        self.table = extract(lib, MODULE)
        self.direct = [f["name"] for f in self.table["functions"] if f["path"] == "direct"]
        self.descriptor = layout.make_descriptor(MODULE, self.table, {self.tag: lib.name})
        self.tree = layout.write_layout(base / "tree", self.descriptor, {self.tag: lib})
        self.jar = layout.write_jar(base / "jars" / "pyjvm_abifix.jar", self.descriptor, {self.tag: lib})
        self.errors = base / "crash-files"
        self.errors.mkdir()
        self.count = 0

    def env(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        env = {**os.environ, "PYJVM_STDLIB": self.stdlib, "PYJVM_LANG_VERSION": "%d.%d" % reference_version(self.lane),
               "XDG_CACHE_HOME": str(self.base / "user-cache"), "PYJVM_NATIVE_CACHE": str(self.base / "native-cache"),
               "PYTHONIOENCODING": "utf-8"}
        for key in ("JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "PYJVM_EXT_PATH", "PYJVM_NATIVE_TRACE", "PYJVM_HOME", "PYJVM_PYTHON",
                    "PYJVM_ABIFIX_FAIL_INIT", "PYJVM_BUILD_CACHE", "PYJVM_CONFORMANCE_CACHE"):
            env.pop(key, None)
        env.update(extra or {})
        return env

    def run(self, source: str, *, mode: str = "py", timeout: int = 600) -> subprocess.CompletedProcess[str]:
        """Compile ``source`` (it may import ``abiprobe`` in mode ``direct``) and run it with the probe, the extension
        found through ``PYJVM_EXT_PATH``."""
        self.count += 1
        out = self.base / f"prog{self.count}"
        src = out.with_suffix(".py")
        src.write_text(source, encoding="utf-8")
        out.mkdir()
        ext = module_names([str(self.tree)])
        if mode == "direct":
            ext["abiprobe"] = "probe"
        compile_file(src, out, "ConformanceMain", target=DEFAULT_TARGET, ext_modules=ext)
        cp = os.pathsep.join(map(str, [out, self.probe, self.runtime]))
        flags = [*JAVA_FLAGS, "-XX:ErrorFile=" + str(self.errors / "hs_err_pid%p.log")]
        return subprocess.run(["java", *flags, "-cp", cp, "pyjvm315.runtime.ExtAbiProbe", mode], capture_output=True,
                              encoding="utf-8", errors="replace", cwd=self.base, env=self.env({"PYJVM_EXT_PATH": str(self.tree)}),
                              timeout=timeout)

    def no_crash_files(self) -> None:
        crashes = list(self.errors.glob("hs_err*")) + list(self.base.glob("hs_err*")) + list(CASES.glob("hs_err*"))
        assert not crashes, crashes


@pytest.fixture(scope="module")
def kit(tmp_path_factory):
    support.need_cargo()
    for tool in ("java", "javac"):
        if shutil.which(tool) is None:
            pytest.skip(tool + " is not on PATH")
    lib = support.build(CRATE, tmp_path_factory.mktemp("abifix-build"))
    with tempfile.TemporaryDirectory(prefix="pyjvm-extdirect-test-") as td:
        base = Path(td)
        runtime = base / "runtime"
        build_runtime(runtime)
        probe = base / "probe"
        subprocess.run(["javac", "--release", "25", "-nowarn", "-cp", str(runtime), "-d", str(probe), str(PROBE_SOURCE)],
                       check=True, timeout=600)
        k = Kit(base, runtime, probe, lib)
        yield k
        k.no_crash_files()


def ok(proc: subprocess.CompletedProcess[str]) -> list[str]:
    assert proc.returncode == 0, proc.stdout[-3000:] + proc.stderr[-3000:]
    return proc.stdout.splitlines()


def probe_lines(proc: subprocess.CompletedProcess[str]) -> dict[str, str]:
    out = {}
    for line in proc.stderr.splitlines():
        if line.startswith("probe: "):
            key, value = line[len("probe: "):].split(" ", 1)
            out[key] = value
    return out


# ---- the five cases, through the conformance runner ----------------------------------------------------------------------

def test_the_cases_are_the_five():
    # the directory also holds the fastmath cases of tests/test_ext_macros.py (Q2 E5)
    assert sorted(p.name for p in CASES.glob("ext_*.py")) == CASE_NAMES


@pytest.mark.parametrize("route", ["tree", "jar"])
def test_cases_pass_through_the_conformance_runner(kit, route):
    (kit.runtime / ".built").write_text("ok", encoding="ascii")   # the runner reuses the kit's runtime build
    ext = kit.tree if route == "tree" else kit.jar
    if route == "tree":
        # the five cases as a directory of their own (tests/ext/cases also holds the fastmath cases)
        target = kit.base / "cases-tree"
        target.mkdir(exist_ok=True)
        for name in CASE_NAMES:
            shutil.copyfile(CASES / name, target / name)
    else:
        target = CASES / "ext_binding.py"
    cmd = [sys.executable, "-m", "pyjvm315.conformance", str(target), "--python", sys.executable, "--ext-path", str(ext),
           "--twin-path", str(support.TWINS), "--json"]
    env = kit.env({"PYJVM_CONFORMANCE_CACHE": str(kit.runtime), "PYTHONPATH": str(ROOT),
                   "JDK_JAVA_OPTIONS": "-XX:ErrorFile=" + str(kit.errors / "hs_err_pid%p.log")})
    proc = run_tree(cmd, env=env, cwd=ROOT, timeout=1800)
    assert proc.stdout.strip(), proc.stderr[-3000:]
    report = json.loads(proc.stdout)
    statuses = {r["name"]: (r["status"], r["detail"][:3000]) for r in report["results"]}
    expected = CASE_NAMES if route == "tree" else ["ext_binding.py"]
    assert sorted(statuses) == expected, statuses
    for name, (status, detail) in statuses.items():
        assert status == "PASS" and detail == "", (name, status, detail)
    assert proc.returncode == 0, proc.stderr[-3000:]
    kit.no_crash_files()


def _twin_output(case: str) -> list[str]:
    env = {**os.environ, "PYTHONPATH": str(support.TWINS), "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.run([sys.executable, str(CASES / case)], capture_output=True, encoding="utf-8", errors="replace",
                          cwd=CASES, env=env, timeout=120)
    return ok(proc)


def test_the_cases_print_every_row():
    """One row per D7 row, accepted kind and error: the cases print what the table says (read on CPython's side, the
    oracle; the runner test above checks pyJVM prints the same)."""
    ints = _twin_output("ext_convert_ints.py")
    for t in ("i8", "i16", "i32", "i64", "isize", "u8", "u16", "u32", "u64", "usize"):
        rows = {line.split(" ", 2)[1]: line.split(" ", 2)[2] for line in ints if line.startswith(f"echo_{t} ")}
        rows.pop("big", None)   # the u64/usize result rows at the end of the case
        assert len(rows) == 23, (t, rows)
        assert rows["max+1"] == f"raise OverflowError: Python int too large to convert to {t}"
        assert rows["str"] == "raise TypeError: 'str' object cannot be interpreted as an integer"
        assert rows["True"] == "ok int 1" and rows["index"].startswith("ok int ")
        assert rows["float"] == "raise TypeError: 'float' object cannot be interpreted as an integer"
        if t.startswith("u"):
            assert rows["-1"] == "raise OverflowError: can't convert negative int to unsigned"
    assert "widen_unsigned 255 65535 4294967295 ok int 72057594037927935" in ints
    floats = _twin_output("ext_convert_floats.py")
    assert "echo_f64 str raise TypeError: must be real number, not str" in floats
    assert "echo_f64 int-over raise OverflowError: int too large to convert to float" in floats
    assert "echo_f32 f32-over ok float inf" in floats and "echo_f32 0.1 ok float 0.10000000149011612" in floats
    text = _twin_output("ext_convert_text.py")
    assert "echo_bool 1 raise TypeError: echo_bool() argument 'x' must be bool, not int" in text
    assert "echo_str int raise TypeError: echo_str() argument 's' must be str, not int" in text
    assert any(line.startswith("echo_str surrogate raise UnicodeEncodeError: 'utf-8' codec can't encode character") for line in text)
    assert "echo_bytes str raise TypeError: a bytes-like object is required, not 'str'" in text
    assert "echo_bytes bytearray ok bytes b'\\x00\\xff'" in text
    assert "nothing ok NoneType None" in text and "fail raise ValueError: boom" in text
    vec = _twin_output("ext_convert_vec_opt.py")
    assert "echo_vec_i64 str raise TypeError: echo_vec_i64() argument 'xs' must be a sequence of numbers, not str" in vec
    assert "echo_vec_i64 int raise TypeError: 'int' object is not iterable" in vec
    assert ("echo_vec_i64 item-str raise TypeError: item 3: 'str' object cannot be interpreted as an integer | cause TypeError: "
            "'str' object cannot be interpreted as an integer") in vec
    assert "echo_vec_i64 item-value-error raise ValueError: item 1: bad | cause MyValueError: bad" in vec
    assert "echo_vec_i64 item-runtime-error raise RuntimeError: rt" in vec
    assert "echo_vec_i64 generator ok list [7, 8]" in vec and "echo_opt_i64 None ok NoneType None" in vec
    assert "mixed absent ok str 'a=127 b=0 c=1036831949 d= e=None f='" in vec
    binding = _twin_output("ext_binding.py")
    assert "greet missing raise TypeError: greet() missing 1 required positional argument: 'name'" in binding
    assert "greet binding before conversion raise TypeError: greet() got an unexpected keyword argument 'nope'" in binding
    assert "mixed bad a and b raise TypeError: 'str' object cannot be interpreted as an integer" in binding


# ---- the runner's two paths ----------------------------------------------------------------------------------------------

def test_runner_keeps_ext_and_twin_paths_apart(tmp_path, monkeypatch):
    tree = tmp_path / "tree"
    (tree / "META-INF" / "pyjvm" / "extensions").mkdir(parents=True)
    (tree / "META-INF" / "pyjvm" / "extensions" / "e4mod.json").write_text("{}", encoding="ascii")
    twins = tmp_path / "twins"
    twins.mkdir()
    case = tmp_path / "case.py"
    case.write_text("import e4mod\nprint(e4mod.f())\n", encoding="utf-8")
    calls = []

    def fake_run(cmd, *, cwd=None, extra_env=None):
        calls.append((cmd, dict(extra_env or {})))
        return subprocess.CompletedProcess(cmd, 0, "same\n", "")

    monkeypatch.setattr(conformance, "_run", fake_run)
    monkeypatch.setenv("PYTHONPATH", "already")
    result = conformance.compare_file(case, sys.executable, runtime_cache=tmp_path / "no-runtime", ext_path=[str(tree)],
                                      twin_path=[str(twins)])
    assert result.status == "PASS", result
    (py_cmd, py_env), (jvm_cmd, jvm_env) = calls
    assert py_cmd == [sys.executable, str(case.resolve())]
    assert py_env["PYTHONPATH"] == os.pathsep.join([str(twins), "already"])
    assert str(tree) not in " ".join(py_cmd) + " ".join(py_env.values())
    cp = jvm_cmd[jvm_cmd.index("-cp") + 1].split(os.pathsep)
    assert cp[1:] == [str(tree)], cp
    assert "PYTHONPATH" not in jvm_env and str(twins) not in " ".join(jvm_cmd) + " ".join(jvm_env.values())


def test_runner_refuses_a_bad_ext_path(tmp_path, capsys):
    with pytest.raises(SystemExit):
        conformance.main([str(tmp_path), "--ext-path", str(tmp_path / "missing")])
    assert "--ext-path" in capsys.readouterr().err


def test_conformance_listing_skips_the_ext_cases(tmp_path, monkeypatch):
    listed = []

    def fake_compare(f, *a, **k):
        listed.append(Path(f).resolve())
        return conformance.Result(Path(f).name, "PASS")

    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / ".built").write_text("ok", encoding="ascii")
    monkeypatch.setenv("PYJVM_CONFORMANCE_CACHE", str(cache))
    monkeypatch.setattr(conformance, "compare_file", fake_compare)
    conformance.run_suite(ROOT / "tests" / "conformance", sys.executable)
    assert len(listed) > 100, len(listed)
    assert not [p for p in listed if CASES in p.parents or p.name in CASE_NAMES]


# ---- the probe -------------------------------------------------------------------------------------------------------------

# one successful call of every direct-path function but fail
GOOD_CALLS = r'''
BIG = bytes(range(256))
CALLS = {
    "echo_i8": (-5,), "echo_i16": (300,), "echo_i32": (-70000,), "echo_i64": (2**40,), "echo_isize": (-1,), "echo_u8": (200,),
    "echo_u16": (60000,), "echo_u32": (4000000000,), "echo_u64": (2**64 - 1,), "echo_usize": (7,), "echo_f32": (1.5,),
    "echo_f64": (2.25,), "echo_bool": (True,), "echo_str": ("h\xe9llo",), "echo_bytes": (BIG,), "echo_vec_i64": ([1, 2, 3],),
    "echo_vec_f64": ([0.5, 1.5],), "echo_opt_i64": (None,), "echo_opt_str": ("s",), "sum_bytes": (BIG,),
    "scale": ([1.0, 2.0], 3.0), "greet": ("x",), "nothing": (), "mixed": (1, 2, 3.0, "d", b"e", [6]),
    "widen_unsigned": (255, 65535, 1), "bad_buf": (7,), "bad_buf_frees": (),
    "absent_with_buf": (), "absent_frees": (),
}
'''

UPCALLS = GOOD_CALLS + r'''
import abiprobe
import pyjvm_abifix as m

for name, args in CALLS.items():
    f = getattr(m, name)
    before = abiprobe.upcalls()
    for _ in range(1000):
        f(*args)
    after = abiprobe.upcalls()
    print("calls", name, before, after)
before = abiprobe.upcalls()
try:
    m.fail("one")
except ValueError as e:
    print("fail raised", e)
print("fail", before, abiprobe.upcalls())
print("frames", abiprobe.frames())
'''


def test_direct_calls_make_no_upcalls(kit):
    lines = ok(kit.run(UPCALLS, mode="direct"))
    seen = []
    for line in lines:
        if line.startswith("calls "):
            _, name, before, after = line.split()
            assert before == after, line
            seen.append(name)
    assert sorted(seen) == sorted(n for n in kit.direct if n != "fail")
    assert "fail raised one" in lines
    fail = [line.split() for line in lines if line.startswith("fail ") and not line.startswith("fail raised")]
    assert len(fail) == 1 and int(fail[0][2]) - int(fail[0][1]) == 1, lines
    assert lines[-1] == "frames 0"
    kit.no_crash_files()


THREADS = GOOD_CALLS + r'''
import threading
import pyjvm_abifix as m

MIXED = [(getattr(m, n), a) for n, a in CALLS.items()]
MIXED += [(m.fail, ("x",)), (m.echo_i8, (1000,)), (m.echo_vec_i64, ([1, "x"],)), (m.greet, (5,)), (m.echo_str, ("\ud800",))]
counts, errors = [], []

def worker(k):
    done = raised = 0
    try:
        for i in range(20000):
            f, a = MIXED[(i + k) % len(MIXED)]
            try:
                f(*a)
            except (ValueError, OverflowError, TypeError):
                raised += 1
            done += 1
        counts.append((done, raised))
    except BaseException as e:
        errors.append(repr(e))

threads = [threading.Thread(target=worker, args=(k,)) for k in range(8)]
for t in threads:
    t.start()
for t in threads:
    t.join()
print("threads", len(counts), sorted(set(d for d, _ in counts)), errors)
print("raised", sum(r for _, r in counts))
'''


def test_threads_mixed_calls(kit):
    proc = kit.run(THREADS, timeout=1200)
    lines = ok(proc)
    assert lines[0] == "threads 8 [20000] []", lines
    n_mixed = 29 + 5
    # 5 of every 34 calls raise: 8 x 20000 calls, 160000 / 34 rounds
    raised = int(lines[1].split()[1])
    assert abs(raised - 8 * 20000 * 5 // n_mixed) <= 8 * 5, lines
    info = probe_lines(proc)
    assert (info["frames"], info["globals"]) == ("0", "0"), proc.stderr[-3000:]
    kit.no_crash_files()


BAD_BUFFERS = r'''
import pyjvm_abifix as m
for kind in range(8):
    try:
        print(kind, "ok", m.bad_buf(kind))
    except SystemError as e:
        ctx = e.__context__
        print(kind, type(e).__name__, e, "| context", None if ctx is None else "%s: %s" % (type(ctx).__name__, ctx))
print("frees", m.bad_buf_frees())
'''

_BAD = "SystemError extension function pyjvm_abifix.bad_buf returned a buffer"
_NO_FREE_TEXT = ("extension function pyjvm_abifix.bad_buf returned a buffer with a capacity of 4611686018427387904 elements, "
                 "which cannot be freed")
_NO_FREE = "SystemError: " + _NO_FREE_TEXT
BAD_BUFFER_LINES = [
    f"0 {_BAD} of 5 elements with a capacity of 4 | context None",
    f"1 {_BAD} of 1099511627776 elements, more than the runtime can hold | context None",
    f"2 {_BAD} with a null pointer and 3 elements | context None",
    f"3 {_BAD} that is not aligned for i64 | context None",
    f"4 SystemError {_NO_FREE_TEXT} | context None",
    f"5 {_BAD} of 4611686018427387905 elements with a capacity of 4611686018427387904 | context {_NO_FREE}",
    f"6 {_BAD} of 18446744073709551615 elements, more than the runtime can hold | context None",
    "7 ok []",
    "frees 0",
]


def test_bad_result_buffers(kit):
    """Every refused PjBuf (ExtDirect.copyOut and free), the same texts as the twin's; a cap whose byte size overflows
    never reaches free_buf (the fixture counts frees of its read-only items: 0), and a failure to free after an earlier
    error is that error's context. Kind 0 is a real allocation, freed normally after the error."""
    proc = kit.run(BAD_BUFFERS)
    assert ok(proc) == BAD_BUFFER_LINES, proc.stdout
    twin = subprocess.run([sys.executable, "-c", BAD_BUFFERS], capture_output=True, encoding="utf-8", errors="replace",
                          env={**os.environ, "PYTHONPATH": str(support.TWINS), "PYTHONIOENCODING": "utf-8"}, timeout=120)
    assert ok(twin) == BAD_BUFFER_LINES
    info = probe_lines(proc)
    assert (info["frames"], info["globals"]) == ("0", "0"), proc.stderr[-3000:]
    kit.no_crash_files()


ABSENT = r'''
import pyjvm_abifix as m
print("before", m.absent_frees())
print("result", m.absent_with_buf())
print("after one", m.absent_frees())
for _ in range(99):
    m.absent_with_buf()
print("after 100", m.absent_frees())
'''


def test_absent_opt_result_frees_its_buffer(kit):
    """An absent opt<str> result whose out cell still holds a real buffer: None, and the buffer freed exactly once."""
    proc = kit.run(ABSENT)
    expected = ["before 0", "result None", "after one 1", "after 100 100"]
    assert ok(proc) == expected, proc.stdout
    twin = subprocess.run([sys.executable, "-c", ABSENT], capture_output=True, encoding="utf-8", errors="replace",
                          env={**os.environ, "PYTHONPATH": str(support.TWINS), "PYTHONIOENCODING": "utf-8"}, timeout=120)
    assert ok(twin) == expected
    kit.no_crash_files()


LARGE = r'''
import pyjvm_abifix as m
big = bytes(range(256)) * (64 * 1024 * 1024 // 256)
r = m.echo_bytes(big)
print("bytes", type(r).__name__, len(r), r == big)
print("sum", m.sum_bytes(big))
del r
xs = [i * 0.5 for i in range(1000000)]
ys = m.echo_vec_f64(xs)
print("vec", type(ys).__name__, len(ys), ys == xs)
zs = m.scale(xs, 2.0)
print("scale", len(zs), zs[-1], zs == [x * 2.0 for x in xs])
ints = list(range(-500000, 500000))
print("ints", m.echo_vec_i64(ints) == ints)
'''


def test_large_round_trips(kit):
    lines = ok(kit.run(LARGE, timeout=1200))
    assert lines == ["bytes bytes 67108864 True", f"sum {sum(range(256)) * (64 * 1024 * 1024 // 256)}",
                     "vec list 1000000 True", "scale 1000000 999999.0 True", "ints True"], lines
    kit.no_crash_files()
