# SPDX-License-Identifier: GPL-3.0-or-later
# Q2 G2-6: _csv error texts: the argument checks of reader, writer, register_dialect and the registry functions, the Error
# class, embedded NUL, lone CR, strict mode, non-string lines, the escape rules and the field size limit.
import _csv


def show(label, f):
    try:
        r = f()
    except BaseException as e:
        print(label, "!!", type(e).__module__, type(e).__name__, e.args)
    else:
        print(label, "->", repr(r))


class Sink:
    def write(self, s):
        return len(s)


def _try(f):
    try:
        f()
    except BaseException as e:
        return e


print(_csv.Error, _csv.Error.__mro__ == (_csv.Error, Exception, BaseException, object))
e = _csv.Error("a", 2)
print(e.args, str(e), repr(e), isinstance(e, Exception))
show("raise Error", lambda: (_ for _ in ()).throw(_csv.Error("x")))
try:
    raise _csv.Error("text")
except Exception as ex:
    print(type(ex) is _csv.Error, ex)
print(issubclass(_csv.Error, OSError), issubclass(_csv.Error, ValueError))

# reader / writer calls
show("reader()", lambda: _csv.reader())
show("reader(1,2,3)", lambda: _csv.reader([], None, 3))
show("reader keyword iterable", lambda: _csv.reader(iterable=[]))
show("reader unknown option", lambda: _csv.reader([], foo=1))
show("reader positional option", lambda: _csv.reader([], None, ","))
show("reader dialect twice", lambda: _csv.reader([], None, dialect=None))
show("reader unknown dialect", lambda: _csv.reader([], "none such"))
show("reader dialect int", lambda: type(_csv.reader([], 5)).__name__)
show("reader bad option", lambda: _csv.reader([], delimiter="ab"))
show("reader not iterable", lambda: _csv.reader(5))
show("writer()", lambda: _csv.writer())
show("writer(1,2,3)", lambda: _csv.writer(Sink(), None, 3))
show("writer no write", lambda: _csv.writer(object()))
show("writer write not callable", lambda: _csv.writer(type("W", (), {"write": 5})()))
show("writer write is None", lambda: _csv.writer(type("W", (), {"write": None})()))
show("writer unknown option", lambda: _csv.writer(Sink(), foo=1))
show("writer unknown dialect", lambda: _csv.writer(Sink(), "none such"))
show("writer bad option", lambda: _csv.writer(Sink(), quoting=99))


class WriteRaises:
    @property
    def write(self):
        raise KeyError("prop")


show("writer write property raises", lambda: _csv.writer(WriteRaises()))
w = _csv.writer(Sink())
show("writerow()", lambda: w.writerow())
show("writerow(1, 2)", lambda: w.writerow([], []))
show("writerow keyword", lambda: w.writerow(row=[]))
show("writerow keyword and arg", lambda: w.writerow([], a=1))
show("writerows()", lambda: w.writerows())
show("writerows(1, 2)", lambda: w.writerows([], []))
show("writerows keyword", lambda: w.writerows(rows=[]))
show("writerow not iterable", lambda: w.writerow(1.5))
show("writerows not iterable row", lambda: w.writerows([1]))
show("writerows not iterable", lambda: w.writerows(1))
r = _csv.reader([])
show("r.__next__ unbound", lambda: type(r).__next__(5) if False else "skipped")

