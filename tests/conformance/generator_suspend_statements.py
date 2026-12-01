# Suspension (await, yield, yield from) inside AugAssign, Raise, Assert, Delete
# and a with statement's context expression, in coroutines, generators and
# async generators. Every statement is compiled in this file (no exec).
import asyncio
import contextlib
import traceback


def run(coro):
    # Drive a coroutine whose awaits only ever suspend with None (asyncio.sleep(0)).
    try:
        while True:
            coro.send(None)
    except StopIteration as stop:
        return stop.value


async def v(x):
    await asyncio.sleep(0)
    return x


log = []


async def val(x):
    log.append('value')
    await asyncio.sleep(0)
    return x


def key(k):
    log.append('key')
    return k


def tgt(box):
    log.append('target')
    return box


class Box:
    x = 1

    def __init__(self):
        self.d = {'k': 1}


def line_of(exc, func):
    return traceback.extract_tb(exc.__traceback__)[-1].lineno - func.__code__.co_firstlineno


# --- AugAssign: the three target kinds --------------------------------------

async def aug_name():
    d = 1
    d += await v(2)
    return d

print('name', run(aug_name()))


async def aug_attr(b):
    b.x += await v(2)
    return b.x

b = Box()
print('attr', run(aug_attr(b)), b.x, Box.x, 'x' in b.__dict__)


async def aug_sub():
    d = {'k': 1}
    d['k'] += await v(2)
    e = {'k': 1}
    e[await v('k')] += await v(2)
    f = {'k': 1}
    f[await v('k')] += 5
    return d, e, f

print('subscript', run(aug_sub()))


async def aug_slices():
    a = [1, 2, 3]
    a[0:1] += await v([9])
    one = [1, 2, 3]
    one[1:] += await v([7])
    two = [1, 2, 3]
    two[:await v(1)] += await v([8])
    three = [1, 2, 3]
    three[await v(0):await v(2):await v(1)] += await v([6])
    up = [1, 2, 3]
    up[:] += await v([5])
    return a, one, two, three, up

print('slices', run(aug_slices()))


# The old value is read before the right side runs.
async def bump(h):
    h['x'] = 100
    await asyncio.sleep(0)
    return 1

async def aug_bump_sub():
    h = {'x': 1}
    h['x'] += await bump(h)
    return h

print('bump subscript', run(aug_bump_sub()))


class Holder:
    pass

async def bump_attr(o):
    o.x = 100
    await asyncio.sleep(0)
    return 1

async def aug_bump_attr():
    o = Holder()
    o.x = 1
    o.x += await bump_attr(o)
    return o.x

print('bump attr', run(aug_bump_attr()))

G = 1

async def bump_global():
    global G
    G = 100
    await asyncio.sleep(0)
    return 1

async def aug_bump_global():
    global G
    G += await bump_global()
    return G

print('bump global', run(aug_bump_global()))


# Each operand is evaluated once, in CPython's order.
async def aug_order():
    box = Box()
    tgt(box).d[key('k')] += await val(2)
    return box.d

log.clear()
print('order', run(aug_order()), log)


async def aug_slice_order():
    lst = [1, 2, 3]
    lst[key(0):key(2)] += await val([9])
    return lst

log.clear()
print('slice order', run(aug_slice_order()), log)


async def aug_ops_two():
    n = 5
    n -= await val(2)
    n **= await val(2)
    return n

print('sub pow', run(aug_ops_two()))


# --- the in-place protocol -------------------------------------------------

class Acc:
    def __init__(self):
        self.items = []

    def __iadd__(self, other):
        log.append('iadd')
        self.items.append(other)
        return self


async def aug_inplace():
    lst = [1]
    before = lst
    lst += await v([2])
    acc = Acc()
    acc_before = acc
    acc += await v('a')
    holder = Holder()
    holder.lst = [0]
    held = holder.lst
    holder.lst += await v([1])
    return lst, lst is before, acc.items, acc is acc_before, held, held is holder.lst

log.clear()
print('inplace', run(aug_inplace()), log)


# --- all thirteen augmented operators ----------------------------------------

class Mat:
    def __matmul__(self, other):
        return 'matmul %s' % other


