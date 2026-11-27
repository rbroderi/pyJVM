// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.ADDRESS_UNALIGNED;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_INT_UNALIGNED;
import static java.lang.foreign.ValueLayout.JAVA_SHORT_UNALIGNED;
import static pyjvm315.runtime.NativeTypes.fn;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.math.BigInteger;
import java.util.List;
import java.util.Map;

/**
 * Python address to {@code sockaddr} and back for {@code AF_INET}, {@code AF_INET6} and {@code AF_UNIX} (n3_plan 1.4), and
 * the module functions {@code inet_aton}, {@code inet_ntoa}, {@code inet_pton}, {@code inet_ntop}, {@code htons},
 * {@code ntohs}, {@code htonl} and {@code ntohl}. POSIX only; never loaded on Windows.
 * <p>
 * {@link #encode} and {@link #decode} are package-private for the socket methods (tickets 3, 6, 7, 9); they take the
 * family as an int and a native {@link #STORAGE}-byte buffer ({@code sockaddr_storage}, any alignment), not the socket
 * object. Checks run in CPython's order (measured, {@code work/n3/measure/addr-probe*.txt}): tuple and arity, host
 * conversion, the type of port, flowinfo and scope id (a port beyond a C int is already an OverflowError there),
 * {@link #setipaddr}, the port range, the flowinfo range. {@link #setipaddr} is where DNS can happen: it never queries a
 * resolver for {@code ""}, {@code "<broadcast>"}, {@code "255.255.255.255"} or a literal that {@code inet_pton} accepts.
 * <p>
 * Host conversion is CPython's {@code idna_converter}: an ASCII {@code str} is used as it is; a non-ASCII {@code str} goes
 * through the {@code idna} codec, and any failure of that call is {@code TypeError('encoding of hostname failed')}. Known
 * gap (owner decision, N3 ticket 4): until pyJVM has {@code unicodedata} the codec cannot be imported, so every non-ASCII
 * host fails that way.
 */
final class PosixSockAddr {
    private PosixSockAddr() {}

    static final int AF_UNIX = 1, AF_INET = 2, AF_INET6 = 10;
    /** Size of the {@code sockaddr_storage} buffers every caller passes. */
    static final int STORAGE = 128;
    private static final int SUN_PATH = 108;

