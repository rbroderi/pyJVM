# SPDX-License-Identifier: GPL-3.0-or-later
# cmath special values: every function on the 49 combinations of the seven special values (-inf, a negative number, -0.0, 0.0, a
# positive number, +inf, nan) for the real and the imaginary part; rect over the 49 (r, phi) pairs; log with a base; isclose over
# a table of infinities and NaNs. Signed zeros and the sign of a NaN are compared as text (never with ==); an errno result
# (EDOM, ERANGE of the C code) shows as the exception class and text. Checked against the lane's CPython.
import cmath
import math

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


def run(name, *args, **kw):
    try:
        return fmt(getattr(cmath, name)(*args, **kw))
    except Exception as e:
        return "%s: %s" % (type(e).__name__, e)


SPECIAL = [-INF, -1.5, -0.0, 0.0, 1.5, INF, NAN]
UNARY = ["acos", "acosh", "asin", "asinh", "atan", "atanh", "cos", "cosh", "exp", "log", "log10", "sin", "sinh", "sqrt", "tan", "tanh",
         "phase", "polar", "isfinite", "isnan", "isinf"]

for name in UNARY:
    print("--", name)
    for re in SPECIAL:
        print(name, part(re), " ".join(run(name, complex(re, im)) for im in SPECIAL))

print("-- rect")
for r in SPECIAL:
    print("rect", part(r), " ".join(run("rect", r, phi) for phi in SPECIAL))

print("-- log base")
BASES = [complex(2, 0), 1j, 0j, complex(INF, NAN), complex(NAN, 0), complex(-INF, 1), 1]


def log_base(z, b):
    r = run("log", z, b)
    # The division of the two logarithms computes a NaN from NaN operands (a*ratio - b with both NaN): which sign it has depends on the
    # machine code (the Windows and the Linux builds of CPython differ, and the JIT's differs again), so the sign of a NaN is not compared.
    return r.replace("-nan", "nan")


for b in BASES:
    for re in SPECIAL:
        print("log", repr(b), part(re), " ".join(log_base(complex(re, im), b) for im in SPECIAL))

print("-- isclose")
VALS = [complex(r, i) for r in (INF, -INF, NAN, 0.0, 1.5) for i in (INF, -INF, NAN, 0.0, 1.5)]
for a in VALS:
    print("isclose", fmt(a), " ".join(("T" if cmath.isclose(a, b) else "F") + ("T" if cmath.isclose(a, b, abs_tol=INF) else "F")
                                      + ("T" if cmath.isclose(a, b, rel_tol=INF) else "F") for b in VALS))

print("-- tolerances")
for tol in SPECIAL:
    print("tol", part(tol), run("isclose", 1, 2, rel_tol=tol), run("isclose", 1, 2, abs_tol=tol), run("isclose", INF, INF, rel_tol=tol),
          run("isclose", complex(INF, 0), complex(INF, 1), abs_tol=tol))

print("-- near the limits")
for re in (1.0, -1.0):
    for im in (0.0, -0.0, 1e-200, -1e-200, 1e-170, 1e-150):
        z = complex(re, im)
        print("atanh", repr(z), run("atanh", z), run("atan", complex(-im, re)), run("acosh", z), run("acos", z), run("asin", z), run("asinh", z))
for z in (complex(INF, 1), complex(INF, -1), complex(-INF, 1), complex(-INF, -1), complex(INF, 0.5), complex(-INF, 3), complex(2, INF), complex(2, -INF),
          complex(0, INF), complex(-0.0, -INF)):
    print(repr(z), " ".join(run(n, z) for n in ("exp", "cosh", "sinh", "tanh", "cos", "sin", "tan", "sqrt", "log", "acos", "acosh", "asin", "asinh", "atan", "atanh")))