# register_dialect and the registry
show("register_dialect()", lambda: _csv.register_dialect())
show("register_dialect(1)", lambda: _csv.register_dialect(1))
show("register_dialect(None)", lambda: _csv.register_dialect(None))
show("register_dialect(b'x')", lambda: _csv.register_dialect(b"x"))
show("register_dialect 3 args", lambda: _csv.register_dialect("a", None, 3))
show("register_dialect unknown option", lambda: _csv.register_dialect("a", foo=1))
show("register_dialect bad option", lambda: _csv.register_dialect("a", delimiter=1))
show("register_dialect bad base", lambda: _csv.register_dialect("a", "zz"))
show("register_dialect dialect twice", lambda: _csv.register_dialect("a", None, dialect=None))
print(_csv.list_dialects())
show("get_dialect()", lambda: _csv.get_dialect())
show("get_dialect(1, 2)", lambda: _csv.get_dialect(1, 2))
show("get_dialect(1, name=1)", lambda: _csv.get_dialect(1, name=1))
show("get_dialect(foo=1)", lambda: _csv.get_dialect(foo=1))
show("get_dialect unknown", lambda: _csv.get_dialect("zz"))
show("get_dialect None", lambda: _csv.get_dialect(None))
show("unregister_dialect()", lambda: _csv.unregister_dialect())
show("unregister_dialect(1, 2)", lambda: _csv.unregister_dialect(1, 2))
show("unregister_dialect(name=1)", lambda: _csv.unregister_dialect(name=1))
show("unregister_dialect unknown", lambda: _csv.unregister_dialect("zz"))
show("unregister_dialect unhashable", lambda: _csv.unregister_dialect([]))
show("list_dialects(1)", lambda: _csv.list_dialects(1))
show("list_dialects(1, 2)", lambda: _csv.list_dialects(1, 2))
show("list_dialects(a=1)", lambda: _csv.list_dialects(a=1))

# an unhashable name: PyDict_Pop returns at once on an empty registry, so only a filled one reports it
import csv

print(sorted(_csv.list_dialects()))
show("unregister_dialect unhashable, filled", lambda: _csv.unregister_dialect([]))
show("unregister_dialect unhashable dict, filled", lambda: _csv.unregister_dialect({}))
show("get_dialect unhashable, filled", lambda: _csv.get_dialect([]))
show("csv.unregister_dialect unhashable", lambda: csv.unregister_dialect([]))
show("unregister_dialect unknown, filled", lambda: _csv.unregister_dialect("zz"))
for _n in list(_csv.list_dialects()):
    _csv.unregister_dialect(_n)
show("unregister_dialect unhashable, emptied", lambda: _csv.unregister_dialect([]))
print(_csv.list_dialects())

# field_size_limit
show("field_size_limit()", lambda: _csv.field_size_limit())
show("field_size_limit(foo=1)", lambda: _csv.field_size_limit(foo=1))
show("field_size_limit(1, 2)", lambda: _csv.field_size_limit(1, 2))
show("field_size_limit(1, new_limit=2)", lambda: _csv.field_size_limit(1, new_limit=2))
show("field_size_limit('x')", lambda: _csv.field_size_limit("x"))
show("field_size_limit(1.5)", lambda: _csv.field_size_limit(1.5))
show("field_size_limit(None)", lambda: _csv.field_size_limit(None))
show("field_size_limit(True)", lambda: _csv.field_size_limit(True))
show("field_size_limit(2**63)", lambda: _csv.field_size_limit(2**63))
show("field_size_limit(-2**63-1)", lambda: _csv.field_size_limit(-(2**63) - 1))
show("field_size_limit(2**63-1)", lambda: _csv.field_size_limit(2**63 - 1))
show("field_size_limit(new_limit=5)", lambda: _csv.field_size_limit(new_limit=5))
show("field_size_limit()", lambda: _csv.field_size_limit())
show("field_size_limit(-2**63)", lambda: _csv.field_size_limit(-(2**63)))
show("field_size_limit(131072)", lambda: _csv.field_size_limit(131072))
show("field_size_limit()", lambda: _csv.field_size_limit())


def lines(seq, *args, **kw):
    return list(_csv.reader(seq, *args, **kw))


# an input iterator that advances the reader it feeds
class Reenter:
    def __init__(self):
        self.n = 0
        self.r = None

    def __iter__(self):
        return self

    def __next__(self):
        self.n += 1
        if self.n == 1:
            next(self.r)
            return "x\n"
        if self.n == 2:
            return "a,b\n"
        raise StopIteration