    private static final MethodHandle INET_PTON = PosixNative.fn("inet_pton", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, ADDRESS));
    private static final MethodHandle INET_NTOP = PosixNative.fn("inet_ntop", FunctionDescriptor.of(ADDRESS, JAVA_INT, ADDRESS, ADDRESS, JAVA_INT));
    private static final MethodHandle INET_ATON = PosixNative.fnNoCapture("inet_aton", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS));
    /** Package-private: ticket 7's resolver reuses them. */
    static final MethodHandle GETADDRINFO = PosixNative.fn("getaddrinfo", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, ADDRESS, ADDRESS));
    static final MethodHandle FREEADDRINFO = PosixNative.fnNoCapture("freeaddrinfo", FunctionDescriptor.ofVoid(ADDRESS));

    static void install(PyModule m) {
        fn(m, "inet_aton", (a, k) -> inetAton(one("_socket.inet_aton", a, k)));
        fn(m, "inet_ntoa", (a, k) -> inetNtoa(one("_socket.inet_ntoa", a, k)));
        fn(m, "inet_pton", (a, k) -> { two("inet_pton", a, k); return inetPton(a.get(0), a.get(1)); });
        fn(m, "inet_ntop", (a, k) -> { two("inet_ntop", a, k); return inetNtop(a.get(0), a.get(1)); });
        fn(m, "htons", (a, k) -> htons(one("_socket.htons", a, k), "htons"));
        fn(m, "ntohs", (a, k) -> htons(one("_socket.ntohs", a, k), "ntohs"));
        fn(m, "htonl", (a, k) -> htonl(one("_socket.htonl", a, k)));
        fn(m, "ntohl", (a, k) -> htonl(one("_socket.ntohl", a, k)));
    }

    // ---- argument helpers -------------------------------------------------------------------------

    private static Object one(String name, List<Object> a, Map<Object, Object> k) {
        if (!k.isEmpty()) throw SocketCommon.takesNoKeywords(name + "()");
        if (a.size() != 1) throw SocketCommon.takesExactlyOne(name + "()", a.size());
        return a.get(0);
    }

    private static void two(String name, List<Object> a, Map<Object, Object> k) {
        if (!k.isEmpty()) throw SocketCommon.takesNoKeywords(name + "()");
        if (a.size() != 2) throw new PyException("TypeError", name + "() takes exactly 2 arguments (" + a.size() + " given)");
    }

    /** The {@code i} format of {@code PyArg_ParseTuple}: an index-like value that fits a C int. */
    private static int cInt(Object o) {
        BigInteger v = BuiltinsExtra.rangeIndex(o);
        if (v.bitLength() > 31) throw new PyException("OverflowError", v.signum() > 0 ? "signed integer is greater than maximum" : "signed integer is less than minimum");
        return v.intValue();
    }

    /** The {@code s} format: a str (any subclass) as UTF-8 without NUL. {@code pos} 0 prints no argument number. */
    private static byte[] cStr(Object o, String fname, int pos) {
        Object u = NativeSubclass.unwrap(o);
        if (!(u instanceof String s)) {
            throw new PyException("TypeError", fname + "() argument " + (pos == 0 ? "" : pos + " ") + "must be str, not " + (u == null ? "None" : PyRuntime.typeName(u)));
        }
        byte[] b = Codecs.encode(s, "utf-8", "strict");
        for (byte x : b) if (x == 0) throw new PyException("ValueError", "embedded null character");
        return b;
    }

    private static MemorySegment cBytes(Arena a, byte[] b) {
        MemorySegment seg = a.allocate(b.length + 1L);
        MemorySegment.copy(b, 0, seg, JAVA_BYTE, 0, b.length);
        return seg;
    }

    private static PyTuple tuple(Object... items) {
        PyTuple t = new PyTuple();
        for (Object o : items) t.items.add(o);
        return t;
    }

    // ---- inet_* -----------------------------------------------------------------------------------

    private static Object inetAton(Object arg) {
        byte[] name = cStr(arg, "inet_aton", 0);
        try (Arena a = Arena.ofConfined()) {
            MemorySegment out = a.allocate(8);
            int r = (int) INET_ATON.invokeExact(cBytes(a, name), out);
            if (r == 0) throw new PyException("OSError", "illegal IP address string passed to inet_aton");
            return new PyBytes(out.asSlice(0, 4).toArray(JAVA_BYTE));
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    private static Object inetNtoa(Object arg) {
        byte[] b = IoUtil.bytesLike(arg);
        if (b.length != 4) throw new PyException("OSError", "packed IP wrong length for inet_ntoa");
        return ipv4Text(b);
    }

    private static Object inetPton(Object afArg, Object strArg) {
        int af = cInt(afArg);
        byte[] name = cStr(strArg, "inet_pton", 2);
        MemorySegment cs = PosixNative.tl().cs;
        try (Arena a = Arena.ofConfined()) {
            MemorySegment out = a.allocate(32);
            int r = (int) INET_PTON.invokeExact(cs, af, cBytes(a, name), out);
            if (r < 0) throw PosixNative.osError(PosixNative.errno(cs), null);
            if (r == 0) throw new PyException("OSError", "illegal IP address string passed to inet_pton");
            return new PyBytes(out.asSlice(0, af == AF_INET ? 4 : 16).toArray(JAVA_BYTE));
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    private static Object inetNtop(Object afArg, Object bufArg) {
        int af = cInt(afArg);
        byte[] b = IoUtil.bytesLike(bufArg);
        if (af == AF_INET) { if (b.length != 4) throw new PyException("ValueError", "invalid length of packed IP address string"); }
        else if (af == AF_INET6) { if (b.length != 16) throw new PyException("ValueError", "invalid length of packed IP address string"); }
        else throw new PyException("ValueError", "unknown address family " + af);
        return ntop(af, b);
    }

    /** {@code inet_ntop(3)} of 4 or 16 address bytes. */
    private static String ntop(int af, byte[] b) {
        MemorySegment cs = PosixNative.tl().cs;
        try (Arena a = Arena.ofConfined()) {
            MemorySegment in = a.allocate(16);
            MemorySegment.copy(b, 0, in, JAVA_BYTE, 0, b.length);
            MemorySegment buf = a.allocate(64);
            MemorySegment r = (MemorySegment) INET_NTOP.invokeExact(cs, af, in, buf, 64);
            if (r.address() == 0) throw PosixNative.osError(PosixNative.errno(cs), null);
            return buf.getString(0);
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    private static String ipv4Text(byte[] b) {
        return (b[0] & 0xff) + "." + (b[1] & 0xff) + "." + (b[2] & 0xff) + "." + (b[3] & 0xff);
    }

    // ---- byte order (3.8: the texts change with the lane) -----------------------------------------

    private static Object htons(Object o, String name) {
        long v;
        if (LangVersion.atLeast(3, 14)) {
            v = unsignedArg(o, 0xffffL, "Python int too large for C uint16_t");
        } else {
            BigInteger b = BuiltinsExtra.rangeIndex(o);
            if (b.bitLength() > 31) throw new PyException("OverflowError", "Python int too large to convert to C int");
            if (b.signum() < 0) throw new PyException("OverflowError", name + ": can't convert negative Python int to C 16-bit unsigned integer");
            if (b.intValue() > 0xffff) throw new PyException("OverflowError", name + ": Python int too large to convert to C 16-bit unsigned integer");
            v = b.longValue();
        }
        return Long.reverseBytes(v) >>> 48;
    }

    private static Object htonl(Object o) {
        long v;
        if (LangVersion.atLeast(3, 14)) {
            v = unsignedArg(o, 0xffffffffL, "Python int too large for C uint32_t");
        } else {
            Object u = NativeSubclass.unwrap(o);
            if (!(u instanceof Long || u instanceof BigInteger || u instanceof Boolean))
                throw new PyException("TypeError", "expected int, " + PyRuntime.typeName(u) + " found");
            BigInteger b = PyRuntime.bigInt(u);
            if (b.signum() < 0) throw new PyException("OverflowError", "can't convert negative value to unsigned int");
            if (b.bitLength() > 64) throw new PyException("OverflowError", "Python int too large to convert to C unsigned long");
            if (b.bitLength() > 32) throw new PyException("OverflowError", "int larger than 32 bits");
            v = b.longValue();
        }
        return Long.reverseBytes(v) >>> 32;
    }

    /** 3.14+: any index-like value in {@code [0, max]}; negative is ValueError. */
    private static long unsignedArg(Object o, long max, String tooBig) {
        BigInteger b = BuiltinsExtra.rangeIndex(o);
        if (b.signum() < 0) throw new PyException("ValueError", "Cannot convert negative int");
        if (b.bitLength() > 63 || b.longValue() > max) throw new PyException("OverflowError", tooBig);
        return b.longValue();
    }

    // ---- host names -------------------------------------------------------------------------------

    /**
     * CPython's {@code idna_converter}: bytes and bytearray as they are, an ASCII str as it is, any other str through
     * the {@code idna} codec (any failure is {@code TypeError('encoding of hostname failed')}), anything else
     * {@code TypeError}; then no NUL byte.
     */
    static byte[] hostBytes(Object o) {
        Object u = NativeSubclass.unwrap(o);
        byte[] b;
        if (u instanceof PyBytes || u instanceof PyByteArray) b = ((PyByteSequence) u).toByteArray();
        else if (u instanceof String s) {
            boolean ascii = true;
            for (int i = 0; i < s.length(); i++) if (s.charAt(i) >= 128) { ascii = false; break; }
            if (ascii) b = s.getBytes(java.nio.charset.StandardCharsets.ISO_8859_1);
            else {
                try {
                    b = IoUtil.bytesLike(PyRuntime.callMethod(s, "encode", new Object[]{"idna"}));
                } catch (PyException e) {
                    throw new PyException("TypeError", "encoding of hostname failed");
                }
            }
        } else throw new PyException("TypeError", "str, bytes or bytearray expected, not " + PyRuntime.typeName(u));
        for (byte x : b) if (x == 0) throw new PyException("TypeError", "host name must not contain null character");
        return b;
    }

    private static final String[] GAI_TEXT = {
        "Bad value for ai_flags", "Name or service not known", "Temporary failure in name resolution",
        "Non-recoverable failure in name resolution", "No address associated with hostname", "ai_family not supported",
        "ai_socktype not supported", "Servname not supported for ai_socktype", "Address family for hostname not supported",
        "Memory allocation failure", "System error", "Result too large for supplied buffer"};

    /** {@code gai_strerror} for a negative {@code EAI_*} code (glibc 2.39 texts; the table of n3_plan 3.3). */
    static String gaiText(int code) {
        if (code <= -1 && code >= -12) return GAI_TEXT[-code - 1];
        if (code == -101) return "Request canceled";
        return "Unknown error";
    }

    /** {@code gaierror(code, text)}; {@code EAI_SYSTEM} is the {@code OSError} of the captured errno instead. */
    static PyException gaiError(int code, int errno) {
        if (code == -11) return PosixNative.osError(errno, null);
        return PyRuntime.userException(PyRuntime.instantiate(PosixSocketModule.gaierror, new Object[]{(long) code, gaiText(code)}));
    }

    /**
     * CPython's {@code setipaddr} for {@code AF_INET} or {@code AF_INET6}: fills {@code sa} (a zeroed
     * {@link #STORAGE}-byte buffer) and returns the address length. {@code ""} is the wildcard, {@code "<broadcast>"} and
     * {@code "255.255.255.255"} are the IPv4 broadcast address (other families: {@code OSError('address family
     * mismatched')}), a literal of the family is parsed by {@code inet_pton}; everything else goes to
     * {@code getaddrinfo(name, NULL, {ai_family})} and the first result (which is where a resolver may be asked).
     */
    static int setipaddr(byte[] name, int af, MemorySegment sa) {
        if (name.length == 0) {
            sa.set(JAVA_SHORT_UNALIGNED, 0, (short) af);
            return af == AF_INET ? 16 : 28;
        }
        String s = new String(name, java.nio.charset.StandardCharsets.ISO_8859_1);
        if (s.equals("255.255.255.255") || s.equals("<broadcast>")) {
            if (af != AF_INET) throw new PyException("OSError", "address family mismatched");
            sa.set(JAVA_SHORT_UNALIGNED, 0, (short) AF_INET);
            for (int i = 4; i < 8; i++) sa.set(JAVA_BYTE, i, (byte) 0xff);
            return 16;
        }
        MemorySegment cs = PosixNative.tl().cs;
        try (Arena a = Arena.ofConfined()) {
            MemorySegment cname = cBytes(a, name);
            MemorySegment addr = a.allocate(16);
            if ((int) INET_PTON.invokeExact(cs, af, cname, addr) > 0) {
                sa.set(JAVA_SHORT_UNALIGNED, 0, (short) af);
                if (af == AF_INET) { MemorySegment.copy(addr, 0, sa, 4, 4); return 16; }
                MemorySegment.copy(addr, 0, sa, 8, 16);
                return 28;
            }
            MemorySegment hints = a.allocate(48);
            hints.set(JAVA_INT_UNALIGNED, 4, af);
            MemorySegment resCell = a.allocate(8);
            int rc = (int) GETADDRINFO.invokeExact(cs, cname, MemorySegment.NULL, hints, resCell);
            if (rc != 0) throw gaiError(rc, rc == -11 ? PosixNative.errno(cs) : 0);
            MemorySegment res = resCell.get(ADDRESS_UNALIGNED, 0);
            try {
                MemorySegment ai = res.reinterpret(48);
                int len = ai.get(JAVA_INT_UNALIGNED, 16);
                MemorySegment ad = ai.get(ADDRESS_UNALIGNED, 24).reinterpret(Math.max(len, 0));
                int n = Math.min(len, STORAGE);
                MemorySegment.copy(ad, 0, sa, 0, n);
                return n;
            } finally {
                FREEADDRINFO.invokeExact(res);
            }
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    // ---- encode: Python address to sockaddr -------------------------------------------------------

    /**
     * CPython's {@code getsockaddrarg}: converts {@code address} for a socket of {@code family} into {@code sa}, a native
     * buffer of at least {@link #STORAGE} bytes (zeroed here), and returns the address length. {@code caller} prefixes the
     * texts ({@code "bind"} gives {@code "bind(): AF_INET address must be tuple, not list"}). A family this module does
     * not handle is {@code OSError("<caller>(): bad family")}. Where {@code PosixModule.cwd} is set a relative
     * {@code AF_UNIX} path is joined to it (the JVM cannot {@code chdir}).
     */
    static int encode(int family, Object address, String caller, MemorySegment sa) {
        sa.asSlice(0, STORAGE).fill((byte) 0);
        Object addr = NativeSubclass.unwrap(address);
        switch (family) {
            case AF_UNIX: return encodeUnix(addr, sa);
            case AF_INET: {
                if (!(addr instanceof PyTuple t)) throw new PyException("TypeError", caller + "(): AF_INET address must be tuple, not " + PyRuntime.typeName(addr));
                if (t.items.size() != 2) throw new PyException("TypeError", "AF_INET address must be a pair (host, port)");
                byte[] host = hostBytes(t.items.get(0));
                BigInteger port = portArg(t.items.get(1), caller);
                int len = setipaddr(host, AF_INET, sa);
                checkPort(port, caller);
                putPort(sa, port.intValue());
                return len;
            }
            case AF_INET6: {
                if (!(addr instanceof PyTuple t)) throw new PyException("TypeError", caller + "(): AF_INET6 address must be tuple, not " + PyRuntime.typeName(addr));
                int n = t.items.size();
                if (n < 2 || n > 4) throw new PyException("TypeError", "AF_INET6 address must be a tuple (host, port[, flowinfo[, scopeid]])");
                byte[] host = hostBytes(t.items.get(0));
                BigInteger port = portArg(t.items.get(1), caller);
                long flow = n > 2 ? PosixArgs.uintMask(t.items.get(2)) & 0xffffffffL : 0;
                long scope = n > 3 ? PosixArgs.uintMask(t.items.get(3)) & 0xffffffffL : 0;
                int len = setipaddr(host, AF_INET6, sa);
                checkPort(port, caller);
                if (flow > 0xfffff) throw new PyException("OverflowError", caller + "(): flowinfo must be 0-1048575.");
                putPort(sa, port.intValue());
                sa.set(JAVA_BYTE, 4, (byte) (flow >> 24)); sa.set(JAVA_BYTE, 5, (byte) (flow >> 16));
                sa.set(JAVA_BYTE, 6, (byte) (flow >> 8)); sa.set(JAVA_BYTE, 7, (byte) flow);
                sa.set(JAVA_INT_UNALIGNED, 24, (int) scope);        // host order
                return len;
            }
            default: throw new PyException("OSError", caller + "(): bad family");
        }
    }

    /** The port as an index-like value; beyond a C int it is already an OverflowError (before the host is resolved). */
    private static BigInteger portArg(Object o, String caller) {
        BigInteger v = BuiltinsExtra.rangeIndex(o);
        if (v.bitLength() > 31) throw new PyException("OverflowError", caller + "(): port must be 0-65535.");
        return v;
    }

    private static void checkPort(BigInteger p, String caller) {
        if (p.signum() < 0 || p.intValue() > 0xffff) throw new PyException("OverflowError", caller + "(): port must be 0-65535.");
    }

    private static void putPort(MemorySegment sa, int port) {
        sa.set(JAVA_BYTE, 2, (byte) (port >> 8));
        sa.set(JAVA_BYTE, 3, (byte) port);
    }

    private static int encodeUnix(Object addr, MemorySegment sa) {
        byte[] p;
        if (addr instanceof String s) p = Codecs.encode(s, "utf-8", "surrogateescape");
        else p = IoUtil.bytesLike(addr);
        boolean abstractName = p.length > 0 && p[0] == 0;
        Object cwd = PosixModule.cwd;
        if (!abstractName && p.length > 0 && p[0] != '/' && cwd != null) {
            byte[] c = Codecs.encode(cwd.toString(), "utf-8", "surrogateescape");
            byte[] j = new byte[c.length + 1 + p.length];
            System.arraycopy(c, 0, j, 0, c.length);
            j[c.length] = '/';
            System.arraycopy(p, 0, j, c.length + 1, p.length);
            p = j;
        }
        if (abstractName ? p.length > SUN_PATH : p.length >= SUN_PATH) throw new PyException("OSError", "AF_UNIX path too long");
        sa.set(JAVA_SHORT_UNALIGNED, 0, (short) AF_UNIX);
        MemorySegment.copy(p, 0, sa, JAVA_BYTE, 2, p.length);
        // CPython counts the trailing NUL of a path name (2 + len + 1); Linux measures the path itself, so 2 + len
        // (plan 1.4) binds and connects to the same file, and getsockname reports the same name.
        return 2 + p.length;
    }

    // ---- decode: sockaddr to Python address -------------------------------------------------------

    /**
     * CPython's {@code makesockaddr}: {@code sa} is a native buffer of {@link #STORAGE} bytes the kernel filled (zeroed
     * beforehand), {@code len} the length it reported. Length 0 is {@code None}. {@code AF_INET} gives
     * {@code (text, port)}, {@code AF_INET6} {@code (text, port, flowinfo, scope_id)}, {@code AF_UNIX} a str (path up
     * to the first NUL, surrogateescape) or, for an abstract name, a bytes object of every byte after the family; any
     * other family {@code (family, bytes of the 14-byte sa_data)}.
     */
    static Object decode(MemorySegment sa, int len) {
        if (len == 0) return null;
        int family = sa.get(JAVA_SHORT_UNALIGNED, 0) & 0xffff;
        switch (family) {
            case AF_INET:
                return tuple(ipv4Text(sa.asSlice(4, 4).toArray(JAVA_BYTE)), (long) port(sa));
            case AF_INET6: {
                byte[] ip = sa.asSlice(8, 16).toArray(JAVA_BYTE);
                long flow = Integer.toUnsignedLong(Integer.reverseBytes(sa.get(JAVA_INT_UNALIGNED, 4)));
                long scope = Integer.toUnsignedLong(sa.get(JAVA_INT_UNALIGNED, 24));
                return tuple(ntop(AF_INET6, ip), (long) port(sa), flow, scope);
            }
            case AF_UNIX: {
                int n = Math.max(0, Math.min(len - 2, SUN_PATH));
                if (n == 0) return "";
                byte[] p = sa.asSlice(2, n).toArray(JAVA_BYTE);
                if (p[0] == 0) return new PyBytes(p);
                int end = 0;
                while (end < n && p[end] != 0) end++;
                return Codecs.decode(java.util.Arrays.copyOf(p, end), "utf-8", "surrogateescape");
            }
            default:
                return tuple((long) family, new PyBytes(sa.asSlice(2, 14).toArray(JAVA_BYTE)));
        }
    }

    private static int port(MemorySegment sa) {
        return ((sa.get(JAVA_BYTE, 2) & 0xff) << 8) | (sa.get(JAVA_BYTE, 3) & 0xff);
    }
}
