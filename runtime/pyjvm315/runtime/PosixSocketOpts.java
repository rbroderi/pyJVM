// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;
import static pyjvm315.runtime.NativeTypes.methodVarKw;

import java.lang.foreign.Arena;
import java.lang.foreign.MemorySegment;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * The {@code _socket.socket} methods {@code getsockopt} and {@code setsockopt} (n3_plan 1.1, 1.7). POSIX only; never
 * loaded on Windows.
 *
 * <p>{@code getsockopt(level, option[, buflen])}: without {@code buflen}, or with {@code buflen == 0}, the option is read
 * as one C int (4 bytes, signed) and returned as an int; with {@code buflen} in [1, 1024] the kernel's bytes are returned
 * with the length the kernel reports; any other {@code buflen} is {@code OSError('getsockopt buflen out of range')}.
 * {@code setsockopt(level, option, value)} takes an int (4 bytes), a bytes-like object (any length) or, with a fourth
 * argument {@code optlen}, {@code None} (a NULL pointer and that length). No option is filtered: the kernel decides. The
 * argument rules and texts are CPython's, per lane (3.13/3.14 try three {@code PyArg_ParseTuple} formats in turn; 3.15
 * looks at the argument count and the type); every check happens before the system call, so a bad argument on a closed
 * socket is the argument's error, and a closed socket's call is {@code EBADF} from the kernel path (no system call).
 *
 * <p>{@code AF_VSOCK} sockets (family 40, as in CPython) read and write one {@code uint64_t}: {@code getsockopt} returns it
 * unsigned and refuses a {@code buflen} ({@code OSError('getsockopt string buffer not allowed')}); {@code setsockopt}
 * takes an int only (the "iiK" format: masked to 64 bits) and sends 8 bytes. An unprivileged {@code AF_VSOCK} socket can
 * be created in WSL, so the test compares these paths with CPython on fresh sockets (and skips them with a printed
 * line where the kernel refuses the socket).
 *
 * <p>Memory: the option buffer is the per-thread 1040-byte scratch ({@link PosixSockets.Tl#opt}); a {@code setsockopt}
 * value longer than that is copied to a confined {@link Arena} for the call. The length cell is set before each
 * {@code getsockopt}; nothing is read after a failed call. No Python code runs between a call and the copy-out.
 */
final class PosixSocketOpts {
    private PosixSocketOpts() {}

    private static final Class<?> ME = PosixSocketOpts.class;
    /** {@code AF_VSOCK}: CPython reads and writes its options as one {@code uint64_t}. */
    private static final int AF_VSOCK = 40;

    static void install(PyClass cls) {
        methodVarKw(cls, ME, "getsockopt", "getsockopt", "self", "args", "kwargs", new PyDict());
        methodVarKw(cls, ME, "setsockopt", "setsockopt", "self", "args", "kwargs", new PyDict());
    }

    // ---- getsockopt -------------------------------------------------------------------------------------------------

    public static Object getsockopt(Object self, Object args, Object kwargs) {
        PosixSocketModule.Sock s = PosixSocketModule.sock(self);
        List<Object> a = ((PyTuple) args).items;
        noKeywords("socket.getsockopt()", kwargs);
        if (a.size() < 2) throw new PyException("TypeError", "getsockopt() takes at least 2 arguments (" + a.size() + " given)");
        if (a.size() > 3) throw new PyException("TypeError", "getsockopt() takes at most 3 arguments (" + a.size() + " given)");
        int level = cInt(a.get(0)), option = cInt(a.get(1));
        int buflen = a.size() > 2 ? cInt(a.get(2)) : 0;
        boolean vsock = s.family == AF_VSOCK;
        if (vsock && buflen != 0) throw new PyException("OSError", "getsockopt string buffer not allowed");
        if (buflen != 0 && (buflen < 0 || buflen > 1024)) throw new PyException("OSError", "getsockopt buflen out of range");
        int fd = s.fd;
        if (fd < 0) throw PosixSocketModule.osError(PosixSockets.EBADF);
        PosixSockets.Tl t = PosixSockets.tl();
        boolean intForm = buflen == 0;
        t.len.set(JAVA_INT, 0, vsock ? 8 : intForm ? 4 : buflen);
        if (intForm) t.opt.set(JAVA_LONG, 0, 0L);     // 8 bytes: an AF_VSOCK option is a uint64_t
        long r = PosixSockets.getsockopt(fd, level, option, t.opt, t.len);
        if (r < 0) throw PosixSocketModule.osError((int) -r);
        if (vsock) {
            long u = t.opt.get(JAVA_LONG, 0);
            return u >= 0 ? (Object) u : new BigInteger(Long.toUnsignedString(u));
        }
        if (intForm) return (long) t.opt.get(JAVA_INT, 0);
        int n = Math.max(0, Math.min(t.len.get(JAVA_INT, 0), buflen));
        return new PyBytes(t.opt.asSlice(0, n).toArray(JAVA_BYTE));
    }

    // ---- setsockopt -------------------------------------------------------------------------------------------------

    public static Object setsockopt(Object self, Object args, Object kwargs) {
        PosixSocketModule.Sock s = PosixSocketModule.sock(self);
        List<Object> a = ((PyTuple) args).items;
        noKeywords("socket.setsockopt()", kwargs);
        int level, option;
        int flag = 0;
        byte[] buf = null;
        int optlen = 0;
        boolean none = false;
        boolean vsock = s.family == AF_VSOCK;
        long vflag = 0;
        if (vsock && !LangVersion.atLeast(3, 15)) {
            // "iiK": exactly three arguments, the third a Python int (not __index__), masked to 64 bits
            if (a.size() != 3) throw exactly3(a.size());
            level = cInt(a.get(0));
            option = cInt(a.get(1));
            vflag = vsockValue(a.get(2), false);
        } else if (LangVersion.atLeast(3, 15)) {
            if (a.size() < 3) throw new PyException("TypeError", "setsockopt() takes at least 3 arguments (" + a.size() + " given)");
            if (a.size() > 4) throw new PyException("TypeError", "setsockopt() takes at most 4 arguments (" + a.size() + " given)");
            level = cInt(a.get(0));
            option = cInt(a.get(1));
            Object v = NativeSubclass.unwrap(a.get(2));
            if (a.size() == 4) {
                optlen = unsignedInt(a.get(3), true);
                if (v != null) throw new PyException("TypeError", "setsockopt() only takes 4 arguments when the third argument is None (got " + PyRuntime.typeName(a.get(2)) + ")");
                if (vsock) vsockValue(null, true);       // None: "argument 3 for AF_VSOCK must be an int (got NoneType)"
                none = true;
            } else if (v == null) {
                throw new PyException("TypeError", "setsockopt() requires 4 arguments when the third argument is None");
            } else if (vsock) {
                vflag = vsockValue(a.get(2), true);
            } else if (isIndex(v)) {
                flag = cInt(v);
            } else if (isBuffer(v)) {
                buf = IoUtil.bytesLike(v);
            } else {
                throw new PyException("TypeError", "socket option should be int, bytes-like object or None (got " + PyRuntime.typeName(a.get(2)) + ")");
            }
        } else {
            if (a.size() < 3 || a.size() > 4) throw exactly3(a.size());
            if (a.size() == 4) {
                // "iiO!I": any failure (also a bad level) falls through to the last format's count error
                try {
                    level = cInt(a.get(0));
                    option = cInt(a.get(1));
                    optlen = unsignedInt(a.get(3), false);
                } catch (PyException e) {
                    throw exactly3(4);
                }
                if (NativeSubclass.unwrap(a.get(2)) != null) throw exactly3(4);
                none = true;
            } else {
                level = cInt(a.get(0));
                option = cInt(a.get(1));
                Object v = a.get(2);
                try {
                    flag = cInt(v);                      // "iii"; a failure (type or range) is cleared
                } catch (PyException e) {
                    buf = IoUtil.bytesLike(v);           // "iiy*": its TypeError is the one the caller sees
                }
            }
        }
        int fd = s.fd;
        if (fd < 0) throw PosixSocketModule.osError(PosixSockets.EBADF);
        PosixSockets.Tl t = PosixSockets.tl();
        long r;
        if (none) {
            r = PosixSockets.setsockopt(fd, level, option, MemorySegment.NULL, optlen);
        } else if (vsock) {
            t.opt.set(JAVA_LONG, 0, vflag);
            r = PosixSockets.setsockopt(fd, level, option, t.opt, 8);
        } else if (buf == null) {
            t.opt.set(JAVA_INT, 0, flag);
            r = PosixSockets.setsockopt(fd, level, option, t.opt, 4);
        } else if (buf.length <= PosixSockets.OPT_SIZE) {
            MemorySegment.copy(buf, 0, t.opt, JAVA_BYTE, 0, buf.length);
            r = PosixSockets.setsockopt(fd, level, option, t.opt, buf.length);
        } else {
            try (Arena arena = Arena.ofConfined()) {
                MemorySegment big = arena.allocate(buf.length, 8);
                MemorySegment.copy(buf, 0, big, JAVA_BYTE, 0, buf.length);
                r = PosixSockets.setsockopt(fd, level, option, big, buf.length);
            }
        }
        if (r < 0) throw PosixSocketModule.osError((int) -r);
        return null;
    }

    // ---- argument helpers -------------------------------------------------------------------------------------------

    private static PyException exactly3(int given) {
        return new PyException("TypeError", "setsockopt() takes exactly 3 arguments (" + given + " given)");
    }

    @SuppressWarnings("unchecked")
    private static void noKeywords(String name, Object kwargs) {
        if (!((Map<Object, Object>) kwargs).isEmpty()) throw SocketCommon.takesNoKeywords(name);
    }

    /** The {@code i} format of {@code PyArg_ParseTuple}: an int (or {@code __index__}) in the C int range, with its texts. */
    private static int cInt(Object o) {
        long v = PosixSocketModule.cLong(o);
        if (v > Integer.MAX_VALUE) throw new PyException("OverflowError", "signed integer is greater than maximum");
        if (v < Integer.MIN_VALUE) throw new PyException("OverflowError", "signed integer is less than minimum");
        return (int) v;
    }

    /**
     * The {@code I} format (an int-sized bit field, any Python int, masked to 32 bits); 3.15 warns
     * {@code DeprecationWarning: integer value out of range} outside [INT_MIN, UINT_MAX] (measured).
     */
    private static int unsignedInt(Object o, boolean warn) {
        BigInteger v = BuiltinsExtra.rangeIndex(NativeSubclass.unwrap(o));
        if (warn && (v.compareTo(BigInteger.valueOf(Integer.MIN_VALUE)) < 0 || v.compareTo(BigInteger.valueOf(0xFFFFFFFFL)) > 0))
            PyRuntime.callMethod(ImportSupport.importBuiltin(new ArrayList<Object>(List.of("warnings")), new LinkedHashMap<Object, Object>()), "warn",
                new Object[]{"integer value out of range", PyRuntime.builtinType("DeprecationWarning"), 2L});   // through Python, so catch_warnings sees it
        return v.intValue();
    }

    /**
     * The {@code K} format of an {@code AF_VSOCK} option value: a Python int (bool and subclasses too, no
     * {@code __index__} before 3.14), masked to 64 bits. Anything else is a TypeError with the lane's text; 3.15 warns
     * {@code DeprecationWarning: integer value out of range} outside [LONG_MIN, ULONG_MAX] (measured at -2**64, 2**64-1,
     * 2**65). A null {@code o} stands for {@code None}.
     */
    private static long vsockValue(Object o, boolean new315) {
        Object v = NativeSubclass.unwrap(o);
        if (v instanceof Long l) return l;
        if (v instanceof Boolean b) return b ? 1 : 0;
        // 3.14 and later also take an object with __index__ (measured; 3.13 wants a real int)
        if (v instanceof PyInstance && LangVersion.atLeast(3, 14) && isIndex(v)) v = BuiltinsExtra.rangeIndex(v);
        if (v instanceof Long l) return l;
        if (v instanceof BigInteger bi) {
            if (new315 && (bi.compareTo(BigInteger.valueOf(Long.MIN_VALUE)) < 0 || bi.bitLength() > 64)) warnRange();
            return bi.longValue();
        }
        String t = PyRuntime.typeName(o);
        throw new PyException("TypeError", new315 ? "setsockopt() argument 3 for AF_VSOCK must be an int (got " + t + ")"
            : "setsockopt() argument 3 must be int, not " + (o == null ? "None" : t));
    }

    private static void warnRange() {
        PyRuntime.callMethod(ImportSupport.importBuiltin(new ArrayList<Object>(List.of("warnings")), new LinkedHashMap<Object, Object>()), "warn",
            new Object[]{"integer value out of range", PyRuntime.builtinType("DeprecationWarning"), 2L});   // through Python, so catch_warnings sees it
    }

    /** {@code PyIndex_Check}: an int (also bool and subclasses) or an object whose type has {@code __index__}. */
    private static boolean isIndex(Object v) {
        return v instanceof Long || v instanceof BigInteger || v instanceof Boolean
            || v instanceof PyInstance i && i.cls.lookupMethod("__index__") != null;
    }

    /** {@code PyObject_CheckBuffer} for the types {@link IoUtil#bytesLike} accepts. */
    private static boolean isBuffer(Object v) {
        return v instanceof PyBytes || v instanceof PyMemoryView || v instanceof PyByteSequence || ArrayModule.asArray(v) != null;
    }
}
