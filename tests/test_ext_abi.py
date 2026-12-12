# SPDX-License-Identifier: GPL-3.0-or-later
"""R2-02 (Q2 E3): the pyJVM extension ABI v0.1 (design D5, D6 handle path), extension module loading (D2).

The fixture is ``rust/pyjvm-abifix``, built with ``tools/native_build.py`` and laid out by ``pyjvm315.ext.layout`` under
a temporary directory (never shipped in the runtime). What is checked:
* ``pyjvm315.ext.extract`` reads the library's table in a child interpreter; ``write_jar`` is deterministic;
* the struct sizes of ``ExtAbi``'s layouts, ``pyjvm315.ext.abi`` and the crate (``size_of``) agree;
* one driver program prints the same on pyJVM (the extension, found through ``PYJVM_EXT_PATH`` or a jar on the class
  path) and on this lane's CPython (``tests/ext/twins/pyjvm_abifix.py``, the oracle);
* a dynamic import, bad descriptors, init failures;
* ``tests/native/ExtAbiProbe.java``: stress (frames and globals all released, the library opened once, no ``hs_err``),
  every API entry outside an extension call and with stale or foreign handles.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pyjvm315.classfile import DEFAULT_TARGET
from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.ext import abi, layout
from pyjvm315.ext.extract import ExtractError, extract
from pyjvm315.ext.paths import module_names
from pyjvm315.hostver import reference_stdlib, reference_version

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests" / "ext"))
import support  # noqa: E402

MODULE = "pyjvm_abifix"
CRATE = "pyjvm-abifix"
PROBE_SOURCE = ROOT / "tests" / "native" / "ExtAbiProbe.java"
JAVA_FLAGS = ["--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8"]
STALE = "SystemError: stale or foreign pyJVM handle"
OUTSIDE = "SystemError: pyJVM extension API called outside an extension call"

OBJ1 = "(x:obj)->obj!"
EXPECTED_FUNCTIONS = [
    ("rt_none", OBJ1, None), ("rt_bool", OBJ1, "bool(x) through is_true and bool_new."),
    ("rt_int_i64", OBJ1, "x through int_as_i64 and int_from_i64."), ("rt_int_u64", OBJ1, "x through int_as_u64 and int_from_u64."),
    ("rt_float", OBJ1, "x through float_as_f64 and float_new."), ("rt_str", OBJ1, "x through str_as_utf8 and str_new."),
    ("rt_bytes", OBJ1, "x through bytes_as and bytes_new."), ("type_of", OBJ1, "type(x).__name__"),
    ("repr_str", OBJ1, "(repr(x), str(x))"), ("attr_get", "(o:obj,name:obj)->obj!", None),
    ("attr_set", "(o:obj,name:obj,value:obj)->obj!", None), ("call1", "(f:obj,x:obj)->obj!", "f(x)"),
    ("seq_len", "(s:obj)->obj!", None), ("seq_item", "(s:obj,i:obj)->obj!", None), ("make_list", "(s:obj)->obj!", None),
    ("make_tuple", "(s:obj)->obj!", None), ("truth", OBJ1, "is_true(x) as an int."), ("dup_drop", OBJ1, None),
    ("global_roundtrip", OBJ1, None), ("stash", "(x:obj,then:obj)->obj!", None), ("use_stashed", "(op:obj)->obj!", None),
    ("raise_kind", "(kind:obj,msg:obj)->obj!", None), ("raise_os", "(kind:obj,errno:obj,msg:obj)->obj!", None),
    ("raise_object", "(exc:obj)->obj!", None), ("fetch_and_reraise", "(f:obj,x:obj)->obj!", None),
    ("fail_silently", "()->obj!", None), ("ok_with_error", "()->obj!", None),
    ("raise_own", "(msg:obj)->obj!", "Raises AbiFixError(msg)."),
    ("typed_args", '(a:i64,b:str="x",*,flag:bool=False)->str!', None),
    ("no_result_obj", "()->obj", None),
    ("no_result_opt", "()->opt<i64>", None),
    ("no_result_i64", "()->i64", None),
    ("misaligned_out", "(x:obj)->obj!", None),
    ("str_bad_utf8", "()->obj!", None),
]
# the direct-path functions (Q2 E4, tests/test_ext_direct.py), after the handle-path ones
EXPECTED_DIRECT = [
    *((f"echo_{t}", f"(x:{t})->{t}") for t in ("i8", "i16", "i32", "i64", "isize", "u8", "u16", "u32", "u64", "usize", "f32",
                                              "f64", "bool")),
    ("echo_str", "(s:str)->str"), ("echo_bytes", "(data:bytes)->bytes"), ("echo_vec_i64", "(xs:vec<i64>)->vec<i64>"),
    ("echo_vec_f64", "(xs:vec<f64>)->vec<f64>"), ("echo_opt_i64", "(x:opt<i64>)->opt<i64>"),
    ("echo_opt_str", "(s:opt<str>)->opt<str>"), ("sum_bytes", "(data:bytes)->u64"), ("scale", "(xs:vec<f64>,k:f64)->vec<f64>"),
    ("greet", "(name:str,*,loud:bool=False)->str"), ("nothing", "()->unit"), ("fail", "(msg:str)->unit!"),
    ("mixed", "(a:i8,b:u64,c:f32,d:str,e:opt<bytes>,f:vec<u16>)->str"), ("widen_unsigned", "(a:u8,b:u16,c:u32)->u64"),
    ("bad_buf", "(kind:u8)->vec<i64>"), ("bad_buf_frees", "()->u64"), ("absent_with_buf", "()->opt<str>"),
    ("absent_frees", "()->u64"),
]
MODULE2 = "pyjvm_abifix2"
EXPECTED_TABLE = {
    "abi": "0.1", "version": "0.1.0", "doc": "Test fixture of the pyJVM extension ABI v0.1.",
    "functions": [{"name": n, "signature": s, "doc": d, "path": "handle"} for n, s, d in EXPECTED_FUNCTIONS]
    + [{"name": n, "signature": s, "doc": None, "path": "direct"} for n, s in EXPECTED_DIRECT],
    "exceptions": [{"name": "AbiFixError", "base": "ValueError", "doc": "Raised by raise_own."}],
}


class Kit:
    def __init__(self, base: Path, runtime: Path, probe: Path, lib: Path):
        self.base, self.runtime, self.probe, self.lib = base, runtime, probe, lib
        self.lane = sys.executable
        self.stdlib = os.environ.get("PYJVM_STDLIB") or reference_stdlib(self.lane)
        self.count = 0
        self.tag = support.host_tag()
        self.table = extract(lib, MODULE)
        self.descriptor = layout.make_descriptor(MODULE, self.table, {self.tag: lib.name})
        self.tree = layout.write_layout(base / "tree", self.descriptor, {self.tag: lib})
        self.jar = layout.write_jar(base / "jars" / "pyjvm_abifix.jar", self.descriptor, {self.tag: lib})
        # a second extension: a renamed copy of the library, whose second init symbol gives module pyjvm_abifix2
        copies = base / "copies"
        copies.mkdir()
        self.lib2 = copies / lib.name.replace(MODULE, MODULE2)
        shutil.copyfile(lib, self.lib2)
        self.descriptor2 = layout.make_descriptor(MODULE2, extract(self.lib2, MODULE2), {self.tag: self.lib2.name})
        self.tree2 = layout.write_layout(base / "tree2", self.descriptor2, {self.tag: self.lib2})
        self.errors = base / "crash-files"
        self.errors.mkdir()

    def env(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        env = {**os.environ, "PYJVM_STDLIB": self.stdlib, "PYJVM_LANG_VERSION": "%d.%d" % reference_version(self.lane),
               "XDG_CACHE_HOME": str(self.base / "user-cache"), "PYJVM_NATIVE_CACHE": str(self.base / "native-cache"),
               "PYTHONIOENCODING": "utf-8"}
        for key in ("JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "PYJVM_EXT_PATH", "PYJVM_NATIVE_TRACE", "PYJVM_HOME", "PYJVM_PYTHON",
                    "PYJVM_ABIFIX_FAIL_INIT"):
            env.pop(key, None)
        env.update(extra or {})
        return env

    def java(self, args: list[str], *, class_path: list[Path] = (), env: dict[str, str] | None = None,
             timeout: int = 600) -> subprocess.CompletedProcess[str]:
        cp = os.pathsep.join(map(str, [*class_path, self.probe, self.runtime]))
        flags = [*JAVA_FLAGS, "-XX:ErrorFile=" + str(self.errors / "hs_err_pid%p.log")]
        return subprocess.run(["java", *flags, "-cp", cp, "pyjvm315.runtime.ExtAbiProbe", *args], capture_output=True,
                              encoding="utf-8", errors="replace", cwd=self.base, env=self.env(env), timeout=timeout)

    def compile(self, source: str, ext: bool = True) -> Path:
        self.count += 1
        out = self.base / f"prog{self.count}"
        src = out.with_suffix(".py")
        src.write_text(source, encoding="utf-8")
        out.mkdir()
        compile_file(src, out, "ConformanceMain", target=DEFAULT_TARGET,
                     ext_modules=module_names([str(self.tree)]) if ext else None)
        return out

    def run(self, source: str, *, route: str = "ext-path", ext: bool = True, env: dict[str, str] | None = None,
            args: list[str] = (), timeout: int = 600) -> subprocess.CompletedProcess[str]:
        """Compile ``source`` and run it; ``route`` ``ext-path`` (``PYJVM_EXT_PATH`` names the layout directory),
        ``jar`` (the jar on the class path) or ``none``."""
        program = self.compile(source, ext)
        extra = dict(env or {})
        cp = [program]
        if route == "ext-path":
            extra["PYJVM_EXT_PATH"] = str(self.tree)
        elif route == "jar":
            cp.append(self.jar)
        return self.java(["py", *args], class_path=cp, env=extra, timeout=timeout)

    def cpython(self, source: str) -> subprocess.CompletedProcess[str]:
        self.count += 1
        src = self.base / f"twin{self.count}.py"
        src.write_text(source, encoding="utf-8")
        env = {**os.environ, "PYTHONPATH": str(support.TWINS), "PYTHONIOENCODING": "utf-8"}
        return subprocess.run([self.lane, str(src)], capture_output=True, encoding="utf-8", errors="replace", cwd=self.base,
                              env=env, timeout=600)

    def no_crash_files(self) -> None:
        crashes = list(self.errors.glob("hs_err*")) + list(self.base.glob("hs_err*"))
        assert not crashes, crashes


@pytest.fixture(scope="module")
def kit(tmp_path_factory):
    support.need_cargo()
    for tool in ("java", "javac"):
        if shutil.which(tool) is None:
            pytest.skip(tool + " is not on PATH")
    lib = support.build(CRATE, tmp_path_factory.mktemp("abifix-build"))
    with tempfile.TemporaryDirectory(prefix="pyjvm-extabi-test-") as td:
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


def init_calls(proc: subprocess.CompletedProcess[str]) -> list[str]:
    """Every ``probe: init_calls N`` line (one per opened fixture library)."""
    return [line.split()[-1] for line in proc.stderr.splitlines() if line.startswith("probe: init_calls ")]


def probe_lines(proc: subprocess.CompletedProcess[str]) -> dict[str, str]:
    """The ``probe: <key> <value>`` lines the probe's ``py`` mode prints on stderr."""
    out = {}
    for line in proc.stderr.splitlines():
        if line.startswith("probe: "):
            key, value = line[len("probe: "):].split(" ", 1)
            out[key] = value
    return out


