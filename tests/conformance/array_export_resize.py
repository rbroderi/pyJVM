# SPDX-License-Identifier: GPL-3.0-or-later
# array.array refuses to resize while a buffer is exported (Q1 ticket T4). Every export here ends with release(), a with
# block or __release_buffer__: pyJVM cannot see a view that is dropped without release() while its frame runs.
import array, operator, io, pickle, copy


def show(label, f):
    try:
        r = f()
        print(label, '->', repr(r))
    except BaseException as e:
        print(label, '!!', type(e).__name__ + ':', e)


print('== 1. resize while exported')
ops = [
    ('append', lambda a: a.append(a[0])),
    ('append bad type', lambda a: a.append('x')),
    ('append overflow', lambda a: a.append(2 ** 70)),
    ('extend list', lambda a: a.extend([1])),
    ('extend array', lambda a: a.extend(a[0:1])),
    ('extend self', lambda a: a.extend(a)),
    ('extend empty list', lambda a: a.extend([])),
    ('extend empty array', lambda a: a.extend(a[0:0])),
    ('extend iter', lambda a: a.extend(iter([1, 2]))),
    ('extend empty iter', lambda a: a.extend(iter([]))),
    ('extend bad then good', lambda a: a.extend(['x', 1])),
    ('extend good then bad', lambda a: a.extend([1, 'x'])),
    ('extend wrong typecode array', lambda a: a.extend(array.array('d', [1.0]))),
    ('insert', lambda a: a.insert(0, 1)),
    ('insert bad type', lambda a: a.insert(0, 'x')),
    ('insert bad index', lambda a: a.insert('x', 1)),
    ('pop', lambda a: a.pop()),
    ('pop(0)', lambda a: a.pop(0)),
    ('pop(99)', lambda a: a.pop(99)),
    ('pop bad index', lambda a: a.pop('x')),
    ('remove present', lambda a: a.remove(a[0])),
    ('remove absent', lambda a: a.remove(99)),
    ('del a[0]', lambda a: operator.delitem(a, 0)),
    ('del a[99]', lambda a: operator.delitem(a, 99)),
    ('del a[0:1]', lambda a: operator.delitem(a, slice(0, 1))),
    ('del a[0:0]', lambda a: operator.delitem(a, slice(0, 0))),
    ('del a[::2]', lambda a: operator.delitem(a, slice(None, None, 2))),
    ('del a[5:9:2]', lambda a: operator.delitem(a, slice(5, 9, 2))),
    ('a[0:1] = a (grow)', lambda a: operator.setitem(a, slice(0, 1), a)),
    ('a[0:2] = a[0:1] (shrink)', lambda a: operator.setitem(a, slice(0, 2), a[0:1])),
    ('a[0:1] = a[1:2] (same)', lambda a: operator.setitem(a, slice(0, 1), a[1:2])),
    ('a[:] = a (same)', lambda a: operator.setitem(a, slice(None), a)),
    ('a[1:1] = empty', lambda a: operator.setitem(a, slice(1, 1), a[0:0])),
    ('a[0:1] = empty', lambda a: operator.setitem(a, slice(0, 1), a[0:0])),
    ('a[::2] = a[0:2] (ext same)', lambda a: operator.setitem(a, slice(None, None, 2), a[0:2])),
    ('a[::2] = a[0:1] (ext wrong)', lambda a: operator.setitem(a, slice(None, None, 2), a[0:1])),
    ('a[0:1] = list', lambda a: operator.setitem(a, slice(0, 1), [1, 2])),
    ('a[0:1] = wrong typecode', lambda a: operator.setitem(a, slice(0, 1), array.array('d', [1.0]))),
    ('a[0] = 9 (item)', lambda a: operator.setitem(a, 0, 9)),
    ('a += a', lambda a: operator.iadd(a, a)),
    ('a += empty', lambda a: operator.iadd(a, a[0:0])),
    ('a += list', lambda a: operator.iadd(a, [1])),
    ('a *= 2', lambda a: operator.imul(a, 2)),
    ('a *= 1', lambda a: operator.imul(a, 1)),
    ('a *= 0', lambda a: operator.imul(a, 0)),
    ('a *= -1', lambda a: operator.imul(a, -1)),
    ('a *= 2**31', lambda a: operator.imul(a, 2 ** 31)),
    ('a *= 2**40', lambda a: operator.imul(a, 2 ** 40)),
    ('a *= 2**62', lambda a: operator.imul(a, 2 ** 62)),
    ('a *= 10**30', lambda a: operator.imul(a, 10 ** 30)),
    ('a *= -10**30', lambda a: operator.imul(a, -10 ** 30)),
    ('a * 2 (new)', lambda a: len(a * 2)),
    ('a + a (new)', lambda a: len(a + a)),
    ('frombytes', lambda a: a.frombytes(a.tobytes())),
    ('frombytes empty', lambda a: a.frombytes(b'')),
    ('frombytes bad size', lambda a: a.frombytes(b'\x00' * (a.itemsize + 1))),
    ('fromlist', lambda a: a.fromlist([1])),
    ('fromlist empty', lambda a: a.fromlist([])),
    ('fromlist bad', lambda a: a.fromlist(['x'])),
    ('fromlist good then bad', lambda a: a.fromlist([1, 'x'])),
    ('fromlist not a list', lambda a: a.fromlist((1,))),
    ('fromfile', lambda a: a.fromfile(io.BytesIO(a.tobytes()), 1)),
    ('fromfile 0', lambda a: a.fromfile(io.BytesIO(a.tobytes()), 0)),
    ('fromfile short', lambda a: a.fromfile(io.BytesIO(b''), 1)),
    ('clear', lambda a: a.clear()),
    ('byteswap', lambda a: a.byteswap()),
    ('reverse', lambda a: a.reverse()),
    ('tolist', lambda a: len(a.tolist())),
    ('buffer_info', lambda a: a.buffer_info()[1]),
    ('copy', lambda a: len(copy.copy(a))),
    ('deepcopy', lambda a: len(copy.deepcopy(a))),
    ('pickle', lambda a: len(pickle.loads(pickle.dumps(a)))),
]
for label, op in ops:
    a = array.array('i', [1, 2, 3])
    m = memoryview(a)
    before = a.tolist()
    try:
        r = op(a)
        r = 'array' if isinstance(r, array.array) else r
        out = '-> %r' % (r,)
    except BaseException as e:
        out = '!! %s: %s' % (type(e).__name__, e)
    print(label, out, '| unchanged' if a.tolist() == before else '| now %r' % a.tolist(), '| view', m.tolist())
    m.release()
    show('  released: append', lambda: (a.append(4), len(a))[1])

