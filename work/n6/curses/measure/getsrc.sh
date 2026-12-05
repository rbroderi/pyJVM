#!/bin/bash
# Copies CPython's _curses / _curses_panel sources (three tags) into src/ next to this script, unedited.
# Read-only on the checkout E:\cpython (git show only). Usage: bash getsrc.sh   (Git Bash on Windows)
set -e
OUT="$(cd "$(dirname "$0")" && pwd)/src"
cd /e/cpython
for tag in v3.13.18 v3.14.10 v3.15.2; do
  mkdir -p "$OUT/$tag/Modules/clinic" "$OUT/$tag/Include" "$OUT/$tag/Lib/curses" "$OUT/$tag/Lib/test"
  for f in Modules/_cursesmodule.c Modules/_curses_panel.c Modules/clinic/_cursesmodule.c.h Modules/clinic/_curses_panel.c.h Include/py_curses.h Lib/test/test_curses.py; do
    git show "$tag:$f" > "$OUT/$tag/$f"
  done
  for f in $(git ls-tree --name-only "$tag" Lib/curses/); do
    git show "$tag:$f" > "$OUT/$tag/$f"
  done
done
wc -l "$OUT"/v3.15.2/Modules/*.c "$OUT"/v3.14.10/Modules/*.c "$OUT"/v3.13.18/Modules/*.c
