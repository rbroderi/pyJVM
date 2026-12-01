# C1 ticket 9: PEP 688, a class's __buffer__/__release_buffer__ seen by the native consumers
# (plan 3.7). Flags are printed where pyJVM passes CPython's value; elsewhere only the
# result and the number of acquire/release calls.
import array
import binascii
import collections.abc
import hashlib
import inspect
import io
import struct
import sys


class Buf:
    def __init__(self, data=b'buf'):
        self.data = data
        self.flags = []
        self.released = 0

    def __buffer__(self, flags):
        self.flags.append(flags)
        return memoryview(self.data)

    def __release_buffer__(self, view):
        self.released += 1


def show(label, fn, with_flags=True):
    b = Buf()
    try:
        out = repr(fn(b))
    except Exception as e:
        out = 'raises %s: %s' % (type(e).__name__, e)
    counts = (b.flags if with_flags else len(b.flags), b.released)
    print(label, out, counts)


show('bytes', lambda b: bytes(b))
show('bytearray', lambda b: bytearray(b))
show('bytes.__new__', lambda b: bytes.__new__(bytes, b))
show('concat', lambda b: b'x' + b)
show('concat bytearray', lambda b: bytearray(b'x') + b)
show('join one', lambda b: b''.join([b]))
show('startswith', lambda b: b'buffer'.startswith(b))
show('endswith', lambda b: b'xbuf'.endswith(b))
show('find', lambda b: b'abufc'.find(b))
show('replace', lambda b: b'abufc'.replace(b, b'-'))
show('hexlify', lambda b: binascii.hexlify(b), False)
show('BytesIO.write', lambda b: io.BytesIO().write(b), False)
show('sha256', lambda b: hashlib.sha256(b).hexdigest()[:12], False)
show('struct.unpack', lambda b: struct.unpack('3s', b), False)
show('struct.unpack error', lambda b: struct.unpack('4s', b), False)
show('int.from_bytes', lambda b: int.from_bytes(b, 'big'))    # flags 284 before 3.15, 0 on 3.15


def extend(b):
    ba = bytearray(b'x')
    ba.extend(b)
    return ba


show('bytearray.extend', extend)
show('str decode', lambda b: str(b, 'ascii'))
show('in', lambda b: b in b'abufc')
show('not in', lambda b: b in b'xyz')

two = Buf(), Buf(b'fer')
print('join two', b'-'.join(two), [(x.flags, x.released) for x in two])

# memoryview(obj): flags 284 (PyBUF_FULL_RO); released through release() or __exit__, once
b = Buf()
m = memoryview(b)
print('memoryview', b.flags, b.released, m.tobytes(), bytes(m), m.obj is b, m.readonly, len(m))
m.release()
print('released', b.released)
m.release()
print('released twice', b.released)
b = Buf()
with memoryview(b) as m:
    print('with', bytes(m), b.released)
print('after with', b.released)
b = Buf()
with memoryview(b) as m:
    m.release()
print('release inside with', b.released)


class BufBad:
    def __buffer__(self, flags):
        return b'not a view'


class BufRaise:
    def __buffer__(self, flags):
        raise KeyError('k')


class Both:
    def __init__(self):
        self.calls = []

    def __bytes__(self):
        self.calls.append('bytes')
        return b'dunder'

    def __buffer__(self, flags):
        self.calls.append('buffer')
        return memoryview(b'buf')


for label, fn in [('bad bytes', lambda: bytes(BufBad())), ('bad memoryview', lambda: memoryview(BufBad())),
                  ('bad concat', lambda: b'x' + BufBad()),
                  ('bad hexlify', lambda: binascii.hexlify(BufBad())),
                  ('raise bytes', lambda: bytes(BufRaise())), ('raise memoryview', lambda: memoryview(BufRaise())),
                  ('raise concat', lambda: b'x' + BufRaise()), ('raise hexlify', lambda: binascii.hexlify(BufRaise()))]:
    try:
        print(label, repr(fn()))
    except Exception as e:
        print(label, type(e).__name__, e)

