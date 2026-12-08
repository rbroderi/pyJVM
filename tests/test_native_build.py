# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/native_build.py: the rust/ workspace builds offline into a cache outside the repository, and the test
library loads. Tests that need cargo skip when it is missing, unless PYJVM_REQUIRE_RUST=1 (then they fail)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import native_build  # noqa: E402

CRATE = "pyjvm-testlib"
STEM = "pyjvm_testlib"
CALL = (
    "import ctypes, sys\n"
    "lib = ctypes.CDLL(sys.argv[1])\n"
    "lib.pyjvm_testlib_abi.restype = ctypes.c_uint32\n"
    "lib.pyjvm_testlib_add.argtypes = [ctypes.c_int32, ctypes.c_int32]\n"
    "lib.pyjvm_testlib_add.restype = ctypes.c_int32\n"
    "lib.pyjvm_testlib_bump.restype = ctypes.c_uint64\n"
    "print(lib.pyjvm_testlib_abi(), lib.pyjvm_testlib_add(2, 3), lib.pyjvm_testlib_bump(), lib.pyjvm_testlib_bump())\n"
)


def _need_cargo():
    if native_build.find_cargo() is None:
        if os.environ.get("PYJVM_REQUIRE_RUST") == "1":
            pytest.fail("PYJVM_REQUIRE_RUST=1 but no cargo was found")
        pytest.skip("no cargo found (set PYJVM_REQUIRE_RUST=1 to make this a failure)")


def _copy_workspace(dest: Path) -> Path:
    """Copy rust/ without its top-level target/ (build output). Only the top level: a vendored crate may have a
    source directory named target (cc has src/target), and cache_key counts it."""
    top = ROOT / "rust"
    shutil.copytree(top, dest, ignore=lambda d, names: ["target"] if Path(d) == top and "target" in names else [])
    return dest


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    _need_cargo()
    cache = tmp_path_factory.mktemp("native-cache")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv(native_build.CACHE_ENV, str(cache))
        mp.delenv(native_build.SOURCE_ENV, raising=False)
        repo_target = ROOT / "rust" / "target"
        existed = repo_target.exists()
        lib = native_build.build(CRATE)
        yield cache, lib, existed
        shutil.rmtree(cache, ignore_errors=True)


def test_platform_tag_and_file_name():
    tag = native_build.platform_tag()
    assert tag is None or tag in {"windows-x86_64", "linux-x86_64", "linux-aarch64", "macos-aarch64"}
    if sys.platform == "win32":
        assert native_build.lib_file(STEM) == "pyjvm_testlib.dll"
    elif sys.platform == "linux":
        assert native_build.lib_file(STEM) == "libpyjvm_testlib.so"


def test_build_then_locate_return_same_file(built, monkeypatch):
    cache, lib, _ = built
    monkeypatch.setenv(native_build.CACHE_ENV, str(cache))
    assert lib.is_file()
    assert lib.name == native_build.lib_file(STEM)
    assert lib.parent.parent == cache and lib.parent.name.startswith("rust-pyjvm-testlib-")
    assert native_build.locate(CRATE) == lib
    assert (lib.parent / "BUILD.txt").is_file()
    assert not [p for p in cache.iterdir() if p.name.endswith(".tmp")]


