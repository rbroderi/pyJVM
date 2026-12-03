# SPDX-License-Identifier: GPL-3.0-or-later
# _sqlite3 module foundation (N6 ticket 2): the names ticket 2 provides, constants, exceptions, threadsafety, the module
# functions' argument errors, adapters / converters, adapt, complete_statement, PrepareProtocol. Imports _sqlite3 only
# (sqlite3 itself needs connect, which a later ticket adds). sqlite_version and SQLITE_KEYWORDS print exactly: both sides
# run the vendored SQLite 3.53.1 (CPython's reference build ships the same version).
import _sqlite3
import copy
import sys

LANE = sys.version_info[:2]

# The names this ticket provides (the module's other names, connect and the four types, come later).
OWN = ["Warning", "Error", "InterfaceError", "DatabaseError", "InternalError", "OperationalError", "ProgrammingError",
       "IntegrityError", "DataError", "NotSupportedError", "PrepareProtocol", "adapt", "adapters", "complete_statement",
       "converters", "enable_callback_tracebacks", "register_adapter", "register_converter", "sqlite_version",
       "threadsafety"]
if LANE == (3, 13):
    OWN.append("_deprecated_version")
if LANE >= (3, 15):
    OWN.append("SQLITE_KEYWORDS")
LATER = {"connect", "Connection", "Cursor", "Row", "Blob"}


def t(label, f, *a, **k):
    try:
        r = f(*a, **k)
        out = "-> " + repr(r)
    except BaseException as e:
        out = "!! %s.%s: %s" % (type(e).__module__, type(e).__name__, e)
    print("%-40s %s" % (label, out))


def tt(label, f, *a):
    """Only the exception type: the text comes from the generic dict (unhashable key), not from _sqlite3."""
    try:
        out = "-> " + repr(f(*a))
    except BaseException as e:
        out = "!! " + type(e).__name__
    print("%-40s %s" % (label, out))


names = [n for n in dir(_sqlite3) if not n.startswith("__")]
ints = sorted(n for n in names if type(getattr(_sqlite3, n)) is int)
others = sorted(n for n in names if n not in ints)
print("missing own names", sorted(set(OWN) - set(names)))
print("unexpected names", [n for n in others if n not in OWN and n not in LATER])
print("own non-int names by kind")
for n in others:
    if n in OWN:
        print("  ", n, type(getattr(_sqlite3, n)).__name__)
print("int constants", len(ints))
for n in ints:
    print("  ", n, getattr(_sqlite3, n))
print("__name__", _sqlite3.__name__)
print("threadsafety", _sqlite3.threadsafety)
print("sqlite_version", type(_sqlite3.sqlite_version).__name__, repr(_sqlite3.sqlite_version))
if LANE == (3, 13):
    print("_deprecated_version", _sqlite3._deprecated_version)
if LANE >= (3, 15):
    kw = _sqlite3.SQLITE_KEYWORDS
    print("SQLITE_KEYWORDS", type(kw).__name__, len(kw))
    print(repr(kw))

print("== exceptions")
for e in ("Warning", "Error", "InterfaceError", "DatabaseError", "InternalError", "OperationalError", "ProgrammingError",
          "IntegrityError", "DataError", "NotSupportedError"):
    c = getattr(_sqlite3, e)
    print(e, c.__module__, c.__qualname__, repr(c), [b.__name__ for b in c.__mro__])
t("exc args", lambda: _sqlite3.OperationalError("x", 2).args)
# (pickle imports sqlite3 to find the class, which needs connect: a later ticket's case covers pickling)
t("exc copy", lambda: copy.copy(_sqlite3.IntegrityError("y")).args)
t("exc except Error", lambda: issubclass(_sqlite3.DataError, _sqlite3.Error))
t("exc class attr set", lambda: setattr(_sqlite3.Error, "zzz", 1))
t("exc class attr get", lambda: _sqlite3.Error.zzz)


def catch_error():
    try:
        raise _sqlite3.NotSupportedError("n")
    except _sqlite3.DatabaseError as e:
        return type(e).__name__, str(e)


t("exc raise/catch", catch_error)

print("== functions")
for f in ("adapt", "complete_statement", "enable_callback_tracebacks", "register_adapter", "register_converter"):
    fn = getattr(_sqlite3, f)
    print(f, type(fn).__name__, fn.__name__, fn.__module__)

