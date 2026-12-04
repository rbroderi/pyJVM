#!/bin/bash
# N6 planning: CPython-only counts of CPython's own sqlite3 tests (no JVM run), through the C1 resource guard.
# usage: bash cpy_counts.sh      (WSL; writes only under ~/pyjvm-work/n6/plan and the planner's Windows scratch)
cd ~/pyjvm-n5-A || exit 1
W=~/pyjvm-work/n6/plan
mkdir -p $W/corp
[ -e $W/corp/test ] || ln -s ~/cpython/Lib/test $W/corp/test
OUT=/mnt/e/pyjvm-work/n6/plan/cpy_counts
mkdir -p $OUT
cd $W
for m in test_sqlite3.test_dbapi test_sqlite3.test_userfunctions test_sqlite3.test_types test_sqlite3.test_transactions test_sqlite3.test_regression test_sqlite3.test_hooks test_sqlite3.test_factory test_sqlite3.test_cli test_sqlite3.test_backup test_sqlite3.test_dump test_dbm_sqlite3; do
  s=$(date +%s)
  PYTHONPATH=$W/corp timeout 600 ~/pyjvm-n5-A/.venv315/bin/python ~/pyjvm-n5-A/work/c1/regrtest_guard.py $m > $OUT/$m.txt 2> $OUT/$m.err
  rc=$?
  e=$(date +%s)
  echo "$m rc=$rc $((e-s))s $(grep '^SUMMARY' $OUT/$m.txt) statuses: $(grep '^RESULT' $OUT/$m.txt | awk '{print $3}' | sort | uniq -c | tr '\n' ' ')"
done
ls $W
