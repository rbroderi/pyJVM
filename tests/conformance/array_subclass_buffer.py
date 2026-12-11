# SPDX-License-Identifier: GPL-3.0-or-later
# Q1b T7: an array subclass whose __buffer__ calls super().__buffer__(flags) (or array.array.__buffer__) works.
import array
import sys


def show(label, f):
    try:
        print(label, '->', repr(f()))
    except BaseException as e:
        print(label, '!!', type(e).__name__ + ':', str(e)[:80])
    sys.stdout.flush()


calls = []


class S(array.array):
    def __buffer__(self, flags):
        calls.append('buffer')
        return super().__buffer__(flags)


class R(array.array):
    def __buffer__(self, flags):
        calls.append('buffer')
        return super().__buffer__(flags)

    def __release_buffer__(self, view):
        calls.append('release')
        super().__release_buffer__(view)


class U(array.array):
    def __buffer__(self, flags):
        calls.append('buffer')
        return array.array.__buffer__(self, flags)


class Other(array.array):
    def __buffer__(self, flags):
        return memoryview(b'xyz')


class Bad(array.array):
    def __buffer__(self, flags):
        return 5


def can_append(a):
    try:
        a.append(1)
        a.pop()
        return True
    except BufferError as e:
        return 'BufferError'


for cls in (S, R, U):
    del calls[:]
    s = cls('i', [1, 2])
    show(cls.__name__ + ' memoryview', lambda: (lambda v: (v.format, v.itemsize, len(v), v.tolist(), v.obj is s, v.release()))(memoryview(s)))
    show(cls.__name__ + ' calls', lambda: list(calls))
    del calls[:]
    show(cls.__name__ + ' with: append inside', lambda: (lambda v: (can_append(s), v.release())[0])(memoryview(s)))
    show(cls.__name__ + ' append after', lambda: can_append(s))
    show(cls.__name__ + ' bytes', lambda: bytes(s) == s.tobytes())
    show(cls.__name__ + ' bytearray', lambda: bytearray(s) == s.tobytes())
    show(cls.__name__ + ' append after bytes', lambda: can_append(s))
    show(cls.__name__ + ' direct __buffer__(0)', lambda: (lambda v: (v.format, v.obj is s, v.release()))(s.__buffer__(0)))
    show(cls.__name__ + ' calls 2', lambda: list(calls))
    show(cls.__name__ + ' frombytes(self)', lambda: (lambda t: (t.frombytes(s), len(t))[1])(array.array('i')))
    show(cls.__name__ + ' == array', lambda: s == array.array('i', [1, 2]))
show('Other memoryview', lambda: memoryview(Other('i', [1])).tobytes())
show('Other bytes', lambda: bytes(Other('i', [1])))
show('Bad memoryview', lambda: memoryview(Bad('i', [1])))
print('end')

print('fix round 1: second __release_buffer__ and hook counts')
class Rel(array.array):
    def __buffer__(self, flags):
        calls.append('b')
        return super().__buffer__(flags)

    def __release_buffer__(self, view):
        calls.append('r')
        super().__release_buffer__(view)
del calls[:]
r = Rel('i', [1, 2])
rv = r.__buffer__(0)
show('rel first', lambda: r.__release_buffer__(rv))
show('rel second', lambda: r.__release_buffer__(rv))
show('rel release', lambda: rv.release())
show('rel calls', lambda: list(calls))
show('rel append after', lambda: (r.append(3), r.pop())[1])
del calls[:]
rv = r.__buffer__(0)
show('rel release only', lambda: rv.release())
show('rel release again', lambda: rv.release())
show('rel hook after release', lambda: r.__release_buffer__(rv))
show('rel calls 2', lambda: list(calls))
del calls[:]
rv = r.__buffer__(0)
rw = memoryview(r)
show('rel hook v', lambda: r.__release_buffer__(rv))
show('rel w release', lambda: rw.release())
show('rel v release', lambda: rv.release())
show('rel hook v again', lambda: r.__release_buffer__(rv))
show('rel calls 3', lambda: list(calls))
plain = array.array('i', [1])
pv = memoryview(plain)
show('plain hook', lambda: plain.__release_buffer__(pv))
show('plain hook 2', lambda: plain.__release_buffer__(pv))
print('end 2')

print('fix round 2: a __release_buffer__ that releases the view itself')
class Self(array.array):
    def __buffer__(self, flags):
        calls.append('b')
        return super().__buffer__(flags)

    def __release_buffer__(self, view):
        calls.append('r')
        view.release()
class SelfBoth(array.array):
    def __buffer__(self, flags):
        calls.append('b')
        return super().__buffer__(flags)

    def __release_buffer__(self, view):
        calls.append('r')
        view.release()
        super().__release_buffer__(view)
for cls in (Self, SelfBoth):
    n = cls.__name__
    del calls[:]
    sv = cls('i', [1, 2])
    show(n + ' memoryview release', lambda: (lambda m: m.release())(memoryview(sv)))
    show(n + ' calls a', lambda: list(calls))
    del calls[:]
    show(n + ' bytes', lambda: bytes(sv) == sv.tobytes())
    show(n + ' calls b', lambda: list(calls))
    del calls[:]
    show(n + ' with', lambda: (lambda m: m.__enter__() and m.__exit__(None, None, None))(memoryview(sv)))
    show(n + ' calls c', lambda: list(calls))
    del calls[:]
    show(n + ' direct', lambda: (lambda v: v.release())(sv.__buffer__(0)))
    show(n + ' calls d', lambda: list(calls))
    del calls[:]
    show(n + ' slice', lambda: (lambda m: (m[0:1].release(), m.release()))(memoryview(sv)))
    show(n + ' calls e', lambda: list(calls))
    show(n + ' append after', lambda: (sv.append(3), sv.pop())[1])
print('end 3')
