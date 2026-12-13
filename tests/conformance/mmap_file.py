# SPDX-License-Identifier: GPL-3.0-or-later
# Q2 G2-8: mmap over a file in a temporary directory: shared and copy-on-write maps, offsets, flush, size, resize.
import mmap
import os
import sys
import tempfile


def show(label, f):
    try:
        r = f()
    except BaseException as e:
        if isinstance(e, OSError):
            print(label, type(e).__name__, e.errno, getattr(e, "winerror", None))
        else:
            print(label, type(e).__name__, e)
    else:
        print(label, "ok", repr(r))


def content(path):
    with open(path, "rb") as f:
        return f.read()


PAGE = mmap.ALLOCATIONGRANULARITY
with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "data.bin")
    with open(path, "wb") as f:
        f.write(b"abcdefghij" * 3)

    # ---- a shared map: writes reach the file ----
    with open(path, "r+b") as f:
        m = mmap.mmap(f.fileno(), 0)
        print(len(m), m[:10], m.size(), repr(m))
        m[0:5] = b"ABCDE"
        m.seek(10)
        m.write(b"0123")
        m.flush()
        print(content(path))
        print(f.read(5), f.tell())
        print(m.find(b"j"), m.rfind(b"j"), m.find(b"0123"))
        m.close()
    print(content(path))

    # ---- length beyond 0, and the file closed under the map ----
    with open(path, "r+b") as f:
        m = mmap.mmap(f.fileno(), 12)
    print(len(m), m[:], m.size())
    m[11] = ord("!")
    m.close()
    print(content(path))

    # ---- access modes ----
    with open(path, "rb") as f:
        r = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    print(repr(r), r[:4])
    show("read-only write", lambda: r.write(b"x"))
    show("read-only setitem", lambda: r.__setitem__(0, 1))
    show("read-only slice", lambda: r.__setitem__(slice(0, 1), b"x"))
    show("read-only write_byte", lambda: r.write_byte(1))
    show("read-only move", lambda: r.move(0, 1, 1))
    show("read-only resize", lambda: r.resize(4))
    show("read-only memoryview", lambda: memoryview(r).readonly)
    print(r.flush())
    r.close()
    with open(path, "r+b") as f:
        c = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_COPY)
        c[0:3] = b"xyz"
        print(c[:5], content(path)[:5], c.flush())
        show("copy resize", lambda: c.resize(4))
        c.close()
        w = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_WRITE)
        w[0:3] = b"123"
        w.flush()
        w.close()
    print(content(path)[:5])

    # ---- offsets ----
    big = os.path.join(d, "big.bin")
    with open(big, "wb") as f:
        f.write(b"a" * PAGE + b"b" * 100)
    with open(big, "r+b") as f:
        o = mmap.mmap(f.fileno(), 0, offset=PAGE)
        print(len(o), o[:3], repr(o) == "<mmap.mmap closed=False, access=ACCESS_DEFAULT, length=100, pos=0, offset=%d>" % PAGE)
        o.close()
        o = mmap.mmap(f.fileno(), 50, offset=PAGE)
        print(len(o), o[-1:])
        o.close()
        show("offset not aligned", lambda: mmap.mmap(f.fileno(), 10, offset=1))
        show("offset past end", lambda: mmap.mmap(f.fileno(), 0, offset=PAGE * 2))
        show("offset negative", lambda: mmap.mmap(f.fileno(), 0, offset=-1))
        show("length negative", lambda: mmap.mmap(f.fileno(), -1))
        if sys.platform != "win32":
            show("length past end", lambda: mmap.mmap(f.fileno(), PAGE + 200))
        show("bad access", lambda: mmap.mmap(f.fileno(), 0, access=7))

    # ---- empty files ----
    empty = os.path.join(d, "empty.bin")
    open(empty, "wb").close()
    with open(empty, "r+b") as f:
        show("empty", lambda: mmap.mmap(f.fileno(), 0))
    show("bad fd", lambda: mmap.mmap(9999, 10))

    # ---- resize grows and shrinks the file ----
    rp = os.path.join(d, "resize.bin")
    with open(rp, "wb") as f:
        f.write(b"0123456789")
    with open(rp, "r+b") as f:
        m = mmap.mmap(f.fileno(), 10)
        m.resize(20)
        print(len(m), m.size(), os.path.getsize(rp), m[:12])
        m[15] = ord("x")
        m.resize(5)
        print(len(m), m.size(), m[:], os.stat(f.fileno()).st_size, os.stat(rp).st_size)
        show("stat fd nofollow", lambda: os.stat(f.fileno(), follow_symlinks=False))
        m.close()
    print(content(rp))

    # ---- trackfd=False (3.13+ on POSIX, 3.15+ on Windows) ----
    if sys.platform != "win32" or sys.version_info >= (3, 15):
        with open(rp, "r+b") as f:
            t = mmap.mmap(f.fileno(), 0, trackfd=False)
            print(len(t), t[:])
            show("trackfd size", lambda: t.size())
            show("trackfd resize", lambda: t.resize(3))
            t.close()

    # ---- two maps of one file see each other ----
    with open(rp, "r+b") as f:
        a = mmap.mmap(f.fileno(), 0)
        b = mmap.mmap(f.fileno(), 0)
        a[0] = ord("Z")
        print(b[:1], len(a), len(b))
        a.close()
        b.close()
print("done")
