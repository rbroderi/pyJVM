// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.JAVA_BYTE;

import java.lang.foreign.MemorySegment;
import java.lang.ref.Cleaner;
import java.lang.ref.WeakReference;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.NoSuchElementException;
import java.util.function.Supplier;

/**
 * The {@code mmap} module (CPython's {@code Modules/mmapmodule.c}, per lane): the {@code mmap.mmap} type, OS-neutral; the
 * mapping itself is made and changed by {@link MmapOs} ({@link PosixMmap} or {@link WindowsMmap}) with the OS calls
 * through FFM. The mapped memory is a {@link MemorySegment} reinterpreted to the mapped length, held by a {@link Res}
 * with the descriptor or handles; a Cleaner releases a {@code Res} whose map was never closed. Every read and write of
 * the memory runs under the lock of its {@code Res}, after Java checks that the map is open and that the range lies
 * inside the current size: a wrong index is an IndexError or ValueError, never a fault.
 *
 * <p>Arguments are converted before the lock is taken (a conversion may run Python code, which may close or resize the
 * map: CPython's {@code test_mmap_closed_by_int_scenarios} and the resize reentrancy tests); the checks that follow see
 * the state as it is afterwards. A buffer export ({@code memoryview(m)}, any consumer of {@code __buffer__}) is recorded
 * weakly as {@link PyByteArray} records its exports: while one lives the map can be neither closed nor resized, so no
 * view taken earlier can reach unmapped memory (its reads go through the same checks anyway).
 *
 * <p>A file truncated under a live mapping faults when the lost pages are touched. On Linux that is SIGBUS, which ends
 * the JVM as it ends CPython; no handler is installed. On Windows the JVM's own handler reports the access violation.
 */
final class MmapModule {
    private MmapModule() {}

    static final String ME = MmapModule.class.getName();
    static final int ACCESS_DEFAULT = 0, ACCESS_READ = 1, ACCESS_WRITE = 2, ACCESS_COPY = 3;
    private static final long MAX_BYTES = Integer.MAX_VALUE - 8;

    private static final Supplier<MmapOs> WINDOWS_OS = () -> new WindowsMmap();
    private static final Supplier<MmapOs> POSIX_OS = () -> new PosixMmap();
    /** The OS half, chosen once (R4: the platform class is named only inside a lambda body). */
    static final MmapOs OS = (ImportSupport.WINDOWS ? WINDOWS_OS : POSIX_OS).get();

    private static final Cleaner CLEANER = Cleaner.create(r -> {
        Thread t = new Thread(r, "pyjvm-mmap-cleaner");
        t.setDaemon(true);
        return t;
    });

    static volatile PyClass mmapC;

    // ---- native state -----------------------------------------------------------------------------------------------

    /**
     * The OS resources of one map, and nothing else (the Cleaner action holds it). Its monitor is the map's lock: every
     * field changes, and the memory is read or written, only while it is held. {@code seg} and {@code size} change
     * together (resize).
     */
    static final class Res implements Runnable {
        final MmapOs os;
        /** The mapped view, reinterpreted to {@link #size} bytes; null once unmapped. */
        MemorySegment seg;
        long size;
        /** POSIX: the duplicated descriptor, -1 when none (anonymous, {@code trackfd=False}, closed). */
        int fd = -1;
        /** Windows: the file-mapping handle, 0 when none. */
        long map;
        /** Windows: the duplicated file handle, -1 ({@code INVALID_HANDLE_VALUE}) when none. */
        long file = -1;

        Res(MmapOs os) { this.os = os; }

        /** The Cleaner's action (the state was collected): no Python code runs. */
        @Override public void run() {
            synchronized (this) {
                os.release(this);
            }
        }
    }

    /** One {@code mmap.mmap} object's state (in {@code NativeTypes.STATE}); every mutable field is guarded by {@code res}. */
    static final class State {
        final Res res;
        final long offset;
        final int access;
        final boolean trackfd;
        /** POSIX: the {@code mmap(2)} flags (MAP_ANONYMOUS, MAP_PRIVATE); 0 on Windows. */
        final int flags;
        /** Windows: the tag name, or null. */
        final String tagname;
        long pos;
        private Ro source;
        /** The live exports: each view {@code __buffer__} returned, held weakly; it ends when released or collected. */
        private final ArrayList<WeakReference<PyMemoryView>> exports = new ArrayList<>(0);

        State(Res res, long offset, int access, boolean trackfd, int flags, String tagname) {
            this.res = res; this.offset = offset; this.access = access; this.trackfd = trackfd; this.flags = flags; this.tagname = tagname;
        }

        /** The byte source of the exported views (read-only for ACCESS_READ, as CPython's {@code PyBuffer_FillInfo}). */
        Ro source() {
            if (source == null) source = access == ACCESS_READ ? new Ro(this) : new Rw(this);
            return source;
        }
    }

    /** The byte source behind the exported views: each access takes the lock and checks the map and the index first. */
    static class Ro implements PyByteSequence {
        final State s;

        Ro(State s) { this.s = s; }

        @Override public int byteSize() {
            synchronized (s.res) {
                checkValid(s);
                if (s.res.size > Integer.MAX_VALUE) throw tooLargeForBuffer();
                return (int) s.res.size;
            }
        }

        @Override public int unsignedAt(int index) {
            synchronized (s.res) {
                checkValid(s);
                if (index < 0 || index >= s.res.size) throw indexError();
                return s.res.seg.get(JAVA_BYTE, index) & 0xFF;
            }
        }

        @Override public byte[] toByteArray() {
            synchronized (s.res) {
                checkValid(s);
                return copyOut(s.res, 0, s.res.size);
            }
        }

