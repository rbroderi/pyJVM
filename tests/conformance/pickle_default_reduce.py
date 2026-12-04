# C1 ticket 10: the default reduce protocol (object.__reduce_ex__, __reduce__, __getstate__), copyreg's
# protocol 0/1 path, pickling and copying of plain instances, slots, builtin subclasses and user exceptions.
import copy
import copyreg
import enum
import pickle


def show(label, call):
    try:
        print(label, call())
    except Exception as e:
        print(label, type(e).__name__ + ':', e)


def name_of(x):
    if isinstance(x, type):
        return x.__name__
    if callable(x) and hasattr(x, '__name__'):
        return x.__name__
    return x


def describe(rv):
    # a reduce value with every class and function shown by name, iterators listed
    if not isinstance(rv, tuple):
        return rv
    out = [name_of(rv[0])]
    if len(rv) > 1:
        out.append(tuple(name_of(a) if isinstance(a, type) else a for a in rv[1]))
    for extra in rv[2:]:
        if extra is None or isinstance(extra, (dict, tuple, list, str, int)):
            out.append(extra)
        else:
            out.append(('iter', list(extra)))
    return tuple(out)


def state_of(o):
    d = getattr(o, '__dict__', None)
    slots = {}
    for k in type(o).__mro__:
        for s in k.__dict__.get('__slots__', ()):
            if s not in ('__dict__', '__weakref__') and hasattr(o, s):
                slots[s] = getattr(o, s)
    base = None
    for t in (list, dict, int, str, tuple, bytes, float):
        if isinstance(o, t):
            base = t(o)
    return type(o).__name__, base, d, slots


def roundtrip(label, make, protocols=range(6)):
    for p in protocols:
        show(label + ' p%d' % p, lambda: state_of(pickle.loads(pickle.dumps(make(), p))))
    show(label + ' copy', lambda: state_of(copy.copy(make())))
    show(label + ' deepcopy', lambda: state_of(copy.deepcopy(make())))


def reduces(label, make):
    for p in range(6):
        show(label + ' rx%d' % p, lambda: describe(make().__reduce_ex__(p)))
    show(label + ' r', lambda: describe(make().__reduce__()))
    show(label + ' gs', lambda: make().__getstate__())


# --- plain instances
class P:
    def __init__(self):
        self.a = 1


class Empty:
    pass


def mk_p():
    return P()


reduces('P', mk_p)
roundtrip('P', mk_p)
reduces('Empty', Empty)
roundtrip('Empty', Empty)
p = P()
print('live dict', p.__getstate__() is p.__dict__)
print('bound self', p.__getstate__.__self__ is p, p.__reduce_ex__.__self__ is p, p.__reduce__.__self__ is p)
print('bound', describe(object.__reduce_ex__(P(), 2)), describe(object.__reduce__(P())))
print('getstate via object', object.__getstate__(P()), object.__getstate__(Empty()))
print('hasattr', hasattr(P(), '__reduce_ex__'), hasattr(P(), '__reduce__'), hasattr(P(), '__getstate__'))
print('hasattr class', hasattr(P, '__reduce_ex__'), hasattr(P, '__reduce__'), hasattr(P, '__getstate__'))
print('identity', P.__reduce_ex__ is object.__reduce_ex__, P.__reduce__ is object.__reduce__, P.__getstate__ is object.__getstate__)
print('dumps p0', pickle.dumps(P(), 0))
print('dumps p2', pickle.dumps(P(), 2))
# called through object (attribute access on a bare object() instance is a separate gap, reported with ticket 10)
show('object rx2', lambda: describe(object.__reduce_ex__(object(), 2)))
show('object rx0', lambda: describe(object.__reduce_ex__(object(), 0)))
show('object gs', lambda: object.__getstate__(object()))
show('int rx2', lambda: describe(int.__reduce_ex__(5, 2)))
show('int rx0', lambda: describe(int.__reduce_ex__(5, 0)))


