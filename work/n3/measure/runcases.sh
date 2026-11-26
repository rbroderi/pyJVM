#!/bin/bash
# Runs the draft conformance cases under CPython only (no JVM), N times per lane, and compares the runs.
# Each run: own session, stdin /dev/null, timeout 120. Usage: runcases.sh [runs] [case ...]
cd /mnt/e/pyjvm-work/n3/cases
runs=${1:-3}; shift
cases=${@:-socket_posix_basic socket_posix_names socket_posix_msg selectors_basic asyncio_tcp_echo socketserver_http_loopback}
for c in $cases; do
  for v in 313 314 315; do
    for i in $(seq 1 $runs); do
      setsid timeout 120 ~/pyjvm-n0/.venv$v/bin/python -W error::ResourceWarning $c.py > $c-$v-$i.out 2>&1 < /dev/null; rc=$?
      [ $rc != 0 ] && echo "$c $v run $i rc=$rc"
    done
    for i in $(seq 2 $runs); do cmp -s $c-$v-1.out $c-$v-$i.out || { echo "$c $v UNSTABLE run $i"; diff $c-$v-1.out $c-$v-$i.out | head -5; }; done
    echo "$c $v lines $(wc -l < $c-$v-1.out)"
  done
  echo "--- $c 313 vs 314"; diff $c-313-1.out $c-314-1.out | head -20
  echo "--- $c 314 vs 315"; diff $c-314-1.out $c-315-1.out | head -20
done
ls /tmp | grep -c "pyjvm-" ; ss -ltn 2>/dev/null | grep -c 127.0.0.1
