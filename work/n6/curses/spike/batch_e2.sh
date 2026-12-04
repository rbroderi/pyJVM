#!/bin/bash
. /mnt/e/pyjvm-work/n6/curses/t1/common.sh
for s in resize_nosig resize_sig thread_sliced thread_blocking; do
  jpty e2-$s 60 -- "$PY" "$T1/jrun.py" "$T1/spike_e.py" $s
done
