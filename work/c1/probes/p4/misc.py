# SPDX-License-Identifier: GPL-3.0-or-later
# C1 planning probe 4: facts needed for design decisions (no I/O beyond stdout).
import array
import copy
import pickle
import sys


def show(label, fn):
    try:
        r = fn()
        print(label, "->", r if not isinstance(r, str) else r[:200])
    except BaseException as e:
        print(label, "-> EXC", type(e).__name__, str(e)[:200])


class P:
    def __init__(self):
        self.a = 1


class PS:
    __slots__ = ("a",)

    def __init__(self):
        self.a = 2


class PG:
    def __init__(self):
        self.a = 3

    def __getstate__(self):
        return {"a": 30}


class PR:
    def __reduce__(self):
        return (PR, ())


for proto in range(6):
    show("pickle P p%d" % proto, lambda: pickle.loads(pickle.dumps(P(), proto)).a)
show("pickle PS p2", lambda: pickle.loads(pickle.dumps(PS(), 2)).a)
show("pickle PS p0", lambda: pickle.loads(pickle.dumps(PS(), 0)).a)
show("pickle PG p2", lambda: pickle.loads(pickle.dumps(PG(), 2)).a)
show("pickle PR p0", lambda: type(pickle.loads(pickle.dumps(PR(), 0))).__name__)
show("copy P", lambda: (copy.copy(P()).a, copy.deepcopy(P()).a))
show("P().__reduce_ex__(2)[0].__name__", lambda: P().__reduce_ex__(2)[0].__name__)
show("P().__reduce_ex__(0)[0].__name__", lambda: P().__reduce_ex__(0)[0].__name__)
show("P().__reduce__()[0].__name__", lambda: P().__reduce__()[0].__name__)
show("object.__reduce_ex__(P(), 2)[0].__name__", lambda: object.__reduce_ex__(P(), 2)[0].__name__)
show("P().__getstate__()", lambda: P().__getstate__())
show("PS().__getstate__()", lambda: PS().__getstate__())
show("P().__sizeof__() > 0", lambda: P().__sizeof__() > 0)
show("P().__eq__(1), __hash__ type", lambda: (P().__eq__(1), type(P().__hash__()).__name__))
show("P().__str__() == repr", lambda: (p := P(), p.__str__() == repr(p), p.__repr__() == repr(p))[1:])
show("P().__init__(1)", lambda: P().__init__(1))
show("object().__init__(1)", lambda: object().__init__(1))
show("P.__lt__(P(), P())", lambda: P.__lt__(P(), P()))
show("P.__repr__ is object.__repr__", lambda: P.__repr__ is object.__repr__)
show("P.__init_subclass__()", lambda: P.__init_subclass__())
show("P().__format__('')[:3]", lambda: P().__format__("")[:3])
show("P().__format__('x')", lambda: P().__format__("x"))
show("P().__dir__ has a", lambda: "a" in P().__dir__())


def ba_add():
    ba = bytearray(b"x")
    ba += array.array("b", b"ab")
    return ba


show("bytearray += array (statement)", ba_add)
show("bytes('x')", lambda: bytes("x"))
show("bytearray('x')", lambda: bytearray("x"))
show("bytes(1.5)", lambda: bytes(1.5))
show("bytes(None)", lambda: bytes(None))
show("bytes(-1)", lambda: bytes(-1))
show("bytes([256])", lambda: bytes([256]))
show("bytes(['a'])", lambda: bytes(["a"]))
show("b'x' + 'a'", lambda: b"x" + "a")
show("b'x' + None", lambda: b"x" + None)
show("b'x' + 1", lambda: b"x" + 1)
show("bytearray(b'x') + [1]", lambda: bytearray(b"x") + [1])
show("bytearray(b'x') + array", lambda: bytearray(b"x") + array.array("b", b"ab"))
show("b'x' + radd obj", lambda: b"x" + type("R", (), {"__radd__": lambda s, o: "radd"})())


class N:
    pass


show("set class __name__", lambda: (setattr(N, "__name__", "M"), N.__name__, repr(N), N.__qualname__)[1:])
show("set class __qualname__", lambda: (setattr(N, "__qualname__", "q.M"), N.__qualname__, repr(N))[1:])


class E1(ValueError, OSError):
    pass


class E2(OSError, ValueError):
    pass


class E3(KeyError, OSError):
    pass


for cls in (E1, E2, E3):
    show("multi-base " + cls.__name__, lambda: ([c.__name__ for c in cls.__mro__][:6], str(cls(2, "msg")), cls(2, "msg").args,
                                                 getattr(cls(2, "msg"), "errno", "no errno"), str(cls("k"))))
show("io.UnsupportedOperation mro", lambda: [c.__name__ for c in __import__("io").UnsupportedOperation.__mro__])


class A1(KeyError):
    def who(self):
        return "A1"


class Z1(ValueError):
    def who(self):
        return "Z1"


class F1(ValueError, A1):
    pass


show("blocked builtin: class D(F1, Z1)", lambda: (D := type("D", (F1, Z1), {}), [c.__name__ for c in D.__mro__], D().who())[1:])
show("class F1(ValueError, A1) alone", lambda: [c.__name__ for c in F1.__mro__])
print(sys.version_info[:2])
