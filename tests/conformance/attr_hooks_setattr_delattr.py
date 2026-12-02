# User __setattr__ / __delattr__ hooks on instances and (metaclass) on classes (C1 ticket 13).
import dataclasses
import enum
import threading


def show(label, fn):
    try:
        print(label, "->", repr(fn()))
    except Exception as e:
        print(label, "raises", type(e).__name__ + ":", e)


log = []


class D:
    def __setattr__(self, name, value):
        log.append(("set", name, value))

    def __delattr__(self, name):
        log.append(("del", name))


class DSub(D):
    pass


d = D()
print("setattr", setattr(d, "foo", 1))
d.foo = 2
print("delattr", delattr(d, "foo"))
del d.foo
print("method", D().__delattr__("x"))
print("method set", D().__setattr__("y", 3))
delattr(DSub(), "bar")
DSub().baz = 4
print(log)
print("foo" in d.__dict__, d.__dict__)
show("object.__delattr__", lambda: object.__delattr__(D(), "foo"))
show("object.__setattr__", lambda: (object.__setattr__(d, "raw", 5), d.raw, d.__dict__)[1:])
show("type(d).__setattr__ is", lambda: type(d).__setattr__ is D.__dict__["__setattr__"])
log.clear()


# the hook runs for the stores __init__ makes, and for augmented assignment
class Init:
    def __init__(self):
        self.a = 1
        self.a += 10

    def __setattr__(self, name, value):
        log.append((name, value))
        object.__setattr__(self, name, value * 2)


i = Init()
print("init", log, i.a)
log.clear()


# three ways to store from inside the hook
class ViaDict:
    def __setattr__(self, name, value):
        self.__dict__[name] = ("dict", value)


class ViaObject:
    def __setattr__(self, name, value):
        object.__setattr__(self, name, ("object", value))


class ViaSuper:
    def __setattr__(self, name, value):
        super().__setattr__(name, ("super", value))

    def __delattr__(self, name):
        log.append(("superdel", name))
        super().__delattr__(name)


for cls in (ViaDict, ViaObject, ViaSuper):
    o = cls()
    o.x = 1
    print(cls.__name__, o.x, vars(o))
v = ViaSuper()
v.y = 2
del v.y
print("after superdel", vars(v), log)
show("superdel missing", lambda: delattr(ViaSuper(), "nope"))
log.clear()


# a hook on a base, overridden in a subclass
class Base:
    def __setattr__(self, name, value):
        object.__setattr__(self, name, "base:" + str(value))


class Over(Base):
    def __setattr__(self, name, value):
        super().__setattr__(name, "over:" + str(value))


class Inherit(Base):
    pass


b, ov, inh = Base(), Over(), Inherit()
b.v = 1
ov.v = 2
inh.v = 3
print("override", b.v, ov.v, inh.v)


# a hook assigned to the class after instances exist, then deleted
class Late:
    pass


class LateSub(Late):
    pass


late, latesub = Late(), LateSub()
late.a = 1


def late_set(self, name, value):
    log.append(("late", name, value))


def late_del(self, name):
    log.append(("latedel", name))


Late.__setattr__ = late_set
Late.__delattr__ = late_del
late.a = 2
latesub.b = 3
del late.a
print("late", log, vars(late), vars(latesub))
del Late.__setattr__
del Late.__delattr__
late.a = 4
latesub.b = 5
del latesub.b
print("late removed", vars(late), vars(latesub))
log.clear()
LateSub.__setattr__ = late_set
latesub.c = 6
late.c = 7
print("sub only", log, vars(late), vars(latesub))
LateSub.__setattr__ = object.__setattr__
latesub.d = 8
print("object slot assigned", vars(latesub))
log.clear()


# a property together with __setattr__: the hook wins
class Prop:
    @property
    def p(self):
        return "getter"

    @p.setter
    def p(self, value):
        log.append(("setter", value))

    def __setattr__(self, name, value):
        log.append(("hook", name, value))


pr = Prop()
pr.p = 1
print("property", log, pr.p)
log.clear()


