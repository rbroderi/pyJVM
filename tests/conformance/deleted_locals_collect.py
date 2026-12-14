# SPDX-License-Identifier: GPL-3.0-or-later
# Q1c C3: a deleted or rebound local, a finished loop's iterator, a comprehension's temporaries and a with
# statement's manager are collectable before the function returns (P9 of work/n6/ctypes/cpython_tests.md).
# Each check runs gc.collect() three times before it looks: an array or bytearray with a live export refuses
# to resize (BufferError), and a weakref.ref to a plain object is cleared once nothing else holds it.
import array
import gc
import io
import unittest
import weakref


class O:
    pass


def collect():
    for _ in range(3):
        gc.collect()


def after(a):
    collect()
    try:
        a.append(100)
        return 'ok'
    except BufferError:
        return 'BufferError'


def alive(r):
    collect()
    return r() is not None


# --- the 17 shapes of the planner probe p14d_min.py: a view of an array, deleted, then the array is resized

OUT = []


def s1():
    a = array.array('i', range(16))
    x = memoryview(a)
    del x
    return after(a)


def s2():
    a = array.array('i', range(16))
    x = memoryview(a)
    del x
    r = 'f ' + after(a)
    return r


def s3():
    a = array.array('i', range(16))
    x = memoryview(a)
    del x
    OUT.append(after(a))
    return OUT[-1]


def s4():
    a = array.array('i', range(16))
    x = memoryview(a)
    del x
    return [1], after(a)


class K:
    out = []

    def m(self):
        a = array.array('i', range(16))
        x = memoryview(a)
        del x
        return after(a)

    def m2(self):
        a = array.array('i', range(16))
        x = memoryview(a)
        del x
        K.out.append('f ' + after(a))
        return K.out[-1]

    def m3(self):
        a = array.array('i', range(16))
        x = memoryview(a)
        self.helper(1, 1)
        del x
        return after(a)

    def helper(self, p, q):
        return p == q


def s6():
    a = array.array('i', range(16))
    x = memoryview(a)

    class C:
        pass
    del x
    return after(a)


def s7():
    a = array.array('i', range(16))
    x = memoryview(a)
    info = []

    def inner():
        return info
    del x
    return after(a)


def s8():
    a = array.array('i', range(16))
    x = memoryview(a)
    del x
    K.out.append('f ' + after(a))
    return K.out[-1]


def s9():
    a = array.array('i', range(16))
    x = memoryview(a)
    del x
    print('s9 inline', after(a))
    return 'printed'


def s10():
    a = array.array('i', range(16))
    x = memoryview(a)
    x = None
    return 'f ' + after(a)


def s11():
    a = array.array('i', range(16))
    memoryview(a)
    return 'f ' + after(a)


def s12():
    a = array.array('i', range(16))
    x = memoryview(a)
    del x
    t = after(a)
    return 'f ' + t


def s13():
    a = array.array('i', range(16))
    x = memoryview(a)
    x.release()
    del x
    return 'f ' + after(a)


def s14():
    a = bytearray(16)
    x = memoryview(a)
    del x
    gc.collect()
    try:
        a.append(1)
        return 'f ' + 'ok'
    except BufferError:
        return 'BufferError'


def s15():
    a = bytearray(16)
    x = memoryview(a)
    del x
    return 'f ' + after(a)


for f in (s1, s2, s3, s4, K().m, K().m2, K().m3, s6, s7, s8, s9, s10, s11, s12, s13, s14, s15):
    try:
        print(f.__name__, '->', f())
    except BaseException as e:
        print(f.__name__, '!!', type(e).__name__ + ':', e)


# --- loop iterators, comprehension temporaries, rebound arguments, with managers


def loop_var():
    rs = []
    for o in [O(), O()]:
        rs.append(weakref.ref(o))
    del o
    return [alive(r) for r in rs]


def loop_break():
    rs = []
    for o in [O(), O(), O()]:
        rs.append(weakref.ref(o))
        if len(rs) == 2:
            break
    del o
    return [alive(r) for r in rs]


def loop_else():
    rs = []
    for o in [O(), O()]:
        rs.append(weakref.ref(o))
    else:
        del o
        inside = [alive(r) for r in rs]
    return inside


