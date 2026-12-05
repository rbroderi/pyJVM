# SPDX-License-Identifier: GPL-3.0-or-later
"""How pyJVM loads the system ncursesw behind ``_curses`` (N6 curses plan 1.2 and 1.5, ticket 2; pyJVM only, no CPython
comparison; Linux only).

``import _curses`` loads ``libncursesw.so.6`` (then ``libtinfo.so.6``, which may be absent) and nothing earlier; the
failures are ImportErrors with ``name='_curses'`` that a second import repeats (never cached): the library is missing,
the data symbol ``LINES`` is missing (a reentrant build), ``curses_version()`` is below 6.1. Two system properties that
only this test sets replace the library set (``pyjvm.test.curses.lib``) and the version string
(``pyjvm.test.curses.version``). ``PYJVM_CURSES_TRACE=1`` prints one line naming the libraries. At load, when libc's
``LC_CTYPE`` is ``C`` or ``POSIX``, ``LC_ALL`` is unset or empty and ``PYTHONCOERCECLOCALE`` is not ``0``, ``LC_CTYPE``
alone becomes ``C.UTF-8`` (CPython's PEP 538 coercion); a Java harness reads libc's locale before and after the load.
A second harness drives ``PosixCursesArgs.group`` (the optional ``[y, x,]`` forms of tickets 3-6) against CPython's
``_curses.newwin`` texts, and a C function the library lacks (an error naming it, only for that function).

No child touches a terminal: stdin is /dev/null, stdout and stderr are pipes, each child runs in its own session with a
timeout, and importing ``_curses`` opens no terminal (no ``setupterm``, no ``initscr``). Files live in a temporary
directory removed at the end."""
from __future__ import annotations

import os
import platform
import re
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

pytestmark = pytest.mark.skipif(sys.platform != "linux" or platform.machine().lower() not in ("amd64", "x86_64"),
                                reason="the system ncursesw is bound on Linux x86-64 only")

MAPS = '''
def maps():
    with open("/proc/self/maps") as f:
        names = {line.split()[-1].rsplit("/", 1)[-1] for line in f if line.split()[-1].startswith("/")}
    return sorted(n.split(".so")[0] for n in names if n.startswith(("libncursesw", "libtinfo")))
'''

MAIN = MAPS + '''
for attempt in range(2):
    try:
        import _curses
    except ImportError as e:
        print("ImportError", repr(e.name), str(e))
    else:
        print("loaded", tuple(_curses.ncurses_version), len([n for n in vars(_curses) if n.startswith("KEY_")]))
        break
print("maps", maps())
'''

NO_IMPORT = MAPS + '''
import sys
print("builtin", "_curses" in sys.builtin_module_names, "_curses" in sys.modules, "maps", maps())
'''

REIMPORT = '''
import sys
import _curses as m1
del sys.modules["_curses"]
import _curses as m2
print("same", m1 is m2, m1.error is m2.error)
'''

# Reads libc's locale before and after PosixCursesNative.load() (which runs the locale step of plan 1.5 once).
HARNESS = '''
package pyjvm315.runtime;

import java.lang.foreign.*;
import java.lang.invoke.MethodHandle;

public final class PosixCursesLocaleHarness {
    private static final MethodHandle SETLOCALE = Linker.nativeLinker().downcallHandle(
        Linker.nativeLinker().defaultLookup().find("setlocale").orElseThrow(),
        FunctionDescriptor.of(ValueLayout.ADDRESS, ValueLayout.JAVA_INT, ValueLayout.ADDRESS));

    private static String query(int category) throws Throwable {
        MemorySegment p = (MemorySegment) SETLOCALE.invokeExact(category, MemorySegment.NULL);
        return p.address() == 0 ? "NULL" : p.reinterpret(4096).getString(0);
    }

    public static void main(String[] argv) throws Throwable {
        String ctype = query(0), numeric = query(1), collate = query(3);
        PosixCursesNative.load();
        PosixCursesNative.load();
        System.out.println("before " + ctype + " " + numeric + " " + collate);
        System.out.println("after " + query(0) + " " + query(1) + " " + query(3));
    }
}
'''

