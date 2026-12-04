"""dir() and the class attributes of types.CodeType and of a code object list CPython's names.

unittest.mock builds a spec_set from dir(CodeType) (AsyncMock sets code_mock.co_flags), so a missing name
makes NonCallableMock.__setattr__ raise AttributeError.
"""
import sys
import types
import unittest.mock as mock

code = (lambda: 0).__code__
names = [
    "co_argcount", "co_posonlyargcount", "co_kwonlyargcount", "co_nlocals", "co_stacksize", "co_flags",
    "co_consts", "co_names", "co_varnames", "co_freevars", "co_cellvars", "co_filename", "co_name",
    "co_qualname", "co_firstlineno", "co_linetable", "co_exceptiontable", "co_lines", "co_positions", "replace",
    "__replace__", "_co_code_adaptive", "_varname_from_oparg",
]
lanes = ["co_branches", "co_lnotab"]
for label, obj in (("CodeType", types.CodeType), ("code", code)):
    print(label, [n for n in names + lanes if n in dir(obj)] == names + [n for n in lanes if n in dir(obj)])
    for n in names + lanes:
        print(label, n, n in dir(obj))   # co_code is not listed: pyJVM has no bytecode (dis.dis relies on its NotImplementedError)
print("sorted", dir(types.CodeType) == sorted(dir(types.CodeType)), dir(code) == sorted(dir(code)))
print("bogus", "co_bogus" in dir(types.CodeType), hasattr(types.CodeType, "co_bogus"), hasattr(code, "co_bogus"))
print("hasattr", hasattr(code, "replace"), hasattr(code, "__replace__"), hasattr(code, "co_lines"), hasattr(code, "co_flags"),
      hasattr(types.CodeType, "replace"), hasattr(types.CodeType, "__replace__"))

# Every name dir() lists must be readable or an AttributeError (not another error): getmembers and create_autospec depend on it.
import copy
import inspect
print(len(inspect.getmembers(code)) > 0)
print(mock.create_autospec(code) is not None)
print(copy.replace(code, co_flags=3).co_flags, code.__replace__(co_flags=17).co_flags, code.replace(co_flags=19).co_flags,
      types.CodeType.replace(code, co_flags=35).co_flags, types.CodeType.__replace__(code, co_flags=1).co_flags)

# The AsyncMock spec path (mock sets code_mock.co_flags with spec_set=CodeType)
class C:
    async def am(self):
        pass

    def m(self):
        pass

obj = C()
with mock.patch.object(obj, "am") as patched:
    print(type(patched).__name__)
spec = mock.NonCallableMock(spec_set=types.CodeType)
spec.co_flags = 3
spec.co_name = "x"
print(spec.co_flags, spec.co_name)
try:
    spec.co_bogus = 1
except AttributeError as e:
    print("AttributeError", e)
print(mock.AsyncMock().__code__.co_flags & 0x80 != 0)
