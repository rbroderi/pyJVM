# SPDX-License-Identifier: GPL-3.0-or-later
# Q2 G2-3: os.sched_* on Linux; prints only `not linux` elsewhere (plus the sched names of os there, which must be none).
import copy
import os
import pickle
import sys

# Every set call names pid 0 (this process) and sets the values it has just read, or fails without changing
# anything (an invalid policy, an empty mask, pid -1); no other process is touched.
if not sys.platform.startswith("linux"):
    print("not linux")
    print([n for n in dir(os) if n.lower().startswith("sched")])
else:
    def show(label, f):
        try:
            r = f()
        except BaseException as e:
            if isinstance(e, OSError):
                print(label, type(e).__name__, e.errno, e.strerror, e.filename, str(e))
            elif isinstance(e, ZeroDivisionError):
                print(label, type(e).__name__)
            else:
                print(label, type(e).__name__, e)
        else:
            print(label, "ok", repr(r))

    print(sorted(n for n in dir(os) if n.startswith(("sched_", "SCHED_"))))
    print({n: getattr(os, n) for n in sorted(dir(os)) if n.startswith("SCHED_")})

    # ---- sched_param ----
    P = os.sched_param
    print(P.__name__, P.__qualname__, P.__module__, P.__mro__)
    print(P.n_fields, P.n_sequence_fields, P.n_unnamed_fields, P.__match_args__)
    p = P(3)
    print(repr(p), p.sched_priority, p[0], len(p), tuple(p), list(p), p == (3,), p == P(3), p != P(4), p < P(4))
    print(hash(p) == hash((3,)), isinstance(p, tuple), type(p) is P)
    print(repr(P(sched_priority=4)), repr(P(None)), repr(P((1,))), repr(P([1])))
    print(p.__reduce__())
    show("new no args", lambda: P())
    show("new two args", lambda: P(1, 2))
    show("new pos and kw", lambda: P(1, sched_priority=2))
    show("new two kw", lambda: P(sched_priority=1, x=2))
    show("new bad kw", lambda: P(x=2))
    show("new via __new__", lambda: P.__new__(P, 5))
    show("new via __new__ kw", lambda: P.__new__(P, sched_priority=5))
    show("__new__()", lambda: P.__new__())
    show("__new__(cls=P)", lambda: P.__new__(cls=P))
    show("__new__(P)", lambda: P.__new__(P))
    show("__new__(int, 5)", lambda: P.__new__(int, 5))
    show("__new__(tuple, 5)", lambda: P.__new__(tuple, 5))
    show("__new__(object, 5)", lambda: P.__new__(object, 5))
    show("__new__(5, 5)", lambda: P.__new__(5, 5))
    print(repr(P.__doc__))
    for proto in range(pickle.HIGHEST_PROTOCOL + 1):
        q = pickle.loads(pickle.dumps(p, proto))
        print("pickle", proto, repr(q), q == p, type(q) is P)
    c = copy.copy(p)
    d = copy.deepcopy(P([1]))
    print("copy", repr(c), c is p, c == p, repr(d))
    if hasattr(copy, "replace"):
        r0 = copy.replace(p)
        r1 = copy.replace(p, sched_priority=0)
        print("replace", repr(r0), r0 is p, r0 == p, repr(r1), r1 != p)
    show("__replace__ pos", lambda: p.__replace__(5))
    show("__replace__ bad", lambda: p.__replace__(x=5))
    show("__replace__ mixed", lambda: p.__replace__(sched_priority=5, x=1))

    def assign():
        p.sched_priority = 2
    show("assign", assign)

    # ---- the calling process: queries ----
    mine = os.sched_getscheduler(0)
    print("getscheduler", mine, mine in [v for n, v in vars(os).items() if n.startswith("SCHED_")])
    param = os.sched_getparam(0)
    print("getparam", repr(param), type(param) is P, type(param.sched_priority).__name__)
    for pol in range(8):
        show("prio min %d" % pol, lambda: os.sched_get_priority_min(pol))
        show("prio max %d" % pol, lambda: os.sched_get_priority_max(pol))
    show("prio min kw", lambda: os.sched_get_priority_min(policy=os.SCHED_FIFO))
    show("prio -23", lambda: os.sched_get_priority_min(-23))
    show("prio 9999", lambda: os.sched_get_priority_max(9999))
    show("rr 0", lambda: os.sched_rr_get_interval(0))
    print("rr type", type(os.sched_rr_get_interval(0)).__name__)
    show("yield", lambda: os.sched_yield())
    mask = os.sched_getaffinity(0)
    print("affinity", type(mask).__name__, len(mask) >= 1, sorted(mask) == sorted(os.sched_getaffinity(0)), sorted(mask))
    print("affinity ints", all(type(c) is int and 0 <= c < (1 << 32) for c in mask))

    # ---- the calling process: set the values just read (and restore them) ----
    show("setscheduler same", lambda: os.sched_setscheduler(0, mine, param))
    show("setparam same", lambda: os.sched_setparam(0, param))
    print("after", os.sched_getscheduler(0) == mine, os.sched_getparam(0) == param)
    try:
        show("setaffinity same", lambda: os.sched_setaffinity(0, mask))
        print("after", os.sched_getaffinity(0) == mask)
        show("setaffinity list", lambda: os.sched_setaffinity(0, sorted(mask)))
        show("setaffinity grown", lambda: os.sched_setaffinity(0, sorted(mask) + [4095]))   # 4096-bit mask, CPU 4095 absent
        print("after", os.sched_getaffinity(0) == mask)
        show("setaffinity gen", lambda: os.sched_setaffinity(0, (c for c in mask)))
        print("after", os.sched_getaffinity(0) == mask)
    finally:
        os.sched_setaffinity(0, mask)
    print("restored", os.sched_getaffinity(0) == mask)

    # ---- errors (none of them changes anything) ----
    show("getscheduler -1", lambda: os.sched_getscheduler(-1))
    show("getparam -1", lambda: os.sched_getparam(-1))
    show("getparam max", lambda: os.sched_getparam(2147483647))
    show("getscheduler max", lambda: os.sched_getscheduler(2147483647))
    show("rr -1", lambda: os.sched_rr_get_interval(-1))
    show("rr max", lambda: os.sched_rr_get_interval(2147483647))
    show("getaffinity -1", lambda: os.sched_getaffinity(-1))
    show("getaffinity max", lambda: os.sched_getaffinity(2147483647))
    show("setscheduler -1", lambda: os.sched_setscheduler(-1, mine, param))
    show("setscheduler bad policy", lambda: os.sched_setscheduler(0, 99, P(0)))
    show("setscheduler None", lambda: os.sched_setscheduler(0, mine, None))
    show("setscheduler tuple", lambda: os.sched_setscheduler(0, mine, (0,)))
    show("setparam -1", lambda: os.sched_setparam(-1, param))
    show("setparam 43", lambda: os.sched_setparam(0, 43))
    show("setparam None prio", lambda: os.sched_setparam(0, P(None)))
    show("setparam float prio", lambda: os.sched_setparam(0, P(1.5)))
    show("setparam large", lambda: os.sched_setparam(0, P(214748364700)))
    show("setparam -large", lambda: os.sched_setparam(0, P(sched_priority=-214748364700)))
    show("setparam huge", lambda: os.sched_setparam(0, P(2 ** 70)))
    show("setparam bad prio", lambda: os.sched_setparam(0, P(5)) if mine == os.SCHED_OTHER else None)
    show("setaffinity empty", lambda: os.sched_setaffinity(0, []))
    show("setaffinity -10", lambda: os.sched_setaffinity(0, [-10]))
    show("setaffinity 0X", lambda: os.sched_setaffinity(0, map(int, "0X")))
    show("setaffinity 1<<128", lambda: os.sched_setaffinity(0, [1 << 128]))
    show("setaffinity -(1<<128)", lambda: os.sched_setaffinity(0, [-(1 << 128)]))
    show("setaffinity 2**63", lambda: os.sched_setaffinity(0, [2 ** 63]))
    show("setaffinity INT_MAX", lambda: os.sched_setaffinity(0, [2 ** 31 - 1]))
    show("setaffinity 2**31", lambda: os.sched_setaffinity(0, [2 ** 31]))
    show("setaffinity float", lambda: os.sched_setaffinity(0, [1.0]))
    show("setaffinity str", lambda: os.sched_setaffinity(0, ["a"]))
    show("setaffinity mixed", lambda: os.sched_setaffinity(0, [0, "x", -1]))
    show("setaffinity neg first", lambda: os.sched_setaffinity(0, [-1, "x"]))
    show("setaffinity int", lambda: os.sched_setaffinity(0, 5))
    show("setaffinity None", lambda: os.sched_setaffinity(0, None))
    show("setaffinity gen raises", lambda: os.sched_setaffinity(0, (1 // 0 for _ in [1])))
    show("setaffinity -1", lambda: os.sched_setaffinity(-1, mask))
    print("unchanged", os.sched_getaffinity(0) == mask, os.sched_getscheduler(0) == mine, os.sched_getparam(0) == param)

    class Idx:
        def __init__(self, v):
            self.v = v

        def __index__(self):
            return self.v

    class Bad:
        def __index__(self):
            return 1 // 0

    # an __index__ item: TypeError on 3.13, accepted from 3.14 (only values that cannot be set are used)
    show("setaffinity Idx(-1)", lambda: os.sched_setaffinity(0, [Idx(-1)]))
    show("setaffinity Idx(big)", lambda: os.sched_setaffinity(0, [Idx(1 << 100)]))
    show("setaffinity Bad", lambda: os.sched_setaffinity(0, [Bad()]))
    show("getscheduler Idx(0)", lambda: os.sched_getscheduler(Idx(0)))
    print("unchanged", os.sched_getaffinity(0) == mask)

    # ---- argument conversion and counts (texts differ by lane) ----
    for name in ("sched_getscheduler", "sched_getparam", "sched_rr_get_interval", "sched_getaffinity"):
        f = getattr(os, name)
        show(name + " ()", lambda: f())
        show(name + " (0, 1)", lambda: f(0, 1))
        show(name + " pid=0", lambda: f(pid=0))
        show(name + " 1.5", lambda: f(1.5))
        show(name + " None", lambda: f(None))
        show(name + " '0'", lambda: f("0"))
        show(name + " 2**31", lambda: f(2 ** 31))
        show(name + " -2**31-1", lambda: f(-(2 ** 31) - 1))
        show(name + " 2**63", lambda: f(2 ** 63))
        show(name + " 2**70", lambda: f(2 ** 70))
    for name in ("sched_get_priority_min", "sched_get_priority_max"):
        f = getattr(os, name)
        show(name + " ()", lambda: f())
        show(name + " (0, 1)", lambda: f(0, 1))
        show(name + " x=1", lambda: f(x=1))
        show(name + " policy=0, x=1", lambda: f(policy=0, x=1))
        show(name + " x=1, y=2, z=3", lambda: f(x=1, y=2, z=3))
        show(name + " 0, x=1", lambda: f(0, x=1))
        show(name + " 0, policy=1", lambda: f(0, policy=1))
        show(name + " 1.5", lambda: f(1.5))
        show(name + " 'x'", lambda: f("x"))
        show(name + " 2**31", lambda: f(2 ** 31))
        show(name + " -2**31-1", lambda: f(-(2 ** 31) - 1))
        show(name + " 2**70", lambda: f(2 ** 70))
    show("yield 1", lambda: os.sched_yield(1))
    show("yield kw", lambda: os.sched_yield(x=1))
    show("setscheduler 2 args", lambda: os.sched_setscheduler(0, 0))
    show("setscheduler 4 args", lambda: os.sched_setscheduler(0, 0, P(0), 1))
    show("setscheduler kw", lambda: os.sched_setscheduler(0, 0, param=P(0)))
    show("setscheduler pid 2**31", lambda: os.sched_setscheduler(2 ** 31, 0, P(0)))
    show("setscheduler policy 2**31", lambda: os.sched_setscheduler(0, 2 ** 31, P(0)))
    show("setscheduler pid None", lambda: os.sched_setscheduler(None, 0, P(0)))
    show("setparam 1 arg", lambda: os.sched_setparam(0))
    show("setparam 3 args", lambda: os.sched_setparam(0, P(0), 1))
    show("setparam pid 2**31", lambda: os.sched_setparam(2 ** 31, P(0)))
    show("setaffinity 1 arg", lambda: os.sched_setaffinity(0))
    show("setaffinity kw", lambda: os.sched_setaffinity(0, [0], x=1))
    show("setaffinity pid 2**31", lambda: os.sched_setaffinity(2 ** 31, [0]))
    show("setaffinity pid float", lambda: os.sched_setaffinity(1.5, [0]))
    print("unchanged", os.sched_getaffinity(0) == mask, os.sched_getscheduler(0) == mine, os.sched_getparam(0) == param)

    e = None
    try:
        os.sched_getparam(2147483647)
    except OSError as x:
        e = x
    print(type(e).__name__, e.errno, e.strerror, e.filename, e.args, isinstance(e, ProcessLookupError))