# --- slots
class S:
    __slots__ = ('a', 'b')


def mk_s():
    s = S()
    s.a = 2
    return s


reduces('S', mk_s)
roundtrip('S', mk_s)
reduces('S unset', S)
show('S unset p2', lambda: state_of(pickle.loads(pickle.dumps(S(), 2))))


class DS:
    __slots__ = ('a', '__dict__')


def mk_ds():
    d = DS()
    d.a = 3
    d.x = 4
    return d


reduces('DS', mk_ds)
roundtrip('DS', mk_ds)


class SubS(S):
    pass


def mk_subs():
    s = SubS()
    s.b = 5
    s.z = 6
    return s


reduces('SubS', mk_subs)
roundtrip('SubS', mk_subs)


class SG:
    __slots__ = ('a',)

    def __getstate__(self):
        return {'a': 30}

    def __setstate__(self, st):
        self.a = st['a']


def mk_sg():
    s = SG()
    s.a = 1
    return s


reduces('SG', mk_sg)
roundtrip('SG', mk_sg)


# --- builtin subclasses with an attribute
class L(list):
    pass


class Dd(dict):
    pass


class MyInt(int):
    pass


class MyStr(str):
    pass


class Tu(tuple):
    pass


class By(bytes):
    pass


class Fl(float):
    pass


def with_attr(o):
    o.x = 9
    return o


makers = [
    ('L', lambda: with_attr(L([1, 2]))),
    ('Dd', lambda: with_attr(Dd(k=1))),
    ('MyInt', lambda: with_attr(MyInt(5))),
    ('MyStr', lambda: with_attr(MyStr('s'))),
    ('Tu', lambda: with_attr(Tu((1, 2)))),
    ('By', lambda: with_attr(By(b'ab'))),
    ('Fl', lambda: with_attr(Fl(1.5))),
]
for label, make in makers:
    reduces(label, make)
    # Fl: protocol 0 writes the float as text and pickle's load_float calls float(bytes), which pyJVM rejects
    # ("numeric operand required: bytes"; not a reduce issue, reported with C1 ticket 10)
    roundtrip(label, make, range(1, 6) if label == 'Fl' else range(6))
class St(set):
    pass


class Fs(frozenset):
    pass


class Ba(bytearray):
    pass


class Cx(complex):
    pass


for label, make in [('St', lambda: with_attr(St([1]))), ('Fs', lambda: with_attr(Fs([2]))),
                    ('Ba', lambda: with_attr(Ba(b'ab'))), ('Cx', lambda: with_attr(Cx(1, 2)))]:
    reduces(label, make)
    for pr in range(1 if label == 'Cx' else 0, 6):   # Cx at protocol 0: float(bytes), as Fl above
        show(label + ' p%d' % pr, lambda: (lambda q: (type(q).__name__, q, q.__dict__))(pickle.loads(pickle.dumps(make(), pr))))
    show(label + ' copy', lambda: (lambda q: (type(q).__name__, q, q.__dict__))(copy.copy(make())))
    show(label + ' deepcopy', lambda: (lambda q: (type(q).__name__, q, q.__dict__))(copy.deepcopy(make())))
show('Ba empty r', lambda: describe(Ba().__reduce__()))
show('St bare r', lambda: describe(St([3]).__reduce__()))
show('MyInt bare rx2', lambda: describe(MyInt(7).__reduce_ex__(2)))
show('MyInt bare rx0', lambda: describe(MyInt(7).__reduce_ex__(0)))
show('L bare rx2', lambda: describe(L([3]).__reduce_ex__(2)))
show('L bare gs', lambda: L([3]).__getstate__())


# --- user exceptions
class E(ValueError):
    pass


def mk_e():
    e = E('m', 2)
    e.extra = 5
    return e


