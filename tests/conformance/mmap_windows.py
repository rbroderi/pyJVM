# SPDX-License-Identifier: GPL-3.0-or-later
# Q2 G2-8: mmap on Windows (tag names, fileno 0, files extended by the map, resize with a tag); prints only `not windows` elsewhere.
import mmap
import os
import sys
import tempfile

if sys.platform != "win32":
    print("not windows")
else:
    def show(label, f):
        try:
            r = f()
        except BaseException as e:
            if isinstance(e, OSError):
                print(label, type(e).__name__, e.errno, e.winerror)
            else:
                print(label, type(e).__name__, e)
        else:
            print(label, "ok", repr(r))

    print(mmap.PAGESIZE, mmap.ALLOCATIONGRANULARITY, hasattr(mmap.mmap, "madvise"))

    # ---- tag names share memory ----
    tag = "pyjvm-g2-8-%d" % os.getpid()
    a = mmap.mmap(-1, 4096, tagname=tag)
    a[:5] = b"hello"
    b = mmap.mmap(-1, 4096, tag)
    print(b[:5], len(b), repr(b))
    show("resize shared tag", lambda: b.resize(8192))
    print(b.closed, len(b), b[:5])
    b.close()
    a.close()
    t = mmap.mmap(-1, 4096, tagname=tag + "-solo")
    t[:2] = b"ok"
    show("resize solo tag", lambda: t.resize(8192))
    print(len(t), t[:2])
    t.close()

    # ---- fileno 0 maps anonymous memory ----
    z = mmap.mmap(0, 16)
    print(len(z), z[:4], z.size())
    show("resize anonymous", lambda: z.resize(32))
    print(len(z), z.size())
    z.close()
    show("anonymous zero", lambda: mmap.mmap(-1, 0))
    show("set_name", lambda: mmap.mmap(-1, 16).set_name("x") if sys.version_info >= (3, 15) else "n/a")

    # ---- a map longer than the file extends it ----
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "data.bin")
        with open(path, "wb") as f:
            f.write(b"abc")
        with open(path, "r+b") as f:
            f.seek(2)
            m = mmap.mmap(f.fileno(), 100)
            print(len(m), m[:4], m.size(), os.path.getsize(path), f.tell())
            m.resize(200)
            print(len(m), m.size())
            m.close()
        print(os.path.getsize(path))
        with open(path, "rb") as f:
            r = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            show("read-only flush", lambda: r.flush())
            print(len(r), r[:3])
            r.close()
            show("read-only longer", lambda: mmap.mmap(f.fileno(), 1000, access=mmap.ACCESS_READ))
            show("offset beyond", lambda: mmap.mmap(f.fileno(), 0, offset=mmap.ALLOCATIONGRANULARITY))
        show("bad fileno", lambda: mmap.mmap(12345, 10))

        # ---- os.stat with a descriptor (the mmap tests stat f.fileno()) ----
        import warnings
        closed = os.open(path, os.O_RDONLY)
        os.close(closed)
        for v in (closed, -1, 2 ** 31, 2 ** 40, 2 ** 70, -2 ** 40):
            try:
                os.stat(v)
            except (OSError, OverflowError) as e:
                print("stat fd", "closed" if v == closed else v, type(e).__name__, getattr(e, "errno", None), getattr(e, "winerror", None),
                      str(e).replace("invalid: %d" % closed, "invalid: N"), e.filename == v if isinstance(e, OSError) else "")
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            print("stat True", type(os.stat(True)).__name__, [(x.category.__name__, str(x.message)) for x in w])
        with open(path, "rb") as f:
            show("stat fd dir_fd", lambda: os.stat(f.fileno(), dir_fd=3))
            print("stat fd dir_fd None", os.stat(f.fileno(), dir_fd=None).st_size == os.path.getsize(path))
    print("done")
