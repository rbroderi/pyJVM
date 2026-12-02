# C1 ticket 18: CPython test reruns on pyJVM (Linux, 3.15 lane)

Tree: commit d45f12d (branch `c1`, all C1 tickets 1 to 20 merged in it), run in the WSL clone `~/pyjvm-c1-B`.
Reference interpreter: uv's `cpython-3.15.2`. Corpus: `~/cpython/Lib` (the one N3 used). The raw outputs are in
`~/pyjvm-work/c1/t18/r1` (WSL), and the scripts in `E:\pyjvm-work\c1\t18` (not in the repository).
The before counts are N3's (`work/n3/cpython_test_asyncio.md`, `cpython_test_servers.md`, `cpython_test_socket.md`).

## How it ran

- Each module ran through `tools/run_cpython_test.py`, in its own session (`setsid -w`), with stdin `/dev/null`, one lock slot, one JVM at a time,
  CPython first, `--timeout 1800` per lane and an outer `timeout 3700`. No module hit a timeout.
- Resource guard: `work/c1/regrtest_guard.py` replaces the runner. It sets `use_resources` without `network`, `urlfetch` and `cpu`, replaces
  `is_resource_enabled`, deselects `test_sethostname`, the 8 `test_events` names that bind a wildcard address (22 tests) and
  `test_above_fd_setsize`, and refuses `-u network` and `regrtest`. No run used `-u network`. Only loopback and `AF_UNIX` were used; name
  lookups happened only inside CPython's own tests (`localhost` through `/etc/hosts`).
- `test_socketserver` calls `requires("network")` at import. As in N3 ticket 14, a call made from `test.test_socketserver` itself is let through
  (a narrow wrapper, `t18_ss_runner.py`); every other caller is still denied. The first `test_socketserver` run was invalid (the wrapper's
  tree variable was not set on the CPython lane, so it raised `KeyError`: "0 match, 28 differ"). Its output was moved aside and the module was rerun.
- `test_httpservers`: `RequestHandlerLoggingTestCase.test_get` and `RequestHandlerColorizedLoggingTestCase.test_get` hang on pyJVM (N3 ticket 14:
  an unreferenced `HTTPResponse` is not closed, so the handler thread never returns). They are deselected on the pyJVM lane only, so they show as
  differences ("deselected" against "ok").
- `test_above_fd_setsize` (`test_selectors`) ran alone and last, with only `cpu` added (no network).
- Counts below are per test id (a RESULT line per id; subtest repeats are not counted twice).
- After each module the session's leftover processes were checked and none were found, and the `hs_err`/`replay_pid` search found no files
  (see the `launch_*.log` files); a final check was repeated at the end of the ticket.

## Counts

pass/fail/error/skip for pyJVM, then the CPython line. "Match" is the number of test ids with the same status on both lanes (a test skipped or
deselected on both lanes matches). N3's match count is derived from its pass/fail/error/skip counts.

| module | N3 pyJVM | C1 pyJVM | CPython (C1) | match N3 | match C1 |
|---|---|---|---|---|---|
| test_selector_events | 127/0/4/0 | 131/0/0/0 | 131/0/0/0 | 127 of 131 | 131 of 131 |
| test_sock_lowlevel | import fails | 45/0/0/0 | 45/0/0/0 | 0 of 45 | 45 of 45 |
| test_streams | 60/8/3/4 | 68/1/2/4 | 75/0/0/0 | 60 of 75 | 68 of 75 |
| test_server | 2/10/0/1 | 12/0/0/1 | 12/0/0/1 | 3 of 13 | 13 of 13 |
| test_sendfile | 54/0/0/12 | 54/0/0/12 | 66/0/0/0 | 54 of 66 | 54 of 66 |
| test_base_events | 88/5/25/0 | 113/3/2/0 | 118/0/0/0 | 88 of 118 | 113 of 118 |
| test_unix_events | 82/0/3/5 | 84/0/1/5 | 90/0/0/0 | 82 of 90 | 84 of 90 |
| test_events (+22 deselected) | 202/5/27/34 | 208/5/24/31 | 272/0/0/0 | 224 of 294 | 230 of 294 |
| test_socketserver | 22 ok, 6 skipped | 22/0/0/6 | 28/0/0/0 | 22 of 28 | 22 of 28 |
| test_httpservers | 83 ok, 10 error, 8 skipped, 2 hang | 92/0/1/8 (+2 deselected) | 103/0/0/0 | 83 of 103 | 92 of 103 |
| test_httplib | 115 ok, 23 error, 12 skipped | 120/0/18/12 | 145/0/0/5 | 120 of 150 | 125 of 150 |
| test_socket GeneralModuleTests (+1 deselected) | 65/3/0/9 | 66/2/0/9 | 68/0/0/9 | 76 of 79 | 77 of 79 |
| test_socket TestUnixDomain | 4/0/1/1 | 5/0/0/1 | 5/0/0/1 | 5 of 6 | 6 of 6 |
| test_socket ThreadedVSOCKSocketStreamTest | 0/0/1/0 | 0/0/0/1 | 0/0/0/1 | 0 of 1 | 1 of 1 |
| test_socket TestExceptions | 2/0/0/0 | 2/0/0/0 | 2/0/0/0 | 2 of 2 | 2 of 2 |
| test_selectors test_above_fd_setsize (alone, last) | 2/0/0/2 | 2/0/0/2 | 2/0/0/2 | 4 of 4 | 4 of 4 |