print('== 2. empty array exported')
for label, op in [('append', lambda a: a.append(1)), ('clear', lambda a: a.clear()), ('pop', lambda a: a.pop()),
                  ('extend []', lambda a: a.extend([])), ('a *= 3', lambda a: operator.imul(a, 3)),
                  ('a *= 0', lambda a: operator.imul(a, 0)), ('frombytes', lambda a: a.frombytes(b'\x00' * 4)),
                  ('del a[:]', lambda a: operator.delitem(a, slice(None))), ('fromlist []', lambda a: a.fromlist([]))]:
    a = array.array('i')
    m = memoryview(a)
    show('empty ' + label, lambda: (lambda r: 'array' if isinstance(r, array.array) else r)(op(a)))
    m.release()

print('== 3. unicode array')
tcu = 'w' if 'w' in array.typecodes else 'u'
a = array.array(tcu, 'ab')
m = memoryview(a)
show('fromunicode', lambda: a.fromunicode('c'))
show("fromunicode ''", lambda: a.fromunicode(''))
show('fromunicode not str', lambda: a.fromunicode(1))
show('unchanged', lambda: a.tounicode())
m.release()
show('released: fromunicode', lambda: (a.fromunicode('cd'), a.tounicode())[1])

print('== 4. when the export ends')
a = array.array('i', [1, 2, 3])
m = memoryview(a)
show('exported: append', lambda: a.append(1))
m.release()
show('released: append', lambda: (a.append(4), a.tolist())[1])
show('released view use', lambda: m[0])
show('release twice', lambda: m.release())
with memoryview(a) as m:
    show('with: append', lambda: a.append(1))
