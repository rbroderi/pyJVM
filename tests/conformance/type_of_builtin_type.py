import enum

print(type(int) is type, type(ValueError) is type, type(type) is type)
print(type(int).__name__, int.__class__.__name__, type(type).__name__, type(Exception).__name__)
print(type(int).__qualname__, type(int).__module__)
print(repr(type(int)), repr(type(type(int))))
print(isinstance(int, type), isinstance(ValueError, type), isinstance(object, type))
print(issubclass(int, object), issubclass(type, object), issubclass(type(int), type))
print(type(type(None)) is type, type(bool) is type, type(dict) is type)

for t in (int, str, list, dict, object, bytearray, ValueError, type(None)):
    print(t.__name__, type(t) is type, type(t).__name__)

# error texts name 'type', not an internal class
try:
    int.nope
except AttributeError as e:
    print(type(e).__name__, 'PyBuiltinType' in str(e))
try:
    (int)()()
except TypeError as e:
    print('TypeError', str(e), 'PyBuiltinType' in str(e))
try:
    int < int
except TypeError as e:
    print(str(e))

# metaclass resolution and dynamic class creation on builtin bases
class X(int):
    pass
print(type(X) is type, X(5) + 1, isinstance(X(3), int))
Y = type(int)('Y', (), {'a': 1})
print(Y.a, type(Y) is type, Y.__name__)
Z = type(int)('Z', (int,), {})
print(Z(7) + 1, Z.__mro__ == (Z, int, object))

class Color(int, enum.Enum):
    RED = 1
    GREEN = 2
print(type(Color) is enum.EnumMeta, Color.RED + 1, Color(2) is Color.GREEN)

class Meta(type):
    pass
class WithMeta(int, metaclass=Meta):
    pass
print(type(WithMeta) is Meta, type(type(WithMeta)) is type)

print(type(int) == type, type(int) in (type,), {type(int): 1}[type])
print(str(type(int)), format(type(int)))
