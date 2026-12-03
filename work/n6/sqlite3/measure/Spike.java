import java.lang.foreign.*;
import java.lang.invoke.*;
import java.nio.charset.StandardCharsets;
import static java.lang.foreign.ValueLayout.*;

/**
 * N6 planning spike (scratch only): bind a SQLite shared library through FFM, as the planned Sqlite3Native would.
 * usage: java --enable-native-access=ALL-UNNAMED Spike.java LIBRARY
 * Checks: lookup by path or name, libversion, compile options, open :memory:, prepare/step/column, a scalar function
 * through an upcall stub with an id as user data, xDestroy, a Java exception thrown inside the upcall and caught,
 * a nested downcall from inside the upcall, the variadic sqlite3_db_config, optional symbols, per-call cost.
 */
public class Spike {
    static final Linker L = Linker.nativeLinker();
    static SymbolLookup LIB;

    static MethodHandle fn(String name, FunctionDescriptor d, Linker.Option... o) {
        return L.downcallHandle(LIB.find(name).orElseThrow(() -> new RuntimeException("missing " + name)), d, o);
    }

    static MethodHandle RESULT_INT64, RESULT_ERROR, USER_DATA, VALUE_INT64, EXEC_STEP, PREPARE, FINALIZE, COLUMN_INT64;
    static MemorySegment DB;
    static int destroyed;

    static void xFunc(MemorySegment ctx, int argc, MemorySegment argv) {
        try {
            long id = ((MemorySegment) USER_DATA.invokeExact(ctx)).address();
            MemorySegment v0 = argv.reinterpret(8L * argc).get(ADDRESS, 0);
            long x = (long) VALUE_INT64.invokeExact(v0);
            if (x == 99) throw new IllegalStateException("boom");
            if (x == 7) {                                   // nested downcall on the same connection, from inside the upcall
                x = query("select 1000");
            }
            RESULT_INT64.invokeExact(ctx, x * 2 + id);
        } catch (Throwable t) {
            try (Arena a = Arena.ofConfined()) {
                RESULT_ERROR.invokeExact(ctx, a.allocateFrom("user-defined function raised exception"), -1);
            } catch (Throwable t2) { /* nothing may leave an upcall */ }
        }
    }

    static void xDestroy(MemorySegment p) { destroyed++; }

    static long query(String sql) throws Throwable {
        try (Arena a = Arena.ofConfined()) {
            MemorySegment pp = a.allocate(ADDRESS);
            int rc = (int) PREPARE.invokeExact(DB, a.allocateFrom(sql), -1, pp, MemorySegment.NULL);
            if (rc != 0) throw new RuntimeException("prepare rc " + rc);
            MemorySegment st = pp.get(ADDRESS, 0);
            rc = (int) EXEC_STEP.invokeExact(st);
            long v = rc == 100 ? (long) COLUMN_INT64.invokeExact(st, 0) : -rc;
            int frc = (int) FINALIZE.invokeExact(st);
            return v;
        }
    }

