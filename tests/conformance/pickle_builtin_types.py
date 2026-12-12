import asyncio
import copy
import pickle

types = [int, dict, ValueError, type, object, bytearray, type(None), str, list, bool, float]
for p in range(6):
    ok = True
    for t in types:
        try:
            if pickle.loads(pickle.dumps(t, p)) is not t:
                ok = False
        except Exception as e:
            ok = False
            print('FAIL', p, t.__name__, type(e).__name__, e)
    print('types protocol', p, ok)

print(pickle.dumps(int, 0))
print(pickle.dumps(ValueError, 2))

for p in range(6):
    try:
        print('len', p, pickle.loads(pickle.dumps(len, p)) is len)
    except Exception as e:
        print('len FAIL', p, type(e).__name__, e)

print(len.__module__, len.__name__, len.__qualname__)
print(len.__reduce__(), len.__reduce_ex__(2), len.__reduce_ex__(0))
print(getattr(len, '__reduce__')(), getattr(len, '__reduce_ex__')(2), getattr(len, '__reduce_ex__')(0))
print(sorted.__module__, sorted.__reduce__(), getattr(sorted, '__reduce__')())
print(pickle.loads(pickle.dumps(sorted, 2)) is sorted)

# argument checks of the reduce hooks
def show(call):
    try:
        print(call())
    except Exception as e:
        print(type(e).__name__ + ':', e)
class I(int):
    pass
class Idx:
    def __index__(self): return 3
class BadIdx:
    def __index__(self): raise ValueError('boom')
show(lambda: len.__reduce__(1))
show(lambda: len.__reduce__(1, 2))
show(lambda: len.__reduce__(x=1))
show(lambda: len.__reduce_ex__())
show(lambda: len.__reduce_ex__(1, 2))
show(lambda: len.__reduce_ex__('x'))
show(lambda: len.__reduce_ex__(protocol=2))
show(lambda: len.__reduce_ex__(-1))
show(lambda: len.__reduce_ex__(True))
show(lambda: getattr(len, '__reduce__')(1))
show(lambda: len.__reduce_ex__(I(2)))
show(lambda: len.__reduce_ex__(Idx()))
show(lambda: len.__reduce_ex__(BadIdx()))
show(lambda: len.__reduce_ex__(2**31 - 1))
show(lambda: len.__reduce_ex__(-2**31))
show(lambda: len.__reduce_ex__(2**31))
show(lambda: len.__reduce_ex__(2**100))
show(lambda: len.__reduce_ex__(-2**100))
show(lambda: len.__reduce_ex__(1.5))

# instances of builtin types (ValueError('x'), bytearray(b'ab')) need the default reduce: ticket 10

for p in range(6):
    try:
        e = pickle.loads(pickle.dumps(asyncio.IncompleteReadError(b'ab', 5), p))
        print('incomplete', p, type(e).__name__, e.partial, e.expected)
    except Exception as ex:
        print('incomplete FAIL', p, type(ex).__name__, ex)

d = copy.deepcopy([int, ValueError])
print(d[0] is int, d[1] is ValueError)
c = copy.copy([int, ValueError, len])
print(c[0] is int, c[1] is ValueError, c[2] is len)
print(copy.deepcopy(len) is len, copy.copy(int) is int)
print(copy.deepcopy({'k': (int, len)})['k'][1] is len)

# Q1b T7: array pickles (sizes, reduce, round trips) and which strings the pickler sees as one object
import array
import collections
import pickletools
import sys


def show2(label, f):
    try:
        print(label, '->', repr(f()))
    except BaseException as e:
        print(label, '!!', type(e).__name__ + ':', e)


def ops(obj, proto=4):
    return [(op.name, arg) for op, arg, pos in pickletools.genops(pickle.dumps(obj, proto)) if op.name in ('SHORT_BINUNICODE', 'BINGET', 'GLOBAL', 'STACK_GLOBAL')]


