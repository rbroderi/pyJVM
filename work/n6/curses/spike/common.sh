#!/bin/bash
# Spike helpers (curses ticket 1), sourced by the batch scripts. Every batch runs as: setsid -w timeout ... bash batch.sh < /dev/null
. ~/pyjvm-env.sh
export PYJVM_TREE=$HOME/pyjvm-n5-B
export PYTHONPATH=$PYJVM_TREE
export PYJVM_BUILD_CACHE=$HOME/pyjvm-work/bc-n6c1-B-315
export PYJVM_CACHE=$HOME/pyjvm-work/c-n6c1-B-315
export T1_CLS=$HOME/pyjvm-work/n6c1-cls
T1=/mnt/e/pyjvm-work/n6/curses/t1
PY=$PYJVM_TREE/.venv315/bin/python
mkdir -p "$T1/logs"
cd "$PYJVM_TREE" || exit 1
. "$PYJVM_TREE/work/n0/run_lock.sh"

# jpty LOG TIMEOUT [pty_run options] -- cmd...
#   one run on a private pty (tools/pty_run.py), under a run-lock slot, with an overall timeout.
#   Typical cmd: env VAR=x "$PY" "$T1/jrun.py" "$T1/script.py"
jpty() {
  local log=$1 tmo=$2
  shift 2
  take_lock "n6c1-B $log"
  date +%s.%N > "$T1/logs/$log.t0"
  timeout -k 10 $((tmo + 120)) "$PY" "$PYJVM_TREE/tools/pty_run.py" --timeout "$tmo" --log "$T1/logs/$log.log" "$@" \
    2> "$T1/logs/$log.rc" < /dev/null
  drop_lock
  echo "$log: $(cat "$T1/logs/$log.rc")"
}
