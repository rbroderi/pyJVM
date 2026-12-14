// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigInteger;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;

/**
 * The decoder of {@code _json}: {@code scanstring_unicode}, {@code _parse_object_unicode}, {@code _parse_array_unicode},
 * {@code _match_number_unicode} and {@code scan_once_unicode} of CPython's {@code Modules/_json.c}, step for step. Indices are
 * code point indices, as in Python: a string with surrogates is read from its code point array.
 */
final class JsonScanner {
    private JsonScanner() {}

    /** The scanner's settings, read once from the decoder (the members of {@code _json.Scanner}). */
    static final class Cfg {
        boolean strict, floatFast, intFast;
        Object objectHook, pairsHook, arrayHook, parseFloat, parseInt, parseConstant;
    }

    /** The text being scanned, by code point. */
    static final class Src {
        final Object doc;
        final String s;
        final int[] cp;
        final int len;

        /** The last text looked at, by identity: a {@code raw_decode} loop passes the same string every time, so its surrogate scan is paid once. */
        private static final class Seen {
            final java.lang.ref.WeakReference<String> text;
            final int[] cp;
            Seen(String text, int[] cp) { this.text = new java.lang.ref.WeakReference<>(text); this.cp = cp; }
        }
        private static volatile Seen last;

        Src(Object doc, String s) {
            this.doc = doc;
            this.s = s;
            Seen seen = last;
            if (seen == null || seen.text.get() != s) {
                boolean surrogates = false;
                for (int i = 0, n = s.length(); i < n && !surrogates; i++) surrogates = Character.isSurrogate(s.charAt(i));
                seen = new Seen(s, surrogates ? s.codePoints().toArray() : null);
                last = seen;
            }
            this.cp = seen.cp;
            this.len = cp == null ? s.length() : cp.length;
        }

        int at(int i) { return cp == null ? s.charAt(i) : cp[i]; }
        String sub(int a, int b) { return cp == null ? s.substring(a, b) : new String(cp, a, b - a); }
    }

    /**
     * {@code Py_EnterRecursiveCall}: the C scanner stops at a nesting of its own, counted in {@code nx[1]}. CPython 3.13
     * allows about 3000 levels whatever {@code sys.setrecursionlimit} says; 3.14 and later watch the machine stack instead
     * (about 11000 and 13800 levels here). The limits are the depths measured on the three lanes.
     */
    private static final int MAX_DEPTH = LangVersion.atLeast(3, 15) ? 13800 : LangVersion.atLeast(3, 14) ? 11300 : 2998;

    private static void enter(int[] nx, String what) {
        if (nx[1] >= MAX_DEPTH) throw new PyException("RecursionError", "maximum recursion depth exceeded while decoding a JSON " + what + " from a unicode string");
        nx[1]++;
    }

    private static boolean white(int c) { return c == ' ' || c == '\t' || c == '\n' || c == '\r'; }
    private static boolean digit(int c) { return c >= '0' && c <= '9'; }

    private static PyException err(String msg, Src s, long pos) { return JsonModule.decodeError(msg, s.doc, pos); }
    private static PyException stop(long idx) { return new PyException("StopIteration", (Object) idx); }

    private static int skip(Src s, int idx) {
        int n = s.len;
        while (idx < n && white(s.at(idx))) idx++;
        return idx;
    }

    private static int hex4(Src s, int at, int errEnd) {
        int c = 0;
        for (int i = at; i < at + 4; i++) {
            int d = s.at(i);
            c <<= 4;
            if (d >= '0' && d <= '9') c |= d - '0';
            else if (d >= 'a' && d <= 'f') c |= d - 'a' + 10;
            else if (d >= 'A' && d <= 'F') c |= d - 'A' + 10;
            else throw err("Invalid \\uXXXX escape", s, errEnd - 5);
        }
        return c;
    }