def loop_view():
    a = bytearray(8)
    for x in [memoryview(a)]:
        pass
    del x
    return after(a)


def nested_loops():
    rs = []
    for i in range(2):
        for o in [O()]:
            rs.append(weakref.ref(o))
        del o
    return [alive(r) for r in rs]


class M:
    def comp_deleted(self):
        r = [O() for _ in range(2)]
        refs = [weakref.ref(o) for o in r]
        del r
        return [alive(x) for x in refs]

    def comp_view_deleted(self):
        a = array.array('i', range(4))
        views = [memoryview(a) for _ in range(2)]
        del views
        return after(a)

    def comp_target(self):
        objs = [O(), O()]
        refs = [weakref.ref(o) for o in objs]
        n = len([o for o in objs])
        del objs
        return n, [alive(x) for x in refs]

    def set_dict_comp(self):
        objs = [O(), O()]
        refs = [weakref.ref(o) for o in objs]
        s = {o for o in objs}
        d = {i: o for i, o in enumerate(objs)}
        del objs, s, d
        return [alive(x) for x in refs]

    # The argument rows pass a factory and rebind the parameter to what it makes: an object the caller passes
    # directly is also held by the runtime's call helpers until the call returns (a known gap, see JVM_BACKEND.md).
    def arg_rebound(self, value):
        value = value()
        r = weakref.ref(value)
        value = None
        return alive(r)

    def arg_view_rebound(self, a, view):
        view = view(a)
        view = None
        return after(a)

    def arg_deleted(self, value):
        value = value()
        r = weakref.ref(value)
        del value
        return alive(r)

    def with_manager(self):
        cm = Manager()
        r = weakref.ref(cm)
        with cm:
            pass
        del cm
        return alive(r)

    def with_temporary_manager(self):
        refs = []
        with Manager(refs):
            pass
        return alive(refs[0])

    def with_suppressed(self):
        refs = []
        with Manager(refs, suppress=True):
            raise ValueError(O())
        return alive(refs[0])

    def with_view_manager(self):
        a = bytearray(8)
        with memoryview(a):
            pass
        return after(a)

    def unpacked(self):
        objs = [O(), O()]
        refs = [weakref.ref(o) for o in objs]
        p, q = objs
        del objs, p, q
        return [alive(x) for x in refs]

    def attribute_store(self):
        holder = O()
        o = O()
        r = weakref.ref(o)
        holder.value = o
        del o
        holder.value = None
        return alive(r)

    def compared(self):
        o = O()
        r = weakref.ref(o)
        same = o == o
        inside = o in [o]
        del o
        return same, inside, alive(r)

    def chained(self):
        o = O()
        r = weakref.ref(o)
        flag = 1 < 2 < 3 and (o is o is o)
        del o
        return flag, alive(r)

    def plain_object(self):
        o = O()
        r = weakref.ref(o)
        del o
        return alive(r)

    def bytearray_view(self):
        a = bytearray(8)
        x = memoryview(a)
        del x
        return after(a)


class Manager:
    def __init__(self, refs=None, suppress=False):
        self.suppress = suppress
        if refs is not None:
            refs.append(weakref.ref(self))

    def __enter__(self):
        return None

    def __exit__(self, et, ev, tb):
        return self.suppress


def arg_rebound_plain(value):
    value = value()
    r = weakref.ref(value)
    value = None
    return alive(r)


def closure_arg(value):
    value = value()
    r = weakref.ref(value)
    value = None

    def inner():
        return r
    return alive(inner())


def lambda_arg():
    f = lambda v: (weakref.ref(v()), [lambda: 0])[0]
    return alive(f(O))


def generator_loop():
    def gen():
        for o in [O(), O()]:
            yield weakref.ref(o)
        del o
        yield None
    g = gen()
    refs = [next(g), next(g)]
    next(g)
    return [alive(r) for r in refs]


class Delegate:
    def __init__(self, refs):
        refs.append(weakref.ref(self))
        self.left = 1

    def __iter__(self):
        return self

    def __next__(self):
        if self.left:
            self.left -= 1
            return 'step'
        raise StopIteration


