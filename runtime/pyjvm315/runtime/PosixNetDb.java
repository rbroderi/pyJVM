// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;
import static java.lang.foreign.ValueLayout.JAVA_SHORT;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * The local databases of {@code _socket}: {@code gethostname}, {@code sethostname}, {@code getservbyname},
 * {@code getservbyport}, {@code getprotobyname}, {@code if_nameindex}, {@code if_nametoindex} and
 * {@code if_indextoname} (n3_plan 1.1, 1.7, 3.1, 3.8; behaviour measured in {@code work/n3/measure/m5_netdb-31x.txt}).
 * POSIX only; never loaded on Windows. The three name-service lookups are the reentrant {@code get*_r} functions with a
 * native buffer that starts at 1024 bytes and doubles on {@code ERANGE}; they return an error number, so the result cell
 * (NULL = not found) decides, never errno. {@code if_nameindex} frees its array in a {@code finally}. Every string is
 * copied to the Java heap before its buffer goes. No name is resolved through DNS here (that is ticket 7).
 * {@code sethostname} is real: argument conversion, audit event, then the system call; it is never called with a valid
 * name by any test (n3_plan 2.3 A7).
 */
final class PosixNetDb {
    private PosixNetDb() {}

    private static final int ERANGE = 34;
    private static final long BUF_LIMIT = 64L << 20;
    private static final int IF_NAMESIZE = 16;
    /** Test hook (n3 ticket 5): when positive, the first buffer of every name-service lookup has this size. Read once. */
    private static final long TEST_BUF = Math.min(Long.getLong("pyjvm.test.netdbbuf", 0L), BUF_LIMIT);

    private static long firstBuffer() { return TEST_BUF > 0 ? TEST_BUF : 1024; }

