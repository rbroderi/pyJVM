// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;
import static java.lang.foreign.ValueLayout.JAVA_SHORT;

import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.MemorySegment;
import java.lang.foreign.SymbolLookup;
import java.lang.invoke.MethodHandle;
import java.nio.file.Path;
import java.util.LinkedHashMap;

/**
 * The helper library {@code pyjvm_ffi} behind {@code _ctypes} (N6 plan 1.3, 1.4): finding and loading it, and one
 * downcall handle per export. Nothing here runs before {@code import _pyjvm_rawffi}: {@link CtypesRawModule#create}
 * calls {@link #load}, which is retried on every import until it succeeds (a failure is an ImportError with
 * {@code name='_ctypes'}, never cached).
 *
 * <p>Lookup: {@code native/<platform>/pyjvm_ffi.dll} or {@code libpyjvm_ffi.so} beside this class, through
 * {@link NativeLoader#locate} (in place for a plain file, the verified extraction cache inside a jar). There is no
 * environment override, no system libffi and no fallback. Then {@code pyjvm_ffi_abi() == 1}. With
 * {@code PYJVM_CTYPES_TRACE=1} one line goes to stderr: {@code pyjvm: _ctypes helper <path> abi=1}.
 *
 * <p>Address-sized C values ({@code usize}, pointers, {@code u64}) are {@code long}s here; {@code u32}/{@code i32} are
 * {@code int}s; {@code u16} is a {@code short}.
 */
final class CtypesNative {
    private CtypesNative() {}

    /** The ABI version this runtime was written against ({@code pyjvm_ffi_abi()}). */
    static final int ABI = 1;
    private static final String STEM = "pyjvm_ffi";
    private static final Linker LINKER = Linker.nativeLinker();

    private static volatile boolean loaded;
    private static String helperPath;

    // one handle per export of rust/pyjvm-ffi/src/lib.rs (17 names); set by load() before `loaded` is published
    static MethodHandle abi, type, structType, structTypeFree, cifNew, cifFree, call, errnoGet, errnoSet,
            lastErrorGet, lastErrorSet, closureNew, closureFree, alloc, free, memmoveAddr, memsetAddr;

    /** Finds, loads and checks the helper once; every failure is an ImportError and the next import tries again. */
    static synchronized void load() {
        if (loaded) return;
        Path found;
        SymbolLookup lib;
        try {
            found = NativeLoader.locate(CtypesNative.class, "native", STEM);
            if (found == null) {
                throw importError("_ctypes: the helper library was not found (looked for "
                        + NativeLoader.expected(CtypesNative.class, "native", STEM)
                        + "); this pyJVM build has no ctypes support for " + NativeLoader.platform());
            }
            lib = NativeLoader.open(found);
        } catch (NativeLoader.Failure e) {
            throw importError("_ctypes: " + e.getMessage());
        }
        String path = found.toString();
        try {
            MethodHandle a = handle(lib, path, "pyjvm_ffi_abi", FunctionDescriptor.of(JAVA_INT));
            int version = (int) a.invokeExact();
            if (version != ABI) throw importError("_ctypes: helper library " + path + " has ABI " + Integer.toUnsignedString(version) + ", this runtime needs " + ABI);
            abi = a;
            type = handle(lib, path, "pyjvm_ffi_type", FunctionDescriptor.of(JAVA_LONG, JAVA_INT));
            structType = handle(lib, path, "pyjvm_ffi_struct_type", FunctionDescriptor.of(JAVA_LONG, JAVA_LONG, JAVA_SHORT, JAVA_LONG, JAVA_LONG));
            structTypeFree = handle(lib, path, "pyjvm_ffi_struct_type_free", FunctionDescriptor.ofVoid(JAVA_LONG));
            cifNew = handle(lib, path, "pyjvm_ffi_cif_new", FunctionDescriptor.of(JAVA_LONG, JAVA_LONG, JAVA_LONG, JAVA_INT, JAVA_INT, JAVA_LONG));
            cifFree = handle(lib, path, "pyjvm_ffi_cif_free", FunctionDescriptor.ofVoid(JAVA_LONG));
            // not critical: a callback may re-enter Java during the call (plan 1.5, Calls)
            call = handle(lib, path, "pyjvm_ffi_call", FunctionDescriptor.ofVoid(JAVA_LONG, JAVA_LONG, JAVA_LONG, JAVA_LONG, JAVA_INT));
            errnoGet = handle(lib, path, "pyjvm_ffi_errno_get", FunctionDescriptor.of(JAVA_INT));
            errnoSet = handle(lib, path, "pyjvm_ffi_errno_set", FunctionDescriptor.of(JAVA_INT, JAVA_INT));
            lastErrorGet = handle(lib, path, "pyjvm_ffi_lasterror_get", FunctionDescriptor.of(JAVA_INT));
            lastErrorSet = handle(lib, path, "pyjvm_ffi_lasterror_set", FunctionDescriptor.of(JAVA_INT, JAVA_INT));
            closureNew = handle(lib, path, "pyjvm_ffi_closure_new", FunctionDescriptor.of(JAVA_LONG, JAVA_LONG, ADDRESS, JAVA_LONG, JAVA_INT, JAVA_LONG));
            closureFree = handle(lib, path, "pyjvm_ffi_closure_free", FunctionDescriptor.ofVoid(JAVA_LONG));
            alloc = handle(lib, path, "pyjvm_ffi_alloc", FunctionDescriptor.of(JAVA_LONG, JAVA_LONG));
            free = handle(lib, path, "pyjvm_ffi_free", FunctionDescriptor.ofVoid(JAVA_LONG));
            memmoveAddr = handle(lib, path, "pyjvm_ffi_memmove_addr", FunctionDescriptor.of(JAVA_LONG));
            memsetAddr = handle(lib, path, "pyjvm_ffi_memset_addr", FunctionDescriptor.of(JAVA_LONG));
        } catch (PyException e) {
            throw e;
        } catch (Throwable t) {
            throw importError("_ctypes: " + t.getMessage());
        }
        helperPath = path;
        if ("1".equals(System.getenv("PYJVM_CTYPES_TRACE"))) {
            System.err.println("pyjvm: _ctypes helper " + path + " abi=" + ABI);
            System.err.flush();
        }
        loaded = true;
    }

