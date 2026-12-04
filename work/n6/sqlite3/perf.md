# N6 ticket 11: cost of `_sqlite3` under pyJVM against CPython

Report only; no optimisation was done (no ratio is above 20). Tree: slot A, n6 `7bf16c0`. Library: vendored SQLite 3.53.1 on both sides
(trace `vendored 3.53.1`; the CPython 3.15.2 references also report 3.53.1). Lane 3.15, `:memory:` databases, one process per
run, each measurement repeated 3 times in the same process (best of 3 is the figure; "all" lists the three, the first may include JVM warm-up).
Script `E:\pyjvm-work\n6\sqlite\t11\perf_bench.py`; raw outputs `perf-{cpy,jvm}-{win,lin}-315.txt` next to it. One run-lock slot, nothing else running during a run.
pyJVM ran without `-Xverify:all`. Machine: the development PC (Windows 11) and its WSL Ubuntu.

Workloads:
1. `executemany("insert into t values (?, ?, ?, ?)", rows)` of 100,000 prebuilt tuples (int, str, float, bytes) plus `commit()`.
2. `execute(<recursive CTE of 1,000,000 rows x 4 columns: int, int, text, real>).fetchall()`.
3. 100,000 calls of a Python function registered with `create_function`, run as `select sum(f(x)) from <CTE of 100,000 rows>` (the function increments a counter and adds 1).

| Workload | OS | CPython s | pyJVM s (best) | pyJVM all | Ratio |
| --- | --- | --- | --- | --- | --- |
| executemany 100,000 rows | Windows | 0.044 | 0.290 | 0.399 0.303 0.290 | 6.6 |
| executemany 100,000 rows | Linux | 0.034 | 0.284 | 0.412 0.284 0.284 | 8.4 |
| fetchall 1,000,000 x 4 | Windows | 0.487 | 0.307 | 0.335 0.307 0.342 | 0.63 |
| fetchall 1,000,000 x 4 | Linux | 0.507 | 0.358 | 0.358 0.445 0.382 | 0.71 |
| 100,000 Python function calls | Windows | 0.023 | 0.075 | 0.116 0.082 0.075 | 3.3 |
| 100,000 Python function calls | Linux | 0.018 | 0.097 | 0.137 0.097 0.210 | 5.4 |

CPython figures are the best of 3 (all three within 0.002 s of each other except fetchall Windows 0.487-0.489 and Linux 0.507-0.520).
Ratio = pyJVM best / CPython best. Every ratio is far below the threshold of 20; fetch is faster than CPython, `executemany` is the slowest relative
to CPython (about 7-8 times, 0.3 s absolute). Not measured: cold-start cost of the first call (included in the first of the three), other lanes, file databases, concurrent use.
