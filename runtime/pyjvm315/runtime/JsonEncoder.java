// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigInteger;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * The encoder of {@code _json}: {@code encoder_listencode_obj}, {@code _list} and {@code _dict}, the string escapers and
 * the indent cache of CPython's {@code Modules/_json.c}. A deep structure overflows the Java stack, which the runtime
 * reports as {@code RecursionError}; from 3.14 an error raised while encoding a list item, a dict item or the result of
 * {@code default} gets CPython's note ("when serializing ...").
 */
final class JsonEncoder {
    private JsonEncoder() {}

    /** The settings of one {@code _json.Encoder}. */
    static final class Enc {
        Object markersObj, defaultFn, encoder, indent, keySepObj, itemSepObj;
        Map<Object, Object> markers;
        String keySep, itemSep;
        boolean sortKeys, skipKeys, allowNan;
        /** 1: {@code encode_basestring_ascii}, 2: {@code encode_basestring}, 0: anything else. */
        int fast;
    }

    /**
     * The output buffer. Only its growth can run the JVM out of memory (a string has no more than 2^31 characters), and only
     * that is turned into MemoryError, never anything a {@code default} or an {@code encoder} does.
     */
    static final class Out {
        private final StringBuilder b = new StringBuilder();

        Out append(char c) {
            try { b.append(c); } catch (OutOfMemoryError e) { throw tooBig(); }
            return this;
        }

        Out append(String t) {
            try { b.append(t); } catch (OutOfMemoryError e) { throw tooBig(); }
            return this;
        }

        private static PyException tooBig() { return new PyException("MemoryError", ""); }

        @Override public String toString() {
            try { return b.toString(); } catch (OutOfMemoryError e) { throw tooBig(); }
        }
    }

    /** The indent cache of one call, and the nesting depth reached in it. */
    static final class Cache extends ArrayList<String> {
        int depth;
    }

    /**
     * {@code Py_EnterRecursiveCall}: the C encoder stops at a depth of its own. CPython 3.13 counts C calls against a fixed
     * budget (about 3000, whatever {@code sys.setrecursionlimit} says); 3.14 and later watch the machine stack instead
     * (about 7000 to 14000 levels here). The limits below are the depths measured on the three lanes.
     */
    private static final int MAX_DEPTH = LangVersion.atLeast(3, 15) ? 6900 : LangVersion.atLeast(3, 14) ? 10300 : 2997;

    private static void enter(Cache cache) {
        if (++cache.depth > MAX_DEPTH) {
            cache.depth--;
            throw new PyException("RecursionError", "maximum recursion depth exceeded while encoding a JSON object");
        }
    }

    private static final boolean NOTES = LangVersion.atLeast(3, 14);
    private static final char[] HEX = "0123456789abcdef".toCharArray();

    // ---- strings ------------------------------------------------------------------------------------------------------------------

    /** {@code ascii_escape_unicode}: a UTF-16 unit above the ASCII range becomes {@code \\uXXXX}, a surrogate pair two of them. */
    static void escapeAscii(Out w, String s) {
        w.append('"');
        for (int i = 0, n = s.length(); i < n; i++) {
            char c = s.charAt(i);
            if (c >= ' ' && c <= '~' && c != '\\' && c != '"') w.append(c);
            else escapeUnit(w, c, true);
        }
        w.append('"');
    }

    /** {@code escape_unicode}: only quotes, backslashes and controls are escaped. */
    static void escapePlain(Out w, String s) {
        w.append('"');
        for (int i = 0, n = s.length(); i < n; i++) {
            char c = s.charAt(i);
            if (c > 0x1f && c != '\\' && c != '"') w.append(c);
            else escapeUnit(w, c, false);
        }
        w.append('"');
    }

    private static void escapeUnit(Out w, char c, boolean ascii) {
        w.append('\\');
        switch (c) {
            case '\\': case '"': w.append(c); break;
            case '\b': w.append('b'); break;
            case '\f': w.append('f'); break;
            case '\n': w.append('n'); break;
            case '\r': w.append('r'); break;
            case '\t': w.append('t'); break;
            default:
                w.append('u').append(HEX[(c >> 12) & 0xf]).append(HEX[(c >> 8) & 0xf]).append(HEX[(c >> 4) & 0xf]).append(HEX[c & 0xf]);
        }
    }

