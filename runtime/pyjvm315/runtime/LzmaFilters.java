// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.io.InputStream;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import pyjvm315.vendor.xz.ARMOptions;
import pyjvm315.vendor.xz.ARMThumbOptions;
import pyjvm315.vendor.xz.DeltaOptions;
import pyjvm315.vendor.xz.FilterOptions;
import pyjvm315.vendor.xz.FinishableOutputStream;
import pyjvm315.vendor.xz.FinishableWrapperOutputStream;
import pyjvm315.vendor.xz.IA64Options;
import pyjvm315.vendor.xz.LZMA2InputStream;
import pyjvm315.vendor.xz.LZMA2Options;
import pyjvm315.vendor.xz.LZMAInputStream;
import pyjvm315.vendor.xz.LZMAOutputStream;
import pyjvm315.vendor.xz.PowerPCOptions;
import pyjvm315.vendor.xz.SPARCOptions;
import pyjvm315.vendor.xz.UnsupportedOptionsException;
import pyjvm315.vendor.xz.X86Options;

/**
 * The filter chains of {@code _lzma} (plan q2g2 G2-11): CPython's filter specifiers (dicts with an "id" and the options
 * of that filter) parsed with CPython's texts, checked as liblzma checks them (the same {@code LZMAError} for the same
 * bad chain), the filter properties of {@code _encode_filter_properties} and {@code _decode_filter_properties}, and the
 * XZ for Java coders built from a checked chain.
 *
 * <p>A few options that liblzma accepts have no equivalent in XZ for Java: the match finders MF_HC3, MF_BT2 and
 * MF_BT3, a nice_len below 8, an encoder dictionary over 768 MiB (liblzma allows 1.5 GiB) and a decoder dictionary over
 * 2 GiB - 16. Each raises {@code LZMAError} with a text naming the option, never a different coder. Preset level 0 of a
 * filter specifier that does not name its match finder uses MF_HC4, as XZ for Java's own level 0 does (liblzma's level
 * 0 uses MF_HC3); the output differs, the data it decodes to does not.
 */
final class LzmaFilters {
    private LzmaFilters() {}

    static final long LZMA1 = 0x4000000000000001L, LZMA1EXT = 0x4000000000000002L, LZMA2 = 0x21, DELTA = 3, X86 = 4,
        POWERPC = 5, IA64 = 6, ARM = 7, ARMTHUMB = 8, SPARC = 9, ARM64 = 10;
    static final long MODE_FAST = 1, MODE_NORMAL = 2, MF_HC3 = 3, MF_HC4 = 4, MF_BT2 = 0x12, MF_BT3 = 0x13, MF_BT4 = 0x14;
    static final long PRESET_DEFAULT = 6, PRESET_EXTREME = 0x80000000L;
    static final int FILTERS_MAX = 4;
    private static final long DICT_MIN = 4096, ENCODER_DICT_MAX = (1L << 30) + (1L << 29), UINT32_MAX = 0xFFFFFFFFL;

    /** liblzma's return codes as CPython's catch_lzma_error words them. */
    static final String OPTIONS = "Invalid or unsupported options", PROG = "Internal error", DATA = "Corrupt input data",
        FORMAT = "Input format not supported by decoder", MEMLIMIT = "Memory usage limit exceeded",
        UNSUPPORTED_CHECK = "Unsupported integrity check";

    private static final boolean V14 = LangVersion.atLeast(3, 14);

    /** One filter of a chain, with liblzma's option fields (each a uint32, as long). */
    static final class Spec {
        final long id;
        long dict, lc, lp, pb, mode, nice, mf, depth, dist, startOffset;
        /** True when the specifier named mf (not taken from the preset). */
        boolean mfGiven;

        Spec(long id) { this.id = id; }

        boolean lzma() { return id == LZMA1 || id == LZMA2; }
    }

    // ---------------------------------------------------------------- integer converters