async def aug_all_ops():
    out = []
    a = 10; a += await v(3); out.append(a)
    a = 10; a -= await v(3); out.append(a)
    a = 10; a *= await v(3); out.append(a)
    a = 10; a /= await v(4); out.append(a)
    a = 10; a //= await v(3); out.append(a)
    a = 10; a %= await v(3); out.append(a)
    a = 10; a **= await v(3); out.append(a)
    a = 10; a <<= await v(3); out.append(a)
    a = 10; a >>= await v(1); out.append(a)
    a = 12; a &= await v(10); out.append(a)
    a = 12; a |= await v(3); out.append(a)
    a = 12; a ^= await v(10); out.append(a)
    a = Mat(); a @= await v(2); out.append(a)
    return out

print('all ops', run(aug_all_ops()))


# --- class-private names -------------------------------------------------------

class Priv:
    def __init__(self):
        self.__x = 1

    async def bump(self):
        self.__x += await v(2)
        return self.__x

p = Priv()
print('private', run(p.bump()), p._Priv__x, sorted(p.__dict__))


# --- generators and async generators ---------------------------------------------

def gen_aug():
    t = 0
    t += yield 1
    t += (yield 2) * 2
    return t

g = gen_aug()
print('gen', next(g), g.send(10))
try:
    g.send(20)
except StopIteration as stop:
    print('gen return', stop.value)


def gen_aug_from():
    t = 1
    t += yield from [1, 2]
    return t

g = gen_aug_from()
print('gen from', next(g), next(g))
try:
    next(g)
except TypeError as e:
    # Type only: the message of int += None is a runtime defect in plain code too (C1-F2).
    print('gen from error', type(e).__name__)


async def agen_aug():
    t = 1
    t += await v(2)
    yield t

async def collect(agen):
    return [x async for x in agen]

print('async gen', run(collect(agen_aug())))


# A throw() into the suspended right side leaves the target unchanged.
def thrower(d, o):
    try:
        d['k'] += yield 'k'
    except ValueError:
        yield ('d', d)
    try:
        o.x += yield 'x'
    except ValueError:
        yield ('o', o.x, 'x' in o.__dict__)
    t = 5
    try:
        t += yield 't'
    except ValueError:
        yield ('t', t)

g = thrower({'k': 1}, Box())
print('throw', next(g), g.throw(ValueError), next(g), g.throw(ValueError), next(g), g.throw(ValueError))


# --- global, nonlocal, and inside other statements -------------------------------

G2 = 1

async def aug_global():
    global G2
    G2 += await v(2)
    return G2

print('global', run(aug_global()), G2)


def outer_nonlocal():
    n = 1
    async def inner():
        nonlocal n
        n += await v(2)
        return n
    r = run(inner())
    return r, n

print('nonlocal', outer_nonlocal())


async def aug_try_finally():
    t = 10
    try:
        t += await v(20)
    finally:
        t += 0
    return t

print('try finally', run(aug_try_finally()))


async def aug_while():
    s = 0
    i = 0
    while i < 3:
        s += await v(2)
        i += 1
    return s

print('while', run(aug_while()))


class ACM:
    async def __aenter__(self):
        await asyncio.sleep(0)
        return self

    async def __aexit__(self, *exc):
        await asyncio.sleep(0)
        return False


class AIter:
    def __init__(self):
        self.n = 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        await asyncio.sleep(0)
        self.n += 1
        if self.n > 2:
            raise StopAsyncIteration
        return self.n


async def aug_async_with():
    x = 0
    async with ACM():
        x += await v(1)
    return x

print('async with', run(aug_async_with()))


async def aug_async_for():
    s = 0
    async for i in AIter():
        s += await v(i)
    return s

print('async for', run(aug_async_for()))
print('asyncio.run', asyncio.run(aug_async_for()))


# --- Raise -------------------------------------------------------------------

async def raise_plain():
    raise ValueError(await v('m'))

try:
    run(raise_plain())
except ValueError as e:
    print('raise', e.args, e.__cause__, e.__context__, line_of(e, raise_plain))


async def raise_from():
    raise ValueError('a') from await v(KeyError('c'))

