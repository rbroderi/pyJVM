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


# 24. type.__call__
class MetaC(type):
    def __call__(cls, *a, **kw):
        return type.__call__(cls, *a, **kw)


class KW(metaclass=MetaC):
    def __init__(self, a, b=0):
        self.a, self.b = a, b


show("24 type.__call__(cls, **kw)", lambda: (k := KW(a=1, b=2), k.a, k.b)[1:])
show("24 type.__call__(cls, 1, b=2)", lambda: (k := KW(1, b=2), k.a, k.b)[1:])
show("24 super().__call__(**kw)", lambda: (exec("class M(type):\n    def __call__(cls, *a, **kw):\n        return super().__call__(*a, **kw)\nclass K(metaclass=M):\n    def __init__(self, a=0): self.a = a\nr = K(a=5).a", ns := {}), ns["r"])[1])
show("24 MetaA(5)", lambda: MetaA(5))
show("24 MetaA(1,2,3)", lambda: MetaA(1, 2, 3))
show("24 MetaA()", lambda: MetaA())
show("24 type(1,2)", lambda: type(1, 2))
show("24 type.__call__(int, '5')", lambda: type.__call__(int, "5"))
show("24 type.__call__(dict, a=1)", lambda: type.__call__(dict, a=1))
show("24 type.__call__(KW)", lambda: type.__call__(KW))
show("24 MetaA('X', (), {}, 1)", lambda: MetaA("X", (), {}, 1))
show("24 bad meta init", lambda: type("MI", (type,), {"__init__": lambda cls: None})("X", (), {}))


sys.stdout.flush()
