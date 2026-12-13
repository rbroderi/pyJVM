// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigInteger;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * The signature string of an extension function (design D4, R1-02), and the binding of a Python call to it (D7).
 *
 * <p>{@code "(" items ")" "->" ret ["!"]}: an item is {@code /}, {@code *} or {@code name ":" type ["=" default]}. The
 * parser is the Java twin of {@code pyjvm315/ext/descriptor.py: parse_signature}; both refuse the same strings with the
 * same offset and the same text. {@link #bind} gives a call the wording CPython has for a Python function with the same
 * parameters, so such a {@code def} is the oracle on every lane.
 */
final class ExtSignature {
    /** The scalar kinds of the signature language. */
    enum Scalar {
        I8("i8", 1, true), I16("i16", 2, true), I32("i32", 4, true), I64("i64", 8, true), ISIZE("isize", 8, true),
        U8("u8", 1, false), U16("u16", 2, false), U32("u32", 4, false), U64("u64", 8, false), USIZE("usize", 8, false),
        F32("f32", 4, true), F64("f64", 8, true),
        BOOL("bool", 0, false), STR("str", 0, false), BYTES("bytes", 0, false), OBJ("obj", 0, false);

        final String text;
        /** Width in bytes of a number; 0 for bool, str, bytes and obj. */
        final int width;
        final boolean signed;

        Scalar(String text, int width, boolean signed) { this.text = text; this.width = width; this.signed = signed; }

        boolean isInt() { return width != 0 && ordinal() <= USIZE.ordinal(); }
        boolean isFloat() { return this == F32 || this == F64; }
        boolean isNumber() { return isInt() || isFloat(); }

        static Scalar of(String text) {
            for (Scalar s : values()) if (s.text.equals(text)) return s;
            return null;
        }
    }

    /** A type: a scalar, {@code vec<T>} of a number, or {@code opt<...>} of either. */
    record Type(Scalar scalar, boolean vec, boolean opt) {
        String text() {
            String base = vec ? "vec<" + scalar.text + ">" : scalar.text;
            return opt ? "opt<" + base + ">" : base;
        }
    }

    /** One parameter; {@code dflt} is the default as a Python value (None is null) when {@code hasDefault}. */
    record Param(String name, Type type, boolean positionalOnly, boolean keywordOnly, boolean hasDefault, Object dflt) {}

    /** A malformed signature: {@code offset} is the index of the first bad character (the text length when it ends early). */
    static final class Bad extends RuntimeException {
        final int offset;
        final String what;
        Bad(int offset, String what) {
            super(what + " at offset " + offset);
            this.offset = offset;
            this.what = what;
        }
    }

    final String fname;
    final String text;
    final Param[] params;
    /** The result type; null for {@code unit}. */
    final Type ret;
    /** The signature ends in {@code !}: the function can raise. */
    final boolean raises;
    /** Parameters that can be given by position (positional-only and ordinary); they come first. */
    final int positional;
    final int positionalOnly;
    /** How many of the positional parameters have a default (they are the last ones). */
    final int positionalDefaults;
    private final String[] keywordNames;

    private ExtSignature(String fname, String text, Param[] params, Type ret, boolean raises) {
        this.fname = fname; this.text = text; this.params = params; this.ret = ret; this.raises = raises;
        int pos = 0, only = 0, defaults = 0;
        for (Param p : params) {
            if (!p.keywordOnly) { pos++; if (p.hasDefault) defaults++; }
            if (p.positionalOnly) only++;
        }
        this.positional = pos; this.positionalOnly = only; this.positionalDefaults = defaults;
        this.keywordNames = new String[params.length - only];
        for (int i = only; i < params.length; i++) keywordNames[i - only] = params[i].name;
    }

    // ---- parsing ---------------------------------------------------------------------------------------------------

    static ExtSignature parse(String fname, String text) {
        return new Parser(fname, text).run();
    }

    private static final class Parser {
        final String fname, s;
        int pos;

        Parser(String fname, String s) { this.fname = fname; this.s = s; }

        /** {@code at} is a UTF-16 index here; the reported offset counts code points, as the Python twin's does. */
        Bad bad(int at, String what) { return new Bad(s.codePointCount(0, Math.min(at, s.length())) + Math.max(0, at - s.length()), what); }

        /** A code point as the twin spells it: {@code 'x'} for printable ASCII, else {@code U+XXXX} (at least four digits). */
        static String describe(int c) {
            if (c < 0x20 || c >= 0x7f) return String.format("U+%04X", c);
            return "'" + (char) c + "'";
        }

        Bad expected(String what) {
            if (pos >= s.length()) return bad(pos, "expected " + what + ", found end of text");
            return bad(pos, "expected " + what + ", found " + describe(s.codePointAt(pos)));
        }

        static boolean identStart(char c) { return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c == '_'; }
        static boolean identPart(char c) { return identStart(c) || (c >= '0' && c <= '9'); }

        String ident() {
            int from = pos;
            if (pos < s.length() && identStart(s.charAt(pos))) {
                pos++;
                while (pos < s.length() && identPart(s.charAt(pos))) pos++;
            }
            return s.substring(from, pos);
        }

        boolean at(char c) { return pos < s.length() && s.charAt(pos) == c; }

        ExtSignature run() {
            if (!at('(')) throw expected("'('");
            pos++;
            List<Param> params = new ArrayList<>();
            boolean slash = false, star = false, defaultSeen = false;
            if (at(')')) {
                pos++;
            } else {
                while (true) {
                    int itemAt = pos;
                    if (at('/')) {
                        if (slash) throw bad(itemAt, "'/' may appear only once");
                        if (star) throw bad(itemAt, "'/' may not follow '*'");
                        if (params.isEmpty()) throw bad(itemAt, "'/' needs a parameter before it");
                        slash = true;
                        pos++;
                        for (int i = 0; i < params.size(); i++) {
                            Param p = params.get(i);
                            params.set(i, new Param(p.name, p.type, true, false, p.hasDefault, p.dflt));
                        }
                    } else if (at('*')) {
                        if (star) throw bad(itemAt, "'*' may appear only once");
                        star = true;
                        pos++;
                        if (!at(',')) throw expected("',' after '*' and then a keyword-only parameter");
                        // the keyword-only parameter must follow
                        pos++;
                        if (!(pos < s.length() && identStart(s.charAt(pos)))) throw expected("a keyword-only parameter name after '*'");
                        continue;
                    } else {
                        if (!(pos < s.length() && identStart(s.charAt(pos)))) throw expected("a parameter name, '/' or '*'");
                        String name = ident();
                        for (Param p : params) if (p.name.equals(name)) throw bad(itemAt, "duplicate parameter name '" + name + "'");
                        if (!at(':')) throw expected("':' after the parameter name");
                        pos++;
                        Type type = type();
                        boolean hasDefault = false;
                        Object dflt = null;
                        if (at('=')) {
                            pos++;
                            int dAt = pos;
                            dflt = literal(type, dAt);
                            hasDefault = true;
                        }
                        if (!star) {
                            if (hasDefault) defaultSeen = true;
                            else if (defaultSeen) throw bad(itemAt, "parameter '" + name + "' without a default follows a parameter with a default");
                        }
                        params.add(new Param(name, type, false, star, hasDefault, dflt));
                    }
                    if (at(',')) { pos++; continue; }
                    if (at(')')) { pos++; break; }
                    throw expected("',' or ')'");
                }
            }
            if (!(s.startsWith("->", pos))) throw expected("'->'");
            pos += 2;
            Type ret;
            if (s.startsWith("unit", pos) && !(pos + 4 < s.length() && identPart(s.charAt(pos + 4)))) {
                pos += 4;
                ret = null;
            } else {
                ret = type();
            }
            boolean raises = false;
            if (at('!')) { raises = true; pos++; }
            if (pos != s.length()) throw bad(pos, "unexpected text after the signature, found " + describe(s.codePointAt(pos)));
            return new ExtSignature(fname, s, params.toArray(new Param[0]), ret, raises);
        }

        /** A type: a scalar, {@code vec<number>}, or {@code opt<...>} of a scalar other than {@code obj} or of a vec. */
        Type type() {
            int at = pos;
            String word = ident();
            if (word.isEmpty()) throw expected("a type");
            if (word.equals("vec")) return vecRest();
            if (word.equals("opt")) {
                if (!at('<')) throw expected("'<' after 'opt'");
                pos++;
                int innerAt = pos;
                Type inner;
                String w = ident();
                pos = innerAt;
                if (w.equals("opt")) throw bad(innerAt, "opt<opt<...>> is not allowed");
                if (w.equals("vec")) {
                    ident();
                    inner = vecRest();
                } else {
                    Scalar sc = scalarWord(innerAt);
                    if (sc == Scalar.OBJ) throw bad(innerAt, "opt<obj> is not allowed");
                    inner = new Type(sc, false, false);
                }
                if (!at('>')) throw expected("'>'");
                pos++;
                return new Type(inner.scalar, inner.vec, true);
            }
            return new Type(scalarWord(at), false, false);
        }

        /** After the word {@code vec}: {@code <T>} for an integer or float {@code T} other than {@code u8}. */
        Type vecRest() {
            if (!at('<')) throw expected("'<' after 'vec'");
            pos++;
            int innerAt = pos;
            Scalar inner = scalarWord(innerAt);
            if (!inner.isNumber()) throw bad(innerAt, "vec<" + inner.text + "> is not allowed: vec takes an integer or float type");
            if (inner == Scalar.U8) throw bad(innerAt, "vec<u8> is not allowed: use bytes");
            if (!at('>')) throw expected("'>'");
            pos++;
            return new Type(inner, true, false);
        }

        Scalar scalarWord(int at) {
            pos = at;
            String w = ident();
            if (w.isEmpty()) throw expected("a type");
            Scalar sc = Scalar.of(w);
            if (sc == null) throw bad(at, "unknown type '" + w + "'");
            return sc;
        }

        /** A default: None, True, False, a decimal integer, a float in repr form, or a JSON string. */
        Object literal(Type type, int at) {
            if (pos >= s.length()) throw expected("a default value");
            char c = s.charAt(pos);
            if (c == '"') return stringLiteral(type, at);
            int from = pos;
            while (pos < s.length() && s.charAt(pos) != ',' && s.charAt(pos) != ')') pos++;
            String word = s.substring(from, pos);
            switch (word) {
                case "None":
                    if (!type.opt) throw bad(at, "default None needs an opt<...> parameter");
                    return null;
                case "True": case "False":
                    if (type.vec || type.scalar != Scalar.BOOL) throw bad(at, "default " + word + " does not fit type " + type.text());
                    return word.equals("True");
                default:
            }
            if (isInteger(word)) {
                if (type.vec || !type.scalar.isInt()) throw bad(at, "default " + word + " does not fit type " + type.text());
                BigInteger v = new BigInteger(word);
                if (v.compareTo(min(type.scalar)) < 0 || v.compareTo(max(type.scalar)) > 0)
                    throw bad(at, "default " + word + " is outside the range of " + type.scalar.text);
                return v.bitLength() < 64 ? (Object) v.longValue() : v;
            }
            if (isFloat(word)) {
                if (type.vec || !type.scalar.isFloat()) throw bad(at, "default " + word + " does not fit type " + type.text());
                switch (word) {
                    case "inf": return Double.POSITIVE_INFINITY;
                    case "-inf": return Double.NEGATIVE_INFINITY;
                    case "nan": return Double.NaN;
                    default:
                }
                double d = Double.parseDouble(word);
                if (Double.isInfinite(d)) throw bad(at, "default " + word + " is outside the range of a double");
                return d;
            }
            if (word.isEmpty()) throw expected("a default value");
            throw bad(at, "bad default value '" + word + "'");
        }

        Object stringLiteral(Type type, int at) {
            int from = pos;
            pos++;
            while (true) {
                if (pos >= s.length()) throw bad(pos, "unterminated string default");
                int c = s.codePointAt(pos);
                if (c == '"') { pos++; break; }
                if (c < 0x20 || c >= 0x7f) throw bad(pos, "character " + describe(c) + " in a string default; use a \\u escape");
                if (c != '\\') { pos++; continue; }
                pos++;
                if (pos >= s.length()) throw bad(pos, "unterminated string default");
                int e = s.codePointAt(pos);
                if (e == 'u') {
                    for (int i = 1; i <= 4; i++) {
                        char h = pos + i < s.length() ? s.charAt(pos + i) : 0;
                        boolean hex = (h >= '0' && h <= '9') || (h >= 'a' && h <= 'f') || (h >= 'A' && h <= 'F');
                        if (!hex) throw bad(Math.min(pos + i, s.length()), "invalid \\u escape in a string default");
                    }
                    pos += 5;
                } else if ("\"\\/bfnrt".indexOf(e) >= 0) {
                    pos++;
                } else {
                    throw bad(pos, "invalid escape " + describe(e) + " in a string default");
                }
            }
            if (type.vec || type.scalar != Scalar.STR) throw bad(at, "a string default does not fit type " + type.text());
            return (String) ExtJson.parse(s.substring(from, pos));
        }

        static boolean isInteger(String w) {
            int i = w.startsWith("-") ? 1 : 0;
            if (i >= w.length()) return false;
            if (w.charAt(i) == '0') return w.length() == i + 1 && i == 0;
            for (int k = i; k < w.length(); k++) if (w.charAt(k) < '0' || w.charAt(k) > '9') return false;
            return true;
        }

        static boolean isFloat(String w) {
            if (w.equals("inf") || w.equals("-inf") || w.equals("nan")) return true;
            int i = 0, n = w.length();
            if (i < n && w.charAt(i) == '-') i++;
            int d0 = i;
            while (i < n && w.charAt(i) >= '0' && w.charAt(i) <= '9') i++;
            if (i == d0) return false;
            boolean frac = false;
            if (i < n && w.charAt(i) == '.') {
                frac = true;
                i++;
                int f0 = i;
                while (i < n && w.charAt(i) >= '0' && w.charAt(i) <= '9') i++;
                if (i == f0) return false;
            }
            boolean exp = false;
            if (i < n && (w.charAt(i) == 'e' || w.charAt(i) == 'E')) {
                exp = true;
                i++;
                if (i < n && (w.charAt(i) == '+' || w.charAt(i) == '-')) i++;
                int e0 = i;
                while (i < n && w.charAt(i) >= '0' && w.charAt(i) <= '9') i++;
                if (i == e0) return false;
            }
            return i == n && (frac || exp);
        }

        static BigInteger min(Scalar sc) {
            return sc.signed ? BigInteger.ONE.shiftLeft(sc.width * 8 - 1).negate() : BigInteger.ZERO;
        }

        static BigInteger max(Scalar sc) {
            return sc.signed ? BigInteger.ONE.shiftLeft(sc.width * 8 - 1).subtract(BigInteger.ONE)
                : BigInteger.ONE.shiftLeft(sc.width * 8).subtract(BigInteger.ONE);
        }
    }

    // ---- binding ---------------------------------------------------------------------------------------------------

    private static PyException typeError(String message) { return new PyException("TypeError", message); }

    /**
     * Binds a call to the parameters, in signature order: positional arguments, then keywords, defaults filled in. The
     * checks and their order are CPython's for a Python function {@code def f(...)} with these parameters (the keyword
     * loop, then too many positional arguments, then missing positional, then missing keyword-only ones), with the same
     * texts. Nothing is converted here (D7: binding first, then conversion left to right).
     */
    Object[] bind(List<Object> args, Map<Object, Object> kwargs) {
        int n = params.length, given = args.size();
        Object[] slots = new Object[n];
        boolean[] set = new boolean[n];
        int copy = Math.min(given, positional);
        for (int i = 0; i < copy; i++) { slots[i] = args.get(i); set[i] = true; }
        if (kwargs != null && !kwargs.isEmpty()) bindKeywords(kwargs, slots, set);
        if (given > positional) throw tooMany(given, set);
        if (given < positional) {
            int firstDefault = positional - positionalDefaults, missing = 0;
            for (int i = given; i < firstDefault; i++) if (!set[i]) missing++;
            if (missing > 0) throw missing("positional", 0, firstDefault, set, missing);
        }
        for (int i = 0; i < positional; i++) if (!set[i]) { slots[i] = params[i].dflt; set[i] = true; }
        int missingKw = 0;
        for (int i = positional; i < n; i++) {
            if (set[i]) continue;
            if (params[i].hasDefault) { slots[i] = params[i].dflt; set[i] = true; } else missingKw++;
        }
        if (missingKw > 0) throw missing("keyword-only", positional, n, set, missingKw);
        return slots;
    }

    private void bindKeywords(Map<Object, Object> kwargs, Object[] slots, boolean[] set) {
        for (Map.Entry<Object, Object> e : kwargs.entrySet()) {
            if (!(e.getKey() instanceof String key)) throw typeError("keywords must be strings");
            int j = -1;
            for (int i = positionalOnly; i < params.length; i++) if (params[i].name.equals(key)) { j = i; break; }
            if (j < 0) throw unexpectedKeyword(key, kwargs);
            if (set[j]) throw typeError(fname + "() got multiple values for argument '" + key + "'");
            slots[j] = e.getValue();
            set[j] = true;
        }
    }

    private PyException unexpectedKeyword(String key, Map<Object, Object> kwargs) {
        if (positionalOnly > 0) {
            List<String> names = new ArrayList<>();
            for (int i = 0; i < positionalOnly; i++) if (kwargs.containsKey(params[i].name)) names.add(params[i].name);
            if (!names.isEmpty()) {
                return typeError(fname + "() got some positional-only arguments passed as keyword arguments: '" + String.join(", ", names) + "'");
            }
        }
        String suggestion = keywordNames.length == 0 ? null : Sqlite3Args.suggestion(keywordNames, key);
        return typeError(fname + "() got an unexpected keyword argument '" + key + "'" + (suggestion == null ? "" : ". Did you mean '" + suggestion + "'?"));
    }

    private PyException tooMany(int given, boolean[] set) {
        int kwonlyGiven = 0;
        for (int i = positional; i < params.length; i++) if (set[i]) kwonlyGiven++;
        String sig;
        boolean plural;
        if (positionalDefaults > 0) {
            sig = "from " + (positional - positionalDefaults) + " to " + positional;
            plural = true;
        } else {
            sig = Integer.toString(positional);
            plural = positional != 1;
        }
        String kwonlySig = kwonlyGiven == 0 ? "" : " positional argument" + (given != 1 ? "s" : "") + " (and " + kwonlyGiven + " keyword-only argument"
            + (kwonlyGiven != 1 ? "s" : "") + ")";
        return typeError(fname + "() takes " + sig + " positional argument" + (plural ? "s" : "") + " but " + given + kwonlySig
            + (given == 1 && kwonlyGiven == 0 ? " was" : " were") + " given");
    }

    private PyException missing(String kind, int from, int to, boolean[] set, int count) {
        List<String> names = new ArrayList<>();
        for (int i = from; i < to; i++) if (!set[i]) names.add("'" + params[i].name + "'");
        String list = names.size() == 1 ? names.get(0)
            : names.size() == 2 ? names.get(0) + " and " + names.get(1)
            : String.join(", ", names.subList(0, names.size() - 1)) + ", and " + names.get(names.size() - 1);
        return typeError(fname + "() missing " + count + " required " + kind + " argument" + (count == 1 ? "" : "s") + ": " + list);
    }
}
