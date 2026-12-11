// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.JAVA_BYTE;

import java.lang.foreign.Arena;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.VarHandle;
import java.math.BigInteger;
import java.util.Arrays;
import java.util.Iterator;

/**
 * Storage and element conversion of an {@code array.array}: the elements live in a little-endian byte buffer
 * (the layout {@code tobytes()} exposes), so slicing, concatenation, {@code frombytes} and buffer sharing are plain
 * byte copies.  Element values are converted on access exactly as CPython's array module does, including its
 * per-typecode overflow messages.
 */
final class ArrayData implements PyWritableBytes {   // Q1 T3: a memoryview of an array is writable, as CPython's
    final char tc;          // typecode; 'F' stands for 'Zf' and 'D' for 'Zd'
    final int isz;          // itemsize
    /**
     * The storage: a Java byte array, until {@code buffer_info()} hands out the address of the elements; from then on
     * (for the life of the array) a native block, so that the address is real memory that C code and
     * {@code ctypes.from_address} read and write, and both sides see each other's writes, as with CPython's
     * {@code ob_item} (N6 ctypes ticket 21). All access goes through the methods below.
     *
     * <p>One field holds either kind, so a reader that reads it once into a local never sees a half-made switch (the
     * runtime has no GIL); it is volatile so a native block is seen with the contents copied into it. Q1b T8: a write
     * that races with the switch to native storage is not lost (see {@link #landed}); a write racing with a resize may
     * still be, as with any other resize.
     */
    private volatile Object store;   // byte[] or MemorySegment; never null
    /** Q1b T8: set while {@link #address} copies the heap bytes to the native block (under the monitor). */
    private volatile boolean moving;
    int n;

    private static final byte[] EMPTY = new byte[0];

    ArrayData(char tc) {
        this.tc = tc;
        this.isz = sizeOf(tc);
        this.store = EMPTY;
    }

    // ---- storage ---------------------------------------------------------------------------------------------
    private static MemorySegment seg(Object s) { return s instanceof byte[] h ? MemorySegment.ofArray(h) : (MemorySegment) s; }

    /** The allocated size of the storage in bytes (CPython's {@code allocated * itemsize}). */
    int capacity() { Object s = store; return s instanceof byte[] h ? h.length : (int) ((MemorySegment) s).byteSize(); }

    private byte at(int off) { Object s = store; return s instanceof byte[] h ? h[off] : ((MemorySegment) s).get(JAVA_BYTE, off); }

    /**
     * Q1b T8: whether a write just made into the heap array {@code h} is in the live storage. The one-time switch to
     * native storage ({@link #address}) sets {@link #moving}, fences, copies, publishes the block and clears the flag;
     * a heap write fences after the write and then reads the flag and the store (Dekker's pattern): either the copy sees
     * the write, or this returns false and the caller repeats the write under the monitor, where the switch is complete.
     * The fast path (no switch going on) costs a fence and two volatile reads, no lock.
     */
    private boolean landed(byte[] h) {
        VarHandle.fullFence();
        return !moving && store == h;
    }

    private void put(int off, byte v) {
        Object s = store;
        if (s instanceof byte[] h) {
            h[off] = v;
            if (landed(h)) return;
            synchronized (this) { putLive(off, v); }
        } else ((MemorySegment) s).set(JAVA_BYTE, off, v);
    }

    /** Q1b T8: repeats a byte write into the current storage (the caller holds the monitor); a storage that shrank meanwhile has no such byte. */
    private void putLive(int off, byte v) {
        Object t = store;
        if (off >= capacity()) return;
        if (t instanceof byte[] g) g[off] = v; else ((MemorySegment) t).set(JAVA_BYTE, off, v);
    }

    /** Copies {@code len} bytes from {@code src} at {@code srcOff} to {@code dst} at {@code dstOff}; the ranges may overlap (one array). */
    static void copy(ArrayData src, int srcOff, ArrayData dst, int dstOff, int len) {
        if (len <= 0) return;
        Object d = dst.store;
        if (d instanceof byte[]) {
            synchronized (dst) {   // Q1b T8: a bulk copy into heap storage is one step against the switch to native (address())
                copyNow(src, srcOff, dst, dstOff, len);
            }
        } else copyNow(src, srcOff, dst, dstOff, len);
    }

