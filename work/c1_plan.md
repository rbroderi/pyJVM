# C1 plan: core defects found during N3

Written 2026-11-27 by a planning agent. Parent: the N3 reports (`work/n3/cpython_test_asyncio.md`, `cpython_test_servers.md`, `cpython_test_socket.md`) and the HANDOFF entries for N3 tickets 10-14 and I-D. C1 fixes defects in the **core** (compiler, `PyRuntime`, the shared `os` module) that N3 found and left as "report only". Format, gates and SAFETY follow `work/n3_plan.md`; where this plan says "N3 x.y" it means that section, unchanged.

Executors: one implementer agent per ticket, of the tier on the ticket's "Implementer tier" line (Sonnet by default; Opus where the line says so; never Fable; no ticket is mechanical enough for Haiku). After an implementer reports, a Haiku agent reruns the ticket's acceptance tests and the mechanical checks (K-min, W-min, methodsize, checklist items 1, 2, 8, 9) and hands the logs to the reviewer; then a fresh Opus agent reviews the ticket's diff (the ticket's checklist plus section 4) before the lead merges it. Every design choice is made here. An implementer who finds a fact that contradicts this plan stops and reports; they do not pick an alternative.

## 0. How this plan was checked (and what was not)

**Read:** `n3` at `e68acc4` (N3 ticket 12 merged while this plan was written, so its core changes are in the base). All line numbers below are of that commit. There is **one runtime tree** (`runtime/pyjvm315/runtime`, 243 files); the three lanes share it and differ only through `LangVersion.atLeast`.

**Measured on CPython 3.13.18 / 3.14.10 / 3.15.2** (uv-managed, Windows; the POSIX items in WSL on `~/pyjvm-n0/.venv31x`), CPython only: every reference value in section 3. Probe sources and outputs are in `E:\pyjvm-work\c1\probe\` (outside the repo, durable; copied there from the planner's scratchpad on 2026-11-27) (`c1_probe.py`, `c1_probe2.py`, `cpy_extra.py`, `cpy_desc.py`, `posix_probe.py`, `p2\`, `p3\`, `p4\`, the `cpy-3.1x.txt`, `extra-3.1x.txt`, `desc-3.1x.txt`, `posix-31x.txt` outputs and the pyJVM results `jvm-315-*.json`, `diff1.txt`, `diff2.txt`). Ticket 0 copies it to `work/c1/probes/`; section 3 holds every value a ticket needs.

**Measured on pyJVM:** the same probes through `python -m pyjvm315.conformance <probe> --selfhosted --json`, **Windows, 3.15 lane only**, tree `E:\pyjvm-work\wt-n3-A` (at `3a72b47` for the first two runs, at `e68acc4` for the last two), four runs, one run-lock slot each, under a timeout. "pyJVM today" in section 1 is from those runs unless marked "N3 report".

**Not verified** (flagged again where used):
- U1. pyJVM was run on the 3.15 lane on Windows only. The 3.13/3.14 lanes and Linux were not run by the planner. The POSIX defects (4, 5, 6, 21) are taken from the N3 reports and from reading the code.
- U2. No fix was prototyped. Every design is from reading the code.
- U3. Test counts per defect are the N3 reports' (3.15 lane, Linux). The gains in ticket 18 are estimates.
- U4. Ticket 7 assumes that `type(int) is type` alone makes `pickle.py` take its `save_type` path for builtin types. The reasoning is from `pickle.py`'s dispatch; it was not run.
- U5. Honouring `__setattr__`/`__delattr__` (ticket 13) makes stdlib code run that pyJVM has always skipped (`enum`, `dataclasses(frozen=True)`, `email.policy`, `_pydecimal`, `unittest.mock`). What that exposes is unknown; checkpoint C-E is the first complete check.
- U6. Which function shapes reach `setFunctionAttributes` (the docstring fact ticket 6 needs) was read for `def` and `lambda` only (compiler.py:2106-2110, 2227-2228), not for every method-registration path.
- U7. `syscall(SYS_getdents64, ...)` through FFM (ticket 2) and `struct utsname` (6 x 65 bytes, ticket 3) are from the kernel and glibc ABI, not probed in a JVM. Ticket 2 and ticket 3 each begin with a C/ctypes measurement.
- U8. The claim that only classes with a builtin exception base in more than one branch get a different `PyClass.mro` in ticket 5 is an argument, not a measurement; the ticket prints before/after MROs of the stdlib's exception classes.
- U9. The buffer flags CPython passes to `__buffer__` were measured only for `memoryview()` (284, `PyBUF_FULL_RO`); ticket 9 measures the others first.
- U10. Sizes are estimates. Tickets 8, 10 and 13 are the largest.

**Slip while measuring:** one PowerShell line ended with a bare `python -c "print(1)"` (it printed nothing useful and wrote nothing). The rule is uv only; do not copy that line.

## 1. Defects, root causes, tickets

"Wider" means the planner's probes showed the listed defect to be one symptom of a larger gap; the ticket fixes the gap.

| # | Defect | Root cause (file:line at `e68acc4`) | pyJVM today | Ticket |
| --- | --- | --- | --- | --- |
| 1 | `bytes(obj)` ignores `__bytes__` | `PyRuntime.bytesFromObject` 2064-2075 never looks up `__bytes__`; it falls to `bytesFromIterable` 2059 | `TypeError: 'B' object is not iterable` (probe) | 4 |
| 2 | `co_flags` is 0 | `PyFrameSupport.codeAttr` :178 returns `0L` for `co_flags`, `co_argcount`, `co_posonlyargcount`, `co_kwonlyargcount`, `co_nlocals` and `()` for `co_varnames`/`co_freevars`; `PyRuntime.getattr` 4109 builds a new `PyCode` from name, file and line only. **Wider:** `inspect.signature(f)` is `()`; `f.__code__ is f.__code__` is False; a lambda's `__qualname__` is always `'<lambda>'` (compiler.py:2227) | probe | 6 |
| 3 | suspension inside AugAssign | compiler.py `gen_stmt` 1780-2023 has no branch for `AugAssign`; 2021-2022 raises. **Wider:** `Raise` (with an expression), `Assert` and `Delete` hit the same line, and `gen_with` 1887 compiles the context expression with `self._expr`, so `with f(await x):` fails with "Unsupported expression: YieldFrom" | probe (`exec`) | 1 |
| 4 | surrogateescape paths | `PosixModule.pathString` :165 decodes `bytes` as strict UTF-8; `PosixFiles.mkdir` :155, `delete` :160, `move` :172 go through `java.nio` (`PosixModule.resolve` :75, `Path.of`), which throws `InvalidPathException` ("Malformed input ...", surfaced as TypeError through `PyRuntime.pythonExceptionType` 3125) for a lone surrogate; `PosixModule.listdir` :224-231 and `PosixFiles.scandir` :284-302 take names from `Path.getFileName().toString()` (U+FFFD) and encode results with `getBytes(UTF_8)` (:229, `fromName` :316). These two classes are the **shared** `os` module (Windows loads them) | N3 report | 2 |
| 5 | `os.uname` missing | no `uname` in the runtime | N3 report | 3 |
| 6 | `os.mkfifo` missing | no `mkfifo` in the runtime | N3 report | 3 |
| 7 | two builtin exception bases | `classAddBase` 3151-3156 keeps only names (`ownExcBases`) and one "primary" base; `getattr` `__mro__` 4307-4319 appends each base's parent chain without a C3 merge; `typeMro` 3503-3516 (used by `issubclass`, `super`) follows the first chain only; `explicitBasesTuple` 3219-3226 lists one builtin base. **Wider:** `PyClass.mro` (method lookup order) is wrong when a builtin base blocks a class: `class D(F1, Z1)` resolves `who()` to `A1`, CPython to `Z1` (3.5); `str(Foo('k'))` loses the KeyError quoting; inconsistent bases are accepted | probe | 5 |
| 8 | `type(int).__name__` | `typeName` 72-115 has no `PyBuiltinType` line and falls to `getClass().getSimpleName()` (114); `typeOf` 415 then makes a builtin type named `PyBuiltinType`, so `type(int) is type` is False | probe | 7 |
| 9 | exception subclass `__init__` | `getattr`, `PyClass` branch 4333-4353: the fallbacks at 4344, 4349, 4352 are for `exceptionBase == null` only; a class with a builtin exception base never consults that base. **Wider:** `HE.__new__`, `HE.__str__`, `HE.__repr__` are missing too | probe | 8 |
| 10 | `bytes += array.array` | `add` 894-921: line 900 needs a `PyByteSequence` right operand; an `array` (a `PyInstance`) falls to `number()` (65). `bytes + array` and `bytearray + array` fail the same way; `bytearray += array` works (`iadd` 867) | probe | 4 |
| 11 | dict subclass `__missing__` via bound `__getitem__` | `NativeSubclassMethods.instanceAttribute` :88-94 binds `__getitem__` to `inst.payload` (the raw dict). `q[k]`, `dict.__getitem__(q, k)` and `Q.__getitem__(q, k)` already match CPython; `collections.defaultdict(int).__getitem__(3)` fails too | probe | 4 |
| 12 | enum name defect | `getattr`, `PyClass` `__dict__` branch 4324-4331 adds `__name__` (4329) and the class attrs hold `__qualname__`; `enum._test_simple_enum` compares the two classes' `__dict__` and reports `'__name__'` (probe output). CPython's class `__dict__` has neither key | probe | 8 |
| 13 | `delattr` ignores `__delattr__` | `delattr` 4467-4471 and `setattr` 4396-4402 call a class hook only when the class is `sealed`. **Wider:** user `__setattr__`, `__delattr__` and `__getattribute__` are never called, as statements or through the builtins, on instances or (metaclass) on classes. mock's `m.__repr__ = ...` defect in the asyncio report is this | probe | 13, 16 |
| 14 | pickle of builtin types | consequence of 8: `pickle.py` dispatches on `type(obj)`; a builtin type is not a `type`, so it falls to `int.__reduce_ex__` (`callBuiltinTypeMethod` 3801: "is not implemented"). It fails at **every** protocol, not only 0-2. **Wider:** `pickle.dumps(P())` and `copy.copy(P())` of a plain instance fail at every protocol ("Can't pickle type object", "un(shallow)copyable object"): there is no `object.__reduce_ex__`, `__reduce__`, `__getstate__` (3801-3803) | probe | 7, 10 |
| 15 | `repr(function)` | `PyFunction.toString` :185. **Wider:** every default repr is a Java `toString`: nested functions and lambdas print the Java method name (`<function __py_nested_8_inner>`), instances `<C object>`, generators `<generator object>`, `staticmethod` objects `pyjvm315.runtime.PyMethodDescriptor@212b5695`, `len` `PyBuiltinFunction[name=len]`, `object()` `pyjvm315.runtime.PyObject@...` | probe | 11 |
| 16 | object `__ne__` | `getattr`, `PyInstance` branch 4355-4380: after the class and `__getattr__` lookups only `__dir__`, `__init__`, `__format__`, `__doc__` exist (4375-4378). **Wider:** an instance has none of `__eq__ __ne__ __lt__ __le__ __gt__ __ge__ __hash__ __repr__ __str__ __sizeof__ __reduce__ __reduce_ex__ __getstate__ __setattr__ __delattr__ __getattribute__ __init_subclass__ __subclasshook__ __new__`; a class has only `__eq__ __ne__ __hash__ __new__ __init__ __subclasshook__` (4344-4352) | probe | 8 |
| 17 | coroutine `__name__` | `getattr` 4146-4148 and 4268-4270 know only the method names and `gi_*`/`cr_*`/`ag_*`; generators and async generators lack `__name__`/`__qualname__` too, and assigning them fails in `setattrRaw` 4465 | probe | 11 |
| 18 | `warnings.warn` on a native frame | `WarningsModule.warn` :81 calls `Namespaces.globalsOfOwner(frame.owner)`; it raises for a native owner. Only the level that lands on the native frame fails (stacklevel 2 through `Context.run`; 1, 3, 50 match) | probe | 14 |
| 19 | `class S(staticmethod)` | `instantiateDefault` 3670-3671 raises "takes no arguments" when no Python `__init__` exists; `descriptorInit` 3179-3189 is reached only from an explicit `super().__init__`. Also: `S()` returns an object; `Px(property)` and `CMx(classmethod)` fail the same way; `staticmethod.__new__` is missing; `isinstance(S(len), staticmethod)` cannot be true (4541) | probe | 12 |
| 20 | class keywords not rejected | `classFinalizeWithKeywords` 3493-3495 rejects only when `cls.metaclass == null`; `object.__init_subclass__(**kw)` reaches `callFunction` 2761 ("method takes no keyword arguments") | probe | 12 |
| 21 | immutable but subclassable type | `PyClass.sealed` (PyClass.java:52) is the only flag; `setattrRaw` 4459 and `delattr` 4513 test it. `int.foo = 1` raises "attribute assignment on unsupported object: PyBuiltinType" | N3 report, probe | 15 |
| 22 | no general `__buffer__` | `bytesFromObject` 2064, `memoryview1` 2088 and `IoUtil.bytesLike` :39-48 know `PyByteSequence` and `array` only; `PosixSocketMsg` :193-245 has the only PEP 688 code; `bytes.__buffer__` does not exist, so `isinstance(b'', collections.abc.Buffer)` is False | probe | 9 |
| 23 | method-wrapper types | `typeName` 96-98 says `builtin_function_or_method` for every `BuiltinBoundMethod` and `NativeFunction`; `getattr` 4087-4088 returns a `NativeFunction` for `__call__` (no `__self__`); `builtinHasMethod` 3566-3582 has no generator entries | probe | 17 |
| 24 | `type.__call__` gaps | `type.__call__(cls, **kw)` already matches (N3 ticket 12). Left: `super().__call__(**kw)` in a metaclass (`callFunction` 2760-2761); `MetaA()` returns an instance and `MetaA(5)`, `MetaA('X', (), {}, 1)` say "MetaA() takes no arguments" (`instantiateDefault` 3647-3653, 3670); `typeNew` 3717 text | probe | 12 |

Found by the probes, **not** in the owner's list, planned because a listed fix depends on them: the wider parts of 3, 13, 14, 15, 16 above. Found and **not planned**: section 7.

## 2. Environment and workflow

### 2.1 Trees
- Repo `E:\pyjvm`; scratch and run-lock files in `E:\pyjvm-work`. Integration branch **`c1`**, created from `n3` (at `e68acc4` or later; N3 ticket 15 may still add docs and gates on `n3`, which the lead merges into `c1` when it lands). One commit per ticket on `c1`, made by the lead after review; **never pushed**.
- Three work slots A, B, C as N3 2.1: Windows worktree `E:\pyjvm-work\wt-c1-X` (detached at `c1`; the ticket's branch `c1-tN` is cut there), WSL clone `~/pyjvm-c1-X` (remote `win`; `.venv313/314/315` are links to `~/pyjvm-n0`'s), scratch `E:\pyjvm-work\c1\tN\` and `~/pyjvm-work/c1/tN/`. The lead may instead re-point the N3 slots once N3 ticket 15 no longer needs them.

### 2.2 Rules for every ticket
N3 2.2 applies (uv-managed Pythons and never bare `python` on Windows; files written with the Write/Edit tools or a Python script, never a Bash heredoc or redirect; WSL commands as script files; the reviewer gets ticket text, diff and logs; "not run" said explicitly; every run under a timeout, a run past 3x its normal time is hung; never two full suites at once; implementers do not edit `HANDOFF.md` and do not commit). Changed for C1:
- **Run lock:** three slots; every JVM run takes one; C-full takes all three (`PYJVM_LOCK_EXCLUSIVE=1`). CPython-only measurements need no lock.
- **Every fix has a test that fails before it:** a conformance case under `tests/conformance/` (compared with the lane's own CPython on 3.13, 3.14 and 3.15) or a pytest. The implementer shows the failing output at the base commit in the report. A line whose CPython output differs between lanes stays in the case (the runner compares each lane with its own interpreter); it is never masked.
- **K-min (Linux, WSL):** `javac --release 25` clean; `python -m pyjvm315.methodsize --runtime` reports 0 methods over 8000 bytes; the ticket's new cases on three lanes (each first alone under `timeout 300`, three times on 3.15); **the core set on 3.15**: every case whose name starts with `class_`, `metaclass_`, `exception`, `excgroup_`, `oserror_`, `generator`, `async`, `subclass_`, `slots_`, `super_`, `hash_`, `bytes_`, `bytearray_`, `builtin`, `unittest_`, `typing_`, `weakref_`, `private_`, `annotations_`, plus `callable_dunder_call`, `frame_globals_native`, `thread_exit` (one run under `timeout 3600`; ticket 0 writes `work/c1/kmin.sh`, which expands the list and calls `work/n0/conf_cases.sh`); on 3.14 and 3.13 the cases `callable_dunder_call, exception_builtin_name_shadow, frame_globals_native, class_keyword_forwarding, exception_classes, unittest_mock_basic`; N3's **L-min**; and `pytest tests/test_selfhost.py tests/test_exec_backend.py -q --timeout 600` when `compiler.py` changed (where pytest-timeout is not installed, under an overall `timeout 1800`).
- **W-min (Windows, 3.15):** N3 2.2's W-min (javac, methodsize, `tests/test_import_runtime.py`, the 14 Windows cases) plus the ticket's new cases. A portable case must **pass** on Windows; a POSIX-only case prints `nt` and stops.
- **S-min** (N3 2.2) only for tickets 2, 3, 9, 15.
- **C-full** (checkpoints C-C and C-E, and ticket 18): Linux pytest, methodsize, full conformance on three lanes and the strict lane; Windows pytest and full conformance on three lanes; compared **by case name** with `work/c1/baseline.md`. **Windows (owner, Q6):** portable fixes apply on Windows and their cases must pass there; the Windows gates compare against the new C1 baseline of ticket 0, and every Windows case whose result or output changed is explained one by one in the checkpoint or ticket 18 report (which ticket changed it and why it is now CPython's behaviour).
- The per-ticket brief is `E:\pyjvm-work\c1\brief_common.md` (ticket 0 writes it from N3's, with this section and 2.3-2.5).

### 2.3 SAFETY
N3 2.3 holds wherever a socket, a signal or a CPython test run is involved (tickets 9, 15, 18): loopback and own `AF_UNIX` paths only, no DNS in cases, port 0, timeouts of at most 10 s, every script under `timeout` in its own session, never as root, nothing printed that varies. Added for C1:
1. **Files:** every file-system test works inside one `tempfile.mkdtemp` directory and removes it in a `finally`. No test touches a path it did not create. Surrogate-named files are removed by the test itself (`os.unlink`/`os.rmdir` are what ticket 2 fixes: until it is merged, clean up with `os.rmdir(os.fsencode(...))` or `shutil.rmtree` of the parent under CPython).
2. **FIFOs:** a FIFO is opened with `O_NONBLOCK`, read end first, both ends in the same statement group, and closed in a `finally`. No blocking `open` of a FIFO anywhere.
3. **Host data:** no case prints `os.uname()`'s `nodename`, `release` or `version`, a host name, a pid, an address (`0x...` is replaced by a regular expression) or a temp path.
4. **CPython's own tests** (ticket 18) run only through a wrapper that removes the `network`, `urlfetch` and `cpu` resources before any test module is imported (`work/n3/perf/reg14.py` is the model; `tools/pyjvm_regrtest.py` still enables everything by default) with N3's deselections (`test_sethostname`; the 8 wildcard-bind names of `test_events`; `test_above_fd_setsize` alone, last).
5. Windows must never load a `Posix*` FFM class (`tests/test_import_runtime.py::test_windows_never_loads_posix_ffm`); no `Windows*` file changes in C1.
6. No placeholders; do not commit compiled classes or jars.

### 2.4 `PyRuntime.java`: how tickets avoid each other
Most tickets edit `PyRuntime.java` (4583 lines, one statement per long line). Rules:
- A ticket owns the **methods** its "Owns" line names. Two tickets of one wave never own the same method. `getattr` (4082-4387) is split into named parts: *head* 4082-4160, *PyClass branch* 4285-4354, *PyInstance branch* 4355-4380, *tail* 4381-4387; a ticket owns a part.
- **New logic goes into new helper methods or new files**, not into `getattr`, `callFunction`, `callMethod` or `callBuiltinTypeMethod` bodies: those get one call line each. `getattr` must stay under the 8000-byte method limit (methodsize is in K-min).
- A ticket that needs one line inside another owner's method names the line to the lead, who checks that no running ticket has it.
- Before review the implementer rebases onto the current `c1` and reruns the acceptance; a conflict outside the owned methods means someone left their files: stop and look.

### 2.5 Waves
Tickets in one wave own disjoint files and methods and may run at once; a wave starts when the tickets it depends on are merged.

| Wave | Slot A | Slot B | Slot C | Then |
| --- | --- | --- | --- | --- |
| A | T1 suspension in statements (opus) | T2 surrogateescape paths (sonnet) | T4 `__bytes__`, bytes concat, `__missing__` (sonnet) | merge |
| B | T5 exception MRO (opus) | T3 `os.uname`, `os.mkfifo` (sonnet), then T20 the other path functions (sonnet) | T6 code objects (sonnet) | merge |
| C | T8 inherited builtin slots, class `__dict__` (opus) | T7 `type(int)`, pickle of builtin types (sonnet) | T9 buffer protocol (opus) | merge; **checkpoint C-C** (C-full) |
| D | T10 default reduce protocol (opus) | T11 names and reprs (sonnet) | T12 descriptor subclasses, class keywords, `type.__call__` (opus) | merge |
| E | T13 `__setattr__`/`__delattr__` (opus) | T14 warnings on a native frame (sonnet) | | merge; **checkpoint C-E** (C-full) |
| F | T15 immutable type flag (sonnet) | T16 `__getattribute__` (opus) | T17 method-wrapper types (opus) | merge |
| G | T19 writable class `__name__`/`__qualname__` (opus) | | | merge |
| H | T18 CPython reruns, docs, final gates (sonnet), alone | | | |

Ticket 0 runs before wave A. All tickets run in C1 (owner, Q3); both checkpoints stay (lead, Q7).

## 3. Reference data (CPython; identical on 3.13, 3.14, 3.15 unless a lane is named)

### 3.1 `bytes()`, concatenation, `__missing__` (ticket 4)
| Expression | CPython |
| --- | --- |
| `bytes(B())`, `B.__bytes__` returns `b'ok'` | `b'ok'` |
| `__bytes__` returns `'no'` | TypeError: 3.13, 3.14 `__bytes__ returned non-bytes (type str)`; 3.15 `BS.__bytes__() must return a bytes, not str` |
| class with `__bytes__`, `__index__` and `__iter__` | the `__bytes__` result |
| `str` subclass with `__bytes__`; `bytes` subclass with `__bytes__` | the `__bytes__` result (`b'sb'`, `b'sub'`) |
| `__bytes__` raises `KeyError('boom')` | that KeyError |
| `__bytes__` set on the instance only | TypeError `cannot convert 'O' object to bytes` |
| `bytearray(B())` | TypeError `cannot convert 'B' object to bytearray` (`bytearray` never calls `__bytes__`) |
| `bytes(B(), 'utf-8')` | TypeError `encoding without a string argument` |
| `bytes.__new__(bytes, B())`; `b'%b' % B()` | `b'ok'` |
| `bytes(object())`, `bytes(1.5)`, `bytes(None)` | TypeError `cannot convert 'object' object to bytes` (`'float'`, `'NoneType'`) |
| `bytes('x')`, `bytearray('x')` | TypeError `string argument without an encoding` |
| `bytes(['a'])`; `bytes([256])`; `bytes(-1)` | TypeError `'str' object cannot be interpreted as an integer`; ValueError `bytes must be in range(0, 256)`; ValueError `negative count` |
| `b = b''; b += array('b', b'ab')`; `b'x' + array('b', b'ab')`; `len(b'x' + array('i', [1]))` | `b'ab'`; `b'xab'`; `5` |
| `bytearray(b'x') + array('b', b'ab')`; `ba += array(...)` | `bytearray(b'xab')` |
| `b'x' + memoryview(b'ab')` | `b'xab'` |
| `b'x' + [1]`, `+ 'a'`, `+ None`, `+ 1`; `bytearray(b'x') + [1]` | TypeError `can't concat list to bytes` (`str`, `NoneType`, `int`); `can't concat list to bytearray` |
| `b'x' + R()` where `R.__radd__` returns `'radd'` | `'radd'` |
| `array('b', b'ab') + b'x'` | TypeError `can only append array (not "bytes") to array` |
| `Q(dict)` with `__missing__(k)` returning `'m%d' % k`: `Q()[3]`, `Q().__getitem__(3)`, `list(map(Q().__getitem__, [1, 2]))`, `dict.__getitem__(Q(), 3)`, `Q.__getitem__(Q(), 3)`, `operator.getitem(Q(), 3)` | `'m3'`, `'m3'`, `['m1', 'm2']`, `'m3'`, `'m3'`, `'m3'` |
| `Q().get(3)`; `defaultdict(int).__getitem__(3)`; `urllib.parse.quote('a b/c\u00e9')` | `None`; `0`; `'a%20b/c%C3%A9'` |

### 3.2 POSIX: paths, `uname`, `mkfifo` (tickets 2, 3; WSL, glibc 2.39; `TMP` is the test's own temp directory)
- With `name = 'a\udce7w\udcf0.dir'`: `os.fsencode(name)` is `b'a\xe7w\xf0.dir'`; `os.mkdir(TMP/name)` works; `os.path.isdir` True; `os.listdir(TMP)` is `['a\udce7w\udcf0.dir']`; `os.listdir(os.fsencode(TMP))` is `[b'a\xe7w\xf0.dir']`; `os.scandir` entries: `name` as `listdir`, `is_dir()` True, `is_file()` False, `is_symlink()` False, `path` `'TMP/a\udce7w\udcf0.dir'` (bytes in, bytes out), `repr` `<DirEntry 'a\udce7w\udcf0.dir'>`, `stat()` a directory. `os.mkdir(TMP_bytes + b'/\xff\xfe.d')` then lists as `'\udcff\udcfe.d'`.
- Errors (class, text, `errno`, `filename`): `mkdir` again `FileExistsError [Errno 17] File exists: 'TMP/a\udce7w\udcf0.dir'`; `unlink` of a missing file `FileNotFoundError [Errno 2] No such file or directory: '<path>'`; `os.remove(directory)` `IsADirectoryError [Errno 21] Is a directory: '<path>'`; `rmdir` missing `FileNotFoundError`; `rename(missing, dst)` `FileNotFoundError [Errno 2] No such file or directory: '<src>' -> '<dst>'` with `filename` the source; `listdir`/`scandir` of a missing path `FileNotFoundError` with the path; `listdir(file)` `NotADirectoryError [Errno 20] Not a directory: '<path>'`; a lone non-escape surrogate (`'\ud800'`) in a path `UnicodeEncodeError: 'utf-8' codec can't encode character '\ud800' in position N: surrogates not allowed`; `mkdir('a\0b')` `ValueError: mkdir: embedded null character in path`; `os.mkdir()` `TypeError: mkdir() missing required argument 'path' (pos 1)`; `os.mkdir(5)` `TypeError: mkdir: path should be string, bytes or os.PathLike, not int`.
- `os.mkdir(p, 0o700)` gives mode `0o700`; `os.mkdir(path=p, mode=0o755)` works. `os.rename` and `os.replace` of a surrogate-named file work; `os.walk(TMP)` and `shutil.rmtree` handle the names.
- `os.uname()`: type `posix.uname_result` (`__name__` and `__qualname__` `uname_result`, `__module__` `posix`), length 5, attributes `sysname nodename release version machine` (all `str`), `sysname == 'Linux'`, `machine == 'x86_64'`, `n_fields`/`n_sequence_fields`/`n_unnamed_fields` 5/5/0, a `tuple` subclass equal to `tuple(u)`; `repr` `posix.uname_result(sysname=..., nodename=..., release=..., version=..., machine=...)`; `os.uname(1)` `TypeError: posix.uname() takes no arguments (1 given)`; `os.uname(x=1)` `TypeError: posix.uname() takes no keyword arguments`; `u.sysname = 'x'` `AttributeError: readonly attribute`; `type(u)(('a',))` `TypeError: posix.uname_result() takes a 5-sequence (1-sequence given)`; `u.nodename == socket.gethostname()`; `platform.system() == 'Linux'`, `platform.release() == u.release`, `platform.machine() == 'x86_64'`.
- `os.mkfifo(p)` makes a FIFO of mode `0o666 & ~umask`; `os.mkfifo(p, 0o600)`; `os.mkfifo(path=p, mode=0o644)`; a bytes path; a surrogate-named path; `dir_fd=None`; `os.mkfifo('rel', dir_fd=fd)` creates inside the directory of `fd`; `os.mkfifo in os.supports_dir_fd` True. Errors carry **no filename**: existing path `FileExistsError('[Errno 17] File exists')` (`filename is None`); missing directory `FileNotFoundError('[Errno 2] No such file or directory')`. `os.mkfifo()` `TypeError: mkfifo() missing required argument 'path' (pos 1)`; `os.mkfifo(p, 'x')` `TypeError: 'str' object cannot be interpreted as an integer`; three positional arguments `TypeError: mkfifo() takes at most 2 positional arguments (3 given)`; `os.mkfifo(p, 2**40)` `OverflowError: Python int too large to convert to C int`. Non-blocking open of both ends, `write(b'hi')`, `read` gives `b'hi'`.

