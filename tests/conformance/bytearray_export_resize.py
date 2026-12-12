# SPDX-License-Identifier: GPL-3.0-or-later
# bytearray refuses to resize while a buffer is exported (Q1b ticket T12), as array.array does (Q1 T4). Size-preserving
# writes stay allowed. A view dropped without release() ends its export at the next resize (pyJVM collects first).
import io, operator, sys


def show(label, f):
    try:
        r = f()
        print(label, '->', repr(r))
    except BaseException as e:
        print(label, '!!', type(e).__name__ + ':', e)


def res(r):
    return 'bytearray' if isinstance(r, bytearray) else r


print('== 1. resize while exported')
ops = [
    ('append', lambda a: a.append(120)),
    ('append bad value', lambda a: a.append(300)),
    ('append bad type', lambda a: a.append('x')),
    ('extend bytes', lambda a: a.extend(b'xy')),
    ('extend empty bytes', lambda a: a.extend(b'')),
    ('extend self', lambda a: a.extend(a)),
    ('extend list', lambda a: a.extend([1, 2])),
    ('extend empty list', lambda a: a.extend([])),
    ('extend iter', lambda a: a.extend(iter([1, 2]))),
    ('extend empty iter', lambda a: a.extend(iter([]))),
    ('extend good then bad', lambda a: a.extend([1, 300])),
    ('extend bad type', lambda a: a.extend(5)),
    ('extend memoryview', lambda a: a.extend(memoryview(b'xy'))),
    ('insert', lambda a: a.insert(0, 120)),
    ('insert bad value', lambda a: a.insert(0, 300)),
    ('pop', lambda a: a.pop()),
    ('pop(0)', lambda a: a.pop(0)),
    ('remove present', lambda a: a.remove(97)),
    ('remove absent', lambda a: a.remove(1)),
    ('clear', lambda a: a.clear()),
    ('del a[0]', lambda a: operator.delitem(a, 0)),
    ('del a[0:1]', lambda a: operator.delitem(a, slice(0, 1))),
    ('del a[0:0]', lambda a: operator.delitem(a, slice(0, 0))),
    ('del a[::2]', lambda a: operator.delitem(a, slice(None, None, 2))),
    ('del a[5:9:2]', lambda a: operator.delitem(a, slice(5, 9, 2))),
    ('a[0:1] = xy (grow)', lambda a: operator.setitem(a, slice(0, 1), b'xy')),
    ('a[0:2] = x (shrink)', lambda a: operator.setitem(a, slice(0, 2), b'x')),
    ('a[0:1] = x (same)', lambda a: operator.setitem(a, slice(0, 1), b'x')),
    ('a[:] = xyz (same)', lambda a: operator.setitem(a, slice(None), b'xyz')),
    ('a[1:1] = empty', lambda a: operator.setitem(a, slice(1, 1), b'')),
    ('a[0:1] = empty', lambda a: operator.setitem(a, slice(0, 1), b'')),
    ('a[::2] = xy (ext same)', lambda a: operator.setitem(a, slice(None, None, 2), b'xy')),
    ('a[::2] = x (ext wrong)', lambda a: operator.setitem(a, slice(None, None, 2), b'x')),
    ('a[0:1] = list', lambda a: operator.setitem(a, slice(0, 1), [1, 2])),
    ('a[0] = 120 (item)', lambda a: operator.setitem(a, 0, 120)),
    ('a += x', lambda a: operator.iadd(a, b'x')),
    ('a += empty', lambda a: operator.iadd(a, b'')),
    ('a += a', lambda a: operator.iadd(a, a)),
    ('a += bytearray', lambda a: operator.iadd(a, bytearray(b'x'))),
    ('a += str', lambda a: operator.iadd(a, 'x')),
    ('a *= 2', lambda a: operator.imul(a, 2)),
    ('a *= 1', lambda a: operator.imul(a, 1)),
    ('a *= 0', lambda a: operator.imul(a, 0)),
    ('a *= -1', lambda a: operator.imul(a, -1)),
    ('__iadd__', lambda a: a.__iadd__(b'x')),
    ('__iadd__ empty', lambda a: a.__iadd__(b'')),
    ('__imul__ 2', lambda a: a.__imul__(2)),
    ('__imul__ 1', lambda a: a.__imul__(1)),
    ('__setitem__ slice grow', lambda a: a.__setitem__(slice(0, 1), b'xy')),
    ('__setitem__ slice same', lambda a: a.__setitem__(slice(0, 1), b'x')),
    ('__setitem__ item', lambda a: a.__setitem__(0, 120)),
    ('__delitem__ item', lambda a: a.__delitem__(0)),
    ('__delitem__ slice', lambda a: a.__delitem__(slice(0, 2))),
    ('__delitem__ empty slice', lambda a: a.__delitem__(slice(0, 0))),
    ('reverse', lambda a: a.reverse()),
    ('a + x (new)', lambda a: len(a + b'x')),
    ('a * 2 (new)', lambda a: len(a * 2)),
    ('copy', lambda a: len(a.copy())),
    ('upper', lambda a: a.upper()),
]
for label, op in ops:
    a = bytearray(b'abc')
    m = memoryview(a)
    before = bytes(a)
    try:
        out = '-> %r' % (res(op(a)),)
    except BaseException as e:
        out = '!! %s: %s' % (type(e).__name__, e)
    print(label, out, '| unchanged' if bytes(a) == before else '| now %r' % bytes(a), '| view', m.tobytes())
    m.release()
    show('  released: append', lambda: (a.append(52), len(a))[1])

