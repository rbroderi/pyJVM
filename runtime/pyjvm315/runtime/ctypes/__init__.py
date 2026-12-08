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
    from _ctypes._cfield import CField  # pyJVM: ticket 13
from _ctypes._cfield import buffer_info  # pyJVM: ticket 13, a _ctypes name on 3.13 as well (measured)

from _ctypes._compat import builtinify  # pyJVM: no __pypy__

import os as _os

if _os.name in ("nt", "ce"):
    from _pyjvm_rawffi import FormatError  # pyJVM: _rawffi is _pyjvm_rawffi
    from _pyjvm_rawffi import check_HRESULT as _check_HRESULT_raw  # pyJVM: same; ticket 14, wrapped below

    # pyJVM: ticket 14, region begins: PyErr_SetFromWindowsErr builds OSError(code, text, None, code): the class follows
    # the winerror, and winerror_to_errno maps an HRESULT of FACILITY_WIN32 like its Win32 code (E_ACCESSDENIED is a
    # PermissionError); the runtime's OSError does not strip the facility, so the class and errno come from the code
    @builtinify
    def _check_HRESULT(result):
        err = None
        try:
            return _check_HRESULT_raw(result)
        except OSError as e:
            code = e.winerror
            low = code & 0xFFFF if (code & 0xFFFF0000) == 0x80070000 else code
            mapped = OSError(low, "", None, low)  # the class and errno winerror_to_errno gives
            err = type(mapped)(code, e.strerror, None, code, None)
            err.errno = mapped.errno
            err.args = (mapped.errno, e.strerror, None, code, None)  # OSError's args: (errno, text, None, code, None)
        raise err
    # pyJVM: ticket 14, region ends
    # pyJVM: the Windows names of CPython's _ctypes that PyPy's package lacks
    from _pyjvm_rawffi import LoadLibrary, FreeLibrary, FUNCFLAG_STDCALL, FUNCFLAG_HRESULT
    from _ctypes.basics import COMError

    # pyJVM: ticket 14, region begins: CopyComPointer is callproc.c copy_com_pointer (was PyPy's src[0][0].AddRef)
    def _com_param(obj, index):
        "ConvParam's value as a pointer: (address, the object that keeps it valid)"
        import struct
        from _ctypes.function import CFuncPtr
        keep, value, _ = CFuncPtr._conv_param(None, obj, index)
        if isinstance(value, bytes):  # a bytes value, which a call passes as a char_p: here a c_char_p copy's address
            from ctypes import c_char_p
            keep = c_char_p(value)
            value = keep._to_ffi_param()
        if isinstance(value, int):
            return value & ((1 << (8 * struct.calcsize('P'))) - 1), keep
        if isinstance(value, float):
            return struct.unpack('<Q', struct.pack('<d', value))[0], keep
        return value.buffer, keep  # a structure passed by value: CPython passes its address

    @builtinify
    def CopyComPointer(*args):
        if len(args) != 2:  # PyArg_ParseTuple "OO:CopyComPointer"
            raise TypeError("CopyComPointer() takes exactly 2 arguments (%d given)" % len(args))
        src, dst = args
        from ctypes import c_void_p, c_ulong, WINFUNCTYPE
        psrc, keep_src = _com_param(src, 0)
        pdst, keep_dst = _com_param(dst, 1)
        keep = [keep_src, keep_dst]
        try:
            if not pdst:
                return -2147467261  # E_POINTER
            if psrc:
                vtbl = c_void_p.from_address(psrc).value
                WINFUNCTYPE(c_ulong, c_void_p)(c_void_p.from_address(vtbl + 8).value)(psrc)  # IUnknown::AddRef, slot 1
            c_void_p.from_address(pdst).value = psrc
            return 0
        finally:
            keep.clear()  # the converted parameters live until here
    # pyJVM: ticket 14, region ends

    # pyJVM: 'LoadLibrary = dlopen' removed (LoadLibrary is imported above)
