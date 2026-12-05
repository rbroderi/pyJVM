#!/bin/bash
# Warm the runtime build cache (and the stdlib cache with a trivial script) before the timed pty runs.
. /mnt/e/pyjvm-work/n6/curses/t1/common.sh
take_lock "n6c1-B prep"
timeout -k 10 1500 "$PY" -c "
import os, sys
sys.path.insert(0, os.environ['PYJVM_TREE'])
from pathlib import Path
from pyjvm315.selfhost import cached_build
print(cached_build(Path(os.environ['PYJVM_BUILD_CACHE']), selfhosted=True))
" > "$T1/logs/prep.log" 2>&1
echo "prep rc=$?"
drop_lock
tail -3 "$T1/logs/prep.log"
