#!/bin/bash
. /mnt/e/pyjvm-work/n6/curses/t1/common.sh
# (h): stdout a plain file (no terminal needed; no curses calls)
take_lock "n6c1-B h"
timeout -k 10 300 "$PY" "$T1/jrun.py" "$T1/spike_h.py" > "$T1/logs/h.out" 2> "$T1/logs/h.err" < /dev/null
echo "h rc=$?"
drop_lock
# (i): JVM on a pty (pty_run), prologue inside; the CPython reference runs under the same session rules
jpty i-jvm 600 -- "$PY" "$T1/jrun.py" "$T1/spike_i.py"
take_lock "n6c1-B i-ref"
export TERM=xterm
cd "$T1"
timeout -k 10 300 "$PY" "$T1/spike_i_ref.py" > "$T1/logs/i-ref315.out" 2> "$T1/logs/i-ref315.err" < /dev/null
echo "i-ref315 rc=$?"
drop_lock
