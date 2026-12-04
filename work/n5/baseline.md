# N5 baseline (ticket 0, 2026-12-02)

Tree: branch `n5-t0` cut from `n5` at `b1cad4a` (the plan commit; no runtime change since the C1 tip). Windows worktree `E:\pyjvm-work\wt-n5-A`, WSL clone `~/pyjvm-n5-A` (`/home/ubuntu/pyjvm-n5-A`). Nothing under `runtime/`, `tests/` or `tools/` was changed by this ticket. The scripts used are in `work/n5/baseline/` (scratch copies in `E:\pyjvm-work\n5\t0\`, raw outputs in `E:\pyjvm-work\n5\t0\r1\` and `~/pyjvm-work/n5/t0/r1/`).

Item 1 of the ticket (slots and runners): branch `n5` exists, the Windows worktree `wt-n5-A` is detached at `b1cad4a` (now on `n5-t0`), `~/pyjvm-n5-A` is on `n5-t0` at the same commit, with `.venv313/314/315` linked. `codecs_cjk_basic` runs from the slot trees through the existing runners: Windows `run_cases_n0.ps1` (`-Tree E:\pyjvm-work\wt-n5-A`, lanes 3.15, 3.14, 3.13): 3 of 3 PASS; Linux `work/n0/conf_cases.sh` (`PYJVM_TREE=~/pyjvm-n5-A`): 3 of 3 PASS (315, 314, 313). `~/pyjvm-n5-B` and `wt-n5-B` exist too (not used).

## (a) The failing set today

`work/n5/baseline/baseline_probe.py` calls, for each of the seven names (`iso2022_jp`, `_jp_1`, `_jp_2`, `_jp_2004`, `_jp_3`, `_jp_ext`, `iso2022_kr`), `_codecs_iso2022.getcodec(name)`, `codecs.lookup(name)`, `"".encode(name)` and `importlib.import_module("encodings." + name)`, and prints the exception per step: 28 rows. It was run as a conformance target (`python -m pyjvm315.conformance <file> --python <venv python> --selfhosted`), so the runner prints CPython's output (all 28 rows `ok`) next to pyJVM's.

| OS | lane | rows | `LookupError: no such codec is supported.` | other |
|---|---|---|---|---|
| Windows | 3.15 | 28 | 28 | 0 |
| Windows | 3.14 | 28 | 28 | 0 |
| Windows | 3.13 | 28 | 28 | 0 |
| Linux | 3.15 | 28 | 28 | 0 |
| Linux | 3.14 | 28 | 28 | 0 |
| Linux | 3.13 | 28 | 28 | 0 |

Every step of every name fails with that exact message, identical on both OSes and all three lanes (the message is raised by `_codecs_iso2022.getcodec` because `_c.has(name)` is false, and the other three steps go through it).

## (b) `STDLIB_STATUS.md` rows today

Lane 3.13 (the "not at smoke" list, lines 147-153):

| `encodings.iso2022_jp` | compiles | runtime-error: LookupError: no such codec is supported. |
| `encodings.iso2022_jp_1` | compiles | runtime-error: LookupError: no such codec is supported. |
| `encodings.iso2022_jp_2` | compiles | runtime-error: LookupError: no such codec is supported. |
| `encodings.iso2022_jp_2004` | compiles | runtime-error: LookupError: no such codec is supported. |
| `encodings.iso2022_jp_3` | compiles | runtime-error: LookupError: no such codec is supported. |
| `encodings.iso2022_jp_ext` | compiles | runtime-error: LookupError: no such codec is supported. |
| `encodings.iso2022_kr` | compiles | runtime-error: LookupError: no such codec is supported. |

Lane 3.15 (lines 287-293):

| `encodings.iso2022_jp` | compiles | runtime-error: LookupError: no such codec is supported. |
| `encodings.iso2022_jp_1` | compiles | runtime-error: LookupError: no such codec is supported. |
| `encodings.iso2022_jp_2` | compiles | runtime-error: LookupError: no such codec is supported. |
| `encodings.iso2022_jp_2004` | compiles | runtime-error: LookupError: no such codec is supported. |
| `encodings.iso2022_jp_3` | compiles | runtime-error: LookupError: no such codec is supported. |
| `encodings.iso2022_jp_ext` | compiles | runtime-error: LookupError: no such codec is supported. |
| `encodings.iso2022_kr` | compiles | runtime-error: LookupError: no such codec is supported. |

The blocker tables at lines 43 and 77 also carry the count (`| 7 | runtime-error: LookupError ...`).

## (c) CPython's own tests, Linux 3.15 lane

Method: `tools/run_cpython_test.py` through `work/c1/regrtest_guard.py` (C1 ticket 18's `run18.py` pattern, copied as `work/n5/baseline/run_t0.py`), one module per invocation in its own session (`setsid -w`, stdin `/dev/null`), CPython 3.15.2 first and then pyJVM, `--timeout 1800` inside an outer `timeout 3700`, one run-lock slot, corpus `~/cpython/Lib`, reference interpreter `~/pyjvm-n5-A/.venv315/bin/python`. The guard keeps `network`, `urlfetch` and `cpu` off. No module timed out; after the runs no JVM was left and no `hs_err`/`replay_pid` file existed. Wall time per module: about 7 minutes for the first (cold build), 15 to 30 seconds for the others, 4 minutes for `test_codecs`. `test_codecmaps_*` was not run. The per-id result of both lanes is committed as `work/n5/baseline/cpython_tests_t0.tsv` (module, id, CPython, pyJVM): it is the "before" list for ticket 7.

Counts per test id (a `RESULT` line per id). "Match" = same status on both lanes.

| module | pyJVM ok/FAIL/ERROR/skipped | CPython ok/FAIL/ERROR/skipped | ids | match | differ |
|---|---|---|---|---|---|
| `test_codecencodings_iso2022` | 0/0/94/1 | 94/0/0/1 | 95 | 1 | 94 |
| `test_multibytecodec` | 21/0/13/2 | 34/0/0/2 | 36 | 23 | 13 |
| `test_codecencodings_jp` | 126/7/0/0 | 133/0/0/0 | 133 | 126 | 7 |
| `test_codecencodings_cn` | 70/4/0/2 | 74/0/0/2 | 76 | 72 | 4 |
| `test_codecencodings_kr` | 54/3/0/0 | 57/0/0/0 | 57 | 54 | 3 |
| `test_codecencodings_hk` | 18/1/0/0 | 19/0/0/0 | 19 | 18 | 1 |
| `test_codecencodings_tw` | 18/1/0/0 | 19/0/0/0 | 19 | 18 | 1 |
| `test_codecs` | 197/16/52/23 | 273/0/0/15 | 288 | 212 | 76 |

### test_codecencodings_iso2022: 94 differing ids
- `Test_ISO2022_JP` (CPython ok, pyJVM ERROR), 19: `test_callback_None_index`, `test_callback_backward_index`, `test_callback_forward_index`, `test_callback_index_outofbound`, `test_callback_long_index`, `test_callback_returns_bytes`, `test_callback_wrong_objects`, `test_chunkcoding`, `test_customreplace_encode`, `test_errorhandle`, `test_incrementaldecoder`, `test_incrementalencoder`, `test_incrementalencoder_del_segfault`, `test_incrementalencoder_error_callback`, `test_null_terminator`, `test_streamreader`, `test_streamwriter`, `test_streamwriter_reset_no_pending`, `test_xmlcharrefreplace`
- `Test_ISO2022_JP2` (CPython ok, pyJVM ERROR), 19: `test_callback_None_index`, `test_callback_backward_index`, `test_callback_forward_index`, `test_callback_index_outofbound`, `test_callback_long_index`, `test_callback_returns_bytes`, `test_callback_wrong_objects`, `test_chunkcoding`, `test_customreplace_encode`, `test_errorhandle`, `test_incrementaldecoder`, `test_incrementalencoder`, `test_incrementalencoder_del_segfault`, `test_incrementalencoder_error_callback`, `test_null_terminator`, `test_streamreader`, `test_streamwriter`, `test_streamwriter_reset_no_pending`, `test_xmlcharrefreplace`
- `Test_ISO2022_JP2004` (CPython ok, pyJVM ERROR), 19: `test_callback_None_index`, `test_callback_backward_index`, `test_callback_forward_index`, `test_callback_index_outofbound`, `test_callback_long_index`, `test_callback_returns_bytes`, `test_callback_wrong_objects`, `test_chunkcoding`, `test_customreplace_encode`, `test_errorhandle`, `test_incrementaldecoder`, `test_incrementalencoder`, `test_incrementalencoder_del_segfault`, `test_incrementalencoder_error_callback`, `test_null_terminator`, `test_streamreader`, `test_streamwriter`, `test_streamwriter_reset_no_pending`, `test_xmlcharrefreplace`
- `Test_ISO2022_JP3` (CPython ok, pyJVM ERROR), 19: `test_callback_None_index`, `test_callback_backward_index`, `test_callback_forward_index`, `test_callback_index_outofbound`, `test_callback_long_index`, `test_callback_returns_bytes`, `test_callback_wrong_objects`, `test_chunkcoding`, `test_customreplace_encode`, `test_errorhandle`, `test_incrementaldecoder`, `test_incrementalencoder`, `test_incrementalencoder_del_segfault`, `test_incrementalencoder_error_callback`, `test_null_terminator`, `test_streamreader`, `test_streamwriter`, `test_streamwriter_reset_no_pending`, `test_xmlcharrefreplace`
- `Test_ISO2022_KR` (CPython ok, pyJVM ERROR), 18: `test_callback_None_index`, `test_callback_backward_index`, `test_callback_forward_index`, `test_callback_index_outofbound`, `test_callback_long_index`, `test_callback_returns_bytes`, `test_callback_wrong_objects`, `test_customreplace_encode`, `test_errorhandle`, `test_incrementaldecoder`, `test_incrementalencoder`, `test_incrementalencoder_del_segfault`, `test_incrementalencoder_error_callback`, `test_null_terminator`, `test_streamreader`, `test_streamwriter`, `test_streamwriter_reset_no_pending`, `test_xmlcharrefreplace`

### test_multibytecodec: 13 differing ids
- `TestStateful` (CPython ok, pyJVM ERROR), 3: `test_encode`, `test_incrementalencoder`, `test_incrementalencoder_final`
- `Test_ISO2022` (CPython ok, pyJVM ERROR), 2: `test_g2`, `test_iso2022_jp_g0`
- `Test_IncrementalDecoder` (CPython ok, pyJVM ERROR), 2: `test_decode_unicode`, `test_iso2022`
- `Test_IncrementalEncoder` (CPython ok, pyJVM ERROR), 2: `test_getstate_returns_expected_value`, `test_state_methods_with_non_buffer_state`
- `Test_MultibyteCodec` (CPython ok, pyJVM ERROR), 4: `test_decode_unicode`, `test_errorcallback_custom_ignore`, `test_nullcoding`, `test_str_decode`

### test_codecencodings_jp: 7 differing ids
- `Test_CP932` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`
- `Test_EUC_JISX0213` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`
- `Test_EUC_JIS_2004` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`
- `Test_EUC_JP_COMPAT` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`
- `Test_SJISX0213` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`
- `Test_SJIS_2004` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`
- `Test_SJIS_COMPAT` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`

### test_codecencodings_cn: 4 differing ids
- `Test_GB18030` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`
- `Test_GB2312` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`
- `Test_GBK` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`
- `Test_HZ` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`

### test_codecencodings_kr: 3 differing ids
- `Test_CP949` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`
- `Test_EUCKR` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`
- `Test_JOHAB` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`

### test_codecencodings_hk: 1 differing ids
- `Test_Big5HKSCS` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`

### test_codecencodings_tw: 1 differing ids
- `Test_Big5` (CPython ok, pyJVM FAIL), 1: `test_incrementalencoder_del_segfault`

### test_codecs: 76 differing ids
- `BasicUnicodeTest` (CPython ok, pyJVM ERROR), 5: `test_bad_decode_args`, `test_bad_encode_args`, `test_basics`, `test_decoder_state`, `test_seek`
- `CharmapTest` (CPython ok, pyJVM FAIL), 2: `test_decode_with_int2int_map`, `test_decode_with_string_map`
- `CodecsModuleTest` (CPython ok, pyJVM ERROR), 2: `test_decode`, `test_encode`
- `EscapeDecodeTest` (CPython ok, pyJVM FAIL), 1: `test_warnings`
- `ExceptionNotesTest` (CPython ok, pyJVM ERROR), 10: `test_init_override`, `test_instance_attribute`, `test_multiple_args`, `test_new_override`, `test_non_str_arg`, `test_raise_by_type`, `test_raise_by_value`, `test_raise_grandchild_subclass_exact_size`, `test_raise_subclass_with_weakref_support`, `test_unflagged_non_text_codec_handling`
- `IDNACodecTest` (CPython ok, pyJVM ERROR), 12: `test_builtin_decode`, `test_builtin_decode_invalid`, `test_builtin_decode_length_limit`, `test_builtin_encode`, `test_builtin_encode_invalid`, `test_errors`, `test_incremental_decode`, `test_incremental_decode_invalid`, `test_incremental_encode`, `test_incremental_encode_invalid`, `test_new_unicode_case_folding`, `test_stream`
- `LocaleCodecTest` (CPython ok, pyJVM skipped), 8: `test_decode_strict`, `test_decode_surrogateescape`, `test_decode_surrogatepass`, `test_decode_unsupported_error_handler`, `test_encode_strict`, `test_encode_surrogateescape`, `test_encode_surrogatepass`, `test_encode_unsupported_error_handler`
- `NameprepTest` (CPython ok, pyJVM ERROR), 1: `test_nameprep`
- `RawUnicodeEscapeTest` (CPython ok, pyJVM FAIL), 2: `test_incremental_surrogatepass`, `test_partial`
- `RawUnicodeEscapeTest` (CPython ok, pyJVM ERROR), 1: `test_readline`
- `ReadBufferTest` (CPython ok, pyJVM ERROR), 2: `test_array`, `test_bad_args`
- `TransformCodecTest` (CPython ok, pyJVM ERROR), 2: `test_custom_hex_error_is_noted`, `test_custom_zlib_error_is_noted`
- `TypesTest` (CPython ok, pyJVM ERROR), 2: `test_decode_unicode`, `test_unicode_escape`
- `UTF16BETest` (CPython ok, pyJVM FAIL), 1: `test_lone_surrogates`
- `UTF16LETest` (CPython ok, pyJVM FAIL), 1: `test_lone_surrogates`
- `UTF16Test` (CPython ok, pyJVM FAIL), 1: `test_lone_surrogates`
- `UTF32BETest` (CPython ok, pyJVM FAIL), 1: `test_lone_surrogates`
- `UTF32LETest` (CPython ok, pyJVM FAIL), 1: `test_lone_surrogates`
- `UTF32Test` (CPython ok, pyJVM FAIL), 1: `test_lone_surrogates`
- `UTF7Test` (CPython ok, pyJVM ERROR), 12: `test_ascii`, `test_bug1098990_a`, `test_bug1098990_b`, `test_bug1175396`, `test_errors`, `test_incremental_surrogatepass`, `test_lone_surrogates`, `test_mixed_readline_and_read`, `test_nonbmp`, `test_partial`, `test_readline`, `test_readlinequeue`
- `UTF8SigTest` (CPython ok, pyJVM FAIL), 2: `test_lone_surrogates`, `test_surrogatepass_handler`
- `UTF8Test` (CPython ok, pyJVM FAIL), 2: `test_lone_surrogates`, `test_surrogatepass_handler`
- `UnicodeEscapeTest` (CPython ok, pyJVM FAIL), 1: `test_decode_warnings`
- `UnicodeEscapeTest` (CPython ok, pyJVM ERROR), 3: `test_incremental_surrogatepass`, `test_partial`, `test_readline`


Notes on the counts, by cause:

- `test_codecencodings_iso2022` and the 13 `test_multibytecodec` errors: all are the seven `LookupError: no such codec is supported.` of (a) (the 13 `test_multibytecodec` errors are 13 of 13 `LookupError`). They are the target of tickets 3 to 7. The test file has no class for `iso2022_jp_1` and `iso2022_jp_ext`; the 5 classes are JP, JP2, JP2004, JP3, KR (19, 19, 19, 19, 18 ids; the KR class lacks one). The one matching id is the skipped one.
- CPython's counts under the guard differ from the plan's section 0 (plain `unittest`) for `test_multibytecodec`: 34 ok and 2 skipped here, 35 ok and 1 skipped there. The second skip is `Test_ISO2022.test_bug1572832`, decorated `@support.requires_resource('cpu')`; the guard keeps `cpu` off (C1 rule). Ticket 7's target "35 ok, 1 skipped" is therefore 34 ok, 2 skipped under the guard, unless that one test is run alone with `C1_RESOURCES` naming `cpu` (not done here). All other CPython counts equal the plan: `_jp` 133, `_cn` 76 (2 skipped), `_kr` 57, `_hk` 19, `_tw` 19, iso2022 95 (94 ok, 1 skipped), `test_multibytecodec` 36.
- `test_incrementalencoder_del_segfault` fails on pyJVM for 16 classes of the shipped codecs (7 jp, 4 cn, 3 kr, 1 hk, 1 tw): `del e.errors` on an incremental encoder does not raise `AttributeError` (the object layer, `cjk/_multibytecodec.py`, lets the attribute be deleted). Not an iso2022 problem, but each iso2022 class has the same test, so ticket 6 will meet it (it is part of the object layer it rewrites). This is a named shortfall of the existing layer, not in the plan's F1 to F6.
- `test_codecs` (76 differ ids): unrelated to N5 and not expected to change. By id: 13 need the `idna` codec (`IDNACodecTest` 12 and `NameprepTest` 1; `LookupError: unknown encoding: idna` or no `unicodedata`), 12 `UTF7Test` ids (no `codecs.utf_7_encode` / `utf_7_decode`), 12 exception `__notes__` ids (`ExceptionNotesTest` 10, `TransformCodecTest` 2), 10 lone-surrogate / `surrogatepass` FAILs for UTF-8, UTF-8-sig, UTF-16 and UTF-32, 8 `LocaleCodecTest` ids skipped on pyJVM, and 21 more in the unicode_escape / raw_unicode_escape, charmap, `ReadBufferTest`, `BasicUnicodeTest`, `CodecsModuleTest` and `TypesTest` classes (the full id list is in the section below and in the TSV). Ticket 7 compares it only to be sure nothing gets worse. One `LookupError: no such codec is supported.` appears in its pyJVM error text (not traced to a test or a codec name).

## (d) The gate baseline

The C1 final (`work/c1/checkpoint_final.md`, tree `d45f12d`), quoted, not rerun:

| OS | Gate | C1 final |
|---|---|---|
| Linux | pytest (full) | 244 passed, 3 skipped |
| Linux | methodsize | 5718 methods, 0 over 8000 bytes |
| Linux | 3.15 | 450 passed, 3 failed, 3 skipped |
| Linux | 3.14 | 436 passed, 2 failed, 18 skipped |
| Linux | 3.13 | 426 passed, 3 failed, 27 skipped |
| Linux | strict (3.15) | PASS 808, FAIL 0, ERROR 0 |
| Windows | pytest (full) | 138 passed, 112 skipped |
| Windows | methodsize | 5718 methods, 0 over 8000 bytes |
| Windows | 3.15 | 453 passed, 0 failed, 3 skipped |
| Windows | 3.14 | 438 passed, 0 failed, 18 skipped |
| Windows | 3.13 | 428 passed, 1 failed, 27 skipped |

The 3.13 failure on both OSes is `threading_imports` (a known intermittent race that predates C1; `checkpoint_final.md`).

The `n5` tip `b1cad4a` is `20abda7` plus the plan; `20abda7` is `d45f12d` plus documents. `git diff --stat d45f12d 20abda7 -- runtime pyjvm315 tests tools` is **not** empty: it shows one data file,

```
 tools/stdlib_manifest.json | 2 +-
 1 file changed, 1 insertion(+), 1 deletion(-)
```

(`urllib.parse` changed from `smoke-mismatch` to `smoke` on lanes 3.13 and 3.15, ticket 18's manifest regeneration). No `.java`, `.py`, `.bin` or test file differs, so the C1 final numbers stand for `20abda7` and `b1cad4a`. The same command for `20abda7` to `b1cad4a` shows only `work/n5_plan.md`, outside those directories.

## Not done or not verified

- The gates (N5-min, W-min, full suites) were not rerun here: no runtime change, so the C1 final is the baseline; only `codecs_cjk_basic` was run from the slots (item 1).
- `tests/test_licenses.py` was not rerun for `work/n5/measure/src/`: it only scans `runtime/`, `pyjvm315/`, `tools/` and `tests/`, so `work/` is not looked at (by reading the test).
- The CPython-test runs are on Linux 3.15 only (the corpus does not import on 3.13, U6); nothing was run on Windows for these modules.
