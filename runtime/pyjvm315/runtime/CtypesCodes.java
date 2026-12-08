// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_DOUBLE_UNALIGNED;
import static java.lang.foreign.ValueLayout.JAVA_FLOAT_UNALIGNED;
import static java.lang.foreign.ValueLayout.JAVA_INT_UNALIGNED;
import static java.lang.foreign.ValueLayout.JAVA_LONG_UNALIGNED;
import static java.lang.foreign.ValueLayout.JAVA_SHORT_UNALIGNED;

import java.math.BigInteger;

/**
 * The one-letter type codes of {@code _pyjvm_rawffi} (N6 plan 1.5, Type codes): size, alignment, libffi type code,
 * and how a Python value is stored into and loaded from memory at an address. The table is the measured one of
 * {@code work/n6/ctypes/measure/codes-<os>-31x.tsv}:
 * <pre>
 *              Windows x64    Linux x86-64
 *   c b B ?    1              1
 *   h H v      2              2
 *   u          2 (UTF-16)     4 (one code point)
 *   i I f      4              4
 *   l L        4              8
 *   q Q d      8              8
 *   P z Z O s  8              8
 *   g          8 (= d)        16, alignment 16, x87 80-bit
 *   X          8              absent
 * </pre>
 * Complex codes are unknown codes here (plan 1.5). Store rules follow CPython's {@code cfield.c} and PyPy's
 * {@code unwrap_value}: integers are truncated silently; {@code ?} and {@code v} store the truth value ({@code v} as
 * VARIANT_TRUE -1 or 0); {@code c} takes an int 0..255 or a bytes of length 1; {@code u} exactly one character; the
 * pointer codes an int (truncated to 64 bits) or a raw instance (its address). Loads give an int for the integer and
 * pointer codes (pointers unsigned), a bool for {@code ?}, a float for {@code f d g}, a bytes of length 1 for
 * {@code c} and a str of one character for {@code u}. Every access uses an {@code *_UNALIGNED} layout in native byte
 * order through {@link CtypesMem#ALL}.
 */
final class CtypesCodes {
    private CtypesCodes() {}

    // libffi type codes understood by pyjvm_ffi_type (plan 1.3)
    static final int FFI_VOID = 0, FFI_UINT8 = 1, FFI_SINT8 = 2, FFI_UINT16 = 3, FFI_SINT16 = 4, FFI_UINT32 = 5,
            FFI_SINT32 = 6, FFI_UINT64 = 7, FFI_SINT64 = 8, FFI_FLOAT = 9, FFI_DOUBLE = 10, FFI_POINTER = 11,
            FFI_LONGDOUBLE = 12;

    enum Kind { SIGNED, UNSIGNED, BOOL, VBOOL, CHAR, WCHAR, FLOAT, DOUBLE, LONGDOUBLE, POINTER }

    /** One code: {@code size} and {@code alignment} in bytes, the libffi type code, and its store/load kind. */
    record Code(char letter, int size, int alignment, int ffi, Kind kind) {}

    private static final boolean WINDOWS = ImportSupport.WINDOWS;
    private static final Code[] TABLE = new Code[128];

    private static void row(char letter, int size, int alignment, int ffi, Kind kind) {
        TABLE[letter] = new Code(letter, size, alignment, ffi, kind);
    }

    static {
        row('c', 1, 1, FFI_UINT8, Kind.CHAR);
        row('b', 1, 1, FFI_SINT8, Kind.SIGNED);
        row('B', 1, 1, FFI_UINT8, Kind.UNSIGNED);
        row('?', 1, 1, FFI_UINT8, Kind.BOOL);
        row('h', 2, 2, FFI_SINT16, Kind.SIGNED);
        row('H', 2, 2, FFI_UINT16, Kind.UNSIGNED);
        row('v', 2, 2, FFI_SINT16, Kind.VBOOL);
        row('i', 4, 4, FFI_SINT32, Kind.SIGNED);
        row('I', 4, 4, FFI_UINT32, Kind.UNSIGNED);
        row('q', 8, 8, FFI_SINT64, Kind.SIGNED);
        row('Q', 8, 8, FFI_UINT64, Kind.UNSIGNED);
        row('f', 4, 4, FFI_FLOAT, Kind.FLOAT);
        row('d', 8, 8, FFI_DOUBLE, Kind.DOUBLE);
        for (char p : new char[]{'P', 'z', 'Z', 'O', 's'}) row(p, 8, 8, FFI_POINTER, Kind.POINTER);
        if (WINDOWS) {
            row('l', 4, 4, FFI_SINT32, Kind.SIGNED);
            row('L', 4, 4, FFI_UINT32, Kind.UNSIGNED);
            row('u', 2, 2, FFI_UINT16, Kind.WCHAR);
            row('g', 8, 8, FFI_DOUBLE, Kind.DOUBLE);   // MSVC long double is double
            row('X', 8, 8, FFI_POINTER, Kind.POINTER);
        } else {
            row('l', 8, 8, FFI_SINT64, Kind.SIGNED);
            row('L', 8, 8, FFI_UINT64, Kind.UNSIGNED);
            row('u', 4, 4, FFI_UINT32, Kind.WCHAR);
            row('g', 16, 16, FFI_LONGDOUBLE, Kind.LONGDOUBLE);
        }
    }