show('after with: append', lambda: (a.append(5), a.tolist())[1])
m = memoryview(a); m2 = m[1:]; m.release()
show('parent released, slice alive: append', lambda: a.append(1))
show('slice still reads', lambda: m2.tolist())
m2.release()
show('slice released: append', lambda: (a.append(6), len(a))[1])
m = memoryview(a); m3 = m.cast('B'); m.release()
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
show('both released: append', lambda: (a.append(7), len(a))[1])
m = memoryview(a); e = m[0:0]; m.release()
show('empty slice alive: append', lambda: a.append(1))
e.release()
m = memoryview(a); c = m[1:]
show('release with a child alive', lambda: m.release())
show('child alive: append', lambda: a.append(1))
show('released parent: a[0] = 9', lambda: (operator.setitem(a, 0, 9), c[0])[1])
c.release()
show('child released: append', lambda: (a.append(8), len(a))[1])
show('bytes(a) leaves no export', lambda: (bytes(a) and None, a.append(8), len(a))[2])
show('BytesIO.write leaves no export', lambda: (io.BytesIO().write(a), a.append(9), len(a))[2])
v = a.__buffer__(0)
show('array.__buffer__', lambda: type(v).__name__)
show('__buffer__ exported: append', lambda: a.append(1))
show('__release_buffer__', lambda: a.__release_buffer__(v))
show('after __release_buffer__: append', lambda: (a.append(10), len(a))[1])
show('view after __release_buffer__', lambda: v[0])
v = a.__buffer__(0); v2 = v[1:]
show('__release_buffer__ with a slice alive', lambda: a.__release_buffer__(v))
show('slice of __buffer__ alive: append', lambda: a.append(1))
v2.release()
show('slice of __buffer__ released: append', lambda: (a.append(11), len(a))[1])
v = a.__buffer__(1)
show('__buffer__(writable flag)', lambda: v.readonly)
v.release()
show('after release: pop', lambda: a.pop())

print('== 5. subclass')
class A(array.array):
    pass
a = A('i', [1, 2])
m = memoryview(a)
show('subclass format', lambda: (m.format, m.itemsize, m.obj is a))
show('subclass exported: append', lambda: a.append(1))
show('subclass exported: extend', lambda: a.extend([1]))
m.release()
show('subclass released: append', lambda: (a.append(3), a.tolist())[1])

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
                  ('insert index', lambda a, r: a.insert(r, 7)), ('pop', lambda a, r: a.pop(r)),
                  ('del a[i]', lambda a, r: operator.delitem(a, r)),
                  ('del a[i:]', lambda a, r: operator.delitem(a, slice(r, None))),
                  ('a[i:] = empty', lambda a, r: operator.setitem(a, slice(r, None), a[0:0])),
                  ('a *= n', lambda a, r: operator.imul(a, r)), ('extend', lambda a, r: a.extend([r])),
                  ('fromlist', lambda a, r: a.fromlist([r]))]:
    a = array.array('i', [1, 2, 3])
    r = Rel(memoryview(a), 2)
    show('released by __index__: ' + label, lambda: (op(a, r), a.tolist(), r.calls)[1:])
    a = array.array('i', [1, 2, 3])
    m = memoryview(a)
    r = Rel(memoryview(b'x'), 2)   # releases another view: the array stays exported
    show('kept: ' + label, lambda: (op(a, r), a.tolist())[1])
    show('kept: ' + label + ' calls', lambda: r.calls)
    m.release()

print('== 7. a *= n, not exported')
for n in (2 ** 62, 10 ** 30, -10 ** 30):
    a = array.array('i', [1, 2, 3])
    show('a *= %d' % n, lambda: len(operator.imul(a, n)))