    /** CPython's uint32_converter on 3.14+ (__index__) and on 3.13 (PyLong_AsUnsignedLongLong, then the bound). */
    static long uint32(Object v) {
        BigInteger b = unsigned(v, "uint32_t");
        if (b.bitLength() > 32) {
            if (V14) throw new PyException("OverflowError", "Python int too large for C uint32_t");
            throw new PyException("OverflowError", "Value too large for uint32_t type");
        }
        return b.longValue();
    }

    /** An unsigned 64-bit converter (lzma_vli for a filter ID, uint64_t for memlimit); the result is the raw 64 bits. */
    static long uint64(Object v, String ctype) { return unsigned(v, ctype).longValue(); }

    private static BigInteger unsigned(Object v, String ctype) {
        BigInteger b;
        if (V14) {
            b = BuiltinsExtra.rangeIndex(v);
            if (b.signum() < 0) throw new PyException("ValueError", "Cannot convert negative int");
            if (b.bitLength() > 64) throw new PyException("OverflowError", "Python int too large for C " + ctype);
        } else {
            Object u = NativeSubclass.indexValue(v);
            if (!PyRuntime.isIntLike(u)) throw new PyException("TypeError", "an integer is required");
            b = PyRuntime.bigInt(u);
            if (b.signum() < 0) throw new PyException("OverflowError", "can't convert negative int to unsigned");
            if (b.bitLength() > 64) throw new PyException("OverflowError", "int too big to convert");
        }
        return b;
    }

    // ---------------------------------------------------------------- filter specifiers

    /** {@code lzma_lzma_preset}: false for a preset liblzma refuses. */
    static boolean preset(Spec s, long preset) {
        int level = (int) (preset & 0x1F);
        long flags = preset & ~0x1FL;
        if (level > 9 || (flags & ~PRESET_EXTREME) != 0) return false;
        int[] dictPow2 = {18, 20, 21, 22, 22, 23, 23, 24, 25, 26};
        s.dict = 1L << dictPow2[level];
        s.lc = 3;
        s.lp = 0;
        s.pb = 2;
        if (level <= 3) {
            s.mode = MODE_FAST;
            s.mf = level == 0 ? MF_HC3 : MF_HC4;
            s.nice = level <= 1 ? 128 : 273;
            s.depth = new int[]{4, 8, 24, 48}[level];
        } else {
            s.mode = MODE_NORMAL;
            s.mf = MF_BT4;
            s.nice = level == 4 ? 16 : level == 5 ? 32 : 64;
            s.depth = 0;
        }
        if ((flags & PRESET_EXTREME) != 0) {
            s.mode = MODE_NORMAL;
            s.mf = MF_BT4;
            if (level == 3 || level == 5) {
                s.nice = 192;
                s.depth = 0;
            } else {
                s.nice = 273;
                s.depth = 512;
            }
        }
        return true;
    }

    /** {@code PyMapping_Check}. */
    private static boolean isMapping(Object o) {
        Object u = NativeSubclass.unwrap(o);
        if (u instanceof Map || u instanceof List || u instanceof PyTuple || u instanceof String || u instanceof PyBytes
            || u instanceof PyByteArray || u instanceof PyMemoryView || u instanceof PyRange) return true;
        return o instanceof PyInstance i && (i.cls.lookupMethod("__getitem__") != null || i.cls.lookupAttr("__getitem__") != PyRuntime.MISSING);
    }

    /** {@code spec[key]}, or null when the mapping raises KeyError. */
    private static Object item(Object spec, String key) {
        try {
            return PyRuntime.getitem(spec, key);
        } catch (PyException e) {
            if (PyRuntime.exceptionMatches(e, "KeyError")) return null;
            throw e;
        }
    }

    /** {@code lzma_filter_converter}: one filter specifier. */
    static Spec spec(Object o) {
        if (!isMapping(o)) throw new PyException("TypeError", "Filter specifier must be a dict or dict-like object");
        Object idObj = item(o, "id");
        if (idObj == null) throw new PyException("ValueError", "Filter specifier must have an \"id\" entry");
        long id = uint64(idObj, "lzma_vli");
        if (id == LZMA1 || id == LZMA2) return lzmaSpec(o, id);
        if (id == DELTA) return optionSpec(o, id, "dist", 1, "delta");
        if (id >= X86 && id <= SPARC && id != DELTA) return optionSpec(o, id, "start_offset", 0, "BCJ");
        throw new PyException("ValueError", "Invalid filter ID: " + Long.toUnsignedString(id));
    }

