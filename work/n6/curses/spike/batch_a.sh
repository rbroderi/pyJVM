#!/bin/bash
. /mnt/e/pyjvm-work/n6/curses/t1/common.sh
jpty a1 900 -- "$PY" "$T1/jrun.py" "$T1/spike_a.py"