    /** The code for {@code letter}, or null when there is none on this OS. */
    static Code find(String letter) {
        if (letter.length() != 1) return null;
        char c = letter.charAt(0);
        return c < 128 ? TABLE[c] : null;
    }

    /** The size of one wchar_t: 2 on Windows, 4 on Linux. */
    static int wcharSize() { return WINDOWS ? 2 : 4; }

    // ---- store ------------------------------------------------------------------------------------------------------

    /** Stores {@code value} at {@code address} as {@code code}: {@link #convert} then {@link #write}. */
    static void store(Code code, long address, Object value) {
        write(code, address, convert(code, value));
    }

    /**
     * The C value of {@code value} as {@code code}: a Long (integers, bools, chars, wide chars, pointers) or a Double
     * (floats). This may run Python code ({@code __index__}, {@code __float__}, {@code __bool__}), which may free or
     * resize a block, so a store into a block converts first and reads the block's address only afterwards.
     */
    static Object convert(Code code, Object value) {
        return switch (code.kind) {
            case SIGNED, UNSIGNED -> (Object) truncate(value);
            case BOOL -> (Object) (PyRuntime.truth(value) ? 1L : 0L);
            case VBOOL -> (Object) (PyRuntime.truth(value) ? -1L : 0L);
            case CHAR -> (Object) (long) charValue(value);
            case WCHAR -> (Object) (long) wcharValue(value);
            case FLOAT, DOUBLE, LONGDOUBLE -> (Object) realValue(value);
            case POINTER -> (Object) pointerValue(value);
        };
    }

    /** Writes a value {@link #convert} made for {@code code} at {@code address}; runs no Python code. */
    static void write(Code code, long address, Object converted) {
        switch (code.kind) {
            case SIGNED, UNSIGNED, BOOL, VBOOL, CHAR, POINTER -> storeInt(code.size, address, (Long) converted);
            case WCHAR -> storeWchar(address, (int) (long) (Long) converted);
            case FLOAT -> CtypesMem.ALL.set(JAVA_FLOAT_UNALIGNED, address, (float) (double) (Double) converted);
            case DOUBLE -> CtypesMem.ALL.set(JAVA_DOUBLE_UNALIGNED, address, (Double) converted);
            case LONGDOUBLE -> X87.store(address, (Double) converted);
        }
    }

    static void storeInt(int size, long address, long v) {
        switch (size) {
            case 1 -> CtypesMem.ALL.set(JAVA_BYTE, address, (byte) v);
            case 2 -> CtypesMem.ALL.set(JAVA_SHORT_UNALIGNED, address, (short) v);
            case 4 -> CtypesMem.ALL.set(JAVA_INT_UNALIGNED, address, (int) v);
            case 8 -> CtypesMem.ALL.set(JAVA_LONG_UNALIGNED, address, v);
            default -> throw new IllegalStateException("_pyjvm_rawffi: integer size " + size);
        }
    }

    /** The low 64 bits of an integer ({@code __index__} accepted): C's silent truncation. */
    static long truncate(Object value) {
        BigInteger b = BuiltinsExtra.rangeIndex(value);
        return b.longValue();
    }

    /** An address to store: an int (truncated to 64 bits) or a raw instance, whose address it is. */
    static long pointerValue(Object value) {
        if (value instanceof PyInstance i && i.slotValues.get(NativeTypes.STATE) instanceof CtypesRawArray.Raw r) return r.mem().address();
        return truncate(value);
    }

