<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Q2 T0: environment, slots, baselines (2026-12-12, base `q2` = 212cdb4)

Logs and scripts: `E:\pyjvm-work\q2\t0\` (Windows) and `~/pyjvm-work/` (WSL). Slot A = `E:\pyjvm-work\wt-n5-A` + `~/pyjvm-n5-A`.

## 1. Environment

| fact | Windows | WSL (Ubuntu) |
| --- | --- | --- |
| free memory when measured | 32216 MB free of 64628 MB (`Win32_OperatingSystem`) | `free -m`: 31643 total, 4697 used, 15484 free, 26946 available, swap 8192 (unused) |
| CPUs | 32 logical | `nproc` 32 |
| `cargo --version` | cargo 1.100.0 (3acc79c0c 2026-11-05) | cargo 1.100.1 (3acc79c0c 2026-11-05), `~/.cargo/bin` (not on PATH; `tools/native_build.find_cargo()` finds it) |
| `rustc -vV` | rustc 1.100.0 (0ef1bc386 2026-11-09), host `x86_64-pc-windows-msvc`, LLVM 23.1.5 | rustc 1.100.1 (20ddd0171 2026-11-25), host `x86_64-unknown-linux-gnu`, LLVM 23.1.5 |
| `java -version` | OpenJDK 25.0.5 2026-10-20 LTS, Temurin-25.0.5+8 | OpenJDK 25.0.5.1 2026-11-17 LTS, Temurin-25.0.5.1+2 |
| `uv --version` | uv 0.13.8 (3d97a6aad 2026-11-12) | uv 0.13.12 |
| C compiler | n/a | cc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0 |
| CPython corpus | `E:\cpython` at `5b28ebd109f08cfc44a3d6e573e087eaf86319b5` ("[3.15] gh-158399: Remove unused GitHub files from backport branch") | `~/cpython` at the same commit |
| lane interpreters | `.venv315` 3.15.2, `.venv314` 3.14.10, `.venv313` 3.13.18, all with pytest 9.2.0 | the same versions; **clone A's `.venv314` has no pytest** (clone B's has); no lane venv has `pytest-timeout` on either OS |

Lane gaps found while writing W-ext and K-ext: `pytest-timeout` is installed in no lane venv, so the plan's `--timeout 900` per test cannot be passed;
`work/q2/wext.ps1` and `work/q2/kext.sh` pass it only when `import pytest_timeout` works in that lane and say so in their summary otherwise (the overall
limit still applies). K-ext on lane 3.14 in `~/pyjvm-n5-A` fails with `No module named pytest` until pytest is installed there (a download: not done here).

## 2. WSL clone diffs (step 2), saved before any reset

`git status --short`, `git diff --binary HEAD`, the untracked list and a tar of the untracked files, saved by `wsl_save.sh`:

| clone | HEAD before | status lines | diff bytes | untracked |
| --- | --- | --- | --- | --- |
| `~/pyjvm-n5-A` | 5dd67d8 (detached) | 1 (`?? .venv313`) | 0 (no tracked change) | `.venv313` only (tar 10240 bytes: the directory entry) |
| `~/pyjvm-n5-B` | 4853380 (detached) | 7: `PyDict.java`, `PyDictView.java`, `PyRuntime.java` modified; `.venv313`, `.venv314`, `.venv315`, `tests/conformance/dict_view_contains_mutation.py` untracked | 4028 | 4 (tar 20480 bytes) |

Files: `E:\pyjvm-work\q2\t0\wsl-n5-A.{status.txt,diff,untracked.list,untracked.tar}` and the same for `-B`. The B diff is the T14 patch that is already in `ea0636b`
(it was left over from before T14 was committed). Both diff files were checked (non-empty where the status held tracked changes) before the reset.

Refresh to the tip of `q2` (212cdb4): Windows worktrees `wt-n5-A`, `wt-n5-B` with `git checkout --detach q2`; clones with
`bash /mnt/e/pyjvm-work/n6/refresh_one.sh A win/q2` and `... B win/q2`. Result: all four at `212cdb4`, `dirty=0` (clones). The lane venvs are untracked and were not touched.

## 2b. Step 4 (vendoring, lead-run, done)

The lead ran `step4_lead.ps1` against `E:\pyjvm` (checker OK) and moved the directories into slot A: `proc-macro2-1.0.107`, `quote-1.0.47`, `syn-2.0.119`,
`unicode-ident-1.0.27` (licences MIT OR Apache-2.0; unicode-ident `(MIT OR Apache-2.0) AND Unicode-3.0`). The 548 existing vendor files are unchanged. `rust/Cargo.lock`
was **not** changed: orphan entries break `cargo --locked` until a member uses the crates, so E5 creates them (`E:\pyjvm-work\q2\t0\vendor-scratch\lock-fragment.toml` is what it should produce).
`THIRD_PARTY_LICENSES` sections 4.6-4.9 added; `tests/test_licenses.py` 8 passed on Windows and on Linux (run from `/mnt/e/pyjvm-work/wt-n5-A`).
`rust/.gitattributes` has `vendor/** -text`; `git check-attr -a` gives `text: unset` for the new crates' files exactly as for `shlex-2.0.1`, so no pattern change was needed
(`.cargo-checksum.json` stays byte-exact on a Windows checkout).

## 3. Baselines on the base tree (212cdb4), slot A

**W-min** (`work\c1\wmin.ps1 -Tree E:\pyjvm-work\wt-n5-A -NewCases dict_view_contains_mutation`; logs `E:\pyjvm-work\q2\t0\wmin\`): javac clean; methodsize 7497 methods, 0 over 8000;
`tests/test_import_runtime.py` 7 passed (23 s); cases on 3.15: 15 PASS, 0 FAIL, 0 SKIP, 0 MISSING (of 15). Reference: Q1b T11's W-min
(`E:\pyjvm-work\q1b\t14\wmin\`, at 4853380): 7497 methods, 7 passed, 15/15 PASS. **The 18 pass-list lines are identical** (sorted diff empty).

**K-min** (`KMIN_STEPS` default, `PYJVM_TREE=~/pyjvm-n5-A`, no new cases; logs copied to `E:\pyjvm-work\q2\t0\kmin_*.txt`): javac clean (595 classes); methodsize 7497 / 0 over 8000;
core 174 cases on 3.15: 172 PASS, 0 FAIL, 2 SKIP (`annotations_eager`, `annotations_eager_function`, version-gated); old (3.14, 3.13) 12 PASS; lmin 26 PASS, 1 SKIP (`io_memory` on 3.13).
Reference: Q1b's last K-min on clone A (`kmin-pyjvm-n5-A-26f29f0`, T9; T11 ran full gates instead of K-min): the same 174 core cases, 172 PASS / 2 SKIP, 12, 26+1. **Pass lists identical** (diff empty apart from the `new*` lines of T9's three new cases).

**Golden lists** (3.15 lane, `sorted(sys.builtin_module_names)` one per line, run on pyJVM by `spikes/golden_names.py`): `work/q2/builtin_names_windows.txt` (72 names) and
`work/q2/builtin_names_linux.txt` (76 names). They differ as expected (Windows: `_overlapped`, `_winapi`, `msvcrt`, `nt`, `winreg`; Linux: `_curses`, `_curses_panel`, `_posixsubprocess`, `fcntl`, `grp`, `posix`, `pwd`, `resource`, `termios`).

**Benchmarks** (`benchmarks/run.py`, default settings, compiler host `.venv314`, three runs per OS under the exclusive run lock, 64-66 s each; slot A tree was dirty only by this ticket's own files; JVM flags
`-Xms256m -Xmx256m -XX:+UseSerialGC -XX:ActiveProcessorCount=2`). Median over the three runs of each run's median, ns per kernel invocation (raw per-run values in
`E:\pyjvm-work\q2\t0\bench\<os>-run<n>\report.json`; `bench_summary.py` prints the table):

| case | mode | Windows | Linux |
| --- | --- | --- | --- |
| arithmetic | java | 197 | 198 |
| arithmetic | runtime | 15888 | 15969 |
| arithmetic | generated | 18964 | 19207 |
| range_loop | java | 193 | 195 |
| range_loop | runtime | 5110 | 5203 |
| range_loop | generated | 5929 | 6039 |
| calls | java | 196 | 198 |
| calls | runtime | 236672 | 199625 |
| calls | generated | 246577 | 205472 |
| collections | java | 4610 | 4895 |
| collections | runtime | 20457 | 21161 |
| collections | generated | 26494 | 26752 |

Run-to-run spread is under 1 % except Linux `calls/runtime` (199002 to 203767) and Windows `calls/generated` (246285 to 253580), under 3 %.
E1 compares against these (runtime and generated modes are the ones E1 can move).
