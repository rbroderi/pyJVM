# Builtin iterator types (Q1b T4): type name, qualname, module, iter(it) is it, __next__ and __length_hint__ present,
# the repr text before the address, the elements; __length_hint__ before, during and after iteration; the end of
# exhausted iterators; released memoryviews, dict size changes; consumers of the iterator objects.
import array
import collections
import operator


def show(label, f):
    try:
        print(label, '->', ascii(f()))   # ascii: the same bytes whatever the console encoding
    except BaseException as e:
        print(label, '!!', type(e).__name__ + ':', e)


def facts(it):
    t = type(it)
    return (t.__name__, t.__qualname__, t.__module__, iter(it) is it, hasattr(it, '__next__'), hasattr(it, '__length_hint__'))


class Seq:
    def __getitem__(self, i):
        return [1, 2][i]


class SeqLen(Seq):
    def __len__(self):
        return 2


class Tup(tuple):
    pass


Point = collections.namedtuple('Point', 'x y')

SOURCES = (
    ('memoryview', lambda: iter(memoryview(b'ab'))),
    ('memoryview cast', lambda: iter(memoryview(b'abcd').cast('h'))),
    ('memoryview array', lambda: iter(memoryview(array.array('i', [1])))),
    ('memoryview strided', lambda: iter(memoryview(b'abcdef')[::2])),
    ('reversed memoryview', lambda: reversed(memoryview(b'ab'))),
    ('bytes', lambda: iter(b'ab')),
    ('bytearray', lambda: iter(bytearray(b'ab'))),
    ('str', lambda: iter('ab')),
    ('str non-ascii', lambda: iter('\xe9')),
    ('str non-bmp', lambda: iter('a\U0001F600b')),
    ('tuple', lambda: iter((1, 2))),
    ('tuple subclass', lambda: iter(Tup((1, 2)))),
    ('namedtuple', lambda: iter(Point(1, 2))),
    ('list', lambda: iter([1, 2])),
    ('reversed list', lambda: reversed([1, 2])),
    ('range', lambda: iter(range(3))),
    ('big range', lambda: iter(range(2 ** 70))),
    ('reversed range', lambda: reversed(range(3))),
    ('set', lambda: iter({1})),
    ('frozenset', lambda: iter(frozenset({1}))),
    ('dict', lambda: iter({1: 2})),
    ('dict keys', lambda: iter({1: 2}.keys())),
    ('dict values', lambda: iter({1: 2}.values())),
    ('dict items', lambda: iter({1: 2}.items())),
    ('reversed dict', lambda: reversed({1: 2})),
    ('reversed dict values', lambda: reversed({1: 2}.values())),
    ('reversed dict items', lambda: reversed({1: 2}.items())),
    ('array', lambda: iter(array.array('i', [1]))),
    ('deque', lambda: iter(collections.deque([1]))),
    ('reversed tuple', lambda: reversed((1, 2))),
    ('reversed str', lambda: reversed('ab')),
    ('reversed bytes', lambda: reversed(b'ab')),
    ('reversed bytearray', lambda: reversed(bytearray(b'ab'))),
    ('seq protocol', lambda: iter(Seq())),
    ('callable sentinel', lambda: iter(lambda: 1, 1)),
    ('enumerate', lambda: enumerate([1])),
    ('zip', lambda: zip([1])),
    ('map', lambda: map(abs, [1])),
    ('filter', lambda: filter(None, [1])),
)
for name, mk in SOURCES:
    show(name, lambda: facts(mk()))
    show(name + ' repr', lambda: repr(mk()).split(' at ')[0])
    show(name + ' list', lambda: list(mk())[:3] if 'big' not in name and 'sentinel' not in name else None)

