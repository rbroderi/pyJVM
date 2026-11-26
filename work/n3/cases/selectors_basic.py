# SPDX-License-Identifier: GPL-3.0-or-later
import os

# selectors over kernel sockets and pipes on POSIX. POSIX only. SAFETY: AF_UNIX pairs and loopback only, every select
# call has a timeout, everything is closed.
print(os.name)

if os.name == "posix":
    import selectors
    import socket
    import time

    print(selectors.DefaultSelector.__name__, sorted(n for n in dir(selectors) if n.endswith("Selector") and not n.startswith("_")))

    def run(cls):
        sel = cls()
        a, b = socket.socketpair()
        a.setblocking(False)
        b.setblocking(False)
        k = sel.register(a, selectors.EVENT_READ, "ra")
        print(cls.__name__, type(k).__name__, k.fileobj is a, k.fd == a.fileno(), k.events, k.data)
        sel.register(b, selectors.EVENT_READ | selectors.EVENT_WRITE, "rwb")
        print(sorted((key.data, ev) for key, ev in sel.select(0)))
        b.send(b"x")
        print(sorted((key.data, ev) for key, ev in sel.select(5)))
        print(a.recv(10))
        sel.modify(b, selectors.EVENT_READ, "rb")
        t0 = time.monotonic()
        print(sel.select(0.05), 0.04 <= time.monotonic() - t0 < 5)
        a.send(b"y")
        print([(key.data, ev) for key, ev in sel.select(5)], sel.get_key(b).data, len(sel.get_map()))
        try:
            sel.register(a, selectors.EVENT_READ)
        except KeyError as e:
            print("KeyError", "already registered" in str(e))
        try:
            sel.register(a.fileno() + 1000, 0)
        except ValueError as e:
            print("ValueError", str(e)[:30])
        sel.unregister(a)
        try:
            sel.unregister(a)
        except KeyError:
            print("KeyError unregister")
        # peer close is reported as readable (EOF)
        a.close()
        print([(key.data, ev) for key, ev in sel.select(5)], b.recv(10), b.recv(10))
        sel.unregister(b)
        b.close()
        # a listening socket becomes readable when a connection is pending; a pipe works too
        srv = socket.create_server(("127.0.0.1", 0))
        srv.setblocking(False)
        sel.register(srv, selectors.EVENT_READ, "srv")
        r, w = os.pipe()
        sel.register(r, selectors.EVENT_READ, "pipe")
        print(sel.select(0))
        c = socket.create_connection(srv.getsockname(), timeout=10)
        os.write(w, b"p")
        got = set()
        deadline = time.monotonic() + 10
        while got != {"srv", "pipe"} and time.monotonic() < deadline:
            got |= {key.data for key, ev in sel.select(1)}
        print(sorted(got))
        conn, _ = srv.accept()
        for x in (c, conn):
            x.close()
        sel.unregister(srv)
        sel.unregister(r)
        srv.close()
        os.close(r)
        os.close(w)
        print(len(sel.get_map()))
        sel.close()
        try:
            sel.select(0)
        except (ValueError, OSError) as e:
            print("closed selector", type(e).__name__)
        else:
            print("closed selector: no error")

    for cls in (selectors.EpollSelector, selectors.PollSelector, selectors.SelectSelector):
        run(cls)
    with selectors.DefaultSelector() as sel:
        print(sel.fileno() > 2 if hasattr(sel, "fileno") else None, os.get_inheritable(sel.fileno()))
    print("done")
