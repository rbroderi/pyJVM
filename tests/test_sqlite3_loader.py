# SPDX-License-Identifier: GPL-3.0-or-later
"""How pyJVM finds the SQLite library behind ``_sqlite3`` (N6 plan 1.2, ticket 2; pyJVM only, no CPython comparison).

The lookup: ``PYJVM_SQLITE3`` (``system``, a path or a name; a failure is an ImportError with no fall-through;
``PYJVM_SQLITE3_REQUIRE=vendored`` refuses it), else the vendored ``native/<os>-<arch>/`` library beside the runtime
classes, else an ImportError naming the vendored path and the ``PYJVM_SQLITE3=system`` switch. Then the version floor
(3.15.2; the system property ``pyjvm.sqlite3.test.libversion`` overrides the number), serialized mode and
``sqlite3_initialize``. ``PYJVM_SQLITE3_TRACE=1`` prints which library ran. Nothing of it loads before the import.

The vendored step is tested with a copy of a real SQLite library put where the build will put the vendored one: on
Windows the lane reference's ``DLLs/sqlite3.dll``, on Linux the system ``libsqlite3.so.0``. No database is opened."""
from __future__ import annotations

import os
import platform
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

WINDOWS = sys.platform == "win32"
LIB_FILE = "pyjvm_sqlite3.dll" if WINDOWS else "libpyjvm_sqlite3.so"
NATIVE_SUB = Path("pyjvm315", "runtime", "native", ("windows" if WINDOWS else "linux") + "-x86_64")

MAIN = '''
import sys
for attempt in range(2):
    try:
        import _sqlite3
    except ImportError as e:
        print("ImportError", repr(e.name), str(e))
    else:
        print("loaded", _sqlite3.threadsafety, type(_sqlite3.sqlite_version).__name__)
        break
if sys.platform == "linux":
    with open("/proc/self/maps") as f:
        print("maps-sqlite", [line.split()[-1] for line in f if "sqlite" in line.split()[-1]])
'''

NO_IMPORT = '''
import sys
print("builtin", "_sqlite3" in sys.builtin_module_names, "_sqlite3" in sys.modules)
'''

# Documented difference (lead decision): _sqlite3 is one cached module, so a re-import gives the same object and the
# classes and dicts the Java side uses stay the ones Python code sees.
REIMPORT = '''
import sys
import _sqlite3 as m1
del sys.modules["_sqlite3"]
import _sqlite3 as m2
print("same", m1 is m2, sys.modules["_sqlite3"] is m1, m1.adapters is m2.adapters)
try:
    m2.adapt(object())
except m1.ProgrammingError as e:
    print("caught", type(e).__name__, e)
try:
    raise m2.OperationalError("x")
except m1.OperationalError as e:
    print("caught", type(e).__name__, e)
class P: pass
m2.register_adapter(P, str)
print("adapters", (P, m1.PrepareProtocol) in m1.adapters, m1.adapt(P()).startswith("<"))
'''

# Sqlite3Args.clinic, called with the clinic parameters of Cursor.fetchmany and Connection.blobopen (the same on all
# three lanes); the expected texts come from this interpreter's own sqlite3. One argument per row: "f;npos;k1,k2".
HARNESS = '''
package pyjvm315.runtime;

public final class Sqlite3ArgsHarness {
    public static void main(String[] argv) {
        for (String row : argv) {
            String[] p = row.split(";", -1);
            java.util.List<Object> a = new java.util.ArrayList<>();
            for (int i = 0; i < Integer.parseInt(p[1]); i++) a.add(1L);
            java.util.Map<Object, Object> k = new java.util.LinkedHashMap<>();
            if (!p[2].isEmpty()) for (String s : p[2].split(",")) k.put(s, 1L);
            try {
                if (p[0].equals("fetchmany")) Sqlite3Args.clinic("fetchmany", a, k, 0, 0, 1, 0, "size");
                else Sqlite3Args.clinic("blobopen", a, k, 3, 3, 3, 0, "readonly", "name");
                System.out.println("ok");
            } catch (PyException e) {
                System.out.println(e.typeName + ": " + e.value);
            }
        }
    }
}
'''

