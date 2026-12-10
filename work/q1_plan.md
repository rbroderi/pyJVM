<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Q1 plan: N6 ctypes follow-ups (branch `followups`)

Planner output, 2026-12-09. Base: main `c9ec069` plus the queue commit `6a6656b`. Source of the items: `work/queue.md`, section Q1.
Nothing here was built or run on pyJVM; every "pyJVM today" statement comes from reading the sources. Every "CPython" statement was
measured on the three lane interpreters on Windows (`E:\pyjvm\.venv313`, `.venv314`, `.venv315`); the probe scripts and their raw
output are in `E:\pyjvm-work\q1\` and are named in each ticket. Linux CPython was not measured by the planner: the conformance
harness compares each lane with its own CPython on each OS, so a Linux difference shows up as a case failure in the ticket.

## Tickets

| id | title | tier | depends on | may run in parallel with |
|---|---|---|---|---|
| T1 | ctypes: one real `CArgObject` (P3) | opus | none | T2, T3, T5a |
| T2 | `float()` of a huge int, int true division | sonnet | none | T1, T5a |
| T3 | `array.array` views: format, itemsize, writable | sonnet | T2 merged first (both touch `PyRuntime.java`) | T1, T5a |
| T4 | `array.array`: BufferError on resize while exported | opus | T3 | T1 |
| T5a | `threading_imports` race: diagnosis | opus | none | T1, T2 (it only adds one trace switch) |
| T5b | `threading_imports` race: fix | opus | T5a | none (files unknown until T5a reports) |
| T6 | docs, queue marks, full gates, group PR | sonnet | all | none |

Order for one slot: T1, T2, T3, T4, T5a, T5b, T6. "Parallel" needs a second slot (B: `E:\pyjvm-work\wt-n5-B`, `~/pyjvm-n5-B`); the
run lock still serialises every JVM run, so the gain is only in editing time. Push after each ticket; one PR to main after T6.

## Rules for every brief (copy into each)

- Work in the slot: Windows worktree `E:\pyjvm-work\wt-n5-A`, WSL clone `~/pyjvm-n5-A` (refresh with
  `bash /mnt/e/pyjvm-work/n6/refresh_one.sh A win/followups` after each push from the Windows side). Branch `followups`.
- Run lock: every JVM run (build, case, pytest, gate) holds `E:\pyjvm-work\run.lock`. In PowerShell set
  `$env:PYJVM_WORK='E:\pyjvm-work'` and `$env:PYJVM_MAIN='E:\pyjvm'` first, then dot-source `E:\pyjvm\work\n0\RunLock.ps1`, and
  wrap the run in `Enter-RunLock` / `Exit-RunLock` inside `try`/`finally`. Do this inside every script you write, too.
- Gates: `work/c1/wmin.ps1` (W-min), `work/c1/kmin.sh` (K-min, in WSL), `work/n0/run_cases_n0.ps1` (cases; lanes `315,314,313`).
  Read each script's header before the first run.
- methodsize: no method over 8000 bytes (`PyRuntime.getattrRaw` is at 7233; do not add to it).
- Windows never loads a `Posix*` class and Linux never a `Windows*` class (`tests/test_import_runtime.py` checks it).
- Every changed or added line in `runtime/pyjvm315/runtime/ctypes/*.py` carries a `# pyJVM:` marker, and `PATCHES.md` gets a row.
- No placeholders, no TODO stubs. Never commit jars, classes or native libraries.
- Timeouts: every long run has one (pytest `--timeout`, `timeout` in WSL, `WaitForExit` plus tree kill in PowerShell). A run past
  3x its normal time is hung: stop it and find the stuck test. Never run two full suites on one checkout.
- SAFETY: send signals only to your own children. Never run `test_preexec_fork_failure`.
- Python through `uv` or the lane venvs, never a bare `python3`/`pip`. Create files with the Write/Edit tools, not through Bash.
- Append a dated note to `HANDOFF.md` when the ticket is done (what changed, gates, what is open).
- A ticket ends with: commit, push, one Opus review of the diff against this plan's checklist, a fix round if needed.

---

## T1. ctypes: one real `CArgObject` (P3)

**Tier: opus.** It changes what every argument-conversion path of the package passes around, including the objects that keep
C memory alive during a call; a mistake is a silent use-after-free or a wrong pointer, not a failed test.

### Reference behaviour (measured, `probe_carg.py`, `carg_exprs.txt`, `carg_exprs2.txt`, outputs `carg*_31x.out`)

Identical on 3.13, 3.14 and 3.15 unless a lane is named.

- `A = type(byref(c_int()))`: `__name__` and `__qualname__` `CArgObject`, `__module__` `_ctypes`, mro `(A, object)`, `type(A) is type`.
  It is not a name of `_ctypes` or `ctypes`. `A()` raises `TypeError: cannot create '_ctypes.CArgObject' instances`. Subclassing
  raises `TypeError: type '_ctypes.CArgObject' is not an acceptable base type`.
- Instances: one read-only attribute `_obj` (set or delete: `AttributeError: readonly attribute`); no `__dict__`; any other
  attribute set raises AttributeError; hashable; `==` is identity; truthy; not weak-referenceable; `pickle.dumps`, `copy.copy`
  and `copy.deepcopy` raise `TypeError: cannot pickle '_ctypes.CArgObject' object`; not a `_CData`; no buffer; no `contents`,
  `value`, indexing or `len` (the errors name `'_ctypes.CArgObject'`).
- One class for everything: `byref` of a simple, structure, array, pointer, function or `c_char_p` instance, and every
  `from_param` result that is not the argument itself, all have `type(r) is A`.
- `byref(x, off)`: `_obj is x`; repr `<cparam 'P' (ADDR)>` with `ADDR = addressof(x) + off` printed `0x%016X` on Windows and
  `0x%x` on Linux; the offset goes through `__index__` (`True` is 1; a float is `TypeError: 'float' object cannot be interpreted
  as an integer`); keywords are refused. `byref` keeps `x` alive.
- Functions given a CArgObject: `sizeof` -> `TypeError: this type has no size`; `alignment` -> `TypeError: no alignment info`;
  `addressof` -> 3.13 `invalid type`, 3.14+ `addressof() argument must be _ctypes._CData, not _ctypes.CArgObject`; `byref` ->
  3.13 `byref() argument must be a ctypes instance, not '_ctypes.CArgObject'`, 3.14+ `byref() argument 1 must be _ctypes._CData,
  not _ctypes.CArgObject`; `pointer` -> 3.13 `_type_ must have storage info`, 3.14+ `<class '_ctypes.CArgObject'> must have
  storage info`; `resize` -> 3.13 `expected ctypes instance`, 3.14+ `resize() argument 1 must be _ctypes._CData, not
  _ctypes.CArgObject`; `memoryview` -> `TypeError: memoryview: a bytes-like object is required, not '_ctypes.CArgObject'`.
- Storing one: pointer array item and pointer field -> `TypeError: expected LP_c_long instance, got _ctypes.CArgObject`;
  `c_void_p` field and `c_void_p(carg)` -> `TypeError: cannot be converted to pointer`; int field and `c_int(carg)` ->
  `TypeError: '_ctypes.CArgObject' object cannot be interpreted as an integer`; `LP(carg)` -> `expected c_long instead of
  _ctypes.CArgObject`; `ptr.contents = carg` -> `expected LP_c_long instead of _ctypes.CArgObject`.
- `from_param` of a simple numeric type (`bBhHiIlLqQfdg?cu`): an instance of the type (or a subclass) is returned itself;
  otherwise a CArgObject with tag = the type's `_type_` code and `_obj is None`; a failed conversion tries `_as_parameter_`
  and then re-raises the conversion error. `MyInt.from_param(c_int(3))` raises (`'c_long' object cannot be interpreted as an
  integer` on Windows). `py_object.from_param(v)`: tag `O`, `_obj is v`. Reprs: integers `<cparam 'l' (3)>`, `f`/`d`
  `<cparam 'd' (1.5)>`, `c` `<cparam 'c' ('a')>`, every other tag `<cparam '?' at 0x...>`.
- `c_char_p.from_param(v)` (and `c_wchar_p` with str / code `u`): `None` -> `None`; bytes -> CArgObject tag `z`, `_obj is v`;
  `isinstance(v, cls)` -> `v`; an Array or pointer instance whose item type has code `c` (subclasses included; `c_byte` and
  `c_ubyte` are refused) -> `v`; a CArgObject whose `_obj` is an instance of a simple type with code `c` -> `v` itself (a
  `byref` of a `c_char` array is refused); `_as_parameter_` -> recursion; anything else, including a `c_wchar_p` or `c_void_p`
  instance and a `c_char_p` instance given to a subclass, -> `TypeError: '<type>' object cannot be interpreted as
  ctypes.c_char_p`. For str the tag is `Z` and `_obj` is a capsule (CPython internals).
- `c_void_p.from_param(v)`: `None` -> `None`; int -> tag `P`, `_obj None`, value modulo the pointer width (`-1` is all ones,
  `True` is 1); bytes -> tag `z`, `_obj is v`; str -> tag `Z`; `isinstance(v, cls)` -> `v`; any Array or pointer instance ->
  `v` itself; a CArgObject with tag `P` -> `v` itself (any other tag is refused); a function pointer -> tag `P`, `_obj is v`,
  value = the function's address; a `c_char_p` or `c_wchar_p` instance -> tag `Z`, `_obj is v`, value = the pointer it holds;
  `_as_parameter_` -> recursion; else `TypeError: '<type>' object cannot be interpreted as ctypes.c_void_p`.
- `POINTER(T).from_param(v)`: `None` -> `None`; an instance of `T` -> `byref(v)` (a CArgObject, `_obj is v`); a pointer or array
  of a matching item type -> `v`; a CArgObject whose `_obj` is an instance of `T` -> `v` itself, else `TypeError: expected
  LP_c_long instance instead of pointer to c_short` (the name is `type(_obj).__name__`, `NoneType` for a numeric cparam).
  Array types use the same generic rule (`(c_int * 3).from_param(byref(c_int(1)))` returns the CArgObject).
  `Structure.from_param(carg)` and `CFUNCTYPE(...).from_param(carg)` **crash CPython** (access violation, all three lanes).
- Calls: an undeclared argument may be a CArgObject (`lib.abs(c_int.from_param(-3))` is 3; `strlen(c_char_p.from_param(b'abcd'))`
  is 4; `strlen(byref(buf))` is 3). With `argtypes` the argument goes through that type's `from_param` and the rules above
  (`[c_int]` refuses every CArgObject; `[c_char_p]` accepts `byref(c_char)`; `[c_void_p]` accepts `byref(anything)`). A Python
  callback called through its prototype with `byref(c_int(41))` for a `POINTER(c_int)` parameter receives a real pointer
  (`p[0] == 41`); a `py_object` parameter receives the CArgObject itself. `cast(byref(x), LP)[0]`, `string_at(byref(buf), 3)`
  and `memmove(byref(a), byref(b), n)` work.

### pyJVM today (read from the sources)

`byref` returns an instance of a per-type cached subclass of `POINTER(type(x))` named `CArgObject`, marked `_is_byref`
(`basics.py` `_byref_class`, `byref`). `from_param` returns an instance of the type marked `_cparam` (`primitive.py`
`_mark_cparam`, `_cparam_class`, `_cparam_new`). So `type(byref(c_int()))` differs per type and from `type(c_int.from_param(0))`,
there is no `_obj` except the pointer property, and `c_char_p.from_param(byref(c_char))` is refused. PyPy's own
`class CArgObject` in `basics.py` is only reached from `array.py` `_get_buffer_for_param`, which nothing calls.

### Design (all decided)

1. **One class**, in `basics.py`, replacing PyPy's `CArgObject` body:
   - `__module__ = '_ctypes'`, `__slots__ = ('_carg_tag', '_carg_carrier', '_carg_obj')`, no base but `object`.
   - `__new__` raises `TypeError("cannot create '_ctypes.CArgObject' instances")`; the package creates instances with
     `object.__new__(CArgObject)` in one helper `_new_carg(tag, carrier, obj)` (same file). `__init_subclass__` raises
     `TypeError("type '_ctypes.CArgObject' is not an acceptable base type")`.
   - `_obj` is a small data descriptor class (`_CArgMember`) over `_carg_obj` whose `__set__` and `__delete__` raise
     `AttributeError("readonly attribute")`.
   - `__repr__` is `primitive._cparam_repr` moved to `basics.py` as `_carg_repr(carg)`: values are read from the carrier, the
     `at 0x...` form uses `id(carg)`; `_pointer_text` and `_CPARAM_LITERAL` move with it.
   - `__reduce_ex__` and `__reduce__` raise `TypeError("cannot pickle '_ctypes.CArgObject' object")`.
   - No `__eq__`, `__hash__`, `__bool__`, `__del__` (object's defaults give the measured behaviour).
   - Accepted differences, recorded in `PATCHES.md`: the three slot names show in `dir()`; `type(CArgObject.__dict__['_obj'])`
     is not `member_descriptor`; the class object itself is mutable (`type(A) is type` is kept instead of an immutable
     metaclass); `_obj` of a `Z` cparam made from a str is the owned UTF-32/UTF-16 copy (a `_rawffi` array), not a capsule.
2. **The carrier** is the object today's code already builds, unmarked: a real `_CData` instance that owns or points at the
   memory and supplies the ffi type. It is private; no public path returns it.
   - `byref(x, off)`: carrier = `_POINTER(type(x))(x)` with `off` added to its cell (a plain pointer instance, so it keeps `x`
     in `_objects` as today); tag `P`; obj `x`. `_byref_classes` and `_byref_class` are deleted.
   - numeric `from_param`: carrier = `self(value)` as today; tag = `self._type_`; obj `None` (`O`: obj = the value).
   - `z` from bytes / `Z` from str: carrier as today (`cls(value)`, with `_src_bytes` naming the bytes object so the call
     passes the bytes themselves); obj = the bytes object, or for str the carrier's owned copy.
   - `c_void_p`: int -> carrier `cls(value)`, tag `P`, obj `None`; bytes and str -> the existing owned-copy carriers, tags
     `z`/`Z`, obj as above; function pointer -> carrier `cls.from_address(value._buffer.buffer)` (today's view), tag `P`,
     obj = the function; `c_char_p`/`c_wchar_p` instance -> carrier `cls()` with `_buffer[0] = value._buffer[0]`, tag `Z`,
     obj = the instance; pointer and Array instances are returned themselves (today's `_keep_param` view for pointers is
     removed).
   - `_mark_cparam`, `_cparam_class`, `_cparam_classes`, `_cparam_new` and the `_cparam` branch of `_SimpleCData.__repr__`
     are deleted.
3. **Rules that become CPython's** (same ticket, same functions): `generic_xxx_p_from_param` returns `value` only for
   `isinstance(value, cls)`; `from_param_char_p` accepts an Array/pointer only when `type(value)._type_._type_` is the str
   `'c'` (for `z`) or `'u'` (for `Z`), and a CArgObject only when `type(carg._obj)._type_` is that str; `from_param_void_p`
   follows the list above; `CType_Type.from_param` (the generic tail used by pointers, arrays, structures, functions): for
   `type(value) is CArgObject`, return it when `self._type_` is a ctypes type and `isinstance(value._obj, self._type_)`, else
   raise `TypeError("expected %s instance instead of pointer to %s" % (self.__name__, type(value._obj).__name__))`. For a
   structure, union or function type (no item type) pyJVM raises that TypeError where CPython crashes.
   `PointerType.from_param(None)` keeps returning `self(None)` (not changed here: the callback path relies on it).
4. **Call paths** unwrap in exactly three places, all by `type(x) is CArgObject`:
   - `function.py` `CFuncPtr._conv_param`: after `from_param` and the `_as_parameter_` loop, `keep = arg; arg =
     arg._carg_carrier` and continue with the existing `_CData` branch (including `_src_bytes_`); the first element of the
     returned triple is `keep` (the CArgObject), so the caller's `keepalives` list holds the CArgObject, its carrier and `_obj`.
   - `function.py` `_convert_args_for_callback`: `keepalives.append(param)` first, then replace `param` by its carrier before
     the `_type_ == 'P'` / primitive / structure branches. A parameter declared `py_object` is passed as given (no unwrap).
   - `pointer.py` `_cast_addr`: a CArgObject source sets `result._buffer[0] = ptr` (the address the `c_void_p` conversion
     produced) and `result.__dict__['_keep_param'] = obj`; `_objects` stays `None` as in CPython, the hidden reference keeps
     pyJVM from freeing the block under the result.
5. **Every `_is_byref` test is removed**, because a CArgObject is no `_CData`: `basics.py` (`sizeof`, `alignment`,
   `addressof`, `_INTERNAL_ATTRS`, `CType_Type.from_param`), `array.py` `_item_cobj` (keep one explicit branch: a CArgObject
   stored into a non-simple item type raises `expected %s instance, got _ctypes.CArgObject`), `_cfield.py` `_cdata_check`,
   `function.py` (COM `this` check), `primitive.py` (`from_param_char_p`, `from_param_void_p`). After the ticket
   `grep -n "_is_byref\|_cparam\b\|_byref_class" runtime/pyjvm315/runtime/ctypes/*.py` prints nothing.
   `array.py` `Array._get_buffer_for_param` (the only user of PyPy's wrapper, dead) is deleted and its import adjusted.
   The texts of `sizeof`/`alignment`/`addressof`/`byref`/`resize` for a CArgObject come from the existing `text_*` helpers;
   where a helper prints another name, fix the helper, not the call site.
6. Not changed: `_pyjvm_rawffi` and every Java file; `Lib/ctypes`; `_as_parameter_` depth limit; struct-by-value passing.

### Files and symbols

- `runtime/pyjvm315/runtime/ctypes/basics.py`: `CArgObject`, `_CArgMember`, `_new_carg`, `_carg_repr`, `_pointer_text`,
  `byref`, `sizeof`, `alignment`, `addressof`, `CType_Type.from_param`, `_INTERNAL_ATTRS`; delete `_byref_classes`, `_byref_class`.
- `primitive.py`: `PyCSimpleType.from_param`, `generic_xxx_p_from_param`, `from_param_char_p`, `from_param_void_p`,
  `_SimpleCData.__repr__`; delete the cparam helpers named above.
- `pointer.py`: `PointerType.from_param` (the `byref` result now is a CArgObject; no other edit), `_cast_addr`.
- `array.py`: `_item_cobj`, delete `_get_buffer_for_param`. `_cfield.py`: `_cdata_check`.
- `function.py`: `_conv_param`, `_convert_args_for_callback`, the COM `this` check.
- `PATCHES.md`: replace the `byref(x)` paragraph of "Differences from CPython that stay" and add rows per file.
- New `tests/conformance/ctypes_cargobject.py`: built from `probe_carg.py` and the two expression files, minus every row
  that prints an address or `id`, minus the rows that crash CPython; OS-specific rows print under `os.name` guards as the
  other ctypes cases do. It must include: the class facts, `_obj` for every family, every "returns the argument itself" row,
  every refusal text above, the call rows, the callback rows, `cast`/`string_at`/`memmove`, and a keep-alive row (`byref` of a
  temporary, `gc.collect()`, then read through a call).
- `tests/test_ctypes_pyjvm.py`: two pyJVM-only rows: `Structure.from_param(byref(x))` and `CFUNCTYPE(c_int).from_param(byref(x))`
  raise `TypeError` (CPython crashes).
- `tests/test_ctypes_cpython.py` `PINNED`: add `"test_numbers": {"win": (17, 2), "linux": (17, 2)}`; add `test_parameters`
  and `test_prototypes` with the counts of three clean runs **if** the file passes completely (expected `(13, 2)` and
  `(13, 0)`); if one still fails, do not pin it and add the failing test with its cause to `work/n6/ctypes/cpython_tests.md`.
- `work/n6/ctypes/cpython_tests.md`: P3 row and the per-file table; `JVM_BACKEND.md` ctypes section: the "Other documented
  rows" sentence about `byref` and the `test_numbers` sentence.

### Acceptance

- `ctypes_cargobject` and the 14 existing `ctypes_*` cases plus `const_identity`: PASS on 315, 314, 313, Windows and Linux.
- `tests/test_ctypes_cpython.py` on both OSes (3.15 lane child): `test_numbers` pinned and passing three times in a row; no
  pinned file lost; no `hs_err` file.
- pytest: `test_ctypes_pyjvm.py`, `test_ctypes_raw.py`, `test_ctypes_layout.py`, `test_ctypes_bundle.py`,
  `test_ctypes_threads.py` (default loops) on both OSes, each with `--timeout`.
- W-min and K-min pass; methodsize unchanged (no Java edit).

### Review checklist (silent failures)

- A converted argument whose carrier (or the bytes copy it owns) is no longer referenced while the C call runs: check that
  `keepalives` holds the CArgObject in `_convert_args` and `_convert_args_for_callback`, and that `_com_param` in
  `__init__.py` still gets a live `keep`.
- `byref(x, off)` passing `addressof(x)` without the offset, or the offset applied twice.
- `c_void_p.from_param(c_char_p(b'x'))` passing the address of the `c_char_p` cell instead of the pointer it holds.
- The `z` path losing `_src_bytes_` (a pointer returned by the callee into the argument would dangle).
- A `py_object` callback parameter unwrapped to the carrier (CPython passes the CArgObject).
- A leftover `isinstance(x, _Pointer)` assumption for `byref` results in `Lib/ctypes`-facing helpers (`_cast_addr`,
  `_string_at_addr`, `CopyComPointer`).
- 3.13 texts: the lane-specific strings above are produced on the 3.13 lane, not only on 3.15.
- Per-call cost: `byref` must not create a class per call (the cache of per-type subclasses is gone; `_POINTER(type(x))`
  on 3.14+ still builds a throwaway type when `__pointer_type__` is unset, as before; do not make it worse).
- Markers and `PATCHES.md` rows present for every touched line; the pristine diff stays readable.

---

## T2. `float()` of a huge int, and int true division

**Tier: sonnet.** One conversion helper and one exactly specified division algorithm; the risk is breadth, and the case covers it.

### Reference behaviour (measured, `probe_float.py`, outputs `float_31x.out`; identical on the three lanes except where noted)

- Conversion: `float(n)`, `n.__float__()`, `int.__float__(n)`, `float(IntSubclass(n))`, `float(obj_with___index__)`,
  `float.__new__(float, n)` raise `OverflowError: int too large to convert to float` when `|n| >= 2**1024 - 2**970` rounds
  to infinity. The limit is round-half-even: with `M = int(sys.float_info.max)` (`2**1024 - 2**971`), `float(M + 2**970 - 1)`
  is `1.7976931348623157e+308` and `float(M + 2**970)` raises (same for the negatives).
- Mixed arithmetic converts the int first and raises the same error whatever the float is: `B + 1.0`, `1.0 - B`, `B * 0.0`,
  `B / 1.0`, `1.0 / B`, `B // 1.0`, `1.0 % B`, `divmod(B, 1.0)`, `B ** 0.5`, `2.0 ** B`, `1.0 ** B`, `B + float('inf')`,
  `float.__add__(1.0, B)`, `sum([1.0, B])`, `1.0 += B`, complex with an int (`B + 1j`, `complex(B)`, `complex(1, B)`, `1j ** B`).
  `B ** -1`, `2 ** -B`, `pow(B, -1)` raise it too (int to a negative power is float arithmetic); `2 ** -1075` is `0.0`.
- Comparisons never convert: `B == inf` False, `B < inf` True, `B > 1e308` True, `B < nan` False, `max(B, 1.0) is B`,
  `sorted([B, 1.0, -B])[1] == 1.0`, `M == 1.7976931348623157e308` True and `M + 2**969 == 1.79...e308` False.
- int / int is exact and correctly rounded, with no intermediate float: `B / 2**1990 == 1024.0`, `B / B == 1.0`,
  `3 / B == 0.0`, `-3 / B == -0.0`, `1 / 2**1074 == 5e-324`, `1 / 2**1075 == 0.0`, `3 / 2**1075 == 1e-323`,
  `(2**62 + 1) / 3 == 1.5372286728091292e+18`, `(2**64 + 3) / 7 == 2.6352491533870787e+18`,
  `(2**54 + 2) / 4 == 4503599627370496.0`, `(2**54 + 6) / 4 == 4503599627370498.0`, `(10**400 + 1) / 10**399 == 10.0`,
  `123456789012345678901234567890 / 987654321 == 1.249999988734375e+20`, `(M + 2**970 - 1) / 1 == 1.79...e+308`. A quotient
  that rounds to infinity raises `OverflowError: integer division result too large for a float` (`B / 1`, `B / 3`,
  `B / True`, `(M + 2**970) / 1`, `B.__truediv__(1)`, `x /= 1`). `B / 0` is `ZeroDivisionError: division by zero`.
  `B.__rtruediv__(1) == 0.0`; `B.__truediv__(1.0)` is `NotImplemented`.
- `math`: every function that takes a float raises the conversion error for `B` (`sqrt`, `sin`, `exp`, `fabs`, `isfinite`,
  `isinf`, `isnan`, `copysign` either position, `fsum`, `hypot`, `dist`, `pow` either position, `fmod`, `atan2`, `frexp`,
  `modf`, `ldexp(B, 1)`, `degrees`, `isclose`, `prod` and `sumprod` with a float, `nextafter`, `ulp`, `cbrt`, `exp2`, `fma`,
  `log1p`); `math.log`, `log2`, `log10` accept it (`log2(B) == 2000.0`); `isqrt`, `floor`, `ceil`, `trunc` stay exact;
  `math.ldexp(1.0, B)` is `OverflowError: math range error`, `ldexp(1.0, -B) == 0.0`, `ldexp(0.0, B) == 0.0`. `cmath`
  functions raise the conversion error.
- Formatting: `'%f' % B`, `'%e'`, `'%g'`, `format(B, 'f'|'e'|'g'|'%')`, f-strings and `str.format` raise the conversion
  error; `format(M, '.3e') == '1.798e+308'`. `b'%f' % B` is lane-dependent (3.13 and 3.14: `TypeError: float argument
  required, not int`; 3.15: the OverflowError).
- `array('d', [B])`, `array('f', [B])`, `.append(B)` raise the conversion error. `struct.pack('d'|'f'|'e', B)` raises
  `struct.error: required argument is not a float`; `struct.pack('f', 10**39)` raises `struct.error: int too large to convert`.
- `round(B)`, `round(B, 2)`, `round(B, -3)` stay ints; `round(1.5, B) == 1.5`; `round(1.5, -B) == 0.0`.

### pyJVM today

`PyRuntime.number(Object)` returns `BigInteger.doubleValue()`, which is infinity for a huge int; `float_`, `add`, `sub`, `mul`,
`truediv`, `floordiv`, `mod`, `pow`, `complexLiteral` and `BuiltinsExtra.divmod` all go through it. `truediv` converts both
ints to double first, so `B / 2**1990` is `inf / inf` and big quotients are not correctly rounded. `MathModule.num`,
`ArrayData.toDouble`, `FormatSpec`, the `%` formatter (`PyRuntime` near line 1294), `StructModule`, `CtypesCodes` and sqlite3
already raise on their own.

### Design (all decided)

1. New file `runtime/pyjvm315/runtime/IntFloat.java` (final class, package-private, static methods only):
   - `static double toDouble(BigInteger n)`: `n.doubleValue()` (Java rounds half-even); infinite -> `PyException("OverflowError",
     "int too large to convert to float")`.
   - `static double trueDivide(BigInteger a, BigInteger b)`, exact:
     1. `b == 0` -> `throw new ArithmeticException("division by zero")` (the mapping `truediv` uses today).
     2. `a == 0` -> `b < 0 ? -0.0 : 0.0`. Take the sign, continue with absolute values.
     3. Both `bitLength() <= 53` -> `a.doubleValue() / b.doubleValue()` with the sign (both exact, IEEE division rounds once).
     4. `d = a.bitLength() - b.bitLength()`. `d > 1024` -> overflow error (below). `d < -1076` -> signed zero.
     5. `k = max(d - 55, -1076)`. `k >= 0`: `(q, r) = a.divideAndRemainder(b.shiftLeft(k))`; else `(q, r) =
        a.shiftLeft(-k).divideAndRemainder(b)`. `sticky = r.signum() != 0`.
     6. `q == 0` -> signed zero. `e = q.bitLength() - 1 + k`; `ulpExp = max(e - 52, -1074)`; `drop = ulpExp - k` (always >= 2).
        `m = q.shiftRight(drop).longValueExact()`; `rem = q` masked to its low `drop` bits; `half = 1 << (drop - 1)`.
        Round up when `rem > half`, or `rem == half` and (`sticky` or `m` odd).
     7. `result = Math.scalb((double) m, ulpExp)` (exact: `m <= 2**53` and the value is on the double grid). Infinite ->
        `PyException("OverflowError", "integer division result too large for a float")`. Apply the sign.
2. `PyRuntime.number`: the `BigInteger` branch returns `IntFloat.toDouble(n)`. This is the single fix for `float_`, the mixed
   arithmetic helpers, `pow` with a negative exponent, complex construction and `divmod`. The two now-dead
   `value instanceof BigInteger && !Double.isFinite(...)` checks (`complexReal`, the `%` formatter helper) are removed.
3. `PyRuntime.truediv`: after the `PyInstance` and complex branches and before `double y = number(b)`: when both operands
   are int-like, return the fast path `(double) x / (double) y` if both are `Long` in `[-2**53, 2**53]` (range test, not
   `Math.abs`, and after the zero check), else `IntFloat.trueDivide(bigInt(a), bigInt(b))`. `int.__truediv__`,
   `__rtruediv__` and the in-place form must reach the same code (check `IntMethods`, `NativeSubclassMethods`, `itruediv`).
4. `round(float, ndigits)` (`PyRuntime` near line 1124, `places.intValue()`): `ndigits` above 400 returns the float
   unchanged; below -400 returns zero with the float's sign.
5. `StructModule` (line 230 region): a huge int for `d`, `f`, `e` raises `struct.error("required argument is not a float")`;
   the `f` range error for an int keeps the measured text.
6. Any other row of the case that differs is fixed at its conversion site by calling `IntFloat.toDouble`; no new wrapper
   layers. Known candidates to check first: `TimeModule.java:20`, `MathModule.java:228`, `NativeModules.java:50`.
7. Out of scope (do not fix here; a row may stay in the case only if it already matches on all lanes): the precision of
   `math.log(B)`/`log(B, 2)` (CPython itself differs between 3.14 and 3.15), float-only overflow (`1e200 ** 2`,
   `2.0 ** 5000`, `math.exp(1000)`, `math.pow(2.0, 5000)`), `time.sleep(-B)`.
8. `ctypes/primitive.py` `_int_to_float` (ticket 21's workaround) stays; a comment-only edit is not wanted.

### Files and symbols

`IntFloat.java` (new); `PyRuntime.java`: `number`, `truediv`, `complexReal`, the `%`-format float helper, `round`;
`StructModule.java`; `IntMethods.java` / `NativeSubclassMethods.java` only if `__truediv__` does not reach `truediv`;
new `tests/conformance/float_int_overflow.py` (the rows of `probe_float.py` minus item 7, each printed as value or
`TypeName: message`); `JVM_BACKEND.md`: drop the `float(2**2000)` gap line of the ctypes runtime-gaps list.

### Acceptance

- `float_int_overflow` PASS on 315, 314, 313, both OSes. Existing cases `format_floats`, `percent_floats`, `round_floats`,
  `subclass_float`, `array_conversions`, `array_methods`, `ctypes_simple_types`, `ctypes_runtime_gaps` still PASS (if
  `ctypes_runtime_gaps` prints the old `inf`, update the case in this ticket and say so).
- W-min and K-min pass; methodsize: 0 over 8000 (`truediv` grows by a few lines; report the new sizes of `number` and `truediv`).

### Review checklist

- `number()` is also called for values that are not user ints (durations, sizes): list every caller and confirm an
  OverflowError is what CPython gives there.
- The `Long` fast path: `Long.MIN_VALUE`, `-0.0` for `0 / -5`, `True / 2`.
- Subnormal results: `1 / 2**1074`, `3 / 2**1075`, `1 / 2**1075` (tie to even gives 0.0), and a tie with a non-zero
  remainder (`(2**1075 + 1)` as divisor cases) are in the case.
- The overflow text for int / int is the division text, not the conversion text, and the reverse for int / float.
- Comparison helpers (`cmp`, `eq`, `integerFloatEqual`) are untouched and still never convert.
- No performance cliff: small-int division allocates no `BigInteger`.

---

## T3. `array.array` views: format, itemsize, writable

**Tier: sonnet.** Local to the memoryview and array classes; the case pins the surface.

### Reference behaviour (measured, `probe_array.py` sections 1, 2, 5, 6; `array_31x.out`)

- `m = memoryview(array(tc, ...))`: `m.format == tc` (`'Zf'`/`'Zd'` for the complex codes of 3.15), `m.itemsize ==
  a.itemsize`, `ndim 1`, `shape (len(a),)`, `strides (itemsize,)`, `nbytes == len(a) * itemsize`, `len(m) == len(a)`,
  `readonly False`, contiguous, `m.obj is a` (also for a subclass instance).
- Numeric codes (`bBhHiIlLqQfd`, plus `e`, `Zf`, `Zd` on 3.15): `tolist()`, indexing, iteration, `in`, `reversed`,
  `m == a`, `m == memoryview(same)`, `m == array('i', same values)` (values compared, not formats) are the array's values;
  `m == a.tobytes()` is True only for `b`/`B`; `hash(m)` raises `ValueError: cannot hash writable memoryview object`.
  Slices keep format and itemsize; `m[::2]` is not contiguous; `m.cast('B')` has `len == nbytes` and is writable;
  `m.cast('B').cast(tc)` round-trips; `m.cast('H')` from `h` raises `TypeError: memoryview: cannot cast between two
  non-byte formats`; `toreadonly()` keeps the format.
- `u` and `w`: the same layout facts, but item access, `tolist`, iteration, `in`, `reversed` and item assignment raise
  `NotImplementedError: memoryview: format u not supported` (`w` likewise); comparisons are False; `tobytes`, `bytes`,
  `hex`, slicing and `cast('B')` work; casting back raises ValueError (text differs between 3.13/3.14 and 3.15).
- Writes: `m[0] = 7` changes the array; `m[0] = 2**40` -> `ValueError: memoryview: invalid value for format 'i'`;
  `m[0] = 1.5` and `'x'` -> `TypeError: memoryview: invalid type for format 'i'`; `m[5] = 1` -> `IndexError: index out of
  bounds on dimension 1`; `m[0:2] = array('i', [8, 9])` works; bytes, another format, another length -> `ValueError:
  memoryview assignment: lvalue and rvalue have different structures`; a list -> `TypeError: a bytes-like object is
  required, not 'list'`; `del m[0]` -> `TypeError: cannot delete memory`; writes through `m.cast('B')` reach the array; a
  later `a[0] = 5` is seen by the view. `BytesIO.readinto(view)`, `readinto(array)`, `struct.pack_into` on both work.

### pyJVM today

`PyRuntime.java:2214` makes `new PyMemoryView(arr)`: format `B`, itemsize 1, read-only because `ArrayData` is a
`PyByteSequence` but not a `PyWritableBytes` (so the view is also hashable).

### Design (all decided)

1. `ArrayData implements PyWritableBytes`: `setUnsigned(int index, int value)` stores one byte through the existing `put`
   (bounds: `index < n * isz`, else `IndexOutOfBoundsException`). Before merging, list every `instanceof PyWritableBytes`
   site (3 today) and every caller that receives an `ArrayData` as a `PyByteSequence`, and confirm CPython accepts an array
   there as a writable buffer; anything else gets an explicit `ArrayData` exclusion in this ticket.
2. `PyMemoryView`: new factory `static PyMemoryView ofArray(ArrayData arr, Object exporter)` used by `PyRuntime.memoryview`
   (line 2214) and by `ArrayMethods.buffer` (`__buffer__`). It sets `itemsize = arr.isz` and: for a code the view's typed
   item access already supports as a single native character, `fmt = arr.tc`; for the others (`u`, `w`, and `e`, `Zf`, `Zd`
   when the typed path does not know them) the `format` string = `arr.code()` with the measured "format X not supported"
   behaviour for `u`/`w` and working item access for `e`/`Zf`/`Zd` on 3.15 (add those three unpackers and packers next to
   the existing ones; `StructModule.halfValue`/`halfBits` exist). The exporter object is the array instance, so `m.obj is a`.
3. Derived views (`m[1:]`, `m[::2]`, `cast`, `memoryview(m)`, `toreadonly`) inherit through the existing `layoutFrom` /
   `derivedFrom` calls; audit all eight `new PyMemoryView(` sites named below and fix any that drops format or itemsize.
4. `len(m)`, `nbytes`, `shape`, `strides`, `tolist`, comparison and slicing use items, not bytes; if the typed-view code
   already does this for `memoryview(bytearray).cast('i')`, the array view must take exactly that path (no second
   implementation).
5. Not changed: export tracking (T4); memoryview gaps listed in `JVM_BACKEND.md` that do not involve arrays.

### Files and symbols

`ArrayData.java` (`implements PyWritableBytes`, `setUnsigned`); `PyMemoryView.java` (`ofArray`, the unpack/pack switch);
`PyMemoryViewMethods.java` and `PyRuntime.java` (`memoryview` at 2212-2214, the attribute switch at 4968-4977, the slice path
at 2529-2531) only where the audit finds a dropped layout; `ArrayMethods.java` (`buffer`); `BufferProtocol.java:192`,
`CtypesRawModule.java:248` (audit only). New `tests/conformance/array_memoryview.py` from `probe_array.py` sections 1, 2,
5, 6 (no `repr(m)` row). `JVM_BACKEND.md`: remove "array.array views count as read-only" and "a view of an `array.array`
can be hashed" from the memoryview gaps.

### Acceptance

- `array_memoryview` PASS on 315, 314, 313, both OSes (`l`/`L` itemsize is 4 on Windows and 8 on Linux; the case prints
  relations, not sizes).
- Still PASS: `array_buffers`, `array_conversions`, `array_methods`, `array_315_codes`, `memoryview_core`,
  `memoryview_noncontiguous`, `ctypes_array_address`, `ctypes_buffers`, `bytearray_*`. pytest `test_ctypes_cpython.py`
  unchanged on both OSes (ctypes `from_buffer(array)` must still be refused with the 1.7 text: the refusal must not key on
  "read-only").
- W-min and K-min pass; methodsize 0 over 8000.

### Review checklist

- A native-backed array (after `buffer_info()`): writes through the view go to the native block, not to a stale `byte[]`.
- `from_buffer(array)` in ctypes and `IoUtil` readinto paths did not change meaning because an array is now "writable".
- A view of an empty array, and of an array that is resized afterwards (T4 is not in yet): no Java exception leaks; an
  out-of-range read gives a Python error.
- `bytes(m)`, `m.tobytes()`, `m.hex()` on a non-`B` view return all bytes, not `len(m)` bytes.
- 3.13/3.14 have no `e`, `Zf`, `Zd` codes: nothing lane-gated was made unconditional.

---

## T4. `array.array`: BufferError on resize while exported

**Tier: opus.** Export liveness without reference counts, shared state touched from several threads, and a wrong decision
either corrupts a live view's contract or breaks valid programs.

### Reference behaviour (measured, `probe_array.py` sections 3, 3b, 3c, 4, 5)

Text: `BufferError: cannot resize an array that is exporting buffers`. The array and the view are unchanged afterwards.

- Raise: `append`, `insert`, `extend` (list, array, itself, iterator) when at least one item would be added, `pop()`,
  `pop(i)`, `remove(present)`, `del a[i]`, every slice deletion **including an empty one** (`del a[0:0]`, `del a[5:9:2]`),
  slice assignment whose length changes or whose replacement is empty, extended-slice assignment with a wrong length,
  `a += non-empty array`, `a *= n` for `n != 1` on a non-empty array, `frombytes(non-empty)`, `fromlist(non-empty)` (before
  any item is converted: `fromlist(['x'])` is BufferError), `fromfile(f, n > 0)`, `fromunicode(non-empty)`, `clear()` on a
  non-empty array.
- Do not raise: same-length slice assignment, item assignment, `extend([])`, `extend(empty array)`, `a += empty`, `a *= 1`,
  `a *= 3` on an empty array, `frombytes(b'')`, `fromlist([])`, `fromfile(f, 0)`, `fromunicode('')`, `clear()` on an empty
  array, `byteswap`, `reverse`, `a * 2`, `a + a`, `tolist`, `buffer_info`, copy, pickle.
- Errors that win over BufferError: a bad item type or range in `append`/`insert` (TypeError/OverflowError first),
  `extend(['x', 1])` (TypeError at the first item), a wrong typecode in `extend`, `pop(99)` and `pop()` on empty (IndexError),
  `remove(absent)` (ValueError), `del a[99]` (IndexError), `a[0:1] = [1, 2]` and `a += [1]` (TypeError), `frombytes` with a
  bad length (ValueError), `fromfile` short read (EOFError).
- The export lasts until every view of it is released: `m.release()`, the end of a `with`, and for derived views
  (`m[1:]`, `m[0:0]`, `m.cast('B')`, `memoryview(m)`, `m.toreadonly()`) until they are released too, even after the parent
  was released. Two `memoryview(a)` are two exports. `a.__buffer__(0)` exports; `a.__release_buffer__(view)` ends it and
  releases the view. `bytes(a)`, `BytesIO().write(a)` leave no export. A subclass behaves the same.
- In CPython a view that is dropped without `release()` ends its export at once (reference counting).

### The pyJVM constraint

pyJVM has no reference counts, and a frame keeps the objects made at its call sites reachable until it returns
(`work/n6/ctypes/stress.md`, "Runtime observation"; measured there: `o = O(); del o; gc.collect()` does not free `o` in the
same frame). So "dropped without release" can only be seen through the garbage collector, and not at all while the
creating frame is still running.

### Design (all decided)

1. **Export record.** `PyMemoryView.Managed` gets a nullable exporter and a `closed` flag; an array export is a `Managed`
   with no PEP 688 exporter. `PyMemoryView.ofArray` (T3) creates one per `memoryview(a)` / `a.__buffer__()` and registers
   it with the array: `ArrayData.exports`, an `ArrayList<WeakReference<Managed>>` guarded by `synchronized (exports)`.
   Derived views join it through the existing `derivedFrom` (the T3 audit guarantees every derivation calls it).
   `release()` of the last unreleased view sets `closed = true` (the existing `views` counter), immediately.
2. **Liveness.** `ArrayData.exporting()`: under the lock drop entries whose referent is null or `closed`; if none remain,
   false. Otherwise call the runtime's collection routine once (the one `gc.collect()` uses in `GcModule`), repeat the
   purge, and return whether an entry remains. A view that is still strongly reachable therefore counts as exported; a
   dropped one stops counting after that one collection, provided no running frame still pins it.
3. **Check sites.** One helper `ArrayData.checkResize(int newItems)`: `if (newItems != n && exporting()) throw new
   PyException("BufferError", "cannot resize an array that is exporting buffers")`, plus `checkResizeAlways()` for the slice
   rule. Call them in `ArrayMethods` (`append`, `extend`, `insert`, `pop`, `remove`, `clear`, `frombytes`, `fromlist`,
   `fromfile`, `fromunicode`) and `ArrayOps` (`setitem` slice forms, `delitem`, `iadd`, `imul`) at the point CPython calls
   `array_resize`, i.e. **after** the argument checks listed under "Errors that win" and **before** any byte of the array
   changes. Slice assignment and deletion: raise when exported and (the replacement is empty or its length differs from the
   slice length); a single-index `del` raises after the index check. `extend(iterator)` checks per appended item, as CPython
   appends item by item (an empty iterator never raises). `fromlist` checks before converting items.
   `ArrayData.setLength`, `ensure`, `reset` and `setContents` themselves stay unchecked (internal callers such as
   `copyOf` and construction must not trip).
4. `ArrayMethods.releaseBuffer` (`__release_buffer__`) releases the given view (which closes its record when it is the last).
5. **Documented difference** (`JVM_BACKEND.md`, memoryview gaps): a view dropped without `release()` keeps the array
   locked until the collector has seen it, and while the frame that created it is still running it stays locked
   (`m = memoryview(a); del m; a.append(1)` in one function raises on pyJVM and not on CPython; so does a temporary such as
   `f.readinto(memoryview(a))` followed by a resize in the same function). `release()`, `with` and returning from the
   creating function work as in CPython. See owner question 1.
6. bytearray is not changed in this ticket (its export check stays the single `iadd` special case).

### First step of the ticket (measure, then build)

Run `E:\pyjvm-work\q1\t4\pin_probe.py` (write it first) on pyJVM 3.15, both OSes: for a `memoryview` of a `bytearray`
(tracking does not exist yet, so use `weakref.ref(view)`): which of these leave the view reachable after `gc.collect()`:
(a) temporary argument `bytes(memoryview(b))` in the same function, (b) `m = ...; del m` in the same function, (c) rebinding
in a loop, (d) made in a helper that returned, (e) module level. Put the table in `HANDOFF.md` and in the documented
difference. The design does not depend on the result; the tests do (they may only assert "not exported" for shapes the
table shows as freed).

### Files and symbols

`PyMemoryView.java` (`Managed`, `release`, `ofArray`); `ArrayData.java` (`exports`, `register`, `exporting`, `checkResize`,
`checkResizeAlways`); `ArrayMethods.java`, `ArrayOps.java` (the call sites); `GcModule.java` only to expose the existing
collect routine to the package if it is private. New `tests/conformance/array_export_resize.py`: `probe_array.py` sections
3, 3b, 3c, 5 and the rows of section 4 that end an export with `release()`, `with` or `__release_buffer__` (no row may
depend on dropping a view). New pytest `tests/test_array_exports.py` (pyJVM-only rows): a view made in a helper that
returned stops locking after `gc.collect()` (poll up to 10 s); 8 threads creating and releasing views of one array while a
ninth appends under `try/except BufferError` for 2 s: no Java exception, final length equals the number of successful appends.

### Acceptance

- `array_export_resize` and `array_memoryview` PASS on 315, 314, 313, both OSes; the array, memoryview, bytearray and
  ctypes cases listed in T3 still PASS.
- `tests/test_array_exports.py` passes on both OSes, 10 runs in a row, each with `--timeout 120`.
- W-min and K-min pass; methodsize 0 over 8000; no `hs_err`.

### Review checklist

- A check placed after a partial mutation (the array changed and then BufferError was raised).
- A check placed before argument validation (BufferError where CPython gives TypeError/IndexError/ValueError).
- The no-op forms raising (`a *= 1`, `extend([])`, same-length slice assignment, `clear()` on empty).
- Internal resizes (`copyOf`, constructor, `frombytes` inside the constructor, `buffer_info()` moving to native storage)
  tripping the check.
- A derived view that never joined the record: the parent is released and the array unlocks while a slice is alive.
- The collection routine called on every resize of an unexported array (it must run only when an unreleased entry exists).
- The `exports` list growing without bound for an array that is viewed in a loop (purge on register as well).
- Lock order: `exporting()` must not hold the `exports` lock while collecting or while running Python code.
- T3's `m.obj is a` and the PEP 688 path of other exporters (`Managed` with an exporter) unchanged: `BufferProtocol.release`
  still called exactly once.

---

## T5a. `threading_imports` race: diagnosis

**Tier: opus.** A rare race in a runtime without a GIL; the work is deciding what the evidence means.

### What is known

`tests/conformance/threading_imports.py`: eight threads each run `import collections, heapq, bisect, functools, itertools,
queue` in a `try`; the failing output is `["KeyError('')"] 7 ...` instead of `[] 8 ...`. Seen on the 3.13 lane on Linux:
2 of 30 solo runs on `6bb9378` (before N6), 1 of 15 and 0 of 30 on `4bb1fd7`. Never seen elsewhere, never diagnosed.

Facts from the sources that shape the diagnosis:

- pyJVM runs the lane's own `importlib/_bootstrap.py`; 3.13's and 3.14's differ in two trivial lines, so the importlib
  logic is the same on all lanes and "3.13 only" is most likely timing or a 3.13-only stdlib module body.
- `PyRuntime.pythonExceptionType` maps a Java `NoSuchElementException` to `KeyError`, and its message is empty: a leaked
  `NoSuchElementException` prints exactly as `KeyError('')`. The runtime also uses `NoSuchElementException` as its internal
  end-of-iteration signal. A real Python `KeyError` for a missing key would show the key.
- Unsynchronised reads of the module table exist: `ImportSupport.importFrom` (`MODULES.get(pn + "." + name)`) and
  `fastLookup` (the `initializing(MODULES.get(name))` after the synchronized block).
- Check-then-act container code exists (for example `set.pop` in `PyRuntime` near line 1735: `isEmpty()` then
  `iterator().next()`).

### Steps

1. **Trace switch (committed).** In `ExceptionGroupSupport.instanceForForeign(Throwable)`: when the environment variable
   `PYJVM_FOREIGN_TRACE` is `1`, print to stderr one line `pyjvm: foreign exception <class> on thread <name>` followed by the
   throwable's Java stack trace, before the conversion. Read the variable once into a static final. Document it in
   `JVM_BACKEND.md` next to the other trace variables. No other behaviour change.
2. **Reproducers** in `E:\pyjvm-work\q1\t5\` (not committed): `race_plain.py` = the case's first half with
   `traceback.format_exc()` appended to `errors` instead of `repr(exc)`; `race_wide.py` = the same with 32 threads released
   together by a `threading.Barrier`, importing in addition `decimal, fractions, statistics, dataclasses, enum, typing,
   json, re, string, textwrap, tempfile, shutil, glob, fnmatch, random, struct, weakref, copy, pprint, argparse`.
3. **Measure** on WSL slot A at the branch head, fresh JVM per run, each run with `timeout 300`, stderr and stdout saved per
   run, under the run lock, `PYJVM_FOREIGN_TRACE=1`:
   - 100 runs of `race_plain.py` on 3.13; 100 runs of `race_wide.py` on 3.13; 50 runs of `race_wide.py` on 3.14 and 3.15;
     50 runs of `race_wide.py` on Windows 3.13.
   - Record per configuration: failures / runs, and for each failing run the Python traceback and the Java stack.
   - If 3.13 Linux gives 0 failures in both 100-run sets, repeat `race_wide.py` with the JVM restricted to 2 CPUs
     (`taskset -c 0,1`) and with 64 threads, 100 runs each. If that is also 0, repeat once at commit `6bb9378` in a detached
     worktree of the WSL clone (100 runs of `race_plain.py`) to learn whether the race still exists at all.
   - Normal time for one run is the time of the first run; anything over 3x is hung: kill it, keep its output, count it as
     a failure of its own kind.
4. **Classify** each distinct failure by the innermost runtime frame of the Java stack and the Python line of the traceback
   into one of the causes below, and state the shared object and the two operations that race.
5. **Report** in `work/q1_t5_diagnosis.md` (committed): the rates table, one stack per distinct failure, the cause class,
   the exact site (file, method, line), and which fix strategy of T5b applies. If no run fails anywhere, report that with
   the run counts and stop: T5b then becomes "pin the trace switch and the wide reproducer as a pytest" only.

### Causes and the fix strategy for each (T5b picks by the report)

| cause | evidence | fix |
|---|---|---|
| C1. A plain Java collection shared by threads (module table, a native module's lazy registry in `PyRuntime.importNative` / `NativeModules`, a class's attribute or method cache, a weak-reference callback list) is read or iterated while another thread writes it | the Java stack ends in `HashMap`/`LinkedHashMap`/`ArrayList`/`ArrayDeque` code under an import or class-creation frame | guard that structure with the monitor its other accessors already use (for `MODULES`: `synchronized (MODULES)` around the two bare reads), or make the lazy registry initialise once under a lock; iterate over a snapshot taken under the monitor. Never add a global lock. |
| C2. Check-then-act in a builtin container method on an object that importlib or a module body shares (`set.pop`, `dict.popitem`, `list.pop`, `deque.popleft`, an iterator over a live map) | the Java stack ends in `Iterator.next` / `removeFirst` called from `PyRuntime.callMethod`-style dispatch for a container method | make that method atomic on the container's own monitor and raise the Python error CPython raises for the empty case; add the method to `tests/test_threads_stress.py` |
| C3. The runtime's end-of-iteration signal (`NoSuchElementException`) escaping from an iterator that two threads pull at once, or from a loop helper that lost its catch | the stack shows `PyLazyIterator.pull` or an `Iterator.next` of a runtime iterator class with no container underneath | make that iterator's `next` safe for two callers (synchronise its state step) and keep the signal inside the loop helper; do not change the Java-exception mapping |
| C4. A real Python `KeyError('')` (a key that is the empty string) | no foreign-exception line; the Python traceback names a subscript or `del` | fix the Python-visible race at the named primitive (`_imp` lock functions, `_thread` lock, `_weakref` callback order) so the importlib code sees GIL-like atomicity for that primitive |
| C5. A 3.13-only stdlib module body racing on module-level state | the traceback is inside a stdlib module's top level, and the module differs between 3.13 and 3.14 | the module lock should have prevented a second thread from seeing the module: fix why the second thread got past `_initializing` (`ImportSupport.fastLookup` or `importFrom` returning a half-initialised module) |

### Files

`runtime/pyjvm315/runtime/ExceptionGroupSupport.java` (`instanceForForeign`), `JVM_BACKEND.md` (one line),
`work/q1_t5_diagnosis.md` (new).

### Acceptance

The report exists with the tables above; W-min and K-min pass with the switch unset; `threading_*` cases PASS on the
three lanes on both OSes (one run each; a failure of `threading_imports` here is data, not a blocker for this ticket).

### Review checklist

- The switch changes nothing when unset (no extra allocation on the exception path, no output).
- Rates are from fresh JVMs and from the lane named, not from a warm cache of a different lane.
- A "0 failures" conclusion is backed by the run counts above, not by fewer runs.
- The classification quotes the actual stack; it is not inferred from this plan's guesses.

---

## T5b. `threading_imports` race: fix

**Tier: opus.** A concurrency fix in shared runtime structures.

- Input: `work/q1_t5_diagnosis.md`. The lead copies the named cause row and site into the brief; the implementer applies
  that row's strategy at that site and at every other accessor of the same structure, and nothing wider.
- Files: the site's file(s) from the report; `tests/test_threads_stress.py` gets a program for the raced operation when
  the cause is C1, C2 or C3; `race_wide.py` becomes `tests/conformance/threading_imports_wide.py` (its output is
  deterministic: error list, counts, one class name), minus any module that does not import on all three lanes on both OSes.
- If the report names more than one distinct cause, fix each in its own commit inside this ticket.
- If the cause is none of C1-C5, stop and report to the lead; do not improvise a wider lock.

### Acceptance (the queue's "done when 100 runs pass")

- On WSL, 3.13 lane, fresh JVM per run, `timeout 300` each, under the run lock: 100 runs of the `threading_imports` case
  and 100 runs of `threading_imports_wide`, 0 failures. Also 30 runs of each on 3.14 and 3.15 Linux and on Windows 3.13.
- The same reproducer and run count that failed in T5a's table fails 0 times now (state both numbers side by side).
- `tests/test_threads_stress.py` passes on both OSes (`--timeout` per test); `threading_*` and `import*` cases PASS on the
  three lanes, both OSes; W-min and K-min pass; methodsize 0 over 8000; the single-thread fast path of `fastLookup`
  (`SyncSupport.MT` false) is unchanged.

### Review checklist

- A new lock taken while running Python code (module bodies, `__init_subclass__`, finalizers): deadlock with importlib's
  per-module locks.
- A lock added on the hot single-threaded import path (measure `import_cost`-style: cold `import collections` time before
  and after, three runs each; more than 5% slower is a finding).
- The fix hides the symptom (catching `NoSuchElementException`) instead of removing the race.
- Other accessors of the same structure left unguarded.
- Windows never loads a `Posix*` class because of a new static reference.

---

## T6. Docs, queue marks, full gates, PR

**Tier: sonnet.** Mechanical but it reads logs and must not overstate.

- `JVM_BACKEND.md`: ctypes section (P3 text, `test_numbers` sentence, the runtime-gaps list: remove what T2-T4 fixed, add
  T4's documented difference and T1's accepted differences); memoryview gaps; the trace variable from T5a.
- `work/n6/ctypes/cpython_tests.md`: final counts for `test_numbers`, `test_parameters`, `test_prototypes`.
- `work/queue.md`: mark the four Q1 items done with the date and the PR number. `HANDOFF.md`: one closing entry.
- Full gates once on the final head, both OSes (the N6t-full set: conformance on three lanes, pytest with
  `PYJVM_REQUIRE_CTYPES_TEST=1`, strict, methodsize), each with its overall timeout; compare with the N6t-full numbers in
  `HANDOFF.md` (2026-12-08): every lane gains the new cases and loses none; `compare.py` problems 0 on both OSes.
- Then the PR `followups` -> main.
- Review checklist: every number in the docs is in a log of this run; no claim about aarch64, macOS or CI.

---

## Questions for the owner (each changes a design above)

1. **T4, dropped views.** pyJVM cannot see that a memoryview was dropped while the function that created it is still
   running (the frame pins it; no reference counts). The plan locks the array while a view is reachable and unreleased,
   so `m = memoryview(a); del m; a.append(1)` and `f.readinto(memoryview(a)); a.append(1)` inside one function raise
   BufferError on pyJVM where CPython does not. Choose: (a) accept this as a documented difference (the plan's default,
   and what the queue's "must raise" needs); (b) first fix the frame pinning in the compiler/runtime as a new ticket
   before T4 (larger, cross-cutting, benefits ctypes callbacks too); (c) lock only between `release()`-style explicit
   lifetimes, which cannot raise for a plain `m = memoryview(a)` and so does not meet the queue item.
2. **T3, writable views.** The queue asks only for format and itemsize; the plan also makes array views writable (CPython's
   behaviour, and the "read-only array views" gap in `JVM_BACKEND.md`). Say so if T3 should stay read-only.
3. **T2, division.** The plan makes every int / int true division exact and correctly rounded (needed for `2**2000 /
   2**1990`), which also changes results in the last digit for ints above 2**53 that were wrong before. Confirm that this
   wider correction belongs in Q1.
4. **T5b, scope.** If the diagnosis shows a family of unsynchronised runtime collections rather than one site, the plan
   fixes only the structure proven to race and records the rest. Say so if a wider audit should be part of Q1.
