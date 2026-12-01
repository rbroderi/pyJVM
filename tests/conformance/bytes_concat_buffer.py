from array import array


def show(label, fn):
    try:
        print(label, repr(fn()))
    except Exception as e:
        print(label, "raises", type(e).__name__, e)


def aug():
    b = b''
    b += array('b', b'ab')
    return b


def aug_ba():
    ba = bytearray(b'x')
    ref = ba
    ba += array('b', b'ab')
    return ba, ba is ref


class R:
    def __radd__(self, other):
        return 'radd'


show("b += array", aug)
show("b'x' + array", lambda: b'x' + array('b', b'ab'))
show("len", lambda: len(b'x' + array('i', [1])))
show("type bytes", lambda: type(b'x' + array('b', b'a')).__name__)
show("bytearray + array", lambda: bytearray(b'x') + array('b', b'ab'))
show("type bytearray", lambda: type(bytearray(b'x') + array('b', b'a')).__name__)
show("bytearray += array", aug_ba)
show("bytes + memoryview", lambda: b'x' + memoryview(b'ab'))
show("bytes + list", lambda: b'x' + [1])
show("bytes + str", lambda: b'x' + 'a')
show("bytes + None", lambda: b'x' + None)
show("bytes + int", lambda: b'x' + 1)
show("bytearray + list", lambda: bytearray(b'x') + [1])
show("bytes + R", lambda: b'x' + R())
show("array + bytes", lambda: array('b', b'ab') + b'x')
class SubB(bytes):
    pass


show("bytes + subclass", lambda: b'a' + SubB(b'z'))
show("bytes + bytes",lambda: b'a' + b'b')
show("bytes + bytearray", lambda: b'a' + bytearray(b'b'))
show("bytearray + bytes", lambda: bytearray(b'a') + b'b')
