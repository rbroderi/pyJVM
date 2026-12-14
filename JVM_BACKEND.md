# Modern classfile backend

Generated classes and the support runtime target **Java 25 / classfile major
69 only**. The compiler writes classes and `StackMapTable` directly in Python;
it does not use a JVM postprocessor or javac to regenerate user code.

```bash
python -m pyjvm315.cli examples/hello.py -o build/jvm -c Hello
java -Xverify:all -cp build/jvm Hello
javap -v -cp build/jvm Hello
python -m pyjvm315.conformance tests/conformance --python python3.15
```

`compile_source`, `compile_file`, `Compiler` and `ClassFile` retain `target=25`
for explicit validation; all older targets are rejected. The target propagates
to every imported module. Runtime compilation uses `javac --release 25`.
These are non-preview classfiles (minor 0); Java 25 or newer is required.
Legacy verifier-inference serialization is removed, so every method goes through
frame analysis, including straight-line methods with an empty frame table.

## Frame analysis

`pyjvm315/stackmap.py` decodes the final instruction stream after label fixups
and computes a fixed point over normal branches/fallthrough and exception-table
edges. The initial frame comes from the descriptor and static/instance access;
constructors start with `uninitializedThis`. Values track verifier types:
Object references and arrays, null, int-valued boolean results, top/unassigned
locals, and allocation-site uninitialized objects. Constructor invocation
replaces all aliases of the initialized receiver. Long/double descriptors have
category-2 widths, though primitive arithmetic/local opcodes are not emitted
or supported by this tranche.

Joins preserve matching types, merge null into a reference, conservatively
merge distinct reference classes to Object, and make incompatible/unassigned
locals top. Stack-height or incompatible operand-stack joins are errors.
Typed reference uses that need precision must supply an explicit cast; no
external class hierarchy is loaded to infer common ancestors.

Handlers get the protected instruction's **incoming locals** and one exception
value, independent of the incoming operand stack. Catch-all handlers receive
Throwable. Branch targets and reachable handlers receive full frames with
correct offset deltas and trailing-top trimming. The implicit entry frame is
not duplicated. Constants/classes for frames enter the constant pool **before**
it is serialized. Empty tables are emitted for straight-line modern methods.

Dead regions left after return/throw/goto are rewritten at identical byte
offsets to nop padding ending in athrow, with synthetic Throwable frames.
Their ranges are excluded from exception tables so synthetic locals cannot
pollute reachable handlers. Live offsets and branches stay unchanged; only
unreachable instructions are replaced. Full-frame encoding is deliberately
simple initially; compressed frame encodings can follow independently.

Modern methods derive `max_stack` from their dataflow rather than retaining the
old blanket 128. Local accesses beyond slot 255 use JVM `wide`, and local/code
size bounds fail explicitly. Unsupported opcodes, malformed branch/handler
boundaries, truncated instructions, stack underflows and reads of top locals
fail with a `FrameError`. This analyzer supports the backend's emitted subset;
it is not a complete arbitrary-JVM-bytecode verifier or a Python type prover.
New opcodes must have transfer rules before modern emission can use them.

## Validation and next steps

The conformance runner always executes Java with `-Xverify:all`. Compatibility
CI runs the full focused corpus on target 25. Backend verification never
changes Python semantic lowering, nested/local-class support, or runtime object
representation. Tests also load classes with branches/joins, nulls, dead blocks,
exception handlers, wide locals and newly initialized objects under strict
verification, and check target propagation to imported modules.

The existing benchmark harness needs no special path: it compiles with the new
default and compares against its base compiler using the same workloads. Build
and verification cost remain outside kernel timing. Generated and runtime
classfiles both use major 69, regardless of the host JDK version.

Next backend work should extend the typed instruction model before adding
primitive locals/arithmetic, then support long/double constants, branch
widening and compressed frames. Modern targets and valid frames provide the
foundation; they are not themselves a claim of near-Java speed.

The encoding and verifier rules follow the Java Virtual Machine Specification,
sections 4.1, 4.7.4 and 4.10:
https://docs.oracle.com/javase/specs/jvms/se21/html/jvms-4.html

## Bytecode introspection (`_opcode`, `opcode`, `dis`)

`_opcode` is a native module carrying the per-version CPython opcode tables (validity, `has_*` flags, stack effects,
intrinsic, binary-operator and special-method names), so `opcode`, `dis` and their pure-Python data work and agree
with CPython 3.13 / 3.15 (`dis.opname`, `dis.stack_effect`, `dis.hasjump`, ...). pyJVM compiles Python to JVM
bytecode and keeps no CPython bytecode, so everything that disassembles a function or code object is unsupported:
`dis.dis(func)`, `dis.dis("source")`, `dis.get_instructions`, `dis.Bytecode`, `dis.code_info` and `dis.show_code`
raise `NotImplementedError` ("pyJVM compiles Python to JVM bytecode and has no CPython bytecode ..."), as does
reading `co_code` or calling `co_lines()` on a code object. The one exception is `co_positions()` on the code objects
that traceback frames expose (`tb.tb_frame.f_code`): it is derived from the same caret table the traceback printer uses
(one position per line/column span, `tb_lasti` is an index into that table), which is enough for `traceback` to print
carets on both lanes; on any other code object it raises the same `NotImplementedError`. `_opcode.get_executor` returns
`None` (no executors) and `ENABLE_SPECIALIZATION` is 0.

Known limitation: `class C(types.ModuleType)` is accepted (so `namedtuple`/`dataclasses`/`typing` machinery that names it
as a base imports), but its instances are plain objects, not real modules: they have no `__dict__`-backed namespace
that `exec(code, module.__dict__)` or `sys.modules` insertion would treat as a module.

## Tokenizing (`_tokenize`, `tokenize`)

`_tokenize.TokenizerIter(readline, *, extra_tokens, encoding=None)` is native (`TokenizeModule`) and wraps the parser
package's `Tokenizer`, the lexer the self-hosted parser uses, so `tokenize.py` (and with it `linecache`, `traceback`,
`inspect`) imports and `tokenize.generate_tokens` / `tokenize.tokenize` / `untokenize` produce CPython's token stream:
types numbered as in the emulated version's `token.py`, positions, and the physical `line` of every token.

- `readline` is called lazily, one line each time the queued tokens run out, as CPython does: generators, interactive
  sources, `StopIteration` (end of input) and exceptions from `readline` behave the same, and the tokens of a line are
  yielded before the next line is requested. `Tokenizer.Stream` re-scans the logical line being read (tokens before the
  unfinished construct are stable, so only new ones are queued) and carries the indentation stacks between logical lines;
  inside brackets only the nesting is carried, so long literals are not re-scanned. A last line without a terminator gets
  the implicit newline of the C tokenizer (its NEWLINE/NL token has an empty string).
