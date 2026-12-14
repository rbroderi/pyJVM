<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Q2 plan: Phase 4, native module replacement layer. Group split, and tickets for group 1 (branch `q2`)

Planner output, 2026-12-12. Base: `q2` = main `7242da0`. Sources read: `work/queue.md` (Q2), `ROADMAP.md` (Phase 4, tier table, exit
gate), `NATIVE_EXTENSIONS_PLAN.md` (tickets, milestones, R2-01 and R4-01 status), `STDLIB_STATUS.md`, `work/r2_01_plan.md`,
`work/q1b_plan.md`, the Q1/Q1b entries of `HANDOFF.md`, and the code named in each ticket. Nothing in the repository was built or
edited; this file is the only repository change. Scratch (probe, runner, WSL facts): `E:\pyjvm-work\q2\plan\`.

Executors: one implementer per ticket at the ticket's tier (never Fable). After the implementer reports, a Haiku agent reruns the
acceptance commands, a fresh Opus agent reviews the diff against the ticket's checklist plus section 3.2, a fix round follows if
needed, then the lead appends the HANDOFF entry, commits and pushes. An implementer who finds a fact that contradicts this plan stops
and reports; they do not pick an alternative.

## 0. What was measured, and what was not

### 0.1 Measured (2026-12-12)
- **Imports on the built pyJVM, Windows, lanes 3.15 and 3.13** (slot B `E:\pyjvm-work\wt-n5-B` at `ea0636b`, the same sources as
  the base; one JVM per lane, under the run lock; `tier_imports.py`, `probe.log`). 162 names per lane. Of the names in the roadmap's
  tier A-D table that CPython imports on Windows, these fail on pyJVM, all with `ModuleNotFoundError`: `cmath`, `_hashlib`,
  `_ssl` (and `ssl`), `_bz2` (`bz2`), `_lzma` (`lzma`), `_csv` (`csv`), `unicodedata`, `_json`, `_asyncio`, `mmap`. Everything else
  in tiers A-D imports (the POSIX-only names are absent on both sides, as they should be). Tier E: `_tkinter`, `tkinter`,
  `_testinternalcapi`, `_testcapi`, `readline` raise CPython's generic `No module named '...'`; `os.fork` and `os.forkpty` are absent.
  Outside the table and absent on pyJVM while CPython has them: `pyexpat`, `_elementtree`, `_datetime`, `_decimal`, `_pickle`,
  `_bisect`, `_heapq`, `_functools`, `_abc`, `_stat`, `_statistics`, `_zoneinfo`, `_uuid`, `_lsprof`, `_symtable`, `_tracemalloc`,
  `_multiprocessing`, `_interpreters`, `faulthandler`, `_suggestions`, `_sysconfig`, `_wmi`, and on 3.15 also `_zstd`,
  `_remote_debugging`, `_hmac`, `_types`. So the tier A fallbacks are really in use, and `pyexpat` (needed by `xml.etree`'s parser,
  `plistlib`, `xmlrpc`) is in no tier.
- **Toolchains.** Windows: cargo/rustc 1.100.0 (`x86_64-pc-windows-msvc`) on PATH, Temurin 25.0.5, uv 0.13.8. WSL: cargo/rustc
  1.100.1 in `~/.cargo/bin` (**not on PATH**; `tools/native_build.find_cargo()` finds it), one target (`x86_64-unknown-linux-gnu`),
  Temurin 25.0.5.1 through `~/pyjvm-env.sh`, uv 0.13.12, cc 13.3.0, 30 GB RAM, 32 CPUs. `~/.cargo/registry` is empty (8 KB): every
  Rust build so far ran offline against `rust/vendor/` (`rust/.cargo/config.toml` replaces crates.io with it).
- **CPython test corpus.** `E:\cpython` and `~/cpython` are at `5b28ebd109` (3.15, `Lib` only; `Modules/` and
  `Misc/stable_abi.toml` are not checked out). The uv lane interpreters ship **no** `Lib/test` on either OS (3.13.18, 3.14.10,
  3.15.2 all checked). So whole test files can be run for the 3.15 lane only, as the strict lane and `tests/test_ctypes_cpython.py`
  already do. The test names of section 5 exist in that corpus (checked; `test_io`, `test_os`, `test_json`, `test_string`,
  `test_warnings`, `test_asyncio`, `test_sqlite3`, `test_ctypes` are packages there; `test_warnings` keeps its tests in
  `__init__.py`; the six packages run with `.*` have 132 `test_*.py` files).
- **Slots.** Windows `wt-n5-A` is at `4853380`, `wt-n5-B` at `ea0636b`, both clean. WSL `~/pyjvm-n5-A` is at `5dd67d8` with 1
  changed file, `~/pyjvm-n5-B` at `4853380` with 7 changed files (left from Q1b patches). No run-lock file was held.
- **Code facts used by the tickets.** The module table is `ImportSupport.createNative` (`ImportSupport.java:62`, about 75 names) plus
  six names in `PyRuntime.importNative` (`PyRuntime.java:166`); the compiler mirror is `compiler.py:293 NATIVE_MODULES`, used at
  `compiler.py:3092`, `:3145`, `:3160`. An import the compiler cannot resolve already goes to importlib at run time
  (`ImportSupport.importName` -> `_bootstrap.__import__`), where `BuiltinImporter` asks `_imp.is_builtin` and `_imp.create_builtin`
  (`ImpModule.java:29-34`). There is exactly one call site of a native function body (`PyRuntime.java:3035`). The build key
  (`selfhost.build_key`) covers `pyjvm315/*.py` (not sub-packages) and everything under `runtime/`. The self-hosted compiler is built
  from a fixed list (`selfhost.CORE`), so a new `pyjvm315/ext/` package is in neither.

### 0.2 Not verified (each is checked by ticket 0 or flagged in its ticket)
- U1. Imports on Linux and on the 3.14 lane; any import of a `Lib` wrapper beyond the names probed. `STDLIB_STATUS.md` (Linux,
  lanes 3.13 and 3.15) agrees with the Windows list above for `_bz2`, `_lzma`, `_csv`, `_ssl`, `unicodedata`, `mmap`, `pyexpat`.
- U2. No whole `Lib/test` file was run for this plan. Run times, hangs and pass rates are unknown; ticket A3 measures them.
- U3. That `tools/run_cpython_test.py` works on Windows as it is (it makes a directory symlink with `Path.symlink_to`).
  `tests/test_ctypes_cpython.py` uses it on Windows, so it is believed to work on this machine.
- U4. That `tools/pyjvm_regrtest.py` loads a test *package* (`test.test_json`) correctly on pyJVM. The plan avoids the question:
  packages are run one submodule at a time.
- U5. That cargo resolves `pyjvm = "0.1"` through `--config patch.crates-io.pyjvm.path=...` while offline with a directory source.
  Ticket 0 spike S1; the fallback is decided there.
- U6. That a proc-macro crate with `syn` builds offline on both machines from `rust/vendor/` (S2), and that the host CPython can
  load a freshly built `cdylib` with `ctypes` and read a static table from it on Windows (S3).
- U7. Benchmark cost of ticket E1 (the registry replaces a `switch` on a path that runs once per module, so none is expected).
- U8. `linux-aarch64` and `macos-aarch64`: nothing in this group can be run there (no machine, no CI).

## 1. Group split for Q2

One branch, one ticket plan and one pull request per group. The order is the queue's, with the audit's gaps slotted in.

| Group | Branch | Content | Waits on |
| --- | --- | --- | --- |
| G1 | `q2` | Queue items 1 and 2: the module audit (tickets A1-A4) and milestone M1 (R1-01, R1-02, R2-02, R2-03, R2-04, R3-01) | nothing |
| G2 | `q2-gaps1` | First batch of audit gaps, by the rule of section 6: modules that do not import (`cmath`, `_csv`, `_bz2`, `_lzma`, `unicodedata`, `mmap`, `_hashlib` KDFs; the tier E messages in the form of owner answer 4; `_ssl`, `pyexpat` and any other module needing a vendored library after the owner approves that library) | G1 (A4) |
| G3 | `q2-m2` | M2, PyO3 parity: R1-03, R1-04, R2-05, R2-06, R2-07, R3-02, R3-03 | G1 |
| G4 | `q2-m3` | M3, first C extension: C-01, C-02, C-03 | R2-02 (G1), R2-07 (G3) |
| G5.. | `q2-gapsN` | Later audit batches: test files below the floor, 12 tickets at most per group | G1; each batch planned from `gaps.json` |
| G6 | `q2-m4` | M4: C-04, C-05, C-06, C-08, R3-05 | G4, and roadmap P2-03, P2-04, P2-06, P2-09, P2-10 (the planner of G6 checks each one's state first) |
| G7 | `q2-m5` | M5: C-07, C-09, C-10, R3-06, spike C-11 | G6 |
| G8 | `q2-m6` | M6: R1-05, R1-06, R2-08, R3-04 | G7; R1-06 and R3-04 also wait on interop tickets I-02 and I-04, which are not started, so G8 may ship R1-05 and R2-08 only |

The first gap batch (G2) runs before M2 (G3): owner answer 5 (section 8).

**Why G1 is items 1 and 2 together, as expected.** The two tracks share no file (audit: `tools/`, `work/q2/audit/`; M1: `runtime/`
`Ext*`, `rust/`, `pyjvm315/ext/`), so they run in two slots at once, and the audit is mostly machine time. Two changes to the
queue's wording, both inside G1:
1. **R1-01 is cut to what M1 needs** (design D1): the registry and `--ext-path` stay lead-run in ticket E1; the "array-based calling
   convention" is added for extension functions only (ticket E2) and the 75 existing Java modules keep their `(List, Map)` lambdas.
   Converting them would touch every module file for no M1 behaviour.
2. **R1-02's differential cases move to E4**, the first ticket where Python can call something that uses the converter table.

## 2. Group 1 tickets

| id | title | tier | depends on | may run in parallel with |
| --- | --- | --- | --- | --- |
| T0 | Environment, slots, baselines, spikes, vendoring of the macro crates (**lead-run steps**) | sonnet | none | none |
| A1 | Audit tool, module table, skip reasons in the test runner | sonnet | T0 | E1 (edit time only) |
| A2 | Import measurements: 3 lanes, both OSes | haiku | A1 | E-track |
| A3 | Test-file measurements: 3.15 lane, both OSes | sonnet | A2 | E-track |
| A4 | Gap list, report, tier-table corrections | sonnet | A3 | E-track |
| E1 | R1-01: `ExtensionRegistry`, `--ext-path` (**lead-run**) | opus | T0 | nothing while its gates run |
| E2 | R1-02: descriptor format, signature strings, converter table, array calls | sonnet | E1 | A-track |
| E3 | R2-02: ABI v0.1 (`pyjvm-sys`, upcall table, handles, errors), module loading | opus | E2 | A-track |
| E4 | R2-03: direct call path; the conversion cases | opus | E3 | A-track |
| E5 | R2-04: `pyjvm` and `pyjvm-macros`; `fastmath` and its twin | opus | E4, T0 step 4 | A-track |
| E6 | R3-01: `pyjvm-ext new`, `develop`, `build`, `test`; M1 end to end | sonnet | E5 | A-track |
| F1 | Docs, queue marks, plan status, full gates, pull request | sonnet (Haiku runs the gates) | all | none |

Order: T0; then slot B runs A1, A2, A3, A4 while slot A runs E1 ... E6; then F1 alone. The run lock has three slots, so one
A-track run and one E-track run can be in flight together; E1's full gates and F1 take the exclusive lock, and A3 must be between
test files then (it takes the lock per test file, so it simply waits). E1 edits `compiler.py` and E4 edits
`pyjvm315/conformance.py`: after each, every build cache rebuilds once per lane and OS. Push after each ticket.

**Lead-run tickets and what the lead does.**
- **T0 step 4 (network; approved by the owner, answer 2).** The lead runs `cargo vendor` once to add `syn`, `quote`, `proc-macro2` and
  `unicode-ident` to `rust/vendor/`. It downloads third-party code; no agent runs it on its own.
- **T0 step 2.** Settled (lead default, answer 8): each WSL clone's diff is saved to `E:\pyjvm-work\q2\t0\`, then discarded. The
  lead only checks that both diff files exist before the reset.
- **E1.** An Opus agent writes the diff, but the lead owns everything around it: starts it in a quiet window (no other E ticket
  open, A-track limited to runs that hold a non-exclusive lock), runs the full gates on both OSes itself (probe, self-host and
  benchmarks included, because `compiler.py` and `PyRuntime.java` change), compares the benchmark numbers with T0's, commits, pushes
  and only then opens E2. E1 is never merged with a red or skipped gate.
- **F1.** The lead opens the pull request and records in `NATIVE_EXTENSIONS_PLAN.md` what deviates from its ticket table.

## 3. Rules for every brief (copy into each)

### 3.1 Working rules
- Slots: A is `E:\pyjvm-work\wt-n5-A` plus WSL `~/pyjvm-n5-A`; B is `E:\pyjvm-work\wt-n5-B` plus `~/pyjvm-n5-B`. Branch `q2`.
  Refresh a WSL clone after each Windows push with `bash /mnt/e/pyjvm-work/n6/refresh_one.sh <A|B> win/q2`. Scratch:
  `E:\pyjvm-work\q2\<ticket>\` and `~/pyjvm-work/q2/<ticket>/`. Evidence that is kept goes under `work/q2/`.
- Python only through `uv run --no-project` or a lane venv interpreter by full path; never bare `python3` or `pip`.
- Create and change files with the Write and Edit tools only. Never through Bash (no heredoc, `tee`, `cat >`). Bulk edits: a `.py`
  script written with Write, run with uv. No backslashes in Bash commands. WSL commands go in a script file run with
  `MSYS_NO_PATHCONV=1 wsl -e bash /mnt/e/...` (strip CRs from the script first).
- Run lock: every JVM run (build, case, pytest, probe, test file) holds a slot. PowerShell: set `$work='E:\pyjvm-work'`,
  `$env:PYJVM_WORK='E:\pyjvm-work'`, `$env:PYJVM_MAIN='E:\pyjvm'`, dot-source `E:\pyjvm\work\n0\RunLock.ps1`, then
  `$h = Enter-RunLock "<ticket> <what>"; try { ... } finally { Exit-RunLock $h }`. **Pass `$h` to `Exit-RunLock`.** WSL:
  `work/n0/run_lock.sh` (`take_lock`, `drop_lock`). Full gates set `PYJVM_LOCK_EXCLUSIVE=1`. Never two full suites at once.
  `E:\pyjvm-work\q2\plan\run_probe.ps1` is a working example with a timeout and a tree kill.
- Every test, build and gate command has a timeout (`pytest --timeout`, `timeout` in WSL, `WaitForExit` plus `taskkill /T` in
  PowerShell, `timeout=` on every `subprocess.run`). A run past 3x its normal time is hung: stop it, find the stuck test.
- Signals go only to your own children. Never run `test_preexec_fork_failure`. Do not shut down WSL.
- Windows never loads a `Posix*` class and Linux never a `Windows*` class (`tests/test_import_runtime.py` checks the first).
- No method over 8000 bytes (`python -m pyjvm315.methodsize --runtime`).
- Never commit a jar, class file, native library (`.dll`, `.so`, `.dylib`, `.rlib`), cargo `target/` directory or database.
- No placeholders: what is not implemented is absent or raises a clear error; no `catch` turns a failure into a default.
- Dev builds may download; end users download nothing beyond pyJVM. All Python that ships in the runtime is compiled at build time
  (`cli.RUNTIME_SOURCES`); this group ships no new runtime `.py`.
- No change under `.github/workflows` (the token has no `workflow` scope and CI does not run). Gates are local.
- New `.java` files start with `// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception`; new
  `pyjvm315/**/*.py`, `tools/*.py`, `tests/*.py` with `# SPDX-License-Identifier: GPL-3.0-or-later`; `rust/**/*.rs` of the shipped
  crates (`pyjvm-sys`, `pyjvm-macros`, `pyjvm`) with the linking-exception id, test crates with the plain id.
- `HANDOFF.md` is append-only and edited by the lead; each report ends with the dated entry text. Implementers do not commit.
- Known Linux baseline failures, not yours: `socket_posix_names` (all lanes), `zlib_streams` (3.15),
  `time_struct_time_and_strftime` (all lanes).
- Gates: **W-min** `work\c1\wmin.ps1 -Tree <slot>`; **K-min** `KMIN_STEPS="javac methodsize lmin" PYJVM_TREE=<clone> bash
  work/c1/kmin.sh` (add `KMIN_COMPILER=1` when `compiler.py` changed); **W-ext / K-ext** (written by T0): the `tests/test_ext_*.py`
  files under `.venv315`, `.venv314`, `.venv313` in turn with `PYJVM_REQUIRE_RUST=1`, `--timeout 900` per test inside an overall
  3600 s. Every new pytest file is first run alone three times.

### 3.2 Review checklist for every ticket (Opus)
1. Only the ticket's files changed; no build output committed; SPDX lines; no workflow file.
2. No placeholder, no silent fallback, no swallowed exception; every error text names the module and what to do.
3. No `Posix*` or `Windows*` reference from an `Ext*` class or from `ExtensionRegistry` outside a lambda body.
4. methodsize 0 over 8000; W-min and K-min logs exist; no leftover `java` process, lock file or scratch directory in the tree.
5. Every `subprocess.run` in new tests has `timeout=`; tests write only under their own temporary directory and set
   `PYJVM_NATIVE_CACHE` there; `PYJVM_REQUIRE_RUST=1` turns a missing cargo into a failure, not a skip.
6. Tests would fail if the feature were removed (no test that passes by skipping, by comparing a value with itself, or by
   catching the error it should report).

## 4. Design decisions for M1 (all decided; tickets refer to them)

**D1. R1-01 in three pieces.** (a) `ExtensionRegistry` replaces both name switches (E1). (b) `--ext-path` gives the compiler the
names of extension modules, nothing else (E1). (c) The array calling convention is `NativeFunction.ArrayBody` plus
`ExtSignature.bind` (E2): an extension function is an ordinary `NativeFunction` whose `(List, Map)` body binds the arguments to an
`Object[]` in signature order and calls the array body. `PyRuntime.callFunction` is not changed, so no existing call gets slower.
Existing Java modules are not converted.

**D2. How an extension module is found and imported.**
- A module is described by `META-INF/pyjvm/extensions/<module>.json`. The registry looks, in order, at (1) the class path
  (`ClassLoader.getResources`), (2) each entry of the environment variable `PYJVM_EXT_PATH` (`File.pathSeparator` list of jars or
  directories with the same layout). The first hit wins; a second hit for the same name at another location is ignored, and with
  `PYJVM_NATIVE_TRACE=1` one line says so. Module names match `^[A-Za-z_][A-Za-z0-9_]*$` (no dotted names in M1) and may not equal
  a built-in module's name (`ImportError: extension module '<m>' at <url> has the name of a built-in module`).
- Statically: with `--ext-path`, `import fastmath` compiles to `PyRuntime.importNative("fastmath")`, as for built-in modules.
  Dynamically (no `--ext-path`, or `importlib.import_module`): `_imp.is_builtin` and `_imp.create_builtin` answer for extension
  modules too, so importlib's `BuiltinImporter` serves them. Consequence, accepted until R1-05 (M6): an extension module's
  `__spec__.origin` is `'built-in'` on the dynamic path and it has no `__spec__` on the static path; `importlib.reload` is not
  supported. `sys.builtin_module_names` lists the built-in Java modules only.
- The library is opened on first import only, through `NativeLoader` (in place for a directory, `NativeLibCache` for a jar).
  A failure is an `ImportError` with `name` set, is not remembered, and the next import tries again.

**D3. Descriptor (schema 0).** One JSON object; unknown keys are an error.
`{"schema": 0, "module": "<name>", "kind": "pyjvm", "abi": "0.1", "version": "<crate version>", "doc": <string|null>,
"libraries": {"<tag>": "<path from the archive root>"}, "functions": [{"name", "signature", "doc": <string|null>,
"path": "direct"|"handle"}], "exceptions": [{"name", "base": "<builtin exception name>", "doc": <string|null>}]}`.
`<tag>` is one of `NativeLoader`'s four; libraries live at `META-INF/pyjvm/native/<tag>/<file>`. The descriptor is written by the
build tool from the library's own table (D5); at import the runtime compares the two and refuses a mismatch.

**D4. Signature string** (the contract between the macros, the build tool and the runtime; ASCII, no spaces):
`"(" items ")" "->" ret ["!"]`. `items`: comma-separated; an item is `/` (everything before is positional-only), `*` (everything
after is keyword-only) or `name ":" type ["=" default]`. Types: `i8 i16 i32 i64 u8 u16 u32 u64 isize usize f32 f64 bool str bytes`,
`vec<T>` for a scalar `T` other than `u8`, `opt<T>` for any of the former, and `obj` (handle path only). `ret`: a type, or `unit`.
`!` marks a function that can raise. Default: `None`, `True`, `False`, a decimal integer, a float in `repr` form, or a JSON string.
No `*args` or `**kwargs` in ABI 0.1. Examples: `(a:i64,b:i64)->i64`; `(xs:vec<f64>,*,strict:bool=False)->f64!`;
`(data:bytes)->u32`. Parsed by `ExtSignature.parse` (Java) and `pyjvm315/ext/descriptor.py: parse_signature` (Python); both reject
anything else with the offset of the first bad character.

**D5. ABI v0.1** (`rust/pyjvm-sys` is its only definition; `abi_major` 0, `abi_minor` 1; the runtime loads major 0 with minor <= 1
and refuses others with `ImportError: extension module '<m>' was built for pyJVM extension ABI <a>.<b>; this runtime provides 0.1`).
- One exported symbol per module: `pyjvm_ext_init_<module>(api: *const PjApi) -> *const PjModuleDef`. It must work with a null
  `api` (the build tool calls it that way to read the table) and must not call the API during init. Null result: with a pending
  error, `ImportError: initialisation of extension module '<m>' failed` chained to it; without, the same text plus
  ` (no error was set)`.
- `#[repr(C)]` types: `PjHandle = u64` (0 is "no object / error"); `PjBuf { ptr: *mut u8, len: usize, cap: usize }` (lengths in
  elements); `PjFunctionDef { name, signature, doc: *const c_char, flags: u32, ptr: *const c_void }` (flag bit 0 set = handle
  path); `PjExceptionDef { name: *const c_char, base: u32, doc: *const c_char, id_slot: *mut u32 }`;
  `PjModuleDef { abi_major: u32, abi_minor: u32, name, doc, version: *const c_char, n_functions: usize, functions: *const
  PjFunctionDef, n_exceptions: usize, exceptions: *const PjExceptionDef, free_buf: extern "C" fn(ptr: *mut u8, cap_bytes: usize,
  align: usize) }`.
