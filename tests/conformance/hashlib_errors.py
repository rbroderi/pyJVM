# SPDX-License-Identifier: GPL-3.0-or-later
# _hashlib.scrypt argument and limit errors (texts differ per lane and per OS: CPython's own are compared). Every call is
# refused before any memory is allocated, or uses n, r and p that need under a few KiB.
import warnings

import _hashlib

warnings.simplefilter('ignore')


def t(f, *a, **k):
    try:
        r = f(*a, **k)
        print(r.hex() if isinstance(r, bytes) else repr(r))
    except Exception as e:
        print(type(e).__name__, e)


S = dict(salt=b'salt')
t(_hashlib.scrypt, b'password', salt=b'salt', n=16, r=1, p=1, dklen=100)
t(_hashlib.scrypt, b'password', salt=b'salt', n=2, r=1, p=1, dklen=4)
# n
for n in (3, 1, 0, -2, 1 << 70, 1 << 40, 16.0, '16', None):
    t(_hashlib.scrypt, b'password', n=n, r=1, p=1, **S)
# r and p
for r in (0, -1, 1 << 70, 1 << 40, 1 << 31, 1000000):
    t(_hashlib.scrypt, b'password', n=16, r=r, p=1, **S)
for p in (0, -1, 1 << 70, 1 << 40, 1 << 31, 1000000000):
    t(_hashlib.scrypt, b'password', n=16, r=1, p=p, **S)
t(_hashlib.scrypt, b'password', n=16, r=1000000, p=1000000, **S)
# dklen and maxmem
for d in (0, -1, 1 << 40, 1 << 70, 1.5, None):
    t(_hashlib.scrypt, b'password', n=16, r=1, p=1, dklen=d, **S)
for m in (-1, 1, 2000, 2200, 1 << 40, 1 << 70, None, 2 ** 31, 2 ** 31 - 1):
    t(_hashlib.scrypt, b'password', n=16, r=1, p=1, maxmem=m, **S)
# the default limit (32 MiB) and explicit ones, refused before allocating
t(_hashlib.scrypt, b'password', n=1 << 20, r=8, p=1, **S)
t(_hashlib.scrypt, b'password', n=1 << 20, r=8, p=1, maxmem=1 << 20, **S)
t(_hashlib.scrypt, b'password', n=1 << 14, r=8, p=1, maxmem=1 << 20, **S)
t(_hashlib.scrypt, b'password', n=1 << 20, r=1, p=1, **S)
t(_hashlib.scrypt, b'password', n=1 << 30, r=1, p=1, maxmem=1 << 30, **S)
t(_hashlib.scrypt, b'password', n=2, r=1 << 30, p=1, maxmem=2 ** 31 - 1, **S)
t(_hashlib.scrypt, b'password', n=2, r=1, p=1 << 30, maxmem=2 ** 31 - 1, **S)
# arguments
t(_hashlib.scrypt, 'password', n=16, r=1, p=1, **S)
t(_hashlib.scrypt, b'password', n=16, r=1, p=1, salt='salt')
t(_hashlib.scrypt, b'password', n=16, r=1, p=1, salt=None)
t(_hashlib.scrypt, b'password', n=16, r=1, p=1)
t(_hashlib.scrypt, b'password', r=1, p=1, **S)
t(_hashlib.scrypt, b'password', n=16, p=1, **S)
t(_hashlib.scrypt, b'password', n=16, r=1, **S)
t(_hashlib.scrypt, b'password', b'salt', 16, 1, 1)
t(_hashlib.scrypt)
t(_hashlib.scrypt, b'', n=16, r=1, p=1, foo=1, **S)
t(_hashlib.scrypt, b'', n=16, r=1, p=1, dklen=3, **S)
t(_hashlib.scrypt, b'', n=16, r=1, p=1, password=b'', **S)
# OpenSSL: n must be below 2 ** (16 * r); refused before any memory is allocated
t(_hashlib.scrypt, b'p', salt=b's', n=2 ** 16, r=1, p=1, dklen=8)
t(_hashlib.scrypt, b'p', salt=b's', n=2 ** 17, r=1, p=1, maxmem=2 ** 30, dklen=8)
t(_hashlib.scrypt, b'p', salt=b's', n=2 ** 16, r=1, p=1, maxmem=2 ** 30, dklen=8)
# keywords for compare_digest
t(_hashlib.compare_digest, b'a', b'a', x=1)
t(_hashlib.compare_digest, a=1)
