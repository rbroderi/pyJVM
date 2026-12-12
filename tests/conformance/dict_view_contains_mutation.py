# Membership on dict views when an __eq__ mutates the dict (Q1b T14). CPython's dictitems_contains looks the key up, holds
# the value, then compares it with the tuple's second item; dictkeys_contains is a dict lookup. Neither iterates, so a
# mutation inside __eq__ never raises "dictionary changed size during iteration" (test_dict's
# test_dictitems_contains_use_after_free). Values views iterate (no __contains__) and do raise. Also: set-like ops on
# views, dict == dict, list/tuple membership with a mutating __eq__, and lookups while another thread resizes the dict.
import threading


def show(label, f):
    try:
        print(label, '->', ascii(f()))
    except BaseException as e:
        print(label, '!!', type(e).__name__)   # the type only: unhashable texts differ between 3.13 and 3.14


# 1. test_dictitems_contains_use_after_free
class Clear:
    def __eq__(self, other):
        d.clear()
        return NotImplemented
    __hash__ = object.__hash__


class Grow:
    def __eq__(self, other):
        d[len(d) + 100] = 1
        return NotImplemented
    __hash__ = object.__hash__


class GrowTrue:
    def __eq__(self, other):
        d[len(d) + 100] = 1
        return True
    __hash__ = object.__hash__


d = {0: set()}
show('items in, eq clears', lambda: (0, Clear()) in d.items())
print(' after', d)
d = {0: set(), 1: set()}
show('items in, eq grows', lambda: (1, Grow()) in d.items())
print(' after', len(d))
d = {0: set()}
show('items in, eq grows, True', lambda: (0, GrowTrue()) in d.items())
d = {0: set()}
show('items not in, eq clears', lambda: (0, Clear()) not in d.items())
d = {0: 1}
show('items in, missing key', lambda: (5, Clear()) in d.items())
show('items in, not a tuple', lambda: 0 in d.items())
show('items in, 3-tuple', lambda: (0, 1, 2) in d.items())
show('items in, 1-tuple', lambda: (0,) in d.items())
show('items in, list pair', lambda: [0, 1] in d.items())
show('items in, unhashable key', lambda: ([0], 1) in d.items())


class Pair(tuple):
    pass


show('items in, tuple subclass', lambda: (Pair((0, 1)) in d.items(), Pair((0, 2)) in d.items()))
nan = float('nan')
d = {0: nan, 1: None}
show('items in, identity', lambda: ((0, nan) in d.items(), (0, float('nan')) in d.items(), (1, None) in d.items()))


# 2. keys view: a lookup, the key's __eq__ mutates
class K:
    def __init__(self, v, mode, result=None):
        self.v = v
        self.mode = mode
        self.result = result

    def __hash__(self):
        return hash(self.v)

    def __eq__(self, other):
        if self.mode == 'clear':
            d.clear()
        elif self.mode == 'grow':
            d[len(d) + 100] = 1
        if self.result is not None:
            return self.result
        return isinstance(other, K) and self.v == other.v


d = {K(1, 'none'): 'a'}
show('keys in, eq clears', lambda: K(1, 'clear') in d.keys())
d = {K(1, 'none'): 'a'}
show('keys in, eq grows', lambda: K(1, 'grow') in d.keys())
d = {1: 'a', 2: 'b'}   # int.__eq__(K) is NotImplemented, so the probe's reflected __eq__ runs
show('keys in, eq clears, no match', lambda: K(1, 'clear', False) in d.keys())
print(' after', len(d))
d = {1: 'a', 2: 'b'}
show('keys in, eq grows, no match', lambda: K(1, 'grow', False) in d.keys())
print(' after', len(d))
d = {1: 'a', 2: 'b'}
show('keys in, eq clears, match', lambda: K(1, 'clear', True) in d.keys())
# the same lookup through the dict itself: an insertion by __eq__ keeps the probe's result, no restart
d = {1: 'a', 2: 'b'}
show('dict in, eq grows, no match', lambda: (K(1, 'grow', False) in d, len(d)))
d = {1: 'a', 2: 'b'}
show('dict in, eq grows, match', lambda: (K(1, 'grow', True) in d, len(d)))
d = {1: 'a', 2: 'b'}
show('dict get, eq grows, match', lambda: (d.get(K(1, 'grow', True)), len(d)))
d = {1: 'a', 2: 'b'}
show('dict in, eq clears, match', lambda: (K(1, 'clear', True) in d, len(d)))
d = {1: 'a', 2: 'b'}
show('keys in, plain', lambda: (2 in d.keys(), 3 in d.keys(), 2.0 in d.keys(), True in d.keys()))
show('keys in, unhashable', lambda: [1] in d.keys())