try:
    run(raise_from())
except ValueError as e:
    print('raise from', e.args, repr(e.__cause__), e.__suppress_context__, line_of(e, raise_from))


async def raise_from_none():
    try:
        raise KeyError('hidden')
    except KeyError:
        raise ValueError(await v('n')) from None

try:
    run(raise_from_none())
except ValueError as e:
    print('raise from None', e.args, e.__cause__, repr(e.__context__), e.__suppress_context__)


async def raise_object():
    raise await v(TypeError('t'))

try:
    run(raise_object())
except TypeError as e:
    print('raise object', e.args)


async def raise_class():
    raise await v(IndexError)

try:
    run(raise_class())
except IndexError as e:
    print('raise class', type(e).__name__, e.args)


async def raise_in_handler():
    try:
        raise KeyError('ctx')
    except KeyError:
        raise ValueError(await v('m2'))

try:
    run(raise_in_handler())
except ValueError as e:
    print('raise in handler', e.args, repr(e.__context__))


async def raise_in_handler_from():
    try:
        raise KeyError('ctx')
    except KeyError as k:
        raise ValueError(await v('m3')) from await v(k)

try:
    run(raise_in_handler_from())
except ValueError as e:
    print('raise in handler from', e.args, repr(e.__cause__), repr(e.__context__))


def gen_raise_after_yield_in_handler():
    try:
        raise KeyError('ctx')
    except KeyError:
        yield 1
        raise ValueError('after')

try:
    list(gen_raise_after_yield_in_handler())
except ValueError as e:
    print('raise after yield in handler', e.args, repr(e.__context__))


# Statements without a suspension that run in a handler after a resume.
def gen_with_after_yield_in_handler():
    try:
        raise KeyError('ctx')
    except KeyError:
        yield 1
        with contextlib.nullcontext():
            raise ValueError('in with')

try:
    list(gen_with_after_yield_in_handler())
except ValueError as e:
    print('with after yield in handler', e.args, repr(e.__context__))


def gen_try_after_yield_in_handler():
    try:
        raise KeyError('ctx')
    except KeyError:
        yield 1
        try:
            raise ValueError('in try')
        finally:
            log.append('finally')

log.clear()
try:
    list(gen_try_after_yield_in_handler())
except ValueError as e:
    print('try after yield in handler', e.args, repr(e.__context__), log)


async def co_try_except_after_await_in_handler():
    try:
        raise KeyError('outer')
    except KeyError:
        await v(0)
        try:
            raise IndexError('inner')
        except IndexError:
            raise ValueError('last')

try:
    run(co_try_except_after_await_in_handler())
except ValueError as e:
    print('try except after await in handler', repr(e.__context__), repr(e.__context__.__context__))


# A handler entered again on each loop iteration, suspending each time.
def gen_handler_loop():
    out = []
    for i in range(3):
        try:
            raise KeyError(i)
        except KeyError:
            got = yield i
            try:
                raise ValueError(got)
            except ValueError as e:
                out.append((e.args, repr(e.__context__)))
    return out

g = gen_handler_loop()
first = next(g)
seen = [first, g.send('a'), g.send('b')]
try:
    g.send('c')
except StopIteration as stop:
    print('handler loop', seen, stop.value)


async def co_async_with_in_handler():
    try:
        raise KeyError('outer')
    except KeyError:
        await v(0)
        async with ACM():
            raise ValueError('in async with')

try:
    run(co_async_with_in_handler())
except ValueError as e:
    print('async with in handler', e.args, repr(e.__context__))


async def co_inner_bare_raise():
    try:
        raise KeyError('outer')
    except KeyError:
        await v(0)
        try:
            raise IndexError('inner')
        except IndexError:
            raise

try:
    run(co_inner_bare_raise())
except IndexError as e:
    print('inner bare raise', e.args, repr(e.__context__))


async def co_inner_bare_raise_suspended():
    try:
        raise KeyError('outer')
    except KeyError:
        await v(0)
        try:
            raise IndexError('inner2')
        except IndexError:
            await v(0)
            raise

try:
    run(co_inner_bare_raise_suspended())
