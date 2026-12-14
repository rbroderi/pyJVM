# SPDX-License-Identifier: GPL-3.0-or-later
# Q2 G2-6: _csv.reader: the parser state machine, quoting modes, escapes, strict mode, line_num, the field size limit and
# the iterator protocol.
import _csv


def show(label, f):
    try:
        r = f()
    except BaseException as e:
        print(label, "!!", type(e).__module__, type(e).__name__, e.args)
    else:
        print(label, "->", repr(r))


def rows(lines, *args, **kw):
    return list(_csv.reader(lines, *args, **kw))


def case(label, lines, *args, **kw):
    show(label, lambda: rows(lines, *args, **kw))


r = _csv.reader([])
print(type(r).__name__, type(r).__qualname__, type(r).__module__, r.__iter__() is r, r.line_num)
print(type(r.dialect).__name__, r.dialect.delimiter, r.dialect.quoting)
show("reader on empty", lambda: next(r))
show("set line_num", lambda: setattr(r, "line_num", 1))
show("set dialect", lambda: setattr(r, "dialect", 1))
show("set other", lambda: setattr(r, "foo", 1))
print(sorted(n for n in dir(r) if not n.startswith("_")))

case("simple", ["a,b,c\r\n", "1,2,3\r\n"])
case("no terminator", ["a,b,c", "1,2,3"])
case("empty line", ["", "a\n", "\n", "\r\n", "b"])
case("empty fields", [",,\n", ",\n", "a,,b\n"])
case("quoted", ['"a,b",c\n', '"x ""q"" y",z\n'])
case("quoted newline", ['"a\n', 'b",c\n', "d\n"])
case("quoted at eof", ['"abc'])
case("quoted at eof 2", ['"abc\n'])
case("quote in middle", ['ab"c,d\n'])
case("text after quote", ['"ab"cd,e\n'])
case("space after quote", ['"ab" ,e\n'])
case("quote then eol", ['"ab"\n'])
case("doublequote off", ['"a""b",c\n'], doublequote=False)
case("escapechar", ["a\\,b,c\n", "a\\\\b\n", "a\\\nb\n"], escapechar="\\")
case("escape at end of line", ["a\\"], escapechar="\\")
case("escape in quotes", ['"a\\"b",c\n', '"a\\\nb"\n'], escapechar="\\")
case("escape in quotes at eol", ['"a\\'], escapechar="\\")
case("escape at start", ["\\,a\n"], escapechar="\\")
case("escape in doublequote off", ['"a\\"b"\n'], escapechar="\\", doublequote=False)
case("delimiter ;", ["a;b,c;d\n"], delimiter=";")
case("delimiter tab", ["a\tb\t\tc\n"], delimiter="\t")
case("delimiter space skipinitialspace", ["a   b  c\n", "  a, b\n"], delimiter=" ", skipinitialspace=True)
case("skipinitialspace", ["a,   b,  c\n", "   \n", ", a\n"], skipinitialspace=True)
case("skipinitialspace then quote", ['a,   "b c"\n'], skipinitialspace=True)
case("quotechar", ["'a,b',c\n", "\"x\",y\n"], quotechar="'")
case("quotechar emoji", ["\U0001f600a,b\U0001f600,c\n"], quotechar="\U0001f600")
case("delimiter emoji", ["a\U0001f600b\U0001f600\U0001f600c\n"], delimiter="\U0001f600")
case("wide chars", ["\u00e9\u4e2d,\U0001f600\n"])
case("QUOTE_NONE", ['"a",b\n', 'c"d,e\n'], quoting=_csv.QUOTE_NONE)
case("QUOTE_NONE escape", ['a\\,b,c\n'], quoting=_csv.QUOTE_NONE, escapechar="\\")
case("QUOTE_NONNUMERIC", ['1,"2",3.5,"x"\n'], quoting=_csv.QUOTE_NONNUMERIC)
case("QUOTE_NONNUMERIC empty", ['1,,"",x\n'], quoting=_csv.QUOTE_NONNUMERIC)
case("QUOTE_NONNUMERIC bad", ["abc\n"], quoting=_csv.QUOTE_NONNUMERIC)
case("QUOTE_NONNUMERIC special floats", ["1e3,inf,-inf,nan, 5 ,1_0,0x10\n"], quoting=_csv.QUOTE_NONNUMERIC)
case("QUOTE_NONNUMERIC bad 2", ["1,2x\n"], quoting=_csv.QUOTE_NONNUMERIC)
case("QUOTE_STRINGS", ['1,"2",,"",x\n'], quoting=_csv.QUOTE_STRINGS)
case("QUOTE_STRINGS bad", ["abc\n"], quoting=_csv.QUOTE_STRINGS)
case("QUOTE_NOTNULL", ['1,"2",,"",x\n'], quoting=_csv.QUOTE_NOTNULL)
case("QUOTE_NOTNULL last empty", ["a,\n", ",\n", ",b\n"], quoting=_csv.QUOTE_NOTNULL)
case("QUOTE_ALL", ['"a",b\n'], quoting=_csv.QUOTE_ALL)
case("QUOTE_MINIMAL", ['"a",b\n'], quoting=_csv.QUOTE_MINIMAL)
case("strict ok", ['"a","b"\n', "c,d\n"], strict=True)
case("strict text after quote", ['"ab"cd,e\n'], strict=True)
case("strict text after quote delimiter ;", ['"ab"cd;e\n'], strict=True, delimiter=";")
case("strict text after quote quotechar '", ["'ab'cd,e\n"], strict=True, quotechar="'")
case("strict quoted eof", ['"abc'], strict=True)
case("strict quoted eof 2", ['"abc\n'], strict=True)
case("strict escape at eof", ["a\\"], strict=True, escapechar="\\")
case("strict empty last", ["a,"], strict=True)
case("not strict empty last", ["a,"])
case("cr in the middle", ["a\rb\n"])
case("cr then data", ["a,b\r", "c\n"])
case("cr only lines", ["a\r", "b\r"])
case("lf in a split line", ["a,b\n\n", "c\n"])
case("crlf split", ["a,b\r\n", "\r\n", "c\r\n"])
case("lone cr then text in field", ["a\rb"], strict=True)
case("new-line in unquoted field", ["a\nb\n"])
case("trailing newline then text", ["a\n\rb"])
case("embedded NUL", ["a\0b,c\n"])
case("NUL delimiter", ["a\0b\n"], delimiter="\0")
case("lines with only whitespace", ["  \n", " , \n"])
case("escapechar then eol in field", ["a\\\n", "b\n"], escapechar="\\")
case("escape newline at eof", ["a\\\n"], escapechar="\\")
case("escape cr", ["a\\\r", "b\n"], escapechar="\\")
case("escape cr then eof", ["a\\\r"], escapechar="\\")

