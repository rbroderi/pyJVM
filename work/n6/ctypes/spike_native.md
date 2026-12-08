# N6 ctypes ticket 1: native spike (2026-12-06)

Implementer: ticket 1 (opus), branch `ctypes-t1` at `b8b74ae`, slot A. Scratch only: nothing in the repository changed except this file. No network. Every cargo run was `--offline --locked` under a 900 s limit; every JVM run took a run-lock slot, had a 300 s limit and `-XX:ErrorFile=<scratch>/hs/hs_err_%p.log`.

Scratch (Windows `E:\pyjvm-work\n6\ctypes\t1\`, WSL `~/pyjvm-work/n6/ctypes/t1/`):
- `overlay/pyjvm-ffi/src/lib.rs`: a first cut of the helper of plan 1.3, every export of the 1.3 table, the only dependency `libffi-sys` (default features). `overlay/pyjvm-testlib/src/lib.rs`: the test library plus `make24`/`sum24` (24-byte struct), `maked2`/`dotd2` (two doubles), `makep5`/`sump5` and `makep9`/`sump9` (packed, size 5 and 9, alignment 1), `thread_sum`, `thread_start`/`thread_join` (closures on a Rust-spawned thread).
- `build_win.ps1`, `build_wsl.sh`: a **fresh sparse local `git clone`** of the tree at `b8b74ae` (`rust/` only; Windows clone has `core.autocrlf=true`), the overlay copied in, the build. The clone is the "scratch copy" of the workspace, so `git status` checks `rust/vendor/`.
- `java/Spike.java`: the Java side (`java --enable-native-access=ALL-UNNAMED -Xmx64m Spike.java <helper> <testlib>`), one row per check. `run_win.ps1`, `run_wsl.sh` run it. `packed_ref.py` (+ `packed_ref_wsl.sh`) runs CPython's own ctypes on the same packed functions.
- Logs in `E:\pyjvm-work\n6\ctypes\t1\logs\`: `build_win.*`, `build_win_dbg.*` (with `CC_ENABLE_DEBUG_OUTPUT=1`), `win_exports.txt`, `win_dependents.txt`, `win_imports.txt`, `build_wsl_console.txt`, `build_wsl.out` (`-vv`), `spike_win_r1/r2.out`, `spike_linux_r1/r2.out`, `hs_err_870247.log`, `packed_ref_win.txt`, `packed_ref_linux.txt`.

Toolchains: as `env.md` (Windows rustc 1.100.0 MSVC, JDK 25.0.5; WSL rustc 1.100.1, `~/jdk-25` 25.0.5.1).

## Results

| Item | OS | Command / check | Output | Verdict |
| --- | --- | --- | --- | --- |
| S1 build | Windows | `cargo build --release --offline --locked -p pyjvm-ffi -p pyjvm-testlib --target-dir <scratch>` in the fresh clone, new target dir | exit 0, **1.9 s** cold (1.7 s on a second cold target dir, `-p pyjvm-ffi` only); `pyjvm_ffi.dll` 27,136 bytes | as planned |
| S1 tools | Windows | `CC_ENABLE_DEBUG_OUTPUT=1` (`build_win_dbg.out` / build-script stdout) | `cl.exe` (6 C files, `-MD -O2 -Brepro`), `cl /EP` (assembler preprocessing), `ml64.exe` (`processed_asm.asm`), `lib.exe`, all from `C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Tools\MSVC\14.44.35207\bin\HostX64\x64\`. Neither is on `PATH`; `VCINSTALLDIR`, `INCLUDE`, `LIB` unset: the `cc` crate found them through `find-msvc-tools` (Visual Studio setup discovery). No autotools, no `sh`. `-MD`: dynamic CRT, as 1.3 needs | as planned (B10) |
| S1 tools | Linux | the same, `env -i HOME=... PATH=/usr/bin:/bin RUSTC=~/.cargo/bin/rustc`, `-vv` | exit 0, **5.8 s** cold; `libpyjvm_ffi.so` 463,008 bytes. The build script ran `cp -R libffi <OUT_DIR>`, `sh ./configure --with-pic --disable-shared --disable-docs --host=x86_64-unknown-linux-gnu`, `make install` (libtool + `cc -O3 -fPIC -m64 -march=x86-64`), all inside `OUT_DIR`. No `missing`/`aclocal`/`automake` warning in the log | as planned |
| S1 vendor untouched | both | `git status --porcelain --ignored` in the clone after the build | only ` M rust/pyjvm-ffi/src/lib.rs`, ` M rust/pyjvm-testlib/src/lib.rs` (the overlay) | as planned |
| S1 fresh clone (U4) | Linux | `git ls-files -s`, `ls -l`, `file` on `configure install-sh config.sub config.guess ltmain.sh missing` | all `100755` in the index and `-rwxr-xr-x` on disk; LF (no CRLF). Timestamps cannot matter: `cp -R` (no `-p`) gives every copied file a new mtime, and `AM_MAINTAINER_MODE` keeps the rebuild rules off; the build triggered no regeneration | as planned (U4 closed) |
| S1 exports | Windows | `dumpbin /exports` | 17 names, all `pyjvm_ffi_*` (the 1.3 table; the linker folded `pyjvm_ffi_free`, `pyjvm_ffi_cif_free`, `pyjvm_ffi_struct_type_free` into one address). No `ffi_*` | as planned |
| S1 exports | Linux | `nm -D --defined-only` | the same 17 `pyjvm_ffi_*` symbols, nothing else; `nm -D --undefined-only \| grep ffi_`: none | as planned |
| S1 imports (U10) | Windows | `dumpbin /dependents` | `KERNEL32.dll`, `ntdll.dll`, `VCRUNTIME140.dll`, `api-ms-win-crt-runtime-l1-1-0.dll`, `api-ms-win-crt-heap-l1-1-0.dll` | difference: **`ntdll.dll`** is extra (Rust std); it is in every process, so harmless |
| S1 needs | Linux | `readelf -d`, `objdump -T` | `NEEDED`: `libgcc_s.so.1`, `libc.so.6`, `ld-linux-x86-64.so.2`; highest symbol version **`GLIBC_2.38`** (`__isoc23_sscanf`, from libffi compiled against Ubuntu 24.04's glibc 2.39 headers) | finding: a helper built here does not load on glibc < 2.38 (matters for `prebuilt/`, Q3) |
| S0 | both | `pyjvm_ffi_abi()` | 1 | as planned |
| S2 | both | `abs(-42)`; `strlen("hello, world")`; `labs(-5000000000)` (Windows: `llabs`, `long` is 32-bit there); `fabs(-2.5)`; `sqrtf(2.25f)` (float result); `memmove`/`memset` through `pyjvm_ffi_memmove_addr()`/`_memset_addr()` | 42; 12; 5000000000; 2.5; 1.5; `abcdefg`; `zzzdefg` | as planned |
| S3 errno, bit 0 | both | real errno set to 7, `errno_set(0)`, `strtol("999...", NULL, 10)` flags=1 | result `LONG_MAX` (Windows 2147483647, Linux 9223372036854775807); `pyjvm_ffi_errno_get()` 34; real errno afterwards 7 | as planned |
| S3 errno, no flag | both | the same, flags=0 | real errno 34; private copy still 0 | as planned |
| S3 errno in | both | `errno_set(55)`, `strtol("12")` flags=1 | 12; private copy 55 (went in and came back); real errno 7 | as planned |
| S3 FFM capture | both | `captureCallState("errno")` on `strtol(huge)` | 34 | as planned |
| S3 C1 cell: errno between two FFM calls | both | 20,000 x: real errno := 0, FFM `strtol(huge)`, allocate 4 KiB, `System.gc()` every 2,000, FFM `__errno_location()`/`_errno()` and read | **0 of 20,000 disturbed** on both OSes | the "believed" cell holds for errno in this test (not a proof) |
| S3 last error | Windows | `SetLastError(5)` flags=2; `lasterror_set(77)` then `GetLastError()` flags=2; `SetLastError(6)` flags=0; FFM `captureCallState("GetLastError")` on `SetLastError(9)` | private copy 5; returns 77; private copy untouched (0); 9 | as planned |
| S3 C1 cell: last error between two FFM calls | Windows | 20,000 x: FFM `SetLastError(4242)`, allocate, `System.gc()` every 2,000, FFM `GetLastError()` | **19 of 20,000 disturbed** | finding: the JVM does overwrite the last error between two FFM calls; only a swap inside the same native call (the helper's bit 1, or `captureCallState`) is reliable |
| S4 variadic | Windows | `msvcrt._snprintf(buf, 64, "%d %s %.2f", 7, "x", 1.5)` with `nfixed = 3` and with a non-variadic cif; also `"%.2f", 2.5` (the double in the 4th, register, slot) both ways | `8 '7 x 1.50'` all four times (`4 '2.50'` for the short form) | as planned; equals CPython's undeclared form (0.1) |
| S4 variadic | Linux | libc `snprintf`, the same four calls | the same four outputs | as planned (libffi sets `%al` in both forms) |
| S5 | both | `div(-7,2)` (8 bytes); `ldiv(-7,2)` (Windows 8 bytes, Linux 16); `lldiv(-7000000000,2)` (16 bytes; hidden pointer on Win64); `make24(1,-2,3)` / `sum24({4,5,6})` (24 bytes, hidden pointer both ABIs); `maked2(1.5,-2.0)` / `dotd2({1,2},{3,4})` (two doubles: SSE pair on SysV, by reference on Win64) | `-3,-1`; `-3,-1`; `-3500000000,0`; `1,-2,3` / 456; `1.5,-2.0` / 11.0 | as planned |
| S5 packed | Windows | `makep5(9,70000)`, `sump5({3,-5})`, `makep9(2,0.25)`, `sump9({4,0.5})`; descriptors `struct_type(5, 1, [uint8, sint32])`, `struct_type(9, 1, [uint8, double])` | `9,70000`; 2995; `2,0.25`; 4000.5 | as planned (sizes 5 and 9 are passed and returned by reference on Win64) |
| S5 packed | Linux | the same | **run r1: SIGSEGV in `pyjvm_testlib_makep5+0x3`** (`hs_err_870247.log`, `RDI=9`). Run r2 (packed returns skipped): `sump5` **6000** (expected 2995), `sump9` **9002.0** (expected 4000.5) | **difference**, see below. CPython 3.13 / 3.14 / 3.15 on Linux: `makep5` and `makep9` die with SIGSEGV (rc -11), `sump5` gives 6000, `sump9` gives 9000.0 or 2.3e77 (`packed_ref_linux.txt`); on Windows CPython gives the right values (`packed_ref_win.txt`) |
| S6 long double | Linux | the Java x87 conversion (scratch `X87` class) on 0, 1.5, -2.25, DBL_MAX, 4.9e-324, 1e-310, inf, NaN: round trip, `fabsl(x)`, `ldexpl(x, 1)` narrowed, raw exponent of `ldexpl(DBL_MAX, 1)`; `strtold` of `"0" "1.5" "-2.25" "1.7976931348623157e308" "4.9e-324" "1e-310" "inf" "nan"` | every value as expected; `ldexpl(DBL_MAX,1)` is finite in long double (exponent 1024) and narrows to inf; subnormals survive both ways | as planned |
| S7 qsort | both | `qsort` of 8 ints with a closure comparator (`sint32(pointer, pointer)`; the upcall writes a full `ffi_arg`, 8 bytes) | sorted | as planned |
| S7 foreign thread | both | `thread_sum(closure, 1000)`: a Rust-spawned thread calls `int64 -> 2x+1` | 1,000,000 | as planned (JVM attached the thread; no crash) |
| S7 100,000 calls | both | `thread_sum(closure, 100000)`; and 100,000 Java-side downcalls of `apply(closure, i)` | 10^10 both; Windows 16 ms / 53 ms, Linux 14 ms / 51 ms | as planned |
| S7 freed closure | both | closure id 3 called once (1005), `pyjvm_ffi_closure_free`, map entry removed, the Java upcall entered with id 3 (the freed code itself is never called) | return slot 0, one miss counted | as planned |
| S7 errno in a closure | both | closure flags=1, `errno_set(55)`, real errno 7, called through `apply` | the callback sees errno 55; real errno 7 afterwards | as planned |
| S7 GC | both | C thread calls a live closure 3,000,000 times while Java runs 40 x (2,000 allocations + `System.gc()`) | 9x10^12 (exact); 4,369 (Windows) / 6,741 (Linux) upcalls ran during the GC loop; upcall errors 0 | as planned |
| S8 | Windows | FFM `GetModuleHandleW("jvm.dll")` | non-zero | as planned |
| S8 | Linux | FFM `dlopen(NULL, RTLD_NOW)`; `dlsym(that, "strlen")` against the libc lookup; `dl_iterate_phdr` with an FFM upcall stub (confined arena) | non-zero; equal; returns 0, 18 objects, sees `libjvm.so` and `libpyjvm_ffi.so` | as planned |

Summary rows: Windows 47 checks, 0 differences (runs r1 and r2 identical). Linux 76 checks, 2 differences (packed arguments) plus the r1 crash (packed return).

## The packed-struct difference (Linux): a stop condition in letter

- Cause (read from the disassembly and the registers): under the SysV x86-64 ABI a struct with an unaligned field is class MEMORY, so Rust (and C) return `P5`/`P9` through a hidden pointer and pass them in memory. libffi 3.6.0 classifies a struct by its elements at *aligned* offsets (`classify_argument` aligns each element), so it uses registers: the callee took the first argument (9) as the result pointer. `pyjvm_ffi_struct_type`'s explicit size does not change this, because libffi does not know about packing.
- CPython 3.13-3.15 on the same machine behave exactly the same (same crash, same 6000), because they use libffi in the same way. So the plan's design reproduces the reference behaviour; it is not a bug of the helper.
- Plan text: "Stop conditions: ... S2 or S5 gives a wrong result". S5's packed row on Linux gives a wrong result. I did not choose a remedy. The lead / planner decides whether this is accepted as CPython parity (a documented difference, and no case passes a packed struct by value on Linux) or needs something else. Every other S5 row is right on both OSes.

## Not verified
- `crt-static` or a non-default linkage: not tried (1.3 fixes the default).
- The helper under the real runtime (`NativeLoader`), `PYJVM_CTYPES_TRACE`: ticket 3/4.
- Win64 `long double` (it is `double` there; nothing to test). Closures with struct arguments or results, and closures with float results: not tried.
- The errno "0 of 20,000" is one machine and one GC (G1, `-Xmx64m`); it shows no disturbance, it does not prove there is none.
- A glibc older than 2.38 (the built `.so` needs 2.38).
- `-p pyjvm-ffi` from `tools/native_build.py`: not run (ticket 3).

## Normal build time (for `env.md`, plan 2.2)
First build of `pyjvm-ffi` (with `libffi-sys` and `cc`) in a new target directory: **Windows about 2 s, Linux about 6 s** on this machine. By the 3x rule, a first build past about 6 s (Windows) or 18 s (Linux) on this machine should be looked at; the 900 s `timeout` stays the hard limit.
