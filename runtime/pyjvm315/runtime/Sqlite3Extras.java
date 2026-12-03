// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Backup, serialize / deserialize, limits, configuration, extension loading, dump and interrupt (N6 ticket 9; CPython's
 * {@code connection.c}: {@code backup}, {@code serialize}, {@code deserialize}, {@code setlimit}, {@code getlimit},
 * {@code setconfig}, {@code getconfig}, {@code enable_load_extension}, {@code load_extension}, {@code iterdump},
 * {@code interrupt}). Every method but {@code interrupt} holds the connection lock (plan 1.6); {@code backup} holds both
 * locks, taken in ascending {@code DbState.serial} order. A native call that can run a Python callback (a prepare or step
 * inside {@code sqlite3_serialize} / {@code sqlite3_deserialize}, the backup calls) goes through
 * {@code Sqlite3Statement.guarded} / {@code Sqlite3Callbacks.rethrowPending}.
 */
final class Sqlite3Extras {
    private Sqlite3Extras() {}

    private static final int SQLITE_OK = 0, SQLITE_ERROR = 1, SQLITE_BUSY = 5, SQLITE_LOCKED = 6;
    private static final int SERIALIZE_NOCOPY = 1, DESERIALIZE_FREEONCLOSE = 1, DESERIALIZE_RESIZEABLE = 2;
    /** {@code SQLITE_DBCONFIG_ENABLE_FKEY} .. {@code SQLITE_DBCONFIG_TRUSTED_SCHEMA}: CPython's {@code is_int_config} set. */
    private static final int CONFIG_FIRST = 1002, CONFIG_LAST = 1017;

    private static MethodHandle fn(String name, FunctionDescriptor d, Linker.Option... o) { return Sqlite3Native.fn(name, d, o); }

    private static MethodHandle optional(String name, FunctionDescriptor d) { return Sqlite3Native.has(name) ? Sqlite3Native.fn(name, d) : null; }

