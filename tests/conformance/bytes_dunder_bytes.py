import array


def show(label, fn):
    try:
        print(label, repr(fn()))
    except Exception as e:
        print(label, "raises", type(e).__name__, e)


class B:
    def __bytes__(self):
        return b'ok'


class BS:
    def __bytes__(self):
        return 'no'


class All:
    def __bytes__(self):
        return b'bytes'

    def __index__(self):
        return 3

    def __iter__(self):
        return iter([1, 2])


class SB(str):
    def __bytes__(self):
        return b'sb'


class BB(bytes):
    def __bytes__(self):
        return b'sub'


class Sub(bytes):
    pass


class Boom:
    def __bytes__(self):
        raise KeyError('boom')


class O:
    pass


class Ret(bytes):
    pass


class RetSub:
    def __bytes__(self):
        return Ret(b'retsub')


show("B", lambda: bytes(B()))
show("BS", lambda: bytes(BS()))
show("All", lambda: bytes(All()))
show("SB", lambda: bytes(SB('x')))
show("BB", lambda: bytes(BB(b'x')))
show("Boom", lambda: bytes(Boom()))
show("RetSub", lambda: bytes(RetSub()))
o = O()
o.__bytes__ = lambda: b'inst'
show("instance only", lambda: bytes(o))
show("bytearray(B)", lambda: bytearray(B()))
show("bytes(B, enc)", lambda: bytes(B(), 'utf-8'))
show("bytes.__new__", lambda: bytes.__new__(bytes, B()))
show("%b", lambda: b'%b' % B())
show("object()", lambda: bytes(object()))
show("1.5", lambda: bytes(1.5))
show("None", lambda: bytes(None))
show("bytes('x')", lambda: bytes('x'))
show("bytearray('x')", lambda: bytearray('x'))
show("['a']", lambda: bytes(['a']))
show("[256]", lambda: bytes([256]))
show("-1", lambda: bytes(-1))
show("5", lambda: bytes(5))
show("[1, 2]", lambda: bytes([1, 2]))
show("str enc", lambda: bytes('x', 'utf-8'))
show("memoryview", lambda: bytes(memoryview(b'mv')))
show("Sub", lambda: bytes(Sub(b'plain')))
show("bytearray bytes", lambda: bytes(bytearray(b'ba')))
show("array", lambda: bytes(array.array('b', b'ar')))
show("type", lambda: type(bytes(B())).__name__)
show("RetSub type", lambda: type(bytes(RetSub())).__name__)


class Outer:
    class BS:
        def __bytes__(self):
            return 'no'


class Modded:
    __module__ = 'mymod'

    def __bytes__(self):
        return 3


show("nested", lambda: bytes(Outer.BS()))
show("module", lambda: bytes(Modded()))
show("len", lambda: bytes(len))
show("bound method", lambda: bytes([].append))
