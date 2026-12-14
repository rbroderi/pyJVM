// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.NativeTypes.*;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.EOFException;
import java.io.IOException;
import java.io.InputStream;
import java.io.SequenceInputStream;
import java.math.BigInteger;
import java.util.List;
import java.util.Map;
import java.util.concurrent.locks.ReentrantLock;

import pyjvm315.vendor.xz.CorruptedInputException;
import pyjvm315.vendor.xz.FinishableOutputStream;
import pyjvm315.vendor.xz.LZMAInputStream;
import pyjvm315.vendor.xz.LZMAOutputStream;
import pyjvm315.vendor.xz.MemoryLimitException;
import pyjvm315.vendor.xz.SingleXZInputStream;
import pyjvm315.vendor.xz.UnsupportedOptionsException;
import pyjvm315.vendor.xz.XZFormatException;
import pyjvm315.vendor.xz.XZOutputStream;

/**
 * {@code _lzma} (plan q2g2 G2-11): {@code LZMACompressor}, {@code LZMADecompressor}, {@code LZMAError} and the filter
 * property functions over XZ for Java, vendored as shaded source in {@code pyjvm315.vendor.xz}
 * (runtime/pyjvm315/vendor/xz/VERSION). FORMAT_XZ is {@code XZOutputStream} and {@code SingleXZInputStream} (one
 * stream: the bytes after it, stream padding included, are unused_data, as CPython's decoder does not concatenate);
 * FORMAT_ALONE is liblzma's 13-byte .lzma header over the raw LZMA1 coder; FORMAT_RAW is the raw LZMA1/LZMA2 coder
 * under the delta and BCJ filters of the chain ({@link LzmaFilters}); FORMAT_AUTO reads the first byte as liblzma does
 * (0xFD is .xz, anything else .lzma with liblzma's strict header checks). Options are checked with liblzma's rules
 * before any coder is built, so a bad chain raises the same error as in CPython. The decoders run through a
 * {@link CodecPump}; {@code memlimit} is compared with the library's own memory estimate before a coder is built.
 * The compressed bytes need not equal liblzma's (they decompress to the same data).
 */
final class LzmaModule {
    private LzmaModule() {}

    static final int FORMAT_AUTO = 0, FORMAT_XZ = 1, FORMAT_ALONE = 2, FORMAT_RAW = 3;
    static final int CHECK_NONE = 0, CHECK_CRC32 = 1, CHECK_CRC64 = 4, CHECK_SHA256 = 10, CHECK_ID_MAX = 15, CHECK_UNKNOWN = 16;

    private static PyClass compClass, decompClass, errorClass;