both = Both()
print('both', bytes(both), both.calls)
both = Both()
print('both bytearray', bytearray(both), both.calls)


class RR:
    def __buffer__(self, flags):
        return memoryview(b'rr')

    def __release_buffer__(self, view):
        raise ValueError('rel')


seen = []
old_hook = sys.unraisablehook
sys.unraisablehook = lambda u: seen.append((u.err_msg, type(u.exc_value).__name__, str(u.exc_value), u.object))
try:
    print('release raises bytes', bytes(RR()))
    print('release raises concat', b'x' + RR())
    print('release raises hexlify', binascii.hexlify(RR()))
    m = memoryview(RR())
    m.release()
    print('release raises memoryview', len(seen))
finally:
    sys.unraisablehook = old_hook
for s in seen:
    print('unraisable', s)

# the builtin buffer types export __buffer__
for v in [b'ab', bytearray(b'ab'), memoryview(b'ab'), array.array('b', b'ab')]:
    t = type(v)
    mv = v.__buffer__(0)
    print(t.__name__, type(mv).__name__, bytes(mv), '__buffer__' in t.__dict__,
          hasattr(t, '__release_buffer__'), isinstance(v, collections.abc.Buffer))
print(bytes(b'ab'.__buffer__(0)))
ba = bytearray(b'ab')
v = ba.__buffer__(1)
print(v.readonly, ba.__release_buffer__(v))
for label, fn in [('no flags', lambda: b'a'.__buffer__()), ('str flags', lambda: b'a'.__buffer__('x')),
                  ('big flags', lambda: b'a'.__buffer__(2 ** 40)), ('bytes writable', lambda: b'a'.__buffer__(1)),
                  ('view writable', lambda: memoryview(b'a').__buffer__(1)),
                  ('release no view', lambda: bytearray(b'a').__release_buffer__()),
                  ('release int', lambda: bytearray(b'a').__release_buffer__(1)),
                  ('release other', lambda: bytearray(b'a').__release_buffer__(memoryview(b'b'))),
                  ('array no flags', lambda: array.array('b', b'a').__buffer__())]:
    try:
        print(label, repr(fn()))
    except Exception as e:
        print(label, type(e).__name__, e)
print(isinstance(Buf(), collections.abc.Buffer), issubclass(Buf, collections.abc.Buffer))
print(isinstance(1, collections.abc.Buffer), isinstance('s', collections.abc.Buffer), isinstance(BufRaise(), collections.abc.Buffer))
print(int(inspect.BufferFlags.SIMPLE), int(inspect.BufferFlags.FULL_RO), int(inspect.BufferFlags.WRITABLE))


# A Python __buffer__ on a subclass of bytes, bytearray or array.array: CPython's consumers call it, except that a bytes
# subclass is read as bytes by bytes(), startswith, str(o, enc) and (before 3.15) int.from_bytes.
def sub_extend(o):
    ba = bytearray()
    ba.extend(o)
    return ba


def sub_iadd(o):
    ba = bytearray(b'x')
    ba += o
    return ba


def sub_memoryview(o):
    with memoryview(o) as m:
        return m.tobytes()


SUB_CONSUMERS = [
    ('bytes()', lambda o: bytes(o), True), ('bytearray()', lambda o: bytearray(o), True),
    ('memoryview()', sub_memoryview, True), ('join', lambda o: b''.join([o]), True),
    ('concat', lambda o: b'x' + o, True), ('startswith', lambda o: b'zzz'.startswith(o), True),
    ('find', lambda o: b'azz'.find(o), True), ('in', lambda o: o in b'azzb', True),
    ('hexlify', lambda o: binascii.hexlify(o), True), ('struct', lambda o: struct.unpack('2s', o), True),
    ('BytesIO', lambda o: io.BytesIO().write(o), False), ('sha256', lambda o: hashlib.sha256(o).hexdigest()[:8], True),
    ('from_bytes', lambda o: int.from_bytes(o, 'big'), True), ('str dec', lambda o: str(o, 'ascii'), True),
    ('extend', sub_extend, True), ('iadd', sub_iadd, True),
]


