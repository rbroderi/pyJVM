<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# N6 ctypes ticket 19: CPython's own test_ctypes on pyJVM (3.15 lane)

Method: `tools/build_ctypes_test.py` builds CPython's `Modules/_ctypes/_ctypes_test.c` unmodified (it compiled the first time
on both OSes) against stub `Python.h` / `pyconfig.h` (`tests/native/ctypes_test_stub/`; every Python API function the file
calls is an `abort()` stub, none is reached), and extracts the `Lib/test/{__init__,support,libregrtest,test_ctypes}` corpus
from the tag with `git archive` into the native cache (`ctypes-test-corpus-v<X.Y.Z>`). Each `test_ctypes` file ran alone,
through `tools/run_cpython_test.py` with `work/c1/regrtest_guard.py` as the runner, CPython reference first and then pyJVM, on
the 3.15 lane on Windows 11 and on WSL Ubuntu. Every run had `--timeout 1800` inside an outer limit and the shared run lock.

Notes on the corpus and the harness:

* The tag is v3.15.2 (the lane's own version). The `E:\cpython` / `~/cpython` checkouts sit at 3.15.0rc2 and differ in three
  files, so the corpus comes from the tag, not the working tree. It holds 58 test files (not 61: the plan counted loosely).
* The stub header defines more than the six functions its comment first listed (the exception, None, unicode and list helpers
  the file touches); all abort.
* On Windows the CPython reference uses its own `_ctypes_test.pyd`. CPython on WSL has no `_ctypes_test`, so the reference lane
  there gets the same stub-built module as pyJVM. That module has no methods besides `func()` and `func_si()`: the real
  module's `get_last_tf_arg_s`, `get_last_tf_arg_u` and `get_generated_test_data` live in the part of the C file that needs
  the Python API, so they are not reachable (H1 below). The Linux reference therefore fails the same tests as pyJVM there.
* W1 (gap, Windows only): pyJVM's Windows build has no `sys.getwindowsversion`, which `test.support.os_helper` calls at import.
  The runner prepends a three-line shim (`platform == 2`) guarded by `hasattr`. Not fixed here (runtime change).
* Windows pyJVM `import ctypes` of the corpus works only with that shim; Linux needs nothing.
* `PYTHONDONTWRITEBYTECODE` was unset, `PYJVM_REQUIRE_RUST=1`, `PYJVM_SQLITE3_REQUIRE=vendored`.
* A full pass over one OS takes about 20 minutes (17 to 25 s a file, the JVM start dominating).
* No `hs_err` log came from any file except the three `test_numbers` crashes below; no other JVM left a crash log, and no
  process was left behind.

## Hangs and crashes (each a finding)

| test | OS | what happens | CPython on the same OS |
|---|---|---|---|
| `test_as_parameter` `*.test_recursive_as_param` (4 classes) | both | never returns: an infinite loop in `_conv_param` following `_as_parameter_` (not a recursion, so no RecursionError); killed by hand, then deselected | passes (RecursionError is raised) |
| `test_numbers.NumberTestCase.test_int_from_address`, `test_float_from_address`, `test_char_from_address` | Windows (`hs_err_25880`: `ScopedMemoryAccess.getByte`, `Unsafe.getLongUnaligned`) and Linux (`hs_err_2147420`: `VarHandleSegmentAsBytes.get`, `Unsafe.getLongUnaligned`) | the JVM dies (SIGSEGV / access violation): the tests read memory at `array.array.buffer_info()[0]`, an address that is not a native address in pyJVM | all 19 tests pass (2 skipped) |

Ticket 19 deselected these four through `C1_DESELECT_FILE` (`work/n6/ctypes/t19/deselect.txt` in the scratch area, read by the
guard; a deselected test prints `RESULT <id> deselected` on both lanes), so the rest of both files could run.

**Ticket 21 fixed both; nothing is deselected any more** (the ticket 21 runs use an empty deselect file):

* `from_address`: the cause was `array.array.buffer_info()`, which returned `System.identityHashCode(array) * 16`, a number that
  is no address at all. An array now keeps its elements in a Java `byte[]` until `buffer_info()` is first called, and in a native
  block from then on (`ArrayData`: `Arena.ofAuto`, 16-byte aligned like malloc, freed with the array; every array method goes
  through the storage methods). The address is real, so `from_address` reads and writes the array's own elements in both
  directions, as in CPython. `buffer_info()` of an array that never had storage is `(0, 0)`, as in CPython. The fix is in the
  runtime's `array` module, not in ctypes: `from_address` of a wrong address still ends the JVM, as it ends CPython.
* `test_recursive_as_param`: `_conv_param` follows `_as_parameter_` in a loop; it now raises
  `RecursionError("maximum recursion depth exceeded while processing _as_parameter_")` after 100000 links, which the call turns
  into `ArgumentError: argument 1: RecursionError: ...`. Measured on CPython (Windows): 3.14 and 3.15 raise `ArgumentError:
  argument 1: RecursionError: Stack overflow (used 1952 kB) while processing _as_parameter_` for an undeclared argument (a chain
  of 20000 links converts; the limit depends on the C stack: 50000 raises on 3.14, 30000 already on 3.15); `from_param` of every type raises `RecursionError` on all three lanes; 3.13 has no
  check on the undeclared path and dies of a stack overflow (`0xC00000FD`). The `from_param` paths already recursed in Python and
  raised `RecursionError`; only the undeclared-argument loop hung.
* `test_float_overflow` (P6) is fixed too: the ctypes float types raise `OverflowError: int too large to convert to float`
  for an int beyond the double range (`primitive._int_to_float` and `CtypesCodes.realValue`; measured, the same text on
  3.13-3.15). The test builds its int with `int(sys.float_info.max)`, and the runtime's `int()` of a float clamped to the 64-bit
  range (`int(1e19)` gave 9223372036854775807); `PyRuntime.int_` now converts a float outside that range exactly, and raises
  CPython's errors for inf and NaN.

## Causes (every non-ok test has one)

Codes: **P** pyJVM gap to fix later; **D** documented difference (ctypes plan 1.5 / 1.7); **H** harness or CPython-internals
limit (the test cannot pass on this build of the corpus or needs CPython's own C API).

| code | cause | tests |
|---|---|---|
| D1.7 | `from_buffer` refuses `bytearray` and views of one ("cannot share the memory ... use from_buffer_copy()"); `array.array` is shared since Q1b T8 | test_aligned_structures (8), test_bitfields (3: uint32 swap x2, union_bitfield), test_frombuffer (1: `test_from_buffer_memoryview`) |
| P9 | resolved in Q1c C3 (2026-12-14): the view was held by JVM local slots of the compiled code (temporaries, argument slots, loop iterators, comprehension and `with` slots), not by unittest; the compiler now clears them, and `test_from_buffer` is ok on Windows and Linux (3.15 lane; test_frombuffer: 5 ok, 1 skipped, `test_from_buffer_memoryview` still errors on D1.7); conformance case `deleted_locals_collect`. Before: Q1b T8: `test_frombuffer.test_from_buffer` passes the array rows now but its `a.append(100)` after `del x; del y; gc.collect()` still raises BufferError: a view (also a plain `memoryview(a)`, no ctypes) stays reachable after `self.assertRaises(BufferError, a.append, 100)` in the same test (with the callable or the `with` form), where a `try/except` in the same frame does not keep it. Found by T8, not part of it (runtime retention through unittest's assertRaises path, not analysed further; probes `E:\pyjvm-work\q1b\t8\probe_fb*.py`) | none (was test_frombuffer (1)) |
| P1 | `test_type_flags` / `test_cfield_type_flags`: `Py_TPFLAGS` bits of the ctypes types are 0 (the type has no flag word) | test_arrays, test_funcptr, test_pointers, test_simplesubclasses, test_structunion (Structure, Union), test_struct_fields |
| P2 | `test_metaclass_details`: the metaclass `__init__` does not validate (SystemError / TypeError not raised, or `_length_` / `_type_` message differs) | test_arrays, test_funcptr, test_pointers, test_simplesubclasses, test_structunion (x2) |
| P3 | resolved in Q1 T1 (one `_ctypes.CArgObject` class for `byref` and the `from_param` results, with `_obj`; `c_char_p` / `c_wchar_p` accept `byref` of their char type): `POINTER(T).from_param(None)` returns None (`test_int_pointers`). test_numbers, test_parameters and test_prototypes pass completely and are pinned | none |
| P4 | `test_slots` and `test_mro` of the ctypes classes differ from CPython's | test_byteswap, test_functions |
| P5 | pointer-type cache of custom ctypes types (`test_creating_pointer_in_dunder_init_3`, `test_custom_pointer_cache_for_ctypes_type1/2`, `test_deprecated_cache_with_ints`) | test_c_simple_type_meta (3), test_pointers (1) |
| P6 | resolved in ticket 21: `c_double(big_int)` raises OverflowError (`test_float_overflow`). `test_numbers.test_from_param` (listed here before) is P3: it compares `type(c_int.from_param(0))` with `type(byref(c_int(0)))` | none |
| P7 | pickling a ctypes object includes the `_rawffi` buffer in its state instead of CPython's `__reduce__` | test_pickling (12: `test_simple` and `test_struct` for six protocols) |
| P8 | `test_delattr.test_raw`, `test_memfunctions.test_overflow`, `test_pep3118.test_native_types`, `test_structures.test_pass_by_value_finalizer`, `test_win32` (`test_winerror`: GetLastError code, `test_COMError`), `test_errno.test_open` (Windows; CPython skips it: CPython's `find_library("c")` returns None on Windows, so it skips with "Unable to find C library"; pyJVM's returns `msvcrt.dll` (the `sys.version` "MSC v." gap of the ticket 17 amendment), so the test runs and fails), `test_dlerror.test_null_dlsym` (Linux), `test_buffers.test_create_unicode_buffer_non_bmp` (Windows), `test_strings.test_del_segfault`, `test_loading` (`test_1703286_B`, `test_load_dll_with_flags`: Windows), `test_find.test_shell_injection` (Windows), `test_random_things.test_TypeErrorDivisionError` and `call_function_TestCase.test` ("this function takes 0 arguments (1 given)") | one line each; the assertion text is in `out-*/<file>.jvm.err` of the run, not analysed further |
| H1 | `_ctypes_test` functions the stub build cannot reach: `get_last_tf_arg_s`, `get_last_tf_arg_u`, `get_generated_test_data` | test_cfuncs (56 on Windows pyJVM; on Linux the reference fails the same 28), test_generated_structs |
| H2 | needs CPython's own C API or internals: `pythonapi` symbols (`PyBytes_FromStringAndSize`, `PyOS_snprintf`, `Py_GetVersion`), `_PyImport_FrozenBootstrap`, `sys.getrefcount` (skips), `gc.get_objects` (JVM heap cannot be enumerated), the `pyjvm` executable name as a subprocess (`test_finalize`), `test_optimizeflag`, `test_issue_7959`, `test_internals.test_c_char_p` (refcount of the buffer object), `test_restype_py_object_with_null_return` | test_python_api (2 + 3 skips), test_values (2), test_refcounts (2 + 3 skips), test_callbacks (Windows: 2, Linux: 1), test_pointers (1), test_internals (1) |
| H3 | resolved: `my_wcslen` / `my_wcsdup` are compiled only under `HAVE_WCHAR_H` (CPython's PC/pyconfig.h and configure define it); the first stub pyconfig.h left it out, which made test_unicode fail (2 errors) and the Linux reference too. The stub now defines it, and test_unicode passes on both OSes | none |
| H3b | after the HAVE_WCHAR_H fix, the stub also defines `_Py_FFI_SUPPORT_C_COMPLEX` on Linux (configure does; CPython's Windows pyconfig does not), so `my_csqrt` and the complex functions of the generated header are compiled | `test_libc.test_csqrt` stays skipped on pyJVM (S5) |
| H4 | test_objects is a doctest module: the guard collects 0 tests from it (`load_tests`), CPython's own runner runs 1 | test_objects |
| H5 | CPython reference could not run `test_parameters` on WSL (no CPython result). (`test_libc`'s 1 Linux reference error was a stub artifact; after H3b the Linux reference passes 3/3) | test_parameters |

## Skips that pyJVM shows and CPython does not

Each test below is skipped on pyJVM and ran (ok) in the CPython reference of the same OS. The reasons are the decorators in
the v3.15.2 sources.

| code | test | OS | why it is skipped |
|---|---|---|---|
| S1 | `test_anon.test_issue31490`, `test_parameters.test_issue31311`, `test_parameters.test_from_param_result_refcount`, `test_structures.test_packed_c_limits` | both (test_parameters: the Linux reference gave no result; test_packed_c_limits: the Linux reference errors) | `@support.cpython_only` |
| S2 | `test_memfunctions.test_string_at`, `test_python_api.test_PyString_FromString`, `test_PyLong_Long`, `test_PyObj_FromPtr`, `test_refcounts.RefcountTestCase.test_1`, `test_refcount`, `test_refcounts.AnotherLeak.test_callback_py_object_none_return`, `test_stringptr.test__POINTER_c_char` | both | `@support.refcount_test` (pyJVM has no reference counts; `sys.getrefcount` based) |
| S3 | `test_frombuffer.test_fortran_contiguous` | Windows | `import _testbuffer` fails (CPython's C test module is not built); `skipTest` |
| S4 | `test_win32.FunctionCallTestCase.test_SEH` | Windows | `skipUnless('MSC' in sys.version)`: the pyJVM `sys.version` has no "MSC v." part (ticket 17 amendment gap) |
| S5 | complex types: `test_numbers.test_complex`, `test_complex_round_trip`, `test_byteswap.test_endian_float_complex`, `test_endian_double_complex`, `test_libc.test_csqrt` | Linux (on Windows the CPython reference skips them too) | `skipUnless(hasattr(ctypes, "c_double_complex"))` / "requires C11 complex type": pyJVM has no complex ctypes types |

## Groups and counts

Group (i): needs only libc / kernel32 (R4-01 core). Group (ii): imports `_ctypes_test`. Group (iii): CPython-internals tests
(refcounts, `_testcapi`, `pythonapi`, subprocess tests). Cells are ok/skipped/failed/errors/deselected for pyJVM, then the
same for CPython; "none" means the file gave no result.

### Group (i)

| file | win pyJVM (ok/skip/fail/err/desel) | win CPython | linux pyJVM | linux CPython |
|---|---|---|---|---|
| test_aligned_structures | 4/0/0/8/0 | 12/0/0/0/0 | 4/0/0/8/0 | 12/0/0/0/0 |
| test_anon | 4/1/0/0/0 | 5/0/0/0/0 | 4/1/0/0/0 | 5/0/0/0/0 |
| test_array_in_pointer | 2/0/0/0/0 | 2/0/0/0/0 | 2/0/0/0/0 | 2/0/0/0/0 |
| test_arrays | 15/2/1/1/0 | 17/2/0/0/0 | 15/2/1/1/0 | 17/2/0/0/0 |
| test_buffers | 4/0/0/1/0 | 5/0/0/0/0 | 5/0/0/0/0 | 5/0/0/0/0 |
| test_byteswap | 14/2/1/0/0 | 15/2/0/0/0 | 14/2/1/0/0 | 17/0/0/0/0 |
| test_c_simple_type_meta | 6/0/2/1/0 | 9/0/0/0/0 | 6/0/2/1/0 | 9/0/0/0/0 |
| test_cast | 7/0/0/0/0 | 7/0/0/0/0 | 7/0/0/0/0 | 7/0/0/0/0 |
| test_errno | 1/0/1/0/0 | 1/1/0/0/0 | 1/1/0/0/0 | 1/1/0/0/0 |
| test_find | 2/11/0/1/0 | 3/11/0/0/0 | 6/8/0/0/0 | 6/8/0/0/0 |
| test_frombuffer | 3/1/0/3/0 | 7/0/0/0/0 | 3/1/0/3/0 | 6/1/0/0/0 |
| test_incomplete | 3/0/0/0/0 | 3/0/0/0/0 | 3/0/0/0/0 | 3/0/0/0/0 |
| test_init | 1/0/0/0/0 | 1/0/0/0/0 | 1/0/0/0/0 | 1/0/0/0/0 |
| test_keeprefs | 8/0/0/0/0 | 8/0/0/0/0 | 8/0/0/0/0 | 8/0/0/0/0 |
| test_macholib | 1/3/0/0/0 | 1/3/0/0/0 | 1/3/0/0/0 | 1/3/0/0/0 |
| test_memfunctions | 6/1/1/0/0 | 8/0/0/0/0 | 6/1/1/0/0 | 8/0/0/0/0 |
| test_numbers | 15/2/2/0/0 | 17/2/0/0/0 | 15/2/2/0/0 | 19/0/0/0/0 |
| test_objects | none | 1/0/0/0/0 | none | 1/0/0/0/0 |
| test_pep3118 | 1/0/1/0/0 | 2/0/0/0/0 | 1/0/1/0/0 | 2/0/0/0/0 |
| test_repr | 2/0/0/0/0 | 2/0/0/0/0 | 2/0/0/0/0 | 2/0/0/0/0 |
| test_simplesubclasses | 6/0/1/1/0 | 8/0/0/0/0 | 6/0/1/1/0 | 8/0/0/0/0 |
| test_sizes | 7/0/0/0/0 | 7/0/0/0/0 | 7/0/0/0/0 | 7/0/0/0/0 |
| test_strings | 9/1/0/1/0 | 10/1/0/0/0 | 10/0/0/1/0 | 11/0/0/0/0 |
| test_struct_fields | 27/0/1/0/0 | 28/0/0/0/0 | 27/0/1/0/0 | 28/0/0/0/0 |
| test_structunion | 40/0/4/2/0 | 46/0/0/0/0 | 40/0/4/2/0 | 46/0/0/0/0 |
| test_unaligned_structures | 2/0/0/0/0 | 2/0/0/0/0 | 2/0/0/0/0 | 2/0/0/0/0 |
| test_varsize_struct | 3/0/0/0/0 | 3/0/0/0/0 | 3/0/0/0/0 | 3/0/0/0/0 |
| test_win32_com_foreign_func | 7/0/0/0/0 | 7/0/0/0/0 | 0/1/0/0/0 | 0/1/0/0/0 |
| test_wintypes | 2/0/0/0/0 | 2/0/0/0/0 | 2/0/0/0/0 | 2/0/0/0/0 |

### Group (ii)

| file | win pyJVM (ok/skip/fail/err/desel) | win CPython | linux pyJVM | linux CPython |
|---|---|---|---|---|
| test_as_parameter | 40/0/0/0/0 | 40/0/0/0/0 | 40/0/0/0/0 | 40/0/0/0/0 |
| test_bitfields | 29/0/0/3/0 | 32/0/0/0/0 | 29/0/0/3/0 | 32/0/0/0/0 |
| test_callbacks | 47/0/0/2/0 | 48/1/0/0/0 | 26/2/0/1/0 | 27/2/0/0/0 |
| test_cfuncs | 0/2/0/56/0 | 56/2/0/0/0 | 0/1/0/28/0 | 0/1/0/28/0 |
| test_checkretval | 2/0/0/0/0 | 2/0/0/0/0 | 1/1/0/0/0 | 1/1/0/0/0 |
| test_delattr | 5/0/0/1/0 | 6/0/0/0/0 | 5/0/0/1/0 | 6/0/0/0/0 |
| test_dllist | 2/0/0/0/0 | 2/0/0/0/0 | 2/0/0/0/0 | 2/0/0/0/0 |
| test_funcptr | 5/0/3/0/0 | 8/0/0/0/0 | 6/0/2/0/0 | 8/0/0/0/0 |
| test_functions | 25/0/1/0/0 | 26/0/0/0/0 | 22/2/1/1/0 | 24/2/0/0/0 |
| test_generated_structs | 0/0/0/1/0 | 1/0/0/0/0 | 0/0/0/1/0 | 0/0/0/1/0 |
| test_libc | 2/1/0/0/0 | 2/1/0/0/0 | 2/1/0/0/0 | 3/0/0/0/0 |
| test_loading | 7/2/0/2/0 | 8/3/0/0/0 | 3/8/0/0/0 | 3/8/0/0/0 |
| test_parameters | 11/2/1/1/0 | 15/0/0/0/0 | 11/2/1/1/0 | none |
| test_pickling | 12/0/12/0/0 | 24/0/0/0/0 | 12/0/12/0/0 | 24/0/0/0/0 |
| test_pointers | 34/0/2/2/0 | 38/0/0/0/0 | 34/0/2/2/0 | 38/0/0/0/0 |
| test_prototypes | 9/0/0/4/0 | 13/0/0/0/0 | 9/0/0/4/0 | 13/0/0/0/0 |
| test_refcounts | 1/3/0/2/0 | 6/0/0/0/0 | 1/3/0/2/0 | 6/0/0/0/0 |
| test_returnfuncptrs | 4/0/0/0/0 | 4/0/0/0/0 | 4/0/0/0/0 | 4/0/0/0/0 |
| test_slicing | 6/0/0/0/0 | 6/0/0/0/0 | 6/0/0/0/0 | 6/0/0/0/0 |
| test_stringptr | 2/1/0/0/0 | 3/0/0/0/0 | 2/1/0/0/0 | 3/0/0/0/0 |
| test_structures | 13/6/1/0/0 | 15/5/0/0/0 | 16/3/1/0/0 | 17/2/0/1/0 |
| test_unicode | 7/0/0/0/0 | 7/0/0/0/0 | 7/0/0/0/0 | 7/0/0/0/0 |
| test_values | 3/0/0/2/0 | 5/0/0/0/0 | 3/0/0/2/0 | 5/0/0/0/0 |
| test_win32 | 5/1/2/0/0 | 8/0/0/0/0 | 1/7/0/0/0 | 1/7/0/0/0 |

### Group (iii)

| file | win pyJVM (ok/skip/fail/err/desel) | win CPython | linux pyJVM | linux CPython |
|---|---|---|---|---|
| test_bytes | 7/0/0/0/0 | 7/0/0/0/0 | 6/1/0/0/0 | 6/1/0/0/0 |
| test_dlerror | 0/5/0/0/0 | 0/5/0/0/0 | 4/0/1/0/0 | 5/0/0/0/0 |
| test_internals | 5/0/1/0/0 | 6/0/0/0/0 | 5/0/1/0/0 | 6/0/0/0/0 |
| test_python_api | 1/3/0/2/0 | 6/0/0/0/0 | 1/3/0/2/0 | 6/0/0/0/0 |
| test_random_things | 3/0/1/1/0 | 5/0/0/0/0 | 3/1/1/0/0 | 4/1/0/0/0 |

## Pinned list and R4-01

`tests/test_ctypes_cpython.py` pins the group (i) files that passed completely, as (ok, skipped) per OS: test_anon,
test_array_in_pointer, test_cast, test_incomplete, test_init, test_keeprefs, test_macholib, test_repr, test_sizes,
test_unaligned_structures, test_varsize_struct, test_wintypes on both OSes; test_buffers, test_errno, test_find on Linux only;
test_win32_com_foreign_func on Windows only. After the HAVE_WCHAR_H fix two group (ii) files pass completely on both OSes and
are pinned as well: test_slicing (6/0) and test_unicode (7/0). Three consecutive runs of the whole list (one
pytest invocation, one JVM and one run-lock hold per file, `PYJVM_REQUIRE_CTYPES_TEST=1`): Windows 3 x 13 files all passed,
Linux 3 x 15 files all passed (test_slicing and test_unicode: 3 further runs per OS, all passed). The test runs its child
under the 3.15 lane's interpreter whatever interpreter pytest runs under (the full gates use the 3.13 venv); it was checked
from `.venv313` with `PYJVM_REQUIRE_CTYPES_TEST=1` on both OSes. Linux needed `pytest` and `pytest-timeout` installed into the
clone's `.venv315` and `.venv313` first.

R4-01 "core cases pass": the repo's 13 ctypes cases pass (see the ticket report), but CPython's own group (i) files do **not**
all pass. Of the 29 group (i) files, 13 pass completely on Windows and 15 on Linux; 15 (Windows) and 12 (Linux) have failures
or errors, one (test_objects) gives no result, and test_win32_com_foreign_func is skipped as a module on Linux. The causes are
D1.7 and P1 to P8 above. The only crash was `test_numbers` (three `*_from_address` tests, deselected in ticket 19, fixed in
ticket 21). So "core cases pass" is met for the pinned list only, not for group (i) as a whole.

Ticket 21: `test_as_parameter` passes completely on both OSes (40/0) and is pinned. `test_numbers` is **not** pinned: after the
fix its three `*_from_address` tests and `test_float_overflow` pass, but `test_byref` and `test_from_param` still fail (P3,
`CArgObject` identity, a design difference of plan 1.7 that ticket 21 does not change).

Q1 T1 (P3): with one `CArgObject` class and `POINTER(T).from_param(None)` returning None, `test_numbers` (17/2),
`test_parameters` (13/2) and `test_prototypes` (13/0) pass completely on both OSes (three runs each) and are pinned. The
per-file tables above are ticket 19's run and were not redone.

Q1b T8 (2026-12-11, `from_buffer(array)`): the whole pinned list still passes on both OSes (Windows 19 passed, 3 Linux-only
skipped; Linux 21 passed, 1 Windows-only skipped; no `hs_err`). The three D1.7 files were rerun: test_frombuffer has 2 errors
(was 3; `test_from_buffer` now gets past every from_buffer row and stops at P9, `test_from_buffer_memoryview` is the bytearray
refusal), test_aligned_structures (8) and test_bitfields (3) fail on `bytearray` only. Nothing new is pinned.
