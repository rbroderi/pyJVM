# SPDX-License-Identifier: GPL-3.0-or-later
# C1 planning probe: one line per behaviour, no sockets, no network, no subprocesses, no files.
import array
import enum
import inspect
import pickle
import pprint
import sys
import types
import warnings


def show(label, fn):
    try:
        r = fn()
        print(label, "->", r if not isinstance(r, str) else r[:200])
    except BaseException as e:
        print(label, "-> EXC", type(e).__name__, str(e)[:200])


# 1. __bytes__
class B:
    def __bytes__(self):
        return b"ok"


class BS:
    def __bytes__(self):
        return "no"


class BI:
    def __bytes__(self):
        return b"by"

    def __index__(self):
        return 3

    def __iter__(self):
        return iter([1, 2])


class SB(str):
    def __bytes__(self):
        return b"sb"


class BB(bytes):
    def __bytes__(self):
        return b"sub"


class BR:
    def __bytes__(self):
        raise KeyError("boom")


show("1 bytes(B())", lambda: bytes(B()))
show("1 bytes(BS())", lambda: bytes(BS()))
show("1 bytes(BI())", lambda: bytes(BI()))
show("1 bytes(SB('x'))", lambda: bytes(SB("x")))
show("1 bytes(BB(b'x'))", lambda: bytes(BB(b"x")))
show("1 bytes(BR())", lambda: bytes(BR()))
show("1 bytearray(B())", lambda: bytearray(B()))
show("1 bytes(B(), 'utf-8')", lambda: bytes(B(), "utf-8"))
show("1 b'%b' % B()", lambda: b"%b" % B())
show("1 bytes(object())", lambda: bytes(object()))
show("1 inst attr __bytes__ ignored", lambda: (setattr(o := type("O", (), {})(), "__bytes__", lambda: b"i"), bytes(o))[1])
show("1 bytes.__new__(bytes, B())", lambda: bytes.__new__(bytes, B()))


# 2. co_flags and friends
def f0(a, b=1, /, c=2, *args, d, e=3, **kw):
    x = 1
    return x


def gen():
    yield 1


async def co():
    pass


async def agen():
    yield 1


def outer():
    v = 1

    def inner():
        return v
    return inner


class C:
    async def am(self):
        pass

    def m(self):
        "doc"


def flags(fn):
    c = fn.__code__
    return hex(c.co_flags & 0x3FF), c.co_argcount, c.co_posonlyargcount, c.co_kwonlyargcount


show("2 flags f0", lambda: flags(f0))
show("2 flags gen", lambda: flags(gen))
show("2 flags co", lambda: flags(co))
show("2 flags agen", lambda: flags(agen))
show("2 flags inner", lambda: flags(outer()))
show("2 flags lambda", lambda: flags(lambda *a, **k: 0))
show("2 flags C.am", lambda: flags(C.am))
show("2 full co_flags f0/co/C.m", lambda: (hex(f0.__code__.co_flags), hex(co.__code__.co_flags), hex(C.m.__code__.co_flags)))
show("2 co_varnames f0", lambda: f0.__code__.co_varnames)
show("2 co_nlocals f0", lambda: f0.__code__.co_nlocals)
show("2 co_freevars inner", lambda: outer().__code__.co_freevars)
show("2 __code__ identity", lambda: f0.__code__ is f0.__code__)
show("2 iscoroutinefunction", lambda: (inspect.iscoroutinefunction(co), inspect.iscoroutinefunction(C().am), inspect.iscoroutinefunction(f0)))
show("2 isgeneratorfunction", lambda: (inspect.isgeneratorfunction(gen), inspect.isgeneratorfunction(co)))
show("2 isasyncgenfunction", lambda: (inspect.isasyncgenfunction(agen), inspect.isasyncgenfunction(co)))
show("2 gi_code.co_flags", lambda: hex(gen().gi_code.co_flags & 0x3FF))
show("2 functools.partial coroutine", lambda: inspect.iscoroutinefunction(__import__("functools").partial(co)))
show("2 signature f0", lambda: str(inspect.signature(f0)))
show("2 types.coroutine(gen) flags", lambda: hex(types.coroutine(gen).__code__.co_flags & 0x3FF))