    private static final String[] LZMA_KEYS = {"id", "preset", "dict_size", "lc", "lp", "pb", "mode", "nice_len", "mf", "depth"};

    /** {@code parse_filter_spec_lzma}: the preset's values, then the keys given (every bad key or value is one ValueError). */
    private static Spec lzmaSpec(Object o, long id) {
        Object presetObj = item(o, "preset");
        long preset = presetObj == null ? PRESET_DEFAULT : uint32(presetObj);
        Spec s = new Spec(id);
        if (!preset(s, preset)) throw LzmaModule.error("Invalid compression preset: " + preset);
        Map<Object, Object> kw = keywords(o, "LZMA");
        for (Map.Entry<Object, Object> e : kw.entrySet()) {
            int k = keyIndex(e.getKey(), LZMA_KEYS, "LZMA");
            if (k < 2) continue;                       // id and preset are taken as objects
            long v = optionValue(e.getValue(), "LZMA");
            switch (k) {
                case 2 -> s.dict = v;
                case 3 -> s.lc = v;
                case 4 -> s.lp = v;
                case 5 -> s.pb = v;
                case 6 -> s.mode = v;
                case 7 -> s.nice = v;
                case 8 -> { s.mf = v; s.mfGiven = true; }
                default -> s.depth = v;
            }
        }
        return s;
    }

    /** {@code parse_filter_spec_delta} and {@code parse_filter_spec_bcj}: one uint32 option besides the id. */
    private static Spec optionSpec(Object o, long id, String key, long fallback, String what) {
        Spec s = new Spec(id);
        long v = fallback;
        for (Map.Entry<Object, Object> e : keywords(o, what).entrySet())
            if (keyIndex(e.getKey(), new String[]{"id", key}, what) == 1) v = optionValue(e.getValue(), what);
        if (id == DELTA) s.dist = v; else s.startOffset = v;
        return s;
    }

    private static PyException badSpec(String what) {
        return new PyException("ValueError", "Invalid filter specifier for " + what + " filter");
    }

    /** The keyword dict of {@code PyArg_ParseTupleAndKeywords}: a dict (or a dict subclass), else the ValueError. */
    @SuppressWarnings("unchecked")
    private static Map<Object, Object> keywords(Object o, String what) {
        if (NativeSubclass.unwrap(o) instanceof Map<?, ?> m) return (Map<Object, Object>) m;
        throw badSpec(what);
    }

    private static int keyIndex(Object key, String[] names, String what) {
        if (key instanceof String s) for (int i = 0; i < names.length; i++) if (names[i].equals(s)) return i;
        throw badSpec(what);
    }

    private static long optionValue(Object v, String what) {
        try {
            return uint32(v);
        } catch (PyException e) {
            throw badSpec(what);
        }
    }

    /** {@code parse_filter_chain_spec}: a sequence of at most four specifiers. */
    static List<Spec> chain(Object specs) {
        Object u = NativeSubclass.unwrap(specs);
        if (u instanceof Map && !(specs instanceof PyInstance))
            throw new PyException("TypeError", PyRuntime.typeName(specs) + " is not a sequence");
        long n;
        try {
            n = ((Number) PyRuntime.len(specs)).longValue();
        } catch (IllegalArgumentException e) {      // the runtime's generic "no __len__"
            throw new PyException("TypeError", "object of type '" + PyRuntime.typeName(specs) + "' has no len()");
        }
        if (n > FILTERS_MAX)
            throw new PyException("ValueError", "Too many filters - liblzma supports a maximum of " + FILTERS_MAX);
        List<Spec> out = new ArrayList<>();
        for (long i = 0; i < n; i++) {
            if (u instanceof java.util.Set && !(specs instanceof PyInstance))
                throw new PyException("TypeError", "'" + PyRuntime.typeName(specs) + "' object does not support indexing");
            out.add(spec(PyRuntime.getitem(specs, i)));
        }
        return out;
    }

