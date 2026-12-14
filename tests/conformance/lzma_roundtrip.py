# SPDX-License-Identifier: GPL-3.0-or-later
# _lzma round trips (plan q2g2 G2-11): every format, check, preset (PRESET_EXTREME on small inputs only) and filter
# chain. The compressed bytes need not equal liblzma's, so the case prints the SHA-256 of what they decompress to; the
# streams below were made by CPython's liblzma.
import hashlib
import _lzma
from _lzma import LZMACompressor, LZMADecompressor

HELLO = b'hello lzma ' * 3
XZ_NONE = b'\xfd7zXZ\x00\x00\x00\xff\x12\xd9A\x02\x00!\x01\x16\x00\x00\x00t/\xe5\xa3\xe0\x00 \x00\x12]\x004\x19I\xee\x8d\xe9\x14\x8aj\xa5\xd6\xbc\x1b\x84_\x18\x00\x00\x00\x00\x00\x00\x01&!Q&1\xaf\x06r\x9ez\x01\x00\x00\x00\x00\x00YZ'
XZ_CRC32 = b'\xfd7zXZ\x00\x00\x01i"\xde6\x02\x00!\x01\x16\x00\x00\x00t/\xe5\xa3\xe0\x00 \x00\x12]\x004\x19I\xee\x8d\xe9\x14\x8aj\xa5\xd6\xbc\x1b\x84_\x18\x00\x00\x00\x00\x00\xae\x0b\x1cw\x00\x01*!]i\x84\x03\x90B\x99\r\x01\x00\x00\x00\x00\x01YZ'
XZ_CRC64 = b'\xfd7zXZ\x00\x00\x04\xe6\xd6\xb4F\x02\x00!\x01\x16\x00\x00\x00t/\xe5\xa3\xe0\x00 \x00\x12]\x004\x19I\xee\x8d\xe9\x14\x8aj\xa5\xd6\xbc\x1b\x84_\x18\x00\x00\x00\x00\x00\xe3\xa2\xd7~\xc9Fz\xed\x00\x01.!Y\xac\xe8g\x1f\xb6\xf3}\x01\x00\x00\x00\x00\x04YZ'
XZ_SHA256 = b"\xfd7zXZ\x00\x00\n\xe1\xfb\x0c\xa1\x02\x00!\x01\x16\x00\x00\x00t/\xe5\xa3\xe0\x00 \x00\x12]\x004\x19I\xee\x8d\xe9\x14\x8aj\xa5\xd6\xbc\x1b\x84_\x18\x00\x00\x00\x00\x00[\r\xc6\xef\xda\x99\x19\x172>a\x9d\x84\x8e\xb1\xce\xcc_B\xf3\x8a\xe7\xb0[\xde\xb7\xf7'\xf6\xcc\xedb\x00\x01F!\xf6M\xcc\xca\x18\x9bK\x9a\x01\x00\x00\x00\x00\nYZ"
XZ_EMPTY = b'\xfd7zXZ\x00\x00\x04\xe6\xd6\xb4F\x00\x00\x00\x00\x1c\xdfD!\x1f\xb6\xf3}\x01\x00\x00\x00\x00\x04YZ'
ALONE = b']\x00\x00\x80\x00\xff\xff\xff\xff\xff\xff\xff\xff\x004\x19I\xee\x8d\xe9\x14\x8aj\xa5\xd6\xbc\x1b\x84\xc1g\x83\xff\xff\xd1\xc7\x00\x00'
RAW1 = b'\x004\x19I\xee\x8d\xe9\x14\x8aj\xa5\xd6\xbc\x1b\x84\xc1g\x83\xff\xff\xd1\xc7\x00\x00'
RAW2 = b'\xe0\x00 \x00\x12]\x004\x19I\xdb\x85\\cx\x8b}\n2.\x80\xa1$\x80\x00\x00'
RAW_DELTA = b'\xe0\x00\x7f\x00\x10]\x00\x00\x00RP\n\xa0\x85\xc0\xc9A\x8b8\xdd\xb0\x00\x00\x00'


