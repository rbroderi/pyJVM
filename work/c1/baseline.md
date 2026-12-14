# C1 baseline (ticket 0)

**Tree: `ff9a20a` (N3 ticket 15's L-full and W-full), plus `format_percent` rerun alone on the `c1` tree (`c627cd2`).**

Why this is a valid baseline for `c1` (plan ticket 0, step 5): `git diff ff9a20a c1 -- runtime/ pyjvm315/ tests/ tools/` is one file, `tests/conformance/format_percent.py` (c895f7a: a 3.15-gated case whose width changed from `99999999999` to a 20-digit width, so CPython rejects it while parsing instead of building a ~93 GiB string). Every other difference between ff9a20a and `c1` is documentation: `HANDOFF.md`, `JVM_BACKEND.md` and files under `work/`. So C-full was **not** rerun. `format_percent` was rerun alone on the `c1` tree on Linux 3.15 and Windows 3.15 (it is gated to 3.15+, so the other lanes skip it; the reruns on 3.14 and 3.13 skipped as expected).

Sources: Linux (WSL) `~/pyjvm-work/logs/pyjvm-n3-A-ff9a20a/{pytest,methodsize,conf315,conf314,conf313,strict}.log` and `E:\pyjvm-work\n3\t15\lfull.out`; Windows `E:\pyjvm-work\n3\t15\wlogs\{wfull-pytest.log,wfull-conf315.log,wfull-conf314.log,wfull-conf313.log}`; reruns `E:\pyjvm-work\c1\fp_win.log` and `fp_linux.out`. Per-case results of every lane and OS: `work/c1/baseline_cases.tsv` (os, lane, case, status; the `format_percent` row of 3.15 is the c1 rerun).

## Totals

| OS | Lane | Passed | Failed | Skipped (version-gated) |
| --- | --- | --- | --- | --- |
| Linux | 3.15 | 423 | 3 | 3 |
| Linux | 3.14 | 409 | 2 | 18 |
| Linux | 3.13 | 400 | 2 | 27 |
| Windows | 3.15 | 426 | 0 | 3 |
| Windows | 3.14 | 411 | 0 | 18 |
| Windows | 3.13 | 402 | 0 | 27 |

Other gates (ff9a20a):

| OS | Gate | Result |
| --- | --- | --- |
| Linux | pytest (full) | 236 passed, 3 skipped in 717.00s (0:11:56) |
| Linux | methodsize --runtime | 5459 methods checked, 0 over 8000 bytes |
| Linux | strict lane (3.15) | strict totals: {'PASS': 808, 'UNSUPPORTED': 0, 'FAIL': 0, 'ERROR': 0} |
| Windows | pytest (full) | 138 passed, 104 skipped in 1114.63s (0:18:34) |
| Windows | methodsize --runtime | 5459 methods checked, 0 over 8000 bytes |
| Windows | strict lane | not run (the strict lane is Linux-only) |

## Linux, 3.15: 423 passed, 3 failed, 3 skipped

- format_percent: PASS at ff9a20a, PASS at c1 (rerun alone)
- Failing: 
  - `socket_posix_names`: stdout differs
  - `time_struct_time_and_strftime`: stdout differs
  - `zlib_streams`: stdout differs
- Skipped: 
  - `annotations_eager`: requires python < 3.14
  - `annotations_eager_function`: requires python < 3.14
  - `lazy_import_identifier`: requires python < 3.15

## Linux, 3.14: 409 passed, 2 failed, 18 skipped

- Failing: 
  - `socket_posix_names`: stdout differs
  - `time_struct_time_and_strftime`: stdout differs
- Skipped: 
  - `annotations_eager`: requires python < 3.14
  - `annotations_eager_function`: requires python < 3.14
  - `array_315_codes`: requires python >= 3.15
  - `binascii_base64_315`: requires python >= 3.15
  - `complex_arithmetic`: requires python >= 3.15
  - `complex_constructor`: requires python >= 3.15
  - `format_bytes_percent`: requires python >= 3.15
  - `format_cpython_port`: requires python >= 3.15
  - `format_frac_grouping`: requires python >= 3.15
  - `format_percent`: requires python >= 3.15
  - `frozendict_basic`: requires python >= 3.15
  - `hash_string_kw_315`: requires python >= 3.15
  - `lazy_import_basic`: requires python >= 3.15
  - `not_implemented`: requires python >= 3.15
  - `percent_mapping_errors`: requires python >= 3.15
  - `support_helpers`: requires python >= 3.15
  - `typeparams_sentinel`: requires python >= 3.15
  - `zlib_315`: requires python >= 3.15

## Linux, 3.13: 400 passed, 2 failed, 27 skipped

- Failing: 
  - `socket_posix_names`: stdout differs
  - `time_struct_time_and_strftime`: stdout differs
- Skipped: 
  - `annotations_deferred_class`: requires python >= 3.14
  - `annotations_deferred_conditional`: requires python >= 3.14
  - `annotations_deferred_exec`: requires python >= 3.14
  - `annotations_deferred_function`: requires python >= 3.14
  - `annotations_deferred_function_attrs`: requires python >= 3.14
  - `annotations_deferred_future`: requires python >= 3.14
  - `annotations_deferred_syntax`: requires python >= 3.14
  - `array_315_codes`: requires python >= 3.15
  - `ast_compare`: requires python >= 3.14
  - `ast_feature_version_314`: requires python >= 3.14
  - `binascii_base64_315`: requires python >= 3.15
  - `complex_arithmetic`: requires python >= 3.15
  - `complex_constructor`: requires python >= 3.15
  - `format_bytes_percent`: requires python >= 3.15
  - `format_cpython_port`: requires python >= 3.15
  - `format_frac_grouping`: requires python >= 3.15
  - `format_percent`: requires python >= 3.15
  - `frozendict_basic`: requires python >= 3.15
  - `hash_string_kw_315`: requires python >= 3.15
  - `io_codecs_basic`: requires python >= 3.14
  - `io_memory`: requires python >= 3.14
  - `lazy_import_basic`: requires python >= 3.15
  - `not_implemented`: requires python >= 3.15
  - `percent_mapping_errors`: requires python >= 3.15
  - `support_helpers`: requires python >= 3.15
  - `typeparams_sentinel`: requires python >= 3.15
  - `zlib_315`: requires python >= 3.15

## Windows, 3.15: 426 passed, 0 failed, 3 skipped

- format_percent: FAIL at ff9a20a, PASS at c1 (rerun alone)
- Failing: none
- Skipped: 
  - `annotations_eager`: requires python < 3.14
  - `annotations_eager_function`: requires python < 3.14
  - `lazy_import_identifier`: requires python < 3.15

## Windows, 3.14: 411 passed, 0 failed, 18 skipped

- Failing: none
- Skipped: 
  - `annotations_eager`: requires python < 3.14
  - `annotations_eager_function`: requires python < 3.14
  - `array_315_codes`: requires python >= 3.15
  - `binascii_base64_315`: requires python >= 3.15
  - `complex_arithmetic`: requires python >= 3.15
  - `complex_constructor`: requires python >= 3.15
  - `format_bytes_percent`: requires python >= 3.15
  - `format_cpython_port`: requires python >= 3.15
  - `format_frac_grouping`: requires python >= 3.15
  - `format_percent`: requires python >= 3.15
  - `frozendict_basic`: requires python >= 3.15
  - `hash_string_kw_315`: requires python >= 3.15
  - `lazy_import_basic`: requires python >= 3.15
  - `not_implemented`: requires python >= 3.15
  - `percent_mapping_errors`: requires python >= 3.15
  - `support_helpers`: requires python >= 3.15
  - `typeparams_sentinel`: requires python >= 3.15
  - `zlib_315`: requires python >= 3.15

## Windows, 3.13: 402 passed, 0 failed, 27 skipped

- Failing: none
- Skipped: 
  - `annotations_deferred_class`: requires python >= 3.14
  - `annotations_deferred_conditional`: requires python >= 3.14
  - `annotations_deferred_exec`: requires python >= 3.14
  - `annotations_deferred_function`: requires python >= 3.14
  - `annotations_deferred_function_attrs`: requires python >= 3.14
  - `annotations_deferred_future`: requires python >= 3.14
  - `annotations_deferred_syntax`: requires python >= 3.14
  - `array_315_codes`: requires python >= 3.15
  - `ast_compare`: requires python >= 3.14
  - `ast_feature_version_314`: requires python >= 3.14
  - `binascii_base64_315`: requires python >= 3.15
  - `complex_arithmetic`: requires python >= 3.15
  - `complex_constructor`: requires python >= 3.15
  - `format_bytes_percent`: requires python >= 3.15
  - `format_cpython_port`: requires python >= 3.15
  - `format_frac_grouping`: requires python >= 3.15
  - `format_percent`: requires python >= 3.15
  - `frozendict_basic`: requires python >= 3.15
  - `hash_string_kw_315`: requires python >= 3.15
  - `io_codecs_basic`: requires python >= 3.14
  - `io_memory`: requires python >= 3.14
  - `lazy_import_basic`: requires python >= 3.15
  - `not_implemented`: requires python >= 3.15
  - `percent_mapping_errors`: requires python >= 3.15
  - `support_helpers`: requires python >= 3.15
  - `typeparams_sentinel`: requires python >= 3.15
  - `zlib_315`: requires python >= 3.15

## Notes on the failures

- `time_struct_time_and_strftime` (Linux, every lane) and `zlib_streams` (Linux 3.15) fail at the N2/N3 baseline already; both pass on Windows.
- `socket_posix_names` (Linux, every lane): the diff is the two known lines, `gai idna` (no idna codec) and `gethostname` (pyJVM raises AttributeError, there is no `os.uname`). C1 ticket 3 adds `os.uname`.
- `format_percent` on Windows 3.15 failed at ff9a20a (the reference CPython built a ~93 GiB string); it passes at `c1` (rerun above). On Linux 3.15 it passed at ff9a20a and at `c1`.
- Guard self-check (`work/c1/regrtest_guard.py --self-check`): WSL CPython 3.15 only (with `PYJVM_CPYTHON_LIB=~/cpython/Lib`); not run on 3.13, 3.14 or Windows.
- Windows pytest: 104 skipped are the Linux-only tests (59 of N3's 61 new test functions are Linux-only).
- Windows `PyRuntime.getattr` is 7,858 bytes against the 8,000-byte methodsize limit (HANDOFF note for C1).


- 2026-12-14 (Q1c C25): the `time_struct_time_and_strftime` failure on Linux, every lane, is fixed (`time.gmtime` zone is `GMT` on Linux, `UTC` on Windows); it passes on all six lane and OS pairs. The remaining Linux baseline failure is `zlib_streams` (3.15).
