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
  (`array`, `basics`, `builtin`, `dll`, `dummy`, `function`, `pointer`, `primitive`, `structure`, `union`, `_lane`, `_compat`).
  They also appear in `dir(_ctypes)`. On 3.14+ `from _ctypes import pointer` therefore succeeds on pyJVM (it is the submodule),
  where CPython has no `pointer` there; on 3.13 the function `pointer` replaces the submodule attribute. `_ctypes` has no `__file__`.
- The metaclasses' `__mro__` lacks `type` on pyJVM (plan runtime gap G9), and Structure/Union have the extra middle classes;
  both are filtered in `tests/conformance/ctypes_surface.py` until ticket 13 (plan amendment) removes the filters.

- `byref(x)` returns an instance of a cached subclass of `POINTER(type(x))` named `CArgObject` (module `_ctypes`) with CPython's `<cparam 'P' (...)>` repr, where CPython returns a `_ctypes.CArgObject` that is not a pointer; `isinstance(r, _Pointer)` is true here. It is made opaque like CPython's: `.contents`, indexing and `len()` raise CPython's errors, `sizeof` / `alignment` refuse it, `addressof` names `_ctypes.CArgObject`, a field or item store of it raises "expected LP_x instance, got _ctypes.CArgObject", and `POINTER(T).from_param` of another type says "instead of pointer to U". The result of `from_param` is likewise an instance of the type (or of a private subclass named `CArgObject` for c_char_p / c_wchar_p) that has CPython's `<cparam ...>` repr.
- `c_char_p.from_param(None)`, `c_wchar_p.from_param(None)` and `c_void_p.from_param(None)` return a marked NULL instance (repr `None`), not None itself: function.py's callback-argument conversion (`_convert_args_for_callback`, ticket 14) calls `param._get_buffer_value()` on the result, which `cast(None, c_char_p)` reaches through the PYFUNCTYPE wrapper of `_cast_addr`. Ticket 14 can return None once that conversion maps None to `argtype(None)`.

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

## array.py

- `imports`: primitive module name.
- `B4 GenericAlias`: no _pypy_generic_alias and no __pypy__.
- `class names`: metaclass name.
- `class names`: alias.
- `imports`: alt is reached through the module attribute.
- `__module__`: Array.__module__.
- `ticket 11`: `_item_cobj` also stores c_char_p / c_wchar_p / c_void_p items through the item type's own setter (code set `zZP`), and refuses a `byref` result with "expected T instance, got _ctypes.CArgObject"; structure.py's field store uses it too.
- `ticket 12`: CPython's index, length, slice-assign and abstract-class texts; C4 `__module__` of created array types; c_char/c_wchar `value`/`raw` setter texts; `_b_needsfree_`.

## basics.py

