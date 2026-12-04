# C1 ticket 5: exception classes with several builtin exception bases follow CPython's C3 order
# (__mro__, mro(), __bases__, issubclass/isinstance/except, method lookup, str(), OSError fields per version).
import builtins
import io
import sys


def names(seq):
    return [c.__name__ for c in seq]


class Foo(ValueError, KeyError):
    pass

class Baz(KeyError, ValueError):
    pass

class Bar(Foo, OSError):
    pass

class E1(ValueError, OSError):
    pass

class E2(OSError, ValueError):
    pass

class E3(KeyError, OSError):
    pass

class E9(OSError, KeyError):
    pass

class A1(KeyError):
    def who(self):
        return 'A1'

class Z1(ValueError):
    def who(self):
        return 'Z1'

class F1(ValueError, A1):
    pass

class D(F1, Z1):
    pass

class M:
    def hello(self):
        return 'M'

class EM(M, KeyError):
    pass

class ME(KeyError, M):
    pass

log = []

class R(Exception):
    def __init__(self, *a):
        log.append('R')
        super().__init__(*a)

class L1(R, ValueError):
    def __init__(self, *a):
        log.append('L1')
        super().__init__(*a)

class L2(R, KeyError):
    def __init__(self, *a):
        log.append('L2')
        super().__init__(*a)

class Top(L1, L2):
    def __init__(self, *a):
        log.append('Top')
        super().__init__(*a)

class S7(ValueError, OSError):
    def __init__(self, *a):
        log.append('S7')

class S8(OSError, ValueError):
    def __init__(self, *a):
        log.append('S8')
        super().__init__(*a)

class MyEG(ExceptionGroup, ValueError):
    pass

BUILTINS = [BaseException, Exception, LookupError, KeyError, IndexError, ValueError, OSError, TypeError,
            ExceptionGroup, BaseExceptionGroup, TimeoutError]
CLASSES = [Foo, Baz, Bar, E1, E2, E3, E9, A1, Z1, F1, D, EM, ME, R, L1, L2, Top, S7, S8,
           io.UnsupportedOperation]


def caught(exc, base):
    try:
        raise exc
    except base:
        return True
    except BaseException:
        return False


for C in CLASSES:
    print(C.__name__, 'mro', names(C.__mro__))
    print(C.__name__, 'mro()', names(C.mro()), C.mro() == list(C.__mro__))
    print(C.__name__, 'bases', names(C.__bases__))
    inst = C()
    rows = []
    for B in BUILTINS:
        triple = (issubclass(C, B), isinstance(inst, B), caught(inst, B))
        rows.append(B.__name__ + ':' + ''.join('T' if x else 'F' for x in triple))
    print(C.__name__, 'matches', rows)
    for U in C.__mro__:
        if U.__module__ == __name__ and issubclass(U, BaseException) and not (issubclass(C, U) and isinstance(inst, U) and caught(inst, U)):
            print(C.__name__, 'user base mismatch', U.__name__)

print('Foo issub', issubclass(Foo, LookupError), issubclass(Foo, KeyError), issubclass(Foo, OSError))
print('Bar isinstance OSError', isinstance(Bar(), OSError))
print('str Foo', repr(str(Foo('k'))), 'Baz', repr(str(Baz('k'))))
print('str Foo two', repr(str(Foo('k', 2))), 'Foo none', repr(str(Foo())))
print('D who', D().who(), 'F1 who', F1().who())
print('EM', EM('k').hello(), repr(str(EM('k'))), 'ME', ME('k').hello(), repr(str(ME('k'))))


def osrow(label, factory):
    e = factory()
    print(label, repr(str(e)), e.args, (e.errno, e.strerror, e.filename, e.filename2))


for C in (E1, E2, E3, E9, Bar):
    osrow(C.__name__ + '(2, msg)', lambda: C(2, 'msg'))
    osrow(C.__name__ + '(2, msg, f)', lambda: C(2, 'msg', 'f'))
    osrow(C.__name__ + '(k)', lambda: C('k'))
    osrow(C.__name__ + '()', lambda: C())

