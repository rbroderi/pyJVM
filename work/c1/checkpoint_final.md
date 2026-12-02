# C1 final C-full (after waves F-H)

**Tree:** `c1` at `d45f12d`. Tickets 15, 16, 17 and 19 have merged since C-E (`22c9653`). Ticket 18 (`a8e7edb`, docs and reruns only, no runtime or test change) merged after the run started.

**When:** 2026-12-02.
- Linux: about 12:25 to 13:21.
- Windows: 13:22 to 14:26.

Every step took the exclusive run lock and ran under its own timeout, one after another. Nothing hung, and the JVM watch reported no JVM past 32 minutes.

**Scripts:**
- Linux: `E:\pyjvm-work\c1\cc\lfull.sh` + `gate_step.sh`, run on clone `~/pyjvm-c1-A`.
- Windows: `E:\pyjvm-work\c1\cfull\wfull.ps1`, run on worktree `wt-c1-A`. It is C-E's script with its own log directory and lock label.

**Strict cache (C1-F8):** before the Linux run, the strict cache directories and the old `strict.log` were moved aside (`*.ce2-22c9653`). The strict log starts with "0 of 32 units already done, 32 to run", so the strict lane ran fresh.

**Comparison:** C-C's `compare.py`, by case name against `work/c1/baseline_cases.tsv`.

**Logs:**
- Linux: `~/pyjvm-work/logs/pyjvm-c1-A-d45f12d/`, copied to `E:\pyjvm-work\c1\cfull\linux\`, with `compare.txt`.
- Windows: `E:\pyjvm-work\c1\cfull\wlogs\`, with `compare.txt`.

## Totals

| OS | Gate | Final | C-E | Baseline |
| --- | --- | --- | --- | --- |
| Linux | pytest (full) | 244 passed, 3 skipped (21:17) | 243 / 3 | 236 / 3 |
| Linux | methodsize | 5718 methods, 0 over 8000 bytes | 5691, 0 over | 5459, 0 over |
| Linux | 3.15 | 450 passed, 3 failed, 3 skipped | 446 / 3 / 3 | 423 / 3 / 3 |
| Linux | 3.14 | 436 passed, 2 failed, 18 skipped | 432 / 2 / 18 | 409 / 2 / 18 |
| Linux | 3.13 | 426 passed, 3 failed, 27 skipped | 423 / 2 / 27 | 400 / 2 / 27 |
| Linux | strict (3.15) | PASS 808, FAIL 0, ERROR 0 | PASS 808 | PASS 808 |
| Windows | pytest (full) | 138 passed, 112 skipped (13:11) | 138 / 111 | 138 / 104 |
| Windows | methodsize | 5718 methods, 0 over 8000 bytes | 5691, 0 over | 5459, 0 over |
| Windows | 3.15 | 453 passed, 0 failed, 3 skipped | 449 / 0 / 3 | 426 / 0 / 3 |
| Windows | 3.14 | 438 passed, 0 failed, 18 skipped | 434 / 0 / 18 | 411 / 0 / 18 |
| Windows | 3.13 | 428 passed, 1 failed, 27 skipped | 425 / 0 / 27 | 402 / 0 / 27 |

The extra pytest test is ticket 15's `test_socket_type_immutable` in `tests/test_posix_socket_core.py`. It passes on Linux and is skipped on Windows with the rest of that POSIX file.

`compare.py` reports `problems: 0` for four lane runs and `problems: 1` for Linux 3.13 and Windows 3.13. The one problem in each is `threading_imports` (next section).

## `threading_imports` on 3.13: an older intermittent race

On both systems the 3.13 lane failed `threading_imports` with the same output:

```
CPython: '[] 8 1 1 OrderedDict\n200 True 200\n'
JVM:     '["KeyError(\'\')"] 7 1 1 OrderedDict\n200 True 200\n'
```

One of the eight threads that import `collections, heapq, bisect, functools, itertools, queue` at once got `KeyError('')`.

**It predates C1.**
- The N0 Linux log committed in the repository, `work/n0/logs/linux/conf313.log`, has the same failure with the same text.
- N0 runs at `7128aa1` (3.14) and `f9f2de8` (3.13) in `~/pyjvm-work/logs/` show it too.
- The case passed at the baseline, at C-C and at C-E.

**It is intermittent.** Rerun alone on Linux 3.13 at `d45f12d`, 10 times, each with fresh caches: 10 PASS.

**Not settled:** it failed in both 3.13 runs of this checkpoint, so C1 may have made the race more likely, for example through ticket 16's hook check on every method call. The cause is not found; it needs its own ticket (concurrent first import of a module: what raises `KeyError('')`).

Apart from this case, the failing sets are exactly the baseline's:
- Linux 3.15: `socket_posix_names`, `time_struct_time_and_strftime`, `zlib_streams`.
- Linux 3.14 and 3.13: the first two of those.
- Windows: none.

## Comparison with the baseline, by case name

**Regressions:** apart from `threading_imports` above, no case that passed at the baseline fails or is missing, on any lane of either system.

**Directory cases:** all 15 pass on every lane and system.

**New cases:** all 27 cases new in C1 pass on all three lanes on both systems. That is C-E's 23 plus these 4:

| Case | Ticket | Windows |
| --- | --- | --- |
| `immutable_type_flag` | T15 (072e77d) | portable, passes |
| `method_wrapper_types` | T17 (e755446) | portable, passes |
| `attr_hook_getattribute` | T16 (22f1a76) | portable, passes |
| `class_rename` | T19 (e54b09b) | portable, passes |

## Windows changes (owner Q6)

**No change in baseline results**, apart from the `threading_imports` race above, which is not Windows-specific. Every other Windows case that passed before still passes, and a pass means the output equals the lane's CPython.

**No `Windows*` file changed in C1:** `git diff 0cc3f40~1 HEAD -- runtime/pyjvm315/runtime/Windows*` is empty.

**The wave F-G fixes are all portable.** They change object-model behaviour that both systems share. Each reaches Windows only through the new cases above, which pass against CPython on Windows 3.13-3.15:
- T15: the immutable type flag. Setting or deleting an attribute of an immutable type raises "cannot set 'N' attribute of immutable type 'M'". The only type flagged so far is `socket.socket`'s base, a POSIX module, so Windows sees the new text only for builtin types.
- T16: user `__getattribute__` hooks run for explicit attribute reads and method calls, and implicit special lookups skip them. On Windows this changes behaviour only for programs that define the hook.
- T17: method-wrapper, wrapper-descriptor and method-descriptor type names; `__self__`, `__name__`, `__qualname__`, `__objclass__` on bound builtin methods. This changes what `type(x.__call__)` and the reprs of these objects print, on both systems.
- T19: `C.__name__` and `C.__qualname__` assignment takes effect, and reprs use `__qualname__`. Except-matching still uses the creation name, so a rename does not change what an `except` catches.

**Each ticket's HANDOFF entry** gives the before and after behaviour and the CPython reference.

**POSIX isolation:** the Windows pytest run had 0 failures, and it includes `test_windows_never_loads_posix_ffm`, which runs only on Windows.

## Verdict

C1's final C-full passes, with one open item: the older `threading_imports` race on 3.13, which needs its own ticket. Every other gate matches or improves on C-E and the baseline, and all 27 new cases pass on all six lane runs.