if sys.version_info >= (3, 15):
    a = bytearray(b'abc')
    m = memoryview(a)
    show('take_bytes()', lambda: a.take_bytes())
    show('take_bytes(1)', lambda: a.take_bytes(1))
    show('take_bytes(0)', lambda: a.take_bytes(0))
    show('take_bytes unchanged', lambda: bytes(a))
    m.release()
    show('released: take_bytes(1)', lambda: (a.take_bytes(1), bytes(a)))

print('== 2. empty bytearray exported')
for label, op in [('append', lambda a: a.append(1)), ('clear', lambda a: a.clear()), ('pop', lambda a: a.pop()),
                  ('extend b""', lambda a: a.extend(b'')), ('extend []', lambda a: a.extend([])),
                  ('a *= 3', lambda a: operator.imul(a, 3)), ('a *= 0', lambda a: operator.imul(a, 0)),
                  ('a += a', lambda a: operator.iadd(a, a)), ('a += empty', lambda a: operator.iadd(a, b'')),
                  ('del a[:]', lambda a: operator.delitem(a, slice(None))), ('a[:] = empty', lambda a: operator.setitem(a, slice(None), b'')),
                  ('a[:] = x', lambda a: operator.setitem(a, slice(None), b'x')), ('remove', lambda a: a.remove(1)),
                  ('insert', lambda a: a.insert(0, 1))]:
    a = bytearray()
    m = memoryview(a)
    show('empty ' + label, lambda: res(op(a)))
    m.release()

print('== 3. when the export ends')
a = bytearray(b'abc')
m = memoryview(a)
show('exported: append', lambda: a.append(1))
m.release()
show('released: append', lambda: (a.append(100), bytes(a))[1])
show('released view use', lambda: m[0])
show('release twice', lambda: m.release())
with memoryview(a) as m:
    show('with: append', lambda: a.append(1))
    show('with: a[0] = 65', lambda: (operator.setitem(a, 0, 65), m[0])[1])