# 3. values view: iterates, so a size change raises (as CPython)
d = {0: 1, 1: 2}
show('values in, eq clears', lambda: Clear() in d.values())
d = {0: 1, 1: 2}
show('values in, eq grows', lambda: Grow() in d.values())
d = {0: 1}
show('values in, eq grows, True', lambda: GrowTrue() in d.values())
d = {0: 1, 1: [2]}
show('values in, plain', lambda: (1 in d.values(), [2] in d.values(), 3 in d.values()))


# 4. set-like ops on views with a mutating __eq__
class V:
    def __init__(self, mode):
        self.mode = mode

    def __hash__(self):
        return hash(1)

    def __eq__(self, other):
        if self.mode == 'clear':
            d.clear()
        else:
            d[len(d) + 100] = 1
        return NotImplemented


for mode in ('clear', 'grow'):
    d = {0: 1}; show('items ' + mode + ' |', lambda: len(d.items() | {(0, V(mode))}))
    d = {0: 1}; show('items ' + mode + ' -', lambda: len(d.items() - {(0, V(mode))}))
    d = {0: 1}; show('items ' + mode + ' ^', lambda: len(d.items() ^ {(0, V(mode))}))
    d = {0: 1}; show('items ' + mode + ' ==', lambda: d.items() == {(0, V(mode))})
    d = {0: 1}; show('items ' + mode + ' <=', lambda: d.items() <= {(0, V(mode))})
    d = {0: 1}; show('items ' + mode + ' >=', lambda: d.items() >= {(0, V(mode))})
    d = {K(1, 'none'): 1}; show('keys ' + mode + ' &', lambda: len(d.keys() & {K(1, mode)}))
    d = {K(1, 'none'): 1}; show('keys ' + mode + ' -', lambda: len(d.keys() - {K(1, mode)}))


# 5. dict == dict, a value's __eq__ mutates
class E:
    def __init__(self, mode):
        self.mode = mode

    def __eq__(self, other):
        if self.mode == 'clear':
            d.clear()
        else:
            d[len(d) + 100] = 1
        return NotImplemented
    __hash__ = object.__hash__


d = {0: E('clear'), 1: 2}
show('dict == , eq clears', lambda: d == {0: 1, 1: 2})
d = {0: E('grow'), 1: 2}
show('dict == , eq grows', lambda: d == {0: 1, 1: 2})


# 6. list / tuple membership, __eq__ mutates the list
class L:
    def __init__(self, mode):
        self.mode = mode

    def __eq__(self, other):
        if self.mode == 'clear':
            lst.clear()
        elif self.mode == 'pop':
            if lst:
                lst.pop()
        else:
            lst.append(0)
        return False
    __hash__ = object.__hash__


lst = [1, 2, 3]
show('list in, eq clears', lambda: L('clear') in lst)
lst = [1, 2, 3, 4]
show('list in, eq pops', lambda: (L('pop') in lst, lst))
lst = [1, 2, 3]
show('list in, eq grows a copy', lambda: (L('grow') in lst[:], len(lst)))
lst = [1, 2, 3]
show('tuple in, eq clears the list', lambda: (L('clear') in (1, 2, 3), lst))


# 7. lookups on the views while another thread resizes the dict: no errors, the stable keys always found
d = {i: i for i in range(50)}
stop = threading.Event()
errors = []


def churn():
    n = 0
    while not stop.is_set():
        d[1000 + n % 64] = n
        d.pop(1000 + (n + 32) % 64, None)
        n += 1


t = threading.Thread(target=churn)
t.start()
try:
    found = 0
    for r in range(2000):
        k = r % 50
        try:
            if (k, k) in d.items() and k in d.keys():
                found += 1
        except BaseException as e:
            errors.append(type(e).__name__)
finally:
    stop.set()
    t.join()
print('threads: found', found, 'errors', sorted(set(errors)))
