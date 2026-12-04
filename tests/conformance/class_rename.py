# SPDX-License-Identifier: GPL-3.0-or-later
import builtins
import functools
import io
import pickle
import re
import sys
import traceback

# C1 ticket 19: a class's __name__ and __qualname__ are writable. The names are display only: renaming an exception
# class never changes which `except` clause catches it (the runtime keys its exception tables by the name the class
# was created with). repr(cls) and the default instance repr use __module__ and __qualname__. Deleting either name
# raises (3.13/3.14 say "immutable type" even for an ordinary class; 3.15 does not); a builtin or immutable type
# refuses the assignment. Addresses are replaced by a regular expression.


def attempt(label, fn):
    try:
        r = fn()
        print(label, "ok", r)
    except Exception as e:
        print(label, type(e).__name__, e)


def addr(s):
    return re.sub(r"0x[0-9a-fA-F]+", "0xN", s)


class N:
    pass


N.__name__ = "M"
print(N.__name__, repr(N), N.__qualname__, "__name__" in N.__dict__, "__qualname__" in N.__dict__)
print(addr(repr(N())))
N.__qualname__ = "q.M"
print(N.__name__, repr(N), N.__qualname__, "__name__" in N.__dict__, "__qualname__" in N.__dict__)
print(addr(repr(N())), str(N), type(N()).__name__, N().__class__.__qualname__)
attempt("name int", lambda: setattr(N, "__name__", 5))
attempt("qualname int", lambda: setattr(N, "__qualname__", 5))
attempt("name None", lambda: setattr(N, "__name__", None))
attempt("name nul", lambda: setattr(N, "__name__", "a\0b"))
attempt("qualname nul", lambda: setattr(N, "__qualname__", "a\0b"))
print(repr(N.__name__), repr(N.__qualname__))


class S(str):
    pass


# a str subclass is accepted (CPython keeps the subclass object itself; pyJVM keeps its str value: a known gap)
N.__name__ = S("Sn")
N.__qualname__ = S("Sq")
print(N.__name__, isinstance(N.__name__, str), N.__qualname__, isinstance(N.__qualname__, str), repr(N))
N.__name__ = "M"
N.__qualname__ = "q.M"
N.__module__ = "mm"
print(repr(N), addr(repr(N())))
N.__module__ = "__main__"
attempt("del name", lambda: delattr(N, "__name__"))
attempt("del qualname", lambda: delattr(N, "__qualname__"))
print(N.__name__, N.__qualname__)
attempt("type.__setattr__", lambda: type.__setattr__(N, "__name__", "T"))
print(N.__name__)
N.__name__ = "M"

# error texts name the current __name__
attempt("call args", lambda: N(1))
attempt("missing attr", lambda: N().nope)
attempt("missing class attr", lambda: N.nope)
attempt("int builtin", lambda: setattr(int, "__name__", "x"))
attempt("int builtin qualname", lambda: setattr(int, "__qualname__", "x"))
attempt("int del name", lambda: delattr(int, "__name__"))
attempt("ValueError builtin", lambda: setattr(ValueError, "__name__", "x"))
print(int.__name__, ValueError.__name__)


# a name in the class body is stored in __dict__ but the type's own name wins
class B:
    __name__ = "body"


print(B.__name__, B.__dict__["__name__"], repr(B))
B.__name__ = "B2"
print(B.__name__, B.__dict__["__name__"], repr(B), B().__name__)


# a metaclass __setattr__ sees the assignment first
class Meta(type):
    def __setattr__(cls, name, value):
        print("meta set", name, value)
        super().__setattr__(name, value)


class WM(metaclass=Meta):
    pass


WM.__name__ = "WM2"
WM.__qualname__ = "WM2q"
print(WM.__name__, WM.__qualname__, repr(WM))


# nested and function-local classes
class Outer:
    class Inner:
        pass


def make():
    class Local:
        pass

    return Local


L = make()
print(repr(Outer.Inner), addr(repr(Outer.Inner())), Outer.Inner.__name__, Outer.Inner.__qualname__)
print(repr(L), addr(repr(L())), L.__name__, L.__qualname__)
Outer.Inner.__name__ = "Renamed"
print(repr(Outer.Inner), Outer.Inner.__qualname__)
L.__qualname__ = "other.Local2"
print(repr(L), addr(repr(L())), L.__name__)


# exceptions: a rename never changes what an except clause catches
class E(ValueError):
    pass


E.__name__ = "KeyError"
E.__qualname__ = "KeyError"
for exc_cls, label in ((E, "own class"), (ValueError, "ValueError"), (KeyError, "KeyError"), (LookupError, "LookupError")):
    try:
        try:
            raise E("boom")
        except exc_cls:
            print("caught by", label)
    except Exception as e:
        print("not caught by", label, "->", type(e).__name__)
try:
    raise E("boom")
