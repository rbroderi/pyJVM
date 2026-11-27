# SPDX-License-Identifier: GPL-3.0-or-later
"""N3 ticket 14, part 2: socket timings (a)-(g). Run under CPython and pyJVM: perf14.py LANE [ITEM ...]

SAFETY (plan 2.3): 127.0.0.1 only, every bind uses port 0, every socket that can block has settimeout(<= 10),
everything is closed, servers run in daemon threads and are shut down and joined, nothing prints a port, no DNS (the
getaddrinfo item is numeric with AI_NUMERICHOST|AI_NUMERICSERV), signal.alarm bounds the whole script.
Each item does a warm-up of about a fifth of its size, then one timed run. Output: `LANE ITEM seconds [detail]`.
"""
import os
import sys
import time

if os.getuid() == 0:
    sys.exit("refusing to run as root")
import asyncio
import http.client
import http.server
import signal
import socket
import threading

signal.alarm(600)
LANE = sys.argv[1] if len(sys.argv) > 1 else "?"
ITEMS = sys.argv[2:]
LO = "127.0.0.1"


def now():
    return time.perf_counter()


def report(item, secs, detail=""):
    print("%s %s %.4f %s" % (LANE, item, secs, detail), flush=True)


def listener():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(10)
    s.bind((LO, 0))
    s.listen(16)
    return s


