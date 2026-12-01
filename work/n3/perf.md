# N3 ticket 14, part 2: performance of the POSIX `_socket` on pyJVM against CPython 3.15

Base `b98ff3b`, Linux (WSL), 3.15 lane. Scripts: `work/n3/perf/perf14.py` (items a-g), `run_jvm14.py`, `perf14.sh` (driver). Raw log:
`E:\pyjvm-work\n3\t14\perf_run1.log`. One lock slot, one JVM at a time, nothing else of mine running. Three rounds, each round CPython then pyJVM, both
warm (each item does a warm-up of one fifth of its size inside the same process first; JVM class cache warm from part 1). Seconds, median of three.
Every socket: 127.0.0.1, port 0, timeout 10 s or less, all closed; (d) is numeric (`AI_NUMERICHOST|AI_NUMERICSERV`).

| Item | CPython (s) | pyJVM (s) | pyJVM / CPython | Flag |
| --- | --- | --- | --- | --- |
| (a) 20 000 one-byte round trips, `socketpair` | 0.1491 | 0.2401 | 1.6x | |
| (b) 64 MiB over loopback TCP, 64 KiB writes | 0.0250 | 0.1429 | 5.7x | |
| (c) 2 000 connect/accept/close | 0.0908 | 0.2632 | 2.9x | |
| (d) 5 000 numeric `getaddrinfo` | 0.0070 | 0.0876 | 12.5x | **above 10x** |
| (e) 2 000 asyncio stream echo round trips (64 B) | 0.0593 | 2.0567 | 34.7x | **above 10x** |
| (f) 200 `http.client` GETs, one connection, `http.server` (1 KiB, HTTP/1.1) | 0.0392 | 0.3439 | 8.8x | |
| (g) idle blocking `recv`, main thread, `_signal` imported: CPU over 10 s | 0.00 s | 0.02 s = 0.2% of one CPU | | below 2% |
| (g2) same with `settimeout(10)` | 0.00 s | 0.02 s = 0.2% | | below 2% |

Rounds (CPython / pyJVM): (a) .1491 .1465 .1503 / .2263 .2401 .2443; (b) .0253 .0248 .0250 / .1429 .1452 .1291; (c) .0933 .0908 .0890 / .2643 .2632 .2517;
(d) .0071 .0067 .0070 / .0876 .0974 .0864; (e) .0571 .0683 .0593 / 2.1086 1.9907 2.0567; (f) .0392 .0351 .0420 / .3295 .4118 .3439.
(g) is read from `/proc/self/stat` (whole process, all threads, 10 ms ticks): 0.02 s in all three rounds, so at most about 0.2%; the figure for CPython is below one tick.

Load average (1/5/15 min) at the start of each run: round 1 CPython 2.87/5.51/5.65, pyJVM 2.63/5.24/5.56; round 2 2.47/4.99/5.47 and 2.37/4.77/5.38;
round 3 2.43/4.56/5.29 and 2.41/4.39/5.22. Tickets 12 and 13 were running at the same time in the other slots, so the timings may be skewed (the 1-minute
load was falling from about 5 to 2.4, never idle); the spread between rounds is under 20% for every item except (f) (25%), which is small against the ratios.

Flagged to the planner (a report, not a redesign); the review's second run (below) refines (d) and (e):
- **(e) 34.7x in the first run** (about 1 ms per round trip), 28x once the loops are repeated; see "Second run".
- **(d) 12.5x in the first run**, 7.7x warm; see "Second run".
- (b) 5.7x and (f) 8.8x are below the threshold; (f) is dominated by Python code in `http.server`/`http.client`.
- (g): no idle polling cost visible.
## Second run (after review): (d) and (e) split up, five consecutive loops each
Same driver, 3 rounds (log `E:\pyjvm-work\n3\t14\perf_run2.log`; load at the start of each run 2.3 to 2.5, 1-minute). `perf14.py` now times five consecutive loops
after the warm-up and prints the loop class and selector. Items a, b, c, f, g repeat run 1 within noise (a .1460/.2403, b .0260/.1306, c .0881/.2563, f .0358/.3336; g 0.02-0.03 s = 0.2-0.3% of one CPU, below 2%).

**(e) asyncio echo, 2 000 round trips** (seconds; each cell is the five loops of one round, then the median of the five):
- pyJVM, with the three `wait_for` per round trip: round 1: 2.161 1.594 1.525 1.563 1.338; round 2: 1.947 1.735 1.628 1.565 1.389; round 3: 1.932 1.641 1.544 1.480 1.411. Median of medians 1.563.
- CPython, same loops: flat 0.056 to 0.058 (median 0.0562). Ratio of medians **27.8x**.
- pyJVM, one `wait_for` around the whole loop (`e2`): 1.05 to 1.20, flat; median 1.089 against CPython 0.0500: **21.8x**.
- Loop class `_UnixSelectorEventLoop`, selector `EpollSelector` on both lanes (so pyJVM uses the real epoll path, not a fallback).
- Reading: the first loop after the 400-iteration warm-up is about 1.4x the fifth, so warm-up is part of it (the first run's 34.7x was the first timed loop); but
  the later loops stay flat at about 1.4 to 1.5 s, about 0.7 ms per round trip against 28 us. Removing two of three `wait_for` per round trip saves only about
  0.5 s of 1.56 s, so the remaining 1.1 s (about 0.5 ms per round trip, about 20x) is in the loop's run-once/epoll-wait/callback path or in Python-level asyncio code run by pyJVM; it is not warm-up and not
  the SAFETY-rule wrappers. Not traced further (no profile taken); a profile of the epoll wait path is the next step.

**(d) numeric `getaddrinfo`, 5 000 calls** (median of the five loops per round; the five loops follow):
- `socket.getaddrinfo` (Python wrapper with `IntEnum` conversion of family, type, proto, flags): pyJVM 0.0516 0.0515 0.0515 (loops 0.083 0.052 0.041 0.099 0.041 in round 1; first loop 0.061 to 0.083), CPython 0.0067 (median of rounds): **7.7x** warm, 11x for the first loop.
- `_socket.getaddrinfo` directly (no enum conversion): pyJVM 0.0068 0.0134 0.0080 (median 0.0080), CPython 0.0047: **1.7x**.
- Reading: the FFM call itself is cheap (1.6 us a call against 0.9 us). About 85% of pyJVM's time is the Python-level `_intenum_converter`/enum construction in `socket.getaddrinfo` (about 8.7 us a call against 0.4 us), which is core enum speed, not N3. Below the 10x threshold once warm.

Note for (f): with the default unbuffered `wfile`, headers and body go out as two sends and CPython itself needs about 45 ms per request (Nagle plus delayed ACK on loopback); the script sets `wbufsize` so that the item measures the socket path.