### 3.3 Suspension inside statements (ticket 1)
With `async def v(x): await asyncio.sleep(0); return x`:
| Statement in a coroutine (or generator) | Result |
| --- | --- |
| `d = 1; d += await v(2)` | `3` |
| `b.x += await v(2)` (class attribute `x = 1`) | `3`, stored on the instance |
| `d['k'] += await v(2)`; `d[await v('k')] += await v(2)` | `{'k': 3}` |
| `d = [1, 2, 3]; d[0:1] += await v([9])` | `[1, 9, 2, 3]` |
| `h = {'x': 1}; h['x'] += await bump(h)` where `bump` sets `h['x'] = 100` and returns 1 | `{'x': 2}`: **the old value is read before the right side runs** |
| order with logging helpers: `tgt(box).d[key('k')] += await val(2)` | log `target, key, value` |
| `lst[key(0):key(2)] += await val([9])` on `[1, 2, 3]` | `[1, 2, 9, 3]`, log `key, key, value` |
| `n = 5; n -= await val(2); n **= await val(2)` | `9` |
| generator: `t = 0; t += yield 1; t += (yield 2) * 2; return t` driven with `next`, `send(10)`, `send(20)` | yields `1`, `2`; returns `50` |
| `t = 1; t += yield from [1, 2]` | `TypeError: unsupported operand type(s) for +=: 'int' and 'NoneType'` after yielding 1, 2 |
| async generator: `t = 1; t += await v(2); yield t` | `[3]` |
| `raise ValueError(await v('m'))`; `raise ValueError('a') from await v(KeyError('c'))` | `args == ('m',)`; `__cause__` is the KeyError |
| `assert await v(1), 'msg'`; `assert await v(0), await v('m2')` | passes; `AssertionError('m2')` |
| `del d[await v('k')]` | `{}` |
| `with contextlib.nullcontext(await v(5)) as c: return c` | `5` |
| `global G; G += await v(2)`; `nonlocal n; n += await v(2)`; inside `try`/`finally`, `while`, `async with`, `async for` | as the plain forms (`3`, `3`, `30`, `6`, `1`, `3` in the probe) |
Already matching under pyJVM (must stay): `match await v(3):`, a `match` with `await` in a case body, `x: int = await v(3)`, `a, *b = await v([1, 2, 3])`, `f(await v(4))`.

### 3.4 Exceptions with several builtin bases (ticket 5)
| Class | `__mro__` names | Other |
| --- | --- | --- |
| `Foo(ValueError, KeyError)` | Foo, ValueError, KeyError, LookupError, Exception, BaseException, object | `__bases__` (ValueError, KeyError); `issubclass(Foo, LookupError)`, `(Foo, KeyError)` True, `(Foo, OSError)` False; `str(Foo('k')) == "'k'"` |
| `Baz(KeyError, ValueError)` | Baz, KeyError, LookupError, ValueError, Exception, BaseException, object | `str(Baz('k')) == "'k'"` |
| `Bar(Foo, OSError)` | Bar, Foo, ValueError, KeyError, LookupError, OSError, Exception, BaseException, object | `isinstance(Bar(), OSError)` True |
| `E1(ValueError, OSError)` | E1, ValueError, OSError, Exception, BaseException, object | `E1(2, 'msg')`: **3.13** `str` is `"(2, 'msg')"`, `errno is None`; **3.14, 3.15** `'[Errno 2] msg'`, `errno == 2`. `str(E1('k')) == 'k'` |
| `E2(OSError, ValueError)` | E2, OSError, ValueError, Exception, BaseException, object | `'[Errno 2] msg'`, `errno == 2` on all lanes |
| `E3(KeyError, OSError)` | E3, KeyError, LookupError, OSError, Exception, BaseException, object | `str(E3(2, 'msg')) == "(2, 'msg')"`; `errno` None on 3.13, 2 on 3.14+; `str(E3('k')) == "'k'"` |
| `A1(KeyError)`, `Z1(ValueError)` (each defines `who`), `F1(ValueError, A1)`, `D(F1, Z1)` | F1: F1, ValueError, A1, KeyError, LookupError, Exception, BaseException, object. D: D, F1, Z1, ValueError, A1, KeyError, LookupError, Exception, BaseException, object | `D().who() == 'Z1'` |
| `io.UnsupportedOperation` | UnsupportedOperation, OSError, ValueError, Exception, BaseException, object | |
| `type('Bad', (Exception, ValueError), {})`; `class X(ValueError, A)` with `A(ValueError)` | `TypeError: Cannot create a consistent method resolution order (MRO) for bases Exception, ValueError` (`... for bases ValueError, A`) | |

### 3.5 Code objects (ticket 6)
`co_flags` (hex):
| Function | 3.13 | 3.14, 3.15 |
| --- | --- | --- |
| module-level `def plain()` | 0x3 | 0x3 |
| module-level `def doc()` with a docstring | 0x3 | 0x4000003 |
| generator / coroutine / async generator (module level) | 0x23 / 0x83 / 0x203 | same |
| `def f0(a, b=1, /, c=2, *args, d, e=3, **kw)` | 0xf | 0xf |
| module-level `lambda *a: 0` | 0x7 | 0x7 |
| `outer.<locals>.inner` with a docstring | 0x13 | 0x4000013 |
| `outer.<locals>.<lambda>` | 0x13 | 0x13 |
| `outer.<locals>.K.m` | 0x13 | 0x8000013 |
| `C.m`; `C.s` (staticmethod); `C.c.__func__`; `C.<lambda>`; `C.Inner.m` | 0x3 | 0x8000003 |
| `C.md` with a docstring | 0x3 | 0xc000003 |
| `C.am` (async); `C.g` (generator) | 0x83; 0x23 | 0x8000083; 0x8000023 |
So: 0x1|0x2 always; 0x4 `*args`; 0x8 `**kw`; 0x10 when the qualified name contains `<locals>`; 0x20 generator; 0x80 coroutine; 0x200 async generator; from 3.14: 0x4000000 when the function body starts with a docstring, 0x8000000 when the function is defined directly in a class body (the qualified name has a parent component that is not `<locals>`).
Other values: `f0.__code__.co_argcount, co_posonlyargcount, co_kwonlyargcount` are `3, 2, 2`; `co_varnames` of `lambda a, b=1, /, c=2, *args, d, e=3, **kw: 0` is `('a', 'b', 'c', 'd', 'e', 'args', 'kw')` (then the locals); `co_freevars` of `inner` is `('v',)`; `co_name`/`co_qualname` are the name and the qualified name (`'<lambda>'`, `'outer.<locals>.<lambda>'`, `'C.<lambda>'`); `f.__code__ is f.__code__`, `co().cr_code is co.__code__`, `gen().gi_code is gen.__code__`, `C().m.__code__ is C.m.__code__` True; `code == code` True; assigning `co_flags` `AttributeError: readonly attribute`; `inspect.iscoroutinefunction(co)`, `(C().am)`, `(functools.partial(co))` True; `isgeneratorfunction(gen)`, `isasyncgenfunction(agen)` True; `str(inspect.signature(f0))` is `(a, b=1, /, c=2, *args, d, e=3, **kw)`.

### 3.6 Types, pickling, object slots (tickets 7, 8, 10)
- `type(int).__name__`, `int.__class__.__name__`, `type(type).__name__`, `type(Exception).__name__` are `'type'`; `type(int) is type`, `type(ValueError) is type`, `isinstance(int, type)` True; `repr(type(int))` `<class 'type'>`; `type(int).__qualname__`, `__module__` `'type'`, `'builtins'`.
- `pickle.loads(pickle.dumps(T, p)) is T` for protocols 0-5 and `T` in `int`, `dict`, `ValueError`, `type`, `object`, `bytearray`, `type(None)`, and for `len`; `pickle.dumps(int, 0)` is `b'c__builtin__\nlong\np0\n.'`; `ValueError('x')` and `bytearray(b'ab')` round-trip at protocol 0; `asyncio.IncompleteReadError(b'ab', 5)` at 0-5; `copy.deepcopy([int, ValueError])` returns the same types.
- A plain instance (`class P` with `self.a = 1`): pickles at protocols 0-5 and copies with `copy.copy`/`deepcopy`; `P().__reduce_ex__(2)[0].__name__` `'__newobj__'`; `P().__reduce_ex__(0)[0].__name__` and `P().__reduce__()[0].__name__` `'_reconstructor'`; `object.__reduce_ex__(P(), 2)` as the bound call; `P().__getstate__()` `{'a': 1}`; a `__slots__ = ('a',)` class: `__getstate__()` `(None, {'a': 2})`, protocol 2 works, protocol 0 `TypeError: a class that defines __slots__ without defining __getstate__ cannot be pickled`; a class with `__getstate__` returning `{'a': 30}` loads with `a == 30`.
- Every instance and every class has `__ne__ __eq__ __lt__ __le__ __gt__ __ge__ __hash__ __repr__ __str__ __sizeof__ __reduce_ex__ __reduce__ __init_subclass__ __subclasshook__ __getattribute__ __setattr__ __delattr__ __dir__ __format__ __init__ __new__ __class__ __doc__ __getstate__`. `P().__ne__(P())`, `P().__lt__(P())`, `P().__eq__(1)`, `P.__lt__(P(), P())` are `NotImplemented`; `p.__ne__(p)` False, `p.__eq__(p)` True; with `__eq__` returning True, `PE().__ne__(1)` is False; with `__eq__` returning NotImplemented and `__slots__`, `E().__ne__(E())` is `NotImplemented`; `P.__ne__ is object.__ne__`, `P.__repr__ is object.__repr__` True; `p.__str__() == repr(p) == p.__repr__()`; `P.__init_subclass__()` None; `P().__format__('x')` `TypeError: unsupported format string passed to P.__format__`; `object().__init__(1)` `TypeError: object.__init__() takes exactly one argument (the instance to initialize)`.
- `class HE(Exception)`, `class LTL(HE)` whose `__init__` calls `HE.__init__(self, 'got ...')`: `LTL('x').args` is the one message; `HE.__init__ is Exception.__init__` True; `HE.__init__(e, 1, 2)` sets `e.args == (1, 2)`; `HE.__str__(HE('s')) == 's'`; `HE.__repr__(HE('s')) == "HE('s')"`; `HE.__init__(None)`: 3.13 `TypeError: descriptor '__init__' requires a 'Exception' object but received a 'NoneType'`, 3.14+ `... requires a 'BaseException' object ...`.
- Class `__dict__`: `'__name__' in C.__dict__` and `'__qualname__' in C.__dict__` False; `sorted(type('X', (), {'a': 1}).__dict__)` is `['__dict__', '__doc__', '__module__', '__weakref__', 'a']` (a class statement adds `__firstlineno__` and `__static_attributes__`); `type(C.__dict__).__name__` `'mappingproxy'`. `enum._test_simple_enum(checked, simple)` passes for an `IntEnum` and its `@enum._simple_enum(IntEnum)` twin.

