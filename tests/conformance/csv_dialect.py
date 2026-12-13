# SPDX-License-Identifier: GPL-3.0-or-later
# Q2 G2-6: _csv.Dialect: the defaults, every option's conversion and error text, the validation order, reuse of an existing
# dialect, dialect objects of other kinds, and the registry (register_dialect, get_dialect, unregister_dialect, list_dialects).
import _csv

D = _csv.Dialect
FIELDS = "delimiter doublequote escapechar lineterminator quotechar quoting skipinitialspace strict".split()


def show(label, f):
    try:
        r = f()
    except BaseException as e:
        print(label, "!!", type(e).__module__, type(e).__name__, e.args)
    else:
        print(label, "->", repr(r))


def fields(d):
    return [getattr(d, n) for n in FIELDS]


def make(label, *args, **kw):
    show(label, lambda: fields(D(*args, **kw)))


print(sorted(n for n in dir(_csv) if not n.startswith("__")))
print(_csv.__doc__ == "CSV parsing and writing.\n", _csv.__name__)
print([(n, getattr(_csv, n)) for n in dir(_csv) if n.startswith("QUOTE")])
print(D.__name__, D.__qualname__, D.__module__, D.__doc__)
print(_csv.Error.__mro__ == (_csv.Error, Exception, BaseException, object), _csv.Error.__module__, _csv.Error.__qualname__)
print(_csv.__spec__.origin, hasattr(_csv, "__file__"), hasattr(_csv, "__version__"))

make("defaults")
make("delimiter", delimiter=";")
make("delimiter space", delimiter=" ")
make("delimiter emoji", delimiter="\U0001f600")
make("delimiter NUL", delimiter="\0")
make("delimiter int", delimiter=1)
make("delimiter long", delimiter="ab")
make("delimiter empty", delimiter="")
make("delimiter None", delimiter=None)
make("delimiter bytes", delimiter=b",")
make("delimiter CR", delimiter="\r")
make("delimiter LF", delimiter="\n")
make("escapechar", escapechar="\\")
make("escapechar None", escapechar=None)
make("escapechar int", escapechar=1)
make("escapechar long", escapechar="ab")
make("escapechar empty", escapechar="")
make("escapechar space", escapechar=" ")
make("escapechar space sis", escapechar=" ", skipinitialspace=True)
make("escapechar LF", escapechar="\n")
make("quotechar", quotechar="'")
make("quotechar None", quotechar=None)
make("quotechar None quoting 0", quotechar=None, quoting=0)
make("quotechar None quoting 1", quotechar=None, quoting=1)
make("quotechar None quoting 3", quotechar=None, quoting=3)
make("quotechar None quoting 4", quotechar=None, quoting=4)
make("quotechar None quoting 5", quotechar=None, quoting=5)
make("quotechar int", quotechar=1)
make("quotechar long", quotechar="ab")
make("quotechar empty", quotechar="")
make("quotechar space", quotechar=" ")
make("quotechar space sis", quotechar=" ", skipinitialspace=True)
make("quotechar CR", quotechar="\r")
make("lineterminator", lineterminator="\n")
make("lineterminator empty", lineterminator="")
make("lineterminator long", lineterminator="abc")
make("lineterminator int", lineterminator=1)
make("lineterminator None", lineterminator=None)
make("lineterminator bytes", lineterminator=b"x")
make("quoting 1..5", quoting=1)
for q in (0, 1, 2, 3, 4, 5, 6, 9, -1):
    make("quoting %d" % q, quoting=q)
make("quoting 2**31", quoting=2**31)
make("quoting -2**31-1", quoting=-(2**31) - 1)
make("quoting 2**40", quoting=2**40)
make("quoting str", quoting="a")
make("quoting True", quoting=True)
make("quoting float", quoting=1.0)
make("quoting None", quoting=None)
make("doublequote falsy", doublequote=[])
make("doublequote truthy", doublequote=2)
make("skipinitialspace", skipinitialspace=1)
make("strict", strict="x")
make("delimiter == escapechar", delimiter=";", escapechar=";")
make("delimiter == quotechar", delimiter='"')
make("escapechar == quotechar", escapechar='"')
make("delimiter in lineterminator", delimiter="x", lineterminator="axb")
make("escapechar in lineterminator", escapechar="x", lineterminator="axb")
make("quotechar in lineterminator", quotechar="x", lineterminator="axb")
make("quotechar emoji in lineterminator", quotechar="\U0001f600", lineterminator="\U0001f600")
make("delimiter space skipinitialspace", delimiter=" ", skipinitialspace=True)

