// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_DOUBLE_UNALIGNED;
import static java.lang.foreign.ValueLayout.JAVA_FLOAT_UNALIGNED;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;
import static java.lang.foreign.ValueLayout.JAVA_LONG_UNALIGNED;

import java.lang.foreign.Arena;
import java.lang.foreign.MemorySegment;
import java.lang.ref.Reference;
import java.lang.ref.ReferenceQueue;
import java.lang.ref.WeakReference;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.concurrent.ConcurrentHashMap;

/**
 * The machinery behind {@link CtypesCall} (N6 ticket 7, plan 1.5 "Calls"): the cif cache, the conversion of
 * arguments, the call through {@code pyjvm_ffi_call} in a per-call arena, and the conversion of results.
 *
 * <p>A call has two phases. Phase 1 converts every Python argument into an {@link Args} entry; this may run Python
 * code ({@code __index__}, {@code __float__}, {@code _as_ffi_pointer_}), so no address of a raw block is read yet:
 * a struct or array argument is recorded as its {@link CtypesMem}. Phase 2 opens a confined arena that lives for the
 * call only, writes each argument into a 16-aligned slot (reading block addresses now, and copying struct and array
 * values, as CPython copies them), calls, and converts the result before the arena closes; every block used is fenced
 * until the call has returned.
 *
 * <p>The cif of a signature (result type, argument types, fixed-argument count) is made once and published through
 * {@code computeIfAbsent}: a cached cif is immutable and never freed, and it keeps the structure descriptors it points
 * at alive, so their addresses (part of the key) are never reused.
 */
final class CtypesCallArgs {
    private CtypesCallArgs() {}

    /** {@code CTYPES_MAX_ARGCOUNT} of {@code callproc.c}. */
    static final int MAX_ARGCOUNT = 1024;
    private static final boolean WINDOWS = ImportSupport.WINDOWS;
    private static final MemorySegment ALL = CtypesMem.ALL;

    // ---- the cif cache ----------------------------------------------------------------------------------------------

    /** A signature: the libffi type addresses and the fixed-argument count ({@code -1}: not variadic). */
    private static final class Key {
        final long rtype;
        final long[] atypes;
        final int nfixed;
        final int hash;
        Key(long rtype, long[] atypes, int nfixed) {
            this.rtype = rtype;
            this.atypes = atypes;
            this.nfixed = nfixed;
            this.hash = 31 * (31 * Long.hashCode(rtype) + Arrays.hashCode(atypes)) + nfixed;
        }
        @Override public int hashCode() { return hash; }
        @Override public boolean equals(Object o) {
            return o instanceof Key k && k.rtype == rtype && k.nfixed == nfixed && Arrays.equals(k.atypes, atypes);
        }
    }

    /** A prepared cif and what owns the descriptors it points at. */
    record Cif(long address, Object[] keep) {}

    private static final ConcurrentHashMap<Key, Cif> CIFS = new ConcurrentHashMap<>();

    static long cacheSize() { return CIFS.size(); }

    /** The cached cif of a signature, made on first use; {@code keep} holds the owners of the descriptors. */
    static Cif cif(long rtype, long[] atypes, int nfixed, List<Object> keep) {
        Key key = new Key(rtype, atypes.clone(), nfixed);
        Cif c = CIFS.get(key);
        if (c != null) return c;
        Object[] held = keep.toArray();
        return CIFS.computeIfAbsent(key, k -> prepare(k, held));
    }

    /** {@code pyjvm_ffi_cif_new}; a failure is CPython's RuntimeError (MemoryError when out of memory). */
    private static Cif prepare(Key k, Object[] keep) {
        int n = k.atypes.length;
        try (Arena arena = Arena.ofConfined()) {
            MemorySegment at = arena.allocate(JAVA_LONG, Math.max(n, 1));
            for (int i = 0; i < n; i++) at.setAtIndex(JAVA_LONG, i, k.atypes[i]);
            MemorySegment status = arena.allocate(JAVA_INT);
            long cif;
            try { cif = (long) CtypesNative.cifNew.invokeExact(k.rtype, at.address(), n, k.nfixed, status.address()); }
            catch (Throwable t) { throw CtypesNative.rethrow(t); }
            if (cif == 0) {
                int s = status.get(JAVA_INT, 0);
                // the helper's STATUS_NO_MEMORY is -1 (rust/pyjvm-ffi/src/lib.rs)
                if (s == 0 || s == -1) throw new PyException("MemoryError", null);
                throw new PyException("RuntimeError", k.nfixed < 0 ? "ffi_prep_cif failed" : "ffi_prep_cif_var failed");
            }
            return new Cif(cif, keep);
        } finally {
            Reference.reachabilityFence(keep);
        }
    }

