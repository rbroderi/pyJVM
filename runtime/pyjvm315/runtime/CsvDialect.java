// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigInteger;
import java.util.List;
import java.util.Map;

/**
 * The {@code _csv.Dialect} object: the validated options of a reader or writer. A port of {@code dialect_new} and its
 * {@code _set_*} / {@code dialect_check_*} helpers in CPython's {@code Modules/_csv.c}. The texts of the argument errors
 * differ by lane: 3.13 names the C type ({@code tp_name}) and says "1-character string", 3.14 and later print the fully
 * qualified type name ({@code %T}) and "unicode character"; 3.15 lets only an AttributeError pass when it reads an option
 * from a dialect object, the earlier lanes ignore every error there.
 */
final class CsvDialect {
    private CsvDialect() {}

    /** "No value": an option not given (Python's None is the Java null, so null cannot mean absent). */
    static final Object ABSENT = new Object();

    static final int NOT_SET = -1;
    static final int QUOTE_MINIMAL = 0, QUOTE_ALL = 1, QUOTE_NONNUMERIC = 2, QUOTE_NONE = 3, QUOTE_STRINGS = 4, QUOTE_NOTNULL = 5;
    static final String[] QUOTE_NAMES = {"QUOTE_MINIMAL", "QUOTE_ALL", "QUOTE_NONNUMERIC", "QUOTE_NONE", "QUOTE_STRINGS", "QUOTE_NOTNULL"};

    private static final boolean V14 = LangVersion.atLeast(3, 14);
    private static final boolean V15 = LangVersion.atLeast(3, 15);

    /** The state of a Dialect object. */
    static final class D {
        boolean doublequote, skipinitialspace, strict;
        int quoting;
        int delimiter, quotechar, escapechar;
        /** The line terminator as given (a str subclass stays what it is) and its text. */
        Object lineterminatorObj;
        String lt;
    }

    private static final String[] KWS = {"dialect", "delimiter", "doublequote", "escapechar", "lineterminator", "quotechar", "quoting", "skipinitialspace", "strict"};

    private static PyException typeError(String text) { return new PyException("TypeError", text); }

    private static PyException valueError(String text) { return new PyException("ValueError", text); }

    /** {@code %T} on 3.14 and later (module-qualified, except builtins and __main__), {@code tp_name} on 3.13. */
    static String tpName(Object v) {
        if (V14 && v instanceof PyInstance i) {
            String module = i.cls.displayModule();
            if (module != null && !module.equals("builtins") && !module.equals("__main__")) return module + "." + i.cls.qualname;
            return i.cls.qualname;
        }
        return PyRuntime.typeName(v);
    }

    // ---- PyArg_ParseTupleAndKeywords("|OOOOOOOOO", kwlist) with no function name ------------------------------------------

    private static Object[] parseArgs(List<Object> args, Map<Object, Object> kw) {
        int len = KWS.length, nargs = args.size(), left = kw.size();
        if (nargs + left > len)
            throw typeError("function takes at most " + len + (nargs == 0 ? " keyword" : "") + " arguments (" + (nargs + left) + " given)");
        Object[] out = new Object[len];
        for (int i = 0; i < len; i++) {
            Object cur = i < nargs ? args.get(i) : ABSENT;
            if (left > 0 && kw.containsKey(KWS[i])) {
                if (i < nargs) throw typeError("argument for function given by name ('" + KWS[i] + "') and position (" + (i + 1) + ")");
                cur = kw.get(KWS[i]);
                left--;
            }
            out[i] = cur;
        }
        if (left > 0) {
            for (Object key : kw.keySet()) {
                if (!(key instanceof String s) || !java.util.Arrays.asList(KWS).contains(s))
                    throw typeError("this function got an unexpected keyword argument '" + key + "'");
            }
        }
        return out;
    }

    // ---- the _set_* helpers --------------------------------------------------------------------------------------------------

    private static boolean setBool(Object src, boolean dflt) {
        return src == ABSENT ? dflt : PyRuntime.truth(src);
    }

    private static int setInt(String name, Object src, int dflt) {
        if (src == ABSENT) return dflt;
        if (!(src instanceof Long || src instanceof BigInteger))
            throw typeError("\"" + name + "\" must be an integer" + (V14 ? ", not " + tpName(src) : ""));
        BigInteger b = src instanceof Long l ? BigInteger.valueOf(l) : (BigInteger) src;
        if (b.bitLength() > 31) throw new PyException("OverflowError", "Python int too large to convert to C int");
        return b.intValue();
    }

