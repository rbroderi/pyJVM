# SPDX-License-Identifier: GPL-3.0-or-later
"""N3 ticket 14: in-process test runner for the server modules (same output as tools/pyjvm_regrtest.py).

tools/pyjvm_regrtest.py leaves test.support.use_resources at None, which means "every resource enabled", including
`network` (so `requires('network')` passes and test_httplib's HTTPSTest would query www.python.org). Owner rule: the
`network` resource stays OFF. This wrapper sets use_resources before any test module
is imported (regrtest's ALL_RESOURCES minus network, urlfetch and cpu, as ticket 13's wrapper), then hands over to
pyjvm_regrtest.main.

test_socketserver calls test.support.requires("network") once at import time, as a historical guard (its tests use only
loopback: HOST is 'localhost', every bind is (HOST, 0)). With the resource off the whole module would be skipped, so for
that module only a requires("network") call made from the module test.test_socketserver is let through. Nothing else is enabled.
"""
import os
import sys

sys.path.insert(0, os.environ["T14_TOOLS"])
import test.support as support  # noqa: E402

_ALL = ('audio', 'console', 'curses', 'largefile', 'network', 'decimal', 'cpu', 'subprocess', 'urlfetch', 'gui',
        'walltime')   # regrtest's ALL_RESOURCES; same choice as ticket 13's wrapper
support.use_resources = [r for r in _ALL if r not in ("network", "urlfetch", "cpu")]
if "network" in support.use_resources:
    raise SystemExit("reg14: network resource must stay off")
import pyjvm_regrtest  # noqa: E402

if any("test_socketserver" in a for a in sys.argv[1:]):
    _orig = support.requires

    def _requires(resource, msg=None):
        # only the `network` guard written in test_socketserver itself; every other caller and resource is untouched
        if resource == "network" and sys._getframe(1).f_globals.get("__name__") == "test.test_socketserver":
            return None
        return _orig(resource, msg)

    support.requires = _requires

# pyJVM lane only: tests recorded as hangs (a class run that never ends loses every result of the class) are listed in
# deselect14.txt next to this file, one "Class.method" per line; they are reported as `RESULT ... deselected-hang` and
# were run alone, under a short timeout, to confirm the hang. CPython runs everything.
if sys.implementation.name == "pyjvm":
    import unittest
    _file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "deselect14.txt") if "__file__" in globals() else ""
    _file = os.environ.get("T14_DESELECT_FILE", _file)
    _desel = set()
    if _file and os.path.exists(_file):
        with open(_file) as f:
            _desel = set(l.strip() for l in f if l.strip() and not l.startswith("#"))
    _orig_names = unittest.TestLoader.getTestCaseNames

    def _names(self, cls):
        out = []
        for n in _orig_names(self, cls):
            if (cls.__name__ + "." + n) in _desel:
                print("RESULT %s.%s.%s deselected-hang" % (cls.__module__, cls.__name__, n))
                continue
            out.append(n)
        return out
    unittest.TestLoader.getTestCaseNames = _names

sys.exit(pyjvm_regrtest.main(sys.argv[1:]))
