// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.JAVA_BYTE;

import java.lang.foreign.MemorySegment;
import java.lang.ref.Cleaner;
import java.lang.ref.Reference;
import java.util.Iterator;
import java.util.NoSuchElementException;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicLong;

/**
 * One block of raw memory behind a {@code _pyjvm_rawffi} instance (N6 plan 1.5, Memory): its address, its size, whether
 * it is owned, and what a borrowed block keeps alive. It is the source of the writable {@code memoryview} of a raw
 * instance ({@link PyWritableBytes}).
 *
 * <ul>
 * <li>An <b>owned</b> block comes from {@code pyjvm_ffi_alloc} (zeroed). It is freed exactly once: by {@link #free}, or
 * by the shared daemon {@link Cleaner} once this object is unreachable (a view of it keeps it reachable). The Cleaner
 * action is an {@link Owned} cell holding only the address and the freed flag, never this object; {@code free} and
 * the Cleaner race on one {@code compareAndSet}. Any access after the free raises
 * {@code RuntimeError("_pyjvm_rawffi: use of freed memory")} instead of touching the memory.</li>
 * <li>A <b>borrowed</b> block ({@code fromaddress}) is memory owned by someone else. It cannot be checked: as in
 * CPython, a wrong address ends the process.</li>
 * </ul>
 * All access goes through one unbounded segment with the {@code *_UNALIGNED} layouts in native byte order
 * ({@link CtypesCodes}).
 */
final class CtypesMem implements PyWritableBytes {
    /** Every address, for reads and writes by address (FFM bounds checks cannot apply to raw C memory). */
    static final MemorySegment ALL = MemorySegment.NULL.reinterpret(Long.MAX_VALUE);

    private static final Cleaner CLEANER = Cleaner.create(r -> {
        Thread t = new Thread(r, "pyjvm-ctypes-cleaner");
        t.setDaemon(true);
        return t;
    });
    /** Owned blocks allocated and not yet freed (the test hook {@code _live_blocks()}): a counter, not a list. */
    private static final AtomicLong LIVE = new AtomicLong();

    /** The Cleaner action of an owned block: the address cell and the freed flag, nothing else. */
    private static final class Owned implements Runnable {
        final AtomicBoolean freed = new AtomicBoolean();
        volatile long address;
        Owned(long address) { this.address = address; }
        @Override public void run() {
            if (!freed.compareAndSet(false, true)) return;
            long a;
            synchronized (this) { a = address; address = 0; }
            CtypesNative.free(a);
            LIVE.decrementAndGet();
        }
    }

    private final Owned owned;            // null for a borrowed block
    private final long borrowed;          // the address of a borrowed block
    private final Cleaner.Cleanable cleanable;
    private volatile long size;
    /** The bytes an owned block always has at least (allocate's {@code minimum}; resize keeps it); 0 if borrowed. */
    private final long floor;
    /** What a borrowed block keeps alive (the instance whose memory it views), or null. */
    final Object keep;

    private CtypesMem(Owned owned, long borrowed, long size, long floor, Object keep) {
        this.owned = owned;
        this.borrowed = borrowed;
        this.size = size;
        this.floor = floor;
        this.keep = keep;
        this.cleanable = owned == null ? null : CLEANER.register(this, owned);
    }

    /**
     * A new owned, zeroed block of {@code size} bytes; at least {@code minimum} bytes are allocated (the result slot
     * of a call is written with 8 bytes even for a smaller type, PyPy's {@code adjust_return_size}).
     */
    static CtypesMem allocate(long size, long minimum) {
        if (size < 0) throw new PyException("ValueError", "negative size");
        long n = Math.max(size, minimum);
        long p = CtypesNative.alloc(n);
        LIVE.incrementAndGet();
        return new CtypesMem(new Owned(p), 0, size, Math.max(minimum, 0), null);
    }

    /** A borrowed view of {@code size} bytes at {@code address}, keeping {@code keep} alive. */
    static CtypesMem borrow(long address, long size, Object keep) {
        if (size < 0) throw new PyException("ValueError", "negative size");
        return new CtypesMem(null, address, size, 0, keep);
    }

