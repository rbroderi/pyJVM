// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.ArrayList;
import java.util.LinkedHashMap;

/**
 * A strict RFC 8259 JSON reader for extension descriptors (R1-02). Objects become {@code LinkedHashMap<String,Object>}, arrays
 * {@code ArrayList<Object>}, numbers {@code Long} (an integer that fits {@code long}) or {@code Double} (any number with a
 * fraction or an exponent), and {@code true}, {@code false}, {@code null} their Java values. What it refuses, with the
 * offset: a duplicate key in an object, text after the value, nesting deeper than {@value #MAX_DEPTH}, an integer outside
 * {@code long}, a number that does not fit {@code double}, a control character in a string, a bad escape, a leading
 * zero, a byte order mark, and every extension of the grammar ({@code NaN}, comments, trailing commas, single quotes).
 */
final class ExtJson {
    private ExtJson() {}

    /** The deepest nesting of arrays and objects accepted (the top-level value is depth 0 when it is a scalar). */
    static final int MAX_DEPTH = 64;

    /** A syntax error; {@link #offset} counts UTF-16 units from the start of the text. */
    static final class Bad extends RuntimeException {
        final int offset;
        final String what;
        Bad(int offset, String what) {
            super(what + " at offset " + offset);
            this.offset = offset;
            this.what = what;
        }
    }

    static Object parse(String text) {
        Reader r = new Reader(text);
        r.skipSpace();
        Object value = r.value(0);
        r.skipSpace();
        if (r.pos != text.length()) throw new Bad(r.pos, "unexpected text after the JSON value");
        return value;
    }

    private static final class Reader {
        final String s;
        int pos;

        Reader(String s) { this.s = s; }

        void skipSpace() {
            while (pos < s.length()) {
                char c = s.charAt(pos);
                if (c != ' ' && c != '\t' && c != '\n' && c != '\r') break;
                pos++;
            }
        }

        Bad bad(String what) { return new Bad(pos, what); }

        Object value(int depth) {
            if (pos >= s.length()) throw bad("expected a JSON value, found end of text");
            char c = s.charAt(pos);
            switch (c) {
                case '{': return object(depth + 1);
                case '[': return array(depth + 1);
                case '"': return string();
                case 't': return literal("true", Boolean.TRUE);
                case 'f': return literal("false", Boolean.FALSE);
                case 'n': return literal("null", null);
                default:
                    if (c == '-' || (c >= '0' && c <= '9')) return number();
                    throw bad("expected a JSON value, found " + describe(c));
            }
        }

        static String describe(char c) {
            if (c < 0x20 || c >= 0x7f) return String.format("U+%04X", (int) c);
            return "'" + c + "'";
        }

        Object literal(String word, Object value) {
            if (!s.startsWith(word, pos)) throw bad("invalid literal, expected '" + word + "'");
            pos += word.length();
            return value;
        }

        Object object(int depth) {
            if (depth > MAX_DEPTH) throw bad("nesting deeper than " + MAX_DEPTH);
            pos++;
            LinkedHashMap<String, Object> map = new LinkedHashMap<>();
            skipSpace();
            if (pos < s.length() && s.charAt(pos) == '}') { pos++; return map; }
            while (true) {
                skipSpace();
                if (pos >= s.length() || s.charAt(pos) != '"') throw bad("expected a string key in the object");
                int keyAt = pos;
                String key = string();
                if (map.containsKey(key)) throw new Bad(keyAt, "duplicate key \"" + key + "\"");
                skipSpace();
                if (pos >= s.length() || s.charAt(pos) != ':') throw bad("expected ':' after the key");
                pos++;
                skipSpace();
                map.put(key, value(depth));
                skipSpace();
                if (pos >= s.length()) throw bad("expected ',' or '}' in the object, found end of text");
                char c = s.charAt(pos);
                if (c == ',') { pos++; continue; }
                if (c == '}') { pos++; return map; }
                throw bad("expected ',' or '}' in the object, found " + describe(c));
            }
        }

