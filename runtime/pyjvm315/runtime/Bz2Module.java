// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.NativeTypes.*;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.math.BigInteger;
import java.util.List;
import java.util.Map;
import java.util.concurrent.locks.ReentrantLock;

import pyjvm315.vendor.bzip2.BZip2CompressorInputStream;
import pyjvm315.vendor.bzip2.BZip2CompressorOutputStream;

/**
 * {@code _bz2} (plan q2g2 G2-10): {@code BZ2Compressor} and {@code BZ2Decompressor} over the bzip2 coder of Apache Commons
 * Compress, vendored as shaded source in {@code pyjvm315.vendor.bzip2} (runtime/pyjvm315/vendor/bzip2/VERSION). The
 * compressor writes through {@code BZip2CompressorOutputStream} into a byte buffer, so its output need not equal
 * libbzip2's byte for byte (it decompresses to the same data, with the same CRCs). The decompressor drives the pull-style
 * {@code BZip2CompressorInputStream} through a {@link CodecPump}; every decoder error is CPython's
 * {@code OSError("Invalid data stream")}. The surface (names, signatures, error texts) is the same on 3.13, 3.14 and 3.15
 * but for the text of setting {@code unused_data}.
 */
final class Bz2Module {
    private Bz2Module() {}

    private static PyClass compClass, decompClass;

