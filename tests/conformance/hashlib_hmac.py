# SPDX-License-Identifier: GPL-3.0-or-later
# _hashlib.hmac_new, hmac_digest and HMAC objects, and the hmac module on top of them. Vectors: RFC 2202 (md5, sha1),
# RFC 4231 (sha2), NIST sample data (sha3); the rest is compared with CPython's own output.
import hmac
import re
import warnings

import _hashlib
import hashlib

warnings.simplefilter('ignore')


def mask(s):
    return re.sub(r'0x[0-9a-fA-F]+', '0xADDR', s)


def t(f, *a, **k):
    try:
        r = f(*a, **k)
        print(mask(r.hex() if isinstance(r, bytes) else repr(r)))
    except Exception as e:
        print(type(e).__name__, mask(str(e)))


# RFC 2202 test case 1 and 2, RFC 4231 test case 1 and 2
print(_hashlib.hmac_digest(b'\x0b' * 16, b'Hi There', 'md5').hex())
print(_hashlib.hmac_digest(b'\x0b' * 20, b'Hi There', 'sha1').hex())
print(_hashlib.hmac_digest(b'Jefe', b'what do ya want for nothing?', 'sha1').hex())
for n in ('sha224', 'sha256', 'sha384', 'sha512'):
    print(n, _hashlib.hmac_digest(b'\x0b' * 20, b'Hi There', n).hex())
    print(n, _hashlib.hmac_digest(b'Jefe', b'what do ya want for nothing?', n).hex())
# RFC 4231 test case 6: a key of 131 bytes, longer than the block of sha256 (64) and of sha512 (128)
big = b'\xaa' * 131
msg = b'Test Using Larger Than Block-Size Key - Hash Key First'
for n in ('sha256', 'sha512', 'sha3_256', 'sha3_512', 'blake2b', 'blake2s', 'sha512_256'):
    print(n, 'bigkey', _hashlib.hmac_digest(big, msg, n).hex())
    print(n, 'hashed', _hashlib.hmac_digest(hashlib.new(n, big).digest(), msg, n).hex())
    print(n, 'empty', _hashlib.hmac_digest(b'', b'', n).hex())
    print(n, 'long', _hashlib.hmac_digest(b'k' * 300, b'm' * 1000, n).hex())
# NIST HMAC-SHA3 sample: key 00..., first vector of the FIPS 202 examples
print(_hashlib.hmac_digest(bytes(range(28)), b'Sample message for keylen<blocklen', 'sha3_224').hex())
print(_hashlib.hmac_digest(bytes(range(32)), b'Sample message for keylen=blocklen', 'sha3_256').hex())

# HMAC objects
h = _hashlib.hmac_new(b'key', b'msg', 'sha256')
print(mask(repr(h)), type(h).__name__, h.name, h.digest_size, h.block_size, h.hexdigest(), h.digest().hex())
c = h.copy()
c.update(b'more')
print(h.hexdigest() == _hashlib.hmac_digest(b'key', b'msg', 'sha256').hex(), c.hexdigest() == _hashlib.hmac_digest(b'key', b'msgmore', 'sha256').hex(), h.hexdigest() == c.hexdigest())
h.update(b'more')
print(h.hexdigest() == c.hexdigest(), h.hexdigest() == h.hexdigest(), h.digest() == bytes.fromhex(h.hexdigest()))
for n in ('md5', 'sha1', 'sha3_256', 'blake2b', 'blake2s', 'sha512_224', 'SHA256'):
    o = _hashlib.hmac_new(b'k', b'm', n)
    print(n, o.name, o.digest_size, o.block_size, mask(repr(o)))
print(_hashlib.hmac_new(bytearray(b'k'), memoryview(b'm'), 'sha1').hexdigest())
print(_hashlib.hmac_new(b'k', None, 'sha1').hexdigest(), _hashlib.hmac_new(b'k', digestmod='sha1').hexdigest())
# digestmod given as a constructor
for d in (_hashlib.openssl_sha256, hashlib.sha256, hashlib.sha3_256, _hashlib.openssl_md5):
    print(d.__name__, _hashlib.hmac_new(b'k', b'm', d).name, _hashlib.hmac_digest(b'k', b'm', d).hex())
