# SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
"""The layout step of PyCStructUnionType_update_stginfo, per lane (plan 1.6, ticket 13).

3.14+ calls the standard library's ctypes._layout.get_layout, as CPython's stgdict.c does.  3.13 has no such module:
its C code lays out the fields itself and sets each field on the class as it goes; _layout313 does the same, and
calls back into the structure module through `hooks` (check_final, mark_final, set_field) at the points 3.13 does.
"""
from _ctypes._lane import V313


def layout(cls, fields, is_struct, base, hooks):
    "Return a StructUnionLayout (fields, size, align, format_spec) for `fields` assigned to `cls`."
    if V313:
        from _ctypes import _layout313
        return _layout313.get_layout(cls, fields, is_struct=is_struct, base=base, _pyjvm_hooks=hooks)
    from ctypes import _layout
    return _layout.get_layout(cls, fields, is_struct=is_struct, base=base)