# the order of the checks when several options are wrong
make("order: lt None, quoting 9", lineterminator=None, quoting=9)
make("order: lt None, quotechar None quoting 0", lineterminator=None, quotechar=None, quoting=0)
make("order: lt None, delimiter CR", lineterminator=None, delimiter="\r")
make("order: lt None, quotechar int", lineterminator=None, quotechar=1)
make("order: lt None, quoting str", lineterminator=None, quoting="x")
make("order: lt None, delimiter int", lineterminator=None, delimiter=1)
make("order: lt int, quoting str", lineterminator=1, quoting="x")
make("order: quoting 9, delimiter CR", quoting=9, delimiter="\r")
make("order: quotechar None quoting 0, delimiter CR", quotechar=None, quoting=0, delimiter="\r")
make("order: delimiter CR, escapechar int", delimiter="\r", escapechar=1)
make("order: delimiter == escapechar, quoting 9", delimiter=";", escapechar=";", quoting=9)
make("order: escapechar CR, lt clash", escapechar="\r", lineterminator=";;", delimiter=";")

# the call itself
make("unknown keyword", foo=1)
make("positional", None, ";")
make("too many positional", *([None] * 10))
make("positional twice", None, ",", delimiter=";")
make("dialect keyword", dialect=None, delimiter=";")
make("dialect None")
make("dialect unknown name", "no such dialect")
make("dialect int", 1)
make("dialect positional and keyword", None, dialect=None)
show("many keywords", lambda: D(**{"a%d" % i: i for i in range(10)}))

# the options are read-only
d = D()
for n in FIELDS:
    show("set " + n, lambda: setattr(d, n, 1))
    show("del " + n, lambda: delattr(d, n))
show("set new", lambda: setattr(d, "foo", 1))
show("class attribute", lambda: setattr(D, "x", 1))
show("pickle", lambda: __import__("pickle").dumps(d))
show("copy", lambda: __import__("copy").copy(d))
show("__reduce__", lambda: d.__reduce__())
show("__reduce_ex__", lambda: d.__reduce_ex__(2))
show("__init__ with arguments", lambda: D.__init__(d, 1, 2))
print(type(d.lineterminator), type(d.delimiter), type(d.quoting), type(d.strict))

# a subclass, and the reuse of a dialect object
class Sub(D):
    pass


s = Sub()
s.extra = 1
print(type(s).__name__, s.extra, s.__dict__ == {"extra": 1}, fields(s) == fields(d))
print("D(d) is d", D(d) is d, "D(s) is s", D(s) is s, "Sub(d) is d", Sub(d) is d, "Sub(s) is s", Sub(s) is s)
print("override", fields(D(s, delimiter=";")), type(D(s, delimiter=";")).__name__)
print("override Sub", type(Sub(s, delimiter=";")).__name__, fields(Sub(s, delimiter=";")))
for kw in ("Reader", "Writer"):
    show("instantiate " + kw, lambda: getattr(_csv, kw)())
    show("subclass " + kw, lambda: type("X", (getattr(_csv, kw),), {}).__name__)
    show("instantiate subclass " + kw, lambda: type("X", (getattr(_csv, kw),), {})())

# dialects that are not _csv.Dialect objects
class Py:
    delimiter = ";"
    quotechar = "'"
    lineterminator = "\n"
    doublequote = 0
    skipinitialspace = 1
    strict = 1
    quoting = 1
    escapechar = "\\"


class Py2:
    delimiter = ";"


class Py3:
    quotechar = None


class Py4:
    quotechar = None
    quoting = 1


class Py5:
    quoting = 2


class Py6:
    @property
    def delimiter(self):
        raise KeyError("boom")


class Str(str):
    pass


class Foo:
    pass


