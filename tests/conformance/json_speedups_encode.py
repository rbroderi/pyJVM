# SPDX-License-Identifier: GPL-3.0-or-later
# _json encoder side: encode_basestring*, make_encoder, checked against the lane's CPython.
import json
import json.encoder
import sys
import _json
from collections import OrderedDict

V = sys.version_info[:2]


def show(label, fn, *args, **kw):
    try:
        r = fn(*args, **kw)
        print(label, "->", repr(r))
    except BaseException as e:
        if isinstance(e, RecursionError):
            print(label, "!!", "RecursionError")
            return
        print(label, "!!", type(e).__name__, e)
        notes = getattr(e, "__notes__", None)
        if notes:
            print("   notes", notes[:6])


print("c_make_encoder is _json.make_encoder", json.encoder.c_make_encoder is _json.make_encoder)
print("c_encode_basestring_ascii", json.encoder.c_encode_basestring_ascii is _json.encode_basestring_ascii)
print("c_encode_basestring", getattr(json.encoder, "c_encode_basestring", None) is _json.encode_basestring)
print("encoder.encode_basestring_ascii is C", json.encoder.encode_basestring_ascii is _json.encode_basestring_ascii)
print("dumps uses C", type(json.JSONEncoder().iterencode("x", _one_shot=True)).__name__)

# string escapers
for s in ["", "abc", 'q"uote', "back\\slash", "\b\f\n\r\t", "\x00\x01\x1f\x7f", "é", "  ", "\U0001F600",
          "\ud800", "a😀b", "￿", "\x80", "~", " "]:
    print("esc", ascii(s), ascii(_json.encode_basestring(s)), ascii(_json.encode_basestring_ascii(s)))


class S(str):
    def __repr__(self):
        return "NO"

    def __str__(self):
        return "NO"


show("esc str subclass", _json.encode_basestring_ascii, S("aé"))
show("esc str subclass plain", _json.encode_basestring, S("aé"))
for name in ("encode_basestring", "encode_basestring_ascii"):
    f = getattr(_json, name)
    show(name + " none", f)
    show(name + " two", f, "a", "b")
    show(name + " kw", f, s="a")
    show(name + " int", f, 1)
    show(name + " None", f, None)
    show(name + " bytes", f, b"a")

# Encoder properties and the one-shot results
enc = _json.make_encoder(None, repr, _json.encode_basestring_ascii, None, ": ", ", ", False, False, True)
print("type", type(enc).__name__, type(enc).__module__)
print("call", enc([1, "a", {"b": None}], 0))
print("call tuple type", type(enc("x", 0)).__name__, len(enc("x", 0)))
print("props", [getattr(enc, n) is not None for n in ("markers", "default", "encoder", "indent", "key_separator", "item_separator", "sort_keys", "skipkeys")])
print("prop values", enc.markers, enc.indent, enc.key_separator, enc.item_separator, enc.sort_keys, enc.skipkeys)
print("allow_nan attr", hasattr(enc, "allow_nan"))
try:
    enc.indent = 1
except AttributeError as e:
    print("set", e)
try:
    enc.extra = 1
except AttributeError as e:
    print("set extra", type(e).__name__)
try:
    type("X", (type(enc),), {})
except TypeError as e:
    print("subclass", e)


def make(markers=None, default=None, encoder=_json.encode_basestring_ascii, indent=None, ks=": ", isep=", ",
         sort=False, skip=False, nan=True):
    if default is None:
        def default(o):
            raise TypeError("Object of type %s is not JSON serializable" % type(o).__name__)
    return _json.make_encoder(markers, default, encoder, indent, ks, isep, sort, skip, nan)


def enc1(obj, **kw):
    level = kw.pop("level", 0)
    return make(**kw)(obj, level)


