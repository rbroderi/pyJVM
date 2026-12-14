// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.JAVA_LONG;
import static java.lang.foreign.ValueLayout.JAVA_LONG_UNALIGNED;
import static java.lang.foreign.ValueLayout.JAVA_SHORT_UNALIGNED;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.lang.invoke.MethodHandles;
import java.lang.ref.Cleaner;
import java.lang.ref.Reference;
import java.lang.ref.WeakReference;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;

/**
 * Callbacks for {@code _ctypes} (N6 ticket 8, plan 1.5 "Callbacks"; PyPy's {@code pypy/module/_rawffi/callback.py},
 * CPython's {@code callbacks.c} of v3.15.2).
 *
 * <p>{@code CallbackPtr(callable, argshapes, resshape, flags=FUNCFLAG_CDECL, report=None)} makes a libffi closure whose
 * code address C may call. {@code argshapes} are letters or {@code (structure_shape, 1)}; {@code resshape} is a letter,
 * {@code None} (void) or a structure shape (a pyJVM extension beside PyPy's letters). {@code report} (a pyJVM
 * extension) is the object named in the unraisable message, by default {@code callable}. Instances have {@code buffer}
 * (the code address; 0 after {@code free()}), {@code byptr()} (a length-1 {@code 'P'} array holding it) and
 * {@code free()}; as a pointer argument the instance passes its code address (PyPy's {@code W_DataInstance}).
 *
 * <p>Arguments reach the callable as follows. A structure argument is a copy in a new owned (autofree) structure
 * instance, as CPython's {@code callbacks.c} copies it, so it stays valid after the callback returns. Every other
 * argument is the address of its slot (an int, as PyPy passes it; the vendored package reads the value with
 * {@code from_address}), valid only while the callback runs.
 *
 * <p>The upcall. One FFM upcall stub for the process, {@code void (cif, ret, args, id)}, made once in
 * {@code Arena.global()} at the first {@code CallbackPtr} (double-checked under a lock, so two threads cannot both make
 * it). The pointer arguments are declared {@code JAVA_LONG}, not {@code ADDRESS}: same registers on x86-64, and no
 * {@code MemorySegment} is allocated before the stub body's {@code try} begins, so not even an
 * {@code OutOfMemoryError} can escape into C. The helper's trampoline swaps errno / the last error by the closure's
 * flags around the upcall (plan 1.10 C2: no Java code touches either). The body catches every {@code Throwable}: the
 * id lookup, a missing id, the argument conversion, the call (including {@code StackOverflowError} and
 * {@code OutOfMemoryError}), the result conversion and the report itself. On any failure the result slot is zeroed
 * (CPython leaves it uninitialised; plan 1.5) and the exception goes to {@code sys.unraisablehook} with the lane's
 * text of {@code callbacks.c} followed by {@code repr(report)}, and {@code object} None. A {@code StackOverflowError}
 * raised by the frame entry of the stub method itself, before any of its code runs, is the one thing no Java code can
 * catch.
 *
 * <p>Threads (Q1c C1). C may call a closure on a thread it made itself, so creating the first {@code CallbackPtr} puts
 * the process into multi-threaded mode for good ({@link SyncSupport#MT}, set in {@link #make}). A call on such a
 * foreign thread gets its per-thread state for the call only (see {@link #dispatch}).
 *
 * <p>Results are stored as libffi's closure contract asks: an integer narrower than {@code ffi_arg} fills the whole
 * 8-byte {@code ffi_arg}, sign-extended for the signed libffi types and zero-extended for the unsigned ones
 * ({@code callbacks.c} {@code narrow_res}); a {@code float} as 4 bytes; a structure result is a raw structure instance
 * of the declared size and alignment, copied.
 *
 * <p>Lifetime. {@code id -> entry} lives in a concurrent map through a weak reference (PyPy's
 * {@code RWeakValueDictionary}): the entry (callable, shapes, report object) is held strongly only by its
 * {@code CallbackPtr}, so a callable that refers to its own callback does not keep it alive. A closure is freed by
 * {@code free()} or by the Cleaner once the {@code CallbackPtr} is unreachable, exactly once; the Cleaner action holds
 * the id and the closure address only, and it removes the map entry before {@code pyjvm_ffi_closure_free}, so a call
 * that arrives late finds no entry and returns zero. The cif comes from the call engine's cache, which never frees a
 * cif, so it outlives every closure. <b>Freeing a callback (or dropping the last reference to it) while C may still
 * call it, including during a call of that same closure on another thread, is the caller's error, as in CPython: the
 * freed code may crash the process.</b> Keep the {@code CallbackPtr} (or the object holding it) referenced for as long
 * as C holds its address.
 */
