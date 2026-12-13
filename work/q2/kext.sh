#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Q2 K-ext (plan 3.1), Linux/WSL. Twin of wext.ps1. usage:
#   PYJVM_TREE=~/pyjvm-n5-A [KEXT_OVERALL=3600] [KEXT_TEST=900] bash work/q2/kext.sh
# Runs every tests/test_ext_*.py of the tree under .venv315, .venv314 and .venv313 in turn, with PYJVM_REQUIRE_RUST=1 (a
# missing cargo is a failure, not a skip). Per lane: the run lock (one slot), pytest with --timeout KEXT_TEST per test, and an
# overall limit of KEXT_OVERALL seconds for the lane. The lane venvs have no pytest-timeout today: when `import pytest_timeout`
# fails in a lane the per-test limit is not applied and the summary says so; the overall limit still is.
# With no tests/test_ext_*.py it reports "no tests yet" and exits 0 (until ticket E2 adds the first one).
# Logs: ~/pyjvm-work/logs/kext-<tree>-<commit>/ (summary.txt, pytest-<lane>.log). Exit 0 only when every lane's pytest exited 0.
# Run it as: setsid -w perl -e '$SIG{HUP}=$SIG{QUIT}="DEFAULT"; exec @ARGV' bash work/q2/kext.sh < /dev/null
. ~/pyjvm-env.sh
unset PYTHONDONTWRITEBYTECODE
TREE=${PYJVM_TREE:-$HOME/pyjvm-n5-A}
cd "$TREE" || exit 1
export PYTHONPATH="$TREE" PYJVM_TREE="$TREE"
N=$(basename "$TREE")
L=$HOME/pyjvm-work/logs/kext-$N-$(git rev-parse --short HEAD)
mkdir -p "$L"
: > "$L/summary.txt"
. "$TREE/work/n0/run_lock.sh"
say() { echo "$@" | tee -a "$L/summary.txt"; }
OVERALL=${KEXT_OVERALL:-3600}
TESTSEC=${KEXT_TEST:-900}
say "K-ext at $(git log --oneline -1) in $TREE, started $(date +%T)"
FILES=$(ls tests/test_ext_*.py 2>/dev/null | sort | tr '\n' ' ')
if [ -z "$FILES" ]; then
  say "K-ext: no tests yet (no tests/test_ext_*.py)"
  exit 0
fi
say "files: $FILES"
export PYJVM_REQUIRE_RUST=1
bad=0
for lane in 315 314 313; do
  PYX="$TREE/.venv$lane/bin/python"
  if [ ! -x "$PYX" ]; then say "lane $lane : $PYX is missing"; bad=$((bad+1)); continue; fi
  TO=""
  if "$PYX" -c 'import pytest_timeout' > /dev/null 2>&1; then TO="--timeout $TESTSEC"; else say "lane $lane : pytest-timeout is not installed; no per-test limit, only the overall $OVERALL s"; fi
  take_lock "kext $N $lane"
  timeout -k 60 "$OVERALL" perl -e '$SIG{HUP}=$SIG{QUIT}="DEFAULT"; exec @ARGV' "$PYX" -m pytest $FILES -q -p no:cacheprovider -rfEs $TO < /dev/null > "$L/pytest-$lane.log" 2>&1
  rc=$?
  drop_lock
  if [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; then say "lane $lane : TIMED OUT after $OVERALL s"; bad=$((bad+1)); continue; fi
  say "lane $lane : exit $rc: $(tail -n 1 "$L/pytest-$lane.log")"
  [ "$rc" -ne 0 ] && bad=$((bad+1))
done
say "K-ext done $(date +%T): $([ $bad -eq 0 ] && echo 'all lanes passed' || echo "$bad lane(s) failed")"
[ "$bad" -eq 0 ]
