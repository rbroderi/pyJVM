# SPDX-License-Identifier: GPL-3.0-or-later
# D7, integer rows (Q2 E4): every integer type of the direct path, each accepted kind and each error. Run by
# tests/test_ext_direct.py through the conformance runner (--ext-path the fixture, --twin-path tests/ext/twins).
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


class IntOnly:
    def __int__(self):
        return 5


class MyInt(int):
    pass


TYPES = [("i8", 8, True), ("i16", 16, True), ("i32", 32, True), ("i64", 64, True), ("isize", 64, True),
         ("u8", 8, False), ("u16", 16, False), ("u32", 32, False), ("u64", 64, False), ("usize", 64, False)]

for name, bits, signed in TYPES:
    f = getattr(m, "echo_" + name)
    lo = -(1 << (bits - 1)) if signed else 0
    hi = (1 << (bits - 1)) - 1 if signed else (1 << bits) - 1
    values = [("min", lo), ("max", hi), ("min-1", lo - 1), ("max+1", hi + 1), ("zero", 0), ("-1", -1), ("one", 1),
              ("True", True), ("False", False), ("index", Idx(hi)), ("index-low", Idx(lo)), ("index-over", Idx(hi + 1)),
              ("index-bad", Idx("x")), ("subclass", MyInt(7)), ("2**70", 2 ** 70), ("-2**70", -2 ** 70),
              ("float", 1.5), ("float-int", 2.0), ("str", "1"), ("None", None), ("int-only", IntOnly()), ("bytes", b"1"),
              ("list", [1])]
    for label, v in values:
        show("echo_%s %s" % (name, label), f, v)

# unsigned narrow arguments are widened by the callee: they must arrive zero-extended
for a, b, c in ((0, 0, 0), (1, 2, 3), (127, 32767, 2 ** 31 - 1), (128, 32768, 2 ** 31), (255, 65535, 2 ** 32 - 1)):
    show("widen_unsigned %d %d %d" % (a, b, c), m.widen_unsigned, a, b, c)
show("widen_unsigned over", m.widen_unsigned, 256, 0, 0)
show("widen_unsigned neg", m.widen_unsigned, 0, -1, 0)

# u64 results above 2**63 - 1 stay positive
show("sum_bytes empty", m.sum_bytes, b"")
show("sum_bytes ff", m.sum_bytes, b"\xff" * 1000)
show("echo_u64 big", m.echo_u64, 2 ** 64 - 2)
show("echo_usize big", m.echo_usize, 2 ** 63 + 5)
