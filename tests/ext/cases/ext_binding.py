# SPDX-License-Identifier: GPL-3.0-or-later
# D7, binding (Q2 E4): direct-path functions bind their arguments with the wording of a Python function of the same
# parameters, binding before conversion and conversion left to right. Run by tests/test_ext_direct.py through the
# conformance runner (--ext-path the fixture, --twin-path tests/ext/twins).
import pyjvm_abifix as m


def show(label, f, *a, **k):
    try:
        r = f(*a, **k)
        out = "ok %s %r" % (type(r).__name__, r)
    except Exception as e:
        out = "raise %s: %s" % (type(e).__name__, e)
    print(label, out)


show("greet missing", m.greet)
show("greet two positional", m.greet, "a", True)
show("greet three positional", m.greet, "a", True, 1)
show("greet unknown keyword", m.greet, "a", shout=True)
show("greet duplicate", m.greet, "a", name="b")
show("greet by keyword", m.greet, name="kw", loud=True)
show("greet keyword only missing name", m.greet, loud=True)
show("greet binding before conversion", m.greet, 5, nope=1)
show("greet two bad", m.greet, 5, loud=5)
show("nothing one", m.nothing, 1)
show("nothing keyword", m.nothing, x=1)
show("echo_i64 none", m.echo_i64)
show("echo_i64 two", m.echo_i64, 1, 2)
show("echo_i64 keyword", m.echo_i64, x=5)
show("echo_i64 wrong keyword", m.echo_i64, y=5)
show("echo_i64 both", m.echo_i64, 1, x=2)
show("scale missing k", m.scale, [1.0])
show("scale missing both", m.scale)
show("scale keywords", m.scale, k=2.0, xs=[1.0])
show("scale bad both", m.scale, "xs", "k")
show("fail missing", m.fail)
show("mixed five", m.mixed, 1, 2, 3.0, "d", None)
show("mixed seven", m.mixed, 1, 2, 3.0, "d", None, [], 7)
show("mixed missing three", m.mixed, 1, 2, 3.0)
show("mixed bad a and b", m.mixed, "a", "b", 3.0, "d", None, [])
show("mixed bad c then d", m.mixed, 1, 2, "c", 4, None, [])
show("echo_opt_str missing", m.echo_opt_str)
show("widen_unsigned keywords", m.widen_unsigned, c=1, b=2, a=3)
show("widen_unsigned two", m.widen_unsigned, 1, 2)