def test_library_loads_and_is_called(built):
    _, lib, _ = built
    r = subprocess.run([sys.executable, "-c", CALL, str(lib)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ["1", "5", "1", "2"]


def test_second_build_does_not_run_cargo(built, monkeypatch):
    cache, lib, _ = built
    monkeypatch.setenv(native_build.CACHE_ENV, str(cache))
    before = (lib.parent / "BUILD.txt").stat().st_mtime_ns

    def no_cargo(*args, **kwargs):
        raise AssertionError("cargo ran for a cached library")

    monkeypatch.setattr(native_build, "_cargo", no_cargo)
    assert native_build.build(CRATE) == lib
    assert (lib.parent / "BUILD.txt").stat().st_mtime_ns == before


def test_changed_source_gives_another_key_and_directory(built, tmp_path, monkeypatch):
    cache, lib, _ = built
    copy = _copy_workspace(tmp_path / "ws")
    monkeypatch.setenv(native_build.CACHE_ENV, str(cache))
    monkeypatch.setenv(native_build.SOURCE_ENV, str(copy))
    same = native_build.locate(CRATE)
    assert same == lib                          # an identical copy has the same key
    src = copy / "pyjvm-testlib" / "src" / "lib.rs"
    src.write_bytes(src.read_bytes() + b"\n")   # one changed byte
    assert native_build.locate(CRATE) is None
    other = native_build.build(CRATE)
    assert other.is_file() and other.parent != lib.parent and lib.is_file()
    assert not (copy / "target").exists()
    assert not [p for p in cache.iterdir() if p.name.endswith(".tmp")]


def test_key_covers_cargo_lock_and_ignores_line_endings(tmp_path):
    _need_cargo()
    copy = _copy_workspace(tmp_path / "ws")
    args = (CRATE, "rustc", "cargo", copy)
    base = native_build.cache_key(*args)
    lock = copy / "Cargo.lock"
    original = lock.read_bytes()
    lock.write_bytes(original.replace(b"\n", b"\r\n"))
    assert native_build.cache_key(*args) == base
    lock.write_bytes(original + b"# changed\n")
    assert native_build.cache_key(*args) != base
    lock.write_bytes(original)
    assert native_build.cache_key(CRATE, "rustc2", "cargo", copy) != base
    (copy / "target").mkdir()
    (copy / "target" / "junk.txt").write_text("x", encoding="utf-8")
    assert native_build.cache_key(*args) == base


def test_no_target_directory_in_repository(built):
    _, _, existed = built
    assert (ROOT / "rust" / "target").exists() == existed
    if not existed:
        out = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--ignored", "--", "rust/target"],
                             capture_output=True, text=True, timeout=60)
        assert out.stdout.strip() == ""


def test_unwritable_cache_root_is_a_message_not_a_traceback(tmp_path, monkeypatch, capsys):
    _need_cargo()
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv(native_build.CACHE_ENV, str(blocker))
    monkeypatch.delenv(native_build.SOURCE_ENV, raising=False)
    with pytest.raises(native_build.BuildError, match="cannot write the native build cache"):
        native_build.build(CRATE)
    assert native_build.main(["build", CRATE]) != 0
    err = capsys.readouterr().err
    assert "cannot write the native build cache" in err and "Traceback" not in err


def test_entry_without_its_library_is_rebuilt(tmp_path, monkeypatch):
    _need_cargo()
    monkeypatch.setenv(native_build.CACHE_ENV, str(tmp_path / "cache"))
    monkeypatch.delenv(native_build.SOURCE_ENV, raising=False)
    lib = native_build.build(CRATE)
    lib.unlink()
    assert (lib.parent / "BUILD.txt").is_file() and native_build.locate(CRATE) is None
    again = native_build.build(CRATE)
    assert again == lib and again.is_file() and (lib.parent / "BUILD.txt").is_file()
    assert not [p for p in (tmp_path / "cache").iterdir() if p.name.endswith(".tmp") or ".damaged-" in p.name]


def test_publish_never_removes_a_complete_entry(tmp_path):
    final = tmp_path / "rust-x-1"
    final.mkdir()
    (final / "lib.bin").write_bytes(b"winner")
    loser = tmp_path / ".scratch.tmp"
    loser.mkdir()
    (loser / "lib.bin").write_bytes(b"loser")
    native_build._publish(loser, final, "lib.bin")
    assert (final / "lib.bin").read_bytes() == b"winner"
    assert not loser.exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["rust-x-1"]


def test_publish_moves_a_damaged_entry_aside(tmp_path):
    final = tmp_path / "rust-x-1"
    final.mkdir()
    (final / "BUILD.txt").write_text("old", encoding="utf-8")
    fresh = tmp_path / ".scratch.tmp"
    fresh.mkdir()
    (fresh / "lib.bin").write_bytes(b"new")
    native_build._publish(fresh, final, "lib.bin")
    assert (final / "lib.bin").read_bytes() == b"new" and not (final / "BUILD.txt").exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["rust-x-1"]


def test_toolchain_versions_are_read_from_the_workspace_directory(monkeypatch):
    _need_cargo()
    seen = []
    real = native_build._run

    def spy(args, timeout, cwd=None):
        seen.append(cwd)
        return real(args, timeout, cwd=cwd)

    monkeypatch.setattr(native_build, "_run", spy)
    native_build._tools(ROOT / "rust")
    assert seen == [(ROOT / "rust").resolve()] * 2


def test_key_covers_build_environment(monkeypatch):
    for name in list(os.environ):
        if name.startswith("CARGO_BUILD_") or name in native_build._KEY_ENV:
            monkeypatch.delenv(name)
    args = (CRATE, "rustc", "cargo", ROOT / "rust")
    base = native_build.cache_key(*args)
    seen = {base}
    for name, value in (("RUSTFLAGS", "-Cdebuginfo=0"), ("CARGO_ENCODED_RUSTFLAGS", "-Cdebuginfo=0"),
                        ("RUSTC_WRAPPER", "wrapper"), ("RUSTC", "other-rustc"), ("CARGO_BUILD_JOBS", "1")):
        monkeypatch.setenv(name, value)
        key = native_build.cache_key(*args)
        assert key not in seen, name
        seen.add(key)
        monkeypatch.delenv(name)
    assert native_build.cache_key(*args) == base


def test_without_cargo_locate_is_none_and_build_unavailable(tmp_path, monkeypatch):
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv(native_build.CACHE_ENV, str(tmp_path / "cache"))
    assert native_build.find_cargo() is None
    assert native_build.locate(CRATE) is None
    with pytest.raises(native_build.Unavailable):
        native_build.build(CRATE)
    assert not (tmp_path / "cache").exists()


def test_require_rust_turns_the_skip_into_a_failure(tmp_path, monkeypatch):
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.delenv("PYJVM_REQUIRE_RUST", raising=False)
    with pytest.raises(pytest.skip.Exception):
        _need_cargo()
    monkeypatch.setenv("PYJVM_REQUIRE_RUST", "1")
    with pytest.raises(pytest.fail.Exception):
        _need_cargo()


# --- install, dist, key_material, build_key (plan N6 ctypes 1.4, ticket 3) ---------------------------------------

FFI = "pyjvm-ffi"
FFI_STEM = "pyjvm_ffi"


def _hide_cargo(tmp_path, monkeypatch):
    empty = tmp_path / "empty-path"
    empty.mkdir(exist_ok=True)
    monkeypatch.setenv("PATH", str(empty))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    assert native_build.find_cargo() is None


def _no_temp_files(root: Path) -> bool:
    return not [p for p in root.rglob("*") if p.name.endswith(".tmp")]


def _write_prebuilt(root: Path, tag: str, body: bytes, sha: str | None = None) -> Path:
    import hashlib
    d = root / "native" / tag
    d.mkdir(parents=True, exist_ok=True)
    lib = d / native_build.tag_file(FFI_STEM, tag)
    lib.write_bytes(body)
    digest = hashlib.sha256(body).hexdigest() if sha is None else sha
    (d / (lib.name + ".sha256")).write_text(f"{digest}  {lib.name}\n", encoding="utf-8")
    return lib


@pytest.fixture(scope="module")
def ffi_cache(tmp_path_factory):
    """A temporary native cache holding a real build of pyjvm-ffi, and an empty prebuilt directory."""
    _need_cargo()
    cache = tmp_path_factory.mktemp("ffi-cache")
    prebuilt = tmp_path_factory.mktemp("prebuilt-empty")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv(native_build.CACHE_ENV, str(cache))
        mp.delenv(native_build.SOURCE_ENV, raising=False)
        mp.setattr(native_build, "PREBUILT", prebuilt)
        lib = native_build.build(FFI)
    yield cache, lib
    shutil.rmtree(cache, ignore_errors=True)


def test_tag_file_names_follow_the_loader():
    assert native_build.tag_file("x", "windows-x86_64") == "x.dll"
    assert native_build.tag_file("x", "linux-x86_64") == "libx.so"
    assert native_build.tag_file("x", "linux-aarch64") == "libx.so"
    assert native_build.tag_file("x", "macos-aarch64") == "libx.dylib"


def test_install_puts_the_helper_in_the_runtime_once(ffi_cache, tmp_path, monkeypatch):
    cache, lib = ffi_cache
    monkeypatch.setenv(native_build.CACHE_ENV, str(cache))
    monkeypatch.delenv(native_build.SOURCE_ENV, raising=False)
    monkeypatch.setattr(native_build, "PREBUILT", tmp_path / "no-prebuilt")
    out = tmp_path / "rt"
    assert native_build.install(FFI, out) is None
    dest = out / "pyjvm315" / "runtime" / "native" / native_build.platform_tag() / lib.name
    assert dest.is_file() and dest.read_bytes() == lib.read_bytes()
    before = dest.stat().st_mtime_ns

    def no_write(*args, **kwargs):
        raise AssertionError("an identical library was written again")

    monkeypatch.setattr(native_build, "_replace_atomically", no_write)
    assert native_build.install(FFI, out) is None          # second time: nothing is written
    assert dest.stat().st_mtime_ns == before
    assert _no_temp_files(out)
    assert sorted(p.name for p in dest.parent.iterdir()) == [lib.name]


def test_install_replaces_a_changed_library_without_leaving_temp_files(ffi_cache, tmp_path, monkeypatch):
    cache, lib = ffi_cache
    monkeypatch.setenv(native_build.CACHE_ENV, str(cache))
    monkeypatch.delenv(native_build.SOURCE_ENV, raising=False)
    monkeypatch.setattr(native_build, "PREBUILT", tmp_path / "no-prebuilt")
    out = tmp_path / "rt"
    dest = out / "pyjvm315" / "runtime" / "native" / native_build.platform_tag() / lib.name
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"truncated")
    assert native_build.install(FFI, out) is None
    assert dest.read_bytes() == lib.read_bytes()
    assert _no_temp_files(out)


