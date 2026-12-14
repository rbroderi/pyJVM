# SPDX-License-Identifier: GPL-3.0-or-later
# _lzma.LZMADecompressor fed in pieces (plan q2g2 G2-11): FORMAT_AUTO waits for its first byte and never guesses,
# check is CHECK_UNKNOWN until the stream header has been read, unused_data after stream padding, max_length and
# needs_input, the .lzma header checks of FORMAT_AUTO (liblzma's "picky" mode) and of FORMAT_ALONE, and memlimit.
# The streams were made by CPython's liblzma; sizes stay small.
import _lzma
from _lzma import LZMADecompressor, LZMAError

HELLO = b'hello lzma ' * 3
XZ_SHA256 = b"\xfd7zXZ\x00\x00\n\xe1\xfb\x0c\xa1\x02\x00!\x01\x16\x00\x00\x00t/\xe5\xa3\xe0\x00 \x00\x12]\x004\x19I\xee\x8d\xe9\x14\x8aj\xa5\xd6\xbc\x1b\x84_\x18\x00\x00\x00\x00\x00[\r\xc6\xef\xda\x99\x19\x172>a\x9d\x84\x8e\xb1\xce\xcc_B\xf3\x8a\xe7\xb0[\xde\xb7\xf7'\xf6\xcc\xedb\x00\x01F!\xf6M\xcc\xca\x18\x9bK\x9a\x01\x00\x00\x00\x00\nYZ"
XZ_CRC64 = b'\xfd7zXZ\x00\x00\x04\xe6\xd6\xb4F\x02\x00!\x01\x16\x00\x00\x00t/\xe5\xa3\xe0\x00 \x00\x12]\x004\x19I\xee\x8d\xe9\x14\x8aj\xa5\xd6\xbc\x1b\x84_\x18\x00\x00\x00\x00\x00\xe3\xa2\xd7~\xc9Fz\xed\x00\x01.!Y\xac\xe8g\x1f\xb6\xf3}\x01\x00\x00\x00\x00\x04YZ'
ALONE = b']\x00\x00\x80\x00\xff\xff\xff\xff\xff\xff\xff\xff\x004\x19I\xee\x8d\xe9\x14\x8aj\xa5\xd6\xbc\x1b\x84\xc1g\x83\xff\xff\xd1\xc7\x00\x00'


def state(d):
    return (d.eof, d.needs_input, d.check, d.unused_data)


def t(f, *a, **k):
    try:
        print(repr(f(*a, **k)))
    except BaseException as e:
        print(type(e).__name__, e)


# FORMAT_AUTO: nothing is decided before the first byte; check stays CHECK_UNKNOWN until the 12-byte header
for data in (XZ_SHA256, ALONE):
    d = LZMADecompressor()
    print(state(d), d.decompress(b''), state(d))
    out = []
    for i in range(len(data)):
        out.append(d.decompress(data[i:i + 1]))
        if i in (0, 1, 5, 10, 11, 12, 13, 20):
            print(i, state(d))
    print(b''.join(out) == HELLO, state(d))
    t(d.decompress, b'')
    t(d.decompress, b'x')

for fmt in (_lzma.FORMAT_XZ, _lzma.FORMAT_ALONE):
    d = LZMADecompressor(fmt)
    print(fmt, state(d), d.decompress(b''), state(d))

# stream padding and other trailing bytes are unused_data (one stream only, as liblzma without CONCATENATED)
for tail in (b'', b'\x00' * 4, b'\x00' * 8 + b'zz', b'junk', XZ_CRC64):
    d = LZMADecompressor()
    print(d.decompress(XZ_CRC64 + tail) == HELLO, state(d)[:3], len(d.unused_data), d.unused_data[:8])
d = LZMADecompressor()
print(d.decompress(XZ_CRC64[:-1]), state(d))
print(d.decompress(XZ_CRC64[-1:] + b'tail'), state(d))