final class CtypesCallback {
    private CtypesCallback() {}

    private static final String MODULE = "_pyjvm_rawffi";
    private static final MemorySegment ALL = CtypesMem.ALL;
    /** {@code void upcall(ffi_cif *cif, void *ret, void **args, uint64_t id)}, pointers as 64-bit integers. */
    private static final FunctionDescriptor UPCALL = FunctionDescriptor.ofVoid(JAVA_LONG, JAVA_LONG, JAVA_LONG, JAVA_LONG);
    // ffi.h: ffi_cif {abi, nargs, arg_types, rtype, ...} has rtype at offset 16; ffi_type {size, alignment, type} has type at 10
    private static final long CIF_RTYPE = 16, TYPE_TYPE = 10;
    private static final int FFI_TYPE_VOID = 0, FFI_TYPE_STRUCT = 13;

    static PyClass callbackClass;

    /** What a call needs; reached from {@link #MAP} through a weak reference and held strongly by its {@link Cb}. */
    static final class Entry {
        final Object callable;
        final Object report;
        final Object[] args;   // per argument: a Code, or a Structure shape object
        final Object res;      // null (void), a Code, or a Structure shape object

        Entry(Object callable, Object report, Object[] args, Object res) {
            this.callable = callable;
            this.report = report;
            this.args = args;
            this.res = res;
        }
    }

    private static final ConcurrentHashMap<Long, WeakReference<Entry>> MAP = new ConcurrentHashMap<>();
    private static final AtomicLong IDS = new AtomicLong();
    /** Closures made and not yet freed (the test hook {@code _live_closures()}). */
    private static final AtomicLong LIVE = new AtomicLong();
    private static final Cleaner CLEANER = Cleaner.create(r -> {
        Thread t = new Thread(r, "pyjvm-ctypes-callback-cleaner");
        t.setDaemon(true);
        return t;
    });
    private static final Object STUB_LOCK = new Object();
    private static volatile MemorySegment stub;

    /** The Cleaner action of a closure: its id and native handle, never the {@code CallbackPtr}. */
    private record Closure(long id, long closure) implements Runnable {
        @Override public void run() {
            MAP.remove(id);   // first: from now on a late call finds no entry and writes zero
            try { CtypesNative.closureFree.invokeExact(closure); } catch (Throwable t) { throw CtypesNative.rethrow(t); }
            LIVE.decrementAndGet();
        }
    }

    /** The state of a {@code CallbackPtr}. */
    static final class Cb implements CtypesRawArray.Raw {
        final long id, cif, code;
        final Entry entry;
        /** The code address as a borrowed block (a pointer argument), keeping this object reachable while it is used. */
        private final CtypesMem mem;
        private Cleaner.Cleanable cleanable;
        private volatile boolean freed;

        Cb(long id, long cif, long code, Entry entry) {
            this.id = id;
            this.cif = cif;
            this.code = code;
            this.entry = entry;
            this.mem = CtypesMem.borrow(code, 0, this);
        }

        @Override public CtypesMem mem() {
            if (freed) throw freedError();
            return mem;
        }
    }

    private static PyException freedError() { return new PyException("RuntimeError", "_pyjvm_rawffi: use of a freed callback"); }