def test_failed_copy_leaves_the_old_file_and_no_temp_file(tmp_path, monkeypatch):
    src = tmp_path / "src.bin"
    src.write_bytes(b"new library")
    dest = tmp_path / "out" / "lib.bin"
    dest.parent.mkdir()
    dest.write_bytes(b"old library")

    def broken_replace(a, b):
        raise OSError("disk full")

    monkeypatch.setattr(native_build.os, "replace", broken_replace)
    with pytest.raises(OSError):
        native_build._copy_into(src, dest)
    assert dest.read_bytes() == b"old library"
    assert sorted(p.name for p in dest.parent.iterdir()) == ["lib.bin"]


def test_install_copies_matching_prebuilt_libraries_without_cargo(tmp_path, monkeypatch):
    _hide_cargo(tmp_path, monkeypatch)
    monkeypatch.setenv(native_build.CACHE_ENV, str(tmp_path / "cache"))
    prebuilt = tmp_path / "prebuilt"
    host = native_build.platform_tag()
    other = "linux-x86_64" if host == "windows-x86_64" else "windows-x86_64"
    _write_prebuilt(prebuilt, host, b"host library")
    _write_prebuilt(prebuilt, other, b"other library")
    (prebuilt / "native" / "not-a-tag").mkdir()
    monkeypatch.setattr(native_build, "PREBUILT", prebuilt)
    out = tmp_path / "rt"
    assert native_build.install(FFI, out) is None
    native = out / "pyjvm315" / "runtime" / "native"
    assert (native / host / native_build.tag_file(FFI_STEM, host)).read_bytes() == b"host library"
    assert (native / other / native_build.tag_file(FFI_STEM, other)).read_bytes() == b"other library"
    assert sorted(p.name for p in native.iterdir()) == sorted([host, other])
    assert not (tmp_path / "cache").exists()               # nothing was built
    assert _no_temp_files(out)


