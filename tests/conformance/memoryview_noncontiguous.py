# SPDX-License-Identifier: GPL-3.0-or-later
# Stepped memoryview slices are strided views of the exporter, not copies, and are not C-contiguous:
# C functions asking for a simple buffer (binascii, zlib, struct, ...) reject them with BufferError.
import binascii
import struct
import zlib

data = bytearray(b'noncontig')
m = memoryview(data)
rev = m[::-2]
print(bytes(rev), rev.tolist(), len(rev), rev.nbytes)
print(rev.strides, rev.c_contiguous, rev.f_contiguous, rev.contiguous, rev.readonly)
print(m.strides, m.c_contiguous, m[2:5].contiguous)
print(m[::2][1:].tobytes(), m[::2][::2].tobytes(), m[::2][::2].strides, m[::-1][::-1].strides)
print(m[::4][:1].contiguous, m[5:5:2].contiguous, m[::-1].contiguous, m[::-1].tobytes())

# writes through a strided view reach the exporter
rev[0] = ord('G')
m[::4][1] = ord('O')
print(data, rev[0], rev[-1])
m[1::2] = b'1234'
print(data)

for name, function in [('b2a_hex', binascii.b2a_hex), ('hexlify', binascii.hexlify),
                       ('b2a_base64', binascii.b2a_base64), ('a2b_hex', binascii.a2b_hex),
                       ('crc32', binascii.crc32), ('zlib.crc32', zlib.crc32),
                       ('zlib.compress', zlib.compress)]:
    try:
        function(rev)
        print(name, 'accepted')
    except (BufferError, TypeError) as e:
        print(name, type(e).__name__, e)
try:
    struct.unpack('5B', rev)
except BufferError as e:
    print('struct.unpack', 'BufferError', e)
try:
    rev.cast('b')
except TypeError as e:
    print('cast', e)

# contiguous views, and one-item strided views, are still accepted
print(binascii.b2a_hex(m[2:6]), binascii.b2a_hex(m[::9]), m[5:5:2].tobytes(), binascii.b2a_hex(memoryview(b'abc')))
print(binascii.b2a_hex(bytes(rev)), rev.hex())

ro = memoryview(b'abcdef')[::2]
print(ro.readonly, ro.tobytes(), ro == b'ace', hash(ro) == hash(b'ace'))
try:
    ro[0] = 1
except TypeError as e:
    print('TypeError', e)

# Q1b T9: the byte consumers over eight view shapes; contiguity is about the stride, not the format
import array
import base64
import codecs
import hashlib
import io
import os
import socket
import tempfile


def show(label, f, text=True):
    try:
        print(label, '->', repr(f()))
    except BaseException as e:
        print(label, '!!', type(e).__name__ + (':' if text else ''), e if text else '')


def operator_iadd(x, y):
    x += y
    return x


def with_pipe(mk):
    r, w = os.pipe()
    try:
        os.write(w, mk())
        os.close(w)
        w = None
        return os.read(r, 99)
    finally:
        os.close(r)
        if w is not None:
            os.close(w)


def with_socketpair(use):
    a, b = socket.socketpair()
    try:
        return use(a, b)
    finally:
        a.close()
        b.close()


def sock_send(mk):
    def use(a, b):
        a.send(mk())
        return b.recv(99)
    return with_socketpair(use)


def sock_recv_into(mk):
    def use(a, b):
        a.send(b'ZZ')
        return b.recv_into(mk())
    return with_socketpair(use)


def file_write(mk):
    f = tempfile.TemporaryFile()
    try:
        f.write(mk())
        f.seek(0)
        return f.read()
    finally:
        f.close()


def file_readinto(mk):
    f = tempfile.TemporaryFile()
    try:
        f.write(b'ZZZZ')
        f.seek(0)
        return f.readinto(mk())
    finally:
        f.close()


def bio_write(mk):
    f = io.BytesIO()
    f.write(mk())
    return f.getvalue()


def update_hash(mk):
    h = hashlib.sha256()
    h.update(mk())
    return h.hexdigest()[:8]


def extend_bytearray(mk):
    x = bytearray()
    x.extend(mk())
    return x


def frombytes(mk):
    x = array.array('B')
    x.frombytes(mk())
    return x.tolist()


def assign_slice(mk):
    x = bytearray(b'xy')
    x[0:1] = mk()
    return x


