// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.NativeTypes.*;

import java.math.BigInteger;
import java.util.List;
import java.util.Map;

/**
 * {@code unicodedata} (Q2 G2-7): the module functions and the {@code UCD} type of CPython's {@code Modules/unicodedata.c},
 * with the lane's Unicode version (3.13: 15.1.0, 3.14: 16.0.0, 3.15: 17.0.0) and {@code ucd_3_2_0}, the 3.2.0 view IDNA
 * and stringprep use. The tables are {@link UnicodeTables}; normalization is {@link UnicodeNormalizer}, names
 * {@link UnicodeNames} and 3.15's grapheme segmentation {@link UnicodeSegments}. Argument errors have CPython's texts for
 * each lane. {@code _ucnhash_CAPI} (a C API capsule) is not provided.
 */
final class UnicodedataModule {
    private UnicodedataModule() {}

    private static final Class<?> C = UnicodedataModule.class;
    private static final String ME = C.getName();
    private static final String[] SHARED = {"decimal", "digit", "numeric", "category", "bidirectional", "combining", "mirrored",
        "east_asian_width", "decomposition", "name", "lookup", "is_normalized", "normalize"};
    private static final String[] ONLY315 = {"block", "grapheme_cluster_break", "indic_conjunct_break", "extended_pictographic",
        "iter_graphemes", "isxidstart", "isxidcontinue"};

    private static boolean l14() { return LangVersion.atLeast(3, 14); }

    private static PyException typeError(String msg) { return new PyException("TypeError", msg); }

    /** The marker state of a UCD instance (only {@code ucd_3_2_0} exists). */
    static final class Ucd {
        final String version;
        Ucd(String version) { this.version = version; }
    }

    static synchronized PyModule create() {
        PyModule m = new PyModule("unicodedata", ME);
        String v = UnicodeTables.VERSION;
        m.attrs.put("__doc__", "This module provides access to the Unicode Character Database which\n"
            + "defines character properties for all Unicode characters. The data in\n"
            + "this database is based on the UnicodeData.txt file version\n"
            + v + " which is publicly available from ftp://ftp.unicode.org/.\n\n"
            + "The module uses the same names and symbols as defined by the\n"
            + "UnicodeData File Format " + v + ".");
        boolean l15 = LangVersion.atLeast(3, 15);
        if (l15) {
            PyClass[] types = UnicodeSegments.createTypes();
            for (String f : ONLY315) fn(m, f, (a, k) -> only315(types, f, a, k));
        }
        for (String f : SHARED) fn(m, f, (a, k) -> call(f, false, "unicodedata", a, k));
        PyClass ucd = define("unicodedata", "UCD", null);
        UnicodeSegments.refuseNew(ucd);
        for (String f : SHARED) methodVarKw(ucd, C, f, "u_" + f, "self", "args", "kwargs", new PyDict());
        PyRuntime.classAddProperty(ucd, "unidata_version", ME, "ucdVersion", "readonly");
        UnicodeSegments.closeType(ucd);
        m.attrs.put("UCD", ucd);
        m.attrs.put("ucd_3_2_0", newInstance(ucd, new Ucd("3.2.0")));
        m.attrs.put("unidata_version", v);
        return m;
    }

    public static Object ucdVersion(Object self) { return ucdState(self, "unidata_version").version; }

    public static Object readonly(Object self, Object value) { throw new PyException("AttributeError", "readonly attribute"); }

    private static Ucd ucdState(Object self, String fname) {
        if (self instanceof PyInstance i && i.slotValues.get(STATE) instanceof Ucd u) return u;
        throw typeError("descriptor '" + fname + "' for 'unicodedata.UCD' objects doesn't apply to a '" + PyRuntime.typeName(self) + "' object");
    }

    @SuppressWarnings("unchecked")
    private static Object ucd(Object self, String fname, Object args, Object kwargs) {
        ucdState(self, fname);
        return call(fname, true, "UCD", ((PyTuple) args).items, (Map<Object, Object>) kwargs);
    }

