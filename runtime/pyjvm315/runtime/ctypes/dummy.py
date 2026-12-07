# SPDX-License-Identifier: MIT
# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/dummy.py; modified for pyJVM, see PATCHES.md
def dummyfunc(*args, **kwargs):
    raise NotImplementedError("non-implemented ctypes function")

resize = dummyfunc

