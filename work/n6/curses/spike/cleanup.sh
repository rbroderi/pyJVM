#!/bin/bash
# Reset the WSL clone of slot B to n6 (only what the spike added), remove the spike's own scratch caches, report state.
cd ~/pyjvm-n5-B || exit 1
git checkout -- .
git clean -fdq -e '.venv31*' -- runtime pyjvm315 tests tools work
echo "WSL git status (the .venv31* folders were untracked before this ticket):"
git status --short
git log --oneline -1
rm -rf ~/pyjvm-work/bc-n6c1-B-315 ~/pyjvm-work/c-n6c1-B-315 ~/pyjvm-work/n6c1-cls
echo "hs_err files:"
find ~/pyjvm-n5-B /mnt/e/pyjvm-work/n6/curses/t1 /mnt/e/pyjvm-work/wt-n5-B -name 'hs_err*' 2>/dev/null
echo "lock files:"
ls /mnt/e/pyjvm-work/run.lock* 2>&1