except IndexError as e:
    print('inner bare raise suspended', e.args, repr(e.__context__))


def gen_raise():
    raise RuntimeError((yield 'r'))

g = gen_raise()
print('gen raise', next(g))
try:
    g.send('sent')
except RuntimeError as e:
    print('gen raise result', e.args)


# --- Assert ------------------------------------------------------------------

async def assert_pass():
    log.clear()
    assert await v(1), 'msg'
    assert await v(1), await val('never')
    return log[:]

print('assert pass', run(assert_pass()))


async def assert_fail_msg():
    assert await v(0), await v('m2')

try:
    run(assert_fail_msg())
except AssertionError as e:
    # No line here: an AssertionError has no traceback entries under pyJVM in plain code too (C1-F1).
    print('assert fail', e.args)


async def assert_fail_bare():
    assert await v([])

try:
    run(assert_fail_bare())
except AssertionError as e:
    # Type only: args of a bare AssertionError differ under pyJVM in plain code too (C1-F1).
    print('assert bare', type(e).__name__)


async def assert_msg_only():
    assert False, await v('only msg')

try:
    run(assert_msg_only())
except AssertionError as e:
    print('assert msg only', e.args)


async def assert_in_handler():
    try:
        raise KeyError('a')
    except KeyError:
        assert await v(0), 'inside'

try:
    run(assert_in_handler())
except AssertionError as e:
    # No context: __context__ of an AssertionError is None under pyJVM in plain code too (C1-F1).
    print('assert in handler', e.args)


# --- Delete ------------------------------------------------------------------

async def del_sub():
    d = {'k': 1, 'j': 2}
    del d[await v('k')]
    return d

print('del', run(del_sub()))


async def del_many():
    d = {'k': 1, 'j': 2}
    o = Holder()
    o.a = 1
    o.b = 2
    lst = [0, 1, 2, 3, 4]
    n = 7
    log.clear()
    del o.a, d[await val('j')], tgt(o).b, lst[await v(1):await v(3)], n
    try:
        n
    except UnboundLocalError:
        gone = 'n gone'
    return d, sorted(o.__dict__), lst, gone, log[:]

print('del many', run(del_many()))

# Not covered here: del (a[await x], b) with a tuple or list target raises
# CompileError under pyJVM (C1-F4).


async def del_attr_await():
    o = Holder()
    o.z = 1
    del (await v(o)).z
    return o.__dict__

print('del attr', run(del_attr_await()))


async def del_missing():
    d = {}
    del d[await v('nope')]

try:
    run(del_missing())
except KeyError as e:
    # Type only: the KeyError text of del d[k] differs under pyJVM in plain code too (C1-F3).
    print('del missing', type(e).__name__)


# --- with: the context expression --------------------------------------------

async def with_ctx():
    with contextlib.nullcontext(await v(5)) as c:
        return c

print('with', run(with_ctx()))


class CM:
    def __init__(self, name):
        self.name = name

    def __enter__(self):
        log.append('enter ' + self.name)
        return self.name

    def __exit__(self, *exc):
        log.append('exit ' + self.name)
        return False


async def with_two():
    log.clear()
    with CM(await v('a')) as a, CM(await v('b')) as b:
        log.append('body %s %s' % (a, b))
        x = await v(1)
    return x, log[:]

print('with two', run(with_two()))


async def with_raises():
    log.clear()
    try:
        with CM(await v('r')):
            raise ValueError('inner')
    except ValueError as e:
        log.append('caught %s' % e)
    return log[:]

print('with raises', run(with_raises()))


def gen_with():
    with CM((yield 'ctx')) as c:
        yield c

log.clear()
g = gen_with()
print('gen with', next(g), g.send('given'), list(g), log)


# --- already matching: must stay -------------------------------------------------

def f(x):
    return x * 2

async def already():
    out = []
    match await v(3):
        case 3:
            out.append('three')
        case _:
            out.append('other')
    match 1:
        case 1:
            out.append(await v('case body'))
    x: int = await v(3)
    a, *rest = await v([1, 2, 3])
    out.extend([x, a, rest, f(await v(4))])
    return out

print('already', run(already()))