show('memoryview iter next/StopIteration', lambda: (lambda it: (next(it), next(it), next(it, 'end')))(iter(memoryview(b'ab'))))
show('memoryview iter length_hint', lambda: (lambda it: (it.__length_hint__(), next(it), it.__length_hint__()))(iter(memoryview(b'ab'))))
show('memoryview iter after release', lambda: (lambda m, it: (m.release(), next(it)))(*(lambda m: (m, iter(m)))(memoryview(b'ab'))))
show('memoryview iter exhausted then released', lambda: (lambda m, it: (list(it), m.release(), next(it, 'end')))(*(lambda m: (m, iter(m)))(memoryview(b'ab'))))
show('iter of released memoryview', lambda: (lambda m: (m.release(), iter(m)))(memoryview(b'ab')))


def hints(make, pulls=1):
    """__length_hint__ at the start, after `pulls` elements, and after the end; next() after the end."""
    it = make()
    out = [it.__length_hint__()]
    for _ in range(pulls):
        next(it)
    out.append(it.__length_hint__())
    rest = list(it)
    out.append(it.__length_hint__())
    out.append(len(rest))
    out.append(next(it, 'end'))
    return out


HINTS = (
    ('tuple', lambda: iter((1, 2, 3))),
    ('str', lambda: iter('abc')),
    ('str non-bmp', lambda: iter('\U0001F600\U0001F601x')),
    ('bytes', lambda: iter(b'abc')),
    ('bytearray', lambda: iter(bytearray(b'abc'))),
    ('list', lambda: iter([1, 2, 3])),
    ('reversed list', lambda: reversed([1, 2, 3])),
    ('range', lambda: iter(range(3))),
    ('range step -3', lambda: iter(range(10, 0, -3))),
    ('big range', lambda: iter(range(2 ** 70, 2 ** 70 + 3))),
    ('reversed range', lambda: reversed(range(3))),
    ('reversed big range', lambda: reversed(range(2 ** 70, 2 ** 70 + 3))),
    ('reversed tuple', lambda: reversed((1, 2, 3))),
    ('reversed str', lambda: reversed('abc')),
    ('set', lambda: iter({1, 2, 3})),
    ('dict', lambda: iter(dict.fromkeys('abc'))),
    ('dict values', lambda: iter(dict.fromkeys('abc').values())),
    ('dict items', lambda: iter(dict.fromkeys('abc').items())),
    ('reversed dict', lambda: reversed(dict.fromkeys('abc'))),
    ('deque', lambda: iter(collections.deque([1, 2, 3]))),
    ('seq protocol with len', lambda: iter(SeqLen())),
)
for name, mk in HINTS:
    show('hint ' + name, lambda: hints(mk))
show('hint seq protocol without len', lambda: iter(Seq()).__length_hint__())
show('operator.length_hint range', lambda: operator.length_hint(iter(range(5))))
show('operator.length_hint map', lambda: operator.length_hint(map(abs, [1, 2]), 7))
show('hint reversed list after shrink', lambda: (lambda l, it: (next(it), l.clear(), it.__length_hint__(), next(it, 'end')))(*(lambda l: (l, reversed(l)))([1, 2, 3])))
show('hint list after growth', lambda: (lambda l, it: (next(it), l.append(4), it.__length_hint__(), list(it)))(*(lambda l: (l, iter(l)))([1, 2, 3])))

# ranges: steps, empty ones, the ends of 64-bit arithmetic
show('range -2', lambda: list(range(5, -6, -2)))
show('range empty', lambda: (list(range(0, 5, -1)), list(range(5, 5)), list(reversed(range(0)))))
show('range near 2**63', lambda: list(range(2 ** 63 - 3, 2 ** 63 + 1)))
show('range ends at 2**63-1', lambda: list(range(2 ** 63 - 4, 2 ** 63 - 1)))
show('range from -2**63', lambda: list(range(-2 ** 63, -2 ** 63 + 3)))
show('range wide step', lambda: list(range(-2 ** 63, 2 ** 63 - 1, 2 ** 63 - 1)))
show('reversed range wide step', lambda: list(reversed(range(-2 ** 63, 2 ** 63 - 1, 2 ** 63 - 1))))
show('reversed range -3', lambda: list(reversed(range(10, 0, -3))))
show('range iterator exhausted', lambda: (lambda it: (list(it), next(it, 'end'), list(it)))(iter(range(2))))

