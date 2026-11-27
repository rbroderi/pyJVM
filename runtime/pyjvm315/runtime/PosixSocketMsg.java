// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;
import static pyjvm315.runtime.NativeTypes.methodVarKw;
import static pyjvm315.runtime.PosixSockets.EBADF;
import static pyjvm315.runtime.PosixSockets.EINTR;
import static pyjvm315.runtime.PosixSockets.MSG_DONTWAIT;
import static pyjvm315.runtime.PosixSockets.MSG_WAITALL;
import static pyjvm315.runtime.PosixSockets.POLLIN;
import static pyjvm315.runtime.PosixSockets.POLLOUT;

import java.lang.foreign.Arena;
import java.lang.foreign.MemorySegment;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * The {@code _socket.socket} methods {@code sendmsg}, {@code recvmsg} and {@code recvmsg_into} and the module functions
 * {@code CMSG_LEN} and {@code CMSG_SPACE} (n3_plan 1.1, 1.7, 3.2). POSIX only; never loaded on Windows.
 *
 * <p>Native memory: every call has its own confined {@link Arena} for the {@code msghdr}, the {@code iovec} array, the
 * {@code sockaddr} and (up to {@link PosixSockets#BUF_MAX}) the payload and control buffers; larger payload or control
 * buffers are {@code malloc}ed and freed in {@code finally}. Nothing of the per-thread scratch is used, so the main
 * thread's readiness pre-wait and signal handlers cannot overwrite a buffer of the call; the {@code msghdr} is written
 * afresh before every try and nothing the kernel wrote is read after a failed call. Waiting follows
 * {@link PosixSocketModule#call} (plan 1.5): {@code recvmsg*} wait for {@code POLLIN} and may add {@code MSG_DONTWAIT}
 * on the main thread (not with a caller's {@code MSG_WAITALL}), {@code sendmsg} waits for {@code POLLOUT}; a caller's
 * {@code MSG_DONTWAIT} on a blocking socket is one direct try; {@code MSG_NOSIGNAL} is added to every send.
 *
 * <p>Control data the kernel returns is walked with bounds checks against the returned {@code msg_controllen} (clamped
 * to the buffer size): an item's header must lie inside it, {@code cmsg_len} must be at least 16, the data length is
 * {@code cmsg_len - 16} clamped to the bytes left (CPython's {@code get_cmsg_data_len}; a malformed or cut item gives
 * CPython's {@code RuntimeWarning} and ends the walk), and the next item starts {@code CMSG_ALIGN(cmsg_len)} later.
 * Every descriptor of every {@code SCM_RIGHTS} item found this way is adopted right after the successful call, before
 * anything can fail, and all of them are closed again if the result cannot be built. Received descriptors stay
 * inheritable, as in CPython: {@code MSG_CMSG_CLOEXEC} is not added (a caller who passes it gets it echoed in
 * {@code msg_flags}, as the kernel does).
 *
 * <p>Measured deviation (CPython 3.13-3.15, {@code work/n3/measure/t9m.py}, output {@code t9m-31x.txt} section F;
 * pinned by {@code tests/test_posix_socket_msg.py::test_lenient_walk_returns_the_descriptor}): CPython walks with
 * glibc's {@code CMSG_NXTHDR}, which also requires the <em>padded</em> length of the next item to fit, so with
 * {@code SO_PASSCRED} and an {@code ancbufsize} of 52 the kernel's one-descriptor {@code SCM_RIGHTS} item (20 bytes at
 * offset 32) is not returned and that descriptor leaks in CPython. Here the item's header and data fit, so it is
 * returned (and adopted). Kernel-written items never trip the other checks.
 */
final class PosixSocketMsg {
    private PosixSocketMsg() {}

    private static final Class<?> ME = PosixSocketMsg.class;
    /** {@code sizeof(struct cmsghdr)} = {@code CMSG_LEN(0)} on Linux x86-64 (plan 3.2); items are aligned to 8. */
    private static final long CMSG_HDR = 16;
    /** CPython's {@code SOCKLEN_T_LIMIT}: the largest control length it builds or accepts. */
    private static final long SOCKLEN_T_LIMIT = Integer.MAX_VALUE;
    private static final int SOL_SOCKET = 1, SCM_RIGHTS = 1;
    /** {@code struct msghdr} (56 bytes) offsets, plan 3.2. */
    private static final long MSG_SIZE = 56, M_NAME = 0, M_NAMELEN = 8, M_IOV = 16, M_IOVLEN = 24, M_CONTROL = 32, M_CONTROLLEN = 40, M_FLAGS = 48;
    private static final String ITEMS = "[sendmsg() ancillary data items]() argument must be ";
    private static final String INTO_BUFS = "recvmsg_into() argument 1 must be an iterable of single-segment read-write buffers";

    static void install(PyClass cls, PyModule m) {
        methodVarKw(cls, ME, "sendmsg", "sendmsg", "self", "args", "kwargs", new PyDict());
        methodVarKw(cls, ME, "recvmsg", "recvmsg", "self", "args", "kwargs", new PyDict());
        methodVarKw(cls, ME, "recvmsg_into", "recvmsgInto", "self", "args", "kwargs", new PyDict());
        NativeTypes.fn(m, "CMSG_LEN", (a, k) -> {
            long n = cmsgArg("CMSG_LEN", a, k);
            if (n < 0 || n > SOCKLEN_T_LIMIT - CMSG_HDR) throw new PyException("OverflowError", "CMSG_LEN() argument out of range");
            return CMSG_HDR + n;
        });
        NativeTypes.fn(m, "CMSG_SPACE", (a, k) -> {
            long n = cmsgArg("CMSG_SPACE", a, k);
            if (n < 0 || n > SOCKLEN_T_LIMIT - space(1)) throw new PyException("OverflowError", "CMSG_SPACE() argument out of range");
            return space(n);
        });
    }

    /** {@code CMSG_SPACE(n)} for {@code 0 <= n <= SOCKLEN_T_LIMIT}. */
    private static long space(long n) { return CMSG_HDR + align(n); }

    private static long align(long n) { return (n + 7) & ~7L; }

    // ---- argument helpers -------------------------------------------------------------------------------------------

    /** {@code PyArg_ParseTuple(args, "n:<name>")}: {@code CMSG_LEN() takes exactly 1 argument (0 given)}. */
    private static long cmsgArg(String name, List<Object> a, Map<Object, Object> k) {
        if (!k.isEmpty()) throw SocketCommon.takesNoKeywords(name + "()");
        if (a.size() != 1) throw new PyException("TypeError", name + "() takes exactly 1 argument (" + a.size() + " given)");
        return ssize(a.get(0));
    }

    private static List<Object> items(Object args) { return ((PyTuple) args).items; }

    @SuppressWarnings("unchecked")
    private static Map<Object, Object> kw(Object kwargs) { return (Map<Object, Object>) kwargs; }

    /** METH_VARARGS with {@code PyArg_ParseTuple} counts: {@code recvmsg() takes at least 1 argument (0 given)}. */
    private static List<Object> varArgs(String name, Object args, Object kwargs, int min, int max) {
        if (!kw(kwargs).isEmpty()) throw SocketCommon.takesNoKeywords("socket." + name + "()");
        List<Object> a = items(args);
        int n = a.size();
        if (n < min) throw new PyException("TypeError", name + "() takes at least " + min + " argument" + (min == 1 ? "" : "s") + " (" + n + " given)");
        if (n > max) throw new PyException("TypeError", name + "() takes at most " + max + " argument" + (max == 1 ? "" : "s") + " (" + n + " given)");
        return a;
    }

    /** {@code sendmsg}'s counts: Argument Clinic texts on 3.15 ({@code sendmsg expected at least 1 argument, got 0}). */
    private static List<Object> sendmsgArgs(Object args, Object kwargs) {
        if (!LangVersion.atLeast(3, 15)) return varArgs("sendmsg", args, kwargs, 1, 4);
        if (!kw(kwargs).isEmpty()) throw SocketCommon.takesNoKeywords("socket.sendmsg()");
        List<Object> a = items(args);
        if (a.isEmpty()) throw new PyException("TypeError", "sendmsg expected at least 1 argument, got 0");
        if (a.size() > 4) throw new PyException("TypeError", "sendmsg expected at most 4 arguments, got " + a.size());
        return a;
    }

    /** The {@code i} format of {@code PyArg_ParseTuple}: a C long, then the C int range texts. */
    private static int parseInt(Object o) {
        long v = PosixSocketModule.cLong(o);
        if (v > Integer.MAX_VALUE) throw new PyException("OverflowError", "signed integer is greater than maximum");
        if (v < Integer.MIN_VALUE) throw new PyException("OverflowError", "signed integer is less than minimum");
        return (int) v;
    }

    /** {@code PyLong_AsInt} (3.15's {@code sendmsg} flags): {@code Python int too large to convert to C int}. */
    private static int asInt(Object o) {
        Object u = NativeSubclass.unwrap(o);
        BigInteger v = u instanceof Long l ? BigInteger.valueOf(l) : u instanceof Boolean b ? BigInteger.valueOf(b ? 1 : 0) : BuiltinsExtra.rangeIndex(u);
        if (v.bitLength() > 31) throw new PyException("OverflowError", "Python int too large to convert to C int");
        return v.intValue();
    }

    /** The {@code n} format: a {@code Py_ssize_t}. */
    private static long ssize(Object o) {
        Object u = NativeSubclass.unwrap(o);
        if (u instanceof Long l) return l;
        if (u instanceof Boolean b) return b ? 1 : 0;
        BigInteger v = BuiltinsExtra.rangeIndex(u);
        if (v.bitLength() > 63) throw new PyException("OverflowError", "Python int too large to convert to C ssize_t");
        return v.longValue();
    }

    /**
     * {@code PySequence_Fast(o, message)}: the items of a list or tuple, else of any iterable; an object that cannot be
     * iterated is {@code TypeError(message)}, an exception raised while iterating propagates.
     */
    private static List<Object> fast(Object o, String message) {
        Object u = NativeSubclass.unwrap(o);
        if (u instanceof PyTuple t) return new ArrayList<>(t.items);
        if (u instanceof ArrayList<?> l) return new ArrayList<>(l);
        Iterator<?> it;
        try {
            it = PyRuntime.iterable(o).iterator();
        } catch (PyException e) {
            if (e.typeName.equals("TypeError")) throw new PyException("TypeError", message);
            throw e;
        }
        List<Object> out = new ArrayList<>();
        while (it.hasNext()) out.add(it.next());
        return out;
    }

    /** {@code PySequence_Check}: str, bytes-like, list, tuple, range, array, or a class with {@code __getitem__} that is not a mapping. */
    private static boolean isSequence(Object o) {
        Object u = NativeSubclass.unwrap(o);
        if (u instanceof Map<?, ?> || u instanceof java.util.Set<?>) return false;
        if (u instanceof String || u instanceof PyByteSequence || u instanceof List<?> || u instanceof PyTuple || u instanceof PyRange
            || u instanceof PyMemoryView || ArrayModule.asArray(u) != null) return true;
        if (o instanceof PyInstance p && p.payload == null && p.cls.lookupMethod("__getitem__") != null) return true;
        return PyRuntime.getattrDefault(o, "__getitem__", NO_ATTR) != NO_ATTR;
    }

    private static final Object NO_ATTR = new Object();

    /**
     * The {@code w*} format with {@code recvmsg_into}'s replacement text: a bytearray, a writable contiguous memoryview or
     * an {@code array.array}.
     */
    private static Object writable(Object o) {
        Object t = NativeSubclass.unwrap(o);
        boolean ok = t instanceof PyByteArray || (t instanceof PyMemoryView v && !v.readonly() && v.contiguous()) || ArrayModule.asArray(t) != null;
        if (!ok) throw new PyException("TypeError", INTO_BUFS);
        return t;
    }

    /**
     * The buffers this call took from classes that define {@code __buffer__} (PEP 688), as CPython's
     * {@code slot_bf_getbuffer}: {@code __buffer__(flags)} must return a memoryview, which stands in for the object; on
     * {@link #close} each object's {@code __release_buffer__(view)}, when its class defines one, is called in order, and
     * an exception from it goes to {@code sys.unraisablehook} with CPython's text
     * "Exception ignored in __release_buffer__ of NAME" and object None (measured on 3.13-3.15).
     */
    private static final class Views implements AutoCloseable {
        private final List<Object[]> held = new ArrayList<>();

        /** {@code y*} ({@code PyBUF_SIMPLE}): an exception from {@code __buffer__} propagates. */
        Object readable(Object o) {
            Object mv = export(o, 0L);
            if (mv == null) return o;
            held.add(new Object[]{o, mv});
            return mv;
        }

        /**
         * {@code w*} ({@code PyBUF_WRITABLE}) with recvmsg_into's text: getargs clears any error (from {@code __buffer__}
         * or a view that is read-only or not contiguous) and raises the replacement TypeError; a view that was refused
         * is not released through {@code __release_buffer__}, as in CPython.
         */
        Object writable(Object o) {
            Object mv;
            try {
                mv = export(o, 1L);
            } catch (PyException e) {
                throw new PyException("TypeError", INTO_BUFS);
            }
            if (mv == null) return PosixSocketMsg.writable(o);
            Object t = PosixSocketMsg.writable(mv);
            held.add(new Object[]{o, mv});
            return t;
        }

        private static Object export(Object o, long flags) {
            if (!(o instanceof PyInstance p) || p.cls.lookupMethod("__buffer__") == null) return null;
            Object mv = PyRuntime.callMethod(o, "__buffer__", new Object[]{flags});
            if (!(mv instanceof PyMemoryView)) throw new PyException("TypeError", LangVersion.atLeast(3, 15)
                ? p.cls.name + ".__buffer__() must return a memoryview, not " + PyRuntime.typeName(mv)
                : "__buffer__ returned non-memoryview object");
            return mv;
        }

        @Override
        public void close() {
            for (Object[] h : held) {
                if (!(h[0] instanceof PyInstance p) || p.cls.lookupMethod("__release_buffer__") == null) continue;
                try {
                    PyRuntime.callMethod(h[0], "__release_buffer__", new Object[]{h[1]});
                } catch (PyException e) {
                    WeakrefDelivery.unraisable("Exception ignored in __release_buffer__ of " + p.cls.name, null, e);
                }
            }
        }
    }

    private static PyException osError(int errno) { return PosixSocketModule.osError(errno); }

    private static boolean mainThread() { return SignalModule.active && SignalModule.isMain(); }

    // ---- the I/O rule (as PosixSocketIo's) --------------------------------------------------------------------------

    /**
     * {@link PosixSocketModule#call} for an operation with caller-supplied {@code flags}: a caller's own
     * {@code MSG_DONTWAIT} on a blocking socket makes one direct try (CPython raises {@code BlockingIOError} at once);
     * {@code MSG_DONTWAIT} or {@code MSG_WAITALL} from the caller disables the added {@code MSG_DONTWAIT}.
     */
    private static long io(PosixSocketModule.Sock s, short events, boolean dontwaitOk, int flags, PosixSocketModule.Op op) {
        if ((flags & MSG_DONTWAIT) != 0 && s.timeoutNs < 0) return direct(s, op);
        boolean ok = dontwaitOk && (flags & (MSG_DONTWAIT | MSG_WAITALL)) == 0;
        return PosixSocketModule.call(s, events, 0, ok, op);
    }

    /** One try without any wait; {@code EINTR} runs pending handlers and tries again (PEP 475). */
    private static long direct(PosixSocketModule.Sock s, PosixSocketModule.Op op) {
        if (mainThread()) SignalModule.dispatchPending();
        while (true) {
            int fd = s.fd;
            if (fd < 0) throw osError(EBADF);
            long r = op.run(fd, 0);
            if (r >= 0) return r;
            if (r != -EINTR) throw osError((int) -r);
            SignalModule.dispatchPending();
        }
    }

    /** Native memory of one call: the confined arena, plus {@code malloc}ed blocks above {@code BUF_MAX}. */
    private static final class Mem implements AutoCloseable {
        final Arena arena = Arena.ofConfined();
        private final List<MemorySegment> big = new ArrayList<>();

        /** {@code n} zeroed bytes (at least 1, so every iovec base is a valid pointer). */
        MemorySegment get(long n) {
            if (n <= PosixSockets.BUF_MAX) return arena.allocate(Math.max(n, 1), 8);
            MemorySegment m = PosixNative.nativeAlloc(n);
            big.add(m);
            return m;
        }

        /** Frees every block (one failing free does not skip the others; the first failure is rethrown), then the arena. */
        @Override public void close() {
            RuntimeException first = null;
            for (MemorySegment m : big) {
                try {
                    PosixNative.nativeFree(m);
                } catch (RuntimeException e) {
                    if (first == null) first = e;
                }
            }
            arena.close();
            if (first != null) throw first;
        }
    }

    // ---- sendmsg ----------------------------------------------------------------------------------------------------

    /** One {@code (level, type, data)} ancillary item of {@code sendmsg}. */
    private record Cmsg(int level, int type, byte[] data) {}

    /**
     * CPython's {@code PyArg_Parse(item, "(iiy*):[sendmsg() ancillary data items]")}: a sequence of exactly three (3.13:
     * any sequence but bytes; 3.14+: also not str or bytearray), then level, type (C ints) and data (bytes-like).
     */
    private static Cmsg item(Object it, Views views) {
        boolean v314 = LangVersion.atLeast(3, 14);
        Object u = NativeSubclass.unwrap(it);
        String kind = v314 ? "tuple" : "sequence";
        if (!isSequence(it) || u instanceof PyBytes || (v314 && (u instanceof String || u instanceof PyByteArray)))
            throw new PyException("TypeError", ITEMS + "3-item " + kind + ", not " + (it == null ? "None" : PyRuntime.typeName(it)));
        Object n = PyRuntime.len(it);
        if (!(n instanceof Long l && l == 3)) throw new PyException("TypeError", ITEMS + kind + " of length 3, not " + n);
        int level = parseInt(PyRuntime.getitem(it, 0L));
        int type = parseInt(PyRuntime.getitem(it, 1L));
        byte[] data = IoUtil.bytesLike(views.readable(PyRuntime.getitem(it, 2L)));
        return new Cmsg(level, type, data);
    }

    /**
     * {@code sendmsg(buffers[, ancdata[, flags[, address]]])}, in CPython's order: flags, the address (when given and not
     * None), the audit event {@code socket.sendmsg (self, address or None)}, the buffers, the ancillary items; then one
     * {@code sendmsg(2)} through the wait rule. Returns the byte count sent.
     */
    public static Object sendmsg(Object self, Object args, Object kwargs) {
        List<Object> a = sendmsgArgs(args, kwargs);
        int flags = a.size() < 3 ? 0 : LangVersion.atLeast(3, 15) ? asInt(a.get(2)) : parseInt(a.get(2));
        Object address = a.size() > 3 ? a.get(3) : null;
        PosixSocketModule.Sock s = PosixSocketModule.sock(self);
        // CPython releases the ancillary buffers before the data buffers: resources close in reverse order
        try (Views views = new Views(); Views ancViews = new Views(); Mem mem = new Mem()) {
            MemorySegment name = MemorySegment.NULL;
            int nameLen = 0;
            if (address != null) {
                name = mem.get(PosixSockets.ADDR_SIZE);
                nameLen = PosixSockAddr.encode(s.family, address, "sendmsg", name);
            }
            if (SysExtras.auditing()) SysExtras.audit("socket.sendmsg", self, address);
            List<Object> parts = fast(a.get(0), "sendmsg() argument 1 must be an iterable");
            List<byte[]> data = new ArrayList<>(parts.size());
            long total = 0;
            for (Object p : parts) {
                byte[] b = IoUtil.bytesLike(views.readable(p));
                data.add(b);
                total += b.length;
            }
            List<Cmsg> cmsgs = new ArrayList<>();
            long controlLen = 0;
            if (a.size() > 1) {
                for (Object it : fast(a.get(1), "sendmsg() argument 2 must be an iterable")) {
                    Cmsg c = item(it, ancViews);
                    cmsgs.add(c);
                    if (c.data.length > SOCKLEN_T_LIMIT - space(1)) throw new PyException("OSError", "ancillary data item too large");
                    controlLen += space(c.data.length);
                    if (controlLen > SOCKLEN_T_LIMIT) throw new PyException("OSError", "too much ancillary data");
                }
            }
            MemorySegment iov = mem.get(16L * parts.size());
            MemorySegment payload = mem.get(total);
            long off = 0;
            for (int i = 0; i < data.size(); i++) {
                byte[] b = data.get(i);
                MemorySegment.copy(b, 0, payload, JAVA_BYTE, off, b.length);
                iov.set(ADDRESS, 16L * i, payload.asSlice(off, b.length));
                iov.set(JAVA_LONG, 16L * i + 8, b.length);
                off += b.length;
            }
            MemorySegment control = MemorySegment.NULL;
            if (!cmsgs.isEmpty()) {
                control = mem.get(controlLen);
                control.asSlice(0, controlLen).fill((byte) 0);      // the malloc path is not zeroed
                long c = 0;
                for (Cmsg m : cmsgs) {
                    control.set(JAVA_LONG, c, CMSG_HDR + m.data.length);
                    control.set(JAVA_INT, c + 8, m.level);
                    control.set(JAVA_INT, c + 12, m.type);
                    MemorySegment.copy(m.data, 0, control, JAVA_BYTE, c + CMSG_HDR, m.data.length);
                    c += space(m.data.length);
                }
            }
            MemorySegment msg = mem.get(MSG_SIZE);
            final MemorySegment nm = name, ctl = control;
            final int nl = nameLen, iovlen = parts.size();
            final long cl = controlLen;
            return io(s, POLLOUT, false, flags, (fd, extra) -> {
                header(msg, nm, nl, iov, iovlen, ctl, cl);
                return PosixSockets.sendmsg(fd, msg, flags | extra);
            });
        }
    }

    /** Writes every field of the {@code msghdr} (before each try: the kernel updates some of them). */
    private static void header(MemorySegment msg, MemorySegment name, int nameLen, MemorySegment iov, int iovlen, MemorySegment control, long controlLen) {
        msg.fill((byte) 0);
        msg.set(ADDRESS, M_NAME, name);
        msg.set(JAVA_INT, M_NAMELEN, nameLen);
        msg.set(ADDRESS, M_IOV, iov);
        msg.set(JAVA_LONG, M_IOVLEN, iovlen);
        msg.set(ADDRESS, M_CONTROL, control);
        msg.set(JAVA_LONG, M_CONTROLLEN, controlLen);
    }

    // ---- recvmsg, recvmsg_into --------------------------------------------------------------------------------------

    /** {@code recvmsg(bufsize[, ancbufsize[, flags]])} -> {@code (data, ancdata, msg_flags, address)}. */
    public static Object recvmsg(Object self, Object args, Object kwargs) {
        List<Object> a = varArgs("recvmsg", args, kwargs, 1, 3);
        long n = ssize(a.get(0));
        long anc = a.size() > 1 ? ssize(a.get(1)) : 0;
        int flags = a.size() > 2 ? parseInt(a.get(2)) : 0;
        PosixSocketModule.Sock s = PosixSocketModule.sock(self);
        if (n < 0) throw new PyException("ValueError", "negative buffer size in recvmsg()");
        if (n > Integer.MAX_VALUE - 8) throw new PyException("MemoryError", null);   // args (), as CPython's PyErr_NoMemory
        return guts(s, new Object[]{null}, new long[]{n}, anc, flags, true);
    }

    /**
     * {@code recvmsg_into(buffers[, ancbufsize[, flags]])} -> {@code (nbytes, ancdata, msg_flags, address)}: the
     * received bytes are written into the buffers in order (only the bytes received; the same buffer may appear twice).
     */
    public static Object recvmsgInto(Object self, Object args, Object kwargs) {
        List<Object> a = varArgs("recvmsg_into", args, kwargs, 1, 3);
        long anc = a.size() > 1 ? ssize(a.get(1)) : 0;
        int flags = a.size() > 2 ? parseInt(a.get(2)) : 0;
        List<Object> items = fast(a.get(0), "recvmsg_into() argument 1 must be an iterable");
        Object[] bufs = new Object[items.size()];
        long[] sizes = new long[bufs.length];
        try (Views views = new Views()) {
            for (int i = 0; i < bufs.length; i++) {
                bufs[i] = views.writable(items.get(i));
                sizes[i] = IoUtil.bufferSize(bufs[i]);
            }
            PosixSocketModule.Sock s = PosixSocketModule.sock(self);
            return guts(s, bufs, sizes, anc, flags, false);
        }
    }

    /** What one successful {@code recvmsg(2)} returned, copied out of native memory inside the operation. */
    private static final class Got {
        long n, controlLen;
        int nameLen, flags;
        byte[] control = new byte[0];
        int[] fds = new int[0];
    }

    /**
     * CPython's {@code sock_recvmsg_guts}: one {@code recvmsg(2)} into iovecs of {@code sizes} through the wait rule.
     * Inside the operation, on success only: the returned lengths are clamped to the buffers, the control bytes copied
     * to the heap and every {@code SCM_RIGHTS} descriptor adopted. The result (payload, ancillary list, flags, address)
     * is then built; if that fails, every received descriptor is closed (CPython's {@code err_closefds}).
     * {@code asBytes}: {@code recvmsg} (payload as bytes; {@code bufs[0]} unused) versus {@code recvmsg_into}.
     */
    private static Object guts(PosixSocketModule.Sock s, Object[] bufs, long[] sizes, long anc, int flags, boolean asBytes) {
        if (anc < 0 || anc > SOCKLEN_T_LIMIT) throw new PyException("ValueError", "invalid ancillary data buffer length");
        Got g = new Got();
        byte[][] payload = new byte[sizes.length][];
        try (Mem mem = new Mem()) {
            MemorySegment iov = mem.get(16L * sizes.length);
            MemorySegment[] seg = new MemorySegment[sizes.length];
            for (int i = 0; i < sizes.length; i++) seg[i] = mem.get(sizes[i]);
            MemorySegment control = anc == 0 ? MemorySegment.NULL : mem.get(anc);
            MemorySegment name = mem.get(PosixSockets.ADDR_SIZE);
            MemorySegment msg = mem.get(MSG_SIZE);
            io(s, POLLIN, true, flags, (fd, extra) -> {
                name.fill((byte) 0);
                for (int i = 0; i < seg.length; i++) {
                    iov.set(ADDRESS, 16L * i, seg[i]);
                    iov.set(JAVA_LONG, 16L * i + 8, sizes[i]);
                }
                header(msg, name, PosixSockets.ADDR_SIZE, iov, seg.length, control, anc);
                long r = PosixSockets.recvmsg(fd, msg, flags | extra);
                if (r < 0) return r;
                g.n = r;
                g.nameLen = (int) Math.min(Integer.toUnsignedLong(msg.get(JAVA_INT, M_NAMELEN)), PosixSockets.ADDR_SIZE);
                g.flags = msg.get(JAVA_INT, M_FLAGS);
                long cl = msg.get(JAVA_LONG, M_CONTROLLEN);
                g.controlLen = cl < 0 || cl > anc ? anc : cl;
                try {
                    g.control = g.controlLen == 0 ? new byte[0] : control.asSlice(0, g.controlLen).toArray(JAVA_BYTE);
                    g.fds = rights(g.control);
                } catch (RuntimeException | Error e) {
                    // the heap copy or the descriptor list could not be made (out of memory): close the descriptors
                    // straight from the native control buffer, so none stays open unowned
                    closeRights(control, g.controlLen);
                    throw e;
                }
                for (int fd2 : g.fds) PosixFds.adopt(fd2);
                long left = r;                                  // MSG_TRUNC can report more than the buffers hold
                for (int i = 0; i < seg.length; i++) {
                    long k = Math.max(0, Math.min(left, sizes[i]));
                    payload[i] = seg[i].asSlice(0, k).toArray(JAVA_BYTE);
                    left -= k;
                }
                return r;
            });
            Object addr = PosixSockAddr.decode(name, g.nameLen);
            return result(g, bufs, payload, asBytes, sizes, addr);
        } catch (RuntimeException | Error e) {
            for (int fd : g.fds) {
                try { PosixFds.close(fd); } catch (RuntimeException ignored) { /* the original error is reported */ }
            }
            throw e;
        }
    }

    /** The result tuple; the warning of a malformed item and the 3.15 {@code MSG_TRUNC} error happen here. */
    private static Object result(Got g, Object[] bufs, byte[][] payload, boolean asBytes, long[] sizes, Object addr) {
        List<Object> list = new ArrayList<>();               // a Python list
        for (long[] c : walk(g.control, g.control.length)) {
            if (c[4] != 0) PyRuntime.callMethod(ImportSupport.importBuiltin(new ArrayList<Object>(List.of("warnings")), new LinkedHashMap<Object, Object>()), "warn",
                new Object[]{"received malformed or improperly-truncated ancillary data", PyRuntime.builtinType("RuntimeWarning"), 1L});
            if (c[3] < 0) break;
            byte[] d = new byte[(int) c[3]];
            System.arraycopy(g.control, (int) (c[0] + CMSG_HDR), d, 0, d.length);
            list.add(NativeTypes.tuple((long) (int) c[1], (long) (int) c[2], new PyBytes(d)));
        }
        Object first;
        if (asBytes) {
            // 3.15 builds the bytes with a writer that refuses a size above the allocation (MSG_TRUNC on a datagram):
            // measured "ValueError: size larger than allocated size"; 3.13/3.14 return the bufsize bytes received
            if (g.n > sizes[0] && LangVersion.atLeast(3, 15)) throw new PyException("ValueError", "size larger than allocated size");
            first = new PyBytes(payload[0]);
        } else {
            for (int i = 0; i < bufs.length; i++) if (payload[i].length > 0) IoUtil.fill(bufs[i], payload[i], 0, payload[i].length);
            first = g.n;
        }
        return NativeTypes.tuple(first, list, (long) g.flags, addr);
    }

    /**
     * The ancillary items of {@code control[0, len)}: for each {@code {offset, level, type, dataLen, warn}}, where
     * {@code dataLen} is -1 for an item that is not returned (its {@code cmsg_len} below 16) and {@code warn} 1 for a
     * malformed or cut item (the walk ends after it). Pure bounds-checked reads of the heap copy.
     */
    static List<long[]> walk(byte[] control, int len) {
        List<long[]> out = new ArrayList<>();
        MemorySegment c = MemorySegment.ofArray(control);
        long off = 0;
        while (off + CMSG_HDR <= len) {
            long cmsgLen = c.get(JAVA_LONG.withByteAlignment(1), off);
            int level = c.get(JAVA_INT.withByteAlignment(1), off + 8), type = c.get(JAVA_INT.withByteAlignment(1), off + 12);
            if (Long.compareUnsigned(cmsgLen, CMSG_HDR) < 0) {
                out.add(new long[]{off, level, type, -1, 1});
                break;
            }
            long data = cmsgLen - CMSG_HDR, room = len - off - CMSG_HDR;
            if (Long.compareUnsigned(data, room) > 0) {
                out.add(new long[]{off, level, type, room, 1});
                break;
            }
            out.add(new long[]{off, level, type, data, 0});
            off += align(cmsgLen);                              // cmsgLen <= len here: no overflow
        }
        return out;
    }

    /**
     * The fallback of {@link #guts} when the heap copy fails: the walk of {@link #walk} done directly on the native
     * control buffer without allocating, closing every descriptor of every {@code SCM_RIGHTS} item (errors ignored).
     */
    private static void closeRights(MemorySegment control, long len) {
        long off = 0;
        while (off + CMSG_HDR <= len) {
            long cmsgLen = control.get(JAVA_LONG.withByteAlignment(1), off);
            if (Long.compareUnsigned(cmsgLen, CMSG_HDR) < 0) return;
            int level = control.get(JAVA_INT.withByteAlignment(1), off + 8), type = control.get(JAVA_INT.withByteAlignment(1), off + 12);
            long data = cmsgLen - CMSG_HDR, room = len - off - CMSG_HDR;
            boolean cut = Long.compareUnsigned(data, room) > 0;
            if (cut) data = room;
            if (level == SOL_SOCKET && type == SCM_RIGHTS) {
                for (long i = 0; i + 4 <= data; i += 4) {
                    try {
                        PosixFds.close(control.get(JAVA_INT.withByteAlignment(1), off + CMSG_HDR + i));
                    } catch (RuntimeException ignored) { /* the original error is reported */ }
                }
            }
            if (cut) return;
            off += align(cmsgLen);
        }
    }

    /** Every descriptor in the {@code SCM_RIGHTS} items of {@link #walk} (whole ints only). */
    private static int[] rights(byte[] control) {
        List<Integer> fds = new ArrayList<>();
        MemorySegment c = MemorySegment.ofArray(control);
        for (long[] it : walk(control, control.length)) {
            if (it[3] < 0 || it[1] != SOL_SOCKET || it[2] != SCM_RIGHTS) continue;
            for (long i = 0; i + 4 <= it[3]; i += 4) fds.add(c.get(JAVA_INT.withByteAlignment(1), it[0] + CMSG_HDR + i));
        }
        int[] out = new int[fds.size()];
        for (int i = 0; i < out.length; i++) out[i] = fds.get(i);
        return out;
    }
}