# The optional-group parser of PosixCursesArgs (the [y, x,] forms tickets 3-6 use) and the lazily resolved C functions.
# GROUP_ROWS: (Python literal of an argument tuple, the same values as Java expressions); the reference is CPython's
# _curses.newwin, whose clinic switch parses its arguments before the initscr check (no terminal is touched).
GROUP_ROWS = [
    ("()", ""), ("(1,)", "1L"), ("(1, 2, 3)", "1L, 2L, 3L"), ("(1, 2, 3, 4, 5)", "1L, 2L, 3L, 4L, 5L"),
    ("('a', 1)", '"a", 1L'), ("(1.5, 1)", "1.5, 1L"), ("(1, None)", "1L, null"), ("(2**31, 1)", "2147483648L, 1L"),
    ("(-2**31 - 1, 1)", "-2147483649L, 1L"), ("(2**63, 1)", 'new java.math.BigInteger("9223372036854775808"), 1L'),
    ("(1, 2, 3, 'x')", '1L, 2L, 3L, "x"'), ("(True, 1)", "Boolean.TRUE, 1L"), ("(1, 1)", "1L, 1L"),
    ("(1, 1, 1, 1)", "1L, 1L, 1L, 1L"),
]

GROUP_REF = '''
import _curses
for r in %r:
    try:
        _curses.newwin(*eval(r))
    except _curses.error:
        print(r, "-> parsed")
    except BaseException as e:
        print(r, "!!", type(e).__name__, e)
''' % ([r for r, _ in GROUP_ROWS],)

ARGS_HARNESS = '''
package pyjvm315.runtime;

import java.lang.foreign.FunctionDescriptor;
import java.util.Arrays;
import java.util.List;

public final class PosixCursesArgsHarness {
    interface Body { Object run(); }

    static void row(String label, Body b) {
        try {
            Object r = b.run();
            System.out.println(label + " -> " + r);
        } catch (PyException e) {
            System.out.println(label + " !! " + e.typeName + " " + e.getMessage());
        }
    }

    static String newwin(List<Object> args) {
        PosixCursesArgs.Group g = PosixCursesArgs.group(args, PosixCursesArgs.requires("_curses.newwin", 2, 4).getMessage(),
                                                        "ii:newwin", "iiii:newwin");
        return "parsed";
    }

    public static void main(String[] argv) {
        PosixCursesModule.create();
%s
        row("form", () -> {
            PosixCursesArgs.Group g = PosixCursesArgs.group(Arrays.asList(5L, 6L, "c", 7L), "x requires 1 to 4 arguments",
                                                            "O:addch", "Ol:addch", "iiO:addch", "iiOl:addch");
            return g.form() + " " + Arrays.asList(g.values());
        });
        row("form 1", () -> {
            PosixCursesArgs.Group g = PosixCursesArgs.group(Arrays.asList("c", 7L), "x", "O:addch", "Ol:addch", "iiO:addch");
            return g.form() + " " + Arrays.asList(g.values());
        });
        row("hand-written text", () -> PosixCursesArgs.group(Arrays.asList(), "instr requires 0 or 3 arguments", "iii:instr"));
        row("semicolon form", () -> Arrays.asList(PosixCursesArgs.group(Arrays.asList(1L, 2L, 3L, 4L), "chgat requires 1 to 4 arguments",
            "l;attr", "il;int,attr", "iil;int,int,attr", "iiil;int,int,n,attr").values()));
        row("semicolon int error", () -> PosixCursesArgs.group(Arrays.asList("a"), "t", "l;attr"));
        row("semicolon count", () -> PosixCursesArgs.parseTuple(Arrays.asList(1L), "ii;int,int"));
        row("semicolon count too many", () -> PosixCursesArgs.parseTuple(Arrays.asList(1L, 2L, 3L), "ii;int,int"));
        row("semicolon bytes from int", () -> PosixCursesArgs.parseTuple(Arrays.asList(5L), "y;expected bytes"));
        row("semicolon bytes from bytearray", () -> PosixCursesArgs.parseTuple(Arrays.asList(new PyByteArray(new byte[]{120})), "y;expected bytes"));
        row("semicolon bytes with NUL", () -> PosixCursesArgs.parseTuple(Arrays.asList(new PyBytes(new byte[]{97, 0})), "y;expected bytes"));
        row("semicolon bytes", () -> new String((byte[]) PosixCursesArgs.parseTuple(Arrays.asList(new PyBytes(new byte[]{111, 107})), "y;expected bytes")[0]));
        row("missing symbol", () -> new PosixCursesNative.Fn("pyjvm_no_such_symbol", FunctionDescriptor.ofVoid()).get());
        row("missing symbol again", () -> new PosixCursesNative.Fn("pyjvm_no_such_symbol", FunctionDescriptor.ofVoid()).get());
        row("present symbol", () -> new PosixCursesNative.Fn("tigetnum", FunctionDescriptor.ofVoid()).get() != null);
    }
}
''' % "\n".join(f'        row("{r}", () -> newwin(Arrays.asList({j})));' for r, j in GROUP_ROWS)

