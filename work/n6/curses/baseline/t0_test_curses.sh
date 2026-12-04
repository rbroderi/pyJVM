#!/bin/bash
# N6 curses ticket 0, baseline (c): CPython's test_curses through work/c1/regrtest_guard.py on the Linux 3.15 lane.
#   mode nopty : stdin /dev/null, stdout and stderr to files, own session (no controlling terminal)       expected 108 ok, 4 skipped
#   mode pty   : the same command under tools/pty_run.py (stdin, stdout, stderr on a private pty)         expected 111 ok, 1 skipped
#   mode jvm   : pyJVM today through tools/run_cpython_test.py (work/n5/baseline/run_t0.py)               expected: import error
# usage: setsid -w bash t0_test_curses.sh MODE OUTDIR      (the script refuses to run outside its own session)
# Every run has a timeout (-k 20 700; the guard run itself is 0.3 s), the JVM run takes one run-lock slot, stdin is
# /dev/null, no network. Files go to OUTDIR only; the working directory is a mkdtemp that a trap removes.
. ~/pyjvm-env.sh
unset PYTHONDONTWRITEBYTECODE http_proxy https_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY all_proxy
[ "$(id -u)" != 0 ] || { echo "refusing to run as root"; exit 1; }
MODE=$1
OUT=$2
TREE=$HOME/pyjvm-n5-A
PTY_RUN=${PTY_RUN:-$TREE/tools/pty_run.py}
PYX=$TREE/.venv315/bin/python
MYSID=$(ps -o sid= -p $$ | tr -d ' ')
[ "$MYSID" = "$$" ] || { echo "t0_test_curses.sh: refusing to run outside its own session (use setsid -w)"; exit 1; }
mkdir -p "$OUT"
CWD=$(mktemp -d)
trap 'rm -rf "$CWD"' EXIT
cd "$CWD" || exit 1
export PYJVM_TREE=$TREE PYTHONPATH=$TREE PYJVM_CPYTHON_LIB=$HOME/cpython/Lib C1_TOOLS=$TREE/tools
case "$MODE" in
  nopty)
    timeout -k 20 700 "$PYX" "$TREE/work/c1/regrtest_guard.py" -v test_curses < /dev/null > "$OUT/test_curses-nopty.out" 2> "$OUT/test_curses-nopty.err"
    echo "rc=$?"
    ;;
  pty)
    timeout -k 20 700 "$PYX" "$PTY_RUN" --timeout 600 --log "$OUT/test_curses-pty.out" -- "$PYX" "$TREE/work/c1/regrtest_guard.py" -v test_curses < /dev/null 2> "$OUT/test_curses-pty.err"
    echo "rc=$?"
    ;;
  jvm)
    . "$TREE/work/n0/run_lock.sh"
    export PYJVM_CACHE=$HOME/pyjvm-work/c-n6c0-315 PYJVM_BUILD_CACHE=$HOME/pyjvm-work/bc-n6c0-315
    take_lock "n6curses t0 test_curses jvm"
    timeout -k 20 3700 perl -e '$SIG{INT}=$SIG{HUP}=$SIG{QUIT}="DEFAULT"; exec @ARGV' "$PYX" "$TREE/work/n5/baseline/run_t0.py" --python "$PYX" --jvm-only --timeout 1800 --save "$OUT/test_curses-jvm" test_curses > "$OUT/test_curses-jvm.txt" 2>&1 < /dev/null
    echo "rc=$?"
    drop_lock
    ;;
  *)
    echo "usage: t0_test_curses.sh nopty|pty|jvm OUTDIR"
    exit 2
    ;;
esac