    private static void writeString(Enc s, Out w, Object obj, String str) {
        if (s.fast == 1) { escapeAscii(w, str); return; }
        if (s.fast == 2) { escapePlain(w, str); return; }
        ArrayList<Object> a = new ArrayList<>();
        a.add(obj);
        Object r = PyRuntime.callFunction(s.encoder, a, new LinkedHashMap<Object, Object>());
        if (!(NativeSubclass.unwrap(r) instanceof String out))
            throw new PyException("TypeError", "encoder() must return a string, not " + PyRuntime.typeName(r));
        w.append(out);
    }

    // ---- indent cache ---------------------------------------------------------------------------------------------------------------

    private static PyException concatError(Object indent) {
        return new PyException("TypeError", "can only concatenate str (not \"" + PyRuntime.typeName(indent) + "\") to str");
    }

    private static String indentText(Enc s) {
        if (NativeSubclass.unwrap(s.indent) instanceof String t) return t;
        throw concatError(s.indent);
    }

    private static String repeatIndent(Enc s, long level) {
        Object raw = NativeSubclass.unwrap(s.indent);
        if (raw instanceof String t) {
            if (level <= 0 || t.isEmpty()) return "";
            if (level > (Integer.MAX_VALUE - 8) / t.length()) throw new PyException("MemoryError", "");   // longer than any string
            return t.repeat((int) level);
        }
        if (raw instanceof PyByteSequence || raw instanceof List || raw instanceof PyTuple) throw concatError(s.indent);
        throw new PyException("TypeError", "'" + PyRuntime.typeName(s.indent) + "' object can't be repeated");
    }

    private static Cache createIndentCache(Enc s, long level) {
        String nl = "\n";
        if (level != 0) nl = nl + repeatIndent(s, level);
        Cache cache = new Cache();
        cache.add(nl);
        return cache;
    }

    private static void updateIndentCache(Enc s, int level, Cache cache) {
        String newline = cache.get((level - 1) * 2) + indentText(s);
        cache.add(s.itemSep + newline);
        cache.add(newline);
    }

    private static String itemSeparator(Enc s, int level, Cache cache) {
        if (level * 2 > cache.size()) updateIndentCache(s, level, cache);
        return cache.get(level * 2 - 1);
    }

    private static void newlineIndent(Out w, int level, Cache cache) { w.append(cache.get(level * 2)); }

    // ---- notes ----------------------------------------------------------------------------------------------------------------------

    private static String fullName(Object obj) {
        Object type = PyRuntime.typeOf(obj);
        String module = String.valueOf(PyRuntime.getattr(type, "__module__"));
        String qual = String.valueOf(PyRuntime.getattr(type, "__qualname__"));
        return module.equals("builtins") || module.equals("__main__") ? qual : module + "." + qual;
    }

    private static PyException withNote(PyException e, String note) {
        if (!NOTES) return e;
        ArrayList<Object> a = new ArrayList<>();
        a.add(note);
        ExceptionGroupSupport.addNote(PyRuntime.exceptionInstance(e), a);
        return e;
    }

    // ---- values ---------------------------------------------------------------------------------------------------------------------

    /** {@code encoder_call}: the encoded text of {@code obj}; {@code level} only sizes the indent cache. */
    static String run(Enc s, Object obj, long level) {
        Out w = new Out();
        Cache cache = s.indent != null ? createIndentCache(s, level) : new Cache();
        encodeObj(s, w, obj, 0, cache);
        return w.toString();
    }

    private static String encodeFloat(Enc s, Object obj, double d) {
        if (Double.isNaN(d) || Double.isInfinite(d)) {
            if (!s.allowNan) throw new PyException("ValueError", "Out of range float values are not JSON compliant: " + PyRuntime.pyRepr(obj));
            return d > 0 ? "Infinity" : d < 0 ? "-Infinity" : "NaN";
        }
        return PyRuntime.pyRepr(d);
    }

