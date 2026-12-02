#!/bin/bash
# usage: bash launch_t0.sh MODULE...   (each module in its own session, one after another)
S=~/pyjvm-work/n5/t0
mkdir -p $S
for f in run_t0.py cpy_t0.sh; do tr -d '\r' < /mnt/e/pyjvm-work/n5/t0/$f > $S/$f; done
for m in "$@"; do
  setsid -w perl -e '$SIG{HUP}=$SIG{QUIT}="DEFAULT"; exec @ARGV' bash $S/cpy_t0.sh $m $m < /dev/null
done
echo "ALL DONE $(date +%T)"