# max_length: at most that many bytes; needs_input is False while output is held back, or the buffer was filled
for fmt, data in ((_lzma.FORMAT_XZ, XZ_CRC64), (_lzma.FORMAT_ALONE, ALONE)):
    d = LZMADecompressor(fmt)
    print(d.decompress(data, 0), state(d))
    print(d.decompress(b'', 5), state(d))
    print(d.decompress(b'', 7), state(d))
    print(d.decompress(b'', -1), state(d))
    d = LZMADecompressor(fmt)
    print(d.decompress(data + b'tail', len(HELLO)), state(d))
    t(d.decompress, b'')
    d = LZMADecompressor(fmt)
    print(d.decompress(data, len(HELLO) - 1), state(d))
    print(d.decompress(b'', 1), state(d))
    t(d.decompress, b'', 1)
    print(state(d))
d = LZMADecompressor()
print(d.decompress(XZ_CRC64[:30], 3), state(d))
print(d.decompress(XZ_CRC64[30:], 100), state(d))
d = LZMADecompressor()
print(d.decompress(b'', -5), d.decompress(XZ_CRC64, max_length=-5) == HELLO, state(d))

# the .lzma header: FORMAT_AUTO accepts only the dictionary sizes and known sizes an encoder writes
def alone(dict_size, size=0xFFFFFFFFFFFFFFFF, props=0x5D):
    return bytes([props]) + dict_size.to_bytes(4, 'little') + size.to_bytes(8, 'little') + ALONE[13:]


for case in [alone(3), alone(5), alone(0), alone(4096), alone(6144), alone(5000),
             alone(1 << 20, len(HELLO)), alone(1 << 20, 1 << 38), alone(1 << 20, (1 << 38) - 1), alone(1 << 20, props=0xE1),
             alone(1 << 20, props=0x5E), alone(1 << 20, props=0xE0), alone(1 << 20, props=4 * 9 + 1)]:
    for fmt in (_lzma.FORMAT_AUTO, _lzma.FORMAT_ALONE):
        d = LZMADecompressor(fmt)
        try:
            out = d.decompress(case)
            print(fmt, out == HELLO, state(d))
        except LZMAError as e:
            print(fmt, 'LZMAError', e, state(d))
# the header is checked as it arrives: a bad properties byte fails at once, a bad dictionary size after four bytes
for prefix in (b'\xe1', alone(5)[:4], alone(5)[:5], alone(1 << 20, 1 << 38)[:12], alone(1 << 20, 1 << 38)[:13]):
    d = LZMADecompressor()
    t(d.decompress, prefix)
    print(state(d))

# memlimit: compared with the decoder's memory before the decoder is built; the error repeats
for fmt, data in ((_lzma.FORMAT_AUTO, XZ_CRC64), (_lzma.FORMAT_XZ, XZ_CRC64), (_lzma.FORMAT_AUTO, ALONE), (_lzma.FORMAT_ALONE, ALONE)):
    d = LZMADecompressor(fmt, memlimit=1024)
    t(d.decompress, data)
    t(d.decompress, b'')
    print(state(d))
    d = LZMADecompressor(fmt, memlimit=1 << 26)
    print(d.decompress(data) == HELLO, state(d))
    d = LZMADecompressor(fmt, memlimit=0)
    t(d.decompress, data)
# the .lzma limit is checked against the header's dictionary size, even when a smaller known size follows
c = _lzma.LZMACompressor(_lzma.FORMAT_ALONE, filters=[{'id': _lzma.FILTER_LZMA1, 'preset': 1, 'dict_size': 8 << 20}])
body = c.compress(bytes(range(100)) * 33) + c.flush()
sized = body[:5] + (3300).to_bytes(8, 'little') + body[13:]
for fmt in (_lzma.FORMAT_AUTO, _lzma.FORMAT_ALONE):
    d = LZMADecompressor(fmt, memlimit=1 << 20)
    t(d.decompress, sized)
    print(state(d))
    d = LZMADecompressor(fmt, memlimit=16 << 20)
    print(d.decompress(sized) == bytes(range(100)) * 33, state(d))
d = LZMADecompressor(memlimit=1024)
print(d.decompress(XZ_CRC64[:12]), state(d))
t(d.decompress, XZ_CRC64[12:])

# FORMAT_RAW and FORMAT_ALONE know their check (none) before any input
print(LZMADecompressor(_lzma.FORMAT_RAW, filters=[{'id': _lzma.FILTER_LZMA2}]).check, LZMADecompressor(_lzma.FORMAT_ALONE).check)
d = LZMADecompressor.__new__(LZMADecompressor)
print(d.decompress(b''), state(d))