    static synchronized void install(PyModule m) {
        if (callbackClass == null) {
            Class<?> c = CtypesCallback.class;
            PyClass k = NativeTypes.define(MODULE, "CallbackPtr", null);
            PyRuntime.classAddMethodEx(k, "__new__", c, "cbNew", "static", "", "cls,callable,argshapes,resshape,flags,report", "", null, null,
                    NativeTypes.defaults("flags", (long) CtypesCall.CDECL, "report", null), "<native>", 0L);
            PyRuntime.classAddAttr(k, "__new__", k.methods.get("__new__").function);
            NativeTypes.method(k, c, "free", "free", "self");
            NativeTypes.method(k, c, "byptr", "byptr", "self");
            PyRuntime.classAddProperty(k, "buffer", c.getName(), "buffer", null);
            NativeTypes.noPickle(k, false);
            NativeTypes.finish(k);
            NativeTypes.seal(k);
            callbackClass = k;
        }
        m.attrs.put("CallbackPtr", callbackClass);
        NativeTypes.fn(m, "_live_closures", (a, k) -> {
            CtypesRawModule.args("_live_closures", a, k, new String[0], new Object[0]);
            return LIVE.get();
        });
        NativeTypes.fn(m, "_callback_map_size", (a, k) -> {
            CtypesRawModule.args("_callback_map_size", a, k, new String[0], new Object[0]);
            return (long) MAP.size();
        });
        NativeTypes.fn(m, "_invoke_upcall", (a, k) -> {
            Object[] v = CtypesRawModule.args("_invoke_upcall", a, k, new String[]{"callback", "ret", "args"},
                    new Object[]{CtypesRawModule.REQUIRED, CtypesRawModule.REQUIRED, CtypesRawModule.REQUIRED});
            invokeUpcall(v[0], CtypesCodes.truncate(v[1]), CtypesCodes.truncate(v[2]));
            return null;
        });
        // test hooks (Q1c C1): SyncSupport.MT, and the number of threads holding a frame stack
        NativeTypes.fn(m, "_multi_threaded", (a, k) -> {
            CtypesRawModule.args("_multi_threaded", a, k, new String[0], new Object[0]);
            return SyncSupport.MT;
        });
        NativeTypes.fn(m, "_thread_states", (a, k) -> {
            CtypesRawModule.args("_thread_states", a, k, new String[0], new Object[0]);
            return (long) PyRuntime.FRAME_STACKS.size();
        });
    }

    /**
     * The test hook {@code _invoke_upcall(callback, ret, args)}: runs the stub's target on this thread exactly as the
     * trampoline would (without the errno swap), so a test can read the whole result slot afterwards (the
     * {@code ffi_arg} widening, the zeroing). A freed callback's id is no longer in the map: the slot is zeroed.
     */
    private static void invokeUpcall(Object self, long ret, long args) {
        Cb c = cb(self);
        upcall(c.cif, ret, args, c.id);
    }

    // ---- CallbackPtr ----------------------------------------------------------------------------------------------

    /** A shape: a letter (its Code), or {@code (structure_shape, n)} / a structure shape (the shape object). */
    private static Object spec(Object o) {
        if (o instanceof String letter) {
            CtypesCodes.Code code = CtypesCodes.find(letter);
            if (code == null) throw new PyException("ValueError", "Unknown type letter " + letter);
            return code;
        }
        if (o instanceof PyTuple t && t.items.size() == 2) o = t.items.get(0);
        if (o instanceof PyInstance p && p.slotValues.get(NativeTypes.STATE) instanceof CtypesRawStruct.StructShape) return p;
        throw new PyException("TypeError", "expected a type letter or a (Structure, 1) tuple, got " + PyRuntime.typeName(o));
    }

    private static long ffi(Object spec, List<Object> keep) {
        return spec instanceof CtypesCodes.Code c ? CtypesRawStruct.ffiType(c.ffi()) : CtypesRawStruct.ffiTypeOf(spec, keep);
    }