# scalars and containers
for obj in [None, True, False, 0, -5, 10 ** 30, 1.5, -0.0, 1e300, 1e-7, 123456789.123456789, float("inf"), float("nan"),
            "x", [], {}, (), [1], (1, 2), {"a": 1}, {1: 2, 2.5: 3, True: 4, None: 5}, [[], {}, [[]]],
            {"b": [1, {"c": (2, 3)}], "a": "é"}]:
    show("enc %r" % (obj,), enc1, obj)
    show("enc sorted %r" % (obj,), enc1, obj, sort=True)
    show("enc indent %r" % (obj,), enc1, obj, indent="  ", markers={})
    show("enc nonan %r" % (obj,), enc1, obj, nan=False)
show("enc compact seps", enc1, {"a": [1, 2]}, ks=":", isep=",")
show("enc custom seps", enc1, {"a": [1, 2], "b": 1}, ks=" = ", isep=" ; ")
show("enc indent tab", enc1, {"a": [1, {"b": []}], "c": {}}, indent="\t", markers={})
show("enc indent empty str", enc1, {"a": [1, 2]}, indent="", markers={})
show("enc indent level 3", enc1, [1], indent="  ", level=3, markers={})
show("enc indent level 0 explicit", enc1, [1, [2]], indent="--", markers={}, level=0)
show("enc indent negative level", enc1, [1], indent="  ", level=-2, markers={})
show("enc indent int", enc1, [1], indent=2, markers={})
show("enc indent int level", enc1, [1], indent=2, level=1, markers={})
show("enc indent huge level", enc1, [1], indent="  ", level=1 << 80, markers={})
show("enc indent None str", enc1, [1], indent=None)

# sorting and skipkeys
show("sort keys", enc1, {"b": 1, "a": 2, "c": {"z": 1, "y": 2}}, sort=True)
show("sort mixed keys", enc1, {1: 1, "a": 2}, sort=True)
show("sort ints", enc1, {10: 1, 9: 2, 2.5: 3}, sort=True)
show("skipkeys", enc1, {"a": 1, (1, 2): 2, "b": 3}, skip=True)
show("skipkeys first", enc1, {(1,): 1, "a": 1}, skip=True)
show("skipkeys only", enc1, {(1,): 1}, skip=True)
show("skipkeys only indent", enc1, {(1,): 1}, skip=True, indent="  ", markers={})
show("bad key", enc1, {(1, 2): 1})
show("bad key bytes", enc1, {b"a": 1})
show("bad key object", enc1, {object: 1})
show("float key nan", enc1, {float("nan"): 1})
show("float key nan nonan", enc1, {float("nan"): 1}, nan=False)
show("float key inf", enc1, {float("-inf"): 1})
show("bool keys", enc1, {True: 1, False: 2, None: 3})
show("big int key", enc1, {10 ** 25: 1})


# subclasses of the builtin types are encoded by their value
class I(int):
    def __repr__(self):
        return "NO"


class F(float):
    def __repr__(self):
        return "NO"


class L(list):
    def __iter__(self):
        return iter([9, 9])


class T(tuple):
    def __iter__(self):
        return iter([8])


class D(dict):
    def items(self):
        return [("x", 1), ("y", 2)]


class Bad(dict):
    def items(self):
        return [1, 2]


class Bad3(dict):
    def items(self):
        return [("a", 1, 2)]


class NoIter(dict):
    def items(self):
        return 5


class SK(str):
    pass


show("int subclass", enc1, I(5))
show("float subclass", enc1, F(1.5))
show("float subclass nan", enc1, F(float("nan")), nan=False)
show("float subclass key", enc1, {F(1.5): 1, I(2): 2, SK("k"): 3})
show("list subclass", enc1, L([1, 2, 3]))
show("tuple subclass", enc1, T((1, 2, 3)))
show("dict subclass", enc1, D({"a": 0}))
show("dict subclass empty", enc1, D())
show("dict subclass sorted", enc1, D({"a": 0}), sort=True)
show("dict subclass bad items", enc1, Bad({"a": 0}))
show("dict subclass 3-tuple items", enc1, Bad3({"a": 0}))
show("dict subclass non-iterable items", enc1, NoIter({"a": 0}))
show("ordered dict", enc1, OrderedDict([("b", 1), ("a", 2)]))
show("str subclass value", enc1, [SK("aé")])