    private static MethodHandle handle(SymbolLookup in, String path, String symbol, FunctionDescriptor d) {
        MemorySegment address = in.find(symbol).orElseThrow(() -> new UnsatisfiedLinkError("symbol " + symbol + " not found in " + path));
        return LINKER.downcallHandle(address, d);
    }

    private static PyException importError(String message) {
        LinkedHashMap<String, Object> attrs = new LinkedHashMap<>();
        attrs.put("name", "_ctypes");
        return new PyException("ImportError", new PyExcArgs(NativeTypes.tuple(message), null, attrs));
    }

    /** The loaded helper's path, as the trace line prints it. */
    static String helperPath() { return helperPath; }

    // ---- the API for the other Ctypes* classes ---------------------------------------------------------------------

    /** {@code pyjvm_ffi_alloc(size)}: zeroed memory, or a MemoryError when the helper returns NULL. */
    static long alloc(long size) {
        long p;
        try { p = (long) alloc.invokeExact(size); } catch (Throwable t) { throw rethrow(t); }
        if (p == 0) throw new PyException("MemoryError", null);
        return p;
    }

    /** {@code pyjvm_ffi_free(p)}. */
    static void free(long p) {
        try { free.invokeExact(p); } catch (Throwable t) { throw rethrow(t); }
    }

    static long memmoveAddr() {
        try { return (long) memmoveAddr.invokeExact(); } catch (Throwable t) { throw rethrow(t); }
    }

    static long memsetAddr() {
        try { return (long) memsetAddr.invokeExact(); } catch (Throwable t) { throw rethrow(t); }
    }

    /** The calling thread's private errno copy (plan 1.9 B8). */
    static int errnoGet() {
        try { return (int) errnoGet.invokeExact(); } catch (Throwable t) { throw rethrow(t); }
    }

    /** Sets the calling thread's private errno copy; returns the old value. */
    static int errnoSet(int v) {
        try { return (int) errnoSet.invokeExact(v); } catch (Throwable t) { throw rethrow(t); }
    }

    /** The calling thread's private last-error copy (a {@code u32}; always 0 on Linux unless set). */
    static int lastErrorGet() {
        try { return (int) lastErrorGet.invokeExact(); } catch (Throwable t) { throw rethrow(t); }
    }

    static int lastErrorSet(int v) {
        try { return (int) lastErrorSet.invokeExact(v); } catch (Throwable t) { throw rethrow(t); }
    }

    /** For {@code catch (Throwable t) { throw rethrow(t); }} around {@code invokeExact}: unchecked throwables pass through. */
    static RuntimeException rethrow(Throwable t) {
        if (t instanceof RuntimeException r) return r;
        if (t instanceof Error e) throw e;
        return new IllegalStateException("_ctypes: unexpected " + t, t);
    }
}
