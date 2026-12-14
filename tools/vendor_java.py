# SPDX-License-Identifier: GPL-3.0-or-later
"""Vendor Java sources of a third-party library into runtime/pyjvm315/vendor/<library>/ as shaded source (plan q2g2 D5).

usage: python tools/vendor_java.py <library> <archive>           write the vendored files from the archive
       python tools/vendor_java.py <library> <archive> --check   compare them with the files on disk (exit 1 on a difference)

``runtime/pyjvm315/vendor/<library>/VERSION`` drives the run (``key: value`` lines; an indented line continues the one
before):

  * ``archive``, ``archive-size``, ``archive-sha256``: the archive must have this name, size and SHA-256, else nothing is
    written (the archive is a dev-time download that is never committed);
  * ``file: <path in the archive>`` (repeated): the files taken. Each is written where its renamed package puts it:
    package ``pyjvm315.vendor.<library>.a.b`` goes to ``vendor/<library>/a/b/`` (a package outside
    ``pyjvm315.vendor.<library>`` stops the run), so subpackages keep their directories;
  * ``package: <old> -> <new>`` (repeated): package renames, applied to whole dotted names after the cuts;
  * ``header`` (optional): a phrase every taken file must contain in its leading comment (its original license header,
    kept), a ``/* */`` block or a run of ``//`` lines; without it a file may also have no leading comment;
  * ``library``, ``release``: named in the line that marks each written file as changed.

``PATCHES`` beside ``VERSION`` (optional) lists the patches (reference cuts, and any change of behaviour, each with its
reason), applied to the original text before the renames; its format is described in its own header. A hunk names its
file by its path under ``vendor/<library>/`` (``a/b/X.java``), or by its base name when no other file taken has it. A
patch whose text is not found exactly once stops the run. After the renames every
``import`` must name a ``java.``/``javax.`` class or a renamed package, so a reference to a class that is not taken
cannot slip through. The files are written with LF line endings, as in the archive; ``--check`` folds CRLF (a Windows
checkout with core.autocrlf) before comparing. A ``.java`` file anywhere under ``vendor/<library>/`` that VERSION does
not list stops the run. The archive is read in memory; nothing in it is extracted or run.
"""
from __future__ import annotations

import hashlib
import re
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "runtime" / "pyjvm315" / "vendor"
IMPORT = re.compile(r"^import\s+(?:static\s+)?([\w.]+)\s*;", re.M)
PACKAGE = re.compile(r"^package\s+([\w.]+)\s*;", re.M)


class VendorError(Exception):
    pass


def read_version(folder: Path) -> tuple[dict[str, str], list[str], list[tuple[str, str]]]:
    """(single keys, files, package renames) of folder/VERSION."""
    path = folder / "VERSION"
    if not path.is_file():
        raise VendorError(f"{path} does not exist")
    keys: dict[str, str] = {}
    files: list[str] = []
    renames: list[tuple[str, str]] = []
    last = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        if line[0].isspace():
            if last is None:
                raise VendorError(f"{path}: a continuation line comes first")
            keys[last] += " " + line.strip()
            continue
        key, sep, value = line.partition(":")
        if not sep:
            raise VendorError(f"{path}: not a 'key: value' line: {line!r}")
        key, value = key.strip(), value.strip()
        if key == "file":
            files.append(value)
            last = None
        elif key == "package":
            old, arrow, new = value.partition("->")
            if not arrow or not old.strip() or not new.strip():
                raise VendorError(f"{path}: a package line is not '<old> -> <new>': {line!r}")
            renames.append((old.strip(), new.strip()))
            last = None
        else:
            if key in keys:
                raise VendorError(f"{path}: {key} is given twice")
            keys[key] = value
            last = key
    for key in ("library", "release", "archive", "archive-size", "archive-sha256"):
        if key not in keys:
            raise VendorError(f"{path} has no '{key}' line")
    if not files:
        raise VendorError(f"{path} lists no file")
    if len(set(files)) != len(files):
        raise VendorError(f"{path}: a file is listed twice")
    return keys, files, renames