def test_install_refuses_a_prebuilt_library_with_a_wrong_hash(tmp_path, monkeypatch):
    _hide_cargo(tmp_path, monkeypatch)
    monkeypatch.setenv(native_build.CACHE_ENV, str(tmp_path / "cache"))
    prebuilt = tmp_path / "prebuilt"
    host = native_build.platform_tag()
    _write_prebuilt(prebuilt, host, b"host library", sha="0" * 64)
    monkeypatch.setattr(native_build, "PREBUILT", prebuilt)
    out = tmp_path / "rt"
    reason = native_build.install(FFI, out)
    assert reason and "does not match" in reason and native_build.tag_file(FFI_STEM, host) in reason
    assert not out.exists()
    (prebuilt / "native" / host / (native_build.tag_file(FFI_STEM, host) + ".sha256")).unlink()
    reason = native_build.install(FFI, out)
    assert reason and "has no" in reason and not out.exists()


def test_install_without_cargo_or_prebuilt_gives_a_reason(tmp_path, monkeypatch):
    _hide_cargo(tmp_path, monkeypatch)
    monkeypatch.setenv(native_build.CACHE_ENV, str(tmp_path / "cache"))
    monkeypatch.setattr(native_build, "PREBUILT", tmp_path / "no-prebuilt")
    reason = native_build.install(FFI, tmp_path / "rt")
    assert reason and "no cargo" in reason
    assert not (tmp_path / "rt").exists()