    // ---------------------------------------------------------------- liblzma's checks

    /** {@code validate_chain}: one LZMA filter, last; an empty chain is a programming error. */
    static void validateChain(List<Spec> chain) {
        if (chain.isEmpty()) throw LzmaModule.error(PROG);
        boolean nonLastOk = true, lastOk = false;
        for (Spec s : chain) {
            if (!nonLastOk) throw LzmaModule.error(OPTIONS);
            nonLastOk = !s.lzma();
            lastOk = s.lzma();
        }
        if (!lastOk) throw LzmaModule.error(OPTIONS);
    }

    static boolean lclppbValid(Spec s) { return s.lc <= 4 && s.lp <= 4 && s.lc + s.lp <= 4 && s.pb <= 4; }

    private static int alignment(long id) {
        return id == POWERPC || id == ARM || id == SPARC ? 4 : id == ARMTHUMB ? 2 : id == IA64 ? 16 : 1;
    }

    /** The options the delta and BCJ coders check, for the encoder and the decoder alike. */
    private static void validateSimple(Spec s) {
        if (s.id == DELTA && (s.dist < 1 || s.dist > 256)) throw LzmaModule.error(OPTIONS);
        if (s.id != DELTA && !s.lzma() && (s.startOffset & (alignment(s.id) - 1)) != 0) throw LzmaModule.error(OPTIONS);
    }

    /** liblzma's LZMA encoder checks ({@code is_options_valid} and the LZ encoder's dictionary and match finder). */
    static void validateEncoderLzma(Spec s) {
        boolean mfOk = s.mf == MF_HC3 || s.mf == MF_HC4 || s.mf == MF_BT2 || s.mf == MF_BT3 || s.mf == MF_BT4;
        if (!lclppbValid(s) || s.nice < 2 || s.nice > 273 || (s.mode != MODE_FAST && s.mode != MODE_NORMAL) || !mfOk
            || s.dict < DICT_MIN || s.dict > ENCODER_DICT_MAX) throw LzmaModule.error(OPTIONS);
    }

    /** {@code lzma_raw_encoder}'s checks for a chain (also the block encoder's, for FORMAT_XZ). */
    static void validateEncoder(List<Spec> chain) {
        validateChain(chain);
        for (Spec s : chain) {
            if (s.lzma()) validateEncoderLzma(s); else validateSimple(s);
        }
        for (Spec s : chain) if (s.lzma()) expressibleEncoder(s);
    }

    /** {@code lzma_raw_decoder}'s checks: the LZMA1 decoder checks lc/lp/pb (a programming error), LZMA2 nothing. */
    static void validateDecoder(List<Spec> chain) {
        validateChain(chain);
        for (Spec s : chain) {
            if (s.id == LZMA1 && !lclppbValid(s)) throw LzmaModule.error(PROG);
            if (!s.lzma()) validateSimple(s);
        }
        for (Spec s : chain) {
            long max = s.id == LZMA1 ? LZMAInputStream.DICT_SIZE_MAX : LZMA2InputStream.DICT_SIZE_MAX;
            if (s.lzma() && s.dict > max) throw cannot("a decoder dictionary of " + s.dict + " bytes (at most " + max + ")");
        }
    }

    /** The LZMAError for an option liblzma accepts and XZ for Java cannot express. */
    static PyException cannot(String what) { return LzmaModule.error(cannotText(what)); }

    static String cannotText(String what) { return OPTIONS + ": XZ for Java (pyJVM's LZMA coder) does not support " + what; }

    private static void expressibleEncoder(Spec s) {
        if (s.mfGiven && s.mf != MF_HC4 && s.mf != MF_BT4)
            throw cannot("match finder " + (s.mf == MF_HC3 ? "MF_HC3" : s.mf == MF_BT2 ? "MF_BT2" : "MF_BT3"));
        if (s.nice < LZMA2Options.NICE_LEN_MIN) throw cannot("nice_len " + s.nice + " (at least " + LZMA2Options.NICE_LEN_MIN + ")");
        if (s.dict > LZMA2Options.DICT_SIZE_MAX)
            throw cannot("an encoder dictionary of " + s.dict + " bytes (at most " + LZMA2Options.DICT_SIZE_MAX + ")");
    }

