// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static pyjvm315.runtime.NativeTypes.*;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;

/**
 * {@code os.uname()} on libc {@code uname(2)}. {@code struct utsname} on Linux x86-64 glibc is six 65-byte fields
 * (sysname, nodename, release, version, machine, domainname), 390 bytes in all (measured, {@code work/c1/measure/utsname.c});
 * the first five, each up to its NUL and decoded with surrogateescape, make a {@code posix.uname_result}. Never loaded on Windows.
 */
final class PosixOsSys {
    private PosixOsSys() {}

    private static final int FIELD = 65, SIZE = 390;
    private static final String[] FIELDS = {"sysname", "nodename", "release", "version", "machine"};
    private static final MethodHandle UNAME = PosixNative.fn("uname", FunctionDescriptor.of(JAVA_INT, ADDRESS));

    private static PyClass unameResult;

    static void install(PyModule m) {
        fn(m, "uname", (a, k) -> uname(a, k));
    }

    private static synchronized PyClass unameResult() {
        if (unameResult == null) unameResult = PosixStructSeq.define("posix", "uname_result", FIELDS);
        return unameResult;
    }

    private static Object uname(java.util.List<Object> a, java.util.Map<Object, Object> k) {
        if (!k.isEmpty()) throw new PyException("TypeError", "posix.uname() takes no keyword arguments");
        if (!a.isEmpty()) throw new PyException("TypeError", "posix.uname() takes no arguments (" + a.size() + " given)");
        PosixNative.Tl t = PosixNative.tl();
        Object[] v = new Object[FIELDS.length];
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment buf = ar.allocate(SIZE, 1);
            int r;
            try { r = (int) UNAME.invokeExact(t.cs, buf); } catch (Throwable x) { throw PosixNative.rethrow(x); }
            if (r != 0) throw PosixNative.osError(PosixNative.errno(t.cs), null);
            for (int i = 0; i < v.length; i++) {
                long off = (long) i * FIELD, end = off;
                while (end < off + FIELD && buf.get(JAVA_BYTE, end) != 0) end++;
                byte[] b = new byte[(int) (end - off)];
                MemorySegment.copy(buf, JAVA_BYTE, off, b, 0, b.length);
                v[i] = Codecs.decode(b, "utf-8", "surrogateescape");
            }
        }
        return PosixStructSeq.make(unameResult(), v);
    }
}
