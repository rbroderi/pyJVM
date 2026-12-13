# SPDX-License-Identifier: GPL-3.0-or-later
"""Import probe of the Phase 4 audit (tools/phase4_audit.py), run by CPython and compiled and run by pyJVM.

usage: phase4_probe.py NAME...

Each NAME is imported with ``importlib.import_module`` and one line is printed:

    IMPORT <name> OK
    IMPORT <name> <ExcType> name=<repr of the exception's name attribute> <one-line text, 200 chars>

A NAME written ``attr:<module>.<attribute>`` (for example ``attr:os.fork``) is not imported as a module: the module part
is imported and the line is

    ATTR <module>.<attribute> <True|False>

An attribute probe whose module cannot be imported prints an IMPORT line for that failure under the attribute's name.
Every failure kind is reported (BaseException), because the probe measures, it does not judge.
"""
import importlib
import sys


def one_line(text):
    return " ".join(str(text).split())[:200]


def failure_line(label, exc):
    return "IMPORT %s %s name=%r %s" % (label, type(exc).__name__, getattr(exc, "name", None), one_line(exc))


def probe_import(name):
    try:
        importlib.import_module(name)
    except BaseException as exc:   # noqa: BLE001 - the audit records every failure kind
        print(failure_line(name, exc))
    else:
        print("IMPORT %s OK" % name)


def probe_attr(dotted):
    module_name, _, attribute = dotted.rpartition(".")
    try:
        module = importlib.import_module(module_name)
    except BaseException as exc:   # noqa: BLE001
        print(failure_line(dotted, exc))
        return
    print("ATTR %s %s" % (dotted, hasattr(module, attribute)))


def main(argv):
    for name in argv:
        if name.startswith("attr:"):
            probe_attr(name[5:])
        else:
            probe_import(name)
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
