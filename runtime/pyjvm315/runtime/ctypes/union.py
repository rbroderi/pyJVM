# SPDX-License-Identifier: MIT
# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/union.py; modified for pyJVM, see PATCHES.md
# pyJVM: ticket 13, region begins: every line from here to "region ends" is rewritten: UnionType derives from
# CType_Type and Union from _CData (CPython's MROs); the methods are structure.py's, with is_struct false.
from _ctypes import structure as _s
from _ctypes.basics import _CData, CType_Type


class UnionType(CType_Type):
    "metatype for the Union Objects"
    __module__ = '_ctypes'

    def __new__(meta, name, bases, namespace, **kwds):
        return _s._meta_new(meta, name, bases, namespace, **kwds)

    def __setattr__(cls, name, value):
        _s._meta_setattr(cls, name, value, False)

    from_address = _s._from_address
    _sizeofinstances = _s._sizeofinstances
    _alignmentofinstances = _s._alignmentofinstances
    _is_abstract = _s._is_abstract
    _CData_output = _s._CData_output
    _CData_retval = _s._CData_retval
    _getformat = _s._getformat
    _has_pointer = _s._has_pointer


class Union(_CData, metaclass=UnionType):
    "Union base class"
    __module__ = '_ctypes'

    def __new__(cls, *args, **kwds):
        return _s._su_new(cls)

    __init__ = _s._su_init
    _init_no_arg_ = _s._su_init
    _get_buffer_for_param = _s._get_buffer_for_param
    _get_buffer_value = _s._get_buffer_value
    _copy_to = _s._copy_to
    _to_ffi_param = _s._to_ffi_param
    __buffer__ = _s._buffer
# pyJVM: ticket 13, region ends
