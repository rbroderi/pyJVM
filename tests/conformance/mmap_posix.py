# SPDX-License-Identifier: GPL-3.0-or-later
# Q2 G2-8: mmap on POSIX (flags, prot, madvise, msync flags, set_name, size on anonymous maps); prints only `not posix` elsewhere.
import mmap
import os
import sys
import tempfile

if os.name != "posix":
    print("not posix")
else:
    def show(label, f):
        try:
            r = f()
        except BaseException as e:
            if isinstance(e, OSError):
                print(label, type(e).__name__, e.errno, e.strerror)
            else:
                print(label, type(e).__name__, e)
        else:
            print(label, "ok", repr(r))

    print(mmap.PAGESIZE == os.sysconf("SC_PAGESIZE"), mmap.ALLOCATIONGRANULARITY == mmap.PAGESIZE)
    print(hasattr(mmap.mmap, "madvise"), hasattr(mmap.mmap, "set_name"), hasattr(mmap, "MS_SYNC"))

    # ---- prot and flags ----
    r = mmap.mmap(-1, 4096, prot=mmap.PROT_READ)
    print(repr(r), r[:4])
    show("prot read write", lambda: r.write(b"a"))
    show("prot read memoryview", lambda: memoryview(r).readonly)
    r.close()
    w = mmap.mmap(-1, 4096, prot=mmap.PROT_WRITE | mmap.PROT_READ, flags=mmap.MAP_PRIVATE)
    w[:3] = b"abc"
    print(repr(w), w[:3])
    w.close()
    w = mmap.mmap(-1, 4096, prot=mmap.PROT_WRITE)
    print(repr(w))
    w.close()

    # ---- size() of anonymous maps differs by lane ----
    a = mmap.mmap(-1, 4096)
    show("anonymous size", lambda: a.size())

    # ---- madvise ----
    for args in [(mmap.MADV_NORMAL,), (mmap.MADV_RANDOM, 0, 4096), (mmap.MADV_SEQUENTIAL, 0, 100000),
                 (mmap.MADV_WILLNEED, 0, None), (mmap.MADV_DONTNEED, 0), (mmap.MADV_NORMAL, 4096), (mmap.MADV_NORMAL, -1),
                 (mmap.MADV_NORMAL, 0, -1), (mmap.MADV_NORMAL, 1, 2 ** 63 - 1), (mmap.MADV_NORMAL, 1), (12345,),
                 (mmap.MADV_NORMAL, 0, 0)]:
        show("madvise %r" % (args,), lambda: a.madvise(*args))
    show("madvise none", lambda: a.madvise())
    show("madvise str", lambda: a.madvise("x"))
    show("madvise huge", lambda: a.madvise(2 ** 40))
    show("madvise kw", lambda: a.madvise(option=0))
    show("madvise 4", lambda: a.madvise(0, 0, 0, 0))

    # ---- flush flags (3.15) and set_name (3.15) ----
    if sys.version_info >= (3, 15):
        show("flush async", lambda: a.flush(flags=mmap.MS_ASYNC))
        show("flush invalidate", lambda: a.flush(0, 4096, flags=mmap.MS_INVALIDATE))
        show("flush bad flags", lambda: a.flush(flags=-1))
        show("set_name", lambda: a.set_name("test"))
        show("set_name 66", lambda: a.set_name("x" * 66))
        show("set_name 67", lambda: a.set_name("x" * 67))
    a.close()
    if sys.version_info >= (3, 15):
        show("closed set_name", lambda: a.set_name("x"))

    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "data.bin")
        with open(path, "wb") as f:
            f.write(b"x" * 8192)
        with open(path, "r+b") as f:
            m = mmap.mmap(f.fileno(), 0, flags=mmap.MAP_SHARED, prot=mmap.PROT_READ | mmap.PROT_WRITE)
            print(m.size(), len(m))
            if sys.version_info >= (3, 15):
                show("file set_name", lambda: m.set_name("x"))
            m.madvise(mmap.MADV_NORMAL)
            m[0] = 65
            m.flush(0, 4096)
            show("flush unaligned", lambda: m.flush(1, 10))
            m.close()
            p = mmap.mmap(f.fileno(), 0, flags=mmap.MAP_PRIVATE)
            p[0] = 66
            print(p[:1], repr(p))
            show("private resize", lambda: p.resize(4096))
            p.close()
            show("length past end", lambda: mmap.mmap(f.fileno(), 10000))
            show("offset past end", lambda: mmap.mmap(f.fileno(), 10, offset=16384))
            fd = os.dup(f.fileno())
            m = mmap.mmap(fd, 0)
            os.close(fd)
            print(m.size(), m[:2])
            m.close()
        print(open(path, "rb").read(2))
        # a pipe is not a regular file: no size checks, mmap itself fails
        rd, wr = os.pipe()
        show("pipe", lambda: mmap.mmap(rd, 10))
        os.close(rd)
        os.close(wr)
        dz = os.open("/dev/zero", os.O_RDWR)
        z = mmap.mmap(dz, 4096)
        os.close(dz)
        print(z[:4], len(z))
        z.close()
    print("done")