# the encoder argument
show("custom encoder", enc1, {"a": ["b"]}, encoder=lambda s: "<%s>" % s)
show("custom encoder subclass", enc1, [SK("v")], encoder=lambda s: "<%s>" % type(s).__name__)
show("encoder non-str", enc1, ["x"], encoder=lambda s: 5)
show("encoder raises", enc1, ["x"], encoder=lambda s: 1 / 0)
show("encoder plain C", enc1, ["é"], encoder=_json.encode_basestring)
show("encoder via wrapper", enc1, ["é"], encoder=lambda s: _json.encode_basestring(s))

# default
show("default result", enc1, [object], default=lambda o: "obj")
show("default list", enc1, [object], default=lambda o: [1, 2])
show("default raises", enc1, [object])
show("default raises ValueError", enc1, [1, object()], default=lambda o: 1 / 0)
show("default returns self", enc1, [object], default=lambda o: o, markers={})
show("default returns self no markers", lambda: enc1([object], default=lambda o: o), )
show("default nested", enc1, {"a": 1j}, default=lambda c: {"re": c.real, "im": c.imag})
show("default is not called for known types", enc1, [1, "a", None], default=lambda o: 1 / 0)
show("default none obj", enc1, {1, 2})
show("default non-callable", enc1, [object], default=5)
show("default None", enc1, [object], default=None)


# circular references
a = []
a.append(a)
show("circular list", enc1, a, markers={})
d = {}
d["self"] = d
show("circular dict", enc1, d, markers={})
show("circular dict no markers hits recursion", lambda: type(enc1(1, markers=None)).__name__)
show("markers None shared ok", enc1, [a_ := [1], a_], markers=None)
show("markers shared ok", enc1, [b_ := [1], b_], markers={})
mk = {}
show("markers filled after error", lambda: (enc1(a, markers=mk), None))
print("markers after circular", len(mk))
mk2 = {}
show("markers after ok", lambda: (enc1([1, [2], {"a": [3]}], markers=mk2), len(mk2)))
mk3 = {}
show("markers default error", lambda: enc1([object], markers=mk3))
print("markers after default error", len(mk3))
show("markers via call object", enc1, [object], default=lambda o: o, markers={})
show("markers dict subclass", enc1, [1, [2]], markers=OrderedDict())


class Mk(dict):
    pass


show("markers dict subclass ok", enc1, [[1]], markers=Mk())
show("markers not dict", enc1, [1], markers=[])
show("markers int", enc1, [1], markers=1)

# notes carry the chain of containers on 3.14 and later
class Foo:
    pass


def fail(o):
    raise ValueError("boom")


show("notes deep", enc1, {"a": [1, {"b": (2, Foo())}]}, default=fail)
show("notes list", enc1, [1, 2, object], default=fail)
show("notes dict key repr", enc1, {"k'q": [Foo()]}, default=fail)
show("notes int key repr", enc1, {5: Foo()}, default=fail)
show("notes dict subclass", enc1, D({"a": 0}), default=fail)
show("notes bad float", enc1, [[float("nan")]], nan=False)
show("notes str subclass value", enc1, {"a": [SK("x")]}, encoder=lambda s: 1 / 0)

import decimal
import fractions
show("notes decimal", enc1, [decimal.Decimal(1)], default=fail)
show("notes fraction", enc1, [fractions.Fraction(1, 3)], default=fail)


class Outer:
    class Inner:
        pass


show("notes qualname", enc1, [Outer.Inner()], default=fail)


def hop(o):
    if isinstance(o, Foo):
        raise ValueError("inner")
    return Foo()


show("hop plain", enc1, [Foo()], default=hop)
show("hop decimal", enc1, [decimal.Decimal(1)], default=hop)
show("hop fraction", enc1, {"k": fractions.Fraction(1, 3)}, default=hop)
show("hop nested class", enc1, [Outer.Inner()], default=hop)
show("hop builtin", enc1, [{1, 2}], default=hop)
show("hop function", enc1, [len], default=hop)
show("hop type", enc1, [int], default=hop)
show("hop module", enc1, [sys], default=hop)


