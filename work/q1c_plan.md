<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Q1c plan: Q1 items 8 to 18 (branch `q1c`)

Planner output, 2026-12-14. Base: `q1c` = main `0e61aa3` (PR #52 merged). Items 19-29 of `work/queue.md` are not in this group.
Sources read: `work/queue.md` (Q1 items 8-18, Q2 item 6), `work/q2g2_plan.md` (structure and rules), `work/q1b_plan.md`,
`HANDOFF.md` (Q1b T4-T14 and G2-R notes), `work/n6/ctypes/cpython_tests.md` (P9), and the code named in each ticket. Nothing was
built into the repository and nothing was committed; this file is the only repository change.

Executors: as in G2. One implementer per ticket at the ticket's tier (never Fable); a Haiku agent reruns the acceptance commands; a
fresh Opus agent reviews the diff against the ticket's checklist plus section 2.2; a fix round if needed; then the lead appends the
HANDOFF entry, commits and pushes. An implementer who finds a fact that contradicts this plan stops and reports; they do not pick an
alternative.

## 0. What was measured, and what was not

### 0.1 Measured for this plan (2026-12-14)
- **How.** Probe files `p*.py` in `C:\Users\richa\AppData\Local\Temp\q1c_plan\` (pre-step P2 copies the folder to
  `E:\pyjvm-work\q1c\plan\`; tickets cite files by that name). CPython reference: the three Windows lane interpreters
  (`E:\pyjvm\.venv313` 3.13.18, `.venv314` 3.14.10, `.venv315` 3.15.2), outputs in `cpy_out\<probe>_<lane>.out`. pyJVM: the same
  probes through the conformance runner on the built slot-A tree `E:\pyjvm-work\wt-n5-A` (`f68d61c`, the same tree as main
  `0e61aa3`), lanes 315, 314, 313, **Windows only**, under the run lock (`run_probe.ps1` there; logs `log_*.log`, differences
  `diff_all.txt`, made with `E:\pyjvm-work\q1b\logdiff.py`).
- **Item 8 reproduces, every time** (`p08_cthread.py`: a thread made by `CreateThread` whose start routine is a ctypes callback,
  no Python thread started). On pyJVM all seven rows (list append, dict setitem, set add, bytearray append, list append/pop, dict
  set/del, instance attributes) are wrong in 3 of 3 rounds on all three lanes, with lost updates and `IndexError`/`KeyError` in
  both threads. CPython: 0 bad rounds, no errors, on the three lanes.
- **`import ctypes` creates no callback.** `_rawffi.CallbackPtr` is made at one place, `ctypes/function.py:419`, only when a
  function pointer type is called with a Python callable (read, not run).
- **Item 9 does not reproduce at the head on Windows**: `p09_imports.py` (part 1 of `threading_imports` with a traceback), 80
  runs on lane 315, 80 passes (`loop09_315.txt`). Warm caches, no load.
- **Item 18**: in WSL (glibc 2.39, zone America/New_York), `time.gmtime(...).tm_zone` is `'GMT'` on 3.13.18, 3.14.10 and 3.15.2
  under `TZ` unset, `UTC`, `America/New_York`, `Europe/London` and `Asia/Kolkata` (15 of 15), and `time.strftime('%Z',
  time.gmtime(0))` is `'GMT'` (`p18_gmt.py`, `wsl_p18.sh`). On Windows CPython prints `'UTC'` (the existing case passes there).
- **P9 has a cause** (`p14c_p9.py`, `p14d_min.py`, `p14b_retention.py`). The retained view is not unittest's doing: a plain
  `x = memoryview(a); del x` keeps the view alive in every method and in every function that holds a nested `def` or `class`
  (5 of 5 such shapes fail; 12 of 12 plain module-level functions pass). Read in `compiler.py` `_store_name` (line 803): in an
  environment-mode scope the value is first stored in a fresh JVM temp slot (`alloc_scope.temp()`), then passed to
  `envSetLocal`; `del x` clears the environment entry, never the slot. Also measured: after `for o in [O(), O()]: ...; del o` both
  objects stay alive in a plain function (the loop's hidden iterator slot is never cleared).
- **Leftover lists (items 10-17)**: every sub-item was run; section 1 has the result per sub-item. In short: one is fixed
  (`ba.extend(gen)` holding the monitor), three are narrower than the queue says, the rest stand, and several are wider than the
  queue says (list in section 1, "wider").
- **Lane differences of CPython** in the probes are listed in the ticket that needs them; where a text differs by lane the
  ticket says so.

### 0.2 Not measured (each is flagged again in its ticket)
- V1. **Nothing was run on pyJVM on Linux.** The WSL clones are at `23fe82a` and `c9988b2`, not at the head. Every "pyJVM today"
  statement is Windows; the conformance runner compares with the lane's own CPython on Linux in each ticket.
- V2. The item 8 reproducer on Linux (`pthread_create` through `ctypes.CDLL(None)`): CPython and pyJVM both unmeasured there.
- V3. Item 9 on Linux, under load, and with cold caches (the earlier sightings were in combined runs).
- V4. The single-threaded cost of `SyncSupport.MT` at the head (the figures in C1 are the HANDOFF's, from Q1b).
- V5. That a `Scope` in environment mode can be nested inside a slot-mode scope (C4's design), and that no code reads a
  parameter's JVM slot after it was copied into the environment (C3). Both were read, not built.
- V6. Where `getattr` hands out a lazy `BuiltinBoundMethod` for a name the type does not have (C6): seen in behaviour
  (`hasattr(b'', '__enter__')` is True), the line was not found.
- V7. Whether module-level code has a logical frame (`PyRuntime.LOGICAL_FRAMES` non-empty) when a callback runs (C1's cleanup rule).
- V8. CPython's values for `__sizeof__`, `__reduce_ex__`, `__getstate__` of builtin values, and the type and name of
  `threading.current_thread()` inside a C-thread callback (C7, C1): the implementer measures them (D1).
- V9. Winsock structure layouts and error codes for the datagram calls (C21): not read.
- V10. Benchmarks: none were run for this plan.

## 1. What Q1c contains, and what it leaves

| id | title | queue item | tier | depends on | slot |
| --- | --- | --- | --- | --- | --- |
| C1 | ctypes callbacks on C-created threads: reproducer, then `SyncSupport.MT` | 8 (priority) | opus | P1 | B |
| C2 | `threading_imports` flake on 3.15: reproduce, diagnose, fix by the rules given | 9 | opus | C1 | B |
| C3 | Compiler: dead temporaries keep objects alive (P9, temporary views, deleted locals) | 14, 16 | opus | P1 | A |
| C4 | Compiler: comprehensions with capturing closures stay inline; walrus in a generator expression | 11 | opus | C3 | A |
| C5 | Unbound-name errors: texts, types, `NameError.name` | 11 | sonnet | C4 | A |
| C6 | Special methods of builtin values as attributes (`BuiltinSlots`, generated name table) | 10 | opus | C5 | A |
| C7 | `dir()` of builtin types and the object-protocol names | 10 | sonnet | C6 | A |
| C8 | `mappingproxy`; a type's `__dict__` | 17 | sonnet | C7 | A |
| C9 | Index and slice arguments: `__index__`, clamping, IndexError texts | 10, 16 | sonnet | C6 | A |
| C10 | Operator texts and fallbacks of builtin containers | 10 | sonnet | C9 | A |
| C11 | Dict view types | 17 | opus | C6 | A |
| C12 | Iterator pickling | 12 | sonnet | C13 | B |
| C13 | Iterator classes: abc registration, itertools types, `repr` | 12 | sonnet | C14 | B |
| C14 | End of iteration is not latched for wrapper iterators | 12 | opus | C1 | B |
| C15 | `Bench.java` models the one-step loop | 12 | haiku | none | B |
| C16 | Numbers from text and from buffers: `float`, `int`, `complex`, `compile` | 13, 15 | sonnet | C10 | A |
| C17 | Buffer protocol of subclasses; `bytearray.__init__` | 13, 16 | sonnet | C16 | A |
| C18 | Native functions' `__self__`; native type names in AttributeError; array argument texts | 13 | sonnet | C17 | A |
| C19 | ctypes: the `from_buffer_copy` audit address | 14 | sonnet | none | B |
| C20 | Byte consumers: `startswith` tuples, `re` subjects, `readinto` texts | 15 | sonnet | C18 | A |
| C21 | Windows sockets: `sendto`, `recvfrom`, `recvfrom_into` | 15 | opus | none | B |
| C22 | `BytesIO.getbuffer` exports | 16 | sonnet | none | B |
| C23 | bytearray slice assignment and `extend` | 16 | sonnet | C9, C20 | A |
| C24 | Multi-threaded slices of bytearray and list | 16 | opus | C23 | A |
| C25 | `time.gmtime` zone is `GMT` on Linux | 18 | sonnet | none | B |
| C-R | Docs, queue marks, full gates on both OSes, pull request | all | sonnet (Haiku runs the commands) | all | none |

**Order.** Lead pre-steps P1-P3, then two lanes:
- **Slot A** (the single-writer files `PyRuntime.java` and `compiler.py`, D3): C3, C4, C5, C6, C7, C8, C9, C10, C11, C16, C17,
  C18, C20, C23, C24.
- **Slot B** (files that no slot-A ticket owns): C1, C25, C2, C21, C22, C19, C14, C13, C12, C15.

C1 starts first. C3 and C4 change the code generator, so every build cache rebuilds after each (about one full build per lane and
OS); they run back to back at the start of slot A so that later slot-A tickets build on a stable generator. Two tickets may be
open at once only when they are in different slots. Files that both lanes touch, all merged by the lead at commit time:
`JVM_BACKEND.md` (one paragraph per ticket), `HANDOFF.md` (lead only), and `PyRuntime.java` for C12 and C13 only (D3).

### Sub-items checked against main, and what happened to each

Dropped as already fixed (probe result recorded):
- **Item 16, "`ba.extend(gen)` holds the monitor in MT mode"**: `p16b_threads.py` row `row_extend_gen`: another thread's
  `memoryview(ba)` is `not blocked` on 315 and 313, as on CPython. Fixed by Q1b T12 fix round 1 (arguments are converted before the
  monitor is taken). `JVM_BACKEND.md` line 1997 still says otherwise; C-R removes the sentence.
- **Item 12, "`map`'s StopIteration done-state is sticky", the part where the mapped function raises `StopIteration`**:
  `p12b_tail.py` rows `map sticky`, `filter sticky`, `for map stop`, `list map stop` equal CPython. What is still wrong is a
  *source iterator* that raises `StopIteration` and later yields again (C14).
- **Item 15, "the `readinto()` argument 1 wording"**: FileIO, BufferedReader and socket `recv_into` rows of `p15_consumers.py`
  equal CPython on the three lanes. Left: `BytesIO.readinto1` names `readinto()`, and the missing-argument texts (C20).
- **Item 13, "`deepcopy` of an array subclass names `array`"**: the copy's type and contents equal CPython (`deepcopy Sub`,
  `deepcopy SubSlots`). Left: only the AttributeError text `'array' object has no attribute ...` (CPython: `'array.array'`), in C18.
- **Item 16, "a temporary view in a running frame keeps the bytearray locked"**: ten direct shapes pass (`p16_bytearray.py`
  `temp_view_*`). The shapes that fail are the ones of C3 (method, nested scope); the sub-item is closed by C3, not by its own ticket.

Not planned, with the reason (they stay in the queue; C-R rewrites their lines):
- **Item 12, `OrderedDict` iterators** (`odict_iterator`, and their pickling): pyJVM's `OrderedDict` is the pure-Python class of
  `collections/__init__.py`, so its iterators are generators. Naming them needs a native `OrderedDict` in `_collections`, a
  module of the Q2 audit, not a leftover. Question 5.
- **Item 12, the multi-threaded tuple/str loop cost (+8-10%)**, and **item 16, the bytearray costs** (+4-9% mixed `+=`/`pop`
  with the default heap, +39% `memoryview(bytearray)` create and release): no ticket. They are the price of exactly-once delivery
  and of export tracking; a lock-free index for `PySeqIterator` would save one of two atomic steps per element at best and adds a
  second synchronisation scheme beside the claims. Not re-measured (V10). Question 8.
- **Item 13, `functools.reduce.__self__`**: CPython's `reduce` is `_functools.reduce`, a builtin; pyJVM runs `functools.py`'s
  Python fallback. `_functools` is a proposed-tier row of the Q2 audit with no confirmed tier. Question 7.
- **Item 12, itertools pickling on the 3.13 lane**: deprecated in 3.12 and removed in 3.14. Question 6; C12 gives 3.13 the 3.14 error.

Wider than the queue says (measured; each is inside the ticket named):
- `bytes.startswith`/`endswith` fail for **every** tuple, not only tuples holding a memoryview (C20).
- `hasattr` is hollow for builtin values: `getattr` returns a method object for names such as `__eq__`, `__len__`, `__repr__`
  on bytes, str, tuple, range, memoryview, dict, set, and the call then raises AttributeError (C6).
- Slices of **list, tuple, str, bytes, memoryview** also ignore `__index__` and raise IndexError for a huge bound; not only
  bytearray (C9).
- Windows sockets have no `sendto` and no `recvfrom` either (C21).
- `isinstance(map(...), collections.abc.Iterator)` is False, and so for filter, enumerate and every itertools object; the
  itertools types are not classes at all (`issubclass(itertools.count, ...)` raises) (C13).
- `ba[0:1] = 5` writes five zero bytes (CPython: TypeError) (C23).

Found while planning, not in any Q1c ticket (C-R logs them in `work/queue.md`):
- `__exit__` receives `None` as its traceback argument (`p14c_p9.py`, row `tb in __exit__`, 315).
- Frame objects have no `clear()`, so `traceback.clear_frames(tb)` raises AttributeError for a real traceback (`p14b_retention.py`).
- Subclassing `map` or `enumerate` is refused ("class base must be a class"); `enumerate[int]` is not subscriptable.
- `list.__doc__` and the other builtin type docstrings are `None`.

### Lead pre-steps (not tickets)
- **P1. Slots and branch.** Create `q1c` from main `0e61aa3`. Both Windows slots and both WSL clones to `q1c`, clean
  (`git status` empty; a leftover diff is saved under `E:\pyjvm-work\q1c\p1\` first). WSL refresh:
  `bash /mnt/e/pyjvm-work/n6/refresh_one.sh <A|B> win/q1c`. W-min and K-min at the base, logs under `E:\pyjvm-work\q1c\p1\` and
  `~/pyjvm-work/q1c/p1/`. Slot B's Windows tree is at `31dc384` and its caches are older than the head: its first build is cold.
- **P2. Planner files.** Copy `C:\Users\richa\AppData\Local\Temp\q1c_plan\` to `E:\pyjvm-work\q1c\plan\` (probes, `cpy_out\`,
  logs, `diff_all.txt`, `run_probe.ps1`, `cpy.ps1`). The temp folder can be cleared at any reboot; if it is gone, each ticket's
  first step reruns its probe on the lane interpreters (the probe sources are quoted by name, and the rows a ticket needs are
  quoted in it).
- **P3. Owner questions** (section 7). No ticket waits for an answer: each has a default, and the tickets carry the defaults.
- No download is needed by any ticket. A ticket that finds it needs one stops and asks (R14).

## 2. Rules for every brief (copy into each)

### 2.1 Working rules
- R1. **Platforms and slots.** Slot A is `E:\pyjvm-work\wt-n5-A` plus WSL `~/pyjvm-n5-A`; slot B is `E:\pyjvm-work\wt-n5-B` plus
  `~/pyjvm-n5-B`. Branch `q1c`. Scratch: `E:\pyjvm-work\q1c\<ticket>\` and `~/pyjvm-work/q1c/<ticket>/`. Nothing is written
  under `E:\pyjvm` except through the lead's commit.
- R2. **Run lock.** Every JVM run (build, case, pytest, probe, gate) holds a slot. PowerShell: set `$work='E:\pyjvm-work'`,
  `$env:PYJVM_WORK='E:\pyjvm-work'`, `$env:PYJVM_MAIN='E:\pyjvm'`, dot-source `E:\pyjvm\work\n0\RunLock.ps1`, then
  `$h = Enter-RunLock "<ticket> <what>"; try { ... } finally { Exit-RunLock $h }` (pass `$h`; without it the lock file stays).
  WSL: `work/n0/run_lock.sh` (`take_lock`, `drop_lock`). The Windows and Linux locks are separate. Full gates set
  `PYJVM_LOCK_EXCLUSIVE=1`. Never two full suites at once on one checkout.
- R3. **Gates.** methodsize stays at 0 methods over 8000 bytes (`python -m pyjvm315.methodsize --runtime`; `PyRuntime.getattrRaw`
  is at 7233: add nothing to it, D6). Every new conformance case runs on lanes 315, 314 and 313 on Windows and on Linux (WSL), and
  the whole conformance suite at C-R. W-min (`work\c1\wmin.ps1 -Tree <slot>`) and K-min (`KMIN_STEPS="javac methodsize lmin"
  PYJVM_TREE=<clone> bash work/c1/kmin.sh`; compiler tickets add `KMIN_COMPILER=1`) for every ticket that changes a `.java` file
  or `compiler.py`. Cases are run with `work/n0/run_cases_n0.ps1` (read its header first). Every new pytest file is first run
  alone three times.
- R4. **Platform classes.** Windows never loads a `Posix*` class and Linux never a `Windows*` class
  (`tests/test_import_runtime.py`, `tests/test_extension_registry.py`). A module that needs both reaches each through a lambda
  body, never a method reference.
- R5. **Never commit** a jar, class file, native library (`.dll`, `.so`, `.dylib`, `.rlib`), cargo `target/` directory or
  database. Generated data tables that a ticket names are committed as text.
- R6. **Writing files.** Only with the Write and Edit tools, or a `.py` script (written with Write) run with uv. Never through
  Bash heredocs, redirects, `cat >`, `tee` or `python -c` edits. No backslashes in Bash commands. Keep each file's line endings;
  no BOM. WSL commands go in a script file run with `MSYS_NO_PATHCONV=1 wsl -e bash /mnt/e/...`. Python only through
  `uv run --no-project` or a lane venv interpreter by full path.
- R7. **Timeouts.** Every test, build and gate command has one: `pytest --timeout <n>` plus an overall limit, `timeout` in WSL,
  `WaitForExit` plus `taskkill /T` in PowerShell, `timeout=` on every `subprocess.run`. A run past 3x its normal time is hung:
  stop it and find the stuck test. Never two full suites at once on one checkout. Briefs to anyone who runs tests include this
  rule.
- R8. **Process safety.** Signals go only to your own children, never to pid 0 or 1, a negative pid or a process group. Every
  child sleeps at most 30 s. No huge-allocation probes (a "huge" index is an int such as `2**70` passed as an argument, never a
  size that is allocated). Never run `test_preexec_fork_failure`. Never touch the runner's tty or file descriptors 0-2, never
  lower a hard limit, do not shut down WSL.
- R9. **`HANDOFF.md`** is append-only and edited by the lead: one dated note per ticket; each implementer's report ends with the
  note's text. Implementers do not commit.
- R10. No placeholders: what is not implemented is absent or raises a clear error; no `catch` turns a failure into a default.
  New `.java` files start with `// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception`; new
  `tools/*.py` and `tests/**/*.py` with `# SPDX-License-Identifier: GPL-3.0-or-later`. Every changed or added line in
  `runtime/pyjvm315/runtime/ctypes/*.py` carries a `# pyJVM:` marker and `PATCHES.md` gets a row.
- R11. **No change under `.github/workflows`.**
- R12. A new conformance case prints the same text on CPython on both OSes for its lane: no addresses, no `id()`, no timing, no
  thread-order-dependent text; OS- or lane-specific rows go under `os.name` / `sys.version_info` guards. Rows are printed as
  `label -> repr(value)` or `label !! Type: message`. A row that still differs from CPython after the ticket is left out of the
  case and listed in the HANDOFF note with both texts; it is never edited to match.
- R13. **Linux baseline** (known failures, not yours): `time_struct_time_and_strftime` (all three lanes) until C25 lands, and
  `zlib_streams` (3.15). `socket_posix_names` passes since G2-7. A report names every Linux failure and says which of these it is.
- R14. **Downloads need the owner's approval.** No ticket of this group has one.

### 2.2 Review checklist for every ticket (Opus)
1. Only the ticket's files changed; no build output committed; SPDX lines; no workflow file; `HANDOFF.md` untouched by the
   implementer.
2. No placeholder, no silent fallback, no swallowed exception; every error text is CPython's for that lane (quoted from a
   measurement, not from memory) or names the module.