_src = Reenter()
_src.r = _csv.reader(_src)
show("reader advanced by its own input", lambda: next(_src.r))
show("then continues", lambda: list(_src.r))

# parse errors
show("NUL in line", lambda: lines(["a\0b\n"]))
show("NUL quoted", lambda: lines(['"a\0b"\n']))
show("lone cr", lambda: lines(["a\rb\n"]))
show("lone cr strict", lambda: lines(["a\rb\n"], strict=True))
show("cr at end then data line", lambda: lines(["a\r", "b\n"]))
show("lf then text in same line", lambda: lines(["a\n b\n"]))
show("strict quote", lambda: lines(['"a"b\n'], strict=True))
show("strict quote, delimiter ;", lambda: lines(['"a"b\n'], strict=True, delimiter=";"))
show("strict quote, quotechar '", lambda: lines(["'a'b\n"], strict=True, quotechar="'"))
show("strict quote, wide", lambda: lines(["\U0001f600a\U0001f600b\n"], strict=True, quotechar="\U0001f600", delimiter="é"))
show("strict eof in quotes", lambda: lines(['"a\n'], strict=True))
show("strict eof in quotes 2", lambda: lines(['"a'], strict=True))
show("strict eof after escape", lambda: lines(["a\\"], strict=True, escapechar="\\"))
show("not strict eof in quotes", lambda: lines(['"a\n']))
show("not strict eof after escape", lambda: lines(["a\\"], escapechar="\\"))
show("non-string line", lambda: lines([1]))
show("bytes line", lambda: lines([b"a"]))
show("None line", lambda: lines([None]))
show("list line", lambda: lines([["a"]]))
show("float line", lambda: lines([1.5]))
show("object line", lambda: lines([object()]))
show("line ok then int", lambda: lines(["a\n", 3]))
show("field limit", lambda: (_csv.field_size_limit(3), lines(["abcd\n"]))[1])
show("field limit quoted", lambda: lines(['"abcd"\n']))
show("field limit multi", lambda: lines(['"ab\n', 'cd"\n']))
show("field limit ok", lambda: lines(["abc\n"]))
show("field limit unquoted second field", lambda: lines(["abc,abcd\n"]))
show("field limit escape", lambda: lines(["a\\bcd\n"], escapechar="\\"))
_csv.field_size_limit(131072)
show("limit reset", lambda: _csv.field_size_limit())

# writer errors
def put(values, **kw):
    return _csv.writer(Sink(), **kw).writerow(values)


show("need to escape quote", lambda: put(['a"b'], quoting=_csv.QUOTE_NONE))
show("need to escape delimiter", lambda: put(["a,b"], quoting=_csv.QUOTE_NONE))
show("need to escape lineterminator", lambda: put(["a\nb"], quoting=_csv.QUOTE_NONE))
show("need to escape cr", lambda: put(["a\rb"], quoting=_csv.QUOTE_NONE))
show("need to escape escapechar", lambda: put(["a\\b"], escapechar="\\", quoting=_csv.QUOTE_NONE))
show("escaped ok", lambda: put(["a,b"], escapechar="\\", quoting=_csv.QUOTE_NONE))
show("doublequote off", lambda: put(['a"b'], doublequote=False))
show("doublequote off, escapechar", lambda: put(['a"b'], doublequote=False, escapechar="\\"))
show("escapechar is quotechar, escapechar needed", lambda: put(['a"b'], doublequote=False, escapechar='"'))
show("single empty", lambda: put([""], quoting=_csv.QUOTE_NONE))
show("single empty minimal", lambda: put([""]))
show("single None strings", lambda: put([None], quoting=_csv.QUOTE_STRINGS))
show("single None notnull", lambda: put([None], quoting=_csv.QUOTE_NOTNULL))
show("single empty str strings", lambda: put([""], quoting=_csv.QUOTE_STRINGS))
show("single empty str notnull", lambda: put([""], quoting=_csv.QUOTE_NOTNULL))
show("single None minimal", lambda: put([None]))
show("single None none", lambda: put([None], quoting=_csv.QUOTE_NONE))
show("space delimiter none", lambda: put(["a", ""], quoting=_csv.QUOTE_NONE, delimiter=" ", skipinitialspace=True))
show("space delimiter strings", lambda: put(["a", None], quoting=_csv.QUOTE_STRINGS, delimiter=" ", skipinitialspace=True))
show("space delimiter notnull", lambda: put(["a", None], quoting=_csv.QUOTE_NOTNULL, delimiter=" ", skipinitialspace=True))
show("space delimiter minimal", lambda: put(["a", None], delimiter=" ", skipinitialspace=True))
show("space delimiter empty str strings", lambda: put(["a", ""], quoting=_csv.QUOTE_STRINGS, delimiter=" ", skipinitialspace=True))
show("space delimiter empty str notnull", lambda: put(["a", ""], quoting=_csv.QUOTE_NOTNULL, delimiter=" ", skipinitialspace=True))
show("no escapechar, QUOTE_NONE lineterminator", lambda: put(["abc"], quoting=_csv.QUOTE_NONE, lineterminator="b"))
show("quote none with space", lambda: put(["a b"], quoting=_csv.QUOTE_NONE))

