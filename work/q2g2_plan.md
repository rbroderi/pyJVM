<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Q2 group G2 plan: first batch of audit gaps (branch `q2-gaps1`)

Planner output, 2026-12-12. Base: `q2-gaps1` = main `1345556` (G1 merged as PR #51). Sources read: `work/q2_plan.md` (sections 1, 3,
6, 8, 9 and the G1 ticket format), `work/q2/audit/GAPS.md`, `gaps.json`, `README.md`, the result files under
`work/q2/audit/tests-<os>-315/`, `tools/phase4_audit.py`, `tests/test_phase4_audit.py`, `tools/phase4_modules.json`, `ROADMAP.md`
(tier table, build-versus-vendor rule), the HANDOFF notes Q2 A1, E1, A3, A4, F1, and the runtime code named in each ticket. Nothing
was built, no JVM was started, nothing was committed; this file is the only repository change.

Executors: as in G1. One implementer per ticket at the ticket's tier (never Fable); a Haiku agent reruns the acceptance commands; a
fresh Opus agent reviews the diff against the ticket's checklist plus section 2.2; a fix round if needed; then the lead appends the
HANDOFF entry, commits and pushes. An implementer who finds a fact that contradicts this plan stops and reports; they do not pick an
alternative.

## 0. What was measured, and what was not