3. No `Posix*` reference reachable on Windows and no `Windows*` reference reachable on Linux outside a lambda body.
4. methodsize 0 over 8000 and the sizes of the changed large methods reported; W-min and K-min logs exist; no leftover `java`
   process, lock file or scratch directory in the tree.
5. Every `subprocess.run` in new tests has `timeout=`; tests write only under their own temporary directory; R8 holds.
6. Tests would fail if the change were removed (none passes by skipping, by comparing a value with itself, or by catching the
   error it should report). Rows left out of a case are listed in the report with the reason.
7. The single-threaded path of every touched container still takes no monitor when `SyncSupport.MT` is false, and every new
   monitor is taken in the same order as the existing ones (no new lock held while Python code runs unless the ticket says so).
8. Lane-dependent behaviour branches on `LangVersion.atLeast`, and the case was run on all three lanes on both OSes.

## 3. Decisions that several tickets share

- **D1. Reference behaviour.** The lane's CPython on the same OS. A text or value this plan does not quote is measured on the
  lane interpreter before it is written; none is written from memory. Where the three lanes differ the Java code branches on
  `LangVersion.atLeast` and the case prints the lane's own value.
- **D2. Cases come from the probes.** Each ticket turns its probe (P2) into conformance cases by R12. The probes print
  addresses and timing in places; those rows are rewritten or dropped.
- **D3. Single-writer files.** `runtime/pyjvm315/runtime/PyRuntime.java` and `pyjvm315/compiler.py` are changed by slot A only.
  C12 and C13 (slot B) may need lines in `PyRuntime.java`'s iterator dispatch: the implementer hands those hunks to the lead as a
  patch file and the lead applies them between two slot-A tickets. Any other slot-B ticket that finds it must touch either file
  stops and reports.
- **D4. `SyncSupport.MT` only ever goes from false to true** (C1 decides who sets it). No ticket clears it, and no ticket adds a
  container path that is correct only while it is false unless the path is behind the flag.
- **D5. Generated tables** (C6, C7, C11) are produced by a committed tool from the lane interpreters, are deterministic (same
  bytes on rerun), are committed as text, and a test fails when the committed file differs from what the tool writes.
- **D6. Method size.** New attribute and operator code goes into new or small classes (`BuiltinSlots`, `SliceArgs`, ...), called
  from the *miss* path of the existing dispatchers. Nothing is added to `PyRuntime.getattrRaw`. Each report gives the byte size
  of every method it grew past 4000.
- **D7. Compiler tickets** (C3, C4): gates are the whole conformance suite on three lanes and both OSes, the 3000-case probe
  (floor 2918 compiles), K-min with `KMIN_COMPILER=1`, the self-hosted build, and `benchmarks/run.py` against the ticket's base
  (ABBA, 3 runs per side). The report gives the number of conformance sources whose class bytes changed.

## 4. Tickets

