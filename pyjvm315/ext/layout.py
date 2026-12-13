# SPDX-License-Identifier: GPL-3.0-or-later
"""Lay out an extension module on disk (design D2, D3): a directory tree or a jar holding its descriptor and libraries.

Both forms hold the same entries: ``META-INF/MANIFEST.MF``, ``META-INF/pyjvm/extensions/<module>.json`` (the canonical
text of ``descriptor.dump``) and each library at the path its descriptor gives (``META-INF/pyjvm/native/<tag>/<file>``).
``write_jar`` is deterministic: entries sorted by name, one fixed timestamp, fixed attributes, so the same inputs give
the same bytes.
"""
from __future__ import annotations

import os
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Mapping

from . import descriptor as _descriptor
from .paths import DESCRIPTOR_DIR

MANIFEST = "Manifest-Version: 1.0\r\nCreated-By: pyjvm\r\n\r\n"
#: The timestamp of every jar entry (the earliest a zip can hold).
TIMESTAMP = (1980, 1, 1, 0, 0, 0)


def _entries(descriptor: Mapping[str, Any], libs: Mapping[str, Path]) -> dict[str, bytes]:
    """Entry name -> bytes, for a valid descriptor and one library file per tag it names (no more, no fewer)."""
    text = _descriptor.dump(dict(descriptor))
    libraries = descriptor["libraries"]
    if set(libs) != set(libraries):
        raise ValueError(f"libraries given for {', '.join(sorted(libs)) or 'no tag'}; the descriptor names "
                         f"{', '.join(sorted(libraries))}")
    entries = {"META-INF/MANIFEST.MF": MANIFEST.encode("ascii"),
               f"{DESCRIPTOR_DIR}/{descriptor['module']}.json": text.encode("ascii")}
    for tag, path in libs.items():
        entries[libraries[tag]] = Path(path).read_bytes()
    return entries


def write_layout(dest: Path, descriptor: Mapping[str, Any], libs: Mapping[str, Path]) -> Path:
    """Write the module's entries under the directory ``dest`` (created when missing); returns ``dest``."""
    dest = Path(dest)
    for name, data in sorted(_entries(descriptor, libs).items()):
        target = dest.joinpath(*name.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, target)
    return dest


def write_jar(path: Path, descriptor: Mapping[str, Any], libs: Mapping[str, Path]) -> Path:
    """Write the module's entries as the jar ``path`` (replaced atomically); returns ``path``."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        with zipfile.ZipFile(tmp, "w") as jar:
            for name, data in sorted(_entries(descriptor, libs).items()):
                info = zipfile.ZipInfo(name, TIMESTAMP)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 0
                info.external_attr = 0
                jar.writestr(info, data, compresslevel=6)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
    return path


def make_descriptor(module: str, table: Mapping[str, Any], libraries: Mapping[str, str]) -> dict[str, Any]:
    """A descriptor (D3) from a library's table (``extract``'s result) and ``tag -> file name`` of its libraries."""
    return {"schema": 0, "module": module, "kind": "pyjvm", "abi": table["abi"], "version": table["version"],
            "doc": table["doc"], "libraries": {tag: f"META-INF/pyjvm/native/{tag}/{name}" for tag, name in libraries.items()},
            "functions": [dict(f) for f in table["functions"]], "exceptions": [dict(x) for x in table["exceptions"]]}