    static long liveBlocks() { return LIVE.get(); }

    /**
     * Also frees this owned block once {@code owner} is unreachable: the Cleaner action holds the address cell only,
     * never {@code owner} or this object (a {@code bytes} argument's copy lives as long as the bytes object).
     */
    void freeWith(Object owner) {
        if (owned == null) throw new IllegalStateException("_pyjvm_rawffi: a borrowed block has no owner");
        CLEANER.register(owner, owned);
    }

    boolean owned() { return owned != null; }

    /** The block's address; a RuntimeError once an owned block was freed. */
    long address() {
        if (owned == null) return borrowed;
        long a = owned.address;
        if (a == 0 || owned.freed.get()) throw freedError();
        return a;
    }

    /** The address without the freed check ({@code buffer} of a freed instance reads 0, as PyPy's NULL pointer). */
    long rawAddress() { return owned == null ? borrowed : owned.address; }

    boolean freed() { return owned != null && owned.freed.get(); }

    long size() { return size; }

    static PyException freedError() { return new PyException("RuntimeError", "_pyjvm_rawffi: use of freed memory"); }

    /** Frees an owned block now; a second call does nothing. A borrowed block cannot be freed. */
    void free() {
        if (owned == null) throw new PyException("RuntimeError", "_pyjvm_rawffi: cannot free memory this object does not own");
        cleanable.clean();   // runs Owned.run at most once; the Cleaner never runs it again
    }

    /**
     * Gives an owned block {@code newSize} bytes: a new zeroed block (never fewer than the floor), the old contents
     * copied (up to the smaller allocation), the old block freed. Views keep reading through this object, so they see
     * the new address.
     */
    void resize(long newSize) {
        if (owned == null) throw new PyException("ValueError", "Memory cannot be resized because this object doesn't own it");
        synchronized (owned) {
            try {
                long old = address();
                long p = CtypesNative.alloc(Math.max(Math.max(newSize, floor), 8));
                MemorySegment.copy(ALL, old, ALL, p, Math.min(Math.max(size, floor), Math.max(newSize, floor)));
                owned.address = p;
                CtypesNative.free(old);
                size = newSize;
            } finally {
                Reference.reachabilityFence(this);
            }
        }
    }

    // ---- PyWritableBytes (the source of memoryview(raw)) --------------------------------------------------------------

    @Override public int byteSize() {
        long n = size;
        if (n > Integer.MAX_VALUE) throw new PyException("OverflowError", "raw memory block too large for a memoryview");
        return (int) n;
    }

    private long at(int index) {
        if (index < 0 || index >= size) throw new PyException("IndexError", "index out of range");
        return address() + index;
    }

    // Every raw access fences this object afterwards: once address() is read nothing else uses it, so without the fence
    // the JIT may treat it as unreachable and the Cleaner may free the block while the access is still running.

    @Override public int unsignedAt(int index) {
        try { return ALL.get(JAVA_BYTE, at(index)) & 0xFF; }
        finally { Reference.reachabilityFence(this); }
    }

    @Override public void setUnsigned(int index, int value) {
        if (value < 0 || value > 255) throw new PyException("ValueError", "byte must be in range(0, 256)");
        try { ALL.set(JAVA_BYTE, at(index), (byte) value); }
        finally { Reference.reachabilityFence(this); }
    }

    @Override public byte[] toByteArray() {
        int n = byteSize();
        byte[] out = new byte[n];
        try { if (n > 0) MemorySegment.copy(ALL, JAVA_BYTE, address(), out, 0, n); }
        finally { Reference.reachabilityFence(this); }
        return out;
    }

    @Override public Iterator<Object> iterator() {
        return new Iterator<>() {
            int i = 0;
            @Override public boolean hasNext() { return i < byteSize(); }
            @Override public Object next() {
                if (!hasNext()) throw new NoSuchElementException();
                return (long) unsignedAt(i++);
            }
        };
    }
}