- `PjApi { size: usize, abi_major: u32, abi_minor: u32, ...function pointers }`, in this order, append-only afterwards:
  `err_set(kind: u32, msg: *const u8, len: usize)`, `err_set_os(kind: u32, errno: i32, msg, len)`, `err_set_object(exc) -> i32`,
  `err_occurred() -> i32`, `err_fetch() -> PjHandle`, `err_clear()`, `handle_dup(h) -> PjHandle`, `handle_drop(h)`,
  `global_new(h) -> PjHandle`, `global_drop(g)`, `none() -> PjHandle`, `bool_new(u8)`, `int_from_i64(i64)`, `int_from_u64(u64)`,
  `float_new(f64)`, `str_new(ptr, len)`, `bytes_new(ptr, len)`, `int_as_i64(h, *mut i64) -> i32`, `int_as_u64(h, *mut u64) -> i32`,
  `float_as_f64(h, *mut f64) -> i32`, `is_true(h) -> i32`, `str_as_utf8(h, *mut PjBuf) -> i32`, `bytes_as(h, *mut PjBuf) -> i32`,
  `type_name(h, *mut PjBuf) -> i32`, `repr_of(h) -> PjHandle`, `str_of(h) -> PjHandle`, `getattr(h, name, len) -> PjHandle`,
  `setattr(h, name, len, v) -> i32`, `call(callable, args: *const PjHandle, nargs: usize) -> PjHandle`,
  `len(h, *mut usize) -> i32`, `getitem_index(h, isize) -> PjHandle`, `list_new() -> PjHandle`, `list_append(list, item) -> i32`,
  `tuple_new(items: *const PjHandle, n: usize) -> PjHandle`. Status results: 0 ok, -1 error set (`is_true`: 1, 0, -1). A handle
  result of 0 means an error is set. Buffers written by `str_as_utf8`, `bytes_as`, `type_name` belong to the runtime and stay valid
  until the current extension call returns (`cap` is 0; the extension never frees them).
