// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigInteger;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import pyjvm315.runtime.ExtSignature.Scalar;

/**
 * Conversions between Python objects and the values an extension function takes and returns (design D7, R1-02): one static
 * method per row of the table in each direction.
 *
 * <p>Integers go through {@code __index__} (never {@code __int__} or a float's truncation); a {@code bool} is an
 * {@code int}. An unsigned type is carried as the signed Java type of the same width holding the bit pattern
 * ({@code toU64} of {@code 2**64 - 1} is {@code -1L}); {@code fromU64} undoes that. A {@code vec<T>} is the Java array of the
 * element's width ({@code byte[]}, {@code short[]}, {@code int[]}, {@code long[]}, {@code float[]}, {@code double[]}).
 * Nothing here returns a default for a failure: every error is the Python exception D7 names.
 */
final class ExtConvert {
    private ExtConvert() {}

    private static PyException typeError(String message) { return new PyException("TypeError", message); }

    // ---- integers --------------------------------------------------------------------------------------------------

    private static final BigInteger[] MIN = new BigInteger[Scalar.values().length], MAX = new BigInteger[Scalar.values().length];

    static {
        for (Scalar t : Scalar.values()) {
            if (!t.isInt()) continue;
            int bits = t.width * 8;
            MIN[t.ordinal()] = t.signed ? BigInteger.ONE.shiftLeft(bits - 1).negate() : BigInteger.ZERO;
            MAX[t.ordinal()] = t.signed ? BigInteger.ONE.shiftLeft(bits - 1).subtract(BigInteger.ONE) : BigInteger.ONE.shiftLeft(bits).subtract(BigInteger.ONE);
        }
    }

    /** The value of an {@code int}-like argument as the low {@code t.width} bytes of a long, range-checked for {@code t}. */
    private static long integer(Object v, Scalar t) {
        BigInteger n;
        if (v instanceof Long l) {
            long x = l;
            if (t.width == 8) {
                if (t.signed || x >= 0) return x;
                throw negative();
            }
            if (x >= MIN[t.ordinal()].longValue() && x <= MAX[t.ordinal()].longValue()) return x;
            if (!t.signed && x < 0) throw negative();
            throw tooLarge(t);
        }
        n = indexOf(v);
        if (!t.signed && n.signum() < 0) throw negative();
        if (n.compareTo(MIN[t.ordinal()]) < 0 || n.compareTo(MAX[t.ordinal()]) > 0) throw tooLarge(t);
        return n.longValue();
    }

    private static PyException negative() { return new PyException("OverflowError", "can't convert negative int to unsigned"); }

    private static PyException tooLarge(Scalar t) { return new PyException("OverflowError", "Python int too large to convert to " + t.text); }

    static byte toI8(Object v) { return (byte) integer(v, Scalar.I8); }
    static short toI16(Object v) { return (short) integer(v, Scalar.I16); }
    static int toI32(Object v) { return (int) integer(v, Scalar.I32); }
    static long toI64(Object v) { return integer(v, Scalar.I64); }
    static long toIsize(Object v) { return integer(v, Scalar.ISIZE); }
    static byte toU8(Object v) { return (byte) integer(v, Scalar.U8); }
    static short toU16(Object v) { return (short) integer(v, Scalar.U16); }
    static int toU32(Object v) { return (int) integer(v, Scalar.U32); }
    static long toU64(Object v) { return integer(v, Scalar.U64); }
    static long toUsize(Object v) { return integer(v, Scalar.USIZE); }

    // ---- floats ----------------------------------------------------------------------------------------------------