    /** CPython's check of the argument count ({@code _ctypes_callproc}); TypeError here (see {@link CtypesCall}). */
    static void checkCount(long n) {
        if (n > MAX_ARGCOUNT) throw new PyException("TypeError", "too many arguments (" + n + "), maximum is " + MAX_ARGCOUNT);
    }

    /** The fixed-argument count for {@code pyjvm_ffi_cif_new}: CPython uses {@code ffi_prep_cif_var} only when some arguments are declared. */
    static int nfixed(int n, long variadic) {
        if (variadic < 0 || variadic > n) throw new PyException("ValueError", "variadic_args must be in range(0, " + (n + 1) + "), not " + variadic);
        return variadic > 0 && variadic < n ? (int) (n - variadic) : -1;
    }

    // ---- converted arguments ----------------------------------------------------------------------------------------

    static final int INT = 0, FLOAT = 1, DOUBLE = 2, X87 = 3, COPY = 4, ADDR = 5;

    /** The arguments of one call after phase 1, and the string copies made for it. */
    static final class Args {
        final int n;
        final int[] how;
        final long[] size;
        final long[] bits;
        final double[] dbl;
        final CtypesMem[] mem;
        ArrayList<CtypesMem> temps;

        Args(int n) {
            this.n = n;
            how = new int[n];
            size = new long[n];
            bits = new long[n];
            dbl = new double[n];
            mem = new CtypesMem[n];
        }

        void integer(int i, int bytes, long v) { how[i] = INT; size[i] = bytes; bits[i] = v; }
        void real(int i, int kind, int bytes, double v) { how[i] = kind; size[i] = bytes; dbl[i] = v; }
        /** {@code bytes} bytes of a raw block, by value (a struct, or the item of a length-1 array). */
        void copy(int i, CtypesMem m, long bytes) { how[i] = COPY; size[i] = bytes; mem[i] = m; }
        /** The address of a raw block, read at the call. */
        void address(int i, CtypesMem m) { how[i] = ADDR; size[i] = 8; mem[i] = m; }

        /** A NUL-terminated {@code wchar_t*} copy for this call only, freed when the call returns or raises (CPython). */
        void temp(int i, CtypesMem m) {
            if (temps == null) temps = new ArrayList<>(2);
            temps.add(m);
            address(i, m);
        }

        void freeTemps() {
            if (temps == null) return;
            for (CtypesMem m : temps) m.free();
            temps = null;
        }
    }

    /** Reads the result at the result slot's address, inside the call's arena. */
    interface Reader { Object read(long rvalue); }

    private static long round16(long n) { return (n + 15) & ~15L; }

    /**
     * Phase 2: the arena (argument pointers, one 16-aligned slot per argument, the result slot of at least 16
     * bytes: libffi writes a whole {@code ffi_arg} for small results, an x87 value is 16), the call, the result.
     */
    static Object invoke(Cif cif, long fn, Args a, long rsize, int flags, Reader reader) {
        int n = a.n;
        long[] off = new long[n];
        long slots = 0;
        for (int i = 0; i < n; i++) {
            off[i] = slots;
            slots += round16(Math.max(a.size[i], 8));
        }
        long head = round16(8L * n);
        try (Arena arena = Arena.ofConfined()) {
            MemorySegment block = arena.allocate(head + slots + round16(Math.max(rsize, 16)), 16);
            long base = block.address();
            long rv = base + head + slots;
            for (int i = 0; i < n; i++) {
                long p = base + head + off[i];
                write(a, i, p);
                ALL.set(JAVA_LONG_UNALIGNED, base + 8L * i, p);
            }
            try { CtypesNative.call.invokeExact(cif.address(), fn, rv, base, flags); }
            catch (Throwable t) { throw CtypesNative.rethrow(t); }
            return reader.read(rv);
        } finally {
            Reference.reachabilityFence(cif);
            Reference.reachabilityFence(a);
        }
    }

    private static void write(Args a, int i, long p) {
        switch (a.how[i]) {
            case INT -> CtypesCodes.storeInt((int) a.size[i], p, a.bits[i]);
            case FLOAT -> ALL.set(JAVA_FLOAT_UNALIGNED, p, (float) a.dbl[i]);
            case DOUBLE -> ALL.set(JAVA_DOUBLE_UNALIGNED, p, a.dbl[i]);
            case X87 -> CtypesCodes.X87.store(p, a.dbl[i]);
            case COPY -> MemorySegment.copy(ALL, a.mem[i].address(), ALL, p, a.size[i]);
            case ADDR -> ALL.set(JAVA_LONG_UNALIGNED, p, a.mem[i].address());
            default -> throw new IllegalStateException("_pyjvm_rawffi: argument kind " + a.how[i]);
        }
    }

