# SPDX-License-Identifier: GPL-3.0-or-later
# Probe H: threads, lifetime, caches (ticket 18). Rows print aggregate results only (thread timing never printed).
import gc
import os
import sys
import threading
import weakref
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe_common import header, libc, show  # noqa: E402
import ctypes  # noqa: E402
from ctypes import *  # noqa: E402,F401,F403

header("probe_H")
NT = os.name == "nt"


def in_threads(n, fn):
    results = [None] * n
    errors = []

    def run(i):
        try:
            results[i] = fn(i)
        except BaseException as e:  # noqa: BLE001
            errors.append(repr(e))
    ts = [threading.Thread(target=run, args=(i,)) for i in range(n)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(30)
    return results, errors, any(t.is_alive() for t in ts)


c = libc()
c.strlen.argtypes = [c_char_p]
c.strlen.restype = c_size_t
show("parallel calls")
show("strlen in 4 threads", lambda: (lambda r: (r[0], r[1], r[2]))(in_threads(4, lambda i: sum(c.strlen(b"x" * (i + 1)) for _ in range(500)))))
show("private errno per thread")
ce = CDLL("ucrtbase", use_errno=True) if NT else CDLL(None, use_errno=True)
ce.strtol.argtypes = [c_char_p, c_void_p, c_int]
ce.strtol.restype = c_long


def errno_worker(i):
    set_errno(100 + i)
    ce.strtol(b"1", None, 10)
    got = get_errno()
    # the call itself may leave errno unchanged (value of the private copy) or set it; both must be per thread
    return got in (100 + i, 0) and got == get_errno()


show("per-thread errno", lambda: in_threads(4, errno_worker))
show("main thread errno untouched", lambda: (set_errno(7), in_threads(2, errno_worker), get_errno())[2])
if NT:
    kl = WinDLL("kernel32", use_last_error=True)

    def le_worker(i):
        set_last_error(200 + i)
        return get_last_error() == 200 + i
    show("per-thread last error", lambda: in_threads(4, le_worker))
show("caches under threads")
show("POINTER cache", lambda: (lambda r: (len({id(x) for x in r[0]}), r[1], r[2]))(in_threads(8, lambda i: POINTER(c_double))))
show("array type cache", lambda: (lambda r: (len({id(x) for x in r[0]}), r[1], r[2]))(in_threads(8, lambda i: c_short * 13)))
show("new struct per thread", lambda: (lambda r: (r[0], r[1], r[2]))(in_threads(4, lambda i: (lambda S: S(i).a)(type("S%d" % i, (Structure,), {"_fields_": [("a", c_int)]})))))
show("prototype cache", lambda: (lambda r: (len({id(x) for x in r[0]}), r[1], r[2]))(in_threads(8, lambda i: CFUNCTYPE(c_int, c_short))))
show("library loader attr", lambda: (lambda r: (len({id(x) for x in r[0]}), r[1], r[2]))(in_threads(8, lambda i: cdll.ucrtbase if NT else cdll.LoadLibrary(None) and 1))[1:])
show("lifetime")
show("many arrays", lambda: (gc.collect(), [len((c_int * 1000)()) for _ in range(200)][-1], gc.collect())[1])
show("many structs", lambda: ([sizeof(type("L", (Structure,), {"_fields_": [("a", c_int)]})()) for _ in range(100)][-1]))
show("weakref c_int", lambda: weakref.ref(c_int(1))() is None or "alive")
show("weakref alive", lambda: (lambda x: weakref.ref(x)() is x)(c_int(1)))
show("weakref array", lambda: (lambda x: weakref.ref(x)() is x)((c_int * 2)()))


def element_outlives_owner():
    arr = (c_int * 4)(1, 2, 3, 4)
    sub = (c_int * 2).from_buffer(arr, 8)
    del arr
    gc.collect()
    return list(sub)


show("from_buffer keeps owner", element_outlives_owner)


def field_outlives_owner():
    class S(Structure):
        _fields_ = [("n", c_int), ("v", c_int * 3)]
    s = S(1, (5, 6, 7))
    v = s.v
    del s
    gc.collect()
    return list(v)


show("field view keeps owner", field_outlives_owner)


def pointer_keeps_target():
    p = pointer(c_int(31))
    gc.collect()
    return p.contents.value


show("pointer keeps target", pointer_keeps_target)


def c_char_p_keeps_source():
    p = c_char_p(bytes(bytearray(b"keep me")))
    gc.collect()
    return p.value


show("c_char_p keeps source", c_char_p_keeps_source)


def cast_keeps_source():
    p = cast((c_char * 4)(b"a", b"b", b"c"), c_char_p)
    gc.collect()
    return p.value


show("cast keeps source", cast_keeps_source)


def callback_keeps_function():
    f = CFUNCTYPE(c_int, c_int)(lambda x: x * 2)
    gc.collect()
    return f(21)


show("callback survives gc", callback_keeps_function)


def struct_with_char_p():
    class S(Structure):
        _fields_ = [("p", c_char_p)]
    s = S(bytes(bytearray(b"field")))
    gc.collect()
    return s.p


show("struct char_p keeps source", struct_with_char_p)


def deep_nesting():
    t = c_int
    for _ in range(20):
        t = t * 1
    return sizeof(t)


show("deep array nesting", deep_nesting)
show("repeated type creation", lambda: (lambda n: n)(len({id(c_int * k) for k in range(50)})))
show("free memory use after resize", lambda: (lambda x: (resize(x, 64), sizeof(x), x.value)[1:])(c_int(3)))
show("bounded poll")


def poll_free():
    class Probe(Structure):
        _fields_ = [("a", c_int)]
    r = weakref.ref(Probe())
    for _ in range(200):
        gc.collect()
        if r() is None:
            return True
    return False


show("object collected", poll_free)
