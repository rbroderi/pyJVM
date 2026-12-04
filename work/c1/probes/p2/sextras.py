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


# extras seen in the reports
from unittest import mock
m = mock.Mock()
m.__repr__ = mock.Mock(return_value="<R>")
show("X repr(Mock) after __repr__ assigned", lambda: repr(m))
show("X pprint nested mappingproxy", lambda: pprint.pformat([types.MappingProxyType({"a": {"b": [1, 2]}})], width=10))
show("X sys.version_info", lambda: sys.version_info[:2])
sys.stdout.flush()

sys.stdout.flush()
