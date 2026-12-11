# Patches to the vendored PyPy `_ctypes` package

Origin: PyPy tag `release-pypy3.12-v8.1.1` (commit `332f95ac`), `lib_pypy/_ctypes/*.py`; licence MIT (PyPy's own notice is in `THIRD_PARTY_LICENSES`).
The unmodified files are kept in `work/n6/ctypes/src/pristine/`; `diff` against them is the review surface.
Every vendored file starts with two lines (`# SPDX-License-Identifier: MIT` and the origin line); every changed or added line
carries a trailing or preceding `# pyJVM:` comment. `_ctypes_build.py` (a darwin cffi build script) and `keepalive.txt` are not copied.

In-house files in this directory (runtime licence id): `_lane.py` (`V313`, `GE314`, `GE315`), `_compat.py` (`builtinify`, `bufferable`,
`GenericAlias`, `newmemoryview`, `write_unraisable`).

Kinds: plan section 1.6 "Mechanical patches" and 1.9 B1-B9 (`B<n>`). Nothing here changes behaviour beyond what the kind says;
where unpatched PyPy behaviour differs from CPython the row belongs to tickets 11-16 and is not patched.

Alias lines (`SimpleType = PyCSimpleType` and the like) keep the other files' references to the PyPy names working.

## Differences from CPython that stay

- `_ctypes` is a package here: it has a visible `__path__` (`[]`), and each submodule that has been imported is an attribute of it
  (`array`, `basics`, `builtin`, `dll`, `dummy`, `function`, `pointer`, `primitive`, `structure`, `union`, `_lane`, `_compat`, `_cfield`, `_layout_pyjvm`, `_layout313`).
  They also appear in `dir(_ctypes)`. On 3.14+ `from _ctypes import pointer` therefore succeeds on pyJVM (it is the submodule),
  where CPython has no `pointer` there; on 3.13 the function `pointer` replaces the submodule attribute. `_ctypes` has no `__file__`.

- Q1b T8, `from_buffer`: an `array.array` (and a view of one) is shared, as in CPython. What still differs: after the
  ctypes object is dropped without its view being released, the array stays locked against resizing until the collector
  has cleared that view (Q1 T4's rule: a resize that finds an unreleased export collects once first, so no false
  BufferError except under `-XX:+DisableExplicitGC`); a refused `from_buffer` call leaves its view to the collector the same
  way. `from_buffer(bytearray)` (no native storage) and `from_buffer(mmap)` are still refused with the plan 1.7
  `TypeError`, where CPython shares both.

- Q1 T1: `byref(x)` and every `from_param` result that is not the argument itself are instances of one class,
  `_ctypes.CArgObject` (basics.py), as in CPython; the case `ctypes_cargobject` holds the reference rows. What still differs:
  - the class is a Python class with `__slots__`: the slot names (`_carg_tag`, `_carg_carrier`, `_carg_obj`) and
    `__slots__` show in `dir()` and to `hasattr`, the `_obj` descriptor's type is not `member_descriptor`, and the class
    itself is mutable (CPython's static type refuses `A.x = 1`); creating an instance and subclassing raise CPython's texts;
  - the class defines `__getattribute__`, `__setattr__` and `__delattr__` (CPython's type has all three, from object;
    `hasattr(x, '__getattr__')` stays False) to give CPython's texts for a missing attribute, a store or delete
    (`_obj` and class attributes read-only, `__class__` TypeErrors). It defines no item, iteration, `len()` or `bool`
    method, as CPython's type: an instance is not Iterable / Sized / Container, and those errors (`iter`, `in`,
    `reversed`, `[*x]`, `x[0]`, `len`), like `x.__dict__`, `weakref.ref(x)` and `memoryview(x)`, keep the runtime's own
    texts, which name the type `CArgObject` without its module (memoryview's has no "not ..." part either);
    `isinstance(x, collections.abc.Hashable)` is False here although `hash(x)` works (CPython: True);
  - a user's attribute read of a CArgObject runs the Python `__getattribute__` (one extra frame); the package's own readers (`_conv_param`, `_convert_args_for_callback`, `builtin._carrier`, `_carg_repr`, `_obj`, the from_param checks) read the slots with `object.__getattribute__`, and `_conv_param` and `CDataType_from_param` test `type(x) is CArgObject` before any `_as_parameter_` lookup (a CArgObject has none);
  - the `_obj` of `c_wchar_p.from_param(str)` is the owned `_rawffi` copy of the text, where CPython keeps a capsule;
  - `Structure.from_param(byref(s))` and `CFUNCTYPE(...).from_param(byref(f))` raise TypeError ("expected S instance
    instead of pointer to S"), where CPython reads the CArgObject as a CDataObject and crashes
    (tests/test_ctypes_pyjvm.py `test_python_api_functions`);
  - a callback object called from Python with `None` for a `c_void_p` parameter hands its callable 0 where CPython
    hands None (predates T1, left).
- A FUNCFLAG_PYTHONAPI function of a library (`pythonapi`, `PyDLL`, a PYFUNCTYPE made from an address or a name) raises NotImplementedError ("pyJVM has no CPython C API: ...") when called (plan 1.5, B7); a PYFUNCTYPE made from a Python callable runs the callable.
- `FormatError(0)` (and `WinError()`) read the helper's last-error value, where CPython reads the thread's GetLastError(); the text differs whenever the two differ (probe D row "FormatError(0)").
- Ticket 13, 3.13 only, where CPython 3.13's own layout leads to undefined behaviour:
  - a field with a negative 3.13 offset (a continued bit field in a union) is accessed at offset 0, where CPython reads
    and writes before the start of the instance. In the union of the next item CPython gives `b` offset -1, so its bits land
    in the byte before the union and pyJVM's land in byte 0: `u.a` and `u.b` agree, `bytes(u)[0]` differs;
  - a bit field whose type reaches past the end of the instance (for example `[('a', c_byte, 4), ('b', c_longlong, 2)]`
    in a union on Linux, size 7) reads and writes only the bytes inside the instance, the missing bytes counting as
    zero; CPython reads and writes past the end.
- Ticket 13, 3.13 only: a bit field placed past its own type's width reproduces what CPython 3.13 does on x86-64 (the
  negative shift count masked to the operand width), as measured: it reads 0, and a store writes what 3.13's masked
  shift writes, which can change bits outside the field (for `[('a', c_int, 6), ('b', c_byte, 4)]` on Linux, a store
  to `b` changes bits 6-7 of byte 3) or nothing.
- Ticket 13, every lane: a ctypes instance (not a Python int) stored into a bit field sets only the field's bits,
  through its `.value`. CPython (cfield.c `PyCField_set` with `_PyCData_set`, 3.13 and 3.14+) copies the instance's
  whole value of the field's packed size over the storage, changing the neighbouring bits too.
- Ticket 13, every lane: a union subclass with fields of its own is smaller than its base when its own fields are
  (`class U2(U1)` with `U1._fields_ = [('a', c_char * 16)]` and `U2._fields_ = [('i', c_int)]`: `sizeof(U2)` is 4),
  but `U2.a` still covers 16 bytes. CPython stays inside its 16-byte inline buffer by chance; pyJVM allocates every
  owned block (an instance, a call result, an array of such items, a `resize`) with at least the bytes the fields
  reach (`_cfield._extent`), while `sizeof` keeps CPython's value. Not copied from CPython:
  - `from_buffer` refuses a buffer shorter than the offset plus that extent (CPython checks only `sizeof` and then
    reaches past the buffer); the error text is CPython's with the extent as the size;
  - libffi passes and returns such a type by value with its `sizeof` bytes, as CPython; the wider fields of a call
    result read zeros past them;
  - `from_address` and pointers cannot be checked, as in CPython: the memory at the address must be that large.

## __init__.py

- `names per lane`: _CData and COMError are not names of CPython's _ctypes on POSIX; lanes.
- `names per lane`: 3.13 only.
- `names per lane`: dlopen is a POSIX name.
- `names per lane`: CField on 3.14+; no __pypy__.
- `B9 removals`: set_conversion_mode removed; _memoryview_at_addr on 3.14+.
- `names per lane`: Windows names.
- `names per lane`: POSIX names; FUNCFLAG_STDCALL only on Windows.
- `B9 removals`: darwin block.
- `__version__`: __version__, RTLD_*, PyObj_FromPtr.
- `ticket 14`: `_check_HRESULT` wraps the primitive's check: the OSError's class and errno follow the winerror as CPython's winerror_to_errno maps it (an HRESULT of FACILITY_WIN32 maps like its Win32 code, so E_ACCESSDENIED is a PermissionError; the runtime's OSError does not strip the facility); its args are PyErr_SetFromWindowsErr's five, `(errno, text, None, hresult, None)`.
- `ticket 14`: `CopyComPointer` is callproc.c's copy_com_pointer: both arguments go through ConvParam (`CFuncPtr._conv_param`), a NULL destination returns E_POINTER, AddRef (vtable slot 1) is called through a WINFUNCTYPE, the converted values live until it returns (a bytes value, which `_conv_param` hands on as itself, is a c_char_p copy here); "takes exactly 2 arguments" text.
- `ticket 14`: `set_errno` / `set_last_error` take a C int as PyArg_ParseTuple "i" does (`_c_int_arg`, its checks and texts); `sizeof` of `_pyjvm_rawffi` is imported for the C long width.
- `ticket 16 audit`: the public `get_errno`, `set_errno`, `get_last_error` and `set_last_error` (new wrappers after the `_sys` import) raise `ctypes.get_errno`, `ctypes.set_errno` (raised first, with the arguments as given, before the count and the C int checks: measured), `ctypes.get_last_error` and `ctypes.set_last_error` (same); a wrong argument count gives CPython's texts; `builtin.get_errno` and its siblings, which function.py reads on every call, stay unaudited.

## array.py

- `imports`: primitive module name.
- `B4 GenericAlias`: no _pypy_generic_alias and no __pypy__.
- `class names`: metaclass name.
- `class names`: alias.
- `imports`: alt is reached through the module attribute.
- `__module__`: Array.__module__.
- `ticket 11`: `_item_cobj` also stores c_char_p / c_wchar_p / c_void_p items through the item type's own setter (code set `zZP`), and refuses a `byref` result with "expected T instance, got _ctypes.CArgObject"; structure.py's field store uses it too.
- `Q1 T1`: `_item_cobj` refuses any CArgObject ("expected T instance, got _ctypes.CArgObject") and a pointer item given an instance of its target ("incompatible types, c_long instance instead of LP_c_long instance", `_PyCData_set`); `Array._get_buffer_for_param` (PyPy's byref helper) is gone. `PyCArrayType.from_param` is gone too, so an array type's `from_param` is CDataType_from_param (an instance, a CArgObject whose `_obj` is an item, `_as_parameter_`; bytes, str, tuple and None are refused, as CPython); PyPy's body is kept as `_array_store`, which `_item_cobj` uses for a field or item of an array type (bytes, str, tuple). A pointer field or item set to None is a NULL pointer (`_item_cobj`), since `POINTER(T).from_param(None)` is None.
- `ticket 12`: CPython's index, length, slice-assign and abstract-class texts; C4 `__module__` of created array types; c_char/c_wchar `value`/`raw` setter texts; `_b_needsfree_`.
- `ticket 13`: a new array's block is allocated with at least `_cfield._extent` bytes (`minsize=`), for items whose fields reach past their size.
- `ticket 18`: `create_array_type` stores a new type with `setdefault` under a module lock (`_ARRAY_LOCK`) and returns what the cache holds, so threads that create the same array type at once all get one object, as CPython (which fills this cache in C under the GIL); without it 16 threads got up to 16 types (tests/test_ctypes_threads.py, `types`).

## basics.py

- `imports`: the PyPy-only imports; bufferable = object because pyJVM calls a class's __buffer__ (PEP 688); _lib for in_dll.
- `__module__`: ArgumentError.__module__ is 'ctypes'.
- `__module__`: COMError.__module__.
- `class names`: the common metaclass base is CType_Type.
- `class names`: alias for the package's own references.
- `B6 int handles`: in_dll goes through _lib.
- `B1 raw_address`: from_buffer (its ValueError becomes the 1.7 TypeError in ticket 16; since Q1b T8 it calls `share_address`, which is `raw_address` plus the address of an `array.array`'s elements; an array without storage shares one static non-NULL empty buffer, as CPython's, while its `buffer_info()` stays `(0, 0)`).
- `Q1b T8`: `from_buffer` of an `array.array` (or of a writable, contiguous view of one) shares the array's elements: the early refusal names only `mmap` now. The result keeps `buf` (its own `memoryview(obj)`, also when `obj` is a memoryview, where PyPy kept the argument), as CPython keeps its `PyMemoryView_FromObject(obj)`: that view is the array's export, so the array refuses to resize (and never moves its block) while the result is reachable, even after the caller releases a memoryview argument.
- `B1 raw_address`: from_buffer_copy keeps PyPy's own copy path on ValueError. `raw_address` refuses an `array.array` (Q1b T8), so a copy from an array goes through that path and leaves the array's storage where it is (sharing would move it to native storage for good); the audit event's address is 0 for an array, as before T8, where CPython gives the buffer's address.
- `__module__`: CArgObject.__module__ (appears in CPython's error texts).
- `__module__`: _CData.__module__ (appears in CPython's error texts).
- `ticket 11 texts`: the per-lane and per-OS error texts of the simple types, sizeof, alignment, addressof and byref are the `text_*` functions at the end of the file (`TEXT_SIMPLE_CODES`, the accepted `_type_` codes); a module of their own would need a name in ImportSupport.java and CtypesSource.java.
- `ticket 11 behaviour`: `_ctypes_property` is a plain data descriptor with a delete message (pyJVM's delattr ignores a property subclass' `__delete__`); `_CData.__hash__` raises TypeError; `c_int * x` uses `operator.index` and CPython's text; sizeof, alignment, addressof and byref take CPython's argument checks and texts (Q1 T1 replaced byref's marked result, `_is_byref`, by a CArgObject).
- `Q1 T1 CArgObject`: PyPy's `CArgObject` is replaced by one marked region: CPython's `_ctypes.CArgObject` (no constructor, no subclasses, read-only `_obj`, the cparam repr of every tag through `_carg_repr`, "cannot pickle", CPython's attribute texts) and `_new_carg`, the package's only constructor. Its carrier (`_carg_carrier`) is a private `_CData` instance that holds or points at the memory; the call paths pass it. `byref` makes a 'P' CArgObject over a `POINTER(type(x))` carrier (offset added, `_obj` is x), with CPython's argument count and keyword texts; an offset beyond Py_ssize_t raises OverflowError on 3.14+ and is clamped to the Py_ssize_t range on 3.13, as each CPython; the address is then taken modulo the pointer width; `addressof` no longer has a byref branch; `_byref_class` is gone; `sizeof` / `alignment` refuse it as a non-`_CData`. `CType_Type.from_param` accepts a CArgObject whose `_obj` is an instance of the type's `_type_` (CDataType_from_param), else "expected T instance instead of pointer to U".
- `ticket 13`: from_buffer also refuses a buffer shorter than the offset plus `_cfield._extent` (see "Differences that stay").
- `ticket 16 buffers`: `from_buffer` follows CPython's order of checks per lane (3.15 tests the offset before the abstract class, 3.13 and 3.14 after the writable and contiguous checks), its text for a non-buffer argument, the `ctypes.cdata/buffer` and `ctypes.cdata` events after the size checks, and the plan 1.7 `TypeError` ("pyJVM cannot share the memory of '<type>' with ctypes; use from_buffer_copy()") where `raw_address` has no address (bytearray, mmap, and views over them; array.array until Q1b T8; a read-only source keeps "underlying buffer is not writable"). `from_buffer_copy` takes the offset as an index, follows the same 3.15 order, raises `BufferError` for a non-contiguous source (CPython's `y*` text) and raises the `ctypes.cdata/buffer` event.
- `ticket 16 pickle`: `_CData.__reduce__` takes no arguments and leaves the package's own instance attributes (`_INTERNAL_ATTRS`) out of the state; `_CData.__setstate__` (new) and `_unpickle` follow `_ctypes.c` (`PyCData_setstate`, `unpickle`): argument counts and texts per lane, `s#` data (str is encoded, bytearray and memoryview are refused), data cut to the object's size, `dict.update` of the state; `_unpickle.__module__` is `_ctypes`. `_b_needsfree_` is 1 for an object whose raw buffer is an autofree array or structure, else 0.
- `ticket 16 audit`: `ctypes.addressof` (after the type check), `ctypes.cdata` (public `from_address`, `from_buffer`, `in_dll`; the package's own `from_address` calls do not raise it: a frame check in `cdata_from_address`) and `ctypes.dlsym` (`in_dll`). `ctypes.dlopen` is raised by `AuditEvents.ctypes` on the raw `dlopen` and `LoadLibrary`. The other events live in files ticket 16 does not own.

## builtin.py

- `imports`: primitive module name; lane.
- `intrinsics`: real addresses from the helper.
- `B9 removals`: set_conversion_mode is not exported.
- `intrinsics`: _memoryview_at_addr exists on 3.14+; Lib/ctypes/__init__.py wraps it with PYFUNCTYPE at import.
- `ticket 12`: `_memoryview_at_addr` rejects a negative size with CPython's text.
- `ticket 16 audit`: `_string_at_addr`, `_wstring_at_addr` and `_memoryview_at_addr` raise `ctypes.string_at` / `ctypes.wstring_at` (address, size) and `ctypes.memoryview_at` (address, size, readonly as int) before the size is looked at.
- `Q1 T1`: `_string_at_addr` and `_wstring_at_addr` read the address from the carrier of `c_void_p.from_param(addr)` (a CArgObject for an int).
- `ticket 15`: on POSIX 3.14+ `dllist` is a Python function over `_pyjvm_rawffi.dllist` that gives a METH_NOARGS function's argument texts (`_ctypes.dllist() takes no arguments (N given)`, `... takes no keyword arguments`).

## dll.py

- `imports`: imports.
- `B6 int handles`: dlopen returns an int; _lib.
- `ticket 14`: `dlopen`'s mode is optional, RTLD_NOW | RTLD_LOCAL by default (py_dl_open).

## dummy.py

- `ticket 12`: `resize` is CPython's `_ctypes.resize` on the raw block's Java `resize` (minimum-size and not-owned texts).
- `Q1 T1`: the 3.14+ text for a non-`_CData` argument is `text_bad_argument('resize', obj)` ("resize() argument 1 must be _ctypes._CData, not _ctypes.CArgObject").

## function.py

- `imports`: _lib.
- `imports`: primitive module name, no __pypy__, traceback unused after B5.
- `imports`: no __pypy__.
- `class names`: metaclass name.
- `class names`: alias and CFuncPtr.__module__.
- `B7 Python-API callables`: PYFUNCTYPE wrappers of _cast_addr, _string_at_addr, _wstring_at_addr, _memoryview_at_addr.
- `B5 PyPy-only exits removed`: _wrap_callable.
- `B5 PyPy-only exits removed`: __call__ of a callback-type object.
- `B3 write_unraisable`: second write_unraisable import.
- `B6 int handles`: _getfuncptr.
- `B5 PyPy-only exits removed`: handle_system_exit and _rawffi.exit.
- `ticket 14 texts`: CPython's call texts: the "argument N: <type>: <message>" ArgumentError prefix (`_arg_error`), the argument-count texts of PyCFuncPtr_call and `_build_callargs`, the `_argtypes_` / `_flags_` / `_restype_` checks of converters_from_argtypes and make_funcptrtype_dict, the PyCFuncPtr_FromDll and PyCFuncPtr_new texts and order, "the errcheck attribute must be callable", "native com method call without 'this' parameter", and a missing CDECL function re-raises the lookup's own error.
- `ticket 14 conversions`: ConvParam for undeclared arguments (`_conv_param`): an int outside the C long range raises "int too long to convert"; anything not convertible raises "Don't know how to convert parameter N"; `_setrestype` no longer turns an int into c_int (`restype is int` holds, as in CPython): a callable restype that is no ctypes type gets the C int result (GetResult), also for a callback object called from Python. A bytes argument (undeclared, or a 'z' from_param result of bytes, marked `_src_bytes_` by primitive.py) is passed as the bytes object itself with the c_char_p ffi type: `_pyjvm_rawffi` ties its NUL-terminated copy to the bytes object (a Cleaner keyed on it), so a pointer the callee returns into it stays valid while the caller holds the object, as CPython's pointer into the object's own buffer.
- `ticket 14 COM`: PyCFuncPtr_call's checks of `this` before any read through it (CPython's texts: "Expected a COM this pointer as first argument", "NULL COM pointer access", "COM method call without VTable"); the paramflags count texts include `this` (`_convert_args(this_count=1)`); a COM method without an iid returns through the restype's `_check_retval_` (HRESULT raises OSError), with an iid it gives a COMError or the int result (_ctypes_callproc).
- `ticket 14 paramflags`: `_validate_paramflags` follows _validate_paramflags (an out parameter needs a pointer or array type, or a `_type_` of P/z/Z); out values without a default are made as `_build_callargs` makes them (`_out_instance`) and returned through `__ctypes_from_outparam__`.
- `ticket 14 keep-alive`: every converted parameter of a call (and of a callable-backed function object) stays referenced until the call returns (`keepalives.clear()` in a `finally`); the JVM may otherwise free the owned copy of a bytes/str argument mid-call.
- `ticket 14 PYTHONAPI`: a PYFUNCTYPE over one of the B7 helpers (`_pyapi_helpers`) lets the helper's exception propagate, as CPython's C helpers raise; a user callable keeps the unraisable behaviour. None arguments of such a call convert to `argtype(None)` for the P/z/Z types.
- `ticket 14 misc`: a function found by name keeps the name in `_getfuncptr_fromaddress` (the PYTHONAPI refusal text names it); `del f.argtypes`, `__bool__` of a function made without address, and `__repr__` with CPython's `<%s object at %p>` / COM method form.
- `ticket 16 audit`: `ctypes.dlsym` (dll, name) is raised in the `(name, dll)` constructor after the name check and before `dll._handle` is read (a bytes name arrives decoded); `ctypes.call_function` (function address, argument tuple) is raised on 3.14+ only (measured: 3.13 raises none) through `_audit_call`, before the arguments are converted, for ordinary, Python-API (`string_at`, `cast`, `memoryview_at`) and COM calls. With `paramflags` out parameters CPython's tuple holds the made out instances; ours holds the arguments as given. A Python-API function reports address 0.
- `ticket 21 recursive _as_parameter_`: `_conv_param` follows an undeclared argument's `_as_parameter_` chain at most `_AS_PARAMETER_DEPTH` (100000) links, then raises `RecursionError("maximum recursion depth exceeded while processing _as_parameter_")`, which the call reports as `ArgumentError: argument N: RecursionError: ...` (CPython 3.14+: ConvParam's `_Py_EnterRecursiveCall(" while processing _as_parameter_")`; its message starts `Stack overflow (used N kB)`, a C stack size pyJVM has no counterpart for, so the prefix is the one pyJVM's other recursion errors use; measured on Windows: a chain of 20000 converts on 3.14 and 3.15, while the limit depends on the C stack (50000 raises on 3.14, 30000 on 3.15), so pyJVM's fixed bound is not CPython's limit; CPython 3.13 has no check and dies with a stack overflow). Before, an object whose `_as_parameter_` is itself looped forever (CPython's `test_as_parameter.test_recursive_as_param`).
- `ticket 15 texts`: `text_callback_calling` and `text_callback_result` (module-level, in function.py because ticket 16 owns basics.py) give the lane text of callbacks.c (`on` on 3.13, `while` on 3.14+), a space and `repr(callable)`; a callback-type object called from Python reports through `write_unraisable(text, exc, None)`, as CPython's `PyErr_FormatUnraisable` with no object; the case rows (`ctypes_callbacks`: `unraisable message`, `result conversion failure`, the `via C` rows) are the reference rows, measured on CPython 3.13, 3.14 and 3.15 on both OSes.
- `Q1 T1`: `_conv_param` and `_convert_args_for_callback` pass a CArgObject's carrier and keep the CArgObject itself alive for the call; a callback's `z` / `Z` parameter given a pointer-like carrier is converted through its address; the COM `this` check is a plain `_CData` test; a callback's POINTER parameter whose `from_param` gives None becomes `argtype(None)` like the P/z/Z types; `_pointer_text` comes from basics.
- `ticket 15 report=`: `CallbackPtr(..., report=callable)` is the user's callable, so Java's text for a C-called callback names it and not `_wrap_callable`'s wrapper (plan 1.9 B3).
- `ticket 15 SystemExit`: a callback reports every exception, `SystemExit` and `KeyboardInterrupt` included, and never ends the process (probe E rows, measured: no lane's CPython exits); a failed void callback called from Python gives None, a failed callback of any other restype a zeroed value of the restype's type (`_zero_result`: `0`, `0.0`, the `c_void_p` / `c_char_p` `None`, an instance of a simple subclass; fix round 1).
- `ticket 15 results`: a callback whose restype is a subclass of a simple type gives the instance (GetResult), the simple type itself its value; a `c_char_p` / `c_wchar_p` result warns `RuntimeWarning: memory leak in callback function.` as `_CallPythonObject` does. On the C-called path `_callback_result` (fix round 1) converts the result to the restype instance, keeps it for the life of the process (CPython leaks it on purpose: that is what the warning says) and hands the upcall stub its address as an int; a `None` pointer-like result is the int 0, a result that the restype refuses is reported with the result text.
- `ticket 15 C-called arguments`: `_callback_arg` converts each argument of a C-called callback: a structure by value is the owned raw copy the primitive made, any other type that would share the libffi slot (pointer-like and simple-subclass types) is copied into an owned one-item array first (ticket 8 review, a: the slot is gone when the callback returns).
- `ticket 15 errno`: with `use_errno` / `use_last_error` the wrapper of a C-called callback swaps the helper's errno / last error with `builtin._err` on entry and exit (`_swap_errno`, `_swap_last_error`: ticket 8 review, b), so `ctypes.get_errno()` inside the callback sees C's errno, on foreign threads too.

## pointer.py

- `imports`: primitive module name.
- `imports`: no __pypy__.
- `class names`: metaclass name.
- `class names`: alias and _Pointer.__module__.
- `B1 raw_address`: cast(bytes) needs ticket 12 (bytes have no address on pyJVM).
- `ticket 12`: `B1 raw_address`: cast(bytes/str) makes an owned NUL-terminated copy kept in `_objects['1']` (C5); the cast checks and texts are CPython's.
- `ticket 12`: `lanes`: `_pointer_type_cache`, `POINTER` and `pointer` are CPython-level on 3.13; on 3.14+ the metaclass has a `__pointer_type__` property (C4 `__module__` from the caller's frame).
- `ticket 12`: `__pointer_type__` (3.14+) is a data descriptor on the common metaclass that reads the type's own `__dict__['__pointer_type__']`, because that is where the runtime's class setattr puts `Cls.__pointer_type__ = LP` (the runtime skips a metaclass data descriptor's `__set__`/`__delete__`); so user registration, `ctypes._pointer_type_cache[cls] = LP` (Lib code over `__pointer_type__`) and `POINTER` agree, and a type and its pointer type are an ordinary cycle that `gc.collect()` frees. Differences from CPython: `'__pointer_type__'` shows in `vars(Cls)` once set; `del Cls.__pointer_type__` works only when the name is in that dict (it raises "attribute not found" otherwise, where CPython does nothing).
- `ticket 12`: an `__index__` that returns a non-int gives CPython's per-lane text ("__index__ returned non-int (type X)", and "T.__index__() must return an int, not X" on 3.15).
- `ticket 12`: bool indexes and lengths work (an int instance is used directly, since the runtime's bool type has no `__index__`); a store through a pointer says "sequence index must be integer, not '<type>'".
- `ticket 12`: `.raw` and `.value` of char and wchar arrays use the buffer's own size, so they follow `resize`.
- `ticket 12`: NULL-pointer access raises ValueError, the pointer slice follows CPython's `Pointer_subscript`, `_set_proto` checks `_type_`, `_b_needsfree_` and the item deleters are CPython's.
- `Q1 T1`: `_cast_addr` takes a CArgObject (its address is the carrier's, the result keeps it alive in `_keep_param`, as CPython's cast keeps `parg->obj`); the contents setter's text names the value's type with `text_tp_name`. `PyCPointerType.from_param(None)` returns None (PyCPointerType_from_param; it was a NULL pointer instance): `_conv_param` passes NULL for it, `_convert_args_for_callback` hands the callable a NULL pointer instance (function.py), `_item_cobj` stores NULL (array.py).
- `ticket 18`: 3.13 `POINTER` stores a new pointer type with `setdefault` under a module lock (`_POINTER_LOCK`) and returns what the cache holds, so threads racing `POINTER(T)` all get one type, as CPython's C `POINTER` under the GIL; without it 16 threads got up to 16 types (tests/test_ctypes_threads.py, `types`, 3.13 lane). 3.14+ `POINTER` is `Lib/ctypes` Python code and stays as racy as on CPython.

## primitive.py

- `imports`: primitive module name.
- `imports`: lane import.
- `behaviour patch`: an unknown `_type_` code raises AttributeError (a 1-character code on every lane, any string code on 3.15) instead of PyPy's ValueError, because Lib/ctypes/__init__.py on 3.14+ wraps the complex types (`c_float_complex`, ... with codes 'F', 'D', 'G' or 'Zf', 'Zd', 'Zg') in `try ... except AttributeError`; the complex types stay absent, and the error text is ticket 11's. This is the one place where a row changes behaviour, not names.
- `class names`: metaclass name.
- `class names`: alias and _SimpleCData.__module__.
- `ticket 11 imports`: `operator`, `math`, `GE314` and the `basics` module (for the `text_*` functions).
- `ticket 11 behaviour`: the `_type_` checks of PyCSimpleType_new per lane and OS (missing, not a string, not one character, a code outside `TEXT_SIMPLE_CODES`, the 3.13 Linux 'X'); the 3.14+ code 's' (an inline pointer-size char buffer); the complex codes stay absent.
- `ticket 11 behaviour`: every code has its CPython setter and getter: integers wrap modulo the width through `operator.index`, floats take `__float__` then `__index__` (a float above FLT_MAX becomes inf for 'f'), c_char / c_wchar accept CPython's types with the per-lane texts, c_char_p / c_wchar_p / c_void_p take None, an int address (modulo the pointer width) or their text type, `_objects` keeps the NUL-terminated copy alive (`_KeepBytes` is bytes that carry the copy; CPython shows the bytes), py_object stores a handle of the helper's table and keeps the object in `_objects`; deleting `value` raises TypeError("can't delete attribute").
- `ticket 11 behaviour`: `from_param` follows PyCSimpleType_from_param and the c_char_p / c_wchar_p / c_void_p variants (Q1 T1: the result is a CArgObject, below; before, it was a marked instance, `_cparam`); None gives None (ticket 14: `_NO_PARAM` marks "not handled" inside `generic_xxx_p_from_param`); amendment C5: `c_void_p.from_param(bytes)` (and str) is an owned NUL-terminated copy kept alive by the result, tag 'z' ('Z'). Ticket 14: a 'z' result of a bytes value names it (`_src_bytes`, `_src_bytes_`, see function.py); `c_void_p.from_param` of a function keeps it alive as the result's `_obj` (Q1 T1: a CArgObject; a pointer or array is returned itself; before T1 a `_keep_param` entry did this).
- `ticket 11 behaviour`: `__init__` takes at most one positional argument and ignores keywords; `__bool__` looks at every byte of the value; the repr of c_char_p, c_wchar_p and c_void_p shows the address as CPython does; c_char (and c_bool on 3.14+) are their own `__ctype_be__` and `__ctype_le__`; the byte-swapped getters and setters wrap signed integers.
- `ticket 21 behaviour`: `_int_to_float` (PyLong_AsDouble): an int beyond the double range, given directly or through `__index__`, raises OverflowError("int too large to convert to float"), the text measured on 3.13, 3.14 and 3.15, instead of storing inf (the runtime's `float()` of such an int still gives inf); test_numbers `test_float_overflow`.
- `Q1 T1`: the cparam helpers (`_mark_cparam`, `_cparam_class`, `_cparam_repr`, ...) are gone; every `from_param` result that is not the argument itself is `basics._new_carg(tag, carrier, obj)` with CPython's `parg->obj`: the bytes for 'z', the owned copy for 'Z' and str, the object for 'O', the function for a CFuncPtr, the c_char_p / c_wchar_p instance for `c_void_p.from_param` of one. c_char_p / c_wchar_p accept an array or pointer whose item `_type_` is 'c' / 'u' and a CArgObject whose `_obj` has it; c_void_p accepts an array, a pointer and a 'P' CArgObject as themselves (c_void_p_from_param); `_SimpleCData.__repr__` lost its cparam branch.

## structure.py

- `ticket 13`: everything after the two header lines is one rewritten region (marked begin and end). It follows CPython's
  `_ctypes/stgdict.c` (`PyCStructUnionType_update_stginfo`, `MakeFields`, `MakeAnonFields`) and `_ctypes.c`
  (`StructUnionType_new`/`_init`, `Struct_init`, `_init_pos_args`, `GenericPyCData_new`, `Struct_setattro`): `PyCStructType`
  derives from `CType_Type` and `Structure` from `_CData` (CPython's MROs, no middle classes); the layout arithmetic is
  `ctypes._layout.get_layout` on 3.14+ (imported from Lib, not copied) and `_layout313.py` on 3.13; the raw shape is
  `_pyjvm_rawffi.Structure` built from the computed offsets. `StructOrUnion` stays as a small shim for function.py's
  `isinstance` checks and result construction (ticket 14 owns function.py).

## union.py

- `ticket 13`: one rewritten region: `UnionType` derives from `CType_Type` and `Union` from `_CData`; the methods are structure.py's
  with `is_struct` false.

## In-house and CPython files added by ticket 13

- `_cfield.py` (runtime licence id): `CField` (CPython's `Modules/_ctypes/cfield.c` per lane: constructor on 3.14+, the
  3.13 "cannot create" text, getters, repr, `__get__`/`__set__`, the bit-field reads and writes) and `buffer_info`.
- `_layout_pyjvm.py` (runtime licence id): picks `ctypes._layout` (3.14+) or `_layout313` (3.13).
- `_layout313.py` (PSF-2.0, from CPython v3.14.10 `Lib/ctypes/_layout.py`): the 3.13 lane. Every changed line carries
  `# pyJVM: 3.13` and the added code is one marked region: 3.13's C layout (`PyCField_FromDesc` with the MSVC rules on Windows
  and the GCC rules elsewhere, swapped/pack/align checks in 3.13's order). `diff` against the v3.14.10 file shows only marked lines.

