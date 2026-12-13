# SPDX-License-Identifier: GPL-3.0-or-later
# _json argument errors and messages: make_encoder, scanstring, the Encoder call, JSONDecodeError texts. Checked against the lane's CPython.
import json
import sys
import _json


def show(label, fn, *args, **kw):
    try:
        r = fn(*args, **kw)
        print(label, "->", repr(r) if not hasattr(r, "__class__") or type(r).__module__ in ("builtins",) else type(r).__name__)
    except BaseException as e:
        if isinstance(e, RecursionError):
            print(label, "!!", "RecursionError")
            return
        print(label, "!!", type(e).__name__, e)


def dflt(o):
    raise TypeError("no")


ok = (None, dflt, _json.encode_basestring_ascii, None, ": ", ", ", False, False, True)
NAMES = ["markers", "default", "encoder", "indent", "key_separator", "item_separator", "sort_keys", "skipkeys", "allow_nan"]

show("make_encoder ok", _json.make_encoder, *ok)
show("make_encoder none", _json.make_encoder)
show("make_encoder 8 args", _json.make_encoder, *ok[:8])
show("make_encoder 10 args", _json.make_encoder, *ok, 1)
show("make_encoder 1 arg", _json.make_encoder, None)
show("make_encoder kw only", _json.make_encoder, **dict(zip(NAMES, ok)))
show("make_encoder mixed", _json.make_encoder, None, dflt, _json.encode_basestring, indent=None, key_separator=":",
     item_separator=",", sort_keys=True, skipkeys=True, allow_nan=False)
show("make_encoder kw missing", _json.make_encoder, **dict(zip(NAMES[:8], ok)))
show("make_encoder kw unknown", _json.make_encoder, *ok[:8], bad=1)
show("make_encoder kw unknown 9", _json.make_encoder, *ok[:8], allow_nan=True, bad=1)
show("make_encoder too many kw", _json.make_encoder, *ok, bad=1)
show("make_encoder dup", _json.make_encoder, *ok, markers=None)
show("make_encoder dup 2", _json.make_encoder, *ok[:3], allow_nan=True, indent=None, key_separator=": ", item_separator=", ",
     sort_keys=False, skipkeys=False, markers=None)
show("make_encoder markers int", _json.make_encoder, 1, *ok[1:])
show("make_encoder markers list", _json.make_encoder, [], *ok[1:])
show("make_encoder markers dict", _json.make_encoder, {}, *ok[1:])
show("make_encoder markers set", _json.make_encoder, set(), *ok[1:])
show("make_encoder markers tuple", _json.make_encoder, (), *ok[1:])
show("make_encoder key_separator int", _json.make_encoder, *ok[:4], 1, ", ", False, False, True)
show("make_encoder key_separator None", _json.make_encoder, *ok[:4], None, ", ", False, False, True)
show("make_encoder item_separator int", _json.make_encoder, *ok[:5], 1, False, False, True)
show("make_encoder item_separator bytes", _json.make_encoder, *ok[:5], b",", False, False, True)
show("make_encoder truthy flags", _json.make_encoder, None, dflt, _json.encode_basestring_ascii, None, ": ", ", ", [], 0, "x")
show("make_encoder default non-callable", lambda: _json.make_encoder(None, 5, _json.encode_basestring, None, ": ", ", ", 0, 0, 0)([object], 0))
show("make_encoder encoder non-callable", lambda: _json.make_encoder(None, dflt, 5, None, ": ", ", ", 0, 0, 0)(["x"], 0))
show("make_encoder str subclass seps", lambda: _json.make_encoder(None, dflt, _json.encode_basestring, None, type("S", (str,), {})(":"), type("S", (str,), {})(","), 0, 0, 0)([1, 2], 0))