    /**
     * CPython's {@code PyFloat_AsDouble}: a float (subclass included, its {@code __float__} is not asked) gives its value;
     * else the type's {@code __float__}, whose result must be a float (a strict subclass is accepted with a
     * DeprecationWarning); an int subclass without {@code __float__} gives its own value; else {@code __index__}
     * (checked as {@link #indexOf} does), then the int-to-double conversion (OverflowError when too large).
     */
    static double toF64(Object v) {
        if (v instanceof Double d) return d;
        if (v instanceof Long l) return (double) l;
        if (v instanceof BigInteger b) return IntFloat.toDouble(b);
        if (v instanceof Boolean b) return b ? 1.0 : 0.0;
        if (v instanceof PyInstance w) {
            if (w.payload instanceof Double d) return d;
            PyMethod m = w.cls.lookupMethod("__float__");
            if (m != null) return dunderFloat(w, m);
            if (PyRuntime.isIntLike(w.payload)) return IntFloat.toDouble(PyRuntime.bigInt(w.payload));
            if (w.cls.lookupMethod("__index__") != null) return IntFloat.toDouble(indexOf(w));
        }
        throw typeError("must be real number, not " + PyRuntime.typeName(v));
    }

    private static final String SUBCLASS_FLOAT = ".  The ability to return an instance of a strict subclass of float is deprecated, and may be removed in a future version of Python.";
    private static final String SUBCLASS_INT = ".  The ability to return an instance of a strict subclass of int is deprecated, and may be removed in a future version of Python.";

    /** Issued natively ({@code WarningsModule.warn}, as ArrayModule does), so no host interpreter is needed; stacklevel 1 is the calling Python frame. */
    private static void deprecation(String message) {
        WarningsModule.warn(List.<Object>of(message, PyRuntime.builtinType("DeprecationWarning"), 1L), new java.util.LinkedHashMap<Object, Object>());
    }

    /** The text CPython gives for a {@code __float__} result of type {@code got}: 3.15 reworded it (measured on all three lanes). */
    private static String floatResultText(Object owner, Object got) {
        if (LangVersion.atLeast(3, 15)) return NativeTypes.fullTypeName(owner) + ".__float__() must return a float, not " + NativeTypes.fullTypeName(got);
        return PyRuntime.typeName(owner) + ".__float__ returned non-float (type " + PyRuntime.typeName(got) + ")";
    }

    private static double dunderFloat(PyInstance w, PyMethod m) {
        Object r = PyRuntime.invoke(w, m, new Object[0]);
        if (r instanceof Double d) return d;
        if (r instanceof PyInstance p && p.payload instanceof Double d) {
            deprecation(floatResultText(w, r) + SUBCLASS_FLOAT);
            return d;
        }
        throw typeError(floatResultText(w, r));
    }

    /**
     * {@code operator.index}: as {@code BuiltinsExtra.rangeIndex}, but a bad {@code __index__} result has CPython's text on
     * this lane ({@code __index__ returned non-int (type str)} up to 3.14, {@code T.__index__() must return an int, not str}
     * on 3.15), and a bool or int-subclass result is accepted with a DeprecationWarning.
     */
    static BigInteger indexOf(Object value) {
        value = NativeSubclass.indexValue(value);
        if (PyRuntime.isIntLike(value)) return PyRuntime.bigInt(value);
        if (value instanceof PyInstance w) {
            PyMethod m = w.cls.lookupMethod("__index__");
            if (m != null) {
                Object r = PyRuntime.invoke(w, m, new Object[0]);
                if (r instanceof Long || r instanceof BigInteger) return PyRuntime.bigInt(r);
                boolean sub = r instanceof Boolean || r instanceof PyInstance p && PyRuntime.isIntLike(p.payload);
                String text = LangVersion.atLeast(3, 15)
                    ? NativeTypes.fullTypeName(w) + ".__index__() must return an int, not " + NativeTypes.fullTypeName(r)
                    : "__index__ returned non-int (type " + PyRuntime.typeName(r) + ")";
                if (!sub) throw typeError(text);
                deprecation(text + SUBCLASS_INT);
                return PyRuntime.bigInt(r);
            }
        }
        throw typeError("'" + PyRuntime.typeName(value) + "' object cannot be interpreted as an integer");
    }

    /** As {@link #toF64}, then narrowed the way Java's {@code (float)} does (no error for a value too large). */
    static float toF32(Object v) { return (float) toF64(v); }

    // ---- bool, str, bytes ------------------------------------------------------------------------------------------