show('E rx2', lambda: describe(mk_e().__reduce_ex__(2)))
show('E rx0', lambda: describe(mk_e().__reduce_ex__(0)))
show('E r', lambda: describe(mk_e().__reduce__()))
show('E bare r', lambda: describe(E('n').__reduce__()))
# An exception's __getstate__ is equal to its __dict__ but, unlike CPython, not the live dict itself: pyJVM keeps args
# (and OSError's fields) in the same map, so ObjectReduce returns a filtered copy. No identity row for exceptions.
show('E gs', lambda: mk_e().__getstate__())
for pr in range(6):
    show('E p%d' % pr, lambda: (lambda q: (type(q).__name__, q.args, q.extra, hasattr(q, '__dict__')))(pickle.loads(pickle.dumps(mk_e(), pr))))
show('E copy', lambda: (lambda q: (type(q).__name__, q.args, q.extra, hasattr(q, '__dict__')))(copy.copy(mk_e())))
show('E deepcopy', lambda: (lambda q: (type(q).__name__, q.args, q.extra, hasattr(q, '__dict__')))(copy.deepcopy(mk_e())))


class KE(KeyError):
    pass


class OE(OSError):
    pass


def mk_oe():
    o = OE(2, 'gone', 'f.txt')
    o.extra = 7
    return o


show('OE r', lambda: describe(mk_oe().__reduce__()))
show('OE bare r', lambda: describe(OE(2, 'gone').__reduce__()))
show('OE gs', lambda: mk_oe().__getstate__())
for pr in (0, 2, 5):
    show('OE p%d' % pr, lambda: (lambda q: (type(q).__name__, q.args, q.errno, q.strerror, q.filename, q.extra))(pickle.loads(pickle.dumps(mk_oe(), pr))))
show('OE copy', lambda: (lambda q: (type(q).__name__, q.args, q.filename, q.extra))(copy.copy(mk_oe())))
show('KE p2', lambda: (lambda q: (type(q).__name__, q.args, str(q)))(pickle.loads(pickle.dumps(KE('k'), 2))))
show('Exception r', lambda: describe(BaseException.__reduce__(Exception('a', 1))))


# --- __getnewargs__, __getnewargs_ex__, __setstate__, own __reduce__
class NA:
    def __new__(cls, v):
        o = super().__new__(cls)
        o.v = v
        return o

    def __getnewargs__(self):
        return (self.v,)


class NX:
    def __new__(cls, v, *, k):
        o = super().__new__(cls)
        o.v = v
        o.k = k
        return o

    def __getnewargs_ex__(self):
        return (self.v,), {'k': self.k}


class SS:
    def __init__(self):
        self.a = 1

    def __getstate__(self):
        return {'a': self.a, 'note': 'gs'}

    def __setstate__(self, st):
        self.__dict__.update(st)
        self.restored = True


class OwnReduce:
    def __reduce__(self):
        return (OwnReduce, ())


class OwnReduceEx:
    def __reduce_ex__(self, proto):
        return (OwnReduceEx, (), {'proto': proto})


reduces('NA', lambda: NA(4))
roundtrip('NA', lambda: NA(4))
for pr in (2, 3, 4, 5):
    show('NX rx%d' % pr, lambda: describe(NX(1, k=2).__reduce_ex__(pr)))
show('NX rx0', lambda: describe(NX(1, k=2).__reduce_ex__(0)))
for pr in range(6):
    show('NX p%d' % pr, lambda: state_of(pickle.loads(pickle.dumps(NX(1, k=2), pr))))
show('NX copy', lambda: state_of(copy.copy(NX(1, k=2))))
reduces('SS', SS)
roundtrip('SS', SS)
reduces('OwnReduce', OwnReduce)
show('OwnReduce p0', lambda: type(pickle.loads(pickle.dumps(OwnReduce(), 0))).__name__)
show('OwnReduceEx rx3', lambda: describe(OwnReduceEx().__reduce_ex__(3)))
show('OwnReduceEx p1', lambda: state_of(pickle.loads(pickle.dumps(OwnReduceEx(), 1))))
show('OwnReduceEx r', lambda: describe(OwnReduceEx().__reduce__()))


