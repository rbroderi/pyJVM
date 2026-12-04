// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.lang.ref.Cleaner;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;
import java.util.concurrent.locks.ReentrantLock;

/**
 * {@code sqlite3.Connection} and {@code sqlite3.connect} (CPython's {@code connection.c}, the parts of N6 ticket 4):
 * construction and re-initialisation, the thread and state checks, {@code close}, {@code __del__} and the Cleaner
 * backstop, {@code cursor}, {@code execute*}, {@code __call__}, {@code row_factory}, {@code text_factory} and the ten
 * exception attributes. {@link DbState} holds the native handle and never a Python object (plan 1.6, 1.8).
 */
final class Sqlite3Connection {
    private Sqlite3Connection() {}

    static final int LEGACY = -1, AUTOCOMMIT_DISABLED = 0, AUTOCOMMIT_ENABLED = 1;
    private static final int SQLITE_OK = 0, SQLITE_NOMEM = 7;
    private static final int OPEN_READWRITE = 0x2, OPEN_CREATE = 0x4, OPEN_URI = 0x40;
    private static final String ME_NAME = "pyjvm315.runtime.Sqlite3Connection";
    private static final String[] NAMES = {"database", "timeout", "detect_types", "isolation_level", "check_same_thread", "factory",
        "cached_statements", "uri", "autocommit"};
    private static final String[] LEVELS = {"", "DEFERRED", "IMMEDIATE", "EXCLUSIVE"};
    static final String[] EXCEPTIONS = {"Warning", "Error", "InterfaceError", "DatabaseError", "DataError", "OperationalError",
        "IntegrityError", "InternalError", "ProgrammingError", "NotSupportedError"};