    /** {@code CallbackPtr(callable, argshapes, resshape, flags=FUNCFLAG_CDECL, report=None)}. */
    public static Object cbNew(Object cls, Object callable, Object argshapes, Object resshape, Object flags, Object report) {
        ArrayList<Object> specs = new ArrayList<>();
        for (Object o : PyRuntime.iterable(argshapes)) specs.add(spec(o));
        int n = specs.size();
        CtypesCallArgs.checkCount(n);
        Object res = resshape == null ? null : spec(resshape);
        int f = (int) CtypesCodes.truncate(flags);
        ArrayList<Object> keep = new ArrayList<>();
        long[] atypes = new long[n];
        for (int i = 0; i < n; i++) atypes[i] = ffi(specs.get(i), keep);
        long rtype = res == null ? CtypesRawStruct.ffiType(CtypesCodes.FFI_VOID) : ffi(res, keep);
        CtypesCallArgs.Cif cif = CtypesCallArgs.cif(rtype, atypes, -1, keep);
        Entry e = new Entry(callable, report == null ? callable : report, specs.toArray(), res);
        return NativeTypes.newInstance(callbackClass, make(cif, e, CtypesCallArgs.callFlags(f)));
    }

    /**
     * {@code pyjvm_ffi_closure_new} on the global stub; the map entry exists before C can know the code address.
     *
     * <p>First of all the process enters multi-threaded mode (Q1c C1): from now on C may call this closure on a thread
     * Python did not start, at any time, so every container must take its lock. The flag is set here, by the running
     * Python thread, before any code address exists that C could call, so no unlocked container operation is in
     * flight when a foreign thread first arrives (the rule {@link SyncSupport} states for {@code _thread}). It is never
     * cleared: the runtime cannot know that C will not call again.
     */
    private static Cb make(CtypesCallArgs.Cif cif, Entry e, int flags) {
        SyncSupport.enterMultiThreaded();
        MemorySegment s = stub();
        long id = IDS.incrementAndGet();
        MAP.put(id, new WeakReference<>(e));
        long closure = 0;
        try (Arena arena = Arena.ofConfined()) {
            MemorySegment out = arena.allocate(JAVA_LONG);
            closure = (long) CtypesNative.closureNew.invokeExact(cif.address(), s, id, flags, out.address());
            if (closure == 0) throw new PyException("MemoryError", null);
            LIVE.incrementAndGet();
            Cb cb = new Cb(id, cif.address(), out.get(JAVA_LONG, 0), e);
            cb.cleanable = CLEANER.register(cb, new Closure(id, closure));
            closure = 0;   // owned by the Cleaner now
            return cb;
        } catch (Throwable t) {
            MAP.remove(id);
            if (closure != 0) {
                try { CtypesNative.closureFree.invokeExact(closure); } catch (Throwable ignored) { /* already failing */ }
                LIVE.decrementAndGet();
            }
            throw CtypesNative.rethrow(t);
        } finally {
            Reference.reachabilityFence(cif);
        }
    }

    /** The process-wide upcall stub, made exactly once. */
    private static MemorySegment stub() {
        MemorySegment s = stub;
        if (s != null) return s;
        synchronized (STUB_LOCK) {
            if (stub == null) {
                MethodHandle target;
                try {
                    target = MethodHandles.lookup().findStatic(CtypesCallback.class, "upcall", UPCALL.toMethodType());
                } catch (ReflectiveOperationException e) {
                    throw new IllegalStateException("_pyjvm_rawffi: callback upcall", e);
                }
                stub = Linker.nativeLinker().upcallStub(target, UPCALL, Arena.global());
            }
            return stub;
        }
    }

    private static Cb cb(Object self) { return NativeTypes.state(self, Cb.class, MODULE + ".CallbackPtr"); }

    /** {@code free()}: the map entry, then the closure; a second call does nothing. */
    public static Object free(Object self) {
        Cb c = cb(self);
        c.freed = true;
        c.cleanable.clean();   // runs Closure.run at most once; the Cleaner never runs it again
        return null;
    }

    /** {@code buffer}: the code address C calls; 0 once freed. */
    public static Object buffer(Object self) {
        Cb c = cb(self);
        return c.freed ? 0L : CtypesCodes.unsigned64(c.code);
    }