# ---- the table, the layout, the sizes ----------------------------------------------------------------------------------

def test_extract_reads_the_table(kit):
    assert kit.table == EXPECTED_TABLE
    if sys.platform.startswith("linux"):
        maps = Path("/proc/self/maps").read_text(encoding="utf-8", errors="replace")
        assert kit.lib.name not in maps, "extract loaded the library in the calling process"


def test_extract_refuses_a_wrong_module_name(kit):
    with pytest.raises(ExtractError, match="does not export pyjvm_ext_init_other"):
        extract(kit.lib, "other")


def test_write_jar_is_deterministic(kit):
    a = layout.write_jar(kit.base / "det" / "a.jar", kit.descriptor, {kit.tag: kit.lib})
    b = layout.write_jar(kit.base / "det" / "b.jar", kit.descriptor, {kit.tag: kit.lib})
    assert a.read_bytes() == b.read_bytes() == kit.jar.read_bytes()
    import zipfile
    with zipfile.ZipFile(a) as z:
        names = z.namelist()
        assert names == sorted(names)
        assert names[0] == "META-INF/MANIFEST.MF"
        assert {i.date_time for i in z.infolist()} == {layout.TIMESTAMP}
        assert json.loads(z.read(f"META-INF/pyjvm/extensions/{MODULE}.json")) == kit.descriptor
    with pytest.raises(ValueError, match="libraries given for"):
        layout.write_jar(kit.base / "det" / "c.jar", kit.descriptor, {})