SUGGEST_KEYWORDS = ("sze", "Size", "SIZE", "siz", "sizes", "s", "x", "size_", "nope", "readonyl", "nmae", "Name", "read_only",
                    "names", "r", "nam", "READONLY", "ReadOnly", "readonlyy", "eadonly", "ésize", "sizeé",
                    "abcdefghijklmnopqrstuvwxyzabcdefghijklmnopqrstuvwxyz")
SUGGEST_ROWS = ([f"fetchmany;0;{kw}" for kw in SUGGEST_KEYWORDS] + [f"blobopen;3;{kw}" for kw in SUGGEST_KEYWORDS]
                + ["fetchmany;1;size", "fetchmany;0;sze,size", "fetchmany;2;", "blobopen;4;", "blobopen;2;",
                   "blobopen;3;readonly,name,sze", "blobopen;3;name,readonyl"])


def _real_library() -> Path | None:
    """A SQLite library of this machine to stand in for the vendored build."""
    if WINDOWS:
        p = Path(sys.base_prefix) / "DLLs" / "sqlite3.dll"
        return p if p.is_file() else None
    for d in ("/usr/lib/x86_64-linux-gnu", "/lib/x86_64-linux-gnu", "/usr/lib64", "/usr/lib"):
        p = Path(d) / "libsqlite3.so.0"
        if p.is_file():
            return p.resolve()
    return None


pytestmark = pytest.mark.skipif(platform.machine().lower() not in ("amd64", "x86_64"), reason="x86_64 layout only")