def read_patches(folder: Path) -> list[tuple[str, str, list[str], list[str]]]:
    """(file, reason, old lines, new lines) of each hunk of folder/PATCHES."""
    path = folder / "PATCHES"
    if not path.is_file():
        return []
    hunks: list[tuple[str, str, list[str], list[str]]] = []
    current = None
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if current is None:
            if not line or line.startswith("#"):
                continue
            if not line.startswith("@@ "):
                raise VendorError(f"{path}:{number}: expected '@@ <file> | <reason>'")
            name, bar, reason = line[3:].partition("|")
            if not bar or not name.strip() or not reason.strip():
                raise VendorError(f"{path}:{number}: a hunk header needs a file and a reason")
            current = (name.strip(), reason.strip(), [], [])
            hunks.append(current)
        elif not line:
            current = None
        elif line[0] == "-" and not current[3]:
            current[2].append(line[1:])
        elif line[0] == "+":
            current[3].append(line[1:])
        else:
            raise VendorError(f"{path}:{number}: a hunk line starts with '-' (old lines first) or '+'")
    for name, reason, old, _ in hunks:
        if not old:
            raise VendorError(f"{path}: the hunk for {name} ({reason}) has no '-' line")
    return hunks


def check_archive(archive: Path, keys: dict[str, str]) -> None:
    if archive.name != keys["archive"]:
        raise VendorError(f"the archive is {archive.name}, VERSION names {keys['archive']}")
    size = archive.stat().st_size
    if size != int(keys["archive-size"]):
        raise VendorError(f"{archive} has {size} bytes, VERSION says {keys['archive-size']}")
    digest = hashlib.sha256()
    with archive.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != keys["archive-sha256"].lower():
        raise VendorError(f"{archive} has SHA-256 {digest.hexdigest()}, VERSION says {keys['archive-sha256']}")


def read_members(archive: Path, names: list[str]) -> dict[str, bytes]:
    """The bytes of the named archive members (a zip or a tar archive), read without extracting anything."""
    out: dict[str, bytes] = {}
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            for name in names:
                try:
                    out[name] = z.read(name)
                except KeyError:
                    raise VendorError(f"{archive.name} has no {name}") from None
    else:
        with tarfile.open(archive) as t:
            for name in names:
                try:
                    member = t.getmember(name)
                except KeyError:
                    raise VendorError(f"{archive.name} has no {name}") from None
                f = t.extractfile(member) if member.isfile() else None
                if f is None:
                    raise VendorError(f"{archive.name}: {name} is not a regular file")
                out[name] = f.read()
    return out


def rename_packages(text: str, renames: list[tuple[str, str]]) -> str:
    for old, new in renames:
        text = re.sub(r"(?<![\w.])" + re.escape(old) + r"(?![\w])", new, text)
    return text


def leading_comment_end(text: str) -> int:
    """The offset just after the file's leading comment (a /* */ block, or a run of // lines), or 0 when it has none."""
    body = text.lstrip()
    start = len(text) - len(body)
    if body.startswith("/*"):
        end = text.find("*/", start + 2)
        if end < 0:
            return 0
        newline = text.find("\n", end)
        return len(text) if newline < 0 else newline + 1
    if body.startswith("//"):
        pos = text.rfind("\n", 0, start) + 1  # the start of the first // line
        while pos < len(text) and text[pos:].lstrip(" \t").startswith("//"):
            newline = text.find("\n", pos)
            if newline < 0:
                return len(text)
            pos = newline + 1
        return pos
    return 0


def mark_changed(text: str, keys: dict[str, str], name: str) -> str:
    """Apache-2.0 section 4(b): a changed file carries a notice saying so, put after its leading license comment (at
    the top when it has none)."""
    end = leading_comment_end(text)
    if "header" in keys and keys["header"] not in text[:end]:
        raise VendorError(f"{name} does not start with a comment holding {keys['header']!r}")
    notice = (f"// Changed for pyJVM from {keys['library']} {keys['release']} by tools/vendor_java.py: its package is renamed (see VERSION)"
              f" and the patches in PATCHES, if any, are applied.\n")
    return text[:end] + notice + text[end:]


