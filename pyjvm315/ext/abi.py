# SPDX-License-Identifier: GPL-3.0-or-later
"""``ctypes`` mirrors of the pyJVM extension ABI v0.1 (design D5; ``rust/pyjvm-sys`` is the definition).

Only what the build tool needs to read a library's table: the build tool never gives a library an API table (it calls
the init symbol with a null pointer, in a child interpreter, see ``extract``). ``API_ENTRIES`` lists the entries of
``PjApi`` in ABI order, so ``PjApi``'s size here is the size the runtime and the crate agree on.
"""
from __future__ import annotations

import ctypes

ABI_MAJOR = 0
ABI_MINOR = 1
FLAG_HANDLE_PATH = 1
FIRST_MODULE_EXCEPTION_ID = 4096

PjHandle = ctypes.c_uint64

API_ENTRIES = (
    "err_set", "err_set_os", "err_set_object", "err_occurred", "err_fetch", "err_clear", "handle_dup", "handle_drop",
    "global_new", "global_drop", "none", "bool_new", "int_from_i64", "int_from_u64", "float_new", "str_new", "bytes_new",
    "int_as_i64", "int_as_u64", "float_as_f64", "is_true", "str_as_utf8", "bytes_as", "type_name", "repr_of", "str_of",
    "getattr", "setattr", "call", "len", "getitem_index", "list_new", "list_append", "tuple_new",
)


class PjBuf(ctypes.Structure):
    _fields_ = [("ptr", ctypes.c_void_p), ("len", ctypes.c_size_t), ("cap", ctypes.c_size_t)]


class PjFunctionDef(ctypes.Structure):
    _fields_ = [("name", ctypes.c_void_p), ("signature", ctypes.c_void_p), ("doc", ctypes.c_void_p),
                ("flags", ctypes.c_uint32), ("ptr", ctypes.c_void_p)]


class PjExceptionDef(ctypes.Structure):
    _fields_ = [("name", ctypes.c_void_p), ("base", ctypes.c_uint32), ("doc", ctypes.c_void_p),
                ("id_slot", ctypes.c_void_p)]


class PjModuleDef(ctypes.Structure):
    _fields_ = [("abi_major", ctypes.c_uint32), ("abi_minor", ctypes.c_uint32), ("name", ctypes.c_void_p),
                ("doc", ctypes.c_void_p), ("version", ctypes.c_void_p), ("n_functions", ctypes.c_size_t),
                ("functions", ctypes.c_void_p), ("n_exceptions", ctypes.c_size_t), ("exceptions", ctypes.c_void_p),
                ("free_buf", ctypes.c_void_p)]


class PjApi(ctypes.Structure):
    _fields_ = [("size", ctypes.c_size_t), ("abi_major", ctypes.c_uint32), ("abi_minor", ctypes.c_uint32)] + [
        (name, ctypes.c_void_p) for name in API_ENTRIES]


#: The sizes the runtime's layouts (``ExtAbi``) and the crate's ``size_of`` must also give, in the order the fixture's
#: ``pyjvm_abifix_sizes`` reports them.
SIZES = {"PjApi": ctypes.sizeof(PjApi), "PjModuleDef": ctypes.sizeof(PjModuleDef),
         "PjFunctionDef": ctypes.sizeof(PjFunctionDef), "PjExceptionDef": ctypes.sizeof(PjExceptionDef),
         "PjBuf": ctypes.sizeof(PjBuf)}


def init_symbol(module: str) -> str:
    """The one exported symbol of an extension library."""
    return f"pyjvm_ext_init_{module}"