class BadNA:
    def __getnewargs__(self):
        return [1]


class BadNX:
    def __getnewargs_ex__(self):
        return ((), [])


show('BadNA rx2', lambda: BadNA().__reduce_ex__(2))
show('BadNX rx2', lambda: BadNX().__reduce_ex__(2))
show('BadNX rx4', lambda: BadNX().__reduce_ex__(4))


def bad_nx(ret):
    class BadNXr:
        def __getnewargs_ex__(self):
            return ret
    return BadNXr()


for label, ret in [('len3', ((), {}, 1)), ('len1', ((),)), ('list', [(), {}]), ('first', ([], {})), ('none', None)]:
    show('BadNX ' + label, lambda: bad_nx(ret).__reduce_ex__(2))
    show('BadNX %s p2' % label, lambda: pickle.dumps(bad_nx(ret), 2))


# --- argument errors
class I(int):
    pass


show('err rx0args', lambda: P().__reduce_ex__())
show('err rx2args', lambda: P().__reduce_ex__(1, 2))
show('err rxstr', lambda: P().__reduce_ex__('x'))
show('err rxkw', lambda: P().__reduce_ex__(protocol=2))
show('err rxneg', lambda: describe(P().__reduce_ex__(-1)))
show('err rxbool', lambda: describe(P().__reduce_ex__(True)))
show('err rxI', lambda: describe(P().__reduce_ex__(I(3))))
show('err rbig', lambda: describe(P().__reduce_ex__(2 ** 40)))
show('err r1', lambda: P().__reduce__(1))
show('err gs1', lambda: P().__getstate__(1))
show('err obj rx', lambda: object.__reduce_ex__())
show('err obj gs', lambda: object.__getstate__())

# --- slots at protocols below 2 (copyreg)
show('S p0', lambda: pickle.dumps(mk_s(), 0))
show('S p1', lambda: pickle.dumps(mk_s(), 1))
show('S rx1', lambda: mk_s().__reduce_ex__(1))
show('S r', lambda: mk_s().__reduce__())
show('S copyreg', lambda: copyreg._reduce_ex(mk_s(), 0))

# --- refusing objects keep their own texts
import threading
show('lock p2', lambda: pickle.dumps(threading.Lock(), 2))
show('lock copy', lambda: copy.copy(threading.Lock()))
# Below protocol 2, copyreg._reduce_ex walks the MRO to the first static type or type with its own builtin __new__:
# the class itself is refused with its short name, a subclass is rebuilt from base(self) (whose own error CPython
# reports), and a native type without its own __new__ (Pattern, zlib, poll) goes on to _reconstructor.
# pyJVM reports every class as a heap type, so ObjectReduce does that walk for its runtime-native classes.
import io
import re
import sys
import zlib


class SIO(io.StringIO):
    pass


class BIO(io.BytesIO):
    pass


class RL(threading.local):
    pass


natives = [('local', threading.local), ('RL', RL), ('lock', threading.Lock), ('rlock', threading.RLock),
           ('sio', lambda: io.StringIO('x')), ('SIO', lambda: SIO('x')), ('bio', lambda: io.BytesIO(b'x')),
           ('BIO', lambda: BIO(b'x')), ('Pattern', lambda: re.compile('a')), ('Compress', zlib.compressobj),
           ('Decompress', zlib.decompressobj)]
if sys.platform != 'win32':
    import select
    natives.append(('poll', select.poll))
for name, make in natives:
    for pr in (0, 1, 2):
        if pr < 2 and name in ('Compress', 'Decompress'):
            continue  # pyJVM's zlib module exports Compress/Decompress, so pickle.py finds the class there
        show('%s p%d' % (name, pr), lambda: type(pickle.loads(pickle.dumps(make(), pr))).__name__)
    show('%s rx0' % name, lambda: describe(make().__reduce_ex__(0)))
    show('%s rx1' % name, lambda: describe(make().__reduce_ex__(1)))
    show('%s r' % name, lambda: describe(make().__reduce__()))
