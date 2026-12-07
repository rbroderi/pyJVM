"""Runtime gaps found for ctypes (N6 ticket 9): G2 metaclass * and rmul, G3 slice.indices, G4 __module__ of classes made
by type() from another module, G8 writable-buffer consumers that accept an object whose class defines __buffer__.
Every row prints what CPython prints on the same lane; the socket and readv rows are POSIX only."""
import io
import os
import struct
import sys
import tempfile
import types

print(os.name)


def err(fn):
    try:
        fn()
    except BaseException as e:
        return (type(e).__name__, str(e))
    return "no error"


def kind(fn):
    r = err(fn)
    return r[0] if isinstance(r, tuple) else r


# ---- G2: cls * n and n * cls ----------------------------------------------------------------------------------------
class M(type):
    def __mul__(cls, n):
        return ("mul", cls.__name__, n)

    def __rmul__(cls, n):
        return ("rmul", cls.__name__, n)


class A(metaclass=M):
    pass


class A2(A):
    pass


class M2(M):
    pass


class A3(metaclass=M2):
    pass


class OnlyR(type):
    def __rmul__(cls, n):
        return ("onlyr", cls.__name__, n)


class R(metaclass=OnlyR):
    pass


class Bad(type):
    def __mul__(cls, n):
        raise ZeroDivisionError("from __mul__")


class BadC(metaclass=Bad):
    pass


class Plain:
    pass


print("g2 mul", A * 3, 3 * A)
print("g2 inherit", A2 * 2, 2 * A2, A3 * 4, 4 * A3)
print("g2 chain", (A * 3) * 2)
print("g2 only rmul", 5 * R)
print("g2 raises", err(lambda: BadC * 2)[0], err(lambda: BadC * 2)[1])
print("g2 plain", err(lambda: Plain * 2)[0], err(lambda: 2 * Plain)[0])
print("g2 fast paths", 6 * 7, 2 ** 70 * 3, "ab" * 2, 3 * [1], (1, 2) * 2, b"x" * 3, 2.5 * 2, 1j * 2)
print("g2 big", (1 << 62) * 4, -3 * 5)


# binary_op1 order: the left operand's type (a class's metaclass) goes first, a right operand whose type is a proper
# subclass and overrides __rmul__ goes first, equal types never try __rmul__, and operands are passed as they are
class MMul(type):
    def __mul__(cls, o):
        return ("MMul.mul", cls.__name__)


class AMul(metaclass=MMul):
    pass


class RInst:
    def __rmul__(self, o):
        return "RInst.rmul"


class NoMul(type):
    def __mul__(cls, o):
        return NotImplemented

    def __rmul__(cls, o):
        return ("NoMul.rmul", cls.__name__, o.__name__)


class P1(metaclass=NoMul):
    pass


class P2(metaclass=NoMul):
    pass


class SubNo(NoMul):
    def __rmul__(cls, o):
        return ("SubNo.rmul", cls.__name__, o.__name__)


class P3(metaclass=SubNo):
    pass


class MyInt(int):
    pass


print("g2 order", AMul * RInst(), err(lambda: RInst() * AMul))
print("g2 same meta", err(lambda: P1 * P2))
print("g2 sub meta", P1 * P3, err(lambda: P3 * P1))
print("g2 subclass operand", (A * MyInt(3))[2].__class__.__name__)
print("g2 no meta op", Plain * RInst(), err(lambda: Plain * Plain))

# ---- G3: slice.indices ----------------------------------------------------------------------------------------------
print("g3", slice(1, 3).indices(10), getattr(slice(1, 3), "indices")(10), slice(None, None, -1).indices(3))
print("g3 clamp", slice(-100, 100).indices(5), slice(100, -100, -1).indices(5), slice(None).indices(0))
print("g3 big", slice(2 ** 100, -2 ** 100).indices(7), slice(-2 ** 100, 2 ** 100, -3).indices(7))
print("g3 neg", slice(-3, None).indices(10), slice(None, -3).indices(10), slice(None, None, -2).indices(10))
print("g3 errors", err(lambda: slice(1, 3).indices(-1)), err(lambda: slice(1, 3, 0).indices(5)))
print("g3 types", err(lambda: slice(1, 3).indices("5")), err(lambda: slice(1, 3).indices(2.0)),
      err(lambda: slice("a").indices(3)), err(lambda: slice(1, 2).indices()))


class Idx:
    def __init__(self, v):
        self.v = v

    def __index__(self):
        return self.v