def destination(text: str, renames: list[tuple[str, str]], library: str, source: str) -> str:
    """The path under vendor/<library>/ that the renamed package of an original file puts it at (POSIX form)."""
    found = PACKAGE.findall(text)
    if len(found) != 1:
        raise VendorError(f"{source} has {len(found)} package declarations, not one")
    package = rename_packages(found[0], renames)
    base = f"pyjvm315.vendor.{library}"
    if package != base and not package.startswith(base + "."):
        raise VendorError(f"{source}: its package {package} is not under {base} (add a 'package:' rename)")
    sub = package[len(base) + 1:].replace(".", "/") if package != base else ""
    return (sub + "/" if sub else "") + Path(source).name


def transform(name: str, raw: bytes, keys: dict[str, str], renames: list[tuple[str, str]],
              hunks: list[tuple[str, str, list[str], list[str]]]) -> str:
    text = raw.decode("utf-8").replace("\r\n", "\n")
    for file, reason, old, new in hunks:
        if file != name:
            continue
        before = "\n".join(old) + "\n"
        after = "\n".join(new) + "\n" if new else ""
        count = text.count(before)
        if count != 1:
            raise VendorError(f"PATCHES: the cut in {name} ({reason}) matches {count} times, not once")
        text = text.replace(before, after)
    text = rename_packages(text, renames)
    targets = tuple(new + "." for _, new in renames)
    bad = [i for i in IMPORT.findall(text) if not i.startswith(("java.", "javax.") + targets)]
    if bad:
        raise VendorError(f"{name} still imports classes that are not taken: {', '.join(bad)} (cut them in PATCHES)")
    return mark_changed(text, keys, name)


def vendor(library: str, archive: Path, check: bool) -> list[str]:
    """Writes (or with check, compares) the vendored files; returns the differences found (always empty when writing)."""
    folder = VENDOR / library
    keys, files, renames = read_version(folder)
    hunks = read_patches(folder)
    check_archive(archive, keys)
    members = read_members(archive, files)
    total = sum(len(b) for b in members.values())
    if "source-bytes" in keys and total != int(keys["source-bytes"]):
        raise VendorError(f"the files taken have {total} bytes, VERSION says {keys['source-bytes']}")
    dests: dict[str, str] = {}  # path in the archive -> path under the library folder
    for f in files:
        dest = destination(members[f].decode("utf-8"), renames, library, f)
        if dest in dests.values():
            raise VendorError(f"two files taken go to {dest}")
        dests[f] = dest
    bases = [Path(d).name for d in dests.values()]
    unique = {b for b in bases if bases.count(b) == 1}
    names = {}  # the name each hunk may use -> path under the library folder
    for d in dests.values():
        names[d] = d
        if Path(d).name in unique:
            names[Path(d).name] = d
    hunks = [(names.get(file, file), reason, old, new) for file, reason, old, new in hunks]
    for file, reason, _, _ in hunks:
        if file not in dests.values():
            raise VendorError(f"PATCHES names {file}, which VERSION does not list (or whose base name is not unique)")
    extra = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*.java")
                   if p.relative_to(folder).as_posix() not in dests.values())
    if extra:
        raise VendorError(f"{folder} holds .java files that VERSION does not list: {', '.join(extra)}")
    out = {dests[f]: transform(dests[f], members[f], keys, renames, hunks) for f in files}
    diffs = []
    for name, text in sorted(out.items()):
        dest = folder / name
        if check:
            if not dest.is_file():
                diffs.append(f"missing {dest}")
            elif dest.read_bytes().replace(b"\r\n", b"\n") != text.encode("utf-8"):
                diffs.append(f"differs {dest}")
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(text.encode("utf-8"))
    return diffs


def main(argv: list[str]) -> int:
    check = "--check" in argv
    args = [a for a in argv if a != "--check"]
    if len(args) != 2:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    try:
        diffs = vendor(args[0], Path(args[1]), check)
    except VendorError as exc:
        print(f"vendor_java: {exc}", file=sys.stderr)
        return 1
    for d in diffs:
        print(d)
    if check:
        print("vendor_java: " + ("identical" if not diffs else f"{len(diffs)} file(s) differ"))
    return 1 if diffs else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
