// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_DOUBLE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.MemoryLayout;
import java.lang.foreign.MemorySegment;
import java.lang.foreign.StructLayout;
import java.lang.invoke.MethodHandle;
import java.lang.invoke.MethodHandles;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.Function;
import pyjvm315.runtime.ExtSignature.Scalar;

/**
 * The pyJVM extension ABI v0.1 on the runtime side (design D5, D6; R2-02): the {@code PjApi} table and its upcall stubs,
 * the handles, the pending error, and the handle-path call.
 *
 * <p>{@code rust/pyjvm-sys} is the ABI's only definition; every struct here is one {@link MemoryLayout} built to match
 * it (the fixture {@code pyjvm_abifix} reports its compiler's sizes and the tests compare them).
 *
 * <p>Rules this class keeps:
 * <ul>
 * <li>The table and every stub live in {@link Arena#global()} and are made once, on first use.
 * <li>Every upcall target ends in {@code catch (Throwable)}: an exception that escapes an FFM upcall stub ends the JVM.
 *     A {@code PyException} becomes the pending error, a {@code StackOverflowError} a {@code RecursionError}, anything
 *     else a {@code SystemError} naming the Java class; the entry then returns its error value (0 for a handle, -1 for
 *     a status).
 * <li>A local handle is {@code (serial << 32) | (index + 1)} of the {@link Frame} of one extension call, bound with
 *     {@link #FRAME} around the downcall; a global one has the top bit set and lives in {@link #GLOBALS} until
 *     {@code global_drop}. Every entry checks every handle it is given: another frame's, a finished frame's, a dropped
 *     one, an unknown global or 0 is {@code SystemError: stale or foreign pyJVM handle}, and no object is touched.
 * <li>The pending error belongs to the frame (so to the thread and the call): empty on entry, read and cleared when the
 *     downcall returns. An API call on a thread with no frame bound records
 *     {@code SystemError: pyJVM extension API called outside an extension call} in a per-thread slot (read only by the
 *     probe) and returns the error value.
 * </ul>
 */
final class ExtAbi {
    private ExtAbi() {}

    static final int ABI_MAJOR = 0, ABI_MINOR = 1;
    /** The first id given to a module's own exception class. */
    static final int FIRST_OWN_ID = 4096;
    static final long GLOBAL_BIT = 1L << 63;

    /** The frame of the extension call running on this thread. */
    static final ScopedValue<Frame> FRAME = ScopedValue.newInstance();
    /** Incremented by every upcall (entry of the API table). */
    static final AtomicLong UPCALLS = new AtomicLong();

    private static final AtomicLong FRAMES = new AtomicLong();
    private static final AtomicLong SERIALS = new AtomicLong();
    private static final AtomicLong GLOBAL_IDS = new AtomicLong();
    private static final ConcurrentHashMap<Long, Object> GLOBALS = new ConcurrentHashMap<>();
    /** Stands in for None in {@link #GLOBALS} (which cannot hold null). */
    private static final Object NONE = new Object();
    /** A local handle after {@code handle_drop}. */
    private static final Object DROPPED = new Object();
    private static final ThreadLocal<PyException> OUTSIDE = new ThreadLocal<>();
    private static final ConcurrentHashMap<Integer, PyClass> OWN = new ConcurrentHashMap<>();
    private static final AtomicInteger NEXT_OWN = new AtomicInteger(FIRST_OWN_ID);

    static final String STALE = "stale or foreign pyJVM handle";
    static final String OUTSIDE_TEXT = "pyJVM extension API called outside an extension call";

    // ---- layouts (rust/pyjvm-sys) -------------------------------------------------------------------------------------

