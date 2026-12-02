# SPDX-License-Identifier: GPL-3.0-or-later
# C1 ticket 12: subclasses of staticmethod, classmethod and property: construction (3.15 validates in __new__,
# 3.13/3.14 in __init__), the builtin __new__/__init__ called explicitly, calling, callable(), isinstance, __func__/__wrapped__.
# Left out: repr of an instance (ticket 11) and type(Host.__dict__['s']) (kept as the builtin descriptor, plan section 7).
import abc


def show(label, fn):
    try:
        print(label, "->", fn())
    except BaseException as e:
        print(label, "-> EXC", type(e).__name__, str(e))


for base in (staticmethod, classmethod, property):
    n = base.__name__

    class Plain(base):
        pass

    class Init(base):
        def __init__(self, fn, tag=None):
            super().__init__(fn)
            self.tag = tag

    class New(base):
        def __new__(cls, fn, tag=None):
            return super().__new__(cls, fn) if base is not property else super().__new__(cls)

    class InitOnly(base):
        def __init__(self, *a, **k):
            self.seen = (a, k)

    show(n + " Plain(len)", lambda: type(Plain(len)).__name__)
    show(n + " Plain()", lambda: type(Plain()).__name__)
    show(n + " Plain(len, 1)", lambda: type(Plain(len, 1)).__name__)
    show(n + " Plain(fn=len)", lambda: type(Plain(fn=len)).__name__)
    show(n + " Plain(fget=len)", lambda: type(Plain(fget=len)).__name__)
    show(n + " Plain(len, fget=len)", lambda: type(Plain(len, fget=len)).__name__)
    show(n + " Plain(1, 2, 3, 4, 5)", lambda: type(Plain(1, 2, 3, 4, 5)).__name__)
    show(n + " Plain(doc='d').__doc__", lambda: Plain(doc='d').__doc__)
    show(n + " Init(len, 't')", lambda: Init(len, "t").tag)
    show(n + " Init(len, tag='t')", lambda: Init(len, tag="t").tag)
    show(n + " Init(len)", lambda: Init(len).tag)
    show(n + " InitOnly(1, 2, k=3)", lambda: InitOnly(1, 2, k=3).seen)
    show(n + " InitOnly().__func__", lambda: getattr(InitOnly(), '__func__', 'nofunc'))
    show(n + " New(len, 't')", lambda: type(New(len, "t")).__name__)
    show(n + " New(len)", lambda: type(New(len)).__name__)
    show(n + " base.__new__(base)", lambda: type(base.__new__(base)).__name__)
    show(n + " base.__new__(base, len)", lambda: type(base.__new__(base, len)).__name__)
    show(n + " base.__new__(Plain, len)", lambda: type(base.__new__(Plain, len)).__name__)
    show(n + " base.__new__(Plain, len, 1)", lambda: type(base.__new__(Plain, len, 1)).__name__)
    show(n + " base.__new__(Plain, fn=len)", lambda: type(base.__new__(Plain, fn=len)).__name__)
    show(n + " base.__new__(int)", lambda: type(base.__new__(int)).__name__)
    show(n + " base.__new__()", lambda: base.__new__())
    show(n + " base(len).__init__(len)", lambda: base(len).__init__(len))
    show(n + " has own __new__", lambda: "__new__" in base.__dict__)
    show(n + " instance attr", lambda: (p := Plain(len), setattr(p, "x", 1), p.x)[2])
    show(n + " callable(Plain(len))", lambda: callable(Plain(len)))
    show(n + " callable(base(len))", lambda: callable(base(len)))
    show(n + " isinstance(Plain(len), base)", lambda: isinstance(Plain(len), base))
    show(n + " Plain(len).fget is len", lambda: Plain(len).fget is len)
    show(n + " base()", lambda: type(base()).__name__)
    show(n + " base(len, 1)", lambda: type(base(len, 1)).__name__)
    show(n + " base(fn=len)", lambda: base(fn=len))
    show(n + " base(f=len)", lambda: base(f=len))
    if base is not property:
        show(n + " Plain(len).__func__ is len", lambda: Plain(len).__func__ is len)
        show(n + " Plain(len).__wrapped__ is len", lambda: Plain(len).__wrapped__ is len)
        show(n + " base(len).__init__()", lambda: base(len).__init__())


class Host:
    pass


class S(staticmethod):
    pass


class CM(classmethod):
    pass


class P(property):
    pass


class InitKw(staticmethod):
    def __init__(self, fn):
        super().__init__(fn, k=1)


class PInit(property):
    def __init__(self, fn):
        super().__init__(fn, fdel=3, nope=1)