    /** {@code byptr()}: a new length-1 {@code 'P'} array holding the code address (it keeps this callback alive). */
    public static Object byptr(Object self) {
        Cb c = cb(self);
        if (c.freed) throw freedError();
        PyInstance p = CtypesRawArray.letterShape("P");
        PyInstance result = CtypesRawArray.allocate(p, (CtypesRawArray.Shape) p.slotValues.get(NativeTypes.STATE), 1, false);
        CtypesRawArray.Inst r = CtypesRawArray.inst(result);
        try { CtypesCodes.storeInt(8, r.mem.address(), c.code); }
        finally { Reference.reachabilityFence(r.mem); }
        r.keepAlive = self;
        return result;
    }

    // ---- the upcall ---------------------------------------------------------------------------------------------------

    /** The stub's target. Nothing leaves it: every failure ends with a zeroed result slot. */
    private static void upcall(long cif, long ret, long args, long id) {
        try {
            if (!SyncSupport.MT) SyncSupport.enterMultiThreaded();   // never taken: make() has set it (C1)
            dispatch(cif, ret, args, id);
        } catch (Throwable t) {
            try { zero(cif, ret); } catch (Throwable ignored) { /* nothing is left to do inside an upcall */ }
        }
    }

    /**
     * A call on a thread Python did not start (one made by C) and that runs no Python code below this call: no
     * {@code _thread} body, not the main thread, and an empty frame stack. Its per-thread state (the frame stack, the
     * tracing state) is made for the call and dropped after it, so {@code PyRuntime.FRAME_STACKS} keeps no entry per C
     * thread that ever called back. A nested callback on the same thread sees the outer one's frames and leaves the
     * cleanup to it.
     */
    private static void dispatch(long cif, long ret, long args, long id) {
        Thread me = Thread.currentThread();
        if (me == ThreadModule.MAIN || ThreadModule.isPythonThread() || !PyRuntime.LOGICAL_FRAMES.get().isEmpty()) {
            call(cif, ret, args, id);
            return;
        }
        Tracing.touch();
        try {
            call(cif, ret, args, id);
        } finally {
            SyncSupport.threadExit();
        }
    }

    private static void call(long cif, long ret, long args, long id) {
        WeakReference<Entry> ref = MAP.get(id);
        Entry e = ref == null ? null : ref.get();
        if (e == null) {   // freed (or collected) while C still had the code address: the caller's error, as in CPython
            zero(cif, ret);
            return;
        }
        ArrayList<Object> a = new ArrayList<>(e.args.length);
        int i = 0;
        try {
            for (; i < e.args.length; i++) a.add(argument(e.args[i], ALL.get(JAVA_LONG_UNALIGNED, args + 8L * i)));
        } catch (Throwable t) {
            fail(cif, ret, e, "Exception ignored while creating argument " + i + " for ctypes callback function", t);
            return;
        }
        Object result;
        try {
            result = PyRuntime.callFunction(e.callable, a, new LinkedHashMap<Object, Object>());
        } catch (Throwable t) {
            fail(cif, ret, e, LangVersion.atLeast(3, 14) ? "Exception ignored while calling ctypes callback function"
                    : "Exception ignored on calling ctypes callback function", t);
            return;
        }
        if (e.res == null) return;
        try {
            store(e.res, ret, result);
        } catch (Throwable t) {
            fail(cif, ret, e, LangVersion.atLeast(3, 14) ? "Exception ignored while converting result of ctypes callback function"
                    : "Exception ignored on converting result of ctypes callback function", t);
        }
    }

    /**
     * Argument {@code p} (the address of the argument's value). A structure is copied into a new owned instance, freed
     * by the Cleaner (CPython's {@code callbacks.c} memcpys it into a new object), so it stays valid after the callback
     * returns. Any other argument is passed as the address of its slot.
     */
    private static Object argument(Object spec, long p) {
        if (spec instanceof PyInstance shapeObj) {
            Object copy = CtypesRawStruct.shapeCall(shapeObj, 1L);
            CtypesRawStruct.Inst s = (CtypesRawStruct.Inst) ((PyInstance) copy).slotValues.get(NativeTypes.STATE);
            try { MemorySegment.copy(ALL, p, ALL, s.mem.address(), s.shape.size); }
            finally { Reference.reachabilityFence(s.mem); }
            return copy;
        }
        return CtypesCodes.unsigned64(p);
    }