    static boolean toBool(Object v, String fname, String pname) {
        if (v instanceof Boolean b) return b;
        throw typeError(fname + "() argument '" + pname + "' must be bool, not " + PyRuntime.typeName(v));
    }

    /** A {@code str} (or subclass) as UTF-8; a lone surrogate is the {@code UnicodeEncodeError} of {@code s.encode('utf-8')}. */
    static byte[] toUtf8(Object v, String fname, String pname) {
        Object u = NativeSubclass.unwrap(v);
        if (u instanceof String s) return CodecsCore.encodeUtf8(s, "strict");
        throw typeError(fname + "() argument '" + pname + "' must be str, not " + PyRuntime.typeName(v));
    }

    /** The bytes of a bytes-like object. The array may be the object's own: read it, do not change it. */
    static byte[] toBytes(Object v) { return IoUtil.bytesLike(v); }

    // ---- vec<T> ----------------------------------------------------------------------------------------------------

    /** Items converted by the scalar rule of {@code elem}; the result is the array of that width (see the class comment). */
    static Object vecOf(Object v, Scalar elem, String fname, String pname) {
        Object u = NativeSubclass.unwrap(v);
        if (u instanceof String || u instanceof PyBytes || u instanceof PyByteArray) {
            throw typeError(fname + "() argument '" + pname + "' must be a sequence of numbers, not " + PyRuntime.typeName(v));
        }
        List<Object> items = new ArrayList<>();
        for (Object item : PyRuntime.iterable(v)) items.add(item);
        int n = items.size();
        Object out = newArray(elem, n);
        for (int i = 0; i < n; i++) {
            try {
                store(out, i, elem, items.get(i));
            } catch (PyException e) {
                throw itemError(e, i);
            }
        }
        return out;
    }

    /**
     * The error of item {@code i}: a TypeError, ValueError or OverflowError (or a subclass of one) becomes the built-in
     * exception of that built-in base, its text prefixed {@code item <i>: }, with the original as {@code __cause__}.
     * Any other exception passes through unchanged.
     */
    private static PyException itemError(PyException e, int i) {
        String base = e.instance instanceof PyInstance p && p.cls.exceptionBase != null ? p.cls.exceptionBase : e.typeName;
        if (!(base.equals("TypeError") || base.equals("ValueError") || base.equals("OverflowError"))) return e;
        Object original = PyRuntime.exceptionInstance(e);
        return new PyException(base, "item " + i + ": " + PyRuntime.pyStr(original), original, null, false);
    }

    private static Object newArray(Scalar elem, int n) {
        if (elem == Scalar.F32) return new float[n];
        if (elem == Scalar.F64) return new double[n];
        switch (elem.width) {
            case 1: return new byte[n];
            case 2: return new short[n];
            case 4: return new int[n];
            default: return new long[n];
        }
    }

    private static void store(Object array, int i, Scalar elem, Object item) {
        if (elem == Scalar.F32) { ((float[]) array)[i] = toF32(item); return; }
        if (elem == Scalar.F64) { ((double[]) array)[i] = toF64(item); return; }
        long x = integer(item, elem);
        switch (elem.width) {
            case 1: ((byte[]) array)[i] = (byte) x; break;
            case 2: ((short[]) array)[i] = (short) x; break;
            case 4: ((int[]) array)[i] = (int) x; break;
            default: ((long[]) array)[i] = x;
        }
    }

    // ---- results ---------------------------------------------------------------------------------------------------

    static Object fromI8(byte v) { return (long) v; }
    static Object fromI16(short v) { return (long) v; }
    static Object fromI32(int v) { return (long) v; }
    static Object fromI64(long v) { return v; }
    static Object fromIsize(long v) { return v; }
    static Object fromU8(byte v) { return (long) (v & 0xFF); }
    static Object fromU16(short v) { return (long) (v & 0xFFFF); }
    static Object fromU32(int v) { return Integer.toUnsignedLong(v); }
    /** {@code u64} above {@code Long.MAX_VALUE} (a negative {@code long} here) becomes a big integer. */
    static Object fromU64(long v) {
        return v >= 0 ? (Object) v : new BigInteger(Long.toUnsignedString(v));
    }
    static Object fromUsize(long v) { return fromU64(v); }
    static Object fromF32(float v) { return (double) v; }
    static Object fromF64(double v) { return v; }
    static Object fromBool(boolean v) { return v; }

