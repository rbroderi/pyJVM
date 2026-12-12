// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * PEP 688 for classes written in Python (C1 ticket 9): the one place where a native consumer asks an instance whose
 * class defines {@code __buffer__} for its buffer, and gives it back through {@code __release_buffer__}. CPython's
 * {@code slot_bf_getbuffer}/{@code slot_bf_releasebuffer}, measured on 3.13-3.15:
 * <ul>
 * <li>{@code __buffer__(flags)} is looked up on the class; its result must be a memoryview, else a TypeError (3.13, 3.14
 * "__buffer__ returned non-memoryview object"; 3.15 "M.Q.__buffer__() must return a memoryview, not T"); an exception
 * from it propagates. A view that was refused is not released.</li>
 * <li>{@code __release_buffer__(view)} is called with the view {@code __buffer__} returned, when the class defines it;
 * an exception from it goes to {@code sys.unraisablehook} as "Exception ignored in __release_buffer__ of NAME" with
 * object None, and the consumer's result stands. The view itself stays usable (see {@link #release}). Only a
 * {@code __release_buffer__} written in Python is called, as CPython's slot does.</li>
 * </ul>
 * Copy-out consumers use {@link #copy}: acquire, copy, release in a {@code finally}, so every exit releases once.
 * Pure Java, portable: no FFM and no OS reference.
 */
final class BufferProtocol {
    private BufferProtocol() {}

    /** {@code PyBUF_SIMPLE}: what most consumers ask for. */
    static final long SIMPLE = 0L;
    /** {@code PyBUF_FULL_RO}: {@code bytes()}, {@code bytearray()} and {@code memoryview()}. */
    static final long FULL_RO = 284L;

    /**
     * Bumped whenever a class's {@code __buffer__} may have changed (a class attribute {@code __buffer__} set or deleted,
     * an MRO recomputed); {@link PyClass#bufferKey} caches {@link #pyBuffer} against it.
     */
    private static final java.util.concurrent.atomic.AtomicInteger EPOCH = new java.util.concurrent.atomic.AtomicInteger(1);

    static void classChanged() { EPOCH.incrementAndGet(); }

    /**
     * True when {@code obj} is an instance whose class's {@code __buffer__} is written in Python (looked up on the class
     * only): CPython's consumers then call it, also for a bytes, bytearray or array.array subclass, so it is checked
     * before any native payload is read. The builtin {@code array.__buffer__} (ArrayMethods) does not count: an array
     * keeps its native path. Cost on the common path: an instanceof, a volatile read and a field read.
     */
    static boolean exports(Object obj) {
        return obj instanceof PyInstance p && pyBuffer(p.cls);
    }

    private static boolean pyBuffer(PyClass c) {
        int e = EPOCH.get(), k = c.bufferKey;
        if ((k >>> 1) == e) return (k & 1) != 0;
        // C3 puts a builtin base (bytes, bytearray) right after index cut, and its own __buffer__ shadows every class
        // after it: class MI(bytes, Mix) exports bytes, MI(Mix, bytes) Mix's __buffer__ (pyJVM's mro holds no builtin)
        int cut = PyRuntime.builtinMroCut(c);
        java.util.List<PyClass> mro = c.mro;
        boolean py = false;
        for (int i = 0; i < mro.size() && (cut < 0 || i <= cut); i++) {
            PyClass d = mro.get(i);
            PyMethod m = d.methods.get("__buffer__");
            if (m != null) { py = m.function == null || m.function.owner != ArrayMethods.class; break; }
            if (d.attrs.containsKey("__buffer__")) { py = true; break; }
        }
        if (c.finalized) c.bufferKey = (e << 1) | (py ? 1 : 0);   // one int write: a reader never sees half of it
        return py;
    }

    /**
     * Whether the class's {@code name} is written in Python, looked up as {@link #pyBuffer} does: CPython's slot calls
     * only such a method, so the builtin {@code array.__release_buffer__} (ArrayMethods) inherited by an array subclass
     * does not count. Off the hot path (once per release of an exported buffer).
     */
    private static boolean pyDefines(PyClass c, String name) {
        int cut = PyRuntime.builtinMroCut(c);
        java.util.List<PyClass> mro = c.mro;
        for (int i = 0; i < mro.size() && (cut < 0 || i <= cut); i++) {
            PyClass d = mro.get(i);
            PyMethod m = d.methods.get(name);
            if (m != null) return m.function == null || m.function.owner != ArrayMethods.class;
            if (d.attrs.containsKey(name)) return true;
        }
        return false;
    }

    /**
     * The view {@code type(obj).__buffer__(flags)} returns, or null when the class does not define {@code __buffer__}.
     * A released view is CPython's ValueError (measured on 3.13-3.15).
     */
    static PyMemoryView acquire(Object obj, long flags) {
        if (!exports(obj)) return null;
        Object mv = PyRuntime.callMethod(obj, "__buffer__", new Object[]{flags});
        if (mv instanceof PyMemoryView view) { view.checkReleased(); return view; }
        PyClass cls = ((PyInstance) obj).cls;
        throw new PyException("TypeError", LangVersion.atLeast(3, 15)
            ? qualifiedName(cls) + ".__buffer__() must return a memoryview, not " + PyRuntime.typeName(mv)
            : "__buffer__ returned non-memoryview object");
    }

    /** {@code PyBUF_WRITABLE}: what the {@code w*} converters of the writing consumers ask for. */
    static final long WRITABLE = 1L;

    /**
     * The view of an exporting instance for a consumer that writes into it ({@code readinto}, {@code pack_into},
     * {@code recv_into}, {@code os.readinto}): {@code type(obj).__buffer__(PyBUF_WRITABLE)}, which the caller gives back with
     * {@link #release} in a {@code finally} once it has written. Null when {@code obj} does not export, and also when
     * CPython's {@code w*} converter would refuse it: an exception from {@code __buffer__} or a result that is not a
     * memoryview, a read-only view, or a view that is not C-contiguous. The caller then raises its own
     * "must be read-write bytes-like object" TypeError. A refused view is never released, as in CPython.
     */
    static PyMemoryView acquireWritable(Object obj) {
        if (!exports(obj)) return null;
        PyMemoryView view;
        try {
            view = acquire(obj, WRITABLE);
        } catch (PyException e) {
            return null;
        }
        return view.readonly() || !view.contiguous() ? null : view;
    }

    /**
     * Gives back a view that {@link #acquire} returned for {@code obj}: {@code __release_buffer__(view)} when the class
     * defines it (an exception goes to the unraisable hook). The view itself is never released, as in CPython, where
     * the exporter may keep it and hand it out again (a view it made from another exporter gives that buffer back only
     * when CPython frees it, which pyJVM's views without reference counting never see).
     */
    static void release(Object obj, PyMemoryView view) {
        if (obj instanceof PyInstance p && pyDefines(p.cls, "__release_buffer__")) {
            view.releasing(true);   // Q1b T7: the hook's super().__release_buffer__(view) finishes this release instead of repeating it
            try {
                PyRuntime.callMethod(obj, "__release_buffer__", new Object[]{view});
            } catch (PyException e) {
                WeakrefDelivery.unraisable("Exception ignored in __release_buffer__ of " + p.cls.name, null, e);
            } finally {
                view.releasing(false);
            }
        }
    }

    /**
     * {@link NativeSubclass#unwrapArgs} for the methods of bytes and bytearray: an argument whose class gives
     * {@code __buffer__} in Python stays itself, so the method reads it through {@code __buffer__} as CPython does,
     * except for the fill byte of center/ljust/rjust, which CPython reads by type (bytes or bytearray of length 1).
     */
    static Object[] unwrapBytesArgs(String name, Object[] args) {
        for (int i = 0; i < args.length; i++) {
            if (args[i] instanceof PyInstance p && p.payload != null) {
                boolean byType = name.equals("center") || name.equals("ljust") || name.equals("rjust");
                if (!byType && pyBuffer(p.cls)) continue;
                Object[] out = args.clone();
                for (int j = i; j < out.length; j++) if (byType || !exports(out[j])) out[j] = NativeSubclass.unwrap(out[j]);
                return out;
            }
        }
        return args;
    }

    /**
     * {@link #copy} for consumers whose C code replaces any error from getting the buffer with its own TypeError
     * ({@code str(x, enc)}, {@code bytearray.extend}, {@code bytearray +=}), "BEFORE type(obj).__name__ AFTER": null
     * when {@code obj} does not export. A released memoryview is such an error too.
     */
    static byte[] copyOr(Object obj, String before, String after) {
        if (obj instanceof PyMemoryView v && v.released()) throw new PyException("TypeError", before + "memoryview" + after);
        if (!exports(obj)) return null;
        try {
            return copy(obj, SIMPLE, true);
        } catch (PyException e) {
            throw new PyException("TypeError", before + PyRuntime.typeName(obj) + after);
        }
    }

    /**
     * The bytes of {@code obj}'s exported buffer, or null when its class defines no {@code __buffer__}. The view is
     * released on every exit, also when copying fails. {@code contiguous}: the consumer asks for a C-contiguous buffer
     * (PyBUF_SIMPLE), so a strided view raises CPython's BufferError.
     */
    static byte[] copy(Object obj, long flags, boolean contiguous) {
        PyMemoryView view = acquire(obj, flags);
        if (view == null) return null;
        try {
            if (contiguous && !view.contiguous())
                throw new PyException("BufferError", "memoryview: underlying buffer is not C-contiguous");
            return view.toByteArray();
        } finally {
            release(obj, view);
        }
    }

    /**
     * {@code memoryview(obj)} for an exporting instance: a new view over the exported view's memory. It and every view
     * derived from it ({@code memoryview(m)}, slices, {@code cast}) share CPython's managed buffer; the release of the
     * last of them gives the buffer back once. A view dropped without {@code release()} never does (no reference
     * counting).
     */
    static PyMemoryView memoryview(Object obj) {
        PyMemoryView inner = acquire(obj, FULL_RO);
        if (inner == null) return null;
        PyMemoryView outer = new PyMemoryView(inner.source, inner.start, inner.length, inner.step);
        outer.layoutFrom(inner);   // pyJVM: ticket 16 (was fmt and itemsize only): the format string, shape and read-only mark of a ctypes view too
        outer.exportedBy(obj, inner);
        return outer;
    }

    // ---- __buffer__ / __release_buffer__ of the builtin buffer types (bytes, bytearray, memoryview, array.array) ----

    /**
     * {@code b.__buffer__(flags)}: {@code memoryview(b)}. Measured on 3.13-3.15: flags is a C int ("buffer flags out of
     * range"); {@code PyBUF_WRITABLE} (bit 0) on a read-only object is a BufferError.
     */
    static Object exportSelf(Object self, Object[] args) {
        arity("__buffer__", args);
        java.math.BigInteger flags = BuiltinsExtra.rangeIndex(args[0]);
        if (flags.bitLength() > 31) throw new PyException("OverflowError", "buffer flags out of range");
        if (flags.testBit(0)) {
            Object raw = NativeSubclass.unwrap(self);
            if (raw instanceof PyBytes) throw new PyException("BufferError", "Object is not writable.");
            if (raw instanceof PyMemoryView v && v.readonly()) throw new PyException("BufferError", "memoryview: underlying buffer is not writable");
        }
        Object view = PyRuntime.memoryviewNative(self);   // Q1b T7: not memoryview1, whose PEP 688 dispatch would call a subclass's __buffer__ again
        // Q1 T3: an array.array exports its typecode only when PyBUF_FORMAT (bit 2) is asked for; else the view is format B over items of its width
        if (!flags.testBit(2) && view instanceof PyMemoryView mv && ArrayModule.asArray(NativeSubclass.unwrap(self)) != null) mv.withoutFormat();
        if (self instanceof PyInstance p && view instanceof PyMemoryView mv && pyDefines(p.cls, "__release_buffer__")) mv.releasedThrough(self);   // Q1b T7: releasing the view calls it
        return view;
    }

    /** {@code b.__release_buffer__(view)} (bytearray, memoryview, array): releases a view of this object. */
    static Object releaseSelf(Object self, Object[] args) {
        arity("__release_buffer__", args);
        if (!(args[0] instanceof PyMemoryView view)) throw new PyException("TypeError", "expected a memoryview object");
        Object raw = NativeSubclass.unwrap(self);
        Object own = raw instanceof PyMemoryView m ? m.source : raw instanceof PyByteSequence ? raw : ArrayModule.asArray(raw);
        if (view.source != own) throw new PyException("ValueError", "memoryview's buffer is not this object");
        // Q1b T7 (CPython's counts): a view whose release is running (its Python __release_buffer__ is the caller) is finished quietly;
        // otherwise a view that is already released is a ValueError, and a live one is released as view.release() does (hook included)
        if (view.releasing()) view.release(false);
        else if (view.released()) throw new PyException("ValueError", "memoryview's buffer has already been released");
        else view.release(true);
        return null;
    }

    /** Q1b T6: the slot wrappers' argument count check, texts measured on 3.13/3.14/3.15: {@code lead13} and {@code lead14} start the
     *  message on 3.13 and on 3.14+ (the binary wrappers print none; imul and setitem differ by lane). */
    static void slotArity(Object[] args, int n, String lead13, String lead14) {
        if (args.length != n)
            throw new PyException("TypeError", (LangVersion.atLeast(3, 14) ? lead14 : lead13) + "expected " + n + (n == 1 ? " argument, got " : " arguments, got ") + args.length);
    }

    /** Q1b T6: {@code __imul__}'s count as CPython's slot wrapper reads it: a non-integer is {@code 'str' object cannot be interpreted as an integer}. */
    static Object countArg(Object count) {
        if (count instanceof Long || count instanceof java.math.BigInteger || count instanceof Boolean) return count;
        return PyRuntime.compact(BuiltinsExtra.rangeIndex(count));
    }

    /** The slot wrappers' one-argument check: 3.13 leaves the name out of the text (measured). */
    private static void arity(String name, Object[] args) {
        if (args.length != 1)
            throw new PyException("TypeError", (LangVersion.atLeast(3, 14) ? name : "") + " expected 1 argument, got " + args.length);
    }

    /** CPython's fully qualified type name ({@code %T}): the module is omitted for builtins and __main__. */
    private static String qualifiedName(PyClass c) {
        String m = c.displayModule();
        return m == null || m.equals("builtins") || m.equals("__main__") ? c.qualname : m + "." + c.qualname;
    }
}
