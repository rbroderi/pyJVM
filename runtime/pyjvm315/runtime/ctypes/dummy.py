# SPDX-License-Identifier: MIT
# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/dummy.py; modified for pyJVM, see PATCHES.md
from _ctypes.basics import _CData  # pyJVM: for resize
from _ctypes._lane import GE314  # pyJVM: the language lanes

def dummyfunc(*args, **kwargs):
    raise NotImplementedError("non-implemented ctypes function")

def resize(obj, size):  # pyJVM: CPython's _ctypes.resize; the raw block's resize has CPython's minimum-size and not-owned texts
    if not isinstance(obj, _CData):
        if GE314:
            from _ctypes.basics import text_bad_argument  # pyJVM: T1, tp_name ('_ctypes.CArgObject') and None
            raise TypeError("resize() argument 1 must be _ctypes._CData, not %s" % text_bad_argument('resize', obj))  # pyJVM: T1
        raise TypeError("expected ctypes instance")
    import operator
    size = operator.index(size)
    obj._buffer.resize(size)
