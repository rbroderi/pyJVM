# User __getattribute__ hooks on instances and (metaclass) on classes (C1 ticket 16).
import dataclasses
import functools
import operator


def show(label, fn):
    try:
        print(label, "->", repr(fn()))
    except Exception as e:
        print(label, "raises", type(e).__name__ + ":", e)


log = []


class D:
    def __getattribute__(self, name):
        log.append(name)
        if name == "magic":
            return 42
        return object.__getattribute__(self, name)

    def m(self, x=1):
        return ("m", x)


d = D()
print("magic", d.magic, getattr(d, "magic"), operator.attrgetter("magic")(d))
d.v = 5
print("field", d.v, log)
log.clear()

# method calls go through the hook (positional, keyword and no arguments)
print("method", d.m(), d.m(2), d.m(x=3), log)
log.clear()


class Redirect:
    def __getattribute__(self, name):
        if name == "m":
            return lambda *a, **k: ("redirected", a, k)
        return object.__getattribute__(self, name)

    def m(self):
        return "original"


r = Redirect()
print("redirect", r.m(), r.m(1), r.m(1, k=2), getattr(r, "m")())

# hasattr and getattr with a default
show("hasattr magic", lambda: hasattr(d, "magic"))
show("hasattr missing", lambda: hasattr(d, "nope"))
show("getattr default", lambda: getattr(d, "nope", "dflt"))
print("hasattr log", log)
log.clear()


# __getattr__ runs after an AttributeError from the hook, and only then
class WithGetattr:
    def __getattribute__(self, name):
        log.append(("ga", name))
        if name == "boom":
            raise AttributeError("explicit " + name)
        return object.__getattribute__(self, name)

    def __getattr__(self, name):
        log.append(("getattr", name))
        if name == "absent":
            raise AttributeError("still absent")
        return "fallback:" + name


w = WithGetattr()
w.present = 1
print("present", w.present, log)
log.clear()
print("missing", w.missing, log)
log.clear()
print("boom", w.boom, log)
log.clear()
show("absent", lambda: w.absent)
show("hasattr absent", lambda: hasattr(w, "absent"))
print("absent log", log)
log.clear()


# object.__getattribute__ does not call __getattr__
class OnlyGetattr:
    def __getattr__(self, name):
        log.append(("only", name))
        return "only:" + name


o = OnlyGetattr()
show("plain fallback", lambda: o.zz)
show("object.__getattribute__ missing", lambda: object.__getattribute__(o, "zz"))
o.real = 3
show("object.__getattribute__ present", lambda: object.__getattribute__(o, "real"))
print("only log", log)
log.clear()


class SafeGetattr:
    def __getattr__(self, name):
        try:
            return object.__getattribute__(self, "_" + name)
        except AttributeError:
            return "safe:" + name


s = SafeGetattr()
s._known = "k"
print("safe", s.known, s.unknown)


# super().__getattribute__ and cooperating hooks
class Base:
    def __getattribute__(self, name):
        log.append(("base", name))
        return super().__getattribute__(name)


class Child(Base):
    def __getattribute__(self, name):
        log.append(("child", name))
        if name == "special":
            return "child-special"
        return super().__getattribute__(name)


class Inherits(Base):
    pass


c = Child()
c.x = 1
print("child", c.x, c.special, log)
log.clear()
i = Inherits()
i.y = 2
print("inherits", i.y, log)
log.clear()
show("child missing", lambda: c.nope)
log.clear()


# a hook that raises something else: no __getattr__, getattr's default is not used
class Raises:
    def __getattribute__(self, name):
        raise KeyError(name)

    def __getattr__(self, name):
        return "never"


show("raises", lambda: Raises().a)
show("raises hasattr", lambda: hasattr(Raises(), "a"))
show("raises getattr default", lambda: getattr(Raises(), "a", None))
show("raises method", lambda: Raises().m())


class NoneHook:
    __getattribute__ = None


show("None hook", lambda: NoneHook().a)
show("non-str name", lambda: getattr(d, 1))
log.clear()