def test_dist_writes_the_three_files(ffi_cache, tmp_path, monkeypatch):
    import hashlib
    cache, lib = ffi_cache
    monkeypatch.setenv(native_build.CACHE_ENV, str(cache))
    monkeypatch.delenv(native_build.SOURCE_ENV, raising=False)
    prebuilt = tmp_path / "prebuilt"
    monkeypatch.setattr(native_build, "PREBUILT", prebuilt)
    assert native_build.main(["dist", FFI]) == 0
    d = prebuilt / "native" / native_build.platform_tag()
    assert sorted(p.name for p in d.iterdir()) == sorted([lib.name, lib.name + ".sha256", "BUILD.txt"])
    body = (d / lib.name).read_bytes()
    assert body == lib.read_bytes()
    digest = hashlib.sha256(body).hexdigest()
    assert (d / (lib.name + ".sha256")).read_text(encoding="utf-8") == f"{digest}  {lib.name}\n"
    build_txt = (d / "BUILD.txt").read_text(encoding="utf-8").splitlines()
    assert f"sha256 {digest}" in build_txt and f"crate {FFI}" in build_txt
    if sys.platform == "linux":
        glibc = [line for line in build_txt if line.startswith("glibc: ")]
        assert len(glibc) == 1
        if shutil.which("objdump"):
            assert glibc[0].startswith("glibc: GLIBC_2.")
        else:
            assert glibc == ["glibc: not measured"]
    else:
        assert not [line for line in build_txt if line.startswith("glibc")]
    # what dist wrote is what install takes, without cargo
    _hide_cargo(tmp_path, monkeypatch)
    out = tmp_path / "rt"
    assert native_build.install(FFI, out) is None
    assert (out / "pyjvm315" / "runtime" / "native" / native_build.platform_tag() / lib.name).read_bytes() == body


def _failing_cargo(*args, **kwargs):
    return subprocess.CompletedProcess(args, 101, "", "simulated cargo failure")


def test_a_timeout_after_cargo_is_a_reason_not_a_traceback(tmp_path, monkeypatch):
    """build() turns a SubprocessError (a version query timing out after cargo built) into BuildError, so install
    returns a reason and build_runtime prints its notice."""
    _need_cargo()
    monkeypatch.setenv(native_build.CACHE_ENV, str(tmp_path / "cache"))
    monkeypatch.delenv(native_build.SOURCE_ENV, raising=False)
    monkeypatch.setattr(native_build, "PREBUILT", tmp_path / "no-prebuilt")

    def timeout(args, cwd):
        raise subprocess.TimeoutExpired(args, 1)

    def fake_cargo(cargo, command, manifest, target, extra):   # "builds" the library, then the version query hangs
        built = Path(target) / native_build.PROFILE / native_build.tag_file(native_build._stem(FFI), native_build.platform_tag())
        built.parent.mkdir(parents=True)
        built.write_bytes(b"not a library")
        monkeypatch.setattr(native_build, "_version_line", timeout)
        return subprocess.CompletedProcess([cargo], 0, "", "")
    monkeypatch.setattr(native_build, "_cargo", fake_cargo)
    reason = native_build.install(FFI, tmp_path / "rt")
    assert reason and "TimeoutExpired" in reason
    assert not (tmp_path / "rt").exists()


def test_key_material_follows_the_crate_sources(tmp_path, monkeypatch):
    _need_cargo()
    copy = _copy_workspace(tmp_path / "ws")
    monkeypatch.setenv(native_build.SOURCE_ENV, str(copy))
    monkeypatch.setenv(native_build.CACHE_ENV, str(tmp_path / "cache"))
    monkeypatch.setattr(native_build, "PREBUILT", tmp_path / "no-prebuilt")
    monkeypatch.setattr(native_build, "_cargo", _failing_cargo)   # no compile: a failed build keys by its source
    base = native_build.key_material(FFI)
    assert b"state: failed: rust-pyjvm-ffi-" in base
    assert native_build.key_material(FFI) == base
    src = copy / "pyjvm-ffi" / "src" / "lib.rs"
    src.write_bytes(src.read_bytes() + b"\n")                     # one changed byte
    assert native_build.key_material(FFI) != base


