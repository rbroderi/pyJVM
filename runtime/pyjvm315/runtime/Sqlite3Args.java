// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigInteger;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;

/**
 * Argument parsing of {@code _sqlite3} with CPython's exact TypeError texts and check order (N6 plan, ticket 2 item 4b):
 * {@code _PyArg_CheckPositional}, {@code _PyArg_UnpackKeywords} (Argument Clinic functions with keywords),
 * {@code _PyArg_NoKeywords} for METH_FASTCALL / METH_O functions, {@code _PyArg_BadArgument}, {@code PyLong_AsInt},
 * and the positional rules of {@code sqlite3.connect()} per lane.
 */
final class Sqlite3Args {
    private Sqlite3Args() {}

    /** Marks a parameter that was not given (None is null in pyJVM). */
    static final Object MISSING = NativeArgs.MISSING;

    private static PyException typeError(String message) { return new PyException("TypeError", message); }

    private static boolean hasKeywords(Map<Object, Object> k) { return k != null && !k.isEmpty(); }

    /** {@code _PyArg_CheckPositional}: "name expected [at least |at most ]N argument[s], got M". */
    static void positional(String name, List<Object> a, int min, int max) {
        int n = a.size();
        if (n < min) {
            throw typeError(name + " expected " + (min == max ? "" : "at least ") + min + " argument" + (min == 1 ? "" : "s") + ", got " + n);
        }
        if (n > max) {
            throw typeError(name + " expected " + (min == max ? "" : "at most ") + max + " argument" + (max == 1 ? "" : "s") + ", got " + n);
        }
    }

    /**
     * A METH_FASTCALL function called with keywords: "{@code function} takes no keyword arguments", where
     * {@code function} is CPython's {@code _PyObject_FunctionStr} ({@code _sqlite3.adapt()}, {@code Cursor.execute()}).
     */
    static void noKeywords(String function, Map<Object, Object> k) {
        if (hasKeywords(k)) throw typeError(function + " takes no keyword arguments");
    }

    /** A METH_O function: the keyword check first, then "{@code function} takes exactly one argument (n given)". */
    static Object one(String function, List<Object> a, Map<Object, Object> k) {
        noKeywords(function, k);
        if (a.size() != 1) throw typeError(function + " takes exactly one argument (" + a.size() + " given)");
        return a.get(0);
    }

    /** {@code _PyArg_BadArgument}: "fname() argument 1 must be str, not int" / "argument 'name' ...". */
    static PyException badArgument(String fname, String argument, String expected, Object value) {
        return typeError(fname + "() " + argument + " must be " + expected + ", not " + (value == null ? "None" : PyRuntime.typeName(value)));
    }