def generator_yield_from():
    refs = []

    def outer():
        yield from Delegate(refs)
        yield None
    g = outer()
    first = next(g)
    next(g)
    return first, alive(refs[0])


m = M()
rows = [
    ('loop_var', loop_var),
    ('loop_break', loop_break),
    ('loop_else', loop_else),
    ('loop_view', loop_view),
    ('nested_loops', nested_loops),
    ('comp_deleted', m.comp_deleted),
    ('comp_view_deleted', m.comp_view_deleted),
    ('comp_target', m.comp_target),
    ('set_dict_comp', m.set_dict_comp),
    ('arg_rebound', lambda: m.arg_rebound(O)),
    ('arg_view_rebound', lambda: m.arg_view_rebound(bytearray(8), memoryview)),
    ('arg_deleted', lambda: m.arg_deleted(O)),
    ('arg_rebound_plain', lambda: arg_rebound_plain(O)),
    ('closure_arg', lambda: closure_arg(O)),
    ('lambda_arg', lambda_arg),
    ('with_manager', m.with_manager),
    ('with_temporary_manager', m.with_temporary_manager),
    ('with_suppressed', m.with_suppressed),
    ('with_view_manager', m.with_view_manager),
    ('unpacked', m.unpacked),
    ('attribute_store', m.attribute_store),
    ('compared', m.compared),
    ('chained', m.chained),
    ('plain_object', m.plain_object),
    ('bytearray_view', m.bytearray_view),
    ('generator_loop', generator_loop),
    ('generator_yield_from', generator_yield_from),
]
for label, fn in rows:
    try:
        print(label, '->', repr(fn()))
    except BaseException as e:
        print(label, '!!', type(e).__name__ + ':', e)


# --- unittest shapes of the planner probe p14c_p9.py (test_from_buffer of test_ctypes/test_frombuffer.py)


class Base:
    def __init__(self, expected):
        self.expected = expected

    def handle(self, args, kwargs):
        try:
            callable_obj, *args = args
            with self:
                callable_obj(*args, **kwargs)
        finally:
            self = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, tb):
        if exc_type is None:
            raise AssertionError('not raised')
        if not issubclass(exc_type, self.expected):
            return False
        self.exception = exc_value.with_traceback(None)
        return True


class T(unittest.TestCase):
    out = []

    def test_a(self):
        a = array.array('i', range(16))
        x = memoryview(a)
        self.assertRaises(BufferError, a.append, 100)
        del x
        T.out.append('a ' + after(a))

    def test_b(self):
        a = array.array('i', range(16))
        x = memoryview(a)
        try:
            a.append(100)
        except BufferError:
            pass
        del x
        T.out.append('b ' + after(a))

    def test_c(self):
        a = array.array('i', range(16))
        x = memoryview(a)
        ctx = Base(BufferError)
        ctx.handle((a.append, 100), {})
        del x
        T.out.append('c ' + after(a))

    def test_d(self):
        a = array.array('i', range(16))
        x = memoryview(a)
        with self.assertRaises(BufferError):
            a.append(100)
        del x
        T.out.append('d ' + after(a))

    def test_e(self):
        a = array.array('i', range(16))
        x = memoryview(a)
        with self.assertRaises(ValueError):
            raise ValueError('unrelated')
        del x
        T.out.append('e ' + after(a))

    def test_f(self):
        a = array.array('i', range(16))
        x = memoryview(a)
        self.assertEqual(1, 1)
        self.assertTrue(True)
        del x
        T.out.append('f ' + after(a))

    def test_g(self):
        a = bytearray(16)
        x = memoryview(a)
        self.assertRaises(BufferError, a.append, 1)
        del x
        T.out.append('g ' + after(a))


for name in ('test_a', 'test_b', 'test_c', 'test_d', 'test_e', 'test_f', 'test_g'):
    del T.out[:]
    try:
        getattr(T(name), name)()
        print('direct', T.out)
    except BaseException as e:
        print('direct', name, '!!', type(e).__name__ + ':', e)
del T.out[:]
result = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(T))
print('runner', sorted(T.out), result.wasSuccessful())