# 3. AugAssign with await / yield (exec: a compile error must not stop the probe)
SRC3 = '''
import asyncio
log = []
class Box:
    def __init__(self): self.v = b"a"; self.d = {"k": 1}
def tgt(box):
    log.append("target"); return box
def key(k):
    log.append("key"); return k
async def val(x):
    log.append("value"); await asyncio.sleep(0); return x
async def main():
    d = b""
    d += await val(b"x")
    box = Box()
    tgt(box).v += await val(b"b")
    tgt(box).d[key("k")] += await val(2)
    lst = [1, 2, 3]
    lst[key(0):key(2)] += await val([9])
    n = 5
    n -= await val(2)
    n **= await val(2)
    return d, box.v, box.d, lst, n
def g():
    t = 0
    t += yield 1
    t += (yield 2) * 2
    return t
def run_g():
    it = g(); out = [next(it), it.send(10)]
    try: it.send(20)
    except StopIteration as e: out.append(e.value)
    return out
res = (asyncio.run(main()), log, run_g())
'''


def run3():
    ns = {}
    exec(SRC3, ns)
    return ns["res"]


show("3 augassign await/yield", run3)
show("3 augassign yield from", lambda: (exec("def h():\n    t = 0\n    t += yield from [1, 2]\n    return t\nr = list(h())", ns := {}), ns["r"])[1])


# 7. exception MRO
class Foo(ValueError, KeyError):
    pass


class Bar(Foo, OSError):
    pass


class Baz(KeyError, ValueError):
    pass


show("7 Foo mro", lambda: [c.__name__ for c in Foo.__mro__])
show("7 Bar mro", lambda: [c.__name__ for c in Bar.__mro__])
show("7 Baz mro", lambda: [c.__name__ for c in Baz.__mro__])
show("7 issubclass", lambda: (issubclass(Foo, LookupError), issubclass(Foo, KeyError), issubclass(Bar, LookupError), issubclass(Foo, OSError)))
show("7 isinstance", lambda: (isinstance(Foo(), LookupError), isinstance(Bar(), OSError)))
show("7 Foo.mro()", lambda: [c.__name__ for c in Foo.mro()])
show("7 Foo str (KeyError repr rule)", lambda: (str(Foo("k")), str(Baz("k"))))
show("7 bad mro", lambda: type("Bad", (Exception, ValueError), {}))
show("7 Foo bases", lambda: [c.__name__ for c in Foo.__bases__])

# 8. type(int)
show("8 type(int).__name__", lambda: (type(int).__name__, int.__class__.__name__, type(type).__name__, type(Exception).__name__))
show("8 type(int) is type", lambda: (type(int) is type, int.__class__ is type, isinstance(int, type), type(ValueError) is type))
show("8 repr(type(int))", lambda: repr(type(int)))
show("8 type(C) is type", lambda: (type(C) is type, type(C).__name__))
show("8 type(int).__qualname__/__module__", lambda: (type(int).__qualname__, type(int).__module__))


# 9. exception subclass __init__
class HE(Exception):
    pass


class LTL(HE):
    def __init__(self, t):
        HE.__init__(self, "got more than %d bytes when reading %s" % (5, t))


show("9 LTL args", lambda: LTL("x").args)
show("9 HE.__init__ type", lambda: type(HE.__init__).__name__)
show("9 HE.__init__ is Exception.__init__", lambda: HE.__init__ is Exception.__init__)
show("9 HE.__new__", lambda: type(HE.__new__).__name__)
show("9 Exception.__init__(e, 1, 2)", lambda: (e := HE("a"), HE.__init__(e, 1, 2), e.args)[2])
show("9 HE.__str__/__repr__", lambda: (HE.__str__(HE("s")), HE.__repr__(HE("s"))))
show("9 OSError sub __init__", lambda: type(type("OE", (OSError,), {}).__init__).__name__)
show("9 HE.__init__(None)", lambda: HE.__init__(None))


