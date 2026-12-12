# SPDX-License-Identifier: GPL-3.0-or-later
# Two extensions in one process (Q2 E5): fastmath (the pyjvm crate) and pyjvm_abifix (hand-written ABI code) each keep
# their own statics, so each raises its own module exception and calls into its own library. Run by
# tests/test_ext_macros.py through the conformance runner with both fixtures on --ext-path.
import fastmath
import pyjvm_abifix


def show(label, f, *a, **k):
    try:
        r = f(*a, **k)
        out = "ok %s %r" % (type(r).__name__, r)
    except Exception as e:
        out = "raise %s: %s" % (type(e).__name__, e)
    print(label, out)


for round_ in range(2):
    show("fastmath checked_div %d" % round_, fastmath.checked_div, 1, 0)
    show("abifix raise_own %d" % round_, pyjvm_abifix.raise_own, "own")
    show("fastmath gcd %d" % round_, fastmath.gcd, 12, 18)
    show("abifix greet %d" % round_, pyjvm_abifix.greet, "pair", loud=True)
    show("abifix scale %d" % round_, pyjvm_abifix.scale, [1.0, 2.5], 2.0)
    show("fastmath mean %d" % round_, fastmath.mean, [1.0, 2.5])

try:
    fastmath.checked_div(1, 0)
except pyjvm_abifix.AbiFixError:
    print("wrong: fastmath raised AbiFixError")
except fastmath.FastMathError as e:
    print("fastmath raised its own", type(e).__name__, e)
try:
    pyjvm_abifix.raise_own("x")
except fastmath.FastMathError:
    print("wrong: abifix raised FastMathError")
except pyjvm_abifix.AbiFixError as e:
    print("abifix raised its own", type(e).__name__, e)
print("distinct", fastmath.FastMathError is not pyjvm_abifix.AbiFixError)
