# N6 ctypes ticket 2: Python-layer spike

Date 2026-12-06. Tree: `git archive` of b8b74ae (branch `ctypes-t2` in slot B) plus a scratch overlay in
`E:\pyjvm-work\n6\ctypes\t2\` (called `t2/` below; evidence is `t2/out/`). Nothing in the repository changed except this file.
Windows x64 lanes 3.13, 3.14, 3.15; Linux (WSL Ubuntu 24.04) lane 3.15 for all items, 3.13 and 3.14 for P1 and P6.
No `hs_err*` file appeared in any run (`t2/hs/` is empty on both OSes; no java process or lock file was left).

## Method (what was and was not the real mechanism)

* Scratch loader `t2/overlay/ZzSource.java` (CjkSource pattern: `ImportSupport.execText`, `__path__ = []` prepended for packages) serves
  text from `$PYJVM_ZZ_DIR` instead of a resource, so edits need no rebuild. Names are added to `NATIVE_NAMES` by
  `t2/apply_overlay.py`; one line is added to `PyRuntime.importNative` (see P1).
* `t2/mk_zz.py` redirects the pristine PyPy files: `_rawffi` to `_pyjvm_rawffi`, `__pypy__` to `_ctypes._compat`, `_pypy_generic_alias` to
  `types`, `memoryview._pypy_raw_address` to `_rawffi.raw_address` (B1). Level 2 adds `CField`/`buffer_info`/`_memoryview_at_addr` stubs and
  makes `SimpleType` raise AttributeError for an unknown code (CPython's behaviour for `_type_ = "Zd"`).
* `t2/zz/_pyjvm_rawffi.py` and `.alt.py`: the pure-Python fake over bytearray storage (simulated address space, per-OS type codes,
  `__buffer__` on instances, strings helpers, errno / last error). FAKE-EXTRA, not in the real surface: `getaddressindll` for memmove and
  memset, and `dlopen`/`CDLL.fromhandle` handing out ints (B6). No real call is made.
* Reference outputs: the same scripts run on the lane's host CPython with the same `zz` files (`t2/cpy_shim.py`), `t2/out/*-cpy-*`.
  Linux CPython references: `*-cpy-linux-*`.

## P1: builtin package `_zz` with text-served submodules (U7): PASSES

`t2/p1.py` (24 checks): `import _zz.sub`, `from _zz.sub import x`, `_zz.sub` importing `_zz.sub2` which imports `_zz.sub` (circular) and
`_zz.leaf`, `sys.modules`, `__name__`, `import_module`, `find_spec`, `reload`-free.
Win 3.13/3.14/3.15 and Linux 3.13/3.14/3.15: output identical across lanes and OSes (`out/p1-win-31x.txt`, `out/p1-linux-31x.txt`).
Differences from CPython running the same files as a real package (`out/p1-cpy-315.txt`), all expected for a builtin:
`__path__` is `[]`, `spec.has_location` False, `__loader__` is BuiltinImporter, `is_builtin` True, module repr `(built-in)`.
One fixable difference: `__package__` and `spec.parent` of the package itself and of its submodules are `''` (CPython: `_zz`).
Ticket 10 loader should set `__package__ = name` for packages and `__package__ = parent` for submodules (extra line in `execText` setup).

Gap G1 (ticket 10, `PyRuntime.java`): serving the module through `createNative` under `NATIVE_LOCK` instead of the `importNative` hook
hangs (`PYJVM_ZZ_LOCKED=1`, `out/p1-locked-win-315.txt`: 0 bytes, jrun timeout 120 s, no hs_err), because a text module that imports its
siblings runs Python code under `NATIVE_LOCK` while the importer waits for the compiler thread. `PyRuntime.importNative` needs a
`CtypesSource.handles(name)` line like the `CjkSource` one. Ticket 10 therefore lists `PyRuntime.java` (one line). Also every dotted
submodule must be in `NATIVE_NAMES` (exact names).

## P2: redirected pristine package on the fake (U8)

`t2/p2.py`: imports all submodules; simple, pointer, array, structure, union, function types; reads and writes values (110 output lines).
Everything runs on the three Windows lanes and Linux 3.15 except the runtime gaps below. Output equals the CPython-with-fake reference except
lines 5c/5p (G3), 5l (G4). Section 5k/6l (nested struct, array of struct) need `ctypes.memmove`, covered by P3. Evidence:
`out/p2-win-31x.txt`, `out/p2-linux-315.txt`, `out/p2-cpy-*.txt`, `out/p2-cpy-linux-*.txt`.

Runtime gaps (each reproducer also run on the lane CPython; pyJVM output is identical on all three lanes and on Linux 3.15):

**G2. `cls * n` with a metaclass `__mul__` (and `n * cls` via `__rmul__`) raises TypeError.** `c_int * 3` is how every array type is made.
Owner `PyRuntime.java` (`mul`: binary operators dispatch only for PyInstance operands). Reproducer `t2/g4.py`:
```python
class M(type):
    def __mul__(cls, n): return ('mul', cls.__name__, n)
    def __rmul__(cls, n): return ('rmul', cls.__name__, n)
class A(metaclass=M): pass
print(A * 3); print(3 * A)
```
CPython: `('mul', 'A', 3)` / `('rmul', 'A', 3)`. pyJVM: `TypeError: numeric operand required: type`.
Small fix, verified in the scratch tree (`apply_overlay.py`, marker `T2PATCH_G4`; Win 3.15 and Linux 3.15 print the CPython lines): two lines at the
top of `PyRuntime.mul`: `if (a instanceof PyClass) { m = metaSpecial(a, "__mul__", b); if (m != MISSING && m != NOT_IMPLEMENTED) return m; }` and the same with
`__rmul__` for `b`. `metaSpecial` already exists. With it P2 passes sections 4h, 5.

**G3. `slice` objects have no `indices` method.** Owner: the slice attribute table next to `PyRuntime.java:4878` (`getattr` for `PySlice`; do not add a
branch to `getattrRaw`: put the method in a small new class or `NativeSubclassMethods`). Reproducer `t2/g7.py`:
```python
print(slice(1, 3).indices(10)); print(slice(None, None, -1).indices(3))
```
CPython: `(1, 3, 1)` / `(2, -1, -1)`. pyJVM: `AttributeError: 'slice' object has no attribute 'indices'` (3.13, 3.14, 3.15; Win and Linux).
Needed by PyPy `array_get_slice_params`, so `a[1:3]`, `a[::-1]`, slice assignment on ctypes arrays.

**G4. `type(name, bases, ns)` / `Meta(name, bases, ns)` called from another module gets `__module__ == '__main__'`; CPython uses the calling frame's
`__name__`.** Owner `PyRuntime.typeNew` (line ~4138, default `"__main__"`). Reproducer `t2/g7.py` plus `t2/g7mod.py` (module `g7mod` calls `type('T', (), {})`):
CPython `g7mod`, pyJVM `__main__` (items 7, 8, 9). Visible effect: `repr(c_int * 3)` is `<class '__main__.c_int_Array_3'>`. Cosmetic;
workaround in the package (`tpdict['__module__'] = ...`) is possible. Proposed owner if fixed: `PyRuntime.typeNew` taking the module from the executing frame.

**G5. Nested lambda capturing the outer lambda's parameter fails to compile.** Owner `pyjvm315/compiler.py`. Reproducer `t2/g2.py`:
```python
g = (lambda x, y: (lambda p: y)(x))
print(g(1, 2))
```
CPython `2`; pyJVM `CompileError: Name 'y' referenced before assignment`. The same shape in a `def`, a named lambda, or a differently-shaped capture compiles
(`t2/bisect_compile.py`). Not hit by the pristine package; found in my own test code. Low priority for ctypes.

P2 gap count for the stop condition: G2, G3, G4, G5 (four). G2 is the only one in the operator path and has a two-line fix; none is in class creation
semantics beyond the cosmetic `__module__`, attribute lookup or the import system.

Host-only notes (not pyJVM gaps): the fake keys `raw_address` by `id(view)`, which can match a dead view; B1 (`raw_address` for plain bytes/bytearray) must
be a real function in the primitive module (ticket 12). `from _rawffi.alt import types` needs `_pyjvm_rawffi.alt` registered as a real submodule (done).

## P3: CPython's own `import ctypes` on the fake

Stops, in order, each a runtime gap on pyJVM Windows (Linux has none):
* **G6. `sys.dllhandle` missing** (Windows only; CPython: int). `ctypes/__init__.py:551` `PyDLL("python dll", None, _sys.dllhandle)`.
  Owner: the `sys` module setup (Windows). Any int works, since `PyDLL(..., handle=int)` skips loading. Also `sys.winver` is missing (not used by ctypes).
* **G7. `nt._LOAD_LIBRARY_SEARCH_DEFAULT_DIRS` and `nt._LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR` missing** (Windows, `ctypes/__init__.py:427-436`;
  values 0x1000 and 0x100). Owner: the Windows `nt` module. `nt._getfullpathname` exists.
Reproducer: `import sys, nt; print(sys.dllhandle, nt._LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)`; CPython prints two ints, pyJVM AttributeError.
With both set by the script (`T2_DLLHANDLE=1`, p3.py) `import ctypes` completes on all three Windows lanes; on Linux 3.15 it needed nothing
(`out/p3-win-31x.txt`, `out/p3-linux-315.txt`). 3.13 and 3.14 outputs equal 3.15 except `_memoryview_at_addr` (absent in 3.13).
Package stops on the host CPython (not pyJVM gaps, fixed at level 2 in `mk_zz.py`): `from _ctypes import CField` (3.15 `ctypes.__init__`), complex `_type_`
raising ValueError instead of AttributeError.

After `import ctypes`: `c_int*3`, Structure, nested struct assignment, array of struct, CFUNCTYPE/PYFUNCTYPE on a Python callable, py_object, errno,
`c_wchar_p`, `CDLL(None)`/`cdll.msvcrt` attribute access, `pythonapi`, `ctypes.util`, `wintypes`, `_endian` all work against the fake (`memmove`/`memset` via
the FAKE-EXTRA addresses).

**B7 spy** (callables wrapped through `PYFUNCTYPE`; `out/p3-win-315.txt`, same on 3.13/3.14, Linux 3.15):
`cast(obj, typ)` calls `_cast_addr(int, obj, typ)`: the first argument is already the integer address (c_void_p conversion of `obj`: an `int` for ints, the
address of the array for ctypes arrays), the second is the original Python object (`int`, `c_long_Array_2`, `bytes`, `c_void_p`, `NoneType`), the third the
target type (`PointerType` or `SimpleType`). `string_at(ptr, size)` calls `_string_at_addr(int, int)`; `wstring_at` calls `_wstring_at_addr(int, int)`; the
object itself (array/bytes) never reaches them; `string_at(array, 2)` converts through c_void_p first. So no closure is needed for the PYTHONAPI callables
(B7) as long as c_void_p.from_param of bytes works (B1): `cast(b'abc', c_char_p)` fails on the fake (ValueError "no raw address", surfaced as
`AttributeError: 'int' object has no attribute 'value'` because a failed PYFUNCTYPE callback returns 0 after `write_unraisable`).

## P4: import time and memory (U9)

`t2/p4.py` imports `_ctypes` and the 9 submodules; the fake modules compile with the in-process compiler (results cached on disk per build cache).
CPython reference (`measure/importtime-*.txt`, best of 5): `import ctypes` cumulative 10.9 ms Win 3.15 (`_ctypes` 5.5 ms), 2.6 ms Linux 3.15.

| lane | cold (nothing cached) | warm (cached compile), two runs | after full GC, heap vs empty script (1 MB) |
|---|---|---|---|
| Win 3.13 | 38.5 s | 472 / 461 ms | 11 MB |
| Win 3.14 | 75.6 s | 723 / 707 ms | 15 MB |
| Win 3.15 | 122.7 s | 585 / 597 ms | 13 MB |
| Linux 3.15 | 100.6 s | 706 / 610 ms | 14 MB |

Cold time is the compile of the text (one `_ctypes` import compiles all 10 files); the 3.15 first import costs two minutes on this machine. 50 to 100 times CPython warm,
more than 10000 times cold. Creating types and instances afterwards is 5 to 7 ms; 2000 `c_int(i).value` take 140 to 225 ms. Consequence for U9: the text must be
precompiled at build time (or cached by `selfhost`) or the first `import ctypes` is a multi-minute stall; ticket 10 decides how. The JVM-heap numbers include the
compiler and the runtime, so they are an upper bound for the package alone. Evidence: `out/p4-win-31x-*.txt`, `out/p4-linux-315-*.txt`, `out/p4*-gc-*.log`.

## P5: PyPy-only builtins beyond the inventory; GenericAlias

Static check of the 13 pristine files plus runs: the package touches at run time only `__pypy__.builtinify`, `.newmemoryview`, `.bufferable`, `.write_unraisable`,
`_pypy_generic_alias.GenericAlias`, `memoryview._pypy_raw_address` and `_rawffi.exit` (via `handle_system_exit`, touches `sys.flags.inspect`; B5 removes it). Nothing
else from `__pypy__`. Also used: `_thread._local`, `weakref`, `traceback`, `struct`, `__del__`; all present.
`types.GenericAlias(list, int)` (`t2/g6.py`): repr, `__origin__`, `__args__`, equality, hash, `list[int] == g`, call, `__class_getitem__ = classmethod(GenericAlias)`, metaclass
`__getitem__` match CPython on all three lanes (`out/g6-win-31x.txt`). `(c_int * 3)[int]` gives `...c_int_Array_3[int]` (P2 5l; only the `__module__` prefix differs, G4).
Minor: `types.GenericAlias(list)` message is `unsupported builtin constructor GenericAlias` (CPython `GenericAlias expected 2 arguments, got 1`).
`sys.dllhandle` and `sys.winver` are absent (G6).

## P6 (B2): `__buffer__` on a Python class, three lanes

`t2/p6.py`, 28 checks, both OSes (Linux 3.13/3.14/3.15), identical on all (`out/p6-win-31x.txt`, `out/p6-linux-31x.txt`, references `out/p6-cpy-*`).
Pass: `memoryview(inst)` (read and write-through), `bytes(inst)`, `bytearray(inst)`, `BytesIO.write`, `struct.unpack_from`, hashlib, `zlib.crc32`, `bytes.join`/concat,
`int.from_bytes`, subclasses, metaclass and `__slots__` classes, `flags` argument seen as an int, `array.frombytes`, `os.write(fd, inst)`, `memoryview(memoryview)`,
`cast`, wrong return type message. Fail (**G8**, a writable-buffer consumer does not accept a `__buffer__` object; owner `BufferProtocol.java` helper used by
`IoUtil.java` (`fill`, `bufferSize`, BytesIO/file `readinto`), `StructModule.java` (`writable`, `pack_into`), and `PosixOsFds.java`/`PosixSocketIo.java` for `os.readv`/`recv_into`):
```python
class B:
    def __init__(s): s.b = bytearray(8)
    def __buffer__(s, flags): return memoryview(s.b)
import io, struct
bio = io.BytesIO(b'01234567'); b = B()
print(bio.readinto(b), bytes(b.b))
struct.pack_into('<i', b, 0, 0x01020304); print(bytes(b.b))
```
CPython (3.13, 3.14, 3.15): `8 b'01234567'` and `b'\x04\x03\x02\x01\x00\x00\x00\x00'`. pyJVM: `TypeError: readinto() argument 1 must be read-write bytes-like object, not B`
and `pack_into() argument 2 must be read-write bytes-like object, not B` (3.13/3.14 text: `argument must be read-write ...`). Also `file.readinto` raw and buffered.
Minor text: `memoryview(object())` lacks CPython's `, not 'object'` suffix. B2 with `bufferable = object` therefore works for read paths now; `from_buffer`-style writes
into ctypes objects through `readinto` need G8.

## Stop conditions

P1 passed. P2 lists four runtime gaps (G2-G5), none needing more than a small fix in class creation, attribute lookup or the import system. Not fired.

## Runtime gaps for ticket 9 (scope list)

| id | gap | owner file | size |
|---|---|---|---|
| G2 | `cls * n`, `n * cls` with metaclass `__mul__`/`__rmul__` | `PyRuntime.java` (`mul`) | 2 lines, verified |
| G3 | `slice.indices` | slice methods (new small class; not `getattrRaw`) | small |
| G8 | writable buffer consumers ignore `__buffer__` objects (`readinto`, `pack_into`, `readv`, `recv_into`) | `BufferProtocol.java`, `IoUtil.java`, `StructModule.java`, `PosixOsFds.java`, `PosixSocketIo.java` | medium |
| G6 | `sys.dllhandle` (Windows) | sys module setup | 1 line |
| G7 | `nt._LOAD_LIBRARY_SEARCH_DEFAULT_DIRS`, `_DLL_LOAD_DIR` | Windows `nt` module | 2 lines |
| G4 | `__module__` of classes made by `type()` called from another module | `PyRuntime.typeNew` | cosmetic; package workaround exists |
| G5 | nested lambda capture | `compiler.py` | not blocking |
| G1 | `PyRuntime.importNative` hook for `CtypesSource`; `__package__`/`spec.parent` of builtin packages | `PyRuntime.java`, loader (ticket 10) | 1 line + loader |

## Deviations and not verified

* The overlay lives in a `git archive` copy, not in the slot; modules come from `$PYJVM_ZZ_DIR`, not resources. FAKE-EXTRA entries (memmove/memset addresses,
  `dlopen`/`fromhandle` ints) are not part of the real primitive surface. No real native call, callback trampoline, errno or last error was exercised.
* Linux 3.13 and 3.14 ran P1 and P6 only. aarch64, macOS: not touched.
* Cold-compile times come from one run each after a runtime rebuild; warm times from two runs. Memory is JVM heap after `System.gc()`, not RSS.
* Bit fields, `from_buffer(bytearray)` (B1), `CField` as a real type, callbacks that raise, `PYFUNCTYPE` against the real primitive are ticket 12/13 material.
