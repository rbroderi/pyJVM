<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Q2 group M2 plan: PyO3 parity on the native crate (branch `q2-m2`)

Planner output, 2026-12-14. Base: `q2-m2` = main `0e61aa3` (G2 merged as PR #52). Queue item: `work/queue.md` Q2 item 3. Tickets of
`NATIVE_EXTENSIONS_PLAN.md`: R1-03, R1-04, R2-05, R2-06, R2-07, R3-02, R3-03. Exit row: "One small published PyO3 crate, chosen by
the lead, is ported with only dependency, `use` and attribute-name changes, passes its own Python tests, and ships as one jar for
four platforms."

Sources read: `NATIVE_EXTENSIONS_PLAN.md` (all), `work/q2_plan.md` (M1 plan, D1-D10, E1-E6, section 9), `work/q2g2_plan.md`
(structure), `work/queue.md` (all), the HANDOFF notes Q2 T0, E1-E6, F1 and G2-R, and the code named in each ticket (`ExtAbi.java`,
`ExtModule.java`, `NativeTypes.java`, `NativeFunction.java`, `TypeSlots.java`, `PyClass.java`, `CsvModule.java`, `rust/pyjvm*`,
`pyjvm315/ext/*`). Nothing in the repository was built, edited or committed; this file is the only repository change. Scratch:
`C:\Users\richa\AppData\Local\Temp\q2m2_plan\` (two probe files, one runner script, two logs).

Executors: as in G1 and G2. One implementer per ticket at the ticket's tier (never Fable); a Haiku agent reruns the acceptance
commands; a fresh Opus agent reviews the diff against the ticket's checklist plus section 2.2; a fix round if needed; then the lead
appends the HANDOFF entry, commits and pushes. An implementer who finds a fact that contradicts this plan stops and reports; they do
not pick an alternative.

## 0. What was measured, and what was not

### 0.1 Measured for this plan (2026-12-14)
- **Toolchains.** Windows: cargo 1.100.0, rustc 1.100.0, host `x86_64-pc-windows-msvc`, the only installed target and toolchain
  (`stable`); rustup 1.29.3; Temurin 25.0.5; uv 0.13.8. WSL: cargo 1.100.1 and rustc 1.100.1 in `~/.cargo/bin` (**not on PATH**),
  host `x86_64-unknown-linux-gnu`, the only installed target and toolchain (`stable`); rustup 1.29.3. On neither side: `zig`,
  `cargo-zigbuild`; in WSL also no `qemu-aarch64`, no `aarch64-linux-gnu-gcc`. There is no nightly toolchain, so AddressSanitizer
  and Miri cannot run today. `~/.cargo/registry` in WSL is still 8 KB: every Rust build so far was offline.
- **Lane interpreters (Windows `.venv313/.venv314/.venv315`)**: `pytest` and `pytest-timeout` are installed in all three (T0 had
  found none); `jsonschema`, `pyright` and `mypy` are in none. WSL clone A's `.venv315` has `pytest-timeout`.
- **Slots.** `E:\pyjvm-work\wt-n5-A` is at `f68d61c` (the tree of main), clean; `wt-n5-B` at `31dc384`, clean. WSL `~/pyjvm-n5-A` is at
  `23fe82a`, `~/pyjvm-n5-B` at `c9988b2` (their `git status` was not read).
- **Probes on the built slot A tree, Windows, 3.15 lane, through the conformance runner** (`probe_sig.py`, `probe_gc.py`):
  1. A `NativeFunction` that carries `__text_signature__` (`operator.add`) answers `__text_signature__`, `__module__`, `__name__`,
     `__qualname__` and `type(f).__name__` as CPython does, but `inspect.signature(operator.add)` raises `ValueError: callable
     <built-in function add> is not supported by signature`. Cause found: `isinstance(operator.add, types.BuiltinFunctionType)` is
     **False** on pyJVM although `type(operator.add) is type(len)` is True. So R1-04's attributes alone do not make
     `inspect.signature` work (ticket M2-6, question Q9).
  2. `pydoc.render_doc(operator.add)` fails on Windows 3.15 with `ModuleNotFoundError: No module named '_sysconfig'` (a known gap,
     queue Q2 item 6). `help()` of an extension function cannot be an acceptance on Windows.
  3. `gc.collect()` runs the weakref callbacks of instances of a **module-level** class in all three shapes tried (50 temporaries
     made in a function, a module-level `del`, a `del` inside a running frame): 50/50, 1, 1, as CPython. An instance of a
     **function-local** class is not collected (the known G2 gap). The drop-counter cases of M2-5 use module-level classes only.
- **Code facts used by the tickets** (read at `0e61aa3`):
  - The Rust crate `pyjvm` has **no handle path at all**: `Bound<'ctx, T>` is a build-time struct holding a `PyModule` builder or
    a function entry; nothing in `rust/pyjvm` calls the API table except `PyErr::restore`. `#[pyclass]` and `#[pymethods]` are
    compile errors. So R2-05 and R2-06 need a handle-path core first (ticket M2-3); the M2 row of the plan does not name it.
  - `ExtAbi.Frame.serial` is `SERIALS.getAndIncrement() % 0x7FFF_FFFF + 1` (queue item 24); every extension call, direct ones
    included, takes a serial. `global_drop` needs a bound frame (`enter()`), so a Rust `Drop` running on a Cleaner thread could not
    release a `Py<T>` today.
  - `ExtModule.loadLocked` wraps both `Table.read`/`compare` and `build` in `catch (RuntimeException) -> unreadable(...)` (queue
    item 28); `build` calls `ExtAbi.registerException` before writing `id_slot` (queue item 27).
  - Native classes in the runtime are ordinary `PyClass` objects whose methods are Java static methods named by
    `(owner class, method name)`; `PyRuntime.classAddMethodClosure` adds one with a closure environment (`CsvModule.dialectType`
    does: the Java method is `dialectNew(Object env, Object args, Object kwargs)`), and `PyManagedProperty` in `cls.attrs` gives
    getters and setters. Java state sits in `PyInstance.slotValues[NativeTypes.STATE]`. `TypeSlots` dispatches by Java class only,
    so an extension class needs no entry there (`PyInstance` is already registered).
  - `PyRuntime.getattr` on a `NativeFunction` reads `nf.attrs` first, then gives `__name__`/`__qualname__` from `nf.name`,
    `__doc__` as None, `__module__` from `nf.module`. So R1-04's attributes need no edit of `PyRuntime.java`.
  - `rust/Cargo.toml` has `[profile.release] panic = "abort"` for the workspace. A workspace member (`pyjvm-abifix`) therefore
    aborts on a panic in a release build; `tests/ext/fastmath` is not a member and unwinds. Panic fixtures must not be members.
  - `Cleaner` is already used by `CtypesMem`, `CtypesCallback`, `CtypesRawStruct`, `MmapModule` and `CodecPump`, each with its own
    daemon thread and an action that holds no reference to the owner; `CtypesMem` documents the reachability hazard (the JIT may
    drop the owner during a call that only uses its address).
  - `SyncSupport.MT` is set only by `_thread.start_*`. Python code run on any other thread (queue item 8 is the ctypes case) races
    with the single-thread fast paths. Decision D6 keeps extension `Drop` code off the API for this reason.
- **Candidate crates, from public metadata pages only** (PyPI's JSON, GitHub's repository and tags API, crates.io's API; **no
  source file was downloaded or read**): `rbloom` 1.6.0: sdist `rbloom-1.6.0.tar.gz`, 17,003 bytes, SHA-256
  `d2ad5e4ce95bd007a79105b93e5f14b011794851ee9a736f78fbe03fe9d0e7e7`; GitHub `KenanHanke/rbloom`, licence MIT (GitHub's
  detection; PyPI's licence field is empty), repository 97 KB, tag `v1.6.0` = commit `b8c5052783bbe2b02baff543c722c515a8818212`;
  all ten wheels of the release are `abi3`. `jellyfish` 1.3.0: sdist 362,154 bytes, SHA-256 `fd77ba8e...383212`, MIT classifier,
  repository on Codeberg (`jpt/jellyfish`), 63 version-specific wheels, `requires_python >= 3.11`. `base2048` 0.1.3: sdist 91,401
  bytes, SHA-256 `51d9eeae...40969d`, MIT. PyO3's newest release is 0.30.1 (MIT OR Apache-2.0).

### 0.2 Not verified (each is flagged again where it is used)
- V1. **Everything about the candidate crates beyond the metadata above**: which PyO3 version and items they use, their Rust
  dependencies, their module layout (a single native module, or a Python package around a private one), and the style of their
  tests (plain script, `unittest`, or pytest with fixtures). What section 3 says about `rbloom`'s API is from memory. Ticket M2-0
  reads the source after the owner approves the download (Q1) and stops the group if the crate does not fit.
- V2. The texts PyO3 uses for borrow errors and for failed extractions. They are written here from memory and become pyjvm's own
  texts (D5, D8); no PyO3 source is downloaded to compare.
- V3. Linux behaviour of the three probes (only Windows was run); lanes 3.13 and 3.14.
- V4. That an instance method added with `classAddMethodClosure(..., "instance", ...)` receives `(env, self, args, kwargs)` and
  that the `"class"` kind exists there (only the static `__new__` form was read in `CsvModule`). M2-2 step 1 checks it.
- V5. Frames per second on the handle path (used to state how long the handle numbers of D2 last). M2-1 measures it.
- V6. Whether pytest can run on pyJVM (it matters only if the crate's tests need pytest features; M2-0 reports).
- V7. Cross builds: nothing was tried (no target, no zig). Whether a `cdylib` for `aarch64-apple-darwin` links from Linux through
  `cargo-zigbuild` without an Apple SDK is unknown.
- V8. `linux-aarch64` and `macos-aarch64`: nothing in this group can be **run** there (no machine, no CI).
- V9. Run times of W-ext and K-ext with the new test files (today about 90 tests per lane; the lane limit is 3600 s).
- V10. That the scaffolded CI file (M2-8) works: no CI runs for this project.

## 1. What M2 contains, and what it leaves

### 1.1 Tickets

| id | plan ticket | title | tier | depends on | may run in parallel with |
| --- | --- | --- | --- | --- | --- |
| M2-0 | (exit row) | Crate intake and API audit | sonnet | P1, P2 | M2-1 |
| M2-1 | R2-02 follow-up; queue 24, 27, 28 | ABI 0.2: tables, API entries, handle numbers, loader fixes, descriptor schema 1 | opus | P1 | M2-0 |
| M2-2 | R1-03 | Native classes in the runtime: `ExtClass`, proxy, `Cleaner` | opus | M2-1 | M2-3 |
| M2-3 | R2-06 (core) | Handle path in `pyjvm` and `pyjvm-macros`: `Bound`, `Py<T>`, `FromPy`, `IntoPy`, `*args`, module constants | opus | M2-1, M2-0 | M2-2, M2-6, M2-8 |
| M2-4 | R2-06 | Typed wrappers, container conversions, batch entries | sonnet | M2-3 | M2-6, M2-8, M2-9 |
| M2-5 | R2-05 | `#[pyclass]`, `#[pymethods]`, borrow flag, dunder methods | opus | M2-2, M2-4 | M2-8, M2-9 |
| M2-6 | R1-04 | `__doc__`, `__text_signature__`, `__module__`; `.pyi` stubs; `pyjvm-ext stubs` | sonnet | M2-2 | M2-3, M2-4 |
| M2-7 | R2-07 | `PanicException`, thread stress, handle-table exhaustion | opus | M2-5 | M2-9 |
| M2-8 | R3-02; queue 29 | `build --target`, `merge`, the scaffolded CI file; signals during cleanup | sonnet | M2-6 | M2-3, M2-4, M2-5 |
| M2-9 | R3-03 | `pyjvm-ext check`; the guides | sonnet | M2-8, M2-5 | M2-7 |
| M2-10 | (exit row) | The port: the chosen crate, its tests, one jar | sonnet | M2-7, M2-9 | none |
| M2-R | (closing) | Documents, queue marks, full gates on both OSes, pull request | sonnet (Haiku runs the gates) | all | none |

Tier reasons, one line each: M2-0 reading and listing against a fixed form; M2-1 the ABI, FFM layouts and handle lifetimes (a
wrong offset or an accepted stale handle is silent corruption); M2-2 GC, `Cleaner` and native pointers; M2-3 proc macros that
write `unsafe extern "C"` glue plus global-handle lifetimes; M2-4 thin safe wrappers over M2-3's primitives with every name and
text given; M2-5 proc macros, the borrow flag and concurrency; M2-6 attribute strings and a text generator with an exact oracle;
M2-7 panics across FFI and an 8-thread stress; M2-8 and M2-9 a command-line tool and documents over tested functions; M2-10
mechanical rewrite rules and a report; M2-R fixed commands.

### 1.2 Order and lanes
One slot is assumed for M2 (slot A; Q1c has slot B; question Q10). In one slot the order is:
**M2-0, M2-1, M2-2, M2-3, M2-6, M2-4, M2-5, M2-8, M2-7, M2-9, M2-10, M2-R.**

If a second tree is free (Q1c idle, or a third worktree, which costs one cold runtime build per lane and OS), the tickets split
into two lanes with disjoint files:
- **Crate lane** (`rust/pyjvm/**`, `rust/pyjvm-macros/**`, `tests/ext/{handles,classes,stress}/**`, their twins and cases, the
  `fastmath` fixture): M2-3, M2-4, M2-5, M2-7.
- **Runtime and tool lane** (`runtime/.../Ext*.java`, `rust/pyjvm-abifix`, `tests/native/*`, `pyjvm315/ext/*.py`, `docs/`):
  M2-2, M2-6, M2-8, M2-9.
Cross-lane waits: M2-5 needs M2-2 (the class entries must load); M2-9's porting guide needs M2-5. M2-1 runs before both lanes and
alone: it owns every ABI file (`rust/pyjvm-sys`, `ExtAbi.java`, `ExtModule.java`, `ExtSignature.java`, `ExtDescriptor.java`,
`pyjvm315/ext/abi.py`, `descriptor.py`, `extract.py`), and **no later ticket appends an API entry or a table field**: one that
finds an entry missing stops and reports (the lead reopens M2-1). Files touched by two tickets of different lanes: none, except
`tests/ext/support.py` (helpers appended by M2-2 and M2-3; the lead merges) and `THIRD_PARTY_LICENSES` (M2-0 only).

Every runtime `.java` change (M2-1, M2-2, M2-6) rebuilds the runtime once per lane and OS; a ticket's gates start only when its
diff is final. No M2 ticket edits `compiler.py`, `conformance.py`, `selfhost.py` or `PyRuntime.java` (see 1.4).

### 1.3 Left out of M2, with the reason

| Item | Why not here |
| --- | --- |
| Queue 26 (`ExtModule.load` holds `NATIVE_LOCK` for the whole load) | Correct today, only slower under concurrent imports. M2 adds no code that runs Python or waits under the lock (init may not call the API; classes with built-in bases run no Python at finalisation). Stays queued. Q8 |
| Queue 25 (`importlib.invalidate_caches()`), 19-23 | Runtime and importlib items, not the ABI or the loader |
| `#[pyclass(subclass)]`, `#[pyclass(extends = ...)]` | Roadmap P2-04. A class that asks is refused at build time |
| `#[pyjvm(critical)]`, zero-copy buffers, `PyBuffer` | R2-08 (M6), waits on P2-06 |
| `num_bigint::BigInt` | A feature flag that needs a vendored crate; `i128`/`u128` are covered instead (D8) |
| API use from threads the extension starts; `Drop` code that calls Python | D6: no frame exists there. Only `global_drop` works without a frame |
| R1-05 (reload, `sys.path` extension files), R1-06 (static binding) | M6 |
| Dotted module names and mixed projects (`python/` beside `src/`) | Not in M2's tickets. If the chosen crate needs it, M2-0 stops (Q1) |
| The guide "Running an existing C extension" | No shim exists before M3. Q6 |
| AddressSanitizer on the Rust side | Needs a nightly toolchain (a download). Q7 |
| `help()` on Windows | `pydoc` needs `_sysconfig` (queue Q2 item 6) |

### 1.4 Files M2 touches that Q1c (queue items 8-18) may also touch
The lead keeps these apart. M2's rule is: **no edit of a file in the right-hand column without the lead's go-ahead.**

| File or resource | M2's use | Q1c's likely use |
| --- | --- | --- |
| `runtime/.../PyRuntime.java` | **None planned.** Only M2-6 may need a one-line `isinstance` fix for `types.BuiltinFunctionType` (measured, 0.1); it is not made without the lead (Q9) | Items 10, 12, 13, 16, 17 (builtin types, iterators, dict views, `defaultDir`) |
| `runtime/.../IoUtil.java` (`bytesLike`) | Read only: `ExtConvert`'s `bytes` row and `bytes_as` call it. A change of what it accepts or of its text changes M2's conversion cases | Item 15 (byte consumers) |
| `runtime/.../SyncSupport.java`, `CtypesCallback.java` | None (D6 avoids running Python on the Cleaner thread) | Item 8 (`MT` on a C-created thread). If Q1c adds a helper for foreign threads, M2 does not use it |
| `runtime/.../NativeTypes.java`, `PyClass.java`, `PyInstance.java`, `PyManagedProperty.java` | Called, not edited. `dir()`, the dunder lists and the `__dict__` of classes are **not asserted** in M2's cases | Items 10, 17 |
| `runtime/.../WeakrefDelivery.java`, `GcModule.java` | None (drop tests poll, D6) | Item 12 or 14 could |
| `runtime/.../ImportSupport.java` | None (`ExtFinder` is its own file) | Item 9 (`threading_imports`) |
| `rust/pyjvm-ffi/**`, `tools/native_build.py` | None | Items 8 and 14 (ctypes helper) |
| `rust/Cargo.toml`, `rust/Cargo.lock`, `rust/vendor/` | `Cargo.lock` only if M2-3 adds a dev-dependency (none planned); `rust/vendor/` only if the chosen crate has dependencies (Q1) | Unlikely |
| `tests/ext/support.py`, `tests/test_ext_*.py`, `tests/native/Ext*Probe.java` | M2's own | None expected |
| `tests/conformance/**`, `work/c1/baseline_cases.tsv` | **None**: M2's cases live in `tests/ext/cases/` | New cases for every Q1c ticket |
| `pyjvm315/compiler.py`, `pyjvm315/conformance.py` | None | Item 11 edits `compiler.py`: after a rebase onto it every build cache rebuilds |
| `HANDOFF.md`, `work/queue.md`, `JVM_BACKEND.md`, `README.md`, `ROADMAP.md`, `THIRD_PARTY_LICENSES`, `STDLIB_STATUS.md` | Appends and marks by the lead (HANDOFF per ticket, the rest in M2-R) | The same files. Each group appends on its own branch; the second pull request merges main first and keeps both sets of lines |
| The run lock, the exclusive lock, CPU | M2-7's 60 s 8-thread stress and M2-R's full gates | Item 9's 100-run flake hunt and Q1c's own gates. Neither stress run starts while the other group holds a timing-sensitive run; full gates need the exclusive lock (R2) |

### 1.5 Lead pre-steps (not tickets)
- **P1. Branch and slot.** `q2-m2` from main `0e61aa3`; slot A's Windows worktree and WSL clone to it, clean (`git status` empty; a
  leftover diff is saved under `E:\pyjvm-work\q2m2\p1\` first). WSL refresh: `bash /mnt/e/pyjvm-work/n6/refresh_one.sh A
  win/q2-m2`. W-min, K-min, W-ext and K-ext at the base, logs under `E:\pyjvm-work\q2m2\p1\` and `~/pyjvm-work/q2m2/p1/` (they
  give V9's normal times). Write `E:\pyjvm-work\q2m2\brief_common.md`: section 2 of this plan, verbatim.
- **P2. The crate (dev-time download, lead-run, only after the owner answers Q1).** For the default (`rbloom` 1.6.0), exactly
  this is downloaded, once, into `E:\pyjvm-work\q2m2\p2\` (its own new directory, nothing run from inside it):
  1. `https://github.com/KenanHanke/rbloom/archive/refs/tags/v1.6.0.tar.gz` (the tag's source tree; GitHub reports the whole
     repository as 97 KB). After unpacking, `git`-free check: the archive's top directory names commit `b8c5052` or the tag.
  2. `https://files.pythonhosted.org/packages/bf/3c/81a7d4c5f35d549f7a0c209d2cc73032b7fbd928e51eac36eea936d5f5cd/rbloom-1.6.0.tar.gz`
     (17,003 bytes; its SHA-256 must be `d2ad5e4ce95bd007a79105b93e5f14b011794851ee9a736f78fbe03fe9d0e7e7`), to compare its
     `src/` and `Cargo.toml` with the tag's.
  Nothing else: no `cargo fetch`, no `pip install`, no PyO3 source, no wheel. The SHA-256 of both archives goes into the HANDOFF
  note. If the crate's `Cargo.toml` names a dependency other than `pyo3`, that is a **second** approval (each such crate would be
  vendored under `rust/vendor/` as `syn` was): M2-0 lists them and the group waits.
- **P3. Cross toolchains (dev-time download, lead-run, only if the owner answers Q2 with "build them").** In WSL: `rustup target
  add aarch64-unknown-linux-gnu aarch64-apple-darwin` (two `rust-std` components), a `zig` release tarball from `ziglang.org`
  unpacked under `~/pyjvm-work/q2m2/zig/` (not installed system-wide), and `cargo install cargo-zigbuild` (which downloads its
  own dependency crates into `~/.cargo/registry`). Versions, sizes and hashes are recorded in the HANDOFF note. Without the
  answer, P3 is skipped and M2-8 tests the mechanism only.
- **P4. Owner questions** (section 7). Q1 blocks M2-0, M2-3 (its scope list) and M2-10; Q2 blocks only the cross part of M2-8.
  Everything else proceeds on the recommended defaults, recorded in section 8 as lead defaults.

## 2. Rules for every brief (copy into each)

### 2.1 Working rules
- R1. **Platforms and slots.** M2's slot is A: `E:\pyjvm-work\wt-n5-A` plus WSL `~/pyjvm-n5-A` (the lead may name another). Branch
  `q2-m2`. Scratch: `E:\pyjvm-work\q2m2\<ticket>\` and `~/pyjvm-work/q2m2/<ticket>/`. Evidence that is kept goes under `work/q2m2/`.
  What can be built and run here: `windows-x86_64` and `linux-x86_64` (WSL). Nothing else.
- R2. **Run locks.** Every JVM run (build, case, pytest, probe) holds a slot of the run lock. PowerShell: set `$work='E:\pyjvm-work'`,
  `$env:PYJVM_WORK='E:\pyjvm-work'`, `$env:PYJVM_MAIN='E:\pyjvm'`, dot-source `E:\pyjvm\work\n0\RunLock.ps1`, then
  `$h = Enter-RunLock "<ticket> <what>"; try { ... } finally { Exit-RunLock $h }` (pass `$h`). WSL: `work/n0/run_lock.sh`
  (`take_lock`, `drop_lock`). **The Windows and the Linux locks are separate.** Full gates set `PYJVM_LOCK_EXCLUSIVE=1`. Never two
  full suites at once on one checkout. Q1c runs in the other slot at the same time: a full gate waits for the exclusive lock, it
  does not take it by force.
- R3. **Gates.** methodsize stays at 0 methods over 8000 bytes (`python -m pyjvm315.methodsize --runtime`). **W-min**
  (`work\c1\wmin.ps1 -Tree <slot>`) and **K-min** (`KMIN_STEPS="javac methodsize lmin" PYJVM_TREE=<clone> bash work/c1/kmin.sh`)
  for every ticket that changes a `.java` file. **W-ext / K-ext** (`work\q2\wext.ps1`, `work/q2/kext.sh`): every
  `tests/test_ext_*.py` under `.venv315`, `.venv314`, `.venv313` in turn with `PYJVM_REQUIRE_RUST=1`, for every ticket. Rust
  changes: `tools/native_build.py test` (cargo test of the workspace, `--offline --locked`) on both OSes, and
  `tests/test_licenses.py`. New test files are named `tests/test_ext_<topic>.py` (so the two scripts find them) and each is first
  run alone three times. Cases go in `tests/ext/cases/` and never start with `ext_` unless `tests/test_ext_direct.py` should run
  them too (it globs `ext_*.py`).
- R4. **Platform classes.** Windows never loads a `Posix*` class and Linux never a `Windows*` class. No `Ext*` class refers to
  either outside a lambda body (`tests/test_import_runtime.py`, `tests/test_extension_registry.py`).
- R5. **Never commit** a jar, class file, native library (`.dll`, `.so`, `.dylib`, `.rlib`, `.pdb`), cargo `target/` directory,
  build output or database. Extension projects are built **outside the repository** (a copy under the test's temporary
  directory, `CARGO_TARGET_DIR` there); `tests/test_ext_macros.py` already fails on any `target` directory in the tree.
- R6. **Writing files.** Only with the Write and Edit tools, or a `.py` script (written with Write) run with uv. Never through
  Bash heredocs, redirects, `cat >`, `tee` or `python -c` edits. No backslashes in Bash commands. Keep each file's line endings;
  no BOM (PowerShell 5.1's `Set-Content -Encoding utf8` adds one). WSL commands go in a script file run with
  `MSYS_NO_PATHCONV=1 wsl -e bash /mnt/e/...` (strip CRs first). Python only through `uv run --no-project` or a lane venv
  interpreter by full path. WSL cargo is `~/.cargo/bin/cargo` (not on PATH; `find_cargo()` finds it).
- R7. **Timeouts.** Every test, cargo, javac and gate command has a per-test timeout and an overall limit (`pytest --timeout`,
  `timeout` in WSL, `WaitForExit` plus `taskkill /T /F` in PowerShell, `timeout=` on every `subprocess.run`, `cargo_build`'s
  `timeout`). A run past 3x its normal time is hung: stop it and find the stuck test. Never two full suites at once on one
  checkout. Briefs to anyone who runs tests include this rule.
- R8. **Process safety.** Signals go only to your own children; never to pid 1 or below, a negative pid or a process group.
  Every child sleeps at most 30 s. No huge allocations (the handle-exhaustion test stops at the 2^20 limit of D2 and runs with
  `-Xmx512m`; no test allocates native memory over 64 MiB). Never touch the runner's tty or fds 0-2 (a panic's message on the
  JVM's own stderr is the one expected write). Never run `test_preexec_fork_failure`; do not shut down WSL.
- R9. **`HANDOFF.md`** is append-only and edited by the lead: one dated note per ticket; each implementer's report ends with the
  note's text. Implementers do not commit. Push per ticket; one pull request for the group.
- R10. **No placeholders.** What is not implemented is absent or a clear error (a macro use that needs a missing feature is a
  `compile_error!` naming the feature and "pyjvm 0.2"); no `catch` turns a failure into a default. New `.java` files start with
  `// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception`; `rust/**/*.rs` of the shipped crates
  (`pyjvm-sys`, `pyjvm-macros`, `pyjvm`) carry the linking-exception id, test crates the plain id; new `pyjvm315/**/*.py`,
  `tools/*.py`, `tests/**/*.py` start with `# SPDX-License-Identifier: GPL-3.0-or-later`. Third-party files keep their headers.
- R11. **Downloads.** Dev-time downloads (the crate, a toolchain, a crate for `rust/vendor/`, a `uv run --with` package that is
  not already cached) need the owner's approval and are the lead's steps. No agent runs `cargo` without `--offline`, `rustup`,
  `pip` or `cargo install`. End users download nothing beyond pyJVM. Downloaded archives are untrusted data: each in its own new
  directory, scripts kept elsewhere, nothing executed from inside it.
- R12. **No change under `.github/workflows`**; CI does not run (no `workflow` scope, Actions storage used up). Gates are local.
  The CI file M2-8 scaffolds is a text template inside `pyjvm315/ext/scaffold.py` for a **user's** project; it is not a workflow
  of this repository.
- R13. **Known Linux baseline failures, not yours**: `time_struct_time_and_strftime` (all lanes), `zlib_streams` (3.15).
  (`socket_posix_names` passes since G2-7; if it fails again, report it.)
- R14. **The ABI is frozen by M2-1** (D1). No other ticket adds, reorders or changes an API entry, a table field, a signature
  rule or a kind number. An upcall body always ends in `catch (Throwable)`; a downcall that passes an object's pointer is
  followed by `Reference.reachabilityFence` of the object that owns it.

### 2.2 Review checklist for every ticket (Opus)
1. Only the ticket's files changed; no build output committed; SPDX lines; no workflow file; nothing under `tests/conformance`.
2. No placeholder, no silent fallback, no swallowed exception; every error text names the module (or class) and what to do.
3. No `Posix*` or `Windows*` reference from an `Ext*` class outside a lambda body.
4. methodsize 0 over 8000; W-min, K-min, W-ext and K-ext logs exist for the final diff; no leftover `java` or `cargo` process,
   lock file or scratch directory in the tree; no `hs_err*` file anywhere (one is a finding and is kept, never retried away).
5. Every `subprocess.run` in new tests has `timeout=`; tests write only under their own temporary directory and set
   `PYJVM_NATIVE_CACHE`, `CARGO_TARGET_DIR`, `PYJVM_BUILD_CACHE` and `XDG_CACHE_HOME` there; `PYJVM_REQUIRE_RUST=1` turns a
   missing cargo into a failure, not a skip; every cargo call is `--offline`.
6. Tests would fail if the feature were removed (none passes by skipping, by comparing a value with itself, or by catching the
   error it should report). Counters (`framesOpen`, `liveGlobals`, `ExtClass.live`, drop counts, `UPCALLS`) are read after the
   work, compared with exact numbers, and a bounded wait never hides a missing drop.
7. **Lifetimes**: every native pointer has exactly one owner and one release; no path releases twice (a second `drop`, a
   `free_buf` after an error, a `global_drop` of an already dropped handle) and none skips the release on an exception path.
8. **Reentrancy and threads**: a callback into Python from inside an extension call can call the same object or function again;
   state shared between threads is immutable, atomic or guarded, and the review names which.
9. **Class identity**: an object is checked against the class id of its own module's class, never by name; two extension
   libraries in one process never share ids or statics.
10. **Error texts**: each text in the diff is one this plan gives, one measured from the lane's CPython by the test, or one the
    report lists as new with its reason. The twin is written from the plan's tables, not from the implementation's output.

## 3. Decisions that several tickets share

**D1. ABI 0.2 is append-only over 0.1 and is defined once, by M2-1.** `abi_major` 0, `abi_minor` 2. The runtime loads minor 1
and 2 (a minor-1 module is read with the 72-byte `PjModuleDef` and no classes). `pyjvm-sys` stays the only definition;
`ExtAbi.java` and `pyjvm315/ext/abi.py` mirror it. The crates stay at version `0.1.0` (a user's `pyjvm = "0.1"` must keep
resolving through the `--config` patch; the ABI number is not the crate version).
- **`PjApi`, 32 entries appended after `tuple_new`, in this order** (`H` = `PjHandle`; status results 0 / -1; a handle result of
  0 means an error is set): `type_of(H)->H`; `is_instance(obj: H, cls: H)->i32` (1, 0, -1); `hash(H, *mut i64)->i32`;
  `rich_compare(a: H, b: H, op: i32)->H` (op 0-5: `<`, `<=`, `==`, `!=`, `>`, `>=`); `call_kw(callable: H, args: H, kwargs:
  H)->H` (`args` a tuple or 0, `kwargs` a dict or 0); `call_method(obj: H, name: *const u8, len: usize, args: *const H, nargs:
  usize)->H`; `getitem(obj: H, key: H)->H`; `setitem(obj: H, key: H, value: H)->i32`; `delitem(obj: H, key: H)->i32`;
  `contains(container: H, item: H)->i32` (1, 0, -1); `iter(H)->H`; `iter_next(it: H, out: *mut H)->i32` (1 = an item was
  written, 0 = exhausted, -1); `import_module(name, len)->H`; `not_implemented()->H`; `type_by_id(id: u32)->H` (kinds 1-32, and
  the ids from 4096 of this process's module exceptions and classes); `err_matches(exc: H, id: u32)->i32` (1, 0, -1);
  `dict_new()->H`; `dict_set(d: H, k: H, v: H)->i32`; `dict_get(d: H, k: H, out: *mut H)->i32` (1 found, 0 missing, -1);
  `dict_items(d: H, out: *mut PjBuf)->i32` (a runtime-owned array of 2n handles: key, value, ...); `set_new(items: *const H, n:
  usize, frozen: u8)->H`; `list_from_handles(items: *const H, n: usize)->H`; `list_from_i64(ptr: *const i64, n: usize)->H`;
  `list_from_f64(ptr: *const f64, n: usize)->H`; `list_from_strs(data: *const u8, ends: *const usize, n: usize)->H` (`ends[i]`
  is the end offset of string i in `data`, UTF-8); `seq_handles(obj: H, out: *mut PjBuf)->i32` (any iterable, a runtime-owned
  array of n local handles); `seq_as_i64(obj: H, out: *mut PjBuf)->i32` and `seq_as_f64(obj: H, out: *mut PjBuf)->i32` (D7's
  `vec<T>` rule and its `item <i>: ` texts, one packed runtime-owned copy); `int_to_le(H, signed: u8, out: *mut PjBuf)->i32`
  (minimal two's-complement little-endian bytes; `OverflowError: can't convert negative int to unsigned` when `signed` is 0) and
  `int_from_le(ptr, len, signed: u8)->H`; `obj_new(class_id: u32, ptr: *mut c_void)->H`; `obj_ptr(obj: H, class_id: u32, out:
  *mut *mut c_void)->i32`. Runtime-owned buffers follow 0.1's rule (`cap` 0, valid until the current call returns).
- **Kind 32** is `PanicException` (D9): raise-only (`err_set`, `type_by_id`, `err_matches`); it is not a legal `base`.
- **Frames.** Every entry needs a bound frame, as in 0.1, **except `global_drop`**, which works on any thread with no frame (it
  only removes from the concurrent map; an unknown handle there is ignored and counted in `ExtAbi.BAD_GLOBAL_DROPS`, read by the
  probe: nothing can be raised without a frame).
- **`PjModuleDef`, four fields appended** (read only when the table's `abi_minor` is 2 or more): `n_classes: usize`, `classes:
  *const PjClassDef`, `n_constants: usize`, `constants: *const PjConstDef`.
  - `PjClassDef { name, doc: *const c_char, flags: u32, n_methods: usize, methods: *const PjMethodDef, drop: unsafe extern "C"
    fn(*mut c_void), id_slot: *mut u32 }`. `flags` must be 0 in 0.2 (bit 0 is reserved for `subclass`; a set bit is refused:
    `ImportError: extension module '<m>': class <C> asks for flags 0x<n>, which this runtime does not support`).
  - `PjMethodDef { name, signature, doc: *const c_char, kind: u32, flags: u32, ptr: *const c_void }`. `kind`: 0 instance
    method, 1 constructor (`#[new]`, at most one per class), 2 static method, 3 class method, 4 getter, 5 setter. `flags` bit 0
    set = handle path. The signature string never lists `self` or `cls`.
  - `PjConstDef { name: *const c_char, kind: u32, bits: u64, ptr: *const u8, len: usize }`. `kind`: 1 None, 2 bool, 3 `i64`,
    4 `u64`, 5 `f64` (`bits` holds the value), 6 `str`, 7 `bytes` (`ptr`, `len`). The runtime builds the value at import.
- **C signatures of class entries** (D6 of the M1 plan is unchanged for functions and static methods):
  - instance method, getter, setter, handle path: `extern "C" fn(obj: *mut c_void, slf: PjHandle, args: *const PjHandle, nargs:
    usize, out: *mut PjHandle) -> i32`; direct path: D6's expansion with a leading `obj: *mut c_void`.
  - class method (handle path only): the same type with `obj` null and `slf` the class.
  - constructor, handle path: `extern "C" fn(cls: PjHandle, args: *const PjHandle, nargs: usize, out: *mut *mut c_void) -> i32`;
    direct path: D6's parameters and `out: *mut *mut c_void`. On status 0 `*out` is the new object, owned by the runtime from
    then on; a null `*out` with status 0 is `SystemError: constructor of <m>.<C> returned no object`.
  - `drop(obj)`: called exactly once per object, on the runtime's cleaner thread, **with no frame bound**.
- **Signature strings (D4), three additions.** (a) `*name`: the extra positional arguments, passed as one tuple handle; it
  takes the place of the bare `*`. (b) `**name`, last: the extra keywords as one dict handle. Either one forces the handle path.
  (c) `obj[<hint>]`: `obj` with a stub hint, a Python type expression over `A-Za-z0-9_.,[]| ` (at most 200 characters), used
  only by `.pyi` generation and `__text_signature__`; the runtime treats it as `obj`. Binding texts stay CPython's for a Python
  function of the same shape; for a method they are CPython's for a method (the counts include `self`, the name is
  `<Class>.<method>()`), measured by the tests from the lane interpreter with a twin class, never typed.
- **Descriptor schema 1** (`"schema": 1`, `"abi": "0.2"`): schema 0's keys plus `"classes": [{"name", "doc", "methods":
  [{"name", "kind": "method"|"new"|"static"|"class"|"getter"|"setter", "signature", "doc", "path"}]}]` and `"constants":
  [{"name", "type": "none"|"bool"|"int"|"float"|"str"|"bytes", "value"}]` (`bytes` as a hex string; an `int` as a JSON number
  or, beyond 2^53, a decimal string). Schema 0 descriptors still load. The runtime compares classes, methods and constants with
  the library's table exactly as it does functions today; a mismatch is the existing `does not match its descriptor (<what>)`.
- **Names.** A module's functions, exceptions, classes and constants share one namespace; a duplicate is refused by the macros
  (at init), by `descriptor.py` and by `ExtDescriptor` with the name.

**D2. Handle numbers are never reused (queue item 24).** A local handle is a process-unique number below 2^62; bit 63 marks a
global handle, bit 62 is reserved (always 0). `ExtAbi.IDS` is one `AtomicLong` starting at 1. A `Frame` reserves numbers in
blocks: the first block (64 numbers) at its first `add`, each later block twice the last (at most 65536), each with one
`getAndAdd`. Local i of the frame is the i-th number of its blocks in order. Lookup: `h - firstBase` when it falls in the
first block, else a walk of the frame's blocks (at most 26 for the limit below). A frame holds at most **2^20 local handles**
(dropped ones count); the next `add` sets `MemoryError: extension call holds too many pyJVM handles (limit 1048576)`. A direct
call that makes no handle reserves nothing. When `IDS` would pass 2^62 no number is issued and the entry sets `SystemError:
pyJVM handle numbers are used up`; the counter **never wraps**. At 64 numbers per frame that is about 7 x 10^16 handle-path
calls (V5: M2-1 measures calls per second and writes the resulting time into `JVM_BACKEND.md`). The `serial` field, the `%
0x7FFF_FFFF` and the `(serial << 32) | (index + 1)` layout are removed. Extensions see no difference: a handle is opaque, 0 is
"none", and the stale-handle texts are unchanged.

**D3. Module load is two-phase (queue item 27) and its catch is narrow (queue item 28).** `ExtModule.build` first creates
everything with no side effect outside the new objects (call handles, exception classes, extension classes, constants, the
module), then allocates the ids (`ExtAbi.register`), then writes every `id_slot`. If a slot write fails, every id allocated for
this load is removed from `ExtAbi.OWN` before the error leaves. A failure before that point registers nothing. Only the
runtime's own reads and writes of the library's memory (`Table.read`, the string reads, the slot writes) are wrapped, in a
private `ExtModule.Unreadable` exception, and only that becomes `ImportError: extension module '<m>': cannot read the module
table of the library <path>`. Any other `RuntimeException` from `build` (a bug in `classCreate`, `NativeTypes.finish`,
`ExtClass`) propagates unchanged. Queue item 26 is not changed (1.3).

**D4. An extension class is a sealed `PyClass`; its instance is a `PyInstance` that owns one native pointer.**
- `ExtClass` (new) builds the class with `NativeTypes.define(<module>, <name>, null)`, adds each method with
  `PyRuntime.classAddMethodClosure` whose closure environment holds the method record, then `NativeTypes.finish` and
  `NativeTypes.seal` (not subclassable, immutable type, no instance `__dict__`), `cls.tpName = "<module>.<name>"`,
  `NativeTypes.noPickle(cls, false)` unless the class defines `__reduce__`. No entry is added to `TypeSlots`: the plan's "slot
  registration call" is this method registration, and the runtime's normal special-method lookup on a `PyInstance` finds the
  dunders (`CsvReader`'s `__iter__`/`__next__` and `mmap`'s `__len__`/`__getitem__` already work this way).
- Instance state: `slotValues[NativeTypes.STATE]` holds an `ExtClass.Obj` (the pointer, the class record, the `Cleanable`). One
  daemon `Cleaner` thread `pyjvm-ext-cleaner`. The cleaning action is a static nested class holding only the pointer, the
  `drop` downcall handle, an `AtomicBoolean` and the live counter: never the instance, the class or a lambda that captures
  them. `ExtClass.live()` counts objects created and not yet dropped.
- Construction: `__new__` binds the arguments with the constructor's signature, calls it, and wraps the pointer. If wrapping
  fails after the constructor returned, `drop` is called once before the error leaves. A class with no constructor raises
  `TypeError: cannot create '<module>.<name>' instances`. `obj_new` wraps a pointer the same way; when it returns 0 the caller
  still owns the pointer.
- A method call checks `self` (`TypeError: descriptor '<method>' for '<module>.<name>' objects doesn't apply to a '<T>' object`
  for another type), passes the pointer, and ends with `Reference.reachabilityFence(self)` in a `finally`: without it the JIT
  may let the Cleaner drop the object while the downcall still uses its pointer (direct-path methods put nothing else of the
  instance on the stack).
