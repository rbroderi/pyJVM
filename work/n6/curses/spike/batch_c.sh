#!/bin/bash
. /mnt/e/pyjvm-work/n6/curses/t1/common.sh
# stdout a pipe (a file here), stdin /dev/null, own session (setsid -w above), TERM as the gates give it
export TERM=xterm-256color LANG=C.UTF-8
for i in 1 2 3; do
  take_lock "n6c1-B c$i"
  timeout -k 10 300 "$PY" "$T1/jrun.py" "$T1/spike_c.py" > "$T1/logs/c$i.out" 2> "$T1/logs/c$i.err" < /dev/null
  echo "c$i rc=$?"
  drop_lock
done
# the same program under CPython-style reference is not possible (no _cursesx); run the JVM once with stdout a real pipe
take_lock "n6c1-B cpipe"
timeout -k 10 300 "$PY" "$T1/jrun.py" "$T1/spike_c.py" < /dev/null 2> "$T1/logs/cpipe.err" | cat > "$T1/logs/cpipe.out"
echo "cpipe rc=${PIPESTATUS[0]}"
drop_lock