show('after with: append', lambda: (a.append(101), bytes(a))[1])
m = memoryview(a)
del m
show('view deleted without release: append', lambda: (a.append(102), len(a))[1])
memoryview(a)
show('view never bound: append', lambda: (a.append(103), len(a))[1])
m = memoryview(a)
m = None
show('view rebound: append', lambda: (a.append(104), len(a))[1])
m = memoryview(a); m2 = m[1:]; m.release()
show('parent released, slice alive: append', lambda: a.append(1))
show('slice still reads', lambda: m2.tobytes())
m2.release()
show('slice released: append', lambda: (a.append(105), len(a))[1])
m = memoryview(a); m3 = m.cast('c'); m.release()
show('parent released, cast alive: append', lambda: a.append(1))
m3.release()
m = memoryview(a); m4 = memoryview(m); m.release()
show('parent released, memoryview(m) alive: append', lambda: a.append(1))
m4.release()
m = memoryview(a); m5 = m.toreadonly(); m.release()
show('parent released, toreadonly alive: append', lambda: a.append(1))
m5.release()
m = memoryview(a); m6 = m[::2]; m7 = m6[1:]; m.release(); m6.release()
show('grandchild alive: append', lambda: a.append(1))
m7.release()
m = memoryview(a); mm = memoryview(a)
m.release()
show('two views, one released: append', lambda: a.append(1))
mm.release()
show('both released: append', lambda: (a.append(106), len(a))[1])
m = memoryview(a); e = m[0:0]; m.release()
show('empty slice alive: append', lambda: a.append(1))
e.release()
with memoryview(a) as outer:
    with outer[1:3] as inner:
        show('nested with: append', lambda: a.append(1))
    show('outer with, inner ended: append', lambda: a.append(1))
show('nested with ended: append', lambda: (a.append(107), len(a))[1])
m = memoryview(a); c = m[1:]
show('release with a child alive', lambda: m.release())
show('child alive: pop', lambda: a.pop())
show('released parent: a[0] = 66', lambda: (operator.setitem(a, 0, 66), c[0])[1])
c.release()
show('child released: pop', lambda: a.pop())
v = a.__buffer__(0)
show('bytearray.__buffer__', lambda: type(v).__name__)
show('__buffer__ exported: append', lambda: a.append(1))
show('__release_buffer__', lambda: a.__release_buffer__(v))
show('after __release_buffer__: append', lambda: (a.append(108), len(a))[1])
show('view after __release_buffer__', lambda: v[0])
v = a.__buffer__(0); v2 = v[1:]
show('__release_buffer__ with a slice alive', lambda: a.__release_buffer__(v))
show('slice of __buffer__ alive: append', lambda: a.append(1))
v2.release()
show('slice of __buffer__ released: append', lambda: (a.append(109), len(a))[1])

print('== 4. consumers that leave no export')
a = bytearray(b'abc')
show('bytes(a)', lambda: (bytes(a), a.append(1), len(a))[2])
show('io.BytesIO(a)', lambda: (io.BytesIO(a).getvalue(), a.append(2), len(a))[2])
show('BytesIO(a) then write', lambda: (lambda f: (a.append(3), f.write(b'z'), f.getvalue()))(io.BytesIO(a)))
show('BytesIO.write(a)', lambda: (io.BytesIO().write(a), a.append(4), len(a))[2])
show('b"".join([a, a])', lambda: (b''.join([a, a]), a.append(5), len(a))[2])
show('bytearray().join([a])', lambda: (bytearray().join([a]), a.append(6), len(a))[2])
show('a.join([a])', lambda: (a.join([a, a]), a.append(7), len(a))[2])
show('a in a', lambda: (a in a, a.append(8), len(a))[2])
show('a.find(a)', lambda: (a.find(a), a.append(9), len(a))[2])
def eq_view(a):   # the view is made and dropped in its own frame: pyJVM cannot see a temporary die while its frame still runs
    return a == memoryview(a)