    static synchronized PyModule create() {
        PyModule m = new PyModule("_bz2", Bz2Module.class.getName());
        Class<?> c = Bz2Module.class;

        compClass = define("_bz2", "BZ2Compressor", null);
        PyRuntime.classAddMethodEx(compClass, "__new__", c, "compNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(compClass, "__new__", compClass.methods.get("__new__").function);
        methodVarKw(compClass, c, "compress", "compCompress", "self", "args", "kwargs", new PyDict());
        methodVarKw(compClass, c, "flush", "compFlush", "self", "args", "kwargs", new PyDict());
        PyRuntime.setattr(compClass, "__doc__", "Create a compressor object for compressing data incrementally.\n\n  compresslevel\n"
            + "    Compression level, as a number between 1 and 9.\n\nFor one-shot compression, use the compress() function instead.");
        noPickle(compClass, true);
        finish(compClass);
        seal(compClass);

        decompClass = define("_bz2", "BZ2Decompressor", null);
        PyRuntime.classAddMethodEx(decompClass, "__new__", c, "decompNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(decompClass, "__new__", decompClass.methods.get("__new__").function);
        methodVarKw(decompClass, c, "decompress", "decompDecompress", "self", "args", "kwargs", new PyDict());
        PyRuntime.classAddProperty(decompClass, "eof", c.getName(), "decompEof", "readonly");
        PyRuntime.classAddProperty(decompClass, "needs_input", c.getName(), "decompNeedsInput", "readonly");
        PyRuntime.classAddProperty(decompClass, "unused_data", c.getName(), "decompUnusedData", "unusedReadonly");
        PyRuntime.setattr(decompClass, "__doc__", "Create a decompressor object for decompressing data incrementally.\n\n"
            + "For one-shot decompression, use the decompress() function instead.");
        noPickle(decompClass, true);
        finish(decompClass);
        seal(decompClass);

        m.attrs.put("BZ2Compressor", compClass);
        m.attrs.put("BZ2Decompressor", decompClass);
        return m;
    }

    public static Object readonly(Object self, Object value) { throw new PyException("AttributeError", "readonly attribute"); }

    /** An integer argument converted as a C int ({@code PyLong_AsInt} after {@code __index__}). */
    private static int cInt(Object v) {
        BigInteger b = BuiltinsExtra.rangeIndex(v);
        if (b.bitLength() > 31) throw new PyException("OverflowError", "Python int too large to convert to C int");
        return b.intValue();
    }

    /** {@code Py_ssize_t} after {@code __index__}. */
    private static long ssize(Object v) {
        BigInteger b = BuiltinsExtra.rangeIndex(v);
        if (b.bitLength() > 63) throw new PyException("OverflowError", "Python int too large to convert to C ssize_t");
        return b.longValue();
    }

    @SuppressWarnings("unchecked")
    private static Map<Object, Object> kw(Object kwargs) { return (Map<Object, Object>) kwargs; }

    // ---------------------------------------------------------------- BZ2Compressor

    private static final class Comp {
        final ReentrantLock lock = new ReentrantLock();
        final ByteArrayOutputStream sink = new ByteArrayOutputStream();
        final BZip2CompressorOutputStream stream;
        boolean flushed;

        Comp(int level) {
            try {
                stream = new BZip2CompressorOutputStream(sink, level);
            } catch (IOException e) {   // writes only to the byte buffer, which cannot fail
                throw new IllegalStateException("_bz2: cannot start the compressor", e);
            }
        }

        boolean started;

        /**
         * The bytes written so far. libbzip2 gives nothing before the first block is complete; Commons Compress writes
         * the 4-byte stream header at once, so the header alone is held back until more output follows it.
         */
        byte[] drain() {
            if (!started && sink.size() <= 4) return EMPTY;
            started = true;
            byte[] b = sink.toByteArray();
            sink.reset();
            return b;
        }
    }

    public static Object compNew(Object cls, Object args, Object kwargs) {
        List<Object> a = ((PyTuple) args).items;
        if (!kw(kwargs).isEmpty()) throw new PyException("TypeError", "BZ2Compressor() takes no keyword arguments");
        if (a.size() > 1) throw new PyException("TypeError", "BZ2Compressor expected at most 1 argument, got " + a.size());
        int level = a.isEmpty() ? 9 : cInt(a.get(0));
        if (level < 1 || level > 9) throw new PyException("ValueError", "compresslevel must be between 1 and 9");
        return newInstance((PyClass) cls, new Comp(level));
    }

    /** The state of {@code self}, or CPython's method-descriptor TypeError for an object of another type. */
    private static <T> T own(Object self, Class<T> type, String owner, String attr) {
        if (self instanceof PyInstance i && type.isInstance(i.slotValues.get(STATE))) return type.cast(i.slotValues.get(STATE));
        throw new PyException("TypeError", "descriptor '" + attr + "' for '" + owner + "' objects doesn't apply to a '"
            + fullTypeName(self) + "' object");
    }

    private static Comp comp(Object self, String attr) { return own(self, Comp.class, "_bz2.BZ2Compressor", attr); }

    public static Object compCompress(Object self, Object args, Object kwargs) {
        Comp c = comp(self, "compress");
        List<Object> a = ((PyTuple) args).items;
        if (!kw(kwargs).isEmpty()) throw new PyException("TypeError", "BZ2Compressor.compress() takes no keyword arguments");
        if (a.size() != 1) throw new PyException("TypeError", "BZ2Compressor.compress() takes exactly one argument (" + a.size() + " given)");
        byte[] data = IoUtil.bytesLike(a.get(0));
        c.lock.lock();
        try {
            if (c.flushed) throw new PyException("ValueError", "Compressor has been flushed");
            try {
                c.stream.write(data);
            } catch (IOException e) {
                throw new IllegalStateException("_bz2: the compressor failed", e);
            }
            return new PyBytes(c.drain());
        } finally {
            c.lock.unlock();
        }
    }

    public static Object compFlush(Object self, Object args, Object kwargs) {
        Comp c = comp(self, "flush");
        List<Object> a = ((PyTuple) args).items;
        if (!kw(kwargs).isEmpty()) throw new PyException("TypeError", "BZ2Compressor.flush() takes no keyword arguments");
        if (!a.isEmpty()) throw new PyException("TypeError", "BZ2Compressor.flush() takes no arguments (" + a.size() + " given)");
        c.lock.lock();
        try {
            if (c.flushed) throw new PyException("ValueError", "Repeated call to flush()");
            c.flushed = true;
            try {
                c.stream.close();      // finish() writes the last block and the end-of-stream marker
            } catch (IOException e) {
                throw new IllegalStateException("_bz2: the compressor failed", e);
            }
            c.started = true;
            return new PyBytes(c.drain());
        } finally {
            c.lock.unlock();
        }
    }

    // ---------------------------------------------------------------- BZ2Decompressor

    private static final byte[] EMPTY = new byte[0];

    private static final class Decomp {
        final ReentrantLock lock = new ReentrantLock();
        CodecPump pump;
        boolean eof, failed, needsInput = true;
        byte[] unused = EMPTY;
    }

    public static Object decompNew(Object cls, Object args, Object kwargs) {
        if (!((PyTuple) args).items.isEmpty()) throw new PyException("TypeError", "BZ2Decompressor() takes no positional arguments");
        if (!kw(kwargs).isEmpty()) throw new PyException("TypeError", "BZ2Decompressor() takes no keyword arguments");
        Decomp d = new Decomp();
        PyInstance self = newInstance((PyClass) cls, d);
        // one stream only: the end-of-stream marker ends decoding, and the bytes after it are unused_data
        d.pump = new CodecPump(self, in -> new BZip2CompressorInputStream(in, false));
        return self;
    }

    private static Decomp dec(Object self, String attr) { return own(self, Decomp.class, "_bz2.BZ2Decompressor", attr); }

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
            if (d.eof) throw new PyException("EOFError", "End of stream already reached");
            if (d.failed) throw new PyException("ValueError", "Decompressor is unusable after a previous error");
            byte[] out;
            try {
                out = d.pump.decompress(self, data, max);
            } catch (IOException e) {
                d.failed = true;
                d.needsInput = false;
                throw new PyException("OSError", "Invalid data stream");
            } catch (RuntimeException | Error e) {
                d.failed = true;
                d.needsInput = false;
                throw e;
            }
            d.eof = d.pump.eof();
            d.needsInput = d.pump.needsInput();
            if (d.eof) d.unused = d.pump.unusedData();
            return new PyBytes(out);
        } finally {
            d.lock.unlock();
        }
    }

    public static Object decompEof(Object self) { return dec(self, "eof").eof; }
    public static Object decompNeedsInput(Object self) { return dec(self, "needs_input").needsInput; }
    public static Object decompUnusedData(Object self) { return new PyBytes(dec(self, "unused_data").unused); }

    /** CPython 3.15's read-only object member unused_data names itself; 3.13 and 3.14 say "readonly attribute". */
    public static Object unusedReadonly(Object self, Object value) {
        if (!LangVersion.atLeast(3, 15)) return readonly(self, value);
        throw new PyException("AttributeError", "attribute 'unused_data' of '_bz2.BZ2Decompressor' objects is not writable");
    }
}
