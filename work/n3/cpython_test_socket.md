# CPython `test_socket` under pyJVM (N3 ticket 12)

Lane 3.15. The tree is branch `n3-t12` at `5cc110f` (n3 `b98ff3b` plus the ticket 12 commits below). The test file is CPython
corpus `5b28ebd`, `Lib/test/test_socket.py`: 86 test classes, 751 tests. Runs used WSL clone `~/pyjvm-n3-A` on
2026-11-27.

## How it was run

- Every class was run on its own, first under the reference CPython 3.15 (`--cpython-only`) and then under pyJVM
  (`--jvm-only`). Both lanes used `tools/run_cpython_test.py` with the runner replaced by a scratch copy of
  `tools/pyjvm_regrtest.py` (`t12_regrtest.py`, kept outside the repo).
  - The copy sets `test.support.use_resources` to regrtest's ALL_RESOURCES minus `network`, `urlfetch` and `cpu`. It
    refuses to start if `network` or `urlfetch` is enabled.
  - It also takes a deselection list. Only `test_sethostname` is deselected.
  - A CPython probe confirmed the guard: `requires('network')` skips, and `test_idna` skips.
  - The guard was in place before any class ran.
- Each lane ran in its own session with stdin `/dev/null`, under `timeout 900`. The whole batch held one run-lock
  slot, so only one JVM ran at a time.
- DNS (owner decision Q4) happens only inside these CPython test runs. The tests that resolve names are
  `testHostnameRes`, `test_host_resolution_bad_address`, `testSockName`, `test_getfqdn_filter_localhost`,
  `testGetaddrinfo` (`localhost`) and `test_getnameinfo` (`AI_NUMERICHOST`). Nothing in the `network` resource ran.
- Host notes (WSL 2):
  - The kernel has `AF_CAN`, but there is no `vcan0` interface (only `eth0` and `lo`). So `BasicCANTest` runs, while
    `CANTest`, `ISOTPTest` and `J1939Test` skip, and no frame is sent.
  - `/dev/vsock` exists, and its local CID is `0xffffffff`.
  - CPython skips `ThreadedVSOCKSocketStreamTest` because `platform.release()` says WSL.
- A first pass showed that every class built on `ThreadableTest` (52 classes) hung under pyJVM. That pass is in the
  scratch `r1` directory. The client thread died at `hasattr(test_func, '__call__')`, and the server then blocked for
  ever. The hung JVM was stopped by pid.
  - The lead approved a core fix. The fix and the other changes are listed under "Fixed here".
  - Every class was then run again into `r2`. That is the table below.
- Columns are pass / fail / error / skip. `(T)` marks a class built on `ThreadableTest`.

