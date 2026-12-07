# Cost of `import _ctypes` and `import ctypes` (N6 ctypes ticket 10b, 2026-12-06)

Measured at the 10b diff on top of `ctypes` f422cdd. Windows 11 and WSL Ubuntu on the same machine; the JVM starts from the
built runtime directory (`ConformanceMain`, `-Xmx1g -Xss64m`), the stdlib is the lane's own. Seconds, one run each; the
program times only the `import` statement, "wall" is the whole process.

"Cold" is an empty `PYJVM_CACHE` directory, "warm" the same directory after the cold run.

| OS | Lane | `import _ctypes` cold | `import _ctypes` warm | `import ctypes` cold | `import ctypes` warm |
| --- | --- | --- | --- | --- | --- |
| Windows | 3.15 | 46.6 | 0.36 | 59.7 | 0.38 |
| Windows | 3.14 | 30.6 | 0.36 | 59.4 | 0.40 |
| Windows | 3.13 | 29.7 | 0.36 | 52.9 | 0.41 |
| Linux | 3.15 | 40.4 | 0.44 | 51.5 | 0.47 |
| Linux | 3.14 | 26.4 | 0.44 | 50.7 | 0.49 |
| Linux | 3.13 | 24.8 | 0.43 | 45.4 | 0.48 |

Before ticket 10b (ticket 10's report, 3.15): cold `import ctypes` 104 s on Windows and 69 s on Linux, warm 0.6 s.

## Where the cold time goes now

The package's own thirteen files cost nothing at the first import: every module is a `bundled <_ctypes...>` hit and the
`miss <_ctypes` line is gone. The remaining cold time is the stdlib modules that the package imports and that are compiled
in the JVM on an empty cache like every other stdlib module: `types`, `weakref` (`_weakrefset`, `_collections_abc`, `abc`,
`_py_abc`), `struct`, `os` (`stat`, `ntpath` or `posixpath`, `genericpath`), plus importlib's bootstrap. A program that
imports only those (`import types, weakref, struct, os`) takes 63 s cold on Windows 3.15, more than `import _ctypes` itself.
`import ctypes` adds CPython's `Lib/ctypes/*.py`, compiled the ordinary way (reported, not gated).

**Summary.** A release build's cold whole-process import (empty cache, nothing imported first) takes about 47 to 60 s. The
package's own modules take 0.04 to 0.08 s of that (measured with the stdlib modules already imported, on every lane and OS,
also with `PYJVM_CACHE=off`; `tests/test_ctypes_bundle.py` prints it as `package_import_seconds`, and the whole process as
`process_seconds`; it asserts only that every package module is `bundled`, not a time).

