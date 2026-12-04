# SPDX-License-Identifier: GPL-3.0-or-later
# CPython-only reference measurements for the C1 plan (no pyJVM): full co_flags, class __name__ assignment, class __dict__ keys.
import sys
import types


def show(label, fn):
    try:
        print(label, "->", fn())
    except BaseException as e:
        print(label, "-> EXC", type(e).__name__, str(e)[:200])


def plain():
    pass


def doc():
    "d"


def gen():
    yield 1


async def co():
    pass


async def agen():
    yield 1


def outer():
    def inner():
        "d"

    class K:
        def m(self):
            pass
    return inner, K.m, (lambda: 0), [x for x in ()]


class C:
    def m(self):
        pass

    def md(self):
        "d"

    async def am(self):
        pass

    def g(self):
        yield 1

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


for nm, fn in (("plain", plain), ("doc", doc), ("gen", gen), ("co", co), ("agen", agen), ("outer.inner", outer()[0]),
               ("outer.K.m", outer()[1]), ("outer.lambda", outer()[2]), ("C.m", C.m), ("C.md", C.md), ("C.am", C.am),
               ("C.g", C.g), ("C.s", C.s), ("C.c", C.c.__func__), ("C.lam", C.lam), ("C.Inner.m", C.Inner.m),
               ("module lambda", (lambda *a: 0))):
    show("flags " + nm, lambda: (hex(fn.__code__.co_flags), fn.__code__.co_name, fn.__code__.co_qualname, fn.__qualname__))
show("code attrs", lambda: sorted(n for n in dir(plain.__code__) if n.startswith("co_")))
show("module code flags", lambda: hex(compile("x = 1", "<s>", "exec").co_flags))
show("class body code flags", lambda: [hex(c.co_flags) for c in compile("class A:\n    pass\n", "<s>", "exec").co_consts if hasattr(c, "co_flags")])
show("co_varnames", lambda: (lambda a, b=1, /, c=2, *args, d, e=3, **kw: 0).__code__.co_varnames)
show("gen expr / comprehension flags", lambda: hex((x for x in ()).gi_code.co_flags))
show("code repr", lambda: repr(plain.__code__).split(" at ")[0])
show("code eq/hash", lambda: (plain.__code__ == plain.__code__, plain.__code__ == doc.__code__))
show("cr_code is fn code", lambda: (c := co(), c.cr_code is co.__code__, c.close())[1])
show("gi_code is fn code", lambda: gen().gi_code is gen.__code__)
show("ag_code is fn code", lambda: agen().ag_code is agen.__code__)
show("method __code__ via bound", lambda: C().m.__code__ is C.m.__code__)
show("set co_flags", lambda: setattr(plain.__code__, "co_flags", 0))


# class __name__ / __qualname__ assignment
class N:
    pass


show("set __name__", lambda: (setattr(N, "__name__", "M"), N.__name__, repr(N), N.__qualname__, "__name__" in N.__dict__)[1:])
show("set __qualname__", lambda: (setattr(N, "__qualname__", "q.M"), N.__qualname__, repr(N), "__qualname__" in N.__dict__)[1:])
show("set __name__ int", lambda: setattr(N, "__name__", 5))
show("set __qualname__ int", lambda: setattr(N, "__qualname__", 5))
show("del __name__", lambda: delattr(N, "__name__"))
show("set int.__name__", lambda: setattr(int, "__name__", "x"))
show("instance repr after rename", lambda: repr(N()).split(" object")[0])
show("class stmt __dict__ keys", lambda: sorted(C.__dict__))
show("__dict__ type and writes", lambda: (type(C.__dict__).__name__, C.__dict__.__setitem__ if hasattr(C.__dict__, "__setitem__") else "no __setitem__"))
show("vars(C) is mappingproxy", lambda: type(vars(C)).__name__)
show("__module__ set", lambda: (setattr(N, "__module__", "mm"), N.__module__, repr(N))[1:])
# immutable type texts
show("int.foo = 1", lambda: setattr(int, "foo", 1))
show("del int.real", lambda: delattr(int, "real"))
show("type.__setattr__(int)", lambda: type.__setattr__(int, "foo", 1))
show("subclass of immutable is mutable", lambda: (setattr(type("I2", (int,), {}), "foo", 1), "ok")[1])
print(sys.version_info[:2])
