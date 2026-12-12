import math
from fractions import Fraction

print(math.sumprod([1, 2, 3], [4, 5, 6]))
print(math.sumprod([], []))
print(math.sumprod([0.1, 0.2, 0.3], [1, 1, 1]))
print(math.sumprod([1e100, 1.0, -1e100], [1.0, 1.0, 1.0]))
print(math.sumprod([2 ** 70, 3], [2 ** 70, 5]))
print(math.sumprod([Fraction(1, 3), Fraction(1, 6)], [3, 6]))
print(math.sumprod([True, 2], [3, 4]))
print(math.sumprod([float("inf"), 1.0], [1.0, 1.0]))
print(math.isnan(math.sumprod([float("nan")], [1.0])))
try:
    math.sumprod([1, 2], [1])
except ValueError as exc:
    print(exc)

# Accumulator edge rows (Q1b T1): types, order of evaluation, errors; the C long width follows each OS.
import math
from decimal import Decimal


def show(label, f):
    try:
        r = f()
        print(label, '->', type(r).__name__, repr(r))
    except BaseException as e:
        print(label, '!!', type(e).__name__ + ':', e)


class I(int):
    pass


class F(float):
    pass


class M:
    def __init__(self, v): self.v = v
    def __mul__(self, o): log.append(('mul', self.v, o)); return self.v * o
    def __rmul__(self, o): log.append(('rmul', self.v, o)); return o * self.v


class A:
    def __init__(self, v): self.v = v
    def __radd__(self, o): log.append(('radd', self.v, o)); return A(o + self.v) if not isinstance(o, A) else A(o.v + self.v)
    def __add__(self, o): log.append(('add', self.v, o)); return A(self.v + (o.v if isinstance(o, A) else o))
    def __repr__(self): return 'A(%r)' % self.v


class MA:
    def __init__(self, v): self.v = v
    def __mul__(self, o): return A(self.v * o)


