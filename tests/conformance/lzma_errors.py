# SPDX-License-Identifier: GPL-3.0-or-later
# _lzma errors and object surface (plan q2g2 G2-11): argument errors and their converters (3.13 words them
# differently), corrupt streams and the decoder's state after an error, use after the end and after flush, read-only
# members, LZMAError, is_check_supported, subclassing and pickling.
import pickle
import _lzma
from _lzma import LZMACompressor as C, LZMADecompressor as D, LZMAError

XZ_CRC64 = b'\xfd7zXZ\x00\x00\x04\xe6\xd6\xb4F\x02\x00!\x01\x16\x00\x00\x00t/\xe5\xa3\xe0\x00 \x00\x12]\x004\x19I\xee\x8d\xe9\x14\x8aj\xa5\xd6\xbc\x1b\x84_\x18\x00\x00\x00\x00\x00\xe3\xa2\xd7~\xc9Fz\xed\x00\x01.!Y\xac\xe8g\x1f\xb6\xf3}\x01\x00\x00\x00\x00\x04YZ'
ALONE = b']\x00\x00\x80\x00\xff\xff\xff\xff\xff\xff\xff\xff\x004\x19I\xee\x8d\xe9\x14\x8aj\xa5\xd6\xbc\x1b\x84\xc1g\x83\xff\xff\xd1\xc7\x00\x00'
RAW2 = b'\xe0\x00 \x00\x12]\x004\x19I\xdb\x85\\cx\x8b}\n2.\x80\xa1$\x80\x00\x00'


def t(f, *a, **k):
    try:
        r = f(*a, **k)
        print(type(r).__name__ if isinstance(r, (C, D)) else repr(r))
    except BaseException as e:
        print(type(e).__name__, e)


def state(d):
    return (d.eof, d.needs_input, d.check, d.unused_data)


print(LZMAError.__mro__, LZMAError.__module__, LZMAError.__doc__, isinstance(LZMAError('x'), Exception))
print(C.__module__, D.__module__, C.__name__, D.__qualname__)
print(sorted(n for n in vars(C) if not n.startswith('__')), sorted(n for n in vars(D) if not n.startswith('__')))
print(_lzma.is_check_supported.__doc__)
print([_lzma.is_check_supported(i) for i in range(-1, 18)])
t(_lzma.is_check_supported, 'a')
t(_lzma.is_check_supported, 2 ** 40)
t(_lzma.is_check_supported)
t(_lzma.is_check_supported, 1, 2)
t(_lzma.is_check_supported, check_id=1)
t(_lzma._encode_filter_properties)
t(_lzma._encode_filter_properties, {}, 1)
t(_lzma._decode_filter_properties, 1)
t(_lzma._decode_filter_properties, 1, b'', 3)
t(_lzma._decode_filter_properties, x=1)

# constructors
for a, k in [((), {'format': 3.45}), ((), {'check': ''}), (([],), {}), ((), {'format': _lzma.FORMAT_AUTO}), ((7,), {}),
             ((), {'preset': 1, 'filters': []}), ((1, 2, 3, 4, 5), {}), ((), {'bogus': 1}), ((), {'format': 2 ** 31}),
             ((), {'format': 2 ** 64}), ((), {'format': -2 ** 31 - 1}), ((2, 1), {}), ((2, 0), {}), ((3,), {}), ((3, 4), {}),
             ((), {'preset': 1.0}), ((), {'preset': True}), ((), {'check': 0}), ((), {'check': -1}), ((3,), {'check': -1, 'filters': [{'id': 33, 'preset': 1}]})]:
    t(C, *a, **k)
