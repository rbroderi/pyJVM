# SPDX-License-Identifier: GPL-3.0-or-later
# cmath errors: ValueError "math domain error" and OverflowError "math range error" exactly where the C code sets errno
# (EDOM / ERANGE), log's errno being the base's, the TypeError texts of the argument count, keyword and conversion checks
# (their wording differs between 3.13/3.14 and 3.15, so each lane prints its own), isclose's keyword-only tolerances, the
# DeprecationWarning of a strict complex subclass. Checked against the lane's CPython.
import cmath
import math
import warnings

INF = math.inf
NAN = math.nan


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


def show(label, name, *args, **kw):
    try:
        print(label, "->", fmt(getattr(cmath, name)(*args, **kw)))
    except BaseException as e:
        print(label, "!!", type(e).__name__, e)


print("names", sorted(n for n in dir(cmath) if not n.startswith("_")))
print("name", cmath.__name__, repr(cmath.__doc__))

print("-- errno results")
show("sqrt 0", "sqrt", 0)
show("log 0", "log", 0)
show("log -0", "log", complex(-0.0, 0.0))
show("log10 0", "log10", 0j)
show("log1 base 1", "log", 1, 1)
show("log base 0", "log", 2, 0)
show("log 0 base 2", "log", 0, 2)
show("log 0 base 1", "log", 0, 1)
show("log 0 base 0", "log", 0, 0)
show("log 0 base e", "log", 0, math.e)
show("log 0 base infj", "log", 0, complex(0, INF))
show("log inf base 0", "log", INF, 0)
show("log2 base -1", "log", 2, -1)
show("atanh 1", "atanh", 1)
show("atanh -1", "atanh", -1)
show("atanh 1 tiny", "atanh", complex(1, 1e-200))
show("atanh -1 -0", "atanh", complex(-1, -0.0))
show("atan 1j", "atan", 1j)
show("atan -1j", "atan", -1j)
show("atan 1j+-0", "atan", complex(-0.0, 1))
show("asin 2", "asin", 2)
show("acos 2", "acos", 2)
show("acosh 0.5", "acosh", 0.5)
show("exp 710", "exp", 710)
show("exp 1000+1j", "exp", complex(1000, 1))
show("exp -1000", "exp", -1000)
show("exp 709+1j", "exp", complex(709, 1))
show("exp inf+1j", "exp", complex(INF, 1))
show("exp -inf+1j", "exp", complex(-INF, 1))
show("exp 1+infj", "exp", complex(1, INF))
show("exp inf+infj", "exp", complex(INF, INF))
show("exp -inf+infj", "exp", complex(-INF, INF))
show("exp nan+infj", "exp", complex(NAN, INF))
show("cosh 1000", "cosh", 1000)
show("cosh 1000+1j", "cosh", complex(1000, 1))
show("cosh 1+infj", "cosh", complex(1, INF))
show("cosh nan+infj", "cosh", complex(NAN, INF))
show("sinh 1000+1j", "sinh", complex(1000, 1))
show("sinh 1+infj", "sinh", complex(1, INF))
show("sinh inf+0j", "sinh", complex(INF, 0))
show("cos 1+infj", "cos", complex(1, INF))
show("cos inf+1j", "cos", complex(INF, 1))
show("cos inf+infj", "cos", complex(INF, INF))
show("sin inf+1j", "sin", complex(INF, 1))
show("sin 1000j", "sin", 1000j)
show("sin 800j", "sin", 800j)
show("tan inf+1j", "tan", complex(INF, 1))
show("tan 1+infj", "tan", complex(1, INF))
show("tanh 1+infj", "tanh", complex(1, INF))
show("tanh inf+1j", "tanh", complex(INF, 1))
show("tanh 800+1j", "tanh", complex(800, 1))
show("tanh nan+infj", "tanh", complex(NAN, INF))
show("polar 1e308 1e308", "polar", complex(1e308, 1e308))
show("polar max", "polar", complex(1.7976931348623157e308, 1.7976931348623157e308))
show("polar inf nan", "polar", complex(INF, NAN))
show("polar nan 1", "polar", complex(NAN, 1))
show("phase 0", "phase", 0)
show("rect 1 inf", "rect", 1, INF)
show("rect 0 inf", "rect", 0, INF)
show("rect nan inf", "rect", NAN, INF)
show("rect inf inf", "rect", INF, INF)
show("rect -1 -inf", "rect", -1, -INF)
show("rect inf 0", "rect", INF, 0.0)
show("rect inf 1", "rect", INF, 1.0)
show("rect -inf 1", "rect", -INF, 1.0)
show("rect 1e308 1", "rect", 1e308, 1)
show("rect -0 0", "rect", -0.0, 0.0)

