# N6 ctypes ticket 0: environment and baseline (2026-12-06)

Run by the ticket 0 implementer on branch `ctypes-t0` (detached base `6bb9378`, the tip of `ctypes`), Windows worktree `E:\pyjvm-work\wt-n5-A` and WSL clone `~/pyjvm-n5-A`, both clean at `6bb9378` before the gates. No network was used and nothing was installed. Scratch: `E:\pyjvm-work\n6\ctypes\t0\` (scripts `w_pytest.ps1`, `run_kmin.sh`, `env_wsl.sh`, `skel_build.ps1`, `skel_build_wsl.sh`, logs `wmin\`, `w_pytest\`, `kmin\`).

Sections 3 and 4 below are the part the lead completes after the **[NETWORK]** steps (versions of the vendored crates, libffi version, size of `rust/vendor/`, PyPy tag and commit).

## 1. Toolchain
| | Windows | WSL (Ubuntu 24.04) |
| --- | --- | --- |
| `cargo --version` | `cargo 1.100.0 (3acc79c0c 2026-11-05)` | `cargo 1.100.1 (3acc79c0c 2026-11-05)` (`~/.cargo/bin/cargo`, not on PATH) |
| `rustc -vV` | `rustc 1.100.0 (0ef1bc386 2026-11-09)`, host `x86_64-pc-windows-msvc`, LLVM 23.1.5 | `rustc 1.100.1 (20ddd0171 2026-11-25)`, host `x86_64-unknown-linux-gnu`, LLVM 23.1.5 |
| C compiler | `cl.exe`: `C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Tools\MSVC\14.44.35207\bin\Hostx64\x64\cl.exe` | `cc` = `/usr/bin/cc`, `cc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0` |
| assembler / tools | `ml64.exe` in the same directory; neither `cl` nor `ml64` is on `PATH` (the `cc` crate and `libffi-sys` have to find them through `vswhere`/the registry; ticket 1 records how) | `make` = `/usr/bin/make` (GNU Make 4.3), `ar` = `/usr/bin/ar` (GNU ar 2.42), `sh` = `/usr/bin/sh`, `perl` present; `autoconf`, `automake`, `libtool`, `m4` are **not** installed |
| git | | 2.43.0 |
| free memory | 42659 MB free of 64628 MB | 25875 MB free of 31643 MB, swap 8192 MB |

**U3 answered: `make`, `cc`, `ar` and `sh` are all present in WSL.** `make` needs no install. `autoconf`/`automake` are absent, so the libffi build (`sh configure` + `make`) must work from the committed, pre-generated `configure` of the vendored tree without regenerating it (ticket 1, U4).

A skeleton check (copy of `rust/` with the staged `pyjvm-ffi`, `cargo build --release --offline -p pyjvm-ffi`, target directory in scratch, no dependencies): Windows `pyjvm_ffi.dll` 9728 bytes in 0.17 s; WSL `libpyjvm_ffi.so` 410800 bytes in 0.19 s, `nm -D` shows `pyjvm_ffi_abi`. The scratch copy updated its own `Cargo.lock`; the worktree `rust/Cargo.lock` is unchanged (the lead's `cargo generate-lockfile` produces the real one).

## 2. Baseline on `6bb9378` (compared with `work/r2/checkpoint_final.md`, R2-full)
Switches set inside the scripts: `PYJVM_SQLITE3` unset, `PYJVM_SQLITE3_REQUIRE=vendored`, `PYJVM_REQUIRE_RUST=1`, `PYJVM_NATIVE_CACHE` and `PYJVM_NATIVE_TRACE` unset; Linux also `TERM=xterm`, `LANG=C.UTF-8`. Every JVM step took a run-lock slot.

| Gate | Windows | Linux | R2-full |
| --- | --- | --- | --- |
| javac | clean | clean (528 classes) | clean |
| methodsize | 6760 methods, 0 over 8000 | 6760 methods, 0 over 8000 | 6760, 0 over 8000 (equal) |
| `tests/test_import_runtime.py` (W-min pytest) | 7 passed in 21.18 s (warm caches; R2-full's 972 s was a cold full run) | not part of K-min | pass |
| W-min cases (3.15, 14 cases) | 14 PASS, 0 FAIL, 0 SKIP, 0 MISSING | | equal to the base list |
| K-min `lmin` (3 lanes) | | 26 PASS, 0 FAIL, 1 SKIP (`lmin 313 io_memory`, version-gated), 0 MISSING | equal to R2's 26 / 1 |
| `tests/test_licenses.py` | 5 passed (6 after this ticket's new test) | 5 passed | R2-full: 5 (4 plus `test_rust_sources_declare_license`) |
| `tests/test_native_build.py` | 16 passed | 16 passed | 16 |
| `tests/test_native_loader.py` | 28 passed, 1 skipped (`POSIX permissions and ownership`, POSIX-only by design) | 29 passed | 29 tests (equal) |

**The baseline equals the R2-full state: no difference.** The full conformance lanes and the full pytest suite were not rerun (not part of the ticket-0 baseline; N6t-full is ticket 20).

## 3. Vendored crates
Filled in by the lead after step 5: the `libffi-sys` version `V` and its dependency list, the libffi version inside it (`configure.ac`), licences, file count and size of `rust/vendor/`.

## 4. PyPy sources
Filled in by the lead after step 6: tag `T`, commit.

## 5. Reference data (step 9) and CPython sources (step 10)
Under `work/n6/ctypes/measure/`: `surface-<os>-<lane>.txt`, `codes-<os>-<lane>.tsv`, `errors-<os>-<lane>.tsv`, `probe_A.py` ... `probe_H.py` with `probe_X.<os>-<lane>.out`, `lane_rows.tsv` (140 rows that differ between lanes; each has a cause with a CPython source line from `causes.tsv`, none is `UNEXPLAINED`), `src/` (CPython `Modules/_ctypes`, `Lib/ctypes`, `Lib/test/test_ctypes` at `v3.13.18`, `v3.14.10`, `v3.15.2`, made by `getsrc.sh`). `<os>` is `win` or `linux`, `<lane>` is `313`, `314`, `315`. Regenerate with `run_ref.py` (driver) then `lane_rows.py`. Every output was produced twice on each OS and was byte-identical (addresses, handles and thread timing are not printed). Interpreters: Windows `E:\pyjvm\.venv31x` (3.13.18, 3.14.10, 3.15.2), Linux `~/pyjvm-n5-A/.venv31x`.

**Linux type-code table (U6, from `codes-linux-31x.tsv`):** `c b B ?` 1; `h H v` 2; `i I f u` 4; `l L q Q d P z Z O` 8; `g` 16 (alignment 16); `X` is not accepted. On 3.14 the complex codes `F D G` are accepted (size 8 / 16 / 32); `Zf Zd Zg` are the 3.15 spelling (`codes-linux-315.tsv`). Windows: `l L u v` as in the plan, `g` 8, `X` accepted, no complex codes.

**Callback unraisable texts (both OSes):** 3.13 `Exception ignored on calling ctypes callback function` / `... on converting result of ...`; 3.14 and 3.15 `... while calling ...` / `... while converting result of ...`; `object` is None on every lane.

**`python -X importtime -c "import ctypes"` on CPython (for ticket 2):** see `importtime-<os>-31x.txt` in the same directory.
