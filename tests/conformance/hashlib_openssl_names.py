# SPDX-License-Identifier: GPL-3.0-or-later
# _hashlib: module names, constructors, HASH/HASHXOF objects. CPython's OpenSSL also lists md5-sha1, ripemd160 and sm3, which
# pyJVM does not have (it raises UnsupportedDigestmodError for them); those three are left out of every list and checked
# only for the error class.
import copy
import pickle
import re
import warnings

import _hashlib
import hashlib

warnings.simplefilter('ignore')
MISSING3 = {'md5-sha1', 'ripemd160', 'sm3'}


def mask(s):
    return re.sub(r'0x[0-9a-fA-F]+', '0xADDR', s)


def t(f, *a, **k):
    try:
        r = f(*a, **k)
        print(mask(repr(r)))
    except Exception as e:
        print(type(e).__name__, mask(str(e)))


print(sorted(n for n in dir(_hashlib) if not n.startswith('__')))
print(sorted(set(_hashlib.openssl_md_meth_names) - MISSING3), type(_hashlib.openssl_md_meth_names).__name__)
print(sorted(set(hashlib.algorithms_available) - MISSING3))
print(sorted(_hashlib._constructors.values()))
print(all(f.__name__ == 'openssl_' + n for f, n in _hashlib._constructors.items()))
print(hashlib.md5.__name__, hashlib.sha1.__name__, hashlib.sha256.__name__, hashlib.sha3_256.__name__, hashlib.blake2b.__name__)
print(_hashlib.get_fips_mode())
print(_hashlib.UnsupportedDigestmodError.__mro__[1].__name__, _hashlib.UnsupportedDigestmodError.__module__)
print(_hashlib.__doc__)

for name in sorted(MISSING3):
    try:
        _hashlib.new(name)
    except _hashlib.UnsupportedDigestmodError:
        pass
    print(name, 'new ok')

# the digests of "abc" through every name and alias spelling
for n in ('md5', 'sha1', 'sha224', 'sha256', 'sha384', 'sha512', 'sha512_224', 'sha512_256', 'sha3_224', 'sha3_256',
          'sha3_384', 'sha3_512', 'blake2b', 'blake2s', 'SHA256', 'Sha-256', 'sha-256', 'SHA3-256', 'sha3-256', 'SHA512-256',
          'SHA-512/256', 'BLAKE2b512', 'blake2s256', 'MD5', 'SHA1', 'SHA-1', 'sha_256', 'whirlpool', 'md4'):
    try:
        h = _hashlib.new(n, b'abc')
        print(n, h.name, h.digest_size, h.block_size, h.hexdigest(), type(h).__name__)
    except Exception as e:
        print(n, type(e).__name__, e)
for n in ('shake_128', 'shake_256', 'SHAKE128'):
    try:
        h = _hashlib.new(n, b'abc')
        print(n, h.name, h.digest_size, h.block_size, h.hexdigest(20), h.digest(3), type(h).__name__)
    except Exception as e:
        print(n, type(e).__name__, e)

# the twelve constructors
for n in sorted(_hashlib._constructors.values()):
    f = getattr(_hashlib, 'openssl_' + n)
    h = f(b'abc')
    print(n, type(h).__name__, h.name, h.digest_size, h.block_size, mask(repr(h)))
    print(f(data=b'abc').name, f(memoryview(b'abc')).name, f(bytearray(b'abc')).name, f(usedforsecurity=False).name)

# types
for c in (_hashlib.HASH, _hashlib.HASHXOF):
    print(c.__name__, c.__module__, c.__qualname__, [b.__name__ for b in c.__mro__])
    t(c)
    t(lambda: type('X', (c,), {})())
    t(setattr, c, 'foo', 1)
t(lambda: type('X', (_hashlib.HMAC,), {}))
t(_hashlib.HMAC)
h = _hashlib.new('sha256', b'abc')
x = _hashlib.new('shake_128', b'abc')
for o in (h, x):
    t(setattr, o, 'foo', 1)
    t(pickle.dumps, o)
    t(copy.copy, o)
    t(copy.deepcopy, o)

# update, copy independence, digest does not consume
h = _hashlib.new('sha256')
h.update(b'abc')
c = h.copy()
h.update(b'def')
print(h.hexdigest(), c.hexdigest(), h.digest() == bytes.fromhex(h.hexdigest()), h.hexdigest() == h.hexdigest())
t(h.update)
t(h.update, 'abc')
t(h.update, 1)
t(h.update, b'a', b'b')
t(h.update, obj=b'a')
t(h.digest, 1)
t(h.hexdigest, 1)
t(h.copy, 1)
x = _hashlib.new('shake_256', b'abc')
y = x.copy()
x.update(b'more')
print(x.digest(10).hex(), y.digest(10).hex(), type(y).__name__, x.hexdigest(0) == '', x.digest(length=4).hex())
t(x.digest)
t(x.hexdigest)
t(x.digest, -1)
t(x.digest, 1 << 64)
t(x.digest, 'a')
t(x.digest, 1.5)
t(x.digest, 1, 2)
t(x.digest, 1, length=2)
t(x.digest, size=1)

# new() argument handling
t(_hashlib.new)
t(_hashlib.new, 1)
t(_hashlib.new, b'sha256')
t(_hashlib.new, None)
t(_hashlib.new, 'nope')
t(_hashlib.new, 'sha256', 'abc')
t(_hashlib.new, 'sha256', b'a', b'b')
t(_hashlib.new, 'sha256', foo=1)
t(_hashlib.new, 'sha256', data=b'abc')
t(_hashlib.new, name='sha256', data=b'abc')
t(_hashlib.new, 'sha256', b'abc', data=b'abc')
t(_hashlib.openssl_sha256, b'a', b'b')
t(_hashlib.openssl_sha256, foo=1)
t(_hashlib.openssl_sha256, 'a')
t(_hashlib.openssl_sha256, None)
t(_hashlib.openssl_sha256, 5)
t(_hashlib.get_fips_mode, 1)
t(_hashlib.compare_digest, b'abc', b'abc')
t(_hashlib.compare_digest, 'abc', 'abd')
t(_hashlib.compare_digest, b'abc', 'abc')
t(_hashlib.compare_digest, 1, 2)
t(_hashlib.compare_digest, b'a')
