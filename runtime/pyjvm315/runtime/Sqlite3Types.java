// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_INT;

import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;

/**
 * Adapters, converters, {@code detect_types}, {@code text_factory}, {@code row_factory} (N6 ticket 6; CPython's
 * {@code cursor.c}: {@code need_adapt}, {@code pysqlite_build_row_cast_map}, {@code _pysqlite_build_column_name},
 * {@code _pysqlite_fetch_one_row}, and the row factory call of {@code pysqlite_cursor_iternext}). Everything here runs
 * under the connection lock.
 */
final class Sqlite3Types {
    private Sqlite3Types() {}

    private static final int PARSE_DECLTYPES = 1, PARSE_COLNAMES = 2;

    private static final MethodHandle COLUMN_DECLTYPE = Sqlite3Native.fn("sqlite3_column_decltype", FunctionDescriptor.of(ADDRESS, ADDRESS, JAVA_INT));

    private static final Object STR = PyRuntime.builtinType("str");
    private static final Object BYTES = PyRuntime.builtinType("bytes");
    private static final Object BYTEARRAY = PyRuntime.builtinType("bytearray");

    /** Adds this file's methods and attributes to Connection and Cursor (none: the factories live in Connection and Cursor). */
    static void install(PyClass connection, PyClass cursor, PyModule module) {}

    /** {@code PyObject_CallOneArg} / two arguments. */
    private static Object call(Object callable, Object... args) {
        List<Object> list = new ArrayList<>(args.length);
        for (Object a : args) list.add(a);
        return PyRuntime.callFunction(callable, list, new LinkedHashMap<Object, Object>());
    }

    // ---- parameters ---------------------------------------------------------------------------------------------------

    /**
     * CPython's {@code need_adapt}: exact {@code int}, {@code float}, {@code str} and {@code bytearray} bind as they are
     * unless {@code register_adapter} was called for one of those four types. Everything else (None, bool, bytes,
     * memoryview, subclasses) goes through {@code adapt(obj, PrepareProtocol, obj)}, which returns the object itself when
     * nothing adapts it.
     */
    static boolean needAdapt(Object v) {
        if (Sqlite3Module.baseTypeAdapted) return true;
        return !(v instanceof Long || v instanceof BigInteger || v instanceof Double || v instanceof String || v instanceof PyByteArray);
    }

    /** Called for every bound parameter before the native bind; returns the value to bind. */
    static Object adapt(Sqlite3Connection.ConnState c, Object value) {
        if (!needAdapt(value)) return value;
        return Sqlite3Module.adapt(value, Sqlite3Module.prepareProtocolC, value);
    }

    // ---- columns ------------------------------------------------------------------------------------------------------

    /**
     * The first item of a {@code description} entry for the column named {@code name}: with {@code PARSE_COLNAMES} the name
     * is cut at the first {@code [}, and at the blank before it.
     */
    static Object describe(Sqlite3Connection.ConnState c, String name) {
        if ((c.detectTypes & PARSE_COLNAMES) == 0) return name;
        int pos = name.indexOf('[');
        if (pos < 0) return name;
        if (pos > 0 && name.charAt(pos - 1) == ' ') pos--;
        return name.substring(0, pos);
    }

    /** {@code _pysqlite_get_converter}: the {@code converters} entry for {@code key.upper()}; {@link Sqlite3Args#MISSING} when absent. */
    private static Object converterFor(String key) {
        Object upper = PyRuntime.callMethod0(key, "upper");
        return Sqlite3Module.converters.getOrDefault(upper, Sqlite3Args.MISSING);
    }