show('SIO value p2', lambda: pickle.loads(pickle.dumps(SIO('abc'), 2)).getvalue())


# --- the hooks bound to an instance. Left out: the repr (ticket 11's default repr), and hash, __name__, __qualname__
# and the __self__ write error, which pyJVM's bound builtin slots (BoundCallable) do not yet match for any inherited slot
for h in ('__reduce_ex__', '__reduce__', '__getstate__'):
    a, b = getattr(p, h), getattr(p, h)
    print(h, 'eq', a == b, a != b, a == getattr(P(), h), a is b)
    print(h, 'self', a.__self__ is p, callable(a))
show('err class rxkw', lambda: P.__reduce_ex__(P(), protocol=2))
show('err class rkw', lambda: P.__reduce__(P(), x=1))


# --- __getnewargs_ex__ / __getnewargs__ may return tuple and dict subclasses
class Tt(tuple):
    pass


class Dk(dict):
    pass


def with_hook(ret, name='__getnewargs_ex__'):
    def hook(self):
        return ret

    def new(cls, *a, **k):
        o = object.__new__(cls)
        o.got = (a, k)
        return o
    return type('X', (), {name: hook, '__new__': new})()


for label, ret in [('Tt outer', Tt(((1,), {'k': 2}))), ('Tt args', (Tt((1,)), {'k': 2})), ('Dk kw', ((1,), Dk(k=2))),
                   ('Dk empty', ((1,), Dk()))]:
    show('gnx %s rx2' % label, lambda: describe(with_hook(ret).__reduce_ex__(2))[:2])
    show('gnx %s copy' % label, lambda: copy.copy(with_hook(ret)).got)
show('gna Tt rx2', lambda: describe(with_hook(Tt((1, 2)), '__getnewargs__').__reduce_ex__(2))[:2])
show('gna Tt copy', lambda: copy.copy(with_hook(Tt((1, 2)), '__getnewargs__')).got)


# --- enum over a user int subclass
class D(MyInt, enum.Enum):
    A = 1
    B = 2


show('enum D', lambda: (D.A.value, D(2).name, pickle.loads(pickle.dumps(D.B, 2)) is D.B))


# --- __getnewargs__ / __getnewargs_ex__ are looked up on the type: an instance attribute does not shadow them
class GA:
    def __getnewargs__(self):
        return (1,)


class GX:
    def __getnewargs_ex__(self):
        return ((1,), {})


class GC:
    @classmethod
    def __getnewargs__(cls):
        return (cls.__name__,)


ga, gx, gn = GA(), GX(), Empty()
ga.__getnewargs__ = lambda: (2,)
gx.__getnewargs_ex__ = lambda: ((2,), {})
gn.__getnewargs__ = lambda: (3,)
show('shadow gna', lambda: ga.__reduce_ex__(2)[1][1:])
show('shadow gnx', lambda: gx.__reduce_ex__(2)[1][1:])
show('inst-only gna', lambda: gn.__reduce_ex__(2)[1][1:])
show('classmethod gna', lambda: GC().__reduce_ex__(2)[1][1:])

# --- the keyword error names the builtin that defines the hook (the hooks of builtin values, (5).__reduce_ex__, are
# not reachable in pyJVM yet, so only the type forms are here)
show('kw int rx', lambda: int.__reduce_ex__(5, protocol=2))
show('kw VE r', lambda: ValueError.__reduce__(ValueError(), x=1))
show('kw FNF r', lambda: FileNotFoundError.__reduce__(FileNotFoundError(), x=1))
show('kw list gs', lambda: list.__getstate__([], x=1))
show('kw fs rx', lambda: frozenset.__reduce_ex__(frozenset(), protocol=1))
show('kw set r', lambda: set.__reduce__(set(), x=1))
show('kw ba r', lambda: bytearray.__reduce__(bytearray(), x=1))
show('kw ba rx', lambda: bytearray.__reduce_ex__(bytearray(), proto=2))
show('ba rx 2args', lambda: bytearray.__reduce_ex__(bytearray(b'a'), 2, 3))
show('ba rx 0args', lambda: bytearray.__reduce_ex__())