    /**
     * {@code _PyArg_UnpackKeywords} for a clinic function {@code fname} with {@code posonly} positional-only parameters
     * followed by the keyword-capable parameters {@code names}: the CPython check order and texts. Returns one slot per
     * parameter, {@link #MISSING} for an optional one that was not given.
     */
    static Object[] clinic(String fname, List<Object> a, Map<Object, Object> k, int posonly, int minpos, int maxpos, int minkw, String... names) {
        int nargs = a.size();
        int nkw = k == null ? 0 : k.size();
        int maxargs = posonly + names.length;
        int minposonly = Math.min(posonly, minpos);
        int reqlimit = minkw != 0 ? maxpos + minkw : minpos;
        Object[] buf = new Object[maxargs];
        Arrays.fill(buf, MISSING);
        if (nkw == 0 && minkw == 0 && minpos <= nargs && nargs <= maxpos) {
            for (int i = 0; i < nargs; i++) buf[i] = a.get(i);
            return buf;
        }
        if (nargs + nkw > maxargs) {
            throw typeError(fname + "() takes at most " + maxargs + " " + (nargs == 0 ? "keyword " : "") + "argument" + (maxargs == 1 ? "" : "s")
                + " (" + (nargs + nkw) + " given)");
        }
        if (nargs > maxpos) {
            if (maxpos == 0) throw typeError(fname + "() takes no positional arguments");
            throw typeError(fname + "() takes " + (minpos < maxpos ? "at most" : "exactly") + " " + maxpos + " positional argument" + (maxpos == 1 ? "" : "s")
                + " (" + nargs + " given)");
        }
        if (nargs < minposonly) {
            throw typeError(fname + "() takes " + (minposonly < maxpos ? "at least" : "exactly") + " " + minposonly + " positional argument"
                + (minposonly == 1 ? "" : "s") + " (" + nargs + " given)");
        }
        for (int i = 0; i < nargs; i++) buf[i] = a.get(i);
        int left = nkw;
        for (int i = Math.max(nargs, posonly); i < maxargs; i++) {
            Object current = MISSING;
            if (left > 0) {
                String keyword = names[i - posonly];
                if (k.containsKey(keyword)) current = k.get(keyword);
            } else if (i >= reqlimit) {
                break;
            }
            buf[i] = current;
            if (current != MISSING) {
                left--;
            } else if (i < minpos || (maxpos <= i && i < reqlimit)) {
                throw typeError(fname + "() missing required argument '" + names[i - posonly] + "' (pos " + (i + 1) + ")");
            }
        }
        if (left > 0) {
            for (int i = posonly; i < nargs; i++) {
                String keyword = names[i - posonly];
                if (k.containsKey(keyword)) {
                    throw typeError("argument for " + fname + "() given by name ('" + keyword + "') and position (" + (i + 1) + ")");
                }
            }
            List<String> known = Arrays.asList(names);
            for (Object key : k.keySet()) {
                if (!(key instanceof String s)) throw typeError("keywords must be strings");
                if (!known.contains(s)) {
                    String suggestion = suggestion(names, s);
                    throw typeError(fname + "() got an unexpected keyword argument '" + s + "'"
                        + (suggestion == null ? "" : ". Did you mean '" + suggestion + "'?"));
                }
            }
        }
        return buf;
    }

    // ---- CPython's Python/suggestions.c (identical on 3.13.18, 3.14.10 and 3.15.2), used by getargs.c's
    // error_unexpected_keyword_arg on all three lanes: the candidates are the keyword parameter names (kwtuple).

    private static final int MAX_CANDIDATE_ITEMS = 750, MAX_STRING_SIZE = 40, MOVE_COST = 2, CASE_COST = 1;

    /** {@code _Py_CalculateSuggestions(kwlist, name)}: the closest candidate within the distance rule, or null. */
    static String suggestion(String[] candidates, String name) {
        if (candidates.length >= MAX_CANDIDATE_ITEMS) return null;
        byte[] nameUtf8 = utf8OrNull(name);
        if (nameUtf8 == null) return null;   // PyUnicode_AsUTF8AndSize fails: no suggestion (the plain text is raised)
        long suggestionDistance = Long.MAX_VALUE;
        String suggestion = null;
        for (String item : candidates) {
            if (item.equals(name)) continue;
            byte[] itemUtf8 = utf8OrNull(item);
            if (itemUtf8 == null) return null;
            long maxDistance = (long) (nameUtf8.length + itemUtf8.length + 3) * MOVE_COST / 6;
            maxDistance = Math.min(maxDistance, suggestionDistance - 1);
            long distance = levenshtein(nameUtf8, itemUtf8, maxDistance);
            if (distance > maxDistance) continue;
            if (suggestion == null || distance < suggestionDistance) {
                suggestion = item;
                suggestionDistance = distance;
            }
        }
        return suggestion;
    }

    private static byte[] utf8OrNull(String s) {
        try {
            return CodecsCore.encodeUtf8(s, "strict");
        } catch (PyException e) {
            return null;
        }
    }

    /** {@code substitution_cost} on C {@code char} (signed bytes, as on x86-64). */
    private static int substitutionCost(byte a, byte b) {
        if ((a & 31) != (b & 31)) return MOVE_COST;
        if (a == b) return 0;
        int x = a, y = b;
        if ('A' <= x && x <= 'Z') x += 'a' - 'A';
        if ('A' <= y && y <= 'Z') y += 'a' - 'A';
        return x == y ? CASE_COST : MOVE_COST;
    }