VIEWS = (
    ('step2', lambda: memoryview(b'abcdefgh')[::2]),
    ('rev', lambda: memoryview(b'abcdefgh')[::-1]),
    ('step2 rw', lambda: memoryview(bytearray(b'abcdefgh'))[::2]),
    ('typed step2', lambda: memoryview(array.array('h', [1, 2, 3, 4]))[::2]),
    ('typed rev', lambda: memoryview(array.array('h', [1, 2, 3, 4]))[::-1]),
    ('one item rev', lambda: memoryview(b'a')[::-1]),
    ('empty step2', lambda: memoryview(b'')[::2]),
    ('contig', lambda: memoryview(b'abcdefgh')[2:6]),
)
# (label, consumer, print the message): the writers' messages differ by lane and are left out
CONSUMERS = (
    ('bytes()', lambda mk: bytes(mk()), True),
    ('bytearray()', lambda mk: bytearray(mk()), True),
    ('tobytes', lambda mk: mk().tobytes(), True),
    ('list', lambda mk: list(mk()), True),
    ('hex', lambda mk: mk().hex(), True),
    ('bytes ==', lambda mk: b'aceg' == mk(), True),
    ('array(B, view)', lambda mk: array.array('B', mk()).tolist(), True),
    ('memoryview()', lambda mk: memoryview(mk()).tolist(), True),
    ('bytearray slice assign', assign_slice, True),
    ('bytes +', lambda mk: b'x' + mk(), True),
    ('bytes.fromhex +', lambda mk: bytes.fromhex('00') + mk(), True),
    ('bytearray +=', lambda mk: operator_iadd(bytearray(b'x'), mk()), True),
    ('bytearray.extend', extend_bytearray, True),
    ('bytes.join', lambda mk: b'-'.join([mk(), mk()]), True),
    ('bytes.find', lambda mk: b'zzaceg'.find(mk()), True),
    ('in bytes', lambda mk: mk() in b'zzaceg', True),
    ('bytearray.count', lambda mk: bytearray(b'aceg').count(mk()), True),
    ('startswith', lambda mk: b'aceg'.startswith(mk()), True),
    ('endswith', lambda mk: b'aceg'.endswith(mk()), True),
    ('bytes.replace', lambda mk: b'aceg'.replace(mk(), b'!'), True),
    ('bytes.translate', lambda mk: b'a'.translate(None, mk()), True),
    ('bytes.split', lambda mk: b'aceg'.split(mk()), True),
    ('bytes.strip', lambda mk: b'aceg'.strip(mk()), True),
    ('bytes.partition', lambda mk: b'aceg'.partition(mk())[::2], True),
    ('int.from_bytes', lambda mk: int.from_bytes(mk(), 'little'), True),
    ('str()', lambda mk: str(mk(), 'latin-1'), True),
    ('codecs.decode', lambda mk: codecs.decode(mk(), 'latin-1'), True),
    ('codecs.latin_1_decode', lambda mk: codecs.latin_1_decode(mk()), True),
    ('sha256', lambda mk: hashlib.sha256(mk()).hexdigest()[:8], True),
    ('sha256.update', update_hash, True),
    ('md5', lambda mk: hashlib.md5(mk()).hexdigest()[:8], True),
    ('crc32', lambda mk: zlib.crc32(mk()), True),
    ('adler32', lambda mk: zlib.adler32(mk()), True),
    ('zlib.compress', lambda mk: zlib.decompress(zlib.compress(mk())), True),
    ('hexlify', lambda mk: binascii.hexlify(mk()), True),
    ('b2a_base64', lambda mk: binascii.b2a_base64(mk()), True),
    ('b64encode', lambda mk: base64.b64encode(mk()), True),
    ('struct.unpack', lambda mk: struct.unpack('%dB' % mk().nbytes, mk()), True),
    ('struct.unpack_from', lambda mk: struct.unpack_from('B', mk(), 0), True),
    ('struct.pack_into', lambda mk: struct.pack_into('B', mk(), 0, 65), False),
    ('BytesIO.write', bio_write, True),
    ('BytesIO()', lambda mk: io.BytesIO(mk()).getvalue(), True),
    ('BytesIO.readinto', lambda mk: io.BytesIO(b'ZZZZ').readinto(mk()), False),
    ('BufferedReader.readinto', lambda mk: io.BufferedReader(io.BytesIO(b'ZZZZ')).readinto(mk()), False),
    ('file write', file_write, True),
    ('file readinto', file_readinto, False),
    ('os.write', with_pipe, True),
    ('socket.send', sock_send, True),
    ('socket.recv_into', sock_recv_into, False),
    ('array.frombytes', frombytes, True),
    ('cast B', lambda mk: mk().cast('B').tolist(), True),
)
import re
import hmac