    private static int charValue(Object value) {
        if (PyRuntime.isIntLike(value) || value instanceof PyInstance p && p.payload != null && PyRuntime.isIntLike(p.payload)) {
            BigInteger b = PyRuntime.bigInt(value);
            if (b.signum() < 0 || b.bitLength() > 8) throw new PyException("ValueError", "byte must be in range(0, 256)");
            return b.intValue();
        }
        if (value instanceof PyBytes b) {
            if (b.data.length != 1) throw new PyException("TypeError", "Expected bytes of length one as character");
            return b.data[0] & 0xFF;
        }
        throw new PyException("TypeError", "Expected bytes of length one as character");
    }

    /** The one character of {@code value} as a code point (a lone surrogate is its own value). */
    private static int wcharValue(Object value) {
        if (!(value instanceof String s) || s.codePointCount(0, s.length()) != 1) {
            throw new PyException("TypeError", "Expected unicode string of length one as wide character");
        }
        int cp = s.codePointAt(0);
        if (WINDOWS && cp > 0xFFFF) {
            throw new PyException("TypeError", "the string " + PyRuntime.asciiRepr(s) + " cannot be converted to a single wchar_t character");
        }
        return cp;
    }

    static void storeWchar(long address, int cp) {
        if (WINDOWS) CtypesMem.ALL.set(JAVA_SHORT_UNALIGNED, address, (short) cp);
        else CtypesMem.ALL.set(JAVA_INT_UNALIGNED, address, cp);
    }

    /** A float argument: what {@code float(x)} accepts except str and bytes (PyPy's {@code float_w}). */
    static double realValue(Object value) {
        if (value instanceof Double d) return d;
        if (value instanceof String || value instanceof PyBytes || value instanceof PyByteArray) {
            throw new PyException("TypeError", "must be real number, not " + PyRuntime.typeName(value));
        }
        double d = ((Number) PyRuntime.float_(value)).doubleValue();
        // ticket 21: CPython's PyFloat_AsDouble of an int beyond the double range (test_numbers.test_float_overflow; the
        // runtime's float() of such an int still gives inf, a gap of its own in JVM_BACKEND.md)
        if (Double.isInfinite(d) && NativeSubclass.unwrap(value) instanceof BigInteger) {
            throw new PyException("OverflowError", "int too large to convert to float");
        }
        return d;
    }

    // ---- load -------------------------------------------------------------------------------------------------------

    /** Loads the value of {@code code} at {@code address}. */
    static Object load(Code code, long address) {
        return switch (code.kind) {
            case SIGNED -> loadSigned(code.size, address);
            case UNSIGNED -> loadUnsigned(code.size, address);
            case BOOL -> CtypesMem.ALL.get(JAVA_BYTE, address) != 0;
            case VBOOL -> (long) CtypesMem.ALL.get(JAVA_SHORT_UNALIGNED, address);
            case CHAR -> new PyBytes(new byte[]{CtypesMem.ALL.get(JAVA_BYTE, address)});
            case WCHAR -> wcharString(loadWchar(address));
            case FLOAT -> (double) CtypesMem.ALL.get(JAVA_FLOAT_UNALIGNED, address);
            case DOUBLE -> CtypesMem.ALL.get(JAVA_DOUBLE_UNALIGNED, address);
            case LONGDOUBLE -> X87.load(address);
            case POINTER -> unsigned64(CtypesMem.ALL.get(JAVA_LONG_UNALIGNED, address));
        };
    }

    static long loadSigned(int size, long address) {
        return switch (size) {
            case 1 -> CtypesMem.ALL.get(JAVA_BYTE, address);
            case 2 -> CtypesMem.ALL.get(JAVA_SHORT_UNALIGNED, address);
            case 4 -> CtypesMem.ALL.get(JAVA_INT_UNALIGNED, address);
            case 8 -> CtypesMem.ALL.get(JAVA_LONG_UNALIGNED, address);
            default -> throw new IllegalStateException("_pyjvm_rawffi: integer size " + size);
        };
    }

    static Object loadUnsigned(int size, long address) {
        return switch (size) {
            case 1 -> (long) (CtypesMem.ALL.get(JAVA_BYTE, address) & 0xFF);
            case 2 -> (long) (CtypesMem.ALL.get(JAVA_SHORT_UNALIGNED, address) & 0xFFFF);
            case 4 -> CtypesMem.ALL.get(JAVA_INT_UNALIGNED, address) & 0xFFFFFFFFL;
            case 8 -> unsigned64(CtypesMem.ALL.get(JAVA_LONG_UNALIGNED, address));
            default -> throw new IllegalStateException("_pyjvm_rawffi: integer size " + size);
        };
    }

    /** A 64-bit value read as unsigned: a Python int in 0 .. 2**64-1. */
    static Object unsigned64(long v) {
        return v >= 0 ? (Object) v : new BigInteger(Long.toUnsignedString(v));
    }