### C1. ctypes callbacks on C-created threads: reproducer, then `SyncSupport.MT`
Tier: **opus** (concurrency; the flag guards the unlocked path of every container). Slot B. Carries section 2. **Priority: starts
first.**
Owns: `runtime/pyjvm315/runtime/CtypesCallback.java` (`make`, `upcall`, `install`), `SyncSupport.java` (javadoc and one method),
`AtexitModule.java` (`orderedShutdown`); new `tests/conformance/ctypes_callback_cthread.py`; new
`tests/test_ctypes_callback_threads.py`; `JVM_BACKEND.md` (the ctypes and threads paragraphs; line 2004's sentence goes).
**Step 1, the reproducer (before any Java change).**
- `tests/conformance/ctypes_callback_cthread.py` from `p08_cthread.py`, with `N = 100000`, `ROUNDS = 2`. Windows: `kernel32`
  `CreateThread(None, 0, cb, None, 0, None)` with `cb = WINFUNCTYPE(c_uint32, c_void_p)(body)`, joined with
  `WaitForSingleObject(h, 30000)` and `CloseHandle`. Linux: `libc = CDLL(None)`, `pthread_create(byref(tid), None, cb, None)`
  with `cb = CFUNCTYPE(c_void_p, c_void_p)(body)`, joined with `pthread_join`. The callback thread and the main thread mutate one
  container: list `append`; dict `__setitem__` with disjoint keys; set `add`; bytearray `append`; list `append` then `pop`; dict
  set then `pop` on disjoint keys; `setattr` of 1024 names each on one instance. Each row prints `bad rounds` and the sorted set
  of error type names. No Python thread is started anywhere in the file. A last section calls one callback synchronously through
  `qsort` (`msvcrt` on Windows, libc on Linux) and prints the sorted list.
- Run it on the three lanes on Windows and on Linux **at the base** and keep the logs in the ticket's scratch directory.
  Expected on Windows (measured, 0.1): every row `bad rounds 2 of 2` on pyJVM, `0 of 2` on CPython. Linux is unmeasured (V2): if
  `CDLL(None)` or `pthread_create` does not work through pyJVM's ctypes there, stop and report; do not skip the Linux rows.
**Step 2, the fix. Decisions:**
- **When `MT` is set: when the first callback object is created.** `CtypesCallback.make` calls
  `SyncSupport.enterMultiThreaded()` as its first statement, before `stub()` and before the id is put in the map, so before any
  code address exists that C could call. This is the rule `SyncSupport` already states for `_thread`: the flag is set by a
  running Python thread itself, before another thread can reach Python code, so no unlocked operation is in flight when the
  second thread arrives.
- **Not at the first upcall.** Setting it inside `upcall` on the foreign thread is too late: the main thread may be inside an
  unlocked operation that it entered while the flag was false, and the callback thread would then take the monitor and run
  beside it. `upcall` still starts with `if (!SyncSupport.MT) SyncSupport.enterMultiThreaded();` as a guard that the design never
  takes; the test hook below proves the flag is already true there.
- **`MT` is never cleared.** The runtime cannot know that a C thread will not call again, a container cannot change from locked
  to unlocked while an operation is in flight, and the flag's contract is one-way (D4). The javadoc of `SyncSupport` gains this
  second way of setting it and the reason it stays set.
- **Cost.** `import ctypes`, loading a library and calling C functions leave the flag false (0.1). A program that creates a
  callback, even one used only synchronously (`qsort`), runs with `MT` from then on. The known costs of that mode (HANDOFF, Q1b:
  list loops about +2.5%, tuple and str loops +8-10%, bytearray `+=`/`pop` a few percent) are stated in `JVM_BACKEND.md`. V4.
- **Per-thread state of a foreign thread.** At the top of `dispatch`: `boolean foreign = PyRuntime.LOGICAL_FRAMES.get().isEmpty()
  && Thread.currentThread() != ThreadModule.MAIN` (a Python thread that calls C from Python code always has a frame; V7: the
  implementer first checks that module-level code of the main thread and a `_thread` thread's body both give `false`, and if a
  `_thread` body with no frame exists, adds a `ThreadLocal<Boolean>` set by `ThreadModule`'s two thread bodies and tests that
  instead). When `foreign`: `Tracing.touch()` before the call, and `SyncSupport.threadExit()` in a `finally` after it, so
  `PyRuntime.FRAME_STACKS` does not keep one entry per C thread that ever called back. Nested callbacks on the same foreign
  thread clean up only at the outermost one (the inner ones see a non-empty frame stack).
- **`threading` inside the callback**: `threading.get_ident()` differs from the main thread's; `threading.current_thread()` is
  whatever the lane's `threading.py` makes for an unknown thread. The case prints its type name and whether the ident differs,
  after measuring both on CPython (V8).
- **Other entrances of non-Python threads, checked by reading; decided:**
  - `AtexitModule.orderedShutdown` runs Python callbacks on a JVM shutdown-hook thread (`pyjvm-atexit`, `pyjvm-flush-std`). It
    gets `SyncSupport.enterMultiThreaded()` as its first statement. This is the weaker guarantee (a main thread that is still
    running may be inside one unlocked operation), accepted because the earlier safe point would be `atexit.register`, which
    most programs reach. The javadoc says so.
  - No change: `SignalModule` (handlers run on the main thread at safe points), `WeakrefDelivery` (the watcher thread only
    posts; callbacks run on a Python thread), `WindowsIocp.waitCallback` and `PosixCtypesDl`'s phdr callback (Java only),
    `Sqlite3Callbacks` (SQLite calls back on the calling thread), `ExtAbi` (an API call on a thread with no bound frame is
    refused), `CodecPump` (runs the Java decoder only), `ExecSupport`'s `pyjvm-compiler` thread (the caller waits in `join`).
    The reviewer rechecks this list against `grep -n "new Thread(\|ofVirtual\|upcallStub(\|addShutdownHook"` over the runtime.
- **Test hook.** `_pyjvm_rawffi._multi_threaded()` returns the flag (registered in `CtypesCallback.install` beside
  `_invoke_upcall`; documented as a test hook).
Reference (measured, three lanes, Windows): the seven rows print `bad rounds 0 of 3 errors []`; `threading.active_count()` after
the joins is 1. Not measured: Linux (V2); the `qsort` section and the `threading.current_thread()` row on either OS (V8).
Acceptance:
- Step 1's base logs show the failure on Windows 315/314/313 (and on Linux, or the stop report).
- After step 2 the case passes on 315/314/313 on Windows and Linux, 20 of 20 repeats on lane 313 on each OS.
- `tests/test_ctypes_callback_threads.py` (compiled programs, each lane, `--timeout 300`, three runs alone on each OS):
  `_multi_threaded()` is False after `import ctypes`, after `CDLL`/`WinDLL` and a C call, and after `CFUNCTYPE(c_int)(address)`;
  True after the first `CFUNCTYPE(...)(python_callable)`; a synchronous callback from module level and from a `_thread` thread
  leaves `sys._current_frames()` and `traceback.extract_stack()` working afterwards; after 200 C threads each ran one callback and
  ended, `len(sys._current_frames())` is 1.
- Still pass: `tests/test_ctypes_threads.py`, `tests/test_threads_stress.py`, `tests/test_sqlite3_threads.py`,
  `tests/test_ctypes_cpython.py` (pinned files), the `ctypes_*` and `threading_*` cases on three lanes, both OSes. No `hs_err`
  file in any run; one is a finding and is kept.
- W-min, K-min, methodsize. `print('hi')` start-up (10 runs, median) within 2 ms of the base. `benchmarks/run.py` against the base
  (ABBA, 3 runs per side): no kernel slower than 1.02 (none of them creates a callback).
Review checklist: the flag is set before `closureNew`, on every path that makes a closure (there is one: `make`); nothing sets
it from inside a container operation; nothing clears it; the cleanup never runs on the main thread or on a `_thread` thread
(the module-level test); a callback that raises still cleans up (the `finally`), and a failure inside the cleanup cannot leave
`upcall` (it stays inside the existing `catch Throwable`); the freed-callback path (`zero` and return) is unchanged; the case
would fail without the fix (the base logs); the Linux rows really ran (no `os.name` guard skips the container rows); the
callback object is kept referenced until the join in every test (a dropped callback is the caller's error and may crash).
Depends on: P1. Parallel: slot A.

### C2. `threading_imports` flake on 3.15: reproduce, diagnose, fix by the rules given
Tier: **opus** (a rare concurrent-import failure). Slot B. Carries section 2.
Owns: step 1 nothing in the tree; new `work/q1c_c2_diagnosis.md`; the fix's files are named by the diagnosis and confirmed by
the lead before step 3.
What is known: "rarely one concurrent import raises `'NoneType' object is not callable`", seen 1 of 20 on the pre-T4 tree and
once on 3.15 in a combined gate run. Measured for this plan: 0 of 80 on Windows 315 at the head (`p09_imports.py`, warm caches,
no load). Not measured: Linux, cold caches, load (V3).
Decisions:
- **Step 1, reproduce** with `p09_imports.py` (part 1 of the case; an error is recorded with its traceback frames) on lane 315:
  300 runs on Windows and 300 in WSL with warm caches; then 100 runs on each OS with a fresh `PYJVM_CACHE` directory per run
  (the build cache stays); then 100 runs on each OS while a second slot runs `threading_shared_iterators` in a loop. Each run has
  a 180 s limit and holds the run lock; the loops are scripts in the scratch directory.
- **Step 2, by result.**
  - No failure in all 1000 runs: no code change. The diagnosis file records the counts and the commands; `work/queue.md` item 9
    keeps its line with "not reproduced at `<commit>`, 1000 runs". The ticket ends.
  - A failure: the diagnosis file gives the traceback, the object that was `None`, the structure that was read unlocked or
    half-built, and the proposed change with its files. Places to look first, from reading: the 3.15 lane's native
    `_find_and_load` (`UnsupportedModules.install`, `ImportSupport.installImportAudit`), a module global read while another
    thread is still executing that module's body (importlib's `_ModuleLock` should cover it), and a class published before its
    methods are set. The implementer stops there; the lead approves or changes the design.
- **Step 3, the fix** (same ticket, second session), bound by: no new process-wide lock around Python code beyond importlib's own
  module locks; no retry or `except TypeError` around the failing call; D4 holds; the fix has a test that fails without it in at
  most 200 runs, or, if that cannot be built, a stress loop whose base failure count is in the report.
Acceptance: the diagnosis file exists with the run counts on both OSes; with a fix, `threading_imports` passes 300 of 300 on lane
315 on each OS and 100 of 100 on 313 and 314, and W-min, K-min and the `threading_*` cases pass on three lanes, both OSes.
Review checklist: the counts come from the loop logs; a "not reproduced" result did not change the case or any code; a fix names
the unlocked read it closes and does not only narrow the window (no added sleep, no reordering without a lock or a
happens-before reason); nothing was deselected.
Depends on: C1 (same slot; both touch thread start-up paths). Parallel: slot A.

### C3. Compiler: dead temporaries keep objects alive
Tier: **opus** (code generation for every function; a wrong slot clears a live value). Slot A. Carries section 2 and D7.
Owns: `pyjvm315/compiler.py` (`_store_name`, the parameter copy into the environment at line 2609, the three loop sites that use
`_iter_step`, `_emit_comprehension`, `Scope.temp` users as listed below), `pyjvm315/classfile.py` (`swap`, opcode 0x5F) and
`pyjvm315/stackmap.py` (its stack effect); new `tests/conformance/deleted_locals_collect.py`;
`work/n6/ctypes/cpython_tests.md` (row P9); `JVM_BACKEND.md`.
Cause (0.1): JVM slots that the generator fills and never clears are GC roots for as long as the function runs.
Decisions:
- **Stores to an environment or a class namespace use no temp.** In `_store_name`, the `env_mode` branch becomes: value on the
  stack; `aload env_slot`; `swap`; `ldc name`; `swap`; `invokestatic envSetLocal|envSetNonlocal`. The `namespace_slot` branch
  the same with `classNamespacePut`. `CodeBuilder.swap()` is added with its stack-map entry (both operands are references).
- **Parameters copied into the environment** (line 2609 was read: `aload scope.get(name)` then `envSetLocal`; the other
  `envSetLocal` sites at 1388, 1391, 1698, 1701, 1714, 2720 and 3222 were not read and are checked first; each that copies from
  a JVM slot is treated the same): after the copy the slot is set to `null` (`aconst_null`, `astore`), unless the generator
  reads that slot again later in the function. The implementer lists every later read of a parameter slot in environment mode first (V5); a slot with a later read
  is left alone and named in the report.
- **Loop iterators.** At the label every `for` loop leaves through (exhaustion, `else` end and `break`), the hidden iterator
  slot is set to `null`. In `_emit_comprehension` the inner iterator slots are cleared the same way and `out_slot` is cleared
  right after the result is loaded for the last time.
- **The other temps.** The implementer classifies all `.temp()` sites (81 at the base): one that can hold a value the program
  could otherwise drop before the function returns (assignment values, call results spilled for `with`, unpacking, augmented
  assignment, `match` subjects) is cleared after its last load; one that holds only values that live as long as the function
  anyway (the environment, the frame, constants) is left. The table of sites and the choice for each goes into the HANDOFF note.
  A `with` statement's manager slot is cleared when the block ends.
- An exception leaving a loop or statement does not clear its temps (the frame is unwinding or the handler is elsewhere);
  that is accepted and stated in the document.
- No runtime change. `envDelLocal` already stores `UNBOUND`.
Reference (measured, three lanes): `p14d_min.py` prints `ok` for all 17 shapes; `p14b_retention.py` `loop_var` is
`[False, False]`; `p14c_p9.py` `direct` and `runner` rows are all `ok`.
The case `deleted_locals_collect.py`: the 17 shapes of `p14d_min.py`, the unittest rows of `p14c_p9.py` (direct and through a
runner), `loop_var`, a comprehension result deleted in a method, an argument rebound to `None` in a method, a `with` manager
after its block, and the same for `bytearray` and `mmap`-free plain objects through `weakref.ref`; each calls `gc.collect()`
three times before it looks.
Acceptance: the case passes on 315/314/313 on Windows and Linux; D7's gates; in `Lib/test/test_ctypes/test_frombuffer.py` the
test `test_from_buffer` passes on both OSes (the file's other failure, `test_from_buffer_memoryview`, is the bytearray refusal
D1.7 and stays, so the file is not pinned; row P9 of `cpython_tests.md` is marked resolved with the result);
`tests/test_ctypes_cpython.py`, `tests/test_array_exports.py` and the `bytearray_export_resize`, `array_export_resize`,
`mmap_*` cases still pass. Benchmarks within 1.02 of the base on every kernel; the 3000-case probe compiles at least 2918.
Review checklist: no slot is cleared before its last load on any path (read the bytecode of a `for`/`else`/`break`/`continue`
function, a nested comprehension and a `try`/`finally` around a loop with `javap -c`); `swap` is never emitted with a
two-word value on the stack; generator and coroutine functions (which resume) do not lose a temp across a `yield` that they read
afterwards; the walrus and `StopIteration` rows of `lambda_nested_closures` still pass; the case fails at the base (the base log
is in the report); stack-map frames verify with the split verifier on all three class-file targets.
Depends on: P1. Parallel: slot B.

### C4. Compiler: comprehensions with capturing closures stay inline; walrus in a generator expression
Tier: **opus** (compiler scoping). Slot A. Carries section 2 and D7.
Owns: `pyjvm315/compiler.py` (`_emit_comprehension`, the generator-expression scope set-up, the scope analysis that
`_lambda_info` uses for walrus targets); new `tests/conformance/comprehension_closures_inline.py`,
`tests/conformance/walrus_genexpr.py`; `JVM_BACKEND.md` (the Compiler line).
Decisions:
- **A comprehension whose nested lambda or generator expression reads a comprehension target or an enclosing local is compiled
  inline, in a child scope that is in environment mode.** At entry the child gets a new environment
  (`PyRuntime.envChild(<enclosing env or null>)`, one per evaluation of the comprehension, not per iteration, so
  `[lambda: x for x in range(3)]` still gives `[2, 2, 2]`). The comprehension targets live in that environment; nested closures
  capture it as their parent. Names that are not targets resolve in the enclosing scope as today. The branch that rewrites the
  comprehension into a generator expression plus `listFrom`/`setFrom`/`dictFrom` is removed for all scopes (function, module,
  class body, lambda).
- **A walrus inside the comprehension binds in the enclosing scope**, as the inline path already does: the enclosing function's
  environment or slot, the module global, or the name declared `global`.
- **A walrus inside a generator expression binds outward too.** In the generator expression's scope each walrus target (outside
  nested lambdas) is treated as declared `nonlocal` when the enclosing scope is a function, and the name is added to that
  function's locals (the function is in environment mode because it holds a nested scope); as declared `global` when the
  enclosing scope is the module or the name is `global` there. Reads of the name inside the generator expression follow the same
  declaration. Nested generator expressions pass the declaration inward.
- CPython refuses a walrus in a comprehension iterable and in a class-body comprehension at compile time; this ticket does not
  add those checks.
