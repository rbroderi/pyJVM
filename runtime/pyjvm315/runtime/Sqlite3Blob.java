// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.math.BigInteger;
import java.util.List;

/**
 * {@code sqlite3.Blob} and {@code Connection.blobopen} (CPython's {@code blob.c} and {@code blobopen} of
 * {@code connection.c}, per lane). A {@link BlobState} owns one {@code sqlite3_blob*}, sits in {@code DbState.live} (so a
 * connection close closes it before the handle) and never references a Python object; a Cleaner closes it when the Python
 * object is collected (plan 1.8). Every method runs under the lock of the blob's connection. No offset or length reaches
 * SQLite unless it lies inside {@code sqlite3_blob_bytes} ({@link #nativeRead} and {@link #nativeWrite} refuse anything else).
 */
final class Sqlite3Blob {
    private Sqlite3Blob() {}

    private static final int SQLITE_OK = 0, SQLITE_MISUSE = 21;
    private static final int SEEK_SET = 0, SEEK_CUR = 1, SEEK_END = 2;

    private static final MethodHandle BLOB_OPEN = Sqlite3Native.fn("sqlite3_blob_open",
        FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, ADDRESS, ADDRESS, JAVA_LONG, JAVA_INT, ADDRESS));
    private static final MethodHandle BLOB_CLOSE = Sqlite3Native.fn("sqlite3_blob_close", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle BLOB_BYTES = Sqlite3Native.fn("sqlite3_blob_bytes", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle BLOB_READ = Sqlite3Native.fn("sqlite3_blob_read", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT, JAVA_INT));
    private static final MethodHandle BLOB_WRITE = Sqlite3Native.fn("sqlite3_blob_write", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT, JAVA_INT));

    static volatile PyClass blobC;

    /** The native side of a blob; no Python objects (the Cleaner action holds it). {@code blob} and {@code offset} change under the connection lock. */
    static final class BlobState implements Sqlite3Connection.Live {
        final Sqlite3Connection.DbState db;
        volatile MemorySegment blob;
        int offset;
        /** The connection's database as of the blob's last checked call: after a {@code Connection.__init__} it is not {@link #db}. */
        volatile Sqlite3Connection.DbState current;

        BlobState(Sqlite3Connection.DbState db, MemorySegment blob) { this.db = db; this.blob = blob; this.current = db; }

        /** A blob outlives the {@code Connection.__init__} that replaces its database (CPython's zombie handle). */
        @Override public boolean survivesReinit() { return true; }

        /** {@code close_blob}: under the connection lock; the handle is cleared before it is closed, so it can never be used again. */
        @Override public void closeNative() {
            MemorySegment b = blob;
            blob = null;
            db.live.remove(this);
            if (b != null) {
                try {
                    int ignored = (int) BLOB_CLOSE.invokeExact(b);
                } catch (Throwable t) {
                    throw Sqlite3Native.rethrow(t);
                }
            }
        }

        /** The Cleaner's action: the Python blob was collected. Does nothing when it, or the connection, is already closed. No Python code runs. */
        void reap() {
            db.lock.lock();
            try {
                if (blob == null) return;   // not db.db == null: a blob of a re-initialised connection holds the old handle open
                Sqlite3Callbacks.withoutPython(this::closeNative);
            } finally {
                db.lock.unlock();
            }
        }
    }

    /** The Python side (in {@code NativeTypes.STATE}): the native state and the connection object, which the blob keeps alive as in CPython. */
    private static final class BlobObj {
        final BlobState s;
        final Object connection;

        BlobObj(BlobState s, Object connection) { this.s = s; this.connection = connection; }
    }

    // ---- class ---------------------------------------------------------------------------------------------------------

    static void install(PyClass connection, PyClass cursor, PyModule module) {
        Class<?> c = Sqlite3Blob.class;
        NativeTypes.methodVarKw(connection, c, "blobopen", "connBlobopen", "self", "args", "kwargs", new PyDict());
        PyClass cls = NativeTypes.define("sqlite3", "Blob", null);
        PyRuntime.classAddMethodEx(cls, "__new__", c, "blobNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(cls, "__new__", cls.methods.get("__new__").function);
        NativeTypes.methodVarKw(cls, c, "close", "blobClose", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "read", "blobRead", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "write", "blobWrite", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "seek", "blobSeek", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "tell", "blobTell", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "__enter__", "blobEnter", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "__exit__", "blobExit", "self", "args", "kwargs", new PyDict());
        NativeTypes.method(cls, c, "__len__", "blobLen", "self");
        NativeTypes.method(cls, c, "__getitem__", "blobGetitem", "self,item");
        NativeTypes.method(cls, c, "__setitem__", "blobSetitem", "self,item,value");
        NativeTypes.method(cls, c, "__delitem__", "blobDelitem", "self,item");
        // CPython's Blob is a mapping type: no iteration, no reversed(), no bytes(). The core falls back to the old sequence
        // protocol for any class with __getitem__ and does not honour "= None", so these refuse with CPython's texts
        NativeTypes.method(cls, c, "__iter__", "blobNotIterable", "self");
        NativeTypes.method(cls, c, "__reversed__", "blobNotReversible", "self");
        NativeTypes.method(cls, c, "__bytes__", "blobNotBytes", "self");
        NativeTypes.method(cls, c, "__contains__", "blobNotContainer", "self,item");
        NativeTypes.noPickle(cls, true);
        NativeTypes.finish(cls);
        NativeTypes.seal(cls);
        blobC = cls;
        module.attrs.put("Blob", cls);
    }

    public static Object blobNotIterable(Object self) { throw new PyException("TypeError", "'sqlite3.Blob' object is not iterable"); }

    public static Object blobNotReversible(Object self) { throw new PyException("TypeError", "'sqlite3.Blob' object is not reversible"); }

    /** {@code x in blob}: the {@code in} operator's own text, which names the container protocol only from 3.14. */
    public static Object blobNotContainer(Object self, Object item) {
        throw new PyException("TypeError", "argument of type 'sqlite3.Blob' is not "
            + (LangVersion.atLeast(3, 14) ? "a container or iterable" : "iterable"));
    }

    public static Object blobNotBytes(Object self) { throw new PyException("TypeError", "cannot convert 'sqlite3.Blob' object to bytes"); }

    public static Object blobNew(Object cls, Object args, Object kwargs) {
        throw new PyException("TypeError", "cannot create 'sqlite3.Blob' instances");
    }

    // ---- errors and checks ---------------------------------------------------------------------------------------------

    private static PyException programming(String text) { return Sqlite3Module.error(Sqlite3Module.programmingErrorC, text); }

    /** 3.13 and 3.14 {@code blob_seterror} after a re-init: the connection's new database reports no error, so CPython sets none. */
    private static final class NoErrorSet extends RuntimeException {
        NoErrorSet() { super(null, null, false, false); }
    }

    /**
     * {@code blob_seterror}: 3.15 builds the error from the result code, earlier lanes from the connection's current database
     * (after a re-init not the blob's own, which then reports nothing: {@link NoErrorSet}).
     */
    private static RuntimeException blobError(BlobState s, int rc) {
        PyException e;
        if (LangVersion.atLeast(3, 15)) {
            e = Sqlite3Module.raiseFromCode(rc);
        } else {
            Sqlite3Connection.DbState cur = s.current;
            e = null;
            synchronized (cur.closeGate) {
                if (cur.db != null) e = Sqlite3Module.raiseFromDb(cur.db);
            }
            if (e == null && cur != s.db) return new NoErrorSet();
        }
        return e != null ? e : Sqlite3Module.raiseFromCode(rc);
    }

    private static PyException noErrorRead(String method) {
        return new PyException("SystemError", "<method '" + method + "' of 'sqlite3.Blob' objects> returned NULL without setting an exception");
    }

    private static PyException noErrorSubscript() { return new PyException("SystemError", "error return without exception set"); }

    /** What CPython's byte-string allocation says for a negative length (3.13 and 3.14 {@code PyBytes_FromStringAndSize}, 3.15 {@code PyBytesWriter_Create}). */
    private static PyException negativeSize() {
        return LangVersion.atLeast(3, 15) ? new PyException("ValueError", "size must be >= 0")
            : new PyException("SystemError", "Negative size passed to PyBytes_FromStringAndSize");
    }

    private static BlobObj obj(Object self) { return NativeTypes.state(self, BlobObj.class, "sqlite3.Blob"); }

    /** {@code pysqlite_check_connection} then {@code pysqlite_check_thread} of the blob's connection (that order, as {@code check_blob}). */
    private static void checkConnection(BlobObj o) {
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(o.connection);
        c.checkOpen();
        c.checkThread();
        o.s.current = c.d;
    }

    /** {@code close()} and its checks: takes the blob's connection lock; the caller releases it ({@code s.db.lock}). */
    private static BlobState enterNoBlobCheck(BlobObj o) {
        BlobState s = o.s;
        s.db.lock.lock();
        try {
            checkConnection(o);
            return s;
        } catch (RuntimeException e) {
            s.db.lock.unlock();
            throw e;
        }
    }

    /** {@code check_blob}: as above, then the blob must be open. The caller releases {@code s.db.lock}. */
    private static BlobState enter(BlobObj o) {
        BlobState s = enterNoBlobCheck(o);
        if (s.blob == null) {
            s.db.lock.unlock();
            throw programming("Cannot operate on a closed blob.");
        }
        return s;
    }

    // ---- native calls: the only places that touch sqlite3_blob_read / _write -------------------------------------------

    /** {@code sqlite3_blob_bytes}: 0 once SQLite has dropped an expired blob. The blob must be open (the caller holds the lock). */
    private static int bytes(BlobState s) {
        try {
            return (int) BLOB_BYTES.invokeExact(s.blob);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    private static void within(BlobState s, long offset, long length, String what) {
        if (offset < 0 || length < 0 || offset + length > bytes(s)) {
            throw new IllegalStateException("_sqlite3: blob " + what + " outside the blob (offset " + offset + ", length " + length + ")");
        }
    }

    /** {@code inner_read}: {@code length} bytes at {@code offset}, which must lie inside the blob. */
    private static byte[] nativeRead(BlobState s, int length, int offset) {
        within(s, offset, length, "read");
        try (Arena arena = Arena.ofConfined()) {
            MemorySegment buf = arena.allocate(Math.max(length, 1));
            int rc = (int) BLOB_READ.invokeExact(s.blob, buf, length, offset);
            if (rc != SQLITE_OK) throw blobError(s, rc);
            return length == 0 ? new byte[0] : buf.asSlice(0, length).toArray(JAVA_BYTE);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    /** {@code data} at {@code offset}, which must lie inside the blob. */
    private static void nativeWrite(BlobState s, byte[] data, int offset) {
        within(s, offset, data.length, "write");
        try (Arena arena = Arena.ofConfined()) {
            MemorySegment buf = arena.allocate(Math.max(data.length, 1));
            MemorySegment.copy(data, 0, buf, JAVA_BYTE, 0, data.length);
            int rc = (int) BLOB_WRITE.invokeExact(s.blob, buf, data.length, offset);
            if (rc != SQLITE_OK) throw blobError(s, rc);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    /** {@code read_multiple}: a negative length is CPython's allocation error, never a native call. */
    private static PyBytes readMultiple(BlobState s, long length, long offset) {
        if (length < 0) throw negativeSize();
        return new PyBytes(nativeRead(s, (int) length, (int) offset));
    }

    /** {@code inner_write}: the "too long" check against the current blob length, then the native write. */
    private static void innerWrite(BlobState s, byte[] data, long offset) {
        long remaining = (long) bytes(s) - offset;
        if (data.length > remaining) throw new PyException("ValueError", "data longer than blob length");
        nativeWrite(s, data, (int) offset);
    }

    // ---- blobopen ------------------------------------------------------------------------------------------------------

    /** A {@code str} argument as strict UTF-8 without NUL (the clinic {@code str} converter), else the TypeError naming {@code argument}. */
    private static byte[] cstring(Object value, String argument) {
        String s = Sqlite3Connection.str(value);
        if (s == null) throw Sqlite3Args.badArgument("blobopen", argument, "str", value);
        byte[] b = CodecsCore.encodeUtf8(s, "strict");
        if (s.indexOf('\0') >= 0) throw new PyException("ValueError", "embedded null character");
        return b;
    }

    /** {@code sqlite3_int64_converter}. */
    private static long int64(Object o) {
        Object u = NativeSubclass.unwrap(o);
        if (u instanceof Long l) return l;
        if (u instanceof Boolean b) return b ? 1 : 0;
        if (u instanceof BigInteger b) {
            if (b.bitLength() > 63) throw new PyException("OverflowError", "Python int too large to convert to SQLite INTEGER");
            return b.longValue();
        }
        throw new PyException("TypeError", "expected 'int'");
    }

    private static MemorySegment utf8z(Arena arena, byte[] b) {
        MemorySegment seg = arena.allocate(b.length + 1L);
        MemorySegment.copy(b, 0, seg, JAVA_BYTE, 0, b.length);
        seg.set(JAVA_BYTE, b.length, (byte) 0);
        return seg;
    }

    /** {@code blobopen(table, column, rowid, /, *, readonly=False, name='main')}. */
    public static Object connBlobopen(Object self, Object args, Object kwargs) {
        Object[] p = Sqlite3Args.clinic("blobopen", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs), 3, 3, 3, 0, "readonly", "name");
        byte[] table = cstring(p[0], "argument 1");
        byte[] col = cstring(p[1], "argument 2");
        long row = int64(p[2]);
        boolean readonly = p[3] != Sqlite3Args.MISSING && PyRuntime.truth(p[3]);
        byte[] name = p[4] == Sqlite3Args.MISSING ? new byte[]{'m', 'a', 'i', 'n'} : cstring(p[4], "argument 'name'");
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(self);
        Sqlite3Connection.DbState d = c.d;
        d.lock.lock();
        try {
            c.checkThread();
            c.checkOpen();
            BlobState s = open(d, name, table, col, row, readonly);
            PyInstance inst = NativeTypes.newInstance(blobC, new BlobObj(s, self));
            Sqlite3Connection.CLEANER.register(inst, s::reap);
            return inst;
        } finally {
            d.lock.unlock();
        }
    }

    /** {@code sqlite3_blob_open}; MISUSE builds the error from the code, any other failure from the connection. Registers the blob in {@code live}. */
    private static BlobState open(Sqlite3Connection.DbState d, byte[] name, byte[] table, byte[] col, long row, boolean readonly) {
        try (Arena arena = Arena.ofConfined()) {
            MemorySegment out = arena.allocate(ADDRESS);
            out.set(ADDRESS, 0, MemorySegment.NULL);
            int rc = (int) BLOB_OPEN.invokeExact(d.db, utf8z(arena, name), utf8z(arena, table), utf8z(arena, col), row, readonly ? 0 : 1, out);
            MemorySegment blob = out.get(ADDRESS, 0);
            if (rc != SQLITE_OK) {
                PyException e = rc == SQLITE_MISUSE ? Sqlite3Module.raiseFromCode(rc) : Sqlite3Module.raiseFromDb(d.db);
                throw e != null ? e : Sqlite3Module.raiseFromCode(rc);
            }
            BlobState s = new BlobState(d, blob);
            d.live.add(s);
            return s;
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    // ---- methods -------------------------------------------------------------------------------------------------------

    public static Object blobClose(Object self, Object args, Object kwargs) {
        Sqlite3Connection.noArgs("Blob.close()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs));
        BlobState s = enterNoBlobCheck(obj(self));
        try {
            s.closeNative();
        } finally {
            s.db.lock.unlock();
        }
        return null;
    }

    public static Object blobEnter(Object self, Object args, Object kwargs) {
        Sqlite3Connection.noArgs("Blob.__enter__()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs));
        BlobState s = enter(obj(self));
        s.db.lock.unlock();
        return self;
    }

    public static Object blobExit(Object self, Object args, Object kwargs) {
        Sqlite3Args.noKeywords("Blob.__exit__()", Sqlite3Connection.kw(kwargs));
        Sqlite3Args.positional("__exit__", Sqlite3Connection.pos(args), 3, 3);
        BlobState s = enter(obj(self));
        try {
            s.closeNative();
        } finally {
            s.db.lock.unlock();
        }
        return false;
    }

    public static Object blobRead(Object self, Object args, Object kwargs) {
        List<Object> a = Sqlite3Connection.pos(args);
        Sqlite3Args.noKeywords("Blob.read()", Sqlite3Connection.kw(kwargs));
        Sqlite3Args.positional("read", a, 0, 1);
        int length = a.isEmpty() ? -1 : Sqlite3Args.cInt(a.get(0));
        BlobState s = enter(obj(self));
        try {
            long max = (long) bytes(s) - s.offset;   // negative only for an expired blob left past its end: CPython's allocation error follows
            if (length < 0 || length > max) length = (int) max;
            if (length == 0) return new PyBytes(new byte[0]);
            PyBytes data = readMultiple(s, length, s.offset);
            s.offset += length;
            return data;
        } catch (NoErrorSet n) {
            throw noErrorRead("read");
        } finally {
            s.db.lock.unlock();
        }
    }

    public static Object blobWrite(Object self, Object args, Object kwargs) {
        Object arg = Sqlite3Args.one("Blob.write()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs));
        byte[] data = IoUtil.bytesLike(arg);
        BlobState s = enter(obj(self));
        try {
            innerWrite(s, data, s.offset);
            s.offset += data.length;
        } catch (NoErrorSet n) {
            throw noErrorRead("write");
        } finally {
            s.db.lock.unlock();
        }
        return null;
    }

    public static Object blobSeek(Object self, Object args, Object kwargs) {
        List<Object> a = Sqlite3Connection.pos(args);
        Sqlite3Args.noKeywords("Blob.seek()", Sqlite3Connection.kw(kwargs));
        Sqlite3Args.positional("seek", a, 1, 2);
        int offset = Sqlite3Args.cInt(a.get(0));
        int origin = a.size() > 1 ? Sqlite3Args.cInt(a.get(1)) : 0;
        BlobState s = enter(obj(self));
        try {
            int blobLen = bytes(s);
            switch (origin) {
                case SEEK_SET -> { }
                case SEEK_CUR -> {
                    if (offset > Integer.MAX_VALUE - s.offset) throw new PyException("OverflowError", "seek offset results in overflow");
                    offset += s.offset;
                }
                case SEEK_END -> {
                    if (offset > Integer.MAX_VALUE - blobLen) throw new PyException("OverflowError", "seek offset results in overflow");
                    offset += blobLen;
                }
                default -> throw new PyException("ValueError", "'origin' should be os.SEEK_SET, os.SEEK_CUR, or os.SEEK_END");
            }
            if (offset < 0 || offset > blobLen) throw new PyException("ValueError", "offset out of blob range");
            s.offset = offset;
        } finally {
            s.db.lock.unlock();
        }
        return null;
    }

    public static Object blobTell(Object self, Object args, Object kwargs) {
        Sqlite3Connection.noArgs("Blob.tell()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs));
        BlobState s = enter(obj(self));
        try {
            return (long) s.offset;
        } finally {
            s.db.lock.unlock();
        }
    }

    public static Object blobLen(Object self) {
        BlobState s = enter(obj(self));
        try {
            return (long) bytes(s);
        } finally {
            s.db.lock.unlock();
        }
    }

    // ---- subscripts ----------------------------------------------------------------------------------------------------

    /** {@code PyIndex_Check}: an int or an object with {@code __index__}. */
    private static boolean isIndex(Object o) {
        return PyRuntime.isIntLike(NativeSubclass.unwrap(o)) || (o instanceof PyInstance i && i.cls.lookupMethod("__index__") != null);
    }

    /** {@code get_subscript_index}: {@code PyNumber_AsSsize_t(item, IndexError)}, the negative-index adjustment, the range check. */
    private static long subscriptIndex(BlobState s, Object item) {
        BigInteger b = BuiltinsExtra.rangeIndex(item);
        if (b.bitLength() > 63) throw new PyException("IndexError", "cannot fit '" + PyRuntime.typeName(item) + "' into an index-sized integer");
        long i = b.longValue();
        int blobLen = bytes(s);
        if (i < 0) i += blobLen;
        if (i < 0 || i >= blobLen) throw new PyException("IndexError", "Blob index out of range");
        return i;
    }

    /** One slice bound or step as {@code _PyEval_SliceIndex}: None is {@code dflt}, anything else an index clamped to the long range. */
    private static long sliceValue(Object v, long dflt) {
        if (v == null) return dflt;
        if (!isIndex(v)) {
            throw new PyException("TypeError", LangVersion.atLeast(3, 15) ? "slice indices must be integers or have an __index__ method"
                : "slice indices must be integers or None or have an __index__ method");
        }
        BigInteger b = BuiltinsExtra.rangeIndex(v);
        if (b.bitLength() > 63) return b.signum() < 0 ? Long.MIN_VALUE : Long.MAX_VALUE;
        return b.longValue();
    }

    /** {@code get_slice_info}: {@code PySlice_Unpack} then {@code PySlice_AdjustIndices} for the blob's length: {start, stop, step, count}. */
    private static long[] sliceInfo(BlobState s, PySlice sl) {
        long step = sliceValue(sl.step, 1);
        if (step == 0) throw new PyException("ValueError", "slice step cannot be zero");
        if (step < -Long.MAX_VALUE) step = -Long.MAX_VALUE;
        long start = sliceValue(sl.start, step < 0 ? Long.MAX_VALUE : 0);
        long stop = sliceValue(sl.stop, step < 0 ? Long.MIN_VALUE : Long.MAX_VALUE);
        long len = bytes(s);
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
        long count = step < 0 ? (stop < start ? (start - stop - 1) / (-step) + 1 : 0) : (start < stop ? (stop - start - 1) / step + 1 : 0);
        return new long[]{start, stop, step, count};
    }

    /** 3.14 and later refuse a negative step with a ValueError before any read or write; 3.13 reaches {@code read_multiple} with a negative size. */
    private static boolean refusesNegativeStep() { return LangVersion.atLeast(3, 14); }

    private static PyException negativeStep() { return new PyException("ValueError", "Blob doesn't support slices with a negative step"); }

    public static Object blobGetitem(Object self, Object item) {
        BlobState s = enter(obj(self));
        try {
            if (isIndex(item)) {
                long i = subscriptIndex(s, item);
                return (long) (nativeRead(s, 1, (int) i)[0] & 0xFF);
            }
            if (item instanceof PySlice sl) return getSlice(s, sl);
            throw new PyException("TypeError", "Blob indices must be integers");
        } catch (NoErrorSet n) {
            throw noErrorSubscript();
        } finally {
            s.db.lock.unlock();
        }
    }

    /** {@code subscript_slice}. */
    private static Object getSlice(BlobState s, PySlice sl) {
        long[] info = sliceInfo(s, sl);
        long start = info[0], stop = info[1], step = info[2], len = info[3];
        if (len == 0) return new PyBytes(new byte[0]);
        if (step < 0 && refusesNegativeStep()) throw negativeStep();
        if (step == 1) return readMultiple(s, len, start);
        byte[] blob = readMultiple(s, stop - start, start).data;
        byte[] out = new byte[(int) len];
        long j = 0;
        for (int i = 0; i < len; i++, j += step) out[i] = blob[(int) j];
        return new PyBytes(out);
    }

    public static Object blobSetitem(Object self, Object item, Object value) {
        BlobState s = enter(obj(self));
        try {
            if (isIndex(item)) {
                setIndex(s, item, value);
            } else if (item instanceof PySlice sl) {
                setSlice(s, sl, value);
            } else {
                throw new PyException("TypeError", "Blob indices must be integers");
            }
        } catch (NoErrorSet n) {
            // the assignment slots return -1 with nothing set; the method call then yields None (measured on 3.13 and 3.14)
        } finally {
            s.db.lock.unlock();
        }
        return null;
    }

    /** {@code ass_subscript_index} for a value (the deletion case is {@link #blobDelitem}). */
    private static void setIndex(BlobState s, Object item, Object value) {
        Object u = NativeSubclass.unwrap(value);
        if (!(u instanceof Long || u instanceof Boolean || u instanceof BigInteger)) {
            throw new PyException("TypeError", "'" + (value == null ? "NoneType" : PyRuntime.typeName(value)) + "' object cannot be interpreted as an integer");
        }
        long i = subscriptIndex(s, item);
        BigInteger v = u instanceof Long l ? BigInteger.valueOf(l) : u instanceof Boolean b ? (b ? BigInteger.ONE : BigInteger.ZERO) : (BigInteger) u;
        if (v.signum() < 0 || v.compareTo(BigInteger.valueOf(255)) > 0) throw new PyException("ValueError", "byte must be in range(0, 256)");
        innerWrite(s, new byte[]{(byte) v.intValue()}, i);
    }

    /** {@code ass_subscript_slice} for a value. */
    private static void setSlice(BlobState s, PySlice sl, Object value) {
        long[] info = sliceInfo(s, sl);
        long start = info[0], stop = info[1], step = info[2], len = info[3];
        byte[] data = IoUtil.bytesLike(value);
        if (data.length != len) throw new PyException("IndexError", "Blob slice assignment is wrong size");
        if (len == 0) return;
        if (step < 0 && refusesNegativeStep()) throw negativeStep();
        if (step == 1) {
            innerWrite(s, data, start);
            return;
        }
        long length = stop - start;
        if (length <= 0) throw negativeSize();
        byte[] buf = nativeRead(s, (int) length, (int) start);
        long j = 0;
        for (int i = 0; i < len; i++, j += step) buf[(int) j] = data[i];
        innerWrite(s, buf, start);
    }

    public static Object blobDelitem(Object self, Object item) {
        BlobState s = enter(obj(self));
        s.db.lock.unlock();
        if (isIndex(item)) throw new PyException("TypeError", "Blob doesn't support item deletion");
        if (item instanceof PySlice) throw new PyException("TypeError", "Blob doesn't support slice deletion");
        throw new PyException("TypeError", "Blob indices must be integers");
    }
}
