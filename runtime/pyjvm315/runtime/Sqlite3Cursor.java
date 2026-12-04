// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.JAVA_BYTE;

import java.lang.foreign.Arena;
import java.lang.foreign.MemorySegment;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;
import java.util.Map;

/**
 * {@code sqlite3.Cursor} (CPython's {@code cursor.c}): {@code execute}, {@code executemany}, {@code executescript}, the
 * fetch family and iteration, the attributes. Every operation holds the connection lock (plan 1.6). The statement a
 * cursor is iterating is held through a {@link Hold}, which a Cleaner releases when the cursor is collected (1.8).
 */
final class Sqlite3Cursor {
    private Sqlite3Cursor() {}

    private static final int SQLITE_OK = 0, SQLITE_ROW = 100, SQLITE_DONE = 101;
    private static final BigInteger UINT32_MAX = BigInteger.valueOf(0xFFFFFFFFL);

    static volatile PyClass cursorC;

    /** The statement a cursor holds; the Cleaner action, so it references no Python object. */
    static final class Hold {
        volatile Sqlite3Statement.StmtState stmt;

        /**
         * Cleaner: the cursor was collected; reset and let go of its statement unless the connection is closed. No Python
         * code runs here (plan 1.8): an abandoned aggregate's {@code finalize} is not called.
         */
        void reap() {
            Sqlite3Statement.StmtState s = stmt;
            if (s == null) return;
            s.db.lock.lock();
            try {
                if (stmt != s || s.db.db == null) return;
                stmt = null;
                Sqlite3Callbacks.withoutPython(() -> {
                    Sqlite3Statement.resetDiscard(s);
                    Sqlite3Statement.release(s);
                });
            } finally {
                s.db.lock.unlock();
            }
        }
    }

    /** The Python side of a cursor (in {@code NativeTypes.STATE}). Tickets 6 and 7 read {@code connection} and {@code rowFactory}. */
    static final class CursorState {
        final Hold hold = new Hold();
        Object connection;
        /** None or a tuple of 7-tuples. */
        Object description;
        /** {@code row_cast_map}: one converter or null per column, built by execute after each step (null without detect_types). */
        Object[] castMap;
        Object lastrowid;
        long rowcount = -1;
        long arraysize = 1;
        Object rowFactory;
        boolean closed;
        boolean locked;
        /**
         * Raw rows of a non-readonly, non-DML statement (a write PRAGMA) copied out at execute so the statement could be reset
         * at once: a write statement holds its autocommit until reset, and a dropped cursor is reset only by the Cleaner.
         * Null otherwise. {@code nextRow} converts them at fetch time.
         */
        java.util.ArrayDeque<Buffered> pending;
        /** The column names for the decode error of a buffered row. */
        byte[][] pendingNames;
        /** For a buffered DML: the changes count that becomes {@code rowcount} when the last buffered row is fetched, else -1. */
        long pendingChanges = -1;
    }

    /** One buffered row: raw values, and what a converter receives for each column that has one. */
    record Buffered(Object[] raw, byte[][] blobs) {}

