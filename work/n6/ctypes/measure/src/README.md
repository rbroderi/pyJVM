# CPython reference sources for the N6 `_ctypes` group

Read-only copies of CPython's `Modules/_ctypes/`, `Lib/ctypes/` and `Lib/test/test_ctypes/` at the three tags the
lanes track:

| Lane | Tag |
| --- | --- |
| 3.13 | `v3.13.18` |
| 3.14 | `v3.14.10` |
| 3.15 | `v3.15.2` |

They are made by `../getsrc.sh` from a local CPython checkout (`git archive`; no network) and are used only to read
and to cite line numbers in `../lane_rows.tsv`. Nothing here is built, imported or shipped.

Licence: these files are CPython's and are under the Python Software Foundation License Version 2 (see
`THIRD_PARTY_LICENSES`, section 1, and CPython's `LICENSE`). They are not pyJVM-authored and carry no pyJVM
SPDX line. The runtime copy of one of them (`Lib/ctypes/_layout.py` as `_layout313.py`) is made by ticket 13 under
its own PSF-2.0 header.
