#!/bin/bash
# does the uv CPython build export the sqlite3 C API from a shared object? (read-only)
B=~/.local/share/uv/python/cpython-3.15-linux-x86_64-gnu
ls -l $B/lib/*.so* 2>&1 | head -5
ls $B/lib/python3.15/lib-dynload 2>/dev/null | grep -i sqlite
for f in $B/lib/libpython3.15.so.1.0 $B/bin/python3.15; do
  echo "$f: $(nm -D --defined-only $f 2>/dev/null | grep -c ' sqlite3_') exported sqlite3_ symbols; $(nm -D --defined-only $f 2>/dev/null | grep -c ' T ') exported functions"
done
nm -D --defined-only $B/bin/python3.15 2>/dev/null | grep ' sqlite3_open_v2\| sqlite3_libversion$'
grep -n "sqlite" /mnt/e/cpython/Lib/test/test_sqlite3/util.py 2>/dev/null | head -5
grep -rn "requires\|skipUnless\|skipIf\|check_disallow\|gc_collect\|ResourceWarning\|getrefcount\|subprocess\|script_helper\|threading_helper\|catch_unraisable" /mnt/e/cpython/Lib/test/test_sqlite3/*.py | awk -F: '{print $1}' | sort | uniq -c
for k in gc_collect ResourceWarning catch_unraisable getrefcount "weakref" "check_tracebacks" "threading" "subprocess\|script_helper\|spawn_python"; do echo "$k: $(grep -rn "$k" /mnt/e/cpython/Lib/test/test_sqlite3/*.py | wc -l)"; done
grep -n "skip" /mnt/e/cpython/Lib/test/test_sqlite3/*.py | cut -c1-200 | head -40
