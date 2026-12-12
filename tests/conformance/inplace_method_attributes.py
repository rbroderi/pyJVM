# SPDX-License-Identifier: GPL-3.0-or-later
# Q1b T6: the in-place and item special methods of the builtin mutable containers work as bound attributes and
# through the type, and return the receiver where CPython does. (dir() of the builtin types is not covered here.)
import array
import collections
import sys


def show(label, f):
    try:
        print(label, '->', repr(f()))
    except BaseException as e:
        print(label, '!!', type(e).__name__ + ':', e)


TYPES = (
    ('bytearray', lambda: bytearray(b'ab'), b'cd', ('__iadd__', '__imul__')),
    ('list', lambda: [1, 2], [3], ('__iadd__', '__imul__')),
    ('set', lambda: {1, 2}, {2, 3}, ('__ior__', '__iand__', '__isub__', '__ixor__')),
    ('dict', lambda: {1: 2}, {3: 4}, ('__ior__',)),
    ('array', lambda: array.array('i', [1]), array.array('i', [2]), ('__iadd__', '__imul__')),
    ('deque', lambda: collections.deque([1]), [2], ('__iadd__', '__imul__')),
)
for tname, mk, other, names in TYPES:
    for n in names:
        arg = 2 if n == '__imul__' else other
        show('%s hasattr %s' % (tname, n), lambda: (hasattr(mk(), n), hasattr(type(mk()), n)))
        show('%s call %s' % (tname, n), lambda: (lambda x: (getattr(x, n)(arg) is x, x))(mk()))
        show('%s type call %s' % (tname, n), lambda: (lambda x: (getattr(type(x), n)(x, arg) is x, x))(mk()))
show('bytearray __iadd__ str', lambda: bytearray(b'a').__iadd__('x'))
show('bytearray __iadd__ int', lambda: bytearray(b'a').__iadd__(1))
show('bytearray __iadd__ memoryview', lambda: bytearray(b'a').__iadd__(memoryview(b'bc')))
show('bytearray __iadd__ self', lambda: (lambda x: x.__iadd__(x))(bytearray(b'ab')))
show('bytearray __imul__ 0', lambda: bytearray(b'ab').__imul__(0))
show('bytearray __imul__ str', lambda: bytearray(b'ab').__imul__('x'))
show('bytes has __iadd__', lambda: hasattr(b'', '__iadd__'))
show('tuple has __iadd__', lambda: hasattr((), '__iadd__'))
show('str has __iadd__', lambda: hasattr('', '__iadd__'))

ba = bytearray(b'abc')
for label, f in (
    ('bytearray.__setitem__ int', lambda: (ba.__setitem__(0, 65), bytes(ba))[1]),
    ('bytearray.__setitem__ slice', lambda: (ba.__setitem__(slice(0, 1), b'xy'), bytes(ba))[1]),
    ('bytearray.__delitem__', lambda: (ba.__delitem__(0), bytes(ba))[1]),
    ('bytearray.__getitem__', lambda: ba.__getitem__(0)),
    ('bytearray.__getitem__ slice', lambda: ba.__getitem__(slice(0, 2))),
    ('list.__setitem__', lambda: (lambda l: (l.__setitem__(0, 9), l)[1])([1, 2])),
    ('list.__delitem__', lambda: (lambda l: (l.__delitem__(0), l)[1])([1, 2])),
    ('list.__getitem__', lambda: [1, 2].__getitem__(1)),
    ('type-level bytearray.__setitem__', lambda: (bytearray.__setitem__(ba, 0, 66), bytes(ba))[1]),
):
    show(label, f)

show('list __imul__ str', lambda: [1].__imul__('x'))
show('list __iadd__ int', lambda: [1].__iadd__(1))
show('list __iadd__ self', lambda: (lambda l: (l.__iadd__(l), l)[1])([1, 2]))

# the other special methods of the builtin containers, called through an instance
CALLS = (
    ('__contains__', (1,)), ('__len__', ()), ('__iter__', ()), ('__add__', None), ('__mul__', (2,)), ('__rmul__', (2,)),
    ('__eq__', None), ('__ne__', None), ('__lt__', None), ('__reversed__', ()), ('__getitem__', (0,)),
)
SAMPLES = (
    ('bytearray', lambda: bytearray(b'ab'), b'c'), ('list', lambda: [1, 2], [3]), ('dict', lambda: {1: 2}, {1: 2}),
    ('tuple', lambda: (1, 2), (3,)), ('array', lambda: array.array('i', [1, 2]), array.array('i', [3])),
    ('deque', lambda: collections.deque([1, 2]), collections.deque([3])),
)
for tname, mk, other in SAMPLES:
    for n, a in CALLS:
        if not hasattr(type(mk()), n) or (tname == 'dict' and n == '__lt__'):
            continue
        if a is None:
            a = (other if other is not None else mk(),)
        def call():
            r = getattr(mk(), n)(*a)
            return list(r) if n in ('__iter__', '__reversed__') else r
        show('%s %s' % (tname, n), call)