print(_hashlib.hmac_new(key=b'k', msg=b'm', digestmod='sha1').hexdigest())
print(_hashlib.hmac_digest(key=b'k', msg=b'm', digest='sha1').hex())

# the hmac module over _hashlib
print(hmac.new(b'k', b'm', 'sha256').hexdigest())
print(hmac.new(b'k', b'm', hashlib.sha256).hexdigest(), hmac.new(b'k', b'm', hashlib.sha256).name)
print(hmac.digest(b'k', b'm', 'sha256').hex(), hmac.digest(b'k', b'm', hashlib.sha1).hex())
print(hmac.compare_digest(b'abc', b'abc'), hmac.compare_digest('abc', 'abd'), hmac.compare_digest(bytearray(b'a'), b'a'))
mac = hmac.new(b'k', digestmod='sha1')
mac.update(b'a')
mac.update(b'b')
print(mac.hexdigest(), hmac.new(b'k', b'ab', 'sha1').hexdigest(), mac.copy().hexdigest())

# errors
t(h.update)
t(h.update, msg=b'a')
t(h.update, 'a')
t(h.update, b'a', b'b')
t(h.digest, 1)
t(h.hexdigest, 1)
t(h.copy, 1)
t(_hashlib.hmac_new)
t(_hashlib.hmac_new, b'k')
t(_hashlib.hmac_new, b'k', b'm')
t(_hashlib.hmac_new, 'k', b'm', 'sha256')
t(_hashlib.hmac_new, b'k', 'm', 'sha256')
t(_hashlib.hmac_new, b'k', b'm', 'nope')
t(_hashlib.hmac_new, b'k', b'm', 5)
t(_hashlib.hmac_new, b'k', b'm', None)
t(_hashlib.hmac_new, b'k', b'm', len)
t(_hashlib.hmac_new, b'k', b'm', b'sha256')
t(_hashlib.hmac_new, b'k', b'm', 'shake_128')
t(_hashlib.hmac_new, b'k', b'm', _hashlib.openssl_shake_128)
t(_hashlib.hmac_digest, b'k', b'm')
t(_hashlib.hmac_digest, b'k', 'm', 'sha1')
t(_hashlib.hmac_digest, 'k', b'm', 'sha1')
t(_hashlib.hmac_digest, b'k', b'm', None)
t(_hashlib.hmac_digest, b'k', b'm', 'nope')
t(_hashlib.hmac_digest, b'k', b'm', 'shake_256')
t(_hashlib.HMAC)
t(lambda: type('X', (_hashlib.HMAC,), {}))
t(setattr, h, 'foo', 1)

# a fresh import of _hashlib is a second module instance with its own types; the first keeps working with its own
import sys
old = _hashlib
sys.modules.pop('_hashlib')
import _hashlib as fresh
sys.modules['_hashlib'] = old
print(fresh is old, fresh.HASH is old.HASH, fresh.HMAC is old.HMAC,
      fresh.UnsupportedDigestmodError is old.UnsupportedDigestmodError)
t(hmac.new, b'k', b'', 'nope')
try:
    old.new('nope')
except Exception as e:
    print(type(e) is old.UnsupportedDigestmodError, type(e) is fresh.UnsupportedDigestmodError, type(e).__name__)
try:
    old.hmac_new(b'k', b'', digestmod='nope')
except Exception as e:
    print(type(e) is old.UnsupportedDigestmodError, type(e) is fresh.UnsupportedDigestmodError)
try:
    fresh.new('nope')
except Exception as e:
    print(type(e) is old.UnsupportedDigestmodError, type(e) is fresh.UnsupportedDigestmodError)
print(type(old.new('md5')) is old.HASH, type(fresh.new('md5')) is fresh.HASH, type(fresh.new('md5')) is old.HASH)
print(fresh.hmac_new(b'k', b'm', 'sha1').hexdigest() == old.hmac_new(b'k', b'm', 'sha1').hexdigest())
