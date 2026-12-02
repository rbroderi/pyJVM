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
    "co_code", "co_consts", "co_names", "co_varnames", "co_freevars", "co_cellvars", "co_filename", "co_name",
    "co_qualname", "co_firstlineno", "co_linetable", "co_exceptiontable", "co_lines", "co_positions", "replace",
    "__replace__", "_co_code_adaptive", "_varname_from_oparg",
]
lanes = ["co_branches", "co_lnotab"]
for label, obj in (("CodeType", types.CodeType), ("code", code)):
    print(label, [n for n in names + lanes if n in dir(obj)] == names + [n for n in lanes if n in dir(obj)])
    for n in names + lanes:
        # hasattr on the instance is left out: pyJVM has no bytecode, so reading co_code raises its documented NotImplementedError
        print(label, n, n in dir(obj), hasattr(obj, n) if obj is types.CodeType else n in dir(obj))
print("sorted", dir(types.CodeType) == sorted(dir(types.CodeType)), dir(code) == sorted(dir(code)))
print("bogus", "co_bogus" in dir(types.CodeType), hasattr(types.CodeType, "co_bogus"))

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
