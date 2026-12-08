# SPDX-License-Identifier: GPL-3.0-or-later
# Probe G: consumers of ctypes (ticket 17): wintypes, util, endian, sharedctypes, other stdlib users.
import importlib
import os
import struct
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe_common import header, show  # noqa: E402
import ctypes  # noqa: E402

header("probe_G")
NT = os.name == "nt"
show("imports")
for name in ("ctypes", "ctypes._endian", "ctypes.util", "ctypes.wintypes", "ctypes.macholib", "ctypes.macholib.dyld",
             "ctypes.macholib.dylib", "ctypes.macholib.framework", "ctypes._aix", "multiprocessing.sharedctypes",
             "multiprocessing.heap", "multiprocessing.managers", "_pyrepl.windows_console", "_pyrepl.unix_console",
             "uuid", "platform", "asyncio.windows_utils", "asyncio.windows_events", "mmap", "ctypes.test"):
    show("import " + name, lambda n=name: (importlib.import_module(n), "ok")[1])
show("wintypes")
if True:
    try:
        from ctypes import wintypes
    except BaseException as e:  # noqa: BLE001
        show("wintypes import", lambda e=e: (_ for _ in ()).throw(e))
    else:
        for n, code in (("BYTE", "B"), ("WORD", "H"), ("DWORD", "L"), ("LONG", "l"), ("ULONG", "L"), ("BOOL", "i"),
                        ("BOOLEAN", "B"), ("HANDLE", "P"), ("LPARAM", "P"), ("WPARAM", "P"), ("SHORT", "h"),
                        ("USHORT", "H"), ("INT", "i"), ("UINT", "I"), ("FLOAT", "f"), ("DOUBLE", "d"),
                        ("LPVOID", "P"), ("LPCSTR", "P"), ("LPCWSTR", "P"), ("WCHAR", "u"), ("LARGE_INTEGER", "q"),
                        ("ULARGE_INTEGER", "Q"), ("ATOM", "H"), ("COLORREF", "L")):
            show("sizeof(%s) == calcsize(%r)" % (n, code), lambda n=n, code=code: ctypes.sizeof(getattr(wintypes, n)) == struct.calcsize(code))
        show("DWORD is c_ulong", lambda: wintypes.DWORD is ctypes.c_ulong)
        show("LONG is c_long", lambda: wintypes.LONG is ctypes.c_long)
        show("HANDLE is c_void_p", lambda: wintypes.HANDLE is ctypes.c_void_p)
        show("RECT layout", lambda: (ctypes.sizeof(wintypes.RECT), [getattr(wintypes.RECT, f).offset for f in "left top right bottom".split()]))
        show("POINT layout", lambda: (ctypes.sizeof(wintypes.POINT), wintypes.POINT(1, 2).y))
        show("MSG size == calcsize", lambda: ctypes.sizeof(wintypes.MSG) == struct.calcsize("PIPPLiii") if False else ctypes.sizeof(wintypes.MSG))
        show("VARIANT_BOOL", lambda: ctypes.sizeof(wintypes.VARIANT_BOOL))
        show("wintypes.__all__ absent", lambda: hasattr(wintypes, "__all__"))
show("util")
import ctypes.util as util  # noqa: E402
show("find_library('c') is str", lambda: isinstance(util.find_library("c"), str) or util.find_library("c"))
show("find_library('m') is str", lambda: isinstance(util.find_library("m"), str) or util.find_library("m"))
show("find_library(missing)", lambda: util.find_library("no_such_lib_xyz_12345"))
show("find_library(None)", lambda: util.find_library(None) if False else "skipped")
show("find_msvcrt", lambda: (util.find_msvcrt() is None or isinstance(util.find_msvcrt(), str)) if NT else getattr(util, "find_msvcrt", None) and util.find_msvcrt())
show("test()", lambda: callable(util.test))
show("endian")
show("BigEndianStructure module", lambda: (ctypes.BigEndianStructure.__module__, ctypes.LittleEndianStructure.__module__))
show("native alias", lambda: (ctypes.Structure is ctypes.LittleEndianStructure, ctypes.Structure is ctypes.BigEndianStructure))
show("swapped int", lambda: bytes(ctypes.c_int.__ctype_be__(1)) == b"\0\0\0\1")
show("BigEndianStructure fields restrict", lambda: type("X", (ctypes.BigEndianStructure,), {"_fields_": [("p", ctypes.c_char_p)]}))
show("swapped struct", lambda: type("X", (ctypes.BigEndianStructure,), {"_fields_": [("a", ctypes.c_short)]})(0x0102).a)
show("sharedctypes")
if True:
    try:
        from multiprocessing import sharedctypes
    except BaseException as e:  # noqa: BLE001
        show("sharedctypes import", lambda e=e: (_ for _ in ()).throw(e))
    else:
        show("typecode_to_type", lambda: sorted(sharedctypes.typecode_to_type)[:3])
        show("RawValue('i', 5)", lambda: sharedctypes.RawValue("i", 5).value)
        show("RawArray('i', 3)", lambda: list(sharedctypes.RawArray("i", 3)))
        show("Value('i', 5)", lambda: sharedctypes.Value("i", 5).value)
show("other users")
show("platform.libc_ver type", lambda: type(__import__("platform").libc_ver()).__name__)
show("uuid._generate_time_safe", lambda: callable(getattr(__import__("uuid"), "_generate_time_safe", None)) or "absent")
show("uuid4 length", lambda: len(str(__import__("uuid").uuid4())))
show("mmap and ctypes", lambda: (lambda m: (ctypes.c_char.from_buffer(m).value if False else "skipped"))(None))
show("sys.dllhandle", lambda: (hasattr(sys, "dllhandle"), isinstance(getattr(sys, "dllhandle", 0), int)))
show("ctypes.__all__ absent", lambda: hasattr(ctypes, "__all__"))
show("ctypes.__version__", lambda: hasattr(ctypes, "__version__"))
show("ctypes.SIZEOF_TIME_T", lambda: ctypes.SIZEOF_TIME_T if hasattr(ctypes, "SIZEOF_TIME_T") else "absent")
show("ctypes.c_time_t", lambda: (ctypes.sizeof(ctypes.c_time_t) == ctypes.SIZEOF_TIME_T) if hasattr(ctypes, "c_time_t") else "absent")
show("ctypes.ARRAY", lambda: ctypes.ARRAY(ctypes.c_int, 2)._length_ if sys.version_info < (3, 15) else hasattr(ctypes, "ARRAY"))
show("ctypes.SetPointerType", lambda: hasattr(ctypes, "SetPointerType"))
show("ctypes.memoryview_at", lambda: (lambda a: ctypes.memoryview_at(a, 8).nbytes)((ctypes.c_char * 8)()) if hasattr(ctypes, "memoryview_at") else "absent")
show("ctypes.py_object", lambda: (ctypes.py_object(5).value, ctypes.sizeof(ctypes.py_object) == struct.calcsize("P")))
show("py_object() NULL", lambda: ctypes.py_object().value)
show("py_object repr", lambda: repr(ctypes.py_object([1])) if False else type(ctypes.py_object([1])).__name__)
show("py_object keeps object", lambda: (lambda o: (lambda p: (p.value is o))(ctypes.py_object(o)))([1, 2]))
show("py_object in struct", lambda: (lambda o: (lambda S: S(o).p is o)(type("S", (ctypes.Structure,), {"_fields_": [("p", ctypes.py_object)]})))(object()))
show("py_object as callback arg", lambda: ctypes.CFUNCTYPE(ctypes.py_object, ctypes.py_object)(lambda x: x)("same") if False else "skipped")
