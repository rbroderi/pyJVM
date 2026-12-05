#!/bin/bash
. ~/pyjvm-env.sh
cd ~/pyjvm-n5-B || exit 1
out=$(mktemp -d)
timeout 600 javac --release 25 -d "$out" runtime/pyjvm315/parser/*.java runtime/pyjvm315/runtime/*.java 2>&1 | head -40
echo "javac rc=${PIPESTATUS[0]}"
rm -rf "$out"
