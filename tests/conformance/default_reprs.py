# SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
# Default reprs of functions, bound methods, generators, descriptors, builtins and plain objects (C1 ticket 11).
# Addresses are replaced by a regular expression; one line checks that the address is id().
import functools
import re


def R(o):
    return re.sub(r'0x[0-9a-fA-F]+', '0xN', repr(o))


def f0():
    pass


class C:
    def m(self):
        pass

    def g(self):
        yield 1

    async def am(self):
        pass

    async def ag(self):
        yield 1

    @staticmethod
    def sm():
        pass

    @classmethod
    def cm(cls):
        pass

    pm = functools.partialmethod(f0)

    class In:
        def g(self):
            yield 1

        lam = lambda self: 1
        ge = (i for i in [1])


def gen():
    yield 1


async def co():
    pass


async def agen():
    yield 1


def outer():
    def inner():
        yield 1

    async def ainner():
        pass

    async def aginner():
        yield 1

    l = lambda: 1
    g = (i for i in [1])

    class K:
        def m(self):
            yield 1

    return inner, ainner, aginner, l, g, K


lam = lambda: 1
lam2 = (lambda: (lambda: 1))()

print('functions')
print(R(f0))
print(R(lam))
print(R(outer))
print(R(C.m))
print(R(C.sm))
print(R(lam2))
print(R(C.In.lam))
print(R(next(lam3 for lam3 in [lambda: 1])))
print(R(next(lambda: 1 for _ in [1])))

print('bound methods')
print(R(C().m))
print(R(C.cm))
print(R(C().cm))
print(R(C().sm))

print('generators')
print(R(gen()))
c = co()
print(R(c))
c.close()
a = agen()
print(R(a))
print(R(C().g()), R(C.In().g()))
c = C().am()
print(R(c))
c.close()
print(R(C().ag()))
i, ai, agi, l, g, K = outer()
print(R(i()))
c = ai()
print(R(c))
c.close()
print(R(agi()))
print(R(l))
print(R(g))
print(R(K().m()))
print(R(C.In.ge))

print('descriptors')
print(R(staticmethod(f0)))
print(R(classmethod(f0)))
print(R(functools.partialmethod(f0)))
print(R(C.__dict__['sm']))
print(R(C.__dict__['cm']))
print(R(functools.partial(f0)))
print(R(C.__dict__['pm']))

print('builtins')
print(R(len))
print(R(sorted), R(max), R(print))
print(R(str.upper))
print(R([].append))
print(R({}.get))
print(R(''.join))
print(R(bytes.fromhex))
print(R(dict.fromkeys))


class IntSub(int):
    pass


class DictSub(dict):
    pass


# classmethods and static methods of builtin types are built-in methods of a type object
print(R(int.from_bytes), R(IntSub.from_bytes), R(DictSub.fromkeys))
print(R(object.__new__), R(int.__new__), R(dict.__new__), R(C.__new__), R(IntSub.__new__))
print(R(object.__subclasshook__), R(C.__subclasshook__), R(object.__init_subclass__), R(C.__init_subclass__))
print(C.__init_subclass__.__self__ is C, C.__init_subclass__ == C.__init_subclass__, C.__init_subclass__ == IntSub.__init_subclass__)
print(hex(id(C))[2:].lower() in repr(C.__init_subclass__).lower())
print(R(IntSub.from_bytes(b'\x01', 'big')), R(DictSub.fromkeys('ab')))

print('plain objects')
print(R(object()))
print(R(C()))


class P:
    pass


class Q(P):
    pass


Q.__module__ = 'mod.sub'
print(R(P()), R(Q()))
print(R(format(P(), '')))
print(str(P()) == repr(P()) or re.sub(r'0x[0-9a-fA-F]+', '0xN', str(P())) == R(P()))
print(R(type('NS', (), {})()))


class WithRepr:
    def __repr__(self):
        return 'WithRepr!'


class WithStr:
    def __str__(self):
        return 'WithStr!'


print(repr(WithRepr()), str(WithRepr()))
print(R(WithStr()), str(WithStr()))

print('str is repr')
for o in (f0, C.m, C().m, gen(), len, str.upper, [].append, object(), C(), staticmethod(f0)):
    print(re.sub(r'0x[0-9a-fA-F]+', '0xN', str(o)) == R(o), end=' ')
print()

print('address')
# CPython prints the address in upper case and padded on Windows: compare ignoring case.
print(hex(id(f0))[2:].lower() in repr(f0).lower())
g1 = gen()
print(hex(id(g1))[2:].lower() in repr(g1).lower())
cc = C()
print(hex(id(cc))[2:].lower() in repr(cc).lower())
print(hex(id(cc))[2:].lower() in repr(cc.m).lower())
print(hex(id(g1))[2:].lower() in str(g1).lower())
print(hex(id(g1))[2:].lower() in format(g1, '').lower())

print('memoryview')
mv = memoryview(b'ab')
print(R(mv))
mv.release()
print(R(mv))
