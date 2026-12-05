# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate (or check) the 60 fixed integers of ``_curses`` for ``PosixCursesConsts.FIXED`` (N6 curses plan 1.4).

Run under a reference CPython on Linux (it imports the real ``_curses``; nothing touches a terminal: no ``setupterm``,
no ``initscr``). Prints one ``NAME VALUE`` line per integer, in the module's insertion order, which is CPython's
``_curses_exec`` order: ``ERR``, ``OK``, the ``A_*``, ``COLOR_*``, ``BUTTON*`` names, ``ALL_MOUSE_EVENTS``,
``REPORT_MOUSE_POSITION``. The ``KEY_*`` names are not fixed (pyJVM makes them from ``keyname()`` as CPython does).

usage:
    python tools/gen_curses_consts.py                  print the lines
    python tools/gen_curses_consts.py --check FILE     compare them with the FIXED text block of FILE (exit 1 if they differ)
"""
from __future__ import annotations

import re
import sys

EXPECTED_COUNT = 60


def fixed_lines() -> list[str]:
    import _curses

    lines = [f"{name} {value}" for name, value in vars(_curses).items()
             if type(value) is int and not name.startswith("KEY_")]
    if len(lines) != EXPECTED_COUNT:
        raise SystemExit(f"expected {EXPECTED_COUNT} fixed integers, found {len(lines)}")
    return lines


def block_of(path: str) -> list[str]:
    text = open(path, encoding="utf-8").read()
    m = re.search(r'static final String FIXED = """\n(.*?)"""', text, re.S)
    if not m:
        raise SystemExit(f"no FIXED text block in {path}")
    return [line.strip() for line in m.group(1).splitlines() if line.strip()]


def main(argv: list[str]) -> int:
    lines = fixed_lines()
    if len(argv) == 2 and argv[0] == "--check":
        have = block_of(argv[1])
        if have == lines:
            print(f"OK: {len(lines)} fixed integers equal ({sys.version.split()[0]})")
            return 0
        for i in range(max(len(have), len(lines))):
            a = have[i] if i < len(have) else "<none>"
            b = lines[i] if i < len(lines) else "<none>"
            if a != b:
                print(f"line {i + 1}: file {a!r}, reference {b!r}")
        return 1
    if argv:
        print(__doc__)
        return 2
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
