# SPDX-License-Identifier: GPL-3.0-or-later
# C1 planning probe (CPython only, POSIX): surrogateescape paths, os.uname, os.mkfifo.
# Everything happens inside one tempfile.mkdtemp directory, which is removed at the end. No network, no signals to others.
import os
import shutil
import signal
import stat
import sys
import tempfile

signal.alarm(60)
if os.getuid() == 0:
    raise SystemExit("not as root")


def show(label, fn):
    try:
        print(label, "->", ascii(fn()))
    except BaseException as e:
        print(label, "-> EXC", type(e).__name__, ascii(str(e).replace(TMP, "TMP")), getattr(e, "errno", None),
              ascii(getattr(e, "filename", None)).replace(TMP, "TMP"))


TMP = tempfile.mkdtemp(prefix="c1probe-")
try:
    name = "a\udce7w\udcf0.dir"
    bname = os.fsencode(name)
    show("fsencode", lambda: bname)
    show("mkdir str", lambda: os.mkdir(os.path.join(TMP, name)))
    show("isdir str", lambda: os.path.isdir(os.path.join(TMP, name)))
    show("listdir str", lambda: os.listdir(TMP))
    show("listdir bytes", lambda: os.listdir(os.fsencode(TMP)))
    show("scandir names", lambda: [(e.name, e.is_dir(), e.is_file(), e.is_symlink()) for e in os.scandir(TMP)])
    show("scandir bytes", lambda: [(e.name, e.path[len(os.fsencode(TMP)):]) for e in os.scandir(os.fsencode(TMP))])
    show("scandir path", lambda: [e.path.replace(TMP, "TMP") for e in os.scandir(TMP)])
    show("scandir repr", lambda: [repr(e) for e in os.scandir(TMP)])
    show("scandir stat", lambda: [stat.S_ISDIR(e.stat().st_mode) for e in os.scandir(TMP)])
    show("mkdir again", lambda: os.mkdir(os.path.join(TMP, name)))
    show("mkdir bytes", lambda: os.mkdir(os.path.join(os.fsencode(TMP), b"\xff\xfe.d")))
    show("listdir sorted", lambda: sorted(os.listdir(TMP)))
    f1 = os.path.join(TMP, "f\udcff.txt")
    show("open wb", lambda: open(f1, "wb").close())
    show("rename", lambda: os.rename(f1, f1 + "2"))
    show("replace", lambda: os.replace(f1 + "2", f1))
    show("rename missing", lambda: os.rename(os.path.join(TMP, "no\udcff"), f1))
    show("stat", lambda: stat.S_ISREG(os.stat(f1).st_mode))
    show("unlink", lambda: os.unlink(f1))
    show("unlink again", lambda: os.unlink(f1))
    show("remove dir", lambda: os.remove(os.path.join(TMP, name)))
    show("rmdir", lambda: os.rmdir(os.path.join(TMP, name)))
    show("rmdir bytes", lambda: os.rmdir(os.path.join(os.fsencode(TMP), b"\xff\xfe.d")))
    show("rmdir missing", lambda: os.rmdir(os.path.join(TMP, name)))
    show("mkdir mode", lambda: (os.mkdir(os.path.join(TMP, "m"), 0o700), oct(stat.S_IMODE(os.stat(os.path.join(TMP, "m")).st_mode)))[1])
    show("mkdir kw", lambda: os.mkdir(path=os.path.join(TMP, "k"), mode=0o755))
    show("mkdir nul", lambda: os.mkdir(os.path.join(TMP, "a\0b")))
    show("mkdir int", lambda: os.mkdir(5))
    show("mkdir no args", lambda: os.mkdir())
    show("unlink no args", lambda: os.unlink())
    show("listdir missing", lambda: os.listdir(os.path.join(TMP, "nope")))
    show("listdir file", lambda: (open(os.path.join(TMP, "plain"), "wb").close(), os.listdir(os.path.join(TMP, "plain")))[1])
    show("scandir missing", lambda: os.scandir(os.path.join(TMP, "nope")))
    show("listdir unencodable", lambda: os.listdir(os.path.join(TMP, "\ud800")))
    show("mkdir lone high surrogate", lambda: os.mkdir(os.path.join(TMP, "\ud800")))
    show("non-utf8 walk", lambda: (os.mkdir(os.path.join(TMP, name)), [d for r, d, f in os.walk(TMP)][0].count(name))[1])
    show("shutil.rmtree", lambda: shutil.rmtree(os.path.join(TMP, name)))
    # uname
    u = os.uname()
    show("uname type", lambda: (type(u).__name__, type(u).__module__, type(u).__qualname__, len(u), u._fields if hasattr(u, "_fields") else None))
    show("uname field names", lambda: [n for n in ("sysname", "nodename", "release", "version", "machine") if isinstance(getattr(u, n), str)])
    show("uname sysname/machine", lambda: (u.sysname, u.machine, u[0] == u.sysname, u[4] == u.machine))
    show("uname repr shape", lambda: repr(u).split("(")[0] + "(" + ", ".join(p.split("=")[0] for p in repr(u).split("(", 1)[1].split(", ") if "=" in p))
    show("uname n_fields", lambda: (u.n_fields, u.n_sequence_fields, u.n_unnamed_fields))
    show("uname args", lambda: os.uname(1))
    show("uname kw", lambda: os.uname(x=1))
    show("uname tuple/eq", lambda: (isinstance(u, tuple), tuple(u) == u, u == os.uname()))
    show("uname setattr", lambda: setattr(u, "sysname", "x"))
    show("uname reduce", lambda: u.__reduce__()[0] is type(u))
    show("uname new", lambda: len(type(u)(("a", "b", "c", "d", "e"))))
    show("uname new short", lambda: type(u)(("a",)))
    show("uname nodename==gethostname", lambda: u.nodename == __import__("socket").gethostname())
    show("platform", lambda: (__import__("platform").system(), __import__("platform").release() == u.release, __import__("platform").machine()))
    # mkfifo
    fifo = os.path.join(TMP, "fifo")
    show("mkfifo", lambda: os.mkfifo(fifo))
    show("mkfifo is fifo/mode", lambda: (stat.S_ISFIFO(os.stat(fifo).st_mode), oct(stat.S_IMODE(os.stat(fifo).st_mode)), oct(os.umask(os.umask(0)))))
    show("mkfifo exists", lambda: os.mkfifo(fifo))
    show("mkfifo mode pos", lambda: (os.mkfifo(fifo + "2", 0o600), oct(stat.S_IMODE(os.stat(fifo + "2").st_mode)))[1])
    show("mkfifo mode kw", lambda: os.mkfifo(path=fifo + "3", mode=0o644))
    show("mkfifo bytes", lambda: os.mkfifo(os.fsencode(fifo + "4")))
    show("mkfifo surrogate", lambda: os.mkfifo(os.path.join(TMP, "p\udcff")))
    show("mkfifo missing dir", lambda: os.mkfifo(os.path.join(TMP, "nodir", "x")))
    show("mkfifo no args", lambda: os.mkfifo())
    show("mkfifo str mode", lambda: os.mkfifo(fifo + "5", "x"))
    show("mkfifo 3 pos", lambda: os.mkfifo(fifo + "6", 0o600, None))
    show("mkfifo dir_fd None", lambda: os.mkfifo(fifo + "7", dir_fd=None))

    def with_dirfd():
        d = os.open(TMP, os.O_RDONLY)
        try:
            os.mkfifo("rel8", dir_fd=d)
            return stat.S_ISFIFO(os.stat(os.path.join(TMP, "rel8")).st_mode)
        finally:
            os.close(d)
    show("mkfifo dir_fd", with_dirfd)
    show("mkfifo big mode", lambda: os.mkfifo(fifo + "9", 2 ** 40))
    show("mkfifo in supports_dir_fd", lambda: os.mkfifo in os.supports_dir_fd)
    show("mknod present", lambda: hasattr(os, "mknod"))

    def fifo_rw():
        p = os.path.join(TMP, "rw")
        os.mkfifo(p)
        r = os.open(p, os.O_RDONLY | os.O_NONBLOCK)
        w = os.open(p, os.O_WRONLY | os.O_NONBLOCK)
        try:
            os.write(w, b"hi")
            return os.read(r, 10)
        finally:
            os.close(r)
            os.close(w)
    show("fifo read/write", fifo_rw)
    show("version", lambda: sys.version_info[:2])
finally:
    shutil.rmtree(TMP, ignore_errors=True)
