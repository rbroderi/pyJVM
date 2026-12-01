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


# 20. class keyword arguments
class MetaK(type):
    def __new__(m, name, bases, ns, **kw):
        return super().__new__(m, name, bases, ns)

    def __init__(cls, name, bases, ns, **kw):
        super().__init__(name, bases, ns)


class WithIS:
    def __init_subclass__(cls, flag=None, **kw):
        super().__init_subclass__(**kw)
        cls.flag = flag


show("20 MetaA('X',(),{},kw=1)", lambda: MetaA("X", (), {}, kw=1))
show("20 type('X',(),{},kw=1)", lambda: type("X", (), {}, kw=1))
show("20 class X(kw=1)", lambda: exec("class X(kw=1): pass"))
show("20 class X(metaclass=MetaA, kw=1)", lambda: exec("class X(metaclass=MetaA, kw=1): pass", {"MetaA": MetaA}))
show("20 class X(metaclass=MetaK, kw=1)", lambda: exec("class X(metaclass=MetaK, kw=1): pass", {"MetaK": MetaK}))
show("20 class X(WithIS, flag=3)", lambda: (exec("class X(WithIS, flag=3): pass", ns := {"WithIS": WithIS}), ns["X"].flag)[1])
show("20 class X(WithIS, flag=3, other=1)", lambda: exec("class X(WithIS, flag=3, other=1): pass", {"WithIS": WithIS}))
show("20 object.__init_subclass__(a=1)", lambda: object.__init_subclass__(a=1))
show("20 class X(int, kw=1)", lambda: exec("class X(int, kw=1): pass"))
show("20 class X(Exception, kw=1)", lambda: exec("class X(Exception, kw=1): pass"))
show("20 types.new_class kw", lambda: types.new_class("X", (), {"kw": 1}))



sys.stdout.flush()