def test_struct_sizes_agree(kit):
    lines = ok(kit.java(["sizes", str(kit.lib)]))
    sizes = " ".join(str(abi.SIZES[k]) for k in ("PjApi", "PjModuleDef", "PjFunctionDef", "PjExceptionDef", "PjBuf"))
    assert lines == ["runtime " + sizes, "library " + sizes]
    assert abi.SIZES == {"PjApi": 288, "PjModuleDef": 72, "PjFunctionDef": 40, "PjExceptionDef": 32, "PjBuf": 24}


# ---- the round trips, against the CPython twin ---------------------------------------------------------------------------

DRIVER = r'''
import math
import pyjvm_abifix as m

BIG = bytes(range(256)) * 4096

def fmt(r):
    if isinstance(r, bytes) and len(r) > 64:
        return "bytes len=%d same=%s" % (len(r), r == BIG)
    if isinstance(r, float) and math.isnan(r):
        return "float nan"
    return type(r).__name__ + " " + repr(r)

def show(label, f, *a, **k):
    try:
        out = "ok " + fmt(f(*a, **k))
    except BaseException as e:
        out = "raise " + type(e).__name__ + ": " + str(e)
        if e.__cause__ is not None:
            out += " | cause " + type(e.__cause__).__name__ + ": " + str(e.__cause__)
    print(label, out)

class O:
    pass

VALUES = [0, -1, 2**63 - 1, -2**63, 2**63, 2**64 - 1, 2**64, 1.5, math.nan, float("inf"), "", "\U0001F600", "h\xe9llo",
          "\ud800", b"", b"\x00\xff", BIG, bytearray(b"ab"), None, True, False, [1, 2], (3,), {"a": 1}, O]
for name in ("rt_none", "rt_bool", "rt_int_i64", "rt_int_u64", "rt_float", "rt_str", "rt_bytes", "type_of", "repr_str",
             "truth", "seq_len", "make_list", "make_tuple"):
    for i, v in enumerate(VALUES):
        if name == "repr_str" and v is O:
            continue
        if name in ("seq_len", "make_list", "make_tuple") and not hasattr(type(v), "__len__"):
            continue  # pyJVM's own len() of a non-sized object words its TypeError differently (not an ABI matter)
        show("%s[%d]" % (name, i), getattr(m, name), v)

o = O()
show("attr_set", m.attr_set, o, "x", 5)
show("attr_get", m.attr_get, o, "x")
show("attr_get missing", m.attr_get, o, "missing")
show("attr_get bad name", m.attr_get, o, 5)
show("attr_get int", m.attr_get, 7, "real")
show("call1 len", m.call1, len, "abc")
show("call1 int", m.call1, int, "x")
show("call1 not callable", m.call1, 5, 1)
show("seq_item -1", m.seq_item, [1, 2, 3], -1)
try:
    m.seq_item([1], 5)
except IndexError:
    print("seq_item 5 IndexError")  # the text is the runtime's own getitem's, not an ABI matter
show("seq_item str", m.seq_item, "abc", 1)
show("seq_item bad index", m.seq_item, [1], "x")
show("seq_item dict", m.seq_item, {0: "z"}, 0)
try:
    m.seq_len(5)
except TypeError:
    print("seq_len int TypeError")

class Mine(Exception):
    pass
err = Mine("mine")
def thrower(x):
    raise err
for f in (m.call1, m.fetch_and_reraise):
    try:
        f(thrower, 1)
    except Mine as e:
        print(f.__name__, "identity", e is err)
show("fetch_and_reraise ok", m.fetch_and_reraise, abs, -3)

x = []
print("dup_drop identity", m.dup_drop(x) is x)
show("dup_drop None", m.dup_drop, None)
show("global store", m.global_roundtrip, x)
print("global identity", m.global_roundtrip(None) is x)
show("global empty", m.global_roundtrip, None)
show("global store 2", m.global_roundtrip, "a")
show("global store 3", m.global_roundtrip, "b")
show("global take", m.global_roundtrip, None)

show("stash", m.stash, [1], None)
for op in ("type", "drop", "dup", "global", "repr", "bogus"):
    show("use_stashed " + op, m.use_stashed, op)
show("stash nested", m.stash, [1], lambda: m.use_stashed("type"))
show("stash then", m.stash, 1, lambda: "then")

for k in list(range(0, 33)) + [4095, 4096, 4097, 2**32 - 1, 2**32, -1]:
    try:
        m.raise_kind(k, "text %d" % k)
        print("raise_kind", k, "no error")
    except BaseException as e:
        print("raise_kind", k, type(e).__name__, repr(str(e)), e.args, isinstance(e, Exception))
for k, n in ((21, 2), (21, 13), (21, 9999), (22, 13), (24, 1), (30, 104), (3, 1), (31, 0), (21, 2**31)):
    try:
        m.raise_os(k, n, "os text")
    except BaseException as e:
        print("raise_os", k, n, type(e).__name__, str(e), getattr(e, "errno", None), getattr(e, "strerror", None),
              getattr(e, "filename", None), e.args)

v = ValueError("v")
try:
    m.raise_object(v)
except ValueError as e:
    print("raise_object identity", e is v)
show("raise_object class", m.raise_object, KeyError)
show("raise_object int", m.raise_object, 5)
show("raise_object instance", m.raise_object, OSError(2, "gone"))
show("fail_silently", m.fail_silently)
show("ok_with_error", m.ok_with_error)
show("raise_own", m.raise_own, "own text")
try:
    m.raise_own("again")
except ValueError as e:
    print("own", type(e) is m.AbiFixError, isinstance(e, m.AbiFixError), e.args)
E = m.AbiFixError
print("AbiFixError", E.__name__, E.__module__, E.__qualname__, [c.__name__ for c in E.__mro__], E.__doc__)
print("AbiFixError repr", repr(E("r")))

show("typed 1", m.typed_args, 1)
show("typed 2", m.typed_args, 1, "y", flag=True)
show("typed 3", m.typed_args, -5, b="z")
show("typed bad a", m.typed_args, "a")
show("typed bad b", m.typed_args, 1, 2)
show("typed bad flag", m.typed_args, 1, flag=1)
show("typed none", m.typed_args)
show("typed three", m.typed_args, 1, "y", True)
show("typed big", m.typed_args, 2**63)
show("typed surrogate", m.typed_args, 1, "\ud800")
show("typed kw", m.typed_args, a=1, b="k")
show("typed unknown kw", m.typed_args, 1, nope=2)
show("rt_none none", m.rt_none)
show("rt_none two", m.rt_none, 1, 2)
print("names", sorted(n for n in dir(m) if not n.startswith("_")))
print("module", m.__name__)
'''