    private static void copyNow(ArrayData src, int srcOff, ArrayData dst, int dstOff, int len) {
        Object s = src.store, d = dst.store;
        if (s instanceof byte[] sh && d instanceof byte[] dh) System.arraycopy(sh, srcOff, dh, dstOff, len);
        else MemorySegment.copy(seg(s), srcOff, seg(d), dstOff, len);
    }

    /** Moves {@code len} bytes inside this array (overlap allowed). */
    void move(int from, int to, int len) { copy(this, from, this, to, len); }

    /** A copy of the bytes {@code [from, to)} of the storage. */
    byte[] bytes(int from, int to) {
        Object s = store;
        if (s instanceof byte[] h) return Arrays.copyOfRange(h, from, to);
        byte[] out = new byte[to - from];
        if (out.length > 0) MemorySegment.copy((MemorySegment) s, JAVA_BYTE, from, out, 0, out.length);
        return out;
    }

    /** Writes {@code len} bytes of {@code src} from {@code srcOff} into the storage at {@code off}. */
    void write(byte[] src, int srcOff, int off, int len) {
        if (len <= 0) return;
        Object s = store;
        if (s instanceof byte[] h) {
            System.arraycopy(src, srcOff, h, off, len);
            if (landed(h)) return;   // Q1b T8: see landed(); repeated into the storage the switch left
            synchronized (this) {
                Object t = store;
                if (off + len > capacity()) return;   // the storage shrank meanwhile
                if (t instanceof byte[] g) System.arraycopy(src, srcOff, g, off, len);
                else MemorySegment.copy(src, srcOff, (MemorySegment) t, JAVA_BYTE, off, len);
            }
        } else MemorySegment.copy(src, srcOff, (MemorySegment) s, JAVA_BYTE, off, len);
    }

    /** Makes {@code data} the whole storage (the capacity becomes its length); a native array stays native. {@code n} is not changed. */
    void setContents(byte[] data) {
        if (store instanceof byte[]) { store = data; return; }
        MemorySegment s = allocateNative(data.length);
        if (data.length > 0) MemorySegment.copy(data, 0, s, JAVA_BYTE, 0, data.length);
        store = s;
    }

    /** Empties the array and drops its storage (CPython's {@code array_resize(0)} frees {@code ob_item}). */
    void reset() { setContents(EMPTY); n = 0; }

    /**
     * The address of the elements ({@code buffer_info()[0]}): 0 for an array that never had storage (CPython's NULL
     * {@code ob_item}); otherwise the storage moves to a native block first (once). As in CPython, the block stays
     * when the array keeps its size or shrinks, and moves only when the array grows past its capacity.
     */
    long address() {
        Object s = store;
        if (s instanceof byte[]) {
            synchronized (this) {   // one switch, even when two threads ask at once
                s = store;
                if (s instanceof byte[] h) {
                    if (h.length == 0) return 0L;
                    MemorySegment m = allocateNative(h.length);
                    moving = true;          // Q1b T8: a heap write from now on repeats itself under the monitor (landed())
                    VarHandle.fullFence();  // ... or is seen by the copy below
                    MemorySegment.copy(h, 0, m, JAVA_BYTE, 0, h.length);
                    store = s = m;
                    moving = false;
                }
            }
        }
        return ((MemorySegment) s).address();
    }

    /** A zeroed native block of {@code size} bytes, 16-byte aligned (as malloc), freed when it is no longer reachable. */
    private static MemorySegment allocateNative(int size) {
        return Arena.ofAuto().allocate(size, 16);
    }

    /** Windows x64 (LLP64): C long is 4 bytes and wchar_t is 2 (UTF-16 code units). */
    static final boolean WIN = ImportSupport.WINDOWS;

    static int sizeOf(char tc) {
        return switch (tc) {
            case 'b', 'B' -> 1;
            case 'h', 'H', 'e' -> 2;
            case 'u' -> WIN ? 2 : 4;
            case 'i', 'I', 'f', 'w' -> 4;
            case 'l', 'L' -> WIN ? 4 : 8;
            case 'q', 'Q', 'd', 'F' -> 8;
            case 'D' -> 16;
            default -> 0;
        };
    }