    /** The state of an initialised cursor, else {@code ProgrammingError("Base Cursor.__init__ not called.")}. */
    static CursorState state(Object self) {
        if (self instanceof PyInstance i && i.slotValues.get(NativeTypes.STATE) instanceof CursorState c) return c;
        throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, "Base Cursor.__init__ not called.");
    }

    private static PyException programming(String text) { return Sqlite3Module.error(Sqlite3Module.programmingErrorC, text); }

    /**
     * CPython's {@code check_cursor} under the connection lock: closed cursor, thread, connection, recursive use. On success
     * the caller holds the lock and must release it.
     */
    private static Sqlite3Connection.ConnState enter(CursorState cs) {
        if (cs.closed) throw programming("Cannot operate on a closed cursor.");
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(cs.connection);
        c.d.lock.lock();
        try {
            c.checkThread();
            c.checkOpen();
            if (cs.locked) throw programming("Recursive use of cursors not allowed.");
            return c;
        } catch (RuntimeException e) {
            c.d.lock.unlock();
            throw e;
        }
    }

    /** {@code Py_XSETREF(self->statement, s)}: the cursor takes a hold on {@code s} and lets go of its previous statement. */
    private static void setStmt(CursorState cs, Sqlite3Statement.StmtState s) {
        Sqlite3Statement.StmtState old = cs.hold.stmt;
        if (s != null) s.holders++;
        cs.hold.stmt = s;
        if (old != null) Sqlite3Statement.releaseLocked(old);
    }

    /** CPython 3.15's {@code cursor_cannot_reset_stmt_error}; earlier lanes ignore a failed reset. */
    private static PyException cannotReset() { return Sqlite3Module.error(Sqlite3Module.internalErrorC, "cannot reset statement"); }

    private static boolean strictReset() { return LangVersion.atLeast(3, 15); }

    // ---- class --------------------------------------------------------------------------------------------------------

    static PyClass define() {
        Class<?> c = Sqlite3Cursor.class;
        PyClass cls = NativeTypes.define("sqlite3", "Cursor", null);
        NativeTypes.methodVarKw(cls, c, "__init__", "curInit", "self", "args", "kwargs", new PyDict());
        NativeTypes.method(cls, c, "__iter__", "curIter", "self");
        NativeTypes.method(cls, c, "__next__", "curNext", "self");
        NativeTypes.method(cls, c, "__setattr__", "curSetattr", "self,name,value");
        NativeTypes.methodVarKw(cls, c, "execute", "curExecute", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "executemany", "curExecutemany", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "executescript", "curExecutescript", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "fetchone", "curFetchone", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "fetchmany", "curFetchmany", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "fetchall", "curFetchall", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "close", "curClose", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "setinputsizes", "curSetinputsizes", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(cls, c, "setoutputsize", "curSetoutputsize", "self", "args", "kwargs", new PyDict());
        Sqlite3Connection.property(cls, "connection", (a, k) -> state(a.get(0)).connection, null, "readonly attribute");
        Sqlite3Connection.property(cls, "description", (a, k) -> state(a.get(0)).description, null, "readonly attribute");
        Sqlite3Connection.property(cls, "lastrowid", (a, k) -> state(a.get(0)).lastrowid, null, "readonly attribute");
        Sqlite3Connection.property(cls, "rowcount", (a, k) -> state(a.get(0)).rowcount, null, "readonly attribute");
        Sqlite3Connection.property(cls, "arraysize", (a, k) -> state(a.get(0)).arraysize, (a, k) -> {
            CursorState cs = state(a.get(0));
            cs.arraysize = uint32(a.get(1), true);
            return null;
        }, "attribute 'arraysize' of 'sqlite3.Cursor' objects cannot be deleted");
        Sqlite3Connection.property(cls, "row_factory", (a, k) -> state(a.get(0)).rowFactory, (a, k) -> {
            state(a.get(0)).rowFactory = a.get(1);
            return null;
        }, "cannot delete row_factory attribute");
        cursorC = cls;
        return cls;
    }

    public static Object curSetattr(Object self, Object name, Object value) { return Sqlite3Connection.setattrNoDict(self, name, value); }

    /**
     * {@code Cursor(connection, /)}: the variadic check of ticket 1 (c). Re-initialising clears the statement and the
     * attributes ({@code cursor.c} {@code pysqlite_cursor_init_impl}).
     */
    public static Object curInit(Object self, Object args, Object kwargs) {
        List<Object> a = Sqlite3Connection.pos(args);
        Sqlite3Args.noKeywords("Cursor()", Sqlite3Connection.kw(kwargs));
        Sqlite3Args.positional("Cursor", a, 1, 1);
        Object con = a.get(0);
        if (!(con instanceof PyInstance ci && ci.cls.mro.contains(Sqlite3Connection.connectionC))) {
            throw Sqlite3Args.badArgument("Cursor", "argument 1", "sqlite3.Connection", con);
        }
        PyInstance inst = (PyInstance) self;
        CursorState cs = inst.slotValues.get(NativeTypes.STATE) instanceof CursorState old ? old : null;
        if (cs != null && cs.locked) throw programming("Recursive use of cursors not allowed.");
        if (cs == null) {
            cs = new CursorState();
            Sqlite3Connection.CLEANER.register(self, cs.hold::reap);
        }
        cs.connection = con;
        cs.pending = null;
        setStmt(cs, null);
        cs.description = null;
        cs.lastrowid = null;
        cs.arraysize = 1;
        cs.closed = false;
        cs.rowcount = -1;
        cs.rowFactory = null;
        if (ci.slotValues.get(NativeTypes.STATE) instanceof Sqlite3Connection.ConnState c) c.checkThread();
        NativeTypes.setState(self, cs);
        return null;
    }

    public static Object curIter(Object self) { return self; }

    public static Object curNext(Object self) {
        Object[] r = nextRow(self);
        if (r == null) throw new PyException("StopIteration", null);
        return r[0];
    }

    // ---- execute -------------------------------------------------------------------------------------------------------

    public static Object curExecute(Object self, Object args, Object kwargs) {
        List<Object> a = Sqlite3Connection.pos(args);
        Sqlite3Args.noKeywords("Cursor.execute()", Sqlite3Connection.kw(kwargs));
        Sqlite3Args.positional("execute", a, 1, 2);
        String sql = Sqlite3Connection.str(a.get(0));
        if (sql == null) throw Sqlite3Args.badArgument("execute", "argument 1", "str", a.get(0));
        return execute(self, false, sql, a.size() > 1 ? a.get(1) : Sqlite3Args.MISSING);
    }

    public static Object curExecutemany(Object self, Object args, Object kwargs) {
        List<Object> a = Sqlite3Connection.pos(args);
        Sqlite3Args.noKeywords("Cursor.executemany()", Sqlite3Connection.kw(kwargs));
        Sqlite3Args.positional("executemany", a, 2, 2);
        String sql = Sqlite3Connection.str(a.get(0));
        if (sql == null) throw Sqlite3Args.badArgument("executemany", "argument 1", "str", a.get(0));
        return execute(self, true, sql, a.get(1));
    }

    /** The statement for {@code sql}: from the cache (prepared and cached on a miss), or uncached when caching is off. */
    private static Sqlite3Statement.StmtState fromCache(Sqlite3Connection.DbState d, String sql) {
        if (d.cacheSize <= 0) return Sqlite3Statement.create(d, sql);
        Sqlite3Statement.StmtState s = d.cache.get(sql);
        if (s != null && s.st != null) return s;
        s = Sqlite3Statement.create(d, sql);
        s.holders++;
        d.cache.put(sql, s);
        return s;
    }

    /** CPython's {@code _pysqlite_query_execute}; {@code second} is MISSING for {@code execute(sql)}. */
    static Object execute(Object self, boolean multiple, String sql, Object second) {
        CursorState cs = state(self);
        Sqlite3Connection.ConnState c = enter(cs);
        Sqlite3Connection.DbState d = c.d;
        try {
            cs.locked = true;
            try {
                Iterator<?> params = multiple ? (Iterator<?>) PyRuntime.iter(second)
                    : java.util.Collections.singletonList(second == Sqlite3Args.MISSING ? new PyTuple() : second).iterator();
                cs.description = null;
                cs.pending = null;
                Sqlite3Statement.StmtState held = cs.hold.stmt;
                if (held != null && Sqlite3Statement.resetDiscard(held) != SQLITE_OK && strictReset()) return resetFailure(cs);
                setStmt(cs, null);
                Sqlite3Statement.StmtState s = fromCache(d, sql);
                setStmt(cs, s);
                if (multiple && Sqlite3Statement.readonly(s)) throw programming("executemany() can only execute DML statements.");
                if (Sqlite3Statement.busy(s)) {
                    setStmt(cs, null);
                    s = Sqlite3Statement.create(d, sql);
                    setStmt(cs, s);
                }
                if (Sqlite3Statement.resetDiscard(s) != SQLITE_OK && strictReset()) return resetFailure(cs);
                cs.rowcount = s.isDml ? 0 : -1;
                Sqlite3Txn.beforeExecute(c, s);
                boolean silent = false;
                while (params.hasNext()) {
                    Object p = params.next();
                    Sqlite3Statement.live(s);   // the parameter iterator may have closed the connection
                    Sqlite3Statement.bindParameters(c, s, p);
                    int rc = Sqlite3Statement.step(s);
                    if (rc != SQLITE_DONE && rc != SQLITE_ROW) {
                        PyException e = Sqlite3Module.raiseFromDb(d.db);
                        if (e != null) throw e;
                        silent = true;
                        break;
                    }
                    cs.castMap = Sqlite3Types.buildCastMap(c, s);
                    if (cs.description == null) describe(c, cs, s);
                    boolean buffered = false;
                    // the last (or only) parameter set left a row in a write statement: copy the rows out and reset now. A further
                    // parameter set is not buffered for: CPython's bind on the still-active statement is the InterfaceError.
                    if (rc == SQLITE_ROW && !params.hasNext() && (s.isDml || !Sqlite3Statement.readonly(s))) {
                        rc = bufferRows(cs, d, s);
                        buffered = rc == SQLITE_DONE;
                    }
                    if (rc == SQLITE_DONE) {
                        if (s.isDml && !buffered) cs.rowcount += Sqlite3Statement.changes(d.db);
                        if (Sqlite3Statement.resetDiscard(s) != SQLITE_OK && strictReset()) return resetFailure(cs);
                    }
                }
                if (!multiple && !silent) cs.lastrowid = Sqlite3Statement.lastInsertRowid(d.db);
            } catch (RuntimeException e) {
                cs.locked = false;
                throw failed(cs, d, e);
            } catch (Error e) {
                cs.locked = false;
                failed(cs, d, null);
                throw e;
            }
            cs.locked = false;
            Sqlite3Statement.StmtState s = cs.hold.stmt;
            if (s != null && (s.st == null || d.db == null || !Sqlite3Statement.busy(s))) setStmt(cs, null);
            return self;
        } finally {
            d.lock.unlock();
        }
    }

    /**
     * A write statement (DML with RETURNING, or a write PRAGMA such as {@code journal_mode=wal}) returned a row: copy that row
     * and the rest out, so the caller can reset the statement now. SQLite does not autocommit a write statement until it is
     * reset, and a cursor the program drops is reset only by the Cleaner, which would leave a later write uncommitted (lost
     * at exit, SQLITE_BUSY for other connections). Returns the final step code.
     */
    private static int bufferRows(CursorState cs, Sqlite3Connection.DbState d, Sqlite3Statement.StmtState s) {
        java.util.ArrayDeque<Buffered> rows = new java.util.ArrayDeque<>();
        int n = Sqlite3Statement.columnCount(s);
        byte[][] names = new byte[n][];
        for (int i = 0; i < n; i++) names[i] = Sqlite3Statement.columnNameBytes(s, i);
        int rc = SQLITE_ROW;
        while (rc == SQLITE_ROW) {
            Object[] raw = Sqlite3Statement.readRow(s);
            byte[][] blobs = null;
            Object[] cast = cs.castMap;
            for (int i = 0; cast != null && i < cast.length && i < raw.length; i++) {
                if (cast[i] == null) continue;
                if (blobs == null) blobs = new byte[raw.length][];
                blobs[i] = Sqlite3Statement.columnBlob(s, i);
            }
            rows.add(new Buffered(raw, blobs));
            rc = Sqlite3Statement.step(s);
        }
        if (rc != SQLITE_DONE) {
            PyException e = Sqlite3Module.raiseFromDb(d.db);
            if (e != null) throw e;
            return rc;
        }
        cs.pending = rows;
        cs.pendingNames = names;
        // CPython sets rowcount (= sqlite3_changes) when the fetch of the last row steps to DONE, not at execute
        cs.pendingChanges = s.isDml ? Sqlite3Statement.changes(d.db) : -1;
        return rc;
    }

    /** The error path of {@code _pysqlite_query_execute}: reset and drop the statement, rowcount -1. */
    private static RuntimeException failed(CursorState cs, Sqlite3Connection.DbState d, RuntimeException e) {
        cs.pending = null;
        Sqlite3Statement.StmtState s = cs.hold.stmt;
        if (s != null) {
            int state = d.db == null ? SQLITE_OK : Sqlite3Statement.errcode(d.db);
            int rc = Sqlite3Statement.resetDiscard(s);
            setStmt(cs, null);
            if (state == SQLITE_OK && rc != SQLITE_OK && strictReset() && e instanceof PyException pe) {
                cs.rowcount = -1;
                return Sqlite3Statement.chained(cannotReset(), pe);
            }
        }
        cs.rowcount = -1;
        return e;
    }

    private static Object resetFailure(CursorState cs) {
        cs.locked = false;
        cs.rowcount = -1;
        setStmt(cs, null);
        throw cannotReset();
    }

    /** {@code description} from the column names (hook {@code Sqlite3Types.describe} for {@code PARSE_COLNAMES}). */
    private static void describe(Sqlite3Connection.ConnState c, CursorState cs, Sqlite3Statement.StmtState s) {
        int n = Sqlite3Statement.columnCount(s);
        if (n == 0) return;
        Object[] items = new Object[n];
        for (int i = 0; i < n; i++) {
            items[i] = NativeTypes.tuple(Sqlite3Types.describe(c, Sqlite3Statement.columnName(s, i)), null, null, null, null, null, null);
        }
        cs.description = NativeTypes.tuple(items);
    }

    // ---- executescript -------------------------------------------------------------------------------------------------

    public static Object curExecutescript(Object self, Object args, Object kwargs) {
        return executescript(self, Sqlite3Args.one("Cursor.executescript()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs)));
    }

    /** CPython's {@code pysqlite_cursor_executescript_impl}: prepare, step to the end and finalize each statement of the script. */
    static Object executescript(Object self, Object script) {
        String sql = Sqlite3Connection.str(script);
        if (sql == null) throw Sqlite3Args.badArgument("executescript", "argument", "str", script);
        byte[] b = CodecsCore.encodeUtf8(sql, "strict");
        for (byte x : b) {
            if (x == 0) throw new PyException("ValueError", "embedded null character");
        }
        CursorState cs = state(self);
        Sqlite3Connection.ConnState c = enter(cs);
        Sqlite3Connection.DbState d = c.d;
        try {
            if (b.length > Sqlite3Statement.sqlLengthLimit(d.db)) throw Sqlite3Module.error(Sqlite3Module.dataErrorC, "query string is too large");
            Sqlite3Txn.beforeScript(c);
            try (Arena arena = Arena.ofConfined()) {
                MemorySegment text = arena.allocate(b.length + 1L);
                MemorySegment.copy(b, 0, text, JAVA_BYTE, 0, b.length);
                long offset = 0;
                while (true) {
                    long[] r = Sqlite3Statement.prepareRaw(d, text.asSlice(offset), (int) (b.length - offset) + 1);
                    int rc = (int) r[0];
                    if (rc == SQLITE_OK) {
                        MemorySegment st = MemorySegment.ofAddress(r[1]);
                        if (r[1] != 0) {
                            int step;
                            do {
                                step = Sqlite3Statement.stepRaw(d, st);
                            } while (step == SQLITE_ROW);
                        }
                        rc = Sqlite3Statement.finalizeRaw(st);
                    }
                    if (rc != SQLITE_OK) {
                        PyException e = Sqlite3Module.raiseFromDb(d.db);
                        throw e != null ? e : Sqlite3Module.raiseFromCode(rc);
                    }
                    offset = r[2] - text.address();
                    if (offset >= b.length || text.get(JAVA_BYTE, offset) == 0) break;
                }
            }
            return self;
        } finally {
            d.lock.unlock();
        }
    }

    // ---- fetch ---------------------------------------------------------------------------------------------------------

    /**
     * CPython's {@code pysqlite_cursor_iternext}: the next row boxed in a one-element array (a row factory may return
     * None), or null at the end of the rows.
     */
    static Object[] nextRow(Object self) {
        CursorState cs = state(self);
        Sqlite3Connection.ConnState c = enter(cs);
        Sqlite3Connection.DbState d = c.d;
        try {
            if (cs.pending != null) {
                Buffered b = cs.pending.peek();   // stays the current row if its conversion raises (CPython steps after converting)
                if (b == null) {
                    cs.pending = null;
                    return null;
                }
                Object row;
                cs.locked = true;
                try {
                    row = Sqlite3Types.convertRow(cs, null, b.raw(), b.blobs(), cs.pendingNames);
                } finally {
                    cs.locked = false;
                }
                cs.pending.poll();
                if (cs.pending.isEmpty() && cs.pendingChanges >= 0) cs.rowcount = cs.pendingChanges;
                return new Object[]{Sqlite3Types.applyRowFactory(self, cs, row)};
            }
            Sqlite3Statement.StmtState s = cs.hold.stmt;
            if (s == null) return null;
            if (s.st == null || s.db != d) {
                // close() or a re-__init__ finalized it (plan 1.8; CPython would return the remaining rows)
                setStmt(cs, null);
                throw programming("Cannot operate on a closed database.");
            }
            Object row;
            cs.locked = true;
            try {
                row = Sqlite3Types.convertRow(cs, s, Sqlite3Statement.readRow(s));
            } finally {
                cs.locked = false;
            }
            int rc;
            try {
                rc = Sqlite3Statement.step(s);   // rethrows a pending callback exception
            } catch (PyException e) {
                Sqlite3Statement.resetDiscard(s);
                setStmt(cs, null);
                throw e;
            }
            if (rc == SQLITE_DONE) {
                if (s.isDml) cs.rowcount = Sqlite3Statement.changes(d.db);
                int reset = Sqlite3Statement.resetDiscard(s);
                setStmt(cs, null);
                if (reset != SQLITE_OK && strictReset()) throw cannotReset();
            } else if (rc != SQLITE_ROW) {
                PyException e = Sqlite3Module.raiseFromDb(d.db);
                int reset = Sqlite3Statement.resetDiscard(s);
                setStmt(cs, null);
                if (e != null) throw e;
                if (reset != SQLITE_OK && strictReset()) throw cannotReset();
                return null;
            }
            return new Object[]{Sqlite3Types.applyRowFactory(self, cs, row)};
        } finally {
            d.lock.unlock();
        }
    }

    public static Object curFetchone(Object self, Object args, Object kwargs) {
        Sqlite3Connection.noArgs("Cursor.fetchone()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs));
        Object[] r = nextRow(self);
        return r == null ? null : r[0];
    }

    public static Object curFetchmany(Object self, Object args, Object kwargs) {
        Object size = Sqlite3Args.clinic("fetchmany", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs), 0, 0, 1, 0, "size")[0];
        long max = size == Sqlite3Args.MISSING ? state(self).arraysize : uint32(size, false);
        List<Object> list = new ArrayList<>();
        while (max > 0) {
            Object[] r = nextRow(self);
            if (r == null) break;
            list.add(r[0]);
            max--;
        }
        return list;
    }

    public static Object curFetchall(Object self, Object args, Object kwargs) {
        Sqlite3Connection.noArgs("Cursor.fetchall()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs));
        List<Object> list = new ArrayList<>();
        for (Object[] r = nextRow(self); r != null; r = nextRow(self)) list.add(r[0]);
        return list;
    }

    /** The {@code uint32} conversions of {@code arraysize} (setter) and {@code fetchmany(size)}, per lane (3.9). */
    static long uint32(Object v, boolean setter) {
        BigInteger b;
        if (!LangVersion.atLeast(3, 14)) {
            Object u = NativeSubclass.unwrap(v);
            if (u instanceof Boolean bool) b = bool ? BigInteger.ONE : BigInteger.ZERO;
            else if (u instanceof Long l) b = BigInteger.valueOf(l);
            else if (u instanceof BigInteger big) b = big;
            else throw new PyException("TypeError", "an integer is required");
            if (b.signum() < 0) throw new PyException("ValueError", "value must be positive");
            if (b.bitLength() > 64) throw new PyException("OverflowError", "Python int too large to convert to C size_t");
        } else {
            b = BuiltinsExtra.rangeIndex(v);
            if (b.signum() < 0) throw new PyException("ValueError", "Cannot convert negative int");
        }
        if (b.compareTo(UINT32_MAX) > 0) {
            throw new PyException("OverflowError", setter ? "Python int too large to convert to C uint32_t" : "Python int too large for C uint32_t");
        }
        return b.longValue();
    }

    // ---- close, setinputsizes, setoutputsize -----------------------------------------------------------------------------

    public static Object curClose(Object self, Object args, Object kwargs) {
        Sqlite3Connection.noArgs("Cursor.close()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs));
        CursorState cs = state(self);
        if (cs.locked) throw programming("Recursive use of cursors not allowed.");
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(cs.connection);
        c.d.lock.lock();
        try {
            c.checkThread();
            c.checkOpen();
            cs.pending = null;
            Sqlite3Statement.StmtState s = cs.hold.stmt;
            if (s != null) {
                int rc = Sqlite3Statement.resetDiscard(s);
                setStmt(cs, null);
                if (rc != SQLITE_OK && strictReset()) throw cannotReset();
            }
            cs.closed = true;
            return null;
        } finally {
            c.d.lock.unlock();
        }
    }

    public static Object curSetinputsizes(Object self, Object args, Object kwargs) {
        Sqlite3Args.one("Cursor.setinputsizes()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs));
        return null;
    }

    public static Object curSetoutputsize(Object self, Object args, Object kwargs) {
        Sqlite3Args.noKeywords("Cursor.setoutputsize()", Sqlite3Connection.kw(kwargs));
        Sqlite3Args.positional("setoutputsize", Sqlite3Connection.pos(args), 1, 2);
        return null;
    }
}