show('a == memoryview(a)', lambda: (eq_view(a), a.append(10), len(a))[2])
show('str(a, "latin-1")', lambda: (str(a, 'latin-1'), a.append(11), len(a))[2])
show('a.decode()', lambda: (a.decode('latin-1'), a.append(12), len(a))[2])
show('io.BytesIO().readinto(a)', lambda: (io.BytesIO(b'zz').readinto(a), a.append(13), bytes(a))[2])

print('== 5. subclass')
class B(bytearray):
    pass
a = B(b'ab')
m = memoryview(a)
show('subclass view', lambda: m.tobytes())
show('subclass exported: append', lambda: a.append(1))
show('subclass exported: extend', lambda: a.extend(b'x'))
show('subclass exported: +=', lambda: operator.iadd(a, b'x'))
show('subclass exported: bytearray.__init__', lambda: bytearray.__init__(a, b'xyz'))
show('subclass exported: bytearray.__init__ empty', lambda: bytearray.__init__(a))
show('subclass unchanged', lambda: bytes(a))
m.release()
show('subclass released: append', lambda: (a.append(99), bytes(a))[1])
show('subclass released: +=', lambda: bytes(operator.iadd(a, b'x')))
show('subclass released: bytearray.__init__', lambda: (bytearray.__init__(a, b'xyz'), bytes(a)))
a = B()
m = memoryview(a)
show('empty subclass exported: bytearray.__init__ empty', lambda: (bytearray.__init__(a, b''), bytes(a)))
show('empty subclass exported: bytearray.__init__', lambda: bytearray.__init__(a, b'x'))
m.release()

print('== 6. an argument converted before the export check')
class Rel:
    """An index or item whose __index__ releases the view: the check comes after the conversion, as in CPython."""
    def __init__(self, view, value):
        self.view, self.value, self.calls = view, value, 0
    def __index__(self):
        self.calls += 1
        self.view.release()
        return self.value
for label, op in [('append', lambda a, r: a.append(r)), ('insert item', lambda a, r: a.insert(0, r)),
                  ('extend', lambda a, r: a.extend([r]))]:
    a = bytearray(b'abc')
    r = Rel(memoryview(a), 2)
    show('released by __index__: ' + label, lambda: (op(a, r), bytes(a), r.calls)[1:])
    a = bytearray(b'abc')
    m = memoryview(a)
    r = Rel(memoryview(b'x'), 2)   # releases another view: the bytearray stays exported
    show('kept: ' + label, lambda: (op(a, r), bytes(a))[1])
    show('kept: ' + label + ' calls', lambda: r.calls)
    m.release()

print('== 7. extend consumes its iterable before the check')
a = bytearray(b'abc')
m = memoryview(a)
it = iter([1, 2, 3])
show('extend(iterator)', lambda: a.extend(it))
show('iterator consumed', lambda: list(it))
def gen():
    yield 1
    yield 300
show('extend(gen with bad item)', lambda: a.extend(gen()))
show('unchanged', lambda: bytes(a))
m.release()
show('not exported: extend(gen with bad item)', lambda: a.extend(gen()))
show('not exported: unchanged', lambda: bytes(a))

print('== 8a. views the arguments make and drop inside the call (one thread)')
def dropped_views(tag):
    a = bytearray(b'abc')
    def g():
        memoryview(a)   # dropped at once
        yield 1
    show(tag + ' extend(gen making a view)', lambda: (a.extend(g()), bytes(a))[1])
    class I:
        def __index__(self):
            memoryview(a)
            return 5
    show(tag + ' append(__index__ making a view)', lambda: (a.append(I()), bytes(a))[1])
    show(tag + ' insert(0, __index__ making a view)', lambda: (a.insert(0, I()), bytes(a))[1])
    show(tag + ' extend([__index__ making a view])', lambda: (a.extend([I()]), bytes(a))[1])
    b = bytearray(b'xy')
    show(tag + ' extend(self)', lambda: (b.extend(b), bytes(b))[1])
    def grow():
        b.append(65)
        yield 66
        b.append(67)
    show(tag + ' extend(gen appending to it)', lambda: (b.extend(grow()), bytes(b))[1])
    show(tag + ' extend([1, 300]) leaves it unchanged', lambda: b.extend([1, 300]))
    show(tag + ' unchanged', lambda: bytes(b))
    show(tag + ' extend(gen with bad item) leaves it unchanged', lambda: b.extend(gen()))
    show(tag + ' unchanged', lambda: bytes(b))
    m = memoryview(b)
    show(tag + ' extend(gen making a view) while exported', lambda: b.extend(g()))
    show(tag + ' append(I()) while exported', lambda: b.append(I()))
    m.release()