### 3.7 PEP 688 buffers (ticket 9)
With `Buf.__buffer__(flags)` returning `memoryview(b'buf')` and `__release_buffer__` counting: `bytes(Buf())` `b'buf'` (released once afterwards); `bytearray(Buf())`; `bytes(memoryview(Buf()))`; `b'x' + Buf()` `b'xbuf'`; `b''.join([Buf()])`; `b'-'.join([Buf(), Buf()])`; `b'buffer'.startswith(Buf())` True; `bytearray.extend(Buf())`; `int.from_bytes(Buf(), 'big')` 6452582; `binascii.hexlify(Buf())` `b'627566'`; `io.BytesIO().write(Buf())` 3; `hashlib.sha256(Buf())`; `struct.unpack('3s', Buf())`; `str(Buf(), 'ascii')` `'buf'`. `__buffer__` returning `bytes`: 3.13, 3.14 `TypeError: __buffer__ returned non-memoryview object`; 3.15 `TypeError: BufBad.__buffer__() must return a memoryview, not bytes`. `__buffer__` raising `KeyError('k')` propagates. A class with both `__bytes__` and `__buffer__`: `bytes()` uses `__bytes__`. `__release_buffer__` raising: `bytes()` still returns; the error goes to `sys.unraisablehook` as "Exception ignored in __release_buffer__ of RR". `memoryview(obj)`: `__buffer__` gets flags 284; `m.release()` calls `__release_buffer__` once; `memoryview(b).obj is b` is False. `bytes(b'ab'.__buffer__(0))` `b'ab'`; `isinstance(Buf(), collections.abc.Buffer)` and `isinstance(b'', collections.abc.Buffer)` True; `int(inspect.BufferFlags.SIMPLE)` 0.

### 3.8 Names and reprs (ticket 11; `0xN` is `re.sub` of the address, which equals `hex(id(obj))`)
`<function f0 at 0xN>`; `<function <lambda>.<locals>.<lambda> at 0xN>`; `<function outer.<locals>.inner at 0xN>`; `<function C.m at 0xN>`; `<bound method C.m of <__main__.C object at 0xN>>`; `<generator object gen at 0xN>`; `<coroutine object co at 0xN>`; `<async_generator object agen at 0xN>`; `<staticmethod(<function f0 at 0xN>)>`; `<classmethod(<function f0 at 0xN>)>`; `functools.partialmethod(<function f0 at 0xN>)`; `<built-in function len>`; `<method 'upper' of 'str' objects>`; `<built-in method append of list object at 0xN>`; `<object object at 0xN>`; `<__main__.C object at 0xN>`; `str(f) == repr(f)`; `P().__format__('')` is that repr.
`co().__name__`, `__qualname__` `'co'`, `'co'`; for `C().am()` `'am'`, `'C.am'`; generators and async generators the same way; `g.__name__ = 'renamed'; g.__qualname__ = 'q.renamed'` then `repr(g)` starts `<generator object q.renamed`; `g.__name__ = 5` `TypeError: __name__ must be set to a string object`; `co().cr_code.co_name` `'co'`.

### 3.9 Descriptor subclasses, class keywords, `type.__call__` (ticket 12)
`Plain(base)` with no methods, `Init(base)` with `__init__(self, fn, tag=None)` calling `super().__init__(fn)`, `New(base)` with `__new__(cls, fn, tag=None)`:
| Call | `staticmethod` / `classmethod` | `property` |
| --- | --- | --- |
| `Plain(len)` | an instance of `Plain` | instance |
| `Plain()` | TypeError `staticmethod expected 1 argument, got 0` | instance |
| `Plain(len, 1)` | TypeError `staticmethod expected 1 argument, got 2` | instance |
| `Plain(fn=len)`, `Plain(fget=len)` | TypeError `staticmethod() takes no keyword arguments` | `property() got an unexpected keyword argument 'fn'`; instance |
| `Init(len, 't').tag`, `Init(len, tag='t').tag` | **3.13, 3.14** `'t'`; **3.15** TypeError `staticmethod expected 1 argument, got 2` / `staticmethod() takes no keyword arguments` | `'t'` |
| `Init(len).tag` | None | None |
| `New(len, 't')` | TypeError `staticmethod expected 1 argument, got 2` (all lanes) | instance |
| `base.__new__(base)` | **3.13, 3.14** an instance; **3.15** TypeError `staticmethod expected 1 argument, got 0` | instance |
| `base.__new__(Plain, len)`; `base(len).__init__(len)` | instance; None | same |
| `'__new__' in base.__dict__`; `p.x = 1` | True; allowed | same |
| `callable(Plain(len))` | True / False | False |
| `repr(Plain(len))` | `<staticmethod(<built-in function len>)>` | `<__main__.Plain object at 0xN>` |
(`classmethod` texts say `classmethod`.) `S(len)('abc') == 3`; in a class, `Host.s('ab')`, `Host().s('abc')` work and `type(Host.__dict__['s']).__name__ == 'S'`; `S(len).__func__ is len`, `S(len).__wrapped__ is len`; `isinstance(S(len), staticmethod)` True; `staticmethod()` `TypeError: staticmethod expected 1 argument, got 0`.
Class keywords: `MetaA('X', (), {}, kw=1)`, `type('X', (), {}, kw=1)`, `class X(kw=1)`, `class X(metaclass=MetaA, kw=1)` (MetaA has no methods), `class X(int, kw=1)`, `class X(Exception, kw=1)`, `types.new_class('X', (), {'kw': 1})`, and `class X(WithIS, flag=3, other=1)` where `WithIS.__init_subclass__(cls, flag=None, **kw)` calls `super().__init_subclass__(**kw)`: all `TypeError: X.__init_subclass__() takes no keyword arguments`. `object.__init_subclass__(a=1)`: `TypeError: object.__init_subclass__() takes no keyword arguments`. `class X(metaclass=MetaK, kw=1)` where `MetaK.__new__` and `__init__` take `**kw` and do not pass it on: works. `class X(WithIS, flag=3)`: `X.flag == 3`.
`type.__call__`: a metaclass `__call__` doing `type.__call__(cls, *a, **kw)` or `super().__call__(*a, **kw)` creates the instance with keywords; `MetaA(5)`, `MetaA()`, `MetaA('X', (), {}, 1)`: `TypeError: type.__new__() takes exactly 3 arguments (1 given)` (`0 given`, `4 given`); `MetaA(1, 2, 3)`: `TypeError: type.__new__() argument 1 must be str, not int`; `type(1, 2)`: `TypeError: type() takes 1 or 3 arguments`; `type.__call__(int, '5') == 5`; `type.__call__(dict, a=1) == {'a': 1}`.

### 3.10 Attribute hooks, immutable types, warnings, method-wrappers (tickets 13-17)
- A class `D` with `__delattr__`, `__setattr__` (both print) and `__getattribute__` (returns 42 for `'magic'`, else `object.__getattribute__`): `delattr(D(), 'foo')`, `del d.foo`, `D().__delattr__('x')`, `delattr(subclass_instance, 'bar')` call the hook and return None; `setattr(D(), 'foo', 1)` and `d.foo = 1` call the hook and store nothing (`'foo' in d.__dict__` False); `D().magic == 42`; `object.__delattr__(D(), 'foo')` `AttributeError: 'D' object has no attribute 'foo'`; a metaclass with `__setattr__`/`__delattr__`: `setattr(WithMeta, 'zz', 2)` and `delattr(WithMeta, 'zz')` call the hooks; a `__slots__` class with `__delattr__`: the hook runs. `m = Mock(); m.__repr__ = Mock(return_value='<R>'); repr(m) == '<R>'`.
- `int.foo = 1`, `type.__setattr__(int, 'foo', 1)`: `TypeError: cannot set 'foo' attribute of immutable type 'int'`; `del int.real`: `TypeError: cannot set 'real' attribute of immutable type 'int'`; a subclass of an immutable type accepts attributes. For `_socket.socket` the text names `'_socket.socket'`.
- `warnings.warn('x', UserWarning, stacklevel=n)` from a lambda run by `contextvars.Context().run`, for n in 1, 2, 3, 50: one `UserWarning('x')` each time; through `map` and `sorted(key=...)` with `stacklevel=2`: no error.
- `type(g.__next__).__name__` `'method-wrapper'`; `type(type(g).__next__).__name__` `'wrapper_descriptor'`; `type(g).__next__(g)` advances; `type(type(g).send).__name__` `'method_descriptor'`; `type(g.send).__name__` `'builtin_function_or_method'`; `g.__next__.__self__ is g`; `len.__call__`, `f.__call__`, `C.__call__`, `C().m.__call__`: type `method-wrapper`, `__self__` the object; `[].__len__`, `(1).__add__`, `''.__str__`: `method-wrapper`; `repr(g.__next__)` `<method-wrapper '__next__' of generator object at 0xN>`.

## 4. Review checklist that applies to every ticket (Opus)
1. **Ownership.** The diff contains only the files and `PyRuntime` methods the ticket owns (2.4); no `Windows*` file; `HANDOFF.md` untouched.
2. **A failing test first.** The report shows the new case or pytest failing at the base commit and passing after, on 3.13, 3.14 and 3.15; the case's CPython output equals section 3 (or the ticket's own recorded measurement where it says "measure first").
3. **Hot paths gain no allocation.** `getattr`, `setattr`, `callFunction`, `callMethod`, `instantiate`/`instantiateDefault`, `add`, exception matching: read every line the diff adds on the path taken when the feature is *not* used (an ordinary attribute hit, an ordinary call, an ordinary instantiation). No `new`, no boxing, no `Set.of(...)`/`List.of(...)` built per call, no lambda capture, no MRO walk that was not there. A cached flag or field read is fine. Say in the review which lines were read.
4. **Method size.** `methodsize --runtime` reports 0; `getattr`, `callFunction`, `callBuiltinTypeMethod` did not grow by more than their call lines.
5. **Lanes.** Every lane-dependent text or value is one of section 3's and is selected with `LangVersion.atLeast`; nothing is special-cased by test name.
6. **Windows.** A portable fix behaves the same on Windows (its case passes there); a POSIX-only fix is unreachable on Windows; `test_windows_never_loads_posix_ffm` lists every new `Posix*` class and passes.
7. **No masking.** No `except Exception: pass`, no broadened `catch (PyException)`, no fallback that returns a made-up value where CPython raises. A feature that is still missing raises or is absent.
8. **Existing behaviour.** K-min and W-min logs exist and the counts in the report match them; a case that newly differs is explained, not waved through.
9. **Self-hosting.** When `compiler.py` changed: `tests/test_selfhost.py` passes and the new code uses no construct the file did not already use.
10. **SAFETY** (2.3): read every path, FIFO, host-dependent value and timeout in the diff's tests.

## 5. Tickets

### Ticket 0. Branch, slots, brief, probes, baseline (no runtime change)
Implementer tier: **sonnet**. Scripted setup with a baseline that must be right. Depends on: N3 ticket 12 merged (`e68acc4`). Owns: `work/c1/**`, `E:\pyjvm-work\c1\brief_common.md`.
Do:
1. Create `c1` from `n3`; create the three slots of 2.1 and check that `conf_cases.sh` and `run_cases_n0.ps1` run `os_platform` from a slot tree.
2. Copy the planner's probe folder `E:\pyjvm-work\c1\probe\` to `work/c1/probes/` (SPDX headers as `tests/test_licenses.py` requires); rerun the CPython probes on three lanes (Windows via `uv run --no-project --python 3.1x`, `posix_probe.py` in WSL) and diff against section 3. A difference is reported to the planner before any ticket starts.
3. `work/c1/kmin.sh` (2.2) and a Windows twin `work/c1/wmin.ps1`; run both once at the base and record the pass lists.
4. `brief_common.md`: N3's brief with 2.2-2.5 of this plan, the owner's answers to section 8, and the line "Hot paths (getattr, call dispatch, instantiation) must not gain allocations".
5. `work/c1/baseline.md`: N3 ticket 15's full gates if they ran on a tree whose `runtime/`, `pyjvm315/` and `tests/` equal `c1`'s; otherwise run C-full once (exclusive lock) and record totals and the failing and skipped cases **by name** per lane and OS.
6. `work/c1/regrtest_guard.py`: the resource guard of 2.3 item 4 (from `work/n3/perf/reg14.py`), with a self-check that `requires('network')` is denied under CPython.
Acceptance: branch and slots exist; probes reproduce section 3; `baseline.md` by case name; the guard's self-check passes.
Review checklist: nothing under `runtime/`, `pyjvm315/` or `tests/` changed; the baseline names its tree; the guard cannot be started with `network` enabled.

### Ticket 1. Compiler: suspension inside AugAssign, Raise, Assert, Delete and `with` context expressions (defect 3)
Implementer tier: **opus**. Generator state machine: values must survive a resume, and the evaluation order is observable. Wave A. Depends on: T0. Owns: `pyjvm315/compiler.py` (`_compile_generator_resume` 1423-2028 only), new `tests/conformance/generator_suspend_statements.py`.
Design (all inside `gen_stmt`, before the final check at 2021; JVM locals and the operand stack do not survive a suspension, so anything live across `gen_value(...)` is stored with `persist_gen_value` and reloaded with `_gen_env_load`):
1. **AugAssign** (taken when `self._contains_yield(stmt)`), in CPython's order (3.3): target object, key, **load the old value**, right side, in-place operation, store.
   - `Name`: `self._load_name(name)`, persist as `old`; `gen_value(stmt.value)`, `astore v`; load `old`, `aload v`, `self._binary_runtime(op, b, inplace=True)`, `self._store_name(name)`.
   - `Attribute`: `gen_value(target.value)`, persist `obj`; load `obj`, `ldc self._class_attr_name(attr)`, `getattr`, persist `old`; `gen_value(value)`, `astore v`; load `old`, `aload v`, in-place op, `astore r`; load `obj`, `ldc` attr, `aload r`, `setattr`.
   - `Subscript`: `obj` as above; key: for an `ast.Slice`, `gen_value` and persist each of `lower`/`upper`/`step` that exists, then compile a copied `ast.Slice` whose parts are `ast.Name` loads of the persisted names with `self._expr`, and persist the result; otherwise `gen_value(key)` and persist; then `getitem`, persist `old`; right side; in-place op; `setitem` with the persisted `obj` and `key`.
   - Only `v` and `r` (used after the last suspension) are JVM locals.
2. **Raise** with an expression: `gen_value(exc)`, persist; `gen_value(cause)` and persist when present; then a rewritten `ast.Raise` on `ast.Name` loads through `self._stmt(rewritten, b, scope, in_function=True)` (the pattern of the Assign rewrite at 1792-1794).
3. **Assert**: when the compiler would emit nothing for an assert (optimised mode), emit nothing. Otherwise `gen_truth(stmt.test)`, `ifne end`; `gen_value(msg)` and persist when there is a message; then a rewritten `ast.Assert(test=ast.Constant(False), msg=<Name or None>)` through `self._stmt`; `end`.
4. **Delete**: targets in order; a target with a suspension goes through `hoist_apply` (Attribute and Subscript are in `hoist_operands`) and then a one-target `ast.Delete` through `self._stmt`; other targets through `self._stmt` unchanged.
5. **`with`**: line 1887 becomes `gen_value(item.context_expr)`.
6. The `CompileError` at 2022 stays for kinds that still have no branch; its text is unchanged.
Reference: 3.3, identical on the three lanes.
Acceptance: the new case (every row of 3.3 as source text compiled in the file itself, not through `exec`; the logging rows; `lst += await ...` keeps the same list object; `self.__x += await ...` inside a class (name mangling); all 13 augmented operators once; a `throw()` into the suspended right side leaves the target unchanged) on three lanes and Windows 3.15; K-min with `tests/test_selfhost.py`, `tests/test_exec_backend.py`, `tests/test_stackmap.py`; W-min. `test_asyncio.test_sock_lowlevel` importing is checked in ticket 18.
Review checklist: the old value is read **before** the right side on all three target kinds (the `bump` row); each operand is evaluated once (the log rows); nothing read after a suspension comes from a JVM local written before it (read the emitted sequence for each branch; `-Xverify:all` passing does not prove it); slices with one, two and three parts; the in-place protocol is kept (`__iadd__` is called, identity preserved); `global`/`nonlocal`/class-private names; `-O`/`__debug__` handling of the Assert branch equals `_stmt`'s; the rewritten nodes have locations (`ast.copy_location`, `fix_missing_locations`) so tracebacks keep the line; checklist 9.

