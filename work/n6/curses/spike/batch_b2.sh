#!/bin/bash
. /mnt/e/pyjvm-work/n6/curses/t1/common.sh
# LANG really unset: the harness interpreter is told not to coerce (PYTHONCOERCECLOCALE=0, T1_PCC0=1 strips it again for the JVM)
for mode in none coerce; do
  jpty b2-langunset-$mode 300 -- env -u LANG -u LC_ALL -u LC_CTYPE PYTHONCOERCECLOCALE=0 T1_PCC0=1 "$PY" "$T1/jrun.py" "$T1/spike_b.py" $mode
done
# LANG=POSIX
jpty b2-langposix-coerce 300 -- env -u LC_ALL -u LC_CTYPE LANG=POSIX PYTHONCOERCECLOCALE=0 T1_PCC0=1 "$PY" "$T1/jrun.py" "$T1/spike_b.py" coerce
# LC_ALL=C with the plan's rule (no coercion because LC_ALL is set), and a forced one to show what setlocale(LC_CTYPE) can do over LC_ALL=C
jpty b2-lcallC-force 300 -- env -u LC_CTYPE LANG=C.UTF-8 LC_ALL=C "$PY" "$T1/jrun.py" "$T1/spike_b.py" force
