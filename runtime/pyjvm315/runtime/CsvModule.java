// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.NativeTypes.*;

import java.math.BigInteger;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * {@code _csv}, the C half of the {@code csv} module: the types {@code Dialect}, {@code Reader} (named {@code reader}) and
 * {@code Writer} (named {@code writer}), the exception {@code Error}, the dialect registry and the field size limit. A port
 * of CPython's {@code Modules/_csv.c}: {@link CsvDialect} validates the options, {@link CsvReader} is the parser's state
 * machine, {@link CsvWriter} joins the fields of a record. The registry and the limit belong to the module object
 * ({@link State}); a reader or writer keeps the state of the module that made it. Argument errors follow the lane's C code.
 */
final class CsvModule {
    private CsvModule() {}

    static final String ME = CsvModule.class.getName();
    private static final boolean V14 = LangVersion.atLeast(3, 14);

    /** The per-module state of {@code _csvstate}. */
    static final class State {
        PyClass dialectC, readerC, writerC, errorC;
        final PyDict dialects = new PyDict();
        volatile long fieldLimit = 128 * 1024;

        PyException error(String message) {
            return PyRuntime.userException(PyRuntime.instantiate(errorC, new Object[]{message}));
        }

        /** One registry lookup (null when absent) with the lane's text for an unhashable key (3.14 added "cannot use 'T' as a dict key"). */
        Object lookup(Object name) {
            try {
                return dialects.get(name);
            } catch (PyException e) {
                if (V14 && PyRuntime.exceptionMatches(e, "TypeError") && String.valueOf(e.getMessage()).startsWith("unhashable type: '")) {
                    String t = PyRuntime.typeName(name);
                    throw new PyException("TypeError", "cannot use '" + t + "' as a dict key (unhashable type: '" + t + "')");
                }
                throw e;
            }
        }

        /** {@code get_dialect_from_registry}. */
        Object getDialect(Object name) {
            Object d = lookup(name);
            if (d == null) throw error("unknown dialect");
            return d;
        }
    }

    static synchronized PyModule create() {
        PyModule m = new PyModule("_csv", ME);
        State st = new State();
        PyClass err = (PyClass) PyRuntime.classCreate("Error", "_csv");
        PyRuntime.classAddBase(err, PyRuntime.builtinType("Exception"));
        finish(err);
        st.errorC = err;
        st.dialectC = dialectType(st);
        st.readerC = readerType();
        st.writerC = writerType();
        m.attrs.put("__doc__", "CSV parsing and writing.\n");
        function(m, "reader", READER_DOC, (a, k) -> CsvReader.reader(st, a, k));
        function(m, "writer", WRITER_DOC, (a, k) -> CsvWriter.writer(st, a, k));
        function(m, "register_dialect", REGISTER_DOC, (a, k) -> registerDialect(st, a, k));
        function(m, "list_dialects", "Return a list of all known dialect names.", (a, k) -> listDialects(st, a, k));
        function(m, "unregister_dialect", "Delete the name/dialect mapping associated with a string name.", (a, k) -> unregisterDialect(st, a, k));
        function(m, "get_dialect", "Return the dialect instance associated with name.", (a, k) -> getDialect(st, a, k));
        function(m, "field_size_limit", "Sets an upper limit on parsed fields.\n\nReturns old limit. If limit is not given, no new limit is set and\nthe old limit is returned",
            (a, k) -> fieldSizeLimit(st, a, k));
        m.attrs.put("Dialect", st.dialectC);
        m.attrs.put("Reader", st.readerC);
        m.attrs.put("Writer", st.writerC);
        m.attrs.put("_dialects", st.dialects);
        for (int i = 0; i < CsvDialect.QUOTE_NAMES.length; i++) m.attrs.put(CsvDialect.QUOTE_NAMES[i], (long) i);
        m.attrs.put("Error", err);
        return m;
    }

