# N6 ctypes ticket 17: consumers of ctypes and the status files

Evidence: `tests/conformance/ctypes_consumers.py` (compared with the host CPython of each lane, 3.15, 3.14 and 3.13, on
Windows and on Linux/WSL), and `STDLIB_STATUS.md` with `tools/stdlib_manifest.json` regenerated in WSL by
`tools/stdlib_status.py all --lane 3.13` and `--lane 3.15` (`-j 1`, fresh `--work`, then `manifest` and `report`; Ubuntu 24.04,
reference interpreters 3.13.18 and 3.15.2). Nothing in the two status files was edited by hand.

"Verified" below means the case compares a behaviour with CPython on that lane and OS. "Not verified" means the module was only
imported (status row `smoke`: it imports from the jar and its public names and a short check match CPython) or not even that.

## Modules that left `missing-native: _ctypes`

The first table of the old report had 11 rows (lane 3.13), the second 12 (lane 3.15). New state, from the regenerated manifest:

| Module | 3.13 | 3.15 | What is verified |
|---|---|---|---|
| `ctypes` | smoke | imports (names differ: `c_double_complex`, `c_float_complex`, `c_longdouble_complex` missing) | complex types are outside this group (plan 1.7) |
| `ctypes.util` | smoke | smoke | `find_library` (missing name, PATH search on Windows with `kernel32`, `"c"`/`"m"` through `find_msvcrt` with `sys.version` pinned, `find_library("c")` loads and calls `strlen` on Linux through `subprocess`/`ldconfig`), `find_msvcrt` |
| `ctypes.wintypes` | smoke | smoke | sizes against `struct.calcsize`, bases, aliases, `VARIANT_BOOL`, `RECT`, `POINT`, `SIZE`, `MSG`, `FILETIME`, `WIN32_FIND_DATAA`, pointer aliases |
| `ctypes._endian` | smoke | smoke | big and little endian structures, unions, simple types (`__ctype_be__`), arrays, bit-fields, `_pack_`, error texts |
| `ctypes._layout` | n/a (3.14+) | smoke | `round_up`, `round_down`, `_layout_` values `ms` and `gcc-sysv`, the unknown-layout error (case runs on 3.14 and 3.15) |
| `ctypes._aix` | smoke | smoke | import, names, `find_shared` on a missing path. Not verified: anything that runs `dump` (AIX only) |
| `ctypes.macholib` | smoke | smoke | import only, not verified |
| `ctypes.macholib.dyld`, `.dylib`, `.framework` | smoke | smoke | the pure-string helpers (`dylib_info`, `framework_info`) and the errors of `dyld_find` and `framework_find`. Not verified: any search that finds a real macOS library |
| `_pyrepl._minimal_curses` | smoke (3.13 only; the module is gone in 3.15) | n/a | import result on both OSes (what CPython does is what pyJVM does; on Windows both raise `ModuleNotFoundError`) |
| `_pyrepl.windows_console` | missing-native: msvcrt (unchanged; Linux row) | missing-native: unicodedata | **new blocker, not fixed here**: `unicodedata` does not exist on pyJVM, so this module (it imports `ctypes` and `ctypes.wintypes` fine) stops one import later. Measured on the JVM on Windows (3.15, 3.14, 3.13): `import _pyrepl.windows_console` raises `ModuleNotFoundError: No module named 'unicodedata'` on every lane, where CPython imports it. Nothing past the import is verified |
| `multiprocessing.sharedctypes` | missing-native: mmap | missing-native: mmap | **new blocker, not fixed here**: `multiprocessing.heap` needs `mmap`. The 1.7 consequence therefore shows earlier than expected: the module does not even import, so `RawValue`, `RawArray` and `copy` are not reachable. When `mmap` exists they will still fail in `from_buffer` (1.7). Not verified |

## Other rows that changed in the status files

- `_ios_support` (both lanes): `smoke` became `runtime-error: ImportError: ObjC runtime library couldn't be loaded`. The module is
  iOS-only; it now gets as far as `cdll.LoadLibrary(find_library("objc"))`, fails, and raises that `ImportError`. The reference
  interpreter does exactly the same on Linux (checked by running the import on the 3.13 reference). The tool classifies any
  `ImportError` that is not "No module named" as `runtime-error` even when the reference cannot import the module either, so the row
  reads as a failure although behaviour agrees with CPython. Cause of the change: before, `from ctypes import ...` failed on pyJVM,
  so the module set `objc = None` and imported; CPython fails on non-Apple hosts, and `compare_probe`
  (`tools/stdlib_status.py:537-538`) scores "JVM imports, host fails" as `smoke`. Now ctypes imports, `LoadLibrary` of objc raises
  `OSError`, and the module turns that into the `ImportError` CPython also raises; `probe_one` (`:567-568`) does not check whether
  the host failed too. So pyJVM is now correct and the row is a tool artifact. No change to the tool was made (not owned by this ticket).
- `ctypes` 3.15: `compiles` became `imports` (the complex-type names above).
- Header counts: smoke 453 to 462 (3.13) and 473 to 481 (3.15); every other changed row is in the lists above. The manifest diff is
  28 lines: the 11 and 12 `_ctypes` rows, `_ios_support`, `_pyrepl.windows_console` 3.15 and `multiprocessing.sharedctypes`.

## `uuid`

Already `smoke` before this ticket. The case runs `uuid1` (with a fixed node and clock sequence), `uuid3`, `uuid4`, `uuid5`, `getnode`,
fields and conversions, plus `uuid6`/`uuid7`/`uuid8` on 3.14+. The values equal CPython's on all lanes and both OSes. Which
code path `uuid1` and `getnode` take on pyJVM (ctypes, `subprocess` or a fallback) was not traced: not verified.

## Differences found while writing the case (not fixed, not rows of the case)

- `sys.version` on pyJVM has no `MSC v.` part, so `ctypes.util._get_build_version()` returns 6 and `find_msvcrt()` returns
  `'msvcrt.dll'` (and `find_library('c')` the same) on Windows, where CPython 3.13 to 3.15 return `None`. The case pins `sys.version`
  for those rows. Reported for the owner of `sys` (core file, not in this ticket).
- A call with a missing positional argument says `f() missing required positional argument: 'name'` on pyJVM and
  `f() missing 1 required positional argument: 'name'` on CPython (seen through `ctypes.util.find_library()`). Runtime gap, not ctypes;
  the row was left out of the case.