    /** The typecode as Python spells it ('Zf' / 'Zd' for the complex ones). */
    String code() { return tc == 'F' ? "Zf" : tc == 'D' ? "Zd" : oneChar(tc); }

    private static final String[] LATIN1 = new String[256];
    static { for (int c = 0; c < 256; c++) LATIN1[c] = String.valueOf((char) c).intern(); }

    /** Q1b T7: CPython caches the one-character Latin-1 strings, so a pickler memoizes them (the same object each time). */
    static String oneChar(int c) { return c < 256 ? LATIN1[c] : String.valueOf((char) c); }

    boolean unicode() { return tc == 'u' || tc == 'w'; }

    // ---- exports (Q1 T4) ---------------------------------------------------------------------------------------
    /**
     * The buffer exports of this array: one record per {@code memoryview(a)} or {@code a.__buffer__()}, shared by the views
     * derived from it, closed when the last of them is released. Held weakly: pyJVM has no reference counts, so an export
     * whose views were all dropped without {@code release()} ends when the collector clears it. Null while the array has
     * never been exported (or every export has ended), so a resize of an unexported array costs one volatile read.
     *
     * <p>Guarded by {@code this}, which also makes a new export (with its length snapshot, PyMemoryView.ofArray) and every
     * resize (the export check and the change of {@code n} and the bytes) one step each, so a view never sees the array's
     * length change while it lives (the runtime has no GIL). No Python code runs while it is held: a resize converts its
     * arguments and items first, then calls {@link #prepareResize}, then takes the monitor.
     */
    private volatile java.util.ArrayList<Export> exports;

    /** One export, held weakly: live while its record is reachable and not every view of it is released. */
    private static final class Export extends java.lang.ref.WeakReference<PyMemoryView.Managed> {
        Export(PyMemoryView.Managed m) { super(m); }
        boolean live() { PyMemoryView.Managed m = get(); return m != null && !m.closed; }
    }

    /** Records a new export (purging the ended ones first, so an array viewed in a loop keeps a short list). Callers hold the monitor. */
    synchronized void register(PyMemoryView.Managed m) {
        purge();   // empties to null when nothing remains
        if (exports == null) exports = new java.util.ArrayList<>();
        exports.add(new Export(m));
    }

    /** Drops the ended exports (released, or cleared by the collector); true when one remains. */
    private synchronized boolean purge() {
        java.util.ArrayList<Export> list = exports;
        if (list == null) return false;
        list.removeIf(e -> !e.live());
        if (list.isEmpty()) { exports = null; return false; }
        return true;
    }

    /**
     * The collection a resize needs, run before it reads the length or an index: whenever an unreleased export remains,
     * one {@code System.gc()} clears the records of views nobody can reach any more (pyJVM has no reference counts), so
     * a resize never raises BufferError without a fresh collection just before its check (owner's decision for T4:
     * always collect first). It runs no Python code (no finalizer or weakref callback is delivered here) and holds no
     * lock. Cost: one collection per refused resize, or per resize after a view was dropped without release() (about
     * 4-8 ms on a small heap, more on a big one). Under -XX:+DisableExplicitGC the call does nothing, and a dropped
     * view keeps the array locked until something else collects.
     */
    void prepareResize() {
        if (exports == null || !purge()) return;
        System.gc();
        purge();
    }

    private static PyException resizeError() { return new PyException("BufferError", "cannot resize an array that is exporting buffers"); }

    /**
     * CPython's array_resize check: a change of the number of items while a buffer is exported is a BufferError. Called
     * holding the monitor, after {@link #prepareResize}; it never collects.
     */
    synchronized void checkResize(long newItems) { if (newItems != n && purge()) throw resizeError(); }

    /** The slice-assignment rule (a deletion, an empty or a different-length replacement): a BufferError whenever exported. */
    synchronized void checkResizeAlways() { if (purge()) throw resizeError(); }

    /** Whether converting {@code v} to an item runs no Python code (no {@code __index__} or {@code __float__}). */
    private static boolean plain(Object v) {
        return v instanceof Long || v instanceof Double || v instanceof String || v instanceof BigInteger || v instanceof Boolean || v instanceof PyComplex;
    }

    /** {@code v} converted to one item, in a one-item array (its TypeError or OverflowError first; any {@code __index__} runs here, once). */
    ArrayData item(Object v) {
        ArrayData one = new ArrayData(tc);
        one.append(v);
        return one;
    }