# keys in dict order, and mutation during encoding
class Boom:
    pass


def mutate(o):
    lst.append(7)
    return "m"


lst = [Boom(), 1]
show("list grows during default", enc1, lst, default=mutate)
dd = {"a": Boom(), "b": 1}


def mutate_dict(o):
    dd["c"] = 3
    return "m"


show("dict grows during default", enc1, dd, default=mutate_dict)
dd = {"a": Boom(), "b": 1}


def delete_add(o):
    del dd["a"]
    dd["c"] = 3
    return "m"


show("dict delete then add during default", enc1, dd, default=delete_add)
dd = {"a": 0, "b": Boom(), "c": 2}


def delete_earlier(o):
    del dd["a"]
    del dd["c"]
    dd["x"] = 5
    dd["y"] = 6
    return "m"


show("dict delete earlier and later, add two", enc1, dd, default=delete_earlier)
dd = {"a": Boom(), "b": 1, "c": 2}


def delete_next(o):
    del dd["b"]
    return "m"


show("dict delete a later key", enc1, dd, default=delete_next)
dd = {"a": Boom(), "b": 1}


def replace_next(o):
    dd["b"] = 99
    return "m"


show("dict replace a later value", enc1, dd, default=replace_next)

show("indent empty str level 2**31", enc1, [1], indent="", level=1 << 31, markers={})
show("indent empty str level 2**40", enc1, [1], indent="", level=1 << 40, markers={})
show("indent level 0 int", enc1, [1], indent=2, level=0, markers={})
show("indent big level non-str", enc1, [1], indent=3, level=1 << 31, markers={})

# call argument errors
e0 = make()
show("call none", e0)
show("call one", e0, 1)
show("call three", e0, 1, 0, 0)
show("call kw", e0, obj=[1], _current_indent_level=0)
show("call bad kw", e0, obj=[1], bad=0)
show("call dup", e0, 1, 0, obj=1)
show("call str level", e0, 1, "0")
show("call huge level", e0, 1, 1 << 80)
show("call float level", e0, 1, 0.0)

# repeated use of one encoder is independent
for i in range(3):
    print("again", e0({"a": [i]}, 0))

# end to end through json.dumps, which now runs on the Java accelerator
print(json.dumps({"a": [1, 2.5, None, True], "b": {"c": "é"}}))
print(json.dumps({"a": [1, 2], "b": {}}, indent=2))
print(json.dumps({"b": 1, "a": 2}, sort_keys=True, separators=(",", ":")))
print(json.dumps("\U0001F600é", ensure_ascii=True), json.dumps("\U0001F600é", ensure_ascii=False))
show("dumps nan", json.dumps, float("nan"), allow_nan=False)
show("dumps circular", json.dumps, a)
show("dumps check_circular off", json.dumps, [1, [2]], check_circular=False)
show("dumps default", json.dumps, {1j}, default=str)
show("dumps indent str", json.dumps, [1, [2]], indent="->")
show("dumps indent 0", json.dumps, [1, [2]], indent=0)
show("dumps skipkeys", json.dumps, {(1,): 1, "a": 2}, skipkeys=True)
show("dumps sort mixed", json.dumps, {1: 1, "a": 2}, sort_keys=True)

# deep structures end in RecursionError, never in an out-of-memory error
deep = []
cur = deep
for _ in range(100000):
    nxt = []
    cur.append(nxt)
    cur = nxt
try:
    json.dumps(deep)
except RecursionError:
    print("deep dumps: RecursionError")
show("2000 deep dumps ok", lambda: len(json.dumps(json.loads("[" * 2000 + "]" * 2000))))
dd2 = {}
cur = dd2
for _ in range(100000):
    nxt = {}
    cur["k"] = nxt
    cur = nxt
try:
    json.dumps(dd2)
except RecursionError:
    print("deep dict dumps: RecursionError")


def again(o):
    return [object()]


try:
    json.dumps(object(), default=again)
except RecursionError:
    print("endless default: RecursionError")
