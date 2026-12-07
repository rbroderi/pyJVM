# SPDX-License-Identifier: MIT
# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/builtin.py; modified for pyJVM, see PATCHES.md

import _pyjvm_rawffi as _rawffi, sys  # pyJVM: _rawffi is _pyjvm_rawffi (plan 1.5)
from _ctypes._lane import GE314  # pyJVM: the language lanes
try:
    from _thread import _local as local
except ImportError:
    class local(object):    # no threads
        pass

class ConvMode:
    encoding = 'ascii'
    errors = 'strict'

_memmove_addr = _rawffi.memmove_addr  # pyJVM: the helper's addresses (plan 1.5)
_memset_addr = _rawffi.memset_addr  # pyJVM: same

def _string_at_addr(addr, lgt):
    if lgt < -1:  # pyJVM: CPython's text (-1 means up to the NUL)
        raise SystemError("Negative size passed to PyBytes_FromStringAndSize")
    # address here can be almost anything
    import ctypes
    cobj = ctypes.c_void_p.from_param(addr)
    arg = cobj._get_buffer_value()
    return _rawffi.charp2rawstring(arg, lgt)

# pyJVM: B9, set_conversion_mode is removed (CPython's _ctypes has none)

def _wstring_at_addr(addr, lgt):
    import ctypes
    cobj = ctypes.c_void_p.from_param(addr)
    arg = cobj._get_buffer_value()
    return _rawffi.wcharp2rawunicode(arg, lgt)

if GE314:  # pyJVM: 3.14+ name; a memoryview over raw memory (its format and shape rules are ticket 16's)
    def _memoryview_at_addr(addr, size, readonly):
        if size < 0:  # pyJVM: CPython's text
            raise ValueError("memoryview_at: size is negative (or overflowed): %d" % size)
        view = memoryview(_rawffi.Array('B').fromaddress(addr, size))
        return view.toreadonly() if readonly else view

_err = local()

def get_errno():
    return getattr(_err, "errno", 0)

def set_errno(errno):
    old_errno = get_errno()
    _err.errno = errno
    return old_errno

def get_last_error():
    return getattr(_err, "winerror", 0)

def set_last_error(winerror):
    old_winerror = get_last_error()
    _err.winerror = winerror
    return old_winerror