### Ticket 2. POSIX paths with surrogateescape (defect 4)
Implementer tier: **sonnet**. Five libc calls and one directory read with measured rules; the care is descriptor lifetime and Windows class loading. Wave A. Depends on: T0. Owns: new `runtime/pyjvm315/runtime/PosixOsPaths.java`, `PosixFiles.java`, `PosixModule.java` (`pathString` only), `tests/test_import_runtime.py` (class list), new `tests/conformance/os_surrogate_paths.py`, new `tests/test_posix_paths.py`.
Design:
1. `PosixModule.pathString`: when `!ImportSupport.WINDOWS`, a `bytes` path is decoded with `Codecs.decode(b.data, "utf-8", "surrogateescape")`. Windows keeps the current line.
2. `PosixOsPaths` (POSIX only, FFM, N0 1.3 conventions: handles through `PosixNative.fn`, errno from the captured state after a failing return only). `PosixFiles.install` ends with `if (IoFd.KERNEL) { PosixOsFds.install(m); PosixOsPaths.install(m); }`; the class is referenced nowhere else except from `PosixFiles`' DirEntry methods behind `if (IoFd.KERNEL)`.
3. It replaces, on kernel descriptors only, `mkdir(path, mode=0o777, *, dir_fd=None)`, `rmdir`, `unlink`, `remove`, `rename`, `replace` with libc `mkdir(const char*, mode_t)`, `rmdir`, `unlink`, `rename` (`rename` and `replace` are the same call on POSIX). Paths go through `PosixFds.pathBytes` (emulated working directory, surrogateescape, the NUL check; a lone non-escape surrogate raises CPython's `UnicodeEncodeError` from the codec). Errors: `PosixNative.osError(errno, path)`; `rename` adds `filename2` (as `PosixModule.osError(IOException, path, path2)` does). `dir_fd` other than None raises `NotImplementedError` as `os.open` does. Argument parsing stays `PosixModule.pathString`'s (so the texts for a wrong path type are the existing ones; the case does not print them). Each call keeps the `IoUtil.syncAll()` its Java predecessor had.
4. `listdir(path=None)` and `scandir(path=None)`: `open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC)` (a raw descriptor: never adopted, never visible to Python, closed in a `finally`), then `syscall(SYS_getdents64 = 217, fd, buf, 32768)` until it returns 0. Records (`struct linux_dirent64`): `d_ino` u64 at 0, `d_off` at 8, `d_reclen` u16 at 16, `d_type` u8 at 18, name at 19 (NUL-terminated). Skip `.` and `..`. A record with `d_reclen < 20` or past the returned length raises `OSError(EIO)`. Names are returned as `bytes` for a `bytes` argument, else decoded with surrogateescape. Order is the kernel's. The buffer is a confined `Arena` per call; names are copied before it closes. **First step:** measure the record layout with a C program in WSL and add it to `work/c1/measure/` (U7).
5. DirEntry on kernel descriptors: the instance state is a `PosixOsPaths.Entry { String name, full; boolean bytes; int dtype; long ino; }`; each `de*` method in `PosixFiles` starts with `if (IoFd.KERNEL) return PosixOsPaths.<method>(...)`. `is_dir(follow_symlinks=True)`: `d_type` when it is known and not `DT_LNK`, else `PosixFds.statPath`; a `FileNotFoundError` is False. `is_file` likewise; `is_symlink`: `d_type == DT_LNK`, or `lstat` for `DT_UNKNOWN`. `stat()` is `PosixFds.statPath`; `inode()` is `d_ino`; `name`, `path`, `__fspath__` encode with surrogateescape for bytes entries; `repr` is `<DirEntry ` + `pyRepr(name)` + `>`. No stat caching (CPython caches; documented).
6. `PosixFiles.fromName` and the non-kernel `listdir` are not changed (Windows and the fallback keep today's output).
7. Not changed in this ticket: `chmod`, `access`, `link`, `symlink`, `readlink`, `utime` (ticket 20 moves them, owner Q5); `chdir` and `getcwdb` stay as they are (the working directory is emulated).
Reference: 3.2.
Acceptance: the case (the path rows of 3.2 except the two wrong-type argument texts; drafted under CPython first, 5 stable runs per lane; prints `nt` on Windows) on three lanes; the pytest (Linux): descriptor count unchanged after 2000 `mkdir`/`listdir`/`scandir`/`rmdir` rounds and after 200 failing `listdir` calls (missing path, a file); a directory of 5000 entries lists completely; 255-byte names; after `os.chdir(tmp)`, relative `mkdir`, `listdir()`, `listdir('.')`, `rename` and `scandir()` act in `tmp` and `scandir()` paths start `./`; 8 threads x 200 `listdir`; `shutil.rmtree`, `os.walk`, `tempfile.TemporaryDirectory` on a tree with surrogate names. K-min, S-min, every `os_*` and `io_*` case on three lanes; W-min with `os_pipe, os_platform, io_files` unchanged.
Review checklist: the listing descriptor is closed on every path and never adopted; bounds checks on `d_reclen`; names copied before the Arena closes; bytes in, bytes out; every error has the right subclass and `filename` (`filename2` for `rename`); both `rename` paths honour the emulated cwd; no `java.nio` call remains in the six functions on the kernel path; `PosixOsPaths` is in `POSIX_FFM_CLASSES` and unreachable on Windows; `pathString` is byte-for-byte the old line on Windows; 2.3 items 1 and 3.

### Ticket 3. `os.uname` and `os.mkfifo` (defects 5, 6)
Implementer tier: **sonnet**. Two libc calls with measured rules. Wave B. Depends on: T2 (shares `PosixOsPaths.java` and the class list). Owns: `PosixOsPaths.java`, new `runtime/pyjvm315/runtime/PosixOsSys.java`, `PosixFiles.java` (the install lines and `_have_functions`), `tests/test_import_runtime.py`, new `tests/conformance/os_uname_mkfifo.py`, `tests/test_posix_paths.py`.
Design:
1. `PosixOsSys.uname`: libc `int uname(struct utsname*)` into a 390-byte native buffer (six fields of 65 bytes; **measure `sizeof(struct utsname)` and the offsets with a C program first**, U7); the first five fields, each up to its NUL, decoded with surrogateescape; result `posix.uname_result` built with `PosixStructSeq.define("posix", "uname_result", ...)` (cached). Any positional argument: `TypeError("posix.uname() takes no arguments (N given)")`; any keyword: `TypeError("posix.uname() takes no keyword arguments")`. A failing call raises `OSError(errno)`. Installed with `if (IoFd.KERNEL)`.
2. `PosixOsPaths.mkfifo(path, mode=0o666, *, dir_fd=None)`: libc `mkfifoat(int, const char*, mode_t)`; `dir_fd` None uses `AT_FDCWD` and `PosixFds.pathBytes` (emulated cwd); an integer `dir_fd` is passed through and the path is **not** joined to the emulated cwd; `mode` is a C int (`PosixFds.cfd(PosixFiles.fd(mode))` gives the measured TypeError and OverflowError); `EINTR` is retried after `SignalModule.dispatchPending()`; errors are `PosixNative.osError(errno, null)` (**no filename**, measured). At most two positional arguments and the missing-path text as 3.2. `_have_functions` gains `"HAVE_MKFIFOAT"` (and nothing else) so that `os.mkfifo in os.supports_dir_fd`.
3. `os.mknod` stays absent (section 7).
Reference: 3.2.
Acceptance: the case (the `uname` and `mkfifo` rows of 3.2; `nt` on Windows; it prints no `nodename`, `release` or `version`) on three lanes; `socket_posix_names` now differs from CPython only on the `gai idna` line; pytest additions: a FIFO round trip per 2.3 item 2, 8 threads x 200 `os.uname()`, `platform.uname()` equals `os.uname()` field by field. K-min (L-min contains `os_platform`: it must still pass), S-min, W-min.
Review checklist: the `utsname` size and offsets are the measured ones; nothing host-specific is printed; `PosixStructSeq`'s text for assigning a field differs from CPython's `AttributeError: readonly attribute` (known, not printed, listed in the report); `mkfifo` errors have no filename; `_have_functions` gained exactly one name; `PosixOsSys` is in `POSIX_FFM_CLASSES`; stdlib code that now takes its real path (`platform`, `sysconfig.get_platform()` becomes `linux-x86_64` as CPython's, `test.support`'s WSL check) is named in the report.

### Ticket 4. `bytes(obj)` and `__bytes__`, bytes concatenation with buffers, bound `dict.__getitem__` and `__missing__` (defects 1, 10, 11)
Implementer tier: **sonnet**. Three small, separate fixes with complete reference tables. Wave A. Depends on: T0. Owns: `PyRuntime.java` methods `byteValue`, `bytesFromIterable`, `bytesFromObject`, `bytes1`, `bytearray1` (2047-2087) and `add` (894-921); `NativeSubclassMethods.java` (`instanceAttribute`); new `tests/conformance/bytes_dunder_bytes.py`, `bytes_concat_buffer.py`, `dict_missing_bound_getitem.py`.
Design:
1. `bytes1(value)` first asks a new helper `bytesDunder(value)`: for a `PyInstance`, look up `__bytes__` **on the class** (`lookupMethod`, then `lookupAttr`); when found, call it; a `bytes` result (or an instance of a `bytes` subclass: its payload) is the answer; anything else raises the lane's TypeError of 3.1. It runs before the payload unwrap at 2065 (a `str` or `bytes` subclass with `__bytes__` uses it). `bytearray1` does not call it.
2. `bytesFromObject` takes the target name (`"bytes"` or `"bytearray"`): a `str` raises `string argument without an encoding`; a value that is not bytes-like, not int-like and has neither `__iter__` nor `__getitem__` raises `cannot convert 'X' object to bytes` (`... to bytearray`); `byteValue` raises `'str' object cannot be interpreted as an integer` for a non-integer item.
3. `add`: after the existing branch at 900 (unchanged, so `bytes + bytes` costs what it does today) a new branch for a `PyBytes`/`PyByteArray` left operand calls a helper `concatBuffer(a, b)`: `ArrayModule.asArray(b)` gives the bytes to append; otherwise `TypeError("can't concat " + typeName(b) + " to bytes")` (`to bytearray`). The `binarySpecial` call at 895 stays first, so a right operand's `__radd__` still wins. `bytes += x` reaches this through `iadd` 872.
4. `NativeSubclassMethods.instanceAttribute`: for a `dict` kind and the name `__getitem__`, return a bound callable that calls `NativeSubclass.dictGet(inst, key)` (which runs `__missing__`), with CPython's one-argument check. Other names are unchanged.
Reference: 3.1.
Acceptance: the three cases (every row of 3.1) on three lanes and Windows 3.15; K-min (it contains all `bytes_*` and `bytearray_*` cases); W-min. CPython tests in ticket 18: `test_streams` 7, `test_sock_lowlevel` `test_huge_content*` 6, `test_httplib` `test_send`, `test_httpservers` 6 `test_list_dir_*`.
Review checklist: `__bytes__` is looked up on the type, never on the instance; `bytearray()` never calls it; `bytes(5)`, `bytes([1, 2])`, `bytes('x', 'utf-8')`, `bytes(memoryview)`, a `bytes` subclass without `__bytes__` are unchanged (in the case); the lane text is chosen with `LangVersion`; in `add`, no line was added before the `str + str`, tuple and existing bytes branches (checklist 3); `collections.defaultdict` and `collections.Counter` (which defines `__missing__`) still pass their cases.

### Ticket 5. Exception classes with several builtin bases: a real C3 order (defect 7)
Implementer tier: **opus**. MRO and exception matching: a wrong order changes which method runs and which `except` catches. Wave B. Depends on: T0. Owns: `PyClass.java`; `PyRuntime.java` methods `classExcIs` (2670), `classAddBase` (3139-3176), the exception line 3655 of `instantiateDefault` (ticket 12, a later wave, owns the rest of that method), `explicitBasesTuple` (3219), `typeMro` (3503-3516), the `__bases__`/`__mro__` lines of `getattr`'s PyClass branch (4300-4323), the exception lines of `pyStr`; new `tests/conformance/exception_multi_base_mro.py`.
Design:
1. `PyClass.declBases`: every declared base in written order (`PyClass` or `PyBuiltinType`), appended by `classAddBase` for every base it accepts.
2. `PyClass.fullMro` (a `List<Object>` of `PyClass` and `PyBuiltinType`), computed in `computeMro()` **only for a class with `exceptionBase != null`**: the C3 merge of `lin(b)` for each declared base plus the declared list, where `lin(PyClass p)` is `p.fullMro` (or `typeMro(p)` for a non-exception class) and `lin(builtin B)` is `typeMro(B)` (B, its `EXCEPTION_PARENTS` chain, `object`; `ExceptionGroup` keeps the special order `typeMro` already has).
3. For such a class `PyClass.mro` becomes the **projection of `fullMro` onto `PyClass` elements** (3.4, class `D`: a builtin base can hold a class back). For every other class `computeMro` is unchanged. `builtinCut` is still reset.
4. A merge that cannot finish raises `TypeError("Cannot create a consistent method resolution order (MRO) for bases " + the declared bases' names joined with ", ")`. The same text replaces the `IllegalArgumentException` at PyClass.java:117 for ordinary classes.
5. `typeMro(cls)`, `__mro__`, `mro()` return `fullMro` for these classes; `__bases__` returns `declBases` for them. So `issubclass`, `super()` and `__mro__` agree.
6. `exceptionBase`/`builtinBaseName` (the one "primary" builtin base that decides layout) stay the first declared builtin exception base. **OSError construction is matched per version (lead, Q8):** today `instantiateDefault` 3655 fills the OSError fields (`BuiltinsExtra.initOSErrorFields`) only when the primary base is an OSError. New rule: on **3.14 and 3.15** it runs whenever `classExcIs(cls, "OSError")` (OSError anywhere in the builtin bases); on **3.13** only when OSError is the first builtin exception in `fullMro` (as today), and a class that has OSError later still gets `errno`, `strerror`, `filename`, `filename2` as `None` (today the attributes are missing). `str()` follows the first builtin exception in `fullMro` that has its own `__str__` (KeyError, OSError; else BaseException's): `E1(2, 'msg')` is `'[Errno 2] msg'` on 3.14+, `E3(2, 'msg')` is `"(2, 'msg')"` with `errno == 2`. This is one condition in `instantiateDefault` and one in `pyStr`, so it is not costly; the open part is classes with a Python `__init__` or `__new__` between the bases: the implementer measures six such shapes on three lanes first (add to `work/c1/measure/`) and matches them; a shape that would need a second primary base is reported, not approximated. The case prints every row of 3.4 on every lane.
7. `str()` of an instance of a class with no Python `__str__`: the KeyError rule (one argument is shown with `repr`) applies when `classExcIs(cls, "KeyError")`, wherever KeyError stands in the bases.
8. `classExcIs` (used by `isinstance` and `except`) keeps its meaning; `EXTRA_EXCEPTION_PARENTS` and `registerExceptionParent` are unchanged (N3 ticket 12's rule for a user class that reuses a builtin name stays).
9. Not addressed: builtin value bases (`int`, `dict`, ...) in the C3 order (HANDOFF, N3 ticket 10 gaps a and b); a builtin exception that defines a method and stands before a class defining the same method in the MRO (`class Foo(KeyError, A)` with `A.__str__`): pyJVM still prefers the class.
Reference: 3.4 (measure and add: `E(M, KeyError)` and `E(KeyError, M)` with a plain mixin `M`; a three-level diamond; `super().__init__` call order with logging in each class).
Acceptance: the case (every row of 3.4; for each class and each builtin `B` in its MRO: `issubclass(C, B) == isinstance(C(), B) ==` "caught by `except B`"; `mro()`; `__bases__`; the two inconsistent-order errors) on three lanes and Windows 3.15; K-min (it contains `exception*`, `excgroup_*`, `oserror_*`, `hash_*`, `subclass_*`, `class_*`, `exception_builtin_name_shadow`); W-min. The report lists `[c.__name__ for c in X.__mro__]` before and after for `io.UnsupportedOperation`, `json.JSONDecodeError`, `subprocess.TimeoutExpired`, `socket.gaierror`, `asyncio.IncompleteReadError`, `multiprocessing.TimeoutError`, `enum`'s and `unittest`'s exception classes (U8).
Review checklist: `PyClass.mro` changes only where `fullMro` demands it (read the before/after list); `fullMro` is cached, not built per `issubclass` or per `except` (checklist 3: the `except` path is untouched); `ExceptionGroup` subclasses and `derive`/`split` still pass; a class named like a builtin still matches by identity; the hash cut of N3 ticket 10 is still reset; the inconsistent-order text; `__bases__` order; the OSError rule is selected with `LangVersion` and each lane's rows of 3.4 are printed unmasked; `instantiateDefault` gained no work for a non-exception class.

### Ticket 6. Code objects: `co_flags`, argument counts, `__code__` identity, lambda qualified names (defect 2)
Implementer tier: **sonnet**. A table-driven derivation with a complete measured table; one small compiler line. Wave B. Depends on: T1 merged (`compiler.py`). Owns: `PyCode.java`, `PyFunction.java` (fields only), `PyFrameSupport.java` (`codeAttr`, `generatorAttr`, `coroutineAttr`, new `codeOf`), `PyRuntime.java` (`setFunctionAttributes` 2721-2725, the `__code__` line 4109, `setattrRaw`'s `PyCode` case), `pyjvm315/compiler.py` (the lambda lines 2223-2228 only), new `tests/conformance/code_object_flags.py`.
Design:
1. `PyFunction` gets `PyCode code` (created on first `__code__` access and kept, so `f.__code__ is f.__code__`) and `boolean docAtDef` (set in `setFunctionAttributes` when the compiler passes a docstring: the flag must not follow a later `__doc__` assignment or `functools.wraps`). `PyCode` gets a nullable `PyFunction function`.
2. `PyFrameSupport.codeAttr` with a function: `co_flags` by the rule under 3.5's table (`asyncGeneratorMode` 0x200, else `asyncMode` 0x80, else `generatorLike` 0x20; `vararg` 0x4; `kwarg` 0x8; `<locals>` in the qualified name 0x10; from 3.14 `docAtDef` 0x4000000 and "the component before the last is not `<locals>`" 0x8000000); `co_argcount = posonly + poskw`, `co_posonlyargcount`, `co_kwonlyargcount`; `co_varnames` = positional names, keyword-only names, the `*args` name, the `**kw` name (CPython appends the other locals: a documented prefix); `co_nlocals = len(co_varnames)`; `co_freevars` = the sorted `freeNames`; `co_qualname` = the function's `__qualname__` at definition. Without a function (code made by `compile()`, generator expressions) the values stay as today.
3. `cr_code`, `gi_code`, `ag_code` return the function's cached `PyCode` when the object knows its function (`PyCoroutine.function`); otherwise as today (identity then not provided; documented).
4. Assigning any `co_*` attribute raises `AttributeError("readonly attribute")`.
5. Compiler: a lambda's qualified name is computed like a `def`'s (`info.qualname`), ending in `<lambda>`, and passed at 2227 instead of the literal.
Reference: 3.5 (three lanes; the 3.14/3.15 column differs).
Acceptance: the case (the whole flag table printed in hex, the other values of 3.5 except `gi_code`/`ag_code` identity, `inspect.iscoroutinefunction`/`isgeneratorfunction`/`isasyncgenfunction` on functions, methods, bound methods and `functools.partial`, `inspect.signature` of four shapes, `mock.patch.object(obj, 'am')` giving an `AsyncMock`) on three lanes and Windows 3.15; K-min with the self-host pytests; W-min.
Review checklist: the docstring flag comes from the definition, not from `__doc__` (the case wraps a function with `functools.wraps` and prints the wrapper's flags); methods registered through `classAddMethodEx` get the same flags as CPython (U6: if a shape lacks the definition-time facts, the implementer reports instead of guessing); `generatorLike` is not set for plain coroutines in a way that yields 0xA0; no `PyCode` is allocated per call (only per first `__code__` access); `types.coroutine(gen)` and `code.replace` are still unsupported and listed; checklist 9.

### Ticket 7. `type(int)` is `type`; pickling builtin types and builtin functions (defects 8, 14)
Implementer tier: **sonnet**. A two-line root fix whose effects are checked by measurement. Wave C. Depends on: T0. Owns: `PyRuntime.java` methods `typeName` (72-115) and `typeOf` (411-416), the `PyBuiltinFunction`/`NativeFunction` lines of `getattr`'s head (4149-4157); new `tests/conformance/type_of_builtin_type.py`, `pickle_builtin_types.py`.
Design:
1. `typeName`: `if (value instanceof PyBuiltinType) return "type";` next to the `PyClass` line. `typeOf` needs no change (`builtinType("type")` is interned).
2. Then rerun the pickle rows of 3.6. Expected (U4): builtin types pickle through `pickle.py`'s `save_type`. Fix what remains **only** in these places: `__module__` (`"builtins"`) for builtin functions; `__reduce__`/`__reduce_ex__` of a module-level builtin function returns its name (as CPython: `len.__reduce__() == 'len'`). Anything deeper (the default reduce of instances) belongs to ticket 10: report it.
Reference: 3.6, first two bullets.
Acceptance: both cases on three lanes and Windows 3.15 (the type rows; the pickle rows that need no instance reduce: types at protocols 0-5, `len`, `asyncio.IncompleteReadError` at 0-5, `copy.deepcopy([int, ValueError])`); K-min; W-min.
Review checklist: no code compares a type name with `"PyBuiltinType"` (the planner's search found none); error texts that used to say `'PyBuiltinType' object ...` now say `'type' object ...`; `isinstance(int, type)`, metaclass resolution for `class X(int)`, `type(int)('X', (), {})` and `enum`'s data-type search still work (K-min); nothing in the diff special-cases pickle beyond the two listed places.

### Ticket 8. Inherited builtin slots on classes and instances; class `__dict__` contents (defects 9, 12, 16)
Implementer tier: **opus**. The miss path of `getattr` for every class and instance: a wrong order hides `__getattr__` or changes which method a proxy answers. Wave C. Depends on: T5 merged (`fullMro`). Owns: `PyRuntime.java`: `getattr`'s PyClass branch from the `__dict__` lines to its end (4324-4354) and PyInstance branch (4355-4380), `builtinHasMethod` (3558-3582), `OBJECT_INSTANCE_METHODS` (3585), `objectStrSlot` (3999-4003), the `object` lines of `callBuiltinTypeMethod` (3796-3810) except the two reduce lines (ticket 10); new `tests/conformance/object_slots_inherited.py`, `exception_class_slots.py`, `class_dict_view.py`.
Design:
1. **Interned object slots:** `objectSlot(name)` returns one `BuiltinBoundMethod(object, name)` per name from a static `ConcurrentHashMap` (it replaces `objectStrSlot`); `getattr(object, name)` returns the same object. So `P.__ne__ is object.__ne__`.
2. **Class miss** (new helper `classMiss(cls, name)`, called where 4343-4352 are today, after the class's own lookups and before the metaclass fallback): walk the builtin types of `typeMro(cls)` in order; the first `B` with `builtinHasMethod(B.name, name)` answers with `getattr(B, name)` (for `object`: the interned slot). This covers `HE.__init__`, `HE.__new__`, `HE.__str__`, `HE.__repr__` (defect 9) and every `object` slot on every class; the special lines 4344, 4349-4352 go away.
3. **Instance miss** (new helper `instanceMiss(instance, name)`, called **before** the `__getattr__` hook at 4373, because CPython finds these by normal lookup): for an exception instance, the first builtin exception base with `builtinHasMethod(base, name)` answers bound to the instance; then, for a name in `OBJECT_INSTANCE_METHODS`, `new BoundCallable(objectSlot(name), instance)`. The existing lines for `__dir__` and `__format__` (4375, 4377) are subsumed; the lenient `__init__` at 4376 stays as it is.
4. `callBuiltinTypeMethod` for `object` implements what is missing: `__eq__` (identity gives True, else NotImplemented), `__ne__` (calls the type's `__eq__`; NotImplemented stays, otherwise the negation), `__lt__`/`__le__`/`__gt__`/`__ge__` (NotImplemented), `__sizeof__` (a positive int), `__format__` (empty spec: `str(self)`; else `TypeError("unsupported format string passed to P.__format__")`), `__init_subclass__` (None), `__subclasshook__` (NotImplemented), `__getattribute__`, `__setattr__`, `__delattr__` (exist). **`__reduce__`, `__reduce_ex__` and `__getstate__` are left out of both helpers in this ticket**: `hasattr` stays False for them and `pickle`/`copy` of a plain instance fail exactly as today (`PicklingError`, `copy.Error`), so nothing that catches those errors changes between waves. Ticket 10 adds the three names together with their implementation.
5. Class `__dict__` view (4324-4331): it no longer contains `__name__` or `__qualname__`; it contains `__doc__` (None when the class has none). It is still a `dict` snapshot and still lacks `__dict__`, `__weakref__`, `__firstlineno__`, `__static_attributes__` (section 7).
6. Not here: dunder attributes on builtin *values* (`(1).__ne__`, `b'x'.__add__`, `(5).__reduce_ex__`: section 7).
Reference: 3.6, bullets 3-5.
Acceptance: the three cases on three lanes and Windows 3.15 (`object_slots_inherited`: the `hasattr` table for an instance, a `__slots__` instance and a class without the three reduce names, and the value rows; `exception_class_slots`: the `HE`/`LTL` rows with the lane-dependent text, plus `http.client.LineTooLong('header line')` and an `OSError` subclass; `class_dict_view`: the key tests and `enum._test_simple_enum` for a small enum and for `http.HTTPStatus` as `test_httplib.test_simple_httpstatus` does); K-min; W-min; `unittest_mock_basic` on three lanes (mock relies on `__getattr__` for dunders).
Review checklist: on an attribute **hit** nothing changed (the helpers are called only where an `AttributeError` or the `__getattr__` hook came next: checklist 3); a class with `__getattr__` still gets it for ordinary names and no longer for `object`'s slots (CPython's rule; the case has a proxy class); `OBJECT_INSTANCE_METHODS` is a static set, not rebuilt; `getattr` shrank or grew only by call lines (checklist 4); nothing in the runtime's own Python sources or the stdlib patches reads `cls.__dict__['__name__']` (search); `dataclasses`, `enum`, `abc`, `functools.total_ordering` cases still pass (they read `C.__eq__`, `C.__hash__`, `C.__lt__`).

### Ticket 9. PEP 688: a general `__buffer__` protocol (defect 22)
Implementer tier: **opus**. One funnel behind about sixty native call sites, with release ordering and error rules that fail silently. Wave C. Depends on: T4 merged (`bytesFromObject`, `concatBuffer`). Owns: new `runtime/pyjvm315/runtime/BufferProtocol.java` (pure Java, portable), `IoUtil.java` (`bytesLike`), `PyRuntime.java` (`bytesFromObject`, `concatBuffer`, `memoryview1` 2088-2095), `PyMemoryView.java`/`PyMemoryViewMethods.java` (`release`, `__exit__`), the `__buffer__`/`__release_buffer__` entries of the bytes, bytearray, memoryview and array method tables, `PosixSocketMsg.java` (only to call the shared class), new `tests/conformance/buffer_protocol_pep688.py`.
Design:
1. **Measure first** (U9): the `flags` value `__buffer__` receives from `bytes()`, `bytearray()`, `b''.join`, `bytes + obj`, `binascii.hexlify`, `struct.unpack`, `io.BytesIO.write`, `hashlib`, `int.from_bytes`, `str(obj, enc)` on three lanes; record in `work/c1/measure/buffer_flags-31x.txt`.
2. `BufferProtocol.acquire(obj, flags)`: for a `PyInstance` whose class defines `__buffer__`, call it; the result must be a memoryview, else the lane's TypeError of 3.7; an exception propagates. `BufferProtocol.release(obj, view)`: call the class's `__release_buffer__(view)` when defined; an exception there goes to `WeakrefDelivery.unraisable("Exception ignored in __release_buffer__ of " + className, ...)`. This is `PosixSocketMsg`'s logic moved; `PosixSocketMsg` keeps its own error rules for `w*` arguments and calls the shared class.
3. Copy-out consumers acquire, copy and release in a `finally`: `IoUtil.bytesLike` (last step before its TypeError), `bytesFromObject` (after `__bytes__`, before the iterable path), `concatBuffer`, and the bytes-method argument funnel (`join`, `startswith`, ...) if it is a single helper. A consumer that is not behind one of these funnels is listed in the report, not patched one by one.
4. `memoryview(obj)`: a new memoryview over the returned view's data whose `release()` (and `__exit__`) calls `obj.__release_buffer__(inner)` once. A memoryview that is dropped without `release()` never calls it (no reference counting; documented).
5. `bytes`, `bytearray`, `memoryview` and `array.array` get `__buffer__(flags)` (returns `memoryview(self)`) and `__release_buffer__(view)`, and the names appear in the types' `__dict__`, so `collections.abc.Buffer` recognises them.
6. Not here: writable targets (`readinto`, `recv_into`, `struct.pack_into`) with a `__buffer__` object, outside `recvmsg_into`.
Reference: 3.7.
Acceptance: the case (every row of 3.7; release counts; the unraisable hook captured with `sys.unraisablehook`) on three lanes and Windows 3.15; `tests/test_posix_socket_msg.py::test_buffer_protocol_objects` and the whole S-min pytest set on three lanes; K-min; W-min.
Review checklist: on the ordinary path (`bytes`, `bytearray`, `memoryview`, `array` arguments) `bytesLike` and `bytesFromObject` execute no new call before their existing branches (checklist 3); every acquire has its release on every exit, including an exception while copying; release is called once; the 3.15 text is lane-gated; `__bytes__` beats `__buffer__`; `BufferProtocol` has no FFM import and no OS reference; `PosixSocketMsg`'s behaviour is unchanged (its pytest).

### Ticket 10. The default reduce protocol: `object.__reduce_ex__`, `__reduce__`, `__getstate__` (the rest of defect 14)
Implementer tier: **opus**. Pickling and copying of every plain instance: state layout rules for dict, slots, builtin-backed and exception instances. Wave D. Depends on: T7, T8. Owns: new `runtime/pyjvm315/runtime/ObjectReduce.java`, the two reduce lines of `callBuiltinTypeMethod` (3801-3803), new `tests/conformance/pickle_default_reduce.py`.
Design (CPython's `object.__reduce_ex__`, `Objects/typeobject.c`, and `Lib/copyreg.py`):
0. The three names join ticket 8's class and instance miss helpers (`hasattr(P(), '__reduce_ex__')` becomes True) in the same commit as their implementation.
1. `object.__reduce_ex__(self, protocol)`: when the class (through its MRO) defines its own `__reduce__`, call it; else protocol >= 2: `(copyreg.__newobj__, (cls, *args), state, listitems, dictitems)` where `args` come from `__getnewargs_ex__` (then `copyreg.__newobj_ex__` with `(cls, args, kwargs)`) or `__getnewargs__` when the class defines them, `state` is `self.__getstate__()`, `listitems` is an iterator for a `list` subclass, `dictitems` for a `dict` subclass, else None; protocol < 2: `copyreg._reduce_ex(self, protocol)` (the stdlib's Python function does the rest, including the `__slots__` error of 3.6).
2. `object.__reduce__(self)` is `copyreg._reduce_ex(self, 0)`.
3. `object.__getstate__(self)`: no instance dict and no slots: None; a dict only: the dict (None when empty and there are no slots); slots: `(dict or None, {slot: value})` for the slots that are set.
4. Builtin-backed instances (`NativeSubclass` payloads) and exception instances use their builtin's rule: an int/str/tuple/bytes/float subclass gives `__getnewargs__` semantics from the payload; `BaseException.__reduce__` is `(type, args)` or `(type, args, __dict__)`. Where a rule is not obvious the implementer measures it under CPython first and adds it to the case.
5. A sealed native type that registered `NativeTypes.noPickle` keeps its own `__reduce_ex__`.
Reference: 3.6, third bullet (measure and add: a `list`, `dict`, `int`, `str`, `tuple` subclass with an attribute; a user exception with an extra attribute; `__getnewargs__`; `__setstate__`; `copy.copy`/`deepcopy` of each).
Acceptance: the case (protocols 0-5 for each shape above, the reduce tuples' first elements, the `__getstate__` values, `copy`) on three lanes and Windows 3.15; K-min; W-min; `pickle`-using cases already in the suite.
Review checklist: a class's own `__reduce__`/`__reduce_ex__`/`__getstate__`/`__setstate__` always wins; state never aliases a mutable internal map (the dict returned by `__getstate__` is the instance dict itself in CPython: match what is measured, and say so); slots that are unset are omitted; socket and lock objects still refuse to pickle with their own texts (`tests/test_posix_socket_core.py::test_pickle_is_type_error`); no change to the pickling of builtin values (they are dispatched by `pickle.py`).

### Ticket 11. Names and default reprs (defects 15, 17)
Implementer tier: **sonnet**. Strings with a complete reference list; one extra argument from the compiler. Wave D. Depends on: T6 merged (`compiler.py`, lambda qualified names). Owns: `PyRuntime.java` (`pyStr`/`pyRepr` 569-760, `makeGenerator*` 2559-2575, the generator/coroutine lines of `getattr` 4268-4270 and of `setattrRaw`), `PyGenerator.java`, `PyCoroutine.java`, `PyAsyncGenerator.java`, `PyFrameSupport.java` (`generatorAttr`, `coroutineAttr`: with ticket 6 merged), `pyjvm315/compiler.py` (the generator creation at 1406-1409 only), new `tests/conformance/default_reprs.py`, `generator_names.py`.
Design:
1. The three generator classes each get mutable `pyName` and `pyQualname`. The compiler passes the qualified name (`info.qualname or info.name`) as a seventh argument to new entry points `makeGeneratorQ`, `makeSuspendableCoroutineQ`, `makeAsyncGeneratorQ`; the six-argument ones stay for old class files and use the name for both. `__name__` and `__qualname__` are readable and assignable; a non-string raises `TypeError("__name__ must be set to a string object")` (`__qualname__ ...`).
2. Reprs, all built in `pyRepr`/`pyStr` (the Java `toString` methods are **not** changed: they appear in logs and internal messages), with the address `"0x" + Long.toHexString(id(obj))` as line 3807 does: the list of 3.8. A function's name is its `__qualname__`. The default instance repr is `<module.QualName object at 0xN>` (no module for `builtins`), the same text `object.__repr__` gives today.
3. `BuiltinBoundMethod` reprs: bound to a type: `<method 'NAME' of 'TYPE' objects>`; bound to a value: `<built-in method NAME of TYPE object at 0xN>`; `PyBuiltinFunction`: `<built-in function NAME>`. The `method-wrapper` form belongs to ticket 17.
Reference: 3.8.
Acceptance: the two cases on three lanes and Windows 3.15 (addresses replaced by a regular expression; one line checks `hex(id(f))[2:] in repr(f)`); K-min with the self-host pytests; W-min; `traceback_*` and `unittest_*` cases unchanged.
Review checklist: `id()` is called only when a repr is produced (it allocates an identity entry: never on a hot path); no `toString()` changed; the old six-argument entry points still work; `repr` of an instance whose class defines `__repr__` or `__str__` is untouched; nothing printed contains a raw address; checklist 9.

### Ticket 12. Subclasses of `staticmethod`/`classmethod`/`property`; unconsumed class keywords; the rest of `type.__call__` (defects 19, 20, 24)
Implementer tier: **opus**. Instantiation and metaclass call paths: hot, and lane-dependent on 3.15. Wave D. Depends on: T8 merged. Owns: `PyClass.java` (two cached fields), `PyRuntime.java` methods `callable_` (417), the `BuiltinBoundMethod` keyword block and the `classmethod`/`staticmethod`/`property` block of `callFunction` (2752-2796), `descriptorInit`/`descriptorOf` (3177-3200), `classFinalizeWithKeywords` (3474-3497), `superAttribute` (3589-3607), `isMetaclass`/`metaclassInit`/`instantiateDefault` (3625-3675), `typeNew` (3716-3730), `callSlot` (4072-4081), the descriptor line of `isInstance` (4527-4531); new `tests/conformance/descriptor_subclass_init.py`, `class_keywords_rejected.py`, `type_call_keywords.py`.
Design:
1. `PyClass.descriptorKind` (`"staticmethod"`, `"classmethod"`, `"property"` or null) and `PyClass.metaKind` (boolean: derives from `type`), both set in `classFinalizeWithKeywords` from the MRO. `isMetaclass(cls)` becomes the field read; `instantiateDefault` gains no MRO walk.
2. Descriptor subclasses: in `instantiateDefault`, a class with `descriptorKind != null` and no Python `__new__`:
   - `staticmethod`/`classmethod`, **3.15**: validate as the builtin `__new__` does, before any `__init__`: keywords: `TypeError("staticmethod() takes no keyword arguments")`; not exactly one positional: `TypeError("staticmethod expected 1 argument, got N")`; then store `__func__`.
   - `staticmethod`/`classmethod`, **3.13 and 3.14**: no validation at creation; when the class has no Python `__init__`, run `descriptorInit` with the same two texts; when it has one, as today.
   - `property`, all lanes: when the class has no Python `__init__`, `descriptorInit` with up to four arguments and the keywords `fget fset fdel doc`; an unknown keyword: `TypeError("property() got an unexpected keyword argument 'fn'")`.
   - `staticmethod.__new__(cls, fn)` / `classmethod.__new__` / `property.__new__` exist as explicit calls with the lane's rule (3.9 rows `base.__new__(...)`).
   - Calling an instance of a `staticmethod` subclass calls `__func__`; `callable()` is True for it and False for the other two; `isinstance(x, staticmethod)` is true for instances of such subclasses; `__func__` and `__wrapped__` read the stored function.
   - Kept: when such an instance becomes a class attribute it is still converted to the plain builtin descriptor (`descriptorOf`), so `type(Host.__dict__['s']).__name__` is `'staticmethod'`, not `'S'` (section 7).
   - The builtin calls `staticmethod()`, `classmethod()` use the same two texts on all lanes.
3. Class keywords: `classFinalizeWithKeywords` raises `TypeError(cls.name + ".__init_subclass__() takes no keyword arguments")` whenever keywords remain and no `__init_subclass__` hook exists, **with or without a metaclass** (a metaclass that consumes keywords has a `__new__` that does not pass them to `type.__new__`, so `typeNew` never sees them). `object.__init_subclass__` reached with keywords (directly, or through `super()` in a hook) raises the same text: with the class's name when reached through `super()` in a hook, with `object` when called on `object` (3.9).
4. `type.__call__`: `BuiltinBoundMethod(type, "__call__")` called with keywords (the `super().__call__(**kw)` path) uses the same body as `callSlot("type")` (extract a static `typeCall(self, args, kwargs)`). A metaclass without a Python `__new__` called with other than three positional arguments raises `TypeError("type.__new__() takes exactly 3 arguments (N given)")` instead of creating an instance. `typeNew`'s argument texts become `type.__new__() argument 1 must be str, not int` (measure the texts for arguments 2 and 3 and match them).
Reference: 3.9 (three lanes; the 3.15 rows differ).
Acceptance: the three cases (every row of 3.9, version-dependent rows included, except the `repr` row, which needs ticket 11, and `type(Host.__dict__['s'])`, which is kept different) on three lanes and Windows 3.15; K-min (it contains `class_keyword_forwarding`, `class_new_protocol`, `class_descriptors`, `metaclass_*`, `callable_dunder_call`); W-min; `enum`, `abc`, `typing` and `dataclasses` cases (their metaclasses forward keywords).
Review checklist: an ordinary `C(...)` instantiation executes no new MRO walk and no new allocation (checklist 3: read `instantiateDefault` top to bottom); the 3.15 rule is gated with `LangVersion` and the 3.13/3.14 behaviour of `Init(len, 't')` is kept; `abc.abstractstaticmethod`/`abstractclassmethod` still work; a metaclass with only `__init__(..., **kw)` now raises as CPython does (the case shows it); `EnumType`, `ABCMeta`, `NamedTupleMeta`, `_ProtocolMeta` class creation with keywords (`boundary=`, `metaclass=`, `total=`) still passes; the texts' class names.

### Ticket 13. `__setattr__` and `__delattr__` hooks (defect 13)
Implementer tier: **opus**. Every attribute store in every program goes through this path, and stdlib code that was silently skipped starts to run. Wave E, after checkpoint C-C. Depends on: T8 (the `object.__setattr__`/`__delattr__` slots), T12 merged. Owns: `PyClass.java` (the hook cache), `PyRuntime.java` methods `classAddAttr` (3201-3211), `classAddMethod*` (3353-3381), `syncNamespaceToClass` (3301-3308), `setattr` (4396-4402), `delattr` (4467 to its end); new `tests/conformance/attr_hooks_setattr_delattr.py`.
Design:
1. **Cache.** `PyClass` gets `static volatile int HOOK_EPOCH` and one field `HookSet hooks` (an immutable object with `final int epoch; final Object set, del, getattribute;`, published as one reference). `cls.setattrHook()` is: read `hooks`; if its `epoch` equals `HOOK_EPOCH` return `hooks.set`; else rebuild (look up the three names through the MRO: `lookupMethod`, then `lookupAttr`; a stored `BuiltinBoundMethod` of `object`/`type` counts as "no hook") and return. `HOOK_EPOCH` is bumped when one of the three names is written to or deleted from **any** class (`classAddAttr`, `classAddMethod*`, `syncNamespaceToClass`, class `delattr`) and when `computeMro` runs on a class that is already finalized. Creating a class does not bump it.
2. `setattr(obj, name, value)`: for a `PyInstance`, `Object h = instance.cls.setattrHook(); if (h != null) { call h(obj, name, value); return; }`; for a `PyClass` with a metaclass, the metaclass's hook with the class as the object; then `setattrRaw`. `delattr` the same way with `delattrHook()`. The `sealed`-only blocks at 4398 and 4469 go away (the cache finds those hooks too).
3. `object.__setattr__`, `object.__delattr__`, `type.__setattr__`, `type.__delattr__` (3799-3800) stay the raw path; `super().__setattr__(...)` reaches them through `superAttribute`.
4. The hook is called for **every** store, including the stores a class's own `__init__` makes (CPython's rule). The runtime's internal initialisation that writes `instance.fields` directly stays raw.
5. `__getattribute__` is not called here (ticket 16); the cache already resolves it.
Reference: 3.10, first bullet. Measure and add before coding: a hook that stores through `self.__dict__[name] = value`, through `object.__setattr__`, through `super().__setattr__`; a hook defined on a base and overridden; a hook assigned to the class after instances exist (`C.__setattr__ = f`) and then deleted (`del C.__setattr__`); `dataclasses.dataclass(frozen=True)` (`FrozenInstanceError`); an enum member reassignment (`AttributeError: cannot reassign member 'A'`); `threading.local` subclass with `__setattr__`; a `__slots__` class; a property together with `__setattr__` (the hook wins).
Acceptance: the case (3.10's rows and the measured ones) on three lanes and Windows 3.15; `unittest_mock_basic` extended with `m.__repr__ = ...`, `del m.attr` then `AttributeError` on access, and `mock.Mock(spec=...)` (the `_mock_set_magics` path); K-min; W-min; then **checkpoint C-E** on the merged tree.
Review checklist: the store path for a class without hooks adds one field read, one volatile read and a compare, and no allocation (checklist 3; read the bytecode-level sequence, not only the source); the `HookSet` is replaced, never mutated; every place that can change one of the three names on a class bumps the epoch (search for writes to `attrs` and `methods`); a hook set or removed after instances exist takes effect at once (the case); no runtime-internal Java caller of `PyRuntime.setattr` relied on the raw store for an instance of a user class with a hook (list the callers checked); recursion: a hook that assigns through `self.x = v` recurses as in CPython (RecursionError), the runtime does not guard it; `PosixStructSeq` and the `_typing` sealed classes behave as before.

### Ticket 14. `warnings.warn` when the stack level lands on a native frame (defect 18)
Implementer tier: **sonnet**. One function and one helper. Wave E. Depends on: T0. Owns: `WarningsModule.java`, `PyFrameSupport.java` (one new package-private predicate; wave E has no other owner of this file), new `tests/conformance/warnings_native_frame.py`.
Design: CPython has no frame for native code, so the level counts Python frames only. `PyFrameSupport.nativeOwner(Object owner)` exposes the existing test (`owner instanceof Class<?> c && !hasPyGlobals(c)`); `WarningsModule.frameAt` skips frames for which it is true; the globals lookup at :81 then always has a Python owner. A level past the top of the stack keeps today's result.
Reference: 3.10, third bullet.
Acceptance: the case (levels 1-3 through `contextvars.Context().run`, `map`, `sorted(key=...)`, `functools.partial` and a `threading.Thread` target; each prints the category, the message, `os.path.basename(w.filename)` and the line number relative to a marker line) on three lanes and Windows 3.15; `frame_globals_native` unchanged; K-min; W-min.
Review checklist: the file name and line equal CPython's for each level (the case compares them); `__warningregistry__` is created in the module of the frame that was chosen; no change for stacks without native frames (existing `warnings` users in the suite).

### Ticket 15. The "immutable type" flag (defect 21)
Implementer tier: **sonnet**. One flag and two checks. Wave F. Depends on: T13 merged (same methods). Owns: `PyClass.java` (one field), `NativeTypes.java` (one setter), `PyRuntime.java` (the `PyClass` and `PyBuiltinType` lines of `setattrRaw` 4458-4465 and of `delattr`), `PosixSocketModule.java` (one call), `tests/test_posix_socket_core.py` (one test), new `tests/conformance/immutable_type_flag.py`.
Design: `PyClass.immutable`: class attributes cannot be set or deleted; the class can be subclassed; instances are unaffected; the flag is **not** inherited. `NativeTypes.immutable(cls)` sets it as the last step of building a type. `setattrRaw` and `delattr` raise `TypeError("cannot set '" + name + "' attribute of immutable type '" + module.name + "'")` for `sealed || immutable` (the delete path uses the same "cannot set" text, as measured). A `PyBuiltinType` target raises the same text with the bare type name instead of "attribute assignment on unsupported object". Applied to `_socket.socket` in `PosixSocketModule` only; other native types are listed in the report as candidates.
Reference: 3.10, second bullet.
Acceptance: the case (the `int` rows; a subclass of `int` accepts an attribute; `nt` skips the socket line) on three lanes and Windows 3.15; the pytest `test_socket_type_immutable` (`_socket.socket.foo = 1` raises with CPython's text; `socket.socket.foo = 1` works and is removed again); S-min; K-min; W-min.
Review checklist: the flag is set after the type's own methods are installed; Python subclasses stay mutable; a metaclass hook (ticket 13) still runs first; no `Windows*` file changed, so Windows' `_socket.socket` is as before.

### Ticket 16. `__getattribute__` (wider part of defect 13; owner: runs)
Implementer tier: **opus**. The read path of every attribute and every method call. Wave F. Depends on: T13. Owns: `PyRuntime.java` (`getattr`'s first line and a new `getattrRaw`, the `object.__getattribute__` line 3751, the instance fast paths of `callMethod` 3884 onward), new `tests/conformance/attr_hook_getattribute.py`.
Design: `getattr(obj, name)` becomes: for a `PyInstance`, `Object h = instance.cls.getattributeHook(); if (h != null)` call it, and on `AttributeError` fall to the class's `__getattr__` when it has one; otherwise `getattrRaw` (today's body). `object.__getattribute__(self, name)` calls `getattrRaw`. `callMethod`'s direct class lookups for `obj.m(...)` check the same cached hook first and, when one exists, go through `getattr` and call the result. Implicit special-method lookups (`len(x)`, `x + y`, `repr(x)`) do **not** consult the hook (CPython's rule).
Reference: measure first (the planner measured only `D().magic == 42`): method calls through the hook, `hasattr`, `__getattr__` after an `AttributeError` from the hook, `super().__getattribute__`, a hook on a metaclass, `len(x)` bypassing the hook.
Acceptance: the case on three lanes and Windows 3.15; K-min; W-min; the complete conformance suite on the 3.15 lane (Linux, one slot, under a timeout) before review; C-full at ticket 18.
Review checklist: an ordinary attribute read and an ordinary method call add one field read, one volatile read and a compare (checklist 3); no infinite recursion through `object.__getattribute__`; `vars()`'s existing use of `__getattribute__` (1093) still works.

### Ticket 17. Method-wrapper, wrapper-descriptor and method-descriptor types (defect 23; owner: runs)
Implementer tier: **opus**. It changes the type of objects that `inspect`, `mock`, `pydoc` and `copy` classify. Wave F. Depends on: T8, T11. Owns: `PyRuntime.java` (`typeName`'s three builtin-callable lines 96-101, the `__call__` lines 4087-4091, the iterator/generator lines 4139-4148, `builtinHasMethod`'s new generator entries), a generated table file `SlotNames.java`, `tools/gen_slot_names.py`, new `tests/conformance/method_wrapper_types.py`.
Design: a generator script asks CPython, for a fixed list of builtin types and every name in `dir(T)`, for `type(getattr(T, name)).__name__` and `type(getattr(T(), name)).__name__`, checks that the three lanes agree, and emits the set of slot-backed names. `typeName(BuiltinBoundMethod)`: bound to a type: `wrapper_descriptor` for a slot name, `method_descriptor` otherwise (`builtin_function_or_method` for `__new__` and class methods); bound to a value: `method-wrapper` for a slot name, else `builtin_function_or_method`. `x.__call__` of a function, method, builtin or class is a `BuiltinBoundMethod(x, "__call__")` (so it has `__self__` and the type above) instead of a `NativeFunction`. `__self__` is readable on a `BuiltinBoundMethod` bound to a value. `type(g).__next__`, `send`, `throw`, `close` (and the coroutine and async-generator names) exist and take the object as first argument. The repr is `<method-wrapper 'NAME' of TYPE object at 0xN>`.
Reference: 3.10, last bullet.
Acceptance: the case on three lanes and Windows 3.15; `callable_dunder_call`; `unittest_*`, `typing_*`; K-min; W-min; C-full at ticket 18.
Review checklist: the table is generated (rerun and diff); `inspect.isbuiltin`, `isroutine`, `ismethoddescriptor`, `ismethodwrapper`, `inspect.signature(obj.__init__)`, `copy.deepcopy` of a bound builtin method and `mock.create_autospec` were run before and after and every difference is explained; `typeName` gained a set lookup only for `BuiltinBoundMethod` values.

### Ticket 19. Writable class `__name__` and `__qualname__` (owner, Q4)
Implementer tier: **opus**. The class name is also the key of the exception tables: a rename must never change what an `except` catches. Wave G. Depends on: T5, T8, T11, T13, T15 merged. Owns: `PyClass.java` (`name`, new `excKey`, `toString`), `PyRuntime.java` (the `__name__`/`__qualname__` lines of `getattr`'s PyClass branch 4290-4291, the PyClass lines of `setattrRaw` and `delattr` (with ticket 15 merged), `classAddBase`'s four `target.name` uses 3146-3155), `BuiltinsExtra.java` (`exceptionMatchesValue` :516), `ExceptionGroupSupport.java` (:49, :100), new `tests/conformance/class_rename.py`.
Root cause: `PyClass.name` is `final` (PyClass.java:28); `getattr` returns it (4290) and `cls.qualname` (4291); an assignment goes through `classAddAttr` into `cls.attrs`, which nothing reads back (probe: accepted and ignored; a non-string is accepted too).
How the name is used as a key today: `registerExceptionParent(target.name, ...)` and `EXTRA_EXCEPTION_PARENTS` (3146, 3153-3155) store a user exception class under its name; a raised instance becomes `new PyException(i.cls.name, i)` (ExceptionGroupSupport :100), whose `typeName` is looked up in those tables when a handler names a builtin; N3 ticket 12's rule tests `BUILTIN_EXCEPTION_NAMES.contains(cls.name)` (BuiltinsExtra :516, 3091, 3154) so that a user class named like a builtin never rewires the builtin.
Design:
1. `PyClass.excKey`: a `final String`, the name the class was **created** with. Every use listed above switches from `name` to `excKey`. Nothing else reads `excKey`. So a rename changes no table entry, no `typeName` and no handler match: `class E(ValueError)` renamed to `'KeyError'` is still caught by `except ValueError` and not by `except KeyError`; a class created as `TimeoutError` (N3 ticket 12's case) keeps its protection after any rename; ticket 5's `fullMro` holds objects, not names, and is unaffected.
2. `PyClass.name` becomes a mutable field (plain, written only by the rename). Display uses it: `__name__`, `typeName(instance)`, error texts, `repr` of instances.
3. `setattrRaw` on a class: `__name__` and `__qualname__` assign the field after a type check: `TypeError("can only assign string to " + cls.name + ".__name__, not '" + typeName(value) + "'")` (`.__qualname__`); nothing is stored in `cls.attrs` (so the class `__dict__` gains no key). `__name__` does not change `__qualname__` and the reverse. A `sealed` or `immutable` class and a builtin type refuse with ticket 15's text (`cannot set '__name__' attribute of immutable type 'int'`).
4. `delattr` on a class for either name: 3.13, 3.14 `TypeError("cannot delete '__name__' attribute of immutable type 'M'")`; 3.15 `TypeError("cannot delete '__name__' attribute of type 'M'")` (measured; the 3.13/3.14 text says "immutable" for an ordinary class too).
5. `repr(cls)` and the default instance repr use `__module__` and **`__qualname__`**, as CPython (`PyClass.toString` uses `name` today): `<class '__main__.q.M'>`, `<__main__.q.M object at 0xN>`. Measure first, on three lanes, the repr of a nested class and of a class defined in a function, and what the traceback header of an uncaught renamed exception shows; match them.
6. The metaclass hook of ticket 13 runs first (a metaclass `__setattr__` sees the assignment).
Reference (three lanes equal except item 4): after `N.__name__ = 'M'`: `N.__name__ == 'M'`, `repr(N) == "<class '__main__.N'>"`, `N.__qualname__ == 'N'`, `'__name__' in N.__dict__` False; after `N.__qualname__ = 'q.M'`: `repr(N) == "<class '__main__.q.M'>"`, `'__qualname__' in N.__dict__` False, `repr(N())` starts `<__main__.q.M object`; `N.__name__ = 5`: `TypeError: can only assign string to M.__name__, not 'int'`; `N.__qualname__ = 5`: `... to M.__qualname__, not 'int'`; `N.__module__ = 'mm'`: `repr(N) == "<class 'mm.q.M'>"`; `int.__name__ = 'x'`: `TypeError: cannot set '__name__' attribute of immutable type 'int'`.
Acceptance: the case (the reference rows; a renamed exception class: caught by its own class object, by its original builtin base and not by the builtin whose name it took; a class created with a builtin exception's name and renamed away; `raise` and `except` across a rename made between them; `functools.wraps`/`update_wrapper` on a class; `type(e).__name__` and `str(type(e))` after the rename; pickling a renamed class by reference fails as in CPython (measure the text)) on three lanes and Windows 3.15; `exception_builtin_name_shadow`, `exception_multi_base_mro`, `class_dict_view`, `default_reprs`; K-min; W-min; the complete conformance suite on the 3.15 lane before review.
Review checklist: search every remaining read of `cls.name` (184 uses of `.name` in `PyRuntime.java` alone) and sort each into "display" or "key": no key use may read the mutable field (list the ones checked: the exception tables, `PyException.typeName`, any map keyed by class name, `ClassCache`, pickling/`copyreg` lookups, `enum` and `typing` internals implemented in Java); `excKey` is final; no hot path changed (a field that was final is now plain: reads cost the same); class reprs in existing cases that changed because of `__qualname__` are each explained; lane text of item 4.

### Ticket 20. The other POSIX path functions on libc: `chmod`, `access`, `link`, `symlink`, `readlink`, `utime` (owner, Q5)
Implementer tier: **sonnet**. Six libc calls in ticket 2's pattern; the reference is measured first. Wave B, after ticket 3 in the same slot. Depends on: T2, T3 (same file and install block). Owns: `PosixOsPaths.java`, `PosixFiles.java` (the six install lines only), `tests/conformance/os_surrogate_paths.py` (new section), `tests/test_posix_paths.py`.
Design (POSIX only, installed inside ticket 2's `if (IoFd.KERNEL)` block; the Java versions stay for Windows and are not edited):
1. **Measure first** on three lanes in WSL and record in `work/c1/measure/paths2-31x.txt`: for each function the signature it accepts today under pyJVM and under CPython (positional/keyword names, `dir_fd`, `follow_symlinks`, `target_is_directory`, `times`/`ns`), the result, and the error class, text, `errno`, `filename`/`filename2` for a missing path, an existing target, a permission failure inside the test's own directory (mode 0 file, never as root) and a surrogate-named path. The six functions below must match that record for every form the Java versions support today plus surrogate names; forms neither supports are listed, not invented.
2. Calls, all through `PosixFds.pathBytes` (emulated cwd, surrogateescape): `chmod` -> `fchmodat(AT_FDCWD, path, mode, 0)`; `access` -> `faccessat(AT_FDCWD, path, mode, 0)` returning a bool and never raising for a failing check; `link` -> `linkat(AT_FDCWD, src, AT_FDCWD, dst, 0)`; `symlink` -> `symlink(target, linkpath)` with the **target bytes passed verbatim** (not joined to the emulated cwd: a relative link target stays relative) and only the link path joined; `readlink` -> `readlink` with a buffer that starts at 1024 bytes and doubles while the result fills it, returning `str` (surrogateescape) or `bytes` by the argument's type; `utime` -> `utimensat(AT_FDCWD, path, timespec[2], 0)` with the `times`/`ns` argument rules of `PosixModule.utime` (kept as the parser) and `UTIME_NOW` for both when neither is given.
3. `dir_fd` and `follow_symlinks=False` keep today's behaviour of each function (what the Java version accepts); adding them is not part of this ticket unless the measurement shows the Java version already supports the form.
4. Errors: `PosixNative.osError(errno, path)`; `link` and `symlink` with `filename2` as CPython's record shows; `EINTR` is retried after `SignalModule.dispatchPending()` where CPython retries.
Reference: the measurement of step 1 (the planner measured none of these six).
Acceptance: the case's new section (each function on a normal and on a surrogate-named path, the error rows of step 1 that are stable) on three lanes, `nt` on Windows; pytest: descriptor count unchanged after 2000 rounds; a relative symlink target survives `os.chdir`; `readlink` of a 3000-byte target; `utime` with `ns=` keeps nanoseconds (`os.stat(...).st_mtime_ns`); `shutil.copystat`, `shutil.copytree(symlinks=True)`, `tempfile` and `pathlib` (`chmod`, `symlink_to`, `readlink`, `touch`) on a temp tree. K-min, S-min, every `os_*`, `io_*` case on three lanes; W-min with the Windows `os_*` cases unchanged.
Review checklist: the symlink target is not cwd-joined and not normalised; `access` never raises for a failing check and uses the real ids as CPython does (`faccessat` flag 0); `readlink`'s buffer loop cannot truncate; `utime` passes nanoseconds, not floats; every error has the measured subclass and filenames; no test changes the mode of anything outside its temp directory and none runs as root; the six Java methods are still what Windows uses; `PosixOsPaths` remains unreachable on Windows.

### Ticket 18. CPython test reruns, documentation, final gates
Implementer tier: **sonnet**. Scripted reruns with labels, accurate docs, then the full gates. Wave H, alone. Depends on: everything merged. Owns: `work/c1/cpython_reruns.md`, `JVM_BACKEND.md`, `HANDOFF.md`, `STDLIB_STATUS.md`, `tools/stdlib_manifest.json`, class comments.
1. **Reruns** (Linux, 3.15 lane, one slot, through `tools/run_cpython_test.py` with `work/c1/regrtest_guard.py`, each module in its own session under `timeout 1800`, CPython first, N3's deselections): `test_asyncio.test_selector_events`, `test_sock_lowlevel`, `test_streams`, `test_server`, `test_sendfile`, `test_base_events`, `test_unix_events`, `test_events`; `test_socketserver`, `test_httpservers` (the two `test_get` hang tests stay deselected on the pyJVM lane), `test_httplib`; `test_socket` classes `GeneralModuleTests`, `TestUnixDomain`, `ThreadedVSOCKSocketStreamTest`, `TestExceptions`. Report per module: counts before (the N3 reports) and after, and for every test that still differs one line with a label (N3's labels plus "C1 ticket N incomplete").
   Expected from the N3 reports (U3): AugAssign 39 (+6 with `__bytes__`), `__call__` 21 (owed by N3 ticket 12), `co_flags` 15, `delattr` 25, `__bytes__` 7, `mkfifo` 5, coroutine names 2, and one each for pickle, mock `__repr__`, `__ne__`, function repr; servers: exception `__init__` 4, `__missing__` 6 (two also need ticket 2), surrogate paths 2, `bytes += array` 1, enum 1; socket: `test_socket_type`, `testUnencodableAddr`, and `ThreadedVSOCKSocketStreamTest` skipping as under CPython. A number that falls short is reported with the tests' names, not adjusted.
2. **Docs:** `JVM_BACKEND.md`: what C1 changed (attribute hooks, default reduce, exception MRO rule and its limits, code-object attributes and their limits, buffer protocol and its limits, POSIX path encoding and the functions still on `java.nio`, `os.uname`, `os.mkfifo`); "Known gaps" gains section 7 of this plan and loses what was fixed. `HANDOFF.md`: work-log entry, the rerun table, next steps. `STDLIB_STATUS.md` and the manifest regenerated on Linux (the `os` row).
3. **C-full** (exclusive lock): compare with `work/c1/baseline.md` by case name.
Acceptance: the rerun report exists with nothing unlabelled; Linux and Windows: every case that passed at baseline passes, the failing set is the baseline's or smaller, every C1 case passes on three lanes (POSIX-only ones print `nt` on Windows); pytest and methodsize as baseline plus the new tests.
Review checklist: no doc claims what the tests do not show; the run scripts obey 2.3 (guard on, deselections, no `-u network`, no leftover process, no `hs_err`); a case that newly behaves differently because stdlib code now runs its `__setattr__`, its real pickling path or `os.uname` is explained, not waved through.

## 6. Risks
1. **The listed defects were symptoms.** User `__setattr__`/`__delattr__`/`__getattribute__` were never called, plain instances could not be pickled or copied, and default reprs were Java strings. The plan grew from 8 listed fixes to 20 tickets after ticket 0; the owner keeps them all in C1 (Q3).
2. **Silent behaviour change across the stdlib** (tickets 8, 10, 12, 13): code paths that never ran now run. Mitigation: two full-gate checkpoints, K-min's core set on every ticket, ticket 18's reruns.
3. **Hot paths:** attribute stores (13), attribute reads and calls (16), instantiation (12), `add` (4), the `getattr` miss path (8). Mitigation: cached fields and epoch checks instead of lookups; checklist 3 read line by line; `getattr`'s size under methodsize.
4. **`PyRuntime.java` contention:** 13 tickets edit one file. Mitigation: method ownership (2.4), new helpers and files instead of edits inside the big methods, rebase before review.
5. **Exception MRO (5):** `PyClass.mro` changes for classes whose builtin bases interleave; the single "primary" builtin base remains, so the per-version OSError rule is a condition on top of it and shapes with a Python constructor between the bases are measured, not derived.
6. **The compiler is self-hosted:** a construct the runtime cannot yet run breaks every `exec`. Mitigation: `tests/test_selfhost.py` in K-min for tickets 1, 6, 11.
7. **3.15-only semantics** (`staticmethod.__new__`, two TypeError texts, deleting `__name__`) and 3.14+ code flags: a lane gate in the wrong direction passes on one lane and fails on another. Mitigation: every case runs on three lanes; version-dependent rows are kept in the cases.
8. **POSIX paths (2, 20):** a raw directory descriptor per listing and a kernel record layout read through FFM; ticket 20's six functions have no measured reference yet (it measures first).
9. **Cold caches:** every runtime edit rebuilds the lane's caches (the planner's probe took about 5 minutes on Windows after a change; N3 saw 8-13 minutes in WSL).
10. **Planner coverage:** pyJVM was probed on Windows 3.15 only (U1); a Linux- or lane-specific difference will show first in a ticket's own run.

## 7. Found, not planned (owner items)
- (Planned after the owner's answer to Q4: ticket 19.) Still open after it: `__name__`/`__qualname__` assignment on functions' code objects and on builtin types' subclasses' instances is unchanged.
- A class `__dict__` is a `dict` snapshot, not a `mappingproxy`, and lacks `__dict__`, `__weakref__`, `__firstlineno__`, `__static_attributes__`; `pprint` of a nested `mappingproxy` recurses (asyncio report).
- Builtin values have no dunder attributes: `(1).__ne__`, `b'x'.__add__`, `bytearray().__iadd__`, `(5).__reduce_ex__` raise AttributeError.
- Argument-binding errors of Python functions use the Java method name and other wording (`__py_nested_4___init__() missing required positional argument: 'a'`; CPython `KW.__init__() missing 1 required positional argument: 'a'`).
- The compiler rejects a name bound by `:=` inside a lambda and read by a nested lambda ("Name 'r' referenced before assignment").
- `os.chdir` and `getcwdb` still go through `java.nio` on POSIX (lossy for non-UTF-8 names); `os.mknod` is absent; `filename` of an OSError raised for a `bytes` path is a `str`; `PosixStructSeq` raises TypeError where CPython raises `AttributeError: readonly attribute`.
- `types.coroutine(gen)` (`CO_ITERABLE_COROUTINE`), `code.replace`, `co_varnames` beyond the arguments, `gi_code`/`ag_code` identity. (Updated after T6: `code.replace(co_flags=)` and `replace()` without arguments, `types.coroutine` and `gi_code` identity are supported; every other `replace` keyword still raises NotImplementedError. `del code.co_flags` raises TypeError where CPython raises `AttributeError: readonly attribute`. `co_freevars` leaves out a free variable that only passes through to an inner function: `def a(): x=1; def b(): def c(): return x` gives `b.__code__.co_freevars == ()`, CPython `('x',)`. `isinstance(bound_method, types.MethodType)` is False.)
- An instance of a `staticmethod`/`classmethod`/`property` subclass stored in a class loses its subclass identity (`type(C.__dict__['s'])`).
- Writable `__buffer__` targets (`readinto`, `recv_into`, `struct.pack_into`); `__release_buffer__` for a memoryview that is dropped without `release()`.
- Builtin value bases in the C3 order (HANDOFF, N3 ticket 10 gaps a and b); a builtin exception's method that should precede a later class's.
- No `idna` codec (needs `unicodedata`); `gc.get_referrers`; a finished stored `__next__` re-raising `StopIteration(5)` (N3 ticket 11 note).
- Found during C1 (lead, 2026-12-01; IDs are cited by case comments that narrow output):
  - C1-F1: the runtime's assert-failure helper gives an AssertionError with no traceback entries, `args == ('',)` for a bare `assert`, and `__context__` None inside a handler (the compiler's `_stmt` Assert could pass `exception_stack[-1]`); found by T1.
  - C1-F2: `int += None` raises "numeric operand required: NoneType" instead of CPython's `unsupported operand type(s) for +=: 'int' and 'NoneType'`; found by T1.
  - C1-F3: `del d['nope']` raises `KeyError('key not found')` instead of `KeyError('nope')`; found by T1.
  - C1-F4: `del (a[await x], b)` with a tuple or list target raises CompileError; CPython accepts it; found by T1.
  - C1-F5: an unhashable dict key gives the 3.13 text on every lane; 3.14 and 3.15 say `cannot use 'list' as a dict key (unhashable type: 'list')`; found by T4.
  - C1-F6: inside a generator's except handler, a function called from the handler (even `yield f()` with no prior suspension) raises with `__context__` None instead of the handled exception; an exception sent by `throw()` into a suspended handler also gets `__context__` None. `sys.exception()` after a resume is correct. Found by T1's reviewer.
  - C1-F8: exception shapes left after T5 (measured in `work/c1/measure/t5_exc_shapes*`): on 3.13, `class S2(PO, ValueError, OSError)` (ValueError's own `__init__` hides `PO.__init__`, design item 9, a builtin before a class in the MRO defining the same method); and an explicit `E(None, None)` with OSError as a later base prints `(None, None)` where CPython prints `[Errno None] None` (needs a "parsed" flag on the instance).
  - C1-F9: found by T5's reviewer: `VO.__new__` (a class with a builtin exception base and no own `__new__`) raises AttributeError where CPython returns ValueError's `__new__`; `ValueError.__new__(KeyError)` returns an instance where CPython raises "not a subtype"; `ValueError.__init__` prints as `BuiltinBoundMethod[...]` and `'__init__' in OSError.__dict__` is False (T17 area). `copy`/`pickle` of any exception fails (T10 area).
  - C1-F10: found by T8's reviewer:
    - **Non-dunder builtin methods missing on classes.** T8's `classMiss` answers dunder names only, so `hasattr(MyEG, 'derive')` is False and so are other non-dunder builtin methods reached through a class. CPython gives True.
    - **Metaclass dunders ignored.** `repr`, `str`, `hash` and `==` on a class ignore the metaclass's `__repr__`/`__str__`/`__hash__`/`__eq__`: `repr(Color)` of an Enum is `<class '__main__.Color'>`, not `<enum 'Color'>`. This predates C1.
    - **No identity for exception dunders.** Exception dunders from the getattr head are not interned, so `ValueError.__str__ is ValueError.__str__` and `Exception.__str__ is BaseException.__str__` are False (T17 area).
    - **Other gaps:** `inspect.signature(P)` on a builtin slot raises (T17), and a `typing.NamedTuple` class body fails on 3.15 with "function has no attribute '__builtins__'".
    - **Body `__qualname__` ignored.** A `__qualname__` set in the class body is ignored (T19 area).
    - **After T8's fixes:**
      - **Name assigned after creation.** `C.__name__ = x` assigned after class creation still shows in `C.__dict__` (T19 area).
      - **Subclass `str()` falls back to args.** `str(Sub(...))` of a UnicodeError or SyntaxError subclass without its own `__str__` gives the args-tuple text (`pyStr`/`exceptionStr`).
      - **Location never parsed.** `SyntaxError('msg', ('f.py', 3, ...))` built in Python never parses its location, so its `__str__` is the args tuple.
      - **`lineno = 0` dropped.** `SyntaxInfo.describe` drops `line 0`.
      - **`os.supports_*` sets empty (found in T20's review).** `os.supports_dir_fd`, `supports_follow_symlinks`, `supports_effective_ids` and `supports_fd` are empty on POSIX. CPython lists `access`, `link` and `utime` for follow_symlinks, and `access` for effective_ids.
      - **`__divmod__` returning NotImplemented (T20 review, optional).** An int subclass whose `__divmod__` returns NotImplemented, passed as a `utime` `ns` element, raises TypeError; CPython falls back to int's divmod. `dir_fd` other than None raises NotImplementedError for `chmod`, `access`, `link`, `symlink`, `readlink` and `utime`.
      - **Wrong TypeError text for a type operand (T7).** `int + 1` raises TypeError "numeric operand required: type"; CPython says "unsupported operand type(s) for +: 'type' and 'int'" (`add`'s fallback text for non-numeric operands).
      - **`getsizeof` error text.** `sys.getsizeof` with a non-int `__sizeof__` says "'str' object cannot be interpreted as an integer", not "an integer is required".
      - **Reducing class-bound natives (T7 review; T10 or T17, whichever gives natives an owner).** `NativeFunction.__reduce__` returns the bare name, which is right only for module-level functions.
        - `int.from_bytes.__reduce__()` gives `'from_bytes'`; CPython gives `(getattr, (int, 'from_bytes'))`. `itertools.chain.from_iterable` behaves the same way.
        - So `pickle.dumps` of a class-bound native, or of a bound reduce hook such as `len.__reduce__`, raises PicklingError where CPython succeeds. It is never a broken pickle: `save_global` checks identity.
        - `NativeFunction` has no `__module__`: `math.sqrt.__module__` raises AttributeError, where CPython gives `math`. `pickle.whichmodule` falls back to scanning `sys.modules`, so the result depends on the order modules were inserted.
        - Nits:
          - `len.__reduce__.__qualname__` is `'__reduce__'`, where CPython gives `'builtin_function_or_method.__reduce__'`.
          - `len.__reduce__ == len.__reduce__` is False.
          - `dir(len)` lacks `__reduce__`, `__reduce_ex__` and `__module__`.
          - Called through `getattr(len,'__reduce_ex__')(...)`, the argument errors read `object.__reduce_ex__() ...`. CPython reads `builtin_function_or_method.__reduce_ex__() ...` for this call form, and `object.` only for the direct `len.__reduce_ex__(...)`.
      - **Wrong error texts for builtin types used as operands (T7 review).** Each row gives CPython's text, then pyJVM's.
        - `int.nope`: CPython `type object 'int' has no attribute 'nope'`; pyJVM `'type' object has no attribute 'nope'`.
        - `len(int)`: CPython `object of type 'type' has no len()`; pyJVM `object has no len(): type`.
        - `setattr(int,'x',1)`: CPython `cannot set 'x' attribute of immutable type 'int'`; pyJVM `attribute assignment on unsupported object: type`.
        - `-int`, `abs(int)`, `next(int)`, `float(int)` and `bytes(int)` also give texts that differ from CPython's.
      - **The `type` object is incomplete (T7 review; this was already so before T7).**
        - `type.__bases__` raises AttributeError, where CPython gives `(object,)`. Because of this, `functools.singledispatch` fails when dispatching on a class.
        - The unbound methods `type.mro`, `__instancecheck__`, `__subclasscheck__` and `__prepare__` are missing.
        - `vars(type(int))` returns a plain `dict`.
        - `issubclass(int, collections.abc.Hashable)` is False.
        - `typing.get_origin(type[int]) is type` is False.
        - `class D(MyInt, enum.Enum)` raises "no attribute '__reduce_ex__'" (T10).
      - **Gaps in the buffer protocol (T9 review).**
        - **`__release_buffer__` alone is never called.** In `class R(bytearray)` that defines only `__release_buffer__`, pyJVM never calls it. CPython calls it once per consumer, with a restricted memoryview.
        - **`releaseSelf` skips its source check.** `m1.__release_buffer__(memoryview(m1))` returns None in pyJVM. CPython raises `ValueError: memoryview's buffer is not this object`.
        - **`BytesIO.write` flags.** It passes flags 0; CPython passes 8.
        - **Dropped views never release.** A view dropped without `release()` never calls `__release_buffer__`. For example, `memoryview(b)[0:1].tobytes()` counts `[1, 0]` in pyJVM against CPython's `[1, 1]`. This is the GC-timing limit.
        - **`b''.join` of an array.** `b''.join([array.array('b', b'ab')])` raises TypeError in pyJVM; CPython returns `b'ab'`. This predates T9.
        - **`codecs.decode` of a buffer.** `codecs.decode(Buf(), 'ascii')` raises in pyJVM; CPython returns the decoded text.
        - **Subclassing memoryview.** `class X(memoryview)` raises "class base must be a class (got builtin type memoryview)" in pyJVM; CPython's text is "type 'memoryview' is not an acceptable base type".
        - **`getattr(memoryview instance, '__buffer__')`** is unsupported (getattr tail).
        - **Join releases item by item.** CPython's join takes every buffer before releasing any; pyJVM copies and releases one item at a time.
        - **Subclass `obj` and partition.** `memoryview(S(b'ab')).obj` is `bytes`, where CPython gives a `_buffer_wrapper`. CPython's `partition` also returns a `_buffer_wrapper`, which is a CPython quirk; no case should use that row.
        - **`bytearray +=` on its own buffer.** `bytearray += X()`, where `__buffer__` returns `memoryview(target)`, gives `bytearray(b'abab')`. CPython raises `BufferError: Existing exports...`.
        - **Concurrent release.** If `derivedFrom` races with a concurrent `release()`, the buffer can be given back twice. This needs threads.
        - **Older bytes-subclass gaps** (they predate T9):
          - `B(b'zz') in b'azzb'` with a plain bytes subclass raises TypeError.
          - An exporter inside a `startswith` tuple raises TypeError.
          - `bytes.fromhex(SB)` gives the wrong error, and `b'a'.decode(SB)` shows a Java ClassCastException text.
          - The `translate` delete argument, self-concatenation, `bytearray.decode`/`==` and `array(..., SB)` read the payload where CPython reads the buffer.
        - **Memoryview gaps (T9 round-3 review; predate T9):**
          - fetching a bound method from any memoryview fails: `m.release`, `getattr(m, 'tolist')`, and `hasattr(m, 'hex')` is False;
          - `memoryview.__doc__` is None;
          - `b'x' + memoryview(b'abcd')[::2]` returns `b'xac'`, where CPython raises "can't concat memoryview to bytes" because the view is not contiguous;
          - `bytes.hex(sep)` is unsupported;
          - a plain bytes or bytearray subclass inside an `endswith` tuple raises TypeError;
          - `bytearray().__iadd__` is missing;
          - array `find` against a bytes subclass misbehaves.
        - **Metaclass `__setattr__` is never called** when setting a class attribute (T13). Assigning `__bases__` is unsupported.
      - **A nested lambda's free variable resolves to a global (T9 review, compiler; serious).**
        - Inside `lambda o: (lambda s: (s, o))(1)`, the inner `o` resolves to a module global `o` instead of the outer lambda's parameter.
        - Called while a module-level `for o in ...` loop is running, it returns `(1, <global o>)`. CPython returns `(1, 5)`.
        - This may share a cause with the nested-genexpr entry below.
      - **A free variable in a nested genexpr is not found (T7 review, compiler).** `lambda: [n for n in names if not all(f(n, p) for p in range(6))]` raises `NameError: free variable 'n' is not defined`.
      - **Gaps found in the T12 review.** Each one also fails at base 63c622b.
        - **Property-subclass instances have no `getter`, `setter`, `deleter` or `__isabstractmethod__`.** So `@P def v ...` followed by `@v.setter` raises `'P' object has no attribute 'setter'`.
        - **A classmethod-subclass instance has no `__get__`.**
        - **A metaclass `__init__` that forwards `**kw` to `super().__init__` raises "method takes no keyword arguments".** CPython accepts it.
        - **`functools.singledispatchmethod` fails** with `'type' object has no attribute '__bases__'`. See the `type` object gaps above.
        - **Instantiating an ABC with abstract methods is not blocked.**
        - **NamedTuple and TypedDict class bodies fail on 3.14/3.15** with `function has no attribute '__builtins__'` (C1-F10).
      - **Gaps found in the T10 review.** Each one is the same at base 63c622b.
        - **Builtin values have no reduce hooks:** `ValueError(1)`, `[1]`, `object()`, generators and modules.
        - **Builtin exception instances cannot be pickled or copied.** This breaks pickling a user `ExceptionGroup` subclass.
        - **`float(b'1.5')` is unsupported.** Float and complex subclasses fail at protocol 0 on load.
        - **`vars()` exposes the internals of the pure-Python OrderedDict and defaultdict.**
        - **Deque and partial subclasses lose their `__dict__` on copy.**
        - **An exception's `vars()` shows `args`.**
        - **Pickle refusal texts differ for lambda, module and generator.** pyjvm raises `PicklingError`; CPython raises `TypeError: cannot pickle ...`.
        - **`pyRepr`/`seqRepr` have no `Py_ReprEnter` cycle guard (PyRuntime, near `seqRepr`).** Consequences:
          - Constructing an exception whose argument is a self-referencing list (`raise E(l)` with `l.append(l)`) hits RecursionError, through `PyException` → `messageOf` → `pyStr`.
          - `pickle` unpickling of a cyclic list or dict, including subclasses, fails at `load_stop` (`_Stop(value)`).
          - Check `repr(l)` itself as well.
        - **Every PyClass reports `Py_TPFLAGS_HEAPTYPE` in `__flags__`.** T10 works around this for runtime-native objects at protocol < 2.
        - **`dir(object)`, `object.__dict__` and `hasattr(int, '__getstate__')` differ from CPython**, the same way on all three lanes.
      - **Gaps found in the T11 reviews.** Each one is the same as at base, or new and smaller.
        - **Builtin methods on subclass instances name the base type and the payload's id.** `L().append` prints `of list object`; CPython prints `of L object`.
        - **A genexpr's `gi_code.co_qualname` is `<genexpr>`**, because `PyCode` has no qualname field. CPython gives `outer.<locals>.<genexpr>`.
        - **A str-subclass `__name__` on a function is dropped by `PyFrameSupport.adoptFunctionNames`**, and generators fall back to the def name.
        - **Class `__dict__` entries print as `<built-in method … of type object>`.** For example `vars(dict)['fromkeys']` and `int.__dict__['from_bytes']`, through the class-dict view. CPython prints `<method 'fromkeys' of 'dict' objects>`. `vars(str)['maketrans']` lacks the `staticmethod(...)` wrapper. At base these printed a raw Java `toString`.
        - **`bytes.maketrans` and `list.__class_getitem__` raise AttributeError.**
        - **`method-wrapper` and `slot wrapper` reprs** belong to T17.
        - **`del gen.__name__` is not implemented.** CPython raises TypeError.
        - **Async generators get a bare name for `ag_code.co_qualname`.**
        - **Other names on generators:** setting or deleting them raises `TypeError attribute assignment on unsupported object`, where CPython raises `AttributeError`.
        - **Comprehension frames (also at base):**
          - A genexpr inside a listcomp or setcomp shows two `<genexpr>` frames.
          - An async genexpr shows an extra `<asynccomp>` frame at line 1.
          - `compile()` of `(… if (yield from []))` crashes with "max() iterable argument is empty".
          - `co_lines`/`co_positions` raise NotImplementedError.
      - **Gaps found in the T13 review.** Each one is the same at base d3e8d3e.
        - **`object.__setattr__(K, 'b', 2)` is accepted when K's metaclass has a hook.** CPython raises `can't apply this __setattr__ to M object`.
        - **`__class__` assignment is unsupported** (`PyInstance.cls` is final).
        - **struct_time and stat_result accept setattr.**
        - **Texts that differ from CPython:**
          - the SimpleNamespace-subclass repr;
          - the namedtuple setattr text;
          - deleting a missing class attribute or an unset slot ("attribute not found").
        - **`isinstance` ignores `__class__`.** So `isinstance(MagicMock(spec=Thing), Thing)` is False.
      - **Gaps found in the T10 round-3 review and round 4.** Each one is outside T10's files.
        - **Hooks called on a builtin value are missing.** `(5).__reduce_ex__`, `ValueError().__reduce__` and `FileNotFoundError().__reduce__` all fail. This is the known getattr gap on the hot path.
        - **A plain property, staticmethod or classmethod has no `__reduce_ex__`** (PyManagedProperty getattr). So subclasses MP/SM/CM pickled at protocols 0 and 1 give "PicklingError: Can't pickle type object" instead of `cannot pickle 'property' object`. Protocols 2-5 match.
        - **epoll's refusal text** says `select.epoll` where CPython says `epoll` (`NativeTypes.noPickle`).
      - **Gaps found in T14 (warnings on a native frame).** The fix and its case cover 3.13 only.
        - **On 3.14 and 3.15 `warnings.warn` is the pure-Python `_py_warnings.warn`.** `warnings.py` takes `_warnings.warn` only if `from _warnings import _warnings_context` succeeds, and WarningsModule lacks `_warnings_context`.
          - The Python warn walks `sys._getframe`/`f_back`, which include `<native>` frames. So a stack level through `Context.run`, `map`, `sorted(key=)` or a thread target lands on `<native>`.
          - The real fix is either `sys._getframe`/`f_back` skipping native frames (PyFrameSupport), or a full 3.14 `_warnings` in Java.
        - **The Java warn is thinner than 3.14/3.15's.** It ignores `source` and `skip_file_prefixes`, has no `_is_internal_frame` handling, has no registry `version`/`_filters_version` invalidation, and `warn_explicit` ignores `module_globals`.
        - **`functools.partial` is a Python class**, so a stack level through it reports `functools.py`; CPython's C partial has no frame.
        - **test_warnings does not import on the 3.15 JVM lane:** `module '_imp' has no attribute '_override_frozen_modules_for_tests'`. Only a 3.15 `Lib/test` is checked out, so it was never run on 3.14.
        - **A stack level past the top of the stack** (`warnings.warn("x", stacklevel=99)`, WarningsModule:78-80). CPython 3.13 uses `<sys>`, line 0, module `sys` and `sys.__warningregistry__`. pyjvm uses module `"<string>"` and no registry, so `filterwarnings(..., module="sys")` misses and "once"/"default" do not suppress duplicates. This was present before T14; T14 reaches it at slightly smaller levels.
      - **Gaps found in ticket 13b (dir of the code type, found at C-E).**
        - **dir() of other types is missing names.** `dir(types.FunctionType)`, `dir(types.MethodType)` and `dir(types.BuiltinFunctionType)` list none of CPython's dunders:
          - FunctionType: `__code__`, `__defaults__`, `__kwdefaults__`, `__globals__`, and `__annotate__` (3.14+);
          - MethodType: `__func__`, `__self__`;
          - builtin functions: `__self__`, `__text_signature__`.
          - With T13's working hooks, `mock.NonCallableMock(spec_set=FunctionType)` rejects assignments to these names. The function and bound-method paths of `defaultDir` don't go through `nativeDirNames`.
        - **Type-level reads on `types.CodeType`.** `types.CodeType.co_name` is a member_descriptor in CPython; pyjvm has no member descriptors for the code type.
      - **Gaps found in ticket 15 (immutable type flag).** Each one is outside T15's lines and was present before.
        - **`dir(int)` lacks `bit_length`** and other int methods.
        - **Deleting a missing class attribute** says "attribute not found". CPython says `type object 'I' has no attribute 'foo'`.
        - **`super(type, obj)` error text** differs from CPython's.
        - **`object.__setattr__(int, ...)`.** CPython says "can't apply this __setattr__ to type object". pyjvm gives the immutable text; before T15 it gave "unsupported object".
        - **A non-str attribute name.** `setattr(int, 1, 1)` and str-subclass names leak a Java `ClassCastException` message. `delattr(int, 1)` gives the immutable text, where CPython says "attribute name must be string, not 'int'".
        - **The name is not formatted with repr.** CPython formats the name in the immutable text with `%R`; T15 uses `'name'`. So `type.__delattr__(int, 1)` prints `'1'` where CPython prints `1`.
        - **Not flagged yet:** `_hashlib`/`Hash3` types and `PosixStructSeq` (both sealed) are candidates for the flag.
      - **Gaps found in ticket 17 (method-wrapper types).**
        - **`isinstance(x, types.MethodWrapperType)` is False**, and the same holds for `WrapperDescriptorType` and `MethodDescriptorType`. `isInstance`'s builtin-type switch ends in `default -> false`. So `inspect.isbuiltin`, `isroutine`, `ismethoddescriptor` and `ismethodwrapper` stay False, and `inspect.signature` raises ValueError.
        - **Subclass dunders are bound to the payload, not the instance** (`NativeSubclassMethods.instanceAttribute`:92).
          - `L().append.__self__` (`class L(list)`) gives the plain list; CPython gives the `L` instance. `__reduce__` loses the subclass in the same way.
          - `S("ab").__len__ == S("ab").__len__` is True on the JVM and False on CPython. Likewise `str` subclass `.upper` and `int` subclass `__add__`.
          - Fixing this needs an owner field on BuiltinBoundMethod.
        - **Missing methods.** `getattr(1, '__add__')` fails at run time. `[].__len__()`, `object().__init__`, `ValueError().__str__`, `None.__repr__` and `bytes.maketrans` are missing.
        - **Unstable hash.** The hash of `g.__next__` is not stable between lookups.
        - **Owners on 3.14+.** `ValueError.__init__` should be owned by BaseException, and inherited slots on user instances report "method".
        - **Generators cannot be reduced.** `deepcopy(g.__next__)` raises `copy.Error`; CPython raises `TypeError: cannot pickle 'generator' object`.
        - **`"".maketrans.__self__`** is `''`; CPython gives None. Seen in the code, not run.
      - **Gaps found in ticket 16 (`__getattribute__`).** All were present before T16 or are hook reads it does not make.
        - **Special lookups read the instance `__dict__`.** `async with` and `with` call a `__aenter__`/`__enter__` stored on the instance; CPython looks on the type only. `callMethod` is the shared implicit path.
        - **`async with` errors.**
          - A non-coroutine `__aenter__` gives "object can't be used in 'await' expression"; CPython gives "'async with' received an object from __aenter__ that does not implement __await__: int".
          - A missing `__aenter__`/`__aexit__` raises a bare AttributeError instead of CPython's TypeError, whose text differs between 3.13 and 3.15.
          - `__aexit__` receives `tb=None`.
        - **Reads that skip the hook.**
          - `object.__reduce_ex__` reads `__reduce__` and `__getstate__` without the hook, which affects copy, deepcopy and pickle (ticket 10 code).
          - `dir(x)` does not read `__class__` through the hook.
          - `isinstance` ignores a `__class__` returned by the hook.
        - **`tuple.__dict__`** lacks the methods: `'count' in tuple.__dict__` is False.
        - **`[0, 1][x]` with `__index__`** raises "TypeError: integer operand required". This already failed at c2eeaa5.
        - **The `__py_special_internal` name.** A module that defines it breaks `async with` in that module with a NameError, the same as the `__py_await_iter_internal` precedent.
      - **Gaps found in ticket 19 (writable class names).**
        - **Runtime-native classes accept a rename.**
          - `collections.deque.__name__ = 'zz'` is accepted, and so is `__qualname__`. The same holds for `OrderedDict`, `_thread.lock` and `array.array`. `repr(deque([1]))` then shows `zz([1])`.
          - CPython raises `TypeError: cannot set '__name__' attribute of immutable type 'collections.deque'`.
          - These PyClasses are neither `sealed` nor `immutable`. The fix is ticket 15's flag on every Java-defined type.
          - `OperatorModule.isSequence` compares `typeName(o)` with "array"/"deque", the mutable display name. It is reachable only through such a rename.
        - **Exact-name checks** use the creation name (`excKey`), as `name` did before. The behaviour is unchanged by T19 but differs from CPython:
          - a *user* class created as `StopIteration(Exception)` stops a for loop;
          - one created as `GeneratorExit` is swallowed by `close()`;
          - one created as `SystemExit` is silenced in threads;
          - a builtin StopIteration *subclass* does not stop a for loop;
          - a non-AST class named `Constant` is accepted by `literal_eval`.
        - **Display details.**
          - With `__module__='builtins'`, the default instance repr uses the qualname; CPython uses `__name__`.
          - With `__module__=None`, `repr(cls)` gives `<class '__main__.Pq'>`; CPython gives `<class 'Pn'>`.
          - A surrogate in `__name__` is accepted; CPython raises UnicodeEncodeError.
          - `object.__setattr__(cls, '__name__', ..)` is accepted; CPython says "can't apply this __setattr__ to type object".
        - **Limits of the case.**
          - A str-subclass name is stored as its str value.
          - On 3.13 the pickle text differs: pickle.py vs C `_pickle`.
          - `functools.wraps` with the default `updated` cannot update a class `__dict__`, which is a snapshot.
      - **`threading_imports` race on 3.13 (final C-full).** In the final C-full, `threading_imports` failed on the 3.13 lane on both Linux and Windows. One of 8 threads importing `collections, heapq, bisect, functools, itertools, queue` at once got `KeyError('')`.
        - The race predates C1: N0 logs, including the committed `work/n0/logs/linux/conf313.log`, show the same text.
        - Rerun alone 10 times on Linux 3.13 at `d45f12d`, it passed every time.
        - It passed at the baseline, C-C and C-E, so C1 may have made it more likely. The cause is not found; it needs its own ticket. Details: `work/c1/checkpoint_final.md`.
      - **Windows default-repr address (T11 review).** Windows CPython prints `0x0000023D9714F5E0` (upper case, 16 digits); pyjvm prints the short `id()` such as `0x2`. Cases compare with `hex(id(x))[2:].lower() in repr(x).lower()`.
  - C1-F7 (gates): any `compiler.py` change invalidates the stdlib cache, and a cold 3.15 cache fills at about 15 modules a minute (3.14 about 35), so the first new case on 3.15 in K-min can exceed `timeout 300`. Seen twice in T1; the reruns passed in seconds. Lead fix: `work/c1/kmin.sh` gives the first new case 900 s on each lane (others keep 300 s).
  - C1-F8 (gates, found at C-E): `work/n0/linux_gates.sh` keeps the strict lane's resumable units in `~/pyjvm-work/strict-units-<clone>`, named by clone, not by commit. A second strict run on the same clone therefore reports "32 of 32 units already done" and reuses the old results. At C-E it first reused C-C's results (4dab6ad). The lead moved the units and build folders aside (`*.cc-4dab6ad`) and the stale `strict.log` aside, then reran: 808 PASS. Every later checkpoint must do the same, or the script must include the commit in the folder name.
- Out of scope by instruction: GC/refcount close timing, performance (asyncio echo 22-28x), `tools/pyjvm_regrtest.py`'s network default (ticket 18 works around it with the guard).

## 8. Questions for the owner
- Q1. **`__getattribute__` (ticket 16).** It is the third hook of defect 13 and is never called today. Honouring it touches the read path and method-call dispatch. Recommended: yes, as the last core ticket, behind checkpoint C-E. Without it, classes that define `__getattribute__` keep being bypassed.
- Q2. **Method-wrapper types (ticket 17).** No test in the N3 reports needs them; the change alters what `inspect`, `mock` and `copy` see. Recommended: defer to a later phase and drop ticket 17 from C1.
- Q3. **Scope.** The probes show the listed defects to be symptoms of wider gaps (section 1, "Wider"; risk 1). The plan fixes the gaps: 18 tickets, two full-gate checkpoints. Alternative: C1a = waves A-C plus tickets 12 and 13 (all of list A and defects 9-13, 16, 19, 20, 22, 24), then C1b = tickets 10, 11, 14-17 (defects 14's instance part, 15, 17, 18, 21, 23). Which?
- Q4. **Class renaming** (`C.__name__ = ...` is ignored). Plan a ticket in C1, or leave it for a phase that also un-keys the exception tables from class names?
- Q5. **The other path functions.** Ticket 2 moves `mkdir`, `rmdir`, `unlink`, `rename`, `replace`, `listdir`, `scandir` to libc. Should it also move `chmod`, `access`, `link`, `symlink`, `readlink`, `utime` (about one more session), or is that a later phase?
- Q6. **Windows.** All tickets except 2, 3 and the socket line of 15 are portable and change Windows behaviour towards CPython; their cases must pass on Windows 3.15 in W-min and on three lanes at C-full. Is that the intended reading of "Windows stays identical unless the fix is portable"?
- Q7. **Checkpoints.** Two exclusive full gates inside the phase (after waves C and E) plus the final one. Acceptable, or only the one after wave E?
- Q8. **Exception constructors with a second OSError base** (3.4, `E1(ValueError, OSError)`): CPython 3.14+ runs OSError's constructor; ticket 5 keeps the 3.13 behaviour on all lanes because the runtime has one primary builtin base. Accept as a documented difference, or extend ticket 5?

**Owner answers (2026-11-27):**
- Q1: yes. Ticket 16 (`__getattribute__`) runs and is not conditional.
- Q2: yes. Ticket 17 (method-wrapper types) runs and is not conditional.
- Q3: all tickets run in C1; no split.
- Q4: a writable `C.__name__` is in scope: ticket 19 (wave G).
- Q5: yes. `chmod`, `access`, `link`, `symlink`, `readlink`, `utime` move to libc, POSIX only, gated on `IoFd.KERNEL`: ticket 20 (wave B, after ticket 3; kept apart from ticket 2 so that each stays one session).
- Q6: yes. Portable fixes apply on Windows and their cases must pass there; the Windows gates compare against a new C1 baseline (ticket 0), and every behaviour change is explained case by case (2.2).

**Lead decisions (2026-11-27):**
- Q7: both mid-phase exclusive full-gate checkpoints (C-C and C-E) stay.
- Q8: the constructor of a class such as `E(ValueError, OSError)` matches CPython per version (3.13 behaviour on 3.13, 3.14+ behaviour on 3.14 and 3.15): ticket 5, design item 6. The planner judges this not disproportionately costly (two lane-gated conditions on the existing single primary base); the unmeasured part is shapes with a Python `__init__`/`__new__` between the bases, which ticket 5 measures first and reports if one cannot be matched without a second primary base.
