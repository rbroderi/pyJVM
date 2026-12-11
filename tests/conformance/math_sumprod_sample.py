# SPDX-License-Identifier: GPL-3.0-or-later
# Item 5 acceptance sample: math.sumprod over three seeded random families, printed as one digest per block of
# 200 inputs (so a diff against CPython names the block). The families are those of sp_check.py.
import hashlib
import math
import random


def run(p, q):
    try:
        r = math.sumprod(p, q)
    except Exception as exc:
        return type(exc).__name__ + ':' + str(exc)
    return type(r).__name__ + ':' + (r.hex() if type(r) is float else repr(r))


def sample_sp(r):
    k = r.randint(2, 6)
    p = [r.choice([r.random(), r.uniform(-1, 1), 2 ** 64 + r.randint(0, 9), -2 ** 64, r.randint(-5, 5), 0.1]) for _ in range(k)]
    q = [r.choice([r.random(), 1.0, 3, r.uniform(-1, 1), 2 ** 64]) for _ in range(k)]
    return p, q


def sample_wide(r):
    k = r.randint(0, 8)
    def v():
        c = r.randrange(14)
        if c == 0: return r.random()
        if c == 1: return r.uniform(-1e16, 1e16)
        if c == 2: return r.randint(-9, 9)
        if c == 3: return r.choice([2 ** 31 - 1, 2 ** 31, -2 ** 31, -2 ** 31 - 1, 2 ** 30, 46341, 46340, 65536])
        if c == 4: return r.choice([2 ** 63 - 1, 2 ** 63, -2 ** 63, -2 ** 63 - 1, 2 ** 62, 3037000500, 3037000499, 2 ** 32])
        if c == 5: return r.choice([2 ** 64 + r.randint(0, 9), -2 ** 64, 2 ** 53 + 1, 2 ** 1024, -2 ** 2000])
        if c == 6: return r.choice([True, False])
        if c == 7: return r.choice([0.1, 1e308, -1e308, 5e-324, 1e-200, 1e200, -0.0, 0.0])
        if c == 8: return r.choice([float('inf'), float('-inf'), float('nan')]) if r.random() < 0.3 else r.random()
        if c == 9: return r.uniform(-1, 1) * 2.0 ** r.randint(-60, 60)
        if c == 10: return r.randint(-2 ** 40, 2 ** 40)
        if c == 11: return 1.0
        if c == 12: return r.randint(-2 ** 20, 2 ** 20)
        return float(r.randint(-1000, 1000))
    return [v() for _ in range(k)], [v() for _ in range(k)]


def sample_flt(r):
    k = r.randint(2, 12)
    p, q = [], []
    for _ in range(k):
        e = r.randint(-300, 300)
        x = r.uniform(-1, 1) * 2.0 ** e
        y = r.uniform(-1, 1) * 2.0 ** r.randint(-300 - min(e, 0), 300 - max(e, 0))
        p.append(x); q.append(y)
        if r.random() < 0.5:
            p.append(-x); q.append(y * (1 + r.choice([0, 2 ** -52, -2 ** -53])))
    return p, q


BLOCK = 200
for name, gen, n, seed in (('sp', sample_sp, 20000, 5), ('wide', sample_wide, 40000, 7), ('flt', sample_flt, 20000, 11)):
    r = random.Random(seed)
    inputs = hashlib.sha256()
    for start in range(0, n, BLOCK):
        h = hashlib.sha256()
        for _ in range(BLOCK):
            p, q = gen(r)
            inputs.update(repr((p, q)).encode())
            h.update(run(p, q).encode())
            h.update(b'\n')
        print(name, start, h.hexdigest()[:16])
    print(name, 'inputs', inputs.hexdigest()[:16])
