# SPDX-License-Identifier: GPL-3.0-or-later
import os
import shutil
import stat
import tempfile

# C1 ticket 20 measurement: chmod, access, link, symlink, readlink, utime. Every form, result and error record.
# Runs in its own temporary directory only; nothing outside it is touched; no host data is printed.
print(os.name)
if os.name != "nt":
    cwd0 = os.getcwd()
    tmp = tempfile.mkdtemp(prefix="pyjvm_c1t20m_")
    tmpb = os.fsencode(tmp)
    sub = None

    def clean(x):
        if isinstance(x, bytes):
            return x.replace(tmpb, b"<T>")
        if isinstance(x, str):
            return x.replace(tmp, "<T>")
        return x

    def show(label, f):
        try:
            r = f()
        except BaseException as e:
            if isinstance(e, OSError):
                print(label, "RAISE", type(e).__name__, e.errno, e.strerror, ascii(clean(e.filename))[:80],
                      ascii(clean(e.filename2)) if e.filename2 is not None else None, "|", ascii(clean(str(e)))[:300])
            elif isinstance(e, UnicodeEncodeError):
                print(label, "RAISE", type(e).__name__, e.encoding, ascii(clean(e.object)), e.start, e.end, e.reason)
            else:
                print(label, "RAISE", type(e).__name__, ascii(clean(str(e))))
        else:
            print(label, "ok", ascii(clean(r))[:200] if isinstance(r, (str, bytes)) else r)

    def mode(p, follow=True):
        return oct(stat.S_IMODE(os.stat(p, follow_symlinks=follow).st_mode))

    def sp(f):
        try:
            print("  =", ascii(clean(f())) if False else tuple(ascii(clean(v)) if isinstance(v, (str, bytes)) else v for v in f()))
        except BaseException as e:
            print("  = RAISE", type(e).__name__, getattr(e, "errno", None))

    P = lambda n: os.path.join(tmp, n)
    try:
        # every relative name below resolves against tmp, also for implementations that ignore dir_fd
        os.chdir(tmp)
        os.umask(0o022)
        f1 = P("f1"); open(f1, "w").close()
        fs = P("a\udce7w\udcf0.f"); open(fs, "w").close()
        d1 = P("d1"); os.mkdir(d1)

        # ---------------------------------------------------------------- chmod
        print("== chmod")
        show("chmod pos", lambda: os.chmod(f1, 0o600)); sp(lambda: (mode(f1),))
        show("chmod kw", lambda: os.chmod(path=f1, mode=0o640)); sp(lambda: (mode(f1),))
        show("chmod bytes", lambda: os.chmod(os.fsencode(f1), 0o644)); sp(lambda: (mode(f1),))
        show("chmod pathlike", lambda: os.chmod(__import__("pathlib").Path(f1), 0o604)); sp(lambda: (mode(f1),))
        show("chmod surr", lambda: os.chmod(fs, 0o600)); sp(lambda: (mode(fs),))
        show("chmod surr bytes", lambda: os.chmod(os.fsencode(fs), 0o640)); sp(lambda: (mode(fs),))
        show("chmod high bits", lambda: os.chmod(f1, 0o100644)); sp(lambda: (mode(f1),))
        show("chmod setuid bit", lambda: os.chmod(f1, 0o4644)); sp(lambda: (mode(f1),))
        show("chmod 0o7777 dir", lambda: os.chmod(d1, 0o755)); sp(lambda: (mode(d1),))
        show("chmod dir_fd None", lambda: os.chmod(f1, 0o600, dir_fd=None)); sp(lambda: (mode(f1),))
        show("chmod follow True", lambda: os.chmod(f1, 0o640, follow_symlinks=True)); sp(lambda: (mode(f1),))
        show("chmod follow False", lambda: os.chmod(f1, 0o600, follow_symlinks=False)); sp(lambda: (mode(f1),))
        dfd = os.open(tmp, os.O_RDONLY)
        try:
            show("chmod dir_fd rel", lambda: os.chmod("f1", 0o644, dir_fd=dfd)); sp(lambda: (mode(f1),))
            show("chmod dir_fd bad type", lambda: os.chmod("f1", 0o644, dir_fd="x"))
        finally:
            os.close(dfd)
        show("chmod none", lambda: os.chmod())
        show("chmod one", lambda: os.chmod(f1))
        show("chmod three pos", lambda: os.chmod(f1, 0o600, None))
        show("chmod kw bad", lambda: os.chmod(f1, 0o600, bogus=1))
        show("chmod dup", lambda: os.chmod(f1, 0o600, path=f1))
        show("chmod mode str", lambda: os.chmod(f1, "x"))
        show("chmod mode float", lambda: os.chmod(f1, 1.5))
        show("chmod mode neg", lambda: os.chmod(f1, -1))
        show("chmod mode big", lambda: os.chmod(f1, 1 << 40))
        show("chmod path int", lambda: os.chmod(12345678, 0o600))
        show("chmod path None", lambda: os.chmod(None, 0o600))
        show("chmod path nul", lambda: os.chmod(f1 + "\0x", 0o600))
        show("chmod missing", lambda: os.chmod(P("nope"), 0o600))
        show("chmod missing bytes", lambda: os.chmod(os.fsencode(P("nope")), 0o600))
        show("chmod missing surr", lambda: os.chmod(P("n\udce7pe"), 0o600))
        show("chmod lone surr", lambda: os.chmod(P("n\ud800pe"), 0o600))
        show("chmod enotdir", lambda: os.chmod(os.path.join(f1, "x"), 0o600))
        # permission failure: a file inside a directory of mode 0 (own directory; never as root)
        sub = P("noperm"); os.mkdir(sub); inner = os.path.join(sub, "in"); open(inner, "w").close()
        os.chmod(sub, 0)
        show("chmod eacces", lambda: os.chmod(inner, 0o600))
        show("access eacces dir", lambda: os.access(inner, os.R_OK))
        show("link eacces", lambda: os.link(inner, P("lnk_x")))
        show("symlink eacces", lambda: os.symlink("t", inner + "2"))
        show("readlink eacces", lambda: os.readlink(inner))
        show("utime eacces", lambda: os.utime(inner, (1, 2)))
        os.chmod(sub, 0o700)
        # relative path with chdir
        try:
            os.chdir(tmp)
            show("chmod relative", lambda: os.chmod("f1", 0o600)); sp(lambda: (mode(f1),))
            show("chmod relative missing", lambda: os.chmod("nope", 0o600))
        finally:
            os.chdir(tmp)

        # ---------------------------------------------------------------- access
        print("== access")
        os.chmod(f1, 0o644)
        show("access F", lambda: os.access(f1, os.F_OK))
        show("access R", lambda: os.access(f1, os.R_OK))
        show("access W", lambda: os.access(f1, os.W_OK))
        show("access X", lambda: os.access(f1, os.X_OK))
        show("access RW", lambda: os.access(f1, os.R_OK | os.W_OK))
        show("access RWX", lambda: os.access(f1, os.R_OK | os.W_OK | os.X_OK))
        os.chmod(f1, 0o000)
        show("access mode0 R", lambda: os.access(f1, os.R_OK))
        show("access mode0 F", lambda: os.access(f1, os.F_OK))
        os.chmod(f1, 0o755)
        show("access x on 755", lambda: os.access(f1, os.X_OK))
        show("access kw", lambda: os.access(path=f1, mode=os.R_OK))
        show("access bytes", lambda: os.access(os.fsencode(f1), os.R_OK))
        show("access pathlike", lambda: os.access(__import__("pathlib").Path(f1), os.R_OK))
        show("access surr", lambda: os.access(fs, os.F_OK))
        show("access surr bytes", lambda: os.access(os.fsencode(fs), os.F_OK))
        show("access missing", lambda: os.access(P("nope"), os.F_OK))
        show("access missing surr", lambda: os.access(P("n\udce7pe"), os.F_OK))
        show("access lone surr", lambda: os.access(P("n\ud800pe"), os.F_OK))
        show("access enotdir", lambda: os.access(os.path.join(f1, "x"), os.F_OK))
        show("access empty", lambda: os.access("", os.F_OK))
        show("access nul", lambda: os.access(f1 + "\0x", os.F_OK))
        show("access dir_fd None", lambda: os.access(f1, os.R_OK, dir_fd=None))
        show("access eff None", lambda: os.access(f1, os.R_OK, effective_ids=False))
        show("access eff True", lambda: os.access(f1, os.R_OK, effective_ids=True))
        show("access follow True", lambda: os.access(f1, os.R_OK, follow_symlinks=True))
        show("access follow False", lambda: os.access(f1, os.R_OK, follow_symlinks=False))
        dfd = os.open(tmp, os.O_RDONLY)
        try:
            show("access dir_fd rel", lambda: os.access("f1", os.R_OK, dir_fd=dfd))
        finally:
            os.close(dfd)
        show("access none", lambda: os.access())
        show("access one", lambda: os.access(f1))
        show("access mode str", lambda: os.access(f1, "x"))
        show("access mode float", lambda: os.access(f1, 1.0))
        show("access mode big", lambda: os.access(f1, 1 << 40))
        show("access mode bad bits", lambda: os.access(f1, 8))
        show("access mode neg", lambda: os.access(f1, -1))
        show("access path int", lambda: os.access(12345678, os.F_OK))
        show("access path None", lambda: os.access(None, os.F_OK))
        show("access kw bad", lambda: os.access(f1, os.F_OK, bogus=1))
        show("access three pos", lambda: os.access(f1, os.F_OK, None))
        os.chdir(tmp)
        try:
            show("access relative", lambda: os.access("f1", os.R_OK))
        finally:
            os.chdir(tmp)
        # dangling symlink
        dl = P("dangling"); os.symlink("no_such_target", dl)
        show("access dangling", lambda: os.access(dl, os.F_OK))
        show("access dangling nofollow", lambda: os.access(dl, os.F_OK, follow_symlinks=False))

        # ---------------------------------------------------------------- link
        print("== link")
        l1 = P("l1")
        show("link pos", lambda: os.link(f1, l1)); sp(lambda: (os.stat(f1).st_nlink,))
        show("link exists", lambda: os.link(f1, l1))
        show("link missing", lambda: os.link(P("nope"), P("l2")))
        show("link missing bytes", lambda: os.link(os.fsencode(P("nope")), os.fsencode(P("l2"))))
        show("link kw", lambda: os.link(src=f1, dst=P("l3"))); sp(lambda: (os.stat(f1).st_nlink,))
        show("link bytes", lambda: os.link(os.fsencode(f1), os.fsencode(P("l4"))))
        show("link pathlike", lambda: os.link(__import__("pathlib").Path(f1), __import__("pathlib").Path(P("l5"))))
        show("link surr", lambda: os.link(fs, P("s\udce7l")))
        show("link surr bytes", lambda: os.link(os.fsencode(fs), os.fsencode(P("s\udce7l2"))))
        show("link surr missing", lambda: os.link(P("n\udce7pe"), P("l6")))
        show("link lone surr", lambda: os.link(P("n\ud800pe"), P("l6")))
        show("link follow True", lambda: os.link(f1, P("l7"), follow_symlinks=True))
        show("link follow False", lambda: os.link(f1, P("l8"), follow_symlinks=False))
        sl = P("sl_to_f1"); os.symlink(f1, sl)
        show("link of symlink default", lambda: os.link(sl, P("l9"))); sp(lambda: (os.path.islink(P("l9")),))
        show("link of symlink follow True", lambda: os.link(sl, P("l10"), follow_symlinks=True)); sp(lambda: (os.path.islink(P("l10")),))
        show("link of symlink follow False", lambda: os.link(sl, P("l11"), follow_symlinks=False)); sp(lambda: (os.path.islink(P("l11")),))
        dfd = os.open(tmp, os.O_RDONLY)
        try:
            show("link src_dir_fd", lambda: os.link("f1", P("l12"), src_dir_fd=dfd))
            show("link dst_dir_fd", lambda: os.link(f1, "l13", dst_dir_fd=dfd))
            show("link both dir_fd", lambda: os.link("f1", "l14", src_dir_fd=dfd, dst_dir_fd=dfd))
            show("link dir_fd None", lambda: os.link(f1, P("l15"), src_dir_fd=None, dst_dir_fd=None))
        finally:
            os.close(dfd)
        show("link dir", lambda: os.link(d1, P("l16")))
        show("link none", lambda: os.link())
        show("link one", lambda: os.link(f1))
        show("link kw bad", lambda: os.link(f1, P("l17"), bogus=1))
        show("link src int", lambda: os.link(12345678, P("l17")))
        show("link dst None", lambda: os.link(f1, None))
        show("link nul", lambda: os.link(f1 + "\0x", P("l17")))
        show("link nul dst", lambda: os.link(f1, P("l17") + "\0x"))
        os.chdir(tmp)
        try:
            show("link relative", lambda: os.link("f1", "l18")); sp(lambda: (os.path.exists(P("l18")),))
            show("link relative missing", lambda: os.link("nope", "l19"))
        finally:
            os.chdir(tmp)
        show("link enotdir", lambda: os.link(f1, os.path.join(f1, "x")))

        # ---------------------------------------------------------------- symlink
        print("== symlink")
        s1 = P("s1")
        show("symlink pos", lambda: os.symlink("f1", s1)); sp(lambda: (os.readlink(s1), os.path.exists(s1),))
        show("symlink exists", lambda: os.symlink("f1", s1))
        show("symlink kw", lambda: os.symlink(src="f1", dst=P("s2"))); sp(lambda: (os.readlink(P("s2")),))
        show("symlink dangling", lambda: os.symlink("nope_target", P("s3"))); sp(lambda: (os.readlink(P("s3")), os.path.exists(P("s3")), os.path.lexists(P("s3")),))
        show("symlink bytes", lambda: os.symlink(b"f1", os.fsencode(P("s4")))); sp(lambda: (os.readlink(P("s4")),))
        show("symlink pathlike", lambda: os.symlink(__import__("pathlib").Path("f1"), __import__("pathlib").Path(P("s5")))); sp(lambda: (os.readlink(P("s5")),))
        show("symlink surr target", lambda: os.symlink("t\udce7x", P("s6"))); sp(lambda: (ascii(os.readlink(P("s6"))), ascii(os.readlink(os.fsencode(P("s6")))),))
        show("symlink surr link", lambda: os.symlink("f1", P("s\udce7l7"))); sp(lambda: (ascii(os.readlink(P("s\udce7l7"))),))
        show("symlink surr bytes target", lambda: os.symlink(b"t\xffx", P("s8"))); sp(lambda: (ascii(os.readlink(P("s8"))),))
        show("symlink lone surr target", lambda: os.symlink("t\ud800x", P("s9")))
        show("symlink lone surr link", lambda: os.symlink("f1", P("s\ud800l")))
        show("symlink abs target", lambda: os.symlink(f1, P("s10"))); sp(lambda: (os.readlink(P("s10")) == f1,))
        show("symlink tid False", lambda: os.symlink("d1", P("s11"), target_is_directory=False)); sp(lambda: (os.path.isdir(P("s11")),))
        show("symlink tid True", lambda: os.symlink("d1", P("s12"), target_is_directory=True)); sp(lambda: (os.path.isdir(P("s12")),))
        show("symlink tid pos", lambda: os.symlink("d1", P("s13"), True))
        dfd = os.open(tmp, os.O_RDONLY)
        try:
            show("symlink dir_fd", lambda: os.symlink("f1", "s14", dir_fd=dfd)); sp(lambda: (os.path.lexists(P("s14")),))
            show("symlink dir_fd None", lambda: os.symlink("f1", P("s15"), dir_fd=None))
        finally:
            os.close(dfd)
        show("symlink empty target", lambda: os.symlink("", P("s16")))
        show("symlink none", lambda: os.symlink())
        show("symlink one", lambda: os.symlink("f1"))
        show("symlink kw bad", lambda: os.symlink("f1", P("s17"), bogus=1))
        show("symlink src int", lambda: os.symlink(12345678, P("s17")))
        show("symlink dst None", lambda: os.symlink("f1", None))
        show("symlink nul src", lambda: os.symlink("f1\0x", P("s17")))
        show("symlink nul dst", lambda: os.symlink("f1", P("s17") + "\0x"))
        show("symlink enoent parent", lambda: os.symlink("f1", P("nodir/s18")))
        # a relative target is stored verbatim, not joined to the emulated cwd
        sdir = P("rel"); os.mkdir(sdir)
        try:
            os.chdir(sdir)
            show("symlink rel after chdir", lambda: os.symlink("../f1", "rl"))
            sp(lambda: (os.readlink("rl"), os.path.exists("rl")))
            show("symlink dotted", lambda: os.symlink("./x/../y", "rl2")); sp(lambda: (os.readlink("rl2"),))
            show("symlink trailing slash", lambda: os.symlink("d1/", "rl3")); sp(lambda: (os.readlink("rl3"),))
        finally:
            os.chdir(tmp)

        # ---------------------------------------------------------------- readlink
        print("== readlink")
        show("readlink pos", lambda: os.readlink(s1))
        show("readlink kw", lambda: os.readlink(path=s1))
        show("readlink bytes", lambda: os.readlink(os.fsencode(s1)))
        show("readlink pathlike", lambda: os.readlink(__import__("pathlib").Path(s1)))
        show("readlink surr link", lambda: os.readlink(P("s\udce7l7")))
        show("readlink surr target", lambda: os.readlink(P("s6")))
        show("readlink surr target bytes", lambda: os.readlink(os.fsencode(P("s6"))))
        show("readlink non-utf8 str", lambda: os.readlink(P("s8")))
        show("readlink non-utf8 bytes", lambda: os.readlink(os.fsencode(P("s8"))))
        show("readlink notlink", lambda: os.readlink(f1))
        show("readlink dir", lambda: os.readlink(d1))
        show("readlink missing", lambda: os.readlink(P("nope")))
        show("readlink missing bytes", lambda: os.readlink(os.fsencode(P("nope"))))
        show("readlink missing surr", lambda: os.readlink(P("n\udce7pe")))
        show("readlink lone surr", lambda: os.readlink(P("n\ud800pe")))
        show("readlink empty", lambda: os.readlink(""))
        show("readlink dangling", lambda: os.readlink(dl))
        show("readlink dir_fd None", lambda: os.readlink(s1, dir_fd=None))
        dfd = os.open(tmp, os.O_RDONLY)
        try:
            show("readlink dir_fd", lambda: os.readlink("s1", dir_fd=dfd))
        finally:
            os.close(dfd)
        show("readlink none", lambda: os.readlink())
        show("readlink two pos", lambda: os.readlink(s1, None))
        show("readlink kw bad", lambda: os.readlink(s1, bogus=1))
        show("readlink int", lambda: os.readlink(12345678))
        show("readlink None", lambda: os.readlink(None))
        show("readlink nul", lambda: os.readlink(s1 + "\0x"))
        show("readlink rel after chdir", lambda: (os.chdir(tmp), os.readlink("s1"))[1])
        os.chdir(tmp)
        # a long target (limit of a Linux symlink is PATH_MAX-1 = 4095 bytes on most file systems)
        for n in (1023, 1024, 1025, 2047, 2048, 3000, 4000):
            tgt = "x" * n
            try:
                os.symlink(tgt, P("long%d" % n))
            except OSError as e:
                print("long", n, "symlink", type(e).__name__, e.errno)
                continue
            r = os.readlink(P("long%d" % n))
            print("long", n, len(r), r == tgt, len(os.readlink(os.fsencode(P("long%d" % n)))))
        show("symlink 5000", lambda: os.symlink("y" * 5000, P("long5000")))

        # ---------------------------------------------------------------- utime
        print("== utime")
        u = P("u1"); open(u, "w").close()
        def times(p=u, follow=True):
            st = os.stat(p, follow_symlinks=follow)
            return st.st_atime_ns, st.st_mtime_ns
        show("utime times int", lambda: os.utime(u, (100, 200))); sp(lambda: (times(),))
        show("utime times float", lambda: os.utime(u, (100.5, 200.25))); sp(lambda: (times(),))
        show("utime times float tiny", lambda: os.utime(u, (1.000000001, 2.999999999))); sp(lambda: (times(),))
        show("utime times neg", lambda: os.utime(u, (-5, -6.5))); sp(lambda: (times(),))
        show("utime times float big", lambda: os.utime(u, (1e9 + 0.123456789, 1.6e9 + 0.987654321))); sp(lambda: (times(),))
        show("utime times pos+kw", lambda: os.utime(u, times=(7, 8))); sp(lambda: (times(),))
        show("utime ns", lambda: os.utime(u, ns=(123456789012, 987654321098))); sp(lambda: (times(),))
        show("utime ns exact", lambda: os.utime(u, ns=(1, 2))); sp(lambda: (times(),))
        show("utime ns big", lambda: os.utime(u, ns=(1700000000123456789, 1700000001987654321))); sp(lambda: (times(),))
        show("utime ns neg", lambda: os.utime(u, ns=(-1, -1000000001))); sp(lambda: (times(),))
        show("utime ns huge", lambda: os.utime(u, ns=(1 << 70, 0)))
        show("utime ns float", lambda: os.utime(u, ns=(1.5, 2)))
        show("utime ns not tuple", lambda: os.utime(u, ns=[1, 2]))
        show("utime ns len", lambda: os.utime(u, ns=(1, 2, 3)))
        show("utime times list", lambda: os.utime(u, [1, 2]))
        show("utime times len", lambda: os.utime(u, (1, 2, 3)))
        show("utime times str", lambda: os.utime(u, ("a", 2)))
        show("utime times str2", lambda: os.utime(u, "ab"))
        show("utime both", lambda: os.utime(u, (1, 2), ns=(1, 2)))
        show("utime times None", lambda: os.utime(u, None)); sp(lambda: (abs(times()[1] - times()[0]) < 10**9,))
        show("utime now", lambda: os.utime(u)); n0 = times()
        sp(lambda: (n0[0] > 10**18, n0[1] > 10**18))
        show("utime times=None kw", lambda: os.utime(u, times=None))
        show("utime ns=None", lambda: os.utime(u, ns=None))
        show("utime times None ns", lambda: os.utime(u, None, ns=(3, 4))); sp(lambda: (times(),))
        show("utime bytes", lambda: os.utime(os.fsencode(u), (11, 12))); sp(lambda: (times(),))
        show("utime pathlike", lambda: os.utime(__import__("pathlib").Path(u), (13, 14))); sp(lambda: (times(),))
        show("utime kw path", lambda: os.utime(path=u, times=(15, 16))); sp(lambda: (times(),))
        show("utime dir", lambda: os.utime(d1, (17, 18))); sp(lambda: (times(d1),))
        fsu = P("u\udce7s"); open(fsu, "w").close()
        show("utime surr", lambda: os.utime(fsu, (19, 20))); sp(lambda: (times(fsu),))
        show("utime surr bytes", lambda: os.utime(os.fsencode(fsu), (21, 22))); sp(lambda: (times(fsu),))
        show("utime missing", lambda: os.utime(P("nope"), (1, 2)))
        show("utime missing bytes", lambda: os.utime(os.fsencode(P("nope")), (1, 2)))
        show("utime missing surr", lambda: os.utime(P("n\udce7pe"), (1, 2)))
        show("utime lone surr", lambda: os.utime(P("n\ud800pe"), (1, 2)))
        show("utime missing now", lambda: os.utime(P("nope")))
        show("utime nul", lambda: os.utime(u + "\0x", (1, 2)))
        show("utime enotdir", lambda: os.utime(os.path.join(u, "x"), (1, 2)))
        show("utime path int", lambda: os.utime(12345678, (1, 2)))
        show("utime path None", lambda: os.utime(None, (1, 2)))
        show("utime none", lambda: os.utime())
        show("utime kw bad", lambda: os.utime(u, (1, 2), bogus=1))
        show("utime three pos", lambda: os.utime(u, (1, 2), None))
        show("utime dir_fd None", lambda: os.utime(u, (23, 24), dir_fd=None)); sp(lambda: (times(),))
        dfd = os.open(tmp, os.O_RDONLY)
        try:
            show("utime dir_fd", lambda: os.utime("u1", (25, 26), dir_fd=dfd)); sp(lambda: (times(),))
        finally:
            os.close(dfd)
        show("utime follow True", lambda: os.utime(u, (27, 28), follow_symlinks=True)); sp(lambda: (times(),))
        usl = P("u_sl"); os.symlink("u1", usl)
        show("utime symlink follows", lambda: os.utime(usl, (29, 30))); sp(lambda: (times(), times(usl, False)[1] != 30 * 10**9,))
        show("utime follow False", lambda: os.utime(usl, (31, 32), follow_symlinks=False)); sp(lambda: (times(), times(usl, False),))
        show("utime follow False ns", lambda: os.utime(usl, ns=(33, 34), follow_symlinks=False)); sp(lambda: (times(usl, False),))
        show("utime follow False now", lambda: os.utime(usl, follow_symlinks=False)); sp(lambda: (times(usl, False)[0] > 10**18,))
        show("utime dangling follow", lambda: os.utime(dl, (1, 2)))
        show("utime dangling nofollow", lambda: os.utime(dl, (1, 2), follow_symlinks=False))
        os.chdir(tmp)
        try:
            show("utime relative", lambda: os.utime("u1", (35, 36))); sp(lambda: (times(),))
            show("utime relative missing", lambda: os.utime("nope", (1, 2)))
        finally:
            os.chdir(tmp)
        # a Fraction / object with __index__ / int subclass
        class I(int): pass
        show("utime int subclass", lambda: os.utime(u, (I(37), I(38)))); sp(lambda: (times(),))
        class Ix:
            def __index__(self): return 39
        show("utime __index__", lambda: os.utime(u, (Ix(), Ix())))
        class Fl:
            def __float__(self): return 40.0
        show("utime __float__", lambda: os.utime(u, (Fl(), Fl())))
        show("utime ns __index__", lambda: os.utime(u, ns=(Ix(), Ix()))); sp(lambda: (times(),))
        show("utime nan", lambda: os.utime(u, (float("nan"), 1)))
        show("utime inf", lambda: os.utime(u, (float("inf"), 1)))
        show("utime bool", lambda: os.utime(u, (True, False))); sp(lambda: (times(),))

        # shutil pieces (use the six functions underneath)
        print("== shutil")
        src = P("cs"); open(src, "w").write("x"); os.chmod(src, 0o640); os.utime(src, ns=(1500000000123456789, 1600000000987654321))
        dst = P("cd"); open(dst, "w").write("y")
        show("copystat", lambda: shutil.copystat(src, dst)); sp(lambda: (mode(dst), times(dst),))
        tree = P("tree"); os.mkdir(tree); open(os.path.join(tree, "a"), "w").write("a"); os.symlink("a", os.path.join(tree, "l"))
        show("copytree symlinks", lambda: shutil.copytree(tree, P("tree2"), symlinks=True))
        sp(lambda: (sorted(os.listdir(P("tree2"))), os.readlink(os.path.join(P("tree2"), "l"))))
    finally:
        try:
            if sub is not None and os.path.exists(sub):
                os.chmod(sub, 0o700)
        except OSError:
            pass
        os.chdir(cwd0)
        shutil.rmtree(tmpb)
