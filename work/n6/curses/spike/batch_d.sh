#!/bin/bash
. /mnt/e/pyjvm-work/n6/curses/t1/common.sh
for v in nosig sig winch_before winch_after; do
  jpty d-$v 300 -- "$PY" "$T1/jrun.py" "$T1/spike_d.py" $v
done
