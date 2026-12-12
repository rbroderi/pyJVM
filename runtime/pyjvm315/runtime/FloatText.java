// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/** Q1b T7: {@code float(bytes-like)} as CPython's {@code PyFloat_FromString} reads a buffer (the text of a float, underscores between digits allowed). */
final class FloatText {
    private FloatText() {}

    /** The buffer's bytes when {@code value} exports one (bytes, bytearray, memoryview, array, an instance with {@code __buffer__}); null otherwise. */
    static byte[] bufferBytes(Object value) {
        if (value instanceof PyMemoryView mv) {
            if (mv.released() || !mv.contiguous()) throw notNumber("memoryview");
            return mv.toByteArray();
        }
        if (value instanceof PyByteSequence seq) return seq.toByteArray();
        if (!(value instanceof PyInstance)) return null;
        if (BufferProtocol.exports(value)) return BufferProtocol.copy(value, BufferProtocol.SIMPLE, true);
        Object raw = NativeSubclass.unwrap(value);
        if (raw instanceof PyMemoryView mv) {
            if (mv.released() || !mv.contiguous()) throw notNumber("memoryview");
            return mv.toByteArray();
        }
        if (raw instanceof PyByteSequence seq) return seq.toByteArray();
        ArrayData arr = ArrayModule.asArray(raw);
        return arr != null ? arr.toByteArray() : null;
    }

    private static PyException notNumber(String type) {
        return new PyException("TypeError", "float() argument must be a string or a real number, not '" + type + "'");
    }

    private static boolean space(int c) { return c == ' ' || (c >= 9 && c <= 13); }

    /** {@code float(value)} for a buffer's bytes {@code raw}; {@code value} is only repr'd in the error. */
    static Object parse(byte[] raw, Object value) {
        int a = 0, b = raw.length;
        while (a < b && space(raw[a] & 0xff)) a++;
        while (b > a && space(raw[b - 1] & 0xff)) b--;
        StringBuilder t = new StringBuilder();
        int prev = 0;
        boolean ok = a < b;
        for (int i = a; i < b && ok; i++) {
            int c = raw[i] & 0xff;
            if (c == '_') {
                if (!(prev >= '0' && prev <= '9')) ok = false;   // underscores only after digits
            } else {
                if (prev == '_' && !(c >= '0' && c <= '9')) ok = false;   // and only before digits
                t.append((char) c);
            }
            prev = c;
        }
        if (prev == '_') ok = false;
        if (ok) {
            String s = t.toString();
            String low = s.toLowerCase(java.util.Locale.ROOT);
            String unsigned = low.startsWith("+") || low.startsWith("-") ? low.substring(1) : low;
            boolean neg = low.startsWith("-");
            if (unsigned.equals("inf") || unsigned.equals("infinity")) return neg ? Double.NEGATIVE_INFINITY : Double.POSITIVE_INFINITY;
            if (unsigned.equals("nan")) return Double.NaN;
            if (s.matches("[+-]?([0-9]+\\.?[0-9]*|\\.[0-9]+)([eE][+-]?[0-9]+)?")) return Double.valueOf(s);
        }
        throw new PyException("ValueError", "could not convert string to float: " + PyRuntime.pyRepr(value));
    }
}
