# SPDX-License-Identifier: GPL-3.0-or-later
"""The POSIX socket object (N3 ticket 3): every socket descriptor is the kernel's, close-on-exec and owned by the
runtime's descriptor table (``os.closerange`` sees it); the finalizer closes dropped sockets but never a number that was
closed behind the socket's back and reused; detached and ``fileno=``-wrapped descriptors are closed exactly once; nothing
leaks over many rounds or failed creations; ``settimeout``/``setblocking`` switch ``O_NONBLOCK`` as CPython does. Each
test runs a script under pyJVM and (except the inherited-descriptor test) under the reference CPython of the lane; the
outputs must be identical, and the key lines are also checked against fixed expectations.

SAFETY (n3_plan 2.3): socketpair and unbound, unconnected sockets only; nothing is bound, connected, listened on or sent to
the network; no name is resolved; every descriptor a script hands to ``fileno=``, ``os.close`` or ``os.closerange`` is one
it (or this test process) created; every wait is bounded (at most 2 s); every subprocess has a timeout."""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import build_selfhosted

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the POSIX socket object is Linux-only")


@pytest.fixture(scope="module")
def jvm_kit():
    with tempfile.TemporaryDirectory(prefix="pyjvm-posix-socket-core-") as td:
        runtime = Path(td) / "runtime"
        build_runtime(runtime)
        yield runtime, build_selfhosted(Path(td) / "selfhosted")


