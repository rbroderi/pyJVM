// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;
import static java.lang.foreign.ValueLayout.JAVA_LONG_UNALIGNED;
import static java.lang.foreign.ValueLayout.JAVA_SHORT_UNALIGNED;
import static pyjvm315.runtime.NativeTypes.*;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * The path functions of the {@code posix} module on kernel descriptors: {@code mkdir}, {@code rmdir}, {@code unlink},
 * {@code remove}, {@code rename}, {@code replace}, {@code listdir} and {@code scandir}, on libc and
 * {@code getdents64} instead of java.nio, so that a name that is not valid UTF-8 (a lone surrogate-escape code point
 * in a str, or any byte in a bytes path) round-trips as CPython's {@code os.fsencode}/{@code os.fsdecode} do. Paths go
 * through {@link PosixFds#pathBytes} (emulated working directory, surrogateescape, NUL check). Never loaded on Windows.
 */
final class PosixOsPaths {
    private PosixOsPaths() {}

    static final int DT_UNKNOWN = 0, DT_DIR = 4, DT_REG = 8, DT_LNK = 10;
    private static final int S_IFMT = 0170000, S_IFDIR = 0040000, S_IFREG = 0100000, S_IFLNK = 0120000;
    private static final int O_DIRECTORY = 0200000, O_CLOEXEC = 02000000;
    private static final int EINTR = 4, EIO = 5;
    private static final long SYS_GETDENTS64 = 217;
    private static final int DIRENT_BUF = 32768, DIRENT_NAME_OFFSET = 19;

    private static final Linker.Option VARIADIC1 = Linker.Option.firstVariadicArg(1);
    private static final Linker.Option VARIADIC2 = Linker.Option.firstVariadicArg(2);
    private static final MethodHandle MKDIR = PosixNative.fn("mkdir", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT));
    private static final MethodHandle RMDIR = PosixNative.fn("rmdir", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle UNLINK = PosixNative.fn("unlink", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle RENAME = PosixNative.fn("rename", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS));
    private static final MethodHandle OPEN = PosixNative.fn("open", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT), VARIADIC2);
    private static final MethodHandle CLOSE = PosixNative.fn("close", FunctionDescriptor.of(JAVA_INT, JAVA_INT));
    private static final MethodHandle SYSCALL = PosixNative.fn("syscall",
        FunctionDescriptor.of(JAVA_LONG, JAVA_LONG, JAVA_INT, ADDRESS, JAVA_LONG), VARIADIC1);

    static void install(PyModule m) {
        fn(m, "mkdir", (a, k) -> mkdir(a, k));
        fn(m, "rmdir", (a, k) -> remove("rmdir", RMDIR, a, k));
        fn(m, "unlink", (a, k) -> remove("unlink", UNLINK, a, k));
        fn(m, "remove", (a, k) -> remove("remove", UNLINK, a, k));
        fn(m, "rename", (a, k) -> rename("rename", a, k));
        fn(m, "replace", (a, k) -> rename("replace", a, k));
        fn(m, "listdir", (a, k) -> listdir(a, k));
        fn(m, "scandir", (a, k) -> scandir(a, k));
        fn(m, "mkfifo", (a, k) -> mkfifo(a, k));
    }

    // ---- mkfifo -------------------------------------------------------------------------------------------------

    /** CPython's {@code dir_fd_converter}: an int or an object with {@code __index__}, within the range of a C int. */
    private static int dirFdArg(Object o) {
        java.math.BigInteger b;
        try { b = BuiltinsExtra.rangeIndex(o); }
        catch (PyException e) {
            if (e.typeName.equals("TypeError")) throw new PyException("TypeError", "argument should be integer or None, not " + PyRuntime.typeName(o));
            throw e;
        }
        if (b.bitLength() > 31) throw new PyException("OverflowError", b.signum() > 0 ? "fd is greater than maximum" : "fd is less than minimum");
        return b.intValue();
    }

    private static final String[] MKFIFO_NAMES = {"path", "mode", "dir_fd"};
    private static final MethodHandle MKFIFOAT = PosixNative.fn("mkfifoat", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, JAVA_INT));

    /**
     * {@code mkfifo(path, mode=0o666, *, dir_fd=None)} on libc {@code mkfifoat}. With {@code dir_fd=None} the call uses
     * {@code AT_FDCWD} and the emulated working directory; an integer {@code dir_fd} is passed through and the path is not
     * joined to the emulated directory. The errors carry no filename (as CPython's).
     */
    private static Object mkfifo(List<Object> a, Map<Object, Object> k) {
        Object[] v = bind("mkfifo", a, k, MKFIFO_NAMES, 2, 1);
        pathArg("mkfifo", "path", v[0]);
        // CPython converts the arguments in order: path (with its NUL check), mode, dir_fd
        String path = checked(PosixModule.pathString(v[0]));
        if (path.indexOf('\0') >= 0) throw new PyException("ValueError", "mkfifo: embedded null character in path");
        int mode = v[1] == ABSENT ? 0666 : PosixFds.cfd(PosixFiles.fd(v[1]));
        int dirFd = PosixFds.AT_FDCWD;
        boolean viaDirFd = false;
        if (v[2] != null && v[2] != ABSENT) { dirFd = dirFdArg(v[2]); viaDirFd = true; }
        IoUtil.syncAll();
        PosixNative.Tl t = PosixNative.tl();
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment p;
            if (viaDirFd) {
                byte[] b = Codecs.encode(path, "utf-8", "surrogateescape");
                p = ar.allocate(b.length + 1L);
                MemorySegment.copy(b, 0, p, JAVA_BYTE, 0, b.length);
            } else p = PosixFds.pathBytes(ar, "mkfifo", path);
            while (true) {
                int r = (int) MKFIFOAT.invokeExact(t.cs, dirFd, p, mode);
                if (r == 0) return null;
                int e = PosixNative.errno(t.cs);
                if (e != EINTR) throw PosixNative.osError(e, null);
                SignalModule.dispatchPending();
            }
        } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    // ---- arguments ----------------------------------------------------------------------------------------

    /**
     * Argument Clinic's binding for {@code func(names[0], names[1], ..., *, kwonly...)}: the first {@code nPos} names may
     * be given by position or by keyword, the rest by keyword only. Returns the values (null when not given).
     */
    private static Object[] bind(String func, List<Object> a, Map<Object, Object> k, String[] names, int nPos, int nRequired) {
        if (a.size() > nPos) throw new PyException("TypeError", func + "() takes " + (nPos == nRequired ? "exactly " : "at most ") + nPos + " positional argument" + (nPos == 1 ? "" : "s") + " (" + a.size() + " given)");
        Object[] v = new Object[names.length];
        java.util.Arrays.fill(v, ABSENT);
        for (int i = 0; i < a.size(); i++) v[i] = a.get(i);
        for (Map.Entry<Object, Object> e : k.entrySet()) {
            int i = java.util.Arrays.asList(names).indexOf(e.getKey());
            if (i < 0) throw new PyException("TypeError", func + "() got an unexpected keyword argument '" + e.getKey() + "'");
            if (i < a.size()) throw new PyException("TypeError", "argument for " + func + "() given by name ('" + names[i] + "') and position (" + (i + 1) + ")");
            v[i] = e.getValue();
        }
        for (int i = 0; i < nRequired; i++)
            if (v[i] == ABSENT)
                throw new PyException("TypeError", func + "() missing required argument '" + names[i] + "' (pos " + (i + 1) + ")");
        return v;
    }

    /** Marks an argument that was not supplied (None is a value that was supplied). */
    private static final Object ABSENT = new Object();

    /** A path argument as {@code PosixModule.fspath} accepts it; anything else is CPython's path_t TypeError. */
    private static Object pathArg(String func, String name, Object o) {
        Object u = NativeSubclass.unwrap(o);
        if (u instanceof String || u instanceof PyBytes || (o instanceof PyInstance i && i.cls.lookupMethod("__fspath__") != null)) return o;
        throw new PyException("TypeError", func + ": " + name + " should be string, bytes or os.PathLike, not " + PyRuntime.typeName(o));
    }

    private static void noDirFd(String func, Object... dirFds) {
        for (Object d : dirFds) if (d != null && d != ABSENT) throw new PyException("NotImplementedError", "os." + func + ": dir_fd is not supported");
    }

    /**
     * CPython's UnicodeEncodeError names the position in the path as given; {@link PosixFds#pathBytes} encodes the path
     * after joining it to the emulated working directory, which would shift the position. Encoding the argument first
     * (only when it holds a surrogate) raises the error from the caller's own string.
     */
    private static String checked(String path) {
        for (int i = 0; i < path.length(); i++)
            if (Character.isSurrogate(path.charAt(i))) { Codecs.encode(path, "utf-8", "surrogateescape"); break; }
        return path;
    }

    /** What CPython stores as {@code filename}: the path after {@code os.fspath} (str or bytes). */
    private static Object fname(Object path) { return PosixModule.fspath(path); }

    private static PyException err(int errno, Object filename, Object filename2) {
        LinkedHashMap<String, Object> attrs = new LinkedHashMap<>();
        String text = PosixNative.strerror(errno);
        attrs.put("errno", (long) errno); attrs.put("strerror", text); attrs.put("filename", filename);
        if (filename2 != null) attrs.put("filename2", filename2);
        return new PyException(ErrnoModule.osErrorType(errno), new PyExcArgs(tuple((long) errno, text), null, attrs));
    }

    // ---- mkdir, rmdir, unlink, rename -----------------------------------------------------------------------

    private static final String[] MKDIR_NAMES = {"path", "mode", "dir_fd"};

    private static Object mkdir(List<Object> a, Map<Object, Object> k) {
        Object[] v = bind("mkdir", a, k, MKDIR_NAMES, 2, 1);
        pathArg("mkdir", "path", v[0]);
        long mode = v[1] == ABSENT ? 0777 : PosixFiles.fd(v[1]);
        noDirFd("mkdir", v[2]);
        String path = checked(PosixModule.pathString(v[0]));
        int cmode = PosixFds.cfd(mode);
        IoUtil.syncAll();
        Calls.call(MKDIR, "mkdir", path, null, fname(v[0]), null, cmode);
        return null;
    }

    private static final String[] REMOVE_NAMES = {"path", "dir_fd"};

    private static Object remove(String func, MethodHandle h, List<Object> a, Map<Object, Object> k) {
        Object[] v = bind(func, a, k, REMOVE_NAMES, 1, 1);
        pathArg(func, "path", v[0]);
        noDirFd(func, v[1]);
        String path = checked(PosixModule.pathString(v[0]));
        IoUtil.syncAll();
        Calls.call(h, func, path, null, fname(v[0]), null, 0);
        return null;
    }

    private static final String[] RENAME_NAMES = {"src", "dst", "src_dir_fd", "dst_dir_fd"};

    private static Object rename(String func, List<Object> a, Map<Object, Object> k) {
        Object[] v = bind(func, a, k, RENAME_NAMES, 2, 2);
        pathArg(func, "src", v[0]);
        pathArg(func, "dst", v[1]);
        noDirFd(func, v[2], v[3]);
        String src = checked(PosixModule.pathString(v[0])), dst = checked(PosixModule.pathString(v[1]));
        IoUtil.syncAll();
        Calls.call(RENAME, func, src, dst, fname(v[0]), fname(v[1]), 0);
        return null;
    }

    /** One libc call on one or two paths; errno is read from the captured state after a failing return only. */
    private static final class Calls {
        static void call(MethodHandle h, String func, String path, String path2, Object name, Object name2, int mode) {
            PosixNative.Tl t = PosixNative.tl();
            try (Arena ar = Arena.ofConfined()) {
                MemorySegment p = PosixFds.pathBytes(ar, func, path);
                int r;
                if (path2 != null) r = (int) h.invokeExact(t.cs, p, PosixFds.pathBytes(ar, func, path2));
                else if (h == MKDIR) r = (int) h.invokeExact(t.cs, p, mode);
                else r = (int) h.invokeExact(t.cs, p);
                if (r != 0) throw err(PosixNative.errno(t.cs), name, name2);
            } catch (Throwable x) { throw PosixNative.rethrow(x); }
        }
    }

    // ---- listdir, scandir -------------------------------------------------------------------------------------

    /** One record of {@code getdents64}, name copied out of the buffer. */
    private record Raw(byte[] name, int dtype, long ino) {}

    /** The state of a {@code posix.DirEntry} on kernel descriptors. */
    static final class Entry {
        final String name, full;
        final boolean bytes;
        final int dtype;
        final long ino;
        Entry(String name, String full, boolean bytes, int dtype, long ino) {
            this.name = name; this.full = full; this.bytes = bytes; this.dtype = dtype; this.ino = ino;
        }
    }

    private static final String[] LIST_NAMES = {"path"};

    /** The directory read of both functions: {@code .} and {@code ..} are skipped; the kernel's order is kept. */
    private static List<Raw> readDir(String func, String path, Object filename) {
        PosixNative.Tl t = PosixNative.tl();
        int fd;
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment p = PosixFds.pathBytes(ar, func, path);
            while (true) {
                try { fd = (int) OPEN.invokeExact(t.cs, p, O_DIRECTORY | O_CLOEXEC, 0); } catch (Throwable x) { throw PosixNative.rethrow(x); }
                if (fd >= 0) break;
                int e = PosixNative.errno(t.cs);
                if (e != EINTR) throw err(e, filename, null);
                SignalModule.dispatchPending();
            }
        }
        // the descriptor is raw: never adopted, never visible to Python, closed on every path
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment buf = ar.allocate(DIRENT_BUF, 8);
            ArrayList<Raw> out = new ArrayList<>();
            while (true) {
                long n;
                try { n = (long) SYSCALL.invokeExact(t.cs, SYS_GETDENTS64, fd, buf, (long) DIRENT_BUF); } catch (Throwable x) { throw PosixNative.rethrow(x); }
                if (n < 0) {
                    int e = PosixNative.errno(t.cs);
                    if (e == EINTR) { SignalModule.dispatchPending(); continue; }
                    throw err(e, filename, null);
                }
                if (n == 0) return out;
                long off = 0;
                while (off < n) {
                    if (off + DIRENT_NAME_OFFSET + 1 > n) throw err(EIO, filename, null);
                    int reclen = buf.get(JAVA_SHORT_UNALIGNED, off + 16) & 0xffff;
                    if (reclen < DIRENT_NAME_OFFSET + 1 || off + reclen > n) throw err(EIO, filename, null);
                    long end = off + DIRENT_NAME_OFFSET;
                    while (end < off + reclen && buf.get(JAVA_BYTE, end) != 0) end++;
                    if (end == off + reclen) throw err(EIO, filename, null);      // no terminating NUL inside the record
                    int len = (int) (end - (off + DIRENT_NAME_OFFSET));
                    byte[] name = new byte[len];
                    MemorySegment.copy(buf, JAVA_BYTE, off + DIRENT_NAME_OFFSET, name, 0, len);
                    boolean dots = len == 1 && name[0] == '.' || len == 2 && name[0] == '.' && name[1] == '.';
                    if (!dots) out.add(new Raw(name, buf.get(JAVA_BYTE, off + 18) & 0xff, buf.get(JAVA_LONG_UNALIGNED, off)));
                    off += reclen;
                }
            }
        } finally {
            try { int r = (int) CLOSE.invokeExact(t.cs, fd); } catch (Throwable x) { throw PosixNative.rethrow(x); }
        }
    }

    private static Object listdir(List<Object> a, Map<Object, Object> k) {
        Object[] v = bind("listdir", a, k, LIST_NAMES, 1, 0);
        IoUtil.syncAll();
        Object f = v[0] == null || v[0] == ABSENT ? null : PosixModule.fspath(v[0]);
        String path = f == null ? "." : checked(PosixModule.pathString(f));
        boolean bytes = f instanceof PyBytes;
        ArrayList<Object> out = new ArrayList<>();
        for (Raw r : readDir("listdir", path, f == null ? (Object) "." : f))
            out.add(bytes ? new PyBytes(r.name) : Codecs.decode(r.name, "utf-8", "surrogateescape"));
        return out;
    }

    private static Object scandir(List<Object> a, Map<Object, Object> k) {
        Object[] v = bind("scandir", a, k, LIST_NAMES, 1, 0);
        IoUtil.syncAll();
        Object f = v[0] == null || v[0] == ABSENT ? null : PosixModule.fspath(v[0]);
        String path = f == null ? "." : checked(PosixModule.pathString(f));
        boolean bytes = f instanceof PyBytes;
        // the entry's path joins the argument and the name as CPython does: none after a separator
        String prefix = f == null || !path.endsWith("/") ? path + "/" : path;
        ArrayList<Object> entries = new ArrayList<>();
        for (Raw r : readDir("scandir", path, f == null ? (Object) "." : f)) {
            String name = Codecs.decode(r.name, "utf-8", "surrogateescape");
            entries.add(newInstance(PosixFiles.dirEntryClass, new Entry(name, prefix + name, bytes, r.dtype, r.ino)));
        }
        return newInstance(PosixFiles.scandirClass, entries.iterator());
    }

    // ---- DirEntry on kernel descriptors -------------------------------------------------------------------------

    private static Entry entry(Object self) { return state(self, Entry.class, "posix.DirEntry"); }

    private static Object text(Entry e, String s) { return e.bytes ? new PyBytes(Codecs.encode(s, "utf-8", "surrogateescape")) : s; }

    /** {@code st_mode} of the entry, or -1 when the file is gone (only a FileNotFoundError is swallowed, as CPython does). */
    private static long modeOf(Entry e, boolean follow) {
        try {
            return (Long) ((PyInstance) PosixModule.stat(e.full, follow)).fields.get("st_mode");
        } catch (PyException x) {
            if (x.typeName.equals("FileNotFoundError")) return -1;
            throw x;
        }
    }

    private static boolean isType(Entry e, boolean follow, int dtype, int fmt) {
        if (e.dtype == DT_UNKNOWN || (e.dtype == DT_LNK && follow)) {
            long mode = modeOf(e, follow);
            return mode >= 0 && (mode & S_IFMT) == fmt;
        }
        return e.dtype == dtype;
    }

    static Object deIsDir(Object self, Object follow) { return isType(entry(self), PyRuntime.truth(follow), DT_DIR, S_IFDIR); }
    static Object deIsFile(Object self, Object follow) { return isType(entry(self), PyRuntime.truth(follow), DT_REG, S_IFREG); }

    static Object deIsSymlink(Object self) {
        Entry e = entry(self);
        if (e.dtype != DT_UNKNOWN) return e.dtype == DT_LNK;
        long mode = modeOf(e, false);
        return mode >= 0 && (mode & S_IFMT) == S_IFLNK;
    }

    static Object deStat(Object self, Object follow) { return PosixModule.stat(entry(self).full, PyRuntime.truth(follow)); }
    static Object deInode(Object self) { return entry(self).ino; }
    static Object deName(Object self) { Entry e = entry(self); return text(e, e.name); }
    static Object dePath(Object self) { Entry e = entry(self); return text(e, e.full); }
    static Object deRepr(Object self) { Entry e = entry(self); return "<DirEntry " + PyRuntime.pyRepr(text(e, e.name)) + ">"; }
}
