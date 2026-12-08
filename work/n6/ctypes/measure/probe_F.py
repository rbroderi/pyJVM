# SPDX-License-Identifier: GPL-3.0-or-later
# Probe F: buffers, pickling, audit events, PEP 3118 (ticket 16 / case ctypes_buffers).
import copy
import io
import os
import pickle
import struct
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe_common import header, show  # noqa: E402
import ctypes  # noqa: E402
import _ctypes  # noqa: E402
from ctypes import *  # noqa: E402,F401,F403

header("probe_F")


class Sample(Structure):
    _fields_ = [("a", c_char), ("b", c_int), ("c", c_short, 3), ("d", c_short, 5), ("e", c_double)]


def mv(obj):
    m = memoryview(obj)
    return (m.format, m.itemsize, m.ndim, m.shape, m.readonly, m.nbytes)


show("memoryview")
show("c_int", lambda: mv(c_int(5)))
show("c_int bytes", lambda: memoryview(c_int(5)).tobytes())
show("c_double", lambda: mv(c_double(1.5)))
show("c_char", lambda: mv(c_char(b"a")))
show("c_bool", lambda: mv(c_bool(True)))
show("c_int * 3", lambda: mv((c_int * 3)(1, 2, 3)))
show("c_int * 3 bytes", lambda: memoryview((c_int * 3)(1, 2, 3)).tobytes())
show("(c_int * 2) * 2", lambda: mv(((c_int * 2) * 2)()))
show("c_char * 4", lambda: mv((c_char * 4)()))
show("Sample", lambda: mv(Sample()))
show("BigEndianStructure", lambda: mv(type("B", (BigEndianStructure,), {"_fields_": [("a", c_int)]})()))
show("c_void_p", lambda: mv(c_void_p()))
show("POINTER", lambda: mv(pointer(c_int(1))))
show("c_wchar", lambda: mv(c_wchar("x")))
show("write through view", lambda: (lambda x: (memoryview(x).cast("B").__setitem__(0, 9), x.value)[1])(c_int(0)))
show("view keeps object", lambda: (lambda m: m[0])(memoryview((c_int * 2)(7, 8)).cast("B")))
show("buffer_info (_ctypes)")
show("c_int", lambda: _ctypes.buffer_info(c_int))
show("c_int * 3", lambda: _ctypes.buffer_info(c_int * 3))
show("POINTER(c_int)", lambda: _ctypes.buffer_info(POINTER(c_int)))
show("Sample", lambda: _ctypes.buffer_info(Sample))
show("bytes and friends")
show("bytes(c_int(1))", lambda: bytes(c_int(1)))
show("bytes(arr)", lambda: bytes((c_ubyte * 3)(1, 2, 3)))
show("bytearray(arr)", lambda: bytearray((c_ubyte * 3)(1, 2, 3)))
show("b''.join", lambda: b"".join([c_ubyte(5)]) if False else b"x".join([bytes(c_ubyte(5)), b"z"]))
show("len(bytes(Sample()))", lambda: len(bytes(Sample())))
show("io.BytesIO(arr)", lambda: io.BytesIO(bytes(c_ubyte(3))).read())
show("readinto")
show("BytesIO readinto array", lambda: (lambda b, a: (b.readinto(a), bytes(a))[1])(io.BytesIO(b"wxyz"), (c_char * 4)()))
show("BytesIO readinto c_int", lambda: (lambda b, a: (b.readinto(a), a.value)[1])(io.BytesIO(b"\x01\x00\x00\x00"), c_int()))
show("readinto too short", lambda: (lambda b, a: (b.readinto(a), bytes(a))[1])(io.BytesIO(b"ab"), (c_char * 4)()))
show("from_buffer_copy")
show("c_int.from_buffer_copy", lambda: c_int.from_buffer_copy(b"\x05\x00\x00\x00").value)
show("short", lambda: c_int.from_buffer_copy(b"\x05"))
show("bytearray", lambda: c_int.from_buffer_copy(bytearray(b"\x06\x00\x00\x00")).value)
show("memoryview", lambda: c_int.from_buffer_copy(memoryview(b"\x07\x00\x00\x00")).value)
show("offset", lambda: c_int.from_buffer_copy(b"\x00\x08\x00\x00\x00", 1).value)
show("Sample roundtrip", lambda: (lambda s: (s.a, s.b, s.c, s.d, s.e))(Sample.from_buffer_copy(bytes(Sample(b"k", 3, 2, 7, 0.5)))))
show("not a buffer", lambda: c_int.from_buffer_copy(5))
show("from_buffer")
show("bytes (read-only)", lambda: c_int.from_buffer(b"abcd"))
show("short bytearray", lambda: c_int.from_buffer(bytearray(2)))
show("negative offset", lambda: c_int.from_buffer(bytearray(8), -1))
show("from ctypes object", lambda: (lambda a: (lambda v: (v.__setitem__(1, 99), a[1])[1])((c_int * 2).from_buffer(a)))((c_int * 2)(1, 2)))
show("from ctypes object offset", lambda: (lambda a: (c_int.from_buffer(a, 4).value))((c_int * 2)(1, 2)))
show("from memoryview of ctypes", lambda: (lambda a: (lambda v: (v.__setitem__(0, 42), a[0])[1])(c_int.from_buffer(memoryview(a))))(c_int(1)))
show("from bytearray (pyJVM refuses)", lambda: (lambda ba: (c_int.from_buffer(ba).__setattr__("value", 5), bytes(ba))[1])(bytearray(4)))
show("from bytearray initial", lambda: c_int.from_buffer(bytearray(4)).value)
show("not a buffer", lambda: c_int.from_buffer(5))
show("pickling and copying")
show("pickle c_int", lambda: pickle.loads(pickle.dumps(c_int(5), 2)).value)
show("pickle c_double", lambda: pickle.loads(pickle.dumps(c_double(1.5), 4)).value)
show("pickle array", lambda: list(pickle.loads(pickle.dumps((c_int * 3)(1, 2, 3), 2))))
show("pickle Sample", lambda: (lambda s: (s.a, s.b, s.c, s.d, s.e))(pickle.loads(pickle.dumps(Sample(b"k", 3, 2, 7, 0.5), 2))))
show("pickle pointer", lambda: pickle.dumps(pointer(c_int(1))))
show("pickle c_char_p", lambda: pickle.dumps(c_char_p(b"x")))
show("pickle c_void_p", lambda: pickle.dumps(c_void_p(5)))
show("pickle type", lambda: pickle.loads(pickle.dumps(c_int)) is c_int)
show("pickle Structure type", lambda: pickle.dumps(Sample))
show("copy.copy c_int", lambda: copy.copy(c_int(9)).value)
show("copy.deepcopy array", lambda: list(copy.deepcopy((c_int * 2)(1, 2))))
show("__reduce__ shape", lambda: (lambda r: (r[0].__name__, len(r)))(c_int(1).__reduce__()))
show("__setstate__", lambda: (lambda x: (x.__setstate__((0, b"\x09\x00\x00\x00", 0)), x.value))(c_int(0)))
show("_CData attrs")
show("_b_base_", lambda: c_int(1)._b_base_)
show("_b_needsfree_", lambda: c_int(1)._b_needsfree_)
show("_objects", lambda: c_int(1)._objects)
show("_CData name", lambda: (_ctypes._SimpleCData.__mro__[1].__name__, _ctypes._SimpleCData.__mro__[1].__module__))
show("audit events")
events = []
sys.addaudithook(lambda ev, args: events.append((ev, tuple(type(a).__name__ for a in args))) if ev.startswith("ctypes.") else None)
libc = CDLL("ucrtbase") if os.name == "nt" else CDLL(None)
libc.abs(-1)
create_string_buffer(2)
create_unicode_buffer(2)
x = c_int(1)
addressof(x)
cast(pointer(x), c_void_p)
string_at(create_string_buffer(b"ab"))
wstring_at(create_unicode_buffer("ab"))
get_errno()
set_errno(0)
c_int.from_buffer(bytearray(4)) if False else None
c_int.from_buffer_copy(b"\0\0\0\0")
if sys.version_info >= (3, 14):
    memoryview_at(create_string_buffer(b"abcd"), 3)
resize(x, 8)
show("names seen", lambda: sorted({e[0] for e in events}))
show("dlsym args", lambda: [e[1] for e in events if e[0] == "ctypes.dlsym"][:1])
show("dlopen args", lambda: [e[1] for e in events if e[0] == "ctypes.dlopen"][:1])
show("call_function", lambda: [e[1] for e in events if e[0] == "ctypes.call_function"][:1])
show("memoryview_at", lambda: [e[1] for e in events if e[0] == "ctypes.memoryview_at"][:1])
