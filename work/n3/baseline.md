# N3 baseline: N0 ticket 14 full gates (B3)

B3 = `f03ada6` (tip of `n0-t14`; the N3 branch `n3` is cut from it, `fa5e5ac` adds only the plan and a HANDOFF line).
The full gates ran at **`7128aa1`** (N0 ticket 14, `PYJVM_POSIX_FDS=nio` removed), the commit before `f03ada6`;
`git diff --stat 7128aa1 fa5e5ac` shows only `HANDOFF.md` and `work/n3_plan.md`, so the runtime and tests are identical
to `n3`'s. Sources: HANDOFF.md, entry "N0 ticket 14 gates at `7128aa1`"; WSL logs
`~/pyjvm-work/logs/pyjvm-n0-7128aa1/` (`conf313.log`, `conf314.log`, `conf315.log`, `pytest.log`, `methodsize.log`,
`strict.log`; L-full, exclusive lock); Windows logs `E:\pyjvm-work\n0t14\logs\` (`t14-wfull-conf313/314/315.log`,
`t14-wfull-pytest.log`; W-full, exclusive lock). Case names below were read from those logs (the conformance logs name
only SKIP and FAIL cases; passing cases are counted, not named). Compare later gates by case name against this file.

Hosts: Linux = WSL Ubuntu 24.04, glibc 2.39, kernel 6.6.87.2, x86-64, reference lanes 3.13.18 / 3.14.10 / 3.15.2.
Windows = Windows 11, venvs `E:\pyjvm\.venv313/314/315`.

## Totals

| Gate | Linux (WSL) | Windows |
| --- | --- | --- |
| pytest (`tests/`) | 175 passed, 3 skipped, 0 failed | 136 passed, 45 skipped, 0 failed (Linux-only tests skip) |
| methodsize `--runtime` | 0 of 5144 methods over 8000 bytes | 0 of 5144 (same run, printed at the head of the W-full pytest log) |
| conformance 3.15 | 413 passed, 2 failed, 3 skipped | 415 passed, 0 failed, 3 skipped |
| conformance 3.14 | 398 passed, 2 failed, 18 skipped | 400 passed, 0 failed, 18 skipped |
| conformance 3.13 | 390 passed, 1 failed, 27 skipped | 391 passed, 0 failed, 27 skipped |
| strict lane | 808 PASS, 0 UNSUPPORTED, 0 FAIL, 0 ERROR (32 units) | not run (Linux only) |

Each conformance lane has 418 cases (passed + failed + skipped). "Unsupported" is 0 everywhere. The Windows results are
identical by name to the N2 W-full (`2fe47eb`: 3.15 415/0/3, 3.14 400/0/18, 3.13 391/0/27).

## Failing conformance cases (Linux only; Windows has none)

| Lane | Failing case | Note |
| --- | --- | --- |
| 3.15 | `time_struct_time_and_strftime` | stdout differs (timezone name `GMT` vs `UTC`); same case fails on 3.14 and 3.13 |
| 3.15 | `zlib_streams` | stdout differs; passes on 3.14 and 3.13 |
| 3.14 | `time_struct_time_and_strftime` | stdout differs |
| 3.14 | `threading_imports` | stdout differs in this run only: the known flaky case (N0 baseline); rerun alone 5 of 5 PASS |
| 3.13 | `time_struct_time_and_strftime` | stdout differs |

The extra Windows passes (3.15: 415 vs 413, 3.14: 400 vs 398, 3.13: 391 vs 390) are exactly the failing cases above.
`threading_imports` is the only case that may differ between two Linux runs at the same tree; a later gate that fails
it must rerun it alone before it counts as a regression.

## Skipped conformance cases (version-gated; identical lists on Linux and Windows, checked by name)

The runner's reason is "requires python >= X" or "< X".

### 3.13 (27)
- annotations_deferred_class.py (>= 3.14)
- annotations_deferred_conditional.py (>= 3.14)
- annotations_deferred_exec.py (>= 3.14)
- annotations_deferred_function.py (>= 3.14)
- annotations_deferred_function_attrs.py (>= 3.14)
- annotations_deferred_future.py (>= 3.14)
- annotations_deferred_syntax.py (>= 3.14)
- array_315_codes.py (>= 3.15)
- ast_compare.py (>= 3.14)
- ast_feature_version_314.py (>= 3.14)
- binascii_base64_315.py (>= 3.15)
- complex_arithmetic.py (>= 3.15)
- complex_constructor.py (>= 3.15)
- format_bytes_percent.py (>= 3.15)
- format_cpython_port.py (>= 3.15)
- format_frac_grouping.py (>= 3.15)
- format_percent.py (>= 3.15)
- frozendict_basic.py (>= 3.15)
- hash_string_kw_315.py (>= 3.15)
- io_codecs_basic.py (>= 3.14)
- io_memory.py (>= 3.14)
- lazy_import_basic.py (>= 3.15)
- not_implemented.py (>= 3.15)
- percent_mapping_errors.py (>= 3.15)
- support_helpers.py (>= 3.15)
- typeparams_sentinel.py (>= 3.15)
- zlib_315.py (>= 3.15)

### 3.14 (18)
- annotations_eager.py (< 3.14)
- annotations_eager_function.py (< 3.14)
- array_315_codes.py (>= 3.15)
- binascii_base64_315.py (>= 3.15)
- complex_arithmetic.py (>= 3.15)
- complex_constructor.py (>= 3.15)
- format_bytes_percent.py (>= 3.15)
- format_cpython_port.py (>= 3.15)
- format_frac_grouping.py (>= 3.15)
- format_percent.py (>= 3.15)
- frozendict_basic.py (>= 3.15)
- hash_string_kw_315.py (>= 3.15)
- lazy_import_basic.py (>= 3.15)
- not_implemented.py (>= 3.15)
- percent_mapping_errors.py (>= 3.15)
- support_helpers.py (>= 3.15)
- typeparams_sentinel.py (>= 3.15)
- zlib_315.py (>= 3.15)

### 3.15 (3)
- annotations_eager.py (< 3.14)
- annotations_eager_function.py (< 3.14)
- lazy_import_identifier.py (< 3.15)

## pytest skips and not-recorded items

- The pytest logs are in dots-and-counts form: the names of the 3 (Linux) and 45 (Windows) skipped tests were not
  recorded and the gate was not rerun. The Windows count is larger because the Linux-only tests (N0, N1 and N2 POSIX
  tests) skip there.
- The Windows `hs_err` check was not part of the ticket 14 W-full logs; Windows has no strict lane.
- Nothing in this baseline involves sockets: N3's own cases (`socket_posix_basic`, `socket_posix_names`,
  `socket_posix_msg`, `selectors_basic`, `asyncio_tcp_echo`, `socketserver_http_loopback`, in `work/n3/cases/`) are
  drafts and are not part of the 418 cases yet.
