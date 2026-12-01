# C1 checkpoint C-C (after waves A-C)

**Tree:** `c1` at `4dab6ad` (tickets 1, 2, 3, 4, 5, 6, 7, 8, 9, 20 merged).
**When:** 2026-12-01. Linux ran from 16:25 to 17:14 and Windows from 17:15 to about 18:20. Every step took the exclusive run lock and ran under its own timeout, one after another; nothing hung.

**Scripts:** `E:\pyjvm-work\c1\cc\lfull.sh` + `gate_step.sh` (Linux, clone `~/pyjvm-c1-A`) and `wfull.ps1` (Windows, worktree `wt-c1-A`).
**Comparison:** `compare.py` checks each case by name against `work/c1/baseline_cases.tsv`. The baseline collapses the 15 directory cases (each prints `main.py`), so they are counted separately.

**Logs:**
- Linux: `~/pyjvm-work/logs/pyjvm-c1-A-4dab6ad/` and `~/pyjvm-work/c1/cc/lfull.out`.
- Windows: `E:\pyjvm-work\c1\cc\wlogs\`.

## Totals

| OS | Gate | C-C | Baseline |
| --- | --- | --- | --- |
| Linux | pytest (full) | 243 passed, 3 skipped (15:17) | 236 passed, 3 skipped |
| Linux | methodsize | 5606 methods, 0 over 8000 bytes | 5459, 0 over |
| Linux | 3.15 | 437 passed, 3 failed, 3 skipped | 423 / 3 / 3 |
| Linux | 3.14 | 423 passed, 2 failed, 18 skipped | 409 / 2 / 18 |
| Linux | 3.13 | 414 passed, 2 failed, 27 skipped | 400 / 2 / 27 |
| Linux | strict (3.15) | PASS 808, FAIL 0, ERROR 0 | PASS 808 |
| Windows | pytest (full) | 138 passed, 111 skipped (13:00) | 138 passed, 104 skipped |
| Windows | methodsize | 5606 methods, 0 over 8000 bytes | 5459, 0 over |
| Windows | 3.15 | 440 passed, 0 failed, 3 skipped | 426 / 0 / 3 |
| Windows | 3.14 | 425 passed, 0 failed, 18 skipped | 411 / 0 / 18 |
| Windows | 3.13 | 416 passed, 0 failed, 27 skipped | 402 / 0 / 27 |

## Comparison with the baseline, by case name

- **Linux and Windows, every lane:** no case that passed at baseline fails or is missing, and no case changed status. The failing sets are the baseline's exactly:
  - Linux 3.15: `socket_posix_names`, `time_struct_time_and_strftime`, `zlib_streams`;
  - Linux 3.14 and 3.13: the first two;
  - Windows: none.
- All 15 directory cases pass on every lane and OS.
- The 14 new cases pass on all three lanes on both OSs:

| Case | Ticket | Windows |
| --- | --- | --- |
| `generator_suspend_statements` | T1 (0cc3f40) | portable, passes |
| `os_surrogate_paths` | T2 (4a12101); its ticket-20 section from T20 (f6f0430) | POSIX-only: prints `nt` and stops, as CPython does |
| `os_uname_mkfifo` | T3 (fbcb06b) | POSIX-only: prints `nt` and stops |
| `bytes_dunder_bytes`, `bytes_concat_buffer`, `dict_missing_bound_getitem` | T4 (a502419) | portable, pass |
| `exception_multi_base_mro` | T5 (4efb531) | portable, passes |
| `code_object_flags` | T6 (e927043) | portable, passes |
| `pickle_builtin_types`, `type_of_builtin_type` | T7 (02df482) | portable, pass |
| `object_slots_inherited`, `exception_class_slots`, `class_dict_view` | T8 (ccbec5e) | portable, pass |
| `buffer_protocol_pep688` | T9 (8c26928) | portable, passes |

- **Linux pytest, +7:** the 7 tests of the new `tests/test_posix_paths.py` (T20). All pass.
- **Windows pytest, +7 skipped:** the same 7 POSIX-only tests, skipped on Windows. Passed stays 138. `tests/test_import_runtime.py` changed by 2 lines in C1 and still passes.

## Windows changes, one by one (owner Q6)

- **No baseline Windows case changed its result.** Every existing Windows case passed before and passes now. A pass means pyJVM's output equals the lane's CPython, and the CPython interpreters did not change. So no existing Windows case changed its output either.
- **No `Windows*` file changed in C1:** `git diff 0cc3f40~1 HEAD -- runtime/pyjvm315/runtime/Windows*` is empty.
- **Portable fixes reach Windows only through the new cases in the table above.** Each case is checked against CPython on Windows 3.13-3.15 and passes. Each ticket's report gives the before-and-after output and why it is CPython's behaviour.
- **T2's `DirEntry.is_junction`** lives in `PosixOsPaths`, which Windows never loads. `test_windows_never_loads_posix_ffm` passed in the Windows pytest run.
- **T3's S-min** was not rerun after its review fixes. That is now covered: the Linux full pytest (243 passed, including the POSIX fd, process and socket tests) passes, and `os_uname_mkfifo` passes on all three Linux lanes. Every later ticket's S-min (T9: 97 passed) ran on a tree that includes T3.

## Verdict

C-C passes. Waves D-H may start.
