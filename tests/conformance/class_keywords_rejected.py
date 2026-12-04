# SPDX-License-Identifier: GPL-3.0-or-later
# C1 ticket 12: class keywords that nothing consumes reach object.__init_subclass__ and raise, with or without a
# metaclass; a metaclass whose __new__ and __init__ take them works; object.__init_subclass__'s texts name the class.
import abc
import enum
import types


def show(label, fn):
    try:
        print(label, "->", fn())
    except BaseException as e:
        print(label, "-> EXC", type(e).__name__, str(e))


class MetaA(type):
    pass


class WithIS:
    def __init_subclass__(cls, flag=None, **kw):
        super().__init_subclass__(**kw)
        cls.flag = flag


class MetaK(type):
    def __new__(m, name, bases, ns, **kw):
        return super().__new__(m, name, bases, ns)

    def __init__(cls, name, bases, ns, **kw):
        super().__init__(name, bases, ns)


class MetaInitOnly(type):
    def __init__(cls, name, bases, ns, **kw):
        super().__init__(name, bases, ns)


class MetaNewOnly(type):
    def __new__(m, name, bases, ns, **kw):
        return super().__new__(m, name, bases, ns)


class Direct:
    def __init_subclass__(cls, **kw):
        object.__init_subclass__(**kw)


class Plain0:
    pass


def cls_stmt(src):
    g = {"MetaA": MetaA, "WithIS": WithIS, "MetaK": MetaK, "MetaInitOnly": MetaInitOnly, "MetaNewOnly": MetaNewOnly, "Direct": Direct}
    exec(src, g)
    return g["X"].__name__


show("MetaA('X', (), {}, kw=1)", lambda: MetaA('X', (), {}, kw=1))
show("type('X', (), {}, kw=1)", lambda: type('X', (), {}, kw=1))
show("class X(kw=1)", lambda: cls_stmt("class X(kw=1): pass"))
show("class X(metaclass=MetaA, kw=1)", lambda: cls_stmt("class X(metaclass=MetaA, kw=1): pass"))
show("class X(int, kw=1)", lambda: cls_stmt("class X(int, kw=1): pass"))
show("class X(Exception, kw=1)", lambda: cls_stmt("class X(Exception, kw=1): pass"))
show("types.new_class kw", lambda: types.new_class('X', (), {'kw': 1}))
show("class X(WithIS, flag=3, other=1)", lambda: cls_stmt("class X(WithIS, flag=3, other=1): pass"))
show("class X(WithIS, flag=3).flag", lambda: (g := {"WithIS": WithIS}, exec("class X(WithIS, flag=3): pass", g), g["X"].flag)[2])
show("class X(metaclass=MetaK, kw=1)", lambda: cls_stmt("class X(metaclass=MetaK, kw=1): pass"))
show("class X(metaclass=MetaInitOnly, kw=1)", lambda: cls_stmt("class X(metaclass=MetaInitOnly, kw=1): pass"))
show("class X(metaclass=MetaNewOnly, kw=1)", lambda: cls_stmt("class X(metaclass=MetaNewOnly, kw=1): pass"))
show("MetaInitOnly('X', (), {}, kw=1)", lambda: MetaInitOnly('X', (), {}, kw=1))
show("MetaK('X', (), {}, kw=1)", lambda: MetaK('X', (), {}, kw=1).__name__)
show("class X(Direct, a=1)", lambda: cls_stmt("class X(Direct, a=1): pass"))
show("object.__init_subclass__(a=1)", lambda: object.__init_subclass__(a=1))
show("object.__init_subclass__(1, a=2)", lambda: object.__init_subclass__(1, a=2))
show("object.__init_subclass__()", lambda: object.__init_subclass__())
show("WithIS.__init_subclass__(other=1)", lambda: WithIS.__init_subclass__(other=1))
show("super(Plain0, Plain0).__init_subclass__(a=1)", lambda: super(Plain0, Plain0).__init_subclass__(a=1))
show("super(Plain0, Plain0).__init_subclass__(1)", lambda: super(Plain0, Plain0).__init_subclass__(1))
show("super(Plain0, Plain0).__init_subclass__()", lambda: super(Plain0, Plain0).__init_subclass__())
show("Plain0.__init_subclass__(a=1)", lambda: Plain0.__init_subclass__(a=1))
show("Plain0.__init_subclass__(1)", lambda: Plain0.__init_subclass__(1))
show("Plain0.__init_subclass__()", lambda: Plain0.__init_subclass__())
show("Plain0().__init_subclass__(a=1)", lambda: Plain0().__init_subclass__(a=1))
show("object.__init_subclass__(1)", lambda: object.__init_subclass__(1))


def mk_plain_kw():
    class PK(x=1):
        pass


def mk_local():
    class Q:
        pass
    return Q


Q = mk_local()
show("nested class X(x=1) names the qualname", mk_plain_kw)
show("local Q.__init_subclass__(a=1)", lambda: Q.__init_subclass__(a=1))
show("local Q.__init_subclass__(1)", lambda: Q.__init_subclass__(1))
show("super(Q, Q).__init_subclass__(a=1)", lambda: super(Q, Q).__init_subclass__(a=1))


class HookABC(abc.ABC):
    def __init_subclass__(cls, flag=None, **kw):
        super().__init_subclass__(**kw)
        cls.flag = flag


def stdlib_stmt(src):
    g = {"abc": abc, "enum": enum, "HookABC": HookABC}
    exec(src, g)
    return g["X"]


# metaclasses that pass the keywords on to type.__new__ (ABCMeta, EnumType)
show("class X(HookABC, flag=5).flag", lambda: stdlib_stmt("class X(HookABC, flag=5): pass").flag)
show("class X(HookABC, flag=5, other=1)", lambda: stdlib_stmt("class X(HookABC, flag=5, other=1): pass"))
show("class X(abc.ABC, kw=1)", lambda: stdlib_stmt("class X(abc.ABC, kw=1): pass"))
show("class X(enum.Enum, kw=1)", lambda: stdlib_stmt("class X(enum.Enum, kw=1):\n    A = 1"))
show("class X(enum.Flag, boundary=enum.STRICT)", lambda: list(stdlib_stmt("class X(enum.Flag, boundary=enum.STRICT):\n    A = 1\n    B = 2")))
