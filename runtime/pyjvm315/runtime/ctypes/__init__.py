# SPDX-License-Identifier: MIT
# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/__init__.py; modified for pyJVM, see PATCHES.md
from _ctypes._lane import V313, GE314, GE315  # pyJVM: the language lanes (plan 1.6)
from _ctypes.dummy import resize
# pyJVM: _CData is not a _ctypes name, COMError is imported below on Windows only
from _ctypes.basics import sizeof, alignment, byref, addressof,\
     ArgumentError, _unpickle
from _ctypes.primitive import _SimpleCData
from _ctypes.pointer import _Pointer, _cast_addr
if V313:  # pyJVM: POINTER, pointer and _pointer_type_cache are _ctypes names on 3.13 only
    from _ctypes.pointer import POINTER, pointer, _pointer_type_cache
from _ctypes.function import CFuncPtr, call_function
# pyJVM: dlopen is imported below, on POSIX only
from _ctypes.structure import Structure
from _ctypes.array import Array
from _ctypes.builtin import (
    _memmove_addr, _memset_addr,
    _string_at_addr, _wstring_at_addr)  # pyJVM: B9, set_conversion_mode is not exported
if GE314:  # pyJVM: 3.14+ name
    from _ctypes.builtin import _memoryview_at_addr
from _ctypes.union import Union
if GE314:  # pyJVM: CField is a _ctypes name on 3.14+
    from _ctypes.structure import CField

from _ctypes._compat import builtinify  # pyJVM: no __pypy__

import os as _os

if _os.name in ("nt", "ce"):
    from _pyjvm_rawffi import FormatError  # pyJVM: _rawffi is _pyjvm_rawffi
    from _pyjvm_rawffi import check_HRESULT as _check_HRESULT  # pyJVM: same
    # pyJVM: the Windows names of CPython's _ctypes that PyPy's package lacks
    from _pyjvm_rawffi import LoadLibrary, FreeLibrary, FUNCFLAG_STDCALL, FUNCFLAG_HRESULT
    from _ctypes.basics import COMError

    @builtinify
    def CopyComPointer(src, dst):
        from ctypes import c_void_p, cast
        if src:
            hr = src[0][0].AddRef(src)
            if hr & 0x80000000:
                return hr
        dst[0] = cast(src, c_void_p).value
        return 0

    # pyJVM: 'LoadLibrary = dlopen' removed (LoadLibrary is imported above)
else:  # pyJVM: the POSIX names of CPython's _ctypes
    from _ctypes.dll import dlopen
    from _pyjvm_rawffi import dlclose, dlsym
    if GE314:
        from _pyjvm_rawffi import dllist

from _pyjvm_rawffi import FUNCFLAG_CDECL, FUNCFLAG_PYTHONAPI  # pyJVM: _rawffi is _pyjvm_rawffi; FUNCFLAG_STDCALL is Windows only
from _pyjvm_rawffi import FUNCFLAG_USE_ERRNO, FUNCFLAG_USE_LASTERROR  # pyJVM: same
from _pyjvm_rawffi import SIZEOF_TIME_T  # pyJVM: same
CTYPES_MAX_ARGCOUNT = 1024


from _ctypes.builtin import get_errno, set_errno
if _os.name in ("nt", "ce"):
    from _ctypes.builtin import get_last_error, set_last_error

# pyJVM: B9, the darwin block (the _ctypes_cffi import) is removed
import sys as _sys

del builtinify

# pyJVM: __version__ is an attribute on 3.13 and 3.14 and a deprecated module attribute on 3.15 (plan 0.1)
if GE315:
    def __getattr__(name):
        if name == '__version__':
            import warnings
            warnings.warn("'__version__' is deprecated and slated for removal in Python 3.20", DeprecationWarning, stacklevel=2)
            return '1.1.0'
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
else:
    __version__ = '1.1.0'
from _pyjvm_rawffi import RTLD_LOCAL, RTLD_GLOBAL  # pyJVM: 0 and 0 on Windows, libc's values on Linux (was 0 and 256)
# pyJVM: B9, PyObj_FromPtr is removed (plan 1.5: absent)
