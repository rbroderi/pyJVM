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
import java.lang.invoke.MethodHandles;
import java.lang.ref.WeakReference;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;

/**
 * User functions, aggregates, window functions, collations, authorizer, progress handler and trace callback (CPython's
 * {@code connection.c}, N6 ticket 7, plan 1.6 and 1.7).
 *
 * <p>Ownership. SQLite gets a callback's id as its user data, never an object. {@link #CTXS} maps the id to a weak
 * reference; the strong reference lives in the connection's {@link Registry} (a hidden slot of the Connection
 * instance), so a callable that refers to its own connection does not keep it alive. Who frees what: xDestroy forgets
 * a function, aggregate, window function or collation; a failed {@code create_collation_v2} (which calls no xDestroy)
 * is forgotten by {@code create_collation}; a replaced or cleared hook (authorizer, progress, trace) is forgotten by its
 * setter; {@link #onClose} forgets whatever is left; xFinal always drops its aggregate instance from {@link #INSTANCES}
 * (the 8-byte {@code sqlite3_aggregate_context} holds the instance id, 0 before the first step); the trace stub frees
 * {@code sqlite3_expanded_sql}.
 *
 * <p>Stubs (plan 1.6). Each of the ten upcall stubs has one {@code try}/{@code catch (Throwable)} whose catch cannot
 * throw, takes no lock and touches only concurrent maps, {@code DbState.pending} (stubs write it by {@code
 * compareAndSet(null, e)} only) and {@code DbState.callbackDepth}. Collations may run on SQLite worker threads, also
 * between steps (SQLite's background merge threads run until the next reset or finalize): their exception goes to
 * {@code pending}, raised by {@link #rethrowPending} on the stepping thread after the next prepare or step, or dropped
 * by {@link #discardPending} after a reset or finalize that joined those threads. Cleaner-side releases run inside
 * {@link #withoutPython}. A {@code sqlite3_result_*} function is called at most once per invocation ({@link
 * Call#done}); argument pointers are copied out at once.
 */
final class Sqlite3Callbacks {
    private Sqlite3Callbacks() {}

    private static final int SQLITE_OK = 0, SQLITE_NOMEM = 7, SQLITE_DENY = 1, UTF8 = 1, DETERMINISTIC = 0x800, TRACE_STMT = 1;
    private static final int LIMIT_FUNCTION_ARG = 6, T_INTEGER = 1, T_FLOAT = 2, T_TEXT = 3, T_BLOB = 4;
    private static final String REGISTRY = "\u0000sqlite3.callbacks";
    private static final String FUNC_ERROR = "user-defined function raised exception", AGG = "user-defined aggregate's ";

    private static MethodHandle h(String name, FunctionDescriptor d) { return Sqlite3Native.fn(name, d); }