    private static final String READER_DOC = "Return a reader object that will process lines from the given iterable.\n\n"
        + "The \"iterable\" argument can be any object that returns a line\n"
        + "of input for each iteration, such as a file object or a list.  The\n"
        + "optional \"dialect\" argument defines a CSV dialect.  The function\n"
        + "also accepts optional keyword arguments which override settings\n"
        + "provided by the dialect.\n\n"
        + "The returned object is an iterator.  Each iteration returns a row\n"
        + "of the CSV file (which can span multiple input lines).\n";
    private static final String WRITER_DOC = "Return a writer object that will write user data on the given file object.\n\n"
        + "The \"fileobj\" argument can be any object that supports the file API.\n"
        + "The optional \"dialect\" argument defines a CSV dialect.  The function\n"
        + "also accepts optional keyword arguments which override settings\n"
        + "provided by the dialect.\n";
    private static final String REGISTER_DOC = "Create a mapping from a string name to a CVS dialect.\n\n"
        + "The optional \"dialect\" argument specifies the base dialect instance\n"
        + "or the name of the registered dialect.  The function also accepts\n"
        + "optional keyword arguments which override settings provided by the\n"
        + "dialect.\n";

    private static void function(PyModule m, String name, String doc, NativeFunction.Body body) {
        NativeFunction f = new NativeFunction(name, body, m);
        f.attrs.put("__doc__", doc);
        m.attrs.put(name, f);
    }

    // ---- the three types -----------------------------------------------------------------------------------------------------

    private static final String DIALECT_DOC = "CSV dialect\n\nThe Dialect type records CSV parsing and generation options.\n";
    private static final String READER_TYPE_DOC = "CSV reader\n\nReader objects are responsible for reading and parsing tabular data\nin CSV format.\n";
    private static final String WRITER_TYPE_DOC = "CSV writer\n\nWriter objects are responsible for generating tabular data\nin CSV format from sequence input.\n";