- If a `Scope` in environment mode cannot be nested in a slot-mode parent (V5), stop and report before changing the design.
Reference (measured, identical on the three lanes; `cpy_out\p11_compiler_31x.out`): `walrus listcomp capture -> ([10, 11, 12],
12)`; the set and dict forms likewise; `StopIteration listcomp capture !! StopIteration: s1`; `frames listcomp capture ->
['<module>', 't', 'frames_listcomp', 'grab']`; `tb listcomp capture -> ['tb_listcomp']`; `walrus genexpr -> ([0, 2, 4], 4)`;
`walrus genexpr any -> (True, 5)`; `walrus genexpr accumulate -> ([0, 1, 3, 6], 6)`; `walrus genexpr nested -> ([[0, 0], [0, 1],
[0, 2]], 2)`; `walrus genexpr module -> ([1, 2, 3], 3)`; `walrus genexpr global -> ([0, 1, 3, 6], 6)`; `walrus genexpr lazy`
raises UnboundLocalError before the first `next` and then sees 0 and 2. pyJVM today (three lanes): the capture rows raise
UnboundLocalError or RuntimeError and show an extra `<genexpr>` frame; the genexpr rows raise UnboundLocalError or NameError, and
`accumulate` and `global` return the unchanged outer value.
Acceptance: the two cases (the first 13 rows and the next 9 of `p11_compiler.py`, plus class-body and lambda-body comprehension
rows) pass on 315/314/313 on both OSes; `lambda_nested_closures`, `comprehension_closures`, `closures`, `closure_cells`,
`class_body_closures`, `local_class_closures`, `lambdas` still pass; D7's gates.
Review checklist: one environment per comprehension evaluation, not per iteration and not shared between two evaluations
(a comprehension in a loop, and a recursive function); a comprehension target does not leak into the enclosing scope
(`x` after `[... for x in ...]` is unchanged or unbound, as before); zero-argument `super()` and `__class__` inside an inline
comprehension still work; a walrus target that is also a comprehension target is still refused as before; async comprehensions
are still refused with the same error; C3's cleared slots are not undone (the comprehension's iterator and result slots).
Depends on: C3 (same file; C3's slot rules apply to the new code). Parallel: slot B.

### C5. Unbound-name errors: texts, types, `NameError.name`
Tier: **sonnet** (texts and one exception attribute in the runtime; the cases pin every row). Slot A. Carries section 2.
Owns: `PyRuntime.java` (`requireLocal` line 2725, `envGet`, `envGetLocal`, `envDelLocal`, `envDelNonlocal`, the class-body
free-variable read), the exception construction for `NameError` (`name` attribute); new
`tests/conformance/unbound_name_texts.py`.
Decisions (texts measured identical on the three lanes):
- A local read, deleted or augmented before it is bound: `UnboundLocalError: cannot access local variable 'x' where it is not
  associated with a value`.
- A free variable read in a nested function, lambda or class body before the enclosing scope binds it, or after the enclosing
  scope deleted it: `NameError: cannot access free variable 'x' where it is not associated with a value in enclosing scope`
  (type `NameError`, not `UnboundLocalError`).
- Globals keep `NameError: name 'x' is not defined`.
- `NameError` gets a `name` attribute: the name for the "is not defined" form, `None` for the two forms above (measured:
  `UnboundLocalError(...).name is None` when raised by the interpreter). The implementer measures `e.name` for the global form
  and for a `NameError` raised by user code with and without the `name=` keyword on each lane before writing it.
Reference: the 15 `unbound ...` rows of `cpy_out\p11_compiler_31x.out`. pyJVM today: `local variable 'u1' referenced before
assignment`; the free-variable rows say `name 'u3' is not defined`; the class-body row raises UnboundLocalError; `e.name` does
not exist.
Acceptance: the case (the 15 rows, plus `e.name` rows and a `try`/`except NameError` around each UnboundLocalError) passes on
315/314/313 on both OSes; every case that prints one of the old texts is found with a search over `tests/conformance` and still
passes (they compare with CPython, so an old text there was already a failure); W-min, K-min.
Review checklist: no text is produced by string replacement on another message; the `name` attribute is set where the
exception is made, not patched on in `except` handling; traceback rendering of a NameError is unchanged except for the message;
`requireGlobal`'s callers that mean a free variable were told apart from the ones that mean a global.
Depends on: C4 (same file family, and C4 changes which reads are free variables). Parallel: slot B.

### C6. Special methods of builtin values as attributes
Tier: **opus** (it changes what `getattr` and `hasattr` answer for every builtin value; a wrong answer changes stdlib branches
silently). Slot A. Carries section 2.
Owns: new `tools/gen_builtin_slots.py`; new `runtime/pyjvm315/runtime/slots/builtin_names.txt` (generated, committed, D5); new
`runtime/pyjvm315/runtime/BuiltinSlotNames.java`, `BuiltinSlots.java`; the *default branch* (the "no such method" path) of each
value dispatcher: `StringMethods`, `PyBytesMethods`/`BinaryMethods`, `PyByteArrayMethods`, `ListMethods`, `MapMethods`,
`SetMethods`, `PyMemoryViewMethods`, `IntMethods`, `PyComplexMethods`, `SliceMethods`, and the tuple, range, float, bool and
`None` paths of `PyRuntime.callMethod`; the place where `getattr` returns a `BuiltinBoundMethod` for a builtin value without
checking the name (V6: found with `hasattr(b'', '__enter__')`); `SeqDunders.java` (folded into `BuiltinSlots`); new
`tests/conformance/builtin_special_methods.py`; new `tests/test_builtin_slots_table.py`.
Decisions:
- **The table.** `tools/gen_builtin_slots.py` takes the three lane interpreters, runs each (with `timeout=`) on an inner script
  that prints `dir(T)` for `object, int, bool, float, complex, str, bytes, bytearray, list, tuple, dict, set, frozenset, range,
  slice, memoryview, NoneType, type, dict_keys, dict_values, dict_items`, and writes one line per (type, name) with the lanes
  that have it, sorted. `BuiltinSlotNames.has(typeName, name)` answers for the running lane; the file is read on first use, never
  at start-up.
- **Scope of this ticket: the operator names.** `__repr__ __str__ __hash__ __eq__ __ne__ __lt__ __le__ __gt__ __ge__ __len__
  __iter__ __contains__ __getitem__ __setitem__ __delitem__ __reversed__ __bool__ __add__ __radd__ __mul__ __rmul__ __mod__
  __rmod__ __and__ __or__ __xor__ __sub__ __rand__ __ror__ __rxor__ __rsub__ __iand__ __ior__ __ixor__ __isub__ __iadd__ __imul__
  __init__ __format__ __bytes__ __getnewargs__ __enter__ __exit__ __buffer__ __release_buffer__ __index__ __int__ __float__
  __neg__ __pos__ __abs__ __invert__`, each for exactly the types the table lists it for. The object-protocol names are C7's.
- **`BuiltinSlots.call(self, name, args)`** returns `MISSING` for a pair the table does not have. Otherwise it forwards to the
  operator entry point the compiler emits for that operation (`pyRepr`, `pyStr`, `hash`, `len`, `iter`, `contains`, `getitem`,
  `add`, `mul`, ...). A slot wrapper never tries the other operand's reflected method.
- **Comparisons return `NotImplemented` unless the other operand is of the kind the type compares with** (measured, identical
  on the three lanes): str with str; bytes with bytes only (`b'a'.__eq__(bytearray(b'a'))` and with an array are
  `NotImplemented`); bytearray as today (Q1b T6); memoryview `__eq__`/`__ne__` with any buffer exporter and its four ordering
  methods always `NotImplemented`; range `__eq__`/`__ne__` with range, ordering `NotImplemented`; tuple with tuple; list with
  list; set and frozenset with either; dict `__eq__`/`__ne__` with dict, ordering `NotImplemented`; int and bool with int and
  bool (`(1).__lt__(2.0)` is `NotImplemented`); float with float and int; complex `__eq__`/`__ne__` with complex, float, int,
  ordering `NotImplemented`; `None.__eq__(None)` is True, anything else `NotImplemented`; slice with slice; object `__eq__` True
  for identity, else `NotImplemented`.
- **Values that are not methods**: `__hash__` of list, dict, set and bytearray is `None` (so `[].__hash__()` raises `TypeError:
  'NoneType' object is not callable`).
- **Arity**: a comparison called with no argument raises `TypeError: expected 1 argument, got 0` (measured on the three lanes);
  the other wrappers' texts are measured per lane (they differ: `dict.__setitem__()` is `  expected 2 arguments, got 0` on 3.13
  and `__setitem__ expected 2 arguments, got 0` on 3.14 and 3.15; `dict.__getitem__()` is `dict.__getitem__() takes exactly one
  argument (0 given)`).
- **`__init__`** on list, dict, set and bytearray re-initialises in place and returns `None` (`[1].__init__([3, 4])` leaves
  `[3, 4]`; `[1].__init__()` leaves `[]`); on the immutable types it accepts what `object.__init__` accepts on the lane.
- **`getattr` tells the truth**: for a builtin value and a name of the form `__x__`, `getattr` raises AttributeError (text
  `'bytes' object has no attribute '__enter__'`) unless the type's dispatcher knows the name or the table has the pair.
  Non-dunder names are not changed by this ticket.
- **Type-level access** (`str.__len__`, `set.__lt__(a, b)`): the unbound form takes the receiver first and checks it with
  CPython's text (`descriptor '__lt__' requires a 'set' object but received a 'list'`). It goes through the existing
  `PyBuiltinTypeMethods`/`builtinSlot` path; if that path cannot carry the receiver check without growing `getattrRaw`, the
  type-level rows move to C7 and the report says so.
Reference: `cpy_out\p10_dunders_31x.out` (683 rows per lane) and the list rows of `p10_builtins_31x.out`. pyJVM today: about 450
of the 683 rows differ on 315, nearly all `AttributeError` at call time.
Acceptance: `tests/test_builtin_slots_table.py` (the committed table equals the tool's output; skipped with a clear reason when a
lane interpreter is missing) passes on both OSes; the case (the rows of `p10_dunders.py` without `__sizeof__`, `__reduce__`,
`__reduce_ex__`, `__getstate__`, and without the two address-printing memoryview rows) passes on 315/314/313 on both OSes;
`inplace_method_attributes` and every `bytearray_*`, `memoryview_*`, `dict_*`, `set_*`, `iterator_types` case still passes; the
whole conformance suite on lane 315 on both OSes shows no new failure (this ticket changes `hasattr` answers); W-min, K-min,
methodsize; `print('hi')` within 2 ms of the base; `benchmarks/run.py` within 1.02 (the hot attribute paths are untouched: only
miss paths call the new code).
Review checklist: the new code is reached only after the existing dispatch missed (no extra test on the hit path; read the
bytecode of one dispatcher); `hasattr(x, name)` is False exactly where CPython's is for the 21 types and the names of the table
(a generated row-by-row check in the case, not a sample); `collections.abc` checks that read `type.__dict__` (`Iterator`,
`Buffer`, `Hashable`) give the same answers as before for the builtin iterators and for bytes, bytearray, memoryview (the
`nativeDirNames` entries they rely on are untouched); a `PyInstance` of a builtin subclass with its own Python `__eq__` is not
shadowed; no forwarding call can recurse into the same wrapper (`__repr__` of a subclass that calls `list.__repr__(self)`); the
table has no hand-edited line.
Depends on: C5 (slot order). Parallel: slot B.

