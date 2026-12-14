# SPDX-License-Identifier: GPL-3.0-or-later
# _bz2 round trips (plan q2g2 G2-10). The compressed bytes need not equal libbzip2's, so the case prints what they
# decompress to, never the bytes themselves; the two streams below were made by CPython's libbzip2.
import bz2
from _bz2 import BZ2Compressor, BZ2Decompressor

HELLO = b'BZh91AY&SY\x191e=\x00\x00\x00\x81\x00\x02D\xa0\x00!\x9ah3M\x073\x8b\xb9"\x9c(H\x0c\x98\xb2\x9e\x80'
ABC = b'BZh11AY&SY\x95\xd0Dk\x00\x01\xf3\x81\x008\x00 \x000\xcc\t\xaai\xaaA\xd5 \xd5 \xf1w$S\x85\t\t]\x04F\xb0'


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


print(sorted(n for n in dir(__import__('_bz2')) if not n.startswith('__')))
print(bz2.decompress(HELLO), bz2.decompress(ABC) == b'abc' * 1000)
print(bz2.decompress(HELLO + ABC) == b'hello' + b'abc' * 1000)

samples = [b'', b'x', b'hello', b'\x00' * 5000, lcg(3000), textish(20000), bytes(range(256)) * 40]
for level in (1, 5, 9):
    for s in samples:
        c = BZ2Compressor(level)
        data = c.compress(s) + c.flush()
        ok = bz2.decompress(data) == s
        d = BZ2Decompressor()
        out = d.decompress(data + b'TAIL')
        print(level, len(s), data[:4], ok, out == s, d.eof, d.needs_input, d.unused_data)

# chunked compression: many small compress() calls give one stream
c = BZ2Compressor(9)
parts = [c.compress(textish(20000)[i:i + 777]) for i in range(0, 20000, 777)]
parts.append(c.flush())
print(bz2.decompress(b''.join(parts)) == textish(20000))

# a stream of two blocks at level 1 (more than 100k of input)
big = textish(250000)
data = bz2.compress(big, 1)
print(bz2.decompress(data) == big)

# the module-level helpers over _bz2
print(bz2.decompress(bz2.compress(b'spam' * 100)) == b'spam' * 100)
print(bz2.decompress(bz2.compress(b'a') + bz2.compress(b'b')))
print(bz2.decompress(HELLO + b'\x00\x00'))
print(bz2.compress(b'', 9) == b'BZh9\x17rE8P\x90\x00\x00\x00\x00')