dropped_views('st')

print('== 8. a view never sees another thread resize')
import threading
a = bytearray(b'x' * 64)
stop = []
errors = []
def grower():
    global a
    while not stop:
        try:
            a.append(1)
            a.extend(b'yz')
            a += b'w'
            if len(a) > 2048:
                del a[64:]
        except BufferError:
            pass
        except BaseException as e:
            errors.append(type(e).__name__)
t = threading.Thread(target=grower)
t.start()
stable = True
for i in range(200):
    with memoryview(a) as m:
        n = m.nbytes
        first = m.tobytes()
        stable = stable and len(first) == n and m.tobytes() == first and len(a) == n
stop.append(1)
t.join()
print('views stable', stable, 'errors', errors)

print('== 9. the same once a thread has run (threads mode)')
dropped_views('mt')
a = bytearray(b'abc')
class E:
    def __buffer__(self, flags):
        memoryview(a)   # dropped at once
        return memoryview(b'xy')
class N:
    def __index__(self):
        memoryview(a)
        return 2
show('mt a.__iadd__(exporter making a view)', lambda: (res(a.__iadd__(E())), bytes(a)))
show('mt a.__setitem__(slice(0, 1), exporter making a view)', lambda: (a.__setitem__(slice(0, 1), E()), bytes(a)))
show('mt a.__imul__(__index__ making a view)', lambda: (res(a.__imul__(N())), bytes(a)))
show('mt a.__delitem__(slice(0, 2))', lambda: (a.__delitem__(slice(0, 2)), bytes(a)))
m = memoryview(a)
show('mt exported: a.__iadd__(exporter)', lambda: a.__iadd__(E()))
show('mt exported: a.__imul__(N())', lambda: a.__imul__(N()))
show('mt exported: a.__setitem__(slice(0, 1), exporter)', lambda: a.__setitem__(slice(0, 1), E()))
show('mt exported: a.__delitem__(0)', lambda: a.__delitem__(0))
show('mt exported: unchanged', lambda: bytes(a))
m.release()

print('== 10. extended-slice writes and slice deletions while another thread resizes')
a = bytearray(b'q' * 256)
stop = []
errors = []
def shaker():
    while not stop:
        try:
            del a[-3:]
            a.extend(b'xyz')
            if len(a) > 64:
                del a[:2]
            else:
                a.extend(b'0123456789')
        except BaseException as e:
            errors.append(type(e).__name__)
t = threading.Thread(target=shaker)
t.start()
for i in range(3000):
    try:
        n = len(range(0, len(a), 2))   # not a[::2]: reading a slice while another thread resizes is a separate (pre-T12) race
        a[::2] = bytes([i & 255]) * n
    except ValueError:
        pass   # the length changed between len() and the write: CPython's size mismatch
    except BaseException as e:
        errors.append(type(e).__name__)
    try:
        del a[5:9:2]
        a.__setitem__(slice(1, None, 3), bytes(len(range(1, len(a), 3))))
    except ValueError:
        pass
    except BaseException as e:
        errors.append(type(e).__name__)
    if len(a) < 16:
        a.extend(b'k' * 32)
stop.append(1)
t.join()
print('extended slices under resizes: errors', sorted(set(errors)))
