#!/bin/sh
# Re-creates work/n6/ctypes/measure/src/<tag>/ from a local CPython checkout (no network).
# usage: sh getsrc.sh [path-to-cpython-checkout]     (default /e/cpython; in WSL /mnt/e/cpython)
# For each pinned tag: Modules/_ctypes/, Lib/ctypes/ and Lib/test/test_ctypes/ exactly as `git archive` writes them.
set -e
CPY=${1:-${CPYTHON:-/e/cpython}}
HERE=$(cd "$(dirname "$0")" && pwd)
for tag in v3.13.18 v3.14.10 v3.15.2; do
  d="$HERE/src/$tag"
  rm -rf "$d"
  mkdir -p "$d"
  git -C "$CPY" archive "$tag" Modules/_ctypes Lib/ctypes Lib/test/test_ctypes | tar -x -C "$d"
  echo "$tag: $(find "$d" -type f | wc -l) files, commit $(git -C "$CPY" rev-parse "$tag^{commit}")"
done