for a, k in [(((),), {}), ((), {'memlimit': b'qw'}), ((), {'memlimit': -1}), ((), {'memlimit': 2 ** 64}), ((), {'memlimit': 2 ** 64 - 1}),
             ((3,), {'filters': 'zzz'}), ((3,), {'memlimit': 1 << 24}), ((), {'filters': []}), ((3,), {}), ((9,), {}),
             ((9,), {'filters': []}), ((9,), {'memlimit': 1.5}), ((1, 2, 3, 4), {}), ((), {'bogus': 1}), ((), {'format': 'x'}),
             ((), {'format': 2 ** 40}), ((2, None, None), {}), ((), {'memlimit': None, 'format': 1})]:
    t(D, *a, **k)

# compressor methods
c = C()
t(c.compress)
t(c.compress, b'', b'')
t(c.compress, data=b'')
t(c.compress, 'str')
t(c.flush, b'')
t(c.flush, x=1)
print(len(c.compress(b'abc')), len(c.flush()) > 0)
t(c.flush)
t(c.compress, b'x')
t(C.compress, D(), b'')
t(C.flush, D())

# decompressor methods
d = D()
t(d.decompress)
t(d.decompress, b'', b'')
t(d.decompress, b'', 1, 2)
t(d.decompress, b'', 1, max_length=2)
t(d.decompress, b'', x=1)
t(d.decompress, b'', 2 ** 63)
t(d.decompress, b'', 'a')
t(d.decompress, b'', None)
t(d.decompress, 'text')
t(d.decompress, data=b'', max_length=3)
print(state(d))
t(D.decompress, C(_lzma.FORMAT_RAW, filters=[{'id': 33, 'preset': 1}]), b'')
for name in ('eof', 'check', 'needs_input', 'unused_data', 'x'):
    t(setattr, d, name, 1)
for name in ('eof', 'check'):   # del d.unused_data: pyJVM says "property 'unused_data' has no deleter"
    t(delattr, d, name)

# corrupt streams: LZMAError, then "Internal error" (a memory limit error repeats)
bad_xz = bytearray(XZ_CRC64)
bad_xz[30] ^= 0x55
bad_check = bytearray(XZ_CRC64)
bad_check[-28] ^= 0x01
for fmt, bad in [(0, b'this is not a valid lzma stream'), (0, b'x' * 40), (1, b'this is not a valid lzma stream'), (2, b'\xff' * 20),
                 (1, b'\xfd7zXZ\x00\x00\x04\xff\xff\xff\xff' + b'x' * 10), (1, b'\xfd7zXZ\x00\x01\x04' + b'\x00' * 9),
                 (0, b'\xfd7zXZ\x00\x00\x02' + b'\x00' * 30), (0, bytes(bad_xz)), (0, bytes(bad_check)), (0, RAW2),
                 (1, XZ_CRC64[:12] + b'\x02\x00\x22' + b'\x00' * 30), (2, b'\x5d\x00\x00\x80\x00' + b'\xff' * 8 + b'\x01' * 10)]:
    d = D(fmt)
    t(d.decompress, bad)
    print(state(d))
    t(d.decompress, b'')
    t(d.decompress, XZ_CRC64)
    print(state(d))
d = D(memlimit=1024)
t(d.decompress, XZ_CRC64)
t(d.decompress, b'')
print(state(d))

# after the end
d = D()
print(d.decompress(XZ_CRC64 + b'more'), state(d))
t(d.decompress, b'')
t(d.decompress, b'x', 0)
print(state(d))
d = D()
print(d.decompress(b'\x00' * 40), state(d))
t(d.decompress, b'\x00')

# subclassing, pickling, instance dict
for cls in (C, D):
    t(type, 'Sub', (cls,), {})
    t(pickle.dumps, cls() if cls is D else cls(preset=0))
    t(lambda: (cls() if cls is D else cls(preset=0)).__reduce__())
    t(lambda: (cls() if cls is D else cls(preset=0)).__reduce_ex__(0))
    t(lambda: vars(cls() if cls is D else cls(preset=0)))
t(lambda: D.__new__(D).decompress(b''))
t(lambda: D.__new__(C))
print(C.__doc__.splitlines()[0], D.__doc__.splitlines()[0])
print(_lzma.__doc__, callable(C.compress), callable(D.decompress))