t("complete_statement()", lambda: _sqlite3.complete_statement())
t("complete_statement(1)", lambda: _sqlite3.complete_statement(1))
t("complete_statement(statement=1)", lambda: _sqlite3.complete_statement(statement=1))
t("complete_statement(a, b)", lambda: _sqlite3.complete_statement("a", "b"))
t("complete_statement(nope=1)", lambda: _sqlite3.complete_statement(nope=1))
t("complete_statement(s, nope=1)", lambda: _sqlite3.complete_statement("s", nope=1))
t("complete_statement(s, statement=)", lambda: _sqlite3.complete_statement("s", statement="t"))
t("complete_statement(None)", lambda: _sqlite3.complete_statement(None))
t("complete_statement(**{})", lambda: _sqlite3.complete_statement("select 1;", **{}))
t("adapt()", lambda: _sqlite3.adapt())
t("adapt(obj=5)", lambda: _sqlite3.adapt(obj=5))
t("adapt(1, 2, 3, 4)", lambda: _sqlite3.adapt(1, 2, 3, 4))
t("enable_callback_tracebacks()", lambda: _sqlite3.enable_callback_tracebacks())
t("enable_callback_tracebacks(enable=True)", lambda: _sqlite3.enable_callback_tracebacks(enable=True))
t("enable_callback_tracebacks(True, False)", lambda: _sqlite3.enable_callback_tracebacks(True, False))
t("enable_callback_tracebacks('x')", lambda: _sqlite3.enable_callback_tracebacks("x"))
t("enable_callback_tracebacks(1.5)", lambda: _sqlite3.enable_callback_tracebacks(1.5))
t("enable_callback_tracebacks(2**31)", lambda: _sqlite3.enable_callback_tracebacks(2 ** 31))
t("enable_callback_tracebacks(-2**31)", lambda: _sqlite3.enable_callback_tracebacks(-2 ** 31))
t("enable_callback_tracebacks(True)", lambda: _sqlite3.enable_callback_tracebacks(True))
t("enable_callback_tracebacks(0)", lambda: _sqlite3.enable_callback_tracebacks(0))
t("register_adapter()", lambda: _sqlite3.register_adapter())
t("register_adapter(int)", lambda: _sqlite3.register_adapter(int))
t("register_adapter(a, b, c)", lambda: _sqlite3.register_adapter(int, str, 1))
t("register_adapter(kw)", lambda: _sqlite3.register_adapter(int, adapter=str))
tt("register_adapter([], f)", lambda: _sqlite3.register_adapter([], str))
t("register_converter()", lambda: _sqlite3.register_converter())
t("register_converter(1, f)", lambda: _sqlite3.register_converter(1, str))
t("register_converter(None, f)", lambda: _sqlite3.register_converter(None, str))
t("register_converter(kw)", lambda: _sqlite3.register_converter("x", converter=str))
t("register_converter(a)", lambda: _sqlite3.register_converter("x"))

print("== adapters / converters")
t("types", lambda: (type(_sqlite3.adapters).__name__, type(_sqlite3.converters).__name__))
t("initial", lambda: (len(_sqlite3.adapters), len(_sqlite3.converters)))


class Point:
    def __init__(self, x, y):
        self.x, self.y = x, y


def point_adapter(p):
    return "%s;%s" % (p.x, p.y)


t("register_adapter(Point)", lambda: _sqlite3.register_adapter(Point, point_adapter))
t("register_adapter(int)", lambda: _sqlite3.register_adapter(int, lambda v: v * 10))
t("register_converter('point')", lambda: _sqlite3.register_converter("point", lambda b: b))
t("register_converter('MiXed')", lambda: _sqlite3.register_converter("MiXed", int))
t("register_converter('straße')", lambda: _sqlite3.register_converter("straße", int))


class S(str):
    def upper(self):
        return "SUB-UPPER"


t("register_converter(str subclass)", lambda: _sqlite3.register_converter(S("sub"), int))
t("adapter keys", lambda: sorted((k[0].__name__, k[1].__name__) for k in _sqlite3.adapters))
t("adapter key proto", lambda: all(k[1] is _sqlite3.PrepareProtocol for k in _sqlite3.adapters))
t("converter keys", lambda: sorted(_sqlite3.converters))

print("== adapt")
t("adapt(Point)", lambda: _sqlite3.adapt(Point(1, 2)))
t("adapt(5)", lambda: _sqlite3.adapt(5))
t("adapt(True)", lambda: _sqlite3.adapt(True))
t("adapt(object())", lambda: _sqlite3.adapt(object()))
t("adapt(object(), alt)", lambda: _sqlite3.adapt(object(), _sqlite3.PrepareProtocol, "alt"))
t("adapt(object(), alt=None)", lambda: _sqlite3.adapt(object(), _sqlite3.PrepareProtocol, None))
t("adapt(5, other proto)", lambda: _sqlite3.adapt(5, int))
t("adapt(5, other proto, alt)", lambda: _sqlite3.adapt(5, int, "dflt"))
_sqlite3.adapters[(str, int)] = lambda s: "via-dict:" + s
t("adapt via dict", lambda: _sqlite3.adapt("x", int))