# 10. bytes += array
def t10():
    b = b""
    b += array.array("b", b"ab")
    return b


show("10 bytes += array", t10)
show("10 bytes + array", lambda: b"x" + array.array("b", b"ab"))
show("10 bytes + array('i')", lambda: len(b"x" + array.array("i", [1])))
show("10 bytearray += array", lambda: (ba := bytearray(b"x"), ba.__iadd__(array.array("b", b"ab")))[1])
show("10 bytes + memoryview", lambda: b"x" + memoryview(b"ab"))
show("10 bytes + list", lambda: b"x" + [1])
show("10 array + bytes", lambda: array.array("b", b"ab") + b"x")
show("10 bytes.__add__(b, array)", lambda: b"x".__add__(array.array("b", b"ab")))


# 11. dict subclass __missing__
class Q(dict):
    def __missing__(self, k):
        self[k] = r = "m%d" % k
        return r


show("11 q[3]", lambda: Q()[3])
show("11 bound __getitem__", lambda: Q().__getitem__(3))
show("11 map bound", lambda: list(map(Q().__getitem__, [1, 2])))
show("11 dict.__getitem__(q, 3)", lambda: dict.__getitem__(Q(), 3))
show("11 Q.__getitem__(q, 3)", lambda: Q.__getitem__(Q(), 3))
show("11 q.get(3)", lambda: Q().get(3))
show("11 operator.getitem", lambda: __import__("operator").getitem(Q(), 3))
show("11 defaultdict bound", lambda: __import__("collections").defaultdict(int).__getitem__(3))
show("11 urllib quote", lambda: __import__("urllib.parse").parse.quote("a b/cé"))

# 12. enum / class __dict__ keys
show("12 class __dict__ keys", lambda: sorted(k for k in type("X", (), {"a": 1}).__dict__))
show("12 C.__dict__ has __name__/__qualname__", lambda: ("__name__" in C.__dict__, "__qualname__" in C.__dict__))
show("12 vars(C) has __name__", lambda: "__name__" in vars(C))
show("12 type(C.__dict__)", lambda: type(C.__dict__).__name__)


def t12():
    @enum._simple_enum(enum.IntEnum)
    class S:
        A = 1
        B = 2

    class S2(enum.IntEnum):
        A = 1
        B = 2
    S2.__name__ = "S"
    S2.__qualname__ = S.__qualname__
    enum._test_simple_enum(S2, S)
    return "same"


show("12 _test_simple_enum", t12)


# 13. attribute hooks
class D:
    def __delattr__(self, name):
        print("  D.__delattr__", name)

    def __setattr__(self, name, value):
        print("  D.__setattr__", name)

    def __getattribute__(self, name):
        if name == "magic":
            return 42
        return object.__getattribute__(self, name)


def del_stmt():
    d = D()
    del d.foo
    return "done"


def set_stmt():
    d = D()
    d.foo = 1
    return "foo" in d.__dict__


class MD(type):
    def __delattr__(cls, name):
        print("  MD.__delattr__", name)

    def __setattr__(cls, name, value):
        print("  MD.__setattr__", name)


class WithMeta(metaclass=MD):
    zz = 1


