# SPDX-License-Identifier: GPL-3.0-or-later
import os

# asyncio on the selector event loop over kernel sockets (POSIX): TCP and AF_UNIX streams, datagram endpoints,
# loop.sock_* calls, add_reader, signal handlers through the wakeup socketpair, a subprocess. POSIX only (the Windows
# runtime has no getaddrinfo yet, so start_server does not work there).
# SAFETY: loopback and AF_UNIX only, ephemeral ports, asyncio.wait_for / asyncio.timeout around every await that waits
# for the peer, the whole run under asyncio.wait_for(60); the only signal is SIGUSR1 to the process itself with a
# handler installed first; the child is `sh -c` with a timeout.
# Departures from the N3 draft (work/n3/cases/asyncio_tcp_echo.py), and only these (2.3 B2, C): the awaits that wait for
# the peer and were not bounded (writer.drain, writer.wait_closed, loop.sock_sendall) are inside asyncio.wait_for(T);
# the child is killed and reaped if communicate fails or times out. The output is unchanged. (No backslash was lost.)
# The lead approved these departures in the ticket 10 review.
print(os.name)

if os.name == "posix":
    import asyncio
    import signal
    import socket
    import tempfile

    T = 20

    async def handle(reader, writer):
        try:
            while True:
                line = await asyncio.wait_for(reader.readline(), T)
                if not line:
                    break
                writer.write(line.upper())
                await asyncio.wait_for(writer.drain(), T)
        finally:
            writer.close()
            await asyncio.wait_for(writer.wait_closed(), T)

    async def tcp():
        server = await asyncio.start_server(handle, "127.0.0.1", 0, limit=1 << 20)
        port = server.sockets[0].getsockname()[1]
        print("server", len(server.sockets), server.sockets[0].family == socket.AF_INET, 1024 <= port <= 65535, server.is_serving())
        async with server:
            reader, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port, limit=1 << 20), T)
            sock = writer.get_extra_info("socket")
            print(type(writer.transport).__name__, writer.get_extra_info("peername") == ("127.0.0.1", port), sock.gettimeout(), sock.family == socket.AF_INET)
            for msg in (b"hello\n", b"x" * 100000 + b"\n", b"bye\n"):
                writer.write(msg)
                await asyncio.wait_for(writer.drain(), T)
                got = await asyncio.wait_for(reader.readline(), T)
                print(len(got), got[:10])
            writer.close()
            await asyncio.wait_for(writer.wait_closed(), T)

            async def client(i):
                r, w = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), T)
                w.write(b"client %d\n" % i)
                await asyncio.wait_for(w.drain(), T)
                line = await asyncio.wait_for(r.readline(), T)
                w.close()
                await asyncio.wait_for(w.wait_closed(), T)
                return line

            print(await asyncio.gather(*(client(i) for i in range(8))))
        print("closed", server.is_serving())
        try:
            await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), T)
        except OSError as e:
            print("refused", type(e).__name__)

    async def unix():
        tmp = tempfile.mkdtemp(prefix="pyjvm-aio")
        path = os.path.join(tmp, "s")
        server = await asyncio.start_unix_server(handle, path)
        async with server:
            reader, writer = await asyncio.wait_for(asyncio.open_unix_connection(path), T)
            writer.write(b"unix\n")
            await asyncio.wait_for(writer.drain(), T)
            print(await asyncio.wait_for(reader.readline(), T), writer.get_extra_info("peername") == path)
            writer.close()
            await asyncio.wait_for(writer.wait_closed(), T)
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

    class Echo(asyncio.DatagramProtocol):
        def connection_made(self, transport):
            self.transport = transport

        def datagram_received(self, data, addr):
            self.transport.sendto(data[::-1], addr)

    class Client(asyncio.DatagramProtocol):
        def __init__(self, fut):
            self.fut = fut

        def datagram_received(self, data, addr):
            if not self.fut.done():
                self.fut.set_result(data)

    async def udp():
        loop = asyncio.get_running_loop()
        st, _ = await loop.create_datagram_endpoint(Echo, local_addr=("127.0.0.1", 0))
        addr = st.get_extra_info("sockname")
        fut = loop.create_future()
        ct, _ = await loop.create_datagram_endpoint(lambda: Client(fut), remote_addr=addr)
        ct.sendto(b"datagram")
        print("udp", await asyncio.wait_for(fut, T), type(st).__name__)
        ct.close()
        st.close()

    async def low_level():
        loop = asyncio.get_running_loop()
        a, b = socket.socketpair()
        a.setblocking(False)
        b.setblocking(False)
        await asyncio.wait_for(loop.sock_sendall(a, b"low level"), T)
        print(await asyncio.wait_for(loop.sock_recv(b, 100), T))
        buf = bytearray(10)
        await asyncio.wait_for(loop.sock_sendall(b, b"into"), T)
        n = await asyncio.wait_for(loop.sock_recv_into(a, buf), T)
        print(n, bytes(buf[:n]))
        fut = loop.create_future()
        loop.add_reader(b, lambda: fut.set_result(b.recv(100)))
        a.send(b"reader")
        print(await asyncio.wait_for(fut, T), loop.remove_reader(b), loop.remove_reader(b))
        srv = socket.create_server(("127.0.0.1", 0))
        srv.setblocking(False)
        c = socket.socket()
        c.setblocking(False)
        acc = asyncio.ensure_future(loop.sock_accept(srv))
        await asyncio.wait_for(loop.sock_connect(c, srv.getsockname()), T)
        conn, peer = await asyncio.wait_for(acc, T)
        print(peer == c.getsockname(), conn.getblocking())
        info = await loop.getaddrinfo("127.0.0.1", 80, type=socket.SOCK_STREAM)
        print(info[0][4], await loop.getnameinfo(("127.0.0.1", 80), socket.NI_NUMERICHOST | socket.NI_NUMERICSERV))
        for x in (a, b, srv, c, conn):
            x.close()

    async def signals():
        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        loop.add_signal_handler(signal.SIGUSR1, lambda: fut.set_result("SIGUSR1"))
        os.kill(os.getpid(), signal.SIGUSR1)
        print("signal", await asyncio.wait_for(fut, T), loop.remove_signal_handler(signal.SIGUSR1))

    async def child():
        proc = await asyncio.create_subprocess_exec("/bin/sh", "-c", "read x; echo got:$x", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
        try:
            out, _ = await asyncio.wait_for(proc.communicate(b"line\n"), T)
        finally:
            if proc.returncode is None:
                proc.kill()
                await asyncio.wait_for(proc.wait(), T)
        print("child", out, proc.returncode)

    async def timeouts():
        a, b = socket.socketpair()
        a.setblocking(False)
        loop = asyncio.get_running_loop()
        try:
            await asyncio.wait_for(loop.sock_recv(a, 10), 0.05)
        except asyncio.TimeoutError:
            print("timeout")
        a.close()
        b.close()
        print(await asyncio.gather(asyncio.sleep(0.01, "s1"), asyncio.to_thread(lambda: "thread")))

    async def main():
        print(type(asyncio.get_running_loop()).__name__, type(asyncio.get_running_loop()._selector).__name__)
        for part in (tcp, unix, udp, low_level, signals, child, timeouts):
            await part()

    asyncio.run(asyncio.wait_for(main(), 60))
    print("done")