- **Exception kinds** (`u32`, ABI): 1 BaseException, 2 Exception, 3 TypeError, 4 ValueError, 5 OverflowError, 6 ZeroDivisionError,
  7 ArithmeticError, 8 RuntimeError, 9 NotImplementedError, 10 KeyError, 11 IndexError, 12 LookupError, 13 AttributeError,
  14 NameError, 15 AssertionError, 16 BufferError, 17 EOFError, 18 ImportError, 19 MemoryError, 20 StopIteration, 21 OSError,
  22 FileNotFoundError, 23 FileExistsError, 24 PermissionError, 25 TimeoutError, 26 InterruptedError, 27 IsADirectoryError,
  28 NotADirectoryError, 29 BrokenPipeError, 30 ConnectionError, 31 SystemError. `UnicodeDecodeError` and `UnicodeEncodeError`
  have no kind in 0.1 (they need five arguments). Ids from 4096 up are given to a module's own exceptions at import: the runtime
  creates each class (`PyRuntime.classCreate`, base from `base`, `__module__` the extension's name), puts it in the module and
  writes its id through `id_slot`. An unknown kind in `err_set` raises `SystemError: extension raised unknown exception kind <n>`.
- **Handles.** Local handles live in a per-call frame: `(serial << 32) | (index + 1)`, `serial` from one process-wide counter, top
  bit clear. The frame is bound with a `ScopedValue` around the downcall and dropped in `finally`. Global handles have the top bit
  set and live in a concurrent map until `global_drop`. A handle of another or a finished frame, an unknown global, or any API call
  with no frame bound sets `SystemError: stale or foreign pyJVM handle` (or `... API called outside an extension call`) and returns
  the error value; it never touches another object.
- **Errors.** One pending exception per thread. After a call: status 0 and nothing pending is success; non-zero with a pending
  exception raises it; non-zero with none raises `SystemError: extension function <m>.<f> returned an error without setting an
  exception`; zero with one pending raises `SystemError: extension function <m>.<f> returned a result with an exception set`
  (chained). The pending slot is empty on entry and on exit of every extension call.
- **Every upcall body is wrapped in `try { } catch (Throwable t)`**: a `PyException` becomes the pending error, anything else a
  pending `SystemError` naming the Java class; `StackOverflowError` becomes `RecursionError`. An exception that escapes an FFM
  upcall stub ends the JVM, so this is a safety rule.
- **Panics.** ABI 0.1 does not catch them: a panic in an extension function aborts the process (Rust aborts when a panic reaches
  an `extern "C"` boundary). R2-07 (M2) adds `PanicException`. No test in this group triggers a panic.
- **Threads.** Extension functions may run on several threads at once. All per-call state (frame, arena, pending error) is
  per call or per thread. Module load runs under `PyRuntime.NATIVE_LOCK`, as for built-in modules.

**D6. C signatures.**
- Handle path: `extern "C" fn(args: *const PjHandle, nargs: usize, out: *mut PjHandle) -> i32`; `args` are the bound parameters in
  signature order (defaults already applied by the runtime); `*out` 0 with status 0 means `None`.
- Direct path: `extern "C" fn(<expanded parameters>, <out>) -> i32`. Expansion per parameter: integer and float types as the C
  scalar; `bool` as `u8`; `str` and `bytes` as `(*const u8, usize)`; `vec<T>` as `(*const T, usize)`; `opt<T>` as `u8 present`
  followed by `T`'s expansion (zeros when absent). A pointer is never null and is aligned for `T`, also for length 0 (the runtime
  allocates at least one element). `<out>`: none for `unit`; `*mut T` for a scalar; `*mut PjBuf` for `str`, `bytes`, `vec<T>`
  (allocated by the extension; the runtime copies it and then calls `free_buf(ptr, cap * size_of::<T>(), align_of::<T>())` unless
  `cap` is 0); `opt<T>` return: `*mut u8 present` followed by `T`'s out. Strings are UTF-8 both ways; a `str` result that is not
  valid UTF-8 raises `SystemError: extension function <m>.<f> returned invalid UTF-8`.
- Arguments are copied into a confined `Arena` that lives for the one call. `isize`/`usize` are 64-bit (all four targets are).

**D7. Conversions and their errors (runtime side, `ExtConvert`).** `<T>` is the Python type name of the argument, `<p>` the
parameter name, `<f>` the function name.

| Type | Accepts | Error |
| --- | --- | --- |
| `i8`..`i64`, `isize`, `u8`..`u64`, `usize` | `int` (and `bool`), or an object with `__index__` | `TypeError: '<T>' object cannot be interpreted as an integer`; out of range: `OverflowError: Python int too large to convert to <type>`; negative for an unsigned type: `OverflowError: can't convert negative int to unsigned` |
| `f64`, `f32` | `float`, `int`, `__float__`, then `__index__` | `TypeError: must be real number, not <T>`; an `int` beyond binary64: `OverflowError: int too large to convert to float`. `f32` narrows as Java `(float)` does (no error) |
| `bool` | `bool` only | `TypeError: <f>() argument '<p>' must be bool, not <T>` |
| `str` | `str` and subclasses | `TypeError: <f>() argument '<p>' must be str, not <T>`; a lone surrogate: the `UnicodeEncodeError` of `s.encode('utf-8')`, raised by the runtime's own encoder |
| `bytes` | any bytes-like object (`IoUtil.bytesLike`) | its `TypeError: a bytes-like object is required, not '<T>'` |
| `vec<T>` | any iterable except `str`, `bytes`, `bytearray` | not iterable: `TypeError: '<T>' object is not iterable`; one of the three: `TypeError: <f>() argument '<p>' must be a sequence of numbers, not <T>`; a bad item: the scalar's exception type with the text prefixed by `item <i>: ` |
| `opt<T>` | `None`, or what `T` accepts | as `T` |

Results: integers to `int` (`u64` above `Long.MAX_VALUE` as a big integer), floats to `float`, `bool`, `str`, `bytes` (always
`bytes`), `vec<T>` to a `list`, `unit` and an absent `opt` to `None`.
Binding errors (count, unknown keyword, duplicate, missing) use the wording CPython has for a **Python function** with the same
parameters (`gcd() missing 1 required positional argument: 'b'`, `gcd() takes 2 positional arguments but 3 were given`,
`gcd() got an unexpected keyword argument 'c'`, `gcd() got multiple values for argument 'a'`, and so on). This makes a plain
Python `def` with the same signature the exact oracle on every lane. Order: binding first, then conversion left to right.

