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

## builtin.py

- `imports`: primitive module name; lane.
- `intrinsics`: real addresses from the helper.
- `B9 removals`: set_conversion_mode is not exported.
- `intrinsics`: _memoryview_at_addr exists on 3.14+; Lib/ctypes/__init__.py wraps it with PYFUNCTYPE at import.

## dll.py

- `imports`: imports.
- `B6 int handles`: dlopen returns an int; _lib.

## dummy.py

- header lines only.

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

## primitive.py

- `imports`: primitive module name.
- `imports`: lane import.
- `behaviour patch`: an unknown `_type_` code raises AttributeError (a 1-character code on every lane, any string code on 3.15) instead of PyPy's ValueError, because Lib/ctypes/__init__.py on 3.14+ wraps the complex types (`c_float_complex`, ... with codes 'F', 'D', 'G' or 'Zf', 'Zd', 'Zg') in `try ... except AttributeError`; the complex types stay absent, and the error text is ticket 11's. This is the one place where a row changes behaviour, not names.
- `class names`: metaclass name.
- `class names`: alias and _SimpleCData.__module__.

## structure.py

- `imports`: primitive module name; lane.
- `imports`: no __pypy__.
- `class names`: PyPy's Field is the type _ctypes exports as CField on 3.14+.
- `class names`: alias.
- `__module__`: StructOrUnion.__module__.
- `class names`: metaclass name, alias, Structure.__module__ (the StructOrUnion/StructOrUnionMeta middle classes stay in the MROs of Structure and Union: a divergence from CPython that ticket 13, by plan amendment, removes together with the filter in `tests/conformance/ctypes_surface.py`).
- `__module__`: StructOrUnionMeta.__module__.

## union.py

- `class names`: metaclass name, alias, Union.__module__.