ARGS_FIXED = [
    "form -> 3 [5, 6, c, 7]",
    "form 1 -> 1 [c, 7]",
    "hand-written text !! TypeError instr requires 0 or 3 arguments",
    "semicolon form -> [1, 2, 3, 4]",
    "semicolon int error !! TypeError 'str' object cannot be interpreted as an integer",
    # the ';message' rows are derived from getargs.c (vgetargs1's count check sets TypeError(message); seterror returns
    # early when the unit already set an error): the reference builds have no _testcapi, and no ';' format of _curses
    # is reachable without a screen
    "semicolon count !! TypeError int,int",
    "semicolon count too many !! TypeError int,int",
    "semicolon bytes from int !! TypeError a bytes-like object is required, not 'int'",
    "semicolon bytes from bytearray !! TypeError expected bytes",
    "semicolon bytes with NUL !! ValueError embedded null byte",
    "semicolon bytes -> ok",
    "missing symbol !! error _curses: symbol pyjvm_no_such_symbol not found in libncursesw.so.6",
    "missing symbol again !! error _curses: symbol pyjvm_no_such_symbol not found in libncursesw.so.6",
    "present symbol -> true",
]

LOCALE_KEYS = ("LANG", "LANGUAGE", "LC_ALL", "LC_CTYPE", "LC_NUMERIC", "LC_COLLATE", "LC_MESSAGES", "PYTHONCOERCECLOCALE")
CLEAN_KEYS = ("PYJVM_CURSES_TRACE", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "TERMINFO", "TERMINFO_DIRS")
TRACE = re.compile(r"pyjvm: _curses libraries (\S+) (.+) tinfo=(yes|no)")


@pytest.fixture(scope="module")
def kit():
    """The runtime, the self-hosted compiler and the compiled programs, in a temporary directory."""
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-loader-") as td:
        root = Path(td)
        runtime = root / "runtime"
        build_runtime(runtime)
        selfhosted = build_selfhosted(root / "selfhosted")
        progs = {}
        for prog, text in (("main", MAIN), ("noimport", NO_IMPORT), ("reimport", REIMPORT)):
            src = root / f"{prog}.py"
            src.write_text(text, encoding="utf-8")
            out = root / "progs" / prog
            compile_file(src, out, "ConformanceMain")
            shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
            progs[prog] = out
        yield {"root": root, "runtime": runtime, "selfhosted": selfhosted, "progs": progs}


@pytest.fixture
def work():
    with tempfile.TemporaryDirectory(prefix="pyjvm-curses-run-") as td:
        yield Path(td)


def _env(extra: dict[str, str]) -> dict[str, str]:
    full = os.environ.copy()
    for key in CLEAN_KEYS:
        full.pop(key, None)
    full.update(extra)
    return full