**D8. The oracle: twin modules.** `tests/ext/twins/<module>.py` is a pure-Python module with the same functions; conversion errors
come from `tests/ext/twins/_twinconv.py`, which implements table D7 by hand and is the executable form of it. Cases live in
`tests/ext/cases/*.py` (outside `tests/conformance`, so the ordinary conformance run never sees them). The conformance runner gets
two options (E4): `--ext-path` (jars or layout directories: given to the compiler as extension modules and put on the JVM class
path) and `--twin-path` (put on CPython's `PYTHONPATH` only). A case prints the same text on both sides.

**D9. Rust crates and where they live.** `rust/pyjvm-sys` (no dependencies), `rust/pyjvm-macros` (proc-macro; `syn` 2 with
features `full`, `parsing`, `printing`, `proc-macro`; `quote` 1; `proc-macro2` 1), `rust/pyjvm` (depends on the other two), all
version `0.1.0`, members of the `rust/` workspace, `publish = false`. Test crates: `rust/pyjvm-abifix` (workspace member, built by
`tools/native_build.py` like `pyjvm-testlib`; Python module name `pyjvm_abifix`) and `tests/ext/fastmath/` (**not** a workspace
member: it is copied out of the tree and built the way a user's crate is). An extension crate writes `pyjvm = "0.1"`; the build
tool points cargo at this checkout with `--config` (`patch.crates-io.<crate>.path` for the three crates, and the vendored source
replacement) and `--offline`; `--online` drops the last two for crates with dependencies of their own. The context token is named
`Python<'ctx>` (PyO3's name; the plan's table calls it `Py<'ctx>`, which would collide with the global handle `Py<T>`).
M1 works from a repository checkout only; shipping the crates to an end user is R3-02 and R3-03.

**D10. What M1 leaves out, each with an honest error.** Handle-path macros, `#[pyclass]`, containers, `m.add` of values other
than exception types, `__doc__`/`__text_signature__` attributes (R1-04), `*args`/`**kwargs`, `Utf8Error` conversion, panic
catching, `#[pyjvm(critical)]`, cross targets, `.pyi` stubs: a macro use that needs one of them is a compile error that names
the missing piece; nothing is accepted and ignored.

## 5. Tickets

### T0. Environment, slots, baselines, spikes, vendoring
Tier: **sonnet** (facts and scripts with stop conditions; nothing is designed). Owns: `work/q2/env.md`, `work/q2/spike.md`,
`work/q2/builtin_names_windows.txt`, `work/q2/builtin_names_linux.txt`, `work/q2/wext.ps1`, `work/q2/kext.sh`; `.gitignore` (step 7);
`rust/vendor/`, `rust/Cargo.lock`, `THIRD_PARTY_LICENSES` (step 4, lead-run); scratch `E:\pyjvm-work\q2\t0\`.
1. Record, with commands and outputs: free memory on both sides; `cargo --version`, `rustc -vV`, `java -version`, `uv --version` on
   both OSes; the corpus commit of `E:\cpython` and `~/cpython`.
2. The WSL clones have changed files (A: 1, B: 7). For each clone, in this order: `git status --short` and
   `git diff --binary HEAD` saved as `E:\pyjvm-work\q2\t0\wsl-n5-A.status.txt` / `wsl-n5-A.diff` (and `-B`), plus a tar of any
   untracked file `git status` lists (`wsl-n5-A.untracked.tar`); check that the diff file is not empty when the status is not;
   only then discard the changes (the reset `refresh_one.sh` does). Then bring both Windows worktrees and both clones to `q2`'s
   tip. (Lead default, answer 8.)
3. Baselines on the base tree: W-min in slot A, K-min in clone A; summaries into `env.md`. Golden lists: on each OS and on the
   3.15 lane, a program that prints `sorted(sys.builtin_module_names)` one per line, saved as `builtin_names_<os>.txt` (E1's proof
   of "nothing changed"). Benchmark base: `benchmarks/run.py` three times in slot A under the exclusive lock; medians into
   `env.md` (E1 compares against them).
4. **[NETWORK, lead-run; approved by the owner, answer 2: the four crates are vendored and committed]** Add the macro
   dependencies (`syn`, `quote`, `proc-macro2`, `unicode-ident`, and nothing else: a fifth crate appearing is a stop) to the
   vendor directory: with `rust/.cargo/config.toml` moved aside, in a
   scratch copy of `rust/` add a member that depends on `syn` (features above), `quote`, `proc-macro2`; `cargo fetch`; then
   `cargo vendor --versioned-dirs vendor`. Copy back only the new crate directories and the new `Cargo.lock` entries; the four
   existing directories and their lock entries must be byte-identical (`git status` shows additions only; otherwise stop). Add
   each crate with its version and licence to `THIRD_PARTY_LICENSES`; `tests/test_licenses.py` must pass on both OSes.
5. Spikes, in scratch only, results in `spike.md` (one row per item per OS: command, output, "as planned" or the difference):
   - S1 (U5): a scratch crate depending on `pyjvm = "0.1"`, with a scratch stand-in crate of that name, built with
     `cargo build --offline --config patch.crates-io.pyjvm.path=... --config source.crates-io.replace-with="vendored-sources"
     --config source.vendored-sources.directory=...`. If it does not resolve: the decided fallback is that the build tool writes a
     temporary copy of the user's `Cargo.toml` whose `pyjvm` entry is a `path` dependency, builds with `--manifest-path` on a
     copied tree, and E5/E6 use that; record which one holds.
   - S2 (U6): a proc-macro crate using `syn` builds offline from the vendor directory on both OSes; seconds taken.
   - S3 (U6): the lane CPython loads a scratch `cdylib` with `ctypes.CDLL`, calls an exported function that returns a pointer to
     a static `#[repr(C)]` struct holding a C string and a function-pointer table, and reads both back; Windows and Linux.
   - S4 (U3): `tools/run_cpython_test.py --jvm-only test_bisect` with the guard runner on Windows and Linux (3.15); seconds, and
     whether the symlink step works on Windows. If it does not: A1 replaces the symlink with a directory junction made by
     `subprocess.run(["cmd", "/c", "mklink", "/J", ...], timeout=30)` on Windows only.
   - S5 (U4): the same for `test_json.test_decode` (a package submodule named with a dot).
   - S6: a Java main that binds a `ScopedValue`, makes a downcall into a scratch library that calls back through an upcall stub,
     and reads the `ScopedValue` inside the upcall (same thread): bound, on both OSes. And: an exception thrown inside an upcall
     stub that is not caught ends the JVM (record the exit code and stderr; this is why D5 wraps every upcall).
6. Write `work/q2/wext.ps1` and `work/q2/kext.sh` (W-ext, K-ext of 3.1): run lock, per-lane loop, `PYJVM_REQUIRE_RUST=1`,
   timeouts, a summary file; they report "no tests yet" until E2.
7. The repository has untracked build caches under `work/n0/` (`bc-wt-n5-*`, `c-wt-n5-*`; some script ran with `$work` set to
   the repository's `work`). Add `/work/n0/bc-*/` and `/work/n0/c-*/` to `.gitignore`; do not delete them (lead default, answer 8).
8. Write `E:\pyjvm-work\q2\brief_common.md`: section 3 of this plan, verbatim.

Stop conditions: S3 fails on either OS (E3's build-time table reading has no fallback); S6's first half fails; step 4 changes an
existing vendored crate.
Acceptance: `env.md` and `spike.md` hold every item above for both OSes; baseline W-min and K-min pass lists equal Q1b T11's;
`tests/test_licenses.py` passes on both OSes after step 4; both scratch builds of S1 and S2 ran with `--offline`.
Review checklist: no install or download was run by the agent itself; nothing written in the repository except the owned files;
the vendor directory only gained directories; every command had a timeout; the WSL diffs were saved before any reset.
Depends on: nothing. Step 4 blocks E5 only; everything else blocks all tickets.

### A1. Audit tool, module table, skip reasons
Tier: **sonnet** (a measuring tool on existing patterns; classification rules are given). Slot B.
Owns: new `tools/phase4_audit.py`, `tools/phase4_probe.py`, `tools/phase4_modules.json`, `tests/test_phase4_audit.py`;
`tools/pyjvm_regrtest.py` (one addition); `work/q2/audit/deselect.txt`.
Decisions:
- `tools/phase4_modules.json` is the roadmap's tier table as data: a list of
  `{"module", "tier": "A".."E", "os": "all"|"posix"|"windows"|"linux", "imports": [names], "tests": [test ids], "note"}`.
  Content, fixed here (test ids are names under `Lib/test`; a trailing `.*` means every `test_*.py` of that package, expanded by
  the tool from the corpus, each run as its own id; a package with no such file, like `test_warnings`, whose tests are in its
  `__init__.py`, is listed without `.*` and run as one id; about 200 ids in all):
  - A: `_pyio` (`io`, `_pyio`; `test_io.*`), `_pydatetime` (`datetime`, `_pydatetime`; `test_datetime`), `_pydecimal` (`decimal`,
    `_pydecimal`; `test_decimal`), `_py_abc` (`abc`, `_py_abc`; `test_abc`), `pickle` (`test_pickle`), `json` (`test_json.*`),
    `heapq` (`test_heapq`), `bisect` (`test_bisect`), `operator` (`test_operator`), `functools` (`test_functools`), `stat`
    (`test_stat`), `warnings` (`test_warnings`), `_strptime` (`test_strptime`), `xml.etree` (`xml.etree.ElementTree`;
    `test_xml_etree`).
  - B: `math` (`test_math`), `cmath` (`test_cmath`), `time` (`test_time`), `zlib` (`test_zlib`), `binascii` (`test_binascii`),
    `hashlib` (`_hashlib`, `_md5`, `_sha1`, `_sha2`, `_sha3`, `_blake2`, `hashlib`; `test_hashlib`, `test_hmac`), `_socket`
    (`_socket`, `socket`; `test_socket`), `select` (`test_select`, `test_selectors`; posix `test_poll`; linux `test_epoll`),
    `_ssl` (`_ssl`, `ssl`; `test_ssl`), `_bz2` (`_bz2`, `bz2`; `test_bz2`), `_lzma` (`_lzma`, `lzma`; `test_lzma`), `_csv`
    (`_csv`, `csv`; `test_csv`), `array` (`test_array`), `_struct` (`_struct`, `struct`; `test_struct`), `unicodedata`
    (`test_unicodedata`), `_locale` (`_locale`, `locale`; `test_locale`, `test__locale`).
  - C: `_sre` (`_sre`, `re`; `test_re`), `itertools` (`test_itertools`), `_collections` (`_collections`, `collections`;
    `test_deque`, `test_collections`, `test_defaultdict`, `test_ordered_dict`), `_random` (`_random`, `random`; `test_random`),
    `_codecs` (`_codecs`, `codecs`; `test_codecs`, `test_codeccallbacks`, `test_charmapcodec`, `test_multibytecodec`,
    `test_codecencodings_cn`, `_hk`, `_iso2022`, `_jp`, `_kr`, `_tw`), `_string` (`_string`, `string`; `test_string.*`),
    `_contextvars` (`_contextvars`, `contextvars`; `test_context`), `_tokenize` (`_tokenize`, `tokenize`; `test_tokenize`),
    `_opcode` (`_opcode`, `opcode`, `dis`; `test__opcode`, `test_dis`), `_json` (`_json`; no test of its own, note "speedups,
    later"), `_asyncio` (`_asyncio`, `asyncio`; `test_asyncio.*`).
  - D: posix `posix` (`posix`, `os`; `test_os.test_posix`, `test_os.test_os`), `fcntl` (`test_fcntl`, `test_ioctl`), `termios`
    (`test_termios`), `pwd` (`test_pwd`), `grp` (`test_grp`), `resource` (`test_resource`), `_posixsubprocess`
    (`_posixsubprocess`, `subprocess`; `test_subprocess`), linux `_curses` (`_curses`, `_curses_panel`, `curses`; `test_curses`,
    run with `--pty`); all: `mmap` (`test_mmap`), `signal` (`_signal`, `signal`; `test_signal`), `_sqlite3` (`_sqlite3`,
    `sqlite3`; `test_sqlite3.*`), `_ctypes` (`_ctypes`, `ctypes`; `test_ctypes.*`); windows: `nt` (`nt`, `os`;
    `test_os.test_os`, `test_os.test_windows`, `test_ntpath`), `winreg` (`test_winreg`), `_winapi` (`test_winapi`), `msvcrt`
    (`test_msvcrt`), `_overlapped` (`test_asyncio.test_windows_events`, `test_asyncio.test_proactor_events`).
  - E: `_testinternalcapi`, `tkinter` (`_tkinter`, `tkinter`), `readline`, `_testcapi` (note "track C of the native-extensions
    plan"), and the attributes `os.fork`, `os.forkpty`.
  - **Proposed tiers** (lead default, answer 3 of section 8): the C modules of section 0.1 that the roadmap puts in no tier.
    Each entry has `"proposed": true` and `"reason"`, sits in the tier below, and is measured like any other module of that
    tier until the owner confirms or changes it. The proposals, fixed here:
    - A (a Python fallback exists and is what pyJVM uses today): `_elementtree` (`xml.etree.ElementTree`), `_datetime`,
      `_decimal`, `_pickle`, `_bisect`, `_heapq`, `_functools`, `_abc`, `_stat`, `_statistics` (`statistics`), `_zoneinfo`
      (`zoneinfo`), `_uuid` (`uuid`), `_hmac` (`hmac`), `_types` (`types`), `_suggestions` (`traceback`), `_sysconfig`
      (`sysconfig`). Imports: the public module named in brackets (or the already listed tier A module); tests: none added.
    - B: `pyexpat` (reason: `xml.etree`'s parser, `plistlib`, `xmlrpc` and `xml.sax` need it; a parser over the JDK or a vendored
      one; tests `test_pyexpat`), `_zstd` (3.14 and later; a bundled pure-Java codec like `_bz2`/`_lzma`; tests `test_zstd`).
    - C: `_lsprof` (a profiler has to sit on pyJVM's own call events; tests `test_cprofile`), `_symtable` (comes from pyJVM's own
      compiler; tests `test_symtable`), `faulthandler` (JVM thread dumps and signal hooks, no C stack walking; tests
      `test_faulthandler`).
    - D: `_multiprocessing` (semaphores through FFM; no test id: `test_multiprocessing_*` are too heavy for this audit),
      posix `_posixshmem` (`shm_open` through FFM; no test id), posix `syslog` (libc `syslog`; tests `test_syslog`), windows
      `_wmi` (COM query through FFM; tests `test_wmi`).
    - E: `_tracemalloc` (reason: the JVM has no allocation hook), `_interpreters` (no sub-interpreters), `_remote_debugging`
      (reads CPython process memory), `_dbm` and `_gdbm` (need system libraries; `dbm.dumb` and `dbm.sqlite3` cover the use).
    The test ids of this list were not checked against the corpus (only `test_pyexpat` and `test_zstd` were): at load the tool
    drops a proposed entry's test id that the corpus lacks and prints it; for the roadmap's own modules a missing id is an error.
- `tools/phase4_probe.py`: `phase4_probe.py NAME...` imports each name with `importlib.import_module` and prints
  `IMPORT <name> OK` or `IMPORT <name> <ExcType> name=<repr of the exception's name attribute> <one-line text, 200 chars>`;
  for `os.fork`-style entries, `ATTR <name> <bool>`.
- Tier E status (answer 4 of section 8), per name and OS: `tier-e-ok` when the pyJVM import raises `ModuleNotFoundError`, its
  `name` attribute equals the module's name, and the text is `No module named '<m>' (not supported on pyJVM: <reason>)` with a
  non-empty reason; `tier-e-generic` when type and `name` are right but the text has no such reason (today's state: a gap of
  class `tier-e`); `tier-e-wrong` for any other outcome, an import that succeeds included. `os.fork` and `os.forkpty`:
  `tier-e-ok` when the attribute is absent. The audit only measures; the texts are changed by G2's `tier-e` ticket.
- `tools/phase4_audit.py`, subcommands (all take `--lane 313|314|315`, `--out DIR`, `--only m1,m2`, `--timeout`, and
  `--corpus DIR`, the `Lib` directory whose `test` package is run: default `PYJVM_CPYTHON_LIB`, else `E:/cpython/Lib` or
  `~/cpython/Lib`; `tests` refuses a corpus whose `Lib/test` is missing, and refuses a lane other than 315 with the default
  corpus, naming the directories of answer 6):
  - `imports`: for each import name, **one JVM per name** (an earlier import can hide a failure) and one CPython run, each with
    `timeout=120`; pyJVM is started as `tools/run_cpython_test.py: run_jvm` does (cached build, `compile_file` of the probe,
    `pyjvm315.runtime.Launcher`). Writes `<out>/imports-<os>-<lane>.tsv`: `module tier name cpython jvm`.
  - `tests`: for each test id, CPython then pyJVM through `tools/run_cpython_test.py`'s functions with `work/c1/regrtest_guard.py`
    as the runner, one process per test id, default `--timeout 1800`; resources: the intersection of
    `curses,decimal,subprocess,tzdata` with the corpus's resource names (so `network`, `urlfetch`, `cpu`, `largefile`, `gui`,
    `audio`, `walltime` are off on both sides); deselections from `work/q2/audit/deselect.txt` on both sides. Writes one JSON per
    test id under `<out>/tests-<os>-<lane>/` with every `RESULT` and `SKIPREASON` line of both sides, the wall time, and the
    outcome (`ran`, `timeout`, `crash` = no `SUMMARY` line, `test-import-error`). Resumable: an existing JSON is kept unless
    `--redo`. Takes a run-lock slot per test id (through the existing lock helpers), never for the whole run.
  - `report`: reads every result directory and writes `GAPS.md` and `gaps.json` (A4 defines them).
- Pass rate of a test id on one OS: `D` = tests whose CPython status is `ok`; `N` = those of `D` whose pyJVM status is `ok`;
  tests of `D` that pyJVM skips with a reason containing `cpython`, `CPython`, `implementation detail` or `refcount`
  (case-sensitive list, fixed) leave `D` and are counted as `impl-detail`. Rate `N/D`; **floor 0.95** (owner answer 1:
  95% of the tests CPython itself passes, CPython-only and implementation-detail skips left out).
  Module status, worst of its test ids: `import-fail`, `test-import-error`, `crash`, `timeout`, `below-floor`, `meets-floor`;
  `absent-ok` when CPython lacks the module on that OS too; `no-test` when the table lists none.
- `tools/pyjvm_regrtest.py`: after the `RESULT` lines of a module, print `SKIPREASON <id> <reason, one line, 200 chars>` for each
  skipped test. `tools/run_cpython_test.py: parse` ignores unknown line kinds, so nothing else changes; check that by running
  `tests/test_ctypes_cpython.py`.
- `work/q2/audit/deselect.txt` starts with: `test_subprocess:test_preexec_fork_failure` (standing rule),
  `test_os:Win32KillTests` (console control events must not reach other processes), and the guard's own defaults stay in force.
  Each line carries a `#` reason.
Reference behaviour: the status strings are those `pyjvm_regrtest.py` prints today; the import texts are CPython's.
Acceptance (Windows and WSL, 3.15 lane unless said): every proposed-tier entry of the data file has a non-empty `reason` and
the tier this ticket gives it; `phase4_audit.py imports --only tkinter,_tracemalloc` reports `tier-e-generic` today (canned
results in the pytest cover `tier-e-ok`, `tier-e-wrong`, a wrong `name` attribute and an empty reason); `tests --lane 313`
without `--corpus` is refused with the directories of answer 6 in the message; `tests/test_phase4_audit.py` passes (pure
functions: table loading and
`.*` expansion against a fake corpus, rate and status rules from canned results, including the `impl-detail` rule and `D == 0`,
which is `no-data`, never 100%); `phase4_audit.py imports --only bisect,cmath,fcntl` gives `OK/OK`, a `ModuleNotFoundError` on the
pyJVM side, and `absent-ok` on Windows for `fcntl`; `phase4_audit.py tests --only bisect` writes one JSON with equal statuses on
both sides and at least one `SKIPREASON` if any test was skipped; `tests/test_ctypes_cpython.py` still passes on both OSes.
Review checklist: a JVM that dies or times out is recorded as `crash`/`timeout`, never as an empty pass; `D == 0` is not a pass;
the lock is taken per run and released on every path (`finally`, handle passed); `network` cannot be enabled by any flag; the
tool never writes inside the slot except `--out`; the table matches this ticket name for name; every subprocess has a timeout
and kills its process tree on expiry (Windows: `taskkill /T /F`).
Depends on: T0 (S4, S5). Parallel: E1's edit time; not E1's gates.

### A2. Import measurements
Tier: **haiku** (runs fixed commands and files their output). Slot B.
Do: `phase4_audit.py imports` for lanes 315, 314, 313 on Windows and in WSL, `--out work/q2/audit`. Six files
`imports-<os>-<lane>.tsv`. Expected time: under 30 minutes per lane (about 150 JVM starts); overall limit 2 hours per lane.
Acceptance: six files, each with one row per import name of the table, the proposed-tier entries included, and a tier E
status per tier E name; the Windows 3.15 and 3.13 files agree
with section 0.1 (any difference is reported, not corrected); no `timeout` row without a second attempt recorded beside it.
Review checklist: rows were not edited by hand; both OSes and all three lanes are present; the report says "not run" for
anything not run.
Depends on: A1.

### A3. Test-file measurements
Tier: **sonnet** (long unattended runs; hangs and safety calls need judgement). Slot B.
Do: `phase4_audit.py tests --lane 315` on Windows (modules whose `os` is `all` or `windows`) and in WSL (`all`, `posix`,
`linux`), `--out work/q2/audit`, started in its own session with stdin from the null device, checked every 15 minutes.
- Order: tiers B, C, D, A; inside a tier the table's order, the proposed-tier entries (answer 3) after the roadmap's own; `test_asyncio.*`, `test_socket`, `test_subprocess`, `test_signal`,
  `test_os.*` last.
- A test id that times out is rerun **once** with `-v` and a 900 s limit to name the stuck test; that test goes into
  `deselect.txt` with the reason `hang on pyJVM, <date>`, and the id is rerun once more. A second timeout is final (`timeout`).
- A JVM crash (`hs_err*`) is a finding: keep the file under `work/q2/audit/crashes/`, record `crash`, do not retry.
- Budget: 16 hours of wall time per OS. What is not run by then is listed as `not-run` in the report, in order.
- `test_curses` only from a script under `setsid -w` with `--pty` (see `tools/run_cpython_test.py`'s header).
Acceptance: one JSON per test id per OS, or the id listed as `not-run`; `deselect.txt` has a reason on every line; the report
lists every timeout, crash and deselection; no stray `java` or `python` process afterwards; `git status` in the slot shows only
`work/q2/audit/`.
Review checklist: nothing was deselected to improve a rate (only hangs and the safety list); CPython and pyJVM used the same
deselections and resources; the 16-hour budget and the per-file limit were enforced by the script, not by hand; no test wrote
outside its temporary directory (check `git status` and the user's home for new files named by the run log).
Depends on: A2. Parallel: the E-track (one lock slot each).

### A4. Gap list and report
Tier: **sonnet** (turns measurements into a ranked list; the rule is section 6). Slot B.
Owns: `work/q2/audit/GAPS.md`, `work/q2/audit/gaps.json` (both written by `phase4_audit.py report`; fix the tool, not the files),
`work/q2/audit/README.md` (how to rerun one module).
- `gaps.json`: one object per (module, OS) whose status is not `meets-floor`, `absent-ok` or `no-test`:
  `{"id": "GAP-<tier>-<module>-<os>", "module", "tier", "os", "status", "lanes", "tests": [{"id", "cpython_ok", "jvm_ok",
  "impl_detail", "rate", "seconds"}], "clusters": [{"count", "exception", "text"}], "class"}`; `clusters` groups the failing tests
  by exception type and the first 60 characters of the message (taken from the saved stderr of the pyJVM run), largest first;
  `class` is the gap class of section 6.
- `GAPS.md`: per tier a table (module, OS, status, `N/D`, rate, top three clusters; a module with a proposed tier is marked
  `(proposed)`), then a section **"Proposed tiers"** for the owner to confirm (module, proposed tier, A1's one-line reason,
  import result per OS and lane, test result if any), then the tier E results (per name and OS: exception type, `name`
  attribute, text, and `tier-e-ok`, `tier-e-generic` or `tier-e-wrong`), then the proposed corrections to the roadmap's tier table (for example `pyexpat` in no tier; `_io` being a Java
  module although tier A names `_pyio`). The roadmap itself is not edited here.
Acceptance: `report` is deterministic (two runs give identical files); every module of the table appears in `GAPS.md` with a
status for each OS it exists on; the counts in `GAPS.md` equal those recomputed from the JSON files by `tests/test_phase4_audit.py`'s
helper; each gap has exactly one class.
Review checklist: no module is silently missing (a module with no result is `not-run`, not absent); rates are computed from the
files, not typed; the tier E section reports the exception type, `name` and text as measured, and a generic CPython text is
`tier-e-generic` (a gap), never a pass; every module of A1's proposed list is in "Proposed tiers" with its reason.
Depends on: A3.

### E1. R1-01: `ExtensionRegistry` and `--ext-path` (LEAD-RUN)
Tier: **opus** (cross-cutting: `PyRuntime`, `ImportSupport`, the compiler; class-loading order matters). Slot A, alone.
Files and symbols:
- New `runtime/pyjvm315/runtime/ExtensionRegistry.java` (`final`, package-private): `private static final boolean WINDOWS`
  (its own copy of the `os.name` test; it must not read `ImportSupport` statics, whose initialiser calls back into it);
  `private static final LinkedHashMap<String, Supplier<PyModule>> BUILTIN`; `private static void reg(String, Supplier<PyModule>)`;
  `static Set<String> builtinNames()`; `static boolean isBuiltin(String)`; `static boolean knows(String)` (built-in only, until
  E3); `static PyModule create(String)`. The static initialiser registers every name of today's two switches with a **lambda**
  (`reg("posix", () -> PosixModule.create())`), never a method reference; the POSIX-only names inside `if (!WINDOWS)`, the
  Windows-only names inside `if (WINDOWS)`; the multi-name groups (`_ctypes.*`, the `_codecs_*` family) in a loop with
  `() -> CtypesSource.module(name)`. A name that is not registered raises the same `ModuleNotFoundError` as today (`notFound`
  moves here).
- `ImportSupport.java`: delete `createNative`, `POSIX_ONLY`, `WINDOWS_ONLY`, `platformNames`; `NATIVE_NAMES` becomes
  `ExtensionRegistry.builtinNames()`; `notFound` callers use the registry's.
- `PyRuntime.java: importNative`: the inner `switch` becomes `ExtensionRegistry.create(name)`. The cache checks, the
  `CtypesSource`/`CjkSource` shortcuts before the lock, `NATIVE_LOCK` and the registration lines stay as they are.
- `ImpModule.java`: `is_builtin` and `create_builtin` ask `ExtensionRegistry.knows`.
- `pyjvm315/compiler.py`: `Compiler.__init__` gains keyword `ext_modules: frozenset[str] = frozenset()` stored as
  `self.ext_modules`; the three tests `in NATIVE_MODULES` at lines 3092, 3145, 3160 become
  `in NATIVE_MODULES or ... in self.ext_modules`. `compile_source` and `pyjvm315/driver.py: compile_file`, `plan_compile` pass it
  through (default empty). A name that is both a local source module (`plan.import_map`) and an extension module is a
  `CompileError`: `module '<m>' is both a source module (<path>) and an extension module (<archive>)`.
- New `pyjvm315/ext/__init__.py` (empty but for the SPDX line) and `pyjvm315/ext/paths.py`:
  `module_names(paths: list[str]) -> dict[str, str]` (module -> archive) listing `META-INF/pyjvm/extensions/*.json` in jars
  (`zipfile`) and directories; a missing path or a bad name is a `ValueError` naming it.
- `pyjvm315/cli.py: main`: `--ext-path` (`action="append"`, each value split on `os.pathsep`), passed to `compile_file`.
- New tests: `tests/test_extension_registry.py`, `tests/test_ext_path.py`.
Decisions: D1, D2. With an empty `ext_modules` the compiler's output is byte-identical to the base for every input (the
self-host byte-identity test and the probe baseline prove it). No descriptor is read at run time in this ticket: `knows` is
built-in only, so a program compiled with `--ext-path` raises `ModuleNotFoundError` when it runs, until E3.
Reference behaviour: the module set, the import errors and `sys.builtin_module_names` of the base, per OS.
Acceptance:
- `tests/test_extension_registry.py` (both OSes, 3.15): the sorted `sys.builtin_module_names` equals
  `work/q2/builtin_names_<os>.txt`; every name in it imports; `import fcntl` on Windows and `import winreg` on Linux raise
  `ModuleNotFoundError: No module named '...'` with `name` set; `_imp.is_builtin` is 1 for `math` and 0 for `fastmath`.
- `tests/test_ext_path.py` (both OSes): for `import fastmath` and `from fastmath import gcd`, compiled with
  `ext_modules={"fastmath"}`, the class file's constant pool has `importNative` and not `importName`; without `ext_modules` the
  bytes equal a second compile of the same source; `module_names` on a jar and on a directory; the "both" `CompileError`.
- **Full gates on both OSes**, exclusive lock, run by the lead: methodsize; pytest with `PYJVM_REQUIRE_CTYPES_TEST=1` and
  `PYJVM_REQUIRE_RUST=1` (Windows normal time 25 minutes, limit 75; Linux `--timeout 1200`); conformance on 315, 314, 313
  compared with `work/c1/baseline_cases.tsv` by `compare.py` (0 problems outside the Linux baseline); the 3,000-body probe with
  the committed baseline; strict lane on Linux (808 lines, 0 fail); `tests/test_selfhost.py` and `tests/test_exec_backend.py`.
- Benchmarks: `benchmarks/run.py` three times, ABBA against the base tree; every kernel's median ratio within 1.05 of T0's.
Review checklist (silent failures): a method reference or a non-lambda mention of a `Posix*`/`Windows*` class in the registry
(loads the class on the wrong OS; `test_windows_never_loads_posix_ffm` must pass, and on Linux the class-load log of
`test_extension_registry` must show no `Windows*` class); a name dropped or misspelt in the move (the golden list catches it only
if the test really imports every name); initialisation order (`ImportSupport` <-> `ExtensionRegistry`); `importNative` still
caches and registers under the lock; `<clinit>` of the registry under 8000 bytes; compiler output unchanged for an empty
`ext_modules` (compare class bytes, not behaviour); the self-hosted compiler still builds (`compiler.py` is in `selfhost.CORE`);
`driver.py` and `selfhost.py` callers pass the new argument by keyword.
Depends on: T0. Parallel: none during the gates.

### E2. R1-02: descriptor, signature strings, converter table, array calls
Tier: **sonnet** (table-driven code with every text given; no native code). Slot A.
Files and symbols:
- New `runtime/pyjvm315/runtime/ExtJson.java`: `static Object parse(String text)` for RFC 8259 JSON (objects as
  `LinkedHashMap<String,Object>`, arrays as `ArrayList<Object>`, strings, `Long`, `Double`, `Boolean`, `null`); duplicate keys,
  trailing text, depth over 64 and numbers outside `long`/`double` are errors; `static final class Bad extends RuntimeException`
  with the offset.
- New `ExtDescriptor.java`: records for D3; `static ExtDescriptor parse(String json, String origin)` validating every rule of D3
  and D4 (`ImportError: bad extension descriptor <origin>: <what>`); `static URL find(String module)` implementing D2's search
  order (class path, then `PYJVM_EXT_PATH`, read at call time).
- New `ExtSignature.java`: `static ExtSignature parse(String fname, String text)`; fields for names, kinds, types, defaults;
  `Object[] bind(List<Object> args, Map<Object,Object> kwargs)` with the Python-function wording of D7 (defaults filled in).
- New `ExtConvert.java`: one static method per row of D7 in each direction (`toI64(Object, ...)`, `toU64`, `toF64`, `toBool`,
  `toUtf8`, `toBytes`, `vecOf(...)`, and the result conversions).
- `NativeFunction.java`: `interface ArrayBody { Object call(Object[] slots); }` and
  `static NativeFunction ofArray(String name, ExtSignature sig, ArrayBody body, PyModule module)`.
- New `pyjvm315/ext/descriptor.py`: `parse_signature(text)`, `validate(obj) -> None` (raises `ValueError` with the JSON path),
  `dump(obj) -> str` (sorted keys, two-space indent, trailing newline); new `pyjvm315/ext/schema/descriptor-0.schema.json`
  (JSON Schema 2020-12 of D3, for readers and for the optional check below).
- Tests: new `tests/native/ExtConvertProbe.java` (package `pyjvm315.runtime`, compiled against the built runtime the way
  `tests/test_sqlite3_loader.py` compiles its helper), `tests/test_ext_descriptor.py`.
Decisions: D3, D4, D7. `ExtDescriptor.find` exists but nothing calls it from the import path yet (E3 does).
Reference behaviour: D7's table; binding texts measured from CPython 3.13, 3.14, 3.15 with plain Python functions of the same
shapes (the test generates them and runs the lane interpreter, so the expected texts are never typed).
Acceptance (both OSes, three lanes for the binding texts):
- Probe, conversions: for every row of D7, every accepted kind of value and every error, the printed result or
  `<ExcType>: <text>` equals the expected text listed in the test (boundaries: min, max, min-1, max+1 of each integer type, `-1`
  for each unsigned type, `True`, an `__index__` object, `2**70`, `1e400`-sized ints for `f64`, a lone surrogate, an empty
  sequence, a generator, a `str` given to `vec<i64>`, a bad item at index 3).
- Probe, binding: for the shapes `(a, b)`, `(a, b=2)`, `(a, /, b)`, `(xs, *, strict=False)`, `()`: too many, too few, unknown
  keyword, duplicate, positional-only by keyword, keyword-only by position; each text equals what the lane's CPython prints for
  the equivalent `def`.
- `tests/test_ext_descriptor.py`: 12 bad descriptors (each rule of D3 once) are refused by Java and by Python with the rule
  named; 3 good ones round-trip; 15 bad signature strings are refused by both with the same offset; when `jsonschema` is
  importable the schema file agrees with `validate` on all samples (the F1 gate runs this with
  `uv run --no-project --with jsonschema` and `PYJVM_REQUIRE_JSONSCHEMA=1`).
- W-min, K-min.
Review checklist: integer conversion goes through `__index__` and never through `__int__` or float truncation; `bool` is refused
for nothing it should be accepted for (an `int` parameter takes `True`) and accepted for nothing else (`bool` parameter refuses
`1`); `u64` above `Long.MAX_VALUE` round-trips; no conversion returns a default on error; `bind` evaluates nothing in the
defaults beyond the literals of D4; the JSON reader refuses duplicate keys and trailing garbage; Java and Python signature parsers
agree on every sample (a divergence means the build tool accepts what the runtime refuses).
Depends on: E1.

### E3. R2-02: ABI v0.1, handles, errors, module loading
Tier: **opus** (FFM upcalls, native memory, lifetime rules; an escaped exception or a stale pointer ends the JVM). Slot A.
Files and symbols:
- New `rust/pyjvm-sys/` (`Cargo.toml`, `src/lib.rs`): the types and constants of D5 and D6, nothing else; workspace member.
- New `rust/pyjvm-abifix/` (`cdylib`, lib name `pyjvm_abifix`, plain GPL id, `publish = false`): written against `pyjvm-sys`
  only. Handle-path functions, one per API entry or small group, each `(…:obj)->obj!`: `rt_none`, `rt_bool`, `rt_int_i64`,
  `rt_int_u64`, `rt_float`, `rt_str`, `rt_bytes` (convert the argument out and back in), `type_of`, `repr_str`, `attr_get`,
  `attr_set`, `call1`, `seq_len`, `seq_item`, `make_list`, `make_tuple`, `truth`, `dup_drop`, `global_roundtrip` (stores a global
  in one call, returns and drops it in the next), `stash` and `use_stashed` (keep a **local** handle past its call, then use
  it), `raise_kind` (kind and text from arguments), `raise_os`, `raise_object`, `fetch_and_reraise`, `fail_silently` (status -1,
  nothing set), `ok_with_error` (status 0 with an error set), and one module exception `AbiFixError` (base ValueError) with
  `raise_own`.
- New `runtime/pyjvm315/runtime/ExtAbi.java`: the `PjApi` struct and its upcall stubs, built once on first use in
  `Arena.global()`; `static final ScopedValue<Frame> FRAME`; `final class Frame` (locals, arena, serial); the global-handle map;
  the per-thread pending error; `static final AtomicLong UPCALLS` (incremented by every upcall);
  `static int liveGlobals()`, `static long framesOpen()` (for the probe).
- New `ExtModule.java`: `static PyModule load(String name, URL descriptor)`: parse the descriptor, pick the host library
  (`ImportError: extension module '<m>' has no library for <tag> (it has: ...)`), `NativeLoader.locateUrl`, `open`, find and call
  the init symbol with the API pointer, check ABI and compare the table with the descriptor (names, signature strings, paths,
  exceptions; `ImportError: extension module '<m>': the library <path> does not match its descriptor (<what>)`), create the
  exception classes, build one `NativeFunction.ofArray` per function. Handle-path invocation lives here. Direct-path functions
  raise `ImportError: ... uses the direct call path, which this build does not have` until E4 replaces that line.
- `NativeLoader.java`: new `static Path locateUrl(URL url, String fileName)` (a `file:` URL in place, anything else through
  `NativeLibCache.extract`; the code-page check and the per-URL memo as in `locate`).
- `ExtensionRegistry.java`: `knows` and `create` consult `ExtDescriptor.find` after the built-ins; a descriptor named like a
  built-in is the error of D2.
- New `pyjvm315/ext/abi.py` (`ctypes.Structure` mirrors of D5), `pyjvm315/ext/extract.py`
  (`extract(lib: Path, module: str) -> dict`: in a **child** interpreter with `timeout=60`, load the library, call init with a
  null API, read the table, return the descriptor's `functions`/`exceptions`/`doc`/`version`/`abi` part),
  `pyjvm315/ext/layout.py` (`write_layout(dest, descriptor, libs)`, `write_jar(path, descriptor, libs)`: sorted entries, fixed
  timestamps, a `MANIFEST.MF`).
- Tests: new `tests/native/ExtAbiProbe.java`, `tests/test_ext_abi.py`, `tests/ext/twins/pyjvm_abifix.py` (started here, grown in
  E4), `tests/ext/support.py` (builds `pyjvm-abifix` with `tools/native_build.py`, extracts, writes a layout directory under
  `tmp_path`).
Decisions: D2, D5, D6 (handle path). `tools/native_build.py` and `cli.build_runtime` are not edited: no extension library ships
in the runtime.
Reference behaviour: D5's texts; CPython's semantics for what the round trips print (`repr`, `type(x).__name__`, attribute and
call errors pass through unchanged as the pending exception).
Acceptance (both OSes; three lanes for the Python-level file):
- `tests/test_ext_abi.py`, Python level (programs compiled with `--ext-path` and run with `PYJVM_EXT_PATH` or the class path;
  both routes once): every `rt_*` round trip over a value list (0, -1, `2**63-1`, `-2**63`, `2**64-1` for the u64 pair, `1.5`,
  `nan`, `''`, a 4-byte UTF-8 string, `b''`, 1 MiB of bytes, `None`, `True`); `stash` then `use_stashed` raises the stale-handle
  `SystemError`; `fail_silently` and `ok_with_error` raise the two `SystemError`s of D5; `raise_kind` for all 31 kinds raises the
  right class with the text; `raise_own` raises `pyjvm_abifix.AbiFixError`, a subclass of `ValueError`; a Python exception raised
  inside `call1` comes out unchanged; a dynamic `importlib.import_module("pyjvm_abifix")` works without `--ext-path` at compile
  time; a descriptor edited to disagree with the library, a wrong ABI number, a missing host tag and a truncated JSON each give
  their `ImportError`, and a later import of a good copy succeeds.
- Probe: after 10,000 calls of each function on one thread and 8 threads x 5,000 calls, `framesOpen() == 0` and
  `liveGlobals() == 0`; no `hs_err*` file; with `PYJVM_NATIVE_TRACE=1` the library is opened once.
- `extract` on the built library returns the table the test expects, on both OSes; `write_jar` twice gives identical bytes.
- W-min, K-min, W-ext, K-ext; `tests/test_native_loader.py` and `tests/test_sqlite3_loader.py` unchanged and passing.
Review checklist (silent failures): any upcall path without the `catch (Throwable)` of D5 (grep every stub target); a frame not
closed on an exception path; a local handle accepted after its frame ended, or from another frame (serial check on **every**
entry point, including `handle_drop`); global handles leaked by an error path; the pending error left set after a call returns
or cleared before it is raised; `Arena.ofAuto`/`ofShared` holding an upcall stub or the API struct (must be `Arena.global()`);
struct layout computed by hand instead of from one `MemoryLayout` (a mismatch with `pyjvm-sys` reads garbage: the fixture's init
also returns `size_of::<PjApi>()` and `size_of::<PjModuleDef>()` and the loader checks them); C strings read without a length
bound; `str_new` with invalid UTF-8; the init symbol called more than once per process; `extract` running the library inside
the build tool's own process; no `Posix*`/`Windows*` reference.
Depends on: E2.

### E4. R2-03: direct call path, and the conversion cases
Tier: **opus** (builds downcall descriptors from strings and passes raw pointers; an off-by-one is memory corruption). Slot A.
Files and symbols:
- New `runtime/pyjvm315/runtime/ExtDirect.java`: `static NativeFunction.ArrayBody bind(String module, String fname,
  ExtSignature sig, MemorySegment fn, MethodHandle freeBuf)`: builds the `FunctionDescriptor` of D6 and one `MethodHandle` of
  type `(Object[])Object` (`asSpreader`), converts with `ExtConvert` into a per-call confined arena, calls, reads the out
  cell, frees a returned `PjBuf` in `finally`.
- `ExtModule.java`: direct-path functions use it (the E3 error line goes away).
- `rust/pyjvm-abifix/src/lib.rs`: hand-written direct functions: `echo_<t>` for each of the 12 integer and float types,
  `echo_bool`, `echo_str`, `echo_bytes`, `echo_vec_i64`, `echo_vec_f64`, `echo_opt_i64`, `echo_opt_str`, `sum_bytes(data:bytes)->u64`,
  `scale(xs:vec<f64>,k:f64)->vec<f64>`, `greet(name:str,*,loud:bool=False)->str`, `nothing()->unit`, `fail(msg:str)->unit!`,
  `mixed(a:i8,b:u64,c:f32,d:str,e:opt<bytes>,f:vec<u16>)->str` (every expansion kind in one call).
- `pyjvm315/conformance.py`: `main` gains `--ext-path` and `--twin-path`; `run_suite` and `compare_file` pass them on (D8).
- New `tests/ext/twins/_twinconv.py`; `tests/ext/twins/pyjvm_abifix.py` extended; new cases
  `tests/ext/cases/ext_convert_ints.py`, `ext_convert_floats.py`, `ext_convert_text.py`, `ext_convert_vec_opt.py`,
  `ext_binding.py`; new `tests/test_ext_direct.py` (runs the five cases through the conformance runner, and the probe).
- `tests/native/ExtAbiProbe.java`: a mode that calls every direct function 1,000 times and prints `ExtAbi.UPCALLS` before and
  after.
Decisions: D6, D7, D8. No conversion code is added outside `ExtConvert`.
Reference behaviour: the twin on the lane's CPython (D7 and D8).
Acceptance (both OSes, three lanes): the five cases pass (one printed row per D7 row, per accepted kind and per error; the R1-02
acceptance "one differential case per conversion-table row, including each failure mode" is met here); the probe shows
`UPCALLS` unchanged across 1,000 successful calls of each direct function and raised by exactly 1 by one `fail` call; 8 threads
x 20,000 mixed calls finish with no `hs_err*`, `framesOpen() == 0`; a 64 MiB `bytes` argument and a 1,000,000-item `vec<f64>`
round-trip; the full `tests/conformance` run does not pick up `tests/ext/cases` (run `tests/conformance` listing and check);
W-min, K-min, W-ext, K-ext.
Review checklist (silent failures): the expansion order of D6 followed exactly for `opt` and out parameters (compare the
`FunctionDescriptor` with the Rust signature of `mixed` argument by argument); zero-length slices passed with a null or
unaligned pointer; `free_buf` called with elements instead of bytes, called twice, or skipped on the exception path; the out
cell read on a non-zero status; a returned `PjBuf` trusted beyond `len`; `u64` and `usize` results above `Long.MAX_VALUE` turned
negative; `f32` passed as `double`; arena closed before the result is copied; `invokeWithArguments` on the hot path instead of
the spread handle; the twin and the runtime sharing a wrong text (the reviewer checks five texts against D7 by reading, not by
running); `--twin-path` leaking onto the JVM side or `--ext-path` onto CPython's.
Depends on: E3. After it, every build cache rebuilds once (`conformance.py` is in the build key).

### E5. R2-04: `pyjvm`, `pyjvm-macros`, `fastmath`
Tier: **opus** (proc macros that generate `unsafe extern "C"` glue; mistakes are memory-unsafe and invisible in tests that
happen to pass). Slot A.
Files and symbols:
- New `rust/pyjvm-macros/` (proc-macro crate): `#[pyfunction]`, `#[pymodule]`, `wrap_pyfunction!`, `create_exception!`, the
  helper attribute `#[pyjvm(signature = (...))]` / `#[pyjvm(name = "...")]`.
- New `rust/pyjvm/`: `prelude` (the macros, `PyResult`, `PyErr`, `Bound`, `PyModule`, `Python`, every `Py*Error` type of D5's
  kind list); `exceptions`; `PyErr::new::<E>(msg)`, `E::new_err(msg)`; `From<std::io::Error>` (kinds 22-30 by `ErrorKind`, else
  21, through `err_set_os`), `From<ParseIntError>` and `From<ParseFloatError>` (ValueError); `Bound<'_, PyModule>` with
  `add_function`, `add(name, exception type)`, `py()`; `Python::get_type::<E>()` for exception types; `#[doc(hidden)]
  __private` (the stored API pointer, the table builder, the direct-path glue traits).
- New `pyjvm315/ext/build.py`: `cargo_build(project: Path, *, release: bool, online: bool = False, timeout: int = 900) -> Path`
  (the `--config` patches and source replacement of D9, or T0's S1 fallback), returning the built library.
- New fixture `tests/ext/fastmath/` (`Cargo.toml` with `pyjvm = "0.1"`, `src/lib.rs`): the three functions of
  `NATIVE_EXTENSIONS_PLAN.md` ("Functions and a module") **character for character**, a private `mod crc32fast { pub fn
  hash(data: &[u8]) -> u32 }` (table-driven CRC-32, so the sample's `crc32fast::hash` call needs no download), the `#[pymodule]`
  without the `add_class` line, plus `create_exception!(fastmath, FastMathError, PyValueError)`, `checked_div(a: i64, b: i64)
  -> PyResult<i64>` raising it, and `read_len(path: &str) -> PyResult<u64>` (an `io::Error` through `?`).
- New `tests/ext/twins/fastmath.py`; cases `tests/ext/cases/fastmath_basic.py`, `fastmath_errors.py`; compile-fail crates
  `tests/ext/compile_fail/<name>/` for: an unsupported parameter type (`HashMap`), `*args` in a signature, a default that is not
  a literal, `#[pyo3(signature = ...)]`, `#[pyclass]`; new `tests/test_ext_macros.py`.
Decisions: D4, D6, D9, D10. Type mapping is by the written type: `i8`..`u64`, `isize`, `usize`, `f32`, `f64`, `bool`, `&str`,
`String`, `&[u8]`, `Vec<u8>` (bytes), `Vec<scalar>`, `Option<T>`; results the owned forms, `()`, and `PyResult<T>`. `///`
comments become the doc string. `#[pymodule]` generates the init symbol, runs the user function once (`OnceLock`), leaks the
tables and returns them; a user error at init returns null (with the error set when the API pointer is not null). Each rejected
use is a `compile_error!` at the offending span whose text names the feature and "pyjvm 0.1".
Reference behaviour: the twin (`fastmath.py`, a plain `def` per function with `_twinconv` calls) on each lane's CPython; the
plan's "From Python" block: `gcd(12, 18) == 6`, `mean([], strict=True)` raises `ValueError: mean of empty sequence`,
`gcd("a", 1)` raises `TypeError: 'str' object cannot be interpreted as an integer`, `gcd(2**70, 1)` raises `OverflowError: Python
int too large to convert to i64`, `crc32(b"hello") == 907060870`.
Acceptance (both OSes, three lanes): `tests/test_ext_macros.py` copies `tests/ext/fastmath` to a temporary directory outside
the tree, builds it with `cargo_build`, extracts, lays it out, and the two cases pass through the conformance runner; the
generated signature strings equal D4's three examples; `help`-style attributes are **not** asserted (R1-04); each compile-fail
crate fails to build and stderr holds its expected message; the build ran with `--offline` and no `target` directory appears in
the repository; `cargo test --offline --locked -p pyjvm -p pyjvm-macros -p pyjvm-sys` passes through
`tools/native_build.py test`; `tests/test_licenses.py` passes; W-min, K-min, W-ext, K-ext.
Review checklist (silent failures): generated glue reading a slice with a null pointer or a wrong element type; a `String`
or `Vec` result whose `PjBuf` capacity is wrong (use `Vec::into_raw_parts`-style code on a `Vec` made with exact capacity, and
free with the same layout); `&str` built from the runtime's bytes without the validity the runtime guarantees being documented
at the `unsafe` block; the API pointer read before init stored it; a user function's `Err` dropped (status 0 returned); the
exception id read before the runtime wrote it; two extensions in one process sharing statics (each `cdylib` has its own copy:
check by loading `fastmath` and `pyjvm_abifix` together in one case); the sample's text changed to make it compile; a macro
silently ignoring an attribute it does not know; the twin written to match the implementation instead of D7.
Depends on: E4, T0 step 4.

### E6. R3-01: `pyjvm-ext`, and M1 end to end
Tier: **sonnet** (a command-line wrapper over functions E3 and E5 already tested). Slot A.
Files and symbols: new `pyjvm315/ext/cli.py` (`main(argv)`), `pyjvm315/ext/__main__.py`, `pyjvm315/ext/scaffold.py`;
`pyproject.toml` (`pyjvm-ext = "pyjvm315.ext.cli:main"` under `[project.scripts]`); new `tests/test_ext_cli.py`; `README.md`
(a short "Native extensions (preview)" section with the four commands).
Decisions:
- `pyjvm-ext new <name>`: refuses an existing directory and a name that is not a module name of D2; writes `Cargo.toml`
  (`cdylib`, lib name `<name>`, `pyjvm = "0.1"`), `src/lib.rs` (the `gcd` function and a `#[pymodule]`), `tests/test_<name>.py`
  (prints `gcd(12, 18)` and asserts 6), `pyjvm-ext.toml` (`[extension] module = "<name>"`), `.gitignore` (`target/`,
  `.pyjvm-ext/`, `dist/`). No CI file (R3-02).
- `pyjvm-ext develop`: debug build, then a layout directory `<project>/.pyjvm-ext/dev/`; prints that path.
- `pyjvm-ext build [--release] [--online]`: build, extract, `dist/<name>-<version>.jar` for the host platform (version from
  `Cargo.toml`, read with `tomllib`); prints the jar path. `--target` is refused: "cross targets arrive with R3-02".
- `pyjvm-ext test [--timeout 300]`: `develop`, then each `tests/*.py` is compiled with the extension names and run on the JVM
  with `PYJVM_EXT_PATH` set to the dev layout (cached runtime build, `--enable-native-access=ALL-UNNAMED`); the exit status is
  non-zero if any file fails or times out; one line per file.
- Every cargo and JVM child has a timeout and is killed with its tree on expiry; errors are one line on stderr and exit 2.
- Run as `uv run --no-project --python <lane> -m pyjvm315.ext ...` from the repository (the project is not installable today).
Reference behaviour: `NATIVE_EXTENSIONS_PLAN.md`, "Build tooling and packaging", for the four commands, less what D10 defers.
Acceptance (both OSes, 3.15; the end-to-end test on three lanes): `tests/test_ext_cli.py`: `new demo` in a temporary directory
outside the tree, then `test` passes and `build --release` writes a jar whose descriptor validates and whose only native entry
is the host's; **M1 end to end**: `tests/ext/fastmath` copied out of the tree, `pyjvm-ext build --release`, then
`pyjvm315 app.py -o <out> -c App --ext-path <jar>` and `java --enable-native-access=ALL-UNNAMED -cp <out><sep><jar> App` print
what the twin prints on CPython, with the library loaded from inside the jar (`PYJVM_NATIVE_TRACE=1` shows `extracted` or
`cached`, and `PYJVM_NATIVE_CACHE` points into the test's directory); `new` on an existing directory, `build --target x`, and
`test` with a failing test file each exit non-zero with their message; W-min, K-min, W-ext, K-ext.
Review checklist: the jar is built from the release library, not a stale debug one; a failed cargo build cannot leave an older
jar that the next step then tests; the user's real `~/.cache/pyjvm-native` is untouched by the tests; nothing is written into the
repository; `pyjvm-ext test` reports a timeout as a failure; the end-to-end test really runs outside the tree (the crate's path
has no `rust/` ancestor) and offline.
Depends on: E5.

### F1. Docs, status, full gates, pull request
Tier: **sonnet** for the documents; Haiku runs the gate scripts; the lead opens the pull request.
Owns: `JVM_BACKEND.md` (new section "Extension modules (M1)": D2-D7 in user terms, the environment variables, the limits of D10,
the abort-on-panic rule), `NATIVE_EXTENSIONS_PLAN.md` (status lines for R1-01, R1-02, R2-02, R2-03, R2-04, R3-01 and M1, each
saying what deviates: R1-01's cut, R1-02's cases in E4, `Python<'ctx>`, no CI), `ROADMAP.md` (the M1 row of the milestone table),
`work/queue.md` (Q2 items 1 and 2 marked with the date; a new line pointing to `work/q2/audit/GAPS.md`), `work/q2_plan.md`
(a status table), `STDLIB_STATUS.md` is **not** regenerated (no module changed status).
Acceptance: full gates on both OSes under the exclusive lock, as E1's list, plus W-ext and K-ext on three lanes and
`tests/test_ext_descriptor.py` once with `jsonschema`; totals and every failure named in the HANDOFF entry, each failure either in
the Linux baseline or explained; M1's exit criterion quoted with the test that proves it (`tests/test_ext_cli.py`, Linux and
Windows); what was not run is listed (`linux-aarch64`, `macos-aarch64`, CI).
Review checklist: the documents claim nothing the tests do not show; no status line says "done" for a deferred piece; the queue
marks carry the pull request number.
Depends on: all.

## 6. How audit gaps become tickets (for the planner of each gap group)

1. **One gap** is one row of `gaps.json`: a module on an OS whose status is not `meets-floor`, `absent-ok` or `no-test`. The same
   module on both OSes is one ticket unless the causes differ.
2. **Classes and ticket shapes.**
   - `import`: the module does not import. One ticket per module, "implement `<module>`", acceptance = its test ids reach the
     floor. Tier B: sonnet, pure Java over the JDK, or a vendored pure-Java codec when the roadmap's build-versus-vendor rule
     says so (owner approval per vendored library). Tier C: opus when an engine is ported. Tier D: opus (FFM).
   - `test-import` and `crash`: the test file cannot be loaded or the JVM dies. One ticket per distinct cause (the top cluster),
     which may cover several modules; these are planned first because they hide the real rate.
   - `timeout`: one ticket per stuck test, "diagnose", opus when threads or signals are involved.
   - `below-floor`: one ticket per module. Each cluster with three or more tests is a bullet with its tests; a module with more
     than 60 failing tests is split by test class into tickets of at most about 40 tests.
   - `tier-e`: one ticket for all tier E messages together (rule 8).
3. **Order of batches:** `import` and `test-import`/`crash` gaps first; then `below-floor` by tier B, C, D, A and inside a tier by
   the number of failing tests, largest first. At most 12 tickets per group.
4. **Each gap group gets its own planner run**, which measures the reference behaviour for each cluster and writes
   implementation-ready tickets in this plan's format. `gaps.json` gives it the lists; it does not replace that plan.
5. **A gap closes** when `phase4_audit.py tests --only <module>` on the 3.15 lane shows `meets-floor` on every OS the module
   exists on. The group's last ticket reruns `report` and commits the new `GAPS.md`/`gaps.json`.
6. **Modules with a proposed tier** (A1's list; lead default, answer 3) are treated like any other module of that tier, and their
   gap rows carry `"proposed": true`. A ticket for one is written only after the owner has confirmed its tier; until then the
   row stays in `gaps.json` and is skipped when a batch is filled. A module proposed for tier E belongs to the `tier-e` ticket.
7. **Other lanes.** Rules 1-5 use the 3.15 lane. A later run on 3.13 or 3.14 uses the corpora of answer 6
   (`phase4_audit.py tests --lane 313 --corpus E:\pyjvm-work\corpus\v3.13.18\Lib`); its results add rows, they do not reopen a
   closed 3.15 gap.
8. **The `tier-e` ticket** (G2) makes each tier E import raise `ModuleNotFoundError` with `name` set and the text
   `No module named '<m>' (not supported on pyJVM: <reason>)` (answer 4), the reason being the roadmap's for that module; it
   closes when the audit's tier E status is `tier-e-ok` for every tier E name on both OSes.
9. **C-accelerator tests** (owner decision, 2026-12-12; G2 plan decision D1, applied by ticket G2-0). A pure-Python module's
   floor is judged without the tests of its C accelerator; those tests count for the C module's own row. A test id of module
   `M` is charged to the C module `T` exactly when the audit tool's `C_ACCEL_MODULES` maps its test file to `T`, `T` is not
   `M`, and `T` is a row of the table on that OS with no test id of its own. Where the C module has no row (`_operator`,
   `_warnings`: pyJVM implements both in Java) or the row tests itself (`_asyncio`), the C classes stay counted. `GAPS.md` and
   `gaps.json` keep the measured numbers with those tests counted (`status_all`, `rate_all`) beside the decided ones.

## 7. Risks

- **The audit's run time and safety.** About 200 test ids (fewer per OS) on a JVM that compiles each test module on first use; hangs are
  likely in `test_asyncio`, `test_socket`, `test_subprocess`, `test_signal`. Bounded by the per-file limit, the one-rerun rule
  and the 16-hour budget; the price is a list of `not-run` ids. CPython's own tests kill processes and bind sockets: the guard,
  the fixed resource list and the deselect file are the protection, and A3's reviewer checks them first.
- **An exception escaping an upcall, or a wrong struct offset, ends the JVM** with an `hs_err` file instead of a test failure.
  D5's catch-all rule, the size check at load and the Opus tier on E3-E5 are the defence; a crash is a finding, never retried away.
- **The ABI is written down before its second client exists.** It stays 0.x, append-only inside this group; G3 (handle-path
  macros, classes) and G4 (the C shim) will press on it.
- **Cache rebuilds.** E1 and E4 each invalidate every build cache (about one full build per lane and OS); each new `Ext*.java`
  does the same for the runtime part.
- **Cargo offline resolution through a patch (U5)** decides whether `pyjvm = "0.1"` can stay in a user's `Cargo.toml`; the
  fallback is fixed in T0.
- **Vendoring `syn`** adds about 2.5 MB of third-party source to the repository (approved, answer 2). The step can still fail
  T0's stop condition if `cargo vendor` changes an existing vendored crate.
- **Scope.** M1 here is functions only, two platforms, repository checkout only. The plan's "under 10 lines and one build
  command" holds for the sample; `help()`, classes and containers are G3.

## 8. Owner answers (2026-12-12)

The eight questions this plan ended with, and how each was settled. Four are the owner's answers; four are **lead defaults**,
which the owner has not confirmed and may still change. The tickets above already carry all eight.

| # | Question | Answer | From | Where it is applied |
| --- | --- | --- | --- | --- |
| 1 | The pass-rate floor | 95% of the tests CPython itself passes in the same run; tests pyJVM skips as CPython-only or implementation details are left out of the count | owner | A1 (rate rule), A4, section 6 |
| 2 | Vendoring the macro crates | Yes: `syn`, `quote`, `proc-macro2`, `unicode-ident` go into `rust/vendor/` and are committed | owner | T0 step 4, E5 |
| 3 | Modules in no tier | A1 gives every untiered C module a proposed tier with a one-line reason (the list is in A1); A4 lists them as "proposed tiers" for the owner to confirm; the audit uses the proposals until then | **lead default** | A1, A2, A3, A4, section 6 rule 6 |
| 4 | Tier E messages | The error keeps CPython's type (`ModuleNotFoundError`) and its `name` attribute; the message carries a pyJVM reason: `No module named '_tkinter' (not supported on pyJVM: <reason>)` | owner | A1 (tier E status rule), A4, section 6 (`tier-e` ticket, in G2) |
| 5 | Order after G1 | The gap batch (G2) comes before M2 (G3), as in section 1's table | owner | section 1 |
| 6 | 3.13 and 3.14 test corpora | A dev-time download of the `v3.13.18` and `v3.14.10` `Lib/test` trees is allowed for later audit runs, kept outside the repository: `E:\pyjvm-work\corpus\<tag>\Lib` and `~/pyjvm-work/corpus/<tag>/Lib`. Not part of G1's measurements | **lead default** | A1 (`--corpus`), section 6 rule 7 |
| 7 | R1-01's cut; extensions served by the built-in importer until R1-05 | Accepted as planned (D1, D2). Amended in E3, 2026-12-12: `BuiltinImporter.create_module` refuses names outside `sys.builtin_module_names`, so the dynamic route is a meta-path finder (`ExtFinder.java`, after BuiltinImporter and FrozenImporter, before PathFinder; misses memoised per name and `PYJVM_EXT_PATH`). `_imp` answers for built-in modules only. `__spec__.origin` is the descriptor URL on the dynamic route | **lead default** | E1, E2, E3 |
| 8 | Housekeeping | The untracked cache directories in `E:\pyjvm\work\n0\` are ignored, not deleted. Each WSL clone's diff is saved to `E:\pyjvm-work\q2\t0\`, then discarded | **lead default** | T0 steps 2 and 7 |
| 9 | Do the C-accelerator test classes count against the pure-Python module's floor (`heapq`) or only against the C module's own row (`_heapq`)? | Only against the C module's own row, where that module has a row with no test id of its own (so `operator`, `warnings` and `_asyncio` keep their C classes). The audit tool's table gained `test_hmac -> _hmac` and `test_json -> _json` (G2 plan answer 6 confirms this reach) | owner, 2026-12-12 | G2-0, section 6 rule 9, `work/q2/audit/GAPS.md` |
| 10 | Vendored codecs for `_bz2` and `_lzma` (G2 plan answer 1) | Vendor both as shaded source: Apache Commons Compress, bzip2 package only, for `_bz2`; XZ for Java for `_lzma`; each ticket first verifies the latest release, its license and its source size, and records them in `THIRD_PARTY_LICENSES` with a fixed hash | owner, 2026-12-12 | G2 plan D5, G2-10, G2-11 |
| 11 | `_hashlib` PBKDF2 and scrypt (G2 plan answer 7) | Written in-house over the JDK's primitives | owner, 2026-12-12 | G2 plan G2-9 |
| 12 | `unicodedata` tables (G2 plan answer 9) | Commit the generated tables | owner, 2026-12-12 | G2 plan G2-7 |

Rows 9 to 12 are the owner's answers of the G2 plan (`work/q2g2_plan.md` section 8, its answers 6, 1, 7 and 9), copied here by G2-0 so
that this table of owner answers stays complete.

Still open for the owner, none of them blocking G1: confirmation of the proposed tiers (answer 3), and, per library, approval of
any vendored pure-Java codec or parser that a G2 ticket proposes (`_bz2`, `_lzma`, `_zstd`, `pyexpat`, `_ssl`).


## 9. Status (F1, 2026-12-12)

One row per ticket, in commit order. Everything is on branch `q2`; the pull request is PR #51. Results are from the HANDOFF notes; the full gates will be in the "Q2 F1 gates" note of `HANDOFF.md`.

| Ticket | Date | Commit | Result or divergence |
| --- | --- | --- | --- |
| plan | 2026-12-12 | 212cdb4 | Group split, G1 tickets, owner answers |
| T0 | 2026-12-12 | 05c396e | Slots and baselines (W-min, K-min), spikes S1-S6, `proc-macro2`, `quote`, `syn`, `unicode-ident` vendored. Found: `_imp._override_frozen_modules_for_tests` missing; no lane venv has `pytest-timeout` |
| A1 | 2026-12-12 | 26afecd | `tools/phase4_audit.py` (`imports`, `tests`), module table (94 entries, 30 with a proposed tier), `tests/test_phase4_audit.py`; one addition to `tools/pyjvm_regrtest.py` |
| E1 | 2026-12-12 | bed3ef3 | R1-01 in D1's cut: `ExtensionRegistry`, `--ext-path`. Benchmarks within 1.015; startup +7 ms (queue item 20). Windows pytest 391 passed, 1 failed (`test_ctypes_pyjvm.py::test_package_files_and_native_names_agree`); fixed, the post-fix total is not recorded |
| G1-X1 | 2026-12-12 | 171c950 | Not in the plan: `_imp` test-support functions (`_override_frozen_modules_for_tests`, `_frozen_module_names`, `_override_multi_interp_extensions_check`). `bisect` moved from `test-import-error` to `below-floor` |
| A2 | 2026-12-12 | 54849c6 | Import measurements, 3 lanes x 2 OSes (`work/q2/audit/imports-<os>-<lane>.tsv`) |
| E2 | 2026-12-12 | 5404dbb | R1-02: descriptor, schema, signature strings, converters, array calls. Conversion cases land in E4; the jsonschema test skips without `jsonschema` |
| A1b | 2026-12-12 | 4090249 | Run controls for the whole-file audit (`--budget-hours`, `--order`, hang rule, crash logs); `tools/pyjvm_regrtest.py -v` now streams. 50 tests |
| E3 | 2026-12-12 | 7cc602e | R2-02: ABI v0.1, handles, errors, module loading. Divergence: D2's dynamic route is a meta-path finder (`ExtFinder`), owner answer 7 amended; queue items 24-28 found |
| E4 | 2026-12-12 | 8d64496 | R2-03: direct call path (`ExtDirect`), conversion cases through the twin oracle, `--ext-path` and `--twin-path` in the conformance runner. Extra fixture `widen_unsigned` |
| E5 | 2026-12-12 | 8f78361 | R2-04: `pyjvm` and `pyjvm-macros`, `fastmath`. Divergences: `Python<'ctx>`; panics caught as `SystemError` in the glue (aborts under `panic = "abort"`); no named lifetimes on reference parameters; an `io::Error` without an OS code uses `err_set` |
| E6 | 2026-12-12 | b4f539f | R3-01: `pyjvm-ext new`, `develop`, `build`, `test`; M1 end to end (`tests/test_ext_cli.py::test_m1_end_to_end_fastmath`, Windows and Linux, 3.13-3.15). Not in CI. Queue item 29 found |
| A3 | 2026-12-12 | 5b1177b | Test-file measurements, 3.15 lane: Windows 197 of 197 ids (6 h 10 min), Linux 203 of 203 (3 h 15 min); five hang deselects; nothing not run |
| A4 | 2026-12-12 | 425e9de | `phase4_audit.py report`: `GAPS.md` and `gaps.json`, 141 gaps (Windows 71, Linux 70). Open owner decision below |
| F1 | 2026-12-12 | this commit | Documents (this table, `JVM_BACKEND.md`, `NATIVE_EXTENSIONS_PLAN.md`, `ROADMAP.md`, `work/queue.md`) written; full gates passed on both OSes (HANDOFF "Q2 F1 gates"), two test_phase4_audit.py test bugs fixed; PR #51 |
| G2-0 | 2026-12-12 | 5dda21d | Audit: C-accelerator tests count for the C module's row only; `test_hmac -> _hmac`, `test_json -> _json`; 135 gaps. `heapq`, `bisect`, `stat`, `_pydecimal` meet the floor |
| G2-4 | 2026-12-12 | d2eb0f4 | `_json`; the row meets the floor (88/90) |
| G2-3 | 2026-12-13 | b3df1e1 | `os.sched_*` on Linux; `test_os.test_posix` imports (G2-3 reported 56/143; the G2-R rerun measured 48/143 on Linux) |
| G2-1 | 2026-12-13 | 68fc912 | `sys.getwindowsversion` on Windows; the audit's stand-in removed; sys structseq values read-only |
| G2-2 | 2026-12-13 | 4688fe4 | `sys.executable` is `''` until a launcher exists; `test_time` and `test_strptime` import on Windows |
| G2-8 | 2026-12-13 | c9f67f9 | `mmap`; below the floor on runtime gaps only (Linux 45/48) |
| G2-5 | 2026-12-13 | e360ba3 | `cmath`; meets the floor on both OSes (32 of 33) |
| G2-6 | 2026-12-13 | cce7d66 | `_csv`; meets the floor on both OSes (134 of 136) |
| G2-9 | 2026-12-13 | b6acd13 | `_hashlib` with HMAC, PBKDF2 and scrypt; `hashlib` meets the floor on both OSes |
| G2-12 | 2026-12-13 | e2a193d | Tier E messages: `tier-e-ok` for the four confirmed names on both OSes, three lanes |
| G2-7 | 2026-12-13 | c9988b2 | `unicodedata`; below the floor (61 of 62 needed), four misses outside the module; decode error handlers no longer hang |
| G2-10 | 2026-12-13 | 31dc384 | `_bz2` over vendored Commons Compress 1.28.0; meets the floor on both OSes (100 of 101); owner exception for the early checks (answer 13) |
| G2-11 | 2026-12-13 | 23fe82a | `_lzma` over vendored XZ for Java 1.13; meets the floor on both OSes (116 of 120) |
| G2-R | 2026-12-14 | this commit | Reruns, `report`, documents, full gates (HANDOFF "Q2 G2-R"); the pull request is the lead's. The figures are in the "Q2 G2-R" note and in `work/q2/audit/GAPS.md` |

**M1 exit criterion** (`NATIVE_EXTENSIONS_PLAN.md`): "The `fastmath` functions, built outside the pyJVM tree with `pyjvm-ext build`, are imported by a compiled Python program and pass their twin cases on Linux." Proved by `tests/test_ext_cli.py::test_m1_end_to_end_fastmath`, run on Linux and on Windows. Not run: `linux-aarch64`, `macos-aarch64` and CI.

**Owner decision, C-accelerator tests** (answered 2026-12-12; applied by ticket G2-0 of `work/q2g2_plan.md`, section 6 rule 9, section 8 answer 9; `work/q2/audit/GAPS.md`, "Owner decision: C-accelerator tests"). CPython's test files run many tests on both the pure-Python module and its C accelerator (`TestHeapPython` and `TestHeapC`). The C-accelerator test classes count against the C module's own row (`_heapq`) only, not against the pure-Python module's floor (`heapq`), where the C module has a row with no test id of its own. `operator`, `warnings` and `_asyncio` keep their C classes; `test_hmac -> _hmac` and `test_json -> _json` were added to the tool's table. Tier A to D modules at the floor, as decided: Windows A 4/30, Linux A 4/30 (B, C, D unchanged); 135 gaps (Windows 68, Linux 67). `GAPS.md` keeps the measured numbers with the C-accelerator tests counted beside the decided ones.
