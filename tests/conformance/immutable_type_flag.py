# SPDX-License-Identifier: GPL-3.0-or-later
import os

# C1 ticket 15: the "immutable type" flag. A builtin or native static type refuses a class attribute set or delete with
# "cannot set 'NAME' attribute of immutable type 'TYPE'" (the delete text also says "set", as CPython's, and is raised
# before the name is looked up); a Python subclass is a heap type and stays mutable; the flag is not inherited and
# instances are unaffected. _socket.socket is the native type that carries the flag (POSIX only: Windows prints just "nt"
# for that part). SAFETY: no socket is created; nothing is bound or connected.


def attempt(label, fn):
    try:
        fn()
        print(label, "ok")
    except Exception as e:
        print(label, type(e).__name__, e)


for tag, cls in (("int", int), ("bool", bool), ("object", object), ("str", str), ("list", list), ("dict", dict),
                 ("ValueError", ValueError), ("type", type)):
    attempt(tag + " set", lambda cls=cls: setattr(cls, "foo", 1))
    attempt(tag + " set dunder", lambda cls=cls: setattr(cls, "__name__", "x"))
    attempt(tag + " type.__setattr__", lambda cls=cls: type.__setattr__(cls, "foo", 1))
    attempt(tag + " type.__delattr__", lambda cls=cls: type.__delattr__(cls, "foo"))
    attempt(tag + " del missing", lambda cls=cls: delattr(cls, "nope"))
attempt("int del real", lambda: delattr(int, "real"))
attempt("int del present", lambda: delattr(int, "bit_length"))
print(hasattr(int, "foo"), int.bit_length(5))


class I(int):
    pass


attempt("subclass set", lambda: setattr(I, "foo", 1))
print(I.foo, I(5).foo, hasattr(int, "foo"))
attempt("subclass del", lambda: delattr(I, "foo"))
print(hasattr(I, "foo"))


class J(I):
    pass


attempt("sub-subclass set", lambda: setattr(J, "bar", 2))
print(J.bar, hasattr(I, "bar"))
i = I(3)
i.x = 2
print(i.x, i + 1)


class M(type):
    def __setattr__(cls, name, value):
        print("meta set", name)
        super().__setattr__(name, value)

    def __delattr__(cls, name):
        print("meta del", name)
        super().__delattr__(name)


class W(int, metaclass=M):
    pass


W.a = 1
del W.a

print(os.name)
if os.name == "posix":
    import _socket
    import socket

    attempt("_socket set", lambda: setattr(_socket.socket, "foo", 1))
    attempt("_socket set dunder", lambda: setattr(_socket.socket, "__name__", "x"))
    attempt("_socket type.__setattr__", lambda: type.__setattr__(_socket.socket, "foo", 1))
    attempt("_socket del present", lambda: delattr(_socket.socket, "close"))
    attempt("_socket del missing", lambda: delattr(_socket.socket, "nope"))
    print(hasattr(_socket.socket, "foo"), callable(_socket.socket.close))
    attempt("socket.socket set", lambda: setattr(socket.socket, "foo", 1))
    print(socket.socket.foo, hasattr(_socket.socket, "foo"))
    attempt("socket.socket del", lambda: delattr(socket.socket, "foo"))
    print(hasattr(socket.socket, "foo"))

    class S(_socket.socket):
        pass

    attempt("socket subclass set", lambda: setattr(S, "foo", 1))
    attempt("socket subclass del", lambda: delattr(S, "foo"))
    print(S.__name__, issubclass(S, _socket.socket))