for C in (S7, S8):
    del log[:]
    osrow(C.__name__ + '(2, msg)', lambda: C(2, 'msg'))
    osrow(C.__name__ + '(k)', lambda: C('k'))
    print('  log', log)


# Python __init__/__new__ between a ValueError/KeyError base and OSError (C1-F8 shapes S1-S6).
class PI(ValueError):
    def __init__(self, *a):
        log.append('PI')
        super().__init__(*a)

class S1(PI, OSError):
    pass

class S3(ValueError, OSError):
    def __init__(self, *a):
        log.append('S3')
        super().__init__(*a)

class S6(KeyError, OSError):
    def __init__(self, *a):
        log.append('S6')
        OSError.__init__(self, *a)

class PO(OSError):
    def __init__(self, *a):
        log.append('PO')
        super().__init__(*a)

class S2(ValueError, PO):
    pass

class S4(ValueError, OSError):
    def __new__(cls, *a):
        log.append('S4new')
        return super().__new__(cls, *a)

class PN(ValueError):
    def __new__(cls, *a):
        log.append('PN')
        return super().__new__(cls, *a)

class S5(PN, OSError):
    pass

SHAPES = [S1, S3, S6] + ([S2] if sys.version_info >= (3, 14) else [])   # S2 on 3.13: plan 7
for C in SHAPES:
    del log[:]
    osrow(C.__name__ + '(2, msg)', lambda: C(2, 'msg'))
    osrow(C.__name__ + '(2, msg, f)', lambda: C(2, 'msg', 'f'))
    osrow(C.__name__ + '(k)', lambda: C('k'))
    print('  log', log)
for C in (S4, S5):
    del log[:]
    try:
        C(2, 'msg')
        print(C.__name__, 'no error', log)
    except TypeError as x:
        print(C.__name__, 'TypeError', x, log)


# The type named after "use": the first type up tp_base without a Python __new__.
class MyOS(OSError):
    pass

class VO(ValueError, OSError):
    pass

class FV(FileNotFoundError, ValueError):
    pass

class FV2(ValueError, FileNotFoundError):
    pass

class N2(S4):
    pass

for label, call in [('BaseException.__new__(MyOS)', lambda: BaseException.__new__(MyOS)),
                    ('Exception.__new__(VO)', lambda: Exception.__new__(VO)),
                    ('ValueError.__new__(FV)', lambda: ValueError.__new__(FV)),
                    ('ValueError.__new__(FV2)', lambda: ValueError.__new__(FV2)),
                    ('N2(1)', lambda: N2(1))]:
    del log[:]
    try:
        call()
        print(label, 'no error')
    except TypeError as x:
        print(label, 'TypeError', x, log)

del log[:]
t = Top('k')
print('Top', repr(str(t)), t.args, log)
print('Top issub', issubclass(Top, ValueError), issubclass(Top, KeyError), issubclass(Top, LookupError))

print('UnsupportedOperation', names(io.UnsupportedOperation.__mro__))
try:
    raise io.UnsupportedOperation('nope')
except ValueError as e:
    print('UnsupportedOperation as ValueError', type(e).__name__, str(e))

eg = MyEG('m', [ValueError(1), KeyError(2)])
print('MyEG', names(MyEG.__mro__), isinstance(eg, ValueError), str(eg))
match, rest = eg.split(KeyError)
print('MyEG split', type(match).__name__, [repr(x) for x in match.exceptions], [repr(x) for x in rest.exceptions])


class TimeoutError(Exception):   # a user class that reuses a builtin name matches by identity
    pass

print('shadow', issubclass(TimeoutError, builtins.TimeoutError), issubclass(TimeoutError, OSError),
      caught(TimeoutError(), builtins.TimeoutError), caught(builtins.TimeoutError(), TimeoutError))

try:
    type('Bad', (Exception, ValueError), {})
except TypeError as e:
    print('Bad:', e)

class A(ValueError):
    pass

try:
    class X(ValueError, A):
        pass
except TypeError as e:
    print('X:', e)

class P:
    pass

class Q(P):
    pass

try:
    class Y(P, Q):
        pass
except TypeError as e:
    print('Y:', e)
