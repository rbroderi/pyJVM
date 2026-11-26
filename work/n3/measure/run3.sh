#!/bin/bash
# Static inventory of CPython's socket-related tests (reads the corpus, executes nothing from it).
cd /mnt/e/pyjvm-work/n3
(cd ~/cpython && git rev-parse --short HEAD) > inv.txt 2>&1
~/pyjvm-n0/.venv315/bin/python inv.py ~/cpython/Lib >> inv.txt 2>&1
wc -l inv.txt; head -1 inv.txt