def _run(kit, work: Path, extra: dict[str, str], prog: str = "main", java_opts: tuple[str, ...] = ()):
    full = _env(extra)
    full["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    full["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    full["PYTHONIOENCODING"] = "utf-8"
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-XX:ErrorFile=" + str(work / "hs_err_%p.log"), *java_opts,
           "-cp", str(kit["progs"][prog]) + os.pathsep + str(kit["selfhosted"]), "ConformanceMain"]
    r = subprocess.run(cmd, cwd=work, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                       env=full, timeout=300, start_new_session=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not list(work.glob("hs_err*")), "JVM crash log in " + str(work)
    return r


def _trace(stderr: str) -> list[str]:
    return [line for line in stderr.splitlines() if line.startswith("pyjvm: _curses ")]


def test_nothing_loads_before_import(kit, work):
    r = _run(kit, work, {}, prog="noimport", java_opts=("-Xlog:class+load:file=classload.log",))
    assert r.stdout.split() == ["builtin", "True", "False", "maps", "[]"], r.stdout
    log = (work / "classload.log").read_text(encoding="utf-8", errors="replace")
    assert "pyjvm315.runtime.ImportSupport " in log        # the log covers the runtime
    assert "pyjvm315.runtime.PosixCurses" not in log


def test_import_loads_the_system_library(kit, work):
    r = _run(kit, work, {}, java_opts=("-Xlog:class+load:file=classload.log",))
    lines = r.stdout.splitlines()
    m = re.fullmatch(r"loaded \((\d+), (\d+), (\d+)\) 156", lines[0])
    assert m and (int(m[1]), int(m[2])) >= (6, 1), r.stdout + r.stderr
    assert lines[1] == "maps ['libncursesw', 'libtinfo']", lines
    assert _trace(r.stderr) == []                          # no trace without PYJVM_CURSES_TRACE
    log = (work / "classload.log").read_text(encoding="utf-8", errors="replace")
    for name in ("PosixCursesNative", "PosixCursesModule", "PosixCursesConsts"):
        assert f"pyjvm315.runtime.{name} " in log


def test_trace_line(kit, work):
    r = _run(kit, work, {"PYJVM_CURSES_TRACE": "1"})
    assert r.stdout.startswith("loaded ("), r.stdout + r.stderr
    trace = _trace(r.stderr)
    assert len(trace) == 1, r.stderr
    m = TRACE.fullmatch(trace[0])
    assert m and m[1] == "libncursesw.so.6" and re.fullmatch(r"ncurses \d+\.\d+\.\d+", m[2]) and m[3] == "yes", trace
    print(trace[0])


def test_missing_library(kit, work):
    name = "libpyjvm-no-such-ncursesw.so.6"
    r = _run(kit, work, {"PYJVM_CURSES_TRACE": "1"}, java_opts=(f"-Dpyjvm.test.curses.lib={name}",))
    lines = r.stdout.splitlines()
    prefix = f"ImportError '_curses' _curses: cannot load {name} ("
    suffix = "); install the package that provides it (Debian/Ubuntu: libncursesw6)"
    assert lines[0].startswith(prefix) and lines[0].endswith(suffix), r.stdout + r.stderr
    assert lines[1] == lines[0]                            # not cached: the second import fails the same way
    assert lines[2] == "maps []"
    assert _trace(r.stderr) == []


def test_reentrant_build(kit, work):
    # libc has no data symbol LINES, as a reentrant ncurses build (--enable-reentrant) has none
    r = _run(kit, work, {"PYJVM_CURSES_TRACE": "1"}, java_opts=("-Dpyjvm.test.curses.lib=libc.so.6",))
    lines = r.stdout.splitlines()
    expected = ("ImportError '_curses' _curses: libc.so.6 has no data symbol LINES "
                "(a reentrant ncurses build, which pyJVM does not support)")
    assert lines[:2] == [expected] * 2, r.stdout + r.stderr
    assert lines[2] == "maps []"
    assert _trace(r.stderr) == []


def test_one_library_without_tinfo(kit, work):
    # the hook replaces the whole set: libncursesw alone, its symbols in libtinfo reached through it
    r = _run(kit, work, {"PYJVM_CURSES_TRACE": "1"}, java_opts=("-Dpyjvm.test.curses.lib=libncursesw.so.6",))
    assert r.stdout.startswith("loaded ("), r.stdout + r.stderr
    trace = _trace(r.stderr)
    assert len(trace) == 1 and TRACE.fullmatch(trace[0]) and trace[0].endswith(" tinfo=no"), trace
    assert trace[0].startswith("pyjvm: _curses libraries libncursesw.so.6 ncurses ")


@pytest.mark.parametrize("version, ok", [("ncurses 6.0.20150808", False), ("ncurses 5.9.20140118", False),
                                         ("garbage", False), ("ncurses 6.1.20180127", True), ("ncurses 7.0.1", True)])
def test_version_floor(kit, work, version, ok):
    r = _run(kit, work, {"PYJVM_CURSES_TRACE": "1"}, java_opts=(f"-Dpyjvm.test.curses.version={version}",))
    lines = r.stdout.splitlines()
    if ok:
        triple = tuple(int(x) for x in version.split()[1].split("."))
        assert lines[0] == f"loaded {triple} 156", r.stdout + r.stderr
        assert _trace(r.stderr) == [f"pyjvm: _curses libraries libncursesw.so.6 {version} tinfo=yes"]
    else:
        expected = f"ImportError '_curses' _curses: ncurses 6.1 or higher required (libncursesw.so.6 is {version})"
        assert lines[:2] == [expected] * 2, r.stdout + r.stderr
        assert _trace(r.stderr) == []


def test_reimport_gives_the_same_module(kit, work):
    r = _run(kit, work, {}, prog="reimport")
    assert r.stdout.splitlines() == ["same True True"], r.stdout + r.stderr


@pytest.fixture(scope="module")
def harness(kit):
    root = kit["root"]
    pkg = root / "harness" / "pyjvm315" / "runtime"
    pkg.mkdir(parents=True)
    srcs = []
    for name, text in (("PosixCursesLocaleHarness", HARNESS), ("PosixCursesArgsHarness", ARGS_HARNESS)):
        src = pkg / f"{name}.java"
        src.write_text(text, encoding="utf-8")
        srcs.append(str(src))
    classes = root / "harness-classes"
    subprocess.run(["javac", "-nowarn", "-cp", str(kit["runtime"]), "-d", str(classes), *srcs], check=True,
                   timeout=300, stdin=subprocess.DEVNULL)
    return classes


def test_group_parser_and_lazy_symbols(kit, harness, work):
    ref = subprocess.run([sys.executable, "-c", GROUP_REF], cwd=work, stdin=subprocess.DEVNULL, capture_output=True,
                         encoding="utf-8", timeout=120, start_new_session=True)
    assert ref.returncode == 0, ref.stdout + ref.stderr
    expected = ref.stdout.splitlines()
    assert len(expected) == len(GROUP_ROWS)
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-XX:ErrorFile=" + str(work / "hs_err_%p.log"),
           "-cp", str(harness) + os.pathsep + str(kit["runtime"]), "pyjvm315.runtime.PosixCursesArgsHarness"]
    r = subprocess.run(cmd, cwd=work, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                       env=_env({}), timeout=300, start_new_session=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.splitlines() == expected + ARGS_FIXED, r.stdout + r.stderr
    assert not list(work.glob("hs_err*"))


# (environment of the JVM child, expected LC_CTYPE before, expected LC_CTYPE after); LC_NUMERIC and LC_COLLATE never change
LOCALE_ROWS = [
    ({}, "C", "C.UTF-8"),                                  # LANG unset: the JVM is in the C locale, coerced
    ({"LANG": "C"}, "C", "C.UTF-8"),
    ({"LANG": "POSIX"}, "C", "C.UTF-8"),
    ({"LC_ALL": ""}, "C", "C.UTF-8"),                      # an empty LC_ALL counts as unset
    ({"LC_ALL": "C"}, "C", "C"),                           # LC_ALL set: left alone, as CPython does
    ({"PYTHONCOERCECLOCALE": "0"}, "C", "C"),              # coercion disabled
    ({"PYTHONCOERCECLOCALE": "1"}, "C", "C.UTF-8"),
    ({"LANG": "C.UTF-8"}, "C.UTF-8", "C.UTF-8"),           # already UTF-8: nothing to do
]


@pytest.mark.parametrize("extra, before, after", LOCALE_ROWS)
def test_locale_step(kit, harness, work, extra, before, after):
    # the other two categories (LC_NUMERIC, LC_COLLATE) are whatever the JVM's startup setlocale(LC_ALL, "") made them;
    # the step only ever changes LC_CTYPE
    rest = "C.UTF-8 C.UTF-8" if extra.get("LANG") == "C.UTF-8" else "C C"
    full = _env({})
    for key in LOCALE_KEYS:
        full.pop(key, None)
    full.update(extra)
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-XX:ErrorFile=" + str(work / "hs_err_%p.log"),
           "-cp", str(harness) + os.pathsep + str(kit["runtime"]), "pyjvm315.runtime.PosixCursesLocaleHarness"]
    r = subprocess.run(cmd, cwd=work, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                       env=full, timeout=300, start_new_session=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.splitlines() == [f"before {before} {rest}", f"after {after} {rest}"], (extra, r.stdout, r.stderr)
    assert not list(work.glob("hs_err*"))
