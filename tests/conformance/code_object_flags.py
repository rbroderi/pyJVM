# SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
# Code objects of functions: co_flags, argument counts, __code__ identity, lambda qualified names (C1 ticket 6).
import functools
import inspect
import types
from unittest import mock


def plain():
    pass


def doc():
    "docstring"


def gen():
    yield 1


async def co():
    pass


async def agen():
    yield 1


def f0(a, b=1, /, c=2, *args, d, e=3, **kw):
    x = 1
    return x


la = lambda *a: 0


def outer():
    v = 1

    def inner():
        "docstring"
        return v

    class K:
        def m(self):
            pass

    return inner, (lambda: v), K


class C:
    def m(self):
        pass

    @staticmethod
    def s():
        pass

    @classmethod
    def c(cls):
        pass

    lam = lambda self: 0

    class Inner:
        def m(self):
            pass

    def md(self):
        "docstring"

    async def am(self):
        pass

    def g(self):
        yield 1


inner, inner_lambda, K = outer()
flags = []
for label, fn in [
    ("plain", plain), ("doc", doc), ("gen", gen), ("co", co), ("agen", agen), ("f0", f0), ("lambda *a", la),
    ("inner", inner), ("inner lambda", inner_lambda), ("K.m", K.m),
    ("C.m", C.m), ("C.s", C.s), ("C.c", C.c.__func__), ("C.lam", C.lam), ("C.Inner.m", C.Inner.m),
    ("C.md", C.md), ("C.am", C.am), ("C.g", C.g),
]:
    print(label, hex(fn.__code__.co_flags))

c = f0.__code__
print(c.co_argcount, c.co_posonlyargcount, c.co_kwonlyargcount)
lam = lambda a, b=1, /, c=2, *args, d, e=3, **kw: 0
print(lam.__code__.co_varnames)
print(lam.__code__.co_nlocals)
print(inner.__code__.co_freevars)
print(f0.__code__.co_name, f0.__code__.co_qualname)
print(la.__code__.co_name, la.__code__.co_qualname, la.__qualname__)
print(inner_lambda.__code__.co_qualname, inner_lambda.__qualname__)
print(C.lam.__code__.co_qualname, C.lam.__qualname__)
print((lambda: (lambda: 0))().__qualname__)
print(f0.__code__ is f0.__code__)
print(C().m.__code__ is C.m.__code__)
print(f0.__code__ == f0.__code__)
cr = co()
print(cr.cr_code is co.__code__)
cr.close()
print(gen().gi_code is gen.__code__)

try:
    f0.__code__.co_flags = 0
except AttributeError as e:
    print("AttributeError", e)


@functools.wraps(doc)
def wrapper():
    pass


def undoc():
    pass


undoc.__doc__ = "late"
print(hex(wrapper.__code__.co_flags), wrapper.__doc__ == "docstring", hex(undoc.__code__.co_flags), undoc.__doc__)

print(inspect.iscoroutinefunction(co), inspect.iscoroutinefunction(C().am), inspect.iscoroutinefunction(functools.partial(co)),
      inspect.iscoroutinefunction(plain))
print(inspect.isgeneratorfunction(gen), inspect.isgeneratorfunction(C().g), inspect.isgeneratorfunction(co))
print(inspect.isasyncgenfunction(agen), inspect.isasyncgenfunction(co))
for fn in (f0, plain, la, C.m):
    print(inspect.signature(fn))
print(inspect.signature(lam))

def gen2():
    yield 1


print(hex(gen2.__code__.co_flags), hex(types.coroutine(gen2).__code__.co_flags), hex(gen2.__code__.co_flags))

obj = C()
with mock.patch.object(obj, "am") as patched:
    print(type(patched).__name__)
with mock.patch.object(obj, "m") as patched:
    print(type(patched).__name__)

# Review fixes: scope facts, comprehension lambdas, type-parameter scopes, genexpr qualnames.
import asyncio
import sys


class CL:
    lam = lambda self: 0
    dc = {k: (lambda: k) for k in range(1)}
    lc = [lambda: 0 for _ in range(1)]


print(hex(CL.lam.__code__.co_flags), hex(CL.dc[0].__code__.co_flags), hex(CL.lc[0].__code__.co_flags))
mod_lams = [lambda: 0 for _ in range(1)]
print(hex(mod_lams[0].__code__.co_flags), mod_lams[0].__qualname__)


def tp[T](x=lambda: 0):
    return x


print(hex(tp.__code__.co_flags), hex(tp.__defaults__[0].__code__.co_flags))


class TC[T]:
    def m2(self):
        pass

    lam = lambda self: 0

    def m[U](self):
        pass


print(hex(TC.m2.__code__.co_flags), hex(TC.lam.__code__.co_flags), hex(TC.m.__code__.co_flags))
print(TC.m2.__qualname__, TC.lam.__qualname__, TC.m.__qualname__)

print(next(lambda: 0 for _ in range(1)).__qualname__)


class CG:
    g = list(lambda: 0 for _ in range(1))


print(CG.g[0].__qualname__)


def outer_g():
    return list(lambda: 0 for _ in range(1))


print(outer_g()[0].__qualname__)


def trace_gen():
    yield 1


def run_traced(hook):
    try:
        hook(lambda *a: None)
        print(asyncio.run(asyncio.sleep(0, "slept")))
        g = trace_gen()
        print(g.gi_code is trace_gen.__code__)
    finally:
        hook(None)


run_traced(sys.settrace)
run_traced(sys.setprofile)


@types.coroutine
def s():
    yield


print(hex(s().gi_code.co_flags), s().gi_code is s.__code__, inspect.isawaitable(s()))

# code.replace
rc = plain.__code__
print(rc.replace() == rc, rc.replace() is rc)
for bad in (lambda: rc.replace(1), lambda: rc.replace(co_flags="x"), lambda: rc.replace(co_flags=1 << 40),
            lambda: rc.replace(co_flags=-1)):
    try:
        bad()
    except Exception as exc:
        print(type(exc).__name__)
print(hex(rc.replace(co_flags=rc.co_flags | 0x100).co_flags))
cp = rc.replace()
print(hash(cp) == hash(rc), {rc: 1}.get(cp), len({rc, cp}), rc.replace(co_flags=rc.co_flags | 0x100) == rc)


# Lambdas inside annotations are named as in the enclosing scope (the annotation scope is transparent).
def ann(x: (lambda: 0)):
    pass


class CA:
    y: (lambda: 0) = 1

    def m(self, z: (lambda: 0)):
        pass


print(ann.__annotations__["x"].__qualname__, hex(ann.__annotations__["x"].__code__.co_flags))
print(CA.__annotations__["y"].__qualname__, hex(CA.__annotations__["y"].__code__.co_flags))
print(CA.m.__annotations__["z"].__qualname__, hex(CA.m.__annotations__["z"].__code__.co_flags))