print("g3 index", slice(Idx(1), Idx(4), Idx(2)).indices(Idx(6)), slice(True, 3).indices(True))
total = 0
count = 0
agree = True
vals = [None, -9, -4, -1, 0, 1, 3, 4, 9]
for n in (0, 1, 4, 7):
    for a in vals:
        for b in vals:
            for c in (None, -3, -1, 1, 2, 5):
                s = slice(a, b, c)
                start, stop, step = s.indices(n)
                total += (start * 31 + stop * 7 + step) % 1009
                count += 1
                if list(range(start, stop, step)) != list(range(n))[s]:
                    agree = False
print("g3 sweep", count, total, agree)

# ---- G4: __module__ of a class made by calling type() or a metaclass ---------------------------------------------------
mod = types.ModuleType("gapmod")
exec(
    "def make():\n"
    "    return type('T', (), {})\n"
    "def makemeta(meta):\n"
    "    return meta('U', (), {})\n"
    "def makesuper(meta):\n"
    "    return meta('S', (), {})\n"
    "class V:\n"
    "    pass\n"
    "class W(type):\n"
    "    pass\n"
    "class X(metaclass=W):\n"
    "    pass\n"
    "class Meth:\n"
    "    def build(self):\n"
    "        return type('Y', (), {})\n",
    mod.__dict__,
)
here = __name__
print("g4 type", type("T", (), {}).__module__ == here, mod.make().__module__)
print("g4 meta", M("U", (), {}).__module__ == here, mod.makemeta(M).__module__)
print("g4 stmt", mod.V.__module__, mod.X.__module__, mod.W.__module__, A.__module__ == here)
print("g4 method", mod.Meth().build().__module__)
print("g4 explicit", type("E", (), {"__module__": "explicit"}).__module__, mod.makemeta(type).__module__)
print("g4 new_class", types.new_class("N").__module__)
print("g4 qualname", mod.make().__qualname__, mod.make().__name__)


class SubM(type):
    def __new__(mcs, name, bases, ns):
        return super().__new__(mcs, name, bases, ns)


print("g4 super new", SubM("Z", (), {}).__module__ == here, mod.makemeta(SubM).__module__ == here)


# ---- G9: the __mro__ of a metaclass keeps `type` (ticket 13) ----------------------------------------------------------
def names(t):
    return [c.__name__ for c in t]


class MixMeta(SubM, M):
    pass


print("g9 mro", names(M.__mro__), names(M2.__mro__), names(SubM.__mro__), names(MixMeta.__mro__))
print("g9 type", type.__mro__ == (type, object), M2.__mro__[-2] is type, M2.__mro__[-1] is object)
print("g9 meta of class", names(type(A3).__mro__), names(type(A2).__mro__), names(A3.__mro__))
print("g9 bases", names(M2.__bases__), names(M.__bases__), M2.__base__.__name__, issubclass(M2, type))

# ---- G8: writable buffer consumers and an object whose class defines __buffer__ ---------------------------------------
class B:
    """A buffer exporter over a bytearray; records the flags it is asked for and its releases."""

    def __init__(self, n=8):
        self.b = bytearray(n)
        self.flags = []
        self.released = 0

    def __buffer__(self, flags):
        self.flags.append(flags)
        return memoryview(self.b)

    def __release_buffer__(self, view):
        self.released += 1


class RO:
    """Exports a read-only view."""

    def __init__(self):
        self.flags = []
        self.released = 0

    def __buffer__(self, flags):
        self.flags.append(flags)
        return memoryview(b"readonly")

    def __release_buffer__(self, view):
        self.released += 1


class Raises:
    def __buffer__(self, flags):
        raise RuntimeError("no buffer today")


class Wrong:
    def __buffer__(self, flags):
        return b"not a memoryview"


def state(b):
    """What a successful write shows: the bytes, one flags value, every acquire released."""
    return (bytes(b.b), sorted(set(b.flags)), len(b.flags) == b.released and b.released > 0)


bio = io.BytesIO(b"01234567abcdefgh")
b = B()
print("g8 bytesio", bio.readinto(b), state(b))
b = B(4)
print("g8 bytesio1", bio.readinto1(b), state(b))
b = B(0)
print("g8 empty", bio.readinto(b), state(b)[0])
b = B(8)
print("g8 short", io.BytesIO(b"xyz").readinto(b), bytes(b.b))