| Class | tests | CPython | pyJVM |
|---|---|---|---|
| TestLazyImport | 1 | 1 / 0 / 0 / 0 | 0 / 0 / 0 / 1 |
| ThreadedVSOCKSocketStreamTest (T) | 1 | 0 / 0 / 0 / 1 | 0 / 0 / 1 / 0 |
| GeneralModuleTests | 79 | 68 / 0 / 0 / 9 (+1 deselected) | 65 / 3 / 0 / 9 (+1 deselected) |
| BasicCANTest | 8 | 8 / 0 / 0 / 0 | 6 / 1 / 1 / 0 |
| CANTest (T) | 4 | 0 / 0 / 0 / 4 | 0 / 0 / 0 / 4 |
| ISOTPTest | 6 | 0 / 0 / 0 / 6 | 0 / 0 / 0 / 6 |
| J1939Test | 3 | 0 / 0 / 0 / 3 | 0 / 0 / 0 / 3 |
| BasicRDSTest | 3 | 0 / 0 / 0 / 3 | 0 / 0 / 0 / 3 |
| RDSTest (T) | 5 | 0 / 0 / 0 / 5 | 0 / 0 / 0 / 5 |
| BasicQIPCRTRTest | 6 | 0 / 0 / 0 / 6 | 0 / 0 / 0 / 6 |
| BasicVSOCKTest | 4 | 4 / 0 / 0 / 0 | 4 / 0 / 0 / 0 |
| BasicBluetoothTest | 1 | 0 / 0 / 0 / 1 | 0 / 0 / 0 / 1 |
| BluetoothTest | 14 | 0 / 0 / 0 / 14 | 0 / 0 / 0 / 14 |
| BasicHyperVTest | 7 | 0 / 0 / 0 / 7 | 0 / 0 / 0 / 7 |
| BasicTCPTest (T) | 10 | 9 / 0 / 0 / 1 | 9 / 0 / 0 / 1 |
| BasicUDPTest (T) | 3 | 3 / 0 / 0 / 0 | 3 / 0 / 0 / 0 |
| BasicUDPLITETest (T) | 3 | 3 / 0 / 0 / 0 | 3 / 0 / 0 / 0 |
| CmsgMacroTests | 2 | 2 / 0 / 0 / 0 | 2 / 0 / 0 / 0 |
| SendmsgUDPTest (T) | 11 | 11 / 0 / 0 / 0 | 11 / 0 / 0 / 0 |
| RecvmsgUDPTest (T) | 11 | 11 / 0 / 0 / 0 | 11 / 0 / 0 / 0 |
| RecvmsgIntoUDPTest (T) | 14 | 14 / 0 / 0 / 0 | 14 / 0 / 0 / 0 |
| SendmsgUDP6Test (T) | 11 | 11 / 0 / 0 / 0 | 11 / 0 / 0 / 0 |
| RecvmsgUDP6Test (T) | 11 | 11 / 0 / 0 / 0 | 11 / 0 / 0 / 0 |
| RecvmsgIntoUDP6Test (T) | 14 | 14 / 0 / 0 / 0 | 14 / 0 / 0 / 0 |
| RecvmsgRFC3542AncillaryUDP6Test (T) | 18 | 18 / 0 / 0 / 0 | 18 / 0 / 0 / 0 |
| RecvmsgIntoRFC3542AncillaryUDP6Test (T) | 18 | 18 / 0 / 0 / 0 | 18 / 0 / 0 / 0 |
| SendmsgUDPLITETest (T) | 11 | 11 / 0 / 0 / 0 | 11 / 0 / 0 / 0 |
| RecvmsgUDPLITETest (T) | 11 | 11 / 0 / 0 / 0 | 11 / 0 / 0 / 0 |
| RecvmsgIntoUDPLITETest (T) | 14 | 14 / 0 / 0 / 0 | 14 / 0 / 0 / 0 |
| SendmsgUDPLITE6Test (T) | 11 | 11 / 0 / 0 / 0 | 11 / 0 / 0 / 0 |
| RecvmsgUDPLITE6Test (T) | 11 | 11 / 0 / 0 / 0 | 11 / 0 / 0 / 0 |
| RecvmsgIntoUDPLITE6Test (T) | 14 | 14 / 0 / 0 / 0 | 14 / 0 / 0 / 0 |
| RecvmsgRFC3542AncillaryUDPLITE6Test (T) | 18 | 18 / 0 / 0 / 0 | 18 / 0 / 0 / 0 |
| RecvmsgIntoRFC3542AncillaryUDPLITE6Test (T) | 18 | 18 / 0 / 0 / 0 | 18 / 0 / 0 / 0 |
| SendmsgTCPTest (T) | 13 | 13 / 0 / 0 / 0 | 13 / 0 / 0 / 0 |
| RecvmsgTCPTest (T) | 13 | 13 / 0 / 0 / 0 | 13 / 0 / 0 / 0 |
| RecvmsgIntoTCPTest (T) | 16 | 16 / 0 / 0 / 0 | 16 / 0 / 0 / 0 |
| SendmsgSCTPStreamTest (T) | 13 | 13 / 0 / 0 / 0 | 13 / 0 / 0 / 0 |
| RecvmsgSCTPStreamTest (T) | 13 | 13 / 0 / 0 / 0 | 13 / 0 / 0 / 0 |
| RecvmsgIntoSCTPStreamTest (T) | 16 | 16 / 0 / 0 / 0 | 16 / 0 / 0 / 0 |
| SendmsgUnixStreamTest (T) | 13 | 13 / 0 / 0 / 0 | 13 / 0 / 0 / 0 |
| RecvmsgUnixStreamTest (T) | 13 | 13 / 0 / 0 / 0 | 13 / 0 / 0 / 0 |
| RecvmsgIntoUnixStreamTest (T) | 16 | 16 / 0 / 0 / 0 | 16 / 0 / 0 / 0 |
| RecvmsgSCMRightsStreamTest (T) | 18 | 18 / 0 / 0 / 0 | 18 / 0 / 0 / 0 |
| RecvmsgIntoSCMRightsStreamTest (T) | 18 | 18 / 0 / 0 / 0 | 18 / 0 / 0 / 0 |
| InterruptedRecvTimeoutTest | 6 | 6 / 0 / 0 / 0 | 6 / 0 / 0 / 0 |
| InterruptedSendTimeoutTest | 3 | 3 / 0 / 0 / 0 | 3 / 0 / 0 / 0 |
| TCPCloserTest (T) | 1 | 1 / 0 / 0 / 0 | 1 / 0 / 0 / 0 |
| BasicSocketPairTest (T) | 3 | 3 / 0 / 0 / 0 | 3 / 0 / 0 / 0 |
| PurePythonSocketPairTest (T) | 5 | 5 / 0 / 0 / 0 | 5 / 0 / 0 / 0 |
| NonBlockingTCPTests (T) | 8 | 7 / 0 / 0 / 1 | 7 / 0 / 0 / 1 |
| FileObjectClassTestCase (T) | 10 | 10 / 0 / 0 / 0 | 10 / 0 / 0 / 0 |
| UnbufferedFileObjectClassTestCase (T) | 15 | 15 / 0 / 0 / 0 | 14 / 1 / 0 / 0 |
| LineBufferedFileObjectClassTestCase (T) | 10 | 10 / 0 / 0 / 0 | 10 / 0 / 0 / 0 |
| SmallBufferedFileObjectClassTestCase (T) | 10 | 10 / 0 / 0 / 0 | 10 / 0 / 0 / 0 |
| UnicodeReadFileObjectClassTestCase (T) | 10 | 10 / 0 / 0 / 0 | 10 / 0 / 0 / 0 |
| UnicodeWriteFileObjectClassTestCase (T) | 10 | 10 / 0 / 0 / 0 | 10 / 0 / 0 / 0 |
| UnicodeReadWriteFileObjectClassTestCase (T) | 10 | 10 / 0 / 0 / 0 | 10 / 0 / 0 / 0 |
| BasicTCPTest2 (T) | 10 | 9 / 0 / 0 / 1 | 9 / 0 / 0 / 1 |
| NetworkConnectionNoServer | 4 | 4 / 0 / 0 / 0 | 4 / 0 / 0 / 0 |
| NetworkConnectionAttributesTest (T) | 6 | 6 / 0 / 0 / 0 | 6 / 0 / 0 / 0 |
| NetworkConnectionBehaviourTest (T) | 2 | 2 / 0 / 0 / 0 | 2 / 0 / 0 / 0 |
| TCPTimeoutTest | 3 | 3 / 0 / 0 / 0 | 3 / 0 / 0 / 0 |
| UDPTimeoutTest | 2 | 2 / 0 / 0 / 0 | 2 / 0 / 0 / 0 |
| UDPLITETimeoutTest | 2 | 2 / 0 / 0 / 0 | 2 / 0 / 0 / 0 |
| TestExceptions | 2 | 2 / 0 / 0 / 0 | 1 / 1 / 0 / 0 |
| TestLinuxAbstractNamespace | 6 | 6 / 0 / 0 / 0 | 6 / 0 / 0 / 0 |
| TestUnixDomain | 6 | 5 / 0 / 0 / 1 | 4 / 0 / 1 / 1 |
| BufferIOTest (T) | 8 | 8 / 0 / 0 / 0 | 8 / 0 / 0 / 0 |
| TIPCTest | 1 | 0 / 0 / 0 / 1 | 0 / 0 / 0 / 1 |
| TIPCThreadableTest (T) | 1 | 0 / 0 / 0 / 1 | 0 / 0 / 0 / 1 |
| ContextManagersTest (T) | 2 | 2 / 0 / 0 / 0 | 2 / 0 / 0 / 0 |
| InheritanceTest | 7 | 7 / 0 / 0 / 0 | 7 / 0 / 0 / 0 |
| NonblockConstantTest | 1 | 1 / 0 / 0 / 0 | 1 / 0 / 0 / 0 |
| TestSocketSharing | 4 | 0 / 0 / 0 / 4 | 0 / 0 / 0 / 4 |
| SendfileUsingSendTest (T) | 11 | 11 / 0 / 0 / 0 | 11 / 0 / 0 / 0 |
| SendfileUsingSendfileTest (T) | 11 | 11 / 0 / 0 / 0 | 11 / 0 / 0 / 0 |
| LinuxKernelCryptoAPI | 7 | 7 / 0 / 0 / 0 | 0 / 0 / 7 / 0 |
| TestMacOSTCPFlags | 1 | 0 / 0 / 0 / 1 | 0 / 0 / 0 / 1 |
| TestQuickackFlag | 1 | 1 / 0 / 0 / 0 | 1 / 0 / 0 / 0 |
| TestMSWindowsTCPFlags | 1 | 0 / 0 / 0 / 1 | 0 / 0 / 0 / 1 |
| CreateServerTest | 5 | 5 / 0 / 0 / 0 | 5 / 0 / 0 / 0 |
| CreateServerFunctionalTest | 4 | 4 / 0 / 0 / 0 | 4 / 0 / 0 / 0 |
| SendRecvFdsTests | 1 | 1 / 0 / 0 / 0 | 1 / 0 / 0 / 0 |
| FreeThreadingTests | 1 | 1 / 0 / 0 / 0 | 1 / 0 / 0 / 0 |
| ReentrantMutationTests | 2 | 2 / 0 / 0 / 0 | 0 / 0 / 2 / 0 |
| **Total** | 751 | 678 / 0 / 0 / 71 (+1 deselected) | 660 / 6 / 12 / 71 (+1 deselected) |