    /** Appends the item of a one-item array made by {@link #item}. Callers hold the monitor and checked the resize. */
    void appendOne(ArrayData one) {
        ensure(n + 1);
        copy(one, 0, this, n * isz, isz);
        n++;
    }

    /**
     * The item of an {@code append}, {@code insert} or {@code extend}, as CPython's ins1 converts it: once to check it
     * (its TypeError wins over the BufferError), then, after the export check, again to store it, so an {@code __index__}
     * runs twice as in CPython (the lane venvs agree). Both conversions run outside the monitor. A plain value converts
     * with no Python code and no side effect: null, the caller converts it under the monitor.
     */
    ArrayData itemForResize(Object v) {
        if (plain(v)) return null;
        item(v);
        prepareResize();
        checkResizeAlways();   // a one-item insertion always changes the size
        return item(v);
    }

    /** {@code append} and {@code extend}'s item (see {@link #itemForResize}); the check and the append are one step under the monitor. */
    void appendItem(Object v) {
        ArrayData one = itemForResize(v);
        prepareResize();
        synchronized (this) {
            if (one == null && exports != null) one = item(v);   // a plain value: its TypeError before the BufferError
            checkResize(n + 1L);
            if (one != null) appendOne(one); else append(v);
        }
    }

    // ---- PyByteSequence ------------------------------------------------------------------------------------
    public int byteSize() { return n * isz; }
    public int unsignedAt(int index) {
        if (index < 0 || index >= n * isz) throw new IndexOutOfBoundsException("index out of range");   // a view outlives a shrink of its array
        return at(index) & 0xff;
    }
    /** Q1 T3: stores one byte of the elements (through a memoryview of the array); the storage may be native, see {@link #put}. */
    public void setUnsigned(int index, int value) {
        if (index < 0 || index >= n * isz) throw new IndexOutOfBoundsException("index out of range");
        put(index, (byte) value);
    }
    public byte[] toByteArray() { return bytes(0, n * isz); }
    public Iterator<Object> iterator() {
        return new Iterator<>() {
            int i = 0;
            public boolean hasNext() { return i < n * isz; }
            public Object next() { return (long) (at(i++) & 0xff); }
        };
    }

    /** Swaps the bytes at {@code i} and {@code j} (byteswap). */
    void swapBytes(int i, int j) { byte t = at(i); put(i, at(j)); put(j, t); }

    // ---- sizing ----------------------------------------------------------------------------------------------
    void ensure(int items) {
        long need = (long) items * isz;
        if (need > Integer.MAX_VALUE - 16) throw new PyException("MemoryError", "");
        int cap = capacity();
        if (need <= cap) return;
        int newCap = (int) Math.max(need, Math.min(Integer.MAX_VALUE - 16, (long) cap * 3 / 2 + 16));
        Object s = store;
        if (s instanceof byte[] h) { store = Arrays.copyOf(h, newCap); return; }
        MemorySegment m = allocateNative(newCap);
        MemorySegment.copy((MemorySegment) s, 0, m, 0, cap);
        store = m;
    }

    void setLength(int items) {
        if (items > n) {
            ensure(items);
            Object s = store;
            if (s instanceof byte[] h) Arrays.fill(h, n * isz, items * isz, (byte) 0);
            else ((MemorySegment) s).asSlice(n * isz, (long) (items - n) * isz).fill((byte) 0);
        }
        n = items;
    }

    ArrayData copyOf() {
        ArrayData c = new ArrayData(tc);
        c.store = bytes(0, n * isz);
        c.n = n;
        return c;
    }

    // ---- raw little-endian access ----------------------------------------------------------------------------
    long raw(int index, int size) {
        return rawAt(index * isz, size);
    }

    void putRaw(int index, int off, int size, long v) {
        int base = index * isz + off;
        Object s = store;
        if (s instanceof byte[] h) {   // Q1b T8: one landed() check for the whole item, see put
            long w = v;
            for (int k = 0; k < size; k++) { h[base + k] = (byte) w; w >>>= 8; }
            if (landed(h)) return;
            synchronized (this) { for (int k = 0; k < size; k++) { putLive(base + k, (byte) v); v >>>= 8; } }
            return;
        }
        for (int k = 0; k < size; k++) { put(base + k, (byte) v); v >>>= 8; }
    }

