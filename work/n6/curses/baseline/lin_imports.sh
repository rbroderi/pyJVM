#!/bin/bash
# baseline (a) on Linux (WSL): the scratch case under CPython and pyJVM on three lanes, with the run lock.
# usage: lin_imports.sh <log file>   (run from the repository root of the slot clone, setsid -w, timeout around it)
. ~/pyjvm-env.sh
TREE=$HOME/pyjvm-n5-A
cd "$TREE" || exit 1
export PYTHONPATH="$TREE"
. "$TREE/work/n0/run_lock.sh"
OUT=$1
CASE=/mnt/e/pyjvm-work/wt-n5-A/work/n6/curses/baseline/baseline_imports.py
: > "$OUT"
for lane in 315 314 313; do
  PYX="$TREE/.venv$lane/bin/python"
  export PYJVM_BUILD_CACHE=$HOME/pyjvm-work/bc-pyjvm-n5-A-conf-$lane PYJVM_CACHE=$HOME/pyjvm-work/c-pyjvm-n5-A-conf-$lane
  take_lock "n6curses t0 baseline imports $lane"
  echo "=== $lane" >> "$OUT"
  timeout 900 perl -e '$SIG{INT}="DEFAULT"; exec @ARGV' "$PYX" -m pyjvm315.conformance "$CASE" --python "$PYX" --selfhosted >> "$OUT" 2>&1 < /dev/null
  drop_lock
done
cat "$OUT"
