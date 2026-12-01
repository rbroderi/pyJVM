# C1 ticket 8: a class __dict__ has no __qualname__ (and no __name__ unless the body sets one) and has __doc__;
# enum._test_simple_enum compares the __dict__ of two enum classes (test_httplib.test_simple_httpstatus).
import enum
import http


class C:
    a = 1

    def m(self):
        return 2


class D:
    "doc of D"


def show(label, fn):
    try:
        r = fn()
        print(label, "->", repr(r))
    except Exception as e:
        print(label, "-> EXC", type(e).__name__, e)


show("'__name__' in C.__dict__", lambda: "__name__" in C.__dict__)
show("'__qualname__' in C.__dict__", lambda: "__qualname__" in C.__dict__)
show("'__name__' in vars(C)", lambda: "__name__" in vars(C))
show("'__doc__' in C.__dict__", lambda: ("__doc__" in C.__dict__, C.__dict__["__doc__"]))
show("D.__dict__['__doc__']", lambda: D.__dict__["__doc__"])
show("C.__dict__ has a, m, __module__", lambda: ("a" in C.__dict__, "m" in C.__dict__, C.__dict__["__module__"]))
# __dict__ and __weakref__ are filtered: the class __dict__ is still a dict snapshot without them (plan section 7)
show("type X keys", lambda: sorted(k for k in type("X", (), {"a": 1}).__dict__ if k not in ("__dict__", "__weakref__")))
show("C.__name__, C.__qualname__", lambda: (C.__name__, C.__qualname__))


class Body:
    __name__ = "bodyname"


# a __name__ from the class body stays in the dict; the class keeps its own name
show("Body __name__", lambda: ("__name__" in Body.__dict__, Body.__dict__.get("__name__"), Body.__name__))


def simple_expected():
    @enum._simple_enum(enum.IntEnum)
    class S:
        A = 1
        B = 2
    return S


def simple_checked():
    # a separate function, so both classes are named S without `C.__name__ = x` (ticket 19)
    class S(enum.IntEnum):
        A = 1
        B = 2
    return S


def simple():
    expected, checked = simple_expected(), simple_checked()
    checked.__qualname__ = expected.__qualname__
    enum._test_simple_enum(checked, expected)
    return "same"


show("_test_simple_enum small", simple)


def httpstatus():
    # as test_httplib.test_simple_httpstatus: an IntEnum built from the same members as http.HTTPStatus
    # (the member list differs per lane, so it is read from http.HTTPStatus, aliases included)
    members = {k: (m.value, m.phrase, m.description) for k, m in http.HTTPStatus.__members__.items()}

    def __new__(cls, value, phrase, description=""):
        obj = int.__new__(cls, value)
        obj._value_ = value
        obj.phrase = phrase
        obj.description = description
        return obj

    body = enum.EnumType.__prepare__("HTTPStatus", (enum.IntEnum,))
    body["__new__"] = __new__
    for k, v in list(http.HTTPStatus.__dict__.items()):
        if isinstance(v, property):
            body[k] = property(v.fget)
    for k, v in members.items():
        body[k] = v
    Checked = enum.EnumType("HTTPStatus", (enum.IntEnum,), body)
    Checked.__qualname__ = http.HTTPStatus.__qualname__
    Checked.__module__ = http.HTTPStatus.__module__
    enum._test_simple_enum(Checked, http.HTTPStatus)
    return "same"


show("_test_simple_enum HTTPStatus", httpstatus)