    static final StructLayout BUF = MemoryLayout.structLayout(ADDRESS.withName("ptr"), JAVA_LONG.withName("len"), JAVA_LONG.withName("cap"));
    static final StructLayout FUNCTION_DEF = MemoryLayout.structLayout(ADDRESS.withName("name"), ADDRESS.withName("signature"),
        ADDRESS.withName("doc"), JAVA_INT.withName("flags"), MemoryLayout.paddingLayout(4), ADDRESS.withName("ptr"));
    static final StructLayout EXCEPTION_DEF = MemoryLayout.structLayout(ADDRESS.withName("name"), JAVA_INT.withName("base"),
        MemoryLayout.paddingLayout(4), ADDRESS.withName("doc"), ADDRESS.withName("id_slot"));
    static final StructLayout MODULE_DEF = MemoryLayout.structLayout(JAVA_INT.withName("abi_major"), JAVA_INT.withName("abi_minor"),
        ADDRESS.withName("name"), ADDRESS.withName("doc"), ADDRESS.withName("version"), JAVA_LONG.withName("n_functions"),
        ADDRESS.withName("functions"), JAVA_LONG.withName("n_exceptions"), ADDRESS.withName("exceptions"), ADDRESS.withName("free_buf"));

    /** One entry of {@code PjApi}: bit i of {@code handles} is set when parameter i is a handle. */
    record Entry(String name, FunctionDescriptor fd, int handles) {}

    private static final MemoryLayout H = JAVA_LONG, P = ADDRESS, L = JAVA_LONG, I = JAVA_INT;

    /** The entries in ABI order (append-only). */
    static final List<Entry> ENTRIES = List.of(
        new Entry("err_set", FunctionDescriptor.ofVoid(I, P, L), 0),
        new Entry("err_set_os", FunctionDescriptor.ofVoid(I, I, P, L), 0),
        new Entry("err_set_object", FunctionDescriptor.of(I, H), 1),
        new Entry("err_occurred", FunctionDescriptor.of(I), 0),
        new Entry("err_fetch", FunctionDescriptor.of(H), 0),
        new Entry("err_clear", FunctionDescriptor.ofVoid(), 0),
        new Entry("handle_dup", FunctionDescriptor.of(H, H), 1),
        new Entry("handle_drop", FunctionDescriptor.ofVoid(H), 1),
        new Entry("global_new", FunctionDescriptor.of(H, H), 1),
        new Entry("global_drop", FunctionDescriptor.ofVoid(H), 1),
        new Entry("none", FunctionDescriptor.of(H), 0),
        new Entry("bool_new", FunctionDescriptor.of(H, JAVA_BYTE), 0),
        new Entry("int_from_i64", FunctionDescriptor.of(H, L), 0),
        new Entry("int_from_u64", FunctionDescriptor.of(H, L), 0),
        new Entry("float_new", FunctionDescriptor.of(H, JAVA_DOUBLE), 0),
        new Entry("str_new", FunctionDescriptor.of(H, P, L), 0),
        new Entry("bytes_new", FunctionDescriptor.of(H, P, L), 0),
        new Entry("int_as_i64", FunctionDescriptor.of(I, H, P), 1),
        new Entry("int_as_u64", FunctionDescriptor.of(I, H, P), 1),
        new Entry("float_as_f64", FunctionDescriptor.of(I, H, P), 1),
        new Entry("is_true", FunctionDescriptor.of(I, H), 1),
        new Entry("str_as_utf8", FunctionDescriptor.of(I, H, P), 1),
        new Entry("bytes_as", FunctionDescriptor.of(I, H, P), 1),
        new Entry("type_name", FunctionDescriptor.of(I, H, P), 1),
        new Entry("repr_of", FunctionDescriptor.of(H, H), 1),
        new Entry("str_of", FunctionDescriptor.of(H, H), 1),
        new Entry("getattr", FunctionDescriptor.of(H, H, P, L), 1),
        new Entry("setattr", FunctionDescriptor.of(I, H, P, L, H), 1 | 8),
        new Entry("call", FunctionDescriptor.of(H, H, P, L), 1),
        new Entry("len", FunctionDescriptor.of(I, H, P), 1),
        new Entry("getitem_index", FunctionDescriptor.of(H, H, L), 1),
        new Entry("list_new", FunctionDescriptor.of(H), 0),
        new Entry("list_append", FunctionDescriptor.of(I, H, H), 1 | 2),
        new Entry("tuple_new", FunctionDescriptor.of(H, P, L), 0));