print('== array pickle')
for tc, vals in (('i', [1, 2, 3]), ('d', [1.5]), ('B', [1, 2]), ('u', 'ab'), ('q', []), ('H', [1] * 20)):
    a = array.array(tc, vals)
    for proto in range(0, pickle.HIGHEST_PROTOCOL + 1):
        show2('%s proto %d' % (tc, proto), lambda: (lambda d: (len(d), pickle.loads(d) == a, pickle.loads(d).typecode))(pickle.dumps(a, proto)))
a = array.array('i', [1, 2, 3])
show2('reduce_ex 2', lambda: (lambda r: (r[0].__name__, r[1][:2], type(r[1][1]).__name__, len(r), r[2]))(a.__reduce_ex__(2)))
show2('reduce_ex 3', lambda: (lambda r: (r[0].__name__, r[0].__module__, r[1][0].__name__, r[1][1], type(r[1][2]).__name__, type(r[1][3]).__name__, len(r), r[2]))(a.__reduce_ex__(3)))
show2('reduce_ex 5 d', lambda: (lambda r: (r[0].__name__, r[1][1:3]))(array.array('d', [1.0]).__reduce_ex__(5)))
show2('opcodes default', lambda: [op.name for op, arg, pos in pickletools.genops(pickle.dumps(a))])
show2('opcode args default', lambda: [arg for op, arg, pos in pickletools.genops(pickle.dumps(a)) if isinstance(arg, (str, int))])
show2('copy', lambda: (copy.copy(a) == a, copy.deepcopy(a) == a))


class ArraySub(array.array):
    pass


s = ArraySub('i', [1, 2])
s.tag = 'x'
show2('subclass pickle', lambda: (lambda d: (len(d), type(pickle.loads(d)).__name__, pickle.loads(d).tag, list(pickle.loads(d))))(pickle.dumps(s)))
show2('subclass reduce_ex 3', lambda: (lambda r: (r[0].__name__, r[1][0].__name__, r[2]))(s.__reduce_ex__(3)))
show2('_array_reconstructor', lambda: (array._array_reconstructor.__name__, array._array_reconstructor(array.array, 'i', 8 if sys.byteorder == 'little' else 9, b'\x01\x00\x00\x00')))
show2('float protocol 0', lambda: (pickle.dumps(1.5, 0), pickle.loads(pickle.dumps([1.5, -2.25], 0))))
show2('float(bytes)', lambda: (float(b'1.5'), float(bytearray(b' -2.5e3\n')), float(memoryview(b'inf'))))
show2('float(bad bytes)', lambda: float(b'x'))

print('== pickle memo: which strings are one object')
print('array i', ops(array.array('i', [1])))
print('two static types of one module', ops([collections.deque(), collections.OrderedDict()]))
print('class itself', ops(array.array))
print('two classes', ops([collections.deque, collections.OrderedDict, collections.deque]))
print('builtin function', ops(array._array_reconstructor))
print('len', ops(len))
print('int type', ops([int, str, int]))
for label, f in (
    ('array.__module__ is module name', lambda: array.array.__module__ is array.__name__),
    ('reconstructor.__module__ is module name', lambda: array._array_reconstructor.__module__ is array.__name__),
    ('reconstructor.__module__ is itself', lambda: array._array_reconstructor.__module__ is array._array_reconstructor.__module__),
    ('len.__module__', lambda: (len.__module__, len.__name__, len.__qualname__, len.__self__.__name__)),
    ('reconstructor attrs', lambda: (array._array_reconstructor.__module__, array._array_reconstructor.__name__, array._array_reconstructor.__qualname__, type(array._array_reconstructor).__name__)),
    ('math.sqrt attrs', lambda: (__import__('math').sqrt.__module__, __import__('math').sqrt.__self__.__name__)),
):
    show2(label, f)