- Dunder names accepted in 0.2: `__repr__ __str__ __len__ __bool__ __hash__ __contains__ __getitem__ __setitem__ __delitem__
  __iter__ __next__ __call__ __enter__ __exit__ __eq__ __ne__ __lt__ __le__ __gt__ __ge__ __add__ __sub__ __mul__ __and__
  __or__ __xor__ __iadd__ __isub__ __imul__ __iand__ __ior__ __ixor__ __neg__ __int__ __float__ __index__`. Others are refused
  by the macro and by the loader with the name. A class with `__eq__` and no `__hash__` gets `__hash__ = None` (Python's rule,
  so the twin class agrees). `__next__` returning `None` from an `Option` raises `StopIteration`.
- Getters and setters are a `PyManagedProperty` in `cls.attrs`; deleting one raises `AttributeError: cannot delete attribute
  '<name>' of '<module>.<name>' objects`; a getter without a setter refuses assignment with `AttributeError: attribute '<name>'
  of '<module>.<name>' objects is not writable`.

**D5. The borrow flag lives in the Rust allocation.** The pointer the runtime holds is a `Box<PyCell<T>>`: `PyCell<T> { flag:
AtomicUsize, value: UnsafeCell<T> }`; 0 free, `usize::MAX` mutably borrowed, n shared borrows. Every transition is a
compare-and-swap; guards release in `Drop`, so a panic or an `Err` releases too. A failed shared borrow raises `RuntimeError:
Already mutably borrowed`; a failed exclusive borrow `RuntimeError: Already borrowed` (V2). Two Python threads calling a `&mut
self` method of one object at once therefore get one success and one `RuntimeError`, never a data race. `#[pyclass]` requires
`T: Send + Sync` (a compile-time assertion); `unsendable` is refused.

