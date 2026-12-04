#!/bin/bash
# N5 planning: CPython-only test counts (no JVM run). usage: bash cpy_counts.sh
cd ~/pyjvm-c1-A || exit 1
mkdir -p /tmp/n5corp
[ -e /tmp/n5corp/test ] || ln -s ~/cpython/Lib/test /tmp/n5corp/test
for v in 315 314 313; do
for m in test_codecencodings_iso2022 test_multibytecodec test_codecencodings_jp test_codecencodings_cn test_codecencodings_kr test_codecencodings_hk test_codecencodings_tw; do
  PYTHONPATH=/tmp/n5corp timeout 300 .venv$v/bin/python -m unittest -v test.$m > /tmp/n5_$v_$m.txt 2>&1
  echo "== $v $m rc=$? $(grep -E '^Ran |^OK|^FAILED' /tmp/n5_$v_$m.txt | tr '\n' ' ')"
  if [ "$v" = 315 ]; then grep -E "iso2022|ISO2022" /tmp/n5_$v_$m.txt | grep -c "ok$"; grep -E "skipped" /tmp/n5_$v_$m.txt | head -5; fi
done
done
PYTHONPATH=/tmp/n5corp timeout 300 .venv315/bin/python -m unittest -v test.test_multibytecodec 2>&1 | grep -E "\.\.\." | cut -c1-150