    // ---- element access --------------------------------------------------------------------------------------
    Object get(int i) {
        switch (tc) {
            case 'b': return (long) at(i);
            case 'B': return (long) (at(i) & 0xff);
            case 'h': return (long) (short) raw(i, 2);
            case 'H': return raw(i, 2);
            case 'i': return (long) (int) raw(i, 4);
            case 'I': return raw(i, 4);
            case 'l': return isz == 4 ? (long) (int) raw(i, 4) : raw(i, 8);
            case 'q': return raw(i, 8);
            case 'L': if (isz == 4) return raw(i, 4);
            // fall through
            case 'Q': {
                long v = raw(i, 8);
                return v >= 0 ? (Object) v : PyRuntime.compact(new BigInteger(Long.toUnsignedString(v)));
            }
            case 'f': return (double) Float.intBitsToFloat((int) raw(i, 4));
            case 'd': return Double.longBitsToDouble(raw(i, 8));
            case 'e': return StructModule.halfValue((int) raw(i, 2));
            case 'u': if (isz == 2) return oneChar((char) raw(i, 2));
            // fall through
            case 'w': { int cp = (int) raw(i, 4); return cp < 256 ? oneChar(cp) : new String(new int[]{cp}, 0, 1); }
            case 'F': {
                int base = i * isz;
                return new PyComplex((double) Float.intBitsToFloat((int) rawAt(base, 4)), (double) Float.intBitsToFloat((int) rawAt(base + 4, 4)));
            }
            default: {
                int base = i * isz;
                return new PyComplex(Double.longBitsToDouble(rawAt(base, 8)), Double.longBitsToDouble(rawAt(base + 8, 8)));
            }
        }
    }

    private long rawAt(int base, int size) {
        long v = 0;
        for (int k = size - 1; k >= 0; k--) v = (v << 8) | (at(base + k) & 0xff);
        return v;
    }

    /** Store an already validated element. */
    void set(int i, Object value) {
        Object v = NativeSubclass.unwrap(value);
        switch (tc) {
            case 'f': putRaw(i, 0, 4, Float.floatToRawIntBits((float) toDouble(v))); return;
            case 'd': putRaw(i, 0, 8, Double.doubleToRawLongBits(toDouble(v))); return;
            case 'e': putRaw(i, 0, 2, StructModule.halfBits(toDouble(v))); return;
            case 'u': case 'w': putRaw(i, 0, isz, codePoint(v)); return;
            case 'F': case 'D': {
                double re, im;
                if (v instanceof PyComplex c) { re = c.real; im = c.imag; }
                else { re = toDouble(v); im = 0.0; }
                if (tc == 'F') { putRaw(i, 0, 4, Float.floatToRawIntBits((float) re)); putRaw(i, 4, 4, Float.floatToRawIntBits((float) im)); }
                else { putRaw(i, 0, 8, Double.doubleToRawLongBits(re)); putRaw(i, 8, 8, Double.doubleToRawLongBits(im)); }
                return;
            }
            default: putRaw(i, 0, isz, toLong(v));
        }
    }

    void append(Object v) {
        ensure(n + 1);
        n++;
        try { set(n - 1, v); } catch (RuntimeException e) { n--; throw e; }
    }

    // ---- conversions -----------------------------------------------------------------------------------------
    private static final BigInteger LONG_MIN = BigInteger.valueOf(Long.MIN_VALUE), LONG_MAX = BigInteger.valueOf(Long.MAX_VALUE);
    private static final BigInteger U64_MAX = BigInteger.ONE.shiftLeft(64).subtract(BigInteger.ONE);
    private static final BigInteger CLONG_MIN = WIN ? BigInteger.valueOf(Integer.MIN_VALUE) : LONG_MIN;
    private static final BigInteger CLONG_MAX = WIN ? BigInteger.valueOf(Integer.MAX_VALUE) : LONG_MAX;
    private static final BigInteger CULONG_MAX = WIN ? BigInteger.valueOf(0xffffffffL) : U64_MAX;

    private static PyException overflow(String msg) { return new PyException("OverflowError", msg); }

    private long asCLong(BigInteger b) {
        if (b.compareTo(CLONG_MIN) < 0 || b.compareTo(CLONG_MAX) > 0) throw overflow("Python int too large to convert to C long");
        return b.longValue();
    }