    /** A UTF-8 result; {@code qualname} is {@code <module>.<function>} for the error text. */
    static Object fromUtf8(byte[] bytes, String qualname) {
        try {
            return StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes)).toString();
        } catch (CharacterCodingException e) {
            throw new PyException("SystemError", "extension function " + qualname + " returned invalid UTF-8");
        }
    }

    /** A {@code bytes} result: always a new {@code bytes} object (the array is copied). */
    static Object fromBytes(byte[] bytes) { return new PyBytes(bytes); }

    /** A {@code vec<T>} result: a new {@code list}. */
    static Object fromVec(Scalar elem, Object array) {
        ArrayList<Object> out = new ArrayList<>();
        if (elem == Scalar.F32) for (float x : (float[]) array) out.add(fromF32(x));
        else if (elem == Scalar.F64) for (double x : (double[]) array) out.add(fromF64(x));
        else if (elem.width == 1) for (byte x : (byte[]) array) out.add(elem.signed ? fromI8(x) : fromU8(x));
        else if (elem.width == 2) for (short x : (short[]) array) out.add(elem.signed ? fromI16(x) : fromU16(x));
        else if (elem.width == 4) for (int x : (int[]) array) out.add(elem.signed ? fromI32(x) : fromU32(x));
        else for (long x : (long[]) array) out.add(elem.signed ? fromI64(x) : fromU64(x));
        return out;
    }

    // ---- by type ---------------------------------------------------------------------------------------------------

    /**
     * One argument by its signature type. Returns {@code Byte}, {@code Short}, {@code Integer}, {@code Long},
     * {@code Float}, {@code Double}, {@code Boolean}, a {@code byte[]} (str as UTF-8, bytes), a vec array, the object
     * itself for {@code obj}, or null for the absent value of an {@code opt<T>} (given None).
     */
    static Object arg(ExtSignature.Type t, Object v, String fname, String pname) {
        if (t.opt() && v == null) return null;
        Scalar s = t.scalar();
        if (t.vec()) return vecOf(v, s, fname, pname);
        switch (s) {
            case I8: return toI8(v);
            case I16: return toI16(v);
            case I32: return toI32(v);
            case I64: return toI64(v);
            case ISIZE: return toIsize(v);
            case U8: return toU8(v);
            case U16: return toU16(v);
            case U32: return toU32(v);
            case U64: return toU64(v);
            case USIZE: return toUsize(v);
            case F32: return toF32(v);
            case F64: return toF64(v);
            case BOOL: return toBool(v, fname, pname);
            case STR: return toUtf8(v, fname, pname);
            case BYTES: return toBytes(v);
            default: return v;
        }
    }

    /** The Python object for one result of signature type {@code t} (null is {@code None}); the inverse of {@link #arg}. */
    static Object result(ExtSignature.Type t, Object value, String qualname) {
        if (value == null) {
            if (t.opt()) return null;
            throw new PyException("SystemError", "extension function " + qualname + " returned no value for a result of type " + t.text());
        }
        Scalar s = t.scalar();
        if (t.vec()) return fromVec(s, value);
        switch (s) {
            case I8: return fromI8((Byte) value);
            case I16: return fromI16((Short) value);
            case I32: return fromI32((Integer) value);
            case I64: return fromI64((Long) value);
            case ISIZE: return fromIsize((Long) value);
            case U8: return fromU8((Byte) value);
            case U16: return fromU16((Short) value);
            case U32: return fromU32((Integer) value);
            case U64: return fromU64((Long) value);
            case USIZE: return fromUsize((Long) value);
            case F32: return fromF32((Float) value);
            case F64: return fromF64((Double) value);
            case BOOL: return fromBool((Boolean) value);
            case STR: return fromUtf8((byte[]) value, qualname);
            case BYTES: return fromBytes((byte[]) value);
            default: return value;
        }
    }
}
