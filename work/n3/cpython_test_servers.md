# N3 ticket 14, part 1: CPython's server tests on pyJVM

Base `b98ff3b` (branch `n3-t14`), Linux (WSL), 3.15 lane, one lock slot. Test sources: CPython's `Lib/test` from `~/cpython/Lib`
(corpus `5b28ebd`); standard library for both lanes: uv's `cpython-3.15.2` (`~/.local/share/uv/python/cpython-3.15.2-linux-x86_64-gnu/lib/python3.15`),
which is also the reference interpreter. Fixes are reported, not made: no runtime file was edited.
Scripts: `work/n3/perf/cpy14.sh` (driver), `run14.py`, `reg14.py` (runner wrapper), `deselect14.txt`. Raw outputs:
`~/pyjvm-work/t14/r1` (all classes), `r2` (hang confirmation), `r3` (the two logging classes with the deselection).

## How it ran (plan 2.3 E)
- Class by class, each class in its own run and session (`setsid -w`), stdin `/dev/null`, `timeout 960` with a 900 s limit on each lane,
  CPython 3.15 reference first, then pyJVM, leftover processes of the session checked after each run (none), no `hs_err`/`replay_pid` files.
- **Resource guard.** `tools/pyjvm_regrtest.py` never sets `test.support.use_resources`, so every resource, `network` included, counts as
  enabled (`-u all`). `reg14.py` sets it to regrtest's list minus `network`, `urlfetch`, `cpu` before any test module is imported (checked on
  CPython: `requires('network')` is denied; the five `HTTPSTest.test_networked*` tests skip on both lanes). Nothing was run without the guard
  (an aborted first start used an even stricter empty list and was killed 55 s in, before any result). `test_socketserver` calls
  `requires("network")` once at import as a historical guard (all its servers bind `localhost` port 0): for that module only, a call made from the module `test.test_socketserver` itself
  (`sys._getframe(1).f_globals["__name__"]`) is let through; every other caller still gets `ResourceDenied` (checked on CPython after the review), no other
  resource is touched. No `-u network` anywhere. DNS happened only inside these runs (`localhost` through `/etc/hosts`).
- Two `test_subprocess` stand-in runs (and one for `CommandLineRunTimeTestCase`): `pyjvm` on `PATH` is the reference CPython, to see what
  `sys.executable` hides (as N1 ticket 11).
- Stale lock: `run.lock` (slot 1) named a Windows process that no longer exists (pid 25148, 2026-11-26 21:21, older than the WSL boot). I moved
  it (`mv`, not deleted) to `E:\pyjvm-work\stale-locks\run.lock.t14-moved-20261127` at about 05:28 on 2026-11-27 so a slot was free (the other two were held by
  tickets 12 and 13); this is the only lock file I touched besides my own slot files.
- Load: other slots ran JVMs and CPython runs at the same time (load average 2.6 to 19.7 during part 1).

## Counts (per module, whole module; CPython vs pyJVM)
| Module | CPython | pyJVM |
| --- | --- | --- |
| `test_socketserver` | 28: 28 ok | 28: 22 ok, 6 skipped |
| `test_httpservers` | 103: 103 ok | 103: 83 ok, 10 ERROR, 8 skipped, 2 hang (deselected) |
| `test_httplib` | 150: 145 ok, 5 skipped | 150: 115 ok, 23 ERROR, 12 skipped |
| `test_subprocess` `test_communicate_timeout_large_input` (2 classes) | 2 ok | 2 ERROR (stand-in: 2 ok) |

Per class, pyJVM (CPython is all ok unless noted): `test_socketserver` SocketServerTest 12 ok/4 skip, ErrorHandlerTest 4/2 skip, SocketWriterTest 2, MiscTestCase 3, TestModule 1.
`test_httpservers` BaseHTTPServerTestCase 22 ok, HTTP09ServerTestCase 3, BaseHTTPSServerTestCase 3 skip, RequestHandler(Colorized)LoggingTestCase 1 ok + 1 hang each,
SimpleHTTPServerTestCase 16 ok/8 ERROR, BaseHTTPRequestHandlerTestCase 18/1 ERROR, SimpleHTTPRequestHandlerTestCase 3, MiscTestCase 1, ScriptTestCase 4,
CommandLineTestCase 12/4 skip, CommandLineRunTimeTestCase 0/1 ERROR/1 skip, TestSSLDisabled 1, TestModule 1.
`test_httplib` HeaderTests 11/2 ERROR, HttpMethodTests 1, TransferEncodingTest 4, BasicTest 53/5 ERROR, ExtendedReadTest (+2 subclasses) 8 each, OfflineTest 3,
SourceAddressTest 1/1 skip, TimeoutTest 1, PersistenceTest 3, HTTPSTest 11 skip (CPython: 6 ok, 5 skip), RequestBodyTest 7, HTTPResponseTest 5, TunnelTests 2/16 ERROR.

## Every differing test (56 in the three modules) and the "blocked on N3" test
Labels are ticket 12's, plus "blocked: ssl" (as ticket 13) and, for core bugs, "out of scope with reason: core" with the cause.

