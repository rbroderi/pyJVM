// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.ADDRESS_UNALIGNED;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_INT_UNALIGNED;
import static java.lang.foreign.ValueLayout.JAVA_LONG;
import static java.lang.foreign.ValueLayout.JAVA_SHORT_UNALIGNED;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * The resolver functions of {@code _socket}: {@code getaddrinfo}, {@code getnameinfo}, {@code gethostbyname},
 * {@code gethostbyname_ex} and {@code gethostbyaddr} (n3_plan 1.1, 1.7). POSIX only; never loaded on Windows.
 * <p>
 * {@code getaddrinfo} and {@code getnameinfo} return an {@code EAI_*} code ({@code EAI_SYSTEM} means "see errno", so both
 * handles capture errno); the list {@code getaddrinfo} returns is walked through {@code ai_next} and handed back with
 * {@code freeaddrinfo} in a {@code finally}, every string and address is copied to the Java heap before that. The
 * {@code gethostby*_r} functions return an error number and a result pointer: the result cell (NULL = failure) decides,
 * and the {@code h_errno} cell is read only for a failure ({@code glibc} does not reset it on success). Failures are
 * {@code herror(h_errno, hstrerror text)}. All native memory lives in a confined arena of the call; no libc state is
 * shared between threads. Behaviour and texts are CPython's, measured in {@code work/n3/measure/m2-31x.txt} and
 * {@code m7_resolver-31x.txt}.
 * <p>
 * getaddrinfo converts the host as CPython's {@code idna_converter} does, as in {@link PosixSockAddr#hostBytes} (owner
 * decision, N3 ticket 4): an ASCII {@code str} is used as it is, a non-ASCII one goes through the {@code idna} codec and
 * any failure is {@code TypeError('encoding of hostname failed')}. gethostbyname, gethostbyname_ex and gethostbyaddr
 * parse with {@code "et"} and the {@code idna} encoding (measured: a lone surrogate gives the codec's own
 * UnicodeEncodeError, not UTF-8's), so the codec's exception is not replaced. Known gaps while pyJVM has no
 * {@code unicodedata}: non-ASCII names fail, and the {@code UnicodeError}s the codec raises for ASCII names
 * ({@code "a" * 70}, an empty label) are not raised.
 */
final class PosixResolver {
    private PosixResolver() {}

    private static final int AF_UNSPEC = 0, AF_INET = PosixSockAddr.AF_INET, AF_INET6 = PosixSockAddr.AF_INET6;
    private static final int SOCK_DGRAM = 2, AI_PASSIVE = 1, AI_NUMERICHOST = 4;
    private static final int ERANGE = 34, EAFNOSUPPORT = 97;
    private static final long BUF_LIMIT = 64L << 20;

    private static final MethodHandle INET_PTON = PosixNative.fn("inet_pton", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, ADDRESS));
    private static final MethodHandle GETNAMEINFO = PosixNative.fn("getnameinfo",
        FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, ADDRESS, JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT));
    private static final MethodHandle GETHOSTBYNAME_R = PosixNative.fnNoCapture("gethostbyname_r",
        FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, ADDRESS, JAVA_LONG, ADDRESS, ADDRESS));
    private static final MethodHandle GETHOSTBYADDR_R = PosixNative.fnNoCapture("gethostbyaddr_r",
        FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS, ADDRESS, JAVA_LONG, ADDRESS, ADDRESS));

    static void install(PyModule m) {
        NativeTypes.fn(m, "getaddrinfo", (a, k) -> getaddrinfo(a, k));
        NativeTypes.fn(m, "getnameinfo", (a, k) -> getnameinfo(a, k));
        NativeTypes.fn(m, "gethostbyname", (a, k) -> {
            Object arg = oneHost("gethostbyname", a, k);
            byte[] name = hostName(arg, "gethostbyname");
            if (SysExtras.auditing()) SysExtras.audit("socket.gethostbyname", arg);
            return hostByName(name);
        });
        NativeTypes.fn(m, "gethostbyname_ex", (a, k) -> {
            Object arg = oneHost("gethostbyname_ex", a, k);
            byte[] name = hostName(arg, "gethostbyname_ex");
            if (SysExtras.auditing()) SysExtras.audit("socket.gethostbyname", arg);
            return hostByNameEx(name);
        });
        NativeTypes.fn(m, "gethostbyaddr", (a, k) -> {
            Object arg = oneHost("gethostbyaddr", a, k);
            byte[] name = hostName(arg, "gethostbyaddr");
            if (SysExtras.auditing()) SysExtras.audit("socket.gethostbyaddr", arg);
            return hostByAddr(name);
        });
    }

    // ---- argument helpers -------------------------------------------------------------------------

    /** {@code PyArg_ParseTuple(args, "O&:name", ...)}: no keywords, exactly one argument. */
    private static Object oneHost(String fn, List<Object> a, Map<Object, Object> k) {
        if (!k.isEmpty()) throw new PyException("TypeError", fn + "() takes no keyword arguments");
        if (a.size() != 1) throw new PyException("TypeError", fn + "() takes exactly 1 argument (" + a.size() + " given)");
        return a.get(0);
    }

    /** The {@code i} format: an index-like value that fits a C int (the three OverflowError texts are measured). */
    private static int cInt(Object o) {
        BigInteger v = BuiltinsExtra.rangeIndex(o);
        if (v.bitLength() > 63) throw new PyException("OverflowError", "Python int too large to convert to C long");
        long l = v.longValue();
        if (l > Integer.MAX_VALUE) throw new PyException("OverflowError", "signed integer is greater than maximum");
        if (l < Integer.MIN_VALUE) throw new PyException("OverflowError", "signed integer is less than minimum");
        return (int) l;
    }

    /** {@code idna_converter} for {@code name()}: bytes, bytearray, str; the texts of the {@code O&} conversion. */
    private static byte[] hostName(Object o, String fn) {
        Object u = NativeSubclass.unwrap(o);
        if (!(u instanceof PyBytes || u instanceof PyByteArray || u instanceof String))
            throw new PyException("TypeError", fn + "() argument 1 must be str, bytes or bytearray, not " + (u == null ? "None" : PyRuntime.typeName(u)));
        byte[] b = u instanceof String ? idnaBytes((String) u, null) : strBytes(u);
        for (byte x : b)
            if (x == 0)
                throw new PyException("TypeError", fn + "() argument 1 must be encoded string without null bytes, not " + PyRuntime.typeName(u));
        return b;
    }

    /** bytes and bytearray as they are, an ASCII str as it is, any other str through the idna codec. */
    private static byte[] strBytes(Object u) {
        if (u instanceof PyBytes || u instanceof PyByteArray) return ((PyByteSequence) u).toByteArray();
        return idnaBytes((String) u, "encoding of hostname failed");
    }

    /**
     * An ASCII str as it is, any other str through the {@code idna} codec. {@code failure} is the TypeError text that
     * replaces a codec failure ({@code idna_converter}, getaddrinfo); null lets the codec's own exception through
     * ({@code PyArg_Parse "et"} with the {@code idna} encoding, gethostby*: measured, a lone surrogate gives the
     * codec's UnicodeEncodeError).
     */
    private static byte[] idnaBytes(String s, String failure) {
        boolean ascii = true;
        for (int i = 0; i < s.length(); i++) if (s.charAt(i) >= 128) { ascii = false; break; }
        if (ascii) return s.getBytes(StandardCharsets.ISO_8859_1);
        try {
            return IoUtil.bytesLike(PyRuntime.callMethod(s, "encode", new Object[]{"idna"}));
        } catch (PyException e) {
            if (failure == null) throw e;
            throw new PyException("TypeError", failure);
        }
    }

    private static MemorySegment cStr(Arena a, byte[] b) {
        MemorySegment seg = a.allocate(b.length + 1L);          // zero-filled: the last byte is the NUL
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

    /** {@code PyUnicode_FromString} / the {@code s} format of {@code Py_BuildValue}: UTF-8, strict. */
    private static String text(MemorySegment p) {
        return Codecs.decode(cBytes(p), "utf-8", "strict");
    }

    private static PyTuple tuple(Object... items) {
        PyTuple t = new PyTuple();
        for (Object o : items) t.items.add(o);
        return t;
    }

    // ---- getaddrinfo ------------------------------------------------------------------------------

    private static final String[] GAI_NAMES = {"host", "port", "family", "type", "proto", "flags"};

    private static Object getaddrinfo(List<Object> a, Map<Object, Object> k) {
        Object[] p = NativeArgs.parse("getaddrinfo", a, k, GAI_NAMES, 2, 0);
        int family = p[2] == NativeArgs.MISSING ? 0 : cInt(p[2]);
        int type = p[3] == NativeArgs.MISSING ? 0 : cInt(p[3]);
        int proto = p[4] == NativeArgs.MISSING ? 0 : cInt(p[4]);
        int flags = p[5] == NativeArgs.MISSING ? 0 : cInt(p[5]);
        Object hobj = p[0], pobj = p[1];
        byte[] host = null;
        Object hu = NativeSubclass.unwrap(hobj);
        if (hu == null) host = null;
        else if (hu instanceof String || hu instanceof PyBytes) host = strBytes(hu);
        else throw new PyException("TypeError", "getaddrinfo() argument 1 must be string or None");
        byte[] port;
        Object pu = NativeSubclass.unwrap(pobj);
        if (pobj instanceof Long l) port = Long.toString(l).getBytes(StandardCharsets.ISO_8859_1);
        else if (pobj instanceof BigInteger b) port = (b.bitLength() <= 63 ? b.toString() : "-1").getBytes(StandardCharsets.ISO_8859_1);
        else if (pu instanceof String s) port = Codecs.encode(s, "utf-8", "strict");
        else if (pu instanceof PyBytes pb) port = pb.toByteArray();
        else if (pu == null) port = null;
        else throw new PyException("OSError", "Int or String expected");
        if (SysExtras.auditing()) SysExtras.audit("socket.getaddrinfo", hobj, pobj, (long) family, (long) type, (long) proto);
        MemorySegment cs = PosixNative.tl().cs;
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment hints = ar.allocate(48);
            hints.set(JAVA_INT_UNALIGNED, 0, flags);
            hints.set(JAVA_INT_UNALIGNED, 4, family);
            hints.set(JAVA_INT_UNALIGNED, 8, type);
            hints.set(JAVA_INT_UNALIGNED, 12, proto);
            MemorySegment resCell = ar.allocate(8);
            MemorySegment chost = host == null ? MemorySegment.NULL : cStr(ar, host);
            MemorySegment cport = port == null ? MemorySegment.NULL : cStr(ar, port);
            int rc = (int) PosixSockAddr.GETADDRINFO.invokeExact(cs, chost, cport, hints, resCell);
            if (rc != 0) throw PosixSockAddr.gaiError(rc, rc == -11 ? PosixNative.errno(cs) : 0);
            MemorySegment res = resCell.get(ADDRESS_UNALIGNED, 0);
            try {
                List<Object> all = new ArrayList<>();
                for (MemorySegment cur = res; cur.address() != 0L; ) {
                    MemorySegment ai = cur.reinterpret(48);
                    int len = ai.get(JAVA_INT_UNALIGNED, 16);
                    MemorySegment sa = ar.allocate(PosixSockAddr.STORAGE);
                    int n = Math.min(Math.max(len, 0), PosixSockAddr.STORAGE);
                    MemorySegment src = ai.get(ADDRESS_UNALIGNED, 24);
                    if (n > 0) MemorySegment.copy(src.reinterpret(n), 0, sa, 0, n);
                    MemorySegment canon = ai.get(ADDRESS_UNALIGNED, 32);
                    all.add(tuple((long) ai.get(JAVA_INT_UNALIGNED, 4), (long) ai.get(JAVA_INT_UNALIGNED, 8), (long) ai.get(JAVA_INT_UNALIGNED, 12),
                        canon.address() == 0L ? "" : text(canon), PosixSockAddr.decode(sa, n)));
                    cur = ai.get(ADDRESS_UNALIGNED, 40);
                }
                return all;
            } finally {
                PosixSockAddr.FREEADDRINFO.invokeExact(res);
            }
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    // ---- getnameinfo ------------------------------------------------------------------------------

    private static final String ILLEGAL_SA = "getnameinfo(): illegal sockaddr argument";

    private static Object getnameinfo(List<Object> a, Map<Object, Object> k) {
        if (!k.isEmpty()) throw new PyException("TypeError", "getnameinfo() takes no keyword arguments");
        if (a.size() != 2) throw new PyException("TypeError", "getnameinfo() takes exactly 2 arguments (" + a.size() + " given)");
        Object sa = a.get(0);
        int flags = cInt(a.get(1));
        Object su = NativeSubclass.unwrap(sa);
        if (!(su instanceof PyTuple t)) throw new PyException("TypeError", "getnameinfo() argument 1 must be a tuple");
        int n = t.items.size();
        if (n < 2 || n > 4) throw new PyException("TypeError", ILLEGAL_SA);
        Object hu = NativeSubclass.unwrap(t.items.get(0));
        if (!(hu instanceof String hs)) throw new PyException("TypeError", ILLEGAL_SA);
        byte[] host = Codecs.encode(hs, "utf-8", "strict");
        for (byte x : host) if (x == 0) throw new PyException("ValueError", "embedded null character");
        int port = cInt(t.items.get(1));
        long flow = n > 2 ? PosixArgs.uintMask(t.items.get(2)) & 0xffffffffL : 0;
        int scope = n > 3 ? PosixArgs.uintMask(t.items.get(3)) : 0;
        if (flow > 0xfffff) throw new PyException("OverflowError", "getnameinfo(): flowinfo must be 0-1048575.");
        if (SysExtras.auditing()) SysExtras.audit("socket.getnameinfo", sa);
        MemorySegment cs = PosixNative.tl().cs;
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment hints = ar.allocate(48);
            hints.set(JAVA_INT_UNALIGNED, 0, AI_NUMERICHOST);           // never a name resolution
            hints.set(JAVA_INT_UNALIGNED, 4, AF_UNSPEC);
            hints.set(JAVA_INT_UNALIGNED, 8, SOCK_DGRAM);               // make a numeric port happy
            MemorySegment resCell = ar.allocate(8);
            MemorySegment chost = cStr(ar, host);
            MemorySegment cport = cStr(ar, Integer.toString(port).getBytes(StandardCharsets.ISO_8859_1));
            int rc = (int) PosixSockAddr.GETADDRINFO.invokeExact(cs, chost, cport, hints, resCell);
            if (rc != 0) throw PosixSockAddr.gaiError(rc, rc == -11 ? PosixNative.errno(cs) : 0);
            MemorySegment res = resCell.get(ADDRESS_UNALIGNED, 0);
            try {
                MemorySegment ai = res.reinterpret(48);
                if (ai.get(ADDRESS_UNALIGNED, 40).address() != 0L) throw new PyException("OSError", "sockaddr resolved to multiple addresses");
                int family = ai.get(JAVA_INT_UNALIGNED, 4);
                int len = Math.min(Math.max(ai.get(JAVA_INT_UNALIGNED, 16), 0), PosixSockAddr.STORAGE);
                MemorySegment addr = ar.allocate(PosixSockAddr.STORAGE);
                if (len > 0) MemorySegment.copy(ai.get(ADDRESS_UNALIGNED, 24).reinterpret(len), 0, addr, 0, len);
                if (family == AF_INET) {
                    if (n != 2) throw new PyException("OSError", "IPv4 sockaddr must be 2 tuple");
                } else if (family == AF_INET6) {
                    addr.set(JAVA_BYTE, 4, (byte) (flow >> 24)); addr.set(JAVA_BYTE, 5, (byte) (flow >> 16));
                    addr.set(JAVA_BYTE, 6, (byte) (flow >> 8)); addr.set(JAVA_BYTE, 7, (byte) flow);
                    addr.set(JAVA_INT_UNALIGNED, 24, scope);
                }
                MemorySegment hbuf = ar.allocate(1025 + 16), sbuf = ar.allocate(32 + 16);
                int r2 = (int) GETNAMEINFO.invokeExact(cs, addr, len, hbuf, 1025, sbuf, 32, flags);
                if (r2 != 0) throw PosixSockAddr.gaiError(r2, r2 == -11 ? PosixNative.errno(cs) : 0);
                return tuple(text(hbuf), text(sbuf));
            } finally {
                PosixSockAddr.FREEADDRINFO.invokeExact(res);
            }
        } catch (Throwable t2) { throw PosixNative.rethrow(t2); }
    }

    // ---- setipaddr for AF_UNSPEC (gethostbyaddr) --------------------------------------------------

    /**
     * CPython's {@code setipaddr(name, sa, size, AF_UNSPEC)}: {@code ""} is the wildcard (a {@code getaddrinfo(NULL, "0",
     * AI_PASSIVE)} that must give one address), {@code "<broadcast>"} and {@code "255.255.255.255"} the IPv4 broadcast
     * address, a literal IPv4 or IPv6 address (no {@code %}) is parsed by {@code inet_pton}, anything else is resolved
     * with {@code getaddrinfo(name, NULL, {AF_UNSPEC})} and the first result is used. {@code sa} is a zeroed
     * {@link PosixSockAddr#STORAGE}-byte buffer; returns the address length.
     */
    private static int setipaddrAny(Arena ar, byte[] name, MemorySegment sa) {
        MemorySegment cs = PosixNative.tl().cs;
        try {
            String s = new String(name, StandardCharsets.ISO_8859_1);
            if (s.equals("255.255.255.255") || s.equals("<broadcast>")) {
                sa.set(JAVA_SHORT_UNALIGNED, 0, (short) AF_INET);
                for (int i = 4; i < 8; i++) sa.set(JAVA_BYTE, i, (byte) 0xff);
                return 16;
            }
            MemorySegment cname = cStr(ar, name);
            if (name.length > 0) {
                MemorySegment addr = ar.allocate(16);
                if ((int) INET_PTON.invokeExact(cs, AF_INET, cname, addr) > 0) {
                    sa.set(JAVA_SHORT_UNALIGNED, 0, (short) AF_INET);
                    MemorySegment.copy(addr, 0, sa, 4, 4);
                    return 16;
                }
                if (s.indexOf('%') < 0 && (int) INET_PTON.invokeExact(cs, AF_INET6, cname, addr) > 0) {
                    sa.set(JAVA_SHORT_UNALIGNED, 0, (short) AF_INET6);
                    MemorySegment.copy(addr, 0, sa, 8, 16);
                    return 28;
                }
            }
            MemorySegment hints = ar.allocate(48);
            MemorySegment resCell = ar.allocate(8);
            MemorySegment host = cname, svc = MemorySegment.NULL;
            if (name.length == 0) {
                hints.set(JAVA_INT_UNALIGNED, 0, AI_PASSIVE);
                hints.set(JAVA_INT_UNALIGNED, 8, SOCK_DGRAM);
                host = MemorySegment.NULL;
                svc = cStr(ar, new byte[]{'0'});
            }
            int rc = (int) PosixSockAddr.GETADDRINFO.invokeExact(cs, host, svc, hints, resCell);
            if (rc != 0) throw PosixSockAddr.gaiError(rc, rc == -11 ? PosixNative.errno(cs) : 0);
            MemorySegment res = resCell.get(ADDRESS_UNALIGNED, 0);
            try {
                MemorySegment ai = res.reinterpret(48);
                if (name.length == 0 && ai.get(ADDRESS_UNALIGNED, 40).address() != 0L)
                    throw new PyException("OSError", "wildcard resolved to multiple address");
                int fam = ai.get(JAVA_INT_UNALIGNED, 4);
                if (fam != AF_INET && fam != AF_INET6) throw new PyException("OSError", "unknown address family");
                int len = Math.min(Math.max(ai.get(JAVA_INT_UNALIGNED, 16), 0), PosixSockAddr.STORAGE);
                if (len > 0) MemorySegment.copy(ai.get(ADDRESS_UNALIGNED, 24).reinterpret(len), 0, sa, 0, len);
                return len;
            } finally {
                PosixSockAddr.FREEADDRINFO.invokeExact(res);
            }
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    // ---- gethostby* -------------------------------------------------------------------------------

    private static Object hostByName(byte[] name) {
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment sa = ar.allocate(PosixSockAddr.STORAGE);
            PosixSockAddr.setipaddr(name, AF_INET, sa);
            return addrText(ar, AF_INET, sa, 4);
        }
    }

    /** The numeric text of the address at {@code addr + off} (4 or 16 bytes), through {@code PosixSockAddr.decode}. */
    private static String addrText(Arena ar, int af, MemorySegment src, long off) {
        MemorySegment sa = ar.allocate(PosixSockAddr.STORAGE);
        sa.set(JAVA_SHORT_UNALIGNED, 0, (short) af);
        int n = af == AF_INET ? 4 : 16;
        MemorySegment.copy(src, off, sa, af == AF_INET ? 4 : 8, n);
        return (String) ((PyTuple) PosixSockAddr.decode(sa, af == AF_INET ? 16 : 28)).items.get(0);
    }

    private static Object hostByNameEx(byte[] name) {
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment sa = ar.allocate(PosixSockAddr.STORAGE);
            PosixSockAddr.setipaddr(name, AF_INET, sa);
            MemorySegment cname = cStr(ar, name);
            MemorySegment rec = ar.allocate(32, 8), cell = ar.allocate(8, 8), herr = ar.allocate(8, 8);
            long size = 16384;
            while (true) {
                try (Arena attempt = Arena.ofConfined()) {
                    MemorySegment buf = attempt.allocate(size, 8);
                    cell.set(ADDRESS, 0, MemorySegment.NULL);
                    herr.set(JAVA_INT, 0, 0);
                    int rc = (int) GETHOSTBYNAME_R.invokeExact(cname, rec, buf, size, cell, herr);
                    if (rc != ERANGE) {
                        if (cell.get(ADDRESS, 0).address() == 0L) throw herror(herr.get(JAVA_INT, 0));
                        return hostResult(ar, rec, AF_INET);
                    }
                }
                size *= 2;
                if (size > BUF_LIMIT) throw new PyException("MemoryError", null);
            }
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    private static Object hostByAddr(byte[] name) {
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment sa = ar.allocate(PosixSockAddr.STORAGE);
            setipaddrAny(ar, name, sa);
            int af = sa.get(JAVA_SHORT_UNALIGNED, 0) & 0xffff;
            long off;
            int al;
            if (af == AF_INET) { off = 4; al = 4; }
            else if (af == AF_INET6) { off = 8; al = 16; }
            else throw new PyException("OSError", "unsupported address family");
            MemorySegment ap = ar.allocate(16);
            MemorySegment.copy(sa, off, ap, 0, al);
            MemorySegment rec = ar.allocate(32, 8), cell = ar.allocate(8, 8), herr = ar.allocate(8, 8);
            long size = 16384;
            while (true) {
                try (Arena attempt = Arena.ofConfined()) {
                    MemorySegment buf = attempt.allocate(size, 8);
                    cell.set(ADDRESS, 0, MemorySegment.NULL);
                    herr.set(JAVA_INT, 0, 0);
                    int rc = (int) GETHOSTBYADDR_R.invokeExact(ap, al, af, rec, buf, size, cell, herr);
                    if (rc != ERANGE) {
                        if (cell.get(ADDRESS, 0).address() == 0L) throw herror(herr.get(JAVA_INT, 0));
                        return hostResult(ar, rec, af);
                    }
                }
                size *= 2;
                if (size > BUF_LIMIT) throw new PyException("MemoryError", null);
            }
        } catch (Throwable t) { throw PosixNative.rethrow(t); }
    }

    /**
     * CPython's {@code gethost_common}: {@code (h_name, aliases, addresses)} from a {@code hostent} the library filled
     * ({@code h_name} @0, {@code h_aliases} @8, {@code h_addrtype} @16, {@code h_addr_list} @24). The strings point into
     * the call's buffer, which is still alive here; everything is copied.
     */
    private static Object hostResult(Arena ar, MemorySegment rec, int af) {
        if (rec.get(JAVA_INT, 16) != af) throw PosixNative.osError(EAFNOSUPPORT, null);
        MemorySegment namePtr = rec.get(ADDRESS_UNALIGNED, 0);
        String name = namePtr.address() == 0L ? "" : text(namePtr);
        List<Object> aliases = new ArrayList<>();
        MemorySegment al = rec.get(ADDRESS_UNALIGNED, 8);
        if (al.address() != 0L) {
            MemorySegment all = al.reinterpret(Long.MAX_VALUE);
            for (long i = 0; ; i += 8) {
                MemorySegment p = all.get(ADDRESS_UNALIGNED, i);
                if (p.address() == 0L) break;
                aliases.add(text(p));
            }
        }
        List<Object> addrs = new ArrayList<>();
        MemorySegment dl = rec.get(ADDRESS_UNALIGNED, 24);
        if (dl.address() != 0L) {
            MemorySegment all = dl.reinterpret(Long.MAX_VALUE);
            int n = af == AF_INET ? 4 : 16;
            for (long i = 0; ; i += 8) {
                MemorySegment p = all.get(ADDRESS_UNALIGNED, i);
                if (p.address() == 0L) break;
                addrs.add(addrText(ar, af, p.reinterpret(n), 0));
            }
        }
        return tuple(name, aliases, addrs);
    }

    // ---- herror -----------------------------------------------------------------------------------

    private static final String[] H_TEXT = {"Resolver Error 0 (no error)", "Unknown host", "Host name lookup failure",
        "Unknown server error", "No address associated with name"};

    /** {@code hstrerror} for {@code h_errno} -1 to 4 (glibc 2.39, read with ctypes: {@code work/n3/measure/hstrerror.txt}). */
    static String herrorText(int code) {
        if (code < 0) return "Resolver internal error";
        return code < H_TEXT.length ? H_TEXT[code] : "Unknown resolver error";
    }

    /** {@code herror(h_errno, hstrerror(h_errno))}. */
    static PyException herror(int code) {
        return PyRuntime.userException(PyRuntime.instantiate(PosixSocketModule.herror, new Object[]{(long) code, herrorText(code)}));
    }
}