def released_view():
    m = memoryview(b'abcdef')[::2]
    m.release()
    return m


def re_rows(mk):
    return (bool(re.search(b'a', mk())), re.findall(b'.', mk()), re.sub(b'b', b'!', mk()), re.split(b'c', mk()),
            [x.group() for x in re.finditer(b'.', mk())], bool(re.fullmatch(b'.*', mk())), bool(re.compile(b'.').match(mk())))


# (label, consumer): every consumer of a simple buffer says the released view is released, whatever its stride
RELEASED = (
    ('bytes()', lambda mk: bytes(mk())),
    ('find', lambda mk: b'abc'.find(mk())),
    ('in', lambda mk: mk() in b'abc'),
    ('strip', lambda mk: b'abc'.strip(mk())),
    ('replace', lambda mk: b'abc'.replace(mk(), b'x')),
    ('removeprefix', lambda mk: b'abc'.removeprefix(mk())),
    ('maketrans', lambda mk: bytes.maketrans(mk(), mk())),
    ('codecs.decode', lambda mk: codecs.decode(mk(), 'latin-1')),
    ('codecs.utf_8_decode', lambda mk: codecs.utf_8_decode(mk())),
    ('sha256', lambda mk: hashlib.sha256(mk()).hexdigest()),
    ('hmac.new', lambda mk: hmac.new(b'k', mk(), 'sha256').hexdigest()),
    ('frombytes', frombytes),
    ('crc32', lambda mk: zlib.crc32(mk())),
    ('hexlify', lambda mk: binascii.hexlify(mk())),
    ('struct.unpack_from', lambda mk: struct.unpack_from('0s', mk())),
    ('BytesIO.write', bio_write),
    ('file write', file_write),
    ('os.write', with_pipe),
    ('pickle.loads', lambda mk: pickle_loads(mk())),
)


def pickle_loads(m):
    import pickle
    return pickle.loads(m)


print('== released strided')
for label, consumer in RELEASED:
    show('released ' + label, lambda: consumer(released_view))

# re takes only a simple buffer as its subject; the CJK codecs too
for shape, make in VIEWS:
    show(shape + ' re', lambda: re_rows(make))
    show(shape + ' gbk', lambda: codecs.decode(make(), 'gbk'))
    show(shape + ' codecs.gbk.decode', lambda: codecs.lookup('gbk').decode(make()))

for shape, make in VIEWS:
    print('==', shape, make().contiguous, len(make()))
    for label, consumer, text in CONSUMERS:
        show(shape + ' ' + label, lambda: consumer(make), text)

# a read-only target is refused before anything is consumed from the source
READONLY = (
    ('bytes', lambda: b'ab'),
    ('ro rev one', lambda: memoryview(b'ab')[::-1][:1]),
    ('ro offset', lambda: memoryview(b'abcdef')[2:5]),
    ('ro cast', lambda: memoryview(b'abcdefgh').cast('I')),
    ('strided rw', lambda: memoryview(bytearray(b'abcdef'))[::2]),
)
for name, mk in READONLY:
    print('==', name)
    bio = io.BytesIO(b'zzzzzz')
    show(name + ' BytesIO.readinto', lambda: bio.readinto(mk()))
    print(name, 'BytesIO left', bio.read())
    brd = io.BufferedReader(io.BytesIO(b'zzzzzz'))
    show(name + ' BufferedReader.readinto', lambda: brd.readinto(mk()))
    print(name, 'BufferedReader left', brd.read())
    brd = io.BufferedReader(io.BytesIO(b'zzzzzz'))
    show(name + ' BufferedReader.readinto1', lambda: brd.readinto1(mk()))
    print(name, 'BufferedReader1 left', brd.read())
    f = tempfile.TemporaryFile(buffering=0)
    try:
        f.write(b'zzzzzz')
        f.seek(0)
        show(name + ' FileIO.readinto', lambda: f.readinto(mk()))
        print(name, 'FileIO tell', f.tell())
    finally:
        f.close()
    a, b = socket.socketpair()
    try:
        a.send(b'qq')
        show(name + ' recv_into', lambda: b.recv_into(mk()))
        print(name, 'socket left', b.recv(99))
    finally:
        a.close()
        b.close()
    if os.name == 'posix' and hasattr(os, 'readinto'):
        r, w = os.pipe()
        try:
            os.write(w, b'qq')
            show(name + ' os.readinto', lambda: os.readinto(r, mk()), False)
            print(name, 'pipe left', os.read(r, 99))
        finally:
            os.close(r)
            os.close(w)
