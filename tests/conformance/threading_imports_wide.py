# Many threads released together import a wide set of modules at once: none fails and all see one module object.
# (Q1 T5: importlib's deadlock check iterates another thread's _blocking_on list while that thread removes from it.)
import threading

N = 32
barrier = threading.Barrier(N)
results = []
errors = []
def imp():
    barrier.wait()
    try:
        import collections, heapq, bisect, functools, itertools, queue
        import decimal, fractions, statistics, dataclasses, enum, typing, json, re, string, textwrap
        import tempfile, shutil, glob, fnmatch, random, struct, weakref, copy, pprint, argparse
        results.append((id(collections.OrderedDict), id(queue.Queue), id(decimal.Decimal), id(argparse.ArgumentParser),
                        collections.OrderedDict.__name__))
    except Exception as exc:
        errors.append(repr(exc))
ts = [threading.Thread(target=imp) for _ in range(N)]
for t in ts: t.start()
for t in ts: t.join()
print(errors, len(results), len({r[0] for r in results}), len({r[1] for r in results}), len({r[2] for r in results}),
      len({r[3] for r in results}), results[0][4] if results else None)