In `test_events` the C1 run lists 290 ids on pyJVM against 294 on CPython: the four `TestCGetEventLoop` tests are not collected on pyJVM
(there is no C `_asyncio`), as in N3. The `test_socket` GeneralModuleTests row has one more skipped id in each lane (a locale subtest).

## Tests that still differ, with labels

Every difference has a label. None is unlabelled. In two cases the cause now seen differs from the cause in N3's line (marked "cause changed").

### blocked: ssl (no `ssl` module): 61 tests, all `skipped` on pyJVM
- test_streams: `test_open_connection_no_loop_ssl`, `test_open_unix_connection_no_loop_ssl`, `test_start_tls`, `test_start_tls_buffered_data` (4)
- test_sendfile: `test_sendfile_ssl`, `_ssl_close_peer_after_receiving`, `_ssl_partial`, `_ssl_pre_and_post_data` in the Epoll, Poll and Select classes (12)
- test_events: the 10 ssl tests in each of the Epoll, Poll and Select classes (30): `test_create_server_ssl`, `_match_failed`, `_verified`,
  `_verify_failed`, `test_create_ssl_connection`, `test_create_ssl_unix_connection`, `test_create_unix_server_ssl`, `_ssl_verified`,
  `_ssl_verify_failed`, `test_ssl_connect_accepted_socket`
- test_httpservers: `BaseHTTPSServerTestCase` 3, `CommandLineTestCase` 4 tls tests, `CommandLineRunTimeTestCase.test_https_client` (8)
- test_httplib: `HTTPSTest` 6 local tests, `SourceAddressTest.testHTTPSConnectionSourceAddress` (7)

### blocked: fork (no `os.fork`): 11 tests, `skipped`
- test_unix_events `TestFork`: `test_fork_asyncio_run`, `_asyncio_subprocess`, `_not_share_current_task`, `_not_share_event_loop`, `_signal_handling` (5)
- test_socketserver: `SocketServerTest.test_Forking{TCP,UDP,UnixDatagram,UnixStream}Server`, `ErrorHandlerTest.test_forking_{handled,not_handled}` (6)

### blocked: `sys.executable` (the string `"pyjvm"` is not a program): 27 tests, `ERROR`
- test_events: `test_subprocess_{close_client_stream,exec,interactive,kill,send_signal,stderr,stderr_redirect_to_stdout,terminate}` in the Epoll, Poll
  and Select classes (24)
- test_base_events `BaseEventLoopTests.test_env_var_debug`; test_unix_events `PidfdChildWatcherTests.test_pidfd_closed_when_waitpid_raises`;
  test_httpservers `CommandLineRunTimeTestCase.test_http_client` (3)

### out of scope with reason: no `idna` codec (needs `unicodedata`, known gap U10): 19 tests, `ERROR`
- test_base_events `BaseEventTests.test_ipaddr_info` (1)
- test_httplib: `TunnelTests` 16 and `HeaderTests.test_invalid_tunnel_host`, `test_invalid_tunnel_headers` (18)

