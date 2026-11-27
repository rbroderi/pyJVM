# N3 ticket 13: CPython test_selectors and test_asyncio under pyJVM

Lane: 3.15 (WSL clone `~/pyjvm-n3-B`), branch `n3-t13`, run `r3` (with the core fix in commit 334e70e).
Each module ran through `tools/run_cpython_test.py`: the CPython reference first, then pyJVM. The runner was
swapped for a wrapper (`t13_regrtest.py`) that enforces the resource guard and the deselections below.
Every module ran in the foreground under `timeout` (module 1800 s), in its own session, stdin `/dev/null`.

## Resource guard

Every module ran under the guard, in r1, r2 and r3. Every `.err` file shows
`T13 use_resources=['audio','console','curses','largefile','decimal','subprocess','gui','walltime']`.
`network` and `urlfetch` were never enabled, and `-u network` was never passed. No module ran before the guard was added.
Name lookups happened only inside these CPython test runs, as the owner allowed (Q4).
The one lookup of a name with AF_UNSPEC is `test_streams.test_open_connection_happy_eyeball_refcycles` (test_streams.py:1276),
which resolves `"localhost"` and connects to an unused port. It stays in the run: `/etc/hosts` answers it
(`127.0.0.1 localhost`, `::1 ip6-localhost`).

## Deselections

- `test_selectors`: `test_above_fd_setsize` (4 tests: one per selector class). It ran alone, last, in a fresh JVM under `timeout 600`
  (see "test_above_fd_setsize" below).
- `test_events`: 8 names (22 tests): `test_create_server`, `test_create_server_trsock`, `test_create_server_reuse_port`,
  `test_create_server_sock`, `test_create_server_addr_in_use`, `test_create_server_dual_stack`, `test_server_close`,
  `TestServer.test_get_loop`. They bind or listen on all interfaces (`'0.0.0.0'`, host `None`, or a dual-stack wildcard),
  which is not loopback. They are not mocked and not behind ssl, so the owner rule says deselect by name.
  The evidence is a static scan of the test sources (`hosts.sh`, `hosts2.sh`, `hosts3.sh` and their `.txt` output in the scratch folder).
  In `test_base_events`, nothing was deselected. Most non-loopback hosts there are mocked (`getaddrinfo`/`socket` patched).
  The four exceptions pass `example.com` or `python.org` unmocked, at test_base_events.py:1363
  (`test_create_connection_host_port_sock`), 1384 (`test_create_server_ssl_timeout_for_plain_socket`), 1782
  (`test_create_connection_no_ssl_server_hostname_errors`) and 1803 (`test_create_connection_ssl_timeout_for_plain_socket`).
  They are safe only because the call raises `ValueError` on its arguments before any name resolution.
- Triage only (not part of the counts): `lowlevel3` deselected `test_huge_content` and `test_huge_content_recvinto`; `base2`
  deselected `test_blocking_socket` (r2, before the fix).

## Run r2 (triage, before the fix)

r2 was stopped at 07:00:36, during its first `srv_` run (`srv_SelectorStartServerTests`, pyJVM only, 300 s), once the fix
made it obsolete. I stopped it by killing my own `cpy.sh` session (pid 73411) by pid; `go-065203.log` ends in `Terminated`,
and `srv_SelectorStartServerTests.txt` is empty. Afterwards, `ps` showed no process of that session, and a search of
`~/pyjvm-work/n3/t13`, `/tmp` and the clone found no `hs_err*` or `replay_pid*` file.

## Counts per module

passed/failed/errors/skipped. CPython 3.15 is the reference.

| module | pyJVM | CPython |
|---|---|---|
| test_selectors | 76/0/0/41 (+4 deselected) | 76/0/0/41 (+4 deselected) |
| test_selector_events | 112/15/4/0 | 131/0/0/0 |
| test_sock_lowlevel | 0/0/0/0 (import fails) | 45/0/0/0 |
| test_streams | 60/8/3/4 | 75/0/0/0 |
| test_server | 2/10/0/1 | 12/0/0/1 |
| test_buffered_proto | 1/0/0/1 | 1/0/0/1 |
| test_sendfile | 51/0/3/12 | 66/0/0/0 |
| test_base_events | 86/5/27/0 | 118/0/0/0 |
| test_unix_events | 82/0/3/5 | 90/0/0/0 |
| test_events | 202/5/27/34 (+22 deselected) | 272/0/0/0 (+22 deselected) |

The unittest summary for test_selector_events says errors=6 and for test_streams errors=4. The extra entries are
subtest duplicates of a test already counted.

## Fixed here

- Commit 334e70e, lead-approved core fix in `PyFrameSupport.globalsOf`. The frame of a native method
  (`classAddMethodEx`, filename `<native>`) has an owner class without `__py_globals`, so `f_globals` raised
  `RuntimeError: globals(): code has no globals mapping`. It is now an empty dict, as in CPython; `globals()` is unchanged.
  asyncio debug mode calls `traceback.extract_stack` on every Handle, so this broke every debug-mode loop.
  Test line: `tests/conformance/frame_globals_native.py` (fails before, passes after on 3.13, 3.14 and 3.15, and on Windows 3.15).