@pytest.fixture(scope="module")
def kit():
    """Compiled programs in two output trees: ``plain`` (no native directory) and ``vendored`` (a library copy)."""
    with tempfile.TemporaryDirectory(prefix="pyjvm-sqlite3-loader-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        trees = {}
        for name in ("plain", "vendored"):
            out = root / name
            out.mkdir()
            for prog, text in (("main", MAIN), ("noimport", NO_IMPORT), ("reimport", REIMPORT)):
                src = root / f"{prog}.py"
                src.write_text(text, encoding="utf-8")
                compile_file(src, out / prog, "ConformanceMain")
                shutil.copytree(runtime / "pyjvm315", out / prog / "pyjvm315", dirs_exist_ok=True)
                # build_runtime put the vendored build there when it could; else a real library stands in for it
                if name == "plain" or not (out / prog / NATIVE_SUB / LIB_FILE).is_file():
                    shutil.rmtree(out / prog / NATIVE_SUB.parent, ignore_errors=True)
                if name == "vendored" and not (out / prog / NATIVE_SUB / LIB_FILE).is_file():
                    lib = _real_library()
                    if lib is not None:
                        (out / prog / NATIVE_SUB).mkdir(parents=True)
                        shutil.copy2(lib, out / prog / NATIVE_SUB / LIB_FILE)
            trees[name] = out
        yield trees, selfhosted, runtime


def _vendored_available(kit) -> bool:
    return (kit[0]["vendored"] / "main" / NATIVE_SUB / LIB_FILE).is_file()


def _run(kit, tree: str, tmp_path: Path, env: dict[str, str | None], prog: str = "main", java_opts: tuple[str, ...] = ()):
    trees, selfhosted, _ = kit
    out = trees[tree] / prog
    full = os.environ.copy()
    for key in ("PYJVM_SQLITE3", "PYJVM_SQLITE3_REQUIRE", "PYJVM_SQLITE3_TRACE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS"):
        full.pop(key, None)
    for key, value in env.items():
        if value is not None:
            full[key] = value
    full["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    full["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    full["PYTHONIOENCODING"] = "utf-8"
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-XX:ErrorFile=" + str(tmp_path / "hs_err_%p.log"), *java_opts,
           "-cp", str(out) + os.pathsep + str(selfhosted), "ConformanceMain"]
    r = subprocess.run(cmd, cwd=tmp_path, capture_output=True, encoding="utf-8", errors="replace", env=full, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def _trace(stderr: str) -> list[str]:
    return [line for line in stderr.splitlines() if line.startswith("pyjvm: _sqlite3 library ")]


def test_nothing_loads_before_import(kit, tmp_path):
    r = _run(kit, "plain", tmp_path, {}, prog="noimport", java_opts=("-Xlog:class+load:file=classload.log",))
    assert r.stdout.split() == ["builtin", "True", "False"]
    log = (tmp_path / "classload.log").read_text(encoding="utf-8", errors="replace")
    assert "pyjvm315.runtime.ImportSupport " in log        # the log covers the runtime
    assert "pyjvm315.runtime.Sqlite3" not in log
    assert "pyjvm315.runtime.NativeLoader " not in log     # R2-01: the loader is not loaded before the import either
    if _vendored_available(kit):
        r = _run(kit, "vendored", tmp_path, {}, java_opts=("-Xlog:class+load:file=classload2.log",))
        assert r.stdout.splitlines()[0] == "loaded 3 str"
        log = (tmp_path / "classload2.log").read_text(encoding="utf-8", errors="replace")
        assert "pyjvm315.runtime.NativeLoader " in log     # present after the import


def test_import_loads_classes_and_never_posix_on_windows(kit, tmp_path):
    lib = _real_library()
    if lib is None:
        pytest.skip("no SQLite library on this machine")
    r = _run(kit, "plain", tmp_path, {"PYJVM_SQLITE3": str(lib)}, java_opts=("-Xlog:class+load:file=classload.log",))
    assert r.stdout.splitlines()[0] == "loaded 3 str"
    log = (tmp_path / "classload.log").read_text(encoding="utf-8", errors="replace")
    assert "pyjvm315.runtime.Sqlite3Native " in log
    if WINDOWS:   # PosixModule itself is shared by both OSes; the FFM classes must never load on Windows
        assert "pyjvm315.runtime.PosixNative " not in log and "pyjvm315.runtime.PosixFds " not in log


def test_no_vendored_no_override_is_import_error(kit, tmp_path):
    r = _run(kit, "plain", tmp_path, {"PYJVM_SQLITE3_TRACE": "1"})
    lines = r.stdout.splitlines()
    expected = str(kit[0]["plain"] / "main" / NATIVE_SUB / LIB_FILE)
    message = ("_sqlite3: vendored SQLite library not found (looked for " + expected
               + "); build it with a C compiler, or set PYJVM_SQLITE3=system to use the system library")
    # the failure is not cached: the second import fails the same way (no NoClassDefFoundError)
    assert lines[:2] == ["ImportError '_sqlite3' " + message] * 2
    assert _trace(r.stderr) == []
    if not WINDOWS:
        assert lines[2] == "maps-sqlite []"    # the system library was not loaded


def test_vendored_is_used(kit, tmp_path):
    if not _vendored_available(kit):
        pytest.skip("no SQLite library on this machine")
    cache = tmp_path / "c"
    r = _run(kit, "vendored", tmp_path, {"PYJVM_SQLITE3_TRACE": "1", "PYJVM_NATIVE_TRACE": "1", "PYJVM_NATIVE_CACHE": str(cache)})
    assert r.stdout.splitlines()[0] == "loaded 3 str"
    path = str(kit[0]["vendored"] / "main" / NATIVE_SUB / LIB_FILE)
    trace = _trace(r.stderr)
    assert len(trace) == 1 and trace[0].startswith("pyjvm: _sqlite3 library " + path + " 3.") and trace[0].endswith(" vendored"), r.stderr
    # R2-01: a directory build loads the file in place; nothing is extracted
    assert ("pyjvm: native library " + path + " in-place") in r.stderr.splitlines(), r.stderr
    assert not cache.exists()


def test_missing_override_does_not_fall_through(kit, tmp_path):
    missing = tmp_path / ("no-such-" + LIB_FILE)
    r = _run(kit, "vendored", tmp_path, {"PYJVM_SQLITE3": str(missing), "PYJVM_SQLITE3_TRACE": "1"})
    lines = r.stdout.splitlines()
    assert lines[0].startswith("ImportError '_sqlite3' _sqlite3: cannot load the SQLite library " + str(missing) + " ("), lines
    assert lines[1] == lines[0]
    assert _trace(r.stderr) == []
    if not WINDOWS:
        assert lines[2] == "maps-sqlite []"    # neither the vendored copy nor the system library


def test_missing_bare_name_override(kit, tmp_path):
    r = _run(kit, "vendored", tmp_path, {"PYJVM_SQLITE3": "pyjvm_no_such_sqlite_library"})
    assert r.stdout.splitlines()[0].startswith("ImportError '_sqlite3' _sqlite3: cannot load the SQLite library pyjvm_no_such_sqlite_library (")


def test_override_path(kit, tmp_path):
    lib = _real_library()
    if lib is None:
        pytest.skip("no SQLite library on this machine")
    r = _run(kit, "plain", tmp_path, {"PYJVM_SQLITE3": str(lib), "PYJVM_SQLITE3_TRACE": "1"})
    assert r.stdout.splitlines()[0] == "loaded 3 str"
    trace = _trace(r.stderr)
    assert len(trace) == 1 and trace[0].startswith("pyjvm: _sqlite3 library " + str(lib) + " 3.") and trace[0].endswith(" override"), r.stderr


def test_system(kit, tmp_path):
    r = _run(kit, "vendored", tmp_path, {"PYJVM_SQLITE3": "system", "PYJVM_SQLITE3_TRACE": "1"})
    assert r.stdout.splitlines()[0] == "loaded 3 str", r.stdout + r.stderr
    # plan 1.2: on Windows the system library is loaded only by its full path, and the trace shows that path
    name = str(Path(os.environ["SystemRoot"], "System32", "winsqlite3.dll")) if WINDOWS else "libsqlite3.so.0"
    trace = _trace(r.stderr)
    assert len(trace) == 1 and trace[0].startswith("pyjvm: _sqlite3 library " + name + " 3.") and trace[0].endswith(" system"), r.stderr
    if not WINDOWS:
        maps = r.stdout.splitlines()[1]
        assert "libsqlite3.so" in maps and LIB_FILE not in maps, maps


def test_require_vendored_refuses_override(kit, tmp_path):
    for value in ("system", str(tmp_path / "x.lib")):
        r = _run(kit, "vendored", tmp_path, {"PYJVM_SQLITE3": value, "PYJVM_SQLITE3_REQUIRE": "vendored", "PYJVM_SQLITE3_TRACE": "1"})
        assert r.stdout.splitlines()[0] == "ImportError '_sqlite3' _sqlite3: PYJVM_SQLITE3 is set but PYJVM_SQLITE3_REQUIRE=vendored"
        assert _trace(r.stderr) == []


def test_require_vendored_with_vendored(kit, tmp_path):
    if not _vendored_available(kit):
        pytest.skip("no SQLite library on this machine")
    r = _run(kit, "vendored", tmp_path, {"PYJVM_SQLITE3_REQUIRE": "vendored", "PYJVM_SQLITE3_TRACE": "1"})
    assert r.stdout.splitlines()[0] == "loaded 3 str"
    assert _trace(r.stderr)[0].endswith(" vendored")


def test_version_floor(kit, tmp_path):
    lib = _real_library()
    if lib is None:
        pytest.skip("no SQLite library on this machine")
    env = {"PYJVM_SQLITE3": str(lib), "PYJVM_SQLITE3_TRACE": "1"}
    r = _run(kit, "plain", tmp_path, env, java_opts=("-Dpyjvm.sqlite3.test.libversion=3015001",))
    assert r.stdout.splitlines()[0] == ("ImportError '_sqlite3' _sqlite3: SQLite 3.15.2 or higher required (" + str(lib) + " is 3.15.1)")
    assert _trace(r.stderr) == []
    r = _run(kit, "plain", tmp_path, env, java_opts=("-Dpyjvm.sqlite3.test.libversion=3015002",))
    assert r.stdout.splitlines()[0] == "loaded 3 str"
    assert _trace(r.stderr) == ["pyjvm: _sqlite3 library " + str(lib) + " 3.15.2 override"]


@pytest.mark.skipif(not WINDOWS, reason="only Windows has paths Path.of rejects that an environment variable can hold")
def test_invalid_override_path_is_import_error(kit, tmp_path):
    bad = "C:/no/such/<bad>|name.dll"
    r = _run(kit, "vendored", tmp_path, {"PYJVM_SQLITE3": bad, "PYJVM_SQLITE3_TRACE": "1"})
    lines = r.stdout.splitlines()
    assert lines[0].startswith("ImportError '_sqlite3' _sqlite3: cannot load the SQLite library " + bad + " ("), r.stdout + r.stderr
    assert lines[1] == lines[0] and _trace(r.stderr) == []


def test_reimport_gives_the_same_module(kit, tmp_path):
    if not _vendored_available(kit):
        pytest.skip("no SQLite library on this machine")
    r = _run(kit, "vendored", tmp_path, {}, prog="reimport")
    assert r.stdout.splitlines() == ["same True True True", "caught ProgrammingError can't adapt",
                                     "caught OperationalError x", "adapters True True"], r.stdout + r.stderr


def _cpython_clinic(row: str) -> str:
    """The same call made on this interpreter's sqlite3: the TypeError text, or ok."""
    import sqlite3
    f, npos, kws = row.split(";")
    kw = {k: 1 for k in kws.split(",") if k}
    con = sqlite3.connect(":memory:")
    try:
        con.execute("create table t(c)")
        con.execute("insert into t values (x'00')")
        if f == "fetchmany":
            call = con.cursor().fetchmany
            args = [1] * int(npos)
        else:
            call = con.blobopen
            args = ["t", "c", 1, True][:int(npos)]
        try:
            res = call(*args, **kw)
        except TypeError as e:
            return "TypeError: " + str(e)
        if hasattr(res, "close"):
            res.close()
        return "ok"
    finally:
        con.close()


def test_clinic_keyword_errors_match_cpython(kit, tmp_path):
    _, _, runtime = kit
    src = tmp_path / "pyjvm315" / "runtime" / "Sqlite3ArgsHarness.java"
    src.parent.mkdir(parents=True)
    src.write_text(HARNESS, encoding="utf-8")
    classes = tmp_path / "classes"
    subprocess.run(["javac", "-nowarn", "-cp", str(runtime), "-d", str(classes), str(src)], check=True, timeout=300)
    r = subprocess.run(["java", "-Dstdout.encoding=UTF-8", "-cp", str(classes) + os.pathsep + str(runtime), "pyjvm315.runtime.Sqlite3ArgsHarness", *SUGGEST_ROWS],
                       capture_output=True, encoding="utf-8", errors="replace", timeout=300, cwd=tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    got = r.stdout.splitlines()
    expected = [_cpython_clinic(row) for row in SUGGEST_ROWS]
    assert [f"{row} -> {g}" for row, g in zip(SUGGEST_ROWS, got)] == [f"{row} -> {e}" for row, e in zip(SUGGEST_ROWS, expected)]
    assert any("Did you mean" in e for e in expected) and any("unexpected" in e and "Did you mean" not in e for e in expected)


# R2-01 ticket 5: the vendored library found inside a jar (the runtime boots from one jar: spike S7).
QUERY = '''
try:
    import sqlite3
except ImportError as e:
    print("ImportError", repr(e.name), str(e))
else:
    con = sqlite3.connect(":memory:")
    con.execute("create table t(a, b)")
    con.executemany("insert into t values (?, ?)", [(1, "x"), (2, "y")])
    print("rows", con.execute("select a, b from t order by a").fetchall())
    print("version", type(sqlite3.sqlite_version).__name__, sqlite3.threadsafety)
    con.close()
'''


def _zip_trees(jar: Path, trees: list[Path]) -> None:
    """One jar of several class trees; the first tree wins a duplicate entry (as it does on a class path)."""
    import zipfile
    seen: set[str] = set()
    with zipfile.ZipFile(jar, "w", zipfile.ZIP_DEFLATED) as z:
        for tree in trees:
            for p in sorted(tree.rglob("*")):
                rel = p.relative_to(tree).as_posix()
                if p.is_dir() or rel in seen:
                    continue
                seen.add(rel)
                z.write(p, rel)


def _java_cp(cp: str, cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess:
    """A ConformanceMain run for the jar test: -Xmx1g -Xss64m, timeout 300; the caller reads the result."""
    full = os.environ.copy()
    for key in ("PYJVM_SQLITE3", "PYJVM_SQLITE3_REQUIRE", "PYJVM_SQLITE3_TRACE", "PYJVM_NATIVE_CACHE", "PYJVM_NATIVE_TRACE",
                "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS"):
        full.pop(key, None)
    full.update(env)
    full["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    full["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    full["PYTHONIOENCODING"] = "utf-8"
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xmx1g", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-XX:ErrorFile=" + str(cwd / "hs_err_%p.log"), "-cp", cp, "ConformanceMain"]
    return subprocess.run(cmd, cwd=cwd, capture_output=True, encoding="utf-8", errors="replace", env=full, timeout=300)


def test_vendored_from_jar(kit, tmp_path):
    if not _vendored_available(kit):
        pytest.skip("no SQLite library on this machine")
    trees, selfhosted, _ = kit
    # the query program, on the vendored runtime tree (compiled first, the runtime classes copied in as the kit does)
    src = tmp_path / "query.py"
    src.write_text(QUERY, encoding="utf-8")
    query = tmp_path / "query"
    compile_file(src, query, "ConformanceMain")
    shutil.copytree(trees["vendored"] / "main" / "pyjvm315", query / "pyjvm315", dirs_exist_ok=True)
    assert (query / NATIVE_SUB / LIB_FILE).is_file()
    cache = tmp_path / "c"
    env = {"PYJVM_NATIVE_CACHE": str(cache), "PYJVM_SQLITE3_TRACE": "1", "PYJVM_SQLITE3_REQUIRE": "vendored"}
    # control: the directory form gives the in-place file and extracts nothing
    d = _java_cp(str(query) + os.pathsep + str(selfhosted), tmp_path, env)
    assert d.returncode == 0, d.stdout + d.stderr
    assert d.stdout.splitlines()[:1] == ["rows [(1, 'x'), (2, 'y')]"], d.stdout + d.stderr
    assert not cache.exists()
    jar = tmp_path / "app.jar"
    _zip_trees(jar, [query, selfhosted])
    runs = []
    for _ in range(2):
        r = _java_cp(str(jar), tmp_path, env)
        assert r.returncode == 0, r.stdout + r.stderr
        assert r.stdout == d.stdout, r.stdout + r.stderr    # the same query result as the directory run
        trace = _trace(r.stderr)
        assert len(trace) == 1 and trace[0].endswith(" vendored"), r.stderr
        path = Path(trace[0][len("pyjvm: _sqlite3 library "):].rsplit(" ", 2)[0])
        assert path.is_relative_to(cache / "extracted") and path.name == LIB_FILE, trace
        runs.append((path, path.stat().st_mtime_ns))
    assert runs[0] == runs[1]    # the second run reuses the file: same path, mtime unchanged
    # the cache variable pointing at a regular file: an ImportError with the D3 text, not a Java exception
    bad = tmp_path / "not-a-directory"
    bad.write_text("x", encoding="utf-8")
    r = _java_cp(str(jar), tmp_path, dict(env, PYJVM_NATIVE_CACHE=str(bad)))
    assert r.returncode == 0, r.stdout + r.stderr
    head = "ImportError '_sqlite3' _sqlite3: PYJVM_NATIVE_CACHE=" + str(bad) + " cannot be used: "
    assert r.stdout.splitlines()[0].startswith(head), r.stdout + r.stderr
    assert "Exception" not in r.stderr and not list(tmp_path.glob("hs_err*"))
