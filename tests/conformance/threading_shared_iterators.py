# Iterators shared by threads, and iterators over containers another thread mutates (Q1b T2). One iterator pulled by
# T threads with for-loops delivers every element exactly once and no thread sees an exception; a container iterated
# while another thread shrinks and regrows it ends the loop or raises RuntimeError, never anything else. On CPython
# every row prints 0 problems. Each section is bounded (fixed element counts, no waiting loops). Q1b T4 added the
# tuple, range, dict, dict items, str, bytes, reversed list and memoryview rows.
import array
import collections
import itertools
import threading

T = 8
N = 100000


def shared(name, make, n=N, rounds=3):
    lost = dup = bad = nerr = 0
    kinds = set()
    for _ in range(rounds):
        it = make(n)
        got = [[] for _ in range(T)]
        errs = []
        bar = threading.Barrier(T)

        def work(i):
            bar.wait()
            try:
                for x in it:
                    got[i].append(x)
            except BaseException as exc:
                errs.append(repr(exc)[:60])

        ts = [threading.Thread(target=work, args=(i,)) for i in range(T)]
        for t in ts: t.start()
        for t in ts: t.join()
        allx = [x for g in got for x in g]
        ok = [x for x in allx if type(x) is int and 0 <= x < n]
        bad += len(allx) - len(ok)
        s = set(ok)
        lost += n - len(s)
        dup += len(ok) - len(s)
        nerr += len(errs)
        kinds.update(errs)
    print('shared %-22s lost=%d dup=%d bad=%d errors=%d %s' % (name, lost, dup, bad, nerr, sorted(kinds)[:2]))


shared('list', lambda n: iter(list(range(n))))
shared('tuple', lambda n: iter(tuple(range(n))))
shared('range', lambda n: iter(range(n)))
shared('map', lambda n: map(int, range(n)))
shared('zip', lambda n: (lambda z: map(lambda t: t[0], z))(zip(range(n), range(n))))
shared('enumerate', lambda n: map(lambda t: t[0], enumerate(range(n))))
shared('filter', lambda n: filter(lambda x: True, range(n)))
shared('array', lambda n: iter(array.array('q', range(n))))
shared('deque', lambda n: iter(collections.deque(range(n))))
shared('set', lambda n: iter(set(range(n))))
shared('dict', lambda n: iter(dict.fromkeys(range(n))))
shared('dict items', lambda n: map(lambda kv: kv[0], iter(dict.fromkeys(range(n)).items())))
shared('str', lambda n: map(ord, iter(''.join(map(chr, range(n))))), n=50000)
shared('bytes', lambda n: iter(bytes(range(256))), n=256)
shared('itertools.count', lambda n: itertools.islice(itertools.count(), n))
shared('itertools.chain', lambda n: itertools.chain(range(n // 2), range(n // 2, n)))
shared('reversed list', lambda n: reversed(list(range(n))))


def shared_bytes_count(name, make, total):
    """bytearray values repeat, so count pulls instead of identities."""
    nerr = 0
    count = 0
    kinds = set()
    for _ in range(3):
        it = make()
        got = [0] * T
        errs = []
        bar = threading.Barrier(T)

        def work(i):
            bar.wait()
            try:
                for x in it:
                    got[i] += 1
            except BaseException as exc:
                errs.append(repr(exc)[:60])

        ts = [threading.Thread(target=work, args=(i,)) for i in range(T)]
        for t in ts: t.start()
        for t in ts: t.join()
        count += sum(got) - total
        nerr += len(errs)
        kinds.update(errs)
    print('shared %-22s count_off=%d errors=%d %s' % (name, count, nerr, sorted(kinds)[:2]))


shared_bytes_count('bytearray', lambda: iter(bytearray(N)), N)
shared_bytes_count('bytes', lambda: iter(bytes(N)), N)
shared_bytes_count('memoryview', lambda: iter(memoryview(bytes(N))), N)


def mutated(name, make, shrink, grow, rounds=2000):
    errs = []
    c = make()
    stop = []

    def mut():
        while not stop:
            shrink(c)
            grow(c)

    def read():
        try:
            for _ in range(rounds):
                try:
                    for x in c:
                        pass
                except RuntimeError:
                    pass
        except BaseException as exc:
            errs.append(repr(exc)[:60])
        finally:
            stop.append(1)

    ts = [threading.Thread(target=mut), threading.Thread(target=read)]
    for t in ts: t.start()
    for t in ts: t.join()
    print('mutated %-21s errors=%d %s' % (name, len(errs), errs[:1]))


mutated('list', lambda: list(range(50)), lambda c: c.pop(), lambda c: c.append(1))
mutated('bytearray', lambda: bytearray(50), lambda c: c.pop(), lambda c: c.append(1))
mutated('set same size', lambda: set(range(50)), lambda c: c.discard(7), lambda c: c.add(7))
mutated('set swap', lambda: set(range(50)), lambda c: c.pop(), lambda c: c.add(len(c) + 1000))
mutated('dict same size', lambda: dict.fromkeys(range(50)), lambda c: c.pop(7, None), lambda c: c.setdefault(7))
mutated('deque', lambda: collections.deque(range(50)), lambda c: c.pop(), lambda c: c.append(1))
mutated('array', lambda: array.array('i', range(50)), lambda c: c.pop(), lambda c: c.append(1))
print('done')
