// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.lang.invoke.MethodHandles;
import java.lang.invoke.MethodType;
import java.util.ArrayList;
import java.util.List;

/**
 * The POSIX half of {@link CtypesDl} (N6 ticket 6): {@code dlopen}, {@code dlclose}, {@code dlsym}, {@code dlerror} and
 * {@code dl_iterate_phdr} through the Foreign Function and Memory API. Only touched on Linux (glibc), by
 * {@code CtypesDl} behind {@code !ImportSupport.WINDOWS}. The calls do not capture errno (the failures are reported
 * by {@code dlerror}, which is read straight after the failing call on the same thread, as CPython's callproc.c does);
 * nothing here reads or writes errno or the Windows last error on behalf of ctypes' flags (plan 1.10 C2).
 */
final class PosixCtypesDl {
    private PosixCtypesDl() {}

    static final int RTLD_LAZY = 1, RTLD_NOW = 2, RTLD_GLOBAL = 0x100, RTLD_LOCAL = 0, RTLD_NODELETE = 0x1000,
        RTLD_NOLOAD = 4, RTLD_DEEPBIND = 8;

    // void *dlopen(const char *file, int mode); int dlclose(void *handle); void *dlsym(void *handle, const char *name);
    // char *dlerror(void); int dl_iterate_phdr(int (*cb)(struct dl_phdr_info *, size_t, void *), void *data)
    private static final MethodHandle DLOPEN = PosixNative.fnNoCapture("dlopen", FunctionDescriptor.of(ADDRESS, ADDRESS, JAVA_INT));
    private static final MethodHandle DLCLOSE = PosixNative.fnNoCapture("dlclose", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle DLSYM = PosixNative.fnNoCapture("dlsym", FunctionDescriptor.of(ADDRESS, ADDRESS, ADDRESS));
    private static final MethodHandle DLERROR = PosixNative.fnNoCapture("dlerror", FunctionDescriptor.of(ADDRESS));
    private static final MethodHandle ITERATE = PosixNative.fnNoCapture("dl_iterate_phdr", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS));
    private static final FunctionDescriptor PHDR_CALLBACK = FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_LONG, ADDRESS);

    /** A file name as C bytes: str (UTF-8, surrogateescape), bytes or os.PathLike; null for the main program. */
    static byte[] nameBytes(Object name) {
        if (name == null) return null;
        Object f = PosixModule.fspath(name);
        byte[] b = f instanceof PyBytes p ? p.data : Codecs.encode((String) f, "utf-8", "surrogateescape");
        for (byte x : b) if (x == 0) throw new PyException("ValueError", "embedded null byte");
        return b;
    }

    private static MemorySegment cString(Arena a, byte[] b) {
        MemorySegment seg = a.allocate(b.length + 1L);      // zero-filled: the last byte is the NUL
        MemorySegment.copy(b, 0, seg, JAVA_BYTE, 0, b.length);
        return seg;
    }

    /** The text {@code dlerror()} returns now, copied; null when there is none. Call right after the failing call, same thread. */
    private static String dlerror() throws Throwable {
        MemorySegment p = (MemorySegment) DLERROR.invokeExact();
        long at = p.address();
        if (at == 0) return null;
        int n = 0;
        while (CtypesMem.ALL.get(JAVA_BYTE, at + n) != 0) n++;
        byte[] b = new byte[n];
        MemorySegment.copy(CtypesMem.ALL, JAVA_BYTE, at, b, 0, n);
        return Codecs.decode(b, "utf-8", "surrogateescape");
    }

    /** {@code dlopen(name, mode | RTLD_NOW)} (CPython's py_dl_open); a null name is the main program. OSError with dlerror's text. */
    static long dlopen(byte[] name, int mode) {
        try (Arena a = Arena.ofConfined()) {
            MemorySegment file = name == null ? MemorySegment.NULL : cString(a, name);
            MemorySegment h = (MemorySegment) DLOPEN.invokeExact(file, mode | RTLD_NOW);
            if (h.address() != 0) return h.address();
            String text = dlerror();
            throw new PyException("OSError", text != null ? text : "dlopen() error");
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    /** {@code dlclose(handle)}; OSError with dlerror's text when it fails. */
    static void dlclose(long handle) {
        try {
            int r = (int) DLCLOSE.invokeExact(MemorySegment.ofAddress(handle));
            if (r == 0) return;
            String text = dlerror();
            throw new PyException("OSError", text != null ? text : "dlclose() error");
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    /**
     * {@code dlsym(handle, name)}: the address, or 0 with the {@code dlerror} text in {@code err[0]} when the symbol
     * is missing (dlerror is cleared first, so a symbol whose address is 0 is not mistaken for a failure; it still
     * reads as 0 and an empty text).
     */
    static long dlsym(long handle, byte[] name, String[] err) {
        try (Arena a = Arena.ofConfined()) {
            MemorySegment sym = cString(a, name);
            String stale = dlerror();                                   // clears any earlier error of this thread
            MemorySegment p = (MemorySegment) DLSYM.invokeExact(MemorySegment.ofAddress(handle), sym);
            if (p.address() != 0) return p.address();
            String text = dlerror();
            err[0] = text != null ? text : "";
            return 0;
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    /** The upcall target of {@code dl_iterate_phdr}: collects {@code dlpi_name}; it cannot throw. */
    static final class Collector {
        final List<Object> names = new ArrayList<>();
        Throwable failure;

        /** {@code int callback(struct dl_phdr_info *info, size_t size, void *data)}; non-zero stops the walk. */
        int call(MemorySegment info, long size, MemorySegment data) {
            try {
                long at = info.reinterpret(16).get(ADDRESS, 8).address();    // dlpi_addr (8 bytes), then dlpi_name
                if (at == 0) { names.add(""); return 0; }
                int n = 0;
                while (CtypesMem.ALL.get(JAVA_BYTE, at + n) != 0) n++;
                byte[] b = new byte[n];
                MemorySegment.copy(CtypesMem.ALL, JAVA_BYTE, at, b, 0, n);
                names.add(Codecs.decode(b, "utf-8", "surrogateescape"));
                return 0;
            } catch (Throwable t) {
                failure = t;      // an exception must not unwind through native frames: stop the walk, rethrow after it
                return 1;
            }
        }
    }

    /** {@code dllist()}: {@code dlpi_name} of every loaded object, in {@code dl_iterate_phdr} order (the main program is ""). */
    static List<Object> dllist() {
        Collector c = new Collector();
        try (Arena a = Arena.ofConfined()) {
            MethodHandle target = MethodHandles.lookup().findVirtual(Collector.class, "call",
                MethodType.methodType(int.class, MemorySegment.class, long.class, MemorySegment.class)).bindTo(c);
            MemorySegment stub = Linker.nativeLinker().upcallStub(target, PHDR_CALLBACK, a);
            int r = (int) ITERATE.invokeExact(stub, MemorySegment.NULL);
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
        if (c.failure != null) throw PosixNative.rethrow(c.failure);
        return c.names;
    }
}