except E as e:
    print(type(e).__name__, type(e).__qualname__, str(type(e)), repr(e), str(e), isinstance(e, ValueError))
    print("".join(traceback.format_exception_only(type(e), e)).strip())
    print(e.__class__.__name__, type(e) is E)


# a class created with a builtin exception's name and renamed away keeps its own identity
class TimeoutError(OSError):
    pass


MyTimeout = TimeoutError
del TimeoutError
MyTimeout.__name__ = "MyTimeout"
MyTimeout.__qualname__ = "MyTimeout"
for exc_cls, label in ((MyTimeout, "own class"), (OSError, "OSError"), (builtins.TimeoutError, "builtin TimeoutError")):
    try:
        try:
            raise MyTimeout("t")
        except exc_cls:
            print("caught by", label)
    except Exception as e:
        print("not caught by", label, "->", type(e).__name__)
try:
    raise builtins.TimeoutError("real")
except MyTimeout:
    print("builtin TimeoutError caught by MyTimeout")
except OSError as e:
    print("builtin TimeoutError caught by OSError", type(e).__name__)


# raise, then rename, then except
class R(LookupError):
    pass


try:
    try:
        raise R("r")
    finally:
        R.__name__ = "IndexError"
except IndexError:
    print("R caught by IndexError")
except LookupError as e:
    print("R caught by LookupError", type(e).__name__, repr(e))


# renamed to the name of another user class
class X1(Exception):
    pass


class X2(Exception):
    pass


X1.__name__ = "X2"
try:
    raise X1()
except X2:
    print("X1 caught by X2")
except X1 as e:
    print("X1 caught by X1", type(e).__name__)
try:
    raise X2()
except X1:
    print("X2 caught by X1")
except X2:
    print("X2 caught by X2")

# the traceback module's text of an uncaught renamed exception
buf = io.StringIO()
try:
    raise E("uncaught")
except E as e:
    traceback.print_exception(type(e), e, None, file=buf)
print(buf.getvalue().strip().splitlines()[-1])


class H(ValueError):
    pass


def hook_text(exc):
    # the interpreter's own excepthook (what an uncaught exception prints): header from __module__ and __qualname__
    err = io.StringIO()
    old = sys.stderr
    sys.stderr = err
    try:
        sys.__excepthook__(type(exc), exc, None)
    finally:
        sys.stderr = old
    return err.getvalue().strip().splitlines()[-1]


H.__name__ = "KeyError"
print(hook_text(H("hook a")))
H.__qualname__ = "q.Renamed"
print(hook_text(H("hook b")))
H.__module__ = "mm"
print(hook_text(H("hook c")))


class Outer2:
    class Inner(Exception):
        pass


print(hook_text(Outer2.Inner("hook d")))


class Q(Exception):
    pass


Q.__qualname__ = "space.Q"
print("".join(traceback.format_exception_only(Q, Q("m"))).strip())
Q.__module__ = "mod"
print("".join(traceback.format_exception_only(Q, Q("m"))).strip())


# functools.wraps / update_wrapper on a class
def target():
    "target doc"


class Wrapped:
    pass


# updated=(): with the default ('__dict__',) CPython fails on updating the class's mappingproxy __dict__ after assigning
# the names; pyJVM's class __dict__ is a dict snapshot (plan section 7), so that form is not part of this case
attempt("wraps", lambda: functools.wraps(target, updated=())(Wrapped) is Wrapped)
print(Wrapped.__name__, Wrapped.__qualname__, Wrapped.__doc__, Wrapped.__wrapped__ is target, repr(Wrapped))


class W2:
    pass


attempt("update_wrapper no updates", lambda: functools.update_wrapper(W2, make, updated=()) is W2)
print(W2.__name__, W2.__qualname__, W2.__wrapped__ is make, repr(W2), addr(repr(W2())))


# pickling a renamed class by reference fails as in CPython
class P:
    pass


P.__qualname__ = "NoSuchName"


def pickle_missing(proto):
    # 3.13's C _pickle says "attribute lookup NoSuchName on __main__ failed"; pyJVM runs pickle.py, whose 3.13 text is
    # "it's not found as __main__.NoSuchName" for any global it cannot find (not a rename issue: a known pickle gap).
    # From 3.14 on the two implementations agree, so the full text is compared there.
    try:
        pickle.dumps(P, proto)
        return "no error"
    except pickle.PicklingError as e:
        return str(e) if sys.version_info >= (3, 14) else "PicklingError " + str("NoSuchName" in str(e))


for proto in (0, 2, 4, 5):
    print("pickle qualname proto %d" % proto, pickle_missing(proto))


class P2:
    pass


P2.__name__ = "AlsoMissing"
for proto in (0, 2, 4, 5):
    attempt("pickle name proto %d" % proto, lambda proto=proto: pickle.loads(pickle.dumps(P2, proto)) is P2)
P2.__qualname__ = "P"
P.__qualname__ = "P"
for proto in (0, 4):
    attempt("pickle as P proto %d" % proto, lambda proto=proto: pickle.loads(pickle.dumps(P2, proto)) is P)