# Encoder call
enc = _json.make_encoder(*ok)
show("call ok", enc, [1], 0)
show("call none", enc)
show("call one", enc, [1])
show("call three", enc, [1], 0, 0)
show("call kw", enc, obj=[1], _current_indent_level=0)
show("call kw order", enc, _current_indent_level=0, obj=[1])
show("call kw bad", enc, [1], bad=0)
show("call kw dup", enc, [1], 0, obj=2)
show("call missing", enc, obj=[1])
show("call level str", enc, [1], "0")
show("call level float", enc, [1], 1.5)
show("call level None", enc, [1], None)
show("call level True", enc, [1], True)
show("call level huge", enc, [1], 1 << 70)
show("call level negative huge", enc, [1], -(1 << 70))

# scanstring
show("scanstring ok", _json.scanstring, '"a"', 1)
show("scanstring none", _json.scanstring)
show("scanstring one", _json.scanstring, '"a"')
show("scanstring four", _json.scanstring, '"a"', 1, True, 1)
show("scanstring kw", _json.scanstring, s='"a"', end=1)
show("scanstring kw strict", _json.scanstring, '"a"', 1, strict=True)
show("scanstring int", _json.scanstring, 5, 1)
show("scanstring None", _json.scanstring, None, 1)
show("scanstring bytes", _json.scanstring, b'"a"', 1)
show("scanstring end float", _json.scanstring, '"a"', 1.0)
show("scanstring end None", _json.scanstring, '"a"', None)
show("scanstring end str", _json.scanstring, '"a"', "1")
show("scanstring end huge", _json.scanstring, '"a"', 1 << 70)
show("scanstring end neg huge", _json.scanstring, '"a"', -(1 << 70))
show("scanstring end beyond", _json.scanstring, '"a"', 4)
show("scanstring end at len", _json.scanstring, '"a"', 3)
show("scanstring end negative", _json.scanstring, '"a"', -1)
show("scanstring both bad", _json.scanstring, 5, "x")
show("scanstring strict truthy", _json.scanstring, '"a\x01"', 1, [])
show("scanstring strict list", _json.scanstring, '"a\x01"', 1, [1])
show("scanstring strict None", _json.scanstring, '"a\x01"', 1, None)
show("scanstring index object", _json.scanstring, '"a"', type("I", (), {"__index__": lambda s: 1})())

# string escapers
for name in ("encode_basestring", "encode_basestring_ascii"):
    f = getattr(_json, name)
    show(name + " ok", f, "a")
    show(name + " none", f)
    show(name + " two", f, "a", 1)
    show(name + " kw", f, s="a")
    show(name + " kw extra", f, "a", s="a")
    show(name + " int", f, 5)
    show(name + " list", f, ["a"])
    show(name + " None", f, None)
    show(name + " bytes", f, b"a")
    show(name + " bytearray", f, bytearray(b"a"))

# scanner calls
sc = json.JSONDecoder().scan_once
show("scanner ok", sc, "[1]", 0)
show("scanner none", sc)
show("scanner one", sc, "[1]")
show("scanner three", sc, "[1]", 0, 0)
show("scanner kw only", sc, string="[1]", idx=0)
show("scanner kw bad", sc, string="[1]", idx=0, extra=0)
show("scanner dup", sc, "[1]", 0, string="x")
show("scanner kw wrong name", sc, "[1]", index=0)
show("scanner kw wrong name 2", sc, s="[1]", idx=0)
show("scanner non-str", sc, 1, 0)
show("scanner None", sc, None, 0)
show("scanner bytes", sc, b"[1]", 0)
show("scanner list", sc, ["[1]"], 0)
show("scanner idx None", sc, "[1]", None)
show("scanner idx float", sc, "[1]", 0.0)
show("scanner idx negative", sc, "[1]", -1)
show("scanner idx huge", sc, "[1]", 1 << 70)
show("scanner idx beyond", sc, "[1]", 99)
show("scanner idx beyond neg", sc, "[1]", -99)
show("scanner str subclass", sc, type("S", (str,), {})("[1]"), 0)