# implicit special-method lookups bypass the hook
class Special:
    def __getattribute__(self, name):
        log.append(name)
        return object.__getattribute__(self, name)

    def __len__(self):
        return 3

    def __add__(self, other):
        return "added"

    def __repr__(self):
        return "<Special>"

    def __str__(self):
        return "special-str"

    def __iter__(self):
        return iter([1, 2])

    def __contains__(self, item):
        return item == 1

    def __call__(self, *a):
        return "called"

    def __bool__(self):
        return True

    def __eq__(self, other):
        return other == "eq"

    def __hash__(self):
        return 7

    def __getitem__(self, key):
        return ("item", key)

    def __enter__(self):
        return "entered"

    def __exit__(self, *a):
        return False


sp = Special()
print("implicit", len(sp), sp + 1, repr(sp), str(sp), list(sp), 1 in sp, sp(), bool(sp), sp == "eq", hash(sp), sp[0])
with sp as entered:
    print("with", entered)
print("implicit log", log)
log.clear()
print("explicit", sp.__len__(), sp.__repr__(), log)
log.clear()
print("type", type(sp).__name__, sp.__class__.__name__, log)
log.clear()


# async with: __aenter__ and __aexit__ are implicit lookups too (normal exit and an exception)
class AsyncCM:
    def __getattribute__(self, name):
        log.append(name)
        return object.__getattribute__(self, name)

    async def __aenter__(self):
        return "aentered"

    async def __aexit__(self, *exc):
        return exc[0] is KeyError


async def use_async_cm(fail):
    async with AsyncCM() as value:
        if fail:
            raise KeyError("k")
        return value
    return "suppressed"


def drive(coro):
    try:
        coro.send(None)
    except StopIteration as stop:
        return stop.value


print("async with", drive(use_async_cm(False)), drive(use_async_cm(True)), log)
log.clear()


# a hook added to the class after instances exist, then deleted
class Late:
    a = "class-a"


class LateSub(Late):
    pass


late, latesub = Late(), LateSub()
late.b = "inst-b"
print("before", late.a, late.b, latesub.a)


def late_hook(self, name):
    log.append(("late", name))
    return "hooked:" + name


Late.__getattribute__ = late_hook
print("added", late.a, late.b, latesub.a, latesub.zz, log)
log.clear()
del Late.__getattribute__
print("removed", late.a, late.b, latesub.a, log)
LateSub.__getattribute__ = late_hook
print("sub only", late.a, latesub.a, log)
LateSub.__getattribute__ = object.__getattribute__
print("object slot assigned", latesub.a)
log.clear()


# a hook on a metaclass sees class attribute reads, not instance reads
class Meta(type):
    def __getattribute__(cls, name):
        log.append(("meta", name))
        if name == "virtual":
            return "meta-virtual"
        return super().__getattribute__(name)


class WithMeta(metaclass=Meta):
    body = 1

    def method(self):
        return "method"


print("meta", WithMeta.body, WithMeta.virtual, WithMeta.__name__, log)
log.clear()
wm = WithMeta()
print("meta instance", wm.body, wm.method(), log)
log.clear()
show("meta missing", lambda: WithMeta.nope)
show("meta hasattr", lambda: hasattr(WithMeta, "nope"))
print("meta missing log", log)
log.clear()


class TypeMeta(type):
    def __getattribute__(cls, name):
        if name == "tv":
            return "tv"
        return type.__getattribute__(cls, name)


class WithTypeMeta(metaclass=TypeMeta):
    x = 2


print("type.__getattribute__", WithTypeMeta.tv, WithTypeMeta.x, type.__getattribute__(WithTypeMeta, "x"))


# properties, __dict__ and vars() through a hook
class Props:
    @property
    def p(self):
        return "prop"

    def __getattribute__(self, name):
        if name == "p":
            return "hook-p"
        if name == "__dict__":
            return {"fake": 1}
        return object.__getattribute__(self, name)


pp = Props()
print("props", pp.p, object.__getattribute__(pp, "p"), pp.__dict__, vars(pp))


# a recursion through self.attr in the hook
class Recursive:
    def __getattribute__(self, name):
        return self.other


try:
    Recursive().x
except RecursionError as e:
    print("RecursionError", type(e).__name__)


# subclasses of builtins and exceptions
class IntHook(int):
    def __getattribute__(self, name):
        if name == "real":
            return "hooked-real"
        return super().__getattribute__(name)


