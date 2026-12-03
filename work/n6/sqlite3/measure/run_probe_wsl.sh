#!/bin/bash
# runs a CPython-only probe on the three WSL lanes; output into the planner's Windows scratch
# usage: run_probe_wsl.sh <probe name> [N6_SKIP value]
P=$1
export N6_SKIP="$2"
export PYTHONUNBUFFERED=1
for v in 313 314 315; do
  cd ~/pyjvm-work/n6/plan
  timeout 300 ~/pyjvm-n5-A/.venv$v/bin/python /mnt/e/pyjvm-work/n6/plan/$P.py > /mnt/e/pyjvm-work/n6/plan/$P-lin-$v.txt 2>&1
  echo "lin $v exit $?"
done