    /** The libffi flag bits of {@code pyjvm_ffi_call} for ctypes' function flags: errno (bit 0), last error (bit 1). */
    static int callFlags(int flags) {
        return ((flags & CtypesCall.USE_ERRNO) != 0 ? 1 : 0) | ((flags & CtypesCall.USE_LASTERROR) != 0 ? 2 : 0);
    }

    // ---- alt types --------------------------------------------------------------------------------------------------

    enum K { SIGNED, UNSIGNED, CHAR, UNICHAR, FLOAT, DOUBLE, LONGDOUBLE, VOID, POINTER, CHAR_P, UNICHAR_P, STRUCT }

    /** The state of an {@code alt} FFIType: PyPy's {@code W_FFIType}. */
    static final class FT {
        final String name;
        final K kind;
        final CtypesCodes.Code code;               // null for void and structures
        final CtypesRawStruct.StructShape struct;  // a structure type (get_ffi_type)
        final PyInstance structObj;
        final PyInstance pointerTo;                 // deref_pointer()

        FT(String name, K kind, CtypesCodes.Code code, CtypesRawStruct.StructShape struct, PyInstance structObj, PyInstance pointerTo) {
            this.name = name;
            this.kind = kind;
            this.code = code;
            this.struct = struct;
            this.structObj = structObj;
            this.pointerTo = pointerTo;
        }

        /** {@code sizeof()}: libffi's size ({@code ffi_type_void} has size 1). */
        long size() { return struct != null ? struct.size : code == null ? 1 : code.size(); }

        /** The libffi type; a structure's descriptor owner is added to {@code keep}. */
        long ffi(List<Object> keep) {
            if (struct != null) {
                keep.add(struct.descr);
                return struct.descr.address;
            }
            return CtypesRawStruct.ffiType(code == null ? CtypesCodes.FFI_VOID : code.ffi());
        }
    }

    // ---- alt arguments (PyPy's type_converter.py) -------------------------------------------------------------------

    /** Converts argument {@code i} for the alt type {@code t} (the FFIType object {@code tObj}). */
    static void convert(Args a, int i, FT t, Object tObj, Object v) {
        switch (t.kind) {
            case SIGNED, UNSIGNED -> a.integer(i, t.code.size(), CtypesCodes.truncate(v));
            case CHAR -> a.integer(i, 1, ord(v));
            case UNICHAR -> a.integer(i, t.code.size(), ord(v));
            case FLOAT -> a.real(i, FLOAT, 4, CtypesCodes.realValue(v));
            case DOUBLE -> a.real(i, DOUBLE, 8, CtypesCodes.realValue(v));
            case LONGDOUBLE -> a.real(i, t.code.kind() == CtypesCodes.Kind.LONGDOUBLE ? X87 : DOUBLE, t.code.size(), CtypesCodes.realValue(v));
            case CHAR_P -> {
                if (v instanceof PyBytes b) a.address(i, bytesCopy(b));
                else pointer(a, i, tObj, v);
            }
            case UNICHAR_P -> {
                if (v instanceof String s) a.temp(i, wcharCopy(s));
                else pointer(a, i, tObj, v);
            }
            case POINTER -> pointer(a, i, tObj, v);
            case STRUCT -> struct(a, i, t.struct, v);
            case VOID -> throw new PyException("TypeError", "void is not a valid argument type");
        }
    }

    /** A pointer: {@code _as_ffi_pointer_(ffitype)} first if the type has it; None is NULL; a raw instance its address. */
    private static void pointer(Args a, int i, Object tObj, Object v) {
        if (v instanceof PyInstance p && hasTypeAttr(p, "_as_ffi_pointer_")) v = PyRuntime.callMethod1(v, "_as_ffi_pointer_", tObj);
        if (v == null) a.integer(i, 8, 0);
        else if (v instanceof PyInstance p && p.slotValues.get(NativeTypes.STATE) instanceof CtypesRawArray.Raw r) a.address(i, r.mem());
        else a.integer(i, 8, CtypesCodes.truncate(v));
    }

    private static boolean hasTypeAttr(PyInstance p, String name) {
        return p.cls.lookupMethod(name) != null || p.cls.lookupAttr(name) != PyRuntime.MISSING;
    }

