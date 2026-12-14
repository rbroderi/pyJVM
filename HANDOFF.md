# Hand-off notes

Updated 2026-11-21. Branch: `ccr-53990e90-8do8kj`, pushed to origin with this hand-off commit (on top of **4405c12**, native modules). `origin/main` is still at 1654ee0. The branch is worked from a fresh clone at `C:\Users\richa\workspace_local\pyjvm` (see Local environment). The earlier local session worked at `E:\pyjvm`; that drive is not mounted here.

## Resume here: N0 (real POSIX kernel fds), ticket 0 finishing
**2026-11-24 update:** this section is historical. N0 tickets 0-13 are done on `n0-fds` (see the work log at the end); the next phase is N1 (`work/n1_plan.md`).
Pattern: Fable plans, Sonnet implements, Haiku reruns checks, a fresh Opus agent reviews each ticket's diff before the next ticket starts (one local commit per ticket on `n0-fds`; do not push `n0-fds` unless asked). WSL pyJVM runs are allowed for N0 but must go through the run lock. Give every long run a timeout; never run two full suites at once on one checkout.
- **Plan:** `C:\Users\richa\workspace_local\pyjvm-work\n0_plan.md` (tickets 0-14; section 1.2 B0 = `4405c12`; section 7.1 has the 3.14 measurements). Overall phases N0-N5 in `pyjvm-work\native_modules_plan.md`.
- **Worktree:** `C:\Users\richa\workspace_local\pyjvm-work\wt-n0`, branch `n0-fds` (**pushed to origin**). It holds a WIP ticket-0 commit, not yet reviewed by Opus: `tools/posix_measure.py`, `tools/gen_posix_tables.py` (133-entry table; GPL headers added), and `work/`, a snapshot of `pyjvm-work` (every `*_plan.md`, the `run_*.ps1` scripts, `work/n0/` with the ticket-0 scripts, measurements and B0 logs for Windows and Linux). In another checkout use `git fetch origin n0-fds` and read the plans from `work/`. Caches, the old `wt-*` worktrees and strict units were not copied.
- **Ticket 0 scripts:** `pyjvm-work\n0\` (`setup_wsl.sh`, `linux_gates.sh`, `conf_cases.sh`, `measure.sh`, `measure_diff.py`, `run_pytest_n0.ps1`, `run_conf_n0.ps1`, `run_cases_n0.ps1`; `measure-31{3,4,5}.txt`). Linux copies in `~/pyjvm-work/`. WSL clone `~/pyjvm-n0` at 4405c12 on `n0-fds` with `.venv313/314/315` (uv 3.13.18, 3.14.10, 3.15.2); `.venv314` also added to `~/pyjvm`.
- **Baseline at B0 (4405c12), all finished on 2026-11-17:**
  - Windows (`pyjvm-work\n0\logs\`): pytest 132 passed / **1 failed** / 3 skipped (`test_licenses.py::test_other_compiler_and_tool_files_are_plain_gpl`; most likely the two untracked tools above lack the GPL header; not confirmed). Conformance 3.15 395/0 failed/3 skipped, 3.14 380/0/18, 3.13 371/0/27.
  - Linux (`~/pyjvm-work/logs/pyjvm-n0-4405c12/`): pytest 133 passed / 1 failed / 2 skipped (`test_class_cache.py::test_concurrent_processes_do_not_corrupt_the_cache`: a JVM `hsperfdata ... locked by another process` warning on stdout; environmental, likely concurrent JVMs). methodsize 0 of 4698 over 8000. Conformance 3.15 393 / **2 failed** (time_struct_time_and_strftime, zlib_streams) / 3; 3.14 379 / 1 failed (time_struct_time_and_strftime) / 18; 3.13 369 / 2 failed (threading_imports, time_struct_time_and_strftime) / 27. Strict and probe are deferred to ticket 5 (plan allows it).
- **Next steps:** (1) Haiku writes `pyjvm-work\n0\baseline.md` from the logs above (failing cases per lane per OS are the known-failing baseline for later tickets). (2) Rerun `test_licenses.py` (the failure was the two tools missing the SPDX header, confirmed from the test; headers now added). (3) Opus reviews ticket 0, then commit it on `n0-fds`. (4) Run the full Linux `stdlib_status.py` probe to regenerate `STDLIB_STATUS.md` (open item 4). (5) Ticket 1.
- The previous session's background waiter was killed for low memory; check free memory before starting full runs.

## State of the branch (read this first)
- **46f8e0f** "Windows support (nt, winreg via FFM) and Java 25 re-target (R0-01)" sits on top of 4da983b (both cloud workers merged: unittest/`test.support`, compiler audit, `_typing`, `_socket`/`resource` shells).
- **Wave 1 (local commits after 46f8e0f, not pushed):**
  - `dc786fe` Windows test fixes (see "Fresh clone" below).
  - Agent B (`7202538`, `e9bc11c`, `99bebdc`, `5b14339`, `3534fc8`): real `putenv`/`unsetenv` (libc `setenv`/`unsetenv` via FFM on posix, `_wputenv_s` on nt), real `fchmod`, native `ast.get_source_segment`; `PosixNative` has its own `rethrow` (calling `WindowsNative` from posix code triggered its static init and failed on Linux).
  - Agent C (merge `a66fda6`): runtime exceptions carry `__traceback__`, `f_globals is globals()`, `function.__globals__`, exact recursion depth, `sys.addaudithook`/`sys.audit` with events (`AuditEvents.java`), partial stdlib jar falls back to source.
  - `3fb3251`: audit events for `os.putenv`/`os.unsetenv`/`os.fchmod` (as `os.chmod`).
  - Agent A (merge `967778a`): `OSError(errno, ...)` returns the errno-mapped subclass; one table in `ErrnoModule.osErrorType`.
  - Agent D (merge `b56997c`): `_winapi`, `msvcrt`, HANDLE-backed `nt.pipe`/`nt.dup2` (`WindowsHandles.java`). D's SetEnvironmentVariableW putenv was dropped in favour of B's `_wputenv_s`.
  - New conformance cases: os_putenv, os_fchmod, ast_get_source_segment, audit_events, recursion_limit_depth, runtime_exc_traceback, oserror_errno_subclass, os_pipe, subprocess_windows.
- **Wave 1 follow-up fixes (after the merges):** nt putenv/unsetenv raise the audit event before validating (like CPython on Windows); nt `fchmod` of a read-only descriptor raises `PermissionError [WinError 5]` like CPython; `_winapi.CreateProcess` collects before spawning while a duplicated pipe original is open (subprocess hung forever in `communicate()`; see JVM_BACKEND.md "Finalizers and reference-counting timing"); 17 missing `bytes`/`bytearray` methods (`BinaryMethods.java`: rsplit, splitlines, removeprefix/suffix, center/ljust/rjust, zfill, expandtabs, the `is*` predicates) plus keyword arguments for split/rsplit/splitlines/expandtabs. New case bytes_text_methods.
- **Wave 1 verification (Windows, both lanes, all PASS):** audit_events, os_putenv, os_fchmod, oserror_errno_subclass, runtime_exc_traceback, recursion_limit_depth, os_pipe, subprocess_windows, os_platform, ast_get_source_segment, bytes_text_methods and the existing bytes/bytearray cases; methodsize 0 of 4237 over 8000 bytes. **Not yet run:** the same set on Linux (WSL) after the merges, and every full gate. Runs were stopped once for low memory; run checks one at a time, not alongside agents. A cold build cache makes the first subprocess case take ~8-13 min.
- Baseline before wave 1 (`dc786fe`, Windows): conformance 3.15 333 passed / 20 failed / 3 skipped, 3.13 311 / 21 failed / 26 skipped / 1 unsupported. Failing on both: array_*, struct_*, zlib_*, main.py, io_files (Windows `open(dir)` gives PermissionError, not IsADirectoryError), select_files/signal_basic (POSIX-only), os_terminal_size/stdlib_imports_after_compiler_fixes (needed `_winapi`; recheck after D), sys_hooks (`import pdb` -> "cannot import name 'Union' from '_typing'"), super_builtin_boundary, sys_attrs, time_struct_time_and_strftime, unittest_mock_basic. 3.15 only: lazy_import_basic, zlib_315. 3.13 only: annotations_eager_function, typeparams_basic, typeparams_scopes. Logs in `pyjvm-work\logs`.
- (fixed in 8657810) The probe reported every compiling case as "regressed" on Windows: POSIX case paths and an LF manifest hash.
- **Wave 2 (2026-11-15/16, one local commit after 8657810): the pre-wave-1 Windows conformance failures, encoding defaults, `_overlapped`, per-lane hosts.**
  - Windows fidelity: zlib (`combine` errors; gzip OS byte 10; cases print round-trip checks instead of raw bytes because CPython 3.14+ on Windows links zlib-ng), `open(dir)` PermissionError, text writes with `newline=None` use `\r\n` on Windows (stdio unchanged), array/struct Windows ABI (`'u'` 2 bytes, `'l'`/`'L'` 4), `signal`/`select` Windows sets and Winsock errno mapping, sys_attrs (platlibdir `DLLs`, no abiflags), `_STRUCT_TM_ITEMS`, `_typing.Union` (3.14+) so `import pdb` works, `breakpointhook`/PYTHONBREAKPOINT, `f_trace_lines`/`f_trace_opcodes`, unbound `object.__init__()` etc. raise "descriptor ... needs an argument" (and `object.__str__` stored in a class binds, as ReprEnum needs), lazy imports skip loaded modules and a missing submodule raises ModuleNotFoundError.
  - Encoding defaults match CPython: locale encoding `cp<ACP>` on Windows, UTF-8 mode from PYTHONUTF8 or on from 3.15, `encoding=None`/`"locale"` in `open`/`TextIOWrapper`/`reconfigure`, `io.text_encoding`, `sys.flags.utf8_mode`. New case encoding_defaults.
  - `_overlapped` phases A and B (plan: `pyjvm-work\overlapped_plan.md`): `WindowsIocp`, `WindowsOverlappedModule`, named pipes/events/`_winapi.Overlapped` in `_winapi`, RegisterWaitWithQueue via an FFM upcall, a real Windows `_socket` (`WindowsSockets`, `WindowsSocketModule`, `WindowsSocketConstants`) with WSARecv/WSARecvInto/WSASend; asyncio's proactor loop runs (timers, subprocess pipes, named pipe servers). Phase C (AcceptEx, ConnectEx, DisconnectEx, TransmitFile, WSAConnect, BindLocal, WSARecvFrom(Into), WSASendTo, getaddrinfo, datagrams) is absent. Compiler fixes found on the way: `return` inside try/with in a generator finishes it; except names a run-time star import may bind are evaluated. 16 new cases (overlapped_*, winapi_named_pipes, asyncio_*, socket_loopback_basic, coroutine_return_in_handler). Docs: STDLIB_STATUS "Windows host", JVM_BACKEND "Windows overlapped I/O".
  - **Each conformance lane now runs under its own CPython** (host compiler = reference). `conformance.main()` refuses a `--python` whose version differs from the host: the host's `ast.parse` and annotation semantics decide the compiled program, so a 3.13 lane on a 3.15 host compiled deferred annotations (that was the cause of the 3.13-only annotations_eager_function/typeparams failures). The runner decodes child output as UTF-8 (a 3.13/3.14 Windows host defaults to cp1252). A 3.14 lane was added (`.venv314`, CPython 3.14.10 from `C:\Python314`).
  - **Gates on Windows (wave 2 tree):** pytest 133 passed / 3 skipped; methodsize 0 of 4464 over 8000 bytes; conformance 3.15 379 passed / 1 failed (re_basic, fixed after and rerun PASS on all lanes) / 3 skipped; 3.13 357 passed / 0 failed / 26 skipped; 3.14 344 passed / 23 failed / 16 skipped (new lane, see open items); probe 2918 COMPILES / 82 UNSUPPORTED; strict 807 PASS / 1 FAIL (`test_re` `test_enum`, the same ReprEnum `__str__` regression as re_basic; fixed, the strict lane was not rerun). Scripts: `pyjvm-work\run_gates.ps1`, `run_conf.ps1 -Lane 313|314|315`, `run_cases.ps1 -CaseList a,b [-Lanes ...]`. On Windows a build-cache rename sometimes fails with WinError 5 (a lock); rerunning the case works.
  - Not run: the Linux gates (paused by the user). `~/pyjvm-work/linux_gates.sh` still hosts every lane on 3.15 and would now be refused: switch it to a per-lane host and add a 3.14 venv first.
- `ticket/r0-01-java25` (c34c92e) on origin is superseded by 46f8e0f; do not merge it.
- Commit/push only when the user asks.

### What 46f8e0f contains
1. **R0-01, Java 25 re-target.** `JAVA_TARGETS=(25,)`/`DEFAULT_TARGET=25` (class file major 69), `javac --release 25` (cli, tests, `tools/ast.sh`, `tools/tok.sh`), `--target 25` and `java-version: '25'` in CI, `tools/resumable.py`, docs (README, JVM_BACKEND, CPYTHON_REGRESSION_PROBE, ROADMAP). Every runtime JVM launch now passes `--enable-native-access=ALL-UNNAMED` (conformance, selfhost, stdlib_status, run_cpython_test, benchmarks, tests): without it Java 25 prints a restricted-method warning on stderr once FFM is used, which breaks output comparisons.
2. **Windows support** (the user's choice over running the gates in WSL):
   - `runtime/.../WindowsNtModule.java`: `nt`, sharing posix's java.nio core (`PosixModule.build`), with Windows `O_*` values mapped onto IoFd's flags (`O_TEMPORARY` -> new `IoFd.DELETE_ON_CLOSE`), str-keyed `environ`, `_create_environ`, chmod/lchmod/fchmod as the read-only attribute, `stat`/`lstat`/`fstat` matching CPython 3.12+ on Windows (64-bit `st_dev` and 128-bit `st_ino` from `FILE_ID_INFO`, change time as `st_ctime`, `st_birthtime*`, `st_file_attributes`, `st_reparse_tag`, `.exe/.bat/.cmd/.com` exec bits), `_path_splitroot` (importlib needs it), `_getfullpathname`, `_getfinalpathname`, `_findfirstfile`, `_getdiskusage`, `get_terminal_size`, UCRT `strerror` table.
   - `WindowsNative.java`: the FFM layer (kernel32/advapi32/kernelbase), `GetLastError` via `captureCallState`, `winError()` builds `OSError` with `winerror` and FormatMessage text; winerror->errno and errno->subclass tables generated from CPython (3.13 and 3.15 agree).
   - `WindowsRegModule.java`: `winreg`, real (read, write, enum, delete, `DeleteTree` on 3.15 only, Load/Save, reflection), `PyHKEY` objects, Py2Reg/Reg2Py conversions.
   - `ImportSupport`: `NATIVE_NAMES` is per OS (POSIX-only: posix, `_posixsubprocess`, fcntl, pwd, grp, resource; Windows-only: nt, winreg), `OS_MODULE` drives the boot order, `sys.path[0]` handles `\` paths, `winerror` attribute (Windows only). `PyExcArgs` prints `[WinError N]`. `ErrnoModule` has the Windows errno table. `PosixFiles.scandir` joins with `\` on Windows.
   - Tools: `tools/resumable.py` no `preexec_fn` on Windows; `pyjvm315/selfhost.py` uses `os.pathsep` and writes the jobs file with LF.
   - The Windows tables (errno values, winerror mapping, strerror texts, winreg constants, stat fields and `O_*` flags) were read out of Windows CPython by scratch scripts that were not committed (`gen_errno.py`, `gen_winerr*.py`, `gen_strerror.py`, `gen_winreg.py`, `probe_stat.py` in the old `E:\pyjvm-work`). Their output is already in the Java code; they are only needed to regenerate the tables against another CPython.
3. **Parser fix (all platforms):** `Parser` translates `\r\n` and lone `\r` to `\n` before tokenizing, like CPython's compile()/ast.parse (the `_tokenize` path keeps CRLF, also like CPython). Found because git on Windows checks files out with CRLF.
4. **New conformance cases:** `tests/conformance/os_platform.py` (branches on `os.name`, so it runs on Linux CI too; on Windows it creates and deletes `HKCU\Software\pyjvm-conformance-<pid>`), `tests/conformance/compile_crlf_source.py`.
5. Test hygiene: `test_conformance_units_groups_of_four` clears `PYJVM_BUILD_CACHE`; `test_children_get_default_sigint` is Linux-only.

### What has been verified (on the earlier E: machine: Windows 11, Temurin 25.0.5, uv Python 3.13.13 and 3.15.2)
- After the merge: runtime compiles with `javac --release 25`; `test_stackmap`, `test_parser`, `test_resumable_runners`: 38 passed, 1 skipped; methodsize 4079 methods, 0 over 8000 bytes; conformance `os_platform`, `compile_crlf_source`, `native_stdlib_modules` pass on both lanes.
- Before the merge: `test_import_runtime` 4/4 and `test_selfhost` 2/2 passed.
- **Fresh clone, 2026-11-15 (`.venv313`, CPython 3.13.18; uv's 3.13.18/3.15.2 on PATH for the lane tests):** full pytest on 46f8e0f gave 17 failed / 114 passed / 3 skipped (29 min), no out-of-memory crashes. All 17 were Windows issues in tests/tools, fixed uncommitted:
  - `tests/test_class_cache.py` (13): printed `__file__.rsplit("/")`; Windows paths use `\`. Now `os.path.basename`. 13/13 pass.
  - `tools/stdlib_status.py` compile stage: `threading.stack_size(512 MiB)`; CPython on Windows needs < 256 MiB, so 255 MiB on `nt`.
  - `tests/test_stdlib_jar.py` 3.15 probe: the first `json` imports compile re/enum/... into an empty JVM cache; with `-j 2` that took ~469 s on 3.15 (3.13: 234.5 s, just under) against the 240 s default (reproduced; thread dumps show the self-hosted compiler working, not a hang). The test now passes `--timeout 600`; `stdlib_status.py` also kept an explicit `--timeout` only for the compile stage (reset to None after it) and now applies it to every stage. 8/8 pass.
  - The full suite has not been rerun end to end after these fixes (only the two files).
- Cold self-hosted compiles are slow on this machine (~235 s for `json`'s dependencies on one JVM); worth a look when benchmarks are re-baselined.

### NOT verified
- **Full pytest** end to end after the fixes above (the two affected files pass individually).
- Full conformance (both lanes), the probe, the strict lane, benchmarks (Java 25 re-baseline not done). Also unverified from the cloud side: `time` conformance after the `TimeCalendar.java` merge, `unittest.main()`/discovery.
- The Windows changes have not been run on Linux. They are guarded by `ImportSupport.WINDOWS`, but run the Linux gates (CI or WSL) before pushing.

## Read first
- `ROADMAP.md` (phases P1-P6, interop track), `NATIVE_EXTENSIONS_PLAN.md` (Java 25 baseline, Rust crate, C-API shim; tickets R0-R4, C-xx).
- `README.md`, `JVM_BACKEND.md` (includes the compiler-audit "Stdlib import-failure triage" table), `STDLIB_STATUS.md` (counts are stale; regenerate), `CPYTHON_REGRESSION_PROBE.md`.

## Standing decisions (from the user)
- Backwards compatibility is not a concern (pre-alpha, no users). Python 3.13 is the minimum supported version; 3.15 is the target.
- Java 25 or newer is the target (FFM final).
- No PR unless asked. Push `main` only on explicit instruction and only after the full gates pass. Do not commit or push the branch without being asked. Licensing: GPL-3.0-or-later (+ linking exception draft for runtime/compiler CORE), CPython-derived code stays PSF, CLA to rbroderi. Do not commit compiled stdlib jars or classes.
- No placeholders: an unimplemented feature must raise a clear CPython-style error (and be listed as unsupported), not silently return fake values. Prefer leaving a function absent (so `hasattr` probes and os.py's `_exists` see it as missing) to defining one that pretends.
- Use **uv** for all Python (interpreters, runs). On this machine `python3` is the Microsoft Store placeholder; never call it.

## Local environment (C:\Users\richa\workspace_local\pyjvm, Windows 11)
- Repo: fresh clone of `https://github.com/rbroderi/pyJVM` at `C:\Users\richa\workspace_local\pyjvm`. `core.autocrlf` is `true`, so files check out with CRLF (the parser fix above handles that).
- CPython corpus: `C:\Users\richa\workspace_local\cpython` (blobless sparse clone, `Lib` only) at `5b28ebd109f08cfc44a3d6e573e087eaf86319b5`.
- Scratch/caches: use `C:\Users\richa\workspace_local\pyjvm-work` (outside the repo; nothing there needs keeping). On the earlier machine the pytest caches (`bc25`, `c25`) stayed empty: the tests build in their own temporary directories, so setting `PYJVM_BUILD_CACHE`/`PYJVM_CACHE` for pytest is optional. Only the conformance runs used their cache (`bc-conf`, `c-conf`).
- Toolchains:
  - JDK: Temurin 25.0.5 (`C:\Program Files\Eclipse Adoptium\jdk-25.0.5.8-hotspot`) is first on PATH for `java`/`javac`. **`JAVA_HOME` (machine-wide) points to Amazon Corretto 21.0.13**, which cannot run class file major 69. The project does not read `JAVA_HOME` today; if a tool starts to, repoint it to the Temurin 25 JDK.
  - uv 0.13.8 (installed with pip under `C:\Python312`, so upgrade it with `C:\Python312\python.exe -m pip install --user --upgrade uv`; `uv self update` does not work). Older uv releases install 3.15.0rc1 for `3.15`.
  - Python: one local venv per lane in the repo root, built from **uv-managed** interpreters (not the system ones in `C:\Python313`/`C:\Python315`): `.venv313` (CPython 3.13.18) and `.venv315` (CPython 3.15.2), each with pytest. uv puts a `*` `.gitignore` inside each venv, so git ignores them. Recreate with `uv python install --upgrade 3.13 3.15`, then `uv venv --managed-python --python 3.13 .venv313` / `--python 3.15 .venv315` and `uv pip install --python .venv313 pytest` (same for `.venv315`).
  - Rust/cargo 1.91.1.
- Shells opened before toolchain installs may have a stale PATH; reload it: `$env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')`.
- The project is not installable (setuptools flat-layout error: `runtime` and `pyjvm315`), so run the venv interpreters from the repo root with `PYTHONPATH` set to the repo (or `uv run --no-project --python .venv313 ...`).
- **Memory:** on 2026-11-12/13 the earlier machine was out of commit (99.7 of 100.3 GB): the WSL VM held ~32 GB and the kernel nonpaged pool ~26 GB, 23 GB of it pool tag `NtFC` (ntfs.sys, Create.c; ~66M live 352-byte allocations, a leak; cause not yet identified; reboot reclaims it). Tests that start many JVMs at once (e.g. `test_class_cache` concurrency) then crash with "insufficient memory" / "paging file is too small" and leave `hs_err_pid*.log` / `replay_pid*.log` files in the repo root and test dirs; delete them. On 2026-11-14 this machine had 39 of 73 GB commit free and an 8 GB nonpaged pool. Check free memory before a full run; the user needs WSL running, so do not shut it down without asking.

## Gate commands (PowerShell, from C:\Users\richa\workspace_local\pyjvm)
```
$env:PYTHONPATH='C:\Users\richa\workspace_local\pyjvm'
$env:Path = "$HOME\.local\bin;" + $env:Path   # tests pick CPython via shutil.which('python3.13'/'python3.15'); put uv's shims ahead of chocolatey's
$py13='C:\Users\richa\workspace_local\pyjvm\.venv313\Scripts\python.exe'; $py15='C:\Users\richa\workspace_local\pyjvm\.venv315\Scripts\python.exe'; $py14='C:\Users\richa\workspace_local\pyjvm\.venv314\Scripts\python.exe'
& $py13 -m pytest -q -p no:cacheprovider                                                       # ~35 min on Windows; per-file: tools/resumable.py pytest
& $py13 -m pyjvm315.methodsize --runtime                                                       # 0 methods over 8000 bytes
$env:PYJVM_BUILD_CACHE='C:\Users\richa\workspace_local\pyjvm-work\bc-conf'; $env:PYJVM_CACHE='C:\Users\richa\workspace_local\pyjvm-work\c-conf'
# each lane runs under its own interpreter (the runner refuses a --python of another version); separate caches per lane
& $py15 -m pyjvm315.conformance tests/conformance --python $py15 --selfhosted                  # 3.15 lane (bc-conf/c-conf)
& $py14 -m pyjvm315.conformance tests/conformance --python $py14 --selfhosted                  # 3.14 lane ($py14 = .venv314; bc-conf-314/c-conf-314)
& $py13 -m pyjvm315.conformance tests/conformance --python $py13 --selfhosted                  # 3.13 lane (bc-conf-313/c-conf-313)
& $py15 -m pyjvm315.regression_probe --manifest tools/cpython_probe_3000_manifest.txt --cpython-root C:\Users\richa\workspace_local\cpython --baseline tools/cpython_probe_3000_baseline.json --expect-cases 3000 --min-compiles 2918 --fail-on-error
& $py15 -m pyjvm315.cpython_execution --cpython-root C:\Users\richa\workspace_local\cpython --manifest tools/cpython_execution_manifest.txt --target 25 --selfhosted --build-cache C:\Users\richa\workspace_local\pyjvm-work\strict   # strict lane; prefer tools/resumable.py strict
& $py15 tools/stdlib_status.py all --lane 3.15 --lib <Lib> --work <dir>                        # stdlib jar + per-module manifest
```
`tools/resumable.py` runs pytest/conformance/strict in small resumable pieces (`--out DIR --jobs N --force --dry-run`). The first cold compile takes 200-280 s.

## Open items (priority order)
1. (done, wave 3) **3.14 lane clean.** Fixes: a real 3.14 `_opcode` table (generated from CPython 3.14; `get_special_method_names` from 3.14), many gates that treated 3.14 like 3.15 moved to 3.15 (binascii keywords/constants/check order, struct messages, Timsort minrun, `ast.dump` ctx, StringIO truncate) or to 3.14 (overlapped/socket int messages, array 'u', `__annotate__` message), `__annotate__` order (positional-only after positional-or-keyword before 3.15), `sys._clear_type_descriptors` (3.14 only; removes the class's `__dict__`/`__weakref__` entries but instances keep their `__dict__`), plain classes inherit `object.__hash__` (`C.__hash__` raised AttributeError on every lane; dataclasses reads it), `object.__hash__(x) == hash(x)`, the parser-view NEWLINE of a CRLF line keeps its `\r` (C:\Python314's Lib is CRLF). `binascii_base64_315` now requires 3.15.
   **Gates on Windows after wave 3:** conformance 3.15 380 passed / 0 failed / 3 skipped, 3.14 366 / 0 / 17, 3.13 357 / 0 / 26; pytest 133 passed / 3 skipped; methodsize 0 of 4465 over 8000 bytes; strict 808 PASS / 0 FAIL (fresh units). Probe not rerun (no compiler changes besides `annot.py`).
2. (done, N0 ticket 0 onward, 2026-11-17..24) Run the Linux gates once the user unpauses them (needs the per-lane host change and a 3.14 venv, see wave 2). Done: WSL Ubuntu 24.04 with `.venv313/314/315`, run under the shared lock by `work/n0/linux_gates.sh` and `conf_cases.sh`; full gates at N0 tickets 5 and 13.
2a. `hashlib`: DONE (pending gates): pure-Java `_blake2`/`_sha3` (`Hash3Module`, `Blake2`, `Keccak`, shared `HashArgs`), `data`/`string` rule, 3.15 `string=` DeprecationWarning and 3.14+ `_GIL_MINSIZE` for all hash modules; cases `hash_sha3`, `hash_blake2`, `hashlib_guaranteed`, `hash_string_kw_315`, `hash_type_flags`. The hash types are now sealed like CPython static types (new general `NativeTypes.seal`/`noPickle`, `PyClass.sealed`: immutable, not subclassable, no instance `__dict__`, unpicklable); other native types can opt in. Known gap: `type(md5obj)()` does not raise "cannot create instances". Linux (WSL CPython 3.13.18 and 3.15.2) re-measure of the `unsigned long` messages matched the Java text, no change needed; no 3.14 in WSL. Still open: `_hashlib` (`pbkdf2_hmac`, `scrypt`).
2b. `_operator`: DONE (pending gates): pure-Java builtin module (`OperatorModule`, `OperatorGetters`, docs/signatures measured from CPython in `OperatorDocs`): every function `operator.py` re-exports (3.14+ adds `is_none`/`is_not_none`), `_compare_digest` (constant time, CPython's TypeErrors), `itemgetter`/`attrgetter`/`methodcaller` (repr, `__reduce__`/pickle/copy, dotted attrgetter). `import hmac` and `secrets` now work (pure-Python hmac path; `_hashlib`/`_hmac` absent). Cases `operator_native`, `hmac_basic`, hmac rows in `hashlib_guaranteed`. Known differences: the three getter classes are subclassable (CPython: "not an acceptable base type"); `inspect.signature` of native builtin functions raises ValueError (NativeFunction is not a `BuiltinFunctionType`; case avoids it); generic-runtime messages differ from CPython for list+tuple concat, int division by zero text, `lshift` by a negative count (raises ZeroDivisionError, CPython ValueError), `length_hint` of a list iterator returns 0 (no `__length_hint__`), pickle protocol 0 of a float fails (`numeric operand required: bytes`); the case compares only the exception type for those. Results: `operator_native`, `hmac_basic`, `hashlib_guaranteed`, `hash_blake2`, `hash_sha3`, `hash_builtin_modules` PASS on 315/314/313; methodsize 0 of 4694 over 8000. Follow-up: the getter classes can now be made non-subclassable with `NativeTypes.seal` (added by the hashlib type-flags work).
3. Re-baseline benchmarks once on Java 25 (record before/after).
4. (done 2026-11-24, N0 ticket 13: regenerated in WSL, 3.13 548 modules / 3.15 609, smoke 430 / 445; the CJK rows are off missing-native, iso2022 stays blocked) Docs: regenerate `STDLIB_STATUS.md` with a full Linux run (`tools/stdlib_status.py all --lane 3.13` and `--lane 3.15` in WSL with a fresh `--work`, then `manifest` and `report`; the manifest is Linux-generated, so never regenerate it on Windows, and an `--only` subset cannot produce a valid manifest). Run it after N0 ticket 0 sets up WSL. It should move the 34 CJK `encodings.*` rows (N5) off missing-native; the iso2022 rows stay blocked. Add a Windows section listing the gaps below; note `--enable-native-access` in JVM_BACKEND.
5. Native modules (see `STDLIB_STATUS.md`): `_socket`, `_posixsubprocess`, `resource`, `fcntl`, `pwd`, `grp` are import-only shells that raise on use (and `pwd`/`grp` return empty lists from `getpwall`/`getgrall`, which is a fake value) - replace with real implementations (FFM for libc-shaped modules; POSIX-only modules stay absent on Windows); review `_typing` (built from embedded Python source, `TypingSource.java`; N4 review DONE: module dict now exactly CPython's names per lane (helpers live in a private impl module), the six classes are sealed (immutable, not subclassable), constructor/arg error texts, variance/readonly-attribute errors, per-lane `TypeVarTuple` repr and 3.15 variance kwargs, `TypeAliasType` checks match; sealed classes honour a Python-defined `__setattr__` (core `setattr` otherwise ignores `__setattr__`); `T | int` no longer prints the class name; case `typing_native_surface`. Kept Python source. Known remaining divergences, not in the case: `_idfunc` is a Python function (CPython: 1-arg builtin), `type(NoDefault).__module__` is `typing` (CPython `builtins`; changing it breaks pickle), instances expose class `__qualname__`/`__dict__` and show extra dunders in `dir()`, PEP 695 objects (`TypeParamsVar`/`TypeParamsAlias`) are separate native classes so `type(X) is _typing.TypeVar` is False and 3.14+ `evaluate_bound/constraints/default/value` are absent, `Generic._is_protocol` exists, `types.UnionType`/`typing.Union` repr is `<class 'Union'>`, duplicate-base `Generic` errors, 3.13 `TypeAliasType | x` gives `typing.Union[...]`, builtin messages lack the `typing.` prefix for `'TypeVar' object is not callable` / `isinstance() arg 2 must be a type, a tuple of types, or a union`); then `_ctypes`, `_codecs_*` CJK, `_curses`, `_sqlite3`. Plan: pure Java where Java suffices, FFM otherwise, Rust only per `NATIVE_EXTENSIONS_PLAN.md`; small pieces are written in-house (e.g. `_blake2`/`_sha3`), but large or security-sensitive pieces (crypto beyond simple digests, TLS, big parsers/engines) vendor a vetted library instead of hand-rolling (only what is needed, shaded, listed in THIRD_PARTY_LICENSES); keep per-OS code split (Posix*/Windows*); `captureCallState("errno")` / `("GetLastError")`.
   - N5 CJK codecs (2026-11-17): done for all stateless codecs plus HZ (gb2312, gbk, gb18030, hz, big5, cp950, big5hkscs, cp932, euc_jp, euc_jis_2004, euc_jisx0213, shift_jis, shift_jis_2004, shift_jisx0213, cp949, euc_kr, johab). Engine `CjkCodec.java` (+ `CjkStateful.java` for HZ), tables `runtime/pyjvm315/runtime/cjk/*.bin` generated by `tools/cjk_gen.py` from CPython (identical on 3.13/3.14/3.15, so one set; `build_runtime` copies `.bin`/`.py` resources), Java error-handler loop in `CjkModule.java` (`_cjkcore`), Python object layer `cjk/_multibytecodec.py` and `cjk/_codecs_*.py` (executed via `CjkSource`; deviation from "pure Java": the Multibyte* classes are Python source so they stay subclassable). `python tools/cjk_check.py [codec...]` (run under each lane's CPython; javac required) sweeps every 1/2/3-byte decode, gb18030 4-byte, euc_kr 8-byte make-up sequences and every code point encode (plus combining pairs, HZ runs) against the Java engine: zero differences on 3.13/3.14/3.15 for all 17. Case `codecs_cjk_basic`. NOT done: `_codecs_iso2022` (iso2022_jp, _1, _2, _2004, _3, _ext, iso2022_kr: `getcodec` raises LookupError, `encodings.iso2022_*` still fail); needs per-charset tables, the encoder's charset-choice order and the `state.c[]` layout probed from CPython (decoder state after `ESC` sequences is a packed 8-byte `c[]`, encoder state is `[pendsize][pending utf-8][c[8]]` little-endian, as `_multibytecodec.py` already packs). Stream reader/writer semantics are approximations pending more differential cases; the `STDLIB_STATUS.md` rows were edited by hand pending a probe re-run.
6. Finish P3-05: `unittest.main()` and discovery, `test.support` helpers, libregrtest; CPython test modules test_bool/tuple/sort/copy/struct currently match 141/220 (46 errors, 16 fails, 9 skips) via `tools/run_cpython_test.py`.
7. P2-03 code-point `str` (most invasive; run alone, last).
8. Known sys gaps: only the C-level recursion limit (CPython raises at a fixed depth for deeply nested repr/compare; pyJVM relies on the JVM stack), `tb.tb_frame is sys._getframe()` False (traceback entries are separate frame objects), frames have no `f_builtins`. Done: exact Python-frame recursion limit, runtime exceptions carry tracebacks, `f.f_globals is globals()`, audit events (list in JVM_BACKEND.md), `cache_tag` None is intentional (reasoning in JVM_BACKEND.md).
9. Roadmap Phases 4-6 and the interop track (I-01..I-06) not started. Native extension tickets R1-R4 not started.
10. (done) A partial stdlib jar falls back to the PYJVM_STDLIB sources for submodules it lacks (`test_partial_jar_falls_back_to_source_for_missing_submodules`).
11. (done, A) `OSError(errno, ...)` maps to its subclass. Leftovers done too (cases `oserror_aliases`, `oserror_winerror_slot`, `oserror_windows_args`): `IOError`/`EnvironmentError` (and `WindowsError` on Windows, NameError elsewhere) resolve to OSError via `PyRuntime.canonicalBuiltinType` and `compiler.EXCEPTION_ALIASES`; user-subclass `winerror` slot is present only with 4+ args (`[WinError None]`), OverflowError for huge winerror, `__new__`-only subclasses get fields, `OSError() takes no keyword arguments`, filename2 kept only with a filename; `WindowsNative.winError` builds CPython's 5-tuple (2 with a filename). Needs probe + selfhost rerun (compiler change). Second round (cases `oserror_slots`, `builtin_exception_names`, plus MyNew/MyInit/MyBoth rows in `oserror_winerror_slot`): set/del of errno/strerror/filename/filename2/winerror/characters_written on builtin OSError values live in `PyExcArgs.attrs` (`BuiltinsExtra.setOsSlot/delOsSlot`, one `osErrorStrFrom` for builtin and user-subclass `str()`); `BlockingIOError(…, int)` sets characters_written; a user subclass defining only `__init__` gets `args == ()` until `OSError.__init__` runs, `__new__` (via `OSError.__new__`) fills the fields and makes `OSError.__init__` a no-op; `PythonFinalizationError`, `_IncompleteInputError` (3.13+) and `ImportCycleError` (3.15 only) added as builtin exceptions. Not done: `_IncompleteInputError` constructor arity (SyntaxError-like) is not CPython's; explicit `e.filename = None` is treated as unset.
12. (done, B) `fchmod`, `putenv`, `unsetenv` are real; `ast.get_source_segment` exists. Windows child check done (os_putenv_child); POSIX half waits for `_posixsubprocess`.
13. Investigate the probe's "regressed" reporting on Windows (see State of the branch).
15. Finalizers do not run at interpreter exit (CPython finalizes module globals at shutdown); see JVM_BACKEND.md "Finalizers and reference-counting timing".
14. `JAVA_HOME` optional: tools must keep working when it points at an older JDK.
16. **Function `__builtins__` missing** (found 2026-11-23, N0 ticket 5). Functions have no `__builtins__` attribute (CPython: the builtins dict the function's globals resolve against, set at creation from `globals['__builtins__']`). On 3.15 `annotationlib.call_annotate_function` reads `annotate.__builtins__`, so anything that evaluates annotations via `typing` (`NamedTuple`/`TypedDict` class creation, `get_type_hints`) raises `AttributeError: function has no attribute '__builtins__'`. Seen through `importlib.invalidate_caches()` -> `MetadataPathFinder.invalidate_caches` -> `import importlib.metadata` -> `typing`. Fix: add a read-only `__builtins__` to functions (the builtins module's dict, or `globals['__builtins__']` when it is a dict, as CPython); add a conformance case calling `importlib.invalidate_caches()` and `annotationlib.call_annotate_function` on 3.14+/3.15, then drop the `sys.path_importer_cache.pop` workaround in `tests/conformance/import_runtime_recompile/main.py` for `importlib.invalidate_caches()`.

### Known Windows gaps
- java.nio-backed `os` functions other than `stat` report errors errno-style (`[Errno 2] ...`) where CPython on Windows reports `[WinError N] ...`.
- `O_TEXT` descriptors do binary I/O (no CRLF translation); `os.open` without `O_BINARY` is binary here.
- `_winapi` (process/handle subset: CreateProcess with STARTUPINFO and handle_list, CreatePipe, DuplicateHandle, Wait*, GetExitCodeProcess, TerminateProcess, GetStdHandle, GetFileType, OpenProcess, NeedCurrentDirectoryForExePath, ...) and `msvcrt` (`get_osfhandle`, `open_osfhandle`, `setmode`, `Get/SetErrorMode`) exist, so `subprocess` works for native executables. fd <-> HANDLE bridge: `IoFd.Fd.handle`; pipe ends and `open_osfhandle` descriptors are HANDLE-backed (`nativeIo`, ReadFile/WriteFile); `get_osfhandle` of a file descriptor opens a second (shadow) handle on the path at the channel's offset (java.nio does not expose its handle). `nt.pipe`, `nt.dup2` and `nt.putenv`/`unsetenv` (`_wputenv_s`, so the CRT environment and child processes see the change, like CPython) are real. Overlapped I/O, named pipes and events now exist (wave 2). Not implemented: CopyFile2/LCMapStringEx in `_winapi`, `_overlapped` phase C (see wave 2), console and `locking` functions in `msvcrt`, text-mode translation for `setmode(O_TEXT)`, `get/set_inheritable` (still placeholders on Windows; real on Linux since N0 ticket 4). POSIX `pipe`/`dup2` exist since N0 ticket 6 (kernel descriptors).
- Absent like in posix: `spawnv`/`execv`/`system`/`startfile`, DLL directories, `listdrives`/`listvolumes`/`listmounts`, the ntpath accelerators (`_path_normpath`, `_path_splitroot_ex`, `_path_is*`, `_getvolumepathname`; ntpath falls back to Python).
- **Windows:** `get_inheritable`/`set_inheritable`, `get_blocking`/`set_blocking` and `umask` (the shared `PosixFiles` registrations; the `getuid` family is not exposed in `nt`) are still placeholders, against the no-placeholders rule; implement or remove them. On Linux (kernel descriptors, N0 tickets 4 and 6) they are real (`PosixOsFds`); the placeholders remain only on Windows and under `PYJVM_POSIX_FDS=nio`.
- signal: a handler's frame argument is None; `os.kill` of another pid fails. Interactive pdb is not verified.
- pyJVM's compressed zlib bytes differ from CPython 3.14+ on Windows (CPython links zlib-ng there); the cases compare round trips, not bytes.

## WSL (Linux gates)
- Ubuntu 22.04 in WSL (14 GB RAM, 16 CPUs): `~/jdk-25` (Temurin 25.0.5), uv 0.13.8 with uv-managed 3.13.18/3.15.2, `~/cpython` at the same pinned commit, `~/pyjvm` cloned from the Windows repo (`/mnt/c/Users/richa/workspace_local/pyjvm`; update with `git pull --ff-only`), `.venv313`/`.venv315` with pytest.
- `source ~/pyjvm-env.sh` sets JAVA_HOME/PATH/PYTHONPATH; `~/pyjvm-work/conf_cases.sh <cases...>` runs cases on both lanes.
- Quoting through PowerShell -> `wsl` breaks double quotes: write a script file (Write tool on `\\wsl.localhost\Ubuntu\home\ubuntu\...`, then `sed -i "s/\r$//"`) and run that.

## Environment lessons (cloud container; may not apply locally)
Container restarts ~every 7 min killed background jobs; stale half-built caches caused bogus failures ("no attribute compile_source") - wipe cache dirs and prefer `PYJVM_BUILD_CACHE` (atomic builds). Background JVM jobs must reset SIGINT (`perl -e '$SIG{INT}="DEFAULT"; exec @ARGV'`).

## Work log (append-only; newest last)
Each session appends dated entries here at key points (ticket start/finish, gate results, decisions, blockers, pauses). Do not rewrite earlier entries.

### 2026-11-21: E: machine (`E:\pyjvm`, desktop app session) resumes N0 ticket 0
- **Host:** a second machine, not `workspace_local`. Repo `E:\pyjvm` on branch `n0-fds` (tracking origin), CPython corpus `E:\cpython` (5b28ebd, Lib only), scratch/lock folder `E:\pyjvm-work`. Windows: Temurin 25.0.5, uv 0.13.8, uv-managed Pythons. 63 GB RAM, nonpaged pool back to ~1.6 GB (the NtFC leak cleared on reboot); the owner says this machine has plenty of CPU/RAM for runs.
- **WSL here:** Ubuntu **24.04, glibc 2.39** (the plan's reference data is glibc 2.35 / 22.04). Provisioned today: `~/jdk-25` (Temurin 25.0.5.1), uv 0.13.6, uv-managed CPython 3.13.18 / 3.14.10 / 3.15.2, `~/pyjvm-n0` cloned from GitHub on `n0-fds` with `.venv313/314/315` (pytest). `~/pyjvm-env.sh` sets `JAVA_HOME`, `PATH`, `PYTHONPATH`, `PYJVM_LOCK=/mnt/e/pyjvm-work/run.lock`. No `~/pyjvm` (regular-gates clone) or `~/cpython` yet.
- **Ticket 0 finished:**
  - `work/n0/baseline.md` written from the B0 logs (counts and failing names per lane and OS; Linux known-failing: `time_struct_time_and_strftime` on all lanes, `zlib_streams` 3.15, `threading_imports` 3.13, flaky `test_concurrent_processes_do_not_corrupt_the_cache`).
  - `tests/test_licenses.py` rerun on Windows: 4 passed (the B0 Windows pytest failure was only the missing headers).
  - Independent review (Opus subagent): approve with nits, no blockers; all baseline counts/names verified against the logs. Fixed: the four ticket-0 scripts no longer hard-code the lock path or hang when it is missing (new `work/n0/run_lock.sh` and `work/n0/RunLock.ps1`: atomic create, release only if still ours, EXIT/INT trap; paths from `PYJVM_LOCK` in WSL and `PYJVM_WORK`/`PYJVM_MAIN` on Windows); Windows caches are per tree and lane; `tools/posix_measure.py` prints the temp dir as `<tmp>`, removes it, closes two leaked descriptors, drops dead code, and measures `DirEntry.stat(follow_symlinks=False) == lstat`; `measure.sh`/`measure_diff.py` take paths as arguments; baseline wording on the Windows tree's untracked files; plan 7.1 note; `work/README.md` marks the root `run_*.ps1` as superseded. Lock helpers smoke-tested on both OSes.
  - Re-measured under glibc 2.39 (`work/n0/measure-glibc239/`): same 3.14-vs-neighbour differences as plan 7.1, only descriptor numbers differ; `gen_posix_tables.py` gives the same 133 strerror entries.
- **Not done on this machine:** no pyJVM gate runs yet (baseline is the 2026-11-17 one). Windows has no `.venv313/314/315` in `E:\pyjvm` yet.
- **Next:** ticket 1 (spike S1, scratch in `~/pyjvm-work/n0/spike/`, output `work/n0/spike.md`).
- Committed ticket 0 locally on `n0-fds` as `e3c6bbf` (not pushed). Windows per-lane venvs created in `E:\pyjvm`: `.venv313` (3.13.18), `.venv314` (3.14.10), `.venv315` (3.15.2), uv-managed, with pytest.

### 2026-11-21: N0 ticket 1 (spike S1) done
- Implemented by a Sonnet subagent in WSL (`~/pyjvm-work/n0/spike/Spike.java`, scratch only); report `work/n0/spike.md`; notes in plan 7.2. All checks pass: two-thread use, errno capture under allocation/GC, **SIGPIPE -> -1/EPIPE with the JVM alive** (no SIG_IGN step needed), 50 ms poll timing and POLLNVAL, single 16 MiB malloc read. Throughput FFM 11951 vs FileChannel 11337 MB/s (ratio 1.05).
- Finding carried into the plan: a successful call does not clear the captured errno; read errno only after a failing return (review checklist item 3 updated).
- Review (lead, against the ticket's checklist): options exactly as 1.3, read end closed and verified closed before the EPIPE write, numbers from WSL, nothing added to the repo except the report.
- **Next:** ticket 2 (`PosixNative` foundation, `PosixErrnoText`, host check, Windows class-loading test). Its L-min/W-min acceptance runs will be the first pyJVM runs on this machine. WSL sync: `~/pyjvm-n0` has a second remote `win` = `/mnt/e/pyjvm` (the Windows checkout), so local ticket commits reach WSL with `git pull --ff-only win n0-fds` without pushing.
- First pyJVM runs on this host: L-min (the nine cases of plan 2.2) in WSL at 133a9ea, default mode, as a local pre-ticket-2 reference for Ubuntu 24.04/glibc 2.39: 3.15 9/9 PASS, 3.14 9/9 PASS, 3.13 8 PASS + `io_memory` version-gated skip. No differences from the B0 expectation. Log: `E:\pyjvm-work\lmin-133a9ea.log`.

### 2026-11-21: N0 ticket 2 (`PosixNative` foundation, `PosixErrnoText`, host check, Windows class-loading test) done
- Implemented by a Sonnet subagent: `PosixNative` gains `fn`/`Tl`/`tl()`/`errno`/`osError`/`strerror`/`nativeAlloc`/`nativeFree`/package-private `rethrow`/`requireSupportedHost()` (not called yet); `setenv`/`unsetenv`/`fchmod` use them; new data-only `PosixErrnoText` (0..133, generated on glibc 2.39 by `tools/gen_posix_tables.py`; index 0 = "Success" as CPython's `os.strerror(0)` on Linux, not the ticket's "Unknown error 0"); `PosixModule.strerror` delegates on POSIX; new `test_windows_never_loads_posix_ffm` (shown failing with a deliberate `PosixErrnoText` reference, then passing).
- Review (Opus subagent): approve with nits, no blockers. Fixed: `nativeAlloc` asks malloc for at least 1 byte (malloc(0) may return NULL); plan 1.4 and ticket 2 text updated for glibc 2.39 and "Success".
- **Acceptance:**
  - Windows: javac release 25 OK; methodsize 0 of 4709 over 8000; `test_import_runtime.py` + `test_licenses.py` 9 passed (incl. the new test); W-min 3.15 lane 7/7 PASS (`native_stdlib_modules` is a directory case: run it as `tests/conformance/native_stdlib_modules`, a bare name runs nothing).
  - Linux (WSL, ticket diff applied to `~/pyjvm-n0`): L-min + `oserror_errno_subclass`, `oserror_aliases`, `os_putenv_child` on 315/314/313 all PASS (3.13 `io_memory` version-gated) except `signal_basic`, which failed on all three lanes in that batch but then passed 9/9 when rerun alone (recorded as flaky in `work/n0/baseline.md`; the failing output was not kept). `os.strerror(0..135)` and `os.strerror(-1)` under pyJVM equal CPython on all three lanes (`E:\pyjvm-work\t2_strerror_check.py` run as a conformance case).
- Lessons: a WSL job started with `setsid nohup ... &` from `wsl -e bash -c` dies when that call returns unless the call lingers (`sleep` a few seconds before returning); `conf_cases.sh` prints only the last three lines per case, so failures lose their diff (consider keeping the full output of failures).
- **Next:** ticket 3 (`PosixFds` core and the `IoFd` dispatch, opt-in). Implementer tier per plan: **opus**.
- Committed as `1be59cb` (local), plus `c778d9e` removing a stray `uv.lock` (now in `.git/info/exclude`); WSL `~/pyjvm-n0` synced to `c778d9e`.

### 2026-11-21: N0 ticket 3 started
- Opus implementer subagent working uncommitted in `E:\pyjvm` (tests Linux via `git diff --output` patch applied to `~/pyjvm-n0`). Review by a fresh Opus subagent follows, then acceptance as in the plan.

### 2026-11-21: N0 ticket 3 (`PosixFds` core, `IoFd` dispatch, opt-in) done
- New `PosixFds` (kernel descriptors: open with O_CLOEXEC and DELETE_ON_CLOSE masked, close forget-first never retried, dup via F_DUPFD_CLOEXEC, single-syscall read/write with the 1.6 pre-wait/EINTR/re-copy rules, lseek/seekable/size/isDir/fstatRaw/ftruncate/fsync/isatty/valid, adopt/forget/gen); `IoFd.KERNEL` (opt-in `PYJVM_POSIX_FDS=kernel`, always false on Windows) with one guard per method plus `checkOpen`/`isDir`; `IoFile`/`IoBuffered` call sites and 64 KiB pipe hint; visibility only in `SignalModule.isMain` and `PosixModule.cwd`; `tests/test_posix_fds.py`.
- Review (fresh Opus): approve with nits. Fixed: `os.read(fd, 0)` now reaches `read(2)` (EBADF like CPython); `IoFile.init` closes the new descriptor if the `isDir` fstat raises (fd leak; a change beyond the ticket's "two call sites", recorded in the plan); restored a dropped space in `IoFd.get`; new uncaught-exception exit test; the Windows class-loading test sets `PYJVM_POSIX_FDS=kernel`. Recorded in the plan: `SelectModule` raises IllegalStateException in kernel mode until ticket 10; an unsupported host gives ExceptionInInitializerError (revisit at ticket 5). Known gap kept: `io.FileIO(dirfd)` error filename is None (CPython: the int), in both modes.
- **Acceptance (after the fixes):** Windows: javac OK; methodsize 0 of 4736; `test_import_runtime.py` + `test_licenses.py` 9 passed; W-min 3.15 7/7. Linux default mode: L-min all PASS on 315/314/313 (3.13 `io_memory` gated) except `signal_basic`, see next item. Linux kernel mode: `test_posix_fds.py` 5 passed; `io_files io_memory encoding_defaults io_codecs_basic os_putenv os_platform` PASS on three lanes (3.13 `io_memory`/`io_codecs_basic` gated); `t3_check.py` differs from CPython only on the known `FileIO(dirfd)` filename line.
- **`signal_basic` explained:** the ticket 2/3 batch failures were the launch environment, not the runtime. Jobs started as `setsid nohup ... &` from a non-interactive bash inherit SIGINT as SIG_IGN; CPython keeps it (`getsignal(SIGINT) is default_int_handler` -> False), pyJVM does not. `conf_cases.sh` and `linux_gates.sh` now reset SIGINT with the perl trick before every run; confirmed PASS in a SIG_IGN shell. The pyJVM gap (inherited SIG_IGN ignored) is added to ticket 8. `work/n0/baseline.md` updated.
- **Next:** ticket 4 (`os` descriptor functions on the kernel: fstat, fchmod, flags, ids, umask; opt-in; Sonnet tier).
- Committed as `aa504c4` (local); WSL synced.

### 2026-11-21: N0 ticket 4 (`os` descriptor functions on the kernel, opt-in) done
- Implemented by a Sonnet subagent: new `PosixOsFds.install` (registered by one line at the end of `PosixFiles.install` when `IoFd.KERNEL`) overwrites close/read/write/lseek/ftruncate/fsync/fdatasync/dup/isatty/fstat/fchmod, get/set_inheritable, get/set_blocking, umask, getuid/geteuid/getgid/getegid, getppid, get_terminal_size (ioctl TIOCGWINSZ); `PosixFds` gains the single `statResult` builder (unsigned uid/gid/mode, dev/ino/rdev as BigInteger above 2^63 in tuple and fields, ns times), per-call 144-byte confined fstat buffer, fcntl get/set (read-modify-write, set only on change, -1 checked), fdatasync, winsize; `SelectModule.ready` interim kernel line; `PosixNative.fnNoCapture` package-private; new case `os_fd_flags`. `get_terminal_size` success path checked by hand under `script` with a 101x29 pty: equals CPython. No POSIX kernel-mode path reaches `IoFd.get` any more (remaining callers: nio branches, overwritten functions, Windows).
- Review (fresh Opus): approve with nits. Fixed: `os.read` converts the descriptor before the length (OverflowError first), `os.isatty(2**40)` raises OverflowError, `set_inheritable` takes a C int (None -> TypeError), `fchmod` mode overflow raises instead of truncating; checked against CPython by `E:\pyjvm-work\n0\t4_nits.py` (kernel mode, 3.15 and 3.13 PASS). Recorded gaps: times past year 2262 overflow the ns long; the >= 2^63 inode path has no runtime test.
- **Acceptance:** Windows: javac OK; methodsize 0 of 4778; `test_import_runtime.py` + `test_licenses.py` 9 passed; W-min + `os_fd_flags` 3.15 7/7 plus `native_stdlib_modules` 1/1. Linux kernel mode: `os_fd_flags io_posix os_fchmod os_terminal_size` PASS on 315/314/313 (rerun after the nit fixes); L-min PASS on three lanes; `test_posix_fds.py` 5 passed. Linux default mode: L-min equals baseline; `os_fd_flags` FAILS there on all lanes, as the plan expects (set_inheritable/set_blocking are no-ops in nio mode).
- **Next:** ticket 4b (path stat on the kernel: `os.stat`/`lstat`/`DirEntry.stat` via `fstatat`, one `statResult` builder; Sonnet tier).
- Committed as `1ab030f` (local); WSL synced.

### 2026-11-21: N0 ticket 4b (path stat on the kernel, opt-in) done
- Implemented by a Sonnet subagent: `PosixFds.statPath` (one `fstatat(AT_FDCWD, path, st, follow ? 0 : AT_SYMLINK_NOFOLLOW)` per call, EINTR retry, caller's string in errors, confined Arena and per-call 144-byte buffer), shared `statResult` builder, `pathBytes(arena, func, path)` (function name in the NUL message), `fstat(fd, filename)` so `os.stat(9999)` carries the int; `PosixModule.stat` gains one line after the Windows return; `PosixOsFds` re-registers `stat`/`lstat` (int fd incl. True, follow_symlinks, dir_fd NotImplementedError, 3.6 TypeErrors, fd+follow_symlinks ValueError as CPython); new case `os_stat_agree`.
- Review (fresh Opus): **approve**, no blockers or medium findings; timestamps confirm Windows checks ran on the final Java, the WSL patch equals the tree.
- **Acceptance:** Windows: javac OK; methodsize 0 of 4791; `test_import_runtime.py` + `test_licenses.py` 9 passed; W-min + `os_stat_agree` 3.15 7/7; `native_stdlib_modules` 1/1. Linux kernel mode: `os_stat_agree io_posix os_fd_flags os_fchmod os_platform` and L-min PASS on 315/314/313; pytest kernel mode (3.13 venv): `test_posix_fds.py` 5 passed (103 s), `test_import_runtime.py` 4 passed 1 skipped (102 s), `test_stdlib_jar.py` 10 passed (286 s). Linux default mode: L-min all PASS (equals baseline).
- **Follow-ups (low, recorded, not fixed):** `os.stat`/`os.lstat` in kernel mode ignore unknown keywords and extra positionals (CPython: TypeError; same as the shared lambdas before); an object with `__index__` is not accepted as an fd; a failing `os.stat(True)` names `1` not `True` as filename. Pre-existing gaps found while writing the case (not N0): no `os.makedev`; no `DirEntry.is_junction`, so `shutil.rmtree` fails on POSIX.
- No before/after timing of the stat hot path yet; ticket 5 records cold-compile timing and ticket 12 measures performance.
- **Next:** ticket 5 (flip the default to kernel mode; W-full and L-full against the baseline; the first full gates on this machine). Needs `~/cpython` in WSL for the strict lane/probe (not yet set up).
- Committed as `eb841db` (local); WSL synced.

### 2026-11-21: N0 ticket 5 started
- WSL `~/cpython`: blobless sparse clone (Lib only) at `5b28ebd`, all 60 probe/strict manifest files present.
- Sonnet subagent running: cold-compile timing before/after the flip (3 runs each, Linux), flip `IoFd.KERNEL` to default-on (`nio` = rollback), L-full (pytest, methodsize, conf 315/314/313, strict) and W-full, nio rollback L-min, name-by-name comparison with `work/n0/baseline.md`; any new failure is rerun in nio mode to separate host differences (this host is Ubuntu 24.04, the baseline was 22.04) from kernel-mode regressions.

### 2026-11-21: N0 ticket 5 paused (low memory, then PC restart)
- The ticket 5 subagent was stopped on request (system low on memory); the PC was then restarted. It left no report.
- Uncommitted in `E:\pyjvm`: the flip (`IoFd.KERNEL = !WINDOWS && !"nio".equals(PYJVM_POSIX_FDS)`) and `tests/test_posix_fds.py` (explicit kernel setting dropped, new nio round-trip test). Not reviewed, no gates run on it from the Windows side; no run lock left behind.
- Unknown: whether the cold-compile timing (before/after) or any Linux gate finished; check `~/pyjvm-work/logs` in WSL before rerunning. WSL `~/pyjvm-n0` may hold a partly applied patch: reset it to `eb841db` before resuming.
- **Resume:** redo ticket 5 from step 1 (timing), with the existing diff as the flip.
- WSL check after the restart (WSL `~/pyjvm-n0` has the same uncommitted flip, at `eb841db`; nothing running; no lock). The agent got through most of L-full on the flipped tree before it was stopped. Logs are in `~/pyjvm-work/logs/pyjvm-n0-eb841db/`:
  - pytest 140 passed, 3 skipped (13m42s); methodsize 0 of 4791; strict 808 PASS, 0 FAIL (32 units).
  - Conformance 3.15: 394/3 (`time_struct_time_and_strftime`, `zlib_streams`, and one directory `main.py`). 3.14: 381/1 (time only). 3.13: 371/2 (time, plus the same `main.py`).
  - Known-failing per baseline: time (all lanes), `zlib_streams` (3.15). `threading_imports` (a 3.13 baseline failure) now passes.
  - **New:** the directory case failing on 3.13 and 3.15 is almost certainly `import_runtime_recompile` (its output has `rc_mod.py rc_pkg`). CPython stops after `3 True`; pyJVM prints three more lines (`pkg first`, `second, longer`, `rc_mod.py rc_pkg`). 3.14 passes. It may be stat/mtime-related in kernel mode, or timing-flaky. Not yet rerun under `nio`.
  - Cold-compile timing: the per-run numbers lived only in the agent's context and are lost (`coldtime/*/out.txt` has only output). Directory timestamps suggest about 5 min per unittest_basic cold run both before and after; rerun properly (3+3) before committing.
- Not done: nio-rollback L-min, W-full, the per-case comparison write-up, review.

### 2026-11-23: N0 ticket 5 resumed
- The "new" failure was `import_runtime_recompile`, and it was the reference side: CPython fails it about half the time (`ModuleNotFoundError: No module named 'rc_pkg'`, 3.13 and 3.15) because FileFinder's cached listing of the temp root misses a directory created in the same mtime tick. Fixed in the test by dropping root's cached finder (`sys.path_importer_cache.pop(root, None)`) before `import rc_pkg`: CPython 10/10 on 3.13 and 3.15, pyJVM PASS on three lanes (kernel mode). `importlib.invalidate_caches()` was tried first, but fails on pyJVM 3.15 (functions lack `__builtins__`): logged as open item 16.
- Cold-compile timing rerun (`work`-side script `E:\pyjvm-work\n0\t5_coldtime.sh`): unittest_basic on 3.15 with fresh caches, nio and kernel interleaved, 3 runs each; results in WSL `~/pyjvm-work/coldtime2/times.txt`.
- Cold-compile timing (D1(b) check): unittest_basic 3.15, fresh caches, interleaved: nio 279.5 / 277.5 / 277.2 s, kernel 280.1 / 280.1 / 281.7 s: **+0.9%** (stop line +15%).
- nio rollback L-min on Linux (`PYJVM_POSIX_FDS=nio`, L-min + `import_runtime_recompile`, three lanes): 29 PASS, 1 version-gated skip.
- Review (fresh Opus): **approve with nits**, all three fixed: `_run_pyjvm` drops an inherited `PYJVM_POSIX_FDS` and the kernel round-trip test deletes it (a shell with `nio` exported no longer turns the kernel tests into nio tests); new `test_nio_rollback_is_really_nio` (under nio the `/dev/null` descriptor is not the kernel's, so the rollback is proven active, not just passing); the Windows class-load test comment now says any value but `nio` selects kernel on POSIX. Reviewer confirmed the recompile test fix is sufficient (the sub-package finder is created after `sub.py` exists; the reload relies on a size change, as `rc_mod` does). Linux `test_posix_fds.py` 7 passed, plain and with `PYJVM_POSIX_FDS=nio` exported.
- The first W-full attempt died with the app restart at about 20:22 (stale lock removed after checking its PID was gone); relaunched through WMI so it is not in the app's process tree.
- **W-full (Windows, flipped tree):** pytest 134 passed, 10 skipped, 0 failed (15:06; the 7 Linux-only `test_posix_fds` tests skip); methodsize 0 of 4791; conformance 3.15 397/0/3, 3.14 382/0/18, 3.13 373/0/27. Equals the Windows baseline (no failures). No hs_err files.
- **Comparison by case name (Linux L-full vs `baseline.md`):** failing sets 3.15 {time_struct_time_and_strftime, zlib_streams}, 3.14 {time_struct_time_and_strftime}, 3.13 {time_struct_time_and_strftime}: each equal to or smaller than the baseline (`threading_imports` on 3.13 now passes; `import_runtime_recompile` was the flaky test, fixed). pytest 140 passed 3 skipped (the flaky cache test passed); strict 808/0. Host note: Ubuntu 24.04 here vs 22.04 at baseline.
- **Ticket 5 done.** Kernel descriptors are now the default on Linux.
- **Next:** ticket 6 (per plan).

### 2026-11-23: N0 ticket 6 started
- Committed ticket 5 as `205393b` (local); WSL synced.
- Sonnet subagent implementing ticket 6 (pipe, pipe2, dup2, pread, pwrite, closerange, readinto, O_*/SEEK_* constants in kernel mode; posix branch of `os_pipe`; nio-mode `hasattr(os, "pipe")` False test). Acceptance: os_pipe + os_fd_flags on three Linux lanes (threaded part 5x), L-min, test_posix_fds, os_pipe on three Windows lanes unchanged, W-min, methodsize.

### 2026-11-23: N0 ticket 6 (new descriptor API) done
- Implemented by a Sonnet subagent: `PosixFds.pipe` (pipe2, both ends adopted, nothing on failure), `dup2` (dup2 / dup3 O_CLOEXEC, adopt fd2 only on success and fd != fd2, no EINTR retry), `pread`/`pwrite` sharing `readCore`/`writeCore` with read/write (no awaitReady), `closeRange` over the numbers listed in `/proc/self/fd` (forget + close, errors ignored); `PosixOsFds` registers pipe, pipe2, dup2, pread, pwrite, closerange, readinto (3.14+) and the 11 O_*/SEEK_* constants; posix branch of `os_pipe` (Windows branch textually unchanged; threaded 200 000-byte stream four ways); `test_posix_fds` nio test (none of the new functions registered under nio).
- Plan corrections: `os.readinto` is 3.14+, not 3.15. dup2 argument checks follow Argument Clinic order (count, missing, unexpected, name-and-position).
- Review (fresh Opus): **approve with nits**. Fixed: dup2 counts keywords in "takes at most 3 [keyword ]arguments (N given)"; readinto rejects a non-contiguous memoryview (both in `os_pipe`, measured on CPython 3.13-3.15).
- **Accepted design risk (plan section 6 item 7), worth knowing:** `os.closerange(3, 1024)` (daemonise / pre-exec idiom) also closes the JVM's own descriptors (classpath jars, epoll), so later class loading can fail and a stale JVM close can hit a reused number. CPython is safe only because the interpreter holds almost no descriptors. Possible mitigation for later (a decision, diverges from CPython for inherited fds): skip generation-0 numbers above stdio.
- **Follow-ups (low, not fixed):** `os.readinto(fd, memoryview(array('i', ...)))` is rejected (CPython accepts); `closerange` raises OSError if `/proc/self/fd` cannot be listed (CPython never raises); `pread` caps length at 1 GiB (short read) where CPython raises MemoryError for 2**40, same as `os.read`.
- **Acceptance:** Linux `os_pipe` + `os_fd_flags` on 315/314/313 (after the review fixes too); `os_pipe` 5x on 3.15 incl. the threaded part; L-min 26 PASS 1 version-gated skip; `test_posix_fds.py` 8 passed. Windows `os_pipe` three lanes (unchanged), W-min 3.15 + `native_stdlib_modules` PASS, methodsize 0 of 4811, `test_import_runtime` + `test_licenses` 9 passed. No hs_err files. BrokenPipeError line passes (JVM survives SIGPIPE, ticket 1 confirmed).
- **Next:** ticket 7 (finalizer close guard, descriptor generations).

### 2026-11-23: N0 ticket 7 started
- Committed ticket 6 as `73a905e` (local); WSL synced.
- Opus subagent implementing ticket 7 (finalizer close guard: `GcFinalizable` del-depth counter, `IoFile.St.gen`, a close reached from `__del__` skips when the number's generation changed). Acceptance: two new `test_posix_fds` tests (shown failing without the guard), test_threads_stress and the `__del__`/gc.collect cases on Linux and Windows 3.15, L-min, W-min, methodsize.

### 2026-11-23: N0 ticket 7 (finalizer close guard) done
- Implemented by an Opus subagent: `GcFinalizable` per-thread `DEL_DEPTH` + `inDel()` around the `__del__` fetch-and-call; `IoFile.St.gen` (set in `init` after the fd is final, `IoFd.KERNEL ? PosixFds.gen(fd) : 0`); helper `IoFile.staleInDel(s, fd)` guards both `close()` and the re-init close. Windows/nio short-circuit on `IoFd.KERNEL` (PosixFds never loads there). PosixFds unchanged.
- Adopt sites: open, dup, pipe (pipe/pipe2), dup2 target (not when fd == fd2). Forget before close(2): close, closeRange. Nothing else creates descriptors.
- **Plan correction:** the plan's test order (close fd, reopen, `del f`) makes CPython's own finalizer close fd2. Test reordered to close, `del f`, reopen, `gc.collect()`: CPython's close fails with EBADF, pyJVM's late finalizer must skip. Tests compare CPython and pyJVM output.
- Review (fresh Opus): **approve with nits**. Done: `staleInDel` javadoc states the dup2 difference and the unguarded flush; test comment on `fd2 == fd`.
- **Follow-ups (not fixed):** (1) only close(2) is guarded: a buffered writer dropped after its fd was closed and reused flushes its pending bytes into the new descriptor at finalization (CPython flushes at the drop and gets EBADF). Fix idea: skip the flush when the raw file is stale inside `__del__`. (2) Deliberate: after `os.dup2(g, f.fileno())`, a `__del__`-reached close of `f` leaves the target open (CPython closes it). (3) Unchanged: a generation-0 number (inherited, never adopted) closed behind the object and reused by the JVM is still closed by the finalizer.
- **Acceptance:** Linux: `test_posix_fds.py` 10 passed (stale test fails without the guard: EBADF on `fstat(fd2)`; rerun after the review edits: 10 passed); the 7 `__del__`/gc cases on 3.15 PASS; L-min 26 PASS 1 version-gated skip; `test_threads_stress.py` 2 passed with `PYJVM_STRESS=1` (it skips without it). Windows 3.15: the 7 cases PASS, W-min + `native_stdlib_modules` PASS, `test_threads_stress.py` 2 passed (stress on), methodsize 0 of 4815, `test_import_runtime` + `test_licenses` 9 passed. No hs_err files.
- **Next:** ticket 8 (signals: pre-wait slicing, EINTR dispatch, POSIX wakeup fd; also the inherited SIGINT SIG_IGN gap).

### 2026-11-24: N0 ticket 8 started (owner: "start ticket 8 and keep going")
- Committed ticket 7 as `0b71060` (local); WSL synced.
- Opus subagent implementing ticket 8 (signals: `awaitReady` pre-wait slicing, EINTR dispatch, POSIX `set_wakeup_fd` + `writeWakeupPosix`, inherited SIGINT SIG_IGN kept). New case `signal_blocking_io`, pytests for the wakeup warning header and SIG_IGN. Plan: continue through ticket 13 the same way; ticket 14 stays deferred (needs the owner's go-ahead after N1).

### 2026-11-24: N0 ticket 8 (signals) done
- Implemented by an Opus subagent. `PosixFds.awaitReady` was already complete from ticket 3 (read/write paths; not pread/pwrite); its first slice is now a 0 ms probe, then 50 ms slices. New `PosixFds.checkWakeupFd`, `writeByteNoThrow` (one write(2), EINTR retried as CPython's `_Py_write_noraise`); `PosixNative.sigintIgnored()` (libc sigaction, 152-byte struct). `SignalModule`: inherited SIGINT SIG_IGN kept (kernel mode, read at the first `_signal` import); POSIX `set_wakeup_fd`; `deliver` -> `writeWakeupPosix` (lane header, warn rule `warn || errno != EAGAIN`). Windows `writeWakeup` and the WIN branch textually unchanged.
- New case `signal_blocking_io` (a)-(e); pytests: wakeup warning header per lane, inherited SIGINT disposition under perl (IGNORE/DEFAULT) vs CPython.
- **Plan deviations:** first slice 0 ms (with 50 ms, case (e) `elapsed < 0.05` fails: every non-blocking read on the main thread waited one slice); wakeup write retries EINTR (CPython does).
- Review (fresh Opus): **approve with nits**. Done: comment on the SIGINT limit; `writeByteNoThrow` uses a call state in its own confined arena (the JDK runs each signal handler on a fresh thread, so `tl()` allocated a 64 KiB Tl per signal).
- **Follow-ups (not fixed):** (1) after an inherited SIG_IGN, `signal.signal(SIGINT, h)` updates `getsignal` but HotSpot never installs an OS handler: Ctrl-C/outside kill stays ignored (in-process signals work). (2) the wakeup error report goes straight to `System.err` (not `sys.stderr`/unraisablehook, no traceback). (3) an EINTR retry in `readCore`/`writeCore` does not re-run `awaitReady`; a large blocking pipe write past the POLLOUT probe is uninterruptible (design limit, docs in ticket 13). (4) nio rollback still installs `default_int_handler` over an inherited SIG_IGN (deliberate). (5) `bytes([signal.SIGUSR1])` raises TypeError in pyJVM (IntEnum in `PyRuntime.byteValue`); separate bug. (6) case (e)'s `< 0.05` is tight under load.
- **Acceptance:** Linux three lanes `signal_blocking_io`, `signal_basic`, `select_files` + L-min: 3.15 10/10, 3.14 10/10, 3.13 9 PASS + `io_memory` version-gated skip; `signal_blocking_io` 3 more runs on 3.15 PASS; `test_posix_fds.py` 13 passed. Case (b) evidence: with the write pre-wait removed the main thread sat in `pipe_write` for ~3 min against a 0.2 s timer. Windows 3.15: W-min 6/6 + `native_stdlib_modules`, all 13 `asyncio_*`/`overlapped_*` PASS (as the t5 baseline), `signal_blocking_io` PASS (prints `nt`), methodsize 0 of 4819, `test_import_runtime` + `test_licenses` 9 passed.

### 2026-11-24: N0 ticket 9 (non-blocking `_io`) done
- Committed ticket 8 as `7f36804` (local); WSL synced.
- Implemented by an Opus subagent. `PosixFds.readOrNull`/`writeOrNeg` (readCore/writeCore take an EAGAIN flag; pre-wait and EINTR unchanged); `IoFd.readOrNull`/`writeOrNeg` (off the kernel: plain `read`/`write`, so every new branch is dead on Windows/nio). `IoFile` read/readinto/write -> None, readall partial or None. `IoBuffered`: FileOps on the new calls, `fill` -1 on would-block (0 = EOF), read/readAll None if nothing, read1/peek/readline `b''`, `flushWrite` returns a boolean with `flushOrRaise` for the raising callers, `BlockingIOError` with `characters_written`. `ObjOps`, `IoText` unchanged.
- New case `io_nonblocking` (the 3.6 lines plus a 70 000-byte partial write checked byte for byte and `print` over a full pipe).
- **Plan deviation:** `writeBytes` follows CPython's `_io__Buffered_write_impl` (buffer what fits; raise only when the rest does not fit) instead of "always raise"; measured anchors (8, 65552) match CPython.
- Review (fresh Opus): **approve with nits**. Done: `readinto1` returns None on would-block (was 0), line added to the case (CPython None on all lanes).
- **Follow-ups (not fixed):** (1) `TextIOWrapper.read()` on an empty non-blocking pipe gives the 3.13 TypeError on all lanes (3.14+: `BlockingIOError: Read returned None.`); lane-gated fix in `IoText.read`. (2) the case's partial-write counts assume a 64 KiB pipe (true on x86-64 Linux unless pipe-user-pages-soft is exhausted). (3) pre-existing, unreachable on the kernel: a raw write returning 0 leaves `wlen > 0` and `writeBytes`' short-write branch overwrites `wbuf` from 0.
- **Acceptance (implementer):** Linux three lanes × 12 cases (io_nonblocking, io_files, io_memory, io_posix, os_pipe, io_codecs_basic, encoding_defaults + rest of L-min): 34 PASS, 2 version-gated skips (3.13 io_memory, io_codecs_basic); `signal_blocking_io` 3.15 PASS; `test_posix_fds` 13 passed. Windows three lanes × 7 cases 19 PASS, 2 version-gated skips; W-min 3.15 + `native_stdlib_modules` PASS; methodsize 0 over 8000; `test_import_runtime` + `test_smoke` + `test_licenses` 10 passed. Recheck after the readinto1 fix: Linux io_nonblocking, io_files, io_posix, os_pipe three lanes 12 PASS; Windows 3.15 io_files, io_memory, io_codecs_basic, io_nonblocking PASS; methodsize 0 of 4828.

### 2026-11-24: N0 ticket 10 (select.select / select.poll on the kernel) implemented, uncommitted
- New `PosixSelect` (FFM `select(2)`/`poll(2)`, fd_set bit helpers) and `PosixSelectModule` (module, shared slice/EINTR wait loop); `SelectModule.create` returns it behind `IoFd.KERNEL` after the Windows return; `fdOf`/`seq`/`timeoutType` package-private. New case `select_pipes`; nio pytest in `test_posix_fds.py`.
- Measured on 3.13/3.14/3.15: 3.14 takes the 3.15 poll-mask error texts (`Cannot convert negative int`, `'float' object cannot be interpreted...`) but the 3.13 timeout texts and `poll(2**31)` OverflowError, so masks gate on `atLeast(3, 14)` and timeouts on `atLeast(3, 15)`.
- Deviations: CPython texts for `select.select() takes no keyword arguments`, `poll.poll() takes no keyword arguments`, `poll expected at most 1 argument`, NaN/overflow timeouts (`Invalid value NaN`, `timestamp out of range for C PyTime_t`), `__repr__` of poll objects. Not fixed: a `fileno()` returning a non-int gives the 3.13 text on 3.15 (in `SelectModule.fdOf`, untouched).
- Committed ticket 9 as `ecbd575` before this (local). Implemented by a Sonnet subagent.
- Review (fresh Opus): **approve with nits**. Done: `poll()` with a negative fraction (-0.5, -1e-9) waits for ever (was a zero wait; CPython rounds away from zero); `poll(-2**40)` raises `OverflowError: timeout is too large` on 3.13/3.14 (3.15 waits for ever); one poll object waited on from two threads raises `RuntimeError: concurrent poll() invocation`, and the registration map is synchronized. Lines added to `select_pipes` (CPython checked on three lanes).
- **Follow-ups (not fixed):** `fileno()` non-int text on 3.15 (`SelectModule.fdOf`); wrong argument counts to `register()` differ in text; bool fds accepted without CPython's RuntimeWarning; the case's `os.dup2(r5, 1023)` needs RLIMIT_NOFILE >= 1024 (HotSpot raises it).
- **Acceptance (after the review fixes):** Linux three lanes `select_pipes`, `select_files`, `signal_basic` + L-min + `io_nonblocking`: 32 PASS, 1 version-gated skip (3.13 io_memory); 3.15 `signal_blocking_io` + `select_pipes` ×2 more PASS; `test_posix_fds.py` 14 passed. Windows three lanes `select_files`, `select_pipes` (prints `nt`), `signal_basic`, `io_files` 12 PASS; methodsize 0 of 4857. Implementer's earlier Windows run: W-min 3.15 6/6 + `native_stdlib_modules` PASS, `test_import_runtime` + `test_licenses` 9 passed.

### 2026-11-24: queue after N0 (owner: "queue up n1-n6")
Order (from `work/native_modules_plan.md` section 4), each phase planned by a Fable agent into `work/nX_plan.md` (N0 style), then ticket by ticket (implementer at the plan's tier, fresh Opus review, fixes, log here, one local commit per ticket, never pushed):
1. N0 tickets 11-13 (in flight). Ticket 14 stays deferred until N1 passes a full gate cycle.
2. **N1** processes (`_posixsubprocess` on posix_spawn, waitpid/kill/sysconf, `os.posix_spawn`); then `putenv_child_plan.md` stage 2. Plan being written now (`work/n1_plan.md`).
3. **N2** `fcntl` + `termios` (+ `os.openpty`/`ttyname`), `resource`, `pwd`, `grp` (replace the StubModules shells and their fake values).
4. **N3** POSIX `_socket` (+ `SocketCommon` shared with Windows); with N1 gives asyncio's selector loop on Linux.
5. **N5 remainder**: `_codecs_iso2022` (iso2022_jp/_1/_2/_2004/_3/_ext, iso2022_kr). N4 is done.
6. **N6**: `_sqlite3` (`work/sqlite3_plan.md`), `_ctypes` (`work/ctypes_plan.md`, needs the R2-01 loader), `_curses` (`work/curses_plan.md`, needs N0 + N2).
Branch per phase (`n1-procs`, ...) off the previous phase's tip, unless the owner says otherwise. Questions for the owner are collected under "Queued questions" below rather than blocking.

#### Queued questions (owner)
- Q1 (N0 plan section 6 item 7): should `os.closerange` skip numbers pyJVM never handed out (generation 0, above stdio), to protect JVM-owned descriptors? Today it closes them, like CPython. **Answered 2026-11-24 (revised): protect them.** `os.closerange`/`closefrom` skip numbers > 2 that pyJVM never adopted (generation 0: JVM-owned or inherited); an explicit `os.close(fd)` still closes anything. Implement in ticket 12 (with a pytest: an inherited/unadopted fd survives `closerange`, an adopted one is closed, `os.close` on the unadopted one works); document the rule and the inherited-descriptor consequence in ticket 13.
- Q2: push `n0-fds` / merge to `main` after ticket 13's full gates? **Answered 2026-11-24: yes to both** (only once ticket 13's L-full and W-full pass).

### 2026-11-24: N1 plan written; WSL incident
- Fable planner wrote `work/n1_plan.md` (tickets 0-12: branch/baseline, spike S2, sysconf/confstr, wait family + kill/killpg, spawn core + `os.posix_spawn[p]` (opus), blocking waits vs signals + `pidfd_open` (opus), `fork_exec` success (opus) and error protocol (opus), wait3/wait4 + struct_rusage, putenv stage 2, `os.system` (optional), CPython test triage (opus), docs + gates). Evidence and draft cases in `pyjvm-work\n1\`. Decisions: posix_spawn via FFM; preexec_fn/user/group/extra_groups/umask raise; parent writes CPython's errpipe record; emulated cwd becomes a chdir file action; main-thread waits on pidfd + 50 ms poll slices.
- **Incident (~03:43):** a planner measurement script called `os.killpg(1, 15)` = `kill(-1, SIGTERM)` in WSL and killed every `ubuntu` process (WSL restarted), including N0 ticket 11's Linux run (to be redone) and possibly other WSL work of the owner's. The plan now has safety rules (its section 2.3); briefs for N1 agents must repeat them: never signal pid <= 1 or a process group not created by the test.
- Queued owner questions (N1): Q3 after a failed spawn, return a stand-in child exiting 255 (planner's recommendation, matches CPython's returncode) or own pid/ECHILD? Q4 include `os.system`? Q5 reference uv CPython builds lack `POSIX_SPAWN_CLOSEFROM` and reject `setsid=True`: match the reference build or glibc's full surface? Q6 `sys.executable` is "pyjvm" (blocks most of `test_subprocess`): build a launcher? Branch: `n1-procs` off `n0-fds` (per the queue rule).
- **N1 answers (owner, 2026-11-24):** Q3 stand-in child exiting 255 after a failed spawn; Q4 include `os.system`; Q5 match the reference CPython build's posix_spawn surface (no `POSIX_SPAWN_CLOSEFROM`, `setsid=True` rejected as it does); Q6 no launcher in N1 (record blocked `test_subprocess` tests in triage; launcher is a separate later task).

### 2026-11-24: N0 ticket 11 (`select.epoll`) done
- Implemented by a Sonnet subagent: `PosixSelect.epollCreate/epollCtl/epollWait` (packed 12-byte event, `data` unaligned at 4, dummy event for DEL); `PosixSelectModule`: 14 `EPOLL*` constants (`EPOLLWAKEUP` 3.14+), sealed `select.epoll` (`fromfd`, close/closed/fileno, register/modify/unregister/poll, context manager), state `Ep {AtomicInteger fd; gen}` with a `Reaper` on one lazy daemon Cleaner (`pyjvm-epoll-cleaner`) that closes only when the generation is unchanged; `fromfd` not adopted; maxevents -1 -> 1023, > INT_MAX/12 -> EINVAL, buffer capped at 65536 events. New case `select_epoll`.
- **Plan correction:** measured check order for register/modify/unregister converts fd and mask before the closed check (plan guessed the reverse).
- Review (fresh Opus): **approve with nits**, all fixed: `reachabilityFence(self)` in `epPoll`/`ctl` (the Cleaner could close the fd mid-wait once `self` was dead to the JIT); `close()` after `os.close(e.fileno())` swallows EBADF on 3.13/3.14, raises on 3.15; 3.15 DeprecationWarning "integer value out of range" for masks outside [-2**31, 2**32) via Python `warnings.warn` (`WarningsModule.warn` writes to stderr directly, invisible to `catch_warnings`); `fromfd(n < -1)` raises `OSError(0, 'Error')` (not in the case: CPython's errno there is stale).
- **Acceptance:** Linux three lanes `select_epoll`, `select_pipes`, `select_files` + L-min PASS (3.13 io_memory version-gated skip), `select_epoll` 3/3 + 3/3 on 3.15 (before and after fixes), `test_posix_fds` 14 passed (the Linux run killed by the 03:43 incident was redone from scratch). Windows: `select_files`, `select_epoll` (`nt`) three lanes, W-min 3.15 + `native_stdlib_modules`, methodsize 0 of 4888, `test_import_runtime` + `test_licenses` 9 passed. Leak check: 2000 dropped epolls, fd count 8 -> peak 2008 -> 8.

### 2026-11-24: N0 ticket 12 (CPython's own tests, performance, triage) implemented, uncommitted
- Report: `pyjvm-work\n0\cpython_tests.md` (3.15 lane, per-module counts, every failure classified). Owner Q1 done: `PosixFds.closeRange` closes stdio and adopted numbers only (generation 0 above 2 skipped; `os.close` still closes anything); pytest `test_closerange_skips_unadopted_descriptors` (SIGSEGV of the JVM before the change).
- Fixes (each with a conformance line shown failing before): `select.poll` is a function and its type refuses instantiation; `select.select` reads a list live (`select_pipes`); `FileIO(dirfd)` leaves the caller's fd open in kernel mode (`os_fd_flags`); `PosixFds.awaitReady` runs pending handlers first (no eval-loop signal check; `signal_blocking_io` (f)). Tools: `pyjvm_regrtest`/`run_cpython_test` take repeated `-k`, `--save`, and survive unformattable tracebacks.
- Timings kernel vs nio: copy +5.4%, lines -14%, cold compile +2.5%. Checks: L-min + select/io cases three lanes PASS, `test_posix_fds` 15 passed; Windows W-min 3.15 + `native_stdlib_modules` PASS, methodsize 0 of 4890, `test_import_runtime` + `test_licenses` 9 passed.

### 2026-11-24: N0 ticket 12 review fixes (uncommitted)
- **Buffered re-entrancy (important):** ticket 12's `dispatchPending` in `PosixFds.awaitReady` lets a Python handler run inside `IoBuffered.flushWrite`; a handler writing to the same object duplicated bytes and could hit `System.arraycopy` with a negative length. `IoBuffered.B` now has CPython's `ENTER_BUFFERED` lock (`ReentrantLock`): `read`, `read1`/`readinto1`, `readinto`, `peek`, `readline`, `write` (and IoText's direct `writeBytes`), `flush`, `seek`, `truncate`, `close` take it; `detach` takes it around its flush; `tell` does not (as CPython). Same-thread re-entry raises `RuntimeError("reentrant call inside <repr>")`, another thread waits. The exit/path-op `flushQuietly` uses `tryLock` and skips a busy object (no deadlock with a main thread blocked in a pipe write). `flushWrite` never copies a negative length. Shared `_io` code: nio/Windows get the same lock, behaviour otherwise unchanged. New `signal_blocking_io` line (g), test_io `test_reentrant_write_buffered` made deterministic with a full pipe: before the guard pyJVM printed `g ZeroDivisionError` (the handler's write was silently buffered), CPython and pyJVM now `g RuntimeError reentrant call inside <_io.BufferedWriter name=W>`.
- `PosixFds.closeRange`: above 2 a number is closed only if `GEN.remove(fd) != null` (atomic), so a number reopened unadopted by the JVM after the snapshot is left alone; 0-2 still closed unconditionally like CPython (Javadoc says so). `pyjvm_regrtest._exc_info_to_string` fallback uses `_safe_str` (str -> repr -> object.__repr__). `PosixSelectModule` select: comment that only an exact list scans live; a list subclass (PyInstance) is snapshotted, which matches CPython (`PySequence_Fast` passes through exact lists/tuples only).
- **Stale docs for ticket 13:** `work/n0_plan.md` risk 7 ("JVM-owned descriptors can now really be closed ... `os.closerange`") and the ticket 13 checklist item "JVM-owned descriptors closable" are wrong since closerange skips unadopted fds; ticket 13 must document the actual rule (only `os.close` can close them).
- **For N1:** inherited non-CLOEXEC descriptors now survive `closerange(3, MAXFD)` and will leak into spawned children unless the spawn path closes/marks them itself (`close_fds=True` must not rely on `os.closerange`).
- Checks: Linux three lanes signal_blocking_io, signal_basic, io_files, io_posix, io_nonblocking, select_pipes, select_files, os_fd_flags + L-min PASS (3.13 io_memory version-gated skip), `test_posix_fds` 15 passed. Windows: W-min 3.15 (os_pipe, os_platform, io_files, select_files, signal_basic, subprocess_windows) + `native_stdlib_modules` PASS, methodsize 0 of 4895 over 8000 bytes, `test_import_runtime` + `test_licenses` 9 passed. Scripts `pyjvm-work\n0\t12fix_lin.sh`, `t12fix_win.ps1`.

### 2026-11-24: N0 ticket 13 (docs and final gates) done, uncommitted
- Docs: `JVM_BACKEND.md` new section "POSIX native layer" (kernel descriptors, `PYJVM_POSIX_FDS=nio`, FFM conventions, D5 slicing rule with its limits, descriptor generations and the finalizer guard, `closerange` rule, buffered re-entrancy, emulated cwd) and a POSIX pipe-EOF paragraph in "Finalizers and reference-counting timing". Stated limits: about 50 ms signal latency in blocking waits; handlers only at I/O/wait/sleep points, not between bytecodes; a large blocking pipe write is not interruptible; late finalizer close (and the buffered-flush gap); no `fork`; an inherited SIGINT `SIG_IGN` means a later `signal.signal(SIGINT, h)` does not fire on a real Ctrl-C (HotSpot). Plan correction: JVM-owned descriptors are **not** closed by `os.closerange` (owner Q1, ticket 12); only an explicit `os.close(fd)` closes them. Inherited non-CLOEXEC descriptors survive `closerange` and leak into children (N1 must handle `close_fds` itself). Class comments of `IoFd`, `PosixFiles`, `SelectModule` updated (comment-only). `work/n0_plan.md` risk 7 has a dated note. `work/native_modules_plan.md` N0 status plus the `PosixFds.adopt`, chdir-action, `close_fds` and D5 obligations for N1/N3 (the file lives only in the repo's `work/`; there is no `E:\pyjvm-work\native_modules_plan.md`). Placeholder remarks: now Windows-only (`get/set_inheritable`, `get/set_blocking`, `umask`); open items 2 and 4 marked done.
- `STDLIB_STATUS.md` + `tools/stdlib_manifest.json` regenerated in WSL (`tools/stdlib_status.py all` per lane, `-j 1`, under the lock; Ubuntu 24.04, reference interpreters 3.13.18 and 3.15.2); the report's host note (in `tools/stdlib_status.py`) now names the Linux host and says `_socket`/`_posixsubprocess` are still shells. `tests/test_stdlib_status.py` + `test_licenses.py` 10 passed.
- **L-full (WSL, Ubuntu 24.04, tree f9f2de8 + comment edits):** pytest 149 passed, 3 skipped; methodsize 0 of 4895 over 8000 bytes; conformance 3.15 399 passed / 2 failed (`time_struct_time_and_strftime`, `zlib_streams`) / 3 skipped; 3.14 385 / 1 failed (`time_struct_time_and_strftime`) / 18; 3.13 375 / 2 failed (`threading_imports`, `time_struct_time_and_strftime`) / 27; strict 808 PASS, 0 FAIL. Failing sets equal the baseline's (`threading_imports` on 3.13 is a baseline failure that passed at ticket 5 and fails again here: flaky, not rerun in nio mode). All seven new cases PASS on the three Linux lanes.
- **W-full (Windows):** pytest 134 passed, 18 skipped, 0 failed (the Linux-only tests skip); methodsize 0 of 4895; conformance 3.15 401 / 0 / 3, 3.14 386 / 0 / 18, 3.13 377 / 0 / 27. Equals the Windows baseline (no failures); the seven new cases PASS (they print the Windows first line). No hs_err files.
- **Next:** owner's Q2 answer allows pushing `n0-fds` / merging to `main` now that the gates pass (not done here); then N1 (`work/n1_plan.md`). Ticket 14 stays deferred until N1 has passed a full gate cycle.

### 2026-11-24: N0 merged; N1 ticket 0 (branch, evidence, baseline) done
- N0 tickets 12 and 13 committed (f9f2de8, 68a5099); both full gates passed, so per the owner's Q2 answer `n0-fds` was pushed and origin `main` fast-forwarded to 68a5099.
- N1 on local branch `n1-proc` from B1 = 68a5099 (Windows and WSL `~/pyjvm-n0`). Ticket 0: evidence copied unedited into `work/n1/measure` and `work/n1/cases`; `tools/posix_measure_n1.py` (m1..m4 in one file; compare one part per process); `tools/gen_posix_tables.py --conf` (identical on 3.13/3.14/3.15); CPython rerun differs only in pids and `SC_PHYS_PAGES` (machine state); glibc 2.35 step not applicable (gates run on 24.04/2.39). `work/n1/baseline.md` = N0 ticket 13 gates by case name (taken on f9f2de8 + comment/doc-only edits, equivalent to B1; not rerun). Opus review: no important findings; every kill/killpg checked against plan 2.3.
- 2026-11-24, N1 ticket 1 (spike S2) done: `work/n1/spike.md`. All acceptance items as stated (posix_spawn via FFM with actions/attributes, waitpid from another thread, failed spawn leaves no child, environ after setenv, pidfd_open + poll, JDK does not reap FFM children; ProcessBuilder children race with `waitpid(-1)`, 7 of 8 taken by FFM). Children of the JVM: SigBlk 0x4 (SIGQUIT) without SETSIGMASK, SigIgn 0, RLIMIT_NOFILE 1048576. sysconf "no value" errno 0 in 20 000 calls; `Signal.handle(CHLD)` accepted and fires for FFM children. Spawn+wait 0.7-0.85 ms. **Stop condition triggered:** the JDK's `lib/modules` (fd 3) is not close-on-exec, and a JDK directory stream holds a non-CLOEXEC descriptor while open. Lead's plan change (no owner decision needed; it only matches CPython): n1_plan 1.8 now closes the JVM's own inheritable descriptors (gen 0, not CLOEXEC, target under java.home / class path) in every spawn without CLOSEFROM(3); launcher-inherited descriptors still pass through; the directory-stream window is an accepted gap. 1.7e no longer refers to the removed closeRange /proc listing (ticket 4 adds `PosixFds.listFds()`). Opus review: two overstated claims in spike.md corrected.

### 2026-11-24: N1 ticket 2 (`os.sysconf`, `os.confstr`, name tables) implemented, uncommitted
- New `PosixConfNames` (generated by `tools/gen_posix_tables.py --conf`, 134 + 27 names, no FFM), `PosixProc` (handles `SYSCONF`, `CONFSTR`, `ERRNO_LOCATION`; errno zeroed through `__errno_location`, two attempts, 22 twice = `OSError(22)`; `confstr` retries with the returned size), `PosixOsProc.install` (called by the last line of `PosixOsFds.install`), case `os_sysconf`, class list of `test_windows_never_loads_posix_ffm` extended.
- **Plan correction:** the plan says CPython looks names up in its own C table; measured on 3.15, CPython `conv_confname` reads the module's `sysconf_names`/`confstr_names` dict at call time, so user mutations change lookups (a non-int value then gives "configuration names must be strings or integers"). pyJVM does the same; scratch check `pyjvm-work\n1\t2_scratch.py` passes against CPython.
- Until ticket 4 `os_sysconf` differs from CPython in its last line only (`subprocess._USE_POSIX_SPAWN` False vs True).
- 2026-11-24, N1 ticket 2 review fixes (lead): `confName` reads the table with a generic `table[name]` (dict subclasses' `__getitem__`, any failure -> ValueError; AttributeError only when the attribute is missing) and accepts `__index__` objects from 3.14 on (3.13 TypeError; row added to n1_plan 3.8). Checked against CPython on 3.15 and 3.13 (`E:\pyjvm-work\n1\t2_fix.py`: PASS); `os_sysconf` differs on three lanes in its last line only (`_USE_POSIX_SPAWN`, until ticket 4). Windows not rerun after this edit (POSIX-only class).

### 2026-11-24: N1 ticket 3 (wait family, W* macros, kill, killpg, process groups) implemented, uncommitted
- `PosixProc`: handles `waitpid`, `waitid`, `kill`, `killpg`, `getpgid`, `getsid`, `setpgid` (captured errno) and `getpgrp`, `getpid` (no capture); raw wrappers return the result or `-errno`; `waitpid` packs pid<<32 | status and, like `waitid`, retries after EINTR once `dispatchPending()` has run (one call per wait; the main-thread rule of 1.5 is ticket 5). Status and `siginfo_t` buffers are per attempt (confined Arena, zeroed, read only after success; `si_uid` unsigned).
- `PosixOsProc`: constants (`P_*`, `W*`, `CLD_*`, `EX_*`), `waitid_result` (new `PosixStructSeq`: tuple-backed structseq, module in the repr; constructing one from Python is a recorded gap), `waitpid`, `wait`, `waitid` (`None` when `si_pid == 0`), the eight W* macros and `waitstatus_to_exitcode` on C-int semantics, `kill` (own pid through `SignalModule.kill`, signal truncated to 32 bits; everything else libc `kill`), `killpg` (audit `os.killpg`), `getpgid`, `getpgrp`, `getsid`, `setpgid`. `cArg` gives the lane's OverflowError (3.13 "signed integer is greater/less than ...", 3.14+ "C int") and `fixed` the lane's argument-count text. `SignalModule.java` untouched; `os.kill`'s audit event still fires once (AuditEvents wraps after registration).
- Checks: `work/n1/t3_check.py` (the child-free part of `os_wait_kill` + argument errors, lane texts, audit events; creates no child and sends only signal 0 / rejected signal numbers / SIGCONT to its own pid) PASS on 3.13/3.14/3.15 against CPython. Scratch Java harness `pyjvm-work\n1\t3h\T3Harness.java` (calls `PosixProc` and the registered functions against children it spawns through raw FFM: exit codes, WNOHANG, WUNTRACED 0x137f, WCONTINUED 0xffff, WNOWAIT, kill, own-group killpg, ECHILD/ESRCH/EINVAL/EACCES) all ok. `tests/conformance/os_wait_kill.py` is the draft, unchanged; it needs `os.posix_spawn` (ticket 4). New pytest `test_nio_rollback_keeps_the_old_wait_lambdas`.
- 2026-11-24, N1 ticket 3 review fixes (lead): 3.13 text for a C-int argument beyond 64 bits is "C long" for every wait/kill/group function (`cArg`; `cSigArg` removed); plan 3.8 row added and plan 1.3 corrected (`killpg`'s signal is range-checked, only `kill`'s is truncated); `t3_check.py` probes `setpgid(999999999, ...)` instead of 0 and gained four 2**63+ lines. Recorded gaps: `PosixStructSeq` instances (`waitid_result`) cannot be constructed from Python and probably do not pickle/copy or refuse attribute assignment like CPython's structseq; `PosixFiles.fd` turns an `__index__` value beyond 63 bits into TypeError (CPython OverflowError); the `AuditEvents` wrap raises `os.kill`'s event before argument checks (older behaviour).

### 2026-11-24: N1 ticket 4 (spawn core, `os.posix_spawn` / `os.posix_spawnp`) implemented, uncommitted
- New `PosixSpawn` (plan 1.2/1.4): `Plan` of Java values, `spawn(Plan)` -> pid or `-errno` (never raises for an OS error), one confined Arena per call, every buffer allocated before `file_actions_init`/`attr_init`, `destroy` in `finally`, pointer arrays `n + 1` with NULL last, pid cell read only on 0, `environ` value read at each call; `failedAtAdd` for add/attribute failures; `SETSIGMASK` always; `cwdAction()`; glibc 2.34 check (ImportError) in the static initialiser. `PosixNative.symbol`; `SignalModule.blockedMask()` (the only SignalModule change); `PosixFds.listFds()` (`/proc/self/fd`, stream closed before return), `fdFlagsOrNeg`, `withFilename` now package-private.
- `PosixOsProc`: `POSIX_SPAWN_OPEN/CLOSE/DUP2`, `posix_spawn`/`posix_spawnp` with CPython's check order and texts (plan 3.6); `setsid=True` -> NotImplementedError; scheduler tuple -> `NotImplementedError("<name>: scheduler is not supported by pyJVM")`; audit `os.posix_spawn` before the spawn; error filename = the caller's path object (bytes stay bytes), none after a failed add.
- **JVM's inheritable descriptors (plan 1.8), measured in a running pyJVM (3.15, conformance runner):** fd 3 `$JAVA_HOME/lib/modules`, fd 4 `/dev/random`, fd 5 `/dev/urandom` (JDK NativePRNG), all flags 0100000 (not close-on-exec); fds 6/7 were the listing's own directory streams. Target rule widened accordingly: under `java.home`, equal to/under a `java.class.path`/`jdk.module.path` entry, or `/dev/random`/`/dev/urandom`. `PosixSpawn.spawn` prepends `CLOSE` for each such fd (gen 0, not CLOEXEC) whenever the actions do not end with `CLOSEFROM(n <= 3)`, so ticket 6 (`close_fds=False`) and ticket 10 get it for free.
- (Superseded by the review fixes below: the audit-order deviation is gone.)
- Checks: Linux three lanes `os_posix_spawn`, `os_wait_kill`, `os_sysconf` (now fully equal), `signal_basic`, `signal_blocking_io`, `os_pipe`, `os_fd_flags` + L-min PASS (3.13 `io_memory` version-gated skip); `os_posix_spawn` 5/5 on 3.15; pytest `test_posix_process` (new, 5 tests incl. the pass_fds/inheritable child-descriptor test) + `test_posix_fds` 21 passed; methodsize 0 of 4996; no hs_err, no leftover children. Scripts `pyjvm-work\n1\t4\`.
- 2026-11-24, N1 ticket 4 review fixes: (1) file-action descriptors are validated as each action is parsed (glibc `__spawn_valid_fd`: `fd < 0 || fd >= sysconf(_SC_OPEN_MAX)` -> `OSError(9)`, no filename), so EBADF wins over later argument errors and comes before the audit event, as in CPython; only an add-time ENOMEM still surfaces after the event (`failedAtAdd`). (2) `PosixNative.ENV_LOCK`: held by `setenv`/`unsetenv` (the only environment writers in the runtime) and by `PosixSpawn` around the `environ` read plus the `posix_spawn[p]` call when `envp == null` or PATH search, since glibc's `setenv` may free the array while the vfork-style child reads it (CPython has the GIL). (3) `resetids`/`setsid` truth tests before the scheduler type check (clinic order). (4) The JVM-descriptor rule's gaps documented in plan 1.8 (note): launcher-inherited descriptors matching the rule (`/dev/random`, `/dev/urandom`, under `java.home` or a class/module-path entry) are closed in children; `gen(f) == 0` is re-checked when each CLOSE is added, leaving only the native calls up to `posix_spawn` as a window. Ticket 12 puts both in JVM_BACKEND. (5) 3.15: `DeprecationWarning: integer value out of range` for an OPEN mode outside `[LONG_MIN, ULONG_MAX]` (through Python `warnings`). New pytest `test_rejected_file_action_wins_over_later_errors`; the same script run against CPython 3.14/3.15 as scratch `pyjvm-work
1	4	4_order.py`.

### 2026-11-24: N1 ticket 5 (blocking waits and signals per D5, `os.pidfd_open`) implemented, uncommitted
- `PosixProc`: `waitpid`/`waitid` now go through one `await(call, options, pid, callerPidfd)` (plan 1.5): with `WNOHANG`, off the main thread or before `_signal` is imported, one call (EINTR retry after `dispatchPending`); on the main thread with signals active, a `WNOHANG` call first, then `dispatchPending`, then `poll(pidfd, POLLIN, 50)` for one process with exit-only options (`waitpid` pid > 0 without WUNTRACED/WCONTINUED; `waitid` P_PID, or P_PIDFD on the caller's descriptor, without WSTOPPED/WCONTINUED), else `SignalModule.sleep` back-off 1 ms doubling to 50 ms. The transient pidfd (`syscall(434)`, adopted) is opened once per wait and closed in `finally`; any `pidfd_open` failure falls back to the back-off. Two defensive additions: a `poll` failure other than EINTR, or a readable pidfd followed by "nothing ready", switches that wait to the back-off (no spinning). `waitpidOnce`/`waitidOnce` return a result straight from the call (nothing dispatched in between).
- `PosixOsProc`: `os.pidfd_open(pid, flags=0)` (keywords; pid via `cArg`; flags as C unsigned int with the lane's texts, measured, new row in plan 3.8), adopted on success.
- Case `os_wait_signals` = the draft unchanged; pytest `test_posix_process` (e) two-thread waits, (f) fd count after 205 main-thread waits, (g) `os.wait()` latency; scratch `pyjvm-work\n1\t5\t5_check.py` (pidfd_open argument texts, P_PIDFD blocking wait with a handler, WNOWAIT, stop/continue/WSTOPPED waits via back-off, raising handlers, group waits, ECHILD/EINVAL/EBADF) equals CPython on three lanes.
- Timing check (checklist): with the pidfd path disabled the back-off alone still passes `os_wait_signals`' mean-below-40 ms line; with a fixed 50 ms sleep instead it fails (`False`); restored -> PASS (`pyjvm-work\n1\t5\timing.sh`).
- Gates: Linux three lanes `os_wait_signals`, `os_wait_kill`, `os_posix_spawn`, `os_sysconf`, `signal_blocking_io`, `select_pipes`, `os_pipe`, `os_fd_flags` + L-min PASS (3.13 `io_memory` version-gated skip); `os_wait_signals` 5/5 more on 3.15; pytest `test_posix_process` + `test_posix_fds` 25 passed; methodsize 0 of 5008. Windows W-min + `os_sysconf`, `os_wait_kill`, `os_posix_spawn`, `os_wait_signals` PASS on 3.15, javac ok, `native_stdlib_modules` PASS, pytest import_runtime/licenses/posix_process 9 passed 9 skipped. No leftover sleepers or zombies (ps). Scripts in `pyjvm-work\n1\t5\`.
- 2026-11-24, N1 ticket 5 review fixes (lead): the transient pidfd's close in `PosixProc.await`'s `finally` ignores a failed close and skips a number whose generation changed (another thread's `os.closerange` can take it), so a reaped status or a handler's exception is never replaced; the back-off raises KeyboardInterrupt when the main thread's interrupt flag is set (`_thread.interrupt_main()`), instead of spinning; `pidfd_open` flags from an `__index__` object beyond 63 bits give CPython's OverflowError on 3.14+; test (f) warms up with one spawn before counting descriptors.

### 2026-11-24: N1 ticket 6 (`_posixsubprocess.fork_exec`, success path) implemented, uncommitted
- New `PosixSubprocessModule` (plan 1.7 steps 1-5): `fork_exec` with the lane's argument count (22; 23 on 3.13, `allow_vfork` ignored) and CPython's texts (`fork_exec expected N arguments, got M`; `_posixsubprocess.fork_exec() takes no keyword arguments`, measured); the five unsupported-argument errors before anything is created; `dupAbove` temporaries for `c2pwrite == 0` / `errwrite in (0, 1)`, closed in `finally`; actions in the order of step 2 (`errpipe_write` never in a `DUP2` nor in `K`); `close_fds`: `CLOSE` for listed descriptors in `[3, maxK)` outside `K`, then `CLOSEFROM(maxK + 1)`; `close_fds=False`: no close action (PosixSpawn still closes the JVM's own inheritable descriptors, plan 1.8); `cwdAction()` then `cwd`; SETSIGMASK from `blockedMask()`, `restore_signals` -> SETSIGDEF {PIPE, XFSZ}, `call_setsid` -> SETSID, `pgid_to_set >= 0` -> SETPGROUP; each `executable_list` entry with `posix_spawn`, CPython's errno rule. Interim failure branch `failed()` (record `OSError:<hex>:` or `SubprocessError:0:`, returns the own pid) is the one method ticket 7 replaces. `PosixFds.dupAbove` (returns -errno), `PosixOsProc.fsArg` package-private, `ImportSupport` switch `IoFd.KERNEL ? PosixSubprocessModule.create() : StubModules.posixsubprocess()`. Case `subprocess_posix` = the draft unchanged.
- **Plan correction (test only):** `subprocess.run(..., user=/group=/extra_groups=)` never reaches `fork_exec` under pyJVM: `subprocess` raises `ValueError("The 'user' parameter is not supported on the current platform")` (likewise group/extra_groups) because `os.setreuid`/`setregid`/`setgroups` are absent (plan 3.4). The pytest checks those ValueErrors through `subprocess` and the four NotImplementedError texts by calling `fork_exec` directly; `preexec_fn` and `umask` are checked through `subprocess.run`.
- **Environment lesson:** a gate started with `setsid nohup ... &` runs with SIGHUP and SIGQUIT ignored; CPython's children inherit that (`SigIgn ...5`), the JVM's cannot (HotSpot installs its own SIGQUIT handler, which exec resets to default), so `subprocess_posix`'s SigIgn line differs. Run the case with SIGHUP/SIGQUIT at default (`perl -e '$SIG{QUIT}="DEFAULT"; $SIG{HUP}="DEFAULT"; exec @ARGV' ...`, see `pyjvm-work\n1\t6\rerun.sh`; `timeout` also resets them). Gap for ticket 12 (JVM_BACKEND): an ignored SIGQUIT inherited by the JVM does not reach its children.
- 2026-11-24, N1 ticket 6 Opus review: nothing important. Plan 1.6 gaps gained (a2) inherited SIGQUIT ignore not passed to children and (d) the close_fds listing race; both go to JVM_BACKEND at ticket 12. Gates must reset SIGHUP/SIGQUIT (noted in E:\pyjvm-work\n1\brief_common.md). Carried to ticket 7: CPython's conversion order (executable_list, argv, env, cwd), "argv must be a tuple" only for non-iterables, a failed dupAbove temporary must classify as `OSError:<hex>:noexec`, and `timeout=` on the `subprocess.run` calls in tests/test_posix_process.py.

### 2026-11-24: N1 ticket 7 (`fork_exec` failures: errpipe record, stand-in child, argument checks, audit) implemented, uncommitted
- `PosixSubprocessModule`: ticket 6's interim `failed()` replaced. `classify` (plan 1.7 step 6): EBADF -> `noexec`; with a chdir action (emulated cwd or `cwd`) a parent-side diagnosis, emulated cwd first, then `cwd` joined to it when relative (`PosixFds.statModeOrNeg` = raw `fstatat`, ENOTDIR from `S_IFMT`, then new `PosixProc.faccessat(X_OK, AT_EACCESS)`) -> `noexec:chdir`; EPERM/ESRCH with `pgid_to_set >= 0` -> `noexec`; else empty suffix. A failed `dupAbove` temporary -> `OSError:<hex>:noexec` (CPython's child dup). `failed()` writes the record first (OSError from the write propagates, no child exists then), then starts the stand-in `posix_spawn("/bin/sh", ["sh","-c","exit 255"])`, libc environ, only `CLOSEFROM(3)`, empty mask, and returns its pid; own pid if it cannot start.
- Argument order now CPython's (measured on three lanes with `pyjvm-work\n1\t7\probe.py`): parser (argument 4 must be a tuple, in argument position), `errpipe_write must be >= 3`, `bad value(s) in fds_to_keep` (non-int, negative, not strictly ascending, > INT_MAX; bool accepted), then conversions `executable_list`, `args`, `env_list`, `cwd`, then the audit event `_posixsubprocess.fork_exec(executable_list, args, env_list)` on 3.14+ (CPython raises it after every conversion, measured: no event for any failing call), then the unsupported-argument errors. `args`: only a TypeError from `iter()` becomes "argv must be a tuple"; errors during iteration propagate. `executable_list`/`env_list`: `PySequence_Size` + indexing texts (`dict is not a sequence`, `object of type 'int' has no len()`, `'set' object does not support indexing`, `embedded null byte`).
- **Crash found and fixed:** `fork_exec` with `args=None` passed a NULL argv to glibc `posix_spawn`, which counts the vector -> SIGSEGV of the JVM (ticket 6 code). Now an empty vector (what Linux makes of CPython's NULL argv); `PosixSpawn` also maps a null `Plan.argv` to an empty vector.
- Cases `subprocess_posix_errors`, `posixsubprocess_errpipe` = the drafts unchanged. pytest: `timeout=` on every in-script `subprocess.run`; (h) `test_failed_starts_leave_no_child` (100 failed runs, ECHILD after, fd count unchanged), (i) `test_fork_exec_audit_events` (audit events of `subprocess.run` per lane, no event for failing direct calls, CPython error wins over `preexec_fn`, `args=None`), both compared with CPython.
- Gates (SIGHUP/SIGQUIT reset): Linux three lanes the two new cases, `subprocess_posix`, rest of P-min and L-min PASS (3.13 `io_memory` version-gated skip); probe differs from CPython only in the pyJVM-specific `preexec_fn`/`extra_groups` lines; pytest `test_posix_process` + `test_posix_fds` 29 passed; methodsize 0 of 5032; no hs_err, no leftover sleepers/zombies. Scripts `pyjvm-work\n1\t7\`. Windows: W-min 3.15 (os_pipe, os_platform, io_files, select_files, signal_basic, subprocess_windows, os_putenv_child) + the two new cases PASS (first line only), `native_stdlib_modules` PASS, javac ok, methodsize 0 of 5032, pytest import_runtime/licenses/posix_process 9 passed 13 skipped.
- 2026-11-24, N1 ticket 7 Opus review: nothing important (NULL-pointer audit clean; `args=None` equals CPython's child argv; argument order, audit placement and records match CPython on three lanes). Known gaps, all reachable only through direct `_posixsubprocess.fork_exec` calls or a concurrent `os.chdir` (`subprocess` never triggers them); candidates for ticket 11 or later: (1) empty `executable_list` with a bad cwd/stdin writes `SubprocessError:0:` (CPython `OSError:2:noexec:chdir` / `OSError:9:noexec`); (2) a failing write of the error record raises and starts no child (CPython's child ignores it); (3) `classify` recomputes the emulated-cwd action, so an `os.chdir` on another thread between spawn and diagnosis checks the wrong directory (keep the plan's action); (4) bad stdio fd plus `pgid_to_set` reports EPERM where CPython reports EBADF (glibc order); (5) a dict subclass as `executable_list`/`env_list` fails with KeyError instead of "is not a sequence".
- 2026-11-24, N1 ticket 8 (os.wait3/wait4, resource.struct_rusage; uncommitted): `PosixProc.wait4` (144-byte buffer zeroed before every underlying call) through the shared `await` rule; `PosixOsProc.rusageClass()` (one `PosixStructSeq` class, created once), package-private `rusage(MemorySegment)` (offsets per plan 3.2; no wait logic, for N2 `getrusage`), `wait3`/`wait4` (keywords allowed) returning `(pid, status, rusage)`; `StubModules.resource` gained the single `if (IoFd.KERNEL)` line; case `os_wait_rusage` copied unchanged. Linux: os_wait_rusage PASS 315/314/313, L-min + os_wait_kill/os_wait_signals PASS (io_memory skipped on 313 as before), pytest posix_process+posix_fds 29 passed, methodsize 0 of 5040. Windows: W-min on 3.15 + new case PASS, native_stdlib_modules PASS, pytest import_runtime/licenses/posix_process 9 passed 13 skipped. structseq gaps of ticket 3 (no Python construction, pickling) unchanged.
- 2026-11-25, N1 ticket 8 review fixes (lead): `ru_utime`/`ru_stime` use CPython's `doubletime` formula `sec + usec * 1e-6` (the `/ 1e6` form differed in the last bit for ~30% of values; plan corrected so N2's `getrusage` inherits it); `os.wait3`'s options use the "C int" text on every lane (measured). Checked against CPython on 3.13/3.15 (`E:\pyjvm-work\n1\t8_fix.py`), `os_wait_rusage`/`os_wait_kill` PASS on three lanes. Open nits (shared NativeArgs texts): `wait3(foo=1)` and `wait4(-1, pid=1)` give different TypeError texts than CPython.

2026-11-25: N1 ticket 9 (`os_putenv_child` stage 2, POSIX branch) implemented, uncommitted
- `tests/conformance/os_putenv_child.py`: header comment updated (POSIX checks `/bin/sh` children); `elif os.name == "posix":` holds `work/n1/cases/os_putenv_child_posix_draft.py` below its `if` line. The nt branch is unchanged (diff against HEAD identical). Every `subprocess.run` has `timeout=60`.
- Gates (SIGHUP/SIGQUIT reset): Linux 315/314/313 `os_putenv_child` and `os_putenv` PASS (`pyjvm-work\n1\logs\t9-lin.log`). Windows 315/314/313 `os_putenv_child` and `os_putenv` PASS (`pyjvm-work\n1\logs\t9-win.log`).
- Negative control (Linux 315, WSL copy only): the child's variable name was changed to a non-matching name, and the case still PASSED. Cause: the runner compares pyJVM with CPython, and CPython runs the same mutated file, so both sides print `[<unset>]`. The control cannot fail as designed; a valid control needs a pyJVM-only fault. The file was restored (cmp equal, git diff equal to the ticket patch). Log: `pyjvm-work\n1\logs\t9-neg.log`.
- 2026-11-25, N1 ticket 9 lead check: the plan's negative control (mutate the variable name the child reads) cannot fail a conformance case, because CPython runs the same mutated file. The case still discriminates: its reference output (`work/n1/cases/os_putenv_child_posix_draft-31x-1.out`) shows real values (`[raw]`, `[map]`, `[one]`, ...) for checks 2-10, so a pyJVM child that did not see `putenv`/`os.environ` writes would print `[<unset>]` and differ. Diff checked: Windows branch unchanged, both `subprocess.run` calls have `timeout=60`, no signals.

2026-11-25: N1 ticket 10 (`os.system`) implemented, uncommitted
- `PosixOsProc.system`: `posix.system(command)` (keyword allowed; str/bytes/PathLike, NUL -> `ValueError: embedded null byte`, CPython's argument-count texts); audit `os.system` with the bytes command; `PosixSpawn.spawn` of `/bin/sh -c command` (argv0 `sh`, live libc environ, `cwdAction()`, `blockedMask()`, no explicit close actions; the spawn core still adds CLOSE for the JVM's own inheritable descriptors, plan 1.8); wait with `PosixProc.waitpid(pid, 0)`; spawn failure -> `127 << 8`; failed wait (ECHILD) -> -1 like `system(3)`. libc `system(3)` is never called.
- Handler that raises during the wait (measured, `work/n1/measure/m5*.txt`: CPython's `system(3)` is not interrupted by Python handlers; a SIGALRM handler raising at 0.3 s during `os.system("sleep 1")` raises only after 1.0 s, child reaped, status lost): the first exception is kept, the wait continues until the child is reaped, then it is raised. Later raising handlers are dropped (CPython leaves them pending). Not reproduced: `system(3)` ignores SIGINT/SIGQUIT in the parent and blocks SIGCHLD while waiting (a SIGINT handler runs here).
- Measured on three lanes (identical): `exit 3` -> 768, `kill -TERM $$` -> 15, `waitstatus_to_exitcode(system("true"))` -> 0. Note: dash resets the inherited signal mask itself, so the `blockedMask()` is not observable through `sh` (`m5b.py`).
- Tests: three lines at the end of `subprocess_posix.py` (PASS on Linux 315/314/313); `tests/test_posix_process.py`: `test_os_system_matches_cpython` (arguments, audit, env, cwd, descriptors, raising/non-raising SIGALRM handler, no leftover child, no fd leak; compared with CPython) and `test_os_system_output_reaches_inherited_stdout`.
- 2026-11-25, N1 ticket 10 review (fresh Opus): nothing must-fix. Fixed: (1) argv is now `sh -c -- command`; measured on CPython 3.13/3.15 (glibc 2.39), `os.system("-n 2>/dev/null; echo ran")` prints `ran` (the case line checks `exit 7` -> 1792 instead, since output order depends on stdout buffering), so a command starting with `-` must run, not be read as shell options; the line was added to `subprocess_posix.py`. (2) The wait loop now also catches non-Python failures (RuntimeException/Error) so the child is still reaped, with at most 3 such retries, so a failure that repeats on every call cannot spin. Recorded for the ticket 12 limits: once a handler exception is pending, a later KeyboardInterrupt during a long child is dropped (CPython ignores SIGINT inside `system(3)`); with a deleted emulated cwd the child's chdir fails and `os.system` returns `127 << 8`, where `system(3)` would run in the deleted directory.

2026-11-25: N1 ticket 11 (CPython's own tests, performance, triage) done, uncommitted
- Report `work/n1/cpython_tests.md` (3.15 lane, `fd0ed93`, WSL). r1 (official, `sys.executable` = "pyjvm"): test_subprocess 5 classes pyJVM 53 ok / 4 FAIL / 144 ERROR / 19 skip of 220 (CPython 205 / 0 / 0 / 15); test_os.test_posix does not import (class-level `os.sched_getscheduler(0)` on glibc; sched_* not in N1), through a triage shim TestPosixSpawn+P 12 / 0 / 31 / 6 of 49; test_os PidTests+SpawnTests 0 / 0 / 4 / 19 (SpawnTests skipped as expected); test_wait3/test_wait4 skipped (fork); test_popen 4 / 0 / 1 / 0; test_signal PendingSignalsTests 2 / 0 / 7 / 5.
- Labels: blocked: sys.executable 175 (owner Q4), spawn helper 8 (preexec_fn x6, umask, restore_signals = plan 1.6 gap a), fork 3 (P_NOWAIT), N3 1 (loopback socket), out of scope 4 (core: functions lack `__call__` so mock side_effect functions break x2; `classmethod(types.GenericAlias)`; SignalModule `pthread_sigmask` OverflowError vs ValueError). Fixed here: none; no runtime diff.
- Triage runs: r2 with `pyjvm` on PATH -> CPython and r3 with an absolute `sys.executable` (shim): 173 of the 175 then pass; the other 2 fail on `Popen.__del__` not running under `gc_collect()` (core GC timing). So no N1 defect hides behind the sys.executable label.
- Timings (3 rounds alternating, under the lock): (a) `/bin/true` x200 CPython 0.640 ms, pyJVM 1.450 ms (2.27x, under 3x); (b) +500 descriptors 2.612 vs 1.410 ms (pyJVM faster: one closefrom action); (c) cat 64 MiB 0.225 vs 1.406 s (communicate loop). A foreign ~1-CPU process ran in WSL throughout.
- Side findings for later: `[].pop()` IndexError has Java's text; `StubModules.resource` getrlimit/setrlimit are fixed/no-op placeholders (N2). Scripts and raw logs `pyjvm-work\n1\t11\`, WSL `~/pyjvm-work/t11/r1..r3`.
- 2026-11-25, N1 ticket 11 review (fresh Opus): nothing must-fix; counts, labels (spot-checked against test source and tracebacks, including pthread_sigmask, which is N0's `SignalModule.maskArg`, and restore_signals, which is plan 1.6 gap a), the 173-of-175 rerun evidence and the timings all match the raw logs. Fixed: the scratch runner `pyjvm-work\n1\t11\cpy.sh` swept leftover processes by session id without checking it leads its own session; it now refuses to run unless started with `setsid` (only test grandchildren were ever hit). Side finding for core (not N1): in the errpipe tests the traceback points at `os.close(errpipe_read)` (subprocess.py:2115) in a `finally` instead of the raising `_fork_exec` call at line 2086, a traceback line-number bug in try/finally. The `__call__` side finding's probe output was not saved.

2026-11-25: N1 ticket 12 (documentation and final gates) done; N1 complete on n1-proc (local only)
- Docs: JVM_BACKEND.md "Processes" subsection (spawn model, unsupported `fork_exec` arguments, child start state and gaps 1.6 a/a2/b/c/d, JVM descriptors closed in children, emulated cwd and its removed-directory limit, error record and stand-in child with the ticket 7 gaps, the wait rule and latencies, the `os.system` gaps, `waitpid(-1)` and JDK children, the kill/killpg danger, `sys.executable` with the ticket 11 counts, structseq and text gaps); work/native_modules_plan.md N1 status and N2/N3 obligations; work/putenv_child_plan.md stage 2 done; comment-only changes in StubModules, PosixFiles, SignalModule.kill; STDLIB_STATUS.md and tools/stdlib_manifest.json regenerated on Linux. The plan expected 8 `_posixsubprocess` rows to change; none did (`_posixsubprocess` has no Lib row and `subprocess` was already smoke); only the `os` row's missing-name list lost `CLD_*`.
- Open item 12 (putenv/unsetenv child check): the POSIX half is now done too (case `os_putenv_child`, POSIX branch, ticket 9); the earlier line stays as written (append-only log).
- L-full on 25d8e3b plus the ticket 12 diff (logs WSL ~/pyjvm-work/logs/pyjvm-n0-25d8e3b/): pytest 165 passed, 3 skipped; methodsize 0 of 5041 over 8000 bytes; conformance 3.15 407 passed / 2 failed / 3 skipped, 3.14 393/1/18, 3.13 384/1/27; failures exactly `time_struct_time_and_strftime` (all lanes) and `zlib_streams` (3.15), both baseline failures (baseline's flaky `threading_imports` on 3.13 passed); strict 808 PASS. All 9 new N1 cases pass on three lanes.
- W-full (logs E:\pyjvm-work\n1\logs\t12\): pytest 134 passed, 34 skipped (baseline 134/18; the 16 extra skips are Linux-only N1 tests); conformance 3.15 409, 3.14 394, 3.13 385 passed, 0 failed; identical to baseline by case name plus the 8 new POSIX cases (os_putenv_child already existed and passes).
- Review (fresh Opus): nothing must-fix; nits applied after the gates (comment and doc text only): SC_EQUIV_CLASS_MAX and call-time table reads moved to "Present" as CPython behaviour; failed stdio temporary -> `noexec` added; `test_posix` import shim noted; PosixFiles comment reworded; the `posix_spawn` add-time ENOMEM-after-audit gap from ticket 4 added to the limits.
- Next, owner decisions: push n1-proc and merge it to main; release N0 ticket 14 (allowed now that N1 passed a full gate cycle). Then N2 (Fable plans `work/n2_plan.md`).

2026-11-25: N2 plan written (uncommitted; nothing implemented, no JVM run)
- Fable planner wrote `work/n2_plan.md` (tickets 0-9: branch `n2` from `7c9010f` + evidence + constant generator + baseline; shared plumbing and JVM probes; `resource`; `pwd`+`grp`; `fcntl`/`flock`/`lockf` with a polled lock wait (opus); `fcntl.ioctl`; `os.openpty`/`ttyname`/`posix_openpt`/`grantpt`/`unlockpt`/`ptsname`; `termios`; CPython test triage (opus); docs + gates). Evidence (CPython 3.13/3.14/3.15 and C only, WSL): `E:\pyjvm-work\n2\` (`m1`/`m2` outputs, `layout.txt`, four draft cases with expected outputs in `cases\`).
- Decisions: seven new POSIX-only classes, kernel mode only; `StubModules` shells stay for `nio` but stop returning made-up values; `os.openpty` is built from `posix_openpt` with `O_NOCTTY | O_CLOEXEC` (the JVM never gets a controlling terminal); `termios.error` is not an OSError; lane differences (3.15 `RLIM_INFINITY` = 2**64-1, buffer-length and text changes) in plan 3.8.
- Safety rules (plan 2.3): never touch a terminal the script did not open with `os.openpty` (not fd 0-2, not `/dev/tty`); pty scripts under `timeout`, own session, stdin `/dev/null`; never lower a hard limit; in a JVM only soft `RLIMIT_NOFILE` minus one (restored) and `RLIMIT_CORE`; real lowering only by `prlimit` on an own `sleep 30` child; `test_subprocess.test_preexec_fork_failure` (soft `RLIMIT_NPROC` 0) is never run under pyJVM; `test_no_leaking` and `test_resource.test_fsize_*` only isolated in ticket 8.
- Incident (harmless): a draft pty case read an echo that a `tcflush` had cancelled and hung until its `timeout 120` (pty transfer is asynchronous); fixed in the draft, rule 2.3 A4.
- Queued owner questions (N2): Q1 scope of the `os` terminal functions (planned six; `login_tty`, `forkpty`, `tcgetpgrp`, `getlogin`, `getgroups` stay absent); Q2 N0 ticket 14 before or after N2 (plan assumes after); Q3 polled blocking locks on the main thread (recommended) or one blocking call.

2026-11-25: N2 ticket 0 (evidence, constant generator, brief, baseline) done; nothing under runtime/ or tests/ changed
- Added `work/n2/measure/` (m1/m2, layout, run scripts, six outputs), `work/n2/cases/` (four draft cases + twelve expected outputs), `work/n2/baseline.md` (N1 ticket 12 gates by case name; they ran at 25d8e3b plus the doc-only diff, not at 7c9010f), `tools/posix_measure_n2.py` (m1+m2 in one file, SAFETY header and root guard), `tools/gen_posix_tables.py --consts fcntl|termios|resource` (excludes RLIM_INFINITY, RLIM_SAVED_CUR, RLIM_SAVED_MAX). Brief: `E:\pyjvm-work\n2\brief_common.md`.
- Rerun on 3.13/3.14/3.15 (new session, stdin /dev/null, timeout 120): m1 identical to the committed outputs; m2 differs only in pid-derived numbers, memory addresses and (3.15) the DeprecationWarning location lines. Generator output identical on the three lanes per module (fcntl 79 names, termios 234 with sum 3492074298, resource 19). glibc 2.35 layout rerun not done (host not used for gates).
- 2026-11-25, N2 ticket 0 review (fresh Opus): nothing must-fix. Fixed in `tools/posix_measure_n2.py`: m2's "prlimit pid 1 set" line relies on EPERM, so the tool now also refuses to run where pid 1 has the caller's uid (a container), and the SAFETY header names that line; parts now run from a real-looking file name with a linecache entry, so the 3.15 DeprecationWarning lines show the source line again and differ only in the directory prefix (rerun on three lanes: m1 identical, m2 only pids/addresses plus that prefix); exactly one part per process (no argument prints usage); `signal.alarm(120)` backstop. Not done: names of the pytest skips are not in `work/n2/baseline.md` (conformance names are, as the plan asks).

2026-11-25: owner answers
- N1: pushed `n1-proc` to origin and fast-forwarded origin `main` 68a5099 -> 7c9010f.
- N0 ticket 14 (remove `nio`): released, but after N2 (N2 keeps the `nio` StubModules shells and makes them stop returning made-up values).
- N2 Q1: the `os` terminal scope is the planned six (`openpty`, `ttyname`, `posix_openpt`, `grantpt`, `unlockpt`, `ptsname`); `login_tty`, `forkpty`, `tcgetpgrp`, `getlogin`, `getgroups` stay absent.
- N2 Q2: as above, ticket 14 after N2.
- N2 Q3: blocking locks on the main thread are polled every 50 ms (handlers and Ctrl-C run; the kernel's wait queue and EDEADLK detection are given up).

2026-11-25: N2 ticket 1 (shared plumbing and JVM-side probes) done, not committed
- Probe (`work/n2/probe.md`, scratch Java, two runs, JVM as session leader in one): NSS inside the JVM works (getpwuid_r/getpwnam_r/getgrgid_r, NULL result for a missing uid, ERANGE with a tiny buffer, getpwent/getgrent from two threads under a lock = 28/56 = `getent`); RLIMIT_NOFILE soft == hard == 1048576, soft-1 and back works; pty from posix_openpt with O_NOCTTY: tcgetattr = [1280, 5, 191, 35387, 15, 15], tty_nr stays 0, no SIGHUP when the master closes; flock between two descriptions blocks, LOCK_NB gives EAGAIN. No stop condition triggered.
- Added `PosixLibcConsts` (generated, fcntl 79 / termios 234 / resource 19 names, identical on the three lanes), `PosixArgs.fd`, `PosixStructSeq` construction (`cls(sequence, dict=None)`), `__reduce__` `(cls, (tuple, {}))`, read-only attributes (measured in `work/n2/measure/structseq*.txt`, identical on 3.13/3.14/3.15), `tests/test_posix_libc.py`, the Windows branch of `os_platform`, the seven class names in `POSIX_FFM_CLASSES`.
- Acceptance: W-min on 3.15 (os_pipe, os_platform, io_files, select_files, signal_basic, subprocess_windows, os_putenv_child, native_stdlib_modules) all PASS; os_platform also PASS on 3.14 and 3.13; methodsize 0 of 5053 over 8000 (PosixLibcConsts.<clinit> 4711 bytes); pytest test_import_runtime + test_licenses + test_posix_libc 11 passed, 1 skipped. Linux: test_posix_libc passes on 3.13/3.14/3.15; N-min pytest (fds, process, libc) 32 passed; L-min and N-min cases PASS on three lanes (io_memory SKIP on 3.13 as before). A first N-min run failed os_wait_rusage (sealing the structseq class hid the fields from dir()); fixed with a native `__dir__`, then os_wait_rusage, os_wait_kill, os_platform, subprocess_posix and test_posix_libc rerun and pass on all three lanes.
- Ticket 1 review round (nothing must-fix): `PosixStructSeq` set/delattr texts now follow CPython by name (field: `readonly attribute`; other class attribute: `... object attribute 'n_fields' is read-only`; unknown: `... has no attribute 'foo' and no __dict__ for setting new attributes`), measured identical on 3.13/3.14/3.15 (`work/n2/measure/structseq*.txt`). `__new__` converts the sequence first (`cls(5, 5)` -> "constructor requires a sequence"), only iterator creation maps to that text, errors raised while iterating propagate, `sequence=` given twice -> "argument for structseq() given by name ('sequence') and position (1)". `PosixArgs.fd` looks `fileno` up once. `test_posix_libc` gives every subprocess a timeout. NOT done (recorded gap, in the PosixStructSeq Javadoc): the class stays sealed, so `os.waitid_result.x = 1` raises TypeError where CPython allows it (seal also enables the instance `__setattr__` hook; unsealing needs a shared PyRuntime/NativeTypes change).
- Review round, shared edit: `PyRuntime.delattr` now honours a `__delattr__` function on a sealed class (mirror of the existing `__setattr__` hook in `setattr`); only `PosixStructSeq` defines one among sealed native classes in this tree.

2026-11-26: N2 ticket 2 (`resource`) done in worktree `E:\pyjvm-wt\n2t2` (branch n2-t2), not committed
- Added `PosixResourceModule` (`getrlimit`, `setrlimit`, `prlimit`, `getrusage`, `getpagesize`, constants from `PosixLibcConsts` plus lane-dependent `RLIM_INFINITY` / 3.15 `RLIM_SAVED_CUR`/`RLIM_SAVED_MAX`); `ImportSupport` `resource` arm (`IoFd.KERNEL ? PosixResourceModule.create() : StubModules.resource()`); `StubModules.resource()` now raises NotImplementedError from all four functions (no fake limits, no `struct_rusage` line); `tests/conformance/resource_basic.py` (the draft unchanged); three pytest tests appended to `tests/test_posix_libc.py` (nio rollback, `wait3` rusage class identity + lane constants vs CPython, none changes a limit).
- Measured first (`work/n2/measure/resource_neg*.txt`, `resource_arity*.txt`, CPython only): in both tuple positions `-1` is infinity (3.15 warns `Use RLIM_INFINITY instead of negative limit value.`), every other negative is `ValueError: Cannot convert negative int`, `>= 2**64` `OverflowError ... C rlim_t`; clinic count texts (`setrlimit expected 2 arguments, got N`, `prlimit expected at least 2 / at most 3 arguments, got N`). The measurement of dict limits lowered a throw-away CPython process's RLIMIT_CORE hard limit once (`setrlimit(4, {1: 1, 2: 2})`: a dict is an iterable); the line was removed and the files regenerated.
- Acceptance: `resource_basic` PASS on Linux 3.13/3.14/3.15 (3.15 three runs) and Windows 3.13/3.14/3.15 (prints `nt`); L-min and N-min cases PASS on three lanes (io_memory SKIP on 3.13 as before; also os_wait_kill, os_sysconf); pytest `test_posix_libc test_posix_fds test_posix_process` 34 passed (Linux 3.15); Windows `test_import_runtime test_licenses test_posix_libc test_resumable_runners` 19 passed, 4 skipped, W-min 3.15 and `support_helpers` PASS, methodsize 0 of 5070 over 8000.
- Review fix: `rlim_t` is unsigned, so `getrlimit`/`prlimit` now read every value unsigned and only infinity is `-1` on 3.13/3.14 (`2**64 - 1` on 3.15); the earlier signed read was wrong for limits of 2**63 and above. New pytest `test_resource_high_limits_read_unsigned` sets soft RLIMIT_CORE values up to 2**64 - 2 only through `prlimit` on its own `sleep 30` child (killed, waited) and compares with CPython; the wait3 test comment now says `os.wait3` reaps any child.
- Process note: a duplicated detached conformance run was stopped with `pkill -TERM -s 312494`. The id came from `ps -eo pid,ppid,sid,etimes,cmd | grep -E "conf1.sh|conf_cases"`: the detached copy's `bash .../conf1.sh` had pid 312494 and sid 312494 (its own session leader, started under `setsid`), while the wanted run had sid 312553 and another ticket's run sid 312672. `pkill -s N` matches only processes whose session id is N (N is nonzero, so not pkill's own session as with `-s 0`), so it could match only that script and its descendants (conf_cases, perl, java), all started by me.
- Reminder for ticket 9 (docs): limits are the JVM's; `RLIMIT_NOFILE` soft already equals hard in a JVM (N1 gap 1.6 b).
## 2026-11-26 N2 ticket 3: `pwd` and `grp` (branch n2-t3, not committed)
- New `PosixAccounts` (libc `get{pw,gr}{uid,gid,nam}_r` judged by return value and result cell, buffer doubled on `ERANGE` up to 64 MiB; `getpwall`/`getgrall` via `set/get/end*ent` under `ENT_LOCK`, `end*ent` in `finally`; strings UTF-8 surrogateescape; ids unsigned with `2**32-1` -> `-1`; structs from `PosixStructSeq`). Arms in `ImportSupport` are `IoFd.KERNEL ? PosixAccounts.x() : StubModules.x()`; the shells' `getpwall`/`getgrall` now raise NotImplementedError. Test hook: system property `pyjvm.test.pwbuf` (first buffer size, read once).
- uid/gid converters differ as measured: `pwd` turns every out-of-range value into a number-less KeyError; `grp` raises OverflowError ("greater than maximum" from `2**63`, otherwise "less than minimum", also for `2**32`). Extra CPython measurements (3.13 and 3.15): `__index__` objects accepted by both; `getgrgid`/`getgrnam` count positional plus keyword arguments for "takes at most 1 argument (N given)" whatever the keyword names; a lone surrogate outside U+DC80..DCFF is the UTF-8 encoder's UnicodeEncodeError (not covered by the case).
- Tests: `tests/conformance/pwd_grp_basic.py` (the draft unchanged) passes on Linux 315/314/313 and Windows 315 (prints `nt`); three pytest additions in `tests/test_posix_libc.py` (buffer growth with a 16-byte first buffer, eight threads x 20 enumerations, nio NotImplementedError) pass. `expanduser("~root")`, `Path("/").owner()/.group()`, `getpass.getuser()` without LOGNAME/USER/LNAME/USERNAME give the same output as CPython (`/root`, `root root`, True).
- Ticket 3 review fixes: NULL `pw_passwd`/`pw_gecos`/`pw_dir`/`pw_shell`/`gr_passwd` are `None` (names and members stay `""`-safe); each `ERANGE` attempt has its own Arena (only the current buffer is held); the test hook is clamped to 64 MiB; MemoryError has no args; the id converter looks `__index__` up on the type and any failure of it is `TypeError: uid/gid should be integer, not <Class>` (measured on 3.13/3.14/3.15, `work/n2/measure/t3_ids.txt`, also shows `getgrnam()` has no `function` prefix on any lane); the threads test joins with a timeout and prints `any(t.is_alive())`. Reran: `pwd_grp_basic` and the id-converter scratch case on Linux 315/314/313 and `pwd_grp_basic` on Windows 315; the three tests on 313 and 315; N-min cases on 315; `test_posix_fds`+`test_posix_process`+`test_posix_libc` on 315 (35 passed); methodsize 0 over 8000.


2026-11-26: N2 ticket 4 (`fcntl`: `fcntl`, `flock`, `lockf`, the lock-wait rule) done, not committed (worktree `E:\pyjvm-wt\n2t4`, branch n2-t4)
- New `PosixFcntlModule` (kernel mode only; `ImportSupport` arm `IoFd.KERNEL ? PosixFcntlModule.create() : StubModules.fcntl()`; the nio shell is unchanged, only its class comment); `PosixArgs` buffer helpers (`isIndex`, `uintMask` = the `I` format with the 3.15 out-of-range warning outside [INT_MIN, UINT_MAX], `readBuffer` per lane, `checkBufferLength`, `badArg3`); `PosixProc.backOff` extracted from `await` (identical behaviour, now shared with `lockWait`). No `ioctl` in kernel mode until ticket 5.
- Owner decision Q3 applied and documented in the `PosixFcntlModule` Javadoc: on the main thread with `_signal` imported, `flock` without `LOCK_NB`, `F_SETLKW`/`F_OFD_SETLKW` and blocking `lockf` poll the non-waiting command (EAGAIN/EACCES/EINTR -> handlers, back-off 1..50 ms); handlers and Ctrl-C run at most ~50 ms late, a raising handler propagates without the lock; the kernel's FIFO waiter queue and EDEADLK detection are given up, acquisition up to 50 ms after release. Elsewhere one blocking call. (JVM_BACKEND text is ticket 9.)
- Deviation from plan 1.4 (measured, CPython 3.13/3.14/3.15, `E:\pyjvm-work\n2\t4\m_t4-31x.txt`): `lockf` maps `cmd` as CPython's C code does, not as `cmd & ~LOCK_NB`: exactly `LOCK_UN` -> F_UNLCK, else any `LOCK_SH` bit -> F_RDLCK, else any `LOCK_EX` bit -> F_WRLCK, else ValueError; so `LOCK_UN | LOCK_NB` is ValueError and `LOCK_SH | 64` is accepted. Also measured: the 3.14+ wrong-type text uses the plain type name (`not U`), start is converted before len, whence before the audit event.
- Acceptance: `work/n2/t4_check.py` PASS (identical to CPython) on Linux 315/314/313; pytest additions (dupfd adoption, polled flock with handler / raising handler, non-main waiter, lockf/F_SETLKW/F_OFD_SETLKW against an OFD lock, no fd leak, nio shell) pass; L-min + N-min cases (plus os_wait_signals) PASS on three lanes (io_memory SKIP on 3.13 as before); pytest fds+process(+libc) 315 31 + 4, 314 35, 313 35 passed. Windows: W-min 3.15 (7 cases + native_stdlib_modules) PASS, t4_check (`nt`) PASS on three lanes, methodsize 0 of 5087, pytest import_runtime+licenses+posix_libc 11 passed 4 skipped. Scripts/logs `E:\pyjvm-work\n2\t4\`, WSL `~/pyjvm-work/logs/n2t4/`.
- 2026-11-26, ticket 4 review fixes (lockf deviation confirmed as CPython's order): the flock holder in `test_fcntl_lock_waits` keeps its lock 2 s (no race with the 0.1 s timer on a loaded host); `PosixArgs.isIndex` asks the class for `__index__` before unwrapping (measured `m_t4b-31x.txt`: a bytes/bytearray/str subclass with `__index__` takes the integer form on 3.14+, 3.13 tries the buffer first; new compared test `test_fcntl_buffer_subclass_with_index`); the integer `fcntl` argument is passed zero-extended. Rerun: t4_check PASS on 315/314/313, test_posix_libc 5 passed on 315 and 313, the lock-wait test 5 more runs on 315 all pass, methodsize 0 of 5087.


## 2026-11-26 N2 ticket 6: the `os` pty functions (branch n2-t6, not committed)
- New `PosixOsTty` (installed by the one new last line of `PosixOsProc.install`): `os.openpty` (not libc `openpty`: `posix_openpt(O_RDWR|O_NOCTTY|O_CLOEXEC)`, `grantpt`, `unlockpt`, `ptsname_r`, slave opened through `PosixFds.open` with `O_RDWR|O_NOCTTY` (it adds `O_CLOEXEC`); both adopted, master closed when a later step fails), `ttyname`/`ptsname` (`ttyname_r`/`ptsname_r` judged by return value, 64-byte buffer doubled on `ERANGE`), `posix_openpt(oflag | O_CLOEXEC)` adopted, `grantpt`, `unlockpt`. Test hook: system property `pyjvm.test.ptsbuf` (first name buffer size). `login_tty`, `forkpty`, `tcgetpgrp`, `getlogin`, `getgroups` stay absent.
- `work/n2/t6_check.py` (data both ways, echo, `select`, fresh window size, `tty`/`test -t 0` in a child given the slave, close-on-exec, errors, `/proc/self/stat` tty_nr 0 throughout): output equal to CPython on 313/314/315 (conformance harness, new session, stdin /dev/null). The window-size-after-`TIOCSWINSZ` step needs `fcntl.ioctl` (ticket 5) and runs only with `T6_WINSIZE=1`; under CPython it prints `(80, 24)` on both ends; not run under pyJVM yet (rerun after ticket 5). Four pytest tests appended to `tests/test_posix_libc.py` (tty_nr 0 in a session-leader JVM, descriptors adopted/non-inheritable/200 rounds, close-on-exec child, 1-byte name buffer).
- Note from the check: a `close_fds=False` child sees an inherited `/dev/ptmx` descriptor of the WSL launcher (fd 7), so child checks look up the two specific numbers, not "any pty in /proc/self/fd".
- Ticket 6 review fixes: `grantpt`, `unlockpt`, `ptsname` convert their argument with `PosixArgs.fd` (CPython's file-descriptor converter: `-1` -> ValueError, `fileno()` objects accepted; `ttyname`, `posix_openpt` stay plain C ints); `openpty` closes the master on any Throwable; `t6_check` gained the `-1` and `fileno()` lines and no longer calls `ttyname` on a just-closed number; `PTY_CHILD` also asserts the child's pty descriptors are a subset of the parent's before `openpty` and none is `/dev/pts/*`. Recorded difference (also in the `openpty` Javadoc): a failing slave open's OSError carries the slave path as filename, CPython's gives None.


2026-11-26: N2 ticket 5 (`fcntl.ioctl`) done, not committed (worktree `E:\pyjvm-wt\n2t5`, branch n2-t5)
- `PosixFcntlModule.ioctl` (two variadic handles, `firstVariadicArg(2)`, request passed zero-extended as `unsigned long`) on ticket 4's helpers; `tests/conformance/fcntl_basic.py` = the draft unchanged; one compared pytest `test_ioctl_buffers_requests_and_write_back`.
- Measured first (CPython 3.13/3.14/3.15, WSL, own pipe and own pty, read-only requests; evidence kept in `work/n2/measure/ioctl_probe1.py`, `ioctl_probe2.py`, `ioctl_probe3.py` (pty TCGETS/TIOCGWINSZ; output not saved: the error appears iff len+1 < bytes written, e.g. TCGETS ok from len 35, TIOCGWINSZ from len 7, 3.13 never) and the outputs `ioctl_probe1-31x.txt`, `ioctl_probe2-31x.txt`, `ioctl_probe2w-31x.txt`), deviations from the plan text: (1) the **int third argument of `ioctl` is range-checked** (`i` format: `OverflowError: signed integer is greater/less than ...`, `Python int too large to convert to C long`), unlike `fcntl.fcntl`; (2) the request is a 32-bit mask on all lanes, 3.14+ accept only ints and `__index__` objects (`ioctl() argument 2 must be int, not X`, 3.15 says `None` for None) and 3.15 warns only outside [-2**63, 2**64-1] (not for 2**32); (3) 3.14+ check 8 guard bytes starting at `buf[len]` (guard[0] is NUL, so a nonzero byte at offset `len` also fails; buffers <= 1024 bytes): `SystemError: buffer overflow` (3.14) / `Possible stack corruption in ioctl() ...` (3.15; the text differs for a mutable buffer), raised after the write-back, so a 0-, 1- or 2-byte buffer with FIONREAD fails, a 3-byte one fails only if the byte at offset 3 is nonzero (3.13 has no check); implemented with NUL at buf[len] and a 0xA5 sentinel in the next 7 bytes (the real sentinel value is not observable); (4) 3.14+ non-contiguous memoryview -> `BufferError`, 3.13 the integer TypeError; (5) 3.13 accepts any bytes-like as read-only buffer (`s*`), a str that cannot be UTF-8 encoded gives the integer TypeError there and UnicodeEncodeError on 3.14+.
- For ticket 9 (limits): only `bytearray`, `array` and a memoryview over a `bytearray` take the mutable (write-back) path; a writable memoryview over an `array` or an `mmap` returns bytes instead (reviewer's observation, not re-measured here). `mutate_flag` is truth-tested before the `fcntl.ioctl` audit event (CPython's clinic bool converter runs first). New case `tests/conformance/fcntl_ioctl_edges.py` covers the 0..5-byte overflow boundary (including the nonzero byte at offset len, pending 256) with small pipe writes only.
- Acceptance after review fixes (base 7038396): javac clean; `fcntl_basic` and `fcntl_ioctl_edges` PASS on Linux 315/314/313 and Windows 315 (prints `nt`); `tests/test_posix_libc.py` 12 passed on 313 and on 315; methodsize 0 of 5132 over 8000.
- Memory rule: native buffer `max(len,1024) + 8` zero-filled in a confined Arena; mutable path writes back exactly `len` bytes via `IoUtil.fill`, mutable buffers of any length accepted, no `ioctl` request special-cased.


## 2026-11-26 N2 ticket 7: `termios` (branch n2-t7, not committed)
- New `PosixTermiosModule` (`ImportSupport`: `POSIX_ONLY` gains `termios`; arm `case "termios" -> { if (!IoFd.KERNEL) throw notFound(name); yield PosixTermiosModule.create(); }`, so `PYJVM_POSIX_FDS=nio` and Windows give ModuleNotFoundError): `tcgetattr`, `tcsetattr`, `tcsendbreak`, `tcdrain`, `tcflush`, `tcflow`, `tcgetwinsize`, `tcsetwinsize`, the 234 constants from `PosixLibcConsts`, and `termios.error` (one class per module object, base `Exception`, args `(errno, strerror)`, no `errno` attribute). The 60-byte struct is zeroed native memory per call; `tcsetattr` reads the attributes with `tcgetattr` first and sets the speeds with `cfsetispeed`/`cfsetospeed`; EINTR runs pending handlers and retries; a handler does not run while the main thread is blocked inside `tcdrain`/`tcsendbreak`/`tcflow`/a draining `tcsetattr`. `tcgetwinsize`/`tcsetwinsize` use their own variadic `ioctl` handle (no dependency on ticket 5).
- Measured first (CPython 3.13/3.14/3.15, `work/n2/measure/termios_order.py`, outputs `termios_order-31x.txt`; identical but for the 3.13 cc-item text): `tcsetattr` converts fd, `when`, checks the 7-element list, then calls `tcgetattr` (so a pipe gives `error(25)` before any attribute is looked at), then the four flags, ispeed, ospeed (C long, truncated to 32 bits; `2**63` is the C long OverflowError), then the 32-element `cc` list and its items (bytes of length 1, or an int incl. bool, truncated to a byte; an `__index__` object is a TypeError), then `cfsetispeed`, `cfsetospeed` (-1 or an unknown speed: error 22), then `tcsetattr` (unknown `when`: error 22). `tcsetwinsize`: `PySequence_Check` plus length 2 (dict, set, iterator: "must be a two-item sequence"; str, bytes, range accepted), both items converted, then `ioctl(TIOCGWINSZ)` (a pipe gives `error(25)` even for 70000), then the `[0, 65535]` OverflowError, then `TIOCSWINSZ`. Argument-count texts: `termios.tcgetattr() takes exactly one argument (0 given)` for the one-argument functions, `tcsetattr expected 3 arguments, got 1` for the others, `termios.X() takes no keyword arguments`.
- Not done (recorded): `bool` as a descriptor gives no `RuntimeWarning: bool is used as a file descriptor` (CPython warns on all three lanes; `PosixArgs.fd` is shared with fcntl/ticket 6 and was not touched).
- Tests: `tests/conformance/termios_pty.py` (the draft unchanged; its `fcntl.ioctl` lines need ticket 5, so Linux runs applied ticket 5's `PosixFcntlModule` on top for testing only); three pytest tests appended to `tests/test_posix_libc.py` (tty.setraw round trip + `tcsetattr` accepts `tcgetattr`'s list for TCSANOW/TCSADRAIN/TCSAFLUSH + `import tty, pty, getpass, _pyrepl.fancy_termios` + `getpass.unix_getpass` looked at, never called; `termios.error` and check order compared with CPython; nio mode has no `termios`).
- Acceptance: `termios_pty` alone first (timeout 300, own session, stdin /dev/null): 3 runs on each of 315/314/313 and 5 on 315, all PASS (no hang). `t6_check` and `fcntl_basic` PASS on three lanes, L-min and N-min PASS on three lanes (io_memory SKIP on 3.13 as before); pytest fds + process + libc 49 passed (3.13). Windows 3.15 W-min (`termios_pty` prints `nt`, os_pipe, os_platform, io_files, select_files, signal_basic, subprocess_windows, os_putenv_child) PASS, `termios_pty` and `os_platform` PASS on 314/313, methodsize 0 of 5172 over 8000, `test_import_runtime` + `test_posix_libc` 7 passed, 18 skipped.
- Ticket 7 review fixes (uncommitted on 42f1f6c): `PosixArgs.fd` now warns `RuntimeWarning: bool is used as a file descriptor` (Python `warnings`, stacklevel 2) for a bool argument, not for a bool returned by `fileno()` (fcntl, termios, os.grantpt/unlockpt/ptsname; not os.ttyname); compared pytest `test_bool_descriptor_warns_like_cpython`. For ticket 9: `SelectModule.fdOf` has the same gap (no warning; not fixed). `tcsetwinsize` accepts any object with `__getitem__` (deque, ...) and a `len()` that raises or gives a non-2 value is CPython's "must be a two-item sequence" TypeError (`work/n2/measure/termios_seq*.txt`). For ticket 9: termios retries EINTR after running handlers (plan 1.5) where CPython raises `termios.error(4)`. The `termios_order.py` bool-descriptor line (it touched fd 1) is gone; `_t4_pyjvm` runs the JVM in its own session.

Follow-up (3.13 warning capture): the native _warnings module printed straight to stderr and read its own filters list, so on 3.13 catch_warnings(record=True) missed Java-raised warnings (3.14/3.15 use the Python warn). WarningsModule now hands warnings to warnings._showwarnmsg once the Python module is loaded and reads warnings.filters from it. All three lanes pass boolfd; warnOutOfRange (stacklevel 2) and openMode were never exercised on 3.13 and should be location-checked against CPython in their tickets.

WarningsModule follow-up (separate commit): explicit() now carries the original Warning instance (or category(message)) to the "error" action and to warnings._showwarnmsg; filtersSnapshot() uses warnings._get_filters() on 3.14+ and warnings.filters on 3.13, and a non-list is a ValueError. Test: tests/conformance/warn_instance.py. Open item for a later ticket: _defaultaction, _onceregistry and _filters_version are still not shared with the Python warnings module (the native copies are used), and the Java-side non-list ValueError text is untested because on 3.14+ the pure-Python warn path is taken.

2026-11-26: N2 ticket 8 (CPython's own tests, performance, triage) done, not committed
- Report `work/n2/cpython_tests.md` (3.15 lane, WSL, `347cc14`). Scripts/logs `E:\pyjvm-work\n2\t8\`, raw WSL `~/pyjvm-work/n2t8/r1` and `tri`. `tools/run_cpython_test.py` unchanged, driven by `cpyx.py` with runner `regrx.py` (pyjvm_regrtest + exact-name `-x` exclusion; always drops `test_preexec_fork_failure`); own session, stdin /dev/null, timeouts, one lock slot, no leftover process, no hs_err.
- Whole modules: test_pwd 3/3, test_grp 3/3, test_openpty 1/1, test_tty 4/4, test_termios 21/21, test_ioctl 4/4 (IoctlTestsTty skipped on both, no ctty) identical to CPython; test_fcntl 7 ok/2 FAIL/2 ERROR/3 skip (CPython 11/0/0/3), test_pty 3/0/3/0 (6 ok), test_getpass 46/0/4/0 (50). test_resource 7 + the five `test_fsize_*` (one fresh JVM each, after a warm-up) all ok on both; no JVM died. `test_no_leaking` (alone, last) now reaches EMFILE and fails only on sys.executable.
- Labels: fixed here 0, blocked: fork 5, sys.executable 6, N3 1, out of scope 68 (+2 fixture lines), unsafe: not run 2. No difference traces to tickets 1-7; no runtime diff.
- Found: `test_setrusage_refcount` (hard RLIMIT_CPU -> 10^6 s) and `test_prlimit_refcount` (hard RLIMIT_AS -> 2**64-2) lower hard limits of the process running them, contrary to plan 3.9; not run under pyJVM (2.3 B1); the same objects through `prlimit` on a `sleep 30` child give identical results on CPython and pyJVM (`m_refcount.py`). Ticket 9: correct 3.9.
- Core gaps behind the out-of-scope lines (for the lead): `memoryview.cast('i')[1]` wrong (test_fcntl F_SETOWN_EX tests; fcntl itself returns correct bytes), class-level `mock.patch` not passing the mock, `MagicMock` magic delattr, `copy.copy(tarfile.TarInfo)` (tarfile extraction filters, shutil tar archives), `os.DirEntry.is_junction` missing (os.walk/shutil.rmtree in 3.15, pathlib tearDowns; the owner/group/expanduser bodies pass); `os.chown`/`setreuid`/`setregid`/`setgroups` absent.
- Timings (review rerun: 50 000-call warm-up to reach C2, control rows, 3 rounds alternating, us/call CPython vs pyJVM): (a) fcntl F_GETFD 0.271 vs 1.748 (6.4x), (b) getpwuid 6.78 vs 16.01 (2.4x), (c) getpwall 256 vs 278 (1.1x), (d) tcgetattr 0.604 vs 1.203 (2.0x), (e) getrlimit 0.334 vs 1.472 (4.4x; 2.2x in rounds 2-3); none over 10x. Controls: an empty `lambda: None` call costs 1.40 us in pyJVM vs 0.016 (87x), direct `os.getpid` 0.24 vs 0.18; so most of (a)/(d)/(e) is the generic Python function-call path of the benchmark lambda, not the FFM downcall. The first run (warm-up = n calls: (a) 8.2x, (d) 8.8x, (e) 7.8x) measured an unwarmed JVM. Optional, ticket 9 or later: getrlimit/tcgetattr open `Arena.ofConfined()` per call (could use the `PosixNative.Tl` buffer); `PosixFcntlModule.retry(() -> ...)` allocates a capturing lambda per call.
- Not run: `test_os/test_posix.py`'s pwd users (`test_initgroups`, `test_getgrouplist`); both would skip (`os.initgroups`/`getgrouplist` absent).
- Core follow-ups (not N2), most important first: (1) `os.DirEntry.is_junction` missing: breaks `os.walk`, so `shutil.rmtree` and test.support cleanup on 3.15; (2) `copy.copy` of `tarfile.TarInfo` (dict `__slots__`) fails: breaks tar extraction filters and `shutil.make_archive(..., 'tar')`; (3) `memoryview.cast('i')` indexing/slicing wrong past element 0; (4) class-level `@mock.patch` does not pass the mock argument; (5) `MagicMock(spec=...)` fails on magic-method delattr; (6) `os.chown`, `setreuid`, `setregid`, `setgroups` absent.

2026-11-26: N2 ticket 9 (documentation; the full gates are run separately by the lead) done, not committed
- Queue item 3 (N2: `fcntl` + `termios` + `os.openpty`/`ttyname`, `resource`, `pwd`, `grp`) is done on branch `n2` (tickets 0-9); this line is the append-only record, the queue text above is unchanged. Remaining for the queue: N3, N5 remainder, N6; N0 ticket 14 (remove `nio`) is released and now follows N2.
- Docs: `JVM_BACKEND.md` new subsection "Small libc modules (N2: fcntl, termios, resource, pwd, grp, ptys)" under "POSIX native layer" (what exists; buffer rule; polled lock waits and what they lose; other blocking calls not sliced and termios retries EINTR; record locks vs JDK-internal opens; `F_DUPFD` adoption; ioctl and lockf deviations from plan 1.4; `resource` reports the JVM's limits, `RLIMIT_NOFILE` soft equals hard, which limits can stop the JVM; NSS through libc and the enumeration lock; `os.openpty` is not libc `openpty` and never takes a controlling terminal; `termios.error`; absent functions; structseq; the `nio` shells; ticket 8's counts and timings; the safety rules for test authors; obligations for N3/N6), the "Known gaps" shells sentence and two other stale shell sentences fixed; `work/native_modules_plan.md` N2 status, pointer and obligations; `work/n2_plan.md` section 3.9 gets a dated correction note after the table (the two `test_resource` refcount tests lower hard limits; the old row is untouched); `StubModules` class and `_socket` comments only (javac `-g:none` class files of the whole runtime identical to HEAD's; comment-stripped token streams identical, 1253 tokens).
- `STDLIB_STATUS.md` and `tools/stdlib_manifest.json` regenerated on Linux (WSL venvs, one lock slot, fresh work dir, 3.13 and 3.15 lanes, 20 min). Manifest rows changed: `pty`, `tty`, `_pyrepl.fancy_termios` went from `compiles` (missing-native: termios) to `smoke` on both lanes; `_pyrepl.unix_console` is still `compiles` but now missing-native `_ctypes` on 3.13 and `unicodedata` on 3.15. Nothing else in the manifest changed. Counts: smoke 430 -> 433 (3.13) and 445 -> 448 (3.15), compiles 88 -> 85 and 130 -> 127; the "missing-native: termios" blocker rows are gone, and two small blocker lists were reshuffled by the counts (`_ctypes` 13 -> 14 on 3.13, `unicodedata` 17 -> 18 on 3.15).
- Recorded gaps carried into the docs (not fixed): structseq class attribute assignment is refused; `lockf` maps `cmd` as CPython's C code; ioctl deviations 1-4 from plan 1.4 and only `bytearray`, `array` and a memoryview over a `bytearray` mutate; the bool-as-fd warning exists in `PosixArgs.fd` but not `SelectModule.fdOf`; `termios` retries EINTR where CPython raises `termios.error(4)`; `tcdrain` etc. not sliced and their pending-output blocking behaviour unmeasured; `os.openpty` failing slave open has a filename; `resource` limits read unsigned; WarningsModule `_defaultaction`/`_onceregistry`/filters version still Java-side; nothing measured as root; non-`files systemd` NSS and non-UTF-8 entries untested. Optional speed items (Arena per call in `getrlimit`/`tcgetattr`, the capturing lambda in `PosixFcntlModule.retry`) not done.
- Core follow-ups of ticket 8 stay as listed above; this ticket did not run L-full or W-full.

2026-11-26: N2 gates, and a class-cache hang found by the Windows gate
- L-full at `8460bab` (WSL, exclusive): pytest 185 passed, 3 skipped; methodsize 0 of 5184 over 8000; conformance 3.15 413 passed / 2 failed / 3 skipped, 3.14 399/1, 3.13 390/1 (failures only `time_struct_time_and_strftime` on all lanes and `zlib_streams` on 3.15, both in the baseline); strict 808 PASS. The six N2 cases pass on three lanes.
- W-full at `e848322` failed: pytest hit the gate's 45-minute limit with `test_class_cache.py` failing and the 3.15 conformance lane ran far past its usual 22 minutes. Two causes on this Windows 11 machine, plus one runtime bug:
  - Creating any new file through uv's version junctions (`%APPDATA%\uv\python\cpython-3.13/3.14/3.15-windows-x86_64-none`, re-linked by uv 2026-11-25 22:08) fails with "already exists" for every name; the real `cpython-3.x.y-...` folders accept it. The stdlib path the runtime is given goes through the junction, so `ClassCache.store`'s first candidate for a stdlib module is `Lib\__pycache__` through it.
  - Runtime bug: `ClassCache.write` used `Files.createTempFile`, which retries for ever on FileAlreadyExistsException, so that best-effort store spun at full CPU (thread dump: main in `ClassCache.write` -> `createTempFile` -> `CreateFile0`). Fixed: `createTemp` makes at most 8 attempts with SecureRandom `.pyjvm-<n>.tmp` names (owner-only on POSIX, as before) and then the store falls through to the user cache. Fresh Opus review: nothing must change; its SecureRandom suggestion taken; no other unbounded temp-file path in the runtime.
  - The agent session exports `PYTHONDONTWRITEBYTECODE=1` (not in the user's or machine's environment), which the runtime honours: conformance JVMs never wrote the cache and recompiled importlib and the stdlib per case. `work/n0/run_conf_n0.ps1` and `run_cases_n0.ps1` now remove it. The junctions themselves were left alone (the owner's uv install).
- `tests/test_class_cache.py` on Windows with the fix: 15 passed (one run had `test_api_fingerprint_ignores_body_edits_only` fail only because `ClassCache.java` was edited mid-run and its overlay is built from the source on disk; alone afterwards it passed).
- W-full at `2fe47eb` (exclusive, logs `E:\pyjvm-work\n2\logs\t9\`): methodsize 0 of 5186 over 8000; pytest 136 passed, 55 skipped in 16 min (baseline 134/34; the extra skips are N2's Linux-only tests); conformance 3.15 415 passed / 0 failed / 3 skipped (22 min), 3.14 400/0/18 (14.5 min), 3.13 391/0/27 (14 min). Skip lists identical by name to the N1 ticket 12 baseline on all three lanes; passed counts are the baseline plus the six N2 cases (which print `nt`). N2 is complete on Windows and Linux.
- Linux at `2fe47eb` (one lock slot): `tests/test_class_cache.py` 15 passed in 3.6 min (the only Linux-visible change since the L-full at `8460bab` is `ClassCache.createTemp`, and docs).
- 2026-11-26: owner said "push n2": `n2` pushed to origin and `main` fast-forwarded 7c9010f..a739467 (106 files, no jars or class files). Next: N0 ticket 14 (remove `nio`, released for after N2), then N3 from `E:\pyjvm-work\n3\n3_plan.md`.
- 2026-11-26: N0 ticket 14 (remove the nio switch) done, not committed (branch `n0-t14` off `n2` at edd8c60). `IoFd.KERNEL = !ImportSupport.WINDOWS`; `PYJVM_POSIX_FDS` appears only in history text (this file, `JVM_BACKEND.md`, `work/*plan*.md`). Deleted (each checked for a Windows caller): `IoFd` `/proc/self/status` parsing in `umask()` (now a constant 022: that is what Windows always got, the file is absent there), the `/proc/self/fd` and `/dev/pts`/`/dev/tty` heuristics in `IoFd.isatty` (Windows non-native descriptors answered false either way; only `nativeIo` handles are tested), `Fd.dir` and its branches (Windows `open` throws EACCES for a directory before it could be set), `Fd.key`/`IoFd.fileKey` (only the POSIX `PosixFiles.fchmod` read them); `PosixFiles` `fchmod` lambda+method (nt and `PosixOsFds` both register their own), `get_terminal_size` placeholder (both override), `unixId` and the `getuid` family (`NOT_IN_NT` removed them; `PosixOsFds` has the real ones), `wait`, `W*` macros, `waitstatus_to_exitcode`, `WNOHANG` (`PosixOsProc` registers them; nt removed or overrode them), the `/proc/self/fd` branch of `fstat`; the matching `NOT_IN_NT` names; `PosixModule.stat` java.nio body and its `ns` helper; the old `SelectModule` `poll`/`select`/readiness emulation (Windows keeps `select` over Winsock, `fdOf`, `seq`, `timeoutType`); `StubModules` shells `_posixsubprocess`, `fcntl`, `resource`, `pwd`, `grp`; the `termios` not-found guard and the `KERNEL ?` ternaries in `ImportSupport` (Windows never reaches them: `POSIX_ONLY` throws first); the `set_wakeup_fd` POSIX `NotImplementedError` (POSIX now always checks the descriptor). Kept on purpose: the `KERNEL` constant and every `if (KERNEL)` dispatch in `IoFd`/`IoFile`/`IoBuffered`/`SignalModule` (it is the POSIX/Windows split); `waitpid` ChildProcessError placeholder, `get/set_inheritable`, `get/set_blocking`, `umask`, `getppid`, `isatty`, `chmod` registrations in `PosixFiles` (Windows uses them or POSIX uses chmod); `SignalModule.kill`'s `ProcessBuilder("kill")` path (Windows reaches it for other pids); `StubModules.socket()` (N3). Tests: nio-mode tests and `PYJVM_POSIX_FDS` handling removed from `test_posix_fds.py`, `test_posix_libc.py`, `test_posix_process.py`, `test_import_runtime.py`; every kernel-mode assertion kept. Results: Windows `test_import_runtime.py` 7 passed (includes the Posix* class-load check), methodsize 5144 methods 0 over 8000, conformance 3.15 `os_platform os_pipe io_files select_files signal_basic subprocess_windows` 6/6 PASS. Linux (WSL, 3.13 venv): `test_posix_fds.py test_posix_process.py test_posix_libc.py test_import_runtime.py` 45 passed, 1 skipped (375 s); conformance `os_fd_flags os_stat_agree os_pipe signal_blocking_io io_nonblocking select_pipes select_epoll fcntl_basic resource_basic pwd_grp_basic termios_pty subprocess_posix os_platform` on 315/314/313: 39/39 PASS (`subprocess_basic` does not exist). Full gates (L-full, W-full) are for the lead.
- N0 ticket 14 review (fresh Opus): nothing must change. Correction to the entry above: one Windows difference exists. A non-native descriptor opened on a path starting `/dev/pts/` or `/dev/tty`, or equal to `/dev/console` (on Windows that means `<drive>:\dev\...`, which has to exist), used to report `isatty()` True and so got line buffering from `open()`; it now reports False, as CPython on Windows does. Accepted by the lead as a bug fix; Windows std descriptors 0-2 answer False as before. Only other change visible on Windows: `fchmod`, `get_terminal_size` and `waitstatus_to_exitcode` move position in `vars(nt)` (nt registers them first now); `dir()` is sorted, so `os` exports are unchanged.
- N0 ticket 14 gates at `7128aa1`. W-full (exclusive): identical by name to the N2 W-full at `2fe47eb` (methodsize 0 of 5144 over 8000; pytest and the three conformance lanes same pass/skip/fail sets). L-full (WSL, exclusive, logs `~/pyjvm-work/logs/pyjvm-n0-7128aa1/`): pytest 175 passed, 3 skipped; methodsize 0 of 5144; conformance 3.15 413 passed / 2 failed / 3 skipped, 3.14 398/2/18, 3.13 390/1/27; strict 808 PASS. Same FAIL/SKIP names as the N2 L-full except one extra on 3.14: `threading_imports`, the baseline's known flake with the same signature (`["KeyError('')"] 7` where CPython prints `[] 8`). Rerun alone on 3.14 five times at `7128aa1`: 5/5 PASS. Ticket 14 accepted; committed locally on `n0-t14`, not pushed.
- 2026-11-26 N3 ticket 1 (spike S3, scratch only): FFM probes of libc sockets on JDK 25.0.5.1 / glibc 2.39 / WSL; no stop condition fired. (b) `send` after peer close: EPIPE on the 2nd TCP send (1st on AF_UNIX), JVM alive with and without `MSG_NOSIGNAL`. (c) `getaddrinfo` for `localhost`/AF_INET, `127.0.0.1`, `.invalid`+`AI_NUMERICHOST` (EAI_NONAME -2), `getnameinfo`, `gethostbyname_r`, `getservbyname_r`, `if_nameindex` fine; 8x200 `getaddrinfo` threads 1600 ok. (d) `close(fd)` does not wake a blocked `accept4`/`recv`; `shutdown(SHUT_RDWR)` does (accept EINVAL, recv 0); `System.exit(0)` with a daemon blocked in `accept` exits at once. (e) SCM_RIGHTS cmsg_len 20, space 24, received fd close-on-exec clear. (f) round trip 2.2-3.0 us, 2.9-3.9 us with `poll` (limit 20). (g) abstract names keep embedded NULs, autobind addrlen 8, 108 bytes OK, 109 EINVAL. Fresh Opus review: accept, two wording fixes made; its notes for tickets 3, 6, 7, 9, 12, 14 are in `work/n3/spike.md`.
- Correction to the N0 ticket 14 gate entry: Windows pytest at `7128aa1` was 136 passed, 45 skipped (N2's 55 minus the ten deleted nio-mode tests that skipped on Windows); the conformance lanes are identical by name to N2.
- 2026-11-26: N3 ticket 0 (slot A). Evidence copied unedited to `work/n3/measure/` and `work/n3/cases/`; `tools/posix_measure_n3.py` (m1+m2, one part per process, SAFETY header, root guard, `signal.alarm(120)`, the port-`True` line gone). Three-lane rerun differs only in the capsule address, the autobind name and the warning path (3.14 and 3.15); `runcases.sh 3` stable on all lanes. `os_platform` passes from the slot tree on WSL (caches `bc-/c-pyjvm-n3-A-conf-315`) and Windows (`n0\bc-/c-wt-n3-A-315`). Host checks: layout equal, `::1` bindable, `http` is 80/tcp; `getent hosts localhost` prints `::1` first (`ahostsv4` gives 127.0.0.1, which is all the AF_INET cases need). `work/n3/baseline.md`: the N0 ticket 14 gates at `7128aa1` by case name (runtime identical to `n3`); 418 cases per lane. Fresh Opus review: accept; the lead then fixed two 2.3 points in the tool (not in the unedited evidence): descriptor 9999 is used only after checking this process does not hold it (D3), and the audit section's accepted socket has a 5 s timeout (B1); section L's deliberately blocking `recv` keeps a commented waiver (timer threads send the data, `alarm` bounds the script). Rerun after the fix: same allowed differences only.
- 2026-11-26: N3 ticket 2 (slot C): skeleton POSIX `_socket`. `gen_posix_tables.py --consts _socket` and `--consts-merge`; `PosixSocketConsts` (353/364/394 names, sums of plan 3.3, lane-gated by `SINCE`, nested holders); `SocketCommon` (timeout parsing, texts equal to m2 section B on three lanes); `PosixSocketModule` with the exception classes, `has_ipv6` and an interim `__init__` that raises; empty `install` in the other eight classes; `ImportSupport` arm `WINDOWS ? WindowsSocketModule : PosixSocketModule`; `StubModules.java` deleted (only `socket()`/`sockInit` were left; nothing references it); ten classes added to `POSIX_FFM_CLASSES`. Results: skeleton pytest 4/4 on three lanes (run once per lane, not three times under `timeout 300`: one lane takes about 280 s cold); L-min and S-min cases pass on three lanes; S-min pytests 41/41 per lane; W-min passes (`os_pipe` was missed by the implementer's script and run by the lead: PASS); methodsize 0 over 8000 (5163); `socket`/`selectors`/`asyncio` stdlib rows unchanged (the 3.15 `asyncio` probe needed a longer import timeout on a cold cache: 81 s). Fresh Opus review: approve, nothing must change; the lead added one header sentence (the arrays are the indented merge output, diffable on rerun). For ticket 15: `JVM_BACKEND.md` (about line 578) still describes the `StubModules` `_socket` shell; plan 3.3's `SOMAXCONN 4096` anchor is wrong, CPython's table (and the generated file) says 128.
- 2026-11-26: N3 ticket 4 (slot B): `PosixSockAddr` (`inet_aton/ntoa/pton/ntop`, `htons/ntohs/htonl/ntohl`, `setipaddr`, `encode`/`decode`, gaierror texts) and `tests/test_posix_socket_addr.py` (3 tests, green on three lanes; three runs per lane, about 10-22 s each). L-min green on three lanes (io_memory version-gated on 3.13); W-min green (javac, `test_import_runtime` 7 passed, 13 Windows cases PASS); methodsize 0 of 5198. `encode`/`decode` take a family and a native buffer (no socket class yet) and are tested by ticket 6. **U10:** pyJVM has no `unicodedata`, so `encodings.idna` and `stringprep` do not import and the `idna` codec is unknown. Lead decision: follow CPython's `idna_converter` exactly (ASCII `str` hosts skip the codec; a non-ASCII host goes through the `idna` codec and any failure becomes `TypeError('encoding of hostname failed')`), so non-ASCII host names are a known gap until `unicodedata` exists; the pytest asserts only that error for them. **Question for the owner (queued, nothing waits on it):** add `unicodedata` as its own phase? It blocks `idna` (sockets, `getaddrinfo` with non-ASCII names), `stringprep` and parts of `_pyrepl`; it is in no phase of the queue. **Probe incident (rule 2.3 A2):** the implementer's first CPython probe (`work/n3/measure/addr-probe.py`, kept as the record of its outputs and marked do-not-rerun) passed six malformed ASCII names ("a"*70, "a..b", ".", ...) to `bind`, so they reached `getaddrinfo`; five gave EAI_NONAME (glibc rejects over-long and empty labels locally), "." gave EAI_AGAIN (perhaps one query for the root to the configured resolver); nothing was bound or sent. The same probe also bound abstract names without the pid and `<broadcast>` (A1). Later probes and every test use numeric hosts only. Fresh Opus review: approve after extending the do-not-rerun note; the lead also dropped an unreachable invented error text ("wrong sockaddr length"), commented the AF_UNIX `2 + len` length (CPython counts the NUL; Linux ignores it) and made the `getaddrinfo`/`freeaddrinfo` handles package-private for ticket 7 (javac clean). For ticket 6: check that the `TypeError` for a failed host encoding has no `__context__` under pyJVM. W-min note: `native_stdlib_modules` is a directory case and `run_cases_n0.ps1` reported "0 passed, 0 failed" for it in this run.
- 2026-11-26: N3 ticket 5 (slot C): `PosixNetDb` (`gethostname`, `sethostname` (convert, audit with bytes, call; tests pass only wrong types or nothing, and a test checks that), `getservbyname`/`getservbyport`/`getprotobyname` through the `_r` calls judged by the result cell with the buffer doubled on ERANGE (test hook `pyjvm.test.netdbbuf`, as N2's `pwbuf`), `if_nameindex` (freed in `finally`), `if_nametoindex`, `if_indextoname` with the 3.13 vs 3.14+ argument rules). Measured on three lanes: `work/n3/measure/m5_netdb*`. `tests/test_posix_socket_netdb.py` 5 passed, three runs per lane (cold 113-117 s); L-min passes on three lanes; W-min 13 Windows cases and `test_import_runtime` 7 passed; methodsize 0 of 5194. Fresh Opus review: approve; the lead renamed one output label and commented the `lo` = index 1 assumption. Findings: (1) **pyJVM has no `os.uname`** (no `uname` anywhere in the runtime): the test reads `/proc/sys/kernel/hostname` instead; a core gap to schedule. (2) CPython's `getservbyname`/`getservbyport`/`getprotobyname` call the non-reentrant libc functions and give wrong answers under threads, so the 8x200-thread check runs on pyJVM only. (3) **Parallel-slot collision:** `tests/conformance/io_files.py` uses the fixed directory `/tmp/pyjvm_io_files_conf`, so two slots running it at once fail (FileNotFoundError); it passed alone. W-min note: `native_stdlib_modules` is a directory case that `run_cases_n0.ps1` does not run (0 passed, 0 failed), so W-min has really been 13 cases.


### 2026-11-26 N3 ticket 3 merged (58c9864)

POSIX socket object in `PosixSocketModule`/`PosixSockets`: SOCK_CLOEXEC creation and adoption, `fileno=` detection (plan 1.6), gen-guarded Cleaner, timeouts/blocking (stored and applied under the socket lock), socketpair/dup/close, default timeout, `waitFd` and `call`. **Plan 1.5 amendment:** after the wait `call` re-reads the fd and raises EBADF if it is -1 or changed, so a close during the wait never lets the operation run on a reused number. Attributes are class-dict properties. Re-init closes the old fd (CPython leaks it). fileno/dup/close truncate a C long, as measured (t3m.py). `ioBuf` refuses n > BUF_MAX. Fresh Opus review: accept after 8 fixes, all applied (two SAFETY 2.3 D3 items in the check/measure scripts: no closed-number adoption, fds 0/1 only in a child with pipes). Checks after fixes: t3_check = CPython on 3.13/3.14/3.15; test_posix_socket_core 6/6 on each lane; S-min pytest 51 passed (3.15); methodsize 0 over 8000; L-min and W-min passed before the fixes. Known gap: the no-`__dict__` setattr text (needs PyRuntime).

Notes for ticket 6 (in the `Op`/`ioBuf` Javadoc): `awaitReady` shares `tl().buf` with `ioBuf`, so copy payload inside `op.run`; `dontwaitOk` must be false with MSG_DONTWAIT; skip the main-thread pre-wait for MSG_DONTWAIT (CPython raises BlockingIOError at once).

**Owner item (Windows bug, found by the T3 review, not fixed in N3 per Q1):** `WindowsSocketModule.java:86-89` puts `family`/`type` in `sockClass.properties`, and `PyRuntime.java:4253` checks Java properties before class attributes, so on Windows `socket.socket().family`/`.type` are plain ints, not `AddressFamily`/`SocketKind` enums. Fix when Windows moves onto `SocketCommon`.

For ticket 15: JVM_BACKEND.md near line 578 still describes StubModules; plan 3.3's SOMAXCONN anchor should be 128; document the T3 deviations above.


### 2026-11-26 N3 ticket 7 merged (952300a)

`PosixResolver.java`: getaddrinfo, getnameinfo, gethostbyname, gethostbyname_ex, gethostbyaddr over FFM (`_r` functions, freeaddrinfo in `finally` on every path, hostent offsets measured in `layout-t7.txt`, herror texts from `hstrerror`, measured in `hstrerror.txt`; a negative code gives "Resolver internal error"). Fresh Opus review: accept after fixes; applied: the RSS test now warms up 20 000 calls then compares two windows of 100 000 (second window < 10 MiB, -Xmx256m; shown to fail with freeaddrinfo removed, 25/23.7 MB versus 13.5/2.6 MB), the no-DNS test checks every host literal (single-label names too) and runs on Windows, a leaking create_server line replaced, the "unknown address family" text. Review item 3 corrected by measurement: CPython parses gethostby* with `"et"` + the **idna** encoding (not UTF-8), so `gethostbyname("\udc80")` raises UnicodeEncodeError from the idna codec; pyJVM passes the codec's exception through and gives LookupError (no idna codec, no unicodedata): pinned by a known-gap test, CPython output in `work/n3/measure/m7_surrogate.txt`. Checks (on base 561397c, before rebasing onto ticket 3; the rebase was clean): resolver pytest 6 passed 1 skipped (needs T3+T6) x3 per lane on 3.13/3.14/3.15; L-min pass (io_memory version-gated on 3.13); W-min: javac, 14 Windows cases, test_import_runtime pass; methodsize 0. `socket_posix_names` fails as expected until ticket 9 (`CMSG_LEN`) plus the known gaps (`gai idna` non-ASCII host, no `os.uname`): accepted at I-C. Known gaps: non-ASCII hosts; UnicodeError for over-long/empty ASCII labels is not raised; the herror path has no safe test (every failing lookup needs DNS), verified by reading.


### 2026-11-26 N3 checkpoint I-B passed (on fc7e428, tickets 0-5 merged; ticket 7 merged after)

Haiku checkpoint agent, slot C: t3_check = CPython on 3.15/3.14/3.13; the T3-T5 pytest files together 18 passed on each lane (393/263/255 s); L-min all pass (io_memory version-gated on 3.13); W-min: javac, methodsize 0 over 8000 (5298 methods), test_import_runtime 7 passed, 13 Windows cases pass (native_stdlib_modules is the skipped directory case). No failures, timeouts or hangs. Logs: `E:\pyjvm-work\n3\ib\`. Environment change: `pytest-timeout` was missing from the WSL venvs and was installed with uv pip into `~/pyjvm-n0/.venv31x` (the n3 clones link to them).


### 2026-11-26 N3 ticket 8 merged (077ded2)

`PosixSocketOpts.java`: getsockopt/setsockopt, registered through the existing `install(PyClass)` hook. Int form exactly 4 signed bytes (`buflen` 0 is the int form); bytes results have the kernel's length (buflen 1..1024, else `getsockopt buflen out of range`); the `None` form passes NULL with `optlen`; values over 1040 bytes use a confined Arena, the rest the per-thread 1040-byte scratch. Argument order and lane texts measured on CPython (probes in `E:\pyjvm-work\n3\t8\`); 3.15 warns `integer value out of range` for `optlen`. After the fresh Opus review (accept, should-changes applied): AF_VSOCK sockets use one uint64 (unsigned, refuse a buflen; `__index__` accepted from 3.14), CPython-compared on a fresh AF_VSOCK socket in WSL; the tests now read back values over 1040 bytes and a negative int (SO_PEEK_OFF = -1). Checks: test_posix_socket_opts 4 passed on 3.13/3.14/3.15 after the fixes; methodsize 0; L-min and W-min passed before the fixes (only this class and its test changed since). Not tested until ticket 6: option paths after bind/connect. For ticket 15: the wrong-self TypeError text comes from `PosixSocketModule.sock()` and differs from CPython; `cInt` duplicates `PosixSocketModule.parseTupleInt`.


### 2026-11-27 N3 ticket 6 merged (d2c4890)

`PosixSocketIo.java`: bind, listen, _accept, connect, connect_ex, getsockname, getpeername, send, sendall, sendto, recv, recv_into, recvfrom, recvfrom_into, shutdown on the plan 1.5 call rule (with ticket 3's fd re-check). Payloads over 1 MiB go through malloc (freed in `finally`); encoded addresses are kept on the heap and written into the scratch just before the syscall; a caller's MSG_DONTWAIT on a blocking socket is one direct try; `_accept` on a blocking socket that is not listening (SO_ACCEPTCONN 0) is called directly (a timeout socket waits first, as CPython: TimeoutError for a datagram socket); connect follows CPython's `internal_connect`. Fresh Opus review: accept after fixes, all applied (helper threads in the pytest got timeouts/watchdogs, accept shortcut limited to blocking sockets, limits documented, nits). **Lead decision:** `tests/conformance/socket_posix_basic.py` departs from the draft in three ways, listed in its header: the draft's fd regex had lost its backslash (`fd=\d+`; the committed draft outputs printed real descriptor numbers), descriptor 9999 goes through a `closed_fd` guard (2.3 D3), and the `hasattr(_socket, "CAPI")` column is dropped (plan 1.1: CAPI absent in N3). Checks after fixes: t6_check = CPython on 3.13/3.14/3.15; test_posix_socket_io (items a-i) 5/5 on each lane; socket_posix_basic passes 3x on 3.15 and once on 3.14/3.13; methodsize 0 (5387 methods). Before the fixes: L-min and S-min cases 47/47 on three lanes, S-min pytest 64 passed per lane, W-min 14 cases pass. Limits: a raising handler cannot end a blocking main-thread connect early (pyJVM runs it after connect returns; CPython ends it); a handler for a signal arriving during `Thread.join` runs only at the main thread's next check. For ticket 15: `_socket.CAPI` absent; ticket 4's missing `__context__` test (failed host encoding). WSL restarted by itself at about 23:26 on 2026-11-26 during the ticket 6 runs (not shut down by us); affected runs were repeated.


### 2026-11-27 N3 checkpoint I-C (on 496fd98, tickets 0-8 merged)

Haiku checkpoint agent, slot C, logs in `E:\pyjvm-work\n3\ic\`. socket_posix_basic: pass 5/5 (3.15 x3, 3.14, 3.13). socket_posix_names: fails 5/5 as expected, with exactly three differences: `gai idna` (non-ASCII host, known gap; the line uses AI_NUMERICHOST, so CPython makes no DNS query), `gethostname` (no `os.uname`, known gap), and the missing `socket.CMSG_LEN` (ticket 9), where the output stops. S-min: the other 8 cases pass on 3 lanes; pytest set 75 passed per lane (726/534/545 s). W-min: javac, methodsize 0 (5387 methods), test_import_runtime 7 passed, 13 Windows cases pass (native_stdlib_modules is the skipped directory case). No timeouts or hangs. Wave D (tickets 9, 10) was started before I-C finished; ticket 11 starts now. socket_posix_names is to pass at I-D, apart from the two known gaps.

Ticket 10 found a core bug, approved by the lead as a narrow fix in `PyRuntime.hash(Object)`: pyJVM puts the builtin base at the end of the MRO, so `hash(IntEnum member)` used `Enum.__hash__` (hash of the name) instead of `int.__hash__`, and asyncio's `add_signal_handler` lookup missed (`{signal.SIGUSR1: h}.get(10)` is None). The fix changes only hash; the MRO itself is unchanged (owner item; other dunders the builtin should shadow are to be listed by ticket 10).


### 2026-11-27 N3 ticket 9 merged (0bf8acb)

`PosixSocketMsg.java`: sendmsg, recvmsg, recvmsg_into, CMSG_LEN, CMSG_SPACE (order and texts measured: `work/n3/measure/t9m.py`, `t9r.py`). SCM_RIGHTS descriptors are adopted inside `op.run`; they are closed if building the result or the control copy fails. Pinned deviation: the control walk is more lenient than glibc's CMSG_NXTHDR (bounds-checked heap copy), so with SO_PASSCRED and ancbufsize 52 pyJVM returns and adopts the descriptor CPython leaks (`test_lenient_walk_returns_the_descriptor`). Case `socket_posix_msg` = the draft plus `settimeout(10)` on two datagram senders (2.3 B1). Fresh Opus review: accept after fixes; applied. **Ticket 6 bug fixed here (lead-approved edit of PosixSocketIo):** with MSG_TRUNC a datagram recv returning r > n read stale bytes from the shared scratch (possibly another socket's data) or raised IndexOutOfBounds; now min(r, n) bytes are copied, `*_into` return r, recv/recvfrom raise `ValueError: size larger than allocated size` on 3.15 and return r bytes with a zeroed tail on 3.13/3.14 (CPython's tail is uninitialised: deviation). Native-memory test: warm-up 20 000 rounds, two windows of 50 000, fixed pre-touched heap; window-2 growth 0-512 kB, an injected 200 B/call leak gave 8.4-9.5 MiB; the lead lowered the limit from 8 to 4 MiB for margin. Checks after fixes: test_posix_socket_msg + test_posix_socket_io 15/15 on 3.13/3.14/3.15; socket_posix_basic and socket_posix_msg pass on 3.15; methodsize 0. Before the fixes: socket_posix_msg 3x on 3.15 and once on 3.14/3.13, L-min/S-min pass, S-min pytest 81 per lane, W-min 15 cases pass. L-min/S-min/W-min after the fixes: at I-D. socket_posix_names now differs only by the `gai idna` and `os.uname` gaps.


### 2026-11-27 N3 ticket 10 merged (c1dda26)

New cases selectors_basic and asyncio_tcp_echo. The latter departs from the draft only by bounded awaits (wait_for) and kill-and-reap after a failed communicate (lead-approved; output unchanged). POSIX branches were appended to asyncio_run_timers and asyncio_subprocess_pipes; their nt branches are byte-identical. New tests/test_posix_asyncio.py (signals only to own pid, handler first; the ticket's SIGINT/SIGTERM items override D2's list, as noted in the docstring). CPython: 5 stable runs per lane per case. **Core fix (lead-approved, 2.5):** `PyRuntime.hash` places the builtin base where C3 would, taking the max cut over every MRO class that lists a builtin kind. The cut is cached in the new `PyClass.builtinCut`, which is reset in `computeMro`. So IntEnum/Signals members hash as int, and asyncio signal handlers fire. The MRO itself is unchanged. Fresh Opus review: accept after fixes. It caught a regression in the first version (diamond `D(A, B2)` with B2(int) defining `__hash__` gave 3, CPython 42), now fixed, and the HASH test covers 10 more shapes, matched against CPython 3.13/3.14/3.15. Checks after fixes, on base 496fd98 (before ticket 9 was rebased in): test_posix_asyncio 5/5 per lane; the cases on 3 lanes; L-min/S-min (S-min pytest 75 per lane); W-min 15 cases; methodsize 0. WSL restarted on its own twice between runs. Gaps (owner items):
- (a) `M3(Mx, int, Ex)` with a shared base hashes to 6, CPython 3 (also before the fix; a real C3 with the builtin as a token would fix it).
- (b) In `B(int, E)` these dunders still resolve to E before int: `__eq__`..`__ge__`, `__repr__`, `__format__`/f-strings, `__add__`, `__radd__`, `__mul__`, `__and__`, `__bool__`, `__int__`, `__float__`, `__neg__`, `__abs__`, `__invert__`, `__round__`, `__trunc__`, `__getnewargs__`, `__sizeof__`, and `B.__eq__`/`B.__repr__` attribute identity. Already matching CPython: str, index, floor, reduce_ex, dir.


### 2026-11-27 N3 ticket 11 merged (cd9d7fd, squashed)

`os.sendfile` in `PosixOsFds` (Linux signature, EINTR retry through dispatchPending, measured on CPython 3.13-3.15; loaded only under IoFd.KERNEL). New case `socketserver_http_loopback` (departs from the draft only by `timeout = 10` on the Upper/Quiet handlers and an early exit as root). New portable case `io_text_rw` (regular-file w+/r+/a+, iteration, non-ASCII; CPython-compared on 3 lanes, passes on Windows). New tests/test_posix_socket_servers.py (a)-(i). **Lead-approved core fixes (2.5), outside the ticket's files:**
- `PyRuntime.getattr`: bound methods for generator (`__iter__`, `__next__`, send, throw, close), coroutine and async generator. email.feedparser stores `gen.__next__`, so every http.server request failed. Static final name sets, also for the existing PySetIterator line.
- `IoText.writeText`: the decoded read-ahead is discarded only when a snapshot exists, as in CPython's C write. Before, every write on a socket `makefile("rw")` threw away read-ahead text. The decoder is still always reset; a split-UTF-8 socket test pins this.

Fresh Opus review: accept after fixes, all applied:
- removed a sendfile call on fd 999 (D3);
- closed leaked test descriptors;
- join(10);
- test (i) split; the logging test now prints lost errors and fails on "Traceback"/"Logging error" in stderr.

Test (e) once lost the third SocketHandler record. Cause, traced at Python level (no strace in WSL): under heavy load (28 CPU burners) the first `logger.exception()` took 21 s loading traceback/linecache, past the server handler's idle timeout, so the record went to a closed connection. Right fd, no runtime bug. The test now formats one exception before connecting. **Performance note (owner item):** cold first exception formatting can take ~21 s under heavy load.

Checks on the rebased tree (tickets 9, 10, 11 together):
- test_posix_socket_servers passes on 3 lanes;
- the two new cases pass on 3 lanes;
- io_* cases on 3.15;
- W-min: 14 cases plus io_memory, io_codecs_basic, io_nonblocking, encoding_defaults, audit_events, io_text_rw, socketserver_http_loopback; methodsize 0 (5434 methods); test_import_runtime 7.
Full L-min/S-min: at I-D.

Gaps (owner items): generator dunder bound methods report type `builtin_function_or_method` (CPython `method-wrapper`); `type(g).__next__` and other type-level generator methods are missing; a finished stored `__next__` re-raises `StopIteration(5)`; argument-count error texts differ.


### 2026-11-27 N3 checkpoint I-D (on ac4e74d, tickets 0-11 merged)

Haiku checkpoint agent, logs in `E:\pyjvm-work\n3\id\`. Nothing failed beyond the two known gaps. All runs were on 3 WSL lanes (3.15 on clone A, 3.14 on B, 3.13 on C). No hangs, no WSL restart.
- **Socket cases:** socket_posix_basic, socket_posix_msg, selectors_basic, asyncio_tcp_echo, socketserver_http_loopback and io_text_rw pass on 3.15 (3 runs each) and once on 3.14 and 3.13. socket_posix_names differs from CPython only on the two allowed lines: `gai idna` (pyJVM TypeError "encoding of hostname failed" vs CPython gaierror -2) and `gethostname` (no `os.uname`).
- **L-min, the S-min case set and the io extras (22 cases):** all pass on 3 lanes except the same socket_posix_names lines. On 3.13, io_memory and io_codecs_basic are version-gated skips.
- **S-min pytest (tests/test_posix_*.py, 13 files):** 99 passed per lane (401/331/385 s).
- **W-min:** javac exit 0; methodsize 0 (5434 methods); test_import_runtime 7 passed; 15 Windows cases pass, including io_text_rw and io_memory (native_stdlib_modules is the skipped directory case).

Notes:
- Every case run under `conf_cases.sh` exits with status 1 after its PASS line: the final `grep -q` returns 1 when nothing matches. This is a wrapper artifact; fix it at ticket 15.
- `E:\pyjvm\.venv313` has no pytest-timeout, so test_import_runtime on Windows ran under the overall 1800 s cap only. It was not installed (owner item).

This covers the L-min/S-min/W-min reruns owed by tickets 9, 10 and 11 after their review fixes. Next: wave E (tickets 12-14).


### 2026-11-27 N3 ticket 14 merged (reports only, no runtime edits)

Reports `work/n3/cpython_test_servers.md` and `work/n3/perf.md`; scripts in `work/n3/perf/`. Sonnet implementer, fresh Opus review: accept after fixes, all applied.

**Server tests, 3.15 lane.** All 56 differences are labelled, and none is inside the ten N3 classes.

| Module | pyJVM | CPython |
| --- | --- | --- |
| test_socketserver | 22/28 ok | 28 ok |
| test_httpservers | 83/103 ok (2 hang, deselected on the pyJVM lane) | 103 ok |
| test_httplib | 115/150 ok | 145 ok |

Labels:
- fork 6; ssl 15; `sys.executable` 1; idna 18.
- The N1 `test_subprocess` test is no longer "blocked on N3": it passes with a CPython child and is now "blocked: sys.executable".
- Core defects (owner items, not fixed):
  - `Exception` subclass `__init__` lookup, 4 (breaks http.client LineTooLong);
  - `bytes += array.array`, 1;
  - enum name, 1;
  - `dict` subclass `__missing__` skipped via a bound `__getitem__`, 6 (breaks `urllib.parse.quote`; NativeSubclass.java);
  - os paths with surrogateescape, 2: `os.mkdir` raises Java "Malformed input", `listdir`/`scandir` decode with U+FFFD (PosixFiles.java/PosixModule.java likely).
- GC-timing hangs, 2: a dropped HTTPResponse is not closed by refcount, so the server waits in recv.

**SAFETY.** `tools/pyjvm_regrtest.py` never sets `test.support.use_resources`, so every resource counts as enabled, network included (found by ticket 13). Tickets 13 and 14 ran under wrappers that remove network/urlfetch/cpu. test_socketserver calls `requires("network")` once at import, so the wrapper lets exactly that call through (frame-checked to that module). The reviewer confirmed the module uses only `localhost` (`/etc/hosts`) on port 0 and AF_UNIX in a temp dir. **Owner items:** fix the tool's default. Earlier phases' CPython runs through this tool may have run network-marked tests (not checked).

A stale run.lock slot 1 (dead Windows pid 25148, 2026-11-26) was moved to `E:\pyjvm-work\stale-locks\`.

**Perf** (median of 3, load 2.3-2.9 with other slots running):
- socketpair round trips 1.6x CPython; 64 MiB loopback 5.7x; connect/accept/close 2.9x; http.client GETs 8.8x.
- **Asyncio echo 22-28x (flagged above 10x).** Flat after warm-up (~0.7 ms per round trip against 28 us), with `_UnixSelectorEventLoop`/EpollSelector on both lanes. The cost is in the epoll/run-once/callback path or in asyncio's Python code under pyJVM. No profile was taken.
- **Numeric getaddrinfo 11x cold, 7.7x warm.** `_socket.getaddrinfo` is 1.7x; 85% of the cost is socket.py's enum conversion (core enum speed).
- Idle blocking recv costs 0.2-0.3% of one CPU (limit 2%).


### 2026-11-27 N3 ticket 13 merged (b75f2af fix, 22c60af report)

Report `work/n3/cpython_test_asyncio.md`: test_selectors plus nine test_asyncio modules, 3.15 lane. Every run went through the guard wrapper `E:\pyjvm-work\n3\t13\t13_regrtest.py`, with network, urlfetch and cpu off; cpu was on only for the isolated fd_setsize run. 8 test_events names (22 tests) that bind a wildcard address were deselected. test_above_fd_setsize ran alone in a fresh JVM: 2 ok and 2 skip, no hang. test_sock_lowlevel does not import (see below).

**Labels, 214 differing tests, none unclassified:**

| Label | Tests |
|---|---|
| out of scope with reason | 105, 45 of them sock_lowlevel |
| ssl | 46 |
| sys.executable | 26 |
| core `__call__` (ticket 12's fix pending; rerun these 21 after it merges) | 21 |
| GC timing | 6 |
| fork | 5 |
| family | 4 |
| multiprocessing | 1 |

**Core fix (lead-approved, 2.5):** `PyFrameSupport.globalsOf` returns an empty dict for frames of runtime-built native classes (`<native>`, for example `Context.run`) instead of raising. The check is cached in a `ClassValue`, and globals() is unchanged. Before the fix, asyncio debug mode broke: `traceback.extract_stack` hit the native frame, test_server hung, and `test_blocking_socket` ran away to 8.7 GB. Test: the case `frame_globals_native`, CPython-compared on 3 lanes and Windows. Fresh Opus review: accept after fixes, all applied. The review found no N3 socket defect hidden in any label (21 traced).

**Core defects, report only** (one-line repros in `E:\pyjvm-work\n3\t13\probe1.py`, `probe2.py`, `probe5.py`):
- `co_flags` is always 0, so `iscoroutinefunction` is False and mock uses MagicMock (15 tests).
- delattr ignores a class `__delattr__` (25).
- `bytes()` ignores `__bytes__` (13, including `test_huge_content*`, which spins because wsgiref stops after the Server line).
- `os.mkfifo` is absent (5).
- The compiler rejects `yield`/`await` inside AugAssign at compiler.py:2022, so all 45 sock_lowlevel tests fail to import; with that one line rewritten, 39/39 match.
- Smaller defects: pickle of builtin types at protocols 0-2, `repr(function)` without ` at 0x...`, object `__ne__`, coroutine `__name__`, partialmethod repr, mappingproxy pprint.

**Follow-up:** `WarningsModule.java:81` still raises RuntimeError when the stacklevel lands on a native frame.

**Checks:** L-min/S-min cases on 3 lanes (only the two known socket_posix_names lines differ); S-min pytest 99 per lane; W-min javac, methodsize 0 (5438), 16 Windows cases including the asyncio cases and frame_globals_native.


### 2026-11-27 N3 ticket 12 merged (b84d6ac..0916dc6, 16 commits)

Report `work/n3/cpython_test_socket.md`. test_socket, 3.15 lane, 751 tests, run through the guard wrapper `E:\pyjvm-work\n3\t12\t12_regrtest.py` (network/urlfetch/cpu off).
- CPython: 678 passed, 0 failed, 0 errors, 71 skipped.
- pyJVM: 663/5/10/71 (first pass 660/6/12/71).

16 tests differ, all labelled:

| Label | Tests |
|---|---|
| out of scope: family (CAN, ALG, VSOCK) | 10 |
| core GC timing | 3 |
| TestLazyImport (cpython_only) | 1 |
| test_socket_type (no immutable-type flag) | 1 |
| testUnencodableAddr (os.unlink surrogateescape) | 1 |

The ThreadedVSOCK error comes from the missing POSIX `os.uname`.

Before this ticket, all 52 ThreadableTest classes hung, because no builtin callable had `__call__`; their 532 tests now pass.

**Lead-approved core fixes (2.5)**, each a separate commit with a case that fails before:
- `__call__` on builtin callables. PyRuntime getattr/callMethod/callMethodDynamic: `hasNoOwnCall`, `builtinOwnsCall`/`inheritedCallBase`/`callSlot`. A class whose MRO reaches `type` or `staticmethod` gets the slot wrapper. User instances are unchanged; the miss path allocates nothing; the callMethod checks run after the fast paths. Case: `callable_dunder_call`.
- `_thread.exit` raises SystemExit; `_thread.exit_thread` alias; CPython argument texts. Case: `thread_exit`.
- A user exception class that reuses a builtin exception's name (multiprocessing.TimeoutError) no longer rewires the builtin's parent, in either EXCEPTION_PARENTS or EXTRA_EXCEPTION_PARENTS. Before: after `import multiprocessing`, a socket timeout escaped `except OSError`. Changes: `registerExceptionParent`, `BuiltinsExtra.exceptionMatchesValue` (identity match), compiler `_except_name_is_variable`. Case: `exception_builtin_name_shadow`.
- Metaclass class creation in `instantiateDefault`:
  - `MetaA('X', (), {})` and `type.__call__(MetaA, ...)` build a class through typeNew and run the metaclass `__init__`;
  - a metaclass with both `__new__` and `__init__` now runs `__init__`;
  - `isMetaclass` walks the MRO without allocating.

**Socket fixes (N3 files):**
- Timeouts accept `__index__`, and on 3.15 any real number, with per-version texts.
- Socket pickling gives CPython's texts; a subclass with `__getstate__` reduces normally.
- sendmsg/recvmsg_into accept PEP 688 `__buffer__` objects and call `__release_buffer__`.

**Review.** A fresh Opus reviewer ran three rounds: accept after fixes, then accept after one fix, then accept. Everything was applied, including the hot-path allocation and the metaclass `__new__` plus `__init__` gap.

**Core defects found, not fixed (planned for C1):**
- A class with two builtin exception bases gets a misordered MRO (`issubclass(Foo, LookupError)` is False).
- `type(int).__name__` is `'PyBuiltinType'`.
- No immutable-type flag.
- os.unlink surrogateescape.
- No general `__buffer__` protocol.
- `class S(staticmethod)` constructor.
- Unconsumed class kwargs are not rejected.
- Metaclass error texts.
- `type(f.__call__)` is not method-wrapper.
- A subclass overriding only `__reduce__` is ignored by the socket reduce_ex.
- 3.13 timeout text names `'Decimal'` (CPython `'decimal.Decimal'`).

**Checks on the final tree:**
- the three cases on 3 lanes;
- S-min pytest 97 per lane;
- W-min: javac, methodsize 0 (5455), 16 Windows cases.

The tree was rebased onto 91204e9 (tickets 13 and 14) at merge; W-min on the merged tree runs at ticket 15.

**Next:**
- rerun ticket 13's 21 `__call__` tests;
- ticket 15;
- phase C1 (core defects from N3) is being planned in `work/c1_plan.md`, on branch `c1` after N3.


### 2026-11-27 N3 ticket 13 rerun after ticket 12 (report only)

The 21 test_asyncio tests labelled "core `__call__`" were rerun on 3.15 (whole modules: test_selector_events, test_sendfile, test_base_events), under the guard wrapper.
- 20 now pass, as on CPython.
- `test_accept_connection_skip_connectionabortederror` still errors: create_task gets a MagicMock because `co_flags` is 0. It is relabelled "core `co_flags`", which now counts 16 tests.

Differing tests: 194, down from 214. `work/n3/cpython_test_asyncio.md` rows marked r4. Next: ticket 15.


### 2026-11-27 Status at pause (owner asked to pause at the next stopping point)

**Where N3 stands.** Branch `n3` is at 382946f: tickets 0-14 are merged, plus the ticket 13 rerun. Nothing has been pushed since n2. Ticket 15 is the only open N3 ticket.

**Ticket 15 (docs and final gates, Sonnet):**
- Branch `n3-t15` in `E:\pyjvm-work\wt-n3-A`. Docs commit 35a773b: "Sockets (N3)" in JVM_BACKEND.md, the N3 status in work/native_modules_plan.md, and the `conf_cases.sh` exit-status fix.
- L-full/W-full were cut off by a machine restart and started again. The agent is told to finish the run in progress, start nothing new, commit, release the run-lock and report which gate parts are done and how to resume the rest.
- Still to do after the gates:
  - a fresh Opus review;
  - the lead appends HANDOFF from the agent's proposed text (the agent does not edit HANDOFF);
  - merge into `n3`;
  - sync the WSL clones.
- Then N3 is ready for the owner to push.
- Resume note: if the agent's report is missing, check `git -C E:/pyjvm-work/wt-n3-A log n3-t15` and its logs under `E:\pyjvm-work\n3\`. Rerun any gate part that has no clean finish under the exclusive lock (`PYJVM_LOCK_EXCLUSIVE=1`), and compare with `work/n3/baseline.md`.

**After the restart (2026-11-27):** no committed work was lost. WSL came back with no java running and no run-lock files in `E:\pyjvm-work`. The WSL clones `~/pyjvm-n3-A/B/C` are at 382946f.

**Next phase: C1, core defects found during N3.**
- The plan is `work/c1_plan.md`, written by a Fable planner. It is not committed yet; commit it as the first commit on branch `c1`. Probe evidence is in `E:\pyjvm-work\c1\probe\`.
- 21 tickets (0-20) in waves A-H; mostly Opus for compiler, MRO, attribute-hook and reduce work.
- Main finding: most of the listed defects are symptoms of wider gaps:
  - user `__setattr__`/`__delattr__`/`__getattribute__` are never called;
  - plain instances can't be pickled or copied at any protocol (there is no `object.__reduce_ex__`);
  - Raise/Assert/Delete/with fail with await, as AugAssign does;
  - default reprs are Java toString;
  - `co_flags` is always 0;
  - surrogateescape paths fail;
  - `os.uname` and `os.mkfifo` are missing;
  - the exception MRO is wrong with two builtin bases;
  - `type(int)` is not `type`.
- Owner answers:
  - all tickets in C1, no split;
  - `__getattribute__` (T16) and method-wrapper types (T17) both run;
  - writable `C.__name__` gets a new ticket 19, with exception tables keyed on a fixed creation-name copy;
  - portable fixes also apply on Windows, with Windows gates compared against a new C1 baseline and every change explained;
  - chmod, access, link, symlink, readlink and utime move to libc in a new ticket 20.
- Lead decisions: keep both mid-phase full-gate checkpoints; T5 matches CPython per version for the `class E(ValueError, OSError)` constructor. Shapes with a Python `__init__`/`__new__` between the bases go back to the owner if they need a second primary base.
- C1 starts on branch `c1` from `n3` after ticket 15 merges. C1 ticket 0 takes a full-gate baseline, so it cannot overlap ticket 15's gates.

**Queue after C1:** N5 remainder (iso2022 codecs), then N6 (sqlite3, ctypes, curses).

**Owner items still open:**
- `tools/pyjvm_regrtest.py` never sets `test.support.use_resources`, so every resource counts as enabled; earlier phases may have run network tests.
- `E:\pyjvm\.venv313` has no pytest-timeout.
- asyncio echo is 22-28x slower than CPython.
- Cold exception formatting can take ~21 s under load.


### 2026-11-27 Paused: N3 ticket 15, L-full done, W-full not run

Ticket 15 stopped cleanly at the owner's pause. No processes or run-lock files are left, and WSL clone A is back at `win/n3`.

**Commits on `n3-t15`:**
- 35a773b: docs plus the conf_cases.sh fix;
- ff9a20a: STDLIB_STATUS.md and the manifest, regenerated on Linux.

**L-full at ff9a20a (exclusive lock, after the restart):**
- pytest 236 passed / 3 skipped (baseline 175/3).
- methodsize 0 of 5459 over 8000 bytes.
- conformance (429 cases per lane, 11 new):

  | Lane | Passed | Failed | Skipped |
  |---|---|---|---|
  | 3.15 | 423 | 3 | 3 |
  | 3.14 | 409 | 2 | 18 |
  | 3.13 | 400 | 2 | 27 |

- strict lane: 808 PASS, nothing else.
- The failing set is the baseline's (time_struct_time_and_strftime on all lanes, zlib_streams on 3.15) plus socket_posix_names, which shows only the two known gap lines (gai idna, gethostname without os.uname), accepted at I-D.
- Every baseline-passing case still passes, and the 10 other new cases pass on 3 lanes.

**STDLIB regen:** smoke 433/448, unchanged.
- The socket row's missing list is down to `CAPI`.
- multiprocessing.popen_forkserver now stops at `_multiprocessing`, where it used to fail with "No support for sending fds": the real socket path replaces a fallback.

**conf_cases.sh:** now exits with `$status` (1 only on FAIL/ERROR or a runner failure). The exit codes have not been confirmed by a run yet.

**To resume:**
1. Run W-full: `powershell -NoProfile -File E:\pyjvm-work\n3\t15\wfull.ps1` (about 1.5 h, exclusive lock, tree wt-n3-A, logs in `E:\pyjvm-work\n3\t15\wlogs\`). Expected: the baseline pass/fail sets identical by name, plus the 11 new cases. Check `E:\pyjvm-work` for leftover `run.lock*` files first.
2. Then a fresh Opus review of ticket 15.
3. HANDOFF entry: finalize from the agent's draft, filling in the W-full results.
4. Merge into `n3`, then sync WSL.
5. N3 is then ready for the owner to push; after that, C1.

L-full logs: WSL `~/pyjvm-work/logs/pyjvm-n3-A-ff9a20a/`, and `E:\pyjvm-work\n3\t15\lfull.out`.


### 2026-12-01 N3 ticket 15 merged (73fd018..1372975). Phase N3 done

**Docs:**
- JVM_BACKEND.md gets the "Sockets (N3: POSIX _socket)" subsection: classes, wait rule and limits, lifetime, names, families, test counts, and the 2.3 rules for test writers. It also records the SAFETY note that `tools/pyjvm_regrtest.py` leaves every resource enabled, network included.
- work/native_modules_plan.md: N3 status, deviations, and obligations for Windows phase C and N6 (`_ssl`).
- STDLIB_STATUS.md and the manifest are regenerated on Linux: smoke 433/448 unchanged, and the socket row is missing only `CAPI`.
- `conf_cases.sh` now exits 0 on pass and 1 on FAIL/ERROR or a runner failure. Checked: frames_basic gives 0, time_struct_time_and_strftime gives 1.

**L-full at ff9a20a** (the same tree as the merge, apart from the docs and the format_percent case):
- pytest 236 passed / 3 skipped; methodsize 0 of 5459; strict 808 PASS.
- Conformance:

  | Lane | Passed | Failed | Skipped |
  |---|---|---|---|
  | 3.15 | 423 | 3 | 3 |
  | 3.14 | 409 | 2 | 18 |
  | 3.13 | 400 | 2 | 27 |

- The failing set is the baseline's (time_struct_time_and_strftime on every lane, zlib_streams on 3.15) plus **socket_posix_names on all three lanes**. Its diff is only the two known lines: `gai idna` (no idna codec) and `gethostname`, where pyJVM raises AttributeError because there is no `os.uname`. So this departs from the plan's acceptance ("the six new cases pass"); it was accepted at I-D, and C1 adds `os.uname`.
- Every baseline-passing case still passes. The other 10 new cases pass on 3 lanes, and the skip lists equal the baseline by name.

**W-full:**
- methodsize 0.
- pytest 138 passed / 104 skipped (baseline 136/45). N3 added 61 pytest functions; 59 are Linux-only, and the 2 portable tests in test_posix_socket_resolver run. The reviewer checked this by name.
- Conformance:

  | Lane | Passed | Failed | Skipped |
  |---|---|---|---|
  | 3.15 | 425 | 1 | 3 |
  | 3.14 | 411 | 0 | 18 |
  | 3.13 | 402 | 0 | 27 |

  Passes are the baseline plus the new cases; skips equal the baseline.
- The one failure was **format_percent** (3.15), a reference flake not caused by N3:
  - `'%99999999999d' % 1` makes the reference CPython build a ~93 GiB string.
  - This host (63 GiB RAM, 105 GiB commit limit) now succeeds, then fails writing it (OSError EINVAL); at baseline it raised MemoryError, as pyJVM does.
  - N3 touched neither the case nor PercentFormat.
  - Fixed in c895f7a: a 20-digit width, which CPython rejects while parsing (`ValueError: width too big at position 0`). It passes on Windows 3.15 and Linux 3.15 (the case is gated to 3.15+). This also stops every gate from asking CPython for ~93 GiB.

**multiprocessing.popen_forkserver** now stops at `_multiprocessing` instead of "No support for sending fds". The cause is `reduction.HAVE_SEND_HANDLE` becoming true (CMSG_LEN/sendmsg exist), not an `except OSError` fallback. The module still does not import, and `reduction.DupFd` now takes the `resource_sharer` path, which nothing tests.

**Review.** A fresh Opus review checked every gate number against the logs and spot-checked 14 doc claims against the code. Verdict: accept after fixes, all applied:
- limits: MSG_DONTWAIT on a timeout socket, packet loss, multi-homed selection, herror untested;
- counts: test_socket 749 run plus 1 deselected; test_selectors +4 deselected;
- the popen_forkserver cause;
- the plan status line.

**Note for C1:** on Windows, `PyRuntime.getattr` is 7,858 bytes, against the 8,000 methodsize limit.

**Queue:** N3 is done; branch `n3` is ready for the owner to push. Next:
1. Phase C1, core defects (`work/c1_plan.md`, not committed yet; it becomes the first commit on branch `c1` from `n3`).
2. Windows phase C, moving onto SocketCommon.
3. N5 remainder (iso2022).
4. N6, where `_ssl` is the next blocker for HTTPS and asyncio TLS.


### 2026-12-01 C1 ticket 0: branch, slots, probes, baseline

Branch `c1` was cut from `n3` (4d95ffb); the plan was committed as c627cd2. Ticket 0 changes no runtime code. Its outputs are under `work/c1/`; `brief_common.md` and the scratch files are in `E:\pyjvm-work\c1\`.

**Slots:**
- Worktrees `E:\pyjvm-work\wt-c1-A/B/C` and WSL clones `~/pyjvm-c1-A/B/C` (remote `win`; `.venv31x` linked to `~/pyjvm-n0`'s).
- `E:\pyjvm-work\c1\refresh_all.sh` detaches all three WSL clones at `win/c1`.

**Probes** (`work/c1/probes/`): the planner's CPython and POSIX probes were rerun on 3.13, 3.14 and 3.15 and match the stored outputs.
- The comparison was against those stored outputs, not row by row against plan section 3.
- p4 has no stored output.

**C1 baseline** (`work/c1/baseline.md`, `baseline_cases.tsv`): built from N3 ticket 15's full gates at ff9a20a, plus `format_percent` rerun at c1. C-full was not rerun: `runtime/`, `pyjvm315/`, `tests/` and `tools/` differ only in that case.

| OS | Lane | Passed | Failed | Skipped |
| --- | --- | --- | --- | --- |
| Linux | 3.15 | 423 | 3 | 3 |
| Linux | 3.14 | 409 | 2 | 18 |
| Linux | 3.13 | 400 | 2 | 27 |
| Windows | 3.15 | 426 | 0 | 3 |
| Windows | 3.14 | 411 | 0 | 18 |
| Windows | 3.13 | 402 | 0 | 27 |

- Linux failures: socket_posix_names and time_struct_time_and_strftime on every lane, plus zlib_streams on 3.15.
- Linux: pytest 236 passed / 3 skipped; strict lane 808.
- Windows: pytest 138 passed / 104 skipped.
- methodsize 0 on both.

**Per-ticket gates:**
- `work/c1/kmin.sh` at the base, with the compiler step on:
  - javac clean; methodsize 0;
  - core set on 3.15: 162 PASS, 2 SKIP, out of 164;
  - old lanes: 12 PASS;
  - L-min: 26 PASS, 1 SKIP;
  - selfhost plus exec_backend: 11 passed.
  - Pass list: `kmin_base_passlist.txt`.
- `work/c1/wmin.ps1` at the base: javac clean; methodsize 0; pytest 7 passed; 14 of 14 cases pass.
- The `show_locks` lines added to `kmin.sh` after review are syntax-checked but have not run yet.

**Guard** (`work/c1/regrtest_guard.py`):
- It denies network, urlfetch and cpu even when `use_resources` is reset to None.
- It refuses to start with any form of `-u network`/`all` or with `C1_RESOURCES` naming network, and refuses any `regrtest` test, since those start unguarded `-m test` children.
- Its self-check has been run on WSL 3.15 only; the uv-managed Pythons have no `test` package.

**Review:** a fresh Opus review gave "accept after fixes". It checked baseline totals and names against the source logs on 5 lanes. Its 8 minor findings and nits were all applied:
- timeouts on the javac and methodsize steps of `wmin.ps1`;
- plan sections 2.2-2.5 pasted into the brief;
- cpu hardening and the regrtest refusal in the guard;
- the stale Windows self-check log removed;
- held run-lock slots printed after a timeout;
- a pass list written without a BOM.

**Next:** wave A (T1 suspension in statements, Opus; T2 surrogateescape paths, Sonnet; T4 `__bytes__`, bytes concatenation and `__missing__`, Sonnet).


### 2026-12-01 C1 ticket 4 merged (a502419): `__bytes__`, bytes concatenation, `__missing__`

**What changed:**
- `bytes(obj)` calls `type(obj).__bytes__`; a bytes-subclass result is returned unchanged.
- The non-bytes TypeError text is chosen per lane. 3.15 uses the module-qualified name (`Outer.BS.__bytes__() must return a bytes, not int`); 3.13 and 3.14 say `__bytes__ returned non-bytes (type int)`.
- `bytes()`/`bytearray()` raise `cannot convert 'X' object to bytes/bytearray`, including for builtin functions such as `bytes(len)`, and `string argument without an encoding`.
- `bytes`/`bytearray` + an `array`, a `memoryview` or a bytes subclass concatenates; anything else raises `can't concat X to bytes`.
- A dict subclass's bound `__getitem__` runs `__missing__` and rejects keywords (`NativeSubclassMethods.instanceAttribute`).
- `byteValue` now says `'X' object cannot be interpreted as an integer`, which corrects the TypeError text of `bytearray.append`, `insert`, `remove` and `__setitem__`. `memoryview.__setitem__` still differs.
- New helper `BytesSupport.java`. New cases: `bytes_dunder_bytes`, `bytes_concat_buffer`, `dict_missing_bound_getitem`.

**Tests:**
- Before the change: all three cases failed on Windows 3.15 (`'B' object is not iterable`, `numeric operand required: bytes`, `KeyError 3`).
- After:
  - the cases pass on Linux and Windows, 3.13-3.15;
  - K-min: core 164 PASS / 2 SKIP, old 12, L-min 26 PASS / 1 SKIP, methodsize 0;
  - W-min: 17 of 17;
  - no regression against the base pass lists.

**Review:** a fresh Opus review gave "accept after fixes"; all were applied (qualified name, subclass result kept, keyword rejection, `bytes(len)`). It confirmed that `add` gains only two `instanceof` tests and no allocation.

**Not fixed here:** the unhashable-key text gap. It is recorded as C1-F5 in plan section 7, together with C1-F1..F4 found by T1.


### 2026-12-01 C1 ticket 2 merged (4a12101): POSIX paths with surrogateescape

**What changed:**
- New `PosixOsPaths.java` (POSIX only, behind `IoFd.KERNEL`, listed in `POSIX_FFM_CLASSES`):
  - libc `mkdir`, `rmdir`, `unlink`, `remove`, `rename`, `replace`;
  - `listdir` and `scandir` via a raw `open` plus `getdents64`. The layout was measured in `work/c1/measure/dirent64.c`. The directory fd is closed in a `finally`, and a malformed `d_reclen` raises EIO;
  - a kernel DirEntry.
- `PosixModule.pathString` decodes bytes paths with surrogateescape on POSIX.
- Errors keep `filename`/`filename2` in their original type.
- `dir_fd` other than None raises NotImplementedError.
- `PosixModule.resolve` maps `InvalidPathException` to FileNotFoundError (ENOENT). So `chdir`, `chmod` and `utime` on a name java.nio cannot hold raise FileNotFoundError, and `access` gives False. `chmod`, `access` and `utime` move to libc in T20; `chdir` through nio stays a known gap (plan 7).

**Windows behaviour change** (for the C-C report, Q6):
- `DirEntry.is_junction()` is new. `os.walk` and `shutil.rmtree` used to raise AttributeError on 3.13-3.15 and now work.
- On Windows it returns the JDK's `isOther()`, or False on an IOException. It has not been tested on a real junction.
- On Linux it is always False.

**Tests:**
- Before the change: the case stopped with `TypeError: Malformed input or input contains unmappable characters`, and 2 of 3 pytests failed.
- After:
  - case `os_surrogate_paths` passes on Linux 3.13-3.15; Windows prints `nt`;
  - `tests/test_posix_paths.py`: 3 passed;
  - K-min equals the base plus the new case, methodsize 0;
  - S-min 82 PASS / 2 SKIP / 3 FAIL (the baseline's `socket_posix_names`); S-min pytest 97 passed;
  - W-min 15 of 15.
- After rebasing onto `c1` (with T4), javac is clean.

**Review:** a fresh Opus review checked the descriptor handling, buffer bounds and Windows reachability, and gave "accept after fixes". All fixes were applied: the nio regression mapping, `is_junction` on IOException, `scandir`'s name in the NUL message, the None-path message, "takes exactly", and a NUL test path inside the temp dir.


### 2026-12-01 C1 ticket 1 merged (0cc3f40): suspension inside statements

**What changed** (compiler, `_compile_generator_resume` only):
- A `yield` or `await` now works inside AugAssign, Raise, Assert, Delete and `with` context expressions, in CPython's evaluation order (plan 3.3).
- Values that must survive the suspension are kept in the generator env; the right side and the result are JVM locals only after the last suspension.
- After a resume, statements inside a generator except-handler reload the handled exception from the env, with a `checkcast` to Throwable. Before, `except: yield; raise X` and `with`/`try` after a suspension failed to build ("Expected reference at N").
- Statements without a yield compile exactly as before, apart from that reload inside such handlers.

**New case:** `generator_suspend_statements`. Its CPython output is identical on 3.13-3.15. Some rows are narrowed for runtime defects, and each such row names its follow-up ID (C1-F1..F4, plan section 7).

**Tests:**
- Before the change: `UNSUPPORTED ... yield inside AugAssign is not implemented yet`.
- After:
  - the case passes on Linux and Windows, 3.13-3.15;
  - W-min 15 of 15;
  - K-min core 163 PASS / 2 SKIP, old lanes 12, L-min 26 PASS / 1 SKIP;
  - selfhost plus exec_backend 11 passed; test_stackmap 14 passed;
  - no regression against the base lists.
- The case's first cold 3.15 run takes about 366 s, so `kmin.sh` now gives the first new case 900 s (C1-F7).

**Review:** a fresh Opus review gave "accept after fix". It asked for:
- the handled-exception reload for every statement in a handler, not only `raise`;
- tagged workaround comments;
- re-entry and `async with` rows.

A re-review checked that the checkcast is sound: the env slot is written only at handler entry. It probed nested, re-entered and coroutine handlers against CPython.

**Found here, not fixed:** C1-F6. A function called inside a generator handler, or an exception sent in by `throw()`, gets `__context__` None.


### 2026-12-01 C1 ticket 5 merged (4efb531): exception classes with several builtin bases

**What changed:**
- Exception classes with several builtin bases get CPython's C3 `__mro__`, `mro()` and `__bases__`, built once at class creation (`PyClass.fullMro`/`declBases`). `mro` is the projection onto PyClass. `typeMro` returns the cached list.
- `issubclass`, `isinstance`, `except` and `super()` follow that order.
- `str()` uses the `__str__` of the first builtin in the MRO that defines one. This also fixes `str()` of KeyError subclasses: `"'k'"`, not `k`.
- Instances get an OSError layout and fields wherever OSError stands among the bases.
- `OSError.__new__` parses its arguments according to which builtin `__init__` the MRO resolves to, per lane (Q8).
- On 3.14+, `super().__init__` skips builtin exceptions that have no `__init__` of their own (`PyClass.OWN_INIT_314`, in `superAttribute`). A plain `ValueError.__init__` attribute still resolves, as in CPython.
- A non-OSError builtin `__new__` on an OSError-layout class raises CPython's "X.__new__(C) is not safe, use Y.__new__()". Y is the first type up the base chain that has no Python `__new__`.

**Lines granted by the lead, outside the Owns line:**
- `superAttribute`;
- `callBuiltinTypeMethod`'s `osNew` guard;
- `BuiltinsExtra.initOSErrorFields`;
- `ExceptionGroupSupport.exceptionNew`.

**Tests:**
- Measurements: `work/c1/measure/t5_exc_shapes*` and `t5_stdlib_mro.py`. The `__mro__` of 25 stdlib exception classes is unchanged.
- Before the change: Windows 3.15 failed on the case. Wrong MRO `[Foo, ValueError, KeyError, Exception, BaseException, LookupError, object]`; `AttributeError: ... 'errno'`.
- After:
  - case `exception_multi_base_mro` passes on Linux and Windows, 3.13-3.15;
  - K-min core 166 PASS / 2 SKIP, old 12, L-min 26 PASS / 1 SKIP, methodsize 0 (getattr 7579 bytes);
  - W-min 15 of 15.

**Review:** two rounds plus a delta re-review. Accepted; the "is not safe" class name was fixed. Hot paths: `classExcIs` is untouched, and the new `superAttribute` test runs only after a builtin-method hit.

**Open:**
- C1-F8: S2 on 3.13, and `E(None, None)` with OSError as a later base.
- C1-F9: `VO.__new__` AttributeError; `ValueError.__new__(KeyError)` not rejected; reprs of builtin `__init__`; copy/pickle of exceptions (T10).


### 2026-12-01 C1 ticket 3 merged (fbcb06b): os.uname and os.mkfifo on POSIX

**What changed:**
- New `PosixOsSys.java` (POSIX only):
  - `os.uname` on libc `uname`, returning `posix.uname_result`. The 390-byte utsname layout was measured in `work/c1/measure/utsname.c`.
  - `os.mkfifo` on libc `mkfifoat`. Arguments are converted in CPython's order: path with its NUL check, then mode, then dir_fd.
  - `dir_fd` takes an int or an `__index__` object, with CPython's errors: "argument should be integer or None, not X", and "fd is greater than maximum" / "fd is less than minimum".
  - Errors carry no filename. `HAVE_MKFIFOAT` is set.
- `platform.uname()`, `platform.system()` and `sysconfig.get_platform()` now take the real `os.uname` path.
- `os.mknod` is still absent.

**Tests:**
- Before the change (a6c2c1d): the case failed on 3.15 with `AttributeError: module 'os' has no attribute 'uname'`, and the pytests failed the same way for `uname` and `mkfifo`.
- After the change (at eadcd34 plus T3):
  - case `os_uname_mkfifo` passes on Linux 3.13-3.15 and on Windows (`nt`);
  - `tests/test_posix_paths.py`: 5 passed;
  - K-min core 166 PASS / 2 SKIP, old 12, L-min 26 PASS / 1 SKIP, methodsize 0;
  - W-min 15 of 15.
- S-min last ran at a6c2c1d, before the review round and the rebase onto T5: 88 PASS / 2 SKIP / 3 FAIL (the baseline's `socket_posix_names` on its `gai idna` line), and S-min pytest 97 passed. It was not rerun after the review fixes, which touch only `mkfifo` argument conversion. The C-C checkpoint's C-full covers it.

**Review:** a fresh Opus review gave "accept after fixes": the NUL check comes first, `dir_fd` is converted as CPython does, rows were added for those cases, and the rebase onto T5's OSError layout was done. All fixes were applied; the lead checked the delta.


### 2026-12-01 C1 ticket 8 merged (ccbec5e): inherited builtin slots on classes and instances

**What changed** (`PyRuntime.java`, plus one call site in `SysExtras.java`):
- **Slot lookup.** Classes and instances inherit builtin slots through `classMiss` and `instanceMiss`. These run after the class's own attributes and native members, and before the metaclass and `__getattr__`.
- **Interned slots.** Builtin slots are interned per (type, name) by `builtinSlot`, so `P.__ne__ is object.__ne__` and `str.upper is str.upper` hold. A hit allocates nothing.
- **object methods.** `object` has its own `__eq__`/`__ne__`/`__lt__`/`__le__`/`__gt__`/`__ge__`, `__sizeof__` and `__subclasshook__` (`objectCompare`).
- **Exception `__str__`/`__repr__`.** Called through the type, they use the builtin that owns them, with CPython's descriptor errors. The owners are BaseException, KeyError, OSError, BaseExceptionGroup, the three Unicode errors, SyntaxError and ImportError. Errors from the `__init__` descriptor follow each lane.
- **Unhashable subclasses.** Subclasses of `list`, `dict`, `set` and `bytearray` have `__hash__` None.
- **Class `__dict__`.** It has `__doc__`, no `__qualname__`, and keeps a `__name__` defined in the class body.
- **`sys.getsizeof`.** For a class it uses the metaclass `__sizeof__` plus 16 for the GC header, as CPython does.
- **Left for T10.** `__reduce__`, `__reduce_ex__` and `__getstate__` are excluded.

**Lines the lead granted outside the Owns line:**
- the getattr head returns `builtinSlot(type,name)`;
- the `exceptionSlotCall` line in `callBuiltinTypeMethod`;
- the `exceptionInitError` throw;
- the `getsizeof` call site in `SysExtras`.

**Tests:**
- Before the change (`E:\pyjvm-work\c1\t8\before-win315.log`), all three new cases failed: `P().__ne__` raised AttributeError, `HE.__init__` was missing, `'__name__' in C.__dict__` was True, and `_test_simple_enum` reported a mismatch on `__name__`.
- After:
  - cases `object_slots_inherited`, `exception_class_slots` and `class_dict_view` pass on Linux 3.13-3.15 and on Windows 3.15;
  - K-min: core 168 PASS / 2 SKIP, old 12, L-min 26 PASS / 1 SKIP, methodsize 0 over (getattr 7243 bytes);
  - W-min 17 of 17;
  - nothing lost against the base lists.

**Review:** a fresh Opus review gave "accept after fixes": the `getsizeof` regression, invented `__str__` text for exception groups, Unicode errors, SyntaxError and ImportError, unhashable subclasses, and a body `__name__`. A delta re-review accepted the fixes, with probes on three lanes. Gaps it found are listed as C1-F10 in plan section 7.


### 2026-12-01 C1 ticket 6 merged (e927043): code objects

**What changed:**
- **`co_flags`** is built from the function's metadata plus scope facts the compiler emits at definition time (`setFunctionCodeFacts`). These cover generator, coroutine and async-generator, varargs, docstring, CO_NESTED, and the 3.14+ method bit.
  - "Nested" means the function is enclosed by a function, lambda, comprehension or PEP 695 type-parameter scope.
  - "Method" means its immediate scope is a class body.
  - The 3.14+ bits are gated on `LangVersion`.
- **Other fields:** `co_argcount`, `co_posonlyargcount`, `co_kwonlyargcount`, `co_varnames`, `co_nlocals`, `co_freevars` and `co_qualname` come from the function.
- **Code object identity:** `f.__code__` is cached. `gi_code` and `cr_code` follow the function's current `__code__`, on both the plain and the traced call paths. Every `co_*` attribute is read-only.
- **Qualnames:** lambda and genexpr qualnames come from a compiler walker. Lambdas inside lowered annotations take the enclosing scope's name.
- **`code.replace`:**
  - With no arguments it returns a copy.
  - `co_flags=` is supported, with CPython's type, range and sign errors.
  - Any other keyword raises NotImplementedError naming it.
  - This makes `types.coroutine` work: a generator whose code has CO_ITERABLE_COROUTINE is awaitable.
- **Equality and isinstance:** `PyCode` `==` and `hash()` agree. `isinstance` works for `types.CodeType` and `types.GeneratorType`.

**Edits outside the Owns list, approved by the lead after review:**
- `PyFunction.invokeStatic` and `invokeStaticTraced`: set `PyGenerator.function`;
- `awaitIterator`: the iterable-coroutine check;
- `isInstance`: the code and generator cases;
- `hash()`: the `PyCode` branch;
- `callMethod`: the `replace()` path;
- the compiler's scope facts and qualname walker.

**Tests:**
- **Before** (Windows 3.15), `co_flags` was 0 and the argument counts were 0. Every lambda's qualname was `<lambda>`, the identity checks were False, and assigning a `co_*` attribute raised TypeError.
- **After**, on the rebased commit with T8:
  - case `code_object_flags` passes on Linux 3.13-3.15 and Windows 3.15;
  - K-min with the compiler step: core 168 PASS / 2 SKIP of 170, old 12, L-min 26 PASS / 1 SKIP, selfhost plus exec_backend 11 passed;
  - methodsize 0 over (getattr 7227 bytes);
  - W-min 15 of 15, exit 0;
  - no passes lost against the base lists.

**Review:**
1. A fresh Opus review gave "accept after fixes". Its findings: `asyncio.sleep(0)` broke under `sys.settrace`/`setprofile`; `gi_code` kept the old code after `types.coroutine`; CO_NESTED and the method bit were derived from the qualname; genexp lambda qualnames were wrong; `replace` had the wrong errors.
2. A delta re-review found that `==` and `hash()` disagreed, and that lambda qualnames inside annotations were wrong on 3.14+.
3. All of these are fixed.

**Open (plan section 7):** `co_freevars` misses variables that only pass through; `del code.co_flags` raises TypeError; other `replace` keywords are unsupported; `isinstance(bound_method, types.MethodType)` is False.


### 2026-12-01 C1 ticket 20 merged (f6f0430): six POSIX path functions on libc

**What changed:**
- `os.chmod`, `access`, `link`, `symlink`, `readlink` and `utime` now use libc on POSIX: `fchmodat`, `faccessat`, `linkat`, `symlink`, `readlink` and `utimensat`. `PosixOsPaths` installs them. The Java versions in `PosixFiles` stay for Windows, unchanged.
- **Argument handling:**
  - Arguments bind as Argument Clinic does.
  - Paths use surrogateescape and the emulated cwd.
  - `__fspath__` is called once per argument.
  - `filename` and `filename2` keep CPython's types.
- **Per-function behaviour:**
  - `symlink` passes its target verbatim, never joined to the cwd.
  - `readlink` grows its buffer from 1024 bytes to 64 MB, so it cannot truncate.
  - `utime` passes nanosecond timespecs. It floors floats, needs an exact tuple, and honours an int subclass's `__divmod__`. Its TypeError texts follow each lane.
  - `link` follows symlinks by default from 3.14 on.
  - `access` uses the real ids, or the effective ids with `effective_ids=True`, and never raises for a failing check.
  - `chmod(follow_symlinks=False)` on Linux raises CPython's NotImplementedError.
  - `follow_symlinks` and `effective_ids` are honoured.
- **Not supported:**
  - A `dir_fd` other than None raises NotImplementedError.
  - An int path given to `chmod` or `utime` keeps the old TypeError.
- The measurement is in `work/c1/measure/paths2-31x.txt`, made with `paths2_probe.py` on three lanes.

**Incident:** during the failing-before runs, the old Java implementation resolved `""` and `dir_fd`-relative names against the working directory.
- The case's `os.chmod("", 0o600)` set `~/pyjvm-c1-B/tests/conformance` to 0600. With the owner's approval, the lead restored it to 755 and reset the clone.
- The first version of the probe changed the mode and times of its own folder, `E:\pyjvm-work\c1\t20`, and created a stray symlink `s14` there through a `dir_fd` row. The lead deleted `s14`.
- The case, the probe and the pytests now `chdir` into their own mkdtemp before any relative row, and pass no `""` to any function that writes.
- Lesson for later tickets: under the old implementation, never pass `""` or a `dir_fd`-relative name to a path function.

**Tests:**
- Before the change, the new rows failed on 3.15 with `TypeError: Malformed input ...` at the surrogate symlink target. The old Java differed from CPython on almost every measured row.
- After, on c1 with T8:
  - the `os_surrogate_paths` ticket-20 section passes on Linux 3.13-3.15 and prints `nt` on Windows;
  - `tests/test_posix_paths.py`: 7 passed, including a 2000-round descriptor count and shutil, tempfile and pathlib on a temp tree;
  - K-min: core 168 PASS / 2 SKIP, old 12, L-min 26 PASS / 1 SKIP, methodsize 0 over;
  - every `os_*` and `io_*` case plus S-min on three lanes passes. The exception is `socket_posix_names`, which fails on the baseline's `gai idna` row;
  - S-min pytest: 97 passed;
  - W-min: 15 of 15, exit 0;
  - no passes lost against the base lists.

**Review:**
1. A fresh Opus review gave "accept after fixes". The probe was unsafe under the old implementation. `chmod` with `follow_symlinks=False` raised the wrong exception. `utime` accepted tuple subclasses. There were nits about `__fspath__` and `__divmod__`.
2. A delta re-review accepted the fixes. It checked every row that writes, under both implementations.

**Open (plan section 7):**
- A `__divmod__` returning NotImplemented is not handled.
- `dir_fd` is unsupported.
- The `os.supports_*` sets are empty.


### 2026-12-01 C1 ticket 7 merged (02df482): type(int) is type; pickling builtin types and functions

**What changed** (`PyRuntime.java`):
- **`typeName`.** It returns `"type"` for `PyBuiltinType`, so `type(int) is type`. Error texts that used to say `'PyBuiltinType' object` now say `'type' object`.
- **`type(int)` calls.** `type(int)(5)`, `type(int)('Q', (int,), {})`, `int.__class__ is type` and `copy.copy(type(int))` now match CPython.
- **Builtin functions** (`PyBuiltinFunction`, via `builtinFunctionAttr`):
  - `__module__` is `'builtins'`.
  - `__reduce__` and `__reduce_ex__` return the function's name, with CPython's argument checks:
    - `__reduce__` takes no arguments;
    - `__reduce_ex__` takes exactly one index argument in C-int range, or raises OverflowError;
    - neither takes keywords.
- **`NativeFunction`** (via `nativeFunctionAttr`):
  - It reduces by name, with the same checks.
  - It has no `__module__`, so `pickle.whichmodule` scans `sys.modules`.
- **Pickling.** Builtin types and functions pickle at protocols 0-5. Bytes at protocols 0-2 (`c_codecs\nencode`) match CPython byte for byte.
- **Granted line.** The lead granted `|| obj instanceof PyBuiltinFunction` on the `callMethod` line.

**Tests:**
- **Before:** `type(int)` was `PyBuiltinType`, and pickling any builtin type raised "Can't pickle PyBuiltinType object".
- **After:**
  - cases `type_of_builtin_type` and `pickle_builtin_types` pass on Linux 3.13-3.15 and Windows 3.15;
  - K-min: core 168 PASS / 2 SKIP, old 12, L-min 26 PASS / 1 SKIP, methodsize 0 over;
  - W-min 16 of 16;
  - no status changed against the base lists.

**Review:**
1. A fresh Opus review gave "accept after fixes": the reduce hooks ignored their arguments. It found no regressions; many probes improved.
2. A delta re-review asked for `__index__`, int-subclass and C-int range handling in `__reduce_ex__`. That was fixed with `BuiltinsExtra.rangeIndex` plus an OverflowError above 31 bits, and the fix matches the reviewer's suggested change.

**Open (plan section 7):**
- class-bound natives reduce to a bare name (CPython: `(getattr, (owner, name))`);
- `NativeFunction` has no `__module__`;
- the `object.` vs `builtin_function_or_method.` error prefix depends on the call form;
- error texts for type operands (`int.nope`, `len(int)`, `setattr(int, ...)`, `int + 1`);
- `type.__bases__` and the unbound `type` methods are missing.


### 2026-12-01 C1 ticket 9 merged (8c26928): the general PEP 688 buffer protocol

**What changed:**
- **New `BufferProtocol.java`** (pure Java, portable). It handles acquire, release, copy and memoryview, following CPython's `slot_bf_getbuffer`/`slot_bf_releasebuffer` rules and each lane's error texts.
  - `__buffer__` must return a memoryview. On 3.15 the error text uses the qualname.
  - Exceptions from `__buffer__` propagate. `__bytes__` is tried before `__buffer__`.
  - A raising `__release_buffer__` goes to the unraisable hook ("Exception ignored in __release_buffer__ of NAME", object None).
  - Only a `__release_buffer__` written in Python is called; array's builtin one is skipped.
- **Flags.** `bytes()`, `bytearray()` and `memoryview()` pass 284. These pass 0: join, concat, startswith/find/replace, hexlify, struct, hashlib, `IoUtil.bytesLike`, `bytearray.extend`, `bytearray +=`, `str(x, enc)` and bytes containment. `int.from_bytes` passes 284 before 3.15 and 0 on 3.15.
- **Subclasses.** A per-class cached flag (`PyClass.bufferKey`) answers "`__buffer__` resolves to Python". The answer is tied to a global `AtomicInteger` epoch, bumped after a class attribute changes and after `computeMro`.
  - The flag is checked before the payload, so subclasses of bytes, bytearray and array export through their Python `__buffer__`.
  - A builtin base cuts the MRO walk, so `class X(bytes, Mix)` uses the bytes data.
  - As in CPython, a bytes subclass is still read by type by: `bytes()`, startswith/endswith, `str(o, enc)`, `from_bytes` before 3.15, the center/ljust/rjust fill, and the `bytes.translate` table and delete argument.
- **Managed buffer.** `memoryview(m)`, slices and `cast` share one record with a count of live views, and `__release_buffer__` runs on the last release. The view `__buffer__` returned is never released by the consumer, so an exporter that caches its view keeps working.
- **Released views:**
  - they raise ValueError for every lane-existing method and attribute;
  - they compare by identity (in `eq` and in both Java `equals` directions) and keep a hash cached before release;
  - repr is `<released memory at ...>`;
  - consumers raise CPython's wrapped TypeErrors.
- **Error texts.** Errors are wrapped with CPython's texts for join ("sequence item N: expected a bytes-like object, T found"), startswith/endswith (TypeError only), `str(x, enc)`, extend and `bytearray +=`.
- **Builtins.** bytes, bytearray, memoryview and array gain a builtin `__buffer__`. All but bytes also gain `__release_buffer__`. `collections.abc.Buffer` works.
- **Sockets.** `PosixSocketMsg` now uses `BufferProtocol`; its `w*` texts are unchanged.
- **Hot paths.** getattr is 7270 bytes, up from 7227. The added line is inside the `PyMemoryView` branch and costs a live view one field read.

**Lines the lead granted outside Owns:**
- `IntMethods.fromBytes`, `bytearray.extend`, the `NativeSubclass` `str(obj, enc)` decode, `PyRuntime.contains`, and `bytearray +=` (the iadd branch);
- the scope lines acknowledged after review: `nativeDirNames`, `builtinHasMethod`, `requireBytesLike`, `NativeSubclassMethods`, `concatBuffer`, `PyClass.bufferKey`/`computeMro`, `classAddAttr`/delattr, `binaryStartsEnds`/`binaryJoin`/`binarySlice`, `eq`, and hash.

**Measurement:** `work/c1/measure/t9_buffer_flags.py`, with `buffer_flags-31x.txt` from three lanes.

**Tests:**
- Case `buffer_protocol_pep688` passes on Linux 3.13-3.15 (plus two reruns) and on Windows 3.13 and 3.15.
- K-min: core 168 PASS / 2 SKIP, old 12, L-min 26 PASS / 1 SKIP, methodsize 0 over.
- S-min: 36 PASS plus the pre-existing `socket_posix_names` FAIL (`gai idna`); pytest 97 passed; `test_posix_socket_msg.py` 11 passed.
- W-min 15 of 15, pytest 7.
- No row lost against the base lists.

**Review:**
1. A fresh Opus review gave "accept after fixes": subclass `__buffer__` was ignored; early release with derived views; raw error texts; released views were usable; `bytearray +=` was not wired.
2. Round 2: the cached returned view was released; a center-fill regression; released-view `==`, repr and hash; a builtin base before a mixin; the epoch race.
3. Round 3: array's builtin `__release_buffer__` was called; a `bytes.translate` table regression; a released view inside `in`; hash text; 3.13 unknown names; epoch ordering.
4. All of these are fixed. The lead checked the round-3 fixes by reading the code.

**Open (plan section 7):**
- `codecs.decode(Buf())` is not wired.
- `getattr` of memoryview methods (bound-method fetch) fails.
- join releases item by item; CPython holds every buffer until the join finishes.
- Dropped views never call `__release_buffer__` (GC timing).
- A `__release_buffer__`-only subclass is never called.
- `releaseSelf` skips its source check.
- BytesIO passes flags 0, where CPython passes 8.
- Older bytes-subclass gaps remain.
- Nested-lambda compiler bug: a free variable resolves to a global.


### 2026-12-01 C1 checkpoint C-C passed (c1 at 4dab6ad)

**What ran:** a full gate run (C-full) on Linux and Windows, after waves A-C (tickets 1-9 and 20). Every step took the exclusive run lock and ran under its own timeout; nothing hung. The cases were compared one by one, by name, with `work/c1/baseline.md`.

**Results:**
- **Linux:**
  - pytest: 243 passed, 3 skipped.
  - methodsize: 0 over 8000 bytes.
  - Conformance: 437 / 423 / 414 passed on 3.15 / 3.14 / 3.13.
  - Strict lane: 808 PASS.
- **Windows:**
  - pytest: 138 passed, 111 skipped.
  - methodsize: 0 over 8000 bytes.
  - Conformance: 440 / 425 / 416 passed, 0 failed.

**Against the baseline:**
- No case that passed at the baseline fails or is missing.
- The failing sets equal the baseline's.
- All 14 new C1 cases pass on three lanes on both systems. The two POSIX-only cases print `nt` on Windows.
- The 7 extra Linux tests and 7 extra Windows skips are T20's new `tests/test_posix_paths.py`.
- **Windows:** no baseline case changed result or output, and no `Windows*` file changed. The portable fixes reach Windows only through the new cases.

**Report:** `work/c1/checkpoint_cc.md`.
**Scripts:** `E:\pyjvm-work\c1\cc\` (`lfull.sh`, `gate_step.sh`, `wfull.ps1`, and `compare.py`, which compares with the baseline by name and counts the directory cases separately).

**Next:** wave D (T10, T11, T12).

### 2026-12-01 C1 ticket 12: descriptor subclasses, class keywords, type.__call__ (c1 7d6fbba)

**What changed**
- **Descriptor subclasses.** Subclasses of staticmethod, classmethod and property now run `__new__` and `__init__`, and an instance of a staticmethod subclass can be called.
  - The kind is cached in `PyClass.descriptorKind`. `isMetaclass` now reads `PyClass.metaKind`.
  - Both fields are set once, in `classKinds()` after `computeMro`, so an ordinary `C()` adds only field reads.
- **Re-initialising a builtin descriptor** (`property().__init__(f)`, `staticmethod(f).__init__(g)`) replaces its callable, as CPython does.
  - `final` was dropped from four fields in `PyManagedProperty` and `PyMethodDescriptor`.
  - Classes that cached a PyMethod from that descriptor are refreshed. A weak map is written only when `classAddAttr` caches such a method; nothing is added to the method-call path.
- **Class keywords.** Keywords that nothing consumes now reach `object.__init_subclass__` and raise, with or without a metaclass.
- **`type.__call__`, `super().__call__` and `type.__new__`** now take keywords.
- **CPython error texts** for `typeNew` and `__init_subclass__`, using `__qualname__`.
- **3.15 descriptor argument validation** is gated by `LangVersion`. `Init(len,'t')` keeps the 3.13/3.14 behaviour on those lanes.

**Lines outside the owned methods (lead-approved)**
- `builtinHasMethod` and `callBuiltinTypeMethod`: one line each, the descriptor `__init__`/`__new__`.
- `callFunction`: the staticmethod-instance call.
- getattr: `__init__` on the two descriptor branches.
- `classMiss`: `__init_subclass__`.
- `classAddAttr`: one `descriptorInstalled` line.

**Method sizes:** getattr is 7350 bytes (was 7270).

**Cases:** `descriptor_subclass_init`, `class_keywords_rejected` and `type_call_keywords` are new.

**Review:** one review and two delta reviews.
- Fixed: silent re-init, the stale cached method, the property name reset, and the texts.

**Gates:**
- K-min and W-min match the base.
- The new cases pass on three lanes on both OSes.
- 75/75 in the metaclass and typing set; 66/66 in the related set.

**Open:**
- `__isabstractmethod__` on sm/property.
- Property subclasses lack getter/setter/deleter.
- `C.__init_subclass__` equality, repr and `__self__`.
- Subclass descriptors become builtins in the class `__dict__`.
- Further gaps are listed in plan section 7.

### 2026-12-01 C1 ticket 11: generator names and default reprs (c1 f1db626)

**What changed**
- **Generator, coroutine and async-generator names.** `__name__` and `__qualname__` can be assigned, and they are taken from the function's current names, so renaming a function before calling it carries through.
  - The compiler passes the qualname through new `make*Q` entry points. The six-argument ones are kept.
- **Default reprs** live in the new `DefaultRepr` class. It covers:
  - functions, by qualname;
  - generators and coroutines;
  - staticmethod and classmethod;
  - builtin functions and methods, including type-bound ones;
  - `object()`;
  - instances, as `<module.Qual object at 0xN>`.
  - `id()` is taken only when a repr is produced.
- **Genexpr frames** are named `<genexpr>` and carry the real file and line. The compiler uses `ast.copy_location` in `_emit_generator_expression`.
- **`__str__` alone** no longer changes repr.
- **Read-only texts** for the `gi_`, `cr_` and `ag_` attributes.
- **`object.__init_subclass__` bound to a class** is one built-in method per class: `__self__` is the class, it is equal to itself, and its repr matches CPython. It is cached in a plain `PyClass.initSubclassFn` field.
  - An earlier version used a weak map whose value held its key, so it kept every class alive. The lead rejected that.

**Lines outside the owned methods (lead-approved):** `PyFunction.invokeStatic` and `invokeStaticTraced`; `PyFrameSupport` (`adoptFunctionNames`, `setSuspendableAttr`).

**Cases:** `default_reprs` and `generator_names` are new.

**Review:** one review and a delta review. Fixed:
- the genexpr line-1 regression;
- type-bound builtin reprs;
- generators ignoring renamed functions;
- the `__init_subclass__` repr after T12 merged;
- the weak-map leak.

**Gates:**
- K-min with `KMIN_COMPILER=1`: 0 failures (core 170, lmin 26).
- W-min: 19/19 cases pass, and `test_import_runtime` passes 7/7.
- The five T11 and T12 cases pass on three lanes.

**Open:** the T11 gaps in plan section 7: subclass method repr, `co_qualname` of a genexpr, `del gen.__name__`, the `ag_code` qualname, and comprehension frames.

### 2026-12-02 C1 ticket 13: user `__setattr__` and `__delattr__` hooks (c1 407e14f)

**What changed**
- **User hooks now run.** A user `__setattr__` or `__delattr__`, on an instance's class or on a metaclass, runs for every store and delete.
  - The hooks are read through an immutable `PyClass.HookSet`. It is checked against a global `HOOK_EPOCH`, so an ordinary store adds a field read, a volatile read and a compare.
  - Every write of a hook name to any class bumps the epoch, so the cache is rebuilt after it.
- **`object.__setattr__`, `type.__setattr__` and `super().__setattr__`** (and their delete forms) store directly through `setattrRaw` and the new `delattrRaw`, so a hook can call them without recursing.
- **pyRepr calls a callable `__repr__` that is not a function**, before DefaultRepr (`mock`'s `m.__repr__ = Mock(...)`). `__repr__ = None` raises `TypeError: 'NoneType' object is not callable`.
  - Texts for a non-string result: on 3.13 and 3.14, `__repr__ returned non-string (type X)`; on 3.15, `Q.__repr__() must return a str, not X`.

**Cases:** `attr_hooks_setattr_delattr` is new, and `unittest_mock_basic` is extended.

**Method sizes in bytes:**
- setattr: 96 → 92
- delattr: 937 → 88; `delattrRaw` (859) is new
- pyRepr: 284 → 345
- getattr: 7398, unchanged

**Review:** one review, verdict "merge as is". Two follow-ups were done:
- the `__repr__ = None` row;
- a comment in callAttrHook on Java-only methods.

**Gates at c036f4f, before the plan-only rebase:**
- K-min: core 170 PASS and lmin 26 PASS, with no method over 8000 bytes.
- W-min: 18/18 cases, and pytest passes 7/7.
- unittest_mock_basic plus 9 threading cases: 30/30 on three lanes.

**Open:** the gaps listed in plan section 7 from the T13 review:
- `object.__setattr__` on a class whose metaclass has a hook;
- `__class__` assignment;
- setattr on struct_time and stat_result;
- some texts;
- isinstance ignoring `__class__`.

### 2026-12-02 C1 ticket 14: `warnings.warn` stack levels skip native frames (c1 f014658)

**What changed**
- `WarningsModule.frameAt` skips frames owned by native code, through the new `PyFrameSupport.nativeOwner`. `globalsOf` now uses the same predicate. CPython has no frame for C code, so a stack level through `Context.run` or a thread target now lands on the same Python frame as in CPython, and `__warningregistry__` is created in that frame's module.
- **This takes effect on 3.13 only.** On 3.14 and 3.15, `warnings.py` uses the pure-Python `_py_warnings.warn`, because our `_warnings` has no `_warnings_context`. The Python warn walks `sys._getframe`, which still shows `<native>` frames.
  - The new case `warnings_native_frame` tests 3.13 and prints a fixed skip line on 3.14 and later.

**Review:** merge. The reviewer's nit, sharing the predicate with `globalsOf`, is applied.

**Gates, run on 22f5637 before the rebase onto 05ac4b7:**
- The case passes on three lanes, and `frame_globals_native` is unchanged.
- K-min matches the base.
- W-min: 15/15.
- Method sizes: frameAt is about 70 bytes and nativeOwner about 25.

**Open (plan section 7):**
- The 3.14/3.15 Python warn sees native frames.
- The Java warn ignores `source` and `skip_file_prefixes` and has no registry version.
- pyjvm's `partial` is a Python class, so it shows a frame that CPython's C `partial` does not.
- test_warnings fails at import (`_imp._override_frozen_modules_for_tests`).
- A stack level past the top of the stack uses module `"<string>"` with no registry; CPython uses `sys` and `sys.__warningregistry__`.

### 2026-12-02 C1 ticket 10: the default reduce protocol (c1 f5bdd18)

**What changed**
- **The new `ObjectReduce`** implements `object.__reduce_ex__`, `__reduce__` and `__getstate__` the way CPython's `typeobject.c` and `copyreg` do, for protocols 0-5. It covers:
  - `copyreg._reconstructor` at protocols 0 and 1, and `__newobj__`/`__newobj_ex__` from 2 up;
  - `__getnewargs__` and `__getnewargs_ex__`, looked up on the type only;
  - `__getstate__` with `__dict__` and `__slots__`;
  - the "cannot pickle 'X' object" refusals.
- **Measured tables** (scripts and raw outputs in `E:\pyjvm-work\c1\t10\`):
  - `COPYREG_BASES`, from `measure_static.py`: the static types where copyreg stops at protocols 0 and 1. It includes `builtins.lazy_import` on 3.15.
  - `OWNERS`, from `measure_owner.py` and `gen_owner_table.py`: for each hook, the class that owns it, used in error texts. It has 83 entries, and Linux and Windows agree on every lane.
- **Instances of staticmethod, classmethod and property subclasses** are refused at protocols 2-5, as in CPython.
- `__reduce__`, `__reduce_ex__` and `__getstate__` are visible on builtin types (`builtinHasMethod`; lead-approved line), as in 3.11+.

**Lines outside ObjectReduce (lead-approved):**
- `callBuiltinTypeMethod`: the reduce dispatch.
- `callFunction`: a keyword check inside `if(params==null)`.
- `instanceMiss` and `classMiss`: the hook check after the `__` prefix test.
- `OBJECT_SLOT_NAMES` gains `__getstate__`.
- `builtinHasMethod`: one line.

**Method sizes in bytes, base 05ac4b7 → patched:**
- getattr: 7398, unchanged
- callBuiltinTypeMethod: 3434 → 3374
- callFunction: 3235 → 3259
- builtinHasMethod: 900 → 888
- classMiss: 411 → 396
- instanceMiss: 62 → 89

**Case:** `pickle_default_reduce` is new.

**Review:** one review and four delta rounds. Fixed:
- natives pickling silently;
- refusals wrong in both directions, now from the measured set;
- bound hooks;
- an instance attribute shadowing `__getnewargs__`;
- the owner names in error texts;
- the bytearray argument text;
- the hot-path ordering;
- `lazy_import`;
- descriptor-subclass refusal.

**Gates at f5bdd18:**
- The case passes on three lanes and on Windows 3.15.
- K-min: core 170 PASS; against the base the only differences are added rows.
- W-min: 15/15.
- r2_c passes. r2_a shows only known gaps.

**Open (plan section 7):**
- The hook forms on builtin values, such as `(5).__reduce_ex__`.
- Plain property, staticmethod and classmethod objects have no `__reduce_ex__`, so protocols 0 and 1 print a PicklingError text.
- The epoll text.
- BoundCallable's hash, name and repr.
- pyjvm's zlib Compress/Decompress pickle at protocols 0 and 1.
- range, slice, enumerate and the other builtins that define their own `__reduce__` still reduce through object.

### 2026-12-02 C1 ticket 13b: dir() of the code type (found at checkpoint C-E)

**Why:** C-E's Linux run found that `code_object_flags`, which passed at C-C, now failed on all three lanes.
- Ticket 13 made user `__setattr__` hooks run, so mock's `NonCallableMock.__setattr__` now runs.
- With `spec_set=types.CodeType` that hook rejects names missing from `dir(CodeType)`. `AsyncMock.__init__` sets `code_mock.co_flags`, so `mock.patch.object(obj, "async_method")` failed.
- pyjvm's `dir()` of the code type listed no `co_*` names. Ticket 13's behaviour is correct; it exposed this older gap.

**What changed**
- The new `CodeTypeNames` holds CPython's `dir()` names for the code type, per lane (`co_branches` 3.14+, `co_lnotab` 3.13 and 3.14).
  - `co_code` is left out: it raises NotImplementedError, which `dis` relies on.
- `nativeDirNames` lists them for the type and for instances.
- `codeAttr`:
  - `co_lines`, `co_positions`, `co_branches`, `_varname_from_oparg`, `replace` and `__replace__` read as callables.
  - The bytecode-data names raise AttributeError, so `hasattr` is False and `inspect.getmembers(code)` and `mock.create_autospec(code)` work.
- `types.CodeType.replace` and `__replace__` take keywords (`builtinHasMethod`, plus one line in `builtinTypeKeywordCall`), so `copy.replace(code, co_flags=...)` works.

**Case:** `code_type_dir` is new.

**Review:** one review, then fixes for:
- hasattr raising NotImplementedError;
- `__replace__` that could not be read;
- generic type-level slots.

**Gates:**
- `code_type_dir`, `code_object_flags`, `unittest_mock_basic`, `traceback_basic` and `traceback_lines` pass on three Linux lanes.
- K-min: 0 FAIL.
- W-min: 16/16.
- Method sizes: nativeDirNames 1085, builtinHasMethod 920, codeAttr 659 and builtinTypeKeywordCall 399 bytes.

**Open (plan section 7):** `dir()` of FunctionType, MethodType and builtin functions lacks CPython's dunders. Type-level member descriptors of CodeType are also missing.

### 2026-12-02 C1 checkpoint C-E passed (c1 at 22c9653)

**What ran:** a full gate run (C-full) on Linux and Windows after waves D-E (tickets 10, 11, 12, 13, 13b and 14). Every step took the exclusive run lock and ran under its own timeout; nothing hung. The cases were compared one by one, by name, with the C1 baseline.

**First run:** the first Linux run, on b07e940, found one regression. `code_object_flags` failed on all three lanes.
- Ticket 13's (correct) `__setattr__` hooks made mock's `spec_set=types.CodeType` reject `co_flags`, because `dir(CodeType)` listed no `co_*` names.
- Ticket 13b fixed that gap, and the whole checkpoint was rerun on 22c9653.
- The first run's strict lane had silently reused cached results (C1-F8). For the rerun the cache was moved aside, so the strict lane ran fresh.

**Results on 22c9653:**
- **Linux:**
  - pytest: 243 passed, 3 skipped.
  - methodsize: 5691 methods, 0 over 8000 bytes.
  - Conformance: 446 / 432 / 423 passed on 3.15 / 3.14 / 3.13.
  - Strict lane: 808 PASS.
- **Windows:**
  - pytest: 138 passed, 111 skipped.
  - methodsize: 0 over 8000 bytes.
  - Conformance: 449 / 434 / 425 passed, 0 failed.

**Against the baseline:**
- No case that passed at the baseline fails or is missing; `compare.py` reports `problems: 0` on all six lane runs.
- The failing sets are exactly the baseline's.
- All 23 new C1 cases pass on three lanes on both systems.
- **Windows:** no baseline case changed result, and no `Windows*` file changed.

**Report:** `work/c1/checkpoint_ce.md`.
**Logs:** `E:\pyjvm-work\c1\ce\` (`linux2\`, `wlogs\`, and `linux\` for the first run).

**Next:** wave F (T15, T16, T17).

### 2026-12-02 C1 ticket 15: the immutable type flag (072e77d)

**What changed:**
- `PyClass.immutable` is a new flag, not inherited. `NativeTypes.immutable(cls)` sets it as the last step of building a type.
- It is applied to `_socket.socket` in `PosixSocketModule`. `socket.socket` and Python subclasses stay mutable.
- For a `sealed` or `immutable` class, `setattrRaw` and `delattr` raise CPython's `TypeError: cannot set 'N' attribute of immutable type 'M'` (`'_socket.socket'` for the socket type).
- A builtin type (`PyBuiltinType`) raises the same text with its bare name, instead of "attribute assignment on unsupported object".
- Delete uses the same "cannot set" text, as measured on 3.13-3.15.
- Ticket 13's metaclass hook still runs first.

**Tests:**
- New case `immutable_type_flag`. Its socket part prints `nt` on Windows.
- New pytest `test_socket_type_immutable`.
- Before the fix, the case failed on 3.15 with "attribute assignment on unsupported object: type".

**Review:** one fresh review found nothing blocking. The reviewer measured CPython independently and confirmed the gates.

**Gates:**
- K-min: core set 170 PASS, 0 FAIL; methodsize 0 over.
- S-min: only the baseline `socket_posix_names` failure.
- Socket pytests: 98 passed.
- W-min: 15/15.
- No `Windows*` file changed.

**Open:** plan section 7 now lists the gaps found:
- `dir(int)` lacks `bit_length`;
- the missing-attribute delete text on a class;
- `object.__setattr__(int, ...)` text;
- non-str names leak a ClassCastException;
- the name is not formatted with repr;
- more native types could take the flag.

### 2026-12-02 C1 ticket 17: method-wrapper, wrapper-descriptor and method-descriptor types (e755446)

**What changed:**
- `tools/gen_slot_names.py` asks CPython which names of 48 builtin types are slot-backed and writes `SlotNames.java` (1634 names).
  - It checks that 3.13.18, 3.14.10 and 3.15.2 agree.
  - It is reproducible: `--check`, and the same sha256 on Linux and Windows.
- `typeName` of a bound builtin method is now CPython's type:
  - bound to a value: `method-wrapper`, or `builtin_function_or_method` for other methods;
  - bound to a type: `wrapper_descriptor`, or `method_descriptor` for other methods (`builtin_function_or_method` for `__new__` and class methods).
  - Table lookups happen only for BuiltinBoundMethod values.
- `x.__call__` of a function, method, builtin or class is a BuiltinBoundMethod.
- Bound builtin methods have `__self__`, `__name__`, `__qualname__`, `__objclass__` and `__reduce__`. So pickle of `[1].append`, `list.append`, `int.__add__` and `f.__call__` works, and so does `functools.wraps` of them.
- `type(g).__next__`, `send`, `throw` and `close` exist for generators, coroutines and async generators.
- Reprs follow CPython: `<method-wrapper ...>`, `<slot wrapper ...>`, `<method ... objects>` and `<built-in method ...>`.
- `BuiltinBoundMethod` eq is now `self` identity plus the name, and the hash matches. Before, `f.__call__` was equal to itself but hashed differently, and methods of two equal lists compared equal.
- `str.maketrans.__self__` is None. `type(g).send(g, value=None)` gives `generator.send() takes no keyword arguments`.
- Lines outside the listed ones, which the review accepted:
  - `DefaultRepr.builtinMethod`;
  - the first line of callFunction's BuiltinBoundMethod branch;
  - callFunction's keyword-error line;
  - the last line of `callBuiltinTypeMethod`;
  - one `callMethod` dispatch line.

**Case:** `method_wrapper_types`. Before the fix: `type(g).__next__` raised AttributeError, and `g.__next__` was `builtin_function_or_method`.

**Review:**
- First review: merge, with a nit that hash and eq disagreed. The lead had it fixed before merging.
- Delta re-review: merge.

**Gates:**
- K-min: core 170 PASS, 0 FAIL; methodsize 0 over 8000 (getattrRaw 7430).
- W-min: 15/15.
- `default_reprs`, `pickle_*`, `unittest_mock_basic` and `callable_dunder_call` pass.

**Open:** plan section 7 now lists the gaps found:
- `isinstance(x, types.MethodWrapperType)` is False, so `inspect.is*` stays False;
- subclass dunders are bound to the payload (`L().append.__self__`);
- `getattr(1,'__add__')`, `[].__len__()` and `None.__repr__` are missing;
- generators cannot be reduced.

### 2026-12-02 C1 ticket 16: user `__getattribute__` hooks (22f1a76)

**What changed:**
- A user `__getattribute__`, on a class or on a metaclass, now runs for every explicit attribute read and method call (`obj.x`, `obj.m(...)`, `getattr`, `hasattr`).
  - The check reuses ticket 13's `HookSet`. A class without the hook pays a field read, the volatile `HOOK_EPOCH` and a compare.
  - `__getattr__` follows an AttributeError from the hook. Other errors propagate, including through `hasattr`.
- `object`/`type`/`T.__getattribute__` give the generic lookup without `__getattr__`; 3.13 checks the type of self.
  - The builtin `T.__getattribute__` was needed because mock's `_Call` calls `tuple.__getattribute__`. Without it, the hook sent `unittest_mock_basic` into a RecursionError on every lane.
- `getattr` is now a 92-byte wrapper over `getattrRaw`, the old body, now 7089 bytes.
  - The PyInstance branch became `instanceGetattr(.., fallback)`, shared with `object.__getattribute__`.
  - The hook check sits in `callMethod0..4` and `callMethodDynamic`, the compiler's explicit entry points.
- Implicit special-method lookups bypass the hook, as in CPython: `len`, operators, `repr`, `round`, `format`, `dir`, `with`, `for`, `async for`, `await`, descriptors and instantiation.
  - `async with` used to call the hook, because it was lowered to synthetic attribute calls.
  - `compiler.py` now emits `__py_special_internal`, compiled to `callSpecial0`/`callSpecial3`.

**Case:** `attr_hook_getattribute`. Before the fix: `AttributeError: 'D' object has no attribute 'magic'`.

**Review:**
- First review: fix first, for `async with` (and the copied branch).
- Delta re-review: merge. It probed about 30 implicit operations, recursion and hook semantics against CPython 3.13/3.15.

**Gates:**
- K-min with the compiler pytests: core 170 PASS, 0 FAIL.
- Full 3.15 suite: the failing set equals the baseline.
- `async*` cases and the new cases pass on three lanes.
- W-min: 17/17.
- methodsize: 0 over 8000.

**Open:** plan section 7 now lists the gaps found:
- special lookups read the instance `__dict__`;
- `async with` error texts and `tb=None`;
- reduce/getstate, `dir()` and `isinstance` do not read through the hook;
- `tuple.__dict__` lacks the methods;
- `[0,1][x]` with `__index__` fails.

### 2026-12-02 C1 ticket 19: writable class `__name__` and `__qualname__` (e54b09b)

**What changed:**
- `C.__name__ = ...` and `C.__qualname__ = ...` now take effect. Before, they were accepted and ignored, and an int was accepted.
  - A str or str subclass is required, otherwise `TypeError: can only assign string to M.__name__, not 'int'`.
  - A NUL in `__name__` raises ValueError.
  - Deleting either name gives the lane's text: "immutable type" on 3.13 and 3.14, "type" on 3.15.
  - Builtin, sealed and immutable types refuse with ticket 15's text. A metaclass `__setattr__` (ticket 13) runs first.
- `PyClass.name` is now the mutable display name. The new `final excKey` holds the creation name and keys everything name-based:
  - the exception tables (`classAddBase`);
  - `exceptionMatchesValue`;
  - `ExceptionGroupSupport`;
  - copyreg stops;
  - weakref;
  - AST spec lookups and node dispatch.

  So a rename never changes what an `except` catches. All 104 reads of `cls.name` were sorted: 35 key, 69 display (`E:\pyjvm-work\c1\t19\name_reads.md`).
- `PyClass.toString`, the class repr and the default instance repr use `__module__` and `__qualname__`. The uncaught traceback header honours an assigned `__module__`.

**Case:** `class_rename`.

**Review:** one review, verdict merge. The reviewer re-audited key vs display and ran about 100 probe rows on three lanes against CPython, covering rename-away and rename-to for `StopIteration`, `SystemExit`, `GeneratorExit`, `KeyError` and `KeyboardInterrupt`, `except*`, AST and reprs. No key read is left on the mutable name.

**Gates:**
- `class_rename` passes on three lanes and on Windows.
- K-min: core 170 PASS; methodsize 0 over 8000.
- W-min: 15/15.
- Full 3.15 suite: 453 of 456 pass; the failing set equals the baseline.

**Open:** plan section 7 now lists the gaps found:
- native classes (`deque`, `OrderedDict`, `array`, `_thread.lock`) accept a rename; they need ticket 15's flag;
- exact-name checks keyed on the creation name (unchanged from before);
- small display differences (builtins module, `__module__=None`, surrogates, `object.__setattr__`).

**Next:** wave H, ticket 18 alone (CPython reruns, docs, final C-full).

### 2026-12-02 C1 ticket 18: reruns and docs

Reran N3's network modules on Linux 3.15 at d45f12d. Match counts rose in 12 of 16 rows, and the 138 tests that still differ are all labelled.

Four U3 shortfalls:
- `co_flags` 15 to 14 (`test_default_exc_handler_coro`; needs `Future.__del__` on GC);
- `__bytes__` 7 to 6 (`test_unclosed_resource_warnings`; GC timing);
- coroutine names 2 to 1 (`test_coroutine_like_object_debug_formatting`);
- function repr 1 to 0 (`test_handle_repr`).

The last two are labelled "C1 ticket 11 incomplete: instance `__qualname__`". Details: `work/c1/cpython_reruns.md`.

`JVM_BACKEND.md` has a new "Core semantics (C1)" section and an updated Known gaps list (probe of 106 rows on 3.15).
`STDLIB_STATUS.md` and the manifest were regenerated; only `urllib.parse` changed (to smoke).

**Review:** one round sent back (the docs relabelled the four shortfalls instead of naming them); fixed with the "U3 expectations vs result" section, checked by the lead.

**Next:** the final C-full (Linux running, then Windows) and the C1 closing report.

### 2026-12-02 C1 final C-full (d45f12d): passes with one open item

Report: `work/c1/checkpoint_final.md`.

**Linux:**
- pytest: 244 passed, 3 skipped.
- methodsize: 5718 methods, 0 over 8000.
- Conformance 3.15 / 3.14 / 3.13: 450 / 436 / 426 passed.
- Strict lane: ran fresh, 808 PASS.

**Windows:**
- pytest: 138 passed, 112 skipped.
- methodsize: 5718 methods, 0 over 8000.
- Conformance 3.15 / 3.14 / 3.13: 453 / 438 / 428 passed.

All 27 new C1 cases pass on every lane on both systems. No `Windows*` file changed in C1.

**Open:** `threading_imports` failed on 3.13 on both systems, with `KeyError('')` in one of 8 threads that import at once.
- It is an older race: the committed `work/n0/logs/linux/conf313.log` has the same failure, as do N0 runs `7128aa1` and `f9f2de8`.
- It passed 10 of 10 reruns alone, and at the baseline, C-C and C-E.
- C1 may have made it more likely. It needs its own ticket (plan section 7).

Apart from that case, the failing sets equal the baseline's.

**C1 status:** tickets 1-20 (with 13b) merged on `c1`. Nothing is pushed. The local `main` was not updated after PR 43.

**Next:** the owner decides on pushing `c1` and on the race ticket. Then the N5 remainder (iso2022), then N6 (sqlite3, ctypes, curses).

### 2026-12-02 c1 pushed; N5 started (plan, tickets 0 and 1)

- Owner: "Push c1 and then do n5". `c1` is pushed to origin at `20abda7`, as a new branch. No PR was opened and `main` was not updated.
- N5 branch `n5` was cut from `c1`. The plan is `work/n5_plan.md` (Fable; tickets 0-8; waves A-E).
- The owner questions (plan section 8) are answered with the planner's assumptions and queued for the owner:
  - Q1: shipped-codec fixes are in scope.
  - Q2: one generated `iso2022.bin`.
  - Q3: sweep pytest split.
  - Q4: CPython tests on 3.15 only.
- Slots: worktrees `E:\pyjvm-work\wt-n5-A/B` and WSL clones `~/pyjvm-n5-A/B`. Scripts: `E:\pyjvm-work\n5\mkslots.sh` and `refresh_one.sh`.

**Ticket 0** (evidence and baseline, no runtime change):
- Added `work/n5/measure/`: probes, outputs, and CPython's cjkcodecs C sources from `5b28ebd`, with a PSF README.
- Added `work/n5/baseline.md` and `work/n5/baseline/`.
- Today all 7 iso2022 names raise `LookupError` at every step: 28 of 28 rows, on both OSes and all three lanes.
- CPython tests on Linux 3.15, through the guard, pyJVM match counts:
  - iso2022: 1 of 95.
  - multibytecodec: 23 of 36.
  - jp 126/133, cn 72/76, kr 54/57, hk 18/19, tw 18/19.
  - codecs: 212 of 288.
- `codecs_cjk_basic` passes from the slot trees on 3 lanes on both OSes.
- Lead check only; no Opus review, since there is no code.

**Ticket 1** (spike, scratch only; report `work/n5/spike.md`):
- Linux equals Windows on CPython.
- A second 3.13-only lane difference: `big5hkscs` truncates the pair follower like the four JIS X 0213 codecs. Lead decision: it is added to ticket 5.
- pyJVM differs from CPython on 19 of 94 existing-codec rows on 3.14 and 3.15, and on 39 on 3.13. This confirms F2-F6, with F4 on the decoder only.
- The CPython half of the sweep takes about 7 s per codec domain.
- Findings are in plan section 7. They include the corrected `test_multibytecodec` target (34 ok, 2 skipped) and the `del e.errors` gap, which is added to ticket 6.

**Next:** ticket 2 (generator and `iso2022.bin`) in slot A, then ticket 3 (engine, opus).

### 2026-12-02 N5 ticket 2: iso2022 table generator

**What changed:**
- `tools/cjk_gen.py --iso2022 OUTDIR` probes CPython's iso2022 codecs. It checks the typed plan 3.2 configuration against them with assertions, and refuses to write into the shipped `cjk` dir.
- `cjk_tables.parse_iso2022` reads the new table.
- New `cjk/iso2022.bin`, 270018 bytes, contains:
  - 10 grids;
  - 25 pairs;
  - encode maps: jp 6881, jp_1 12947, jp_2 18600, jp_2004 11207, jp_3 11197, jp_ext 13010, kr 8226.
- Designation records carry a fifth field, `pair_only`.
- No existing `.bin` changed.

**Checks:**
- The decompressed stream is identical on Windows and WSL on 3.13, 3.14 and 3.15 (SHA-256 063347bd...521b).
- The generator's existing mode is unchanged (euc_jp, gb2312 and euc_kr regenerate equal).

**Review:** fresh Opus, verdict merge. The reviewer:
- regenerated on 3.13 and 3.15;
- spot-checked 11,467 cells and entries against CPython, with 0 mismatches;
- broke four more configurations and saw each assert fire;
- confirmed the jp_3 U+9B1D quirk (it encodes to plane 2 `7d3b`, which decodes to U+9B1C);
- confirmed the width-1 domain from 0x20.

**Open:**
- Ticket 5 must derive a pair body's code from the pair-only grid for the 3.13 `(body, 0)` case (plan section 7).
- Nit: the generator's guard uses `assert`.

### 2026-12-02 N5 ticket 3: iso2022 engine, iso2022_kr and iso2022_jp

**What changed:**
- New `CjkIso2022.java`, a line-by-line port of `_codecs_iso2022.c` with tables from `iso2022.bin`. It enables `iso2022_kr` and `iso2022_jp`; the other five names still raise `LookupError`.
- The plan 1.4 API in `CjkCodec`/`CjkModule`:
  - init, decreset and encreset;
  - FLUSH and RESET flags;
  - INTERNAL becomes `RuntimeError` before any handler runs;
  - a `[state, tail]` cell, written back in a `finally`.
- F3 is fixed: a handler's `str` is encoded without a reset (hz now equals CPython).
- `cjk_check` gained the inputs-file protocol (modes d/r/n/e/q/f).

**Checks:**
- Sweeps are zero-diff for kr and jp (about 9.1M lines each, 14-23 s) on 3.13/3.14/3.15 on Windows and WSL.
- The 17 older codecs are zero-diff on Windows 3.15 and on WSL 3.13/3.14/3.15.
- All 165 probe1 jp/kr rows equal CPython on WSL on the three lanes.
- N5-min green (methodsize 5761, 0 over 8000) and W-min green (15/15).

**Review:** fresh Opus, verdict merge.
- It read the C beside the Java: escape order, `ESC ( B`/`SI` order, scan limit 16, too-few vs illegal, G1 kept across reset.
- It reran the kr/jp sweeps and three older codecs on Windows 3.13/3.15.
- Its own 32-row probe: 31 rows equal. The one difference, pending-buffer overflow, is F6 (ticket 6).

**Process slip:** the implementer's first Windows sweeps ran without a run-lock slot.

**Open:**
- G2/`ESC N` (ticket 4).
- Pair encode and `pairTrunc16` use (ticket 5).
- F4, F5 and F6 plus the reviewer's handler and write-back rows for the cases (ticket 6).

### 2026-12-02 N5 ticket 4: iso2022_jp_1, iso2022_jp_2, iso2022_jp_ext

**What changed:**
- `CjkIso2022.processG2` ports `iso2022processg2`. ASCII, ISO 8859-1 and ISO 8859-7 are computed by formula; any other G2 charset returns INTERNAL, which raises `RuntimeError` under every handler.
- `jp_1`, `jp_2` and `jp_ext` are enabled. jp_2004 and jp_3 still raise `LookupError`.
- `cjk_check.py` gains the G2 domain.

**Checks:**
- Sweeps are zero-diff for jp_1, jp_2, jp_ext, jp and kr on 3.13, 3.14 and 3.15, on both OSes, 14-37 s each. Every JVM run held a run-lock slot.
- A probe of 1190 rows per lane differs only on ticket 6 rows (F5/F6) and `namereplace`.
- N5-min and W-min green.

**Review:** fresh Opus, verdict merge.
- `processG2` is line for line with the C, including the long masks.
- The reviewer reran the jp_2 and jp_ext sweeps on Windows 3.13 and 3.15.
- It counted the G2 domain: 329,226 single-shift inputs.
- Its own G2 edge rows match, including all 256 ISO 8859-7 bytes. One differs: pending after the internal error, which is F4. It was sent to ticket 6.

**Outside N5, new owner item:** `namereplace` names come from Java's `Character.getName` (`CodecErrors.java:178-181`), so they differ from CPython:
- Hangul syllables and CJK ideographs get Java's names;
- surrogates and private-use characters get names where CPython falls back to `\uXXXX`;
- unassigned code points re-raise.

This affects every codec. pyJVM also has no `unicodedata` module.

### 2026-12-02 N5 ticket 6: _multibytecodec object layer

**What changed:**
- `_multibytecodec.py` is rewritten after `multibytecodec.c`:
  - incremental encoder/decoder state and the pending rules (F4, including the internal-error path; F5; F6 overflow);
  - getstate/setstate checks;
  - reset through `decreset`/`encreset`;
  - StreamReader and StreamWriter;
  - the `errors` getset;
  - tp_new setup.
- New cases `codecs_iso2022_basic`, `codecs_iso2022_incremental` and `codecs_iso2022_stream`. `codecs_cjk_basic` gains hz/euc_jp after-exception rows and writer-reset rows.
- Lead fixes at merge (reviewer nits): argument-count error before the keyword check; a wrong-type `errors` passed by keyword is reported as `argument 1`; assigning `stream` raises `readonly attribute`.

**Checks:**
- Cases PASS on the 3 Linux lanes and on Windows 3.15. The jp_2004/jp_3 sections wait for ticket 5.
- Sweeps 19/19 on both OSes.
- CPython tests on Linux 3.15: 0 ids worse; 59 iso2022/multibytecodec ids and 16 `del_segfault` ids fixed.
- N5-min and W-min green.

**Review:** fresh Opus, verdict merge.
- Every rule traced to its `multibytecodec.c` lines.
- It reran the cases (filtered to exclude jp_2004/jp_3) on Windows 3.15 and WSL 3.13.
- `existing_check` on 3.13 differs on exactly 20 rows, all F2 (the pair-follower rule, ticket 5). That matches ticket 1; the implementer's "25" was a miscount.
- Of its 52 edge rows, 46 matched. Three were the nits above, now fixed and rerun on Windows 3.15.

**Open:**
- A handler that rewinds on the final incomplete error: C stops and keeps the rest as pending (`decode(ESC $, True)` gives `'?'`, pending `24`), while pyJVM keeps decoding (`'?$'`). The same happens for euc_jp and StreamReader. The fix is a non-looping final pass in CjkModule (Java). It is in N5 scope, so it goes to a follow-up ticket before ticket 8.
- Outside N5 (io): `TextIOWrapper` over iso2022_kr, `tell()`. CPython raises `OverflowError` (the decoder state is above 2**32); pyJVM returns a position.
- Not tested: the `getcodec()` no-arguments message; `namereplace` rows (see ticket 4).

### 2026-12-02 N5 ticket 5: iso2022_jp_2004, iso2022_jp_3, pair characters

**What changed:**
- `iso2022_jp_2004` and `iso2022_jp_3` are enabled; all seven iso2022 codecs now work.
- Pair path in `CjkIso2022`:
  - a body at the end of non-final input stays pending;
  - the follower rule is applied after the NUL test: on 3.13 `pairTrunc16` truncates the follower to 16 bits; on 3.14+ a follower above U+FFFF never matches;
  - on 3.13 a follower that truncates to 0 encodes the body alone through the pairs-only designation and consumes both characters, with the body's code taken from the pairs-only grid's inverse.
- The same rule is in `Stateless.enc` for euc_jisx0213, euc_jis_2004, shift_jisx0213, shift_jis_2004 and big5hkscs. big5hkscs has no body-alone fallback, as in `_codecs_hk.c`.
- `CjkCheck --trunc16` now reaches the stateless sweeps (it was ignored there). Followers above U+FFFF and the iso pair domain are added.

**Checks:**
- Sweeps are zero-diff for 12 codecs on 3 lanes on both OSes. CPython itself encodes 84 rows differently on 3.13 than on 3.15; pyJVM matches each lane.
- The 20 F2 rows on 3.13 now equal CPython, so `existing_check` passes on 3.13 and 3.15.
- N5-min and W-min green.

**Review:** fresh Opus, verdict merge.
- The pair path is traced against `_codecs_iso2022.c:805-818`, `_codecs_jp.c:183-198`/`604-619`, `_codecs_hk.c:65` and `cjkcodecs.h:413` on each lane.
- On the tree rebased onto ticket 6, it reran the four CJK cases unfiltered (the jp_2004/jp_3 sections ran under pyJVM for the first time): PASS on Windows 3.15 and WSL 3.13 and 3.15. Windows 3.13 sweeps for jp_2004, euc_jis_2004 and big5hkscs OK.
- Its 151 edge rows equal CPython on 3.13 and 3.15.
- The "split body+bad" encoder-state row was the old object layer (F4) and is fixed by ticket 6: the state is 0x42c28b81e303, as in CPython.

**Nits, not fixed:**
- `CjkCodec.java:375` compares the codec name per character.
- `bodyCode` would silently drop a body missing from the pairs-only grid; today every body is found.
- The stateless pair sweep has no NUL/D800 followers and no f/q modes; `existing_check` and the edge rows cover them.

**To check in N5-full:** the reviewer's WSL case runs took 1-2 s after the first build. It did not confirm that pyJVM itself ran there.

### 2026-12-02 N5 ticket 7: sweep pytest and CPython's tests

**What changed:**
- New `tests/test_cjk_sweep.py`:
  - by default it checks that `iso2022.bin` parses with ticket 2's counts;
  - with `PYJVM_CJK_FULL=1` (marker `cjksweep`) it runs 25 sweeps, each with an 1800 s timeout and a scratch work dir.
- `pyproject.toml` gains the `cjksweep` marker.
- New `work/n5/cpython_tests.md`.

**Checks:**
- With FULL=1, pytest passes 25/25 on Windows 3.15/3.14/3.13 (332/363/344 s) and Linux 3.15/3.14/3.13 (243/244/243 s).
- CPython tests (Linux 3.15, guard), matching ids before → after:
  - `test_codecencodings_iso2022`: 1 → 95 of 95 (94 ok, 1 skipped);
  - `test_multibytecodec`: 23 → 36 of 36 (34 ok, 2 skipped);
  - jp 126 → 133, cn 72 → 76, kr 54 → 57, hk 18 → 19, tw 18 → 19 (all ids);
  - `test_codecs` unchanged at 212 of 288 (76 differences outside N5).
- No id is worse than ticket 0's baseline.

**Review:** fresh Opus, verdict merge.
- It recomputed the counts from the TSVs and they agree.
- Default run: 1 passed, 24 skipped on Windows 3.15 and WSL 3.13.
- FULL=1 for 3 codecs on Windows 3.13: 45 s.
- It reran `test_codecencodings_iso2022` on WSL 3.15: 95 match.
- The repo tree is clean afterwards.

**Lead fixes:** the docstring's timing source is corrected; a comment notes that a timed-out sweep can leave its java child running.

**Default pytest totals:** +1 passed and +24 skipped.

### 2026-12-02 N5 ticket 6b: final incomplete-input error handled once

**What changed:**
- `CjkModule.decode` takes a mode: 0 for non-final, 1 for final stateful, 2 for one-shot.
- In mode 1, the final "too few" error is handled once and whatever a rewinding handler leaves unread stays pending. This matches `multibytecodec.c` `decoder_feed_buffer` (:911-930), `mbidecoder_decode` (:1217-1230) and `_iread` (:1514-1525).
- One-shot decode keeps looping, as `MultibyteCodec_decode` (:700-712) does.
- Encoders are unchanged: every encoder TOOFEW in the C sources is behind `!FLUSH`.
- Rewind rows are added to `codecs_iso2022_incremental`, `codecs_iso2022_stream` and `codecs_cjk_basic`.

**Checks:**
- The ticket 6 reviewer's rows e10, e10b, e10c and e10d now equal CPython on Windows 3.15 and WSL 3.13/3.14/3.15.
- The CJK cases PASS.
- Sweeps for 5 codecs are zero-diff.
- N5-min and W-min green.

**Review:** fresh Opus, verdict merge.
- Each mode is traced to the C, including a handler that returns past the end (`IndexError`, original pending restored) and the >8-byte overflow.
- On the rebased tree it reran the four CJK cases unfiltered (jp_2004/jp_3 included), with fresh caches and the JVM confirmed running: PASS on Windows 3.15 and WSL 3.13/3.15.
- Its 87 edge rows pass on WSL 3.13/3.15 and Windows 3.15.

**Nits:** plan 1.4 is updated for the mode argument. Not changed: `CjkModule.decode` treats any mode other than 0 or 1 as 2.

**Seen in passing, owner list:** a lambda nested inside a lambda cannot close over the outer lambda's parameter. `lambda b: (lambda d: d + b)` fails to compile with "Name 'b' referenced before assignment" (repro `E:\pyjvm-work\n5\t6br\lam.py`). This is the known nested-lambda item.

### 2026-12-03 N5 ticket 8: documentation and final gates (N5 complete, not pushed)

**What changed:**
- `JVM_BACKEND.md` has a new "CJK codecs (N5)" section: the 24 codecs and their layers, `iso2022.bin` and its generator, the 3.13 `pairTrunc16` rule, the decode mode argument, and the known gaps.
- `STDLIB_STATUS.md` and the manifest were regenerated in WSL with full runs. Only the 7 `encodings.iso2022_*` rows changed (14 lane entries, `runtime-error` to `smoke`), plus their effect on the summary.
- New `work/n5/checkpoint_final.md`.

**N5-full on n5 db89808** (cold caches, exclusive lock, one step at a time; compare `problems: 0` on all six lane runs):
- Linux: pytest 245 passed / 27 skipped; 3.15 453/3/3; 3.14 439/2/18; 3.13 430/2/27; strict 808 PASS.
- Windows: pytest 139 passed / 136 skipped; 3.15 456/0/3; 3.14 441/0/18; 3.13 432/0/27.
- Methodsize 5763, 0 over 8000.
- Against the C1 final:
  - the three iso2022 cases pass in every lane run (+3 each);
  - pytest is +1 passed and +24 skipped;
  - the `threading_imports` race did not occur this time (it is not fixed);
  - nothing regressed.
- Several lanes ran 1.4-3.0x slower than C1's, most likely because of the cold caches.

**Review:** fresh Opus.
- It recomputed every number from the raw logs and checked the tree, the cold caches, the status regeneration and `JVM_BACKEND.md` against the code.
- Its verdict was "fix first" for three wrong statements in the checkpoint (step times, line endings, row count). The lead fixed them, along with two doc nits.

**N5 summary:** all seven iso2022 codecs work, and the 17 older CJK codecs changed behaviour to match CPython: F2 pair follower on 3.13, F3-F6 object-layer rules, `del errors`, and rewind on final input (6b). CPython tests on Linux 3.15: iso2022 95/95, multibytecodec 36/36, and every id in the other CJK modules matches CPython. Commits run from b1cad4a (plan) to this entry, on local branch `n5`. **Nothing pushed.**

**Not done / owner items:**
- N5 questions Q1-Q4 were answered with the planner's assumptions (plan section 8) and await the owner.
- The 3.13 `threading_imports` race.
- Outside N5:
  - `namereplace` names come from Java `Character.getName`, and there is no `unicodedata` module;
  - `TextIOWrapper.tell()` on iso2022_kr should raise `OverflowError`;
  - the nested-lambda closure bug.
- Not tested:
  - U5 (forged `setstate`);
  - CPython's tests on 3.13, 3.14 and Windows;
  - `test_codecmaps_*`, which needs the network.
- A pytest sweep timeout can leave a java child running.
- Old conformance caches were moved aside as `*.pre-t8` and can be removed.
- `pytest-timeout` is missing in `.venv313` and in Windows `.venv315`.
- Next in the queue: N6 (sqlite3, ctypes, curses).

### 2026-12-03 n5 pushed; N5 owner answers; N6 starts

- The owner approved the push: `n5` (c802650) was pushed to origin. No PR was opened and `main` was not updated.
- The owner's answers to N5 Q1-Q4 (plan section 8) match what was built, so nothing changes:
  - Q1: the fixes to the 17 older codecs stay in N5.
  - Q2: the generated `iso2022.bin` stays.
  - Q3: all 25 sweeps stay opt-in (`PYJVM_CJK_FULL=1`).
  - Q4: CPython's tests on Linux 3.15 only are enough.
- N6 starts on local branch `n6`, cut from `n5`. Order: `_sqlite3`, then `_curses`, then `_ctypes`, which needs the R2-01 loader.

### 2026-12-03 N6 sqlite3 ticket 0: evidence, slots, baseline (no runtime change)

**What changed:**
- The plan is `work/n6_sqlite3_plan.md` (dc60761) and holds the owner's answers. SQLite 3.53.1 was downloaded once with the owner's approval and verified by `SQLITE_SOURCE_ID`, which equals CPython's `sqlite_source_id()`. The archive is in `E:\pyjvm-work\n6\sqlite_dl\`.
- `work/n6/sqlite3/measure/` holds:
  - the planner's evidence;
  - CPython `_sqlite` sources for 3.13.18, 3.14.10 and 3.15.2 (PSF; `test_licenses` passes);
  - `probe1` split into `probe_A`..`probe_J`, which reproduce it on all six lanes (`verify_sections.py`: 0 differences);
  - the six-lane outputs in `ref/`.
- `baseline.md`:
  - `_sqlite3`, `sqlite3` and `dbm.sqlite3` raise `ModuleNotFoundError` today;
  - the 11 CPython test modules give skipped-module on pyJVM;
  - `test_dbm` runs 21 of 55 (17 sqlite3 and 17 ndbm tests are missing);
  - `_sqlite3` is a builtin on Linux CPython but not on Windows (pyJVM will report it builtin on both);
  - no gate script scrubs `PYJVM_*`.
- Slot scripts and `brief_common.md` are in `E:\pyjvm-work\n6\`. The N5 slot directories are reused under their names.

**Review:** fresh Opus, verdict "fix first", for two items the lead fixed:
- the `test_dbm` counts in `baseline.md`;
- `refresh_one.sh` now verifies the ref before discarding anything in the slot (tested with a bad ref: exit 2, slot unchanged).

**Nits, not fixed:**
- the CPython-test outer timeout is 2400 s, not the plan's 3700 s;
- the `thread con.enter` probe row prints a raw address;
- the `ResourceWarning unclosed` row's warning text is not compared by `verify_sections.py`.

### 2026-12-03 N6 sqlite3 ticket 1: spike, and the plan amended from it

**What changed:**
- `work/n6/sqlite3/spike.md` (ce2764d) answers a-i on the 3.15 lane of both OSes; no stop condition fired and no `hs_err*` file appeared. Raw outputs are in `E:\pyjvm-work\n6\sqlite\t1\`.
- Two findings changed the design (planner, `work/n6_sqlite3_plan.md`):
  - 1.6: with `PRAGMA threads=N`, about 82% of collation calls come from SQLite's own worker threads. Python collations now run on any thread. `DbState.pending` is an `AtomicReference` (the first exception wins and is re-raised on the stepping thread), `callbackDepth` is atomic, and no stub takes the connection lock. New U14: CPython probably drops worker-thread exceptions; ticket 7 measures it.
  - 1.8: a native `__del__` works, but connections in reference cycles are delivered late. Every finalization check now polls (`gc.collect()` plus 50 ms, bound 10 s).
- Smaller items:
  - ticket 2 gains `Sqlite3Args.java` for argument texts `NativeArgs.parse` does not produce;
  - ticket 4 gets the type-rule workarounds (`PyManagedProperty`, a Java `__setattr__`, a variadic `Cursor.__init__`);
  - tickets 7 and 10 gain worker-thread tests and review items.
- The lead rewrote 1.2 and the tickets 2, 3 and 12 text to the owner's Q2 answer: no automatic system fallback. `PYJVM_SQLITE3=system` selects the system library, `REQUIRE=vendored` refuses any override, and with no vendored file the import fails with a message naming the switch.

### 2026-12-03 N6 sqlite3 ticket 3: vendored SQLite build

**What changed:**
- `third_party/sqlite/` holds the SQLite 3.53.1 amalgamation, unmodified (`sqlite3.c`, `sqlite3.h`), plus `VERSION`, `README` and `.gitattributes`. `.gitattributes` sets `* -text`, so a Windows checkout keeps the files byte-exact. The archive hashes and the source ID were verified.
- New `tools/vendor_sqlite.py` builds `pyjvm_sqlite3.dll` / `libpyjvm_sqlite3.so` into `~/.cache/pyjvm-native` (`PYJVM_NATIVE_CACHE` overrides). A build takes about 6 s with MSVC on Windows and 17 s with gcc in WSL, and the library is about 1.6 MB.
- `build_runtime` copies the library to `native/<os>-x86_64`. When there is no source or no compiler, or the build or copy fails, it prints one notice line and goes on. A failed build is not retried in the same process, and build scratch directories older than a day are removed.
- `selfhost.build_key` now covers `VERSION`, the option list and the library state (`built:`, `unavailable:` or `failed: <cache dir>`). So a runtime built without the library is never reused under the good key, and installing a compiler later changes the key.
- `THIRD_PARTY_LICENSES` has a new section 3 for SQLite.
- New test `tests/test_sqlite3_vendor.py`: 17 passed and 1 skipped on Windows (the Linux-only `nm` check), 18 passed in WSL.

**Checks:**
- Linux exports only `sqlite3_*` symbols.
- `compile_options` and `getlimit` (checked with ctypes) equal the 3.15 references, except `COMPILER` and, on Linux only, `OMIT_AUTOINIT`. The lead accepted the `OMIT_AUTOINIT` difference: plan 1.2 lists that option for both OSes.
- K-min and W-min pass with `REQUIRE=vendored`. They ran on the diff before the last two review fixes, which only change the build key and one test.

**Review:** fresh Opus, two fix rounds.
- Round 1: a failed library copy raised out of `build_runtime`; a failed compile was retried on every call; a library-less runtime was cached under the good key.
- Round 2: a per-call failure key made every process rebuild the runtime; a test compiled into the user's cache.
- Verdict: merge.

**Pending until T2 merges:** the trace line `vendored 3.53.1`, `compile_options` and `getlimit` through pyJVM, the hidden-source `ImportError` and the `PYJVM_SQLITE3=system` variant, and `sqlite3_module_surface` with the vendored library.

**Rule slip:** the implementer edited two scratch gate scripts with `sed -i` through Bash. No repo file was written that way.

### 2026-12-03 N6 sqlite3 ticket 2: loader and module foundation

**What changed:**
- `_sqlite3` is registered.
- `Sqlite3Native` looks the library up as plan 1.2 says (the owner's Q2 answer): the vendored library, else `ImportError`. The system library loads only with `PYJVM_SQLITE3=system`; on Windows that means `System32\winsqlite3.dll` by full path. `REQUIRE=vendored` refuses any override. It also checks the version floor and serialized mode, prints a trace line, and loads in a synchronized `load()`, so a failed import can be retried.
- `Sqlite3Consts` is generated by `tools/gen_sqlite_consts.py`. The output is identical on all six lane runs.
- `Sqlite3Module` holds the exceptions, `adapt` and its registries, `complete_statement` and the lane items. It is a single cached module (documented difference).
- `Sqlite3Args` gives CPython's argument texts, including the "Did you mean" suggestions (a port of `suggestions.c`).
- Four audit event names.
- New case `sqlite3_module_surface` and new `tests/test_sqlite3_loader.py`.

**Results:**
- The case passes on 3.13, 3.14 and 3.15 on both OSes with only the vendored library. The trace shows `vendored 3.53.1` on all six runs, which also closes ticket 3's loader-side acceptance.
- Loader pytest: Windows 14 passed; Linux 13 passed and 1 skipped (Windows-only).
- K-min and W-min are clean. Methodsize 5831, none over 8000. No `hs_err*` file.

**Review:** fresh Opus, one fix round, then merge. Fixed:
- the "Did you mean" suffix;
- `MemoryError()` args;
- stale module state after a re-import;
- a made-up SystemError text (`raiseFrom*` now return null for `SQLITE_OK`);
- an invalid override path escaping as a Java exception;
- the Windows System32 path.

The lead added two javadoc sentences: the `raiseFrom*` null contract and the cached-module comment.

**Open (core):** `__weakref__` is missing from the exception classes; the unhashable-key text is older than CPython's. The plan's section 7 lists both, and the decisions later tickets rely on.

### 2026-12-03 N6 sqlite3 ticket 4: core Connection, Cursor, Statement

**What changed:**
- `connect`, `Connection`, `Cursor` and `Statement` are implemented: `DbState` with the connection lock, the thread check, close and `__del__` with a Cleaner backstop, the statement cache, binding, `execute`, `executemany`, `executescript`, the fetch family, `description`, `rowcount` and `lastrowid`.
- Shells are in place for tickets 5-9.
- The diff passed the 1,800-line stop point (plan risk 10), but all six "Do" items were already in it, so no ticket 4b was split off.

**Results** (vendored 3.53.1):
- Cases `sqlite3_basic`, `sqlite3_errors` and `sqlite3_library_text` pass on three lanes on each OS.
- New `tests/test_sqlite3_core.py`: 9 passed on each OS.
- Probe B and J differences are all rows for tickets 5 and 7, plus the version line, a build-stage line and the at-exit ResourceWarnings.
- fetch1m is faster than CPython.
- The drop loop releases everything within 1 s.
- N6-min and W-min are clean, methodsize has 0 methods over 8000 bytes, and no `hs_err*` file appeared.

**Review:** fresh Opus, one fix round, then merge. Fixed:
- a cursor on a finalized statement (after `close()` or a re-`__init__`) raised a Java NPE as a bare `RuntimeError`;
- closing the connection during bind did the same;
- `rethrowPending` was missing on two exits, and a pending exception leaked a prepared statement. All prepares and steps now go through `Sqlite3Statement.guarded`.

**Notes:**
- Documented difference: a fetch after re-`__init__` raises "Cannot operate on a closed database." where CPython returns the remaining rows.
- Plan section 7 records the notes for later tickets: ticket 6's `adapt` rule and `decodeText`, and ticket 7's `rethrowPending` invariant.
- Core, not fixed: `iter(x)` wraps class instances.
- CPython 3.13 and 3.14 segfault on a Cursor of an uninitialised Connection.

### 2026-12-03 N6 sqlite3 ticket 5: transactions

**What changed:**
- `Sqlite3Txn` implements `commit`, `rollback`, `__enter__` and `__exit__`.
- It also adds the `isolation_level`, `autocommit`, `in_transaction` and `total_changes` properties.
- It adds the implicit-BEGIN, open, close and script hooks for legacy mode, `autocommit=False` and `autocommit=True`, following CPython 3.15's `connection.c` and `cursor.c`.
- New case `sqlite3_transactions`.
- Connection, Cursor and Statement are unchanged.

**Results** (vendored 3.53.1):
- The case passes on 3.15, 3.14 and 3.13 on both OSes, with three runs on 3.15.
- Probe E differs from CPython only in rows for ticket 7 and 9 methods.
- W-min and N6-min are clean. Methodsize has 0 methods over 8000 bytes. No `hs_err*` file appeared.

**Review:** fresh Opus, one fix round, then merge.
- Fixed: setting `isolation_level` on an uninitialised Connection raised ProgrammingError. CPython only runs the converter there.
- Three case rows were added and one misleading label renamed.
- The plan's 3.5 sentence on `autocommit=True` `__exit__` was wrong and is corrected: the transaction stays open.

### 2026-12-03 N6 sqlite3 ticket 7: callbacks

**What changed:**
- `Sqlite3Callbacks` adds the upcall stubs for functions, aggregates, window functions, collations, the authorizer, progress and trace.
- The stubs pass ids as user data, with a per-connection registry; the context map holds weak references.
- A pending exception is held in `pending` and raised by `rethrowPending`, with a single `getAndSet`.
- `Sqlite3Statement` changed in three ways:
  - `step` resets the statement on a pending exception;
  - new `resetDiscard`, which every reset and finalize in `Sqlite3Cursor` now uses;
  - `closeNative` drops what worker threads left behind.
- `callbackDepth` counts only the thread that holds the connection lock.
- No Python runs on the Cleaner thread.
- New cases `sqlite3_callbacks` and `sqlite3_callbacks_tracebacks`, and new `tests/test_sqlite3_callbacks.py`.

**Results** (vendored 3.53.1):
- Both cases pass on 3.15, 3.14 and 3.13 on both OSes.
- The pytest file passes 25/25 on both OSes.
- `sqlite3_basic` and `sqlite3_errors` still pass.
- W-min and N6-min are clean, methodsize has 0 methods over 8000 bytes, and no `hs_err*` file appeared.

**U14:** CPython 3.13-3.15 drops exceptions raised on SQLite worker threads and returns unsorted rows. pyJVM raises the first exception from inside a step, and drops ones that arrive between steps, as CPython does.

**Review:** fresh Opus, one fix round, then merge. Fixed:
- a worker exception surfacing on an unrelated later `execute`;
- `close()` refused while a worker was inside a collation;
- a check-then-take race in `guarded` that could leak a prepared statement;
- an aggregate's `finalize` running Python on the Cleaner thread under the connection lock. Now it is not called: documented difference.

The lead approved the edits to the ticket 4 files (`Sqlite3Statement`, `Sqlite3Cursor`, `Sqlite3Connection`).

**Open:**
- Low: a function that queries its own connection during a threaded sort can drop a worker exception.
- Core gaps: `list.__setitem__` attribute missing; lambda arity error text.
- The NULL path of `expanded_sql` waits for ticket 9.

### 2026-12-03 N6 sqlite3 ticket 6: adapters, converters, factories, Row

**What changed:**
- `Sqlite3Types` adds `need_adapt`, adapt (in the order: registry, `__adapt__`, `__conform__`, alt), the `PARSE_COLNAMES` / `PARSE_DECLTYPES` cast map, converters, `text_factory` and the `row_factory` call. The cast map is built in execute and kept on the cursor; that needed a 3-line edit to `Sqlite3Cursor`, which the lead approved.
- `Sqlite3Row` adds int, name and slice indexing, hash, eq, NotImplemented ordering, and refuses to pickle.
- `Sqlite3Statement.decodeText` now uses `live(s)`.
- New cases `sqlite3_types` and `sqlite3_row`.

**Results** (vendored 3.53.1):
- Both cases pass on 3.15, 3.14 and 3.13 on both OSes.
- Earlier cases pass on 3.15. The callbacks pytest passes 25/25 on Windows.
- W-min passes 23/23. N6-min is clean. Methodsize has 0 methods over 8000 bytes. No `hs_err*` file appeared.
- Probes C and D match CPython except the version, the `Row` `<` text and warning timing. They were compared before the fix round.

**Review:** fresh Opus, one fix round, then merge.
- A lazily built global cast map changed results when converters changed after execute, and moved the build error to fetch. It could also leak a cursor and took a process-wide lock per row. It is now built in execute.
- The index overflow text now names the real type.

**Open (core):** some `Row` error texts name `Row` instead of `sqlite3.Row`; `True.__repr__()` raises AttributeError.

### 2026-12-03 N6 sqlite3 ticket 9: backup, serialize, limits, config, extensions, dump, interrupt

**What changed:**
- `Sqlite3Extras` adds:
  - `backup`;
  - `serialize` / `deserialize`;
  - `getlimit` / `setlimit`;
  - `getconfig` / `setconfig`, through the variadic `db_config`;
  - `enable_load_extension` / `load_extension`, with their two audit events;
  - `iterdump`, which delegates to `sqlite3.dump._iterdump`;
  - `interrupt`, which takes no connection lock.
- New cases `sqlite3_backup_serialize` and `sqlite3_dump_limits`.

**Results** (vendored 3.53.1):
- Both cases pass on 3.15, 3.14 and 3.13 on both OSes.
- Probe H has no difference from CPython.
- The earlier cases pass on 3.15.
- W-min and N6-min are clean, methodsize has 0 methods over 8000 bytes, and no `hs_err*` file appeared.

**Review:** fresh Opus, two fix rounds, then merge.
- Round 1:
  - Backup held both connection locks through its BUSY sleep. A writer thread on the source and a backup thread therefore deadlocked, where CPython completes. The locks are now released around the sleep and retaken in serial order, and the case has a two-thread row.
  - Case connections are now closed.
- Round 2: the recheck after the sleep read the target's live state, so a re-`__init__` of the target during the sleep made the backup write into a zombie and report success. It now checks the state captured at entry.

**Documented differences:**
- `close()` inside a progress callback is refused for both connections. CPython allows it for the source, and crashes on the destination in 3.15.
- A bad `deserialize` schema name raises OperationalError, not CPython's SystemError.

**Accepted gap:** a `backup()` started from a `row_factory`, converter or adapter, while another thread holds a write on the source, still hangs. CPython completes that case.

**Not verified:** no real extension is loaded, and `interrupt` is not stress-tested.

### 2026-12-03 N6 sqlite3 ticket 8: Blob

**What changed:**
- `Sqlite3Blob` adds:
  - `blobopen`;
  - the Blob methods: close, read, write, seek, tell, enter and exit;
  - len, getitem, setitem and delitem, with each version's rules for negative steps and negative sizes;
  - expiry;
  - `BlobState` in `DbState.live`, with a Cleaner reap that runs no Python.
- `Sqlite3Connection`: a re-init of a connection now keeps its old blobs usable, as CPython does. The old db stays open as a `close_v2` zombie until its last blob closes. The lead approved this change to a file the ticket did not own.
- New case `sqlite3_blob`.

**Results** (vendored 3.53.1):
- `sqlite3_blob` passes on 3.15, 3.14 and 3.13 on both OSes.
- `sqlite3_basic` and `sqlite3_transactions` pass on 3.15 on both OSes. The reviewer also ran them on all three versions on Windows.
- Probe G is identical to CPython on 3 lanes and both OSes. It was run before the fix round.
- W-min and N6-min pass, methodsize has 0 methods over 8000 bytes, and no `hs_err*` file appeared.

**Review:** fresh Opus, one fix round, then merge.
- Re-init closed old blobs, where CPython keeps them. Fixed as above.
- On the recheck, a rename probe showed the old file handle closes exactly once on every path, the same as in CPython.

**Documented differences:**
- **3.13/3.14 only:** `b[0] = 1` on a readonly blob after re-init succeeds silently. CPython raises SystemError.
- Core limits:
  - refusing `__iter__`, `__contains__`, `__bytes__` and `__reversed__` stubs make `isinstance(b, Iterable)` True;
  - the `bytearray` and `memoryview` texts differ;
  - bare "Blob" appears in two messages.

**Open:** a cursor of the old db after re-init raises "closed database" on pyJVM. CPython still fetches from it.

### 2026-12-04 N6 sqlite3 ticket 10: threads, lifetime, stress

**What changed:** tests only, no runtime change.
- `tests/test_sqlite3_threads.py` runs four JVM programs: shared, backup, lifetime and workers. They have bounded joins, a watchdog and per-run limits. Stress counts are behind `PYJVM_SQLITE3_STRESS=1`.
- New case `sqlite3_threads`: the `check_same_thread` matrix, the message format and connections made by worker threads.

**Results** (vendored 3.53.1):
- The case equals CPython on 3.15, 3.14 and 3.13 on Linux and passes on all three on Windows.
- The pytest gives 21 passed and 2 strict xfails:
  - 3.15 default runs: 10 of 10 on each OS, 55 s on Windows and 70 s on Linux;
  - stress runs: 3 of 3 on each OS, about 180 s on Windows and 270 s on Linux;
  - 3.13 and 3.14 pass.
- W-min and N6-min pass, and no `hs_err*` file appeared.

**Review:** fresh Opus, one fix round, then merge.
- The gap hang path leaked mkdtemp directories into the system temp, about 38 on Windows and 35 in WSL. All are removed, and the test now keeps its files under the pytest root.
- The "as in CPython" claims were false: CPython deadlocks or crashes on these programs. They are removed.
- The gap xfail was made strict, with an Event so the hang no longer depends on timing.

**Documented (plan section 7):**
- An old cursor after re-init raises "closed" on pyJVM, where CPython keeps fetching. The lead declined the fix; its outline is recorded.
- The re-init message race.
- A blob whose close failed keeps its write lock until GC.
- `in_transaction` and `total_changes` wait for the lock during a long step.

**Housekeeping:** stale `run.lock` and `run.lock.2` entries left by T8 were removed.

### 2026-12-04 N6 sqlite3 ticket 11: CPython test runs, dbm.sqlite3, write-statement buffering

**What changed:**
- The review found data loss. A write statement that returns rows kept its statement active until the Cleaner ran. This covers a write PRAGMA, or DML with RETURNING. So a dropped cursor held the write lock, and the write was lost on exit. `dbm.sqlite3` hit this through `PRAGMA journal_mode = wal`.
- Fix in `Sqlite3Cursor.execute`: such statements are buffered raw and reset at once.
  - Rows are converted at fetch time: peek, convert, then poll, so a failed conversion keeps its row.
  - rowcount is set when the last row is returned, as in CPython 3.13-3.15.
  - Small helpers were added in `Sqlite3Statement` and `Sqlite3Types`, with lead approval.
- New cases: `dbm_sqlite3_basic` and `sqlite3_pragma_write`.
- New docs: `work/n6/sqlite3/cpython_tests.md` and `perf.md`.

**Results** (vendored 3.53.1):
- The cases pass on 3.15, 3.14 and 3.13 on both OSes.
- `sqlite3_basic`, `sqlite3_transactions` and `sqlite3_types` pass on 3.15 on both OSes.
- `test_sqlite3_threads.py` gives 21 passed and 2 xfailed on both OSes.
- Linux 3.15 CPython test runs: differing ids went from 41 to 36, and `test_dbm_sqlite3` is 30/30.
- W-min and N6-min pass, and no `hs_err*` file appeared.

**Review:** fresh Opus, two fix rounds, then merge.
- Round 1 added the DML RETURNING loss, which the implementer measured.
- Round 2 fixed a row lost when its conversion raised, and made the doc consistent.

**Accepted differences:**
- Legacy `commit()` with a partly fetched write cursor commits. CPython raises "SQL statements in progress".
- A huge RETURNING is buffered on the Java heap. If the heap runs out, execute raises after the write is applied.
- Dropped readonly cursors hold read locks until the Cleaner runs. This affects 3 gc-timing ids.

**Pushing:** the owner now wants `n6` pushed after each ticket, and a PR merged to `main` after each group (sqlite3, curses, ctypes).

### 2026-12-04 N6 sqlite3 ticket 12: documentation and final gates (`_sqlite3` done)

**What changed:**
- `JVM_BACKEND.md` has a new section, "sqlite3 (N6: `_sqlite3` over FFM)". It covers the classes, the vendored 3.53.1 build and how it is found, the three switches, the lock and thread rules, callbacks and who owns them, finalization, the close-in-callback rule, the opt-in system library, and every documented difference and gap. The "missing native modules" row is updated.
- `ROADMAP.md` and the N6 status bullet in `work/native_modules_plan.md` mark `_sqlite3` done. `_curses` and `_ctypes` are still to come.
- `STDLIB_STATUS.md` and the manifest were regenerated in WSL with full runs (3.13 9 min, 3.15 11 min). Only six rows changed, from compiles to smoke: `sqlite3`, `sqlite3.dbapi2`, `sqlite3.dump`, `sqlite3.__main__`, `dbm.sqlite3`, and `sqlite3._completer` on 3.15.
- New: `work/n6/sqlite3_checkpoint_final.md`.

**N6-full on n6 `c56620e`** (cold caches, exclusive lock; `compare.py` gives `problems: 0` on all six lane runs):

| OS | pytest (passed / skipped / xfailed) | 3.15 | 3.14 | 3.13 |
|---|---|---|---|---|
| Linux | 327 / 28 / 2 | 468/3/3 | 454/2/18 | 445/2/27 |
| Windows | 221 / 137 / 2 | 471/0/3 | 456/0/18 | 447/0/27 |

- Every lane is N5 final plus the 15 new sqlite3 cases. Nothing else changed.
- Linux strict lane: PASS 808. The gate's own strict step reused N5's units, so it was rerun fresh afterwards with all 32 units.
- methodsize: 6235 methods, 0 over 8000 bytes.
- Trace runs on both OSes show `3.53.1 vendored`.

**Review:** fresh Opus, one fix round. The checkpoint claimed `REQUIRE=vendored` was set in every gate step; that was corrected, and the gap list was completed.

**Not done:**
- The N6-full scripts did not set `PYJVM_SQLITE3_REQUIRE=vendored`. Future gate scripts must set it.
- CPython's tests ran only on Linux 3.15, where 36 ids differ.
- The `PYJVM_SQLITE3_STRESS` runs were not repeated.
- There is no `readline`, so the CLI has no completion.
- The fix for an old cursor after re-init was declined.
- Accepted differences:
  - a backup() started from row_factory hangs;
  - the re-init message race;
  - `in_transaction` and `total_changes` wait for the lock;
  - a blob whose close failed keeps its lock until GC;
  - legacy commit() succeeds while a write cursor is partly fetched;
  - a huge RETURNING is held on the Java heap.
- Collation calls under `PRAGMA threads` are not serialised.
- No real extension library was tested.
- A runtime packed into a jar, aarch64, musl and macOS are untried.

**Next:** a PR from `n6` to `main` for the sqlite3 group (owner rule). Then `_curses`, then `_ctypes`.

### 2026-12-04 N6 sqlite3 merged to main; curses plan; curses ticket 0

**sqlite3 group merged:** [rbroderi/pyJVM#44](https://github.com/rbroderi/pyJVM/pull/44) is merged to `main` (e5009bb), and `n6` is fast-forwarded to it.
- CI showed the same three failures `main` already had: each conformance job fails 3 POSIX pytest ids (`test_fork_exec_audit_events`, `test_lenient_walk_returns_the_descriptor`, `test_constants_match_cpython`), and `cpython-execution` gives 648 PASS / 160 FAIL, identical to PR 43's run.
- The merge also brought c1 and n5 into `main`.

**Curses plan:** `work/n6_curses_plan.md` has tickets 0-10. Owner answers:
- an unsliced `getstr` is accepted;
- coerce `LC_CTYPE` to `C.UTF-8` only when the locale is C/POSIX;
- `/usr/bin/python3` is allowed as a read-only cross-check of the same library;
- no by-hand terminal checklist;
- the other questions take the recommended defaults.

**Curses ticket 0** (evidence, tools, baseline; no runtime change):
- New `tools/pty_run.py`:
  - private O_NOCTTY pty;
  - the child gets its own session, with the slave as its controlling tty (TIOCSCTTY in the child only, lead-approved);
  - deadline-bounded feed and drain, with `--feed-delay` and `--feed-after`;
  - `TERM=xterm` by default.
- `work/n6/curses/measure`:
  - CPython sources of 3.13.18, 3.14.10 and 3.15.2;
  - probes A-G with reference outputs for 3 lanes x 2 OSes;
  - precondition and error-name tables extracted from the C sources;
  - `sysncurses.py` for the system ncurses 6.4.
- `work/n6/curses/baseline.md`.
- Two plan rows corrected: `has_key(KEY_LEFT)` is true on xterm, and a second `setupterm` is skipped.
- `test_curses` counts depend on TERM, so cases pin xterm.

**Review:** fresh Opus, one fix round on `pty_run.py`. It fixed a feed that could block forever, a drain with no deadline, the missing controlling tty, and feed timing. Two low notes are recorded in plan section 8.

No `hs_err*` file appeared. Next: curses ticket 1, the JVM spike.

### 2026-12-04 N6 curses ticket 1: JVM spike (scratch only)

A throwaway `_cursesx` FFM toolbox ran on Linux 3.15 in slot B, which is reset and clean. The evidence is in `work/n6/curses/spike.md` and `spike/` (scripts, logs and the throwaway diff). No stop condition fired and no `hs_err*` file appeared.

**Findings:**
- All three libraries and every data symbol resolve. `getsyx` and `setsyx` are macros.
- The JVM follows `LANG`. In the C locale non-ASCII text is dropped, and the plan's 1.5 coercion fixes it.
- The pty prologue works under pyJVM. ncurses takes only `TSTP` and `WINCH`.
- The slice loop works:
  - `KeyboardInterrupt` arrives, once a SIGINT handler is installed;
  - `KEY_RESIZE` arrives;
  - there is no spin at end of input;
  - a second thread's draw waits about 50 ms at most.
- A late shutdown step in `AtexitModule.shutdown()` restores the terminal after an uncaught exception, `sys.exit`, SIGTERM and a held lock.
- The `setupterm` pre-check stops ncurses from exiting the JVM.
- `addch` costs about 5 times CPython's (640 ns against 135 ns).

**Lead decision:** with no `signal.signal(SIGINT, ...)` call, Ctrl-C ends pyJVM with status 130 instead of raising `KeyboardInterrupt`. This is a pre-existing core gap and is not fixed in N6. Curses tests install `signal.default_int_handler` first, and ticket 10 documents the gap.

**Other notes:**
- `os.kill(own pid)` sends no OS signal, so tests send from outside.
- Tests of the C-locale branch need `PYTHONCOERCECLOCALE=0`.
- This was a spike with no merged code, so it had no Opus review. Ticket 2's review checks the spike claims that ticket 2 relies on.

### 2026-12-04 N6 curses ticket 2: loader, lock, argument helpers, constants, terminfo, registration, Windows guard

Commit bbcfc84 on `n6`, made in slot A on branch n6-c2.

**What it adds:**
- New runtime classes: `PosixCursesNative`, `PosixCursesConsts` (generated by `tools/gen_curses_consts.py`), `PosixCursesArgs` and `PosixCursesModule`.
- `ImportSupport` registers `_curses` on Linux.
- On Windows, the program in `test_import_runtime` tries to import `_curses` and `curses` and checks that no Posix class loads.
- Startup trace line: `pyjvm: _curses libraries libncursesw.so.6 ncurses 6.4.20240113 tinfo=yes`.

**Results:**
- `curses_module_surface` and `curses_terminfo` pass on 3 lanes on Linux and Windows.
- The loader pytest passes 21/21, three times in a row.
- K-min was clean after the first round. W-min was rerun after each fix round and stayed clean.
- No method is over 8000 bytes, and no `hs_err*` file appeared.

**Plan corrections:**
- `import curses` works on 3.13 and 3.14. On 3.15 it waits for T3, because Lib/curses reads `initscr.__doc__` and `start_color.__doc__` at import.
- Loading happens in a synchronized `load()`, retried on each import, not in a class initialiser.

**Review:** fresh Opus, 2 fix rounds.
- Round 1 added the missing `[y, x,]` group parser. It brought back the `import curses` rows for 3.13 and 3.14, and made terminfo handles resolve lazily (`PosixCursesNative.Fn`).
- Round 2 fixed two `;message` error texts in `parseTuple` that the new pytest had asserted wrongly. Those texts come from getargs.c, not measurement, because the reference builds have no `_testcapi`.

**Notes for later tickets:**
- `Fn` costs one volatile read per call. Hot paths in T4 and T5 use plan 1.1's `private static final MethodHandle`.
- Not fixed here: `locale.setlocale(LC_CTYPE)` gives 'C' (LocaleModule does not reach libc), and `__text_signature__` is missing on functions.

The plan section 8 notes are updated. Next: curses ticket 3, screen and window core.

### 2026-12-04 N6 curses ticket 3: screen and window core, window lifetime, shutdown step

Commit c505177 on `n6`, made in slot A on branch n6-c3.

**What it adds:**
- `PosixCursesScreen`:
  - `initscr` with the `setupterm` pre-check;
  - `endwin`, `isendwin`, `doupdate`, `newwin`, `newpad` and `update_lines_cols`;
  - a shutdown step that calls `endwin` after the atexit callbacks, including on a lock timeout or an interrupt.
- `PosixCursesWindow`: 19 core methods and `encoding`. A Cleaner frees child windows before their parents, and the test hook is `-Dpyjvm.test.curses.free`.
- Shells `PosixCursesWinOut`, `PosixCursesInput` and `PosixCursesTerm`, which T4-T6 fill in.
- `AtexitModule` gains a late-step registry.

**Results:**
- `curses_window_pty` passes on 3 lanes x 2 OSes.
- `tests/test_posix_curses_core.py` passes 7/7 three times. It uses `tools/pty_run.py` and checks:
  - the terminal is restored on exit, compared through `stty -g` on the same pty;
  - an `os._exit` control, which proves the comparison catches a terminal that was not restored;
  - the order windows are freed in;
  - 10,000 windows;
  - a run that never calls `gc.collect()`.
- K-min and W-min are clean.
- `atexit_basic`, `thread_exit`, `sys_hooks` and `threading_excepthook` pass on Linux 3 lanes and Windows 3.15, so non-curses exits are unchanged.

**Review:** fresh Opus, one fix round:
- the atexit cases were run;
- the test was switched to `tools/pty_run.py`;
- the no-collect test was added;
- `endwin` now runs on an interrupted `tryLock`.

**Plan amendment (lead):** `start_color` stays in T6. T6 adds the 3.15 rows for `import curses`, `curses.ascii` and `curses.has_key`. On 3.15, `import curses` and `update_lines_cols` wait for T6.

**Open:** `PyRuntime.classDictView` adds `__module__` on 3.13, so that case row runs on 3.14+ only.

**Rule slip:** the implementer twice wrote scratch files through a Bash redirect. No repo file was affected, and it stopped after a reminder.

Plan section 8 is updated. Next: curses tickets 4-7, which can run in parallel.

### 2026-12-04 N6 curses ticket 4: window output and attributes

Commit 7360376 on `n6`, made in slot A on branch n6-c4.

**What it adds:**
- `PosixCursesWinOut`: 46 window output methods, per lane, with `[y, x,]` groups and chtype/cchar conversion. No Python code runs under the lock; putwin's `file.write` runs after unlock.
- A new case, `curses_window_output`, with 935 rows.

**Results:**
- The case passes on 3 lanes on Linux.
- `tests/test_posix_curses_output.py` passed 4 out of 4 runs.
- N6c-min and W-min are clean. No method is over 8000 bytes, and no hs_err file appeared.
- The probe C replay differs only on ticket 5 and 6 rows and the known `w.__dict__` text.

**Review:** fresh Opus, one fix round. The finding was that count arguments went to ncurses unchecked:
- `hline` at ±INT_MAX and `scroll`/`insdelln` at INT_MIN segfault inside ncurses, and `insdelln(INT_MAX)` also crashes CPython;
- `hline(-1)` at x=0 corrupts the heap, and glibc then aborts at delwin with no traceback.

CPython 3.15 crashes on the same inputs. The implementer had first dropped the `-1` rows without saying why.

**Lead decision:** pyJVM clamps the hline/vline/scroll/insdelln counts. Every non-crashing input still gives CPython's result; the reviewer compared them row by row. The crashing inputs run in the new pty pytest, which checks rc 0, no hs_err and the terminal restored. Ticket 10 records this as a JVM_BACKEND.md difference.

**Other notes:**
- `is_linetouched` range-checks the line first, because the system library returns false where the reference builds raise.
- The reviewer's "one less" claim about `is_linetouched` was wrong and has been withdrawn.

Plan section 8 is updated. Ticket 5 (input and mouse) is still running in slot B.

### 2026-12-05 N6 curses ticket 6: colour, mode and terminal functions

Commit 675a242 on `n6`, made in slot A on branch n6-c6.

**What it adds:**
- `PosixCursesTerm` with 55 module functions (54 on 3.13). `start_color` publishes `COLORS` and `COLOR_PAIRS`.
- A new case, `curses_colors_modes`.
- The 3.15-only gates are removed from `curses_module_surface` and `curses_window_pty`, so `import curses`, `curses.ascii` and `curses.has_key` work on 3.15.

**Results:**
- The cases pass on 3 lanes.
- `tests/test_posix_curses_term.py` passes on 3 lanes.
- N6c-min and W-min are clean, no method is over 8000 bytes, and no hs_err file appeared.

**Review:** fresh Opus, one fix round.
- **`update_lines_cols` (bug in T3's file):** it used `attrs.put`, so on 3.14+ `curses.LINES` and `COLS` stayed stale after a resize. It now uses `setattr` on every lane, and case row E7 compares the result with CPython.
- **`set_tabsize` crash:** `set_tabsize(n)` with bit 15 of n set, followed by a tab and a refresh, makes ncurses (and CPython) segfault in `wnoutrefresh`, because the tab column is computed as `(short)n`. pyJVM replaces only those sizes with 32767, and other sizes match CPython; there are case rows for 65536 and 65544. Ticket 10 records this as a JVM_BACKEND.md difference.
- **getwin rows:** they now corrupt the real `_maxy=`/`_maxx=` text fields. CPython survives these, so they run in the case.
- **Test loader:** it registers pty_run in `sys.modules`, the same fix that went into the T3 and T4 tests.

**Accepted:** `resize_term` with huge sizes only uses memory, so it stays unclamped, as in CPython.

Ticket 5's second fix round is still running in slot B.

### 2026-12-05 N6 curses ticket 5: input and mouse

Commit f21e837 on `n6`, made in slot B on branch n6-c5 and rebased onto ticket 6.

**What it adds:**
- `PosixCursesInput`: getch, get_wch, getkey, getstr (unsliced, as the owner accepted), keypad, nodelay, timeout, ungetch, halfdelay, flushinp, has_key, keyname, unctrl, and getmouse/ungetmouse with the 20-byte MEVENT.
- The slice loop of plan 1.7, with the end-of-file rule and handOver.
- A new case, `curses_input_pty`, and `tests/test_posix_curses_input.py`.

**Results (joint check with ticket 6's code):**
- All six curses cases pass on 3 lanes.
- N6c-min is clean: no method is over 8000 bytes, and no hs_err file appeared.
- The five curses pytests pass on 3.15 and collect on 3.13 and 3.14.

**Review:** fresh Opus, two fix rounds.
- **Cooked mode:** this finding was withdrawn. ncurses `initscr` already turns ICANON off (measured on CPython), so no special branch is needed.
- **Delay changes:** a running read keeps its starting delay, and a delay set by another thread applies from the next read, as in CPython.
- **Test loaders:** the T3 and T4 tests now register pty_run in `sys.modules`, so they collect on 3.13 and 3.14.

**Accepted, and documented in JVM_BACKEND.md in ticket 10:**
- In half-delay mode a read holds the lock for up to tenths*100 ms.
- A draw from another thread waits about 55 ms while getch waits.

Ticket 7 (`_curses_panel`) is still running in slot A.

### 2026-12-05 N6 curses ticket 7: _curses_panel

Commit 6cddcc0 on `n6`, made in slot A on branch n6-c7.

**What it adds:**
- `PosixCursesPanel`, with its own libpanelw loader. A panel keeps its window alive until `del_panel` has run.
- A weak map from panel pointer to object serves `above`, `below`, `top_panel` and `bottom_panel`. A dead entry met during a walk is freed at once.
- `userptr` is kept on the Java side.
- A new case, `curses_panel_pty`, and `tests/test_posix_curses_panel.py`.

**Results:**
- The case passes on 3 lanes on Linux and Windows.
- The pytest passes 10 of 10 runs on 3.15 and once each on 3.13 and 3.14.
- Full K-min and W-min are clean.
- After the merge, the whole of n6 was verified again with tickets 2-7 together.

**Review:** fresh Opus, one fix round.
- **Panel type mutability:** the type was sealed on all lanes, but CPython 3.13/3.14 allow setting and deleting attributes on `_curses_panel.panel`.
- **Lead decision:** a new field, `PyClass.mutableType`, relaxes only the class setattr/delattr check. Subclassing stays refused, and `_curses.window` stays immutable. Only the panel type sets the field, on 3.13/3.14.
- The reviewer confirmed that no other class is affected, and found no crash, lifetime or locking bug.

**Runtime-wide differences found (rows dropped from the case, for JVM_BACKEND.md in ticket 10):**
- `__flags__` bit 10 is set on every PyClass;
- there is no `__basicsize__`;
- AttributeError texts use the short type name, and `del` of a missing class attribute says "attribute not found";
- there are no docstrings on panel functions;
- after `__name__` is changed, the base-type error keeps the module prefix;
- the temporary from an `is` comparison keeps its object alive for the rest of the frame, so `if top_panel() is p:` can keep a dropped panel on screen until that frame ends.

Ticket 8 (threads, exits, signals) has started in slot A.

### 2026-12-05 N6 curses ticket 8: threads, exits and signals

Commit 192e4a8 on `n6`, made in slot A on branch n6-c8.

**What it adds:**
- A new file, `tests/test_posix_curses_stress.py`, with 14 tests under its own O_NOCTTY pty runner:
  - four drawing threads plus a reader;
  - window and panel churn on threads;
  - endwin while another thread waits in getch;
  - SIGTERM, SIGINT and SIGHUP during a read, with and without a drawing thread;
  - sys.exit while a daemon thread waits or draws;
  - `curses.wrapper`.
- `PYJVM_CURSES_STRESS=1` raises the counts. The tests are skipped on Windows.

**Bug found and fixed (lead-approved):**
- **The bug:** the shutdown step released LOCK after endwin, so a drawing daemon thread's next refresh put the terminal back into program mode before the halt. The terminal was left with ECHO and ICANON off.
- **The fix:** the step now keeps LOCK when tryLock succeeds.
- **Why it cannot hang:** the late step runs after the non-daemon join on every Python exit path, and nothing after it takes LOCK.

**Results:**
- The stress file passed 10 of 10 runs on 3.15, once each on 3.13 and 3.14, and 3 times in stress mode.
- N6c-min and W-min are clean, and no hs_err file appeared.
- CPython 3.13, 3.14 and 3.15 give the same records on all non-exit programs.

**Review:** fresh Opus, one fix round, which tightened the test time limits to 120/135/150 s (240/270/290 s in stress mode), below pytest's timeout. No blockers and no SAFETY issues.

**For JVM_BACKEND.md (ticket 10):**
- pyJVM restores the terminal on sys.exit, SIGINT and SIGHUP, where CPython does not.
- SIGTERM exits 143 where CPython exits 1.
- **Accepted residual risks:**
  - a non-fair LOCK barged by a tight drawing loop;
  - a curses-backed stream dirtied during exit;
  - after SIG_DFL there is no restore, as in CPython.

manual.md was skipped (Q8). Next: ticket 9 (CPython's test_curses).

### 2026-12-05 N6 curses ticket 9: CPython's test_curses, the stdlib layer, cost

Commit f98ccf6 on `n6`, made in slot A on branch n6-c9.

**What it adds:**
- `tools/run_cpython_test.py --pty` (POSIX only). The non-pty path is unchanged, and a sqlite3 rerun gave 15 match.
- `__qualname__` (`window.<name>`, `panel.<name>`) and CPython's `__doc__` on window and panel methods, and `__doc__` on the `_curses`/`_curses_panel` functions. The texts come from per-lane resources `runtime/pyjvm315/runtime/curses/docs_31x.bin`, made by `tools/gen_curses_docs.py`; bytecode does not grow.
- A new case, `curses_stdlib`, and `tests/test_posix_curses_stdlib.py`.
- `work/n6/curses/cpython_tests.md` and `perf.md`.

**Results:**
- test_curses on 3.15 through the guard: without a terminal 107 ok / 5 skipped (CPython 108/4); with `--pty` 110/2 (CPython 111/1). The only differing id is the `@cpython_only` test_disallow_instantiation.
- The case passes on 3 lanes and on Windows.
- N6c-min and W-min are clean, with 6728 methods and 0 over 8000.
- perf: addch is about 9.5x CPython, and everything else is 2x or less.

**Review:** fresh Opus, two fix rounds.
- **Round 1:** the three "core" failures turned out to be fixable inside PosixCurses* (function metadata), so they were fixed. The old `JVM=None` was not a parse artifact: ticket 8's shutdown endwin wrote terminal bytes into a stdout pipe.
- **Round 2:** round 1's `isatty(1)` gate lost the terminal restore when the terminal was on fds 0/2. The rule is now to skip endwin only when none of fds 0-2 is a tty. A dropped row for bound panel `__doc__` was restored, gated to 3.15.

**For JVM_BACKEND.md (ticket 10):**
- bound panel methods return the docstring on 3.13/3.14, where CPython returns None;
- with stdout a pipe and the terminal on fd 0/2, exit restores the terminal and writes endwin bytes into the pipe;
- a method call evaluates its arguments before the attribute lookup (core).

Next: ticket 10 (documentation and N6c-full), then the PR from n6 to main.

### 2026-12-05 N6 curses ticket 10: documentation and final gates (`_curses` and `_curses_panel` done)

Commit a8fa59f on `n6`, made in slot A on branch n6-c10. The gates ran on tree 573f709. Checkpoint: `work/n6/curses_checkpoint_final.md`.

**What it adds:**
- `JVM_BACKEND.md`: the section "curses (N6: `_curses` and `_curses_panel` over FFM)" and the line-163 row.
- `ROADMAP.md`, `work/native_modules_plan.md`, `STDLIB_STATUS.md` and `tools/stdlib_manifest.json`.
- Status run: full runs on 3.13 and 3.15 in WSL. The manifest has 14 rows changed, as plan 2.6 predicts: the curses modules, the live_collector modules, and 3 `_pyrepl` modules on 3.13.

**N6c-full:**
- The switches are set inside the scripts: `PYJVM_SQLITE3` unset, `PYJVM_SQLITE3_REQUIRE=vendored`, and on Linux `TERM=xterm` and `LANG=C.UTF-8`.
- The conformance caches and the strict directories were moved aside, and the strict lane ran 32 of 32 units fresh.
- Linux: 476/3/3 on 3.15, 462/2/18 on 3.14, 453/2/27 on 3.13, strict 808 PASS.
- Windows: 479/0/3, 464/0/18, 455/0/27.
- Every lane is the sqlite3 final plus the 8 curses cases.
- `compare.py` gives `problems: 0` for both OSes. methodsize is 6728 with 0 over 8000.
- pytest has 57 new tests. On Windows they skip, and `test_windows_never_loads_posix_ffm` did not fail.
- A Haiku agent recomputed every checkpoint number from the raw logs, and all match.

**Gate finding, fixed in the same commit:**
- **What the gate found:** two `test_licenses.py` failures on both OSes. Ticket 9's `PosixCursesDocs.java` and `tools/gen_curses_docs.py` had no SPDX header line.
- **The fix:** the headers were added, and `tests/test_licenses.py` passes (4 passed).
- **Not rerun:** the full gates. The expected pytest totals are Linux 384 and Windows 221 passed.

**Not done or not verified:**
- the by-hand terminal checklist (Q8);
- hosts other than Ubuntu 24.04 with ncurses 6.4;
- `test_curses` on 3.13/3.14;
- `PYJVM_CURSES_STRESS=1` in the gate.

**Accepted differences, all listed in `JVM_BACKEND.md`:**
- unsliced `getstr`;
- the count clamps;
- late panel removal;
- the exit and signal behaviour;
- bound panel docs on 3.13/3.14;
- no `_C_API`.

**Rule slip:** the implementer once redirected compare.py output into a scratch file through Bash. The file was deleted at once, and no repo file was affected.

The `_curses` group is complete. Next: the PR from `n6` to `main`, then `_ctypes`.

### 2026-12-05 R2-01 ticket 0: environment and baseline

Branch `r2` was cut from `main` (ab3dad6, which holds all of N6). The plan is `work/r2_01_plan.md` (dd4881a), with the owner's answers in section 9. Facts are in `work/r2/env.md`.

**Rust:**
- The lead installed Rust in WSL with rustup, owner-approved: stable 1.100.1, minimal profile, `--no-modify-path`. `~/.bashrc` and `~/pyjvm-env.sh` are unchanged; call `~/.cargo/bin/cargo`.
- Windows has 1.100.0 (msvc, link.exe).
- The scratch dependency-free cdylib built offline on both: 2.5 s on Windows (`t0lib.dll`), 0.56 s in WSL (`libt0lib.so`, cc 13.3.0).

**Baseline on dd4881a:**
- **Slots:** A and B are at dd4881a on both OSes.
- **W-min:** 36/36 cases, methodsize 6728 with 0 over 8000.
- **K-min** (`javac methodsize new lmin`): passes, with lmin 26 PASS and 1 version-gated SKIP.
- **`test_licenses`:** 4 passed on both OSes.
- **Against the c1 base passlists:** they match, plus the sqlite3 and curses cases.
- **Slow test:** `test_import_runtime` took 870 s on Windows, against 385-477 s in the sqlite3 ticket 9 runs. The cause has not been looked into.
- **Crashes:** no hs_err file appeared.
- **Slot B cleanup:** Windows slot B had stale uncommitted changes equal to a8fa59f, and they were discarded.

The common brief is `E:\pyjvm-work\r2\brief_common.md`.

### 2026-12-05 R2-01 ticket 1: JVM spike

The results are in `work/r2/spike.md`, one row per item per OS, Windows and WSL. No stop condition fired.

**What held on both OSes:**
- Load, downcall and upcall work with `Arena.global()`.
- On Linux, a `0600` library in a `0700` directory loads.
- On Windows, moving a file onto a loaded DLL throws `AccessDeniedException`, and the target stays intact. The verify-and-use-the-winner step worked for 8 real losers in the 8-JVM race, with no partial or temp file left.
- **JDK 25 texts:**
  - Without the flag, the warning is 4 `WARNING:` lines, once per process.
  - With `--illegal-native-access=deny`, the call throws `IllegalCallerException: Illegal native access from an unnamed module (<url>)`.
  - The manifest attribute `Enable-Native-Access` is honoured under `java -jar`.
- The whole runtime boots from one jar (564 entries).
- A CRLF `Cargo.lock` is accepted by `--offline --locked`.
- `-Dos.arch` and `-Dos.name` are read back. `os.name` is `Windows 11`.

**Two findings changed the plan** (section 1 amendments A1-A7):
- **Non-ANSI paths on Windows:** a path outside the ANSI code page does not load. The loader now raises a clear `Failure`, and the cache root skips such a path.
- **Truncated library on Linux:** loading a truncated `.so` crashes the JVM with SIGBUS. That is the only hs_err file, and it was deliberate. A full-hash check before every load from the cache is now an invariant.

**Lead default:** making the copy in `vendor_sqlite.py install` atomic is a follow-up after R2-01 (plan Q11).

### 2026-12-05 R2-01 ticket 2: Rust workspace, build tool, test library

Commit 20e8d79 on `r2`, after two Opus review rounds.

**What it adds:**
- **`rust/` workspace:** the member `pyjvm-testlib` (a dependency-free cdylib exporting abi, add, sum, apply and bump), a committed `Cargo.lock`, `rust/.gitattributes`, and `/rust/target/` in `.gitignore`.
- **`tools/native_build.py`** (locate, build, test):
  - cargo and the toolchain version queries run `--offline --locked`, with cwd set to the workspace;
  - entries are `rust-<crate>-<key>` in the native cache;
  - the key covers the sources, the toolchain versions, and RUSTFLAGS, CARGO_ENCODED_RUSTFLAGS, RUSTC, RUSTC_WRAPPER and CARGO_BUILD_*;
  - publishing never deletes a complete entry; an entry without its library is moved aside and replaced;
  - cache write failures give a `BuildError` message.
- **Tests:** `tests/test_native_build.py` has 16 tests and passes 3 runs alone on Windows and WSL. `tests/test_licenses.py` gains a Rust SPDX test.

**Gates:** W-min (14 cases) and K-min javac/methodsize passed on the first version; no runtime file changed. No hs_err file appeared.

**Accepted residuals:**
- a short window with no entry when two processes rebuild the same damaged entry at once;
- an un-removable `.damaged-*` directory is not cleaned later.

### 2026-12-05 R2-01 ticket 3: NativeLoader core and probe (the loader slice is done)

Commit 61a0e61 on `r2`, after one Opus review round.

**What it adds:**
- **`runtime/pyjvm315/runtime/NativeLoader.java`** (JDK imports only):
  - the platform tag with the `os.name` prefix rule;
  - `locate`, which returns `null` only for an absent resource;
  - `open` through `Arena.global()`, where the native-access deny case becomes a `Failure`;
  - the A1 code-page check on Windows;
  - a memo that never stores a failure;
  - `PYJVM_NATIVE_TRACE=1`.
- **Probe:** `tests/native/NativeLoaderProbe.java`.
- **Tests:** `tests/test_native_loader.py` has 17 tests and passes 3 runs alone on Windows and WSL.

**Gates:**
- W-min (14 cases) and K-min (javac, methodsize, lmin) pass.
- methodsize is 6742 with 0 over 8000.
- `test_import_runtime` took 304 s on Windows.

**Review fixes:** five low findings were fixed.
- `unloadable` is private.
- `expected()` falls back to the resource name like `Sqlite3Native`.
- The probe's `twice` mode no longer throws an NPE.
- Every flagged probe run checks for no `WARNING:` line.
- The probe's `open` mode no longer strips the path.

**Status:** no hs_err file appeared. linux-aarch64 and macos-aarch64 are not exercised. `_ctypes` step 0 may start from here.

### 2026-12-05 R2-01 ticket 6: CI for Rust and the four platforms

Commit 130ed29 on `r2`. The Opus review found no defects.

**`.github/workflows/native.yml`:**
- **Job `loader`:** ubuntu-24.04, ubuntu-24.04-arm, macos-latest and windows-latest, with fail-fast off and a timeout on every step.
- **Non-blocking rows:** the arm and macOS rows use `continue-on-error`, per owner answer Q7.
- **Steps:** toolchain versions, pytest, platform-tag assertion, `native_build.py test` and `build`, then the loader and build tests with `PYJVM_REQUIRE_RUST=1`.

**`compatibility.yml`:** the smoke tests set `PYJVM_REQUIRE_RUST=1`.

**Checked locally:** every step was rerun by hand on Windows and WSL, 33 passed each.

**Only CI can show:** whether the arm64 image has cargo, macOS, and the run itself. These are read on ticket 7's pull request.

Ticket 4 (the extraction cache) is in progress in slot A.

### 2026-12-05 R2-01 ticket 4: extraction cache

Commit e01520f on `r2`, after one Opus review round. New file `runtime/pyjvm315/runtime/NativeLibCache.java`.

**How the cache works:**
- **Roots:** `PYJVM_NATIVE_CACHE` first, with no fall-through, then `~/.cache/pyjvm-native`, then `<tmpdir>/pyjvm-native-<user>`.
  - On POSIX every root must pass the trust check: owned by the user, not a link, not group- or world-writable.
  - On Windows, a root outside the code page is skipped.
- **Writing:** entries are `extracted/<sha32>/<file>`, written to a temp file in the same directory and moved atomically.
- **Loading:** every cache path is returned only after a full size and SHA-256 check. The truncated and altered-file tests show no crash.

**Tests:** three runs alone and 10 race loops pass on Windows and WSL. On Windows a move onto a held DLL fails, and the code verifies the existing file and uses it.

**Gates:** W-min and K-min pass. methodsize is 6764 with 0 over 8000. No hs_err file appeared.

**Push blocked:** pushing `r2` (from ticket 6 on) is rejected because the GitHub login lacks the `workflow` scope. It waits for the owner to grant that scope (`gh auth refresh -h github.com -s workflow`, then `gh auth setup-git`).

### 2026-12-05 R2-01 ticket 5: `_sqlite3` on the shared loader

Commit 79a80e5 on `r2`. The Opus review found no defects.

**Change:** the vendored branch of `Sqlite3Native.load` now goes through `NativeLoader.locate` and `expected`, and the four private path helpers are deleted. A `NativeLoader.Failure` becomes `_sqlite3: <text>`. Every other message and trace text is unchanged, and the `PYJVM_SQLITE3` override still bypasses the loader.

**Tests:**
- New `test_vendored_from_jar`: a jar build extracts to the cache, a second run reuses the same path, and a bad `PYJVM_NATIVE_CACHE` gives an ImportError. The before-import and in-place tests are extended.
- The loader file passed three runs alone on each OS (Windows 15 passed; Linux 14 passed, 1 Windows-only skip).
- Core, callbacks and threads: 55 passed and 2 xfailed on each OS.

**Gates:** W-min 36/36 and K-min pass, methodsize 6760 with 0 over 8000. No hs_err file appeared.

**Review notes left as is:**
- No test checks a vendored run's class-load log for `Posix*` on Windows.
- An unusual class-tree URL now gets the loader's "cannot use <url> as a file" text.

**Push still blocked:** `r2` waits for the `workflow` scope on the owner's GitHub login.

### 2026-12-05 R2-01 ticket 7: documentation and R2-full

Committed on `r2` after one Opus review round, which found six doc findings; all are fixed.

**Docs:**
- `JVM_BACKEND.md` has a new section, "Native library loader (R2-01)".
- The sqlite3 sentence about jars now states what ticket 5 measured.
- README, NATIVE_EXTENSIONS_PLAN, the ROADMAP M1 row, `work/ctypes_plan.md` (question e answered) and `work/native_modules_plan.md` say R2-01 is done, pending the pull request's CI run.
- The status files are untouched, since no module's importability changed.
- The checkpoint is `work/r2/checkpoint_final.md`.

**R2-full on d2c2412:**
- **Linux:** pytest 431 passed, 28 skipped, 2 xfailed. Lanes 476/3/3, 462/2/18 and 453/2/27. Strict 808 PASS, with 32 of 32 units fresh.
- **Windows:** pytest 267 passed, 195 skipped, 2 xfailed. The one extra skip is the POSIX-only permissions test. Lanes 479/0/3, 464/0/18 and 455/0/27.
- **Comparison:** `compare.py` problems 0 on all six lane runs (rerun by the lead), and no conformance line changed.
- **methodsize:** 6760 methods, largest 7089 bytes, 0 over 8000.
- A Haiku agent rechecked every number from the raw logs in `E:\pyjvm-work\r2\t7\`.

**Not done:**
- The push and the pull request to main are blocked because the owner's GitHub login lacks the `workflow` scope.
- Not yet run, because they wait on that PR: the four `native / loader` CI jobs, aarch64 and macOS (U2), and CI on this branch at all (U3).
- Also open: U13 (one 870 s `test_import_runtime` run, never investigated), the atomic `vendor_sqlite.py install` copy (Q11) and R1-01.

### 2026-12-06 R2-01: workflow files held back; merged without CI

The owner's GitHub token lacks the `workflow` scope, and Actions storage is used up for now, so the CI jobs cannot run. The owner asked to merge and push without the workflow changes.

**What changed:**
- `git filter-branch` removed ticket 6's two workflow edits from the unpushed `r2` commits. These were the new `.github/workflows/native.yml` and the `PYJVM_REQUIRE_RUST: "1"` line in `compatibility.yml`.
- Every other file is identical.
- The original history, with the workflow files, is kept on the local branch `r2-with-workflows` (tip 2da6039).

**To restore later:** once the scope is granted and Actions has space, run `git checkout r2-with-workflows -- .github/workflows`, then commit and push.

**Still to do:**
- Until then, the four `native / loader` jobs (U2, U3) have never run.
- The docs' "pending the pull request's CI run" wording still applies.

### 2026-12-06 N6 `_ctypes`: plan, owner answers, ticket 0

**Branch `ctypes`** was cut from main after R2-01 merged (PR #46). The Fable plan is `work/n6_ctypes_plan.md`: 21 tickets.

**Owner answers:**
- Commit `rust/vendor/` whole.
- Prebuilt helpers go in the git-ignored `prebuilt/native/<tag>/`. Releases cover windows-x86_64 and linux-x86_64 for now.
- No complex types.
- The lead stops after ticket 14 and asks the owner whether to continue.
- Download policy: development may download what it needs; end users download nothing beyond pyJVM.

**Ticket 0** is done in three commits (fd84cb1, 4b22698 and 010e95d).

- **Staging and evidence:**
  - the skeleton crate `rust/pyjvm-ffi` and the licence tests for vendored crates;
  - CPython reference outputs on both OSes and three lanes;
  - 140 lane rows.
- **Fetches by the lead:**
  - `rust/vendor/`: libffi-sys 4.2.4 (libffi 3.6.0), cc 1.13.0, find-msvc-tools 0.1.17 and shlex 2.0.1. 548 files, 6.6 MB, all MIT OR Apache-2.0.
  - PyPy `release-pypy3.12-v8.1.1` (332f95ac), sparse-cloned outside the repo to `E:\pyjvm-work\n6\ctypes\src\pypy`. Its 11 `_ctypes` files are kept pristine under `work/n6/ctypes/src/pristine/`.
- **Vendor checker:** `check_vendor.py` had two false positives, fixed: libffi's DejaGnu `.exp` scripts, and a licence declared in `Cargo.toml`.
- **Checks:**
  - The baseline equals R2-full on both OSes.
  - `cargo metadata --offline --locked` exits 0 on both OSes.
  - `test_licenses` 6 passed on both OSes.
  - WSL has make, cc and ar.
- **Step 8 stopped:** PyPy uses 5 internal names that the plan did not cover, plus a `getfunc` bridge. The planner resolved them in plan section 1.9 (B1-B11), with no new owner question:
  - `raw_address` and `write_unraisable` move to `_pyjvm_rawffi`;
  - `bufferable = object`;
  - `types.GenericAlias` replaces PyPy's own;
  - `_rawffi.exit` is dropped;
  - an int `_handle` plus `CDLL.fromhandle` replaces the bridge.
- **Not reviewed by Opus:** ticket 0 changed no runtime code.

Next is wave B: ticket 1 (native spike, Opus) and ticket 2 (Python spike).

### 2026-12-06 N6 `_ctypes` tickets 1 and 2: the spikes

**Ticket 1, native spike (b4b0a44):**
- **Build:** libffi-sys 4.2.4 builds offline on both OSes. Windows takes about 2 s (`cl`/`ml64` through find-msvc-tools, CRT `-MD`). Linux takes about 6 s (configure and make, no autotools).
- **Exports and glibc:** only the 17 `pyjvm_ffi_*` names are exported. The Linux helper needs GLIBC_2.38.
- **Checks:** Windows 47 checks, 0 differences. On Linux, everything matches except packed structs passed by value: wrong results and one JVM crash (hs_err kept in `E:\pyjvm-work\n6\ctypes\t1\logs`). CPython 3.13-3.15 on the same machine behave the same, because of how libffi classifies them.
  - **Lead decision:** accept as CPython parity. No refusal is added, the limit is documented, and no case exercises it.
- **Error codes:** the Windows last error is overwritten between FFM calls (19 of 20,000), so it moves only through the helper. errno was not overwritten.

**Ticket 2, Python spike (4d743a8):**
- The pristine PyPy `_ctypes` package runs on a pure-Python fake, and CPython's `import ctypes` completes on it on both OSes.
- **Cold import:** 38-123 s (warm about 0.6 s), so new ticket 10b precompiles the package at build time.
- **Runtime gaps:**
  - G2 (metaclass `__mul__`), G3 (`slice.indices`), G4 (`__module__`) and G8 (`readinto`/`pack_into` ignore `__buffer__`) go to ticket 9;
  - G6/G7 (Windows `sys.dllhandle`, `nt._LOAD_LIBRARY_*`) go to ticket 6;
  - G1 (a `PyRuntime.importNative` hook) goes to ticket 10;
  - G5 (compiler, nested lambda) is left open.

**Plan:** the planner folded both spikes into plan section 1.10 (C1-C7), and 13 tickets are amended.

**Owner question Q9:** the glibc 2.38 floor for the Linux helper. Assumed accepted and documented.

Next is ticket 3: the helper crate and the build tooling. Tag `pre-n6-ctypes` was set at this point.

### 2026-12-06 N6 `_ctypes` ticket 3: the pyjvm-ffi helper and its build tooling

Committed on `ctypes` after one Opus review round, with two low findings fixed.

**`rust/pyjvm-ffi`:** exports exactly the 17 `pyjvm_ffi_*` names over the vendored libffi 3.6.0.
- **Descriptors:** cif and struct descriptors.
- **Calls:** errno and the Windows last error are swapped only through the flag bits, in the same order as CPython's `callproc.c`.
- **Closures:** `closure_free` is not safe against a closure that is still running, so ticket 8 must order the two.

**`tools/native_build.py`:**
- New `install`, `key_material`, `dist` and `glibc_floor`.
- Copies are atomic.
- A prebuilt tree without a matching `.sha256` is refused whole.
- `SubprocessError` becomes `BuildError`, so `install` always returns a reason.

**Runtime build:**
- `build_runtime` puts the helper into `pyjvm315/runtime/native/<tag>/`, or prints the notice.
- `selfhost.build_key` now hashes the runtime `.py` and `.bin` files and the ffi key material.
- `dist` writes `glibc: GLIBC_2.38` on Linux.
- THIRD_PARTY_LICENSES section 4 covers libffi and the four vendored crates.

**Tests:**
- New `tests/test_ctypes_helper.py`.
- `test_native_build`: `_copy_workspace` skips only the top-level `target/`.
- `test_sqlite3_vendor`: three tests stub the helper, since `build_runtime` now always creates `native/`.
- Each changed file passed three runs alone on both OSes.

**Gates:** W-min and K-min pass, methodsize 6760 with 0 over 8000, no hs_err file.

**Warning for tickets 4-8:** once `prebuilt/` exists (after `native_build.py dist`), `install` and `key_material` use it, and edits to `rust/pyjvm-ffi` stop reaching runtime builds without any message. Delete `prebuilt/` while developing the helper.

**Owner question Q9 is still open:** the glibc 2.38 floor.

### 2026-12-06 N6 `_ctypes` ticket 4: the `_pyjvm_rawffi` core

Committed on `ctypes` after two Opus fix rounds.

**New runtime classes:**
- **CtypesNative:** loads the helper on first import; the trace line is `pyjvm: _ctypes helper <path> abi=1`.
- **CtypesMem:** raw blocks.
  - A Cleaner frees owned blocks, and a block is freed only once.
  - Freeing a borrowed block raises RuntimeError.
  - Every raw access holds a `reachabilityFence`.
- **CtypesCodes:** the type codes for each OS, including Linux's x87 `long double`.
  - `store` is split into `convert` then `write`, so a `__index__`, `__float__` or `__bool__` that frees or resizes the block cannot make the store write into freed memory.
- **CtypesRawArray** with memoryview support through the new PyWritableBytes.
- **CtypesRawModule:** string helpers, the weak handle table, errno and last error (only through the helper), `raw_address` and `write_unraisable`.
- **Empty shells:** CtypesRawStruct, CtypesDl, CtypesCall and CtypesCallback, for tickets 5-8.

**Existing files edited:** ImportSupport, PyByteArray, PyMemoryView and IoUtil, the three edits of plan 1.5. Ticket 9 still owns the `__buffer__` work in IoUtil (G8).

**Review findings, fixed:**
- **Medium, Cleaner race:** with no reachability fence, a temporary array could be freed during a copy.
- **Defect, convert-then-free:** the address was read before the value was converted.
- Two of the new slice checks are only regression guards: the slice path already converted before reading the address.

**Known deviation:** `memoryview(raw).obj` returns the Java block until ticket 16, which owns PyMemoryView.

**Tests and gates:**
- `test_ctypes_raw` passes 3x on both OSes, and the 3.13, 3.14 and 3.15 lanes all ran in WSL.
- W-min and K-min pass (before the fix rounds, which touched only Ctypes* classes).
- methodsize 6932 with 0 over 8000; no hs_err file.

Next is wave E: ticket 5 (structures) and ticket 6 (library loading, `sys.dllhandle`). Owner question Q9, the glibc 2.38 floor, is still open.

### 2026-12-06 N6 `_ctypes` ticket 6: library loading and `sys.dllhandle`

Committed on `ctypes` after one Opus fix round.

**New classes:** CtypesDl, PosixCtypesDl and WindowsCtypesDl.
- `dlopen` and `LoadLibrary` return int handles.
- `dlsym` exists on POSIX only.
- Linux gets `dllist`, through `dl_iterate_phdr`.
- `alt.CDLL.fromhandle` gives a borrowed library: nothing ever closes a handle it did not open.
- Windows ordinals are masked `& 0xFFFF`, as CPython does.

**`sys.dllhandle`:** set on Windows only, as the JVM's module handle through `WindowsNative.jvmModuleHandle`. `nt` gains the two `_LOAD_LIBRARY_SEARCH_*` constants (G7).

**Tests:**
- They live in the new `tests/test_ctypes_dl.py`, a lead decision, so they don't conflict with ticket 5. The plan's section T6 of `test_ctypes_raw.py` is not used.
- New case `ctypes_dllhandle`.

**Review fixes:** two test weaknesses, a handle-survival check that could not fail and missing-library checks with no else branch, plus ordinal masking, `dlsym` limited to POSIX, and one duplicated helper.

**Recorded for later:**
- `FormatError()` reads ctypes' saved last-error copy, not the live `GetLastError`. This goes to ticket 20's docs.
- Plan amendments were added to tickets 7 and 20.

**Gates:** `test_ctypes_dl` 3x on both OSes; the case passes on three lanes on both OSes; K-min and W-min pass; methodsize 6987 with 0 over 8000.

### 2026-12-06 N6 `_ctypes` ticket 5: structures and aggregate descriptors

Committed on `ctypes` after one Opus fix round. Wave E (tickets 5 and 6) is done.

**CtypesRawStruct:**
- All three Structure forms, nested structs and arrays, and a writable `memoryview`.
- Bit-fields follow CPython's `cfield.c`.
  - `?` and `v` bit-fields use the whole storage unit, as CPython does. PyPy keeps the field's own bits, so this is a deliberate departure from PyPy.
- The libffi descriptor follows CPython's `stgdict.c` for each lane.

**Review fixes:**
- `?`/`v` bit-fields: medium.
- An overflow-safe layout fit check: low. A huge offset could have caused a wild read.
- A temporary-shape use-after-free in one test: low.
- `_cif_status` now raises MemoryError: low.

**Open items:**
- A `v` field reads back the raw short, not a bool. Tickets 11 and 13 must convert it.
- `get_ffi_type` and the Windows packed by-value call moved to ticket 7, recorded in the plan.

**Gates:**
- The T5 tests pass 3x on both OSes.
- W-min and K-min pass, but only before the fix round, which changed only CtypesRawStruct and the tests.
- methodsize 7001 with 0 over 8000.
- Tickets 5 and 6 were gated separately. Ticket 7 is the first run of the two combined.

Next is wave F: ticket 7 (the call engine, Opus) and ticket 9 (runtime gaps).

### 2026-12-06 N6 `_ctypes` ticket 7: the call engine

Committed on `ctypes` after one Opus fix round.

**New code:** CtypesCall and CtypesCallArgs.
- **Calls:** every scalar type, pointers, `bytes`/`str`, structs by value, and variadic calls.
- **Arguments:** each call converts every argument before it reads any address, and is fenced until it returns.
- **Results:** read with ffi_arg widening.
- **Cif cache:** immutable once published.
- **errno and last error:** these move only through the helper's flag bits (C2).
- **`bytes` copies:** a `bytes` argument's native copy is owned by that `bytes` object, through a weak identity map and a Cleaner. Pointers that the callee returns into it stay valid, as on CPython.
  - The review found the first version freed these copies after each call, which left those pointers dangling.
- **`str` copies:** these last one call.
- **pyjvm-testlib:** gains echo functions and the packed P5. Its Rust test is gated to Windows (C1).

**For ticket 14 (recorded in the plan):**
- The vendored `function.py:466/482` must pass `flags=self._flags_` to `getfunc`. Until then, `use_errno` and `use_last_error` don't work through `import ctypes`.
- More than 1024 arguments raises TypeError when the FuncPtr is made. CPython raises ArgumentError at call time.

**For ticket 20's docs:** a callee writing into a `bytes` argument changes the copy, not the object.

**Gates:**
- T7 passes 3x on both OSes, and the 8-thread test 13 more times.
- K-min and W-min pass. This was the first combined run of tickets 5 and 6, before the fix round, which touched only Ctypes* classes, the tests and pyjvm-testlib.
- methodsize 7150 with 0 over 8000.

**Ticket 9 (runtime gaps) is still in its fix round.** Its G3 (`slice.indices` as a method) needs one line in `TypeSlots.java`, which the permission classifier refused for the implementer. That is waiting on the owner.

### 2026-12-06 N6 `_ctypes` ticket 9: runtime gaps G2, G3, G4, G8

Committed on `ctypes` after one Opus fix round.

**The four gaps:**
- **G2, metaclass `*`:** PyRuntime.mul gains `classMul`, which follows CPython's `binary_op1` for class operands. It runs after every fast path, and `int * int` speed is unchanged.
- **G3, `slice.indices`:** a new SliceMethods class.
- **G4, `type()` `__module__`:** set from the caller's globals, only when the namespace has none.
- **G8, buffers:** `readinto`/`fill`, `struct.pack_into`, `os.readinto` and the socket `recv_into` functions accept writable exporters through a new `BufferProtocol.acquireWritable`, and release the view on every path.

**G3 is only half done:**
- `s.indices(...)` as a method call needs one line in `TypeSlots.java`: `add(PySlice.class, SliceMethods::call);`.
- The permission classifier refused that edit for the implementer, because the file is outside the ticket's list. So it waits for owner approval.
- Until then, the case `ctypes_runtime_gaps` calls `getattr(s, "indices")(...)`.

**Left as is:**
- `os.readv` does not exist in pyJVM; C4 assumed it did. It was not added.
- `MyInt(3) * A` still passes a plain int to a metaclass `__rmul__`. This is harmless for ctypes.
- BytesIO and buffered `readinto` still say `argument 1` where CPython says `argument`.

**Gates:** the case passes on three lanes on both OSes; K-min and W-min pass; methodsize 0 over 8000.

Next: ticket 8 (callbacks) is running. Then ticket 10 (the package) and ticket 10b.

### 2026-12-06 N6 `_ctypes` ticket 9 follow-up: `slice.indices` as a method

The owner approved the one TypeSlots.java line: `add(PySlice.class, SliceMethods::call);`. `s.indices(n)` now works as a method call, and G3 is complete.

The case `ctypes_runtime_gaps` uses the method form again, and keeps one `getattr` form. CPython output is unchanged on all three lanes, apart from that added item.

Gates on Windows: javac is clean, methodsize shows 0 over 8000, and the case passes on 3.13, 3.14 and 3.15.

### 2026-12-06 N6 `_ctypes` ticket 10: `import ctypes` works

Committed on `ctypes` after one Opus fix round.

PyPy's `_ctypes` (release-pypy3.12-v8.1.1) is now served as a builtin package, `runtime/pyjvm315/runtime/ctypes/`. The generator is `E:/pyjvm-work/n6/ctypes/t10/mk_pkg.py`; its patch table produces `PATCHES.md`.

`import ctypes` works on 3.13, 3.14 and 3.15 on both OSes.

Speed on 3.15:
- Cold import takes 104 s on Windows and 69 s on Linux.
- Warm import takes 0.6 s.
- Ticket 10b, which bundles the compiled package in the build, must bring the cold time under 10 s.

Gaps the cases filter out, now owned by ticket 13 (plan amendment):
- Runtime gap G9: a metaclass MRO leaves out `type`.
- PyPy's `StructOrUnion` middle classes show up in the MROs.

Differences that stay, listed in PATCHES.md:
- `_ctypes` has a visible `__path__`.
- Its submodules show up as attributes. On 3.14+, `from _ctypes import pointer` succeeds where CPython fails.

Ticket 20 docs note: while one thread runs the cold `_ctypes` import, a second thread importing directly from `_ctypes` can see the half-built module. CjkSource has the same pattern.

Ticket 8 (callbacks) is in its first fix round: struct arguments must be copied, and `long double` callbacks need tests. It found two pyJVM comprehension bugs, written up in `E:/pyjvm-work/n6/ctypes/t8/runtime_bugs.md`:
- a generator inside a list comprehension raises a NameError for a free variable;
- a comprehension's result stays alive after `del`.

### 2026-12-06 N6 `_ctypes` ticket 8: the callback engine

Committed on `ctypes` after one Opus fix round.

**What it does:** CtypesCallback builds one FFM upcall stub per process, with libffi closures through the helper. Nothing escapes into native code. Arguments and results:
- Structure arguments are copied into owned instances, as CPython does.
- Results are widened through `ffi_arg`.
- `long double` uses x87 on Linux.

**Divergences accepted in review:**
- Pointer arguments arrive at the upcall as `JAVA_LONG`.
- Structure results are accepted.
- A call to a freed callback zeroes the result without a report.
- Three test-only hooks are listed in plan 1.5: `_live_closures`, `_callback_map_size` and `_invoke_upcall`.

**Moved to ticket 15:**
- `use_errno` sync so that `ctypes.get_errno()` inside a callback sees C's errno;
- copying pointer arguments;
- `c_void_p` returning `None`.

**Two pyJVM runtime bugs found, not fixed.** They are written up in `E:/pyjvm-work/n6/ctypes/t8/runtime_bugs.md`, with repro files beside it:
1. A generator inside a list comprehension raises `NameError: free variable 'k'`.
2. A list comprehension's result stays alive after `del`.

They need an owner; they are candidates for a runtime-gaps ticket.

**Gates:** T8 passes 3x plus 10 thread/cycle repeats on both OSes; K-min and W-min pass (measured at 196dee7, before ticket 10).
- After the rebase onto ticket 10 the combination was not rerun.
- Tickets 11 and 12 run the combined gates.

Next: ticket 10b (the bundled compiled package) is running in slot B. Then tickets 11 and 12.

### 2026-12-06 Owner decisions: Q9 (glibc floor); os.uname is not open

**Q9, decided: document it.** The prebuilt Linux `_ctypes` helper's minimum is glibc 2.38, documented as is. Release helpers are not built on an older-glibc system. On an older glibc, `import ctypes` gives the helper's load error, and the rest of pyJVM works. Ticket 20 writes this into `JVM_BACKEND.md`. The plan's open question 9 records the decision.

**`os.uname` is not a gap.** The N3 note that pyJVM has no `os.uname` is out of date. C1 ticket 3 (fbcb06b, 2026-12-01) added it on POSIX: libc `uname` and `posix.uname_result`, with case `os_uname_mkfifo`. Windows correctly has none, as in CPython. No ticket is needed.

### 2026-12-07 N6 `_ctypes` ticket 10b: the ctypes package is precompiled; new ticket 10c

Committed on `ctypes`. The Opus review found no correctness bugs.

**What changed:**
- `build_runtime` precompiles the 13 package files into `.cls` entries.
- `ClassCache.bundle` serves them only for an exact source digest, mode exec and optimize 0.
- The package's own modules import in 0.04-0.08 s. The bundled bytes are identical to the self-hosted compiler's.

**Cold import:** the 10 s gate was not met as worded.
- A release build's cold whole-process `import ctypes` takes 47-64 s, because the stdlib modules it imports compile in the JVM.
- With a full stdlib jar it takes 13.3-13.7 s (Windows 3.15, review measurement).
- Owner decision: the gate is re-scoped, and the whole-process time is reported, not gated.

**Owner rule (2026-12-07): every shipped jar is precompiled.** No Python source pyJVM ships may compile on a user's first run. That covers the stdlib jar, the frozen importlib/jarimport modules, the `cjk` package and any later runtime `.py`.

New ticket 10c (Opus) implements this:
- `build_runtime` produces and ships the stdlib jar, found without an environment variable;
- the frozen modules and `cjk` are bundled;
- the build fails on any shipped `.py` without a class;
- the gate is a cold `import ctypes` under 10 s on both OSes and all lanes.

10c blocks nothing and runs when a slot is free. Details: `work/n6/ctypes/import_cost.md`.

Next: tickets 11 (simple types) and 12 (pointers and arrays) in parallel.

### 2026-12-07 N6 `_ctypes` ticket 12: pointers, arrays, memory functions

Committed on `ctypes` after two Opus fix rounds. The case `ctypes_pointers_arrays` passes on three lanes on both OSes, and K-min and W-min pass.

**What it adds:**
- Pointers: NULL access raises instead of crashing the JVM.
- Pointer types on 3.14+: `__pointer_type__` lives in the type's own `__dict__`, so user registration, `_pointer_type_cache` and POINTER agree, and gc frees a type together with its pointer type. Two small differences remain, listed in PATCHES.md.
- Arrays follow `resize`.
- Indexes go through `__index__`, with the per-lane texts.

**Moved to other tickets (plan amendments f773687):**
- Ticket 14: function.py swallows exceptions from the `_cast_addr`/`_string_at_addr`/`_memoryview_at_addr` helpers, so `cast(arr, c_int)` returns 0 instead of raising.
- Ticket 16: memoryview has no `toreadonly`.
- Ticket 20: runtime gaps:
  - the "numeric operand required" text;
  - bool lacks `__index__` on its type;
  - property-subclass `__delete__` is ignored;
  - class setattr/delattr skips metaclass data descriptors.

**For ticket 11 (running):** probe_B rows in basics.py/primitive.py, including `sizeof` after `resize`.

During development, hs_err files came from the implementer's own NULL and address-1 probe rows. Those rows are removed, and none is left in the tree.

### 2026-12-07 N6 `_ctypes` ticket 11: simple types, values, error texts

Committed on `ctypes` after two Opus fix rounds. The new case `ctypes_simple_types` and ticket 12's `ctypes_pointers_arrays` match CPython on 3.13, 3.14 and 3.15 on Windows and Linux. W-min and K-min pass.

**What it adds:**
- primitive.py is rewritten: every simple type code per lane, values and truncation, byte-swapped variants, the c_char_p/c_wchar_p/c_void_p rules, the C5 owned copies, and from_param with CPython's cparam repr.
- byref returns an opaque CArgObject. It refuses `.contents`, indexing, `sizeof` and `addressof` with CPython's texts.
- Field and array-item stores use the value setter for z/Z/P types, and CPython's "incompatible types" text for another ctypes type.
- The shared error texts are `basics.text_*` functions. There is no `_texts` submodule.

**Moved to other tickets (plan amendments 55e242a, f1aba90):**
- Ticket 14:
  - function.py:523 drops the from_param result before the `_string_at_addr` call reads the copy's address. A GC in that window would free it. Found by reading the code; not reproduced.
  - `from_param(None)` must return None. That needs a guard in `_convert_args_for_callback` first.
- Ticket 15: its callback texts go in function.py, because basics.py belongs to ticket 16.
- Ticket 20:
  - `float(2**2000)` gives inf instead of OverflowError;
  - the ctypes metaclass names itself 'type' in error texts.

**Next:** the ticket 10c review is running. Then tickets 13 and 14; the lead stops after 14 to ask the owner.

### 2026-12-07 N6 `_ctypes` ticket 10c: every shipped jar is precompiled

Committed on `ctypes` after two Opus fix rounds. This implements the owner rule that no shipped Python source compiles on a user's first run.

**What changed:**
- `build_runtime` now builds a per-lane stdlib jar (`pyjvm315/runtime/stdlib/stdlib<lane>.jar`, 7-8.5 MB).
- It bundles the frozen importlib/jarimport modules, `_typing` and `cjk` through ClassCache.
- The build fails on any shipped `.py` without a class.
- The runtime finds the jar beside its own classes with no environment variable, and serves an entry only for an exact source digest, lane and build key.

**Results:**
- Cold, empty-cache `import ctypes` takes 0.5-0.6 s, down from 51-77 s; cp932 takes 0.3-0.5 s, down from about 25 s. Both OSes, all three lanes.
- No shipped source prints a cache miss.

**Where the stdlib build cache lives:**
- Normal builds use `PYJVM_STDLIB_CACHE`, or by default `~/.cache/pyjvm-native/stdlib-<lane>-<key>`, keeping the 4 most recent.
- Tests (`tests/conftest.py`, `test_selfhost._env`) and `wmin.ps1`/`kmin.sh` use `<repo>/.pyjvm-cache/stdlib`, which is git-ignored.
- `/build/` is now git-ignored too.
- A full build with a cold stdlib cache takes 16-31 s; with a warm one, about 6 s.

`PYJVM_CACHE=off` still serves bundled classes: they are shipped, not cached.

### 2026-12-07 N6 `_ctypes` ticket 14: function calls at Python level

Committed on `ctypes` after two Opus fix rounds. The new cases (`ctypes_libc_calls`, `ctypes_windows`, `ctypes_posix`) and every earlier ctypes case pass on three lanes on Windows and Linux. W-min and K-min pass. No Java changed.

**What it fixes or adds:**
- PYTHONAPI helper exceptions now propagate.
- Converted arguments stay alive until the call returns.
- Bytes arguments hand C the copy owned by the bytes object itself, so a returned pointer (strchr, strtod's endptr) stays valid like CPython's.
- COM `this` is checked before any dereference; before, a bad `this` crashed the JVM.
- `from_param(None)` returns None.
- dlopen defaults to RTLD_NOW|RTLD_LOCAL.
- `_check_HRESULT` builds CPython's OSError args.

**New ticket 14c (plan 7844b34), memory safety:**
- pyJVM builds a new bytes object every time a literal is evaluated (`lit() is lit()` is False).
- So `libc.strtod(b"1.5x", byref(end)); end.value` reads freed memory after a gc.
- The fix is runtime constant identity per code object; a ctypes-local cache would leak.
- It should land before the ctypes group merges to main.

**Ticket 20 gets these runtime gaps (plan 3a87b1f):**
- the dlsym text;
- the os.RTLD_* names;
- an unbound COMError global on 3.13;
- typeMro with object mixins;
- `type.mro()`;
- the list IndexError text.

### 2026-12-07 N6 `_ctypes` ticket 13: structures and unions; stop point after tickets 13-14

Committed on `ctypes` after two Opus fix rounds.

**What it adds:**
- structure.py and union.py are rewritten.
- New `_cfield.py` (CField, buffer_info), `_layout_pyjvm.py` (ctypes._layout on 3.14+) and `_layout313.py`, which is PSF code with the marked 3.13 cfield.c/stgdict.c rules.
- The G9 runtime fix: the `__mro__` getter uses typeMro, so ctypes metaclass MROs include `type`.
- Memory safety:
  - 3.13 bit-field access stays inside the instance;
  - a union subclass whose inherited fields reach past its sizeof gets an allocation covering every field (Structure extent, Array minsize, the CtypesMem resize floor), while sizeof keeps CPython's value.

**Combined gates on tickets 13 + 14 (ad8f84e on 493e3ec), all PASS:**
- W-min;
- the 10 ctypes cases on three lanes on Windows (30/30) and Linux (30/30);
- the K-min core, old and L-min sets;
- methodsize 0 over 8000;
- no hs_err.

The WSL clone ~/pyjvm-n5-A had lost .venv314/.venv315; the gate agent recreated them offline with uv.

**Stop point:** the plan has the lead stop after ticket 14 and ask the owner whether to continue.

**Left in the plan:**
- 14c: constant identity, a memory-safety fix for bytes literals passed to ctypes;
- 15: callbacks and `dllist`;
- 16: buffers and memoryview;
- 17-20;
- then the group PR from `ctypes` to main.

### 2026-12-07 N6 `_ctypes` ticket 15: callbacks at Python level and `dllist`

Committed on `ctypes` after one Opus fix round; the reviewer's recheck resolved all three findings.

**What it adds:**
- Python-level callbacks in function.py: argument and result conversion, `report=` naming the user's callable, errno copying, SystemExit per lane, and the callback texts as `text_*` functions in function.py.
- `_ctypes.dllist` on Linux 3.14+.
- New case ctypes_callbacks.py; probe E has SystemExit rows and a non-greedy scrub, with its six outputs regenerated from CPython.

**Review fixes:**
- A C-called callback with a c_char_p/c_wchar_p restype now returns a live pointer. The converted result is kept for the life of the process, with CPython's "memory leak in callback function." warning.
- A failed callback returns a zeroed value of its restype, not None.

**Gates:** ctypes_callbacks and probe E pass on 315/314/313 on both OSes. The 11 ctypes cases pass on Linux on three lanes. methodsize shows 0 methods over 8000. No hs_err file appeared.

**Rule note:** the implementer wrote some files through Bash in its first round. The control-byte scan was clean, and the reviewer found no backslash damage.

**Open, for the ticket 20 amendment:** pyJVM's `len(None)` text is "object has no len(): NoneType"; CPython says "object of type 'NoneType' has no len()".

### 2026-12-07 N6 `_ctypes` ticket 16: buffers, pickling, audit events, PEP 3118 views

Committed on `ctypes` after one Opus fix round; the reviewer's recheck resolved every finding.

**What it adds:**
- `__buffer__` on every ctypes type, `from_buffer` (keeps the source alive; refuses read-only, non-contiguous and short buffers; keeps ticket 13's extent rule), `from_buffer_copy`, and pickling with CPython's refusals.
- Core memoryview support for ctypes views: a format string and shape, strided and reversed one-byte slices, union arrays, 0-dim item access, and `__getitem__`/`__setitem__`/`__len__`. `.obj` is the exporter only for ctypes views.
- Audit events: dlsym, call_function (3.14+), string_at, wstring_at, memoryview_at, get/set_errno and get/set_last_error. The plan amendment (d8abac7) moved them all to ticket 16.

**Review fixes:**
- A slice of a strided or reversed view ignored the stride, so `from_buffer` could place an object past the end of the buffer.
- The PEP 688 `memoryview(obj).obj` regression.
- Union arrays read bytes instead of items.
- The `__setstate__` texts.

**Gates (both OSes, PASS):**
- the 12 ctypes cases and the memoryview/buffer cases on 315/314/313;
- ctypes_buffers alone x3;
- W-min and K-min;
- test_ctypes_pyjvm.py (7 passed);
- methodsize 0 over 8000;
- no hs_err.

**Known differences, for ticket 20's docs:**
- strided slices of multi-byte items and a multi-dimensional cast raise NotImplementedError;
- call_function with paramflags out parameters passes the arguments as given;
- a Python-API call_function reports address 0.

**Probe F rows still differing, all outside ticket 16:**
- G5, the nested-lambda compiler defect;
- the 1.7 bytearray refusal;
- the runprobe `__main__` artifact;
- the 3.13 pickle wording, which comes from the runtime's pickle.

Probe C's "incomplete self" row is the G9 repr gap.

**Process note:** the implementer's Windows chain hung for about 90 minutes, because it dot-sourced RunLock.ps1 without setting `$work`. It was killed and the run repeated under the real lock.

### 2026-12-07 N6 ticket 14c: constant identity per code object

Committed on `ctypes` after two Opus fix rounds.

**What it changes:** constants are one object per code object, as in CPython. Equal constants merge within one compilation unit, and running the same code object twice shares its constants.
- Constants load through CONSTANT_Dynamic with the bootstrap in the new PyConstants.java.
- `fold_constant` follows CPython's per-lane folding rules and size limits; anything that raises is left to run time. A fold check of about 300 expressions against `dis` found 0 mismatches on 3.13/3.14/3.15.
- Literals of any size get one object: payloads are split across UTF8 pool entries.
- `()`/`b""` are shared singletons, which `tuple()`/`bytes()` now return too.

**Why:** a bytes literal passed to ctypes now keeps its native copy for as long as the code object lives. The strtod row passes an inline literal again, with gc and heavy allocation before the read.

**Review fixes:**
- large literals;
- folding (complex literals, concatenation, repetition, powers);
- the empty singletons;
- a compile failure on long non-BMP strings, caused by a chunk-size fast path that assumed 3 bytes per character.

**Gates (both OSes, PASS):**
- const_identity and the 11 ctypes cases on 315/314/313;
- full W-min and K-min;
- methodsize 0 over 8000;
- no hs_err.

**Startup (Windows, median of 5):**
- 3.15: hello 0.147 to 0.140 s, `import ctypes` 0.571 to 0.562 s;
- 3.13: hello 0.142 to 0.139 s, `import ctypes` 0.621 to 0.583 s.

The build and compiler keys changed, so caches rebuild once.

**Open, outside this ticket:**
- empty results of slicing or `*0` are new objects, where CPython uses the singletons;
- pyJVM `co_consts` does not list constants;
- 3.13 `~True` gives no DeprecationWarning;
- str constants are interned JVM-wide;
- runtime texts: `7//0` gives the 3.13 message on 3.14+; the unary-minus TypeError lacks quotes; `1 << -1` raises ZeroDivisionError instead of ValueError.

### 2026-12-07 N6 `_ctypes` ticket 17: consumers and status files

Committed on `ctypes` after one Opus review and a small fix round.

**What it adds:**
- The new case ctypes_consumers.py, which smoke-tests the stdlib modules that use ctypes.
- STDLIB_STATUS.md and the manifest, regenerated by tools/stdlib_status.py (lanes 3.13 and 3.15). The reviewer checked them byte-identical to what the tool renders.
  - Former `missing-native: _ctypes` rows now at smoke: 10 of 11 on 3.13, 11 of 12 on 3.15. ctypes on 3.15 is "imports" because the complex types are excluded.
  - Smoke counts: 453 to 462 on 3.13, 473 to 481 on 3.15.
- consumers.md, with the per-module notes.

**New blockers (reported, not fixed):**
- multiprocessing.sharedctypes needs `mmap`;
- `_pyrepl.windows_console` needs `unicodedata`.

**Gaps recorded for ticket 20 (plan amendment 7586da7):**
- pyJVM's sys.version has no "MSC v." part, so `find_library("c")` returns msvcrt.dll on Windows where CPython returns None.
- The missing-positional-argument text differs from CPython.
- `_ios_support` shows `runtime-error` only because stdlib_status.py's probe_one does not check whether CPython fails the same way.

**Gates:**
- ctypes_consumers plus the 12 ctypes cases on 315/314/313 on both OSes (39/39 each);
- K-min and W-min (3.15);
- test_stdlib_status and test_licenses (14 passed);
- no hs_err.

**Process note:** the lead's briefs had named `E:\pyjvm\work` as the run-lock directory. The real shared lock files live in `E:\pyjvm-work`, the same files WSL and wmin.ps1 use, so earlier agents' own Windows runs did not exclude those. brief_wave_k.md is corrected.

### 2026-12-07 N6 `_ctypes` ticket 18: threads, lifetime, stress

Committed on `ctypes` after one Opus review and a small fix round.

**What it adds:**
- tests/test_ctypes_threads.py: type-creation races, per-thread errno, loader races, a callback on a foreign thread during gc, a million short calls, closure release and keep-alive.
- A race fix: 16 threads making `c_int*7` (or POINTER on 3.13) could get up to 16 different types. A lock around the cache's setdefault now gives one type, as CPython does. The other races (POINTER on 3.14+, CFUNCTYPE, LibraryLoader) are unlocked Python code on CPython too and are left as they are.

**Results:**
- 10 loops on 3.15 on both OSes (about 1400 s each), and once on 3.14 and 3.13.
- A million calls: 60-74 us per call; live blocks back to 0 after the poll; heap flat at 0.1-0.3 MB.
- No hs_err.
- Gates: K-min and W-min (N6t-min), methodsize 0 over 8000.

**Runtime gap found, recorded for ticket 20 (plan 3b81502):** in straight-line code a pyJVM frame keeps the object from every call site reachable until it returns, so `del cb` frees a callback only when the function returns.

**Next:** ticket 19 (`_ctypes_test` and CPython's test_ctypes), then ticket 20 (docs and N6t-full), then the group PR from `ctypes` to main.

### 2026-12-07 N6 `_ctypes` ticket 19: `_ctypes_test` and CPython's test_ctypes

Committed on `ctypes` after one Opus review and one fix round.

**What it adds:**
- tools/build_ctypes_test.py builds CPython's `_ctypes_test.c` (v3.15.2, unmodified, sha256 checked) against test-only stub headers into the native build cache.
- tests/test_ctypes_cpython.py pins the test_ctypes files that pass completely: 15 on Windows, 17 on Linux, three clean runs each. The child always runs under the 3.15 lane venv, so the gates' 3.13 pytest works.
- work/n6/ctypes/cpython_tests.md has counts for all 58 files per OS and a cause line per failing test.

**Divergences:**
- test_slicing and test_unicode are pinned although they are group (ii), because they pass completely.
- pytest and pytest-timeout were added to the WSL slot A clone's .venv313 and .venv315 (dev only).

**pyJVM findings (not fixed, for ticket 20 or later):**
- test_numbers `test_int/float/char_from_address` crash the JVM on both OSes (Unsafe.getLongUnaligned); CPython passes.
- test_as_parameter `test_recursive_as_param` loops forever in `_conv_param` on both OSes; CPython passes.
- Windows pyJVM has no `sys.getwindowsversion`, so test.support.os_helper needs a shim (W1).
- R4-01 "core cases pass" is met only for the pinned list, not for all of group (i): from_buffer on bytearray (1.7), type flags, metaclass details, CArgObject, pickling, slots/mro, the pointer cache, c_double overflow.

**Next:** ticket 20 (docs and N6t-full), then the group PR from `ctypes` to main.

### 2026-12-08 N6 `_ctypes` ticket 20a: regressions found by the first N6t-full run

The first N6t-full run (8b1d211, both OSes) failed `operator_native` on every lane and 14 pytest tests. Ticket 20a fixes them; committed after one Opus review, two small fix rounds and a recheck.

**Fixes:**
- Multi-dimensional memoryviews work again. Ticket 16 had made every cast to a shape raise; cast, indexing, hash and the error texts now follow CPython.
- Six test files went stale after tickets 7, 10c, 13 and 16, and were updated without guarding less: test_ctypes_bundle, test_ctypes_dl, test_ctypes_raw, test_native_build, test_class_cache and test_stdlib_bundle.
- test_ctypes_bundle and test_stdlib_bundle wrote into the real ~/.cache/pyjvm-native; they now use a temporary cache.

**Checks:** W-min and K-min pass; methodsize 0 of 7284 over 8000.

**Left open (go in the ticket 20 docs):**
- A cast to a 0-dim view raises (pyJVM only).
- Stepped slices of multi-dimensional views raise.
- A stepped slice of a 1-D typed view hashes where CPython refuses (older than this ticket).
- array.array views count as read-only (older than this ticket).

**Next:** put the ticket 20 docs on top, rerun N6t-full on both OSes, then the checkpoint and the group PR.

### 2026-12-08 N6 `_ctypes` ticket 20: documentation and the final gates (N6t-full)

Committed on `ctypes` after one Opus review, one doc-fix round and a recheck; a Haiku agent checked every number against the raw logs.

**What it adds:** documentation only, no code. `JVM_BACKEND.md` gets the ctypes section (the layers: CPython's `Lib/ctypes` over PyPy's `_ctypes` over the `_pyjvm_rawffi` module over the `pyjvm_ffi` helper with libffi 3.6.0; the build-time precompiled package; the loader; the audit events; the known differences and the runtime gaps found on the way) and corrections to the table row, the audit list, the `_pyrepl.unix_console` sentence and the loader references. `README.md`, `ROADMAP.md` (the `_ctypes` row is "done, N6"), `NATIVE_EXTENSIONS_PLAN.md` (ctypes/cffi paragraph and an R4-01 status paragraph), `work/native_modules_plan.md` (ctypes, sqlite3 and curses status bullets) and `work/ctypes_plan.md` (status line, questions c and f answered) follow. `THIRD_PARTY_LICENSES` already names libffi, the four crates and PyPy; no edit.

**R4-01 status, stated exactly:** "core cases pass" holds for the 13 `ctypes_*` conformance cases and the pinned list of CPython's own test_ctypes files (15 on Windows, 17 on Linux), not for all of group (i).

**N6t-full, second run, on `4bb1fd7` plus the docs (both OSes; the first run, on `8b1d211`, found the ticket 20a regressions: `operator_native` and 14 pytest tests):**
- Linux pytest 537 passed, 30 skipped, 2 xfailed (R2-full 431/28/2); Windows pytest 372 passed, 198 skipped, 2 xfailed (R2-full 267/195/2). 108 new tests: nine new ctypes and bundle test files (92), `test_native_build` +13, `test_licenses` +3. The extra skips are `test_ctypes_cpython` (Windows: `test_buffers`, `test_errno`, `test_find`) and one more skip in the Linux files.
- Conformance: Linux 3.15/3.14/3.13 = 490/3/3, 476/2/18, 466/3/27; Windows = 493/0/3, 478/0/18, 469/0/27 (R2-full Linux 476/3/3, 462/2/18, 453/2/27; Windows 479/0/3, 464/0/18, 455/0/27). Each lane gains 14 PASS (the 13 `ctypes_*` cases and `const_identity`) and loses none, except the 3.13 Linux race below. `difflogs.py` against the R2-full logs shows only those additions; `compare.py`: problems 0 on Windows, 1 on Linux (the race).
- strict 808 PASS (32 of 32 units fresh); methodsize 7284 methods, 0 over 8000 (largest `PyRuntime.getattrRaw`, 7233 bytes).
- Timing: Linux 75 min 36 s, Windows 62 min 21 s; nothing hung. Trace lines on both OSes show the `_ctypes` helper found in place with `abi=1`.
- Leftover check clean on both OSes: no hs_err from these runs, no process, no lock file, trees clean apart from the 6 docs, no binaries, `extracted/` unchanged.
- No CI result was awaited; aarch64 and macOS are not run.

**Pre-existing race found (not N6):** `tests/conformance/threading_imports.py` fails intermittently on 3.13 (`["KeyError('')"] 7 ...` instead of `[] 8 ...`, eight threads importing the same modules at once). On the pre-N6 base (`6bb9378`) it failed 2 of 30 solo runs; on `4bb1fd7` 0 of 30 (and 1 of 15 earlier, plus the gate's own failure). Not diagnosed and not fixed; it can make the 3.13 Linux lane show one failure.

**Open gaps, all in `JVM_BACKEND.md`:**
- memoryview: a cast to a 0-dim view raises `NotImplementedError` (pyJVM only); stepped slices of multi-dimensional views raise; a stepped slice of a 1-D typed view and a view of an `array.array` can be hashed where CPython raises `ValueError` (both older than N6); strided slices of multi-byte ctypes items raise.
- ticket 19: CPython's `test_numbers` `test_int/float/char_from_address` end the JVM; `test_as_parameter.test_recursive_as_param` loops forever in `_conv_param`; Windows pyJVM has no `sys.getwindowsversion`.
- ticket 17: `sys.version` on Windows has no `MSC v.` part so `find_library("c")` returns `msvcrt.dll`; the missing-positional-argument text; `multiprocessing.sharedctypes` needs `mmap`; `_pyrepl.windows_console` needs `unicodedata`; `stdlib_status.py` `probe_one` mislabels `_ios_support`.
- ticket 18: in straight-line code a frame keeps the object of every call site reachable until it returns, so `del cb` frees a callback only when the function returns.
- ticket 14c: empty slice results and `*0` are new objects where CPython uses the singletons; `co_consts` does not list constants; 3.13 `~True` gives no DeprecationWarning; str constants are interned JVM-wide; three runtime texts differ (`7//0`, unary minus, `1 << -1`).
- the helper needs glibc 2.38 on Linux (owner decision Q9); packed structures by value on Linux misbehave exactly as on CPython (C1); G5, the nested-lambda compiler defect; the 1.7 bytearray `from_buffer` refusal.
- G5 reproducer: `g = (lambda x, y: (lambda p: y)(x)); print(g(1, 2))` prints `2` on CPython; pyJVM raises `CompileError: Name 'y' referenced before assignment`.
- C4 minor texts (spike): `types.GenericAlias(list)` says `unsupported builtin constructor GenericAlias` (CPython: `GenericAlias expected 2 arguments, got 1`); `memoryview(object())` lacks CPython's `, not 'object'` suffix; `sys.winver` is missing on Windows (ctypes does not use it).
- Audit events: pyJVM does not raise `ctypes.set_exception` (Windows SEH; there is no `ctypes.seh_exception` event in CPython), `ctypes.dlsym/handle` (CPython raises it in `_ctypes.dlsym(handle, name)`) or `ctypes.PyObj_FromPtr` (the function is absent); the rest are raised.
- Every gap above, including the ticket 14c ones, is listed in `JVM_BACKEND.md` (the ctypes section's runtime-gaps list).

**Not verified:**
- CI: no CI result was awaited or exists; `linux-aarch64`, `macos-aarch64` and Windows on ARM were not run.
- AddressSanitizer for the Rust side (needs a nightly toolchain).
- No released, prebuilt pyJVM yet: today every user builds the runtime from a checkout (`javac`, a C compiler for SQLite, cargo for the helper), or copies `prebuilt/` made by `dist`.
- `VCRUNTIME140.dll` on a clean Windows host (one without it already loaded); the ANSI code page path (a machine whose ANSI code page is UTF-8, and 8.3 short names; the code-page limit itself is documented in `JVM_BACKEND.md`, "Windows code-page limit" in the native library loader section, and the ctypes section points to it).
- CPython's `test_ctypes` on 3.13 and 3.14 (the corpus imports only on 3.15).
- Closures (callbacks) with structure or float results.
- A glibc older than 2.38, a `noexec` cache directory.
- The cause of the `threading_imports` race; the reasons of the two extra Linux pytest skips (attributed from per-file reruns, the gate log has no skip lines).

**Next:** the group PR from `ctypes` to main, then merge.

## 2026-12-08 - N6 ctypes ticket 21 (branch ctypes-fix): array addresses, _as_parameter_ limit

- Commit fd66405 on `ctypes-fix` (base main 3934dab). Brief: E:\pyjvm-work\n6\ctypes\brief_t21.md.
- `array.array.buffer_info()` now returns a real address: ArrayData keeps a byte[] until the first
  `buffer_info()`, then moves to an Arena.ofAuto native block (16-byte aligned). Resizes work in place
  like CPython (the block moves only when it must grow), so `from_address` views stay valid after
  same-size or shrinking slice assignment, del, pop and remove. Storage is one volatile field; the
  switch is synchronized.
- ctypes `_conv_param` raises RecursionError after 100000 `_as_parameter_` links (CPython 3.14/3.15
  raise at a stack-dependent length; 3.13 crashes). Text differs from 3.14+ ("Stack overflow ..."),
  documented in ctypes/PATCHES.md.
- `int()` of a large float no longer clamps; ctypes float types raise OverflowError for huge ints.
- New case `tests/conformance/ctypes_array_address.py`; test_as_parameter pinned 40/40 on both OSes.
- Review: one Opus review (slice resize moved the block -> use-after-free risk; thread safety of the
  switch; comment and spacing), one fix round, recheck clean.
- Gates: array_* cases and ctypes_array_address pass on 315/314/313 on both OSes; W-min, K-min pass;
  methodsize 7297 methods, 0 over 8000; no hs_err.
- Open: test_numbers test_byref/test_from_param (P3, CArgObject type identity); runtime `float()` of a
  huge int still gives inf; pre-existing: memoryview of an array has format 'B', and resizing an array
  while a buffer is exported does not raise BufferError.
- **Next:** PR from `ctypes-fix` to main, then merge.

## 2026-12-09 - Q1 T2 (branch followups): float() of a huge int, exact int true division

- Commit 16b2e8f on `followups`. Plan: work/q1_plan.md (T2). Queue: work/queue.md.
- New `IntFloat` (toDouble raises CPython's OverflowError; exact, correctly rounded int / int with a
  Long fast path). Used by PyRuntime.number/truediv, StructModule, MathModule. int.__truediv__ and
  __rtruediv__ exposed.
- math: huge-int log/log2/log10, exact log2 of powers of two, lane-specific log domain texts;
  sumprod with ints beyond 64 bits replays the products in Python arithmetic.
- Review: Opus review (no blockers, 5 findings), two fix rounds plus one small final fix. Differential
  fuzz of ~8,400 divisions against CPython 3.15 all matched.
- Gates: float_int_overflow, math_sumprod and 8 regression cases on 315/314/313 (Windows; the new
  cases also on Linux); W-min; K-min (previous round); methodsize 0 over 8000.
- Open: exact port of CPython's math_sumprod (queue Q1 item 5); hugeLog last-digit precision for
  ints beyond the double range; log2(3.0) last digit; int method arg-count texts ("takes N arguments").

## 2026-12-09 - Q1 T1 (branch followups): one real ctypes CArgObject (P3)

- Commit ba4aa43 on `followups`. Plan: work/q1_plan.md (T1).
- byref() and simple-type from_param results are one CArgObject class (basics.py T1 region) with
  CPython's name, reprs (Linux NULL `0x(nil)`), attribute error texts and no sequence protocol.
  from_param follows CPython's generic rule; PyPy's array converter is now `_array_store` (stores only).
  POINTER(T).from_param(None) returns None. byref offset overflow: 3.13 clamps, 3.14+ raises.
- CPython test_numbers, test_prototypes and test_parameters now pinned on both OSes.
- Review: Opus review (no blockers; Iterable/Sized leak, byref clamp, char-array from_param, doc), two fix
  rounds (the second a hot-path speedup, 22.6 -> 15.1 us per extra argtypes argument), recheck clean.
- Gates: ctypes cases on 315/314/313 on both OSes; pinned test_ctypes list both OSes; W-min, K-min.
  After rebasing onto T2, 18 cases (ctypes_*, float_int_overflow, math_sumprod, const_identity) passed
  54/54 on Windows.
- Open (PATCHES.md): runtime texts name 'CArgObject' without `_ctypes.`; isinstance(c, Hashable) is False
  runtime-wide for slotted objects; the CArgObject class itself is mutable; `_as_parameter_ = None` for an
  LP argtype passes NULL (CPython raises); `c_char*3*2` item set from bytes is accepted.

## 2026-12-09 - Q1 T3 (branch followups): typed, writable memoryviews of array.array

- Commit 78473dd on `followups`. Plan: work/q1_plan.md (T3).
- memoryview(array) has the array's format/itemsize and is writable. PyMemoryView gained typed item
  read/write, slicing, slice assignment, iteration and ==, which also fixes cast views. Java byte
  consumers keep raw bytes (PyMemoryView.iterator()); Python iteration and `in` get items (items()).
- Review: Opus review found a blocker (typed iteration fed items to int.from_bytes and
  bytearray.extend: silent corruption) plus 6 smaller findings; one fix round; recheck clean (about 25
  byte consumers and 40 iteration forms checked against CPython 3.13-3.15).
- Gates: array_memoryview and 47 regression cases on 315/314/313 on both OSes; W-min, K-min;
  test_ctypes_cpython both OSes. After rebasing onto T1, 37 cases (ctypes_*, array_*, memoryview,
  bytearray_*, struct_*, float_int_overflow, math_sumprod, const_identity) passed on Windows
  (109 PASS, 2 version skips, 0 FAIL).
- Open: hash of a read-only array view still hashes (documented); cast('@x') reports x; cast('P');
  byte consumers accept non-contiguous views (queue Q1 item 7); resize while exported is T4.

## 2026-12-09 - Q1 T5a/T5b (branch followups): threading_imports race fixed

- Commit 67334ff on `followups`. Plan: work/q1_plan.md (T5a, T5b). Diagnosis: work/q1_t5_diagnosis.md.
- Cause: 3.13 importlib `_has_deadlocked` iterates another thread's `_blocking_on` list while it is
  removed from; PyListIterator's unlocked hasNext/next split threw NoSuchElementException -> KeyError('').
  Proven with the new PYJVM_FOREIGN_TRACE=1 switch (23/23 traces at PyListIterator.next).
- Fix: under SyncSupport.MT all PyListIterator state is under the list's monitor; hasNext claims an
  element per thread, so shared iterators never lose/duplicate/invent elements and end cleanly.
- Review: Opus review found a blocker in the first fix (claims outside the lock: shared iterators lost
  and duplicated thousands of elements); one fix round; recheck clean.
- Runs: threading_imports_wide 92/100 -> 0/100 (Linux 3.13), 37/50 -> 0/30 (3.14), 8/50 -> 0/30 (3.15),
  24/50 -> 0/30 (Windows 3.13); threading_imports 0/100 and 0/30s; test_threads_stress; W-min, K-min.
  After rebasing onto T3: threading_*, list_*, memoryview, cargobject, float_int_overflow and
  const_identity cases passed 51/51 on Windows.
- Cost: multi-threaded list loops +20-28% (single-thread unchanged). Open (queue Q1 item 6): the speed
  cut, PyLazyIterator wrappers, PyByteArray/PySet iterators, WeakrefDelivery. The import* helper-module
  "failures" under conf_cases.sh are a harness artefact (conformance.py:141 inside_case), predating T5.

## 2026-12-09 - Q1 T4 (branch followups): BufferError on array resize while exported

- Commit 977b7cb on `followups`. Plan: work/q1_plan.md (T4).
- memoryview(array) registers an export on ArrayData; every resizing path raises CPython's BufferError
  before changing anything. Resizes convert arguments first, then recheck and mutate under the array's
  monitor; ofArray snapshots the length and registers under it. No Python code runs under the monitor.
- Owner decision (2026-12-09, "Always collect first"): a resize that finds an unreleased export runs one
  System.gc() (no finalizers) and raises only if an export is still live, so dropped views give no false
  BufferError (except under -XX:+DisableExplicitGC, and a view made and dropped inside remove()'s __eq__).
  Cost: one collection per refused resize, about 4-8 ms on a small heap, about 60 ms with 3M live objects.
- Review: Opus review found 2 blockers (finalizers run during the check corrupted the array; 420 ms per
  refused resize) and a no-GIL check-then-mutate race; fixed over 2 rounds plus the owner's round 3; a
  rate limit tried in round 1 gave false BufferErrors in valid code and was removed. Final recheck clean.
- Gates: array cases x 315/314/313 on both OSes; test_array_exports 10 loops both OSes; W-min, K-min.
  After rebasing onto T5: 49 cases (array, memoryview, bytearray, ctypes, threading, list and others)
  142 PASS, 2 version skips, 0 FAIL on Windows.
- Open (queue Q1 item 7): ctypes from_buffer(array), subclass __buffer__ recursion, pickle size.

## 2026-12-10 - Q1 T6 (branch followups): docs, full gates; Q1 complete

- Commit 861473b on `followups`: JVM_BACKEND.md (shared list iterators, writable array views), queue marks,
  and the linking-exception SPDX header on IntFloat.java (T2), which the Windows `test_licenses` run caught.
- Full gates on followups 0f81573 plus the T6 change (logs: E:\pyjvm-work\q1\t6\wlogs\ and WSL
  ~/pyjvm-work/logs/pyjvm-n5-A-0f81573/):
  - Windows: methodsize 7345 methods, 0 over 8000; pytest (PYJVM_REQUIRE_CTYPES_TEST=1) 378 passed,
    198 skipped, 2 xfailed, 1 failed (test_licenses, IntFloat header; fixed, rerun 8 passed);
    conformance 315 499/0 fail/3 skip, 314 484/0/18, 313 474/1/27 (2026-12-08: 493/0/3, 478/0/18, 469/0/27).
    compare.py: 1 problem, sqlite3_types on 3.13, a flake older than Q1 (1/5 on this head, 3/10 on main
    c9ec069; a ResourceWarning from a collected connection lands in a later step); queued in Q1 item 7.
  - Linux: methodsize 0 over 8000; pytest (--timeout 1200) 544 passed, 30 skipped, 2 xfailed; conformance
    315 496/3/3, 314 482/2/18, 313 473/2/27, every failure already in the baseline (socket_posix_names,
    time_struct_time_and_strftime, zlib_streams on 3.15); compare.py problems 0; strict 808/0.
- Q1 summary: T1 CArgObject; T2 float of huge ints and exact int/int division; T3 typed writable array
  memoryviews; T4 BufferError on resize while exported ("always collect first"); T5 list iterator race.
  Open: queue Q1 items 5-7.
- Process note: the lead's combined-check scripts called Exit-RunLock without the handle and left stale
  run-lock files that blocked T4; fixed (scripts now pass the handle).

## 2026-12-10 Q1b T1: math.sumprod ported to CPython's accumulators (slot B, base be6e05a)
- `MathModule.sumprod` (new private static method, plus `spPull`/`spIntStep`/`spFloatStep`/`spToD` helpers) replaces the
  drain-and-pick-a-strategy lambda: both iterators pulled one round at a time (p then q), int path in a C long (32 bits on
  Windows, 64 on Linux, `ImportSupport.WINDOWS`), float path in triple-length arithmetic with `Math.fma`, then generic
  `PyRuntime.add`/`mul`. Argument-count and keyword TypeErrors as CPython. `exact()` removed (unused); `drain` kept for `dist`.
- Cases: `math_sumprod` gained the `sp_edges.py` rows; new `math_sumprod_sample` (80,000 inputs, digest per 200).
  Operator-text gaps, rows left out of `math_sumprod` (message comes from `PyRuntime.add`/`mul`, e.g. "numeric operand
  required: str" against CPython's "unsupported operand type(s) ..."): decimal float, str int, str str, list int, None,
  len after bad type, str iter. Not fixed here.
- Gates: math_sumprod, math_sumprod_sample, float_int_overflow, threading_imports_wide PASS on 315/314/313 on Windows and
  Linux; W-min (javac clean, methodsize 0 over 8000, test_import_runtime 7 passed, 16/16 cases) and K-min all green.
  `sumprod` is not among the 20 largest methods (all under 3935 bytes).

## 2026-12-10 Q1b T10: `sqlite3_types` closes its leaked connection (slot B, base d696377)
- Two temporary connections were never closed, and a collection during a later step could deliver their
  `ResourceWarning`: `sqlite3_types.py` line 235 (now the helper `decl_only_names`, closes in `finally`) and
  `sqlite3_dump_limits.py` line 173 (the same shape, now `per_connection_config`). Printed labels and values unchanged; no
  `gc.collect()` or warning filter added. Other `sqlite3_*.py` lambdas that call `connect` already close their connection or
  raise before one exists. Module-level connections that are never closed (e.g. `sqlite3_types.py` `other`) live until exit,
  so no step can collect them; not changed.
- Gates (Windows, `run_cases_n0.ps1`): `sqlite3_types` 20 of 20 PASS on 313; `sqlite3_types` PASS on 315 and 314. All 14
  `sqlite3_*` cases PASS on 315, 314, 313 (42 of 42).
- Gates (Linux, `conf_cases.sh` in `~/pyjvm-n5-B`, patch from `E:\pyjvm-work\q1b\t10.patch`): all 14 `sqlite3_*` cases
  PASS on 315, 314, 313 (42 of 42); output `E:\pyjvm-work\q1b\t10\linux_all_sqlite.out`.
- Open: none from this ticket.
## 2026-12-10 - Q1b T2 (branch followups): one-step loops, per-thread claims for shared iterators

- Plan: work/q1b_plan.md (T2). Compiled `for` loops (statement, generator-function, comprehension) now call
  `PyRuntime.iterStep` once per element and leave the loop on `if_acmpeq ITER_END` (new in classfile.py and
  stackmap.py, with the inverted `if_acmpne` long form); `iterHasNext`/`iterNext` are kept for old class files.
- PyLazyIterator: claims (owner/claimed/moreClaims, sticky `done`) and `step()`; an optional lock object (default
  the iterator) so the deque iterator and the new PyByteArrayIterator (`bytearray_iterator`) lock only their
  container, which deque.extend/bytearray.extend hold while they drain an argument. PyListIterator: `step()`, uses
  the base claim fields. PySetIterator: claims under the set's monitor, `step()`; an exhausted re-walk ends cleanly.
- Audit (item 7): Java callers of hasNext/next on these iterators are for-each loops or next_/pull, always on one
  thread. Lock order: list.extend, set update and similar methods iterate their argument while holding their own
  monitor (container then iterator), older than T2; a map/zip/itertools iterator over a second container takes its
  own monitor then that container's, so two threads doing `a.extend(map(f, b))` and `b.extend(map(f, a))` could
  still deadlock (not new; not changed).
- Acceptance: threading_shared_iterators 20/20 Windows 3.13 and Linux 3.13, 10/10 on 314 and 315 both OSes;
  threading_imports and _wide 30/30 each on both 3.13s; t5r shared_iter and mut_iter 5/5 each on both 3.13s.
- Speed (perf_iter.py, best of five process runs, ms, ST loop/ST comp/MT loop/MT comp): Windows base
  25.2/12.1/27.9/15.0, head 25.2/12.1/33.6/19.0, T2 25.4/11.9/28.2/15.3; Linux base 26.9/12.6/28.7/15.7, head
  26.1/13.0/33.8/19.2, T2 24.3/12.0/29.3/15.5.
- Gates: conformance Windows 315 500/0/3, 314 485/0/18, 313 476/0/27; Linux 315 497/3/3, 314 483/2/18, 313
  474/2/27 (only the baseline socket_posix_names, time_struct_time_and_strftime, zlib_streams); W-min, K-min
  (with the compiler pytest step), methodsize 7358 methods 0 over 8000, test_import_runtime, test_threads_stress
  (PYJVM_STRESS=1) on both OSes. Logs: E:\pyjvm-work\q1b\t2\ and WSL ~/pyjvm-work/q1b-t2/.
- Open: tuple/str/bytes/range/dict/memoryview/reversed iterators (T4).

## 2026-12-10 Q1b T3: `WeakrefDelivery.deliver` reports Java failures of native callbacks as unraisable (slot B, base 9e7ed68)
- `deliver` caught only `PyException` and `StackOverflowError`, so a native callable used as a weakref callback (`[].pop`,
  `int`, `float`, `len`) leaked its Java exception out of `gc.collect()`. New `catch (RuntimeException e)` after those two:
  `BuiltinsExtra.liftForeign(e)`, and if that is not a `PyException`, `new PyException(pythonExceptionType(e),
  exceptionValue(e))`; then `unraisable(...)`. The loop continues with the next task and `busy[0]` is reset by the
  existing `finally`. `Error`s other than `StackOverflowError` still propagate. `deliver` is the only place that runs a
  task (`collect` goes through it; the watcher thread only enqueues).
- `RuntimeException` subclasses in the runtime: `PyException` (own clause), `PyGeneratorEnd` (a `NoSuchElementException`;
  `liftForeign` turns it into a `KeyError` PyException, so it can reach the clause and is reported), `PySyntaxError`,
  `NativeLoader.Failure`, `Sqlite3Blob.NoErrorSet`, `SreValidate.Invalid` (any of these reaching the clause is wrapped as
  `RuntimeError` and reported, not propagated).
- Case: `tests/conformance/weakref_ref.py` gained eight native callbacks (`[].pop`, `int`, `float`, `len`,
  `operator.index`, `[].remove`, `{}.popitem`, `chr`), each printing dead, hook count and escaped, with a local
  `sys.unraisablehook` restored in `finally`.
- Gates: Windows `run_cases_n0.ps1` weakref_ref, weakref_containers, weakref_proxy, weakref_slots, gc_del, gc_module PASS on
  315, 314, 313; W-min clean (javac, methodsize 0 over 8000, pytest 7 passed, 14 of 14 cases). Linux `conf_cases.sh` in
  `~/pyjvm-n5-B` (patch `E:\pyjvm-work\q1b\t3.patch`): the same six cases PASS on 315, 314, 313. K-min (`kmin.sh weakref_ref`) clean: javac, methodsize 0 over 8000, new 3 PASS, core 171 PASS 2 SKIP, old 12 PASS, lmin 26 PASS 1 SKIP.
- Open: no `finalizer*`/`del_*` cases exist (`gc_del` is the finalizer case).

## 2026-12-10 Q1b T5: closures of lambdas outside functions (slot B, base 114383c)
- `compiler.py` `_lambda_info`: `has_nested` = the lambda's own body (`ast.walk(node.body)`) holds a Lambda, GeneratorExp,
  ListComp, SetComp or DictComp; then the lambda's `env_mode` is `scope.env_mode or is_generator or has_nested`. Only such
  lambdas changed mode; plain lambdas keep JVM slots, so no speed change is expected (no benchmark run).
- `_emit_lambda` needed no change: it already passes the parent environment only when the enclosing scope has one, else null;
  `PyRuntime.envChild(null)` builds a root `PyEnv`, the path a module-level `def` with nested scopes takes.
- `_emit_comprehension` (design step 3): the "comprehension holding a lambda or genexpr goes through a generator expression"
  branch no longer requires `scope.env_mode`; a module-level `[(lambda: i)() for i in range(3)]` was refused
  ("Name 'i' referenced before assignment") without that. Module-level generator expressions with lambdas already worked.
- New case `lambda_nested_closures` (24 shapes of `mk_lam.py`, module-level list/set/dict comprehensions and generator
  expressions with lambdas, nested lambdas as default / dict value / decorator argument / f-string, `__name__`, `len`, a global
  assigned later, class-body lambda reading the global not the class attribute). `array_memoryview` has its BufferedWriter row
  back in nested-lambda form. No row had to be left out.
- Gates: Windows 8 cases (lambda_nested_closures, lambdas, closures, closure_cells, comprehension_closures,
  class_body_closures, local_class_closures, array_memoryview) PASS on 315/314/313; full conformance Windows 315 502/0/3,
  314 487/0/18, 313 478/0/27 (self-hosted build included); Linux (patch `E:\pyjvm-work\q1b\t5.patch`) the same 8 PASS on all
  lanes, full 315 499 pass 3 fail, 314 485/2, 313 476/2 (only the baseline socket_posix_names, time_struct_time_and_strftime,
  zlib_streams). W-min clean (javac, methodsize 7365 methods 0 over 8000, pytest 7 passed, 15 of 15 cases); K-min with the compiler
  pytest step clean (new 3 PASS, core 171/2 skip, old 12, lmin 26, selfhost+exec_backend 11 passed).
- Open: none. Not committed (lead commits).

## 2026-12-10 Q1b T5 fix round 1 (review findings)
- Cause: dropping `scope.env_mode` in `_emit_comprehension` sent every comprehension holding a lambda/genexpr through a
  generator expression (module level, class bodies, newly-env lambdas), losing walrus binding, StopIteration and the
  traceback shape. Now the routing needs a nested Lambda/GeneratorExp that reads a comprehension target or a name the
  enclosing scope has (`scope.has`, not `global`); otherwise the comprehension stays inline. With a walrus in the
  comprehension it routes only in an environment-mode scope (as before T5), so a module-level walrus comprehension whose
  closure reads its loop variable is still refused at compile time (as before T5).
- `_lambda_info` adds walrus targets of the lambda's own body (not nested lambdas) to its local names, so
  `(lambda: ([(a6 := x) for x in range(3) if (lambda: 0)], a6))()` gives `([0, 1, 2], 2)`.
- Rows added to `lambda_nested_closures`: walrus at module level and in a lambda, StopIteration at module level and in a
  class body, traceback frame names (`['<module>']`).
- Still differing from CPython and left alone (in a def or other environment-mode scope, pre-existing): a comprehension whose
  closure reads a local goes through a generator expression, so a walrus in it does not bind in the def and StopIteration
  inside it becomes RuntimeError; the extra `<genexpr>` frame shows in its traceback.
- Gates after the fix: Windows 8 acceptance cases PASS on 315/314/313; Linux the same 24 runs PASS; Windows 315 full conformance
  502/0/3 (the pre-fix result; full 314/313 and Linux full runs were not repeated after the fix).
- Correction: the Windows 315 full conformance 502/0/3 above was run AFTER the fix (314/313 full and the Linux full runs were not repeated).

## 2026-12-10 Q1b T5 fix round 2
- `_emit_comprehension`: the walrus test skips `ast.Lambda` subtrees (a walrus inside a nested lambda binds in that lambda);
  walruses in nested genexprs and comprehensions still count. `[(lambda: (u := x))() for x in range(2)]` at module level and
  in a class body now gives `[0, 1]`; rows added to `lambda_nested_closures`.
- Accepted and left: a comprehension whose nested lambda or genexpr reads a comprehension target or an enclosing local still
  goes through a generator expression (walrus binding, StopIteration and the traceback frame differ from CPython there).
- Gates: 8 acceptance cases PASS on 315/314/313 on Windows and Linux; W-min clean (15 of 15 cases); K-min with
  KMIN_COMPILER=1 clean (new 3 PASS, core 171/2 skip, old 12, lmin 26, selfhost+exec_backend 11 passed); full conformance
  Windows 313 478/0/27, Linux 313 476/2/27 (only socket_posix_names, time_struct_time_and_strftime).

## 2026-12-10 Q1b T6 (slot B)
- `bytearray` and `list`: `__iadd__`, `__imul__`, `__getitem__`, `__setitem__`, `__delitem__` now work as bound attributes
  (`PyByteArrayMethods.call0`, `ListMethods.call0`, forwarding to `iadd`/`imul`/`getitem`/`setitem`/`delitem`). Argument-count
  texts are CPython's per lane (`BufferProtocol.slotArity`: imul and setitem differ on 3.13 vs 3.14+; list `__getitem__` has its own
  text). New `SeqDunders` (a forwarding file, since the width needed more than one case per type): `__len__ __iter__ __contains__
  __add__ __mul__ __rmul__ __reversed__ __eq__ __ne__ __lt__ __le__ __gt__ __ge__` on list and bytearray (probe step 3).
- Operator text fixes: `ba += 'x'` / `__iadd__('x')` now `can't concat str to bytearray`; `__imul__('x')` is `'str' object cannot be
  interpreted as an integer` (`BufferProtocol.countArg`, attribute form only; the `*=` operator text is unchanged).
- Native subclass instances: `x.__iadd__(y)` etc. (the six in-place names) return the instance, not its payload
  (`NativeSubclassMethods.instanceAttribute`); a Python override is not shadowed.
- Case `inplace_method_attributes` (g2_iadd rows minus `repr` and `in dir` rows, g2b call rows, subclass and arity rows).
- Method sizes (bytes): `PyByteArrayMethods.call0` 2320 -> 2620, `ListMethods.call0` 1065 -> 1354, `SeqDunders.call` 798 (new);
  methodsize 0 over 8000.
- Left open (recorded, not fixed): (1) a live memoryview export does not make a bytearray refuse resize (`ba.append`, `+=`,
  `*=`, `__iadd__` all grow; CPython raises BufferError); only `ba += ba` raises. (2) IndexError texts of list/bytearray item
  operators and `__getitem__`/`__setitem__`/`__delitem__` are `index out of range` (CPython: `list index out of range`, `list
  assignment index out of range`, `bytearray index out of range`; `normalizeIndex` is shared). (3) the special-method attributes of
  bytes, str, memoryview, range, set/frozenset (`__eq__ __ne__ __lt__`) and dict `__lt__` still raise AttributeError when called
  or are missing; each needs a forwarding file like `SeqDunders`. (4) `dir()` of builtin types (owner decision: separate item).
- Gates: see the T6 report; Windows 23 related cases PASS on 315/314/313, Linux the same 69 runs PASS, W-min clean.
- T6 fix rounds 1-2: bound comparisons unwrap subclass instances (an array compares by its buffer; a released memoryview gives
  NotImplemented); bound `__add__` never tries `__radd__` and names the receiver's type (`can't concat str to BA`);
  `[1] + (2,)` has CPython's text; type-level and native-subclass `__imul__`/`__iadd__`/item slots use `countArg`/`slotArity`;
  a set's in-place methods return NotImplemented for a non-set. Open (queued): bytearray export tracking (BufferError on resize
  while a memoryview lives) needs a weak export registry on `PyByteArray` plus a `prepareResize` call at every
  `data.add/remove/clear/addAll/subList` site (about 20, in PyByteArrayMethods, PyRuntime, IoBytes, StructModule, NativeSubclass),
  as ArrayData does: its own ticket.
## 2026-12-11 - Q1b T4 (branch followups): named builtin iterators, shared pulls for all of them

- Plan: work/q1b_plan.md (T4); owner: fix all unnamed or unsafe builtin iterators. New PyLazyIterator classes:
  PySeqIterator (`tuple_iterator`, `str_ascii_iterator`/`str_iterator`), PyBytesIterator, PyMemoryIterator (checks
  the release on every pull), PyRangeIterator (`long` path when start, stop, step and length fit, else BigInteger;
  name per CPython's C long, 32 bits on Windows), PyNamedIterator (wraps a Java iterator: dict key/value/item and
  reverse iterators, `reversed`/`list_reverseiterator`, sequence-protocol `iterator`, `callable_iterator`). All have
  repr `<[module.]name object at 0x...>`, `__next__`, `__iter__`, and `__length_hint__` where CPython has one (also
  list, bytearray, deque, now `_deque_iterator`). `iter()` makes them; Java consumers of tuple/str keep `iterable()`.
  PyDict.keyIterator: keys without a Map.Entry each (same changed-size/keys checks).
- Locks: dict iterators lock the dict, reversed list/bytearray the container, the rest themselves. Step bodies keep
  the MT path out of line (PyRuntime.iterStep inlines them); exact-class tests in iterStep measured slower.
- Acceptance: iterator_types PASS on 315/314/313 both OSes; threading_shared_iterators 20/20 on 3.13 and 10/10 on
  314 and 315, both OSes.
- Speed (perf_iter_t4.py, best of 10 process runs vs 051692d, 3.13): ST list loop/comp Windows +3.9%/+4.9% (ABBA
  order; medians +0.4%/+5.9%), Linux -0.9%/+1.7%; ST range -28 to -31%, tuple/str -3 to -8%, dict within 1%; MT
  tuple/str +3 to +12% (now locked). The Windows comprehension cost stayed in every variant tried.
- Gates: conformance Windows 315 502/0/3, 314 487/0/18, 313 478/0/27; Linux 315 499/3/3, 314 485/2/18, 313 476/2/27
  (baseline fails only); W-min, K-min, methodsize 7435 methods 0 over 8000, test_threads_stress both OSes. Logs:
  E:\pyjvm-work\q1b\t4\ and WSL ~/pyjvm-work/q1b-t4/.
- Open: dict "same size, keys changed" (pyJVM raises RuntimeError, CPython yields the new key; row left out of
  iterator_types); `type(it).__next__(it)` on builtin iterators (no unbound methods on their types; row dropped).

## 2026-12-11 - Q1b T4 review fix round 1

- collections.abc Iterator/Iterable: every builtin iterator type now lists __iter__/__next__ (and __length_hint__
  where CPython has it) in nativeDirNames, so _check_methods finds them (str_iterator, memory_iterator, reversed,
  iterator, callable_iterator, dict_reverse*iterator, ...).
- reversed(dict / view): PyDict.reverseIterator walks the entry array backwards as CPython's dictreviter (deleted
  entries skipped, values read at each pull, sticky "changed size" error); other Maps keep a key snapshot that skips
  keys no longer present.
- dict keys/items iterators: a size change raises at the end too (deleting the trailing keys), sticky for iter(dict).
- memory_iterator: the released check runs only while items are left (release after the last item -> StopIteration).
- reversed(range) name uses CPython's range_reverse test on the original range (C long per OS); iter(str subclass)
  is str_iterator.
- Rows for all of these in iterator_types.py. Cases (iterator_types, threading_shared_iterators, array_memoryview,
  memoryview_*, dict_*, class_dict_view) pass on 315/314/313 on Windows and Linux.
## 2026-12-11 - Q1b T7 (branch followups): array subclass __buffer__, pickle bytes, slice texts

- Plan: work/q1b_plan.md (T7); owner: byte-equal pickles. `BufferProtocol.exportSelf` builds the view through the new
  `PyRuntime.memoryviewNative` (the payload part of `memoryview1`, no PEP 688 dispatch), so `super().__buffer__(flags)` and
  `array.array.__buffer__(self, flags)` in a subclass no longer recurse; `v.obj` is the subclass instance. For a subclass whose
  Python `__release_buffer__` exists, the view returned by `__buffer__` calls it when released directly (`PyMemoryView.releasedThrough`);
  `releaseSelf` (what `super().__release_buffer__(view)` runs) releases with `release(false)`, so it is not called twice.
- Pickle: `ArrayMethods.reduceEx` always uses `tolist` below protocol 3 (`u` too). `NativeFunction` has a `module` field
  (`NativeTypes.fn(PyModule, ...)` and the array reconstructor set it); `__module__` is the module's own name object (None when
  unset), `__self__` the module; `len.__self__` is the builtins module. `NativeTypes.define` gives each native class its own
  `new String` module name (not for builtins) and qualified name, so a protocol 4 pickle writes `array`, `_array_reconstructor`,
  `array`, `array` in full (49/42/43/81/89/89 bytes for `array('i', [1, 2, 3])`).
- Protocol 0 floats: the defect was `float(b'1.5')` (pickle's FLOAT opcode): `float()` of bytes, bytearray and memoryview now
  parses the text (`PyRuntime.floatOfBuffer`; bad text is `ValueError: could not convert string to float: b'x'`).
- Texts: `ArrayOps.checkSliceIndices` (get, set, del; step, start, stop order, before the value checks of an assignment) gives
  `slice indices must be integers or None or have an __index__ method` (3.15: without `or None`); `a * n` with `n` outside 64
  bits is `OverflowError: cannot fit 'int' into an index-sized integer` (also negative).
- Cases: new `array_subclass_buffer`; section C of g5 appended to `array_export_resize` (section 8); section B and the memo opcode
  rows appended to `pickle_builtin_types` (the `reduce_ex 2` row indexes `r[1][1]`, not `r[1][2]`: the tuple IndexError text of
  pyJVM is `index out of range`, CPython `tuple index out of range`, shared `normalizeIndex`, not part of T7).
- JVM_BACKEND.md: the array gaps list had no pickle-size or recursion line to remove.
- Gates: the nine array/pickle cases PASS on 315/314/313 on Windows (25 PASS, array_315_codes skipped on 314/313) and on Linux (same);
  `tests/test_array_exports.py` 5 runs PASS on both OSes; W-min clean (methodsize 7458 methods, 0 over 8000); K-min clean (core 171
  PASS, old 12, lmin 26). Logs E:\pyjvm-work\q1b\t7\ (win_cases.log, wmin\, exports_win.log).

## 2026-12-11 - Q1b T8 (slot A, base 7775479, not committed): ctypes from_buffer(array)

- Plan: work/q1b_plan.md (T8); owner default: arrays only, `from_buffer(bytearray)` and `mmap` stay refused.
- `CtypesRawModule.rawAddress`: a contiguous view whose source is an `ArrayData` gives `arr.address() + view.start` (the array moves to
  its native block once; 0 for an array that never had storage). `basics.py` `from_buffer`: the early refusal names only `mmap`.
- Divergence from design point 3: the result now always keeps `buf` (its own `memoryview(obj)`), also when `obj` is a memoryview (PyPy
  kept the argument). CPython keeps its own `PyMemoryView_FromObject(obj)` too. Keeping the argument was a use-after-free: after
  `m = memoryview(a); x = from_buffer(m); m.release()` nothing reachable held the export, so the array could grow and free the block
  under `x` (CPython: the array stays locked; the new case checks it).
- New case `ctypes_from_buffer_array` (g5 section A minus bytearray, plus sliced/cast/read-only/strided views, a released view argument,
  a `with` block, simple type and Structure keepalive, a subclass). `test_ctypes_pyjvm` array row now `1`; `test_array_exports` new
  `ctypes` stress section (4 sharers, 1 appender, 2 s). PATCHES.md, JVM_BACKEND.md, cpython_tests.md updated.
- Gates: ctypes_* and array_* (23 cases) PASS on 315/314/313 on Windows and Linux (67 PASS + 2 version skips each); test_ctypes_pyjvm,
  test_ctypes_raw, test_ctypes_threads, test_array_exports 36 passed on both OSes; test_ctypes_cpython: every pinned file passes on both
  OSes, no hs_err; W-min clean (methodsize 7465, 0 over 8000; 15/15 cases); K-min clean (new 3+1+1, core 171, old 12, lmin 26).
- Open: nothing new pinned. `test_frombuffer.test_from_buffer` still fails (cpython_tests.md P9): after `self.assertRaises(BufferError,
  a.append, 100)` the test frame's dropped views stay reachable (also a plain memoryview; a try/except in the same frame does not keep
  them) - a runtime retention bug on unittest's assertRaises path, pre-existing, for the queue. Probes E:\pyjvm-work\q1b\t8\probe_fb*.py.
  The lane venvs have no pytest-timeout on Windows (overall WaitForExit timeouts used). Logs E:\pyjvm-work\q1b\t8\.

## 2026-12-11 - Q1b T8 review fix round 1 (slot A, base 7775479, not committed)

- Lost writes at the heap-to-native switch: `ArrayData.address()` now sets a volatile `moving` flag and fences before copying; heap
  writers (`put`, `putRaw`, `write`) fence after the write and check `!moving && store == h` (`landed`), else repeat the write under the
  monitor into the live storage. `copy` into a heap destination runs under the destination's monitor. Native arrays stay lock-free;
  heap writes cost a fence plus two volatile reads. New `test_array_exports` section `switch` (30 rounds, 'B'/'i' items and slices,
  256 KiB): fails on the old ArrayData (6-11 items lost per round), passes now.
- `from_buffer` calls a new `_pyjvm_rawffi.share_address`; `raw_address` refuses arrays again, so `from_buffer_copy(array)` copies
  through the view and leaves the array on the heap (its audit address stays 0, as before T8). An array without storage shares a static
  non-NULL 16-byte global block (CPython's emptybuf; measured: addressof != buffer_info()[0], cast value not None, buffer_info (0, 0)).
  Rows in ctypes_from_buffer_array and test_ctypes_raw.
- Gates: 23 cases x 3 lanes on both OSes 67 PASS + 2 skips; 4 pytest files 37 passed on both; test_ctypes_cpython pinned 19+3s (Win),
  21+1s (Linux); W-min clean (methodsize 7472, 0 over 8000; 15/15; 7 passed).

## 2026-12-11 - Q1b T8 fence cost (slot A vs 7775479, Windows 3.13, ABBA, 10 JVMs per side, best/median)

- Round 1 measured: a[i]=v on 'i' and 'B' (1M), slice64, frombytes, readinto, pack_into all within +-2.3%; only
  `memoryview(a)[0:4096] = bytes(4096)` regressed, +82% best / +42% median (one fence per byte through setUnsigned).
- Fix: `PyMemoryView.setSlice` writes a unit-stride slice of an array in one `ArrayData.write` (one landed() check). Re-measured:
  that row is 0.0059 s base vs 0.0007 s now (-88%), the others -3.5%..+1.4%. The `switch` stress gained a memoryview-slice variant (40 rounds).
- Acceptance rerun after the change: cases 67 PASS + 2 skips on both OSes; 4 pytest files 37 passed on both; ctypes_cpython 19+3s Win,
  21+1s Linux; W-min clean. Bench scripts and results: E:\pyjvm-work\q1b\t8\bench\ (r1 before, r2 after); scratch worktree removed.

## 2026-12-11 - Q1b T13: Windows ST list-comprehension cost of T4 (investigation, no code change)

- Reproduced against 4e659aa (pre-T4, with T5/T6): perf_iter_t4.py, 3.13, Windows, ABBA 10 rounds, one JVM per run:
  ST comp +6.3% / +5.8% / +4.3% best in three series (73830a3 vs 4e659aa).
- Not the per-element code: C2 LogCompilation inline trees of ConformanceMain.comp are the same in the hot loop
  (iterStep -> PyListIterator.step, frameSetLocalValue, listAppend -> ArrayList.add) on both builds. iterStep with a
  PyListIterator test first: still +5.5%. iter() with T4's named-iterator body moved out of line: still +4.5%.
- It is G1 heap state: the comprehension grows a 1M-element list whose arrays are humongous with the default 8M
  regions. With the GC behaviour pinned the cost is gone: -Xmn1g +0.1%, -XX:G1HeapRegionSize=32m -0.9%,
  -XX:+UseParallelGC +1.0% (best of 10, ABBA). T4 shifts allocation and GC timing before the row (the range iterator
  no longer allocates a BigInteger per element: about 185 MB less in the setup, JFR), which moves G1's young sizing and
  GC points. Reverting iter()'s named iterators (tuple/str/dict) happens to move it back (-1.5% / -2.5%), but that
  undoes T4. No behaviour-preserving code fix; scripts and logs in E:\pyjvm-work\q1b\t13\ (series.ps1, abba.py,
  res\s1..s7). The MT tuple/str +8-10% rows of T4 stay under every GC setting (a real cost of T4, recorded here).
  Owner closed T13 on 2026-12-11 with this cause recorded; no follow-up ticket.
## 2026-12-11 - Q1b T9 byte consumers refuse non-contiguous memoryviews (slot A, on 3d1556d, not committed)

- One check: `PyMemoryView.requireContiguous(Object)` (BufferError, after `NativeSubclass.unwrap`); `IoUtil.bytesLike` uses it. Added at:
  `PyRuntime.requireBytesLike` (find/index/count/startswith/endswith/replace/translate/split/strip/partition/join), `PyRuntime.contains`
  (`m in bytes`), `Codecs.bytesOf`, `HashArgs.bytes` (BufferError instead of its TypeError), `ArrayMethods.frombytes` (before the item-size check).
  TypeError consumers with the consumer's own text: `bytes + m` / `bytes.fromhex(..) + m` (`PyRuntime.add` falls to `BytesSupport.concatBuffer`),
  `bytearray += m` (`PyRuntime.iadd`), `str(m, enc)` (`NativeSubclass`); `bytearray.extend` and `bytes.join` already mapped the error.
  Writers (`IoUtil.fill`/`bufferSize` for readinto of BytesIO/BufferedReader/file/os/Windows socket, `StructModule.writable` for pack_into):
  a strided view is "not read-write bytes-like", checked before any read or write. Posix `recv_into` already refused it.
- Case: `memoryview_noncontiguous` gained 8 view shapes x 49 consumers (incl. socketpair send/recv_into, os.write, file, BytesIO). Writer rows print
  the exception type only: their texts differ by lane (see below). `JVM_BACKEND.md`: the "bytes + strided view concatenates" gap removed.
- Divergences from the ticket: (1) `int.from_bytes` refuses a strided view on 3.15 only; live 3.13.18 and 3.14.10 accept it (the g9 .out files'
  3.14 column did not match the live interpreter), so the existing 3.15 gate in `IntMethods` stays. (2) Not done, left out of the case: the writers'
  wording per lane (CPython 3.13/3.14: `readinto() argument must be ...`, pyJVM prints `readinto() argument 1 must be ...`; `struct.pack_into`
  wording per lane is unverified for 3.14 (the 3.14 probe file appears to hold 3.15 output); Windows `recv_into` prints `readinto()` not `recv_into()`).
  Also open (not contiguity): `bytearray.__setitem__` (T6), `int(m)`, `float(m)`, `compile(m)`.
- Gates: 44 cases x 3 lanes on Windows 130 PASS + 2 skips; Linux 127 PASS, only `socket_posix_names` fails on all lanes (getaddrinfo scope id of
  fe80::1; it fails identically on the unmodified 3d1556d clone, so not from T9). W-min clean (methodsize 7473, 0 over 8000; 15/15; 7 passed).
  K-min clean (new 3/3 + reruns, core 171 PASS, old 12, lmin 26; methodsize 0 over 8000).

## 2026-12-11 - Q1b T9 fix round 1 (slot A, on 3d1556d, not committed)

- Released strided view: `PyMemoryView.requireContiguous` calls `checkReleased()` first, so every consumer gives CPython's ValueError.
- `re`: `SreSubject` refuses a strided view as subject (`expected string or bytes-like object, got 'memoryview'`). CJK codecs: `_multibytecodec._buffer_arg`
  raises the BufferError (the Python wrapper copied the logical bytes before `CjkModule`; `CjkModule.decode` checks too).
- Read-only targets (pre-T9 data loss): `IoUtil.bufferSize` refuses `bytes` and read-only views before anything is read, with the consumer's own text:
  BytesIO/BufferedReader `readinto() argument` / `readinto1() argument` (no number), FileIO `readinto() argument 1`, Windows `recv_into() argument 1`.
  Rows check the data left in socket/BytesIO/BufferedReader, FileIO.tell() and the pipe (os.readinto row POSIX-gated, type only).
- Case rows: released strided consumers (19), re and gbk over the 8 shapes, 5 read-only/strided targets x 6 writers. Queue item: `bytes.startswith((m,))` fails for memoryviews.
- Gates: see the report of the round (cases, W-min, K-min).

## 2026-12-11 - Q1b T12 (slot A, on 26f29f0, not committed): bytearray BufferError on resize while exported

- Design: Q1 T4's ArrayData export registry copied into `PyByteArray` (weak `Export` records, `register`/`purge`, `prepareResize` runs
  `System.gc()` outside the monitor when an unreleased export remains, `checkResize` raises CPython's BufferError). `memoryview(ba)` /
  `ba.__buffer__` go through `PyMemoryView.ofByteArray` (registered under the bytearray's monitor). Checks in every resize: append, extend,
  clear, take_bytes (3.15: always, also take_bytes(0)), pop, remove, insert, `+=`, `*=`, `del a[i]`, `del a[slice]` (extended slice: always,
  even empty), length-changing slice assignment, `bytearray.__init__` of a subclass (3.13/3.14: not empty->empty; 3.15: always).
  Same-size resizes never check (empty growth, `*= 1`, `+= b''`, clear of empty). Argument conversion errors come first.
- extend converts every item before the check (a bad item appends nothing): `extendInPlace` appends a list/tuple of plain ints straight in
  and undoes them on error (no export); otherwise `extendBytes` builds the bytes first. bytes/bytearray arguments use `toByteArray`.
- New case `bytearray_export_resize` (8 sections incl. a threads row). JVM_BACKEND.md paragraph after the array exports one.
- Gates: Windows 93 related cases x 3 lanes 273 PASS + 6 version skips; Linux only the pre-existing socket_posix_names (all) and
  zlib_streams (3.15). 20/20 repeats on 3.13 on each OS. K-min clean (new 3+2, core 172, old 12, lmin 26; methodsize 0 over 8000). W-min clean (javac, methodsize 7491/0 over 8000, 7 passed, 15/15).
- Cost (Windows 3.13, ABBA 10+10 vs 26f29f0, bench in E:/pyjvm-work/q1b/t12/bench): each row alone (iso.ps1): append +1.3% best/+3.3% median,
  extend(bytes) -9%, extend(list) -1%/-4%, += 0%/+0.6%, pop +1.5%/+0.6%. Mixed run (all rows in one JVM, r8): append +1.4/+1.0, extend -27/-20,
  += +7.8/+10.4, pop +10/+12; the += row is bimodal across JVMs (36-60 ms) in the mixed run only, mostly gone with a fixed heap (-Xms2g),
  so a GC/JIT-state interaction, not the check (AA control: +-3%). memoryview create+release +50-80% (the registry; T4's array has the same).
- Open (not fixed): BytesIO.getbuffer exports are not tracked (write/truncate/close do not raise); `ba[::2] = b''` gives ValueError (CPython
  deletes); bytearray index arguments ignore `__index__`; explicit `inst.__init__(...)` on a bytearray subclass is a no-op; a subclass's Python
  `__release_buffer__` is not called and `m.obj` is the payload; a temporary view in a running frame keeps the bytearray locked (as T4/T8);
  ctypes from_buffer_copy leaves an unreleased view (one GC on the next resize).

## 2026-12-11 - Q1b T12 fix round 1 (slot A, on 26f29f0, not committed)

- Threads mode: `PyByteArrayMethods.call` converts append/insert/extend arguments (`item`, `extendBytes`: `__index__`, iterators,
  `__buffer__`) before taking the bytearray's monitor, then prepareResize, then check+mutate under it. A view such Python code drops no
  longer gives a false BufferError. extend stays atomic; `ba.extend(ba)` and a generator appending to `ba` unchanged. Case sections 8a
  (one thread) and 9 (after a thread ran) cover it. Not covered: `ba.__iadd__(exporter)` called as a method in threads mode still runs
  `__buffer__` under the monitor.
- memoryview(bytearray) cost: no monitors in ofByteArray/register/purge/release while `!SyncSupport.MT`, and the exports list stays
  allocated (`exported()` = volatile read + isEmpty). Alone: +81% -> +39% vs base (best 9.2 -> 12.7 ms per 200k create+release).
- Gates: Windows 93 cases x 3 lanes 273 PASS + 6 skips; Linux only the known socket_posix_names / zlib_streams(3.15); 20/20 repeats on
  3.13 both OSes; W-min clean (methodsize 7495, 0 over 8000). ABBA r9: append +1.8/+1.5, += +4.4/+4.6, pop +8.8/+8.6; with -Xms2g (r9x):
  append +1.9/+0.7, += -1.4/-6.2, pop +1.4/+1.6 (all within 3%).

## 2026-12-11 - Q1b T12 fix round 2 (slot A, on 26f29f0, not committed)

- Threads mode: `PyByteArrayMethods.call` sends `__iadd__`, `__imul__`, `__setitem__`, `__delitem__` (after unwrapBytesArgs and slotArity,
  in call0's order) straight to PyRuntime iadd/imul/setitem/delitem without the outer monitor; those convert, prepare, then lock. Closes the
  round-1 open item (a dropped view made by `__buffer__` / `__index__` gave a false BufferError). Section 9 rows for the dunder forms.
- Gates: bytearray_* + inplace_method_attributes + the new case on 3 lanes: Windows 36/36, Linux 36/36; 20/20 repeats on 3.13 each OS;
  W-min clean (methodsize 7495, 0 over 8000).

## 2026-12-11 - Q1b T12 fix round 3 (slot A, on 26f29f0, not committed)

- `PyRuntime.byteArraySetSlice` (both paths) and `delitem` with a slice on a bytearray: the slice bounds' `__index__` runs first, then
  the indexes are computed from the size inside `synchronized(array)` together with the write/deletion (new helper `sliceIndexes`).
  Before, the extended-slice write was unlocked and both used a size read outside the monitor. A list's `del l[slice]` now also takes its
  size after the bounds' `__index__` (as CPython).
- Case section 10: a thread resizes while the main thread does `a[::2] = ...`, `del a[5:9:2]`, `a.__setitem__(slice(1, None, 3), ...)`;
  prints no errors. Found, not fixed (pre-T12, queue): reading `a[::2]` while another thread resizes can raise IndexError
  (`binarySlice` reads the size once, then each byte); the row avoids slice reads.
- Gates: bytearray_* + inplace_method_attributes + the new case on 3 lanes, Windows 36/36 and Linux 36/36; W-min clean.

## 2026-12-12 - Q1b T11 (slot A, on 5dd67d8, not committed): docs, queue marks, full gates

- Docs: JVM_BACKEND.md (G5 nested-lambda gap and the `bytearray().__iadd__` / `float(b'1.5')` gap lines removed; Compiler line rewritten to the T5
  leftovers; Buffers, special-methods and iterator leftovers added), work/queue.md (items 5-7 done; new items 8-16 from the T1-T13 leftovers, item 8
  = ctypes callbacks on C-created threads run without `SyncSupport.MT`), work/q1b_plan.md (status table). No other file edited.
- Windows full gates (E:\pyjvm-work\q1b\t11\logs\, fresh caches, exclusive lock): methodsize 7496 methods 0 over 8000; pytest
  (PYJVM_REQUIRE_CTYPES_TEST=1) 381 passed, 198 skipped, 2 xfailed, 0 failed (25 min); conformance 315 507/0 fail/3 skip, 314 492/0/18, 313 483/0/27
  (2026-12-10: 499/0/3, 484/0/18, 474/1/27); compare.py problems 0; `sqlite3_types` passes on 3.13.
- Linux full gates (WSL ~/pyjvm-n5-A, logs ~/pyjvm-work/logs/pyjvm-n5-A-5dd67d8/, copies in E:\pyjvm-work\q1b\t11\linlogs\): methodsize 0 over 8000;
  pytest 546 passed, 30 skipped, 2 xfailed; conformance 315 504/3 fail/3 skip, 314 490/2/18, 313 481/2/27; strict 807 PASS, 1 FAIL.
- Failures: socket_posix_names (all lanes) and zlib_streams (3.15) are the baseline. Outside it:
  (a) `time_struct_time_and_strftime` also fails on 3.14 and 3.13 (baseline: 3.15 only). Fails 2/2 on each lane at 5dd67d8 and also at main
  3cd1879 (lane 314 and 313, 1 run each), so it is not from Q1b. The one differing row is `... 1970 GMT 0 9 1970 0` (CPython) against `... 1970 UTC ...`
  (pyJVM): a timezone-name text on a box whose zone is America/New_York; environmental/pre-existing.
  (b) strict q018 `test_dict.py::DictTest.test_dictitems_contains_use_after_free[objects]`: `(0, X()) in d.items()` raises `RuntimeError: dictionary changed
  size during iteration` on pyJVM (CPython passes). 5/5 reruns at 5dd67d8 fail, so it is not a flake. Likely T4's dict items iterator (sticky
  changed-size check) meeting `__eq__` that mutates the dict; main 3cd1879 PASSES it 3/3 (a worktree ~/pyjvm-main3cd, logs ~/pyjvm-work/q1b-t11/recheck/pyjvm-main3cd/), so this is a Q1b regression, not baseline. Not fixed here.
- Scripts: E:\pyjvm-work\q1b\t11\ (wfull.ps1, lfull.sh, recheck.sh).

## 2026-12-12 - Q1b T14 (slot B, on 4853380, not committed): dict view membership regression from T4

- Cause: `PyRuntime.contains` had no branch for `PyDictView`, so `x in d.items()` / `x in d.keys()` iterated the view and compared each
  element. Harmless before T4; T4 (73830a3) made the entry iterator raise "dictionary changed size during iteration" at the end
  (`PyDict.entrySet().iterator().hasNext0`) and gave keys views `PyDict.keyIterator` (size check before the end test), so an `__eq__`
  that mutates the dict now raised. CPython never iterates there (dictitems_contains: look the key up, hold the value, compare).
- Fix: `PyDictView.contains` (keys: `map.containsKey`; items: a 2-tuple or tuple subclass only, `getOrDefault(key)`, then identity or
  `==` against the second item; unhashable keys raise TypeError as CPython; before they gave False). `PyRuntime.contains` sends keys and
  items views there; values views still iterate (CPython has no `dictvalues.__contains__` and raises on a size change, already matched).
- Same path, found while testing: `PyDict.find` restarted the probe on every version bump, so an `__eq__` that inserts into the dict
  restarted forever (`K() in d` grew the dict to ~344M entries before failing). Now as CPython's do_lookup: restart only when the
  entry arrays were replaced (resize) or the compared entry's key changed (deleted/cleared). Iteration paths untouched (T4's thread
  safety and the dict loop speed path are unchanged by construction; `iterator_types`, `threading_shared_iterators` pass).
- New case `dict_view_contains_mutation` (items/keys/values membership with clearing/growing `__eq__`, dict `in`/`get`, set-like ops that
  agree with CPython, dict ==, list/tuple `in`, a threads row). CPython 3.13/3.14/3.15 print the same.
- Gates: Windows 14 dict*/iterator*/set_iterator* cases x 3 lanes: 40 PASS + 2 version skips (frozendict_basic); Linux the same 40 + 2;
  strict on Linux: piece q018 25/25 PASS and all 53 test_dict.py lines PASS (test_dictitems_contains_use_after_free included);
  W-min clean (javac, methodsize 7497 / 0 over 8000, 7 passed, 15/15 cases). Logs: E:\pyjvm-work\q1b\t14\, ~/pyjvm-work/q1b-t14/.
- Not fixed (pre-existing, same at 3cd1879 by the T4 diff): views have no `isdisjoint` / `__contains__` attributes and `type()` names them
  `dict_view`; `d.items() & {...}` and `{...} & d.items()` with a mutating `__eq__` give 0 (CPython: RuntimeError); `d.keys() == {...}`
  with a mutating `__eq__` gives True (CPython: RuntimeError).

## 2026-12-12 - Q2 T0 (slot A, on 212cdb4, not committed): environment, slots, baselines, spikes; step 4 pending (lead-run)

- Slots: WSL clone diffs saved first (A: only untracked `.venv313`; B: the T14 patch, 4028 bytes, already in ea0636b) to `E:\pyjvm-work\q2\t0\wsl-n5-{A,B}.*`; both worktrees and both
  clones then at 212cdb4 (`git checkout --detach q2`, `refresh_one.sh <A|B> win/q2`). Facts: `work/q2/env.md`.
- Baselines on 212cdb4: W-min (Windows, slot A) 15/15 cases, 7 pytest, methodsize 7497 / 0 over 8000, pass list identical to Q1b T11's (`q1b\t14\wmin`). K-min (clone A) core 172 PASS / 2 SKIP of 174,
  old 12, lmin 26 + 1 SKIP, pass list identical to the last Q1b K-min (26f29f0, T9). Golden `sys.builtin_module_names` (3.15): `work/q2/builtin_names_{windows,linux}.txt` (72 and 76 names).
  Benchmarks, three runs per OS under the exclusive lock: medians in `work/q2/env.md` (e.g. calls/runtime 236672 ns Windows, 199625 ns Linux).
- Spikes (`work/q2/spike.md`): S1 the `--config patch.crates-io.pyjvm.path` route resolves offline on both OSes (no fallback needed); S3 a Rust cdylib's static `#[repr(C)]` table is read by ctypes under
  3.15, 3.14, 3.13 on both OSes; S6 a `ScopedValue` bound around a downcall is bound inside the upcall, and an exception thrown in an upcall ends the JVM (exit 1) on both OSes.
  S4 and S5: `tools/run_cpython_test.py --jvm-only` with the guard runner works on Windows (the symlink step works, no junction needed), but `test_bisect` and `test_json.test_decode` fail to import:
  `_imp` has no `_override_frozen_modules_for_tests` (used by `test.support.import_helper.frozen_modules` / `import_fresh_module`). Same on Linux. A1/A3 must expect `import-error` for such files
  (a pyJVM gap, not T0's file). S2 (proc-macro crate with syn offline) waits for step 4.
- Found, not fixed: no lane venv has `pytest-timeout` (W-ext/K-ext apply `--timeout` only when it imports); clone A's `.venv314` has no pytest. Orphan `Cargo.lock` entries (the four macro crates before a
  member uses them) make `cargo ... --locked` fail ("cannot update the lock file", probe `q2\t0\lock_probe.py`): so step 4 copies only the vendor directories, and E5 creates the lock entries.
- Written: `work/q2/{env.md,spike.md,builtin_names_windows.txt,builtin_names_linux.txt,wext.ps1,kext.sh}`, `.gitignore` (`/work/n0/bc-*/`, `/work/n0/c-*/`), `E:\pyjvm-work\q2\brief_common.md`.
  Step 4 (lead-run) is prepared in `E:\pyjvm-work\q2\t0\`: `vendor-scratch\`, `step4_lead.ps1`, `step4_check.py`.
- Step 4 done (lead): proc-macro2 1.0.107, quote 1.0.47, syn 2.0.119, unicode-ident 1.0.27 added to `rust/vendor/` (existing 548 files unchanged); `rust/Cargo.lock` deliberately unchanged, its four entries
  are deferred to E5 (orphan entries break `--locked`). THIRD_PARTY_LICENSES 4.6-4.9 added, `tests/test_licenses.py` 8 passed on both OSes; `rust/.gitattributes` `vendor/** -text` already covers the new files.
  S2 passed on both OSes (cold build about 3.1 s). Open gaps for later tickets: `_imp._override_frozen_modules_for_tests` is missing (breaks every test file using `import_fresh_module`);
  `~/pyjvm-n5-A/.venv314` has no pytest; no lane venv has pytest-timeout.

## 2026-12-12 - Q2 A1 (slot B, on 05c396e, not committed): audit tool, module table, skip reasons

- New: `tools/phase4_audit.py` (`imports`, `tests`; `report` is left to A4), `tools/phase4_probe.py`, `tools/phase4_modules.json` (94 entries: the roadmap's tiers A-E plus 30 proposed-tier
  entries with a `reason`; about 200 test ids per OS after `.*` expansion), `tests/test_phase4_audit.py` (33 tests, pure functions plus host-interpreter subprocesses, no JVM),
  `work/q2/audit/deselect.txt`; one addition to `tools/pyjvm_regrtest.py` (`SKIPREASON <id> <reason>` after the RESULT lines).
- Decisions beyond the ticket: the audit passes deselections in `C1_DESELECT` (the guard's file reader would keep a trailing `# reason` in the name); the guard has no whole-class form, so
  `test_os:Win32KillTests` is the four methods `test_windows:Win32KillTests.<m>` (the class lives in `test_os/test_windows.py`). Proposed tier A entries import the public module
  (`_datetime` -> `datetime`), as the ticket words it. TSV has extra columns `status attempts detail` after the five of the ticket; a timeout is repeated once and counted.
  Tier E status is judged per import name; `tkinter` raising for `_tkinter` counts as its own name. Optional table keys: `attrs` (`os.fork`), `pty` (`_curses`). `--python` option added.
  Run lock taken per JVM run in Python (same slot files as RunLock.ps1/run_lock.sh), per test id for `tests`.
- A test file that fails to import is a `test-import-error` with its cause recorded (`imp-override-frozen-modules` for `_imp._override_frozen_modules_for_tests`): `test_bisect`, `test_operator`,
  `test_strptime` all show it on Windows; nothing crashes. So `tests --only bisect` cannot show equal statuses on both sides until `_imp` has that function.
- Proposed-tier test id dropped (not in the corpus): `test_cprofile` (for `_lsprof`). All others exist.
- Checks (3.15 lane): `imports --only tkinter,_tracemalloc` -> `tier-e-generic` on both OSes; `--only bisect,cmath,fcntl` -> ok/import-fail/`absent-ok` (Windows fcntl) and ok/import-fail/ok on Linux;
  `tests --lane 313` without `--corpus` refused (exit 2) naming the answer-6 directories; `test_phase4_audit.py` 33 passed on both; `test_ctypes_cpython.py` Windows 19 passed 3 skipped, Linux 21 passed 1 skipped.
  SKIPREASON seen on both sides (`test_strptime` CPython; `test_context`, `test_string` on pyJVM, the latter exercising the impl-detail rule). Logs: `E:\pyjvm-work\q2\a1\`.
- Review fixes (same day, still uncommitted; `test_phase4_audit.py` now 38 tests incl. a Windows-only junction test):
  1. RESULT/SKIPREASON parsing: status is the last token of the fixed vocabulary, the id is everything before it, so `test.x.T.m (i=1) skipped` keeps its params. For the rate, subtest lines fold
     into the parent on both sides (`fold_subtests`): FAIL/ERROR of any subtest fails it, else its own `ok` passes it, else skipped; skip reasons of the subtests are joined (`" | "`). A parent
     whose subtests pyJVM skips all as impl-detail leaves D; a CPython parent that passed with a skipped subtest stays in D. The result JSON keeps the raw lines.
  2. `cpython-error` no longer folds into `ok` (`module_import_status` / `module_status` return it). 5. `absent-ok` wins over `ok` for a module (posix on Windows, nt on Linux).
  3. `--pty` runs in the per-id cwd (`pty_run_in`, a copy of the pty branch of `run_cpython_test._run` plus `cwd`), per-id directories live under `<out>/cwd-<os>-<lane>/`, so `hs_err_text` finds the logs.
  4. Cold build: `warm_build` runs `cached_build` in a child of the lane python under a run-lock slot with a 3600 s timeout, tree-killed on expiry; docstring corrected. selfhost.py untouched.
  6. `RunLock._try`: PermissionError is busy only if the slot file exists, else raised; the slot is recorded in `held` right after `os.open` and `release` also removes an empty file of its own.
  7. `link_directory`: symlink, else on Windows `mklink /J` (timeout 30).
  Recheck: on 3.15 a test with a skipped subtest prints no parent `ok` line, only `RESULT <id> (i=1) skipped`; such a CPython test folds to skipped and leaves D (docstrings and the canned
  case now use that real output). `RunLock.release` leaves a slot whose `read_text` raises PermissionError (test added). `test_phase4_audit.py`: 39 passed Windows, 38 passed + 1 skipped WSL.
## 2026-12-12 - Q2 E1 (slot A, on 05c396e, not committed): R1-01 `ExtensionRegistry` and `--ext-path`

- New `ExtensionRegistry` (package-private): one `LinkedHashMap<String, Supplier<PyModule>>` of every name of the two old switches (`PyRuntime.importNative`'s six and
  `ImportSupport.createNative`'s), each a lambda; POSIX names (and the POSIX `_socket`) inside `if (!WINDOWS)`, Windows names inside `if (WINDOWS)`; `_ctypes.*` and the CJK codec
  family in loops; its own `WINDOWS`; `notFound` moved here. `ImportSupport`: `createNative`, `POSIX_ONLY`, `WINDOWS_ONLY`, `platformNames` gone, `NATIVE_NAMES` = `builtinNames()`,
  `typingModule` package-private. `importNative`'s switch is `ExtensionRegistry.create(name)` (caches, shortcuts, `NATIVE_LOCK`, registration unchanged). `_imp.is_builtin` /
  `create_builtin` ask `knows` (built-in only until E3).
- Compiler: `Compiler(..., ext_modules=frozenset())`, the three `NATIVE_MODULES` tests also accept `self.ext_modules`; `compile_source`, `driver.plan_compile` / `compile_file` take
  `ext_modules` by keyword (the driver's is a dict module -> archive from `pyjvm315/ext/paths.module_names`, for the "both a source module and an extension module" `CompileError`).
  `cli --ext-path` (repeatable, split on `os.pathsep`; a bad path is `pyjvm315: error: --ext-path: ...`, exit 2).
- Tests: `tests/test_extension_registry.py` (golden list, every name imports via `BuiltinImporter`/`_imp.create_builtin`, other-OS module error, `is_builtin`, class-load log has no
  other-OS class, `ext_modules` program raises `ModuleNotFoundError` until E3), `tests/test_ext_path.py` (constant pool, byte identity on 50 conformance sources, `module_names`, CLI).
  Each run 3x alone: Windows and Linux (3.15) 10 + 2 passed every time; Windows `tests/test_import_runtime.py` 7 passed; methodsize 7562 / 0 over 8000 on both OSes.
  Logs: `E:\pyjvm-work\q2\e1\`, `~/pyjvm-work/q2/e1/`. Full gates and benchmarks: lead.
- Review (fresh Opus): clean. All 545 `tests/conformance` sources compile byte-identically with the base and E1 compilers.
- Lead full gates (exclusive lock, scripts and logs `E:\pyjvm-work\q2\e1\gates\`):
  - Windows: methodsize 7562 / 0 over; pytest 391 passed, 1 failed. The failure was `test_ctypes_pyjvm.py::test_package_files_and_native_names_agree`, which read the `_ctypes.*` names from `ImportSupport.java`; it now reads `ExtensionRegistry.java` and passes.
  - Windows conformance 508/0, 493/0, 484/0 (compare.py 0 problems); 3000-case probe 2920 compile (min 2918); W-min clean.
  - Linux: pytest 557 passed, 0 failed; conformance at baseline only; strict 808 PASS / 0 FAIL; K-min (`KMIN_COMPILER=1`) clean.
  - Benchmarks (Windows, 3 runs per side, ABBA): every kernel within 1.015 of the base. calls/runtime is 1.037 of T0, but the base itself drifted to 1.05 of T0 that day.
  - Startup cost: `print('hi')` median 115.5 ms on the base, 122.7 ms on E1. The +7 ms is the registry's 51 lambdas linked in its static init.

## 2026-12-12 - Q2 G1-X1 (slot B, on bed3ef3, not committed): `_imp` functions for CPython's test support

- Grep of `_imp.` in Lib/test/support (3.15 corpus `E:\cpython`; the `E:\pyjvm-work\corpus\<tag>` trees of 3.13/3.14 do not exist yet, so those lanes were checked against the lane interpreters' own `_imp`, which has the same three names):
  `import_helper.frozen_modules` calls `_override_frozen_modules_for_tests`, `multi_interp_extensions_check` calls `_override_multi_interp_extensions_check`; elsewhere `test_ctypes/test_values` uses `_frozen_module_names`.
  Missing in ImpModule: those three. Still absent on purpose: `create_dynamic` / `exec_dynamic` (no extension loader until E3).
- Added to `ImpModule.java`, behaviour measured on CPython 3.13.18 / 3.14.10 / 3.15.2 (identical there):
  - `_override_frozen_modules_for_tests(override, /)`: C int (TypeError for str/float/None, OverflowError over 31 bits, bool accepted); stored; returns None. It changes nothing, as pyJVM has no frozen modules.
  - `_frozen_module_names()`: empty list (CPython returns its frozen table). So `test_ctypes` `test_values` frozen-table check will differ.
  - `_override_multi_interp_extensions_check(override, /)`: argument checked, then `RuntimeError: _imp._override_multi_interp_extensions_check() cannot be used in the main interpreter`, exactly CPython's behaviour in the main interpreter (pyJVM has only that one), so `import_helper.multi_interp_extensions_check()` raises there on both.
  - Argument-count and keyword TypeErrors carry the `_imp.<name>()` prefix as in CPython.
- New case `tests/conformance/imp_test_support.py`: the three functions plus, where `test.support.import_helper` imports, `frozen_modules`, `multi_interp_extensions_check` and `import_fresh_module`. The lane venvs do not ship the `test` package, so that section is skipped on both sides there; it was exercised only through the audit below.
- Gates: case PASS on 3.15/3.14/3.13 on Windows and WSL; W-min 15/15 cases, 7 pytest, methodsize 0 over 8000; K-min (javac methodsize lmin) clean, lmin 26 PASS 1 SKIP. Logs `E:\pyjvm-work\q2\g1x1\`.
- `tools/phase4_audit.py tests --lane 315 --only bisect` (Windows): before `test-import-error` (`imp-override-frozen-modules`), after `below-floor` (jvm ran 24.0 s, 22 ok / 24 ERROR of 46; CPython 46 ok). The 24 errors are the `TestBisectC` / `TestInsortC` classes: `import_fresh_module('bisect', fresh=['_bisect'])` gives None because pyJVM has no `_bisect` module (a real gap for the audit, not a harness issue).
## 2026-12-12 - Q2 E2 (R1-02): descriptor, signature strings, converter table, array calls

- Java (runtime, uncommitted in slot A): `ExtJson` (strict RFC 8259 reader), `ExtSignature` (D4 grammar plus `bind`, CPython's Python-function binding texts), `ExtConvert` (D7 table; unsigned ints are carried as the signed Java type of the same width), `ExtDescriptor` (D3 rules, `find` over the class path then `PYJVM_EXT_PATH`), `NativeFunction.ofArray`.
- Python twin `pyjvm315/ext/descriptor.py` (`parse_signature`, `loads`, `validate`, `dump`) and `pyjvm315/ext/schema/descriptor-0.schema.json`. `pyproject.toml` is untouched, so the schema file is not packaged (the tools run from a checkout, D9).
- Tests: `tests/test_ext_descriptor.py` with the probe `tests/native/ExtConvertProbe.java`. The binding oracle is the lane's own CPython running plain `def`s of the same shapes. Run the jsonschema test with `uv run --no-project --with jsonschema --with pytest --with pytest-timeout` and `PYJVM_REQUIRE_JSONSCHEMA=1`.
- Interpretations: `vec<T>` takes int and float scalars other than u8 only; defaults are type- and range-checked; `opt<obj>` is refused; a descriptor `libraries` map must be non-empty with paths exactly `META-INF/pyjvm/native/<tag>/<file>`; exception bases are the 31 D5 kinds; `find` raises ImportError for a built-in module name; missing or non-jar `PYJVM_EXT_PATH` entries are skipped with a trace line; the runtime reuses `Sqlite3Args.suggestion` for "Did you mean".
- Review fixes (Q2 E2): `toF64` follows `PyFloat_AsDouble` (float and float subclass by value; else the type's `__float__`, which must return a float; an int subclass by its value; else `__index__`). Texts and DeprecationWarnings per lane, generated in the test from the lane's CPython: 3.13/3.14 `T.__float__ returned non-float (type X)` and `__index__ returned non-int (type X)`, 3.15 `T.__float__() must return a float, not X` and `T.__index__() must return an int, not X`; a bool or strict-subclass result is accepted with a DeprecationWarning.
- Item errors of a `vec<T>` argument (rule for the E4 twin): a TypeError, ValueError or OverflowError from item i (or a subclass of one of them) is raised again as the same built-in type (the subclass's built-in base) with the text `item <i>: <original text>` and the original exception as `__cause__`; any other exception passes through unchanged.
- Signature errors report offsets in code points and name a non-BMP character as `U+1F600`, in Java as in Python. `ExtDescriptor.find`'s ImportErrors carry `name` = the module.

## 2026-12-12 - Q2 A1b (slot B, on 54849c6, not committed): run controls of `phase4_audit.py tests` for A3

- New options: `--budget-hours H` (checked before each id from the run start; ids not started get NO json and are listed in order in `<out>/not-run-<os>-<lane>.txt`, which is removed when empty; a resume runs them; a running id is never cut short) and `--order ticket|table` (default ticket: tiers B C D A E, table order inside a tier, proposed entries after the roadmap's own, then `test_asyncio*`, `test_socket`, `test_subprocess`, `test_signal`, `test_os*` last).
- Hang rule (`measure_id`): pyJVM timeout -> rerun with `-v`, 900 s -> last started test = stuck test -> `module:Class.method  # hang on pyJVM, <date>` appended to `work/q2/audit/deselect.txt` -> both sides rerun with the new list; a second timeout is final. All attempts are in `attempts`, the finding in `hang`. No open test (the -v rerun finished, or the hang was between tests) -> nothing deselected, `hang.note` says why.
- Crash: `hs_err_pid*.log` moved to `<out>/crashes/<os>-<lane>-<id>-<n>.log` before the cwd is removed (`crash_logs` in the json, status `crash`, no retry). Progress: one line per id in `<out>/progress-<os>-<lane>.log` (start end id status elapsed).
- Divergence: `tools/pyjvm_regrtest.py -v` used to buffer the unittest report in a StringIO and write it at the end, so a hung run showed no started test. With `-v` it now streams to stderr as tests start (without `-v` nothing changes).
- Tests: 50 in `tests/test_phase4_audit.py` (fake runners and a fake clock, no JVM, plus one subprocess test that hangs a real `-v` run on the host python): 50 passed Windows, 49 + 1 skipped WSL.
- A1b review fixes: (1) `last_started_test` reads only unittest's start format (`<method> (<id>) ... ` at column 0, method == id's last part) from STDERR (stdout carries a test's own prints; a pty merges both); a test is finished only by its own result right after ` ... ` or a later column-0 bare result line, indented subtest lines never finish it. (2) `pty_run_in` now raises `TimeoutExpired(..., output=<drained text>)`. (3) `deselect_entry(stuck, test_id, test_dir)` names nothing unless the test is `test.<id>[.submodule]...`; nested classes give `module:Outer.Inner.method` and `work/c1/regrtest_guard.py` now matches `__qualname__` (also in its `RESULT ... deselected` line). (4) `not-run-<os>-<lane>.txt` is rebuilt in a `finally` from disk: every id of the whole table on this OS (`--only` ignored) with no JSON, in run order; removed only when none. (5) `--budget-hours` is the TOTAL per (os, lane): `<out>/budget-<os>-<lane>.json` keeps the spent seconds (saved after every id and on exit), a resume gets what is left, `--reset-budget` starts afresh.
- A1b round 2: after an open test's output holds indented subtest result lines, `started_test` names nothing (`ambiguous`): unittest prints no parent line for a test with a failed or skipped subtest, so a hang in a later subtest and one in the next class's setUpClass / tearDownClass / tearDownModule give identical stderr. `hang.ambiguous` and a `hang.note` say so; nothing is deselected and the timeout stands. Tests with no subtest lines are still named.
- For A3: pass `--reset-budget` on the first run: the smoke runs of A1/A1b added to the budget files `budget-<os>-<lane>.json`.
- For A3: WSL runs in its own clone, so its hang deselections land in the WSL clone's `work/q2/audit/deselect.txt`; A3 must merge the two files (same line format) afterwards. A `-v` hang rerun only happens on the side that hung, so a name deselected on one OS is not applied on the other until merged.
## 2026-12-12 - Q2 E3 (R2-02, slot A, on 5404dbb, not committed): ABI v0.1, handles, errors, module loading

- Rust: `rust/pyjvm-sys` (D5/D6 types only, a layout unit test) and `rust/pyjvm-abifix` (cdylib fixture, handle path only, plus `typed_args` for typed handle-path params). Cargo.lock gains only `pyjvm-sys` and `pyjvm-abifix`.
- Java: `ExtAbi` (one `MemoryLayout` per struct; table and 34 stubs in `Arena.global()` via a holder class; every target ends in `catch (Throwable)`; pending error per frame; outside-a-call errors go to a per-thread slot read by the probe), `ExtModule` (descriptor, host library, init once per library file, table compared on every load, exception classes, `ofArray` per function), `NativeLoader.locateUrl`, `ExtensionRegistry.knows/create` consult `ExtDescriptor.find` after the built-ins.
- Python: `pyjvm315/ext/abi.py`, `extract.py` (child `python -I`, timeout 60; loads only abi.py and descriptor.py by file), `layout.py` (`write_layout`, `write_jar`, `make_descriptor`). Tests: `tests/test_ext_abi.py`, probe `tests/native/ExtAbiProbe.java`, `tests/ext/support.py`, twin `tests/ext/twins/pyjvm_abifix.py`.
- Choices (divergences): the struct sizes come from an extra fixture symbol `pyjvm_abifix_sizes`, checked by the probe and the test, not by the loader; an init failure is remembered per library (init runs at most once per process), other load failures are not; `handle_drop` of a global is a SystemError; `err_set_os` takes kinds 21-30 only (21 maps by errno like CPython's OSError); Java exceptions the runtime itself uses for Python errors (IllegalArgumentException -> TypeError etc., `PyRuntime.pythonExceptionType`) become that Python error, other ones a SystemError naming the class; a handle-path function that returns status 0 without writing a result is a SystemError ("returned no value"); a re-import returns the same module object (one per library file).
- OPEN, for the lead: D2's dynamic route does not work. importlib's `BuiltinImporter.create_module` (3.13-3.15) raises `'<m>' is not a built-in module` unless the name is in `sys.builtin_module_names`, which D2 says lists Java modules only. `test_dynamic_import_without_ext_path` is `xfail(strict=True)` until that is decided (options: list extension names there, or a meta-path finder, R1-05). The static route (`--ext-path`) works on both routes (PYJVM_EXT_PATH and a jar on the class path).
- Twin comparison leaves out pyJVM's own wording of `len()` of a non-sized object, `[1][5]` and `setattr` on an int (runtime-wide, not ABI).
- Perf note: `_imp.is_builtin` now scans the class path and PYJVM_EXT_PATH for each name that is not built in (each dynamic import of a top-level module).

## 2026-12-12 - Q2 E3 update (slot A, uncommitted): lead decision on D2, a meta-path finder for extension modules

- Supersedes the OPEN item and the perf note of the entry above. `_imp.is_builtin`/`create_builtin` answer for built-in Java modules only again (`ExtensionRegistry.knows` is back to E1's text); `create` still makes extension modules for the static route (`importNative`).
- New `runtime/pyjvm315/runtime/ExtFinder.java`: an `ExtensionFinder` instance (Java methods, no Python source, no exec) put on `sys.meta_path` right before importlib's PathFinder (so after BuiltinImporter and FrozenImporter) by `ImportSupport.ensureBootstrap`, after `JarImport.install`. `find_spec` returns None for dotted names, a non-None path or a name failing D2's regex; otherwise `ExtDescriptor.find`. The spec's loader is the finder: `create_module` -> `ExtModule.load` (the static route's code, one module object per library file), `exec_module` a no-op; `origin` is the descriptor URL, `has_location` False. Misses are memoised per (name, PYJVM_EXT_PATH); `invalidate_caches()` forgets them.
- Built-in-named descriptor: BuiltinImporter (and the static route) win for a real built-in, so `import math` gives the Java module; the D2 ImportError comes from `ExtDescriptor.find`, i.e. from the finder when it is asked directly (tested).
- Tests: the dynamic route (importlib.import_module and a plain `import`, both routes PYJVM_EXT_PATH and jar), spec origin and loader, finder position, static/dynamic share one module, at most one `ExtDescriptor.find` per name for pure-Python imports (probe line `find_calls`), the built-in-name case. Runtime .py imports in tests use the host compiler (PYJVM_HOME + PYJVM_PYTHON).
- Import cost (Windows 3.15, program importing json, email.message, http.client, argparse; class cache warm; 10 runs each, ABBA): base 5404dbb median 1.311 s, slot A 1.321 s (+0.010 s, within noise).
- Remaining divergences: init failure remembered per library (init at most once per process; other load failures are not remembered); struct sizes checked through the fixture's `pyjvm_abifix_sizes`, by the probe and test, not by the loader; runtime Java exceptions that stand for Python errors become those errors, others SystemError naming the class; `handle_drop` of a global is SystemError; `err_set_os` kinds 21-30 only; status 0 with no result is SystemError; the module object is reused per library file; the twin comparison leaves out pyJVM's own wordings for `len()` of an int, `[1][5]` and setattr on an int.

## 2026-12-12 - Q2 E3 review fixes (slot A, uncommitted)

- `ExtModule.load` now holds `PyRuntime.NATIVE_LOCK` (made package-private) for the whole load, so the dynamic route (`ExtFinder.create_module`) and the static route (`importNative`, which already holds it; the monitor is re-entrant) can't race on OPENED/BUILT. The review repro now gives one init and one module in 12 of 12 runs. Tests: a static and a dynamic import of one module behind a barrier (one init, one module, one `AbiFixError`), and two extensions imported concurrently. The second extension is `pyjvm_abifix2`, made by a second init symbol in the fixture plus a renamed copy of the library with its own descriptor.
- D6 is followed: status 0 with `*out` 0 is None for `obj` and `opt<...>` results. For any other result type it is still `SystemError: extension function <m>.<f> returned no value for a result of type <t>` (D5 has no text for this case).
- An init that returns its table with an error set now fails the import with `SystemError: initialization of <m> raised unreported exception`, the error as `__cause__` (CPython's text). This failure is remembered like the other init failures. Fixture switch: `PYJVM_ABIFIX_FAIL_INIT=pending`.
- Failures of ExtAbi's own native-memory access (byte reads, handle arrays, out cells, PjBuf writes) are wrapped (`MemFault`) and become `SystemError: <java exception class>: <message>`. Exceptions from Python-object calls keep the runtime's mapping. Test: a misaligned PjBuf.
- Tests added: the finder's own `invalidate_caches()` makes a layout created later findable; `str_new` with invalid UTF-8 raises UnicodeDecodeError with CPython's text.
- Design limit, queued by the lead: the frame serial is 31 bits (`SERIALS % 0x7FFF_FFFF + 1`). After about 2^31 extension calls in one process the serials wrap, so a handle stashed from a call exactly 2^31 calls earlier would pass the stale check if its index is still in range.
- Runtime issue, queued by the lead: `importlib.invalidate_caches()` fails on pyJVM. PathFinder imports importlib.metadata, whose namedtuple needs eval, and annotationlib's `__builtins__` fails.
- Divergences still standing (replaces the earlier list):
  - init failures are remembered per library;
  - struct sizes are checked through the fixture's `pyjvm_abifix_sizes`, not by the loader;
  - runtime Java exceptions from Python-object calls become their Python errors, other non-memory ones `SystemError: pyJVM extension API: <class>: <msg>`;
  - `handle_drop` of a global is a SystemError;
  - `err_set_os` takes kinds 21-30 only;
  - the module object is reused per library file;
  - the twin comparison leaves out pyJVM's own wordings for `len()` of an int, `[1][5]` and setattr on an int.
- Round 2 (2026-12-12): reading the module table and writing the id_slots at load is wrapped too. A bad or misaligned table now gives `ImportError: extension module '<m>': cannot read the module table of the library <path>` (name set), caused by `SystemError: <java class>: <msg>`. Fixture switch `PYJVM_ABIFIX_FAIL_INIT=misaligned`; test `test_unreadable_table`. NATIVE_LOCK covering the whole load is queued by the lead.

## 2026-12-12 - Q2 E4: R2-03 direct call path and the conversion cases

- New `runtime/pyjvm315/runtime/ExtDirect.java`: `bind(module, fname, sig, fn, freeBuf)` builds D6's `FunctionDescriptor`, one spread handle `(Object[])Object`, converts with `ExtConvert` left to right before the frame, then marshals into the frame's confined arena (pointers never null, aligned, also for length 0), calls, applies D5's error rule, reads the out cells only on status 0, copies a returned `PjBuf` up to `len` and frees it in a `finally` (`cap * size`, `align`; skipped for cap 0). `ExtModule.build` uses it for every flag-0 function; the E3 "direct call path" ImportError is gone.
- Unsigned narrow parameters: `u16` is passed as `JAVA_CHAR` and `u8` as `JAVA_INT` 0..255, since the Java linker sign-extends byte/short and rustc relies on zero extension (x86-64, Apple arm64). On macos-aarch64 a `u8` past the 8th general register goes as `JAVA_BYTE` (Apple packs stack args). Fixture function `widen_unsigned(a:u8,b:u16,c:u32)->u64` checks it (not in the ticket's list).
- Buffer checks the ticket left open (all SystemError): `returned a buffer of N elements with a capacity of M`, `... more than the runtime can hold`, `... with a null pointer and N elements`, `... that is not aligned for <t>`, a cap whose byte size overflows `cannot be freed`.
- Fixture `rust/pyjvm-abifix`: the ticket's direct functions plus `widen_unsigned`, appended after the handle functions; `fail(msg)` sets ValueError; `mixed` returns `a=.. b=.. c=<f32 bits> d=.. e=<hex>|None f=<comma list>`. Twin `tests/ext/twins/pyjvm_abifix.py` extended with `_twinconv.py` (D7 by hand).
- `conformance.py`: `--ext-path`/`--twin-path` (repeatable, os.pathsep lists); ext path goes to the compiler and the JVM class path only, twin path in front of CPython's PYTHONPATH only.
- Probe mode `ExtAbiProbe direct`: registers builtin `abiprobe` (`upcalls()`, `frames()`) and runs the program. `tests/test_ext_direct.py` runs the five `tests/ext/cases` through the runner (tree and jar), the UPCALLS checks, 8x20,000 threads, 64 MiB / 1,000,000-item round trips, and the listing check. `test_ext_abi.py` expects the direct entries (`path: direct`).
- Correction (E4 review): the caller zero-extends narrow unsigned arguments on SysV x86-64 and Apple arm64 only, not on Windows x64, where rustc's callee extends them itself (`movzbl`/`movzwl`); so `widen_unsigned` can only fail on Linux here. Review fixes: fixture `bad_buf(kind:u8)->vec<i64>` (kinds 0-6) and `bad_buf_frees()->u64` test every buffer SystemError (`test_bad_result_buffers`; `free_buf` counts and ignores frees of its read-only items, and the count stays 0); the "not aligned" check applies only to vec items wider than a byte; a failure to free after an earlier error becomes that error's `__context__` instead of replacing it.
- Review round 2: an absent `opt<str|bytes|vec>` result no longer returns before the free, so a buffer left in the out cell is freed exactly once. Fixture `absent_with_buf()->opt<str>` / `absent_frees()->u64`, test `test_absent_opt_result_frees_its_buffer`.

## 2026-12-12 - Q2 E5: R2-04 pyjvm, pyjvm-macros and the fastmath fixture

- New crates `rust/pyjvm-macros` (proc macro; syn 2 features full/parsing/printing/proc-macro, quote, proc-macro2) and `rust/pyjvm` (prelude, exceptions, PyErr/PyResult, Bound/PyModule/Python, `#[doc(hidden)] __private` in `src/private.rs`), workspace members, 0.1.0, `publish = false`, license with the linking exception. Cargo.lock gained exactly: pyjvm, pyjvm-macros, proc-macro2, quote, syn, unicode-ident (vendored).
- `#[pyfunction]` keeps the function and adds a hidden module of the same name with the D6 `extern "C"` entry and `__PYJVM_DEF` (name, D4 signature from the written types and `#[pyjvm(signature = (...))]`, `///` doc). Slices via `slice_arg` (length 0 is `&[]` whatever the pointer; null/misaligned with a length is SystemError); absent `opt` checked before any slice; `str` via `from_utf8_unchecked` with the runtime's UTF-8 guarantee documented at the unsafe block; Vec/String results by `put_vec` (real capacity, freed by `free_buf` with `Layout::from_size_align(cap*size, align)`); an absent opt buffer result writes an empty PjBuf. Panics are caught (`catch_unwind`) and become SystemError "extension function <f> panicked" (with panic=abort the process aborts) - not in the ticket.
- `#[pymodule]` writes `pyjvm_ext_init_<name>`: stores a non-null API (null returned without error for another ABI major or a short table), builds the tables once in a OnceLock (leaked), returns the same pointer each call; a failing module fn returns null and sets its error on each call with a non-null API.
- `create_exception!(module, Name, Base[, "doc"])`: a fn-local `ExceptionSlot` whose AtomicU32 is the `id_slot`; the id is read at raise time; 0 (not added with `m.add`) gives a SystemError naming `m.add`. `m.add` accepts only the module's own exception types under their own name (others: compile error via a sealed trait with `on_unimplemented`, or ValueError at init).
- `From<io::Error>`: ErrorKind -> kinds 22-30, else 21; with an OS code through `err_set_os(kind, errno, msg)` (msg without " (os error N)"; on Windows the Win32 code is mapped to an errno as CPython's winerror_to_errno does for the common codes, else EINVAL); without an OS code through `err_set(kind, msg)` (no errno). ParseInt/ParseFloat -> ValueError with Rust's text.
- Rejections (compile_error! naming the feature and "pyjvm 0.1"): unsupported types, nested Option, `*args`/`**kwargs`, non-literal defaults, `#[pyo3(...)]`, unknown option keys, self/async/unsafe/generic/variadic fns, `#[pyclass]`, `#[pymethods]`.
- `pyjvm315/ext/build.py`: `cargo_build(project, *, release, online=False, timeout=900)` plus `cargo_command` and `CargoBuildError` (stdout JSON, stderr rendered diagnostics); patches the three crates by `--config patch.crates-io.<c>.path`, offline adds `--offline` and the vendored source replacement; timeout kills the cargo tree. Honours CARGO_TARGET_DIR.
- Fixture `tests/ext/fastmath` (sample text verbatim, checked by a test against NATIVE_EXTENSIONS_PLAN.md), twin `tests/ext/twins/fastmath.py`, cases `fastmath_basic.py`, `fastmath_errors.py` and (extra, for the shared-statics check) `fastmath_together.py` (fastmath + pyjvm_abifix in one process), five compile-fail crates in `tests/ext/compile_fail/`, `tests/test_ext_macros.py`. `tests/test_ext_direct.py`: its case list now globs `ext_*.py` and the tree route runs a copy of its five cases.
- Rust tests: `rust/pyjvm/tests/glue.rs` drives the generated glue with a fake PjApi (null/zero-length/misaligned slices, absent opts, buffers freed, ids, panics, init failure).
- Note: the sample's `gcd` overflows (debug panic -> SystemError) for i64::MIN inputs; the cases avoid them.
- Results: test_ext_macros 15/15 on 3.13/3.14/3.15 on both OSes; native_build.py test (cargo test --workspace --offline --locked) passes on both; test_licenses passes; W-min (javac clean, methodsize 0 over 8000, test_import_runtime 7 passed, 14/14 cases), K-min (javac, methodsize 0 over 8000, lmin 26 PASS 1 version-gated SKIP), W-ext and K-ext (77 passed, 1 jsonschema skip, each lane) all green.
- Deliberate departure from the ticket's wording ("through err_set_os"): an io::Error with no OS code is raised through `err_set` with its kind, since it has no errno to pass.
- Review round 1: a named lifetime on a reference parameter (`&'static str`, `&'a [u8]`) and any lifetime parameter on a `#[pyfunction]` are now compile errors (compile-fail crates `static_str`, `lifetime_bound`); independently, the glue's slices borrow a per-call local (`__private::CallScope`), so their lifetime can never be inferred as `'static`. The `#[pymodule]` init catches a panic of the module function: null, with SystemError "initialization of <m> panicked" set when the API pointer is present (glue.rs covers it). test_ext_macros now fails on any `target` directory in the repository.

## 2026-12-12 - Q2 E6: R3-01 `pyjvm-ext` and M1 end to end (slot A, on 8f78361, not committed)

- New `pyjvm315/ext/cli.py` (`main(argv)`, `develop`, `build`, `run_tests`, `load_project`), `__main__.py`, `scaffold.py`; `[project.scripts] pyjvm-ext`; README section "Native extensions (preview)". Reuses E3's `extract`/`layout` and E5's `cargo_build`; no reimplementation.
- Commands as the ticket: `new <name>` (refuses an existing path), `develop` (removes the old `.pyjvm-ext/dev` before building, then lays out the debug library), `build [--release] [--online]` (deletes `dist/<name>-<version>.jar` before cargo starts and writes the jar only from the library path that `cargo_build` returns for that run, so a failed build leaves no jar), `build --target` -> "cross targets arrive with R3-02", `test [--timeout N]` (develop, then each `tests/*.py` compiled with the dev layout's module names and run with `PYJVM_EXT_PATH`; `PASS|FAIL <file>` lines, FAIL on compile error, non-zero exit or timeout; exit 1 when any fails, 2 on an error). All children use `run_tree` / `build._kill_tree` with a timeout (cargo 900 s, JVM `--timeout`, default 300 s).
- Choices the ticket left open: errors are `pyjvm-ext: error: <one line>` and exit 2; for a cargo failure cargo's own diagnostics follow that line. `--project DIR` on develop/build/test (default the current directory). The runtime build for `test` is cached under `$PYJVM_BUILD_CACHE`, else `<XDG_CACHE_HOME or ~/.cache>/pyjvm-ext/build/<build key>`, and the JVM runs with `-cp <compiled test dir><sep><cached runtime>`. `new` also refuses names that are Python keywords, Rust keywords, standard library module names, `pyjvm`, `pyjvm_sys`, `pyjvm_macros`, `std`/`core`/`alloc`/`test`/`proc_macro` and `gcd` (it would clash with the scaffold's function). The scaffold's `src/lib.rs` is the fastmath style (`&Bound<'_, PyModule>`, no named lifetimes), built by the tests. Version is read from `[package] version` of Cargo.toml with `tomllib` (a workspace-inherited version is an error).
- Tests: `tests/test_ext_cli.py` (8 tests): scaffold files, existing directory and bad names, `--target`, non-project directory, `test` then `build --release` (jar bytes equal the release library, not the debug one; descriptor validates; only the host's native entry), a failed build leaves no jar and no dev layout, a failing and a timed-out test file (`--timeout 8`, child sleeps 25 s), and M1 end to end (fastmath copied outside the tree, `build --release`, `pyjvm315 app.py -o out -c App --ext-path jar`, `java -cp out<sep>jar App` prints what the twin prints on CPython, `PYJVM_NATIVE_TRACE=1` shows extracted/cached, the library found under the temp native cache's `extracted`). Env in tests: `PYJVM_NATIVE_CACHE`, `CARGO_TARGET_DIR`, `PYJVM_BUILD_CACHE`, `XDG_CACHE_HOME` in a temp directory, `CARGO_NET_OFFLINE=true`; the module fixture fails on any new `target` directory in the repository.
- Results: W-ext 87 passed 1 skipped on each of 3.15/3.14/3.13 (Windows) and K-ext the same on Linux; that covers test_ext_cli and test_ext_macros on all lanes of both OSes (the file takes about 50 s alone on 3.15 Windows). W-min (javac clean, methodsize 0 over 8000 of 7928 methods, test_import_runtime 7 passed, 14/14 cases) and K-min (javac clean, methodsize 0 over 8000, lmin 26 PASS 1 version-gated SKIP) green.

## 2026-12-12 - Q2 E6 review round 1 (slot A, uncommitted)

- Orphans: `run_tree` (cli) and E5's `cargo_build` stop the child's tree (`_kill_tree`) on any `BaseException`, not only on the timeout. `main()` installs handlers that raise `_Terminated` for SIGTERM and SIGHUP (POSIX) or SIGBREAK (Windows), so the `finally`/`except` runs; the command then exits 128 + the signal number (Ctrl+C: 130) and handlers are restored. Both waits go through `build.communicate`, which slices the wait into 0.25 s steps: on Windows a blocking `communicate` never returned to run the Ctrl+Break handler (the first version of the new test failed there for that reason). Test `test_a_signalled_cli_stops_its_cargo` (fake `cargo`/`cargo.cmd` on PATH that records its pid and sleeps 25 s; SIGTERM and SIGHUP, Ctrl+Break on Windows; the pid must be gone within 10 s). The test helper `cli()` now sends SIGTERM (Ctrl+Break) first on its own timeout, waits 10 s, then kills the tree.
- javac: `build_runtime(output_dir, timeout=None)` and `selfhost.cached_build(cache_root, selfhosted=False, timeout=None)` pass the timeout to the javac run (default None, other callers unchanged; `cached_build` also removes its scratch directory when the build fails). The ext CLI passes 900 s and reports "building the runtime (javac) took longer than 900 s", exit 2. The other children on that path already had timeouts (stdlib_bundle workers COMPILE_TIMEOUT, native_build cargo/objdump).
- README: how to run from any directory (`PYTHONPATH=<repo>`, PowerShell and POSIX) or with `--project DIR`; do not create projects inside the repository. test_ext_cli: the failing-file test uses `--timeout 120`; the timeout test is its own project (`--timeout 10`, child sleeps 25 s). `PYJVM_ABIFIX_FAIL_INIT` is no longer removed in product code (the tests' STRIP list already removes it).

## 2026-12-12: Q2 A3, test-file measurements (315 lane)

- `phase4_audit.py tests --lane 315 --out work/q2/audit` ran in full at 4090249, Windows in slot B (197/197 ids, about 6 h 10 min) and Linux in ~/pyjvm-n5-B (203/203 ids, about 3 h 15 min); nothing is not-run and the 16 h budget was never near. One JSON per test id per OS in `work/q2/audit/tests-{windows,linux}-315/`, plus the progress logs and `budget-*.json`.
- Windows: 45 meets-floor, 105 below-floor, 39 test-import-error, 5 no-data, 1 crash, 2 timeout. Linux: 59 meets-floor, 86 below-floor, 31 test-import-error, 25 no-data, 1 crash, 1 timeout.
- Five hang deselects (reason `hang on pyJVM, 2026-12-12`): `test_itertools:TestBasicOps.test_tee_concurrent`, `test_general:CMiscIOTest.test_nonblock_pipe_write_bigbuf`, `test_textio:CTextIOWrapperTest.test_read_non_blocking`, `test_sendfile:ProactorEventLoopTests.test_sendfile_fallback_close_peer_in_the_middle_of_receiving` (Windows), `test_signals:CSignalsTest.test_interrupted_write_buffered` (Linux). During the run each OS used only its own hang lines (CPython and pyJVM the same list on each OS); the committed `deselect.txt` holds all five.
- Final timeouts after the rerun: `test_io.test_general` and `test_asyncio.test_sendfile` (Windows), `test_io.test_signals` (Linux).
- `test_asyncio.test_runners` is classed `crash` on both OSes but is not a JVM crash (no `hs_err`): the JVM exits 1 on an uncaught `KeyboardInterrupt` raised by `_thread.interrupt_main()`. A4 treats it as a gap, not a tool problem.

## 2026-12-12: Q2 A4, gap list and report (slot B, on 5b1177b, not committed)

- New `phase4_audit.py report --out DIR [--corpus LIB]` (pure data, no JVM): writes `GAPS.md` and `gaps.json` (a JSON list, one object per gap, the plan's fields plus `proposed`) from `tests-<os>-315/*.json`, `imports-<os>-{313,314,315}.tsv`, `deselect.txt`. Deterministic (no clock, no absolute path; two runs byte-identical). Also `work/q2/audit/README.md` (rerun one module). Result: 127 gaps (Windows 64, Linux 63); the numbers are in GAPS.md's Counts section and are recomputed from the JSON files by `tests/test_phase4_audit.py` (`_recount`).
- Classification changes in the tool (the result JSON files are untouched):
  1. `test_asyncio.test_runners`: new status `uncaught-exception` (`refine_crash` / `uncaught_exception`): a pyJVM side recorded as `crash` with no `hs_err`, no `crash_logs`, exit status 1 and a saved stderr that ends on a Python traceback is read as that, not as a JVM crash. Class `uncaught-exception`. The test id is `uncaught-exception` on both OSes, but the module `_asyncio` is `import-fail` (the import failure settles a module), so the gap row is `GAP-C-_asyncio-<os>` (class `import`) and the `KeyboardInterrupt` cluster there says "uncaught: exit status 1, no hs_err, no SUMMARY line; last frame: _thread.interrupt_main()". GAPS.md's "Classification notes" says it too. No gap is left with class `crash`.
  2. Divergence from A1: `module_status` no longer lets a `no-data` test id (CPython passes none of its tests there: Windows-only or `_ctypes_test`-less skips) outrank `meets-floor`/`below-floor` ids; the module is `no-data` only when every id is. Without it `select` (Windows), `_ctypes` (Linux) and others became `no-data` gaps with a 100% rate. A1's test case for the old rule was changed.
  3. `not-run` is now a module import status (an import name with no TSV row), so a module with no measurement is `not-run`, never `ok`.
  4. Gap classes beyond the plan's six: `uncaught-exception`, `not-run`, `no-data`, `cpython-error` (none of the last three occurs in the data).
- Clusters come from the saved pyJVM stderr, which keeps only its last 3000 characters; failing tests not named there are one `unknown` cluster (a count), skipped ones cluster as `skipped: <reason>`, tests with no pyJVM line as `no-result` (or `skipped-module: <reason>` when pyJVM skipped the whole module). GAPS.md shows the top three named clusters and the `unknown` count after them.
- Proposed roadmap corrections are generated into GAPS.md (untiered modules, tier A "no work" versus measured, `_io` Java versus `_pyio`, "done" claims of `_curses`/`_sqlite3`/`_ctypes`, `_json` "later", `tkinter` raising for `_tkinter`, tier E names CPython lacks, "ImportError" versus `ModuleNotFoundError`). ROADMAP.md is not edited.
- Tests: `tests/test_phase4_audit.py` 62 passed (Windows 3.15, `--timeout 600`), 8 new test functions: uncaught exception, clusters, not-run/n-a/dropped ids in canned records, generic tier E is a gap, determinism and staleness of the committed files, counts recomputed from the JSON files, every module and proposed tier present, tier E rows per name and OS, hang list.

- Correction to the note above (item 2): the `module_status` change altered one result only, `select` on Windows (`no-data` before, `meets-floor` now). `_ctypes` on Linux is `below-floor` under both rules; it was named there by mistake.

## 2026-12-12: Q2 A4 review round 1 (slot B, not committed)

- C-accelerator tests (the review's main finding): the floor rule is unchanged and every module status is still the measured one. New constants `C_ACCEL_MODULES` (test file -> C module), `C_ACCEL_CLASS` (class-name rule: `C...`, `..._C...`, `*_Fast`, `*C`, `*CSubclass`, `*CStat`) and `C_ACCEL_SKIP` (skip reasons that name the file's own C module or say "C version") are the one place that defines them (`is_c_variant`). `pass_rate(..., file_id)` also returns `Dc`/`Nc`. GAPS.md shows both rates (`rate excluding C-accelerator tests`), has an "Owner decision" paragraph with the counts both ways, and the proposed rows `_heapq _bisect _pickle _datetime _functools _stat _decimal` take the C-variant tests of their files as their test evidence (status from the floor on them; an import failure still wins): 7 new below-floor gaps per OS. Tier A-D modules at the floor, as measured / with C classes left out: Windows A 0/30 -> 4/30, B 1/18, C 1/14, D 1/11 (unchanged); Linux A 0/30 -> 4/30, B 1/18, C 1/14, D 5/15 (unchanged). The four are `heapq`, `bisect`, `stat`, `_pydecimal`; `pickle`, `functools`, `operator`, `warnings`, `_pydatetime` (Windows 487/514 = 94.8%) stay below the floor on their Python classes. Gaps now 141 (Windows 71, Linux 70).
- Correction 5 (`_json`): all 18 `test_json.*` ids fail to import because the corpus's `test_json/__init__.py:14` assigns `cjson.JSONDecodeError` and `cjson` is None without `_json`; the json gap cluster now reads "needs `_json` (test_json/__init__.py:14)".
- No corpus: a `pkg.*` id or plain id with no result file is `not-run` (nothing is dropped silently); GAPS.md prints the corpus used or "none". Ids dropped with a corpus (`_lsprof` `test_cprofile`, moved to test_profiling in 3.15) are listed under "Data notes". `cpython-error` is now the status of an id whose CPython reference timed out or crashed (not `no-data`); no such id exists in the data. Other data notes: the 3000-character stderr limit and an `unknown` count column; `test_abc` records 37 ids for 74 tests run; correction 8 (generated): `_zoneinfo` on Windows fails on `_sysconfig`, whose row probes only `sysconfig`.

## 2026-12-12: Q2 A4 review round 2 (slot B, not committed)

- C-variant class rule anchored per pattern (no trailing-C wildcard): `ProactorLoopCtrlC` is no longer one; `EagerCTaskTests`, `NonEagerCTaskTests` and test_warnings' `_WarningsTests` are.
- One cause, one ticket: a pure-Python gap whose C tests are carried by a C-module gap shows one cluster line "C-accelerator tests, counted in GAP-<tier>-<_mod>-<os>", is marked "below floor only through C-accelerator tests" when the excluding rate meets the floor (heapq, bisect, stat, `_pydecimal`), and has `c_accel_in` and `below_floor_only_through_c_accel` in gaps.json. Status stays the measured one.
- Without a corpus, `pkg.*` sets are completed from `progress-<os>-315.log` and `not-run-<os>-315.txt`; a recorded member with no result file is `not-run`. A member with no trace anywhere cannot be detected; GAPS.md says so and lists the sets.
- Data note: `test_asyncio.test_tools` imports `_remote_debugging` (tier E) on both OSes. README.md describes the new columns. Gap total still 141 (Windows 71, Linux 70); tests 70 passed.

## 2026-12-12: Q2 F1 docs (slot A, on 425e9de, not committed)

- Documents only; no gate was run and nothing was built. Written: `JVM_BACKEND.md` section "Extension modules (M1)" (module names, descriptor and signature strings, error kinds, conversion table, environment variables, panic rule, lifetime rule, what M1 leaves out); `NATIVE_EXTENSIONS_PLAN.md` "M1 status" (R1-01, R1-02, R2-02, R2-03, R2-04, R3-01, M1); `ROADMAP.md` M1 row; `work/queue.md` Q2 items 1 and 2 marked done 2026-12-12 with "PR #<PR>" plus a line pointing to `work/q2/audit/GAPS.md`; `work/q2_plan.md` section 9 (status table, M1 exit criterion, the open owner decision on C-accelerator tests). `STDLIB_STATUS.md` is not regenerated (no module changed status).
- The lead fills in "PR #<PR>" (five files) and adds the gate totals to the entry that follows this one. M1's exit criterion is proved by `tests/test_ext_cli.py::test_m1_end_to_end_fastmath` (Linux and Windows); not run: `linux-aarch64`, `macos-aarch64`, CI.
- Not supported by a HANDOFF note or a test, so worded cautiously: the A2 ticket has no HANDOFF entry (its row says only what its commit message says); the claim that a panic outside the generated glue aborts is Rust's rule, not a tested case; the "no CI" reason repeats `work/queue.md`'s Q3 note.
- F1 docs round 1 correction (append-only; replaces the panic claim in the line above): by Rust's rules, not tested here, a panic in a thread the extension started unwinds only that thread (`join()` returns Err); the process aborts only when a panic reaches an `extern "C"` frame uncaught, or a destructor panics while unwinding. Also corrected: the M1 test accepts `extracted` or `cached` once; test counts are after the E6 review round (W-ext 89 + 1 skipped, K-ext 90 + 1 skipped per lane); queue item 1 is marked audit done, gap tickets next group (G2); final gate evidence is HANDOFF "Q2 F1 gates".

## 2026-12-12: Q2 F1 gates (lead; tree slot B at 425e9de plus the test_phase4_audit.py fix below; exclusive run lock)

Scripts and logs: `E:\pyjvm-work\q2\f1\gates\` (chain.ps1 and the steps it runs, logs\, wext\, linux\), Linux `~/pyjvm-work/logs/*-pyjvm-n5-B-425e9de/`.

- Two test bugs found by the gates, fixed in `tests/test_phase4_audit.py` (part of the F1 commit):
  - The RunLock slot tests read `PYJVM_LOCK_EXCLUSIVE` from the environment; the gates set it to 1, so `test_run_lock_waits_for_a_free_slot_and_leaves_a_slot_that_someone_else_took` waited forever on a slot it held, and pytest-timeout ended the first Windows pytest run after 23 tests. An autouse fixture now removes the variable.
  - `test_report_is_deterministic_and_every_gap_has_one_class` and `test_gaps_md_prints_the_corpus_the_dropped_ids_and_the_data_notes` rebuilt GAPS.md with this host's default corpus; on Linux that is not `E:/cpython/Lib`, the corpus the committed report was built with, so both failed there. They now use the corpus GAPS.md records, and the first skips (with that reason) on a host without it.
  - After the fixes: the file alone 70 passed on Windows, 68 passed + 2 skipped on Linux (junction fallback is Windows only; the report's corpus is not on this host). The full Linux pytest was not rerun after this test-only fix.
- Windows:
  - methodsize 7928 methods, 0 over 8000 bytes.
  - pytest (3.13 venv, PYJVM_REQUIRE_CTYPES_TEST=1, PYJVM_REQUIRE_RUST=1, --timeout 600), rerun after the fix: 541 passed, 200 skipped, 2 xfailed, 0 failed in 28 min. The skips are the Linux-only tests (curses, POSIX sockets, libc modules, posix_spawn and the like).
  - Conformance 315 / 314 / 313: 509 / 494 / 485 passed, 0 failed (3 / 18 / 27 version-gated skips); compare.py 0 problems.
  - 3000-case probe: 2920 compile (minimum 2918), 80 unsupported, exit 0.
  - W-min: javac clean, methodsize 0 over, test_import_runtime 7 passed, cases 14 PASS of 14.
  - W-ext: 89 passed, 1 skipped on each of 315, 314, 313; tests/test_ext_descriptor.py with jsonschema: 14 passed (the skip above is its jsonschema case).
- Linux:
  - pytest (gate run, before the fix): 704 passed, 33 skipped, 2 xfailed, 2 failed (the two report tests above), 41 min.
  - methodsize 0 over. Conformance 315 / 314 / 313: only the known Linux baseline failures (socket_posix_names and time_struct_time_and_strftime on every lane, zlib_streams on 315). Strict lane 808 PASS, 0 FAIL.
  - K-min: javac clean (631 classes), methodsize 0 over, lmin 26 PASS 0 FAIL 1 version-gated skip, test_selfhost + test_exec_backend 11 passed.
  - K-ext: 90 passed, 1 skipped on each of 315, 314, 313 (one more than Windows: the POSIX-only hangup case).
  - The Linux and Windows run locks are separate: K-min ran while the Windows pytest rerun ran (no timing measured in either). K-ext was stopped and rerun after the benchmark bisect so the two never overlapped.
- Benchmarks (Windows, benchmarks/run.py, ABBA base = main 7242da0, 3 runs per side): every kernel within 1.016 of T0 except calls/runtime, 1.047 of the base and 1.085 of T0 in that session. A bisect over main, E1 (bed3ef3), E2 (5404dbb), E3 (7cc602e), E4 (8d64496) and 425e9de, 3 rounds in rotated order, did not reproduce it: calls/runtime medians 246117, 256585, 244763, 241592, 246453, 245436 ns (425e9de 0.997 of main, 1.037 of T0; main itself 1.040 of T0 that day); single runs vary by about 4%. Logs `E:\pyjvm-work\q2\f1\bench\`, `...\bisect\`.
- Startup (`print('hi')`, 10 runs): main 127.8 ms median, 425e9de 138.3 ms, +10.5 ms (E1 measured +7 ms from the registry's lambdas; the rest was not bisected).
- M1 exit criterion (NATIVE_EXTENSIONS_PLAN.md): "The `fastmath` functions, built outside the pyJVM tree with `pyjvm-ext build`, are imported by a compiled Python program and pass their twin cases on Linux." Proved by `tests/test_ext_cli.py::test_m1_end_to_end_fastmath`, which passed in W-ext and K-ext on every lane above.
- Not run: linux-aarch64, macos-aarch64, CI (no workflow scope on the token; the workflows live on r2-with-workflows).
- F1: the pull request is #51 (q2 -> main); "PR #<PR>" in the documents above now reads "PR #51".

## 2026-12-12: Q2 G2-0 audit: C-accelerator tests count for the C row only (slot A, on 53b885e, not committed)
- Owner decision D1 applied in `tools/phase4_audit.py`: a test id `i` of module `M` is charged to the C module `T` when `C_ACCEL_MODULES` maps its test file to `T`, `T != M` and `T` is a table row on that OS with no test id of its own. The pure-Python module's floor (`D`, `N`, `rate`, `failing`, status) leaves those tests out; `D_all`, `N_all`, `rate_all`, `status_all` keep the measured numbers; `status_ex`, `rate_ex`, `only_c` and `below_floor_only_through_c_accel` are gone; `c_accel_tests` is `{cpython_ok, jvm_ok, rate_including, status_including}`.
- New pure functions `c_rows`, `charged_to`, `floor_counts`, `id_charges` (an id of two modules with different charges is an `AuditError`) and `module_lines` (the `MODULE` lines of `tests`); `id_status(result, file_id, charged)` and `id_statuses` take the charge. `C_ACCEL_MODULES` gained `test_hmac -> _hmac` and `test_json -> _json`. `operator`, `warnings` and `_asyncio` keep their C classes.
- `report` rerun (twice, identical bytes): 135 gaps (Windows 68, Linux 67), was 141 (71, 70). Closed: `heapq`, `bisect`, `stat`, `_pydecimal` on both OSes (now `meets-floor`). Opened: `_hmac` `below-floor` 0/28 on both (it was `no-test`, `hashlib` takes the `requires _hmac` skips of `test_hmac`). Test-id rows: Windows 101 `below-floor`, 49 `meets-floor`; Linux 82 and 63. Tier A at the floor 4/30 on both OSes (0/30 with the C tests counted).
- `tests/test_phase4_audit.py`: `_recount` re-implements D1; renamed and rewritten the heapq test; new tests for `no-data`, `operator`/`_asyncio`, `test_hmac`, `module_lines`, `id_charges` and the `test_json` class rule. The `test_json` test found that the class rule also matches the base class `CTest` itself (it has no test method), so the test accepts `CTest` or a class derived from it.
- `work/q2/audit/README.md` and `work/q2_plan.md` (section 6 rule 9, section 8 rows 9-12, section 9 paragraph) updated; no result file under `work/q2/audit/tests-*` or `imports-*` changed, `deselect.txt` unchanged.
- Tests: `E:\pyjvm\.venv315\Scripts\python.exe -m pytest tests/test_phase4_audit.py --timeout 600` in slot A: 75 passed (21 s). WSL (clone venv, files read from slot A): 73 passed, 2 skipped (corpus-bound).
- Review round 1: removed unused `id_statuses`; `Dc`/`Nc` again count every C-accelerator test of the file (operator, warnings, `_asyncio` keep their counts), new `Dc_charged`/`Nc_charged` hold the charged ones (tier table, GAPS.md decision table, README); `result_clusters` docstring fixed; roadmap item 2 reads correctly when no tier A module is below the floor. Report rerun: still 135 gaps (Windows 68, Linux 67), same statuses; test_phase4_audit.py 75 passed on Windows, 73 passed + 2 skipped in WSL.

## 2026-12-12: Q2 G2-4 `_json` (slot B, on 5dda21d, not committed)

- New `JsonModule.java` (module, `Scanner`/`Encoder` types, CPython-style argument parsing with per-lane error texts), `JsonScanner.java` (port of `scanstring_unicode`, `_parse_object/_array_unicode`, `_match_number_unicode`, `scan_once_unicode`, per-call key memo), `JsonEncoder.java` (port of `encoder_call`, list/dict encoding, indent cache, markers, notes on 3.14+). `ExtensionRegistry` registers `_json`; both golden lists gained `_json` (sorted). `json` itself is untouched; `json.decoder.c_scanstring`, `json.scanner.c_make_scanner` and `json.encoder.c_make_encoder` are now the Java objects.
- Lane branches: `array_hook` only on 3.15 (attribute and ctx read); exception notes only on 3.14+; 3.15 argument-clinic texts for `scanstring`/`encode_basestring*`/`items()` non-iterable; 3.13/3.14 hand-parsed texts.
- Deep nesting relies on the JVM stack: a very deep `[` document or structure ends in RecursionError through the existing StackOverflowError mapping (no private counter, so CPython's depth-limit message differs). An encoder whose output outgrows a Java string (deep structure with indent) raises MemoryError.
- Cases: json_speedups_scan, json_speedups_encode, json_speedups_errors pass on 315/314/313 on Windows and WSL. Dropped from the cases (runtime issues outside `_json`): `json.loads(bytes)` fails with "a bytes-like object is required"; `' ' * 1.5` gives a different message.
- Audit: imports `_json,json` ok on 3 lanes on both OSes; tests `json,_json`: no test-import-error; after `report` the `_json` row is meets-floor 88/90 on both OSes; `json` stays below-floor (test_json.test_tool, and on Windows test_scanstring/test_unicode).
- G2-4 review round 1: the exact-dict walk uses a new `PyDict.nextEntry` (CPython's `PyDict_Next`, so an entry added after a delete is visited); `make_encoder` markers and the encoder's dict test use `PyDict` (pyJVM has no mappingproxy type: `types.MappingProxyType({})` is a plain dict here, so that case cannot be pinned); indent level kept as a long (MemoryError only when the indent text would exceed a Java string); the scanner finds surrogates once per string (identity cache), so a `raw_decode` loop is linear; encoder and scanner count nesting themselves and raise RecursionError at fixed depths measured per lane (CPython's C limit ignores `sys.setrecursionlimit`: fixed about 3000 on 3.13 Windows, stack-based on 3.14+ and on Linux, so the depths are Windows-measured); OutOfMemoryError is caught only in the output buffer's growth.

## 2026-12-12: Q2 G2-3 `os.sched_*` on Linux (slot B, on d2eb0f4, not committed)

- New `PosixSched.java`: `sched_get_priority_max/min`, `sched_getscheduler`, `sched_setscheduler`, `sched_getparam`, `sched_setparam`, `sched_rr_get_interval`, `sched_yield`, `sched_getaffinity`, `sched_setaffinity` over libc (FFM, errno captured, EINTR runs pending handlers and retries; errors through `PosixNative.osError`, so ESRCH is ProcessLookupError); constants `SCHED_OTHER/FIFO/RR/BATCH/IDLE/RESET_ON_FORK`, plus `SCHED_DEADLINE` 6 and `SCHED_NORMAL` 0 from 3.14 on (measured in WSL: present on 3.14.10 and 3.15.2, absent on 3.13.18; the plan said 3.15 only). Layouts for x86-64 Linux are in the class comment. `sched_getaffinity` starts at 1024 bits and doubles on EINVAL to 65536, then raises (ticket's rule; CPython starts at 64). `sched_setaffinity` builds the mask as CPython does (64 bits, doubled to fit), item check per lane (3.13 ints only, 3.14+ `__index__`).
- `posix.sched_param`: `PosixStructSeq.define("posix", "sched_param", {"sched_priority"})`, then its own `__new__` (`sched_param(3)`, keyword `sched_priority`), `__reduce__` (`(cls, (priority,))`) and `__replace__` (keywords only; `test_sched_param` uses `copy.replace`). Texts measured on all three lanes.
- Wiring: one `PosixSched.install(m)` beside `PosixOsSys.install(m)`, which lives in `PosixFiles.install` (inside `if (IoFd.KERNEL)`), not in `PosixModule.java` as the ticket says. Nothing is added to `os` on Windows.
- Case `tests/conformance/os_sched_linux.py` (prints `not linux` and the empty list of sched names elsewhere): PASS on Linux 315/314/313 and Windows 315/314/313. Set calls name pid 0 only with the values just read (or fail without a change); affinity is restored in a finally.
- Gates: W-min (javac clean, methodsize 0 over 8000, `test_import_runtime.py` 7 passed, 15/15 cases on 3.15); K-min `javac methodsize lmin` (643 classes, 0 over 8000, lmin 26 PASS 1 SKIP).
- Audit, Linux, `tests --only posix` (scratch out, `--redo`): `MODULE posix tier D: below-floor (test_os.test_posix=below-floor, test_os.test_os=below-floor)`. `test_os.test_posix` is no longer `test-import-error`: 56/143 (all seven `test_sched_*`/`test_get_and_set_scheduler_and_param` tests pass; `test_setscheduler_*` and `test_scheduler_allow_none` fail on `posix_spawn`'s `scheduler=`, out of scope). `test_os.test_os` 188/324 (was 187/324). `deselect.txt` unchanged.
- G2-3 review round 1: the case has its SPDX line and says "prints only `not linux` elsewhere" in its first comment line; `sched_get_priority_min/max` say "takes at most 1 keyword argument (n given)" when only keywords are given (the unreachable unexpected-keyword branch is gone, as in CPython); `sched_param.__new__` takes `*args` and gives `tp_new_wrapper`'s texts ("not enough arguments", "X is not a type object (int)", "int is not a subtype of posix.sched_param" for built-in types too); `sched_param.__doc__` is the 3.15 clinic docstring. Case PASS on Linux 315/314/313 and Windows 315 (W-min: javac clean, methodsize 0 over 8000, `test_import_runtime.py` 7 passed, 15/15 cases); K-min javac/methodsize/lmin 26 PASS 1 SKIP.
## 2026-12-13: Q2 G2-1 `sys.getwindowsversion` on Windows; the audit's stand-in removed (slot A, on 5dda21d, not committed)
- New `runtime/pyjvm315/runtime/WindowsVersion.java` (java.lang.foreign only): `RtlGetVersion` into an `OSVERSIONINFOEXW` (284 bytes, `dwOSVersionInfoSize` set first; offsets from winnt.h in the file), `platform_version` from kernel32.dll's `VS_FIXEDFILEINFO` product version (`GetModuleHandleW`, `GetModuleFileNameW`, `GetFileVersionInfoSizeW`/`GetFileVersionInfoW`/`VerQueryValueW("\\")`), `(major, minor, build)` when one of those calls fails. Pure parts `decode` and `platformVersion`.
- `SysExtras.install`: `getwindowsversion` registered only under `ImportSupport.WINDOWS`, `WindowsVersion` named only in the lambda body; a `sys.getwindowsversion` structseq (10 fields, 5 visible) cached in `sys._cached_windows_version` as sysmodule.c does; CPython's two TypeError texts (measured on 3.13 and 3.15). A non-zero NTSTATUS raises OSError. Absent on Linux.
- `tools/phase4_audit.py`: `SHIM` removed; the runner is the guard alone (also in `tests/test_phase4_audit.py`).
- New `tests/conformance/sys_getwindowsversion.py` (Windows values; `not windows` on Linux) and `tests/test_windows_version.py` (Windows only: compiles WindowsVersion.java alone with a harness; fallback, product-version words, every OSVERSIONINFOEXW offset, live values equal the host CPython's).
- Windows: case PASS on 315/314/313; test_windows_version 3 passed (x3 on each lane); test_phase4_audit 75 passed; test_extension_registry 2 passed; W-min javac clean, methodsize 0 over (7942), test_import_runtime 7 passed, cases 15/15.
- Linux (WSL clone A, files copied from slot A): case PASS on 315/314/313; pytest test_phase4_audit + test_windows_version + test_extension_registry + test_import_runtime 79 passed, 6 skipped; K-min javac clean (633 classes), methodsize 0 over, lmin 26 PASS 0 FAIL 1 skip.
- Audit, Windows 3.15, `tests --only math,_socket,winreg,_locale,nt` (scratch `E:\pyjvm-work\q2g2\G2-1\audit`): no longer `test-import-error`: `test_math` below-floor 48/86, `test__locale` below-floor 0/2, `test_winreg` below-floor 18/23, `test_os.test_os` below-floor 147/219, `test_socket` timeout 0/251 (hang at `BasicTCPTest2.testDetach`, deselected by the tool, still timed out after; the deselect line was reverted). `test_os.test_windows` still test-import-error on `mmap` (G2-8), as expected. MODULE lines: math B below-floor; _socket B timeout; _locale B below-floor; nt D test-import-error (test_os.test_windows); winreg D below-floor.
- Review round 1: `SysExtras.seq` types are now sealed structseqs as CPython 3.13-3.15 measures them: fields (hidden ones too) `readonly attribute`; `__reduce__` is `(type, (tuple, {hidden}))`; `w[n]` says `tuple index out of range`; `flags`, `version_info` and `getwindowsversion` raise `cannot create 'sys.X' instances` (also via `copy.copy`), the others take structseq() arguments; `asyncgen_hooks` is a builtins type. `sys.getwindowsversion` checks keywords first, has `__module__` 'sys' and `__text_signature__` '($module, /)'. Dead SHIM removed from `tests/test_ctypes_cpython.py`; JVM_BACKEND.md updated. New case `sys_structseq`. Windows: 41 affected cases x 3 lanes 123 PASS; test_windows_version + test_phase4_audit + test_extension_registry + test_ctypes_cpython 99 passed 3 skipped (8:54); W-min clean (16/16). Linux: 122 PASS + the known zlib_streams(3.15) baseline; pytest 75 passed 5 skipped; K-min clean (26 PASS). Not fixed (reported): pyJVM sys.flags lacks lazy_imports on 3.15, version_info.micro is 0, thread_info is the Linux one on Windows, no `__replace__`.
- Review round 2: `seqDir` now lists CPython's names for a sys structseq (tuple's, `count`/`index` included, measured the same on 3.13/3.14/3.15) plus every field; the seq types gained `__replace__` (keywords only, CPython's texts), which that dir lists. `sys_structseq.py` compares the sets and prints the full dir of `float_info` / `getwindowsversion` (flags less its fields). Both cases PASS on 315/314/313 on Windows and Linux; W-min clean (16/16); K-min clean (26 PASS). `w[2**70]`'s text left to the shared code (logged as a gap by the coordinator).

## 2026-12-13: Q2 G2-2 `sys.executable` is empty without a launcher (slot A, on 68fc912, not committed)
- `ImportSupport.java` and `SysExtras.java` (`_base_executable`): both names are the `pyjvm.executable` system property when set, else `""` (was `"pyjvm"`, a name that is no file). `sys.orig_argv[0]` unchanged. `JVM_BACKEND.md`'s `sys.executable` paragraph rewritten. No launcher. `site` is never run by the runtime; `tools/pyjvm_regrtest.py` does not use `sys.executable`; `work/c1/regrtest_guard.py` spawns it in its `--self-check` (subprocess calls at lines 203-221), which fails on pyJVM both before (`"pyjvm"` is no file) and after this change.
- New `tests/test_sys_executable.py`: per lane (315/314/313) one compiled program, run without and with `-Dpyjvm.executable=<file>`. Prints `repr` of both names, `platform.libc_ver()` (Windows `('', '')`, Linux equal to the lane CPython's), and `sysconfig.get_config_var("BINDIR") is not None`. Divergence from the ticket: on Windows `sysconfig.get_config_var` fails with `ModuleNotFoundError: _sysconfig` (3.13+ `_init_non_posix` imports that C module, which pyJVM lacks; independent of `sys.executable`, same GAPS entry as `_zoneinfo`), so the test accepts `no _sysconfig` there and requires `True` on Linux.
- Tests: new test run alone 3 times: Windows 3 passed x3 (8:19, 9:49, 11:21), WSL 3 passed x3. `tests/conformance/sys_attrs.py` PASS on 315/314/313 on both OSes. W-min clean (javac, methodsize 0 over 8000, test_import_runtime 7 passed, 14/14 cases); K-min javac/methodsize/lmin clean (26 PASS, 0 FAIL, 1 SKIP).
- Audit (scratch out, `--redo`, `deselect.txt` untouched): Windows `--only time,_strptime`: `test_time` 32/52 and `test_strptime` 46/57, both no longer `test-import-error` (were 0/52, 0/57); MODULE lines `time tier B: below-floor`, `_strptime tier A: below-floor`. Linux `--only time,_strptime,signal,fcntl`: `test_time` 32/49, `test_strptime` 47/50, `test_signal` 24/43, `test_fcntl` 9/11 (+ `test_ioctl` 4/4 = 13/15), all equal to the GAPS.md numbers; no lower `N`.
- G2-2 review round 1: `tests/test_sys_executable.py` split for speed (lanes 313/314 compile every imported stdlib module at run time, about 130 s per run): every lane runs a `sys`-only program with and without `-Dpyjvm.executable` (2 runs); the `platform.libc_ver()`/`sysconfig` program runs once, on the host lane. The Windows `no _sysconfig` allowance now fails with a "remove the allowance" message once `_sysconfig` imports. JVM_BACKEND.md names the spawn errors of an empty `sys.executable` (Windows OSError 22 / WinError 87; Linux PermissionError, checked on the JVM in WSL by a differential probe).
## 2026-12-13: Q2 G2-8 `mmap` (slot B, on b3df1e1, not committed)
- New `MmapModule.java` (the `mmap.mmap` type, OS-neutral: per-lane argument parsing, the sequence/mapping/buffer protocols, export records), `MmapOs.java` (package-private interface), `PosixMmap.java` (mmap/munmap/msync/mremap/madvise/fstat through FFM, fd duplicated with `PosixFds.dup`), `WindowsMmap.java` (CreateFileMappingW/MapViewOfFile/UnmapViewOfFile/FlushViewOfFile/GetFileSizeEx/SetFilePointerEx/SetEndOfFile/OpenFileMappingW/GetSystemInfo; handle from `IoFd.osHandle`, duplicated with `WindowsHandles.duplicateHandle`). `MmapOs` is chosen once through a `Supplier` lambda under `ImportSupport.WINDOWS`. Registered in `ExtensionRegistry`; `mmap` added to both golden lists.
- The mapped memory is a `MemorySegment` reinterpreted to the mapped length, held by a `Res` (also the Cleaner action); every access takes the `Res` lock and checks the map and the range in Java first. Arguments are converted before the lock (a `__index__` may close the map), and the checks run again afterwards. Exports (`__buffer__`) are recorded weakly; close/resize purge them, one `System.gc()` when any remain, then BufferError. `memoryview(m).obj is m` comes from `setLayout(1, "B", null)` on the exported view.
- A file truncated under a live map faults when touched: SIGBUS ends the JVM on Linux, as it ends CPython; no handler (documented in the `MmapModule` javadoc).
- Cases `mmap_anonymous`, `mmap_file`, `mmap_errors`, `mmap_posix`, `mmap_windows`: PASS on 315/314/313 on Windows and WSL. W-min (javac clean, methodsize 0 over 8000, test_import_runtime 7 passed, 19/19 cases); K-min (javac 654 classes, 0 over, lmin 26 PASS 1 SKIP); test_extension_registry.py 2 passed (Linux).
- Audit: `imports --only mmap` ok on 3 lanes on both OSes. Linux `tests --only mmap`: below-floor 44/48: test_basic (re.search over an mmap: SreSubject does not take it), test_extended_getslice and test_extended_set_del_slice (core: bytes/list slicing with a sys.maxsize bound raises "cannot fit index into JVM list index"; mmap's own slices match CPython), test_weakref (core: a deleted local stays alive in a compiled frame; a plain Python object fails the same way). Windows `tests --only mmap`: test-import-error, because test.support.os_helper slices sys.getwindowsversion(), which is G2-1 (68fc912, not in b3df1e1); rerun after G2-1 is in. Windows `tests --only nt`: test_os.test_windows now runs (19 run, below-floor), no longer test-import-error. No hs_err file; deselect.txt unchanged.
- Divergences: `__iter__`/`__reversed__` are defined (CPython iterates through sq_item); setting an unknown attribute says "'mmap' object has no attribute 'foo'" without "and no __dict__..." (core text for unsealed native types); on 3.13 a map closed by an argument's `__index__` raises "mmap closed or invalid" where CPython 3.13 seeks the closed map or fails in mremap; `set_name` names nothing (CPython annotates only in dev mode); Windows `__sizeof__` not overridden; a buffer export of a map over 2 GiB raises OverflowError.
- Round 2 (on 68fc912): `SreSubject.of` takes any other buffer exporter (copied once, after the str/bytes branches), so `re` works on an mmap and test_basic passes; re_basic/re_engine/re_sre_module and the 5 mmap cases PASS on 315/314/313 on both OSes; W-min and K-min green (656 classes, 0 over 8000). Linux test_mmap below-floor 45/48 (core slice x2, weakref). Windows test_mmap below-floor (run 55, 2 failures, 4 errors): core slice x2, weakref, and access_parameter / resize_fails_if_mapping_held_elsewhere / trackfd_parameter, which depend on CPython freeing an unclosed map at once (rebinding `m` unmaps it; on the JVM it stays mapped until GC, so truncate/rename see the section). `tests --only nt`: test_os.test_os (363 run) and test_windows (19 run) now run, below-floor.
- Review round 1: `SreSubject` copies an exporter's buffer for the engine and `slice()` reads the exporter again (getslice): group() sees later writes, and a closed map raises "expected string or bytes-like object, got 'mmap.mmap'" in group() and search(). `PyClass.tpName` (opt-in, set only by mmap) gives the missing-attribute texts 'mmap.mmap' on get, set (with "and no __dict__...") and type access, as CPython does on 3.13-3.15. Windows `os.stat(int)` is `PosixFiles.fstat` (follow_symlinks=False with an fd is a ValueError); paths unchanged; Linux already took an fd (PosixOsFds). Cases (5 mmap + re_basic/re_engine/re_sre_module) PASS 315/314/313 on both OSes; W-min, K-min green (8235 methods, 0 over). Windows test_mmap below-floor (55 run, 2 failures, 3 errors): resize_fails_if_mapping_held_elsewhere now passes; left: core slice x2, weakref, access_parameter (GC-held map), trackfd_parameter (NOSHARE_DELETE).
- Review round 2: bytes template/sub slices of an exporter subject go through `SreSubject.slice` (SreModule `Out.slice`), so `expand` sees the live buffer; a strided `__buffer__` view is getstring's TypeError; `del m.nope` uses the `tpName` text. Windows `os.stat(int)` (fd branch only) follows CPython's order and texts, measured on 3.13-3.15: bool warns, outside C int is OverflowError "fd is greater than maximum"/"less than minimum", dir_fd is NotImplementedError, a descriptor not open is WinError 6 with the int as filename (-1 is WinError 3 FileNotFoundError before 3.15; `WindowsNative.winErrorFd`); os.fstat unchanged. Cases (5 mmap + 3 re) PASS 315/314/313 on both OSes; W-min, K-min green (8238 methods, 0 over).

## 2026-12-13: Q2 G2-5 `cmath` (slot A, on 4688fe4, not committed)
- New `runtime/pyjvm315/runtime/CmathModule.java` (function-by-function port of `cmathmodule.c`: errno emulation per c_* function, `_Py_c_quot`, `__complex__`/`__float__`/`__index__` conversion with per-lane texts, Argument Clinic isclose parser errors) and `CmathTables.java` (the special-value tables as strings parsed at class init, so no method nears 8000 bytes). Registered in `ExtensionRegistry` and both golden lists. Cases `cmath_values`, `cmath_special`, `cmath_errors` (signed zeros and NaN signs compared as text).
- Lane differences: 3.13's C tables have `N,N` in 8 cells (acosh and tanh with real part +-0 and imaginary part nan/inf) and `_Py_c_quot` has no inf/zero recovery; both are switched on `LangVersion.atLeast(3, 14)`. A new fdlibm `asinh` is used because `MathModule`'s is imprecise.
- Platform: `phase`/`polar` raise OverflowError on Linux (glibc atan2 sets ERANGE on underflow to zero) but not Windows. `cmath_special` does not compare NaN signs of `log(z, base)` (they vary by C build and JIT).
- Results: cases PASS on 315/314/313 on Windows and Linux. W-min: javac clean, methodsize 0 over 8000, test_import_runtime 7 passed, cases 17/17. K-min javac/methodsize/lmin 26 PASS 1 SKIP; Linux registry and import tests 6 passed 1 skipped; Windows registry 2 passed. Audit `--only cmath` (3.15): `MODULE cmath tier B: meets-floor` on Windows (32 of 33; `test_polar_errno` skipped, needs `_testcapi`) and Linux (32 of 33, same skip). `deselect.txt` untouched.
- Correction to the note above: only `phase` raises OverflowError on Linux for a tiny nonzero imaginary part (glibc atan2 sets ERANGE); `polar` does not.
- G2-5 review round 1: on 3.15 the `__complex__` TypeError and strict-subclass DeprecationWarning name the type as `module.qualname` (module omitted for builtins and `__main__`; 3.13/3.14 keep their old text); `isclose` counts keywords in "takes at most 4 arguments (n given)"; a non-method `__complex__` (None, int) is looked up and called, giving "'NoneType' object is not callable". `cmath_errors` gained nested-class, other-module, `__complex__ = None` and isclose-count lines.
- G2-5 review round 2: one shared `NativeTypes.fullTypeName(PyClass | Object)` (CPython 3.15 `%T`: the class's own `__module__` entry, omitted when not a str, `builtins` or `__main__`, then `qualname`) replaces the private copies in BytesSupport and BufferProtocol and is used by CmathModule and by ExtConvert's 3.15 `__float__`/`__index__` messages and strict-subclass DeprecationWarnings, for the owner and the returned type (3.13/3.14 keep bare names). `cmath_errors` writes a `g25mod` module into a temp dir (no `importlib.invalidate_caches()`: it fails on the 3.15 JVM lane, a separate gap) and checks module-qualified, nested, renamed (`__qualname__`), `__module__ = None/5` classes. Affected cases rerun on 315/314/313 on both OSes: buffer_protocol_pep688, ctypes_runtime_gaps, bytes_dunder_bytes, ctypes_pointers_arrays, operator_native, float_int_overflow, complex_constructor, struct_formats, array_conversions.
## 2026-12-13: Q2 G2-6 `_csv` (slot B, on c9f67f9, not committed)
- New `CsvModule` (module, `State` with the dialect registry and field limit, the three types, `Error`), `CsvDialect` (dialect_new: option parsing, the C check order and texts), `CsvReader` (the parser state machine state for state, kept on the reader object) and `CsvWriter` (join_append_data as two passes). `_csv` is registered in `ExtensionRegistry` (not in NATIVE_MODULES) and added to both builtin_names goldens. Lane differences measured on CPython 3.13/3.14/3.15: 3.13 has the short dialect texts (`"delimiter" must be string, not X`, `"quoting" must be an integer`, no ", not X" on lineterminator) and the empty-name PyArg_UnpackTuple texts; 3.14+ has the `unicode character` texts and the 3.14 lineterminator type check in the set phase; only 3.15 propagates a non-AttributeError raised while reading an option off a dialect object.
- The registry and the limit belong to the module's `State`; Dialect.__new__ finds its State by walking the class's mro through a weak map (comparable to PyType_GetModuleByDef). Readers and writers keep the State of the module that made them; no parser or registry is static.
- Cases csv_dialect, csv_reader, csv_writer, csv_errors PASS on 315/314/313 on Windows and WSL Linux. W-min and K-min green (8324 methods, 0 over 8000); test_import_runtime and test_extension_registry pass. `phase4_audit.py imports --only _csv`: ok on 315/314/313 on both OSes. `tests --only _csv`: `MODULE _csv tier B: meets-floor` on both OSes (134 of 136 passing tests of CPython's test_csv ok; test_disallow_instantiation and test_lazy_import are skipped on the JVM).
- Known differences not fixed here (core, outside the ticket): the missing `__dict__` text names `Dialect`, not `_csv.Dialect`; unbound-descriptor TypeError texts and `type(r).dialect.__get__` differ; `get_dialect([])` says "unhashable type: 'list'" (CPython: "cannot use 'list' as a dict key"); pickling the reader type reports module `pickle`, not `_pickle`.
- Review round 1 (G2-6): `unregister_dialect`/`get_dialect` with an unhashable name raise CPython's TypeError (3.14+ "cannot use 'list' as a dict key (unhashable type: 'list')", 3.13 "unhashable type: 'list'"); an empty registry answers "unknown dialect" first (measured on all lanes). The module State now hangs off `PyClass.moduleState` (new field) instead of a weak map, so re-importing `_csv` 200 times leaves no old module alive. `isNumber` checks the class's `__index__`/`__int__`/`__float__` before the str payload. A reader whose input iterator advances the same reader raises `_csv.Error("iterator has already advanced the reader")` instead of a Java NPE.
- Review round 2 (G2-6): `Dialect.__new__` is registered with this module's State in its closure (`classAddMethodClosure`), so it does the tp_new wrapper's checks against its own module's Dialect, with CPython's texts (same on 3.13-3.15): "_csv.Dialect.__new__(Plain): Plain is not a subtype of _csv.Dialect", "..(X): X is not a type object (int)", "..(): not enough arguments"; `old.Dialect.__new__(new.Dialect)` is a TypeError. This replaced the `PyClass.moduleState` field of round 1 (PyClass.java is untouched again). `get_dialect`/`unregister_dialect` hash the name once (`State.lookup`).
- 2026-12-13 Q2 G2-9 `_hashlib`: new HashlibModule/HashlibHmac/HashlibKdf (registered in ExtensionRegistry and both golden name lists). HASH (subclassable, immutable, not instantiable), HASHXOF (subclass of HASH), HMAC (sealed), the twelve `openssl_*` constructors, `_constructors`, `new`, `openssl_md_meth_names`, `compare_digest` (OperatorModule.compareDigest made package-private), `get_fips_mode`, `hmac_new`, `hmac_digest`, in-house PBKDF2 and scrypt over the JDK digests. Texts measured on CPython 3.13/3.14/3.15 on Windows and Linux (lane and OS differences: unsupported-hash text, SystemError vs ValueError for a negative XOF length, scrypt int conversions, 32-bit C long on Windows). md5-sha1, ripemd160, sm3 are unsupported. HMAC is RFC 2104 over the shared digest engines, not javax.crypto.Mac (Mac rejects empty keys). scrypt refuses more than 1 GiB (CPython honours maxmem up to INT_MAX). Types are per module instance (test_hashlib imports `_hashlib` fresh), digests are synchronized per object (threaded update test). Cases hashlib_openssl_names, hashlib_hmac, hashlib_kdf, hashlib_errors pass on 315/314/313 on Windows and WSL. W-min (18/18, methodsize 0 over 8000), K-min (26 pass), test_extension_registry and test_import_runtime pass. `imports --only hashlib` ok on three lanes on both OSes; `tests --only hashlib` (3.15): `MODULE hashlib tier B: meets-floor` on Windows and Linux (test_hashlib 70 ok of 88 run, test_hmac meets-floor). Remaining test_hashlib failures are in the builtin modules, not `_hashlib`: blake2s thread safety, builtin string/data kwargs error order, `sys.modules['_md5']=None` not forcing ImportError. deselect.txt untouched.
- G2-9 review round 1: scrypt refuses n >= 2**(16*r) (r <= 3) with 'memory limit exceeded' as OpenSSL does; the UnsupportedDigestmodError class and the constructor map now live in a per-`create()` `HashlibModule.Mod` passed to find/byDigestmod/xofHmac, HashlibHmac and HashlibKdf (no statics leak into a fresh import; hashlib_hmac imports `_hashlib` fresh and checks both modules); `_hashlib.compare_digest() takes no keyword arguments` on all three lanes (measured). Cases + hashlib_guaranteed pass on 315/314/313 on both OSes; W-min 19/19, K-min 26 pass, `tests --only hashlib` meets-floor on Windows. Scratch lesson: a 3.14 probe of shake digest(1<<30 and up) allocated huge buffers and wrote two 2 GiB files; never probe huge lengths.

- Q2 G2-12 (2026-12-13, slot B, not committed): tier E messages. New `UnsupportedModules.java` (table of the 4 confirmed names; `install(boot)` wraps importlib's `_find_and_load`, rewrites the message of an exact `ModuleNotFoundError` in place, same exception object) called from `ImportSupport` after `ExtFinder.install`; `tests/test_tier_e_messages.py` (11 tests; 3 runs alone on Windows, 3 on Linux); `JVM_BACKEND.md` section. `phase4_audit.py imports` for the four names: tier-e-ok on both OSes, lanes 315/314/313. W-min and K-min (javac, methodsize 0 over 8000, lmin) clean. The start-up timing and the full conformance suites are left to G2-R.
- Q2 G2-12 correction (2026-12-13): the start-up timing and the full conformance suites were done, not left to G2-R: `print('hi')` 140.0 ms with the hook vs 139.5 ms without; Windows 315 527 passed / 0 failed / 3 skipped; Linux 315 524 passed / 3 failed / 3 skipped (the 3 are the R13 baseline). Review round 1: 3.15's traceback replaces the message of a missing stdlib module, so a native `_missing_stdlib_info` (3.15 only, `_MISSING_STDLIB_MODULE_MESSAGES` built from the same table) was added and both golden lists got the name; the hook now re-throws a `PyException` with the same state so its Java message is current.
- Q2 G2-7 (2026-12-13, slot A on e2a193d, not committed): `unicodedata`. New `tools/unicodedata_gen.py` (run by each lane interpreter; reads the host's `unicodedata`/`ucd_3_2_0` for all code points plus P3's NameAliases/NamedSequences, checks every entry with the host's `lookup`, self-checks a Python model of the normaliser and the name rules against the host, deterministic; `--check FILE` compares the decompressed sections); generated, committed tables `runtime/pyjvm315/runtime/ucd/ucd-15.1.0.bin` 214305 B, `ucd-16.0.0.bin` 222962 B, `ucd-17.0.0.bin` 237199 B (total 674466 B); new `UnicodedataModule`, `UnicodeTables` (lazy, per-section inflate), `UnicodeNormalizer`, `UnicodeNames`, `UnicodeSegments` (3.15 `iter_graphemes`); `ExtensionRegistry` and both golden lists; THIRD_PARTY_LICENSES (Unicode License V3, the tables are derived data); four conformance cases and `tests/test_unicodedata_tables.py`. `_ucnhash_CAPI` is absent (no C API), as the ticket says. Lookup-only names: 3.13/3.14 `lookup("TANGUT IDEOGRAPH-17000")` resolves although `name()` gives None; the generator finds such ranges by asking the host and stores them flagged (prefix id | 0x80).
- G2-7 results: cases 4/4 on 315/314/313 on both OSes; table test 7 passed, 3 runs alone per OS; `--check` 0 on all lanes on both OSes; W-min (19 cases incl. the 4 new) and K-min (26 PASS) clean, methodsize 0 over 8000; start-up `print('hi')` 144.6 ms vs base 144.7 ms; `imports --only unicodedata` ok on 3 lanes, both OSes. `tests --only unicodedata`: below-floor on both OSes, 61 of 66 (floor 63): `test_method_checksum` (str methods, out of scope), `test_failed_import_during_compiling` and `test_unicodedata_unload_reload` (subprocess of `sys.executable`), `test_disallow_instantiation` (cpython_only), `test_reference_loops` (runtime-wide: an instance of a function-local class is not collected even with no cycle; probe in q2g2/G2-7). Runtime-wide differences the cases avoid: `iter(it) is it` is False for a native iterator, and the generic "is not iterable"/"has no len()" texts use the bare class name. `tests --only _codecs`: `test_codeccallbacks` now imports and runs, but hangs in `CodecCallbackTest.test_crashing_decode_handler` (utf-16 decode with a handler that resumes before `exc.end`; a codec issue, not unicodedata) on both OSes; the tool's deselect line was reverted on both; my 3000 s overall limit cut the run off during the second attempt, so the other 8 `_codecs` ids were not measured.
- Q2 G2-7 correction (2026-12-13, review round 1): `test_disallow_instantiation` is cpython_only, so it leaves the denominator (phase4_audit.py lines 42-44): the floor is 62 of 65 and pyJVM has 61, one short. All four remaining misses are outside the ticket: `test_method_checksum` (str methods use JDK data), `test_failed_import_during_compiling` and `test_unicodedata_unload_reload` (`sys.executable` is ''), `test_reference_loops` (an instance of a function-local class is never collected). Round 1 also fixed the `test_crashing_decode_handler` hang: `CodecsCore` decoders (utf-8, ascii, utf-16, utf-32) now re-read `exc.object` after each handler call as CPython does (must be bytes, lane texts; bounds against the new length; the IndexError names the adjusted position, encode side too), with the new case `codecs_handler_object`; `del` of a native read-only property (setter "readonly": UCD.unidata_version, Segment.start/end, the csv and json ones) now raises "readonly attribute".
- Q2 G2-7 round 1 addendum (2026-12-13): the same `exc.object` rule now covers charmap, unicode-escape and raw-unicode-escape too (`test_mutating_decode_handler` hung in `CodecsMaps.decodeUnicodeEscape` once the first hang was fixed); the old `decodeFault(byte[])` overload is gone. `tests --only _codecs` on Windows 315: all 10 ids ran, none hangs; `test_crashing_decode_handler` passes.
- Q2 G2-7 round 2 (2026-12-13): with final=True the utf-8/utf-16/utf-32 decoders report the original input length as consumed (CPython's `_codecs` wrappers do), not the position in a handler's replacement object; final=False is unchanged. charmap and the escape codecs already reported the input length. `codecs_handler_object` now checks the direct `*_decode` counts and incremental utf-8/16/32 decoders after a mutating handler.
- Q2 G2-10 (2026-12-13, slot B): `_bz2` on vendored Apache Commons Compress 1.28.0 (bzip2 package only, shaded to `pyjvm315.vendor.bzip2` by `tools/vendor_java.py`; VERSION/PATCHES in runtime/pyjvm315/vendor/bzip2; archive SHA-256 ec49231630dda2f9f046ed8335d112a23133e0b4c85c9b2cf6c26ae2a973dc02, Apache-2.0, in THIRD_PARTY_LICENSES). Decompression runs through the general `CodecPump` (one virtual thread per decompressor, max_length+1 look-ahead, Cleaner stop, reachabilityFence on the owner; G2-11 `_lzma` should reuse it). PATCHES adds libbzip2-style early checks (magic bytes, nGroups/nSelectors, selector MTF, code length 1..20) so bad data raises OSError without waiting for more input. Core fixes: `PyClass.lookupProperty` stops at a class whose attrs hold the name (Python @property over a native one, BZ2File.closed), and `super()` finds native properties (socket.py `super().family`). Known gaps: `del d.unused_data` message, testOpenPathLikeFilename (io.open keeps FakePath as name).
- Q2 G2-10 review round 1 (2026-12-13, slot B): `CodecPump` reports a decoder failure at once when no output is waiting (max_length=0 used to return b'' forever on bad data), and `needs_input` is now "every byte given was read" even with output held back by max_length, as _bz2module.c sets it from avail_in (per-call eof/needs_input traces match CPython; cases added). `tools/vendor_java.py` (for G2-11) places each file by its renamed package (subpackage directories kept), accepts a `//` or missing leading comment (`header` is optional), checks stray files recursively; bzip2 `--check` still identical. test_codec_pump reads a whole 128 KB stream at max_length 1.
- Q2 G2-11 (2026-12-13, slot A): `_lzma` on vendored XZ for Java 1.13 (98 files of src/org/tukaani/xz, shaded to `pyjvm315.vendor.xz` by `tools/vendor_java.py`; VERSION/PATCHES in runtime/pyjvm315/vendor/xz, no patches; archive xz-java-1.13.zip SHA-256 05e22101086ecb01acfa5a48ca039d2f5d7010c3d3750b7fc19d12166fda5f17, 0BSD, in THIRD_PARTY_LICENSES). LzmaModule decodes through the shared `CodecPump` (unchanged); LzmaFilters carries liblzma's preset table, filter option checks, properties encode/decode and error texts. FORMAT_AUTO reads one byte before choosing; check is CHECK_UNKNOWN until the 12-byte .xz header; the .lzma header is checked byte by byte (picky in AUTO). Not expressible in XZ for Java (raised as "Invalid or unsupported options: XZ for Java ... does not support ..."): MF_HC3/BT2/BT3, nice_len < 8, encoder dict > 768 MiB, .xz check IDs other than 0/1/4/10, lzip input; preset 0 uses HC4. Known gaps: XZ for Java reads a whole LZMA2 chunk before decoding it, so max_length output and corruption errors inside a chunk arrive only once the chunk is complete (test_decompressor_chunks_maxsize, test_decompressor_bad_input fail; tier B 116/120 on both OSes); `del d.unused_data` message; RISC-V filter ID 11 follows liblzma < 5.6 (LZMAError), Linux CPython's liblzma decodes it.
- Q2 G2-11 review round 1 (2026-12-13, slot A): correction: RISC-V (filter ID 11) raises LZMAError only in `_decode_filter_properties` (liblzma < 5.6, as Windows CPython); .xz/FORMAT_AUTO streams whose block header names ID 11 still decode, because the vendored BCJDecoder supports RISC-V and refusing it would mean parsing block headers in the wrapper or patching vendor code (known gap). The .lzma memory limit is now compared with the header's dictionary size, as liblzma does, not with min(known size, dict) (lzma_formats case: 8 MiB dict, size 3300, memlimit 1 MiB). Known gap kept: XZ for Java buffers a whole LZMA2 chunk before decoding it (max_length output and in-chunk corruption errors arrive late).

## 2026-12-14: Q2 G2-R reruns, report, documents, full gates (slot A on 23fe82a, not committed)

**Audit reruns (step 1, lane 315, scratch dir seeded with the committed measurements, one module at a time per OS).** `report` run twice: GAPS.md and gaps.json identical bytes. Gaps 135 to 115 (Windows 58, Linux 57). Module lines, Windows / Linux:
- Meet the floor on both: `cmath` (test_cmath), `_csv` (test_csv), `hashlib` (test_hashlib, test_hmac), `_bz2` (test_bz2), `_lzma` (test_lzma). `_json` meets the floor on both (88/90, through the tests of `json`). Closed and gone from gaps.json: these six, `heapq`, `bisect`, `stat`, `_pydecimal`, and the four tier E names (`_testinternalcapi`, `tkinter`, `readline`, `_testcapi`: tier-e-ok on 315/314/313 on both OSes).
- Stayed, with the reason: `unicodedata` below-floor 61/65 on both (the four misses are outside the module: str methods on JDK data, sys.executable '', an instance of a function-local class that is never collected, see G2-7); `mmap` below-floor (Windows 39/44, Linux 45/48, runtime gaps); `json` below-floor on both (test_scanstring 3/4, test_unicode 16/17, test_tool 0/32 Windows and 0/34 Linux; test_decode 20/21 and all other test_json ids meet the floor); `_codecs` (Windows test_codecs 211/285, test_codeccallbacks 25/43, test_charmapcodec 0/4; Linux test_codecs 210/273); `math` 48/86; `_strptime` (Windows 46/57, Linux 47/50); `time` (Windows 32/52, Linux 32/49); `_locale` (test_locale 35/64 Windows, 35/40 Linux; test__locale 0/2 Windows); `winreg` 18/23; `nt` (test_os.test_os 149/219, test_os.test_windows 6/19, test_ntpath 74/103); `posix` (Linux: test_os.test_posix 48/143, test_os.test_os 188/324; G2-3 reported 56/143 for test_posix, the rerun's measurement differs); `_socket` (Windows) timeout: CPython 61.7 s, the JVM hit the 1800 s limit over 3 attempts (on Linux `_socket` meets the floor, 671/684).
- The tool appended one hang line to `work/q2/audit/deselect.txt`: `test_socket:BasicTCPTest2.testDetach  # hang on pyJVM, 2026-12-13`. Kept, as the ticket allows for G2-R; its comment says the id's final status is still timeout (the file hangs elsewhere too).
- `phase4_audit.py imports` on 315/314/313, both OSes, for the 17 modules plus the four tier E names: every audited module `ok`, the four tier E names `tier-e-ok`.

**Documents.** `STDLIB_STATUS.md` and `tools/stdlib_manifest.json` regenerated in WSL (full compile, jar and probe on 3.15 and 3.13, work dir `~/pyjvm-work/stdlib-g2r`, the compiler sources changed since N6 so every record was redone): 3.15 smoke 496 (was 481), imports 46, compiles 67 (3.13: smoke 473 from 462, imports 34, compiles 41); the `missing-native` rows for unicodedata, mmap (only `multiprocessing.shared_memory` still needs `_posixshmem`), _bz2, _csv and _lzma are gone; new `runtime-error` rows for `venv.__main__`, `unittest.__main__`, `xml.sax.expatreader` (they run now and exit or report). `JVM_BACKEND.md`: new section for the eight G2 native modules and the sys/os changes. `ROADMAP.md`: the Phase 4 exit-gate sentence uses owner answer 4's wording; no tier-table entry added (no tier confirmed). `work/queue.md`: G2 marked done 2026-12-14 (branch q2-gaps1, pull request to follow) and item 6 lists the gaps found during G2 (GAPS.md cannot be edited by hand and `report` has no notes input, so the list lives there). `work/q2_plan.md` section 9: one row per G2 ticket. `work/q2g2_plan.md`: G2-R row.

**Test fixes found by the gates (not in the tickets; uncommitted, in slot A):**
- `tests/test_phase4_audit.py::test_gaps_md_prints_...` asserted the old "every test_json id fails to import" correction; since G2-4 the report no longer proposes it, so the assertion now checks it is absent.
- `tests/test_ctypes_pyjvm.py::test_from_buffer_shares_only_ctypes_memory` failed on Linux (and would on Windows): its program closes the mmap in a `finally`, and since G2-8 `mmap` exists, so that `close()` raises `BufferError: cannot close exported pointers exist` and replaces the expected `TypeError`. `from_buffer(mmap)` is still refused by design, so the memory cannot be shown shared here (CPython shares it). The real gap: the refused call leaves a buffer export on the mmap. The test now prints the close result and records the current behaviour (gap logged in `work/queue.md` item 6).
- `tests/test_posix_socket_resolver.py::test_non_ascii_host_is_a_known_gap` (Linux) recorded the gap "no unicodedata, so the idna codec cannot be imported"; its own comment said to replace it once the codec works. With G2-7 it does: `getaddrinfo("\u00e9.invalid", AI_NUMERICHOST)` gives `gaierror -2` and the gethostby* calls on a lone surrogate give `UnicodeEncodeError`, as CPython. Test renamed `test_non_ascii_host_goes_through_the_idna_codec` and updated. (Side effect: the conformance case `socket_posix_names` now passes on Linux; it was in the R13 baseline.)
- After these fixes: Windows `test_ctypes_pyjvm.py` + `test_phase4_audit.py` 83 passed (exclusive lock, `--timeout 600`; includes a new canned-data test for the report's `_json` correction, which is live code); Linux `test_ctypes_pyjvm.py` + `test_posix_socket_resolver.py` + `test_phase4_audit.py` 88 passed, 2 skipped (the audit files copied from slot A into the clone for that run).

**Gates on 23fe82a (cold conformance caches, exclusive lock, pytest `--timeout 600`).**
- Windows: methodsize 9480 methods, 0 over 8000. pytest (3.13 venv) 2 failed, 578 passed, 200 skipped, 2 xfailed in 33:34: the two failures are the test fixes above (ctypes from_buffer, phase4_audit); both pass after the fix. Conformance 315 543 passed / 0 unsupported / 0 failed / 3 skipped; 314 528/0/0/18; 313 519/0/0/27 (`compare.py windows`: problems 0, 15 directory cases pass on each lane). 3000-case probe: 2920 compiles, 80 unsupported (floor 2918). W-min: javac clean, methodsize 0 over 8000, test_import_runtime 7 passed, 14 of 14 cases (3.15).
- Linux (WSL clone `~/pyjvm-n5-A`): methodsize 9480, 0 over 8000. pytest 2 failed, 739 passed, 37 skipped, 2 xfailed in 42:19: the ctypes from_buffer test and the resolver test above, both fixed and rerun (see above). Conformance 315 541 passed / 0 unsupported / 2 failed / 3 skipped; 314 527/0/1/18; 313 518/0/1/27. Every failure is in the R13 baseline: `time_struct_time_and_strftime` on all three lanes, `zlib_streams` on 3.15. (`compare.py linux` prints problems 4, which are these four failures; its baseline file has no rows.) Probe 2920 compiles, 80 unsupported. Strict lane 808 PASS, 0 FAIL, 0 UNSUPPORTED. K-min (javac, methodsize, lmin, selfhost pytest): javac clean (827 classes), 0 over 8000, lmin 26 PASS 0 FAIL 1 SKIP, 11 passed.
- Benchmarks (Windows, benchmarks/run.py, ABBABA, 3 runs per side, main 1345556 vs this tree, median ns): arithmetic runtime 15789 vs 15760 (0.998), generated 18803 vs 18837 (1.002); range_loop runtime 5059 vs 5080, generated 5914 vs 5942; calls runtime 244443 vs 235709 (0.964), generated 251479 vs 250040; collections runtime 20351 vs 20326, generated 26259 vs 26250; java rows within 0.7%. No slowdown. Start-up `print('hi')`: main 132.4 ms median, this tree 133.4 ms (+1.1 ms).
- Not run: linux-aarch64, macos-aarch64 and CI (no such runners here); W-ext and K-ext were not run as separate steps (their tests are part of the whole pytest runs above); Windows `_socket` audit rerun ended at the tool's limit (timeout, see above); `heapq`, `bisect`, `stat`, `_pydecimal` reruns (the ticket excludes them).
- Divergences from the ticket: the "Gaps found during G2 tickets" list is in `work/queue.md` item 6 and not in GAPS.md (see Documents); the first launch of the K-min step from the chain failed (quoting) and K-min was rerun alone after the benchmarks.

## 2026-12-14: Q1c C1 ctypes callbacks on C-created threads, `SyncSupport.MT` (slot B on ca43223, not committed)

- P1: K-min at the base on WSL slot B (javac, methodsize, lmin): javac clean (827 classes), 0 over 8000, lmin 26 PASS 0 FAIL 1 SKIP. Logs `~/pyjvm-work/q1c/p1/`.
- Step 1: new case `tests/conformance/ctypes_callback_cthread.py` (CreateThread / pthread_create, seven container rows, idents, `active_count`, `current_thread()` in the callback, `qsort`). CPython 3.15/3.14/3.13 on both OSes: every row `bad rounds 0 of 2`, `current_thread()` is a daemon `_DummyThread`. pyJVM at the base fails on all three lanes on both OSes (lost updates, `IndexError`/`KeyError` in both threads; Linux `CDLL(None)` + `pthread_create` work, so V2 is measured). Logs `E:\pyjvm-work\q1c\C1\base\`, `~/pyjvm-work/q1c/C1/base/`.
- Step 2 (owner questions 2 and 3 at their defaults): `CtypesCallback.make` calls `SyncSupport.enterMultiThreaded()` first, before the stub and the closure; `upcall` keeps a never-taken guard; `AtexitModule.orderedShutdown` sets it first; nothing clears it. `dispatch` treats a call as foreign when the thread is not `ThreadModule.MAIN`, not a `_thread` thread and has an empty frame stack: `Tracing.touch()` before, `SyncSupport.threadExit()` in a `finally` after (inside the existing `catch Throwable`); the freed-callback path is unchanged. V7: a `_thread` body with no frame exists (a native `_rawffi.FuncPtr` as the target), so `ThreadModule` gained a `ThreadLocal` set by its two thread bodies (`isPythonThread()`), as the ticket's fallback says. Test hooks `_pyjvm_rawffi._multi_threaded()` and `_thread_states()` (`FRAME_STACKS.size()`; needed because `sys._current_frames()` skips empty stacks, so `len(...) == 1` alone cannot fail). Javadoc of `SyncSupport`, `JVM_BACKEND.md` (threads paragraph "Who sets `SyncSupport.MT`", ctypes bullet; the line-2004 sentence removed).
- New `tests/test_ctypes_callback_threads.py` (sections flag, sync, many): 3 passed, three runs alone on each lane on each OS (18 runs, 15-26 s each); without the Java change all three fail (Linux 315).
- Case after the fix: PASS on 315/314/313 on Windows and Linux; 20 of 20 repeats on lane 313 on each OS. ctypes_* and threading_* cases (28 x 3 lanes): 84 PASS on Windows, 84 PASS on Linux. Lane 313: `test_ctypes_threads` 7 passed, `test_sqlite3_threads` 21 passed 2 xfailed, `test_threads_stress` (PYJVM_STRESS=1) 3 passed Win / 2 passed Linux, `test_ctypes_cpython` 19 passed 3 skipped Win / 21 passed 1 skipped Linux. No `hs_err` file.
- W-min: javac clean, 0 over 8000 (9484 methods), test_import_runtime 7 passed, 15 cases PASS. K-min (javac methodsize lmin): clean, 0 over 8000, lmin 26 PASS 1 SKIP. No changed method is near 4000 bytes.
- Start-up `print('hi')` (Windows, 10 runs per side ABBA): base 157.4 ms median, C1 154.5 ms (-2.9 ms). Benchmarks (Windows, benchmarks/run.py, 5 runs per side, ABBA then BAAB because the first two runs ran beside another slot's load; `Kernels.class` identical on both sides): every kernel within 1.007 except calls/generated 1.031 (head 254427 vs 246709 ns; in the quiet second round 1.02); no changed code is on that path, not bisected. Logs `E:\pyjvm-work\q1c\C1\perf\`.
- Divergences: `ThreadModule.java` is changed (not in the ticket's Owns list; the ticket's V7 fallback); two test hooks, not one; calls/generated above the 1.02 bound as stated above.

## 2026-12-14 Q1c C25: `time.gmtime` zone is `GMT` on Linux
- `TimeCalendar.structOf`: the `utc` branch now sets `zone = IoFd.KERNEL ? "GMT" : "UTC"` (glibc fills `tm_zone` with `GMT`; CPython on Windows uses its own `UTC`). `localtime` zones untouched; `strftime('%Z')` already reads the struct's `tm_zone`, so no change there.
- `tests/conformance/time_struct_time_and_strftime.py`: rows for `gmtime().tm_zone`, `tm_gmtoff`/`tm_isdst`, `gmtime()` of now, 9-tuple (`None`) and 11-tuple zone/gmtoff; `%Z`/`%z` of a gmtime struct and of the 11-tuple only off Windows (CPython's Windows strftime prints the host's local zone there, so those rows are host-dependent).
- Results (slot B, base 53e0b8b): `time_struct_time_and_strftime` PASS on Windows 315/314/313 and on Linux 315/314/313. W-min: javac clean, methodsize 0 over 8000, test_import_runtime 7 passed, 14/14 cases. K-min (javac, methodsize, lmin): clean, 0 over 8000, 26 PASS 0 FAIL 1 SKIP.
- The Linux baseline is now `zlib_streams` (3.15) only. `work/n0/baseline.md` and `work/c1/baseline.md` gained a dated line; `JVM_BACKEND.md` gained a clause.
## 2026-12-14 - Q1c C3 dead temporaries (slot A, base ca43223, not committed)

- Cause of P9 (`test_frombuffer.test_from_buffer`): JVM local slots are GC roots until the method returns; the compiled
  code left the last value in temporaries, argument slots (env-mode functions copy them into the environment and kept
  the slot), `for` iterators, comprehension iterators/targets/result slots and `with` managers. Also found: an inline
  comprehension's targets stayed in the frame's locals mirror (`frameSetLocalValue`), which kept the last element alive.
- Change (compiler only, no runtime change): `CodeBuilder.swap` (0x5F) and its stack-map rule (refuses category-2
  values); env and class-namespace stores use swap instead of a temp; argument slots nulled after the env copy (V5
  checked: in env mode no later code reads a parameter slot); `for`/`async for` iterator cleared at normal end (if an
  else suite follows) and at break_end; comprehension iterators, targets, result slot cleared, and targets not bound by
  the function dropped from the frame mirror (`frameDelLocal`; not at module or class level); `with` manager and
  exception slots cleared at the end; try/except exception slot cleared at done; single comparisons keep operands on
  the stack, chains clear their two slots; generator resume methods drop `$gen_iter_N`, `$yieldfrom_N`, `$with_mgr_N`
  env entries at the end of their statement. Exceptions leaving a statement do not clear (stated in JVM_BACKEND.md).
- `.temp()` sites (81 at base, 78 now). Cleared at the last load or at the end of their statement: implicit-namespace
  g/l/result slots; gen BinOp right, list/tuple/set/dict value slots, call arg/kw value slots, aug-assign value/result;
  multi-target assignment tmp (3 gen sites + the plain Assign); gen For it_slot and gen yield-from it_slot/result
  slots; gen with mgr/exc; `_store_target` unpacked/attribute/subscript tmp; function definition defaults, marked,
  decorators, fn slot; lambda defaults; genexpr value/env slots, async comprehension env; comprehension out/iterator
  slots; with manager/exc; For/AsyncFor iterator/result; ClassDef metaclass, namespace, class_kw, closure, decorators,
  class slot; AugAssign attribute/subscript obj/key/result; print keyword slots; try/except exc_slot; compare chain
  left/right. Removed (value stays on the stack): `_store_name` temp, compare single op. Left alone, with reason:
  module loader slot and the uncaught-exit guard slot (module lifetime); environment slots (the scope itself); the
  literal-string slot; yield value slot (the resume method returns right after); `persist_gen_value` (env-backed,
  entry persists: gap); generator exception/depth/fresh slots and returns (rethrown or returned at once); gen
  exception slot at done (cleared) and the two other gen exception sites (rethrown); try/finally exception and
  return slots (rethrown/returned); module_slot x3 (the module is in sys.modules anyway); body_exception (rethrown);
  depth ints x3 (not references to Python objects); type_slot (types). Match subjects live in `patma.py` (not owned):
  their synthetic local stays until return (gap).
- New case `tests/conformance/deleted_locals_collect.py`: the 17 shapes of p14d_min.py, p14c_p9's unittest rows
  (direct test_a..g and the runner; the `tb in __exit__` row left out: CPython ['NoneType', ...] vs pyJVM differs, a
  known gap), loop_var/break/else, comprehensions in a method, arguments rebound or deleted (through a factory: an
  object the caller passes directly is also held by the runtime's Java call helpers until the call returns; the first
  version, `m.arg_view_rebound(a, memoryview(a))`, failed once on Linux 313 and passed elsewhere, JIT-dependent; gap
  recorded in JVM_BACKEND.md), with managers, bytearray and plain objects via weakref.ref, generators; gc.collect()
  three times per check. At base it fails (E:\pyjvm-work\q1c\c3\base_case_315.log: m, m2, m3, s6, s7 BufferError,
  loop/comprehension/argument/with rows True, unittest rows BufferError).
- Class bytes: 511 of 532 conformance sources compile to different bytes (21 unchanged, 1 compile error on both).
- Results: case PASS 315/314/313 Windows (1 run per lane after the argument-row rewrite, 1 before) and Linux (3 runs
  per lane after the rewrite, 9/9);
  lambda_nested_closures, bytearray_export_resize, array_export_resize, mmap_* PASS on 3 lanes both OSes. Host compile
  of every conformance case: no stack-map errors. test_frombuffer.test_from_buffer ok on Windows and Linux (3.15 lane;
  test_from_buffer_memoryview still D1.7). tests/test_ctypes_cpython.py Windows 19 passed 3 skipped, Linux 21 passed 1
  skipped; tests/test_array_exports.py 5 passed both. Full conformance 315: Windows 544 passed / 0 failed / 3 skipped;
  Linux 542 / 2 (R13 baseline: time_struct_time_and_strftime, zlib_streams) / 3. 3000-case probe 2920 compiles (floor
  2918). K-min KMIN_COMPILER=1 (Linux): javac clean, 0 of 9480 over 8000, lmin 26 PASS 0 FAIL 1 SKIP, selfhost
  pytest 11 passed. W-min after (E:\pyjvm-work\q1c\c3\wmin-after): javac clean, 0 over 8000, test_import_runtime 7
  passed, 14 of 14 cases. P1 W-min at base: E:\pyjvm-work\q1c\p1\wmin-A-ca43223.
- Benchmarks (Windows, benchmarks/run.py ABBABA vs ca43223, 3 runs per side, median ns): head/base arithmetic runtime 1.001, generated 0.996; range_loop 1.002 / 1.001; calls 0.986 / 1.008; collections 0.994 / 1.005; java rows within 0.9%. Every kernel within 1.02 (logs E:\pyjvm-work\q1c\c3\bench\, base a shared clone at ca43223 in E:\pyjvm-work\q1c\c3\base).
- Not run: 314/313 full conformance lanes (the caller asked for full 315 on both OSes), strict lane.