# (a) 20 000 one-byte round trips on a socketpair (one round trip = byte there, byte back; one thread)
def item_a(n=20000):
    a, b = socket.socketpair()
    try:
        a.settimeout(10)
        b.settimeout(10)

        def loop(k):
            for _ in range(k):
                a.send(b"x")
                if b.recv(1) != b"x":
                    raise SystemExit("a: bad byte")
                b.send(b"y")
                if a.recv(1) != b"y":
                    raise SystemExit("a: bad byte")
        loop(n // 5)
        t = now()
        loop(n)
        report("a_socketpair_rt20000", now() - t)
    finally:
        a.close()
        b.close()


# (b) 64 MiB through a loopback TCP connection in 64 KiB writes
def item_b(total=64 * 1024 * 1024, chunk=64 * 1024):
    def one(nbytes):
        nbytes = nbytes // chunk * chunk
        srv = listener()
        got = [0]
        err = []

        def reader():
            try:
                c, _ = srv.accept()
                try:
                    c.settimeout(10)
                    buf = bytearray(1 << 20)
                    while True:
                        r = c.recv_into(buf)
                        if r == 0:
                            break
                        got[0] += r
                finally:
                    c.close()
            except BaseException as e:   # reported by the main thread
                err.append(repr(e))
        th = threading.Thread(target=reader, daemon=True)
        th.start()
        cl = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            cl.settimeout(10)
            cl.connect(srv.getsockname())
            data = b"\xa5" * chunk
            t = now()
            for _ in range(nbytes // chunk):
                cl.sendall(data)
            cl.shutdown(socket.SHUT_WR)
            th.join(10)
            dt = now() - t
        finally:
            cl.close()
            srv.close()
        if th.is_alive() or err or got[0] != nbytes:
            raise SystemExit("b: failed %r %r %r" % (th.is_alive(), err, got[0]))
        return dt
    one(total // 5)
    report("b_tcp_64MiB", one(total))


# (c) 2 000 connect/accept/close on loopback (one thread: the backlog holds the connection)
def item_c(n=2000):
    srv = listener()
    try:
        addr = srv.getsockname()

        def loop(k):
            for _ in range(k):
                c = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                try:
                    c.settimeout(10)
                    c.connect(addr)
                    s, _ = srv.accept()
                    s.close()
                finally:
                    c.close()
        loop(n // 5)
        t = now()
        loop(n)
        report("c_connect_accept_2000", now() - t)
    finally:
        srv.close()


# (d) 5 000 numeric getaddrinfo (no DNS: numeric host and service, AI_NUMERICHOST)
def item_d(n=5000):
    flags = socket.AI_NUMERICHOST | socket.AI_NUMERICSERV

    def loop(k):
        for _ in range(k):
            r = socket.getaddrinfo(LO, "0", socket.AF_INET, socket.SOCK_STREAM, 0, flags)
            if not r:
                raise SystemExit("d: empty")
    import _socket

    def raw(k):   # the C-level function: no enum conversion of family/type/proto/flags
        for _ in range(k):
            r = _socket.getaddrinfo(LO, "0", socket.AF_INET, socket.SOCK_STREAM, 0, flags)
            if not r:
                raise SystemExit("d: empty")
    loop(n // 5)
    raw(n // 5)
    times = {"socket": [], "_socket": []}
    for _ in range(5):          # five consecutive loops of each, alternating
        t = now()
        loop(n)
        times["socket"].append(now() - t)
        t = now()
        raw(n)
        times["_socket"].append(now() - t)
    report("d_getaddrinfo_5000", times["socket"][0], "first loop of socket.getaddrinfo")
    report("d2_socket_getaddrinfo_loops", sorted(times["socket"])[2], " ".join("%.4f" % x for x in times["socket"]))
    report("d3__socket_getaddrinfo_loops", sorted(times["_socket"])[2], " ".join("%.4f" % x for x in times["_socket"]))


# (e) 2 000 asyncio stream echo round trips (64-byte message)
def item_e(n=2000):
    async def main():
        async def echo(reader, writer):
            try:
                while True:
                    d = await asyncio.wait_for(reader.read(64), 10)
                    if not d:
                        break
                    writer.write(d)
                    await asyncio.wait_for(writer.drain(), 10)
            except (ConnectionError, asyncio.TimeoutError):
                pass
            finally:
                writer.close()
        server = await asyncio.start_server(echo, LO, 0)
        port = server.sockets[0].getsockname()[1]
        reader, writer = await asyncio.wait_for(asyncio.open_connection(LO, port), 10)
        msg = b"m" * 64

        async def loop(k):
            for _ in range(k):
                writer.write(msg)
                await asyncio.wait_for(writer.drain(), 10)
                if await asyncio.wait_for(reader.readexactly(64), 10) != msg:
                    raise SystemExit("e: bad echo")
        async def loop_plain(k):   # same round trips, one wait_for around the whole loop instead of three per round trip
            async def body():
                for _ in range(k):
                    writer.write(msg)
                    await writer.drain()
                    if await reader.readexactly(64) != msg:
                        raise SystemExit("e: bad echo")
            await asyncio.wait_for(body(), 30)
        try:
            lp = asyncio.get_running_loop()
            sel = getattr(lp, "_selector", None)
            print("%s e_loop_class %s selector %s" % (LANE, type(lp).__name__, type(sel).__name__), flush=True)
            await loop(n // 5)
            dts, plain = [], []
            for _ in range(5):          # five consecutive loops: a drop points to warm-up, a flat line to the wait path
                t = now()
                await loop(n)
                dts.append(now() - t)
            for _ in range(5):
                t = now()
                await loop_plain(n)
                plain.append(now() - t)
            report("e2_asyncio_echo_plain_loops", sorted(plain)[2], " ".join("%.4f" % x for x in plain))
            dt = dts
        finally:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 10)
            except (ConnectionError, asyncio.TimeoutError):
                pass
            server.close()
            await asyncio.wait_for(server.wait_closed(), 10)
        return dt
    dts = asyncio.run(asyncio.wait_for(main(), 90))
    report("e_asyncio_echo_2000", dts[0], "first timed loop")
    report("e1_asyncio_echo_loops", sorted(dts)[2], " ".join("%.4f" % x for x in dts))


# (f) 200 http.client GETs on one connection against http.server (HTTP/1.1 keep-alive, 1 KiB body)
class _H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 10
    wbufsize = 65536   # headers and body leave in one send (otherwise Nagle plus delayed ACK adds ~40 ms per request)
    body = b"b" * 1024

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.body)))
        self.end_headers()
        self.wfile.write(self.body)

    def log_message(self, *args):
        pass


def item_f(n=200):
    srv = http.server.ThreadingHTTPServer((LO, 0), _H)
    srv.daemon_threads = True
    th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    th.start()
    conn = http.client.HTTPConnection(LO, srv.server_address[1], timeout=10)
    try:
        def loop(k):
            for _ in range(k):
                conn.request("GET", "/x")
                r = conn.getresponse()
                if r.status != 200 or len(r.read()) != 1024:
                    raise SystemExit("f: bad response")
        loop(n // 5)
        t = now()
        loop(n)
        report("f_http_get_200", now() - t)
    finally:
        conn.close()
        srv.shutdown()
        srv.server_close()
        th.join(10)


# (g) idle cost of a main-thread blocking recv with _signal imported: process CPU over 10 s of waiting.
# Waiver for plan 2.3 B1 (as the ticket 0 tool's section L): the socket is deliberately in blocking mode, because that is
# what is measured; a timer thread sends the byte after the wait and signal.alarm(600) bounds the script.
def cpu_ticks():
    with open("/proc/self/stat") as f:
        s = f.read()
    fields = s[s.rindex(")") + 2:].split()
    return int(fields[11]) + int(fields[12]), os.sysconf("SC_CLK_TCK")   # utime + stime of the whole process


def idle(label, timeout, wait=10.0, warm=3.0):
    a, b = socket.socketpair()
    try:
        b.settimeout(timeout)
        res = {}

        def feeder():
            time.sleep(warm)
            res["t0"] = (cpu_ticks()[0], now())
            time.sleep(wait)
            a.send(b"z")
        th = threading.Thread(target=feeder, daemon=True)
        th.start()
        if b.recv(1) != b"z":
            raise SystemExit("g: bad byte")
        th.join(10)
        c1, hz = cpu_ticks()
        t1 = now()
        c0, t0 = res["t0"]
        cpu = (c1 - c0) / hz
        report(label, cpu, "cpu_s over %.1f s wall = %.2f%% of one CPU; _signal imported: %s" % (t1 - t0, 100.0 * cpu / (t1 - t0), "_signal" in sys.modules))
    finally:
        a.close()
        b.close()


def item_g():
    import _signal  # noqa: F401  (CPython always has it; pyJVM must load its signal machinery)
    idle("g_idle_recv_blocking", None)


def item_g2():
    # same wait with settimeout(10): the recv ends by itself with TimeoutError after 10 s (nothing is ever sent)
    import _signal  # noqa: F401
    a, b = socket.socketpair()
    try:
        b.settimeout(10)
        c0, hz = cpu_ticks()
        t0 = now()
        try:
            b.recv(1)
            raise SystemExit("g2: unexpected data")
        except TimeoutError:
            pass
        c1, _ = cpu_ticks()
        dt = now() - t0
        report("g2_idle_recv_timeout10", (c1 - c0) / hz, "cpu_s over %.1f s wall = %.2f%% of one CPU" % (dt, 100.0 * (c1 - c0) / hz / dt))
    finally:
        a.close()
        b.close()


ALL = [("a", item_a), ("b", item_b), ("c", item_c), ("d", item_d), ("e", item_e), ("f", item_f), ("g", item_g), ("g2", item_g2)]
for name, fn in ALL:
    if not ITEMS or name in ITEMS:
        fn()
