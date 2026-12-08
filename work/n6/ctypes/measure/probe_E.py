# SPDX-License-Identifier: GPL-3.0-or-later
# Probe E: callbacks (ticket 15 / case ctypes_callbacks).
import gc
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe_common import header, libc, show  # noqa: E402
import ctypes  # noqa: E402
from ctypes import *  # noqa: E402,F401,F403

header("probe_E")
NT = os.name == "nt"
c = libc()
show("qsort")
CMP = CFUNCTYPE(c_int, POINTER(c_int), POINTER(c_int))
calls = []


def cmp_(a, b):
    calls.append(1)
    return a[0] - b[0]


vals = (c_int * 6)(5, 2, 9, 1, 7, 3)
c.qsort.argtypes = [c_void_p, c_size_t, c_size_t, CMP]
c.qsort.restype = None
show("qsort result", lambda: (c.qsort(vals, len(vals), sizeof(c_int), CMP(cmp_)), list(vals), len(calls) > 0)[1:])
show("qsort descending", lambda: (c.qsort(vals, len(vals), sizeof(c_int), CMP(lambda a, b: b[0] - a[0])), list(vals))[1])
show("qsort with cast of callback", lambda: (c.qsort(vals, 6, 4, cast(CMP(cmp_), CMP)), list(vals))[1])
show("callbacks called from Python")
for rt, val in ((c_byte, -3), (c_ubyte, 200), (c_short, -300), (c_ushort, 60000), (c_int, -70000), (c_uint, 4000000000),
                (c_longlong, -(2**40)), (c_ulonglong, 2**63 + 5), (c_float, 1.5), (c_double, -2.25), (c_bool, True),
                (c_char, b"q"), (c_wchar, "w"), (c_size_t, 12345), (c_void_p, 4096), (c_char_p, None)):
    proto = CFUNCTYPE(rt, rt) if rt not in (c_char_p,) else CFUNCTYPE(rt, c_char_p)
    show("round trip " + rt.__name__, lambda proto=proto, val=val: proto(lambda x: x)(val))
show("restype None", lambda: CFUNCTYPE(None, c_int)(lambda x: 5)(1))
show("returns wrong type", lambda: CFUNCTYPE(c_int, c_int)(lambda x: "a")(1) if False else "skipped")
show("many args", lambda: CFUNCTYPE(c_int, c_int, c_int, c_int, c_int, c_int, c_int, c_int, c_int)(lambda *a: sum(a))(1, 2, 3, 4, 5, 6, 7, 8))
show("mixed args", lambda: CFUNCTYPE(c_double, c_int, c_double, c_char, c_float)(lambda a, b, ch, f: a + b + ord(ch) + f)(1, 2.5, b"A", 0.5))
show("arg is pointer", lambda: CFUNCTYPE(c_int, POINTER(c_int))(lambda p: p[0] + p[1])((c_int * 2)(3, 4)))
show("arg is c_char_p", lambda: CFUNCTYPE(c_int, c_char_p)(lambda s: len(s))(b"abcd"))
show("callback identity and shape")
f = CMP(cmp_)
show("bool(f)", lambda: bool(f))
show("type(f).__name__", lambda: type(f).__name__)
show("CFUNCTYPE cache", lambda: CMP is CFUNCTYPE(c_int, POINTER(c_int), POINTER(c_int)))
show("address nonzero", lambda: cast(f, c_void_p).value > 0)
show("two callbacks differ", lambda: cast(CMP(cmp_), c_void_p).value != cast(CMP(cmp_), c_void_p).value or "same")
show("sizeof", lambda: sizeof(f) == sizeof(c_void_p))
show("_objects holds callable", lambda: any(v is cmp_ for v in f._objects.values()) if isinstance(f._objects, dict) else f._objects)
show("callable required", lambda: CMP(5))
show("wrong arg count to proto", lambda: CMP(cmp_)(1))
show("from address", lambda: CMP(cast(f, c_void_p).value)(pointer(c_int(5)), pointer(c_int(2))))
show("callback exceptions")
captured = []
old_hook = sys.unraisablehook


def hook(u):
    msg = u.err_msg
    # ticket 15 fix round 1: non-greedy, so the qualified name stays visible and only the address is masked; the '<' and '>'
    # of '<lambda>' and '<locals>' become '[' and ']' so that the generic mask below leaves the name alone
    msg = re.sub(r"<function ((?:[^<>]|<\w+>)*?) at 0x[0-9a-fA-F]+>",
                 lambda m: "{function " + m.group(1).replace("<", "[").replace(">", "]") + " at 0xADDR}", msg)
    msg = re.sub(r"<[^>]*>", "<repr>", msg)
    captured.append((msg, type(u.exc_value).__name__, u.object is None))


sys.unraisablehook = hook


def boom(x):
    raise ValueError("boom")


try:
    show("raising callback runs", lambda: (CFUNCTYPE(None, c_int)(boom)(1), len(captured))[1])
    show("unraisable message", lambda: captured[-1])
    show("result conversion failure", lambda: (CFUNCTYPE(c_int, c_int)(lambda x: "notint")(1) and None, captured[-1][0])[1])
    show("result conversion exc type", lambda: captured[-1][1])
    show("raising in qsort callback keeps going", lambda: (c.qsort(vals, 6, 4, CMP(lambda a, b: 1 / 0)), len(captured) > 1)[1])
    # Ticket 15 (plan 1.9 B5): SystemExit inside a callback, C-called and Python-called.
    def _sysexit(x):
        raise SystemExit(3)

    def _cmp_sysexit(a, b):
        raise SystemExit(4)

    n0 = len(captured)
    show("SystemExit in C-called callback runs", lambda: (c.qsort(vals, 6, 4, CMP(_cmp_sysexit)), "returned", len(captured) - n0 > 0)[1:])
    show("SystemExit in C-called unraisable", lambda: captured[-1])
    n1 = len(captured)
    show("SystemExit in Python-called callback", lambda: CFUNCTYPE(None, c_int)(_sysexit)(1))
    show("SystemExit in Python-called reported", lambda: len(captured) - n1)
    show("process alive after SystemExit rows", lambda: "alive")
finally:
    sys.unraisablehook = old_hook
show("lifetime")
show("weakref to callback", lambda: __import__("weakref").ref(CMP(cmp_)) is not None)
show("gc keeps registered", lambda: (gc.collect(), CMP(cmp_)(pointer(c_int(2)), pointer(c_int(1))))[1])
show("OS-specific")
if NT:
    show("WINFUNCTYPE callback", lambda: WINFUNCTYPE(c_int, c_int)(lambda x: x + 1)(4))
    show("WINFUNCTYPE is not CFUNCTYPE", lambda: WINFUNCTYPE(c_int, c_int) is not CFUNCTYPE(c_int, c_int))
else:
    def _dllist():
        import ctypes.util
        if sys.version_info < (3, 14):
            return "lane<3.14"
        names = ctypes.util.dllist()
        return (isinstance(names, list), all(isinstance(x, str) for x in names), len(names) > 0)

    show("dllist", _dllist)
