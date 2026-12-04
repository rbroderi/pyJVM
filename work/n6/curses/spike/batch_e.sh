#!/bin/bash
. /mnt/e/pyjvm-work/n6/curses/t1/common.sh
# external SIGINT to the JVM child (pty_run sends it to the child's pid only), at 4 s
jpty e-intA 120 --signal INT@4 -- "$PY" "$T1/jrun.py" "$T1/spike_e.py" intA
jpty e-intB 120 --signal INT@4 -- "$PY" "$T1/jrun.py" "$T1/spike_e.py" intB
jpty e-intB_self 120 -- "$PY" "$T1/jrun.py" "$T1/spike_e.py" intB_self
for s in eof resize_nosig resize_sig thread_sliced thread_blocking; do
  jpty e-$s 120 -- "$PY" "$T1/jrun.py" "$T1/spike_e.py" $s
done