    private static void encodeObj(Enc s, Out w, Object obj, int level, Cache cache) {
        if (obj == null) { w.append("null"); return; }
        if (obj instanceof Boolean b) { w.append(b ? "true" : "false"); return; }
        Object raw = NativeSubclass.unwrap(obj);
        if (raw instanceof String str) { writeString(s, w, obj, str); return; }
        if (raw instanceof Long || raw instanceof BigInteger) { w.append(PyRuntime.pyRepr(raw)); return; }
        if (raw instanceof Double d) { w.append(encodeFloat(s, obj, d)); return; }
        if (raw instanceof List || raw instanceof PyTuple || raw instanceof PyDict) { encodeContainer(s, w, obj, raw, level, cache); return; }
        encodeOther(s, w, obj, level, cache);
    }

    private static void encodeContainer(Enc s, Out w, Object obj, Object raw, int level, Cache cache) {
        enter(cache);
        try {
            if (raw instanceof PyDict) encodeDict(s, w, obj, raw, level, cache);
            else encodeList(s, w, obj, raw, level, cache);
        } finally {
            cache.depth--;
        }
    }

    private static void encodeOther(Enc s, Out w, Object obj, int level, Cache cache) {
        Object ident = null;
        if (s.markers != null) {
            ident = PyRuntime.id(obj);
            if (s.markers.containsKey(ident)) throw new PyException("ValueError", "Circular reference detected");
            s.markers.put(ident, obj);
        }
        ArrayList<Object> a = new ArrayList<>();
        a.add(obj);
        Object newobj = PyRuntime.callFunction(s.defaultFn, a, new LinkedHashMap<Object, Object>());
        enter(cache);
        try {
            encodeObj(s, w, newobj, level, cache);
        } catch (PyException e) {
            throw withNote(e, "when serializing " + fullName(obj) + " object");
        } finally {
            cache.depth--;
        }
        if (ident != null) unmark(s, ident);
    }

    private static void unmark(Enc s, Object ident) {
        if (!s.markers.containsKey(ident)) throw new PyException("KeyError", ident);
        s.markers.remove(ident);
    }

    private static Object mark(Enc s, Object obj) {
        Object ident = PyRuntime.id(obj);
        if (s.markers.containsKey(ident)) throw new PyException("ValueError", "Circular reference detected");
        s.markers.put(ident, obj);
        return ident;
    }

    private static List<Object> sequenceItems(Object obj, Object raw) {
        if (obj == raw) {
            if (raw instanceof PyTuple t) return t.items;
            @SuppressWarnings("unchecked") List<Object> l = (List<Object>) raw;
            return l;
        }
        return snapshot(obj);
    }

    /** {@code list(obj)}: the items through the object's own {@code __iter__}. */
    private static List<Object> snapshot(Object obj) {
        ArrayList<Object> copy = new ArrayList<>();
        for (Object item : PyRuntime.iterable(obj)) copy.add(item);
        return copy;
    }

    private static void encodeList(Enc s, Out w, Object obj, Object raw, int level, Cache cache) {
        List<Object> items = sequenceItems(obj, raw);
        if (items.isEmpty()) { w.append("[]"); return; }
        Object ident = s.markers != null ? mark(s, obj) : null;
        w.append('[');
        String sep = s.itemSep;
        if (s.indent != null) {
            level++;
            sep = itemSeparator(s, level, cache);
            newlineIndent(w, level, cache);
        }
        for (int i = 0; i < items.size(); i++) {
            Object item = items.get(i);
            if (i > 0) w.append(sep);
            try {
                encodeObj(s, w, item, level, cache);
            } catch (PyException e) {
                throw withNote(e, "when serializing " + fullName(obj) + " item " + i);
            }
        }
        if (ident != null) unmark(s, ident);
        if (s.indent != null) {
            level--;
            newlineIndent(w, level, cache);
        }
        w.append(']');
    }

    /** {@code PyMapping_Items} of a dict that is not exactly a dict: the result of its {@code items()} as a list. */
    @SuppressWarnings("unchecked")
    private static List<Object> mappingItems(Object dct) {
        Object r = PyRuntime.callFunction(PyRuntime.getattr(dct, "items"), new ArrayList<Object>(), new LinkedHashMap<Object, Object>());
        try {
            PyRuntime.iter(r);
        } catch (PyException e) {
            if (!e.typeName.equals("TypeError")) throw e;
            String t = PyRuntime.typeName(dct);
            throw new PyException("TypeError", LangVersion.atLeast(3, 15) ? t + ".items() must return an iterable, not " + PyRuntime.typeName(r)
                : t + ".items() returned a non-iterable (type " + PyRuntime.typeName(r) + ")");
        }
        return snapshot(r);
    }

