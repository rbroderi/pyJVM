# Phase 4 audit: gap list

Written by `tools/phase4_audit.py report` from the measurements in this directory (`tests-<os>-315/*.json`, `imports-<os>-<lane>.tsv`, `deselect.txt`); do not edit it, fix the tool. `gaps.json` has the same gaps as data. Rerunning one module: see `README.md`.

Floor: a test file meets the floor when pyJVM passes at least 95% of the tests CPython passes in the same run; tests pyJVM skips as CPython-only or implementation detail leave the count. Test results are lane 3.15; imports are measured for lanes 3.13, 3.14 and 3.15. A module with no result is `not-run`; `n/a` marks a module the table limits to the other OS.

Corpus used to expand `pkg.*` test ids: `E:/cpython/Lib`.

## Owner decision: C-accelerator tests

CPython's test files run many tests twice, on the pure-Python module and on its C accelerator (`TestHeapPython` and `TestHeapC`, `TestDate_Pure` and `TestDate_Fast`, `CIBMTestCases`, ...). pyJVM has none of these C modules yet, so the C variants fail or skip ("requires _heapq") whatever the pure-Python module does. The floor rule is unchanged and the status of every module in this file is the measured one, C variants counted. **Question for the owner:** should the C-accelerator test classes count against the pure-Python module's floor (`heapq`), or only against the C module's own row (`_heapq`, whose test evidence they now are)? Counts both ways, tiers A to D, modules meeting the floor / modules:

| OS | counted against the pure-Python module (as measured) | C variants charged to the C module only | C-variant tests (pyJVM passes / CPython passes) |
| --- | --- | --- | --- |
| windows | A 0/30, B 1/18, C 1/14, D 1/11 | A 4/30, B 1/18, C 1/14, D 1/11 | 112 / 2668 |
| linux | A 0/30, B 1/18, C 1/14, D 5/15 | A 4/30, B 1/18, C 1/14, D 5/15 | 112 / 2684 |

The tier tables show both rates for every module that has C-variant tests. The classes are found by a name rule and a skip-reason rule kept in one place in the tool (`C_ACCEL_MODULES`, `C_ACCEL_CLASS`, `C_ACCEL_SKIP`); the C modules that get the tests as evidence are the proposed rows `_heapq`, `_bisect`, `_pickle`, `_datetime`, `_functools`, `_stat`, `_decimal` (a C module row with its own import failure keeps `import-fail`).

## Counts

`module` rows count the (module, OS) pairs by status; `test id` rows count the table's test ids by status (a test id with no result file is `not-run`); `gap` rows count `gaps.json` by class (one class per gap).

| OS | kind | status | n |
| --- | --- | --- | --- |
| windows | module | below-floor | 32 |
| windows | module | import-fail | 18 |
| windows | module | test-import-error | 11 |
| windows | module | tier-e-generic | 9 |
| windows | module | no-test | 8 |
| windows | module | meets-floor | 3 |
| windows | module | tier-e-ok | 2 |
| windows | module | timeout | 1 |
| windows | test id | below-floor | 105 |
| windows | test id | meets-floor | 45 |
| windows | test id | test-import-error | 39 |
| windows | test id | no-data | 5 |
| windows | test id | timeout | 2 |
| windows | test id | uncaught-exception | 1 |
| windows | gap | below-floor | 32 |
| windows | gap | import | 18 |
| windows | gap | test-import | 11 |
| windows | gap | tier-e | 9 |
| windows | gap | timeout | 1 |
| linux | module | below-floor | 37 |
| linux | module | import-fail | 18 |
| linux | module | no-test | 9 |
| linux | module | tier-e-generic | 9 |
| linux | module | meets-floor | 7 |
| linux | module | test-import-error | 5 |
| linux | module | tier-e-ok | 2 |
| linux | module | timeout | 1 |
| linux | test id | below-floor | 86 |
| linux | test id | meets-floor | 59 |
| linux | test id | test-import-error | 31 |
| linux | test id | no-data | 25 |
| linux | test id | timeout | 1 |
| linux | test id | uncaught-exception | 1 |
| linux | gap | below-floor | 37 |
| linux | gap | import | 18 |
| linux | gap | tier-e | 9 |
| linux | gap | test-import | 5 |
| linux | gap | timeout | 1 |

Modules meeting the floor per tier (`tier-e-ok` counts as meeting it for tier E; `other` is `absent-ok` or `no-test`):

| OS | tier | modules | meeting the floor | meeting it with C-accelerator tests left out | gaps | other |
| --- | --- | --- | --- | --- | --- | --- |
| windows | tier A | 30 | 0 | 4 | 22 | 8 |
| windows | tier B | 18 | 1 | 1 | 17 | 0 |
| windows | tier C | 14 | 1 | 1 | 13 | 0 |
| windows | tier D | 11 | 1 | 1 | 10 | 0 |
| windows | tier E | 11 | 2 | 2 | 9 | 0 |
| linux | tier A | 30 | 0 | 4 | 21 | 9 |
| linux | tier B | 18 | 1 | 1 | 17 | 0 |
| linux | tier C | 14 | 1 | 1 | 13 | 0 |
| linux | tier D | 15 | 5 | 5 | 10 | 0 |
| linux | tier E | 11 | 2 | 2 | 9 | 0 |

Inputs: windows: 197 test result files for 197 test ids; linux: 203 test result files for 203 test ids; imports files windows-313: 130 rows, windows-314: 130 rows, windows-315: 130 rows, linux-313: 130 rows, linux-314: 130 rows, linux-315: 130 rows.

## Classification notes

- `test_asyncio.test_runners` (windows): the run recorded `crash` (no SUMMARY line). It is not a JVM crash: there is no `hs_err` file, the JVM exits 1 on an uncaught `KeyboardInterrupt` (last frame `_thread.interrupt_main()`) that escapes the unittest runner. The report reads the test id as `uncaught-exception` (the result JSON keeps A3's `crash`): a runtime gap (the exception raised in the main thread by `_thread.interrupt_main()` is not delivered the way CPython delivers it), to be planned like a `crash` cause ticket but diagnosed as an interrupt-delivery problem. It is counted in the gap `GAP-C-_asyncio-windows` (class `import`: the module's status is `import-fail`, which settles it before its test ids are read), whose clusters carry it as the `KeyboardInterrupt` cluster.
- `test_asyncio.test_runners` (linux): the run recorded `crash` (no SUMMARY line). It is not a JVM crash: there is no `hs_err` file, the JVM exits 1 on an uncaught `KeyboardInterrupt` (last frame `_thread.interrupt_main()`) that escapes the unittest runner. The report reads the test id as `uncaught-exception` (the result JSON keeps A3's `crash`): a runtime gap (the exception raised in the main thread by `_thread.interrupt_main()` is not delivered the way CPython delivers it), to be planned like a `crash` cause ticket but diagnosed as an interrupt-delivery problem. It is counted in the gap `GAP-C-_asyncio-linux` (class `import`: the module's status is `import-fail`, which settles it before its test ids are read), whose clusters carry it as the `KeyboardInterrupt` cluster.

## Tier A: no work (CPython's Python fallback)

