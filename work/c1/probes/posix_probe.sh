#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# CPython-only measurement (no JVM, no lock): the POSIX probe on the three reference interpreters.
D="$1"
for v in 313 314 315; do
  timeout 90 setsid -w ~/pyjvm-n0/.venv$v/bin/python "$D/posix_probe.py" > "$D/posix-$v.txt" 2>&1 < /dev/null
  echo "$v exit $?"
done