show("13 delattr()", lambda: delattr(D(), "foo"))
show("13 del stmt", del_stmt)
show("13 setattr()", lambda: setattr(D(), "foo", 1))
show("13 set stmt stored", set_stmt)
show("13 __getattribute__", lambda: D().magic)
show("13 object.__delattr__ raw", lambda: object.__delattr__(D(), "foo"))
show("13 metaclass delattr", lambda: delattr(WithMeta, "zz"))
show("13 metaclass setattr", lambda: setattr(WithMeta, "zz", 2))
show("13 D().__delattr__('x')", lambda: D().__delattr__("x"))
show("13 inherited", lambda: delattr(type("D2", (D,), {})(), "bar"))
show("13 slots + __delattr__", lambda: delattr(type("D3", (), {"__slots__": ("a",), "__delattr__": lambda s, n: print("  D3", n)})(), "a"))

# 14. pickle of builtin types
for proto in (0, 1, 2, 3, 5):
    show("14 pickle int type p%d" % proto, lambda: pickle.loads(pickle.dumps(int, proto)) is int)
show("14 pickle [dict, ValueError, type, object, bytearray] p0", lambda: pickle.loads(pickle.dumps([dict, ValueError, type, object, bytearray], 0)))
show("14 pickle len p0", lambda: pickle.loads(pickle.dumps(len, 0)) is len)
show("14 pickle NoneType p2", lambda: pickle.loads(pickle.dumps(type(None), 2)) is type(None))


class Exc2(Exception):
    def __init__(self, a, b):
        super().__init__(a, b)

    def __reduce__(self):
        return type(self), (1, 2)


show("14 pickle exc p0/p2", lambda: (pickle.loads(pickle.dumps(Exc2(1, 2), 0)).args, pickle.loads(pickle.dumps(Exc2(1, 2), 2)).args))
show("14 ValueError('x') p0", lambda: pickle.loads(pickle.dumps(ValueError("x"), 0)).args)
show("14 int.__reduce_ex__(2)", lambda: (5).__reduce_ex__(2)[0].__name__)
show("14 copyreg bytearray p0", lambda: pickle.loads(pickle.dumps(bytearray(b"ab"), 0)))
show("14 pickle dumps bytes p0 head", lambda: pickle.dumps(int, 0))
show("14 copy.copy(int)", lambda: __import__("copy").deepcopy([int, ValueError]))

# 15. repr(function)
import re
HEX = re.compile(r"0x[0-9a-fA-F]+")
show("15 repr f0", lambda: HEX.sub("0xN", repr(f0)))
show("15 repr lambda", lambda: HEX.sub("0xN", repr(lambda: 0)))
show("15 repr inner", lambda: HEX.sub("0xN", repr(outer())))
show("15 repr C.m", lambda: HEX.sub("0xN", repr(C.m)))
show("15 repr bound", lambda: HEX.sub("0xN", repr(C().m)))
show("15 repr gen/co/agen", lambda: HEX.sub("0xN", repr(gen()) + repr(agen())))
show("15 repr staticmethod/classmethod", lambda: HEX.sub("0xN", repr(staticmethod(f0)) + repr(classmethod(f0))))
show("15 repr partialmethod", lambda: HEX.sub("0xN", repr(__import__("functools").partialmethod(f0))))
show("15 str(f0) == repr(f0)", lambda: str(f0) == repr(f0))
show("15 id in repr", lambda: ("%x" % id(f0)) in repr(f0).lower())
show("15 repr len / str.upper / [].append", lambda: HEX.sub("0xN", repr(len) + repr(str.upper) + repr([].append)))
show("15 repr object()", lambda: HEX.sub("0xN", repr(object())))
show("15 repr C()", lambda: HEX.sub("0xN", repr(C())))


# 16. object dunders on instances
class E:
    __slots__ = ("a",)

    def __eq__(self, o):
        return NotImplemented


class P:
    pass


class PE:
    def __eq__(self, o):
        return True


for nm in ("__ne__", "__eq__", "__lt__", "__le__", "__gt__", "__ge__", "__hash__", "__repr__", "__str__", "__sizeof__",
           "__reduce_ex__", "__reduce__", "__init_subclass__", "__subclasshook__", "__getattribute__", "__setattr__",
           "__delattr__", "__dir__", "__format__", "__init__", "__new__", "__class__", "__doc__", "__getstate__"):
    show("16 hasattr P() " + nm, lambda: (hasattr(P(), nm), hasattr(E(), nm), hasattr(P, nm)))