# dicts: size and key changes during iteration, reversed
def changed(make_it, d, change):
    it = make_it(d)
    first = next(it)
    change(d)
    try:
        return (first, list(it))
    except RuntimeError as e:
        return (first, 'RuntimeError', str(e))


show('dict grows', lambda: changed(iter, {1: 1, 2: 2}, lambda d: d.__setitem__(3, 3)))
show('dict value update', lambda: changed(lambda d: iter(d.items()), {1: 1, 2: 2}, lambda d: d.__setitem__(2, 20)))
show('reversed dict grows', lambda: changed(reversed, {1: 1, 2: 2}, lambda d: d.__setitem__(3, 3)))
show('reversed dict shrinks', lambda: changed(reversed, {1: 1, 2: 2, 3: 3}, lambda d: d.pop(1)))
show('reversed dict values update', lambda: changed(lambda d: reversed(d.values()), {1: 1, 2: 2}, lambda d: d.__setitem__(1, 10)))
show('reversed dict exhausted then grows', lambda: (lambda d, it: (list(it), d.__setitem__(9, 9), next(it, 'end')))(*(lambda d: (d, reversed(d)))({1: 1})))
show('dict iterator exhausted then grows', lambda: (lambda d, it: (list(it), d.__setitem__(9, 9), next(it, 'end')))(*(lambda d: (d, iter(d)))({1: 1})))
show('reversed list shrinks', lambda: (lambda l, it: (next(it), l.pop(), l.pop(), list(it)))(*(lambda l: (l, reversed(l)))([1, 2, 3, 4])))
show('callable_iterator', lambda: list(iter(iter([1, 2, 3, 0, 5]).__next__, 0)))
show('callable_iterator exhausted', lambda: (lambda it: (list(it), next(it, 'end')))(iter(iter([1, 0, 2]).__next__, 0)))

# consumers of the iterator objects
show('unpack', lambda: (lambda a, b, *c: (a, b, c))(*iter((1, 2, 3, 4))))
show('unpack assign', lambda: (lambda it: [(a, b) for a, b in [tuple(it)]])(iter('xy')))
show('zip', lambda: list(zip(iter('ab'), iter(range(2)), iter(b'xy'), iter((7, 8)))))
show('sum range', lambda: sum(iter(range(101))))
show('in', lambda: (3 in iter(range(5)), 'b' in iter('abc'), 98 in iter(b'abc'), 9 in iter((1, 2))))
show('min max', lambda: (min(iter(b'cab')), max(iter('cab')), max(reversed(range(4)))))
show('tuple list set', lambda: (tuple(iter(range(3))), list(reversed((1, 2))), sorted(set(iter('aba')))))
show('sorted dict iter', lambda: sorted(iter({3: 0, 1: 0, 2: 0})))
show('enumerate of iter', lambda: list(enumerate(iter('ab'), 1)))
show('dict from items iter', lambda: dict(iter({1: 2, 3: 4}.items())))
show('bytes from iter', lambda: bytes(iter(range(97, 100))))
show('join', lambda: '-'.join(reversed('abc')))
show('star args', lambda: (lambda *a: a)(*reversed(range(3)), *iter('ab')))
show('comprehension', lambda: [x * 2 for x in iter(range(3))] + [c for c in reversed('xy')])
show('nested for', lambda: [(a, b) for a in iter((1, 2)) for b in reversed(b'ab')])
show('generator over iter', lambda: list(x for x in iter(memoryview(b'hi'))))
show('next dunder', lambda: (lambda it: (it.__next__(), it.__next__(), next(it, 'end')))(iter((1, 2))))
show('length_hint dunder via type', lambda: (lambda it: it.__length_hint__())(iter(range(4))))

# review round 1 (Q1b T4)
import collections.abc
import itertools
import os


class Seq2:
    def __getitem__(self, i):
        if i > 2:
            raise IndexError
        return i


class S(str):
    pass


