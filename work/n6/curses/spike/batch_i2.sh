#!/bin/bash
. /mnt/e/pyjvm-work/n6/curses/t1/common.sh
jpty i2-jvm 600 -- "$PY" "$T1/jrun.py" "$T1/spike_i.py"
export TERM=xterm
cd "$T1"
for lane in 315 314 313; do
  take_lock "n6c1-B i2-ref$lane"
  timeout -k 10 300 "$PYJVM_TREE/.venv$lane/bin/python" "$T1/spike_i_ref.py" > "$T1/logs/i2-ref$lane.out" 2> "$T1/logs/i2-ref$lane.err" < /dev/null
  echo "i2-ref$lane rc=$?"
  drop_lock
done