show("16 E().__ne__(E())", lambda: E().__ne__(E()))
show("16 P().__ne__(P())", lambda: P().__ne__(P()))
show("16 p.__ne__(p)", lambda: (p := P(), p.__ne__(p), p.__eq__(p))[1:])
show("16 PE().__ne__(1)", lambda: PE().__ne__(1))
show("16 P().__lt__(P())", lambda: P().__lt__(P()))
show("16 type P().__ne__", lambda: type(P().__ne__).__name__)
show("16 (1).__ne__(2), 'a'.__ne__('a'), None.__ne__(None)", lambda: ((1).__ne__(2), "a".__ne__("a"), None.__ne__(None)))
show("16 object().__ne__", lambda: object().__ne__(object()))
show("16 P.__ne__ is object.__ne__", lambda: P.__ne__ is object.__ne__)

# 17. coroutine names
c1 = co()
show("17 coroutine names", lambda: (c1.__name__, c1.__qualname__))
c1.close()
c2 = C().am()
show("17 method coroutine names", lambda: (c2.__name__, c2.__qualname__))
c2.close()
show("17 generator names", lambda: (gen().__name__, gen().__qualname__))
show("17 asyncgen names", lambda: (agen().__name__, agen().__qualname__))


def set_name():
    g = gen()
    g.__name__ = "renamed"
    g.__qualname__ = "q.renamed"
    return g.__name__, g.__qualname__, repr(g).split(" at ")[0]


show("17 set generator __name__", set_name)
show("17 set __name__ to int", lambda: setattr(gen(), "__name__", 5))
show("17 cr_code.co_name", lambda: (c := co(), c.cr_code.co_name, c.close())[1])


# 18. warnings with stacklevel on a native frame
def w18(level):
    import contextvars
    with warnings.catch_warnings(record=True) as wl:
        warnings.simplefilter("always")
        contextvars.Context().run(lambda: warnings.warn("x", UserWarning, stacklevel=level))
    return [(w.category.__name__, str(w.message), w.filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1] != "") for w in wl]


for lv in (1, 2, 3, 50):
    show("18 warn stacklevel %d via Context.run" % lv, lambda: w18(lv))
show("18 warn via map", lambda: (warnings.simplefilter("ignore"), list(map(lambda x: warnings.warn("m", stacklevel=2), [1])), warnings.resetwarnings())[1])
show("18 warn via sorted key", lambda: (warnings.simplefilter("ignore"), sorted([2, 1], key=lambda x: warnings.warn("m", stacklevel=2) or x), warnings.resetwarnings())[1])


# 19. subclasses of staticmethod / classmethod / property
class S(staticmethod):
    pass


class CMx(classmethod):
    pass


class Px(property):
    pass


class SI(staticmethod):
    def __init__(self, fn, tag=None):
        super().__init__(fn)
        self.tag = tag


class Host:
    pass


for _nm, _mk in (("s", lambda: S(len)), ("c", lambda: CMx(lambda cls: cls.__name__)), ("p", lambda: Px(lambda self: 7))):
    try:
        setattr(Host, _nm, _mk())
    except BaseException as _e:
        print("19 Host." + _nm, "-> EXC", type(_e).__name__, _e)


def host_in_body():
    ns = {"S": S, "CMx": CMx, "Px": Px}
    exec("class H2:\n    s = S(len)\n    c = CMx(lambda cls: cls.__name__)\n    p = Px(lambda self: 7)\nr = (H2.s('ab'), H2().s('abc'), H2.c(), H2().p)", ns)
    return ns["r"]


show("19 descriptors in class body", host_in_body)


