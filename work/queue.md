# pyJVM work queue

The owner's order of work after N6 (set 2026-12-08). Work top to bottom. Each group gets a ticket plan (`/team` flow), one branch, a push after each ticket, and a PR to main when the group is done. Mark an item done with the date and the PR.

## Q1: N6 ctypes follow-ups (branch `followups`)

Open items left by N6 and ticket 21; details in the last HANDOFF entries and `JVM_BACKEND.md` (ctypes section).

1. **DONE 2026-12-09 (PR #49; Q1 T1).** **CArgObject type identity (P3).** CPython `test_numbers` `test_byref` and `test_from_param` fail because pyJVM's `byref()`/`from_param` results do not have CPython's `CArgObject` type. Needs a redesign of the argument objects in `runtime/pyjvm315/runtime/ctypes/`. Done when `test_numbers` passes and is pinned in `tests/test_ctypes_cpython.py` on both OSes.
2. **DONE 2026-12-09 (PR #49; Q1 T2).** **`float()` of a huge int.** The runtime returns `inf`; CPython raises `OverflowError("int too large to convert to float")`. Also check `int.__float__`, `float(x)` with `__index__`, arithmetic that converts (`int / int`, `math` functions) against CPython 3.13-3.15.
3. **DONE 2026-12-09 (PR #49; Q1 T3, T4).** **Array buffer exports.**
   - A memoryview of an `array.array` must report the array's item format and itemsize, not `'B'`.
   - Resizing an array while a buffer is exported must raise `BufferError("cannot resize an array that is exporting buffers")`, as CPython does (append, extend, insert, pop, remove, slice resize, `+=`, `*=`, frombytes, fromlist, clear).
4. **DONE 2026-12-09 (PR #49; Q1 T5).** **`threading_imports` race on 3.13 Linux.** About 2 failures in 30 runs, predating N6 (seen on base 6bb9378). Find the race and fix it; done when 100 runs pass.

5. **DONE 2026-12-11 (branch `followups`, Q1b T1; PR to follow).** **Exact `math.sumprod` port.** pyJVM's `sumprod` with ints beyond 64 bits mixed with floats matches CPython on about 97.5% of random inputs (Q1 T2 review, `E:\pyjvm-work\q1\t2r\sp.py`); the rest comes from CPython's int and float fast-path accumulators (`math_sumprod` in `Modules/mathmodule.c`). Port that algorithm exactly; done when the random sample matches 100% on 3.13-3.15.
6. **DONE 2026-12-11 (branch `followups`, Q1b T2, T3, T4; PR to follow).** **Other free-threading iterator races** found by the Q1 T5 diagnosis (`work/q1_t5_diagnosis.md`), not fixed there because only the proven site was in scope:
   - `PyByteArray.iterator()` has the same hasNext/next split as the fixed `PyListIterator`.
   - `PySetIterator.next0` can throw `NoSuchElementException` after a same-size mutation from another thread.
   - One `PyLazyIterator`/`PyListIterator` pulled by two threads can lose a prefetched element.
   - Iterators built on `PyLazyIterator` (map, zip, enumerate, filter, array, deque) keep one buffered element for all threads; a shared one can still end with a loud `KeyError('')`. Give them the per-thread claim `PyListIterator` got in Q1 T5.
   - Speed: since Q1 T5, list loops take the list's monitor twice per element once a second thread exists (+20-28%). The T5 reviewer's suggested cut: a volatile `owner` and a lock-free fast path at the top of `next()` for the owner thread; or have compiled loops make one next-or-end call.
   - `WeakrefDelivery.deliver` catches only `PyException` and `StackOverflowError`; a Java exception from a weakref callback escapes into the polling function.
7. **DONE 2026-12-11 (branch `followups`, Q1b T5-T10, T12; PR to follow).** **Small gaps seen during Q1 T3** (not reproduced in isolation yet): a nested-lambda closure raises NameError on pyJVM; `bytearray` has no `__iadd__` attribute; `type(iter(memoryview(...))).__name__` is empty. Also (seen in the Q1 T6 gates, older than Q1): `sqlite3_types` is flaky on 3.13 Windows: a `ResourceWarning: unclosed database` from a connection collected during a later step lands in that step's recorded warnings (`t()` records every warning); 1/5 on the Q1 head, 3/10 on main c9ec069; fix the case (close its connections, or record only the step's own warnings). Also (seen in the Q1 T4 review, older than T4): ctypes `from_buffer(array)` still raises "pyJVM cannot share the memory of 'array'" (CPython locks the array for the ctypes object's life); an array subclass whose `__buffer__` calls `super().__buffer__(f)` recurses forever (exportSelf -> memoryview1 -> Python `__buffer__`); pickled array size 85 vs CPython 97; array slice-index TypeError text differs. Also: byte consumers (readinto, bytes(), hashlib and others) accept a non-contiguous memoryview (`m[::2]`, `m[::-1]`) where CPython raises BufferError or TypeError; true for plain views before Q1 T3 and for typed views since. Start by writing a minimal reproducer for each from E:\pyjvm-work\q1\t3\ and the T3 reviewer's probes in E:\pyjvm-work\q1\t3r\.

Q1b (plan `work/q1b_plan.md`, tickets T1-T13) closed items 5-7. What its tickets left open, found while doing them (nothing here was fixed). Each line says where it came from.

8. **Priority: ctypes callbacks on C-created threads.** A callback that runs on a thread C created runs Python code without `SyncSupport.MT` being set (`CtypesCallback` never sets it), so the unlocked single-thread paths of every container could race with the main thread. Found by reading code in the T12 review; not reproduced. Start with a reproducer (a C thread calling a Python callback while the main thread mutates a list, dict, set, bytearray), then set `MT` on the first callback thread.
9. **`threading_imports` flake on 3.15.** Rarely one concurrent import raises `'NoneType' object is not callable`. Seen 1 of 20 on the pre-T4 tree, and once on 3.15 in a combined run (Q1b gates).
10. **Builtin types and operators (Q1b T6 leftovers).**
   - `dir()` of builtin types lists a few names (`dir(bytearray)` has 6, CPython 90). Owner decision of 2026-12-10: its own item.
   - `countArg` with a `BigInteger`; short type names in the list-concat text; `ba == array`; `l += R()`; the text of `(1,) + [2]`; list `__repr__`/`__str__`/`__init__` as attributes; the set `|=` text; the dict `__getitem__` arity text.
   - IndexError texts: `list index out of range` and the tuple `tuple index out of range` (both come from the shared `normalizeIndex`).
   - The dunders of bytes, str, memoryview, range, and the set comparisons.
11. **Compiler (Q1b T5 leftovers).**
   - A capturing lambda in a comprehension uses the genexpr path (walrus does not bind, StopIteration becomes RuntimeError, an extra frame).
   - A walrus in a genexpr does not bind outward.
   - `UnboundLocalError` wording.
12. **Iterators (Q1b T4 leftovers).**
   - Iterator pickling; `OrderedDict` iterators; `itertools` repr; map, filter and enumerate abc registration.
   - The multi-threaded tuple/str loop cost of T4 (+8-10%, a real cost, stays under every GC setting; T13).
   - `map`'s StopIteration done-state is sticky.
   - `Bench.java` still models the old loop (hasNext/next pair).
13. **array and conversions (Q1b T7 leftovers).**
   - A subclass defining only `__release_buffer__` is never called.
   - `float(str)` error text, underscores, NUL and NBSP; `float(None)` and `float([])` texts.
   - `functools.reduce.__self__`.
   - `deepcopy` of an array subclass names `array`, not `array.array`.
14. **ctypes (Q1b T8 leftovers).**
   - `test_frombuffer.test_from_buffer` cannot be pinned: dropped views stay reachable after `assertRaises` (P9 in `work/n6/ctypes/cpython_tests.md`).
   - The `from_buffer_copy(array)` audit address is 0.
15. **Byte consumers (Q1b T9 leftovers).**
   - `bytes.startswith((m,))` fails for every memoryview.
   - `re` refuses `array.array`; `re` on a released contiguous view gives ValueError, not TypeError.
   - Windows has no `socket.recvfrom_into`.
   - The `readinto()` "argument 1" wording.
   - The `int(m)`, `float(m)` and `compile(m)` rows.
16. **bytearray (Q1b T12 leftovers).**
   - `BytesIO.getbuffer` exports are not tracked (write, truncate, close do not raise).
   - `ba[::2] = b''` raises ValueError (CPython deletes).
   - Index arguments and slice bounds of bytearray ignore `__index__`; huge slice bounds give IndexError instead of clamping.
   - `inst.__init__(...)` on a bytearray subclass does nothing; a subclass `__release_buffer__` is not called and `m.obj` is the payload.
   - A temporary view in a running frame keeps the bytearray locked.
   - `extend`'s text for str items and its `__length_hint__` errors.
   - In MT mode, Python code inside `ba.extend(gen)` holds the monitor, so another thread's `memoryview(ba)` blocks.
   - Reading `a[::2]` while another thread resizes can raise IndexError (`binarySlice` reads the size once).
   - A list slice delete takes no lock in MT mode.
   - Cost: the default heap shows +4-9% on bytearray `+=`/`pop` in a mixed bench (gone with a fixed heap); `memoryview(bytearray)` create+release is +39%.
17. **Dict views and type dicts (Q1b T14 leftovers, all pre-existing at 3cd1879).**
   - Dict views have no `isdisjoint` or `__contains__` attribute; `type(d.items()).__name__` is `dict_view` (CPython: `dict_items`, `dict_keys`, `dict_values`).
   - With an `__eq__` that mutates the dict, `d.items() & {...}` gives an empty result and `d.keys() == {...}` gives True; CPython raises RuntimeError.
   - A builtin type's `__dict__` is a plain `LinkedHashMap`: `[1] in int.__dict__` gives False (CPython: TypeError), and `'__add__'` is missing from `int.__dict__`.
18. **Linux baseline.** `time_struct_time_and_strftime` also fails on 3.14 and 3.13 on Linux (main too): pyJVM prints `UTC` where CPython prints `GMT` for a `time.gmtime()` struct's zone on a box in America/New_York. Fix it or list it in the Linux baseline.
19. **`__index__` returning a non-int, 3.15 text (Q2 G1-X1 review).** `BuiltinsExtra.rangeIndex` (used by `range()` and `_imp`'s int arguments) says `__index__ returned non-int (type str)` on every lane; CPython 3.15 says `BadIdx.__index__() must return an int, not str` (3.13 and 3.14 match). ctypes already picks the text per lane (`ctypes/PATCHES.md` ticket 12); do the same in the shared helper.
20. **Startup cost of `ExtensionRegistry` (Q2 E1).** The registry's static init links 51 lambdas, so every JVM start costs about 7 ms more (`print('hi')` median 115.5 -> 122.7 ms, Windows). Make the factories lazy (for example a switch over names in `create`, keeping per-OS classes unloaded) if startup matters.
21. **`float()` through `__index__` (Q2 E2 review).** `NativeSubclass.floatOf` (NativeSubclass.java:349) runs `float_()` on whatever `__index__` returns, so `float(X())` with `__index__` returning `"1.5"` gives 1.5 (CPython: TypeError), and an int subclass with its own `__index__` converts through it instead of int's `__float__`. `ExtConvert.toF64` already follows `PyFloat_AsDouble`; make `float()` do the same.
22. **Warning filters (Q2 E2 review).** `WarningsModule._filters_mutated` (WarningsModule.java:59-60) is a no-op, so the per-module registry is never cleared: after a warning showed once at a line, a later `simplefilter("error")` or `"always"` under `catch_warnings()` is ignored there (CPython raises or records again). `PYTHONWARNINGS` is not read at all. Repro: `E:\pyjvm-work\q2\e2\edge_e2c.py` (copy from the session scratchpad if missing).
23. **`warnings` without a host interpreter (Q2 E2 review).** With `PYJVM_HOME`/`PYJVM_PYTHON` unset, `import warnings` (3.15) and `warnings.filterwarnings` (3.13) fail because `collections.namedtuple` needs `eval`.
24. **ABI frame serial wraps (Q2 E3 review).** The local-handle frame serial is 31 bits (`ExtAbi.java`, handle layout of D5). After 2^31-1 frames, a handle kept from frame N passes the check in frame N+2^31-1 when its index fits. That takes minutes to hours of handle-path calls in one process. Fix it in the ABI design (a wider serial or a per-thread generation), not in a patch.
25. **`importlib.invalidate_caches()` fails on pyJVM (Q2 E3 review).** `PathFinder.invalidate_caches` imports `importlib.metadata`: without a host compiler `namedtuple` needs `eval` (see 23), and with one `annotationlib` fails on `__builtins__`. The extension finder's own `invalidate_caches()` works.
26. **Extension load holds `NATIVE_LOCK` throughout (Q2 E3 review).** `ExtModule.load` holds the lock for the descriptor read, jar extraction and table comparison on every load, not only the first, so static built-in imports on other threads wait behind it. Correct, only slower under concurrent imports.
27. **Failed extension import leaks class ids (Q2 E3 recheck).** `ExtAbi.registerException` runs before the `id_slot` write (`ExtModule.build`), so each failed import of a module with a bad table leaves orphan ids in `ExtAbi.OWN`. A retry overwrites the earlier slots with fresh ids.
28. **Misleading "cannot read the module table" text (Q2 E3 recheck).** The `RuntimeException` catch around `ExtModule.build` also labels runtime-side bugs (`classCreate`, `classAddBase`, `NativeTypes.finish`) this way. The `__cause__` still names the Java class. Narrow the catch to the extension-memory reads.
29. **Second signal during `pyjvm-ext` cleanup (Q2 E6 recheck).** The SIGTERM/SIGHUP/SIGBREAK handlers stay installed while `run_tree` and `cargo_build` kill and reap a child, so a second signal raises `_Terminated` out of the `except Exception` around `proc.wait` (`pyjvm315/ext/cli.py:136-139`) and can skip the reap. Ignore further signals, or catch `BaseException`, during cleanup. Also `main()` turns KeyboardInterrupt into return 130, so direct callers of `main()` don't see it.

## Q2: Phase 4, native module replacement layer

See `ROADMAP.md` (Phase 4) and `NATIVE_EXTENSIONS_PLAN.md`.

1. **Audit done 2026-12-12 (PR #51; Q2 T0, A1-A4); first gap batch G2 done 2026-12-14 (branch `q2-gaps1`, pull request to follow; tickets G2-0 to G2-12 and G2-R, `work/q2g2_plan.md`): 115 gaps remain (Windows 58, Linux 57; was 141), listed in `work/q2/audit/GAPS.md`; next batches: G3 and later, one planner run per gap group, `work/q2_plan.md` section 6.** **Module audit.** Check every Tier A-D module in the roadmap table against the Phase 4 exit gate (imports, own `Lib/test` file meets the pass-rate floor; Tier E raises `ModuleNotFoundError` with `name` set and the text `No module named 'x' (not supported on pyJVM: <reason>)`; G2-12). List the gaps as tickets.
2. **DONE 2026-12-12 (PR #51; Q2 E1-E6), functions only, host platform, not in CI.** **Native extensions, M1 (first Rust module):** R1-01 (lead-run), R1-02, R2-02, R2-03, R2-04, R3-01. R2-01 is done.
   Item 2 deviations and what was not run (`linux-aarch64`, `macos-aarch64`, CI; no `#[pyclass]`, no cross targets): `NATIVE_EXTENSIONS_PLAN.md` "M1 status".
   Audit result for item 1: `work/q2/audit/GAPS.md` (gap list; `gaps.json` has the same data; `README.md` there says how to rerun one module). Open owner decision in it: whether the C-accelerator test classes count against the pure-Python module's floor or only against the C module's row.
3. **M2 (PyO3 parity):** R1-03, R1-04, R2-05, R2-06, R2-07, R3-02, R3-03.
4. **M3 (first C extension):** C-01 onward, after R2-02 and R2-07.
5. **M4-M6** as the plan orders them (abi3 wheels, C and Cython from source, integration).
6. **Gaps found during the G2 tickets (2026-12-13 to 2026-12-14; logged by G2-R here, because `GAPS.md` is written by `report` only; source: `work/q2g2_plan.md` section 5).** None is fixed; each is a candidate for a later batch.
   - Runtime and builtins: `bytes.startswith(tuple)` raises "a bytes-like object is required"; `str.count` and `bytes`/`list` slicing with a huge index or a `sys.maxsize` bound say "cannot fit index into JVM list index" (CPython: "cannot fit 'int' into an index-sized integer"); no mappingproxy type (`types.MappingProxyType(d)` is a plain dict); `str` indexing in a loop is quadratic; `dir(tuple)` misses many dunders (`PyRuntime.defaultDir`); `tuple.__new__(structseq_type, ...)` and `object.__new__(C)` for a native-type subclass are accepted (CPython: "is not safe"); a property `__module__` is a str in the class dict; `float()` rejects astral and non-ASCII digits and a trailing `\x85` and lacks the `: '...'` suffix (this also hits csv `QUOTE_NONNUMERIC`); `seq[2**70]` says "cannot fit index into JVM list index" (CPython: "cannot fit 'int' into an index-sized integer"; shared getitem code); the `bytes['id']` error text differs; `ctypes.from_buffer(mmap)` is refused by design (no raw address) but the refused call leaves a buffer export on the mmap, so `close()` then raises BufferError (found by G2-R's test run; `tests/test_ctypes_pyjvm.py` records it); `repr(complex(1, 5e-324))` prints `4.9e-324`; `math.asinh` is inaccurate (about 8M ulp at 2**-28) and overflows for large negative inputs; `chr(0xD800)+chr(0xDC00)` merges into U+10000; `del` texts on int, function, partial and exception attributes differ (`del partial.func` succeeds); native methods lack docstrings and `__name__`, a native property lacks `__get__`; `memoryview.release` is callable but not visible as an attribute; `array.array` is refused as an `re` subject; `os.stat(path=...)` is rejected and its float/None texts differ.
   - Compiled frames and tracebacks: a deleted local stays alive in a compiled frame; an instance of a function-local class is never collected (module-level classes are); without refcounting a rebound, unclosed mmap stays mapped until GC; a traceback in a `finally` block reports the `finally` line; a `raise e` traceback lacks CPython's second `<module>` entry.
   - Errors and messages: unhashable dict key says "unhashable type" where 3.14+ says "cannot use 'list' as a dict key"; pickling reports module `pickle`, not `_pickle`; missing `__dict__` says `Dialect`, not `_csv.Dialect`; unbound-descriptor TypeError texts differ and `type(r).dialect.__get__` fails; the structseq subclass-refusal text says `builtins.asyncgen_hooks`; 3.15 bytes/memoryview messages give the returned type a bare name (`not OrderedDict`; CPython `not collections.OrderedDict`) and 3.13/3.14 "(type X)" texts print native types bare; `bytes(FSub(1.0))` says "cannot convert 'float'"; a user subclass of `ModuleNotFoundError` has no `.name`/`.msg`/`.path` and `ImportError`'s repr omits `name=...` (3.15); OSError `strerror`/`super().filename`, the class-level native property type name `PyProperty` and the property setter text are wrong; io.open keeps a PathLike as `f.name`.
   - `sys` and `os`: `sys.flags` lacks `lazy_imports` on 3.15, `version_info.micro` is 0, `sys.flags.hash_randomization` is 1 (CPython 0), Windows `thread_info` shows Linux values; `posix_spawn` has no `scheduler=` (3 test_posix tests); Windows opens files sharing delete, so `os.rename` of an open file succeeds (CPython: WinError 32; fix: `NOSHARE_DELETE` in `IoFd`); no `_sysconfig` module (sysconfig on Windows 3.13+; `tests/test_sys_executable.py` has an allowance that fails once it exists); `importlib.invalidate_caches()` fails on the 3.15 JVM lane; on 3.15 `importlib._bootstrap._find_and_load` is a builtin (`__module__` None).
   - Imports and start-up: non-host lanes (313, 314) compile imported stdlib modules at run time (`import platform, sysconfig` costs about 130 s per JVM run); the tier E hook matches the message text, not the error's origin, so a user-raised `ModuleNotFoundError("No module named 'readline'", name='readline')` is rewritten too.
   - Unicode: `str` predicates and case mappings use the JDK `Character` data, not the lane's Unicode version (`test_method_checksum`; `isalpha` counts 141028 on every lane); `\N{}` escapes, `unicode_escape` and the `namereplace` handler use the JDK's names (`CodecsMaps.java` `Character.codePointOf`, `CodecErrors.java` `Character.getName`): Hangul syllables and aliases fail, `\ud800` gets a name, 3.13 accepts EGYPTIAN HIEROGLYPH-13460, SyntaxError texts lack the position; route them through `UnicodeNames`; no native utf-7 codec (`codecs.utf_7_encode` missing); `_codecs` is below the floor (`test_codecs`, `test_charmapcodec`, `test_codeccallbacks`).
   - Modules: JSON recursion limit on a small-stack thread (the JVM stack runs out before the counter); `test_socket` (Windows 3.15) times out even with `BasicTCPTest2.testDetach` deselected; csv `DictWriter`/`DictReader` are about 10x slower than CPython (the time is in `csv.py`); `_hashlib` lacks md5-sha1, ripemd160 and sm3 and refuses a scrypt need above 1 GiB, HMAC-SHA3 is about 4.7x slower (byte-wise Keccak absorb), and `test_hashlib` fails outside `_hashlib` on blake2s thread safety, the builtin constructors' keyword error order and `sys.modules['_md5']=None`; bz2 compress of 20 MB takes 4.1 s vs 2.5 s and its output differs in size from libbzip2 (valid either way); fed one byte at a time, corrupt bzip2 tables fail 2 calls late and leftover output is returned at once, not in 32 KB pieces; `tools/vendor_java.py` reports an ambiguous PATCHES base name as "matches 0 times"; a Python override of ctypes `.value` is wrong.
   - lzma: XZ for Java reads a whole LZMA2 chunk before decoding it, so `max_length` output and in-chunk corruption errors come late; options it cannot express raise `LZMAError` (MF_HC3/BT2/BT3, `nice_len` < 8, encoder dict > 768 MiB, `.xz` check ids other than 0/1/4/10, lzip input) and preset 0 uses HC4; RISC-V filter ID 11 decodes inside `.xz`/AUTO streams (Windows CPython refuses it), while `_decode_filter_properties` refuses it; the decoder memory estimate is XZ for Java's (dict + about 22 KiB), lower than liblzma's (dict + about 64 KiB).

## Q3: Phase 5, full Lib/test execution

See `ROADMAP.md` (Phase 5).

1. libregrtest running on pyJVM itself.
2. Tag files `tools/regrtest_tags/<module>.txt` (test id, status, reason, ticket); a tag without a reason or ticket fails.
3. Nightly full run with per-module pass rates; PR runs use touched modules plus a smoke set.
4. The ratchet: a test passing on main that fails on a PR blocks the merge.
5. Weekly triage of the top 20 failure groups into tickets.
6. Exit gate: 95% of non-`impl-detail` tests across Tier A-D modules, 100% on the language and builtin core.

Note: CI is down (no `workflow` scope on the token, Actions storage used up), so CI-based items run locally until that is fixed.
