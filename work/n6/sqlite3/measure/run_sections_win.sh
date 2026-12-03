#!/bin/bash
# CPython-only: run the per-section probes (probe_A.py ... probe_J.py) on the three Windows lanes (Git Bash).
# usage: bash run_sections_win.sh <measure dir> <output dir> [sections, default A..J]
# Runs from a scratch cwd (probe J checks for stray files named like URIs); no JVM, no lock.
M=$1
OUT=$2
SECS=${3:-A B C D E F G H I J}
export N6_SKIP="fn closes connection"
export PYTHONUNBUFFERED=1
mkdir -p "$OUT"; CWD=$(mktemp -d)
cd "$CWD" || exit 1
for v in 313 314 315; do
  for s in $SECS; do
    timeout 300 uv run --no-project --python E:/pyjvm/.venv$v/Scripts/python.exe "$M/probe_$s.py" > "$OUT/probe_$s-win-$v.txt" 2>&1
    echo "win $v $s exit $?"
  done
done
