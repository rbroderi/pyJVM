# SPDX-License-Identifier: GPL-3.0-or-later
# _bz2.BZ2Decompressor fed in pieces and limited by max_length (plan q2g2 G2-10): output, eof, needs_input and
# unused_data after each call. Sizes stay small; no output is printed beyond a few bytes.
import bz2
import io
import sys
from _bz2 import BZ2Decompressor

HELLO = b'BZh91AY&SY\x191e=\x00\x00\x00\x81\x00\x02D\xa0\x00!\x9ah3M\x073\x8b\xb9"\x9c(H\x0c\x98\xb2\x9e\x80'


def state(d):
    return (d.eof, d.needs_input, d.unused_data)


def t(f, *a, **k):
    try:
        print(repr(f(*a, **k)))
    except BaseException as e:
        print(type(e).__name__, e)


d = BZ2Decompressor()
print(state(d))
print(d.decompress(b''), state(d))
print(d.decompress(HELLO + b'tail'), state(d))
t(d.decompress, b'')
t(d.decompress, b'more')
print(state(d))

# one byte at a time: the output arrives, the stream ends, and the trailing bytes are unused_data
d = BZ2Decompressor()
out = []
for i in range(len(HELLO)):
    out.append(d.decompress(HELLO[i:i + 1]))
print(b''.join(out), state(d))
d = BZ2Decompressor()
for b in HELLO + b'xyz':
    if d.eof:
        break
    d.decompress(bytes([b]))
print(state(d))

# max_length
d = BZ2Decompressor()
print(d.decompress(HELLO, 2), d.eof)
print(d.decompress(b'', 2), d.eof)
print(d.decompress(b'', -1), state(d))
d = BZ2Decompressor()
print(d.decompress(HELLO, 0), d.eof, d.needs_input)
print(d.decompress(b'', 5), state(d))
d = BZ2Decompressor()
print(d.decompress(HELLO + b'!!', 5), state(d))
d = BZ2Decompressor()
print(d.decompress(HELLO, -7), state(d))
d = BZ2Decompressor()
print(d.decompress(HELLO, sys.maxsize), state(d))
print(bz2.BZ2File(io.BytesIO(HELLO * 3)).read())
d = BZ2Decompressor()
print(d.decompress(bytearray(HELLO), max_length=3), d.eof)
print(d.decompress(data=memoryview(b''), max_length=100), state(d))

# a larger stream read in small limited steps, checking the total
data = bytes(range(256)) * 200
comp = bz2.compress(data, 1)
d = BZ2Decompressor()
got = bytearray()
calls = 0
pos = 0
while not d.eof:
    if d.needs_input:
        chunk = comp[pos:pos + 100]
        pos += 100
    else:
        chunk = b''
    piece = d.decompress(chunk, 1000)
    assert len(piece) <= 1000
    got += piece
    calls += 1
    assert calls < 10000
print(bytes(got) == data, d.unused_data, pos >= len(comp))

# a small bomb: max_length 1 a few times, then stop (the rest of the output is never asked for)
bomb = bz2.compress(b'\x00' * 300000, 9)
d = BZ2Decompressor()
print(len(bomb) < 200, [d.decompress(bomb if i == 0 else b'', 1) for i in range(4)], d.eof, d.needs_input)
del d

# eof and needs_input after every call, fed 1 byte at a time (needs_input is "all input read", even with output
# still held back by max_length)
def steps(raw, max_length, limit):
    comp = bz2.compress(raw)
    d = BZ2Decompressor()
    rows, i = [], 0
    while not d.eof and len(rows) < limit:
        piece = comp[i:i + 1]
        i += len(piece)
        out = d.decompress(piece, max_length)
        rows.append((len(piece), len(out), d.eof, d.needs_input))
    runs = []
    for r in rows:
        if runs and runs[-1][0] == r:
            runs[-1][1] += 1
        else:
            runs.append([r, 1])
    print(len(rows), d.eof, runs)
steps(b'\x00' * 3000, -1, 4000)
steps(b'\x00' * 3000, 1, 4000)
steps(b'x', 0, 60)
steps(b'x', 1, 60)
steps(b'abc' * 50, 7, 400)

# two decompressors interleaved
a, b = BZ2Decompressor(), BZ2Decompressor()
print(a.decompress(HELLO[:20]), b.decompress(HELLO[:10]), a.decompress(HELLO[20:]), b.decompress(HELLO[10:]))
print(state(a), state(b))