    /** A structure by value: a raw StructureInstance of the type's size and alignment. */
    private static void struct(Args a, int i, CtypesRawStruct.StructShape want, Object v) {
        if (!(v instanceof PyInstance p && p.slotValues.get(NativeTypes.STATE) instanceof CtypesRawStruct.Inst s)) {
            throw new PyException("TypeError", "expected StructureInstance, got " + PyRuntime.typeName(v) + " object");
        }
        if (s.shape.size != want.size || s.shape.alignment != want.alignment) {
            throw new PyException("TypeError", "Argument " + (i + 1) + " should be a structure of size " + want.size + " and alignment "
                    + want.alignment + ", got instead size " + s.shape.size + " and alignment " + s.shape.alignment);
        }
        a.copy(i, s.mem, want.size);
    }

    /** {@code ord(v)} with CPython's texts (a str of one character or a bytes of length 1). */
    private static long ord(Object v) {
        int n;
        if (v instanceof PyBytes b) {
            if (b.data.length == 1) return b.data[0] & 0xFF;
            n = b.data.length;
        } else if (v instanceof String s) {
            n = s.codePointCount(0, s.length());
            if (n == 1) return s.codePointAt(0);
        } else {
            throw new PyException("TypeError", "ord() expected string of length 1, but " + PyRuntime.typeName(v) + " found");
        }
        throw new PyException("TypeError", "ord() expected a character, but string of length " + n + " found");
    }

    /** An identity key that does not keep its object alive; a lookup key has no queue. */
    private static final class WeakKey extends WeakReference<Object> {
        private final int hash;

        WeakKey(Object o, ReferenceQueue<Object> q) {
            super(o, q);
            hash = System.identityHashCode(o);
        }

        @Override public int hashCode() { return hash; }

        @Override public boolean equals(Object o) {
            if (this == o) return true;
            if (!(o instanceof WeakKey w)) return false;
            Object mine = get();
            return mine != null && mine == w.get();
        }
    }

    /** The {@code char*} copy of each live bytes object passed as {@code char_p} (guarded by itself). */
    private static final HashMap<WeakKey, CtypesMem> BYTES = new HashMap<>();
    private static final ReferenceQueue<Object> BYTES_GONE = new ReferenceQueue<>();

    /**
     * The NUL-terminated copy of a bytes argument, tied to the bytes object: CPython passes the object's own buffer, so
     * a pointer the callee returns into it (strchr, strtol's end pointer, putenv) stays valid while the caller holds
     * the object. Bytes are immutable, so one copy serves every call; the Cleaner frees it once the object is
     * unreachable.
     */
    static CtypesMem bytesCopy(PyBytes b) {
        synchronized (BYTES) {
            for (Reference<?> r; (r = BYTES_GONE.poll()) != null; ) BYTES.remove(r);
            CtypesMem m = BYTES.get(new WeakKey(b, null));
            if (m != null && !m.freed()) return m;
            m = charCopy(b.data);
            m.freeWith(b);
            BYTES.put(new WeakKey(b, BYTES_GONE), m);
            return m;
        }
    }

    /** A NUL-terminated {@code char*} copy of {@code data}. */
    static CtypesMem charCopy(byte[] data) {
        CtypesMem m = CtypesMem.allocate(data.length + 1L, 8);
        try { if (data.length > 0) MemorySegment.copy(data, 0, ALL, JAVA_BYTE, m.address(), data.length); }
        finally { Reference.reachabilityFence(m); }
        return m;
    }

    /** A NUL-terminated {@code wchar_t*} copy of {@code s}, sized in units (UTF-16 units on Windows, code points on Linux). */
    static CtypesMem wcharCopy(String s) {
        int unit = CtypesCodes.wcharSize();
        int[] units = WINDOWS ? s.chars().toArray() : s.codePoints().toArray();
        CtypesMem m = CtypesMem.allocate((units.length + 1L) * unit, 8);
        try {
            long p = m.address();
            for (int i = 0; i < units.length; i++) CtypesCodes.storeWchar(p + (long) i * unit, units[i]);
        } finally {
            Reference.reachabilityFence(m);
        }
        return m;
    }

    // ---- alt results ------------------------------------------------------------------------------------------------