    public static Object u_decimal(Object self, Object args, Object kwargs) { return ucd(self, "decimal", args, kwargs); }
    public static Object u_digit(Object self, Object args, Object kwargs) { return ucd(self, "digit", args, kwargs); }
    public static Object u_numeric(Object self, Object args, Object kwargs) { return ucd(self, "numeric", args, kwargs); }
    public static Object u_category(Object self, Object args, Object kwargs) { return ucd(self, "category", args, kwargs); }
    public static Object u_bidirectional(Object self, Object args, Object kwargs) { return ucd(self, "bidirectional", args, kwargs); }
    public static Object u_combining(Object self, Object args, Object kwargs) { return ucd(self, "combining", args, kwargs); }
    public static Object u_mirrored(Object self, Object args, Object kwargs) { return ucd(self, "mirrored", args, kwargs); }
    public static Object u_east_asian_width(Object self, Object args, Object kwargs) { return ucd(self, "east_asian_width", args, kwargs); }
    public static Object u_decomposition(Object self, Object args, Object kwargs) { return ucd(self, "decomposition", args, kwargs); }
    public static Object u_name(Object self, Object args, Object kwargs) { return ucd(self, "name", args, kwargs); }
    public static Object u_lookup(Object self, Object args, Object kwargs) { return ucd(self, "lookup", args, kwargs); }
    public static Object u_is_normalized(Object self, Object args, Object kwargs) { return ucd(self, "is_normalized", args, kwargs); }
    public static Object u_normalize(Object self, Object args, Object kwargs) { return ucd(self, "normalize", args, kwargs); }

    // ---- argument checks ---------------------------------------------------------------------------------------------

    private static void noKw(String q, String fname, Map<Object, Object> k) {
        if (k != null && !k.isEmpty()) throw typeError(q + "." + fname + "() takes no keyword arguments");
    }

    private static void one(String q, String fname, List<Object> a, Map<Object, Object> k) {
        noKw(q, fname, k);
        if (a.size() != 1) throw typeError(q + "." + fname + "() takes exactly one argument (" + a.size() + " given)");
    }

    private static void range(String q, String fname, List<Object> a, Map<Object, Object> k, int min, int max) {
        noKw(q, fname, k);
        if (min == max && a.size() != min) throw typeError(fname + " expected " + min + " arguments, got " + a.size());
        if (a.size() < min) throw typeError(fname + " expected at least " + min + " argument" + (min == 1 ? "" : "s") + ", got " + a.size());
        if (a.size() > max) throw typeError(fname + " expected at most " + max + " arguments, got " + a.size());
    }

    /** {@code _PyArg_BadArgument}'s type text: None is "None", anything else its type name. */
    private static String badType(Object v) { return v == null ? "None" : PyRuntime.typeName(v); }

    /** A one-character str argument as its code point. */
    private static int chr(String fname, Object v, boolean numbered) {
        String what = numbered ? "argument 1" : "argument";
        if (NativeSubclass.unwrap(v) instanceof String s) {
            int n = s.codePointCount(0, s.length());
            if (n == 1) return s.codePointAt(0);
            if (l14()) throw typeError(fname + "(): " + what + " must be a unicode character, not a string of length " + n);
            throw typeError(fname + "() " + what + " must be a unicode character, not " + PyRuntime.typeName(v));
        }
        throw typeError(fname + "() " + what + " must be a unicode character, not " + badType(v));
    }

    private static String str(String fname, int n, Object v) {
        if (NativeSubclass.unwrap(v) instanceof String s) return s;
        throw typeError(fname + "() argument " + n + " must be str, not " + badType(v));
    }

    /** {@code lookup}'s {@code str(accept={str, robuffer})}: a str as UTF-8, or the bytes of a bytes object. */
    private static byte[] nameBytes(Object v) {
        Object u = NativeSubclass.unwrap(v);
        if (u instanceof String) return ExtConvert.toUtf8(v, "lookup", "name");
        if (u instanceof PyBytes b) return b.data;
        if (u instanceof PyByteArray || u instanceof PyMemoryView)
            throw typeError("lookup() argument must be read-only bytes-like object, not " + PyRuntime.typeName(v));
        throw typeError("a bytes-like object is required, not '" + PyRuntime.typeName(v) + "'");
    }

    // ---- the shared functions ----------------------------------------------------------------------------------------

