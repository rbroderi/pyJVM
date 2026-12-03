#!/bin/bash
# CPython-only: run the per-section probes on the three WSL lanes (venvs of a slot clone).
# usage: bash run_sections_wsl.sh <measure dir> <output dir> [slot X, default A] [sections, default A..J]
M=$1
OUT=$2
X=${3:-A}
SECS=${4:-A B C D E F G H I J}
export N6_SKIP="fn closes connection"
export PYTHONUNBUFFERED=1
mkdir -p "$OUT"; CWD=$(mktemp -d)
cd "$CWD" || exit 1
for v in 313 314 315; do
  for s in $SECS; do
    timeout 300 ~/pyjvm-n5-$X/.venv$v/bin/python "$M/probe_$s.py" > "$OUT/probe_$s-lin-$v.txt" 2>&1
    echo "lin $v $s exit $?"
  done
done
