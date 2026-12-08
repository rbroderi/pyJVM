# SPDX-License-Identifier: GPL-3.0-or-later
# Reference measurements of `_ctypes` / `ctypes` for one interpreter (N6 ctypes ticket 0, section 3 of the plan).
# usage: <python> ref_surface.py <out-dir>      writes surface-<os>-<lane>.txt, codes-<os>-<lane>.tsv, errors-<os>-<lane>.tsv
import os
import re
import struct
import sys
import warnings

import _ctypes
import ctypes

out_dir = sys.argv[1]
osname = "win" if os.name == "nt" else "linux"
lane = "%d%d" % sys.version_info[:2]
suffix = "%s-%s" % (osname, lane)
ADDR = re.compile(r"0x[0-9a-fA-F]{5,}")


def clean(text):
    return ADDR.sub("0xADDR", str(text)).replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")


# ---- surface
lines = []
add = lines.append
add("# python %s on %s" % (sys.version.split()[0], osname))
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    names = sorted(dir(_ctypes))
add("## dir(_ctypes) (%d names)" % len(names))
for n in names:
    obj = getattr(_ctypes, n, None) if n != "__version__" else _ctypes.__dict__.get("__version__", "<module __getattr__>")
    kind = "class" if isinstance(obj, type) else ("function" if callable(obj) else "value")
    detail = ""
    if kind == "value":
        detail = " = " + clean(repr(obj) if not (isinstance(obj, int) and obj > 2**20) else "<address>") if not n.startswith("__") or n == "__version__" else ""
    add("%s\t%s%s" % (n, kind, detail))
add("## classes: module, bases, metaclass, mro, dict keys")
for n in names:
    obj = getattr(_ctypes, n, None)
    if isinstance(obj, type):
        keys = sorted(k for k in vars(obj) if k not in ("__doc__", "__dict__", "__weakref__", "__module__", "__qualname__"))
        add("%s\tmodule=%s\tbases=%s\tmeta=%s\tmro=%s" % (n, obj.__module__, [b.__name__ for b in obj.__bases__],
                                                         type(obj).__name__, [b.__name__ for b in obj.__mro__]))
        add("  dict: %s" % keys)
        if type(obj) is not type:
            mk = sorted(k for k in vars(type(obj)) if k not in ("__doc__", "__dict__", "__weakref__", "__module__", "__qualname__"))
            add("  metaclass dict (%s, module %s): %s" % (type(obj).__name__, type(obj).__module__, mk))
            add("  metaclass mro: %s" % [b.__name__ for b in type(obj).__mro__])
add("## ctypes module")
add("ctypes names: %d" % len(dir(ctypes)))
add("ctypes has __version__: %s" % hasattr(ctypes, "__version__"))
with warnings.catch_warnings(record=True) as w:
    warnings.simplefilter("always")
    try:
        add("_ctypes.__version__: %r" % (_ctypes.__version__,))
    except AttributeError as e:
        add("_ctypes.__version__: AttributeError %s" % e)
    add("version warnings: %s" % [(x.category.__name__, str(x.message)) for x in w])
for n in ("RTLD_LOCAL", "RTLD_GLOBAL", "DEFAULT_MODE", "SIZEOF_TIME_T", "CTYPES_MAX_ARGCOUNT"):
    add("ctypes.%s: %s / _ctypes.%s: %s" % (n, getattr(ctypes, n, "absent"), n, getattr(_ctypes, n, "absent")))
for n in sorted(x for x in dir(_ctypes) if x.startswith("FUNCFLAG_")) + ["_FUNCFLAG_CDECL", "_FUNCFLAG_PYTHONAPI", "_FUNCFLAG_USE_ERRNO", "_FUNCFLAG_USE_LASTERROR", "_FUNCFLAG_STDCALL", "_FUNCFLAG_HRESULT"]:
    add("%s: %s" % (n, getattr(ctypes, n, getattr(_ctypes, n, "absent"))))
