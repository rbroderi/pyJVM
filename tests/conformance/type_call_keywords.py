# SPDX-License-Identifier: GPL-3.0-or-later
# C1 ticket 12: type.__call__ reached with keywords (type.__call__ and super().__call__ in a metaclass), a metaclass
# without __new__ called with other than three arguments, and type.__new__'s argument texts (3.15 names frozendict).


def show(label, fn):
    try:
        print(label, "->", fn())
    except BaseException as e:
        print(label, "-> EXC", type(e).__name__, str(e))


class MetaA(type):
    pass


class MetaInitOnly(type):
    def __init__(cls, *a, **kw):
        print("MetaInitOnly.__init__ ran")


class MetaCall(type):
    def __call__(cls, *a, **kw):
        return type.__call__(cls, *a, **kw)


class MetaSuperCall(type):
    def __call__(cls, *a, **kw):
        return super().__call__(*a, **kw)


class Kw(metaclass=MetaCall):
    def __init__(self, a, b=0):
        self.v = (a, b)


class Kw2(metaclass=MetaSuperCall):
    def __init__(self, a, b=0):
        self.v = (a, b)


show("type.__call__ kw", lambda: Kw(1, b=2).v)
show("super().__call__ kw", lambda: Kw2(1, b=2).v)
show("type.__call__(Kw, 1, b=2).v", lambda: type.__call__(Kw, 1, b=2).v)
show("type.__call__(int, '5')", lambda: type.__call__(int, '5'))
show("type.__call__(dict, a=1)", lambda: type.__call__(dict, a=1))
show("type.__call__(MetaA, 'X', (), {}).__name__", lambda: type.__call__(MetaA, 'X', (), {}).__name__)
show("type.__call__()", lambda: type.__call__())
show("type.__call__(5)", lambda: type.__call__(5))
show("MetaA(5)", lambda: MetaA(5))
show("MetaA()", lambda: MetaA())
show("MetaA('X', (), {}, 1)", lambda: MetaA('X', (), {}, 1))
show("MetaA('X', ())", lambda: MetaA('X', ()))
show("MetaA(5, kw=1)", lambda: MetaA(5, kw=1))
show("MetaA.__call__(MetaA, 5)", lambda: MetaA.__call__(MetaA, 5))
show("MetaInitOnly(5)", lambda: MetaInitOnly(5))
show("MetaA(1, 2, 3)", lambda: MetaA(1, 2, 3))
show("MetaA('X', 2, 3)", lambda: MetaA('X', 2, 3))
show("MetaA('X', (), 3)", lambda: MetaA('X', (), 3))
show("type(1, 2, 3)", lambda: type(1, 2, 3))
show("type('X', 2, 3)", lambda: type('X', 2, 3))
show("type('X', (), 3)", lambda: type('X', (), 3))
show("type.__new__(type, 1, (), {})", lambda: type.__new__(type, 1, (), {}))
show("type.__new__(type, 'X', 2, {})", lambda: type.__new__(type, 'X', 2, {}))
show("type.__new__(type, 'X', (), 3)", lambda: type.__new__(type, 'X', (), 3))
show("type.__new__(int, 'X', (), {}, a=1)", lambda: type.__new__(int, 'X', (), {}, a=1))
show("type.__new__(a=1)", lambda: type.__new__(a=1))
show("type.__new__(5, a=1)", lambda: type.__new__(5, a=1))
show("type.__new__(type, 'X', a=1)", lambda: type.__new__(type, 'X', a=1))
show("type(1, 2)", lambda: type(1, 2))
show("type()", lambda: type())
show("MetaA('X', (), {}).__name__", lambda: MetaA('X', (), {}).__name__)
show("type(MetaA('X', (), {})).__name__", lambda: type(MetaA('X', (), {})).__name__)