@pytest.fixture(scope="module")
def oracle(kit):
    return ok(kit.cpython(DRIVER))


@pytest.mark.parametrize("route", ["ext-path", "jar"])
def test_round_trips_match_cpython(kit, oracle, route):
    proc = kit.run(DRIVER, route=route)
    got = ok(proc)
    info = probe_lines(proc)
    assert (info["frames"], info["globals"], info["init_calls"]) == ("0", "0", "1"), proc.stderr[-3000:]
    for i, (a, b) in enumerate(zip(got, oracle)):
        assert a == b, f"line {i}: pyJVM {a!r}\nCPython {b!r}"
    assert len(got) == len(oracle)
    kit.no_crash_files()


# exec/compile at run time (importing a .py source) uses the host compiler: the repo's pyjvm315 package under the lane's
# Python (ExecSupport)
HOST_COMPILER = {"PYJVM_HOME": str(Path(__file__).resolve().parent.parent), "PYJVM_PYTHON": sys.executable}

DYNAMIC = (
    'import importlib, importlib.util, sys\n'
    'm = importlib.import_module("pyjvm_abifix")\n'
    'spec = m.__spec__\n'
    'print(m.rt_int_i64(7), m.type_of(m), spec.name, spec.has_location, type(spec.loader).__name__, repr(spec.loader))\n'
    'print("origin", spec.origin)\n'
    'print(sys.modules["pyjvm_abifix"] is m, "pyjvm_abifix" in sys.builtin_module_names, m.__loader__ is spec.loader,\n'
    '      importlib.util.find_spec("pyjvm_abifix") is spec, importlib.import_module("pyjvm_abifix") is m)\n'
    'kinds = [getattr(f, "__name__", type(f).__name__) for f in sys.meta_path]\n'
    'print(kinds.index("ExtensionFinder") > kinds.index("BuiltinImporter"), kinds.index("ExtensionFinder") > kinds.index("FrozenImporter"),\n'
    '      kinds.index("ExtensionFinder") < kinds.index("PathFinder"))\n'
)


