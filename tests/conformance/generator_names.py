# SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
# __name__ and __qualname__ of generators, coroutines and async generators: read, assign, and the repr (C1 ticket 11).
import asyncio
import re


def R(o):
    return re.sub(r'0x[0-9a-fA-F]+', '0xN', repr(o))


def names(o):
    return (o.__name__, o.__qualname__)


class C:
    def g(self):
        yield 1

    async def am(self):
        pass

    async def ag(self):
        yield 1

    class In:
        def g(self):
            yield 1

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

    g = (i for i in [1])

    class K:
        def m(self):
            yield 1

    return inner, ainner, aginner, g, K


def closed(c):
    c.close()
    return c


print(names(gen()), names(closed(co())), names(agen()))
print(names(C().g()), names(closed(C().am())), names(C().ag()), names(C.In().g()))
i, ai, agi, g, K = outer()
print(names(i()), names(closed(ai())), names(agi()), names(g), names(K().m()))
print(names(C.In.ge), names(x for x in []))
print(names(closed(co())) == (co.__name__, co.__qualname__))


async def acomp():
    return (x async for x in agen())


x = asyncio.run(acomp())
print(R(x), names(x))

print('code names')
print(closed(co()).cr_code.co_name, closed(co()).cr_code.co_qualname)
print(gen().gi_code.co_name, agen().ag_code.co_name)
print(C().g().gi_code.co_qualname)

print('assignment')
for mk in (gen, co, agen):
    o = mk()
    o.__name__ = 'renamed'
    o.__qualname__ = 'q.renamed'
    print(names(o), R(o))
    for attr in ('__name__', '__qualname__'):
        for v in (5, None, b'x', 'ok', type('S', (str,), {})('sub')):
            try:
                setattr(o, attr, v)
                print(attr, 'set', repr(v)[:20], R(o), names(o))
            except Exception as e:
                print(attr, type(e).__name__, e)
    print(type(o).__name__)
    if mk is co:
        o.close()

o = gen()
for attr in ('gi_code', 'gi_frame', 'gi_running', 'gi_suspended', 'gi_yieldfrom'):
    try:
        setattr(o, attr, 1)
    except Exception as e:
        print(attr, type(e).__name__, e)

# the name does not change the code object, a second generator is unaffected
o = gen()
o.__name__ = 'zz'
print(o.gi_code.co_name, R(o), R(gen()))
o = gen()
o.__qualname__ = 'a.b'
print(R(o), o.__name__, R(gen()))
o = gen()
o.__name__ = 'n\x00'
print(repr(o.__name__))

# still iterable after a rename
o = gen()
o.__name__ = 'again'
print(list(o))

# a generator in a traceback keeps working; names inside a running generator
def runner():
    yield names(me)


me = runner()
print(next(me))

# a function renamed after its def: the generators it makes take the current names
def renamed():
    yield 1


renamed.__name__ = 'fn'
renamed.__qualname__ = 'Q.fn'
print(names(renamed()), R(renamed()))


async def renamed_agen():
    yield 1


renamed_agen.__name__ = 'afn'
renamed_agen.__qualname__ = 'Q.afn'
print(names(renamed_agen()), R(renamed_agen()))


async def renamed_co():
    pass


renamed_co.__name__ = 'cfn'
renamed_co.__qualname__ = 'Q.cfn'
rc = renamed_co()
print(names(rc), R(rc))
rc.close()

# the two read-only members that CPython words as "readonly attribute"
rc = co()
for target, attr in ((rc, 'cr_origin'), (agen(), 'ag_running')):
    try:
        setattr(target, attr, 1)
    except Exception as e:
        print(attr, type(e).__name__, e)
rc.close()

# frames of generator expressions report their own lines (compared with a marker line, so the file can move)
import sys
import traceback
import warnings

MARK = sys._getframe().f_lineno


def boom(i):
    raise ValueError(i)


def one_line():
    return list(boom(i) for i in [5])


def nested_lines():
    return list((x, boom(y))
                for x in [1]
                for y in [2])


def warn_lines():
    return list(warnings.warn('careful') or 1
                for i in [1])


def genexpr_frame():
    return (i
            for i in range(3)
            if i >= 0)


def tb_lines(fn):
    try:
        fn()
    except ValueError:
        return [(f.name, f.lineno - MARK, f.line) for f in traceback.extract_tb(sys.exc_info()[2])][1:]


print(tb_lines(one_line))
print(tb_lines(nested_lines))
with warnings.catch_warnings(record=True) as seen:
    warnings.simplefilter('always')
    warn_lines()
print([(w.lineno - MARK, str(w.message)) for w in seen])
ge = genexpr_frame()
print(ge.gi_frame.f_lineno - MARK)
next(ge)
print(ge.gi_frame.f_lineno - MARK)
