# SPDX-License-Identifier: MIT
# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/builtin.py; modified for pyJVM, see PATCHES.md

import _pyjvm_rawffi as _rawffi, sys  # pyJVM: _rawffi is _pyjvm_rawffi (plan 1.5)
from _ctypes._lane import GE314  # pyJVM: the language lanes
from _ctypes.basics import CArgObject, _carg_get  # pyJVM: T1


def _carrier(param):  # pyJVM: T1, c_void_p.from_param of an int is a CArgObject: its carrier holds the address
    return _carg_get(param, '_carg_carrier') if type(param) is CArgObject else param  # pyJVM: T1, internal read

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

def _signed(address):  # pyJVM: ticket 16, the audit events carry the address as a Py_ssize_t
    return address - (sys.maxsize * 2 + 2) if address > sys.maxsize else address

def _string_at_addr(addr, lgt):
    # address here can be almost anything
    import ctypes
    cobj = _carrier(ctypes.c_void_p.from_param(addr))  # pyJVM: T1
    arg = cobj._get_buffer_value()
    sys.audit("ctypes.string_at", _signed(arg), lgt)  # pyJVM: ticket 16, raised before the size is looked at
    if lgt < -1:  # pyJVM: CPython's text (-1 means up to the NUL)
        raise SystemError("Negative size passed to PyBytes_FromStringAndSize")
    return _rawffi.charp2rawstring(arg, lgt)

# pyJVM: B9, set_conversion_mode is removed (CPython's _ctypes has none)

def _wstring_at_addr(addr, lgt):
    import ctypes
    cobj = _carrier(ctypes.c_void_p.from_param(addr))  # pyJVM: T1
    arg = cobj._get_buffer_value()
    sys.audit("ctypes.wstring_at", _signed(arg), lgt)  # pyJVM: ticket 16
    return _rawffi.wcharp2rawunicode(arg, lgt)

if GE314:  # pyJVM: 3.14+ name; a memoryview over raw memory (its format and shape rules are ticket 16's)
    def _memoryview_at_addr(addr, size, readonly):
        sys.audit("ctypes.memoryview_at", _signed(addr), size, int(bool(readonly)))  # pyJVM: ticket 16, raised before the size is looked at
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
