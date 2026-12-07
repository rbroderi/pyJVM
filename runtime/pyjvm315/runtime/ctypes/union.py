# SPDX-License-Identifier: MIT
# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/union.py; modified for pyJVM, see PATCHES.md
from _ctypes import structure

class UnionType(structure.StructOrUnionMeta):  # pyJVM: CPython's metaclass name (alias UnionMeta below)
    __module__ = '_ctypes'  # pyJVM: __module__ as CPython's _ctypes types report it
    _is_union = True

UnionMeta = UnionType  # pyJVM: the in-package name

class Union(structure.StructOrUnion, metaclass=UnionMeta):
    __module__ = '_ctypes'  # pyJVM: __module__ as CPython's _ctypes types report it
