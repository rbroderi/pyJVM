# N6 curses ticket 9: cost of `_curses` under pyJVM against CPython

Report only; no optimisation was done. **No ratio is above 20**, so nothing is reported for action. Tree: slot A, n6 `1f4a1bf` plus the ticket 9 diff (no runtime file changed).
Linux only (there is no `_curses` on Windows). Lane 3.15: CPython 3.15.2 against pyJVM 3.15, WSL Ubuntu on the development PC, `TERM=xterm`, 24x80 private pty, one process per run,
each workload repeated 3 times in the same process (best of 3 is the figure; "all" lists the three, the first pyJVM figure includes JIT warm-up). Two complete runs.
Script `E:\pyjvm-work\n6\curses\t9\perf_bench.py` (the pty prologue of the conformance cases: descriptors 0 and 1 on a private pty drained by a thread, checked with `ttyname`, restored in `finally`); driver `perf_run.sh`;
raw outputs `logs/pf1-{cpy,jvm}.out` and `logs/pf2-{cpy,jvm}.out` next to it. One run-lock slot, nothing else running during a run (run 1 at load 1.2). pyJVM ran without `-Xverify:all`.

Workloads (all on `stdscr`, which is 24x80 after `initscr()`, `noecho()`, `cbreak()`):
1. 100,000 calls of `addch(5, 5, "x")` (the bound method taken out of the loop).
2. 10,000 calls of `addstr(3, 0, "x" * 40)`.
3. 1,000 times `addch(1, 1, <letter>)` then `refresh()`; the refresh really writes to the pty (the cell changes every time). The figure includes the 1,000 `addch` calls.
4. 100,000 calls of `getch()` after `nodelay(True)` with nothing to read (each returns -1; under pyJVM each is one lock round trip, `wgetch` and the end-of-input `poll`).

| Workload | CPython s (best of 3, run 1 / run 2) | pyJVM s (best of 3, run 1 / run 2) | pyJVM all (run 1) | Ratio (run 1 / run 2) |
| --- | --- | --- | --- | --- |
| `addch` x 100,000 | 0.0056 / 0.0057 | 0.0529 / 0.0561 | 0.2561 0.1203 0.0529 | 9.4 / 9.8 |
| `addstr` of 40 characters x 10,000 | 0.0078 / 0.0076 | 0.0156 / 0.0160 | 0.0316 0.0161 0.0156 | 2.0 / 2.1 |
| `refresh` x 1,000 (with one `addch` each) | 0.0290 / 0.0251 | 0.0367 / 0.0360 | 0.0475 0.0367 0.0370 | 1.3 / 1.4 |
| `nodelay` `getch` x 100,000 | 0.0665 / 0.0668 | 0.1197 / 0.1170 | 0.1378 0.1197 0.1784 | 1.8 / 1.8 |

Ratio = pyJVM best / CPython best. `addch` is the slowest relative to CPython: about 530-560 ns a call against 56-57 ns (CPython's call is a few C instructions; pyJVM's is the argument
conversion, the global lock and the `MethodHandle` downcall; the ticket 1 spike measured the same order). Its first repetition costs 0.25 s (about 2.5 us a call while the JIT warms up).
The absolute figures are small: a 24x80 screen full of `addch` calls takes about 1 ms. Not measured: other lanes, a larger window, `getch` with a real input stream, `refresh` of a screen that changes completely,
cold start of the first `initscr`.
