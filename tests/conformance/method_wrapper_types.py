# C1 ticket 17: method-wrapper, wrapper_descriptor and method_descriptor types (plan section 3.10, last bullet).
import copy
import re
import types


def R(value):
    return re.sub(r"0x[0-9a-fA-F]+", "0xN", repr(value))


def show(label, fn):
    try:
        value = fn()
    except Exception as e:
        value = "%s: %s" % (type(e).__name__, e)
    print(label, "->", value)


def gen():
    yield 1
    yield 2
    yield 3


async def coro():
    return 1


async def agen():
    yield 1


def f(a, b=2):
    return a + b


class C:
    def __init__(self, v=0):
        self.v = v

    def m(self, x):
        return x


g, co, ag = gen(), coro(), agen()
m = C().m

print("types")
for label, fn in [
    ("g.__next__", lambda: g.__next__),
    ("type(g).__next__", lambda: type(g).__next__),
    ("type(g).__iter__", lambda: type(g).__iter__),
    ("type(g).send", lambda: type(g).send),
    ("type(g).throw", lambda: type(g).throw),
    ("type(g).close", lambda: type(g).close),
    ("g.send", lambda: g.send),
    ("co.send", lambda: co.send),
    ("type(co).send", lambda: type(co).send),
    ("type(co).__await__", lambda: type(co).__await__),
    ("ag.__anext__", lambda: ag.__anext__),
    ("type(ag).__anext__", lambda: type(ag).__anext__),
    ("type(ag).asend", lambda: type(ag).asend),
    ("len.__call__", lambda: len.__call__),
    ("f.__call__", lambda: f.__call__),
    ("C.__call__", lambda: C.__call__),
    ("C().m.__call__", lambda: C().m.__call__),
    ("int.__call__", lambda: int.__call__),
    ("type.__call__", lambda: type.__call__),
    ("staticmethod.__call__", lambda: staticmethod.__call__),
    ("[].__len__", lambda: [].__len__),
    ("(1).__add__", lambda: (1).__add__),
    ("''.__str__", lambda: "".__str__),
    ("[].append", lambda: [].append),
    ("list.append", lambda: list.append),
    ("list.__len__", lambda: list.__len__),
    ("list.__getitem__", lambda: list.__getitem__),
    ("str.__getitem__", lambda: str.__getitem__),
    ("dict.__getitem__", lambda: dict.__getitem__),
    ("int.__add__", lambda: int.__add__),
    ("str.join", lambda: str.join),
    ("object.__init__", lambda: object.__init__),
    ("dict.fromkeys", lambda: dict.fromkeys),
    ("int.__new__", lambda: int.__new__),
]:
    show(label, lambda: type(fn()).__name__)

print("the types module")
print(type(g.__next__) is types.MethodWrapperType, type(type(g).__next__) is types.WrapperDescriptorType)
print(type(str.join) is types.MethodDescriptorType, type([].append) is types.BuiltinMethodType)

print("__self__")
print(g.__next__.__self__ is g, len.__call__.__self__ is len, f.__call__.__self__ is f)
print(C.__call__.__self__ is C, m.__call__.__self__ is m, dict.fromkeys.__self__ is dict)
show("list.append.__self__", lambda: list.append.__self__)
show("type(g).__next__.__self__", lambda: type(g).__next__.__self__)

print("names")
for label, fn in [
    ("g.__next__", lambda: g.__next__),
    ("type(g).send", lambda: type(g).send),
    ("len.__call__", lambda: len.__call__),
    ("C.__call__", lambda: C.__call__),
    ("[].append", lambda: [].append),
    ("list.__len__", lambda: list.__len__),
    ("dict.fromkeys", lambda: dict.fromkeys),
]:
    obj = fn()
    show(label, lambda: (obj.__name__, obj.__qualname__))
    show(label + " __objclass__", lambda: obj.__objclass__)

print("calls through the type")
print(type(g).__next__(g), type(g).send(g, None), type(g).__iter__(g) is g, type(g).close(g))
show("type(g).__next__()", lambda: type(g).__next__())
show("type(g).__next__(1)", lambda: type(g).__next__(1))
show("type(g).send()", lambda: type(g).send())
show("type(g).send(1, None)", lambda: type(g).send(1, None))
show("type(g).close(co)", lambda: type(g).close(co))
show("type(co).send(g, None)", lambda: type(co).send(g, None))
show("type(ag).__anext__(1)", lambda: type(ag).__anext__(1))
show("type(ag).asend()", lambda: type(ag).asend())
show("callable", lambda: (callable(type(g).__next__), callable(g.__next__), callable(f.__call__)))

print("calls through __call__")
w = f.__call__
print(f.__call__(1), f.__call__(1, b=5), w(1, b=7), w(a=2))
print(C.__call__(3).v, C.__call__(v=4).v, len.__call__([1, 2]), m.__call__(9))
print(type.__call__(int, "5"), type.__call__(dict, a=1), int.__call__("7"))
print(f.__call__ == f.__call__, f.__call__ is f.__call__, len.__call__.__call__([1]))

print("reprs")
for obj in [g.__next__, f.__call__, len.__call__, C.__call__, [].__len__, (1).__add__, "".__str__,
            type(g).__next__, list.__len__, int.__add__, type(g).send, str.join, object.__init__, type.__call__]:
    print(R(obj))

print("reduce and copy")
print([].append.__reduce__(), (1).__add__.__reduce_ex__(2), list.append.__reduce__())
show("(1).__add__.__reduce__(1)", lambda: (1).__add__.__reduce__(1))
show("(1).__add__.__reduce_ex__()", lambda: (1).__add__.__reduce_ex__())
print(copy.deepcopy("a%s".__mod__)(2),copy.copy(len.__call__)([1, 2, 3]), copy.deepcopy(f.__call__)(1))
print(copy.deepcopy([].append) is not None, copy.deepcopy(list.append) is list.append)

print("eq and hash")
x, a, b = [], [], []
for label, p, q in [
    ("f.__call__", lambda: f.__call__, lambda: f.__call__),
    ("x.append", lambda: x.append, lambda: x.append),
    ("a.append b.append", lambda: a.append, lambda: b.append),
    ("int.__add__", lambda: int.__add__, lambda: int.__add__),
    ("(1).__add__", lambda: (1).__add__, lambda: (1).__add__),
    ("type(g).__next__", lambda: type(g).__next__, lambda: type(g).__next__),
    ("g.__next__", lambda: g.__next__, lambda: g.__next__),
    ("list.append str.join", lambda: list.append, lambda: str.join),
]:
    u, v = p(), q()
    print(label, u == v, u != v, hash(u) == hash(v) if u == v else "-", len({u, v}), v in {u: 1})
show("str.maketrans.__self__", lambda: str.maketrans.__self__)
show("type(g).send(g, value=None)", lambda: type(g).send(g, value=None))

co.close()
