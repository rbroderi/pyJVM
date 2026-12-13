# SPDX-License-Identifier: GPL-3.0-or-later
# Q2 G2-6: _csv.writer: join_append_data's quoting decisions per quoting constant (None, numbers, empty strings, str
# subclasses, other objects), escaping, the line terminator, the single-empty-field rule, writerow's return value and writerows.
import _csv
import decimal
import fractions


class Sink:
    def __init__(self):
        self.parts = []

    def write(self, s):
        self.parts.append(s)
        return len(s)


def show(label, f):
    try:
        r = f()
    except BaseException as e:
        print(label, "!!", type(e).__module__, type(e).__name__, e.args)
    else:
        print(label, "->", repr(r))


def row(values, *args, **kw):
    s = Sink()
    w = _csv.writer(s, *args, **kw)
    w.writerow(values)
    return "".join(s.parts)


def case(label, values, *args, **kw):
    show(label, lambda: row(values, *args, **kw))


class Str(str):
    pass


class Num:
    def __index__(self):
        return 7

    def __str__(self):
        return "num"


class Flt:
    def __float__(self):
        return 1.5

    def __str__(self):
        return "flt"


class Plain:
    def __str__(self):
        return "plain, text"


class StrFloat(str):
    def __float__(self):
        return 1.0


class StrIndex(str):
    def __index__(self):
        return 1


class IntSub(int):
    pass


class BadStr:
    def __str__(self):
        raise ValueError("no str")


w = _csv.writer(Sink())
print(type(w).__name__, type(w).__qualname__, type(w).__module__, type(w.dialect).__name__)
print(sorted(n for n in dir(w) if not n.startswith("_")))
show("set dialect", lambda: setattr(w, "dialect", 1))
show("set other", lambda: setattr(w, "foo", 1))

case("simple", ["a", "b", "c"])
case("numbers", [1, 2.5, True, None, "x"])
case("empty row", [])
case("single empty string", [""])
case("single None", [None])
case("two empty", ["", ""])
case("two None", [None, None])
case("embedded delimiter", ["a,b", "c"])
case("embedded quote", ['a"b', "c"])
case("embedded newline", ["a\nb", "c"])
case("embedded cr", ["a\rb", "c"])
case("embedded crlf", ["a\r\nb"])
case("leading space", [" a", "b "])
case("lineterminator char", ["axb"], lineterminator="x")
case("lineterminator", ["a", "b"], lineterminator="\n")
case("lineterminator empty", ["a", "b"], lineterminator="")
case("lineterminator long", ["a", "b"], lineterminator="<>")
case("lineterminator in field", ["a<b", "c"], lineterminator="<>")
case("wide", ["é", "\U0001f600,", "中"])
case("wide delimiter", ["a", "b\U0001f600c", "d"], delimiter="\U0001f600")
case("wide quotechar", ["a\U0001f600b", "c"], quotechar="\U0001f600")
case("wide lineterminator", ["a\U0001f600", "c"], lineterminator="\U0001f600")
case("wide escapechar", ["a,b"], escapechar="\U0001f600", quoting=_csv.QUOTE_NONE)
case("NUL field", ["a\0b", "c"])
case("NUL delimiter", ["a", "b"], delimiter="\0")
case("delimiter ;", ["a;b", "c,d"], delimiter=";")
case("quotechar '", ["a'b", "c d", 'e"f'], quotechar="'")
case("doublequote off, no escapechar", ['a"b'], doublequote=False)
case("doublequote off", ['a"b', "c"], doublequote=False, escapechar="\\")
case("doublequote off, no quote", ["ab"], doublequote=False)
case("escapechar char in field", ["a\\b", "c"], escapechar="\\")
case("escapechar char in field, doublequote off", ["a\\b", 'c"d'], escapechar="\\", doublequote=False)
case("escapechar equal quotechar", ['a"b'], escapechar='"', doublequote=False)
case("escapechar equal quotechar 2", ['a"b'], escapechar='"')
case("escapechar equal delimiter", ["a;b"], escapechar=";", delimiter=";", doublequote=False)

for name in ("MINIMAL", "ALL", "NONNUMERIC", "NONE", "STRINGS", "NOTNULL"):
    q = getattr(_csv, "QUOTE_" + name)
    print("==", name)
    case("  values", ["s", "", None, 0, 1, 2.5, True, False, 10**30, -3, 1e300, float("inf"), float("nan"), 1 + 2j], quoting=q, escapechar="\\")
    case("  numeric strings", ["1", "2.5", " 3"], quoting=q, escapechar="\\")
    case("  empty and None", ["", None, "a"], quoting=q, escapechar="\\")
    case("  only None", [None], quoting=q, escapechar="\\")
    case("  only empty", [""], quoting=q, escapechar="\\")
    case("  None, None", [None, None], quoting=q, escapechar="\\")
    case("  str subclass", [Str("a"), Str(""), Str("b,c")], quoting=q, escapechar="\\")
    case("  objects", [Num(), Flt(), Plain(), (1, 2), [3], {}, b"by", decimal.Decimal("1.5"), fractions.Fraction(1, 3)], quoting=q, escapechar="\\")
    case("  specials", ['a"b', "c,d", "e\nf", "g\\h", " "], quoting=q, escapechar="\\")
    case("  specials, no escapechar", ['a"b', "c,d", "e\nf", "g\\h"], quoting=q)
    case("  space delimiter", ["a", "", None, "b"], quoting=q, delimiter=" ", escapechar="\\")
    case("  space delimiter skipinitialspace", ["a", "", None, "b"], quoting=q, delimiter=" ", skipinitialspace=True, escapechar="\\")
    case("  space delimiter skipinitialspace nonempty", ["a", "b"], quoting=q, delimiter=" ", skipinitialspace=True, escapechar="\\")
    case("  tab", ["", None], quoting=q, delimiter="\t", escapechar="\\")