def raiser(exc):
    def f(*a):
        raise exc
    return f


class Proto:
    pass


class AdaptProto:
    @staticmethod
    def __adapt__(obj):
        return ("adapted", obj)


class NoneProto:
    @staticmethod
    def __adapt__(obj):
        return None


class TypeErrProto:
    __adapt__ = staticmethod(raiser(TypeError("te")))


class ValueErrProto:
    __adapt__ = staticmethod(raiser(ValueError("ve")))


class Conform:
    def __conform__(self, proto):
        return ("conformed", proto.__name__)


class ConformNone:
    def __conform__(self, proto):
        return None


class ConformTypeErr:
    def __conform__(self, proto):
        raise TypeError("cte")


class ConformKeyErr:
    def __conform__(self, proto):
        raise KeyError("cke")


t("__adapt__ value", lambda: _sqlite3.adapt(7, AdaptProto))
t("__adapt__ None -> fail", lambda: _sqlite3.adapt(7, NoneProto))
t("__adapt__ None -> alt", lambda: _sqlite3.adapt(7, NoneProto, "alt"))
t("__adapt__ TypeError -> fail", lambda: _sqlite3.adapt(7, TypeErrProto))
t("__adapt__ ValueError", lambda: _sqlite3.adapt(7, ValueErrProto))
t("__conform__ value", lambda: _sqlite3.adapt(Conform(), Proto))
t("__conform__ None", lambda: _sqlite3.adapt(ConformNone(), Proto))
t("__conform__ TypeError", lambda: _sqlite3.adapt(ConformTypeErr(), Proto, "alt"))
t("__conform__ KeyError", lambda: _sqlite3.adapt(ConformKeyErr(), Proto))
t("__adapt__ None then __conform__", lambda: _sqlite3.adapt(Conform(), NoneProto))
t("adapter raises", lambda: (_sqlite3.adapters.__setitem__((float, _sqlite3.PrepareProtocol), raiser(ValueError("ar"))),
                             _sqlite3.adapt(1.5)))
t("adapter returns None", lambda: (_sqlite3.adapters.__setitem__((bytes, _sqlite3.PrepareProtocol), lambda v: None),
                                   _sqlite3.adapt(b"x")))
tt("unhashable proto", lambda: _sqlite3.adapt(1, []))
t("adapt(Point, proto=default)", lambda: _sqlite3.adapt(Point(3, 4), _sqlite3.PrepareProtocol))

print("== complete_statement")
for s in ("select 1;", "select 1", "", ";", "  ;  ", "select 'a;", "select 'a;';", "select \"x;\";", "-- c;\n",
          "select 1; -- trailing", "/* x; */", "/* x; */ select 2;", "CREATE TRIGGER tr AFTER INSERT ON t BEGIN SELECT 1;",
          "CREATE TRIGGER tr AFTER INSERT ON t BEGIN SELECT 1; END;", "select 'é';", "x" * 1000 + ";"):
    t("complete_statement(%r)" % s[:40], lambda: _sqlite3.complete_statement(s))
t("complete_statement(nul)", lambda: _sqlite3.complete_statement("select 1;\0"))
t("complete_statement(surrogate)", lambda: _sqlite3.complete_statement("select '\udcff';"))
t("complete_statement(kw)", lambda: _sqlite3.complete_statement(statement="select 1;"))
t("complete_statement(bytes)", lambda: _sqlite3.complete_statement(b"select 1;"))

print("== PrepareProtocol")
P = _sqlite3.PrepareProtocol
print("PrepareProtocol", P.__module__, P.__qualname__, repr(P), [b.__name__ for b in P.__mro__], P.__doc__)
t("PrepareProtocol()", lambda: type(P()).__name__)
t("PrepareProtocol(1, a=2)", lambda: type(P(1, 2, a=3)).__name__)
t("PrepareProtocol().__init__()", lambda: P().__init__(5, k=6))
t("subclass", lambda: type("Q", (P,), {}))
t("class attr set", lambda: setattr(P, "zzz", 1))
t("instance attr set", lambda: setattr(P(), "zzz", 1))
t("instance __dict__", lambda: hasattr(P(), "__dict__"))
t("isinstance", lambda: isinstance(P(), P))