# line_num counts lines, not rows
r = _csv.reader(["a\n", '"b\n', 'c"\n', "\n", "d\n"])
seen = []
for row in r:
    seen.append((row, r.line_num))
print(seen, r.line_num)
show("exhausted again", lambda: next(r))
print(r.line_num)

# an iterator as the source; and one that is not a list
def gen():
    yield "a,b\n"
    yield "c,d\n"


print(list(_csv.reader(gen())))
print(list(_csv.reader(iter(["x,y"]))))
print(list(_csv.reader(("p,q", "r,s"))))
print(list(_csv.reader(__import__("io").StringIO("a,b\nc,d\n"))))
print(list(_csv.reader(__import__("io").StringIO('a,"b\nc",d\n'))))
print(list(_csv.reader("ab\ncd")))

class Line(str):
    pass


print(list(_csv.reader([Line("a,b"), Line("c")])))

# the source's own errors pass through
def bad():
    yield "a,b\n"
    raise ZeroDivisionError("boom")


def run(it):
    out = []
    r = _csv.reader(it)
    try:
        for row in r:
            out.append(row)
    except BaseException as e:
        out.append((type(e).__name__, e.args))
    out.append(r.line_num)
    return out


show("source raises", lambda: run(bad()))
show("source raises at once", lambda: run((_ for _ in ()).throw(KeyError("k")) if False else iter(lambda: 1 / 0, None)))
show("source yields int", lambda: run([1]))
show("source yields bytes", lambda: run([b"a,b"]))
show("source yields None", lambda: run(["a", None]))
show("source yields list", lambda: run([["a", "b"]]))
show("source yields after good", lambda: run(["a,b\n", 5]))
show("source not iterable", lambda: _csv.reader(1))
show("source None", lambda: _csv.reader(None))