**D6. `Drop` runs on the cleaner thread, without a frame.** There the API table is unusable (every entry but `global_drop`
answers "called outside an extension call"), so a `Drop` that releases `Py<T>` fields works and one that calls Python does not;
`Python::with_gil` there panics, the glue catches the panic, prints `pyjvm: drop of <module>.<Class> panicked: <text>` to
stderr and returns (no frame means nothing can be raised). The reason is the `MT` hazard of 0.1: Python code on a thread that
`_thread` did not start would race with single-thread fast paths. Consequences, all documented: (a) `Drop` timing follows the
JVM collector; (b) tests of drops call `gc.collect()` and then poll `ExtClass.live()` or the fixture's drop counter for at most
10 s in 0.1 s steps, and still require the exact final number; (c) a Python object held by a `Py<T>` inside a Rust object is a
GC root (`ExtAbi.GLOBALS`), so a cycle through it is never collected (as the plan says of C objects before C-10).

**D7. The pyjvm crate keeps PyO3's names, and what it does not have is absent.** The surface is the union of (a) the items
this plan names in M2-3, M2-4 and M2-5 and (b) the items `work/q2m2/crate_api.md` (M2-0) lists for the chosen crate. Modules:
`pyjvm::prelude`, `pyjvm::types`, `pyjvm::exceptions`, `pyjvm::panic`. The conversion traits are `FromPy` and `IntoPy` (the
plan's names) with `FromPyObject` and `IntoPyObject` exported as aliases of the same traits, same method shapes, so a ported
`impl` or bound compiles. The context token is `Python<'py>`; `py.allow_threads(f)` runs `f` (no lock exists) and
`Python::with_gil(f)` passes the token of the running call (outside a call it panics, D6). Both are provided so that a port
stays a rename (Q5). `pyo3::ffi` has no counterpart.

**D8. Handle-path conversions are done in Rust and their errors are pyjvm's own texts.** A parameter that is not a direct-path
type is `obj[<hint>]` in the signature; the glue extracts it with `FromPy`. Texts (the twin's `_twinconv.py` implements them by
hand, as it does D7): a wrong type is `TypeError: argument '<p>': '<T>' object cannot be converted to '<Target>'` (`<Target>`
the wrapper's Python-facing name: `PyList`, `PyDict`, `PyTuple`, `PyBytes`, `PyString`, `PySet`, `PyFrozenSet`, the class name
for a `#[pyclass]`, `Sequence` for `Vec<T>`, `Mapping` for `HashMap`); a `str` given to `Vec<T>` is `TypeError: argument '<p>':
Can't extract `str` to `Vec``; a bad item is the item's own error with `item <i>: ` in front (D7's rule); a tuple of the wrong
length is `ValueError: argument '<p>': expected a tuple of length <n>, but got tuple of length <k>`. Integers wider than 64
bits (`i128`, `u128`) go through `int_to_le`/`int_from_le` with D7's `OverflowError` texts for the type's name. Returned
values: `Vec<i64>`, `Vec<f64>` and `Vec<String>` (and their slices) build a list with **one** upcall (`list_from_i64`,
`list_from_f64`, `list_from_strs`; the narrower integer and float types widen into one of the first two); every other item
type makes one handle per item and then calls `list_from_handles` (n + 1 upcalls); a `HashMap` of n entries builds a dict with
at most 3n + 1 upcalls.

