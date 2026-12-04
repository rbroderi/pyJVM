// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static pyjvm315.runtime.NativeTypes.define;
import static pyjvm315.runtime.NativeTypes.finish;
import static pyjvm315.runtime.NativeTypes.methodVarKw;
import static pyjvm315.runtime.NativeTypes.seal;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * The module {@code _sqlite3} (CPython's {@code Modules/_sqlite/module.c}, {@code microprotocols.c},
 * {@code prepare_protocol.c} and the error mapping of {@code util.c}): constants, {@code sqlite_version},
 * {@code threadsafety}, the ten exception classes, the adapter and converter registries, {@code adapt},
 * {@code complete_statement}, {@code enable_callback_tracebacks}, and the lane items {@code _deprecated_version}
 * (3.13) and {@code SQLITE_KEYWORDS} (3.15). {@code connect} and the Connection, Cursor and Row types come from
 * {@code Sqlite3Connection}, {@code Sqlite3Cursor} and {@code Sqlite3Row}; the other files add their parts in {@code install}.
 */
final class Sqlite3Module {
    private Sqlite3Module() {}

    private static final String ME = "pyjvm315.runtime.Sqlite3Module";

    /** The exception classes of the single cached module (module name {@code sqlite3}, as in CPython). */
    static volatile PyClass errorC, warningC, interfaceErrorC, databaseErrorC, internalErrorC, operationalErrorC,
        programmingErrorC, integrityErrorC, dataErrorC, notSupportedErrorC;
    /** {@code sqlite3.PrepareProtocol}. */
    static volatile PyClass prepareProtocolC;
    /** {@code _sqlite3.adapters}: (type, protocol) to adapter; the very dict the module exposes. */
    static volatile PyDict adapters;
    /** {@code _sqlite3.converters}: upper-cased type name to converter. */
    static volatile PyDict converters;
    /** {@code enable_callback_tracebacks()}. */
    static volatile boolean callbackTracebacks;
    /** {@code register_adapter} was called for int, float, str or bytearray (CPython's BaseTypeAdapted). */
    static volatile boolean baseTypeAdapted;

    private static MethodHandle errcode, extendedErrcode, errmsg, errstr, complete;
    private static PyModule module;

    // Documented difference: one cached module; a re-import after del sys.modules['_sqlite3'] gets this same object, so the statics above stay its own.
    static synchronized PyModule create() {
        if (module != null) return module;
        Sqlite3Native.load();
        errcode = Sqlite3Native.fn("sqlite3_errcode", FunctionDescriptor.of(JAVA_INT, ADDRESS));
        extendedErrcode = Sqlite3Native.fn("sqlite3_extended_errcode", FunctionDescriptor.of(JAVA_INT, ADDRESS));
        errmsg = Sqlite3Native.fn("sqlite3_errmsg", FunctionDescriptor.of(ADDRESS, ADDRESS));
        errstr = Sqlite3Native.fn("sqlite3_errstr", FunctionDescriptor.of(ADDRESS, JAVA_INT));
        complete = Sqlite3Native.fn("sqlite3_complete", FunctionDescriptor.of(JAVA_INT, ADDRESS));

        PyModule m = new PyModule("_sqlite3", ME);
        m.attrs.put("__doc__", null);
        exceptions(m);
        prepareProtocol(m);
        for (Map.Entry<String, Long> e : Sqlite3Consts.CONSTANTS.entrySet()) m.attrs.put(e.getKey(), e.getValue());
        if (LangVersion.atLeast(3, 15) && Sqlite3Native.has("sqlite3_keyword_count")) m.attrs.put("SQLITE_KEYWORDS", keywords());
        m.attrs.put("sqlite_version", Sqlite3Native.libraryVersion());
        m.attrs.put("threadsafety", threadsafety());
        if (!LangVersion.atLeast(3, 14)) m.attrs.put("_deprecated_version", "2.6.0");
        adapters = new PyDict();
        converters = new PyDict();
        callbackTracebacks = false;
        baseTypeAdapted = false;
        m.attrs.put("adapters", adapters);
        m.attrs.put("converters", converters);
        function(m, "complete_statement", Sqlite3Module::completeStatement);
        function(m, "register_adapter", Sqlite3Module::registerAdapter);
        function(m, "register_converter", Sqlite3Module::registerConverter);
        function(m, "enable_callback_tracebacks", Sqlite3Module::enableCallbackTracebacks);
        function(m, "adapt", Sqlite3Module::adaptCall);
        function(m, "connect", Sqlite3Connection::connect);
        Sqlite3Statement.define();
        PyClass connection = Sqlite3Connection.define(), cursor = Sqlite3Cursor.define(), row = Sqlite3Row.define();
        Sqlite3Txn.install(connection, cursor, m);
        Sqlite3Types.install(connection, cursor, m);
        Sqlite3Callbacks.install(connection, cursor, m);
        Sqlite3Blob.install(connection, cursor, m);
        Sqlite3Extras.install(connection, cursor, m);
        for (PyClass c : new PyClass[]{connection, cursor, row}) {
            Sqlite3Connection.complete(c);
            m.attrs.put(c.name, c);
        }
        Sqlite3Connection.installTestHook(m);
        module = m;
        return m;
    }