    private static final MethodHandle OPEN = Sqlite3Native.fn("sqlite3_open_v2", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT, ADDRESS));
    private static final MethodHandle BUSY_TIMEOUT = Sqlite3Native.fn("sqlite3_busy_timeout", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT));
    private static final MethodHandle CLOSE_V1 = Sqlite3Native.fn("sqlite3_close", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle CLOSE_V2 = Sqlite3Native.fn("sqlite3_close_v2", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle GET_AUTOCOMMIT = Sqlite3Native.fn("sqlite3_get_autocommit", FunctionDescriptor.of(JAVA_INT, ADDRESS));

    /** The one daemon Cleaner of the module: connections, cursors and Statement objects register their Java-only state. */
    static final Cleaner CLEANER = Cleaner.create(r -> {
        Thread t = new Thread(r, "pyjvm-sqlite3-cleaner");
        t.setDaemon(true);
        return t;
    });

    static volatile PyClass connectionC;

    /** A native object owned by a connection (statements, blobs): released by {@code close()}, under the connection lock. */
    interface Live {
        void closeNative();

        /**
         * True for a blob: {@code Connection.__init__} on an open connection clears the statement cache and {@code sqlite3_close_v2}s the
         * old handle (CPython's {@code tp_clear} and {@code connection_close}), which lives on as a zombie until its blobs close.
         */
        default boolean survivesReinit() { return false; }
    }

    /** The native side of a connection; no Python objects (the Cleaner action holds it). */
    static final class DbState {
        private static final AtomicLong SERIAL = new AtomicLong();
        /** Every DbState whose handle is open (the test hook counts them). */
        static final Set<DbState> OPEN_STATES = ConcurrentHashMap.newKeySet();

        volatile MemorySegment db;
        final ReentrantLock lock = new ReentrantLock();
        /** Innermost lock: guards {@code db} against {@code interrupt()} from another thread (plan 1.6). */
        final Object closeGate = new Object();
        final long serial = SERIAL.incrementAndGet();
        final Set<Live> live = ConcurrentHashMap.newKeySet();
        final int cacheSize;
        final LinkedHashMap<String, Sqlite3Statement.StmtState> cache;
        final AtomicReference<PyException> pending = new AtomicReference<>();
        final AtomicInteger callbackDepth = new AtomicInteger();
        final long threadId = Thread.currentThread().threadId();
        final boolean checkSameThread;

        DbState(MemorySegment db, int cacheSize, boolean checkSameThread) {
            this.db = db;
            this.cacheSize = cacheSize;
            this.checkSameThread = checkSameThread;
            this.cache = new LinkedHashMap<>(16, 0.75f, true) {
                @Override protected boolean removeEldestEntry(Map.Entry<String, Sqlite3Statement.StmtState> eldest) {
                    if (size() <= DbState.this.cacheSize) return false;
                    Sqlite3Statement.release(eldest.getValue());
                    return true;
                }
            };
        }

        /** Finalizes every statement and blob, closes the handle, tells the callbacks. Under the lock; idempotent. */
        void closeNative() { closeNative(false); }

        /** {@code reinit}: the blobs stay open (they close themselves, under this lock, and the zombie handle goes with the last one). */
        void closeNative(boolean reinit) {
            if (db == null) return;
            for (Live l : live.toArray(new Live[0])) {
                if (!(reinit && l.survivesReinit())) l.closeNative();
            }
            if (!reinit) live.clear();
            cache.clear();
            synchronized (closeGate) {
                MemorySegment p = db;
                db = null;
                try {
                    int ignored = (int) CLOSE_V2.invokeExact(p);
                } catch (Throwable t) {
                    throw Sqlite3Native.rethrow(t);
                }
            }
            OPEN_STATES.remove(this);
            Sqlite3Callbacks.onClose(this);
        }

        /** The Cleaner's action for a connection collected without close() or __del__: no Python code, no warning. */
        void reap() {
            lock.lock();
            try {
                Sqlite3Callbacks.withoutPython(this::closeNative);
            } finally {
                lock.unlock();
            }
        }
    }

    /** The Python side of a connection (in {@code NativeTypes.STATE}). Tickets 5-9 read and set these fields. */
    static final class ConnState {
        final DbState d;
        Object rowFactory;
        Object textFactory = PyRuntime.builtinType("str");
        int detectTypes;
        /** {@code isolation_level}; null is None. */
        String isolationLevel;
        int autocommit;

        ConnState(DbState d) { this.d = d; }

        /** {@code pysqlite_check_thread}. */
        void checkThread() {
            if (!d.checkSameThread) return;
            long current = Thread.currentThread().threadId();
            if (current != d.threadId) {
                throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, "SQLite objects created in a thread can only be used in that same thread. "
                    + "The object was created in thread id " + d.threadId + " and this is thread id " + current + ".");
            }
        }

        /** {@code pysqlite_check_connection} once initialised; call under the lock. */
        void checkOpen() {
            if (d.db == null) throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, "Cannot operate on a closed database.");
        }

        boolean inTransaction() {
            try {
                return (int) GET_AUTOCOMMIT.invokeExact(d.db) == 0;
            } catch (Throwable t) {
                throw Sqlite3Native.rethrow(t);
            }
        }
    }

    /** The state of an initialised connection, else {@code ProgrammingError("Base Connection.__init__ not called.")}. */
    static ConnState conn(Object self) {
        if (self instanceof PyInstance i && i.slotValues.get(NativeTypes.STATE) instanceof ConnState c) return c;
        throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, "Base Connection.__init__ not called.");
    }

    /** {@code conn(self)} plus the thread check and the closed check; the caller holds the lock. */
    static ConnState checked(Object self) {
        ConnState c = conn(self);
        c.checkThread();
        c.checkOpen();
        return c;
    }

    @SuppressWarnings("unchecked")
    static Map<Object, Object> kw(Object kwargs) { return (Map<Object, Object>) kwargs; }

    static List<Object> pos(Object args) { return ((PyTuple) args).items; }

    /** METH_NOARGS: "{@code function} takes no keyword arguments" / "takes no arguments (n given)". */
    static void noArgs(String function, List<Object> a, Map<Object, Object> k) {
        Sqlite3Args.noKeywords(function, k);
        if (!a.isEmpty()) throw new PyException("TypeError", function + " takes no arguments (" + a.size() + " given)");
    }

    static void deprecation(String text) {
        List<Object> w = new ArrayList<>();
        w.add(text);
        w.add(PyRuntime.builtinType("DeprecationWarning"));
        w.add(1L);
        WarningsModule.warn(w, new LinkedHashMap<>());
    }

    /** {@code str} (or a subclass) as a Java string, else null. */
    static String str(Object o) { return NativeSubclass.unwrap(o) instanceof String s ? s : null; }

    // ---- class ---------------------------------------------------------------------------------------------------------

    static PyClass define() {
        Class<?> c = Sqlite3Connection.class;
        PyClass cls = NativeTypes.define("sqlite3", "Connection", null);
        NativeTypes.methodVarKw(cls, c, "__init__", "connInit", "self", "args", "kwargs", new PyDict());
        NativeTypes.method(cls, c, "__del__", "connDel", "self");
        NativeTypes.method(cls, c, "__setattr__", "setattrNoDict", "self,name,value");
        NativeTypes.methodVarKw(cls, c, "__call__", "connCall", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "close", "connClose", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "cursor", "connCursor", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "execute", "connExecute", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "executemany", "connExecutemany", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "executescript", "connExecutescript", "self", "args", "kwargs", new PyDict());
        property(cls, "row_factory", (a, k) -> conn(a.get(0)).rowFactory, (a, k) -> {
            conn(a.get(0)).rowFactory = a.get(1);
            return null;
        }, "cannot delete row_factory attribute");
        property(cls, "text_factory", (a, k) -> conn(a.get(0)).textFactory, (a, k) -> {
            conn(a.get(0)).textFactory = a.get(1);
            return null;
        }, "cannot delete text_factory attribute");
        for (String name : EXCEPTIONS) {
            property(cls, name, (a, k) -> {
                conn(a.get(0));
                return Sqlite3Module.create().attrs.get(name);
            }, null, "readonly attribute");
        }
        connectionC = cls;
        return cls;
    }

    /** Last step of the class: finished, immutable, instances without __dict__ (Python subclasses get one). */
    static void complete(PyClass cls) {
        NativeTypes.finish(cls);
        cls.instanceDictAllowed = false;
        NativeTypes.immutable(cls);
    }

    /** A managed property; a null setter refuses with "readonly attribute"; deleting always refuses with {@code deleteText}. */
    static void property(PyClass cls, String name, NativeFunction.Body get, NativeFunction.Body set, String deleteText) {
        NativeFunction refuseSet = new NativeFunction(name, (a, k) -> { throw new PyException("AttributeError", "readonly attribute"); });
        NativeFunction refuseDelete = new NativeFunction(name, (a, k) -> { throw new PyException("AttributeError", deleteText); });
        cls.attrs.put(name, new PyManagedProperty(new NativeFunction(name, get), set == null ? refuseSet : new NativeFunction(name, set), refuseDelete, null));
    }

    /** {@code __setattr__} of Connection and Cursor: CPython's text for a new attribute on an instance without __dict__. */
    public static Object setattrNoDict(Object self, Object name, Object value) {
        PyInstance i = (PyInstance) self;
        if (!i.cls.instanceDictAllowed && name instanceof String s && i.cls.lookupAttr(s) == PyRuntime.MISSING) {
            throw new PyException("AttributeError", "'" + i.cls.displayModule() + "." + i.cls.name + "' object has no attribute '" + s
                + "' and no __dict__ for setting new attributes");
        }
        PyRuntime.setattrRaw(self, name, value);
        return null;
    }

    /** {@code _sqlite3._pyjvm_live()} when {@code -Dpyjvm.sqlite3.test.hooks=1}: (open connections, live statements and blobs). */
    static void installTestHook(PyModule m) {
        if (!"1".equals(System.getProperty("pyjvm.sqlite3.test.hooks"))) return;
        m.attrs.put("_pyjvm_live", new NativeFunction("_pyjvm_live", (a, k) -> {
            long live = 0;
            for (DbState d : DbState.OPEN_STATES) live += d.live.size();
            return NativeTypes.tuple((long) DbState.OPEN_STATES.size(), live);
        }));
    }

    // ---- connect and __init__ ---------------------------------------------------------------------------------------

    /** {@code sqlite3.connect(...)}: the lane's positional rule, then the factory (keyword {@code factory} or Connection) gets every argument. */
    static Object connect(List<Object> a, Map<Object, Object> k) {
        Object factory = Sqlite3Args.connectFactory(a, k, connectionC);
        return PyRuntime.callFunction(factory, new ArrayList<>(a), new LinkedHashMap<>(k));
    }

    /** {@code Connection.__init__}: clinic parsing per lane, audit, FSConverter, close of a previous database, open. */
    public static Object connInit(Object self, Object args, Object kwargs) {
        List<Object> a = pos(args);
        boolean keywordOnly = LangVersion.atLeast(3, 15);
        if (!keywordOnly && a.size() > 1 && a.size() <= 8) {
            deprecation("Passing more than 1 positional argument to _sqlite3.Connection() is deprecated. Parameters 'timeout', 'detect_types', "
                + "'isolation_level', 'check_same_thread', 'factory', 'cached_statements' and 'uri' will become keyword-only parameters in Python 3.15.");
        }
        Object[] p = Sqlite3Args.clinic("Connection", a, kw(kwargs), 0, 1, keywordOnly ? 1 : 8, 0, NAMES);
        Object missing = Sqlite3Args.MISSING;
        double timeout = p[1] == missing ? 5.0 : realNumber(p[1]);
        int detectTypes = p[2] == missing ? 0 : Sqlite3Args.cInt(p[2]);
        String isolation = p[3] == missing ? "" : isolationLevel(p[3]);
        boolean checkSameThread = p[4] == missing || PyRuntime.truth(p[4]);
        int cacheSize = p[6] == missing ? 128 : Sqlite3Args.cInt(p[6]);
        boolean uri = p[7] != missing && PyRuntime.truth(p[7]);
        int autocommit = p[8] == missing ? LEGACY : autocommit(p[8]);
        SysExtras.audit("sqlite3.connect", p[0]);
        byte[] path = fsConvert(p[0]);
        if (self instanceof PyInstance i && i.slotValues.get(NativeTypes.STATE) instanceof ConnState old) {
            old.d.lock.lock();
            try {
                if (old.d.callbackDepth.get() > 0) throw withinCallback();
                NativeTypes.setState(self, null);
                close(old, true);
            } finally {
                old.d.lock.unlock();
            }
        }
        DbState d = new DbState(open(path, uri, timeout), cacheSize, checkSameThread);
        DbState.OPEN_STATES.add(d);
        CLEANER.register(self, d::reap);
        ConnState c = new ConnState(d);
        c.detectTypes = detectTypes;
        c.isolationLevel = isolation;
        c.autocommit = autocommit;
        try {
            SysExtras.audit("sqlite3.connect/handle", self);
        } catch (RuntimeException e) {
            d.reap();
            throw e;
        }
        NativeTypes.setState(self, c);
        d.lock.lock();
        try {
            Sqlite3Txn.afterOpen(c);
        } finally {
            d.lock.unlock();
        }
        return null;
    }

    private static MemorySegment open(byte[] path, boolean uri, double timeout) {
        try (Arena arena = Arena.ofConfined()) {
            MemorySegment name = arena.allocate(path.length + 1L);
            MemorySegment.copy(path, 0, name, JAVA_BYTE, 0, path.length);
            name.set(JAVA_BYTE, path.length, (byte) 0);
            MemorySegment out = arena.allocate(ADDRESS);
            int rc = (int) OPEN.invokeExact(name, out, OPEN_READWRITE | OPEN_CREATE | (uri ? OPEN_URI : 0), MemorySegment.NULL);
            MemorySegment db = out.get(ADDRESS, 0);
            if (rc == SQLITE_OK) {
                int ignored = (int) BUSY_TIMEOUT.invokeExact(db, cTimeout(timeout));
            }
            if (db.address() == 0 && rc == SQLITE_NOMEM) throw new PyException("MemoryError", null);
            if (rc != SQLITE_OK) {
                PyException e = Sqlite3Module.raiseFromDb(db);
                int ignored = (int) CLOSE_V1.invokeExact(db);
                throw e != null ? e : Sqlite3Module.raiseFromCode(rc);
            }
            return db;
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    /** C's {@code (int)(timeout*1000)} on x86-64: NaN and values outside int give INT_MIN. */
    private static int cTimeout(double timeout) {
        double v = timeout * 1000;
        if (Double.isNaN(v) || v >= 2147483648.0 || v <= -2147483649.0) return Integer.MIN_VALUE;
        return (int) v;
    }

    /** {@code PyFloat_AsDouble}. */
    private static double realNumber(Object o) {
        Object u = NativeSubclass.unwrap(o);
        if (u instanceof Double d) return d;
        if (u instanceof Long l) return l;
        if (u instanceof Boolean b) return b ? 1 : 0;
        if (u instanceof BigInteger b) {
            double d = b.doubleValue();
            if (Double.isInfinite(d)) throw new PyException("OverflowError", "int too large to convert to float");
            return d;
        }
        if (o instanceof PyInstance i && (i.cls.lookupMethod("__float__") != null || i.cls.lookupMethod("__index__") != null)
            && PyRuntime.float_(o) instanceof Double d) {
            return d;
        }
        throw new PyException("TypeError", "must be real number, not " + PyRuntime.typeName(o));
    }

    /** CPython's {@code isolation_level_converter}: None, or one of the four levels (ASCII case-insensitive), stored upper case. */
    static String isolationLevel(Object v) {
        if (v == null) return null;
        String s = str(v);
        if (s == null) throw new PyException("TypeError", "isolation_level must be str or None");
        CodecsCore.encodeUtf8(s, "strict");
        if (s.indexOf('\0') >= 0) throw new PyException("ValueError", "embedded null character");
        for (String level : LEVELS) {
            if (asciiEqualsIgnoreCase(s, level)) return level;
        }
        throw new PyException("ValueError", "isolation_level string must be '', 'DEFERRED', 'IMMEDIATE', or 'EXCLUSIVE'");
    }

    private static boolean asciiEqualsIgnoreCase(String s, String upper) {
        if (s.length() != upper.length()) return false;
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c >= 'a' && c <= 'z') c -= 'a' - 'A';
            if (c != upper.charAt(i)) return false;
        }
        return true;
    }

    /** CPython's {@code autocommit_converter}. */
    static int autocommit(Object v) {
        if (v instanceof Boolean b) return b ? AUTOCOMMIT_ENABLED : AUTOCOMMIT_DISABLED;
        if (NativeSubclass.unwrap(v) instanceof Long l && l == LEGACY) return LEGACY;
        throw new PyException("ValueError", "autocommit must be True, False, or sqlite3.LEGACY_TRANSACTION_CONTROL");
    }

    /** {@code PyUnicode_FSConverter}: str (file system encoding), bytes or os.PathLike; no NUL byte. */
    private static byte[] fsConvert(Object p) {
        Object v = NativeSubclass.unwrap(p);
        if (!(v instanceof String) && !(v instanceof PyBytes)) {
            if (!(p instanceof PyInstance i) || i.cls.lookupMethod("__fspath__") == null) {
                throw new PyException("TypeError", "expected str, bytes or os.PathLike object, not " + PyRuntime.typeName(p));
            }
            Object r = PyRuntime.callMethod(p, "__fspath__", new Object[0]);
            v = NativeSubclass.unwrap(r);
            if (!(v instanceof String) && !(v instanceof PyBytes)) {
                throw new PyException("TypeError", "expected " + PyRuntime.typeName(p) + ".__fspath__() to return str or bytes, not " + PyRuntime.typeName(r));
            }
        }
        byte[] b = v instanceof PyBytes pb ? pb.data : CodecsCore.encodeUtf8((String) v, ImportSupport.WINDOWS ? "surrogatepass" : "surrogateescape");
        for (byte x : b) {
            if (x == 0) throw new PyException("ValueError", "embedded null byte");
        }
        return b;
    }

    private static PyException withinCallback() {
        return Sqlite3Module.error(Sqlite3Module.programmingErrorC, "Cannot close the database connection from within a callback");
    }

    // ---- close and finalization --------------------------------------------------------------------------------------

    /**
     * CPython's {@code connection_close}: hook {@code Sqlite3Txn.beforeClose} (the ROLLBACK of {@code autocommit=False};
     * its error is raised after the close), then close everything. Under the lock.
     */
    static void close(ConnState c) { close(c, false); }

    /** {@code reinit}: the close {@code Connection.__init__} makes of the previous database; its blobs survive it. */
    static void close(ConnState c, boolean reinit) {
        DbState d = c.d;
        if (d.db == null) return;
        PyException failure = Sqlite3Txn.beforeClose(c);
        d.closeNative(reinit);
        if (failure != null) throw failure;
    }

    public static Object connClose(Object self, Object args, Object kwargs) {
        noArgs("Connection.close()", pos(args), kw(kwargs));
        ConnState c = conn(self);
        c.checkThread();
        c.d.lock.lock();
        try {
            // callbackDepth counts callbacks on the lock holder's thread only: a SQLite worker thread inside a collation does not count
            if (c.d.db != null && c.d.callbackDepth.get() > 0) throw withinCallback();
            close(c);
        } finally {
            c.d.lock.unlock();
        }
        return null;
    }

    /** {@code connection_finalize}: an open database warns {@code ResourceWarning("unclosed database in <repr>")} and is closed. */
    public static Object connDel(Object self) {
        if (!(self instanceof PyInstance i) || !(i.slotValues.get(NativeTypes.STATE) instanceof ConnState c)) return null;
        DbState d = c.d;
        d.lock.lock();
        try {
            if (d.db == null) return null;
            try {
                List<Object> w = new ArrayList<>();
                w.add("unclosed database in " + PyRuntime.pyRepr(self));
                w.add(PyRuntime.builtinType("ResourceWarning"));
                w.add(1L);
                WarningsModule.warn(w, new LinkedHashMap<>());
            } finally {
                close(c);
            }
        } finally {
            d.lock.unlock();
        }
        return null;
    }

    // ---- cursor, execute*, __call__ --------------------------------------------------------------------------------------

    public static Object connCursor(Object self, Object args, Object kwargs) {
        Object factory = Sqlite3Args.clinic("cursor", pos(args), kw(kwargs), 0, 0, 1, 0, "factory")[0];
        return cursor(self, factory);
    }

    /** {@code pysqlite_connection_cursor_impl}; {@code factory} MISSING means Cursor. */
    static Object cursor(Object self, Object factory) {
        ConnState c = conn(self);
        c.d.lock.lock();
        try {
            c.checkThread();
            c.checkOpen();
            Object cur = PyRuntime.callFunction(factory == Sqlite3Args.MISSING ? Sqlite3Cursor.cursorC : factory, new ArrayList<>(List.of(self)),
                new LinkedHashMap<>());
            if (!(cur instanceof PyInstance i && i.cls.mro.contains(Sqlite3Cursor.cursorC))) {
                throw new PyException("TypeError", "factory must return a cursor, not " + PyRuntime.typeName(cur));
            }
            if (c.rowFactory != null && i.slotValues.get(NativeTypes.STATE) instanceof Sqlite3Cursor.CursorState cs) cs.rowFactory = c.rowFactory;
            return cur;
        } finally {
            c.d.lock.unlock();
        }
    }

    public static Object connExecute(Object self, Object args, Object kwargs) {
        List<Object> a = pos(args);
        Sqlite3Args.noKeywords("Connection.execute()", kw(kwargs));
        Sqlite3Args.positional("execute", a, 1, 2);
        String sql = str(a.get(0));
        if (sql == null) throw Sqlite3Args.badArgument("execute", "argument 1", "str", a.get(0));
        Object cur = cursor(self, Sqlite3Args.MISSING);
        return Sqlite3Cursor.execute(cur, false, sql, a.size() > 1 ? a.get(1) : Sqlite3Args.MISSING);
    }

    public static Object connExecutemany(Object self, Object args, Object kwargs) {
        List<Object> a = pos(args);
        Sqlite3Args.noKeywords("Connection.executemany()", kw(kwargs));
        Sqlite3Args.positional("executemany", a, 2, 2);
        String sql = str(a.get(0));
        if (sql == null) throw Sqlite3Args.badArgument("executemany", "argument 1", "str", a.get(0));
        Object cur = cursor(self, Sqlite3Args.MISSING);
        return Sqlite3Cursor.execute(cur, true, sql, a.get(1));
    }

    public static Object connExecutescript(Object self, Object args, Object kwargs) {
        Object script = Sqlite3Args.one("Connection.executescript()", pos(args), kw(kwargs));
        Object cur = cursor(self, Sqlite3Args.MISSING);
        return Sqlite3Cursor.executescript(cur, script);
    }

    /** {@code con(sql)}: a new, uncached {@code sqlite3.Statement}. */
    public static Object connCall(Object self, Object args, Object kwargs) {
        ConnState c = conn(self);
        c.d.lock.lock();
        try {
            c.checkThread();
            c.checkOpen();
            Sqlite3Args.noKeywords("sqlite3.Connection()", kw(kwargs));
            List<Object> a = pos(args);
            if (a.size() != 1) throw new PyException("TypeError", "function takes exactly 1 argument (" + a.size() + " given)");
            String sql = str(a.get(0));
            if (sql == null) throw new PyException("TypeError", "argument 1 must be str, not " + PyRuntime.typeName(a.get(0)));
            return Sqlite3Statement.statementObject(Sqlite3Statement.create(c.d, sql));
        } finally {
            c.d.lock.unlock();
        }
    }
}
