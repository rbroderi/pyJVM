#!/bin/bash
# CPython-only: run the per-section probes on the three Windows lanes (Git Bash). On Windows every probe prints the
# ImportError rows (CPython has no curses there). No JVM, no lock.
# usage: bash run_sections_win.sh <measure dir> <output dir> [sections, default A..G]
M=$1
OUT=$2
SECS=${3:-A B C D E F G}
export PYTHONUNBUFFERED=1
mkdir -p "$OUT"
cd "$OUT" || exit 1
for v in 313 314 315; do
  for s in $SECS; do
    timeout 300 uv run --no-project --python E:/pyjvm/.venv$v/Scripts/python.exe "$M/probe_$s.py" > "$OUT/probe_$s-win-$v.txt" 2> "$OUT/probe_$s-win-$v.err" < /dev/null
    echo "win $v $s exit $?"
  done
done