    private static void function(PyModule m, String name, NativeFunction.Body body) {
        NativeFunction nf = new NativeFunction(name, body);
        nf.attrs.put("__module__", "_sqlite3");
        nf.attrs.put("__self__", m);
        m.attrs.put(name, nf);
    }

    // ---- exceptions ------------------------------------------------------------------------------------------------

    private static PyClass exception(PyModule m, String name, Object base) {
        PyClass c = (PyClass) PyRuntime.classCreate(name, "sqlite3");
        PyRuntime.classAddBase(c, base);
        finish(c);
        m.attrs.put(name, c);
        return c;
    }

    /** CPython's order: Error, Warning (both from Exception), InterfaceError and DatabaseError, then DatabaseError's six. */
    private static void exceptions(PyModule m) {
        Object exception = PyRuntime.builtinType("Exception");
        errorC = exception(m, "Error", exception);
        warningC = exception(m, "Warning", exception);
        interfaceErrorC = exception(m, "InterfaceError", errorC);
        databaseErrorC = exception(m, "DatabaseError", errorC);
        internalErrorC = exception(m, "InternalError", databaseErrorC);
        operationalErrorC = exception(m, "OperationalError", databaseErrorC);
        programmingErrorC = exception(m, "ProgrammingError", databaseErrorC);
        integrityErrorC = exception(m, "IntegrityError", databaseErrorC);
        dataErrorC = exception(m, "DataError", databaseErrorC);
        notSupportedErrorC = exception(m, "NotSupportedError", databaseErrorC);
    }

    /** An instance of {@code cls} with the one argument {@code message}, ready to throw. */
    static PyException error(PyClass cls, String message) {
        return PyRuntime.userException(PyRuntime.instantiate(cls, new Object[]{message}));
    }

    /** CPython's {@code raise_exception}: the message plus {@code sqlite_errorcode} and {@code sqlite_errorname}. */
    static PyException error(PyClass cls, String message, int code) {
        Object inst = PyRuntime.instantiate(cls, new Object[]{message});
        PyRuntime.setattr(inst, "sqlite_errorcode", (long) code);
        String name = Sqlite3Consts.errorName(code);
        PyRuntime.setattr(inst, "sqlite_errorname", name == null ? "unknown" : name);
        return PyRuntime.userException(inst);
    }

    /** CPython's {@code get_exception_class} (util.c); null for SQLITE_OK. NOMEM is handled by the callers. */
    private static PyClass exceptionClass(int code) {
        return switch (code) {
            case 0 -> null;                                                   // SQLITE_OK
            case 2, 12 -> internalErrorC;                                     // INTERNAL, NOTFOUND
            case 1, 3, 4, 5, 6, 8, 9, 10, 13, 14, 15, 16, 17 -> operationalErrorC; // ERROR PERM ABORT BUSY LOCKED READONLY INTERRUPT IOERR FULL CANTOPEN PROTOCOL EMPTY SCHEMA
            case 11 -> databaseErrorC;                                        // CORRUPT
            case 18 -> dataErrorC;                                            // TOOBIG
            case 19, 20 -> integrityErrorC;                                   // CONSTRAINT, MISMATCH
            case 21, 25 -> interfaceErrorC;                                   // MISUSE, RANGE
            default -> databaseErrorC;
        };
    }

    private static final int SQLITE_NOMEM = 7;

