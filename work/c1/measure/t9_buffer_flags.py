# C1 ticket 9 (U9): the flags CPython passes to __buffer__ for each consumer, and how often
# __release_buffer__ runs. CPython only; output per lane in buffer_flags-31x.txt.
import binascii
import hashlib
import io
import struct
import sys


class Buf:
    def __init__(self):
        self.log = []

    def __buffer__(self, flags):
        self.log.append(('get', flags))
        return memoryview(b'buf')

    def __release_buffer__(self, view):
        self.log.append(('rel', type(view).__name__))


def probe(label, fn):
    b = Buf()
    try:
        r = fn(b)
        out = repr(r)
    except Exception as e:
        out = 'raises %s: %s' % (type(e).__name__, e)
    print(label, out, b.log)


print(sys.version_info[:2])
probe('bytes()', lambda b: bytes(b))
probe('bytearray()', lambda b: bytearray(b))
probe('memoryview()', lambda b: memoryview(b).tobytes())
probe("b''.join", lambda b: b''.join([b]))
probe("b'-'.join", lambda b: b'-'.join([b, b]))
probe("bytearray().join", lambda b: bytearray(b'-').join([b]))
probe('bytes + obj', lambda b: b'x' + b)
probe('bytearray + obj', lambda b: bytearray(b'x') + b)
probe('bytearray +=', lambda b: (lambda s: (s.__iadd__(b), s)[1])(bytearray(b'x')))
probe('bytearray.extend', lambda b: (lambda s: (s.extend(b), s)[1])(bytearray(b'x')))
probe('startswith', lambda b: b'buffer'.startswith(b))
probe('find', lambda b: b'abufc'.find(b))
probe('in', lambda b: b in b'abufc')
probe('hexlify', lambda b: binascii.hexlify(b))
probe('struct.unpack', lambda b: struct.unpack('3s', b))
probe('BytesIO.write', lambda b: io.BytesIO().write(b))
probe('sha256', lambda b: hashlib.sha256(b).hexdigest()[:8])
probe('int.from_bytes', lambda b: int.from_bytes(b, 'big'))
probe('str(obj, enc)', lambda b: str(b, 'ascii'))
probe('b == obj', lambda b: b'buf' == b)
probe('bytes(memoryview(obj))', lambda b: bytes(memoryview(b)))