    /**
     * The result of type {@code t} at {@code rv}. Integer results are read from the whole {@code ffi_arg} libffi wrote
     * and narrowed to their type (libffi's widening rule); {@code float} is read as 4 bytes.
     */
    static Object result(FT t, long rv) {
        long raw = ALL.get(JAVA_LONG_UNALIGNED, rv);
        return switch (t.kind) {
            case VOID -> null;
            case SIGNED -> narrow(t.code.size(), raw);
            case UNSIGNED -> t.code.size() == 8 ? CtypesCodes.unsigned64(raw) : (Object) (raw & ((1L << (8 * t.code.size())) - 1));
            case POINTER, CHAR_P, UNICHAR_P -> CtypesCodes.unsigned64(raw);
            case CHAR -> new PyBytes(new byte[]{(byte) raw});
            case UNICHAR -> CtypesCodes.wcharString(WINDOWS ? raw & 0xFFFF : raw & 0xFFFFFFFFL);
            case FLOAT -> (double) ALL.get(JAVA_FLOAT_UNALIGNED, rv);
            case DOUBLE -> ALL.get(JAVA_DOUBLE_UNALIGNED, rv);
            case LONGDOUBLE -> CtypesCodes.load(t.code, rv);
            case STRUCT -> structResult(t.struct, t.structObj, rv);
        };
    }

    private static long narrow(int size, long raw) {
        return switch (size) {
            case 1 -> (byte) raw;
            case 2 -> (short) raw;
            case 4 -> (int) raw;
            default -> raw;
        };
    }

    /** A structure result: a new owned {@code StructureInstanceAutoFree} holding a copy. */
    static Object structResult(CtypesRawStruct.StructShape s, PyInstance shapeObj, long rv) {
        CtypesMem m = CtypesMem.allocate(s.size, Math.max(8, s.extent));
        try { MemorySegment.copy(ALL, rv, ALL, m.address(), s.size); }
        finally { Reference.reachabilityFence(m); }
        return NativeTypes.newInstance(CtypesRawStruct.autoFreeClass, new CtypesRawStruct.Inst(s, shapeObj, m));
    }

    // ---- raw FuncPtr arguments and results (PyPy's interp_rawffi.W_FuncPtr) -----------------------------------------

    private static final String PTR_LETTERS = WINDOWS ? "PzZOsX" : "PzZOs";

    /** Argument {@code i} of a raw call: a length-1 array of the letter (pointer letters mix), or a structure instance. */
    static void rawArg(Args a, int i, Object spec, Object v) {
        if (spec instanceof PyInstance shapeObj) {
            struct(a, i, (CtypesRawStruct.StructShape) shapeObj.slotValues.get(NativeTypes.STATE), v);
            return;
        }
        CtypesCodes.Code c = (CtypesCodes.Code) spec;
        if (!(v instanceof PyInstance p && p.slotValues.get(NativeTypes.STATE) instanceof CtypesRawArray.Inst arr)) {
            throw new PyException("TypeError", "expected ArrayInstance, got " + PyRuntime.typeName(v) + " object");
        }
        if (arr.length != 1) throw new PyException("TypeError", "Argument " + (i + 1) + " should be an array of length 1, got length " + arr.length);
        char letter = arr.shape.itemcode;
        if (letter != c.letter() && !(letter != 0 && PTR_LETTERS.indexOf(letter) >= 0 && PTR_LETTERS.indexOf(c.letter()) >= 0)) {
            throw new PyException("TypeError", "Argument " + (i + 1) + " should be typecode " + c.letter() + ", got " + (letter == 0 ? "" : String.valueOf(letter)));
        }
        a.copy(i, arr.mem, c.size());
    }

    private static boolean isReal(CtypesCodes.Code c) {
        return c.kind() == CtypesCodes.Kind.FLOAT || c.kind() == CtypesCodes.Kind.DOUBLE || c.kind() == CtypesCodes.Kind.LONGDOUBLE;
    }

    /** A raw call's result: None, a new autofree length-1 array of the letter, or a new autofree structure instance. */
    static Object rawResult(Object spec, PyInstance shapeObj, long rv) {
        if (spec == null) return null;
        Object state = shapeObj.slotValues.get(NativeTypes.STATE);
        if (state instanceof CtypesRawStruct.StructShape s) return structResult(s, shapeObj, rv);
        CtypesCodes.Code c = (CtypesCodes.Code) spec;
        PyInstance out = CtypesRawArray.allocate(shapeObj, (CtypesRawArray.Shape) state, 1, true);
        CtypesRawArray.Inst r = CtypesRawArray.inst(out);
        try {
            long dst = r.mem.address();
            if (isReal(c)) MemorySegment.copy(ALL, rv, ALL, dst, c.size());
            else CtypesCodes.storeInt(c.size(), dst, ALL.get(JAVA_LONG_UNALIGNED, rv));
        } finally {
            Reference.reachabilityFence(r.mem);
        }
        return out;
    }
}
