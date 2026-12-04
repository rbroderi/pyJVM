#!/bin/bash
# runs a CPython-only probe on the three Windows lanes (Git Bash); usage: run_probe_win.sh <probe name> [N6_SKIP value]
P=$1
export N6_SKIP="$2"
export PYTHONUNBUFFERED=1
cd /e/pyjvm-work/n6/plan
for v in 313 314 315; do
  timeout 300 uv run --no-project --python E:/pyjvm/.venv$v/Scripts/python.exe $P.py > $P-win-$v.txt 2>&1
  echo "win $v exit $?"
done
