# SPDX-License-Identifier: GPL-3.0-or-later
# _json decoder side: scanstring and the Scanner (make_scanner), checked against the lane's CPython.
import _json
import json
import json.decoder
import json.scanner
import sys

V = sys.version_info[:2]

print("names", sorted(n for n in dir(_json) if not n.startswith("__")))
print("doc", repr(_json.__doc__))
print("types", _json.make_scanner.__module__, _json.make_scanner.__name__, _json.make_encoder.__name__)
print("c_scanstring is _json.scanstring", json.decoder.c_scanstring is _json.scanstring)
print("c_make_scanner is _json.make_scanner", json.scanner.c_make_scanner is _json.make_scanner)
print("decoder uses C", type(json.JSONDecoder().scan_once) is _json.make_scanner)


def show(label, fn, *args, **kw):
    try:
        r = fn(*args, **kw)
        print(label, "->", repr(r))
    except BaseException as e:
        print(label, "!!", type(e).__name__, e)


# scanstring
for doc, end in [
    ('"abc"', 1),
    ('"a\\nb\\t\\u0041\\/"', 1),
    ('"\\ud83d\\ude00"', 1),
    ('"\\ud83d"', 1),
    ('"\\ude00\\ud83d"', 1),
    ('"\\ud83d\\u0041"', 1),
    ('"ab', 1),
    ('"ab\\', 1),
    ('"a\\x"', 1),
    ('"\\u12"', 1),
    ('"\\u12g4"', 1),
    ('"a\x01b"', 1),
    ('x"abc"', 2),
    ('"abc" tail', 1),
    ('"\U0001F600x"', 1),
]:
    show("scanstring %r" % (doc,), _json.scanstring, doc, end)
show("scanstring non-strict", _json.scanstring, '"a\x01b"', 1, False)
show("scanstring strict=0 int", _json.scanstring, '"a\x01b"', 1, 0)
show("scanstring end too big", _json.scanstring, '"ab"', 9)
show("scanstring end negative", _json.scanstring, '"ab"', -1)
show("scanstring end==len", _json.scanstring, '"ab"', 4)
show("scanstring end True", _json.scanstring, '"ab"', True)
show("scanstring end str", _json.scanstring, '"ab"', "1")
show("scanstring end huge", _json.scanstring, '"ab"', 1 << 80)

# the surrogate pair rule: only when more than 6 characters follow the high half
show("scanstring pair at the end", _json.scanstring, '"\\ud83d\\ude00', 1)
show("scanstring pair + 1", _json.scanstring, '"\\ud83d\\ude00"', 1)

# scanner
D = json.JSONDecoder()
S = D.scan_once
for text, idx in [
    ("1", 0), ("-1", 0), ("0", 0), ("-0", 0), ("12.5e3", 0), ("1E+2", 0), ("1e", 0), ("1.", 0), ("-", 0), ("-x", 0),
    ("01", 0), ("1.5.5", 0), ("-Infinity", 0), ("Infinity", 0), ("NaN", 0), ("-NaN", 0), ("nul", 0), ("null", 0),
    ("true", 0), ("false", 0), ("tru", 0), ("  1", 2), ("[1, 2, [3]]", 0), ("[]", 0), ("[ ]", 0), ("{}", 0),
    ('{"a": 1, "b": [true, null]}', 0), ('{"a" 1}', 0), ("{a: 1}", 0), ("{1: 1}", 0), ('{"a": }', 0), ("[1 2]", 0),
    ("[1,]", 0), ('{"a": 1,}', 0), ("[1", 0), ('{"a": 1', 0), ("[", 0), ("{", 0), ('"x"', 0), ('"x', 0), ("", 0),
    ("1", 1), ("1", 5), ("x", 0), ("[1, 2]  ", 0), ('{"a": 1, "a": 2}', 0), ('["\U0001F600", 1]', 0),
    ('["\U0001F600", 1]', 5), ("123456789012345678901234567890", 0), ("-123456789012345678", 0),
    ("123456789012345678", 0), ("1234567890123456789", 0), ("1e400", 0), ("-1e400", 0), ("1e-400", 0),
]:
    show("scan %r @%d" % (text, idx), S, text, idx)
show("scan idx negative", S, "1", -1)
show("scan idx str", S, "1", "0")
show("scan idx huge", S, "1", 1 << 80)
show("scan non-str", S, 5, 0)
show("scan None", S, None, 0)
show("scan bytes", S, b"1", 0)
show("scan no args", S)
show("scan one arg", S, "1")
show("scan three args", S, "1", 0, 0)
show("scan by keyword", S, string="[1]", idx=0)
show("scan bad keyword", S, string="[1]", idx=0, foo=1)
show("scan dup", S, "[1]", 0, idx=0)
show("scan missing idx kw", S, string="[1]")

# StopIteration carries the index
try:
    S("   ", 1)
except StopIteration as e:
    print("stop", e.args, e.value)

# JSONDecodeError fields
try:
    S('{"a" 1}', 0)
except json.JSONDecodeError as e:
    print("decode error", e.msg, e.pos, e.lineno, e.colno, repr(e.doc))

# hooks and parsers
class Ctx:
    pass