    /** {@code scanstring_unicode}: {@code end} is the index just after the opening quote; {@code nx[0]} gets the index after the closing one. */
    static String scanString(Src s, int end, boolean strict, int[] nx) {
        int len = s.len, begin = end - 1;
        StringBuilder out = null;
        while (true) {
            int next, c = 0;
            for (next = end; next < len; next++) {
                int d = s.at(next);
                c = d;
                if (d == '"' || d == '\\') break;
                if (d <= 0x1f && strict) throw err("Invalid control character at", s, next);
            }
            if (c == '"') {
                if (out == null) {
                    nx[0] = next + 1;
                    return s.sub(end, next);
                }
            } else if (c != '\\') {
                throw err("Unterminated string starting at", s, begin);
            } else if (out == null) {
                out = new StringBuilder();
            }
            if (next != end) out.append(s.sub(end, next));
            next++;
            if (c == '"') {
                end = next;
                break;
            }
            if (next == len) throw err("Unterminated string starting at", s, begin);
            c = s.at(next);
            if (c != 'u') {
                end = next + 1;
                c = simpleEscape(c);
                if (c == 0) throw err("Invalid \\escape", s, end - 2);
            } else {
                next++;
                end = next + 4;
                if (end > len) throw err("Invalid \\uXXXX escape", s, next - 1);
                c = hex4(s, next, end);
                next = end;
                if (c >= 0xD800 && c <= 0xDBFF && end + 6 < len && s.at(end) == '\\' && s.at(end + 1) == 'u') {
                    int c2 = hex4(s, end + 2, end + 6);
                    end += 6;
                    if (c2 >= 0xDC00 && c2 <= 0xDFFF) c = ((c - 0xD800) << 10 | (c2 - 0xDC00)) + 0x10000;
                    else end -= 6;
                }
            }
            out.appendCodePoint(c);
        }
        nx[0] = end;
        return out.toString();
    }

    private static int simpleEscape(int c) {
        switch (c) {
            case '"': case '\\': case '/': return c;
            case 'b': return '\b';
            case 'f': return '\f';
            case 'n': return '\n';
            case 'r': return '\r';
            case 't': return '\t';
            default: return 0;
        }
    }

    private static Object call1(Object f, Object arg) {
        ArrayList<Object> a = new ArrayList<>();
        a.add(arg);
        return PyRuntime.callFunction(f, a, new LinkedHashMap<Object, Object>());
    }

    @SuppressWarnings("unchecked")
    private static Object parseObject(Cfg c, Src s, HashMap<String, String> memo, int idx, int[] nx) {
        int endIdx = s.len - 1;
        boolean pairs = c.pairsHook != null;
        ArrayList<Object> pairList = pairs ? new ArrayList<>() : null;
        PyDict dict = pairs ? null : new PyDict();
        idx = skip(s, idx);
        if (idx > endIdx || s.at(idx) != '}') {
            while (true) {
                if (idx > endIdx || s.at(idx) != '"') throw err("Expecting property name enclosed in double quotes", s, idx);
                String key = scanString(s, idx + 1, c.strict, nx);
                String memoKey = memo.putIfAbsent(key, key);
                if (memoKey != null) key = memoKey;
                idx = skip(s, nx[0]);
                if (idx > endIdx || s.at(idx) != ':') throw err("Expecting ':' delimiter", s, idx);
                idx = skip(s, idx + 1);
                Object val = scanOnce(c, s, memo, idx, nx);
                if (pairs) {
                    PyTuple t = new PyTuple();
                    t.items.add(key);
                    t.items.add(val);
                    pairList.add(t);
                } else {
                    dict.put(key, val);
                }
                idx = skip(s, nx[0]);
                if (idx <= endIdx && s.at(idx) == '}') break;
                if (idx > endIdx || s.at(idx) != ',') throw err("Expecting ',' delimiter", s, idx);
                int comma = idx;
                idx = skip(s, idx + 1);
                if (idx <= endIdx && s.at(idx) == '}') throw err("Illegal trailing comma before end of object", s, comma);
            }
        }
        nx[0] = idx + 1;
        if (pairs) return call1(c.pairsHook, pairList);
        if (c.objectHook != null) return call1(c.objectHook, dict);
        return dict;
    }