    /**
     * {@code pysqlite_build_row_cast_map}, called by {@code execute} after each step into {@code CursorState.castMap}:
     * null without {@code detect_types}, else one converter (or null) per column.
     * With {@code PARSE_COLNAMES} the text between the last {@code [} and the next {@code ]} of the column name is tried
     * first; with {@code PARSE_DECLTYPES} the declared type up to a blank or {@code (} when that found nothing. A
     * registered {@code None} counts as found (it blocks the declared-type lookup) and is never called. A failure is
     * {@code OperationalError("Error while building row_cast_map")} caused by the original error.
     */
    static Object[] buildCastMap(Sqlite3Connection.ConnState c, Sqlite3Statement.StmtState s) {
        if (c.detectTypes == 0) return null;
        try {
            int n = Sqlite3Statement.columnCount(s);
            Object[] map = new Object[n];
            for (int i = 0; i < n; i++) {
                Object found = Sqlite3Args.MISSING;
                if ((c.detectTypes & PARSE_COLNAMES) != 0) {
                    String col = Sqlite3Statement.columnName(s, i);
                    int start = -1;
                    for (int p = 0; p < col.length(); p++) {
                        char ch = col.charAt(p);
                        if (ch == '[') {
                            start = p + 1;
                        } else if (ch == ']' && start >= 0) {
                            found = converterFor(col.substring(start, p));
                            break;
                        }
                    }
                }
                if (found == Sqlite3Args.MISSING && (c.detectTypes & PARSE_DECLTYPES) != 0) {
                    String decl = declType(s, i);
                    if (decl != null) {
                        int p = 0;
                        while (p < decl.length() && decl.charAt(p) != ' ' && decl.charAt(p) != '(') p++;
                        found = converterFor(decl.substring(0, p));
                    }
                }
                map[i] = found == Sqlite3Args.MISSING ? null : found;
            }
            return map;
        } catch (PyException e) {
            PyException wrapped = Sqlite3Module.error(Sqlite3Module.operationalErrorC, "Error while building row_cast_map");
            Object inner = ExceptionGroupSupport.instanceFor(e);
            wrapped.cause = inner;
            wrapped.context = inner;
            wrapped.suppressContext = true;
            throw wrapped;
        }
    }

    /** {@code sqlite3_column_decltype}, decoded; null when the column has no declared type. */
    private static String declType(Sqlite3Statement.StmtState s, int i) {
        MemorySegment st = Sqlite3Statement.live(s);
        byte[] b;
        try {
            b = Sqlite3Statement.cstr((MemorySegment) COLUMN_DECLTYPE.invokeExact(st, i));
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
        return b == null ? null : CodecsCore.decodeUtf8(b, "strict", true, new int[1]);
    }

    /**
     * One row from the raw column values of {@link Sqlite3Statement#readRow} (TEXT arrives as UTF-8 {@code byte[]}). A
     * column with a converter is read as {@code sqlite3_column_blob} bytes and passed to it (NULL and zero-length values
     * give None without a call); the others follow {@code text_factory}.
     */
    static Object convertRow(Sqlite3Cursor.CursorState cs, Sqlite3Statement.StmtState s, Object[] raw) {
        return convertRow(cs, s, raw, null, null);
    }

    /**
     * As above for a row the cursor buffered after resetting its statement ({@code s} is null): {@code blobs[i]} is what
     * a converter receives, {@code names[i]} the column name for the decode error.
     */
    static Object convertRow(Sqlite3Cursor.CursorState cs, Sqlite3Statement.StmtState s, Object[] raw, byte[][] blobs, byte[][] names) {
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(cs.connection);
        Object[] cast = cs.castMap;
        PyTuple t = new PyTuple();
        for (int i = 0; i < raw.length; i++) {
            Object conv = cast != null && i < cast.length ? cast[i] : null;
            Object v = raw[i];
            if (conv != null) {
                byte[] b = blobs != null ? blobs[i] : Sqlite3Statement.columnBlob(s, i);
                t.items.add(b.length == 0 ? null : call(conv, new PyBytes(b)));
            } else if (v instanceof byte[] b) {
                Object tf = c.textFactory;
                if (tf == STR) t.items.add(Sqlite3Statement.decodeText(s, i, b, names));
                else if (tf == BYTES) t.items.add(new PyBytes(b));
                else if (tf == BYTEARRAY) t.items.add(new PyByteArray(b));
                else t.items.add(call(tf, new PyBytes(b)));
            } else {
                t.items.add(v);
            }
        }
        return t;
    }

    /** The row {@code fetch*} and iteration return: the cursor's row factory called with (cursor, row), when it is not None. */
    static Object applyRowFactory(Object cursor, Sqlite3Cursor.CursorState cs, Object row) {
        Object factory = cs.rowFactory;
        return factory == null ? row : call(factory, cursor, row);
    }
}