def make(**over):
    c = Ctx()
    c.strict = True
    c.object_hook = None
    c.object_pairs_hook = None
    c.parse_float = float
    c.parse_int = int
    c.parse_constant = lambda s: ("const", s)
    c.memo = {}
    c.array_hook = None
    for k, v in over.items():
        setattr(c, k, v)
    return c


sc = _json.make_scanner(make())
show("scan constant", sc, "[NaN, Infinity, -Infinity]", 0)
sc = _json.make_scanner(make(parse_float=lambda s: ("F", s), parse_int=lambda s: ("I", s)))
show("scan custom numbers", sc, "[1, 2.5, -3, 1e5]", 0)
sc = _json.make_scanner(make(object_hook=lambda d: ("H", d)))
show("scan object_hook", sc, '{"a": {"b": 1}}', 0)
sc = _json.make_scanner(make(object_pairs_hook=lambda p: ("P", p), object_hook=lambda d: "never"))
show("scan pairs_hook wins", sc, '{"a": 1, "a": 2, "b": []}', 0)
sc = _json.make_scanner(make(strict=False))
show("scan non-strict", sc, '"a\tb"', 0)
sc = _json.make_scanner(make(strict=True))
show("scan strict", sc, '"a\tb"', 0)
sc = _json.make_scanner(make(parse_float=lambda s: 1 / 0))
show("scan parse_float raises", sc, "[1.5]", 0)
sc = _json.make_scanner(make(object_hook=lambda d: 1 / 0))
show("scan object_hook raises", sc, "{}", 0)

# the scanner reads its context once; later changes do not show
c = make()
sc = _json.make_scanner(c)
c.strict = False
show("scan context read once", sc, '"a\tb"', 0)

# attributes
sc = _json.make_scanner(make(object_hook=len))
for name in ["strict", "object_hook", "object_pairs_hook", "parse_float", "parse_int", "parse_constant"]:
    print("attr", name, repr(getattr(sc, name)) if name != "parse_constant" else callable(getattr(sc, name)))
print("attr array_hook", hasattr(sc, "array_hook"), V >= (3, 15))
if V >= (3, 15):
    sc = _json.make_scanner(make(array_hook=tuple))
    show("scan array_hook", sc, "[1, [2, 3]]", 0)
    print("array_hook attr", sc.array_hook)
try:
    sc.strict = False
except AttributeError as e:
    print("set strict", e)
try:
    sc.new = 1
except AttributeError as e:
    print("set new", type(e).__name__)
print("scanner has __dict__", hasattr(sc, "__dict__"))

# make_scanner argument errors
show("make_scanner none", _json.make_scanner)
show("make_scanner two", _json.make_scanner, 1, 2)
show("make_scanner int", _json.make_scanner, 1)
show("make_scanner kw", lambda **k: type(_json.make_scanner(**k)).__name__, context=make())
show("make_scanner bad kw", _json.make_scanner, make(), context=1)
show("make_scanner bad kw2", _json.make_scanner, bad=1)

# types are sealed
try:
    type("X", (type(_json.make_scanner(make())),), {})
except TypeError as e:
    print("subclass", e)
import copy
import pickle
for label, f in (("pickle", pickle.dumps), ("copy", copy.copy)):
    show(label, f, _json.make_scanner(make()))

# the memo does not grow across calls: equal keys are shared inside one call only
big = json.dumps([{"k%d" % i: i for i in range(50)} for _ in range(40)])
sc = D.scan_once
for _ in range(3):
    r, end = sc(big, 0)
print("big", len(r), end == len(big), sorted(r[0])[:3])
print("memo", D.memo if hasattr(D, "memo") else None)
keys = [k for d in r for k in d]
print("shared keys in one call", len(set(map(id, keys))) <= 50)

# int digit limit
old = sys.get_int_max_str_digits()
sys.set_int_max_str_digits(640)
try:
    show("int under limit", lambda: sc("1" * 600, 0)[1])
    try:
        r = sc("1" * 700, 0)
    except ValueError as e:
        print("int limit", e)
    show("float not limited", sc, "1" * 700 + ".5", 0)
finally:
    sys.set_int_max_str_digits(old)

# the json front end on top of the C classes
print(json.loads('{"a": [1, 2.5, "x", null, true], "b": {"c": "\\u00e9"}}'))
show("loads bad", json.loads, '{"a": 1,}')
show("loads extra", json.loads, "[1] x")
show("loads empty", json.loads, "")
show("loads deep ok", lambda: len(json.loads("[" * 50 + "]" * 50)))
show("loads 2000 deep ok", lambda: len(json.loads("[" * 2000 + "]" * 2000)))
show("loads 2000 deep dict ok", lambda: len(json.loads('{"a":' * 2000 + "1" + "}" * 2000)))
# a raw_decode loop over one long string stays linear (the surrogate scan is not repeated per call)
text = "1 " * 20000
pos = count = 0
while pos < len(text):
    value, pos = D.raw_decode(text, pos)
    count += 1
    pos += 1
print("raw_decode loop", count)
show("scan after astral prefix", S, "\U0001F600 [1]", 2)
show("scan astral index", S, '["\U0001F600", 1, 2]', 0)
try:
    json.loads("[" * 100000)
except RecursionError as e:
    print("loads endless: RecursionError")
try:
    json.loads('{"a":' * 100000)
except RecursionError as e:
    print("loads endless dict: RecursionError")