| module | OS | status | N/D | rate | rate excluding C-accelerator tests | failing, cause not in saved stderr | top clusters |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `_pyio` | windows | timeout | 690/843 | 81.8% | - | 128 | 4 x AttributeError: module 'os' has no attribute 'readinto'; 3 x AssertionError: Lists differ: [] != [1, 2, 3]; 2 x AssertionError: None is not an instance of <class 'NameError'> |
| `_pyio` | linux | timeout | 800/984 | 81.3% | - | 155 | 6 x AttributeError: 'bytearray' object has no attribute 'resize'; 3 x AssertionError: Lists differ: [] != [1, 2, 3]; 3 x AssertionError: None is not an instance of <class 'NameError'> |
| `_pydatetime` | windows | below-floor | 487/1053 | 46.2% | 487/514 = 94.8% | 26 | 539 x C-accelerator tests: counted in GAP-A-_datetime-windows; 1 x ValueError: fold must be either 0 or 1, not True |
| `_pydatetime` | linux | below-floor | 1406/3614 | 38.9% | 1406/3059 = 46.0% | 399 | 1254 x no-result: pyJVM printed no result for the test; 555 x C-accelerator tests: counted in GAP-A-_datetime-linux |
| `_pydecimal` | windows | below-floor (only through C-accelerator tests) | 374/719 | 52.0% | 374/384 = 97.4% | - | 335 x C-accelerator tests: counted in GAP-A-_decimal-windows; 6 x no-result: pyJVM printed no result for the test; 1 x AssertionError: 1.0 != -1.0 |
| `_pydecimal` | linux | below-floor (only through C-accelerator tests) | 374/719 | 52.0% | 374/384 = 97.4% | - | 335 x C-accelerator tests: counted in GAP-A-_decimal-linux; 6 x no-result: pyJVM printed no result for the test; 1 x AssertionError: 1.0 != -1.0 |
| `_py_abc` | windows | below-floor | 20/37 | 54.0% | - | 17 | - |
| `_py_abc` | linux | below-floor | 20/37 | 54.0% | - | 17 | - |
| `pickle` | windows | below-floor | 378/1024 | 36.9% | 378/470 = 80.4% | 84 | 554 x C-accelerator tests: counted in GAP-A-_pickle-windows; 4 x no-result: pyJVM printed no result for the test; 2 x skipped: no locale 'de_DE' \| no locale 'fr_FR' |
| `pickle` | linux | below-floor | 378/1019 | 37.1% | 378/468 = 80.8% | 84 | 551 x C-accelerator tests: counted in GAP-A-_pickle-linux; 4 x no-result: pyJVM printed no result for the test; 1 x AssertionError: 'argument after ** must be a mapping' != 'Value after ** mus |
| `json` | windows | test-import-error | - | - | - | - | 18 x TypeError: needs `_json` (test_json/__init__.py:14): attribute assignment on unsupported object: NoneType |
| `json` | linux | test-import-error | - | - | - | - | 18 x TypeError: needs `_json` (test_json/__init__.py:14): attribute assignment on unsupported object: NoneType |
| `heapq` | windows | below-floor (only through C-accelerator tests) | 35/69 | 50.7% | 35/35 = 100.0% | - | 34 x C-accelerator tests: counted in GAP-A-_heapq-windows |
| `heapq` | linux | below-floor (only through C-accelerator tests) | 35/69 | 50.7% | 35/35 = 100.0% | - | 34 x C-accelerator tests: counted in GAP-A-_heapq-linux |
| `bisect` | windows | below-floor (only through C-accelerator tests) | 22/46 | 47.8% | 22/23 = 95.7% | 1 | 23 x C-accelerator tests: counted in GAP-A-_bisect-windows |
| `bisect` | linux | below-floor (only through C-accelerator tests) | 22/46 | 47.8% | 22/23 = 95.7% | 1 | 23 x C-accelerator tests: counted in GAP-A-_bisect-linux |
| `operator` | windows | below-floor | 96/112 | 85.7% | 45/53 = 84.9% | 11 | 1 x AssertionError: '(*args, **kwargs)' != '(attr, /, *attrs)'; 1 x AssertionError: '(*args, **kwargs)' != '(item, /, *items)'; 1 x AssertionError: '(*args, **kwargs)' != '(name, /, *args, **kwargs)' |
| `operator` | linux | below-floor | 96/112 | 85.7% | 45/53 = 84.9% | 11 | 1 x AssertionError: '(*args, **kwargs)' != '(attr, /, *attrs)'; 1 x AssertionError: '(*args, **kwargs)' != '(item, /, *items)'; 1 x AssertionError: '(*args, **kwargs)' != '(name, /, *args, **kwargs)' |
| `functools` | windows | below-floor | 148/337 | 43.9% | 148/213 = 69.5% | 60 | 124 x C-accelerator tests: counted in GAP-A-_functools-windows; 2 x AssertionError: Expected str, not NoneType; 1 x AssertionError: '_singledispatchmethod_get' != 'TestSingleDispatch.test_meth |
| `functools` | linux | below-floor | 148/337 | 43.9% | 148/213 = 69.5% | 60 | 124 x C-accelerator tests: counted in GAP-A-_functools-linux; 2 x AssertionError: Expected str, not NoneType; 1 x AssertionError: '_singledispatchmethod_get' != 'TestSingleDispatch.test_meth |
| `stat` | windows | below-floor (only through C-accelerator tests) | 7/14 | 50.0% | 7/7 = 100.0% | - | 7 x C-accelerator tests: counted in GAP-A-_stat-windows |
| `stat` | linux | below-floor (only through C-accelerator tests) | 9/18 | 50.0% | 9/9 = 100.0% | - | 9 x C-accelerator tests: counted in GAP-A-_stat-linux |
| `warnings` | windows | below-floor | 133/181 | 73.5% | 72/101 = 71.3% | 42 | 4 x AssertionError: DeprecationWarning not triggered; 1 x AssertionError: <Signature (self, x, y)> != None; 1 x AssertionError: UserWarning not raised by warn |
| `warnings` | linux | below-floor | 133/181 | 73.5% | 72/101 = 71.3% | 42 | 4 x AssertionError: DeprecationWarning not triggered; 1 x AssertionError: <Signature (self, x, y)> != None; 1 x AssertionError: UserWarning not raised by warn |
| `_strptime` | windows | test-import-error | - | - | - | - | 1 x FileNotFoundError: [Errno 2] No such file or directory: 'E:\\pyjvm-work\\wt-n5- |
| `_strptime` | linux | below-floor | 47/50 | 94.0% | - | 2 | 1 x AssertionError: False is not true : timezone gmt-05:00 not found in (frozens |
| `xml.etree` | windows | test-import-error | - | - | - | - | 1 x ModuleNotFoundError: No module named 'pyexpat' |
| `xml.etree` | linux | test-import-error | - | - | - | - | 1 x ModuleNotFoundError: No module named 'pyexpat' |
| `_elementtree (proposed)` | windows | no-test | - | - | - | - | - |
| `_elementtree (proposed)` | linux | no-test | - | - | - | - | - |
| `_datetime (proposed)` | windows | below-floor | 0/539 (tests of _pydatetime (test_datetime)) | 0.0% | - | 539 | - |
| `_datetime (proposed)` | linux | below-floor | 0/555 (tests of _pydatetime (test_datetime)) | 0.0% | - | 555 | - |
| `_decimal (proposed)` | windows | below-floor | 0/335 (tests of _pydecimal (test_decimal)) | 0.0% | - | 143 | 192 x skipped: test requires C version |
| `_decimal (proposed)` | linux | below-floor | 0/335 (tests of _pydecimal (test_decimal)) | 0.0% | - | 143 | 192 x skipped: test requires C version |
| `_pickle (proposed)` | windows | below-floor | 0/554 (tests of pickle (test_pickle)) | 0.0% | - | 554 | - |
| `_pickle (proposed)` | linux | below-floor | 0/551 (tests of pickle (test_pickle)) | 0.0% | - | 551 | - |
| `_bisect (proposed)` | windows | below-floor | 0/23 (tests of bisect (test_bisect)) | 0.0% | - | 23 | - |
| `_bisect (proposed)` | linux | below-floor | 0/23 (tests of bisect (test_bisect)) | 0.0% | - | 23 | - |
| `_heapq (proposed)` | windows | below-floor | 0/34 (tests of heapq (test_heapq)) | 0.0% | - | - | 34 x skipped: requires _heapq |
| `_heapq (proposed)` | linux | below-floor | 0/34 (tests of heapq (test_heapq)) | 0.0% | - | - | 34 x skipped: requires _heapq |
| `_functools (proposed)` | windows | below-floor | 0/124 (tests of functools (test_functools)) | 0.0% | - | - | 124 x skipped: requires the C _functools module |
| `_functools (proposed)` | linux | below-floor | 0/124 (tests of functools (test_functools)) | 0.0% | - | - | 124 x skipped: requires the C _functools module |
| `_abc (proposed)` | windows | no-test | - | - | - | - | - |
| `_abc (proposed)` | linux | no-test | - | - | - | - | - |
| `_stat (proposed)` | windows | below-floor | 0/7 (tests of stat (test_stat)) | 0.0% | - | - | 7 x skipped: need _stat extension |
| `_stat (proposed)` | linux | below-floor | 0/9 (tests of stat (test_stat)) | 0.0% | - | - | 9 x skipped: need _stat extension |
| `_statistics (proposed)` | windows | no-test | - | - | - | - | - |
| `_statistics (proposed)` | linux | no-test | - | - | - | - | - |
| `_zoneinfo (proposed)` | windows | import-fail | - | - | - | - | 1 x ModuleNotFoundError: No module named '_sysconfig' |
| `_zoneinfo (proposed)` | linux | no-test | - | - | - | - | - |
| `_uuid (proposed)` | windows | no-test | - | - | - | - | - |
| `_uuid (proposed)` | linux | no-test | - | - | - | - | - |
| `_hmac (proposed)` | windows | no-test | - | - | - | - | - |
| `_hmac (proposed)` | linux | no-test | - | - | - | - | - |
| `_types (proposed)` | windows | no-test | - | - | - | - | - |
| `_types (proposed)` | linux | no-test | - | - | - | - | - |
| `_suggestions (proposed)` | windows | no-test | - | - | - | - | - |
| `_suggestions (proposed)` | linux | no-test | - | - | - | - | - |
| `_sysconfig (proposed)` | windows | no-test | - | - | - | - | - |
| `_sysconfig (proposed)` | linux | no-test | - | - | - | - | - |

## Tier B: JDK-backed Java

| module | OS | status | N/D | rate | rate excluding C-accelerator tests | failing, cause not in saved stderr | top clusters |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `math` | windows | test-import-error | - | - | - | - | 1 x TypeError: object is not sliceable: SimpleNamespace |
| `math` | linux | below-floor | 48/86 | 55.8% | - | 38 | - |
| `cmath` | windows | import-fail | - | - | - | - | 1 x ModuleNotFoundError: No module named 'cmath'; 1 x TypeError: object is not sliceable: SimpleNamespace |
| `cmath` | linux | import-fail | - | - | - | - | 2 x ModuleNotFoundError: No module named 'cmath' |
| `time` | windows | test-import-error | - | - | - | - | 1 x FileNotFoundError: [Errno 2] No such file or directory: 'E:\\pyjvm-work\\wt-n5- |
| `time` | linux | below-floor | 32/49 | 65.3% | - | 6 | 2 x AssertionError: OverflowError not raised by yearstr; 2 x skipped: need time.clock_gettime(); 1 x AssertionError: 'GMT-05:00' != 'EST' |
| `zlib` | windows | below-floor | 73/81 | 90.1% | - | 3 | 2 x AssertionError: (<class 'TypeError'>, <class 'pickle.PicklingError'>) not ra; 1 x AssertionError: TypeError not raised; 1 x AssertionError: ValueError not raised by <bound method copy of <zlib.Decompr |
| `zlib` | linux | below-floor | 73/81 | 90.1% | - | 2 | 2 x AssertionError: (<class 'TypeError'>, <class 'pickle.PicklingError'>) not ra; 1 x AssertionError: TypeError not raised; 1 x AssertionError: ValueError not raised by <bound method copy of <zlib.Compres |
| `binascii` | windows | below-floor | 76/220 | 34.5% | - | 140 | 1 x AssertionError: "(?i)Leading padding" does not match "Excess padding not all; 1 x AssertionError: TypeError not raised; 1 x AssertionError: b'\xbd' != b'\xab\xcd' |
| `binascii` | linux | below-floor | 76/220 | 34.5% | - | 140 | 1 x AssertionError: "(?i)Leading padding" does not match "Excess padding not all; 1 x AssertionError: TypeError not raised; 1 x AssertionError: b'\xbd' != b'\xab\xcd' |
| `hashlib` | windows | import-fail | 127/216 | 58.8% | - | 2 | 28 x skipped: requires _hashlib; 28 x skipped: requires _hmac; 5 x no-result: pyJVM printed no result for the test |
| `hashlib` | linux | import-fail | 127/216 | 58.8% | - | 2 | 28 x skipped: requires _hashlib; 28 x skipped: requires _hmac; 5 x no-result: pyJVM printed no result for the test |
| `_socket` | windows | test-import-error | - | - | - | - | 1 x TypeError: object is not sliceable: SimpleNamespace |
| `_socket` | linux | meets-floor | 671/684 | 98.1% | - | - | - |
| `select` | windows | meets-floor | 28/28 | 100.0% | - | - | 1 x no-data: no test CPython passes and pyJVM is measured on |
| `select` | linux | below-floor | 96/98 | 98.0% | - | - | 1 x AssertionError: TypeError not raised by epoll; 1 x skipped: requires working os.fork() |
| `_ssl` | windows | import-fail | 0/196 | 0.0% | - | - | 196 x skipped-module: No module named '_ssl'; 2 x ModuleNotFoundError: No module named '_ssl' |
| `_ssl` | linux | import-fail | 0/199 | 0.0% | - | - | 199 x skipped-module: No module named '_ssl'; 2 x ModuleNotFoundError: No module named '_ssl' |
| `_bz2` | windows | import-fail | 0/101 | 0.0% | - | - | 101 x skipped-module: No module named '_bz2'; 2 x ModuleNotFoundError: No module named '_bz2' |
| `_bz2` | linux | import-fail | 0/101 | 0.0% | - | - | 101 x skipped-module: No module named '_bz2'; 2 x ModuleNotFoundError: No module named '_bz2' |
| `_lzma` | windows | import-fail | 0/120 | 0.0% | - | - | 120 x skipped-module: No module named '_lzma'; 2 x ModuleNotFoundError: No module named '_lzma' |
| `_lzma` | linux | import-fail | 0/120 | 0.0% | - | - | 120 x skipped-module: No module named '_lzma'; 2 x ModuleNotFoundError: No module named '_lzma' |
| `_csv` | windows | import-fail | - | - | - | - | 3 x ModuleNotFoundError: No module named '_csv' |
| `_csv` | linux | import-fail | - | - | - | - | 3 x ModuleNotFoundError: No module named '_csv' |
| `array` | windows | below-floor | 919/1042 | 88.2% | - | 118 | 2 x AssertionError: AttributeError not raised by setattr; 2 x AssertionError: ReferenceError not raised by len; 1 x AssertionError: False is not true |
| `array` | linux | below-floor | 920/1043 | 88.2% | - | 118 | 2 x AssertionError: AttributeError not raised by setattr; 2 x AssertionError: ReferenceError not raised by len; 1 x AssertionError: False is not true |
| `_struct` | windows | below-floor | 17/43 | 39.5% | - | 19 | 1 x AssertionError: '<h' != '>h'; 1 x AssertionError: 0 != 3; 1 x AssertionError: <_struct.unpack_iterator object at 0x1c85> is not an instanc |
| `_struct` | linux | below-floor | 17/42 | 40.5% | - | 19 | 1 x AssertionError: '<h' != '>h'; 1 x AssertionError: 0 != 3; 1 x AssertionError: <_struct.unpack_iterator object at 0xa28> is not an instance |
| `unicodedata` | windows | import-fail | - | - | - | - | 2 x ModuleNotFoundError: No module named 'unicodedata' |
| `unicodedata` | linux | import-fail | - | - | - | - | 2 x ModuleNotFoundError: No module named 'unicodedata' |
| `_locale` | windows | test-import-error | 35/64 | 54.7% | - | 1 | 23 x no-result: pyJVM printed no result for the test; 1 x AssertionError: 'cp1252' != 'FALLBACK_ENCODING'; 1 x AssertionError: Error not raised by setlocale |
| `_locale` | linux | below-floor | 35/40 | 87.5% | - | - | 1 x AssertionError: 'UTF-8' != 'FALLBACK_ENCODING'; 1 x AssertionError: Error not raised by setlocale; 1 x AssertionError: ValueError not raised by strcoll |
| `pyexpat (proposed)` | windows | import-fail | - | - | - | - | 2 x ModuleNotFoundError: No module named 'pyexpat' |
| `pyexpat (proposed)` | linux | import-fail | - | - | - | - | 2 x ModuleNotFoundError: No module named 'pyexpat' |
| `_zstd (proposed)` | windows | import-fail | 0/119 | 0.0% | - | - | 119 x skipped-module: No module named '_zstd'; 1 x ModuleNotFoundError: No module named '_zstd' |
| `_zstd (proposed)` | linux | import-fail | 0/119 | 0.0% | - | - | 119 x skipped-module: No module named '_zstd'; 1 x ModuleNotFoundError: No module named '_zstd' |

## Tier C: written from scratch

| module | OS | status | N/D | rate | rate excluding C-accelerator tests | failing, cause not in saved stderr | top clusters |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `_sre` | windows | meets-floor | 146/153 | 95.4% | - | - | - |
| `_sre` | linux | meets-floor | 146/153 | 95.4% | - | - | - |
| `itertools` | windows | below-floor | 76/114 | 66.7% | - | 31 | 1 x AssertionError: TypeError not raised by pairwise; 1 x AssertionError: TypeError not raised by starmap; 1 x AssertionError: TypeError not raised by takewhile |
| `itertools` | linux | below-floor | 76/114 | 66.7% | - | 31 | 1 x AssertionError: TypeError not raised by pairwise; 1 x AssertionError: TypeError not raised by starmap; 1 x AssertionError: TypeError not raised by takewhile |
| `_collections` | windows | below-floor | 332/501 | 66.3% | - | 37 | 119 x no-result: pyJVM printed no result for the test; 2 x AssertionError: <class 'test.test_ordered_dict.OrderedDictTests.test_referen; 2 x AttributeError: 'Deque' object has no attribute 'x' |
| `_collections` | linux | below-floor | 327/501 | 65.3% | - | 42 | 119 x no-result: pyJVM printed no result for the test; 2 x AttributeError: 'Deque' object has no attribute 'x'; 1 x AssertionError: 1 != 2 |
| `_random` | windows | below-floor | 105/111 | 94.6% | - | 1 | 1 x AssertionError: OverflowError not raised by getrandbits; 1 x NotImplementedError: math.lgamma is not implemented; 1 x OverflowError: Python int too large for C uint64_t |
| `_random` | linux | below-floor | 105/112 | 93.8% | - | 1 | 1 x AssertionError: OverflowError not raised by getrandbits; 1 x NotImplementedError: math.lgamma is not implemented; 1 x OverflowError: Python int too large for C uint64_t |
| `_codecs` | windows | test-import-error | 628/719 | 87.3% | - | 74 | 8 x skipped: need _testinternalcapi module; 3 x AttributeError: 'tuple' object has no attribute 'decode'; 1 x AssertionError: DeprecationWarning not triggered |
| `_codecs` | linux | test-import-error | 627/707 | 88.7% | - | 63 | 8 x skipped: need _testinternalcapi module; 3 x AttributeError: 'tuple' object has no attribute 'decode'; 1 x AssertionError: DeprecationWarning not triggered |
| `_string` | windows | below-floor | 49/54 | 90.7% | - | 1 | 1 x AssertionError: "is not an acceptable base type" does not match "class base ; 1 x AssertionError: TypeError not raised; 1 x AssertionError: java.util.ArrayList$Itr@2898ac89 is not an instance of <clas |
| `_string` | linux | below-floor | 49/54 | 90.7% | - | 1 | 1 x AssertionError: "is not an acceptable base type" does not match "class base ; 1 x AssertionError: TypeError not raised; 1 x AssertionError: java.util.ArrayList$Itr@22ef9844 is not an instance of <clas |
| `_contextvars` | windows | below-floor | 18/56 | 32.1% | - | 10 | 23 x skipped: _testinternalcapi.hamt() not available; 1 x AssertionError: "ContextVar key was expected" does not match "descriptor req; 1 x AssertionError: "missing 1 required" does not match "ctxRun() missing requir |
| `_contextvars` | linux | below-floor | 18/56 | 32.1% | - | 10 | 23 x skipped: _testinternalcapi.hamt() not available; 1 x AssertionError: "ContextVar key was expected" does not match "descriptor req; 1 x AssertionError: "missing 1 required" does not match "ctxRun() missing requir |
| `_tokenize` | windows | below-floor | 123/132 | 93.2% | - | 5 | 2 x AssertionError: TypeError not raised; 1 x AssertionError: IndentationError not raised by <lambda>; 1 x AssertionError: TokenError not raised by get_tokens |
| `_tokenize` | linux | below-floor | 124/132 | 93.9% | - | 4 | 2 x AssertionError: TypeError not raised; 1 x AssertionError: IndentationError not raised by <lambda>; 1 x AssertionError: TokenError not raised by get_tokens |
| `_opcode` | windows | test-import-error | 7/7 | 100.0% | - | - | 1 x NotImplementedError: code.replace(): only co_flags is supported, not 'co_linetabl |
| `_opcode` | linux | test-import-error | 7/7 | 100.0% | - | - | 1 x NotImplementedError: code.replace(): only co_flags is supported, not 'co_linetabl |
| `_json` | windows | import-fail | - | - | - | - | 1 x ModuleNotFoundError: No module named '_json' |
| `_json` | linux | import-fail | - | - | - | - | 1 x ModuleNotFoundError: No module named '_json' |
| `_asyncio` | windows | import-fail | 1105/2364 | 46.7% | 1105/1451 = 76.1% | 219 | 881 x skipped: requires the C _asyncio module; 72 x skipped: No ssl module; 18 x skipped: SSL not available |
| `_asyncio` | linux | import-fail | 1487/2679 | 55.5% | 1487/1765 = 84.2% | 144 | 881 x skipped: requires the C _asyncio module; 92 x skipped: No ssl module; 14 x skipped: C-accelerated asyncio call graph backend missing |
| `_lsprof (proposed)` | windows | import-fail | - | - | - | - | 1 x ModuleNotFoundError: No module named '_lsprof' |
| `_lsprof (proposed)` | linux | import-fail | - | - | - | - | 1 x ModuleNotFoundError: No module named '_lsprof' |
| `_symtable (proposed)` | windows | import-fail | - | - | - | - | 2 x ModuleNotFoundError: No module named '_symtable' |
| `_symtable (proposed)` | linux | import-fail | - | - | - | - | 2 x ModuleNotFoundError: No module named '_symtable' |
| `faulthandler (proposed)` | windows | import-fail | - | - | - | - | 2 x ModuleNotFoundError: No module named 'faulthandler' |
| `faulthandler (proposed)` | linux | import-fail | - | - | - | - | 2 x ModuleNotFoundError: No module named 'faulthandler' |

## Tier D: OS through Panama FFM

| module | OS | status | N/D | rate | rate excluding C-accelerator tests | failing, cause not in saved stderr | top clusters |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `posix` | windows | n/a (posix only) | - | - | - | - | - |
| `posix` | linux | test-import-error | 187/324 | 57.7% | - | 20 | 30 x skipped: Test needs os.fwalk(); 12 x skipped: requires os.timerfd_create; 6 x skipped: need os.execv() |
| `fcntl` | windows | n/a (posix only) | - | - | - | - | - |
| `fcntl` | linux | below-floor | 13/15 | 86.7% | - | 1 | 1 x ModuleNotFoundError: Standard library module '_multiprocessing' was not found |
| `termios` | windows | n/a (posix only) | - | - | - | - | - |
| `termios` | linux | meets-floor | 21/21 | 100.0% | - | - | - |
| `pwd` | windows | n/a (posix only) | - | - | - | - | - |
| `pwd` | linux | meets-floor | 3/3 | 100.0% | - | - | - |
| `grp` | windows | n/a (posix only) | - | - | - | - | - |
| `grp` | linux | meets-floor | 3/3 | 100.0% | - | - | - |
| `resource` | windows | n/a (posix only) | - | - | - | - | - |
| `resource` | linux | meets-floor | 14/14 | 100.0% | - | - | - |
| `_posixsubprocess` | windows | n/a (posix only) | - | - | - | - | - |
| `_posixsubprocess` | linux | below-floor | 75/310 | 24.2% | - | 228 | 2 x AssertionError: 127 != 47; 2 x AssertionError: subprocess.Popen[bytes] is not an instance of <class 'Generi; 1 x AssertionError: b'SigIgn:\t0000000000000000' == b'SigIgn:\t0000000000000000' |
| `_curses` | windows | n/a (linux only) | - | - | - | - | - |
| `_curses` | linux | meets-floor | 110/110 | 100.0% | - | - | - |
| `mmap` | windows | import-fail | 0/45 | 0.0% | - | - | 45 x skipped-module: No module named 'mmap'; 1 x ModuleNotFoundError: No module named 'mmap' |
| `mmap` | linux | import-fail | 0/48 | 0.0% | - | - | 48 x skipped-module: No module named 'mmap'; 1 x ModuleNotFoundError: No module named 'mmap' |
| `signal` | windows | below-floor | 11/15 | 73.3% | - | 1 | 1 x FileNotFoundError: [WinError 2] The system cannot find the file specified; 1 x OSError: [WinError 6] The handle is invalid; 1 x skipped: need _testcapi |
| `signal` | linux | below-floor | 24/43 | 55.8% | - | 12 | 4 x skipped: need signal.sigtimedwait(); 1 x FileNotFoundError: [Errno 2] No such file or directory: 'pyjvm'; 1 x skipped: need signal.sigwaitinfo() |
| `_sqlite3` | windows | below-floor | 490/506 | 96.8% | - | - | 2 x sqlite3.OperationalError: database table is locked; 1 x AssertionError: unexpectedly None : (re.compile('.*<lambda>\\(\\) missing 6 ; 1 x skipped: No module named '_testcapi' |
| `_sqlite3` | linux | below-floor | 492/505 | 97.4% | - | - | 2 x sqlite3.OperationalError: database table is locked |
| `_ctypes` | windows | below-floor | 228/629 | 36.2% | - | 6 | 354 x skipped-module: No module named '_ctypes_test'; 5 x AssertionError: 0 is not true; 5 x TypeError: pyJVM cannot share the memory of 'bytearray' with ctypes; us |
| `_ctypes` | linux | below-floor | 227/267 | 85.0% | - | 6 | 20 x no-data: skipped-module No module named '_ctypes_test'; 5 x TypeError: pyJVM cannot share the memory of 'bytearray' with ctypes; us; 4 x AssertionError: 0 is not true |
| `nt` | windows | test-import-error | 71/103 | 68.9% | - | 28 | 1 x AssertionError: 'E:\\pyjvm-work\\wt-n5-B\\work\\q2\\audit\[45 chars]mpæ3' !=; 1 x AssertionError: UnicodeDecodeError not raised by split; 1 x AssertionError: UnicodeDecodeError not raised by splitdrive |
| `nt` | linux | n/a (windows only) | - | - | - | - | - |
| `winreg` | windows | test-import-error | - | - | - | - | 1 x TypeError: object is not sliceable: SimpleNamespace |
| `winreg` | linux | n/a (windows only) | - | - | - | - | - |
| `_winapi` | windows | below-floor | 0/11 | 0.0% | - | 6 | 2 x AttributeError: module '_winapi' has no attribute 'RegisterEventSource'; 1 x AttributeError: module '_winapi' has no attribute 'GetLongPathName'; 1 x AttributeError: module '_winapi' has no attribute 'GetShortPathName' |
| `_winapi` | linux | n/a (windows only) | - | - | - | - | - |
| `msvcrt` | windows | below-floor | 3/10 | 30.0% | - | 1 | 2 x AttributeError: module 'msvcrt' has no attribute 'locking'; 1 x AttributeError: module 'msvcrt' has no attribute 'heapmin'; 1 x AttributeError: module 'msvcrt' has no attribute 'putch' |
| `msvcrt` | linux | n/a (windows only) | - | - | - | - | - |
| `_overlapped` | windows | meets-floor | 99/104 | 95.2% | - | - | - |
| `_overlapped` | linux | n/a (windows only) | - | - | - | - | - |
| `_multiprocessing (proposed)` | windows | import-fail | - | - | - | - | 1 x ModuleNotFoundError: No module named '_multiprocessing' |
| `_multiprocessing (proposed)` | linux | import-fail | - | - | - | - | 1 x ModuleNotFoundError: No module named '_multiprocessing' |
| `_posixshmem (proposed)` | windows | n/a (posix only) | - | - | - | - | - |
| `_posixshmem (proposed)` | linux | import-fail | - | - | - | - | 1 x ModuleNotFoundError: No module named '_posixshmem' |
| `syslog (proposed)` | windows | n/a (posix only) | - | - | - | - | - |
| `syslog (proposed)` | linux | import-fail | 0/8 | 0.0% | - | - | 8 x skipped-module: No module named 'syslog'; 1 x ModuleNotFoundError: No module named 'syslog' |
| `_wmi (proposed)` | windows | import-fail | - | - | - | - | 2 x ModuleNotFoundError: No module named '_wmi' |
| `_wmi (proposed)` | linux | n/a (windows only) | - | - | - | - | - |

## Tier E: explicitly unsupported

| module | OS | status | N/D | rate | rate excluding C-accelerator tests | failing, cause not in saved stderr | top clusters |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `_testinternalcapi` | windows | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named '_testinternalcapi' |
| `_testinternalcapi` | linux | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named '_testinternalcapi' |
| `tkinter` | windows | tier-e-generic | - | - | - | - | 2 x ModuleNotFoundError: No module named '_tkinter' |
| `tkinter` | linux | tier-e-generic | - | - | - | - | 2 x ModuleNotFoundError: No module named '_tkinter' |
| `readline` | windows | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named 'readline' |
| `readline` | linux | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named 'readline' |
| `_testcapi` | windows | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named '_testcapi' |
| `_testcapi` | linux | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named '_testcapi' |
| `os.fork` | windows | tier-e-ok | - | - | - | - | - |
| `os.fork` | linux | tier-e-ok | - | - | - | - | - |
| `os.forkpty` | windows | tier-e-ok | - | - | - | - | - |
| `os.forkpty` | linux | tier-e-ok | - | - | - | - | - |
| `_tracemalloc (proposed)` | windows | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named '_tracemalloc' |
| `_tracemalloc (proposed)` | linux | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named '_tracemalloc' |
| `_interpreters (proposed)` | windows | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named '_interpreters' |
| `_interpreters (proposed)` | linux | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named '_interpreters' |
| `_remote_debugging (proposed)` | windows | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named '_remote_debugging' |
| `_remote_debugging (proposed)` | linux | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named '_remote_debugging' |
| `_dbm (proposed)` | windows | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named '_dbm' |
| `_dbm (proposed)` | linux | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named '_dbm' |
| `_gdbm (proposed)` | windows | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named '_gdbm' |
| `_gdbm (proposed)` | linux | tier-e-generic | - | - | - | - | 1 x ModuleNotFoundError: No module named '_gdbm' |

## Gap list in ticket order

Plan section 6 rule 3: `import`, `test-import` and `crash` gaps first (they hide the real rate), then the other classes; inside a class by tier B, C, D, A, E and by the number of failing tests, largest first. Failing tests are the tests CPython passes that pyJVM does not.

### Class `import`: 36 gaps

| gap | status | N/D | failing tests | failing, cause not in saved stderr | top cluster |
| --- | --- | --- | --- | --- | --- |
| `GAP-B-_ssl-linux` | import-fail | 0/199 | 199 | - | 199 x skipped-module: No module named '_ssl' |
| `GAP-B-_ssl-windows` | import-fail | 0/196 | 196 | - | 196 x skipped-module: No module named '_ssl' |
| `GAP-B-_lzma-linux` | import-fail | 0/120 | 120 | - | 120 x skipped-module: No module named '_lzma' |
| `GAP-B-_lzma-windows` | import-fail | 0/120 | 120 | - | 120 x skipped-module: No module named '_lzma' |
| `GAP-B-_zstd-linux` (proposed) | import-fail | 0/119 | 119 | - | 119 x skipped-module: No module named '_zstd' |
| `GAP-B-_zstd-windows` (proposed) | import-fail | 0/119 | 119 | - | 119 x skipped-module: No module named '_zstd' |
| `GAP-B-_bz2-linux` | import-fail | 0/101 | 101 | - | 101 x skipped-module: No module named '_bz2' |
| `GAP-B-_bz2-windows` | import-fail | 0/101 | 101 | - | 101 x skipped-module: No module named '_bz2' |
| `GAP-B-hashlib-linux` | import-fail | 127/216 | 89 | 2 | 28 x skipped: requires _hashlib |
| `GAP-B-hashlib-windows` | import-fail | 127/216 | 89 | 2 | 28 x skipped: requires _hashlib |
| `GAP-B-_csv-linux` | import-fail | - | 0 | - | 3 x ModuleNotFoundError: No module named '_csv' |
| `GAP-B-_csv-windows` | import-fail | - | 0 | - | 3 x ModuleNotFoundError: No module named '_csv' |
| `GAP-B-cmath-linux` | import-fail | - | 0 | - | 2 x ModuleNotFoundError: No module named 'cmath' |
| `GAP-B-cmath-windows` | import-fail | - | 0 | - | 1 x ModuleNotFoundError: No module named 'cmath' |
| `GAP-B-pyexpat-linux` (proposed) | import-fail | - | 0 | - | 2 x ModuleNotFoundError: No module named 'pyexpat' |
| `GAP-B-pyexpat-windows` (proposed) | import-fail | - | 0 | - | 2 x ModuleNotFoundError: No module named 'pyexpat' |
| `GAP-B-unicodedata-linux` | import-fail | - | 0 | - | 2 x ModuleNotFoundError: No module named 'unicodedata' |
| `GAP-B-unicodedata-windows` | import-fail | - | 0 | - | 2 x ModuleNotFoundError: No module named 'unicodedata' |
| `GAP-C-_asyncio-windows` | import-fail | 1105/2364 | 1259 | 219 | 881 x skipped: requires the C _asyncio module |
| `GAP-C-_asyncio-linux` | import-fail | 1487/2679 | 1192 | 144 | 881 x skipped: requires the C _asyncio module |
| `GAP-C-_json-linux` | import-fail | - | 0 | - | 1 x ModuleNotFoundError: No module named '_json' |
| `GAP-C-_json-windows` | import-fail | - | 0 | - | 1 x ModuleNotFoundError: No module named '_json' |
| `GAP-C-_lsprof-linux` (proposed) | import-fail | - | 0 | - | 1 x ModuleNotFoundError: No module named '_lsprof' |
| `GAP-C-_lsprof-windows` (proposed) | import-fail | - | 0 | - | 1 x ModuleNotFoundError: No module named '_lsprof' |
| `GAP-C-_symtable-linux` (proposed) | import-fail | - | 0 | - | 2 x ModuleNotFoundError: No module named '_symtable' |
| `GAP-C-_symtable-windows` (proposed) | import-fail | - | 0 | - | 2 x ModuleNotFoundError: No module named '_symtable' |
| `GAP-C-faulthandler-linux` (proposed) | import-fail | - | 0 | - | 2 x ModuleNotFoundError: No module named 'faulthandler' |
| `GAP-C-faulthandler-windows` (proposed) | import-fail | - | 0 | - | 2 x ModuleNotFoundError: No module named 'faulthandler' |
| `GAP-D-mmap-linux` | import-fail | 0/48 | 48 | - | 48 x skipped-module: No module named 'mmap' |
| `GAP-D-mmap-windows` | import-fail | 0/45 | 45 | - | 45 x skipped-module: No module named 'mmap' |
| `GAP-D-syslog-linux` (proposed) | import-fail | 0/8 | 8 | - | 8 x skipped-module: No module named 'syslog' |
| `GAP-D-_multiprocessing-linux` (proposed) | import-fail | - | 0 | - | 1 x ModuleNotFoundError: No module named '_multiprocessing' |
| `GAP-D-_multiprocessing-windows` (proposed) | import-fail | - | 0 | - | 1 x ModuleNotFoundError: No module named '_multiprocessing' |
| `GAP-D-_posixshmem-linux` (proposed) | import-fail | - | 0 | - | 1 x ModuleNotFoundError: No module named '_posixshmem' |
| `GAP-D-_wmi-windows` (proposed) | import-fail | - | 0 | - | 2 x ModuleNotFoundError: No module named '_wmi' |
| `GAP-A-_zoneinfo-windows` (proposed) | import-fail | - | 0 | - | 1 x ModuleNotFoundError: No module named '_sysconfig' |

### Class `test-import`: 16 gaps

| gap | status | N/D | failing tests | failing, cause not in saved stderr | top cluster |
| --- | --- | --- | --- | --- | --- |
| `GAP-B-_locale-windows` | test-import-error | 35/64 | 29 | 1 | 23 x no-result: pyJVM printed no result for the test |
| `GAP-B-_socket-windows` | test-import-error | - | 0 | - | 1 x TypeError: object is not sliceable: SimpleNamespace |
| `GAP-B-math-windows` | test-import-error | - | 0 | - | 1 x TypeError: object is not sliceable: SimpleNamespace |
| `GAP-B-time-windows` | test-import-error | - | 0 | - | 1 x FileNotFoundError: [Errno 2] No such file or directory: 'E:\\pyjvm-work\\wt-n5- |
| `GAP-C-_codecs-windows` | test-import-error | 628/719 | 91 | 74 | 8 x skipped: need _testinternalcapi module |
| `GAP-C-_codecs-linux` | test-import-error | 627/707 | 80 | 63 | 8 x skipped: need _testinternalcapi module |
| `GAP-C-_opcode-linux` | test-import-error | 7/7 | 0 | - | 1 x NotImplementedError: code.replace(): only co_flags is supported, not 'co_linetabl |
| `GAP-C-_opcode-windows` | test-import-error | 7/7 | 0 | - | 1 x NotImplementedError: code.replace(): only co_flags is supported, not 'co_linetabl |
| `GAP-D-posix-linux` | test-import-error | 187/324 | 137 | 20 | 30 x skipped: Test needs os.fwalk() |
| `GAP-D-nt-windows` | test-import-error | 71/103 | 32 | 28 | 1 x AssertionError: 'E:\\pyjvm-work\\wt-n5-B\\work\\q2\\audit\[45 chars]mpæ3' != |
| `GAP-D-winreg-windows` | test-import-error | - | 0 | - | 1 x TypeError: object is not sliceable: SimpleNamespace |
| `GAP-A-_strptime-windows` | test-import-error | - | 0 | - | 1 x FileNotFoundError: [Errno 2] No such file or directory: 'E:\\pyjvm-work\\wt-n5- |
| `GAP-A-json-linux` | test-import-error | - | 0 | - | 18 x TypeError: needs `_json` (test_json/__init__.py:14): attribute assignment on unsupported object: NoneType |
| `GAP-A-json-windows` | test-import-error | - | 0 | - | 18 x TypeError: needs `_json` (test_json/__init__.py:14): attribute assignment on unsupported object: NoneType |
| `GAP-A-xml.etree-linux` | test-import-error | - | 0 | - | 1 x ModuleNotFoundError: No module named 'pyexpat' |
| `GAP-A-xml.etree-windows` | test-import-error | - | 0 | - | 1 x ModuleNotFoundError: No module named 'pyexpat' |

### Class `timeout`: 2 gaps

| gap | status | N/D | failing tests | failing, cause not in saved stderr | top cluster |
| --- | --- | --- | --- | --- | --- |
| `GAP-A-_pyio-linux` | timeout | 800/984 | 184 | 155 | 6 x AttributeError: 'bytearray' object has no attribute 'resize' |
| `GAP-A-_pyio-windows` | timeout | 690/843 | 153 | 128 | 4 x AttributeError: module 'os' has no attribute 'readinto' |

### Class `below-floor`: 69 gaps

| gap | status | N/D | failing tests | failing, cause not in saved stderr | top cluster |
| --- | --- | --- | --- | --- | --- |
| `GAP-B-binascii-linux` | below-floor | 76/220 | 144 | 140 | 1 x AssertionError: "(?i)Leading padding" does not match "Excess padding not all |
| `GAP-B-binascii-windows` | below-floor | 76/220 | 144 | 140 | 1 x AssertionError: "(?i)Leading padding" does not match "Excess padding not all |
| `GAP-B-array-linux` | below-floor | 920/1043 | 123 | 118 | 2 x AssertionError: AttributeError not raised by setattr |
| `GAP-B-array-windows` | below-floor | 919/1042 | 123 | 118 | 2 x AssertionError: AttributeError not raised by setattr |
| `GAP-B-math-linux` | below-floor | 48/86 | 38 | 38 | - |
| `GAP-B-_struct-windows` | below-floor | 17/43 | 26 | 19 | 1 x AssertionError: '<h' != '>h' |
| `GAP-B-_struct-linux` | below-floor | 17/42 | 25 | 19 | 1 x AssertionError: '<h' != '>h' |
| `GAP-B-time-linux` | below-floor | 32/49 | 17 | 6 | 2 x AssertionError: OverflowError not raised by yearstr |
| `GAP-B-zlib-linux` | below-floor | 73/81 | 8 | 2 | 2 x AssertionError: (<class 'TypeError'>, <class 'pickle.PicklingError'>) not ra |
| `GAP-B-zlib-windows` | below-floor | 73/81 | 8 | 3 | 2 x AssertionError: (<class 'TypeError'>, <class 'pickle.PicklingError'>) not ra |
| `GAP-B-_locale-linux` | below-floor | 35/40 | 5 | - | 1 x AssertionError: 'UTF-8' != 'FALLBACK_ENCODING' |
| `GAP-B-select-linux` | below-floor | 96/98 | 2 | - | 1 x AssertionError: TypeError not raised by epoll |
| `GAP-C-_collections-linux` | below-floor | 327/501 | 174 | 42 | 119 x no-result: pyJVM printed no result for the test |
| `GAP-C-_collections-windows` | below-floor | 332/501 | 169 | 37 | 119 x no-result: pyJVM printed no result for the test |
| `GAP-C-_contextvars-linux` | below-floor | 18/56 | 38 | 10 | 23 x skipped: _testinternalcapi.hamt() not available |
| `GAP-C-_contextvars-windows` | below-floor | 18/56 | 38 | 10 | 23 x skipped: _testinternalcapi.hamt() not available |
| `GAP-C-itertools-linux` | below-floor | 76/114 | 38 | 31 | 1 x AssertionError: TypeError not raised by pairwise |
| `GAP-C-itertools-windows` | below-floor | 76/114 | 38 | 31 | 1 x AssertionError: TypeError not raised by pairwise |
| `GAP-C-_tokenize-windows` | below-floor | 123/132 | 9 | 5 | 2 x AssertionError: TypeError not raised |
| `GAP-C-_tokenize-linux` | below-floor | 124/132 | 8 | 4 | 2 x AssertionError: TypeError not raised |
| `GAP-C-_random-linux` | below-floor | 105/112 | 7 | 1 | 1 x AssertionError: OverflowError not raised by getrandbits |
| `GAP-C-_random-windows` | below-floor | 105/111 | 6 | 1 | 1 x AssertionError: OverflowError not raised by getrandbits |
| `GAP-C-_string-linux` | below-floor | 49/54 | 5 | 1 | 1 x AssertionError: "is not an acceptable base type" does not match "class base  |
| `GAP-C-_string-windows` | below-floor | 49/54 | 5 | 1 | 1 x AssertionError: "is not an acceptable base type" does not match "class base  |
| `GAP-D-_ctypes-windows` | below-floor | 228/629 | 401 | 6 | 354 x skipped-module: No module named '_ctypes_test' |
| `GAP-D-_posixsubprocess-linux` | below-floor | 75/310 | 235 | 228 | 2 x AssertionError: 127 != 47 |
| `GAP-D-_ctypes-linux` | below-floor | 227/267 | 40 | 6 | 20 x no-data: skipped-module No module named '_ctypes_test' |
| `GAP-D-signal-linux` | below-floor | 24/43 | 19 | 12 | 4 x skipped: need signal.sigtimedwait() |
| `GAP-D-_sqlite3-windows` | below-floor | 490/506 | 16 | - | 2 x sqlite3.OperationalError: database table is locked |
| `GAP-D-_sqlite3-linux` | below-floor | 492/505 | 13 | - | 2 x sqlite3.OperationalError: database table is locked |
| `GAP-D-_winapi-windows` | below-floor | 0/11 | 11 | 6 | 2 x AttributeError: module '_winapi' has no attribute 'RegisterEventSource' |
| `GAP-D-msvcrt-windows` | below-floor | 3/10 | 7 | 1 | 2 x AttributeError: module 'msvcrt' has no attribute 'locking' |
| `GAP-D-signal-windows` | below-floor | 11/15 | 4 | 1 | 1 x FileNotFoundError: [WinError 2] The system cannot find the file specified |
| `GAP-D-fcntl-linux` | below-floor | 13/15 | 2 | 1 | 1 x ModuleNotFoundError: Standard library module '_multiprocessing' was not found |
| `GAP-A-_pydatetime-linux` | below-floor | 1406/3614 | 2208 | 399 | 1254 x no-result: pyJVM printed no result for the test |
| `GAP-A-pickle-windows` | below-floor | 378/1024 | 646 | 84 | 554 x C-accelerator tests: counted in GAP-A-_pickle-windows |
| `GAP-A-pickle-linux` | below-floor | 378/1019 | 641 | 84 | 551 x C-accelerator tests: counted in GAP-A-_pickle-linux |
| `GAP-A-_pydatetime-windows` | below-floor | 487/1053 | 566 | 26 | 539 x C-accelerator tests: counted in GAP-A-_datetime-windows |
| `GAP-A-_datetime-linux` (proposed) | below-floor | 0/555 | 555 | 555 | - |
| `GAP-A-_pickle-windows` (proposed) | below-floor | 0/554 | 554 | 554 | - |
| `GAP-A-_pickle-linux` (proposed) | below-floor | 0/551 | 551 | 551 | - |
| `GAP-A-_datetime-windows` (proposed) | below-floor | 0/539 | 539 | 539 | - |
| `GAP-A-_pydecimal-linux` | below-floor (below floor only through C-accelerator tests) | 374/719 | 345 | - | 335 x C-accelerator tests: counted in GAP-A-_decimal-linux |
| `GAP-A-_pydecimal-windows` | below-floor (below floor only through C-accelerator tests) | 374/719 | 345 | - | 335 x C-accelerator tests: counted in GAP-A-_decimal-windows |
| `GAP-A-_decimal-linux` (proposed) | below-floor | 0/335 | 335 | 143 | 192 x skipped: test requires C version |
| `GAP-A-_decimal-windows` (proposed) | below-floor | 0/335 | 335 | 143 | 192 x skipped: test requires C version |
| `GAP-A-functools-linux` | below-floor | 148/337 | 189 | 60 | 124 x C-accelerator tests: counted in GAP-A-_functools-linux |
| `GAP-A-functools-windows` | below-floor | 148/337 | 189 | 60 | 124 x C-accelerator tests: counted in GAP-A-_functools-windows |
| `GAP-A-_functools-linux` (proposed) | below-floor | 0/124 | 124 | - | 124 x skipped: requires the C _functools module |
| `GAP-A-_functools-windows` (proposed) | below-floor | 0/124 | 124 | - | 124 x skipped: requires the C _functools module |
| `GAP-A-warnings-linux` | below-floor | 133/181 | 48 | 42 | 4 x AssertionError: DeprecationWarning not triggered |
| `GAP-A-warnings-windows` | below-floor | 133/181 | 48 | 42 | 4 x AssertionError: DeprecationWarning not triggered |
| `GAP-A-_heapq-linux` (proposed) | below-floor | 0/34 | 34 | - | 34 x skipped: requires _heapq |
| `GAP-A-_heapq-windows` (proposed) | below-floor | 0/34 | 34 | - | 34 x skipped: requires _heapq |
| `GAP-A-heapq-linux` | below-floor (below floor only through C-accelerator tests) | 35/69 | 34 | - | 34 x C-accelerator tests: counted in GAP-A-_heapq-linux |
| `GAP-A-heapq-windows` | below-floor (below floor only through C-accelerator tests) | 35/69 | 34 | - | 34 x C-accelerator tests: counted in GAP-A-_heapq-windows |
| `GAP-A-bisect-linux` | below-floor (below floor only through C-accelerator tests) | 22/46 | 24 | 1 | 23 x C-accelerator tests: counted in GAP-A-_bisect-linux |
| `GAP-A-bisect-windows` | below-floor (below floor only through C-accelerator tests) | 22/46 | 24 | 1 | 23 x C-accelerator tests: counted in GAP-A-_bisect-windows |
| `GAP-A-_bisect-linux` (proposed) | below-floor | 0/23 | 23 | 23 | - |
| `GAP-A-_bisect-windows` (proposed) | below-floor | 0/23 | 23 | 23 | - |
| `GAP-A-_py_abc-linux` | below-floor | 20/37 | 17 | 17 | - |
| `GAP-A-_py_abc-windows` | below-floor | 20/37 | 17 | 17 | - |
| `GAP-A-operator-linux` | below-floor | 96/112 | 16 | 11 | 1 x AssertionError: '(*args, **kwargs)' != '(attr, /, *attrs)' |
| `GAP-A-operator-windows` | below-floor | 96/112 | 16 | 11 | 1 x AssertionError: '(*args, **kwargs)' != '(attr, /, *attrs)' |
| `GAP-A-_stat-linux` (proposed) | below-floor | 0/9 | 9 | - | 9 x skipped: need _stat extension |
| `GAP-A-stat-linux` | below-floor (below floor only through C-accelerator tests) | 9/18 | 9 | - | 9 x C-accelerator tests: counted in GAP-A-_stat-linux |
| `GAP-A-_stat-windows` (proposed) | below-floor | 0/7 | 7 | - | 7 x skipped: need _stat extension |
| `GAP-A-stat-windows` | below-floor (below floor only through C-accelerator tests) | 7/14 | 7 | - | 7 x C-accelerator tests: counted in GAP-A-_stat-windows |
| `GAP-A-_strptime-linux` | below-floor | 47/50 | 3 | 2 | 1 x AssertionError: False is not true : timezone gmt-05:00 not found in (frozens |

### Class `tier-e`: 18 gaps

| gap | status | N/D | failing tests | failing, cause not in saved stderr | top cluster |
| --- | --- | --- | --- | --- | --- |
| `GAP-E-_dbm-linux` (proposed) | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named '_dbm' |
| `GAP-E-_dbm-windows` (proposed) | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named '_dbm' |
| `GAP-E-_gdbm-linux` (proposed) | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named '_gdbm' |
| `GAP-E-_gdbm-windows` (proposed) | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named '_gdbm' |
| `GAP-E-_interpreters-linux` (proposed) | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named '_interpreters' |
| `GAP-E-_interpreters-windows` (proposed) | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named '_interpreters' |
| `GAP-E-_remote_debugging-linux` (proposed) | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named '_remote_debugging' |
| `GAP-E-_remote_debugging-windows` (proposed) | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named '_remote_debugging' |
| `GAP-E-_testcapi-linux` | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named '_testcapi' |
| `GAP-E-_testcapi-windows` | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named '_testcapi' |
| `GAP-E-_testinternalcapi-linux` | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named '_testinternalcapi' |
| `GAP-E-_testinternalcapi-windows` | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named '_testinternalcapi' |
| `GAP-E-_tracemalloc-linux` (proposed) | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named '_tracemalloc' |
| `GAP-E-_tracemalloc-windows` (proposed) | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named '_tracemalloc' |
| `GAP-E-readline-linux` | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named 'readline' |
| `GAP-E-readline-windows` | tier-e-generic | - | 0 | - | 1 x ModuleNotFoundError: No module named 'readline' |
| `GAP-E-tkinter-linux` | tier-e-generic | - | 0 | - | 2 x ModuleNotFoundError: No module named '_tkinter' |
| `GAP-E-tkinter-windows` | tier-e-generic | - | 0 | - | 2 x ModuleNotFoundError: No module named '_tkinter' |

## Data notes

- Clusters come from the result JSON's `stderr_tail`, which keeps only the last 3000 characters of the run. Most failing tests of a big file are not named there and fall in `unknown` (column "failing, cause not in saved stderr"); a cluster shown as "top" can be a handful of tests. G2 planners need a verbose rerun of the module (`README.md`) to cluster its failures before planning.
- `test_abc` (windows): CPython ran 74 tests but the result file holds 37 distinct test ids (test method ids collide across the classes of a file that builds its classes by inheritance), so its rate is computed on collapsed data: each id counts once, whatever the number of tests behind it.
- `test_abc` (linux): CPython ran 74 tests but the result file holds 37 distinct test ids (test method ids collide across the classes of a file that builds its classes by inheritance), so its rate is computed on collapsed data: each id counts once, whatever the number of tests behind it.
- `_lsprof` (windows): test id `test_cprofile` was dropped when the table was loaded: moved to test_profiling in CPython 3.15 (test_cprofile: no such test file or package in the corpus). The module has no test id, so its status comes from its import alone.
- `_lsprof` (linux): test id `test_cprofile` was dropped when the table was loaded: moved to test_profiling in CPython 3.15 (test_cprofile: no such test file or package in the corpus). The module has no test id, so its status comes from its import alone.
- `test_asyncio.test_tools` (windows) fails to import with "No module named '_remote_debugging'", a tier E module (proposed): pyJVM will not provide it, so the test file can never pass as it stands.
- `test_asyncio.test_tools` (linux) fails to import with "No module named '_remote_debugging'", a tier E module (proposed): pyJVM will not provide it, so the test file can never pass as it stands.

## Hang deselects and final timeouts

Deselections that came from a hang (added by the tool during the run, reason `hang on pyJVM, <date>`); the OS is the one whose result file records the hang:

| deselected test | reason | found on |
| --- | --- | --- |
| `test_itertools:TestBasicOps.test_tee_concurrent` | hang on pyJVM, 2026-12-12 | windows (test_itertools), linux (test_itertools) |
| `test_general:CMiscIOTest.test_nonblock_pipe_write_bigbuf` | hang on pyJVM, 2026-12-12 | windows (test_io.test_general) |
| `test_textio:CTextIOWrapperTest.test_read_non_blocking` | hang on pyJVM, 2026-12-12 | windows (test_io.test_textio) |
| `test_sendfile:ProactorEventLoopTests.test_sendfile_fallback_close_peer_in_the_middle_of_receiving` | hang on pyJVM, 2026-12-12 | windows (test_asyncio.test_sendfile) |
| `test_signals:CSignalsTest.test_interrupted_write_buffered` | hang on pyJVM, 2026-12-12 | linux (test_io.test_signals) |

Standing deselections (safety rules, applied on both sides on every OS they exist on):

| deselected test | reason |
| --- | --- |
| `test_subprocess:test_preexec_fork_failure` | standing rule: this test is never run |
| `test_windows:Win32KillTests.test_kill_sigterm` | console control events must not reach other processes |
| `test_windows:Win32KillTests.test_kill_int` | console control events must not reach other processes |
| `test_windows:Win32KillTests.test_CTRL_C_EVENT` | console control events must not reach other processes |
| `test_windows:Win32KillTests.test_CTRL_BREAK_EVENT` | console control events must not reach other processes |

Test ids that ended as `timeout` after the hang rerun (a second timeout is final):

| OS | test id | attempts | stuck test of the verbose rerun (now deselected) |
| --- | --- | --- | --- |
| windows | `test_asyncio.test_sendfile` | 3 | `test.test_asyncio.test_sendfile.ProactorEventLoopTests.test_sendfile_fallback_close_peer_in_the_middle_of_receiving` |
| windows | `test_io.test_general` | 3 | `test.test_io.test_general.CMiscIOTest.test_nonblock_pipe_write_bigbuf` |
| linux | `test_io.test_signals` | 3 | `test.test_io.test_signals.CSignalsTest.test_interrupted_write_buffered` |

## Proposed tiers

For the owner to confirm (plan section 8, answer 3): C modules that CPython has and the roadmap puts in no tier. The audit measures each under the tier shown. Import results are per OS and lane (module status; `not-run` when the lane's file lacks a name); test results are lane 3.15.

| module | proposed tier | reason | imports (windows 313 / 314 / 315; linux 313 / 314 / 315) | tests (windows; linux) |
| --- | --- | --- | --- | --- |
| `_elementtree` | A | a Python fallback (xml.etree.ElementTree's pure-Python classes) exists and is what pyJVM uses today | ok / ok / ok; ok / ok / ok | no-test (no test id); no-test (no test id) |
| `_datetime` | A | a Python fallback (_pydatetime) exists and is what pyJVM uses today | ok / ok / ok; ok / ok / ok | below-floor 0/539 (C-variant tests of _pydatetime (test_datetime)); below-floor 0/555 (C-variant tests of _pydatetime (test_datetime)) |
| `_decimal` | A | a Python fallback (_pydecimal) exists and is what pyJVM uses today | ok / ok / ok; ok / ok / ok | below-floor 0/335 (C-variant tests of _pydecimal (test_decimal)); below-floor 0/335 (C-variant tests of _pydecimal (test_decimal)) |
| `_pickle` | A | a Python fallback (the pure-Python pickle classes) exists and is what pyJVM uses today | ok / ok / ok; ok / ok / ok | below-floor 0/554 (C-variant tests of pickle (test_pickle)); below-floor 0/551 (C-variant tests of pickle (test_pickle)) |
| `_bisect` | A | a Python fallback (the pure-Python bisect functions) exists and is what pyJVM uses today | ok / ok / ok; ok / ok / ok | below-floor 0/23 (C-variant tests of bisect (test_bisect)); below-floor 0/23 (C-variant tests of bisect (test_bisect)) |
| `_heapq` | A | a Python fallback (the pure-Python heapq functions) exists and is what pyJVM uses today | ok / ok / ok; ok / ok / ok | below-floor 0/34 (C-variant tests of heapq (test_heapq)); below-floor 0/34 (C-variant tests of heapq (test_heapq)) |
| `_functools` | A | a Python fallback (the pure-Python functools classes) exists and is what pyJVM uses today | ok / ok / ok; ok / ok / ok | below-floor 0/124 (C-variant tests of functools (test_functools)); below-floor 0/124 (C-variant tests of functools (test_functools)) |
| `_abc` | A | a Python fallback (_py_abc) exists and is what pyJVM uses today | ok / ok / ok; ok / ok / ok | no-test (no test id); no-test (no test id) |
| `_stat` | A | a Python fallback (the pure-Python stat constants and functions) exists and is what pyJVM uses today | ok / ok / ok; ok / ok / ok | below-floor 0/7 (C-variant tests of stat (test_stat)); below-floor 0/9 (C-variant tests of stat (test_stat)) |
| `_statistics` | A | a Python fallback (statistics' pure-Python _normal_dist_inv_cdf) exists and is what pyJVM uses today | ok / ok / ok; ok / ok / ok | no-test (no test id); no-test (no test id) |
| `_zoneinfo` | A | a Python fallback (zoneinfo._zoneinfo) exists and is what pyJVM uses today | import-fail / import-fail / import-fail; ok / ok / ok | import-fail (no test id); no-test (no test id) |
| `_uuid` | A | a Python fallback (uuid's pure-Python generators) exists and is what pyJVM uses today | ok / ok / ok; ok / ok / ok | no-test (no test id); no-test (no test id) |
| `_hmac` | A | a Python fallback (hmac's pure-Python implementation) exists and is what pyJVM uses today | ok / ok / ok; ok / ok / ok | no-test (no test id); no-test (no test id) |
| `_types` | A | a Python fallback (types.py builds the same names itself) exists and is what pyJVM uses today | ok / ok / ok; ok / ok / ok | no-test (no test id); no-test (no test id) |
| `_suggestions` | A | a Python fallback (traceback's pure-Python suggestion code) exists and is what pyJVM uses today | ok / ok / ok; ok / ok / ok | no-test (no test id); no-test (no test id) |
| `_sysconfig` | A | a Python fallback (sysconfig's pure-Python paths) exists and is what pyJVM uses today | ok / ok / ok; ok / ok / ok | no-test (no test id); no-test (no test id) |
| `pyexpat` | B | xml.etree's parser, plistlib, xmlrpc and xml.sax need it; a parser over the JDK or a vendored one | import-fail / import-fail / import-fail; import-fail / import-fail / import-fail | import-fail -; import-fail - |
| `_zstd` | B | Python 3.14 and later; a bundled pure-Java codec like _bz2 and _lzma | absent-ok / import-fail / import-fail; absent-ok / import-fail / import-fail | import-fail 0/119; import-fail 0/119 |
| `_lsprof` | C | a profiler has to sit on pyJVM's own call events | import-fail / import-fail / import-fail; import-fail / import-fail / import-fail | import-fail (no test id); import-fail (no test id) |
| `_symtable` | C | the symbol tables come from pyJVM's own compiler | import-fail / import-fail / import-fail; import-fail / import-fail / import-fail | import-fail -; import-fail - |
| `faulthandler` | C | JVM thread dumps and signal hooks, no C stack walking | import-fail / import-fail / import-fail; import-fail / import-fail / import-fail | import-fail -; import-fail - |
| `_multiprocessing` | D | semaphores through FFM; the test_multiprocessing_* files are too heavy for this audit | import-fail / import-fail / import-fail; import-fail / import-fail / import-fail | import-fail (no test id); import-fail (no test id) |
| `_posixshmem` | D | shm_open through FFM | n/a; import-fail / import-fail / import-fail | n/a; import-fail (no test id) |
| `syslog` | D | libc syslog through FFM | n/a; import-fail / import-fail / import-fail | n/a; import-fail 0/8 |
| `_wmi` | D | a COM query through FFM | import-fail / import-fail / import-fail; n/a | import-fail -; n/a |
| `_tracemalloc` | E | the JVM has no allocation hook | tier-e-generic / tier-e-generic / tier-e-generic; tier-e-generic / tier-e-generic / tier-e-generic | tier-e-generic (no test id); tier-e-generic (no test id) |
| `_interpreters` | E | pyJVM has no sub-interpreters | tier-e-generic / tier-e-generic / tier-e-generic; tier-e-generic / tier-e-generic / tier-e-generic | tier-e-generic (no test id); tier-e-generic (no test id) |
| `_remote_debugging` | E | it reads the memory of a CPython process | tier-e-generic / tier-e-generic / tier-e-generic; tier-e-generic / tier-e-generic / tier-e-generic | tier-e-generic (no test id); tier-e-generic (no test id) |
| `_dbm` | E | needs a system library; dbm.dumb and dbm.sqlite3 cover the use | tier-e-generic / tier-e-generic / tier-e-generic; tier-e-generic / tier-e-generic / tier-e-generic | tier-e-generic (no test id); tier-e-generic (no test id) |
| `_gdbm` | E | needs a system library; dbm.dumb and dbm.sqlite3 cover the use | tier-e-generic / tier-e-generic / tier-e-generic; tier-e-generic / tier-e-generic / tier-e-generic | tier-e-generic (no test id); tier-e-generic (no test id) |

## Tier E results

What pyJVM raised for each tier E name, as measured (lane 3.15). `tier-e-ok` needs `ModuleNotFoundError`, the right `name` and the text `No module named 'x' (not supported on pyJVM: <reason>)`; a CPython-style text with no reason is `tier-e-generic` (a gap); anything else is `tier-e-wrong`. The `os.fork` and `os.forkpty` attributes are `tier-e-ok` when absent.

| module | name | OS | CPython | pyJVM exception (or attribute) | `name` attribute | text | status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `_testinternalcapi` | `_testinternalcapi` | windows | OK | ModuleNotFoundError | '_testinternalcapi' | No module named '_testinternalcapi' | tier-e-generic |
| `_testinternalcapi` | `_testinternalcapi` | linux | OK | ModuleNotFoundError | '_testinternalcapi' | No module named '_testinternalcapi' | tier-e-generic |
| `tkinter` | `_tkinter` | windows | OK | ModuleNotFoundError | '_tkinter' | No module named '_tkinter' | tier-e-generic |
| `tkinter` | `tkinter` | windows | OK | ModuleNotFoundError | '_tkinter' | No module named '_tkinter' | tier-e-generic |
| `tkinter` | `_tkinter` | linux | OK | ModuleNotFoundError | '_tkinter' | No module named '_tkinter' | tier-e-generic |
| `tkinter` | `tkinter` | linux | OK | ModuleNotFoundError | '_tkinter' | No module named '_tkinter' | tier-e-generic |
| `readline` | `readline` | windows | ModuleNotFoundError | ModuleNotFoundError | 'readline' | No module named 'readline' | tier-e-generic |
| `readline` | `readline` | linux | OK | ModuleNotFoundError | 'readline' | No module named 'readline' | tier-e-generic |
| `_testcapi` | `_testcapi` | windows | OK | ModuleNotFoundError | '_testcapi' | No module named '_testcapi' | tier-e-generic |
| `_testcapi` | `_testcapi` | linux | ModuleNotFoundError | ModuleNotFoundError | '_testcapi' | No module named '_testcapi' | tier-e-generic |
| `os.fork` | `os.fork` | windows | absent | absent | - | - | tier-e-ok |
| `os.fork` | `os.fork` | linux | present | absent | - | - | tier-e-ok |
| `os.forkpty` | `os.forkpty` | windows | absent | absent | - | - | tier-e-ok |
| `os.forkpty` | `os.forkpty` | linux | present | absent | - | - | tier-e-ok |
| `_tracemalloc (proposed)` | `_tracemalloc` | windows | OK | ModuleNotFoundError | '_tracemalloc' | No module named '_tracemalloc' | tier-e-generic |
| `_tracemalloc (proposed)` | `_tracemalloc` | linux | OK | ModuleNotFoundError | '_tracemalloc' | No module named '_tracemalloc' | tier-e-generic |
| `_interpreters (proposed)` | `_interpreters` | windows | OK | ModuleNotFoundError | '_interpreters' | No module named '_interpreters' | tier-e-generic |
| `_interpreters (proposed)` | `_interpreters` | linux | OK | ModuleNotFoundError | '_interpreters' | No module named '_interpreters' | tier-e-generic |
| `_remote_debugging (proposed)` | `_remote_debugging` | windows | OK | ModuleNotFoundError | '_remote_debugging' | No module named '_remote_debugging' | tier-e-generic |
| `_remote_debugging (proposed)` | `_remote_debugging` | linux | OK | ModuleNotFoundError | '_remote_debugging' | No module named '_remote_debugging' | tier-e-generic |
| `_dbm (proposed)` | `_dbm` | windows | ModuleNotFoundError | ModuleNotFoundError | '_dbm' | No module named '_dbm' | tier-e-generic |
| `_dbm (proposed)` | `_dbm` | linux | OK | ModuleNotFoundError | '_dbm' | No module named '_dbm' | tier-e-generic |
| `_gdbm (proposed)` | `_gdbm` | windows | ModuleNotFoundError | ModuleNotFoundError | '_gdbm' | No module named '_gdbm' | tier-e-generic |
| `_gdbm (proposed)` | `_gdbm` | linux | ModuleNotFoundError | ModuleNotFoundError | '_gdbm' | No module named '_gdbm' | tier-e-generic |

## Proposed corrections to the roadmap's tier table

`ROADMAP.md` is not edited by the audit; these are the differences between its tier table and the measurements.

1. The tier table puts 30 C modules that CPython has in no tier (plan section 0.1); the audit measured them under a proposed tier: tier A: `_elementtree`, `_datetime`, `_decimal`, `_pickle`, `_bisect`, `_heapq`, `_functools`, `_abc`, `_stat`, `_statistics`, `_zoneinfo`, `_uuid`, `_hmac`, `_types`, `_suggestions`, `_sysconfig`; tier B: `pyexpat`, `_zstd`; tier C: `_lsprof`, `_symtable`, `faulthandler`; tier D: `_multiprocessing`, `_posixshmem`, `syslog`, `_wmi`; tier E: `_tracemalloc`, `_interpreters`, `_remote_debugging`, `_dbm`, `_gdbm`. Add each to its tier once the owner confirms (section "Proposed tiers"); `pyexpat` in particular is needed by `xml.etree`, `plistlib` and `xmlrpc`.
2. Tier A is "no work: use CPython's Python fallback", but 14 of its 14 modules are not at the floor on some OS as measured: `_pyio` (windows timeout, linux timeout); `_pydatetime` (windows below-floor, linux below-floor); `_pydecimal` (windows below-floor, linux below-floor); `_py_abc` (windows below-floor, linux below-floor); `pickle` (windows below-floor, linux below-floor); `json` (windows test-import-error, linux test-import-error); `heapq` (windows below-floor, linux below-floor); `bisect` (windows below-floor, linux below-floor); `operator` (windows below-floor, linux below-floor); `functools` (windows below-floor, linux below-floor); `stat` (windows below-floor, linux below-floor); `warnings` (windows below-floor, linux below-floor); `_strptime` (windows test-import-error, linux below-floor); `xml.etree` (windows test-import-error, linux test-import-error). The measurement mixes two causes. (a) C-accelerator test classes (`TestHeapC`, `_Fast`, `CPickler...`: 9 of these modules have some, see "Owner decision") fail whatever the Python fallback does; leaving them out, 4 of the 14 are at the floor on every OS: `_pydecimal`, `heapq`, `bisect`, `stat`. Those tests are the evidence of the proposed C rows (`_heapq`, `_bisect`, `_pickle`, `_datetime`, `_functools`, `_stat`, `_decimal`), which is where their gaps are planned. (b) The rest is a gap of the fallback itself: `_pyio` (windows timeout, linux timeout); `_pydatetime` (windows below-floor, linux below-floor); `_py_abc` (windows below-floor, linux below-floor); `pickle` (windows below-floor, linux below-floor); `json` (windows test-import-error, linux test-import-error); `operator` (windows below-floor, linux below-floor); `functools` (windows below-floor, linux below-floor); `warnings` (windows below-floor, linux below-floor); `_strptime` (windows test-import-error, linux below-floor); `xml.etree` (windows test-import-error, linux test-import-error). Tier A needs gap tickets for (b); the fallback being present is not the same as the module's test file passing, and for (a) tier A "no work" holds only if the owner decides the C classes count for the C module's row alone.
3. Tier A names `_pyio` for `io`, but pyJVM's `io` runs on the Java module `_io` (it is in `sys.builtin_module_names` on both OSes; `_pyio` is the unfrozen Lib file). `test_io` exercises both: the C-flavoured classes of `test_io` measure `_io`, the Python ones `_pyio`. Rename the tier A entry to `io` (Java `_io`) with `_pyio` as its fallback check; the gap rows of `_pyio` in `gaps.json` are `test_io.*`.
4. The tier D row marks `_curses`, `_sqlite3`, `_ctypes` as done (N6); the audit finds `_sqlite3`: windows below-floor, linux below-floor; `_ctypes`: windows below-floor, linux below-floor. "Done" there means the module imports and its own tests ran in N6; it does not mean the 95% floor, which is what this audit measures.
5. `_json` is listed as "speedups, later", but it is not optional: every one of the `test_json.*` test ids fails to import (the corpus's test_json/__init__.py:14 assigns `cjson.JSONDecodeError` unconditionally and `cjson` is None without `_json`), so tier A `json` cannot reach the floor on any OS until `_json` can be imported. State: `_json` windows import-fail, linux import-fail; `json` windows test-import-error, linux test-import-error. Move `_json` out of "later".
6. `_zoneinfo` (windows) fails with "No module named '_sysconfig'": importing `zoneinfo` pulls in the C module `_sysconfig`. The row of `_sysconfig` probes only `sysconfig` (its Python fallback), so its own state is `windows no-test, linux no-test` and hides this. Make that row probe `_sysconfig` itself, or make `_zoneinfo` depend on it in the tier table.
7. Tier E names `tkinter`; the exception pyJVM raises for `import tkinter` carries `name='_tkinter'` (the C module behind it), as CPython's does. The tier E status accepts `tkinter` raising for `_tkinter`; the roadmap should list `_tkinter` beside it.
8. CPython itself lacks these tier E names on the OS shown (the audit counts them as tier E results all the same, since the reference run is a ModuleNotFoundError too): `_dbm` (windows), `_gdbm` (linux), `_gdbm` (windows), `_testcapi` (linux), `readline` (windows).
9. The Phase 4 exit gate says tier E modules "raise `ImportError` with a clear message". Owner answer 4 settles the form: `ModuleNotFoundError` (CPython's type, `name` set) with the text `No module named 'x' (not supported on pyJVM: <reason>)`. Reword the gate to that.
