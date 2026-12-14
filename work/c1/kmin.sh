#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# C1 K-min (plan 2.2), Linux/WSL. usage:
#   PYJVM_TREE=~/pyjvm-c1-A [KMIN_STEPS="..."] [KMIN_COMPILER=1] [KMIN_CORE_TIMEOUT=3600] bash work/c1/kmin.sh [new-case ...]
# Steps (KMIN_STEPS, default "javac methodsize new core old lmin", plus "pytest" when KMIN_COMPILER=1):
#   javac       javac --release 25 of parser + runtime into a scratch dir outside the repo
#   methodsize  python -m pyjvm315.methodsize --runtime   (must report 0 methods over 8000 bytes)
#   new         each given new case, alone, on 315, 314, 313 (timeout 300 each; the first case 900, cold cache),
#               then two more runs on 315
#   core        the core set on 3.15: every case whose name starts with class_ metaclass_ exception excgroup_ oserror_
#               generator async subclass_ slots_ super_ hash_ bytes_ bytearray_ builtin unittest_ typing_ weakref_
#               private_ annotations_, plus callable_dunder_call frame_globals_native thread_exit (one run, timeout
#               KMIN_CORE_TIMEOUT, default 3600)
#   old         on 3.14 and 3.13: callable_dunder_call exception_builtin_name_shadow frame_globals_native
#               class_keyword_forwarding exception_classes unittest_mock_basic
#   lmin        N3's L-min on three lanes: io_files io_posix io_memory os_fchmod os_putenv os_platform select_files
#               signal_basic encoding_defaults
#   pytest      pytest tests/test_selfhost.py tests/test_exec_backend.py (when compiler.py changed), --timeout 600
#               inside an overall timeout 1800
# Every JVM run takes a run-lock slot (conf_cases.sh and the pytest step do it). Never start two K-min runs at once.
# Logs and the pass list: ~/pyjvm-work/logs/kmin-<tree>-<commit>/ (passlist.txt: "step lane case STATUS"; summary.txt).
# Run it as: setsid -w perl -e '$SIG{HUP}=$SIG{QUIT}="DEFAULT"; exec @ARGV' bash work/c1/kmin.sh ... < /dev/null
. ~/pyjvm-env.sh
unset PYTHONDONTWRITEBYTECODE
TREE=${PYJVM_TREE:-$HOME/pyjvm-c1-A}
cd "$TREE" || exit 1
export PYTHONPATH="$TREE" PYJVM_TREE="$TREE"
# runtime builds keep the compiled stdlib entries in the tree's git-ignored cache, never in ~/.cache/pyjvm-native
export PYJVM_STDLIB_CACHE="$TREE/.pyjvm-cache/stdlib"
N=$(basename "$TREE")
W=~/pyjvm-work
L=$W/logs/kmin-$N-$(git rev-parse --short HEAD)
CASES=$W/logs/cases-$N
mkdir -p "$L" "$CASES"
: > "$L/passlist.txt"
: > "$L/summary.txt"
. "$TREE/work/n0/run_lock.sh"
PY13="$TREE/.venv313/bin/python"
CONF="$TREE/work/n0/conf_cases.sh"
STEPS=${KMIN_STEPS:-"javac methodsize new core old lmin"}
[ -n "$KMIN_COMPILER" ] && case " $STEPS " in *" pytest "*) ;; *) STEPS="$STEPS pytest";; esac
want() { case " $STEPS " in *" $1 "*) return 0;; esac; return 1; }
say() { echo "$@" | tee -a "$L/summary.txt"; }

classify() {   # classify STEP MARKER LANES CASES...  -> appends to passlist.txt and prints the counts
  local step=$1 marker=$2 lanes=$3 lane c f st np=0 nf=0 ns=0 nm=0
  shift 3
  for lane in $lanes; do
    for c in "$@"; do
      f=$CASES/$lane-$c.out
      if [ ! -f "$f" ] || [ ! "$f" -nt "$marker" ]; then st=MISSING; nm=$((nm+1))
      elif grep -qE '^(FAIL|ERROR)' "$f"; then st=FAIL; nf=$((nf+1))
      elif grep -qE '^PASS' "$f"; then st=PASS; np=$((np+1))
      elif grep -qE '^SKIP' "$f"; then st=SKIP; ns=$((ns+1))
      else st=MISSING; nm=$((nm+1)); fi
      echo "$step $lane $c $st" >> "$L/passlist.txt"
    done
  done
  say "$step: $np PASS, $nf FAIL, $ns SKIP (version-gated), $nm MISSING (no result: timeout or crash)"
}

