# C1 ticket 8: a class with a builtin exception base inherits that base's __init__, __new__, __str__, __repr__
# (http.client.LineTooLong calls HE.__init__ explicitly); instances find them before __getattr__.
import http.client
import sys


class HE(Exception):
    pass


class LTL(HE):
    def __init__(self, t):
        HE.__init__(self, "got more than %d bytes when reading %s" % (5, t))


class OE(OSError):
    pass


class KE(KeyError):
    pass


class GE(Exception):
    def __getattr__(self, name):
        return "proxied:" + name


def show(label, fn):
    try:
        r = fn()
        print(label, "->", repr(r))
    except Exception as e:
        print(label, "-> EXC", type(e).__name__, e)


show("LTL('x').args", lambda: LTL("x").args)
show("str(LTL('x'))", lambda: str(LTL("x")))
show("HE.__init__ is Exception.__init__", lambda: HE.__init__ is Exception.__init__)
show("LTL.__init__ is HE.__init__", lambda: LTL.__init__ is HE.__init__)
show("HE.__init__(e, 1, 2)", lambda: (e := HE("a"), HE.__init__(e, 1, 2), e.args)[2])
show("HE.__str__(HE('s'))", lambda: HE.__str__(HE("s")))
show("HE.__repr__(HE('s'))", lambda: HE.__repr__(HE("s")))
show("HE.__new__(HE).args", lambda: (type(HE.__new__(HE)).__name__, HE.__new__(HE).args))
show("HE.__new__(HE, 1).args", lambda: HE.__new__(HE, 1).args)
show("HE.__init__(None)", lambda: HE.__init__(None))
show("HE('s').__str__()", lambda: HE("s").__str__())
show("HE('s').__repr__()", lambda: HE("s").__repr__())
show("e.__init__(7)", lambda: (e := HE("a"), e.__init__(7), e.args)[2])
show("HE('s').__ne__(1)", lambda: HE("s").__ne__(1))
show("HE.__ne__ is object.__ne__", lambda: HE.__ne__ is object.__ne__)
show("hasattr HE", lambda: [hasattr(HE, n) for n in ("__init__", "__new__", "__str__", "__repr__", "__lt__", "__sizeof__")])
show("LineTooLong", lambda: (http.client.LineTooLong("header line").args, str(http.client.LineTooLong("header line"))))
show("OE.__init__ is OSError.__init__", lambda: OE.__init__ is OSError.__init__)
show("OE.__str__(OE(2, 'x'))", lambda: OE.__str__(OE(2, "x")))
show("OE(2, 'x').errno", lambda: (OE(2, "x").errno, OE(2, "x").strerror))
show("KE.__str__(KE('k'))", lambda: KE.__str__(KE("k")))
show("str(KE('k'))", lambda: str(KE("k")))
show("KE.__repr__/__str__ two args", lambda: (KE.__repr__(KE("k")), KE.__str__(KE("a", "b"))))
show("OE repr/str", lambda: (OE.__repr__(OE(2, "x")), OE.__str__(OE("only")), OE.__str__(OE(2, "x", "fn"))))
show("HE.__repr__ no/two args", lambda: (HE.__repr__(HE()), HE.__repr__(HE(1, "b"))))
show("slot identity", lambda: (HE.__str__ is BaseException.__str__, KE.__str__ is KeyError.__str__,
                               OE.__str__ is OSError.__str__, HE.__repr__ is BaseException.__repr__))
show("Exception.__str__(KE('k'))", lambda: Exception.__str__(KE("k")))
show("HE.__str__(1)", lambda: HE.__str__(1))
show("HE.__repr__(1)", lambda: HE.__repr__(1))
show("KeyError.__str__(ValueError('v'))", lambda: KeyError.__str__(ValueError("v")))
show("OSError.__str__(ValueError('v'))", lambda: OSError.__str__(ValueError("v")))
show("HE.__str__(HE('a'), 1)", lambda: HE.__str__(HE("a"), 1))
show("GE().foo", lambda: GE().foo)
show("GE('m').__str__()", lambda: GE("m").__str__())
show("GE('m').__lt__(1)", lambda: GE("m").__lt__(1))
show("GE('m').args", lambda: GE("m").args)


# the other builtin exceptions with their own __str__: the type, instance and super() forms
# (str() of the Unicode and SyntaxError subclasses is not part of ticket 8)
def own_str_forms(base, args):
    class Sub(base):
        pass

    class Sup(base):
        def __str__(self):
            return "S:" + super().__str__()
    return (base.__str__(Sub(*args)), Sub(*args).__str__(), Sup(*args).__str__())


for base, args in [
    (ExceptionGroup, ("m", [ValueError(1)])),
    (BaseExceptionGroup, ("m", [KeyboardInterrupt(), ValueError(2)])),
    (UnicodeEncodeError, ("ascii", "\xe9a", 0, 1, "ordinal not in range(128)")),
    (UnicodeDecodeError, ("utf-8", b"\xff", 0, 1, "invalid start byte")),
    (UnicodeTranslateError, ("\xe9", 0, 1, "no mapping")),
    (SyntaxError, ("msg", ("f.py", 3, 1, "x y", 3, 2))),
    (SyntaxError, ("only",)),
    (ImportError, ("cannot import",)),
    (ImportError, ("a", "b")),
]:
    show(base.__name__ + " own __str__", lambda: own_str_forms(base, args))
show("ImportError name=", lambda: ImportError.__str__(type("IE", (ImportError,), {})("x", name="m")))
show("own __str__ identity", lambda: (type("G", (ExceptionGroup,), {}).__str__ is BaseExceptionGroup.__str__,
                                      type("U", (UnicodeDecodeError,), {}).__str__ is UnicodeDecodeError.__str__))
show("UnicodeDecodeError.__str__(1)", lambda: UnicodeDecodeError.__str__(1))
