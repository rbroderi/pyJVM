# SPDX-License-Identifier: GPL-3.0-or-later
# CPython-only: subclasses of staticmethod / classmethod / property with extra constructor arguments, per lane.
import sys


def show(label, fn):
    try:
        print(label, "->", fn())
    except BaseException as e:
        print(label, "-> EXC", type(e).__name__, str(e)[:200])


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

    show(n + " Plain(len)", lambda: type(Plain(len)).__name__)
    show(n + " Plain()", lambda: type(Plain()).__name__)
    show(n + " Plain(len, 1)", lambda: type(Plain(len, 1)).__name__)
    show(n + " Plain(fn=len)", lambda: type(Plain(fn=len)).__name__)
    show(n + " Plain(fget=len)", lambda: type(Plain(fget=len)).__name__)
    show(n + " Init(len, 't')", lambda: Init(len, "t").tag)
    show(n + " Init(len, tag='t')", lambda: Init(len, tag="t").tag)
    show(n + " Init(len)", lambda: Init(len).tag)
    show(n + " New(len, 't')", lambda: type(New(len, "t")).__name__)
    show(n + " base.__new__(base)", lambda: type(base.__new__(base)).__name__)
    show(n + " base.__new__(Plain, len)", lambda: type(base.__new__(Plain, len)).__name__)
    show(n + " base(len).__init__(len)", lambda: base(len).__init__(len))
    show(n + " has own __new__", lambda: "__new__" in base.__dict__)
    show(n + " instance attr", lambda: (p := Plain(len), setattr(p, "x", 1), p.x)[2])
    show(n + " callable(Plain(len))", lambda: callable(Plain(len)))
    show(n + " repr", lambda: repr(Plain(len)).split(" at ")[0][:60])


class Host:
    pass


class S(staticmethod):
    pass


show("call S(len) directly", lambda: S(len)("abc"))
show("S in class", lambda: (setattr(Host, "s", S(len)), Host.s("ab"), Host().s("abc"), type(Host.__dict__["s"]).__name__)[1:])
show("__get__ on S", lambda: S(len).__get__(None, Host) is len)
print(sys.version_info[:2])
