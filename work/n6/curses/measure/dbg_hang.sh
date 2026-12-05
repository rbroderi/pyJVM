#!/bin/bash
# Debug helper (ticket 0): run one probe under faulthandler with a 25 s traceback dump, same isolation as run_sections_wsl.sh.
# usage: dbg_hang.sh <measure dir> <probe file> <lane 313|314|315>
M=$1
P=$2
V=$3
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
cd "$T" || exit 1
PYTHONPATH=$M setsid -w timeout -k 5 60 ~/pyjvm-n5-A/.venv$V/bin/python -c "
import faulthandler, runpy
faulthandler.dump_traceback_later(25, exit=True)
runpy.run_path('$M/$P', run_name='__main__')
" < /dev/null > "$T/out" 2> "$T/err"
echo "exit $?"
tail -n 25 "$T/err"
