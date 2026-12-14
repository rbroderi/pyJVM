# Phase 4 audit: what is in this directory and how to rerun one module

The audit measures which modules of the roadmap's tier table (`tools/phase4_modules.json`, 94 entries: the roadmap's own plus
30 proposed-tier entries) import on pyJVM, and how much of CPython's own test file for each one pyJVM passes. The tool is
`tools/phase4_audit.py`; its tests are `tests/test_phase4_audit.py`.

| file | written by | content |
| --- | --- | --- |
| `imports-<os>-<lane>.tsv` | `imports` | one row per import name: CPython result, pyJVM result, status |
| `tests-<os>-315/<test id>.json` | `tests` | both sides' `RESULT`/`SKIPREASON` lines, wall times, outcome, attempts, hang finding |
| `deselect.txt` | by hand (standing rules) and `tests` (hangs) | deselected tests, a reason on every line |
| `budget-*.json`, `progress-*.log`, `not-run-*.txt`, `crashes/` | `tests` | run bookkeeping |
| `GAPS.md`, `gaps.json` | `report` only | the gap list; never edit them, fix the tool |

`<os>` is `windows` or `linux`; each OS is measured on its own machine (Windows in a slot of `E:\pyjvm-work`, Linux in a WSL
clone), and the result files of the two are collected in one `--out` directory before `report` runs.

## Rerun one module

A module name is the `module` key of the table (`bisect`, `_pyio`, `hashlib`, `xml.etree`), not a test id; `--only a,b` takes a
comma list. Both commands measure the host OS only. Use the lane's interpreter (`.venv315` of the main checkout) and a
scratch `--out` directory first, so that the committed measurements stay as they are until you mean to replace them.

Windows (PowerShell, from the checkout):

```
$env:PYJVM_WORK = 'E:\pyjvm-work'
$py = 'E:\pyjvm\.venv315\Scripts\python.exe'
& $py tools/phase4_audit.py imports --lane 315 --out $env:TEMP\a4 --only bisect
& $py tools/phase4_audit.py tests   --lane 315 --out $env:TEMP\a4 --only bisect --timeout 1800 --redo
```

WSL (bash, in the WSL clone, with the lane venv of that clone; `PYJVM_LOCK` is the path of the run-lock file that Windows
reaches as `$PYJVM_WORK\run.lock`, so both OSes share the same slots):

```
. ~/pyjvm-env.sh
export PYJVM_LOCK=/mnt/e/pyjvm-work/run.lock
.venv315/bin/python tools/phase4_audit.py tests --lane 315 --out /tmp/a4 --only bisect --redo
```

- `imports` runs one JVM per import name and one CPython run, each under a 120 s timeout (a timeout is repeated once). With
  `--only` it replaces only the rows of the named modules in `imports-<os>-<lane>.tsv`. `--lane 313` and `--lane 314` work
  for imports; for `tests` they need `--corpus` (a `Lib` directory of that CPython version, outside the repository).
- `tests` runs each test id of the module once on CPython and once on pyJVM (default timeout 1800 s per process, per test id).
  `--redo` replaces an existing result file; without it an id that has a file is kept. The corpus is `PYJVM_CPYTHON_LIB`, else
  `E:/cpython/Lib` or `~/cpython/Lib`. A pyJVM timeout is rerun once with `-v` (900 s) and the stuck test is appended to
  `work/q2/audit/deselect.txt` of the checkout (not of `--out`); look at that file after a run and revert the line if you
  were only experimenting. Every JVM run holds a run-lock slot; set `PYJVM_WORK` (Windows) or `PYJVM_LOCK` (WSL) first.
- The first run after a code change builds the runtime (a cold build can take most of an hour; it runs in a child with a
  3600 s limit). Do not start a second full suite on the same checkout at the same time.
- To look at one test file directly, with CPython's own output beside pyJVM's, use
  `tools/run_cpython_test.py --corpus E:\cpython\Lib test_bisect` (and `-k PATTERN` for one test).

## Regenerate the report

`report` reads everything under `--out` (no JVM is started, no network, no clock), so one Windows run is enough:

```
& $py tools/phase4_audit.py report --out work/q2/audit
```

