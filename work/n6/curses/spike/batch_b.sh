#!/bin/bash
. /mnt/e/pyjvm-work/n6/curses/t1/common.sh
# env words: "-u" removals first. LANG=C.UTF-8 ; LANG unset (LC_ALL, LC_CTYPE unset too) ; LC_ALL=C (LANG=C.UTF-8 stays)
for mode in none coerce; do
  jpty b-langutf8-$mode 300 -- env -u LC_ALL -u LC_CTYPE LANG=C.UTF-8 "$PY" "$T1/jrun.py" "$T1/spike_b.py" $mode
  jpty b-langunset-$mode 300 -- env -u LANG -u LC_ALL -u LC_CTYPE "$PY" "$T1/jrun.py" "$T1/spike_b.py" $mode
  jpty b-lcallC-$mode 300 -- env -u LC_CTYPE LANG=C.UTF-8 LC_ALL=C "$PY" "$T1/jrun.py" "$T1/spike_b.py" $mode
done
