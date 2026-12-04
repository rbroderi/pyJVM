#!/bin/bash
# copies CPython's _sqlite C sources (three tags) and Lib/sqlite3 into the planner's scratch; read-only on the checkout
set -e
OUT=/e/pyjvm-work/n6/plan/src
cd /e/cpython
for tag in v3.13.18 v3.14.10 v3.15.2; do
  mkdir -p $OUT/$tag/clinic $OUT/$tag/lib
  for f in blob.c blob.h connection.c connection.h cursor.c cursor.h microprotocols.c microprotocols.h module.c module.h prepare_protocol.c row.c statement.c statement.h util.c util.h clinic/connection.c.h clinic/cursor.c.h clinic/module.c.h clinic/blob.c.h clinic/row.c.h; do
    git show $tag:Modules/_sqlite/$f > $OUT/$tag/$f 2>/dev/null || echo "missing $tag $f"
  done
  for f in __init__.py dbapi2.py dump.py __main__.py _completer.py; do
    git show $tag:Lib/sqlite3/$f > $OUT/$tag/lib/$f 2>/dev/null || echo "missing $tag lib/$f"
  done
  git show $tag:Lib/dbm/sqlite3.py > $OUT/$tag/lib/dbm_sqlite3.py
done
wc -l $OUT/v3.15.2/*.c | tail -12
echo "== diffstat 3.13 -> 3.14"
git diff --stat v3.13.18 v3.14.10 -- Modules/_sqlite Lib/sqlite3 Lib/dbm/sqlite3.py | tail -30
echo "== diffstat 3.14 -> 3.15"
git diff --stat v3.14.10 v3.15.2 -- Modules/_sqlite Lib/sqlite3 Lib/dbm/sqlite3.py | tail -30
echo "== HEAD vs 3.15.2"
git diff --stat v3.15.2 HEAD -- Modules/_sqlite Lib/sqlite3 Lib/test/test_sqlite3 | tail -5
