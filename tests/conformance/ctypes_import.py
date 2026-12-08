"""N6 ticket 10: `import ctypes` and its helper modules, compared with the host CPython of the lane (3.13, 3.14, 3.15)."""
import os
import struct
import sys
import warnings

import ctypes
import ctypes.util
import ctypes._endian
if os.name == "nt":
    import ctypes.wintypes

print("imported", ctypes.__name__, ctypes.util.__name__, ctypes._endian.__name__, "ctypes.wintypes" in sys.modules)

CODES = {"c_byte": "b", "c_ubyte": "B", "c_short": "h", "c_ushort": "H", "c_int": "i", "c_uint": "I", "c_long": "l",
         "c_ulong": "L", "c_longlong": "q", "c_ulonglong": "Q", "c_float": "f", "c_double": "d", "c_char": "c",
         "c_bool": "?", "c_size_t": "N", "c_ssize_t": "n", "c_void_p": "P", "c_char_p": "P", "c_wchar_p": "P",
         "c_int8": "b", "c_uint8": "B", "c_int16": "h", "c_uint16": "H", "c_int32": "i", "c_uint32": "I", "c_int64": "q",
         "c_uint64": "Q", "c_voidp": "P", "c_time_t": "q"}
for name, code in sorted(CODES.items()):
    cls = getattr(ctypes, name, None)
    if cls is None:
        print("size", name, "absent")
        continue
    # comparisons only: the raw sizes of c_long, c_ulong and c_longdouble differ between ABIs (plan 2.2)
    print("size", name, ctypes.sizeof(cls) == struct.calcsize(code), ctypes.alignment(cls) == struct.calcsize(code))
print("size c_wchar", ctypes.sizeof(ctypes.c_wchar) == (2 if os.name == "nt" else 4))
print("size c_longdouble", ctypes.sizeof(ctypes.c_longdouble) >= ctypes.sizeof(ctypes.c_double),
      ctypes.sizeof(ctypes.c_longdouble) == ctypes.sizeof(ctypes.c_double) if os.name == "nt" else "posix")
print("size c_time_t", ctypes.sizeof(ctypes.c_time_t) == ctypes.SIZEOF_TIME_T if hasattr(ctypes, "c_time_t") else "absent")

for mod in (ctypes, sys.modules["_ctypes"]):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        value = getattr(mod, "__version__", "absent")
    print("version", mod.__name__, value, [(w.category.__name__, str(w.message)) for w in caught])

print("pythonapi", type(ctypes.pythonapi).__name__, type(ctypes.cdll).__name__, type(ctypes.pydll).__name__)
print("loaders", type(ctypes.cdll).__name__, type(ctypes.pydll).__name__, os.name == "nt" and type(ctypes.windll).__name__)
print("modes", ctypes.DEFAULT_MODE, ctypes.RTLD_LOCAL, ctypes.RTLD_GLOBAL)
print("endian", ctypes.BigEndianStructure.__name__, ctypes.LittleEndianStructure.__name__,
      ctypes.c_int.__ctype_be__.__name__ if hasattr(ctypes.c_int, "__ctype_be__") else "none")
print("util", callable(ctypes.util.find_library))
if os.name == "nt":
    print("wintypes", ctypes.wintypes.DWORD.__name__, ctypes.sizeof(ctypes.wintypes.DWORD), ctypes.sizeof(ctypes.wintypes.HANDLE))