    private static void addNew(PyClass cls, String javaName) {
        PyRuntime.classAddMethodEx(cls, "__new__", CsvModule.class, javaName, "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(cls, "__new__", cls.methods.get("__new__").function);
    }

    /** A static type in CPython: subclassable, immutable, no __dict__; its missing-attribute texts name tp_name. */
    private static void staticType(PyClass cls, String tpName) {
        finish(cls);
        cls.instanceDictAllowed = false;
        cls.tpName = tpName;
        immutable(cls);
    }

    private static PyClass dialectType(State st) {
        PyClass cls = define("_csv", "Dialect", null);
        st.dialectC = cls;   // the __new__ below checks against it
        // __new__ carries this module's State in its closure, so it checks against its own module's Dialect
        PyEnv env = new PyEnv(null);
        env.values.put("state", st);
        PyRuntime.classAddMethodClosure(cls, "__new__", ME, "dialectNew", "static", "", "", "", "args", "kwargs", new PyDict(), "<native>", 0L, env);
        PyRuntime.classAddAttr(cls, "__new__", cls.methods.get("__new__").function);
        methodVar(cls, CsvModule.class, "__reduce__", "dialectReduce", "self", "args");
        methodVar(cls, CsvModule.class, "__reduce_ex__", "dialectReduce", "self", "args");
        for (String n : new String[]{"delimiter", "escapechar", "lineterminator", "quotechar", "quoting"}) {
            NativeFunction getter = new NativeFunction(n, (a, k) -> dialectGet(a.get(0), n));
            NativeFunction refuse = new NativeFunction(n, (a, k) -> {
                throw new PyException("AttributeError", "attribute '" + n + "' of '_csv.Dialect' objects is not writable");
            });
            cls.attrs.put(n, new PyManagedProperty(getter, refuse, refuse, null));
        }
        for (String n : new String[]{"skipinitialspace", "doublequote", "strict"}) {
            NativeFunction getter = new NativeFunction(n, (a, k) -> {
                CsvDialect.D d = dialectState(a.get(0));
                return n.equals("strict") ? d.strict : n.equals("doublequote") ? d.doublequote : d.skipinitialspace;
            });
            NativeFunction refuse = new NativeFunction(n, (a, k) -> {
                throw new PyException("AttributeError", "readonly attribute");
            });
            cls.attrs.put(n, new PyManagedProperty(getter, refuse, refuse, null));
        }
        PyRuntime.setattr(cls, "__doc__", DIALECT_DOC);
        staticType(cls, "_csv.Dialect");
        return cls;
    }

    private static PyClass readerType() {
        PyClass cls = define("_csv", "reader", null);
        addNew(cls, "noNew");
        Class<?> c = CsvReader.class;
        method(cls, c, "__iter__", "iter", "self");
        method(cls, c, "__next__", "next", "self");
        PyRuntime.classAddProperty(cls, "dialect", ME, "reader_dialect", "readonly");
        PyRuntime.classAddProperty(cls, "line_num", ME, "reader_line_num", "readonly");
        PyRuntime.setattr(cls, "__doc__", READER_TYPE_DOC);
        noPickle(cls, false);
        staticType(cls, "_csv.reader");
        return cls;
    }

    private static PyClass writerType() {
        PyClass cls = define("_csv", "writer", null);
        addNew(cls, "noNew");
        Class<?> c = CsvWriter.class;
        methodVarKw(cls, c, "writerow", "writerow", "self", "args", "kwargs", new PyDict());
        methodVarKw(cls, c, "writerows", "writerows", "self", "args", "kwargs", new PyDict());
        PyRuntime.classAddProperty(cls, "dialect", ME, "writer_dialect", "readonly");
        PyRuntime.setattr(cls, "__doc__", WRITER_TYPE_DOC);
        noPickle(cls, false);
        staticType(cls, "_csv.writer");
        return cls;
    }

    // ---- Dialect --------------------------------------------------------------------------------------------------------------

    /** {@code Dialect.__new__}: the tp_new wrapper's checks (against this module's Dialect), then {@code dialect_new}. */
    @SuppressWarnings("unchecked")
    public static Object dialectNew(Object env, Object args, Object kwargs) {
        State st = (State) ((PyEnv) env).values.get("state");
        List<Object> a = ((PyTuple) args).items;
        Map<Object, Object> kw = (Map<Object, Object>) kwargs;
        String who = "_csv.Dialect.__new__(";
        if (a.isEmpty()) throw new PyException("TypeError", who + "): not enough arguments");
        if (a.get(0) instanceof PyBuiltinType bt)
            throw new PyException("TypeError", who + bt.name + "): " + bt.name + " is not a subtype of _csv.Dialect");
        if (!(a.get(0) instanceof PyClass c)) throw new PyException("TypeError", who + "X): X is not a type object (" + PyRuntime.typeName(a.get(0)) + ")");
        if (!c.mro.contains(st.dialectC))
            throw new PyException("TypeError", who + c.tpName() + "): " + c.tpName() + " is not a subtype of _csv.Dialect");
        return CsvDialect.create(st, c, new ArrayList<>(a.subList(1, a.size())), kw);
    }

    /** {@code _call_dialect}: {@code Dialect(dialect_inst, **kwargs)}, or {@code Dialect(**kwargs)} without one. */
    static Object callDialect(State st, Object dialectArg, Map<Object, Object> kwargs) {
        List<Object> args = new ArrayList<>();
        if (dialectArg != CsvDialect.ABSENT) args.add(dialectArg);
        return CsvDialect.create(st, st.dialectC, args, kwargs);
    }

    public static Object noNew(Object cls, Object args, Object kwargs) {
        PyClass c = (PyClass) cls;
        // tp_name: the static types are "_csv.reader" and "_csv.writer"; a subclass made by class is its bare name
        String tp = c.name.equals("reader") || c.name.equals("writer") ? "_csv." + c.name : c.name;
        throw new PyException("TypeError", "cannot create '" + tp + "' instances");
    }

    public static Object dialectReduce(Object self, Object args) {
        throw new PyException("TypeError", "cannot pickle '" + ((PyInstance) self).cls.name + "' instances");
    }

    static CsvDialect.D dialectState(Object self) { return state(self, CsvDialect.D.class, "_csv.Dialect"); }

    private static Object dialectGet(Object self, String name) {
        CsvDialect.D d = dialectState(self);
        return switch (name) {
            case "delimiter" -> CsvDialect.charOrNone(d.delimiter);
            case "escapechar" -> CsvDialect.charOrNone(d.escapechar);
            case "quotechar" -> CsvDialect.charOrNone(d.quotechar);
            case "lineterminator" -> d.lineterminatorObj;
            default -> (long) d.quoting;
        };
    }

    public static Object reader_dialect(Object self) { return CsvReader.state(self).dialectObj; }
    public static Object reader_line_num(Object self) { return CsvReader.state(self).lineNum; }
    public static Object writer_dialect(Object self) { return CsvWriter.state(self).dialectObj; }

    public static Object readonly(Object self, Object value) { throw new PyException("AttributeError", "readonly attribute"); }

    // ---- argument helpers -----------------------------------------------------------------------------------------------------

    /** {@code PyArg_UnpackTuple(args, name, min, max)}: 3.13 passes the empty name. */
    static List<Object> unpack(String name, int min, int max, List<Object> args) {
        String n = V14 ? name : "";
        int got = args.size();
        if (got < min)
            throw new PyException("TypeError", n + " expected " + (min == max ? "" : "at least ") + min + " argument" + (min == 1 ? "" : "s") + ", got " + got);
        if (got > max)
            throw new PyException("TypeError", n + " expected " + (min == max ? "" : "at most ") + max + " argument" + (max == 1 ? "" : "s") + ", got " + got);
        return args;
    }

    /**
     * The argument clinic's one parameter that may be given by position or keyword: the value, or
     * {@link CsvDialect#ABSENT} when optional and not given.
     */
    private static Object clinicOne(String fname, String param, boolean required, List<Object> args, Map<Object, Object> kw) {
        int nargs = args.size(), nkw = kw.size();
        if (nargs + nkw > 1)
            throw new PyException("TypeError", fname + "() takes at most 1 " + (nargs == 0 ? "keyword " : "") + "argument (" + (nargs + nkw) + " given)");
        if (nargs == 1) return args.get(0);
        if (kw.containsKey(param)) return kw.get(param);
        if (required) throw new PyException("TypeError", fname + "() missing required argument '" + param + "' (pos 1)");
        if (nkw > 0) throw new PyException("TypeError", fname + "() got an unexpected keyword argument '" + kw.keySet().iterator().next() + "'");
        return CsvDialect.ABSENT;
    }

    // ---- the registry ---------------------------------------------------------------------------------------------------------

    private static Object registerDialect(State st, List<Object> args, Map<Object, Object> kw) {
        List<Object> a = unpack("register_dialect", 1, 2, args);
        Object name = a.get(0);
        if (!(NativeSubclass.unwrap(name) instanceof String)) throw new PyException("TypeError", "dialect name must be a string");
        Object dialect = callDialect(st, a.size() > 1 ? a.get(1) : CsvDialect.ABSENT, kw);
        st.dialects.put(name, dialect);
        return null;
    }

    private static Object listDialects(State st, List<Object> args, Map<Object, Object> kw) {
        if (!kw.isEmpty()) throw new PyException("TypeError", "_csv.list_dialects() takes no keyword arguments");
        if (!args.isEmpty()) throw new PyException("TypeError", "_csv.list_dialects() takes no arguments (" + args.size() + " given)");
        return new ArrayList<Object>(st.dialects.keySet());
    }

    private static Object unregisterDialect(State st, List<Object> args, Map<Object, Object> kw) {
        Object name = clinicOne("unregister_dialect", "name", true, args, kw);
        // PyDict_Pop on an empty dict returns at once without hashing the key
        if (st.dialects.isEmpty() || st.lookup(name) == null) throw st.error("unknown dialect");
        st.dialects.remove(name);
        return null;
    }

    private static Object getDialect(State st, List<Object> args, Map<Object, Object> kw) {
        return st.getDialect(clinicOne("get_dialect", "name", true, args, kw));
    }

    private static Object fieldSizeLimit(State st, List<Object> args, Map<Object, Object> kw) {
        Object nl = clinicOne("field_size_limit", "new_limit", false, args, kw);
        long old = st.fieldLimit;
        if (nl != CsvDialect.ABSENT) {
            if (!(nl instanceof Long || nl instanceof BigInteger)) throw new PyException("TypeError", "limit must be an integer");
            BigInteger b = nl instanceof Long l ? BigInteger.valueOf(l) : (BigInteger) nl;
            if (b.bitLength() > 63) throw new PyException("OverflowError", "Python int too large to convert to C ssize_t");
            st.fieldLimit = b.longValue();
        }
        return old;
    }
}
