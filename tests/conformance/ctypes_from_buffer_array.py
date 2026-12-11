"""Q1b T8: ctypes ``from_buffer`` over an ``array.array`` shares the array's elements, as in CPython.

The ctypes object and the array read and write the same memory (``addressof(x) == a.buffer_info()[0]``), and the object
keeps the array's buffer export: while it lives the array refuses to resize (BufferError); once it is gone (and collected)
the array resizes again. Offsets, sliced and cast views, a view released by its owner after the call, a subclass, and the
refusals (too small, negative offset, read-only view, strided view, bytes). ``from_buffer(bytearray)`` is left out: pyJVM
still refuses it (tests/test_ctypes_pyjvm.py). No address is printed.
"""
import array
import ctypes
import gc


def show(label, f):
    try:
        print(label, '->', repr(f()))
    except BaseException as e:
        print(label, '!!', type(e).__name__ + ':', e)


def can_append(a):
    try:
        a.append(1)
        a.pop()
        return True
    except BufferError as e:
        return 'BufferError: %s' % e


def int_name(name):
    # c_int is c_long on Windows (same size), so the array type is c_long_Array_3 there and c_int_Array_3 on Linux
    return name.replace(ctypes.c_int.__name__, 'c_int')


print('== the shared object')
a = array.array('i', [1, 2, 3])
x = (ctypes.c_int * 3).from_buffer(a)
print('from_buffer ok', list(x))
print('append while the ctypes object lives', can_append(a))
x[0] = 77
print('write through ctypes seen by the array', a[0])
a[1] = 88
print('write through the array seen by ctypes', x[1])
show('x._objects is None', lambda: x._objects is None)
show('addressof == buffer_info', lambda: ctypes.addressof(x) == a.buffer_info()[0])
show('memoryview(x).obj', lambda: int_name(type(memoryview(x).obj).__name__))
show('same size slice assignment', lambda: (a.__setitem__(slice(0, 2), array.array('i', [5, 6])), list(x))[1])
show('resizing slice assignment', lambda: a.__setitem__(slice(0, 1), array.array('i')))
show('extend', lambda: a.extend([1]))
print('unchanged', a.tolist(), list(x))
del x
gc.collect()
print('append after del + collect', can_append(a))

print('== offsets and sizes')
show('from_buffer too small', lambda: (ctypes.c_int * 4).from_buffer(array.array('i', [1, 2, 3])))
show('from_buffer offset', lambda: list((ctypes.c_int * 2).from_buffer(array.array('i', [1, 2, 3]), ctypes.sizeof(ctypes.c_int))))
show('from_buffer offset too far', lambda: (ctypes.c_int * 2).from_buffer(array.array('i', [1, 2, 3]), 8))
show('from_buffer negative offset', lambda: (ctypes.c_int * 2).from_buffer(array.array('i', [1, 2, 3]), -1))
show('c_int.from_buffer(array)', lambda: ctypes.c_int.from_buffer(array.array('i', [5])).value)
show('c_char array from array B', lambda: (ctypes.c_char * 2).from_buffer(array.array('B', [65, 66])).raw)
show('struct from_buffer(array d)', lambda: type('S', (ctypes.Structure,), {'_fields_': [('v', ctypes.c_double)]}).from_buffer(array.array('d', [1.5])).v)
show('from_buffer_copy(array)', lambda: list((ctypes.c_int * 3).from_buffer_copy(array.array('i', [1, 2, 3]))))
show('from_buffer(memoryview(array))', lambda: list((ctypes.c_int * 3).from_buffer(memoryview(array.array('i', [1, 2, 3])))))
show('from_buffer(empty array)', lambda: len((ctypes.c_int * 0).from_buffer(array.array('i'))))

print('== an array without storage exports a static non-NULL empty buffer')
e = array.array('i')
ex = (ctypes.c_int * 0).from_buffer(e)
ey = (ctypes.c_char * 0).from_buffer(array.array('d'))
print('buffer_info', e.buffer_info())
print('addressof nonzero', ctypes.addressof(ex) != 0)
print('addressof == buffer_info', ctypes.addressof(ex) == e.buffer_info()[0])
print('cast value is None', ctypes.cast(ex, ctypes.c_void_p).value is None)
print('one static address', ctypes.addressof(ex) == ctypes.addressof(ey))
print('contents', len(ex), bytes(ex), e.buffer_info())
del ex, ey
gc.collect()
e.append(5)
print('append after', e.tolist(), e.buffer_info()[0] != 0)
f = array.array('i', [1])
f.pop()
fx = (ctypes.c_int * 0).from_buffer(f)
print('emptied array keeps its block', ctypes.addressof(fx) == f.buffer_info()[0], f.buffer_info()[0] != 0, f.buffer_info()[1])
del fx

print('== views')
b = array.array('i', [10, 20, 30, 40])
show('sliced view', lambda: list((ctypes.c_int * 2).from_buffer(memoryview(b)[1:3])))
show('sliced view and offset', lambda: ctypes.c_int.from_buffer(memoryview(b)[1:], 4).value)
show('cast view', lambda: ctypes.c_int.from_buffer(memoryview(b).cast('B'), 12).value)
show('read-only view', lambda: ctypes.c_int.from_buffer(memoryview(b).toreadonly()))
show('strided view', lambda: ctypes.c_int.from_buffer(memoryview(b)[::2]))
show('bytes', lambda: (ctypes.c_ubyte * 2).from_buffer(b'ab'))
print('append after the views', can_append(b))

print('== the view argument released by its owner')
c = array.array('h', [1, 2, 3, 4])
m = memoryview(c)
y = (ctypes.c_short * 4).from_buffer(m)
m.release()
show('released view', lambda: len(m))
print('released', can_append(c))
y[3] = -9
print('still shared', c.tolist(), list(y))
with memoryview(c)[2:] as m2:
    z = ctypes.c_short.from_buffer(m2)
print('after with', can_append(c), z.value)
z.value = 33
print('write after with', c.tolist())
del y, z
gc.collect()
print('append after del + collect', can_append(c))

print('== simple type and structure keep the export')


class Pair(ctypes.Structure):
    _fields_ = [('lo', ctypes.c_int), ('hi', ctypes.c_int)]


d = array.array('i', [1, 2])
s = Pair.from_buffer(d)
v = ctypes.c_int.from_buffer(d, 4)
print('both live', can_append(d), s.lo, s.hi, v.value)
del s
gc.collect()
print('the simple object lives', can_append(d), v.value)
v.value = 7
print('write', d.tolist())
del v
gc.collect()
print('none lives', can_append(d), d.tolist())


class Sub(array.array):
    pass


e = Sub('i', [4, 5])
w = (ctypes.c_int * 2).from_buffer(e)
w[1] = 6
print('subclass', e.tolist(), can_append(e), type(memoryview(w).obj).__name__.endswith('_Array_2'))
del w
gc.collect()
print('subclass after del', can_append(e))