    private static final MethodHandle BACKUP_INIT = fn("sqlite3_backup_init", FunctionDescriptor.of(ADDRESS, ADDRESS, ADDRESS, ADDRESS, ADDRESS));
    private static final MethodHandle BACKUP_STEP = fn("sqlite3_backup_step", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT));
    private static final MethodHandle BACKUP_FINISH = fn("sqlite3_backup_finish", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle BACKUP_REMAINING = fn("sqlite3_backup_remaining", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle BACKUP_PAGECOUNT = fn("sqlite3_backup_pagecount", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle SLEEP = fn("sqlite3_sleep", FunctionDescriptor.of(JAVA_INT, JAVA_INT));
    private static final MethodHandle LIMIT = fn("sqlite3_limit", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT));
    private static final MethodHandle DB_CONFIG = fn("sqlite3_db_config", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS),
        Linker.Option.firstVariadicArg(2));
    private static final MethodHandle INTERRUPT = fn("sqlite3_interrupt", FunctionDescriptor.ofVoid(ADDRESS));
    private static final MethodHandle FREE = fn("sqlite3_free", FunctionDescriptor.ofVoid(ADDRESS));
    private static final MethodHandle MALLOC64 = fn("sqlite3_malloc64", FunctionDescriptor.of(ADDRESS, JAVA_LONG));
    private static final MethodHandle SERIALIZE = optional("sqlite3_serialize", FunctionDescriptor.of(ADDRESS, ADDRESS, ADDRESS, ADDRESS, JAVA_INT));
    private static final MethodHandle DESERIALIZE = optional("sqlite3_deserialize",
        FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, ADDRESS, JAVA_LONG, JAVA_LONG, JAVA_INT));
    private static final MethodHandle ENABLE_LOAD = optional("sqlite3_enable_load_extension", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT));
    private static final MethodHandle LOAD = optional("sqlite3_load_extension", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, ADDRESS, ADDRESS));

    /** Adds this file's methods to Connection; the optional ones only when the library exports them (CPython's {@code #if}s). */
    static void install(PyClass connection, PyClass cursor, PyModule module) {
        Class<?> me = Sqlite3Extras.class;
        for (String m : new String[]{"backup", "getlimit", "setlimit", "getconfig", "setconfig", "iterdump", "interrupt"}) {
            NativeTypes.methodVarKw(connection, me, m, m, "self", "args", "kwargs", new PyDict());
        }
        if (SERIALIZE != null) NativeTypes.methodVarKw(connection, me, "serialize", "serialize", "self", "args", "kwargs", new PyDict());
        if (DESERIALIZE != null) NativeTypes.methodVarKw(connection, me, "deserialize", "deserialize", "self", "args", "kwargs", new PyDict());
        if (ENABLE_LOAD != null && LOAD != null) {
            NativeTypes.methodVarKw(connection, me, "enable_load_extension", "enable_load_extension", "self", "args", "kwargs", new PyDict());
            NativeTypes.methodVarKw(connection, me, "load_extension", "load_extension", "self", "args", "kwargs", new PyDict());
        }
    }

    // ---- shared helpers ------------------------------------------------------------------------------------------------

    private interface Body {
        Object run(Sqlite3Connection.ConnState c) throws Throwable;
    }

    /** The lock, then {@code pysqlite_check_thread} and {@code pysqlite_check_connection}, then {@code body}. */
    private static Object locked(Object self, Body body) {
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(self);
        c.d.lock.lock();
        try {
            c.checkThread();
            c.checkOpen();
            return body.run(c);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        } finally {
            c.d.lock.unlock();
        }
    }

    /** Clinic's {@code name: str}: the type, strict UTF-8, no embedded NUL; the string. */
    private static String cname(String fname, String argument, Object v) {
        String s = Sqlite3Connection.str(v);
        if (s == null) throw Sqlite3Args.badArgument(fname, argument, "str", v);
        CodecsCore.encodeUtf8(s, "strict");
        if (s.indexOf('\0') >= 0) throw new PyException("ValueError", "embedded null character");
        return s;
    }

    /** {@code set_error_from_db}; when the connection reports no error, {@code set_error_from_code(rc)}. */
    private static PyException fromDb(MemorySegment db, int rc) {
        PyException e = Sqlite3Module.raiseFromDb(db);
        return e != null ? e : Sqlite3Module.raiseFromCode(rc);
    }

    private static void free(MemorySegment p) {
        try {
            FREE.invokeExact(p);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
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

    // ---- backup --------------------------------------------------------------------------------------------------------

    /** One {@code sqlite3_backup}: {@link #finish} runs {@code sqlite3_backup_finish} at most once, whichever path gets there first. */
    private static final class Run {
        MemorySegment handle;
        boolean finished;
        int finishRc;

        int finish() {
            if (finished || handle == null || handle.address() == 0) return finishRc;
            finished = true;
            try {
                finishRc = (int) BACKUP_FINISH.invokeExact(handle);
            } catch (Throwable t) {
                throw Sqlite3Native.rethrow(t);
            }
            return finishRc;
        }
    }

    public static Object backup(Object self, Object args, Object kwargs) {
        Object[] p = Sqlite3Args.clinic("backup", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs), 0, 1, 1, 0, "target", "pages", "progress",
            "name", "sleep");
        Object missing = Sqlite3Args.MISSING, target = p[0];
        if (!(target instanceof PyInstance ti && ti.cls.mro.contains(Sqlite3Connection.connectionC))) {
            throw Sqlite3Args.badArgument("backup", "argument 'target'", "sqlite3.Connection", target);
        }
        int pages = p[1] == missing ? -1 : Sqlite3Args.cInt(p[1]);
        Object progress = p[2] == missing ? null : p[2];
        String name = p[3] == missing ? "main" : cname("backup", "argument 'name'", p[3]);
        double sleep = p[4] == missing ? 0.25 : realNumber(p[4]);
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(self);
        c.checkThread();
        Sqlite3Connection.ConnState t = ti.slotValues.get(NativeTypes.STATE) instanceof Sqlite3Connection.ConnState x ? x : null;
        Sqlite3Connection.DbState first = c.d, second = t == null || t.d == c.d ? null : t.d;
        if (second != null && second.serial < first.serial) {
            first = t.d;
            second = c.d;
        }
        first.lock.lock();
        try {
            if (second != null) second.lock.lock();
            try {
                c.checkOpen();
                Sqlite3Connection.conn(target).checkOpen();
                if (target == self) throw new PyException("ValueError", "target cannot be the same connection instance");
                if (progress != null && !Boolean.TRUE.equals(PyRuntime.callable_(progress))) {
                    throw new PyException("TypeError", "progress argument must be a callable");
                }
                double ms = sleep * 1000.0;
                int sleepMs = Double.isNaN(ms) || ms >= 2147483648.0 || ms <= -2147483649.0 ? Integer.MIN_VALUE : (int) ms;
                runBackup(c, t, first, second, pages == 0 ? -1 : pages, progress, name, sleepMs);
            } finally {
                if (second != null) second.lock.unlock();
            }
        } finally {
            first.lock.unlock();
        }
        return null;
    }

    /**
     * The body of {@code pysqlite_connection_backup_impl} after the checks; both locks ({@code first}, then {@code second}, in
     * serial order) are held on entry and on every exit. They are released only around {@code sqlite3_sleep} on BUSY / LOCKED,
     * so another thread can finish the transaction that makes SQLite answer BUSY (CPython has no lock and completes here);
     * this happens only when this call holds each lock once (a backup started from inside a callback keeps them). After
     * retaking them the open checks of the entry run again; when one fails, {@code run.finish()} still runs before the error is
     * raised. A connection closed meanwhile has not freed the backup: {@code sqlite3_close_v2} only turns it into a zombie
     * until {@code sqlite3_backup_finish}, so the handle is valid and finishing it is correct (and then frees the zombie).
     */
    private static void runBackup(Sqlite3Connection.ConnState c, Sqlite3Connection.ConnState t, Sqlite3Connection.DbState first,
                                  Sqlite3Connection.DbState second, int pages, Object progress, String name, int sleepMs) {
        MemorySegment source = c.d.db, dest = t.d.db;
        Run run = new Run();
        try {
            try (Arena a = Arena.ofConfined()) {
                run.handle = (MemorySegment) BACKUP_INIT.invokeExact(dest, Sqlite3Native.utf8(a, "main"), source, Sqlite3Native.utf8(a, name));
            }
            Sqlite3Callbacks.rethrowPending(c.d, run::finish);
            Sqlite3Callbacks.rethrowPending(t.d, run::finish);
            if (run.handle.address() == 0) throw fromDb(dest, SQLITE_ERROR);
            int rc;
            do {
                MemorySegment h = run.handle;
                rc = Sqlite3Statement.guarded(c.d, () -> (int) BACKUP_STEP.invokeExact(h, pages), run::finish);
                Sqlite3Callbacks.rethrowPending(t.d, run::finish);
                if (progress != null) callProgress(c, t, progress, rc, h);
                if (rc == SQLITE_BUSY || rc == SQLITE_LOCKED) {
                    // Accepted gap: a backup() started while this thread holds the lock for Python code outside SQLite (a
                    // row_factory, converter or adapter) keeps the locks here, so with another thread holding a write
                    // transaction on the source it still hangs; CPython completes in that case.
                    boolean release = first.lock.getHoldCount() == 1 && (second == null || second.lock.getHoldCount() == 1);
                    if (release) {
                        if (second != null) second.lock.unlock();
                        first.lock.unlock();
                    }
                    try {
                        int ignored = (int) SLEEP.invokeExact(sleepMs);
                    } finally {
                        if (release) {
                            first.lock.lock();
                            if (second != null) second.lock.lock();
                        }
                    }
                    if (release) {
                        c.checkOpen();
                        t.checkOpen();   // the target state captured at entry, not whatever the object holds now
                    }
                }
            } while (rc == SQLITE_OK || rc == SQLITE_BUSY || rc == SQLITE_LOCKED);
            int finishRc = run.finish();
            if (finishRc != SQLITE_OK) throw fromDb(dest, finishRc);
        } catch (Throwable e) {
            throw Sqlite3Native.rethrow(e);
        } finally {
            run.finish();
        }
    }

    /**
     * {@code progress(status, remaining, total)}: a plain call on the calling thread. Both connections count it as a callback
     * ({@code callbackDepth}), so {@code close()} from inside it is the "Cannot close the database connection from within a
     * callback" error rather than a use of a closed handle by the running backup. The result is dropped.
     * Documented difference: this refuses something CPython allows for the source ({@code src.close()} inside the callback
     * succeeds and the backup completes); {@code dst.close()} there crashes CPython 3.15, and is refused the same way.
     */
    private static void callProgress(Sqlite3Connection.ConnState c, Sqlite3Connection.ConnState t, Object progress, int rc, MemorySegment h) throws Throwable {
        int remaining = (int) BACKUP_REMAINING.invokeExact(h);
        int pagecount = (int) BACKUP_PAGECOUNT.invokeExact(h);
        ArrayList<Object> args = new ArrayList<>();
        args.add((long) rc);
        args.add((long) remaining);
        args.add((long) pagecount);
        c.d.callbackDepth.incrementAndGet();
        t.d.callbackDepth.incrementAndGet();
        try {
            PyRuntime.callFunction(progress, args, new LinkedHashMap<>());
        } finally {
            t.d.callbackDepth.decrementAndGet();
            c.d.callbackDepth.decrementAndGet();
        }
    }

    // ---- serialize, deserialize ----------------------------------------------------------------------------------------

    public static Object serialize(Object self, Object args, Object kwargs) {
        Object[] p = Sqlite3Args.clinic("serialize", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs), 0, 0, 0, 0, "name");
        String name = p[0] == Sqlite3Args.MISSING ? "main" : cname("serialize", "argument 'name'", p[0]);
        return locked(self, c -> {
            try (Arena a = Arena.ofConfined()) {
                MemorySegment zname = Sqlite3Native.utf8(a, name), size = a.allocate(JAVA_LONG), db = c.d.db;
                MemorySegment[] data = new MemorySegment[1];
                boolean[] owned = new boolean[1];   // true once the buffer is a copy SQLite allocated (so it is ours to free)
                Runnable release = () -> {
                    if (owned[0] && data[0] != null && data[0].address() != 0) free(data[0]);
                };
                Sqlite3Statement.guarded(c.d, () -> {
                    data[0] = (MemorySegment) SERIALIZE.invokeExact(db, zname, size, SERIALIZE_NOCOPY);
                    if (data[0].address() == 0) {
                        owned[0] = true;
                        data[0] = (MemorySegment) SERIALIZE.invokeExact(db, zname, size, 0);
                    }
                    return 0;
                }, release);
                if (data[0].address() == 0) {
                    throw Sqlite3Module.error(Sqlite3Module.operationalErrorC, "unable to serialize '" + name + "'");
                }
                try {
                    long n = size.get(JAVA_LONG, 0);
                    if (n < 0 || n > Integer.MAX_VALUE - 16) throw new PyException("MemoryError", null);
                    return new PyBytes(Sqlite3Native.bytes(data[0], n));
                } finally {
                    release.run();
                }
            }
        });
    }

    public static Object deserialize(Object self, Object args, Object kwargs) {
        Object[] p = Sqlite3Args.clinic("deserialize", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs), 1, 1, 1, 0, "name");
        String text = Sqlite3Connection.str(p[0]);
        byte[] data = text != null ? CodecsCore.encodeUtf8(text, "strict") : IoUtil.bytesLike(p[0]);
        String name = p[1] == Sqlite3Args.MISSING ? "main" : cname("deserialize", "argument 'name'", p[1]);
        return locked(self, c -> {
            try (Arena a = Arena.ofConfined()) {
                MemorySegment zname = Sqlite3Native.utf8(a, name), db = c.d.db;
                long size = data.length;
                // CPython copies into sqlite3_malloc64 memory, so a zero-length buffer (malloc64(0) is NULL) is a MemoryError
                MemorySegment buf = (MemorySegment) MALLOC64.invokeExact(size);
                if (buf.address() == 0) throw new PyException("MemoryError", null);
                MemorySegment.copy(data, 0, buf.reinterpret(size), JAVA_BYTE, 0, data.length);
                // from here SQLite owns buf (FREEONCLOSE): it frees it on close, and itself when the call fails
                int rc = Sqlite3Statement.guarded(c.d, () -> (int) DESERIALIZE.invokeExact(db, zname, buf, size, size,
                    DESERIALIZE_FREEONCLOSE | DESERIALIZE_RESIZEABLE), null);
                if (rc != SQLITE_OK) throw fromDb(db, rc);
            }
            return null;
        });
    }

    // ---- limits and configuration --------------------------------------------------------------------------------------

    /** {@code setlimit_impl}: {@code sqlite3_limit} returns the old value, negative for an unknown category. */
    private static Object limit(Sqlite3Connection.ConnState c, int category, int limit) throws Throwable {
        int old = (int) LIMIT.invokeExact(c.d.db, category, limit);
        if (old < 0) throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, "'category' is out of bounds");
        return (long) old;
    }

    public static Object setlimit(Object self, Object args, Object kwargs) {
        List<Object> a = Sqlite3Connection.pos(args);
        Sqlite3Args.noKeywords("Connection.setlimit()", Sqlite3Connection.kw(kwargs));
        Sqlite3Args.positional("setlimit", a, 2, 2);
        int category = Sqlite3Args.cInt(a.get(0)), limit = Sqlite3Args.cInt(a.get(1));
        return locked(self, c -> limit(c, category, limit));
    }

    public static Object getlimit(Object self, Object args, Object kwargs) {
        int category = Sqlite3Args.cInt(Sqlite3Args.one("Connection.getlimit()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs)));
        return locked(self, c -> limit(c, category, -1));
    }

    private static PyException unknownConfig(int op) { return new PyException("ValueError", "unknown config 'op': " + op); }

    /** {@code sqlite3_db_config(db, op, value, &actual)}: null for SQLITE_OK with the result in {@code actual[0]}, else the error. */
    private static PyException dbConfig(MemorySegment db, int op, int value, int[] actual) throws Throwable {
        try (Arena a = Arena.ofConfined()) {
            MemorySegment out = a.allocate(JAVA_INT);
            int rc = (int) DB_CONFIG.invokeExact(db, op, value, out);
            if (rc != SQLITE_OK) return fromDb(db, rc);
            actual[0] = out.get(JAVA_INT, 0);
            return null;
        }
    }

    public static Object setconfig(Object self, Object args, Object kwargs) {
        List<Object> a = Sqlite3Connection.pos(args);
        Sqlite3Args.noKeywords("Connection.setconfig()", Sqlite3Connection.kw(kwargs));
        Sqlite3Args.positional("setconfig", a, 1, 2);
        int op = Sqlite3Args.cInt(a.get(0));
        int enable = a.size() < 2 || PyRuntime.truth(a.get(1)) ? 1 : 0;
        return locked(self, c -> {
            if (op < CONFIG_FIRST || op > CONFIG_LAST) throw unknownConfig(op);
            int[] actual = new int[1];
            PyException e = dbConfig(c.d.db, op, enable, actual);
            if (e != null) throw e;
            if (enable != actual[0]) throw Sqlite3Module.error(Sqlite3Module.operationalErrorC, "Unable to set config");
            return null;
        });
    }

    public static Object getconfig(Object self, Object args, Object kwargs) {
        int op = Sqlite3Args.cInt(Sqlite3Args.one("Connection.getconfig()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs)));
        return locked(self, c -> {
            if (op < CONFIG_FIRST || op > CONFIG_LAST) throw unknownConfig(op);
            int[] current = new int[1];
            PyException e = dbConfig(c.d.db, op, -1, current);
            if (e != null) throw e;
            return current[0] != 0;
        });
    }

    // ---- extensions ----------------------------------------------------------------------------------------------------

    public static Object enable_load_extension(Object self, Object args, Object kwargs) {
        boolean on = PyRuntime.truth(Sqlite3Args.one("Connection.enable_load_extension()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs)));
        SysExtras.audit("sqlite3.enable_load_extension", self, on);
        return locked(self, c -> {
            int rc = (int) ENABLE_LOAD.invokeExact(c.d.db, on ? 1 : 0);
            if (rc != SQLITE_OK) throw Sqlite3Module.error(Sqlite3Module.operationalErrorC, "Error enabling load extension");
            return null;
        });
    }

    public static Object load_extension(Object self, Object args, Object kwargs) {
        Object[] p = Sqlite3Args.clinic("load_extension", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs), 1, 1, 1, 0, "entrypoint");
        String file = cname("load_extension", "argument 1", p[0]);
        String entry = null;
        if (p[1] != Sqlite3Args.MISSING && p[1] != null) {
            String s = Sqlite3Connection.str(p[1]);
            if (s == null) throw Sqlite3Args.badArgument("load_extension", "argument 'entrypoint'", "str or None", p[1]);
            entry = cname("load_extension", "argument 'entrypoint'", s);
        }
        String entrypoint = entry;
        SysExtras.audit("sqlite3.load_extension", self, file);
        return locked(self, c -> {
            try (Arena a = Arena.ofConfined()) {
                MemorySegment err = a.allocate(ADDRESS);
                err.set(ADDRESS, 0, MemorySegment.NULL);
                MemorySegment zfile = Sqlite3Native.utf8(a, file), zproc = entrypoint == null ? MemorySegment.NULL : Sqlite3Native.utf8(a, entrypoint);
                MemorySegment db = c.d.db;
                int rc = Sqlite3Statement.guarded(c.d, () -> (int) LOAD.invokeExact(db, zfile, zproc, err), null);
                if (rc == SQLITE_OK) return null;
                MemorySegment msg = err.get(ADDRESS, 0);
                if (msg.address() == 0) throw Sqlite3Module.raiseFromCode(rc);
                try {
                    throw Sqlite3Module.error(Sqlite3Module.operationalErrorC, Sqlite3Native.str(msg));
                } finally {
                    free(msg);   // the error text is a sqlite3_malloc allocation
                }
            }
        });
    }

    // ---- dump and interrupt --------------------------------------------------------------------------------------------

    /** {@code iterdump(*, filter=None)}: the closed check only, then {@code sqlite3.dump._iterdump(self, filter=filter)}. */
    public static Object iterdump(Object self, Object args, Object kwargs) {
        Object[] p = Sqlite3Args.clinic("iterdump", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs), 0, 0, 0, 0, "filter");
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(self);
        c.d.lock.lock();
        try {
            c.checkOpen();
        } finally {
            c.d.lock.unlock();
        }
        Object module = ImportSupport.importName("sqlite3.dump", null, "_sqlite3", null, "_iterdump", "0");
        Object iterdump = PyRuntime.getattr(module, "_iterdump");
        ArrayList<Object> a = new ArrayList<>();
        a.add(self);
        Map<Object, Object> k = new LinkedHashMap<>();
        k.put("filter", p[0] == Sqlite3Args.MISSING ? null : p[0]);
        return PyRuntime.callFunction(iterdump, a, k);
    }

    /**
     * {@code interrupt()}: no connection lock and no thread check (it must work while another thread is inside a step). The
     * small {@code closeGate} makes it either finish before {@code close()} frees the handle or see the closed database.
     */
    public static Object interrupt(Object self, Object args, Object kwargs) {
        Sqlite3Connection.noArgs("Connection.interrupt()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs));
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(self);
        synchronized (c.d.closeGate) {
            MemorySegment db = c.d.db;
            if (db == null) throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, "Cannot operate on a closed database.");
            try {
                INTERRUPT.invokeExact(db);
            } catch (Throwable t) {
                throw Sqlite3Native.rethrow(t);
            }
        }
        return null;
    }
}
