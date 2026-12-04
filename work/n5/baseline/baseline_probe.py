# N5 ticket 0 (a): which of the seven iso2022 names fail today, and how. One line per (name, step).
# Runs as a conformance target (CPython prints the working behaviour, pyJVM the failure; the runner shows both).
# No network, no files.
import codecs
import importlib

NAMES = ["iso2022_jp", "iso2022_jp_1", "iso2022_jp_2", "iso2022_jp_2004", "iso2022_jp_3", "iso2022_jp_ext", "iso2022_kr"]


def show(name, step, fn):
    try:
        r = fn()
        print("%s %s: ok %s" % (name, step, type(r).__name__))
    except BaseException as e:
        print("%s %s: %s: %s" % (name, step, type(e).__name__, e))


import _codecs_iso2022

for n in NAMES:
    show(n, "getcodec", lambda: _codecs_iso2022.getcodec(n))
    show(n, "codecs.lookup", lambda: codecs.lookup(n))
    show(n, "encode", lambda: "".encode(n))
    show(n, "import encodings", lambda: importlib.import_module("encodings." + n))
