# C1 ticket 8: every class and instance inherits object's slots (__ne__, __lt__, __repr__, __sizeof__, ...)
# by normal lookup, before __getattr__ and before the metaclass; object's slots are shared objects.
# __reduce__, __reduce_ex__ and __getstate__ come with ticket 10 and are not tested here.


class P:
    pass


class E:
    __slots__ = ("a",)

    def __eq__(self, o):
        return NotImplemented


class PE:
    def __eq__(self, o):
        return True


class Proxy:
    def __getattr__(self, name):
        return "proxied:" + name


class M(type):
    def __repr__(cls):
        return "M!"

    def extra(cls):
        return "extra"


class WithMeta(metaclass=M):
    pass


def show(label, fn):
    try:
        r = fn()
        print(label, "->", repr(r))
    except Exception as e:
        print(label, "-> EXC", type(e).__name__, e)


NAMES = ("__ne__", "__eq__", "__lt__", "__le__", "__gt__", "__ge__", "__hash__", "__repr__", "__str__",
         "__sizeof__", "__init_subclass__", "__subclasshook__", "__getattribute__", "__setattr__",
         "__delattr__", "__dir__", "__format__", "__init__", "__new__", "__class__", "__doc__")

for nm in NAMES:
    print("hasattr", nm, hasattr(P(), nm), hasattr(E(), nm), hasattr(P, nm), hasattr(Proxy(), nm),
          hasattr(WithMeta, nm))

p = P()
show("P().__ne__(P())", lambda: P().__ne__(P()))
show("P().__lt__(P())", lambda: P().__lt__(P()))
show("P().__le__/__gt__/__ge__", lambda: (P().__le__(p), P().__gt__(p), P().__ge__(p)))
show("P().__eq__(1)", lambda: P().__eq__(1))
show("P.__lt__(P(), P())", lambda: P.__lt__(P(), P()))
show("P.__ne__(p, p)", lambda: P.__ne__(p, p))
show("p.__ne__(p), p.__eq__(p)", lambda: (p.__ne__(p), p.__eq__(p)))
show("PE().__ne__(1)", lambda: PE().__ne__(1))
show("E().__ne__(E())", lambda: E().__ne__(E()))
# object().__ne__ is a builtin value's dunder (plan section 7), not tested here
show("P.__ne__ is object.__ne__", lambda: P.__ne__ is object.__ne__)
show("P.__repr__ is object.__repr__", lambda: P.__repr__ is object.__repr__)
show("P.__eq__ is object.__eq__", lambda: (P.__eq__ is object.__eq__, P.__hash__ is object.__hash__, P.__str__ is object.__str__))
show("object.__ne__ is object.__ne__", lambda: object.__ne__ is object.__ne__)
show("str.upper is str.upper", lambda: str.upper is str.upper)
show("str.upper(...)", lambda: str.upper("ab"))
# repr(p) == p.__repr__() waits for ticket 11 (the default repr is still '<P object>')
show("p.__str__() == str(p)", lambda: p.__str__() == str(p))
show("p.__repr__() == object.__repr__(p)", lambda: p.__repr__() == object.__repr__(p) == P.__repr__(p))
show("p.__hash__() == hash(p)", lambda: p.__hash__() == hash(p))
show("P.__init_subclass__()", lambda: P.__init_subclass__())
show("P.__subclasshook__(P)", lambda: P.__subclasshook__(P))
show("P().__sizeof__() > 0", lambda: P().__sizeof__() > 0)
show("type(P().__sizeof__())", lambda: type(P().__sizeof__()).__name__)
show("P().__format__('x')", lambda: P().__format__("x"))
show("P().__format__('') == str(p)", lambda: p.__format__("") == str(p))
show("p.__getattribute__('__class__')", lambda: p.__getattribute__("__class__").__name__)
show("p.__setattr__", lambda: (p.__setattr__("z", 3), p.z))
show("p.__delattr__", lambda: (p.__delattr__("z"), hasattr(p, "z")))
show("P.__new__(P)", lambda: type(P.__new__(P)).__name__)
show("P().__new__ is object.__new__", lambda: P().__new__ is object.__new__)
show("Proxy().foo", lambda: Proxy().foo)
show("Proxy().__lt__(1)", lambda: Proxy().__lt__(1))
show("Proxy().__ne__(1)", lambda: Proxy().__ne__(1))
show("Proxy() == Proxy()", lambda: Proxy() == Proxy())
show("WithMeta.__repr__ is object.__repr__", lambda: WithMeta.__repr__ is object.__repr__)
show("M.__repr__(WithMeta)", lambda: M.__repr__(WithMeta))
show("WithMeta.extra()", lambda: WithMeta.extra())
show("WithMeta().__repr__ is bound", lambda: WithMeta().__repr__().startswith("<__main__.WithMeta object"))
show("P() != P()", lambda: P() != P())
show("p != p", lambda: p != p)
show("sorted keys still work", lambda: sorted([3, 1, 2]))


class MS(type):
    def __sizeof__(cls):
        return 77


class WM(metaclass=MS):
    pass


class L(list):
    pass


class Dd(dict):
    pass


class St(set):
    pass


class Ba(bytearray):
    pass


import sys  # noqa: E402

# sys.getsizeof looks __sizeof__ up on the type: the metaclass for a class (CPython adds a GC header)
show("type(sys.getsizeof(P))", lambda: type(sys.getsizeof(P)).__name__)
show("sys.getsizeof(WM) >= 77", lambda: sys.getsizeof(WM) >= 77)
show("unhashable bases' __hash__", lambda: (L.__hash__, Dd.__hash__, St.__hash__, Ba.__hash__, L().__hash__))
