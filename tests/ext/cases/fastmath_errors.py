# SPDX-License-Identifier: GPL-3.0-or-later
# The fastmath sample (Q2 E5): conversion errors (table D7), the functions' own errors (PyErr, a module exception made
# by create_exception!) and an io::Error through `?`. Run by tests/test_ext_macros.py through the conformance runner.
import os
import tempfile

import fastmath


def show(label, f, *a, **k):
    try:
        r = f(*a, **k)
        out = "ok %s %r" % (type(r).__name__, r)
    except Exception as e:
        out = "raise %s: %s" % (type(e).__name__, e)
    print(label, out)


def show_os(label, f, *a):
    # the message of an OSError is the system's text, which differs between the OS and Rust's std: not printed
    try:
        r = f(*a)
        out = "ok %s %r" % (type(r).__name__, r)
    except OSError as e:
        out = "raise %s errno=%s filename=%r args=%d" % (type(e).__name__, e.errno, e.filename, len(e.args))
    except Exception as e:
        out = "raise %s: %s" % (type(e).__name__, e)
    print(label, out)


# the plan's "From Python" block
show("mean([], strict=True)", fastmath.mean, [], strict=True)
show("gcd('a', 1)", fastmath.gcd, "a", 1)
show("gcd(2**70, 1)", fastmath.gcd, 2**70, 1)

show("gcd float", fastmath.gcd, 1.5, 1)
show("gcd too small", fastmath.gcd, -2**63 - 1, 1)
show("gcd missing", fastmath.gcd, 1)
show("gcd three", fastmath.gcd, 1, 2, 3)
show("gcd unknown keyword", fastmath.gcd, 1, c=2)
show("mean strict positional", fastmath.mean, [], True)
show("mean strict int", fastmath.mean, [], strict=1)
show("mean str", fastmath.mean, "abc")
show("mean bad item", fastmath.mean, [1.0, "x"])
show("mean not iterable", fastmath.mean, 5)
show("crc32 str", fastmath.crc32, "hello")
show("crc32 list", fastmath.crc32, [1, 2])
show("checked_div zero", fastmath.checked_div, 1, 0)
show("checked_div overflow", fastmath.checked_div, -2**63, -1)

try:
    fastmath.checked_div(5, 0)
except fastmath.FastMathError as e:
    print("caught FastMathError", type(e).__name__, isinstance(e, ValueError), e.args)
try:
    fastmath.mean([], strict=True)
except ValueError as e:
    print("caught ValueError", type(e).__name__, e.args)

folder = tempfile.mkdtemp()
try:
    path = os.path.join(folder, "five.bin")
    with open(path, "wb") as f:
        f.write(b"12345")
    show_os("read_len file", fastmath.read_len, path)
    show_os("read_len missing", fastmath.read_len, os.path.join(folder, "missing.bin"))
    show_os("read_len below a file", fastmath.read_len, os.path.join(path, "x"))
    show_os("read_len not str", fastmath.read_len, b"five.bin")
    os.remove(path)
finally:
    os.rmdir(folder)
