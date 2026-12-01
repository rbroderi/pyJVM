# N3 spike S3: JVM-side FFM probes of libc socket calls (ticket 1)

Date 2026-11-26. JDK `25.0.5.1` (`~/jdk-25`), WSL, glibc 2.39, x86-64. Plain `javac --release 25` and `java --enable-native-access=ALL-UNNAMED`; one run-lock slot per run, each run `setsid timeout 120 java ... < /dev/null`, one fresh JVM per probe mode. Source: WSL `~/pyjvm-work/n3/t1/Probe.java` (copy in `E:\pyjvm-work\n3\t1\scratch\`), runner `run.sh`. Handles as in plan 3.1 (errno via `Linker.Option.captureCallState("errno")`, `fcntl` variadic via `firstVariadicArg(2)`). Safety: 127.0.0.1 / AF_UNIX abstract names containing the pid / port 0 only; the only names resolved were `localhost` (AF_INET) and `no.such.invalid` with `AI_NUMERICHOST`; every blocking thread was a daemon joined with a bound, closed at the end. No hs_err/replay file anywhere, no leftover `Probe` process after the last run.

## Stop conditions

| Condition | Verdict |
| --- | --- |
| (b) `send` to a closed peer kills the JVM | **No.** JVM alive with and without `MSG_NOSIGNAL`; exit code 0 (item b). |
| (c) `getaddrinfo`/NSS crashes or fails for `localhost` | **No.** `localhost` with AF_INET resolves to 127.0.0.1; 8 x 200 calls: 1600 ok, 0 bad (item c). |
| (d) JVM exit hangs with a thread blocked in `accept` | **No.** `System.exit(0)` with daemon threads blocked in `accept4` and `recv`: rc 0, whole run 938 ms including the 500 ms the probe slept first (item d). |
| (f) slower than 20 us per round trip | **No.** 2.2 to 3.0 us for the full path, 2.9 to 3.9 us with `poll` (item f). |

No stop condition fired.

## a. socketpair, TCP on loopback

- `socketpair(AF_UNIX, SOCK_STREAM|SOCK_CLOEXEC)`: rc 0; `send` 2 bytes / `recv` 2 bytes OK (`hi`).
- TCP: `socket(AF_INET, SOCK_STREAM|SOCK_CLOEXEC)`, `bind(127.0.0.1:0)` rc 0, `getsockname` gives a port in 32768-60999, `listen(5)` 0.
- Client created with `SOCK_NONBLOCK`: `connect` -> `-115` (EINPROGRESS). `poll(POLLOUT)` revents = 4 at once. `getsockopt(SOL_SOCKET, SO_ERROR)` rc 0, value 0, optlen 4.
- Listener `poll(POLLIN)` revents 1. `accept4(lfd, sockaddr, &len, SOCK_CLOEXEC)` returns a descriptor; `len` written back 16, family 2, address `7f000001`.
- A second `connect` on the completed client returns 0 (matches plan 3.5: the third would be EISCONN; I did not probe the third).
- `FD_CLOEXEC` (fcntl F_GETFD): set on both socketpair ends, the listener, the client and the accepted socket (all five true).
- `O_NONBLOCK` (F_GETFL): listener false, client true (as created), accepted false (accept4 without `SOCK_NONBLOCK` gives a blocking socket whatever the listener is).
- A byte sent by the client arrives at the accepted socket.

## b. `send` after the peer closed (U1)

Each flag value ran in its own JVM; the peer is closed, a short sleep, then three `send` of 1 byte.

| flags | AF_UNIX stream pair (send1/2/3) | TCP loopback (send1/2/3) | JVM |
| --- | --- | --- | --- |
| 0 (no `MSG_NOSIGNAL`) | -32, -32, -32 | 1, -32, -32 | alive, exit 0 |
| `MSG_NOSIGNAL` (16384) | -32, -32, -32 | 1, -32, -32 | alive, exit 0 |

So on TCP the first send after the peer closed succeeds and the second returns `EPIPE` (plan 3.5 confirmed); on a Unix stream pair already the first fails with `EPIPE`. SIGPIPE is harmless in this JVM even without the flag (HotSpot ignores it), so the plan's "always add `MSG_NOSIGNAL`" is belt and braces, as intended.

## c. Resolver and NSS inside the JVM

- `getaddrinfo("127.0.0.1", "80", NULL)`: rc 0, three entries (`ai_flags` 40 = `AI_V4MAPPED|AI_ADDRCONFIG`, the glibc default for NULL hints, family 2; types 1/6, 2/17, 3/0), `ai_addrlen` 16, `127.0.0.1` port 80, canonname NULL; walked via `ai_next` @40 and freed with `freeaddrinfo`.
- `getaddrinfo("localhost", NULL, {AF_INET})`: rc 0, three entries (stream, dgram, raw), `127.0.0.1`, port 0; freed. (Source `/etc/hosts`; no DNS traffic.)
- `getaddrinfo("no.such.invalid", NULL, {AI_NUMERICHOST})`: rc **-2** (`EAI_NONAME`) as expected.
- `getnameinfo` of a sockaddr_in 127.0.0.1 (port 8080 only as data) with `NI_NUMERICHOST|NI_NUMERICSERV`: rc 0, host `127.0.0.1`, service `8080`.
- `gethostbyname_r("localhost")` (no capture): rc 0, result cell non-NULL, `h_name` `localhost`, `h_addrtype` 2, `h_length` 4, first address 127.0.0.1 (offsets @0/@16/@20/@24 of plan 3.2 confirmed). Note `h_errno` cell reads 1 after a success: it is not reset on success, so the result cell, not `h_errno`, is the judge (as the plan says).
- `getservbyname_r("http","tcp")`: rc 0, non-NULL, `s_name` `http`, `s_port` network order -> 80, `s_proto` `tcp` (offsets @0/@16/@24 confirmed).
- `if_nameindex`: 2 entries, `lo` present, array ends at index 0; freed with `if_freenameindex`.
- 8 threads x 200 `getaddrinfo` (`localhost` AF_INET alternating with `127.0.0.1`), each thread its own arena: 1600 ok, 0 failed, all threads finished (16 ms), no crash, no hs_err. NSS works inside the JVM under concurrency.

## d. Wake-up of blocked calls; JVM exit

Threads were daemons, blocking sockets (no `SOCK_NONBLOCK`).

| Experiment | Result |
| --- | --- |
| thread in `accept4` on a listener; another thread `close(fd)` (rc 0) | **Not woken**: still blocked after 1.5 s. The kernel keeps the listening file alive: a later `connect` to its port succeeds and the `accept4` then returns a descriptor (used as cleanup). |
| same, `shutdown(fd, SHUT_RDWR)` (rc 0) instead | **Woken** at once; `accept4` returns **-22 (EINVAL)**. |
| thread in `recv` on a socketpair end; `close(fd)` of that end | **Not woken** after 1.5 s; when the peer end was closed, `recv` returned 0 (EOF). |
| same, `shutdown(fd, SHUT_RDWR)` | **Woken**; `recv` returns **0** (EOF). |
| TCP stream `recv`, `shutdown(SHUT_RDWR)` | Woken; `recv` returns 0. |

This is the plan 1.5 statement (closing does not wake a blocked thread, `shutdown` does), now measured under the JVM. After all five experiments there were 0 stray daemon threads.

JVM exit: a run with a daemon thread blocked in `accept4` and another blocked in `recv`, main calls `System.exit(0)` (a watchdog would have halted with code 99 after 25 s; it did not fire). Exit code 0, wall time 938 ms for the whole JVM (500 ms of it the probe's own sleep): no hang.

## e. `SCM_RIGHTS` over a socketpair

Pipe made with `pipe2(O_CLOEXEC)` (both ends `FD_CLOEXEC` set), sent over an AF_UNIX stream pair with `sendmsg`; `msghdr` 56 bytes and `iovec` 16 as in plan 3.2.

- Send control buffer (24 bytes = `CMSG_SPACE(4)`): `14000000 00000000 | 01000000 | 01000000 | 06000000 | 00000000`: `cmsg_len` 20 (8 bytes), level 1 (`SOL_SOCKET`) @8, type 1 (`SCM_RIGHTS`) @12, descriptor @16, 4 padding bytes. `sendmsg` rc 1.
- `recvmsg` with a 64-byte control buffer: rc 1, `msg_controllen` 24, `cmsg_len` 20, level 1, type 1, new descriptor number (different from the original); `msg_flags` 0 (no `MSG_CTRUNC`).
- Flag `0`: received descriptor `FD_CLOEXEC` **clear** (expected clear: confirmed).
- Flag `MSG_CMSG_CLOEXEC`: `FD_CLOEXEC` **set**. (`msg_flags` after the call then reads 1073741824, i.e. the kernel echoes `MSG_CMSG_CLOEXEC` in the result `msg_flags`; the ticket that exposes `msg_flags` should mask or expect it. CPython's `recvmsg` returns `msg_flags` as the kernel left it, so this is probably what CPython shows too; ticket 9 should check against `m2` instead of assuming 0.)
- The received descriptor is the same pipe: `write` on the original write end, `read` on the received read end returns that byte. `send()` on a pipe descriptor returns -88 (ENOTSOCK), as expected.

## f. Timing (socketpair AF_UNIX stream, 1-byte, 100 000 round trips per rep, 30 000 warm-up, 3 reps)

One round trip = `send` + `recv` on the same pair (data always already queued, blocking descriptor). "Full" = `byte[]`->native `MemorySegment.copy` in, `ThreadLocal` capture segment fetched before each call, `invokeExact`, native->`byte[]` copy out. Poll variant = send, `poll(POLLIN, 1000 ms)` (returns at once), recv.

| rep | full send+recv | poll+send+recv | bare send+recv (no copy, no TL) |
| --- | --- | --- | --- |
| 1 | 3041 ns | 3887 ns | 2824 ns |
| 2 | 2551 ns | 3368 ns | 2370 ns |
| 3 | 2233 ns | 2876 ns | 2173 ns |

So about 2.2 to 3.0 us per round trip (about 1.1 to 1.5 us per call; the kernel dominates: the bare path is 3 to 7 percent faster than the full path, so copy plus ThreadLocal cost under about 0.2 us). `poll` adds 0.64 to 0.85 us (643, 817, 846 ns). A trivial call (`getpid` through FFM with capture) costs 255 ns in this environment (includes the syscall). CPython's 1.5 us reference: pyJVM's raw layer is 1.5 to 2x that before any interpreter overhead, far under the 20 us stop line.

## g. AF_UNIX abstract addresses

- Embedded NUL: name `\0n3spike<pid>\0tail` (19 bytes, address length 21): `bind` 0; `getsockname` returns addrlen 21 and identical bytes (the tail after the embedded NUL is kept). `listen` 0; `connect` to the exact name 0; `connect` to a name that differs only after the embedded NUL: **ECONNREFUSED (111)**, so the whole length counts for abstract names (plan 1.4 "abstract names keep embedded NULs").
- Autobind: `bind` with addrlen 2: rc 0; `getsockname` addrlen **8** (family 1, first path byte 0, 5 more bytes = 5 hex digits); a second autobind socket gets a different name.
- 108-byte abstract name (NUL + 107 bytes, addrlen 110 = full `sockaddr_un`): `bind` 0, `getsockname` addrlen 110, bytes identical. A 109-byte name (addrlen 111) fails with **-22 (EINVAL)** at the kernel, so the module must reject over-long names itself (plan: `AF_UNIX path too long`) before the call.

## Deviations, limits

- Item (b) was run in a fresh JVM per flag value, AF_UNIX pair and TCP in the same run.
- My probe labelled the second `connect` line "EISCONN=106" but it returned 0; plan 3.5 says 0, then EISCONN on the third call. The probe did not issue a third.
- Not probed (not asked): path-based AF_UNIX binds, `SOCK_NONBLOCK` flag on accept4, UDP.

## HANDOFF entry text

2026-11-26 N3 ticket 1 (spike S3, scratch only): FFM probes of libc sockets on JDK 25.0.5.1 / glibc 2.39 / WSL; no stop condition fired. (b) `send` after peer close: EPIPE on 2nd TCP send (1st on AF_UNIX), JVM alive with and without `MSG_NOSIGNAL`. (c) `getaddrinfo` for `localhost`/AF_INET, `127.0.0.1`, `.invalid`+`AI_NUMERICHOST` (EAI_NONAME -2), `getnameinfo`, `gethostbyname_r`, `getservbyname_r`, `if_nameindex` all fine; 8x200 `getaddrinfo` threads: 1600 ok, no crash. (d) `close(fd)` does not wake blocked `accept4`/`recv`; `shutdown(SHUT_RDWR)` does (accept -> EINVAL 22, recv -> 0); `System.exit(0)` with a daemon blocked in `accept` exits at once. (e) SCM_RIGHTS: cmsg_len 20, space 24, received fd `FD_CLOEXEC` clear (set with `MSG_CMSG_CLOEXEC`; the kernel then also echoes `MSG_CMSG_CLOEXEC` in `msg_flags`). (f) `send`+`recv` round trip 2.2-3.0 us (3 reps of 100k), 2.9-3.9 us with `poll`. (g) abstract bind with embedded NUL keeps the tail, autobind addrlen 8, 108-byte abstract name OK, 109 -> EINVAL. Report: `work/n3/spike.md` (from `E:\pyjvm-work\n3\t1\spike.md`).

## Review notes for later tickets (fresh Opus review, 2026-11-26; accepted, nothing had to change)

1. Ticket 14: on the main thread a blocking `recv` first waits in `poll` (plan 1.5), so the `poll` variant (2.9-3.9 us, 2-2.6x CPython's 1.5 us) is the realistic floor. This probe is same-thread send+recv with data already queued, not a ping-pong; compare like with like.
2. Tickets 6 and 12: on an AF_UNIX stream pair the first `send` to a closed peer already fails with EPIPE; plan 3.5 describes TCP, where the first succeeds. Cases must not assume the TCP behaviour for socketpairs.
3. Tickets 3 and 6: `accept` woken by `shutdown(SHUT_RDWR)` returns EINVAL (22).
4. Tickets 3 and 14 (plan 1.5, 1.8): off the main thread, `close()` while another thread is blocked in `accept` leaves the port listening; a later connection wakes the blocked call with a new descriptor although the socket's fd is now -1. `_accept` must still adopt and return it (no leak). On the main thread the sliced wait sees POLLNVAL and raises EBADF.
5. Ticket 9: with `MSG_CMSG_CLOEXEC` the kernel also sets that bit in `msg_flags`; compare with the reference output.
6. Ticket 7: `h_errno` is not reset by a successful `gethostbyname_r`; only the result cell tells success (plan 3.1).
7. The output line labelled "EISCONN=106" is mislabelled: a second `connect` on a connected socket returned 0 (as plan 3.5 says); a third `connect` was not probed.