    /** One wchar_t unit, unsigned (Windows: 0..0xFFFF; Linux: the 32-bit value as unsigned). */
    static long loadWchar(long address) {
        if (WINDOWS) return CtypesMem.ALL.get(JAVA_SHORT_UNALIGNED, address) & 0xFFFF;
        return CtypesMem.ALL.get(JAVA_INT_UNALIGNED, address) & 0xFFFFFFFFL;
    }

    /** A str of the one character {@code unit}; above U+10FFFF PyPy's ValueError. */
    static String wcharString(long unit) {
        if (unit > 0x10FFFF) throw new PyException("ValueError", "character U+" + Long.toHexString(unit) + " is not in range [U+0000; U+10ffff]");
        return new String(Character.toChars((int) unit));
    }

    // ---- x87 80-bit extended precision (Linux long double) ---------------------------------------------------------

    /**
     * Conversion between a Java double and the x87 80-bit format in a 16-byte slot: 64-bit significand with an explicit
     * integer bit at offset 0, sign and 15-bit exponent at offset 8, bytes 10..15 zero. Widening is exact; narrowing
     * rounds to nearest even and handles subnormal results, overflow to infinity, infinities and NaN (the payload is
     * not kept).
     */
    static final class X87 {
        private X87() {}

        static void store(long address, double d) {
            long bits = Double.doubleToRawLongBits(d);
            int sign = (int) (bits >>> 63);
            int exp = (int) ((bits >>> 52) & 0x7ff);
            long frac = bits & ((1L << 52) - 1);
            long mant;
            int e;
            if (exp == 0x7ff) {
                e = 0x7fff;
                mant = frac == 0 ? 0x8000000000000000L : (0xC000000000000000L | (frac << 11));
            } else if (exp == 0) {
                if (frac == 0) { e = 0; mant = 0; }
                else {
                    int lz = Long.numberOfLeadingZeros(frac);
                    mant = frac << lz;
                    e = (-1074 + 63 - lz) + 16383;
                }
            } else {
                mant = (1L << 63) | (frac << 11);
                e = exp - 1023 + 16383;
            }
            CtypesMem.ALL.asSlice(address, 16).fill((byte) 0);
            CtypesMem.ALL.set(JAVA_LONG_UNALIGNED, address, mant);
            CtypesMem.ALL.set(JAVA_SHORT_UNALIGNED, address + 8, (short) ((sign << 15) | e));
        }

        static double load(long address) {
            long mant = CtypesMem.ALL.get(JAVA_LONG_UNALIGNED, address);
            int se = CtypesMem.ALL.get(JAVA_SHORT_UNALIGNED, address + 8) & 0xffff;
            boolean neg = (se & 0x8000) != 0;
            int e = se & 0x7fff;
            double r;
            if (e == 0x7fff) {
                r = (mant << 1) == 0 ? Double.POSITIVE_INFINITY : Double.NaN;
            } else if (mant == 0) {
                r = 0.0;
            } else {
                int exponent = (e == 0 ? 1 : e) - 16383;
                int lz = Long.numberOfLeadingZeros(mant);
                mant <<= lz;
                exponent -= lz;
                if (exponent > 1023) r = Double.POSITIVE_INFINITY;
                else r = narrow(mant, exponent);
            }
            return neg ? -r : r;
        }

        /** {@code mant * 2**(exponent - 63)} (bit 63 of {@code mant} set) rounded to the nearest double, ties to even. */
        private static double narrow(long mant, int exponent) {
            int shift = exponent >= -1022 ? 11 : 11 + (-1022 - exponent);
            long q, rem, half;
            if (shift >= 65) { q = 0; rem = 0; half = 1; }
            else if (shift == 64) { q = 0; rem = mant; half = 1L << 63; }
            else { q = mant >>> shift; rem = mant & ((1L << shift) - 1); half = 1L << (shift - 1); }
            int c = Long.compareUnsigned(rem, half);
            if (c > 0 || (c == 0 && (q & 1) == 1)) q++;
            long bits;
            if (exponent >= -1022) {
                if (q == (1L << 53)) { q >>>= 1; exponent++; }
                bits = exponent > 1023 ? 0x7ff0000000000000L : (((long) (exponent + 1023)) << 52) | (q & ((1L << 52) - 1));
            } else {
                bits = q;   // subnormal; a q that rounded up to 2**52 encodes the smallest normal, as it should
            }
            return Double.longBitsToDouble(bits);
        }
    }
}
