"""N6 ticket 17: the stdlib modules that consume ctypes, compared with the host CPython of the lane (3.13, 3.14, 3.15).
ctypes.util (find_library, find_msvcrt), ctypes.wintypes, ctypes._endian, ctypes._layout (3.14+), ctypes._aix and
ctypes.macholib.* (import and their pure-string helpers), _pyrepl._minimal_curses (what importing it does on this OS)
and uuid. Library names, paths
and addresses are never printed; only whether a lookup found something."""
import ctypes
import importlib
import os
import struct
import sys

GE314 = sys.version_info >= (3, 14)
print("os", os.name)


def show(label, fn):
    try:
        r = fn()
    except BaseException as exc:
        r = "!%s: %s" % (type(exc).__name__, exc)
    print(label, "\t", r, flush=True)


def tryimport(name):
    try:
        importlib.import_module(name)
    except BaseException as exc:
        return "!%s" % type(exc).__name__
    return "ok"


# ---- ctypes.util ----------------------------------------------------------------------------------------------------
import ctypes.util as util

show("util public", lambda: sorted(n for n in ("find_library", "find_msvcrt", "test") if hasattr(util, n)))
if os.name != "nt":
    show("util find_library('c') found", lambda: isinstance(util.find_library("c"), str))
    show("util find_library('m') found", lambda: isinstance(util.find_library("m"), str))
show("util find_library(missing)", lambda: util.find_library("pyjvm_no_such_library_zz"))
if os.name == "nt":
    # find_msvcrt reads the compiler version out of sys.version. pyJVM's sys.version has no "MSC v." part (a pyJVM gap: the
    # version then reads as 6 and find_msvcrt()/find_library("c") give 'msvcrt.dll' where CPython gives None), so each row pins it
    def with_version(version, fn):
        saved = sys.version
        sys.version = version
        try:
            return fn()
        finally:
            sys.version = saved

    show("util find_msvcrt (MSC v.1951)", lambda: with_version("3.13.0 [MSC v.1951 64 bit (AMD64)]", util.find_msvcrt))
    show("util find_msvcrt (MSC v.1500)", lambda: with_version("3.13.0 [MSC v.1500 64 bit (AMD64)]", util.find_msvcrt))
    show("util find_msvcrt (MSC v.1200)", lambda: with_version("2.7.0 [MSC v.1200 32 bit (Intel)]", util.find_msvcrt))
    show("util find_msvcrt (no MSC)", lambda: with_version("3.13.0 [Clang]", util.find_msvcrt))
    show("util find_library('c') (MSC v.1500)", lambda: with_version("3.13.0 [MSC v.1500 64 bit (AMD64)]", lambda: util.find_library("c")))
    show("util find_library('m') (MSC v.1951)", lambda: with_version("3.13.0 [MSC v.1951 64 bit (AMD64)]", lambda: util.find_library("m")))
    show("util find_library('kernel32') found", lambda: os.path.isfile(util.find_library("kernel32")))
    show("util find_library('kernel32.dll') found", lambda: os.path.isfile(util.find_library("kernel32.dll")))
    show("util loads what it finds", lambda: type(ctypes.WinDLL(util.find_library("kernel32"))).__name__)
else:
    show("util find_msvcrt present", lambda: hasattr(util, "find_msvcrt"))
    show("util find_library('c') loads", lambda: type(ctypes.CDLL(util.find_library("c"))).__name__)
    show("util find_library('c') strlen", lambda: ctypes.CDLL(util.find_library("c")).strlen(b"abcd"))

# ---- ctypes.wintypes ------------------------------------------------------------------------------------------------
show("wintypes import", lambda: tryimport("ctypes.wintypes"))
import ctypes.wintypes as wt

show("wintypes BYTE/WORD/DWORD", lambda: (ctypes.sizeof(wt.BYTE) == 1, ctypes.sizeof(wt.WORD) == struct.calcsize("H"),
                                          ctypes.sizeof(wt.DWORD) == struct.calcsize("L")))
show("wintypes LONG/ULONG/BOOL", lambda: (ctypes.sizeof(wt.LONG) == struct.calcsize("l"), ctypes.sizeof(wt.ULONG) == struct.calcsize("L"),
                                          ctypes.sizeof(wt.BOOL) == struct.calcsize("l")))
