// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigInteger;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** The {@code _csv.writer} object: {@code csv_writerow} and {@code join_append_data}, with the same quoting decisions. */
final class CsvWriter {
    private CsvWriter() {}

    static final class Wr {
        CsvModule.State st;
        Object write;
        Object dialectObj;
        CsvDialect.D d;
        final StringBuilder rec = new StringBuilder();
        int numFields;
    }

    static Wr state(Object self) { return NativeTypes.state(self, Wr.class, "_csv.writer"); }

    /** {@code csv_writer}. */
    static Object writer(CsvModule.State st, List<Object> args, Map<Object, Object> kw) {
        Wr w = new Wr();
        w.st = st;
        List<Object> a = CsvModule.unpack("writer", 1, 2, args);
        Object write = null;
        try {
            write = PyRuntime.getattr(a.get(0), "write");
        } catch (PyException e) {
            if (!PyRuntime.exceptionMatches(e, "AttributeError")) throw e;
        }
        if (write == null || !(Boolean) PyRuntime.callable_(write)) throw new PyException("TypeError", "argument 1 must have a \"write\" method");
        w.write = write;
        Object dialect = CsvModule.callDialect(st, a.size() > 1 ? a.get(1) : CsvDialect.ABSENT, kw);
        w.dialectObj = dialect;
        w.d = CsvModule.dialectState(dialect);
        return NativeTypes.newInstance(st.writerC, w);
    }

    public static Object dialect(Object self) { return state(self).dialectObj; }

    private static Object one(String name, Object self, Object args, Object kwargs) {
        Map<?, ?> k = (Map<?, ?>) kwargs;
        if (!k.isEmpty()) throw new PyException("TypeError", "writer." + name + "() takes no keyword arguments");
        List<Object> a = ((PyTuple) args).items;
        if (a.size() != 1) throw new PyException("TypeError", "writer." + name + "() takes exactly one argument (" + a.size() + " given)");
        return a.get(0);
    }

    public static Object writerow(Object self, Object args, Object kwargs) {
        Object seq = one("writerow", self, args, kwargs);
        return writeRow(state(self), seq);
    }

    public static Object writerows(Object self, Object args, Object kwargs) {
        Object seqseq = one("writerows", self, args, kwargs);
        Wr w = state(self);
        Object rows = PyRuntime.iter(seqseq);
        for (Object row = PyRuntime.iterStep(rows); row != PyRuntime.ITER_END; row = PyRuntime.iterStep(rows)) writeRow(w, row);
        return null;
    }

    /** {@code PyNumber_Check}: an int, float, bool or complex, or an object whose type has {@code __index__}, {@code __int__} or {@code __float__}. */
    static boolean isNumber(Object v) {
        if (v instanceof Long || v instanceof BigInteger || v instanceof Double || v instanceof Boolean || v instanceof PyComplex) return true;
        if (v instanceof PyInstance i) {
            for (String n : new String[]{"__index__", "__int__", "__float__"})
                if (i.cls.lookupMethod(n) != null || i.cls.lookupAttr(n) != PyRuntime.MISSING) return true;
            if (i.payload != null) return isNumber(i.payload);
        }
        return false;
    }

    /** {@code csv_writerow_lock_held}. */
    private static Object writeRow(Wr w, Object seq) {
        CsvDialect.D d = w.d;
        Object it;
        try {
            it = PyRuntime.iter(seq);
        } catch (PyException e) {
            if (PyRuntime.exceptionMatches(e, "TypeError")) throw w.st.error("iterable expected, not " + PyRuntime.typeName(seq));
            throw e;
        }
        w.rec.setLength(0);
        w.numFields = 0;
        boolean nullField = false;
        for (Object field = PyRuntime.iterStep(it); field != PyRuntime.ITER_END; field = PyRuntime.iterStep(it)) {
            boolean quoted = switch (d.quoting) {
                case CsvDialect.QUOTE_NONNUMERIC -> !isNumber(field);
                case CsvDialect.QUOTE_ALL -> true;
                case CsvDialect.QUOTE_STRINGS -> NativeSubclass.unwrap(field) instanceof String;
                case CsvDialect.QUOTE_NOTNULL -> field != null;
                default -> false;
            };
            nullField = field == null;
            if (NativeSubclass.unwrap(field) instanceof String s) joinAppend(w, s, quoted);
            else if (nullField) joinAppend(w, null, quoted);
            else joinAppend(w, PyRuntime.pyStr(field), quoted);
        }
        if (w.numFields > 0 && w.rec.length() == 0) {
            if (d.quoting == CsvDialect.QUOTE_NONE || (nullField && (d.quoting == CsvDialect.QUOTE_STRINGS || d.quoting == CsvDialect.QUOTE_NOTNULL)))
                throw w.st.error("single empty field record must be quoted");
            w.numFields--;
            joinAppend(w, null, true);
        }
        w.rec.append(d.lt);
        List<Object> a = new ArrayList<>();
        a.add(w.rec.toString());
        return PyRuntime.callFunction(w.write, a, new LinkedHashMap<Object, Object>());
    }

    /** {@code join_append}: {@code field} is null for None. */
    private static void joinAppend(Wr w, String field, boolean quoted) {
        CsvDialect.D d = w.d;
        if ((field == null || field.isEmpty()) && d.delimiter == ' ' && d.skipinitialspace) {
            if (d.quoting == CsvDialect.QUOTE_NONE
                || (field == null && (d.quoting == CsvDialect.QUOTE_STRINGS || d.quoting == CsvDialect.QUOTE_NOTNULL)))
                throw w.st.error("empty field must be quoted if delimiter is a space and skipinitialspace is true");
            quoted = true;
        }
        boolean[] q = {quoted};
        appendData(w, field, q, false);
        appendData(w, field, q, true);
        w.numFields++;
    }

    /**
     * {@code join_append_data}: the first pass (copy false) finds out whether the field needs quotes and whether it can be
     * written at all; the second writes the delimiter, the opening quote, the field with its escapes and the closing quote.
     */
    private static void appendData(Wr w, String field, boolean[] quoted, boolean copy) {
        CsvDialect.D d = w.d;
        StringBuilder out = w.rec;
        if (w.numFields > 0 && copy) out.appendCodePoint(d.delimiter);
        if (copy && quoted[0]) out.appendCodePoint(d.quotechar);
        if (field != null) {
            for (int i = 0; i < field.length(); ) {
                int c = field.codePointAt(i);
                i += Character.charCount(c);
                boolean wantEscape = false;
                if (c == d.delimiter || c == d.escapechar || c == d.quotechar || c == '\n' || c == '\r' || d.lt.indexOf(c) >= 0) {
                    if (d.quoting == CsvDialect.QUOTE_NONE) {
                        wantEscape = true;
                    } else {
                        if (c == d.quotechar) {
                            if (d.doublequote) {
                                if (copy) out.appendCodePoint(d.quotechar);
                            } else {
                                wantEscape = true;
                            }
                        } else if (c == d.escapechar) {
                            wantEscape = true;
                        }
                        if (!wantEscape) quoted[0] = true;
                    }
                    if (wantEscape) {
                        if (d.escapechar == CsvDialect.NOT_SET) throw w.st.error("need to escape, but no escapechar set");
                        if (copy) out.appendCodePoint(d.escapechar);
                    }
                }
                if (copy) out.appendCodePoint(c);
            }
        }
        if (copy && quoted[0]) out.appendCodePoint(d.quotechar);
    }
}
