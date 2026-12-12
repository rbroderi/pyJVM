# SPDX-License-Identifier: GPL-3.0-or-later
# D7, vec<T> and opt<T> rows (Q2 E4) on the direct path, each accepted kind and each error, and `mixed` (every
# expansion kind of D6 in one call). Run by tests/test_ext_direct.py through the conformance runner (--ext-path the
# fixture, --twin-path tests/ext/twins).
import pyjvm_abifix as m


def show(label, fn, /, *a, **k):
    try:
        r = fn(*a, **k)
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


class MyValueError(ValueError):
    pass


class BadIndex:
    def __init__(self, exc):
        self.exc = exc

    def __index__(self):
        raise self.exc


class BadFloat:
    def __float__(self):
        raise MyValueError("no float here")


def gen(items):
    for x in items:
        yield x


def broken():
    yield 1
    raise KeyError("mid-iteration")


class Seq:
    def __len__(self):
        return 3

    def __getitem__(self, i):
        if i >= 3:
            raise IndexError(i)
        return i * 10


VEC_INTS = [("empty", []), ("list", [1, 2, 3]), ("tuple", (4, 5)), ("range", range(5)), ("generator", gen([7, 8])),
            ("set", {9}), ("dict", {1: "a", 2: "b"}), ("bools", [True, False]), ("index", [Idx(6), 1]),
            ("getitem", Seq()), ("memoryview", memoryview(b"\x01\x02")), ("extremes", [-2 ** 63, 2 ** 63 - 1]),
            ("item-over", [1, 2 ** 63]), ("item-str", [1, 2, 3, "x"]), ("item-float", [1.0]), ("item-None", [None]),
            ("item-value-error", [1, BadIndex(MyValueError("bad"))]), ("item-runtime-error", [BadIndex(RuntimeError("rt"))]),
            ("item-key-error", [BadIndex(KeyError("k"))]), ("broken-iterator", broken()), ("str", "abc"), ("bytes", b"ab"),
            ("bytearray", bytearray(b"a")), ("int", 5), ("None", None), ("float", 1.5)]
for label, v in VEC_INTS:
    show("echo_vec_i64 " + label, m.echo_vec_i64, v)

VEC_FLOATS = [("empty", []), ("list", [1.5, -0.0, 1e308]), ("ints", [1, 2 ** 60]), ("mixed", (0.5, True, Idx(2))),
              ("generator", gen([0.25])), ("item-over", [1.0, 2 ** 1024]), ("item-str", ["1.0"]),
              ("item-float-error", [1.0, 2.0, BadFloat()]), ("str", "1.0"), ("int", 3), ("None", None)]
for label, v in VEC_FLOATS:
    show("echo_vec_f64 " + label, m.echo_vec_f64, v)

for label, v in (("None", None), ("zero", 0), ("max", 2 ** 63 - 1), ("min", -2 ** 63), ("over", 2 ** 63), ("True", True),
                 ("index", Idx(-4)), ("str", "1"), ("float", 1.0)):
    show("echo_opt_i64 " + label, m.echo_opt_i64, v)

for label, v in (("None", None), ("empty", ""), ("text", "opt \xe9"), ("astral", "\U0001F600"), ("surrogate", "\ud800"),
                 ("int", 1), ("bytes", b"x")):
    show("echo_opt_str " + label, m.echo_opt_str, v)

MIXED = [
    ("basic", (-128, 2 ** 64 - 1, 1.5, "h\xe9llo", b"\x01\xab", [0, 65535])),
    ("absent", (127, 0, 0.1, "", None, ())),
    ("empty-bytes", (0, 1, 1e39, "x", bytearray(b""), range(3))),
    ("f32-neg", (-1, 2 ** 63, -2.5, "\U0001F600", memoryview(b"\xff"), [1])),
    ("a-over", (128, 0, 0.0, "", None, [])),
    ("b-neg", (0, -1, 0.0, "", None, [])),
    ("c-str", (0, 0, "c", "", None, [])),
    ("d-int", (0, 0, 0.0, 4, None, [])),
    ("e-str", (0, 0, 0.0, "", "e", [])),
    ("f-item", (0, 0, 0.0, "", None, [1, 70000])),
    ("f-str", (0, 0, 0.0, "", None, "f")),
    ("left-to-right", ("a", -1, "c", 4, "e", "f")),
]
for label, args in MIXED:
    show("mixed " + label, m.mixed, *args)
show("mixed keywords", m.mixed, f=[3], e=None, d="kw", c=2.0, b=5, a=-5)