# __slots__ classes
class Slotted:
    __slots__ = ("a",)

    def __setattr__(self, name, value):
        log.append(("slotset", name))
        object.__setattr__(self, name, value)

    def __delattr__(self, name):
        log.append(("slotdel", name))
        object.__delattr__(self, name)


s = Slotted()
s.a = 1
del s.a
show("slot missing", lambda: setattr(s, "zz", 1))
print("slots", log)
log.clear()


# a metaclass hook sees class attribute stores and deletes
class Meta(type):
    def __setattr__(cls, name, value):
        log.append(("metaset", cls.__name__, name, value))
        super().__setattr__(name, value)

    def __delattr__(cls, name):
        log.append(("metadel", cls.__name__, name))
        type.__delattr__(cls, name)


class WithMeta(metaclass=Meta):
    body = 1


setattr(WithMeta, "zz", 2)
WithMeta.yy = 3
print(WithMeta.zz, WithMeta.yy)
delattr(WithMeta, "zz")
del WithMeta.yy
print(hasattr(WithMeta, "zz"), hasattr(WithMeta, "yy"))
try:
    delattr(WithMeta, "nope")
except AttributeError:
    print("type.__delattr__ missing raises AttributeError")
inst = WithMeta()
inst.q = 1
print("meta", log, vars(inst))
log.clear()


# a hook that stores through self.x = v recurses
class Recursive:
    def __setattr__(self, name, value):
        self.__setattr__ = None


try:
    Recursive().x = 1
except RecursionError as e:
    print("RecursionError", type(e).__name__)


# a hook that raises; the return value of a hook is ignored
class Raises:
    def __setattr__(self, name, value):
        raise KeyError(name)

    def __delattr__(self, name):
        return 42


show("non-str name", lambda: setattr(D(), 1, 2))
show("non-str name del", lambda: delattr(D(), 1))


class NoneHook:
    __setattr__ = None


show("None hook", lambda: setattr(NoneHook(), "a", 1))
show("raising hook", lambda: setattr(Raises(), "k", 1))
show("delattr result", lambda: delattr(Raises(), "k"))


# an exception class with a hook
class Err(Exception):
    def __setattr__(self, name, value):
        log.append(("err", name))
        super().__setattr__(name, value)


e = Err("m")
e.note = 1
print("exception", log, e.note, e.args)
log.clear()


# a callable instance stored as a class's __repr__ (what mock's m.__repr__ = Mock(...) does)
class CallRepr:
    def __init__(self, result):
        self.result = result

    def __call__(self, *args):
        return self.result


class HasRepr:
    pass


HasRepr.__repr__ = CallRepr("<custom>")
print("callable repr", repr(HasRepr()))
HasRepr.__repr__ = CallRepr(5)
show("callable repr non-str", lambda: repr(HasRepr()))


class NoneRepr:
    __repr__ = None


show("None repr", lambda: repr(NoneRepr()))


# dataclass(frozen=True)
@dataclasses.dataclass(frozen=True)
class Frozen:
    x: int
    y: int = 2


f = Frozen(1)
print(f)
show("frozen set", lambda: setattr(f, "x", 5))
show("frozen new", lambda: setattr(f, "z", 5))
show("frozen del", lambda: delattr(f, "x"))
show("frozen replace", lambda: dataclasses.replace(f, x=9))
print(isinstance(dataclasses.FrozenInstanceError(), AttributeError))


# enum members
class Color(enum.Enum):
    A = 1
    B = 2


show("enum reassign", lambda: setattr(Color, "A", 3))
show("enum delete", lambda: delattr(Color, "A"))
Color.other = 5
print("enum other", Color.other, Color.A)


# threading.local subclass with __setattr__
class Local(threading.local):
    def __setattr__(self, name, value):
        log.append(("local", name, value))
        super().__setattr__(name, value * 10)


loc = Local()
loc.v = 1
out = []
t = threading.Thread(target=lambda: (setattr(loc, "v", 2), out.append(loc.v)))
t.start()
t.join()
print("local", loc.v, out, log)
log.clear()
