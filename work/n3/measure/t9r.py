# SPDX-License-Identifier: GPL-3.0-or-later
# N3 ticket 9 review probe (CPython): MSG_TRUNC on an AF_UNIX datagram pair for recv/recvfrom/recv_into/recvfrom_into/
# recvmsg/recvmsg_into, the recvmsg error path with one SCM_RIGHTS fd (fd count before/after), and the SO_PASSCRED
# ancbufsize-52 walk. Run: setsid timeout 120 python t9r.py < /dev/null (outputs t9r-31x.txt). Not to be run as root.
# SAFETY: socketpairs only, 10 s timeouts, only this script's own pipes passed, every socket and pipe closed. Received
# copies are left to process exit on purpose where the line counts them (3.13/3.14 error path; the walk52 leak).
import array, os, socket, sys
def nfds(): return len(os.listdir("/proc/self/fd"))
a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
a.settimeout(10); b.settimeout(10)
T = socket.MSG_TRUNC
def w(label, f, *args):
    try:
        r = f(*args)
        if isinstance(r, tuple):
            r = tuple((type(x).__name__, len(x)) if isinstance(x, bytes) else x for x in r)
        elif isinstance(r, bytes):
            r = ("bytes", len(r), r[:2])
        print(label, r)
    except BaseException as e:
        print(label, type(e).__name__, str(e)[:80])
a.send(b"abcdef"); w("recv", b.recv, 2, T)
a.send(b"abcdef"); w("recvfrom", b.recvfrom, 2, T)
buf = bytearray(4)
a.send(b"abcdef"); w("recv_into", b.recv_into, buf, 2, T); print(" buf", bytes(buf))
buf = bytearray(4)
a.send(b"abcdef"); w("recvfrom_into", b.recvfrom_into, buf, 2, T); print(" buf", bytes(buf))
buf = bytearray(4)
a.send(b"abcdef"); w("recv_into nb0", b.recv_into, buf, 0, T); print(" buf", bytes(buf))
buf = bytearray(4)
a.send(b"abcdef"); w("recvmsg_into", b.recvmsg_into, [buf], 0, T); print(" buf", bytes(buf))
a.send(b"abcdef"); w("recv big", b.recv, 70000, T)
a.send(b"x" * 70000); w("recv 2 of 70000", b.recv, 2, T)
# error path: 6 bytes + one fd, recvmsg(2, CMSG_SPACE(4), MSG_TRUNC)
r, wr = os.pipe()
n0 = nfds()
a.sendmsg([b"abcdef"], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [wr]))])
w("recvmsg trunc fd", b.recvmsg, 2, socket.CMSG_SPACE(4), T)
print("fd delta", nfds() - n0)
os.close(r); os.close(wr)
a.close(); b.close()
# lenient walk: SO_PASSCRED + one fd, ancbufsize 52
a, b = socket.socketpair()
a.settimeout(10); b.settimeout(10)
b.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
r, wr = os.pipe()
n0 = nfds()
a.sendmsg([b"p"], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [wr]))])
data, anc, flags, addr = b.recvmsg(10, 52)
print("walk52", data, [(lv, ty, len(cd)) for lv, ty, cd in anc], flags, "fd delta", nfds() - n0)
for lv, ty, cd in anc:
    if ty == socket.SCM_RIGHTS: os.close(int.from_bytes(cd[:4], sys.byteorder))
print("after close", nfds() - n0)
os.close(r); os.close(wr)
a.close(); b.close()