make("Py", Py)
make("Py2", Py2)
make("Py3 (quotechar None, no quoting)", Py3)
make("Py4 (quotechar None, quoting 1)", Py4)
make("Py5 with quotechar=None", Py5, quotechar=None)
make("Py5 with quoting=0 override", Py5, quoting=0)
make("Py6 (a property that raises)", Py6())
make("Py instance", Py())
make("Foo delimiter", delimiter=Foo())
make("Foo escapechar", escapechar=Foo())
make("Foo lineterminator", lineterminator=Foo())
make("Foo quoting", quoting=Foo())
make("str subclass delimiter", delimiter=Str(";"))
make("str subclass lineterminator", lineterminator=Str(";"))
print(type(D(lineterminator=Str(";")).lineterminator).__name__)
show("int subclass quoting", lambda: D(quoting=type("I", (int,), {})(1)))

# the registry
show("list_dialects empty", lambda: _csv.list_dialects())
show("_dialects", lambda: (type(_csv._dialects).__name__, _csv._dialects))
show("get_dialect unknown", lambda: _csv.get_dialect("x"))
show("get_dialect int", lambda: _csv.get_dialect(1))
show("get_dialect no argument", lambda: _csv.get_dialect())
show("get_dialect two arguments", lambda: _csv.get_dialect(1, 2))
show("get_dialect keyword", lambda: _csv.get_dialect(name="x"))
show("get_dialect keyword twice", lambda: _csv.get_dialect(1, name=1))
show("get_dialect bad keyword", lambda: _csv.get_dialect(foo=1))
show("unregister_dialect unknown", lambda: _csv.unregister_dialect("x"))
show("unregister_dialect no argument", lambda: _csv.unregister_dialect())
show("unregister_dialect two arguments", lambda: _csv.unregister_dialect(1, 2))
show("unregister_dialect unhashable", lambda: _csv.unregister_dialect([]))
show("list_dialects argument", lambda: _csv.list_dialects(1))
show("list_dialects keyword", lambda: _csv.list_dialects(a=1))
show("register_dialect no argument", lambda: _csv.register_dialect())
show("register_dialect int name", lambda: _csv.register_dialect(1))
show("register_dialect three arguments", lambda: _csv.register_dialect("a", "b", "c"))
show("register_dialect keyword name", lambda: _csv.register_dialect(name="q"))
show("register_dialect ok", lambda: _csv.register_dialect("mine", delimiter=";"))
show("get_dialect mine", lambda: (type(_csv.get_dialect("mine")).__name__, _csv.get_dialect("mine").delimiter))
show("get_dialect same object", lambda: _csv.get_dialect("mine") is _csv.get_dialect("mine"))
show("list_dialects", lambda: _csv.list_dialects())
show("_dialects keys", lambda: list(_csv._dialects))
show("register_dialect by name", lambda: _csv.register_dialect("mine2", "mine", quotechar="'"))
show("mine2", lambda: fields(_csv.get_dialect("mine2")))
show("register_dialect bad option", lambda: _csv.register_dialect("bad", delimiter="ab"))
show("register_dialect unknown base", lambda: _csv.register_dialect("x", "y"))
show("register_dialect dialect keyword", lambda: _csv.register_dialect("x", dialect="y"))
show("register_dialect None", lambda: (_csv.register_dialect("xn", None), _csv.get_dialect("xn").delimiter))
show("register_dialect int", lambda: (_csv.register_dialect("x3", 3), _csv.get_dialect("x3").delimiter))
show("register_dialect object", lambda: (_csv.register_dialect("d", d), _csv.get_dialect("d") is d))
show("register_dialect str subclass name", lambda: _csv.register_dialect(Str("sub")))
show("get_dialect str subclass name", lambda: _csv.get_dialect(Str("d")) is d)
show("list_dialects now", lambda: _csv.list_dialects())
show("unregister_dialect", lambda: _csv.unregister_dialect("mine"))
show("unregister_dialect again", lambda: _csv.unregister_dialect("mine"))
show("unregister_dialect keyword", lambda: _csv.unregister_dialect(name="mine2"))
for n in ("xn", "x3", "d", "sub"):
    _csv.unregister_dialect(n)
show("list_dialects end", lambda: _csv.list_dialects())