    // ---------------------------------------------------------------- XZ for Java coders

    /** The library's LZMA options for a checked LZMA filter (or preset). */
    static LZMA2Options lzmaOptions(Spec s) {
        try {
            LZMA2Options o = new LZMA2Options();
            o.setDictSize((int) s.dict);
            o.setLcLp((int) s.lc, (int) s.lp);
            o.setPb((int) s.pb);
            o.setMode((int) s.mode);
            o.setNiceLen((int) s.nice);
            // the preset's MF_HC3 (level 0) is the library's own level 0 match finder, MF_HC4
            o.setMatchFinder((int) (s.mf == MF_HC3 && !s.mfGiven ? MF_HC4 : s.mf));
            o.setDepthLimit((int) Math.min(s.depth, Integer.MAX_VALUE));   // past 2^31 a depth limit never ends a search
            return o;
        } catch (UnsupportedOptionsException e) {
            throw new IllegalStateException("_lzma: checked LZMA options were refused", e);
        }
    }

    private static FilterOptions simpleOptions(Spec s) {
        try {
            int so = (int) s.startOffset;              // uint32: the coders' int position wraps as liblzma's uint32_t does
            if (s.id == DELTA) return new DeltaOptions((int) s.dist);
            if (s.id == X86) { X86Options o = new X86Options(); o.setStartOffset(so); return o; }
            if (s.id == POWERPC) { PowerPCOptions o = new PowerPCOptions(); o.setStartOffset(so); return o; }
            if (s.id == IA64) { IA64Options o = new IA64Options(); o.setStartOffset(so); return o; }
            if (s.id == ARM) { ARMOptions o = new ARMOptions(); o.setStartOffset(so); return o; }
            if (s.id == ARMTHUMB) { ARMThumbOptions o = new ARMThumbOptions(); o.setStartOffset(so); return o; }
            SPARCOptions o = new SPARCOptions();
            o.setStartOffset(so);
            return o;
        } catch (UnsupportedOptionsException e) {
            throw new IllegalStateException("_lzma: checked filter options were refused", e);
        }
    }

    /** The library's options for a checked FORMAT_XZ chain (LZMA2 last), in chain order. */
    static FilterOptions[] xzOptions(List<Spec> chain) {
        FilterOptions[] out = new FilterOptions[chain.size()];
        for (int i = 0; i < out.length; i++) {
            Spec s = chain.get(i);
            out[i] = s.lzma() ? lzmaOptions(s) : simpleOptions(s);
        }
        return out;
    }

    /** The raw encoder of a checked chain over {@code sink}: data goes through filter 0 first, the LZMA coder last. */
    static FinishableOutputStream rawEncoder(List<Spec> chain, java.io.OutputStream sink) throws java.io.IOException {
        Spec last = chain.get(chain.size() - 1);
        FinishableOutputStream s = last.id == LZMA1
            ? new LZMAOutputStream(sink, lzmaOptions(last), true)
            : lzmaOptions(last).getOutputStream(new FinishableWrapperOutputStream(sink));
        for (int i = chain.size() - 2; i >= 0; i--) s = simpleOptions(chain.get(i)).getOutputStream(s);
        return s;
    }

    /** The raw decoder of a checked chain over {@code in}; runs on the pump thread. */
    static InputStream rawDecoder(List<Spec> chain, InputStream in) throws java.io.IOException {
        Spec last = chain.get(chain.size() - 1);
        int dict = (int) last.dict;
        InputStream s = last.id == LZMA1
            ? new LZMAInputStream(in, -1, (int) last.lc, (int) last.lp, (int) last.pb, dict, null)
            : new LZMA2InputStream(in, Math.max(dict, LZMA2InputStream.DICT_SIZE_MIN));   // liblzma's LZ decoder takes at least 4 KiB
        for (int i = chain.size() - 2; i >= 0; i--) s = simpleOptions(chain.get(i)).getInputStream(s);
        return s;
    }