- test_server: in r1 the module hung (killed by timeout). It now finishes in seconds (TestServer2 debug loops).
- test_base_events: in r1 `test_blocking_socket` ran away at 100% CPU. It now passes.
- `t13_regrtest.py` gained a `__main__` guard, so a multiprocessing spawn child does not re-run the runner.
  This only affects the wrapper; CPython's `test_get_event_loop_new_process` passes on the CPython lane.

## Per-test results

One line per test whose result differs from CPython, with the cause and the label.

### sel

pyJVM passed/failed/errors/skipped: 76/0/0/41 (+4 deselected); CPython: 76/0/0/41 (+4 deselected)


### selev

pyJVM passed/failed/errors/skipped: 112/15/4/0; CPython: 131/0/0/0

- `test_selector_events.BaseSelectorEventLoopTests.test_accept_connection_multiple`: CPython ok, pyJVM ERROR. out of scope with reason: core `co_flags` is 0, so `inspect.iscoroutinefunction` is False (PyFrameSupport.java, code attributes); mock builds MagicMock, not AsyncMock
- `test_selector_events.BaseSelectorEventLoopTests.test_accept_connection_skip_connectionabortederror`: CPython ok, pyJVM ERROR. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_selector_events.BaseSelectorEventLoopTests.test_accept_connection_zero_one`: CPython ok, pyJVM ERROR. out of scope with reason: core `co_flags` is 0, so `inspect.iscoroutinefunction` is False (PyFrameSupport.java, code attributes); mock builds MagicMock, not AsyncMock
- `test_selector_events.BaseSelectorEventLoopTests.test_sock_connect_resolve_using_socket_params`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_selector_events.SelectorSocketTransportBufferedProtocolTests.test_buffer_updated_error`: CPython ok, pyJVM FAIL. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_selector_events.SelectorSocketTransportBufferedProtocolTests.test_proto_type_switch`: CPython ok, pyJVM FAIL. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_selector_events.SelectorSocketTransportBufferedProtocolTests.test_read_eof_received_error`: CPython ok, pyJVM FAIL. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_selector_events.SelectorSocketTransportBufferedProtocolTests.test_read_ready`: CPython ok, pyJVM FAIL. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_selector_events.SelectorSocketTransportBufferedProtocolTests.test_read_ready_conn_reset`: CPython ok, pyJVM FAIL. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_selector_events.SelectorSocketTransportBufferedProtocolTests.test_read_ready_eof`: CPython ok, pyJVM FAIL. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_selector_events.SelectorSocketTransportBufferedProtocolTests.test_read_ready_eof_keep_open`: CPython ok, pyJVM FAIL. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_selector_events.SelectorSocketTransportBufferedProtocolTests.test_read_ready_err`: CPython ok, pyJVM FAIL. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_selector_events.SelectorSocketTransportBufferedProtocolTests.test_read_ready_tryagain`: CPython ok, pyJVM FAIL. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_selector_events.SelectorSocketTransportBufferedProtocolTests.test_read_ready_tryagain_interrupted`: CPython ok, pyJVM FAIL. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_selector_events.SelectorSocketTransportTests.test_pause_reading_connection_made`: CPython ok, pyJVM FAIL. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_selector_events.SelectorSocketTransportTests.test_write_buffer_after_close`: CPython ok, pyJVM FAIL. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_selector_events.SelectorSocketTransportTests.test_write_eof_buffer`: CPython ok, pyJVM FAIL. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_selector_events.SelectorSocketTransportTests.test_write_ready_resume_writing_closes`: CPython ok, pyJVM FAIL. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_selector_events.SelectorSocketTransportTests.test_write_sendmsg_resume_writing_closes`: CPython ok, pyJVM FAIL. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable

### bproto

pyJVM passed/failed/errors/skipped: 1/0/0/1; CPython: 1/0/0/1


### sendfile

pyJVM passed/failed/errors/skipped: 51/0/3/12; CPython: 66/0/0/0