        Object array(int depth) {
            if (depth > MAX_DEPTH) throw bad("nesting deeper than " + MAX_DEPTH);
            pos++;
            ArrayList<Object> list = new ArrayList<>();
            skipSpace();
            if (pos < s.length() && s.charAt(pos) == ']') { pos++; return list; }
            while (true) {
                skipSpace();
                list.add(value(depth));
                skipSpace();
                if (pos >= s.length()) throw bad("expected ',' or ']' in the array, found end of text");
                char c = s.charAt(pos);
                if (c == ',') { pos++; continue; }
                if (c == ']') { pos++; return list; }
                throw bad("expected ',' or ']' in the array, found " + describe(c));
            }
        }

        String string() {
            pos++;
            StringBuilder out = new StringBuilder();
            while (true) {
                if (pos >= s.length()) throw bad("unterminated string");
                char c = s.charAt(pos);
                if (c == '"') { pos++; return out.toString(); }
                if (c < 0x20) throw bad("control character " + describe(c) + " in a string");
                if (c != '\\') { out.append(c); pos++; continue; }
                pos++;
                if (pos >= s.length()) throw bad("unterminated string");
                char e = s.charAt(pos);
                switch (e) {
                    case '"': out.append('"'); break;
                    case '\\': out.append('\\'); break;
                    case '/': out.append('/'); break;
                    case 'b': out.append('\b'); break;
                    case 'f': out.append('\f'); break;
                    case 'n': out.append('\n'); break;
                    case 'r': out.append('\r'); break;
                    case 't': out.append('\t'); break;
                    case 'u': {
                        int v = 0;
                        for (int i = 1; i <= 4; i++) {
                            int d = pos + i < s.length() ? Character.digit(s.charAt(pos + i), 16) : -1;
                            if (d < 0 || s.charAt(pos + i) > 'f') throw new Bad(Math.min(pos + i, s.length()), "invalid \\u escape");
                            v = v * 16 + d;
                        }
                        out.append((char) v);
                        pos += 4;
                        break;
                    }
                    default: throw bad("invalid escape " + describe(e));
                }
                pos++;
            }
        }

        Object number() {
            int start = pos;
            if (s.charAt(pos) == '-') pos++;
            if (pos >= s.length()) throw bad("expected a digit");
            char c = s.charAt(pos);
            if (c == '0') {
                pos++;
                if (pos < s.length() && s.charAt(pos) >= '0' && s.charAt(pos) <= '9') throw bad("leading zero in a number");
            } else if (c >= '1' && c <= '9') {
                while (pos < s.length() && s.charAt(pos) >= '0' && s.charAt(pos) <= '9') pos++;
            } else {
                throw bad("expected a digit");
            }
            boolean real = false;
            if (pos < s.length() && s.charAt(pos) == '.') {
                real = true;
                pos++;
                digits("a digit after '.'");
            }
            if (pos < s.length() && (s.charAt(pos) == 'e' || s.charAt(pos) == 'E')) {
                real = true;
                pos++;
                if (pos < s.length() && (s.charAt(pos) == '+' || s.charAt(pos) == '-')) pos++;
                digits("a digit in the exponent");
            }
            String text = s.substring(start, pos);
            if (!real) {
                try {
                    return Long.parseLong(text);
                } catch (NumberFormatException e) {
                    throw new Bad(start, "integer " + text + " is outside the range of a 64-bit integer");
                }
            }
            double d = Double.parseDouble(text);
            if (Double.isInfinite(d)) throw new Bad(start, "number " + text + " is outside the range of a double");
            return d;
        }

        void digits(String what) {
            int from = pos;
            while (pos < s.length() && s.charAt(pos) >= '0' && s.charAt(pos) <= '9') pos++;
            if (pos == from) throw bad("expected " + what);
        }
    }
}