def lcg(n, seed=12345):
    out = bytearray()
    x = seed
    for _ in range(n):
        x = (x * 1103515245 + 12345) & 0x7FFFFFFF
        out.append((x >> 16) & 0xFF)
    return bytes(out)


def textish(n):
    words = [b'alpha', b'beta', b'gamma', b'delta', b'\n', b' ', b'zeta', b'eta']
    r = lcg(n)
    out = bytearray()
    i = 0
    while len(out) < n:
        out += words[r[i % len(r)] % len(words)]
        i += 1
    return bytes(out[:n])


def sha(b):
    return hashlib.sha256(b).hexdigest()[:16]


def decode(data, *a, **k):
    d = LZMADecompressor(*a, **k)
    out = d.decompress(data)
    return sha(out), len(out), d.check, d.eof, d.needs_input, d.unused_data


print(sorted(n for n in dir(_lzma) if not n.startswith('__')))
print([(n, getattr(_lzma, n)) for n in sorted(dir(_lzma)) if n.isupper()])

# streams made by liblzma, in every format the decoder knows
for name, data in [('none', XZ_NONE), ('crc32', XZ_CRC32), ('crc64', XZ_CRC64), ('sha256', XZ_SHA256), ('empty', XZ_EMPTY)]:
    print(name, decode(data + b'tail'), decode(data, _lzma.FORMAT_XZ))
print(sha(HELLO), decode(ALONE + b'tail'), decode(ALONE, _lzma.FORMAT_ALONE))
print(decode(RAW1 + b'x', _lzma.FORMAT_RAW, filters=[{'id': _lzma.FILTER_LZMA1}]))
print(decode(RAW2 + b'x', _lzma.FORMAT_RAW, filters=[{'id': _lzma.FILTER_LZMA2}]))
print(decode(RAW_DELTA, _lzma.FORMAT_RAW, filters=[{'id': _lzma.FILTER_DELTA, 'dist': 4}, {'id': _lzma.FILTER_LZMA2}]),
      sha(bytes(range(64)) * 2))

samples = [b'', b'x', HELLO, b'\x00' * 3000, lcg(2000), textish(12000)]


def roundtrip(label, comp_args, dec_args, s):
    c = LZMACompressor(**comp_args)
    data = c.compress(s) + c.flush()
    d = LZMADecompressor(**dec_args)
    out = d.decompress(data + b'END')
    print(label, len(s), sha(out), out == s, d.eof, d.needs_input, d.check, d.unused_data)


for check in (_lzma.CHECK_NONE, _lzma.CHECK_CRC32, _lzma.CHECK_CRC64, _lzma.CHECK_SHA256):
    for s in samples:
        roundtrip('xz check', {'check': check}, {}, s)
for preset in (0, 1, 3, 6, 0 | _lzma.PRESET_EXTREME, 3 | _lzma.PRESET_EXTREME):
    roundtrip('xz preset', {'preset': preset}, {'format': _lzma.FORMAT_XZ}, textish(3000))
    roundtrip('alone preset', {'format': _lzma.FORMAT_ALONE, 'preset': preset}, {}, textish(3000))
for s in samples:
    roundtrip('alone', {'format': _lzma.FORMAT_ALONE}, {'format': _lzma.FORMAT_ALONE}, s)

