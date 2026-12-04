import collections
import operator
import urllib.parse


def show(label, fn):
    try:
        print(label, repr(fn()))
    except Exception as e:
        print(label, "raises", type(e).__name__, e)


class Q(dict):
    def __missing__(self, k):
        return 'm%d' % k


class Plain(dict):
    pass


q = Q()
show("q[3]", lambda: q[3])
show("bound", lambda: q.__getitem__(3))
show("map", lambda: list(map(q.__getitem__, [1, 2])))
show("dict.__getitem__", lambda: dict.__getitem__(q, 3))
show("Q.__getitem__", lambda: Q.__getitem__(q, 3))
show("operator", lambda: operator.getitem(q, 3))
show("get", lambda: q.get(3))
show("defaultdict", lambda: collections.defaultdict(int).__getitem__(3))
show("quote", lambda: urllib.parse.quote('a b/cé'))
q2 = Q({1: 'one'})
show("present", lambda: q2.__getitem__(1))
p = Plain()
show("plain missing", lambda: p.__getitem__(3))
show("no args", lambda: q.__getitem__())
show("two args", lambda: q.__getitem__(1, 2))
show("keyword", lambda: q.__getitem__(key=1))
show("keyword+pos", lambda: q.__getitem__(1, key=2))
show("counter",lambda: collections.Counter('ab').__getitem__('z'))