# a Python override of the in-place names is not shadowed by the native forwarding
class B(bytearray):
    def __iadd__(self, other):
        return 'B.iadd'


class L(list):
    def __imul__(self, other):
        return 'L.imul'


show('subclass bytearray override', lambda: B(b'a').__iadd__(b'b'))
show('subclass bytearray inherited imul', lambda: (lambda x: (x.__imul__(2) is x, bytes(x)))(B(b'ab')))
show('subclass list override', lambda: L([1]).__imul__(2))
show('subclass list inherited iadd', lambda: (lambda x: (x.__iadd__([2]) is x, list(x)))(L([1])))

# Q1b T6 review round: bound comparisons and concatenation unwrap subclass instances and never try the other operand
class LS(list):
    pass


class BB(bytes):
    pass


class BA(bytearray):
    pass


class R:
    def __radd__(self, o):
        return 'radd'

    def __rmul__(self, o):
        return 'rmul'

    def __index__(self):
        return 2


show('l eq tuple', lambda: [1].__eq__((1,)))
show('l eq LS', lambda: [1].__eq__(LS([1])))
show('l ne LS', lambda: [1].__ne__(LS([1])))
show('l lt LS', lambda: [1].__lt__(LS([2])))
show('l eq int', lambda: [1].__eq__(1))
show('ba eq bytes', lambda: bytearray(b'a').__eq__(b'a'))
show('ba eq mv', lambda: bytearray(b'a').__eq__(memoryview(b'a')))
show('ba eq array', lambda: bytearray(b'a').__eq__(array.array('b', [97])))
show('ba eq BB', lambda: bytearray(b'a').__eq__(BB(b'a')))
show('ba lt BA', lambda: bytearray(b'a').__lt__(BA(b'b')))
show('ba eq str', lambda: bytearray(b'a').__eq__('a'))
show('ba lt int', lambda: bytearray(b'a').__lt__(1))
show('T l eq LS', lambda: list.__eq__([1], LS([1])))
show('l add tuple', lambda: [1].__add__((2,)))
show('l add LS', lambda: [1].__add__(LS([2])))
show('l add R', lambda: [1].__add__(R()))
show('op l + tuple', lambda: [1] + (2,))
show('op l + R', lambda: [1] + R())
show('ba add str', lambda: bytearray(b'a').__add__('x'))
show('ba add mv', lambda: bytearray(b'a').__add__(memoryview(b'b')))
show('ba add BB', lambda: bytearray(b'a').__add__(BB(b'b')))
show('ba add R', lambda: bytearray(b'a').__add__(R()))
show('ba iadd R', lambda: bytearray(b'a').__iadd__(R()))
show('l mul R', lambda: [1].__mul__(R()))
show('T l imul str', lambda: list.__imul__([1], 'x'))
show('T ba imul str', lambda: bytearray.__imul__(bytearray(b'a'), 'x'))
show('T l iadd 0 args', lambda: list.__iadd__([1]))
show('LS imul str', lambda: LS([1]).__imul__('x'))
show('BA imul str', lambda: BA(b'a').__imul__('x'))
show('BA iadd str', lambda: BA(b'a').__iadd__('x'))
show('LS iadd 0 args', lambda: LS([1]).__iadd__())

# Q1b T6 review round 2
class S(set):
    pass


def released_view():
    m = memoryview(b'a')
    m.release()
    return m


show('T ba setitem 1 arg', lambda: bytearray.__setitem__(bytearray(b'a'), 0))
show('T ba getitem 2 args', lambda: bytearray.__getitem__(bytearray(b'a'), 0, 1))
show('T l delitem 0 args', lambda: list.__delitem__([1]))
show('BA setitem 1 arg', lambda: BA(b'a').__setitem__(0))
show('LS setitem 3 args', lambda: LS([1]).__setitem__(0, 1, 2))
show('S ior int', lambda: S({1}).__ior__(1))
show('T set ior int', lambda: set.__ior__({1}, 1))
show('set ior int', lambda: {1}.__ior__(1))
show('S ior set', lambda: (lambda s: (s.__ior__({2}) is s, sorted(s)))(S({1})))
show('BA add str', lambda: BA(b'a').__add__('x'))
show('ba eq released', lambda: bytearray(b'a').__eq__(released_view()))

# argument counts: the texts differ by lane (measured on 3.13, 3.14, 3.15)
for tname, mk in (('bytearray', lambda: bytearray(b'a')), ('list', lambda: [1])):
    for n, counts in (('__iadd__', (0, 2)), ('__imul__', (0, 2)), ('__getitem__', (0, 2)), ('__delitem__', (0, 2)),
                      ('__setitem__', (0, 1, 3))):
        for c in counts:
            show('%s %s %d args' % (tname, n, c), lambda: getattr(mk(), n)(*([1] * c)))