    /** The slot zeroed, then the report; never throws. */
    private static void fail(long cif, long ret, Entry e, String text, Throwable t) {
        try { zero(cif, ret); } catch (Throwable ignored) { /* the report still runs */ }
        try { report(text, e.report, t); } catch (Throwable ignored) { /* best effort, as PyErr_FormatUnraisable */ }
    }

    private static void report(String text, Object obj, Throwable t) {
        String r;
        try { r = PyRuntime.pyRepr(obj); } catch (RuntimeException x) { r = "<object repr() failed>"; }
        WeakrefDelivery.unraisable(text + " " + r, null, toPy(t));
    }

    private static PyException toPy(Throwable t) {
        if (t instanceof PyException p) return p;
        if (t instanceof StackOverflowError) return new PyException("RecursionError", "maximum recursion depth exceeded");
        if (t instanceof OutOfMemoryError) return new PyException("MemoryError", null);
        return ExceptionGroupSupport.throwableFor(PyRuntime.exceptionInstance(t));
    }

    /** Zeroes the result slot: the size of the cif's result type (a whole {@code ffi_arg} at least for scalars). */
    private static void zero(long cif, long ret) {
        if (cif == 0 || ret == 0) return;
        long rtype = ALL.get(JAVA_LONG_UNALIGNED, cif + CIF_RTYPE);
        int type = ALL.get(JAVA_SHORT_UNALIGNED, rtype + TYPE_TYPE) & 0xFFFF;
        if (type == FFI_TYPE_VOID) return;
        long size = ALL.get(JAVA_LONG_UNALIGNED, rtype);
        ALL.asSlice(ret, type == FFI_TYPE_STRUCT ? size : Math.max(size, 8)).fill((byte) 0);
    }

    /** Stores the callable's result: converted first (this may run Python code), then written. */
    private static void store(Object res, long ret, Object v) {
        if (res instanceof PyInstance shapeObj) {
            storeStruct((CtypesRawStruct.StructShape) shapeObj.slotValues.get(NativeTypes.STATE), ret, v);
            return;
        }
        CtypesCodes.Code c = (CtypesCodes.Code) res;
        Object converted = CtypesCodes.convert(c, v);
        if (converted instanceof Long l) ALL.set(JAVA_LONG_UNALIGNED, ret, widen(c.ffi(), l));
        else CtypesCodes.write(c, ret, converted);
    }

    /** libffi's {@code ffi_arg} widening of an integer result ({@code callbacks.c} {@code narrow_res}). */
    static long widen(int ffi, long v) {
        return switch (ffi) {
            case CtypesCodes.FFI_SINT8 -> (byte) v;
            case CtypesCodes.FFI_UINT8 -> v & 0xFFL;
            case CtypesCodes.FFI_SINT16 -> (short) v;
            case CtypesCodes.FFI_UINT16 -> v & 0xFFFFL;
            case CtypesCodes.FFI_SINT32 -> (int) v;
            case CtypesCodes.FFI_UINT32 -> v & 0xFFFFFFFFL;
            default -> v;
        };
    }

    /** A structure result: a raw structure instance of the declared size and alignment, copied into the slot. */
    private static void storeStruct(CtypesRawStruct.StructShape want, long ret, Object v) {
        if (!(v instanceof PyInstance p && p.slotValues.get(NativeTypes.STATE) instanceof CtypesRawStruct.Inst s)) {
            throw new PyException("TypeError", "expected StructureInstance, got " + PyRuntime.typeName(v) + " object");
        }
        if (s.shape.size != want.size || s.shape.alignment != want.alignment) {
            throw new PyException("TypeError", "expected a structure of size " + want.size + " and alignment " + want.alignment
                    + ", got instead size " + s.shape.size + " and alignment " + s.shape.alignment);
        }
        try { MemorySegment.copy(ALL, s.mem.address(), ALL, ret, want.size); }
        finally { Reference.reachabilityFence(s.mem); }
    }
}