**D9. Panics.** The glue of every function, method, constructor and module init catches a panic. In a call it sets kind 32,
`pyjvm_runtime.PanicException` (a class the runtime creates on first use, base `BaseException`, so `except Exception` does not
hide it), with the panic's message, or `panic from Rust code` when the payload is not a string; Rust's own panic hook still
prints to stderr. A crate built with `panic = "abort"` cannot be caught: the process aborts, as documented in M1;
`pyjvm-ext build` prints one warning line when the project's `Cargo.toml` sets `panic = "abort"` in the profile it builds.
M1's `SystemError: extension function <f> panicked` is replaced by this. Panic fixtures are never workspace members (0.1).

**D10. Fixtures, twins and cases.** Three new fixture crates, each outside the workspace like `tests/ext/fastmath` (copied out
of the tree and built with `cargo_build`): `tests/ext/handles/` (module `exthandles`, M2-3 and M2-4), `tests/ext/classes/`
(module `extclasses`, M2-5), `tests/ext/stress/` (module `extstress`, M2-7). Twins in `tests/ext/twins/<module>.py`; cases in
`tests/ext/cases/` named `hnd_*.py`, `cls_*.py`, `fastmath_counter.py`. The `fastmath` fixture becomes the plan's whole sample:
M2-5 adds the plan's `Counter` class ("A class") character for character and the `m.add_class::<Counter>()` line. The
hand-written ABI fixture stays `rust/pyjvm-abifix` (written against `pyjvm-sys` only; M2-1 and M2-2 extend it).

**D11. Platforms.** A jar's `libraries` may name any of the four tags. What this group can prove: a library **built and run**
on `windows-x86_64` and on `linux-x86_64`, and one jar that holds both and passes the crate's tests from the same file on both
OSes. `linux-aarch64` and `macos-aarch64` are either absent from the jar (default) or, if the owner approves P3, cross-built in
WSL and checked by file format only (`pyjvm-ext check` says "not loaded on this host"). The M2 status line will say which; it
will not say "four platforms" for libraries that never ran (Q2).

## 4. Tickets

### M2-0. Crate intake and API audit
Tier: **sonnet** (reading source against a fixed form; the stop rules are given). Carries section 2. Needs P2 (Q1 answered).
Owns: new `tests/ext/ported/<crate>/upstream/**` (the files of the tag needed to build and test: `Cargo.toml`, `src/**`, the
test files and their data, `LICENSE`, `README`; **unchanged**, byte for byte), `tests/ext/ported/<crate>/VERSION` (name, version,
tag, commit, both URLs, both SHA-256 values, the list of files taken with their own SHA-256), `tests/ext/ported/README.md`
(what the directory is and that its files are third-party), `THIRD_PARTY_LICENSES` (one entry with the licence text),
`tests/test_licenses.py` (the directory is checked like `runtime/pyjvm315/vendor/`: a `VERSION` that lists every file, licence
named), new `work/q2m2/crate_api.md`, new `tests/test_ext_ported_intake.py`.
Decisions:
- The upstream files are committed (Q3) so that tests run offline; nothing in `upstream/` is edited, ever. The port is made at
  test time by rewrite rules (M2-10).
- `crate_api.md` has these sections, each a table with file and line: (1) the PyO3 version and features in `Cargo.toml`, every
  other dependency with its version (**stop** if there is one: second approval, P2); (2) the module layout (`[lib] name`,
  `#[pymodule]` name, any `module-name`, any Python source directory; **stop** if the native module is not top-level); (3)
  every `pyo3::` path, macro, attribute option, trait method and type used, each marked `M2-3`, `M2-4`, `M2-5`, `have` (M1) or
  `outside M2` with the reason (buffers, subclassing, `ffi`, GIL-bound statics); (4) the test files: how they are run upstream,
  which need pytest features (fixtures, `parametrize`, `raises`), which only `assert`; (5) anything in the tests that depends
  on CPython itself (hash values of `str`, `sys.getrefcount`, pickling by reference).
- Stop rules. The group does not go on with this crate, and the lead goes back to the owner with the list, when: a dependency
  needs vendoring and is not approved; the module is not top-level; an item is `outside M2` and the crate's own tests exercise
  it; or the tests cannot run without pytest and pytest does not import on pyJVM (V6: tried once, under the run lock, with a
  300 s limit).
Reference: the upstream files themselves.
Acceptance: `tests/test_ext_ported_intake.py` passes on both OSes (3.15): every file under `upstream/` matches its SHA-256 in
`VERSION`; `VERSION` lists every file; no file there carries a pyJVM SPDX line; `tests/test_licenses.py` passes; `crate_api.md`
has no empty section and every row of section 3 has an owner ticket.
Review checklist: the archive itself is not in the repository; nothing under `upstream/` differs from the tag (compare with the
unpacked archive in scratch); the licence text in `THIRD_PARTY_LICENSES` is the file from the tag, not a template; no item was
marked `have` without a file and line in `rust/pyjvm`; the stop rules were applied, not argued away; no binary or generated file
was taken.
Depends on: P1, P2. Parallel: M2-1.

### M2-1. ABI 0.2: tables, API entries, handle numbers, loader fixes, descriptor schema 1
Tier: **opus** (FFM layouts, upcall stubs, handle lifetimes; an escaped exception ends the JVM, a stale handle that passes
touches another object). Alone: every later ticket builds on it. Carries section 2.
Files and symbols:
- `rust/pyjvm-sys/src/lib.rs`: `ABI_MINOR = 2`; `kind::PANIC_EXCEPTION = 32` (`LAST` stays 31: the last kind that can be a
  base; new `LAST_RAISABLE = 32`); `PjClassDef`, `PjMethodDef`, `PjConstDef`, the `method_kind` and `const_kind` modules, the
  four new `PjModuleDef` fields, the 32 new `PjApi` fields (D1, in order), the types `PjMethodFn`, `PjNewFn`, `PjDropFn`; the
  layout test extended (`size_of::<PjApi>() == 16 + 66 * 8`, `size_of::<PjModuleDef>() == 104`, the offsets of every new struct).
- `runtime/pyjvm315/runtime/ExtAbi.java`: `ABI_MINOR = 2`; `ENTRIES` gains the 32 entries and their static targets, each ending
  in `catch (Throwable)`; layouts `CLASS_DEF`, `METHOD_DEF`, `CONST_DEF`, `MODULE_DEF_2`; `Frame` rewritten for D2 (`IDS`,
  blocks, `add`, `find`, the 2^20 limit; `serial` and `SERIALS` removed); `obj()` uses `find`; `global_drop` without a frame and
  `BAD_GLOBAL_DROPS`; `ofKind` and `type_by_id` know kind 32 (`panicClass()`, created once under a lock); `registerException`
  becomes `register(PyClass)` / `unregister(int)` (D3). `obj_new` and `obj_ptr` are implemented here against a private nested
  holder `ExtAbi.Raw` (the pointer and the class, in `slotValues[NativeTypes.STATE]`; no methods, no Cleaner, so such an object
  is never dropped in this ticket); M2-2 replaces `Raw` with `ExtClass.wrap` and `ExtClass.pointer`. `callHandle` is unchanged
  in behaviour.
