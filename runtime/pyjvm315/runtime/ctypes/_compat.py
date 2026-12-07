# SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
"""What PyPy's package takes from __pypy__ and _pypy_generic_alias, on pyJVM (plan 1.6, 1.9 B2-B4).
pyJVM defines no __pypy__ module: third-party code that tests for it must not take pyJVM for PyPy."""
from types import GenericAlias
from _pyjvm_rawffi import newmemoryview, write_unraisable

# PEP 688: pyJVM calls a Python class's __buffer__ for memoryview(instance), which is what bufferable enables on PyPy
bufferable = object


def builtinify(f):
    return f