# JSONDecodeError wording
for text in ['{"a" 1}', "{a}", '{"a":1,}', '{"a":1 "b":2}', "[1 2]", "[1,]", "[", "[1", '{"a"', '{"a":', '{"a":1', '"abc', '"\\x"', '"\\u00zz"',
             '"\\u00"', '"a\nb"', "nul", "tru", "-", "-x", "1.e5", ".5", "+1", "0x10", "NaN1", "Infinity", "-Infinit", "{,}", "[,]", ":",
             '{"a":1}}', "[]]", "﻿[]", '["\\ud800"]', '["\\udc00\\ud800"]', "'a'", "{'a': 1}"]:
    try:
        r = json.loads(text)
        print("loads %r -> %r" % (text, r))
    except json.JSONDecodeError as e:
        print("loads %r !! %s | %s %s %s %s" % (text, e.msg, e.pos, e.lineno, e.colno, type(e).__name__))
    except BaseException as e:
        print("loads %r !! %s %s" % (text, type(e).__name__, e))

show("loads non-str", json.loads, 5)
show("loads bom str", json.loads, "﻿[1]")
show("loads big exponent", json.loads, "1e999")
show("loads nan", json.loads, "[NaN, Infinity, -Infinity]")
show("loads parse_constant", json.loads, "[NaN]", parse_constant=lambda s: s.lower())
show("loads parse_int", json.loads, "[1, 2.5]", parse_int=lambda s: "int:" + s)
show("loads parse_float", json.loads, "[1, 2.5]", parse_float=lambda s: "float:" + s)
show("loads object_hook", json.loads, '{"a": {"b": 1}}', object_hook=lambda d: list(d))
show("loads pairs", json.loads, '{"a": 1, "a": 2}', object_pairs_hook=lambda p: p)
show("loads strict off", json.loads, '"a\tb"', strict=False)
show("loads strict on", json.loads, '"a\tb"')
show("loads big int", json.loads, "9" * 30)
show("loads neg big int", json.loads, "-" + "9" * 30)
show("loads 19 digits", json.loads, "9223372036854775807")
show("loads 19 digits over", json.loads, "9223372036854775808")
show("loads neg 19 digits", json.loads, "-9223372036854775808")
show("loads neg 19 digits over", json.loads, "-9223372036854775809")
show("loads float forms", json.loads, "[0.0, -0.0, 1e2, 1E-2, 0.1e1, 123456789.123456789e-5]")
show("loads string escapes", json.loads, '"\\" \\\\ \\/ \\b \\f \\n \\r \\t \\u00e9 \\ud83d\\ude00"')
show("loads whitespace", json.loads, ' \t\r\n[ 1 , 2 ] \t\r\n')
show("loads bad whitespace", json.loads, "\x0b[1]")
show("loads nested", json.loads, '{"a": {"b": {"c": [1, [2, [3, {"d": null}]]]}}}')
show("loads key memo equal", lambda: [list(d) for d in json.loads('[{"a": 1}, {"a": 2}]')])
show("loads huge", lambda: len(json.loads("[" + ",".join(["0"] * 5000) + "]")))

# dumps wording
show("dumps nan", json.dumps, float("nan"), allow_nan=False)
show("dumps inf", json.dumps, [float("inf")], allow_nan=False)
show("dumps -inf", json.dumps, float("-inf"), allow_nan=False)
show("dumps key", json.dumps, {(1,): 1})
show("dumps set", json.dumps, {1})
show("dumps bytes", json.dumps, b"x")
show("dumps object", json.dumps, object())
show("dumps indent neg", json.dumps, [1, 2], indent=-1)
show("dumps indent huge", json.dumps, [1], indent=10)
show("dumps separators", json.dumps, [1, 2], separators=(",", ":"))
show("dumps separators bad", json.dumps, [1, 2], separators=(1, 2))
show("dumps separators len", json.dumps, [1, 2], separators=(",",))
show("dumps default str", json.dumps, object, default=lambda o: o.__name__)
show("dumps cls", json.dumps, [1], cls=json.JSONEncoder, indent=1)