ABC_SOURCES = [('tuple', lambda: iter(())), ('ascii str', lambda: iter('a')), ('str', lambda: iter('\xe9')),
               ('bytes', lambda: iter(b'')), ('bytearray', lambda: iter(bytearray())), ('range', lambda: iter(range(1))),
               ('longrange', lambda: iter(range(2 ** 70))), ('memoryview', lambda: iter(memoryview(b'a'))),
               ('dict', lambda: iter({})), ('dict values', lambda: iter({}.values())), ('dict items', lambda: iter({}.items())),
               ('reversed dict', lambda: reversed({})), ('reversed dict items', lambda: reversed({}.items())),
               ('reversed list', lambda: reversed([])), ('reversed tuple', lambda: reversed(())),
               ('reversed str', lambda: reversed('ab')), ('reversed range', lambda: reversed(range(3))),
               ('seq protocol', lambda: iter(Seq2())), ('callable', lambda: iter(int, 1)), ('list', lambda: iter([])),
               ('set', lambda: iter(set())), ('deque', lambda: iter(collections.deque())),
               ('reversed deque', lambda: reversed(collections.deque()))]
for name, mk in ABC_SOURCES:
    show('abc ' + name, lambda: (isinstance(mk(), collections.abc.Iterator), isinstance(mk(), collections.abc.Iterable),
                                 issubclass(type(mk()), collections.abc.Iterator)))


def reversed_same_size(kind):
    d = {1: 1, 2: 2, 3: 3}
    it = reversed(getattr(d, kind)())
    out = [next(it)]
    del d[1]
    d[4] = 4
    return out + list(it)


for kind in ('keys', 'values', 'items'):
    show('reversed dict same size ' + kind, lambda: reversed_same_size(kind))


def reversed_readded():
    d = {1: 1, 2: 2}
    it = reversed(d)
    out = [next(it)]
    del d[1]
    d[1] = 1   # same size; the key's new entry is after the iterator's position
    return out + list(it)


def reversed_sticky():
    d = {1: 1, 2: 2}
    it = reversed(d)
    out = [next(it)]
    d[3] = 3
    try:
        next(it)
    except RuntimeError as e:
        out.append(str(e))
    del d[3]
    return out + list(it)


show('reversed dict key deleted and re-added', reversed_readded)
show('reversed dict size error sticky', reversed_sticky)


def dict_trailing_delete():
    d = {1: 1, 2: 2}
    out = []
    for k in d:
        out.append(k)
        if k == 1:
            del d[2]
    return out


show('dict delete trailing key in loop', dict_trailing_delete)
show('dict items delete trailing key', lambda: (lambda d, it: (next(it), d.pop(2), list(it)))(*(lambda d: (d, iter(d.items())))({1: 1, 2: 2})))
show('dict delete after last key', lambda: (lambda d, it: (next(it), next(it), d.pop(2), list(it)))(*(lambda d: (d, iter(d)))({1: 1, 2: 2})))


def dict_sticky():
    d = {1: 1, 2: 2}
    it = iter(d)
    next(it)
    d[3] = 3
    try:
        next(it)
    except RuntimeError:
        pass
    del d[3]
    return list(it)


show('dict size error sticky', dict_sticky)
show('memoryview released after last item', lambda: (lambda m, it: (next(it), next(it), m.release(), next(it, 'end')))(*(lambda m: (m, iter(m)))(memoryview(b'ab'))))


def mv_release_in_loop():
    m = memoryview(b'a')
    out = []
    for x in m:
        out.append(x)
        m.release()
    return out


show('memoryview released in its last loop pass', mv_release_in_loop)
W = 2 ** 31 if os.name == 'nt' else 2 ** 63   # CPython's C long
RANGES = ((W - 10, W), (-W + 5, -W - 1, -1), (0, 1, W - 1), (W - 10, W - 1), (-W + 2, -W, -3), (W - 1, 0, -1), (5, -W, -W))
for n, args in enumerate(RANGES):
    show('reversed range type %d' % n, lambda: (type(reversed(range(*args))).__name__,
                                                list(itertools.islice(reversed(range(*args)), 2))))
show('str subclass iterator', lambda: (type(iter(S('x'))).__name__, type(iter(S('\xe9'))).__name__, list(iter(S('ab')))))