show("19 S(len)", lambda: S(len)("abc"))
show("19 type(S(len))", lambda: type(S(len)).__name__)
show("19 Host.s / Host().s", lambda: (Host.s("ab"), Host().s("abc")))
show("19 Host.c", lambda: (Host.c(), Host().c()))
show("19 Host().p", lambda: Host().p)
show("19 SI kw", lambda: SI(len, tag="t").tag)
show("19 SI pos", lambda: (SI(len, "t").tag, SI(len, "t")("ab")))
show("19 S(fn=len)", lambda: S(fn=len))
show("19 SN __new__ only", lambda: type("SN", (staticmethod,), {"__new__": lambda c, f, t: staticmethod.__new__(c, f)})(len, 1)("abc"))
show("19 S()", lambda: S())
show("19 S(len).__func__/__wrapped__", lambda: (S(len).__func__ is len, S(len).__wrapped__ is len))
show("19 isinstance", lambda: (isinstance(S(len), staticmethod), isinstance(Host.__dict__["c"], classmethod)))
show("19 staticmethod()", lambda: staticmethod())
show("19 S(len, 1)", lambda: S(len, 1))


# 20. class keyword arguments
class MetaA(type):
    pass


class MetaK(type):
    def __new__(m, name, bases, ns, **kw):
        return super().__new__(m, name, bases, ns)

    def __init__(cls, name, bases, ns, **kw):
        super().__init__(name, bases, ns)


class WithIS:
    def __init_subclass__(cls, flag=None, **kw):
        super().__init_subclass__(**kw)
        cls.flag = flag


show("20 MetaA('X',(),{},kw=1)", lambda: MetaA("X", (), {}, kw=1))
show("20 type('X',(),{},kw=1)", lambda: type("X", (), {}, kw=1))
show("20 class X(kw=1)", lambda: exec("class X(kw=1): pass"))
show("20 class X(metaclass=MetaA, kw=1)", lambda: exec("class X(metaclass=MetaA, kw=1): pass", {"MetaA": MetaA}))
show("20 class X(metaclass=MetaK, kw=1)", lambda: exec("class X(metaclass=MetaK, kw=1): pass", {"MetaK": MetaK}))
show("20 class X(WithIS, flag=3)", lambda: (exec("class X(WithIS, flag=3): pass", ns := {"WithIS": WithIS}), ns["X"].flag)[1])
show("20 class X(WithIS, flag=3, other=1)", lambda: exec("class X(WithIS, flag=3, other=1): pass", {"WithIS": WithIS}))
show("20 object.__init_subclass__(a=1)", lambda: object.__init_subclass__(a=1))
show("20 class X(int, kw=1)", lambda: exec("class X(int, kw=1): pass"))
show("20 class X(Exception, kw=1)", lambda: exec("class X(Exception, kw=1): pass"))
show("20 types.new_class kw", lambda: types.new_class("X", (), {"kw": 1}))


# 22. PEP 688 __buffer__
class Buf:
    def __init__(self):
        self.released = 0

    def __buffer__(self, flags):
        return memoryview(b"buf")

    def __release_buffer__(self, view):
        self.released += 1


class BufBad:
    def __buffer__(self, flags):
        return b"notmv"


show("22 bytes(Buf())", lambda: bytes(Buf()))
show("22 bytearray(Buf())", lambda: bytearray(Buf()))
show("22 memoryview(Buf())", lambda: bytes(memoryview(Buf())))
show("22 released after bytes()", lambda: (b := Buf(), bytes(b), b.released)[2])
show("22 b'' + Buf()", lambda: b"x" + Buf())
show("22 b''.join([Buf()])", lambda: b"".join([Buf()]))
show("22 bytes(BufBad())", lambda: bytes(BufBad()))
show("22 flags seen", lambda: (r := [], type("F", (), {"__buffer__": lambda s, fl: (r.append(fl), memoryview(b"a"))[1]}), bytes(_())) if False else None)
show("22 bytes.__buffer__", lambda: bytes(b"ab".__buffer__(0)))
show("22 collections.abc.Buffer", lambda: (isinstance(Buf(), __import__("collections.abc").abc.Buffer), isinstance(b"", __import__("collections.abc").abc.Buffer)))
show("22 inspect.BufferFlags", lambda: int(inspect.BufferFlags.SIMPLE))
show("22 struct/binascii with Buf", lambda: __import__("binascii").hexlify(Buf()))
show("22 open().write(Buf())", lambda: __import__("io").BytesIO().write(Buf()))