chains = [
    [{'id': _lzma.FILTER_LZMA2}],
    [{'id': _lzma.FILTER_LZMA2, 'preset': 1, 'dict_size': 4096, 'lc': 0, 'lp': 2, 'pb': 0}],
    [{'id': _lzma.FILTER_LZMA2, 'mode': _lzma.MODE_NORMAL, 'mf': _lzma.MF_BT4, 'nice_len': 64, 'depth': 12}],
    [{'id': _lzma.FILTER_LZMA2, 'mode': _lzma.MODE_FAST, 'mf': _lzma.MF_HC4, 'nice_len': 8}],
    [{'id': _lzma.FILTER_DELTA, 'dist': 2}, {'id': _lzma.FILTER_LZMA2, 'preset': 6 | _lzma.PRESET_EXTREME}],
    [{'id': _lzma.FILTER_IA64, 'start_offset': 0x100}, {'id': _lzma.FILTER_LZMA2}],
    [{'id': _lzma.FILTER_DELTA, 'dist': 4}, {'id': _lzma.FILTER_X86, 'start_offset': 0x40}, {'id': _lzma.FILTER_LZMA2, 'preset': 4, 'lc': 2}],
    [{'id': _lzma.FILTER_ARM}, {'id': _lzma.FILTER_ARMTHUMB, 'start_offset': 2}, {'id': _lzma.FILTER_POWERPC, 'start_offset': 8},
     {'id': _lzma.FILTER_LZMA2, 'preset': 2}],
    [{'id': _lzma.FILTER_SPARC, 'start_offset': 4}, {'id': _lzma.FILTER_X86, 'start_offset': 0xFFFFFFFF}, {'id': _lzma.FILTER_LZMA2}],
]
code = bytes((i * 7) & 0xFF for i in range(1500)) + b'\xe8\x00\x01\x00\x00' * 40 + lcg(500)
for f in chains:
    roundtrip('xz chain', {'filters': f}, {}, code)
    roundtrip('raw chain', {'format': _lzma.FORMAT_RAW, 'filters': f}, {'format': _lzma.FORMAT_RAW, 'filters': f}, code)
for f in ([{'id': _lzma.FILTER_LZMA1}], [{'id': _lzma.FILTER_LZMA1, 'preset': 1, 'lc': 1, 'lp': 1, 'pb': 1}],
          [{'id': _lzma.FILTER_DELTA}, {'id': _lzma.FILTER_LZMA1}]):
    roundtrip('raw lzma1', {'format': _lzma.FORMAT_RAW, 'filters': f}, {'format': _lzma.FORMAT_RAW, 'filters': f}, textish(2000))
roundtrip('alone lzma1', {'format': _lzma.FORMAT_ALONE, 'filters': [{'id': _lzma.FILTER_LZMA1, 'dict_size': 5000}]},
          {'format': _lzma.FORMAT_ALONE}, textish(2000))
roundtrip('auto lzma1', {'format': _lzma.FORMAT_ALONE, 'filters': [{'id': _lzma.FILTER_LZMA1, 'dict_size': 5000}]}, {}, textish(2000))

# many small compress() calls make one stream; the pieces are only header bytes or b'' until enough data has come
c = LZMACompressor()
parts = [c.compress(textish(12000)[i:i + 777]) for i in range(0, 12000, 777)]
parts.append(c.flush())
whole = b''.join(parts)
print(len(parts), parts[0][:6], sha(LZMADecompressor().decompress(whole)) == sha(textish(12000)))
print(LZMACompressor().compress(b''), LZMACompressor(_lzma.FORMAT_ALONE).compress(b''))
print(LZMACompressor(_lzma.FORMAT_RAW, filters=[{'id': _lzma.FILTER_LZMA2}]).compress(b'x'))
c = LZMACompressor(_lzma.FORMAT_RAW, filters=[{'id': _lzma.FILTER_LZMA2}])
print(c.compress(b'') + c.flush())
c = LZMACompressor(check=_lzma.CHECK_NONE)
data = c.compress(memoryview(b'view')) + c.compress(bytearray(b'array')) + c.flush()
print(LZMADecompressor().decompress(data))

# two streams: the decoder stops after the first, the rest is unused_data
d = LZMADecompressor()
print(d.decompress(XZ_CRC64 + XZ_NONE) == HELLO, d.eof, len(d.unused_data), d.unused_data[:6])