    /** {@code levenshtein_distance} with its affix trimming, size cut-offs and early exits. */
    private static long levenshtein(byte[] a0, byte[] b0, long maxCost) {
        int aStart = 0, aSize = a0.length, bStart = 0, bSize = b0.length;
        while (aSize > 0 && bSize > 0 && a0[aStart] == b0[bStart]) { aStart++; aSize--; bStart++; bSize--; }
        while (aSize > 0 && bSize > 0 && a0[aStart + aSize - 1] == b0[bStart + bSize - 1]) { aSize--; bSize--; }
        if (aSize == 0 || bSize == 0) return (long) (aSize + bSize) * MOVE_COST;
        if (aSize > MAX_STRING_SIZE || bSize > MAX_STRING_SIZE) return maxCost + 1;
        byte[] a = a0, b = b0;
        if (bSize < aSize) {
            byte[] t = a; a = b; b = t;
            int ts = aStart; aStart = bStart; bStart = ts;
            ts = aSize; aSize = bSize; bSize = ts;
        }
        if ((long) (bSize - aSize) * MOVE_COST > maxCost) return maxCost + 1;
        long[] buffer = new long[aSize];
        long tmp = MOVE_COST;
        for (int i = 0; i < aSize; i++) { buffer[i] = tmp; tmp += MOVE_COST; }
        long result = 0;
        for (int bi = 0; bi < bSize; bi++) {
            byte code = b[bStart + bi];
            long distance = result = (long) bi * MOVE_COST;
            long minimum = Long.MAX_VALUE;
            for (int ai = 0; ai < aSize; ai++) {
                long substitute = distance + substitutionCost(code, a[aStart + ai]);
                distance = buffer[ai];
                long insertDelete = Math.min(result, distance) + MOVE_COST;
                result = Math.min(insertDelete, substitute);
                buffer[ai] = result;
                if (result < minimum) minimum = result;
            }
            if (minimum > maxCost) return maxCost + 1;
        }
        return result;
    }

    /** {@code PyLong_AsInt}: an int (or an object with {@code __index__}) in C int range. */
    static int cInt(Object value) {
        BigInteger v = BuiltinsExtra.rangeIndex(value);
        if (v.bitLength() > 31) throw new PyException("OverflowError", "Python int too large to convert to C int");
        return v.intValue();
    }

    /** {@code sqlite3.connect()}'s positional parameters: (database, timeout, detect_types, isolation_level, check_same_thread, factory, ...). */
    private static final int FACTORY_POS = 5;

    /**
     * {@code sqlite3.connect()} before it calls the factory: on 3.15 more than one positional argument is a TypeError; on
     * 3.13 / 3.14 two to eight positional arguments raise the DeprecationWarning, and the factory may be positional (5).
     * Returns the factory to call: the positional or keyword {@code factory}, else {@code dflt}.
     */
    static Object connectFactory(List<Object> a, Map<Object, Object> k, Object dflt) {
        int nargs = a.size();
        if (LangVersion.atLeast(3, 15)) {
            if (nargs > 1) throw typeError("connect() takes at most 1 positional arguments (" + nargs + " given)");
        } else {
            if (nargs > 1 && nargs <= 8) {
                List<Object> w = new ArrayList<>();
                w.add("Passing more than 1 positional argument to sqlite3.connect() is deprecated. Parameters 'timeout', 'detect_types', "
                    + "'isolation_level', 'check_same_thread', 'factory', 'cached_statements' and 'uri' will become keyword-only "
                    + "parameters in Python 3.15.");
                w.add(PyRuntime.builtinType("DeprecationWarning"));
                w.add(1L);
                WarningsModule.warn(w, new java.util.LinkedHashMap<>());
            }
            if (nargs > FACTORY_POS) return a.get(FACTORY_POS);
        }
        if (k != null && k.containsKey("factory")) return k.get("factory");
        return dflt;
    }
}