# a failing row writes nothing and leaves the writer usable
class Rec:
    def __init__(self):
        self.out = []

    def write(self, s):
        self.out.append(s)


rec = Rec()
w = _csv.writer(rec, quoting=_csv.QUOTE_NONE)
for v in (["ok"], ["a,b"], ["fine"], [""], ["z"]):
    show("row %r" % (v,), lambda: w.writerow(v))
print(rec.out)

# Reader/Writer cannot be created or pickled or copied
for cls in (type(_csv.reader([])), type(_csv.writer(Sink()))):
    show("create " + cls.__name__, lambda: cls())
    show("create with args " + cls.__name__, lambda: cls(1, 2))
show("pickle reader", lambda: __import__("pickle").dumps(_csv.reader([])))
show("pickle writer", lambda: __import__("pickle").dumps(_csv.writer(Sink())))
show("copy reader", lambda: __import__("copy").copy(_csv.reader([])))
show("deepcopy writer", lambda: __import__("copy").deepcopy(_csv.writer(Sink())))
show("pickle Dialect", lambda: __import__("pickle").dumps(_csv.Dialect()))
show("copy Dialect", lambda: __import__("copy").copy(_csv.Dialect()))
show("deepcopy Dialect", lambda: __import__("copy").deepcopy(_csv.Dialect()))
show("pickle Error", lambda: __import__("pickle").loads(__import__("pickle").dumps(_csv.Error("x"))).args)


# Dialect.__new__ checks its first argument like the tp_new wrapper, against its own module's Dialect
class Plain:
    pass


class SubD(_csv.Dialect):
    pass


show("Dialect.__new__(Plain)", lambda: _csv.Dialect.__new__(Plain))
show("Dialect.__new__(int)", lambda: _csv.Dialect.__new__(int))
show("Dialect.__new__(1)", lambda: _csv.Dialect.__new__(1))
show("Dialect.__new__()", lambda: _csv.Dialect.__new__())
show("Dialect.__new__(SubD)", lambda: type(_csv.Dialect.__new__(SubD)).__name__)
show("Dialect.__new__(Dialect, delimiter)", lambda: _csv.Dialect.__new__(_csv.Dialect, delimiter=";").delimiter)
show("SubD.__new__(Plain)", lambda: SubD.__new__(Plain))
import sys

_old = _csv
del sys.modules["_csv"]
import _csv as _new

show("old.Dialect.__new__(new.Dialect)", lambda: _old.Dialect.__new__(_new.Dialect))
show("new.Dialect.__new__(old.Dialect)", lambda: _new.Dialect.__new__(_old.Dialect))
show("new.Dialect.__new__(SubD)", lambda: _new.Dialect.__new__(SubD))
show("old.Dialect.__new__(old.Dialect)", lambda: type(_old.Dialect.__new__(_old.Dialect)).__name__)
