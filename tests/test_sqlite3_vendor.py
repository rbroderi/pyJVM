# SPDX-License-Identifier: GPL-3.0-or-later
"""The vendored SQLite (plan N6 ticket 3): the pinned source, tools/vendor_sqlite.py (locate / build / install), the
build_runtime notice and the runtime build key. Tests that compile skip cleanly when the host has no C compiler."""
from __future__ import annotations

import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "third_party" / "sqlite"


def _vendor():
    mod = sys.modules.get("vendor_sqlite")     # the module build_runtime and build_key load, so patches reach them
    if mod is None:
        spec = importlib.util.spec_from_file_location("vendor_sqlite", ROOT / "tools" / "vendor_sqlite.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["vendor_sqlite"] = mod
        spec.loader.exec_module(mod)
    return mod


def _native_build():
    mod = sys.modules.get("native_build")      # the module build_key loads, so the stub in the build_key test reaches it
    if mod is None:
        spec = importlib.util.spec_from_file_location("native_build", ROOT / "tools" / "native_build.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["native_build"] = mod
        spec.loader.exec_module(mod)
    return mod


def _without_ctypes_helper(monkeypatch):
    """build_runtime and build_key also install / hash the _ctypes helper (tools/native_build.py); the SQLite tests
    stub it, so they run no cargo and native/ holds only what SQLite put there."""
    native = _native_build()
    monkeypatch.setattr(native, "key_material", lambda crate: b"crate " + crate.encode() + b"\nstate: stub\n")
    monkeypatch.setattr(native, "install", lambda crate, output_dir: None)


vs = _vendor()
needs_compiler = pytest.mark.skipif(vs.host() is None or vs.find_compiler() is None,
                                    reason="no C compiler on this host (or unsupported host)")
PLAN_OPTIONS = ("SQLITE_ENABLE_DBSTAT_VTAB", "SQLITE_ENABLE_FTS3", "SQLITE_ENABLE_FTS3_PARENTHESIS", "SQLITE_ENABLE_FTS4",
                "SQLITE_ENABLE_FTS5", "SQLITE_ENABLE_GEOPOLY", "SQLITE_ENABLE_MATH_FUNCTIONS",
                "SQLITE_ENABLE_PERCENTILE", "SQLITE_ENABLE_RTREE", "SQLITE_THREADSAFE=1", "SQLITE_OMIT_AUTOINIT")


def _version_fields() -> dict[str, str]:
    fields = {}
    for line in (SRC / "VERSION").read_text(encoding="utf-8").splitlines():
        name, sep, value = line.partition(": ")
        if sep and not line.startswith(" "):
            fields[name] = value.strip()
    return fields


def _fake_compiler(version="cc 1.0"):
    return vs.Compiler("cc", Path("/nonexistent/cc"), version)


def test_source_is_the_pinned_release():
    fields = _version_fields()
    assert fields["release"] == "3.53.1"
    assert fields["archive"] == "sqlite-amalgamation-3530100.zip"
    for name in ("sqlite3.c", "sqlite3.h"):
        body = (SRC / name).read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(body).hexdigest() == fields[f"{name}-sha256"], name
        assert f'#define SQLITE_SOURCE_ID      "{fields["source-id"]}"'.encode() in body, name
        assert b'#define SQLITE_VERSION        "3.53.1"' in body, name
    assert sorted(p.name for p in SRC.iterdir()) == [".gitattributes", "README", "VERSION", "sqlite3.c", "sqlite3.h"]
    assert vs.release() == "3.53.1"


def test_option_list_is_the_plans():
    assert vs.OPTIONS == PLAN_OPTIONS
    readme = (SRC / "README").read_text(encoding="utf-8")
    assert re.findall(r"^    (SQLITE_\S+)$", readme, re.M) == list(PLAN_OPTIONS)


def test_public_domain_text_is_quoted_from_the_source():
    blessing = ("The author disclaims copyright to this source code.  In place of\n"
                "a legal notice, here is a blessing:\n\n"
                "   May you do good and not evil.\n"
                "   May you find forgiveness for yourself and forgive others.\n"
                "   May you share freely, never taking more than you give.\n")
    source = (SRC / "sqlite3.c").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "\n".join(("** " + ln if ln else "**") for ln in blessing.rstrip("\n").split("\n")) in source
    for path in (ROOT / "THIRD_PARTY_LICENSES", SRC / "README"):
        text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        indented = "\n".join(("    " + ln if ln else "") for ln in blessing.rstrip("\n").split("\n"))
        assert indented in text, path


def test_licence_entry_names_the_release_and_hash():
    text = (ROOT / "THIRD_PARTY_LICENSES").read_text(encoding="utf-8")
    fields = _version_fields()
    for needle in ("SQLite", fields["release"], fields["archive"], fields["archive-sha3-256"], fields["source-id"],
                   "not stored in this repository", *PLAN_OPTIONS):
        assert needle in text, needle


def test_cache_key_follows_sources_options_and_compiler(tmp_path, monkeypatch):
    for name in ("sqlite3.c", "sqlite3.h"):
        (tmp_path / name).write_bytes(b"int x;\n")
    base = vs.cache_key(_fake_compiler(), tmp_path)
    assert vs.cache_key(_fake_compiler("cc 2.0"), tmp_path) != base
    (tmp_path / "sqlite3.c").write_bytes(b"int x;\r\n")          # a CRLF checkout builds the same library
    assert vs.cache_key(_fake_compiler(), tmp_path) == base
    (tmp_path / "sqlite3.c").write_bytes(b"int y;\n")
    assert vs.cache_key(_fake_compiler(), tmp_path) != base
    (tmp_path / "sqlite3.c").write_bytes(b"int x;\n")
    monkeypatch.setattr(vs, "OPTIONS", vs.OPTIONS[:-1])
    assert vs.cache_key(_fake_compiler(), tmp_path) != base


def test_build_key_follows_version_and_options(tmp_path, monkeypatch):
    from pyjvm315.selfhost import build_key

    def no_build():
        raise AssertionError("build_key compiled")

    def stub_patches():                 # nothing is compiled, and nothing lands in the user's cache
        monkeypatch.setenv(vs.CACHE_ENV, str(tmp_path / "cache"))
        monkeypatch.setattr(vs, "library_state", lambda: "built: stub")
        monkeypatch.setattr(vs, "build", no_build)
        _without_ctypes_helper(monkeypatch)   # build_key also hashes the _ctypes helper's state: no cargo run here
    stub_patches()
    base = build_key()
    monkeypatch.setattr(vs, "OPTIONS", vs.OPTIONS + ("SQLITE_EXTRA",))
    assert build_key() != base
    monkeypatch.undo()
    stub_patches()
    assert build_key() == base
    monkeypatch.setattr(vs, "library_state", lambda: "failed: stub")
    assert build_key() != base
    monkeypatch.setattr(vs, "library_state", lambda: "built: stub")
    (tmp_path / "VERSION").write_bytes((SRC / "VERSION").read_bytes().replace(b"3.53.1", b"3.53.2"))
    monkeypatch.setenv(vs.SOURCE_ENV, str(tmp_path))
    assert build_key() != base


def test_command_is_a_list_with_the_plan_flags():
    cc = vs._command(_fake_compiler(), Path("/src"), "libpyjvm_sqlite3.so")
    assert cc[1:8] == ["-O2", "-fPIC", "-shared", "-fvisibility=hidden",
                       '-DSQLITE_API=__attribute__((visibility("default")))', "-Wl,-Bsymbolic",
                       "-Wl,-soname,libpyjvm_sqlite3.so"]
    assert cc[8:19] == ["-D" + o for o in PLAN_OPTIONS]
    assert cc[-5:] == ["-o", "libpyjvm_sqlite3.so", "-lm", "-ldl", "-lpthread"]
    msvc = vs._command(vs.Compiler("msvc", Path("cl.exe"), "cl 19"), Path("/src"), "pyjvm_sqlite3.dll")
    assert msvc[1:6] == ["/nologo", "/O2", "/LD", "/MD", "/DSQLITE_API=__declspec(dllexport)"]
    assert msvc[6:17] == ["/D" + o for o in PLAN_OPTIONS]
    assert msvc[-1] == "/Fe:pyjvm_sqlite3.dll"


def test_no_source_gives_the_notice(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(vs.SOURCE_ENV, str(tmp_path / "hidden"))
    monkeypatch.setenv(vs.CACHE_ENV, str(tmp_path / "cache"))
    assert vs.locate() is None
    reason = vs.install(tmp_path / "out")
    assert reason == f"no source in {tmp_path / 'hidden'}"
    assert not (tmp_path / "out").exists() and not (tmp_path / "cache").exists()
    assert vs.main(["install", str(tmp_path / "out")]) == 1
    assert capsys.readouterr().err == (f"pyjvm: vendored SQLite not built (no source in {tmp_path / 'hidden'}); "
                                       "import _sqlite3 will fail unless PYJVM_SQLITE3 is set\n")


def test_no_compiler_gives_the_notice(tmp_path, monkeypatch):
    if vs.host() is None:
        pytest.skip("unsupported host")
    monkeypatch.setattr(vs, "find_compiler", lambda: None)
    monkeypatch.setenv(vs.CACHE_ENV, str(tmp_path / "cache"))
    assert vs.locate() is None
    assert vs.install(tmp_path / "out") == "no C compiler found"
    assert not (tmp_path / "out").exists() and not (tmp_path / "cache").exists()


def test_build_runtime_prints_one_notice_line_without_source(tmp_path, monkeypatch, capsys):
    from pyjvm315.cli import build_runtime
    _without_ctypes_helper(monkeypatch)
    monkeypatch.setenv(vs.SOURCE_ENV, str(tmp_path / "hidden"))
    build_runtime(tmp_path / "rt")
    err = capsys.readouterr().err
    assert err == (f"pyjvm: vendored SQLite not built (no source in {tmp_path / 'hidden'}); "
                   "import _sqlite3 will fail unless PYJVM_SQLITE3 is set\n")
    assert (tmp_path / "rt" / "pyjvm315" / "runtime" / "PyRuntime.class").is_file()
    assert not (tmp_path / "rt" / "pyjvm315" / "runtime" / "native").exists()


@needs_compiler
def test_fresh_build_then_reuse(tmp_path, monkeypatch):
    monkeypatch.setenv(vs.CACHE_ENV, str(tmp_path / "cache"))
    before = sorted((p.name, p.stat().st_size) for p in SRC.iterdir())
    assert vs.locate() is None
    lib = vs.build()
    assert lib.is_file() and lib.stat().st_size > 500_000
    assert lib.parent.parent == tmp_path / "cache"
    assert re.fullmatch(r"sqlite-3\.53\.1-[0-9a-f]{12}", lib.parent.name)
    assert sorted(p.name for p in lib.parent.iterdir()) == ["BUILD.txt", lib.name]
    assert [p.name for p in (tmp_path / "cache").iterdir()] == [lib.parent.name]      # no scratch left behind
    assert vs.locate() == lib
    assert sorted((p.name, p.stat().st_size) for p in SRC.iterdir()) == before     # nothing written in the tree

    def no_compile(*args, **kwargs):
        raise AssertionError("compiled again")
    monkeypatch.setattr(vs, "_command", no_compile)
    assert vs.build() == lib
    assert vs.install(tmp_path / "out") is None
    os_name, arch = vs.host()
    copied = tmp_path / "out" / "pyjvm315" / "runtime" / "native" / f"{os_name}-{arch}" / lib.name
    assert copied.read_bytes() == lib.read_bytes()
    assert lib.name == ("pyjvm_sqlite3.dll" if os_name == "windows" else "libpyjvm_sqlite3.so")

    def no_copy(*args, **kwargs):
        raise AssertionError("copied again")
    monkeypatch.setattr(vs.shutil, "copyfile", no_copy)
    assert vs.install(tmp_path / "out") is None                 # an identical copy is left alone
    copied.write_bytes(b"stale")

    def locked(*args, **kwargs):
        raise PermissionError(13, "in use")
    monkeypatch.setattr(vs.shutil, "copyfile", locked)
    assert vs.install(tmp_path / "out") == (f"cannot copy the library to {copied} (PermissionError: [Errno 13] "
                                            "in use)")


def _failing_command(calls):
    def command(compiler, src, lib):
        calls.append(lib)
        return [sys.executable, "-c", "raise SystemExit(3)"]
    return command


@needs_compiler
def test_failed_build_is_remembered(tmp_path, monkeypatch):
    monkeypatch.setenv(vs.CACHE_ENV, str(tmp_path / "cache"))
    monkeypatch.setattr(vs, "_FAILED", {})
    calls = []
    monkeypatch.setattr(vs, "_command", _failing_command(calls))
    stale = tmp_path / "cache" / ".sqlite-0-killed.1.tmp"
    stale.mkdir(parents=True)
    os.utime(stale, (0, 0))
    for _ in range(3):
        with pytest.raises(vs.VendorError, match=r"^compile failed \(exit 3\)$") as info:
            vs.build()
        assert not isinstance(info.value, vs.Unavailable)
    assert len(calls) == 1
    assert vs.install(tmp_path / "out") == "compile failed (exit 3)"
    assert len(calls) == 1 and not (tmp_path / "out").exists()
    assert list((tmp_path / "cache").iterdir()) == []            # the stale scratch is gone, nothing published


@needs_compiler
def test_runtime_built_after_a_failed_library_build_is_not_reused(tmp_path, monkeypatch, capsys):
    from pyjvm315.selfhost import cached_build
    _without_ctypes_helper(monkeypatch)
    monkeypatch.setenv(vs.CACHE_ENV, str(tmp_path / "native"))
    monkeypatch.setattr(vs, "_FAILED", {})
    real_command = vs._command
    calls = []
    monkeypatch.setattr(vs, "_command", _failing_command(calls))
    first, _ = cached_build(tmp_path / "bc")
    assert "vendored SQLite not built (compile failed (exit 3))" in capsys.readouterr().err
    vs._FAILED.clear()                                           # as in a new process: the build is retried once
    second, _ = cached_build(tmp_path / "bc")
    assert first == second and len(calls) == 2                   # the failing machine reuses one runtime
    assert not (first / "pyjvm315" / "runtime" / "native").exists()
    assert sorted(p.name for p in (tmp_path / "bc").iterdir()) == [first.name]
    monkeypatch.setattr(vs, "_command", real_command)
    vs._FAILED.clear()
    third, _ = cached_build(tmp_path / "bc")
    assert third not in (first, second)
    os_name, arch = vs.host()
    assert (third / "pyjvm315" / "runtime" / "native" / f"{os_name}-{arch}" / vs.locate().name).is_file()
    assert cached_build(tmp_path / "bc")[0] == third                # and that one is reused


@needs_compiler
@pytest.mark.skipif(sys.platform != "linux" or not shutil.which("nm"), reason="Linux with nm only")
def test_linux_exports_only_the_sqlite3_api(tmp_path):
    lib = vs.build()                    # the default cache: built once, then reused
    out = subprocess.run(["nm", "-D", "--defined-only", str(lib)], capture_output=True, text=True, check=True,
                         timeout=60).stdout
    names = [ln.split()[-1] for ln in out.splitlines() if ln.strip()]
    assert len(names) > 250
    assert [n for n in names if not n.startswith("sqlite3_")] == []