### core GC timing (no `ResourceWarning`, no refcount-driven finalization or close): 12 tests
- test_events `test_run_until_complete_nesting` in the three loop classes (3, FAIL: "RuntimeWarning not triggered")
- test_base_events `test_asyncgen_finalization_by_gc`, `test_asyncgen_finalization_by_gc_in_other_thread` (2, FAIL)
- test_base_events `test_default_exc_handler_coro` (FAIL: `log.error` for "exception was never retrieved" is not called). A U3 shortfall (see below):
  N3 expected the `co_flags` fix to pass it. The test sets `fut = None` and calls `gc_collect()` and then expects `Future.__del__` to log, so the
  remaining cause is GC timing (inferred from the test source, not run).
- test_streams `test_unclosed_resource_warnings` (FAIL: 0 warnings, expected 1). A U3 shortfall (see below): N3 expected the `__bytes__` fix to pass it.
  The remaining failure is the missing `ResourceWarning` (GC timing).
- test_streams `test_unclosed_server_resource_warnings` (ERROR). N3's label is GC timing plus a `pprint` recursion on a mappingproxy; the recursion is
  also the plan section 7 gap "a class `__dict__` is a plain dict and `pprint` of a nested `mappingproxy` recurses".
- test_httpservers `RequestHandlerLoggingTestCase.test_get`, `RequestHandlerColorizedLoggingTestCase.test_get` (2, deselected on pyJVM because they hang, see above)
- test_socket `GeneralModuleTests.test_dealloc_warn`, `test_weakref` (2, FAIL)

### C1 ticket 11 incomplete: instance `__qualname__` (2 tests, FAIL)
- test_events `HandleTests.test_coroutine_like_object_debug_formatting`: `'CoroLike()' != 'AAA()'` (`events.jvm.err` line 641).
- test_events `HandleTests.test_handle_repr`: the Handle repr reads `<Handle partialmethod() at ...>` where CPython shows
  `functools.partialmethod(<function HandleTests.test_handle_repr ...>)()` (`events.jvm.err` line 652).
- Likely shared cause (inferred from code and from CPython, not run on pyJVM): an instance answers `__qualname__` with its class's qualname.
  asyncio's `_format_coroutine` (`coroutines.py` line 65) and `format_helpers._format_callback` (line 57) test `hasattr(x, '__qualname__')` first,
  and both outputs above are the class names (`CoroLike`, `partialmethod`). Under CPython `hasattr(C(), '__qualname__')` is False and
  `'__qualname__' in C.__dict__` is False (checked). In `PyRuntime.java` the class namespace is given `__qualname__` (line 3456 and 3473 to 3477)
  and only `classDictView` removes it (line 3894), so the instance lookup probably finds it among the class attributes.
- Not N3's cause for `test_handle_repr` (N3: `repr(function)` has no ` at 0x...` part, which no longer shows).

### out of scope with reason: other core causes (N3's labels)
- test_streams `test_open_connection_happy_eyeball_refcycles` (ERROR): `gc.get_referrers` cannot be provided on the JVM.

### out of scope: family / other (N3's labels)
- test_events `TestCGetEventLoop` 4 tests: not collected on pyJVM (no C `_asyncio`), out of scope: family.
- test_events `TestPyGetEventLoop.test_get_event_loop_new_process`: skipped, blocked: multiprocessing.

Totals: 61 + 11 + 27 + 19 + 12 + 1 + 2 + 5 = 138 differing test ids over the 16 rows in the table, each with a label above.
The rise in match counts since N3: `test_selector_events` 4, `test_sock_lowlevel` 45, `test_server` 10, `test_streams` 8, `test_base_events` 25,
`test_unix_events` 2, `test_events` 6, `test_httpservers` 9, `test_httplib` 5, `GeneralModuleTests` 1, `TestUnixDomain` 1, the VSOCK class 1.
That is 12 of the 16 rows (the VSOCK class included). The `os` row in `STDLIB_STATUS.md` is unchanged: it still lacks the `CLONE_*` constants.

## U3 expectations vs result

