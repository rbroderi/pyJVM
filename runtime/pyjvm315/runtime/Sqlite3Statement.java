// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_DOUBLE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.math.BigInteger;
import java.util.List;
import java.util.Map;

/**
 * Prepared statements of {@code _sqlite3} (CPython's {@code statement.c}, the binding and row reading of
 * {@code cursor.c}): {@link StmtState} owns one {@code sqlite3_stmt*}; holders are the connection's statement cache,
 * each cursor whose current statement it is, and a {@code sqlite3.Statement} object returned by {@code con(sql)}.
 * Every function here runs under the connection lock ({@code DbState.lock}).
 */
final class Sqlite3Statement {
    private Sqlite3Statement() {}

    static final int SQLITE_OK = 0, SQLITE_MISUSE = 21, SQLITE_ROW = 100, SQLITE_DONE = 101;
    private static final int SQLITE_NOMEM = 7, LIMIT_SQL_LENGTH = 1;
    private static final int T_INTEGER = 1, T_FLOAT = 2, T_TEXT = 3, T_NULL = 5;

    private static MethodHandle h(String name, FunctionDescriptor d) { return Sqlite3Native.fn(name, d); }

    private static final MethodHandle PREPARE = h("sqlite3_prepare_v2", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT, ADDRESS, ADDRESS));
    private static final MethodHandle FINALIZE = h("sqlite3_finalize", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle RESET = h("sqlite3_reset", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle STEP = h("sqlite3_step", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle BUSY = h("sqlite3_stmt_busy", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle READONLY = h("sqlite3_stmt_readonly", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle LIMIT = h("sqlite3_limit", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT));
    private static final MethodHandle ERRCODE = h("sqlite3_errcode", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle CHANGES = h("sqlite3_changes", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle LAST_ROWID = h("sqlite3_last_insert_rowid", FunctionDescriptor.of(JAVA_LONG, ADDRESS));
    private static final MethodHandle PARAM_COUNT = h("sqlite3_bind_parameter_count", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle PARAM_NAME = h("sqlite3_bind_parameter_name", FunctionDescriptor.of(ADDRESS, ADDRESS, JAVA_INT));
    private static final MethodHandle BIND_NULL = h("sqlite3_bind_null", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT));
    private static final MethodHandle BIND_INT64 = h("sqlite3_bind_int64", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_LONG));
    private static final MethodHandle BIND_DOUBLE = h("sqlite3_bind_double", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_DOUBLE));
    private static final MethodHandle BIND_TEXT = h("sqlite3_bind_text", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, ADDRESS, JAVA_INT, ADDRESS));
    private static final MethodHandle BIND_BLOB = h("sqlite3_bind_blob", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, ADDRESS, JAVA_INT, ADDRESS));
    private static final MethodHandle COLUMN_COUNT = h("sqlite3_column_count", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle DATA_COUNT = h("sqlite3_data_count", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle COLUMN_NAME = h("sqlite3_column_name", FunctionDescriptor.of(ADDRESS, ADDRESS, JAVA_INT));
    private static final MethodHandle COLUMN_TYPE = h("sqlite3_column_type", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT));
    private static final MethodHandle COLUMN_INT64 = h("sqlite3_column_int64", FunctionDescriptor.of(JAVA_LONG, ADDRESS, JAVA_INT));
    private static final MethodHandle COLUMN_DOUBLE = h("sqlite3_column_double", FunctionDescriptor.of(JAVA_DOUBLE, ADDRESS, JAVA_INT));
    private static final MethodHandle COLUMN_TEXT = h("sqlite3_column_text", FunctionDescriptor.of(ADDRESS, ADDRESS, JAVA_INT));
    private static final MethodHandle COLUMN_BLOB = h("sqlite3_column_blob", FunctionDescriptor.of(ADDRESS, ADDRESS, JAVA_INT));
    private static final MethodHandle COLUMN_BYTES = h("sqlite3_column_bytes", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT));

    static volatile PyClass statementC;

    /** One prepared statement. {@code st} is NULL for an empty statement (only white space or comments) and null once finalized. */
    static final class StmtState implements Sqlite3Connection.Live {
        volatile MemorySegment st;
        final Sqlite3Connection.DbState db;
        final boolean isDml;
        /** Holders (cache, cursors, Statement objects); under the connection lock. */
        int holders;

        StmtState(MemorySegment st, Sqlite3Connection.DbState db, boolean isDml) { this.st = st; this.db = db; this.isDml = isDml; }

        boolean empty() { return st != null && st.address() == 0; }

        /** Finalizes the statement now (connection close, or the last holder let go). Under the connection lock. */
        @Override public void closeNative() {
            MemorySegment s = st;
            st = null;
            db.live.remove(this);
            if (s != null && s.address() != 0) {
                try {
                    int ignored = (int) FINALIZE.invokeExact(s);
                } catch (Throwable t) {
                    throw Sqlite3Native.rethrow(t);
                }
                Sqlite3Callbacks.discardPending(db);   // the finalize joined the statement's worker threads
            }
        }
    }

    /** The class of {@code con(sql)} results: sealed, not constructible, not exported. */
    static void define() {
        PyClass c = NativeTypes.define("sqlite3", "Statement", null);
        PyRuntime.classAddMethodEx(c, "__new__", Sqlite3Statement.class, "statementNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(c, "__new__", c.methods.get("__new__").function);
        NativeTypes.finish(c);
        NativeTypes.seal(c);
        statementC = c;
    }

    public static Object statementNew(Object cls, Object args, Object kwargs) {
        throw new PyException("TypeError", "cannot create 'sqlite3.Statement' instances");
    }

    /** A {@code sqlite3.Statement} object holding {@code s}; a Cleaner lets go of it when the object is collected. */
    static Object statementObject(StmtState s) {
        s.holders++;
        PyInstance inst = NativeTypes.newInstance(statementC, s);
        Sqlite3Connection.CLEANER.register(inst, () -> Sqlite3Callbacks.withoutPython(() -> releaseLocked(s)));
        return inst;
    }

    // ---- creation ----------------------------------------------------------------------------------------------------

    /** CPython's {@code pysqlite_statement_create}: the size and NUL checks, prepare, the one-statement rule, {@code is_dml}. */
    static StmtState create(Sqlite3Connection.DbState d, String sql) {
        byte[] b = CodecsCore.encodeUtf8(sql, "strict");
        MemorySegment db = d.db;
        if (b.length > limit(db, LIMIT_SQL_LENGTH)) throw Sqlite3Module.error(Sqlite3Module.dataErrorC, "query string is too large");
        if (sql.indexOf('\0') >= 0) throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, "the query contains a null character");
        MemorySegment stmt;
        long tail;
        try (Arena arena = Arena.ofConfined()) {
            MemorySegment text = arena.allocate(b.length + 1L);
            MemorySegment.copy(b, 0, text, JAVA_BYTE, 0, b.length);
            MemorySegment out = arena.allocate(ADDRESS), tailOut = arena.allocate(ADDRESS);
            out.set(ADDRESS, 0, MemorySegment.NULL);
            int rc = guarded(d, () -> (int) PREPARE.invokeExact(db, text, b.length + 1, out, tailOut), () -> finalizeRaw(out.get(ADDRESS, 0)));
            if (rc != SQLITE_OK) throw fromDb(db, rc);
            stmt = out.get(ADDRESS, 0);
            tail = tailOut.get(ADDRESS, 0).address() - text.address();
        }
        if (lstrip(b, (int) tail) >= 0) {
            PyException e = Sqlite3Module.error(Sqlite3Module.programmingErrorC, "You can only execute one statement at a time.");
            int rc = finalizeRaw(stmt);
            if (rc != SQLITE_OK && LangVersion.atLeast(3, 15)) throw chained(Sqlite3Module.error(Sqlite3Module.internalErrorC, "cannot finalize statement"), e);
            throw e;
        }
        int p = lstrip(b, 0);
        boolean dml = p >= 0 && (prefix(b, p, "insert") || prefix(b, p, "update") || prefix(b, p, "delete") || prefix(b, p, "replace"));
        StmtState s = new StmtState(stmt, d, dml);
        if (stmt.address() != 0) d.live.add(s);
        return s;
    }

    /** {@code set_error_from_db}; when the connection reports no error, {@code set_error_from_code(rc)} so a failure never passes silently. */
    private static PyException fromDb(MemorySegment db, int rc) {
        PyException e = Sqlite3Module.raiseFromDb(db);
        return e != null ? e : Sqlite3Module.raiseFromCode(rc);
    }

    static PyException chained(PyException outer, PyException inner) {
        outer.context = ExceptionGroupSupport.instanceFor(inner);
        return outer;
    }

    /** CPython's {@code lstrip_sql} on UTF-8 bytes from {@code pos}: the index of the first byte that is not white space or comment, or -1. */
    static int lstrip(byte[] b, int pos) {
        int n = b.length;
        for (; pos < n; pos++) {
            int c = b[pos];
            if (c == ' ' || c == '\t' || c == '\f' || c == '\n' || c == '\r') continue;
            if (c == '-' && pos + 1 < n && b[pos + 1] == '-') {
                pos += 2;
                while (pos < n && b[pos] != '\n') pos++;
                if (pos >= n) return -1;
                continue;
            }
            if (c == '/' && pos + 1 < n && b[pos + 1] == '*') {
                pos += 2;
                while (pos < n && (b[pos] != '*' || pos + 1 >= n || b[pos + 1] != '/')) pos++;
                if (pos >= n) return -1;
                pos++;
                continue;
            }
            return pos;
        }
        return -1;
    }

    /** {@code PyOS_strnicmp(p, word, len(word)) == 0}. */
    private static boolean prefix(byte[] b, int p, String word) {
        if (p + word.length() > b.length) return false;
        for (int i = 0; i < word.length(); i++) {
            int c = b[p + i];
            if (c >= 'A' && c <= 'Z') c += 'a' - 'A';
            if (c != word.charAt(i)) return false;
        }
        return true;
    }

    /**
     * CPython's {@code connection_exec_stmt}: prepare, one step, finalize; an error is {@code set_error_from_db}. Used by
     * {@code autocommit=False} (BEGIN at connect, ROLLBACK at close) and by the transaction code of ticket 5.
     */
    static void exec(Sqlite3Connection.DbState d, String sql) {
        MemorySegment db = d.db;
        int rc;
        try (Arena arena = Arena.ofConfined()) {
            MemorySegment text = Sqlite3Native.utf8(arena, sql);
            MemorySegment out = arena.allocate(ADDRESS);
            out.set(ADDRESS, 0, MemorySegment.NULL);
            rc = guarded(d, () -> (int) PREPARE.invokeExact(db, text, (int) text.byteSize(), out, MemorySegment.NULL), () -> finalizeRaw(out.get(ADDRESS, 0)));
            if (rc == SQLITE_OK) {
                MemorySegment stmt = out.get(ADDRESS, 0);
                guarded(d, () -> (int) STEP.invokeExact(stmt), () -> finalizeRaw(stmt));
                rc = finalizeRaw(stmt);
            }
        }
        if (rc != SQLITE_OK) throw fromDb(db, rc);
    }

    /** A native call that can run a Python callback (prepare: authorizer; step: functions, progress, trace). */
    @FunctionalInterface
    interface NativeCall {
        int call() throws Throwable;
    }

    /**
     * Every native call that can run a callback goes through here: the call, then {@code Sqlite3Callbacks.rethrowPending}
     * (1.6), which runs {@code cleanup} (the caller's clean-up of what the call left, such as finalizing the statement just
     * prepared) exactly when it raises a pending callback exception. Returns the call's result code.
     */
    static int guarded(Sqlite3Connection.DbState d, NativeCall call, Runnable cleanup) {
        int rc;
        try {
            rc = call.call();
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
        Sqlite3Callbacks.rethrowPending(d, cleanup);
        return rc;
    }

    /** The native statement; ProgrammingError once {@code close()} or a re-{@code __init__} finalized it (plan 1.8). */
    static MemorySegment live(StmtState s) {
        MemorySegment st = s.st;
        if (st == null || s.db.db == null) throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, "Cannot operate on a closed database.");
        return st;
    }

    // ---- holders ------------------------------------------------------------------------------------------------------

    /** One holder lets go; the last one finalizes. Under the connection lock. */
    static void release(StmtState s) {
        if (--s.holders <= 0 && s.st != null) s.closeNative();
    }

    /** {@link #release} from a Cleaner thread: takes the lock, does nothing once the connection is closed (close finalized it). */
    static void releaseLocked(StmtState s) {
        s.db.lock.lock();
        try {
            if (s.db.db != null) release(s);
        } finally {
            s.db.lock.unlock();
        }
    }

    // ---- native wrappers (an empty statement behaves as SQLite does for a NULL statement pointer) --------------------

    static int limit(MemorySegment db, int id) {
        try {
            return (int) LIMIT.invokeExact(db, id, -1);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    static int sqlLengthLimit(MemorySegment db) { return limit(db, LIMIT_SQL_LENGTH); }

    static int finalizeRaw(MemorySegment stmt) {
        if (stmt.address() == 0) return SQLITE_OK;
        try {
            return (int) FINALIZE.invokeExact(stmt);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    /** {@code stmt_reset}: SQLITE_OK for an empty or finalized statement. */
    static int reset(StmtState s) {
        MemorySegment st = s.st;
        if (st == null || st.address() == 0) return SQLITE_OK;
        try {
            return (int) RESET.invokeExact(st);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    /**
     * {@link #reset}, then drops an exception the statement's worker threads left in {@code pending} (the reset joined
     * them; CPython drops a worker thread's exception). For every reset outside {@link #guarded}.
     */
    static int resetDiscard(StmtState s) {
        int rc = reset(s);
        Sqlite3Callbacks.discardPending(s.db);
        return rc;
    }

    /**
     * {@code sqlite3_step}; SQLITE_MISUSE for an empty statement (SQLite's answer for NULL). A pending callback exception
     * resets the statement first, which joins SQLite's worker threads.
     */
    static int step(StmtState s) {
        MemorySegment st = live(s);
        if (st.address() == 0) return SQLITE_MISUSE;
        return guarded(s.db, () -> (int) STEP.invokeExact(st), () -> reset(s));
    }

    /** {@code sqlite3_step} of an unowned statement (executescript); a pending callback exception finalizes it first. */
    static int stepRaw(Sqlite3Connection.DbState d, MemorySegment st) {
        return guarded(d, () -> (int) STEP.invokeExact(st), () -> finalizeRaw(st));
    }

    /** Prepares the first statement of {@code text}; returns {rc, stmt address, tail address}. */
    static long[] prepareRaw(Sqlite3Connection.DbState d, MemorySegment text, int length) {
        try (Arena arena = Arena.ofConfined()) {
            MemorySegment out = arena.allocate(ADDRESS), tailOut = arena.allocate(ADDRESS);
            out.set(ADDRESS, 0, MemorySegment.NULL);
            MemorySegment db = d.db;
            int rc = guarded(d, () -> (int) PREPARE.invokeExact(db, text, length, out, tailOut), () -> finalizeRaw(out.get(ADDRESS, 0)));
            return new long[]{rc, out.get(ADDRESS, 0).address(), tailOut.get(ADDRESS, 0).address()};
        }
    }

    static boolean busy(StmtState s) {
        MemorySegment st = live(s);
        return st.address() != 0 && call(BUSY, st) != 0;
    }

    static boolean readonly(StmtState s) {
        MemorySegment st = live(s);
        return st.address() == 0 || call(READONLY, st) != 0;
    }

    static int columnCount(StmtState s) {
        MemorySegment st = live(s);
        return st.address() == 0 ? 0 : call(COLUMN_COUNT, st);
    }

    static int errcode(MemorySegment db) { return call(ERRCODE, db); }

    static long changes(MemorySegment db) { return call(CHANGES, db); }

    static long lastInsertRowid(MemorySegment db) {
        try {
            return (long) LAST_ROWID.invokeExact(db);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    private static int call(MethodHandle h, MemorySegment p) {
        try {
            return (int) h.invokeExact(p);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    private static MemorySegment ptr(MethodHandle h, MemorySegment st, int i) {
        try {
            return (MemorySegment) h.invokeExact(st, i);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    private static int intAt(MethodHandle h, MemorySegment st, int i) {
        try {
            return (int) h.invokeExact(st, i);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    /** The bytes of a NUL-terminated C string (no decoding). */
    static byte[] cstr(MemorySegment p) {
        if (p.address() == 0) return null;
        MemorySegment all = p.reinterpret(Long.MAX_VALUE);
        long n = 0;
        while (all.get(JAVA_BYTE, n) != 0) n++;
        return Sqlite3Native.bytes(p, n);
    }

    /** {@code sqlite3_column_name} decoded (strict UTF-8, as {@code PyUnicode_FromStringAndSize}); NULL is MemoryError. */
    static String columnName(StmtState s, int i) {
        byte[] b = cstr(ptr(COLUMN_NAME, live(s), i));
        if (b == null) throw new PyException("MemoryError", null);
        return CodecsCore.decodeUtf8(b, "strict", true, new int[1]);
    }

    // ---- binding (cursor.c bind_parameters / bind_param) --------------------------------------------------------------

    /** CPython's {@code bind_parameters}: a sequence for qmark placeholders, a dict for named ones. */
    static void bindParameters(Sqlite3Connection.ConnState conn, StmtState s, Object parameters) {
        MemorySegment st0 = live(s);
        int needed = st0.address() == 0 ? 0 : call(PARAM_COUNT, st0);
        Object u = NativeSubclass.unwrap(parameters);
        boolean exact = parameters instanceof PyTuple || parameters instanceof List<?>;
        if (exact || (!(u instanceof PyDict) && isSequence(parameters))) {
            long n = parameters instanceof PyTuple t ? t.items.size() : parameters instanceof List<?> l ? l.size()
                : ((Number) PyRuntime.len(parameters)).longValue();
            if (n != needed) {
                throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, "Incorrect number of bindings supplied. The current statement uses "
                    + needed + ", and there are " + n + " supplied.");
            }
            for (int i = 0; i < n; i++) {
                String name = parameterName(s, i + 1);
                if (name != null && name.charAt(0) != '?') namedWithSequence(i + 1, name);
                Object item = parameters instanceof PyTuple t ? t.items.get(i) : parameters instanceof List<?> l ? l.get(i)
                    : PyRuntime.getitem(parameters, (long) i);
                Object value = Sqlite3Types.adapt(conn, item);
                live(s);   // __getitem__ or an adapter may have closed the connection
                bindChecked(s, i + 1, value);
            }
        } else if (u instanceof PyDict) {
            for (int i = 1; i <= needed; i++) {
                String name = parameterName(s, i);
                if (name == null) {
                    throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, "Binding " + i + " has no name, but you supplied a dictionary (which has only names).");
                }
                String key = name.substring(1);
                Object item;
                try {
                    item = PyRuntime.getitem(parameters, key);
                } catch (PyException e) {
                    if (!PyRuntime.exceptionMatches(e, "KeyError")) throw e;
                    throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, "You did not supply a value for binding parameter :" + key + ".");
                }
                Object value = Sqlite3Types.adapt(conn, item);
                live(s);   // __getitem__, __missing__ or an adapter may have closed the connection
                bindChecked(s, i, value);
            }
        } else {
            throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, "parameters are of unsupported type");
        }
    }

    /** 3.13: DeprecationWarning; 3.14+: ProgrammingError. */
    private static void namedWithSequence(int i, String name) {
        String text = "Binding " + i + " ('" + name + "') is a named parameter, but you supplied a sequence which requires nameless (qmark) placeholders.";
        if (LangVersion.atLeast(3, 14)) throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, text);
        Sqlite3Connection.deprecation(text + " Starting with Python 3.14 an sqlite3.ProgrammingError will be raised.");
    }

    /** {@code PySequence_Check} for anything that is not a dict: the type has {@code __getitem__}. */
    private static boolean isSequence(Object o) {
        if (o instanceof PyInstance i) return i.cls.lookupMethod("__getitem__") != null || i.payload != null && isSequence(i.payload);
        if (o == null || o instanceof Map<?, ?> || o instanceof java.util.Set<?>) return false;
        return PyRuntime.getattrDefault(o, "__getitem__", Sqlite3Args.MISSING) != Sqlite3Args.MISSING;
    }

    private static String parameterName(StmtState s, int i) {
        byte[] b = cstr(ptr(PARAM_NAME, live(s), i));
        return b == null ? null : CodecsCore.decodeUtf8(b, "replace", true, new int[1]);
    }

    /** {@code bind_param} plus the caller's error handling: a failed bind is {@code set_error_from_db}, chained to a Python error. */
    private static void bindChecked(StmtState s, int pos, Object value) {
        PyException python = null;
        int rc;
        try {
            rc = bindValue(s, pos, value);
        } catch (PyException e) {
            python = e;
            rc = 1;
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
        if (rc == SQLITE_OK) return;
        PyException db = Sqlite3Module.raiseFromDb(s.db.db);
        if (db == null) {
            if (python != null) throw python;
            return;
        }
        throw python != null ? chained(db, python) : db;
    }

    private static int bindValue(StmtState s, int pos, Object v) throws Throwable {
        MemorySegment st = live(s);
        if (v == null) return (int) BIND_NULL.invokeExact(st, pos);
        Object u = NativeSubclass.unwrap(v);
        if (u instanceof Boolean b) return (int) BIND_INT64.invokeExact(st, pos, b ? 1L : 0L);
        if (u instanceof Long l) return (int) BIND_INT64.invokeExact(st, pos, (long) l);
        if (u instanceof BigInteger b) {
            if (b.bitLength() > 63) throw new PyException("OverflowError", "Python int too large to convert to SQLite INTEGER");
            return (int) BIND_INT64.invokeExact(st, pos, b.longValue());
        }
        if (u instanceof Double d) return (int) BIND_DOUBLE.invokeExact(st, pos, (double) d);
        if (u instanceof String str) return bindBytes(BIND_TEXT, st, pos, CodecsCore.encodeUtf8(str, "strict"));
        if (isBuffer(v, u)) return bindBytes(BIND_BLOB, st, pos, IoUtil.bytesLike(v));
        throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, "Error binding parameter " + pos + ": type '" + PyRuntime.typeName(v) + "' is not supported");
    }

    /** Text and blob binds copy through a confined arena (SQLITE_TRANSIENT); a zero-length value still gets a non-NULL pointer. */
    private static int bindBytes(MethodHandle bind, MemorySegment st, int pos, byte[] b) throws Throwable {
        try (Arena arena = Arena.ofConfined()) {
            MemorySegment seg = arena.allocate(Math.max(1, b.length));
            MemorySegment.copy(b, 0, seg, JAVA_BYTE, 0, b.length);
            return (int) bind.invokeExact(st, pos, seg, b.length, Sqlite3Native.TRANSIENT);
        }
    }

    /** {@code PyObject_CheckBuffer}. */
    private static boolean isBuffer(Object v, Object u) {
        return u instanceof PyBytes || u instanceof PyByteSequence || u instanceof PyMemoryView || ArrayModule.asArray(u) != null || BufferProtocol.exports(v);
    }

    // ---- rows ---------------------------------------------------------------------------------------------------------

    /**
     * The current row as raw values: None, int, float, {@code byte[]} for TEXT (decoded by {@code Sqlite3Types.convertRow},
     * which owns {@code text_factory}), {@code bytes} for BLOB. Copied out at once (the pointers die at the next step).
     */
    static Object[] readRow(StmtState s) {
        MemorySegment st = live(s);
        int n = call(DATA_COUNT, st);
        Object[] row = new Object[n];
        try {
            for (int i = 0; i < n; i++) {
                int type = (int) COLUMN_TYPE.invokeExact(st, i);
                switch (type) {
                    case T_NULL -> row[i] = null;
                    case T_INTEGER -> row[i] = (long) COLUMN_INT64.invokeExact(st, i);
                    case T_FLOAT -> row[i] = (double) COLUMN_DOUBLE.invokeExact(st, i);
                    case T_TEXT -> row[i] = columnBytes(s, COLUMN_TEXT, i);
                    default -> row[i] = new PyBytes(columnBytes(s, COLUMN_BLOB, i));
                }
            }
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
        return row;
    }

    /** {@code column_text} / {@code column_blob} then {@code column_bytes}; a NULL pointer with SQLITE_NOMEM is MemoryError. */
    static byte[] columnBytes(StmtState s, MethodHandle which, int i) {
        MemorySegment st = live(s);
        MemorySegment p = ptr(which, st, i);
        if (p.address() == 0 && errcode(s.db.db) == SQLITE_NOMEM) throw new PyException("MemoryError", null);
        int n = intAt(COLUMN_BYTES, st, i);
        return Sqlite3Native.bytes(p, n);
    }

    /** The bytes {@code sqlite3_column_blob} gives for column {@code i} of the current row (what converters receive). */
    static byte[] columnBlob(StmtState s, int i) { return columnBytes(s, COLUMN_BLOB, i); }

    /**
     * TEXT decoded strictly; on failure CPython's {@code OperationalError("Could not decode to UTF-8 column '<name>' with
     * text '<text>'")}, formatted into a 199-byte buffer and decoded as ASCII with errors="replace".
     */
    static String decodeText(StmtState s, int i, byte[] text) {
        return decodeText(s, i, text, null);
    }

    /** The raw bytes of column {@code i}'s name, for a cursor that buffers rows after resetting its statement. */
    static byte[] columnNameBytes(StmtState s, int i) {
        byte[] name = cstr(ptr(COLUMN_NAME, live(s), i));
        if (name == null) throw new PyException("MemoryError", null);
        return name;
    }

    /** As above; {@code names} (when not null, and {@code s} is then not used) are the copied column names of a buffered row. */
    static String decodeText(StmtState s, int i, byte[] text, byte[][] names) {
        try {
            return CodecsCore.decodeUtf8(text, "strict", true, new int[1]);
        } catch (PyException e) {
            if (!PyRuntime.exceptionMatches(e, "UnicodeDecodeError")) throw e;
        }
        byte[] name = names != null ? names[i] : columnNameBytes(s, i);   // a converter or text_factory may have closed the connection
        java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
        out.writeBytes("Could not decode to UTF-8 column '".getBytes(java.nio.charset.StandardCharsets.US_ASCII));
        out.writeBytes(name);
        out.writeBytes("' with text '".getBytes(java.nio.charset.StandardCharsets.US_ASCII));
        for (byte b : text) {
            if (b == 0) break;
            out.write(b);
        }
        out.write('\'');
        byte[] msg = out.toByteArray();
        StringBuilder sb = new StringBuilder();
        for (int k = 0; k < Math.min(msg.length, 198); k++) sb.append(msg[k] >= 0 ? (char) msg[k] : '�');
        throw Sqlite3Module.error(Sqlite3Module.operationalErrorC, sb.toString());
    }
}
