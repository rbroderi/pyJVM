# SPDX-License-Identifier: GPL-3.0-or-later
"""The extension modules on an ``--ext-path`` (R1-01): their names, for the compiler.

Each entry is a jar (any zip archive) or a directory with the extension layout: an extension module ``<m>`` is described by
``META-INF/pyjvm/extensions/<m>.json``. Only the names are read here; the descriptors themselves are read and checked by
the runtime when the module is imported.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

DESCRIPTOR_DIR = "META-INF/pyjvm/extensions"
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _check_name(name: str, where: str) -> str:
    if not _NAME.fullmatch(name):
        raise ValueError(f"extension path entry {where}: {DESCRIPTOR_DIR}/{name}.json does not name a valid extension module "
                         f"(a module name is letters, digits and '_', not starting with a digit; no dotted names)")
    return name


def _names_in_jar(path: Path) -> list[str]:
    if not zipfile.is_zipfile(path):
        raise ValueError(f"extension path entry {path} is neither a directory nor a jar")
    prefix = DESCRIPTOR_DIR + "/"
    names = []
    with zipfile.ZipFile(path) as jar:
        for entry in jar.namelist():
            if entry.startswith(prefix) and entry.endswith(".json") and "/" not in entry[len(prefix):]:
                names.append(_check_name(entry[len(prefix):-len(".json")], str(path)))
    return sorted(names)


def _names_in_directory(path: Path) -> list[str]:
    folder = path / DESCRIPTOR_DIR
    if not folder.is_dir():
        return []
    return sorted(_check_name(f.name[:-len(".json")], str(path)) for f in folder.iterdir() if f.name.endswith(".json") and f.is_file())


def module_names(paths: list[str]) -> dict[str, str]:
    """Extension module name -> the jar or directory (as given) that provides it. The first entry that has a name wins, as
    at run time. A path that does not exist, a file that is not a jar, or a descriptor whose file name is not a valid module
    name is a ``ValueError`` naming it."""
    found: dict[str, str] = {}
    for entry in paths:
        path = Path(entry)
        if not path.exists():
            raise ValueError(f"extension path entry {entry} does not exist")
        for name in _names_in_directory(path) if path.is_dir() else _names_in_jar(path):
            found.setdefault(name, entry)
    return found