    private static final MethodHandle GETHOSTNAME = PosixNative.fn("gethostname", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_LONG));
    private static final MethodHandle SETHOSTNAME = PosixNative.fn("sethostname", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_LONG));
    private static final MethodHandle GETSERVBYNAME_R = PosixNative.fnNoCapture("getservbyname_r",
        FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, ADDRESS, ADDRESS, JAVA_LONG, ADDRESS));
    private static final MethodHandle GETSERVBYPORT_R = PosixNative.fnNoCapture("getservbyport_r",
        FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, ADDRESS, ADDRESS, JAVA_LONG, ADDRESS));
    private static final MethodHandle GETPROTOBYNAME_R = PosixNative.fnNoCapture("getprotobyname_r",
        FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, ADDRESS, JAVA_LONG, ADDRESS));
    private static final MethodHandle IF_NAMEINDEX = PosixNative.fn("if_nameindex", FunctionDescriptor.of(ADDRESS));
    private static final MethodHandle IF_FREENAMEINDEX = PosixNative.fnNoCapture("if_freenameindex", FunctionDescriptor.ofVoid(ADDRESS));
    private static final MethodHandle IF_NAMETOINDEX = PosixNative.fn("if_nametoindex", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle IF_INDEXTONAME = PosixNative.fn("if_indextoname", FunctionDescriptor.of(ADDRESS, JAVA_INT, ADDRESS));

    static void install(PyModule m) {
        NativeTypes.fn(m, "gethostname", (a, k) -> {
            noArgs("_socket.gethostname", a, k);
            if (SysExtras.auditing()) SysExtras.audit("socket.gethostname");
            return gethostname();
        });
        NativeTypes.fn(m, "sethostname", (a, k) -> {
            exactly("sethostname", a, k);
            byte[] name = fsBytes(a.get(0));
            if (SysExtras.auditing()) SysExtras.audit("socket.sethostname", new PyBytes(name));
            sethostname(name);
            return null;
        });
        NativeTypes.fn(m, "getservbyname", (a, k) -> {
            range("getservbyname", a, k, 1, 2);
            byte[] name = utf8(a.get(0), "getservbyname", 1);
            byte[] proto = a.size() > 1 ? utf8(a.get(1), "getservbyname", 2) : null;
            if (SysExtras.auditing()) SysExtras.audit("socket.getservbyname", str(name), proto == null ? null : str(proto));
            Object r = servByName(name, proto);
            if (r == null) throw new PyException("OSError", "service/proto not found");
            return r;
        });
        NativeTypes.fn(m, "getservbyport", (a, k) -> {
            range("getservbyport", a, k, 1, 2);
            long port = cInt(a.get(0));
            byte[] proto = a.size() > 1 ? utf8(a.get(1), "getservbyport", 2) : null;
            if (port < 0 || port > 0xffff) throw new PyException("OverflowError", "getservbyport: port must be 0-65535.");
            if (SysExtras.auditing()) SysExtras.audit("socket.getservbyport", port, proto == null ? null : str(proto));
            Object r = servByPort((int) port, proto);
            if (r == null) throw new PyException("OSError", "port/proto not found");
            return r;
        });
        NativeTypes.fn(m, "getprotobyname", (a, k) -> {
            exactly("getprotobyname", a, k);
            byte[] name = utf8(a.get(0), "getprotobyname", 1);
            Object r = protoByName(name);
            if (r == null) throw new PyException("OSError", "protocol not found");
            return r;
        });
        NativeTypes.fn(m, "if_nameindex", (a, k) -> {
            noArgs("_socket.if_nameindex", a, k);
            return nameIndex();
        });
        NativeTypes.fn(m, "if_nametoindex", (a, k) -> {
            one("_socket.if_nametoindex", a, k);
            return nameToIndex(fsBytes(a.get(0)));
        });
        NativeTypes.fn(m, "if_indextoname", (a, k) -> {
            one("_socket.if_indextoname", a, k);
            return indexToName(unsignedIndex(a.get(0)));
        });
    }

    // ---------------------------------------------------------------- argument rules (texts measured, m5_netdb)

    private static void noKw(String fn, Map<Object, Object> k) {
        if (!k.isEmpty()) throw new PyException("TypeError", fn + "() takes no keyword arguments");
    }

    /** {@code METH_NOARGS}: keywords are refused before the count. */
    private static void noArgs(String fn, List<Object> a, Map<Object, Object> k) {
        noKw(fn, k);
        if (!a.isEmpty()) throw new PyException("TypeError", fn + "() takes no arguments (" + a.size() + " given)");
    }

    /** {@code METH_O}. */
    private static void one(String fn, List<Object> a, Map<Object, Object> k) {
        noKw(fn, k);
        if (a.size() != 1) throw new PyException("TypeError", fn + "() takes exactly one argument (" + a.size() + " given)");
    }

    /** {@code PyArg_ParseTuple} with exactly one argument. */
    private static void exactly(String fn, List<Object> a, Map<Object, Object> k) {
        noKw(fn, k);
        if (a.size() != 1) throw new PyException("TypeError", fn + "() takes exactly 1 argument (" + a.size() + " given)");
    }

    /** {@code PyArg_ParseTuple} with {@code min} required and {@code max} allowed arguments. */
    private static void range(String fn, List<Object> a, Map<Object, Object> k, int min, int max) {
        noKw(fn, k);
        if (a.size() < min) throw new PyException("TypeError", fn + "() takes at least " + min + " argument" + (min == 1 ? "" : "s") + " (" + a.size() + " given)");
        if (a.size() > max) throw new PyException("TypeError", fn + "() takes at most " + max + " argument" + (max == 1 ? "" : "s") + " (" + a.size() + " given)");
    }

    /** The {@code s} format: a str, UTF-8 strict, no NUL (arg {@code pos} is 1-based). */
    private static byte[] utf8(Object o, String fn, int pos) {
        Object u = NativeSubclass.unwrap(o);
        if (!(u instanceof String s)) {
            throw new PyException("TypeError", fn + "() argument " + pos + " must be str, not " + (u == null ? "None" : PyRuntime.typeName(o)));
        }
        byte[] b = Codecs.encode(s, "utf-8", "strict");
        for (byte x : b) if (x == 0) throw new PyException("ValueError", "embedded null character");
        return b;
    }

    /** {@code PyUnicode_FSConverter}: str (UTF-8, surrogateescape), bytes or an {@code os.PathLike} returning one of them; no NUL. */
    private static byte[] fsBytes(Object o) {
        Object f = PosixFiles.fsencode(NativeSubclass.unwrap(o));
        byte[] b = ((PyBytes) f).data;
        for (byte x : b) if (x == 0) throw new PyException("ValueError", "embedded null byte");
        return b;
    }

    /** The {@code i} format (any {@code __index__} object); the three OverflowError texts are measured on all lanes. */
    private static long cInt(Object o) {
        BigInteger v = BuiltinsExtra.rangeIndex(o);
        if (v.bitLength() > 63) throw new PyException("OverflowError", "Python int too large to convert to C long");
        long l = v.longValue();
        if (l > Integer.MAX_VALUE) throw new PyException("OverflowError", "signed integer is greater than maximum");
        if (l < Integer.MIN_VALUE) throw new PyException("OverflowError", "signed integer is less than minimum");
        return l;
    }

    /** The index of {@code if_indextoname}: 3.13 wants a real int, 3.14+ any {@code __index__} object (lane texts of n3_plan 3.8). */
    private static int unsignedIndex(Object o) {
        BigInteger v;
        if (LangVersion.atLeast(3, 14)) {
            v = BuiltinsExtra.rangeIndex(o);
            if (v.signum() < 0) throw new PyException("ValueError", "Cannot convert negative int");
            if (v.bitLength() > 32) throw new PyException("OverflowError", "Python int too large for C unsigned int");
        } else {
            Object u = NativeSubclass.indexValue(NativeSubclass.unwrap(o));
            if (!PyRuntime.isIntLike(u)) throw new PyException("TypeError", "an integer is required");
            v = BuiltinsExtra.rangeIndex(u);
            if (v.signum() < 0) throw new PyException("OverflowError", "can't convert negative value to unsigned int");
            if (v.bitLength() > 64) throw new PyException("OverflowError", "Python int too large to convert to C unsigned long");
            if (v.bitLength() > 32) throw new PyException("OverflowError", "index is too large");
        }
        return v.intValue();
    }

    // ---------------------------------------------------------------- helpers over native memory

    private static MemorySegment cString(Arena a, byte[] b) {
        MemorySegment seg = a.allocate(b.length + 1L);      // zero-filled: the last byte is the NUL
        MemorySegment.copy(b, 0, seg, JAVA_BYTE, 0, b.length);
        return seg;
    }

    /** The bytes of a NUL-terminated C string (the pointer is not NULL). */
    private static byte[] cBytes(MemorySegment p) {
        MemorySegment all = p.reinterpret(Long.MAX_VALUE);
        long n = 0;
        while (all.get(JAVA_BYTE, n) != 0) n++;
        byte[] b = new byte[(int) n];
        MemorySegment.copy(all, JAVA_BYTE, 0, b, 0, (int) n);
        return b;
    }

    /** A NUL-terminated C string as text (UTF-8, surrogateescape: Python's filesystem encoding). */
    private static String fsText(MemorySegment p) {
        return Codecs.decode(cBytes(p), "utf-8", "surrogateescape");
    }

    private static String str(byte[] b) { return Codecs.decode(b, "utf-8", "strict"); }

    // ---------------------------------------------------------------- host name

    private static String gethostname() {
        MemorySegment cs = PosixNative.tl().cs;
        try (Arena a = Arena.ofConfined()) {
            MemorySegment buf = a.allocate(1024);           // zero-filled, as CPython's buffer; the call gets one byte less
            if ((int) GETHOSTNAME.invokeExact(cs, buf, 1023L) != 0) throw PosixNative.osError(PosixNative.errno(cs), null);
            return fsText(buf);
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    private static void sethostname(byte[] name) {
        MemorySegment cs = PosixNative.tl().cs;
        try (Arena a = Arena.ofConfined()) {
            MemorySegment buf = cString(a, name);
            if ((int) SETHOSTNAME.invokeExact(cs, buf, (long) name.length) != 0) throw PosixNative.osError(PosixNative.errno(cs), null);
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    // ---------------------------------------------------------------- services and protocols

    /** {@code getservbyname_r}: the port as a Python int, or null for "not found". */
    private static Object servByName(byte[] name, byte[] proto) {
        try (Arena a = Arena.ofConfined()) {
            MemorySegment n = cString(a, name), p = proto == null ? MemorySegment.NULL : cString(a, proto);
            MemorySegment rec = a.allocate(32, 8), cell = a.allocate(8, 8);
            long size = firstBuffer();
            while (true) {
                try (Arena attempt = Arena.ofConfined()) {          // one buffer at a time: a failed attempt's buffer is freed
                    MemorySegment buf = attempt.allocate(size, 8);
                    cell.set(ADDRESS, 0, MemorySegment.NULL);
                    int rc = (int) GETSERVBYNAME_R.invokeExact(n, p, rec, buf, size, cell);
                    if (rc != ERANGE) {
                        if (rc != 0 || cell.get(ADDRESS, 0).address() == 0L) return null;
                        return (long) (Short.reverseBytes(rec.get(JAVA_SHORT, 16)) & 0xffff);   // s_port is in network order
                    }
                }
                size *= 2;
                if (size > BUF_LIMIT) throw new PyException("MemoryError", null);
            }
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    /** {@code getservbyport_r}: the service name, or null for "not found". {@code port} is 0-65535, host order. */
    private static Object servByPort(int port, byte[] proto) {
        int net = Short.reverseBytes((short) port) & 0xffff;        // htons, zero-extended as s_port is stored
        try (Arena a = Arena.ofConfined()) {
            MemorySegment p = proto == null ? MemorySegment.NULL : cString(a, proto);
            MemorySegment rec = a.allocate(32, 8), cell = a.allocate(8, 8);
            long size = firstBuffer();
            while (true) {
                try (Arena attempt = Arena.ofConfined()) {
                    MemorySegment buf = attempt.allocate(size, 8);
                    cell.set(ADDRESS, 0, MemorySegment.NULL);
                    int rc = (int) GETSERVBYPORT_R.invokeExact(net, p, rec, buf, size, cell);
                    if (rc != ERANGE) {
                        if (rc != 0 || cell.get(ADDRESS, 0).address() == 0L) return null;
                        MemorySegment name = rec.get(ADDRESS, 0);
                        return name.address() == 0L ? "" : Codecs.decode(cBytes(name), "utf-8", "strict");
                    }
                }
                size *= 2;
                if (size > BUF_LIMIT) throw new PyException("MemoryError", null);
            }
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    /** {@code getprotobyname_r}: the protocol number, or null for "not found". */
    private static Object protoByName(byte[] name) {
        try (Arena a = Arena.ofConfined()) {
            MemorySegment n = cString(a, name);
            MemorySegment rec = a.allocate(24, 8), cell = a.allocate(8, 8);
            long size = firstBuffer();
            while (true) {
                try (Arena attempt = Arena.ofConfined()) {
                    MemorySegment buf = attempt.allocate(size, 8);
                    cell.set(ADDRESS, 0, MemorySegment.NULL);
                    int rc = (int) GETPROTOBYNAME_R.invokeExact(n, rec, buf, size, cell);
                    if (rc != ERANGE) {
                        if (rc != 0 || cell.get(ADDRESS, 0).address() == 0L) return null;
                        return (long) rec.get(JAVA_INT, 16);
                    }
                }
                size *= 2;
                if (size > BUF_LIMIT) throw new PyException("MemoryError", null);
            }
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    // ---------------------------------------------------------------- interfaces

    /** {@code if_nameindex()}: a list of {@code (index, name)} tuples; the libc array is freed in {@code finally}. */
    private static Object nameIndex() {
        MemorySegment cs = PosixNative.tl().cs;
        try {
            MemorySegment p = (MemorySegment) IF_NAMEINDEX.invokeExact(cs);
            if (p.address() == 0L) throw PosixNative.osError(PosixNative.errno(cs), null);
            try {
                MemorySegment all = p.reinterpret(Long.MAX_VALUE);
                List<Object> out = new ArrayList<>();
                for (long off = 0; ; off += 16) {
                    int index = all.get(JAVA_INT, off);
                    if (index == 0) break;                          // the array ends at index 0
                    MemorySegment name = all.get(ADDRESS, off + 8);
                    PyTuple t = new PyTuple();
                    t.items.add(index & 0xffffffffL);
                    t.items.add(name.address() == 0L ? "" : fsText(name));
                    out.add(t);
                }
                return out;
            } finally {
                IF_FREENAMEINDEX.invokeExact(p);
            }
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    private static Object nameToIndex(byte[] name) {
        MemorySegment cs = PosixNative.tl().cs;
        try (Arena a = Arena.ofConfined()) {
            int r = (int) IF_NAMETOINDEX.invokeExact(cs, cString(a, name));
            if (r == 0) throw PosixNative.osError(PosixNative.errno(cs), null);
            return r & 0xffffffffL;
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    private static Object indexToName(int index) {
        MemorySegment cs = PosixNative.tl().cs;
        try (Arena a = Arena.ofConfined()) {
            MemorySegment buf = a.allocate(IF_NAMESIZE + 16L);      // IF_NAMESIZE plus slack; the NUL is always inside
            MemorySegment r = (MemorySegment) IF_INDEXTONAME.invokeExact(cs, index, buf);
            if (r.address() == 0L) throw PosixNative.osError(PosixNative.errno(cs), null);
            return fsText(buf);
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }
}
