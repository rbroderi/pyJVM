# SPDX-License-Identifier: GPL-3.0-or-later
# D7, bool, str and bytes rows (Q2 E4) on the direct path, each accepted kind and each error; unit and the error rule
# of D5 for a direct function. Run by tests/test_ext_direct.py through the conformance runner (--ext-path the fixture,
# --twin-path tests/ext/twins).
import array
import pyjvm_abifix as m


def show(label, f, *a, **k):
    try:
        r = f(*a, **k)
        out = "ok %s %r" % (type(r).__name__, r)
    except Exception as e:
        out = "raise %s: %s" % (type(e).__name__, e)
        if e.__cause__ is not None:
            out += " | cause %s: %s" % (type(e.__cause__).__name__, e.__cause__)
    print(label, out)


class MyStr(str):
    pass


class MyBytes(bytes):
    pass


class Truthy:
    def __bool__(self):
        return True


for label, v in (("True", True), ("False", False), ("1", 1), ("0", 0), ("None", None), ("str", "x"), ("truthy", Truthy()),
                 ("float", 1.0)):
    show("echo_bool " + label, m.echo_bool, v)

STRS = [("empty", ""), ("ascii", "hello"), ("latin", "h\xe9llo"), ("bmp", "€中"), ("astral", "\U0001F600x"),
        ("nul", "a\x00b"), ("subclass", MyStr("sub")), ("surrogate", "\ud800"), ("surrogate-late", "ab\udfffc"),
        ("bytes", b"x"), ("int", 5), ("None", None)]
for label, v in STRS:
    show("echo_str " + label, m.echo_str, v)
long = "xy\xe9\U0001F600" * 5000
show("echo_str long", lambda v: m.echo_str(v) == v, long)

BYTES = [("empty", b""), ("ascii", b"abc"), ("binary", bytes(range(256))), ("bytearray", bytearray(b"\x00\xff")),
         ("memoryview", memoryview(b"view")), ("subclass", MyBytes(b"sub")), ("array", array.array("B", [1, 2, 250])),
         ("str", "abc"), ("int", 5), ("None", None), ("list", [1, 2])]
for label, v in BYTES:
    show("echo_bytes " + label, m.echo_bytes, v)
    show("sum_bytes " + label, m.sum_bytes, v)

show("greet", m.greet, "World")
show("greet loud", m.greet, "World", loud=True)
show("greet loud false", m.greet, "World", loud=False)
show("greet latin", m.greet, "J\xe9r\xf4me", loud=True)
show("greet empty", m.greet, "")
show("greet subclass", m.greet, MyStr("Sub"))
show("greet name int", m.greet, 5)
show("greet loud int", m.greet, "x", loud=1)
show("greet loud None", m.greet, "x", loud=None)
show("greet surrogate", m.greet, "\udc80")

show("nothing", m.nothing)
show("fail", m.fail, "boom")
show("fail empty", m.fail, "")
show("fail latin", m.fail, "\xe9chec \U0001F600")
show("fail int", m.fail, 3)
try:
    m.fail("caught")
except ValueError as e:
    print("fail args", e.args, type(e) is ValueError)
