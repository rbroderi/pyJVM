# SPDX-License-Identifier: GPL-3.0-or-later
import os

# socketserver, http.server and http.client over kernel sockets on POSIX loopback. POSIX only.
# SAFETY: 127.0.0.1 and AF_UNIX only, ephemeral ports, a timeout on every client socket, servers run in daemon threads
# and are shut down and joined with a timeout; no proxy is consulted (http.client only, no urllib); the HTTP server
# serves a temporary directory this script created.
# Departures from the committed draft (ticket 11; plan 2.3 B1: a socket that can block gets a timeout):
#   1. Upper and Quiet (the request handlers of the TCP, UNIX and HTTP servers) gain `timeout = 10`: without it the
#      accepted server-side sockets, which read from the peer, had no timeout. The printed output is unchanged.
# Checked and found intact: the backslashes in the byte strings (the output matches the reference runs), every server
# binds 127.0.0.1 (or an AF_UNIX path in its own temp directory) with port 0, no literal port, no wildcard host, no urllib.
#   2. Run as root (plan 2.3 A7) the case prints only the platform name and does nothing else, as the pytest skips.
print(os.name)

if os.name == "posix" and os.geteuid() != 0:
    import http.client
    import http.server
    import socket
    import socketserver
    import tempfile
    import threading

    class Upper(socketserver.StreamRequestHandler):
        timeout = 10

        def handle(self):
            for line in self.rfile:
                self.wfile.write(line.upper())

    class UdpEcho(socketserver.BaseRequestHandler):
        def handle(self):
            data, sock = self.request
            sock.sendto(data[::-1], self.client_address)

    def serve(server):
        t = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        t.start()
        return t

    def stop(server, t):
        server.shutdown()
        server.server_close()
        t.join(10)
        print("stopped", not t.is_alive())

    # TCP, one thread per connection
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Upper)
    srv.daemon_threads = True
    t = serve(srv)
    print(type(srv.socket).__name__, srv.server_address[0], srv.address_family == socket.AF_INET, srv.socket_type == socket.SOCK_STREAM)
    for i in range(3):
        with socket.create_connection(srv.server_address, timeout=10) as c:
            c.sendall(b"request %d\nsecond\n" % i)
            c.shutdown(socket.SHUT_WR)
            data = b""
            while True:
                chunk = c.recv(100)
                if not chunk:
                    break
                data += chunk
            print(data)
    stop(srv, t)

    # UDP
    usrv = socketserver.UDPServer(("127.0.0.1", 0), UdpEcho)
    t = serve(usrv)
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    u.settimeout(10)
    u.sendto(b"datagram", usrv.server_address)
    print(u.recvfrom(100)[0])
    u.close()
    stop(usrv, t)

    # AF_UNIX stream server
    tmp = tempfile.mkdtemp(prefix="pyjvm-ss")
    path = os.path.join(tmp, "sock")
    xsrv = socketserver.UnixStreamServer(path, Upper)
    t = serve(xsrv)
    x = socket.socket(socket.AF_UNIX)
    x.settimeout(10)
    x.connect(path)
    x.sendall(b"over unix\n")
    x.shutdown(socket.SHUT_WR)
    print(x.recv(100))
    x.close()
    stop(xsrv, t)
    print(sorted(n for n in dir(socketserver) if n.endswith("Server") and not n.startswith("Forking")))  # no os.fork under pyJVM

    # http.server + http.client
    with open(os.path.join(tmp, "hello.txt"), "wb") as f:
        f.write(b"hello over http\n")

    class Quiet(http.server.SimpleHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 10

        def __init__(self, *a, **k):
            super().__init__(*a, directory=tmp, **k)

        def log_message(self, *a):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body[::-1])

    hsrv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
    hsrv.daemon_threads = True
    t = serve(hsrv)
    conn = http.client.HTTPConnection("127.0.0.1", hsrv.server_address[1], timeout=10)
    conn.request("GET", "/hello.txt")
    r = conn.getresponse()
    print(r.status, r.reason, r.version, r.getheader("Content-Type"), r.getheader("Content-Length"), r.read())
    conn.request("GET", "/missing.txt")
    r = conn.getresponse()
    print(r.status, r.reason, len(r.read()) > 0)
    conn.request("POST", "/x", body=b"0123456789" * 1000, headers={"Content-Type": "application/octet-stream"})
    r = conn.getresponse()
    body = r.read()
    print(r.status, len(body), body[:10])
    conn.request("HEAD", "/hello.txt")
    r = conn.getresponse()
    print(r.status, r.read(), r.getheader("Content-Length"))
    conn.request("GET", "/")
    r = conn.getresponse()
    print(r.status, b"hello.txt" in r.read())
    conn.close()
    stop(hsrv, t)
    refused = http.client.HTTPConnection("127.0.0.1", hsrv.server_address[1], timeout=10)
    try:
        refused.request("GET", "/")
    except OSError as e:
        print(type(e).__name__)
    refused.close()
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    print("done")
