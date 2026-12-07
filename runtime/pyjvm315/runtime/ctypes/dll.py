# SPDX-License-Identifier: MIT
# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/dll.py; modified for pyJVM, see PATCHES.md
import _pyjvm_rawffi as _rawffi  # pyJVM: _rawffi is _pyjvm_rawffi (plan 1.5)

from _ctypes._compat import builtinify  # pyJVM: no __pypy__

@builtinify
def dlopen(name, mode):
    # pyJVM: B6, the mode is honoured and the result is an int handle (was: mode ignored, _rawffi.CDLL(name)); POSIX only
    return _rawffi.dlopen(name, mode)


# pyJVM: B6, new helper: the library object that getfunc / getaddressindll are called on, for an int handle
def _lib(handle):
    if isinstance(handle, int):
        return _rawffi.alt.CDLL.fromhandle(handle)
    return handle
