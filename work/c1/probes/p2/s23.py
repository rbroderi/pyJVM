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


# 23. method-wrapper types
g23 = gen()
show("23 type(g.__next__)", lambda: type(g23.__next__).__name__)
show("23 type(g).__next__", lambda: type(type(g23).__next__).__name__)
show("23 type(g).__next__(g)", lambda: type(g23).__next__(g23))
show("23 type(g).send/close", lambda: (type(type(g23).send).__name__, type(type(g23).close).__name__))
show("23 g.__next__.__self__ is g", lambda: g23.__next__.__self__ is g23)
show("23 type(g.send)", lambda: type(g23.send).__name__)
show("23 len.__call__", lambda: (type(len.__call__).__name__, len.__call__.__self__ is len))
show("23 f0.__call__", lambda: (type(f0.__call__).__name__, f0.__call__.__self__ is f0))
show("23 C.__call__ / C().m.__call__", lambda: (type(C.__call__).__name__, type(C().m.__call__).__name__))
show("23 types.MethodWrapperType", lambda: (types.MethodWrapperType.__name__, isinstance(g23.__next__, types.MethodWrapperType)))
show("23 finished stored next", lambda: (it := iter(gen()), n := it.__next__, n(), [type(e).__name__ for e in [None]], )[2])
show("23 repr g.__next__", lambda: HEX.sub("0xN", repr(g23.__next__)))
show("23 [].__len__ / (1).__add__ types", lambda: (type([].__len__).__name__, type((1).__add__).__name__, type("".__str__).__name__))



sys.stdout.flush()
