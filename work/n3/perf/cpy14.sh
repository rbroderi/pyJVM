#!/bin/bash
# N3 ticket 14, part 1: CPython's server tests class by class (CPython 3.15 reference, then pyJVM) through reg14.py.
# SAFETY (plan 2.3 E): started with `setsid -w` (own session), stdin /dev/null, SIGINT/HUP/QUIT reset, every class under
# timeout, leftover processes of the session listed and killed by pid after each run, no `-u network` (reg14.py turns the
# resources off). One run-lock slot is held for the whole script; one JVM at a time.
# Env: MODS="name name ..." picks entries (default: all); OUT=<dir name>.
. ~/pyjvm-env.sh
unset PYTHONDONTWRITEBYTECODE http_proxy https_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY all_proxy
TREE=~/pyjvm-n3-C
cd "$TREE" || exit 1
git log --oneline -1; git status --short | grep -v venv
export PYTHONPATH="$TREE"
. /mnt/e/pyjvm/work/n0/run_lock.sh
W=~/pyjvm-work/t14
O=$W/${OUT:-r1}; mkdir -p "$O" $W/cwd $W/bin
PYX="$TREE/.venv315/bin/python"
ln -sfn "$(readlink -f $PYX)" $W/bin/pyjvm
SCR=/mnt/e/pyjvm-work/wt-n3-C/work/n3/perf
export T14_TREE="$TREE" T14_TOOLS="$TREE/tools"
export PYJVM_CPYTHON_LIB=~/cpython/Lib PYJVM_CACHE=$W/c315 PYJVM_BUILD_CACHE=$W/bc
unset PYJVM_POSIX_FDS
cd $W/cwd
MYSID=$(ps -o sid= -p $$ | tr -d ' ')
[ "$MYSID" = "$$" ] || { echo "cpy14.sh: refusing to run outside its own session (use setsid -w)"; exit 1; }
leftovers() {
  ps -o pid=,ppid=,stat=,etimes=,cmd= -s "$MYSID" | awk -v me=$$ '$1 != me && $5 !~ /^\[?(ps|awk|bash)\]?$/ && $0 !~ /cpy14.sh/' > "$O/left.tmp"
  if [ -s "$O/left.tmp" ]; then echo "LEFTOVER:"; cat "$O/left.tmp"; awk '{print $1}' "$O/left.tmp" | while read p; do [ "$p" -gt 1 ] && kill -9 "$p" 2>/dev/null; done; fi
}
take_lock "n3 t14 cpython server tests"
run() {  # name, standin(0/1), then run_cpython_test args
  local n=$1 si=$2; shift 2
  local p=$PATH
  [ "$si" = 1 ] && export PATH=$W/bin:$PATH
  echo "== $n $(date +%T) load $(cut -d' ' -f1-3 /proc/loadavg)"
  perl -e '$SIG{INT}=$SIG{HUP}=$SIG{QUIT}="DEFAULT"; exec @ARGV' timeout -k 20 960 "$PYX" "$SCR/run14.py" --python "$PYX" --timeout 900 --save "$O/$n" "$@" > "$O/$n.txt" 2>&1 < /dev/null
  echo "rc=$? $(date +%T)"; grep -v "^DIFF\|^Note\|^stage" "$O/$n.txt" | tail -4
  PATH=$p
  leftovers
}
ALL="ss_SocketServerTest ss_ErrorHandlerTest ss_SocketWriterTest ss_MiscTestCase ss_TestModule
hs_TestSSLDisabled hs_BaseHTTPServerTestCase hs_HTTP09ServerTestCase hs_BaseHTTPSServerTestCase hs_RequestHandlerLoggingTestCase hs_RequestHandlerColorizedLoggingTestCase hs_SimpleHTTPServerTestCase hs_BaseHTTPRequestHandlerTestCase hs_SimpleHTTPRequestHandlerTestCase hs_MiscTestCase hs_ScriptTestCase hs_CommandLineTestCase hs_CommandLineRunTimeTestCase hs_TestModule
hl_HeaderTests hl_HttpMethodTests hl_TransferEncodingTest hl_BasicTest hl_ExtendedReadTest hl_ExtendedReadTestContentLengthKnown hl_ExtendedReadTestChunked hl_OfflineTest hl_SourceAddressTest hl_TimeoutTest hl_PersistenceTest hl_HTTPSTest hl_RequestBodyTest hl_HTTPResponseTest hl_TunnelTests
sp_large_input sp_large_input_standin hs_CommandLineRunTimeTestCase_standin"
for m in ${MODS:-$ALL}; do
  case $m in
    ss_*) c=${m#ss_}; run $m 0 -k ".$c." test_socketserver ;;
    hang_get) T14_DESELECT_FILE=/dev/null run $m 0 --timeout 150 -k ".RequestHandlerLoggingTestCase.test_get" test_httpservers ;;
    hang_err) T14_DESELECT_FILE=/dev/null run $m 0 --timeout 150 -k ".RequestHandlerLoggingTestCase.test_err" test_httpservers ;;
    hang_ccolor) T14_DESELECT_FILE=/dev/null run $m 0 --timeout 150 -k ".RequestHandlerColorizedLoggingTestCase.test_get" test_httpservers ;;
    hs_*_standin) c=${m#hs_}; c=${c%_standin}; run $m 1 -k ".$c." test_httpservers ;;
    hs_*) c=${m#hs_}; run $m 0 -k ".$c." test_httpservers ;;
    hl_*) c=${m#hl_}; run $m 0 -k ".$c." test_httplib ;;
    sp_large_input) run $m 0 -k test_communicate_timeout_large_input test_subprocess ;;
    sp_large_input_standin) run $m 1 -k test_communicate_timeout_large_input test_subprocess ;;
  esac
done
drop_lock
find $W ~/pyjvm-n3-C /tmp -maxdepth 3 -newer "$O" -name 'hs_err*' 2>/dev/null
find $W ~/pyjvm-n3-C /tmp -maxdepth 3 -newer "$O" -name 'replay_pid*' 2>/dev/null
echo DONE $(date +%T)