        @Override public Iterator<Object> iterator() {
            return new Iterator<>() {
                int i;
                @Override public boolean hasNext() {
                    synchronized (s.res) {
                        checkValid(s);
                        return i < s.res.size;
                    }
                }
                @Override public Object next() {
                    if (!hasNext()) throw new NoSuchElementException();
                    return (long) unsignedAt(i++);
                }
            };
        }
    }

    /** The source of a writable map's views. */
    static final class Rw extends Ro implements PyWritableBytes {
        Rw(State s) { super(s); }

        @Override public void setUnsigned(int index, int value) {
            synchronized (s.res) {
                checkValid(s);
                if (index < 0 || index >= s.res.size) throw indexError();
                s.res.seg.set(JAVA_BYTE, index, (byte) value);
            }
        }
    }

    // ---- module -----------------------------------------------------------------------------------------------------

    static synchronized PyModule create() {
        PyModule m = new PyModule("mmap", ME);
        m.attrs.put("__doc__", null);
        m.attrs.put("error", PyRuntime.builtinType("OSError"));
        mmapC = type();
        m.attrs.put("mmap", mmapC);
        m.attrs.put("PAGESIZE", OS.pageSize());
        m.attrs.put("ALLOCATIONGRANULARITY", OS.granularity());
        m.attrs.put("ACCESS_DEFAULT", (long) ACCESS_DEFAULT);
        m.attrs.put("ACCESS_READ", (long) ACCESS_READ);
        m.attrs.put("ACCESS_WRITE", (long) ACCESS_WRITE);
        m.attrs.put("ACCESS_COPY", (long) ACCESS_COPY);
        OS.constants(m);
        return m;
    }

