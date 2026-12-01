# `__call__` as an attribute of the builtin callables (CPython's method-wrapper): functions, lambdas, bound methods,
# builtins, builtin bound methods, classes and builtin types; a class's own `__call__` (its instances') and a metaclass
# `__call__` keep winning; a function's own `__call__` attribute shadows the wrapper; an instance whose class has no
# `__call__` still has none. test_socket's ThreadableTest checks `hasattr(test_func, '__call__')`. Runs on POSIX and
# Windows.


def plain(a, b=2, *, c=3):
    return ("plain", a, b, c)


class Thing:
    def meth(self, x, y=0):
        return ("meth", x, y)

    @classmethod
    def cm(cls, x):
        return ("cm", cls.__name__, x)

    @staticmethod
    def sm(x):
        return ("sm", x)


class WithCall:
    def __call__(self, x):
        return ("instance call", x)


class Meta(type):
    def __call__(cls, *args, **kwargs):
        return ("meta call", cls.__name__, args, sorted(kwargs.items()))


class ViaMeta(metaclass=Meta):
    pass


class Plain:
    pass


t = Thing()
kinds = [
    ("function", plain),
    ("lambda", lambda x=1: ("lambda", x)),
    ("bound method", t.meth),
    ("classmethod", Thing.cm),
    ("staticmethod", Thing.sm),
    ("builtin", len),
    ("builtin bound method", [].append),
    ("class", Plain),
    ("builtin type", int),
    ("metaclass class", ViaMeta),
    ("instance with __call__", WithCall()),
    ("instance without __call__", Plain()),
]
for label, obj in kinds:
    print(label, "hasattr", hasattr(obj, "__call__"), "callable", callable(obj))

print(plain.__call__(1))
print(plain.__call__(1, b=5, c=6))
print((lambda x=1: ("lambda", x)).__call__(x=9))
print(t.meth.__call__(4, y=7))
print(Thing.cm.__call__(5))
print(Thing.sm.__call__(x=6))
print(len.__call__([1, 2, 3]))
lst = []
lst.append.__call__(8)
print(lst)
print(type(Plain.__call__()).__name__)
print(int.__call__("12"), int.__call__("ff", base=16))
print(ViaMeta.__call__(1, k=2))
print(ViaMeta(3))
print(WithCall().__call__(10))
print(WithCall.__call__(WithCall(), 11))
print(plain.__call__.__name__, t.meth.__call__.__name__, len.__call__.__name__)
try:
    Plain().__call__
except AttributeError as e:
    print("instance without __call__: AttributeError")


def shadowed():
    return "shadowed"


shadowed.__call__ = "own attribute"
print(shadowed.__call__, shadowed())
print(plain.__call__.__call__(2))

# A `__call__` inherited from a builtin base (type, staticmethod) is that base's unbound slot wrapper, not the wrapper
# that would call the class itself.
import abc


class P:
    def __init__(self, *args):
        self.args = args


class MetaA(type):
    pass


class MetaB(MetaA):
    def __call__(cls, *a):
        return ("MetaB", MetaA.__call__(cls, *a).args)


class K(metaclass=MetaB):
    def __init__(self, *args):
        self.args = args


class S(staticmethod):
    pass


for label, value in [("MetaA.__call__(P)", lambda: MetaA.__call__(P)), ("MetaA.__call__(P, 1, 2)", lambda: MetaA.__call__(P, 1, 2)),
                     ("abc.ABCMeta.__call__(P)", lambda: abc.ABCMeta.__call__(P)), ("type.__call__(P, 3)", lambda: type.__call__(P, 3))]:
    r = value()
    print(label, type(r).__name__, r.args)
print("K()", K(), K(1, 2))
# S(len) itself is not constructed: pyJVM cannot instantiate a staticmethod subclass with arguments (reported)
print("S.__call__", S.__call__(staticmethod(len), [1]), staticmethod.__call__(staticmethod(len), [1, 2]))
for label, f in [("type.__call__(5)", lambda: type.__call__(5)), ("MetaA.__call__()", lambda: MetaA.__call__()),
                 ("S.__call__(len)", lambda: S.__call__(len, [1]))]:
    try:
        f()
    except TypeError as e:
        print(label, "TypeError:", e)
call = getattr(MetaA, "__call__")
print("getattr", type(call(P)).__name__)
# type.__call__ with a metaclass as self creates a class, as calling the metaclass does
for label, make in [("MetaA('X', (), {})", lambda: MetaA("X", (), {"a": 1})),
                    ("type.__call__(MetaA, 'Y', (), {})", lambda: type.__call__(MetaA, "Y", (), {"a": 2})),
                    ("MetaA.__call__(MetaA, 'Z', (P,), {})", lambda: MetaA.__call__(MetaA, "Z", (P,), {"a": 3}))]:
    made = make()
    print(label, type(made).__name__, made.__name__, made.a, [c.__name__ for c in made.__mro__])


class MetaI(type):
    def __init__(cls, name, bases, ns):
        super().__init__(name, bases, ns)
        cls.tag = "init " + name


W = type.__call__(MetaI, "W", (), {})
print("MetaI", type(W).__name__, W.tag, type.__call__(type, 5).__name__)


class MetaN(type):
    def __new__(mcls, name, bases, ns):
        ns = dict(ns, made_by="MetaN.__new__")
        return super().__new__(mcls, name, bases, ns)


class MetaNI(MetaN, MetaI):
    pass


# __new__ and an inherited __init__: both run, as CPython's type_call does
for label, make in [("MetaNI('X', (), {})", lambda: MetaNI("X", (), {})),
                    ("type.__call__(MetaNI, 'Y', (), {})", lambda: type.__call__(MetaNI, "Y", (), {})),
                    ("MetaN('Z', (), {})", lambda: MetaN("Z", (), {}))]:
    made = make()
    print(label, type(made).__name__, made.made_by, getattr(made, "tag", "no tag"))


class Plain3:
    def __init__(self, a, b, c):
        self.abc = (a, b, c)


print("Plain3", Plain3(1, 2, 3).abc)