print('== 8. index and slice TypeError texts (Q1b T7)')
a = array.array('i', [1, 2, 3])
show("a['x']", lambda: a['x'])
show('a[1.0]', lambda: a[1.0])
show('a[None]', lambda: a[None])
show("a['x':]", lambda: a['x':])
show('a[1.0:]', lambda: a[1.0:])
show("a[::'x']", lambda: a[::'x'])
show('a[::0]', lambda: a[::0])
show("a['x'] = 1", lambda: operator.setitem(a, 'x', 1))
show('a[1.0] = 1', lambda: operator.setitem(a, 1.0, 1))
show("a['x':] = a", lambda: operator.setitem(a, slice('x', None), a))
show('a[1.0:] = a', lambda: operator.setitem(a, slice(1.0, None), a))
show("a['x':] = [1]", lambda: operator.setitem(a, slice('x', None), [1]))
show('a[::0] = a', lambda: operator.setitem(a, slice(None, None, 0), a))
show("del a['x']", lambda: operator.delitem(a, 'x'))
show("del a['x':]", lambda: operator.delitem(a, slice('x', None)))
show('del a[1.0:]', lambda: operator.delitem(a, slice(1.0, None)))
show('del a[::0]', lambda: operator.delitem(a, slice(None, None, 0)))
show('a[(1, 2)]', lambda: a[1, 2])
show('a[0:1] = [1]', lambda: operator.setitem(a, slice(0, 1), [1]))
show('a[0] = None', lambda: operator.setitem(a, 0, None))
show('a.pop(x)', lambda: a.pop('x'))
show('a.insert(x, 1)', lambda: a.insert('x', 1))
show('a[index obj]', lambda: a[type('I', (), {'__index__': lambda self: 1})()])
show('a[index obj:]', lambda: a[type('I', (), {'__index__': lambda self: 1})():].tolist())
show('a[2**70]', lambda: a[2 ** 70])
show('a[2**70:]', lambda: a[2 ** 70:].tolist())
show('unchanged', lambda: a.tolist())
m = memoryview(a)
show("exported del a['x':]", lambda: operator.delitem(a, slice('x', None)))
show("exported a['x':] = a", lambda: operator.setitem(a, slice('x', None), a))
m.release()
show('a *= 2**31', lambda: operator.imul(array.array('i'), 2 ** 31).tolist())
show('a *= 10**30 empty', lambda: operator.imul(array.array('i'), 10 ** 30).tolist())
show('a *= 10**30', lambda: operator.imul(array.array('i', [1]), 10 ** 30))
show('a * 10**30', lambda: array.array('i', [1]) * 10 ** 30)
show('a * 10**30 empty', lambda: array.array('i') * 10 ** 30)
show('a * -10**30', lambda: array.array('i', [1]) * -10 ** 30)
show('10**30 * a', lambda: 10 ** 30 * array.array('i', [1]))

print('== fix round 1: zero step before start/stop types')
b = array.array('i', [1, 2, 3])
for label, sl in (("'x'::0", slice('x', None, 0)), ("1:'x':0", slice(1, 'x', 0)), ("::0", slice(None, None, 0)), ("'x'::'y'", slice('x', None, 'y')),
                  ("::0.5", slice(None, None, 0.5)), ("'x':'y':0", slice('x', 'y', 0)), ("1:2:0", slice(1, 2, 0)), ("0:1:False", slice(0, 1, False))):
    show('get ' + label, lambda: b[sl])
    show('set ' + label, lambda: operator.setitem(b, sl, array.array('i', [9])))
    show('del ' + label, lambda: operator.delitem(b, sl))
show('unchanged 2', lambda: b.tolist())

print('== fix round 2: a step whose __index__ gives 0 comes before the start and stop checks')
idx_calls = []
class Z:
    def __index__(self):
        idx_calls.append('Z')
        return 0
class XI:
    def __index__(self):
        idx_calls.append('XI')
        return 1
class One:
    def __index__(self):
        idx_calls.append('One')
        return 1
c = array.array('i', [1, 2, 3, 4])
for label, sl in (("'x'::Z()", lambda: slice('x', None, Z())), ("XI():'x':Z()", lambda: slice(XI(), 'x', Z())),
                  ("'x'::One()", lambda: slice('x', None, One())), ("XI():XI():One()", lambda: slice(XI(), XI(), One())),
                  ("::Z()", lambda: slice(None, None, Z()))):
    for kind, op in (('get', lambda s: c[s]), ('set', lambda s: operator.setitem(c, s, array.array('i', [9]))), ('del', lambda s: operator.delitem(c, s))):
        del idx_calls[:]
        show(kind + ' ' + label, lambda: (op(sl()), list(idx_calls)))
show('unchanged 3', lambda: c.tolist())
