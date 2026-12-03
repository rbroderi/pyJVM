# N5-remainder plan: `_codecs_iso2022` (iso2022_jp, _jp_1, _jp_2, _jp_2004, _jp_3, _jp_ext, iso2022_kr), byte-exact with CPython on 3.13 / 3.14 / 3.15

Written 2026-12-02 by a planning agent. Parent: `native_modules_plan.md` (phase N5) and the N5 note in `HANDOFF.md` (open item 5, 2026-11-17: 17 codecs done, `_codecs_iso2022` not). Branch `n5`, cut from the `c1` tip `20abda7`. Both OSes: the codecs are pure computation and must give identical bytes on Windows and Linux. No `Windows*` or `Posix*` file is expected in any N5 diff.

Executors: one implementer agent per ticket, of the tier on the ticket's "Implementer tier" line (never Fable). After an implementer reports, a Haiku agent reruns the ticket's acceptance commands and the mechanical checks (N5-min, W-min, methodsize, sweep, checklist items 1, 2, 7, 8) and hands the logs to the reviewer; then a fresh Opus agent reviews the diff (the ticket's checklist plus section 4) before the lead merges it as one local commit on `n5`. Every design choice is made here. An implementer who finds a fact that contradicts this plan stops and reports; they do not pick an alternative.

## 0. How this plan was checked (and what was not)

Measured on 2026-12-02 with **CPython only** (no pyJVM, no JVM), on Windows with `E:\pyjvm\.venv313` (3.13.18), `.venv314` (3.14.10), `.venv315` (3.15.2). Evidence is in `E:\pyjvm-work\n5\` (ticket 0 copies it to `work/n5/measure/`):
- `src\_codecs_iso2022.c`, `multibytecodec.c`, `multibytecodec.h`, `cjkcodecs.h`, `emu_jisx0213_2000.h`: CPython's C sources, taken with `git show HEAD:Modules/cjkcodecs/<file>` from `E:\cpython` (`5b28ebd`, v3.15.0rc2-150; the checkout is sparse, only `Lib` is on disk, but the objects are in git; the same holds for `~/cpython` in WSL). Tags `v3.13.18`, `v3.14.10`, `v3.15.2` exist for per-lane diffs.
- `probe1.py` -> `probe1-31x.txt` (441 lines per lane): initial and reset states, decoder state after 40 escape/shift sequences, 45 decode error rows with strict/replace/ignore/backslashreplace, pending overflow, the encoder's charset choice for 31 characters x 7 codecs, incremental encoder states, the pair-modifier lane behaviour, ten error handlers on encode for iso2022_jp / iso2022_kr / hz, StreamReader/Writer rows, and a SHA-256 per codec over every designation x 96 x 257 decode and every code point encode.
- `probe2.py` -> `probe2-31x.txt`: the shape of the tables to generate (which grids are identical, how many cells map), the 21 pair bodies with 12 followers each, state after a failed encode/decode, `setstate` validation rows.
- `cpy_counts.sh`: CPython's own tests on CPython 3.15.2 in WSL (corpus `~/cpython/Lib`): `test_codecencodings_iso2022` 95 tests (94 ok, 1 skipped), `test_multibytecodec` 36 (35 ok, 1 skipped: `test_subinterp`, no `_testcapi`), `test_codecencodings_jp` 133, `_cn` 76 (2 skipped), `_kr` 57, `_hk` 19, `_tw` 19.

Lane result: `probe1` and `probe2` are **identical on 3.14 and 3.15**; 3.13 differs only in the pair-modifier rows (3.5). One table set serves all lanes.

**Not verified** (flagged again where used):
- U1. **Nothing ran under pyJVM.** The four divergences of the existing layer listed in 3.7 (F3-F6) come from reading `CjkModule.java` and `_multibytecodec.py` against the C source and the CPython measurements. Ticket 1 confirms each under pyJVM before any ticket fixes it.
- U2. Linux CPython was not probed (only the test counts). Ticket 1 reruns both probes in WSL on three lanes; the outputs must equal the Windows ones byte for byte.
- U3. The current pyJVM results of `test_multibytecodec` and the `test_codecencodings_*` modules are unknown (ticket 0 measures them; they are the before counts for ticket 7).
- U4. Sweep run time (3.6) and the size of `iso2022.bin` (estimate 150-250 KB; the 16 existing `.bin` total 707 KB) are estimates.
- U5. A decoder whose state was forced with `setstate` to a charset outside the codec's designation list makes CPython read past its designation array (release builds have no sentinel check, `_codecs_iso2022.c:535-543`): undefined behaviour, **not matched and never tested**. pyJVM reports an illegal sequence of one byte.
- U6. The CPython test corpus is 3.15 only (it does not import on 3.13: measured), so CPython's own tests are rerun on the 3.15 lane only, as in C1 ticket 18.

## 1. Design

### 1.1 What exists and what is new
- Exists and stays: `CjkCodec.java` (engine base, `Stateless` table codec, registry `forName`), `CjkStateful.java` (`create(name)`; `Hz`), `CjkModule.java` (`_cjkcore`: `has`, `decode`, `encode` with the Java error-handler loop), `CjkSource.java`, `cjk/_multibytecodec.py` (object layer), `cjk/_codecs_iso2022.py` (`getcodec` already calls `_c.make_codec`, which raises `LookupError` only because `_c.has(name)` is false), `tools/cjk_gen.py`, `cjk_tables.py`, `cjk_check.py`, `CjkCheck.java`, case `codecs_cjk_basic`. Registration is complete: `ImportSupport.java:37,86`, `compiler.py:61`, `CjkSource` already list `_codecs_iso2022`; `pyjvm315/cli.py:36` copies every `cjk/*.bin` and `*.py`. **No shared registration file changes in N5.**
- New: `runtime/pyjvm315/runtime/CjkIso2022.java` (the engine, one class for all seven codecs), `runtime/pyjvm315/runtime/cjk/iso2022.bin` (generated), cases `codecs_iso2022_basic`, `codecs_iso2022_incremental`, `codecs_iso2022_stream`, `tests/test_cjk_sweep.py`.

### 1.2 Tables: generated from CPython's iso2022 codecs, one new file
Charsets needed and where their data comes from:

| Charset (mark) | Used by | Source |
| --- | --- | --- |
| JIS X 0208 (`$B`, and `$@` = the same table in CPython) | all six JP | new grid in `iso2022.bin` |
| JIS X 0212 (`$(D`) | jp_1, jp_2, jp_ext | new grid |
| KS X 1001 (`$(C`, `$)C`) | jp_2, kr | new grid |
| GB 2312 (`$A`) | jp_2 | new grid |
| JIS X 0213:2000 plane 1 (`$(O`) | jp_3 | new grid (25 cells decode to two code points) |
| JIS X 0213:2004 plane 1 (`$(Q`) | jp_2004 | new grid (25 pairs) |
| JIS X 0213 plane 2 (`$(P`) | jp_2004, jp_3 | new grid (measured identical for both) |
| JIS X 0201 Roman (`(J`), Katakana (`(I`) | `(J`: jp, jp_1, jp_2, jp_ext; `(I`: jp_ext | new grids (96 and 63 cells; tiny) |
| ISO 8859-1 / 8859-7 high half (G2: `.A`, `.F`) | jp_2, decode only | code: the two formulas of `_codecs_iso2022.c:403-417, 426-436` |

The same mappings are *inside* existing files (`euc_jp.bin` holds JIS X 0208 and 0212, `cp949.bin` KS X 1001, `gb2312.bin` GB 2312, `euc_jisx0213.bin` / `euc_jis_2004.bin` the 0213 planes), but **they are not reused**: extracting them needs rules that cannot be checked except by the sweep (`euc_kr.bin` hides the cell A4D4 behind the 8-byte make-up marker; the JIS X 0213:2000 emulation removes ten 2004 characters; U+FF3C; the pair rules; which half of `jisxcommon` is 0208). Instead `tools/cjk_gen.py` gets a mode that probes CPython's iso2022 codecs themselves, like the existing mode probes the stateless codecs. Measured shape: 27 (codec, designation) grids collapse to **10 distinct** ones; no cell outside 0x21-0x7E x 0x21-0x7E maps for a two-byte set (the generator asserts it), so a two-byte grid is 94 x 94. Encode maps per codec (code points mapped: jp 6881, jp_1 12947, jp_2 18600, jp_2004 11207, jp_3 11197, jp_ext 13010, kr 8226) record for each code point the designation index and the code; the pair list (25 pairs, 21 bodies, the same for jp_2004 and jp_3 apart from the designation) is separate.

`iso2022.bin` (same container as the others: zlib stream of LEB128 varints, version varint first): pair list; grid count, then each grid (`width`, cells delta-coded; a cell is -1, a code point, or `COMBO + pair index`); codec count, then per codec: name, flags, designation list (`mark`, `plane`, `width`, grid id), single encode map (`cp`, designation index, code), pair encode map (`body`, `modifier`, designation index, code). Flags and designation lists are typed into the generator from `_codecs_iso2022.c:1088-1128` (3.2) and the generator **asserts** them against the probe (each mark's escape is accepted, every other `ESC ( x`, `ESC $ x`, `ESC $ ( x`, `ESC $ ) x`, `ESC . x` is rejected, the encoder's escape for each code point names a listed designation).
The file is generated once, on the 3.15 lane; the compressed bytes depend on the lane's zlib build (measured: sizes differ by a few bytes between 3.13 and 3.15 for equal content), so "identical on all lanes" is checked on the **decompressed** stream.

### 1.3 The engine `CjkIso2022` (a literal port)
One class, parametrised by the codec record of `iso2022.bin`. It ports, line for line, `ENCODER_INIT`, `ENCODER_RESET`, `ENCODER`, `DECODER_INIT`, `DECODER_RESET`, `iso2022processesc`, `iso2022processg2` and `DECODER` of `_codecs_iso2022.c:159-568`; only `dsg->decoder` / `dsg->encoder` become table lookups. No Python dependency (so `CjkCheck` can run it). State is the packed `c[8]`, little-endian, in the `long` the engine already uses: `G0 = st & 0xFF`, `G1 = st >> 8 & 0xFF`, `G2 = st >> 16 & 0xFF`, flags `= st >> 32 & 0xFF` (`F_SHIFTED` 1, `F_ESCTHROUGHOUT` 2); a double-byte charset has bit 0x80 set in its mark byte. Points a reader would not guess (all measured, 3.3-3.5):
- Decoder order per byte: ESC-throughout mode first; then `ESC` (needs 2 bytes; `( ) $ . &` start a designation scan of at most 16 bytes, `N` with `USE_G2` is the single shift and needs 3 bytes, anything else emits ESC and enters ESC-throughout until a byte in `A-Z` or `@`); `SI` / `SO` (shift state unless `NO_SHIFT`, where they are plain characters); `LF` (clears the shift, emits LF); other C0 bytes pass through; a byte >= 0x80 is illegal (1); otherwise the byte is looked up in G1 (shifted) or G0. In a two-byte set **the second byte is not inspected before the lookup**: `ESC`, `LF` or a byte >= 0x80 there is part of an illegal two-byte sequence.
- The escape scan returns "too few" while it has not seen a terminator and the input ended; 16 bytes without a terminator is an illegal sequence of **one** byte (the ESC; the rest is then decoded as text). `ESC & @ ESC $ B` (`USE_JISX0208_EXT`) is one six-byte designation of JIS X 0208. A recognised but undesignated charset is illegal with the escape's full length.
- `ESC N x` with G2 holding a charset other than ASCII, ISO 8859-1, ISO 8859-7 (reachable: `ESC . J` in jp_2) is `MBERR_INTERNAL`: **`RuntimeError("internal codec error")` for every error handler**.
- Encoder: a character below 0x80 first returns G0 to ASCII (`ESC ( B`), **then** drops the shift (`SI`); `ENCODER_RESET` does it in the other order (`SI`, then `ESC ( B`). A G1 designation (`ESC $ ) C`) is written once and survives resets; `SO` is written per run. The encoder never chooses `$@`, ISO 8859-1 or ISO 8859-7 (their encoders are the same as an earlier entry, or dummies).
- Pairs (jp_2004, jp_3): a pair body as the last available character returns "too few" unless flushing; with a follower the pair map is tried, else the single map. The lane rule for the follower is in 3.5.

### 1.4 Engine and module API changes (ticket 3 makes all of them; later tickets do not change signatures)
`CjkCodec`:
- `long decInit()`, `long encInit()` (default 0; iso2022: 0x424242 and 0x4242), `long decReset(long st)` (default: unchanged; Hz: clear byte 0; iso2022: G0 = ASCII, clear `F_SHIFTED`, keep G1, G2 and `F_ESCTHROUGHOUT`), `void encReset(Bytes out, long[] st)` (today's `flush`).
- `enc(..., boolean flush, ...)`: the existing `fin` parameter, renamed; `encode(c, pos, flags, st, out)` takes `FLUSH = 1`, `RESET = 2` and calls `encReset` only with `RESET` (today `fin` does both).
- `dec` may return `INTERNAL` (`Integer.MIN_VALUE`); `decode` then sets `Res.reason = "internal"` and `CjkModule` raises `RuntimeError("internal codec error")` before looking at the handler.
- `static boolean pairTrunc16`: the 3.13 follower rule (3.5); set by `CjkModule` from `LangVersion` (`!atLeast(3, 14)`) and by `CjkCheck` from an argument. Used by `Stateless.enc` and `CjkIso2022`.

`_cjkcore`:
- `decode(name, data, errors, mode, cell)` -> `(text, consumed)`, mode 0 non-final, 1 final stateful (the final incomplete error is handled once, the rest stays pending: ticket 6b), 2 one-shot (loops, as `MultibyteCodec_decode`); `encode(name, text, errors, flags, cell)` -> `(bytes, consumed)`. `cell` is a Python list `[state, tail]`: Java reads `cell[0]`, and **writes the state back in a `finally`, also when it raises**; `cell[1]` is set to `True` when the exception comes from the final "incomplete" branch (the object layer needs both, 3.7 F4).
- `init(name, "d" | "e")` -> initial state; `decreset(name, state)` -> state; `encreset(name, cell)` -> bytes.
- The encode loop calls the handler-less paths as CPython does: `replace` encodes `"?"` with flags 0 and writes a raw `?` if that fails; a handler's `str` result is encoded strictly with `FLUSH` only (**no reset**); a handler's `bytes` result is copied.

### 1.5 Object layer (`cjk/_multibytecodec.py`, ticket 6)
Rewritten after `multibytecodec.c` for the paths listed in 3.7: initial state from `_c.init`, `reset()` through `decreset` / `encreset`, state and pending after an exception, the pending-overflow errors, `setstate` validation, the `StreamReader._iread` loop (`multibytecodec.c:1448-1545`) and `StreamWriter.reset` (`:1857-1895`). The classes stay Python source (subclassable), as decided in N5.

### 1.6 Out of scope
`test_codecmaps_*` (they download mapping files: never run, 2.3); a JDK-charset backend (the JDK's ISO-2022-JP differs from CPython's: for one, CPython's iso2022_jp cannot encode half-width katakana); CNS 11643 (`REGISTRY_CNS11643_*` is unused in CPython); subinterpreter tests.

## 2. Environment and workflow

### 2.1 Trees
- Repo `E:\pyjvm`, branch `n5`. Slots A and B: Windows worktrees `E:\pyjvm-work\wt-n5-A`, `wt-n5-B` and WSL clones `~/pyjvm-n5-A`, `~/pyjvm-n5-B` (made by the lead as for C1: `git clone` of the Windows repo with remote `win`, `.venv313/314/315` linked to those of `~/pyjvm-n0`). A ticket works on a branch `n5-tN` cut from the current `n5` in its slot. One local commit per ticket, made by the lead after review. **Never pushed.**
- Scratch: `E:\pyjvm-work\n5\tN\` and `~/pyjvm-work/n5/tN/`. Sweep dumps, compiled classes and generated tables go there, never into the repo tree (except the final `iso2022.bin`).

### 2.2 Rules for every ticket
N0 2.2, N3 2.2 and C1 2.2 apply (WSL commands as script files, reviewer gets ticket text + diff + logs, "not run" said explicitly, gates in their own session with stdin from `/dev/null` and SIGHUP/SIGQUIT reset). For N5:
- **Python only through uv** on Windows (`uv run --no-project --python E:\pyjvm\.venv315\Scripts\python.exe ...`, or the lane's venv interpreter by full path where the helper scripts already do so); never bare `python`/`pip`. In WSL the lane venvs `~/pyjvm-n5-X/.venv31x/bin/python`.
- **Never write files through the Bash tool** (no heredocs, `cat >`, `tee`, redirected `echo`); use Write/Edit, or a `.py`/`.sh` written with Write. Avoid backslashes in Bash commands. From Git Bash call WSL as `MSYS_NO_PATHCONV=1 wsl -e bash /mnt/e/...script.sh` and filter lines containing "bogus".
- **Every long run has a timeout** (`pytest --timeout 120` where pytest-timeout is installed and/or an overall `timeout N`); a run past 3x its normal time is hung: stop it and find the stuck test. **Never two full suites at once on the same checkout.** Every JVM run takes a run-lock slot (`work/n0/run_lock.sh`, `RunLock.ps1`; the helper scripts do it). CPython-only runs (generator, the CPython half of the sweep) need no lock; the Java half of the sweep is a JVM run and takes one.
- **Gates** (existing scripts, reused):
  - **N5-min (Linux, per ticket):** `KMIN_STEPS="javac methodsize new lmin" PYJVM_TREE=~/pyjvm-n5-X bash work/c1/kmin.sh <new cases> codecs_cjk_basic io_codecs_basic str_strip_codecs` (javac `--release 25`, `python -m pyjvm315.methodsize --runtime` = 0 methods over 8000 bytes, the listed cases alone on three lanes, N3's L-min, which contains `encoding_defaults`). The `core` and `old` steps of K-min are left out: no N5 ticket touches core semantics. If a ticket edits a file outside the `Cjk*` set, it runs the full K-min.
  - **W-min (Windows, per ticket):** `work\c1\wmin.ps1 -Tree E:\pyjvm-work\wt-n5-X -NewCases '<new cases>,codecs_cjk_basic'` (javac, methodsize, `tests/test_import_runtime.py`, the 14 Windows cases). The N5 cases are portable: they must **pass** on Windows.
  - **Sweep (per ticket, both OSes, three lanes):** `tools/cjk_check.py` for the codecs the ticket names; zero differences.
  - **N5-full (ticket 8 only):** C1's C-full: Linux `E:\pyjvm-work\c1\cc\lfull.sh` + `gate_step.sh` on `~/pyjvm-n5-A`, Windows `E:\pyjvm-work\c1\cfull\wfull.ps1` on `wt-n5-A` (pytest, methodsize, full conformance on three lanes, strict lane on Linux), exclusive lock, compared by case name with `compare.py` against `work/c1/baseline_cases.tsv` plus the C1 final (`work/c1/checkpoint_final.md`: Linux 3.15 450/3/3, 3.14 436/2/18, 3.13 426/3/27, strict 808 PASS, pytest 244/3; Windows 453/0/3, 438/0/18, 428/1/27, pytest 138/112; the 3.13 `threading_imports` race is known).
- **Every new case and pytest is first run alone under `timeout 300`**, three times on 3.15, before it joins a set.
- **Implementers do not edit `HANDOFF.md`** (append-only, the lead appends the dated entry from the report) and **do not commit**. No jars or class files in a diff.
- Method size: tables are data in `iso2022.bin`; no generated `switch` in Java.

### 2.3 SAFETY
1. **No network.** Nothing in N5 needs it. `test_codecmaps_*` and anything needing the `urlfetch` or `network` resource are never run; CPython tests run through `tools/run_cpython_test.py` with `work/c1/regrtest_guard.py` (it refuses both resources).
2. **The 16 existing `.bin` files are not regenerated.** The generator's new mode writes only `iso2022.bin` and only into the `OUTDIR` it is given, which is a scratch directory; the implementer copies the one file into the repo. `git status` after ticket 2 shows exactly one new file under `cjk/`. A reviewer rejects a diff that changes an existing `.bin`.
3. **Disk and memory.** A sweep dump is hundreds of megabytes per codec: dumps go to scratch, only for the codec being debugged, and are deleted when the ticket is reviewed (only files the ticket created; no recursive delete above `E:\pyjvm-work\n5\tN` or `~/pyjvm-work/n5/tN`). The Java half runs with the default heap; an inputs file is streamed, not loaded.
4. **Time.** Sweeps under `timeout 1800` per codec and lane; cases under `timeout 300`; pytest with a per-test timeout; CPython-test reruns with `--timeout 1800` inside an outer `timeout 3700`. One JVM run per slot at a time; never two full suites on one checkout; do not shut down WSL.
5. **Error handlers registered by tests** use names starting `n5.` and never replace a builtin handler name (`codecs.register_error` is process-global).
6. Streams in cases and tests are `io.BytesIO`; no file outside a `tempfile` directory is written.
7. A reviewer rejects a diff that violates 1 or 2 without running it.

### 2.4 Common brief for every N5 implementer (`E:\pyjvm-work\n5\brief_common.md`; ticket 0 writes this file with this text)
- Spec: `work/n5_plan.md`: read sections 1, 2 (**2.2 rules, 2.3 SAFETY**), 3, 4 and your ticket in section 5. Reference: `work/n5/measure/` (C sources in `src/`, `probe1-31x.txt`, `probe2-31x.txt`). Latest state: the end of `HANDOFF.md`.
- You own exactly the files your ticket lists. Do not edit `ImportSupport.java`, `CjkSource.java`, `compiler.py`, `HANDOFF.md`, an existing `.bin`, or another ticket's file; if you need a change elsewhere, stop and report.
- Work in your slot (worktree `E:\pyjvm-work\wt-n5-X`, WSL clone `~/pyjvm-n5-X`, scratch `E:\pyjvm-work\n5\tN\`). Do NOT commit or push. Move your diff to WSL as a patch (N3 2.4: `git add -N <new files>; git diff --binary --output=E:/pyjvm-work/n5/tN/tN.patch; git reset`, then `git apply` in the clone; `--binary` because of `iso2022.bin`).
- Python only through uv / the lane venvs; never bare python or pip. Never write files through the Bash tool (Write/Edit only; scripts as files); avoid backslashes in Bash commands.
- Every long test or build run gets a timeout (per-test and/or overall); past 3x its normal time it is hung: stop it. Never run two full suites at once on the same checkout. Every JVM run takes a run-lock slot.
- Both OSes must behave identically; no `Windows*` or `Posix*` file changes; Windows must never load a `Posix*` class.
- No jars or class files in the diff. No method over 8000 bytes (`python -m pyjvm315.methodsize --runtime`): tables are `.bin` data.
- Report under 400 words: files changed, what each acceptance item showed (counts per lane and OS), deviations and why, anything not done or not verified, and the dated HANDOFF entry text.

### 2.5 Order
| Wave | Slot A | Slot B | Then |
| --- | --- | --- | --- |
| A | T0 baseline (sonnet), then T2 tables (sonnet) | T1 spike (sonnet) | merge T0, T2; lead reads T1's findings and fills section 7 |
| B | T3 engine, API, kr + jp (opus) | | merge |
| C | T4 jp_1, jp_2, jp_ext (sonnet), then T5 jp_2004, jp_3, pairs (sonnet) | T6 object layer (opus) | merge T4, T6, T5 one by one; rerun the three N5 cases on the merged tree |
| D | T7 sweep pytest, CPython tests (sonnet) | | merge |
| E | T8 docs and N5-full (sonnet), alone | | |

T4/T5 own the engine and the checker; T6 owns the Python layer and the cases: disjoint files, so C runs in parallel.

## 3. Reference data (measured on CPython 3.13.18 / 3.14.10 / 3.15.2 unless marked; `probe1-31x.txt`, `probe2-31x.txt`)

### 3.1 State layout
- Decoder `getstate()` is `(pending bytes, int)`, the int = `c[0..7]` little-endian. Initial, all seven codecs: `(b'', 0x424242)` (G0 = G1 = G2 = `'B'`). After `ESC $ B`: `0x4242c2`; `ESC $ @`: `0x4242c0`; `ESC ( J`: `0x42424a`; `ESC ) J` on jp: `0x424a42` (accepted, G1, unused); jp_2 `ESC . A`: `0x414242`, `ESC . F`: `0x464242`, `ESC $ ( C`: `0x4242c3`, `ESC $ A`: `0x4242c1`; jp_2004 `ESC $ ( Q`: `0x4242d1`, `ESC $ ( P`: `0x4242d0`; jp_3 `ESC $ ( O`: `0x4242cf`; jp_ext `ESC ( I`: `0x424249`; kr `ESC $ ) C`: `0x42c342`, then `SO`: `0x10042c342`, then `0x30 0x21 LF`: text `'가\n'`, state `0x42c342`; kr `ESC $ ( C` and `ESC $ C`: `0x4242c3` (G0; then `0x30 0x21` decodes without a shift); kr bare `SO`: `0x100424242`; `ESC x` (unknown): text `'\x1bx'`, state `0x200424242`, cleared by the next `A-Z` or `@`.
- Decoder `reset()`: kr `0x10042c342` -> `0x42c342`; jp_2 `0x2004142c2` -> `0x200414242`. Pending is dropped. `decode(final=True)` does **not** reset (`0x4242c2` stays).
- Encoder `getstate()` is one int: byte 0 = length of the pending text in UTF-8, then those bytes, then `c[0..7]`. Initial: `0x424200`. jp after `'あ'`: `0x42c200`; after `'¥'`: `0x424a00`; kr after `'가'`: `0x10000c34200`, after `'a'`: `0xc34200`; jp_2004 after `'か'` (pending): `0x42428b81e303`. Encoder `reset()`: kr `0x10000c34200` -> `0xc34200` (G1 kept: the next `'가'` gives `0e 30 21` without the designation), pending dropped, nothing returned.
- `setstate` errors, decoder: state int negative -> `OverflowError("can't convert negative int to unsigned")`; >= 2**64 -> `OverflowError("int too big to convert")`; pending longer than 8 -> `UnicodeDecodeError(..., 0, len, "pending buffer too large")`; `('', 0)` or a 1-tuple -> `TypeError("setstate(): illegal state argument")`; non-tuple -> `TypeError("setstate() argument must be tuple, not int")`. Encoder: negative / wider than 17 bytes -> the same two `OverflowError`s; length byte > 8 -> plain `UnicodeError("pending buffer too large")`; pending not valid UTF-8 -> the `utf-8` codec's `UnicodeDecodeError` (strict, so no surrogates); non-int -> `TypeError("setstate() argument must be int, not bytes")`.

### 3.2 Configurations (`_codecs_iso2022.c:1088-1128`; order = the encoder's choice order)
| Codec | Flags | Designations in order: charset (escape, plane, width) |
| --- | --- | --- |
| iso2022_kr | none (SO/SI active) | KS X 1001 (`$)C`, G1, 2) |
| iso2022_jp | NO_SHIFT, JISX0208_EXT | JIS X 0208 (`$B`, G0, 2); JIS X 0201 Roman (`(J`, G0, 1); JIS X 0208-1978 (`$@`, G0, 2) |
| iso2022_jp_1 | same | 0208; JIS X 0212 (`$(D`); 0201 Roman; 0208-1978 |
| iso2022_jp_2 | same + USE_G2 | 0208; 0212; KS X 1001 (`$(C`, **G0**); GB 2312 (`$A`); 0201 Roman; 0208-1978; ISO 8859-1 (`.A`, G2, decode only); ISO 8859-7 (`.F`, G2, decode only) |
| iso2022_jp_2004 | NO_SHIFT, JISX0208_EXT | 0213:2004 plane 1 **pairs only** (`$(Q`); 0208; 0213:2004 plane 1; 0213 plane 2 (`$(P`) |
| iso2022_jp_3 | same | 0213:2000 plane 1 pairs only (`$(O`); 0208; 0213:2000 plane 1; 0213 plane 2 |
| iso2022_jp_ext | same | 0208; 0212; 0201 Roman; JIS X 0201 Katakana (`(I`); 0208-1978 |

Escapes written by the encoder: one-byte set `ESC ( F`; JIS X 0208 `ESC $ B`; other two-byte G0 sets `ESC $ ( F`; G1 `ESC $ ) F` (or `ESC ) F`). The decoder also accepts the three-byte form `ESC $ F` and the four-byte forms for **any** designated two-byte mark (`ESC $ ( B`, `ESC $ D`, `ESC $ C` ...), `ESC ) F` on every codec, and `ESC ( B` / `ESC ) B` / `ESC . B` (ASCII) everywhere `(`, `)`, `.` are accepted.

### 3.3 Charset choice, measured (hex; every result ends with the reset `1b 28 42`, or `0f` for kr, omitted here)
`'あ'`: all JP `1b2442 2422`; kr `1b242943 0e 2a22`. `'¥'` U+00A5: jp/jp_1/jp_2/jp_ext `1b284a 5c`; jp_2004/jp_3/kr unencodable. `'ｱ'` U+FF71: only jp_ext (`1b2849 31`). `'丂'` U+4E02: jp_1/jp_2/jp_ext `1b242844 3021`; jp_2004/jp_3 `1b242850 2122`; jp unencodable. `'é'`: `1b242844 2b31` in jp_1/jp_2/jp_ext (JIS X 0212, **not** ISO 8859-1), `$(Q 295f` / `$(O 295f` in jp_2004/jp_3. `'가'`: jp_2 `1b242843 3021`. `'啊'` U+554A: jp_2 `1b242844 3559` (JIS X 0212 wins over GB 2312). `'∥'` U+2225: jp_2 `1b242843 212b` (KS X 1001), jp_2004 `1b242851 2254`, **not** in JIS X 0208 here. `'＼'` U+FF3C: `1b2442 2140`. jp_2004 prefers JIS X 0208 over plane 1 for a character in both (`'あ'` is `$B`), and JIS X 0213:2000 lacks what 2004 added (U+4FF1, U+525D: jp_2004 only). Lone surrogates and U+0080-U+00FF without a mapping are unencodable (error 0:1).
Sequences: jp `'あ' 'a' '¥' 'あ'` incremental = `1b2442 2422 | 1b2842 61 | 1b284a 5c | 1b2442 2422 | final 1b2842`; kr `'가a가\n가'` = `1b242943 0e 3021 0f 61 0e 3021 0f 0a 0e 3021 0f`; kr `'x가'` = `78 1b242943 0e 3021 0f` (no header at the start of output).

### 3.4 Decode errors (start:end reason; `probe1` section D has 45 rows with replace/ignore/backslashreplace)
`61 80 62`: 1:2 illegal. `ESC $ B 21` (final): 3:4 incomplete. `ESC $ B 7f 21`, `20 21`, `21 1b`, `21 0a`: 3:5 illegal. `ESC $ ( D` on jp: 0:4 illegal; `ESC ( I` on jp: 0:3 illegal; `ESC $` final: 0:2 incomplete; `ESC` final: 0:1 incomplete; `ESC $` + 13 non-terminators (15 bytes) final: 0:15 incomplete; + 14 or more: 0:1 illegal and the rest decodes as text. `ESC & @ ESC $ B 30 21`: `'亜'`; `ESC & @ ESC $ A`: 0:6 illegal; `ESC & @ a` final: 0:4 incomplete; `ESC & A`: 0:3 illegal. jp_2: `ESC . A ESC N i` -> `'é'`; `ESC . A ESC N e9`: 3:6 illegal; `ESC N e1` (G2 ASCII): 0:3 illegal; `ESC . F ESC N a ESC N 24`: `'α'` then 6:9 illegal; `ESC . A ESC N` final: 3:5 incomplete; `ESC ( A a`: 3:4 illegal (ISO 8859-1 in G0 decodes nothing); `ESC . J ESC N a`: `RuntimeError: internal codec error` (all handlers); `ESC - A`: text `'\x1b-A'`. kr: `0e 30 21` without a designation: `'0!'`; `ESC $ ) C 0e 30 21 0a 30 21`: `'가\n0!'`; `ESC $ ) C 0e 7e 7e`: 5:7 illegal; `ESC ( J`: 0:3 illegal; `ESC $ ) A`: 0:4 illegal. jp: `0e 0f` are plain characters.
Incremental: a non-final call that would leave more than 8 bytes pending raises `UnicodeDecodeError(codec, whole input including old pending, 0, len, "pending buffer overflow")` (`ESC $ 1234567`, 9 bytes); 8 bytes are kept. `StreamReader.read(n)` raises the same.

### 3.5 Pairs and the one lane difference
Bodies (21): U+00E6, 0254, 0259, 025A, 028C, 02E5, 02E9, 304B, 304D, 304F, 3051, 3053, 30AB, 30AD, 30AF, 30B1, 30B3, 30BB, 30C4, 30C8, 31F7. jp_2004: `'か゚'` = `1b242851 2477`; `'か'` alone = `1b2442 242b`; `'か' + 'あ'` = `1b2442 242b 2422`; `'か' + U+0300` = `1b2442 242b 1b242851 2b5c`; `'æ̀'` = `1b242851 2b44`; `'æ'` alone = `1b242851 295c`; `'か\x00'` = `1b2442 242b 1b2842 00` (a NUL is never a modifier, all lanes). Incremental: `encode('か')` returns `b''` with the body pending; `encode('', True)` then gives `1b2442 242b 1b2842`.
**Follower rule.** 3.14 and 3.15: the follower matches only if it is <= U+FFFF and the pair exists. **3.13** (`cjkcodecs.h` `find_pairencmap(ucs2_t, ucs2_t)`): the follower is truncated to 16 bits after the "is it NUL" test, so `'か' + U+1309A` encodes as the pair (`2477`) and `'か' + U+10000` (truncates to 0) encodes as the body alone **and consumes both characters** (`1b242851 242b`: through the pairs-only designation). On 3.14+ both are an error at 1:2. The same holds for the existing `euc_jisx0213`, `euc_jis_2004`, `shift_jisx0213`, `shift_jis_2004` (measured: `a4f7` / `a4ab` on 3.13, error on 3.14+), and (ticket 1 (b), lead decision 2026-12-02) for the existing **`big5hkscs`** (`_codecs_hk.c`: 3.14 added `c2 <= 0xffff`; on 3.13.18 `'Ê\U00010304'` gives `8862`, `'Ê\U0001030c'` `8864`, `'ê\U0001030c'` `88a5`, both characters consumed; 3.14+ raise at 1:2; `U+00CA U+10000` raises on every lane). Ticket 5 applies `pairTrunc16` to big5hkscs too and adds its followers (each modifier + 0x10000, U+10000) to its sweep.

### 3.6 Sweep (extension of `tools/cjk_check.py` / `tools/CjkCheck.java`)
New protocol for the stateful sweeps: the Python side writes an **inputs file** (one `<mode> <payload>` per line) into scratch, computes its results with the running CPython, and runs `CjkCheck <codec> --inputs FILE [--trunc16] [DUMP]`, which reads the same file; both print a SHA-256 over their result lines (and the lines with `--dump`). The domain is defined once, in Python. Modes: `d` decode final strict (text or `e<start>,<end>,<i|c|x>`; `x` = internal error); `r` decode final with replace; `n` decode non-final through the incremental decoder (text, pending hex, state); `e` encode whole string strict; `q` encode with replace; `f` encode non-final through the incremental encoder (bytes, pending, state). `--trunc16` is passed when the running CPython is 3.13.
Decode domain per codec: every 1- and 2-byte string; `ESC a b` and `ESC $ a b` for all a, b; `ESC & @ a b` and `ESC & @ ESC $ a`; `ESC $` + k filler bytes with and without a terminator for k = 0..20; `ESC x` + every 2-byte string (ESC-throughout); for every accepted designation prefix P (3.2, all accepted forms; kr also `P SO` and `P SO .. SI`): `P a` and `P a b` for all a, b, and `P a b c` for b, c in a fixed 16-byte set when `P a` is incomplete; with `USE_G2`, for G in (none, `ESC . A`, `ESC . F`, `ESC . B`, `ESC . J`): `G ESC N a` and `G ESC N a b`. Each in modes `d`, `r`, `n`.
Encode domain: every code point alone (`e`, `f`); for every code point c: `X c`, `c a`, `c c` with X = `'あ'` (JP) or `'가'` (kr, jp_2) (`e`); every pair body x (every pair modifier, each modifier + 0x10000, U+0000, U+10000, U+20000, `a`, `'あ'`, the body, U+1F600, U+D800) in `e`, `f`, `q`; 2000 fixed mixed strings in `q`.

### 3.7 Findings about the existing layer (F1, F2 measured; F3-F6 from reading, U1)
- F1. Initial state is not 0 for iso2022 (3.1); `_multibytecodec.py` starts every object at 0 and `reset()` sets 0.
- F2. `CjkCodec.Stateless.enc` matches a pair follower exactly: wrong on the 3.13 lane for the four JIS X 0213 codecs (3.5). `cjk_check.py` does not sweep followers above U+FFFF, so its "zero differences" did not see it.
- F3. `CjkModule.replacement` encodes a handler's `str` with `fin = true`, which also writes the reset; CPython does not reset there (measured on hz: handler returning `'あ'` inside a run gives `7e7b 2422 2422 2422 7e7d` for `'あ😀あ'`, one run).
- F4. After an exception CPython keeps the **codec state as changed up to the error** and, for the decoder, **drops the pending bytes** (measured: `decode(ESC $ B 30)` then `decode(80)` raises at 0:2 on `30 80`, afterwards `getstate() == (b'', 0x4242c2)`); the encoder restores its old pending text but keeps the new state (`'か'` pending, then U+1F600: state `0x42c28b81e303`). Only the final "incomplete" error restores the decoder's old pending. The Python layer keeps both unchanged today.
- F5. `MultibyteStreamWriter.reset()` writes only if text is pending (measured: after `write('あ')`, `reset()` adds nothing); today it encodes `""` with `final`, which writes the reset sequence for hz.
- F6. No "pending buffer overflow" check; `setstate` masks instead of raising and raises `UnicodeEncodeError` where CPython raises `UnicodeError`; `StreamReader._iread` passes `final` only at EOF (CPython also treats `read()` without a size as final) and keeps the size hint on retry (CPython retries with 1).

## 4. Review checklist that applies to every ticket (Opus)
1. **Ownership.** The diff contains only files the ticket owns; no `Windows*`/`Posix*` file, no `ImportSupport`/`CjkSource`/`compiler.py`, no existing `.bin`, no jar or class file, no `HANDOFF.md`.
2. **Tables are generated.** `iso2022.bin` equals a fresh generator run (decompressed stream compared); nothing in Java is a typed-in mapping except the two ISO 8859 formulas and the JIS X 0201 cells that come from the grid.
3. **Port fidelity.** For each engine path the reviewer reads the C function beside the Java (`work/n5/measure/src/`): byte order of escapes, `SI` vs `ESC ( B` order in encode and in reset, the scan limit 16, "too few" vs illegal lengths, the second byte not being inspected.
4. **State.** Packed layout of 3.1; init/reset values; the state is written back when an exception leaves `_cjkcore`.
5. **Lanes.** The only lane switch is `pairTrunc16` (3.13); nothing else is version-gated.
6. **No placeholders.** A codec not yet enabled raises `LookupError("no such codec is supported.")`; nothing returns approximate bytes.
7. **Sweep logs** exist for every codec the ticket names, on three lanes and both OSes, and say zero differences; the counts in the report match the logs.
8. **Gates.** N5-min and W-min logs exist; methodsize 0 over 8000; each new case ran alone under `timeout` three times first; the 17 older codecs still sweep clean when the ticket touched `CjkCodec`, `CjkModule` or `_multibytecodec.py`.
9. **SAFETY 2.3** items 1, 2, 5 read in the diff.

## 5. Tickets

### Ticket 0. Evidence, brief, baseline (no runtime change)
Implementer tier: **sonnet**. Wave A. Owns: `work/n5/**`, `E:\pyjvm-work\n5\brief_common.md`.
Do:
1. Check that branch `n5` and the slots of 2.1 exist (the lead makes them) and that `conf_cases.sh` / `run_cases_n0.ps1` run `codecs_cjk_basic` from a slot tree.
2. Commit under `work/n5/measure/`: `probe1.py`, `probe2.py`, the six `probe*-31x.txt`, `cpy_counts.sh`, and `src/` (the five C files, unedited, with a `README` line naming commit `5b28ebd` and the PSF licence; check `tests/test_licenses.py` accepts the directory, else keep `src/` in scratch and commit only a file listing the `git show` commands).
3. `work/n5/baseline.md`: (a) the failing set today, per lane and OS: a script that for each of the seven names calls `_codecs_iso2022.getcodec`, `codecs.lookup`, `"".encode(name)` and `import encodings.<name>` and prints the exception (expected: `LookupError: no such codec is supported.` 7 x); (b) the 14 `encodings.iso2022_*` rows of `STDLIB_STATUS.md` (lines 147-153 and 287-293) quoted; (c) on the Linux 3.15 lane, through `tools/run_cpython_test.py` with `work/c1/regrtest_guard.py`, the per-test results of `test_codecencodings_iso2022`, `test_multibytecodec`, `test_codecencodings_jp/_cn/_kr/_hk/_tw` and `test_codecs` (CPython counts in section 0; record match/differ counts and the differing ids); (d) the gate baseline: C1 final (`work/c1/checkpoint_final.md`, tree `d45f12d`; `20abda7` adds documents only: show `git diff --stat d45f12d 20abda7 -- runtime pyjvm315 tests tools` is empty or list what it contains).
4. Write `brief_common.md` with the text of 2.4.
Acceptance: evidence committed; `baseline.md` has (a)-(d) with ids by name; nothing under `runtime/`, `tests/`, `tools/` changed.
Review checklist: the CPython-test runs used the guard and a timeout; the baseline names its tree.

### Ticket 1. Spike: Linux lanes, pyJVM's current behaviour, sweep timing (scratch only)
Implementer tier: **sonnet**. Wave A. Owns: scratch `E:\pyjvm-work\n5\t1\` and the report `spike.md` there (the lead commits it as `work/n5/spike.md`).
a. Run `probe1.py` and `probe2.py` on the three WSL lanes (CPython only, `timeout 600`); `diff` against the Windows outputs of the same lane: only the `version` line may differ (U2).
b. Per lane, diff CPython's `Modules/cjkcodecs/_codecs_iso2022.c`, `cjkcodecs.h`, `multibytecodec.c` between `v3.13.18`, `v3.14.10`, `v3.15.2` (`git diff` in `E:\cpython`) and list every behavioural hunk (the planner found one: `find_pairencmap`'s modifier type).
c. Write `existing_check.py` (CPython-neutral, prints one line per row) for F2-F6 of 3.7 using **hz and the stateless codecs only**; run it under CPython and under pyJVM on three lanes (Linux; one slot; `timeout 900` per lane) and report, row by row, which differ today. This decides how much of ticket 6 changes behaviour of shipped codecs.
d. Probe on CPython the remaining object-layer rows ticket 6 needs: `StreamReader.read()` with an incomplete tail (size None vs a size), `readline`/`readlines` with size hints across an escape, the state and pending of a StreamReader/Writer after an exception, `encode()` of a non-str, `IncrementalEncoder.setstate` followed by `getstate` for every length byte 0-9. Outputs into `t1/`.
e. Time the CPython half of the 3.6 decode domain for `iso2022_jp_2` and the encode domain for `iso2022_jp_2004` with a throwaway script (no Java); report seconds and line counts, and propose cuts if one codec exceeds 5 minutes.
Stop and report to the planner if (a) shows any OS difference or (b) shows a second behavioural lane difference.
Acceptance: `spike.md` answers a-e with file names; no file outside scratch.

### Ticket 2. Generator and `iso2022.bin`
Implementer tier: **sonnet**. Wave A (after T0 in slot A). Owns: `tools/cjk_gen.py`, `tools/cjk_tables.py`, new `runtime/pyjvm315/runtime/cjk/iso2022.bin`.
Do: add `python tools/cjk_gen.py --iso2022 OUTDIR` (existing usage unchanged) producing the file of 1.2 by probing the running CPython: grids per (codec, designation) through `bytes.decode` with the designation prefix, deduplicated by content; single encode maps by encoding every code point >= 0x80 alone and parsing the escape; pair maps by encoding body + modifier for every body found with the incremental encoder (`encode(c)` returns `b''` with pending) and every second code point of a two-code-point grid cell; the typed configuration of 3.2 with the assertions of 1.2. `cjk_tables.parse_iso2022(bytes)` returns the structure as Python objects (used by the checker and the tests).
Acceptance: generated on Windows 3.15; regenerated on the three Windows lanes and the three WSL lanes into scratch: the six decompressed streams are byte-identical to the committed one (a small script prints six SHA-256); 10 distinct grids with the cell counts of `probe2` (0208 6879, 0212 6067, KS X 1001 8226, GB 2312 7445, 2004 plane 1 8797 with 25 pairs, 2000 plane 1 8787 with 25 pairs, plane 2 2436, Roman 96, Katakana 63, one empty); encode map sizes of 1.2; 25 pairs; `git status` shows one new `.bin`, none modified; `tests/test_licenses.py` passes; file size reported (U4).
Review checklist: no mapping literal in the generator beyond 3.2's configuration; the assertions really run (break one mark and see it fail); the existing mode's output for one stateless codec is unchanged (decompressed compare).

### Ticket 3. Engine, API, `iso2022_kr` and `iso2022_jp`
Implementer tier: **opus**. A port where every length and order is observable, plus an API change under 17 shipped codecs. Wave B. Depends on T2 merged. Owns: new `CjkIso2022.java`; `CjkCodec.java`, `CjkStateful.java`, `CjkModule.java`; `cjk/_multibytecodec.py` (call sites only: the `cell` protocol, `_c.init`, flags; no semantic rewrite, that is ticket 6); `tools/cjk_check.py`, `tools/CjkCheck.java`.
Do:
1. The API of 1.4, all of it, with `Hz` and `Stateless` moved onto it (Hz: `decReset`, `encReset`; behaviour of the 17 codecs unchanged except F3, which this ticket fixes in `CjkModule` and proves with ticket 1's row).
2. `CjkIso2022`: table loading (`iso2022.bin` read once, shared), the decoder and encoder of 1.3 complete **except** `iso2022processg2` (returns illegal 3 for now: unreachable, no enabled codec has `USE_G2`) and the pair path. `CjkStateful.create` enables **`iso2022_kr` and `iso2022_jp` only**; the other five still give `LookupError`.
3. Checker: the inputs-file protocol and the domains of 3.6 for these two codecs; the old sweeps keep working unchanged for the 17.
4. Minimal object-layer wiring so that `codecs.lookup`, `str.encode`, `bytes.decode` and the incremental classes start from `_c.init` state.
Acceptance: sweep zero-diff for `iso2022_kr`, `iso2022_jp` on three lanes, Windows and WSL; the 17 older codecs zero-diff on the 3.15 lane both OSes and on 3.13/3.14 on Linux; a scratch script comparing with CPython on three lanes: every row of `probe1` sections A-D and F for the two codecs (exceptions as type, start, end, reason); `codecs_cjk_basic` passes on three lanes and Windows; N5-min; W-min.
Review checklist: section 4 items 3 and 4 line by line; the five disabled names still raise; `Res.reason == "internal"` cannot be swallowed by a handler; no state is read after `cell` write-back.

### Ticket 4. `iso2022_jp_1`, `iso2022_jp_2`, `iso2022_jp_ext`
Implementer tier: **sonnet**. Wave C, slot A. Depends on T3. Owns: `CjkIso2022.java`, `CjkStateful.java`, `tools/cjk_check.py`, `tools/CjkCheck.java`.
Do: `iso2022processg2` with the two ISO 8859 formulas (`_codecs_iso2022.c:403-449`, long arithmetic for the bit masks) and the `INTERNAL` return; enable the three codecs; add the G2 and `(I` parts of the 3.6 domain.
Acceptance: sweep zero-diff for the three codecs (and still for kr, jp) on three lanes, both OSes; the scratch comparison of ticket 3 extended to `probe1` rows of jp_1, jp_2, jp_ext (the `RuntimeError` row with all four handlers); N5-min; W-min.
Review checklist: G2 survives `reset()` (state `0x200414242` row); `ESC N` needs three bytes before any output; `é` encodes through JIS X 0212, never `ESC . A`.

### Ticket 5. `iso2022_jp_2004`, `iso2022_jp_3`, pairs, the 3.13 follower rule
Implementer tier: **sonnet** (the sweep is a complete oracle; the reviewer checks the lane rule by hand). Wave C, slot A, after T4. Owns: `CjkIso2022.java`, `CjkStateful.java`, `CjkCodec.java` (`Stateless.enc` pair matching only), `tools/cjk_check.py`, `tools/CjkCheck.java`.
Do: the pair path of 1.3 with the follower rule of 3.5 behind `pairTrunc16`; decode cells that yield two code points; enable the two codecs; apply the same follower rule in `Stateless.enc` (F2); add the pair part of the 3.6 domain, and add followers above U+FFFF (each modifier + 0x10000, U+10000, U+20000) to the existing pair sweep of the four stateless JIS X 0213 codecs.
Acceptance: sweep zero-diff for all seven iso2022 codecs and for `euc_jisx0213`, `euc_jis_2004`, `shift_jisx0213`, `shift_jis_2004`, `big5hkscs` (3.5) on three lanes, both OSes (on 3.13 the new rows must differ from 3.15's: show ten of them); every row of `probe1` section H and `probe2`'s 21-body table reproduced by a scratch comparison on three lanes; `codecs_cjk_basic` unchanged; N5-min; W-min.
Review checklist: truncation happens after the NUL test (U+10000 consumes two characters on 3.13); a body at the end of non-final input is pending on every lane; no other lane switch.

### Ticket 6. Object layer: incremental, state, reset, streams (all 24 codecs)
Implementer tier: **opus**. Exception-time state and pending rules are easy to get subtly wrong and change shipped codecs. Wave C, slot B. Depends on T3 (not on T4/T5: it develops against kr, jp, hz and the stateless codecs; the cases' jp_2 / jp_2004 sections are run after T5 merges). Owns: `cjk/_multibytecodec.py`, new `tests/conformance/codecs_iso2022_basic.py`, `codecs_iso2022_incremental.py`, `codecs_iso2022_stream.py`, `tests/conformance/codecs_cjk_basic.py` (additions only).
Do, each after the C function named, using ticket 1's (c), (d) outputs as the expected values:
1. Incremental decoder (`multibytecodec.c:1165-1250`, `:882-897`, `:1258-1345`): pending cleared before the call and restored only for the final-incomplete error (`cell[1]`); state from `cell[0]` also after an exception; "pending buffer overflow" (3.4); `getstate`/`setstate` with 3.1's errors; `reset()` through `decreset`.
2. Incremental encoder (`:800-860`, `:957-1068`): old pending restored on error, state kept; `setstate` validation of 3.1; `reset()` through `encreset` with the output dropped.
3. StreamReader (`:1448-1545`, `:1640-1660`): the loop as written there (final when EOF **or** no size; retry with size 1; overflow check). StreamWriter (`:1857-1895`): `reset()` only when text is pending, then `FLUSH | RESET` and pending cleared even if it raises.
4. Cases (deterministic, no addresses, bytes as hex; each under 10 s on CPython): `codecs_iso2022_basic` = for the seven codecs a round trip of a fixed sample, every row of 3.3 and 3.4 with strict/replace/ignore/backslashreplace/xmlcharrefreplace/namereplace/surrogateescape and three `n5.*` handlers (str, bytes, unencodable str), the `RuntimeError` row, `getcodec` errors (`LookupError` text, `TypeError` for a non-str). `codecs_iso2022_incremental` = for a fixed mixed stream per codec, decoding split at **every** position (two chunks) and byte by byte, encoding character by character, `getstate()` printed at each step, `setstate` round trips into a fresh object at each step, `reset()` rows of 3.1, the pending-overflow rows, the after-exception rows of F4, the `setstate` error table. `codecs_iso2022_stream` = `getreader` with `read()`, `read(n)` for n in 1, 2, 3, 5, 100, `readline`, `readline(1)`, `readlines` over a stream with escapes at chunk boundaries; `getwriter` with `write`, `writelines`, `reset` (the rows of `probe1` section J), `codecs.open`-style `TextIOWrapper(BytesIO, encoding=...)` write/seek(0)/read for iso2022_jp and iso2022_kr; `encodings.iso2022_*` module attributes (`getregentry().name`).
Acceptance: the three cases equal CPython's output on three lanes (Linux) and pass on Windows 3.15 (jp_2/jp_2004 sections once T5 is merged; until then the case file is run with those sections' codecs skipped by a temporary environment switch that the final diff does not contain); `codecs_cjk_basic` (extended with one after-exception row and one `StreamWriter.reset` row for hz and euc_jp) on three lanes and Windows; every row of ticket 1 (c) now equal; the 17-codec and iso2022 sweeps still zero-diff on 3.15 (the engine did not change, this proves the wiring); N5-min; W-min.
Review checklist: each rule traced to its C lines; no `0` literal left as an initial or reset state; subclassing `MultibyteIncrementalDecoder` and the `codec` attribute protocol still work (`encodings.*` use them); the temporary switch is gone.

### Ticket 7. Sweep pytest and CPython's tests
Implementer tier: **sonnet**. Wave D. Owns: new `tests/test_cjk_sweep.py`, `pyproject.toml` (one marker line), new `work/n5/cpython_tests.md`; fixes only in files of tickets 3-6 and only after naming the file to the lead.
Do:
1. `tests/test_cjk_sweep.py`: parametrised over codecs; each test runs `tools/cjk_check.py <codec>` with the interpreter running pytest (skips when `javac` is missing), `timeout` per codec, asserts "OK". The seven iso2022 codecs run by default if ticket 1 (e) measured the seven together under 3 minutes, else they and the 17 others run only with `PYJVM_CJK_FULL=1` (marker `cjksweep`); a default test always checks that `iso2022.bin` parses and has the counts of ticket 2.
2. On the Linux 3.15 lane, with ticket 0's method: `test_codecencodings_iso2022`, `test_multibytecodec`, the five other `test_codecencodings_*`, `test_codecs`. Target: `test_codecencodings_iso2022` 95 ids with the same status as CPython (94 ok, 1 skipped), `test_multibytecodec` 36 the same (35 ok, 1 skipped), no id of the other modules worse than ticket 0's baseline. Every remaining difference is either fixed (own small commit with a failing row first) or named in `cpython_tests.md` with its cause.
Acceptance: the pytest passes on Windows and Linux under each lane's interpreter (three lanes, `PYJVM_CJK_FULL=1`, all 24 codecs zero-diff: report the wall time); `cpython_tests.md` with before/after per module and the named shortfalls; N5-min and W-min if any runtime file changed.
Review checklist: the pytest cannot hang (timeouts) and leaves nothing in the repo tree; no test was deselected to reach the target without being named.

### Ticket 8. Documentation and final gates
Implementer tier: **sonnet** (a Haiku agent runs the gates). Wave E, alone. Owns: `STDLIB_STATUS.md`, `tools/stdlib_manifest.json`, `JVM_BACKEND.md`, `work/n5/checkpoint_final.md`, the HANDOFF entry text.
Do: regenerate `STDLIB_STATUS.md` and the manifest **in WSL only, with full runs** (`tools/stdlib_status.py all --lane 3.13` and `--lane 3.15` with a fresh `--work`, then `manifest` and `report`; never on Windows, never with `--only`): the 14 `encodings.iso2022_*` rows leave `runtime-error`. `JVM_BACKEND.md`: the CJK section gains the iso2022 codecs, the table source, the 3.13 follower rule, the known gaps (U5; whatever ticket 7 named). Run N5-full (2.2) and write `checkpoint_final.md` in the shape of `work/c1/checkpoint_final.md`: totals per OS and lane against the C1 final, every case whose result changed explained (expected: three new cases pass everywhere, nothing else changes).
Acceptance: N5-full has no new failure by case name on either OS; methodsize 0 over 8000; pytest totals = C1 final + the new tests; status rows changed only for the seven modules (and anything explained); no leftover process, `hs_err` or scratch dump.
Review checklist: the manifest diff is the iso2022 rows only or explained; the HANDOFF entry lists what is not done.

## 6. Risks
1. **The API change under shipped codecs (T3, T6).** Mitigation: the 17-codec sweep and `codecs_cjk_basic` in every acceptance; ticket 1 (c) rows as a before/after list.
2. **Sweep does not cover what it does not enumerate** (long mixed streams, state after errors). Mitigation: the incremental case splits real streams at every position; CPython's own tests; `r` and `n` modes carry state across an error inside one input.
3. **Table size or load time.** One file for seven codecs, loaded on first use; if it exceeds 400 KB the lead decides before T3 whether to keep it (Q2).
4. **Sweep time** in the pytest gate (U4): bounded by the default/opt-in split of ticket 7.
5. **T6 before T5 merges**: the cases' jp_2004 rows are verified only at the wave C merge; the lead reruns the three cases on the merged tree before wave D.
6. **3.13 rule misread.** It is specified from the C source and eight measured rows; the sweep on the 3.13 lane is the check, and it must show rows that differ from 3.15.

## 7. Notes filled in by tickets 0 and 1 (gaps found)
Planner's findings so far: F1-F6 (3.7), U5 (CPython undefined behaviour after a forged `setstate`), the 3.13 follower truncation (3.5), the zlib-dependent compressed bytes (1.2), `~/cpython` and `E:\cpython` being sparse checkouts (C sources only through `git show`), the venv interpreters having no `test` package (CPython's tests need the corpus on the path).
Ticket 1 (`work/n5/spike.md`, scratch `E:\pyjvm-work\n5\t1\`):
- (a) Linux probes equal Windows on all three lanes; only zlib compressed sizes (probe2 lines 41-48, 3.14/3.15) differ, so compare decompressed streams only.
- (b) One more lane difference: the same follower truncation in `big5hkscs` (`_codecs_hk.c`, `c2 <= 0xffff` since 3.14). Lead decision: it is in ticket 5's `pairTrunc16` fix and sweep (3.5). No other behavioural hunk 3.13 -> 3.15.
- (c) `existing_check.py` (94 rows): pyJVM differs from CPython on 19 rows (3.14, 3.15) and 39 (3.13). F2: 20 rows on 3.13 only (16 JIS X 0213, 3 big5hkscs, 1 incremental). F3: 2 rows (hz handler `str` result). F4: 2 rows, **decoder only** (pending not dropped after an illegal error); the encoder rows already match. F5: 1 row (hz `StreamWriter.reset` writes `~}`). F6: 11 rows (`setstate` validation, `read()` / `readline()` swallowing an incomplete tail, hz `read(1)` on a tail raising repeatedly). So tickets 3 and 6 do change shipped-codec behaviour (F3, F4 decoder, F5, F6).
- (d) `d_probe.py` (885 rows) identical on three lanes apart from 4 memoryview-address rows, which cases must not print. `codec.encode(non-str)` encodes `str(x)`; `read()` is final, `read(n)` is not.
- (e) CPython half of the sweep domains: iso2022_jp_2 decode 8.06M lines in 6.8 s; iso2022_jp_2004 encode 5.57M lines in 6.2 s; about 100 MB of inputs each. The Java half is unmeasured; the cuts in spike.md (e) apply only if ticket 3's first JVM sweep of one codec exceeds 5 minutes.

Ticket 0 (`work/n5/baseline.md`, `work/n5/baseline/cpython_tests_t0.tsv`):
- All 7 names raise `LookupError: no such codec is supported.` at all 4 steps, 28 of 28, on both OSes and three lanes.
- CPython tests on Linux 3.15 (guard), pyJVM match counts: iso2022 1 of 95, multibytecodec 23 of 36 (the 13 errors are the iso2022 `LookupError`), jp 126 of 133, cn 72 of 76, kr 54 of 57, hk 18 of 19, tw 18 of 19, codecs 212 of 288 (the 76 differences are outside N5: idna, utf_7, `__notes__`, surrogates, locale).
- **Correction to section 0 and ticket 7:** under the guard CPython runs `test_multibytecodec` as 34 ok, 2 skipped (`test_bug1572832` needs the `cpu` resource). Ticket 7's target is 34 ok, 2 skipped.
- **Added to ticket 6:** `test_incrementalencoder_del_segfault` fails for 16 shipped test classes: `del e.errors` on an incremental encoder must raise `AttributeError` (CPython's `errors` is a getset without delete). Every iso2022 test class has the same test.
- The iso2022 test file has no classes for `iso2022_jp_1` and `iso2022_jp_ext`; the sweep and the cases are their only checks.

Ticket 2 (review: merge):
- Each designation record has a fifth field, `pair_only`. `$(Q` and `$(O` appear twice in jp_2004 and jp_3; single-map indexes point at the non-pair-only entry, pair-map indexes at the pair-only one (index 0). Ticket 3 reads records as (mark, plane, width, grid, pair_only).
- The G2 ISO 8859 designations (`.A`, `.F`) reference the empty grid; the two formulas stay code (ticket 4).
- A width-1 grid is 96 cells from 0x20 (CPython sends 0x20-0x7F through the charset; Katakana 0x20, 0x60, 0x7E and 0x7F are illegal). A width-2 grid is 94 x 94 from 0x21.
- CPython quirk, kept in the table: jp_3 encodes U+9B1D as plane 2 `7d3b`, which decodes to U+9B1C.
- **For ticket 5:** on 3.13, a body followed by a follower that truncates to 0 (U+10000) encodes as the body alone through the pairs-only designation (C `find_pairencmap(body, 0)`). `iso2022.bin` has no `(body, 0)` entries, so the engine derives the body's code from the pair-only grid's inverse (か is `242b` there; the single map gives `$B`).
- Nit, not fixed: the generator's OUTDIR guard and its config checks are `assert`s, so `python -O` skips them; it is always run without `-O`.

Ticket 3 (review: merge):
- Sweeps: kr and jp each about 9.1M lines, 14-23 s per lane; the spike's cuts are not needed.
- Existing-codec rows that differ went from 39 to 37 on 3.13 and from 19 to 17 on 3.14/3.15 (F3 fixed). `MultibyteCodec.decode` now returns early on empty input, as CPython does.
- U5: a charset forced in by `setstate` that is not designated gives `Config.byMark` -1, so the decoder reports an illegal byte.
- The sweep exercises the engine and `CjkCheck`'s own replace emulation, **not `CjkModule`**. Handler, reset and write-back paths are covered only by probes. **For ticket 6:** the cases must include the reviewer's probe rows 5b, 5f, 6 and 8b (`E:\pyjvm-work\n5\t3r\probe_r.py`; handlers returning str/bytes/unencodable str inside JIS and SO runs, reset, write-back). Row 3c (a 10-byte pending buffer accepted, CPython raises "pending buffer overflow") is F6, ticket 6.
- `pytest-timeout` is missing in `.venv313` (known owner item); only overall limits applied there.

Ticket 4 (review: merge):
- jp_2 sweep domain: 2,776,879 inputs, 329,226 of them single-shift (`ESC N` with 0-2 bytes after none, `.A`, `.F`, `.B`, `.J`); 24-37 s per lane.
- **For ticket 6:** F4's pending drop also covers the internal-error path: jp_2 `decode(ESC . J ESC N)` then `decode(a)` raises RuntimeError, and afterwards CPython's pending is `b''`; pyJVM keeps `1b4e`. Sent to ticket 6.
- **Outside N5 (new item for the owner):** `namereplace` uses Java's `Character.getName` (`CodecErrors.java:178-181`). It differs from CPython for Hangul syllables (`HANGUL SYLLABLES AC00` vs `HANGUL SYLLABLE GA`), CJK ideographs (`CJK UNIFIED IDEOGRAPHS 554A` vs `CJK UNIFIED IDEOGRAPH-554A`), surrogates and private use (CPython falls back to `\\uXXXX`), and unassigned code points (pyJVM re-raises). pyJVM has no `unicodedata` module. This affects every codec, not just CJK; N5 cases avoid those characters in namereplace rows.

Ticket 6 (review: merge; three message nits fixed by the lead at merge):
- `existing_check` on 3.13 differs on exactly 20 rows, all F2: 16 JIS X 0213 (`304b+{1309a,10000,20000,11309a}` × 4 codecs), 3 big5hkscs (`ca+10304`, `ca+1030c`, `ea+1030c`) and `inc euc_jisx0213 304b then 1309a`. **For ticket 5:** these are its acceptance rows on 3.13.
- **Ticket 6b (new, Java, CjkModule, before ticket 8):** a handler that rewinds on the final incomplete error (returns a position before the end). C stops and keeps the rest as pending; pyJVM keeps decoding. Rows in `E:\pyjvm-work\n5\t6r\edge.py`: e10 (jp `decode(ESC $, True)`: CPython `'?'` and pending `24`, pyJVM `'?$'`), e10c (euc_jp), e10d (StreamReader). The fix is a non-looping final pass, as in `multibytecodec.c`.
Ticket 7 (review: merge; lead fixed two docstring/comment nits):
- The seven iso2022 sweeps take about 2.5-3.5 min per lane (per-codec 14-37 s, tickets 3, 4, 7); ticket 1 (e) had timed only the CPython half. All 25 sweeps are opt-in (`PYJVM_CJK_FULL=1`).
- **For ticket 8:** the default pytest gains +1 passed and +24 skipped (275 collected vs 250). `.venv315` on Windows also lacks pytest-timeout (overall limits only).
- On a sweep timeout, pytest kills `cjk_check.py` only; a java child may run to its end.

- **Outside N5 (owner item):** `io.TextIOWrapper` over iso2022_kr, `tell()`: CPython raises `OverflowError` because the decoder state is above 2**32; pyJVM returns a position.

## 8. Questions for the owner
- Q1. Tickets 3, 5 and 6 change behaviour of the 17 shipped codecs where they differ from CPython today (F2-F6). Assumed **yes**, in scope; say so if they should be left for a separate phase (the iso2022 codecs would then be exact only on paths that do not cross those rules).
- Q2. Tables: one new generated `iso2022.bin` (about 150-250 KB) instead of deriving the charsets from the existing `.bin` files at load time (no new data, but rules that only the sweep can check). Assumed **generated**.
- Q3. The sweep pytest: iso2022 by default only if fast, all 24 codecs behind `PYJVM_CJK_FULL=1`. Assumed as written in ticket 7.
- Q4. CPython's own tests are rerun on the 3.15 lane only (U6). Assumed acceptable, as in C1.
- **Owner answers (2026-12-03), all as built:** Q1 keep the older-codec fixes in N5; Q2 the generated `iso2022.bin` stays; Q3 all 25 sweeps opt-in behind `PYJVM_CJK_FULL=1`; Q4 CPython tests on Linux 3.15 only is fine.