posix_only = ["dlopen", "dlclose", "dlsym", "dllist"]
win_only = ["LoadLibrary", "FreeLibrary", "FormatError", "COMError", "CopyComPointer", "get_last_error", "set_last_error", "_check_HRESULT", "FUNCFLAG_STDCALL", "FUNCFLAG_HRESULT"]
add("posix-names in _ctypes: %s" % {n: hasattr(_ctypes, n) for n in posix_only})
add("windows-names in _ctypes: %s" % {n: hasattr(_ctypes, n) for n in win_only})
add("ctypes.util.dllist: %s" % (hasattr(__import__("ctypes.util").util, "dllist")))
add("sys.dllhandle present: %s" % hasattr(sys, "dllhandle"))
add("ctypes names absent in this lane among 3.13/3.14/3.15 set: %s" % [n for n in ("POINTER", "pointer", "_pointer_type_cache", "CField", "_memoryview_at_addr", "SetPointerType", "ARRAY", "memoryview_at", "c_time_t", "c_float_complex", "c_double_complex", "c_longdouble_complex") if not (hasattr(ctypes, n) or hasattr(_ctypes, n))])
open(os.path.join(out_dir, "surface-%s.txt" % suffix), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")

# ---- codes
rows = ["code\taccepted\tsize\talignment\tstruct_code\tstruct_size\tnote"]
STRUCT = {"c": "c", "b": "b", "B": "B", "?": "?", "h": "h", "H": "H", "i": "i", "I": "I", "l": "l", "L": "L", "q": "q",
          "Q": "Q", "f": "f", "d": "d", "P": "P", "u": "", "g": "", "v": "", "z": "P", "Z": "P", "O": "P", "X": "P"}
candidates = list("cbB?hHiIlLqQfdgPuvzZOXsFDGwNxyaAeCEjJkKmMnrRSt") + ["Zf", "Zd", "Zg"]
for code in candidates:
    try:
        t = type("T_" + code, (ctypes._SimpleCData,), {"_type_": code})
        sc = STRUCT.get(code, "")
        ssz = struct.calcsize(sc) if sc else ""
        rows.append("%s\tyes\t%d\t%d\t%s\t%s\t" % (code, ctypes.sizeof(t), ctypes.alignment(t), sc, ssz))
    except BaseException as e:  # noqa: BLE001
        rows.append("%s\tno\t\t\t\t\t%s" % (code, clean("%s: %s" % (type(e).__name__, e))))
for name in ("c_long", "c_ulong", "c_wchar", "c_longdouble", "c_size_t", "c_ssize_t", "c_time_t", "c_void_p", "c_bool"):
    t = getattr(ctypes, name, None)
    rows.append("name:%s\t%s\t%s\t%s\t\t\t%s" % (name, "yes" if t else "no", ctypes.sizeof(t) if t else "", ctypes.alignment(t) if t else "", t._type_ if t else ""))
open(os.path.join(out_dir, "codes-%s.tsv" % suffix), "w", encoding="utf-8", newline="\n").write("\n".join(rows) + "\n")

# ---- errors
rows = ["row\toutcome"]


def row(label, fn):
    try:
        res = clean(repr(fn()))
    except BaseException as e:  # noqa: BLE001
        res = "!" + clean("%s: %s" % (type(e).__name__, e))
    rows.append("%s\t%s" % (label, res))


c = ctypes.CDLL("ucrtbase") if os.name == "nt" else ctypes.CDLL(None)
from ctypes import *  # noqa: E402,F401,F403
row("abstract class", lambda: ctypes._SimpleCData())
row("no _type_", lambda: type("A", (ctypes._SimpleCData,), {})())
row("bad code y", lambda: type("A", (ctypes._SimpleCData,), {"_type_": "y"}))
row("bad code ab", lambda: type("A", (ctypes._SimpleCData,), {"_type_": "ab"}))
row("bad code 5", lambda: type("A", (ctypes._SimpleCData,), {"_type_": 5}))
row("c_char(b'ab')", lambda: c_char(b"ab"))
row("c_char('a')", lambda: c_char("a"))
row("c_wchar('ab')", lambda: c_wchar("ab"))
row("c_int('a')", lambda: c_int("a"))
row("c_int(1.5)", lambda: c_int(1.5))
row("c_double('a')", lambda: c_double("a"))
row("c_char_p('x')", lambda: c_char_p("x"))
row("c_wchar_p(b'x')", lambda: c_wchar_p(b"x"))
row("sizeof(1)", lambda: sizeof(1))
row("alignment(1)", lambda: alignment(1))
row("addressof(1)", lambda: addressof(1))
row("byref(1)", lambda: byref(1))
row("byref(c_int(), 'a')", lambda: byref(c_int(), "a"))
row("c_int * -1", lambda: c_int * -1)
row("(c_int*2)(1,2,3)", lambda: (c_int * 2)(1, 2, 3))
row("(c_int*2)()[2]", lambda: (c_int * 2)()[2])
row("POINTER('x')", lambda: POINTER("x"))
row("pointer(5)", lambda: pointer(5))
row("NULL.contents", lambda: POINTER(c_int)().contents)
row("NULL[0]", lambda: POINTER(c_int)()[0])
row("resize smaller", lambda: resize(c_int(), 2))
row("resize(5, 4)", lambda: resize(5, 4))
row("cast(arr, c_int)", lambda: cast((c_int * 2)(), c_int))
row("py_object().value", lambda: py_object().value)
row("c_int.from_buffer(b'abcd')", lambda: c_int.from_buffer(b"abcd"))
row("c_int.from_buffer(bytearray(2))", lambda: c_int.from_buffer(bytearray(2)))
row("c_int.from_buffer(bytearray(4)).value", lambda: c_int.from_buffer(bytearray(4)).value)
row("c_int.from_buffer_copy(b'a')", lambda: c_int.from_buffer_copy(b"a"))
row("c_int.from_buffer(5)", lambda: c_int.from_buffer(5))
row("c_int.from_address('a')", lambda: c_int.from_address("a"))
row("buffer_info(c_int)", lambda: _ctypes.buffer_info(c_int))
row("buffer_info(c_int*3)", lambda: _ctypes.buffer_info(c_int * 3))
row("buffer_info(POINTER(c_int))", lambda: _ctypes.buffer_info(POINTER(c_int)))
row("memoryview(c_int()) format", lambda: (memoryview(c_int()).format, memoryview(c_int()).itemsize, memoryview(c_int()).readonly))
row("repr(POINTER(c_int))", lambda: repr(POINTER(c_int)))
row("POINTER(c_int).__module__", lambda: POINTER(c_int).__module__)
row("pythonapi missing", lambda: pythonapi.NoSuchThing)
row("libc missing function", lambda: c.no_such_function_xyz)
row("CDLL missing", lambda: CDLL("no_such_lib_xyz_12345"))
row("abs(1.5) no argtypes", lambda: c.abs(1.5))
row("strlen() no args", lambda: (setattr(c.strlen, "argtypes", [c_char_p]), c.strlen())[1])
row("strlen(5)", lambda: c.strlen(5))
row("struct bad pack", lambda: type("S", (Structure,), {"_pack_": 3, "_fields_": [("a", c_int)]}))
row("struct bitfield too wide", lambda: type("S", (Structure,), {"_fields_": [("a", c_int, 40)]}))
row("struct bitfield char_p", lambda: type("S", (Structure,), {"_fields_": [("a", c_char_p, 4)]}))
row("struct _fields_ twice", lambda: (lambda S: (setattr(S, "_fields_", [("a", c_int)]), setattr(S, "_fields_", [("b", c_int)])))(type("S", (Structure,), {})))
row("struct too many initializers", lambda: type("S", (Structure,), {"_fields_": [("a", c_int)]})(1, 2))
row("struct unknown kw", lambda: type("S", (Structure,), {"_fields_": [("a", c_int)]})(z=1))
row("struct field repr", lambda: repr(type("S", (Structure,), {"_fields_": [("a", c_char), ("b", c_long)]}).b))
row("struct anonymous missing", lambda: type("S", (Structure,), {"_anonymous_": ("n",), "_fields_": [("a", c_int)]}))
row("CFUNCTYPE(5)", lambda: CFUNCTYPE(5))
row("prototype('x')", lambda: CFUNCTYPE(c_int)("x"))
row("set_errno('a')", lambda: set_errno("a"))
row("create_string_buffer('a')", lambda: create_string_buffer("a"))
row("create_string_buffer(-1)", lambda: create_string_buffer(-1))
row("string_at type error", lambda: string_at("x", 1))
row("bool of callback", lambda: bool(CFUNCTYPE(c_int)(lambda: 1)))

captured = []
old = sys.unraisablehook
sys.unraisablehook = lambda u: captured.append((u.err_msg, type(u.exc_value).__name__, u.object))


def boom():
    raise ValueError("boom")


try:
    CFUNCTYPE(None)(boom)()
    CFUNCTYPE(c_int)(lambda: "notint")()
finally:
    sys.unraisablehook = old
for i, (m, t, o) in enumerate(captured):
    rows.append("callback unraisable %d\t%s | %s | object=%s" % (i, clean(re.sub(r"<[^>]*>", "<repr>", m)), t, "None" if o is None else "set"))
if not captured:
    rows.append("callback unraisable\tnone captured")
if os.name == "nt":
    row("FormatError(5)", lambda: FormatError(5))
    row("WinError(5)", lambda: (lambda e: (e.winerror, e.errno, e.strerror))(WinError(5)))
    row("windll missing dll", lambda: windll.no_such_dll_xyz)
    row("kernel32 missing function", lambda: windll.kernel32.NoSuchFunctionXyz)
    row("ucrtbase _snprintf", lambda: ctypes.CDLL("ucrtbase")._snprintf)
    row("msvcrt _snprintf variadic no argtypes", lambda: (lambda buf: (CDLL("msvcrt")._snprintf(buf, 64, b"%d %s %.2f", 7, b"x", c_double(1.5)), buf.value)[1])(create_string_buffer(64)))
    row("strtol ERANGE errno ucrtbase", lambda: (lambda d: (set_errno(0), setattr(d.strtol, "argtypes", [c_char_p, c_void_p, c_int]), d.strtol(b"9" * 30, None, 10), get_errno())[3])(CDLL("ucrtbase", use_errno=True)))
    row("strtol ERANGE errno msvcrt", lambda: (lambda d: (set_errno(0), setattr(d.strtol, "argtypes", [c_char_p, c_void_p, c_int]), d.strtol(b"9" * 30, None, 10), get_errno())[3])(CDLL("msvcrt", use_errno=True)))
else:
    row("snprintf variadic", lambda: (lambda buf: (setattr(c.snprintf, "argtypes", [c_char_p, c_size_t, c_char_p]), c.snprintf(buf, 64, b"%d %s %.2f", 7, b"x", c_double(1.5)), buf.value)[2])(create_string_buffer(64)))
    row("strtol ERANGE errno", lambda: (lambda d: (set_errno(0), setattr(d.strtol, "argtypes", [c_char_p, c_void_p, c_int]), d.strtol(b"9" * 30, None, 10), get_errno())[3])(CDLL(None, use_errno=True)))
    row("dlopen missing", lambda: ctypes._dlopen("no_such_lib_xyz_12345", 0))
    row("dlopen(None, 0) nonzero", lambda: ctypes._dlopen(None, 0) != 0)
    row("RTLD_*", lambda: (ctypes.RTLD_LOCAL, ctypes.RTLD_GLOBAL, ctypes.DEFAULT_MODE))
    row("_ctypes RTLD_NOW/LAZY", lambda: [getattr(_ctypes, n, "absent") for n in ("RTLD_LOCAL", "RTLD_GLOBAL")])
    row("dllist", lambda: (lambda l: (type(l).__name__, len(l) > 0))(__import__("ctypes.util").util.dllist()))
open(os.path.join(out_dir, "errors-%s.tsv" % suffix), "w", encoding="utf-8", newline="\n").write("\n".join(rows) + "\n")