show("wintypes HANDLE/WPARAM/LPARAM/LPVOID", lambda: (ctypes.sizeof(wt.HANDLE) == struct.calcsize("P"), ctypes.sizeof(wt.WPARAM) == struct.calcsize("P"),
                                                      ctypes.sizeof(wt.LPARAM) == struct.calcsize("P"), ctypes.sizeof(wt.LPVOID) == struct.calcsize("P")))
show("wintypes bases", lambda: (wt.DWORD.__mro__[1].__name__, wt.HANDLE.__mro__[1].__name__, wt.VARIANT_BOOL.__mro__[1].__name__,
                                wt.BOOLEAN.__mro__[1].__name__, wt.WCHAR.__mro__[1].__name__))
show("wintypes aliases", lambda: (wt.UINT is ctypes.c_uint, wt.INT is ctypes.c_int, wt.LPCSTR is wt.LPSTR, wt.LPCWSTR is wt.LPWSTR,
                                  wt.HWND is wt.HANDLE, wt.ATOM is wt.WORD, wt.LANGID is wt.WORD, wt.LCID is wt.DWORD))
show("wintypes VARIANT_BOOL repr", lambda: (repr(wt.VARIANT_BOOL(1)), wt.VARIANT_BOOL(-1).value))
show("wintypes RECT", lambda: (ctypes.sizeof(wt.RECT), [f[0] for f in wt.RECT._fields_], wt.RECT(1, 2, 3, 4).right, wt.RECT is wt.RECTL))
show("wintypes POINT/SIZE", lambda: (ctypes.sizeof(wt.POINT), wt.POINT(3, 4).y, ctypes.sizeof(wt.SIZE), wt.SIZE is wt.SIZEL, wt.POINT is wt.POINTL))
show("wintypes MSG fields", lambda: [f[0] for f in wt.MSG._fields_])
show("wintypes FILETIME", lambda: ([f[0] for f in wt.FILETIME._fields_], ctypes.sizeof(wt.FILETIME) == 2 * struct.calcsize("L")))
show("wintypes WIN32_FIND_DATAA", lambda: ([f[0] for f in wt.WIN32_FIND_DATAA._fields_], ctypes.sizeof(wt.WIN32_FIND_DATAA) > 300))
show("wintypes pointer types", lambda: (wt.PBOOL._type_ is wt.BOOL, wt.LPDWORD._type_ is wt.DWORD, wt.PRECT._type_ is wt.RECT,
                                         wt.LPRECT._type_ is wt.RECT, wt.PHANDLE._type_ is wt.HANDLE))
show("wintypes value round trip", lambda: (wt.DWORD(2**32 + 5).value, wt.WORD(-1).value, wt.BOOL(7).value, wt.WCHAR("x").value))
show("wintypes _type_ codes", lambda: (wt.BYTE._type_, wt.WORD._type_, wt.DWORD._type_ == ctypes.c_ulong._type_, wt.WCHAR._type_))
show("wintypes __all__ absent", lambda: hasattr(wt, "__all__"))

# ---- ctypes._endian -------------------------------------------------------------------------------------------------
import ctypes._endian as endian

show("endian names", lambda: sorted(n for n in ("_swapped_meta", "_swapped_union_meta", "is_little_endian") if hasattr(endian, n)))
show("endian c_int be/le exist", lambda: (hasattr(ctypes.c_int, "__ctype_be__"), hasattr(ctypes.c_int, "__ctype_le__")))
show("endian c_int be/le identity", lambda: (ctypes.c_int.__ctype_be__ is ctypes.c_int, ctypes.c_int.__ctype_le__ is ctypes.c_int,
                                             ctypes.c_int.__ctype_be__ is ctypes.c_int.__ctype_le__))
show("endian c_int be/le names", lambda: (ctypes.c_int.__ctype_be__.__name__, ctypes.c_int.__ctype_le__.__name__))
show("endian c_int be/le bytes", lambda: (bytes(ctypes.c_int.__ctype_be__(0x01020304)).hex(), bytes(ctypes.c_int.__ctype_le__(0x01020304)).hex(),
                                          bytes(ctypes.c_int(0x01020304)).hex()))
show("endian be/le value", lambda: (ctypes.c_int.__ctype_be__(0x01020304).value, ctypes.c_int.__ctype_le__(0x01020304).value))
show("endian structure bases", lambda: (ctypes.BigEndianStructure.__mro__[1].__name__, ctypes.LittleEndianStructure.__mro__[1].__name__))


class BE(ctypes.BigEndianStructure):
    _fields_ = [("a", ctypes.c_int), ("b", ctypes.c_short), ("c", ctypes.c_double)]