    static final StructLayout API_LAYOUT = apiLayout();

    private static StructLayout apiLayout() {
        MemoryLayout[] fields = new MemoryLayout[3 + ENTRIES.size()];
        fields[0] = JAVA_LONG.withName("size");
        fields[1] = JAVA_INT.withName("abi_major");
        fields[2] = JAVA_INT.withName("abi_minor");
        for (int i = 0; i < ENTRIES.size(); i++) fields[3 + i] = ADDRESS.withName(ENTRIES.get(i).name());
        return MemoryLayout.structLayout(fields);
    }

    static long offset(StructLayout layout, String field) {
        return layout.byteOffset(MemoryLayout.PathElement.groupElement(field));
    }

    private static final Linker LINKER = Linker.nativeLinker();
    private static final MethodHandle HANDLE_CALL = LINKER.downcallHandle(FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_LONG, ADDRESS));
    private static final MethodHandle INIT_CALL = LINKER.downcallHandle(FunctionDescriptor.of(ADDRESS, ADDRESS));

    /** The table, made on first use (holder idiom: once per process, thread-safe). */
    private static final class Api {
        static final MemorySegment TABLE = build();

        private static MemorySegment build() {
            MemorySegment t = Arena.global().allocate(API_LAYOUT);
            t.set(JAVA_LONG, offset(API_LAYOUT, "size"), API_LAYOUT.byteSize());
            t.set(JAVA_INT, offset(API_LAYOUT, "abi_major"), ABI_MAJOR);
            t.set(JAVA_INT, offset(API_LAYOUT, "abi_minor"), ABI_MINOR);
            MethodHandles.Lookup lookup = MethodHandles.lookup();
            for (Entry e : ENTRIES) {
                MethodHandle target;
                try {
                    target = lookup.findStatic(ExtAbi.class, e.name(), e.fd().toMethodType());
                } catch (ReflectiveOperationException x) {
                    throw new IllegalStateException("pyJVM extension API entry " + e.name(), x);
                }
                t.set(ADDRESS, offset(API_LAYOUT, e.name()), LINKER.upcallStub(target, e.fd(), Arena.global()));
            }
            return t;
        }
    }

    static MemorySegment api() { return Api.TABLE; }

    // ---- frames and handles -------------------------------------------------------------------------------------------

    /** The state of one extension call: its local handles, its arena (buffers handed to the extension), its pending error. */
    static final class Frame {
        /** 1 to 2^31 - 1, so a local handle never has the top bit set and is never 0. */
        final long serial = SERIALS.getAndIncrement() % 0x7FFF_FFFFL + 1;
        final ArrayList<Object> locals = new ArrayList<>();
        private Arena arena;
        PyException pending;
        boolean closed;

        Frame() { FRAMES.incrementAndGet(); }

        long add(Object o) {
            locals.add(o);
            return (serial << 32) | locals.size();
        }

        Arena arena() {
            if (arena == null) arena = Arena.ofConfined();
            return arena;
        }

        void close() {
            if (closed) return;
            closed = true;
            locals.clear();
            pending = null;
            try {
                if (arena != null) arena.close();
            } finally {
                FRAMES.decrementAndGet();
            }
        }
    }

    static long framesOpen() { return FRAMES.get(); }

    static int liveGlobals() { return GLOBALS.size(); }

    /** Runs {@code body} with a new frame bound; the frame is closed on every path. */
    static <T> T inFrame(Function<Frame, T> body) {
        Frame f = new Frame();
        try {
            return ScopedValue.where(FRAME, f).call(() -> body.apply(f));
        } finally {
            f.close();
        }
    }

    /** The probe's view of the per-thread slot of {@link #OUTSIDE_TEXT}; the slot is cleared. */
    static PyException takeOutside() {
        PyException p = OUTSIDE.get();
        OUTSIDE.remove();
        return p;
    }

    static int registerException(PyClass cls) {
        int id = NEXT_OWN.getAndIncrement();
        OWN.put(id, cls);
        return id;
    }

    /** Thrown inside an entry when no frame is bound; never leaves this class. */
    private static final class Outside extends RuntimeException {
        static final Outside INSTANCE = new Outside();
        private Outside() { super(OUTSIDE_TEXT, null, false, false); }
    }

    private static Frame enter() {
        UPCALLS.incrementAndGet();
        if (!FRAME.isBound()) throw Outside.INSTANCE;
        Frame f = FRAME.get();
        if (f.closed) throw Outside.INSTANCE;
        return f;
    }

    private static PyException systemError(String text) { return new PyException("SystemError", text); }

    private static Object obj(Frame f, long h) {
        if (h < 0) {
            Object o = GLOBALS.get(h);
            if (o == null) throw systemError(STALE);
            return o == NONE ? null : o;
        }
        if ((h >>> 32) != f.serial) throw systemError(STALE);
        long idx = (h & 0xFFFF_FFFFL) - 1;
        if (idx < 0 || idx >= f.locals.size()) throw systemError(STALE);
        Object o = f.locals.get((int) idx);
        if (o == DROPPED) throw systemError(STALE);
        return o;
    }

    /** The pending error for a failure inside an entry. Never throws. */
    private static void pend(Throwable t) {
        try {
            if (t instanceof Outside) {
                OUTSIDE.set(systemError(OUTSIDE_TEXT));
                return;
            }
            PyException p;
            String mapped = t instanceof PyException ? null : PyRuntime.pythonExceptionType(t);
            if (t instanceof PyException e) p = e;
            else if (t instanceof MemFault m) p = systemError(m.getCause().getClass().getName() + ": " + m.getCause().getMessage());
            else if (t instanceof StackOverflowError) p = new PyException("RecursionError", "maximum recursion depth exceeded");
            // the Java exceptions the runtime itself raises as Python ones (a TypeError is an IllegalArgumentException):
            // the same exception Python code would see
            else if (t instanceof RuntimeException && !"RuntimeError".equals(mapped)) p = new PyException(mapped, PyRuntime.exceptionValue(t));
            else p = systemError("pyJVM extension API: " + t.getClass().getName() + (t.getMessage() == null ? "" : ": " + t.getMessage()));
            FRAME.get().pending = p;
        } catch (Throwable last) {
            try {
                System.err.println("pyjvm: cannot record an error inside an extension API call: " + t + " / " + last);
            } catch (Throwable ignored) {
                // nothing is left to do inside an upcall: the stub must not throw
            }
        }
    }

    private static long failH(Throwable t) { pend(t); return 0L; }

    private static int failI(Throwable t) { pend(t); return -1; }

    // ---- native memory helpers ----------------------------------------------------------------------------------------

    private static final long MAX_LEN = Integer.MAX_VALUE - 8;

    /**
     * A failure of ExtAbi's own native-memory access (a segment read or write through a pointer the extension gave):
     * {@link #pend} makes it {@code SystemError: <exception class>: <message>}, never the runtime's Python mapping.
     */
    private static final class MemFault extends RuntimeException {
        MemFault(RuntimeException cause) { super(cause.getMessage(), cause, false, false); }
    }

    private static RuntimeException fault(RuntimeException e) { return e instanceof PyException ? e : new MemFault(e); }

    private static void putLong(MemorySegment out, long v) {
        MemorySegment c = cell(out, 8);
        try { c.set(JAVA_LONG, 0, v); } catch (RuntimeException e) { throw fault(e); }
    }

    private static void putDouble(MemorySegment out, double v) {
        MemorySegment c = cell(out, 8);
        try { c.set(JAVA_DOUBLE, 0, v); } catch (RuntimeException e) { throw fault(e); }
    }

    private static byte[] bytesAt(MemorySegment ptr, long len) {
        if (len == 0) return new byte[0];
        if (len < 0 || len > MAX_LEN) throw systemError("pyJVM extension API: length " + Long.toUnsignedString(len) + " is too large");
        if (ptr.address() == 0) throw systemError("pyJVM extension API: null pointer with length " + len);
        try { return ptr.reinterpret(len).toArray(JAVA_BYTE); } catch (RuntimeException e) { throw fault(e); }
    }

    private static MemorySegment cell(MemorySegment out, long size) {
        if (out.address() == 0) throw systemError("pyJVM extension API: null output pointer");
        try { return out.reinterpret(size); } catch (RuntimeException e) { throw fault(e); }
    }

    /** A runtime-owned buffer in the frame's arena (at least one byte, so the pointer is never null). */
    private static void writeBuf(Frame f, MemorySegment out, byte[] data) {
        MemorySegment o = cell(out, BUF.byteSize());
        MemorySegment mem = f.arena().allocate(Math.max(1, data.length));
        if (data.length > 0) mem.copyFrom(MemorySegment.ofArray(data));
        try {
            o.set(ADDRESS, offset(BUF, "ptr"), mem);
            o.set(JAVA_LONG, offset(BUF, "len"), (long) data.length);
            o.set(JAVA_LONG, offset(BUF, "cap"), 0L);
        } catch (RuntimeException e) {
            throw fault(e);
        }
    }

    private static String utf8(byte[] b) { return CodecsCore.decodeUtf8(b, "strict", true, new int[1]); }

    private static List<Object> handles(Frame f, MemorySegment ptr, long n) {
        List<Object> out = new ArrayList<>();
        if (n == 0) return out;
        if (n < 0 || n > (1 << 24)) throw systemError("pyJVM extension API: " + Long.toUnsignedString(n) + " handles is too many");
        if (ptr.address() == 0) throw systemError("pyJVM extension API: null handle array with length " + n);
        long[] hs;
        try { hs = ptr.reinterpret(n * 8).toArray(JAVA_LONG); } catch (RuntimeException e) { throw fault(e); }
        for (long h : hs) out.add(obj(f, h));
        return out;
    }

    // ---- the entries (upcall targets; each one ends in catch (Throwable)) --------------------------------------------

    private static PyException ofKind(int kind, String msg) {
        if (kind >= 1 && kind <= ExtDescriptor.BASES.size()) return new PyException(ExtDescriptor.BASES.get(kind - 1), msg);
        PyClass own = OWN.get(kind);
        if (own != null) return PyRuntime.userException(PyRuntime.instantiate(own, new Object[]{msg}));
        return systemError("extension raised unknown exception kind " + Integer.toUnsignedString(kind));
    }

    static void err_set(int kind, MemorySegment msg, long len) {
        try {
            Frame f = enter();
            f.pending = ofKind(kind, utf8(bytesAt(msg, len)));
        } catch (Throwable t) { pend(t); }
    }

    static void err_set_os(int kind, int errno, MemorySegment msg, long len) {
        try {
            Frame f = enter();
            String text = utf8(bytesAt(msg, len));
            if (kind < 21 || kind > 30) {
                f.pending = systemError("extension raised kind " + Integer.toUnsignedString(kind)
                    + " through err_set_os, which takes an OSError kind (21 to 30)");
                return;
            }
            String type = kind == 21 ? ErrnoModule.osErrorType(errno) : ExtDescriptor.BASES.get(kind - 1);
            Map<String, Object> attrs = new LinkedHashMap<>();
            attrs.put("errno", (long) errno);
            attrs.put("strerror", text);
            attrs.put("filename", null);
            f.pending = new PyException(type, new PyExcArgs(NativeTypes.tuple((long) errno, text), null, attrs));
        } catch (Throwable t) { pend(t); }
    }

    private static boolean isException(Object o) {
        return o instanceof PyException || o instanceof PyExceptionValue
            || o instanceof PyInstance i && i.cls.exceptionBase != null
            || o instanceof PyClass c && c.exceptionBase != null
            || o instanceof PyBuiltinType b && PyRuntime.exceptionIsSubclass(b.name, "BaseException");
    }

    static int err_set_object(long h) {
        try {
            Frame f = enter();
            Object o = obj(f, h);
            boolean ok = isException(o);
            try {
                PyRuntime.raiseObject(o);
                throw systemError("err_set_object(): " + PyRuntime.typeName(o) + " could not be raised");
            } catch (PyException p) {
                f.pending = p;
            }
            return ok ? 0 : -1;
        } catch (Throwable t) { return failI(t); }
    }

    static int err_occurred() {
        try {
            return enter().pending != null ? 1 : 0;
        } catch (Throwable t) { pend(t); return 1; }
    }

    static long err_fetch() {
        try {
            Frame f = enter();
            PyException p = f.pending;
            if (p == null) return 0L;
            f.pending = null;
            return f.add(PyRuntime.exceptionInstance(p));
        } catch (Throwable t) { return failH(t); }
    }

    static void err_clear() {
        try {
            enter().pending = null;
        } catch (Throwable t) { pend(t); }
    }

    static long handle_dup(long h) {
        try {
            Frame f = enter();
            return f.add(obj(f, h));
        } catch (Throwable t) { return failH(t); }
    }

    static void handle_drop(long h) {
        try {
            Frame f = enter();
            if (h < 0) {
                if (!GLOBALS.containsKey(h)) throw systemError(STALE);
                throw systemError("handle_drop() was given a global pyJVM handle; drop it with global_drop");
            }
            obj(f, h);
            f.locals.set((int) ((h & 0xFFFF_FFFFL) - 1), DROPPED);
        } catch (Throwable t) { pend(t); }
    }

    static long global_new(long h) {
        try {
            Frame f = enter();
            Object o = obj(f, h);
            long g = GLOBAL_BIT | GLOBAL_IDS.incrementAndGet();
            GLOBALS.put(g, o == null ? NONE : o);
            return g;
        } catch (Throwable t) { return failH(t); }
    }

    static void global_drop(long g) {
        try {
            enter();
            if (g >= 0 || GLOBALS.remove(g) == null) throw systemError(STALE);
        } catch (Throwable t) { pend(t); }
    }

    static long none() {
        try {
            return enter().add(null);
        } catch (Throwable t) { return failH(t); }
    }

    static long bool_new(byte v) {
        try {
            return enter().add(v != 0);
        } catch (Throwable t) { return failH(t); }
    }

    static long int_from_i64(long v) {
        try {
            return enter().add(v);
        } catch (Throwable t) { return failH(t); }
    }

    static long int_from_u64(long v) {
        try {
            return enter().add(ExtConvert.fromU64(v));
        } catch (Throwable t) { return failH(t); }
    }

    static long float_new(double v) {
        try {
            return enter().add(v);
        } catch (Throwable t) { return failH(t); }
    }

    /** Invalid UTF-8 raises the runtime decoder's {@code UnicodeDecodeError}, as CPython's {@code PyUnicode_FromStringAndSize}. */
    static long str_new(MemorySegment ptr, long len) {
        try {
            Frame f = enter();
            return f.add(utf8(bytesAt(ptr, len)));
        } catch (Throwable t) { return failH(t); }
    }

    static long bytes_new(MemorySegment ptr, long len) {
        try {
            Frame f = enter();
            return f.add(new PyBytes(bytesAt(ptr, len)));
        } catch (Throwable t) { return failH(t); }
    }

    static int int_as_i64(long h, MemorySegment out) {
        try {
            Frame f = enter();
            long v = ExtConvert.toI64(obj(f, h));
            putLong(out, v);
            return 0;
        } catch (Throwable t) { return failI(t); }
    }

    static int int_as_u64(long h, MemorySegment out) {
        try {
            Frame f = enter();
            long v = ExtConvert.toU64(obj(f, h));
            putLong(out, v);
            return 0;
        } catch (Throwable t) { return failI(t); }
    }

    static int float_as_f64(long h, MemorySegment out) {
        try {
            Frame f = enter();
            double v = ExtConvert.toF64(obj(f, h));
            putDouble(out, v);
            return 0;
        } catch (Throwable t) { return failI(t); }
    }

    static int is_true(long h) {
        try {
            Frame f = enter();
            return PyRuntime.truth(obj(f, h)) ? 1 : 0;
        } catch (Throwable t) { return failI(t); }
    }

    static int str_as_utf8(long h, MemorySegment out) {
        try {
            Frame f = enter();
            Object o = obj(f, h);
            if (!(NativeSubclass.unwrap(o) instanceof String s)) {
                throw new PyException("TypeError", "str_as_utf8() argument must be str, not " + PyRuntime.typeName(o));
            }
            writeBuf(f, out, CodecsCore.encodeUtf8(s, "strict"));
            return 0;
        } catch (Throwable t) { return failI(t); }
    }

    static int bytes_as(long h, MemorySegment out) {
        try {
            Frame f = enter();
            writeBuf(f, out, IoUtil.bytesLike(obj(f, h)));
            return 0;
        } catch (Throwable t) { return failI(t); }
    }

    static int type_name(long h, MemorySegment out) {
        try {
            Frame f = enter();
            Object name = PyRuntime.getattr(PyRuntime.typeOf(obj(f, h)), "__name__");
            writeBuf(f, out, CodecsCore.encodeUtf8((String) NativeSubclass.unwrap(name), "strict"));
            return 0;
        } catch (Throwable t) { return failI(t); }
    }

    static long repr_of(long h) {
        try {
            Frame f = enter();
            return f.add(PyRuntime.pyRepr(obj(f, h)));
        } catch (Throwable t) { return failH(t); }
    }

    static long str_of(long h) {
        try {
            Frame f = enter();
            return f.add(PyRuntime.pyStr(obj(f, h)));
        } catch (Throwable t) { return failH(t); }
    }

    static long getattr(long h, MemorySegment name, long len) {
        try {
            Frame f = enter();
            Object o = obj(f, h);
            return f.add(PyRuntime.getattr(o, utf8(bytesAt(name, len))));
        } catch (Throwable t) { return failH(t); }
    }

    static int setattr(long h, MemorySegment name, long len, long v) {
        try {
            Frame f = enter();
            Object o = obj(f, h), value = obj(f, v);
            PyRuntime.setattr(o, utf8(bytesAt(name, len)), value);
            return 0;
        } catch (Throwable t) { return failI(t); }
    }

    static long call(long callable, MemorySegment args, long nargs) {
        try {
            Frame f = enter();
            Object c = obj(f, callable);
            List<Object> list = handles(f, args, nargs);
            return f.add(PyRuntime.callFunction(c, list, new LinkedHashMap<Object, Object>()));
        } catch (Throwable t) { return failH(t); }
    }

    static int len(long h, MemorySegment out) {
        try {
            Frame f = enter();
            Object n = PyRuntime.len(obj(f, h));
            putLong(out, ((Number) n).longValue());
            return 0;
        } catch (Throwable t) { return failI(t); }
    }

    static long getitem_index(long h, long i) {
        try {
            Frame f = enter();
            return f.add(PyRuntime.getitem(obj(f, h), i));
        } catch (Throwable t) { return failH(t); }
    }

    static long list_new() {
        try {
            return enter().add(new ArrayList<Object>());
        } catch (Throwable t) { return failH(t); }
    }

    @SuppressWarnings("unchecked")
    static int list_append(long list, long item) {
        try {
            Frame f = enter();
            Object l = obj(f, list), x = obj(f, item);
            if (!(l instanceof List<?>)) throw systemError("list_append() needs a list, not " + PyRuntime.typeName(l));
            ((List<Object>) l).add(x);
            return 0;
        } catch (Throwable t) { return failI(t); }
    }

    static long tuple_new(MemorySegment items, long n) {
        try {
            Frame f = enter();
            return f.add(NativeTypes.tuple(handles(f, items, n).toArray()));
        } catch (Throwable t) { return failH(t); }
    }

    // ---- calls into the extension -------------------------------------------------------------------------------------

    private static RuntimeException rethrow(Throwable t) {
        if (t instanceof RuntimeException r) return r;
        if (t instanceof Error e) throw e;
        return new IllegalStateException(t);
    }

    /** {@code pyjvm_ext_init_<m>(api)} inside a frame (an init may set an error); {@code pending[0]} receives it. */
    static MemorySegment callInit(MemorySegment init, PyException[] pending) {
        return inFrame(f -> {
            MemorySegment r;
            try {
                r = (MemorySegment) INIT_CALL.invokeExact(init, api());
            } catch (Throwable t) {
                throw rethrow(t);
            }
            pending[0] = f.pending;
            return r;
        });
    }

    /**
     * One call of a handle-path function (design D6): each bound argument becomes a local handle (a typed parameter is
     * first converted by D7 and back, so the extension sees the normalised value), then the four outcomes of D5's error
     * rule, then the result (a typed result is converted the same way).
     */
    static Object callHandle(String qualname, ExtSignature sig, MemorySegment fn, Object[] slots) {
        return inFrame(f -> handleCall(f, qualname, sig, fn, slots));
    }

    private static Object handleCall(Frame f, String qualname, ExtSignature sig, MemorySegment fn, Object[] slots) {
        int n = slots.length;
        MemorySegment args = f.arena().allocate(JAVA_LONG, Math.max(1, n));
        for (int i = 0; i < n; i++) {
            ExtSignature.Param p = sig.params[i];
            args.setAtIndex(JAVA_LONG, i, f.add(normalise(p.type(), slots[i], sig.fname, p.name())));
        }
        MemorySegment out = f.arena().allocate(JAVA_LONG);
        int status;
        try {
            status = (int) HANDLE_CALL.invokeExact(fn, args, (long) n, out);
        } catch (Throwable t) {
            throw rethrow(t);
        }
        PyException pending = f.pending;
        f.pending = null;
        if (status != 0) {
            if (pending != null) throw pending;
            throw systemError("extension function " + qualname + " returned an error without setting an exception");
        }
        if (pending != null) {
            throw new PyException("SystemError", "extension function " + qualname + " returned a result with an exception set",
                PyRuntime.exceptionInstance(pending), null, false);
        }
        if (sig.ret == null) return null;
        long h = out.get(JAVA_LONG, 0);
        // D6: *out 0 with status 0 means None (an error for a result type that does not take None)
        if (h == 0) return result(sig.ret, null, qualname, sig.fname);
        Object r;
        try {
            r = obj(f, h);
        } catch (PyException e) {
            throw systemError("extension function " + qualname + " returned a " + STALE);
        }
        return result(sig.ret, r, qualname, sig.fname);
    }

    private static Object normalise(ExtSignature.Type t, Object v, String fname, String pname) {
        if (t.scalar() == Scalar.OBJ && !t.vec() && !t.opt()) return v;
        return ExtConvert.result(t, ExtConvert.arg(t, v, fname, pname), fname);
    }

    private static Object result(ExtSignature.Type t, Object r, String qualname, String fname) {
        if (r == null && !t.opt() && (t.scalar() != Scalar.OBJ || t.vec())) {
            throw systemError("extension function " + qualname + " returned no value for a result of type " + t.text());
        }
        try {
            return normalise(t, r, fname, "result");
        } catch (PyException e) {
            throw new PyException("SystemError", "extension function " + qualname + " returned " + PyRuntime.typeName(r)
                + ", which is not a value of its result type " + t.text(), PyRuntime.exceptionInstance(e), null, false);
        }
    }
}