    private static Object parseArray(Cfg c, Src s, HashMap<String, String> memo, int idx, int[] nx) {
        int endIdx = s.len - 1;
        ArrayList<Object> list = new ArrayList<>();
        idx = skip(s, idx);
        if (idx > endIdx || s.at(idx) != ']') {
            while (true) {
                list.add(scanOnce(c, s, memo, idx, nx));
                idx = skip(s, nx[0]);
                if (idx <= endIdx && s.at(idx) == ']') break;
                if (idx > endIdx || s.at(idx) != ',') throw err("Expecting ',' delimiter", s, idx);
                int comma = idx;
                idx = skip(s, idx + 1);
                if (idx <= endIdx && s.at(idx) == ']') throw err("Illegal trailing comma before end of array", s, comma);
            }
        }
        if (idx > endIdx || s.at(idx) != ']') throw err("Expecting value", s, endIdx);
        nx[0] = idx + 1;
        if (c.arrayHook != null) return call1(c.arrayHook, list);
        return list;
    }

    private static Object constant(Cfg c, String text, int idx, int[] nx) {
        Object r = call1(c.parseConstant, text);
        nx[0] = idx + text.length();
        return r;
    }

    private static boolean word(Src s, int idx, String w) {
        if (idx + w.length() - 1 >= s.len) return false;
        for (int i = 1; i < w.length(); i++) if (s.at(idx + i) != w.charAt(i)) return false;
        return true;
    }

    /** {@code _match_number_unicode}. */
    private static Object matchNumber(Cfg c, Src s, int start, int[] nx) {
        int endIdx = s.len - 1, idx = start;
        boolean isFloat = false;
        if (s.at(idx) == '-') {
            idx++;
            if (idx > endIdx) throw stop(start);
        }
        if (s.at(idx) >= '1' && s.at(idx) <= '9') {
            idx++;
            while (idx <= endIdx && digit(s.at(idx))) idx++;
        } else if (s.at(idx) == '0') {
            idx++;
        } else {
            throw stop(start);
        }
        if (idx < endIdx && s.at(idx) == '.' && digit(s.at(idx + 1))) {
            isFloat = true;
            idx += 2;
            while (idx <= endIdx && digit(s.at(idx))) idx++;
        }
        if (idx < endIdx && (s.at(idx) == 'e' || s.at(idx) == 'E')) {
            int eStart = idx;
            idx++;
            if (idx < endIdx && (s.at(idx) == '-' || s.at(idx) == '+')) idx++;
            while (idx <= endIdx && digit(s.at(idx))) idx++;
            if (digit(s.at(idx - 1))) isFloat = true;
            else idx = eStart;
        }
        Object custom = isFloat ? (c.floatFast ? null : c.parseFloat) : (c.intFast ? null : c.parseInt);
        Object rval;
        String text = s.sub(start, idx);
        if (custom != null) rval = call1(custom, text);
        else if (isFloat) rval = Double.parseDouble(text);
        else rval = parseInt(text);
        nx[0] = idx;
        return rval;
    }

    private static Object parseInt(String text) {
        int digits = text.startsWith("-") ? text.length() - 1 : text.length();
        if (digits <= 18) return Long.parseLong(text);
        SysExtras.checkIntStrDigits(digits);
        return PyRuntime.compact(new BigInteger(text));
    }

    /** {@code scan_once_unicode}: one JSON term starting at {@code idx} (which is inside the text). */
    static Object scanOnce(Cfg c, Src s, HashMap<String, String> memo, int idx, int[] nx) {
        if (idx >= s.len) throw stop(idx);
        switch (s.at(idx)) {
            case '"':
                return scanString(s, idx + 1, c.strict, nx);
            case '{':
                enter(nx, "object");
                try { return parseObject(c, s, memo, idx + 1, nx); } finally { nx[1]--; }
            case '[':
                enter(nx, "array");
                try { return parseArray(c, s, memo, idx + 1, nx); } finally { nx[1]--; }
            case 'n':
                if (word(s, idx, "null")) { nx[0] = idx + 4; return null; }
                break;
            case 't':
                if (word(s, idx, "true")) { nx[0] = idx + 4; return Boolean.TRUE; }
                break;
            case 'f':
                if (word(s, idx, "false")) { nx[0] = idx + 5; return Boolean.FALSE; }
                break;
            case 'N':
                if (word(s, idx, "NaN")) return constant(c, "NaN", idx, nx);
                break;
            case 'I':
                if (word(s, idx, "Infinity")) return constant(c, "Infinity", idx, nx);
                break;
            case '-':
                if (word(s, idx, "-Infinity")) return constant(c, "-Infinity", idx, nx);
                break;
            default:
                break;
        }
        return matchNumber(c, s, idx, nx);
    }
}