It writes `GAPS.md` and `gaps.json` there; the same inputs give the same bytes (run it twice and diff). If you measured into
a scratch directory, copy the changed `tests-<os>-315/*.json` and the changed rows of the `imports-*.tsv` files into
`work/q2/audit` first, then run `report`. The pytest `tests/test_phase4_audit.py::test_report_is_deterministic_and_every_gap_has_one_class`
fails when the committed `GAPS.md`/`gaps.json` no longer match what `report` writes from the committed measurements.

A gap closes when `tests --lane 315 --only <module>` shows `meets-floor` on every OS the module exists on (plan section 6,
rule 5); the last ticket of a group reruns `report` and commits the new files.

## Reading the status words

- Test id: `meets-floor`, `below-floor` (pyJVM passes under 95% of the tests CPython passes, implementation-detail skips
  left out), `test-import-error` (the test file does not load; the cause is in the JSON), `crash` (the JVM died: `hs_err`),
  `uncaught-exception` (the run ended with exit status 1 on an uncaught Python exception and no SUMMARY line; no JVM crash),
  `timeout`, `no-data` (CPython passes none of its tests here), `not-run` (no result file).
- Module: the worst of its test ids, except that an import failure settles it first (`import-fail`), `no-data` ids count only
  when every id of the module is `no-data`, `absent-ok` means CPython lacks the module on that OS too, `no-test` means the table
  lists no test id. Tier E modules: `tier-e-ok`, `tier-e-generic` (right type and `name`, no pyJVM reason in the text: a gap),
  `tier-e-wrong`.
- Gap class (one per gap, from the status): `import`, `test-import`, `crash`, `uncaught-exception`, `timeout`, `below-floor`,
  `tier-e`, `not-run`, `no-data`, `cpython-error`.
- `gaps.json` test rows: `cpython_ok` is D (tests CPython passes, implementation-detail skips removed), `jvm_ok` is N (of those,
  the ones pyJVM passes), `impl_detail` the skips removed, `rate` N/D, `seconds` the pyJVM wall time of the final run.
- Clusters group the failing tests by exception type and the first 60 characters of the message, read from the saved stderr of
  the pyJVM run. The result file keeps only the last 3000 characters of stderr, so a run with many failures names the last
  few; the rest is the `unknown` cluster (a count, not a cause). Rerun the id with `tools/run_cpython_test.py` to see them all.
  The tier tables and gap tables show the `unknown` count in its own column ("failing, cause not in saved stderr").
- C-accelerator tests (owner decision, 2026-12-12): CPython's test files run most tests twice, on the pure-Python module and
  on its C accelerator. The tool recognises the C variants by one rule (`C_ACCEL_MODULES`, `C_ACCEL_CLASS`, `C_ACCEL_SKIP` in
  `tools/phase4_audit.py`). Those tests count for the C module's own row only: a test id of module `M` is charged to the C
  module `T` when `C_ACCEL_MODULES` maps its test file to `T`, `T` is not `M`, and `T` is a row of the table on that OS with no
  test id of its own (`_heapq`, `_bisect`, `_pickle`, `_datetime`, `_functools`, `_stat`, `_decimal`, `_hmac`, `_json`). The
  pure-Python module's floor, status, `D`, `N` and `rate` leave them out; the C row has them as its evidence
  (`c_accel_evidence_from`). `operator` and `warnings` (no `_operator`/`_warnings` row: pyJVM implements both in Java) and
  `_asyncio` (the C tests are its own) keep their C classes. The same id gives the same status in `tests` (`MODULE` lines) and
  in `report` (one function, `id_status`, with the charge). `gaps.json` has `c_accel_tests` (`cpython_ok`, `jvm_ok`: every
  C-accelerator test of the module's files, charged or not; `rate_including`, `status_including`: the module as measured with them counted), `c_accel_evidence_from` and
  `c_accel_in` (the gap ids that carry the module's C tests). The tier tables add the column "N/D with C-accelerator tests
  counted" (only for modules with tests charged away; the records hold `Dc`/`Nc` for all C tests and `Dc_charged`/`Nc_charged` for
  the charged ones); the "Owner decision" section at the top of GAPS.md records the decision and gives the counts both ways.
- Without a corpus, a `pkg.*` set is rebuilt from the result files plus the ids in `progress-<os>-315.log` and
  `not-run-<os>-315.txt`; a recorded member with no result file is `not-run`.