- `ExtModule.java`: `Table.read` reads the 0.2 tail when `abi_minor >= 2` (class, method and constant entries with the same
  bounds as functions: `MAX_ENTRIES`, `MAX_STRING`, null checks); `compare` covers classes, methods, constants; `build` is
  two-phase (D3) and creates constants; the `Unreadable` wrapper and the narrowed catches (D3). Classes with methods are
  accepted by the table reader but `build` raises `ImportError: extension module '<m>': classes need a runtime with ExtClass`
  until M2-2 replaces that line (the M1 pattern of E3/E4); a class with **no** methods and no constructor loads (it is what this
  ticket's fixture uses for `obj_new`/`obj_ptr`).
- `ExtSignature.java` and `pyjvm315/ext/descriptor.py`: `*name`, `**name`, `obj[hint]` (D1), in `parse`, `bind` and the Python
  twin, with the same offsets on errors; `bind` gains the method form (the count texts with `self`, the qualified name).
- `ExtDescriptor.java`, `descriptor.py`, new `pyjvm315/ext/schema/descriptor-1.schema.json`: schema 1 (D1); schema 0 kept.
- `pyjvm315/ext/abi.py`, `extract.py`, `layout.py`: the ctypes mirrors, the table reader and `make_descriptor` for classes,
  methods and constants (schema 1 is written when the table's minor is 2).
- `rust/pyjvm-abifix/src/lib.rs`: its table becomes minor 2; one handle-path function per new entry or small group, in the
  E3 style (`type_of_`, `isinst`, `hash_of`, `compare`, `call_kw_`, `call_method_`, `item_get/set/del`, `contains_`,
  `iterate` (collects through `iter`/`iter_next`), `import_`, `not_impl`, `type_by_id_`, `matches`, `dict_build`,
  `dict_lookup`, `dict_pairs`, `set_build`, `list_handles`, `list_i64`, `list_f64`, `list_strs`, `seq_handles_`, `seq_i64`,
  `seq_f64`, `int_le_roundtrip`, `many_handles(n)` (creates n locals), `global_drop_on_thread` (spawns a Rust thread that drops
  a global and joins it within the call), one empty class `Box_` with `box_new(v) -> obj` / `box_get(obj) -> i64` through
  `obj_new`/`obj_ptr` (its `drop` and the counter `box_drops()` exist but are first called and asserted in M2-2; the tests of
  this ticket make at most 100 such objects), three constants (`ANSWER = 42`, `NAME = "abifix"`, `BLOB = b"\x00\x01"`),
  `raise_panic_kind` (sets kind 32 by hand; nothing panics). `pyjvm_abifix_sizes` reports the new sizes.
- Tests: `tests/native/ExtAbiProbe.java` (new modes: `ids` sets `ExtAbi.IDS` just below 2^62 and just below a block edge;
  `frames` measures handle-path calls per second for V5), `tests/test_ext_abi.py` (extended), `tests/test_ext_descriptor.py`
  (schema 1 samples, the three grammar additions, the method binding texts from the lane's CPython), twin
  `tests/ext/twins/pyjvm_abifix.py`.
- `JVM_BACKEND.md` is not edited here (M2-R).
Decisions: D1, D2, D3. Not folded: queue 26 (1.3).
Reference behaviour: CPython's semantics for what each round trip prints (`hash`, the six comparisons including
`NotImplemented` fallbacks, `in`, iteration ending, `KeyError` from `getitem`, `dict` order); D1's texts for the rest.
Acceptance (both OSes; three lanes for the Python-level file):
- `tests/test_ext_abi.py`: every new fixture function over a value list, compared with the twin on the lane's CPython; a
  minor-1 library (the M1 `fastmath` jar built from the base commit's fixture, or the fixture with `PYJVM_ABIFIX_MINOR=1`) still
  loads; `stash`/`use_stashed` still raises the stale-handle `SystemError`; `many_handles(1048576)` succeeds and
  `many_handles(1048577)` raises the `MemoryError` of D2, after which `framesOpen() == 0` and the next call works;
  `global_drop_on_thread` leaves `liveGlobals() == 0` and `BAD_GLOBAL_DROPS == 0`; the three constants have CPython's types and
  values; `box_new`/`box_get` round-trip and `obj_ptr` of another object raises `TypeError`.
- Queue 27: a library whose second exception has a misaligned `id_slot` (fixture switch) fails the import and `ExtAbi.OWN`'s
  size is what it was before (probe line); a later good import works and its ids are fresh.
- Queue 28: `test_unreadable_table` still gives its text; a probe mode that makes `build` throw a plain
  `IllegalStateException` after the table was read (a test hook in the probe's package, not in product code paths: a
  package-private `ExtModule.buildHook` that is null in production) shows the import error is **not** the "cannot read the
  module table" text.
- Probe `ids`: with `IDS` set near 2^62 the call sets `SystemError: pyJVM handle numbers are used up` and no handle is
  returned; with `IDS` set so that a frame's second block is not adjacent to its first, every handle of both blocks resolves
  to its own object and a number between the blocks is stale. After 10,000 calls of each function on one thread and 8 threads
  x 5,000 calls: `framesOpen() == 0`, `liveGlobals() == 0`, no `hs_err*`.
- Probe `frames`: the measured handle-path calls per second on both OSes, and the time 2^62 / 64 frames would take, in the
  report (V5).
- `tests/test_ext_descriptor.py` passes (and once with `uv run --no-project --with jsonschema` and
  `PYJVM_REQUIRE_JSONSCHEMA=1`, if `jsonschema` is in uv's cache; else it is listed as not run).
- `tools/native_build.py test`, W-min, K-min, W-ext, K-ext. `tests/test_ext_macros.py` and `tests/test_ext_cli.py` pass with
  no change to their assertions: `rust/pyjvm` links `pyjvm-sys`, so from this ticket on every macro-built table is minor 2
  with zero classes and constants and its extracted descriptor is schema 1 (`private.rs: build` fills the four new fields with
  0 and null; that one edit of `rust/pyjvm` belongs to this ticket). The M1 end-to-end test passes as it is.
Review checklist (silent failures): any new upcall target without `catch (Throwable)` (grep the 32); a table read that trusts
`n_classes`, `n_methods` or a `len` beyond the bounds; the 0.2 tail read from a minor-1 table (reads past a 72-byte struct);
`MODULE_DEF_2` computed by hand instead of one `MemoryLayout`; a handle number issued twice (two frames racing on `IDS`: it
must be `getAndAdd`, never read-then-set); a block walk that accepts a number in the gap between two blocks or past the
frame's count; `handle_drop` making a number reusable; the 2^20 limit counted per block instead of per frame; `global_drop`
without a frame touching `FRAME.get()`; `dict_items`/`seq_handles` buffers allocated outside the frame's arena; `seq_as_i64`
converting through `__int__` or a float; `int_to_le` wrong for -1, 0, 2^63, -2^63, 2^127; `list_from_strs` reading past `data`
with a bad `ends`; ids left in `OWN` on any failure path of `build`; the id written to a slot before the class is complete;
`Unreadable` thrown for a runtime-side failure; the Java and Python signature parsers disagreeing on any of the new forms;
schema 0 descriptors refused; the abifix thread not joined before the call returns.
Depends on: P1. Parallel: M2-0 only.

### M2-2. R1-03: native classes in the runtime
Tier: **opus** (object lifetime across the GC, `Cleaner`, raw pointers, calls from several threads). Carries section 2.
Files and symbols:
- New `runtime/pyjvm315/runtime/ExtClass.java` (`final`, package-private): `interface Body { Object call(Object self, Object[]
  slots); }`; `record Method(String name, int kind, ExtSignature sig, String doc, Body body)`; `interface Dropper { void
  drop(long ptr); }`; `static PyClass define(PyModule module, String name, String doc, List<Method> methods, Dropper drop)`;
  `static PyInstance wrap(PyClass cls, long ptr)`; `static long pointer(Object self, PyClass cls, String who)`; `static long
  live()`; `public static Object construct(Object env, Object args, Object kwargs)`, `public static Object invoke(Object env,
  Object self, Object args, Object kwargs)` and the static/class forms (the Java methods `classAddMethodClosure` names; V4);
  `private static final class Obj`, `private static final class Release implements Runnable` (D4).
- `ExtModule.java`: `build` creates each class through `ExtClass.define` with bodies that make the downcall (handle path:
  inside `ExtAbi.inFrame`, `self` and the arguments as local handles, then the four outcomes of the M1 error rule that
  `ExtAbi.handleCall` applies; direct path: through `ExtDirect`), and the M2-1 "classes need a runtime with ExtClass" line goes
  away. `ExtAbi.obj_new`/`obj_ptr` use `wrap`/`pointer` (`ExtAbi.Raw` is deleted).
- `ExtDirect.java`: `bind` gains an optional leading address parameter (`boolean self`) and an `ADDRESS` out cell for
  constructors; nothing else changes.
- `rust/pyjvm-abifix/src/lib.rs`: a hand-written class `Deck` against `pyjvm-sys` only: constructor `(n:i64=3)`, `__len__`,
  `__getitem__(i:i64)->i64!` (`IndexError`), `__iter__` (returns a second class `DeckIter` made with `obj_new`), `__next__` on
  it, `__repr__`, `push(&mut, v:i64)` on the direct path, `total()` on the handle path, a getter `size`, a setter `size` that
  refuses, a static method `make(n)`, a class method `name()`, `__eq__`, and a process-wide created/dropped counter pair read by
  module functions `deck_made()`, `deck_dropped()`.
- New `tests/native/ExtClassProbe.java` (package `pyjvm315.runtime`): **registers a class from Java test code** (`ExtClass.define`
  with Java lambdas as bodies and a counting `Dropper`), installs it in a module `classprobe`, and runs a Python program.
  `tests/native/ExtAbiProbe.java`: a mode `counters` that runs a program and then prints `framesOpen`, `liveGlobals`,
  `ExtClass.live`, `BAD_GLOBAL_DROPS` and the used heap after a collection (M2-5 and M2-7 use it; they do not edit the probe).
- New `tests/test_ext_class.py`; twin class `Deck` in `tests/ext/twins/pyjvm_abifix.py`; case `tests/ext/cases/cls_deck.py`.
Decisions: D4, D6, D3 (class ids are registered in phase two).
Reference behaviour: the twin Python class on the lane's CPython for everything a Python class also does (`len`, indexing,
`IndexError`'s type, iteration, `repr`, `==`, a missing attribute's `AttributeError` type, the method binding texts); D4's texts
for what only a native type does (sealed, no constructor, the descriptor text).
Acceptance (both OSes; three lanes for the Python-level tests):
- **R1-03's own acceptance**: the Java-registered test class answers `len(x)`, `x[i]`, `for v in x`, `repr(x)` as the program
  expects, with no native library loaded (`PYJVM_NATIVE_TRACE=1` shows none opened).
- `cls_deck.py` passes against the twin through the conformance runner (tree route and jar route).
- Lifetime: 10,000 `Deck` objects made and dropped in a function, then `gc.collect()` and the bounded poll of D6:
  `deck_made() == deck_dropped() == 10000` and `ExtClass.live() == 0`; an object still referenced is not dropped (made 1,
  dropped 0 after three collections); a constructor that fails (`Deck(-1)` raises `ValueError`) leaves both counters equal; an
  `obj_new` that fails leaves the pointer to the caller, who frees it (counter check).
- Reachability: 8 threads each calling `Deck(1000).total()` and `Deck(1000).push(1)` 20,000 times on temporaries (the instance
  is unreachable from Python the moment the call starts) while a ninth thread calls `gc.collect()` in a loop for 20 s: no
  `hs_err*`, counters equal at the end.
- Refusals: subclassing `Deck` raises `TypeError`; `Deck.x = 1` raises; `d.nope = 1` raises `AttributeError`; `pickle.dumps(d)`
  raises `TypeError: cannot pickle 'pyjvm_abifix.Deck' object`; `Deck.push(3, 1)` raises D4's descriptor text.
- `tests/test_import_runtime.py` and the class-load check pass; methodsize; W-min, K-min, W-ext, K-ext;
  `tools/native_build.py test`.
Review checklist (silent failures): the `Release` object reaching the instance, the `Obj`, the `PyClass` or a capturing lambda
(then nothing is ever dropped: read its fields); `drop` called twice (explicit path and Cleaner racing: one
`compareAndSet`); `drop` not called when `wrap` throws; a missing `reachabilityFence` on any body that passes the pointer
(direct, handle, getter, setter, `obj_ptr` callers); the pointer handed out by `obj_ptr` outliving its handle; `pointer()`
checking the class by name or by `cls.name` instead of identity (two modules with a class of one name must not accept each
other: test with `pyjvm_abifix` and `pyjvm_abifix2`); the frame not closed when a method raises; `self` not in the frame's
locals on the handle path (then `slf` is stale); `__hash__ = None` forgotten or applied when `__hash__` exists; a getter's
exception turned into `AttributeError`; the cleaner thread not a daemon (the JVM would not exit); `live()` decremented before
`drop` returns; class finalisation running under `NATIVE_LOCK` anything that can call Python.
Depends on: M2-1. Parallel: M2-3.

### M2-3. Handle path in `pyjvm` and `pyjvm-macros`
Tier: **opus** (proc macros generating `unsafe extern "C"` glue; local and global handle lifetimes encoded in Rust lifetimes).
Carries section 2. Its scope list is D7's: this ticket's items plus the rows `crate_api.md` assigns to M2-3.
Files and symbols:
- `rust/pyjvm/src/`: new `instance.rs` (`Bound<'py, T>` as a handle plus token: `as_any`, `into_any`, `downcast`,
  `downcast_into`, `is_instance_of`, `extract`, `unbind`, `py`, `Clone` through `handle_dup`; `Py<T>`: `bind`, `into_bound`,
  `clone_ref`, `extract`, `Drop` through `global_drop`, `Send + Sync`; `Borrowed` only if `crate_api.md` lists it), new `any.rs`
  (`PyAny` and `PyAnyMethods`: `getattr`, `setattr`, `hasattr`, `call0`, `call1`, `call`, `call_method0`, `call_method1`,
  `is_none`, `is_truthy`, `len`, `hash`, `repr`, `str`, `get_type`, `get_item`, `set_item`, `del_item`, `contains`, `try_iter`,
  `eq`/`ne`/`lt`/`le`/`gt`/`ge`, `rich_compare`, `is`), new `conversion.rs` (`FromPy`, `IntoPy`, the aliases of D7; impls for
  the scalars, `bool`, `String`, `&str` (through a per-call owned copy), `Vec<u8>`, `Option<T>`, `Bound<'py, PyAny>`, `Py<PyAny>`,
  `()`, `i128`, `u128`), `module.rs` (the build-time module moves behind `Bound<'py, PyModule>` as D7 needs it: `Python<'py>`
  carries a pointer to the init-time builder, null inside calls; `add_function`, `add` for constants (`ModuleValue` for the
  seven kinds of D1) and exception types, `add_class` declared here and filled by M2-5), `err.rs` (`PyErr` holding either a
  kind and text or a global handle to an exception object: `PyErr::fetch`, `take`, `restore`, `is_instance_of::<E>`, `value`,
  `matches`, `from_value`; every failing API call returns `Err(PyErr::fetch(py))`), `marker.rs` (`Python<'py>`: `None`,
  `NotImplemented`, `import`, `get_type`, `allow_threads`, `with_gil`), `private.rs` (the handle-path glue helpers: the argument
  array, the out cell, the batch buffers of D1 as safe functions over `&[T]`), `lib.rs` and `prelude` (exports).
- `rust/pyjvm-macros/src/`: `sig.rs` (a non-direct type becomes `obj[<hint>]`; `*args: &Bound<PyTuple>` and `**kwargs:
  Option<&Bound<PyDict>>` in `signature = (...)`; the hint text per type), `lib.rs` (`generate_function` picks the path from the
  types and emits the handle-path entry with flag 1; `py: Python<'_>` as a parameter is not a Python argument; the panic catch
  stays, its target changes in M2-7).
- New fixture `tests/ext/handles/` (`exthandles`): one function per item above, in the smallest form that shows it (`attr`,
  `call_it`, `call_method`, `truth`, `length`, `hash_it`, `repr_it`, `compare`, `first_item`, `keep`/`kept`/`forget` (a `Py<PyAny>`
  in a `static Mutex<Option<..>>`, across calls), `star(*args)`, `star_kw(*args, **kwargs)`, `opt_obj`, `raise_from(exc)`,
  `catch_value_error(callable)`, `big(i128) -> i128`, `with_py(py, x)`, `nested(callable)` (calls Python that calls the
  extension again), constants `VERSION`, `LIMIT`, `RATIO`, `FLAG`, `NOTHING`, `MAGIC`).
- New twin `tests/ext/twins/exthandles.py` (with `_twinconv.py` extended by D8's rows), cases `hnd_any.py`, `hnd_errors.py`,
  `hnd_varargs.py`, `hnd_globals.py`, new compile-fail crates `tests/ext/compile_fail/{bound_static,py_in_static_without_send,
  kwargs_direct}/`, new `tests/test_ext_handles.py`; `rust/pyjvm/tests/glue.rs` extended with a fake `PjApi` for the handle path.
Decisions: D7, D8. `Bound<'py, T>` cannot outlive the call: `'py` is the lifetime of a local of the generated glue (the
`CallScope` of M1), never `'static`; `Py<T>` is the only way to keep an object. The M1 compile errors for `*args` and handle
types go away; every other M1 rejection stays, now naming "pyjvm 0.2".
Reference behaviour: the twin (plain Python with `_twinconv`) on each lane's CPython; D8's texts.
Acceptance (both OSes, three lanes): the four cases pass through the conformance runner (tree and jar); `keep` then `forget`
leaves `liveGlobals() == 0` (probe), and `keep` without `forget` leaves exactly 1; `nested` works to depth 50 and
`framesOpen() == 0` afterwards; a stale use is impossible to write (the three compile-fail crates fail with their messages);
the M1 `fastmath` cases and `tests/test_ext_macros.py` pass unchanged; `cargo test` of the workspace passes
(`tools/native_build.py test`); W-ext, K-ext; `tests/test_licenses.py`.
Review checklist (silent failures): a `Bound` whose lifetime can be inferred `'static` or that implements `Send`; a `Py<T>`
dropped without `global_drop`, or `clone_ref` that copies the handle number instead of making a new global; `PyErr` holding a
local handle past the call; an API status ignored (every `-1`/0 result checked; grep the call sites); an `Err` returned with
no error set, or a pending error left behind an `Ok` (the runtime then raises `SystemError`: the cases must hit neither);
`&str` extracted as a borrow of a runtime buffer and kept past the call; the handle-path glue writing `*out` on the error
path; `*args` glue trusting `nargs`; the init-time builder pointer used inside a call (dangling); `with_gil` usable to smuggle
a token out of the closure; `allow_threads` accepting a closure that holds a `Bound` (it must require `Send`); the macro
choosing the direct path for a type that needs a handle, or the reverse (compare the emitted signature strings with a table in
the test); `unsafe` blocks without a `SAFETY` comment.
Depends on: M2-1, M2-0 (the scope rows). Parallel: M2-2, M2-6, M2-8.

### M2-4. R2-06: typed wrappers, container conversions, batch entries
Tier: **sonnet** (safe wrappers over M2-3's primitives; every name, text and upcall count is given). Carries section 2.
Rule for this ticket: **no new `unsafe`**. If a wrapper cannot be written over `rust/pyjvm/src/private.rs`'s safe helpers, stop
and report (the helper belongs to M2-3's owner).
Files and symbols:
- New `rust/pyjvm/src/types/` (`mod.rs`, `list.rs`, `dict.rs`, `tuple.rs`, `bytes.rs`, `string.rs`, `num.rs`, `set.rs`,
  `typeobj.rs`): `PyList` (`new`, `empty`, `append`, `len`, `is_empty`, `get_item`, `set_item`, `iter`, `to_tuple`), `PyDict`
  (`new`, `set_item`, `get_item` returning `Option`, `contains`, `len`, `is_empty`, `iter`, `keys`, `values`, `items`),
  `PyTuple` (`new`, `empty`, `len`, `get_item`, `iter`), `PyBytes` (`new`, `as_bytes` as an owned-per-call slice), `PyString`
  (`new`, `to_str`, `to_string_lossy`), `PyInt`, `PyFloat`, `PyBool`, `PySet`/`PyFrozenSet` (`new`, `len`, `contains`, `iter`),
  `PyType` (`name`, `qualname`, `is_subclass`), each with its `*Methods` trait in the prelude, as PyO3 names them; plus the rows
  `crate_api.md` assigns here.
- `rust/pyjvm/src/conversion.rs`: `FromPy` and `IntoPy` for `Vec<T>`, `&[T]` (into only), `[T; N]`, `HashMap<K, V>`,
  `BTreeMap<K, V>`, `HashSet<T>`, tuples up to 8, and each wrapper type; the batch paths of D8.
- `rust/pyjvm-macros/src/sig.rs`: the hint text of each container and wrapper type (`list[int]`, `dict[str, float]`,
  `tuple[int, str]`, `bytes`, `set[str]`).
- `tests/ext/handles/src/lib.rs` (new functions `sum_list`, `squares(n) -> Vec<i64>`, `floats(n) -> Vec<f64>`, `words(n) ->
  Vec<String>`, `flags(n) -> Vec<bool>`, `invert(HashMap<String, i64>) -> HashMap<i64, String>`, `pair((i64, String)) ->
  (String, i64)`, `uniq(Vec<String>) -> HashSet<String>`, `build_list_by_hand(n)` (appends one by one), `typed(list: &Bound<
  PyList>, d: &Bound<PyDict>, t: &Bound<PyTuple>, b: &Bound<PyBytes>)`, `walk(d)` (iterates a dict)), the twin, cases
  `hnd_containers.py`, `hnd_wrappers.py`, `hnd_container_errors.py`; `tests/test_ext_handles.py` extended.
Decisions: D8. Iterating a `PyList`, `PyTuple` or `PyDict` takes **one** upcall for the whole container (`seq_handles`,
`dict_items`) and then walks the runtime-owned array; a list changed by Python during the iteration is not seen (documented;
PyO3 checks the length each step).
Reference behaviour: the twin on each lane's CPython; D8's texts; dict and set results compared order-independently where
Python does not fix the order (sets), in insertion order for dicts.
Acceptance (both OSes, three lanes):
- The three cases pass (tree and jar).
- **R2-06's own acceptance**, through `ExtAbi.UPCALLS` read by the `abiprobe` module (the E4 probe mode): `squares(10000)`
  raises the counter by exactly 1; `floats(10000)` by 1; `words(10000)` by 1; `flags(10000)` by 10001; `build_list_by_hand(10000)`
  by 20001 (`list_new`, then an `int_from_i64` and a `list_append` per item: the number the batch entry replaces);
  `sum_list(list(range(10000)))` by 1 (`seq_as_i64`). The exact numbers are asserted.
- A 1,000,000-item `Vec<f64>` result and argument round-trip; `invert` of 10,000 entries; no `hs_err*`; `framesOpen() == 0`.
- `cargo test` of the workspace; W-ext, K-ext; `git grep -n "unsafe" rust/pyjvm/src/types` prints nothing.
Review checklist (silent failures): a wrapper that keeps a runtime-owned buffer past the call (the borrow must be tied to
`'py`); `Vec<u8>` taken from a `list` of ints or a `str` (it accepts bytes-like only, as M1); `Vec<T>` accepting a `str`; a
`HashMap` conversion that loses a key collision silently; tuple length not checked; `dict_get` treating an error (-1) as
missing; `get_item` on a list returning a handle after the list changed; the upcall counts measured on a warm call (the first
call may add class-loading upcalls: count on the second); the twin's container texts copied from the implementation's output.
Depends on: M2-3. Parallel: M2-6, M2-8, M2-9.

### M2-5. R2-05: `#[pyclass]`, `#[pymethods]`, borrow flag, dunder methods
Tier: **opus** (proc macros, the borrow flag, `Send + Sync`, drop glue: memory-unsafe when wrong and invisible in passing
tests). Carries section 2. Scope: this ticket's items plus the rows `crate_api.md` assigns to M2-5.
Files and symbols:
- `rust/pyjvm/src/`: new `pycell.rs` (`PyCell<T>`, `PyRef<'py, T>`, `PyRefMut<'py, T>`, `PyBorrowError`, `PyBorrowMutError`;
  D5), new `pyclass.rs` (`trait PyClass: Send + Sync + 'static` with the class's static record: name, doc, the methods slice,
  the id slot; `Py::new(py, value)`, `Bound::new`, `Bound<T>::borrow`, `borrow_mut`, `try_borrow`, `try_borrow_mut`,
  `Py<T>::borrow`; `FromPy` for `PyRef<T>`, `PyRefMut<T>` and `T: Clone`; `IntoPy` for `T` (allocates and calls `obj_new`; on
  failure frees the box), `basic::CompareOp`), `module.rs` (`add_class::<T>()`), `private.rs` (the drop glue `extern "C" fn
  drop_cell<T>(*mut c_void)` with the panic catch of D6, the method entry helpers).
- `rust/pyjvm-macros/src/`: new `class.rs`: `#[pyclass]` (options `name = "..."`, `module = "..."` (must equal the module the
  class is added to, checked at init), `frozen`; refused with the feature named: `subclass`, `extends`, `unsendable`, `dict`,
  `weakref`, `get_all`/`set_all` and `#[pyo3(get, set)]` on fields unless `crate_api.md` lists them, in which case they are
  implemented), `#[pymethods]` (`#[new]`, `#[getter]`, `#[setter]`, `#[staticmethod]`, `#[classmethod]`, `#[pyjvm(signature =
  ...)]`, `#[pyjvm(name = "...")]`; receivers `&self`, `&mut self`, `slf: PyRef<Self>`, `slf: PyRefMut<Self>`, `slf: &Bound<
  Self>`; the dunder list of D4; `__richcmp__(&self, other, op: CompareOp)` expands to the six comparison methods; a binary
  operator whose `other` fails to extract returns `NotImplemented`); the path of each method by the M1 type rule (direct when
  every parameter and the result are direct-path types and the receiver is `&self` or `&mut self`).
- `tests/ext/fastmath/src/lib.rs`: the plan's `Counter` and the `add_class` line (D10); `tests/test_ext_macros.py`'s text check
  covers the "A class" block too.
- New fixture `tests/ext/classes/` (`extclasses`): `Stack` (handle-path methods holding `Vec<Py<PyAny>>`: `push`, `pop`,
  `__len__`, `__iter__` returning `StackIter`, `__contains__`, `__getitem__`, `__eq__`, `peek` returning `Option`), `Acc`
  (`&mut self` `add`, `__iadd__`, `__add__` returning a new `Acc`, `total` getter, `scale` setter, `#[staticmethod] zero()`,
  `#[classmethod] named(cls, n)`), `Reenter` (`run(&mut self, callback)` calls Python while mutably borrowed; `read(&self)`),
  `Pair` (`#[new]` returning `PyResult<Self>`, `__repr__`, `__hash__`, `__richcmp__`, `swap(&self) -> Pair`), `Ctx`
  (`__enter__`, `__exit__`), `Loud` (its `Drop` increments a static counter; `made()`, `dropped()`; `boom(&mut self)` panics
  while borrowed), `takes(a: PyRef<Acc>, b: &Bound<Stack>)`.
- Twins `tests/ext/twins/extclasses.py` and the `Counter` class in `tests/ext/twins/fastmath.py`; cases `fastmath_counter.py`,
  `cls_stack.py`, `cls_acc.py`, `cls_pair.py`, `cls_ctx.py`, `cls_borrow.py`, `cls_drop.py`; compile-fail crates
  `tests/ext/compile_fail/{pyclass_not_send,pyclass_subclass,two_new,unknown_dunder,self_by_value}/` (the M1 `pyclass`
  compile-fail crate is removed: the feature exists); new `tests/test_ext_pyclass.py`; `rust/pyjvm/tests/glue.rs` extended
  (borrow transitions, drop glue, a panicking method releases its borrow).
Decisions: D4, D5, D6, D9 (the catch; the `PanicException` target is M2-7's).
Reference behaviour: the twin Python classes on each lane's CPython; the plan's "From Python" line `c = fastmath.Counter();
c.incr(); c` printing `Counter(1)`; D5's two `RuntimeError` texts (the twin's `Reenter.run` raises them by hand).
Acceptance (both OSes, three lanes):
- **R2-05's own acceptance**: `fastmath_counter.py` passes against the twin (construction with and without `start`, `incr`
  with and without `by`, by keyword, `value`, `repr`, every binding error of `Counter(...)` and `incr(...)` with the lane's
  CPython texts, `OverflowError` for `incr(2**70)`, assignment to `value` refused); and the **drop counter**: `Loud` made 10,000
  times in a function, then `gc.collect()` and the poll of D6: `made() == dropped() == 10000`, `ExtClass.live() == 0`,
  `liveGlobals() == 0`.
- The other six cases pass (tree and jar). `cls_borrow.py`: `Reenter.run` whose callback calls `read` on the same object
  raises `RuntimeError: Already mutably borrowed`; whose callback calls `run` again raises `RuntimeError: Already borrowed`;
  after either, and after `Loud.boom()`, the object works again (the flag was released).
- Zero upcalls for `Counter.incr`, `Counter.value` and `Counter(5)` (the probe's counter, second call).
- Two threads x 200,000 `Acc.add` calls on one shared object: every call either succeeds or raises `RuntimeError: Already
  borrowed`; the final total equals the number of successes; no `hs_err*`.
- A `Stack` that holds 1,000 Python objects is dropped: `liveGlobals()` returns to its earlier value.
- The five compile-fail crates fail with their messages; `cargo test` of the workspace; W-ext, K-ext; the M1 tests unchanged.
Review checklist (silent failures): a `&mut T` created while another reference exists (every access goes through the flag;
read the generated code for `&self` and `&mut self` on both paths); the flag not released on `?`, on a panic, or when argument
extraction fails after the borrow was taken (extract first, borrow last); `PyRefMut` implementing `Clone` or `Send`; a method
returning a reference into the cell; `IntoPy for T` leaking the box when `obj_new` fails, or freeing it when it succeeded;
`drop_cell` run twice or with a live borrow; the `Send + Sync` assertion missing (compile-fail `pyclass_not_send`); `obj_ptr`
called with another class's id (`takes` with the wrong class must raise `TypeError`, not read the wrong struct); the id slot
read before import wrote it (a class used before `add_class`: `SystemError` naming `add_class`); `module = "..."` that
disagrees accepted; `__richcmp__` and an explicit `__eq__` both present; a classmethod receiving a null class handle; statics
shared across two extension libraries (load `fastmath` and `extclasses` together in one case); the sample text changed to make
it compile; a dunder silently ignored.
Depends on: M2-2, M2-4. Parallel: M2-8, M2-9.

### M2-6. R1-04: `__doc__`, `__text_signature__`, `__module__`; `.pyi` stubs
Tier: **sonnet** (attribute strings and a text generator; CPython's own `inspect` is the oracle). Carries section 2.
Files and symbols:
- `runtime/pyjvm315/runtime/ExtSignature.java`: `String textSignature(String first)` (`first` is `$module`, `$self`, `$cls`
  or `$type`): CPython's Argument Clinic form, for example `($module, /, a, b)`, `($module, /, xs, *, strict=False)`, `($self,
  /, by=1)`; defaults in Python `repr` form; `*args`/`**kwargs` as written.
- `ExtModule.java` (`build`): each function gets `nf.attrs` entries `__doc__` (the descriptor's doc or None) and
  `__text_signature__`; the module gets `__doc__`. `ExtClass.java`: each method's `PyFunction.attrs` gets the same two; the
  class gets `__doc__` (the class doc, with the constructor's text signature as CPython shows it for a type:
  `__text_signature__` on the class from the constructor), `__module__`, `__qualname__`; a property's `__doc__`.
- New `pyjvm315/ext/stubs.py`: `text_signature(sig, first)` (the Python twin of the Java method; the two are compared on every
  sample), `stub_source(descriptor) -> str` (one `.pyi` per module: `def` lines with annotations from the D4 types (`int`,
  `float`, `bool`, `str`, `bytes`, `list[int]`, `X | None`, the `obj[...]` hint or `typing.Any`), classes with methods,
  `@staticmethod`, `@classmethod`, `@property`, exception classes with their base, constants, docstrings).
- `pyjvm315/ext/layout.py`: `write_jar` and `write_layout` add `META-INF/pyjvm/stubs/<module>.pyi` (never on an import path).
- `pyjvm315/ext/cli.py`: subcommand `stubs <jar|layout dir|descriptor.json> [-o DIR]` (one registration block; M2-8 edits the
  same file afterwards, serially).
- Tests: new `tests/test_ext_stubs.py`; cases `tests/ext/cases/fastmath_attrs.py`, `cls_attrs.py`.
Decisions:
- The text signature marks parameters positional-or-keyword unless the signature has `/`; `$module`-style first names follow
  CPython's convention (measured: `operator.add.__text_signature__ == '($module, a, b, /)'`).
- The oracle for the attributes is the twin: `f.__doc__` equal; `f.__module__` equal (the twin module has the same name);
  `f.__name__`, `f.__qualname__` equal; `str(inspect.signature(f))` equal to `str(inspect.signature(twin_f))` (so the twin's
  defaults and kinds are what the text signature must reproduce). `__text_signature__` itself is checked two ways: it equals
  the string this ticket's Python twin computes, and the lane's CPython parses it (`inspect._signature_fromstr(inspect.Signature,
  len, text)` in a child interpreter; a private helper that exists on 3.13, 3.14 and 3.15, checked by the test first) into a
  signature whose string equals the twin function's.
- **`inspect.signature` does not work for any `NativeFunction` today** (0.1, probe 1). Step 1 of this ticket is a ten-line
  probe that finds where `isinstance(f, types.BuiltinFunctionType)` is decided. If the fix is in a file M2 owns, it is made
  here. If it is in `PyRuntime.java` or another core file (expected), the implementer **stops and reports the exact line**;
  the lead decides with Q1c who makes it (Q9). Until then the `inspect.signature` rows of the cases are the only ones allowed
  to be marked expected-different, in a list the test prints; the attribute rows must pass.
- Stubs are checked without downloads: each `.pyi` is parsed with `ast.parse`, every name it defines matches the descriptor,
  and for every function `inspect.signature` of the **stub's own `def`** (the stub is executed in a scratch namespace on the
  lane's CPython, with `...` bodies) equals the twin's signature with the annotations stripped. Pyright runs only if the owner
  approves it (Q4): `PYJVM_REQUIRE_PYRIGHT=1` then makes its absence a failure in M2-R.
Reference behaviour: the lane's CPython `inspect` and the twins. `help()` is not asserted (0.1, probe 2).
Acceptance (both OSes, three lanes): `tests/test_ext_stubs.py` passes: the two cases through the conformance runner; Java and
Python text signatures equal on every function and method of `pyjvm_abifix`, `fastmath`, `exthandles` (as far as M2-3/M2-4
have landed; the test reads whatever descriptors exist); every generated stub passes the three checks; `pyjvm-ext stubs` on a
jar writes the same bytes as the jar holds; `write_jar` twice gives identical bytes; W-min, K-min, W-ext, K-ext.
Review checklist: a default rendered in Rust or JSON form instead of Python's (`false` for `False`, `1e400`); a `str` default
with quotes or backslashes; keyword-only and positional-only markers lost; `$self` on a static method; a stub that names a
type the hint did not give; a docstring with triple quotes or a backslash breaking the stub; `__doc__` of a function with no
doc being `''` instead of None; the stub entry visible to the jar importer; the expected-different list covering anything but
the `inspect.signature` rows; a text typed in the test instead of computed by the lane's CPython.
Depends on: M2-2. Parallel: M2-3, M2-4.

### M2-7. R2-07: `PanicException`, thread stress, handle-table exhaustion
Tier: **opus** (unwinding across FFI and concurrency; a mistake aborts the JVM or shows once in a thousand runs). Carries
section 2.
Files and symbols:
- `rust/pyjvm/src/`: new `panic.rs` (`PanicException`, a `PyTypeInfo` of kind 32 that cannot be a `create_exception!` base),
  `private.rs` (`panicked(function, payload)` sets kind 32 with the payload text; every glue kind uses it: function, method,
  constructor, getter, setter; module init keeps its `SystemError: initialization of <m> panicked`; `drop_cell` as D6).
- `rust/pyjvm-macros/src/lib.rs`, `class.rs`: the catch passes the payload.
- (The `panic = "abort"` warning of D9 is in `pyjvm315/ext/build.py`, a tool-lane file: M2-8 writes it.)
- New fixture `tests/ext/stress/` (`extstress`; **not** a workspace member, no `panic = "abort"`): `boom(msg)`, `boom_payload()`
  (a non-string payload), `Bomb` (a class whose method, constructor and getter panic on request), `churn(n)` (makes and drops n
  handles), `hold(n)` (makes n handles and keeps them until it returns), `Cell_` (a class with `&mut self` and `&self`
  methods), `callback_storm(f, n)`, `spawn_and_touch()` (a Rust thread that tries the API and reports the error text it gets).
- Twin `tests/ext/twins/extstress.py`, cases `stress_panic.py`, `stress_limits.py`; new `tests/test_ext_stress.py` (it uses
  M2-2's probe mode `counters`); `tests/test_ext_macros.py` and `rust/pyjvm/tests/glue.rs` (the M1 `SystemError ... panicked`
  expectations change to kind 32).
Decisions: D9, D2, D6. The stress run is one JVM with `-Xmx512m`, 8 Python threads for 60 s, each looping over direct calls,
handle calls, class construction and methods on its own and on two shared objects, exceptions, `churn`, a panic every 1,000th
iteration, and `gc.collect()` on one thread every second. The test's `timeout=` is 240 s (normal about 75 s); it is one test,
run once per lane and OS, never beside another stress run (1.4).
Reference behaviour: `except Exception` does not catch a panic and `except BaseException` does; `type(e).__name__ ==
'PanicException'`, `type(e).__module__ == 'pyjvm_runtime'`, `type(e).__mro__[1] is BaseException`, `str(e)` is the message.
Acceptance (both OSes, three lanes):
- **R2-07's own acceptance**: `boom("x")` raises `PanicException` with text `x`; `boom_payload()` raises it with `panic from
  Rust code`; a panicking method, constructor and getter each raise it and leave the object usable (or, for the constructor,
  no object and equal made/dropped counters); the process is alive afterwards and the next call works.
- The 60 s stress ends with exit status 0, no `hs_err*`, `framesOpen() == 0`, `liveGlobals() == 0`, `BAD_GLOBAL_DROPS == 0`,
  and after the poll of D6 `ExtClass.live() == 0` with made == dropped; the count of `RuntimeError: Already borrowed` plus
  successes on the shared objects equals the calls made; the JVM heap after a final `gc.collect()` is under 256 MiB
  (`Runtime.totalMemory() - freeMemory()` printed by the probe).
- Handle-table exhaustion: `hold(1048576)` returns; `hold(1048577)` raises D2's `MemoryError`; `churn(5_000_000)` in batches of
  1,000 per call works (numbers are consumed, nothing is held); after each, `framesOpen() == 0`.
- `spawn_and_touch()` returns `pyJVM extension API called outside an extension call` (the thread got an error, not a crash).
- The abort under `panic = "abort"` is **not** tested (it would end the test's JVM); M2-8's warning is the only cover.
- `cargo test` of the workspace; W-ext, K-ext.
Review checklist (silent failures): a glue path without `catch_unwind` (grep every `extern "C"` the macros emit, `drop_cell`
and `free_buf` included); a panic while a `PyRefMut` is alive leaving the flag set; a panic payload dropped inside the catch
panicking again (a payload whose `Drop` panics: abort; documented, not tested); the stress test passing because threads did
not overlap (it asserts that at least one `Already borrowed` occurred, or reports that none did and fails); counters read
before the cleaner finished (the poll is bounded and the final numbers exact); the 60 s run without `timeout=`; a child left
running when the test fails; the heap number taken before the collection; `hold` allocating beyond the limit before the error.
Depends on: M2-5. Parallel: M2-9.

### M2-8. R3-02: cross targets, `merge`, the scaffolded CI file; queue item 29
Tier: **sonnet** (command-line work over tested functions; the platform rule D11 is given). Carries section 2.
Files and symbols:
- `pyjvm315/ext/build.py`: `TRIPLES` (tag to Rust target: `linux-x86_64` `x86_64-unknown-linux-gnu`, `linux-aarch64`
  `aarch64-unknown-linux-gnu`, `macos-aarch64` `aarch64-apple-darwin`, `windows-x86_64` `x86_64-pc-windows-msvc` on a Windows
  host and `x86_64-pc-windows-gnu` elsewhere); `cargo_command(..., target: str | None)` (`--target <triple>`; for a tag that is
  not the host's it uses `cargo zigbuild` when `cargo-zigbuild` is found, else raises `CargoBuildError("building <tag> on
  <host> needs cargo-zigbuild and the Rust target <triple> (rustup target add <triple>); or build on that platform and use
  pyjvm-ext merge")`); `cargo_build(..., target=None)`; the installed-target check reads `rustc --print target-libdir --target
  <triple>` (no network). Also here: D9's warning, one line on stderr when the project's `Cargo.toml` (read with `tomllib`) sets
  `panic = "abort"` in the profile being built (`pyjvm-ext: warning: panic = "abort": a panic in this extension ends the
  process instead of raising PanicException`); tested by a crate copy with that profile, which is built and never called.
- `pyjvm315/ext/cli.py`: `build --target TAG` (repeatable; default the host's; the host's tag must be among them, because the
  descriptor is read from the host's library, else `pyjvm-ext: error: --target must include <host tag>: the descriptor is read
  from this host's library`); new `merge JAR... -o JAR`; `run_tree` and `main` fixed for queue item 29; the old "cross targets
  arrive with R3-02" refusal goes away.
- `pyjvm315/ext/layout.py`: `read_jar(path) -> (descriptor, {tag: bytes}, stubs)`; `merge(jars) -> ...`; `write_jar` accepts
  several libraries (it already takes a mapping) and stays deterministic.
- New `pyjvm315/ext/binfmt.py`: `identify(data: bytes) -> (format, machine)` for ELF (`e_machine`), PE (`Machine`) and Mach-O
  (`cputype`), and `tag_matches(tag, data)`; `has_symbol(data, name)` as a byte search for the NUL-terminated symbol name
  (documented as a presence check, not a proof of export).
- `pyjvm315/ext/scaffold.py`: `files()` adds `.github/workflows/pyjvm-ext.yml` **to the new project** (R12): a four-runner
  matrix (`ubuntu-24.04`, `ubuntu-24.04-arm`, `macos-latest`, `windows-latest`), each running `pyjvm-ext build --release` and
  `pyjvm-ext test` and uploading its jar, and a last job running `pyjvm-ext merge`; two variables at the top, `PYJVM_REPOSITORY`
  and `PYJVM_REF`, that the user fills in (the tool is not installable from an index yet); every job has `timeout-minutes`.
- `README.md` ("Native extensions (preview)": `--target`, `merge`, the CI file and that it has never run).
- Tests: `tests/test_ext_cli.py` (extended), new `tests/test_ext_cross.py`.
Decisions:
- D11. A foreign library is never loaded on the host: `build` checks it with `binfmt` (format and machine match the tag, the
  init symbol's name is present) and the jar's descriptor is the host's. The real check is the runtime's own table comparison
  at import on that platform.
- `merge`: every input must hold the same descriptor except for `libraries` (compared after removing that key; a difference
  is an error that names the first differing path) and the same stub bytes; a tag present twice must have identical bytes; the
  output is written to a temporary name and renamed.
- Queue item 29: during cleanup (`_kill_tree`, the reap) the termination handlers are replaced by ones that record the signal
  and do not raise; the reap runs in a `finally` that catches `BaseException` only to finish the wait (at most 30 s) and then
  re-raises the first exception; the recorded signal is acted on after cleanup. `main()` still returns 130 for Ctrl+C from the
  command line; a new `run(argv)` that raises `KeyboardInterrupt` to callers is **not** added (the queue note is recorded as
  "by design" in `README.md`).
Reference behaviour: `NATIVE_EXTENSIONS_PLAN.md`, "Build tooling and packaging" (cross-compilation paragraph).
Acceptance:
- Both OSes, 3.15 (the CLI tests need one lane; the merged-jar test three): `build --target <host tag>` equals `build`;
  `build --target linux-aarch64` without the toolchain exits 2 with the message above and leaves no jar; `--target` without
  the host's tag exits 2; `merge` of a real host jar with a jar whose library is a fixture file for each other tag (minimal
  valid ELF-aarch64, Mach-O-arm64 and PE-x86_64 headers written by the test, 64 bytes each, never executed) gives one jar with
  four `libraries` entries that validates, and that jar **imports and passes `fastmath_basic.py` on this host**; `merge` with
  differing descriptors, with a clashing tag, and with a library whose format does not match its tag each exit 2 with their
  message; `merge` twice gives identical bytes.
- **The two-platform jar** (`tests/test_ext_cross.py::test_merged_jar_runs_here`, both OSes, three lanes): the test reads
  `PYJVM_M2_MERGED_JAR`; it skips when unset, and fails when unset with `PYJVM_REQUIRE_MERGED_JAR=1`. The lead's script
  `work/q2m2/merged_jar.ps1` (written by this ticket: build `fastmath` on Windows, build it in WSL through a script file, `merge`
  both into `E:\pyjvm-work\q2m2\merged\fastmath-0.1.0.jar`, every step with a timeout and the run lock) produces the jar; then
  the test, run on Windows and in WSL against that **same file** (`/mnt/e/...`), passes the `fastmath` cases, and
  `PYJVM_NATIVE_TRACE=1` shows the library extracted from the jar on each OS.
- If P3 was done (Q2): `build --target linux-x86_64 --target linux-aarch64 --target macos-aarch64` in WSL produces a jar whose
  three libraries pass `binfmt`; merged with the Windows jar it has four; the report says which two were never loaded. If P3
  was not done, the report says so and nothing is claimed.
- The scaffolded workflow file: the test checks it is written by `new`, parses as YAML **only if** `yaml` is importable (else
  a structural text check: four matrix entries, a `timeout-minutes` in every job, the two variables), and that it names no
  repository of this project. It is listed as never run (V10).
- Queue 29: `tests/test_ext_cli.py::test_a_second_signal_during_cleanup_still_reaps` (a fake `cargo` that ignores the first
  termination for 3 s; two signals 0.5 s apart to the CLI, which is the test's own child; the fake's pid is gone within 15 s and
  the CLI's exit status is 128 + the first signal). Windows: Ctrl+Break twice.
- W-ext, K-ext.
Review checklist: a foreign library loaded or executed on the host (never); a jar left behind by a failed multi-target build;
`merge` silently preferring one of two different libraries; the merged descriptor's `libraries` paths not matching the entries;
a cross build falling back to the host target when the toolchain is missing; `--offline` dropped for the cross build; the
workflow template containing this repository's name, a token, or an action without a pinned major version; signals sent to
anything but the test's own child (R8: no process group, no negative pid); the cleanup handler swallowing the signal for good;
the merged-jar test passing by skipping in M2-R (the require variable).
Depends on: M2-6 (`cli.py`, `layout.py`). Parallel: M2-3, M2-4, M2-5.

### M2-9. R3-03: `pyjvm-ext check`; the guides
Tier: **sonnet** (a validator over existing readers, and documents whose code blocks a test runs). Carries section 2.
Files and symbols:
- New `pyjvm315/ext/check.py`: `check(jar, *, require_all=False) -> list[Finding]` (`Finding(level, code, text)`);
  `pyjvm315/ext/cli.py`: `check JAR [--require-all-targets]` (exit 0 with no error finding, 1 with one, 2 on a tool error).
  Checks, in order: the jar opens and has exactly one descriptor per module; the descriptor validates (schema 0 or 1,
  `descriptor.validate`; with `jsonschema` importable also against the schema file); `kind` is `pyjvm` (another kind: error
  `C-API modules are track C of the native-extensions plan and cannot be checked yet`); the ABI is one this checkout's runtime
  loads; every `libraries` entry exists in the jar and passes `binfmt.tag_matches` and `has_symbol` for
  `pyjvm_ext_init_<module>`; the **host's** library is loaded by `extract` (a child process, 60 s) and its table equals the
  descriptor (functions, classes, methods, constants, exceptions); tags of the four that are missing are warnings, or errors
  with `--require-all-targets`; libraries of other tags are reported as `not loaded on this host`; the stub entry, if present,
  equals `stub_source(descriptor)`; no entry other than the manifest, descriptors, libraries and stubs.
- New `docs/extensions/first-extension.md` and `docs/extensions/porting-from-pyo3.md` (the first documents under `docs/`;
  the ticket R3-03 asks for them). `README.md` links both. The third guide of the ticket, "Running an existing C extension",
  is **not written** (no shim before M3; Q6): `docs/extensions/README.md` says so in one line.
  - First extension: from an empty directory to a passing `pyjvm-ext test` and a jar used by a compiled program; a function, a
    class, an exception; each step a fenced block with a first-line marker comment (`# file: src/lib.rs`, `# run`), so the test
    can replay them.
  - Porting from PyO3: the three rename rules (dependency, `use`, attribute namespace) as the same patterns M2-10's script
    uses; a table "PyO3 item -> pyjvm" generated from `work/q2m2/crate_api.md`'s vocabulary plus D7; the differences that are
    not renames, each with what to do: the token (`with_gil`, `allow_threads`), `Drop` on the cleaner thread (D6), borrow
    errors under threads (D5), `subclass`/`extends`, buffers, `ffi`, `panic = "abort"`, cycles through `Py<T>` (D6), iteration
    snapshots (M2-4), platforms that were never run (D11).
- Tests: new `tests/test_ext_check.py`, new `tests/test_ext_guides.py`.
Decisions: the guides claim only what a test shows; every code block of the first guide is executed by `tests/test_ext_guides.py`
in a temporary directory outside the tree, in order, with timeouts; the porting guide's rename patterns are imported from one
module (`pyjvm315/ext/port.py`, written here: `RULES`, `rewrite(text, kind) -> (text, counts)`), which M2-10 uses unchanged.
Reference behaviour: `NATIVE_EXTENSIONS_PLAN.md`, the `pyjvm-ext check` row.
Acceptance (both OSes; 3.15, the guide replay on three lanes): `tests/test_ext_check.py`: a good jar has no error finding; one
bad jar per check above gives exactly its finding (a truncated descriptor, a missing library entry, an ELF under the
`windows-x86_64` tag, a library without the init symbol, a descriptor edited to disagree with the host library, a stray
entry, a wrong stub, a missing tag with and without `--require-all-targets`); `tests/test_ext_guides.py` replays the first
guide to a passing `pyjvm-ext test` and a running program, and applies `port.rewrite` to three small PyO3-style sources kept
in the test (written for the test, not copied from a crate), which then build with `cargo_build` and pass their cases;
**R3-03's own acceptance** ("a new contributor follows the guide to a passing test without help"): besides the replay, a fresh
Haiku agent given only `docs/extensions/first-extension.md`, the README section and an empty directory reaches a passing
`pyjvm-ext test`; its transcript goes to `work/q2m2/guide_cold_read.md` and every question it had to guess becomes a fix in
the guide. W-ext, K-ext.
Review checklist: a guide step the test skips; a command in the guide that differs from the one the test ran; `check`
reporting success for a jar whose host library it did not load; a finding downgraded to a warning to make a test pass; the
rename rules rewriting inside string literals or comments in a way that changes behaviour (the three samples include both);
the porting table listing an item that does not exist in `rust/pyjvm` (each row is compiled by the test).
Depends on: M2-8, M2-5. Parallel: M2-7.

### M2-10. The port: the chosen crate, its tests, one jar
Tier: **sonnet** (applies fixed rewrite rules, runs fixed commands, reports; every gap goes back to the ticket that owns the
missing item at that ticket's tier). Carries section 2.
Files and symbols:
- New `tests/ext/ported/<crate>/port.toml` (the rewrite rule kinds allowed, and the counts expected per file), new
  `tests/ext/ported/<crate>/EXTRA_CHANGES.md` (every change that is not one of the three kinds, with file, line, reason; empty
  body if none), new `tests/ext/ported/<crate>/pyjvm-ext.toml`, new `tests/ext/ported/<crate>/run_tests.py` only if
  `crate_api.md` section 4 says the upstream tests are not runnable as scripts (it imports each upstream test module and calls
  its `test_*` functions; it adds no assertion of its own), new `tests/test_ext_ported.py`, new `work/q2m2/merged_port.ps1`.
Decisions:
- The port is **computed, not kept**: the test copies `upstream/` to a temporary directory outside the tree and applies
  `pyjvm315.ext.port.rewrite`: (1) the `pyo3` dependency line of `Cargo.toml` becomes `pyjvm = "0.1"` (its features dropped);
  (2) `use pyo3::` becomes `use pyjvm::` and `pyo3::` paths become `pyjvm::`; (3) `#[pyo3(` becomes `#[pyjvm(`. Any further
  edit is a patch hunk listed in `EXTRA_CHANGES.md` and applied by the test from that file; **each one counts against the exit
  criterion and is named in the status line**.
- The crate's tests run **unmodified** from the copied `upstream/` test files, on pyJVM, through `pyjvm-ext test` (or
  `run_tests.py`), one file at a time, each with a timeout (300 s unless upstream's own run is known to be longer).
- A failing upstream test is reported with its text; it is never deselected. If it fails for a pyJVM runtime gap outside the
  extension (for example a `str` hash value the test pins), it is listed under "runtime gaps" with the reason, and the exit
  criterion is reported as "N of M tests".
Reference behaviour: the crate's own tests.
Acceptance (both OSes, three lanes):
- `tests/test_ext_ported.py`: the rewritten crate builds offline with `cargo_build` (release) on both OSes; the rewrite counts
  equal `port.toml`; `EXTRA_CHANGES.md` is applied exactly (a hunk that does not apply fails the test); `pyjvm-ext check` has
  no error finding; every upstream test file passes on pyJVM (or the list above).
- **The M2 exit criterion**, by `work/q2m2/merged_port.ps1` (as M2-8's script: Windows build, WSL build, `merge`) and
  `tests/test_ext_ported.py::test_m2_end_to_end` with `PYJVM_M2_PORT_JAR` set to the merged jar: a program compiled with
  `pyjvm315 ... --ext-path <jar>` imports the module from the jar and the crate's tests pass from that same file on Windows
  and on Linux. The report quotes the exit row and states, in these words or narrower: how many changes outside the three
  kinds were needed; how many of the crate's tests pass; which platforms the jar holds; which of them were run.
- W-ext, K-ext.
Review checklist: the upstream directory unchanged (`tests/test_ext_ported_intake.py` still passes); a change hidden in the
rewrite rules beyond the three kinds (read `port.py`'s diff since M2-9); a test file skipped or edited; the jar tested being
the merged one, not a host-only one (the trace line names the jar); the runtime gaps list containing anything that is the
extension's fault; no claim of four platforms unless four libraries are in the jar and the two unrun ones are named.
Depends on: M2-7, M2-9. Parallel: none.

### M2-R. Documents, queue marks, full gates, pull request
Tier: **sonnet** for the documents; a Haiku agent runs the gate scripts; the lead opens the pull request. Carries section 2.
Owns: `JVM_BACKEND.md` (the section "Extension modules (M1)" becomes "Extension modules": ABI 0.2 in user terms, classes,
the dunder list, borrow errors, `Drop` and the cleaner thread, handle limits and D2's measured lifetime, `PanicException`,
attributes and stubs, `--target`, `merge`, `check`, the environment variables, what M2 leaves out), `NATIVE_EXTENSIONS_PLAN.md`
(an "M2 status" paragraph in the form of "M1 status": one line per ticket R1-03, R1-04, R2-05, R2-06, R2-07, R3-02, R3-03 and
M2, each with what deviates: `Python<'py>`, `FromPyObject` aliases, texts of D8, no `help()` on Windows, the third guide, the
platforms actually run, no CI, no ASan), `ROADMAP.md` (the M2 row), `README.md` (checked against M2-8 and M2-9),
`work/queue.md` (Q2 item 3 marked with the date and the pull request; items 24, 27, 28, 29 marked done with the ticket; item 26
left open with a pointer here; new items for every gap the tickets found), this file's section 5, `work/q2_plan.md` section 9
(one row per M2 ticket). `STDLIB_STATUS.md` is **not** regenerated (no stdlib module changed status).
Gates, on the branch head with every ticket merged, each OS under the exclusive lock (R2), every step with its limit:
1. methodsize (0 over 8000).
2. The whole pytest suite with `PYJVM_REQUIRE_CTYPES_TEST=1`, `PYJVM_REQUIRE_RUST=1`, `PYJVM_REQUIRE_MERGED_JAR=1` and both jar
   variables set, `--timeout 600`: Windows normal 34 min, limit 100 min; Linux normal 42 min, limit 126 min (the G2-R times
   plus the new files; P1 and the tickets' own runs give the new normal first).
3. Conformance 315, 314, 313 with `compare.py` (0 problems outside R13).
4. The 3000-case probe with the committed baseline (floor 2918).
5. W-min, K-min (with `test_selfhost` and `test_exec_backend`); the strict lane on Linux (808 lines, 0 fail).
6. W-ext and K-ext on three lanes; `tests/test_ext_descriptor.py` once with `jsonschema` (if cached; else listed as not run);
   `tools/native_build.py test` on both OSes.
7. Benchmarks against main `0e61aa3` (`benchmarks/run.py`, ABBA, 3 runs per side) and start-up of `print('hi')` (10 runs,
   median): no M2 code is on those paths, so any change over 1.05 or 2 ms is a finding.
Acceptance: every gate's totals and every failure are named in the HANDOFF note, each failure either in R13 or explained; the
M2 exit row is quoted with the test that proves each clause and with what does not hold; what was not run is listed
(`linux-aarch64`, `macos-aarch64`, CI, ASan, pyright unless approved, the scaffolded workflow); the pull request text lists
the owner questions still open.
Review checklist: no document says "four platforms" for libraries that never ran, "PyO3 parity" without the list of what is
absent, or "done" for a deferred piece; queue marks carry the pull request number; nothing under `.github/workflows` changed;
the merged jars and every build output stayed under `E:\pyjvm-work`; HANDOFF only grew.
Depends on: all. Parallel: none.

## 5. Status

| Ticket | Tier | State | Result |
| --- | --- | --- | --- |
| P1-P4 | lead | not started | |
| M2-0 | sonnet | waits for Q1 | |
| M2-1 | opus | not started | |
| M2-2 | opus | not started | |
| M2-3 | opus | not started (scope rows wait for M2-0) | |
| M2-4 | sonnet | not started | |
| M2-5 | opus | not started | |
| M2-6 | sonnet | not started | |
| M2-7 | opus | not started | |
| M2-8 | sonnet | not started (cross part waits for Q2) | |
| M2-9 | sonnet | not started | |
| M2-10 | sonnet | not started | |
| M2-R | sonnet | not started | |

### Gaps found during M2 tickets (for M2-R to log in `work/queue.md`)
- (from planning) `isinstance(f, types.BuiltinFunctionType)` is False for a `NativeFunction`, so `inspect.signature` raises for
  every native function that has `__text_signature__` (measured, Windows 3.15).
- (from planning) `pydoc` cannot be imported on Windows 3.15 (`_sysconfig`), so `help()` fails there.

## 6. Risks

- **The crate is unknown until it is read** (V1). M2-0's stop rules can end the default choice after the download; the second
  option then needs a new answer and, for `jellyfish`, vendored dependencies. M2-1 and M2-2 do not depend on the choice and
  proceed meanwhile.
- **"Only dependency, `use` and attribute-name changes" may not hold.** Real PyO3 code uses the GIL token, and D7's shims are
  what keeps that a rename. Anything else lands in `EXTRA_CHANGES.md` and in the status line; the plan does not promise zero.
- **Scope of "PyO3 parity".** PyO3's surface is large; M2 builds the plan's lists plus what one crate uses. A second crate
  will find gaps. The status line says "the items listed", not "parity".
- **An exception escaping an upcall, a wrong struct offset, or a use after drop ends the JVM** with an `hs_err` file, not a
  test failure. M2-1 doubles the API table; M2-2 adds the first native pointers owned by Java objects. Opus tier, the size
  checks through the fixture, the reachability rule (R14) and "a crash is a finding, never retried away".
- **Drops are asynchronous** (D6). A test that asserts too early is flaky; one that waits without an exact final number hides
  a leak. Both are in checklist item 6.
- **The borrow flag under real threads** turns races into `RuntimeError`s that a twin cannot predict. Stress acceptance counts
  them instead of comparing texts line by line.
- **The handle-number scheme (D2) is new code on every handle-path call.** A mistake in the block walk is a wrong object, the
  exact failure it is meant to remove. Its probe modes set the counter by hand to reach the edges.
- **`inspect.signature` needs a core-runtime fix** in a file Q1c also edits (Q9). Without it R1-04's attributes exist but the
  standard way to read them fails.
- **Two of four platforms cannot be run, and the other toolchains are a download** (Q2). The honest result is "one jar, two
  platforms run" plus, at most, two libraries checked by file format.
- **The scaffolded CI file and the cross path cannot be exercised** (V7, V10); they ship as untested text and an untested code
  path unless P3 is approved.
- **No AddressSanitizer** (no nightly). The Rust glue is checked by `glue.rs` with a fake table, by the stress run and by
  review only.
- **Q1c in the other slot.** Shared files are listed in 1.4; the real coupling is behavioural (`IoUtil.bytesLike`, class
  internals) and timing (stress runs, exclusive gates). A Q1c merge of `compiler.py` invalidates every build cache.
- **Rebuild cost.** Three tickets change runtime `.java` files; each costs a runtime build per lane and OS before its gates.
- **Figures from memory** (V1, V2): the API of `rbloom`, PyO3's error texts, the sizes of the cross toolchains.

## 7. Questions for the owner

1. **Which crate?** Options (metadata measured; the fit is unverified, V1):
   - (a) **`rbloom` 1.6.0**, a Bloom filter with the `set` API: MIT, sdist 17,003 bytes, repository 97 KB, published as `abi3`
     wheels (so the same crate can later serve M4's `abi3` cross-check). From memory: one `#[pyclass]` with dunder methods,
     `*args`, a Python callback, `PyBytes`, file I/O, a top-level native module, no Rust dependency besides `pyo3`. It exercises
     classes, the handle path and containers, which is what M2 builds.
   - (b) **`jellyfish` 1.3.0**, string distances and phonetic codes: MIT, sdist 362,154 bytes. Functions over strings, mostly on
     the direct path; no class. From memory it is a Python package around a private native module (dotted name: outside M2)
     and has three or more Rust dependencies to vendor, and its tests use pytest with data files.
   - (c) **`base2048` 0.1.3**, a binary-to-text codec: MIT, sdist 91,401 bytes. Two functions and an exception: the smallest
     proof, and none for classes. From memory it uses an old PyO3 API (`&PyModule`), which pyjvm does not mirror.
   **Recommended: (a).** Approving it approves exactly the two downloads of P2 (the tag archive from GitHub and the sdist from
   PyPI) and nothing else; a Rust dependency found there comes back as a second question.
2. **"One jar for four platforms".** Here only `windows-x86_64` and `linux-x86_64` can be built and run. Options: (a) ship the
   jar with those two, both run; `linux-aarch64` and `macos-aarch64` deferred until CI or a machine exists; (b) also approve P3
   (two `rust-std` targets through rustup, a zig tarball, `cargo install cargo-zigbuild`), cross-build the other two in WSL and
   put them in the jar **unrun**, checked by file format only (and the macOS link may not work without an Apple SDK, V7).
   **Recommended: (a)**, with the M2 status line saying "two of four platforms; the cross path and the CI file are untested".
3. **Commit the crate's upstream files** (unchanged, MIT, about 100 KB at most, with a `THIRD_PARTY_LICENSES` entry) under
   `tests/ext/ported/` so the port test runs offline? **Recommended: yes.** The alternative is a test that needs the lead's
   download directory and skips elsewhere.
4. **Pyright for the stubs** (the plan's acceptance says "stubs pass Pyright"). It is a download (`uv run --with pyright`,
   which fetches a Node runtime on first use). **Recommended: no for now**; M2-6 checks stubs with `ast` and `inspect` on the
   lane's CPython, and the status line says Pyright was not run.
5. **`Python::with_gil` and `py.allow_threads` as pass-through shims** (D7), although the plan's porting text says such code
   "needs real changes". Without them almost no published crate ports by renames alone. **Recommended: provide them.**
6. **The guide "Running an existing C extension"** (part of R3-03's wording) cannot be written truthfully before the shim
   exists. **Recommended: defer it to M3/M4** and record the deviation.
7. **AddressSanitizer** on the Rust side (the plan's testing section) needs a nightly toolchain in WSL (a download).
   **Recommended: not in M2**; listed as not run.
8. **Queue item 26** (`NATIVE_LOCK` held for the whole extension load) is left as it is (1.3). **Recommended: agree**; it
   becomes worth doing when a load can run Python (R1-05, per-module state).
9. **The `isinstance(f, types.BuiltinFunctionType)` fix** that `inspect.signature` needs is expected to be in `PyRuntime.java`,
   which Q1c is editing. Who makes it? **Recommended: Q1c**, as a small added item (it is a builtin-type gap, their area);
   M2-6 then only removes its expected-different list. If Q1c cannot, M2-6 makes the one-line change in a quiet window the
   lead names.
10. **Slots.** M2 in slot A and Q1c in slot B, M2's tickets serial in the order of 1.2. A third worktree would let the two
    lanes of 1.2 run at once at the price of one cold build per lane and OS. **Recommended: one slot, no third worktree.**

## 8. Owner answers and lead defaults

None yet. When the questions are settled, each gets a row here (`# | Question | Answer | From (owner or lead default) | Where
it is applied`), as in `work/q2g2_plan.md` section 8, and the tickets above are edited to carry the answers.

| # | Question | Answer | From | Where it is applied |
| --- | --- | --- | --- | --- |
| 1 | Q1: which crate; approve its downloads | rbloom 1.6.0; the GitHub tag archive v1.6.0 and the PyPI sdist rbloom-1.6.0.tar.gz are approved (dev-time only, kept outside the repository) | owner, 2026-12-14 | M2-0, M2-10 |
| 2 | Q2: four platforms | Two run (windows-x86_64, linux-x86_64); the aarch64 pair is deferred | lead default, owner may change | M2-8, M2-10, M2-R |
| 3 | Q3-Q10 | The recommended defaults of section 7 | lead default, owner may change | as section 7 says |
| 4 | Slots | M2 runs in its own worktree E:\pyjvm-work\wt-m2 (branch q2-m2) while Q1c holds slots A and B; its Linux runs use a WSL clone ~/pyjvm-m2 | lead, 2026-12-14 | all |