class LE(ctypes.LittleEndianStructure):
    _fields_ = [("a", ctypes.c_int), ("b", ctypes.c_short), ("c", ctypes.c_double)]


class BEUnion(ctypes.BigEndianUnion):
    _fields_ = [("i", ctypes.c_uint), ("b", ctypes.c_ubyte * 4)]


class LEUnion(ctypes.LittleEndianUnion):
    _fields_ = [("i", ctypes.c_uint), ("b", ctypes.c_ubyte * 4)]


show("endian BE bytes", lambda: bytes(BE(0x01020304, 0x0506, 1.0)).hex())
show("endian LE bytes", lambda: bytes(LE(0x01020304, 0x0506, 1.0)).hex())
show("endian BE read back", lambda: (BE(0x01020304, 0x0506, 1.5).a, BE(0x01020304, 0x0506, 1.5).b, BE(0x01020304, 0x0506, 1.5).c))
show("endian BE from_buffer_copy", lambda: BE.from_buffer_copy(bytes.fromhex("01020304" "0506" "0000" "3ff8000000000000")).c)
show("endian sizes", lambda: (ctypes.sizeof(BE), ctypes.sizeof(LE), ctypes.sizeof(BE) == ctypes.sizeof(LE)))
show("endian union BE", lambda: (BEUnion(0x01020304).b[:], LEUnion(0x01020304).b[:]))
show("endian union set", lambda: (lambda u: (u.b.__setitem__(0, 1), u.i)[1])(BEUnion(0)))
show("endian field type BE", lambda: (BE.a.size, BE.b.offset, BE.c.offset))
show("endian metaclass names", lambda: (type(BE).__name__, type(BEUnion).__name__, type(LE).__name__))
show("endian _fields_ final", lambda: setattr(BE, "_fields_", []))
show("endian bad field", lambda: type("Bad", (ctypes.BigEndianStructure,), {"_fields_": [("x", object)]}))
show("endian nested BE ok", lambda: bytes(type("N", (ctypes.BigEndianStructure,), {"_fields_": [("i", BE)]})()).hex() == "00" * ctypes.sizeof(BE))
show("endian nested native refused", lambda: type("N2", (ctypes.BigEndianStructure,), {"_fields_": [("i", ctypes.Structure)]}))
show("endian array of swapped", lambda: bytes((ctypes.c_int.__ctype_be__ * 2)(1, 2)).hex())
show("endian simple ctype be/le", lambda: (bytes(ctypes.c_int.__ctype_be__(1)).hex(), bytes(ctypes.c_int.__ctype_le__(1)).hex()))
show("endian double be", lambda: bytes(ctypes.c_double.__ctype_be__(1.0)).hex())
show("endian char", lambda: (hasattr(ctypes.c_char, "__ctype_be__"), hasattr(ctypes.c_int, "__ctype_be__")))
show("endian pack", lambda: bytes(type("P", (ctypes.BigEndianStructure,), {"_pack_": 1, "_fields_": [("a", ctypes.c_char), ("b", ctypes.c_int)]})(b"x", 1)).hex())
show("endian bitfield BE", lambda: bytes(type("BF", (ctypes.BigEndianStructure,), {"_fields_": [("a", ctypes.c_uint, 4), ("b", ctypes.c_uint, 12)]})(1, 2)).hex())

# ---- ctypes._layout (3.14+; 3.13 has the layout in C) ---------------------------------------------------------------
show("layout import", lambda: tryimport("ctypes._layout"))
if GE314:
    import ctypes._layout as layout
    show("layout names", lambda: sorted(n for n in ("get_layout", "round_down", "round_up") if hasattr(layout, n)))
    show("layout round_up/down", lambda: (layout.round_up(5, 4), layout.round_down(5, 4), layout.round_up(8, 4)))
    show("layout used", lambda: ctypes.sizeof(type("L1", (ctypes.Structure,), {"_fields_": [("a", ctypes.c_char), ("b", ctypes.c_int)]})))

    class LM(ctypes.Structure):
        _layout_ = "ms"
        _fields_ = [("a", ctypes.c_char), ("b", ctypes.c_int), ("c", ctypes.c_short, 3)]

    show("layout ms", lambda: (ctypes.sizeof(LM), LM.b.offset, LM.c.offset))
    show("layout bad", lambda: type("LB", (ctypes.Structure,), {"_layout_": "zz", "_fields_": []}))
    show("layout gcc-sysv", lambda: ctypes.sizeof(type("LG", (ctypes.Structure,), {"_layout_": "gcc-sysv", "_fields_": [("a", ctypes.c_char), ("b", ctypes.c_int)]})))