case("str subclass with __float__", [StrFloat("sf"), "x", StrIndex("si"), IntSub(3), Str("s")], quoting=_csv.QUOTE_NONNUMERIC)
case("str subclass with __float__, STRINGS", [StrFloat("sf"), IntSub(3)], quoting=_csv.QUOTE_STRINGS)
case("bad __str__", [BadStr()])
case("bad __str__ after good", ["a", BadStr()])

# the iterables writerow accepts
show("tuple", lambda: row(("a", "b")))
show("generator", lambda: row(x for x in "abc"))
show("dict (keys)", lambda: row({"k1": 1, "k2": 2}))
show("str", lambda: row("abc"))
show("range", lambda: row(range(3)))
show("set", lambda: row({7}))
show("bytes", lambda: row(b"ab"))
show("int", lambda: row(5))
show("None", lambda: row(None))
show("object", lambda: row(object()))


def failing():
    yield "a"
    raise KeyError("boom")


show("iterator raises", lambda: row(failing()))

# a failure leaves nothing written
s = Sink()
w = _csv.writer(s, quoting=_csv.QUOTE_NONE)
show("fail 1", lambda: w.writerow(["a,b"]))
show("fail 2", lambda: w.writerow([""]))
show("fail 3", lambda: w.writerow(["ok"]))
print(s.parts)

# the return value of write()
class Ret:
    def __init__(self, v):
        self.v = v

    def write(self, s):
        return self.v


for v in (None, 5, "x", [1], 0):
    show("write returns %r" % (v,), lambda: _csv.writer(Ret(v)).writerow(["a"]))
show("writerows returns", lambda: _csv.writer(Ret(5)).writerows([["a"], ["b"]]))
show("writerows empty", lambda: _csv.writer(Ret(5)).writerows([]))


class Raises:
    def write(self, s):
        raise OSError("disk full")


show("write raises", lambda: _csv.writer(Raises()).writerow(["a"]))
show("writerows write raises", lambda: _csv.writer(Raises()).writerows([["a"]]))


# writerows
def rows(data, *args, **kw):
    s = Sink()
    w = _csv.writer(s, *args, **kw)
    w.writerows(data)
    return s.parts


show("writerows list", lambda: rows([["a", 1], ["b", None], []]))
show("writerows generator", lambda: rows(([i, str(i)] for i in range(3))))
show("writerows tuple", lambda: rows((("a",), ("b",))))
show("writerows dict", lambda: rows({"ab": 1, "cd": 2}))
show("writerows str rows", lambda: rows(["ab", "cd"]))
show("writerows empty", lambda: rows([]))
show("writerows partial", lambda: rows([["a"], [1, 2], 5, ["never"]]))
show("writerows partial 2", lambda: rows([["a"], None]))
show("writerows bad outer", lambda: rows(5))
show("writerows None", lambda: rows(None))
s = Sink()
show("writerows partial output", lambda: _csv.writer(s).writerows([["a"], 5, ["b"]]))
print(s.parts)


# a file object
import io

f = io.StringIO()
w = _csv.writer(f)
w.writerows([["a", "b"], ["c", "d,e"]])
print(repr(f.getvalue()))
f = io.StringIO(newline="")
w = _csv.writer(f, lineterminator="\n", quoting=_csv.QUOTE_ALL)
w.writerow([1, "two", None])
print(repr(f.getvalue()))

# registered dialect and Dialect objects
_csv.register_dialect("pipes", delimiter="|", quotechar="'", lineterminator="!")
show("by name", lambda: row(["a|b", "c d"], "pipes"))
show("by object", lambda: row(["a|b"], _csv.get_dialect("pipes")))
show("by name with override", lambda: row(["a|b", "c;d"], "pipes", delimiter=";"))
show("unknown", lambda: row(["a"], "nope"))
w = _csv.writer(Sink(), "pipes")
print(w.dialect is _csv.get_dialect("pipes"), w.dialect.delimiter)
w = _csv.writer(Sink(), delimiter=";")
print(type(w.dialect).__name__, w.dialect.delimiter)
_csv.unregister_dialect("pipes")