show("S(len)('abc')", lambda: S(len)("abc"))
show("S in class", lambda: (setattr(Host, "s", S(len)), Host.s("ab"), Host().s("abc"))[1:])
show("CM in class", lambda: (setattr(Host, "c", CM(lambda cls: cls.__name__)), Host.c(), Host().c())[1:])
show("P in class", lambda: (setattr(Host, "p", P(lambda self: 7)), Host().p)[1])
show("S(len).__func__ is len", lambda: S(len).__func__ is len)
show("S(len).__wrapped__ is len", lambda: S(len).__wrapped__ is len)
show("isinstance(S(len), staticmethod)", lambda: isinstance(S(len), staticmethod))
show("isinstance(CM(len), staticmethod)", lambda: isinstance(CM(len), staticmethod))
show("isinstance(CM(len), classmethod)", lambda: isinstance(CM(len), classmethod))
show("isinstance(P(len), property)", lambda: isinstance(P(len), property))
show("staticmethod()", lambda: staticmethod())
show("classmethod()", lambda: classmethod())
show("staticmethod(len, k=1)", lambda: staticmethod(len, k=1))
show("CM(len)(1)", lambda: CM(len)(1))
show("P(len)(1)", lambda: P(len)(1))
show("S.__call__(S(len), 'ab')", lambda: S.__call__(S(len), "ab"))
show("super().__init__(fn, k=1)", lambda: InitKw(len))
show("property super().__init__ nope", lambda: PInit(len))
show("P(len, None, None, 'd').__doc__", lambda: P(len, None, None, "d").__doc__)
show("P(len).fset", lambda: P(len).fset)


class AbsHost(abc.ABC):
    @abc.abstractstaticmethod
    def s():
        return "s"

    @abc.abstractclassmethod
    def c(cls):
        return cls.__name__


show("abstractstaticmethod/abstractclassmethod", lambda: (AbsHost.s(), AbsHost.c(), sorted(AbsHost.__abstractmethods__)))


def doc_f():
    "fdoc"


# __init__ on a builtin descriptor replaces its fields, as in CPython
pr = property()
show("property().__init__(len)", lambda: (pr.__init__(len), pr.fget is len, pr.fset, pr.__doc__ == len.__doc__))
pr2 = property(len, doc="d")
show("property(len, doc).__init__(doc_f)", lambda: (pr2.__init__(doc_f), pr2.fget is doc_f, pr2.__doc__))
pr3 = property(doc_f)
show("property(doc_f).__init__(None, abs)", lambda: (pr3.__init__(None, abs), pr3.fget, pr3.fset is abs, pr3.__doc__))
sm = staticmethod(len)
show("staticmethod(len).__init__(abs)", lambda: (sm.__init__(abs), sm.__func__ is abs, sm.__wrapped__ is abs, sm.__name__))
cm = classmethod(len)
show("classmethod(len).__init__(doc_f)", lambda: (cm.__init__(doc_f), cm.__func__ is doc_f, cm.__name__, cm.__doc__))


class HostS:
    m = staticmethod(len)


HostS.__dict__["m"].__init__(abs)
show("re-initialised staticmethod in a class", lambda: HostS.m(-3))


def old_f():
    return "old"


def new_g():
    return "new"


class HostR:
    sm = staticmethod(old_f)
    cm = classmethod(lambda cls: "cm-old")
    p = property(lambda self: "p-old")


HostR.__dict__["sm"].__init__(new_g)
HostR.__dict__["cm"].__init__(lambda cls: "cm-new")
HostR.__dict__["p"].__init__(lambda self: "p-new")
show("re-initialised staticmethod: class, instance", lambda: (HostR.sm(), HostR().sm()))
show("re-initialised classmethod: class, instance", lambda: (HostR.cm(), HostR().cm()))
show("re-initialised property", lambda: HostR().p)
HostR.__dict__["sm"].__init__(old_f)
show("staticmethod re-initialised twice", lambda: (HostR.sm(), HostR().sm()))


class HostSub(HostR):
    pass


HostR.__dict__["cm"].__init__(lambda cls: cls.__name__)
show("re-initialised classmethod through a subclass", lambda: (HostSub.cm(), HostSub().cm()))
pn = property(old_f)


class HostN:
    x = pn


show("property __name__ from __set_name__", lambda: pn.__name__)
pn.__init__(new_g)
show("property __name__ after __init__", lambda: pn.__name__)
show("P.__new__(P) fields", lambda: (lambda p: (p.fget, p.fset, p.fdel))(P.__new__(P)))
show("S.__new__(S)('x') before 3.15", lambda: S.__new__(S)('x') if __import__('sys').version_info < (3, 15) else 'n/a')
