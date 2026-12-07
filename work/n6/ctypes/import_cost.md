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