Plan ticket 18 (line 488) lists what the N3 reports led it to expect the C1 tickets to fix ("U3"). Compared with the reruns above
(per-test status taken from the C1 runs and N3's per-test lines; no new run was made for this section):

Met:
- AugAssign (39, plus 6 with `__bytes__`) and `__call__` (21): no remaining difference carries either cause (N3's per-test lines do not
  name the AugAssign tests, so this is not checked test by test).
- `delattr` 25: all 25 match now (mock's `_mock_set_magics` tests in test_selector_events, test_unix_events and test_base_events).
- `mkfifo` 5: the five test_events fifo tests match.
- Pickle, mock `__repr__` and `__ne__` (one test each): `test_IncompleteReadError_pickleable`, `test___repr__transport` and `test_timer_comparison` match.
- Servers, 14 of 14 expected: exception `__init__` 4, `__missing__` 6, surrogate paths 2, `bytes += array` 1, enum 1 now match; the only remaining
  differences in test_httpservers and test_httplib are ssl, `sys.executable`, idna and the two deselected hang tests.
- Socket, 3 of 3: `test_socket_type` and `testUnencodableAddr` match, and `ThreadedVSOCKSocketStreamTest` is skipped on both lanes.
- Every other asyncio U3 test not named below matches (all 14 `test_server` co_flags tests, the three `accept_connection` tests, `test_add_signal_handler_coroutine_error`,
  `test_call_coroutine`, and the other six `__bytes__` tests in test_streams and the six in test_sock_lowlevel).

Shortfalls (the expected fix did not make the test match):
1. `co_flags`, 15 expected, 14 fixed. `test_base_events.BaseEventLoopTests.test_default_exc_handler_coro` still FAILs: `AssertionError: expected call not
   found. Expected: error('.*exception was never retrieved', ...) Actual: not called.` Remaining cause: it needs `Future.__del__` after `fut = None` and
   `gc_collect()` (GC timing, inferred).
2. `__bytes__`, 7 expected, 6 fixed. `test_streams.StreamTests.test_unclosed_resource_warnings` still FAILs: `AssertionError: 0 != 1` at
   `len(cm.warnings)` (no `ResourceWarning`; GC timing).
3. Coroutine names, 2 expected, 1 fixed. `test_log_slow_callbacks` is fixed. `HandleTests.test_coroutine_like_object_debug_formatting` still FAILs:
   `'CoroLike()' != 'AAA()'` (instance `__qualname__`, see above).
4. Function repr, 1 expected, 0 fixed. `HandleTests.test_handle_repr` still FAILs on `<Handle partialmethod() at ...>` (instance `__qualname__`, see above).
   The ` at 0x...` part that N3 named is no longer the problem.

## STDLIB_STATUS.md and the manifest

Regenerated on Linux at d45f12d (`tools/stdlib_status.py all --lane 3.13` and `--lane 3.15`, `-j 1`, fresh `--work`, one lock slot, reference
interpreters 3.13.18 and 3.15.2, then `manifest` and `report`; 9 and 11 minutes). One manifest row changed: `urllib.parse` went from `imports`
(smoke-mismatch, `KeyError: 97`) to `smoke` on both lanes. Smoke is now 434 (3.13) and 449 (3.15), imports 29 and 33.
`tests/test_stdlib_status.py` and `tests/test_licenses.py`: 10 passed. The `os` row did not change; it still lacks the `CLONE_*` constants.

## Gap probe (plan section 7)

A probe file (`probe_gaps.py`, 106 rows grouped under 9 headings) was run through `python -m pyjvm315.conformance` on the 3.15 lane, comparing
CPython and pyJVM. 89 rows differ and 17 match. The differing rows, grouped by theme, are the "Gaps found during C1" list in `JVM_BACKEND.md`.
Earlier plan section 7 entries that the probe shows fixed: `delattr` hooks and mock's `_mock_set_magics`, metaclass `__setattr__`, `del d['nope']`,
`VO.__new__`, `class D(MyInt, Enum)`, `functools.singledispatch(method)`, `bytes.maketrans`, `C.__name__` in `C.__dict__`, and
`(1).__ne__`/`b'x'.__add__`/`bytearray().__iadd__` as `hasattr` names. Items of plan section 7 that the probe does not cover are marked (r) in `JVM_BACKEND.md`.