    private static PyClass type() {
        PyClass cls = NativeTypes.define("mmap", "mmap", null);
        Class<?> c = MmapModule.class;
        PyRuntime.classAddMethodEx(cls, "__new__", c, "mNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(cls, "__new__", cls.methods.get("__new__").function);
        List<String[]> methods = new ArrayList<>(Arrays.asList(new String[][]{
            {"close", "mClose"}, {"find", "mFind"}, {"rfind", "mRfind"}, {"flush", "mFlush"}, {"move", "mMove"},
            {"read", "mRead"}, {"read_byte", "mReadByte"}, {"readline", "mReadline"}, {"resize", "mResize"},
            {"seek", "mSeek"}, {"seekable", "mSeekable"}, {"size", "mSize"}, {"tell", "mTell"}, {"write", "mWrite"},
            {"write_byte", "mWriteByte"}, {"__enter__", "mEnter"}, {"__exit__", "mExit"},
            {"__buffer__", "mBuffer"}, {"__release_buffer__", "mReleaseBuffer"}}));
        if (OS.hasMadvise()) methods.add(new String[]{"madvise", "mMadvise"});
        if (LangVersion.atLeast(3, 15)) methods.add(new String[]{"set_name", "mSetName"});
        for (String[] e : methods) NativeTypes.methodVarKw(cls, c, e[0], e[1], "self", "args", "kwargs", new PyDict());
        NativeTypes.method(cls, c, "__len__", "mLen", "self");
        NativeTypes.method(cls, c, "__getitem__", "mGetitem", "self,item");
        NativeTypes.method(cls, c, "__setitem__", "mSetitem", "self,item,value");
        NativeTypes.method(cls, c, "__delitem__", "mDelitem", "self,item");
        // CPython iterates an mmap through sq_item (one-byte bytes), not mp_subscript (ints): the core's fallback to
        // __getitem__ would give ints, so iteration and reversed() are explicit
        NativeTypes.method(cls, c, "__iter__", "mIter", "self");
        NativeTypes.method(cls, c, "__reversed__", "mReversed", "self");
        NativeTypes.method(cls, c, "__repr__", "mRepr", "self");
        NativeFunction getter = new NativeFunction("closed", (a, k) -> closedGet(a.get(0)));
        NativeFunction refuse = new NativeFunction("closed", (a, k) -> {
            throw new PyException("AttributeError", "attribute 'closed' of 'mmap.mmap' objects is not writable");
        });
        cls.attrs.put("closed", new PyManagedProperty(getter, refuse, refuse, null));
        PyRuntime.setattr(cls, "__doc__", doc());
        NativeTypes.noPickle(cls, false);
        NativeTypes.finish(cls);
        cls.instanceDictAllowed = false;   // as CPython's type: no __dict__ (a subclass without __slots__ gets one)
        cls.tpName = "mmap.mmap";          // the missing-attribute texts name tp_name
        NativeTypes.immutable(cls);
        return cls;
    }

    private static String doc() {
        return "Windows: mmap(fileno, length[, tagname[, access[, offset" + (LangVersion.atLeast(3, 15) ? "[, trackfd]]]])" : "]]])") + "\n"
            + "\n"
            + "Maps length bytes from the file specified by the file handle fileno,\n"
            + "and returns a mmap object.  If length is larger than the current size\n"
            + "of the file, the file is extended to contain length bytes.  If length\n"
            + "is 0, the maximum length of the map is the current size of the file,\n"
            + "except that if the file is empty Windows raises an exception (you cannot\n"
            + "create an empty mapping on Windows).\n"
            + "\n"
            + "Unix: mmap(fileno, length[, flags[, prot[, access[, offset[, trackfd]]]]])\n"
            + "\n"
            + "Maps length bytes from the file specified by the file descriptor fileno,\n"
            + "and returns a mmap object.  If length is 0, the maximum length of the map\n"
            + "will be the current size of the file when mmap is called.\n"
            + "flags specifies the nature of the mapping. MAP_PRIVATE creates a\n"
            + "private copy-on-write mapping, so changes to the contents of the mmap\n"
            + "object will be private to this process, and MAP_SHARED creates a mapping\n"
            + "that's shared with all other processes mapping the same areas of the file.\n"
            + "The default value is MAP_SHARED.\n"
            + "\n"
            + "To map anonymous memory, pass -1 as the fileno (both versions).";
    }

    // ---- errors and checks ------------------------------------------------------------------------------------------

    private static PyException typeError(String text) { return new PyException("TypeError", text); }

    private static PyException valueError(String text) { return new PyException("ValueError", text); }

    private static PyException indexError() { return new PyException("IndexError", "mmap index out of range"); }

    private static PyException tooLargeForBuffer() {
        return new PyException("OverflowError", "pyJVM cannot export a map of more than 2147483647 bytes as a buffer");
    }

    private static State st(Object self) { return NativeTypes.state(self, State.class, "mmap.mmap"); }

    private static boolean valid(Res r) { return r.seg != null && r.os.valid(r); }

    /** {@code CHECK_VALID}, with the lock held. */
    static void checkValid(State s) {
        if (!valid(s.res)) throw valueError("mmap closed or invalid");
    }

    /** {@code CHECK_VALID} taking the lock (3.13's methods check before they parse their arguments). */
    private static void checkValidNow(State s) {
        synchronized (s.res) {
            checkValid(s);
        }
    }

    private static void checkWritable(State s) {
        if (s.access == ACCESS_READ) throw typeError("mmap can't modify a readonly memory map.");
    }

    /** {@code n} bytes at {@code off}, with the lock held and the range checked. */
    private static byte[] copyOut(Res r, long off, long n) {
        if (n == 0) return new byte[0];   // the position may lie past the end after a resize (test_resize_past_pos)
        if (n > MAX_BYTES) throw new PyException("OverflowError", "byte string is too large");
        byte[] b = new byte[(int) n];
        MemorySegment.copy(r.seg, JAVA_BYTE, off, b, 0, (int) n);
        return b;
    }

    // ---- argument conversion ----------------------------------------------------------------------------------------

    @SuppressWarnings("unchecked")
    private static Map<Object, Object> kw(Object kwargs) { return (Map<Object, Object>) kwargs; }

    private static List<Object> pos(Object args) { return ((PyTuple) args).items; }

    private static boolean modern() { return LangVersion.atLeast(3, 14); }

    /** The width of a C long beyond the sign bit: 32-bit on Windows. */
    private static final int C_LONG_BITS = ImportSupport.WINDOWS ? 31 : 63;
    private static final BigInteger INT_MAX = BigInteger.valueOf(Integer.MAX_VALUE), INT_MIN = BigInteger.valueOf(Integer.MIN_VALUE);

    /** getargs.c's {@code i}: {@code PyLong_AsLong}, then the C int range. */
    static int getargsInt(Object v) {
        BigInteger b = BuiltinsExtra.rangeIndex(v);
        if (b.bitLength() > C_LONG_BITS) throw new PyException("OverflowError", "Python int too large to convert to C long");
        if (b.compareTo(INT_MAX) > 0) throw new PyException("OverflowError", "signed integer is greater than maximum");
        if (b.compareTo(INT_MIN) < 0) throw new PyException("OverflowError", "signed integer is less than minimum");
        return b.intValue();
    }

    /** A C int: getargs.c's {@code i} on 3.13, Argument Clinic's {@code int} ({@code PyLong_AsInt}) from 3.14. */
    private static int laneInt(Object v) { return modern() ? Sqlite3Args.cInt(v) : getargsInt(v); }

    /** {@code n} and Clinic's {@code Py_ssize_t}: {@code _PyNumber_Index} then {@code PyLong_AsSsize_t}. */
    static long ssize(Object v) {
        BigInteger b = BuiltinsExtra.rangeIndex(v);
        if (b.bitLength() > 63) throw new PyException("OverflowError", "Python int too large to convert to C ssize_t");
        return b.longValue();
    }

    /** getargs.c's {@code L} ({@code PyLong_AsLongLong}): its overflow text differs by OS (measured). */
    static long longLong(Object v) {
        BigInteger b = BuiltinsExtra.rangeIndex(v);
        if (b.bitLength() > 63) {
            throw new PyException("OverflowError", ImportSupport.WINDOWS ? "int too big to convert" : "Python int too large to convert to C long");
        }
        return b.longValue();
    }

    /** {@code b} and Clinic's {@code unsigned_char}: {@code PyLong_AsLong}, then 0..255. */
    private static int unsignedByte(Object v) {
        BigInteger b = BuiltinsExtra.rangeIndex(v);
        if (b.bitLength() > C_LONG_BITS) throw new PyException("OverflowError", "Python int too large to convert to C long");
        if (b.signum() < 0) throw new PyException("OverflowError", "unsigned byte integer is less than minimum");
        if (b.compareTo(BigInteger.valueOf(255)) > 0) throw new PyException("OverflowError", "unsigned byte integer is greater than maximum");
        return b.intValue();
    }

    /** {@code PyIndex_Check}: an int or an object with {@code __index__}. */
    private static boolean isIndex(Object o) {
        return PyRuntime.isIntLike(NativeSubclass.unwrap(o)) || (o instanceof PyInstance i && i.cls.lookupMethod("__index__") != null);
    }

    /** {@code PyNumber_AsSsize_t(o, exc)}: a too large index raises {@code exc} with CPython's text. */
    private static long asSsize(Object o, String exc) {
        BigInteger b = BuiltinsExtra.rangeIndex(o);
        if (b.bitLength() > 63) throw new PyException(exc, "cannot fit '" + PyRuntime.typeName(o) + "' into an index-sized integer");
        return b.longValue();
    }

    /** {@code _Py_convert_optional_to_ssize_t} ({@code read}'s argument): None is {@code dflt}. */
    private static long optionalSsize(Object o, long dflt) {
        if (o == null) return dflt;
        if (!isIndex(o)) throw typeError("argument should be integer or None, not '" + PyRuntime.typeName(o) + "'");
        return asSsize(o, "OverflowError");
    }

    /** A simple buffer argument (Clinic's {@code Py_buffer}, getargs.c's {@code y*}): "a bytes-like object is required, not 'str'" on every lane (measured). */
    private static byte[] bufferArg(String name, Object o) {
        return IoUtil.bytesLike(o);
    }

    /** METH_NOARGS: "mmap.name() takes no keyword arguments" / "takes no arguments (n given)". */
    private static void noArgs(String name, Object args, Object kwargs) {
        Sqlite3Args.noKeywords("mmap." + name + "()", kw(kwargs));
        int n = pos(args).size();
        if (n != 0) throw typeError("mmap." + name + "() takes no arguments (" + n + " given)");
    }

    /**
     * A positional-only method's count check: Argument Clinic's {@code _PyArg_CheckPositional} from 3.14; on 3.13 the
     * METH_VARARGS method checks the map first ({@code check13}) and then PyArg_ParseTuple counts.
     */
    private static void positional(String name, State s, List<Object> a, Map<Object, Object> k, int min, int max, boolean check13) {
        Sqlite3Args.noKeywords("mmap." + name + "()", k);
        if (modern()) {
            Sqlite3Args.positional(name, a, min, max);
            return;
        }
        if (check13) checkValidNow(s);
        int n = a.size();
        if (n < min || n > max) {
            int bound = n < min ? min : max;
            throw typeError(name + "() takes " + (min == max ? "exactly" : n < min ? "at least" : "at most") + " " + bound
                + " argument" + (bound == 1 ? "" : "s") + " (" + n + " given)");
        }
    }

    /** A one-argument method: METH_O from 3.14, METH_VARARGS (checked first) on 3.13. */
    private static Object one(String name, State s, Object args, Object kwargs) {
        if (modern()) return Sqlite3Args.one("mmap." + name + "()", pos(args), kw(kwargs));
        positional(name, s, pos(args), kw(kwargs), 1, 1, true);
        return pos(args).get(0);
    }

    // ---- the constructor --------------------------------------------------------------------------------------------

    /**
     * {@code PyArg_ParseTupleAndKeywords} with the constructor's format (getargs.c's {@code vgetargskeywords}, no
     * function name): {@code codes} has one converter per name ({@code i}, {@code n}, {@code L}, {@code p}, {@code O}),
     * the first two are required, {@code kwonly} is the index of {@code $} ({@code names.length} when none). Each
     * argument is converted in order as it is reached; a missing optional one is {@link NativeArgs#MISSING}.
     */
    static Object[] parseNew(String[] names, String codes, int kwonly, List<Object> a, Map<Object, Object> k) {
        int len = names.length, nargs = a.size(), nkw = k == null ? 0 : k.size();
        if (nargs + nkw > len) {
            throw typeError("function takes at most " + len + " " + (nargs == 0 ? "keyword " : "") + "argument" + (len == 1 ? "" : "s")
                + " (" + (nargs + nkw) + " given)");
        }
        Object[] out = new Object[len];
        Arrays.fill(out, NativeArgs.MISSING);
        int left = nkw;
        for (int i = 0; i < len; i++) {
            if (i == kwonly && kwonly < nargs) {
                throw typeError("function takes at most " + kwonly + " positional argument" + (kwonly == 1 ? "" : "s") + " (" + nargs + " given)");
            }
            Object current = NativeArgs.MISSING;
            if (i < nargs) {
                current = a.get(i);
            } else if (left > 0 && k.containsKey(names[i])) {
                current = k.get(names[i]);
                left--;
            }
            if (current != NativeArgs.MISSING) {
                out[i] = convert(codes.charAt(i), current);
                continue;
            }
            if (i < 2) throw typeError("function missing required argument '" + names[i] + "' (pos " + (i + 1) + ")");
            if (left == 0) return out;
        }
        if (left > 0) {
            for (int i = 0; i < nargs; i++) {
                if (k.containsKey(names[i])) {
                    throw typeError("argument for function given by name ('" + names[i] + "') and position (" + (i + 1) + ")");
                }
            }
            List<String> known = Arrays.asList(names);
            for (Object key : k.keySet()) {
                if (!(key instanceof String name)) throw typeError("keywords must be strings");
                if (!known.contains(name)) {
                    String suggestion = Sqlite3Args.suggestion(names, name);
                    throw typeError("this function got an unexpected keyword argument '" + name + "'"
                        + (suggestion == null ? "" : ". Did you mean '" + suggestion + "'?"));
                }
            }
            throw typeError("invalid keyword argument for this function");
        }
        return out;
    }

    private static Object convert(char code, Object v) {
        return switch (code) {
            case 'i' -> getargsInt(v);
            case 'n' -> ssize(v);
            case 'L' -> longLong(v);
            case 'p' -> PyRuntime.truth(v);
            case 'O' -> v;
            default -> throw new IllegalArgumentException("mmap: unknown converter " + code);
        };
    }

    static boolean given(Object v) { return v != NativeArgs.MISSING; }

    public static Object mNew(Object cls, Object args, Object kwargs) {
        PyClass base = mmapC;
        if (!(cls instanceof PyClass c) || !c.mro.contains(base)) {
            String n = cls instanceof PyClass c2 ? c2.name : cls instanceof PyBuiltinType b ? b.name : PyRuntime.typeName(cls);
            throw typeError("mmap.mmap.__new__(" + n + "): " + n + " is not a subtype of mmap.mmap");
        }
        State s = OS.open(pos(args), kw(kwargs));
        CLEANER.register(s, s.res);
        return NativeTypes.newInstance(c, s);
    }

    // ---- methods ----------------------------------------------------------------------------------------------------

    /** The exports that remain, purging the ended ones; with the lock held. */
    private static boolean exported(State s) {
        s.exports.removeIf(w -> {
            PyMemoryView v = w.get();
            return v == null || v.released();
        });
        return !s.exports.isEmpty();
    }

    /**
     * Before a close or resize, outside the lock: whenever an export record remains, one {@code System.gc()} clears the
     * records of views nobody can reach any more (PyByteArray.prepareResize), so a dropped view never blocks them.
     */
    private static void prepareUnexport(State s) {
        boolean any;
        synchronized (s.res) {
            any = exported(s);
        }
        if (any) System.gc();
    }

    private static Object close(State s) {
        prepareUnexport(s);
        synchronized (s.res) {
            if (exported(s)) throw new PyException("BufferError", "cannot close exported pointers exist");
            s.res.os.release(s.res);
        }
        return null;
    }

    public static Object mClose(Object self, Object args, Object kwargs) {
        State s = st(self);
        noArgs("close", args, kwargs);
        return close(s);
    }

    private static Object closedGet(Object self) {
        State s = st(self);
        synchronized (s.res) {
            return !valid(s.res);
        }
    }

    public static Object mEnter(Object self, Object args, Object kwargs) {
        State s = st(self);
        noArgs("__enter__", args, kwargs);
        checkValidNow(s);
        return self;
    }

    public static Object mExit(Object self, Object args, Object kwargs) {
        State s = st(self);
        Sqlite3Args.noKeywords("mmap.__exit__()", kw(kwargs));
        if (modern()) Sqlite3Args.positional("__exit__", pos(args), 3, 3);
        return close(s);
    }

    public static Object mReadByte(Object self, Object args, Object kwargs) {
        State s = st(self);
        noArgs("read_byte", args, kwargs);
        synchronized (s.res) {
            checkValid(s);
            if (s.pos >= s.res.size) throw valueError("read byte out of range");
            return (long) (s.res.seg.get(JAVA_BYTE, s.pos++) & 0xFF);
        }
    }

    public static Object mReadline(Object self, Object args, Object kwargs) {
        State s = st(self);
        noArgs("readline", args, kwargs);
        synchronized (s.res) {
            checkValid(s);
            Res r = s.res;
            long remaining = s.pos < r.size ? r.size - s.pos : 0;
            if (remaining == 0) return new PyBytes(new byte[0]);
            long eol = s.pos;
            while (eol < r.size && r.seg.get(JAVA_BYTE, eol) != '\n') eol++;
            eol = eol < r.size ? eol + 1 : r.size;
            PyBytes out = new PyBytes(copyOut(r, s.pos, eol - s.pos));
            s.pos = eol;
            return out;
        }
    }

    public static Object mRead(Object self, Object args, Object kwargs) {
        State s = st(self);
        List<Object> a = pos(args);
        positional("read", s, a, kw(kwargs), 0, 1, true);
        long n = a.isEmpty() ? Long.MAX_VALUE : optionalSsize(a.get(0), Long.MAX_VALUE);
        synchronized (s.res) {
            checkValid(s);
            long remaining = s.pos < s.res.size ? s.res.size - s.pos : 0;
            if (n < 0 || n > remaining) n = remaining;
            PyBytes out = new PyBytes(copyOut(s.res, s.pos, n));
            s.pos += n;
            return out;
        }
    }

    public static Object mFind(Object self, Object args, Object kwargs) { return find(self, args, kwargs, false); }

    public static Object mRfind(Object self, Object args, Object kwargs) { return find(self, args, kwargs, true); }

    /** {@code mmap_gfind}: 3.13 parses {@code y*|nn} after the check; later lanes take None for start and end, end read only after a start. */
    private static Object find(Object self, Object args, Object kwargs, boolean reverse) {
        State s = st(self);
        String name = reverse ? "rfind" : "find";
        List<Object> a = pos(args);
        positional(name, s, a, kw(kwargs), 1, 3, true);
        byte[] needle = bufferArg(name, a.get(0));
        long start, end;
        Object startObj = a.size() > 1 ? a.get(1) : null, endObj = a.size() > 2 ? a.get(2) : null;
        if (!modern()) {
            start = a.size() > 1 ? ssize(startObj) : Long.MIN_VALUE;
            end = a.size() > 2 ? ssize(endObj) : Long.MIN_VALUE;
        } else {
            checkValidNow(s);
            start = Long.MIN_VALUE;
            end = Long.MIN_VALUE;
            if (startObj != null) {
                start = ssize(startObj);
                if (endObj != null) end = ssize(endObj);
            }
        }
        synchronized (s.res) {
            checkValid(s);
            long size = s.res.size;
            if (start == Long.MIN_VALUE) start = s.pos;
            if (end == Long.MIN_VALUE) end = size;
            if (start < 0) start += size;
            if (start < 0) start = 0;
            else if (start > size && !LangVersion.atLeast(3, 15)) start = size;
            if (end < 0) end += size;
            if (end < 0) end = 0;
            else if (end > size) end = size;
            if (end < start) return -1L;
            return search(s.res.seg, start, end, needle, reverse);
        }
    }

    /** {@code _PyBytes_Find} / {@code _PyBytes_ReverseFind} over {@code [start, end)} of the map: an absolute index or -1. */
    private static long search(MemorySegment seg, long start, long end, byte[] needle, boolean reverse) {
        int m = needle.length;
        if (m == 0) return reverse ? end : start;
        if (end - start < m) return -1;
        byte first = needle[0];
        if (!reverse) {
            for (long i = start; i <= end - m; i++) if (seg.get(JAVA_BYTE, i) == first && matches(seg, i, needle)) return i;
        } else {
            for (long i = end - m; i >= start; i--) if (seg.get(JAVA_BYTE, i) == first && matches(seg, i, needle)) return i;
        }
        return -1;
    }

    private static boolean matches(MemorySegment seg, long at, byte[] needle) {
        for (int j = 1; j < needle.length; j++) if (seg.get(JAVA_BYTE, at + j) != needle[j]) return false;
        return true;
    }

    public static Object mWrite(Object self, Object args, Object kwargs) {
        State s = st(self);
        byte[] data = bufferArg("write", one("write", s, args, kwargs));
        synchronized (s.res) {
            checkValid(s);
            checkWritable(s);
            Res r = s.res;
            if (s.pos > r.size || r.size - s.pos < data.length) throw valueError("data out of range");
            MemorySegment.copy(data, 0, r.seg, JAVA_BYTE, s.pos, data.length);
            s.pos += data.length;
            return (long) data.length;
        }
    }

    public static Object mWriteByte(Object self, Object args, Object kwargs) {
        State s = st(self);
        int value = unsignedByte(one("write_byte", s, args, kwargs));
        synchronized (s.res) {
            checkValid(s);
            checkWritable(s);
            if (s.pos >= s.res.size) throw valueError("write byte out of range");
            s.res.seg.set(JAVA_BYTE, s.pos++, (byte) value);
            return null;
        }
    }

    public static Object mSize(Object self, Object args, Object kwargs) {
        State s = st(self);
        noArgs("size", args, kwargs);
        synchronized (s.res) {
            checkValid(s);
            return s.res.os.fileSize(s);
        }
    }

    public static Object mTell(Object self, Object args, Object kwargs) {
        State s = st(self);
        noArgs("tell", args, kwargs);
        synchronized (s.res) {
            checkValid(s);
            return s.pos;
        }
    }

    public static Object mSeekable(Object self, Object args, Object kwargs) {
        st(self);
        noArgs("seekable", args, kwargs);
        return true;
    }

    public static Object mSeek(Object self, Object args, Object kwargs) {
        State s = st(self);
        List<Object> a = pos(args);
        positional("seek", s, a, kw(kwargs), 1, 2, true);
        long dist = ssize(a.get(0));
        int how = a.size() > 1 ? laneInt(a.get(1)) : 0;
        synchronized (s.res) {
            checkValid(s);
            long size = s.res.size, where;
            switch (how) {
                case 0 -> where = dist;
                case 1 -> {
                    if (Long.MAX_VALUE - s.pos < dist) throw valueError("seek out of range");
                    where = s.pos + dist;
                }
                case 2 -> {
                    if (Long.MAX_VALUE - size < dist) throw valueError("seek out of range");
                    where = size + dist;
                }
                default -> throw valueError("unknown seek type");
            }
            if (where > size || where < 0) throw valueError("seek out of range");
            s.pos = where;
            return where;
        }
    }

    public static Object mMove(Object self, Object args, Object kwargs) {
        State s = st(self);
        List<Object> a = pos(args);
        positional("move", s, a, kw(kwargs), 3, 3, true);
        long dest = ssize(a.get(0)), src = ssize(a.get(1)), cnt = ssize(a.get(2));
        synchronized (s.res) {
            checkValid(s);
            checkWritable(s);
            Res r = s.res;
            if (dest < 0 || src < 0 || cnt < 0 || r.size - dest < cnt || r.size - src < cnt) {
                throw valueError("source, destination, or count out of range");
            }
            MemorySegment.copy(r.seg, src, r.seg, dest, cnt);   // memmove semantics: overlapping ranges are handled
            return null;
        }
    }

    public static Object mFlush(Object self, Object args, Object kwargs) {
        State s = st(self);
        long offset = 0, size;
        int flags = 0;
        if (LangVersion.atLeast(3, 15)) {
            Object[] v = Sqlite3Args.clinic("flush", pos(args), kw(kwargs), 2, 0, 2, 0, "flags");
            if (given(v[0])) offset = ssize(v[0]);
            size = given(v[1]) ? ssize(v[1]) : -1;
            if (given(v[2])) flags = Sqlite3Args.cInt(v[2]);
            synchronized (s.res) {
                checkValid(s);
                if (size == -1) size = s.res.size - offset;
                return flushChecked(s, offset, size, flags);
            }
        }
        List<Object> a = pos(args);
        positional("flush", s, a, kw(kwargs), 0, 2, true);
        if (!a.isEmpty()) offset = ssize(a.get(0));
        Object sizeObj = a.size() > 1 ? a.get(1) : null;
        if (modern()) {
            checkValidNow(s);
            size = sizeObj == null ? Long.MIN_VALUE : ssize(sizeObj);
        } else {
            size = a.size() > 1 ? ssize(sizeObj) : Long.MIN_VALUE;
        }
        synchronized (s.res) {
            checkValid(s);
            if (size == Long.MIN_VALUE) size = s.res.size;
            return flushChecked(s, offset, size, 0);
        }
    }

    private static Object flushChecked(State s, long offset, long size, int flags) {
        if (size < 0 || offset < 0 || s.res.size - offset < size) throw valueError("flush values out of range");
        if (s.access == ACCESS_READ || s.access == ACCESS_COPY) return null;
        s.res.os.flush(s, offset, size, flags);
        return null;
    }

    public static Object mResize(Object self, Object args, Object kwargs) {
        State s = st(self);
        Object arg = one("resize", s, args, kwargs);
        long newSize = ssize(arg);
        prepareUnexport(s);
        synchronized (s.res) {
            checkValid(s);
            if (exported(s)) throw new PyException("BufferError", "mmap can't resize with extant buffers exported.");
            if (!s.trackfd) throw valueError("mmap can't resize with trackfd=False.");
            if (s.access != ACCESS_WRITE && s.access != ACCESS_DEFAULT) throw typeError("mmap can't resize a readonly or copy-on-write memory map.");
            if (newSize < 0 || Long.MAX_VALUE - newSize < s.offset) throw valueError("new size out of range");
            s.res.os.resize(s, newSize);
            return null;
        }
    }

    public static Object mMadvise(Object self, Object args, Object kwargs) {
        State s = st(self);
        List<Object> a = pos(args);
        positional("madvise", s, a, kw(kwargs), 1, 3, true);
        int option = laneInt(a.get(0));
        long start = a.size() > 1 ? ssize(a.get(1)) : 0;
        Object lengthObj = a.size() > 2 ? a.get(2) : null;
        long length;
        if (modern()) {
            checkValidNow(s);
            length = lengthObj == null ? Long.MIN_VALUE : ssize(lengthObj);
        } else {
            length = a.size() > 2 ? ssize(lengthObj) : Long.MIN_VALUE;
        }
        synchronized (s.res) {
            checkValid(s);
            long size = s.res.size;
            if (length == Long.MIN_VALUE) length = size;
            if (start < 0 || start >= size) throw valueError("madvise start out of bounds");
            if (length < 0) throw valueError("madvise length invalid");
            if (Long.MAX_VALUE - start < length) throw new PyException("OverflowError", "madvise length too large");
            if (start + length > size) length = size - start;
            s.res.os.madvise(s, option, start, length);
            return null;
        }
    }

    public static Object mSetName(Object self, Object args, Object kwargs) {
        State s = st(self);
        Object arg = Sqlite3Args.one("mmap.set_name()", pos(args), kw(kwargs));
        if (!(NativeSubclass.unwrap(arg) instanceof String name)) {
            throw Sqlite3Args.badArgument("set_name", "argument", "str", arg);
        }
        byte[] utf8 = CodecsCore.encodeUtf8(name, "strict");
        for (byte b : utf8) if (b == 0) throw valueError("embedded null character");
        synchronized (s.res) {
            s.res.os.setName(s, utf8);
            return null;
        }
    }

    // ---- the buffer protocol ----------------------------------------------------------------------------------------

    /** {@code m.__buffer__(flags)}: CPython's {@code mmap_buffer_getbuf} through the slot wrapper; read-only for ACCESS_READ. */
    public static Object mBuffer(Object self, Object args, Object kwargs) {
        State s = st(self);
        Sqlite3Args.noKeywords("wrapper __buffer__()", kw(kwargs));
        Object[] a = pos(args).toArray();
        BufferProtocol.slotArity(a, 1, " ", "__buffer__ ");
        BigInteger flags = BuiltinsExtra.rangeIndex(a[0]);
        if (flags.bitLength() > 31) throw new PyException("OverflowError", "buffer flags out of range");
        synchronized (s.res) {
            checkValid(s);
            if (flags.testBit(0) && s.access == ACCESS_READ) throw new PyException("BufferError", "Object is not writable.");
            if (s.res.size > Integer.MAX_VALUE) throw tooLargeForBuffer();
            PyMemoryView view = new PyMemoryView(s.source(), 0, (int) s.res.size);
            view.setLayout(1, "B", null);   // a plain byte view whose obj is the exporter (memoryview(m).obj is m)
            view.exportedBy(self, view);
            exported(s);
            s.exports.add(new WeakReference<>(view));
            return view;
        }
    }

    /** {@code m.__release_buffer__(view)}: BufferProtocol.releaseSelf's checks for a view of this map; the export ends. */
    public static Object mReleaseBuffer(Object self, Object args, Object kwargs) {
        State s = st(self);
        Sqlite3Args.noKeywords("wrapper __release_buffer__()", kw(kwargs));
        Object[] a = pos(args).toArray();
        BufferProtocol.slotArity(a, 1, " ", "__release_buffer__ ");
        if (!(a[0] instanceof PyMemoryView view)) throw typeError("expected a memoryview object");
        if (view.source != s.source) throw valueError("memoryview's buffer is not this object");
        if (view.releasing()) view.release(false);
        else if (view.released()) throw valueError("memoryview's buffer has already been released");
        else view.release(true);
        synchronized (s.res) {
            exported(s);
        }
        return null;
    }

    // ---- the sequence and mapping protocols -------------------------------------------------------------------------

    public static Object mLen(Object self) {
        State s = st(self);
        synchronized (s.res) {
            checkValid(s);
            return s.res.size;
        }
    }

    /** {@code PySlice_Unpack}: {start, stop, step}, each bound clamped to the long range. */
    private static long[] unpack(PySlice sl) {
        long step = sliceValue(sl.step, 1);
        if (step == 0) throw valueError("slice step cannot be zero");
        if (step < -Long.MAX_VALUE) step = -Long.MAX_VALUE;
        long start = sliceValue(sl.start, step < 0 ? Long.MAX_VALUE : 0);
        long stop = sliceValue(sl.stop, step < 0 ? Long.MIN_VALUE : Long.MAX_VALUE);
        return new long[]{start, stop, step};
    }

    /** {@code _PyEval_SliceIndex}: None is {@code dflt}, anything else an index clamped to the long range. */
    private static long sliceValue(Object v, long dflt) {
        if (v == null) return dflt;
        if (!isIndex(v)) {
            throw typeError(LangVersion.atLeast(3, 15) ? "slice indices must be integers or have an __index__ method"
                : "slice indices must be integers or None or have an __index__ method");
        }
        BigInteger b = BuiltinsExtra.rangeIndex(v);
        if (b.bitLength() > 63) return b.signum() < 0 ? Long.MIN_VALUE : Long.MAX_VALUE;
        return b.longValue();
    }

    /** {@code PySlice_AdjustIndices}: adjusts {@code u} (start, stop, step) to {@code len} in place and returns the slice length. */
    private static long adjust(long[] u, long len) {
        long start = u[0], stop = u[1], step = u[2];
        if (start < 0) {
            start += len;
            if (start < 0) start = step < 0 ? -1 : 0;
        } else if (start >= len) {
            start = step < 0 ? len - 1 : len;
        }
        if (stop < 0) {
            stop += len;
            if (stop < 0) stop = step < 0 ? -1 : 0;
        } else if (stop >= len) {
            stop = step < 0 ? len - 1 : len;
        }
        u[0] = start;
        u[1] = stop;
        if (step < 0) return stop < start ? (start - stop - 1) / (-step) + 1 : 0;
        return start < stop ? (stop - start - 1) / step + 1 : 0;
    }

    public static Object mGetitem(Object self, Object item) {
        State s = st(self);
        checkValidNow(s);
        if (isIndex(item)) {
            long i = asSsize(item, "IndexError");
            synchronized (s.res) {
                long size = s.res.size;
                if (i < 0) i += size;
                if (i < 0 || i >= size) throw indexError();
                checkValid(s);
                return (long) (s.res.seg.get(JAVA_BYTE, i) & 0xFF);
            }
        }
        if (item instanceof PySlice sl) {
            long[] u = unpack(sl);
            synchronized (s.res) {
                long n = adjust(u, s.res.size);
                checkValid(s);
                if (n <= 0) return new PyBytes(new byte[0]);
                if (u[2] == 1) return new PyBytes(copyOut(s.res, u[0], n));
                if (n > MAX_BYTES) throw new PyException("OverflowError", "byte string is too large");
                byte[] out = new byte[(int) n];
                long cur = u[0];
                for (int j = 0; j < n; j++, cur += u[2]) out[j] = s.res.seg.get(JAVA_BYTE, cur);
                return new PyBytes(out);
            }
        }
        throw typeError("mmap indices must be integers");
    }

    public static Object mSetitem(Object self, Object item, Object value) {
        State s = st(self);
        checkWritable(s);
        if (isIndex(item)) {
            long i = asSsize(item, "IndexError");
            if (!isIndex(value)) throw typeError("mmap item value must be an int");
            long v = asSsize(value, "TypeError");
            if (v < 0 || v > 255) throw valueError("mmap item value must be in range(0, 256)");
            synchronized (s.res) {
                checkValid(s);
                long size = s.res.size;
                if (i < 0) i += size;
                if (i < 0 || i >= size) throw indexError();
                s.res.seg.set(JAVA_BYTE, i, (byte) v);
                return null;
            }
        }
        if (item instanceof PySlice sl) {
            long[] u = unpack(sl);
            byte[] data = IoUtil.bytesLike(value);
            synchronized (s.res) {
                checkValid(s);
                long n = adjust(u, s.res.size);
                if (data.length != n) throw new PyException("IndexError", "mmap slice assignment is wrong size");
                if (n == 0) return null;
                if (u[2] == 1) {
                    MemorySegment.copy(data, 0, s.res.seg, JAVA_BYTE, u[0], data.length);
                } else {
                    long cur = u[0];
                    for (int j = 0; j < n; j++, cur += u[2]) s.res.seg.set(JAVA_BYTE, cur, data[j]);
                }
                return null;
            }
        }
        throw typeError("mmap indices must be integer");
    }

    public static Object mDelitem(Object self, Object item) {
        State s = st(self);
        checkWritable(s);
        if (isIndex(item)) {
            asSsize(item, "IndexError");
            throw typeError("mmap doesn't support item deletion");
        }
        if (item instanceof PySlice sl) {
            unpack(sl);
            throw typeError("mmap object doesn't support slice deletion");
        }
        throw typeError("mmap indices must be integer");
    }

    /** {@code sq_item}: the one-byte bytes at {@code i}; IndexError past the current end (the iteration's stop). */
    private static PyBytes item(State s, long i) {
        synchronized (s.res) {
            checkValid(s);
            if (i < 0 || i >= s.res.size) throw indexError();
            return new PyBytes(new byte[]{s.res.seg.get(JAVA_BYTE, i)});
        }
    }

    /** {@code iter(m)}: CPython's sequence iterator over {@code sq_item}. */
    public static Object mIter(Object self) {
        State s = st(self);
        Iterator<Object> it = new Iterator<>() {
            long i;
            boolean done;
            @Override public boolean hasNext() {
                if (done) return false;
                synchronized (s.res) {
                    checkValid(s);
                    if (i < s.res.size) return true;
                }
                done = true;
                return false;
            }
            @Override public Object next() {
                if (!hasNext()) throw new NoSuchElementException();
                return item(s, i++);
            }
        };
        return new PyNamedIterator("iterator", it, null);
    }

    /** {@code reversed(m)}: CPython's {@code reversed} over {@code __len__} and {@code sq_item}. */
    public static Object mReversed(Object self) {
        State s = st(self);
        long start;
        synchronized (s.res) {
            checkValid(s);
            start = s.res.size - 1;
        }
        Iterator<Object> it = new Iterator<>() {
            long i = start;
            @Override public boolean hasNext() {
                if (i < 0) return false;
                synchronized (s.res) {
                    checkValid(s);
                    if (i < s.res.size) return true;
                }
                i = -1;
                return false;
            }
            @Override public Object next() {
                if (!hasNext()) throw new NoSuchElementException();
                return item(s, i--);
            }
        };
        return new PyNamedIterator("reversed", it, null);
    }

    private static final String[] ACCESS_NAMES = {"ACCESS_DEFAULT", "ACCESS_READ", "ACCESS_WRITE", "ACCESS_COPY"};

    public static Object mRepr(Object self) {
        State s = st(self);
        PyClass cls = ((PyInstance) self).cls;
        String tpName = cls.tpName();
        synchronized (s.res) {
            if (!valid(s.res)) return "<" + tpName + " closed=True>";
            return "<" + tpName + " closed=False, access=" + ACCESS_NAMES[s.access] + ", length=" + s.res.size + ", pos=" + s.pos
                + ", offset=" + s.offset + ">";
        }
    }
}
