# SPDX-License-Identifier: GPL-3.0-or-later
"""cmp.py A B [width]: line diff of two probe outputs with CR stripped; prints the number of differing lines."""
import difflib
import sys

a = open(sys.argv[1], encoding="utf-8", errors="replace").read().replace("\r", "").splitlines()
b = open(sys.argv[2], encoding="utf-8", errors="replace").read().replace("\r", "").splitlines()
w = int(sys.argv[3]) if len(sys.argv) > 3 else 400
n = 0
for line in difflib.unified_diff(a, b, lineterm="", n=0):
    if line.startswith(("---", "+++", "@@")):
        continue
    n += 1
    print(line[:w].encode("ascii", "backslashreplace").decode())
print("differing lines:", n)