def make_sub(base):
    class Sub(base):
        def __buffer__(self, flags):
            type(self).log.append(flags)
            return memoryview(b'zz')

        def __release_buffer__(self, view):
            type(self).log.append('rel')
    return Sub


for base, args in [(bytes, (b'ab',)), (bytearray, (b'ab',)), (array.array, ('b', b'ab'))]:
    cls = make_sub(base)
    for label, fn, with_flags in SUB_CONSUMERS:
        cls.log = []
        try:
            out = repr(fn(cls(*args)))
        except Exception as e:
            out = 'raises %s: %s' % (type(e).__name__, e)
        log = cls.log if with_flags else (len(cls.log), cls.log.count('rel'))
        print('sub', base.__name__, label, out, log)


# __buffer__ set on the class afterwards, and deleted again
class Late(bytearray):
    pass


late = Late(b'ab')
print('late before', bytes(late))
Late.__buffer__ = lambda self, flags: memoryview(b'LL')
print('late set', bytes(late), b''.join([late]))
del Late.__buffer__
print('late deleted', bytes(late))

# CPython's managed buffer: views derived from memoryview(obj) keep the export until the last one is released
LOG = []


class LBuf:
    def __init__(self, name='b', data=b'buf'):
        self.name = name
        self.data = data
        self.ret = None

    def __buffer__(self, flags):
        LOG.append(('get', self.name, flags))
        self.ret = memoryview(self.data)
        return self.ret

    def __release_buffer__(self, view):
        LOG.append(('rel', self.name, view is self.ret))


def step(label, fn):
    del LOG[:]
    try:
        out = repr(fn())
    except Exception as e:
        out = 'raises %s: %s' % (type(e).__name__, e)
    print(label, out, LOG)


def derived(make):
    def run():
        m1 = memoryview(LBuf())
        m2 = make(m1)
        LOG.append('m1.release')
        m1.release()
        LOG.append('m2 read')
        r = m2.tobytes()
        LOG.append('m2.release')
        m2.release()
        return r
    return run


step('derived memoryview', derived(lambda m: memoryview(m)))
step('derived slice', derived(lambda m: m[1:]))
step('derived cast', derived(lambda m: m.cast('B')))


def release_then_use():
    m = memoryview(LBuf())
    m.release()
    return m.tobytes()


step('release then use', release_then_use)


def released_parent():
    m = memoryview(LBuf())
    m.release()
    return memoryview(m)


step('memoryview of released', released_parent)


def ret_after():
    b = LBuf()
    bytes(b)
    first = b.ret
    return first.tobytes(), b'-' + b, first.tobytes()


step('returned view stays usable', ret_after)


class Released:
    def __buffer__(self, flags):
        m = memoryview(b'xx')
        m.release()
        return m


step('released view bytes', lambda: bytes(Released()))
step('released view concat', lambda: b'a' + Released())
step('released view memoryview', lambda: memoryview(Released()))


class Outer:
    def __buffer__(self, flags):
        LOG.append(('get', 'outer', flags))
        return memoryview(LBuf('inner'))

    def __release_buffer__(self, view):
        LOG.append(('rel', 'outer'))


def nested_mv():
    m = memoryview(Outer())
    LOG.append('release')
    m.release()
    return 1


def outer_log():
    # the inner view goes back when CPython frees it (reference counting); pyJVM never sees that, so it is not shown
    return [e for e in LOG if not (isinstance(e, tuple) and e[:2] == ('rel', 'inner'))]


def nested(fn):
    def run():
        r = fn()
        return r, outer_log()
    return run


def step_nested(label, fn):
    del LOG[:]
    try:
        out = repr(fn())
    except Exception as e:
        out = 'raises %s: %s' % (type(e).__name__, e)
    print(label, out)


step_nested('nested bytes', nested(lambda: bytes(Outer())))
step_nested('nested concat', nested(lambda: b'x' + Outer()))
step_nested('nested memoryview', nested(nested_mv))