    private static final MethodHandle CREATE_FUNCTION = h("sqlite3_create_function_v2",
        FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS, ADDRESS, ADDRESS, ADDRESS, ADDRESS));
    private static final MethodHandle CREATE_WINDOW = Sqlite3Native.has("sqlite3_create_window_function") ? h("sqlite3_create_window_function",
        FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS, ADDRESS, ADDRESS, ADDRESS, ADDRESS, ADDRESS)) : null;
    private static final MethodHandle CREATE_COLLATION = h("sqlite3_create_collation_v2",
        FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT, ADDRESS, ADDRESS, ADDRESS));
    private static final MethodHandle SET_AUTHORIZER = h("sqlite3_set_authorizer", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, ADDRESS));
    private static final MethodHandle PROGRESS_HANDLER = h("sqlite3_progress_handler", FunctionDescriptor.ofVoid(ADDRESS, JAVA_INT, ADDRESS, ADDRESS));
    private static final MethodHandle TRACE_V2 = h("sqlite3_trace_v2", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, ADDRESS, ADDRESS));
    private static final MethodHandle ERRSTR = h("sqlite3_errstr", FunctionDescriptor.of(ADDRESS, JAVA_INT));
    private static final MethodHandle ERRCODE = h("sqlite3_errcode", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle USER_DATA = h("sqlite3_user_data", FunctionDescriptor.of(ADDRESS, ADDRESS));
    private static final MethodHandle AGG_CONTEXT = h("sqlite3_aggregate_context", FunctionDescriptor.of(ADDRESS, ADDRESS, JAVA_INT));
    private static final MethodHandle CONTEXT_DB = h("sqlite3_context_db_handle", FunctionDescriptor.of(ADDRESS, ADDRESS));
    private static final MethodHandle VALUE_TYPE = h("sqlite3_value_type", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle VALUE_INT64 = h("sqlite3_value_int64", FunctionDescriptor.of(JAVA_LONG, ADDRESS));
    private static final MethodHandle VALUE_DOUBLE = h("sqlite3_value_double", FunctionDescriptor.of(JAVA_DOUBLE, ADDRESS));
    private static final MethodHandle VALUE_TEXT = h("sqlite3_value_text", FunctionDescriptor.of(ADDRESS, ADDRESS));
    private static final MethodHandle VALUE_BLOB = h("sqlite3_value_blob", FunctionDescriptor.of(ADDRESS, ADDRESS));
    private static final MethodHandle VALUE_BYTES = h("sqlite3_value_bytes", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle RESULT_NULL = h("sqlite3_result_null", FunctionDescriptor.ofVoid(ADDRESS));
    private static final MethodHandle RESULT_INT64 = h("sqlite3_result_int64", FunctionDescriptor.ofVoid(ADDRESS, JAVA_LONG));
    private static final MethodHandle RESULT_DOUBLE = h("sqlite3_result_double", FunctionDescriptor.ofVoid(ADDRESS, JAVA_DOUBLE));
    private static final MethodHandle RESULT_TEXT = h("sqlite3_result_text", FunctionDescriptor.ofVoid(ADDRESS, ADDRESS, JAVA_INT, ADDRESS));
    private static final MethodHandle RESULT_BLOB = h("sqlite3_result_blob", FunctionDescriptor.ofVoid(ADDRESS, ADDRESS, JAVA_INT, ADDRESS));
    private static final MethodHandle RESULT_ERROR = h("sqlite3_result_error", FunctionDescriptor.ofVoid(ADDRESS, ADDRESS, JAVA_INT));
    private static final MethodHandle RESULT_NOMEM = h("sqlite3_result_error_nomem", FunctionDescriptor.ofVoid(ADDRESS));
    private static final MethodHandle RESULT_TOOBIG = h("sqlite3_result_error_toobig", FunctionDescriptor.ofVoid(ADDRESS));
    private static final MethodHandle EXPANDED_SQL = h("sqlite3_expanded_sql", FunctionDescriptor.of(ADDRESS, ADDRESS));
    private static final MethodHandle FREE = h("sqlite3_free", FunctionDescriptor.ofVoid(ADDRESS));
    private static final MethodHandle DB_HANDLE = h("sqlite3_db_handle", FunctionDescriptor.of(ADDRESS, ADDRESS));

    // ---- ownership -----------------------------------------------------------------------------------------------------

    /** One registered callable; SQLite knows only {@link #id}. */
    static final class Ctx {
        final long id;
        final Object callable;
        final Sqlite3Connection.DbState d;
        final Registry registry;

        Ctx(long id, Object callable, Sqlite3Connection.DbState d, Registry registry) {
            this.id = id;
            this.callable = callable;
            this.d = d;
            this.registry = registry;
        }
    }

    /** The strong references of one connection's callbacks (in a hidden slot of the Connection instance). */
    static final class Registry {
        final Sqlite3Connection.DbState d;
        final Map<Long, Ctx> held = new ConcurrentHashMap<>();

        Registry(Sqlite3Connection.DbState d) { this.d = d; }
    }

    /** What {@link #onClose} must forget for one open handle, and the ids of its three hooks (0 = none). */
    static final class Hooks {
        final Set<Long> ids = ConcurrentHashMap.newKeySet();
        final WeakReference<Registry> registry;
        long authorizer, progress, trace;

        Hooks(Registry r) { registry = new WeakReference<>(r); }
    }

    private record Slot(WeakReference<Ctx> ref, Sqlite3Connection.DbState d) {}

    private static final AtomicLong IDS = new AtomicLong();
    private static final ConcurrentHashMap<Long, Slot> CTXS = new ConcurrentHashMap<>();
    private static final ConcurrentHashMap<Long, Object> INSTANCES = new ConcurrentHashMap<>();
    private static final ConcurrentHashMap<Sqlite3Connection.DbState, Hooks> DBS = new ConcurrentHashMap<>();

    /** A new context for {@code callable} on {@code self}'s current handle; under the lock, before SQLite sees the id. */
    private static Ctx register(Object self, Sqlite3Connection.ConnState c, Object callable) {
        PyInstance inst = (PyInstance) self;
        Registry reg = inst.slotValues.get(REGISTRY) instanceof Registry r && r.d == c.d ? r : null;
        if (reg == null) {
            reg = new Registry(c.d);
            inst.slotValues.put(REGISTRY, reg);
        }
        Registry owner = reg;
        Hooks hooks = DBS.computeIfAbsent(c.d, k -> new Hooks(owner));
        Ctx x = new Ctx(IDS.incrementAndGet(), callable, c.d, reg);
        reg.held.put(x.id, x);
        hooks.ids.add(x.id);
        CTXS.put(x.id, new Slot(new WeakReference<>(x), c.d));
        return x;
    }

    /** Drops context {@code id} everywhere (xDestroy, a failed collation, a replaced hook). Never throws. */
    private static void forget(long id) {
        Slot s = CTXS.remove(id);
        if (s == null) return;
        Hooks hooks = DBS.get(s.d);
        if (hooks != null) hooks.ids.remove(id);
        Ctx x = s.ref.get();
        if (x != null) x.registry.held.remove(id);
    }

    /** After {@code sqlite3_close_v2}: forgets every callback registered for {@code d}. */
    static void onClose(Sqlite3Connection.DbState d) {
        Hooks hooks = DBS.remove(d);
        if (hooks == null) return;
        for (Long id : hooks.ids) CTXS.remove(id);
        Registry r = hooks.registry.get();
        if (r != null) r.held.clear();
    }

    /**
     * After every prepare and step on the stepping thread: takes the exception a callback left in {@code d.pending} and,
     * when there is one, runs {@code cleanup} (null for none; it resets or finalizes what the call left, which joins
     * SQLite's worker threads), drops whatever those threads left meanwhile, and raises the exception taken. Taking and
     * testing in one {@code getAndSet} means a non-null {@code pending} always raises and always runs the clean-up.
     */
    static void rethrowPending(Sqlite3Connection.DbState d, Runnable cleanup) {
        PyException e = d.pending.getAndSet(null);
        if (e == null) return;
        try {
            if (cleanup != null) cleanup.run();
        } catch (RuntimeException | Error t) {
            e.addSuppressed(t);
        }
        d.pending.set(null);
        throw e;
    }

    /**
     * After a reset or finalize outside {@link #rethrowPending} (cursor close, re-execute, a failed step, the Cleaner,
     * connection close): the statement's worker threads are joined, so an exception they left is dropped unraised, as
     * CPython drops a worker thread's exception (U14).
     */
    static void discardPending(Sqlite3Connection.DbState d) {
        d.pending.set(null);
    }

    /** Set while a Cleaner action releases statements or a connection: the stubs then run no Python code (plan 1.8). */
    private static final ThreadLocal<Boolean> NO_PYTHON = new ThreadLocal<>();

    /**
     * Runs a Cleaner-side release ({@code action}) with Python callbacks off: an aggregate or window function's
     * xFinal drops its instance and gives SQLite NULL without calling {@code finalize}, every other stub returns its
     * failure result. So an abandoned aggregate's {@code finalize} is not called when its cursor is collected.
     */
    static void withoutPython(Runnable action) {
        Boolean outer = NO_PYTHON.get();
        NO_PYTHON.set(Boolean.TRUE);
        try {
            action.run();
        } finally {
            if (outer == null) NO_PYTHON.remove();
        }
    }

    /** Replaces hook {@code which} (0 authorizer, 1 progress, 2 trace) of {@code d} by {@code id}; forgets the old one. */
    private static void replaceHook(Sqlite3Connection.DbState d, int which, long id) {
        Hooks hooks = DBS.get(d);
        if (hooks == null) return;
        long old;
        switch (which) {
            case 0 -> { old = hooks.authorizer; hooks.authorizer = id; }
            case 1 -> { old = hooks.progress; hooks.progress = id; }
            default -> { old = hooks.trace; hooks.trace = id; }
        }
        if (old != 0) forget(old);
    }

    // ---- install -------------------------------------------------------------------------------------------------------

    /** Adds the seven Connection methods (create_window_function only when the library has it) and the test hook. */
    static void install(PyClass connection, PyClass cursor, PyModule module) {
        Class<?> me = Sqlite3Callbacks.class;
        NativeTypes.methodVarKw(connection, me, "create_function", "createFunction", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(connection, me, "create_aggregate", "createAggregate", "self", "args", "kwargs", new PyDict());
        if (CREATE_WINDOW != null) NativeTypes.methodVarKw(connection, me, "create_window_function", "createWindowFunction", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(connection, me, "create_collation", "createCollation", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(connection, me, "set_authorizer", "setAuthorizer", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(connection, me, "set_progress_handler", "setProgressHandler", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(connection, me, "set_trace_callback", "setTraceCallback", "self", "args", "kwargs", new PyDict());
        if ("1".equals(System.getProperty("pyjvm.sqlite3.test.hooks"))) {
            module.attrs.put("_pyjvm_callbacks", new NativeFunction("_pyjvm_callbacks",
                (a, k) -> NativeTypes.tuple((long) CTXS.size(), (long) INSTANCES.size(),
                    DBS.keySet().stream().filter(d -> d.pending.get() != null).count())));
        }
    }

    // ---- the Connection methods --------------------------------------------------------------------------------------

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

    /** Clinic's {@code name: str}: the type, strict UTF-8, no embedded NUL; the NUL-terminated bytes. */
    private static byte[] name(String fname, String argument, Object v) {
        String s = Sqlite3Connection.str(v);
        if (s == null) throw Sqlite3Args.badArgument(fname, argument, "str", v);
        byte[] b = CodecsCore.encodeUtf8(s, "strict");
        for (byte x : b) if (x == 0) throw new PyException("ValueError", "embedded null character");
        return Arrays.copyOf(b, b.length + 1);
    }

    private static MemorySegment cbytes(Arena a, byte[] b) {
        MemorySegment seg = a.allocate(b.length);
        MemorySegment.copy(b, 0, seg, JAVA_BYTE, 0, b.length);
        return seg;
    }

    /** {@code check_num_params} (3.14 and later). */
    private static void checkNum(Sqlite3Connection.ConnState c, int n, String label) {
        if (!LangVersion.atLeast(3, 14)) return;
        int limit = Sqlite3Statement.limit(c.d.db, LIMIT_FUNCTION_ARG);
        if (n < -1 || n > limit) {
            throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, "'" + label + "' must be between -1 and " + limit + ", not " + n);
        }
    }

    private static final String DEPRECATED = " will become positional-only in Python 3.15.";

    /** The clinic of create_function / create_aggregate: three parameters, positional-only on 3.15. */
    private static Object[] threeArgs(String fname, String second, Object args, Object kwargs, String... extra) {
        List<Object> a = Sqlite3Connection.pos(args);
        Map<Object, Object> k = Sqlite3Connection.kw(kwargs);
        if (LangVersion.atLeast(3, 15)) return Sqlite3Args.clinic(fname, a, k, 3, 3, 3, 0, extra);
        String[] names = new String[3 + extra.length];
        names[0] = "name";
        names[1] = second;
        names[2] = fname.equals("create_function") ? "func" : "aggregate_class";
        System.arraycopy(extra, 0, names, 3, extra.length);
        Object[] p = Sqlite3Args.clinic(fname, a, k, 0, 3, 3, 0, names);
        if (a.size() < 3) {
            String list = "'name', '" + second + "' and '" + names[2] + "'";
            Sqlite3Connection.deprecation("Passing keyword arguments " + list + " to _sqlite3.Connection." + fname + "() is deprecated. Parameters "
                + list + DEPRECATED);
        }
        return p;
    }

    /** The clinic of the three hook setters: the callable, positional-only on 3.15, then {@code extra}. */
    private static Object[] hookArgs(String fname, String param, Object args, Object kwargs, String... extra) {
        List<Object> a = Sqlite3Connection.pos(args);
        Map<Object, Object> k = Sqlite3Connection.kw(kwargs);
        int n = 1 + extra.length;
        if (LangVersion.atLeast(3, 15)) return Sqlite3Args.clinic(fname, a, k, 1, n, n, 0, extra);
        String[] names = new String[n];
        names[0] = param;
        System.arraycopy(extra, 0, names, 1, extra.length);
        Object[] p = Sqlite3Args.clinic(fname, a, k, 0, n, n, 0, names);
        if (a.isEmpty()) {
            Sqlite3Connection.deprecation("Passing keyword argument '" + param + "' to _sqlite3.Connection." + fname + "() is deprecated. Parameter '"
                + param + "'" + DEPRECATED);
        }
        return p;
    }

    private static String argument1(String fname) { return LangVersion.atLeast(3, 15) ? "argument 1" : "argument 'name'"; }

    public static Object createFunction(Object self, Object args, Object kwargs) {
        Object[] p = threeArgs("create_function", "narg", args, kwargs, "deterministic");
        byte[] name = name("create_function", argument1("create_function"), p[0]);
        int narg = Sqlite3Args.cInt(p[1]);
        int flags = UTF8 | (p[3] != Sqlite3Args.MISSING && PyRuntime.truth(p[3]) ? DETERMINISTIC : 0);
        return locked(self, c -> {
            checkNum(c, narg, "narg");
            Ctx x = register(self, c, p[2]);
            int rc;
            try (Arena a = Arena.ofConfined()) {
                rc = (int) CREATE_FUNCTION.invokeExact(c.d.db, cbytes(a, name), narg, flags, MemorySegment.ofAddress(x.id), Stubs.FUNC,
                    MemorySegment.NULL, MemorySegment.NULL, Stubs.DESTROY);
            }
            if (rc != SQLITE_OK) throw Sqlite3Module.error(Sqlite3Module.operationalErrorC, "Error creating function");
            return null;
        });
    }

    public static Object createAggregate(Object self, Object args, Object kwargs) {
        Object[] p = threeArgs("create_aggregate", "n_arg", args, kwargs);
        byte[] name = name("create_aggregate", argument1("create_aggregate"), p[0]);
        int narg = Sqlite3Args.cInt(p[1]);
        return locked(self, c -> {
            checkNum(c, narg, "n_arg");
            Ctx x = register(self, c, p[2]);
            int rc;
            try (Arena a = Arena.ofConfined()) {
                rc = (int) CREATE_FUNCTION.invokeExact(c.d.db, cbytes(a, name), narg, UTF8, MemorySegment.ofAddress(x.id), MemorySegment.NULL,
                    Stubs.STEP, Stubs.FINAL, Stubs.DESTROY);
            }
            if (rc != SQLITE_OK) throw Sqlite3Module.error(Sqlite3Module.operationalErrorC, "Error creating aggregate");
            return null;
        });
    }

    public static Object createWindowFunction(Object self, Object args, Object kwargs) {
        Object[] p = Sqlite3Args.clinic("create_window_function", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs), 3, 3, 3, 0);
        byte[] name = name("create_window_function", "argument 1", p[0]);
        int narg = Sqlite3Args.cInt(p[1]);
        if (Sqlite3Native.libraryVersionNumber() < 3025000) {
            throw Sqlite3Module.error(Sqlite3Module.notSupportedErrorC, "create_window_function() requires SQLite 3.25.0 or higher");
        }
        return locked(self, c -> {
            checkNum(c, narg, "num_params");
            int rc;
            try (Arena a = Arena.ofConfined()) {
                MemorySegment n = cbytes(a, name), none = MemorySegment.NULL;
                if (p[2] == null) {
                    rc = (int) CREATE_WINDOW.invokeExact(c.d.db, n, narg, UTF8, none, none, none, none, none, none);
                } else {
                    Ctx x = register(self, c, p[2]);
                    rc = (int) CREATE_WINDOW.invokeExact(c.d.db, n, narg, UTF8, MemorySegment.ofAddress(x.id), Stubs.STEP, Stubs.FINAL, Stubs.VALUE,
                        Stubs.INVERSE, Stubs.DESTROY);
                }
            }
            if (rc == SQLITE_OK) return null;
            if (!LangVersion.atLeast(3, 14)) {
                throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, Sqlite3Native.str((MemorySegment) ERRSTR.invokeExact(rc)));
            }
            PyException e = Sqlite3Module.raiseFromCode(rc);
            if (e != null) throw e;
            return null;
        });
    }

    public static Object createCollation(Object self, Object args, Object kwargs) {
        Object[] p = Sqlite3Args.clinic("create_collation", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs), 2, 2, 2, 0);
        byte[] name = name("create_collation", "argument 1", p[0]);
        return locked(self, c -> {
            Object callable = p[1];
            if (callable != null && !Boolean.TRUE.equals(PyRuntime.callable_(callable))) throw new PyException("TypeError", "parameter must be callable");
            Ctx x = null;
            int rc;
            try (Arena a = Arena.ofConfined()) {
                if (callable == null) {
                    rc = (int) CREATE_COLLATION.invokeExact(c.d.db, cbytes(a, name), UTF8, MemorySegment.NULL, MemorySegment.NULL, MemorySegment.NULL);
                } else {
                    x = register(self, c, callable);
                    rc = (int) CREATE_COLLATION.invokeExact(c.d.db, cbytes(a, name), UTF8, MemorySegment.ofAddress(x.id), Stubs.COMPARE, Stubs.DESTROY);
                }
            }
            if (rc == SQLITE_OK) return null;
            if (x != null) forget(x.id);   // create_collation_v2 calls no xDestroy when it fails
            PyException e = Sqlite3Module.raiseFromDb(c.d.db);
            if (e == null) e = Sqlite3Module.raiseFromCode(rc);
            if (e != null) throw e;
            return null;
        });
    }

    public static Object setAuthorizer(Object self, Object args, Object kwargs) {
        Object[] p = hookArgs("set_authorizer", "authorizer_callback", args, kwargs);
        return locked(self, c -> {
            int rc;
            if (p[0] == null) {
                rc = (int) SET_AUTHORIZER.invokeExact(c.d.db, MemorySegment.NULL, MemorySegment.NULL);
                replaceHook(c.d, 0, 0);
            } else {
                Ctx x = register(self, c, p[0]);
                rc = (int) SET_AUTHORIZER.invokeExact(c.d.db, Stubs.AUTHORIZER, MemorySegment.ofAddress(x.id));
                replaceHook(c.d, 0, x.id);
            }
            if (rc != SQLITE_OK) {
                replaceHook(c.d, 0, 0);
                throw Sqlite3Module.error(Sqlite3Module.operationalErrorC, "Error setting authorizer callback");
            }
            return null;
        });
    }

    public static Object setProgressHandler(Object self, Object args, Object kwargs) {
        Object[] p = hookArgs("set_progress_handler", "progress_handler", args, kwargs, "n");
        int n = Sqlite3Args.cInt(p[1]);
        return locked(self, c -> {
            if (p[0] == null) {
                PROGRESS_HANDLER.invokeExact(c.d.db, 0, MemorySegment.NULL, MemorySegment.NULL);
                replaceHook(c.d, 1, 0);
            } else {
                Ctx x = register(self, c, p[0]);
                PROGRESS_HANDLER.invokeExact(c.d.db, n, Stubs.PROGRESS, MemorySegment.ofAddress(x.id));
                replaceHook(c.d, 1, x.id);
            }
            return null;
        });
    }

    public static Object setTraceCallback(Object self, Object args, Object kwargs) {
        Object[] p = hookArgs("set_trace_callback", "trace_callback", args, kwargs);
        return locked(self, c -> {
            if (p[0] == null) {
                int ignored = (int) TRACE_V2.invokeExact(c.d.db, TRACE_STMT, MemorySegment.NULL, MemorySegment.NULL);
                replaceHook(c.d, 2, 0);
            } else {
                Ctx x = register(self, c, p[0]);
                int ignored = (int) TRACE_V2.invokeExact(c.d.db, TRACE_STMT, Stubs.TRACE, MemorySegment.ofAddress(x.id));
                replaceHook(c.d, 2, x.id);
            }
            return null;
        });
    }

    // ---- shared pieces of the stubs ----------------------------------------------------------------------------------

    /** One invocation of a function-like stub: its {@code sqlite3_context} and whether a result was set. */
    private static final class Call {
        final MemorySegment c;
        boolean done;

        Call(MemorySegment c) { this.c = c; }
    }

    /**
     * The live context of user data {@code ud}, or null for a forgotten id or inside {@link #withoutPython}.
     * {@code callbackDepth} counts only calls on the thread that holds the connection lock (the stepping thread), so a
     * SQLite worker thread inside a collation does not make {@code close()} refuse; a worker thread that itself called
     * {@code close()} would wait for the lock held by the stepping thread, which waits for that worker: a deadlock either way.
     */
    private static Ctx enter(MemorySegment ud) {
        if (NO_PYTHON.get() != null) return null;
        Slot s = CTXS.get(ud.address());
        Ctx x = s == null ? null : s.ref.get();
        if (x != null && x.d.lock.isHeldByCurrentThread()) x.d.callbackDepth.incrementAndGet();
        return x;
    }

    /** The other half of {@link #enter}: the lock is held by this thread on the way out iff it was on the way in. */
    private static void leave(Ctx x) {
        if (x != null && x.d.lock.isHeldByCurrentThread()) x.d.callbackDepth.decrementAndGet();
    }

    private static MemorySegment userData(MemorySegment c) throws Throwable { return (MemorySegment) USER_DATA.invokeExact(c); }

    /** {@code sqlite3_aggregate_context(c, n)} as an 8-byte segment, or null. */
    private static MemorySegment aggContext(MemorySegment c, int n) throws Throwable {
        MemorySegment p = (MemorySegment) AGG_CONTEXT.invokeExact(c, n);
        return p.address() == 0 ? null : p.reinterpret(8);
    }

    private static Object call(Object f, Object... args) {
        return PyRuntime.callFunction(f, new ArrayList<>(Arrays.asList(args)), new LinkedHashMap<Object, Object>());
    }

    private static PyException toPy(Throwable t) {
        return t instanceof PyException p ? p : ExceptionGroupSupport.throwableFor(PyRuntime.exceptionInstance(t));
    }

    /** {@code PyErr_ExceptionMatches}; false when the check itself fails. Never throws. */
    private static boolean isA(Throwable t, String type) {
        try {
            return PyRuntime.exceptionMatches(t, type);
        } catch (Throwable ignored) {
            return false;
        }
    }

    /** {@code print_or_clear_traceback}: the unraisable hook when tracebacks are on (the lane's form). Never throws. */
    private static void report(Ctx x, Throwable t) {
        try {
            if (!Sqlite3Module.callbackTracebacks) return;
            PyException e = toPy(t);
            if (LangVersion.atLeast(3, 14)) WeakrefDelivery.unraisable("Exception ignored on sqlite3 callback " + PyRuntime.pyRepr(x.callable), null, e);
            else WeakrefDelivery.unraisable(null, x.callable, e);
        } catch (Throwable ignored) {
            // the report of an exception that cannot propagate is best effort, as in CPython
        }
    }

    /** {@code set_sqlite_error}: the result error for {@code t} (unless a result was set), then the report. Never throws. */
    private static void fail(Call k, Ctx x, Throwable t, String message) {
        if (!k.done) {
            k.done = true;
            int kind = isA(t, "MemoryError") ? 1 : isA(t, "OverflowError") ? 2 : 0;
            try {
                if (kind == 1) RESULT_NOMEM.invokeExact(k.c);
                else if (kind == 2) RESULT_TOOBIG.invokeExact(k.c);
                else resultError(k.c, message);
            } catch (Throwable ignored) {
                // a downcall that cannot fail
            }
        }
        if (x != null) report(x, t);
    }

    private static void resultError(MemorySegment c, String message) throws Throwable {
        try (Arena a = Arena.ofConfined()) {
            RESULT_ERROR.invokeExact(c, Sqlite3Native.utf8(a, message), -1);
        }
    }

    /** The last resort of a stub's catch: the standard error result unless one was set. Never throws. */
    private static void lastResort(Call k, MemorySegment c, String message) {
        try {
            if (k == null || !k.done) resultError(c, message);
        } catch (Throwable ignored) {
            // nothing left to do inside an upcall
        }
    }

    /** {@code _pysqlite_set_result}: conversion errors raise before any {@code sqlite3_result_*} call. */
    private static void setResult(Call k, Object v) throws Throwable {
        MemorySegment c = k.c;
        if (v == null) {
            k.done = true;
            RESULT_NULL.invokeExact(c);
            return;
        }
        Object u = NativeSubclass.unwrap(v);
        if (u instanceof Boolean || u instanceof Long || u instanceof BigInteger) {
            long value = u instanceof Boolean b ? (b ? 1L : 0L) : u instanceof Long l ? l : int64((BigInteger) u);
            k.done = true;
            RESULT_INT64.invokeExact(c, value);
        } else if (u instanceof Double d) {
            k.done = true;
            RESULT_DOUBLE.invokeExact(c, (double) d);
        } else if (u instanceof String s) {
            bytesResult(k, RESULT_TEXT, CodecsCore.encodeUtf8(s, "strict"));
        } else if (u instanceof PyBytes || u instanceof PyByteSequence || u instanceof PyMemoryView || ArrayModule.asArray(u) != null || BufferProtocol.exports(v)) {
            bytesResult(k, RESULT_BLOB, IoUtil.bytesLike(v));
        } else {
            throw Sqlite3Module.error(Sqlite3Module.programmingErrorC, "User-defined functions cannot return '" + PyRuntime.typeName(v) + "' values to SQLite");
        }
    }

    private static long int64(BigInteger b) {
        if (b.bitLength() > 63) throw new PyException("OverflowError", "Python int too large to convert to SQLite INTEGER");
        return b.longValue();
    }

    private static void bytesResult(Call k, MethodHandle which, byte[] b) throws Throwable {
        try (Arena a = Arena.ofConfined()) {
            MemorySegment seg = a.allocate(Math.max(1, b.length));
            MemorySegment.copy(b, 0, seg, JAVA_BYTE, 0, b.length);
            k.done = true;
            which.invokeExact(k.c, seg, b.length, Sqlite3Native.TRANSIENT);
        }
    }

    /** {@code _pysqlite_build_py_params}: every value copied out (text decoded strictly). */
    private static List<Object> params(MemorySegment c, int argc, MemorySegment argv) throws Throwable {
        List<Object> out = new ArrayList<>(Math.max(argc, 0));
        if (argc <= 0) return out;
        MemorySegment vs = argv.reinterpret(argc * ADDRESS.byteSize());
        for (int i = 0; i < argc; i++) {
            MemorySegment v = vs.getAtIndex(ADDRESS, i);
            int type = (int) VALUE_TYPE.invokeExact(v);
            if (type == T_INTEGER) out.add((Object) (long) VALUE_INT64.invokeExact(v));
            else if (type == T_FLOAT) out.add((Object) (double) VALUE_DOUBLE.invokeExact(v));
            else if (type == T_TEXT) out.add(CodecsCore.decodeUtf8(valueBytes(c, v, VALUE_TEXT), "strict", true, new int[1]));
            else if (type == T_BLOB) out.add(new PyBytes(valueBytes(c, v, VALUE_BLOB)));
            else out.add(null);
        }
        return out;
    }

    private static byte[] valueBytes(MemorySegment c, MemorySegment v, MethodHandle which) throws Throwable {
        MemorySegment p = (MemorySegment) which.invokeExact(v);
        if (p.address() == 0) {
            MemorySegment db = (MemorySegment) CONTEXT_DB.invokeExact(c);
            if ((int) ERRCODE.invokeExact(db) == SQLITE_NOMEM) throw new PyException("MemoryError", null);
            return new byte[0];
        }
        return Sqlite3Native.bytes(p, (int) VALUE_BYTES.invokeExact(v));
    }

    /** A NUL-terminated string decoded strictly ({@code PyUnicode_FromString}); NULL is None. */
    private static String cstring(MemorySegment p) {
        byte[] b = Sqlite3Statement.cstr(p);
        return b == null ? null : CodecsCore.decodeUtf8(b, "strict", true, new int[1]);
    }

    // ---- the ten stubs -------------------------------------------------------------------------------------------------

    private static void xFunc(MemorySegment c, int argc, MemorySegment argv) {
        Call k = null;
        Ctx x = null;
        try {
            k = new Call(c);
            x = enter(userData(c));
            if (x == null) {
                lastResort(k, c, FUNC_ERROR);
                return;
            }
            try {
                setResult(k, PyRuntime.callFunction(x.callable, params(c, argc, argv), new LinkedHashMap<Object, Object>()));
            } catch (Throwable t) {
                fail(k, x, t, FUNC_ERROR);
            }
        } catch (Throwable t) {
            lastResort(k, c, FUNC_ERROR);
        } finally {
            leave(x);
        }
    }

    private static void xStep(MemorySegment c, int argc, MemorySegment argv) {
        Call k = null;
        Ctx x = null;
        try {
            k = new Call(c);
            x = enter(userData(c));
            if (x == null) {
                lastResort(k, c, AGG + "'step' method raised error");
                return;
            }
            step(k, x, argc, argv);
        } catch (Throwable t) {
            lastResort(k, c, AGG + "'step' method raised error");
        } finally {
            leave(x);
        }
    }

    /** {@code step_callback}: the instance (created on the first step), then {@code step(*args)}. */
    private static void step(Call k, Ctx x, int argc, MemorySegment argv) throws Throwable {
        MemorySegment p = aggContext(k.c, 8);
        if (p == null) {
            fail(k, x, new PyException("MemoryError", null), "unable to allocate SQLite aggregate context");
            return;
        }
        long id = p.get(JAVA_LONG, 0);
        Object inst = id == 0 ? null : INSTANCES.get(id);
        if (inst == null) {
            try {
                inst = call(x.callable);
            } catch (Throwable t) {
                fail(k, x, t, AGG + "'__init__' method raised error");
                return;
            }
            long fresh = IDS.incrementAndGet();
            INSTANCES.put(fresh, inst);
            p.set(JAVA_LONG, 0, fresh);
        }
        Object method;
        try {
            method = PyRuntime.getattr(inst, "step");
        } catch (Throwable t) {
            fail(k, x, t, AGG + "'step' method not defined");
            return;
        }
        List<Object> a;
        try {
            a = params(k.c, argc, argv);
        } catch (Throwable t) {
            // CPython sets no result error here and leaves the exception set: it is raised after the step
            x.d.pending.compareAndSet(null, toPy(t));
            return;
        }
        try {
            PyRuntime.callFunction(method, a, new LinkedHashMap<Object, Object>());
        } catch (Throwable t) {
            fail(k, x, t, AGG + "'step' method raised error");
        }
    }

    private static void xFinal(MemorySegment c) {
        Call k = null;
        Ctx x = null;
        try {
            k = new Call(c);
            x = enter(userData(c));
            finish(k, x);
        } catch (Throwable t) {
            lastResort(k, c, AGG + "'finalize' method raised error");
        } finally {
            leave(x);
        }
    }

    /** {@code final_callback}: always drops the instance; no step, or a failed {@code __init__}, gives no result. */
    private static void finish(Call k, Ctx x) throws Throwable {
        MemorySegment p = aggContext(k.c, 0);
        if (p == null) return;
        long id = p.get(JAVA_LONG, 0);
        if (id == 0) return;
        p.set(JAVA_LONG, 0, 0L);
        Object inst = INSTANCES.remove(id);
        if (inst == null || x == null) return;
        try {
            setResult(k, call(PyRuntime.getattr(inst, "finalize")));
        } catch (Throwable t) {
            fail(k, x, t, AGG + (isA(t, "AttributeError") ? "'finalize' method not defined" : "'finalize' method raised error"));
        }
    }

    private static void xValue(MemorySegment c) {
        Call k = null;
        Ctx x = null;
        try {
            k = new Call(c);
            x = enter(userData(c));
            if (x == null) {
                lastResort(k, c, AGG + "'value' method raised error");
                return;
            }
            value(k, x);
        } catch (Throwable t) {
            lastResort(k, c, AGG + "'value' method raised error");
        } finally {
            leave(x);
        }
    }

    /** The instance of a window function's current frame (SQLite calls value and inverse only after a step). */
    private static Object instance(MemorySegment c) throws Throwable {
        MemorySegment p = aggContext(c, 8);
        long id = p == null ? 0 : p.get(JAVA_LONG, 0);
        return id == 0 ? null : INSTANCES.get(id);
    }

    /** {@code value_callback}. */
    private static void value(Call k, Ctx x) throws Throwable {
        Object inst = instance(k.c);
        if (inst == null) return;
        Object r;
        try {
            r = call(PyRuntime.getattr(inst, "value"));
        } catch (Throwable t) {
            fail(k, x, t, AGG + (isA(t, "AttributeError") ? "'value' method not defined" : "'value' method raised error"));
            return;
        }
        try {
            setResult(k, r);
        } catch (Throwable t) {
            fail(k, x, t, "unable to set result from user-defined aggregate's 'value' method");
        }
    }

    private static void xInverse(MemorySegment c, int argc, MemorySegment argv) {
        Call k = null;
        Ctx x = null;
        try {
            k = new Call(c);
            x = enter(userData(c));
            if (x == null) {
                lastResort(k, c, AGG + "'inverse' method raised error");
                return;
            }
            inverse(k, x, argc, argv);
        } catch (Throwable t) {
            lastResort(k, c, AGG + "'inverse' method raised error");
        } finally {
            leave(x);
        }
    }

    /** {@code inverse_callback}. */
    private static void inverse(Call k, Ctx x, int argc, MemorySegment argv) throws Throwable {
        Object inst = instance(k.c);
        if (inst == null) return;
        Object method;
        try {
            method = PyRuntime.getattr(inst, "inverse");
        } catch (Throwable t) {
            fail(k, x, t, AGG + "'inverse' method not defined");
            return;
        }
        List<Object> a;
        try {
            a = params(k.c, argc, argv);
        } catch (Throwable t) {
            fail(k, x, t, "unable to build arguments for user-defined aggregate's 'inverse' method");
            return;
        }
        try {
            PyRuntime.callFunction(method, a, new LinkedHashMap<Object, Object>());
        } catch (Throwable t) {
            fail(k, x, t, AGG + "'inverse' method raised error");
        }
    }

    /** xDestroy of functions, aggregates, window functions and collations (any thread, even the Cleaner's). */
    private static void xDestroy(MemorySegment ud) {
        try {
            forget(ud.address());
        } catch (Throwable ignored) {
            // the maps are concurrent; nothing can be done inside an upcall
        }
    }

    /** {@code collation_callback}; may run on a SQLite worker thread: an exception goes to {@code pending}. */
    private static int xCompare(MemorySegment ud, int n1, MemorySegment p1, int n2, MemorySegment p2) {
        Ctx x = null;
        try {
            x = enter(ud);
            if (x == null || x.d.pending.get() != null) return 0;   // bail when an earlier call failed
            return compare(x, n1, p1, n2, p2);
        } catch (Throwable t) {
            if (x != null) {
                try {
                    x.d.pending.compareAndSet(null, toPy(t));
                } catch (Throwable ignored) {
                    // the conversion failed; the step still returns
                }
            }
            return 0;
        } finally {
            leave(x);
        }
    }

    private static int compare(Ctx x, int n1, MemorySegment p1, int n2, MemorySegment p2) {
        Object r;
        try {
            String a = CodecsCore.decodeUtf8(Sqlite3Native.bytes(p1, n1), "strict", true, new int[1]);
            String b = CodecsCore.decodeUtf8(Sqlite3Native.bytes(p2, n2), "strict", true, new int[1]);
            r = call(x.callable, a, b);
        } catch (Throwable t) {
            x.d.pending.compareAndSet(null, toPy(t));
            return 0;
        }
        try {
            return BuiltinsExtra.rangeIndex(r).signum();   // PyLong_AsLongAndOverflow: overflow keeps the sign
        } catch (Throwable t) {
            return 0;   // not an int, or __index__ failed: cleared, 0
        }
    }

    /** {@code authorizer_callback}. */
    private static int xAuthorizer(MemorySegment ud, int action, MemorySegment a1, MemorySegment a2, MemorySegment db, MemorySegment source) {
        Ctx x = null;
        try {
            x = enter(ud);
            if (x == null) return SQLITE_DENY;
            Object r;
            try {
                r = call(x.callable, (long) action, cstring(a1), cstring(a2), cstring(db), cstring(source));
            } catch (Throwable t) {
                report(x, t);
                return SQLITE_DENY;
            }
            Object u = NativeSubclass.unwrap(r);
            if (!(u instanceof Long || u instanceof BigInteger || u instanceof Boolean)) return SQLITE_DENY;
            try {
                return Sqlite3Args.cInt(u);
            } catch (Throwable t) {
                report(x, t);
                return SQLITE_DENY;
            }
        } catch (Throwable t) {
            return SQLITE_DENY;
        } finally {
            leave(x);
        }
    }

    /** {@code progress_callback}: non-zero interrupts the statement; an exception is -1. */
    private static int xProgress(MemorySegment ud) {
        Ctx x = null;
        try {
            x = enter(ud);
            if (x == null) return 0;
            try {
                return PyRuntime.truth(call(x.callable)) ? 1 : 0;
            } catch (Throwable t) {
                report(x, t);
                return -1;
            }
        } catch (Throwable t) {
            return -1;
        } finally {
            leave(x);
        }
    }

    /** {@code trace_callback} for SQLITE_TRACE_STMT: the expanded SQL (freed here), else the unexpanded text. */
    private static int xTrace(int type, MemorySegment ud, MemorySegment stmt, MemorySegment sql) {
        if (type != TRACE_STMT) return 0;
        Ctx x = null;
        try {
            x = enter(ud);
            if (x != null) trace(x, stmt, sql);
        } catch (Throwable t) {
            // trace() reports its own failures; nothing else can reach here
        } finally {
            leave(x);
        }
        return 0;
    }

    private static void trace(Ctx x, MemorySegment stmt, MemorySegment sql) throws Throwable {
        byte[] text;
        MemorySegment expanded = (MemorySegment) EXPANDED_SQL.invokeExact(stmt);
        if (expanded.address() == 0) {
            MemorySegment db = (MemorySegment) DB_HANDLE.invokeExact(stmt);
            if ((int) ERRCODE.invokeExact(db) == SQLITE_NOMEM) {
                // CPython leaves MemoryError set without calling the callback: it is raised after the step
                x.d.pending.compareAndSet(null, new PyException("MemoryError", null));
                return;
            }
            if (Sqlite3Module.callbackTracebacks) {
                report(x, Sqlite3Module.error(Sqlite3Module.dataErrorC, "Expanded SQL string exceeds the maximum string length"));
            }
            text = Sqlite3Statement.cstr(sql);
        } else {
            try {
                text = Sqlite3Statement.cstr(expanded);
            } finally {
                FREE.invokeExact(expanded);
            }
        }
        try {
            call(x.callable, CodecsCore.decodeUtf8(text, "strict", true, new int[1]));
        } catch (Throwable t) {
            report(x, t);
        }
    }

    /** The ten upcall stubs, made on first use (global arena). */
    private static final class Stubs {
        private Stubs() {}

        static final MemorySegment FUNC = stub("xFunc", FunctionDescriptor.ofVoid(ADDRESS, JAVA_INT, ADDRESS));
        static final MemorySegment STEP = stub("xStep", FunctionDescriptor.ofVoid(ADDRESS, JAVA_INT, ADDRESS));
        static final MemorySegment FINAL = stub("xFinal", FunctionDescriptor.ofVoid(ADDRESS));
        static final MemorySegment VALUE = stub("xValue", FunctionDescriptor.ofVoid(ADDRESS));
        static final MemorySegment INVERSE = stub("xInverse", FunctionDescriptor.ofVoid(ADDRESS, JAVA_INT, ADDRESS));
        static final MemorySegment DESTROY = stub("xDestroy", FunctionDescriptor.ofVoid(ADDRESS));
        static final MemorySegment COMPARE = stub("xCompare", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, ADDRESS, JAVA_INT, ADDRESS));
        static final MemorySegment AUTHORIZER = stub("xAuthorizer", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, ADDRESS, ADDRESS, ADDRESS, ADDRESS));
        static final MemorySegment PROGRESS = stub("xProgress", FunctionDescriptor.of(JAVA_INT, ADDRESS));
        static final MemorySegment TRACE = stub("xTrace", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, ADDRESS, ADDRESS));

        private static MemorySegment stub(String name, FunctionDescriptor d) {
            try {
                return Sqlite3Native.stub(MethodHandles.lookup().findStatic(Sqlite3Callbacks.class, name, d.toMethodType()), d);
            } catch (ReflectiveOperationException e) {
                throw new IllegalStateException("_sqlite3: " + name, e);
            }
        }
    }
}
