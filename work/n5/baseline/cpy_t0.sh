#!/bin/bash
# N5 ticket 0: ONE CPython test module per invocation (CPython 3.15 reference first, then pyJVM), through
# tools/run_cpython_test.py with work/c1/regrtest_guard.py. Modelled on C1 ticket 18's cpy18.sh. Own session (setsid -w),
# stdin /dev/null, timeout, one run-lock slot, leftovers killed by pid. No -u network anywhere (the guard refuses it).
# usage: bash cpy_t0.sh NAME [run_cpython_test arguments ...]
. ~/pyjvm-env.sh
unset PYTHONDONTWRITEBYTECODE http_proxy https_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY all_proxy
[ "$(id -u)" != 0 ] || { echo "refusing to run as root"; exit 1; }
TREE=~/pyjvm-n5-A
export PYJVM_TREE="$TREE" PYTHONPATH="$TREE"
. "$TREE/work/n0/run_lock.sh"
W=~/pyjvm-work/n5/t0
O=$W/r1; mkdir -p "$O" $W/cwd
PYX="$TREE/.venv315/bin/python"
export PYJVM_CPYTHON_LIB=~/cpython/Lib PYJVM_CACHE=$W/c315 PYJVM_BUILD_CACHE=$W/bc
unset PYJVM_POSIX_FDS
cd $W/cwd || exit 1
MYSID=$(ps -o sid= -p $$ | tr -d ' ')
[ "$MYSID" = "$$" ] || { echo "cpy_t0.sh: refusing to run outside its own session (use setsid -w)"; exit 1; }
leftovers() {
  ps -o pid=,ppid=,stat=,etimes=,cmd= -s "$MYSID" | awk -v me=$$ '$1 != me && $5 !~ /^\[?(ps|awk|bash|sort|grep)\]?$/ && $0 !~ /cpy_t0.sh/' > "$O/left.tmp"
  if [ -s "$O/left.tmp" ]; then echo "LEFTOVER:"; cat "$O/left.tmp"; awk '{print $1}' "$O/left.tmp" | while read p; do [ "$p" -gt 1 ] && kill -9 "$p" 2>/dev/null; done; fi
}
n=$1; shift
take_lock "n5 t0 cpython $n"
echo "== $n $(date +%T) load $(cut -d' ' -f1-3 /proc/loadavg) tree $(git -C $TREE rev-parse --short HEAD)"
perl -e '$SIG{INT}=$SIG{HUP}=$SIG{QUIT}="DEFAULT"; exec @ARGV' timeout -k 20 3700 "$PYX" "$W/run_t0.py" --python "$PYX" --timeout 1800 --save "$O/$n" "$@" > "$O/$n.txt" 2>&1 < /dev/null
echo "rc=$? $(date +%T)"; grep -v "^DIFF\|^Note\|^stage" "$O/$n.txt" | tail -4
leftovers
drop_lock
find $W "$TREE" /tmp -maxdepth 3 \( -name 'hs_err*' -o -name 'replay_pid*' \) -newer "$W/run_t0.py" 2>/dev/null
echo "END $n $(date +%T)"
