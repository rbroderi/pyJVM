import os
import re
import shutil
import stat
import tempfile

# C1 ticket 3: os.uname (posix.uname_result) and os.mkfifo. No nodename, release or version is printed, only facts about
# them; every file lives in this case's own temporary directory (removed in a finally); every FIFO is opened
# non-blocking, read end first, and closed in a finally.
print(os.name)

if os.name != "nt":
    def show(label, f):
        try:
            r = f()
        except BaseException as e:
            if isinstance(e, OSError):
                print(label, type(e).__name__, e.errno, e.strerror, e.filename, e.filename2, str(e))
            else:
                print(label, type(e).__name__, e)
        else:
            print(label, "ok", r)

    # ---- uname ----
    u = os.uname()
    t = type(u)
    print(t.__name__, t.__qualname__, t.__module__, len(u), isinstance(u, tuple), u == tuple(u))
    print(u._fields if hasattr(u, "_fields") else "no _fields")
    print([f for f in ("sysname", "nodename", "release", "version", "machine") if isinstance(getattr(u, f), str)])
    print(u.sysname, u.machine, u[0], u[4])
    print(t.n_fields, t.n_sequence_fields, t.n_unnamed_fields)
    print(bool(re.fullmatch(r"posix\.uname_result\(sysname='Linux', nodename='.*', release='.*', version='.*', machine='x86_64'\)", repr(u), re.S)))
    print(all(u[i] == getattr(u, f) for i, f in enumerate(("sysname", "nodename", "release", "version", "machine"))))
    print(os.uname() == u)
    show("uname(1)", lambda: os.uname(1))
    show("uname(1, 2)", lambda: os.uname(1, 2))
    show("uname(x=1)", lambda: os.uname(x=1))

    def assign():
        u.sysname = "x"
    show("assign", assign)
    show("construct short", lambda: type(u)(("a",)))
    print(tuple(type(u)(("a", "b", "c", "d", "e"))) == ("a", "b", "c", "d", "e"))

    import platform
    import socket
    print(u.nodename == socket.gethostname())
    print(platform.system(), platform.machine() == u.machine, platform.release() == u.release, platform.node() == u.nodename)
    p = platform.uname()
    print(p.system, p.machine, p.node == u.nodename, p.release == u.release, p.version == u.version)
    import sysconfig
    print(sysconfig.get_platform())

    # ---- mkfifo ----
    old_umask = os.umask(0)
    os.umask(old_umask)
    cwd0 = os.getcwd()
    tmp = tempfile.mkdtemp(prefix="pyjvm_c1t3_")
    tmpb = os.fsencode(tmp)
    dfd = None

    def clean(x):
        return x.replace(tmp, "<T>")

    def mode_of(p):
        s = os.stat(p)
        return stat.S_ISFIFO(s.st_mode), oct(stat.S_IMODE(s.st_mode))

    try:
        p1 = os.path.join(tmp, "f1")
        print(os.mkfifo(p1), mode_of(p1)[0], mode_of(p1)[1] == oct(0o666 & ~old_umask))
        p2 = os.path.join(tmp, "f2")
        os.mkfifo(p2, 0o600)
        print(mode_of(p2)[0], oct(stat.S_IMODE(os.stat(p2).st_mode) & 0o600))
        p3 = os.path.join(tmp, "f3")
        os.mkfifo(path=p3, mode=0o644)
        print(mode_of(p3)[0], oct(stat.S_IMODE(os.stat(p3).st_mode) & 0o644))
        p4 = tmpb + b"/f4"
        os.mkfifo(p4)
        print(mode_of(p4)[0], mode_of(os.fsdecode(p4))[0])
        p5 = os.path.join(tmp, "g\udce7\udcf0")
        os.mkfifo(p5)
        print(mode_of(p5)[0], ascii(sorted(n for n in os.listdir(tmp) if n.startswith("g"))))
        p6 = os.path.join(tmp, "f6")
        os.mkfifo(p6, dir_fd=None)
        print(mode_of(p6)[0])
        os.mkfifo(os.fspath(p6) + "b", 0o600, dir_fd=None)

        # dir_fd: the name is relative to the descriptor, not to the working directory
        dfd = os.open(tmp, os.O_RDONLY | os.O_DIRECTORY)
        os.mkfifo("viafd", dir_fd=dfd)
        print(mode_of(os.path.join(tmp, "viafd"))[0], os.path.exists("viafd"))
        os.mkfifo("viafd2", 0o600, dir_fd=dfd)
        print(mode_of(os.path.join(tmp, "viafd2"))[0])
        print(os.mkfifo in os.supports_dir_fd)
        show("mkfifo bad dir_fd", lambda: os.mkfifo("zz", dir_fd="x"))

        class Idx:
            def __init__(self, v):
                self.v = v

            def __index__(self):
                return self.v

        show("dir_fd float", lambda: os.mkfifo("zz", dir_fd=1.5))
        show("dir_fd 2**40", lambda: os.mkfifo("zz", dir_fd=2**40))
        show("dir_fd -2**40", lambda: os.mkfifo("zz", dir_fd=-(2**40)))
        show("dir_fd 2**31", lambda: os.mkfifo("zz", dir_fd=2**31))
        show("dir_fd -2**31-1", lambda: os.mkfifo("zz", dir_fd=-(2**31) - 1))
        show("dir_fd 2**70", lambda: os.mkfifo("zz", dir_fd=2**70))
        show("dir_fd index big", lambda: os.mkfifo("zz", dir_fd=Idx(2**40)))
        show("dir_fd index", lambda: os.mkfifo("viaidx", dir_fd=Idx(dfd)))
        print(mode_of(os.path.join(tmp, "viaidx"))[0])
        show("dir_fd -1", lambda: os.mkfifo("zz", dir_fd=-1))
        show("nul dir_fd str", lambda: os.mkfifo("a\0", dir_fd="x"))
        show("nul dir_fd", lambda: os.mkfifo("a\0", dir_fd=dfd))
        show("nul bad mode", lambda: os.mkfifo("a\0", "x"))
        print(os.path.exists(os.path.join(tmp, "zz")))

        # the working directory is honoured for a relative name
        os.chdir(tmp)
        try:
            os.mkfifo("rel")
            print(mode_of(os.path.join(tmp, "rel"))[0], mode_of("rel")[0])
        finally:
            os.chdir(cwd0)

        # errors carry no filename
        show("exists", lambda: os.mkfifo(p1))
        show("missing dir", lambda: os.mkfifo(os.path.join(tmp, "nodir", "x")))
        show("exists dir_fd", lambda: os.mkfifo("viafd", dir_fd=dfd))
        show("no args", lambda: os.mkfifo())
        show("bad mode", lambda: os.mkfifo(p1 + "x", "x"))
        show("three args", lambda: os.mkfifo(p1 + "x", 0o600, 1))
        show("big mode", lambda: os.mkfifo(p1 + "x", 2**40))
        show("nul", lambda: os.mkfifo(p1 + "\0x"))
        print(os.path.exists(p1 + "x"))

        # a FIFO round trip: read end first, both non-blocking, closed in a finally
        r = w = None
        try:
            r = os.open(p1, os.O_RDONLY | os.O_NONBLOCK)
            w = os.open(p1, os.O_WRONLY | os.O_NONBLOCK)
            print(os.write(w, b"hi"))
            print(os.read(r, 10))
            try:
                os.read(r, 10)
            except BlockingIOError as e:
                print("BlockingIOError", e.errno)
        finally:
            for fd in (w, r):
                if fd is not None:
                    os.close(fd)
    finally:
        if dfd is not None:
            os.close(dfd)
        os.chdir(cwd0)
        shutil.rmtree(tmp, ignore_errors=True)
    print(os.path.exists(tmp))