The `tests` column counts the loader's listing, and the per-lane cells count RESULT lines. In GeneralModuleTests the
`locale=` subtests of one test are reported separately; they are not counted in the cells.

## Every difference

There are 19 differing tests. The label totals:

| Label | Tests |
|---|---|
| out of scope: family | 10 |
| core GC timing (no ResourceWarning, late close) | 3 |
| out of scope with reason | 6 |
| unclassified | 0 |

| Class.test | CPython | pyJVM | Cause | Label |
|---|---|---|---|---|
| TestLazyImport.test_lazy_import | ok | skip | `@cpython_only` (it checks CPython's lazy-import machinery) | out of scope with reason: CPython implementation detail |
| ThreadedVSOCKSocketStreamTest.testStream | skip | error | CPython skips on WSL (`platform.release()`). pyJVM has no `os.uname`, so the WSL check is false. The test then fails at `bind(): bad family`, before any syscall. `AF_VSOCK` addresses are not supported. | out of scope: family |
| GeneralModuleTests.test_dealloc_warn | ok | fail | No ResourceWarning for a socket that is dropped without being closed | core GC timing |
| GeneralModuleTests.test_weakref | ok | fail | The proxy is still alive after `del`; there is no refcount-driven deallocation | core GC timing |
| GeneralModuleTests.test_socket_type | ok | fail | `_socket.socket.foo = 1` is not refused. pyJVM has a "sealed" flag (immutable and not subclassable) but no flag for "immutable but subclassable" (PyClass/PyRuntime). | out of scope with reason: core type flag, reported |
| BasicCANTest.testBindAny | ok | error | `bind(): bad family`: `AF_CAN` addresses are not supported | out of scope: family |
| BasicCANTest.testTooLongInterfaceName | ok | fail | The same cause (the expected "interface name too long" comes from CAN address parsing) | out of scope: family |
| LinuxKernelCryptoAPI (7 tests) | ok | error | `AF_ALG`: `bind(): bad family`; there is no `sendmsg_afalg` | out of scope: family |
| UnbufferedFileObjectClassTestCase.testMakefileCloseSocketDestroy | ok | fail | `sys.getrefcount` does not drop when the file is closed (there are no refcounts) | core GC timing |
| TestExceptions.testExceptionTree | ok | fail | Importing `multiprocessing` (test_socket imports it) defines its own `class TimeoutError(ProcessError)`. From then on the builtin `TimeoutError`'s MRO is `(TimeoutError, ProcessError, Exception, ...)` and `issubclass(TimeoutError, OSError)` is False. The builtin's bases are looked up by class name (probes `p6.py`, `p7.py`). | out of scope with reason: core defect, reported |
| TestUnixDomain.testUnencodableAddr | ok | error | `bind` and `getsockname` with the surrogate-escaped path pass. The cleanup `os.unlink(path)` fails with "Malformed input or input contains unmappable characters": the os module cannot encode a surrogateescape path. | out of scope with reason: os module, reported |
| ReentrantMutationTests (2 tests) | ok | error | The data and buffers are Python objects with `__buffer__` (PEP 688). The runtime has no `__buffer__` protocol anywhere (`bytes(obj)` and `memoryview(obj)` don't have one either), so sendmsg/recvmsg_into reject them. | out of scope with reason: no PEP 688 in the runtime, reported |

## Fixed here (commits on `n3-t12`)

| Commit | File | Fix | Pinned by |
|---|---|---|---|
| `0249cc3` | PyRuntime (core, lead-approved) | `getattr(obj, '__call__')` returns a method-wrapper for a function, lambda, bound/class/static method, builtin, builtin bound method, class or builtin type that has no `__call__` of its own (function attribute, class MRO, metaclass). User instances are unchanged. | case `callable_dunder_call` (failed before on all three lanes) |
| `859b93c` | PyRuntime (core, lead-approved) | The same rule in `callMethod` and `callMethodDynamic`, for the compiled `x.__call__(...)` form | case `callable_dunder_call` (`len.__call__`) |
| `c47bf8c` | ThreadModule (lead-approved) | `_thread.exit()` raises SystemExit | case `thread_exit` |
| `98b1f66` | SocketCommon | The timeout argument accepts `__index__` objects; on 3.15 it also accepts any real number through `__float__` (Decimal, Fraction), with CPython's texts | pytest `test_posix_socket_core.py::test_timeout_argument_types` |
| `5cc110f` | SocketCommon | On 3.14 the TypeError names the module-qualified type (`%T`), as measured; 3.13 and 3.15 use the bare name | the same pytest on 3.14 |
| `d4f5a93` | PosixSocketModule | `_socket.socket` refuses pickle and copy with a TypeError (`NativeTypes.noPickle(sock, true)`) | pytest `test_posix_socket_core.py::test_pickle_is_type_error` |

These fixes resolve the following:

- GeneralModuleTests.testDefaultTimeout (Decimal) and test_pickle.
- All 52 `ThreadableTest` classes. Before the fixes, each one hung at its first test that ran: the client never
  started, so the server waited for ever. Now 532 tests in them pass, the same as CPython.

## Notes

- The ticket's first listing run (CPython only, import only) ran before the resource guard. No test ran in it.
- Leftovers: one `@test_*_tmp-\udcff` socket file was left behind in the scratch cwd by the failing `os.unlink` above.
  It was removed.
- The `run.lock` slot files under `E:\pyjvm-work` were shared with tickets 13 and 14. This batch held one slot and
  released it each time.