    /**
     * CPython's {@code set_error_from_db}, to be thrown: the class from {@code sqlite3_errcode(db)}, the code from
     * {@code sqlite3_extended_errcode(db)}, the message from {@code sqlite3_errmsg(db)}. Null when the code is SQLITE_OK,
     * where CPython sets no exception; the caller then follows its own CPython code path. Never {@code throw} the
     * result without a null check (a null would become a Java NullPointerException).
     */
    static PyException raiseFromDb(MemorySegment db) {
        try {
            int primary = (int) errcode.invokeExact(db);
            if (primary == SQLITE_NOMEM) return new PyException("MemoryError", null);   // PyErr_NoMemory: args ()
            PyClass cls = exceptionClass(primary);
            if (cls == null) return null;
            int extended = (int) extendedErrcode.invokeExact(db);
            String message = Sqlite3Native.str((MemorySegment) errmsg.invokeExact(db));
            return error(cls, message, extended);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    /**
     * CPython's {@code set_error_from_code}, to be thrown: the class and {@code sqlite3_errstr} of {@code code}. Null for
     * SQLITE_OK, where CPython sets no exception. Never {@code throw} the result without a null check.
     */
    static PyException raiseFromCode(int code) {
        if (code == SQLITE_NOMEM) return new PyException("MemoryError", null);   // PyErr_NoMemory: args ()
        PyClass cls = exceptionClass(code);
        if (cls == null) return null;
        try {
            return error(cls, Sqlite3Native.str((MemorySegment) errstr.invokeExact(code)), code);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    // ---- module values ---------------------------------------------------------------------------------------------

    /** CPython's {@code get_threadsafety}; the loader already requires serialized mode (1), so this is 3. */
    private static long threadsafety() {
        try {
            int mode = (int) Sqlite3Native.fn("sqlite3_threadsafe", FunctionDescriptor.of(JAVA_INT)).invokeExact();
            return switch (mode) {
                case 0 -> 0L;
                case 1 -> 3L;
                case 2 -> 1L;
                default -> throw error(interfaceErrorC, "Unable to interpret SQLite threadsafety mode. Got " + mode + ", expected 0, 1, or 2");
            };
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    /** CPython 3.15's {@code add_keyword_tuple}. */
    private static PyTuple keywords() {
        try (Arena arena = Arena.ofConfined()) {
            int count = (int) Sqlite3Native.fn("sqlite3_keyword_count", FunctionDescriptor.of(JAVA_INT)).invokeExact();
            MethodHandle name = Sqlite3Native.fn("sqlite3_keyword_name", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, ADDRESS));
            MemorySegment ptr = arena.allocate(ADDRESS);
            MemorySegment size = arena.allocate(JAVA_INT);
            List<Object> out = new ArrayList<>(count);
            for (int i = 0; i < count; i++) {
                int rc = (int) name.invokeExact(i, ptr, size);
                if (rc != 0) throw raiseFromCode(rc);
                byte[] b = Sqlite3Native.bytes(ptr.get(ADDRESS, 0), size.get(JAVA_INT, 0));
                out.add(CodecsCore.decodeUtf8(b, "strict", true, new int[1]));
            }
            return NativeTypes.tupleOf(out);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    // ---- PrepareProtocol -------------------------------------------------------------------------------------------

    private static void prepareProtocol(PyModule m) {
        PyClass c = define("sqlite3", "PrepareProtocol", null);
        PyRuntime.classAddAttr(c, "__doc__", "PEP 246 style object adaption protocol type.");
        methodVarKw(c, Sqlite3Module.class, "__init__", "prepareProtocolInit", "self", "args", "kwargs", new PyDict());
        finish(c);
        seal(c);
        prepareProtocolC = c;
        m.attrs.put("PrepareProtocol", c);
    }

    /** {@code PrepareProtocol.__init__} accepts any arguments and does nothing. */
    public static Object prepareProtocolInit(Object self, Object args, Object kwargs) { return null; }

    // ---- module functions ------------------------------------------------------------------------------------------

    /** {@code complete_statement(statement)}: clinic keyword parsing, {@code statement: str}. */
    private static Object completeStatement(List<Object> a, Map<Object, Object> k) {
        Object statement = Sqlite3Args.clinic("complete_statement", a, k, 0, 1, 1, 0, "statement")[0];
        if (!(NativeSubclass.unwrap(statement) instanceof String s)) throw Sqlite3Args.badArgument("complete_statement", "argument 'statement'", "str", statement);
        try (Arena arena = Arena.ofConfined()) {
            MemorySegment text = Sqlite3Native.utf8(arena, s);
            if (s.indexOf('\0') >= 0) throw new PyException("ValueError", "embedded null character");
            return (int) complete.invokeExact(text) != 0;
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }

    /** {@code register_adapter(type, adapter, /)}: any type object; the key is (type, PrepareProtocol). */
    private static Object registerAdapter(List<Object> a, Map<Object, Object> k) {
        Sqlite3Args.noKeywords("_sqlite3.register_adapter()", k);
        Sqlite3Args.positional("register_adapter", a, 2, 2);
        Object type = a.get(0);
        if (type == PyRuntime.builtinType("int") || type == PyRuntime.builtinType("float")
            || type == PyRuntime.builtinType("str") || type == PyRuntime.builtinType("bytearray")) {
            baseTypeAdapted = true;
        }
        adapters.put(NativeTypes.tuple(type, prepareProtocolC), a.get(1));
        return null;
    }

    /** {@code register_converter(typename, converter, /)}: the key is {@code typename.upper()}. */
    private static Object registerConverter(List<Object> a, Map<Object, Object> k) {
        Sqlite3Args.noKeywords("_sqlite3.register_converter()", k);
        Sqlite3Args.positional("register_converter", a, 2, 2);
        if (!(NativeSubclass.unwrap(a.get(0)) instanceof String)) throw Sqlite3Args.badArgument("register_converter", "argument 1", "str", a.get(0));
        converters.put(PyRuntime.callMethod0(a.get(0), "upper"), a.get(1));
        return null;
    }

    /** {@code enable_callback_tracebacks(enable, /)}: METH_O, {@code enable: int}. */
    private static Object enableCallbackTracebacks(List<Object> a, Map<Object, Object> k) {
        Object enable = Sqlite3Args.one("_sqlite3.enable_callback_tracebacks()", a, k);
        callbackTracebacks = Sqlite3Args.cInt(enable) != 0;
        return null;
    }

    /** {@code adapt(obj, proto=PrepareProtocol, alt=<unrepresentable>, /)}. */
    private static Object adaptCall(List<Object> a, Map<Object, Object> k) {
        Sqlite3Args.noKeywords("_sqlite3.adapt()", k);
        Sqlite3Args.positional("adapt", a, 1, 3);
        return adapt(a.get(0), a.size() > 1 ? a.get(1) : prepareProtocolC, a.size() > 2 ? a.get(2) : Sqlite3Args.MISSING);
    }

    /**
     * CPython's {@code pysqlite_microprotocols_adapt}: the registry entry for (type(obj), proto), else
     * {@code proto.__adapt__(obj)}, else {@code obj.__conform__(proto)} (None or a TypeError means "not adapted"),
     * else {@code alt} when given ({@link Sqlite3Args#MISSING} when not), else ProgrammingError("can't adapt").
     */
    static Object adapt(Object obj, Object proto, Object alt) {
        Object adapter = adapters.getOrDefault(NativeTypes.tuple(PyRuntime.typeOf(obj), proto), Sqlite3Args.MISSING);
        if (adapter != Sqlite3Args.MISSING) return call(adapter, obj);
        Object r = tryAdapt(proto, "__adapt__", obj);
        if (r != Sqlite3Args.MISSING) return r;
        r = tryAdapt(obj, "__conform__", proto);
        if (r != Sqlite3Args.MISSING) return r;
        if (alt != Sqlite3Args.MISSING) return alt;
        throw error(programmingErrorC, "can't adapt");
    }

    private static Object call(Object callable, Object arg) {
        List<Object> args = new ArrayList<>();
        args.add(arg);
        return PyRuntime.callFunction(callable, args, new LinkedHashMap<Object, Object>());
    }

    private static Object tryAdapt(Object owner, String method, Object arg) {
        Object f = PyRuntime.getattrDefault(owner, method, Sqlite3Args.MISSING);
        if (f == Sqlite3Args.MISSING) return Sqlite3Args.MISSING;
        try {
            Object r = call(f, arg);
            return r == null ? Sqlite3Args.MISSING : r;
        } catch (RuntimeException e) {
            if (PyRuntime.exceptionMatches(e, "TypeError")) return Sqlite3Args.MISSING;
            throw e;
        }
    }
}
