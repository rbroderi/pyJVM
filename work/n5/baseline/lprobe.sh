#!/bin/bash
# N5 t0: run a scratch conformance target (CPython vs pyJVM) on the three Linux lanes under the run lock.
# usage: bash lprobe.sh TARGET OUTFILE        (tree ~/pyjvm-n5-A)
. ~/pyjvm-env.sh
unset PYTHONDONTWRITEBYTECODE
TREE=~/pyjvm-n5-A
cd "$TREE" || exit 1
export PYTHONPATH="$TREE"
W=~/pyjvm-work
. "$TREE/work/n0/run_lock.sh"
T=$1
OUT=$2
: > "$OUT"
for lane in 315 314 313; do
  PYX="$TREE/.venv$lane/bin/python"
  export PYJVM_BUILD_CACHE=$W/bc-pyjvm-n5-A-conf-$lane PYJVM_CACHE=$W/c-pyjvm-n5-A-conf-$lane
  take_lock "n5 t0 probe $lane"
  echo "=== $lane $(date +%T)" >> "$OUT"
  perl -e '$SIG{INT}="DEFAULT"; exec @ARGV' timeout -k 20 900 "$PYX" -m pyjvm315.conformance "$T" --python "$PYX" --selfhosted >> "$OUT" 2>&1
  echo "rc=$?" >> "$OUT"
  drop_lock
done
echo "=== DONE $(date +%T)" >> "$OUT"