with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "f.bin")
    with open(path, "wb") as f:
        f.write(b"0123456789abcdef")
    b = B(6)
    with open(path, "rb", buffering=0) as f:
        print("g8 raw", f.readinto(b), state(b))
    b = B(5)
    with open(path, "rb") as f:
        print("g8 buffered", f.readinto(b), state(b))
        b = B(3)
        print("g8 buffered1", f.readinto1(b), state(b))
        r = RO()
        print("g8 ro file", kind(lambda: f.readinto(r)), r.flags, r.released)
        print("g8 buffered object", kind(lambda: f.readinto(object())), kind(lambda: f.readinto1(object())))
    with open(path, "rb", buffering=0) as f:
        r = RO()
        print("g8 raw ro", err(lambda: f.readinto(r)), r.flags, r.released)
        print("g8 raw object", err(lambda: f.readinto(object())))

# read-only and non-buffer objects (BytesIO and buffered readers: the exception type only; the raw file, struct and
# socket rows below print the text of this lane)
bio = io.BytesIO(b"01234567")
r = RO()
print("g8 ro", kind(lambda: bio.readinto(r)), r.flags, r.released)
print("g8 bytes", kind(lambda: bio.readinto(b"abc")))
print("g8 object", kind(lambda: bio.readinto(object())))
print("g8 str", kind(lambda: bio.readinto("abc")))
print("g8 none", kind(lambda: bio.readinto(None)))
print("g8 raises", kind(lambda: bio.readinto(Raises())))
print("g8 wrong", kind(lambda: bio.readinto(Wrong())))

# struct.pack_into
b = B(8)
struct.pack_into("<i", b, 0, 0x01020304)
print("g8 pack_into", state(b))
b = B(8)
struct.Struct("<hh").pack_into(b, 2, 1, 2)
print("g8 Struct.pack_into", state(b))
b = B(4)
print("g8 pack_into small", err(lambda: struct.pack_into("<q", b, 0, 1)), bytes(b.b), b.released == len(b.flags))
r = RO()
print("g8 pack_into ro", err(lambda: struct.pack_into("<i", r, 0, 1)), r.flags, r.released)
print("g8 pack_into bytes", err(lambda: struct.pack_into("<i", b"abcd", 0, 1)))
print("g8 pack_into object", err(lambda: struct.pack_into("<i", object(), 0, 1)))
print("g8 pack_into raises", err(lambda: struct.pack_into("<i", Raises(), 0, 1)))
print("g8 Struct ro", err(lambda: struct.Struct("<i").pack_into(r, 0, 1)), r.flags, r.released)

if os.name == "posix":
    import socket

    # os.readinto (3.14 and later); pyJVM has no os.readv, so the file-descriptor row is this one
    if sys.version_info >= (3, 14):
        rfd, wfd = os.pipe()
        try:
            os.write(wfd, b"abcdefghij")
            b = B(6)
            print("g8 os.readinto", os.readinto(rfd, b), state(b))
            r = RO()
            print("g8 os.readinto ro", err(lambda: os.readinto(rfd, r)), r.flags, r.released)
            print("g8 os.readinto object", err(lambda: os.readinto(rfd, object())))
            print("g8 os.readinto bytes", err(lambda: os.readinto(rfd, b"abc")))
            print("g8 os.readinto raises", err(lambda: os.readinto(rfd, Raises())))
            print("g8 os.readinto rest", os.read(rfd, 100))
        finally:
            os.close(rfd)
            os.close(wfd)

    # socket.recv_into, recvfrom_into, recvmsg_into
    s1, s2 = socket.socketpair()
    try:
        s1.sendall(b"hello world!")
        b = B(5)
        print("g8 recv_into", s2.recv_into(b), state(b))
        b = B(4)
        print("g8 recv_into nbytes", s2.recv_into(b, 2), state(b))
        s1.sendall(b"0123456789")
        b = B(6)
        n, addr = s2.recvfrom_into(b)
        print("g8 recvfrom_into", n, state(b))
        b1, b2 = B(2), B(3)
        s1.sendall(b"abcde")
        res = s2.recvmsg_into([b1, b2])
        print("g8 recvmsg_into", res[0], res[1], bytes(b1.b), bytes(b2.b),
              b1.released == len(b1.flags) and b2.released == len(b2.flags))
        r = RO()
        s1.sendall(b"zz")
        print("g8 recv_into ro", err(lambda: s2.recv_into(r)), r.released == len(r.flags))
        print("g8 recv_into object", err(lambda: s2.recv_into(object())))
        print("g8 recvfrom_into object", err(lambda: s2.recvfrom_into(object())))
        print("g8 recvmsg_into object", err(lambda: s2.recvmsg_into([object()])))
        print("g8 recv_into bytes", err(lambda: s2.recv_into(b"abc")))
        print("g8 recv_into rest", s2.recv(10))
    finally:
        s1.close()
        s2.close()
