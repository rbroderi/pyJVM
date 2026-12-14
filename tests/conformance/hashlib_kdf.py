# SPDX-License-Identifier: GPL-3.0-or-later
# _hashlib.pbkdf2_hmac and _hashlib.scrypt with the RFC 6070 (PBKDF2-HMAC-SHA1), RFC 7914 (scrypt) and RFC 7914-style
# PBKDF2-HMAC-SHA256 vectors. Sizes stay small: scrypt uses n <= 1024 and r*p small.
import hashlib
import warnings

import _hashlib

warnings.simplefilter('ignore')


def t(f, *a, **k):
    try:
        r = f(*a, **k)
        print(r.hex() if isinstance(r, bytes) else repr(r))
    except Exception as e:
        print(type(e).__name__, e)


# RFC 6070
for p, s, c, dk in ((b'password', b'salt', 1, 20), (b'password', b'salt', 2, 20), (b'password', b'salt', 4096, 20),
                    (b'passwordPASSWORDpassword', b'saltSALTsaltSALTsaltSALTsaltSALTsalt', 4096, 25),
                    (b'pass\0word', b'sa\0lt', 4096, 16)):
    print(c, _hashlib.pbkdf2_hmac('sha1', p, s, c, dk).hex())
# RFC 7914 section 11: PBKDF2-HMAC-SHA256 (P="passwd", S="salt", c=1, dkLen=64)
print(_hashlib.pbkdf2_hmac('sha256', b'passwd', b'salt', 1, 64).hex())
print(_hashlib.pbkdf2_hmac('sha256', b'Password', b'NaCl', 80000, 64).hex())
print(_hashlib.pbkdf2_hmac('sha256', b'password', b'salt', 1).hex())
for n in ('md5', 'sha224', 'sha256', 'sha384', 'sha512', 'sha3_256', 'blake2b', 'blake2s', 'SHA1', 'sha512_256'):
    print(n, _hashlib.pbkdf2_hmac(n, b'password', b'salt', 3).hex(), _hashlib.pbkdf2_hmac(n, b'', b'', 2, 7).hex())
print(_hashlib.pbkdf2_hmac('sha512', b'password', b'salt', 3, 130).hex())
print(_hashlib.pbkdf2_hmac('sha256', memoryview(b'password'), bytearray(b'salt'), 1, 4).hex())
print(_hashlib.pbkdf2_hmac(hash_name='sha256', password=b'p', salt=b's', iterations=1, dklen=4).hex())
print(_hashlib.pbkdf2_hmac('sha256', b'password', b'salt', iterations=1, dklen=None).hex())
print(hashlib.pbkdf2_hmac('sha256', b'password', b'salt', 2, 10).hex())

# RFC 7914 section 12 scrypt vectors (the third one needs 16 MiB and is left out)
print(_hashlib.scrypt(b'', salt=b'', n=16, r=1, p=1, dklen=64).hex())
print(_hashlib.scrypt(b'password', salt=b'NaCl', n=1024, r=8, p=16, dklen=64, maxmem=2 * 1024 * 1024).hex())
print(_hashlib.scrypt(b'', salt=b'', n=16, r=1, p=1, dklen=8).hex())
print(_hashlib.scrypt(b'password', salt=b'salt', n=16, r=1, p=1).hex())
print(_hashlib.scrypt(b'password', salt=b'salt', n=16, r=2, p=3, dklen=100).hex())
print(_hashlib.scrypt(b'password', salt=b'salt', n=2, r=1, p=1, dklen=4).hex())
print(_hashlib.scrypt(memoryview(b'password'), salt=bytearray(b'salt'), n=4, r=1, p=1, dklen=5, maxmem=0).hex())
print(_hashlib.scrypt(password=b'', salt=b'', n=16, r=1, p=1, dklen=3).hex())
print(hashlib.scrypt(b'password', salt=b'salt', n=8, r=2, p=1, dklen=16).hex())

# errors (texts differ per lane; CPython's own are compared)
t(_hashlib.pbkdf2_hmac, 'sha256', b'password', b'salt', 0)
t(_hashlib.pbkdf2_hmac, 'sha256', b'password', b'salt', -1)
t(_hashlib.pbkdf2_hmac, 'sha256', b'password', b'salt', 1, 0)
t(_hashlib.pbkdf2_hmac, 'sha256', b'password', b'salt', 1, -1)
t(_hashlib.pbkdf2_hmac, 'sha256', b'password', b'salt', 1 << 70)
t(_hashlib.pbkdf2_hmac, 'sha256', b'password', b'salt', 1, 1 << 70)
t(_hashlib.pbkdf2_hmac, 'sha256', b'password', b'salt', 1.5)
t(_hashlib.pbkdf2_hmac, 'sha256', b'password', b'salt', 1, 1.5)
t(_hashlib.pbkdf2_hmac, 'sha256', b'password', b'salt', '1')
t(_hashlib.pbkdf2_hmac, 'sha256', 'password', b'salt', 1)
t(_hashlib.pbkdf2_hmac, 'sha256', b'password', 'salt', 1)
t(_hashlib.pbkdf2_hmac, 'nope', b'password', b'salt', 1)
t(_hashlib.pbkdf2_hmac, 'shake_128', b'password', b'salt', 1)
t(_hashlib.pbkdf2_hmac, b'sha256', b'password', b'salt', 1)
t(_hashlib.pbkdf2_hmac, 5, b'password', b'salt', 1)
t(_hashlib.pbkdf2_hmac, 'sha256', b'password', b'salt')
t(_hashlib.pbkdf2_hmac)
t(_hashlib.pbkdf2_hmac, 'sha256', b'password', b'salt', 1, 4, 5)