print("-- argument count and keywords")
for name in ("acos", "acosh", "asin", "asinh", "atan", "atanh", "cos", "cosh", "exp", "isfinite", "isinf", "isnan", "log10", "phase", "polar",
             "sin", "sinh", "sqrt", "tan", "tanh"):
    show(name + " ()", name)
    show(name + " (1, 2)", name, 1, 2)
    show(name + " (z=1)", name, z=1)
    show(name + " (1, z=1)", name, 1, z=1)
show("log ()", "log")
show("log (1,2,3)", "log", 1, 2, 3)
show("log (z=1)", "log", z=1)
show("log (1, base=2)", "log", 1, base=2)
show("log (1, None)", "log", 1, None)
show("rect ()", "rect")
show("rect (1)", "rect", 1)
show("rect (1,2,3)", "rect", 1, 2, 3)
show("rect (r=1, phi=2)", "rect", r=1, phi=2)
show("rect (1, 2, phi=2)", "rect", 1, 2, phi=2)
show("isclose ()", "isclose")
show("isclose (1)", "isclose", 1)
show("isclose (b=1)", "isclose", b=1)
show("isclose (a=1)", "isclose", a=1)
show("isclose (1, a=1)", "isclose", 1, a=1)
show("isclose (1, 1, a=1)", "isclose", 1, 1, a=1)
show("isclose (1, a=1, b=1)", "isclose", 1, a=1, b=1)
show("isclose (1, 1, 1)", "isclose", 1, 1, 1)
show("isclose (1, 1, 1, 1, 1)", "isclose", 1, 1, 1, 1, 1)
show("isclose (1, 1, 1, foo=1)", "isclose", 1, 1, 1, foo=1)
show("isclose (foo=1)", "isclose", foo=1)
show("isclose (1, foo=1)", "isclose", 1, foo=1)
show("isclose (1, 1, foo=1)", "isclose", 1, 1, foo=1)
show("isclose (1, 1, foo=1, bar=2)", "isclose", 1, 1, foo=1, bar=2)
show("isclose (1, 1, rel_tol=-1)", "isclose", 1, 1, rel_tol=-1)
show("isclose (1, 1, abs_tol=-1)", "isclose", 1, 1, abs_tol=-1)
show("isclose (1, 1, rel_tol=-0.0)", "isclose", 1, 1, rel_tol=-0.0)
show("isclose (1, 2, rel_tol=-1e-300)", "isclose", 1, 2, rel_tol=-1e-300)
show("isclose (1, 1, rel_tol=nan)", "isclose", 1, 1, rel_tol=NAN)
show("isclose (1, 1, rel_tol=None)", "isclose", 1, 1, rel_tol=None)
show("isclose (1, 1, abs_tol='x')", "isclose", 1, 1, abs_tol="x")
show("isclose (1, 1, rel_tol=1j)", "isclose", 1, 1, rel_tol=1j)
show("isclose (1, 1, rel_tol=10**400)", "isclose", 1, 1, rel_tol=10 ** 400)
show("isclose ('a', 'b', rel_tol=-1)", "isclose", "a", "b", rel_tol=-1)
show("isclose (1, 'b', rel_tol='x')", "isclose", 1, "b", rel_tol="x")

print("-- conversion errors")


class Plain:
    pass


class BadComplex:
    def __complex__(self):
        return 5


class ErrComplex:
    def __complex__(self):
        raise KeyError("k")


class BadFloat:
    def __float__(self):
        return "x"


class BadIndex:
    def __index__(self):
        return "x"


class IntFloat:
    def __float__(self):
        return 3


class FloatIndex:
    def __float__(self):
        raise ZeroDivisionError("zd")

    def __index__(self):
        return 4


class MyComplex(complex):
    pass


class RetSub:
    def __complex__(self):
        return MyComplex(1, 2)


class MyFloat(float):
    pass


class RetFloatSub:
    def __float__(self):
        return MyFloat(2.5)


for label, v in [("str", "x"), ("None", None), ("list", []), ("bytes", b"1"), ("tuple", (1, 2)), ("dict", {}), ("Plain", Plain()),
                 ("BadComplex", BadComplex()), ("ErrComplex", ErrComplex()), ("BadFloat", BadFloat()), ("BadIndex", BadIndex()),
                 ("IntFloat", IntFloat()), ("FloatIndex", FloatIndex()), ("huge int", 10 ** 400), ("-huge int", -10 ** 400), ("ellipsis", ...),
                 ("type", int), ("complex type", complex)]:
    for name in ("sqrt", "phase", "isnan", "log10"):
        show(label + " " + name, name, v)
    show(label + " log base", "log", 1, v)
    show(label + " log arg", "log", v, 2)
    show(label + " rect r", "rect", v, 1)
    show(label + " rect phi", "rect", 1, v)
    show(label + " isclose a", "isclose", v, 1)
    show(label + " isclose b", "isclose", 1, v)
    show(label + " isclose tol", "isclose", 1, 1, rel_tol=v)
