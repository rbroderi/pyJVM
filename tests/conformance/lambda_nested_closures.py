# Lambdas nested in lambdas read the outer lambda's parameters, wherever the outer lambda is written.
import io


def show(label, f):
    try:
        print(label, '->', repr(f()))
    except BaseException as e:
        print(label, '!!', type(e).__name__ + ':', e)


# Module-level shapes (the outer lambda is not inside a def).
show('a called at once in lambda', lambda: (lambda f: (lambda w: (w, f))(2))(1))
show('b inner not called', lambda: (lambda f: (lambda w: (w, f)))(1)(2))
print('c one level', (lambda: (lambda f: f + 1)(1))())
print('d inner own param only', (lambda: (lambda f: (lambda w: w)(2))(1))())
print('e three levels', (lambda: (lambda a: (lambda b: (lambda c: (a, b, c))(3))(2))(1))())
print('f default capture', (lambda: (lambda f: (lambda w, f=f: (w, f))(2))(1))())
print('g top level two', (lambda f: (lambda w: (w, f))(2))(1))


def shape_h():
    return (lambda f: (lambda w: (w, f))(2))(1)


print('h inside def', shape_h())


def shape_i():
    z = 5
    return (lambda f: (lambda w: (w, f, z))(2))(1)


print('i inside def with local', shape_i())


class C:
    v = (lambda f: (lambda w: (w, f))(2))(1)


print('j class body', C.v)

f = 9
print('k same name at module', (lambda: (lambda f: (lambda w: (w, f))(2))(1))())
print('k global still', f)
f = 10
print('k global assigned', f, (lambda: (lambda f: (lambda w: (w, f))(2))(1))())


def outer(f):
    return (lambda w: (w, f))(2)


print('l def then lambda', (lambda: outer(1))())
print('m lambda in lambda reads param', (lambda f: (lambda: f))(1)())
print('n lambda in lambda in lambda', (lambda: (lambda f: (lambda: f))(1)())())
print('o comprehension inside', (lambda: (lambda f: [(lambda w: (w, f))(i) for i in range(2)])(1))())
print('p two params', (lambda: (lambda f, g: (lambda w: (f, g, w))(3))(1, 2))())
print('q star args', (lambda: (lambda *f: (lambda w: (f, w))(3))(1, 2))())
print('r kwonly', (lambda: (lambda *, f: (lambda w: (f, w))(3))(f=1))())
out = []
for name, mk in (('x', lambda: 1), ('y', lambda: 2)):
    out.append((lambda: (lambda x: (x.append(mk()), x)[1])([]))())
print('s loop var', out)
raw = b'abc'
print('t io shape', (lambda: (lambda f: (lambda w: (w.write(raw), w.flush(), f.getvalue() == raw)[2])(io.BufferedWriter(f)))(io.BytesIO()))())


def show_call(f):
    print('u lambda as argument', f())


show_call(lambda: (lambda f: (lambda w: (w, f))(2))(1))
print('v walrus free', (lambda: [(lambda f: (lambda: f)())(i) for i in range(2)])())
print('w generator inside', (lambda: (lambda f: list((w, f) for w in range(2)))(1))())


def shape_x():
    h = lambda f: (lambda w: (w, f))
    return h(1)(2)


print('x assigned then called', shape_x())

# Comprehensions and generator expressions at module level that hold lambdas.
print('comp call', [(lambda: i)() for i in range(3)])
print('comp of lambdas', [g() for g in [lambda: i for i in range(3)]])
print('set comp call', sorted({(lambda: i)() for i in range(3)}))
print('dict comp call', {i: (lambda: i * 2)() for i in range(3)})
print('genexpr call', list((lambda: i)() for i in range(3)))
print('genexpr of lambdas', [g() for g in (lambda: i for i in range(3))])

# Nested lambdas as defaults, dict values, decorator arguments, f-strings.
print('as default', (lambda g=(lambda: (lambda f: (lambda: f))(5)()): g())())
print('as dict value', {'k': (lambda: (lambda f: (lambda: f)())(6))}['k']())


def deco(fn):
    return lambda: ('deco', fn())


@deco
def decorated():
    return 1


@(lambda g: deco(lambda: (lambda f: (lambda: f)())(g())))
def decorated2():
    return 2


print('decorator', decorated(), decorated2())
print('fstring', f"{(lambda: (lambda f: (lambda: f)())(7))()}")

# Names the nested lambda reads that are not parameters of the outer one.
print('module name', (lambda: (lambda: __name__)())())
print('builtin', (lambda f: (lambda: len(f))())([1, 2, 3]))
show('global assigned later', lambda: (lambda f: (lambda: (f, later))())(1))
later = 'L'
print('global assigned later, after', (lambda f: (lambda: (f, later))())(1))


# A class-body lambda whose nested lambda names a class attribute reads the global, not the attribute.
vis = 'global'


class D:
    vis = 'class'
    r = (lambda f: (lambda: (f, vis))())(1)


print('class attr vs global', D.r)

# Comprehensions that hold a lambda keep comprehension semantics: walrus targets bind in the enclosing scope,
# StopIteration propagates unchanged, tracebacks have no generator frame.
r_walrus = [(a2 := x) for x in range(3) if (lambda: 0)]
print('walrus module', r_walrus, a2)
show('walrus in lambda', lambda: (lambda: ([(a6 := x) for x in range(3) if (lambda: 0)], a6))())
try:
    [next(iter(())) for _ in [1] if (lambda: 1)]
except BaseException as e:
    print('stop module', type(e).__name__)


class S:
    try:
        [next(iter(())) for _ in [1] if (lambda: 1)]
    except BaseException as e:
        print('stop class body', type(e).__name__)


# A walrus inside a nested lambda binds in that lambda, not in the comprehension's scope.
print('walrus in inner lambda module', [(lambda: (u := x))() for x in range(2)])


class W:
    r = [(lambda: (u := x))() for x in range(2)]


print('walrus in inner lambda class body', W.r)

import sys
import traceback
try:
    [1 / 0 for x in [1] if (lambda: 1)]
except ZeroDivisionError:
    print('traceback frames', [fr.name for fr in traceback.extract_tb(sys.exc_info()[2])])