    private static Object call(String f, boolean old, String q, List<Object> a, Map<Object, Object> k) {
        switch (f) {
            case "category": case "bidirectional": case "east_asian_width": {
                one(q, f, a, k);
                return UnicodeTables.value(f, chr(f, a.get(0), false), old);
            }
            case "combining": case "mirrored": {
                one(q, f, a, k);
                return Long.parseLong(UnicodeTables.value(f, chr(f, a.get(0), false), old));
            }
            case "decomposition": {
                one(q, f, a, k);
                int cp = chr(f, a.get(0), false);
                return UnicodeTables.isHangul(cp) ? hangulDecomposition(cp) : UnicodeTables.value(f, cp, old);
            }
            case "decimal": case "digit": case "numeric": {
                range(q, f, a, k, 1, 2);
                String v = UnicodeTables.value(f, chr(f, a.get(0), true), old);
                if (!v.isEmpty()) return f.equals("numeric") ? (Object) Double.parseDouble(v) : (Object) Long.parseLong(v);
                if (a.size() > 1) return a.get(1);
                throw new PyException("ValueError", f.equals("numeric") ? "not a numeric character" : "not a " + f);
            }
            case "name": {
                range(q, f, a, k, 1, 2);
                String n = UnicodeNames.name(chr(f, a.get(0), true), old);
                if (n != null) return n;
                if (a.size() > 1) return a.get(1);
                throw new PyException("ValueError", "no such name");
            }
            case "lookup": {
                one(q, f, a, k);
                return UnicodeNames.lookup(nameBytes(a.get(0)), old);
            }
            case "normalize": case "is_normalized": return normalize(f, old, q, a, k);
            default: throw new IllegalStateException(f);
        }
    }

    private static String hangulDecomposition(int cp) {
        int s = cp - UnicodeTables.SBASE;
        int l = UnicodeTables.LBASE + s / UnicodeTables.NCOUNT, v = UnicodeTables.VBASE + (s % UnicodeTables.NCOUNT) / UnicodeTables.TCOUNT;
        int t = UnicodeTables.TBASE + s % UnicodeTables.TCOUNT;
        return t == UnicodeTables.TBASE ? String.format("%04X %04X", l, v) : String.format("%04X %04X %04X", l, v, t);
    }

    private static Object normalize(String f, boolean old, String q, List<Object> a, Map<Object, Object> k) {
        range(q, f, a, k, 2, 2);
        String form = str(f, 1, a.get(0));
        Object input = a.get(1);
        String s = str(f, 2, input);
        boolean is = f.equals("is_normalized");
        // 3.13 hands back the argument itself (a str subclass stays one); 3.14 returns an exact str
        Object same = l14() ? s : input;
        if (s.isEmpty()) return is ? (Object) Boolean.TRUE : same;
        if (!UnicodeNormalizer.isForm(form)) throw new PyException("ValueError", "invalid normalization form");
        boolean nfc = UnicodeNormalizer.isNfc(form), kk = UnicodeNormalizer.isK(form);
        if (!is) {
            if (UnicodeNormalizer.quickcheck(s, nfc, kk, true, old) == UnicodeNormalizer.YES) return same;
            return UnicodeNormalizer.normalize(form, s, old);
        }
        int r = UnicodeNormalizer.quickcheck(s, nfc, kk, false, old);
        if (r != UnicodeNormalizer.MAYBE) return r == UnicodeNormalizer.YES;
        return UnicodeNormalizer.normalize(form, s, old).equals(s);
    }

    // ---- 3.15's module-only functions ---------------------------------------------------------------------------------

    private static Object only315(PyClass[] types, String f, List<Object> a, Map<Object, Object> k) {
        if (f.equals("iter_graphemes")) {
            range("unicodedata", f, a, k, 1, 3);
            String s = str(f, 1, a.get(0));
            long start = a.size() > 1 ? ssize(a.get(1)) : 0, end = a.size() > 2 ? ssize(a.get(2)) : Long.MAX_VALUE;
            return UnicodeSegments.iterGraphemes(types, s, start, end);
        }
        one("unicodedata", f, a, k);
        int cp = chr(f, a.get(0), false);
        switch (f) {
            case "block": return UnicodeTables.block(cp);
            case "grapheme_cluster_break": return UnicodeSegments.gcbName(cp);
            case "indic_conjunct_break": return UnicodeSegments.incbName(cp);
            default: return UnicodeTables.value(f, cp, false).equals("1");
        }
    }

    private static final BigInteger SSIZE_MIN = BigInteger.valueOf(Long.MIN_VALUE), SSIZE_MAX = BigInteger.valueOf(Long.MAX_VALUE);

    private static long ssize(Object v) {
        BigInteger b = ExtConvert.indexOf(v);
        if (b.compareTo(SSIZE_MIN) < 0 || b.compareTo(SSIZE_MAX) > 0) throw new PyException("OverflowError", "Python int too large to convert to C ssize_t");
        return b.longValue();
    }
}
