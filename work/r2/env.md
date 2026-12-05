# R2-01 ticket 0: environment and baseline (2026-12-05)

Run by the ticket 0 implementer on branch `r2` at `dd4881a`. Nothing was installed by this ticket (rustup in WSL was run earlier by the lead, owner-approved: stable, minimal profile, `--no-modify-path`; `~/.bashrc` and `~/pyjvm-env.sh` unchanged). No network. Scratch: `E:\pyjvm-work\r2\t0\`.

## 1. Rust, Windows (plan step 1, U1)
Scratch crate `E:\pyjvm-work\r2\t0\crate` (`crate-type = ["cdylib"]`, one `#[no_mangle] pub extern "C" fn t0lib_add(i32, i32) -> i32`, no dependencies).
- `rustc -vV`: `rustc 1.100.0 (0ef1bc386 2026-11-09)`, host `x86_64-pc-windows-msvc`, LLVM 23.1.5.
- `cargo --version`: `cargo 1.100.0 (3acc79c0c 2026-11-05)`.
- Command: `cargo rustc --release --offline --target-dir E:\pyjvm-work\r2\t0\target-win -- --print link-args` (about 2.5 s, far under any timeout; the plan's `timeout 600` wrapper was not used because the PowerShell tool has none, the run finished in seconds).
- Result: exit 0, `Finished release profile in 2.36s`, wall 2.49 s.
- Linker (from `--print link-args`): `C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Tools\MSVC\14.44.35207\bin\HostX64\x64\link.exe`.
- Output files in `target-win\release`: `t0lib.dll` (115712 bytes), `t0lib.dll.lib`, `t0lib.dll.exp`, `t0lib.pdb`, `t0lib.d`. Note: cargo names the library file `t0lib.dll` (no `lib` prefix) on Windows.

## 2. Rust, WSL (plan step 3)
Script `E:\pyjvm-work\r2\t0\lin_build.sh` (copies the crate to `~/pyjvm-work/r2/t0/crate`, builds offline with `timeout 600`, target dir `~/pyjvm-work/r2/t0/target`).
- `~/.cargo/bin/rustc -vV`: `rustc 1.100.1 (20ddd0171 2026-11-25)`, host `x86_64-unknown-linux-gnu`, LLVM 23.1.5.
- `~/.cargo/bin/cargo --version`: `cargo 1.100.1 (3acc79c0c 2026-11-05)`.
- Linker: `cc` (`/usr/bin/cc`, `cc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0`).
- Command: `timeout 600 ~/.cargo/bin/cargo rustc --release --offline --target-dir ... -- --print link-args`: exit 0, `Finished release profile in 0.53s`, wall 0.56 s.
- Output: `libt0lib.so` (412320 bytes, mode 755), `libt0lib.d`.
- `. "$HOME/.cargo/env"` was NOT added to `~/pyjvm-env.sh` (lead decision); `cargo` is not on the non-login PATH, so callers use `~/.cargo/bin/cargo` (`tools/native_build.py` falls back to it).
- Output names: `t0lib.dll` / `libt0lib.so`, matching D2 `fileName` (`<stem>.dll`, `lib<stem>.so`).

## 3. Slots (plan step 5)
- Windows: `git -C E:\pyjvm-work\wt-n5-A checkout -q --detach r2` and the same for `wt-n5-B`: both at `dd4881a`. Slot B was at `573f709` with uncommitted changes in `JVM_BACKEND.md`, `ROADMAP.md`, `STDLIB_STATUS.md`, `tools/stdlib_manifest.json`, `work/native_modules_plan.md` and an untracked `work/n6/curses_checkpoint_final.md`; checked first: identical to commit `a8fa59f` apart from line endings (`git diff --ignore-space-at-eol` empty), so they were discarded (`git checkout -- .`, file removed) before the detach.
- WSL: `refresh_one.sh` in `E:\pyjvm-work\n6\` takes the ref as a second argument (default `win/n6`), so no copy was needed: `wsl -e bash -lc "tr -d '\r' < /mnt/e/pyjvm-work/n6/refresh_one.sh > /tmp/r6.sh; timeout 300 bash /tmp/r6.sh A win/r2"` and `B`. Output: `A: dd4881a ... dirty=0`, `B: dd4881a ... dirty=0`. Script: `E:\pyjvm-work\r2\t0\refresh.sh`.

## 4. Baseline gates on `dd4881a`
Switches set inside the scripts: `PYJVM_SQLITE3` unset, `PYJVM_SQLITE3_REQUIRE=vendored`; Linux also `TERM=xterm`, `LANG=C.UTF-8`.
- `tests/test_licenses.py`, Windows (`E:\pyjvm\.venv315\Scripts\python.exe -m pytest -q -p no:cacheprovider`): `4 passed in 0.38s`. WSL (`.venv315`): `4 passed in 0.24s`. (U10 part: 4 passed expected, met.)
- **W-min** (`work\c1\wmin.ps1 -Tree E:\pyjvm-work\wt-n5-A -NewCases <14 sqlite3 + 8 curses cases>`, started 2:33:42 PM, done 3:02:27 PM, out `E:\pyjvm-work\r2\t0\wmin_out\`): javac clean; methodsize `6728 methods checked, 0 over 8000 bytes`; `tests/test_import_runtime.py` `7 passed in 869.77s (0:14:29)`; cases 3.15: `36 PASS, 0 FAIL, 0 SKIP, 0 MISSING (of 36)`.
- **K-min** (`KMIN_STEPS="javac methodsize new lmin"` with the same 22 cases as "new"; script `E:\pyjvm-work\r2\t0\run_kmin.sh`, 15:02:35 to 15:20:21, logs `~/pyjvm-work/logs/kmin-pyjvm-n5-A-dd4881a/`, copies `E:\pyjvm-work\r2\t0\kmin_passlist.txt`, `kmin_summary.txt`): javac clean (524 classes); methodsize 6728, 0 over 8000; new: 66 PASS (22 cases x 3 lanes), new-run2 22 PASS, new-run3 22 PASS, 0 FAIL, 0 MISSING; lmin: 26 PASS, 0 FAIL, 1 SKIP (`lmin 313 io_memory`, version-gated), 0 MISSING.

### Comparison with `work/c1/*_base_passlist.txt`
- K-min: the rows of the steps run here (javac, methodsize, lmin) are identical to the base rows (`diff` empty, including the same version-gated SKIP). The base list also has `core`, `old` and `pytest` rows; those steps were not run (the plan's K-min is `javac methodsize lmin`). Extra rows here: the 22 `new` cases (sqlite3 x14, curses x8), all PASS.
- W-min: the 14 base case rows and javac/methodsize/pytest rows are all PASS here; the only differences are 22 added rows (14 sqlite3_*, 8 curses_*, all PASS; curses cases print `nt` and the ImportError on Windows by design) and `native_stdlib_modules` moved to the end. Count 36 = 14 base + 22.
- Counters differ from the base summary only by growth: methodsize 6728 (base 5459 at `c627cd2`), as the runtime grew. 6728 equals the curses final.
- Difference worth knowing: `tests/test_import_runtime.py` took 869.77 s here against 16.41 s in the base summary (more than 50x). It passed. Cause not investigated (the java child seen was a `ConformanceMain` self-hosted run from a fresh temp directory, so likely a cold stdlib cache; not verified).

## 5. Environment records (plan step 6)
- Windows before the baseline (14:31): free physical 23584 of 64628 MB; free virtual (commit) 65708 of 113780 MB; committed 48063 MB, commit limit 113780 MB (`Win32_OperatingSystem`, `Get-Counter`).
- WSL before the baseline: `free -m` total 31643, used 3658, free 9825, buff/cache 18500, available 27985, swap 8192 (39 used); `nproc` 32. After K-min: used 845, free 29230, available 30797.
- `java -version` Windows: `openjdk version "25.0.5" 2026-10-20 LTS`, `Temurin-25.0.5+8-LTS`, 64-Bit Server VM. WSL: `openjdk version "25.0.5.1" 2026-11-17 LTS`, `Temurin-25.0.5.1+2-LTS`.
- `~/.cache/pyjvm-native` names: Windows `sqlite-3.53.1-6981c5c42333`; WSL `sqlite-3.53.1-bb65cfcda380` (both unchanged by this ticket, no `extracted` or `rust-*` entry).
- MSVC (from `uv run --no-project python tools/vendor_sqlite.py locate`, printed `C:\Users\richa\.cache\pyjvm-native\sqlite-3.53.1-6981c5c42333\pyjvm_sqlite3.dll`, exit 0; the compiler line is that entry's `BUILD.txt`): `Microsoft (R) C/C++ Optimizing Compiler Version 19.44.35230 for x64`, `cl.exe` at `...\BuildTools\VC\Tools\MSVC\14.44.35207\bin\Hostx64\x64\`. WSL entry `BUILD.txt`: `cc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0`.
- `hs_err*` files: none found in `E:\pyjvm`, `E:\pyjvm-work\wt-n5-A` (top level), WSL `~/pyjvm-n5-A`, `~/pyjvm-n5-B`, `~/pyjvm-work/r2`. No run-lock slot files left; no `java` process left in WSL.
- Not run: step 4 (nothing to install), `pytest` totals of the full suites (ticket 7), K-min `core`/`old`/`pytest` steps.