runcases() {   # runcases SECONDS "LANES" CASES...   (one conf_cases.sh call under an overall timeout, own session)
  local secs=$1 lanes=$2
  shift 2
  LANES="$lanes" timeout -k 60 "$secs" perl -e '$SIG{HUP}=$SIG{QUIT}="DEFAULT"; exec @ARGV' bash "$CONF" "$@" < /dev/null > "$L/last_run.out" 2>&1
  local rc=$?
  cat "$L/last_run.out" >> "$L/all_runs.out"
  if [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; then
    say "TIMEOUT ($secs s) in: lanes=$lanes cases=$*"
    show_locks "timeout"
  fi
  return $rc
}

show_locks() {   # after a timeout or kill: which run-lock slot files are still there (a killed run may leave its own)
  local f held=""
  for f in "$PYJVM_LOCK" "$PYJVM_LOCK.2" "$PYJVM_LOCK.3"; do
    [ -f "$f" ] && held="$held [$(basename "$f"): $(cat "$f")]"
  done
  say "run-lock slot files after $1:${held:- none}"
}

say "K-min at $(git log --oneline -1) in $TREE, steps: $STEPS, started $(date +%T)"

if want javac; then
  out=$(mktemp -d)
  # plus the vendored Java libraries (plan q2g2 D5) that runtime classes import
  vendor=$(find runtime/pyjvm315/vendor -name '*.java' 2>/dev/null)
  if timeout 900 javac --release 25 -d "$out" runtime/pyjvm315/parser/*.java runtime/pyjvm315/runtime/*.java $vendor > "$L/javac.log" 2>&1; then
    say "javac: clean ($(find "$out" -name '*.class' | wc -l) classes)"
    echo "javac - - PASS" >> "$L/passlist.txt"
  else
    say "javac: FAILED (see $L/javac.log)"
    echo "javac - - FAIL" >> "$L/passlist.txt"
  fi
  rm -rf "$out"
fi

if want methodsize; then
  timeout 900 "$PY13" -m pyjvm315.methodsize --runtime > "$L/methodsize.log" 2>&1
  say "methodsize: $(tail -n 1 "$L/methodsize.log")"
  tail -n 1 "$L/methodsize.log" | grep -q ' 0 over 8000' && echo "methodsize - - PASS" >> "$L/passlist.txt" || echo "methodsize - - FAIL" >> "$L/passlist.txt"
fi

if want new; then
  if [ "$#" -eq 0 ]; then
    say "new: no cases given"
  else
    marker=$L/marker.new; touch "$marker"
    # The first case on each lane may fill a cold stdlib cache (any compiler.py change invalidates it; a cold 3.15
    # fill takes about 5 min under load, plan 7 C1-F7), so it gets 900 s; every later run keeps 300 s.
    first=1
    for c in "$@"; do
      if [ "$first" = 1 ]; then secs=900; first=0; else secs=300; fi
      for lane in 315 314 313; do runcases "$secs" "$lane" "$c"; done
    done
    classify new "$marker" "315 314 313" "$@"
    for rep in 2 3; do
      marker=$L/marker.new$rep; touch "$marker"
      for c in "$@"; do runcases 300 315 "$c"; done
      classify "new-run$rep" "$marker" 315 "$@"
    done
  fi
fi

if want core; then
  CORE=$(ls tests/conformance | sed 's/[.]py$//' | sort -u | grep -E '^(class_|metaclass_|exception|excgroup_|oserror_|generator|async|subclass_|slots_|super_|hash_|bytes_|bytearray_|builtin|unittest_|typing_|weakref_|private_|annotations_)')
  CORE="$CORE callable_dunder_call frame_globals_native thread_exit"
  CORE=$(echo $CORE | tr ' ' '\n' | sort -u | tr '\n' ' ')
  echo "$CORE" > "$L/core_cases.txt"
  say "core: $(echo $CORE | wc -w) cases on 3.15"
  marker=$L/marker.core; touch "$marker"
  runcases "${KMIN_CORE_TIMEOUT:-3600}" 315 $CORE
  classify core "$marker" 315 $CORE
fi

if want old; then
  OLD="callable_dunder_call exception_builtin_name_shadow frame_globals_native class_keyword_forwarding exception_classes unittest_mock_basic"
  marker=$L/marker.old; touch "$marker"
  runcases 1800 "314 313" $OLD
  classify old "$marker" "314 313" $OLD
fi

if want lmin; then
  LMIN="io_files io_posix io_memory os_fchmod os_putenv os_platform select_files signal_basic encoding_defaults"
  marker=$L/marker.lmin; touch "$marker"
  runcases 2400 "315 314 313" $LMIN
  classify lmin "$marker" "315 314 313" $LMIN
fi

if want pytest; then
  PYTEST_TO=""
  "$PY13" -c 'import pytest_timeout' > /dev/null 2>&1 && PYTEST_TO="--timeout 600"
  take_lock "kmin $N pytest"
  timeout -k 60 1800 perl -e '$SIG{HUP}=$SIG{QUIT}="DEFAULT"; exec @ARGV' "$PY13" -m pytest tests/test_selfhost.py tests/test_exec_backend.py -q -p no:cacheprovider -rfE $PYTEST_TO < /dev/null > "$L/pytest.log" 2>&1
  rc=$?
  drop_lock
  { [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; } && { say "pytest: TIMEOUT (1800 s)"; show_locks "pytest timeout"; }
  say "pytest (selfhost, exec_backend): exit $rc: $(tail -n 1 "$L/pytest.log")"
  echo "pytest - - $([ $rc -eq 0 ] && echo PASS || echo FAIL)" >> "$L/passlist.txt"
fi

say "K-min done $(date +%T); pass list: $L/passlist.txt"