- The C tokenizer's lexical errors are diagnosed in this mode only (the parser keeps its lenient lexing and its own
  messages), after the tokens before them, with CPython's message and offset: `TabError` (inconsistent use of tabs and
  spaces, by comparing the column with tab size 8 and with tab size 1) and `IndentationError` for a bad dedent (offset =
  length of the line including its terminator; no DEDENT is yielded before the error; `end_lineno`/`end_offset` are
  `None`); malformed numbers (`0x`, `0x_`, `1_`, `1__0`, `0b2`, `0o8`, `1e+`, `1.e+`, `1_000_`; with
  `extra_tokens=False` also `1abc` and leading zeros, as the C tokenizer only relaxes those for tokenize); a character after
  a line-continuation backslash; EOF after a continuation or inside brackets or an f-string replacement field (`unexpected
  EOF in multi-line statement`); unterminated strings and f-strings (`... (detected at line N)`, positioned at the start of
  the string); NUL bytes. Every non-ASCII character is an identifier character, as in the C tokenizer.
  `tokenize.py` turns these into `TokenError` (or re-raises the `IndentationError`/`TabError`). Unmatched closing
  brackets are not an error here (neither in CPython's tokenize mode).
- `extra_tokens=False` (the parser's own token view, reached only through `python -m tokenize -e` and CPython's tests) is
  derived from the same stream: exact operator types, no COMMENT/NL, empty NEWLINE/INDENT/DEDENT strings with CPython's
  `-1` columns; the end-of-file tokens take the last line's position with an empty `line` after skipped trailing
  comments or blank lines, and an empty source yields nothing. Verified against CPython on ~40 stdlib files and edge cases
  (`tests/conformance/tokenize_stress.py`, `tokenize_errors.py`). Type comments (only produced when the parser asks for
  them) are not reproduced.
- Not reproduced: the `DeprecationWarning` for `1if`-style literals; the exact offset of a stray backslash or EOF after a
  continuation inside a multi-line bracket group (offsets are counted from the start of the logical line, as readline-driven
  CPython does for plain continuations); a `readline` that returns several lines at once is tokenized as one chunk.
- Under the 3.13 lane `t"..."` lexes as NAME + STRING, from 3.14 on as TSTRING tokens.

## Stdlib import-failure triage (status pipeline findings)

Modules that were rejected by the compiler, or compiled but failed to import, were grouped by error signature and
reproduced with minimal programs against CPython. Each fixed signature has a differential case in `tests/conformance/`.
Counts are modules affected in the manifest probe (approximate where one cause hid behind another).

| Signature | Modules | Classification | Status |
| --- | --- | --- | --- |
| `__py_nested_0___new__() missing ... 'name'` (email.mime.*, email.policy, ...) | 9 | runtime: `__new__` looked up on the metaclass before the MRO / `object.__new__` fallback | fixed (`object_new_with_metaclass_new`) |
| compiler rejects relative `from . import x` in a top-level module (importlib.metadata) | 1 | compiler bug: unresolvable parent decided at compile time | fixed, resolved when the import runs |
| compiler rejects module function named `run` (imaplib) | 1 | compiler bug: clashes with the exec entry method | fixed (`module_function_named_run`) |
| `CONSTANT_Utf8` > 65535 (pydoc_data.topics) | 1 | compiler/classfile: long string literal | fixed (`long_string_literal`, chunked `concat`) |
| `KeyError: '__main__'` (enum.global_enum, pickle, doctest) | ~6 | runtime: running program not in `sys.modules` | fixed (`main_module_in_sys_modules`) |
| `TypeError` iterating `__slots__` from a dict (tarfile) | 1 | runtime: `__slots__` must accept any iterable | fixed (`slots_from_dict`) |
| `type.__dict__['__mro__']`, class `__doc__`, enum member `__init__` | ~4 | runtime gaps | fixed (`class_doc_and_type_descriptors`) |
| `T.__repr__` missing/unequal on builtin types (pprint, unittest) | 2 | runtime | fixed (`builtin_type_repr_attribute`) |
| dict view `<=` against sets (pickletools) | 1 | runtime | fixed (`dict_view_set_ordering`) |
| `math.sumprod` missing | 1 | runtime gap | fixed (`math_sumprod`) |
| `os.terminal_size` missing (shutil) | 1 | runtime gap | fixed (`os_terminal_size`) |
| `_sysconfigdata__linux_*` missing (zoneinfo) | 2 | runtime gap (stub module) | fixed |
| `time.struct_time`, `gmtime/localtime/mktime/asctime/ctime/strftime/strptime` (calendar, `_strptime`, mailbox) | 3 | runtime gap | fixed (`time_struct_time_and_strftime`) |
| wrong-length unpack raised `TypeError` instead of `ValueError` (email `_get_params_preserve`) | all of email | runtime bug | fixed (`unpack_value_error`) |
| classes built with a custom `__prepare__` mapping lost `__module__` (enum members, `calendar.MONDAY`) | ~3 | runtime bug | fixed (`class_module_with_prepare`) |
| `object.__init__` rejected extra args when called as a bound method (3.15 enum `__set_name__`) | ~3 | runtime bug | fixed (`class_doc_and_type_descriptors`) |
| `sys.abiflags`, `sys.copyright`, `getrecursionlimit` | several | stale manifest entries (already present) | not a bug |
| `sitecustomize`, `site` | 2 | harness artifact (sandbox sitecustomize needs `_imp.extension_suffixes()`) | not fixed |
| missing native modules (`_socket`, `_typing`, `_ctypes`, `_posixsubprocess`, `_curses`, `_sqlite3`, `_codecs_*`) | many | unimplemented native modules (out of scope) | not fixed when this table was written. Since then `_typing` exists (it is in `NATIVE_NAMES`, and `typing` is `smoke` in `STDLIB_STATUS.md`, so `pprint`, `inspect` and `unittest` no longer stop there), and `_sqlite3` has been implemented (N6; see "sqlite3 (N6: `_sqlite3` over FFM)" below: `sqlite3`, `sqlite3.dbapi2`, `sqlite3.dump`, `sqlite3.__main__` and `dbm.sqlite3` no longer stop at it), as have `_socket`, `_posixsubprocess` and the CJK `_codecs_*` modules (N1, N3, N5), and `_curses` and `_curses_panel` (N6; see "curses (N6: `_curses` and `_curses_panel` over FFM)" below: `curses`, `curses.ascii`, `curses.has_key`, `curses.panel` and `curses.textpad` no longer stop at it on Linux; on Windows `_curses` is absent as in CPython), and `_ctypes` (N6; see "ctypes (N6: PyPy's `_ctypes` over `_pyjvm_rawffi` and libffi)" below: `ctypes`, `ctypes.util`, `ctypes.wintypes`, `ctypes._endian`, `ctypes._layout` and the `ctypes.macholib` modules import; `multiprocessing.sharedctypes` still stops, at `mmap`, and `_pyrepl.windows_console` on 3.15 at `unicodedata`). Nothing on this list is missing any more |
| `encodings.utf_7` codec | 1 | runtime gap (no utf-7 codec) | not fixed |
| dict view types are not named `dict_keys`/`dict_values`/`dict_items`; `str()` of an `IntEnum` member after `global_enum` | small | runtime divergences | not fixed |

## sys: recursion limit, audit events, bytecode caching

**Recursion limit.** Like CPython 3.12+ only Python frames count (per thread, module frame included): entering the
(limit+1)th active Python frame (function, method, generator resume, class body, module body) raises
`RecursionError: maximum recursion depth exceeded`, which is the depth CPython 3.13 and 3.15 stop at (a recursive
function started from the module reaches `limit - 2` calls, `tests/conformance/recursion_limit_depth.py`).
`sys.setrecursionlimit(n)` raises `RecursionError` when `n` is not above the current depth, as CPython does. Remaining
differences: CPython has a second, C-level recursion limit (repr/compare/pickle of deeply nested data) that raises at a
fixed depth; pyJVM has none and relies on the JVM stack, so such recursion ends in a `RecursionError` at a depth set by
`-Xss`, and a recursion limit above what the JVM stack can hold ends in a `StackOverflowError` that is turned into a
`RecursionError` before the limit is reached. importlib runs from source here, so its
frames count as in CPython, but CPython's frozen importlib adds its own frames in a slightly different number.

**Audit events (PEP 578).** `sys.addaudithook` / `sys.audit` work as in CPython (hooks cannot be removed, a hook that
raises vetoes the event, argument errors match). The runtime raises these events with CPython's argument shapes
(verified against 3.13 and 3.15 in `tests/conformance/audit_events.py`): `open` (`open()`, `io.open`, `FileIO`, `os.open`;
flags in the platform's O_* values), `compile`, `exec` (`exec`, `eval`, and every module body run by the import system),
`import` (not-yet-imported module, its parents and from-list submodules, with `sys.path`, `sys.meta_path`,
`sys.path_hooks`), `os.listdir`, `os.scandir`, `os.chdir`, `os.mkdir`, `os.rmdir`, `os.remove`, `os.rename` (also
`replace`), `os.chmod`, `os.utime`, `os.link`, `os.symlink`, `os.kill`, `sys._getframe`, `sys._current_frames`,
`sys._current_exceptions`, `sys._getframemodulename`, `sys.settrace`, `sys.setprofile`, `sys.addaudithook`,
`time.sleep`, `builtins.input` and `builtins.input/result`. Events the pure-Python stdlib raises on its own come for free
(`os.walk`, `shutil.*`, `tempfile.mkdtemp`, `glob.glob`). Not raised, because the operation is absent or a no-op here:
`os.putenv`/`os.unsetenv` (placeholders), `marshal.*` (not implemented), `socket.*` on Windows (the POSIX `_socket` raises
`socket.__new__`, `socket.bind`, `socket.connect`, `socket.sendto`, `socket.sendmsg`, `socket.getaddrinfo`,
`socket.getnameinfo`, `socket.gethostbyname`, `socket.gethostbyaddr`, `socket.gethostname`, `socket.sethostname`,
`socket.getservbyname` and `socket.getservbyport`; the name, resolver and `sendmsg` events are compared with CPython by
`tests/test_posix_socket_netdb.py`, `test_posix_socket_resolver.py` and the case `socket_posix_msg`), `subprocess.Popen`/`os.system`/`os.exec*`
/`os.fork`, `ctypes.set_exception` (there is no SEH conversion), `ctypes.dlsym/handle` and `ctypes.PyObj_FromPtr` (the function is absent; the other `ctypes.*` events are raised, see "ctypes (N6: PyPy's `_ctypes` over `_pyjvm_rawffi` and libffi)"), `pickle.find_class`, `gc.*`, `builtins.id`, `object.__getattr__`/`__setattr__` on code and
functions, `code.__new__`/`function.__new__`, `_thread.start_joinable_thread`. The runtime's own bootstrap (compiling
importlib's sources, `_typing`, the jar finder) raises no events, as CPython's frozen importlib raises none.

**Bytecode caching: `sys.implementation.cache_tag` is `None` on purpose.** importlib uses `cache_tag` to build `.pyc`
names (`importlib.util.cache_from_source`, `py_compile`, `compileall`, `SourceFileLoader`'s bytecode writes) and treats
`None` as "this implementation does not cache bytecode", which is legal (`cache_from_source` then raises
`NotImplementedError`, and the source loader skips `.pyc` reads and writes). A real tag would be a promise that a
`.pyc` in CPython's marshal format, holding a code object CPython can execute, is read and written; pyJVM compiles to
JVM class files, has no code-object bytecode and its `marshal` cannot encode code objects, so such files could be
neither produced nor consumed, and a tag such as `pyjvm-313` would only make importlib try (and fail) to write them. The
compiled-class cache (`PYJVM_CACHE`, `ClassCache`, `tests/test_class_cache.py`) does the job of `.pyc` files and is keyed
by the source and the compiler fingerprint instead, so `cache_tag` stays `None`, `sys.dont_write_bytecode` is only
reported.

**Host exceptions as Python exceptions; `PYJVM_FOREIGN_TRACE=1`.** A Java exception that stands for a Python one is
lifted where a frame or an `except` clause sees it (`PyRuntime.pythonExceptionType`: `ArithmeticException` is
`ZeroDivisionError`, `IndexOutOfBoundsException` `IndexError`, `NoSuchElementException` `KeyError`, `ClassCastException`
and `IllegalArgumentException` `TypeError`); the message is the Java one, so a leaked `NoSuchElementException` prints as
`KeyError('')`. With `PYJVM_FOREIGN_TRACE=1` every lift (`PyRuntime.exceptionValue` of a non-`PyException`) prints
`pyjvm: foreign exception <class> on thread <name>` and the Java stack on stderr. Normal code lifts often (every
`list.pop()` on an empty list is one), so grep the output for the class of interest. Q1 T5 found the
`threading_imports` race this way (`work/q1_t5_diagnosis.md`).

**Shared iterators.** Compiled `for` loops and comprehensions make one call per element, `PyRuntime.iterStep`, which returns the next
element or the sentinel `PyRuntime.ITER_END` (compared by identity and dropped at the loop exit; it never reaches a target). The end test
and the fetch are one step, as CPython's `tp_iternext`, so a loop needs no state between two calls (Q1b T2; class files compiled before
it still call `iterHasNext`/`iterNext`, which are kept). `PyListIterator`, every `PyLazyIterator` (map, zip, enumerate, filter, array,
deque, itertools, struct, `bytearray_iterator`) and `PySetIterator` implement the step under one monitor once a second thread exists
(`SyncSupport.MT`): the list's, the set's or the bytearray's (the monitor their own methods take), the deque's, or the iterator's own for
the others. Java code that still uses the `hasNext`/`next` pair gets the element `hasNext` fetched as the calling thread's claim, which
only that thread's `next` or step returns (Q1 T5's claim, now in all three classes). So one iterator pulled by several threads never
loses, repeats or invents an element and ends cleanly; a thread that dies between `hasNext` and `next` leaves its claimed element in
the iterator (lost for the others, which CPython, having no pair, never does). Since Q1b T4 every builtin iterator `iter()`
returns is one of these classes, under CPython's type name and repr (`<tuple_iterator object at 0x...>`, `<memory_iterator ...>`,
`<collections._deque_iterator ...>`), with `__next__`, `__iter__` and, where CPython has one, `__length_hint__`:
`PySeqIterator` (tuple, `str_ascii_iterator`/`str_iterator`), `PyBytesIterator`, `PyMemoryIterator` (checks the release on every
pull), `PyRangeIterator` (`range_iterator` in `long` arithmetic when start, stop, step and length fit, else `longrange_iterator`; the
name follows CPython's C `long`, 32 bits on Windows and 64 on Linux) and `PyNamedIterator`, which wraps a Java iterator for the dict
key/value/item and reverse iterators, `reversed`/`list_reverseiterator`, the sequence-protocol `iterator` and `callable_iterator`.
Without `MT` their steps take no claim and no monitor; with it a dict's iterators lock the dict and a reversed list or bytearray the
container. Java consumers of a tuple or str still get the plain list iterator (`iterable()`). Cost (`perf_iter.py`, a million-element list, best
of five process runs, 3.13 lane, ms): Windows: pre-T5 base 25.2 / 12.1 / 27.9 / 15.0 (ST loop / ST comp / MT loop / MT comp), Q1 T5
25.2 / 12.1 / 33.6 / 19.0, T2 25.4 / 11.9 / 28.2 / 15.3; Linux: base 26.9 / 12.6 / 28.7 / 15.7, Q1 T5 26.1 / 13.0 / 33.8 / 19.2, T2
24.3 / 12.0 / 29.3 / 15.5. Multi-threaded list loops are back within 2.5% of the pre-T5 code; single-threaded loops are not slower.
T4 (`perf_iter_t4.py`, best of ten process runs against T2's head in alternating order, 3.13): Windows ST loop / comp +3.9% / +4.9%
(medians +0.4% / +5.9%), Linux -0.9% / +1.7%; single-threaded range loops are about 30% faster (`long` steps, no `BigInteger`), tuple
and str loops 3-8% faster, dict loops within 1% (a key iterator without a `Map.Entry` per key); multi-threaded tuple and str loops,
now under the iterator's monitor, are 3-12% slower. The step bodies keep their `MT` paths out of line, since `PyRuntime.iterStep`
inlines them: with the `MT` branch inline, or one exact-class test per hot class in `iterStep`, single-threaded loops measured 3-15% slower.

**Who sets `SyncSupport.MT` (Q1c C1).** The flag only goes false to true, on a thread already running Python code, and is never cleared
(no container can change from locked to unlocked while an operation is in flight). Three places set it: `_thread`'s two start functions,
before `Thread.start`; `CtypesCallback.make`, when the first ctypes callback object is created, before any code address exists that C
could call (C may call it on a thread it made itself, at any time); and `AtexitModule.orderedShutdown`, as the shutdown-hook thread
starts running Python callbacks. The last is the weaker guarantee: a main thread that is still running may be inside one container
operation it entered unlocked (setting it at the first `atexit.register` would put most programs into `MT` mode). `import ctypes`,
loading a library, calling C and `CFUNCTYPE(...)(address)` leave the flag false; a program that creates a callback, even one only used
synchronously (`qsort`), runs in `MT` mode from then on and pays its known costs (Q1b: list loops about +2.5%, tuple and str loops
+8-10%, bytearray `+=`/`pop` a few percent; not re-measured at C1). The test hook is `_pyjvm_rawffi._multi_threaded()`.

## Finalizers and reference-counting timing

`__del__` runs through JVM finalization (`GcFinalizable`, delivered on the creating thread by `WeakrefDelivery`), so it
runs after a collection finds the object unreachable, not when the last reference goes away as in CPython. Finalizers
also do not run at interpreter exit (CPython finalizes module globals at shutdown). `gc.collect()` forces a collection
and runs the pending finalizers; the JVM has no way to collect selected objects.

One stdlib path depends on the immediate timing: `subprocess` on Windows makes each pipe end inheritable with
`DuplicateHandle` and drops the original `Handle`, whose `__del__` closes it. If the original write end stays open, the
parent's reader never sees EOF and `communicate()` waits forever. `_winapi` therefore tracks the ends `CreatePipe`
returned and which of them were the source of an inheritable duplicate; while such an original is still open,
`_winapi.CreateProcess` runs a full collection (with finalizers) before the child starts, which leaves the process in
the state CPython is in at that point. Closing a handle by any route (`CloseHandle`, `_close` of an `open_osfhandle`
descriptor, `DUPLICATE_CLOSE_SOURCE`) clears its entry, so spawns without pipes do not collect.

On POSIX the same timing has a visible consequence for pipes. A `FileIO` or file object that owns the write end of an
`os.pipe()` and is merely unreachable still holds the real descriptor until a collection runs its `__del__`, so a reader
of the other end does not see EOF in the meantime (CPython closes it at the last reference). `gc.collect()` runs the
pending finalizers and closes it; code that needs EOF at a point should close the write end explicitly. The late close
is guarded against reused descriptor numbers (see "POSIX native layer"). Sockets behave the same way: a socket dropped
without `close()` is closed by a `Cleaner` after a collection, so its peer sees EOF late and its port stays bound until then,
and no `ResourceWarning` is emitted (see "Sockets (N3)").

A JVM local variable is a GC root until its method returns, so the compiler does not leave references in slots it no
longer reads (Q1c C3): once `del x`, `x = None` or the end of a statement drops the last Python reference, `gc.collect()`
can free the object (a view's export ends, a `weakref.ref` clears) before the function returns. Stores into a class
namespace or an environment keep the value on the operand stack (`swap` puts the container and key under it, and only
ever swaps references) instead of a temporary slot; a function's argument slots are nulled once they are copied into its
environment; a `for` loop's hidden iterator is cleared when the loop ends or breaks; a comprehension clears its
iterators, its targets (also from the frame's locals mirror, except at module or class level) and its result slot; a
`with` statement clears its manager after the block; the other temporaries (call and container spills, unpacked
sequences, decorators, defaults, class-building values, comparison chains) are cleared at their last load. An exception
that leaves a statement does not clear its temporaries: the slots stay set until the function returns (slots are never reused). Known gaps: a generator's synthetic environment entries that are not dropped at the end of
their statement (spilled values held across a `yield`) stay until the generator finishes, a `match` subject's
synthetic local stays until the function returns, and an argument the caller passed directly stays reachable from
the runtime's Java call helpers (`callMethod2` and the like) until the call returns, so `del` or rebinding the parameter
inside the callee does not free it (CPython moves the argument into the callee's frame). Whether the JVM still sees
those helper locals depends on JIT liveness, so this can differ from run to run.

## POSIX native layer (Linux x86-64, glibc)

On Linux, descriptors are the kernel's. The number `os.open`, `os.pipe`, `os.dup` and `os.dup2` return is the real
descriptor number, and there is no Java-side table behind it: access mode, `O_APPEND`, offsets, close-on-exec and
non-blocking mode live in the kernel, and `os.fstat(fd)` reports what the kernel reports. The classes are `PosixNative`
(FFM plumbing, errno, host check), `PosixFds` (descriptor system calls), `PosixOsFds` (the `os` functions that exist only
with kernel descriptors: `pipe`, `pipe2`, `dup2`, `pread`, `pwrite`, `closerange`, `readinto`, `get/set_inheritable`,
`get/set_blocking`, `stat`/`lstat`, ids, `umask`, the extra `O_*`/`SEEK_*` constants), `PosixSelect` and
`PosixSelectModule` (`select`, `poll`, `epoll`) and `PosixErrnoText` (the generated `strerror` table, errno 0-133, so
messages stay English whatever locale the JVM launcher set). They are never initialised on Windows. The plan, the
measurements and the per-ticket results are in `work/n0_plan.md`, `work/n0/` and `HANDOFF.md`.

`IoFd` keeps its old static API and dispatches to `PosixFds` when `IoFd.KERNEL` is true, which is the case on every
POSIX host (`KERNEL = !ImportSupport.WINDOWS`); Windows keeps the `FileChannel`/HANDLE table. The environment variable
`PYJVM_POSIX_FDS=nio` (a rollback to the older `FileChannel` table on POSIX) existed until N0 ticket 14 removed it,
together with the java.nio-only POSIX code it selected (the `/proc` parsing of `umask`, `isatty`, `fstat` and path
`stat`, the `FileChannel` `fchmod`, the old `select`/`poll` emulation, the `StubModules` shells of `_posixsubprocess`,
`fcntl`, `resource`, `pwd` and `grp`). The host (Linux x86-64 glibc) is checked once, when the kernel layer is first used. Path based calls other than
`os.stat`/`lstat`/`DirEntry.stat` (`listdir`, `rename`, `mkdir`, ...) still go through java.nio.

**FFM conventions.** Every handle is built by `PosixNative.fn` and captures `errno` (`captureCallState("errno")`); only
functions that cannot fail (`malloc`, `free`, `getuid`, `umask`, ...) do not. Variadic functions (`open`, `fcntl`) use
`firstVariadicArg`. `errno` is read only after a call has failed, because a successful call leaves the previous value in
the call-state segment. Each thread has one call-state segment and one 64 KiB buffer (grown up to 1 MiB; larger
transfers use `malloc` so that a big `read` is one `read(2)`); no `Linker.Option.critical`, since these calls block.
Descriptor arguments that do not fit a C `int` raise `OverflowError`; negative numbers go to the kernel and come back as
`EBADF`. Paths are encoded as UTF-8 with `surrogateescape`; error messages carry the string the caller passed.

**Descriptors.** Every descriptor the runtime creates is created close-on-exec atomically (`O_CLOEXEC`,
`pipe2(O_CLOEXEC)`, `F_DUPFD_CLOEXEC`, `dup3`, `EPOLL_CLOEXEC`). Only what Python asks for is inheritable:
`os.dup2(..., inheritable=True)` (the default, as in CPython), `os.pipe2(flags)` without `O_CLOEXEC`,
`os.set_inheritable(fd, True)`. Descriptors 0-2 are ordinary: `os.close(1)` closes the real descriptor 1. `close`,
`dup2` and `dup3` are never retried on `EINTR`. A write to a pipe whose reader is gone raises `BrokenPipeError`; the JVM
survives `SIGPIPE`.

**Descriptor lifetime and the generation guard.** `_io` objects close their descriptor from `__del__`, which runs after a
collection, later than in CPython (see "Finalizers and reference-counting timing"). With real descriptors that late close
could hit a number that was closed and reused meanwhile. `PosixFds` therefore keeps a generation per descriptor number it
handed out: `adopt(fd)` after every successful descriptor-creating call (`open`, `dup`, `pipe`/`pipe2`, `epoll_create1`, the target of
`dup2`) stores a fresh generation, `forget(fd)` runs before `close(2)`, and `gen(fd)` is 0 for an unknown number. A
`FileIO` records the generation when it is initialised; a close reached from a finalizer (`GcFinalizable.inDel()`) that
finds a different generation skips the `close(2)`. An explicit close always closes. The map is not a descriptor table;
nothing reads it for I/O. `select.epoll` objects close their descriptor from a cleaner under the same rule. Limits (found
in review, not fixed): only `close(2)` is guarded, so a buffered writer dropped after its descriptor was closed and
reused flushes its pending bytes into the new descriptor when it is finalized; a number that was never adopted
(generation 0: inherited, or opened by the JVM) is not guarded; after `os.dup2(g, f.fileno())` a finalizer-driven close
of `f` leaves the target open. Code that creates descriptors (the N1 and N3 phases) must call `PosixFds.adopt`, or its
descriptors are unguarded.

**`os.closerange` and JVM-owned descriptors.** The JVM holds descriptors of its own (class path jars and others it
opened), and a shell may pass more down. `os.closerange(low, high)` closes the numbers 0-2 and the numbers pyJVM
adopted; it skips numbers above 2 that were never adopted, so JVM-internal and inherited descriptors survive
`os.closerange(3, 1024)` (CPython would close them; its interpreter holds almost none, and closing the JVM's own
descriptors crashed the JVM in a test). It walks 0-2 and the generation table, never the int range or `/proc`; above 2 a number is closed only if this call removed it from the table. An explicit
`os.close(fd)` still closes any number, so a JVM-owned descriptor can still be closed by naming it, with the risk that
implies. The consequence for child processes: an inherited descriptor that is not close-on-exec survives `closerange`
and would be inherited by a spawned child, so process creation must not rely on `os.closerange` to close descriptors.

**Signals and blocking calls.** Python handlers run only on the main thread, at the points that call
`SignalModule.dispatchPending()`: before and between the slices of a blocking `read`/`write` on a descriptor, in
`select`/`poll`/`epoll` waits, in `time.sleep` and `signal.pause`, and in `signal.signal`, `raise_signal` and
`pthread_sigmask`. They do not run between bytecodes, so a pure-Python loop that does none of these never runs one. The
OS may deliver a signal to any JVM thread, so a main thread parked in `read(2)` is generally not interrupted. Once
`_signal` has been imported, a `read` or `write` on the main thread therefore first waits for readiness with `poll`: a
0 ms probe (so ready and non-blocking descriptors cost one extra `poll`), then 50 ms slices, running pending handlers
between slices. `select`, `poll` and `epoll` waits on the main thread use the same slices; other threads make one call
with the full timeout. `EINTR` from `open`, `read`, `write`, `pread`, `pwrite`, `fsync`, `ftruncate`, `fstat`, `select`,
`poll` and `epoll_wait` runs the pending handlers and retries (PEP 475), recomputing the remaining timeout from a
`System.nanoTime()` deadline. A handler that raises propagates out of the call before any byte was transferred. No
handler runs between a system call and the copy-out of its result, so a handler may itself use `os.read`/`os.write`.
`signal.set_wakeup_fd` works on POSIX; a failed wakeup write is reported on stderr with the lane's header. Limits:
- a handler can run up to about 50 ms late while the main thread is blocked in a read, write or wait;
- handlers run only at the points above, not at bytecode boundaries;
- a blocking `write` of more than the pipe capacity cannot be interrupted once it is inside `write(2)` (the pre-wait
  only guarantees the pipe is writable when the write starts), and an `EINTR` retry does not repeat the pre-wait;
- other threads never slice;
- an inherited `SIGINT` set to `SIG_IGN` (a background job of a non-interactive shell) is kept, as in CPython; in that
  case a later `signal.signal(SIGINT, handler)` updates `getsignal` but HotSpot never installs an OS handler, so a real
  Ctrl-C or an outside `kill -INT` does not run the handler (signals raised inside the process, such as
  `os.kill(os.getpid(), ...)` and `raise_signal`, do);
- there is no `fork`; processes are created with `posix_spawn` (see "Processes" below).

**Non-blocking descriptors and re-entrancy in `_io`.** With real descriptors `os.set_blocking(fd, False)` and
`O_NONBLOCK` work: `FileIO` and the buffered classes return `None` or raise `BlockingIOError` (with
`characters_written`) as CPython does (case `io_nonblocking`). A buffered object's methods hold a lock like CPython's
`ENTER_BUFFERED`: a signal handler that calls into the same buffered object on the same thread while it is inside a
blocking read or write gets `RuntimeError: reentrant call inside <...>`, and another thread waits. This is in the shared
`_io` code, so Windows has it too. `TextIOWrapper.read()` on an empty non-blocking pipe raises the 3.13 `TypeError` on
every lane (3.14+ raises `BlockingIOError`): a known gap.

**Emulated working directory.** The JVM cannot `chdir(2)` (its own relative class-path entries would break), so
`os.chdir` sets `PosixModule.cwd` and relative paths are resolved by string join (`cwd + "/" + path`, no
normalisation, so `..` is resolved by the kernel through symlinks). The process's real working directory does not
change. Anything that hands a relative path or the working directory to the kernel or to a child process must account
for this; every `posix_spawn` of N1 adds a chdir file action for the emulated directory whenever it is set (see "Processes").

### Processes (N1: `posix_spawn`, the wait family, `kill`, `subprocess`)

Everything in this subsection exists only on POSIX (Linux x86-64, glibc 2.34 or
later, checked when `PosixSpawn` is first used); there is no `nio` fallback any more (N0 ticket 14 removed it, and with it
the `_posixsubprocess` shell and the `ChildProcessError` stubs of `os.wait`; `os.waitpid` is that stub on Windows only).
Windows never loads these
classes (`tests/test_import_runtime.py::test_windows_never_loads_posix_ffm`); its `subprocess` is
`_winapi.CreateProcess`. The classes: `PosixProc` (FFM for `waitpid`, `waitid`, `wait4`, `kill`, `killpg`, `getpgid`,
`getsid`, `setpgid`, `sysconf`, `confstr`, `pidfd_open` through `syscall(434)`, `faccessat`; the blocking-wait rule),
`PosixSpawn` (the spawn core), `PosixOsProc` (the `os` functions, installed over the shared ones by the last line of
`PosixOsFds.install`), `PosixSubprocessModule` (`_posixsubprocess`, one name: `fork_exec`), `PosixConfNames` (the
generated `sysconf_names`/`confstr_names`, 134 and 27 names) and `PosixStructSeq` (a tuple-backed structseq factory,
used for `os.waitid_result` and `resource.struct_rusage`). Plan and measurements: `work/n1_plan.md`, `work/n1/`; the
CPython test triage: `work/n1/cpython_tests.md`.

**`posix_spawn`, never `fork`.** The JVM cannot fork safely, so a process is always created by `posix_spawn[p]` through
FFM, from one confined `Arena` per call. `os.fork`, `forkpty`, `execv*`, `os.spawn*`/`P_WAIT` (os.py defines them only
where `fork` exists) and `register_at_fork` are absent. Also absent (not N1; `hasattr` is false): `abort`, `setsid`,
`setpgrp`, `tcgetpgrp`, `tcsetpgrp`, `times`, `nice`, `getpriority`, `setpriority`, `sched_*`, `getlogin`, `uname`,
`ctermid`, `getgroups`, `getres[ug]id`, `set*id`, `setgroups`, `initgroups`, `getloadavg`, `unshare`, `setns`.
Present: `posix_spawn` and `posix_spawnp` (with `POSIX_SPAWN_OPEN/CLOSE/DUP2`, no `POSIX_SPAWN_CLOSEFROM`, and
`setsid=True` raising `NotImplementedError`, as the reference CPython builds do; a `scheduler` tuple raises
`NotImplementedError`), `waitpid`, `wait`, `wait3`, `wait4`, `waitid` (`P_PID`, `P_PGID`, `P_ALL`, `P_PIDFD`),
`waitstatus_to_exitcode` and the `W*` macros, `kill`, `killpg`, `getpgid`, `getpgrp`, `getsid`, `setpgid`, `sysconf`,
`confstr` (`SC_EQUIV_CLASS_MAX` raises `OSError(22)` because libc does, and `sysconf_names`/`confstr_names` are read at call time; both as in CPython), `pidfd_open`, `system`. `os.popen` and `subprocess` are Python code on top of these and work.

**Arguments `fork_exec` cannot honour.** With no fork there is no point at which Python code or `setuid` could run in the
child. `_posixsubprocess.fork_exec` raises, before anything is created (pyJVM-specific texts, tested by pytest only):
`preexec_fn` not None -> `RuntimeError`; `uid`, `gid`, `extra_groups`, `child_umask >= 0` -> `NotImplementedError`
(`subprocess: user is not supported by pyJVM ...`). Through `subprocess`, `user=`, `group=` and `extra_groups=` never get
that far: they raise `ValueError("The 'user' parameter is not supported on the current platform")` (and likewise)
because `os.setreuid`/`setregid`/`setgroups` are absent. Lifting these needs the Rust spawn helper of the
native-modules plan.

**Child start state.** The child is what `posix_spawn` makes. `SETSIGMASK` is always set: the mask is the caller's, else
the Python-level `pthread_sigmask` set (`SignalModule.blockedMask()`), so a child inherits what Python blocked and not the
JVM thread's own mask (SIGQUIT is blocked on Java threads). `restore_signals` resets SIGPIPE and SIGXFSZ with
`SETSIGDEF`. Gaps against CPython, all from what `posix_spawn` can express:
- (a) CPython itself ignores SIGPIPE and SIGXFSZ, so its children started with `restore_signals=False` or with plain
  `os.posix_spawn` have them ignored; under pyJVM they are default (HotSpot installs handlers, not `SIG_IGN`).
- (a2) A SIGQUIT set to ignored by the JVM's launcher does not reach the children: HotSpot installs its own SIGQUIT
  handler before any Java code runs, so the ignore cannot be seen or passed on, and `posix_spawn` can only reset it to
  default (an ignored SIGHUP is inherited as usual). Gates started with `setsid nohup` therefore reset SIGHUP and
  SIGQUIT first, or `subprocess_posix`'s `SigIgn` line differs.
- (b) Children inherit the JVM's raised soft `RLIMIT_NOFILE` (HotSpot raises it to the hard limit; 1048576 measured).
- (c) The start-up order is glibc's (signals, session, group, then file actions), not CPython's (descriptors, chdir,
  signals, session, group); only which error is reported for a call that is wrong in two ways can differ.
- (d) `fork_exec` with `close_fds=True` lists the parent's descriptors before the spawn (CPython lists inside the
  child): a descriptor another thread makes inheritable in `[3, maxK)` between the listing and the spawn is not closed.

**Descriptors in children.** Inheritance is the kernel's: only descriptors that are not close-on-exec at spawn time, or
are named by a `DUP2` action, reach a child. `fork_exec` builds `CLOSE` actions for the parent's open descriptors in
`[3, maxK)` outside the kept set and ends with `CLOSEFROM(maxK + 1)` (`os.closerange` is not used for this). The JVM
holds descriptors of its own that are **not** close-on-exec (the JDK's `lib/modules` jimage, `/dev/random` and
`/dev/urandom` from NativePRNG, and a JDK directory stream while it is open). Before every spawn whose actions do not end
in `CLOSEFROM(3)` (`close_fds=False`, `os.posix_spawn[p]`, `os.system`), `PosixSpawn` lists the parent's descriptors and
adds a `CLOSE` for each `f > 2` that Python never adopted (`PosixFds.gen(f) == 0`), that is not close-on-exec, and that
points under `java.home`, at or under a class-path/module-path entry, or at `/dev/random`/`/dev/urandom`. Limits: a
descriptor the JVM inherited from its launcher that matches that rule is also closed in children (CPython would pass
it); a JDK directory stream open on another thread at the moment of a spawn without `CLOSEFROM(3)` can pass its
descriptor on; `gen(f) == 0` is re-checked when each `CLOSE` is added, so only the native calls up to `posix_spawn`
remain as a window. `fork_exec`'s temporaries and every pidfd are close-on-exec, adopted through `PosixFds` and closed
in `finally`.

**Environment and working directory.** `env=None` means the live libc `environ`, read at every spawn (never
`System.getenv()`, a start-up snapshot), so `os.putenv` is seen by children (case `os_putenv_child`).
`PosixNative.ENV_LOCK` serialises `setenv`/`unsetenv` with the `environ` read and the spawn call, because glibc's
`setenv` may free the array while the child still shares the address space. For the emulated working directory (above),
every spawn starts with a `CHDIR` file action for `PosixModule.cwd` when it is set, before any action that names a
relative path. Limit: if that directory has been removed or renamed since `os.chdir`, the chdir action fails with ENOENT
and nothing can be spawned (a CPython child would start in the unlinked directory); `os.system` then returns `127 << 8`.

**Failed starts: the error record and the stand-in child.** `subprocess` expects `fork_exec` to start a child that
reports its failure through `errpipe_write` and exits 255. After a failed `posix_spawn` no child exists, so `fork_exec`
tries each entry of `executable_list` with `posix_spawn` (CPython's errno rule: the first errno that is neither ENOENT nor
ENOTDIR, else the last), classifies the failure, writes one record to `errpipe_write` itself (`OSError:<hex errno>:`
plus a suffix: `noexec` for EBADF, for a failed stdio temporary (any errno) and for EPERM/ESRCH with a process group, `noexec:chdir` when a chdir is part of the
plan and the parent-side check of the emulated cwd and `cwd` fails; an empty list gives `SubprocessError:0:`), and then
starts a **stand-in child**, `/bin/sh -c "exit 255"` with the libc environment, an empty signal mask and `CLOSEFROM(3)`,
and returns its pid. `Popen` then collects returncode 255 with an ordinary `waitpid`, as with CPython; nothing in the
wait path is special-cased. If the stand-in cannot start, `fork_exec` returns its own pid (`waitpid` of it is `ECHILD`,
which `subprocess` handles). `errpipe_write` is never given to a child, so a successful child cannot keep `subprocess`
blocked on `errpipe_read`. The chdir diagnosis happens in the parent after the spawn, so a concurrent `os.chdir` or
directory change can make it look at a different state (accepted race). Known gaps, reachable only through direct
`fork_exec` calls: an empty `executable_list` with a bad `cwd` or bad stdin descriptor records `SubprocessError:0:`
(CPython `OSError:2:noexec:chdir` / `OSError:9:noexec`); a failing write of the error record raises and starts no child;
a bad stdio descriptor together with `pgid_to_set` reports EPERM where CPython reports EBADF; a dict subclass as
`executable_list` or `env_list` fails with `KeyError` instead of "is not a sequence".

**Waiting: the rule and its latencies.** Python handlers run only on the main thread (above), and a `waitpid(2)` parked
on it is generally not interrupted by a signal. One function serves `waitpid`, `wait`, `waitid`, `wait3` and `wait4`
(`PosixProc.await`). With `WNOHANG`, off the main thread, or before `_signal` is imported, it is a single blocking call
(`EINTR` runs the pending handlers and retries). On the main thread with signals active it loops: a `WNOHANG` call,
`dispatchPending()`, then, for one specific process with exit-only options, a `poll` on a transient pidfd
(`pidfd_open`; 50 ms slices; readable when the process has exited), else a back-off sleep doubling from 1 ms to 50 ms.
Latency: none to speak of for a single child (`os_wait_signals` anchors a mean spawn-plus-wait below 40 ms for 20
`/bin/true` children; `subprocess.run(["/bin/true"])` costs about 1.5 ms against CPython's 0.64 ms, measured in
`work/n1/cpython_tests.md`); up to `min(time waited, 50 ms)` for `os.wait()`, `waitpid(-1, ...)`, group waits and
stop/continue waits; a Python handler runs at most about 50 ms late during any wait. A handler that raises propagates out
of the wait with the child left unreaped, as in CPython. `os.system` is the exception: its handler exception is held until
the child has been reaped (CPython's `system(3)` is not interrupted by Python handlers) and only the first one is kept;
once one is pending, a later KeyboardInterrupt during a long child is dropped. `system(3)` itself is never called (it
would change the JVM's signal dispositions process-wide), so its ignoring of SIGINT/SIGQUIT in the parent and blocking of
SIGCHLD while waiting are not reproduced (a SIGINT handler runs during `os.system` here), and `os.system` uses
`sh -c -- command` with a failed spawn reported as `127 << 8`. Throughput limit: `subprocess.run(["cat"], input=64 MiB,
capture_output=True)` takes about 1.4 s against 0.22 s (the `communicate()` loop of small `poll`/read/write calls in
Python; not investigated).

**`waitpid(-1)` and the JDK's children.** The JDK reaps only children that `ProcessImpl` started, with one reaper thread
per pid, so pyJVM's own children stay waitable and the JDK never takes them. The reverse is a real hazard: `os.wait()`,
`os.waitpid(-1, ...)` and `os.waitid(P_ALL, ...)` can collect a JDK-started child (today only `ExecSupport`'s host-Python
helper, used when the self-hosted compiler is not on the class path), after which the JDK reports exit status 0 for it.
There is no guard. Rule for the runtime: no new `ProcessBuilder` use; on POSIX kernel mode `os.kill` no longer starts
`/bin/kill`.

**Signals to processes.** `os.kill(os.getpid(), sig)` keeps its in-process delivery (the Python handler has run when it
returns, as in CPython); every other target goes to libc `kill(2)`, and `killpg` to `killpg(2)`. The signal of `kill` is
truncated to its low 32 bits like CPython's. **Danger:** `os.kill(0, sig)`, a negative pid, `os.kill(-1, sig)`,
`os.killpg(0, sig)` and `os.killpg(1, sig)` (glibc turns it into `kill(-1, sig)`: every process of the user) can signal the
JVM itself or everything the user owns. Their behaviour with a real signal was deliberately never exercised: a Python
handler runs only for signals hooked through `sun.misc.Signal`, otherwise HotSpot's own disposition applies. Tests and
scripts must signal only children they created (by pid, or their own `process_group=0`/`setpgroup=0` group) and their
own pid (`work/n1_plan.md` 2.3; a measurement script's `os.killpg(1, 15)` once ended a whole WSL session).

**`sys.executable`.** Since Q2 G2-2 it (and `sys._base_executable`) is the value of the `pyjvm.executable` system property
when that is set, else the empty string, which is what CPython documents for "unable to retrieve the real path to its
executable"; `platform.libc_ver` returns at once and `sysconfig` uses the current directory. Before, it was the string
`"pyjvm"`, a name that is no file, so every reader failed later and less clearly. `sys.orig_argv[0]` is unchanged. No
launcher exists, so `subprocess.run([sys.executable, ...])` and every CPython test that starts `sys.executable` still
fail: spawning `sys.executable` now raises `OSError` errno 22 / `WinError 87` on Windows (the same as CPython with `''`) and
`PermissionError` (EACCES, by the `posix_spawn` errno rule) on Linux; N1 builds no launcher (owner decision).
In `work/n1/cpython_tests.md` this blocks 175 tests across the selected CPython test classes (in `test_subprocess`,
`test_posix`, `test_os`, `test_popen` and `test_signal`; `test_subprocess`'s five classes have 220 tests, of which pyJVM
passes 53; `test_posix` imports only through a triage shim, because a class-level `skipIf` calls the
absent `os.sched_getscheduler`). With a runnable stand-in executable 173 of the 175 pass and the other two fail on `Popen.__del__` not running
at `gc_collect()` (core GC timing), so no N1 defect hides behind the label. The remaining recorded failures: `preexec_fn`
(6 tests), `umask` (1) and `restore_signals` (1, gap a above), the `os.P_NOWAIT`/`os.spawnv` tests (no fork), one
loopback-socket test (N3), and four issues in core code outside N1.

**Other recorded limits.**
- `PosixStructSeq` instances (`os.waitid_result`, `resource.struct_rusage`, `pwd.struct_passwd`, `grp.struct_group`) can
  be constructed from Python, pickled and copied since N2 ticket 1; the remaining gaps are in the N2 subsection below.
- `wait3(foo=1)` and `wait4(-1, pid=1)` give other `TypeError` texts than CPython (shared `NativeArgs`); a pid-like
  argument that is an `__index__` object beyond 63 bits gives a `TypeError` where CPython raises `OverflowError`
  (`PosixFiles.fd`).
- The audit event of `os.kill` is raised before its argument checks (the `AuditEvents` wrapper).
- An `ENOMEM` while adding a file action to `os.posix_spawn`'s action list surfaces after the `os.posix_spawn` audit
  event (CPython fails before it).

### Small libc modules (N2: fcntl, termios, resource, pwd, grp, ptys)

With kernel descriptors (the default on Linux) `fcntl`, `termios`, `resource`, `pwd` and `grp` are real, and `os` gains
`openpty`, `ttyname`, `posix_openpt`, `grantpt`, `unlockpt` and `ptsname`. The classes are `PosixFcntlModule`
(`fcntl`, `ioctl`, `flock`, `lockf`), `PosixTermiosModule`, `PosixResourceModule`, `PosixAccounts` (`pwd` and `grp`),
`PosixOsTty` (the `os` functions, installed by the last line of `PosixOsProc.install`), and the helpers `PosixLibcConsts`
(the integer constants, generated by `tools/gen_posix_tables.py --consts fcntl|termios|resource` from the reference
CPython: 79 names for `fcntl`, 234 for `termios`, 19 for `resource` plus `RLIM_INFINITY` and, on 3.15,
`RLIM_SAVED_CUR`/`RLIM_SAVED_MAX`) and `PosixArgs` (argument converters shared by these modules). None is initialised on
Windows, where `import fcntl`, `termios`, `resource`, `pwd` and `grp` raise `ModuleNotFoundError` and `os.openpty` does not
exist (`tests/conformance/os_platform.py`, `tests/test_import_runtime.py::test_windows_never_loads_posix_ffm`). The plan,
the measurements and the per-ticket results are in `work/n2_plan.md`, `work/n2/` and `HANDOFF.md`. The surfaces match the
reference interpreters (uv's CPython 3.13, 3.14, 3.15), not a distribution build; the lane-dependent texts and values
(`RLIM_INFINITY` as `-1` on 3.13/3.14 and `2**64 - 1` on 3.15, the buffer-length limits and wrong-type texts of
`fcntl`/`ioctl`, the 3.15 `DeprecationWarning`s) are selected with `LangVersion`. Warnings that Java code raises go
through the Python `warnings` module (`WarningsModule`), so `warnings.catch_warnings(record=True)` sees them on all three
lanes; the Java-side copies of `_defaultaction`, `_onceregistry` and the filters version are still not shared with the
Python module (open item).

**Buffers.** A buffer argument of `fcntl.fcntl` or `fcntl.ioctl` is copied into zero-filled native memory of
`max(len, 1024)` bytes plus 8 guard bytes, and exactly `len` bytes are read back: the kernel never sees heap memory and
may write a whole struct, so a short Python buffer cannot be overrun. `ioctl` with a writable buffer and
`mutate_flag` true writes the result back into the object, for any length; only `bytearray`, `array.array` and a
`memoryview` over a `bytearray` take that path. A writable `memoryview` over an `array` or an `mmap` was observed to
return `bytes` instead; the dispatch sends any memoryview that is not read-only down the write-back path, so the likely
cause is that pyJVM exposes those views as read-only (not separately measured or verified; since Q1 T3 a view of an `array` is writable, and `ioctl` was not re-checked with one). The 8 guard bytes also reproduce the 3.14+ overflow check
(`SystemError` on 3.14, "Possible stack corruption" on 3.15, only for buffers up to 1024 bytes): a NUL at `buf[len]` and a
sentinel after it, not CPython's own sentinel value, which is not observable. Where the plan and CPython differed, the
implementation follows the measured CPython: the integer third argument of `ioctl` is range-checked (unlike
`fcntl.fcntl`'s, which is truncated to 32 bits), the `ioctl` request is a 32-bit mask on every lane, and `lockf` maps
`cmd` as CPython's C code does (exactly `LOCK_UN`; otherwise any `LOCK_SH` bit; otherwise any `LOCK_EX` bit; so
`LOCK_UN | LOCK_NB` is a `ValueError` and `LOCK_SH | 64` is accepted). A descriptor created by an `ioctl` request is not
adopted (rare; no request is special-cased).

**Lock waits (owner decision Q3, 2026-11-25).** `flock` without `LOCK_NB`, `F_SETLKW` and `F_OFD_SETLKW` through
`fcntl.fcntl`, and blocking `lockf` go through one function, `PosixFcntlModule.lockWait`. On the main thread, with
`_signal` imported, the wait is *polled*: the non-waiting command (`LOCK_NB`, `F_SETLK`, `F_OFD_SETLK`) is retried with
the back-off `PosixProc.await` uses (1 ms doubling to 50 ms), running pending Python handlers between tries. Handlers and
Ctrl-C therefore run at most about 50 ms late, and a handler that raises propagates without the lock being taken. A
polled wait loses what the kernel's queue gives: it is not FIFO (a later waiter can overtake an earlier one), the
kernel's `EDEADLK` detection does not apply (a deadlock waits forever instead of failing), and the lock can be acquired
up to 50 ms after it was released. Off the main thread, or before `_signal` is imported, a lock wait is one blocking
call, as in CPython. `tests/test_posix_libc.py::test_fcntl_lock_waits` covers the handler, the raising handler and a
waiter on another thread.

**Other blocking calls are not sliced.** `tcdrain`, `tcsendbreak`, `tcflow`, `tcsetattr` with `TCSADRAIN`/`TCSAFLUSH`
and any `ioctl` are one libc call. A Python signal handler does not run while the main thread is inside one of them. On
`EINTR` the pending handlers run and the call is retried (PEP 475); this is also done by `termios`, where CPython raises
`termios.error(4)` instead. The blocking behaviour of `tcdrain`, `tcsendbreak` and `tcsetattr(TCSADRAIN)` with output
still pending was never measured (only the no-pending-output case, which returns at once).

**Record locks and the JDK.** POSIX record locks (`lockf`, `F_SETLK`, `F_SETLKW`) belong to the process and are dropped
when *any* descriptor of that file is closed in the process. Under pyJVM that includes opens and closes the JDK makes on
its own (java.nio path operations, the importer reading a source file), so a lock on a file the runtime also touches can
disappear. `flock` and OFD locks (`F_OFD_*`) belong to the open file description and are unaffected. There is no guard
(CPython semantics); likewise Python can change the flags of a JVM-owned descriptor by number. `F_DUPFD` and
`F_DUPFD_CLOEXEC` with an integer argument create a descriptor, which is adopted (`PosixFds.adopt`) and closed through
`PosixFds.close`; `F_DUPFD`'s result is inheritable because Python asked for it.

**`resource` reports the JVM's limits.** `getrlimit`, `setrlimit`, `prlimit` and `getrusage` work on the JVM process.
HotSpot has already raised the soft `RLIMIT_NOFILE` to the hard limit before Python code runs (N1 gap 1.6 b), so
`getrlimit(RLIMIT_NOFILE)` reports `soft == hard` where CPython reports the launcher's soft limit. Lowering `RLIMIT_AS`,
`RLIMIT_DATA`, `RLIMIT_NPROC`, `RLIMIT_CPU`, `RLIMIT_FSIZE` or `RLIMIT_NOFILE` inside a JVM can stop the JVM itself
(allocation, thread creation, class loading). How HotSpot reacts to those limits was deliberately not measured (the one
exception is CPython's `test_fsize_*` tests below, which lower the soft `RLIMIT_FSIZE`, each in a fresh JVM; every JVM
survived), nothing was measured as root
(where the "not allowed" error cases would succeed), and there is no guard. Limits are read as unsigned (`rlim_t`): only
infinity is negative on 3.13/3.14. `-1` given to a setter means infinity on every lane (3.15 warns); `EPERM` is a
`ValueError` from `setrlimit` but a `PermissionError` from `prlimit`.

**`pwd` and `grp` go through libc**, so NSS sources are honoured (`getpwuid_r`, `getpwnam_r`, `getgrgid_r`,
`getgrnam_r`, buffer doubled on `ERANGE` up to 64 MiB then `MemoryError`; no Java parser of `/etc/passwd`). The
enumerations `getpwall`/`getgrall` use `set*ent`/`get*ent`/`end*ent` under one lock (`PosixAccounts.ENT_LOCK`, shared by
both databases) with every string copied inside it, and `end*ent` in a `finally`. Strings are decoded as UTF-8 with
`surrogateescape`; a NULL `pw_passwd`, `pw_gecos`, `pw_dir`, `pw_shell` or `gr_passwd` is `None`. Only the NSS sources
`files systemd` were exercised (JVM probe: 28 passwd and 56 group entries, equal to `getent`, from two threads); LDAP,
sssd and NIS, and entries that are not valid UTF-8, were not. An NSS module that misbehaves inside a JVM would show up as
a crash, not an exception.

**Pseudo-terminals.** `os.openpty()` is deliberately not libc `openpty`: it is `posix_openpt(O_RDWR | O_NOCTTY |
O_CLOEXEC)`, `grantpt`, `unlockpt`, `ptsname_r` and an `open` of the slave with `O_NOCTTY` and `O_CLOEXEC`, so both
descriptors are close-on-exec atomically and a JVM that is a session leader never acquires the pty as its controlling
terminal (which would later send the JVM `SIGHUP` when the master closes). Measured: `/proc/self/stat` `tty_nr` stays 0
throughout (JVM probe, and `test_openpty_never_gives_the_session_leader_a_controlling_terminal`). Both descriptors are
adopted. A failing slave open reports the slave path as the `OSError` filename where CPython's has none. Nothing stops a
program from calling `termios` on the JVM's own terminal: `tcsetattr` on descriptor 0 changes the user's terminal and
stops the JVM with `SIGTTOU` from a background process group, as it would CPython.

**`termios`.** `termios.error` is one class per module object with base `Exception` (not an `OSError`), raised with
`args == (errno, strerror)` and no `errno` attribute. `tcgetattr` returns CPython's list (the `cc` items are
one-byte `bytes`, except `VMIN` and `VTIME` which are ints when `ICANON` is off); `tcsetattr` reads the current state
with `tcgetattr` first (so a pipe gives `error(25)` before any attribute is looked at), accepts the list `tcgetattr`
returned, and sets the speeds with `cfsetispeed`/`cfsetospeed`. `tcgetwinsize`/`tcsetwinsize` use their own `ioctl`
handle; `tcsetwinsize` keeps the pixel fields. `tty`, `pty` (its `openpty`), `getpass` and `_pyrepl.fancy_termios`
import (`tests/test_posix_libc.py` imports them and looks at `getpass.unix_getpass` without calling it).
`_pyrepl.unix_console` no longer stops at `termios`; in the regenerated `STDLIB_STATUS.md` it stopped at `_ctypes` (3.13; `_ctypes` exists since N6, see
"ctypes (N6: PyPy's `_ctypes` over `_pyjvm_rawffi` and libffi)" below) and `unicodedata` (3.15).

**Descriptor arguments.** `fcntl` and `termios` (and `os.grantpt`/`unlockpt`/`ptsname`) accept an int, a bool or an
object with `fileno()` (`PosixArgs.fd`, CPython's `PyObject_AsFileDescriptor`); a bool warns
`RuntimeWarning: bool is used as a file descriptor`. `SelectModule.fdOf` is shared with `select` and was not given the
warning (a recorded gap, not exercised by a test). `os.ttyname` and `os.posix_openpt` take a plain C int.

**Absent.** `os.login_tty`, `forkpty`, `tcgetpgrp`, `tcsetpgrp`, `ctermid`, `getlogin`, `getgroups`, `getgrouplist` and
`setsid` stay absent (owner decision Q1; `login_tty` and `forkpty` need `fork`), so `pty.fork` and `pty.spawn` fail with
`AttributeError`. `os.chown`, `setreuid`, `setregid` and `setgroups` are also absent (outside N2). `PosixStructSeq` (the
factory for `pwd.struct_passwd`, `grp.struct_group`, `resource.struct_rusage` and `os.waitid_result`) accepts
construction from a sequence, pickling and copying, but has no `__replace__`, and the class is sealed, so assigning a
class attribute (`pwd.struct_passwd.x = 1`) raises `TypeError` where CPython allows it.

**`PYJVM_POSIX_FDS=nio` (removed).** N0 ticket 14 removed the switch and with it the `StubModules` shells of `fcntl`,
`resource`, `pwd`, `grp` and `_posixsubprocess`; `termios` and the `os` pty functions are always present on POSIX. The
`_socket` shell, the last one in `StubModules` and the only one that returned made-up values (`gethostname()` was
`"localhost"`, the default-timeout functions did nothing), went in N3 ticket 2, together with `StubModules.java`.

**Standard-library paths that changed.** With the real modules present, stdlib code that probes for them now takes its
real path instead of a fallback: `getpass` has `unix_getpass` (termios) rather than only `fallback_getpass`;
`tty.setraw`/`setcbreak` change the mode of the descriptor they are given; `os.path.expanduser("~user")`,
`pathlib.Path.owner()`/`group()` and `getpass.getuser()` resolve accounts through `pwd`/`grp` (case `pwd_grp_basic`,
equal to CPython); `subprocess`'s pipe-size tests no longer skip for want of `fcntl` (they now stop at
`sys.executable`, `work/n2/cpython_tests.md`). The conformance cases'
pass/fail sets against `work/n2/baseline.md` are recorded with the final gates in `HANDOFF.md`.

**CPython's own tests** (`work/n2/cpython_tests.md`, 3.15 lane, Linux, no controlling terminal). Identical to CPython:
`test_pwd` 3/3, `test_grp` 3/3, `test_openpty` 1/1, `test_tty` 4/4, `test_termios` 21/21, `test_ioctl` 4/4 (its
`IoctlTestsTty` class skips on both for lack of `/dev/tty`), `test_posixpath` expanduser 5/5, and `test_resource` 7/7
plus the five `test_fsize_*` tests, each in a fresh JVM, all passing with no JVM dying. Differing: `test_fcntl` 7 ok / 2
FAIL / 2 ERROR / 3 skipped (CPython 11/0/0/3), `test_pty` 3 ok / 3 ERROR of 6, `test_getpass` 46 ok / 4 ERROR of 50,
and the selected `test_subprocess`, `test_pathlib`, `test_shutil`, `test_os` and `test_tarfile` tests. No difference
traced to the N2 modules: fixed here 0, blocked by `fork` 5, by `sys.executable` 6, by N3 1 (`socket.socketpair`), unsafe
and not run 2, and 68 out of scope because of core gaps, mainly `memoryview.cast('i')` indexing past element 0, class-level
`mock.patch` decorators, `MagicMock` magic-method `delattr`, `copy.copy` of a `__slots__` class (`tarfile.TarInfo`),
and `os.DirEntry.is_junction` missing (which breaks `os.walk`, so `shutil.rmtree` on 3.15). `test_no_leaking` now reaches
`EMFILE` and fails only when it starts `sys.executable`. `test_resource`'s two `*_refcount` tests lower **hard** limits
(`RLIMIT_CPU` to 10^6 s, `RLIMIT_AS` to `2**64 - 2`) of the process that runs them and were not run under pyJVM; the same
objects passed to `resource.prlimit` on a `sleep 30` child give identical results on CPython and pyJVM.

**Speed** (3.15, warm, three rounds alternating, microseconds per call, CPython / pyJVM): `fcntl.fcntl(fd, F_GETFD)`
0.27 / 1.75, `pwd.getpwuid(os.getuid())` 6.8 / 16.0, `pwd.getpwall()` (28 entries) 256 / 278, `termios.tcgetattr(slave)`
0.60 / 1.20, `resource.getrlimit(RLIMIT_NOFILE)` 0.33 / 1.47; none is more than 10x. Most of the gap of the one-line calls
is the cost of the benchmark's Python `lambda` in pyJVM (1.4 us for an empty one against 0.02 us), not the FFM downcall.
Not done: `getrlimit` and `tcgetattr` open an `Arena.ofConfined()` per call and `PosixFcntlModule`'s `retry(() -> ...)`
allocates a lambda per call; neither matters at these speeds.

**For anyone writing tests that use these modules** (`work/n2_plan.md` 2.3): never call a `termios`/`TIOC*` function on
descriptors 0-2, `/dev/tty` or any terminal the script did not create with `os.openpty()`; never open a terminal without
`O_NOCTTY`; run pty scripts under `timeout`, in their own session, with stdin from `/dev/null`; a pty moves data
asynchronously, so `select` before reading and never read an echo after a flush (a draft case hung on exactly that). Never
lower a hard limit; inside a JVM the only soft limits to touch are `RLIMIT_NOFILE` minus one (restored in a `finally`) and
`RLIMIT_CORE`; lower limits for real only with `resource.prlimit` on your own `sleep 30` child; never run as root;
`test_subprocess.test_preexec_fork_failure` (soft `RLIMIT_NPROC` 0) is never run under pyJVM. Test hooks: the system
properties `pyjvm.test.pwbuf` (first `pwd`/`grp` buffer size) and `pyjvm.test.ptsbuf` (first pty name buffer size).

**Obligations for N6.** N6 `_curses` can test under a pty with `os.openpty` and `termios` and must open any terminal
with `O_NOCTTY`. (The obligations N2 placed on N3 were met: `_socket`'s own descriptor arguments are plain C ints, buffers
are native memory, main-thread waits use N0 D5's slicing, every descriptor is adopted; see "Sockets (N3)".)

### Sockets (N3: POSIX `_socket`)

`_socket` on POSIX is real (N3; plan `work/n3_plan.md`, measurements `work/n3/measure/`, reports in `work/n3/`). The
`StubModules` shell that returned made-up values (`gethostname()` was `"localhost"`, the default-timeout functions did
nothing) was removed in N3 ticket 2, and `StubModules.java` with it: it held nothing else.

**Classes** (POSIX only, never initialised on Windows; `tests/test_import_runtime.py::test_windows_never_loads_posix_ffm`
lists them): `PosixSocketConsts` (generated constant table: 353 / 364 / 394 integer names on 3.13 / 3.14 / 3.15, lane-gated),
`SocketCommon` (OS-independent helpers: timeout parsing with the per-lane texts, the `timed out` error), `PosixSockets` (FFM
handles, raw wrappers that return the result or `-errno`, the wait primitive `waitFd`), `PosixSocketModule` (the module, the
`_socket.socket` type, creation, `fileno=`, `close`/`detach`/`dup`/`socketpair`, timeouts, the call rule, the finalizer),
`PosixSockAddr` (address <-> `sockaddr`, `inet_aton/ntoa/pton/ntop`, byte-order functions), `PosixSocketIo` (`bind`, `listen`,
`_accept`, `connect`, `connect_ex`, `getsockname`, `getpeername`, `send*`, `recv*`, `shutdown`), `PosixSocketOpts`
(`getsockopt`, `setsockopt`), `PosixSocketMsg` (`sendmsg`, `recvmsg`, `recvmsg_into`, `CMSG_LEN`, `CMSG_SPACE`), `PosixNetDb`
(`gethostname`, `sethostname`, `getservby*`, `getprotobyname`, `if_nameindex` and friends) and `PosixResolver` (`getaddrinfo`,
`getnameinfo`, `gethostbyname`, `gethostbyname_ex`, `gethostbyaddr`). N3 also added `os.sendfile` to `PosixOsFds` (Linux
signature, `EINTR` retried through `dispatchPending`), so `socket.sendfile` takes the native path. No `Windows*` file was
edited and Windows code does not use `SocketCommon`.

**A socket is a kernel descriptor.** `fileno()` is the kernel's number and there is no Java-side socket table, so
`select`/`poll`/`epoll` (N0), `os.read`/`os.write`/`os.set_blocking`/`os.dup`, `fcntl` (N2), `subprocess` redirection and
`pass_fds` (N1) and `signal.set_wakeup_fd` work on sockets with no further code. `selectors.DefaultSelector` is
`EpollSelector` and asyncio's loop on Linux is `_UnixSelectorEventLoop` (cases `selectors_basic`, `asyncio_tcp_echo`,
`asyncio_run_timers`, `asyncio_subprocess_pipes`). The FFM conventions above apply (errno captured per call, no heap pointer
reaches the kernel, per-thread scratch buffers, payloads over 1 MiB through `malloc`).

**Families.** `AF_INET`, `AF_INET6` and `AF_UNIX` (path names and the Linux abstract namespace) work for `bind`, `connect`,
`sendto`, `sendmsg` and address results. Socket types are whatever the kernel accepts (`SOCK_STREAM`, `SOCK_DGRAM`, `SOCK_SEQPACKET`,
UDP-Lite and SCTP streams ran in `test_socket`). A socket of another family can be created and used with `send`/`recv` and options,
but `bind`/`connect`/`sendto` raise `OSError("<caller>(): bad family")`. All constants of the reference build are present so that
`socket.py`'s enums match, but the families behind them are unsupported: CAN, TIPC, NETLINK, PACKET, ALG (also no `sendmsg_afalg`),
VSOCK, RDS, Bluetooth. Absent names: `_socket.CAPI`, `sendmsg_afalg`, `share`/`fromshare` (Windows only in CPython too). Out of
scope because the pieces do not exist: `ssl` (`_ssl` is the next blocker for `http.client.HTTPSConnection` and asyncio TLS),
`os.fork` (so `socketserver.Forking*`), `multiprocessing`.

**Blocking, timeouts and signals** (N0 D5 applied to sockets). The descriptor is `O_NONBLOCK` whenever the socket has a timeout,
as in CPython. On the main thread, once `_signal` is imported, a blocking call first waits for readiness in 50 ms `poll` slices
that run pending Python signal handlers, and a timeout socket waits in the same slices up to its deadline; `EINTR` is retried
after the handlers (PEP 475). Limits, by design (plan 1.5):
- signal latency on the main thread is up to about 50 ms; the idle cost of a main-thread blocking `recv` was measured at 0.2-0.3%
  of one CPU (`work/n3/perf.md`; the limit set was 2%);
- a blocking `connect` (no timeout) is one `connect(2)`: no handler runs until it returns, and a raising handler cannot end it
  early (CPython's can). On loopback it returns at once; to a silent host the kernel takes about two minutes. `create_connection`
  with a timeout and asyncio are not affected;
- `send` on a blocking stream socket is one `send(2)` after the pre-wait, so a large send to a stalled peer is not interruptible;
  `sendall` is a loop and stays interruptible;
- two blocking accepters racing for one pending connection on the main thread can leave the loser inside `accept(2)`;
- `getaddrinfo`, `getnameinfo` and `gethostby*` are one libc call each: handlers wait for as long as libc takes; there is no
  resolver cache and no timeout around them;
- off the main thread, or before `_signal` is imported, blocking calls are plain blocking calls and a timeout socket polls once
  with the full time left; a handler for a signal that arrives during `Thread.join` runs at the main thread's next check;
- closing a socket does not wake a thread blocked in `accept`/`recv` on it (Linux; CPython is the same); `shutdown(SHUT_RDWR)` does;
- `MSG_DONTWAIT` on a socket that has a timeout raises `TimeoutError` after the timeout, not at once;
- not measured, planned for U6: packet loss and multi-homed address selection; the `herror` path (`gethostby*` failures) is untested.
A caller's `MSG_DONTWAIT` on a blocking socket raises `BlockingIOError` at once, but only when no data is waiting. `MSG_NOSIGNAL` is added invisibly to every send,
so the JVM never receives `SIGPIPE`; `send` to a closed peer raises `BrokenPipeError`.

**Lifetime (late close).** A socket dropped without `close()` is closed by a `Cleaner` (a daemon thread), later than CPython closes
it, and only if the descriptor's generation (`PosixFds.gen`) is unchanged, so a stale socket never closes a reused number. pyJVM
does not emit `ResourceWarning: unclosed <socket ...>`. Consequences: a peer sees EOF late, a listening port stays bound until a
collection, and a dropped `http.client.HTTPResponse` leaves a keep-alive server waiting in `recv` (two `test_httpservers` tests
hang for this reason); code must close its sockets (`gc.collect()` runs the pending closes). Every descriptor a socket call
creates (`socket`, `socketpair`, `accept4`, `dup`, descriptors received through `SCM_RIGHTS`) is adopted. All are
close-on-exec (`SOCK_CLOEXEC`, `accept4`), so `subprocess` children do not inherit sockets unless Python passes them (`pass_fds`,
`stdin=sock`, `os.set_inheritable`). One CPython-compatible exception: descriptors **received** through `SCM_RIGHTS` are inheritable
(`recvmsg` does not add `MSG_CMSG_CLOEXEC`). `socket.close(n)`, `dup(n)` and `socket(fileno=n)` act on any number, JVM-owned ones
included, as `os.close` does.

**`AF_UNIX` and the emulated working directory.** The JVM cannot `chdir`. When `os.chdir` has set the emulated directory
(`PosixModule.cwd`), a relative `AF_UNIX` path is joined to it by string before the system call. After the first `os.chdir`, the
107-byte path limit applies to the joined absolute path, and `getsockname()`, `getpeername()` and `recvfrom()` report that
absolute path where CPython reports the relative one. Before the first `os.chdir` nothing differs.

**Names.** `getaddrinfo`, `getnameinfo`, `gethostbyname*`, `gethostbyaddr`, `getservby*`, `getprotobyname`, `if_*` and `gethostname`
call libc, so NSS, `/etc/hosts`, `/etc/services` and `/etc/protocols` are the host's. `gethostname()` returns the real host name
(the fake `"localhost"` is gone), `sethostname` is real. `inet_aton`/`inet_pton`/`inet_ntop` call libc (glibc's exact parsing);
`inet_ntoa` and the byte-order functions are Java. Gaps: pyJVM has no `unicodedata`, so no `idna` codec: a non-ASCII host name
gives `TypeError: encoding of hostname failed` where CPython resolves it or raises a `gaierror`, and `http.client`'s `set_tunnel`
fails with `LookupError: unknown encoding: idna`. pyJVM has no `os.uname` on POSIX, so `platform.release()` is `''`. Only this
host was measured: glibc 2.39, `files dns` name service, IPv6 loopback enabled, no vcan interface. Not measured at all: a
real resolver failure (no DNS query was ever made by a case or a pytest), root-only behaviour, path MTU, a blackholed `connect`,
`SO_LINGER` resets, urgent data.

**Standard-library paths that changed.** With a real `_socket`, stdlib code that probed for it and fell back on `OSError` takes
its real path. The cases and pytests show these paths working against loopback and `AF_UNIX` peers: the epoll selector loop and its
self-pipe, `socketserver`, `http.server`, `http.client`, `urllib.request`, `logging.handlers.SocketHandler`/`DatagramHandler`,
`socket.socketpair`, `makefile` and `sendfile` (`socketserver_http_loopback`, `asyncio_tcp_echo`, `tests/test_posix_socket_servers.py`,
`tests/test_posix_asyncio.py`). `socket.gethostname()` is the real name (pinned against `/proc/sys/kernel/hostname`). `multiprocessing.reduction.HAVE_SEND_HANDLE`
is now true (it is `hasattr(socket, 'CMSG_LEN')` and `sendmsg`, not an `except OSError` fallback), so `reduction.DupFd` takes the
`resource_sharer` path, which is untested; `multiprocessing.popen_forkserver` still does not import (`_multiprocessing`). Cases whose
behaviour differs from the N0 baseline at the final gate are listed, with their cause, in HANDOFF (the N3 ticket 15 entry).

**CPython's own tests** (3.15 lane, Linux; name lookups only inside these runs, never the `network` resource; every run went
through a wrapper that sets `test.support.use_resources`).
- `test_socket` (749 run plus 1 deselected, `test_sethostname`; the loader lists 751, see the totals row of
  `work/n3/cpython_test_socket.md`): CPython 678 passed / 0 failed / 0 errors / 71 skipped; pyJVM
  **663 / 5 / 10 / 71**. 16 tests differ and each is labelled: out of scope, family: 10 (CAN 2, ALG 7, VSOCK 1); core GC timing
  (no `ResourceWarning`, no reference-count deallocation) 3; `TestLazyImport` (`cpython_only`) 1; `test_socket_type` (no
  "immutable but subclassable" type flag) 1; `testUnencodableAddr` (`os.unlink` of a surrogateescape path) 1. The 52
  `ThreadableTest` classes (532 tests) pass only because ticket 12 gave builtin callables a `__call__`; before, all of them hung.
- `test_selectors`: 76 passed / 0 / 0 / 41 skipped (+4 deselected) on both interpreters; `test_above_fd_setsize` ran alone in a fresh JVM (2 ok,
  2 skipped, no hang). `test_asyncio` (`work/n3/cpython_test_asyncio.md`; `test_selector_events`, `test_sock_lowlevel`,
  `test_streams`, `test_server`, `test_buffered_proto`, `test_sendfile`, `test_base_events`, `test_unix_events`, `test_events`
  without 8 names (22 tests) that bind a wildcard address): **194 tests differ** from CPython, all labelled: out of scope with
  reason 106 (45 of them are all of `test_sock_lowlevel`, which does not import because the compiler rejects `yield`/`await` in an
  augmented assignment; 16 need `co_flags`), ssl 46, `sys.executable` 26, GC timing 6, fork 5, family 4, multiprocessing 1.
  No N3 socket defect was found behind any label.
- Servers (`work/n3/cpython_test_servers.md`): `test_socketserver` 22 ok of 28 (6 skipped: fork); `test_httpservers` 83 ok of 103
  (10 errors, 8 skipped, 2 hang and were deselected); `test_httplib` 115 ok of 150 (23 errors, 12 skipped). The 56 differences are
  labelled: fork 6, ssl 15, `sys.executable` 1, no `idna` 18, core defects 14, GC timing 2. None lies inside the ten N3 classes.

**Speed** (`work/n3/perf.md`, 3.15, warm, median of three rounds, other JVM runs were active; pyJVM against CPython): 20 000
`socketpair` round trips 1.6x; 64 MiB over loopback TCP 5.7x; 2 000 connect/accept/close 2.9x; 200 `http.client` GETs 8.8x; 5 000
numeric `getaddrinfo` 7.7x warm (the C call alone 1.7x; the rest is `socket.py`'s enum conversion, core enum speed); **2 000
asyncio stream echo round trips 22-28x** (about 0.7 ms against 28 us a round trip, flat after warm-up, on the epoll path; not
profiled). The echo ratio is above the 10x line set for the ticket; it was reported, not fixed.

**Core defects found while testing sockets and not fixed.** None is in the socket classes. They are planned for a separate core
phase, C1 (`work/c1_plan.md`): a class with two builtin exception bases gets a misordered MRO (`issubclass(Foo, LookupError)` is
false); `type(int).__name__` is `'PyBuiltinType'` and there is no immutable-but-subclassable type flag; no general `__buffer__`
protocol; `class S(staticmethod)` construction; unconsumed class keywords are not rejected; metaclass error texts;
`type(f.__call__)` is not `method-wrapper`; a subclass that overrides only `__reduce__` is ignored by the socket pickling; the 3.13
timeout error names `'Decimal'` (CPython `'decimal.Decimal'`); `co_flags` is always 0 (`iscoroutinefunction` is false, so `mock`
makes a `MagicMock`); `delattr` ignores a class `__delattr__`; `bytes()` ignores `__bytes__`; `os.mkfifo` is absent; the
compiler rejects `yield`/`await` inside an augmented assignment; `os.mkdir`/`os.unlink`/`listdir` with surrogateescape names
(Java "Malformed input" or U+FFFD); an `Exception` subclass `__init__` looked up through the class (breaks
`http.client.LineTooLong`); `bytes += array.array`; a `dict` subclass `__missing__` skipped through a bound `__getitem__` (breaks
`urllib.parse.quote`); in `class B(int, Enum)` many dunders (`__eq__`, `__repr__`, `__add__`, ...) still resolve to the enum before
`int`; bound methods of generators report the wrong type; `WarningsModule` raises `RuntimeError` when the stacklevel lands on a
native frame; no `os.uname`; no `unicodedata`. Core fixes that N3 itself needed (each a lead-approved commit with a case that
failed before): `__call__` on builtin callables and metaclass class creation (`callable_dunder_call`), `_thread.exit`
(`thread_exit`), a user exception class that reuses a builtin exception's name no longer rewires the builtin
(`exception_builtin_name_shadow`), `PyFrameSupport.globalsOf` for native frames (`frame_globals_native`), `hash` of `IntEnum`
members, bound methods of generators, and `IoText.writeText`'s read-ahead (`io_text_rw`).

**For anyone writing tests that use sockets** (`work/n3_plan.md` 2.3): loopback (`127.0.0.1`, `::1`) and `AF_UNIX` in a
`tempfile.mkdtemp` directory only, and nothing else is connected to, sent to or listened on; no DNS from cases, pytests or scratch
scripts (numeric hosts, `localhost` with `AF_INET`, or `AI_NUMERICHOST`); always `bind((host, 0))` and read the port back, never a
literal or privileged port and never a `bool` as a port; no broadcast, multicast, raw, packet or netlink sockets; a timeout of at
most 10 s on every socket that can block, helper threads joined with a timeout; servers in daemon threads, stopped with `shutdown()`
and `server_close()`; every socket and passed descriptor closed; never as root; never `sethostname` with a valid name;
`socket(fileno=)`, `close(n)` and `dup(n)` only on descriptors the script created; every script under `timeout`, in its own session;
`urllib` only with an explicit empty `ProxyHandler`. **SAFETY, CPython's own tests:** `tools/pyjvm_regrtest.py` never sets
`test.support.use_resources`, so every resource counts as enabled, `network` included. The N3 tickets 12-14 therefore ran it under
wrappers that removed `network`, `urlfetch` and `cpu`. The tool itself was not changed; fixing its default is an open owner item,
and CPython runs of earlier phases through it were not checked for network-marked tests.

**Windows.** `_socket` on Windows is still `WindowsSocketModule`, untouched by N3. POSIX is now the richer `_socket`; Windows
still lacks datagram calls and `getaddrinfo`, which arrive when Windows moves onto `SocketCommon` (phase C).

## Windows overlapped I/O (`_overlapped`, `_socket`, asyncio's ProactorEventLoop)

`WindowsIocp` (kernel32) and `WindowsSockets` (ws2_32) are Foreign Function and Memory API layers; every call captures
`GetLastError`/`WSAGetLastError` per call. `_overlapped.Overlapped` objects own calloc'd memory for the OVERLAPPED and
the I/O buffer, because the kernel keeps both until the operation ends and the JVM has no destructor point. A
`Cleaner` frees them when the Python object is collected. CPython raises "still has pending operation at deallocation"
there; pyJVM does not. A pending operation is instead cancelled and its state parked as an orphan, kept until the
operation has ended and, for handles associated with a completion port, until its completion packet has been dequeued
by `GetQueuedCompletionStatus` (the kernel writes the final status of such an operation only then, so `pending` stays
true until a dequeue; this is Windows behaviour, CPython sees it too). Memory is never freed while the kernel owns it.
`ReadFile`/`ReadFileInto`/`WSARecv`/`WSARecvInto` read into native memory; `ReadFileInto` and `WSARecvInto` copy it
into the caller's buffer once, on the first successful `getresult`, so that data is not visible in the buffer earlier.

`RegisterWaitWithQueue` uses `RegisterWaitForSingleObject` with one global upcall stub that only posts the completion
packet. `GetQueuedCompletionStatus(INFINITE)` blocks in native code and cannot be interrupted; Ctrl-C reaches Python
through `signal.set_wakeup_fd` (a socket, as on CPython): the delivered signal writes one byte to it, the
`WSARecv` the loop keeps on its self-pipe completes, and `GetQueuedCompletionStatus` runs the pending Python signal
handlers (a safe point) before returning. `select.select` on Windows runs in 50 ms slices for the same reason.
`_socket` is a minimal stream-socket subset; host names in addresses go through the JVM resolver, and datagram,
`AcceptEx`/`ConnectEx` and `getaddrinfo` are absent (asyncio TCP/UDP servers and clients do not work yet). Since N3 the
POSIX `_socket` is the richer one (see "Sockets (N3)"); Windows still lacks datagrams and `getaddrinfo` until it moves onto
`SocketCommon` (phase C).

## Core semantics (C1)

Phase C1 (branch `c1`, `work/c1_plan.md`) closed gaps in the runtime core that the N3 CPython test runs had shown to be
symptoms of wider defects. Each item below names the ticket, the conformance case that pins it (`tests/conformance/<case>.py`,
compared with the lane's own CPython on 3.13, 3.14 and 3.15 unless stated), and what is not covered. The full per-ticket
record, with gates and review findings, is in `HANDOFF.md` ("C1 ticket N"); every limit listed here is also a "Known gaps"
entry below or in plan section 7. Portable fixes change Windows behaviour too; the Windows gates compared the cases one by one
with the C1 baseline (`work/c1/checkpoint_cc.md`, `checkpoint_ce.md`).

**Attribute hooks (tickets 13, 16; cases `attr_hooks_setattr_delattr`, `attr_hook_getattribute`).**
- A user `__setattr__`, `__delattr__` or `__getattribute__`, defined on an instance's class or on a metaclass, now runs for
  explicit stores, deletes and reads (`obj.x`, `obj.m(...)`, `getattr`, `hasattr`). `object`, `type` and `T.__getattribute__`,
  `object.__setattr__`, `type.__setattr__` and `super().__setattr__` (and the delete forms) give the generic operation without the
  hook, so a hook can call them. `__getattr__` follows an `AttributeError` from the hook.
- The hooks are read through an immutable per-class `PyClass.HookSet`, validated against a global `HOOK_EPOCH` that every
  write of a hook name to any class bumps. A class without hooks pays a field read, a volatile read and a compare.
- Implicit special lookups bypass `__getattribute__`, as in CPython (`len`, operators, `repr`, `format`, `dir`, `with`, `for`,
  `async with`, `await`, descriptors, instantiation). The compiler emits `__py_special_internal` for `async with`, so a module
  that defines that name breaks `async with` in that module.
- `getattr` is a thin wrapper over `getattrRaw`, which keeps the method under the 8000-byte methodsize limit.
- Limits: special lookups still read the instance `__dict__` (`with` finds an `__enter__` stored on the instance);
  `object.__reduce_ex__`, `dir()` and `isinstance` do not read `__class__`, `__reduce__` or `__getstate__` through the hook;
  `object.__setattr__` on a class whose metaclass has a hook is accepted; `__class__` assignment is unsupported.

**Default reduce protocol (ticket 10; case `pickle_default_reduce`).** `ObjectReduce` implements `object.__reduce_ex__`,
`__reduce__` and `__getstate__` as `typeobject.c` and `copyreg` do, protocols 0-5: `copyreg._reconstructor`,
`__newobj__`/`__newobj_ex__`, `__getnewargs__(_ex__)` looked up on the type, `__dict__` and `__slots__` state and the
"cannot pickle 'X' object" refusals. The static types for which copyreg stops at protocols 0 and 1, and the class that owns each
hook for error texts (83 entries), are tables measured from CPython on all three lanes (`E:\pyjvm-work\c1\t10\`, not in the
repository). `copy.copy`/`deepcopy` and `pickle` of plain instances therefore work. Builtin types and functions pickle
(ticket 7, `pickle_builtin_types`; `type(int) is type`, `type_of_builtin_type`). Limits: builtin values have no reduce hooks
(`(5).__reduce_ex__`, `ValueError(1).__reduce__`), so builtin exception instances cannot be pickled or copied; class-bound natives such
as `int.from_bytes` reduce to a bare name and `NativeFunction` has no `__module__`; `range`, `slice` and `enumerate` reduce through
`object`; `pyRepr` has no cycle guard, so a self-referencing list given to an exception or unpickled from a cyclic structure
recurses.

**Exception classes with several builtin bases (ticket 5; case `exception_multi_base_mro`).** Such classes get CPython's C3
`__mro__`, `mro()` and `__bases__` (built once at class creation: `PyClass.fullMro`, `declBases`); `issubclass`, `isinstance`,
`except`, `super()` and `str()` follow it, and instances get an OSError layout wherever OSError stands among the bases. For
`E(ValueError, OSError)` the constructor follows each lane (3.13 and 3.14+ differ). Limits (plan section 7, C1-F8, C1-F9): on 3.13 a
class like `S2(PO, ValueError, OSError)` whose earlier builtin hides a class `__init__` is not matched; an explicit `E(None, None)`
with OSError as a later base prints `(None, None)`; `ValueError.__new__(KeyError)` is not rejected. A builtin type's slots are inherited through
`classMiss`/`instanceMiss` and interned per (type, name) (ticket 8; `object_slots_inherited`, `exception_class_slots`, `class_dict_view`);
non-dunder builtin methods on classes (`hasattr(MyEG, 'derive')`) are not found.

**Code objects (tickets 6, 13b; cases `code_object_flags`, `code_type_dir`).** `co_flags`, `co_argcount`, `co_posonlyargcount`,
`co_kwonlyargcount`, `co_varnames`, `co_nlocals`, `co_freevars` and `co_qualname` come from the function plus scope facts the
compiler emits at definition time. `f.__code__` is cached, `gi_code`/`cr_code` follow the function's current code, every `co_*`
attribute is read-only, and `types.coroutine` works. `dir(types.CodeType)` lists CPython's names per lane (`CodeTypeNames`). Limits:
`code.replace` supports `co_flags=` and no argument at all (every other keyword raises `NotImplementedError`); `co_code`, `co_lines`, `co_positions`
raise `NotImplementedError`; `co_freevars` leaves out a variable that only passes through an inner function; `del code.co_flags`
raises `TypeError`; `types.CodeType.co_name` is not a member descriptor; `dir()` of `FunctionType`, `MethodType` and builtin functions lacks
CPython's dunders; a genexpr's `co_qualname` is `<genexpr>`.

**Buffer protocol (ticket 9; case `buffer_protocol_pep688`).** `BufferProtocol` implements PEP 688 acquire, release, copy and
memoryview for `__buffer__`/`__release_buffer__` written in Python, including subclasses of `bytes`, `bytearray` and `array`, with each
lane's error texts and the per-consumer flags measured from CPython (`work/c1/measure/t9_buffer_flags.py`). `memoryview(m)`, slices
and `cast` share one managed record; the last release runs `__release_buffer__`. `bytes(obj)` calls `__bytes__` first (ticket 4,
`bytes_dunder_bytes`) and `bytes`/`bytearray` + buffer objects concatenate (`bytes_concat_buffer`). Limits: writable targets of
`readinto`, `recv_into` and `struct.pack_into` do not go through `__buffer__`; a view dropped without `release()` never calls
`__release_buffer__` (no refcount timing); a class that defines only `__release_buffer__` is never called; `releaseSelf` does not check its
source; `BytesIO.write` passes flags 0; `join` releases item by item; `codecs.decode` of a buffer and `class X(memoryview)` are not supported;
fetching a bound method from a memoryview (`m.release`) fails.

**POSIX paths, `os.uname`, `os.mkfifo` (tickets 2, 3, 20; cases `os_surrogate_paths`, `os_uname_mkfifo`; they print `nt` on
Windows).** On POSIX, `mkdir`, `rmdir`, `unlink`, `remove`, `rename`, `replace`, `listdir`, `scandir` (`PosixOsPaths`, libc plus
`getdents64`), and `chmod`, `access`, `link`, `symlink`, `readlink`, `utime` (libc `fchmodat`, `faccessat`, `linkat`, `symlink`, `readlink`,
`utimensat`) take bytes and `str` paths with surrogateescape, keep `filename`/`filename2` in their original type, and raise
CPython's errors; `os.uname` (libc `uname`, so `platform.uname()` and `sysconfig.get_platform()` take the real path) and `os.mkfifo` (`mkfifoat`) exist.
Still on `java.nio`: `os.chdir` and `getcwdb` (lossy for non-UTF-8 names), and the Windows implementations of every function
above. Limits: a `dir_fd` other than `None` raises `NotImplementedError` for all of these functions; `os.mknod` is absent; `os.supports_dir_fd`,
`supports_follow_symlinks`, `supports_effective_ids` and `supports_fd` are empty; an int path given to `chmod` or `utime` keeps the old
`TypeError`; the `filename` of an `OSError` raised for a bytes path by a function still on `java.nio` is a `str` (plan section 7). Windows gains
`DirEntry.is_junction()` (not tested on a real junction).

**Names, reprs, descriptors, types (tickets 11, 12, 15, 17, 19; cases `generator_names`, `default_reprs`, `descriptor_subclass_init`,
`class_keywords_rejected`, `type_call_keywords`, `immutable_type_flag`, `method_wrapper_types`, `class_rename`).**
- Generators, coroutines and async generators take their names from the function and accept `__name__`/`__qualname__`
  assignment; default reprs (`DefaultRepr`) follow CPython for functions, generators, builtin functions and methods, `object()` and
  instances (`<module.Qual object at 0x...>`; on Windows CPython's 16-digit upper-case address differs from pyJVM's short `id()`).
- Subclasses of `staticmethod`, `classmethod` and `property` run `__new__`/`__init__`; class keywords that nothing consumes reach
  `object.__init_subclass__` and raise; `type.__call__`, `super().__call__` and `type.__new__` take keywords.
- `PyClass.immutable` makes `setattr`/`delattr` on `_socket.socket` and builtin types raise CPython's "cannot set 'N' attribute of immutable
  type". Only `_socket.socket` and the builtin types carry it; other Java-defined classes (`deque`, `OrderedDict`, `array`, `_thread.lock`)
  accept a rename.
- Bound builtin methods have CPython's types (`method-wrapper`, `wrapper_descriptor`, `method_descriptor`,
  `builtin_function_or_method`; `SlotNames` is generated by `tools/gen_slot_names.py`, which checks 3.13.18, 3.14.10 and 3.15.2), with
  `__self__`, `__name__`, `__qualname__`, `__objclass__`, `__reduce__`; `isinstance(x, types.MethodWrapperType)` is still False.
- `C.__name__` and `C.__qualname__` are writable. `PyClass.name` is the display name; the final `excKey` (the creation name) keys the
  exception tables, copyreg, weakref and AST dispatch, so a rename never changes what `except` catches. A user class created under the
  name `StopIteration`, `GeneratorExit` or `SystemExit` is still treated as the builtin by the exact-name checks.

**Other C1 changes.** `yield` and `await` work inside AugAssign, Raise, Assert, Delete and `with` context expressions (ticket 1,
`generator_suspend_statements`). A dict subclass's bound `__getitem__` runs
`__missing__` (ticket 4, `dict_missing_bound_getitem`). `warnings.warn` stack levels skip native frames, on 3.13 only: on 3.14 and 3.15 `warnings.py`
uses the pure-Python warn, which still sees `<native>` frames (ticket 14, `warnings_native_frame`).

## CJK codecs (N5: `_multibytecodec` and the `_codecs_*` modules)

All 24 CPython CJK codecs work, byte-exact with CPython over the swept domains and cases on 3.13, 3.14 and 3.15 on both OSes (known gaps below): the 17 stateless or hz codecs
(gb2312, gbk, gb18030, hz, big5, cp950, big5hkscs, cp932, euc_jp, euc_jis_2004, euc_jisx0213, shift_jis, shift_jis_2004, shift_jisx0213,
cp949, euc_kr, johab) and the seven ISO-2022 codecs (iso2022_jp, _jp_1, _jp_2, _jp_2004, _jp_3, _jp_ext, iso2022_kr).

**Layers.**
- Engines: `CjkCodec.java` (stateless codecs), `CjkStateful.java` (hz and the dispatch that creates a codec by name), `CjkIso2022.java`
  (a port of `_codecs_iso2022.c`, including the packed 8-byte charset state, escape scanning limit 16, the encoder's charset choice order and
  `iso2022processg2` for the two ISO 8859 G2 sets, which are formulas and not tables).
- `CjkModule.java` (`_cjkcore`) runs the error-handler loop, writes the state back in a `finally` and raises `RuntimeError` for the engine's
  internal error before any handler runs. `decode(name, data, errors, mode, cell)` has a mode argument: 0 non-final, 1 final stateful (a final
  "too few bytes" error is handled once, and what a rewinding handler leaves unread stays pending, as `decoder_feed_buffer` does), 2
  one-shot (`codec.decode`, which keeps looping, as `MultibyteCodec_decode` does).
- Object layer: Python source `cjk/_multibytecodec.py` and `cjk/_codecs_*.py`, run through `CjkSource` (so the `Multibyte*` classes stay
  subclassable, as `encodings.*` need). It follows `multibytecodec.c`: pending bytes, `getstate`/`setstate` checks, reset through the
  engine's `decreset`/`encreset`, StreamReader and StreamWriter loops, the `errors` getset.

**Tables are data.** `runtime/pyjvm315/runtime/cjk/*.bin` are generated from the running CPython by `tools/cjk_gen.py` (one set
serves all three lanes). The ISO-2022 charsets are in one more file, `cjk/iso2022.bin` (270018 bytes: 10 grids, 25 pairs, per-codec
encode maps and designation records), generated by `python tools/cjk_gen.py --iso2022 OUTDIR` (it refuses to write into the shipped
`cjk` directory; copy the one file in by hand). The generator asserts its typed configuration (designations, order, flags) against CPython.
`tools/cjk_tables.parse_iso2022` reads the file back. No mapping is typed into Java, so no method grows with a table (methodsize stays 0
over 8000 bytes).

**The one lane rule: `pairTrunc16` (3.13).** For the JIS X 0213 and big5hkscs pair characters (a base character plus a combining follower),
CPython 3.13 truncates the follower to 16 bits before matching; 3.14 and later never match a follower above U+FFFF. The engines apply
this once, behind `pairTrunc16`, in `CjkIso2022` and in `CjkCodec.Stateless.enc` (euc_jisx0213, euc_jis_2004, shift_jisx0213,
shift_jis_2004, big5hkscs). On 3.13 a follower that truncates to 0 (U+10000) encodes the body alone (through the pairs-only designation in
iso2022_jp_2004/_3) and consumes both characters; big5hkscs has no body-alone fallback. Nothing else in the CJK code is version-gated.

**Checking.** `python tools/cjk_check.py [codec...]` (run under each lane's CPython; needs `javac`) sweeps decode and encode domains
against the Java engine (every 1/2/3-byte decode, gb18030 4-byte, escape-sequence, G2 and single-shift inputs, every code point, pairs and
followers, handler modes) with zero differences for all 24 codecs on three lanes, both OSes. `tests/test_cjk_sweep.py` runs it:
by default only the `iso2022.bin` count check runs; the 25 sweeps are opt-in (`PYJVM_CJK_FULL=1`, marker `cjksweep`; about 4-6 minutes
per lane). Cases: `codecs_cjk_basic`, `codecs_iso2022_basic`, `codecs_iso2022_incremental`, `codecs_iso2022_stream`. CPython's
`test_codecencodings_iso2022` (95 of 95 ids equal CPython's status), `test_multibytecodec` (36 of 36) and the jp/cn/kr/hk/tw modules (all ids)
match on the 3.15 lane (`work/n5/cpython_tests.md`).

**Known gaps.**
- U5: a decoder whose state was forced with `setstate` to a charset outside the codec's designation list makes CPython read past its
  designation array (`_codecs_iso2022.c:535-543`; undefined behaviour). It is not matched and not tested; pyJVM reports an illegal
  one-byte sequence.
- `namereplace` names come from Java's `Character.getName` (`CodecErrors.java`), so they differ from CPython for Hangul syllables
  (`HANGUL SYLLABLES AC00` against `HANGUL SYLLABLE GA`), CJK ideographs (`CJK UNIFIED IDEOGRAPHS 554A` against `CJK UNIFIED IDEOGRAPH-554A`),
  surrogates and private-use characters (CPython falls back to `\uXXXX`) and unassigned code points (pyJVM re-raises). pyJVM has no
  `unicodedata`. This affects every codec, not only CJK; the N5 cases avoid those characters in `namereplace` rows.
- `io.TextIOWrapper` over `iso2022_kr`: `tell()` returns a position, where CPython raises `OverflowError` (its decoder state does not fit
  in 32 bits). Other text-layer behaviour of `TextIOWrapper` over these codecs equals CPython in the cases.
- A sweep that times out under pytest kills `cjk_check.py` only; its java child may run to its end.
- CPython's tests for these codecs ran on the Linux 3.15 lane only, before ticket 6b (nothing was run on 3.13, 3.14 or Windows); iso2022_jp_1 and iso2022_jp_ext have no CPython test classes; `test_codecmaps_*`
  need the network and were never run. `test_codecs` keeps 76 differences that are not CJK (idna, utf_7, `__notes__`, surrogates, locale).
- Minor: `CjkCodec.java` compares the codec name per character in the pair path; `CjkIso2022.bodyCode` would silently drop a body that is
  missing from the pairs-only grid (none is today); the stateless pair sweep has no NUL or D800 followers (`existing_check` and the edge
  rows cover them); the table generator's output-directory guard is an `assert`, so it must not run under `python -O`.

## Native library loader (R2-01)

Native libraries that ship with the runtime (the vendored SQLite and, since N6, the `_ctypes` helper; later extension crates) are found and opened by
one leaf class, `runtime/pyjvm315/runtime/NativeLoader.java` (with `NativeLibCache.java` for archives). Both import only `java.*`: no `PyException`,
`ImportSupport`, `Posix*` or `Windows*`, so a Windows run never loads a `Posix*` class and a Linux run never loads a `Windows*` class, and the
classes compile and run without the Python runtime (the probe in `tests/native/NativeLoaderProbe.java` relies on that). The design, the spikes and
every measurement are in `work/r2_01_plan.md` (design in section 1, notes per ticket in section 8, `work/r2/spike.md`, `work/r2/env.md`, final
gates in `work/r2/checkpoint_final.md`). R2-01 was done without R1-01 (no `ExtensionRegistry`, no `--ext-path`): the loader has no Python-visible
surface and registers no module.

**Contract** (all package-private; system properties and the environment are read at call time):
- `platform()` returns `windows-x86_64`, `linux-x86_64`, `linux-aarch64` or `macos-aarch64` from `os.name` and `os.arch`; any other host is a
  `Failure("unsupported host <os>/<arch>: pyJVM native libraries exist for linux-x86_64, linux-aarch64, macos-aarch64, windows-x86_64")`.
  `fileName(stem)` is `<stem>.dll`, `lib<stem>.so` or `lib<stem>.dylib`.
- `locate(anchor, dir, stem)` resolves `anchor.getResource(dir + "/" + platform() + "/" + fileName(stem))`. Absent: `null` (the caller words its
  own `ImportError`). A `file:` URL naming a regular file (a class tree in a directory): that path, used in place, never copied or hashed. Any
  other URL (a jar): the extraction cache below. `expected(...)` says where `locate` looked, for messages. `open(path)` is
  `SymbolLookup.libraryLookup(path, Arena.global())`. Layout: `<classes>/pyjvm315/runtime/native/<platform>/<fileName>`; inside a jar the same
  entry name. Future extension jars use `META-INF/pyjvm/native/<platform>/` (`locate(anchor, "/META-INF/pyjvm/native", stem)`; nothing uses that
  form yet).
- Every failure is a `NativeLoader.Failure` whose message is complete (path, cause, remedy); the caller wraps it (`_sqlite3: <text>`). A failure is
  never remembered, so the next import tries again; success is remembered per resource URL for the process.
- **The loader never carries the system's reason.** The JDK reports every `dlopen`/`LoadLibrary` failure as `Cannot open library: <path>`
  (measured: missing file, a text file, a library of the other OS, a `noexec` mount, the Windows code-page case), so the text says
  "cannot load <path> (Cannot open library: <path>)" and the cause has to be found by hand.
- **Libraries are never unloaded** (`Arena.global()`; `Arena.ofAuto` or `ofShared` would crash the JVM when a downcall handle or upcall stub
  outlives the unload). On Windows a loaded DLL in the cache therefore cannot be deleted or replaced while any JVM that loaded it runs.

**The extraction cache** (jar mode only; a directory build never uses it).
- Root, in order: (1) `PYJVM_NATIVE_CACHE` when set and not empty, with **no fall-through** (unusable: a `Failure` naming the variable and the
  path; the vendored-SQLite build cache of `tools/vendor_sqlite.py` and the Rust build cache of `tools/native_build.py` share the same root as
  sibling directories `sqlite-*` and `rust-*`); (2) `<user.home>/.cache/pyjvm-native`, on all four platforms; (3) `<java.io.tmpdir>/pyjvm-native-<user>`
  (`user.name` with characters outside `[A-Za-z0-9._-]` replaced by `_`) when (2) cannot be created, written or trusted. `PYJVM_CACHE` (the class
  cache) does not affect it.
- **Silent fallback, measured (ticket 4, umask 002):** with a group-writable `~/.cache/pyjvm-native` (the usual result of umask 002) the home
  root fails the trust rule below and the loader uses `/tmp/pyjvm-native-<user>` without saying so. Only `PYJVM_NATIVE_TRACE=1` shows the path
  actually used. Set `PYJVM_NATIVE_CACHE` for a fixed place.
- Entries: `<root>/extracted/<h>/<fileName>`, `<h>` the first 32 hex digits of the SHA-256 of the library's bytes; the original file name is kept.
  The key is the content only, so a runtime with a different library gets a new entry and can never load an old one, and two runtimes with the
  same library share one file.
- **Verification: no path from the cache reaches `libraryLookup` unless this process has, immediately before, read the whole file and found its size
  and SHA-256 equal to the resource's.** On Linux a truncated library is not an exception but a JVM crash (`SIGBUS` in `ld-linux`, an `hs_err`
  file; measured on a 4096-byte cut), so there is no size-only, mtime-only or "I just wrote it" shortcut; a mismatch is replaced. Because every
  entry is verified, a damaged or foreign file in the cache costs a rewrite, not a crash.
- Writing: bytes go to `.pyjvm-<random>.tmp` (`CREATE_NEW`, mode `0600`) in the entry directory, then `Files.move(..., ATOMIC_MOVE,
  REPLACE_EXISTING)`, then verification again. No lock file. If the move fails (on Windows `AccessDeniedException` when another JVM holds the DLL
  loaded: measured) the temp file is deleted and the target is verified; equal means another process won the race and its file is used, not equal is a
  `Failure("native cache entry <path> is damaged and cannot be replaced ...")`. A file system without atomic rename is a `Failure`, never a
  non-atomic move.
- Permissions (POSIX): directories `0700`, files `0600`. Before an existing root, `extracted` or entry directory is trusted it must be a directory,
  not a symbolic link, owned by `user.name` and not group- or world-writable; this holds for every root. A `PYJVM_NATIVE_CACHE` that fails (not usable, or not trusted) is a
  `Failure("PYJVM_NATIVE_CACHE=<path> cannot be used: <reason>")`, with no fall-through; a failing home root skips to the temp root; a
  failing temp root, `extracted/` or an entry directory is refused with `refusing native cache directory <dir>: <reason>; set PYJVM_NATIVE_CACHE`. A cached file that is not ours or is group-writable is replaced. Windows has no such check (profile and temp
  directories are per user).
- Cleanup, after a miss only (never after a hit), every error ignored: `.pyjvm-*.tmp` files older than a day in the entry directory, and sibling
  directories under `extracted/` named by 32 hex digits and idle for 30 days (a hit refreshes the entry directory's mtime once a day). Links are
  never followed; nothing else is deleted.
- **Accepted residue:** two processes may both write the bytes once (first import after an upgrade); a process may fail one import with a clear
  error when a cleaner removes a 30-day-idle entry between its verification and its `dlopen` (the next import works); the first resolution per
  process hashes the library twice (milliseconds); another process of the same user truncating the file between the hash and `dlopen` is not
  covered (the directory is `0700`, rename never truncates, cleanup deletes whole files).
- **Directory mode is not verified.** A library beside the class files is build output with no reference hash, so only cache loads are
  hash-checked. A damaged library in a class tree can end the JVM with an `hs_err` file on Linux; rebuild the tree. The realistic cause is
  `tools/vendor_sqlite.py install` (`shutil.copyfile`, not atomic) interrupted or racing a starting JVM; making that copy atomic is a follow-up
  outside R2-01 (not done).

**Windows code-page limit.** The JDK cannot open a library whose path has a character outside the system ANSI code page (`sun.jnu.encoding`, `Cp1252`
on the test machine: U+00E9 and U+00FC load, a CJK character or an emoji does not; the JDK message is just `Cannot open library: <path with ?>`). The
loader checks this before the lookup and reports `cannot load <path>: on Windows the JDK cannot open a library whose path has characters outside the
system code page (<charset>); move it to a path without such characters`; a cache root with such a character is skipped (the home root) or refused
(`PYJVM_NATIVE_CACHE`, no fall-through); if every root is unusable the `Failure` is "no usable native cache directory: ...; set PYJVM_NATIVE_CACHE to a
directory without such characters". Linux and macOS have no check (every such path loads). Residue: a Windows user whose profile and temp paths both
fall outside the ANSI code page must set `PYJVM_NATIVE_CACHE` to use a jar-packed runtime, and a class tree under such a path cannot load its bundled
libraries (and can hardly be started at all). Not measured: a machine whose ANSI code page is UTF-8, and 8.3 short names.

**Switches.**
- `PYJVM_NATIVE_CACHE`: the cache root (above; also the build-cache root of the two build tools).
- `PYJVM_NATIVE_TRACE=1`: one stderr line per first resolution, `pyjvm: native library <path> <in-place|extracted|cached>`; a race loser also gets
  `pyjvm: native cache entry <path> not replaced (...)`. Sample lines are in `work/r2/checkpoint_final.md`.
- `PYJVM_REQUIRE_RUST=1`: tests that need the Rust test library fail instead of skipping when cargo is missing. The gate scripts and CI set it.
- `PYJVM_RUST_SOURCE`: a test hook naming another `rust/` workspace for `tools/native_build.py`.

**Native access (JDK 25).** Every launch site passes `--enable-native-access=ALL-UNNAMED` (the ten literal uses were not refactored). Measured:
with the flag stderr is empty; without it the calls work and stderr gets four `WARNING:` lines once per process ("A restricted method in
java.lang.foreign.SymbolLookup has been called", ..., "Use --enable-native-access=ALL-UNNAMED to avoid a warning for callers in this module"); with
`--illegal-native-access=deny` and no flag the JDK throws `IllegalCallerException`, which `open` turns into `Failure("native access is disabled for
pyJVM: run java with --enable-native-access=ALL-UNNAMED, or put 'Enable-Native-Access: ALL-UNNAMED' in the manifest of the application jar")`. The
manifest route is tested: a jar with `Enable-Native-Access: ALL-UNNAMED` run with `java -jar` needs no flag, even under `deny` (the same jar
without the attribute gets the `Failure`). No tool that builds an application jar exists; the recipe is for users who pack one.

**Rust build.** `rust/` is a dependency-free cargo workspace (`pyjvm-testlib`, a test-only `cdylib`, never copied into a runtime); `rust/Cargo.lock`
is committed with `rust/.gitattributes` (`Cargo.lock text eol=lf`). `tools/native_build.py` (`locate`, `build`, `test`) builds a crate with
`cargo build --release --offline --locked` into `<cache root>/rust-<crate>-<key>/` (key: every file under `rust/` except `target/`, the crate, the
profile, `rustc -vV`, `cargo --version`, and the `RUSTFLAGS`-style variables), in a scratch target directory inside the cache root that is
renamed into place; nothing is written in the repository; the timeout is 900 s. cargo is `shutil.which("cargo")`, else `~/.cargo/bin/cargo`
(WSL has it only there). `.gitignore` has `/rust/target/`. No dependencies means no network; the first crate with dependencies (`libffi-sys` for
`_ctypes`) ended that: the owner decided (2026-12-06) to vendor the crates into `rust/vendor/`, committed, so every build stays offline; see "ctypes (N6: PyPy's `_ctypes` over `_pyjvm_rawffi` and libffi)".

**What was and was not exercised.**
- End to end through the Python runtime, two platforms: `windows-x86_64` (Windows 11, Temurin 25.0.5, cargo 1.100.0) and `linux-x86_64` (WSL Ubuntu
  24.04, Temurin 25.0.5.1, cargo 1.100.1): `import _sqlite3` in a directory build and from one jar, the loader and build tests, and the full gates.
- `linux-aarch64` and `macos-aarch64`: only by the Java-level probe in CI (`.github/workflows/native.yml`, job `loader`; the arm and macOS rows are
  informational: a red one is reported and does not block). The Python runtime does not support those hosts (`PosixNative.requireSupportedHost`). Not
  run locally, and the CI probe has not yet run: those two platforms rest on it. Still open (R2-01 plan section 0.3): U2 (a usable `cargo` on the arm
  and macOS images, and arm runner access for this repository) and U3 (that CI passes on this branch at all). macOS is unverified for the extracted copy of an ad-hoc signed `.dylib` (U8) and for any `noexec` location.
- `noexec` cache locations: the JDK message was measured as `Cannot open library: <path>` without the `dlerror` text; no `noexec` mount was available
  to try the loader on.
- Windows machine with a UTF-8 ANSI code page, 8.3 short names, network file systems for the cache, and an `ATOMIC_MOVE`-less file system: not
  tried.

## Extension modules (M1)

Milestone M1 of `NATIVE_EXTENSIONS_PLAN.md`: a Rust extension module, written with the `pyjvm` crate, built with `pyjvm-ext`, imported by a
compiled Python program. Functions only; the limits are at the end of this section. M1 works from a repository checkout (the crates and the
tools are not shipped yet) on `windows-x86_64` and `linux-x86_64`. Design: `work/q2_plan.md` (D1-D10); how it was built and where it departs from
the plan: the "Q2 E1" to "Q2 E6" notes of `HANDOFF.md`.

**Module names and how a module is found (D2).**
- A module is described by `META-INF/pyjvm/extensions/<module>.json` in a jar or a directory. The runtime looks first on the class path, then
  at each entry of `PYJVM_EXT_PATH` (a `File.pathSeparator` list of jars or directories with the same layout). The first hit wins; a second
  hit for the same name elsewhere is ignored (`PYJVM_NATIVE_TRACE=1` prints one line saying so).
- A module name matches `^[A-Za-z_][A-Za-z0-9_]*$`: no dotted names. It may not equal a built-in module's name (`ImportError: extension module
  '<m>' at <url> has the name of a built-in module`).
- Static route: compile with `--ext-path <jar-or-dir>` (repeatable; `os.pathsep` lists allowed). `import fastmath` then compiles to the same
  call as for a built-in module. A name that is both a source module and an extension module is a compile error. Dynamic route (no
  `--ext-path`, or `importlib.import_module`): a finder (`ExtFinder`) on `sys.meta_path`, after `BuiltinImporter` and `FrozenImporter` and before
  `PathFinder`; its spec's `origin` is the descriptor URL. Both routes give one module object per library file. `sys.builtin_module_names`
  lists the built-in Java modules only; `importlib.reload` of an extension is not supported.
- The library is opened on the first import only, through the native library loader above (in place from a directory, through the extraction
  cache from a jar). A failed import is an `ImportError` with `name` set and is not remembered, except that an init that failed is not run
  again in the same process.

**Descriptor and signature strings (D3, D4).**
- The descriptor is one JSON object, schema 0, written by `pyjvm-ext build` from the library's own table: `schema`, `module`, `kind`
  (`"pyjvm"`), `abi` (`"0.1"`), `version`, `doc`, `libraries` (platform tag to `META-INF/pyjvm/native/<tag>/<file>`, never empty), `functions`
  (`name`, `signature`, `doc`, `path`: `direct` or `handle`) and `exceptions` (`name`, `base`, `doc`). An unknown key is an error, and at
  import the runtime compares the descriptor with the library's table and refuses a mismatch. The schema is
  `pyjvm315/ext/schema/descriptor-0.schema.json`; the Python side is `pyjvm315/ext/descriptor.py`.
- A signature is ASCII with no spaces: `(` items `)` `->` result, with a trailing `!` when the function can raise. An item is `/`
  (positional-only before it), `*` (keyword-only after it) or `name:type` with an optional `=default`. Types: `i8 i16 i32 i64 u8 u16 u32 u64
  isize usize f32 f64 bool str bytes`, `vec<T>` for a scalar `T` other than `u8`, `opt<T>`, and `obj` (handle path only); the result is a type
  or `unit`. Defaults: `None`, `True`, `False`, a decimal integer, a float in `repr` form or a JSON string. No `*args` or `**kwargs`.
  Examples: `(a:i64,b:i64)->i64`, `(xs:vec<f64>,*,strict:bool=False)->f64!`, `(data:bytes)->u32`. A bad string is rejected with the offset of the
  first bad character (code points; a character outside the BMP is named `U+1F600`), by `ExtSignature.parse` and by `descriptor.parse_signature`.
- Binding errors (a missing, extra, unknown or repeated argument) use CPython's wording for a Python function with the same parameters
  (`gcd() missing 1 required positional argument: 'b'`). Binding comes first, then conversion left to right.

**ABI 0.1 and its error kinds (D5).** `rust/pyjvm-sys` is the only definition. A module exports one symbol, `pyjvm_ext_init_<module>`; the runtime
loads ABI major 0 with minor up to 1 and refuses another one with `ImportError: extension module '<m>' was built for pyJVM extension ABI <a>.<b>;
this runtime provides 0.1`. An extension raises an error by kind number: 1 BaseException, 2 Exception, 3 TypeError, 4 ValueError, 5 OverflowError,
6 ZeroDivisionError, 7 ArithmeticError, 8 RuntimeError, 9 NotImplementedError, 10 KeyError, 11 IndexError, 12 LookupError, 13 AttributeError,
14 NameError, 15 AssertionError, 16 BufferError, 17 EOFError, 18 ImportError, 19 MemoryError, 20 StopIteration, 21 OSError, 22 FileNotFoundError,
23 FileExistsError, 24 PermissionError, 25 TimeoutError, 26 InterruptedError, 27 IsADirectoryError, 28 NotADirectoryError, 29 BrokenPipeError,
30 ConnectionError, 31 SystemError. `UnicodeDecodeError` and `UnicodeEncodeError` have no kind in 0.1. An unknown kind raises `SystemError:
extension raised unknown exception kind <n>`. A module's own exception classes (`create_exception!`) get ids from 4096 up at import; the class is
created with `__module__` set to the extension's name. `err_set_os` takes kinds 21-30 only. The pending error is per call and thread; the result
rules are: status 0 and nothing pending is success; non-zero with an exception pending raises it; non-zero with none raises `SystemError:
extension function <m>.<f> returned an error without setting an exception`; zero with one pending raises `SystemError: extension function
<m>.<f> returned a result with an exception set`, chained. Handles are valid inside one call only: a stale or foreign handle is `SystemError: stale or foreign pyJVM handle`. An API call on a thread with no extension call bound
records `SystemError: pyJVM extension API called outside an extension call` in a per-thread slot that only the test probe reads, and returns
the error value; it is not raised to the program (`ExtAbi.java`). The runtime catches every
Java exception in an upcall (a Python error stays that error, other ones become a `SystemError` naming the Java class), because an exception
that escapes an upcall ends the JVM.

**Conversions and their errors (D6, D7).** The runtime converts arguments before the call and results after it. `<T>` is the Python type name
of the argument, `<p>` the parameter, `<f>` the function.

| Type | Accepts | Error |
| --- | --- | --- |
| `i8`..`i64`, `isize`, `u8`..`u64`, `usize` | `int` (and `bool`), or an object with `__index__` | `TypeError: '<T>' object cannot be interpreted as an integer`; out of range: `OverflowError: Python int too large to convert to <type>`; negative for an unsigned type: `OverflowError: can't convert negative int to unsigned` |
| `f64`, `f32` | `float`, `int`, `__float__`, then `__index__` (as `PyFloat_AsDouble`) | `TypeError: must be real number, not <T>`; an `int` beyond binary64: `OverflowError: int too large to convert to float`. `f32` narrows as Java `(float)` does, with no error |
| `bool` | `bool` only | `TypeError: <f>() argument '<p>' must be bool, not <T>` |
| `str` | `str` and subclasses | `TypeError: <f>() argument '<p>' must be str, not <T>`; a lone surrogate gives the `UnicodeEncodeError` of `s.encode('utf-8')` |
| `bytes` | any bytes-like object | `TypeError: a bytes-like object is required, not '<T>'` |
| `vec<T>` | any iterable except `str`, `bytes`, `bytearray` | not iterable: `TypeError: '<T>' object is not iterable`; one of the three: `TypeError: <f>() argument '<p>' must be a sequence of numbers, not <T>`; a bad item: the scalar's error type (a TypeError, ValueError or OverflowError, also from a subclass) with the text prefixed `item <i>: ` and the original as `__cause__` |
| `opt<T>` | `None`, or what `T` accepts | as `T` |

Results: integers become `int` (`u64` above `Long.MAX_VALUE` as a big integer), floats `float`, `bool`, `str`, `bytes` (always `bytes`), `vec<T>` a
`list`; `unit` and an absent `opt` become `None`. A `str` result that is not valid UTF-8 raises `SystemError: extension function <m>.<f> returned
invalid UTF-8`; a result buffer with a bad length, capacity, pointer or alignment is a `SystemError` naming the fault. A result of status 0 with no
value is `None` for `obj` and `opt<...>`, and `SystemError: ... returned no value for a result of type <t>` for any other type. The arguments are
copied into a confined arena that lives for the one call. Narrow unsigned parameters (`u8`, `u16`) are passed zero-extended.

**Writing a module (the `pyjvm` crate).** `#[pymodule]`, `#[pyfunction]` with `#[pyjvm(signature = (xs, *, strict = false))]`, `PyResult`,
`PyErr`, `create_exception!(module, Name, Base[, "doc"])` and `m.add` for the module's own exception types; the sample is `tests/ext/fastmath`
and `NATIVE_EXTENSIONS_PLAN.md`. The context token is named `Python<'ctx>` (PyO3's name); the plan's table called it `Py<'ctx>`, which would collide
with the global handle `Py<T>`. A reference parameter cannot carry a named lifetime: `&'static str` and `&'a [u8]` are compile errors, and so is
any lifetime parameter on a `#[pyfunction]`; write `&str` or `&[u8]`. The glue hands the function slices that borrow a per-call local, so no
lifetime can be inferred as `'static`. An `io::Error` becomes an OSError kind (22-30, else 21), through `err_set_os` when it has an OS code and
through `err_set` when it has none; a `ParseIntError` or `ParseFloatError` becomes a ValueError with Rust's text.

**Panics.** The generated glue of a function and of the module init catch a panic and raise `SystemError: extension function <f> panicked`
(`initialization of <m> panicked` for init). That works only when the crate unwinds. With `panic = "abort"` in the extension's Cargo profile the
panic aborts the whole process and nothing is raised. Outside the generated glue, by Rust's own rules (not tested here), a panic in a
thread the extension started unwinds only that thread (`join()` returns `Err`); the process aborts only when a panic reaches an `extern "C"`
frame without being caught, or when a destructor panics while unwinding. ABI 0.1 itself has no panic support; `PanicException` is R2-07 (M2).

**Building and testing with `pyjvm-ext`** (`python -m pyjvm315.ext`, entry point `pyjvm-ext`; run it with the repository on `PYTHONPATH`, and create
projects outside the repository). `new <name>` writes a project; `develop` builds the debug library and lays it out in `.pyjvm-ext/dev`;
`build [--release] [--online]` writes `dist/<name>-<version>.jar` for the host platform only; `build --target <t>` says "cross targets arrive
with R3-02"; `test [--timeout N]` runs each `tests/*.py` of the project and prints `PASS|FAIL <file>`, exit 1 when one fails, 2 on an error.
A cargo failure leaves no jar. Offline (default) builds use the vendored crates under `rust/vendor`; `--online` drops that for crates that have
dependencies of their own. Run the jar with `java --enable-native-access=ALL-UNNAMED -cp <compiled classes><sep><jar> <Main>`; without the flag
the JDK prints a warning when the library is opened.

**Environment variables.**
- `PYJVM_EXT_PATH`: extra places for descriptors and libraries (above).
- `PYJVM_NATIVE_CACHE`: where a jar's library is extracted (see "Native library loader (R2-01)"); also the build-cache root of the repository's own build tools (`pyjvm-ext` uses `PYJVM_BUILD_CACHE`, below).
- `PYJVM_NATIVE_TRACE=1`: one stderr line per first resolution (`extracted`, `cached` or in place), and the duplicate-module line.
- `PYJVM_BUILD_CACHE`: where `pyjvm-ext test` caches the runtime it builds; else `<XDG_CACHE_HOME or ~/.cache>/pyjvm-ext/build/<build key>`.
- `CARGO_TARGET_DIR` is honoured by `pyjvm-ext` and the cargo wrapper `cargo_build`.
- `PYJVM_HOME` and `PYJVM_PYTHON`: the host compiler for Python sources imported at run time (the dynamic route's tests use it).
- Test switches only: `PYJVM_REQUIRE_RUST=1` (a missing cargo fails a test instead of skipping it), `PYJVM_REQUIRE_JSONSCHEMA=1` (the
  descriptor test needs `jsonschema`), `PYJVM_ABIFIX_FAIL_INIT` (makes the test fixture's init fail).

**Not in M1 (D10; each is an honest error, never accepted and ignored).** Handle-path macros, `#[pyclass]` and `#[pymethods]`, containers,
`m.add` of anything but the module's own exception types, `__doc__` and `__text_signature__` attributes (R1-04), `*args` and `**kwargs`,
`Utf8Error` conversion, a `PanicException` type (R2-07), `#[pyjvm(critical)]` (R2-08), cross targets (R3-02), `.pyi` stubs, extension discovery
through `importlib` on `sys.path` and reload (R1-05), shipping the crates to an end user (R3-02, R3-03). A macro use that needs one of them is
a compile error naming the missing piece.

**Known limits and divergences (the HANDOFF notes have the details).** An init that failed is remembered per library file and is not run again in
the process; the module object is reused per library file; the local-handle frame serial is 31 bits and wraps after about 2^31 calls
(`work/queue.md` item 24); `handle_drop` of a global is a `SystemError`; the struct sizes are checked through the test fixture's
`pyjvm_abifix_sizes`, not by the loader; `importlib.invalidate_caches()` fails on pyJVM (item 25); `ExtensionRegistry`'s static init adds about
7 ms to every JVM start (item 20).

**What was exercised.** `windows-x86_64` and `linux-x86_64` on three Python lanes (3.13, 3.14, 3.15), locally. Counts after the E6 review round:
W-ext 89 passed, 1 skipped per lane; K-ext 90 passed, 1 skipped per lane (Linux has the extra SIGHUP case; the skip is the `jsonschema` check of
`tests/test_ext_descriptor.py`). Final evidence: the F1 full gates (see HANDOFF "Q2 F1 gates"). Not run: `linux-aarch64`,
`macos-aarch64` and CI (no workflow runs the M1 tests).

## sqlite3 (N6: `_sqlite3` over FFM)

`_sqlite3` is a Java module (`runtime/pyjvm315/runtime/Sqlite3*.java`, no `Posix*` or `Windows*` file, the same classes on both OSes) that binds a
vendored SQLite 3.53.1 through the Java 25 FFM API. It tracks CPython 3.13, 3.14 and 3.15 per lane (the lane differences of the plan are version
gates in `Sqlite3Module`). The design and every measurement are in `work/n6_sqlite3_plan.md`; per-ticket notes are in its section 7, the
CPython test runs in `work/n6/sqlite3/cpython_tests.md`, the cost measurement in `work/n6/sqlite3/perf.md`. `sqlite3`, `sqlite3.dbapi2`,
`sqlite3.dump`, `sqlite3.__main__` and `dbm.sqlite3` import and run; `sqlite3._completer` imports (manifest: smoke), but completion in the CLI
needs `readline`, which pyJVM lacks.

**Classes.**
- `Sqlite3Native`: library lookup and checks, the linker, `fn(name, descriptor)` / `has(name)`, upcall-stub factory, UTF-8 and byte helpers.
- `Sqlite3Module`: the module object, the ten exception classes (module `sqlite3`, mutable, picklable by name; `sqlite_errorcode` and
  `sqlite_errorname` only on exceptions built from a SQLite result code), `adapters` / `converters`, `connect`, `PrepareProtocol`, lane gates.
  `Sqlite3Consts` holds 171 of the module's 172 integer constants (`threadsafety` is computed in `Sqlite3Module`) and the result-code table as one text block; `Sqlite3Args` words the argument errors
  `NativeArgs.parse` does not (including `Did you mean 'x'?`).
- `Sqlite3Connection` (`Connection`, `DbState`, the lock, thread check, close, finalization, statement cache), `Sqlite3Cursor` (`Cursor`),
  `Sqlite3Statement` (`Statement`, prepare, bind, column read), `Sqlite3Txn` (legacy implicit `BEGIN`, `autocommit`, `isolation_level`,
  `commit` / `rollback`), `Sqlite3Types` (adapters, converters, `detect_types`, `text_factory`, `row_factory`), `Sqlite3Row` (`Row`),
  `Sqlite3Callbacks` (functions, aggregates, window functions, collations, authorizer, progress handler, trace), `Sqlite3Blob` (`Blob`),
  `Sqlite3Extras` (`backup`, `serialize` / `deserialize`, `getlimit` / `setlimit`, `getconfig` / `setconfig`, `enable_load_extension` /
  `load_extension`, `iterdump`, `interrupt`).
- `Connection`, `Cursor` and `Row` are subclassable with immutable class attributes and no instance `__dict__` (Python subclasses get one);
  `Blob`, `PrepareProtocol` and `Statement` are sealed. State lives in `NativeTypes.STATE`; an instance whose base `__init__` did not run raises
  `ProgrammingError("Base Connection.__init__ not called.")` (likewise `Cursor`). Optional methods are installed only when the library exports
  them (`serialize` / `deserialize`, the load-extension pair, window functions, `SQLITE_KEYWORDS`); a method that does not exist is absent.
- `_sqlite3` is one cached module: a second import returns the same object (CPython builds a new module with its own state).

**The vendored library.**
- Source: the unmodified SQLite 3.53.1 amalgamation, `third_party/sqlite/sqlite3.c` and `sqlite3.h` (committed, about 9 MB, `.gitattributes` `* -text`
  keeps it byte-exact on Windows), with `VERSION` (archive name and hashes, and why the source id is the verification: sqlite.org no longer
  publishes a hash for 3.53.1, and the source id equals `sqlite_source_id()` of the 3.13.18 and 3.15.2 references) and `README`. All six lane
  references (Windows and Linux, 3.13.18 / 3.14.10 / 3.15.2) report SQLite 3.53.1, so one pinned version serves every lane. The compiled library is
  never committed. `THIRD_PARTY_LICENSES` has the entry (public domain).
- Options (both OSes): `SQLITE_ENABLE_DBSTAT_VTAB`, `FTS3`, `FTS3_PARENTHESIS`, `FTS4`, `FTS5`, `GEOPOLY`, `MATH_FUNCTIONS`, `PERCENTILE`, `RTREE`,
  `SQLITE_THREADSAFE=1`, `SQLITE_OMIT_AUTOINIT` (the binding calls `sqlite3_initialize()`); load-extension support stays in. `pragma compile_options`
  equals the references except `COMPILER` and, on Linux only, `OMIT_AUTOINIT` (accepted), and `ENABLE_PERCENTILE`: the Windows 3.13 and 3.14
  references lack it, the single vendored build has it, so `percentile()` works on those two pyJVM lanes where CPython raises (known difference).
- Build: `tools/vendor_sqlite.py` compiles into a cache outside the repository, `~/.cache/pyjvm-native/sqlite-3.53.1-<key>/` (`PYJVM_NATIVE_CACHE`
  names another root; `<key>` covers the two source files, the options and the compiler's version line; built in a temporary directory and renamed
  into place). Linux uses `cc -O2 -fPIC -shared -fvisibility=hidden -Wl,-Bsymbolic` and exports only `sqlite3_*`
  (`libpyjvm_sqlite3.so`); Windows finds MSVC through `vswhere` and `vcvars64.bat`, never from `PATH` (`pyjvm_sqlite3.dll`). The compile has a 900 s
  timeout. `pyjvm315/cli.py: build_runtime` copies the library to `pyjvm315/runtime/native/<os>-<arch>/` (`windows-x86_64`, `linux-x86_64`);
  with no source or no compiler it prints one line on stderr and the import then fails. `selfhost.build_key()` includes the library state
  (`built:` / `unavailable:` / `failed:`), the version file and the option list. Since R2-01 ticket 5 the library is found through `NativeLoader` (next
  section): beside class files in a directory it is used in place, exactly as before; inside a jar (a runtime packed into one jar boots, and
  was measured to) it is extracted to the native cache, verified, and loaded from there (`test_vendored_from_jar`: the trace line says `vendored`
  and the path is under `<cache>/extracted/`; a second run reuses the same file). A `NativeLoader.Failure` (unsupported host, an unusable
  cache, a cache entry that cannot be replaced, a Windows code-page path; a damaged library in a directory build is not one of them: it reaches
  `Sqlite3Native.open` and gives `_sqlite3: cannot load the SQLite library ...`, or on Linux can crash the JVM) becomes `ImportError("_sqlite3: <text>")`; the `PYJVM_SQLITE3` override never reaches the
  loader. Only x86-64 Linux and Windows were built and tested; on any other host the `ImportError` now carries the loader's
  "unsupported host" text (not tried on such a host).
- Lookup at `import _sqlite3` (nothing loads earlier; a failure is an `ImportError` and the next import tries again):
  1. `PYJVM_SQLITE3` set: `system` loads the system library (Linux `libsqlite3.so.0`; Windows `%SystemRoot%\System32\winsqlite3.dll` by full path);
     any other value is a path or a bare library name, loaded as given. A failure is an `ImportError`, with no fall-through.
  2. Otherwise the vendored library beside `Sqlite3Native.class`.
  3. Otherwise `ImportError("_sqlite3: vendored SQLite library not found (looked for ...)")` naming `PYJVM_SQLITE3=system`. **The system library is never
     an automatic fallback.**
  Then a version floor of 3.15.2 (CPython's), `sqlite3_threadsafe() == 1` (the lock design needs serialized mode) and `sqlite3_initialize()`.
- The three environment switches: `PYJVM_SQLITE3` (above); `PYJVM_SQLITE3_REQUIRE=vendored` (a set `PYJVM_SQLITE3` is then itself an `ImportError`,
  so no gate can be redirected; every gate sets it); `PYJVM_SQLITE3_TRACE=1` (one stderr line,
  `pyjvm: _sqlite3 library <path> <version> <vendored|system|override>`). Case `sqlite3_library_text` is the canary: it prints SQLite-worded
  messages only when `sqlite_version_info[:2] == (3, 53)` and fails when pyJVM runs on another library.
- The opt-in system library differs from the references: Ubuntu 24.04's `libsqlite3.so.0` is 3.45.1 with `MAX_VARIABLE_NUMBER=250000`, so SQLite-worded
  texts and limits can differ (when this was measured, only the canary case was expected to fail there); `winsqlite3.dll` (3.53.4 when measured)
  has `OMIT_LOCALTIME`, no `ENABLE_MATH_FUNCTIONS` and `MAX_TRIGGER_DEPTH=100`. Both change with OS updates, which is why the system library
  is opt-in. The gates never use it.

**Locks and threads.** pyJVM has no GIL, so the binding serialises itself.
- One `ReentrantLock` per connection (`DbState.lock`) is held for the whole of every `Connection`, `Cursor`, `Blob` and `Statement` operation,
  native calls included; reentrant because callbacks, row factories and converters run Python that may use the same connection. Two connections
  never share a lock. Attribute accessors that only read Java fields (`row_factory`, `description`, ...) do not take it. `in_transaction` and
  `total_changes` do, so they wait during a long step (CPython returns at once; possible fix: read under `closeGate`).
- `Connection.interrupt()` takes no connection lock: it holds `DbState.closeGate` (innermost lock, nothing is taken inside it) while it reads the
  handle and calls `sqlite3_interrupt`, and `close()` holds it while it nulls the handle and calls `sqlite3_close_v2`. So an interrupt either runs
  before the close or raises the closed-database error. `interrupt` was stress-tested from another thread (ticket 10: passes).
- `backup` takes both locks in ascending `DbState.serial` order, releases them around `sqlite3_sleep` on BUSY / LOCKED, retakes them in the same
  order and rechecks both states; `backup_finish` runs exactly once on every path (a close during the unlocked sleep leaves a zombie `close_v2`
  until then). When a lock is held more than once (a backup started inside a callback) the locks are kept, not released.
- `check_same_thread` follows CPython's list of checking operations and its message; finalization never checks.
- A Python collation can run on SQLite's own worker threads (`PRAGMA threads=N`: about 82% of calls of a large sort were seen on 60-100 native
  threads). Python then runs on that thread, calls are **not serialised** (CPython's GIL serialises them), and a worker thread never takes the
  connection lock. A collation that uses its own connection from a worker thread deadlocks in SQLite's connection mutex or the binding's lock, as
  in CPython (not guarded). The first exception wins (`DbState.pending`, an `AtomicReference`) and is re-raised on the stepping thread when the
  native call returns; SQLite's background merge threads keep calling the collation between steps, so `step` resets on a pending exception and
  every reset and finalize goes through `resetDiscard`. **Difference (measured on CPython 3.13-3.15):** when only worker-thread calls raise, CPython
  drops the exception and ORDER BY returns the rows unsorted; pyJVM raises. `pending` is per connection, so a function that queries its own
  connection during a threaded sort can drop a worker exception at the inner query's reset (accepted).
- Signals: a Python signal handler cannot run while a thread is inside `sqlite3_step`; it runs when the call returns (CPython's main thread behaves
  the same).

**Callbacks and their ownership.**
- Ten global upcall stubs (`xFunc`, `xStep`, `xFinal`, `xValue`, `xInverse`, `xDestroy`, collation, authorizer, progress, trace), created once on
  first use in `Arena.global()` and never freed. The user data is an integer id (`MemorySegment.ofAddress(id)`) into a `ConcurrentHashMap<Long,
  Slot>` whose `Slot` holds a `WeakReference<Ctx>` and the `DbState`; ids are never reused, so a stale id is a map miss that reports an error to SQLite and cannot dangle. The map holds weak
  references and the per-connection registry the strong ones, so a callable that refers to its own connection does not keep it alive.
- Ownership: SQLite calls `xDestroy(id)` for functions, aggregates, window functions and collations on replace, delete and close, and the stub
  removes the entry; `create_collation_v2` does not call it on failure, so the binding removes the entry itself. Authorizer, progress and trace
  have no destructor: `DbState` holds the current id of each, removes the old one on replacement and all three on close; `onClose` removes any
  id still registered for the connection. An aggregate instance id lives in 8 bytes of `sqlite3_aggregate_context`; `xFinal` always removes it.
- No throwable leaves an upcall (it would end the JVM): every stub body is a catch-all and the catch block calls nothing that can raise a
  Python exception. What SQLite sees is CPython's table (`user-defined function raised exception`, deny, interrupt); with
  `enable_callback_tracebacks(True)` the original goes to `sys.unraisablehook` in the lane's form. `KeyboardInterrupt` and `SystemExit` in a
  callback are swallowed as in CPython. Unbounded Python recursion in an upcall becomes `RecursionError`; the JVM and the connection survive.
  Collation (and the `backup` progress callback, a plain call) are the cases where the Python exception is passed through.
- Python never runs on the `Cleaner` thread (`Sqlite3Callbacks.withoutPython`): an abandoned aggregate's or window function's `finalize` is
  not called when its cursor is collected (difference).
- **Closing from inside a callback.** CPython segfaults when a function closes its own connection during `sqlite3_step` (measured on all six lane
  runs). pyJVM keeps `DbState.callbackDepth` (callbacks on the thread that holds the lock only); `close()` and re-`__init__` with a depth above
  zero raise `ProgrammingError("Cannot close the database connection from within a callback")` and leave the connection open. pyJVM-only text,
  tested in pytest, never in a case. A worker thread that calls `close()` from a collation would deadlock (documented, not guarded);
  a `close()` from another thread while a worker is inside a collation succeeds after waiting for that call. `close()` inside a backup
  progress callback raises the same error for both connections (CPython allows it for the source; `dst.close()` there crashes CPython 3.15).

**Finalization and its documented differences.**
- `close()` rolls back an open transaction in `autocommit=False` mode, finalizes every statement and closes every blob of the connection, then
  `sqlite3_close_v2`. `Connection` has a Java `__del__` (so it is `GcFinalizable`): a collected connection does what `connection_dealloc` does
  and emits `ResourceWarning("unclosed database in ...")`. `gc.collect()` delivers what is plainly unreachable; an object in a reference cycle
  is delivered late (not after five quick collections, within 5 s when polled). A `Cleaner` on `DbState` closes a connection whose finalizer
  was never delivered, without a warning. Cursors and blobs have no `__del__`: a shared daemon `Cleaner` releases them (it takes the connection
  lock first and does nothing when the connection is closed); `gc.collect()` does not drain the Cleaner.
- So a connection or cursor dropped without `close()` is released at a later collection: (a) a file database stays open (on Windows the file
  cannot be deleted or replaced; locks and an open read transaction stay), (b) an uncommitted transaction of a dropped connection is rolled
  back late, (c) the `ResourceWarning` comes late and never at interpreter exit (process exit releases the locks, SQLite's recovery rolls back
  on the next open). Dropped cursors of readonly statements (SELECT, read PRAGMA) hold their read locks until the Cleaner runs, which can make
  `drop table` fail with "database table is locked" for a while (3 `gc-timing` ids in CPython's tests); no data is lost. Under an error
  filter the unraisable hook gets `err_msg=None` and the bound `__del__` (CPython's form differs; not matched). Tests and cases that wait for
  finalization poll (`gc.collect()`, 50 ms sleep, bound 10 s); conformance cases close everything.
- **Write statements are buffered.** A write PRAGMA or DML with `RETURNING` that returns rows has its rows copied out raw and the statement
  reset at once, so a dropped cursor cannot hold the write lock or lose the write (found through `dbm.sqlite3`'s `PRAGMA journal_mode = wal`: a
  data-loss bug, fixed in ticket 11). Rows are converted at fetch time (peek, convert, then poll, so a row whose conversion fails stays the
  current row), `lastrowid` is final at `execute`, `rowcount` is set when the last row is returned, as in CPython 3.13-3.15. `executemany` with
  RETURNING and more than one parameter set is `InterfaceError` on all three lanes, as in CPython.

**Other documented differences** (all in `work/n6_sqlite3_plan.md` section 7):
- A cursor whose statement was finalized by `close()` or by `Connection.__init__` re-initialisation raises `ProgrammingError("Cannot operate on a
  closed database.")` on fetch; CPython keeps fetching from the zombie database (strict xfail in `tests/test_sqlite3_threads.py`; the fix was
  declined, its outline is in section 7, ticket 10). Old blobs stay usable after re-init, as in CPython.
- Re-init message race (accepted): a thread can get "Cannot operate on a closed database." where CPython says "Base Connection.__init__ not
  called." A blob whose `close()` failed in that window keeps its lock until the next collection.
- Legacy-mode `commit()` with a partly fetched write cursor (write PRAGMA or RETURNING) commits; CPython raises "cannot commit transaction - SQL
  statements in progress". A huge RETURNING is held on the Java heap; running out of heap raises after the write was applied.
- 3.13 / 3.14 only: the statement forms `b[0] = 1` and `b[0:2] = ...` on a readonly blob after re-init succeed silently, where CPython raises
  `SystemError`; the method forms match. The core ignores `__iter__ = None`, so `Blob.__iter__`, `__reversed__`, `__bytes__` and `__contains__` are
  refusing stubs (they show in `dir()`, `isinstance(b, Iterable)` is True, the `bytearray(b)` text differs); some messages say bare "Blob".
- `deserialize(name="nope")` raises `OperationalError` where CPython raises `SystemError`. `serialize`, `deserialize` and the load-extension
  methods exist only when the library exports them; no real extension library has been built or loaded under test.
- **Accepted gap:** `backup()` started from Python code that pyJVM runs under the connection lock (`row_factory`, converter, adapter) still hangs
  while another thread holds a write on the source; CPython completes (strict xfail).
- The `_sqlite3.Error` and `Warning` classes lack `__weakref__` in `__dict__`. `iter(cursor) is cursor` is False (core `iter` wraps class
  instances). CPython 3.13 / 3.14 segfault on a `Cursor` of an uninitialised `Connection`; the case rows for it are guarded to 3.15+. The core
  texts for `Row` ordering and setattr errors say `Row`, not `sqlite3.Row`.
- Core gaps found, not fixed here: `native` methods carry no `__text_signature__` (`inspect.signature(connection.execute)` fails); a pair of
  surrogate halves written as `chr(0xD803) + chr(0xDE6D)` is one code point in a Java string, so it binds instead of raising
  `UnicodeEncodeError` (lone surrogates do raise); `float(b"5")` raises (it breaks the `float` converter of a CPython test); `warnings.warn(...,
  stacklevel=2)` in a callback is attributed to `<native>`; a lambda called with a wrong argument count names `__py_lambda_N`;
  `list` has no `__setitem__` attribute; `object() + object()` raises "numeric operand required: object" (CPython: "unsupported operand type(s)
  for +"), which `Blob` shares; a method patched onto a class after creation (`patch.object(A, "__init__", ...)`) is ignored on instantiation
  (`test_win_exception_in_method`, subtest `__init__`); the unhashable-dict-key text is older than CPython 3.15's; `Row.__dict__` lists
  `__reduce__` and `__reduce_ex__`; `True.__repr__()` raises `AttributeError`; the `memoryview(b)` text lacks ", not 'sqlite3.Blob'".
- Other pyJVM gaps seen in CPython's tests, not sqlite-related: `_imp._override_frozen_modules_for_tests` is missing (3 `test_dbm` whichdb ids),
  there is no `dbm.ndbm` / `_dbm` (18 `test_dbm` ids), and `sys.executable` is `pyjvm`, which `subprocess` cannot run (2 ids that start a child
  interpreter).
- Smaller points: `isolation_level` set to a valid string on an uninitialised `Connection` is accepted and dropped (CPython's `connection.c`
  runs only the converter, and there is no state to keep it in); the NULL path of `expanded_sql` (a statement over the SQL length limit) was
  not covered by the ticket 7 case and no later ticket recorded covering it.
- Cost (`work/n6/sqlite3/perf.md`, 3.15, `:memory:`, best of 3): `fetchall` of 1,000,000 x 4 is faster than CPython (0.31 s against 0.49 s on
  Windows, 0.36 s against 0.51 s on Linux); `executemany` of 100,000 rows is 6.6x (Windows) and 8.4x (Linux) CPython's time, 100,000 Python
  function calls 3.3x and 5.4x. No optimisation work was done.

**Tests.** Cases `sqlite3_basic`, `sqlite3_module_surface`, `sqlite3_errors`, `sqlite3_transactions`, `sqlite3_types`, `sqlite3_row`,
`sqlite3_callbacks`, `sqlite3_callbacks_tracebacks`, `sqlite3_blob`, `sqlite3_backup_serialize`, `sqlite3_dump_limits`, `sqlite3_threads`,
`sqlite3_pragma_write`, `sqlite3_library_text` and `dbm_sqlite3_basic` (conformance, three lanes, both OSes, `:memory:` or a `tempfile`
directory); `tests/test_sqlite3_loader.py`, `test_sqlite3_vendor.py`, `test_sqlite3_core.py`, `test_sqlite3_callbacks.py` and
`test_sqlite3_threads.py` (pyJVM-only guarantees; the stress counts of the last one run with `PYJVM_SQLITE3_STRESS=1`). CPython's own tests
ran on the Linux 3.15 lane only (the sqlite3 modules, `test_dbm_sqlite3` and `test_dbm`: 597 ids on CPython): 36 ids differ from CPython (core 12, `gc-timing` 3, `subprocess` 2, other 19; `test_dbm_sqlite3`
is 30/30, `test_cli` 19 run and 1 skipped); nothing was run on 3.13, 3.14 or Windows because the corpus imports only on 3.15 and the Windows
venvs have no `test` package. Not verified: concurrent use under a free-threaded CPython reference (none exists), a runtime packed into a jar,
aarch64, musl and macOS, and the interactive completer (`readline` is missing).

## curses (N6: `_curses` and `_curses_panel` over FFM)

`_curses` and `_curses_panel` are Java modules (`runtime/pyjvm315/runtime/PosixCurses*.java`; every class is `Posix*`, so Windows never loads one) that bind the
**system** ncursesw through the Java 25 FFM API. They track CPython 3.13, 3.14 and 3.15 per lane. Linux x86-64 (glibc) only: on Windows `import _curses`,
`_curses_panel`, `curses`, `curses.panel` and the rest raise `ModuleNotFoundError` with `name == '_curses'`, exactly as CPython does there, and
`tests/test_import_runtime.py::test_windows_never_loads_posix_ffm` proves no `Posix*` class loads. `curses`, `curses.ascii`, `curses.has_key`,
`curses.textpad` and `curses.panel` import and run on the three lanes. The design and every measurement are in `work/n6_curses_plan.md` (design in sections
1-2, per-ticket notes in section 8), the evidence in `work/n6/curses/` (`baseline.md`, `spike.md`, `cpython_tests.md`, `perf.md`, the probes in `measure/`).

**Classes.**
- `PosixCursesNative`: library lookup and checks, `fn` / `has` / data-symbol readers, the global lock, the state flags, the locale step, the trace line.
  `PosixCursesConsts` (the 60 fixed integers as a text block, the `ACS_*` table, `KEY_*` generated from `keyname()`; made by `tools/gen_curses_consts.py`),
  `PosixCursesArgs` (CPython's argument forms: the optional `[y, x,]` group, `chtype` / `cchar_t` / string converters, `;message` texts).
- `PosixCursesModule` (module object, `error`, `version`, `ncurses_version`, the six terminfo functions), `PosixCursesScreen` (`initscr`, `endwin`, `newwin`,
  `newpad`, the shutdown step), `PosixCursesWindow` (the `window` type, lifetime), `PosixCursesWinOut` (46 output and attribute methods), `PosixCursesInput`
  (input, keys, mouse, the slice loop), `PosixCursesTerm` (55 colour, mode and terminal functions; 54 on 3.13), `PosixCursesPanel` (`_curses_panel`),
  `PosixCursesDocs` (docstrings from the per-lane resources `runtime/curses/docs_313.bin`, `docs_314.bin`, `docs_315.bin`, made by `tools/gen_curses_docs.py`).
- Surface per lane: 79 module functions on 3.13 and 80 on 3.14 and 3.15, 74 window methods plus `encoding`, 4 panel functions and 12 panel methods. Optional
  functions are installed only when the library has them; a method that does not exist is absent. `ImportSupport` has `_curses` and `_curses_panel` in
  `POSIX_ONLY` and one `createNative` case each; `AtexitModule` has the late-step registry (inert without a registered step).
- Window and panel methods carry `__qualname__` (`window.<name>`, `panel.<name>`) and CPython's `__doc__`; the module functions carry `__doc__`.
- `_curses` and `_curses_panel` are each one cached module: a second import returns the same object (3.14+ CPython raises
  `ImportError: module 'curses' can only be loaded once per process`; not reproduced).

**The system libraries and their errors.** Nothing is vendored and nothing of ncurses is distributed (`THIRD_PARTY_LICENSES` has no entry); the dependency
is run-time only. Three libraries, all ABI 6 and wide-character: `libncursesw.so.6`, `libtinfo.so.6` (a symbol is searched in that order) and, for
`_curses_panel`, `libpanelw.so.6`. There is no path override and no fallback (`libncurses.so.6`, ABI 5 and `libncursesw.so.5` are never tried), so there
is no `REQUIRE` switch either. Loading happens at `import _curses` (and `import _curses_panel` for the panel library), never earlier, in a synchronized
`PosixCursesNative.load()` that is retried at each import; every failure is an `ImportError` with `name='_curses'` (`'_curses_panel'`):
- the host is not Linux x86-64 glibc (`PosixNative.requireSupportedHost()`);
- `_curses: cannot load libncursesw.so.6 (<loader message>); install the package that provides it (Debian/Ubuntu: libncursesw6)`, and the same for
  `libpanelw.so.6` at `import _curses_panel`;
- `_curses: libncursesw.so.6 has no data symbol LINES (a reentrant ncurses build, which pyJVM does not support)`;
- `_curses: ncurses 6.1 or higher required (<name> is <version>)`.
A missing `libtinfo.so.6` is not an error (some distributions build one library). Each failed import keeps one `Arena.global()` library reference
(accepted). These texts are pyJVM's own and are tested in pytest (`tests/test_posix_curses_loader.py`, through two system-property hooks that only that file
sets), never in a case.
- `PYJVM_CURSES_TRACE=1` prints one line on stderr at load: `pyjvm: _curses libraries <soname> <curses_version()> tinfo=<yes|no>` (for example
  `pyjvm: _curses libraries libncursesw.so.6 ncurses 6.4.20240113 tinfo=yes`). There is no switch that selects or requires a library, so the gates have no
  curses switch to set; they set `TERM=xterm` and `LANG=C.UTF-8` because the case outcomes of `test_curses` depend on them (below).
- Not tried: any host other than Ubuntu 24.04 with ncurses 6.4.20240113 (a distribution without a separate `libtinfo`, an ABI-5 or a reentrant library).
  Another host fails at import with one of the errors above or behaves differently in ways no gate here saw.

**ncurses 6.4 (pyJVM) against 6.5 (the reference interpreters).** CPython's reference builds link their own static ncurses 6.5.20240427 over the system
terminfo; pyJVM uses the system 6.4.20240113 over the same files. Measured equal: the 154 `KEY_*` names and values, all 43 `ACS_*` values, the structure
sizes (`cchar_t` 28 bytes, `MEVENT` 20 bytes), the terminfo database. The rows that differ for this reason alone (label `library`) are `ncurses_version`
(never printed) and the number `termattrs()` returns (6.4: 2164195328 / -2130771968 on 3.15; the 6.5 reference: 2164260608 / -2130706688), so the cases
print `termattrs() & A_BOLD` and similar flags, not the number. `work/n6/curses/measure/sysncurses.py` (`ctypes` against the system library) is the
proof for any `library` label.

**Locale.** ncursesw draws non-ASCII text only when libc's `LC_CTYPE` is a UTF-8 locale, and the JVM follows `LANG`. At load, when libc's `LC_CTYPE` is `C`
or `POSIX`, `LC_ALL` is unset or empty and `PYTHONCOERCECLOCALE` is not `0`, `LC_CTYPE` alone is set to the first of `C.UTF-8`, `C.utf8`, `UTF-8` that
libc accepts (CPython's PEP 538 coercion; owner answer Q2). Only `LC_CTYPE`, only then, only once. `LC_ALL=C` is not coerced, as in CPython.
`locale.setlocale(LC_CTYPE)` still returns `'C'` where CPython returns `'C.UTF-8'`, because `_locale` never reaches libc (core). `window.encoding`
defaults to libc's `nl_langinfo(CODESET)`. Tests of the C-locale branch must run with `PYTHONCOERCECLOCALE=0` (the lane Python exports `LC_CTYPE=C.UTF-8`).

**The lock, the slice loop and `getstr`.**
- ncurses has global state and is not thread-safe. One global `ReentrantLock` (`PosixCursesNative.LOCK`) is held around every curses and panel call; no
  Python code runs under it (the `file.read` / `file.write` of `getwin` / `putwin` run outside). The lock is not fair.
- CPython releases the GIL around `wgetch`, `wget_wch`, `wgetnstr`, `napms` and the refresh calls. pyJVM releases the lock only between the slices of a blocking
  read and in `napms`; refreshes stay under it.
- **Slice loop** for `getch`, `getkey`, `get_wch`: under the lock read `wgetdelay`; `0` is one call. Otherwise the loop takes the lock, sets `wtimeout` to at
  most 50 ms, calls, restores the delay in a `finally`, releases the lock, and (on the main thread with `_signal` active) runs pending Python signal handlers,
  so `KeyboardInterrupt` arrives in under 0.1 s. The budget is the window delay, `halfdelay` tenths * 100 ms, or the smaller of the two. After an `ERR`, a
  `poll(0, POLLIN, 0)` on descriptor 0 decides end of file: when it reports anything, one more call is made and a second `ERR` is returned (so a blocking
  `getch` on `/dev/null` returns -1 at once, as in CPython, instead of spinning). A running read keeps the delay it started with; a `timeout` / `nodelay` set
  by another thread applies from the next read, as in CPython; a `halfdelay` / `cbreak` from another thread during a read is not picked up (unsynchronised in
  CPython too). `KEY_RESIZE`, the escape timer and the `ungetch` queue work inside each call as ncurses implements them.
- **Accepted costs.** (a) In half-delay mode ncurses ignores `wtimeout` / `nodelay`, so one slice holds the lock for up to `tenths * 100` ms instead of 50 ms
  (CPython also blocks in C for that long). (b) A draw from another thread waits about 55 ms while `getch` waits: 100 draws take 6-9 s against 0.5 s on
  CPython. (c) Idle wake-ups every 50 ms in a blocking read.
- **`getstr` is unsliced** (owner answer Q1): one `wgetnstr` call under the lock. Until the line ends no other thread can call curses and a Python signal
  handler does not run; Ctrl-C acts when the call returns. A Java port of ncurses' line editor was rejected as hand-rolled library logic.
- `napms` runs outside the lock in slices of at most 50 ms with signal dispatch on the main thread. There is no thread check (CPython has none).

**`initscr` and `_curses.error`.** ncurses' own `initscr` calls `exit()` when the terminal cannot be used, which would end the JVM with no traceback. So
`initscr` first calls `setupterm(getenv("TERM") or "unknown", 1, &err)` with an `errret` pointer; on failure it raises `_curses.error` with the `setupterm`
text (`setupterm: could not find terminal` and the like) and never calls `initscr`. CPython's process exits there instead (owner default Q3: accepted;
`curses.initscr()` of the stdlib calls `setupterm` first, so ordinary programs see no difference). A second `initscr` calls `wrefresh(stdscr)` and returns a
**new** window object for the same `WINDOW*` (as CPython). The `cchar_t` layout is checked at the first `initscr` (a `setcchar` round trip into 28 bytes with
guard bytes). `getsyx` / `setsyx` are macros in `curses.h`; they are Java ports over `newscr`. `tparm` always gets nine integer arguments (with fewer it
reads garbage). `setupterm` always passes an `errret` pointer.

**`_C_API` is absent** (no C API; owner default Q4), so `_curses._C_API` and `_curses_panel._C_API` raise `AttributeError`; cases print names from a list, never a
whole `dir()`.

**Count clamps (where ncurses 6.4 and CPython crash).** CPython 3.15 and the system library crash on some count arguments, so pyJVM clamps them; every
non-crashing input gives CPython's result (compared row by row). The crash inputs run in `tests/test_posix_curses_output.py` and `test_posix_curses_term.py`.
- `hline(n)` / `vline(n)`: `n` is clamped to `[0, cells from the cursor to the edge]` (`hline` with +-INT_MAX or INT_MIN is a SIGSEGV in `whline`; `hline(-1)` at
  x = 0 corrupts the heap and glibc aborts later, at `delwin`, with no traceback).
- `scroll(n)` and `insdelln(n)`: `n` is clamped to `[-height, height]`, keeping the scrollok-off `ERR` (`scroll(INT_MIN)`, `insdelln(INT_MIN)` and
  `insdelln(INT_MAX)` crash in `wscrl`, also in CPython).
- `set_tabsize(n)`: ncurses computes the tab column as `(short)n`, so a size with bit 15 set crashes `wnoutrefresh` (also in CPython). pyJVM replaces **only**
  those sizes with 32767; every other size reaches ncurses unchanged (65536 and 65544 match CPython), and `get_tabsize()` returns the size asked for.
- Not guarded because every crash input tried survived: `chgat`, `touchline`, `redrawln`, `insnstr`, `setscrreg`. `resize_term` with huge sizes only uses memory
  (the clinic `short` caps sizes at 32767), so it is unclamped, as in CPython. `is_linetouched` range-checks the line first (`line < 0 || line > getmaxy`
  raises, as in CPython), because the system library returns false where the reference builds raise.

**Lifetime.**
- A window's Python object holds a Java `WinState` (the `WINDOW*`, the parent, the child count). A sub-window holds a strong reference to its parent Python
  object. A shared daemon `Cleaner` frees the window with `delwin` under the lock (children before parents; `delwin` errors are ignored, 3.15 reports them
  to `sys.unraisablehook`; `stdscr` is never freed; windows are never freed at exit). CPython frees at reference count zero; pyJVM at a later collection, so
  **native windows are freed only when the GC runs** (the no-collect test covers about 16 MB; 10,000 windows were tested). Tests that wait for it poll
  (`gc.collect()`, 50 ms sleep, bound 10 s); cases never depend on it.
- **Panels** (`_curses_panel`): the panel instance holds the `PANEL*`, the window object and the user object; `userptr` is kept on the Java side. A weak map
  from the panel pointer to the object serves `above`, `below`, `top_panel`, `bottom_panel`; a dead entry met during a walk is `del_panel`ed at once and
  skipped. **Late removal (owner default Q6):** CPython removes a panel from the stack the moment its last reference goes; pyJVM at a collection, so a dropped
  panel can stay on screen until then (no forced collection in `update_panels()`). **The `is`-temporary:** the temporary of `top_panel() is p` keeps its
  object alive for the rest of the frame, so in `if top_panel() is p:` a dropped panel can stay on screen until that frame ends.
- **The panel type is mutable on 3.13 and 3.14** (CPython lacks `Py_TPFLAGS_IMMUTABLETYPE` there: attributes can be set and deleted on `_curses_panel.panel`)
  **and immutable on 3.15.** It cannot be subclassed on any lane, and `_curses.window` is immutable everywhere. The mechanism is the new `PyClass.mutableType`
  field, which relaxes only the class setattr / delattr checks; only `PosixCursesPanel` sets it (3.13 and 3.14), so no other class is affected.
- Bound panel methods return their docstring on 3.13 and 3.14, where CPython returns `None` (all 12 methods; on 3.15 they are equal, and window methods are
  equal on every lane).

**Exit, the shutdown step and signals.**
- `PosixCursesScreen` registers one step at the first `initscr` with `AtexitModule.atShutdownLate`. It runs once, after the Python `atexit` callbacks and
  after `ThreadModule.mainExit` (the non-daemon join) on every Python exit path, and before `IoStd.flushAtExit()`. It takes `LOCK.tryLock(500 ms)` and calls
  `endwin` when `initscr` was called and `isendwin()` is false, also when the lock was not obtained (a terminal left raw is the worse outcome). **When
  `tryLock` succeeds the step keeps `LOCK` after `endwin`**: before this, a drawing daemon thread's next refresh put the terminal back in program mode
  before the halt (3 of 3 failures on SIGTERM-while-drawing and `sys.exit`-while-drawing). It cannot hang, because nothing after the step takes `LOCK`.
  `AtexitModule` references no `Posix*` class, and exits without a registered step are unchanged.
- **The step skips `endwin` only when none of fds 0, 1 and 2 is a tty.** ncurses restores termios through fd 0 or 2 when stdout is a pipe, so a test of
  `isatty(1)` alone loses the restore when the terminal is on fds 0/2. With stdout a pipe and the terminal on fd 0 or 2, exit therefore restores the terminal
  and writes about 71 `endwin` bytes into the pipe, where CPython writes none and does not restore.
- Restoring is better than CPython: pyJVM restores the terminal on `sys.exit`, on SIGINT and on SIGHUP, where CPython does not (it also restores after an uncaught
  exception and a held lock). **SIGTERM** exits 143 where CPython exits 1; SIGINT and SIGHUP give 130 and 129 where CPython
  gives -2 and -1 (a signal death). HotSpot owns SIGHUP, SIGINT, SIGQUIT and SIGTERM; `initscr` takes only SIGTSTP and SIGWINCH, and
  `signal.signal(SIGWINCH, h)` replaces ncurses' handler as in CPython.
- **SIGINT, a core gap.** With no `signal.signal(SIGINT, ...)` call, Ctrl-C ends the pyJVM process with status 130 instead of raising `KeyboardInterrupt`
  (pre-existing in `_signal`, not fixed in N6; lead decision). Programs and tests that need `KeyboardInterrupt` install `signal.default_int_handler` first.
  Also, `os.kill(os.getpid(), sig)` is an in-process emulation, so SIGWINCH tests send the signal from outside (`pty_run --signal`).
- **Accepted residual risks:** (a) a tight drawing loop can rarely out-barge the 500 ms `tryLock` (the lock is not fair), and the step then runs `endwin`
  without it; (b) a curses-backed Python stream (for example `sys.stdout` replaced by one that draws) dirtied during exit can draw after `endwin`;
  (c) after `SIG_DFL`, or after `os.kill` of its own pid with the default action, or `os._exit`, the terminal is not restored, the same as CPython;
  `kill -9` and a JVM crash are not covered.

**Runtime-wide differences seen through curses** (core, not specific to the modules, not fixed here):
- `__flags__` has bit 10 set on every `PyClass`; there is no `__basicsize__`.
- AttributeError texts use the short type name (`'window' object ...`, not `'_curses.window'`), and `del` of a missing class attribute says "attribute not found".
- After `__name__` is changed on the panel type, the base-type error says `_curses_panel.q` where CPython says `q`.
- A method call evaluates its arguments before looking up the attribute (CPython looks up first).
- Native functions have no `__text_signature__` (`inspect.signature` fails). `w.__dict__` shows no module name in some texts, and on 3.13 `classDictView`
  adds `__module__` to the type dict where CPython has none (case row on 3.14+ only); `window.addch` is a `function`, not a `method_descriptor`.
- `_curses` is in `sys.builtin_module_names` on Linux (as `_sqlite3` is).
- `tools/run_cpython_test.py` without `--pty` takes the first status match on a line (unchanged, old parser); `--pty` is for POSIX only.

**Differences in behaviour that are decisions, not gaps:** unsliced `getstr`; the LC_CTYPE coercion only for the C/POSIX locale; `_curses.error` from `initscr`
with an unusable `TERM`; no `_C_API`; late panel removal; `ncurses_version` showing the system library.

**Cost** (`work/n6/curses/perf.md`, Linux 3.15, a private pty, best of 3): `addch` is about 9.5x CPython (530-560 ns against 56-57 ns a call; the first
repetition, while the JIT warms up, costs 0.25 s per 100,000), `addstr` of 40 characters 2.0x, `refresh` with one `addch` 1.3x, `getch` under `nodelay` 1.8x.
No optimisation was done.

**CPython's `test_curses`** (3.15, `tools/run_cpython_test.py` through `work/n5/baseline/run_t0.py` with the guard, `setsid -w`, stdin `/dev/null`;
`work/n6/curses/cpython_tests.md`): with no terminal CPython 108 ok / 4 skipped, pyJVM 107 / 5; with `--pty` 111 / 1 and 110 / 2. The only differing id is
`TestCurses.test_disallow_instantiation` (`@cpython_only`, skipped by the decorator under pyJVM). Not run: 3.13, 3.14 (the corpus imports only on 3.15).

**Rules for anyone writing curses tests** (plan 2.2 and 2.3; they bind every ticket, probe, case and test).
- **Safety.** Signals only to your own pid and to children you created (never pid <= 1, 0, negative, or the runner's process group); every child sleeps <= 30 s
  and is reaped; subprocess calls get timeouts; never touch the runner's tty or fds 0-2; ptys only with `O_NOCTTY` (`os.openpty()`, `tools/pty_run.py`; no
  `pty.fork`, `pty.spawn`, `os.login_tty`, `script(1)`); never lower a hard limit; no network; files only in an own `mkdtemp`, removed in a `finally`.
- **Nothing opens `/dev/tty`**, and a `wsl -e` shell has a controlling terminal, so every WSL command that can reach curses runs as a script under
  `setsid -w timeout ...` with stdin from `/dev/null`. CPython's `test_curses` opens `/dev/tty` and writes to descriptor 1, so it runs only that way, through
  `tools/run_cpython_test.py` (`--pty` for the terminal modes).
- **Conformance cases** (`tests/conformance/curses_*.py`) start with `import os` and `print(os.name)`, keep the body under `if os.name == "posix":` and otherwise
  print the class and `name` of the `ImportError` of `import curses`, so they pass on Windows. The pty prologue (first written in `curses_window_pty.py`, copied
  unchanged): `TERM=xterm`; remove `LINES`, `COLUMNS`, `TERMINFO`, `TERMINFO_DIRS`; `os.openpty()`, `tcsetwinsize(s, (24, 80))`, a daemon drain thread, `dup2` of
  the slave onto 0 and 1 with the saved descriptors, a check `os.ttyname(0) == os.ttyname(1) == os.ttyname(s)` before curses starts, the curses part in `try`,
  descriptors restored in `finally`, then the collected rows printed. Input is written to the master before the read it feeds, after `cbreak()` and `noecho()`;
  every read is bounded with `win.timeout(2000)`. A case that dies between `dup2` and the restore loses its output and fails, loudly.
- **Print rules.** Never print terminal bytes, `ncurses_version` values, addresses or a whole `dir()`; print return values, queried state and exception class
  and text. A row that differs only because of the library moves to pytest and is listed above.
- **pytest** for pyJVM-only behaviour starts the JVM on a private pty through `tools/pty_run.py` (`feed_after` / `feed_delay` so input arrives after the child
  set cbreak or raw); callers must not call `run()` while other threads run (`preexec_fn`). The test files are `tests/test_posix_curses_core.py`,
  `_loader.py`, `_output.py`, `_input.py`, `_term.py`, `_panel.py`, `_stdlib.py` and `_stress.py` (14 tests; time limits 120 / 135 / 150 s, 240 / 270 / 290 s
  with `PYJVM_CURSES_STRESS=1`); all skip on Windows. The gates set `TERM=xterm` and `LANG=C.UTF-8` themselves, because `test_curses` counts depend on `TERM`
  (xterm 108 / 4 and 111 / 1; xterm-256color 109 / 3 and 112 / 0).
- **Host crashes.** A wrong `FunctionDescriptor`, a freed `WINDOW*` or ncurses calling `exit()` ends the JVM with no Python traceback; every report says whether
  an `hs_err*` file is in the tree or scratch. A new function checks its descriptor against the library, takes `errret` where there is one, and states its
  preconditions the way CPython's C code does.

**Tests.** Cases `curses_module_surface`, `curses_terminfo`, `curses_window_pty`, `curses_window_output`, `curses_input_pty`, `curses_colors_modes`,
`curses_panel_pty` and `curses_stdlib` (conformance, three lanes, both OSes); the pytest files above; `tests/conformance/os_platform.py` imports `_curses` and
`_curses_panel`. Not done and not verified: the by-hand checklist on a real terminal (owner answer Q8 skipped it: resize by a window manager, Ctrl-Z, the mouse),
any host other than Ubuntu 24.04 with ncurses 6.4.20240113, CPython's `test_curses` on 3.13 and 3.14, other `TERM` values than `xterm` / `xterm-256color`, and
non-UTF-8 locales other than C and POSIX.

## ctypes (N6: PyPy's `_ctypes` over `_pyjvm_rawffi` and libffi)

`import ctypes` runs CPython's own `Lib/ctypes` (unmodified, read from the lane's stdlib) on a `_ctypes` that is PyPy's `lib_pypy/_ctypes` package,
patched, over a Java primitive module and a Rust helper library with libffi linked in. Windows x64 and Linux x86-64 (glibc), lanes 3.13, 3.14 and
3.15. The design, every measurement and the per-ticket notes are in `work/n6_ctypes_plan.md` (design in sections 1.1-1.10, notes in section 8); the
final gates are in `work/n6/ctypes/checkpoint_final.md`, the other evidence in `work/n6/ctypes/` (`env.md`, `spike_native.md`, `spike_python.md`,
`import_cost.md`, `consumers.md`, `stress.md`, `cpython_tests.md`, `measure/`).

**Layers.**
| Layer | What | Where |
| --- | --- | --- |
| 4 | CPython's `Lib/ctypes` (`__init__`, `_endian`, `_layout` on 3.14+, `util`, `wintypes`), unmodified | the lane's stdlib |
| 3 | `_ctypes`: PyPy's package (tag `release-pypy3.12-v8.1.1`, commit `332f95ac`, MIT), patched per lane; in-house `_lane.py`, `_compat.py`, `_cfield.py`, `_layout_pyjvm.py`; `_layout313.py` (a PSF copy of 3.14's `_layout.py`, used on 3.13) | `runtime/pyjvm315/runtime/ctypes/*.py`, served by `CtypesSource.java`; every change is a `# pyJVM:` line and a row of `PATCHES.md` |
| 2 | `_pyjvm_rawffi`, the primitive module (PyPy's `_rawffi` and `_rawffi.alt` surface plus the pyJVM extensions of plan 1.5 and 1.9) | `CtypesRawModule`, `CtypesNative`, `CtypesMem`, `CtypesCodes`, `CtypesRawArray`, `CtypesRawStruct`, `CtypesDl`, `PosixCtypesDl`, `WindowsCtypesDl`, `CtypesCall`, `CtypesCallArgs`, `CtypesCallback` in `runtime/pyjvm315/runtime/` |
| 1 | `pyjvm_ffi`, the helper: a Rust cdylib with libffi 3.6.0 linked in statically; 17 exported `pyjvm_ffi_*` names (cif and struct descriptors, `call`, per-thread errno and last-error copies, closures, `alloc`/`free`) | `rust/pyjvm-ffi/` |
| 0 | the R2-01 loader (`NativeLoader`, `NativeLibCache`, `tools/native_build.py`) | exists |

**The helper: found, built, shipped, traced.**
- *Built by developers, never at import.* `tools/native_build.py build pyjvm-ffi` runs `cargo build --release --offline --locked` (timeout 900 s) into the
  native build cache; a cold build takes about 2 s on Windows and 6-9 s on Linux (`work/n6/ctypes/env.md`). `tools/native_build.py dist pyjvm-ffi`
  writes `prebuilt/native/<tag>/<file>`, `<file>.sha256` and `BUILD.txt` (git-ignored: no binary is committed). `build_runtime` calls
  `native_build.install("pyjvm-ffi", ...)`: it copies every prebuilt entry whose digest matches (one tree can carry several platforms), else the
  host's built library, each through a temp file and `os.replace`; a failure is printed as `pyjvm: the _ctypes helper library was not installed
  (<reason>); "import ctypes" will raise ImportError` and the build goes on. `selfhost.build_key` covers the helper's key and the runtime `.py`/`.bin`
  files. The jar mode goes through the R2-01 extraction cache with no extra code.
- *Found at run time* by `NativeLoader.locate(CtypesNative.class, "native", "pyjvm_ffi")`. Missing: `ImportError: _ctypes: the helper library was not found
  (looked for <expected>); this pyJVM build has no ctypes support for <platform>`; a loader failure is `_ctypes: <text>`; a wrong ABI number is
  `_ctypes: helper library <path> has ABI <n>, this runtime needs 1`. A failure is not cached (the next import tries again). There is no environment
  override, no system libffi and no fallback. `PYJVM_REQUIRE_RUST=1` makes a missing helper a failure in the gates.
- *Traced:* `PYJVM_CTYPES_TRACE=1` prints one line on stderr at load, `pyjvm: _ctypes helper <path> abi=1`.
- *Linux glibc floor.* The helper built on Ubuntu 24.04 needs `GLIBC_2.38` (`__isoc23_sscanf`, from libffi compiled against glibc 2.39 headers); `dist`
  records the highest required symbol version in `BUILD.txt` (`glibc: not measured` when `objdump` is missing). Owner decision Q9: documented as is;
  release helpers are not built on an older-glibc system. On an older glibc `import ctypes` raises the loader's `ImportError` and the rest of pyJVM works.
- *Windows.* The helper imports `KERNEL32.dll`, `ntdll.dll`, `VCRUNTIME140.dll` and two `api-ms-win-crt-*` libraries and shares the C runtime's `errno`
  with `ucrtbase` (default CRT linkage, not `crt-static`). `VCRUNTIME140.dll` is believed to be loaded already in any JVM process (`jvm.dll` imports it);
  that was observed on the test machine only, not on a clean host.

**What is vendored and under which licences.** `rust/vendor/` (548 files, 6.6 MB, committed whole and unedited; `rust/.cargo/config.toml` replaces
crates-io with it, `rust/.gitattributes` marks it `-text`) holds `libffi-sys` 4.2.4 (which carries libffi 3.6.0, MIT-style), `cc` 1.13.0,
`find-msvc-tools` 0.1.17 and `shlex` 2.0.1 (all MIT OR Apache-2.0). Every cargo run is offline and locked. `THIRD_PARTY_LICENSES` sections 4 and 5 name libffi,
the four crates and PyPy (MIT); CPython's `Lib/ctypes` and `_layout313.py` are PSF; the helper and the Java classes carry the runtime's licence id.
`_ctypes_test.c` (ticket 19) is CPython's, fetched with `git show` into the native cache and never shipped or committed.

**Platforms.** Verified: Windows x64 and Linux x86-64 (Ubuntu 24.04), on all three lanes. Not built, loaded or run by anyone: `linux-aarch64` and
`macos-aarch64` (libffi's aarch64 back ends are compiled by nobody and the runtime does not boot there); `import ctypes` there would be the helper's
`ImportError`. No CI job ran: the workflow files cannot be pushed from here, so nothing in this section is a CI result.

**Cost.** The package's 16 modules (`__init__` and 15 submodules) are compiled at build time into `.cls` entries bundled beside the runtime (`ClassCache.bundle`, used only for an exact
source digest); nothing of ctypes compiles at the first import. The runtime build also ships the precompiled lane stdlib jar (ticket 10c). Measured
(`work/n6/ctypes/import_cost.md`, `ConformanceMain`, one run each, empty cache): a cold whole-process `import ctypes` takes 0.5-0.6 s. The drop to about 0.5 s comes from the
precompiled stdlib jar of ticket 10c: bundling the package alone still measured 45-60 s cold (`import_cost.md`, the cold columns: 45-60 s for
`import ctypes`, 25-47 s for `import _ctypes`), because the stdlib modules the package imports were still compiled in the JVM. The build takes 2.2 s (Windows) and 1.2 s (Linux) longer for the precompilation. A call costs 60-74 us in the stress
loop (one `strlen(c_char_p(...))` plus one `byref` call per iteration; `stress.md`).

**Behaviour that differs from CPython (documented, by design).**
- *No CPython C API.* `pythonapi` exists as a `PyDLL` over `sys.dllhandle` (Windows) or `dlopen(NULL)` (Linux); attribute lookups of `Py*` names fail with the
  normal `AttributeError`, and calling a function made with `FUNCFLAG_PYTHONAPI` at a real address raises `NotImplementedError: pyJVM has no CPython C
  API: <name> cannot be called through ctypes`. `PyObj_FromPtr`, `Py_INCREF` and `Py_DECREF` are absent. A `PYFUNCTYPE` made from a Python callable runs
  the callable (`cast`, `string_at`, `wstring_at`, `memoryview_at` work that way). `ctypes.call_function` (3.14+) with `paramflags` out parameters passes
  the arguments as given, and a Python-API call reports address 0 in its audit event.
- *`from_buffer`* works when the source is a ctypes object, an `array.array` (Q1b T8), or a `memoryview` over one. The result shares the array's
  elements (`addressof(x) == a.buffer_info()[0]`) and keeps its own view of the array, which is a buffer export: while the result is reachable
  the array refuses to resize with CPython's `BufferError`, so its native block never moves under the pointer. A result dropped without its view
  being released keeps the array locked until the collector has seen the view (the "collect first" rule of array resizes makes this invisible
  except under `-XX:+DisableExplicitGC`). The first share moves a heap-backed array to native storage once; a write by another thread
  during that move is not lost (the move flags itself and fences, and a heap write that may have missed the copy repeats under the array's
  monitor). An array that never had storage shares CPython's static non-NULL empty buffer (its `buffer_info()` stays `(0, 0)`).
  `from_buffer_copy` of an array copies through its view and leaves it where it is. For `bytearray`, `mmap` and views over them
  it raises `TypeError: pyJVM cannot share the memory of '<type>' with ctypes; use from_buffer_copy()` (a read-only source keeps CPython's `underlying buffer
  is not writable`), because `bytearray` is not native memory. A buffer shorter than the offset plus the instance's field extent is refused where
  CPython reaches past it. `from_buffer_copy` works for every source. `multiprocessing.sharedctypes` therefore cannot work; it does not even import today,
  because `multiprocessing.heap` needs `mmap`. `cast(bytes_obj, T)` and a `bytes` argument give C a native copy owned by that `bytes` object: a
  callee that writes through the pointer changes the copy, not the Python object, a large `bytes` keeps a same-sized native copy while it lives, and
  the pointer stays valid as long as the `bytes` object (including a literal: ticket 14c gives each constant one object per code object).
- *Complex types* (`c_float_complex`, `c_double_complex`, `c_longdouble_complex`; 3.14+, Linux only) do not exist: their codes are rejected, so `ctypes`
  does not define the names.
- *`py_object`* stores an id from a process-wide weak table, never an address; an id is not dereferenced; reading id 0 or a collected object raises
  `ValueError: PyObject is NULL`. Code that treats the slot as a `PyObject*` does not work.
- *A callback that raises*, or whose result cannot be converted, is reported through `sys.unraisablehook` with the lane's text (`Exception ignored on calling
  ctypes callback function ...` on 3.13, `... while calling ...` on 3.14+; object `None`) and returns **zero** to C; CPython returns an uninitialised
  value. `SystemExit` in a callback is reported, never exits the process. A callback with a `c_char_p`/`c_wchar_p` result keeps its converted result
  for the life of the process and warns `memory leak in callback function.` as CPython does.
- *Lifetime is GC-timed.* A callback's closure and an owned memory block are freed when the Python object is collected (a `Cleaner`), not at the moment
  of the last reference. Tests and cases poll (`gc.collect()` and a 50 ms sleep, bound 10 s). In straight-line code a pyJVM frame keeps the object created at every call site
  reachable until the frame returns (rebinding or `del` does not free it; in a loop the slot is reused), so `del cb` does not free a callback, or run a
  `__del__`, until the function returns (`stress.md`). A callback called after it was freed is as undefined as in CPython (a stub that happens to survive writes zero).
- *Callbacks on threads C made* (Q1c C1). Creating the first callback object sets `SyncSupport.MT` for good (see "Who sets `SyncSupport.MT`"), so
  a thread made by `CreateThread` or `pthread_create` whose start routine is a callback and the main thread can mutate one list, dict, set,
  bytearray or instance without lost updates (`ctypes_callback_cthread`). A call on a thread Python did not start (not the main thread, not a
  `_thread` thread, no Python frame below it) gets its frame stack and tracing state for the call only and drops them afterwards, so
  `sys._current_frames()` and `PyRuntime.FRAME_STACKS` keep no entry per C thread that ever called back; a nested callback on that thread leaves
  the cleanup to the outermost one. `threading.current_thread()` there is a `_DummyThread`, as in CPython. Test hooks: `_multi_threaded()`,
  `_thread_states()` (`tests/test_ctypes_callback_threads.py`).
- *No SEH conversion.* A Windows structured exception in a callee is not turned into `OSError`; an access violation ends the JVM. Likewise **a wild
  pointer or a wrong address ends the JVM with an `hs_err` file** on both OSes (CPython crashes too, and a borrowed `from_address` block cannot be checked);
  freed owned blocks are checked and raise `RuntimeError: _pyjvm_rawffi: use of freed memory`. `ctypes.set_exception` (CPython's SEH event, `callproc.c`) is never raised.
- *Packed structures by value on Linux* (a `_pack_` or otherwise unaligned structure passed or returned by value) misbehave exactly as on CPython
  3.13-3.15, because libffi 3.6.0 classifies by aligned element offsets (wrong sums, or a SIGSEGV); no refusal and no workaround (decision C1). Windows is
  right. No test passes a packed structure by value on Linux.
- *`_ctypes` is a package here.* It has `__path__ == []` and each imported submodule (`array`, `basics`, `builtin`, `dll`, `dummy`, `function`, `pointer`,
  `primitive`, `structure`, `union`, `_lane`, `_compat`, `_cfield`, `_layout_pyjvm`, `_layout313`) is a visible attribute and shows in `dir(_ctypes)`; it has no
  `__file__`. On 3.14+ `from _ctypes import pointer` therefore finds the submodule. While one thread runs `_ctypes`'s body for the first time (only when it is
  not bundled), a second thread doing `from _ctypes import X` directly can see the half-built module, because it is in `sys.modules` without `__spec__`
  (as with `CjkSource`); `import ctypes` is serialised by its module lock. `_ctypes.__version__` and the other lane rows follow `lane_rows.tsv`.
- *`sys.dllhandle`* (Windows) is `GetModuleHandleW("jvm.dll")` as an int; `nt._LOAD_LIBRARY_SEARCH_DEFAULT_DIRS` and `_LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR` exist.
  `dlopen` defaults to `RTLD_NOW | RTLD_LOCAL`; `os.RTLD_LOCAL` and `os.RTLD_GLOBAL` do not exist on pyJVM (the `_ctypes` values are used).
- *Last error.* `FormatError()` with no code (and `WinError()`) reads ctypes' saved last-error copy (the helper's per-thread value), not the thread's live
  `GetLastError()`; after a `use_last_error` call the two can differ from CPython. No Java code reads the live value for ctypes: `errno` and the last error are
  swapped only inside the helper's call and closure trampoline. `use_errno` works for `ucrtbase` functions and, as in CPython, not for `msvcrt` ones.
- *Layout.* Struct and union layout is computed in Python (CPython's `_layout.get_layout` on 3.14+, the `_layout313` copy on 3.13) and handed to the primitive
  module; Java computes none. `?` and `v` bit-fields follow CPython (the whole storage unit), not PyPy. The `(size, alignment)` form of `Structure` raises
  `MemoryError` for a small struct with more than 1024 zero-size array items. On 3.13 a failed `setattr(S, '_fields_', ...)` still replaces `_fields_`,
  as CPython 3.13 does. The 3.13 differences of `PATCHES.md` (a bit field past its own type's width, a negative offset in a union, a union subclass whose
  inherited fields reach past its `sizeof`) are listed there with their causes.
- *Other documented rows* (`PATCHES.md`, "Differences from CPython that stay"): since Q1 T1 `byref(x)` and every `from_param` result that is not the argument
  itself are instances of one class, `_ctypes.CArgObject`, as in CPython (a Python class with slots: the slot names show in `dir()`, the class is
  mutable, the runtime's own texts (`__dict__`, weakref, memoryview, iteration, indexing, `len`) name it without its module; `POINTER(T).from_param(None)` is None; case `ctypes_cargobject`); a ctypes instance stored into a bit field sets only the field's bits; strided slices of
  multi-byte items of a ctypes view raise `NotImplementedError`; `from_param` and `byref` take CPython's texts.
- *Audit events.* `ctypes.*` is no longer in the "not raised" list above: `ctypes.dlopen`, `dlsym`, `addressof`, `cdata`, `cdata/buffer`, `string_at`,
  `wstring_at`, `memoryview_at`, `get_errno`, `set_errno`, `get_last_error`, `set_last_error`, `call_function` (3.14+) and the two `create_*_buffer`
  events of `Lib/ctypes` are raised with CPython's argument shapes. Not raised: `ctypes.set_exception` (Windows SEH, which pyJVM does not convert), `ctypes.dlsym/handle`
  (CPython raises it in `_ctypes.dlsym(handle, name)`, `callproc.c`; pyJVM's `_ctypes` has no such function) and `ctypes.PyObj_FromPtr` (the function is absent).
  There is no `ctypes.seh_exception` event in CPython.

**Runtime gaps found while building it** (none fixed in the ticket that found it unless stated; each is a pyJVM runtime difference outside `_ctypes`).
- `typeMro` takes the builtin base from the first MRO class that has one, so a metaclass combined with a plain `object` mixin loses `type`
  (`class MixB(PO, M)` with `class M(type)` and `class PO(object)` gives `[MixB, PO, M, object]` and `issubclass(MixB, type)` is False; CPython:
  `[MixB, PO, M, type, object]`); `type.mro()` is missing; `__delete__` of a property subclass is ignored and class `setattr`/`delattr` skips a metaclass data
  descriptor (the package works around both); `type(c_int)` names `type` in error texts where CPython names `_ctypes.PyCSimpleType`.
- Texts: a list `IndexError` says "index out of range" (CPython: "list index out of range"); `len(None)` says "object has no len(): NoneType" (CPython: "object
  of type 'NoneType' has no len()"); a missing positional argument says "missing required positional argument" (CPython: "missing 1 required positional argument:
  'x'"); `A() + 1` on a plain class says "numeric operand required: X" (CPython: "unsupported operand type(s) for +: 'X' and 'int'");
  `_pyjvm_rawffi.dlsym(h, 5)` says "function name must be str, not int" (CPython: "dlsym() argument 2 must be str, not int").
- Numbers and types: (ticket 21 fixed `int()` of a float beyond the 64-bit range, which clamped: `int(1e19)` gave 9223372036854775807;
  Q1 T2 made `float()` and mixed arithmetic of a huge int raise CPython's OverflowError, and int / int exact and correctly rounded);
  `hasattr(bool, '__index__')` is False although `operator.index(True)` works.
- Memoryview (open after ticket 20a, which made a multi-dimensional `cast`, indexing, hash and the error texts follow CPython again): a `cast` to a 0-dimensional
  view raises `NotImplementedError` (pyJVM only); a stepped slice of a multi-dimensional view raises `NotImplementedError`; a stepped slice of a 1-D typed view
  can be hashed where CPython raises `ValueError`, and so can a read-only view of an `array.array` (`hash(memoryview(a).toreadonly())` hashes the bytes; CPython
  raises `TypeError: unhashable type: 'array.array'` for the formats B and b, `ValueError` for the others). Both are older than N6. A view of an `array.array`
  has the array's format and item size, is writable (as CPython's), and counts items (Q1 T3); `cast('@x')` reports `x` as its format where CPython keeps the `@`.
  An `array.array` refuses to change its size while a view of it is exported (`BufferError: cannot resize an array that is exporting buffers`,
  Q1 T4, case `array_export_resize`): every `memoryview(a)` and `a.__buffer__()` is one export, shared by the views derived from it, that
  `release()`, the end of `with` and `a.__release_buffer__(v)` end at once. Difference: pyJVM has no reference counts, so a view dropped
  without `release()` ends its export only when the collector clears it. So a resize that finds an unreleased export always runs one
  `System.gc()` first (no `__del__` or weakref callback runs there) and raises only if an export is still live after it: a dropped view
  (a temporary such as `len(bytes(memoryview(a)))`, `del m`, a view made in a helper that returned) never gives a false `BufferError`.
  The price is one collection per refused resize, and per resize after a view was dropped without `release()`: about 4-8 ms on a
  small heap, more on a big one. Measured on Windows 3.15 (T4 review probes): `f.write(memoryview(a).cast('B')); del a[:]` 200 times
  in a row succeeds 200 of 200 at 7.4 ms per iteration (CPython: microseconds); 50 refused appends with a live view cost 7.6 ms each;
  with 3M live tuples the same flush loop costs about 60 ms per iteration (and `gc.collect()` about 270 ms). Exception: under
  `-XX:+DisableExplicitGC` the collection does nothing, so a dropped view keeps the array locked until something else collects. One more: `remove()` collects before its `__eq__` loop, so a view that an `__eq__` makes and drops
  during that loop can still give a false `BufferError`.
  Releasing views (`release()`, `with memoryview(a) as m:`) avoids the cost. A view that is still reachable, also one a running frame
  keeps without a name, locks the array where CPython would not. A new export (with its length) and a resize are one step under the array's
  monitor, so with no GIL a view's length is the array's while it lives.
  A `bytearray` does the same since Q1b T12 (case `bytearray_export_resize`): `memoryview(ba)` and `ba.__buffer__()` are exports
  (`PyByteArray`'s weak registry, the same collect-first rule and cost), and `append`, `extend`, `insert`, `pop`, `remove`, `clear`,
  `take_bytes` (3.15), `+=`, `*=`, `del`, a length-changing slice assignment, `__iadd__`/`__imul__`/`__setitem__`/`__delitem__` and
  `bytearray.__init__` of a subclass raise `BufferError: Existing exports of data: object cannot be re-sized` where CPython does (also an
  empty extended-slice deletion; not an empty growth, a same-length slice or an item write). `extend` converts every item before the check
  (a bad item appends nothing). Not covered: `BytesIO.getbuffer()` exports (`write`/`truncate`/`close` while one lives succeed on pyJVM;
  CPython raises `BufferError`); a temporary view inside an expression of a frame that is still running can stay reachable
  (`x = (ba == memoryview(ba))` at module level keeps `ba` locked until the module code ends).
- Names: on 3.13 an unbound global `COMError` in exec'd code resolves to a builtins-module class instead of raising `NameError`; `os` lacks `RTLD_LOCAL`/`RTLD_GLOBAL`.
- `sys.version` on Windows has no `MSC v.` part, so `ctypes.util._get_build_version()` gives 6 and `find_msvcrt()` / `find_library("c")` return `msvcrt.dll`
  where CPython returns `None` (and CPython's `test_win32.test_SEH` is skipped). `sys.getwindowsversion` exists on Windows since Q2 G2-1 (CPython's `test.support.os_helper` needs it).
- Minor texts (spike, ticket 20 lists them): `types.GenericAlias(list)` says `unsupported builtin constructor GenericAlias` (CPython: `GenericAlias expected 2 arguments, got 1`);
  `memoryview(object())` lacks CPython's `, not 'object'` suffix; `sys.winver` does not exist on Windows (ctypes does not use it).
- Constants (ticket 14c, still open): empty results of slicing or `*0` are new objects where CPython uses the singletons; `co_consts` does not list constants;
  3.13 `~True` gives no `DeprecationWarning`; str constants are interned JVM-wide; texts: `7//0` gives the 3.13 message on 3.14+, the unary-minus `TypeError`
  lacks quotes, and `1 << -1` raises `ZeroDivisionError` instead of `ValueError`.
- Crashes and hangs found by CPython's own tests (ticket 19, `cpython_tests.md`), fixed in ticket 21: `test_numbers` `test_int_from_address`,
  `test_float_from_address` and `test_char_from_address` ended the JVM on both OSes, because `array.array.buffer_info()` returned a made-up number
  (an identity hash times 16) that `from_address` then read. An array now keeps its elements in a Java `byte[]` until `buffer_info()` is called and in a
  native block (`Arena.ofAuto`, 16-byte aligned, freed with the array) from then on, so the address is real and writes through ctypes and through the array
  see each other, as in CPython (`ArrayData`). As in CPython, the address changes when the array grows past its capacity, and reading it afterwards, or after
  the array is gone, is undefined. `buffer_info()` of an array that never had storage is `(0, 0)`, as CPython's. `from_buffer` of an `array.array`
  shares that block since Q1b T8 (see *`from_buffer`* above). `test_as_parameter.test_recursive_as_param` looped forever in `_conv_param`; the undeclared-argument path now stops after 100000
  `_as_parameter_` links with `RecursionError: maximum recursion depth exceeded while processing _as_parameter_` (CPython 3.14+: ConvParam's recursion
  check, whose message starts with a C stack size, `Stack overflow (used N kB)`; CPython 3.13 has no check there and dies of a stack overflow).
- Tooling: `tools/stdlib_status.py` `probe_one` labels a module `runtime-error` when its import raises `ImportError` even if CPython fails the same way (`_ios_support`
  on non-Apple hosts); `_pyrepl.windows_console` on 3.15 needs `unicodedata`. Fixed in this group: constants are one object per code object (ticket 14c), a
  metaclass `__mul__`/`__rmul__`, `slice.indices`, `__module__` of a class made by `type(...)` taken from the calling frame, and `__buffer__` consumers (ticket 9).

**CPython's own `test_ctypes`** (3.15 lane, both OSes, file by file, `cpython_tests.md`): `_ctypes_test.c` is built unmodified against test-only stub headers
(`tests/native/ctypes_test_stub/`) by `tools/build_ctypes_test.py` into the native cache (never shipped); 58 files, of which the ones that pass completely are pinned in
`tests/test_ctypes_cpython.py` (skipped with a reason when the corpus or a C compiler is missing, a failure under `PYJVM_REQUIRE_CTYPES_TEST=1`, which the full gates set). The
R4-01 acceptance "core cases pass" is met for that pinned list and for the repository's 13 ctypes cases, **not** for every file of CPython's group (i): the failing
tests are `from_buffer` on `bytearray` and views of one (the 1.7 refusal; `array.array` is shared since Q1b T8, but `test_frombuffer.test_from_buffer`
still fails: after `assertRaises(BufferError, a.append, 100)` the test's dropped views stay reachable, cpython_tests.md P9), the type flag words, the metaclass `__init__` validation details (`CArgObject`
identity was fixed in Q1 T1: `test_numbers`, `test_parameters` and `test_prototypes` now pass completely and are pinned), pickling a ctypes object (the state carries the raw
buffer), `__slots__`/`__mro__` of the ctypes classes, the pointer-type cache of custom types and the CPython-internals tests. `test_ctypes` on 3.13 and 3.14 was not run (the corpus imports only on 3.15).

**Tests.** Conformance cases (three lanes, both OSes; an OS-gated case prints `os.name` and passes on the other OS): `ctypes_dllhandle`, `ctypes_import`,
`ctypes_surface`, `ctypes_simple_types`, `ctypes_pointers_arrays`, `ctypes_structs`, `ctypes_libc_calls`, `ctypes_windows`, `ctypes_posix`, `ctypes_callbacks`,
`ctypes_buffers`, `ctypes_consumers`, `ctypes_runtime_gaps`, `ctypes_array_address` (ticket 21), plus `const_identity`. pytest: `tests/test_ctypes_helper.py` (the helper crate: exports, imports, build),
`test_ctypes_raw.py` (the primitive module), `test_ctypes_dl.py` (library loading), `test_ctypes_layout.py`, `test_ctypes_pyjvm.py` (pyJVM-only rows),
`test_ctypes_bundle.py` (every package module is a `bundled` hit), `test_ctypes_threads.py` (races, callbacks on a foreign thread, a million calls; `PYJVM_CTYPES_STRESS_LOOPS=10` for the long run) and
`test_ctypes_cpython.py`; `tests/test_import_runtime.py` checks that Windows never loads a `Posix*` class (and the reverse). Rules for anyone adding a ctypes test: every test or
case that starts a JVM takes a run-lock slot, has a timeout and `-XX:ErrorFile=<tmp>/hs_err_%p.log` and says whether an `hs_err*` file appeared; a wrong descriptor or pointer
ends the JVM, so a crash is a finding with its log; cases call `ucrtbase`/`kernel32` (Windows) or `CDLL(None)` (Linux) with fixed-result functions and never print an address,
a handle, a library path or a whole `dir()`; nothing waits for finalization without a bound; no test passes a packed structure by value on Linux.

**Not verified.** `linux-aarch64`, `macos-aarch64` and any CI job; a glibc older than 2.38 and a Windows host without `VCRUNTIME140.dll` already loaded;
AddressSanitizer for the Rust side (needs a nightly toolchain); closures with structure or float results; a released, prebuilt pyJVM (today every user builds the
runtime from a checkout with `javac`, a C compiler for SQLite and cargo for the helper, or copies `prebuilt/` made by `dist`); `test_ctypes` on 3.13 and 3.14; a Windows machine whose ANSI code page is UTF-8 and 8.3 short names (see "Windows code-page limit" in the native
library loader section above).

## Modules pyJVM will not provide (tier E messages, Q2 G2-12)

`UnsupportedModules.install(boot)` (called by `ImportSupport` right after `ExtFinder.install`) replaces the module global
`_find_and_load` of importlib's `_bootstrap` with a wrapper that calls the original. When the original raises an exception of
exactly the type `ModuleNotFoundError`, whose `name` is in the table and whose message is exactly `No module named '<name>'`, the
message is rewritten in place (the same exception object, `args == (text,)`, `msg`, `str()` and `name` as in CPython) to
`No module named '<name>' (not supported on pyJVM: <reason>)`. Every other exception passes through untouched. It is not a
meta-path finder: `importlib.util.find_spec(name)` still returns `None`, and a module of that name on `sys.path` still imports.

| Module | Reason in the message |
| --- | --- |
| `_testinternalcapi` | it exposes internals of the C interpreter that pyJVM does not have |
| `_tkinter` | pyJVM has no Tcl/Tk binding (`import tkinter` raises for `_tkinter`) |
| `readline` | no line-editing library is bound yet; planned over JLine |
| `_testcapi` | the C API test module; C extensions are track C of the native-extensions plan |

No reason holds the audit's implementation-detail marker words, so a skip text built from the message keeps its place in the
denominator (owner answer 10). `os.fork` and `os.forkpty` stay absent. The five proposed tier E names (`_tracemalloc`,
`_interpreters`, `_remote_debugging`, `_dbm`, `_gdbm`) are not in the table until the owner confirms their tier: adding one is one
table line. On 3.15 `traceback` swaps the message of any missing standard library module for its own text, so the native
`_missing_stdlib_info` module (`MissingStdlibInfoModule`, registered for 3.15 only) holds
`_MISSING_STDLIB_MODULE_MESSAGES`, built from the same table: `traceback` then prints the same line as `str(e)`.
Tests: `tests/test_tier_e_messages.py`.

## Native modules added in Q2 G2 (`cmath`, `_csv`, `_json`, `_hashlib`, `_bz2`, `_lzma`, `unicodedata`, `mmap`)

All are built in on both OSes (`__spec__.origin` is `built-in`, no `__file__`), registered in `ExtensionRegistry` and listed in
`work/q2/builtin_names_<os>.txt`; none is in `compiler.NATIVE_MODULES`, so the import goes through importlib's `BuiltinImporter`.
Texts that differ between 3.13, 3.14 and 3.15 are branched on `LangVersion.atLeast` and were measured on the lane interpreter.
The audit state of each is in `work/q2/audit/GAPS.md`; the tickets and their review rounds are in the "Q2 G2-n" notes of `HANDOFF.md`.

- **`cmath`** (`CmathModule`, `CmathTables`): a function-by-function port of `cmathmodule.c`, with the C errno emulation, the special
  value tables (3.13 differs from 3.14 in 8 cells and in `_Py_c_quot`) and a fdlibm `asinh` (`MathModule`'s is imprecise).
- **`_csv`** (`CsvModule`, `CsvDialect`, `CsvReader`, `CsvWriter`): the dialect registry and field limit live in a per-module
  `State`; `Dialect.__new__` is a closure that carries it, so re-importing the module leaves no old state alive.
- **`_json`**: the scanner and encoder speedups. The recursion limit is a fixed per-lane depth (CPython's Windows values), not
  the JVM stack's.
- **`_hashlib`** (`HashlibModule`, `HashlibHmac`, `HashlibKdf`): the constructors over the shared digest engines, HMAC as RFC 2104
  (the JDK's `Mac` rejects empty keys), in-house PBKDF2 and scrypt. Not supported: md5-sha1, ripemd160, sm3. scrypt refuses a
  memory need above 1 GiB.
- **`_bz2`, `_lzma`**: vendored sources, never a jar: Apache Commons Compress 1.28.0 (bzip2 package, shaded to
  `pyjvm315.vendor.bzip2`) and XZ for Java 1.13 (shaded to `pyjvm315.vendor.xz`), placed by `tools/vendor_java.py` from an archive
  whose hash `VERSION` fixes; the licences are in `THIRD_PARTY_LICENSES`. The bzip2 copy carries the libbzip2-style early checks
  listed in its `PATCHES`. Decompression runs through `CodecPump` (one virtual thread per decompressor, a look-ahead of
  `max_length + 1`). Differences from liblzma that XZ for Java cannot express raise `LZMAError`: filters `MF_HC3/BT2/BT3`,
  `nice_len < 8`, an encoder dictionary above 768 MiB, `.xz` check ids other than 0, 1, 4 and 10, lzip input. A whole LZMA2 chunk
  (up to about 64 KiB) is read before it decodes, so `max_length` output and corruption inside a chunk arrive late.
- **`unicodedata`** (`UnicodedataModule`, `UnicodeTables`, `UnicodeNormalizer`, `UnicodeNames`, `UnicodeSegments`): the data of
  Unicode 15.1, 16.0 and 17.0 (one per lane) comes from the committed tables `runtime/pyjvm315/runtime/ucd/ucd-<version>.bin`
  (674 KB in all), written by `tools/unicodedata_gen.py` from each lane's CPython. `str` predicates and case mappings still use the
  JDK's `Character` data, so they do not follow the lane's Unicode version (`test_method_checksum`).
- **`mmap`**: anonymous and file mappings over FFM on both OSes; the bounds are checked in Java before any native access.
- **Also changed by this group**: `sys.getwindowsversion` (Windows), `os.sched_*` (Linux), `sys.executable` is `''` until a launcher
  exists (see the paragraph under "sys" above), and the decode error handlers re-read `exc.object` as CPython does.

## unittest and CPython's test modules

`import unittest` works under pyJVM and a `TestCase` suite runs end to end: `unittest.main()`, `python -m unittest`,
discovery, `TextTestRunner` output and tracebacks, `assertRaises`/`assertRaisesRegex`, `subTest`, `skip*`,
`expectedFailure`, `setUp`/`tearDown`/`setUpClass`. The differential cases are `tests/conformance/unittest_basic.py`,
`unittest_subtests.py` and `support_helpers.py` (all pass on the 3.15 lane; `support_helpers` needs CPython's `Lib/test`
and prints `test.support unavailable` without it). `test.support` imports and its common helpers work
(`import_helper`, `os_helper` incl. `temp_dir`/`EnvironmentVarGuard`, `warnings_helper`, `swap_attr`, `captured_stdout`,
`cpython_only` - skipped, because `sys.implementation.name` is not `cpython` - and `check_impl_detail`).

Supporting runtime work: `time.struct_time`, `gmtime`/`localtime`/`mktime`/`strftime`/`asctime`/`ctime` (and
`strptime` through `_strptime`; the zone of a `gmtime` struct is `GMT` on Linux, as in CPython on glibc, and `UTC` on Windows), `os.scandir` as a context-manager iterator, `sys.modules['__main__']`, assignable
`tb_next`, `f_globals` of traceback frames, exception matching by class identity (same-named classes in different
modules no longer clash), importable shells of `_posixsubprocess`, `fcntl`, `pwd`, `grp` (every operation raised when
this was written; they are real on Linux since N1/N2; the shells were removed with the `PYJVM_POSIX_FDS=nio` switch in N0 ticket 14), and the
wait-status helpers of `os`.

### Running a CPython test module

```
PYJVM_CPYTHON_LIB=/path/to/cpython/Lib \
PYJVM_CACHE=/tmp/pc PYJVM_BUILD_CACHE=/tmp/bc \
python3.15 tools/run_cpython_test.py [-v] [-k PATTERN] [--jvm-only|--cpython-only] test_bool test_tuple ...
```

`libregrtest` itself is not used (it needs `faulthandler`, subprocess workers and `signal` features pyJVM lacks).
`tools/pyjvm_regrtest.py` is the in-process runner: it imports `test.<name>`, runs its unittest suite and prints one
`RESULT <test id> <ok|FAIL|ERROR|skipped|expected failure|unexpected success>` line per test. `run_cpython_test.py`
runs it under CPython and under pyJVM (self-hosted build, `RunTest` main class) and prints every test whose status
differs plus `N tests match, M differ`. The corpus defaults to `$PYJVM_CPYTHON_LIB`.

Current state (3.15 lane): across `test_bool`, `test_tuple`, `test_sort`, `test_copy` and `test_struct` 141 of 220 tests have the same status as under CPython. When that was measured, starting a test module cost minutes the
first time (stdlib modules were compiled at run time by the self-hosted compiler). Since N6 ctypes ticket 10c the runtime build ships the lane's `Lib` precompiled
(`pyjvm315/runtime/stdlib/stdlib<major><minor>.jar`), so only modules outside it (the `test` package itself, or a `Lib` that differs from the build's) compile at run time; later runs reuse `PYJVM_CACHE`. (That count was measured before C1 and was not repeated.)

Network-facing modules run behind a guard. `tools/pyjvm_regrtest.py` itself sets no `use_resources`, so every resource counts as enabled; the
guard `work/c1/regrtest_guard.py` (a wrapper around it) sets regrtest's list without `network`, `urlfetch` and `cpu` before the test module is
imported, deselects the tests that bind a wildcard address, and refuses `-u network`. `test_socketserver` calls `requires("network")` at import;
for that module only, a call made from the module itself is let through (it binds `localhost` port 0). `test_above_fd_setsize` runs alone and
last, with `cpu` on. The two `test_httpservers` `test_get` tests that hang on pyJVM (an unreferenced `HTTPResponse` is not closed) are
deselected on the pyJVM lane only.

The C1 rerun of the N3 network modules on Linux, 3.15 lane (`work/c1/cpython_reruns.md`: per-module before and after counts, and one
labelled line for each test that still differs):

| module | tests that match CPython, N3 | tests that match CPython, C1 |
|---|---|---|
| `test_asyncio.test_selector_events` | 127 of 131 | 131 of 131 |
| `test_asyncio.test_sock_lowlevel` | 0 of 45 (import failed) | 45 of 45 |
| `test_asyncio.test_server` | 3 of 13 | 13 of 13 |
| `test_asyncio.test_streams` | 60 of 75 | 68 of 75 |
| `test_asyncio.test_base_events` | 88 of 118 | 113 of 118 |
| `test_asyncio.test_unix_events` | 82 of 90 | 84 of 90 |
| `test_asyncio.test_sendfile` | 54 of 66 | 54 of 66 |
| `test_asyncio.test_events` | 224 of 294 | 230 of 294 |
| `test_socketserver` | 22 of 28 | 22 of 28 |
| `test_httpservers` | 83 of 103 | 92 of 103 |
| `test_httplib` | 120 of 150 | 125 of 150 |

The "N3" column is derived from N3's pass/fail/error/skip counts (`work/n3/cpython_test_*.md`); a test that is skipped or deselected on both
lanes counts as a match, and the 22 `test_events` tests deselected on both lanes are in the 294.

The `test_socket` classes `GeneralModuleTests` (76 of 79 before, 77 now), `TestUnixDomain`, `ThreadedVSOCKSocketStreamTest` and `TestExceptions`
now match except `test_dealloc_warn` and `test_weakref`, and `test_above_fd_setsize` matches (4 of 4). Match counts rose in 12 of the 16 rows
of `work/c1/cpython_reruns.md` (the VSOCK class included). Across all the modules above, what still differs is: `ssl` (61 tests), `fork` (11),
`sys.executable` (27), the `idna` codec (19), GC timing (no `ResourceWarning`, no refcount-driven close; 12), `gc.get_referrers` (1), the C `_asyncio`
family and multiprocessing (5), and two tests that fail because an instance answers `__qualname__` with its class's qualname
(`test_coroutine_like_object_debug_formatting`, `test_handle_repr`; inferred from code, see Known gaps). Four U3 expectations fell short
(`co_flags` 15 to 14, `__bytes__` 7 to 6, coroutine names 2 to 1, function repr 1 to 0); `work/c1/cpython_reruns.md` names the tests. The `os` row of
`STDLIB_STATUS.md` did not change after the regeneration: it still lacks the `CLONE_*` constants.

### Known gaps

- `unittest.mock` imports and the basics work (`Mock`/`MagicMock`, `call` assertions, `side_effect`, `patch`, `patch.object`,
  `patch.dict`, `Mock(spec=...)`; `tests/conformance/unittest_mock_basic.py`). Since C1 `create_autospec` of a function and of a
  code object, `mm.__getitem__.return_value` and a `__repr__` assigned on a mock work (probe at c1 d45f12d, 3.15, and the
  cases `unittest_mock_basic`, `code_type_dir`). `isinstance(MagicMock(spec=Thing), Thing)` is still False (`isinstance` ignores `__class__`).
- `_typing` is built from embedded Python source (`TypingSource.java`) and shares the runtime's own `Generic` (the
  implicit base of PEP 695 classes), so the pure-Python `typing` imports on the 3.13 and 3.15 lanes. On Linux no
  import-only shell is left: `_socket` is real since N3, and `fcntl`, `pwd`, `grp`, `resource` and `_posixsubprocess` since N1 and N2
  (see "POSIX native layer"; the `PYJVM_POSIX_FDS=nio` switch that kept their shells was removed in N0 ticket 14).
- No `faulthandler`, no `ssl` (`_ssl`), no `os.fork`, no `unicodedata` (so no `idna` codec). `_socket` is real on Linux (loopback and `AF_UNIX`
  only were tested; see "Sockets (N3)" for its limits), but Windows still has the small Winsock subset below. `fcntl`, `termios`,
  `pwd`, `grp`, `resource`, subprocess spawning and `os.waitpid` are real on Linux, but tests that spawn interpreters
  (`script_helper`) still cannot run, because `sys.executable` is the string `"pyjvm"` (see "Processes").
- Test modules that depend on CPython internals (`sys.getrefcount`, `gc` tracking, `_testcapi`, bytecode, `marshal` of
  code objects) report those tests as errors or skips; the differing ones are listed by `run_cpython_test.py`.
- `f_globals` of a live frame is the live module dict (`f.f_globals is globals()`). Traceback entries are separate frame
  objects, so `tb.tb_frame is sys._getframe()` is still False, and frames have no `f_builtins`.

**Gaps found during C1** (full list with IDs C1-F1..F10 and the reviewers' details: `work/c1_plan.md` section 7). Items not marked (r) were
measured at the end of C1 on the 3.15 lane against CPython 3.15 with a probe script (`E:\pyjvm-work\c1\t18\probe_gaps.py`,
not in the repository; 106 rows; 89 differed and 17 matched, and the matching rows are not listed); (r) items are as the ticket reviews recorded them (plan section 7) and were not
re-measured. The probe showed these earlier entries fixed: `delattr` hooks and mock's `_mock_set_magics`, metaclass `__setattr__`,
`del d['nope']`, `VO.__new__`, `class D(MyInt, Enum)`, `functools.singledispatch(method)`, `bytes.maketrans`, `C.__name__` shown in
`C.__dict__`, `(1).__ne__`/`b'x'.__add__`/`bytearray().__iadd__` as `hasattr` names; a `staticmethod` subclass keeps its type (`sm subclass type kept` matches).
- **Builtin values and types.** `getattr(1, '__add__')`, `[].__len__()`, `None.__repr__()`, `(5).__reduce_ex__`, `[1].__reduce_ex__`,
  `ValueError(1).__reduce__` raise `AttributeError`; `ValueError.__str__ is ValueError.__str__` and `Exception.__str__ is BaseException.__str__`
  are False; `'count' in tuple.__dict__` and `'bit_length' in dir(int)` are False; `vars(dict)['fromkeys']` prints as a built-in method of a type object;
  `list.__class_getitem__` is missing. `type.__bases__`, `type.mro` and the unbound `type` methods are missing, so
  `issubclass(int, collections.abc.Hashable)` and `typing.get_origin(type[int]) is type` are False. Error texts for type operands
  (`int.nope`, `len(int)`, `int + 1`, `-int`) and for `int += None` differ; an unhashable dict key gives the 3.13 text on every lane;
  `sys.getsizeof` with a non-int `__sizeof__` has another text; `os.supports_dir_fd`, `supports_follow_symlinks`, `supports_effective_ids` are
  empty and `os.mknod` is absent.
- **Class objects.** An instance answers `__qualname__` with its class's qualname (CPython: `hasattr(C(), '__qualname__')` is False), so asyncio's
  `_format_coroutine` and `_format_callback` print `CoroLike()` and `partialmethod()`; this fails `test_coroutine_like_object_debug_formatting` and
  `test_handle_repr` (C1 ticket 11 incomplete; the cause is inferred from `PyRuntime.java`, where the class namespace keeps `__qualname__` and only
  `classDictView` hides it, and was not run on pyJVM). A class `__dict__` and `vars(type(int))` are a plain `dict`, not a `mappingproxy`, and lack `__dict__`, `__weakref__`,
  `__firstlineno__` and `__static_attributes__`; `pprint` of a nested `mappingproxy` recurses; a `__qualname__` set in a class body is ignored;
  `repr(Color)` of an `enum.Enum` ignores the metaclass `__repr__` (the same for `str`, `hash`, `==` of a class (r)); `hasattr(MyEG, 'derive')` is False;
  `'__init__' in OSError.__dict__` is False; `ValueError.__init__` prints with the wrong owner; `ValueError.__new__(KeyError)` is not rejected;
  an ABC with abstract methods can be instantiated; a `property` subclass has no `setter`; a `classmethod` subclass has no `__get__`; native classes
  (`deque`, `OrderedDict`, `array`, `_thread.lock`) accept `__name__` assignment; user classes named `StopIteration`, `GeneratorExit` or
  `SystemExit` are treated as the builtins by exact-name checks (r); `__class__` assignment is unsupported; `object.__setattr__(cls, ...)`
  with a hook on the metaclass is accepted; a `typing.NamedTuple` or `TypedDict` class body fails on 3.14 and 3.15 with
  "function has no attribute '__builtins__'".
- **Exceptions.** `copy` and `pickle` of a builtin exception instance fail; `str()` of a `SyntaxError` built with a location tuple, and of a
  subclass of a Unicode error without its own `__str__`, gives the args tuple; a self-referencing list in `repr`, in an exception argument or in
  `pickle` recurses (no `Py_ReprEnter` guard). C1-F1..F4 (assert-failure traceback, `del (a[await x], b)`, `__context__` inside generator handlers),
  C1-F8 and C1-F9 (r).
- **Compiler.** Nested lambdas that read an outer lambda's parameter work since Q1b T5 (case `lambda_nested_closures`: a lambda holding a lambda,
  genexpr or comprehension gets an environment, also at module level and in a class body). Still different from CPython: a comprehension whose nested
  lambda or genexpr reads a comprehension target or an enclosing local runs as a generator expression, so a `:=` in it does not bind outward, a
  `StopIteration` raised inside becomes `RuntimeError` and the traceback has an extra `<genexpr>` frame; a `:=` in a genexpr does not bind in the
  enclosing scope; the `UnboundLocalError` wording differs.
- **Functions, code and generators.** `co_freevars` omits pass-through variables; `del code.co_flags` and `del gen.__name__` raise `TypeError`;
  `code.replace` accepts `co_flags` only; a genexpr's `co_qualname` is `<genexpr>`; `dir(types.FunctionType)` and `dir(types.MethodType)` lack
  `__code__` and `__func__`; `types.CodeType.co_name` is not a member descriptor; `isinstance(bound_method, types.MethodType)`,
  `isinstance(x, types.MethodWrapperType)` and `WrapperDescriptorType` are False; `math.sqrt.__module__` raises; `len.__reduce__ == len.__reduce__` is
  False; `int.from_bytes.__reduce__()` is the bare name; builtin methods of a subclass instance are bound to the payload (`L().append.__self__` is a `list`);
  argument-binding errors of Python functions name the Java method (`__py_nested_0___init__() missing required positional argument`); `compile()` of a
  `yield from` inside a conditional comprehension crashes (r); `co_lines`/`co_positions` raise (r).
- **Hooks and special lookups.** `with` and `async with` find `__enter__`/`__aenter__` on the instance `__dict__`; `[0, 1][x]` with only
  `__index__` raises; reduce, `dir()` and `isinstance` do not read through a `__getattribute__` hook; `async with` error texts and `tb=None` (r).
- **Buffers.** `memoryview` methods cannot be fetched as bound methods (`m.release`, `hasattr(m, 'hex')`); `memoryview.__doc__` is None;
  `bytes.hex(sep)` is unsupported; `b''.join([array])` raises;
  `class X(memoryview)` has another error text; `SubBytes in bytes` raises; plus the
  T9 list (r): `__release_buffer__` timing, `join`, `codecs.decode`, `bytearray +=` on its own buffer. Left open by Q1b (details in the
  Q1b entries of `HANDOFF.md` and `work/queue.md`): `bytes.startswith((m,))` fails for every memoryview; `re` refuses `array.array` and gives
  `ValueError` instead of `TypeError` for a released contiguous view; Windows has no `socket.recvfrom_into`; `readinto()` says "argument 1" where
  CPython 3.13/3.14 does not; `int(m)`, `float(m)`, `compile(m)`; `float(str)` error texts (underscores, NUL, NBSP) and `float(None)`/`float([])`;
  `functools.reduce.__self__`; deepcopy of an array subclass names `array`; a subclass that defines only `__release_buffer__` is never called;
  bytearray index arguments and slice bounds ignore `__index__`, huge slice bounds give `IndexError` instead of clamping, `ba[::2] = b''` raises
  `ValueError`, `inst.__init__(...)` on a bytearray subclass does nothing, and reading `a[::2]` while another thread resizes can raise `IndexError`;
  in `SyncSupport.MT` mode Python code inside `ba.extend(gen)` holds the bytearray's monitor.
- **Special methods and texts.** The attribute forms of `__iadd__`, `__imul__`, `__getitem__`, `__setitem__`, `__delitem__` work on `bytearray` and
  `list` since Q1b T6; still missing or different: the dunders of `bytes`, `str`, `memoryview`, `range` and the set comparisons, `list.__repr__`/
  `__str__`/`__init__` as attributes, the text of `(1,) + [2]`, of set `|=` and of dict `__getitem__` with the wrong arity, short type names in the
  list-concat text, `countArg` with a `BigInteger`, `ba == array`, `l += R()`, and the shared `normalizeIndex` texts (`index out of range` where
  CPython says `list index out of range`, `tuple index out of range`). `dir()` of the builtin types lists a few names (`dir(bytearray)` 6, CPython 90).
- **Iterators.** Not done by Q1b T4: pickling of the builtin iterators, `OrderedDict` iterators, the `itertools` reprs, `abc` registration of map,
  filter and enumerate, `map`'s sticky `StopIteration` done state.
- **Warnings.** On 3.14 and 3.15 `warnings.warn` is the pure-Python one, which sees `<native>` frames; the Java warn ignores `source` and
  `skip_file_prefixes` (r, ticket 14).
- **Not changed by C1 (plan section 7).** `os.chdir` and `getcwdb` go through `java.nio`; a `dir_fd` other than `None` is unsupported for the
  C1 path functions; `idna` codec, `gc.get_referrers`, late-close and `ResourceWarning` timing (GC) remain, as does the `sys.executable` limit.