    private static int codePoint(String name, Object src, boolean orNone, int dflt) {
        if (src == ABSENT) return dflt;
        if (src == null && orNone) return NOT_SET;
        Object u = NativeSubclass.unwrap(src);
        String what = orNone ? "a unicode character or None" : "a unicode character";
        if (!(u instanceof String s)) {
            throw typeError(V14 ? "\"" + name + "\" must be " + what + ", not " + tpName(src)
                : "\"" + name + "\" must be string" + (orNone ? " or None" : "") + ", not " + PyRuntime.typeName(src));
        }
        int len = s.codePointCount(0, s.length());
        if (len != 1) {
            throw typeError(V14 ? "\"" + name + "\" must be " + what + ", not a string of length " + len
                : "\"" + name + "\" must be a 1-character string");
        }
        return s.codePointAt(0);
    }

    private static void checkChar(String name, int c, D d, boolean allowSpace) {
        if (c == '\r' || c == '\n' || (c == ' ' && !allowSpace)) throw valueError("bad " + name + " value");
        if (d.lt.indexOf(c) >= 0) throw valueError("bad " + name + " or lineterminator value");
    }

    private static void checkChars(String n1, String n2, int c1, int c2) {
        if (c1 == c2 && c1 != NOT_SET) throw valueError("bad " + n1 + " or " + n2 + " value");
    }

    /** {@code getattr(dialect, name)}, or {@link #ABSENT}: 3.15 passes every error but AttributeError on, the earlier lanes none. */
    private static Object option(Object dialect, String name) {
        try {
            return PyRuntime.getattr(dialect, name);
        } catch (PyException e) {
            if (V15 && !PyRuntime.exceptionMatches(e, "AttributeError")) throw e;
            return ABSENT;
        }
    }

    private static boolean isDialect(CsvModule.State st, Object o) {
        return o instanceof PyInstance i && i.cls.mro.contains(st.dialectC);
    }

    /**
     * {@code dialect_new}: returns the dialect object (the argument itself when it already is one and nothing overrides it).
     * {@code cls} is the class being instantiated; the dialect state is attached to the new instance.
     */
    static Object create(CsvModule.State st, Object cls, List<Object> args, Map<Object, Object> kw) {
        Object[] v = parseArgs(args, kw);
        Object dialect = v[0];
        if (dialect != ABSENT) {
            if (NativeSubclass.unwrap(dialect) instanceof String) dialect = st.getDialect(dialect);
            boolean none = true;
            for (int i = 1; i < v.length; i++) none &= v[i] == ABSENT;
            if (none && isDialect(st, dialect)) return dialect;
        }
        if (dialect != ABSENT) {
            for (int i = 1; i < v.length; i++) if (v[i] == ABSENT) v[i] = option(dialect, KWS[i]);
        }
        D d = new D();
        d.delimiter = codePoint("delimiter", v[1], false, ',');
        d.doublequote = setBool(v[2], true);
        d.escapechar = codePoint("escapechar", v[3], true, NOT_SET);
        setLineterminator(d, v[4]);
        d.quotechar = codePoint("quotechar", v[5], true, '"');
        d.quoting = setInt("quoting", v[6], QUOTE_MINIMAL);
        d.skipinitialspace = setBool(v[7], false);
        d.strict = setBool(v[8], false);
        validate(d, v[5] == null, v[6] == ABSENT);
        return NativeTypes.newInstance((PyClass) cls, d);
    }

    private static void setLineterminator(D d, Object src) {
        if (src == ABSENT) {
            d.lineterminatorObj = "\r\n";
            d.lt = "\r\n";
        } else if (NativeSubclass.unwrap(src) instanceof String s) {
            d.lineterminatorObj = src;
            d.lt = s;
        } else if (!V14 && src == null) {
            d.lineterminatorObj = null;   // 3.13 accepts None here and refuses it below ("lineterminator must be set")
            d.lt = null;
        } else {
            throw typeError(V14 ? "\"lineterminator\" must be a string, not " + tpName(src) : "\"lineterminator\" must be a string");
        }
    }

    private static void validate(D d, boolean quotecharNone, boolean quotingAbsent) {
        if (d.quoting < 0 || d.quoting > QUOTE_NOTNULL) throw typeError("bad \"quoting\" value");
        if (quotecharNone && quotingAbsent) d.quoting = QUOTE_NONE;
        if (d.quoting != QUOTE_NONE && d.quotechar == NOT_SET) throw typeError("quotechar must be set if quoting enabled");
        if (d.lt == null) throw typeError("lineterminator must be set");
        checkChar("delimiter", d.delimiter, d, true);
        checkChar("escapechar", d.escapechar, d, !d.skipinitialspace);
        checkChar("quotechar", d.quotechar, d, !d.skipinitialspace);
        checkChars("delimiter", "escapechar", d.delimiter, d.escapechar);
        checkChars("delimiter", "quotechar", d.delimiter, d.quotechar);
        checkChars("escapechar", "quotechar", d.escapechar, d.quotechar);
    }

    /** {@code get_char_or_None}. */
    static Object charOrNone(int c) {
        return c == NOT_SET ? null : new String(Character.toChars(c));
    }
}
