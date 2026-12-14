# SPDX-License-Identifier: GPL-3.0-or-later
# _bz2 errors and object surface (plan q2g2 G2-10): argument errors, corrupt streams, use after an error, after the
# end and after flush, read-only members, subclassing and pickling. The texts are the same on 3.13, 3.14 and 3.15 but
# for setting unused_data (3.15 names the member).
import pickle
import _bz2
from _bz2 import BZ2Compressor, BZ2Decompressor

HELLO = b'BZh91AY&SY\x191e=\x00\x00\x00\x81\x00\x02D\xa0\x00!\x9ah3M\x073\x8b\xb9"\x9c(H\x0c\x98\xb2\x9e\x80'


def t(f, *a, **k):
    try:
        print(repr(f(*a, **k)))
    except BaseException as e:
        print(type(e).__name__, e)


# constructors
for args in [(0,), (10,), (-1,), ('a',), (1.5,), (None,), (2 ** 70,), (1, 2)]:
    t(BZ2Compressor, *args)
t(lambda: type(BZ2Compressor(True)).__name__)
t(BZ2Compressor, compresslevel=5)
t(BZ2Decompressor, 1)
t(BZ2Decompressor, x=1)

# compressor
c = BZ2Compressor()
t(c.compress, 'str')
t(c.compress, None)
t(c.compress)
t(c.compress, b'a', b'b')
t(c.compress, data=b'a')
t(lambda: len(c.compress(bytearray(b'abc'))))
c.flush()
t(c.flush)
t(c.compress, b'x')

# decompress arguments
d = BZ2Decompressor()
t(d.decompress)
t(d.decompress, b'', 1, 2)
t(d.decompress, b'', 1, max_length=2)
t(d.decompress, b'', foo=1)
t(d.decompress, b'', 2 ** 63)
t(d.decompress, b'', 1.0)
t(d.decompress, b'', None)
t(d.decompress, 'text')
print(d.eof, d.needs_input)

# corrupt streams: OSError, then unusable
for bad in [b'junk', b'BZh0', b'BZh9' + b'\x00' * 20, HELLO[:-6] + b'\x00\x00\x00\x00\x00\x00',
            HELLO[:20] + bytes([HELLO[20] ^ 0xFF]) + HELLO[21:],
            # a selector value >= nGroups (test_bz2's test_decompress_after_data_error): fails without more input
            bytes.fromhex("425a6839314159265359000000000000007fffff000000000000000000000000"
                          "00000000000000000000000000000000000000e0370000000000000000000000"
                          "000000000000000000000000000000000000000000000000000083f3")]:
    d = BZ2Decompressor()
    t(d.decompress, bad)
    print(d.eof, d.needs_input, d.unused_data)
    t(d.decompress, b'')
    t(d.decompress, HELLO)
t(__import__('bz2').decompress, b'BZh9junk')

# after the end
d = BZ2Decompressor()
d.decompress(HELLO)
t(d.decompress, b'')
t(d.decompress, b'x')

# members and attributes
d = BZ2Decompressor()
for name in ('eof', 'needs_input', 'unused_data'):
    t(setattr, d, name, 1)
for name in ('eof', 'needs_input'):   # del d.unused_data: pyJVM says "property 'unused_data' has no deleter"
    t(delattr, d, name)
t(setattr, d, 'foo', 1)
t(setattr, c, 'foo', 1)
print(d.__getstate__() if hasattr(d, '__getstate__') else None, d.__init__())

# descriptors on the wrong object
t(BZ2Compressor.compress, d, b'')
t(BZ2Decompressor.decompress, c, b'')

# types
print(BZ2Compressor.__module__, BZ2Compressor.__name__, BZ2Decompressor.__qualname__)
print(BZ2Compressor.__doc__)
print(BZ2Decompressor.__doc__)
try:
    class Sub(BZ2Compressor):
        pass
except TypeError as e:
    print('TypeError', e)
try:
    class Sub2(BZ2Decompressor):
        pass
except TypeError as e:
    print('TypeError', e)
t(setattr, BZ2Compressor, 'x', 1)
for obj in (BZ2Compressor(), BZ2Decompressor()):
    t(pickle.dumps, obj)
    t(pickle.dumps, obj, 0)
    t(obj.__reduce__)
print(BZ2Compressor.__new__(BZ2Compressor).compress(b'a'))
print(BZ2Decompressor.__new__(BZ2Decompressor).decompress(HELLO))

# a bad stream with max_length 0 (or 1) still fails at once, then the decompressor is unusable
for m in (0, 1):
    d = BZ2Decompressor()
    for k in range(3):
        try:
            print(m, k, d.decompress(b'not bz2 data at all', m))
        except (OSError, ValueError) as e:
            print(m, k, type(e).__name__, e, d.eof, d.needs_input)
