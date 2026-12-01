# C1 ticket 5: exception classes with several builtin bases and a Python __init__/__new__
# between them; CPython output per lane is the reference (plan 3.4, design item 6).
import sys

log = []


def fields(e):
    return (getattr(e, 'errno', '-'), getattr(e, 'strerror', '-'), getattr(e, 'filename', '-'))


def show(label, factory):
    try:
        e = factory()
    except Exception as x:
        print(label, 'raised', type(x).__name__, x)
        return
    print(label, repr(str(e)), e.args, fields(e), [c.__name__ for c in type(e).__mro__])


# 1. Python __init__ in a ValueError class before OSError
class PI(ValueError):
    def __init__(self, *a):
        log.append('PI')
        super().__init__(*a)

class S1(PI, OSError):
    pass

# 2. Python __init__ in an OSError class after ValueError
class PO(OSError):
    def __init__(self, *a):
        log.append('PO')
        super().__init__(*a)

class S2(ValueError, PO):
    pass

# 3. own __init__ calling super
class S3(ValueError, OSError):
    def __init__(self, *a):
        log.append('S3')
        super().__init__(*a)

# 4. own __new__ calling super
class S4(ValueError, OSError):
    def __new__(cls, *a):
        log.append('S4new')
        return super().__new__(cls, *a)

# 5. __new__ in a ValueError class before OSError
class PN(ValueError):
    def __new__(cls, *a):
        log.append('PN')
        return super().__new__(cls, *a)

class S5(PN, OSError):
    pass

# 6. KeyError first, __init__ calling OSError.__init__ explicitly
class S6(KeyError, OSError):
    def __init__(self, *a):
        log.append('S6')
        OSError.__init__(self, *a)

# 7. own __init__ that does not call super
class S7(ValueError, OSError):
    def __init__(self, *a):
        log.append('S7')

# 8. OSError first, own __init__ calling super
class S8(OSError, ValueError):
    def __init__(self, *a):
        log.append('S8')
        super().__init__(*a)

# 9. OSError first, KeyError second
class S9(OSError, KeyError):
    pass

for name, cls in [('S1', S1), ('S2', S2), ('S3', S3), ('S4', S4), ('S5', S5), ('S6', S6), ('S7', S7), ('S8', S8), ('S9', S9)]:
    del log[:]
    show(name + '(2,msg)', lambda: cls(2, 'msg'))
    print('  log', log)
    del log[:]
    show(name + '(k)', lambda: cls('k'))
    print('  log', log)
    show(name + '(2,msg,f)', lambda: cls(2, 'msg', 'f'))

# mixins
class M:
    def hello(self):
        return 'M'

class EM(M, KeyError):
    pass

class ME(KeyError, M):
    pass

show('EM', lambda: EM('k'))
show('ME', lambda: ME('k'))

# three-level diamond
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

del log[:]
show('Top', lambda: Top('k'))
print('  log', log)
print('Top issub', issubclass(Top, ValueError), issubclass(Top, KeyError), issubclass(Top, LookupError))