# 23. method-wrapper types
g23 = gen()
show("23 type(g.__next__)", lambda: type(g23.__next__).__name__)
show("23 type(g).__next__", lambda: type(type(g23).__next__).__name__)
show("23 type(g).__next__(g)", lambda: type(g23).__next__(g23))
show("23 type(g).send/close", lambda: (type(type(g23).send).__name__, type(type(g23).close).__name__))
show("23 g.__next__.__self__ is g", lambda: g23.__next__.__self__ is g23)
show("23 type(g.send)", lambda: type(g23.send).__name__)
show("23 len.__call__", lambda: (type(len.__call__).__name__, len.__call__.__self__ is len))
show("23 f0.__call__", lambda: (type(f0.__call__).__name__, f0.__call__.__self__ is f0))
show("23 C.__call__ / C().m.__call__", lambda: (type(C.__call__).__name__, type(C().m.__call__).__name__))
show("23 types.MethodWrapperType", lambda: (types.MethodWrapperType.__name__, isinstance(g23.__next__, types.MethodWrapperType)))
show("23 finished stored next", lambda: (it := iter(gen()), n := it.__next__, n(), [type(e).__name__ for e in [None]], )[2])
show("23 repr g.__next__", lambda: HEX.sub("0xN", repr(g23.__next__)))
show("23 [].__len__ / (1).__add__ types", lambda: (type([].__len__).__name__, type((1).__add__).__name__, type("".__str__).__name__))


# 24. type.__call__
class MetaC(type):
    def __call__(cls, *a, **kw):
        return type.__call__(cls, *a, **kw)


class KW(metaclass=MetaC):
    def __init__(self, a, b=0):
        self.a, self.b = a, b


show("24 type.__call__(cls, **kw)", lambda: (k := KW(a=1, b=2), k.a, k.b)[1:])
show("24 type.__call__(cls, 1, b=2)", lambda: (k := KW(1, b=2), k.a, k.b)[1:])
show("24 super().__call__(**kw)", lambda: (exec("class M(type):\n    def __call__(cls, *a, **kw):\n        return super().__call__(*a, **kw)\nclass K(metaclass=M):\n    def __init__(self, a=0): self.a = a\nr = K(a=5).a", ns := {}), ns["r"])[1])
show("24 MetaA(5)", lambda: MetaA(5))
show("24 MetaA(1,2,3)", lambda: MetaA(1, 2, 3))
show("24 MetaA()", lambda: MetaA())
show("24 type(1,2)", lambda: type(1, 2))
show("24 type.__call__(int, '5')", lambda: type.__call__(int, "5"))
show("24 type.__call__(dict, a=1)", lambda: type.__call__(dict, a=1))
show("24 type.__call__(KW)", lambda: type.__call__(KW))
show("24 MetaA('X', (), {}, 1)", lambda: MetaA("X", (), {}, 1))
show("24 bad meta init", lambda: type("MI", (type,), {"__init__": lambda cls: None})("X", (), {}))

# extras seen in the reports
from unittest import mock
m = mock.Mock()
m.__repr__ = mock.Mock(return_value="<R>")
show("X repr(Mock) after __repr__ assigned", lambda: repr(m))
show("X pprint nested mappingproxy", lambda: pprint.pformat([types.MappingProxyType({"a": {"b": [1, 2]}})], width=10))
show("X sys.version_info", lambda: sys.version_info[:2])
sys.stdout.flush()