    private static BigInteger asInteger(Object v) {
        if (PyRuntime.isIntLike(v)) return PyRuntime.bigInt(v);
        return BuiltinsExtra.rangeIndex(v);
    }

    private long toLong(Object v) {
        BigInteger b = asInteger(v);
        switch (tc) {
            case 'b': {
                long x = asCLong(b);
                if (x < -32768) throw overflow("signed short integer is less than minimum");
                if (x > 32767) throw overflow("signed short integer is greater than maximum");
                if (x < -128) throw overflow("signed char is less than minimum");
                if (x > 127) throw overflow("signed char is greater than maximum");
                return x;
            }
            case 'B': {
                long x = asCLong(b);
                if (x < 0) throw overflow("unsigned byte integer is less than minimum");
                if (x > 255) throw overflow("unsigned byte integer is greater than maximum");
                return x;
            }
            case 'h': {
                long x = asCLong(b);
                if (x < -32768) throw overflow("signed short integer is less than minimum");
                if (x > 32767) throw overflow("signed short integer is greater than maximum");
                return x;
            }
            case 'H': {
                long x = asInt(b);
                if (x < 0) throw overflow("unsigned short is less than minimum");
                if (x > 65535) throw overflow("unsigned short is greater than maximum");
                return x;
            }
            case 'i': return asInt(b);
            case 'I': {
                long x = asUnsigned(b);
                if (Long.compareUnsigned(x, 0xffffffffL) > 0) throw overflow("unsigned int is greater than maximum");
                return x;
            }
            case 'l': return asCLong(b);
            case 'L': return asUnsigned(b);
            case 'q': {
                if (b.compareTo(LONG_MIN) < 0 || b.compareTo(LONG_MAX) > 0) throw overflow("int too big to convert");
                return b.longValue();
            }
            default: {
                if (b.signum() < 0) throw overflow("can't convert negative int to unsigned");
                if (b.compareTo(U64_MAX) > 0) throw overflow("int too big to convert");
                return b.longValue();
            }
        }
    }

    private long asInt(BigInteger b) {
        long x = asCLong(b);
        if (x < Integer.MIN_VALUE) throw overflow("signed integer is less than minimum");
        if (x > Integer.MAX_VALUE) throw overflow("signed integer is greater than maximum");
        return x;
    }

    private static long asUnsigned(BigInteger b) {
        if (b.signum() < 0) throw overflow("can't convert negative value to unsigned int");
        if (b.compareTo(CULONG_MAX) > 0) throw overflow("Python int too large to convert to C unsigned long");
        return b.longValue();
    }

    static double toDouble(Object v) {
        if (v instanceof Double d) return d;
        if (v instanceof Boolean b) return b ? 1.0 : 0.0;
        if (v instanceof Long l) return l.doubleValue();
        if (v instanceof BigInteger b) {
            double d = b.doubleValue();
            if (Double.isInfinite(d)) throw overflow("int too large to convert to float");
            return d;
        }
        if (v instanceof PyInstance pi && (pi.cls.lookupMethod("__float__") != null || pi.cls.lookupMethod("__index__") != null)) return (Double) PyRuntime.float_(v);
        throw new PyException("TypeError", "must be real number, not " + PyRuntime.typeName(v));
    }

    private int codePoint(Object v) {
        if (v instanceof String s) {
            int len = s.codePointCount(0, s.length());
            if (len == 1) {
                int cp = s.codePointAt(0);
                if (isz == 2 && cp > 0xffff) {
                    if (!LangVersion.atLeast(3, 14)) throw new PyException("TypeError", "array item must be unicode character");
                    throw new PyException("TypeError", "string " + PyRuntime.ascii_(s) + " cannot be converted to a single wchar_t character");
                }
                return cp;
            }
            if (!LangVersion.atLeast(3, 14)) throw new PyException("TypeError", "array item must be unicode character");
            throw new PyException("TypeError", "array item must be a unicode character, not a string of length " + len);
        }
        if (!LangVersion.atLeast(3, 14)) throw new PyException("TypeError", "array item must be unicode character");
        throw new PyException("TypeError", "array item must be a unicode character, not " + PyRuntime.typeName(v));
    }
}