else:  # pyJVM: the POSIX names of CPython's _ctypes
    from _ctypes.dll import dlopen
    from _pyjvm_rawffi import dlclose, dlsym
    if GE314:
        from _pyjvm_rawffi import dllist as _rawffi_dllist

        def dllist(*args, **kwargs):  # pyJVM: ticket 15, a METH_NOARGS function: CPython's argument texts
            if kwargs:
                raise TypeError('_ctypes.dllist() takes no keyword arguments')
            if args:
                raise TypeError('_ctypes.dllist() takes no arguments (%d given)' % len(args))
            return _rawffi_dllist()
        dllist.__module__ = '_ctypes'  # pyJVM: ticket 15

from _pyjvm_rawffi import FUNCFLAG_CDECL, FUNCFLAG_PYTHONAPI  # pyJVM: _rawffi is _pyjvm_rawffi; FUNCFLAG_STDCALL is Windows only
from _pyjvm_rawffi import FUNCFLAG_USE_ERRNO, FUNCFLAG_USE_LASTERROR  # pyJVM: same
from _pyjvm_rawffi import SIZEOF_TIME_T  # pyJVM: same
from _pyjvm_rawffi import sizeof as _rawffi_sizeof  # pyJVM: ticket 14, the C long width for _c_int_arg
CTYPES_MAX_ARGCOUNT = 1024


from _ctypes.builtin import get_errno as _builtin_get_errno  # pyJVM: ticket 14 (ticket 16: the public name below raises the audit event)
if _os.name in ("nt", "ce"):
    from _ctypes.builtin import get_last_error as _builtin_get_last_error  # pyJVM: ticket 14


# pyJVM: ticket 14, region begins: set_errno / set_last_error take a C int (PyArg_ParseTuple "i": its checks and texts)
def _c_int_arg(value):
    import operator
    v = operator.index(value)
    long_max = (1 << (8 * _rawffi_sizeof('l') - 1)) - 1
    if not -long_max - 1 <= v <= long_max:
        raise OverflowError("Python int too large to convert to C long")
    if v > 2147483647:
        raise OverflowError("signed integer is greater than maximum")
    if v < -2147483648:
        raise OverflowError("signed integer is less than minimum")
    return v


@builtinify
def set_errno(value):
    from _ctypes import builtin
    return builtin.set_errno(_c_int_arg(value))


if _os.name in ("nt", "ce"):
    @builtinify
    def set_last_error(value):
        from _ctypes import builtin
        return builtin.set_last_error(_c_int_arg(value))
# pyJVM: ticket 14, region ends

# pyJVM: B9, the darwin block (the _ctypes_cffi import) is removed
import sys as _sys

# pyJVM: ticket 16, region begins: the audit events of the public errno accessors (function.py reads builtin's own on every call)
_set_errno_unaudited = set_errno
def _no_args(name, args):
    if args:
        raise TypeError("_ctypes.%s() takes no arguments (%d given)" % (name, len(args)))

def _one_arg(args):
    if len(args) != 1:
        raise TypeError("function takes exactly 1 argument (%d given)" % len(args))

@builtinify
def get_errno(*args):
    _no_args("get_errno", args)
    _sys.audit("ctypes.get_errno")
    return _builtin_get_errno()

@builtinify
def set_errno(*args):
    _sys.audit("ctypes.set_errno", *args)  # measured: raised first, with the arguments as given
    _one_arg(args)
    return _set_errno_unaudited(args[0])

if _os.name in ("nt", "ce"):
    _set_last_error_unaudited = set_last_error
    @builtinify
    def get_last_error(*args):
        _no_args("get_last_error", args)
        _sys.audit("ctypes.get_last_error")
        return _builtin_get_last_error()

    @builtinify
    def set_last_error(*args):
        _sys.audit("ctypes.set_last_error", *args)
        _one_arg(args)
        return _set_last_error_unaudited(args[0])
# pyJVM: ticket 16, region ends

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