log = []
show('empty', lambda: math.sumprod([], []))
show('ints', lambda: math.sumprod([1, 2, 3], [4, 5, 6]))
show('floats', lambda: math.sumprod([1.5], [2.0]))
show('int float', lambda: math.sumprod([1, 2], [0.5, 0.25]))
show('neg zero', lambda: math.sumprod([-0.0], [1.0]))
show('neg zero int', lambda: math.sumprod([-0.0], [1]))
show('neg zero twice', lambda: math.sumprod([-0.0, -0.0], [1.0, 1.0]))
show('zero ints then -0.0', lambda: math.sumprod([0, -0.0], [5, 1.0]))
show('bool bool', lambda: math.sumprod([True, True], [True, False]))
show('bool int', lambda: math.sumprod([True, 2], [3, 4]))
show('bool float', lambda: math.sumprod([True, False], [0.1, 0.2]))
show('float bool many', lambda: math.sumprod([0.1] * 10, [True] * 10))
show('0.1 x10 ints', lambda: math.sumprod([0.1] * 10, [1] * 10))
show('0.1 x10 floats', lambda: math.sumprod([0.1] * 10, [1.0] * 10))
show('cancel', lambda: math.sumprod([1e100, 1.0, -1e100], [1.0, 1.0, 1.0]))
show('cancel ints', lambda: math.sumprod([1e100, 1.0, -1e100], [1, 1, 1]))
show('int subclass', lambda: math.sumprod([I(2), 3], [4, 5]))
show('int subclass float', lambda: math.sumprod([I(2), 0.1, 0.1, 0.1], [0.1, 1, 1, 1]))
show('float subclass', lambda: math.sumprod([F(0.1), 0.1, 0.1], [1.0, 1.0, 1.0]))
show('float subclass late', lambda: math.sumprod([0.1, 0.1, F(0.1), 0.1, 0.1], [1.0, 1.0, 1.0, 3.0, 3.0]))
show('ints then floats', lambda: math.sumprod([3, 4, 0.1, 0.1, 0.1], [5, 6, 1.0, 1.0, 1.0]))
show('floats then ints', lambda: math.sumprod([0.1, 0.1, 0.1, 3, 4], [1.0, 1.0, 1.0, 5, 6]))
show('floats ints floats', lambda: math.sumprod([0.1, 0.1, 3, 0.1, 0.1], [1.0, 1.0, 5, 1.0, 3.0]))
show('2**31 then floats', lambda: math.sumprod([2 ** 31, 0.1, 0.1, 0.1], [1, 3.0, 3.0, 3.0]))
show('46341**2 then floats', lambda: math.sumprod([46341, 0.1, 0.1, 0.1], [46341, 3.0, 3.0, 3.0]))
show('2**63 then floats', lambda: math.sumprod([2 ** 63, 0.1, 0.1, 0.1], [1, 3.0, 3.0, 3.0]))
show('int sum overflow then floats', lambda: math.sumprod([2 ** 62, 2 ** 62, 0.1, 0.1, 0.1], [1, 1, 3.0, 3.0, 3.0]))
show('huge ints', lambda: math.sumprod([2 ** 70, 3], [2 ** 70, 5]))
show('huge int float', lambda: math.sumprod([2 ** 70, 0.1], [0.5, 3]))
show('too huge int float', lambda: math.sumprod([2 ** 2000], [0.5]))
show('too huge int float late', lambda: math.sumprod([0.1, 2 ** 2000], [1.0, 0.5]))
show('too huge int * 0.0', lambda: math.sumprod([2 ** 2000], [0.0]))
show('inf', lambda: math.sumprod([float('inf'), 1.0], [1.0, 1.0]))
show('inf - inf', lambda: math.sumprod([float('inf'), float('-inf')], [1.0, 1.0]))
show('inf * 0', lambda: math.sumprod([float('inf')], [0.0]))
show('nan', lambda: math.sumprod([float('nan'), 1.0], [1.0, 1.0]))
show('overflow product', lambda: math.sumprod([1e200, 1.0], [1e200, 1.0]))
show('overflow sum', lambda: math.sumprod([1e308, 1e308], [1.0, 1.0]))
show('overflow then cancel', lambda: math.sumprod([1e308, 1e308, -1e308], [1.0, 1.0, 1.0]))
show('after overflow plain', lambda: math.sumprod([1e200, 0.1, 0.1, 0.1], [1e200, 3.0, 3.0, 3.0]))
show('tiny', lambda: math.sumprod([5e-324, 5e-324], [0.5, 1.0]))
show('fraction', lambda: math.sumprod([Fraction(1, 3), Fraction(1, 6)], [3, 6]))
show('fraction float', lambda: math.sumprod([Fraction(1, 3), 0.1], [3, 1.0]))
show('decimal', lambda: math.sumprod([Decimal('1.1'), Decimal('2.2')], [2, 3]))
show('complex', lambda: math.sumprod([1j, 2], [3, 4.0]))
show('len p > q', lambda: math.sumprod([1, 2], [1]))
show('len p < q', lambda: math.sumprod([1], [1, 2]))
show('not iterable p', lambda: math.sumprod(1, [1]))
show('not iterable q', lambda: math.sumprod([1], 1))
show('both not iterable', lambda: math.sumprod(1, 2.5))
show('no args', lambda: math.sumprod())
show('one arg', lambda: math.sumprod([1]))
show('three args', lambda: math.sumprod([1], [1], [1]))
show('kwargs', lambda: math.sumprod(p=[1], q=[1]))
show('tuples ranges', lambda: math.sumprod((1, 2), range(2)))
show('generators', lambda: math.sumprod((x for x in [1.5, 2]), (y for y in [2, 3])))
show('dict keys', lambda: math.sumprod({1: 0, 2: 0}, {3: 0, 4: 0}))


def consumed(np, nq):
    p = iter(range(np)); q = iter(range(nq))
    try:
        r = math.sumprod(p, q)
    except ValueError as e:
        r = 'ValueError'
    return r, list(p), list(q)


for np, nq in ((2, 4), (4, 2), (3, 3), (0, 2), (2, 0)):
    show('consumed %d %d' % (np, nq), lambda: consumed(np, nq))


def gen(items, tag):
    for x in items:
        log.append(tag + str(x))
        yield x


log.clear()
show('pull order', lambda: math.sumprod(gen([1, 2], 'p'), gen([3, 4], 'q')))
print(log)


def boom():
    yield 1
    raise KeyError('boom')


show('error from p', lambda: math.sumprod(boom(), [1, 2, 3]))
show('error from q', lambda: math.sumprod([1, 2, 3], boom()))
log.clear()
show('custom mul', lambda: math.sumprod([M(2), 3], [5, M(7)]))
print(log)
log.clear()
show('custom add', lambda: math.sumprod([MA(2), MA(3)], [5, 7]))
print(log)
log.clear()
show('int then custom add', lambda: math.sumprod([2, MA(3)], [5, 7]))
print(log)
log.clear()
show('float then custom add', lambda: math.sumprod([0.5, MA(3)], [1.0, 7]))
print(log)
show('result type int', lambda: math.sumprod([2 ** 40], [2 ** 40]))
show('result type bool', lambda: math.sumprod([True], [True]))
show('result -0.0 total', lambda: math.sumprod([0.0], [-1.0]))
show('single nan float int', lambda: math.sumprod([float('nan')], [2]))
show('single inf bool', lambda: math.sumprod([float('inf')], [True]))
