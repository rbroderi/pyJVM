# SPDX-License-Identifier: GPL-3.0-or-later
# cmath on ordinary arguments: every function over a grid that crosses the thresholds of Modules/cmathmodule.c (large, subnormal, the
# 0.71..1.73 log band, exp's overflow guard), printed to 10 digits (libm differs in the last bits), signed zeros as text; then the
# constants, polar/rect/phase, log with a base, isclose and the argument conversions. Checked against the lane's CPython.
import cmath
import math
import warnings

INF = math.inf


def part(x):
    if x != x:
        return "-nan" if math.copysign(1.0, x) < 0 else "nan"
    if x == INF:
        return "inf"
    if x == -INF:
        return "-inf"
    if x == 0:
        return "-0" if math.copysign(1.0, x) < 0 else "0"
    return "%.10g" % x


def fmt(r):
    if isinstance(r, complex):
        return "(%s %s)" % (part(r.real), part(r.imag))
    if isinstance(r, float):
        return part(r)
    if isinstance(r, tuple):
        return "(" + ", ".join(fmt(x) for x in r) + ")"
    return repr(r)


def run(name, *args, **kw):
    try:
        return fmt(getattr(cmath, name)(*args, **kw))
    except Exception as e:
        return "%s: %s" % (type(e).__name__, e)


UNARY = ["acos", "acosh", "asin", "asinh", "atan", "atanh", "cos", "cosh", "exp", "log", "log10", "sin", "sinh", "sqrt", "tan", "tanh"]

# 0.0/-0.0 give the signed-zero branch cuts; 710 and 700 straddle log(DBL_MAX/4) = 709.08; 1e153/1e154 straddle sqrt(DBL_MAX/4);
# 1e307/1e308 straddle DBL_MAX/4; 1e-310 and 5e-324 are subnormal; 1.2 and 0.9 land hypot inside the log band 0.71..1.73.
REALS = [0.0, -0.0, 0.5, -0.5, 0.9, 1.0, -1.0, 1.2, 2.5, -2.5, 30.0, 700.0, -710.0, 1e-5, 1e153, 1e154, 1e307, -1e308,
         1e-310, 5e-324, 2.2250738585072014e-308]

print("-- grid")
for name in UNARY:
    for re in REALS:
        for im in REALS:
            print(name, part(re), part(im), run(name, complex(re, im)))

print("-- constants")
for n in ("pi", "e", "tau", "inf", "nan", "infj", "nanj"):
    v = getattr(cmath, n)
    print(n, type(v).__name__, fmt(v), repr(v))

print("-- phase polar")
for re in REALS:
    for im in (0.0, -0.0, 1.0, -2.5, 1e308, -1e-310):
        z = complex(re, im)
        print("phase", part(re), part(im), run("phase", z), "polar", run("polar", z))

print("-- rect")
for r in (0.0, -0.0, 1.0, -1.0, 2.5, 1e308, 1e-310, 3):
    for phi in (0.0, -0.0, 0.5, -0.5, 1.0, 3.0, 100.0, 1e22, 1e-300, True):
        print("rect", part(float(r)), repr(phi), run("rect", r, phi))

print("-- log base")
ZS = [complex(2, 0), complex(0.5, 0.5), complex(-3, 1), complex(0, 2), complex(1e200, 1e200), complex(1e-310, 0), complex(1, 0), 10, 0.25, True]
for x in ZS:
    for b in ZS:
        print("log", repr(x), repr(b), run("log", x, b))

print("-- isclose")
PAIRS = [(1, 1), (1, 1 + 1e-10), (1, 1 + 1e-5), (1 + 1j, 1 + 1.000000001j), (1e308 + 1e308j, 1e308 - 1e308j), (0, 1e-12),
         (complex(INF, 0), complex(INF, 0)), (complex(INF, 0), complex(-INF, 0)), (complex(INF, 1), 1),
         (complex(math.nan, 0), complex(math.nan, 0)), (0j, -0j), (1e-320, 0), (3 + 4j, 3 + 4.0000001j)]
for a, b in PAIRS:
    print("isclose", repr(a), repr(b), run("isclose", a, b), run("isclose", a, b, rel_tol=1e-3), run("isclose", a, b, abs_tol=1e-3),
          run("isclose", a, b, rel_tol=0.0), run("isclose", a, b, rel_tol=0.0, abs_tol=0.0), run("isclose", a, b, rel_tol=2.0))
print(run("isclose", a=1, b=1), run("isclose", 1, b=1.0000000001), run("isclose", b=2, a=2.0, rel_tol=0))


class WithComplex:
    def __complex__(self):
        return complex(3, -4)


class WithFloat:
    def __float__(self):
        return 2.5


class WithIndex:
    def __index__(self):
        return 7


class WithBoth:
    def __complex__(self):
        return complex(1, 1)

    def __float__(self):
        return 9.0

    def __index__(self):
        return 9


class MyComplex(complex):
    def __complex__(self):
        return complex(100, 100)


class MyFloat(float):
    def __float__(self):
        return 100.0


class MyInt(int):
    pass


class RetSub:
    def __complex__(self):
        return MyComplex(2, 5)


print("-- conversions")
for label, v in [("complex", complex(3, 4)), ("int", 5), ("bool", True), ("float", 2.25), ("big", 10 ** 20), ("negint", -3),
                 ("withcomplex", WithComplex()), ("withfloat", WithFloat()), ("withindex", WithIndex()), ("withboth", WithBoth()),
                 ("mycomplex", MyComplex(1, 2)), ("myfloat", MyFloat(4.0)), ("myint", MyInt(6))]:
    print(label, run("sqrt", v), run("exp", v), run("phase", v), run("polar", v), run("isfinite", v), run("isnan", v), run("isinf", v),
          run("log", v, 2), run("isclose", v, v))
for label, v in [("float", 2.25), ("int", 5), ("bool", True), ("withfloat", WithFloat()), ("withindex", WithIndex()), ("myfloat", MyFloat(4.0)),
                 ("myint", MyInt(6)), ("big", 10 ** 20)]:
    print(label, run("rect", v, 1.0), run("rect", 2.0, v), run("isclose", 1.0, 1.0, rel_tol=v), run("isclose", 1.0, 1.0, abs_tol=v))
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    print("retsub", run("sqrt", RetSub()))
    print("retsub warnings", [w.category.__name__ for w in caught])