    public static void main(String[] args) throws Throwable {
        String lib = args[0];
        LIB = SymbolLookup.libraryLookup(lib.contains("/") || lib.contains("\\") ? java.nio.file.Path.of(lib).toString() : lib, Arena.global());
        MethodHandle libversion = fn("sqlite3_libversion", FunctionDescriptor.of(ADDRESS));
        MethodHandle vnum = fn("sqlite3_libversion_number", FunctionDescriptor.of(JAVA_INT));
        MethodHandle threadsafe = fn("sqlite3_threadsafe", FunctionDescriptor.of(JAVA_INT));
        MethodHandle init = fn("sqlite3_initialize", FunctionDescriptor.of(JAVA_INT));
        MethodHandle open = fn("sqlite3_open_v2", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT, ADDRESS));
        MethodHandle close = fn("sqlite3_close_v2", FunctionDescriptor.of(JAVA_INT, ADDRESS));
        MethodHandle errmsg = fn("sqlite3_errmsg", FunctionDescriptor.of(ADDRESS, ADDRESS));
        MethodHandle copt = fn("sqlite3_compileoption_get", FunctionDescriptor.of(ADDRESS, JAVA_INT));
        MethodHandle createFn = fn("sqlite3_create_function_v2", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS, ADDRESS, ADDRESS, ADDRESS, ADDRESS));
        MethodHandle dbConfig = fn("sqlite3_db_config", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS), Linker.Option.firstVariadicArg(2));
        PREPARE = fn("sqlite3_prepare_v2", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT, ADDRESS, ADDRESS));
        EXEC_STEP = fn("sqlite3_step", FunctionDescriptor.of(JAVA_INT, ADDRESS));
        FINALIZE = fn("sqlite3_finalize", FunctionDescriptor.of(JAVA_INT, ADDRESS));
        COLUMN_INT64 = fn("sqlite3_column_int64", FunctionDescriptor.of(JAVA_LONG, ADDRESS, JAVA_INT));
        RESULT_INT64 = fn("sqlite3_result_int64", FunctionDescriptor.ofVoid(ADDRESS, JAVA_LONG));
        RESULT_ERROR = fn("sqlite3_result_error", FunctionDescriptor.ofVoid(ADDRESS, ADDRESS, JAVA_INT));
        USER_DATA = fn("sqlite3_user_data", FunctionDescriptor.of(ADDRESS, ADDRESS));
        VALUE_INT64 = fn("sqlite3_value_int64", FunctionDescriptor.of(JAVA_LONG, ADDRESS));

        System.out.println("lib " + lib);
        System.out.println("version " + ((MemorySegment) libversion.invokeExact()).reinterpret(64).getString(0) + " " + (int) vnum.invokeExact()
            + " threadsafe " + (int) threadsafe.invokeExact() + " initialize " + (int) init.invokeExact());
        StringBuilder opts = new StringBuilder();
        for (int i = 0; ; i++) {
            MemorySegment p = (MemorySegment) copt.invokeExact(i);
            if (p.address() == 0) break;
            String s = p.reinterpret(256).getString(0);
            if (s.startsWith("ENABLE") || s.startsWith("OMIT") || s.startsWith("THREADSAFE") || s.startsWith("MAX_TRIGGER") || s.startsWith("TEMP_STORE") || s.startsWith("DEFAULT_FOREIGN")
                || s.startsWith("USE") || s.startsWith("SECURE") || s.startsWith("DQS") || s.startsWith("MAX_VARIABLE") || s.startsWith("DEFAULT_RECURSIVE") || s.startsWith("DEFAULT_AUTOVACUUM") || s.startsWith("MAX_EXPR") || s.startsWith("HAVE"))
                opts.append(s).append(' ');
        }
        System.out.println("options " + opts);
        StringBuilder optional = new StringBuilder();
        for (String s : new String[]{"sqlite3_serialize", "sqlite3_deserialize", "sqlite3_load_extension", "sqlite3_enable_load_extension", "sqlite3_create_window_function", "sqlite3_keyword_count", "sqlite3_keyword_name",
            "sqlite3_changes64", "sqlite3_total_changes64", "sqlite3_txn_state", "sqlite3_trace_v2", "sqlite3_expanded_sql", "sqlite3_blob_open", "sqlite3_backup_init", "sqlite3_stmt_busy", "sqlite3_stmt_readonly",
            "sqlite3_error_offset", "sqlite3_errstr", "sqlite3_extended_errcode", "sqlite3_progress_handler", "sqlite3_set_authorizer", "sqlite3_create_collation_v2", "sqlite3_limit", "sqlite3_busy_timeout",
            "sqlite3_malloc64", "sqlite3_free", "sqlite3_aggregate_context", "sqlite3_stmt_isexplain", "sqlite3_autovacuum_pages", "sqlite3_db_name", "sqlite3_is_interrupted", "sqlite3_get_autocommit", "sqlite3_interrupt",
            "sqlite3_bind_parameter_count", "sqlite3_bind_parameter_name", "sqlite3_column_decltype", "sqlite3_column_name", "sqlite3_data_count", "sqlite3_sleep", "sqlite3_complete", "sqlite3_value_type", "sqlite3_result_blob64", "sqlite3_bind_blob64", "sqlite3_bind_text64"})
            if (LIB.find(s).isEmpty()) optional.append(s).append(' ');
        System.out.println("missing symbols: [" + optional.toString().trim() + "]");

        try (Arena a = Arena.ofConfined()) {
            MemorySegment pp = a.allocate(ADDRESS);
            int rc = (int) open.invokeExact(a.allocateFrom(":memory:"), pp, 6, MemorySegment.NULL);
            DB = pp.get(ADDRESS, 0);
            System.out.println("open rc " + rc);
            System.out.println("select 41+1 -> " + query("select 41+1"));
            MemorySegment out = a.allocate(JAVA_INT);
            rc = (int) dbConfig.invokeExact(DB, 1002 /* ENABLE_FKEY */, -1, out);
            System.out.println("db_config(ENABLE_FKEY, -1) rc " + rc + " value " + out.get(JAVA_INT, 0));
            rc = (int) dbConfig.invokeExact(DB, 1002, 1, out);
            System.out.println("db_config(ENABLE_FKEY, 1) rc " + rc + " value " + out.get(JAVA_INT, 0));

            MethodHandles.Lookup lk = MethodHandles.lookup();
            MemorySegment xf = L.upcallStub(lk.findStatic(Spike.class, "xFunc", MethodType.methodType(void.class, MemorySegment.class, int.class, MemorySegment.class)),
                FunctionDescriptor.ofVoid(ADDRESS, JAVA_INT, ADDRESS), Arena.global());
            MemorySegment xd = L.upcallStub(lk.findStatic(Spike.class, "xDestroy", MethodType.methodType(void.class, MemorySegment.class)),
                FunctionDescriptor.ofVoid(ADDRESS), Arena.global());
            rc = (int) createFn.invokeExact(DB, a.allocateFrom("twice"), 1, 1, MemorySegment.ofAddress(5), xf, MemorySegment.NULL, MemorySegment.NULL, xd);
            System.out.println("create_function rc " + rc);
            System.out.println("twice(20) [id 5] -> " + query("select twice(20)"));
            System.out.println("twice(7) nested -> " + query("select twice(7)"));
            long r = query("select twice(99)");
            System.out.println("twice(99) exception -> step rc " + (-r) + " errmsg " + ((MemorySegment) errmsg.invokeExact(DB)).reinterpret(256).getString(0));
            rc = (int) createFn.invokeExact(DB, a.allocateFrom("twice"), 1, 1, MemorySegment.ofAddress(6), xf, MemorySegment.NULL, MemorySegment.NULL, xd);
            System.out.println("replace rc " + rc + " destroyed " + destroyed);
            long t0 = System.nanoTime();
            long sum = 0;
            for (int i = 0; i < 200000; i++) sum += query("select twice(1)");
            long dt = System.nanoTime() - t0;
            System.out.println("200000 x (prepare+step+upcall+column+finalize) " + dt / 1000000 + " ms, sum " + sum);
            // thread check: an upcall on another Java thread
            Thread th = new Thread(() -> { try { System.out.println("other thread twice(3) -> " + query("select twice(3)")); } catch (Throwable t) { System.out.println("other thread " + t); } });
            th.start(); th.join();
            rc = (int) close.invokeExact(DB);
            System.out.println("close rc " + rc + " destroyed " + destroyed);
        }
    }
}
