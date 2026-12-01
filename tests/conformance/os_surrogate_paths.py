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
                print(label, type(e).__name__, e.encoding, repr(e.object), e.start, e.end, e.reason)
            else:
                print(label, type(e).__name__, clean(str(e)))
        else:
            print(label, "ok", r)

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