def test_key_material_never_raises_and_names_prebuilt_libraries(tmp_path, monkeypatch):
    _hide_cargo(tmp_path, monkeypatch)
    monkeypatch.setattr(native_build, "PREBUILT", tmp_path / "prebuilt")
    plain = native_build.key_material(FFI)
    assert b"state: unavailable: no cargo" in plain
    host = native_build.platform_tag()
    _write_prebuilt(tmp_path / "prebuilt", host, b"host library")
    with_prebuilt = native_build.key_material(FFI)
    assert b"state: prebuilt" in with_prebuilt and with_prebuilt != plain
    _write_prebuilt(tmp_path / "prebuilt", host, b"another host library")
    assert native_build.key_material(FFI) not in (plain, with_prebuilt)

    def broken(crate):
        raise OSError("unreadable")

    monkeypatch.setattr(native_build, "_prebuilt", broken)
    assert b"error: OSError: unreadable" in native_build.key_material(FFI)


def test_build_key_covers_runtime_resources_and_the_helper(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT))
    from pyjvm315 import selfhost
    import vendor_sqlite
    tree = tmp_path / "tree"
    (tree / "pyjvm315").mkdir(parents=True)
    (tree / "pyjvm315" / "a.py").write_text("x = 1\n", encoding="utf-8")
    rt = tree / "runtime" / "pyjvm315" / "runtime"
    rt.mkdir(parents=True)
    (rt / "A.java").write_text("class A {}\n", encoding="utf-8")
    (rt / "cjk").mkdir()
    (rt / "cjk" / "m.py").write_text("y = 1\n", encoding="utf-8")
    (rt / "cjk" / "t.bin").write_bytes(b"\0\1")
    monkeypatch.setattr(selfhost, "ROOT", tree)
    monkeypatch.setitem(sys.modules, "vendor_sqlite", vendor_sqlite)
    monkeypatch.setitem(sys.modules, "native_build", native_build)
    monkeypatch.setattr(vendor_sqlite, "key_material", lambda: b"sqlite")
    ffi_state = [b"ffi one"]
    monkeypatch.setattr(native_build, "key_material", lambda crate: ffi_state[0] if crate == FFI else b"?")
    keys = {selfhost.build_key()}
    (rt / "cjk" / "m.py").write_text("y = 2\n", encoding="utf-8")
    keys.add(selfhost.build_key())
    (rt / "cjk" / "t.bin").write_bytes(b"\0\2")
    keys.add(selfhost.build_key())
    ffi_state[0] = b"ffi two"
    keys.add(selfhost.build_key())
    assert len(keys) == 4
    assert selfhost.build_key() in keys                    # stable when nothing changes


def test_build_runtime_installs_the_helper_or_prints_the_notice(tmp_path, monkeypatch, capsys):
    sys.path.insert(0, str(ROOT))
    from pyjvm315 import cli
    import vendor_sqlite
    calls = []
    monkeypatch.setitem(sys.modules, "vendor_sqlite", vendor_sqlite)
    monkeypatch.setitem(sys.modules, "native_build", native_build)
    monkeypatch.setattr(vendor_sqlite, "install", lambda out: None)
    monkeypatch.setattr(cli.subprocess, "run", lambda *a, **k: None)      # no javac: only the install step matters
    monkeypatch.setattr(cli.shutil, "which", lambda name: "javac")
    # ticket 10c: precompile_embedded reads the class files javac would write, build_stdlib compiles the standard library and
    # check_precompiled wants both; none of them is the install step this test is about
    for step in ("precompile_embedded", "build_stdlib", "check_precompiled"):
        monkeypatch.setattr(cli, step, lambda *a, **k: None)
    monkeypatch.setattr(native_build, "install", lambda crate, out: calls.append((crate, out)) or "no cargo found")
    cli.build_runtime(tmp_path / "rt")
    assert calls == [(FFI, tmp_path / "rt")]
    err = capsys.readouterr().err
    assert ('pyjvm: the _ctypes helper library was not installed (no cargo found); "import ctypes" will raise '
            'ImportError') in err


def test_cargo_tests_of_the_workspace_pass(tmp_path, monkeypatch):
    _need_cargo()
    monkeypatch.setenv(native_build.CACHE_ENV, str(tmp_path / "cache"))
    monkeypatch.delenv(native_build.SOURCE_ENV, raising=False)
    assert native_build.run_tests() == 0
    assert not [p for p in (tmp_path / "cache").iterdir()]
