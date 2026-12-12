# SPDX-License-Identifier: GPL-3.0-or-later
# The fastmath sample (Q2 E5): the functions written with #[pyfunction] in tests/ext/fastmath, on their good paths.
# Run by tests/test_ext_macros.py through the conformance runner (--ext-path the built fixture, --twin-path
# tests/ext/twins), so the output on pyJVM is compared with the twin's on CPython.
import fastmath


def show(label, f, *a, **k):
    try:
        r = f(*a, **k)
        out = "ok %s %r" % (type(r).__name__, r)
    except Exception as e:
        out = "raise %s: %s" % (type(e).__name__, e)
    print(label, out)


# the plan's "From Python" block
show("gcd(12, 18)", fastmath.gcd, 12, 18)
show("crc32(b'hello')", fastmath.crc32, b"hello")

show("gcd negative", fastmath.gcd, -12, 18)
show("gcd both negative", fastmath.gcd, -48, -36)
show("gcd zero", fastmath.gcd, 0, 0)
show("gcd zero right", fastmath.gcd, -7, 0)
show("gcd large", fastmath.gcd, 2**62, 2**40 * 3)
show("gcd bool", fastmath.gcd, True, 4)
show("gcd keywords", fastmath.gcd, b=10, a=4)
show("mean", fastmath.mean, [1.0, 2.0, 4.0])
show("mean ints", fastmath.mean, [1, 2])
show("mean tuple", fastmath.mean, (0.1, 0.2, 0.3))
show("mean generator", fastmath.mean, (x / 4 for x in range(5)))
show("mean empty", fastmath.mean, [])
show("mean strict nonempty", fastmath.mean, [3.5], strict=True)
show("mean strict false", fastmath.mean, [], strict=False)
show("crc32 empty", fastmath.crc32, b"")
show("crc32 bytearray", fastmath.crc32, bytearray(b"The quick brown fox jumps over the lazy dog"))
show("crc32 memoryview", fastmath.crc32, memoryview(b"0123456789" * 100)[3:907])
show("crc32 all bytes", fastmath.crc32, bytes(range(256)))
show("checked_div", fastmath.checked_div, 17, 5)
show("checked_div toward zero", fastmath.checked_div, -17, 5)
show("checked_div negative divisor", fastmath.checked_div, 17, -5)
show("checked_div min", fastmath.checked_div, -2**63, 1)

print("names", sorted(n for n in dir(fastmath) if not n.startswith("_")))
print("FastMathError base", fastmath.FastMathError.__mro__[1].__name__, issubclass(fastmath.FastMathError, ValueError))
