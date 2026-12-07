# SPDX-License-Identifier: MIT
# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/dll.py; modified for pyJVM, see PATCHES.md
import _pyjvm_rawffi as _rawffi  # pyJVM: _rawffi is _pyjvm_rawffi (plan 1.5)

from _ctypes._compat import builtinify  # pyJVM: no __pypy__

@builtinify
def dlopen(name, mode=None):  # pyJVM: ticket 14, py_dl_open's default mode RTLD_NOW | RTLD_LOCAL
    # pyJVM: B6, the mode is honoured and the result is an int handle (was: mode ignored, _rawffi.CDLL(name)); POSIX only
    if mode is None:  # pyJVM: ticket 14, same (RTLD_NOW is 2 on Linux)
        mode = 2 | _rawffi.RTLD_LOCAL  # pyJVM: ticket 14, same
    return _rawffi.dlopen(name, mode)


# pyJVM: B6, new helper: the library object that getfunc / getaddressindll are called on, for an int handle
def _lib(handle):
    if isinstance(handle, int):
        return _rawffi.alt.CDLL.fromhandle(handle)
    return handle