# ---- ctypes._aix and ctypes.macholib --------------------------------------------------------------------------------
show("aix import", lambda: tryimport("ctypes._aix"))
show("aix names", lambda: sorted(n for n in ("get_ld_header", "get_ld_header_info", "get_libpaths", "find_shared", "find_member")
                                 if hasattr(importlib.import_module("ctypes._aix"), n)))
show("aix get_libpaths", lambda: type(importlib.import_module("ctypes._aix").get_libpaths).__name__)
show("aix find_shared missing", lambda: importlib.import_module("ctypes._aix").find_shared(["/nonexistent"], "zz"))
show("macholib import", lambda: (tryimport("ctypes.macholib"), tryimport("ctypes.macholib.dyld"), tryimport("ctypes.macholib.dylib"),
                                 tryimport("ctypes.macholib.framework")))
show("macholib dylib_info", lambda: importlib.import_module("ctypes.macholib.dylib").dylib_info("/usr/lib/libSystem.B.dylib"))
show("macholib dylib_info suffix", lambda: importlib.import_module("ctypes.macholib.dylib").dylib_info("/usr/lib/libz.1.2.3_debug.dylib"))
show("macholib dylib_info none", lambda: importlib.import_module("ctypes.macholib.dylib").dylib_info("/usr/lib/libz.so"))
show("macholib framework_info", lambda: importlib.import_module("ctypes.macholib.framework").framework_info("/System/Library/Frameworks/Foo.framework/Versions/A/Foo"))
show("macholib framework_info none", lambda: importlib.import_module("ctypes.macholib.framework").framework_info("/usr/lib/libz.dylib"))
show("macholib dyld names", lambda: sorted(n for n in ("dyld_find", "framework_find", "dyld_default_search") if hasattr(importlib.import_module("ctypes.macholib.dyld"), n)))
show("macholib dyld_find missing", lambda: importlib.import_module("ctypes.macholib.dyld").dyld_find("pyjvm_zz.dylib"))
show("macholib framework_find missing", lambda: importlib.import_module("ctypes.macholib.dyld").framework_find("PyjvmZz"))

# ---- _pyrepl --------------------------------------------------------------------------------------------------------
# _pyrepl.windows_console needs unicodedata and multiprocessing.sharedctypes needs mmap, neither of which exists on pyJVM
# yet (work/n6/ctypes/consumers.md), so those two are not rows here.
show("pyrepl _minimal_curses", lambda: tryimport("_pyrepl._minimal_curses"))
if os.name != "nt":
    def curses_state():
        import _pyrepl._minimal_curses as mc
        return sorted(n for n in ("setupterm", "tigetstr", "tparm", "error", "_find_clib") if hasattr(mc, n))
    show("pyrepl _minimal_curses names", curses_state)

# ---- uuid -----------------------------------------------------------------------------------------------------------
import uuid

show("uuid import", lambda: tryimport("uuid"))
show("uuid uuid3", lambda: str(uuid.uuid3(uuid.NAMESPACE_DNS, "example.org")))
show("uuid uuid5", lambda: str(uuid.uuid5(uuid.NAMESPACE_DNS, "example.org")))
show("uuid uuid4 version", lambda: (uuid.uuid4().version, uuid.uuid4().variant, uuid.uuid4() != uuid.uuid4()))
show("uuid uuid1 version", lambda: (uuid.uuid1().version, uuid.uuid1().variant, uuid.uuid1(node=0x123456789ab, clock_seq=5).node,
                                    uuid.uuid1(node=0x123456789ab, clock_seq=5).clock_seq))
show("uuid uuid1 unique", lambda: len({uuid.uuid1() for _ in range(20)}))
show("uuid getnode type", lambda: (type(uuid.getnode()).__name__, 0 <= uuid.getnode() < 2**48))
show("uuid fields", lambda: uuid.UUID("12345678-1234-5678-1234-567812345678").fields)
show("uuid bytes", lambda: uuid.UUID(bytes=bytes(range(16))).hex)
show("uuid int", lambda: (uuid.UUID(int=1).urn, uuid.UUID(int=1).int))
if GE314:
    show("uuid v6/v7/v8", lambda: (uuid.uuid6().version, uuid.uuid7().version, uuid.uuid8().version))
show("uuid sysfn", lambda: (hasattr(uuid, "_generate_time_safe"), hasattr(uuid, "_UuidCreate")))