# an exporter that keeps the view it returns and hands it out again: CPython never releases that view
class Cache:
    def __init__(self):
        self.mv = memoryview(LBuf('inner', b'cache'))

    def __buffer__(self, flags):
        LOG.append(('get', 'cache', flags))
        return self.mv

    def __release_buffer__(self, view):
        LOG.append(('rel', 'cache', view is self.mv))


def cached():
    c = Cache()
    return bytes(c), bytes(c), c.mv.tobytes(), b'-'.join([c]), b'+' + c, c.mv.tobytes(), outer_log()


step_nested('cached view', cached)


# the fill byte of center/ljust/rjust is read by type, not through __buffer__
class SB(bytes):
    def __buffer__(self, flags):
        return memoryview(b'Z')


class SA(bytearray):
    def __buffer__(self, flags):
        return memoryview(b'Z')


for label, fn in [('center', lambda: b'a'.center(3, SB(b'b'))), ('ljust', lambda: b'a'.ljust(3, SB(b'b'))),
                  ('rjust', lambda: b'a'.rjust(3, SB(b'b'))), ('center sa', lambda: b'a'.center(3, SA(b'b'))),
                  ('ba center', lambda: bytearray(b'a').center(3, SB(b'b'))),
                  ('ba rjust sa', lambda: bytearray(b'a').rjust(3, SA(b'b'))),
                  ('split sb', lambda: b'aZb'.split(SB(b'q'))), ('count sb', lambda: b'aZZ'.count(SB(b'q')))]:
    try:
        print('fill', label, repr(fn()))
    except Exception as e:
        print('fill', label, type(e).__name__, e)


# a released memoryview: equal only to itself, its repr, its cached hash, and the consumers' own TypeErrors
mb = memoryview(b'ab')
hb = hash(mb)
mb.release()
mc = memoryview(b'cd')
mc.release()
ba_rel = bytearray(b'x')


def hash_rw():
    m = memoryview(bytearray(b'ab'))
    m.release()
    return hash(m)


def rel_iadd():
    global ba_rel
    ba_rel += mc
    return ba_rel


for label, fn in [('eq bytes', lambda: mc == b'cd'), ('eq mv', lambda: mc == memoryview(b'cd')),
                  ('eq rev', lambda: b'cd' == mc), ('eq self', lambda: mc == mc), ('ne bytes', lambda: mc != b'cd'),
                  ('repr', lambda: repr(mc).startswith('<released memory at 0x')),
                  ('str', lambda: str(mc).startswith('<released memory at 0x')),
                  ('hash cached', lambda: hash(mb) == hb), ('hash uncached', lambda: hash(mc)),
                  ('concat', lambda: b'x' + mc), ('ba concat', lambda: bytearray(b'x') + mc),
                  ('join', lambda: b''.join([mc])), ('extend', lambda: bytearray().extend(mc)),
                  ('decode', lambda: str(mc, 'ascii')), ('iadd', rel_iadd),
                  ('obj', lambda: mc.obj), ('readonly', lambda: mc.readonly), ('format', lambda: mc.format),
                  ('itemsize', lambda: mc.itemsize), ('ndim', lambda: mc.ndim), ('nbytes', lambda: mc.nbytes),
                  ('tobytes', lambda: mc.tobytes()), ('release again', lambda: mc.release()),
                  ('in list', lambda: mc in [memoryview(b'cd'), mc]), ('in list bytes', lambda: mc in [b'cd', mc]),
                  ('in tuple', lambda: mc in (b'cd', mc)), ('not in', lambda: mc in [b'cd', memoryview(b'cd')]),
                  ('bytes in', lambda: b'cd' in [mc]), ('hash rw', hash_rw),
                  ('count', lambda: mc.count(99)), ('index', lambda: mc.index(99)), ('unknown', lambda: mc.nosuch())]:
    try:
        print('released mv', label, repr(fn()))
    except Exception as e:
        print('released mv', label, type(e).__name__, e)


# a builtin base before a Python mixin shadows the mixin's __buffer__; after it, the mixin's is used
class Mix:
    def __buffer__(self, flags):
        return memoryview(b'mix')


class MI2(bytes, Mix):
    pass


class MI3(Mix, bytes):
    pass


