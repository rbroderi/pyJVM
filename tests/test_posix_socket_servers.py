# SPDX-License-Identifier: GPL-3.0-or-later
"""socketserver, http.server, http.client, urllib, logging.handlers and ``socket.sendfile`` over the POSIX sockets (N3
ticket 11). Each test runs a script under pyJVM and under the reference CPython of the lane; the outputs must be equal, and
the key lines are also checked against fixed expectations.

(a) ThreadingHTTPServer on a temp directory: 50 keep-alive requests on one connection, 20 concurrent clients, a 5 MiB file
byte for byte; (b) ThreadingUnixStreamServer and UDPServer round trips; (c) ``makefile`` in text and binary modes,
``socket.sendfile`` of a 1 MiB file and ``os.sendfile`` (the call is counted, so the fast path is known to run);
(d) ``urllib.request`` against the local server through ``build_opener(ProxyHandler({}))``; (e) ``logging.handlers.SocketHandler``
and ``DatagramHandler`` to a loopback listener; (f) after server rounds the port binds again at once with
``allow_reuse_address`` and the descriptor count is back; plus ``os.sendfile`` itself against CPython (g).

SAFETY (n3_plan 2.3): servers bind 127.0.0.1 (or an AF_UNIX path in a directory the script made) with port 0 only, run in
daemon threads with poll_interval 0.05 and are shut down, ``server_close()``d and joined with a timeout; every client
socket and every server-side handler has a timeout of 10 s; every urllib call goes through an empty ProxyHandler; no name is
resolved (numeric host only). One deliberate exception to "port 0 only": test (f) binds again the port its own server held
a moment before, which is what (f) asks for. The log listener unpickles records that the same script produced on
loopback. Each subprocess has a timeout."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pyjvm315.cli import build_runtime
from pyjvm315.driver import compile_file
from pyjvm315.hostver import reference_stdlib, reference_version
from pyjvm315.selfhost import build_selfhosted

pytestmark = [
    pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the POSIX sockets are Linux-only"),
    pytest.mark.skipif(sys.platform.startswith("linux") and os.getuid() == 0, reason="never run as root (2.3 A7)"),
]


@pytest.fixture(scope="module")
def jvm_kit():
    with tempfile.TemporaryDirectory(prefix="pyjvm-posix-socket-servers-") as td:
        runtime = Path(td) / "runtime"
        build_runtime(runtime)
        yield runtime, build_selfhosted(Path(td) / "selfhosted")


def _run_pyjvm(kit, main: Path) -> subprocess.CompletedProcess[str]:
    """Compile ``main`` and run it under pyJVM (the pattern of test_posix_socket_io), with a timeout."""
    runtime, selfhosted = kit
    out = main.parent / "out"
    compile_file(main, out, "ConformanceMain")
    shutil.copytree(runtime / "pyjvm315", out / "pyjvm315", dirs_exist_ok=True)
    full = os.environ.copy()
    full["PYJVM_LANG_VERSION"] = "%d.%d" % reference_version(sys.executable)
    full["PYJVM_STDLIB"] = os.environ.get("PYJVM_STDLIB") or reference_stdlib(sys.executable)
    full.setdefault("PYTHONIOENCODING", "utf-8")
    cmd = ["java", "--enable-native-access=ALL-UNNAMED", "-Xss64m", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
           "-cp", str(out) + os.pathsep + str(selfhosted), "ConformanceMain"]
    return subprocess.run(cmd, cwd=main.parent, capture_output=True, encoding="utf-8", errors="replace", env=full,
                          timeout=420, stdin=subprocess.DEVNULL, start_new_session=True)


def _same_as_cpython(kit, tmp_path: Path, script: str) -> str:
    """Run ``script`` under the reference CPython and under pyJVM; both exit 0 and print the same. Returns the output."""
    main = tmp_path / "main.py"
    main.write_text(script, encoding="utf-8")
    ref = subprocess.run([sys.executable, str(main)], capture_output=True, encoding="utf-8", timeout=180,
                         stdin=subprocess.DEVNULL, cwd=tmp_path, start_new_session=True)
    assert ref.returncode == 0, ref.stderr
    proc = _run_pyjvm(kit, main)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == ref.stdout, proc.stderr[-3000:]
    # an exception swallowed inside a server thread or a logging handler is printed to stderr: none may be lost silently
    assert "Traceback" not in proc.stderr and "Logging error" not in proc.stderr, proc.stderr[-3000:]
    return ref.stdout


# Shared by every script: the server helpers and the HTTP handler over a temp directory.
PRE = r'''
import os, shutil, socket, socketserver, tempfile, threading, http.client, http.server

def serve(server):
    t = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    t.start()
    return t

def stop(server, t):
    server.shutdown()
    server.server_close()
    t.join(10)
    return not t.is_alive()

class Upper(socketserver.StreamRequestHandler):
    timeout = 10
    def handle(self):
        for line in self.rfile:
            self.wfile.write(line.upper())

class UdpEcho(socketserver.BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        sock.sendto(data[::-1], self.client_address)

TMP = tempfile.mkdtemp(prefix="pyjvm-t11-")
SMALL = b"hello over http\n"
MID = bytes(range(251)) * 1000
BIG = bytes(range(256)) * (5 * 4096)          # 5 MiB
for name, data in (("small.txt", SMALL), ("mid.bin", MID), ("big.bin", BIG)):
    with open(os.path.join(TMP, name), "wb") as f:
        f.write(data)

class H(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 10
    def __init__(self, *a, **k):
        super().__init__(*a, directory=TMP, **k)
    def log_message(self, *a):
        pass
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body[::-1])

def start_http():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.daemon_threads = True
    return srv, serve(srv)

def nfd():
    return len(os.listdir("/proc/self/fd"))
'''

HTTP_A = PRE + r'''
srv, t = start_http()
port = srv.server_address[1]
try:
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("GET", "/small.txt"); r = c.getresponse(); r.read()
    first = c.sock
    ok = 0; same = True
    for i in range(50):
        c.request("GET", "/small.txt"); r = c.getresponse(); body = r.read()
        ok += (r.status == 200 and body == SMALL)
        same = same and c.sock is first
    print("keep-alive", ok, same)
    c.request("GET", "/big.bin"); r = c.getresponse(); body = r.read()
    print("big", r.status, len(body), body == BIG, r.getheader("Content-Length"), same and c.sock is first)
    c.request("HEAD", "/small.txt"); r = c.getresponse()
    print("head", r.status, r.read(), r.getheader("Content-Length"))
    c.close()
    results = []; lock = threading.Lock()
    def client(i):
        try:
            cc = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            good = True
            for j in range(3):
                cc.request("GET", "/mid.bin"); r = cc.getresponse()
                good = good and r.status == 200 and r.read() == MID
            payload = bytes([i]) * 5000
            cc.request("POST", "/echo", body=payload, headers={"Content-Type": "application/octet-stream"})
            r = cc.getresponse()
            good = good and r.read() == payload[::-1]
            cc.close()
            res = good
        except Exception as e:
            res = repr(e)
        with lock:
            results.append(res)
    threads = [threading.Thread(target=client, args=(i,), daemon=True) for i in range(20)]
    for th in threads: th.start()
    for th in threads: th.join(10)
    print("concurrent", len(results), all(x is True for x in results), [x for x in results if x is not True])
finally:
    print("stopped", stop(srv, t))
    shutil.rmtree(TMP, ignore_errors=True)
'''

SERVERS_B = PRE + r'''
class UT(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
tmp2 = tempfile.mkdtemp(prefix="pyjvm-t11u-")
path = os.path.join(tmp2, "s")
xsrv = UT(path, Upper)
t = serve(xsrv)
try:
    results = []; lock = threading.Lock()
    def client(i):
        try:
            x = socket.socket(socket.AF_UNIX); x.settimeout(10)
            try:
                x.connect(path)
                x.sendall(b"".join(b"line %d.%d\n" % (i, j) for j in range(3)))
                x.shutdown(socket.SHUT_WR)
                data = b""
                while True:
                    chunk = x.recv(100)
                    if not chunk: break
                    data += chunk
            finally:
                x.close()
            res = data
        except Exception as e:
            res = repr(e)
        with lock:
            results.append(res)
    threads = [threading.Thread(target=client, args=(i,), daemon=True) for i in range(5)]
    for th in threads: th.start()
    for th in threads: th.join(10)
    print("unix", sorted(results))
    print("unix family", xsrv.address_family == socket.AF_UNIX, xsrv.server_address == path)
finally:
    print("unix stopped", stop(xsrv, t))
usrv = socketserver.UDPServer(("127.0.0.1", 0), UdpEcho)
t = serve(usrv)
try:
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.settimeout(10)
    try:
        got = []
        for i in range(5):
            u.sendto(b"datagram %d" % i, usrv.server_address)
            got.append(u.recvfrom(100)[0])
    finally:
        u.close()
    print("udp", got)
finally:
    print("udp stopped", stop(usrv, t))
tsrv = socketserver.ThreadingUDPServer(("127.0.0.1", 0), UdpEcho)
tsrv.daemon_threads = True
t = serve(tsrv)
try:
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.settimeout(10)
    try:
        u.sendto(b"threaded", tsrv.server_address)
        print("udp threaded", u.recvfrom(100)[0])
    finally:
        u.close()
finally:
    print("udp threaded stopped", stop(tsrv, t))
shutil.rmtree(tmp2, ignore_errors=True)
shutil.rmtree(TMP, ignore_errors=True)
'''

FILES_C = PRE + r'''
import hashlib
payload = bytes((i * 7) & 255 for i in range(256)) * 4096          # 1 MiB
pf = os.path.join(TMP, "payload.bin")
with open(pf, "wb") as f:
    f.write(payload)
spy = []
real = os.sendfile
def counting(*a, **k):
    spy.append(1)
    return real(*a, **k)
os.sendfile = counting
lst = socket.create_server(("127.0.0.1", 0))
lst.settimeout(10)
addr = lst.getsockname()
outcome = []
def server():
    try:
        conn, _ = lst.accept(); conn.settimeout(10)
        with conn, conn.makefile("rw", encoding="utf-8", newline="\n") as f:      # text echo
            for line in f:
                f.write(line.upper()); f.flush()
        conn, _ = lst.accept(); conn.settimeout(10)
        with conn, conn.makefile("rwb") as f:                                      # binary echo, reversed lines
            for line in f:
                f.write(line[-2::-1] + b"\n"); f.flush()
        conn, _ = lst.accept(); conn.settimeout(10)
        with conn:                                                                 # sink: digest of everything
            h = hashlib.sha256(); n = 0
            while True:
                chunk = conn.recv(1 << 16)
                if not chunk: break
                h.update(chunk); n += len(chunk)
            conn.sendall(("%d %s" % (n, h.hexdigest())).encode())
    except Exception as e:
        outcome.append(repr(e))
th = threading.Thread(target=server, daemon=True); th.start()
try:
    c = socket.create_connection(addr, timeout=10)
    with c, c.makefile("rw", encoding="utf-8", newline="\n") as f:
        f.write("héllo wörld\nzwei\n"); f.flush()
        print("text", ascii(f.readline()), ascii(f.readline()))
    c = socket.create_connection(addr, timeout=10)
    with c, c.makefile("rwb") as f:
        f.write(b"abc\nxyz\n"); f.flush()
        print("binary", f.readline(), f.readline())
    c = socket.create_connection(addr, timeout=10)
    with c:
        with open(pf, "rb") as f:
            n1 = c.sendfile(f)
            print("sendfile", n1, f.tell())
            n2 = c.sendfile(f, offset=100, count=1000)
            print("sendfile offset", n2)
            n3 = os.sendfile(c.fileno(), f.fileno(), 5, 11)
            print("os.sendfile", n3)
        c.shutdown(socket.SHUT_WR)
        reply = c.recv(200).decode()
    expect = payload + payload[100:1100] + payload[5:16]
    print("digest", reply == "%d %s" % (len(expect), hashlib.sha256(expect).hexdigest()))
    print("fast path used", len(spy) > 0)
finally:
    th.join(10)
    lst.close()
    print("server thread done", not th.is_alive(), outcome)
    shutil.rmtree(TMP, ignore_errors=True)
'''

URLLIB_D = PRE + r'''
import urllib.request, urllib.error
srv, t = start_http()
base = "http://127.0.0.1:%d" % srv.server_address[1]
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
print("proxies", urllib.request.ProxyHandler({}).proxies)
try:
    with op.open(base + "/small.txt", timeout=10) as r:
        print("get", r.status, r.reason, r.read(), r.headers.get_content_type(), r.geturl() == base + "/small.txt", r.getcode())
    try:
        op.open(base + "/missing", timeout=10)
    except urllib.error.HTTPError as e:
        print("404", e.code, e.reason, e.headers.get_content_type())
        e.close()
    req = urllib.request.Request(base + "/echo", data=b"abcdef", method="POST", headers={"Content-Type": "application/octet-stream"})
    with op.open(req, timeout=10) as r:
        print("post", r.status, r.read())
    with op.open(base + "/big.bin", timeout=10) as r:
        body = r.read()
        print("big", len(body), body == BIG)
    with op.open(base + "/", timeout=10) as r:
        print("listing", r.status, b"small.txt" in r.read())
    port = srv.server_address[1]
finally:
    print("stopped", stop(srv, t))
    shutil.rmtree(TMP, ignore_errors=True)
try:
    op.open(base + "/small.txt", timeout=10)
except urllib.error.URLError as e:
    print("refused", type(e.reason).__name__)
'''

LOGGING_E = PRE + r'''
import logging, logging.handlers, pickle, struct, time
got = []; lock = threading.Lock()
def record(data):
    rec = logging.makeLogRecord(pickle.loads(data))
    with lock:
        got.append((rec.levelname, rec.getMessage(), rec.exc_text is not None))
import sys, traceback
def loud(what):
    # swallowed exceptions must be visible: _same_as_cpython fails on "Logging error" in stderr
    print("Logging error", what, traceback.format_exc(), file=sys.stderr, flush=True)
class LoudSocketHandler(logging.handlers.SocketHandler):
    def closeOnError(self):
        loud("closeOnError")
        super().closeOnError()
    def handleError(self, record):
        loud("handleError")
        super().handleError(record)
class TcpLog(socketserver.StreamRequestHandler):
    timeout = 10
    def handle(self):
        try:
            while True:
                hdr = self.rfile.read(4)
                if len(hdr) < 4: break
                record(self.rfile.read(struct.unpack(">L", hdr)[0]))
        except BaseException:
            loud("TcpLog.handle")
            raise
class UdpLog(socketserver.BaseRequestHandler):
    def handle(self):
        record(self.request[0][4:])
def wait_for(n):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        with lock:
            if len(got) >= n: return True
        time.sleep(0.02)
    return False
def emit(handler, name):
    lg = logging.getLogger(name); lg.propagate = False; lg.setLevel(logging.DEBUG)
    lg.addHandler(handler)
    try:
        lg.info("one %s", "x"); lg.warning("two")
        try:
            1 / 0
        except ZeroDivisionError:
            lg.exception("three")
    finally:
        lg.removeHandler(handler); handler.close()
# Warm up the exception formatting before any connection exists. Cause of the one "lost" third record seen in a full
# run (strace was not available; probe traces with the sends timed): the first lg.exception() in a fresh pyJVM loads
# traceback, linecache and friends, which took 21 s under heavy CPU load, longer than the server handler's 10 s idle
# timeout, so the server had closed the connection when the third record was sent. Nothing was lost by the runtime.
try:
    1 / 0
except ZeroDivisionError:
    logging.Formatter().formatException(sys.exc_info())
tsrv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), TcpLog)
tsrv.daemon_threads = True
t = serve(tsrv)
try:
    emit(LoudSocketHandler("127.0.0.1", tsrv.server_address[1]), "t11tcp")
    print("tcp arrived", wait_for(3), got)
finally:
    print("tcp stopped", stop(tsrv, t))
got.clear()
usrv = socketserver.UDPServer(("127.0.0.1", 0), UdpLog)
t = serve(usrv)
try:
    emit(logging.handlers.DatagramHandler("127.0.0.1", usrv.server_address[1]), "t11udp")
    print("udp arrived", wait_for(3), sorted(got))
finally:
    print("udp stopped", stop(usrv, t))
shutil.rmtree(TMP, ignore_errors=True)
'''

REBIND_F = PRE + r'''
class R(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
def talk(addr, n):
    bad = 0
    for i in range(n):
        c = socket.create_connection(addr, timeout=10)
        try:
            c.sendall(b"ping %d\n" % i); c.shutdown(socket.SHUT_WR)
            data = b""
            while True:
                chunk = c.recv(100)
                if not chunk: break
                data += chunk
            bad += data != b"PING %d\n" % i
        finally:
            c.close()
    return bad
def tcp_round(port):
    s = R(("127.0.0.1", port), Upper)
    t = serve(s)
    try:
        bad = talk(s.server_address, 10)
    finally:
        ok = stop(s, t)
    return s.server_address[1], bad, ok
def http_round(port):
    class HS(http.server.ThreadingHTTPServer):
        daemon_threads = True
    s = HS(("127.0.0.1", port), H)
    t = serve(s)
    try:
        c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
        for i in range(5):
            c.request("GET", "/small.txt"); r = c.getresponse(); assert r.read() == SMALL
        c.close()
    finally:
        ok = stop(s, t)
    return s.server_address[1], ok
def unix_round():
    d = tempfile.mkdtemp(prefix="pyjvm-t11r-")
    try:
        p = os.path.join(d, "s")
        class U(socketserver.ThreadingUnixStreamServer):
            daemon_threads = True
        s = U(p, Upper)
        t = serve(s)
        try:
            for i in range(5):
                x = socket.socket(socket.AF_UNIX); x.settimeout(10)
                try:
                    x.connect(p); x.sendall(b"u\n"); x.shutdown(socket.SHUT_WR)
                    assert x.recv(10) == b"U\n"
                finally:
                    x.close()
        finally:
            ok = stop(s, t)
        return ok
    finally:
        shutil.rmtree(d, ignore_errors=True)
try:
    tcp_round(0); http_round(0); unix_round()                  # warm up: classes, threads, caches
    base = nfd()
    port, bad, ok = tcp_round(0)
    print("tcp round", bad, ok)
    after_tcp = nfd()
    try:
        port2, bad2, ok2 = tcp_round(port)                       # the port the first server held a moment ago
        print("tcp rebind", port2 == port, bad2, ok2)
    except OSError as e:
        print("tcp rebind failed", type(e).__name__)
    hport, hok = http_round(0)
    print("http round", hok)
    try:
        hport2, hok2 = http_round(hport)
        print("http rebind", hport2 == hport, hok2)
    except OSError as e:
        print("http rebind failed", type(e).__name__)
    print("unix round", unix_round())
    end = nfd()
    print("descriptors back", abs(after_tcp - base) <= 3, abs(end - base) <= 3)
finally:
    shutil.rmtree(TMP, ignore_errors=True)
'''

# (g) os.sendfile against CPython: argument forms, errors, offset=None, count 0, end of file. Own temp files, a socketpair
# and pipes only; descriptors 0-2 are never used.
SENDFILE_G = r'''
import os, sys, socket, tempfile, shutil
tmp = tempfile.mkdtemp(prefix="pyjvm-t11sf-")
src = r_ = w_ = bigfd = None
try:
    p = os.path.join(tmp, "src")
    with open(p, "wb") as f:
        f.write(b"0123456789" * 10)
    src = os.open(p, os.O_RDONLY)
    a, b = socket.socketpair()
    a.settimeout(5); b.settimeout(5)
    o = a.fileno()
    def drain():
        b.setblocking(False)
        out = b""
        try:
            while True:
                c = b.recv(4096)
                if not c: break
                out += c
        except BlockingIOError:
            pass
        b.settimeout(5)
        return out
    def t(label, fn):
        try:
            r = fn()
            print(label, "->", repr(r), drain())
        except BaseException as e:
            print(label, "!!", type(e).__name__, e.args)
            drain()
    class I:
        def __index__(self): return 2
    print(hasattr(os, "sendfile"))
    t("basic", lambda: os.sendfile(o, src, 0, 10))
    t("offset 5 count 3", lambda: os.sendfile(o, src, 5, 3))
    print("pos", os.lseek(src, 0, os.SEEK_CUR))
    t("None 4", lambda: os.sendfile(o, src, None, 4))
    print("pos", os.lseek(src, 0, os.SEEK_CUR))
    t("None 4 again", lambda: os.sendfile(o, src, None, 4))
    t("count 0", lambda: os.sendfile(o, src, 0, 0))
    t("None count 0", lambda: os.sendfile(o, src, None, 0))
    t("eof", lambda: os.sendfile(o, src, 100, 10))
    t("past eof", lambda: os.sendfile(o, src, 500, 10))
    t("count over", lambda: os.sendfile(o, src, 95, 1000))
    t("count -1", lambda: os.sendfile(o, src, 0, -1))
    t("offset -1", lambda: os.sendfile(o, src, -1, 5))
    t("offset 2**63", lambda: os.sendfile(o, src, 2**63, 5))
    t("offset below long", lambda: os.sendfile(o, src, -2**63 - 1, 1))
    t("offset 2**62", lambda: os.sendfile(o, src, 2**62, 5))
    t("count 2**63", lambda: os.sendfile(o, src, 0, 2**63))
    t("count 2**62", lambda: os.sendfile(o, src, 0, 2**62))
    t("float offset", lambda: os.sendfile(o, src, 0.0, 5))
    t("str offset", lambda: os.sendfile(o, src, "0", 5))
    t("float count", lambda: os.sendfile(o, src, 0, 5.0))
    t("None count", lambda: os.sendfile(o, src, 0, None))
    t("str out_fd", lambda: os.sendfile("x", src, 0, 5))
    t("object out_fd", lambda: os.sendfile(a, src, 0, 5))
    t("out_fd None", lambda: os.sendfile(None, src, 0, 1))
    t("in_fd -1", lambda: os.sendfile(o, -1, 0, 5))
    t("out_fd -1", lambda: os.sendfile(-1, src, 0, 5))
    t("out_fd 2**40", lambda: os.sendfile(2**40, src, 0, 5))
    t("in_fd 2**40", lambda: os.sendfile(o, 2**40, 0, 5))
    t("keywords", lambda: os.sendfile(out_fd=o, in_fd=src, offset=0, count=3))
    t("all keywords reordered", lambda: os.sendfile(count=2, offset=1, in_fd=src, out_fd=o))
    t("mixed", lambda: os.sendfile(o, src, offset=2, count=3))
    t("offset None kw", lambda: os.sendfile(o, src, offset=None, count=2))
    t("unknown kw", lambda: os.sendfile(o, src, 0, foo=1))
    t("unknown kw short", lambda: os.sendfile(o, src, foo=1))
    t("dup", lambda: os.sendfile(o, src, 0, 3, count=1))
    t("no args", lambda: os.sendfile())
    t("1 arg", lambda: os.sendfile(o))
    t("3 args", lambda: os.sendfile(o, src, 0))
    t("5 args", lambda: os.sendfile(o, src, 0, 1, 2))
    t("missing offset kw", lambda: os.sendfile(o, src, count=2))
    t("flags kw", lambda: os.sendfile(o, src, 0, 1, flags=0))
    t("bool offset", lambda: os.sendfile(o, src, True, 3))
    t("index offset", lambda: os.sendfile(o, src, I(), 3))
    t("index count", lambda: os.sendfile(o, src, 0, I()))
    r_, w_ = os.pipe()
    t("in pipe", lambda: os.sendfile(o, r_, 0, 5))
    t("in pipe None", lambda: os.sendfile(o, r_, None, 5))
    t("out pipe", lambda: os.sendfile(w_, src, 0, 5))
    print(os.read(r_, 100))
    t("out read-only", lambda: os.sendfile(src, src, 0, 5))
    t("in write-only", lambda: os.sendfile(o, w_, 0, 5))
    d = os.open(tmp, os.O_RDONLY)
    t("in dir", lambda: os.sendfile(o, d, 0, 1))
    os.close(d)
    dst = os.open(os.path.join(tmp, "dst"), os.O_WRONLY | os.O_CREAT)
    t("out file", lambda: os.sendfile(dst, src, 0, 5))
    os.close(dst)
    print(open(os.path.join(tmp, "dst"), "rb").read())
    c, d2 = socket.socketpair(); d2.close()
    t("closed peer 1", lambda: os.sendfile(c.fileno(), src, 0, 5))
    t("closed peer 2", lambda: os.sendfile(c.fileno(), src, 0, 5))
    c.close()
    e, f2 = socket.socketpair()
    e.setblocking(False)
    big = os.path.join(tmp, "big")
    with open(big, "wb") as f:
        f.write(b"x" * (4 << 20))
    bigfd = os.open(big, os.O_RDONLY)
    tot = 0
    try:
        while tot < (64 << 20):
            tot += os.sendfile(e.fileno(), bigfd, 0, 1 << 20)
        print("full socket: no error")
    except BlockingIOError as ex:
        print("full socket", ex.args, tot > 0)
    e.settimeout(0.3)
    try:
        while tot < (256 << 20):
            tot += os.sendfile(e.fileno(), bigfd, 0, 1 << 20)
        print("timeout socket: no error")
    except BlockingIOError as ex:
        print("timeout socket full", ex.args)
    e.close(); f2.close(); a.close(); b.close()
    # shutil.copyfile (fast path) of a 3 MiB file
    cp = os.path.join(tmp, "cp")
    shutil.copyfile(big, cp)
    print("copyfile", open(cp, "rb").read() == open(big, "rb").read())
finally:
    for fd in (src, r_, w_, bigfd):          # only descriptors this script opened itself
        if fd is not None:
            try: os.close(fd)
            except OSError: pass
    shutil.rmtree(tmp, ignore_errors=True)
'''

# (h) generator, coroutine and async generator methods fetched as attributes (email.feedparser stores gen.__next__, and so
# http.client.parse_headers needed it). Known gaps left out on purpose: type(m).__name__ of dunder methods
# (method-wrapper), type(g).__next__ and the other type-level forms, a second StopIteration after exhaustion, and the
# argument-count error texts.
GENATTR_H = r'''
def t(label, fn):
    try:
        print(label, "->", repr(fn()))
    except BaseException as e:
        print(label, "!!", type(e).__name__)

def gen():
    x = yield 1
    try:
        y = yield x
    except KeyError:
        y = "caught"
    yield y
    return 5

g = gen()
m = g.__next__
print("next attr", callable(m), m())
s = g.send
print("send attr", callable(s), s(7))
th = g.throw
print("throw attr", callable(th), th(KeyError))
it = g.__iter__
print("iter attr", callable(it), it() is g)
c = g.close
print("close attr", callable(c))
t("close call", c)
t("next after close", m)
g2 = gen()
m2 = g2.__next__
t("stored 1", m2); t("stored 2", m2); t("stored 3", m2)
t("stored 4", m2)
t("hasattr", lambda: (hasattr(gen(), "send"), hasattr(gen(), "__next__"), hasattr(gen(), "nonesuch")))
t("next on gen", lambda: next(gen()))
t("iter methods", lambda: [callable(getattr(gen(), n)) for n in ("__iter__", "__next__", "send", "throw", "close")])
t("bound to same gen", lambda: (lambda gg: (gg.__next__(), gg.send(None) is None or True))(gen()))

async def co():
    return 1
c1 = co()
for n in ("send", "throw", "close", "__await__"):
    t("coroutine " + n, lambda n=n: callable(getattr(c1, n)))
t("coroutine send", lambda: c1.send(None))
c1.close()

async def ag():
    yield 1
a1 = ag()
for n in ("__aiter__", "__anext__", "asend", "athrow", "aclose"):
    t("asyncgen " + n, lambda n=n: callable(getattr(a1, n)))
t("asyncgen aiter is self", lambda: a1.__aiter__() is a1)

class P:
    def __init__(self):
        self.parse = self.parsegen().__next__
        self.parse()
    def parsegen(self):
        while True:
            x = yield
            print("got", x)
p = P()
t("feedparser style", lambda: p.parse())

import email.parser
msg = email.parser.Parser().parsestr("Subject: hi\nX-A: 1\n\nbody\nline2\n")
print("email", msg["Subject"], msg["X-A"], repr(msg.get_payload()))
import http.client, io
class FakeSock:
    def __init__(self, data): self.data = data
    def makefile(self, mode, bufsize=None): return io.BytesIO(self.data)
    def close(self): pass
    def sendall(self, d): pass
r = http.client.HTTPResponse(FakeSock(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nX-T: v\r\n\r\nhi"))
r.begin()
print("response", r.status, r.getheader("X-T"), r.read())
'''

# (i) text mode read/write interplay on a socket. A socket makefile("rw") has no snapshot, so a write keeps the decoded
# read-ahead (the second and third line). The regular-file half (a snapshot exists, so a write discards it) lives in the
# conformance case io_text_rw. CPython decides each case.
TEXTRW_I = r'''
import os, socket, tempfile, shutil
tmp = tempfile.mkdtemp(prefix="pyjvm-t11rw-")
try:
    a, b = socket.socketpair(); a.settimeout(3); b.settimeout(3)
    b.sendall(b"ab\ncd\nef\n")
    f = a.makefile("rw", encoding="utf-8", newline="\n")
    out = []
    try:
        for line in f:
            out.append(line)
            f.write(line.upper()); f.flush()
            if len(out) == 3: break
    except Exception as e:
        out.append("EXC " + type(e).__name__)
    print("socket rw iteration", out)
    b.settimeout(0.3)
    try: print("echoed", b.recv(100))
    except Exception as e: print("recv", type(e).__name__)
    b.settimeout(3)
    g = a.makefile("rw", encoding="utf-8", newline="\n")
    b.sendall(b"12\n34\n")
    print("readline", repr(g.readline()))
    g.write("x"); g.flush()
    print("readline after write", repr(g.readline()))
    g.close(); f.close()
    # a UTF-8 sequence split across two reads with a write in between: the write resets the decoder, so the pending
    # first byte is lost and the continuation byte that arrives later is invalid
    h = a.makefile("rw", encoding="utf-8", newline="\n")
    b.sendall(b"ab\xc3")
    print("split read", repr(h.read(1)))
    h.write("w"); h.flush()
    b.sendall(b"\xa9\n")
    try:
        print("split readline", repr(h.readline()))
    except Exception as e:
        print("split readline", type(e).__name__)
    h.close(); a.close(); b.close()
finally:
    shutil.rmtree(tmp, ignore_errors=True)
'''


def test_a_http_server_keep_alive_concurrent_big_file(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, HTTP_A)
    assert "keep-alive 50 True\n" in out
    assert "big 200 5242880 True 5242880 True\n" in out
    assert "concurrent 20 True []\n" in out
    assert out.endswith("stopped True\n")


def test_b_unix_stream_and_udp_servers(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, SERVERS_B)
    assert "unix family True True\n" in out
    assert "udp [b'0 margatad', b'1 margatad', b'2 margatad', b'3 margatad', b'4 margatad']\n" in out
    assert "udp threaded b'dedaerht'\n" in out
    assert out.count("stopped True\n") == 3


def test_c_makefile_and_sendfile(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, FILES_C)
    assert "text 'H\\xc9LLO W\\xd6RLD\\n' 'ZWEI\\n'\n" in out
    assert "binary b'cba\\n' b'zyx\\n'\n" in out
    assert "sendfile 1048576 1048576\n" in out
    assert "digest True\n" in out
    assert "fast path used True\n" in out
    assert out.endswith("server thread done True []\n")


def test_d_urllib_through_empty_proxy_handler(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, URLLIB_D)
    assert "get 200 OK b'hello over http\\n' text/plain True 200\n" in out
    assert "404 404 File not found text/html\n" in out
    assert "post 200 b'fedcba'\n" in out
    assert "big 5242880 True\n" in out
    assert out.endswith("refused ConnectionRefusedError\n")


def test_e_logging_socket_and_datagram_handlers(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, LOGGING_E)
    assert "tcp arrived True [('INFO', 'one x', False), ('WARNING', 'two', False), ('ERROR', 'three', True)]\n" in out
    assert "udp arrived True [('ERROR', 'three', True), ('INFO', 'one x', False), ('WARNING', 'two', False)]\n" in out


def test_f_port_rebinds_and_descriptors_return(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, REBIND_F)
    assert "tcp rebind True 0 True\n" in out
    assert "http rebind True True\n" in out
    assert out.endswith("descriptors back True True\n")


def test_g_os_sendfile_matches_cpython(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, SENDFILE_G)
    assert out.startswith("True\nbasic -> 10 b'0123456789'\n")
    assert "None 4 -> 4 b'0123'\n" in out
    assert "count 0 -> 0 b''\n" in out
    assert out.endswith("copyfile True\n")


def test_h_generator_methods_as_attributes(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, GENATTR_H)
    assert "next attr True 1\n" in out
    assert "feedparser style -> None\n" in out
    assert "email hi 1 'body\\nline2\\n'\n" in out
    assert "response 200 v b'hi'\n" in out


def test_i_text_read_write_interplay(jvm_kit, tmp_path):
    out = _same_as_cpython(jvm_kit, tmp_path, TEXTRW_I)
    assert "socket rw iteration ['ab\\n', 'cd\\n', 'ef\\n']\n" in out
    assert "echoed b'AB\\nCD\\nEF\\n'\n" in out
    assert "readline after write '34\\n'\n" in out
    assert "split read 'a'\n" in out
    assert "split readline UnicodeDecodeError\n" in out