ih = IntHook(5)
print("int", ih.real, ih.imag, ih + 1, ih.bit_length())


class ErrHook(Exception):
    def __getattribute__(self, name):
        if name == "note":
            return "err-note"
        return super().__getattribute__(name)


eh = ErrHook("msg")
print("exception", eh.note, eh.args, str(eh))


# a proxy that forwards every read, and functools.cached_property behind a hook
class Target:
    value = 10

    def double(self):
        return self.value * 2


class Proxy:
    def __init__(self, target):
        object.__setattr__(self, "_target", target)

    def __getattribute__(self, name):
        target = object.__getattribute__(self, "_target")
        return getattr(target, name)


px = Proxy(Target())
print("proxy", px.value, px.double(), isinstance(px, Proxy))
show("proxy missing", lambda: px.nope)


class Cached:
    def __getattribute__(self, name):
        log.append(name)
        return object.__getattribute__(self, name)

    @functools.cached_property
    def heavy(self):
        return "computed"


cc = Cached()
print("cached", cc.heavy, cc.heavy, log)
log.clear()


# a subclass of AttributeError from the hook; the hook read off the class and bound
class SubError(AttributeError):
    pass


class RaiseSub:
    def __getattribute__(self, name):
        raise SubError("sub " + name)

    def __getattr__(self, name):
        return "fallback " + name


show("subclass AttributeError", lambda: RaiseSub().x)
show("hasattr sub", lambda: hasattr(RaiseSub(), "x"))
show("object.__getattribute__ int name", lambda: object.__getattribute__(Cached(), 1))
show("class reads hook", lambda: Cached.__getattribute__ is Cached.__dict__["__getattribute__"])
show("bound hook", lambda: Cached().__getattribute__("__class__").__name__)
log.clear()


# implicit __get__ and __next__ bypass the hook of the descriptor and of the iterator
class Desc:
    def __getattribute__(self, name):
        log.append(("desc", name))
        return object.__getattribute__(self, name)

    def __get__(self, inst, owner):
        return "desc-get"


class HasDesc:
    d = Desc()


print("descriptor", HasDesc().d, HasDesc.d, log)
log.clear()


class It:
    def __init__(self):
        self.n = 0

    def __getattribute__(self, name):
        log.append(("it", name))
        return object.__getattribute__(self, name)

    def __iter__(self):
        return self

    def __next__(self):
        n = object.__getattribute__(self, "n")
        if n >= 2:
            raise StopIteration
        object.__setattr__(self, "n", n + 1)
        return n


print("iter", list(It()), log)
log.clear()


# a dataclass with a hook: the generated __repr__ and __eq__ read through it
@dataclasses.dataclass
class DC:
    a: int

    def __getattribute__(self, name):
        log.append(name)
        return object.__getattribute__(self, name)


dc = DC(1)
print("dataclass", dc, dc == DC(1), log)
log.clear()
print("isinstance", isinstance(dc, DC), log)
log.clear()


# T.__getattribute__ of a builtin T is object's generic slot (unittest.mock's _Call: a tuple subclass with both hooks)
class CallLike(tuple):
    def __getattr__(self, name):
        if self._name is None:
            return "unnamed:" + name
        return self._name + "." + name

    def __getattribute__(self, name):
        if name in ("index", "count"):
            raise AttributeError(name)
        return tuple.__getattribute__(self, name)


cl = CallLike((1, 2))
cl._name = None
print("call-like", cl.foo, cl.count, len(cl))
cl._name = "n"
print("call-like named", cl.foo, cl.index, cl[0])
show("tuple ga missing", lambda: tuple.__getattribute__(cl, "nope"))


class IntSub(int):
    pass


isub = IntSub(3)
isub.y = 1
err = ValueError("m")
show("int ga", lambda: (int.__getattribute__(isub, "y"), int.__getattribute__(isub, "real")))
show("str ga", lambda: str.__getattribute__("ab", "upper")())
show("list ga missing", lambda: list.__getattribute__([1], "nope"))
show("exception ga", lambda: BaseException.__getattribute__(err, "args"))
show("wrong self", lambda: tuple.__getattribute__(1, "x"))
show("type ga", lambda: type.__getattribute__(CallLike, "__name__"))
