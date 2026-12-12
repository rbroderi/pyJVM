# SPDX-License-Identifier: GPL-3.0-or-later
# D7, float rows (Q2 E4): f64 and f32 on the direct path, each accepted kind and each error. Run by
# tests/test_ext_direct.py through the conformance runner (--ext-path the fixture, --twin-path tests/ext/twins).
import math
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


class Idx:
    def __init__(self, v):
        self.v = v

    def __index__(self):
        return self.v


class Flt:
    def __init__(self, v):
        self.v = v

    def __float__(self):
        return self.v


class Both:
    def __float__(self):
        return 0.25

    def __index__(self):
        return 9


class MyFloat(float):
    def __float__(self):
        return 99.0


class MyInt(int):
    pass


VALUES = [("1.5", 1.5), ("-0.0", -0.0), ("inf", math.inf), ("-inf", -math.inf), ("nan", math.nan), ("max", 1.7976931348623157e308),
          ("tiny", 5e-324), ("0.1", 0.1), ("int", 3), ("int-big", 2 ** 53 + 1), ("int-huge", 2 ** 1023), ("int-over", 2 ** 1024),
          ("int-under", -2 ** 1024), ("True", True), ("index", Idx(7)), ("index-big", Idx(2 ** 1024)), ("index-bad", Idx(1.5)),
          ("dunder", Flt(2.5)), ("dunder-bad", Flt("x")), ("dunder-int", Flt(3)), ("both", Both()),
          ("float-subclass", MyFloat(1.25)), ("int-subclass", MyInt(4)), ("str", "1.5"), ("None", None), ("bytes", b""),
          ("list", [1.0]), ("f32-max", 3.4028234663852886e38), ("f32-over", 1e39), ("f32-under", -1e39),
          ("f32-round", 3.4028235677973366e38), ("f32-tiny", 1e-46), ("f32-denormal", 1e-45), ("third", 1 / 3),
          ("int-f32-over", 2 ** 200)]

for name in ("f64", "f32"):
    f = getattr(m, "echo_" + name)
    for label, v in VALUES:
        show("echo_%s %s" % (name, label), f, v)

show("scale", m.scale, [1, 2.5, -3], 2.0)
show("scale k int", m.scale, [1.5], 2)
show("scale k bad", m.scale, [1.5], "2")
show("scale k None", m.scale, [1.5], None)
show("scale k index", m.scale, [1.5], Idx(3))
show("scale empty", m.scale, [], 4.0)
show("scale inf", m.scale, [1e308], 10.0)
