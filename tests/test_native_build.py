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
    shutil.copytree(ROOT / "rust", dest, ignore=shutil.ignore_patterns("target"))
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


def test_cargo_tests_of_the_workspace_pass(tmp_path, monkeypatch):
    _need_cargo()
    monkeypatch.setenv(native_build.CACHE_ENV, str(tmp_path / "cache"))
    monkeypatch.delenv(native_build.SOURCE_ENV, raising=False)
    assert native_build.run_tests() == 0
    assert not [p for p in (tmp_path / "cache").iterdir()]