    private static void encodeDict(Enc s, Out w, Object dct, Object raw, int level, Cache cache) {
        Map<?, ?> map = (Map<?, ?>) raw;
        if (map.isEmpty()) { w.append("{}"); return; }
        Object ident = s.markers != null ? mark(s, dct) : null;
        w.append('{');
        String sep = s.itemSep;
        if (s.indent != null) {
            level++;
            sep = itemSeparator(s, level, cache);
        }
        boolean[] first = {true};
        if (s.sortKeys || !(dct instanceof PyDict)) encodeItems(s, w, dct, level, cache, sep, first);
        else encodeEntries(s, w, dct, (PyDict) dct, level, cache, sep, first);
        if (ident != null) unmark(s, ident);
        if (s.indent != null && !first[0]) {
            level--;
            newlineIndent(w, level, cache);
        }
        w.append('}');
    }

    @SuppressWarnings("unchecked")
    private static void encodeItems(Enc s, Out w, Object dct, int level, Cache cache, String sep, boolean[] first) {
        List<Object> items = dct instanceof PyDict d ? new ArrayList<Object>(pairs(d)) : mappingItems(dct);
        if (s.sortKeys) items = (List<Object>) PyRuntime.sorted(items);
        for (int i = 0; i < items.size(); i++) {
            Object item = NativeSubclass.unwrap(items.get(i));
            if (!(item instanceof PyTuple t) || t.items.size() != 2) throw new PyException("ValueError", "items must return 2-tuples");
            encodeKeyValue(s, w, first, dct, t.items.get(0), t.items.get(1), level, cache, sep);
        }
    }

    private static List<PyTuple> pairs(PyDict d) {
        ArrayList<PyTuple> out = new ArrayList<>();
        for (Map.Entry<Object, Object> e : d.entrySet()) {
            PyTuple t = new PyTuple();
            t.items.add(e.getKey());
            t.items.add(e.getValue());
            out.add(t);
        }
        return out;
    }

    private static void encodeEntries(Enc s, Out w, Object dct, PyDict d, int level, Cache cache, String sep, boolean[] first) {
        // CPython walks the live dict with PyDict_Next, holding its own references to the key and the value: an entry added
        // while encoding is visited, a deleted one is not, and a value replaced before its turn is the new value.
        Object[] kv = new Object[2];
        int pos = 0;
        while ((pos = d.nextEntry(pos, kv)) >= 0) encodeKeyValue(s, w, first, dct, kv[0], kv[1], level, cache, sep);
    }

    private static void encodeKeyValue(Enc s, Out w, boolean[] first, Object dct, Object key, Object value, int level,
                                       Cache cache, String sep) {
        Object kraw = key == null ? null : NativeSubclass.unwrap(key);
        String keyStr;
        Object keyObj = key;
        if (kraw instanceof String str) keyStr = str;
        else if (kraw instanceof Double d) { keyStr = encodeFloat(s, key, d); keyObj = keyStr; }
        else if (key == null) { keyStr = "null"; keyObj = keyStr; }
        else if (key instanceof Boolean b) { keyStr = b ? "true" : "false"; keyObj = keyStr; }
        else if (kraw instanceof Long || kraw instanceof BigInteger) { keyStr = PyRuntime.pyRepr(kraw); keyObj = keyStr; }
        else if (s.skipKeys) return;
        else throw new PyException("TypeError", "keys must be str, int, float, bool or None, not " + PyRuntime.typeName(key));
        if (first[0]) {
            first[0] = false;
            if (s.indent != null) newlineIndent(w, level, cache);
        } else {
            w.append(sep);
        }
        writeString(s, w, keyObj, keyStr);
        w.append(s.keySep);
        try {
            encodeObj(s, w, value, level, cache);
        } catch (PyException e) {
            throw withNote(e, "when serializing " + fullName(dct) + " item " + PyRuntime.pyRepr(key));
        }
    }
}