    static synchronized PyModule create() {
        PyModule m = new PyModule("_lzma", LzmaModule.class.getName());
        Class<?> c = LzmaModule.class;

        PyClass err = (PyClass) PyRuntime.classCreate("LZMAError", "_lzma");
        PyRuntime.classAddBase(err, PyRuntime.builtinType("Exception"));
        PyRuntime.setattr(err, "__doc__", "Call to liblzma failed.");
        finish(err);
        errorClass = err;

        compClass = define("_lzma", "LZMACompressor", null);
        PyRuntime.classAddMethodEx(compClass, "__new__", c, "compNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(compClass, "__new__", compClass.methods.get("__new__").function);
        methodVarKw(compClass, c, "compress", "compCompress", "self", "args", "kwargs", new PyDict());
        methodVarKw(compClass, c, "flush", "compFlush", "self", "args", "kwargs", new PyDict());
        PyRuntime.setattr(compClass, "__doc__", COMP_DOC);
        noPickle(compClass, true);
        finish(compClass);
        seal(compClass);

        decompClass = define("_lzma", "LZMADecompressor", null);
        PyRuntime.classAddMethodEx(decompClass, "__new__", c, "decompNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(decompClass, "__new__", decompClass.methods.get("__new__").function);
        methodVarKw(decompClass, c, "decompress", "decompDecompress", "self", "args", "kwargs", new PyDict());
        PyRuntime.classAddProperty(decompClass, "check", c.getName(), "decompCheck", "readonly");
        PyRuntime.classAddProperty(decompClass, "eof", c.getName(), "decompEof", "readonly");
        PyRuntime.classAddProperty(decompClass, "needs_input", c.getName(), "decompNeedsInput", "readonly");
        PyRuntime.classAddProperty(decompClass, "unused_data", c.getName(), "decompUnusedData", "unusedReadonly");
        PyRuntime.setattr(decompClass, "__doc__", DECOMP_DOC);
        noPickle(decompClass, true);
        finish(decompClass);
        seal(decompClass);

        function(m, "is_check_supported", "Test whether the given integrity check is supported.\n\n"
            + "Always returns True for CHECK_NONE and CHECK_CRC32.", LzmaModule::isCheckSupported);
        function(m, "_encode_filter_properties", PROPS_DOC, LzmaModule::encodeFilterProperties);
        function(m, "_decode_filter_properties", PROPS_DOC, LzmaModule::decodeFilterProperties);

        Object[] constants = {
            "CHECK_NONE", CHECK_NONE, "CHECK_CRC32", CHECK_CRC32, "CHECK_CRC64", CHECK_CRC64, "CHECK_SHA256", CHECK_SHA256,
            "CHECK_ID_MAX", CHECK_ID_MAX, "CHECK_UNKNOWN", CHECK_UNKNOWN,
            "FILTER_LZMA1", LzmaFilters.LZMA1, "FILTER_LZMA2", LzmaFilters.LZMA2, "FILTER_DELTA", LzmaFilters.DELTA,
            "FILTER_X86", LzmaFilters.X86, "FILTER_IA64", LzmaFilters.IA64, "FILTER_ARM", LzmaFilters.ARM,
            "FILTER_ARMTHUMB", LzmaFilters.ARMTHUMB, "FILTER_SPARC", LzmaFilters.SPARC, "FILTER_POWERPC", LzmaFilters.POWERPC,
            "FORMAT_AUTO", FORMAT_AUTO, "FORMAT_XZ", FORMAT_XZ, "FORMAT_ALONE", FORMAT_ALONE, "FORMAT_RAW", FORMAT_RAW,
            "MF_HC3", LzmaFilters.MF_HC3, "MF_HC4", LzmaFilters.MF_HC4, "MF_BT2", LzmaFilters.MF_BT2,
            "MF_BT3", LzmaFilters.MF_BT3, "MF_BT4", LzmaFilters.MF_BT4,
            "MODE_FAST", LzmaFilters.MODE_FAST, "MODE_NORMAL", LzmaFilters.MODE_NORMAL,
            "PRESET_DEFAULT", LzmaFilters.PRESET_DEFAULT, "PRESET_EXTREME", LzmaFilters.PRESET_EXTREME};
        for (int i = 0; i < constants.length; i += 2) m.attrs.put((String) constants[i], ((Number) constants[i + 1]).longValue());
        m.attrs.put("LZMAError", err);
        m.attrs.put("LZMACompressor", compClass);
        m.attrs.put("LZMADecompressor", decompClass);
        return m;
    }

    private static final String COMP_DOC = "LZMACompressor(format=FORMAT_XZ, check=-1, preset=None, filters=None)\n\n"
        + "Create a compressor object for compressing data incrementally.\n\n"
        + "format specifies the container format to use for the output. This can\n"
        + "be FORMAT_XZ (default), FORMAT_ALONE, or FORMAT_RAW.\n\n"
        + "check specifies the integrity check to use. For FORMAT_XZ, the default\n"
        + "is CHECK_CRC64. FORMAT_ALONE and FORMAT_RAW do not support integrity\n"
        + "checks; for these formats, check must be omitted, or be CHECK_NONE.\n\n"
        + "The settings used by the compressor can be specified either as a\n"
        + "preset compression level (with the 'preset' argument), or in detail\n"
        + "as a custom filter chain (with the 'filters' argument). For FORMAT_XZ\n"
        + "and FORMAT_ALONE, the default is to use the PRESET_DEFAULT preset\n"
        + "level. For FORMAT_RAW, the caller must always specify a filter chain;\n"
        + "the raw compressor does not support preset compression levels.\n\n"
        + "preset (if provided) should be an integer in the range 0-9, optionally\n"
        + "OR-ed with the constant PRESET_EXTREME.\n\n"
        + "filters (if provided) should be a sequence of dicts. Each dict should\n"
        + "have an entry for \"id\" indicating the ID of the filter, plus\n"
        + "additional entries for options to the filter.\n\n"
        + "For one-shot compression, use the compress() function instead.\n";
    private static final String DECOMP_DOC = "Create a decompressor object for decompressing data incrementally.\n\n"
        + "  format\n"
        + "    Specifies the container format of the input stream.  If this is\n"
        + "    FORMAT_AUTO (the default), the decompressor will automatically detect\n"
        + "    whether the input is FORMAT_XZ or FORMAT_ALONE.  Streams created with\n"
        + "    FORMAT_RAW cannot be autodetected.\n"
        + "  memlimit\n"
        + "    Limit the amount of memory used by the decompressor.  This will cause\n"
        + "    decompression to fail if the input cannot be decompressed within the\n"
        + "    given limit.\n"
        + "  filters\n"
        + "    A custom filter chain.  This argument is required for FORMAT_RAW, and\n"
        + "    not accepted with any other format.  When provided, this should be a\n"
        + "    sequence of dicts, each indicating the ID and options for a single\n"
        + "    filter.\n\n"
        + "For one-shot decompression, use the decompress() function instead.";
    /** CPython gives _decode_filter_properties the same docstring as _encode_filter_properties. */
    private static final String PROPS_DOC = "Return a bytes object encoding the options (properties) of the filter specified by "
        + "*filter* (a dict).\n\nThe result does not include the filter ID itself, only the options.";

    private static void function(PyModule m, String name, String doc, NativeFunction.Body body) {
        NativeFunction f = new NativeFunction(name, body, m);
        f.attrs.put("__doc__", doc);
        m.attrs.put(name, f);
    }

    /** {@code LZMAError(message)}. */
    static PyException error(String message) {
        return PyRuntime.userException(PyRuntime.instantiate(errorClass, new Object[]{message}));
    }

    public static Object readonly(Object self, Object value) { throw new PyException("AttributeError", "readonly attribute"); }

    /** CPython 3.15's read-only object member unused_data names itself; 3.13 and 3.14 say "readonly attribute". */
    public static Object unusedReadonly(Object self, Object value) {
        if (!LangVersion.atLeast(3, 15)) return readonly(self, value);
        throw new PyException("AttributeError", "attribute 'unused_data' of '_lzma.LZMADecompressor' objects is not writable");
    }

    /** Argument Clinic's {@code int} ({@code PyLong_AsInt} after {@code __index__}). */
    private static int clinicInt(Object v) {
        BigInteger b = BuiltinsExtra.rangeIndex(v);
        if (b.bitLength() > 31) throw new PyException("OverflowError", "Python int too large to convert to C int");
        return b.intValue();
    }

    /** {@code PyArg_ParseTupleAndKeywords}' {@code "i"} ({@code PyLong_AsLong}, then the C int bounds). */
    private static int getargsInt(Object v) {
        BigInteger b = BuiltinsExtra.rangeIndex(v);
        if (b.bitLength() > (ImportSupport.WINDOWS ? 31 : 63)) throw new PyException("OverflowError", "Python int too large to convert to C long");
        long l = b.longValue();
        if (l > Integer.MAX_VALUE) throw new PyException("OverflowError", "signed integer is greater than maximum");
        if (l < Integer.MIN_VALUE) throw new PyException("OverflowError", "signed integer is less than minimum");
        return (int) l;
    }

    /** {@code Py_ssize_t} after {@code __index__}. */
    private static long ssize(Object v) {
        BigInteger b = BuiltinsExtra.rangeIndex(v);
        if (b.bitLength() > 63) throw new PyException("OverflowError", "Python int too large to convert to C ssize_t");
        return b.longValue();
    }

    @SuppressWarnings("unchecked")
    private static Map<Object, Object> kw(Object kwargs) { return (Map<Object, Object>) kwargs; }

    private static boolean checkSupported(int check) {
        return check == CHECK_NONE || check == CHECK_CRC32 || check == CHECK_CRC64 || check == CHECK_SHA256;
    }

    /** The state of {@code self}, or CPython's method-descriptor TypeError for an object of another type. */
    private static <T> T own(Object self, Class<T> type, String owner, String attr) {
        if (self instanceof PyInstance i && type.isInstance(i.slotValues.get(STATE))) return type.cast(i.slotValues.get(STATE));
        throw new PyException("TypeError", "descriptor '" + attr + "' for '" + owner + "' objects doesn't apply to a '"
            + fullTypeName(self) + "' object");
    }

    // ---------------------------------------------------------------- module functions

    private static Object isCheckSupported(List<Object> args, Map<Object, Object> kwargs) {
        return checkSupported(clinicInt(NativeArgs.one("_lzma.is_check_supported", args, kwargs)));
    }

    private static Object encodeFilterProperties(List<Object> args, Map<Object, Object> kwargs) {
        LzmaFilters.Spec s = LzmaFilters.spec(NativeArgs.one("_lzma._encode_filter_properties", args, kwargs));
        return new PyBytes(LzmaFilters.encodeProperties(s));
    }

    private static Object decodeFilterProperties(List<Object> args, Map<Object, Object> kwargs) {
        if (kwargs != null && !kwargs.isEmpty())
            throw new PyException("TypeError", "_lzma._decode_filter_properties() takes no keyword arguments");
        if (args.size() != 2)
            throw new PyException("TypeError", "_decode_filter_properties expected 2 arguments, got " + args.size());
        long id = LzmaFilters.uint64(args.get(0), "lzma_vli");
        return LzmaFilters.decodeProperties(id, IoUtil.bytesLike(args.get(1)));
    }

    // ---------------------------------------------------------------- LZMACompressor

    private static final class Comp {
        final ReentrantLock lock = new ReentrantLock();
        final ByteArrayOutputStream sink = new ByteArrayOutputStream();
        FinishableOutputStream stream;
        boolean flushed;

        byte[] drain() {
            byte[] b = sink.toByteArray();
            sink.reset();
            return b;
        }
    }

    /** The tp_new wrapper's check: {@code X.__new__(cls)} needs a subtype of X. */
    private static void checkNew(Object cls, PyClass own) {
        if (cls instanceof PyClass k && k.mro.contains(own)) return;
        String who = NativeTypes.fullTypeName(own);
        String n = cls instanceof PyClass k ? NativeTypes.fullTypeName(k) : cls instanceof PyBuiltinType bt ? bt.name : null;
        if (n == null) throw new PyException("TypeError", who + ".__new__(X): X is not a type object (" + PyRuntime.typeName(cls) + ")");
        throw new PyException("TypeError", who + ".__new__(" + n + "): " + n + " is not a subtype of " + who);
    }

    public static Object compNew(Object cls, Object args, Object kwargs) {
        checkNew(cls, compClass);
        Object[] p = NativeArgs.parse("LZMACompressor", ((PyTuple) args).items, kw(kwargs),
            new String[]{"format", "check", "preset", "filters"}, 0, 0);
        int format = p[0] == NativeArgs.MISSING ? FORMAT_XZ : getargsInt(p[0]);
        int check = p[1] == NativeArgs.MISSING ? -1 : getargsInt(p[1]);
        Object presetObj = p[2] == NativeArgs.MISSING ? null : p[2];
        Object filters = p[3] == NativeArgs.MISSING ? null : p[3];
        if (format != FORMAT_XZ && check != -1 && check != CHECK_NONE)
            throw new PyException("ValueError", "Integrity checks are only supported by FORMAT_XZ");
        if (presetObj != null && filters != null)
            throw new PyException("ValueError", "Cannot specify both preset and filter chain");
        long preset = presetObj == null ? LzmaFilters.PRESET_DEFAULT : LzmaFilters.uint32(presetObj);
        Comp c = new Comp();
        try {
            switch (format) {
                case FORMAT_XZ -> c.stream = xzEncoder(c.sink, check == -1 ? CHECK_CRC64 : check, preset, filters);
                case FORMAT_ALONE -> c.stream = aloneEncoder(c.sink, preset, filters);
                case FORMAT_RAW -> {
                    if (filters == null) throw new PyException("ValueError", "Must specify filters for FORMAT_RAW");
                    List<LzmaFilters.Spec> chain = LzmaFilters.chain(filters);
                    LzmaFilters.validateEncoder(chain);
                    c.stream = LzmaFilters.rawEncoder(chain, c.sink);
                }
                default -> throw new PyException("ValueError", "Invalid container format: " + format);
            }
        } catch (IOException e) {      // the coders write only to the byte buffer, and their options were checked
            throw new IllegalStateException("_lzma: cannot start the compressor", e);
        }
        return newInstance((PyClass) cls, c);
    }

    /** {@code Compressor_init_xz}: liblzma's order of checks (preset, check ID, LZMA1 in .xz, check support, chain). */
    private static FinishableOutputStream xzEncoder(ByteArrayOutputStream sink, int check, long preset, Object filters) throws IOException {
        List<LzmaFilters.Spec> chain = null;
        LzmaFilters.Spec presetSpec = new LzmaFilters.Spec(LzmaFilters.LZMA2);
        if (filters == null) {
            if (!LzmaFilters.preset(presetSpec, preset)) throw error(LzmaFilters.OPTIONS);
        } else {
            chain = LzmaFilters.chain(filters);
        }
        if (check < 0 || check > CHECK_ID_MAX) throw error(LzmaFilters.PROG);
        if (chain != null) for (LzmaFilters.Spec s : chain) if (s.id == LzmaFilters.LZMA1) throw error(LzmaFilters.PROG);
        if (!checkSupported(check)) throw error(LzmaFilters.UNSUPPORTED_CHECK);
        if (chain == null) return new XZOutputStream(sink, LzmaFilters.lzmaOptions(presetSpec), check);
        LzmaFilters.validateEncoder(chain);
        return new XZOutputStream(sink, LzmaFilters.xzOptions(chain), check);
    }

    /** {@code Compressor_init_alone}: liblzma's .lzma header (dictionary size rounded up, size unknown) over raw LZMA1. */
    private static FinishableOutputStream aloneEncoder(ByteArrayOutputStream sink, long preset, Object filters) throws IOException {
        LzmaFilters.Spec s;
        if (filters == null) {
            s = new LzmaFilters.Spec(LzmaFilters.LZMA1);
            if (!LzmaFilters.preset(s, preset)) throw error("Invalid compression preset: " + preset);
        } else {
            List<LzmaFilters.Spec> chain = LzmaFilters.chain(filters);
            if (chain.size() != 1 || chain.get(0).id != LzmaFilters.LZMA1)
                throw new PyException("ValueError", "Invalid filter chain for FORMAT_ALONE - must be a single LZMA1 filter");
            s = chain.get(0);
            LzmaFilters.validateEncoder(chain);
        }
        long d = LzmaFilters.fill(s.dict - 1) + 1;
        sink.write((int) ((s.pb * 5 + s.lp) * 9 + s.lc));
        for (int i = 0; i < 4; i++) sink.write((int) (d >>> (8 * i)) & 0xFF);
        for (int i = 0; i < 8; i++) sink.write(0xFF);
        return new LZMAOutputStream(sink, LzmaFilters.lzmaOptions(s), true);
    }

    private static Comp comp(Object self, String attr) { return own(self, Comp.class, "_lzma.LZMACompressor", attr); }

    public static Object compCompress(Object self, Object args, Object kwargs) {
        Comp c = comp(self, "compress");
        List<Object> a = ((PyTuple) args).items;
        if (!kw(kwargs).isEmpty()) throw new PyException("TypeError", "LZMACompressor.compress() takes no keyword arguments");
        if (a.size() != 1) throw new PyException("TypeError", "LZMACompressor.compress() takes exactly one argument (" + a.size() + " given)");
        byte[] data = IoUtil.bytesLike(a.get(0));
        c.lock.lock();
        try {
            if (c.flushed) throw new PyException("ValueError", "Compressor has been flushed");
            try {
                // no input, no block: XZOutputStream starts a block (and writes its header) on any write
                if (data.length > 0) c.stream.write(data);
            } catch (IOException e) {
                throw new IllegalStateException("_lzma: the compressor failed", e);
            }
            return new PyBytes(c.drain());
        } finally {
            c.lock.unlock();
        }
    }

    public static Object compFlush(Object self, Object args, Object kwargs) {
        Comp c = comp(self, "flush");
        List<Object> a = ((PyTuple) args).items;
        if (!kw(kwargs).isEmpty()) throw new PyException("TypeError", "LZMACompressor.flush() takes no keyword arguments");
        if (!a.isEmpty()) throw new PyException("TypeError", "LZMACompressor.flush() takes no arguments (" + a.size() + " given)");
        c.lock.lock();
        try {
            if (c.flushed) throw new PyException("ValueError", "Repeated call to flush()");
            c.flushed = true;
            try {
                c.stream.finish();
            } catch (IOException e) {
                throw new IllegalStateException("_lzma: the compressor failed", e);
            }
            return new PyBytes(c.drain());
        } finally {
            c.lock.unlock();
        }
    }

    // ---------------------------------------------------------------- LZMADecompressor

    private static final byte[] EMPTY = new byte[0];

    /** A decoder error with CPython's text, raised on the pump thread and reported as LZMAError by the call. */
    private static final class Fail extends IOException {
        Fail(String message) { super(message); }
    }

    private static final class Decomp {
        final ReentrantLock lock = new ReentrantLock();
        CodecPump pump;
        boolean eof, needsInput = true;
        /** The error every later call raises (liblzma's state after a failure), or null. */
        String failure;
        /** The memory limit error came from the .lzma decoder, which makes no progress (b'') on empty input. */
        boolean aloneMemlimit;
        /** Written by the pump thread when the stream header names its check. */
        volatile int check = CHECK_UNKNOWN;
        byte[] unused = EMPTY;
    }

    public static Object decompNew(Object cls, Object args, Object kwargs) {
        checkNew(cls, decompClass);
        Object[] p = NativeArgs.parse("LZMADecompressor", ((PyTuple) args).items, kw(kwargs),
            new String[]{"format", "memlimit", "filters"}, 0, 0);
        int format = p[0] == NativeArgs.MISSING ? FORMAT_AUTO : clinicInt(p[0]);
        Object memObj = p[1] == NativeArgs.MISSING ? null : p[1];
        Object filters = p[2] == NativeArgs.MISSING ? null : p[2];
        if (memObj != null && format == FORMAT_RAW)
            throw new PyException("ValueError", "Cannot specify memory limit with FORMAT_RAW");
        if (format == FORMAT_RAW && filters == null)
            throw new PyException("ValueError", "Must specify filters for FORMAT_RAW");
        if (format != FORMAT_RAW && filters != null)
            throw new PyException("ValueError", "Cannot specify filters except with FORMAT_RAW");
        long memlimit = memObj == null ? -1L : LzmaFilters.uint64(memObj, "uint64_t");   // -1: UINT64_MAX, no limit
        long kib = Long.divideUnsigned(memlimit, 1024);
        int memKiB = Long.compareUnsigned(kib, Integer.MAX_VALUE) >= 0 ? -1 : (int) kib;
        Decomp d = new Decomp();
        CodecPump.Decoder decoder;
        switch (format) {
            case FORMAT_AUTO -> decoder = in -> {
                int first = readByte(in);
                if (first == 0xFD) return openXz(d, new SequenceInputStream(new ByteArrayInputStream(new byte[]{(byte) first}), in), memKiB);
                d.check = CHECK_NONE;
                return openAlone(d, in, first, memlimit, true);
            };
            case FORMAT_XZ -> decoder = in -> openXz(d, in, memKiB);
            case FORMAT_ALONE -> {
                d.check = CHECK_NONE;
                decoder = in -> openAlone(d, in, readByte(in), memlimit, false);
            }
            case FORMAT_RAW -> {
                d.check = CHECK_NONE;
                List<LzmaFilters.Spec> chain = LzmaFilters.chain(filters);
                LzmaFilters.validateDecoder(chain);
                decoder = in -> LzmaFilters.rawDecoder(chain, in);
            }
            default -> throw new PyException("ValueError", "Invalid container format: " + format);
        }
        PyInstance self = newInstance((PyClass) cls, d);
        d.pump = new CodecPump(self, decoder);
        return self;
    }

    private static int readByte(InputStream in) throws IOException {
        int b = in.read();
        if (b < 0) throw new EOFException();   // the pump's input blocks for more and never ends
        return b;
    }

    /** One .xz stream; the check ID is published once the 12-byte stream header has been read and checked. */
    private static InputStream openXz(Decomp d, InputStream in, int memKiB) throws IOException {
        byte[] h = new byte[12];
        for (int i = 0; i < h.length; i++) h[i] = (byte) readByte(in);
        SingleXZInputStream s;
        try {
            s = new SingleXZInputStream(new SequenceInputStream(new ByteArrayInputStream(h), in), memKiB);
        } catch (UnsupportedOptionsException e) {
            // valid stream flags naming a check the library cannot verify (liblzma decodes it without verifying)
            if (h[6] == 0 && (h[7] & 0xF0) == 0) throw new Fail(LzmaFilters.cannotText("integrity check ID " + (h[7] & 0x0F)));
            throw e;
        }
        d.check = s.getCheckType();
        return s;
    }

    /**
     * liblzma's .lzma decoder: the properties byte, the dictionary size and the uncompressed size, each checked as it
     * arrives ({@code picky}, for FORMAT_AUTO, also refuses the dictionary sizes and the known sizes no .lzma encoder
     * writes), then the memory limit, then the library's LZMA1 decoder. An end marker is allowed after a known size,
     * as liblzma allows it.
     */
    private static InputStream openAlone(Decomp d, InputStream in, int props, long memlimit, boolean picky) throws IOException {
        if (props > 224) throw new Fail(LzmaFilters.FORMAT);
        int lc = props % 9, lp = (props % 45) / 9;
        if (lc + lp > 4) throw new Fail(LzmaFilters.FORMAT);
        long dict = 0;
        for (int i = 0; i < 4; i++) dict |= (long) readByte(in) << (8 * i);
        if (picky && dict != 0xFFFFFFFFL && ((LzmaFilters.fill(dict - 1) + 1) & 0xFFFFFFFFL) != dict) throw new Fail(LzmaFilters.FORMAT);
        long size = 0;
        for (int i = 0; i < 8; i++) size |= (long) readByte(in) << (8 * i);
        if (picky && size != -1 && Long.compareUnsigned(size, 1L << 38) >= 0) throw new Fail(LzmaFilters.FORMAT);
        // liblzma compares the memory limit with the header's dictionary size, whatever the known size
        long kib = Long.divideUnsigned(memlimit, 1024);
        if (dict > LZMAInputStream.DICT_SIZE_MAX ? Long.compareUnsigned(memlimit, dict) < 0
                : Long.compareUnsigned(kib, LZMAInputStream.getMemoryUsage((int) dict, lc, lp)) < 0) throw aloneMemlimit(d);
        long effective = size >= 0 && size < dict ? size : dict;   // the library sizes its buffer by the known size too
        if (effective > LZMAInputStream.DICT_SIZE_MAX)
            throw new Fail(LzmaFilters.cannotText("a decoder dictionary of " + dict + " bytes"));
        LZMAInputStream s = new LZMAInputStream(in, size, (byte) props, (int) effective);
        if (size >= 0) s.enableRelaxedEndCondition();
        return s;
    }

    private static Fail aloneMemlimit(Decomp d) {
        d.aloneMemlimit = true;
        return new Fail(LzmaFilters.MEMLIMIT);
    }

    /** CPython's text for a decoder error. */
    private static String message(IOException e) {
        if (e instanceof Fail) return e.getMessage();
        if (e instanceof MemoryLimitException) return LzmaFilters.MEMLIMIT;
        if (e instanceof XZFormatException) return LzmaFilters.FORMAT;
        if (e instanceof UnsupportedOptionsException) return LzmaFilters.OPTIONS;
        if (e instanceof CorruptedInputException) return LzmaFilters.DATA;
        return LzmaFilters.DATA;   // any other error of the library's input checks (a truncated or bad structure)
    }

    private static Decomp dec(Object self, String attr) { return own(self, Decomp.class, "_lzma.LZMADecompressor", attr); }

    public static Object decompDecompress(Object self, Object args, Object kwargs) {
        Decomp d = dec(self, "decompress");
        List<Object> a = ((PyTuple) args).items;
        int given = a.size() + kw(kwargs).size();   // Argument Clinic counts every argument before matching names
        if (given > 2) throw new PyException("TypeError", "decompress() takes at most 2 arguments (" + given + " given)");
        Object[] p = NativeArgs.parse("decompress", a, kw(kwargs), new String[]{"data", "max_length"}, 1, 0);
        byte[] data = IoUtil.bytesLike(p[0]);
        long max = p[1] == NativeArgs.MISSING ? -1 : ssize(p[1]);
        d.lock.lock();
        try {
            if (d.eof) throw new PyException("EOFError", "Already at end of stream");
            if (d.failure != null) {
                if (d.aloneMemlimit && data.length == 0) return new PyBytes(EMPTY);
                throw error(d.failure);
            }
            byte[] out;
            try {
                out = d.pump.decompress(self, data, max);
            } catch (IOException e) {
                String text = message(e);
                d.failure = text.equals(LzmaFilters.MEMLIMIT) ? text : LzmaFilters.PROG;
                throw error(text);
            } catch (RuntimeException | Error e) {
                d.failure = LzmaFilters.PROG;
                throw e;
            }
            d.eof = d.pump.eof();
            if (d.eof) {
                d.needsInput = false;
                d.unused = d.pump.unusedData();
            } else {
                // CPython: input all read and the output buffer not filled to max_length
                d.needsInput = !(max >= 0 && out.length == max) && d.pump.needsInput();
            }
            return new PyBytes(out);
        } finally {
            d.lock.unlock();
        }
    }

    public static Object decompCheck(Object self) { return (long) dec(self, "check").check; }
    public static Object decompEof(Object self) { return dec(self, "eof").eof; }
    public static Object decompNeedsInput(Object self) { return dec(self, "needs_input").needsInput; }
    public static Object decompUnusedData(Object self) { return new PyBytes(dec(self, "unused_data").unused); }
}