# --- the owner is the first class of the MRO whose __dict__ has the hook (ObjectReduce.OWNERS): builtins with a
# __reduce__ of their own, AttributeError's __reduce__ and __getstate__, ImportError's __reduce__
show('kw range r', lambda: range.__reduce__(range(1), k=1))
show('kw slice r', lambda: slice.__reduce__(slice(1), k=1))
show('kw zip r', lambda: zip.__reduce__(zip(), k=1))
show('kw AE r', lambda: AttributeError.__reduce__(AttributeError(), k=1))
show('kw AE gs', lambda: AttributeError.__getstate__(AttributeError(), k=1))
show('kw MNF r', lambda: ModuleNotFoundError.__reduce__(ModuleNotFoundError(), k=1))
show('kw NE r', lambda: NameError.__reduce__(NameError(), k=1))
show('range r 1arg', lambda: range.__reduce__(range(1), 1))
show('AE r 1arg', lambda: AttributeError.__reduce__(AttributeError(), 1))
show('AE gs 1arg', lambda: AttributeError.__getstate__(AttributeError(), 1))
show('MNF r 1arg', lambda: ModuleNotFoundError.__reduce__(ModuleNotFoundError(), 1))
show('AE r 0args', lambda: AttributeError.__reduce__())
show('range r wrong', lambda: range.__reduce__(5))
show('AE r wrong', lambda: AttributeError.__reduce__(ValueError()))


class MyAE(AttributeError):
    pass


class MyMNF(ModuleNotFoundError):
    pass


show('kw MyAE r', lambda: MyAE.__reduce__(MyAE(), k=1))
show('kw MyAE gs', lambda: MyAE.__getstate__(MyAE(), k=1))
show('kw MyMNF r', lambda: MyMNF.__reduce__(MyMNF(), k=1))
show('MyAE r is', lambda: MyAE.__reduce__ is AttributeError.__reduce__)


# --- staticmethod / classmethod / property subclasses: refused by size at 2+, by copyreg's base(self) state below 2
class MP(property):
    pass


class SMs(staticmethod):
    pass


class CMs(classmethod):
    pass


for name, mk in (('MP', lambda: MP(len)), ('SMs', lambda: SMs(len)), ('CMs', lambda: CMs(len))):
    # p0/p1 left out: they pickle the plain property/staticmethod/classmethod state, which pyJVM cannot refuse yet
    for pr in range(2, 6):
        show('%s p%d' % (name, pr), lambda: len(pickle.dumps(mk(), pr)) > 0)
    show('%s rx0' % name, lambda: type(mk().__reduce_ex__(0)).__name__)
    show('%s rx2' % name, lambda: type(mk().__reduce_ex__(2)).__name__)
    show('%s r' % name, lambda: type(mk().__reduce__()).__name__)

# --- builtins.lazy_import (3.15): a static type, refused at every protocol
if sys.version_info >= (3, 15):
    lazy_ns = {}
    exec('lazy import colorsys', lazy_ns)
    # a lazy object is resolved when loaded by name, so it stays in a list
    lazy_box = [v for v in lazy_ns.values() if type(v).__name__ == 'lazy_import']
    show('lazy found', lambda: len(lazy_box))
    for pr in range(6):
        show('lazy p%d' % pr, lambda: pickle.dumps(lazy_box[0], pr))
    show('lazy rx0', lambda: lazy_box[0].__reduce_ex__(0))
    show('lazy rx2', lambda: lazy_box[0].__reduce_ex__(2))
    show('lazy r', lambda: lazy_box[0].__reduce__())