print('== fix round 1: several arrays in one pickle, float(buffer) texts')
for proto in range(6):
    show2('two i arrays %d' % proto, lambda: (lambda d: (len(d), d))(pickle.dumps([array.array('i', [1]), array.array('i', [2])], proto)))
    show2('two empty arrays %d' % proto, lambda: (lambda d: (len(d), d))(pickle.dumps([array.array('i'), array.array('i')], proto)))
    show2('two u arrays %d' % proto, lambda: (lambda d: (len(d), d))(pickle.dumps([array.array('u', 'aa'), array.array('u', 'aa')], proto)))
    show2('mixed codes %d' % proto, lambda: (lambda d: (len(d), d))(pickle.dumps([array.array('i', [1]), array.array('d', [2.0]), array.array('i', [3])], proto)))
for label, value in (
    ('nul', b'1.5\x00'), ('fs', b'\x1c1.5'), ('vt ff', b'\x0b\x0c1.5 \t\r\n'), ('us 1', b'1_0.5'), ('us 2', b'1e1_0'),
    ('us 3', b'0_0.0_0e0_0'), ('us lead', b'_1'), ('us trail', b'1_'), ('us double', b'1__0'), ('us dot', b'1_.5'), ('us dot2', b'1._5'),
    ('us exp', b'1e_5'), ('us sign', b'+_1'), ('nan us', b'na_n'), ('inf', b' -Infinity '), ('infin', b'infinit'), ('empty', b''),
    ('blank', b'  '), ('dot', b'.'), ('dot5', b'.5'), ('5dot', b'5.'), ('exp only', b'e5'), ('hex', b'0x10'), ('d suffix', b'1d'),
    ('f suffix', b'1.5f'), ('nan sign', b'-nan'), ('high', b'1.5\xe9'), ('big', b'1e400'),
):
    show2('float(%s)' % label, lambda: float(value))
    show2('float(bytearray %s)' % label, lambda: float(bytearray(value)))
show2('float(memoryview)', lambda: float(memoryview(b'2_5.5')))
show2('float(released memoryview)', lambda: (lambda m: (m.release(), float(m)))(memoryview(b'1.5')))
show2('float(array b)', lambda: float(array.array('b', [49])))
show2('float(array B 1.5)', lambda: float(array.array('B', b'1.5')))
show2('float(array i)', lambda: float(array.array('i', [49])))
show2('float(slice view)', lambda: float(memoryview(b'x1.5y')[1:4]))

print('== fix round 2: float() tries __float__ and __index__ before reading a buffer')
class BF(bytes):
    def __float__(self):
        return 9.0
class BI(bytes):
    def __index__(self):
        return 4
class BFI(bytes):
    def __float__(self):
        return 2.5
    def __index__(self):
        return 4
class AF(array.array):
    def __float__(self):
        return 8.0
class AI(array.array):
    def __index__(self):
        return 3
class BufF:
    def __buffer__(self, flags):
        return memoryview(b'1.5')
    def __float__(self):
        return 7.0
class BufOnly:
    def __buffer__(self, flags):
        return memoryview(b'2.5')
class BAF(bytearray):
    def __float__(self):
        return 6.0
class MI:
    def __index__(self):
        return 5
for label, f in (
    ('BF', lambda: float(BF(b'1.5'))), ('BI', lambda: float(BI(b'1.5'))), ('BFI', lambda: float(BFI(b'1.5'))),
    ('AF', lambda: float(AF('i', [49]))), ('AI', lambda: float(AI('b', [49]))), ('BufF', lambda: float(BufF())),
    ('BufOnly', lambda: float(BufOnly())), ('BAF', lambda: float(BAF(b'1.5'))), ('MI', lambda: float(MI())),
    ('plain bytes subclass', lambda: float(type('B2', (bytes,), {})(b'3.5'))),
    ('strided memoryview', lambda: float(memoryview(b'1x5')[::2])),
    ('strided memoryview len 1', lambda: float(memoryview(b'1x5')[::3])),
    ('2d memoryview', lambda: float(memoryview(b'1234').cast('B', (2, 2)))),
    ('array subclass buffer', lambda: float(type('A2', (array.array,), {})('b', b'4.5'))),
):
    show2('float ' + label, f)