    // ---------------------------------------------------------------- filter properties

    /** {@code lzma_properties_size} and {@code lzma_properties_encode}. */
    static byte[] encodeProperties(Spec s) {
        if (s.id == LZMA1) {
            if (!lclppbValid(s)) throw LzmaModule.error(PROG);
            long d = s.dict;
            return new byte[]{(byte) ((s.pb * 5 + s.lp) * 9 + s.lc), (byte) d, (byte) (d >> 8), (byte) (d >> 16), (byte) (d >> 24)};
        }
        if (s.id == LZMA2) {
            long d = fill(Math.max(s.dict, DICT_MIN) - 1);
            if (d == UINT32_MAX) return new byte[]{40};
            d += 1;                                    // 2^n or 2^n + 2^(n-1): liblzma's get_dist_slot(d) - 24
            int bsr = 63 - Long.numberOfLeadingZeros(d);
            return new byte[]{(byte) (2 * bsr + ((d >>> (bsr - 1)) & 1) - 24)};
        }
        if (s.id == DELTA) {
            if (s.dist < 1 || s.dist > 256) throw LzmaModule.error(PROG);
            return new byte[]{(byte) (s.dist - 1)};
        }
        long so = s.startOffset;
        return so == 0 ? new byte[0] : new byte[]{(byte) so, (byte) (so >> 8), (byte) (so >> 16), (byte) (so >> 24)};
    }

    /** liblzma's rounding of a dictionary size: every bit below the top one or two set bits (uint32). */
    static long fill(long d) {
        d &= UINT32_MAX;
        d |= d >>> 2;
        d |= d >>> 3;
        d |= d >>> 4;
        d |= d >>> 8;
        d |= d >>> 16;
        return d;
    }

    /** {@code lzma_properties_decode} then {@code build_filter_spec}. */
    static PyDict decodeProperties(long id, byte[] p) {
        PyDict out = new PyDict();
        out.put("id", PyRuntime.compact(new BigInteger(Long.toUnsignedString(id))));
        if (id == LZMA1 || id == LZMA1EXT) {
            if (p.length != 5) throw LzmaModule.error(OPTIONS);
            int props = p[0] & 0xFF;
            if (props > 224) throw LzmaModule.error(OPTIONS);
            long pb = props / 45, lp = (props % 45) / 9, lc = props % 9;
            if (lc + lp > 4) throw LzmaModule.error(OPTIONS);
            if (id == LZMA1EXT) throw invalidId(id);
            out.put("lc", lc);
            out.put("lp", lp);
            out.put("pb", pb);
            out.put("dict_size", (p[1] & 0xFFL) | (p[2] & 0xFFL) << 8 | (p[3] & 0xFFL) << 16 | (p[4] & 0xFFL) << 24);
        } else if (id == LZMA2) {
            if (p.length != 1 || (p[0] & 0xC0) != 0 || (p[0] & 0xFF) > 40) throw LzmaModule.error(OPTIONS);
            int v = p[0];
            out.put("dict_size", v == 40 ? UINT32_MAX : (2L | (v & 1)) << (v / 2 + 11));
        } else if (id == DELTA) {
            if (p.length != 1) throw LzmaModule.error(OPTIONS);
            out.put("dist", (p[0] & 0xFFL) + 1);
        } else if (id >= X86 && id <= ARM64) {
            if (p.length != 0 && p.length != 4) throw LzmaModule.error(OPTIONS);
            if (id == ARM64) throw invalidId(id);   // liblzma decodes ARM64; CPython's build_filter_spec does not know it
            long so = p.length == 0 ? 0 : (p[0] & 0xFFL) | (p[1] & 0xFFL) << 8 | (p[2] & 0xFFL) << 16 | (p[3] & 0xFFL) << 24;
            if (so != 0) out.put("start_offset", so);
        } else {
            throw LzmaModule.error(OPTIONS);
        }
        return out;
    }

    private static PyException invalidId(long id) {
        return new PyException("ValueError", "Invalid filter ID: " + Long.toUnsignedString(id));
    }
}
