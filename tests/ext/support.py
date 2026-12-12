# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared helpers of the extension tests (Q2 E3 on): build a fixture crate with ``tools/native_build.py``, read its
table with ``pyjvm315.ext.extract`` and lay the module out (a directory tree or a jar) under a test's temporary
directory. Nothing here edits the runtime build: no extension library ships in the runtime.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
import native_build  # noqa: E402

from pyjvm315.ext import layout  # noqa: E402
from pyjvm315.ext.extract import extract  # noqa: E402

TWINS = ROOT / "tests" / "ext" / "twins"


def need_cargo() -> None:
    """Skip without cargo, unless ``PYJVM_REQUIRE_RUST=1`` makes that a failure (as ``test_native_loader`` does)."""
    if native_build.find_cargo() is None:
        if os.environ.get("PYJVM_REQUIRE_RUST") == "1":
            pytest.fail("PYJVM_REQUIRE_RUST=1 but no cargo was found")
        pytest.skip("no cargo found (set PYJVM_REQUIRE_RUST=1 to make this a failure)")


def build(crate: str, cache: Path) -> Path:
    """The crate's library, built into (or found in) the native build cache ``cache``."""
    need_cargo()
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv(native_build.CACHE_ENV, str(cache))
        mp.delenv(native_build.SOURCE_ENV, raising=False)
        return native_build.build(crate)


def host_tag() -> str:
    tag = native_build.platform_tag()
    assert tag is not None, "this host has no native library tag"
    return tag


def descriptor_for(module: str, lib: Path) -> dict:
    """The descriptor of ``module`` with the host's library ``lib``, from the library's own table."""
    return layout.make_descriptor(module, extract(lib, module), {host_tag(): lib.name})


def lay_out(dest: Path, module: str, lib: Path, descriptor: dict | None = None) -> Path:
    """A layout directory for ``module`` at ``dest`` (an entry for ``PYJVM_EXT_PATH`` or the class path)."""
    d = descriptor if descriptor is not None else descriptor_for(module, lib)
    return layout.write_layout(dest, d, {host_tag(): lib})


def jar(path: Path, module: str, lib: Path, descriptor: dict | None = None) -> Path:
    """The same entries as a jar."""
    d = descriptor if descriptor is not None else descriptor_for(module, lib)
    return layout.write_jar(path, d, {host_tag(): lib})
