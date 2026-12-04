# N5 CPython test results (ticket 7, 2026-12-02)

Tree: branch `n5-t7` cut from `n5` at `2a305ad` (tickets 0-6 merged; ticket 6b not yet). Method as in `work/n5/baseline.md` (c): Linux 3.15 lane (WSL clone `~/pyjvm-n5-A`), `tools/run_cpython_test.py` through `work/c1/regrtest_guard.py` (resources `network`, `urlfetch` and `cpu` off), one module per invocation in its own session, CPython 3.15.2 first, then pyJVM, `--timeout 1800` inside an outer `timeout 3700`, one run-lock slot, corpus `~/cpython/Lib`, fresh `PYJVM_BUILD_CACHE` and `PYJVM_CACHE`. `test_codecmaps_*` was not run. No module timed out; no leftover process and no `hs_err`/`replay_pid` file afterwards. Wall time per module: 6.5 minutes for the first (cold build), 14 to 32 seconds for the others, 4 minutes for `test_codecs`. The per-id result of both lanes is in scratch (`E:\pyjvm-work\n5\t7\cpython_tests_t7.tsv`, same columns as `work/n5/baseline/cpython_tests_t0.tsv`).

"Match" = the same status on CPython and pyJVM for a test id.

| module | ids | match before (ticket 0) | match after | pyJVM after (ok/FAIL/ERROR/skipped) | CPython | target met |
|---|---|---|---|---|---|---|
| `test_codecencodings_iso2022` | 95 | 1 | **95** | 94/0/0/1 | 94/0/0/1 | yes (95 of 95; 94 ok, 1 skipped) |
| `test_multibytecodec` | 36 | 23 | **36** | 34/0/0/2 | 34/0/0/2 | yes (34 ok, 2 skipped under the guard; the second skip is `test_bug1572832`, `cpu` resource) |
| `test_codecencodings_jp` | 133 | 126 | **133** | 133/0/0/0 | 133/0/0/0 | yes (the 7 `test_incrementalencoder_del_segfault` FAILs are gone) |
| `test_codecencodings_cn` | 76 | 72 | **76** | 74/0/0/2 | 74/0/0/2 | yes |
| `test_codecencodings_kr` | 57 | 54 | **57** | 57/0/0/0 | 57/0/0/0 | yes |
| `test_codecencodings_hk` | 19 | 18 | **19** | 19/0/0/0 | 19/0/0/0 | yes |
| `test_codecencodings_tw` | 19 | 18 | **19** | 19/0/0/0 | 19/0/0/0 | yes |
| `test_codecs` | 288 | 212 | 212 | 197/16/52/23 | 273/0/0/15 | yes (no id worse, no id better; 76 differences outside N5) |

Per id against ticket 0's TSV: no id of any module is worse than before, and CPython's own statuses did not change. Every difference ticket 0 listed for the six `test_codecencodings_*` modules and `test_multibytecodec` is gone: the 94 iso2022 `LookupError` ids, the 13 `test_multibytecodec` `LookupError` ids, and the 16 `test_incrementalencoder_del_segfault` FAILs of the shipped codecs (ticket 6's `errors` getset).

## Named shortfalls

None for the seven modules above (every id matches CPython; nothing was deselected or skipped by this ticket; the two skips in `test_multibytecodec` and the one in `test_codecencodings_iso2022` are CPython's own, and the `cn` skips are CPython's too).

No difference traces to ticket 6b (the rewind on the final incomplete-input error): none of CPython's tests exercises it, so the rows `e10`, `e10c` and `e10d` of ticket 6's review stay open until 6b merges.

`test_codecs` keeps its 76 differences from ticket 0, all outside N5 and unchanged id for id:
- 13 need the `idna` codec (`IDNACodecTest` 12, `NameprepTest` 1; no `unicodedata`);
- 12 `UTF7Test` (no `codecs.utf_7_encode` / `utf_7_decode`);
- 12 exception `__notes__` ids (`ExceptionNotesTest` 10, `TransformCodecTest` 2);
- 10 lone-surrogate / `surrogatepass` FAILs (UTF-8, UTF-8-sig, UTF-16, UTF-32);
- 8 `LocaleCodecTest` ids skipped on pyJVM;
- 21 in the `unicode_escape` / `raw_unicode_escape`, charmap, `ReadBufferTest`, `BasicUnicodeTest`, `CodecsModuleTest` and `TypesTest` classes (ids in `baseline.md` (c) and the TSV).

## Not run / not covered

- The CPython tests ran on the Linux 3.15 lane only (the corpus does not import on 3.13, plan U6), nothing on Windows.
- `test_bug1572832` (`cpu` resource) stays skipped; `test_codecmaps_*` was not run (safety rule 2.3).
- The tree did not contain ticket 6b; rerun these seven modules after it merges if the lead wants a before/after for 6b.