class MA2(bytearray, Mix):
    pass


for cls in [MI2, MI3, MA2]:
    print('mixin', cls.__name__, b''.join([cls(b'q')]), b'x' + cls(b'q'), bytes(memoryview(cls(b'q'))))


# a builtin __release_buffer__ (array, bytearray) next to a Python __buffer__ is not called
class A2(Mix, array.array):
    pass


class BA2(Mix, bytearray):
    pass


class OwnA(array.array):
    def __buffer__(self, flags):
        return memoryview(b'own')


class OwnBA(bytearray):
    def __buffer__(self, flags):
        return memoryview(b'own')


hook_seen = []
old_hook = sys.unraisablehook
sys.unraisablehook = lambda u: hook_seen.append((u.err_msg, type(u.exc_value).__name__))
try:
    for make in [lambda: A2('b', b'q'), lambda: BA2(b'q'), lambda: OwnA('b', b'q'), lambda: OwnBA(b'q')]:
        del hook_seen[:]
        o = make()
        r = [bytes(o), b''.join([o]), b'x' + o]
        m = memoryview(o)
        r.append(m.tobytes())
        m.release()
        print('builtin release', type(o).__name__, r, hook_seen)
finally:
    sys.unraisablehook = old_hook


# bytes.translate reads a bytes-subclass table by type, its delete argument and any other table through the buffer
TABLE = bytes(range(256))
REV = bytes(reversed(range(256)))


class TB(bytes):
    def __buffer__(self, flags):
        return memoryview(REV)


class TA(bytearray):
    def __buffer__(self, flags):
        return memoryview(REV)


class TBuf:
    def __buffer__(self, flags):
        return memoryview(REV)


class DelB(bytes):
    def __buffer__(self, flags):
        return memoryview(b'b')


class DelBA(bytearray):
    def __buffer__(self, flags):
        return memoryview(b'b')


for label, fn in [('TB', lambda: b'ab'.translate(TB(TABLE))), ('TB del', lambda: b'ab'.translate(TB(TABLE), b'a')),
                  ('TA', lambda: b'ab'.translate(TA(TABLE))), ('TBuf', lambda: b'ab'.translate(TBuf())),
                  ('ba TB', lambda: bytearray(b'ab').translate(TB(TABLE))),
                  ('ba TA', lambda: bytearray(b'ab').translate(TA(TABLE))),
                  ('del sub', lambda: b'ab'.translate(None, DelB(b'a'))),
                  ('ba del sub', lambda: bytearray(b'ab').translate(None, DelB(b'a'))),
                  ('del sub ba', lambda: b'ab'.translate(None, DelBA(b'a'))),
                  ('TB del sub', lambda: b'ab'.translate(TB(TABLE), DelB(b'a')))]:
    try:
        print('translate', label, repr(fn()))
    except Exception as e:
        print('translate', label, type(e).__name__, e)


# join of a non-exporter: CPython's own text
class Sub:
    pass


for o in [Sub(), 1, 'a']:
    try:
        b''.join([b'a', o])
    except TypeError as e:
        print('join non-exporter', e)


# errors that CPython's consumers replace with their own text (a KeyError, a non-view, a strided view)
class Raise:
    def __buffer__(self, flags):
        raise KeyError('k')


class Bad:
    def __buffer__(self, flags):
        return 5


class Strided:
    def __buffer__(self, flags):
        return memoryview(b'abcdef')[::2]


def err_extend(o):
    bytearray().extend(o)


def err_iadd(o):
    ba = bytearray(b'x')
    ba += o
    return ba


for cls in [Raise, Bad, Strided]:
    for label, fn in [('join', lambda o: b''.join([o])), ('startswith', lambda o: b'a'.startswith(o)),
                      ('endswith', lambda o: b'a'.endswith(o)), ('str', lambda o: str(o, 'ascii')),
                      ('extend', err_extend), ('iadd', err_iadd)]:
        try:
            print('error', cls.__name__, label, repr(fn(cls())))
        except Exception as e:
            print('error', cls.__name__, label, type(e).__name__, e)
