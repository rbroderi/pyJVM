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


# 22. PEP 688 __buffer__
class Buf:
    def __init__(self):
        self.released = 0

    def __buffer__(self, flags):
        return memoryview(b"buf")

    def __release_buffer__(self, view):
        self.released += 1


class BufBad:
    def __buffer__(self, flags):
        return b"notmv"


show("22 bytes(Buf())", lambda: bytes(Buf()))
show("22 bytearray(Buf())", lambda: bytearray(Buf()))
show("22 memoryview(Buf())", lambda: bytes(memoryview(Buf())))
show("22 released after bytes()", lambda: (b := Buf(), bytes(b), b.released)[2])
show("22 b'' + Buf()", lambda: b"x" + Buf())
show("22 b''.join([Buf()])", lambda: b"".join([Buf()]))
show("22 bytes(BufBad())", lambda: bytes(BufBad()))
show("22 bytes.__buffer__", lambda: bytes(b"ab".__buffer__(0)))
show("22 collections.abc.Buffer", lambda: (isinstance(Buf(), __import__("collections.abc").abc.Buffer), isinstance(b"", __import__("collections.abc").abc.Buffer)))
show("22 inspect.BufferFlags", lambda: int(inspect.BufferFlags.SIMPLE))
show("22 struct/binascii with Buf", lambda: __import__("binascii").hexlify(Buf()))
show("22 open().write(Buf())", lambda: __import__("io").BytesIO().write(Buf()))



class BufW:
    def __init__(self):
        self.data = bytearray(b'abc'); self.log = []
    def __buffer__(self, flags):
        self.log.append(('buf', int(flags)))
        return memoryview(self.data)
    def __release_buffer__(self, view):
        self.log.append('rel')
def mv_cycle():
    b = BufW(); m = memoryview(b); first = bytes(m); ro = m.readonly; m.release(); return first, ro, b.log, type(m.obj).__name__ if False else None
show('22 memoryview cycle', mv_cycle)
show('22 memoryview(Buf()).obj is obj', lambda: (b := Buf(), memoryview(b).obj is b)[1])
show('22 with memoryview', lambda: (b := BufW(), [bytes(m) for m in [memoryview(b)]], b.log)[1:])
show('22 bytearray += Buf', lambda: (ba := bytearray(b'x'), ba.extend(Buf()), ba)[2])
show('22 bytes.join / startswith / in', lambda: (b'-'.join([Buf(), Buf()]), b'buffer'.startswith(Buf()), ))
show('22 int.from_bytes(Buf())', lambda: int.from_bytes(Buf(), 'big'))
show('22 hashlib', lambda: __import__('hashlib').sha256(Buf()).hexdigest()[:8])
show('22 struct.unpack', lambda: __import__('struct').unpack('3s', Buf()))
show('22 str(Buf(), ascii)', lambda: str(Buf(), 'ascii'))
show('22 bytes(Buf raising)', lambda: bytes(type('BR', (), {'__buffer__': lambda s, f: (_ for _ in ()).throw(KeyError('k'))})()))
show('22 __bytes__ wins over __buffer__', lambda: bytes(type('BW', (), {'__buffer__': lambda s, f: memoryview(b'buf'), '__bytes__': lambda s: b'byt'})()))
show('22 release raising', lambda: bytes(type('RR', (), {'__buffer__': lambda s, f: memoryview(b'buf'), '__release_buffer__': lambda s, v: 1/0})()))
sys.stdout.flush()
