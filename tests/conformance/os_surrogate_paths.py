import os
import shutil
import stat
import tempfile

# C1 ticket 2: POSIX paths with surrogateescape. File names that are not valid UTF-8 round-trip through mkdir, rmdir,
# unlink, rename, listdir and scandir (str gives lone surrogate escapes, bytes gives the raw bytes), and the errors carry
# the errno, the text and the filename that CPython gives. Everything happens in this case's own temporary directory.
print(os.name)

if os.name != "nt":
    tmp = tempfile.mkdtemp(prefix="pyjvm_c1t2_")
    tmpb = os.fsencode(tmp)
    cwd0 = os.getcwd()

    def clean(x):
        if isinstance(x, bytes):
            return x.replace(tmpb, b"<T>")
        return x.replace(tmp, "<T>")

    def show(label, f):
        try:
            r = f()
        except BaseException as e:
            if isinstance(e, OSError):
                print(label, type(e).__name__, e.errno, e.strerror, repr(clean(e.filename)), repr(clean(e.filename2)) if e.filename2 else None)
                print(label, "str", clean(str(e)))
            elif isinstance(e, UnicodeEncodeError):
                print(label, type(e).__name__, e.encoding, repr(clean(e.object)), e.start, e.end, e.reason)
            else:
                print(label, type(e).__name__, clean(str(e)))
        else:
            print(label, "ok", ascii(clean(r)) if isinstance(r, (str, bytes)) else r)

    created = []   # absolute paths to remove at the end, innermost first
    try:
        name = "a\udce7w\udcf0.dir"
        p = os.path.join(tmp, name)
        print(os.fsencode(name))
        print(os.mkdir(p))
        created.append(p)
        print(os.path.isdir(p), os.path.isfile(p), os.path.exists(p))
        print(os.listdir(tmp) == [name], ascii(os.listdir(tmp)))
        print(ascii(os.listdir(tmpb)))
        print(ascii(os.listdir(os.fsencode(tmp) + b"/")))

        for e in os.scandir(tmp):
            print(ascii(e.name), e.is_dir(), e.is_file(), e.is_symlink(), e.is_dir(follow_symlinks=False))
            print(ascii(clean(e.path)), ascii(clean(os.fspath(e))), ascii(repr(e)))
            print(stat.S_ISDIR(e.stat().st_mode), stat.S_ISDIR(e.stat(follow_symlinks=False).st_mode), e.inode() == os.stat(p).st_ino)
        for e in os.scandir(tmpb):
            print(ascii(e.name), ascii(clean(e.path)), e.is_dir(), ascii(repr(e)))
        with os.scandir(tmp + "/") as it:
            print([ascii(clean(e.path)) for e in it])

        # a bytes path that is not UTF-8 lists back as lone surrogates, and as the same bytes
        pb = tmpb + b"/\xff\xfe.d"
        print(os.mkdir(pb))
        created.append(os.fsdecode(pb))
        print(ascii(sorted(os.listdir(tmp))))
        print(ascii(sorted(os.listdir(tmpb))))
        print(os.path.isdir(pb), os.path.isdir(os.fsdecode(pb)))

        # modes and keyword forms
        q1 = os.path.join(tmp, "m700")
        q2 = os.path.join(tmp, "m755")
        os.mkdir(q1, 0o700)
        os.mkdir(path=q2, mode=0o755)
        created.extend([q1, q2])
        print(oct(stat.S_IMODE(os.stat(q1).st_mode)), oct(stat.S_IMODE(os.stat(q2).st_mode)))
        show("mkdir()", lambda: os.mkdir())
        show("mkdir dir_fd", lambda: os.mkdir(q1 + "x", dir_fd=None))
        created.append(q1 + "x")

        # errors
        show("mkdir again", lambda: os.mkdir(p))
        show("unlink missing", lambda: os.unlink(os.path.join(tmp, "nope")))
        show("remove dir", lambda: os.remove(p))
        show("unlink dir", lambda: os.unlink(p))
        show("rmdir missing", lambda: os.rmdir(os.path.join(tmp, "nope")))
        show("rename missing", lambda: os.rename(os.path.join(tmp, "nope"), os.path.join(tmp, "dst")))
        show("replace missing", lambda: os.replace(os.path.join(tmp, "nope"), os.path.join(tmp, "dst")))
        show("listdir missing", lambda: os.listdir(os.path.join(tmp, "nope")))
        show("scandir missing", lambda: os.scandir(os.path.join(tmp, "nope")))
        show("listdir missing bytes", lambda: os.listdir(os.path.join(tmpb, b"nope")))
        nul = os.path.join(tmp, "a\0b")
        show("mkdir nul", lambda: os.mkdir(nul))
        show("listdir nul", lambda: os.listdir(nul))
        show("scandir nul", lambda: os.scandir(nul))
        show("rmdir nul", lambda: os.rmdir(nul))
        show("mkdir None", lambda: os.mkdir(None))
        show("rmdir None", lambda: os.rmdir(None))
        show("rename None", lambda: os.rename(None, "x"))
        show("rename to None", lambda: os.rename("x", None))
        show("rmdir two args", lambda: os.rmdir(tmp, tmp))
        show("rename three args", lambda: os.rename("a", "b", "c"))

        # names java.nio cannot hold: the exception type only (chdir via nio is a known gap (plan 7);
        # chmod/access/utime move to libc in T20)
        badb = tmpb + b"/bad\xff"
        for label, f in (("chdir", lambda: os.chdir(badb)), ("chmod", lambda: os.chmod(badb, 0o600)),
                         ("utime", lambda: os.utime(badb, None))):
            try:
                f()
            except OSError as e:
                print(label, "bad bytes", type(e).__name__)
        print("access bad bytes", os.access(badb, os.F_OK))

        fpath = os.path.join(tmp, "plain.txt")
        with open(fpath, "w") as fh:
            fh.write("x")
        created.append(fpath)
        show("listdir file", lambda: os.listdir(fpath))
        show("scandir file", lambda: os.scandir(fpath))
        show("rmdir file", lambda: os.rmdir(fpath))
        show("rmdir nonempty", lambda: os.rmdir(tmp))
        for e in os.scandir(tmp):
            if e.name == "plain.txt":
                print(e.is_file(), e.is_dir(), e.is_symlink(), e.stat().st_size, ascii(repr(e)))

        # a lone surrogate that is not a surrogateescape byte cannot be encoded; a relative path keeps the position at 0
        os.chdir(tmp)
        try:
            show("lone surrogate mkdir", lambda: os.mkdir("\ud800"))
            show("lone surrogate listdir", lambda: os.listdir("\ud800"))
            show("lone surrogate unlink", lambda: os.unlink("x\ud800"))
            show("lone surrogate rename", lambda: os.rename("\ud800", "y"))
            # relative paths act in the working directory
            os.mkdir("rel.d")
            created.append(os.path.join(tmp, "rel.d"))
            print(os.path.isdir("rel.d"), os.path.isdir(os.path.join(tmp, "rel.d")))
            print("rel.d" in os.listdir(), "rel.d" in os.listdir("."), "rel.d" in [e.name for e in os.scandir()])
            print(sorted(e.path for e in os.scandir() if e.name == "rel.d"), sorted(e.path for e in os.scandir(".") if e.name == "rel.d"))
            os.rename("rel.d", "rel2.d")
            created[-1] = os.path.join(tmp, "rel2.d")
            print(os.path.isdir("rel2.d"), os.path.exists("rel.d"))
            os.rmdir("rel2.d")
            created.pop()
            print(os.path.exists("rel2.d"))
        finally:
            os.chdir(cwd0)

        # rename and replace of a surrogate-named directory, rmdir, unlink
        name2 = "b\udcffz.dir"
        p2 = os.path.join(tmp, name2)
        os.rename(p, p2)
        created[0] = p2
        print(os.path.isdir(p), os.path.isdir(p2), ascii(sorted(os.listdir(tmp))))
        p3 = os.path.join(tmp, "c\udc80.dir")
        os.replace(p2, p3)
        created[0] = p3
        print(os.path.isdir(p2), os.path.isdir(p3))
        sub = os.path.join(p3, "inner\udcfe.txt")
        with open(sub, "w") as fh:
            fh.write("hi")
        print(ascii(os.listdir(p3)), ascii(os.listdir(os.fsencode(p3))))
        print(sorted((ascii(clean(r)), ascii(sorted(d)), ascii(sorted(f))) for r, d, f in os.walk(tmp)))
        os.unlink(sub)
        print(ascii(os.listdir(p3)))
        os.rmdir(p3)
        created.pop(0)
        print(os.path.exists(p3))
        os.rmdir(pb)
        created.remove(os.fsdecode(pb))
        print(ascii(sorted(os.listdir(tmp))))

        # a tree with surrogate names removed in one call
        tree = os.path.join(tmp, "tree")
        os.makedirs(os.path.join(tree, "x\udce9y", "z"))
        with open(os.path.join(tree, "x\udce9y", "z", "f\udcf1"), "w") as fh:
            fh.write("1")
        with tempfile.TemporaryDirectory(dir=tmp) as td:
            os.mkdir(os.path.join(td, "t\udce1"))
        shutil.rmtree(tree)
        print(os.path.exists(tree))

        # ---- C1 ticket 20: chmod, access, link, symlink, readlink and utime on libc --------------------------------
        # A section of its own: every file lives under <tmp>/t20, the one directory whose mode is changed (to 0) is
        # restored in the finally below, and nothing outside the temporary directory is touched. Not run as root.
        sec = os.path.join(tmp, "t20")
        os.mkdir(sec)
        noperm = os.path.join(sec, "noperm")
        try:
            S = lambda n: os.path.join(sec, n)
            SB = lambda n: os.fsencode(os.path.join(sec, n))

            def sp(f):
                try:
                    print("  =", tuple(ascii(clean(v)) if isinstance(v, (str, bytes)) else v for v in f()))
                except BaseException as e:
                    print("  = RAISE", type(e).__name__, getattr(e, "errno", None))

            def mode(p, follow=True):
                return oct(stat.S_IMODE(os.stat(p, follow_symlinks=follow).st_mode))

            def tm(p, follow=True):
                st = os.stat(p, follow_symlinks=follow)
                return st.st_atime_ns, st.st_mtime_ns

            f1 = S("f1")
            open(f1, "w").close()
            fs = S("a\udce7w\udcf0.f")
            open(fs, "w").close()
            d1 = S("d1")
            os.mkdir(d1)
            PL = __import__("pathlib").Path

            print("== chmod")
            show("chmod pos", lambda: os.chmod(f1, 0o600)); sp(lambda: (mode(f1),))
            show("chmod kw", lambda: os.chmod(path=f1, mode=0o640)); sp(lambda: (mode(f1),))
            show("chmod bytes", lambda: os.chmod(os.fsencode(f1), 0o644)); sp(lambda: (mode(f1),))
            show("chmod pathlike", lambda: os.chmod(PL(f1), 0o604)); sp(lambda: (mode(f1),))
            show("chmod surr", lambda: os.chmod(fs, 0o600)); sp(lambda: (mode(fs),))
            show("chmod surr bytes", lambda: os.chmod(os.fsencode(fs), 0o640)); sp(lambda: (mode(fs),))
            show("chmod high bits", lambda: os.chmod(f1, 0o100644)); sp(lambda: (mode(f1),))
            show("chmod setuid bit", lambda: os.chmod(f1, 0o4644)); sp(lambda: (mode(f1),))
            show("chmod dir", lambda: os.chmod(d1, 0o755)); sp(lambda: (mode(d1),))
            show("chmod dir_fd None", lambda: os.chmod(f1, 0o600, dir_fd=None)); sp(lambda: (mode(f1),))
            show("chmod follow True", lambda: os.chmod(f1, 0o640, follow_symlinks=True)); sp(lambda: (mode(f1),))
            show("chmod follow False", lambda: os.chmod(f1, 0o600, follow_symlinks=False)); sp(lambda: (mode(f1),))
            chl = S("chl"); os.symlink(f1, chl)
            show("chmod symlink follow False", lambda: os.chmod(chl, 0o600, follow_symlinks=False)); sp(lambda: (mode(f1),))
            show("chmod symlink follow True", lambda: os.chmod(chl, 0o640)); sp(lambda: (mode(f1),))
            show("chmod dir_fd bad type", lambda: os.chmod(f1, 0o600, dir_fd="x"))
            show("chmod none", lambda: os.chmod())
            show("chmod one", lambda: os.chmod(f1))
            show("chmod three pos", lambda: os.chmod(f1, 0o600, None))
            show("chmod kw bad", lambda: os.chmod(f1, 0o600, bogus=1))
            show("chmod dup", lambda: os.chmod(f1, 0o600, path=f1))
            show("chmod mode str", lambda: os.chmod(f1, "x"))
            show("chmod mode float", lambda: os.chmod(f1, 1.5))
            show("chmod mode big", lambda: os.chmod(f1, 1 << 40))
            show("chmod path None", lambda: os.chmod(None, 0o600))
            show("chmod path nul", lambda: os.chmod(f1 + "\0x", 0o600))
            show("chmod missing", lambda: os.chmod(S("nope"), 0o600))
            show("chmod missing bytes", lambda: os.chmod(SB("nope"), 0o600))
            show("chmod missing surr", lambda: os.chmod(S("n\udce7pe"), 0o600))
            show("chmod lone surr", lambda: os.chmod(S("n\ud800pe"), 0o600))
            # no chmod("") row: the pre-T20 Java chmod resolved "" to the working directory and changed its mode
            show("chmod enotdir", lambda: os.chmod(os.path.join(f1, "x"), 0o600))

            # a permission failure inside this section's own directory (mode 0 on a directory made here; not root)
            os.mkdir(noperm)
            inner = os.path.join(noperm, "in")
            open(inner, "w").close()
            os.chmod(noperm, 0)
            show("chmod eacces", lambda: os.chmod(inner, 0o600))
            show("access eacces", lambda: os.access(inner, os.R_OK))
            show("link eacces", lambda: os.link(inner, S("lnk_x")))
            show("symlink eacces", lambda: os.symlink("t", inner + "2"))
            show("readlink eacces", lambda: os.readlink(inner))
            show("utime eacces", lambda: os.utime(inner, (1, 2)))
            os.chmod(noperm, 0o700)

            os.chdir(sec)
            try:
                show("chmod relative", lambda: os.chmod("f1", 0o600)); sp(lambda: (mode(f1),))
                show("chmod relative missing", lambda: os.chmod("nope", 0o600))
            finally:
                os.chdir(cwd0)

            print("== access")
            os.chmod(f1, 0o644)
            for label, m in (("F", os.F_OK), ("R", os.R_OK), ("W", os.W_OK), ("X", os.X_OK), ("RW", os.R_OK | os.W_OK),
                             ("RWX", os.R_OK | os.W_OK | os.X_OK), ("bad bits", 8), ("neg", -1)):
                show("access " + label, lambda: os.access(f1, m))
            os.chmod(f1, 0)
            show("access mode0 R", lambda: os.access(f1, os.R_OK))
            show("access mode0 F", lambda: os.access(f1, os.F_OK))
            os.chmod(f1, 0o755)
            show("access x on 755", lambda: os.access(f1, os.X_OK))
            show("access kw", lambda: os.access(path=f1, mode=os.R_OK))
            show("access bytes", lambda: os.access(os.fsencode(f1), os.R_OK))
            show("access pathlike", lambda: os.access(PL(f1), os.R_OK))
            show("access surr", lambda: os.access(fs, os.F_OK))
            show("access surr bytes", lambda: os.access(os.fsencode(fs), os.F_OK))
            show("access missing", lambda: os.access(S("nope"), os.F_OK))
            show("access missing surr", lambda: os.access(S("n\udce7pe"), os.F_OK))
            show("access lone surr", lambda: os.access(S("n\ud800pe"), os.F_OK))
            show("access enotdir", lambda: os.access(os.path.join(f1, "x"), os.F_OK))
            show("access nul", lambda: os.access(f1 + "\0x", os.F_OK))
            show("access dir_fd None", lambda: os.access(f1, os.R_OK, dir_fd=None))
            show("access eff False", lambda: os.access(f1, os.R_OK, effective_ids=False))
            show("access eff True", lambda: os.access(f1, os.R_OK, effective_ids=True))
            show("access follow True", lambda: os.access(f1, os.R_OK, follow_symlinks=True))
            show("access follow False", lambda: os.access(f1, os.R_OK, follow_symlinks=False))
            show("access none", lambda: os.access())
            show("access one", lambda: os.access(f1))
            show("access mode str", lambda: os.access(f1, "x"))
            show("access mode float", lambda: os.access(f1, 1.0))
            show("access mode big", lambda: os.access(f1, 1 << 40))
            show("access path int type", lambda: os.access(None, os.F_OK))
            show("access kw bad", lambda: os.access(f1, os.F_OK, bogus=1))
            show("access three pos", lambda: os.access(f1, os.F_OK, None))
            os.chdir(sec)
            try:
                show("access relative", lambda: os.access("f1", os.R_OK))
            finally:
                os.chdir(cwd0)
            dl = S("dangling")
            os.symlink("no_such_target", dl)
            show("access dangling", lambda: os.access(dl, os.F_OK))
            show("access dangling nofollow", lambda: os.access(dl, os.F_OK, follow_symlinks=False))

            print("== link")
            show("link pos", lambda: os.link(f1, S("l1"))); sp(lambda: (os.stat(f1).st_nlink,))
            show("link exists", lambda: os.link(f1, S("l1")))
            show("link missing", lambda: os.link(S("nope"), S("l2")))
            show("link missing bytes", lambda: os.link(SB("nope"), SB("l2")))
            show("link kw", lambda: os.link(src=f1, dst=S("l3"))); sp(lambda: (os.stat(f1).st_nlink,))
            show("link bytes", lambda: os.link(os.fsencode(f1), SB("l4")))
            show("link pathlike", lambda: os.link(PL(f1), PL(S("l5"))))
            show("link surr", lambda: os.link(fs, S("s\udce7l")))
            show("link surr bytes", lambda: os.link(os.fsencode(fs), SB("s\udce7l2")))
            sp(lambda: (ascii(sorted(n for n in os.listdir(sec) if n.startswith("s"))),))
            show("link surr missing", lambda: os.link(S("n\udce7pe"), S("l6")))
            show("link lone surr", lambda: os.link(S("n\ud800pe"), S("l6")))
            show("link follow True", lambda: os.link(f1, S("l7"), follow_symlinks=True))
            show("link follow False", lambda: os.link(f1, S("l8"), follow_symlinks=False))
            sl = S("sl_to_f1")
            os.symlink(f1, sl)
            show("link of symlink default", lambda: os.link(sl, S("l9"))); sp(lambda: (os.path.islink(S("l9")),))
            show("link of symlink follow True", lambda: os.link(sl, S("l10"), follow_symlinks=True)); sp(lambda: (os.path.islink(S("l10")),))
            show("link of symlink follow False", lambda: os.link(sl, S("l11"), follow_symlinks=False)); sp(lambda: (os.path.islink(S("l11")),))
            show("link dir_fd None", lambda: os.link(f1, S("l15"), src_dir_fd=None, dst_dir_fd=None))
            show("link dir_fd bad type", lambda: os.link(f1, S("l15x"), src_dir_fd="x"))
            show("link dir", lambda: os.link(d1, S("l16")))
            show("link none", lambda: os.link())
            show("link one", lambda: os.link(f1))
            show("link kw bad", lambda: os.link(f1, S("l17"), bogus=1))
            show("link src int type", lambda: os.link(None, S("l17")))
            show("link dst None", lambda: os.link(f1, None))
            show("link nul", lambda: os.link(f1 + "\0x", S("l17")))
            show("link nul dst", lambda: os.link(f1, S("l17") + "\0x"))
            os.chdir(sec)
            try:
                show("link relative", lambda: os.link("f1", "l18")); sp(lambda: (os.path.exists(S("l18")),))
                show("link relative missing", lambda: os.link("nope", "l19"))
            finally:
                os.chdir(cwd0)
            show("link enotdir", lambda: os.link(f1, os.path.join(f1, "x")))

            print("== symlink")
            s1 = S("s1")
            show("symlink pos", lambda: os.symlink("f1", s1)); sp(lambda: (os.readlink(s1), os.path.exists(s1)))
            show("symlink exists", lambda: os.symlink("f1", s1))
            show("symlink kw", lambda: os.symlink(src="f1", dst=S("s2"))); sp(lambda: (os.readlink(S("s2")),))
            show("symlink dangling", lambda: os.symlink("nope_target", S("s3")))
            sp(lambda: (os.readlink(S("s3")), os.path.exists(S("s3")), os.path.lexists(S("s3"))))
            show("symlink bytes", lambda: os.symlink(b"f1", SB("s4"))); sp(lambda: (os.readlink(S("s4")),))
            show("symlink pathlike", lambda: os.symlink(PL("f1"), PL(S("s5")))); sp(lambda: (os.readlink(S("s5")),))
            show("symlink surr target", lambda: os.symlink("t\udce7x", S("s6")))
            sp(lambda: (os.readlink(S("s6")), os.readlink(SB("s6"))))
            show("symlink surr link", lambda: os.symlink("f1", S("s\udce7l7"))); sp(lambda: (os.readlink(S("s\udce7l7")),))
            show("symlink non-utf8 bytes target", lambda: os.symlink(b"t\xffx", S("s8")))
            sp(lambda: (os.readlink(S("s8")), os.readlink(SB("s8"))))
            show("symlink lone surr target", lambda: os.symlink("t\ud800x", S("s9")))
            show("symlink lone surr link", lambda: os.symlink("f1", S("s\ud800l")))
            show("symlink abs target", lambda: os.symlink(f1, S("s10"))); sp(lambda: (os.readlink(S("s10")) == f1,))
            show("symlink tid False", lambda: os.symlink("d1", S("s11"), target_is_directory=False)); sp(lambda: (os.path.isdir(S("s11")),))
            show("symlink tid True", lambda: os.symlink("d1", S("s12"), target_is_directory=True)); sp(lambda: (os.path.isdir(S("s12")),))
            show("symlink tid pos", lambda: os.symlink("d1", S("s13"), True))
            show("symlink dir_fd None", lambda: os.symlink("f1", S("s15"), dir_fd=None))
            show("symlink empty target", lambda: os.symlink("", S("s16")))
            show("symlink none", lambda: os.symlink())
            show("symlink one", lambda: os.symlink("f1"))
            show("symlink kw bad", lambda: os.symlink("f1", S("s17"), bogus=1))
            show("symlink src type", lambda: os.symlink(None, S("s17")))
            show("symlink dst None", lambda: os.symlink("f1", None))
            show("symlink nul src", lambda: os.symlink("f1\0x", S("s17")))
            show("symlink nul dst", lambda: os.symlink("f1", S("s17") + "\0x"))
            show("symlink enoent parent", lambda: os.symlink("f1", S("nodir/s18")))
            # a relative target is stored as given: not joined to the working directory, not normalised
            sdir = S("rel")
            os.mkdir(sdir)
            try:
                os.chdir(sdir)
                show("symlink rel after chdir", lambda: os.symlink("../f1", "rl"))
                sp(lambda: (os.readlink("rl"), os.path.exists("rl")))
                show("symlink dotted", lambda: os.symlink("./x/../y", "rl2")); sp(lambda: (os.readlink("rl2"),))
                show("symlink trailing slash", lambda: os.symlink("d1/", "rl3")); sp(lambda: (os.readlink("rl3"),))
            finally:
                os.chdir(cwd0)

            print("== readlink")
            show("readlink pos", lambda: os.readlink(s1))
            show("readlink kw", lambda: os.readlink(path=s1))
            show("readlink bytes", lambda: os.readlink(os.fsencode(s1)))
            show("readlink pathlike", lambda: os.readlink(PL(s1)))
            show("readlink surr link", lambda: os.readlink(S("s\udce7l7")))
            show("readlink surr target", lambda: os.readlink(S("s6")))
            show("readlink surr target bytes", lambda: os.readlink(SB("s6")))
            show("readlink non-utf8 str", lambda: os.readlink(S("s8")))
            show("readlink non-utf8 bytes", lambda: os.readlink(SB("s8")))
            show("readlink notlink", lambda: os.readlink(f1))
            show("readlink dir", lambda: os.readlink(d1))
            show("readlink missing", lambda: os.readlink(S("nope")))
            show("readlink missing bytes", lambda: os.readlink(SB("nope")))
            show("readlink missing surr", lambda: os.readlink(S("n\udce7pe")))
            show("readlink lone surr", lambda: os.readlink(S("n\ud800pe")))
            show("readlink dangling", lambda: os.readlink(dl))
            show("readlink dir_fd None", lambda: os.readlink(s1, dir_fd=None))
            show("readlink none", lambda: os.readlink())
            show("readlink two pos", lambda: os.readlink(s1, None))
            show("readlink kw bad", lambda: os.readlink(s1, bogus=1))
            show("readlink None", lambda: os.readlink(None))
            show("readlink nul", lambda: os.readlink(s1 + "\0x"))
            os.chdir(sec)
            try:
                show("readlink relative", lambda: os.readlink("s1"))
            finally:
                os.chdir(cwd0)
            # targets around the 1024-byte first buffer and beyond (a Linux symlink holds at most 4095 bytes)
            for n in (1023, 1024, 1025, 2047, 2048, 3000, 4000):
                tgt = "x" * n
                os.symlink(tgt, S("long%d" % n))
                r = os.readlink(S("long%d" % n))
                print("long", n, len(r), r == tgt, len(os.readlink(SB("long%d" % n))))
            show("symlink 5000", lambda: os.symlink("y" * 5000, S("long5000")))

            print("== utime")
            u = S("u1")
            open(u, "w").close()
            show("utime times int", lambda: os.utime(u, (100, 200))); sp(lambda: (tm(u),))
            show("utime times float", lambda: os.utime(u, (100.5, 200.25))); sp(lambda: (tm(u),))
            show("utime times float tiny", lambda: os.utime(u, (1.000000001, 2.999999999))); sp(lambda: (tm(u),))
            show("utime times neg", lambda: os.utime(u, (-5, -6.5))); sp(lambda: (tm(u),))
            show("utime times float big", lambda: os.utime(u, (1e9 + 0.123456789, 1.6e9 + 0.987654321))); sp(lambda: (tm(u),))
            show("utime times kw", lambda: os.utime(u, times=(7, 8))); sp(lambda: (tm(u),))
            show("utime ns", lambda: os.utime(u, ns=(123456789012, 987654321098))); sp(lambda: (tm(u),))
            show("utime ns exact", lambda: os.utime(u, ns=(1, 2))); sp(lambda: (tm(u),))
            show("utime ns big", lambda: os.utime(u, ns=(1700000000123456789, 1700000001987654321))); sp(lambda: (tm(u),))
            show("utime ns neg", lambda: os.utime(u, ns=(-1, -1000000001))); sp(lambda: (tm(u),))
            show("utime ns huge", lambda: os.utime(u, ns=(1 << 70, 0)))
            show("utime ns float", lambda: os.utime(u, ns=(1.5, 2)))
            show("utime ns not tuple", lambda: os.utime(u, ns=[1, 2]))
            show("utime ns len", lambda: os.utime(u, ns=(1, 2, 3)))
            class TT(tuple): pass
            show("utime times tuple subclass", lambda: os.utime(u, TT((1, 2))))
            show("utime ns tuple subclass", lambda: os.utime(u, ns=TT((1, 2))))
            class DV(int):
                def __divmod__(self, other): return (5, 6)
            show("utime ns __divmod__ subclass", lambda: os.utime(u, ns=(DV(1), DV(2)))); sp(lambda: (tm(u),))
            class PI(int): pass
            show("utime ns int subclass", lambda: os.utime(u, ns=(PI(7000000008), PI(9000000010)))); sp(lambda: (tm(u),))
            class FS:
                n = 0
                def __fspath__(self):
                    FS.n += 1
                    return S("nope")
            show("chmod fspath once", lambda: os.chmod(FS(), 0o600)); sp(lambda: (FS.n,))
            FS.n = 0
            show("readlink fspath once", lambda: os.readlink(FS())); sp(lambda: (FS.n,))
            show("utime ns None", lambda: os.utime(u, ns=None))
            show("utime times list", lambda: os.utime(u, [1, 2]))
            show("utime times len", lambda: os.utime(u, (1, 2, 3)))
            show("utime times str", lambda: os.utime(u, ("a", 2)))
            show("utime both", lambda: os.utime(u, (1, 2), ns=(1, 2)))
            show("utime times None", lambda: os.utime(u, None))
            sp(lambda: (abs(tm(u)[1] - tm(u)[0]) < 10**9,))
            show("utime now", lambda: os.utime(u)); sp(lambda: (tm(u)[0] > 10**18, tm(u)[1] > 10**18))
            show("utime times None ns", lambda: os.utime(u, None, ns=(3, 4))); sp(lambda: (tm(u),))
            show("utime bytes", lambda: os.utime(os.fsencode(u), (11, 12))); sp(lambda: (tm(u),))
            show("utime pathlike", lambda: os.utime(PL(u), (13, 14))); sp(lambda: (tm(u),))
            show("utime kw path", lambda: os.utime(path=u, times=(15, 16))); sp(lambda: (tm(u),))
            show("utime dir", lambda: os.utime(d1, (17, 18))); sp(lambda: (tm(d1),))
            fsu = S("u\udce7s")
            open(fsu, "w").close()
            show("utime surr", lambda: os.utime(fsu, (19, 20))); sp(lambda: (tm(fsu),))
            show("utime surr bytes", lambda: os.utime(os.fsencode(fsu), (21, 22))); sp(lambda: (tm(fsu),))
            show("utime missing", lambda: os.utime(S("nope"), (1, 2)))
            show("utime missing bytes", lambda: os.utime(SB("nope"), (1, 2)))
            show("utime missing surr", lambda: os.utime(S("n\udce7pe"), (1, 2)))
            show("utime lone surr", lambda: os.utime(S("n\ud800pe"), (1, 2)))
            show("utime missing now", lambda: os.utime(S("nope")))
            # no utime("") / symlink(.., "") rows: the old Java versions resolved "" to the working directory
            show("utime nul", lambda: os.utime(u + "\0x", (1, 2)))
            show("utime enotdir", lambda: os.utime(os.path.join(u, "x"), (1, 2)))
            show("utime path None", lambda: os.utime(None, (1, 2)))
            show("utime none", lambda: os.utime())
            show("utime kw bad", lambda: os.utime(u, (1, 2), bogus=1))
            show("utime three pos", lambda: os.utime(u, (1, 2), None))
            show("utime dir_fd None", lambda: os.utime(u, (23, 24), dir_fd=None)); sp(lambda: (tm(u),))
            show("utime follow True", lambda: os.utime(u, (27, 28), follow_symlinks=True)); sp(lambda: (tm(u),))
            usl = S("u_sl")
            os.symlink("u1", usl)
            show("utime symlink follows", lambda: os.utime(usl, (29, 30))); sp(lambda: (tm(u),))
            show("utime follow False", lambda: os.utime(usl, (31, 32), follow_symlinks=False)); sp(lambda: (tm(u), tm(usl, False)))
            show("utime follow False ns", lambda: os.utime(usl, ns=(33, 34), follow_symlinks=False)); sp(lambda: (tm(usl, False),))
            show("utime follow False now", lambda: os.utime(usl, follow_symlinks=False)); sp(lambda: (tm(usl, False)[0] > 10**18,))
            show("utime dangling follow", lambda: os.utime(dl, (1, 2)))
            show("utime dangling nofollow", lambda: os.utime(dl, (1, 2), follow_symlinks=False))
            os.chdir(sec)
            try:
                show("utime relative", lambda: os.utime("u1", (35, 36))); sp(lambda: (tm(u),))
                show("utime relative missing", lambda: os.utime("nope", (1, 2)))
            finally:
                os.chdir(cwd0)

            class I(int):
                pass

            class Ix:
                def __index__(self):
                    return 39

            class Fl:
                def __float__(self):
                    return 40.0

            show("utime int subclass", lambda: os.utime(u, (I(37), I(38)))); sp(lambda: (tm(u),))
            show("utime __index__", lambda: os.utime(u, (Ix(), Ix()))); sp(lambda: (tm(u),))
            show("utime __float__", lambda: os.utime(u, (Fl(), Fl())))
            show("utime ns __index__", lambda: os.utime(u, ns=(Ix(), Ix())))
            show("utime nan", lambda: os.utime(u, (float("nan"), 1)))
            show("utime inf", lambda: os.utime(u, (float("inf"), 1)))
            show("utime bool", lambda: os.utime(u, (True, False))); sp(lambda: (tm(u),))

            print("== library users")
            cs, cd = S("cs"), S("cd")
            with open(cs, "w") as fh:
                fh.write("x")
            os.chmod(cs, 0o640)
            os.utime(cs, ns=(1500000000123456789, 1600000000987654321))
            with open(cd, "w") as fh:
                fh.write("y")
            shutil.copystat(cs, cd)
            print(mode(cd), tm(cd))
            tr = S("tree")
            os.mkdir(tr)
            with open(os.path.join(tr, "a"), "w") as fh:
                fh.write("a")
            os.symlink("a", os.path.join(tr, "l"))
            shutil.copytree(tr, S("tree2"), symlinks=True)
            print(sorted(os.listdir(S("tree2"))), os.readlink(os.path.join(S("tree2"), "l")))
            pt = PL(S("pl"))
            pt.touch()
            pt.chmod(0o600)
            lk = PL(S("pl_link"))
            lk.symlink_to("pl")
            print(mode(pt), lk.readlink() if hasattr(lk, "readlink") else os.readlink(lk), lk.is_symlink(), lk.resolve() == pt.resolve())
            with tempfile.TemporaryDirectory(dir=sec) as td:
                with open(os.path.join(td, "f"), "w") as fh:
                    fh.write("z")
                print(os.listdir(td))
        finally:
            os.chdir(cwd0)
            if os.path.exists(noperm):
                os.chmod(noperm, 0o700)
            shutil.rmtree(sec, ignore_errors=True)
            print(os.path.exists(sec))
    finally:
        os.chdir(cwd0)
        for c in reversed(created):
            try:
                if os.path.isdir(c):
                    os.rmdir(c)
                else:
                    os.unlink(c)
            except OSError:
                pass
        shutil.rmtree(tmp, ignore_errors=True)
        print(os.path.exists(tmp))
