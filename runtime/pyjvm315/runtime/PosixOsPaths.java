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
        fn(m, "chmod", (a, k) -> chmod(a, k));
        fn(m, "access", (a, k) -> access(a, k));
        fn(m, "link", (a, k) -> link(a, k));
        fn(m, "symlink", (a, k) -> symlink(a, k));
        fn(m, "readlink", (a, k) -> readlink(a, k));
        fn(m, "utime", (a, k) -> utime(a, k));
    }

    // ---- chmod, access, link, symlink, readlink, utime (ticket 20) -------------------------------------------------

    private static final int AT_SYMLINK_NOFOLLOW = 0x100, AT_EACCESS = 0x200, AT_SYMLINK_FOLLOW = 0x400;
    private static final MethodHandle FCHMODAT = PosixNative.fn("fchmodat", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT));
    private static final MethodHandle FACCESSAT = PosixNative.fn("faccessat", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT));
    private static final MethodHandle LINKAT = PosixNative.fn("linkat", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, JAVA_INT, ADDRESS, JAVA_INT));
    private static final MethodHandle SYMLINK = PosixNative.fn("symlink", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS));
    private static final MethodHandle READLINK = PosixNative.fn("readlink", FunctionDescriptor.of(JAVA_LONG, ADDRESS, ADDRESS, JAVA_LONG));
    private static final MethodHandle UTIMENSAT = PosixNative.fn("utimensat", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, ADDRESS, JAVA_INT));
    private static final int ENAMETOOLONG = 36, EOPNOTSUPP = 95;
    private static final long READLINK_MAX = 1L << 26;

    /** An argument converted as CPython's {@code int} clinic converter does: {@code __index__}, within a C int. */
    private static int cInt(Object o) {
        java.math.BigInteger b = BuiltinsExtra.rangeIndex(o);
        if (b.bitLength() > 31) throw new PyException("OverflowError", "Python int too large to convert to C int");
        return b.intValue();
    }

    /**
     * {@code path_t} with {@code allow_fd}: a descriptor as a path is not supported here (it keeps the TypeError the Java
     * versions gave); any other wrong type gets CPython's text, which names the integer form.
     */
    private static void pathArgFd(String func, String name, Object o) {
        Object u = NativeSubclass.unwrap(o);
        if (u instanceof Long || u instanceof java.math.BigInteger || u instanceof Boolean) return;
        if (u instanceof String || u instanceof PyBytes || (o instanceof PyInstance i && i.cls.lookupMethod("__fspath__") != null)) return;
        throw new PyException("TypeError", func + ": " + name + " should be string, bytes, os.PathLike or integer, not " + PyRuntime.typeName(o));
    }

    /** A path argument converted in CPython's order: type, then the encoding (a lone surrogate), then the NUL check. */
    private static Object pathFs(String func, String name, Object o, boolean allowFd) {
        if (allowFd) pathArgFd(func, name, o); else pathArg(func, name, o);
        Object fs = PosixModule.fspath(o);          // __fspath__ runs once; the result is also the filename of an OSError
        String s = checked(pstr(fs));
        if (s.indexOf('\0') >= 0) throw new PyException("ValueError", func + ": embedded null character in " + name);
        return fs;
    }

    /** The path text of an {@code os.fspath} result (bytes are decoded with surrogateescape). */
    private static String pstr(Object fs) {
        return fs instanceof PyBytes b ? Codecs.decode(b.data, "utf-8", "surrogateescape") : (String) fs;
    }

    /** {@code dir_fd} is not supported by these six: CPython's converter first (a bad type is a TypeError), then the refusal. */
    private static void noDirFdArg(String func, Object d) {
        if (d == null || d == ABSENT) return;
        dirFdArg(d);
        throw new PyException("NotImplementedError", "os." + func + ": dir_fd is not supported");
    }

    private static boolean flag(Object o, boolean dflt) { return o == ABSENT ? dflt : PyRuntime.truth(o); }

    private static MemorySegment cstr(Arena ar, String s) {
        byte[] b = Codecs.encode(s, "utf-8", "surrogateescape");
        MemorySegment p = ar.allocate(b.length + 1L);
        MemorySegment.copy(b, 0, p, JAVA_BYTE, 0, b.length);
        return p;
    }

    private static final String[] CHMOD_NAMES = {"path", "mode", "dir_fd", "follow_symlinks"};

    private static Object chmod(List<Object> a, Map<Object, Object> k) {
        Object[] v = bind("chmod", a, k, CHMOD_NAMES, 2, 2);
        Object f0 = pathFs("chmod", "path", v[0], true);
        String path = pstr(f0);
        int mode = cInt(v[1]);
        noDirFdArg("chmod", v[2]);
        boolean follow = flag(v[3], true);
        IoUtil.syncAll();
        PosixNative.Tl t = PosixNative.tl();
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment p = PosixFds.pathBytes(ar, "chmod", path);
            if ((int) FCHMODAT.invokeExact(t.cs, PosixFds.AT_FDCWD, p, mode, follow ? 0 : AT_SYMLINK_NOFOLLOW) != 0) {
                int e = PosixNative.errno(t.cs);
                if (!follow && e == EOPNOTSUPP)
                    throw new PyException("NotImplementedError", "chmod: follow_symlinks unavailable on this platform");
                throw err(e, f0, null);
            }
            return null;
        } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    private static final String[] ACCESS_NAMES = {"path", "mode", "dir_fd", "effective_ids", "follow_symlinks"};

    /** Never raises for a failing check: any failure of {@code faccessat} is {@code False}, as in CPython. */
    private static Object access(List<Object> a, Map<Object, Object> k) {
        Object[] v = bind("access", a, k, ACCESS_NAMES, 2, 2);
        String path = pstr(pathFs("access", "path", v[0], false));
        int mode = cInt(v[1]);
        noDirFdArg("access", v[2]);
        boolean eff = flag(v[3], false), follow = flag(v[4], true);
        IoUtil.syncAll();
        PosixNative.Tl t = PosixNative.tl();
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment p = PosixFds.pathBytes(ar, "access", path);
            int flags = (eff ? AT_EACCESS : 0) | (follow ? 0 : AT_SYMLINK_NOFOLLOW);
            return (int) FACCESSAT.invokeExact(t.cs, PosixFds.AT_FDCWD, p, mode, flags) == 0;
        } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    private static final String[] LINK_NAMES = {"src", "dst", "src_dir_fd", "dst_dir_fd", "follow_symlinks"};

    /**
     * {@code linkat(AT_FDCWD, src, AT_FDCWD, dst, flags)}. A source that is a symbolic link is followed by default from
     * 3.14 on (flag {@code AT_SYMLINK_FOLLOW}); 3.13 calls plain {@code link}, which links the symbolic link itself.
     */
    private static Object link(List<Object> a, Map<Object, Object> k) {
        Object[] v = bind("link", a, k, LINK_NAMES, 2, 2);
        Object f0 = pathFs("link", "src", v[0], false), f1 = pathFs("link", "dst", v[1], false);
        String src = pstr(f0), dst = pstr(f1);
        noDirFdArg("link", v[2]);
        noDirFdArg("link", v[3]);
        boolean follow = flag(v[4], true);
        int flags = follow && LangVersion.atLeast(3, 14) ? AT_SYMLINK_FOLLOW : 0;
        IoUtil.syncAll();
        PosixNative.Tl t = PosixNative.tl();
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment ps = PosixFds.pathBytes(ar, "link", src), pd = PosixFds.pathBytes(ar, "link", dst);
            if ((int) LINKAT.invokeExact(t.cs, PosixFds.AT_FDCWD, ps, PosixFds.AT_FDCWD, pd, flags) != 0)
                throw err(PosixNative.errno(t.cs), f0, f1);
            return null;
        } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    private static final String[] SYMLINK_NAMES = {"src", "dst", "target_is_directory", "dir_fd"};

    /** The target bytes are stored as given (never joined to the emulated working directory); only the link path is. */
    private static Object symlink(List<Object> a, Map<Object, Object> k) {
        Object[] v = bind("symlink", a, k, SYMLINK_NAMES, 3, 2);
        Object f0 = pathFs("symlink", "src", v[0], false), f1 = pathFs("symlink", "dst", v[1], false);
        String src = pstr(f0), dst = pstr(f1);
        if (v[2] != ABSENT) PyRuntime.truth(v[2]);        // target_is_directory only matters on Windows
        noDirFdArg("symlink", v[3]);
        IoUtil.syncAll();
        PosixNative.Tl t = PosixNative.tl();
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment ps = cstr(ar, src), pd = PosixFds.pathBytes(ar, "symlink", dst);
            if ((int) SYMLINK.invokeExact(t.cs, ps, pd) != 0)
                throw err(PosixNative.errno(t.cs), f0, f1);
            return null;
        } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    private static final String[] READLINK_NAMES = {"path", "dir_fd"};

    /** The buffer starts at 1024 bytes and doubles while the result fills it, so a long target is never truncated. */
    private static Object readlink(List<Object> a, Map<Object, Object> k) {
        Object[] v = bind("readlink", a, k, READLINK_NAMES, 1, 1);
        Object f0 = pathFs("readlink", "path", v[0], false);
        String path = pstr(f0);
        noDirFdArg("readlink", v[1]);
        boolean bytes = f0 instanceof PyBytes;
        PosixNative.Tl t = PosixNative.tl();
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment p = PosixFds.pathBytes(ar, "readlink", path);
            for (long size = 1024; ; size <<= 1) {
                MemorySegment buf = ar.allocate(size);
                long n = (long) READLINK.invokeExact(t.cs, p, buf, size);
                if (n < 0) throw err(PosixNative.errno(t.cs), f0, null);
                if (n >= size) {
                    if (size >= READLINK_MAX) throw err(ENAMETOOLONG, f0, null);
                    continue;
                }
                byte[] out = new byte[(int) n];
                MemorySegment.copy(buf, JAVA_BYTE, 0, out, 0, (int) n);
                return bytes ? new PyBytes(out) : Codecs.decode(out, "utf-8", "surrogateescape");
            }
        } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    private static final String[] UTIME_NAMES = {"path", "times", "ns", "dir_fd", "follow_symlinks"};
    private static final java.math.BigInteger BILLION = java.math.BigInteger.valueOf(1_000_000_000L);

    private static PyException timeRange() { return new PyException("OverflowError", "timestamp out of range for platform time_t"); }

    private static boolean hasIndex(Object o) {
        Object u = NativeSubclass.unwrap(o);
        return u instanceof Long || u instanceof java.math.BigInteger || u instanceof Boolean
            || (o instanceof PyInstance i && i.cls.lookupMethod("__index__") != null);
    }

    /** One element of {@code times}: seconds, floor-rounded to nanoseconds as {@code _PyTime_ObjectToTimespec} does. */
    private static void timesElement(long[] out, int slot, Object o) {
        Object u = NativeSubclass.unwrap(o);
        if (!(u instanceof Double)) {
            if (hasIndex(o)) {
                java.math.BigInteger b = BuiltinsExtra.rangeIndex(o);
                if (b.bitLength() > 63) throw timeRange();
                out[slot] = b.longValue(); out[slot + 1] = 0;
                return;
            }
            if (LangVersion.atLeast(3, 15) && o instanceof PyInstance i && i.cls.lookupMethod("__float__") != null) {
                Object f = PyRuntime.callMethod(o, "__float__", new Object[0]);
                if (!(NativeSubclass.unwrap(f) instanceof Double)) throw new PyException("TypeError", "__float__ returned non-float (type " + PyRuntime.typeName(f) + ")");
                u = NativeSubclass.unwrap(f);
            } else if (LangVersion.atLeast(3, 15)) throw new PyException("TypeError", "must be real number, not " + PyRuntime.typeName(o));
            else if (LangVersion.atLeast(3, 14)) throw new PyException("TypeError", "argument must be int or float, not " + PyRuntime.typeName(o));
            else throw new PyException("TypeError", "'" + PyRuntime.typeName(o) + "' object cannot be interpreted as an integer");
        }
        double d = (Double) u;
        if (Double.isNaN(d)) throw new PyException("ValueError", "Invalid value NaN (not a number)");
        double ip = d < 0 ? Math.ceil(d) : Math.floor(d);
        double fp = Math.floor((d - ip) * 1e9);
        if (fp >= 1e9) { fp -= 1e9; ip += 1.0; }
        else if (fp < 0) { fp += 1e9; ip -= 1.0; }
        if (!(ip >= -9.223372036854775808E18 && ip < 9.223372036854775808E18)) throw timeRange();
        out[slot] = (long) ip; out[slot + 1] = (long) fp;
    }

    /** One element of {@code ns}: an int, split into seconds and nanoseconds by {@code divmod} (floor). */
    private static void nsElement(long[] out, int slot, Object o) {
        Object u = NativeSubclass.unwrap(o);
        if (u instanceof Double) throw new PyException("TypeError", "'" + PyRuntime.typeName(o) + "' object cannot be interpreted as an integer");
        if (o instanceof PyInstance i && i.cls.lookupMethod("__divmod__") != null) {
            Object r = PyRuntime.callMethod(o, "__divmod__", new Object[]{1_000_000_000L});
            if (!(r instanceof PyTuple rt) || rt.items.size() != 2)
                throw new PyException("TypeError", PyRuntime.typeName(o) + ".__divmod__() must return a 2-tuple, not " + PyRuntime.typeName(r));
            java.math.BigInteger sec = BuiltinsExtra.rangeIndex(rt.items.get(0)), nsec = BuiltinsExtra.rangeIndex(rt.items.get(1));
            if (sec.bitLength() > 63) throw timeRange();
            if (nsec.bitLength() > 63) throw new PyException("OverflowError", "Python int too large to convert to C long");
            out[slot] = sec.longValue(); out[slot + 1] = nsec.longValue();
            return;
        }
        if (!(u instanceof Long || u instanceof java.math.BigInteger || u instanceof Boolean))
            throw new PyException("TypeError", "unsupported operand type(s) for divmod(): '" + PyRuntime.typeName(o) + "' and 'int'");
        java.math.BigInteger[] qr = BuiltinsExtra.rangeIndex(o).divideAndRemainder(BILLION);
        if (qr[1].signum() < 0) { qr[1] = qr[1].add(BILLION); qr[0] = qr[0].subtract(java.math.BigInteger.ONE); }
        if (qr[0].bitLength() > 63) throw timeRange();
        out[slot] = qr[0].longValue(); out[slot + 1] = qr[1].longValue();
    }

    private static Object utime(List<Object> a, Map<Object, Object> k) {
        Object[] v = bind("utime", a, k, UTIME_NAMES, 2, 1);
        Object f0 = pathFs("utime", "path", v[0], true);
        String path = pstr(f0);
        Object times = v[1], ns = v[2];
        noDirFdArg("utime", v[3]);
        boolean follow = flag(v[4], true);
        boolean haveTimes = times != ABSENT && times != null, haveNs = ns != ABSENT;
        long[] ts = null;
        if (haveTimes && haveNs) throw new PyException("ValueError", "utime: you may specify either 'times' or 'ns' but not both");
        if (haveTimes) {
            if (!(times instanceof PyTuple t) || t.items.size() != 2)
                throw new PyException("TypeError", "utime: 'times' must be either a tuple of two " + (LangVersion.atLeast(3, 15) ? "numbers" : "ints") + " or None");
            ts = new long[4];
            timesElement(ts, 0, t.items.get(0)); timesElement(ts, 2, t.items.get(1));
        } else if (haveNs) {
            if (!(ns instanceof PyTuple t) || t.items.size() != 2)
                throw new PyException("TypeError", "utime: 'ns' must be a tuple of two ints");
            ts = new long[4];
            nsElement(ts, 0, t.items.get(0)); nsElement(ts, 2, t.items.get(1));
        }
        IoUtil.syncAll();
        PosixNative.Tl t = PosixNative.tl();
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment p = PosixFds.pathBytes(ar, "utime", path), spec = MemorySegment.NULL;     // NULL: both times are now
            if (ts != null) {
                spec = ar.allocate(32, 8);
                for (int i = 0; i < 4; i++) spec.set(JAVA_LONG, 8L * i, ts[i]);
            }
            if ((int) UTIMENSAT.invokeExact(t.cs, PosixFds.AT_FDCWD, p, spec, follow ? 0 : AT_SYMLINK_NOFOLLOW) != 0)
                throw err(PosixNative.errno(t.cs), f0, null);
            return null;
        } catch (Throwable x) { throw PosixNative.rethrow(x); }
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