- `imports`: the PyPy-only imports; bufferable = object because pyJVM calls a class's __buffer__ (PEP 688); _lib for in_dll.
- `__module__`: ArgumentError.__module__ is 'ctypes'.
- `__module__`: COMError.__module__.
- `class names`: the common metaclass base is CType_Type.
- `class names`: alias for the package's own references.
- `B6 int handles`: in_dll goes through _lib.
- `B1 raw_address`: from_buffer (its ValueError becomes the 1.7 TypeError in ticket 16).
- `B1 raw_address`: from_buffer_copy keeps PyPy's own copy path on ValueError.
- `__module__`: CArgObject.__module__ (appears in CPython's error texts).
- `__module__`: _CData.__module__ (appears in CPython's error texts).
- `ticket 11 texts`: the per-lane and per-OS error texts of the simple types, sizeof, alignment, addressof and byref are the `text_*` functions at the end of the file (`TEXT_SIMPLE_CODES`, the accepted `_type_` codes); a module of their own would need a name in ImportSupport.java and CtypesSource.java.
- `ticket 11 behaviour`: `_ctypes_property` is a plain data descriptor with a delete message (pyJVM's delattr ignores a property subclass' `__delete__`); `_CData.__hash__` raises TypeError; `c_int * x` uses `operator.index` and CPython's text; sizeof, alignment, addressof and byref take CPython's argument checks and texts; byref marks its result (`_is_byref`) so that addressof refuses it as a `_ctypes.CArgObject`.

## builtin.py

- `imports`: primitive module name; lane.
- `intrinsics`: real addresses from the helper.
- `B9 removals`: set_conversion_mode is not exported.
- `intrinsics`: _memoryview_at_addr exists on 3.14+; Lib/ctypes/__init__.py wraps it with PYFUNCTYPE at import.
- `ticket 12`: `_memoryview_at_addr` rejects a negative size with CPython's text.

## dll.py

- `imports`: imports.
- `B6 int handles`: dlopen returns an int; _lib.

## dummy.py

- `ticket 12`: `resize` is CPython's `_ctypes.resize` on the raw block's Java `resize` (minimum-size and not-owned texts).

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

## primitive.py

- `imports`: primitive module name.
- `imports`: lane import.
- `behaviour patch`: an unknown `_type_` code raises AttributeError (a 1-character code on every lane, any string code on 3.15) instead of PyPy's ValueError, because Lib/ctypes/__init__.py on 3.14+ wraps the complex types (`c_float_complex`, ... with codes 'F', 'D', 'G' or 'Zf', 'Zd', 'Zg') in `try ... except AttributeError`; the complex types stay absent, and the error text is ticket 11's. This is the one place where a row changes behaviour, not names.
- `class names`: metaclass name.
- `class names`: alias and _SimpleCData.__module__.
- `ticket 11 imports`: `operator`, `math`, `GE314` and the `basics` module (for the `text_*` functions).
- `ticket 11 behaviour`: the `_type_` checks of PyCSimpleType_new per lane and OS (missing, not a string, not one character, a code outside `TEXT_SIMPLE_CODES`, the 3.13 Linux 'X'); the 3.14+ code 's' (an inline pointer-size char buffer); the complex codes stay absent.
- `ticket 11 behaviour`: every code has its CPython setter and getter: integers wrap modulo the width through `operator.index`, floats take `__float__` then `__index__` (a float above FLT_MAX becomes inf for 'f'), c_char / c_wchar accept CPython's types with the per-lane texts, c_char_p / c_wchar_p / c_void_p take None, an int address (modulo the pointer width) or their text type, `_objects` keeps the NUL-terminated copy alive (`_KeepBytes` is bytes that carry the copy; CPython shows the bytes), py_object stores a handle of the helper's table and keeps the object in `_objects`; deleting `value` raises TypeError("can't delete attribute").
- `ticket 11 behaviour`: `from_param` follows PyCSimpleType_from_param and the c_char_p / c_wchar_p / c_void_p variants (the cparam repr is a mark on the returned instance, `_cparam`, because the package's callers need an instance); None gives a marked NULL instance; amendment C5: `c_void_p.from_param(bytes)` (and str) is an owned NUL-terminated copy kept alive by the result, tag 'z' ('Z').
- `ticket 11 behaviour`: `__init__` takes at most one positional argument and ignores keywords; `__bool__` looks at every byte of the value; the repr of c_char_p, c_wchar_p and c_void_p shows the address as CPython does; c_char (and c_bool on 3.14+) are their own `__ctype_be__` and `__ctype_le__`; the byte-swapped getters and setters wrap signed integers.

## structure.py

- `imports`: primitive module name; lane.
- `imports`: no __pypy__.
- `class names`: PyPy's Field is the type _ctypes exports as CField on 3.14+.
- `class names`: alias.
- `__module__`: StructOrUnion.__module__.
- `class names`: metaclass name, alias, Structure.__module__ (the StructOrUnion/StructOrUnionMeta middle classes stay in the MROs of Structure and Union: a divergence from CPython that ticket 13, by plan amendment, removes together with the filter in `tests/conformance/ctypes_surface.py`).
- `__module__`: StructOrUnionMeta.__module__.
- `ticket 11`: `CField.__set__` stores through `array._item_cobj` (the field type's own setter for c_char_p / c_wchar_p / c_void_p and the plain codes; a byref result is refused), was `fieldtype.from_param(value)`.

## union.py

- `class names`: metaclass name, alias, Union.__module__.