show("rect complex r", "rect", 1j, 1)
show("rect complex phi", "rect", 1, 1j)
show("rect MyComplex", "rect", MyComplex(1, 2), 1)

print("-- strict subclass results")
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    show("RetSub", "sqrt", RetSub())
    show("RetFloatSub", "sqrt", RetFloatSub())
    show("RetFloatSub rect", "rect", RetFloatSub(), 0)
    for w in caught:
        print("warning", w.category.__name__, w.message)

print("-- qualified type names (3.15 prints module.qualname)")


class Outer:
    class Inner:
        def __complex__(self):
            return 7

    class InnerSub:
        def __complex__(self):
            return MyComplex(1, 2)


class Elsewhere:
    __module__ = "pkg.mod"

    def __complex__(self):
        return 7


class ElsewhereSub:
    __module__ = "pkg.mod"

    def __complex__(self):
        return MyComplex(3, 4)


class Builtinish:
    __module__ = "builtins"

    def __complex__(self):
        return 7


with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    show("nested", "sqrt", Outer.Inner())
    show("nested sub", "sqrt", Outer.InnerSub())
    show("other module", "sqrt", Elsewhere())
    show("other module sub", "sqrt", ElsewhereSub())
    show("builtins module", "sqrt", Builtinish())
    for w in caught:
        print("warning", w.category.__name__, w.message)


class NoneComplex:
    __complex__ = None


class NoneComplexFloat:
    __complex__ = None

    def __float__(self):
        return 2.0


class IntComplex:
    __complex__ = 5


show("__complex__ = None", "sqrt", NoneComplex())
show("__complex__ = None, __float__", "sqrt", NoneComplexFloat())
show("__complex__ = 5", "sqrt", IntComplex())

print("-- classes from an imported module")
import os
import sys
import tempfile

MODULE_SOURCE = '''
class Sub(complex):
    pass


class SubF(float):
    pass


class SubI(int):
    pass


class BadComplex:
    def __complex__(self):
        return 5


class RetSub:
    def __complex__(self):
        return Sub(1, 2)


class BadFloat:
    def __float__(self):
        return "x"


class RetSubF:
    def __float__(self):
        return SubF(2.5)


class BadIndex:
    def __index__(self):
        return "x"


class RetSubI:
    def __index__(self):
        return SubI(3)


class Outer:
    class Inner:
        def __float__(self):
            return "x"


class ModNone:
    __module__ = None

    def __complex__(self):
        return 5

    def __float__(self):
        return "x"

    def __index__(self):
        return "x"


class Mod5:
    __module__ = 5

    def __complex__(self):
        return 5


class Renamed:
    def __float__(self):
        return "x"


Renamed.__qualname__ = "Qual.Renamed"
Renamed.__name__ = "Other"
'''

with tempfile.TemporaryDirectory() as tmp:
    with open(os.path.join(tmp, "g25mod.py"), "w") as fh:
        fh.write(MODULE_SOURCE)
    sys.path.insert(0, tmp)
    try:
        import g25mod
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            for label, v in [("BadComplex", g25mod.BadComplex()), ("RetSub", g25mod.RetSub()), ("BadFloat", g25mod.BadFloat()),
                             ("RetSubF", g25mod.RetSubF()), ("Inner", g25mod.Outer.Inner()), ("ModNone", g25mod.ModNone()),
                             ("Mod5", g25mod.Mod5()), ("Renamed", g25mod.Renamed())]:
                show("g25mod " + label + " sqrt", "sqrt", v)
                show("g25mod " + label + " rect", "rect", v, 1)
            show("g25mod BadIndex", "sqrt", g25mod.BadIndex())
            show("g25mod RetSubI", "sqrt", g25mod.RetSubI())
            show("g25mod ModNone index", "rect", 1, g25mod.ModNone())
            for w in caught:
                print("warning", w.category.__name__, w.message)
    finally:
        sys.path.remove(tmp)
        sys.modules.pop("g25mod", None)

print("-- isclose counts keywords")
show("isclose 4 kw extra", "isclose", 1, 2, rel_tol=1, abs_tol=1, q=1)
show("isclose 7 given", "isclose", 1, 2, 3, 4, 5, 6, a=1)
show("isclose 5 kw", "isclose", 1, 2, rel_tol=1, abs_tol=1, a=1)
