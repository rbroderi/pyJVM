#!/bin/bash
# CPython-only (no JVM, no lock): run the per-section probes on the three WSL lanes, each under `setsid -w timeout`
# with stdin from /dev/null (a `wsl -e` shell has a controlling terminal; the probes must never reach it: plan 2.3).
# usage: bash run_sections_wsl.sh <measure dir> <output dir> [slot X, default A] [sections, default A..G]
M=$1
OUT=$2
X=${3:-A}
SECS=${4:-A B C D E F G}
export PYTHONUNBUFFERED=1
mkdir -p "$OUT"
CWD=$(mktemp -d)
trap 'rmdir "$CWD" 2>/dev/null' EXIT
cd "$CWD" || exit 1
for v in 313 314 315; do
  for s in $SECS; do
    setsid -w timeout -k 5 300 ~/pyjvm-n5-$X/.venv$v/bin/python "$M/probe_$s.py" < /dev/null > "$OUT/probe_$s-lin-$v.txt" 2> "$OUT/probe_$s-lin-$v.err"
    echo "lin $v $s exit $?"
  done
done
