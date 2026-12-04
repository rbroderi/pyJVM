import sys

# 3.14+ use the pure-Python warnings.warn (the C-accelerated _warnings is not taken), which walks sys._getframe and
# sees native frames; only the 3.13 path (Java _warnings.warn) skips them. See plan section 7.
if sys.version_info >= (3, 14):
    print("skipped: warnings.warn is the Python implementation on 3.14+")
    raise SystemExit(0)

import contextvars
import os
import threading
import warnings

MARK_LINE = open(__file__).read().split("\n").index("# MARKER") + 2
# MARKER
HERE = os.path.basename(__file__)


def emit(level):
    warnings.warn("m%d" % level, UserWarning, stacklevel=level)


def show(label, level, recs):
    out = []
    for r in recs:
        base = os.path.basename(r.filename)
        if base == HERE:
            out.append((r.category.__name__, str(r.message), base, r.lineno - MARK_LINE))
        else:
            out.append((r.category.__name__, str(r.message), base))
    print(label, level, out)


def run_case(label, runner):
    for level in (1, 2, 3):
        with warnings.catch_warnings(record=True) as recs:
            warnings.simplefilter("always")
            runner(level)
        show(label, level, recs)


def direct(level):
    emit(level)


def via_context(level):
    contextvars.Context().run(emit, level)


def via_map(level):
    list(map(emit, [level]))


def via_sorted(level):
    sorted([1], key=lambda x: emit(level))


def via_thread(level):
    t = threading.Thread(target=emit, args=(level,))
    t.start()
    t.join()


run_case("direct", direct)
run_case("context", via_context)
run_case("map", via_map)
run_case("sorted", via_sorted)
run_case("thread", via_thread)

# the registry belongs to the module of the chosen frame
with warnings.catch_warnings(record=True) as recs:
    warnings.simplefilter("default")
    via_context(2)
    via_context(2)
print("registry", len(recs), "__warningregistry__" in globals())