- `test_sendfile.EPollEventLoopTests.test_sendfile_no_fallback_for_fallback_transport`: CPython ok, pyJVM ERROR. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_sendfile.EPollEventLoopTests.test_sendfile_ssl`: CPython ok, pyJVM skipped. blocked: ssl
- `test_sendfile.EPollEventLoopTests.test_sendfile_ssl_close_peer_after_receiving`: CPython ok, pyJVM skipped. blocked: ssl
- `test_sendfile.EPollEventLoopTests.test_sendfile_ssl_partial`: CPython ok, pyJVM skipped. blocked: ssl
- `test_sendfile.EPollEventLoopTests.test_sendfile_ssl_pre_and_post_data`: CPython ok, pyJVM skipped. blocked: ssl
- `test_sendfile.PollEventLoopTests.test_sendfile_no_fallback_for_fallback_transport`: CPython ok, pyJVM ERROR. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_sendfile.PollEventLoopTests.test_sendfile_ssl`: CPython ok, pyJVM skipped. blocked: ssl
- `test_sendfile.PollEventLoopTests.test_sendfile_ssl_close_peer_after_receiving`: CPython ok, pyJVM skipped. blocked: ssl
- `test_sendfile.PollEventLoopTests.test_sendfile_ssl_partial`: CPython ok, pyJVM skipped. blocked: ssl
- `test_sendfile.PollEventLoopTests.test_sendfile_ssl_pre_and_post_data`: CPython ok, pyJVM skipped. blocked: ssl
- `test_sendfile.SelectEventLoopTests.test_sendfile_no_fallback_for_fallback_transport`: CPython ok, pyJVM ERROR. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_sendfile.SelectEventLoopTests.test_sendfile_ssl`: CPython ok, pyJVM skipped. blocked: ssl
- `test_sendfile.SelectEventLoopTests.test_sendfile_ssl_close_peer_after_receiving`: CPython ok, pyJVM skipped. blocked: ssl
- `test_sendfile.SelectEventLoopTests.test_sendfile_ssl_partial`: CPython ok, pyJVM skipped. blocked: ssl
- `test_sendfile.SelectEventLoopTests.test_sendfile_ssl_pre_and_post_data`: CPython ok, pyJVM skipped. blocked: ssl

### unix

pyJVM passed/failed/errors/skipped: 82/0/3/5; CPython: 90/0/0/0

- `test_unix_events.PidfdChildWatcherTests.test_pidfd_closed_when_waitpid_raises`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_unix_events.SelectorEventLoopSignalTests.test_add_signal_handler_coroutine_error`: CPython ok, pyJVM ERROR. out of scope with reason: core `co_flags` is 0, so `inspect.iscoroutinefunction` is False (PyFrameSupport.java, code attributes); the coroutine check is skipped
- `test_unix_events.SelectorEventLoopUnixSockSendfileTests.test_sock_sendfile_not_available`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_unix_events.TestFork.test_fork_asyncio_run`: CPython ok, pyJVM skipped. blocked: fork
- `test_unix_events.TestFork.test_fork_asyncio_subprocess`: CPython ok, pyJVM skipped. blocked: fork
- `test_unix_events.TestFork.test_fork_not_share_current_task`: CPython ok, pyJVM skipped. blocked: fork
- `test_unix_events.TestFork.test_fork_not_share_event_loop`: CPython ok, pyJVM skipped. blocked: fork
- `test_unix_events.TestFork.test_fork_signal_handling`: CPython ok, pyJVM skipped. blocked: fork

### server

pyJVM passed/failed/errors/skipped: 2/10/0/1; CPython: 12/0/0/1

- `test_server.TestServer2.test_abort_clients`: CPython ok, pyJVM FAIL. out of scope with reason: core `co_flags` is 0, so `inspect.iscoroutinefunction` is False (PyFrameSupport.java, code attributes); IsolatedAsyncioTestCase rejects asyncSetUp
- `test_server.TestServer2.test_close_clients`: CPython ok, pyJVM FAIL. out of scope with reason: core `co_flags` is 0, so `inspect.iscoroutinefunction` is False (PyFrameSupport.java, code attributes); IsolatedAsyncioTestCase rejects asyncSetUp
- `test_server.TestServer2.test_close_with_hanging_client`: CPython ok, pyJVM FAIL. out of scope with reason: core `co_flags` is 0, so `inspect.iscoroutinefunction` is False (PyFrameSupport.java, code attributes); IsolatedAsyncioTestCase rejects asyncSetUp
- `test_server.TestServer2.test_wait_closed_basic`: CPython ok, pyJVM FAIL. out of scope with reason: core `co_flags` is 0, so `inspect.iscoroutinefunction` is False (PyFrameSupport.java, code attributes); IsolatedAsyncioTestCase rejects asyncSetUp
- `test_server.TestServer2.test_wait_closed_race`: CPython ok, pyJVM FAIL. out of scope with reason: core `co_flags` is 0, so `inspect.iscoroutinefunction` is False (PyFrameSupport.java, code attributes); IsolatedAsyncioTestCase rejects asyncSetUp
- `test_server.UnixServerCleanupTests.test_unix_server_addr_cleanup`: CPython ok, pyJVM FAIL. out of scope with reason: core `co_flags` is 0, so `inspect.iscoroutinefunction` is False (PyFrameSupport.java, code attributes); IsolatedAsyncioTestCase rejects asyncSetUp
- `test_server.UnixServerCleanupTests.test_unix_server_cleanup_gone`: CPython ok, pyJVM FAIL. out of scope with reason: core `co_flags` is 0, so `inspect.iscoroutinefunction` is False (PyFrameSupport.java, code attributes); IsolatedAsyncioTestCase rejects asyncSetUp
- `test_server.UnixServerCleanupTests.test_unix_server_cleanup_prevented`: CPython ok, pyJVM FAIL. out of scope with reason: core `co_flags` is 0, so `inspect.iscoroutinefunction` is False (PyFrameSupport.java, code attributes); IsolatedAsyncioTestCase rejects asyncSetUp
- `test_server.UnixServerCleanupTests.test_unix_server_cleanup_replaced`: CPython ok, pyJVM FAIL. out of scope with reason: core `co_flags` is 0, so `inspect.iscoroutinefunction` is False (PyFrameSupport.java, code attributes); IsolatedAsyncioTestCase rejects asyncSetUp
- `test_server.UnixServerCleanupTests.test_unix_server_sock_cleanup`: CPython ok, pyJVM FAIL. out of scope with reason: core `co_flags` is 0, so `inspect.iscoroutinefunction` is False (PyFrameSupport.java, code attributes); IsolatedAsyncioTestCase rejects asyncSetUp

### base

pyJVM passed/failed/errors/skipped: 86/5/27/0; CPython: 118/0/0/0

- `test_base_events.BaseEventLoopTests.test_asyncgen_finalization_by_gc`: CPython ok, pyJVM FAIL. core GC timing (no ResourceWarning, late close): async generator not finalized by gc.collect
- `test_base_events.BaseEventLoopTests.test_asyncgen_finalization_by_gc_in_other_thread`: CPython ok, pyJVM FAIL. core GC timing (no ResourceWarning, late close): async generator not finalized by gc.collect
- `test_base_events.BaseEventLoopTests.test_create_connection_happy_eyeballs`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopTests.test_create_connection_happy_eyeballs_ipv4_only`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopTests.test_default_exc_handler_coro`: CPython ok, pyJVM FAIL. out of scope with reason: core `co_flags` is 0, so `inspect.iscoroutinefunction` is False (PyFrameSupport.java, code attributes)
- `test_base_events.BaseEventLoopTests.test_env_var_debug`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_base_events.BaseEventLoopWithSelectorTests.test_call_coroutine`: CPython ok, pyJVM FAIL. out of scope with reason: core `co_flags` is 0, so `inspect.iscoroutinefunction` is False (PyFrameSupport.java, code attributes)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_connection_bluetooth`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_connection_connect_non_os_err_close_err`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_connection_happy_eyeballs_empty_exceptions`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_connection_ip_addr`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_connection_ipv6_scope`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_connection_multiple_errors`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_connection_multiple_errors_local_addr`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_connection_no_inet_pton`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_connection_service_name`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_connection_ssl_server_hostname_default`: CPython ok, pyJVM ERROR. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_connection_timeout`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_connection_transport_error_closes_sock`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_datagram_endpoint_cant_bind`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_datagram_endpoint_ip_addr`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_datagram_endpoint_no_addrinfo`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_datagram_endpoint_nosoreuseport`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_datagram_endpoint_setblk_err`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_datagram_endpoint_socket_err`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_server_cant_bind`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_server_nosoreuseport`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_create_server_soreuseport_only_defined`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)
- `test_base_events.BaseEventLoopWithSelectorTests.test_getnameinfo`: CPython ok, pyJVM ERROR. core: `__call__` (fix pending, ticket 12); a `side_effect` function is taken for an iterable
- `test_base_events.BaseEventLoopWithSelectorTests.test_log_slow_callbacks`: CPython ok, pyJVM FAIL. out of scope with reason: core coroutine without `__name__`/`__qualname__` in Task repr (PyCoroutine.java)
- `test_base_events.BaseEventTests.test_ipaddr_info`: CPython ok, pyJVM ERROR. out of scope with reason: no `idna` codec (needs unicodedata)
- `test_base_events.BaseEventTests.test_ipaddr_info_no_inet_pton`: CPython ok, pyJVM ERROR. out of scope with reason: core `delattr` ignores a class `__delattr__`, so mock's `_mock_set_magics` fails (PyRuntime.java delattr)

### streams

pyJVM passed/failed/errors/skipped: 60/8/3/4; CPython: 75/0/0/0

- `test_streams.StreamTests.test_IncompleteReadError_pickleable`: CPython ok, pyJVM ERROR. out of scope with reason: core pickle of a builtin type in a `__reduce__` result (PyRuntime.java reduce)
- `test_streams.StreamTests.test___repr__transport`: CPython ok, pyJVM FAIL. out of scope with reason: core `__repr__` assigned on a Mock (per-instance subclass) after creation is not used by repr (PyRuntime.java)
- `test_streams.StreamTests.test_async_writer_api`: CPython ok, pyJVM FAIL. out of scope with reason: core `bytes(obj)` ignores `__bytes__`; wsgiref's `bytes(self.headers)` raises in the handler, so the response stops after the headers (PyRuntime.java bytesFromObject)
- `test_streams.StreamTests.test_async_writer_api_exception_after_close`: CPython ok, pyJVM FAIL. out of scope with reason: core `bytes(obj)` ignores `__bytes__`; wsgiref's `bytes(self.headers)` raises in the handler, so the response stops after the headers (PyRuntime.java bytesFromObject)
- `test_streams.StreamTests.test_loop_is_closed_resource_warnings`: CPython ok, pyJVM FAIL. out of scope with reason: core `bytes(obj)` ignores `__bytes__`; wsgiref's `bytes(self.headers)` raises in the handler, so the response stops after the headers (PyRuntime.java bytesFromObject)
- `test_streams.StreamTests.test_open_connection`: CPython ok, pyJVM FAIL. out of scope with reason: core `bytes(obj)` ignores `__bytes__`; wsgiref's `bytes(self.headers)` raises in the handler, so the response stops after the headers (PyRuntime.java bytesFromObject)
- `test_streams.StreamTests.test_open_connection_happy_eyeball_refcycles`: CPython ok, pyJVM ERROR. out of scope with reason: `gc.get_referrers` cannot be provided on the JVM
- `test_streams.StreamTests.test_open_connection_no_loop_ssl`: CPython ok, pyJVM skipped. blocked: ssl
- `test_streams.StreamTests.test_open_unix_connection`: CPython ok, pyJVM FAIL. out of scope with reason: core `bytes(obj)` ignores `__bytes__`; wsgiref's `bytes(self.headers)` raises in the handler, so the response stops after the headers (PyRuntime.java bytesFromObject)
- `test_streams.StreamTests.test_open_unix_connection_no_loop_ssl`: CPython ok, pyJVM skipped. blocked: ssl
- `test_streams.StreamTests.test_start_tls`: CPython ok, pyJVM skipped. blocked: ssl
- `test_streams.StreamTests.test_start_tls_buffered_data`: CPython ok, pyJVM skipped. blocked: ssl
- `test_streams.StreamTests.test_unclosed_resource_warnings`: CPython ok, pyJVM FAIL. out of scope with reason: core `bytes(obj)` ignores `__bytes__`; wsgiref's `bytes(self.headers)` raises in the handler, so the response stops after the headers (PyRuntime.java bytesFromObject)
- `test_streams.StreamTests.test_unclosed_server_resource_warnings`: CPython ok, pyJVM ERROR. core GC timing (no ResourceWarning, late close): the warning list is not empty; then pprint of a mappingproxy recurses (core mappingproxy copy)
- `test_streams.StreamTests.test_wait_closed_on_close`: CPython ok, pyJVM FAIL. out of scope with reason: core `bytes(obj)` ignores `__bytes__`; wsgiref's `bytes(self.headers)` raises in the handler, so the response stops after the headers (PyRuntime.java bytesFromObject)

### events

pyJVM passed/failed/errors/skipped: 202/5/27/34 (+22 deselected); CPython: 272/0/0/0 (+22 deselected)

- `test_events.EPollEventLoopTests.test_create_server_ssl`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.EPollEventLoopTests.test_create_server_ssl_match_failed`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.EPollEventLoopTests.test_create_server_ssl_verified`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.EPollEventLoopTests.test_create_server_ssl_verify_failed`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.EPollEventLoopTests.test_create_ssl_connection`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.EPollEventLoopTests.test_create_ssl_unix_connection`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.EPollEventLoopTests.test_create_unix_server_ssl`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.EPollEventLoopTests.test_create_unix_server_ssl_verified`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.EPollEventLoopTests.test_create_unix_server_ssl_verify_failed`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.EPollEventLoopTests.test_run_until_complete_nesting`: CPython ok, pyJVM FAIL. core GC timing (no ResourceWarning, late close): no 'coroutine was never awaited' warning
- `test_events.EPollEventLoopTests.test_ssl_connect_accepted_socket`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.EPollEventLoopTests.test_subprocess_close_client_stream`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.EPollEventLoopTests.test_subprocess_exec`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.EPollEventLoopTests.test_subprocess_interactive`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.EPollEventLoopTests.test_subprocess_kill`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.EPollEventLoopTests.test_subprocess_send_signal`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.EPollEventLoopTests.test_subprocess_stderr`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.EPollEventLoopTests.test_subprocess_stderr_redirect_to_stdout`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.EPollEventLoopTests.test_subprocess_terminate`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.EPollEventLoopTests.test_write_named_fifo_unread_data`: CPython ok, pyJVM skipped. out of scope with reason: `os.mkfifo` is absent (PosixOs*, not an N3 class)
- `test_events.HandleTests.test_coroutine_like_object_debug_formatting`: CPython ok, pyJVM FAIL. out of scope with reason: core `_format_coroutine` of a coroutine-like object (code attribute `co_name` / `__qualname__`)
- `test_events.HandleTests.test_handle_repr`: CPython ok, pyJVM FAIL. out of scope with reason: core `repr(function)` has no ` at 0x...` part, so the `functools.partialmethod` callback repr does not match (PyRuntime.java repr)
- `test_events.PollEventLoopTests.test_create_server_ssl`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.PollEventLoopTests.test_create_server_ssl_match_failed`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.PollEventLoopTests.test_create_server_ssl_verified`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.PollEventLoopTests.test_create_server_ssl_verify_failed`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.PollEventLoopTests.test_create_ssl_connection`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.PollEventLoopTests.test_create_ssl_unix_connection`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.PollEventLoopTests.test_create_unix_server_ssl`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.PollEventLoopTests.test_create_unix_server_ssl_verified`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.PollEventLoopTests.test_create_unix_server_ssl_verify_failed`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.PollEventLoopTests.test_run_until_complete_nesting`: CPython ok, pyJVM FAIL. core GC timing (no ResourceWarning, late close): no 'coroutine was never awaited' warning
- `test_events.PollEventLoopTests.test_ssl_connect_accepted_socket`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.PollEventLoopTests.test_subprocess_close_client_stream`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.PollEventLoopTests.test_subprocess_exec`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.PollEventLoopTests.test_subprocess_interactive`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.PollEventLoopTests.test_subprocess_kill`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.PollEventLoopTests.test_subprocess_send_signal`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.PollEventLoopTests.test_subprocess_stderr`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.PollEventLoopTests.test_subprocess_stderr_redirect_to_stdout`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.PollEventLoopTests.test_subprocess_terminate`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.PollEventLoopTests.test_write_named_fifo_unread_data`: CPython ok, pyJVM skipped. out of scope with reason: `os.mkfifo` is absent (PosixOs*, not an N3 class)
- `test_events.SelectEventLoopTests.test_create_server_ssl`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.SelectEventLoopTests.test_create_server_ssl_match_failed`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.SelectEventLoopTests.test_create_server_ssl_verified`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.SelectEventLoopTests.test_create_server_ssl_verify_failed`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.SelectEventLoopTests.test_create_ssl_connection`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.SelectEventLoopTests.test_create_ssl_unix_connection`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.SelectEventLoopTests.test_create_unix_server_ssl`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.SelectEventLoopTests.test_create_unix_server_ssl_verified`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.SelectEventLoopTests.test_create_unix_server_ssl_verify_failed`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.SelectEventLoopTests.test_run_until_complete_nesting`: CPython ok, pyJVM FAIL. core GC timing (no ResourceWarning, late close): no 'coroutine was never awaited' warning
- `test_events.SelectEventLoopTests.test_ssl_connect_accepted_socket`: CPython ok, pyJVM skipped. blocked: ssl
- `test_events.SelectEventLoopTests.test_subprocess_close_client_stream`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.SelectEventLoopTests.test_subprocess_exec`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.SelectEventLoopTests.test_subprocess_interactive`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.SelectEventLoopTests.test_subprocess_kill`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.SelectEventLoopTests.test_subprocess_send_signal`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.SelectEventLoopTests.test_subprocess_stderr`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.SelectEventLoopTests.test_subprocess_stderr_redirect_to_stdout`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.SelectEventLoopTests.test_subprocess_terminate`: CPython ok, pyJVM ERROR. blocked: `sys.executable`
- `test_events.SelectEventLoopTests.test_write_named_fifo_unread_data`: CPython ok, pyJVM skipped. out of scope with reason: `os.mkfifo` is absent (PosixOs*, not an N3 class)
- `test_events.TestCGetEventLoop.test_get_event_loop_new_process`: CPython ok, pyJVM not collected. out of scope: family (the C accelerator `_asyncio` is absent, so the class is not collected)
- `test_events.TestCGetEventLoop.test_get_event_loop_returns_running_loop`: CPython ok, pyJVM not collected. out of scope: family (the C accelerator `_asyncio` is absent, so the class is not collected)
- `test_events.TestCGetEventLoop.test_get_event_loop_returns_running_loop2`: CPython ok, pyJVM not collected. out of scope: family (the C accelerator `_asyncio` is absent, so the class is not collected)
- `test_events.TestCGetEventLoop.test_get_running_loop_already_running`: CPython ok, pyJVM not collected. out of scope: family (the C accelerator `_asyncio` is absent, so the class is not collected)
- `test_events.TestPyGetEventLoop.test_get_event_loop_new_process`: CPython ok, pyJVM skipped. blocked: multiprocessing
- `test_events.TimerTests.test_timer_comparison`: CPython ok, pyJVM ERROR. out of scope with reason: core inherited `object.__ne__` missing on an instance (PyRuntime.java getattr)
- `test_events.UnixPipeObjectSupportTests.test_read_fifo`: CPython ok, pyJVM ERROR. out of scope with reason: `os.mkfifo` is absent (PosixOs*, not an N3 class)
- `test_events.UnixPipeObjectSupportTests.test_write_fifo`: CPython ok, pyJVM ERROR. out of scope with reason: `os.mkfifo` is absent (PosixOs*, not an N3 class)

### lowlevel (test_sock_lowlevel)

pyJVM: the module does not import, so 0 tests ran; CPython: 45/0/0/0.

- 39 tests (`BaseSockTestsMixin` x EPoll/Poll/Select, plus the Unix and the TCP racing tests): CPython ok, pyJVM not run.
  out of scope with reason: the pyJVM compiler raises `NotImplementedError: yield inside AugAssign is not implemented yet`
  (`pyjvm315/compiler.py`, about line 2022) on `data += await self.loop.sock_recv(...)`.
- `{EPoll,Poll,Select}EventLoopTests.test_huge_content` and `test_huge_content_recvinto` (6 tests): CPython ok, pyJVM not run.
  out of scope with reason: the same compiler defect; behind it, core `bytes(obj)` ignores `__bytes__`
  (PyRuntime.java bytesFromObject). The wsgiref server stops after the `Server:` header line, and the client then spins on `b''`.

Triage (not part of the counts): with a copy of the module whose one AugAssign line is rewritten as `data = data + await ...`
(`corpus2`), and with `test_huge_content` and `test_huge_content_recvinto` deselected, all 39 remaining tests match CPython.
With that copy, the two `test_huge_content*` tests spin at 100% CPU for more than 8 minutes (CPython: seconds): this is the
`__bytes__` defect above, not a slow socket path.

## test_above_fd_setsize

It ran alone and last among the ticket 13 runs (no other ticket 13 JVM: both gate runs had finished at 07:49:23), in a fresh JVM,
under `timeout 600`, with only the `cpu` resource enabled (no network). Other tickets: ticket 12's module run in slot A
(`t12cpy.sh`, started 06:39) was in progress, so a ticket 12 JVM on clone A was very likely running at the same time; I did
not count JVMs at that moment.
pyJVM: 2 passed, 2 skipped (25 s, no hang, the JVM did not die). CPython: 2 passed, 2 skipped (2 s).
`EpollSelectorTestCase` and `PollSelectorTestCase` pass on both; `DevpollSelectorTestCase` and `KqueueSelectorTestCase` are skipped
on both (not available on Linux). The result matches CPython.

## Label totals

Over all 10 modules (one count per differing test):

| label | tests |
|---|---|
| out of scope with reason | 105 (60, plus the 45 of test_sock_lowlevel) |
| blocked: ssl | 46 |
| blocked: `sys.executable` | 26 |
| core: `__call__` (fix pending, ticket 12) | 21 |
| core GC timing (no ResourceWarning, late close) | 6 |
| blocked: fork | 5 |
| out of scope: family | 4 |
| blocked: multiprocessing | 1 |
| blocked: `_testcapi` | 0 |
| unsafe: not run | 0 |
| total | 214 |

No test is unclassified.

## Tests to rerun after ticket 12 (`__call__`) merges

21 tests. Mock's `_callable` checks `__call__`, which pyJVM's `getattr` does not find, so a `side_effect` function is taken for an iterable.

- test_selector_events.BaseSelectorEventLoopTests: `test_accept_connection_skip_connectionabortederror`
- test_selector_events.SelectorSocketTransportBufferedProtocolTests: `test_buffer_updated_error`, `test_proto_type_switch`,
  `test_read_eof_received_error`, `test_read_ready`, `test_read_ready_conn_reset`, `test_read_ready_eof`,
  `test_read_ready_eof_keep_open`, `test_read_ready_err`, `test_read_ready_tryagain`, `test_read_ready_tryagain_interrupted`
- test_selector_events.SelectorSocketTransportTests: `test_pause_reading_connection_made`, `test_write_buffer_after_close`,
  `test_write_eof_buffer`, `test_write_ready_resume_writing_closes`, `test_write_sendmsg_resume_writing_closes`
- test_sendfile.{EPoll,Poll,Select}EventLoopTests: `test_sendfile_no_fallback_for_fallback_transport`
- test_base_events.BaseEventLoopWithSelectorTests: `test_create_connection_ssl_server_hostname_default`, `test_getnameinfo`

Rerun: `test_asyncio.test_selector_events`, `test_asyncio.test_sendfile` and `test_asyncio.test_base_events`.

## Defects found (report only, not fixed here)

Reproductions are lines of the triage probes in the scratch folder (`probe1.py`, `probe2.py`, `probe5.py`; no network).
They were run on CPython 3.15 and pyJVM 3.15 (clone B at 55dda13, log `~/pyjvm-work/n3/t13/probes-review.log`).

| defect | tests | where | reproduction (CPython -> pyJVM) |
|---|---|---|---|
| code attributes return 0 (`co_flags`), so `inspect.iscoroutinefunction` is False | 15 | `PyFrameSupport.java` (code attributes, about line 171) | probe1: `af.__code__.co_flags` 0x83 -> 0x0; `iscoroutinefunction(af)` True -> False |
| `delattr` ignores a class `__delattr__` (mock `_mock_set_magics`) | 25 | `PyRuntime.java` (delattr) | probe1: `delattr(D(), "foo")` calls `D.__delattr__` -> AttributeError |
| `getattr` does not find `__call__` | 21 | `PyRuntime.java` getattr (ticket 12) | probe1: `getattr(f, "__call__", None) is not None` True -> False; `Mock(side_effect=lambda: 42)()` 42 -> TypeError "object is not an iterator" |
| `bytes(obj)` ignores `__bytes__` | 13 (7 test_streams, 6 test_sock_lowlevel) | `PyRuntime.java` (bytesFromObject, about line 2064) | probe5: `bytes(B())` with `__bytes__` b'ok' -> TypeError "'B' object is not iterable"; probe2: GET to `run_test_server` returns the full response -> no output before the 120 s alarm |
| pickle of a builtin type in a `__reduce__` result | 1 | `PyRuntime.java` (reduce) | probe5: `pickle.dumps(IncompleteReadError(b"ab", 5), 0)` (and protocols 1, 2) -> PicklingError "Can't pickle PyBuiltinType object" |
| `__repr__` assigned on a Mock after creation not used | 1 | `PyRuntime.java` (repr lookup) | probe5: `m.__repr__ = Mock(return_value="<R>"); repr(m)` `<R>` -> `<Mock id=...>` |
| inherited `object.__ne__` missing on an instance | 1 | `PyRuntime.java` (getattr) | probe5: slotted `E().__ne__(E())` NotImplemented -> AttributeError |
| coroutine (or coroutine-like object) without `__name__`/`__qualname__` | 2 | `PyCoroutine.java` | probe5: `co().__name__` 'co' -> AttributeError |
| `repr(function)` has no ` at 0x...` part (the `functools.partialmethod` callback repr) | 1 | `PyRuntime.java` (repr) | probe5: `" at 0x" in repr(f)` True -> False; `repr(partialmethod(f))` ends `<function f>` |
| `os.mkfifo` absent | 5 | `PosixOs*.java` | probe5: `hasattr(os, "mkfifo")` True -> False |
| `yield` inside AugAssign | 45 | `pyjvm315/compiler.py` (about line 2022) | probe5: `exec("async def g(s):\n    d = b''\n    d += await s\n")` compiles -> NotImplementedError |
| no `idna` codec | 1 | needs `unicodedata` (codecs) | probe5: `"x".encode("idna")` b'x' -> LookupError |
| pprint of a mappingproxy recurses | 1 | `PyRuntime.java` (mappingproxy copy) | probe5: `pprint.pformat([MappingProxyType({"a": {"b": [1, 2]}})], width=10)` -> RecursionError |
| no ResourceWarning / RuntimeWarning at GC, async generators not finalized by `gc.collect` | 6 | core GC timing (JVM GC) | probe5: an un-awaited `co()` then `gc.collect()` records `['RuntimeWarning']` -> `[]` |

`gc.get_referrers` (1 test) cannot be provided on the JVM, by design (probe1: NotImplementedError).
`test_huge_content*` is not a separate defect: it is the `__bytes__` row above.

Follow-up, not fixed here (lead decision): `WarningsModule.warn` (`runtime/pyjvm315/runtime/WarningsModule.java`, about
line 81) still takes the module globals of the frame at `stacklevel` through `Namespaces.globalsOfOwner(frame.owner)`.
When that frame is a native frame, this raises `RuntimeError` instead of using an empty globals mapping, as `f_globals` now does.

## r1 versus r3

r1 ran before the fix. In r1, test_server hung until its timeout and test_base_events ran away in `test_blocking_socket`.
Both came from asyncio debug mode reading `f_globals` of a native frame. r2 was a partial triage run, stopped once the fix
made it obsolete. r3 is the result reported above.

## Gates for the core fix (334e70e)

- Linux 3.15 (clone C): 27 cases pass except `socket_posix_names` (known `gai idna` and `gethostname` lines only); `tests/test_posix_*.py` 99 passed.
- Linux 3.14 (clone C): the same; 99 passed.
- Linux 3.13 (clone B): the same (`io_memory` and `io_codecs_basic` skip: they need 3.14 or later); 99 passed.
- Windows 3.15 (W-min): javac OK, methodsize 0 of 5435, 16 cases pass (including the Windows asyncio cases and
  `frame_globals_native`), `tests/test_import_runtime.py` 7 passed. `native_stdlib_modules` ran 0 cases: it is the known
  directory case that W-min skips, the same as at checkpoints I-C and I-D.

Reruns after the review fixes (55dda13: `ClassValue` cache in `PyFrameSupport`, the stronger `frame_globals_native`):

- `frame_globals_native`: CPython 3.13, 3.14 and 3.15 give identical output. pyJVM passes on 3.13 (clone B), 3.14 and 3.15 (clone C).
- S-min pytest on 3.15 (clone C, `tests/test_posix_*.py`): 99 passed.
- W-min (Windows 3.15): javac OK, methodsize 0 of 5438, `tests/test_import_runtime.py` 7 passed, and 16 cases pass:
  `frame_globals_native` plus the Windows asyncio cases (`asyncio_run_timers`, `asyncio_subprocess_pipes`,
  `asyncio_named_pipe_server`, `asyncio_windows_utils_pipe`, `overlapped_socket_io`). `native_stdlib_modules` ran 0 cases,
  the known skipped directory case.

## Notes

- A stale `run.lock` (slot 1) was left by an earlier run. Ticket 12 has reused that slot since.
- Scratch scripts and logs: `E:\pyjvm-work\n3\t13` (Windows) and `~/pyjvm-work/n3/t13` (WSL).
