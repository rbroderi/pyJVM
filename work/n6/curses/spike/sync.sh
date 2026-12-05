#!/bin/bash
# Move the slot's diff (Windows worktree wt-n5-B) into the WSL clone: reset the clone's tracked files, then git apply the patch.
set -e
cd ~/pyjvm-n5-B
git checkout -- .
git clean -fdq -e '.venv31*' -- runtime pyjvm315 tests tools work
git apply /mnt/e/pyjvm-work/n6/curses/t1/t1.patch
git status --short