### 0.1 Measured for this plan (2026-12-12)
- **The new floor rule on the committed measurements** (a simulation with the tool's own functions, nothing written): with the
  C-accelerator tests charged to the C module's row only, `heapq`, `bisect`, `stat` and `_pydecimal` become `meets-floor` on both
  OSes (floor counts: `test_heapq` 35/35, `test_bisect` 22/23, `test_stat` 7/7 Windows and 9/9 Linux, `test_decimal` 374/384). No
  other module changes status. With `test_hmac -> _hmac` added to the rule, the proposed row `_hmac` goes from `no-test` to
  `below-floor` 0/28 on both OSes. Gap total 141 -> 135 (Windows 71 -> 68, Linux 70 -> 67). Test-id rows: Windows `below-floor`
  105 -> 101 and `meets-floor` 45 -> 49; Linux 86 -> 82 and 59 -> 63.
- **Causes of every `test-import-error`, timeout and uncaught exception**, read from the result files (75 test ids):
  1. Windows, 6 ids (`test_math`, `test_cmath`, `test_socket`, `test_winreg`, `test__locale`, `test_os.test_os`): `TypeError: object
     is not sliceable: SimpleNamespace`. **pyJVM has no `sys.getwindowsversion` at all**; the audit tool installs a stand-in
     (`phase4_audit.SHIM`, a `SimpleNamespace(platform=2)`), and `platform.win32_ver()` (`winver[:3]`, `winver[:2]`, reached through
     `platform.machine()` in `test_math.py:474`) and `test_winreg.py:23` slice it. The gap is the missing function, not slicing.
  2. Windows, 2 ids (`test_time`, `test_strptime`): `FileNotFoundError ... \pyjvm`. `platform.libc_ver()` (`test_strptime.py:16`,
     `test_time.py:549`) opens `sys.executable`, which pyJVM sets to the relative name `pyjvm` (`ImportSupport.java:454`; nothing
     ever sets the `pyjvm.executable` property). On Linux `os.confstr` answers first, so the file is never opened.
  3. Linux, `test_os.test_posix`: `AttributeError: module 'os' has no attribute 'sched_getscheduler'` (a class-level decorator at
     `test_posix.py:2166`).
  4. Both OSes, all 18 `test_json.*` ids: `test_json/__init__.py:14` needs `_json`.
  5. Both OSes, `test_dis`: `code.replace()` supports only `co_flags` (`test_dis.py:227` passes `co_linetable`).
  6. Missing modules named by an import ticket below: `unicodedata` (`test_unicodedata`, `test_codeccallbacks`), `_csv`
     (`test_csv`), `cmath` (`test_cmath` on Linux), `mmap` (`test_os.test_windows`).
  7. Missing modules not in this group: `pyexpat` (`test_pyexpat`, `test_xml_etree`), `_symtable`, `faulthandler`, `_wmi`
     (all proposed tiers); `asyncio.tasks._CTask` (`test_asyncio.test_eager_task_factory`, `test_futures2`: `_asyncio`);
     `_remote_debugging` (`test_asyncio.test_tools`, proposed tier E).
  8. `test_asyncio.test_runners` (both OSes): uncaught `KeyboardInterrupt` from `_thread.interrupt_main()`.
- **CPython reference facts**, on the lane interpreters (`E:\pyjvm\.venv313/.venv314/.venv315` on Windows, 3.13.18 / 3.14.10 /
  3.15.2; `~/pyjvm-n5-A/.venv313` and `.venv315` in WSL). Each is quoted in the ticket that uses it. In short: the public names of
  `_hashlib`, `_hmac`, `_json`, `_csv`, `cmath`, `mmap`, `_bz2`, `_lzma`, `unicodedata` per lane; `unicodedata.unidata_version`
  15.1.0 / 16.0.0 / 17.0.0; `sys.getwindowsversion()`'s type and fields; `platform.libc_ver()` on Windows; the `os.sched_*` names,
  constants and error texts on Linux; the fields of a `ModuleNotFoundError`; the CPython-passing test count of every test id used
  as acceptance.
- **Table size for `unicodedata`**: names of all named code points, one per line, zlib level 9: 413 KB (15.1), 430 KB (16.0),
  460 KB (17.0); the nine per-code-point properties as text, zlib level 9: about 92 KB per version. So three versions cost at most
  about 1.7 MB before any range rule for the algorithmic names.

### 0.2 Not verified (each is flagged again in its ticket)
- V1. **`E:\cpython` and `~/cpython` have `Lib` only.** `Modules/` and `Python/` are not checked out (sparse checkout, `5b28ebd109`),
  so no C source was read for this plan. Tickets G2-5, G2-6, G2-8 port C files; lead pre-step P2 checks them out first.
- V2. Linux reference facts for the 3.14 lane (only 3.13 and 3.15 were run in WSL).
- V3. What each test file does once it loads. A cause ticket (G2-1, G2-2, G2-3) can uncover a second import blocker; each says what
  to do then.
- V4. Versions, sizes and internals of the vendored-library candidates (section 7, Q1). The figures are from memory, with no
  network access; step 1 of G2-10 and of G2-11 verifies them (D5).
- V5. That `importlib._bootstrap._gcd_import` reaches `_find_and_load` through the module global on pyJVM (G2-12's hook).
- V6. Whether a vendored codec has a method over 8000 bytes (the methodsize gate).

## 1. What G2 contains, and what it leaves

Section 6 of `work/q2_plan.md` fills the group: `import` and `test-import`/`crash` gaps first (rule 3), then the `tier-e` ticket;
12 tickets at most, not counting ticket 0 and the final report ticket; proposed-tier modules are skipped (rule 6).

| id | title | gap class | tier | depends on | may run in parallel with |
| --- | --- | --- | --- | --- | --- |
| G2-0 | Audit: C-accelerator tests count for the C module's row only (owner decision) | tool | sonnet | P1 | nothing (every later ticket uses the tool) |
| G2-1 | `sys.getwindowsversion` on Windows; the audit's stand-in removed | test-import cause 1 | opus | G2-0 | G2-4 |
| G2-2 | `sys.executable` is empty when pyJVM has no launcher | test-import cause 2 | sonnet | G2-1 | G2-4, G2-3 |
| G2-3 | `os.sched_*` on Linux | test-import cause 3 | opus | G2-0 | slot A tickets |
| G2-4 | `_json` | import (and test-import cause 4) | sonnet | G2-0 | slot A tickets |
| G2-5 | `cmath` | import | sonnet | G2-1, P2 | slot B tickets |
| G2-6 | `_csv` | import | sonnet | G2-0, P2 | slot B tickets |
| G2-7 | `unicodedata` | import | opus | G2-0, P3 | slot A tickets |
| G2-8 | `mmap` | import | opus | G2-0, P2 | slot A tickets |
| G2-9 | `_hashlib` with HMAC, PBKDF2 and scrypt | import | sonnet | G2-0 | slot B tickets |
| G2-10 | `_bz2` (vendored Apache Commons Compress, bzip2 package; approved, answer 1) | import | opus | G2-0 | slot A tickets |
| G2-11 | `_lzma` (vendored XZ for Java; approved, answer 1) | import | opus | G2-10 | slot A tickets |
| G2-12 | Tier E messages | tier-e | sonnet | G2-0 | slot B tickets |
| G2-R | Reruns, `report`, documents, full gates, pull request | report | sonnet (Haiku runs the commands) | all | none |

Order. Lead pre-steps P1-P3; G2-0 alone; then two lanes:
- **Slot A**: G2-1, G2-2, G2-5, G2-6, G2-9, G2-12.
- **Slot B**: G2-4, G2-3, G2-7, G2-8, G2-10, G2-11.

Files overlap between the lanes in exactly three places, all one-line additions that the lead merges at commit time:
`ExtensionRegistry.java` (one `reg(...)` line per new module), the golden lists `work/q2/builtin_names_windows.txt` and
`work/q2/builtin_names_linux.txt` (one name per new module, sorted), and `THIRD_PARTY_LICENSES` (G2-7, G2-10, G2-11, all in slot
B). No other file is touched by two tickets, except `tools/phase4_audit.py` and `tests/test_phase4_audit.py` (G2-0, then G2-1:
serial). Every runtime `.java` change rebuilds the runtime once per lane and OS (a cold build can take most of an hour), so a
ticket's gates start only when its diff is final.

**Left out of G2, with the reason** (they stay in `gaps.json`):

| gap | why not in G2 |
| --- | --- |
| `_ssl` (both OSes, 196 and 199 tests) | Needs no vendored library (the roadmap names the JDK's `SSLEngine`), but it is a group of its own: sockets, certificates, contexts, sessions. Question Q4 |
| `_asyncio` (both OSes), with `test_asyncio.test_runners` (uncaught `KeyboardInterrupt`) inside it | A tier C engine with 1259 and 1192 failing tests; closing the interrupt cause alone would not move the row. Its own group. Q11 |
| `_opcode` (`test_dis` needs `code.replace(co_linetable=...)`) | It hides one test id, and the 12-ticket limit is reached; `dis` over pyJVM's own code objects is a tier C design question, not an import fix. Q11 |
| `xml.etree` (`test_xml_etree` needs `pyexpat`) | `pyexpat` has a proposed tier. Q3, Q5 |
| Proposed tiers: `_zstd`, `pyexpat`, `_lsprof`, `_symtable`, `faulthandler`, `syslog`, `_multiprocessing`, `_posixshmem`, `_wmi`, `_zoneinfo` (import gaps); `_datetime`, `_decimal`, `_pickle`, `_bisect`, `_heapq`, `_functools`, `_stat`, `_hmac` (below-floor); `_tracemalloc`, `_interpreters`, `_remote_debugging`, `_dbm`, `_gdbm` (tier-e) | Rule 6: no ticket before the owner confirms the tier. Unconfirmed (section 8, answer 5), so G2-12 covers only the four confirmed tier E names |
| All `below-floor` and `timeout` gaps | Later batches (G5..), rule 3 |

**What G2 closes if every ticket lands** (rule 5: `meets-floor` on every OS the module exists on): by G2-0 `heapq`, `bisect`,
`stat`, `_pydecimal` (8 rows); the import gaps `cmath`, `_csv`, `unicodedata`, `mmap`, `hashlib`, `_json`, `_bz2`, `_lzma`
(16 rows); the tier E rows of `_testinternalcapi`, `tkinter`, `readline`, `_testcapi` (8 rows). **What only
changes class** (the file loads, the real rate becomes visible, the gap stays for a `below-floor` batch): Windows `math`,
`_socket`, `winreg`, `_locale`, `nt`, `time`, `_strptime`; Linux `posix`; `json` and `_codecs` on both OSes.

### Lead pre-steps (not tickets)
- **P1. Slots.** Both Windows slots and both WSL clones to `q2-gaps1` at `1345556`, clean (`git status` empty; a leftover diff is
  saved under `E:\pyjvm-work\q2g2\p1\` first, as in G1's T0). WSL refresh: `bash /mnt/e/pyjvm-work/n6/refresh_one.sh <A|B>
  win/q2-gaps1`. W-min and K-min at the base, logs under `E:\pyjvm-work\q2g2\p1\` and `~/pyjvm-work/q2g2/p1/`.
- **P2. CPython C sources (lead-run, dev-time download).** The C files must come from the same commit as the `Lib` checkout
  (`5b28ebd109` when this plan was written), so the sparse checkout is widened in place and nothing is fetched to a new ref.
  Windows (PowerShell):
  ```
  git -C E:\cpython describe --tags --always      # note the tag or commit the Lib checkout is on
  git -C E:\cpython rev-parse --short=10 HEAD     # expect 5b28ebd109
  git -C E:\cpython status --short                # expect no output
  git -C E:\cpython sparse-checkout list          # expect: Lib
  git -C E:\cpython sparse-checkout add Modules Python Objects Include
  git -C E:\cpython rev-parse --short=10 HEAD     # unchanged
  git -C E:\cpython describe --tags --always      # unchanged
  Test-Path E:\cpython\Modules\cmathmodule.c, E:\cpython\Modules\_csv.c, E:\cpython\Modules\mmapmodule.c, E:\cpython\Modules\_json.c, E:\cpython\Python\sysmodule.c
  ```
  WSL (a script file run with `MSYS_NO_PATHCONV=1 wsl -e bash /mnt/e/pyjvm-work/q2g2/p2/p2.sh`, R6):
  ```
  set -e
  git -C ~/cpython describe --tags --always
  git -C ~/cpython rev-parse --short=10 HEAD      # must equal the Windows value
  git -C ~/cpython status --short
  git -C ~/cpython sparse-checkout list
  git -C ~/cpython sparse-checkout add Modules Python Objects Include
  git -C ~/cpython rev-parse --short=10 HEAD
  ls ~/cpython/Modules/cmathmodule.c ~/cpython/Modules/_csv.c ~/cpython/Modules/mmapmodule.c ~/cpython/Modules/_json.c ~/cpython/Python/sysmodule.c
  ```
  The `add` may fetch blobs from the clone's remote (a partial clone). Stop conditions: `HEAD` or `describe` differs before and
  after, the two machines are on different commits, `status` is not empty, or a listed file is missing. Then G2-1 (for
  `sysmodule.c`), G2-4, G2-5, G2-6 and G2-8 do not start, and the lead reports. The output of both runs is kept under
  `E:\pyjvm-work\q2g2\p2\` and the describe value goes into the HANDOFF note. Only the 3.15 sources exist locally; 3.13 and 3.14
  differences are found by running the conformance cases on those lanes.
- **P3. Unicode alias files (dev-time download, six small text files, not committed).** `NameAliases.txt` and
  `NamedSequences.txt` of Unicode 15.1.0, 16.0.0 and 17.0.0 from `https://www.unicode.org/Public/<version>/ucd/` into
  `E:\pyjvm-work\ucd\<version>\`. Needed by G2-7's generator only.
- **P4. Owner questions**: answered or settled by lead default on 2026-12-12 (section 8). No ticket waits on an answer.

## 2. Rules for every brief (copy into each)

### 2.1 Working rules
- R1. **Platforms and slots.** Slot A is `E:\pyjvm-work\wt-n5-A` plus WSL `~/pyjvm-n5-A`; slot B is `E:\pyjvm-work\wt-n5-B` plus
  `~/pyjvm-n5-B`. Branch `q2-gaps1`. Scratch: `E:\pyjvm-work\q2g2\<ticket>\` and `~/pyjvm-work/q2g2/<ticket>/`. Evidence that is
  kept goes under `work/q2/`.
- R2. **Run lock.** Every JVM run (build, case, pytest, probe, test file) holds a slot. PowerShell: set `$work='E:\pyjvm-work'`,
  `$env:PYJVM_WORK='E:\pyjvm-work'`, `$env:PYJVM_MAIN='E:\pyjvm'`, dot-source `E:\pyjvm\work\n0\RunLock.ps1`, then
  `$h = Enter-RunLock "<ticket> <what>"; try { ... } finally { Exit-RunLock $h }` (pass `$h`). WSL: `work/n0/run_lock.sh`
  (`take_lock`, `drop_lock`). The Windows and Linux locks are separate. Full gates set `PYJVM_LOCK_EXCLUSIVE=1`. Never two full
  suites at once on one checkout. `phase4_audit.py` takes the lock itself, per test id.
- R3. **Gates.** methodsize stays at 0 methods over 8000 bytes (`python -m pyjvm315.methodsize --runtime`). Conformance runs on
  lanes 315, 314 and 313 on both OSes for every new case, and the whole conformance suite at G2-R. W-min
  (`work\c1\wmin.ps1 -Tree <slot>`) and K-min (`KMIN_STEPS="javac methodsize lmin" PYJVM_TREE=<clone> bash work/c1/kmin.sh`) for
  every ticket that changes a `.java` file. `tests/test_extension_registry.py` and `tests/test_import_runtime.py` for every
  ticket that adds a module. Every new pytest file is first run alone three times.
- R4. **Platform classes.** Windows never loads a `Posix*` class and Linux never a `Windows*` class. A module that needs both
  reaches each through a lambda body, as `ExtensionRegistry` does (never a method reference).
- R5. **Never commit** a jar, class file, native library (`.dll`, `.so`, `.dylib`, `.rlib`), cargo `target/` directory or
  database.
- R6. **Writing files.** Only with the Write and Edit tools, or a `.py` script (written with Write) run with uv. Never through
  Bash heredocs, `cat >`, `tee` or `python -c` edits. No backslashes in Bash commands. WSL commands go in a script file run with
  `MSYS_NO_PATHCONV=1 wsl -e bash /mnt/e/...` (strip CRs first). Python only through `uv run --no-project` or a lane venv
  interpreter by full path.
- R7. **Timeouts.** Every test, build and gate command has one (`pytest --timeout` plus an overall limit, `timeout` in WSL,
  `WaitForExit` plus `taskkill /T` in PowerShell, `timeout=` on every `subprocess.run`). A run past 3x its normal time is hung:
  stop it and find the stuck test. Briefs to anyone who runs tests include this rule.
- R8. **Process safety.** Signals go only to your own children; every child sleeps at most 30 s; no huge-allocation probes; never
  run `test_preexec_fork_failure`; do not shut down WSL.
- R9. **`HANDOFF.md`** is append-only and edited by the lead: one dated note per ticket; each implementer's report ends with the
  note's text. Implementers do not commit.
- R10. No placeholders: what is not implemented is absent or raises a clear error; no `catch` turns a failure into a default. New
  `.java` files start with `// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception`; new
  `tools/*.py`, `tests/**/*.py` with `# SPDX-License-Identifier: GPL-3.0-or-later`. Vendored files keep their own headers. No
  change under `.github/workflows`. End users download nothing beyond pyJVM; dev-time downloads are the lead's steps only.
- R11. **A new Java module** is registered in `ExtensionRegistry` (`reg("<name>", () -> XModule.create())`, in the OS branch it
  belongs to) and its name is added to both golden lists (`work/q2/builtin_names_<os>.txt`, kept sorted; a module of one OS goes
  into that OS's list only). It is **not** added to `compiler.NATIVE_MODULES`: the import goes through importlib's
  `BuiltinImporter` at run time, as `_sqlite3` does, and the compiler, the self-hosted compiler and the benchmarks stay untouched.
  Version-dependent names are guarded with `LangVersion.atLeast`.
- R12. **Audit runs in a ticket** use a scratch `--out` (R1) and `--redo`. The tool appends a hang deselect to the checkout's
  `work/q2/audit/deselect.txt`; a ticket reports such a line and reverts it (only G2-R's official rerun keeps one). Commands:
  Windows `& E:\pyjvm\.venv315\Scripts\python.exe tools/phase4_audit.py tests --lane 315 --out <scratch> --only <m> --timeout 1800
  --redo` from the slot, with `PYJVM_WORK` set; WSL `.venv315/bin/python tools/phase4_audit.py tests --lane 315 --out <scratch>
  --only <m> --redo` in the clone, after `. ~/pyjvm-env.sh` and `export PYJVM_LOCK=/mnt/e/pyjvm-work/run.lock`. The line to quote
  is `MODULE <m> tier <t>: <status> (...)`.
- R13. Known Linux baseline failures, not yours: `socket_posix_names` and `time_struct_time_and_strftime` (all lanes),
  `zlib_streams` (3.15).

### 2.2 Review checklist for every ticket (Opus)
1. Only the ticket's files changed; no build output committed; SPDX lines; no workflow file.
2. No placeholder, no silent fallback, no swallowed exception; every error text is CPython's for that lane or names the module.
3. No `Posix*` reference reachable on Windows and no `Windows*` reference reachable on Linux outside a lambda body; the
   class-load check of `tests/test_extension_registry.py` still passes.
4. methodsize 0 over 8000; W-min and K-min logs exist; no leftover `java` process, lock file or scratch directory in the tree.
5. Every `subprocess.run` in new tests has `timeout=`; tests write only under their own temporary directory.
6. Tests would fail if the feature were removed (none passes by skipping, by comparing a value with itself, or by catching the
   error it should report). A conformance case that prints nothing on one OS says so in its first line.
7. The audit numbers in the report come from the quoted `MODULE` lines, not from memory; `deselect.txt` is unchanged.

## 3. Decisions that several tickets share

- **D1. The floor and the C-accelerator tests** (owner, 2026-12-12). A pure-Python module's floor is judged on the rate that
  leaves out the tests of a C accelerator; those tests count only for the C module's own row. In the tool this holds for a test
  id `i` of module `M` exactly when `C_ACCEL_MODULES` maps `i`'s test file to a C module `T`, `T != M`, and `T` is a row of the
  table on that OS with no test id of its own (the tool's `c_rows`). Three consequences, all decided here:
  1. `operator` and `warnings` keep their C classes in the count: `_operator` and `_warnings` have no row (pyJVM implements both
     in Java, and their C classes mostly pass: 51/59 and 61/80). `_asyncio` keeps everything: the C tests are its own.
  2. `test_hmac -> _hmac` is added. `_hmac` is a C module with a Python fallback (proposed tier A), its 28 tests skip with
     "requires _hmac", and without the entry `hashlib` could never reach the floor on `test_hmac` (62/143 today, 28 of the
     failures being those). The skip-reason rule finds them; no class rule is added.
  3. `test_json -> _json` is added. `json` is tier A (pure Python) and `_json` its accelerator (tier C, a row with no test id).
     The existing class rule `Test(?:Eager)?C[A-Z]\w*` matches `TestCDecode` and its siblings. Today every `test_json.*` id fails
     to load, so nothing changes until G2-4.
- **D2. Module registration**: R11. All new modules are built-in on pyJVM on both OSes, although CPython builds some as shared
  extensions (`unicodedata`, `_bz2`, `_lzma`, `_hashlib` on Windows). Their `__spec__.origin` is `built-in` and they have no
  `__file__`; this is what `_sqlite3` already does.
- **D3. Reference behaviour and lanes.** Each module ticket writes differential conformance cases under `tests/conformance/`
  (compared with CPython by the existing runner on 315, 314, 313). Where a text or a name differs between lanes (measured examples:
  `_hashlib.scrypt`'s error texts, `unicodedata`'s 3.15 functions, `mmap.mmap.set_name`, `_hmac` being built-in from 3.14), the
  Java code branches on `LangVersion.atLeast` and the case prints the lane's own value. An implementer measures any text this plan
  does not quote on the lane interpreter before writing it; no text is written from memory.
- **D4. What "acceptance" means for a cause ticket** (G2-1, G2-2, G2-3). The named test ids must stop being
  `test-import-error`; their new status is reported with `N/D`. `meets-floor` is not required: the gap changes class and stays in
  `gaps.json`. For a module ticket the acceptance is rule 5: `MODULE <m> ...: meets-floor` on every OS the module exists on. A
  module ticket that cannot reach the floor after its fix rounds is reported with the list of failing tests; it is not closed and
  nothing is deselected to reach the number.
- **D5. Vendored Java code** (only G2-10 and G2-11; approved by the owner, answer 1): sources, never a jar; under
  `runtime/pyjvm315/vendor/<library>/` with the package renamed to `pyjvm315.vendor.<library>` by a script
  (`tools/vendor_java.py`, written by G2-10, with a `VERSION` file and the list of files taken, like `tools/vendor_sqlite.py`);
  original license headers kept; an entry in `THIRD_PARTY_LICENSES`; only the classes the module needs.
  - **Verify first (the ticket's step 1, a dev-time download run by the lead or with the lead's go-ahead).** Before any code is
    written the ticket finds, from the project's own release page, the latest release version, its license (the license file of
    that release, read, not assumed), the size of the source files taken, and the download URL of the source archive; it
    downloads that archive once into the ticket's scratch directory and computes its SHA-256. The figures in this plan are from
    memory (V4) and are replaced by these. A license other than the one named in the ticket, or a release that no longer has the
    classes named, stops the ticket.
  - **Recorded in `THIRD_PARTY_LICENSES`**: name, version, license with its full text, download URL, the archive's SHA-256, the
    list of files taken and the shaded package name. `VERSION` holds the same version, URL and hash, and `tools/vendor_java.py`
    refuses an archive whose hash differs.
  - **The methodsize gate applies to every Java class in the runtime jar, vendored code included** (answer 12). If a vendored
    method is over 8000 bytes the ticket stops and reports it; it does not edit the library (V6).
  - **Edits to vendored files** are limited to the package rename and to cutting references to library classes that are not
    taken (G2-10 only: helpers outside the bzip2 package). Each such cut is listed in a `PATCHES` file beside `VERSION`. A cut
    that would change decoding or encoding logic is not made: the ticket stops and reports.

## 4. Tickets

### G2-0. Audit: C-accelerator tests count for the C module's row only
Tier: **sonnet** (a rule change in an existing pure-Python tool, with tests; the rule is D1). Slot B. Carries section 2.
Owns: `tools/phase4_audit.py`, `tests/test_phase4_audit.py`, `work/q2/audit/GAPS.md`, `work/q2/audit/gaps.json` (written by
`report` only), `work/q2/audit/README.md`, `work/q2_plan.md` (sections 6, 8, 9).
Code paths that change (checked against the source at `1345556`):
- `C_ACCEL_MODULES` (line 95): add `"test_hmac": "_hmac"` and `"test_json": "_json"`. The comment block above it (lines 86-94) is
  rewritten: it now states D1, not "the floor rule is not changed".
- New pure function `c_rows(table, host) -> set[str]` (the expression of `build_records` line 1640) and
  `charged_to(c_rows, module, test_id) -> str | None` (D1's condition; today spread over lines 1678, 1690-1691 and
  `charge_c_modules`).
- `pass_rate` (line 483): unchanged. It keeps returning `D`, `N` (all tests) and `Dc`, `Nc`. New pure function
  `floor_counts(stats, charged: bool) -> (d, n)`: `(D - Dc, N - Nc)` when charged, else `(D, N)`.
- `id_status(result, file_id="", charged=False)` (line 537): the floor is applied to `floor_counts`; `no-data` when that `d` is
  0. Every caller passes the pair: `id_statuses` (line 1246, new parameters `module` and `c_rows`), the per-id progress line of
  `_cmd_tests` (line 1391) and its `MODULE` lines (1402-1405), `build_records` (1656), `report_counts` (1853), the
  classification notes of `render_report` (2093, status only matters for `uncaught-exception`, unchanged). The `MODULE` lines
  move into a pure function `module_lines(entries, per_module, results, table, host) -> list[str]` so that a test can check them
  without a JVM.
- `module_status` (line 556): unchanged; it already takes the per-id statuses.
- `build_records` (line 1634): `statuses` are the charged statuses (the `statuses_ex` branch of lines 1673-1676 becomes the
  rule). Record fields: `D`, `N`, `rate`, `failing` are the floor counts; new `D_all`, `N_all`, `rate_all`, `status_all` hold
  the measured values with C tests counted; `Dc`, `Nc` stay; `status_ex`, `rate_ex` and `only_c` go.
- `charge_c_modules` (line 1729): the C row still takes the tests as its evidence and `c_accel_in` still lists the row ids. The
  owner row no longer gets the cluster line "C-accelerator tests: counted in ..." (lines 1747-1750): those tests are no longer
  failing tests of that row.
- `make_gaps` (line 1769): `c_accel_tests` becomes `{"cpython_ok": Dc, "jvm_ok": Nc, "rate_including": rate_all,
  "status_including": status_all}`; `below_floor_only_through_c_accel` is removed; `c_accel_evidence_from` and `c_accel_in` stay.
- `report_counts` (line 1840): `meets_ex` becomes `meets_all` (from `status_all`). An id that belongs to two modules of one OS
  with different charges is an `AuditError` (none exists today).
- `render_report`: the section keeps its heading `## Owner decision: C-accelerator tests` (tests split on it) and becomes the
  record of the answer: the decision with its date, D1's condition in one sentence, the same two-way table (now "as decided" and
  "with C-accelerator tests counted"), the list of C rows that take tests (`_heapq`, `_bisect`, `_pickle`, `_datetime`,
  `_functools`, `_stat`, `_decimal`, `_hmac`, `_json`) and the modules whose C classes stay counted with the reason (`operator`,
  `warnings`, `_asyncio`). Tier tables: the column "rate excluding C-accelerator tests" becomes "N/D with C-accelerator tests
  counted"; the marker "(only through C-accelerator tests)" goes. The per-tier counts table keeps seven columns, the third being
  "meeting it with C-accelerator tests counted". The floor sentence at the top states the rule.
- `roadmap_corrections` item 2 (lines 1926-1947): reworded on `status` and `status_all`; the sentence "holds only if the owner
  decides" becomes the decision.
- `tests/test_phase4_audit.py`: `_recount` (line 1112) re-implements D1 on its own (not by calling `charged_to`);
  `test_pass_rate_counts_the_c_variant_tests_separately_and_the_status_does_not_change` is renamed and now expects `heapq`
  `meets-floor` with `D == 100`, `D_all == 130`; `test_a_c_row_whose_import_fails_keeps_its_import_status` expects `stat`
  `meets-floor`; `test_the_counts_with_c_variants_left_out_are_recomputed_from_the_json_files` reads the new column; the key-set
  assertion at line 1065 loses `below_floor_only_through_c_accel`; the text assertions at lines 1374-1377 follow the new wording.
  New cases: an id whose every CPython-passing test is a C variant is `no-data` for the pure row; `operator` (no `_operator` row)
  keeps its C classes; a `_asyncio`-style row (target equals module) keeps them; `test_hmac` with 28 "requires _hmac" skips
  charges `_hmac`; `module_lines` on canned results prints `MODULE heapq tier A: meets-floor`; with the real corpus (skip without
  it), every class of `Lib/test/test_json/*.py` that the class rule matches derives from `CTest`.
- `README.md`: the paragraph on C-accelerator tests and the `gaps.json` fields. `work/q2_plan.md`: section 6 gets rule 9 (D1's
  condition), section 8 gets answer 9 (owner, 2026-12-12, "where applied: G2-0"), and section 9's "Open owner decision" paragraph
  is replaced by the answer and a pointer to this ticket.
Then `report` is rerun and the new `GAPS.md`/`gaps.json` are committed.
Reference: the simulation of section 0.1. Expected after the rerun: 135 gaps (Windows 68, Linux 67); `heapq`, `bisect`, `stat`,
`_pydecimal` `meets-floor` on both OSes; `_hmac` `below-floor` 0/28 on both; test-id rows Windows `below-floor` 101 and
`meets-floor` 49, Linux 82 and 63; tier A modules at the floor 4/30 on both OSes. A different number is reported, not adjusted.
Acceptance: `tests/test_phase4_audit.py` passes under `.venv315` on Windows and in WSL (`--timeout 600`, overall 1800 s; on Linux
the two corpus-bound tests skip as today); `report --out work/q2/audit` twice gives identical bytes; the numbers above; `git diff
--stat` shows no file under `work/q2/audit/tests-*` or `imports-*`.
Review checklist: no result JSON or TSV changed; a C test is never dropped from every row (for each charged test file, `Dc` of the
pure row equals the evidence `D` of the C row); `no-data` is never read as a pass; the `tests` subcommand and `report` give the
same status for the same files (one function decides); the C rows of proposed modules are still marked `(proposed)`; the old
numbers stay visible as "with C-accelerator tests counted".
Depends on: P1. Parallel: none.

### G2-1. `sys.getwindowsversion` on Windows; the audit's stand-in removed
Tier: **opus** (FFM struct layouts on Windows; a wrong offset ends the JVM). Slot A. Carries section 2.
Owns: new `runtime/pyjvm315/runtime/WindowsVersion.java`; `SysExtras.java` (`install`, line 243: one registration under
`ImportSupport.WINDOWS`, in a lambda); `tools/phase4_audit.py` (remove `SHIM`, lines 118-123, and its use at line 1338);
`tests/test_phase4_audit.py` (line 719); new `tests/conformance/sys_getwindowsversion.py`.
Decisions:
- The value is built with `SysExtras.seq("getwindowsversion", names, 5, values...)`: ten fields, five in the tuple part.
- `major`, `minor`, `build`, `platform`, `service_pack` (`szCSDVersion`), `service_pack_major`, `service_pack_minor`,
  `suite_mask`, `product_type` come from `RtlGetVersion` (ntdll, `OSVERSIONINFOEXW`, 284 bytes, `dwOSVersionInfoSize` set
  first). `RtlGetVersion` is not subject to the application manifest, so `java.exe` reports the real version.
- `platform_version` is the product version of `kernel32.dll`'s version resource (`GetModuleHandleW`, `GetModuleFileNameW`,
  `GetFileVersionInfoSizeW`, `GetFileVersionInfoW`, `VerQueryValueW` with `\`, the `VS_FIXEDFILEINFO` words), a tuple of three
  ints; if any of those calls fails it is `(major, minor, build)`. P2 gives `Python/sysmodule.c`; the implementer follows
  `sys_getwindowsversion_impl` there.
- Absent on Linux (`hasattr(sys, "getwindowsversion")` is False), as in CPython.
- The audit's `SHIM` goes; the runner file is the guard alone on both sides.
Reference (measured, 3.13.18, 3.14.10 and 3.15.2 on this machine, identical): type name `getwindowsversion`, repr
`sys.getwindowsversion(major=10, minor=0, build=26300, platform=2, service_pack='')`, MRO `(sys.getwindowsversion, tuple,
object)`, `len` 5, `n_fields` 10, `n_sequence_fields` 5, `n_unnamed_fields` 0, `w[:2] == (10, 0)`, `w[:3] == (10, 0, 26300)`,
`__match_args__` the five names, `platform_version == (10, 0, 26100)` (it differs from `build`, which is why the file version is
read). Not verified: the values under compatibility mode, and Windows releases other than this one.
The conformance case prints, on Windows, the type name, `len`, the repr, every field, `w[:2]`, `w[:3]`, `tuple(w)`,
`platform.win32_ver()` and `platform.machine()`; on other systems it prints `not windows`. Same machine, so the values equal
CPython's exactly.
Acceptance: the case passes on Windows 315/314/313 and prints `not windows` on Linux; `tests/test_import_runtime.py` and
`tests/test_phase4_audit.py` pass; W-min, K-min; then on Windows `tests --only math,_socket,winreg,_locale,nt` (R12): `test_math`,
`test_socket`, `test_winreg`, `test__locale`, `test_os.test_os` are no longer `test-import-error`; each id's new status and `N/D`
go into the report (D4). `test_os.test_windows` still fails on `mmap` (G2-8) and `test_cmath` on `cmath` (G2-5): expected.
`test_socket` on Windows has 252 CPython-passing tests and was never run on pyJVM there: its timeout is 1800 s and a hang follows
R12.
Review checklist: struct size and offsets checked against the SDK header, not guessed; no `Windows*` class loads on Linux (the
registration is inside `if (ImportSupport.WINDOWS)` and a lambda); the fallback for `platform_version` is taken only on a failed
call and is covered by a unit test of the pure part; the `SHIM` is gone from both files and nothing else defined the function;
`sys` has no new attribute on Linux.
Depends on: G2-0 (same tool file). Parallel: G2-4.

### G2-2. `sys.executable` is empty when pyJVM has no launcher
Tier: **sonnet** (two lines of runtime, the work is checking what else reads the value). Slot A. Carries section 2.
Owns: `ImportSupport.java` (line 454), `SysExtras.java` (lines 263-264, `_base_executable`), new `tests/test_sys_executable.py`,
`JVM_BACKEND.md` (one paragraph).
Decisions:
- `sys.executable` and `sys._base_executable` are the value of the `pyjvm.executable` system property when it is set, else the
  empty string. CPython documents the empty string for "unable to retrieve the real path to its executable", and the stdlib
  handles it (`platform.libc_ver` returns at once; `sysconfig` uses the current directory). Today's value `pyjvm` names a file
  that does not exist, so every reader fails later and less clearly.
- `sys.orig_argv[0]` is unchanged (`SysExtras.java:274`).
- No launcher is written here. A `pyjvm` command that can stand for `sys.executable` (so that tests which spawn the interpreter
  work) belongs to the `_posixsubprocess`/`signal` below-floor batch; it then sets the property.
Reference (measured): on Windows `platform.libc_ver()` is `('', '')` on all three lanes; `platform.py` has the "sys.executable is
not set" early return and `sysconfig/__init__.py` the `if sys.executable:` branch in the 3.13, 3.14 and 3.15 `Lib` trees. On
Linux `platform.libc_ver()` is `('glibc', '2.39')` and does not read the file. Not verified: every other reader of
`sys.executable` in the stdlib (`site.venv` computes `os.path.dirname(os.path.abspath(sys.executable))`, which moves from the
current directory to its parent; the implementer checks whether pyJVM runs that code and reports).
Acceptance: `tests/test_sys_executable.py` (a compiled program per lane prints `repr(sys.executable)`,
`repr(sys._base_executable)`, `platform.libc_ver()`, `sysconfig.get_config_var("BINDIR") is not None`; a second run with
`-Dpyjvm.executable=<an existing file>` prints that path) passes on both OSes, 315/314/313; `tests/conformance/sys_attrs.py`
still passes; W-min, K-min; Windows `tests --only time,_strptime` (R12): `test_time` and `test_strptime` are no longer
`test-import-error`, statuses and `N/D` reported (D4); Linux `tests --only time,_strptime,signal,fcntl`: no id has a lower `N`
than in `GAPS.md` (32/49, 47/50, 24/43, 13/15).
Review checklist: no test passed before only because the string was non-empty (the Linux rerun above is the check);
`work/c1/regrtest_guard.py` and `tools/pyjvm_regrtest.py` do not use `sys.executable` on the pyJVM side; the property still wins
when set; the document says the value is empty and why.
Depends on: G2-1 (slot order; `test_time` also calls `platform` functions that need G2-1 on Windows). Parallel: slot B.

### G2-3. `os.sched_*` on Linux
Tier: **opus** (FFM downcalls and a variable-size CPU set). Slot B. Carries section 2.
Owns: new `runtime/pyjvm315/runtime/PosixSched.java`; `PosixModule.java` (one `PosixSched.install(m)` call beside
`PosixOsSys.install`); new `tests/conformance/os_sched_linux.py`.
Decisions:
- Functions (the Linux set, measured on 3.13 and 3.15): `sched_get_priority_max`, `sched_get_priority_min`,
  `sched_getaffinity`, `sched_getparam`, `sched_getscheduler`, `sched_param`, `sched_rr_get_interval`, `sched_setaffinity`,
  `sched_setparam`, `sched_setscheduler`, `sched_yield`. Constants: `SCHED_OTHER` 0, `SCHED_FIFO` 1, `SCHED_RR` 2,
  `SCHED_BATCH` 3, `SCHED_IDLE` 5, `SCHED_RESET_ON_FORK` 0x40000000; on 3.15 also `SCHED_DEADLINE` 6 and `SCHED_NORMAL` 0. The
  3.14 set is measured by the implementer in WSL before the guard is written (V2).
- `sched_param` is a structseq made with `PosixStructSeq.define("posix", "sched_param", {"sched_priority"})`, constructible
  from Python (`os.sched_param(3)`), repr `posix.sched_param(sched_priority=3)`.
- `sched_getaffinity` starts with a 1024-bit set and doubles it on `EINVAL` up to 65536 bits, then raises the `OSError`; the
  result is a `set` of ints. `sched_setaffinity(pid, iterable)` builds the mask from non-negative ints; argument errors use
  CPython's texts, measured first.
- Errors go through the existing errno-to-exception helper of `PosixModule` (so `ESRCH` is `ProcessLookupError`).
- The `scheduler=` argument of `os.posix_spawn` is not part of this ticket.
Reference (measured in WSL, 3.13.18 and 3.15.2): `os.sched_getscheduler(0) == 0`; `os.sched_getparam(0)` is
`posix.sched_param(sched_priority=0)`; `sched_get_priority_min(0) == sched_get_priority_max(0) == 0`;
`os.sched_rr_get_interval(0) == 0.0`; `len(os.sched_getaffinity(0)) == 32`; `sched_getscheduler(-1)`,
`sched_get_priority_min(9999)` and `sched_setaffinity(0, [])` raise `OSError [Errno 22] Invalid argument`;
`sched_getparam(2147483647)` raises `ProcessLookupError [Errno 3] No such process`; `type(os.sched_param(0)).__mro__` is
`(posix.sched_param, tuple, object)`.
The conformance case (prints `not linux` elsewhere) covers the values above and a set-and-restore of the process's own affinity
and of its own policy with the same values. It never names another pid.
Acceptance: the case passes on Linux 315/314/313 and prints `not linux` on Windows; `tests/test_import_runtime.py` passes on
Windows; K-min, W-min; Linux `tests --only posix` (R12): `test_os.test_posix` is no longer `test-import-error`, status and `N/D`
reported (D4; CPython passes 143 of its tests). If the file then stops on another missing name, the implementer stops and reports
it (V3); only a name of the `sched` family is added without asking.
Review checklist: no `PosixSched` reference outside `PosixModule`; struct and mask sizes are for x86-64 Linux and say so; set
calls in tests touch only pid 0 and restore what they read; an `EINTR` is retried as the other `Posix*` calls do; nothing is added
to `os` on Windows.
Depends on: G2-0. Parallel: slot A.

### G2-4. `_json`
Tier: **sonnet** (a port with a pure-Python twin in `Lib/json` and a test file that runs every case on both). Slot B. Carries
section 2.
Owns: new `runtime/pyjvm315/runtime/JsonModule.java`, `JsonScanner.java`, `JsonEncoder.java`; `ExtensionRegistry.java` and the
golden lists (R11); new `tests/conformance/json_speedups_scan.py`, `json_speedups_encode.py`, `json_speedups_errors.py`.
Decisions:
- Names (measured identical on 3.13, 3.14, 3.15): `encode_basestring`, `encode_basestring_ascii`, `make_encoder` (the type
  `_json.Encoder`), `make_scanner` (the type `_json.Scanner`), `scanstring`.
- Behaviour is that of `Modules/_json.c` (P2) and, where the C file and the twin agree, of `py_scanstring`
  (`Lib/json/decoder.py`), `py_make_scanner` (`Lib/json/scanner.py`) and `_make_iterencode` (`Lib/json/encoder.py`). Where they
  differ (error texts, exception notes, the key memo, `indent` handled by the C encoder from 3.14) the lane's C behaviour wins and
  a conformance case pins it on each lane (D3).
- `Scanner(context)` reads `strict`, `object_hook`, `object_pairs_hook`, `parse_float`, `parse_int`, `parse_constant` from the
  decoder once; the call `scanner(string, idx)` returns `(value, end)` and raises `StopIteration(idx)` where the twin does.
  `parse_float is float` and `parse_int is int` take a direct path; `int` conversion honours `sys.get_int_max_str_digits()`
  with `int()`'s own error.
- `Encoder(markers, default, encoder, indent, key_separator, item_separator, sort_keys, skipkeys, allow_nan)`: the argument
  list of each lane's `json/encoder.py`; the call returns a tuple of string chunks. Circular references are found through
  `markers` when it is a dict; float text is `float.__repr__`'s; `allow_nan=False` raises the lane's `ValueError`.
- Deep nesting raises `RecursionError`: the Java recursion is left to overflow and the runtime's existing
  `StackOverflowError` mapping reports it; no private depth counter.
- `json` itself is untouched (the lane's `Lib/json`).
Reference (measured, 3.13 and 3.15): `_json.scanstring('"a\\n"', 1) == ('a\n', 5)`;
`_json.encode_basestring_ascii('é"')` is `"\u00e9\""` (as text) and `_json.encode_basestring('é"')` keeps `é`. CPython passes 224
tests (Windows) and 226 (Linux) over the 18 `test_json.*` ids; about half are the C classes. Not verified: any behaviour of the C
encoder that the conformance cases do not print.
Acceptance: the three cases pass on 315/314/313 on both OSes; `tests/test_extension_registry.py` passes; W-min, K-min;
`phase4_audit.py imports --lane 315 --only _json,json` (and 314, 313) shows `ok`; `tests --only json,_json` (R12) on both OSes:
no `test_json.*` id is `test-import-error`; after a `report` into the scratch directory the row `_json` (its evidence being the
C classes, D1) is `meets-floor`. `json` is reported per id: `test_json.test_tool` starts `sys.executable -m json.tool` and
cannot pass before a launcher exists, so `json` may stay `below-floor`; that row is not this ticket's to close.
Review checklist: the C classes really ran on the Java module (`json.decoder.c_scanstring is _json.scanstring` printed by a
case); no behaviour was taken from the twin where the lane's C differs; a `default` that raises, a key that is not a string, and
a `markers` of `None` are covered; memory is bounded on the "endless recursion" tests (they end in `RecursionError`, not in a
JVM out-of-memory); the scanner's memo does not grow across calls.
Depends on: G2-0 (`test_json -> _json`). Parallel: slot A.

### G2-5. `cmath`
Tier: **sonnet** (a line-by-line port of one C file with its special-value tables; the test file checks every branch). Slot A.
Carries section 2.
Owns: new `runtime/pyjvm315/runtime/CmathModule.java` (and `CmathTables.java` for the seven-by-seven special-value tables if
the file would exceed the method size); `ExtensionRegistry.java` and the golden lists (R11); new
`tests/conformance/cmath_values.py`, `cmath_special.py`, `cmath_errors.py`.
Decisions:
- Names (measured identical on the three lanes, 30): `acos`, `acosh`, `asin`, `asinh`, `atan`, `atanh`, `cos`, `cosh`, `e`,
  `exp`, `inf`, `infj`, `isclose`, `isfinite`, `isinf`, `isnan`, `log`, `log10`, `nan`, `nanj`, `phase`, `pi`, `polar`, `rect`,
  `sin`, `sinh`, `sqrt`, `tan`, `tanh`, `tau`.
- The port follows `Modules/cmathmodule.c` (P2) function by function: the same formulas, the same thresholds
  (`CM_LARGE_DOUBLE`, `CM_SQRT_LARGE_DOUBLE`, ...), the same special-value tables indexed by the same classification of the real
  and imaginary parts. Real functions come from `StrictMath` or from `MathModule`'s existing correctly-rounded helpers (`hypot`,
  `log1p`, `asinh`, `atan2`, `copysign`), whichever `MathModule` already uses for the same C call; no new approximation.
- Errors: `ValueError("math domain error")`, `OverflowError("math range error")`; argument conversion through the runtime's
  `__complex__`, `__float__`, `__index__` order as CPython's complex converter; `TypeError` texts measured per lane.
- `log(x, base)` divides two complex logs; `isclose` has the keyword-only `rel_tol`, `abs_tol` with `math.isclose`'s checks.
Reference (measured, 3.13 and 3.15): `cmath.sqrt(complex(-0.0, 0.0)) == 0j`; `cmath.sqrt(complex(inf, nan))` is `(inf+nanj)`;
`cmath.acos(2)` is `-1.3169578969248166j`; `cmath.polar(complex(-0.0, -0.0)) == (0.0, -3.141592653589793)`;
`cmath.rect(inf, 0.0)` is `(inf+0j)`; `cmath.log(0j)` and `cmath.log(1, 0)` raise `ValueError: math domain error`;
`cmath.exp(complex(1000, 1))` raises `OverflowError: math range error`; `cmath.sqrt("x")` raises `TypeError: must be real number,
not str`. `test_cmath` reads `Lib/test/mathdata/cmath_testcases.txt`; CPython passes 33 tests on Windows and 32 on Linux.
`cmath_special.py` prints every function on the 49 combinations of the seven special values for both parts.
Acceptance: the three cases pass on 315/314/313 on both OSes; W-min, K-min, methodsize; `tests --only cmath` (R12): `MODULE cmath
tier B: meets-floor` on Windows (at least 32 of 33) and on Linux (at least 31 of 32).
Review checklist: signed zeros and NaN signs are compared as text in the cases, not with `==`; no function was written from a
textbook formula; errno-style results (the C code's `errno = EDOM/ERANGE`) map to the two exceptions exactly where the C does;
the tables are data, not a method over 8000 bytes; `test_cmath` loads on Windows only because G2-1 is in the tree (say so if the
slot's base lacks it).
Depends on: G2-1 (Windows), P2. Parallel: slot B.

### G2-6. `_csv`
Tier: **sonnet** (a port of one C state machine; no JDK equivalent has these semantics). Slot A. Carries section 2.
Owns: new `runtime/pyjvm315/runtime/CsvModule.java`, `CsvReader.java`, `CsvWriter.java`, `CsvDialect.java`;
`ExtensionRegistry.java` and the golden lists (R11); new `tests/conformance/csv_reader.py`, `csv_writer.py`, `csv_dialect.py`,
`csv_errors.py`.
Decisions:
- Names (measured identical on the three lanes, 18): `Dialect`, `Error`, `QUOTE_ALL` 1, `QUOTE_MINIMAL` 0, `QUOTE_NONE` 3,
  `QUOTE_NONNUMERIC` 2, `QUOTE_NOTNULL` 5, `QUOTE_STRINGS` 4, `Reader`, `Writer`, `_dialects`, `field_size_limit`,
  `get_dialect`, `list_dialects`, `reader`, `register_dialect`, `unregister_dialect`, `writer`. No `__version__` on these lanes.
- The reader is the C parser's state machine (`START_RECORD`, `START_FIELD`, `ESCAPED_CHAR`, `IN_FIELD`, `IN_QUOTED_FIELD`,
  `ESCAPE_IN_QUOTED_FIELD`, `QUOTE_IN_QUOTED_FIELD`, `EAT_CRNL`, `AFTER_ESCAPED_CRNL`) ported from `Modules/_csv.c` (P2), state
  for state; the writer is `join_append_data` with the same quoting decisions. `Dialect.__new__` validates in the C order with
  the C texts. `csv.py` (the lane's) is untouched.
- Types: `type(_csv.reader([])).__name__ == "reader"` with `dialect`, `line_num`; the writer type is `writer` with `dialect`,
  `writerow`, `writerows`; `Dialect` attributes `delimiter`, `doublequote`, `escapechar`, `lineterminator`, `quotechar`,
  `quoting`, `skipinitialspace`, `strict`; `Error` derives from `Exception`.
- The dialect registry and the field size limit (default 131072) are per interpreter, held in the module object.
- The reader pulls lines with the runtime's iterator protocol and requires `str` items (the C text for bytes is measured).
Reference: the surfaces above were measured on 3.13 and 3.15. CPython passes 136 `test_csv` tests on both OSes. Not verified:
anything the C file does that is not visible from Python.
Acceptance: the four cases pass on 315/314/313 on both OSes; `imports --only _csv` shows `ok` on three lanes; W-min, K-min;
`tests --only _csv` (R12): `MODULE _csv tier B: meets-floor` on both OSes (at least 130 of 136).
Review checklist: quoting of `None`, numbers and empty strings per quoting constant matches the cases on each lane
(`QUOTE_STRINGS` and `QUOTE_NOTNULL` are 3.12 additions); a field over the size limit raises `Error`, not a Java error; embedded
NUL, lone `\r`, and `strict=True` errors carry the C texts; a reader over an iterator that raises passes the exception through;
no state is static (two readers do not share a parser).
Depends on: G2-0, P2. Parallel: slot B.

### G2-7. `unicodedata`
Tier: **opus** (normalisation with quick checks and composition exclusions, Hangul, the 3.2.0 database, three Unicode
versions, and a table format; subtle and easy to get almost right). Slot B. Carries section 2.
Owns: new `tools/unicodedata_gen.py`; new `runtime/pyjvm315/runtime/ucd/ucd-15.1.0.bin`, `ucd-16.0.0.bin`, `ucd-17.0.0.bin`
(generated, committed, as the 20 `cjk/*.bin` tables are); new `UnicodedataModule.java`, `UnicodeTables.java`,
`UnicodeNormalizer.java`, `UnicodeNames.java`, `UnicodeSegments.java`; `ExtensionRegistry.java` and the golden lists (R11);
`THIRD_PARTY_LICENSES` (the Unicode License v3, for data derived from the Unicode Character Database); new
`tests/conformance/unicodedata_props.py`, `unicodedata_normalize.py`, `unicodedata_names.py`, `unicodedata_315.py`; new
`tests/test_unicodedata_tables.py`.
Decisions:
- **Tables are generated from the lane's own CPython, not from ICU or the JDK** (the roadmap's rule: exact version match). The
  JDK's `Character` data is one fixed version and is not used. `tools/unicodedata_gen.py`, run by each lane interpreter, reads
  that interpreter's `unicodedata` and `unicodedata.ucd_3_2_0` for all 0x110000 code points and writes
  `ucd-<unidata_version>.bin`: category, bidirectional, combining, mirrored, east_asian_width, decomposition, decimal, digit,
  numeric, the name; the same for 3.2.0 as a difference list; on 3.15 also `block`, `grapheme_cluster_break`,
  `indic_conjunct_break`, `extended_pictographic`, `isxidstart`, `isxidcontinue`. Composition pairs are the two-character
  canonical decompositions, minus the exclusions, which the generator finds by asking the host (`normalize("NFC",
  normalize("NFD", c)) != c`). Aliases and named sequences come from P3's files and each entry is checked against the host's
  `unicodedata.lookup` before it is written (the method of `tools/gen_unicode_aliases.py`); without P3's files the generator
  refuses to run.
- Format: one file per Unicode version, sections compressed with zlib (`java.util.zip.Inflater` reads them), a two-level index
  per property, names stored once with range rules for names of the form `<PREFIX>-<HEX>` (found by the generator from the data,
  not listed by hand) and for Hangul syllables. The generator is deterministic (same bytes on rerun) and
  `tests/test_unicodedata_tables.py` fails when a committed file differs from what the lane's generator writes.
- All three files ship in every build; the module loads the one whose version the lane needs (3.13: 15.1.0, 3.14: 16.0.0, 3.15:
  17.0.0, measured). Loading is lazy: nothing is read at start-up, the names section only on the first `name` or `lookup`.
- Names (measured): on 3.13 and 3.14 `UCD`, `_ucnhash_CAPI`, `bidirectional`, `category`, `combining`, `decimal`,
  `decomposition`, `digit`, `east_asian_width`, `is_normalized`, `lookup`, `mirrored`, `name`, `normalize`, `numeric`,
  `ucd_3_2_0`, `unidata_version`; 3.15 adds `block`, `extended_pictographic`, `grapheme_cluster_break`,
  `indic_conjunct_break`, `isxidcontinue`, `isxidstart`, `iter_graphemes`. `_ucnhash_CAPI` is a capsule in CPython; pyJVM does
  not provide it (no C API): the attribute is absent and the document says so.
- `ucd_3_2_0` is an instance of `UCD` with `unidata_version == "3.2.0"` and the 14 methods measured on it.
- `str` methods and the compiler's `\N{...}` handling are not changed by this ticket.
Reference (measured, 3.15 unless said): `name("\u4e00")` is `CJK UNIFIED IDEOGRAPH-4E00`; `name("\uac00")` is `HANGUL SYLLABLE
GA`; `lookup` accepts the named sequence `LATIN SMALL LETTER A WITH MACRON AND GRAVE`; `normalize("NFKD", "\ufb01") == "fi"`;
`is_normalized("NFC", "e\u0301")` is False; `decomposition("\u00e9") == "0065 0301"`; `numeric("\u00bd") == 0.5`;
`east_asian_width("\u3000") == "F"`; `name("\x00")` raises `ValueError: no such name`; `lookup("nope")` raises `KeyError:
"undefined character name 'nope'"`; `normalize("XX", "a")` raises `ValueError: invalid normalization form`; `digit("a")` raises
`ValueError: not a digit`; `category("ab")` raises `TypeError: category(): argument must be a unicode character, not a string of
length 2`. Named code points: 143668, 148853, 159801. CPython passes 66 `test_unicodedata` tests on both OSes (the
normalisation-file test needs the `network` resource and is skipped on both sides). Not verified: `iter_graphemes`' rules beyond
what its tests and the case print; the 3.13 and 3.14 error texts (measured by the implementer, D3).
`tests/test_unicodedata_tables.py`: per lane, a compiled program prints a SHA-256 over all code points of each property function
(current and 3.2.0) and of the four normal forms of every code point; the host interpreter computes the same; `--timeout 900`.
Acceptance: the cases and the table test pass on 315/314/313 on both OSes; `imports --only unicodedata` is `ok` on three lanes;
W-min, K-min, methodsize; `tests --only unicodedata` (R12): `MODULE unicodedata tier B: meets-floor` on both OSes (at least 63 of
66); `tests --only _codecs`: `test_codeccallbacks` is no longer `test-import-error` (status reported, D4). Start-up of
`print('hi')` (10 runs, median) is within 2 ms of the base.
Review checklist: the three `.bin` files are the generator's output byte for byte (the test above); no table was typed by hand;
the 3.2.0 view differs from the current one exactly where the host's does (the checksum covers it); a lane never reads another
lane's file; composition exclusions were derived, not assumed; nothing is inflated at start-up; the total size of the three
files is in the HANDOFF note; the license entry names the Unicode License v3 and that the tables are derived data.
Depends on: G2-0, P3. Parallel: slot A.

### G2-8. `mmap`
Tier: **opus** (FFM on two operating systems, raw memory, buffer exports and their lifetime). Slot B. Carries section 2.
Owns: new `runtime/pyjvm315/runtime/MmapModule.java` (the type, OS-neutral), `MmapOs.java` (a package-private interface),
`PosixMmap.java`, `WindowsMmap.java`; `ExtensionRegistry.java` and the golden lists (R11); new
`tests/conformance/mmap_anonymous.py`, `mmap_file.py`, `mmap_errors.py`, `mmap_posix.py` (prints `not posix` on Windows),
`mmap_windows.py` (prints `not windows` elsewhere).
Decisions:
- The mapping is made with the OS calls through FFM, not with `FileChannel.map`: the module needs a mapping of an existing file
  descriptor, `resize`, `flush(offset, size)`, `madvise`, anonymous maps, copy-on-write and Windows tag names, and the JDK call
  offers none of these. POSIX: `mmap`, `munmap`, `msync`, `mremap`, `madvise`, `fstat`, `ftruncate`, `dup`, `close`. Windows:
  `CreateFileMappingW`, `MapViewOfFile`, `UnmapViewOfFile`, `FlushViewOfFile`, `DuplicateHandle`, `GetFileSizeEx`,
  `SetFilePointerEx`, `SetEndOfFile`, `CloseHandle`, the handle of an fd from the runtime's own fd table (the lookup
  `WindowsNtModule` uses for `os.fstat`). The memory is a `MemorySegment` reinterpreted to the mapped length; every read and
  write goes through it with explicit bounds checks done in Java first.
- `MmapModule` holds an `MmapOs` chosen once, inside a lambda under `ImportSupport.WINDOWS` (R4).
- Semantics follow `Modules/mmapmodule.c` (P2): the constructor's two signatures (POSIX `mmap(fileno, length, flags, prot,
  access, offset, *, trackfd)`, Windows `mmap(fileno, length, tagname, access, offset)`), `length == 0` meaning the file's size,
  the offset being a multiple of `ALLOCATIONGRANULARITY`, the duplicated descriptor (and `trackfd=False`, 3.13 and later),
  `ValueError("mmap closed or invalid")` after `close`, `BufferError` when closing or resizing with exports alive, `TypeError`
  on a write to a read-only map.
- Methods (measured): `close`, `closed`, `find`, `flush`, `move`, `read`, `read_byte`, `readline`, `resize`, `rfind`, `seek`,
  `seekable`, `size`, `tell`, `write`, `write_byte`; `madvise` on Linux only; `set_name` on 3.15 only (both OSes list it;
  measured). Plus the sequence and buffer protocols (index, slice with step, slice assignment, `len`, `memoryview(m)`, context
  manager). Buffer exports use the runtime's existing export accounting (the one behind `PyByteArray`'s "Existing exports of
  data" error); the map cannot be unmapped while an export is alive.
- Constants (measured): Windows `ACCESS_COPY` 3, `ACCESS_DEFAULT` 0, `ACCESS_READ` 1, `ACCESS_WRITE` 2,
  `ALLOCATIONGRANULARITY` 65536, `PAGESIZE` 4096, and no `MAP_*`/`PROT_*`. Linux: `ALLOCATIONGRANULARITY` 4096 and the 28
  `MADV_*`/`MAP_*`/`PROT_*` names of the 3.13 measurement (values for x86-64, written from the measurement); 3.15 adds `MS_ASYNC`
  1, `MS_INVALIDATE` 2, `MS_SYNC` 4. `PAGESIZE` and the granularity are read from the OS, not written as constants. `mmap.error
  is OSError`.
- A truncated file under a live mapping faults in native code. On Linux that ends the JVM, as it ends CPython; no handler is
  installed. The document says so.
Reference: surfaces and constants measured on Windows (3.13, 3.15) and Linux (3.13, 3.15). CPython passes 45 `test_mmap` tests
on Windows and 48 on Linux; the four `LargeMmapTests` on Linux map sparse files of several GB (address space, not memory).
Not verified: the 3.14 surface on Linux (V2); Windows named mappings shared between two maps in one process beyond what the
tests do.
Acceptance: the five cases pass on 315/314/313 on both OSes; `tests/test_import_runtime.py` (Windows) and the class-load check
(Linux) pass; `imports --only mmap` is `ok` on three lanes; W-min, K-min, methodsize; `tests --only mmap` (R12): `MODULE mmap tier
D: meets-floor` on Windows (at least 43 of 45) and Linux (at least 46 of 48); Windows `tests --only nt`: `test_os.test_windows`
is no longer `test-import-error` (D4). No `hs_err` file appears in any run; one is a finding and is kept.
Review checklist: every native access is bounds-checked in Java before the segment is touched (a wrong index must be
`IndexError`/`ValueError`, never a fault); `close` is idempotent and unmaps exactly once; the duplicated fd or handle is closed
on every path, the failure paths of the constructor included; no use after unmap is possible through a `memoryview` taken
earlier; `resize` on Linux with `mremap` updates the segment and the size together; tests map only files they create in their
own temporary directory, and nothing over 64 MB is actually written; no `Posix*` class on Windows, no `Windows*` on Linux.
Depends on: G2-0, P2. Parallel: slot A.

### G2-9. `_hashlib` with HMAC, PBKDF2 and scrypt
Tier: **sonnet** (thin types over the JDK's and the project's existing digests; two short, fully specified key-derivation
loops with published vectors). Slot A. Carries section 2.
Owns: new `runtime/pyjvm315/runtime/HashlibModule.java`, `HashlibHmac.java`, `HashlibKdf.java`; `HashModule.java` and
`Hash3Module.java` only to expose their digest engines to the new classes (no behaviour change); `ExtensionRegistry.java` and
the golden lists (R11); new `tests/conformance/hashlib_openssl_names.py`, `hashlib_hmac.py`, `hashlib_kdf.py`,
`hashlib_errors.py`.
Decisions:
- Names (measured): `HASH`, `HASHXOF`, `HMAC`, `UnsupportedDigestmodError` (a `ValueError`), `_constructors`,
  `compare_digest`, `get_fips_mode` (returns 0), `hmac_digest`, `hmac_new`, `new`, `openssl_md_meth_names`, the twelve
  `openssl_<name>` constructors (`md5`, `sha1`, `sha224`, `sha256`, `sha384`, `sha512`, `sha3_224`, `sha3_256`, `sha3_384`,
  `sha3_512`, `shake_128`, `shake_256`), `pbkdf2_hmac`, `scrypt`; `_GIL_MINSIZE` on 3.14 and later.
- Algorithms: `md5`, `sha1`, `sha224`, `sha256`, `sha384`, `sha512`, `sha512_224`, `sha512_256` (JDK `MessageDigest`),
  `sha3_*`, `shake_*`, `blake2b`, `blake2s` (the project's `Keccak` and `Blake2`). `openssl_md_meth_names` is exactly that set.
  CPython's OpenSSL also lists `md5-sha1`, `ripemd160` and `sm3`; the JDK has none of them and they are left out: asking for one
  raises `UnsupportedDigestmodError`. So `hashlib.algorithms_available` is smaller than CPython's by those three; documented.
- `HASH` objects: `name`, `digest_size`, `block_size`, `update`, `digest`, `hexdigest`, `copy`; the repr is `<sha256
  _hashlib.HASH object @ 0x...>`; `HASHXOF.digest(length)`. Neither type can be instantiated from Python or subclassed.
  `usedforsecurity` is accepted and ignored.
- HMAC is `javax.crypto.Mac` for the JDK digests and RFC 2104 over the project's engines for `blake2*`; `hmac_new(key, msg,
  digestmod)`, `hmac_digest(key, msg, digest)`, `HMAC` objects with the seven members measured. `compare_digest` is
  `OperatorModule`'s existing constant-time function.
- **PBKDF2 and scrypt are written in-house**: PBKDF2 (RFC 8018) as the loop over the HMAC above; the JDK's own PBKDF2 takes a
  `char[]` password and cannot take arbitrary bytes. scrypt (RFC 7914: Salsa20/8, BlockMix, ROMix over PBKDF2-HMAC-SHA256) in
  about 150 lines; the JDK has none. The roadmap's rule would vendor "crypto beyond simple digests"; these two are deterministic
  compositions of primitives that stay the JDK's, pinned by the RFC vectors in `test_hashlib`. Confirmed by the owner (section 8,
  answer 7): in-house, over the JDK's primitives; no library is vendored for this ticket.
- scrypt checks `n`, `r`, `p`, `maxmem` and `dklen` before allocating: the memory it would need (`128 * r * (n + p + 2)` bytes)
  is compared with `maxmem` (default 32 MiB, as OpenSSL's) and with a hard cap of 1 GiB first, and refused with the lane's
  `ValueError`.
- `hashlib.py` and `hmac.py` are the lane's files. With `_hashlib` present they route `md5` and the SHA family through it.
Reference (measured): the name lists above on 3.13, 3.14, 3.15 (Windows) and 3.13, 3.15 (Linux);
`pbkdf2_hmac("sha256", b"password", b"salt", 1).hex()` starts `120fb6cffcf8b32c`; `scrypt(b"", salt=b"", n=16, r=1, p=1,
dklen=8).hex() == "77d6576238657b20"`. Lane-dependent texts: `scrypt(n=3)` is `ValueError: n must be a power of 2.` on 3.13 and
`... power of 2` on 3.15; an invalid `r` is `Invalid parameter combination for n, r, p, maxmem.` on 3.13 and `invalid parameter
combination for n, r, p, and maxmem` on 3.15; `new("nope")` is `UnsupportedDigestmodError: [digital envelope routines]
unsupported` on 3.13 and `... unsupported hash algorithm nope` on 3.15; `pbkdf2_hmac(..., 0)` is `ValueError: iteration value
must be greater than 0.` on both. The 3.14 texts are measured by the implementer. Today `test_hashlib` is 65/73 and `test_hmac`
62/143 on both OSes; of the 81 failing `test_hmac` tests, 28 skip with "requires _hashlib", 28 with "requires _hmac" (charged to
`_hmac` by D1), about 20 with "missing openssl hash algorithm ...", and 5 have no result. Its floor count after D1 is 115.
Acceptance: the four cases pass on 315/314/313 on both OSes; `imports --only hashlib` is `ok` for every name of the row
(`_hashlib` included) on three lanes; W-min, K-min; `tests --only hashlib` (R12): `MODULE hashlib tier B: meets-floor` on both
OSes, that is `test_hashlib` at least 95% of its floor count (73 today: at least 70) and `test_hmac` at least 95% of its floor
count after D1 (115 today: at least 110).
Review checklist: no test of `test_hashlib` allocates past the cap (read the scrypt vectors the file uses before running it);
`hashlib.md5 is` the OpenSSL-named constructor only where CPython's is (print `hashlib.md5.__name__` per lane in a case); a
`HASH` copy is independent of its source; HMAC with a key longer than the block is hashed first; the three missing algorithm
names raise the documented error, not `KeyError`; `usedforsecurity=False` does not select another implementation; key material is
not logged or kept in a static field.
Depends on: G2-0 (D1's `_hmac` entry). Parallel: slot B.

### G2-10. `_bz2`
Tier: **opus** (a pull-style decoder driven as a push API across a thread hand-off: concurrency, and exact end-of-stream
accounting). Slot B. Carries section 2. Approved by the owner (section 8, answer 1): shaded source of Apache Commons Compress,
bzip2 package only.
Library: **Apache Commons Compress**, the `org.apache.commons.compress.compressors.bzip2` package only
(`BZip2CompressorInputStream`, `BZip2CompressorOutputStream`, `BlockSort`, `CRC`, `Rand`, `BZip2Constants`, plus the bit reader
it uses). From memory (V4): version 1.27.1, Apache License 2.0, about 150 KB of source for that package; the whole jar is about
1.1 MB and pulls `commons-io` and `commons-lang3`, which are not taken. **Step 1 is D5's verification**: latest release version,
license, source size of the files taken, download URL, SHA-256 of the archive; these replace the figures above and go into
`THIRD_PARTY_LICENSES` and `VERSION`. References from the bzip2 package to classes that are not taken are cut as D5 allows and
listed in `PATCHES`; step 1 lists them before any is made, and if one cannot be cut without touching codec logic the ticket stops.
Owns: new `tools/vendor_java.py`; `runtime/pyjvm315/vendor/bzip2/**` with `VERSION` and `PATCHES`;
new `runtime/pyjvm315/runtime/Bz2Module.java`, `CodecPump.java`; `ExtensionRegistry.java` and the golden lists (R11);
`THIRD_PARTY_LICENSES`; new `tests/conformance/bz2_roundtrip.py`, `bz2_incremental.py`, `bz2_errors.py`; new
`tests/test_codec_pump.py`.
Decisions (D5 applies):
- Names (measured identical on the three lanes): `BZ2Compressor` (`compress`, `flush`), `BZ2Decompressor` (`decompress`,
  `eof`, `needs_input`, `unused_data`). `bz2.py` is the lane's.
- `BZ2Compressor(compresslevel)` writes through `BZip2CompressorOutputStream` into a byte buffer; `compress` returns what the
  stream has emitted so far, `flush` finishes the stream; a second `flush` or a `compress` after it raises the lane's
  `ValueError`. Output need not equal libbzip2's byte for byte; the cases compare the decompressed text and the CRC behaviour.
- `BZ2Decompressor.decompress(data, max_length=-1)` is a push API over a pull decoder. `CodecPump` runs the decoder on one
  virtual thread per decompressor, reading from an in-memory input that blocks when it is empty. `decompress` hands over the
  bytes and waits until the decoder (a) blocks for input with none left: `needs_input` is True; (b) has produced `max_length`
  bytes: the rest stays buffered and `needs_input` is False; or (c) reaches the end of the stream: `eof` is True and
  `unused_data` is every byte the decoder did not consume. A decoder error is carried across and raised as the lane's `OSError`
  ("Invalid data stream"); a call after `eof` raises `EOFError("End of stream already reached")`.
- The pump thread is stopped (interrupted and joined, at most 30 s) when the decompressor is collected (a `Cleaner`), when the
  stream ends, and when the decoder fails. No pump thread outlives its object.
- One lock per object makes `compress`/`decompress` calls from two Python threads serial, as CPython's per-object lock does.
Reference: the surfaces measured; CPython passes 101 `test_bz2` tests on both OSes. Not verified (V4): that the library's
decoder reads no byte past the end-of-stream marker. If it reads ahead, `unused_data` is wrong; the library is not edited to fix
that (D5): the ticket stops and reports, with the over-read measured. Also not verified (V6): that no method of the package is
over 8000 bytes; if one is, the ticket stops and reports.
Acceptance: step 1's five facts are in the report and in `THIRD_PARTY_LICENSES` with the hash, and `tools/vendor_java.py` run
again on the archive reproduces the committed tree byte for byte; `tests/test_codec_pump.py` (the three wait conditions, an error in the decoder, 200 decompressors created and
dropped leaving no live pump thread, a `max_length` of 1 over a 1 MB stream) passes three times alone on both OSes; the cases
pass on 315/314/313; `imports --only _bz2` is `ok` (both names) on three lanes; `tests/test_licenses.py` passes; W-min, K-min,
methodsize; `tests --only _bz2` (R12): `MODULE _bz2 tier B: meets-floor` on both OSes (at least 96 of 101).
Review checklist: no jar and no class file committed; every vendored file keeps its header and is listed in `VERSION`; the
package rename is the script's output, not hand edits; version, license, URL and hash in `THIRD_PARTY_LICENSES` are the verified
ones, not this plan's remembered figures; `PATCHES` holds only reference cuts, none in codec logic; only bzip2-package files
were taken; the downloaded archive is not in the repository; no deadlock when the caller abandons a half-read stream; no thread leak
(the count test); `unused_data` is exact for a stream followed by junk and for two concatenated streams; the decoder's
exceptions are never swallowed in the pump; memory is bounded by the caller's `max_length` plus one block.
Depends on: G2-0. Parallel: slot A.

### G2-11. `_lzma`
Tier: **opus** (the same hand-off as G2-10, plus filter chains, container formats and memory limits). Slot B. Carries section 2.
Approved by the owner (section 8, answer 1): shaded source of XZ for Java.
Library: **XZ for Java** (`org.tukaani.xz`, by the author of liblzma). From memory (V4): version 1.10, license 0BSD (1.9 and
earlier are public domain), no dependencies, about 120 source files and about 0.6 MB of source. **Step 1 is D5's
verification**: latest release version, license, source size, download URL, SHA-256 of the archive; these replace the figures
above and go into `THIRD_PARTY_LICENSES` and `VERSION`. No file of the library is edited beyond the package rename; a method
over 8000 bytes stops the ticket (D5, V6).
Owns: `runtime/pyjvm315/vendor/xz/**` with `VERSION` and `PATCHES` (through `tools/vendor_java.py`); new
`runtime/pyjvm315/runtime/LzmaModule.java`, `LzmaFilters.java`; `ExtensionRegistry.java` and the golden lists (R11);
`THIRD_PARTY_LICENSES`; new `tests/conformance/lzma_roundtrip.py`, `lzma_formats.py`, `lzma_filters.py`, `lzma_errors.py`.
Decisions (D5 applies):
- Names (measured identical on the three lanes, 34): the `CHECK_*`, `FILTER_*`, `FORMAT_*`, `MF_*`, `MODE_*`, `PRESET_*`
  constants, `LZMACompressor` (`compress`, `flush`), `LZMADecompressor` (`check`, `decompress`, `eof`, `needs_input`,
  `unused_data`), `LZMAError` (an `Exception`), `_decode_filter_properties`, `_encode_filter_properties`,
  `is_check_supported`. `lzma.py` is the lane's. Constant values are measured on the lane interpreter and written from that.
- Formats: `FORMAT_XZ` (`XZOutputStream`, `SingleXZInputStream`), `FORMAT_ALONE` (`LZMAOutputStream`, `LZMAInputStream`),
  `FORMAT_RAW` (the library's raw LZMA2 and LZMA1 coders with the filter chain), `FORMAT_AUTO` (the first bytes decide, as
  liblzma does). Filters: LZMA1, LZMA2, Delta and the BCJ filters the library has; a filter specification is a Python dict with
  CPython's keys (`id`, `preset`, `dict_size`, `lc`, `lp`, `pb`, `mode`, `nice_len`, `mf`, `depth`, `dist`, `start_offset`),
  validated with the lane's texts. Checks: none, CRC32, CRC64, SHA256; `is_check_supported` answers for those four.
- The decompressor uses G2-10's `CodecPump` unchanged. `memlimit` is compared with the library's own memory estimate before the
  decoder is built and raises `LZMAError("Memory usage limit exceeded")`.
- Compressed output need not equal liblzma's bytes; the cases decompress it with the host's `lzma` in the differential run
  (print the SHA-256 of the round trip, not of the compressed bytes).
Reference: the surfaces measured; CPython passes 120 `test_lzma` tests on both OSes. Not verified (V4): which of CPython's
filter options the library cannot express (each one found is reported with its test; it is not papered over).
Acceptance: step 1's five facts are in the report and in `THIRD_PARTY_LICENSES` with the hash, and `tools/vendor_java.py` run
again reproduces the committed tree; the cases pass on 315/314/313 on both OSes; `imports --only _lzma` is `ok` (both names) on
three lanes;
`tests/test_licenses.py`; W-min, K-min, methodsize; `tests --only _lzma` (R12): `MODULE _lzma tier B: meets-floor` on both OSes
(at least 114 of 120).
Review checklist: as G2-10's, and: `FORMAT_AUTO` never guesses on fewer bytes than it needs (it waits for input);
`unused_data` after an `.xz` stream with stream padding matches CPython; `check` is `CHECK_UNKNOWN` until the header is read;
presets with `PRESET_EXTREME` are tested with small inputs only (no large dictionary is allocated in a test: R8).
Depends on: G2-10 (`CodecPump`, `tools/vendor_java.py`). Parallel: slot A.

### G2-12. Tier E messages
Tier: **sonnet** (one small hook and a table; the care is in not changing any other import). Slot A. Carries section 2.
Owns: new `runtime/pyjvm315/runtime/UnsupportedModules.java`; `ImportSupport.java` (one call after `ExtFinder.install(sys)`,
line 334); new `tests/test_tier_e_messages.py`; `JVM_BACKEND.md` (the list with its reasons).
Decisions:
- The error keeps CPython's type and `name` (owner answer 4) and is the **same exception object** importlib raised: only its
  message changes, to `No module named '<m>' (not supported on pyJVM: <reason>)`. After the change `e.args == (text,)`, `e.msg ==
  text`, `str(e) == text`, `e.name == '<m>'`, `e.path is None`.
- Where: `UnsupportedModules.install(boot)` replaces the module global `_find_and_load` of `_frozen_importlib` (the `boot`
  module of `ImportSupport`'s bootstrap) with a Java function that calls the original and, when it raises an exception whose
  type is exactly `ModuleNotFoundError`, whose `name` is in the table and whose message is exactly `No module named '<name>'`,
  rewrites the message and re-raises. Everything else passes through untouched. `import x`, `from x import y`, `__import__` and
  `importlib.import_module` all reach `_find_and_load` (V5: the test below proves it per lane).
- Not a meta-path finder: a finder that raises would make `importlib.util.find_spec("readline")` raise instead of returning
  `None`, and a finder that returns a spec would make the module look present. With the hook, `find_spec` still returns `None`
  and a module of that name on `sys.path` still imports.
- The table, in `UnsupportedModules` (name -> reason):
  - `_testinternalcapi`: `it exposes internals of the C interpreter that pyJVM does not have`
  - `_tkinter`: `pyJVM has no Tcl/Tk binding` (`import tkinter` raises for `_tkinter`, as today and as in CPython)
  - `readline`: `no line-editing library is bound yet; planned over JLine`
  - `_testcapi`: `the C API test module; C extensions are track C of the native-extensions plan`
  - Those four are the confirmed tier E names and the whole table. The five proposed names (`_tracemalloc`, `_interpreters`,
    `_remote_debugging`, `_dbm`, `_gdbm`) are **not** in it: their tier is unconfirmed (section 8, answer 5) and they stay
    `tier-e-generic` gaps. Adding one later is one table line.
- No reason contains `cpython`, `CPython`, `implementation detail` or `refcount`: those are the audit's implementation-detail
  markers, and a skip text built from the message (`import_helper.import_module` raises `SkipTest(str(error))`) would then leave
  the denominator and change rates. Such skips stay in the denominator: today's rule, kept (section 8, answer 10).
- `os.fork` and `os.forkpty` stay absent (already `tier-e-ok`).
Reference (measured, 3.13, 3.14, 3.15): `ModuleNotFoundError("No module named 'x'", name="x")` has `args == ("No module named
'x'",)`, `msg == "No module named 'x'"`, `name == 'x'`, `path is None`, and `str()` equal to the message.
`tests/test_tier_e_messages.py` (compiled programs, each lane): for every table name, the four import forms raise
`ModuleNotFoundError` with the fields above; `except ImportError` still catches it; `importlib.util.find_spec(name) is None`; a
module of that name placed on `sys.path` imports normally; `import nosuchmodule_xyz` keeps the plain text; `import
readline.sub` raises for `readline` with the reason; no reason holds a marker (read from the Java source); the table equals the
tier E import names of `tools/phase4_modules.json` that are not proposed.
Acceptance: the pytest passes three times alone on both OSes, 315/314/313; W-min, K-min; `phase4_audit.py imports --lane 315
--only _testinternalcapi,tkinter,readline,_testcapi` (and 314, 313) on both OSes: `tier-e-ok` for each; start-up of
`print('hi')` (10 runs, median) within 2 ms of the base; the Windows and Linux conformance suites on 315 show no new failure
(the hook is on every import path).
Review checklist: the hook matches type, name and exact text, so a module that fails for another reason, or a different missing
module imported from inside a tier E package, is untouched; the traceback of an ordinary failed import is unchanged (compare the
frame list of `import nosuchmodule_xyz` before and after on each lane); an exception raised by the original function is never
replaced by one from the hook; `importlib.reload`, `sys.modules` hits and circular imports behave as before (the conformance
suite is the check); the roadmap's exit-gate wording is not edited here (G2-R).
Depends on: G2-0. Parallel: slot B.

### G2-R. Reruns, `report`, documents, full gates, pull request
Tier: **sonnet** for the documents and for judging the reruns; a Haiku agent runs the fixed commands; the lead opens the pull
request. Carries section 2.
Do, on the branch head with every ticket merged:
1. For each module a ticket closed or moved, on both OSes, 3.15 lane, into the scratch directory first:
   `phase4_audit.py tests --only <module> --redo`. Modules: `heapq`, `bisect`, `stat`, `_pydecimal` are **not** rerun (only the
   rule changed); `cmath`, `_csv`, `unicodedata`, `mmap`, `hashlib`, `_json`, `json`, `_bz2`, `_lzma`;
   Windows `math`, `_socket`, `winreg`, `_locale`, `nt`, `time`, `_strptime`; Linux `posix`; `_codecs` on both. One module at a
   time per OS (never two full suites on one checkout); the budget is 6 hours per OS and what is not run is listed.
2. `phase4_audit.py imports --only <the same modules plus the tier E names>` for lanes 315, 314, 313 on both OSes.
3. Copy the new result files and the changed TSV rows into `work/q2/audit/` (README's procedure), run `report --out
   work/q2/audit` twice (identical bytes), commit `GAPS.md`, `gaps.json`, the result files, the TSV files and `deselect.txt`
   (a new hang line only with its reason and the id's final status).
4. Documents: `STDLIB_STATUS.md` regenerated with `tools/stdlib_status.py` (modules changed status); `ROADMAP.md`: the Phase 4
   exit gate's tier E sentence in the words of owner answer 4 (correction 9 of `GAPS.md`), and tier-table additions only for
   tiers the owner has confirmed by then; `work/queue.md` (G2 marked with the date and the pull request); `work/q2_plan.md`
   section 9 (one row per G2 ticket); this file's status table; `JVM_BACKEND.md` checked against what landed.
5. Full gates on both OSes under the exclusive lock, as G1's F1: methodsize, the whole pytest suite (`--timeout 600`, overall
   limit 2 hours per OS), conformance 315/314/313 with `compare.py`, the 3000-case probe, W-min and K-min, the strict lane on
   Linux, benchmarks against main `1345556` (ABBA, 3 runs per side), start-up of `print('hi')`.
Acceptance: every gap this plan says G2 closes is absent from `gaps.json`, or is listed in the HANDOFF note with its rate and
the reason it stayed; `tests/test_phase4_audit.py` passes on both OSes with the committed files; the gate totals and every
failure are named in the HANDOFF note, each failure either in the Linux baseline (R13) or explained; what was not run is listed
(`linux-aarch64`, `macos-aarch64`, CI).
Review checklist: no result file was edited by hand; CPython and pyJVM used the same deselections; no status in a document is
better than the `MODULE` line behind it; a module that moved class but did not close is described as that; the pull request text
lists the owner questions still open.
Depends on: all. Parallel: none.

## 5. Status

| Ticket | Tier | State | Result |
| --- | --- | --- | --- |
| P1-P4 | lead | P1, P2, P4 done; P3 waits for the owner | CPython checkouts widened to Lib, Modules, Python, Objects, Include (5b28ebd109) |
| G2-0 | sonnet | done 2026-12-12 (5dda21d) | 135 gaps; heapq, bisect, stat, _pydecimal meet the floor; _hmac new row 0/28 |
| G2-1 | opus | done 2026-12-13 | five test files import (test_socket times out; test_os.test_windows waits for mmap); SHIM removed; sys structseq values made read-only and CPython-like (shared SysExtras.seq); 2 review rounds |
| G2-2 | sonnet | done 2026-12-13 | test_time, test_strptime import on Windows; spawn of sys.executable raises CPython's errors; 1 review round |
| G2-3 | opus | done 2026-12-13 | test_posix imports (56/143); 7 sched tests pass; SCHED_DEADLINE/NORMAL from 3.14 (measured); install in PosixFiles under IoFd.KERNEL; 1 review round |
| G2-4 | sonnet | done 2026-12-12 (d2eb0f4) | _json meets the floor 88/90; per-lane fixed depth limits (CPython Windows values); 1 review round |
| G2-5 | sonnet | done 2026-12-13 | cmath meets the floor on both OSes (32 of 33); cmath_testcases.txt clean; NativeTypes.fullTypeName (3.15 %T) shared with ExtConvert; 2 review rounds |
| G2-6 | sonnet | done 2026-12-13 | _csv meets the floor on both OSes (test_csv 134/140 vs CPython 136); module state carried in a __new__ closure (no core field); 2 review rounds |
| G2-7 | opus | done 2026-12-13 | below the floor on both OSes: test_unicodedata 61 of 65 (62 needed; cpython_only skip excluded); the 4 misses are outside the ticket (str methods on JDK data, sys.executable '', a function-local class instance never collected); lead decision to commit below floor with cause recorded. Tables 674 KB committed. Fixed the decode error-handler hang it exposed (exc.object re-read in 7 decoders; final=True consumed count). `_codecs` audit now completes (7 of 10 ids meet floor); 2 review rounds plus a final recheck |
| G2-8 | opus | done 2026-12-13 | test_mmap below-floor on runtime gaps only (Linux 45/48); test_os.test_windows imports; re accepts buffer exporters; Windows os.stat(fd); 2 review rounds |
| G2-9 | sonnet | done 2026-12-13 | hashlib meets the floor on both OSes (test_hashlib, test_hmac); HMAC is RFC 2104 over the shared digest engines (javax.crypto.Mac rejects empty keys); HASH/HASHXOF subclassable as in CPython; md5-sha1/ripemd160/sm3 unsupported; scrypt refuses more than 1 GiB; 1 review round |
| G2-10 | opus | done 2026-12-13 | _bz2 meets the floor on both OSes (100 of 101; the miss is an io gap); Commons Compress 1.28.0 (59 MB source archive, owner-approved download, SHA-512 checked); PATCHES carries libbzip2-style early checks in the decoder (owner exception to D5, answer 13); CodecPump and tools/vendor_java.py ready for G2-11; core fixes in PyClass.lookupProperty and PyRuntime.superAttribute; 1 review round plus a recheck |
| G2-11 | opus | done 2026-12-13 | _lzma meets the floor on both OSes (116 of 120); XZ for Java 1.13 (xz-java-1.13.zip, 181691 B, SHA-256 05e22101...5f17, 0BSD), 98 files, no patches; CodecPump unchanged; output decompresses with CPython on all presets; 1 review round plus a recheck |
| G2-12 | sonnet | done 2026-12-13 | tier-e-ok for the 4 confirmed names on both OSes, 3 lanes; hook on _find_and_load rewrites the message in place (same exception object); 3.15 also gets a native _missing_stdlib_info so traceback keeps the reason (lead decision); no measurable import cost; full 315 suites: Windows 527/0/3, Linux 524/3/3 (R13 baseline); 1 review round |
| G2-R | sonnet | done 2026-12-14 | 115 gaps (was 135); six modules and the four tier E names closed; `report` identical twice; STDLIB_STATUS regenerated; gates both OSes green except the R13 baseline failures; 3 stale tests fixed; note in HANDOFF.md |

### Gaps found during G2 tickets (for G2-R to log in GAPS.md)

- `bytes.startswith(tuple)` raises "a bytes-like object is required" (blocks test_json.test_unicode.test_bytes_decode).
- `str.count` with a huge index: "cannot fit index into JVM list index" (TestPyScanstring.test_overflow).
- No mappingproxy type: `types.MappingProxyType(d)` is a plain dict.
- `str` indexing `text[pos]` in a loop is quadratic.
- `tuple.__new__(structseq_type, ...)` is accepted; CPython raises "is not safe" (seen with posix.sched_param).
- JSON depth limit: on a small-stack thread the JVM stack runs out before the counter.
- posix_spawn has no `scheduler=` (3 test_posix tests).
- sys structseq values: `sys.flags` lacks `lazy_imports` on 3.15; `version_info.micro` is 0; `sys.flags.hash_randomization` is 1 (CPython 0); Windows `thread_info` shows Linux values.
- Index text: `seq[2**70]` says "cannot fit index into JVM list index" (CPython: "cannot fit 'int' into an index-sized integer"); shared getitem code.
- `dir(tuple)` misses many dunders (PyRuntime.defaultDir).
- NativeTypes subclass-refusal text says `builtins.asyncgen_hooks` (CPython: `asyncgen_hooks`).
- test_socket (Windows 3.15) times out even with BasicTCPTest2.testDetach deselected.
- No `_sysconfig` module (sysconfig on Windows 3.13+; tests/test_sys_executable.py has an allowance that fails once it exists).
- Non-host lanes (313, 314) compile imported stdlib modules at run time: `import platform, sysconfig` costs about 130 s per JVM run.
- `bytes`/`list` slicing with a `sys.maxsize` bound raises "cannot fit index into JVM list index" (test_mmap extended slice tests).
- A deleted local stays alive in a compiled frame (test_mmap.test_weakref; plain objects too).
- Without refcounting, a rebound but unclosed mmap stays mapped until GC (test_mmap.test_access_parameter on Windows).
- Windows: files are opened sharing delete, so os.rename of an open file succeeds (CPython: PermissionError WinError 32; test_trackfd_parameter). Fix would be NOSHARE_DELETE in IoFd.
- A traceback in a `finally` block reports the `finally` line instead of the failing line.
- `memoryview.release` is callable but not visible as an attribute.
- `array.array` is refused as an re subject.
- `os.stat(path=...)` is rejected; float/None error texts differ.
- `math.asinh` is inaccurate (about 8M ulp at 2**-28) and overflows for large negative inputs (MathModule).
- `repr(complex(1, 5e-324))` prints `4.9e-324`.
- `importlib.invalidate_caches()` fails on the 3.15 JVM lane.
- 3.15 bytes/memoryview messages give the returned type a bare name (`not OrderedDict`; CPython `not collections.OrderedDict`); 3.13/3.14 "(type X)" texts print native types bare.
- `bytes(FSub(1.0))` says "cannot convert 'float'" (CPython 'FSub').
- A property `__module__` is stored as a str in the class dict.
- `float()` rejects astral and non-ASCII digits (`'\U0001d7ce'`, `'\u0661'`) and a trailing `\x85`; its text lacks the `: '...'` suffix (also hits csv QUOTE_NONNUMERIC).
- csv.DictWriter/DictReader are about 10x slower than CPython (time is in csv.py, not _csv).
- Core error texts: missing `__dict__` says 'Dialect' not '_csv.Dialect'; unbound-descriptor TypeError texts differ; `type(r).dialect.__get__` fails; unhashable dict key says "unhashable type" where 3.14+ says "cannot use 'list' as a dict key" (outside _csv); pickling reports module `pickle` not `_pickle`.
- `object.__new__(C)` for a subclass of a native type with its own `__new__` returns an instance; CPython raises TypeError "is not safe, use C.__new__()".
- `_hashlib` lacks md5-sha1, ripemd160 and sm3; scrypt refuses a need above 1 GiB (CPython allows up to maxmem).
- HMAC-SHA3 is about 4.7x slower than CPython (byte-wise Keccak absorb).
- test_hashlib failures outside `_hashlib`: blake2s thread safety, the builtin constructors' string/data keyword error order, `sys.modules['_md5']=None` not forcing ImportError.
- The tier E hook matches the message text, not the error's origin: a user-raised `ModuleNotFoundError("No module named 'readline'", name='readline')` is rewritten too.
- On lane 315, `importlib._bootstrap._find_and_load` is a builtin (`__module__` None) rather than a `_frozen_importlib` function (313/314 already were, via installImportAudit).
- A user subclass of ModuleNotFoundError has no `.name`/`.msg`/`.path`; ImportError's repr omits `name=...` (CPython 3.15 includes it).
- A `raise e` traceback lacks CPython's second `<module>` entry.
- str predicates and case mappings use the JDK `Character` data, not the lane's Unicode version (test_unicodedata test_method_checksum; isalpha counts 141028 on every lane).
- An instance of a function-local class is never collected (test_unicodedata test_reference_loops); module-level classes are.
- `\N{}` escapes, unicode_escape and the namereplace handler use the JDK's names (CodecsMaps.java `Character.codePointOf`, CodecErrors.java `Character.getName`): Hangul syllables and aliases fail, `\ud800` gets a name, 3.13 accepts EGYPTIAN HIEROGLYPH-13460, SyntaxError texts lack the position. Route through UnicodeNames.
- No native utf-7 codec (`codecs.utf_7_encode` missing; test_codeccallbacks test_mutating_decode_handler).
- `_codecs` below the floor: test_codecs, test_charmapcodec, test_codeccallbacks (18 of 43 not passing).
- A lone surrogate pair built from two `chr()` calls (`chr(0xD800)+chr(0xDC00)`) merges into U+10000.
- `del` texts on int, function, partial and exception attributes differ ("property has no deleter" without the name, unset slot says "attribute not found", `del partial.func` succeeds).
- io.open keeps a PathLike as `f.name` (test_bz2 testOpenPathLikeFilename).
- bz2 compress of 20 MB takes 4.1 s vs CPython 2.5 s (Commons Compress encoder); its output differs in size from libbzip2 (valid either way).
- Fed 1 byte at a time, corrupt bzip2 tables fail 2 calls later than CPython; leftover output after input ends is returned at once, not in 32 KB pieces.
- tools/vendor_java.py: a PATCHES hunk naming an ambiguous base name fails as "matches 0 times" instead of "not unique".
- Still wrong outside _bz2: a Python override of ctypes `.value`; OSError `strerror`/`super().filename`; a class-level native property's type name is `PyProperty`; the property setter error text.
- lzma: XZ for Java reads a whole LZMA2 chunk (up to ~64 KiB compressed) before decoding it, so max_length output and corruption errors inside a chunk come late (test_decompressor_chunks_maxsize, test_decompressor_bad_input).
- lzma: options XZ for Java cannot express raise LZMAError (MF_HC3/BT2/BT3, nice_len < 8, encoder dict > 768 MiB, .xz check IDs other than 0/1/4/10, lzip input); preset 0 uses HC4.
- lzma: RISC-V filter ID 11 decodes inside .xz/AUTO streams (Windows CPython refuses it); _decode_filter_properties refuses it.
- lzma: decoder memory estimate is XZ for Java's (dict + ~22 KiB), lower than liblzma's (dict + ~64 KiB), so a memlimit in between decodes where CPython refuses.
- Native methods lack docstrings and `__name__`; native property lacks `__get__`; `bytes['id']` error text.

## 6. Risks

- **A module ticket may not reach 95%.** No test file of these modules has ever loaded on pyJVM, so every rate is unknown. D4
  keeps such a gap open with its failing list; it is not hidden by a deselection. `hashlib` depends on two test files at once,
  `_lzma` on a library's coverage of liblzma's options, `mmap` on two operating systems.
- **Cause tickets can uncover the next blocker** (V3): `test_os.test_posix`, `test_socket` on Windows (252 tests never run on
  pyJVM there, sockets and threads: a hang is likely and costs up to 1800 s per attempt), `test_time`.
- **Native faults.** G2-1, G2-3 and G2-8 call the OS through FFM; a wrong struct offset or an access after unmap ends the JVM
  with an `hs_err` file. Opus tier, bounds checks in Java, and "a crash is a finding, never retried away".
- **The thread hand-off of G2-10/G2-11** can deadlock or leak threads. It has its own test file before any codec is attached.
- **A vendored library may not fit as it is.** Three stop conditions leave a codec ticket open instead of patching the library:
  a method over 8000 bytes, a decoder that reads past the end of the stream, a dependency that cannot be cut without touching
  codec logic. Each then goes back to the owner (the in-house port of libbzip2 was the alternative for `_bz2`).
- **C sources are not on disk** (V1). If P2 cannot fetch them, three tickets wait.
- **`sys.executable` becoming empty** (G2-2) is visible to user programs. The Linux rerun of four modules is the check that
  nothing passed by accident. Accepted by lead default (section 8, answer 8).
- **The tier E hook sits on every import** (G2-12). A mistake there breaks loudly (every conformance case imports), which is
  why it is acceptable at sonnet tier; the quiet failure modes are in its checklist.
- **Repository size.** `unicodedata` adds up to about 1.7 MB of generated tables (three Unicode versions); the vendored codecs
  about 0.75 MB of source (from memory; verified in step 1 of each codec ticket).
- **Rebuild cost.** Twelve tickets change `.java` files; each costs a runtime rebuild per lane and OS before its gates.
- **Numbers from memory** (V4) for the two libraries. Step 1 of G2-10 and of G2-11 replaces them with verified ones (D5).

## 7. Questions for the owner

All twelve were settled on 2026-12-12: section 8 has the answers. The questions are kept here as they were asked.

Vendored libraries (a ticket waits on each answer):
- **Q1a. `_bz2`**: approve Apache Commons Compress 1.27.1, bzip2 package only, as shaded source (Apache-2.0, about 150 KB of
  source, no jar)? Or prefer an in-house port of libbzip2 1.0.8 (BSD-style license, no thread hand-off, more code to own)?
- **Q1b. `_lzma`**: approve XZ for Java 1.10 as shaded source (0BSD, about 0.6 MB of source, no dependencies)?
- **Q2. `_zstd`** (3.14 and later; proposed tier B): not planned in G2. If the tier is confirmed it needs a pure-Java zstd codec
  with a compressor; which library is a question for its own ticket.
- **Q3. `pyexpat`** (proposed tier B; blocks `xml.etree`, `plistlib`, `xmlrpc`, `xml.sax`): confirm the tier, and the approach:
  an Expat-compatible layer over the JDK's built-in XML parser (no vendored library), or a vendored parser?
- **Q7. PBKDF2 and scrypt in-house** (G2-9), with the digests and HMAC staying the JDK's? The roadmap's rule reads as "vendor
  crypto beyond simple digests"; the alternative is a subset of Bouncy Castle (MIT license).
- **Q9. `unicodedata` tables**: commit three generated `.bin` files (up to about 1.7 MB, derived from the Unicode Character
  Database through each lane's CPython, listed under the Unicode License v3), as the CJK tables are committed? And P3's dev-time
  download of six Unicode text files, which are not committed?
- **Q12.** The methodsize gate applies to vendored code, so an over-size method is split in the vendored copy. Agreed?

Proposed tiers (rule 6; nothing is planned for these until confirmed):
- **Q5.** Confirm or change the 30 proposed tiers of `GAPS.md` ("Proposed tiers"). The ones that change this group: the five
  tier E names (`_tracemalloc`, `_interpreters`, `_remote_debugging`, `_dbm`, `_gdbm`), which G2-12 takes in the same commit if
  confirmed; `_hmac` (tier A), which D1 uses as the row that takes `test_hmac`'s built-in classes; `pyexpat` (Q3); `_zoneinfo`
  with `_sysconfig` (Windows import failure).

Design:
- **Q6. The reach of the C-accelerator decision** (D1). Applied as: charged only when the C module has a row with no test of its
  own. So `operator` and `warnings` keep their C classes (pyJVM has `_operator` and `_warnings` in Java and they have no row),
  and two entries were added: `test_hmac -> _hmac` and `test_json -> _json`. Is that the intended reading?
- **Q4. `_ssl`**: it needs no vendored library (JDK `SSLEngine`) but is a group of its own. Before or after M2 (G3)?
- **Q8. `sys.executable == ""`** until pyJVM has a launcher that can re-run itself (G2-2). Acceptable as the user-visible value?
- **Q10.** Should a test that pyJVM skips because it needs a tier E module (`_testcapi`, `_testinternalcapi`) leave the
  denominator, like the CPython-only skips of owner answer 1? Today it counts as a failure; G2-12 keeps it that way.
- **Q11.** Deferred to later groups, not G2: `_asyncio` (with the `interrupt_main` cause), `test_dis`'s `code.replace`, and a
  `pyjvm` launcher for tests that spawn the interpreter (`test_json.test_tool`, most of `test_subprocess`, `test_signal`). Agreed?

## 8. Owner answers and lead defaults (2026-12-12)

Five questions were answered by the owner (Q1a and Q1b together as answer 1). The other seven are **lead defaults: the owner has
not confirmed them and may change them**. The tickets above already carry all of them.

| # | Question | Answer | From | Where it is applied |
| --- | --- | --- | --- | --- |
| 1 | Q1a, Q1b: vendored codecs | Vendor both as shaded source: Apache Commons Compress, bzip2 package only, for `_bz2`; XZ for Java for `_lzma`. Each ticket first verifies the latest release version, its license, its source size and its download URL (a dev-time download), and records them in `THIRD_PARTY_LICENSES` with a fixed hash | owner | D5, G2-10, G2-11 (no longer pending) |
| 2 | Q2: `_zstd` | Stays out of G2 until its tier is confirmed | lead default, owner may change | section 1 "left out" |
| 3 | Q3: `pyexpat` | Stays out of G2 until its tier is confirmed; the approach (JDK parser or vendored) is decided with the tier. `xml.etree` stays a test-import gap | lead default, owner may change | section 1 "left out" |
| 4 | Q4: `_ssl` | Its own later group, after M2 (G3) | lead default, owner may change | section 1 "left out" |
| 5 | Q5: the 30 proposed tiers | Stay unconfirmed; rule 6 skips them. That includes the five proposed tier E names: G2-12 covers only the confirmed tier E names (`_testinternalcapi`, `_tkinter`, `readline`, `_testcapi`). `_hmac` stays a proposed row; it only receives `test_hmac`'s built-in tests as evidence (answer 6), no ticket is written for it | lead default, owner may change | G2-12, section 1 |
| 6 | Q6: reach of the C-accelerator decision | The reading is right: the rule applies only where the C module has a row and no test file of its own; the two added entries stand (`test_hmac -> _hmac`, `test_json -> _json`) | owner | D1, G2-0 |
| 7 | Q7: PBKDF2 and scrypt | Written in-house over the JDK's primitives | owner | G2-9 |
| 8 | Q8: `sys.executable == ''` | Acceptable until a launcher exists, as CPython does when it cannot find its executable | lead default, owner may change | G2-2 |
| 9 | Q9: `unicodedata` tables | Commit the generated tables | owner | G2-7 (with P3's dev-time download of the six alias files, which are not committed) |
| 10 | Q10: skips that need a tier E module | They stay in the denominator. That is today's rule and it is not changed | lead default, owner may change | G2-12 (reasons avoid the marker words), G2-0 (no rule change) |
| 11 | Q11: deferrals | `_asyncio` (with the `interrupt_main` cause), `test_dis`'s `code.replace` and the `pyjvm` launcher are deferred to later groups | lead default, owner may change | section 1 "left out" |
| 12 | Q12: methodsize and vendored code | The gate applies to every Java class in the runtime jar, vendored code included. If a vendored method exceeds 8000 bytes, the ticket stops and reports it; it does not edit the library | lead default, owner may change | D5, G2-10, G2-11 |
| 13 | G2-10 review: decoding patches in vendored bzip2 | Keep the libbzip2-style early checks in vendor/bzip2/PATCHES (magic bytes, nGroups/nSelectors, selector MTF, code lengths 1..20). They are an approved exception to D5's "no cuts in codec logic"; any other change to vendored codec logic still stops the ticket | owner, 2026-12-13 | D5, G2-10 |

G2-0 also copies answers 1, 6, 7 and 9 (the owner's) into `work/q2_plan.md` section 8 with the C-accelerator decision, so that
the group plan's own table of owner answers stays complete.

Pre-step P2 (the CPython `Modules/` checkout on both machines) is the lead's; its exact commands are in section 1.
