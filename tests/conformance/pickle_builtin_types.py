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