With the stdlib jar (`PYJVM_STDLIB_JAR`, the reviewer's measurement) the cold whole-process import takes 13.3 to 13.7 s on
Windows 3.15, with 3 frozen modules still compiling in-process.

The plan's "cold first `import _ctypes` under 10 s" is therefore not met for the whole process by ticket 10b. Ticket 10c owns
getting under 10 s (it ships the stdlib jar and bundles the frozen modules).

## Build time (`build_runtime`, 3.15, javac and helper from the cache)

| OS | before | after | the new step |
| --- | --- | --- | --- |
| Windows | 3.8 s | 6.0 s | 2.2 s |
| Linux | 3.5 s | 4.7 s | 1.2 s |

("Before" is the total minus the timed step; the step does nothing but add itself.)

# Ticket 10c: every shipped source precompiled (2026-12-07)

`build_runtime` now writes `pyjvm315/runtime/stdlib/stdlib<major><minor>.jar` (the lane's whole `Lib` plus importlib's
frozen modules, `pyjvm315.stdlib_bundle`), `build.key`, and entries for `cjk/*.py`, `_typing` and the jar finder's helper.
The runtime finds the archive next to its own classes (also inside one packed jar) with no environment variable.

Whole-process seconds (`ConformanceMain`, `-Xmx1g -Xss64m`, the lane's own Lib), one run each. "Before" is `ctypes`
0c56052 (Windows: E:\pyjvm at that commit's runtime), "after" the 10c diff. Cold = empty `PYJVM_CACHE`; warm = after it.

| OS | Lane | `print(1)` cold before / after | `import ctypes` cold before / after | warm after | `import encodings.cp932` cold before / after | warm after |
| --- | --- | --- | --- | --- | --- | --- |
| Windows | 3.15 | 0.1 / 0.1 | 68.5 / 0.5 | 0.5 | 26.3 / 0.3 | 0.3 |
| Windows | 3.14 | 0.1 / 0.1 | 76.9 / 0.6 | 0.6 | 26.6 / 0.4 | 0.4 |
| Windows | 3.13 | 0.1 / 0.1 | 59.8 / 0.6 | 0.6 | 25.1 / 0.4 | 0.4 |
| Linux | 3.15 | 0.3 / 0.2 | 58.5 / 0.6 | 0.7 | 24.3 / 0.5 | 0.5 |
| Linux | 3.14 | 0.2 / 0.2 | 56.5 / 0.6 | 0.6 | 26.8 / 0.4 | 0.4 |
| Linux | 3.13 | 0.3 / 0.2 | 51.2 / 0.6 | 0.6 | 22.2 / 0.4 | 0.4 |

With `PYJVM_CACHE_VERBOSE=1` and an empty cache, none of the cold runs after the change prints a `miss` line (before: 15 to
18 for ctypes, 8 or 9 for cp932). `print(1)` imports nothing that compiles, before or after. Code made at run time
(`namedtuple`'s `eval`, `miss <string>`) still compiles; it is not a shipped source.

## Build time and archive size

| OS | Lane | `build_runtime` before | after, empty stdlib build cache (stdlib step) | after, cache filled | archive |
| --- | --- | --- | --- | --- | --- |
| Windows | 3.15 | 5.6 s | 28.2 s (19.2 s, 16 processes) | 6.2 s | 8.5 MB (610 modules) |
| Windows | 3.14 | 5.1 s | 30.6 s (18.3 s) | | 7.8 MB (572) |
| Windows | 3.13 | 5.3 s | 29.0 s (16.1 s) | | 7.3 MB (550) |
| Linux | 3.15 | 6.0 s | 21.9 s (14.9 s) | 6.3 s | 8.3 MB (611) |
| Linux | 3.14 | 5.6 s | 15.7 s (9.4 s) | | 7.7 MB (572) |
| Linux | 3.13 | 5.4 s | 15.8 s (9.5 s) | | 7.3 MB (550) |

The compiled entries are kept per source digest in a build cache, under `stdlib-<lane>-<compiler key>/` of its root. The
root is `PYJVM_STDLIB_CACHE` when set, else the native build cache root (`PYJVM_NATIVE_CACHE`, default
`~/.cache/pyjvm-native`). The test suite (`tests/conftest.py`) and the W-min/K-min scripts set `PYJVM_STDLIB_CACHE` to the
tree's git-ignored `.pyjvm-cache/stdlib`, which persists across runs; they never write the home cache. A compiler change
recompiles the whole library (single-process about 150 s of CPU on 3.15). The numbers above were taken with the home
default (those `stdlib-*` directories have since been removed).

## Standard library modules that are not precompiled

None, on any lane or OS: every importable module of the lane's `Lib` compiles. The directories `test`, `tests`,
`idle_test`, `idlelib`, `turtledemo`, `__phello__`, `site-packages` and `_bundled` are not part of the library and are not
compiled (as in `tools/stdlib_status.py`). A module that fails is printed by `build_runtime`
(`pyjvm: standard library module not precompiled ...: <reason>`), listed in the archive manifest (`# not compiled`), and
compiled at run time like any source.