@pytest.mark.parametrize("route", ["ext-path", "jar"])
def test_dynamic_import_without_ext_path(kit, route):
    proc = kit.run(DYNAMIC, route=route, ext=False)
    lines = ok(proc)
    assert lines[0] == "7 module pyjvm_abifix False ExtensionFinder <pyjvm extension module finder>", lines
    origin = lines[1][len("origin "):]
    suffix = "META-INF/pyjvm/extensions/pyjvm_abifix.json"
    if route == "jar":
        assert origin.startswith("jar:file:") and origin.endswith(".jar!/" + suffix), origin
    else:
        assert origin.startswith("file:") and origin.endswith("/tree/" + suffix), origin
    assert lines[2:] == ["True False True True True", "True True True"], lines
    assert probe_lines(proc)["init_calls"] == "1"
    kit.no_crash_files()


def test_plain_import_without_ext_path(kit):
    source = ('import pyjvm_abifix\n'
              'print(pyjvm_abifix.rt_int_i64(7), type(pyjvm_abifix.__spec__.loader).__name__)\n'
              'from pyjvm_abifix import rt_int_i64\n'
              'print(rt_int_i64(8))\n')
    assert ok(kit.run(source, ext=False)) == ["7 ExtensionFinder", "8"]


def test_static_and_dynamic_routes_share_the_module(kit):
    source = ('import pyjvm_abifix, importlib, sys\n'
              'del sys.modules["pyjvm_abifix"]\n'
              'again = importlib.import_module("pyjvm_abifix")\n'
              'print(again is pyjvm_abifix)\n')
    proc = kit.run(source)
    assert ok(proc) == ["True"]
    assert probe_lines(proc)["init_calls"] == "1"


def test_pure_python_imports_search_once_per_name(kit):
    pure = kit.base / "pure"
    pure.mkdir()
    (pure / "e3pure_a.py").write_text("import e3pure_b\nVALUE = e3pure_b.VALUE + 1\n", encoding="utf-8")
    (pure / "e3pure_b.py").write_text("VALUE = 41\n", encoding="utf-8")
    source = ('import sys, importlib\n'
              f'sys.path.insert(0, {str(pure)!r})\n'
              'import e3pure_a, json\n'
              'print(e3pure_a.VALUE, json.dumps([1]))\n'
              'for n in ("e3pure_a", "e3pure_b", "json"):\n'
              '    del sys.modules[n]\n'
              '    importlib.import_module(n)\n'
              'for _ in range(3):\n'
              '    try:\n'
              '        import pyjvm_nosuch\n'
              '    except ImportError as e:\n'
              '        print(type(e).__name__)\n')
    proc = kit.run(source, ext=False, env=HOST_COMPILER)
    assert ok(proc) == ["42 [1]"] + ["ModuleNotFoundError"] * 3
    info = probe_lines(proc)
    counts = dict(item.split("=") for item in info["find_calls"].split(","))
    for name in ("e3pure_a", "e3pure_b", "json", "pyjvm_nosuch"):
        assert counts.get(name) == "1", (name, info["find_calls"])
    assert max(map(int, counts.values())) == 1, info["find_calls"]
    assert not any("." in n for n in counts), info["find_calls"]


def test_builtin_name_descriptor(kit):
    tree = kit.base / "mathtree"
    target = tree / "META-INF" / "pyjvm" / "extensions" / "math.json"
    target.parent.mkdir(parents=True)
    target.write_text("{}", encoding="utf-8")
    source = ('import sys, math, importlib.util\n'
              'print(importlib.util.find_spec("math").origin, math.sqrt(4.0))\n'
              'finder = [f for f in sys.meta_path if type(f).__name__ == "ExtensionFinder"][0]\n'
              'try:\n'
              '    finder.find_spec("math", None)\n'
              'except ImportError as e:\n'
              '    print(type(e).__name__, e.name, e)\n')
    lines = ok(kit.run(source, route="none", ext=False, env={"PYJVM_EXT_PATH": str(tree)}))
    assert lines[0] == "built-in 2.0"
    assert lines[1].startswith("ImportError math extension module 'math' at file:"), lines
    assert lines[1].endswith("/math.json has the name of a built-in module"), lines


def test_missing_module_is_module_not_found(kit):
    source = ('try:\n    import pyjvm_nosuch\nexcept ImportError as e:\n    print(type(e).__name__, e, e.name)\n')
    lines = ok(kit.run(source, ext=False))
    assert lines[0] == "ModuleNotFoundError No module named 'pyjvm_nosuch' pyjvm_nosuch"


