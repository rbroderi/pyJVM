# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate runtime/pyjvm315/runtime/curses/docs_<lane>.bin from the running CPython's _curses and _curses_panel.

Run it once per lane with that lane's CPython (3.13, 3.14, 3.15):

    <lane python> tools/gen_curses_docs.py [output directory]

The file holds records ``key NUL doc SOH`` (UTF-8). Keys are ``window.<name>`` and ``panel.<name>`` (methods of the two types),
``_curses.<name>`` and ``_curses_panel.<name>`` (module functions). PosixCursesDocs reads the file of the running language
version and puts ``__qualname__`` and ``__doc__`` into the native methods' metadata; nothing is typed by hand.
"""
import sys
from pathlib import Path


def collect():
    import _curses
    import _curses_panel

    out = {}
    for prefix, cls in (("window", _curses.window), ("panel", _curses_panel.panel)):
        for name, value in vars(cls).items():
            if name.startswith("__"):
                continue
            doc = getattr(value, "__doc__", None)
            if callable(value) and isinstance(doc, str):
                out[prefix + "." + name] = doc
    for prefix, mod in (("_curses", _curses), ("_curses_panel", _curses_panel)):
        for name, value in vars(mod).items():
            if name.startswith("_") or not callable(value) or isinstance(value, type):
                continue
            doc = getattr(value, "__doc__", None)
            if isinstance(doc, str):
                out[prefix + "." + name] = doc
    return out


def main():
    lane = "%d%d" % sys.version_info[:2]
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "runtime" / "pyjvm315" / "runtime" / "curses"
    dest.mkdir(parents=True, exist_ok=True)
    docs = collect()
    parts = []
    for key in sorted(docs):
        doc = docs[key]
        assert "\0" not in doc and "\x01" not in doc, key
        parts.append(key + "\0" + doc + "\x01")
    (dest / ("docs_%s.bin" % lane)).write_bytes("".join(parts).encode("utf-8"))
    print(lane, len(docs), "entries")


main()