### C7. `dir()` of builtin types and the object-protocol names
Tier: **sonnet** (the mechanism is C6's; this ticket adds names and switches `dir` to the table). Slot A. Carries section 2.
Owns: `BuiltinSlots.java` (the object-protocol names), `PyRuntime.java` (`defaultDir`, `nativeDirNames`); new
`tests/conformance/builtin_dir.py`.
Decisions:
- **Names added**, for the types the table lists them for: `__class__`, `__dir__`, `__getattribute__`, `__setattr__`,
  `__delattr__` (forwarding to `getattr`, `setattr`, `delattr`, with the lane's texts for a builtin value that has no settable
  attributes), `__init_subclass__`, `__subclasshook__` (object's defaults: `None` and `NotImplemented`), `__new__`,
  `__class_getitem__` (list, tuple, dict, set, frozenset, type: the existing generic-alias path), `__reduce__`, `__reduce_ex__`,
  `__getstate__` (the values CPython gives on the lane, measured first, V8; for example `range(3).__reduce__()` is `(range, (0,
  3, 1))` and `{1}.__reduce__()` is `(set, ([1],), None)`), `__sizeof__` only if pyJVM already has `sys.getsizeof` (then it
  returns the same number); otherwise it stays absent.
- **`__doc__`** of builtin types stays `None` (no docstring data in the runtime; question 10).
- **`dir(T)` and `dir(value)`** for the 21 types return the table's names for the lane **that resolve** (`hasattr` is True),
  sorted. A name of the table that this group does not provide is absent from `dir`, never listed without working. The ticket's
  report lists those names per type; the target is none except `__sizeof__` (by the rule above).
- `nativeDirNames` keeps its entries for the types the table does not cover (the builtin iterators, `code`, `object`'s special
  cases); for the 21 types it reads the table.
Reference (measured): `len(dir(bytearray))` is 90, 91, 92 on 3.13, 3.14, 3.15; list 48; str 81; int 74; dict 46; set 57; tuple
35; bytes 78; float 59, 60, 60; complex 43, 44, 44; memoryview 52, 55, 55; slice 28, 28, 29; object 24; type 48, 49, 49
(`cpy_out\p10_builtins_31x.out`). pyJVM today: bytearray 6, list 15, str 25, int 5.
Acceptance: the case prints `dir(T)` in full for the 21 types and `hasattr(T, n)` and `hasattr(value, n)` for every name; it
passes on 315/314/313 on both OSes, with the not-provided names (if any) left out of the printed lists by an explicit set in the
case that equals the list in the report. `iterator_types`, `collections_abc*`, `pickle_builtin_types`, `copy*` cases still
pass; W-min, K-min, methodsize.
Review checklist: every name `dir` lists resolves on the type and on a value (the case's own check); `dir` of a user class that
subclasses a builtin still includes the builtin's names once; `__reduce_ex__` results unpickle to an equal value for each
protocol the lane has (a round-trip row per type); `__setattr__` on a builtin value raises AttributeError with CPython's text
and never stores anything; `pickle`, `copy` and `inspect` cases show no new failure (they call these names).
Depends on: C6. Parallel: slot B.

### C8. `mappingproxy`; a type's `__dict__`
Tier: **sonnet** (one read-only mapping type and two places that return it). Slot A. Carries section 2.
Owns: new `runtime/pyjvm315/runtime/PyMappingProxy.java`; `PyRuntime.java` (the `__dict__` branch for `PyBuiltinType` at line
5056 and the one for `PyClass`; `typeName`), the `types` support that defines `MappingProxyType`; new
`tests/conformance/mappingproxy_type_dict.py`.
Decisions:
- A native type `mappingproxy` (module `builtins`, as CPython prints it): constructed from a mapping (`TypeError` for a list or
  another non-mapping, lane text measured); `__getitem__`, `get`, `keys`, `values`, `items`, `copy`, `__contains__`, `__len__`,
  `__iter__`, `__reversed__`, `__or__`/`__ror__` (a new dict), `__eq__`, `__hash__` (the mapping's), repr
  `mappingproxy({...})`; no item assignment: `d[k] = v` is `TypeError: 'mappingproxy' object does not support item assignment`
  (measure it; not in the probe) and the attribute form is `AttributeError: 'mappingproxy' object has no attribute
  '__setitem__'` (measured on 3.13 and 3.15). It reads through to the mapping it wraps; it is a view, not a copy.
  `types.MappingProxyType` is this type.
- `T.__dict__` of a builtin type is a `mappingproxy` over a `PyDict` built from C6's table: for each name of the table that
  resolves, the type-level attribute object. So `'__add__' in int.__dict__` is True and `[1] in int.__dict__` raises `TypeError:
  unhashable type: 'list'` on 3.13 (3.14 not read; 3.15: `cannot use 'list' as a dict key (unhashable type: 'list')`; the dict
  view rows show the change came with 3.14). The names
  `nativeDirNames` adds for `collections.abc` stay in it.
- `C.__dict__` of a user class is a `mappingproxy` over the class namespace (live view). `vars(C)` returns the same object.
  Writes go through `setattr` only. Question 11.
- The type names of the entries (`wrapper_descriptor`, `method_descriptor`, `getset_descriptor`, ...) are not changed by this
  ticket; rows that print them are left out and listed.
Reference: `cpy_out\p17_dictviews_31x.out`, the rows from `int __dict__ type` on. pyJVM today: `dict`, 7 keys for int, `[1] in
int.__dict__` False, `int.__dict__['__add__']` KeyError, item assignment accepted.
Acceptance: the case passes on 315/314/313 on both OSes; the whole conformance suite on lane 315 on both OSes shows no new
failure (code that wrote to `cls.__dict__` now fails as on CPython; each such place found in pyJVM's own runtime Python files is
changed to `setattr` and listed); `class_dict_view`, `dataclasses*`, `enum*`, `abc*`, `inspect*`, `typing*` cases still pass;
W-min, K-min, methodsize.
Review checklist: the proxy never copies (a class attribute added later is visible through an earlier `C.__dict__`); the proxy
of a builtin type is built once per type and lane, not per access; `isinstance(C.__dict__, dict)` is False and code in the
runtime that tested for a `Map` there still works (search `__dict__` users in the Java sources: metaclass `__prepare__`,
`type()` with three arguments, `dataclasses` support, `copyreg`); `json`, `pprint` and `repr` of a proxy match CPython.
Depends on: C7 (the names). Parallel: slot B.

### C9. Index and slice arguments: `__index__`, clamping, IndexError texts
Tier: **sonnet** (one helper applied at listed sites; the cases enumerate types times operations). Slot A. Carries section 2.
Owns: new `runtime/pyjvm315/runtime/SliceArgs.java`; `PyRuntime.java` (`normalizeIndex`, `normalizeSliceIndex`,
`normalizeSliceStop`, `asIndex` users in `getitem`, `setitem`, `delitem`, `binarySlice`, `byteArraySetSlice`, `sliceIndexes`),
`PyByteArrayMethods`, `ListMethods`, `BinaryMethods`, `StringMethods` (the `start`/`end` arguments of `find`, `index`, `count`,
`startswith`, `endswith`, and `pop`, `insert`), `ArrayOps.checkSliceIndices` (reused, not changed); new
`tests/conformance/sequence_index_arguments.py`.
Decisions (CPython's rules; texts measured, lane differences named):
- **An index** (`seq[i]`, `pop(i)`, `insert(i, v)`): an int; else `__index__` is called; a non-int result is `TypeError:
  __index__ returned non-int (type str)` on 3.13 and 3.14 and `BadI.__index__() must return an int, not str` on 3.15; an object
  without `__index__` gives the type's own text (`list indices must be integers or slices, not float`, `bytearray indices must
  be integers or slices, not str`, and so on per type, measured). An int outside the index range gives `IndexError: cannot fit
  'int' into an index-sized integer` for `seq[i]` (read, store and delete), and `OverflowError: Python int too large to convert
  to C ssize_t` for `pop(i)` and `insert(i, v)` of list and bytearray, positive or negative (measured rows in
  `cpy_out\p16_bytearray_31x.out` and `p10_builtins_31x.out`).
- **A slice bound or step**: `None`, an int, or `__index__`; anything else is `TypeError: slice indices must be integers or None
  or have an __index__ method` (3.15: without `or None`). **A bound of any size is clamped**, never an error: `ba[2**70:]` is
  empty, `ba[:2**70]` is the whole, `ba[-2**70:]` is the whole, `ba[::2**70]` is the first item. A step of 0 is `ValueError:
  slice step cannot be zero`.
- **The optional `start`/`end` of `find`, `index`, `count`, `startswith`, `endswith`** follow the slice rule (clamped,
  `__index__` honoured).
- **IndexError texts** by type and operation: `list index out of range`; `list assignment index out of range` (store and
  delete); `tuple index out of range`; `string index out of range`; `index out of range` for bytes; `bytearray index out of
  range` (read, store, delete); `range object index out of range`; `pop from empty list`; `pop index out of range` (list and
  bytearray); `pop from empty bytearray`. `normalizeIndex` gets the text from its caller; structseq and exception `args` use
  the tuple text.
- One helper class, `SliceArgs`: `index(Object, String noIndexText)`, `bound(Object)` (clamped to the int range), `step(Object)`.
  Every site listed under "Owns" calls it; `asIndex` stays for callers that mean a count, not an index.
- The order of evaluation is CPython's: the bounds' `__index__` run before the sequence's size is read (Q1b T12 fix round 3
  already does this for bytearray; lists and the others follow).
Reference: `cpy_out\p16_bytearray_31x.out` (section 3, 100 rows) and `cpy_out\p10_builtins_31x.out` (the IndexError rows).
pyJVM today: `TypeError: integer operand required: I` for every `__index__` object, including `[1, 2][I(0):I(1)]`; `IndexError:
cannot fit index into JVM list index` for every huge bound and index; `index out of range` for every type.
Acceptance: the case (the rows above for list, tuple, str, bytes, bytearray, memoryview, range, array, each for read, store,
delete, slice read, slice store, slice delete and the method arguments that apply) passes on 315/314/313 on both OSes; every
existing case that prints an IndexError still passes (they compare with CPython); `pickle_builtin_types` gets its `r[1][2]` row
back (Q1b T7 note); W-min, K-min, methodsize; `benchmarks/run.py` within 1.02 (list and tuple indexing with an int must not gain
a call: the int fast paths stay first).
Review checklist: the plain-int fast path of `getitem`/`setitem` is byte-for-byte what it was (compare `javap -c` of the two
methods' first branch); `__index__` is called exactly once per bound, in CPython's order (step, start, stop for an assignment:
measured row); a bound's `__index__` that mutates the sequence is covered by a row; no clamp hides a real error (a float bound
still raises); `bool` is accepted as an index as in CPython.
Depends on: C6 (slot order; the attribute forms `__getitem__(i)` forward here). Parallel: slot B.

### C10. Operator texts and fallbacks of builtin containers
Tier: **sonnet** (texts and two fallback rules, all pinned by rows). Slot A. Carries section 2.
Owns: `PyRuntime.java` (`add`, `iadd`, `mul`, `imul`, the set and dict operator paths, `eq`/`lt` for bytearray and bytes),
`BufferProtocol.countArg`, `SetMethods`, `MapMethods`, `BuiltinSlots` (arity texts); new
`tests/conformance/operator_texts_builtin.py`.
Decisions (texts measured; identical on the three lanes unless said):
- **Repeat counts.** `seq * n` and `seq *= n` with an int outside the index range, for list, tuple, str, bytes, bytearray, in
  operator and attribute form: `OverflowError: cannot fit 'int' into an index-sized integer`; negative counts of any size give
  the empty sequence where CPython does (measured per form: `[1].__imul__(-2**70)` raises, as does `bytearray.__imul__`).
  `seq *= 'x'`: `TypeError: can't multiply sequence by non-int of type 'str'`.
- **Concatenation.** `(1,) + [2]`: `can only concatenate tuple (not "list") to tuple`; `'a' + 1`: `can only concatenate str (not
  "int") to str`; `[1] + array('i')`: `can only concatenate list (not "array.array") to list` (native types print their full
  name); `t += [2]` the tuple text.
- **Reflected methods win over in-place sequence concatenation.** For `x += y` and `x *= y` where `x` is a list, tuple, bytes or
  bytearray and `y` is an instance whose class defines `__radd__` (or `__rmul__`), that method is called first and its result is
  the value unless it is `NotImplemented` (measured: `l += R()` is `'radd'` even when `R` is iterable; `ba += R()` likewise).
- **`bytearray` and `bytes` compare with any buffer exporter by content**: `bytearray(b'ab') == array('B', b'ab')` is True, also
  for `array('b')` and `array('H')` with the same bytes, and `<` orders by bytes; `bytes == array` likewise.
- **Set operators with a non-set**: `unsupported operand type(s) for |=: 'set' and 'list'` and the same for `&= -= ^= | & - ^`,
  for frozenset too; `dict | 1`: `unsupported operand type(s) for |: 'dict' and 'int'`; `dict |= [1]` is lane-dependent
  (`cannot convert dictionary update sequence element #0 to a sequence` on 3.13, `object is not iterable` on 3.14 and 3.15).
- **Arity texts** of the dict, tuple, str, set and list special methods called with the wrong number of arguments, per lane
  (C6 names the two that differ); `dict.get()`: `get expected at least 1 argument, got 0`.
- `list.index(5)` text is lane-dependent (`5 is not in list` on 3.13, `list.index(x): x not in list` on 3.14 and 3.15).
Reference: `cpy_out\p10_builtins_31x.out`. pyJVM today: `numeric operand required: tuple`, `integer operand required: set`,
`IndexError: cannot fit index into JVM list index`, `RuntimeError: repeated list is too long`, `ba == array` False.
Acceptance: the case passes on 315/314/313 on both OSes; `math_sumprod` (it lists operator-text rows it had to leave out: put
back the ones that now match), `inplace_method_attributes`, `array_*`, `set_*`, `dict_*` cases still pass; W-min, K-min,
methodsize; `benchmarks/run.py` within 1.02 (`+`, `+=` and `*` on lists and strs keep their fast paths first).
Review checklist: the `__radd__` rule applies only when the left operand has no in-place numeric slot (list, tuple, bytes,
bytearray), never for int, float or user instances with `__iadd__`; a str subclass or list subclass on the right is still
concatenated (no `__radd__` of the builtin base is invented); `ba == array` compares bytes, not item values, and a released or
non-contiguous view keeps Q1b T9's errors; no text was produced for a lane it was not measured on.
Depends on: C9 (shared files and the count helper). Parallel: slot B.

### C11. Dict view types
Tier: **opus** (views are live, the mutation checks are CPython's safety net, and Q1b T14 was a regression in exactly this
code). Slot A. Carries section 2.
Owns: `runtime/pyjvm315/runtime/PyDictView.java`, `PyDict.java` (only the iteration checks the views need), `PyRuntime.java`
(`typeName`, the set-operator and comparison dispatch for views), `MapMethods`; new
`tests/conformance/dict_view_types.py`.
Decisions:
- Three type names: `dict_keys`, `dict_values`, `dict_items` (`type(d.keys()).__name__`, module `builtins`), three distinct type
  objects, each refusing construction (`TypeError: cannot create 'dict_keys' instances`) and subclassing (`TypeError: type
  'dict_keys' is not an acceptable base type`); `hash(d.keys())` is `TypeError: unhashable type: 'dict_keys'`. Views
  of the other mappings that pyJVM backs with the same class (class and module namespaces, `defaultdict`, `Counter`,
  `frozendict` on 3.15, a `mappingproxy`'s views) get the same names; `OrderedDict`'s keep their Python classes.
- Attributes, from C6's table: `isdisjoint` (keys and items), `mapping` (a `mappingproxy` of the dict, C8), `__contains__`
  (keys and items; values has none), `__len__`, `__iter__`, `__reversed__`, the set operators and their reflected forms (keys
  and items; a values view raises `TypeError: unsupported operand type(s) for &: 'dict_values' and 'set'`), the six
  comparisons (keys and items as sets; values only `==` by identity), `__hash__` `None` for keys and items.
- **Mutation during a set-like operation** (measured, `p17_dictviews.py`, an `__eq__` that clears, grows or pops the dict):
  the comparisons `==`, `<=`, `<` on keys and items raise `RuntimeError: dictionary changed size during iteration` when the size
  changes; `>=` returns False; `&` in both operand orders returns the set CPython returns (empty after a clear); `isdisjoint`
  returns what CPython returns. The implementer follows `dictviews_*` and `all_contained_in` in `Objects/dictobject.c`
  (`E:\cpython`, 3.15 sources; 3.13 and 3.14 by running the case) operation by operation: which side is iterated, and that
  iteration uses the dict's own checked iterator.
- Q1b T14's rule stays: `in` on keys and items is a lookup, never an iteration.
Reference: `cpy_out\p17_dictviews_31x.out` (321 rows per lane; lane differences: the unhashable-key text, `frozendict` on
3.15). pyJVM today: one type `dict_view`; no `isdisjoint`, `mapping`, `__contains__`; with a mutating `__eq__`, `keys == {...}`,
`<=`, `<`, `>=` return True and `&` returns one element.
Acceptance: the case passes on 315/314/313 on both OSes; `dict_view_contains_mutation`, `iterator_types`,
`threading_shared_iterators`, `class_dict_view`, the `dict_*` cases still pass; on Linux the strict lane's `test_dict.py` lines
pass as at the base (53 of 53, `test_dictitems_contains_use_after_free` included); W-min, K-min, methodsize;
`benchmarks/run.py` within 1.02 (dict loops).
Review checklist: no view operation holds the dict's monitor while it runs a Python `__eq__` or `__hash__` (or, where it must,
the report says where and why CPython's result needs it); the checked iterator is the same one `for k in d` uses, so T4's
thread-safety argument still applies; a view outlives changes to its dict (it is never a snapshot); `PyDict.find`'s restart rule
(T14) is unchanged; the three names appear in `collections.abc` registration (`isinstance(d.keys(), KeysView)` True) and
`json`/`pprint` output is unchanged.
Depends on: C6 (table), C8 (`mapping`). Parallel: slot B.

### C12. Iterator pickling
Tier: **sonnet** (a `__reduce__` and `__setstate__` per iterator class, following a measured table). Slot B (D3). Carries
section 2.
Owns: `PyListIterator`, `PySeqIterator`, `PyBytesIterator`, `PyRangeIterator`, `PyNamedIterator`, `PySetIterator`,
`PyLazyIterator` (hooks only), the enumerate, zip, map, filter, array and deque iterator classes, `ItertoolsModule` (the
refusal text); new `tests/conformance/iterator_pickling.py`.
Decisions (measured, `cpy_out\p12_iterators_31x.out`):
- **Pickle and copy work, giving the same type back**, for: list, tuple, str, bytes, bytearray, range and long-range iterators,
  `list_reverseiterator`, `reversed`, enumerate, zip, map, filter, array iterator, `_deque_iterator`, `callable_iterator`, the
  sequence-protocol `iterator`. `__reduce__` returns what CPython returns (`(iter, (seq,), index)`-style tuples; the exact
  shapes are in the probe output, the `reduce` rows); `__setstate__` exists where CPython has it (list, tuple, str, bytes,
  bytearray, range, `list_reverseiterator`, `reversed`, the sequence `iterator`, array; the `setstate` column of the probe
  output says which) with CPython's clamping (measured: on a list iterator `__setstate__(2)` leaves `[3, 4]` of four items and
  `__setstate__(-5)` leaves nothing; the other kinds are measured before they are written).
- **Pickle gives a list iterator over the remaining items** for set and dict iterators (keys, values, items, and the reverse
  ones): `type(pickle.loads(...))` is `list_iterator`.
- **Refused**: `memory_iterator` (`TypeError: cannot pickle 'memory_iterator' object`), generators, `_deque_reverse_iterator`
  (a `PicklingError` whose text differs between 3.13 and 3.14), and every itertools object (`TypeError: cannot pickle
  'itertools.count' object`).
- **The 3.13 lane refuses itertools objects with the same TypeError** although CPython 3.13 still pickles them with a
  DeprecationWarning (question 6). The case guards those rows with `sys.version_info >= (3, 14)` and the document says so.
- An iterator being pulled by another thread while it is pickled: `__reduce__` reads the position under the same monitor the
  step takes in `MT` mode.
Acceptance: the case (per kind: type after a round trip for protocols 0, 2 and 5, the remaining items, `copy.copy`, the
`__reduce__` shape, `__setstate__` rows) passes on 315/314/313 on both OSes; `iterator_types`, `threading_shared_iterators`,
`pickle_builtin_types`, `copy*` cases still pass; W-min, K-min, methodsize.
Review checklist: an unpickled iterator shares nothing mutable with the original except the underlying sequence, as CPython;
an exhausted iterator pickles as exhausted (not as a fresh one); a claim held by a thread (the `hasNext`/`next` pair) is not
lost or duplicated by a concurrent `__reduce__`; the refusal texts name the type as `module.qualname` exactly as measured.
Depends on: C13 (itertools type names). Parallel: slot A.

### C13. Iterator classes: abc registration, itertools types, `repr`
Tier: **sonnet** (type objects and names for existing iterators; no change to stepping). Slot B (D3). Carries section 2.
Owns: `ItertoolsModule.java` and its iterator classes, the builtin type objects of `map`, `filter`, `enumerate`, `zip`,
`reversed` (`PyBuiltinTypeMethods`, `nativeDirNames` through a lead-applied patch), `PyNamedIterator`; new
`tests/conformance/iterator_classes.py`.
Decisions (measured, `cpy_out\p12b_tail_31x.out`):
- `map`, `filter`, `enumerate`, `zip`, `reversed` and every itertools callable are **classes**: `isinstance(itertools.count,
  type)` is True, `issubclass(T, collections.abc.Iterator)` and `isinstance(obj, Iterator)` are True, `'__next__' in dir(T)`,
  `T.__next__(obj)` and `T.__iter__(obj)` work, `T.__module__` is `builtins` or `itertools` and `T.__qualname__` the bare name
  (today pyJVM prints `builtins.itertools.count`).
- `repr`: `count(3)`, `count(3, 2)`, `count(1.5, 0.5)`, `repeat('x')`, `repeat('x', 3)` and, after one pull, `repeat('x', 2)`;
  `count` accepts any number (`count(Fraction(1, 2))`); the other itertools objects print `<itertools.chain object at 0x...>`.
- `map(f, a, b, strict=True)` exists on 3.14 and 3.15 (`ValueError: map() argument 2 is longer than argument 1`); on 3.13 the
  keyword is refused with `TypeError: map() takes no keyword arguments`.
- Not in this ticket (logged by C-R): subclassing these types, and `enumerate[int]`.
Acceptance: the case passes on 315/314/313 on both OSes; `iterator_types`, `itertools*`, `collections_abc*`,
`threading_shared_iterators` still pass; W-min, K-min, methodsize; `benchmarks/run.py` within 1.02.
Review checklist: `type(map(...)) is map` and `type(itertools.count()) is itertools.count`; the type objects are created once;
`isinstance` uses the type, not a name comparison that a user class named `count` could satisfy; `map`'s `strict` check pulls
the iterators in CPython's order (a row that counts pulls).
Depends on: C14 (same classes). Parallel: slot A.

### C14. End of iteration is not latched for wrapper iterators
Tier: **opus** (the `done` flag is part of the per-thread claim protocol of Q1b T2 and T4). Slot B. Carries section 2.
Owns: `PyLazyIterator.java` (`step`, `hasNext`, `next`, the `done` field), the map, filter, enumerate, zip iterator classes, the
adapter `iter()` returns for a Python object with `__next__`; new `tests/conformance/iterator_end_latch.py`.
Decisions (measured, three lanes):
- A source iterator that raises `StopIteration` and later yields again (`Flaky` in `p12b_tail.py`): `map`, `filter`,
  `enumerate`, `zip` and the object itself (`iter(obj)` returns `obj`) **continue**: `[1, 'Stop', 3, 'Stop', 5]`. pyJVM latches:
  `[1, 'Stop', 'Stop', 'Stop', 'Stop']`.
- `itertools.islice`, `itertools.chain` and generator expressions **latch** on CPython too (`[1, 'Stop', 'Stop', ...]`); they
  keep today's behaviour.
- Design: `PyLazyIterator` gets `boolean latchesEnd()` (default true). For a class that returns false, `step`, `hasNext` and
  `next` never set `done`: an end is reported for that call only, and the next call runs `compute()` again. The claim rules are
  unchanged: a claimed element is still delivered to its thread first; an end is never stored as a claim.
- `iter(obj)` for an instance whose class defines `__next__` and whose `__iter__` returns itself returns `obj`, not an adapter,
  where the runtime can do so; where a Java iterator adapter is needed (compiled loops), the adapter does not latch.
- An exception other than `StopIteration` from the source or the function was never latched and stays so (`map error not
  sticky` row).
Acceptance: the case (the flaky rows for the five non-latching kinds and the latching ones, the function-raises rows, and a
row with two threads pulling one `map` over a flaky source: every element delivered once, the run ends) passes on 315/314/313 on
both OSes; `threading_shared_iterators` 20 of 20 on lane 313 and 10 of 10 on 314 and 315 on each OS; `iterator_types` passes;
`benchmarks/run.py` and `perf_iter_t4.py` (`E:\pyjvm-work\q1b\`) within 1.02 of the base for list, tuple, range and map loops;
W-min, K-min, methodsize.
Review checklist: a `for` loop over a non-latching iterator still ends at the first end (the compiled loop leaves on
`ITER_END`); `hasNext()` followed by `next()` on a non-latching iterator cannot report "has next" and then throw for the same
thread (the claim covers it); two threads cannot both act on one stale "not done" read (the monitor is held as before under
`MT`); `step()` stays small enough to inline (report its size before and after).
Depends on: C1 (slot order). Parallel: slot A.

### C15. `Bench.java` models the one-step loop
Tier: **haiku** (two loops rewritten to the call the compiler emits). Slot B. Carries section 2.
Owns: `benchmarks/Bench.java` (the loops at lines 51-52 and 69-70).
Decision: each `while (PyRuntime.iterHasNext(it)) { Object i = PyRuntime.iterNext(it); ... }` becomes
`for (Object i; (i = PyRuntime.iterStep(it)) != PyRuntime.ITER_END; ) { ... }`. Nothing else changes.
Acceptance: `benchmarks/run.py` runs on Windows and prints all rows; the report gives the `runtime` rows before and after
(3 runs each, ABBA); the Java sources compile in W-min.
Review checklist: no other loop of the file still uses the pair; the benchmark's result checks (sums) are unchanged.
Depends on: none. Parallel: any.

### C16. Numbers from text and from buffers
Tier: **sonnet** (parsing rules and texts, all pinned by rows). Slot A. Carries section 2.
Owns: `PyRuntime.java` (`float_`, `floatOfBuffer`, `int_` text paths, `complex_`), `NativeSubclass.floatOf` only for the text
of a refused type (queue item 21's `__index__` change is **not** in this ticket), the `compile`/`eval` argument check
(`ExecSupport`); new `tests/conformance/number_from_text.py`, `tests/conformance/number_from_buffer.py`.
Decisions (measured; identical on the three lanes unless said):
- **`float(str)`**: surrounding whitespace is Unicode whitespace (`'\xa01.5\xa0'`, `'\u20031.5\u2003'`, `'\x851\x85'`,
  `'\x1c1\x1f'` parse); single underscores between digits are accepted (`'1_0'` is 10.0, `'1_000.000_1'`), and not leading,
  trailing, doubled or beside `.`, `e` or the sign; decimal digits of any script are accepted (`'\u0661\u0662\u0663'` is 123.0,
  fullwidth and Devanagari digits, also in the exponent and fraction) through `UnicodeTables` of the lane (G2-7), not the JDK's
  `Character`; an embedded NUL is an error (`'1\x00'`; pyJVM returns 1.0 today); `'nan'`, `'inf'`, `'infinity'` in any case with
  an optional sign.
- **The error text carries the argument**: `ValueError: could not convert string to float: '1__0'` (the `repr` of the original
  str; for bytes and bytearray `b'x'`; for a memoryview the view's `repr`). A str subclass prints its value's repr.
- **Refused types**: `float(None)`: `TypeError: float() argument must be a string or a real number, not 'NoneType'` (also list,
  tuple, dict, complex, a type, a plain instance); `int(None)`: `int() argument must be a string, a bytes-like object or a real
  number, not 'NoneType'`; `complex(None)`: `complex() first argument must be a string or a number, not 'NoneType'` on 3.13 and
  `complex() argument must be a string or a number, not NoneType` on 3.14 and 3.15.
- **`int(str)`** accepts the same whitespace (`int('\xa01\xa0')` is 1).
- **Buffers**: `int(m)` and `float(m)` parse the bytes of a contiguous memoryview, a bytearray, an `array('B')`; a
  non-contiguous or released view is the "argument must be" TypeError above (not BufferError or ValueError); `int(m, 10)` is
  `TypeError: int() can't convert non-string with explicit base`; a bad literal prints `b'zz'` for `int` and the view's repr for
  `float`; `complex(buffer)` is always the TypeError (native types named in full on 3.14 and later: `not array.array`).
- **`compile(source, ...)` and `eval(source)`** accept any contiguous bytes-like object (memoryview, bytearray, `array('B')`);
  a non-contiguous or released view is `TypeError: compile() arg 1 must be a string, bytes or AST object` (`eval`: `eval() arg 1
  must be a string, bytes or code object`); a NUL in the source is `SyntaxError: source code string cannot contain null bytes`.
Reference: `cpy_out\p13_array_conv_31x.out` (the `float(...)`, `int(...)`, `complex(...)` rows) and
`cpy_out\p15_consumers_31x.out` (the last 80 rows).
Acceptance: the two cases pass on 315/314/313 on both OSes; `float_int_overflow`, `csv_*` (QUOTE_NONNUMERIC uses the float
text), `json_speedups_*`, `struct*`, `decimal*`, `fractions*`, `pickle_builtin_types` still pass; W-min, K-min, methodsize;
`benchmarks/run.py` within 1.02 (`float(str)` of a plain ASCII literal keeps a fast path: report the time of 1e6 `float('1.5')`
before and after).
Review checklist: the ASCII fast path is tried first and the Unicode path only on a miss; the digit mapping is the lane's
Unicode version (a row with a digit added in Unicode 16 or 17, guarded by lane); underscore rules equal Python's grammar, not
Java's (`'1_'`, `'_1'`, `'1__0'`, `'1_.5'`, `'1e_1'` all fail); the repr in the error text is of the original argument, before
stripping; `float('1' * 400)` and a 300-character bad string print the full repr as CPython does; nothing here changes
`float(x)` for an object with `__float__` or `__index__`.
Depends on: C10 (slot order). Parallel: slot B.

### C17. Buffer protocol of subclasses; `bytearray.__init__`
Tier: **sonnet** (PEP 688 dispatch for two classes, following Q1b T7's working case). Slot A. Carries section 2.
Owns: `BufferProtocol.java` (`exportSelf`, `releaseSelf`), `PyMemoryView.java` (`releasedThrough`, `ofByteArray`, `obj`),
`PyByteArray.java`, `NativeSubclassMethods.java` (bytearray `__init__`), `BuiltinSlots` (plain `bytearray.__init__`); new
`tests/conformance/buffer_subclass_release.py`.
Decisions (measured, `p13_array_conv.py` rows 1-5 and `p16_bytearray.py` section 4):
- **A subclass of `array.array` or `bytearray` that defines only `__release_buffer__`** has it called once for every view made
  of the instance, when that view is released: explicitly, by a `with` block, and for the temporary view `bytes(a)` makes. The
  argument is the memoryview. With `super().__release_buffer__(view)` the export is released and the object can be resized
  again; **without** the super call CPython still lets the object resize afterwards (row `RelOnlyNoSuper`), so the release of
  the export does not depend on the override calling super.
- `memoryview(inst).obj` is the subclass instance for bytearray subclasses too (today: the payload), also for slices and casts
  of that view.
- **`bytearray.__init__`** re-initialises in place, for the plain type and for subclasses: `x.__init__(b'xyz')`, `x.__init__()`
  (empty), `x.__init__(3)` (three zero bytes), `x.__init__('é', 'latin-1')`; argument errors are the constructor's
  (`TypeError: string argument without an encoding`; more than three arguments: the lane's text). With an export alive it
  raises BufferError by Q1b T12's rule (3.13 and 3.14: not for empty to empty; 3.15: always).
Reference: the rows named above in `cpy_out\`. pyJVM today: `RelOnly`, `RelOnlyNoSuper` and the bytearray forms log nothing;
`m.obj is x` is False for a bytearray subclass; `__init__` on a subclass instance does nothing and on a plain bytearray raises
AttributeError.
Acceptance: the case passes on 315/314/313 on both OSes; `array_subclass_buffer`, `array_export_resize`,
`bytearray_export_resize` (20 of 20 repeats on lane 313 on each OS), `memoryview_*`, `ctypes_from_buffer_array` still pass;
`tests/test_array_exports.py` passes five runs on each OS; W-min, K-min, methodsize.
Review checklist: the hook is looked up on the class once per export, not per release; a `__release_buffer__` that raises
leaves the export released and reports as CPython does (measure it); a view collected without release (weak export record)
does not call the hook from the collector or from another thread's `prepareResize` (state what happens and that it matches the
array case of T7); no monitor of the bytearray is held while the Python hook runs.
Depends on: C16 (slot order). Parallel: slot B.

### C18. Native functions' `__self__`; native type names in AttributeError; array argument texts
Tier: **sonnet** (three small text and attribute fixes with rows). Slot A. Carries section 2.
Owns: `NativeTypes.java` (`fn` and module completion), the module set-up of `sys` and `binascii` (and any other module the
sweep below finds), `PyRuntime.java` (the AttributeError text for native type instances), `ArrayMethods.java`
(`__deepcopy__`, `__reduce_ex__` argument checks); rows appended to `tests/conformance/array_subclass_buffer.py` and a new
`tests/conformance/native_function_self.py`.
Decisions:
- **Every function of a native module has `__self__` equal to its module** and `__module__` equal to the module's name, as Q1b
  T7 did for the modules registered through `NativeTypes.fn(PyModule, ...)`. Measured today: `sys.intern.__self__` and
  `binascii.hexlify.__self__` are `None`. The implementer runs a sweep (a compiled program that walks `sys.builtin_module_names`
  on pyJVM and prints every function whose `__self__` is not its module, compared with the same walk on CPython) and fixes what
  it lists at the registration helper, not module by module where a helper is shared.
- **AttributeError for a missing attribute of a native type's instance names the type in full**: `'array.array' object has no
  attribute 'tag'` (all three lanes).
- `array.__deepcopy__()` with no argument: `TypeError: array.__deepcopy__() takes exactly one argument (0 given)`;
  `array.__reduce_ex__('x')`: `TypeError: __reduce_ex__ argument should be an integer`; `array.__reduce_ex__()`:
  `TypeError: __reduce_ex__() takes exactly 1 positional argument (0 given)`.
- `functools.reduce.__self__` is not part of this ticket (section 1).
Acceptance: the cases pass on 315/314/313 on both OSes; the sweep's list is empty for the modules both sides have, or each
remaining line is in the report with its reason; `pickle_builtin_types` (function pickling by `__module__`) still passes;
W-min, K-min, methodsize.
Review checklist: `__module__` did not change for a function CPython reports under another module name (the sweep compares
names, not only `__self__`); built-in functions of `builtins` keep `__self__` the builtins module; no function object is shared
between two modules with one `module` field.
Depends on: C17 (slot order). Parallel: slot B.

### C19. ctypes: the `from_buffer_copy` audit address
Tier: **sonnet** (one audit argument in the vendored Python package). Slot B. Carries section 2.
Owns: `runtime/pyjvm315/runtime/ctypes/basics.py` (lines 222-226, with `# pyJVM:` markers), `ctypes/PATCHES.md`; rows appended
to `tests/conformance/ctypes_from_buffer_array.py`.
Decisions:
- CPython raises `ctypes.cdata/buffer` with `(address, size, offset)` where the address is the source buffer's (measured:
  non-zero for bytes, bytearray, memoryview and array; for an array it equals `a.buffer_info()[0]`).
- pyJVM: for a source that has native memory (an `array.array` since Q1b T8, a memoryview of one, a ctypes object, an `mmap`)
  the event carries that address (`buffer_info()[0]` for an array). For bytes, bytearray and views of them there is no native
  address: the event keeps 0, and `PATCHES.md` says that a hook cannot dereference it on pyJVM. Question 12.
Acceptance: the appended rows (`from_buffer_copy(array)` with and without an offset, and through a memoryview of the array:
event name, argument count, `args[0] == a.buffer_info()[0]`, size and offset) pass on 315/314/313 on both OSes;
`tests/test_ctypes_pyjvm.py` and the pinned `tests/test_ctypes_cpython.py` files pass on both OSes.
Review checklist: the address is read while the array is alive and not resized (the copy happens in the same call); the
audit event is raised before the copy, as before; the `except` that produced 0 no longer hides an error for a source that has
an address.
Depends on: none. Parallel: slot A.

### C20. Byte consumers: `startswith` tuples, `re` subjects, `readinto` texts
Tier: **sonnet** (argument handling at three consumers, all pinned by rows). Slot A. Carries section 2.
Owns: `BinaryMethods.java` (`startswith`, `endswith`), `PyRuntime.requireBytesLike` (only if the tuple branch lives there),
`SreSubject.java`, `IoUtil.java` and the BytesIO and buffered-reader method tables (texts); new
`tests/conformance/bytes_startswith_tuple.py`, `tests/conformance/re_buffer_subjects.py`,
`tests/conformance/readinto_argument_texts.py`.
Decisions (measured, `cpy_out\p15_consumers_31x.out`; identical on the three lanes):
- **`bytes.startswith` / `endswith` and the bytearray forms accept a tuple** (and a tuple subclass) of bytes-like objects, with
  the optional `start`/`end` (C9's rule): `b'abcdef'.startswith((b'x', memoryview(b'abc')))` is True; `()` gives False. Errors:
  an element that is not bytes-like: `TypeError: a bytes-like object is required, not 'int'`; a non-tuple, non-bytes argument:
  `startswith first arg must be bytes or a tuple of bytes, not list`; a non-contiguous view element: `BufferError: memoryview:
  underlying buffer is not C-contiguous`. (Today every tuple raises `a bytes-like object is required`.)
- **`re` accepts any contiguous buffer exporter as subject**, `array.array` included (`re.search(b'b', array('B', b'abc'))`
  matches; an `array('i')` is matched over its bytes; `m.string` is the array; `m.group()` is bytes). A str pattern on such a
  subject: `TypeError: cannot use a string pattern on a bytes-like object`.
- **A released memoryview as `re` subject** is `TypeError: expected string or bytes-like object, got 'memoryview'`, for
  contiguous and strided views alike, in `search`, `match`, `fullmatch`, `findall`, `finditer`, `sub`, `split`, `scanner`
  (today: ValueError).
- **Texts**: `BytesIO.readinto1(bad)` says `readinto1() argument must be read-write bytes-like object, not bytes` (today it
  names `readinto()`); a missing argument is `BytesIO.readinto() takes exactly one argument (0 given)` and the same form for
  `readinto1`, `BufferedReader` and `BufferedRandom`.
Acceptance: the three cases pass on 315/314/313 on both OSes; `memoryview_noncontiguous`, `re_*`, `bytes_*`, `bytearray_*`,
`io_*` cases still pass; `test_json.test_unicode` `test_bytes_decode` passes in a run of that test file on lane 315 (it was
blocked by the tuple form); W-min, K-min, methodsize.
Review checklist: the tuple branch checks each element's contiguity and release state with the same helper Q1b T9 added
(`PyMemoryView.requireContiguous`), not a second copy; `re` holds no export on the array after the call returns (the array can
be resized) but a live `Match` keeps what CPython's keeps (measure whether `a.append` raises while `m` is alive); str subjects
and patterns are untouched (benchmark-free check: the `re_*` cases).
Depends on: C18 (slot order). Parallel: slot B.

### C21. Windows sockets: `sendto`, `recvfrom`, `recvfrom_into`
Tier: **opus** (FFM calls with socket address structures; a wrong length or layout ends the JVM). Slot B. Carries section 2.
Owns: `WindowsSocketModule.java` (three method registrations), `WindowsSockets.java` (the calls); new
`tests/conformance/socket_datagram.py`.
Decisions:
- The three methods are added to the Windows socket type with the POSIX side's signatures (`PosixSocketIo`): `sendto(data[,
  flags], address)`, `recvfrom(bufsize[, flags])`, `recvfrom_into(buffer[, nbytes[, flags]])`. They call Winsock `sendto` and
  `recvfrom` (ws2_32) through FFM with the address encoder and decoder `WindowsSockets` already uses for `connect`, `bind`,
  `accept` and `getsockname` (`AF_INET` and `AF_INET6`); blocking mode and timeouts follow the path `recv` and `send` use
  (the same wait and the same `TimeoutError`). Errors are `OSError` with the Winsock code (`[WinError 10040]` for a datagram
  larger than the buffer, measured on CPython).
- Buffer arguments: `recvfrom_into` uses Q1b T9's writer check (`recvfrom_into() argument 1 must be read-write bytes-like
  object, not bytes`; a non-contiguous view refused); `nbytes` larger than the buffer is `ValueError: nbytes is greater than the
  length of the buffer`; negative is `ValueError: negative buffersize in recvfrom_into` (both measured on the lane first, V9).
- `recvmsg`, `recvmsg_into`, `sendmsg` stay absent on Windows (CPython has them there; not this ticket; logged by C-R).
- The existing audit note stays true: `test_socket` on Windows still times out; this ticket does not claim that row.
Reference: `cpy_out\p15_consumers_31x.out` rows `socket.*` and `udp recvfrom_into`. pyJVM today: `'socket' object has no
attribute 'sendto'`.
The case: two UDP sockets on 127.0.0.1 with port 0 and a 10 s timeout; a round trip through each of the three calls; the
truncation error; the argument errors; IPv6 loopback when the host has it (guarded by a bind attempt on both sides). It runs on
both OSes (Linux already has the calls) and never sends off the loopback interface.
Acceptance: the case passes on 315/314/313 on Windows and Linux; `tests/test_import_runtime.py` passes; the `socket_*` cases
still pass; W-min, K-min, methodsize. No `hs_err` file in any run.
Review checklist: the address length passed to and read back from Winsock is checked against the structure size before the
buffer is read; the receive buffer is a native segment of exactly the requested size and the copy into the Python buffer is
bounded by the returned count; a socket closed by another thread during a blocked `recvfrom` ends with the same error as `recv`
does; every socket of the case is closed in a `finally`; no `Windows*` class loads on Linux.
Depends on: none. Parallel: slot A.

### C22. `BytesIO.getbuffer` exports
Tier: **sonnet** (the export registry of Q1b T12 applied to one more owner). Slot B. Carries section 2.
Owns: `IoBytes.java` (the BytesIO buffer: `getbuffer`, `write`, `writelines`, `truncate`, `close`, `__setstate__`, `__init__`),
`PyMemoryView.java` (only a constructor or factory for the tracked view); new
`tests/conformance/bytesio_getbuffer_exports.py`.
Decisions (measured, identical on the three lanes; `p16_bytearray.py` section 1):
- While a view from `getbuffer()` is unreleased, **every** `write` (also one that stays inside the current size, and one after
  a seek past the end), `writelines`, `truncate` (also to the same size), `close`, `__setstate__` and `__init__` raises
  `BufferError: Existing exports of data: object cannot be re-sized` (one text for all of them, `close` included). `getvalue`,
  `read` and `readinto` succeed. With two views, releasing one is not enough.
- After `release()` every operation works. A view dropped without release stops blocking once it is collected (measured:
  `getbuffer dropped view -> 3`), by the same rule as `PyByteArray.prepareResize` (one `System.gc()` outside any monitor when an
  unreleased export remains).
- The view is writable, format `B`, and writes through to the BytesIO; `getbuffer()` on a closed object is `ValueError: I/O
  operation on closed file.`
- Without `SyncSupport.MT` the registry takes no monitor, as T12's fix round 1 did for bytearray.
Reference: the 17 `getbuffer ...` rows of `cpy_out\p16_bytearray_31x.out`. pyJVM today: nothing is refused.
Acceptance: the case (the 17 rows, a two-view row, a dropped-view row, a row with a second thread releasing the view) passes on
315/314/313 on both OSes, 20 of 20 repeats on lane 313 on each OS; `io_*`, `memoryview_*`, `bytearray_export_resize`,
`pickle*` cases still pass; W-min, K-min, methodsize; the time of 200,000 `BytesIO.write(b'x')` calls with no view is within 3%
of the base (ABBA, 10 JVMs per side).
Review checklist: the check runs before any byte of the buffer changes (a refused `write` leaves position and contents as they
were); `BytesIO.getvalue()` and pickling do not count as exports; the registry holds views weakly; `close()` on an object with a
collected-but-unreleased view succeeds after the one GC; no check on the no-export fast path beyond one field read.
Depends on: none. Parallel: slot A.

### C23. bytearray slice assignment and `extend`
Tier: **sonnet** (value handling at two entry points; rows pin each rule). Slot A. Carries section 2.
Owns: `PyRuntime.byteArraySetSlice`, `ArrayOps` (the extended-slice store), `PyByteArrayMethods` (`extend`, `extendBytes`,
`extendInPlace`, `hex`), the shared
`__length_hint__` helper that `list()`, `tuple()`, `bytes()`, `bytearray()` and `extend` use; new
`tests/conformance/bytearray_slice_assign_extend.py`.
Decisions (measured, `cpy_out\p16_bytearray_31x.out` sections 2 and 6):
- **`ba[::2] = b''`** (an empty value to an extended slice with a step other than 1) **deletes the slice**, for any empty
  bytes-like value and for `[]`: `bytearray(b'abcdef')[::2] = b''` leaves `bdf`. With an export alive it raises T12's
  BufferError. A non-empty value of the wrong length keeps `ValueError: attempt to assign bytes of size 1 to extended slice of
  size 3`. `array.array` does the same (`array('B', b'abcd')[::2] = array('B')` leaves `[98, 100]`; today pyJVM raises
  ValueError), so `ArrayOps`' extended-slice store is in this ticket too. A **list** keeps its `ValueError: attempt to assign
  sequence of size 0 to extended slice of size 2`.
- **The value of a slice assignment** is a bytes-like object or an iterable of ints: `ba[0:1] = 5` is `TypeError: can assign
  only bytes, buffers, or iterables of ints in range(0, 256)` (today it writes five zero bytes); `ba[0:1] = 'a'` and `ba[::2] =
  'x'` are the same TypeError; `ba[0] = 256` is `ValueError: byte must be in range(0, 256)`.
- **`extend`**: a str argument is `TypeError: expected iterable of integers; got: 'str'`; a str *item* keeps `'str' object
  cannot be interpreted as an integer`.
- **`__length_hint__`** is consulted by `extend`, `bytearray()`, `bytes()`, `list()` (and `tuple()` on 3.13 only) and its
  errors surface: a negative hint, a non-int hint, and an exception other than TypeError raised by it. Texts are lane-dependent:
  3.13 and 3.14 `__length_hint__() should return >= 0` and `__length_hint__ must be an integer, not str`; 3.15
  `LH.__length_hint__() must return a non-negative int` and `LH.__length_hint__() must return an int, not str`. A TypeError
  raised by the hint is swallowed, as CPython does; a `__len__` that raises propagates. A hint larger than the index range is
  `OverflowError: Python int too large to convert to C ssize_t` (measured for `extend`).
- `bytearray.hex(sep, bytes_per_sep)` takes its two arguments (today: "hex() takes 0 arguments"), with `bytes.hex`'s code.
Acceptance: the case passes on 315/314/313 on both OSes; `bytearray_*`, `inplace_method_attributes`, `list_*`, `bytes_*` cases
still pass, `bytearray_export_resize` 20 of 20 on lane 313 on each OS; W-min, K-min, methodsize; the bytearray rows of
`E:\pyjvm-work\q1b\t12\bench` within 3% of the base.
Review checklist: the delete-by-empty-assignment path runs the export check and T12's locking exactly as `del ba[::2]` does
(one shared function); nothing is appended when an item fails (T12's "a bad item appends nothing"); the hint is asked once and
never trusted for correctness (an iterator longer or shorter than its hint still gives the right result); `list(x)` for a plain
list, tuple or range does not call a Python-level hint (fast paths first).
Depends on: C9 (slice helper), C20 (slot order). Parallel: slot B.

### C24. Multi-threaded slices of bytearray and list
Tier: **opus** (locking in container read and delete paths). Slot A. Carries section 2.
Owns: `PyRuntime.binarySlice`, `PyRuntime.delitem` (the list slice branch at line 1889), `PyRuntime.getitem` (list slice read)
and `setitem` (list slice store) only as far as the audit below finds them unlocked; new
`tests/conformance/threading_slice_races.py`; new `tests/test_slice_races.py`.
Measured (`p16b_threads.py`, lanes 315 and 313, Windows): reading `a[::2]` while another thread resizes the bytearray raises
`IndexError: Index 176 out of bounds for length 168` (a Java text); two threads doing `l.extend(...)`, `del l[0:8:2]`, `del
l[-4:]` on one list end with `IndexError: Index 76 out of bounds for length 75` and a wrong length. CPython: no error, final
lengths 200 and 64.
Decisions:
- Under `SyncSupport.MT`, a slice read of a bytearray (`binarySlice`, also through a memoryview of it) computes its indexes and
  copies under the bytearray's monitor; a slice delete, slice read and slice store of a list do the same under the list's
  monitor (the monitor `append`, `pop` and `PyListIterator` already take). Without `MT` nothing changes: no monitor, same code
  path (2.2 item 7).
- The bounds' `__index__` (C9) runs before the monitor is taken; the indexes are computed from the size inside it.
- **Audit first**: the implementer lists every list and bytearray operation that reads the size and then touches elements in
  two steps (slice read, store, delete, `reverse`, `sort` is known to be guarded, `index`, `count`, `remove`, `insert`,
  comparisons, `copy`, repetition, concatenation) with whether it holds the monitor under `MT`. Each unlocked one found is fixed
  in the same way and gets a row; the table goes into the HANDOFF note. Tuples, bytes and str are immutable and are not touched.
- A Java `IndexOutOfBoundsException` text must never reach Python from these paths; a real out-of-range index keeps CPython's
  text (C9).
Acceptance: the case (the two rows above plus one per operation the audit fixed; it prints error-type sets and final lengths
only) passes on 315/314/313 on both OSes; `tests/test_slice_races.py` runs the case's program 20 times per lane (`--timeout
600`) on each OS with no failure; `threading_shared_iterators`, `bytearray_export_resize` (section 10), `tests/test_threads_stress.py`
pass; `benchmarks/run.py` and `perf_iter_t4.py` within 1.02 single-threaded; the multi-threaded list-slice time is reported
(no limit: it was wrong before); W-min, K-min, methodsize.
Review checklist: no path takes two container monitors at once (a slice store whose value is another list or bytearray copies
the value first); no Python code (`__index__`, `__eq__`, an iterator's `__next__`) runs inside a monitor that did not already
hold it before this ticket; the `MT` test is the first thing on the path so the single-threaded code is unchanged (compare
`javap -c` for `binarySlice`'s non-`MT` branch); the base log shows the failure the case catches.
Depends on: C23 (same functions). Parallel: slot B.

### C25. `time.gmtime` zone is `GMT` on Linux
Tier: **sonnet** (one constant chosen by OS; the work is checking who reads it). Slot B. Carries section 2.
Owns: `runtime/pyjvm315/runtime/TimeCalendar.java` (`structOf`, line 126); rows appended to
`tests/conformance/time_struct_time_and_strftime.py`; `work/n0/baseline.md` and `work/c1/baseline.md` (a dated line, not a
rewrite); `JVM_BACKEND.md`.
**Decision: fix it, do not baseline it.** Why CPython prints `GMT`: on a platform whose `struct tm` has `tm_zone` (Linux),
`time.gmtime` copies the zone name the C library's `gmtime_r` filled in, and glibc fills in `"GMT"` whatever the process's zone
is (measured: 15 of 15 combinations of three lanes and five `TZ` values, 0.1; so the queue's "on a box in America/New_York" is
not the cause). On Windows `struct tm` has no such field and CPython uses its own literal `"UTC"`. pyJVM's Linux runtime
supports glibc on x86-64 only (`PosixNative.requireSupportedHost`), so the rule is a constant: `zone = IoFd.KERNEL ? "GMT" :
"UTC"` for the `utc` branch of `structOf`. A baseline entry would keep a wrong value in `tm_zone` and in `strftime('%Z')` for
every Linux program.
Also decided: `time.strftime('%Z', time.gmtime(0))` is `'GMT'` on Linux and `time.strftime('%z', ...)` is `'+0000'` (measured);
the implementer checks that pyJVM's `strftime` takes `%Z` from the struct's `tm_zone` and fixes it in the same file if not.
`tm_gmtoff` 0 and `tm_isdst` 0 are unchanged. `calendar.timegm`, `email.utils.formatdate(usegmt=True)` and `datetime` do not
read the field (measured values in `p18_gmt.py`'s output are unchanged by it).
Acceptance: `time_struct_time_and_strftime` passes on Linux 315/314/313 and still passes on Windows 315/314/313, with new rows
for `time.gmtime().tm_zone`, `strftime('%Z')` and `strftime('%z')` of a gmtime struct, `time.struct_time(9-tuple).tm_zone`
(`None`) and an 11-tuple's zone; the `time_*`, `datetime*`, `calendar*`, `email*` cases pass on both OSes; K-min, W-min. From
this ticket on, R13's baseline is `zlib_streams` (3.15) only.
Review checklist: no `Posix*` class is referenced (the test is `IoFd.KERNEL`, a boolean); `localtime` zones are untouched;
the Windows rows did not change; the baseline documents gained a dated line and lost nothing.
Depends on: none. Parallel: slot A.

### C-R. Docs, queue marks, full gates, pull request
Tier: **sonnet** for the documents and for judging the gates; a Haiku agent runs the fixed commands; the lead opens the pull
request. Carries section 2.
Do, on the branch head with every ticket merged:
1. **Documents.** `JVM_BACKEND.md` checked against what landed (remove the sentences at lines 1997 and 2004 that C1 and section 1
   make untrue; one paragraph each for `SyncSupport.MT` and callbacks, builtin special methods and `dir`, `mappingproxy`, dict
   views, iterator pickling, the comprehension and temp-slot changes). `work/queue.md`: items 8 to 18 marked with the date and
   the pull request, each with what was done and what stayed (OrderedDict iterators, the two accepted costs,
   `functools.reduce.__self__`, itertools pickling on 3.13, item 9's result, every row a ticket left out by R12); a new numbered
   item for the gaps of section 1 "found while planning" and for those the tickets report. `work/c1/baseline.md` and
   `work/n0/baseline.md` (C25). `STDLIB_STATUS.md` regenerated with `tools/stdlib_status.py` only if a module's row changed.
   This file's status table. `work/q2/audit` is not rerun here (no module of the audit is claimed by this group); the queue
   note says which audit rows may have moved (`_socket` on Windows, `json`, `mmap`, `unicodedata`) for the next Q2 batch.
2. **Full gates on both OSes under the exclusive lock** (`PYJVM_LOCK_EXCLUSIVE=1`), as G2-R's step 5: methodsize; the whole
   pytest suite (`--timeout 600`, overall limit 2 hours per OS; Windows with `PYJVM_REQUIRE_CTYPES_TEST=1`); conformance
   315/314/313 with cold caches and the compare step; the 3000-case probe (floor 2918 compiles); W-min and K-min (with
   `KMIN_COMPILER=1`); the strict lane on Linux; `benchmarks/run.py` against main `0e61aa3` (ABBA, 3 runs per side); start-up of
   `print('hi')` (10 runs, median). One OS at a time per checkout; a run past 3x its usual time (Windows pytest about 34 min,
   Linux about 42 min at G2-R) is stopped and the stuck test found.
3. **Pull request** `q1c` to main, opened by the lead, with the gate totals, every failure named (the Linux baseline after C25
   is `zlib_streams` on 3.15 only), what was not run (`linux-aarch64`, `macos-aarch64`, CI) and the open owner questions.
Acceptance: every ticket's case is in the suite and passes on its lanes and OSes; the gate totals and every failure are in the
HANDOFF note, each failure in the baseline or explained; no document claims more than a case shows.
Review checklist: no result or baseline file was edited to make a gate pass; the queue marks say "partly" where a sub-item
stayed; benchmarks are from this run, not from a ticket's report; the pull request text lists the tickets that stopped early
and why.
Depends on: all. Parallel: none.

## 5. Status

| Ticket | Tier | State | Result |
| --- | --- | --- | --- |
| P1-P3 | lead | not started | |
| C1 | opus | done 2026-12-14 | reproducer fails at base on all lanes and OSes, passes after; MT set at callback creation, never cleared; ThreadModule ThreadLocal (V7 fallback, outside Owns); no review findings |
| C2 | opus | not started | |
| C3 | opus | done 2026-12-14 | dead temporaries cleared; full conformance Windows 3 lanes 0 failures, Linux 315 baseline only; gaps: direct arguments, generator values, match subjects, nested comprehension target in locals, comparison result always bool; no review findings |
| C4 | opus | not started | |
| C5 | sonnet | not started | |
| C6 | opus | not started | |
| C7 | sonnet | not started | |
| C8 | sonnet | not started | |
| C9 | sonnet | not started | |
| C10 | sonnet | not started | |
| C11 | opus | not started | |
| C12 | sonnet | not started | |
| C13 | sonnet | not started | |
| C14 | opus | not started | |
| C15 | haiku | not started | |
| C16 | sonnet | not started | |
| C17 | sonnet | not started | |
| C18 | sonnet | not started | |
| C19 | sonnet | not started | |
| C20 | sonnet | not started | |
| C21 | opus | not started | |
| C22 | sonnet | not started | |
| C23 | sonnet | not started | |
| C24 | opus | not started | |
| C25 | sonnet | done 2026-12-14 | gmtime tm_zone GMT on Linux, UTC on Windows; case passes on all lanes both OSes; Linux baseline now zlib_streams only; lead-checked (one-line change) |
| C-R | sonnet | not started | |

### Gaps found during Q1c tickets (for C-R to log in `work/queue.md`)

- From planning: `__exit__` receives `None` as the traceback; frame objects have no `clear()`; `map` and `enumerate` cannot be
  subclassed and `enumerate[int]` is refused; builtin type docstrings are `None`; Windows sockets lack `recvmsg`,
  `recvmsg_into`, `sendmsg`.

## 6. Risks

- **The group is large**: 25 tickets and a closing one, 8 of them opus, 15 in the single-writer lane. Slot A is the long pole.
  Question 1 offers a split into two pull requests.
- **C1 puts programs that use callbacks into `MT` mode for good.** That is the safe choice and it has a cost (V4). The
  alternative (set the flag at the first foreign upcall) is cheaper and leaves a race of one in-flight operation. Question 2.
- **C1 on Linux is unmeasured** (V2). If pyJVM's ctypes cannot start a thread there, the reproducer needs another route before
  the fix can be proven on Linux.
- **C2 may end without a fix.** 80 clean runs at the head; the flake may be gone, or need load. The ticket is bounded to 1000
  runs and a written result.
- **C3 and C4 change every compiled class.** Each costs a full rebuild per lane and OS and the whole suite as its gate. A slot
  cleared too early is a wrong value, not a crash; the review reads bytecode for the control-flow shapes named.
- **C4's design rests on an unbuilt assumption** (V5). It has a stop condition instead of a fallback.
- **C6 changes `hasattr` answers for builtin values across the stdlib.** Code that today takes a branch because a hollow
  attribute "exists" will take the other. The whole-suite run on lane 315 is in the ticket's acceptance, and the generated
  row-by-row comparison is the guard.
- **C8 makes `cls.__dict__` read-only.** Runtime Python code of pyJVM that writes there will fail loudly; each place is fixed
  in the ticket. Question 11.
- **C11 is where Q1b T14's regression was.** Opus tier, the strict `test_dict.py` lines in the acceptance.
- **Slot B needs `PyRuntime.java` twice** (C12, C13). The lead applies those hunks between slot-A tickets (D3); a conflict there
  costs a rebuild.
- **Reference outputs live in a temp folder** until P2 copies them. If they are lost, the probes rerun in minutes on the lane
  interpreters; the pyJVM-side logs would need a build at the base.
- **Linux statements about pyJVM are all predictions** (V1). A ticket whose case fails only on Linux reports the difference;
  it does not guard the row away.

## 7. Questions for the owner

Each has a recommended default; the tickets above already carry the defaults, so no ticket waits.

1. **One pull request or two?** Recommended: two from the one branch `q1c`. The first after C1, C2, C3, C4, C5 and C25 (the
   priority item, the flake, the compiler work, the baseline fix) with full gates; the second at the end with C-R. Alternative:
   one pull request at the end.
2. **C1: when is `SyncSupport.MT` set?** Recommended: when the first ctypes callback object is created (safe; a program that
   only uses callbacks synchronously also pays the multi-thread cost from then on). Alternative: at the first upcall on a thread
   Python did not start (no cost for synchronous users; one in-flight unlocked operation of another thread can race once).
3. **C1: the atexit shutdown-hook thread** sets the flag when it starts (the weaker guarantee). Recommended: yes. Alternative:
   set it at the first `atexit.register`, which puts most programs into `MT` mode.
4. **C2: if the flake does not reproduce in 1000 runs**, close the ticket with the evidence and leave the queue line open with
   the count. Recommended: yes.
5. **`OrderedDict` iterators** (`odict_iterator` names and pickling) need a native `OrderedDict`. Recommended: not in Q1c; the
   queue line moves to the Q2 `_collections` work.
6. **itertools pickling on the 3.13 lane** (deprecated there, removed in 3.14). Recommended: not implemented; pyJVM raises the
   3.14 TypeError on 3.13 too, documented as a divergence.
7. **`functools.reduce.__self__`** needs a native `_functools` (a proposed tier, unconfirmed). Recommended: out of Q1c; decided
   with that module's tier.
8. **The accepted costs**: multi-threaded tuple and str loops (+8-10%), bytearray `+=`/`pop` under the default heap (+4-9% in a
   mixed run) and `memoryview(bytearray)` create and release (+39%). Recommended: no ticket; the queue lines are closed as
   "accepted, measured in Q1b". Alternative: one opus ticket for a lock-free index in `PySeqIterator` (estimated to recover
   at most about half of the loop cost; not measured).
9. **C21 (Windows `sendto`, `recvfrom`, `recvfrom_into`)**: in Q1c, or with the Q2 batch for `_socket` on Windows (whose test
   file still times out)? Recommended: in Q1c; it is one session and item 15 names it.
10. **Docstrings of builtin types stay `None`**, so `T.__doc__` differs from CPython while `dir(T)` matches. Recommended: accept;
    docstring data is its own item.
11. **C8: a user class's `__dict__` becomes a read-only `mappingproxy`** (CPython's behaviour; `cls.__dict__[k] = v` then raises
    TypeError). Recommended: yes.
12. **C19: the audit address for bytes and bytearray sources stays 0** (no native address exists on pyJVM). Recommended: accept
    and document.
13. **Gaps found while planning** (`__exit__` gets `None` as traceback, no `frame.clear()`, no subclassing of `map` and
    `enumerate`, the missing Windows `recvmsg` family): logged in `work/queue.md` by C-R, no ticket in Q1c. Recommended: yes;
    the first two may deserve to be next, since `unittest` and `traceback` use them.

## 8. Owner answers and lead defaults

None yet (2026-12-14). Until the owner answers, every question's recommended default applies as a **lead default: the owner has
not confirmed it and may change it**. The lead fills this table when answers arrive and notes the tickets each one changes.

| # | Question | Answer | From | Where it is applied |
| --- | --- | --- | --- | --- |
| 1 | One pull request or two | pending (default: two) | | C-R |
| 2 | When `MT` is set | pending (default: at callback creation) | | C1 |
| 3 | atexit hook thread sets `MT` | pending (default: yes) | | C1 |
| 4 | C2 closes without a fix after 1000 clean runs | pending (default: yes) | | C2 |
| 5 | `OrderedDict` iterators | pending (default: out of Q1c) | | section 1, C-R |
| 6 | itertools pickling on 3.13 | pending (default: not implemented) | | C12 |
| 7 | `functools.reduce.__self__` | pending (default: out of Q1c) | | section 1, C18 |
| 8 | Accepted costs | pending (default: no ticket) | | section 1, C-R |
| 9 | C21 in Q1c | pending (default: yes) | | C21 |
| 10 | Builtin docstrings stay `None` | pending (default: accept) | | C7 |
| 11 | Class `__dict__` read-only | pending (default: yes) | | C8 |
| 12 | Audit address 0 for heap sources | pending (default: accept) | | C19 |
| 13 | Planning-time gaps logged, not ticketed | pending (default: yes) | | C-R |
