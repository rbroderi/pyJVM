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
