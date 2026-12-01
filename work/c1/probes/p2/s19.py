# SPDX-License-Identifier: GPL-3.0-or-later
# C1 planning probe: one line per behaviour, no sockets, no network, no subprocesses, no files.
import array
import enum
import inspect
import pickle
import pprint
import sys
import types
import warnings


def show(label, fn):
    try:
        r = fn()
        print(label, "->", r if not isinstance(r, str) else r[:200])
    except BaseException as e:
        print(label, "-> EXC", type(e).__name__, str(e)[:200])


def f0(a, b=1, /, c=2, *args, d, e=3, **kw):
    x = 1
    return x


def gen():
    yield 1


async def co():
    pass


async def agen():
    yield 1


def outer():
    v = 1

    def inner():
        return v
    return inner


class C:
    async def am(self):
        pass

    def m(self):
        "doc"


import re
HEX = re.compile(r"0x[0-9a-fA-F]+")
class MetaA(type):
    pass


# 19. subclasses of staticmethod / classmethod / property
class S(staticmethod):
    pass


class CMx(classmethod):
    pass


class Px(property):
    pass


class SI(staticmethod):
    def __init__(self, fn, tag=None):
        super().__init__(fn)
        self.tag = tag


class Host:
    pass


for _nm, _mk in (("s", lambda: S(len)), ("c", lambda: CMx(lambda cls: cls.__name__)), ("p", lambda: Px(lambda self: 7))):
    try:
        setattr(Host, _nm, _mk())
    except BaseException as _e:
        print("19 Host." + _nm, "-> EXC", type(_e).__name__, _e)


def host_in_body():
    ns = {"S": S, "CMx": CMx, "Px": Px}
    exec("class H2:\n    s = S(len)\n    c = CMx(lambda cls: cls.__name__)\n    p = Px(lambda self: 7)\nr = (H2.s('ab'), H2().s('abc'), H2.c(), H2().p)", ns)
    return ns["r"]


show("19 descriptors in class body", host_in_body)


show("19 S(len)", lambda: S(len)("abc"))
show("19 type(S(len))", lambda: type(S(len)).__name__)
show("19 Host.s / Host().s", lambda: (Host.s("ab"), Host().s("abc")))
show("19 Host.c", lambda: (Host.c(), Host().c()))
show("19 Host().p", lambda: Host().p)
show("19 SI kw", lambda: SI(len, tag="t").tag)
show("19 SI pos", lambda: (SI(len, "t").tag, SI(len, "t")("ab")))
show("19 S(fn=len)", lambda: S(fn=len))
show("19 SN __new__ only", lambda: type("SN", (staticmethod,), {"__new__": lambda c, f, t: staticmethod.__new__(c, f)})(len, 1)("abc"))
show("19 S()", lambda: S())
show("19 S(len).__func__/__wrapped__", lambda: (S(len).__func__ is len, S(len).__wrapped__ is len))
show("19 isinstance", lambda: (isinstance(S(len), staticmethod), isinstance(Host.__dict__["c"], classmethod)))
show("19 staticmethod()", lambda: staticmethod())
show("19 S(len, 1)", lambda: S(len, 1))



sys.stdout.flush()