# ---- bad descriptors and init failures -----------------------------------------------------------------------------------

def test_bad_descriptors_then_a_good_copy(kit):
    tree = kit.base / "badtree"
    layout.write_layout(tree, kit.descriptor, {kit.tag: kit.lib})
    target = tree / "META-INF" / "pyjvm" / "extensions" / f"{MODULE}.json"
    good = target.read_text(encoding="ascii")
    other = "linux-aarch64" if kit.tag != "linux-aarch64" else "linux-x86_64"
    variants = {}
    d = json.loads(good)
    d["functions"][0]["signature"] = "(y:obj)->obj!"
    variants["mismatch"] = json.dumps(d)
    d = json.loads(good)
    d["version"] = "9.9.9"
    variants["version"] = json.dumps(d)
    d = json.loads(good)
    d["exceptions"][0]["base"] = "TypeError"
    variants["base"] = json.dumps(d)
    d = json.loads(good)
    d["abi"] = "0.2"
    variants["abi"] = json.dumps(d)
    d = json.loads(good)
    d["libraries"] = {other: f"META-INF/pyjvm/native/{other}/x"}
    variants["tag"] = json.dumps(d)
    variants["truncated"] = good[: len(good) // 2]
    for name, text in variants.items():
        (kit.base / f"variant-{name}.json").write_text(text, encoding="utf-8")
    (kit.base / "variant-good.json").write_text(good, encoding="ascii")
    source = ("import io  # open() needs _io set up first when the probe runs the program\n"
              "def imp():\n"
              "    import pyjvm_abifix\n"
              "    return pyjvm_abifix\n"
              f"target = {str(target)!r}\n"
              f"names = {list(variants) + ['good']!r}\n"
              f"base = {str(kit.base)!r}\n"
              "for n in names:\n"
              "    with open(base + '/variant-' + n + '.json', encoding='utf-8') as src, open(target, 'w', encoding='utf-8') as dst:\n"
              "        dst.write(src.read())\n"
              "    try:\n"
              "        m = imp()\n"
              "        print(n, 'ok', m.rt_int_i64(3))\n"
              "    except ImportError as e:\n"
              "        print(n, type(e).__name__, e.name, '|', e)\n")
    proc = kit.java(["py"], class_path=[kit.compile(source)], env={"PYJVM_EXT_PATH": str(tree), "PYJVM_NATIVE_TRACE": "1"})
    lines = ok(proc)
    by = {line.split(" ", 1)[0]: line for line in lines}
    pre = f"ImportError {MODULE} | extension module '{MODULE}'"
    assert by["mismatch"].startswith("mismatch " + pre + ": the library "), by["mismatch"]
    assert by["mismatch"].endswith("does not match its descriptor (function rt_none signature: '(y:obj)->obj!' in the "
                                   "descriptor, '(x:obj)->obj!' in the library)"), by["mismatch"]
    assert by["version"].endswith("(version: '9.9.9' in the descriptor, '0.1.0' in the library)"), by["version"]
    assert by["base"].endswith("(exception AbiFixError base: 'TypeError' in the descriptor, 'ValueError' in the library)"), by["base"]
    assert by["abi"] == f"abi {pre} was built for pyJVM extension ABI 0.2; this runtime provides 0.1"
    assert by["tag"] == f"tag {pre} has no library for {kit.tag} (it has: {other})"
    assert by["truncated"].startswith(f"truncated ImportError {MODULE} | bad extension descriptor "), by["truncated"]
    assert by["good"] == "good ok 3"
    opened = [line for line in proc.stderr.splitlines() if "opened" in line and MODULE in line]
    assert len(opened) == 1, proc.stderr


@pytest.mark.parametrize("mode, cause", [("error", "RuntimeError: pyjvm_abifix: initialisation failed on request"),
                                         ("silent", None)])
def test_init_failure(kit, mode, cause):
    source = ("def imp():\n"
              "    import pyjvm_abifix\n"
              "for i in range(2):\n"
              "    try:\n"
              "        imp()\n"
              "        print('imported')\n"
              "    except ImportError as e:\n"
              "        c = e.__cause__\n"
              "        print(type(e).__name__, e.name, '|', e, '|', None if c is None else type(c).__name__ + ': ' + str(c))\n")
    proc = kit.run(source, env={"PYJVM_ABIFIX_FAIL_INIT": mode})
    lines = ok(proc)
    text = f"ImportError {MODULE} | initialisation of extension module '{MODULE}' failed"
    if cause is None:
        text += " (no error was set) | None"
    else:
        text += " | " + cause
    assert lines == [text, text]
    assert probe_lines(proc)["init_calls"] == "1"


def test_init_success_with_an_error_set(kit):
    source = ("def imp():\n"
              "    import pyjvm_abifix\n"
              "for i in range(2):\n"
              "    try:\n"
              "        imp()\n"
              "        print('imported')\n"
              "    except SystemError as e:\n"
              "        c = e.__cause__\n"
              "        print(type(e).__name__, '|', e, '|', type(c).__name__ + ': ' + str(c))\n")
    proc = kit.run(source, env={"PYJVM_ABIFIX_FAIL_INIT": "pending"})
    text = (f"SystemError | initialization of {MODULE} raised unreported exception | "
            "RuntimeError: pyjvm_abifix: an error left pending on request")
    assert ok(proc) == [text, text]
    assert init_calls(proc) == ["1"]


def test_unreadable_table(kit):
    source = ("def imp():\n"
              "    import pyjvm_abifix\n"
              "try:\n"
              "    imp()\n"
              "except ImportError as e:\n"
              "    c = e.__cause__\n"
              "    print(type(e).__name__, e.name, '|', e, '|', type(c).__name__, '|', c)\n")
    lines = ok(kit.run(source, env={"PYJVM_ABIFIX_FAIL_INIT": "misaligned"}))
    assert len(lines) == 1, lines
    head, text, cause_type, cause = lines[0].split(" | ")
    assert head == f"ImportError {MODULE}"
    assert text.startswith(f"extension module '{MODULE}': cannot read the module table of the library "), text
    assert cause_type == "SystemError" and cause.startswith("java.lang.IllegalArgumentException: "), lines


# ---- results, memory faults, strings ----------------------------------------------------------------------------------------

def test_status_zero_without_a_result(kit):
    source = ("import pyjvm_abifix as m\n"
              "print(m.no_result_obj(), m.no_result_opt())\n"
              "try:\n"
              "    m.no_result_i64()\n"
              "except SystemError as e:\n"
              "    print(type(e).__name__, e)\n")
    assert ok(kit.run(source)) == ["None None",
                                   f"SystemError extension function {MODULE}.no_result_i64 returned no value for a result of type i64"]


def test_memory_fault_is_a_system_error(kit):
    source = ("import pyjvm_abifix as m\n"
              "try:\n"
              "    m.misaligned_out('abc')\n"
              "except Exception as e:\n"
              "    print(type(e).__name__, '|', e)\n")
    lines = ok(kit.run(source))
    # the text after the class is the JDK's own (an alignment complaint); before ExtAbi wrapped its memory access this
    # surfaced as a TypeError (the runtime's mapping of IllegalArgumentException)
    assert len(lines) == 1 and lines[0].startswith("SystemError | java.lang.IllegalArgumentException: "), lines
    assert "align" in lines[0].lower(), lines


def test_str_new_refuses_bad_utf8(kit):
    source = ("import pyjvm_abifix as m\n"
              "try:\n"
              "    m.str_bad_utf8()\n"
              "except UnicodeDecodeError as e:\n"
              "    print(type(e).__name__, '|', e)\n")
    expected = "UnicodeDecodeError | " + str(_decode_error(b"a\xffb"))
    assert ok(kit.run(source)) == [expected]


def _decode_error(data: bytes) -> UnicodeDecodeError:
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as e:
        return e
    raise AssertionError("decoded")


# ---- concurrency and the finder's caches --------------------------------------------------------------------------------

RACE = '''import threading, importlib
barrier = threading.Barrier(2)
got = {}
def static():
    barrier.wait()
    import pyjvm_abifix
    got["static"] = pyjvm_abifix
def dynamic():
    barrier.wait()
    got["dynamic"] = importlib.import_module("pyjvm_abifix")
threads = [threading.Thread(target=static), threading.Thread(target=dynamic)]
for t in threads:
    t.start()
for t in threads:
    t.join()
s, d = got["static"], got["dynamic"]
print(s is d, s.AbiFixError is d.AbiFixError, s.rt_int_i64(5), d.rt_int_i64(6))
'''


def test_static_and_dynamic_imports_race(kit):
    for _ in range(4):
        proc = kit.run(RACE)
        assert ok(proc) == ["True True 5 6"]
        assert init_calls(proc) == ["1"], proc.stderr[-2000:]
        assert probe_lines(proc)["libraries"] == "1"
    kit.no_crash_files()


def test_two_extensions_load_concurrently(kit):
    source = ('import threading, importlib\n'
              'barrier = threading.Barrier(2)\n'
              'got = {}\n'
              'def load(name):\n'
              '    barrier.wait()\n'
              '    got[name] = importlib.import_module(name)\n'
              f'threads = [threading.Thread(target=load, args=(n,)) for n in ("{MODULE}", "{MODULE2}")]\n'
              'for t in threads:\n'
              '    t.start()\n'
              'for t in threads:\n'
              '    t.join()\n'
              f'a, b = got["{MODULE}"], got["{MODULE2}"]\n'
              'print(a.__name__, b.__name__, a.rt_int_i64(1), b.rt_int_i64(2), b.type_of(b))\n')
    ext = os.pathsep.join([str(kit.tree), str(kit.tree2)])
    for _ in range(3):
        proc = kit.run(source, route="none", ext=False, env={"PYJVM_EXT_PATH": ext})
        assert ok(proc) == [f"{MODULE} {MODULE2} 1 2 module"]
        assert probe_lines(proc)["libraries"] == "2"
        assert init_calls(proc) == ["1", "1"], proc.stderr[-2000:]
    kit.no_crash_files()


def test_finder_invalidate_caches_sees_a_new_layout(kit):
    staged = layout.write_layout(kit.base / "late-staged", kit.descriptor, {kit.tag: kit.lib})
    late = kit.base / "late"
    late.mkdir()
    source = ('import os, sys, importlib\n'
              'finder = [f for f in sys.meta_path if type(f).__name__ == "ExtensionFinder"][0]\n'
              'def attempt():\n'
              '    try:\n'
              f'        return importlib.import_module("{MODULE}").rt_int_i64(4)\n'
              '    except ModuleNotFoundError as e:\n'
              '        return type(e).__name__\n'
              'print(attempt())\n'
              f'os.rename({str(Path(staged) / "META-INF")!r}, {str(late / "META-INF")!r})\n'
              'print(attempt())\n'
              'finder.invalidate_caches()\n'
              'print(attempt())\n')
    proc = kit.run(source, route="none", ext=False, env={"PYJVM_EXT_PATH": str(late)})
    assert ok(proc) == ["ModuleNotFoundError", "ModuleNotFoundError", "4"]


# ---- the probe -------------------------------------------------------------------------------------------------------------

STRESS = r'''
import threading
import pyjvm_abifix as m

class O:
    pass
o = O()
CALLS = [
    lambda: m.rt_none(1), lambda: m.rt_bool(0), lambda: m.rt_int_i64(-5), lambda: m.rt_int_u64(2**64 - 1),
    lambda: m.rt_float(1.5), lambda: m.rt_str("h\xe9llo"), lambda: m.rt_bytes(b"abc"), lambda: m.type_of(o),
    lambda: m.repr_str(3), lambda: m.attr_set(o, "x", 1), lambda: m.attr_get(o, "x"), lambda: m.call1(abs, -1),
    lambda: m.seq_len("abc"), lambda: m.seq_item([1, 2], 1), lambda: m.make_list((1, 2, 3)), lambda: m.make_tuple([1, 2]),
    lambda: m.truth([]), lambda: m.dup_drop(o), lambda: (m.global_roundtrip(o), m.global_roundtrip(None)),
    lambda: m.stash(o, None), lambda: m.use_stashed("type"), lambda: m.raise_kind(4, "x"), lambda: m.raise_os(22, 2, "x"),
    lambda: m.raise_object(KeyError("k")), lambda: m.fetch_and_reraise(int, "x"), lambda: m.fail_silently(),
    lambda: m.ok_with_error(), lambda: m.raise_own("x"), lambda: m.typed_args(1, "b", flag=True),
    lambda: m.rt_int_i64("bad"), lambda: m.attr_get(o, "missing"),
]
errors = []

def run(n):
    done = 0
    for f in CALLS:
        for _ in range(n):
            try:
                f()
            except Exception:
                pass
            done += 1
    return done

print("single", run(10000))
counts = []
def worker():
    try:
        counts.append(run(5000))
    except BaseException as e:
        errors.append(repr(e))
threads = [threading.Thread(target=worker) for _ in range(8)]
for t in threads:
    t.start()
for t in threads:
    t.join()
print("threads", sorted(counts), errors)
'''


def test_stress_releases_everything(kit):
    proc = kit.run(STRESS, env={"PYJVM_NATIVE_TRACE": "1"}, timeout=1200)
    lines = ok(proc)
    n = STRESS.count("lambda:")
    assert lines[0] == f"single {n * 10000}"
    assert lines[1] == f"threads {[n * 5000] * 8} []"
    info = probe_lines(proc)
    assert (info["frames"], info["globals"], info["init_calls"]) == ("0", "0", "1"), proc.stderr[-3000:]
    assert int(info["upcalls"]) > n * 10000
    opened = [line for line in proc.stderr.splitlines() if "opened" in line and MODULE in line]
    assert len(opened) == 1, proc.stderr[-3000:]
    kit.no_crash_files()


def test_every_entry_outside_a_call(kit):
    lines = ok(kit.java(["outside"]))
    assert lines[-1] == "frames 0"
    entries = lines[:-1]
    assert [line.split(" ", 1)[0] for line in entries] == list(abi.API_ENTRIES)
    for line in entries:
        name, result, text = line.split(" ", 2)
        assert text == OUTSIDE, line
        expected = {"err_set": "void", "err_set_os": "void", "err_clear": "void", "handle_drop": "void", "global_drop": "void",
                    "err_occurred": "1"}.get(name)
        if expected is None:
            expected = "-1" if name in ("err_set_object", "int_as_i64", "int_as_u64", "float_as_f64", "is_true", "str_as_utf8",
                                        "bytes_as", "type_name", "setattr", "len", "list_append") else "0"
        assert result == expected, line
    kit.no_crash_files()


def test_every_handle_entry_refuses_stale_handles(kit):
    lines = ok(kit.java(["stale"]))
    assert lines[-2:] == ["frames 0", "globals 0"]
    entries = lines[:-2]
    handle_entries = ["err_set_object", "handle_dup", "handle_drop", "global_new", "global_drop", "int_as_i64", "int_as_u64",
                      "float_as_f64", "is_true", "str_as_utf8", "bytes_as", "type_name", "repr_of", "str_of", "getattr",
                      "setattr", "call", "len", "getitem_index", "list_append"]
    assert [line.split(" ", 1)[0] for line in entries] == [n for n in handle_entries for _ in range(3)]
    for line in entries:
        name, case, result, text = line.split(" ", 3)
        assert text == STALE, line
        assert result in ("0", "-1", "void"), line
