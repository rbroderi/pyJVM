#!/bin/bash
# N3 ticket 14, part 2: perf14.py under CPython 3.15 and pyJVM 3.15, alternating, 3 rounds, sequential, warm, one lock slot.
# Own session (setsid -w), stdin /dev/null, every run under timeout, load average logged before each run.
. ~/pyjvm-env.sh
unset PYTHONDONTWRITEBYTECODE http_proxy https_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY all_proxy
TREE=~/pyjvm-n3-C
cd "$TREE" || exit 1
git log --oneline -1; git status --short | grep -v venv
export PYTHONPATH="$TREE"
. /mnt/e/pyjvm/work/n0/run_lock.sh
W=~/pyjvm-work/t14
PYX="$TREE/.venv315/bin/python"
SCR=/mnt/e/pyjvm-work/wt-n3-C/work/n3/perf
export PYJVM_CACHE=$W/c315 PYJVM_BUILD_CACHE=$W/bc T14_TIMEOUT=840
unset PYJVM_POSIX_FDS
mkdir -p $W/cwd; cd $W/cwd
MYSID=$(ps -o sid= -p $$ | tr -d ' ')
[ "$MYSID" = "$$" ] || { echo "perf14.sh: refusing to run outside its own session (use setsid -w)"; exit 1; }
leftovers() {   # processes of this session (started by this script) that outlived their run: list and kill by pid
  ps -o pid=,ppid=,stat=,etimes=,cmd= -s "$MYSID" | awk -v me=$$ '$1 != me && $5 !~ /^\[?(ps|awk|bash)\]?$/ && $0 !~ /perf14.sh/' > "$W/perf_left.tmp"
  if [ -s "$W/perf_left.tmp" ]; then echo "LEFTOVER:"; cat "$W/perf_left.tmp"; awk '{print $1}' "$W/perf_left.tmp" | while read p; do [ "$p" -gt 1 ] && kill -9 "$p" 2>/dev/null; done; fi
}
D='$SIG{INT}=$SIG{HUP}=$SIG{QUIT}="DEFAULT"; exec @ARGV'
take_lock "n3 t14 perf"
for i in ${ROUNDS:-1 2 3}; do
  echo "== round $i cpython $(date +%T) load $(cut -d' ' -f1-3 /proc/loadavg)"
  perl -e "$D" timeout -k 20 600 "$PYX" $SCR/perf14.py cpython $ITEMS < /dev/null 2>&1
  echo "rc=$?"
  echo "== round $i pyjvm $(date +%T) load $(cut -d' ' -f1-3 /proc/loadavg)"
  perl -e "$D" timeout -k 20 900 "$PYX" $SCR/run_jvm14.py $SCR/perf14.py pyjvm $ITEMS < /dev/null 2>&1
  echo "rc=$?"
  leftovers
done
drop_lock
echo PERF-DONE $(date +%T)