def _run_pyjvm(kit, main: Path, env: dict[str, str], pass_fds: tuple[int, ...] = ()) -> subprocess.CompletedProcess[str]:
    """Compile ``main`` and run it under pyJVM (the pattern of test_posix_fds), with a timeout."""
    runtime, selfhosted = kit
    out = main.parent / "out"
    compile_file(main, out, "ConformanceMain")
    shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
    full = os.environ.copy()
    full.update(env)
    full["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    full["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    full.setdefault("PYTHONIOENCODING", "utf-8")
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-cp", str(out) + os.pathsep + str(selfhosted), "ConformanceMain"]
    return subprocess.run(cmd, cwd=main.parent, capture_output=True, encoding="utf-8", errors="replace", env=full,
                          timeout=600, pass_fds=pass_fds, stdin=subprocess.DEVNULL)


def _same_as_cpython(kit, tmp_path: Path, script: str) -> str:
    """Run ``script`` under the reference CPython and under pyJVM; both must exit 0 with the same output, returned."""
    main = tmp_path / "main.py"
    main.write_text(script, encoding="utf-8")
    ref = subprocess.run([sys.executable, str(main)], capture_output=True, encoding="utf-8", timeout=120,
                         stdin=subprocess.DEVNULL, cwd=tmp_path)
    assert ref.returncode == 0, ref.stderr
    proc = _run_pyjvm(kit, main, {})
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == ref.stdout
    return ref.stdout


def _both(kit, tmp_path: Path, script: str) -> tuple[str, str]:
    """Run ``script`` under the reference CPython and under pyJVM; both must exit 0; returns (CPython, pyJVM) output."""
    main = tmp_path / "main.py"
    main.write_text(script, encoding="utf-8")
    ref = subprocess.run([sys.executable, str(main)], capture_output=True, encoding="utf-8", timeout=120,
                         stdin=subprocess.DEVNULL, cwd=tmp_path)
    assert ref.returncode == 0, ref.stderr
    proc = _run_pyjvm(kit, main, {})
    assert proc.returncode == 0, proc.stderr
    return ref.stdout, proc.stdout


# (a) every creating call gives a kernel descriptor that is close-on-exec and owned: os.closerange closes it.
ADOPT = '''
import os, fcntl, _socket
S = _socket.socket
def check(name, fd):
    listed = str(fd) in os.listdir("/proc/self/fd")
    cloexec = bool(fcntl.fcntl(fd, fcntl.F_GETFD) & fcntl.FD_CLOEXEC)
    os.closerange(fd, fd + 1)
    try:
        os.fstat(fd); closed = False
    except OSError as e:
        closed = e.errno == 9
    print(name, fd > 2, listed, cloexec, closed)
s = S(); check("socket()", s.fileno()); s.detach()
s = S(_socket.AF_UNIX, _socket.SOCK_DGRAM); check("socket(unix, dgram)", s.fileno()); s.detach()
s = S(_socket.AF_INET6, _socket.SOCK_STREAM | _socket.SOCK_NONBLOCK); check("socket(inet6, nonblock)", s.fileno()); s.detach()
a, b = _socket.socketpair(); check("socketpair a", a.fileno()); check("socketpair b", b.fileno()); a.detach(); b.detach()
a, b = _socket.socketpair(_socket.AF_UNIX, _socket.SOCK_DGRAM); check("socketpair dgram a", a.fileno()); check("socketpair dgram b", b.fileno()); a.detach(); b.detach()
s = S(); d = _socket.dup(s.fileno()); check("dup", d); s.close()
s = S(); w = S(fileno=_socket.dup(s.fileno())); check("fileno= of dup", w.fileno()); w.detach(); s.close()
'''


def test_every_creating_call_adopts(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, ADOPT)
    assert out.count("True True True True\n") == 9, out


# (a) a descriptor this runtime did not create (inherited from the test process) is adopted when wrapped with fileno=;
# without the wrap os.closerange skips it (tests/test_posix_fds.py::test_closerange_skips_unadopted_descriptors).
INHERITED = '''
import os, _socket
fd = int(os.environ["INHERITED_FD"])
s = _socket.socket(fileno=fd)
print("wrapped", s.family, s.type, s.fileno() == fd)
os.closerange(fd, fd + 1)
try:
    os.fstat(fd); print("closerange closed", False)
except OSError as e:
    print("closerange closed", e.errno == 9)
s.detach()
'''


def test_fileno_adopts_inherited_descriptor(jvm_kit, tmp_path):
    a, b = socket.socketpair()
    try:
        main = tmp_path / "main.py"
        main.write_text(INHERITED, encoding="utf-8")
        fd = a.fileno()
        proc = _run_pyjvm(jvm_kit, main, {"INHERITED_FD": str(fd)}, pass_fds=(fd,))
        assert proc.returncode == 0, proc.stderr
        assert proc.stdout == "wrapped 1 1 True\ncloserange closed True\n"
    finally:
        a.close()
        b.close()


# (b) the finalizer: dropped sockets and pairs are closed after a collection (pyJVM's Cleaner runs on its own thread, so
# the script waits up to 2 s); a socket whose number was closed with os.close and reused by os.open does not close the
# new file when it is finalized (generation guard).
FINALIZER = '''
import gc, os, time, tempfile, _socket
def nfds(): return len(os.listdir("/proc/self/fd"))
def settle(target):
    end = time.monotonic() + 2.0
    while True:
        gc.collect()
        if nfds() <= target or time.monotonic() > end: return nfds() <= target
        time.sleep(0.02)
n0 = nfds()
def drop():
    for i in range(200):
        _socket.socket()
        p = _socket.socketpair()
        _socket.socket(fileno=_socket.dup(p[0].fileno()))
        del p
drop()
print("dropped closed", settle(n0))
d = tempfile.mkdtemp()
p = os.path.join(d, "f")
with open(p, "wb") as f:
    f.write(b"second")
def stale(make):
    s = make()
    fd = s.fileno()
    os.close(fd)
    del s
    fd2 = os.open(p, os.O_RDONLY)
    print(fd2 == fd)      # the lowest free number; a JVM thread taking it in between makes this False (a loud failure)
    for _ in range(3):
        gc.collect()
    time.sleep(0.2)
    gc.collect()
    os.fstat(fd2)
    print(os.read(fd2, 100))
    os.close(fd2)
stale(lambda: _socket.socket())
stale(lambda: _socket.socketpair()[0])
os.remove(p); os.rmdir(d)
print("count back", settle(n0))
'''


def test_finalizer_closes_dropped_and_keeps_reused(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, FINALIZER)
    assert out == "dropped closed True\n" + "True\nb'second'\n" * 2 + "count back True\n"


# (c) a detached descriptor is not closed by the finalizer (the caller owns it: one os.close works, a second is EBADF);
# a fileno= wrapper closes its descriptor once, and dropping it afterwards does not close a reused number.
ONE_CLOSE = '''
import gc, os, time, tempfile, _socket
def collect():
    for _ in range(3): gc.collect()
    time.sleep(0.2); gc.collect()
def ebadf(f, *a):
    try:
        f(*a); return False
    except OSError as e:
        return e.errno == 9
s = _socket.socket(); fd = s.detach(); del s; collect()
print("detached survives", os.fstat(fd) is not None, "first close", os.close(fd), "second close EBADF", ebadf(os.close, fd))
d = tempfile.mkdtemp(); p = os.path.join(d, "f")
with open(p, "wb") as f:
    f.write(b"data")
s = _socket.socket(); fd = s.detach(); w = _socket.socket(fileno=fd); del s; collect()
print("rewrapped alive", w.fileno() == fd, os.fstat(fd) is not None)
w.close(); print("closed once", ebadf(os.fstat, fd), ebadf(os.close, fd))
fd2 = os.open(p, os.O_RDONLY); print("reused", fd2 == fd)
del w; collect(); print("reused survives", os.read(fd2, 10)); os.close(fd2)
a, b = _socket.socketpair(); fa = a.detach(); wa = _socket.socket(fileno=fa); del a
wa.close(); fd3 = os.open(p, os.O_RDONLY); print("pair reused", fd3 == fa)
del wa; collect(); print("pair reused survives", os.read(fd3, 10)); os.close(fd3); b.close()
os.remove(p); os.rmdir(d)
'''


def test_detached_and_wrapped_close_once(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, ONE_CLOSE)
    assert out == ("detached survives True first close None second close EBADF True\nrewrapped alive True True\n"
                   "closed once True True\nreused True\nreused survives b'data'\npair reused True\n"
                   "pair reused survives b'data'\n")


# (d) the descriptor count is unchanged after 2000 create/close rounds and 200 failed creations.
NO_LEAK = '''
import os, _socket
def nfds(): return len(os.listdir("/proc/self/fd"))
n0 = nfds()
for i in range(2000):
    s = _socket.socket(); s.close()
    if i % 4 == 0:
        a, b = _socket.socketpair(); a.close(); b.close()
        s = _socket.socket(); _socket.close(_socket.dup(s.fileno())); fd = s.detach(); _socket.close(fd)
print("rounds", nfds() - n0)
r, w = os.pipe()
n1 = nfds()
fails = 0
for i in range(100):
    for make in (lambda: _socket.socket(999), lambda: _socket.socket(fileno=r), lambda: _socket.socketpair(_socket.AF_INET)):
        try:
            make()
        except OSError:
            fails += 1
print("failed", fails, nfds() - n1)
os.close(r); os.close(w)
print("end", nfds() - n0)
'''


def test_no_descriptor_leak(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, NO_LEAK)
    assert out == "rounds 0\nfailed 300 0\nend 0\n"


# (e) settimeout/setblocking set and clear O_NONBLOCK; (f) a timeout socket in select.select waits as in CPython.
BLOCKING = '''
import os, time, select, _socket
s = _socket.socket()
for op, v in (("settimeout", 1.0), ("settimeout", None), ("settimeout", 0), ("setblocking", True), ("setblocking", False),
              ("settimeout", 0.5), ("setblocking", 1), ("settimeout", 0.0), ("settimeout", None)):
    getattr(s, op)(v)
    print(op, v, s.gettimeout(), s.getblocking(), os.get_blocking(s.fileno()))
s.close()
a, b = _socket.socketpair()
a.settimeout(0.05)
t = time.monotonic(); r = select.select([a], [], [], 0.05); dt = time.monotonic() - t
print("select timeout", r, 0.03 < dt < 1.0)
os.write(b.fileno(), b"x")
t = time.monotonic(); r = select.select([a], [], [], 0.05); dt = time.monotonic() - t
print("select ready", r[0] == [a], dt < 1.0, os.read(a.fileno(), 5))
print("writable", select.select([], [a], [], 0.05)[1] == [a], a.gettimeout(), os.get_blocking(a.fileno()))
a.close(); b.close()
'''


# (g) timeout argument types (N3 ticket 12, CPython's GeneralModuleTests.testDefaultTimeout): an object with __index__
# is taken on every lane (before __float__ when it has both); from 3.15 any real number (Decimal, Fraction, __float__).
# Known difference, pinned below: on 3.13 CPython's text uses tp_name, which is module-qualified for a C type
# ('decimal.Decimal'); pyJVM's decimal is the pure-Python one, a heap class, so it prints the bare 'Decimal'.
TIMEOUT_TYPES = '''
import decimal, fractions, socket
class F:
    def __float__(self): return 2.5
class I:
    def __index__(self): return 3
class FI:
    def __float__(self): return 4.5
    def __index__(self): return 5
class BadF:
    def __float__(self): return "x"
class ISub(int): pass
D = decimal.Decimal
for name, v in (("I", I()), ("FI", FI()), ("ISub", ISub(2)), ("Decimal", D("11.125")), ("Fraction", fractions.Fraction(97, 8)),
                ("F", F()), ("BadF", BadF()), ("nan", D("nan")), ("neg", D("-1")), ("huge", D("1e400")), ("str", "1")):
    for target in ("default", "socket"):
        try:
            if target == "default":
                socket.setdefaulttimeout(v); r = socket.getdefaulttimeout()
            else:
                with socket.socket() as s:
                    s.settimeout(v); r = s.gettimeout()
            print(name, target, r)
        except (TypeError, ValueError, OverflowError) as e:
            print(name, target, type(e).__name__, e)
        finally:
            socket.setdefaulttimeout(None)
'''


def test_timeout_argument_types(jvm_kit, tmp_path):
    out, jvm = _both(jvm_kit, tmp_path, TIMEOUT_TYPES)
    if sys.version_info[:2] == (3, 13):
        c_type = "'decimal.Decimal' object cannot be interpreted as an integer"
        assert out.count(c_type) == 8, out    # Decimal, nan, neg, huge on both targets
        assert jvm == out.replace(c_type, "'Decimal' object cannot be interpreted as an integer")
    else:
        assert jvm == out
    assert "I default 3.0\nI socket 3.0\nFI default 5.0\nFI socket 5.0\n" in out
    if sys.version_info >= (3, 15):
        assert "Decimal socket 11.125\nFraction default 12.125\n" in out


# test_socket GeneralModuleTests.test_pickle: pickling a socket is a TypeError at every protocol, with CPython's texts
# (copyreg's below protocol 2, object.__getstate__'s from 2). A subclass that defines __getstate__ pickles and copies
# normally from protocol 2. Unbound, unconnected sockets only.
PICKLE = '''
import copy, pickle, socket, _socket
class WithState(socket.socket):
    def __getstate__(self): return {"kept": 1}
for label, cls in (("_socket", _socket.socket), ("socket", socket.socket), ("WithState", WithState)):
    s = cls()
    try:
        for proto in range(pickle.HIGHEST_PROTOCOL + 1):
            try:
                pickle.dumps(s, proto)
                print(label, proto, "pickled")
            except Exception as e:
                print(label, proto, type(e).__name__, e)
        try:
            c = copy.copy(s)
            print(label, "copied", type(c).__name__, c.__dict__ if label == "WithState" else "")
        except Exception as e:
            print(label, "copy", type(e).__name__, e)
    finally:
        s.close()
'''


def test_pickle_is_type_error(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, PICKLE)
    assert "_socket 0 TypeError cannot pickle 'socket' object\n_socket 1 TypeError cannot pickle 'socket' object\n" in out
    assert "_socket 2 TypeError cannot pickle '_socket.socket' object\n" in out
    assert "socket 0 TypeError 'socket' object cannot be interpreted as an integer\n" in out
    assert "socket 2 TypeError cannot pickle 'socket' object\n" in out
    assert "WithState 1 TypeError 'WithState' object cannot be interpreted as an integer\nWithState 2 pickled\n" in out
    assert "WithState copied WithState {'kept': 1}\n" in out
    # _socket and socket fail at every protocol and on copy; WithState only at protocols 0 and 1
    assert out.count("TypeError") == 2 * (pickle_protocols() + 1) + 2, out


def pickle_protocols() -> int:
    """How many protocols range(pickle.HIGHEST_PROTOCOL + 1) tries: protocols are numbered from 0, hence the + 1."""
    import pickle
    return pickle.HIGHEST_PROTOCOL + 1


# C1 ticket 15: _socket.socket is an immutable type (set and delete refuse, with the module-qualified name); the Python
# subclass socket.socket stays mutable. No socket is created.
IMMUTABLE = '''
import _socket, socket
def attempt(label, fn):
    try:
        fn(); print(label, "ok")
    except Exception as e:
        print(label, type(e).__name__, e)
attempt("_socket set", lambda: setattr(_socket.socket, "foo", 1))
attempt("_socket del", lambda: delattr(_socket.socket, "close"))
attempt("socket set", lambda: setattr(socket.socket, "foo", 1))
print(socket.socket.foo, hasattr(_socket.socket, "foo"))
delattr(socket.socket, "foo")
print(hasattr(socket.socket, "foo"), callable(_socket.socket.close))
'''


def test_socket_type_immutable(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, IMMUTABLE)
    assert "_socket set TypeError cannot set 'foo' attribute of immutable type '_socket.socket'\n" in out
    assert "_socket del TypeError cannot set 'close' attribute of immutable type '_socket.socket'\n" in out
    assert "socket set ok\n1 False\nFalse True\n" in out


def test_blocking_mode_and_select(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, BLOCKING)
    assert out.splitlines()[:3] == ["settimeout 1.0 1.0 True False", "settimeout None None True True",
                                    "settimeout 0 0.0 False False"]
    assert "select timeout ([], [], []) True\nselect ready True True b'x'\nwritable True 0.05 False\n" in out