| Label | n | Tests |
| --- | --- | --- |
| blocked: fork | 6 | `SocketServerTest.test_Forking{TCP,UDP,UnixDatagram,UnixStream}Server`, `ErrorHandlerTest.test_forking_{handled,not_handled}` (skipped: no `os.fork`) |
| blocked: ssl | 15 | `HTTPSTest` 6 local tests, `SourceAddressTest.testHTTPSConnectionSourceAddress`, `BaseHTTPSServerTestCase` 3, `CommandLineTestCase` 4 tls tests, `CommandLineRunTimeTestCase.test_https_client` (all skipped: no `ssl`) |
| blocked: `sys.executable` | 1 (+2) | `CommandLineRunTimeTestCase.test_http_client`: `FileNotFoundError: 'pyjvm'`. With a stand-in CPython child it passes, so pyJVM's client side works. The N1 test: `test_subprocess` `ProcessTestCase` and `ProcessTestCaseNoPoll.test_communicate_timeout_large_input` get past `socket.create_server` now and fail on `sys.executable` (`FileNotFoundError: 'pyjvm'`); the stand-in run passes both (pyJVM's loopback server, accept with timeout, peer byte, partial writes after `TimeoutExpired`). The "blocked on N3" label is therefore lifted: it is now "blocked: `sys.executable`". |
| out of scope with reason: no `idna` codec (known gap U10, no `unicodedata`) | 18 | `TunnelTests` 16 and `HeaderTests.test_invalid_tunnel_host`, `test_invalid_tunnel_headers`: `LookupError: unknown encoding: idna` from `http.client.set_tunnel` |
| out of scope with reason: core, class attribute lookup | 4 | `BasicTest.test_overflowing_{chunked_line,header_line,status_line}`, `BaseHTTPRequestHandlerTestCase.test_header_length`: `HTTPException.__init__(self, ...)` in `LineTooLong.__init__` gives `AttributeError: type object 'HTTPException' has no attribute '__init__'`. Repro: a subclass of `Exception` with no `__init__` of its own, `Sub.__init__` raises (CPython: slot wrapper). Real effect: `http.client` raises AttributeError instead of `LineTooLong`. File: `PyRuntime.java` (class attribute lookup of the builtin base's `__init__`). |
| out of scope with reason: core, `bytes += array` | 1 | `BasicTest.test_send`: `b"" += array.array('b', b"ab")` gives `TypeError: numeric operand required: bytes` (`bytes + memoryview` works). File: `PyRuntime.java` (augmented add). |
| out of scope with reason: core, enum | 1 | `BasicTest.test_simple_httpstatus`: `enum._test_simple_enum` finds `__name__`/`__qualname__` of the decorated class different (`CheckedHTTPStatus` against `HTTPStatus`). Cause not traced. |
| out of scope with reason: core, `dict.__missing__` | 6 | `SimpleHTTPServerTestCase.test_list_dir_{escape,nonascii}_{dirname,filename}` and `test_list_dir_{undecodable,unencodable}_filename`: `urllib.parse.quote_from_bytes` maps over the bound `_Quoter().__getitem__`, which skips `__missing__` under pyJVM (`KeyError: 97`; the `*_dirname` ones show the KeyError, the `*_filename` ones the `RemoteDisconnected` of a crashed server thread). `q[3]` directly works. Repro in `work/n3/perf/repro14.py`. File: `NativeSubclass.java` (the hook is applied to subscription, not to the bound method). Also affects `urllib.parse.quote` of any non-safe character. The two `*_filename` tests with surrogate names also see the damaged `listdir` names below, so they may need both fixes. |
| out of scope with reason: core, os path with surrogateescape | 2 | `test_list_dir_undecodable_dirname` and `test_list_dir_unencodable_dirname` fail at `os.mkdir` (test_httpservers.py:625): `TypeError: Malformed input or input contains unmappable characters: .../a\udce7w\udcf0.dir` (a Java charset error, wrong type too). Repro (`repro14.py`): `os.mkdir` with a lone-surrogate name raises; `open(..., "wb")` and `os.fsencode` work; `os.listdir`/`os.scandir` return names decoded with U+FFFD instead of surrogateescape (`['fa�w�.dir']`), and `os.path.isdir` is False for such a path. Files (not checked in source): `PosixFiles.java` (`mkdir`, `scandir`), `PosixModule.java` (`listdir`). |
| core GC timing (late close) | 2 | `RequestHandlerLoggingTestCase.test_get` and `RequestHandlerColorizedLoggingTestCase.test_get`: **hang**. The client discards the `HTTPResponse` of a reply without `Content-Length`; CPython closes the connection when it is deallocated; pyJVM does not, so the handler thread waits in `recv_into` for another request and `tearDown`'s `server.shutdown()` never returns. Found by a class run past 5 minutes (normal: under 1 minute) and a thread dump (main in `Event.wait`/`join`, server thread in `PosixSocketIo.recvInto`); each test alone under a 150 s timeout: both `test_get` hang, `test_err` passes. Deselected on the pyJVM lane only (`deselect14.txt`); the processes were killed by pid. Not an N3 socket defect. |

Unclassified: none. Defects inside the ten N3 classes: none found. `skipped` on both lanes (5 `HTTPSTest.test_networked*`): network resource off, as intended.
The 79 tracebacks in the stderr files are the expected failures above; no `Logging error`, no `ResourceWarning`, no `hs_err`.

## Fixes proposed (not made)
1. `PyRuntime`: `Sub.__init__` for a Python subclass of a builtin exception (and probably other builtin bases) must find the base slot wrapper.
2. `PyRuntime`: `bytes += buffer-object` as `bytes + buffer`.
3. `NativeSubclass`: a bound `__getitem__` of a dict subclass must run `__missing__`.
3b. `PosixFiles` / `PosixModule`: file-system path arguments and results use surrogateescape (`mkdir`, `listdir`, `scandir`, and the other path calls; compare `open`, which works).
4. enum `_simple_enum` `__name__`/`__qualname__`: trace.
5. `idna` codec / `unicodedata` (owner question from ticket 4).
6. Late close of an unreferenced `HTTPResponse` (GC timing): a test-side or runtime question for the owner.
