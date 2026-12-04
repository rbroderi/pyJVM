#!/bin/bash
. /mnt/e/pyjvm-work/n6/curses/t1/common.sh
jpty g-raw-badterm 60 -- env TERM=no-such-term "$PY" "$T1/jrun.py" "$T1/spike_g.py" raw
jpty g-pre-badterm 60 -- env TERM=no-such-term "$PY" "$T1/jrun.py" "$T1/spike_g.py" pre
jpty g-raw-unset 60 -- env -u TERM "$PY" "$T1/jrun.py" "$T1/spike_g.py" raw
jpty g-pre-unset 60 -- env -u TERM "$PY" "$T1/jrun.py" "$T1/spike_g.py" pre
jpty g-pre-ok 60 -- env TERM=xterm "$PY" "$T1/jrun.py" "$T1/spike_g.py" pre
