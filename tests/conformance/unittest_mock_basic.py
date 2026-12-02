import os
import unittest
from unittest import mock


class Thing:
    def method(self, x):
        return x * 2

    attr = "real"


m = mock.Mock(return_value=3)
print(m(1, a=2), m.call_count, m.call_args)
m.assert_called_once_with(1, a=2)
try:
    m.assert_called_once_with(9)
except AssertionError:
    print("assertion raised")

mm = mock.MagicMock()
mm.foo.bar.return_value = 5
print(mm.foo.bar(), len(mm), bool(mm), int(mm))
print(mm.foo.bar.mock_calls)

side = mock.Mock(side_effect=[1, 2, ValueError("boom")])
print(side(), side())
try:
    side()
except ValueError as exc:
    print("side effect", exc)

with mock.patch("os.getcwd", return_value="/fake"):
    print(os.getcwd())
print(os.getcwd() != "/fake")

with mock.patch.object(Thing, "attr", "patched"):
    print(Thing.attr)
print(Thing.attr)


@mock.patch.object(Thing, "method")
def decorated(patched):
    patched.return_value = 99
    print(Thing().method(1), patched.call_args_list)


decorated()

spec = mock.Mock(spec=Thing)
spec.method.return_value = 7
print(spec.method(2))
try:
    spec.nonexistent
except AttributeError:
    print("autospec rejects unknown attribute")

with mock.patch.dict(os.environ, {"PYJVM_MOCK_VAR": "yes"}):
    print(os.environ["PYJVM_MOCK_VAR"])
print("PYJVM_MOCK_VAR" in os.environ)

# NonCallableMock.__setattr__ / __delattr__ (C1 ticket 13)
r = mock.Mock()
r.__repr__ = mock.Mock(return_value="<R>")
print(repr(r))
d = mock.Mock()
d.attr = 1
del d.attr
try:
    d.attr
except AttributeError:
    print("deleted attribute raises")
d2 = mock.Mock()
del d2.child
try:
    d2.child
except AttributeError:
    print("deleted child raises")
ms = mock.MagicMock(spec=Thing)
ms.method.return_value = 11
print(ms.method(1), hasattr(ms, "__len__"), hasattr(ms, "__repr__"))
mall = mock.MagicMock()
print(len(mall), list(iter(mall)), 3 in mall, mall.__len__.return_value)
try:
    ms.missing = 1
    print("spec set allowed", ms.missing)
except AttributeError as exc:
    print("spec set refused", exc)
strict = mock.Mock(spec_set=Thing)
try:
    strict.other = 1
except AttributeError as exc:
    print("spec_set refused", exc)

pm = mock.PropertyMock(return_value=4)
print(pm(), mock.sentinel.token is mock.sentinel.token, mock.ANY == 5, mock.call(1, b=2))
