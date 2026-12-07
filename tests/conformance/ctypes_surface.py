"""N6 ticket 10: the surface of the _ctypes package, compared with the host CPython of the lane (3.13, 3.14, 3.15).
Only names this ticket provides are listed; their presence per lane and OS, __module__, the metaclasses and MROs of Array,
_Pointer, _SimpleCData and CFuncPtr, and the constants."""
import _ctypes
import os

NAMES = """
ArgumentError Array CField CFuncPtr COMError CTYPES_MAX_ARGCOUNT CopyComPointer FUNCFLAG_CDECL FUNCFLAG_HRESULT
FUNCFLAG_PYTHONAPI FUNCFLAG_STDCALL FUNCFLAG_USE_ERRNO FUNCFLAG_USE_LASTERROR FormatError FreeLibrary LoadLibrary POINTER
RTLD_GLOBAL RTLD_LOCAL SIZEOF_TIME_T Structure Union _Pointer _SimpleCData _cast_addr _check_HRESULT _memmove_addr
_memoryview_at_addr _memset_addr _pointer_type_cache _string_at_addr _unpickle _wstring_at_addr addressof alignment byref
call_function dlclose dllist dlopen dlsym get_errno get_last_error resize set_errno set_last_error sizeof
""".split()
import sys
if sys.version_info < (3, 14):
    NAMES.append("pointer")   # from 3.14 on the name is the submodule of pyJVM's package (a difference listed in PATCHES.md: the submodules are attributes of _ctypes)

have = set(dir(_ctypes))
print("os", os.name)
for name in NAMES:
    print("name", name, name in have)

print("package", repr(_ctypes.__package__), _ctypes.__name__)

CLASSES = ["ArgumentError", "Array", "CFuncPtr", "Structure", "Union", "_Pointer", "_SimpleCData"]
if "CField" in have:
    CLASSES.append("CField")
if "COMError" in have:
    CLASSES.append("COMError")
for name in CLASSES:
    cls = getattr(_ctypes, name)
    meta = type(cls)
    print("class", name, cls.__module__, cls.__name__, cls.__qualname__, meta.__name__, meta.__module__)

# The MROs of Structure and Union and of their metaclasses are not printed: PyPy's StructOrUnion and StructOrUnionMeta
# middle classes are a real divergence from CPython. Ticket 13 (plan amendment) removes this filter.
for name in ("Array", "_Pointer", "_SimpleCData", "CFuncPtr"):
    cls = getattr(_ctypes, name)
    print("mro", name, [c.__name__ for c in cls.__mro__])
    # pyJVM's __mro__ of a metaclass omits `type` (plan runtime gap G9, a real divergence): ticket 13 (plan amendment)
    # removes this filter.
    print("metamro", name, [c.__name__ for c in type(cls).__mro__ if c is not type])
    print("bases", name, [c.__name__ for c in cls.__bases__])

for name in ("CTYPES_MAX_ARGCOUNT", "FUNCFLAG_CDECL", "FUNCFLAG_PYTHONAPI", "FUNCFLAG_USE_ERRNO", "FUNCFLAG_USE_LASTERROR",
             "FUNCFLAG_STDCALL", "FUNCFLAG_HRESULT", "RTLD_GLOBAL", "RTLD_LOCAL", "SIZEOF_TIME_T"):
    print("const", name, getattr(_ctypes, name, "absent"))

print("errno", _ctypes.get_errno(), _ctypes.set_errno(5), _ctypes.get_errno())
_ctypes.set_errno(0)
