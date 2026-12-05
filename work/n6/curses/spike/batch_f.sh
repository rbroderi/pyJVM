#!/bin/bash
. /mnt/e/pyjvm-work/n6/curses/t1/common.sh
# fdrv LABEL TIMEOUT SIGSPEC scen late
fdrv() {
  local label=$1 tmo=$2 sg=$3 scen=$4 late=$5
  take_lock "n6c1-B f-$label"
  timeout -k 10 $((tmo + 60)) "$PY" "$T1/drv_f.py" "$T1/logs/f-$label.log" "$tmo" "$sg" -- "$PY" "$T1/jrun.py" "$T1/spike_f.py" "$scen" "$late" \
    > "$T1/logs/f-$label.rc" 2>&1 < /dev/null
  drop_lock
  echo "== f-$label"; cat "$T1/logs/f-$label.rc"
}
for late in N L; do
  fdrv uncaught-$late 60 - uncaught $late
  fdrv exitmain-$late 60 - exit_main $late
  fdrv exitthread-$late 60 - exit_thread $late
  fdrv sigterm-$late 60 TERM@3 sigterm $late
  fdrv sigtermpy-$late 60 TERM@3 sigterm_py $late
done
fdrv lockheld-L 60 - exit_main_lockheld L