class Bad:
    def __iter__(self):
        raise RuntimeError("no iter")


show("source __iter__ raises", lambda: _csv.reader(Bad()))

class BadNext:
    def __iter__(self):
        return self

    def __next__(self):
        raise StopIteration


show("source stops", lambda: rows(BadNext()))

# two readers do not share a parser
a = _csv.reader(['a,"b', 'c",d\n', "e,f\n"])
b = _csv.reader(["1,2\n", '3,"4\n', '5"\n'])
print(next(a), next(b), next(b), next(a))

# a reader that re-enters itself from its source
holder = []


def reenter():
    yield "a,b\n"
    try:
        yield "x\n" if not holder else next(holder[0])
    except BaseException as e:
        yield "E:%s\n" % type(e).__name__


rr = _csv.reader(reenter())
holder.append(rr)
show("reentrant", lambda: [next(rr), next(rr), next(rr)])

# the field size limit
print(_csv.field_size_limit())
old = _csv.field_size_limit(10)
print(old, _csv.field_size_limit())
case("under limit", ["a" * 9 + ",b\n"])
case("at limit", ["a" * 10 + "\n"])
case("over limit", ["a" * 11 + "\n"])
case("over limit quoted", ['"' + "a" * 20 + '"\n'])
case("limit with wide chars", ["\U0001f600" * 10 + "\n"])
case("limit with wide chars ok", ["\U0001f600" * 9 + "\n"])
case("limit and multi-line field", ['"' + "a" * 6 + "\n", "b" * 6 + '"\n'])
_csv.field_size_limit(0)
case("limit 0", ["a\n"])
case("limit 0 empty", [",\n"])
_csv.field_size_limit(-1)
case("limit -1", ["a\n"])
print(_csv.field_size_limit(old), _csv.field_size_limit())
big = _csv.field_size_limit(2**62)
print(_csv.field_size_limit(), _csv.field_size_limit(big))

# the dialect by name and by object
_csv.register_dialect("semi", delimiter=";", quotechar="'")
print(rows(["a;'b;c';d\n"], "semi"))
print(rows(["a;b\n"], _csv.get_dialect("semi")))
print(rows(["a|b\n"], "semi", delimiter="|"))
print(_csv.reader([], "semi").dialect is _csv.get_dialect("semi"))
print(_csv.reader([], _csv.Dialect(delimiter="!")).dialect.delimiter)
show("reader dialect by keyword", lambda: _csv.reader([], dialect="semi").dialect.delimiter)
show("reader dialect=None", lambda: _csv.reader([], dialect=None).dialect.delimiter)
show("reader unknown dialect", lambda: _csv.reader([], "nope"))
_csv.unregister_dialect("semi")

# the dialect of a reader made with options is a fresh _csv.Dialect
r = _csv.reader([], delimiter=";")
print(type(r.dialect).__name__, r.dialect.delimiter, r.dialect is _csv.reader([]).dialect)

# subclass of Reader: it can be defined but not created; the type is not instantiable
show("type(r)()", lambda: type(r)())
show("copy reader", lambda: __import__("copy").copy(r))
show("pickle reader", lambda: __import__("pickle").dumps(r))
