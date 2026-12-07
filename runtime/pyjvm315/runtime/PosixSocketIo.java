// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static pyjvm315.runtime.NativeTypes.methodVarKw;
import static pyjvm315.runtime.PosixSockets.EAGAIN;
import static pyjvm315.runtime.PosixSockets.EBADF;
import static pyjvm315.runtime.PosixSockets.EINTR;
import static pyjvm315.runtime.PosixSockets.MSG_DONTWAIT;
import static pyjvm315.runtime.PosixSockets.MSG_WAITALL;
import static pyjvm315.runtime.PosixSockets.POLLIN;
import static pyjvm315.runtime.PosixSockets.POLLOUT;
import static pyjvm315.runtime.PosixSockets.SOCK_CLOEXEC;

import java.lang.foreign.MemorySegment;
import java.math.BigInteger;
import java.util.List;
import java.util.Map;

/**
 * The {@code _socket.socket} methods {@code bind}, {@code listen}, {@code _accept}, {@code connect}, {@code connect_ex},
 * {@code getsockname}, {@code getpeername}, {@code send}, {@code sendall}, {@code sendto}, {@code recv},
 * {@code recv_into}, {@code recvfrom}, {@code recvfrom_into} and {@code shutdown} (n3_plan 1.1, 1.5, 3.6). POSIX only;
 * never loaded on Windows.
 *
 * <p>Every call that can block goes through {@link PosixSocketModule#call} (the wait rule of plan 1.5), except
 * {@code connect}'s wait for completion, which follows CPython's {@code internal_connect} with
 * {@link PosixSockets#waitFd} directly (also for a blocking socket and off the main thread: {@code SO_ERROR} is only
 * meaningful once the descriptor is writable). Native memory: payload goes through {@link PosixSockets#ioBuf} (copied
 * in and out inside {@code Op.run}, after any wait, because {@link PosixFds#awaitReady} writes its {@code pollfd} into
 * the same buffer and a signal handler may reuse it), or through one {@code malloc} for payloads above
 * {@link PosixSockets#BUF_MAX}, freed in {@code finally}. An encoded address is kept on the Java heap and written into
 * the thread's {@code sockaddr} buffer right before the system call; an address the kernel writes is decoded inside
 * {@code Op.run} on success, with the length cell set to 128 and the buffer zeroed before each try.
 *
 * <p>Argument texts are CPython's for direct calls (measured, {@code work/n3/measure/m2-31x.txt} sections C-F and
 * {@code t6m-31x.txt}). Known text gap: CPython reports {@code "recvfrom() takes no keyword arguments"} (without the
 * {@code socket.} prefix) when a method is called through {@code f(*args, **kwargs)}; pyJVM always gives the
 * direct-call text {@code "socket.recvfrom() takes no keyword arguments"}.
 *
 * <p>Known limits: a blocking {@code connect} is one system call, so a signal handler runs only after it returns
 * (CPython ends it early when the handler raises; see {@link #connect}); and a handler for a signal that arrives while
 * the main thread waits in {@code Thread.join} (or another lock wait) runs only at the main thread's next check, for
 * example at the start of the next socket call, where CPython runs it during the join.
 */
final class PosixSocketIo {
    private PosixSocketIo() {}

    private static final Class<?> ME = PosixSocketIo.class;
    /** Linux values (asm-generic errno.h, socket.h): connect's "in progress" and "already connected", and the
     *  {@code SOL_SOCKET} option that reads 1 on a listening socket. */
    private static final int EINPROGRESS = 115, EISCONN = 106, SO_ACCEPTCONN = 30;
    /** CPython's default backlog: {@code Py_MIN(SOMAXCONN, 128)}. */
    private static final int DEFAULT_BACKLOG = 128;
    private static final String[] INTO_KW = {"buffer", "nbytes", "flags"};

    static void install(PyClass cls) {
        for (String[] e : new String[][]{{"bind", "bind"}, {"listen", "listen"}, {"_accept", "accept"}, {"connect", "connect"},
                {"connect_ex", "connectEx"}, {"getsockname", "getsockname"}, {"getpeername", "getpeername"}, {"send", "send"},
                {"sendall", "sendall"}, {"sendto", "sendto"}, {"recv", "recv"}, {"recv_into", "recvInto"}, {"recvfrom", "recvfrom"},
                {"recvfrom_into", "recvfromInto"}, {"shutdown", "shutdown"}})
            methodVarKw(cls, ME, e[0], e[1], "self", "args", "kwargs", new PyDict());
    }

    // ---- argument helpers -------------------------------------------------------------------------------------------

    private static List<Object> items(Object args) { return ((PyTuple) args).items; }

    @SuppressWarnings("unchecked")
    private static Map<Object, Object> kw(Object kwargs) { return (Map<Object, Object>) kwargs; }

    /** METH_NOARGS: {@code socket.getsockname() takes no arguments (1 given)}. */
    private static void noArgs(String name, Object args, Object kwargs) {
        if (!kw(kwargs).isEmpty()) throw SocketCommon.takesNoKeywords("socket." + name + "()");
        int n = items(args).size();
        if (n != 0) throw SocketCommon.takesNoArguments("socket." + name + "()", n);
    }

    /** METH_O: {@code socket.bind() takes exactly one argument (0 given)}. */
    private static Object oneArg(String name, Object args, Object kwargs) {
        if (!kw(kwargs).isEmpty()) throw SocketCommon.takesNoKeywords("socket." + name + "()");
        List<Object> a = items(args);
        if (a.size() != 1) throw SocketCommon.takesExactlyOne("socket." + name + "()", a.size());
        return a.get(0);
    }

    /** METH_VARARGS with {@code PyArg_ParseTuple} counts: {@code recv() takes at least 1 argument (0 given)}. */
    private static List<Object> varArgs(String name, Object args, Object kwargs, int min, int max) {
        if (!kw(kwargs).isEmpty()) throw SocketCommon.takesNoKeywords("socket." + name + "()");
        List<Object> a = items(args);
        int n = a.size();
        if (n < min) throw new PyException("TypeError", name + "() takes at least " + min + " argument" + (min == 1 ? "" : "s") + " (" + n + " given)");
        if (n > max) throw new PyException("TypeError", name + "() takes at most " + max + " argument" + (max == 1 ? "" : "s") + " (" + n + " given)");
        return a;
    }

    /** {@code send}/{@code sendall}: Argument Clinic texts on 3.15 ({@code send expected at least 1 argument, got 0}). */
    private static List<Object> sendArgs(String name, Object args, Object kwargs) {
        if (!LangVersion.atLeast(3, 15)) return varArgs(name, args, kwargs, 1, 2);
        if (!kw(kwargs).isEmpty()) throw SocketCommon.takesNoKeywords("socket." + name + "()");
        List<Object> a = items(args);
        if (a.isEmpty()) throw new PyException("TypeError", name + " expected at least 1 argument, got 0");
        if (a.size() > 2) throw new PyException("TypeError", name + " expected at most 2 arguments, got " + a.size());
        return a;
    }

    /** The send flags: {@code i} format before 3.15, Argument Clinic's {@code PyLong_AsInt} from 3.15. */
    private static int sendFlags(List<Object> a) {
        if (a.size() < 2) return 0;
        return LangVersion.atLeast(3, 15) ? asInt(a.get(1)) : parseInt(a.get(1));
    }

    /** The {@code i} format of {@code PyArg_ParseTuple}: a C long, then the C int range texts. */
    private static int parseInt(Object o) {
        long v = PosixSocketModule.cLong(o);
        if (v > Integer.MAX_VALUE) throw new PyException("OverflowError", "signed integer is greater than maximum");
        if (v < Integer.MIN_VALUE) throw new PyException("OverflowError", "signed integer is less than minimum");
        return (int) v;
    }

    /** {@code PyLong_AsInt}: {@code Python int too large to convert to C int}. */
    private static int asInt(Object o) {
        Object u = NativeSubclass.unwrap(o);
        BigInteger v = u instanceof Long l ? BigInteger.valueOf(l) : BuiltinsExtra.rangeIndex(u);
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

    /** The {@code y*} format: any C-contiguous bytes-like object. */
    private static byte[] data(Object o) { return IoUtil.bytesLike(o); }

    /**
     * The {@code w*} format of {@code recv_into}/{@code recvfrom_into}: a bytearray, a writable contiguous memoryview or
     * an {@code array.array}; anything else is {@code TypeError("<name>() argument 1 must be read-write bytes-like
     * object, not <type>")}.
     */
    private static Object writable(Object o, String name) {
        Object t = NativeSubclass.unwrap(o);
        boolean ok = t instanceof PyByteArray || (t instanceof PyMemoryView v && !v.readonly() && v.contiguous()) || ArrayModule.asArray(t) != null;
        if (!ok) throw new PyException("TypeError", name + "() argument 1 must be read-write bytes-like object, not " + PyRuntime.typeName(o));
        return t;
    }

    /**
     * {@code "w*|ni:<name>"} with keywords {@code buffer}, {@code nbytes}, {@code flags} ({@code recv_into},
     * {@code recvfrom_into}): returns {buffer (checked writable), nbytes or 0L, flags or 0L}.
     */
    private static Object[] intoArgs(String name, List<Object> a, Map<Object, Object> k) {
        int n = a.size() + k.size();
        if (n > 3) throw new PyException("TypeError", name + "() takes at most 3 arguments (" + n + " given)");
        Object[] v = {null, 0L, 0L, null};
        boolean[] set = new boolean[3];
        for (int i = 0; i < a.size(); i++) { v[i] = a.get(i); set[i] = true; }
        for (Map.Entry<Object, Object> e : k.entrySet()) {
            int i = List.of(INTO_KW).indexOf(e.getKey());
            if (i < 0) throw new PyException("TypeError", name + "() got an unexpected keyword argument '" + e.getKey() + "'");
            if (i < a.size()) throw new PyException("TypeError", "argument for " + name + "() given by name ('" + e.getKey() + "') and position (" + (i + 1) + ")");
            v[i] = e.getValue();
            set[i] = true;
        }
        if (!set[0]) throw new PyException("TypeError", name + "() missing required argument 'buffer' (pos 1)");
        Object arg = v[0];
        PyMemoryView view = BufferProtocol.acquireWritable(arg);   // an exporter of __buffer__: one writable view for the whole call
        if (view == null && BufferProtocol.exports(arg)) throw new PyException("TypeError", name + "() argument 1 must be read-write bytes-like object, not " + PyRuntime.typeName(arg));
        try {
            v[0] = view != null ? view : writable(arg, name);
            v[1] = set[1] ? ssize(v[1]) : 0L;
            v[2] = set[2] ? (long) parseInt(v[2]) : 0L;
        } catch (RuntimeException e) {
            if (view != null) BufferProtocol.release(arg, view);
            throw e;
        }
        v[3] = view != null ? arg : null;
        return v;
    }

    /** Gives back the writable view {@link #intoArgs} took from an exporter of {@code __buffer__} (v[3]); a no-op for any other buffer. */
    private static void giveBack(Object[] v) {
        if (v[3] != null) BufferProtocol.release(v[3], (PyMemoryView) v[0]);
    }

    private static PyException osError(int errno) { return PosixSocketModule.osError(errno); }

    private static boolean mainThread() { return SignalModule.active && SignalModule.isMain(); }

    // ---- addresses --------------------------------------------------------------------------------------------------

    /**
     * An encoded {@code sockaddr} kept on the Java heap: audit hooks and signal handlers that run between the conversion
     * and the system call may use the thread's address buffer, so it is written back right before the call.
     */
    private record Addr(byte[] bytes) {
        int len() { return bytes.length; }
        MemorySegment put() {
            MemorySegment sa = PosixSockets.tl().addr;
            MemorySegment.copy(bytes, 0, sa, JAVA_BYTE, 0, bytes.length);
            return sa;
        }
    }

    private static Addr encode(PosixSocketModule.Sock s, Object address, String caller) {
        MemorySegment sa = PosixSockets.tl().addr;
        int len = PosixSockAddr.encode(s.family, address, caller, sa);
        return new Addr(sa.asSlice(0, len).toArray(JAVA_BYTE));
    }

    /** Zeroes the thread's address buffer and sets the length cell to its size, before a call that writes an address. */
    private static void prepareAddr(PosixSockets.Tl t) {
        t.addr.fill((byte) 0);
        t.len.set(JAVA_INT, 0, PosixSockets.ADDR_SIZE);
    }

    private static Object decodeAddr(PosixSockets.Tl t) {
        int len = Math.min(t.len.get(JAVA_INT, 0), PosixSockets.ADDR_SIZE);
        return PosixSockAddr.decode(t.addr, len);
    }

    // ---- the I/O rule -----------------------------------------------------------------------------------------------

    /**
     * {@link PosixSocketModule#call} for an operation with caller-supplied {@code flags}. A caller's own
     * {@code MSG_DONTWAIT} on a blocking socket makes one direct try (CPython raises {@code BlockingIOError} at once;
     * the main-thread pre-wait would block) and disables the added {@code MSG_DONTWAIT}; so does {@code MSG_WAITALL}
     * (the kernel must be allowed to wait for all of it).
     */
    private static long io(PosixSocketModule.Sock s, short events, long deadline, boolean dontwaitOk, int flags, PosixSocketModule.Op op) {
        if ((flags & MSG_DONTWAIT) != 0 && s.timeoutNs < 0) return direct(s, op);
        boolean ok = dontwaitOk && (flags & (MSG_DONTWAIT | MSG_WAITALL)) == 0;
        return PosixSocketModule.call(s, events, deadline, ok, op);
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

    // ---- bind, listen, accept, shutdown, names ----------------------------------------------------------------------

    /** {@code bind(address)}: conversion, the audit event {@code socket.bind (self, address)}, then {@code bind(2)}. */
    public static Object bind(Object self, Object args, Object kwargs) {
        Object address = oneArg("bind", args, kwargs);
        PosixSocketModule.Sock s = PosixSocketModule.sock(self);
        Addr ad = encode(s, address, "bind");
        if (SysExtras.auditing()) SysExtras.audit("socket.bind", self, address);
        int fd = s.fd;
        if (fd < 0) throw osError(EBADF);
        long r = PosixSockets.bind(fd, ad.put(), ad.len());
        if (r < 0) throw osError((int) -r);
        return null;
    }

    /** {@code listen([backlog])}: default 128; a negative backlog is 0 (CPython). */
    public static Object listen(Object self, Object args, Object kwargs) {
        List<Object> a = varArgs("listen", args, kwargs, 0, 1);
        int backlog = a.isEmpty() ? DEFAULT_BACKLOG : parseInt(a.get(0));
        if (backlog < 0) backlog = 0;
        PosixSocketModule.Sock s = PosixSocketModule.sock(self);
        int fd = s.fd;
        if (fd < 0) throw osError(EBADF);
        long r = PosixSockets.listen(fd, backlog);
        if (r < 0) throw osError((int) -r);
        return null;
    }

    /**
     * {@code _accept()} -> {@code (fd, address)}: {@code accept4(..., SOCK_CLOEXEC)} through the wait rule. The new
     * descriptor is adopted inside the operation, before anything else can fail, and closed again if its address cannot
     * be decoded; it is returned even if this socket was closed meanwhile (spike note 4: the result must not leak).
     */
    public static Object accept(Object self, Object args, Object kwargs) {
        noArgs("_accept", args, kwargs);
        PosixSocketModule.Sock s = PosixSocketModule.sock(self);
        Object[] addr = new Object[1];
        PosixSocketModule.Op op = (fd, extra) -> {
            PosixSockets.Tl t = PosixSockets.tl();
            prepareAddr(t);
            long r = PosixSockets.accept4(fd, t.addr, t.len, SOCK_CLOEXEC);
            if (r < 0) return r;
            PosixFds.adopt((int) r);
            try {
                addr[0] = decodeAddr(t);
            } catch (RuntimeException | Error e) {
                try { PosixFds.close((int) r); } catch (RuntimeException ignored) { /* the decode error is reported */ }
                throw e;
            }
            return r;
        };
        // A blocking socket that is not listening fails accept at once (EINVAL, or EOPNOTSUPP for a datagram socket), as
        // in CPython; the main thread's readiness pre-wait would never return for it (an unconnected UDP socket never
        // reports POLLIN). Only for a blocking socket: on a timeout socket CPython waits first, so a datagram _accept
        // raises TimeoutError after the timeout (measured; t6_check section D), which call() reproduces. Race: if another
        // thread calls listen between this check and accept4, the direct accept4 blocks without the pre-wait, so
        // signal handlers run only after it returns.
        int fd0 = s.fd;
        int[] listening = {1};
        if (s.timeoutNs < 0 && fd0 >= 0 && PosixSockets.intOption(fd0, PosixSockets.SOL_SOCKET, SO_ACCEPTCONN, listening) == 0
                && listening[0] == 0)
            return NativeTypes.tuple(direct(s, op), addr[0]);
        long nfd = PosixSocketModule.call(s, POLLIN, 0, false, op);
        return NativeTypes.tuple(nfd, addr[0]);
    }

    /** {@code shutdown(how)}: {@code PyLong_AsInt}, then {@code shutdown(2)}. */
    public static Object shutdown(Object self, Object args, Object kwargs) {
        int how = asInt(oneArg("shutdown", args, kwargs));
        PosixSocketModule.Sock s = PosixSocketModule.sock(self);
        int fd = s.fd;
        if (fd < 0) throw osError(EBADF);
        long r = PosixSockets.shutdown(fd, how);
        if (r < 0) throw osError((int) -r);
        return null;
    }

    public static Object getsockname(Object self, Object args, Object kwargs) {
        noArgs("getsockname", args, kwargs);
        return name(PosixSocketModule.sock(self), false);
    }

    public static Object getpeername(Object self, Object args, Object kwargs) {
        noArgs("getpeername", args, kwargs);
        return name(PosixSocketModule.sock(self), true);
    }

    private static Object name(PosixSocketModule.Sock s, boolean peer) {
        int fd = s.fd;
        if (fd < 0) throw osError(EBADF);
        PosixSockets.Tl t = PosixSockets.tl();
        prepareAddr(t);
        long r = peer ? PosixSockets.getpeername(fd, t.addr, t.len) : PosixSockets.getsockname(fd, t.addr, t.len);
        if (r < 0) throw osError((int) -r);
        return decodeAddr(t);
    }

    // ---- connect ----------------------------------------------------------------------------------------------------

    public static Object connect(Object self, Object args, Object kwargs) {
        connectCore(self, oneArg("connect", args, kwargs), "connect", true);
        return null;
    }

    /** {@code connect_ex(address)}: the errno instead of an OSError (a timeout is EWOULDBLOCK, 11); other errors raise. */
    public static Object connectEx(Object self, Object args, Object kwargs) {
        return (long) connectCore(self, oneArg("connect_ex", args, kwargs), "connect_ex", false);
    }

    private static int fail(int errno, boolean raise) {
        if (raise) throw osError(errno);
        return errno;
    }

    /**
     * CPython's {@code internal_connect}: conversion, the audit event {@code socket.connect (self, address)}, then
     * {@code connect(2)}. {@code EINPROGRESS} on a timeout socket, or {@code EINTR} (after the pending handlers ran) on
     * any but a non-blocking socket, waits until the descriptor is writable (with the socket's timeout, sliced on the
     * main thread so handlers run) and then reads {@code SO_ERROR}: 0 or {@code EISCONN} is success, else that error.
     * A blocking connect itself is one blocking call (plan 1.5, limit). Measured consequence (t6m-315.txt section on
     * connect and signals): CPython ends a blocking connect early when a signal handler raises, while pyJVM runs the
     * handler only after {@code connect(2)} returns (completed, refused or timed out by the kernel); a returning handler
     * behaves the same in both. Returns 0 or, when {@code raise} is false, the errno.
     */
    private static int connectCore(Object self, Object address, String caller, boolean raise) {
        PosixSocketModule.Sock s = PosixSocketModule.sock(self);
        Addr ad = encode(s, address, caller);
        if (SysExtras.auditing()) SysExtras.audit("socket.connect", self, address);
        boolean main = mainThread();
        if (main) SignalModule.dispatchPending();
        int fd = s.fd;
        if (fd < 0) return fail(EBADF, raise);
        long timeout = s.timeoutNs;
        long r = PosixSockets.connect(fd, ad.put(), ad.len());
        if (r == 0) return 0;
        int err = (int) -r;
        boolean wait;
        if (err == EINTR) {
            SignalModule.dispatchPending();
            wait = timeout != 0;
        } else wait = timeout > 0 && err == EINPROGRESS;
        if (!wait) return fail(err, raise);
        long deadline = timeout > 0 ? System.nanoTime() + timeout : PosixSockets.NO_DEADLINE;
        int[] out = new int[1];
        while (true) {
            fd = s.fd;
            if (fd < 0) return fail(EBADF, raise);
            int w = PosixSockets.waitFd(fd, POLLOUT, deadline, main);
            if (w == 0) {
                if (raise) throw SocketCommon.timedOut();
                return EAGAIN;                           // SOCK_TIMEOUT_ERR = EWOULDBLOCK
            }
            if (w < 0) return fail(-w, raise);
            if (s.fd != fd) return fail(EBADF, raise);
            r = PosixSockets.intOption(fd, PosixSockets.SOL_SOCKET, PosixSockets.SO_ERROR, out);
            if (r == -EINTR) { SignalModule.dispatchPending(); continue; }
            if (r < 0) return fail((int) -r, raise);
            int e = out[0];
            if (e == 0 || e == EISCONN) return 0;
            if (e == EAGAIN && timeout > 0) continue;
            return fail(e, raise);
        }
    }

    // ---- sending ----------------------------------------------------------------------------------------------------

    /** {@code send(data[, flags])}: one {@code send(2)} through the wait rule; returns the count sent. */
    public static Object send(Object self, Object args, Object kwargs) {
        List<Object> a = sendArgs("send", args, kwargs);
        byte[] b = data(a.get(0));
        int flags = sendFlags(a);
        PosixSocketModule.Sock s = PosixSocketModule.sock(self);
        return sendOnce(s, b, 0, b.length, flags, 0, false, null);
    }

    /**
     * One {@code send(2)} (or {@code sendto(2)} with {@code to}) of {@code b[off, off+len)} through the wait rule.
     * {@code own} is a native copy of exactly {@code b[off, off+len)} (the {@code malloc} path, made by the recursive
     * call and freed by it) or null: then the bytes are copied into the thread buffer inside the operation.
     */
    private static long sendOnce(PosixSocketModule.Sock s, byte[] b, int off, long len, int flags, long deadline, boolean dontwaitOk, MemorySegment own) {
        if (own == null && len > PosixSockets.BUF_MAX) {
            MemorySegment m = PosixNative.nativeAlloc(len);
            try {
                MemorySegment.copy(b, off, m, JAVA_BYTE, 0, (int) len);
                return sendOnce(s, b, off, len, flags, deadline, dontwaitOk, m);
            } finally {
                PosixNative.nativeFree(m);
            }
        }
        return io(s, POLLOUT, deadline, dontwaitOk, flags, (fd, extra) -> {
            MemorySegment buf;
            if (own != null) buf = own;                       // exactly b[off, off+len)
            else {
                buf = PosixSockets.ioBuf(len);
                MemorySegment.copy(b, off, buf, JAVA_BYTE, 0, (int) len);
            }
            return PosixSockets.send(fd, buf, len, flags | extra);
        });
    }

    /**
     * {@code sendall(data[, flags])}: {@code send(2)} until everything is sent, with one deadline for the whole call
     * (a timeout socket), the pending handlers run between chunks, and on the main thread with a blocking socket every
     * chunk sent with {@code MSG_DONTWAIT} after a sliced wait (plan 1.5), so the call stays interruptible. A payload
     * above {@code BUF_MAX} is copied to native memory once and sent from there.
     */
    public static Object sendall(Object self, Object args, Object kwargs) {
        List<Object> a = sendArgs("sendall", args, kwargs);
        byte[] b = data(a.get(0));
        int flags = sendFlags(a);
        PosixSocketModule.Sock s = PosixSocketModule.sock(self);
        long timeout = s.timeoutNs;
        long deadline = 0;
        if (timeout > 0) {
            deadline = System.nanoTime() + timeout;
            if (deadline == 0) deadline = 1;                 // 0 means "none given" to call
        }
        int n = b.length;
        MemorySegment own = n > PosixSockets.BUF_MAX ? PosixNative.nativeAlloc(n) : null;
        try {
            if (own != null) MemorySegment.copy(b, 0, own, JAVA_BYTE, 0, n);
            int off = 0;
            do {
                final int o = off;
                long r;
                if (own != null) {
                    final long len = n - o;
                    r = io(s, POLLOUT, deadline, true, flags, (fd, extra) -> PosixSockets.send(fd, own.asSlice(o, len), len, flags | extra));
                } else r = sendOnce(s, b, o, n - o, flags, deadline, true, null);
                off += (int) r;
                SignalModule.dispatchPending();              // CPython's PyErr_CheckSignals between chunks (main thread only)
            } while (off < n);
        } finally {
            if (own != null) PosixNative.nativeFree(own);
        }
        return null;
    }

    /**
     * {@code sendto(data, [flags,] address)}: data, flags, then the address are converted in that order; the audit event
     * {@code socket.sendto (self, address)}; one {@code sendto(2)} through the wait rule.
     */
    public static Object sendto(Object self, Object args, Object kwargs) {
        if (!kw(kwargs).isEmpty()) throw SocketCommon.takesNoKeywords("socket.sendto()");
        List<Object> a = items(args);
        if (a.size() != 2 && a.size() != 3) throw new PyException("TypeError", "sendto() takes 2 or 3 arguments (" + a.size() + " given)");
        byte[] b = data(a.get(0));
        int flags = a.size() == 3 ? parseInt(a.get(1)) : 0;
        Object address = a.get(a.size() - 1);
        PosixSocketModule.Sock s = PosixSocketModule.sock(self);
        Addr ad = encode(s, address, "sendto");
        if (SysExtras.auditing()) SysExtras.audit("socket.sendto", self, address);
        long len = b.length;
        MemorySegment own = len > PosixSockets.BUF_MAX ? PosixNative.nativeAlloc(len) : null;
        try {
            if (own != null) MemorySegment.copy(b, 0, own, JAVA_BYTE, 0, (int) len);
            return io(s, POLLOUT, 0, false, flags, (fd, extra) -> {
                MemorySegment buf = own;
                if (buf == null) {
                    buf = PosixSockets.ioBuf(len);
                    MemorySegment.copy(b, 0, buf, JAVA_BYTE, 0, (int) len);
                }
                return PosixSockets.sendto(fd, buf, len, flags | extra, ad.put(), ad.len());
            });
        } finally {
            if (own != null) PosixNative.nativeFree(own);
        }
    }

    // ---- receiving --------------------------------------------------------------------------------------------------

    /**
     * One receive of up to {@code n} bytes through the wait rule ({@code recv(2)}, or {@code recvfrom(2)} when
     * {@code from} is non-null: then {@code from[0]} gets the decoded sender address). The data is copied out inside the
     * operation; above {@code BUF_MAX} the buffer is {@code malloc}ed and freed in {@code finally}. On the main thread a
     * blocking socket adds {@code MSG_DONTWAIT} after the pre-wait unless the caller passed {@code MSG_WAITALL}.
     * The kernel's return value goes to {@code got[0]}: with {@code MSG_TRUNC} on a datagram socket it is the datagram's
     * full length and can exceed {@code n}; only the {@code min(r, n)} bytes actually written are copied out.
     */
    private static byte[] receive(PosixSocketModule.Sock s, long n, int flags, Object[] from, long[] got) {
        if (n > Integer.MAX_VALUE - 8) throw new PyException("MemoryError", null);   // args (), as CPython's PyErr_NoMemory
        boolean big = n > PosixSockets.BUF_MAX;
        MemorySegment own = big ? PosixNative.nativeAlloc(n) : null;
        byte[][] out = new byte[1][];
        try {
            io(s, POLLIN, 0, true, flags, (fd, extra) -> {
                MemorySegment buf = big ? own : PosixSockets.ioBuf(n);
                long r;
                if (from == null) r = PosixSockets.recv(fd, buf, n, flags | extra);
                else {
                    PosixSockets.Tl t = PosixSockets.tl();
                    prepareAddr(t);
                    r = PosixSockets.recvfrom(fd, buf, n, flags | extra, t.addr, t.len);
                    if (r >= 0) from[0] = decodeAddr(t);
                }
                if (r >= 0) {
                    out[0] = buf.asSlice(0, Math.min(r, n)).toArray(JAVA_BYTE);
                    got[0] = r;
                }
                return r;
            });
        } finally {
            if (big) PosixNative.nativeFree(own);
        }
        return out[0];
    }

    /**
     * The bytes {@code recv}/{@code recvfrom} return when the kernel reported {@code r} bytes but only {@code d} were
     * written ({@code MSG_TRUNC} on a datagram socket, {@code r > bufsize}). Measured (work/n3/measure/t9r.py): 3.15
     * raises {@code ValueError: size larger than allocated size}; 3.13/3.14 return {@code r} bytes whose tail past
     * {@code bufsize} is uninitialised memory. Deviation: here that tail is zeroed.
     */
    private static byte[] truncated(byte[] d, long r) {
        if (r <= d.length) return d;
        if (LangVersion.atLeast(3, 15)) throw new PyException("ValueError", "size larger than allocated size");
        if (r > Integer.MAX_VALUE - 8) throw new PyException("MemoryError", null);
        return java.util.Arrays.copyOf(d, (int) r);
    }

    /** {@code recv(bufsize[, flags])}; {@code bufsize} 0 returns {@code b''} without a system call (CPython). */
    public static Object recv(Object self, Object args, Object kwargs) {
        List<Object> a = varArgs("recv", args, kwargs, 1, 2);
        long n = ssize(a.get(0));
        int flags = a.size() > 1 ? parseInt(a.get(1)) : 0;
        if (n < 0) throw new PyException("ValueError", "negative buffersize in recv");
        PosixSocketModule.Sock s = PosixSocketModule.sock(self);
        if (n == 0) return new PyBytes(new byte[0]);
        long[] got = new long[1];
        byte[] d = receive(s, n, flags, null, got);
        return new PyBytes(truncated(d, got[0]));
    }

    /** {@code recvfrom(bufsize[, flags])} -> {@code (data, address)}; the address is None when the kernel gives none. */
    public static Object recvfrom(Object self, Object args, Object kwargs) {
        List<Object> a = varArgs("recvfrom", args, kwargs, 1, 2);
        long n = ssize(a.get(0));
        int flags = a.size() > 1 ? parseInt(a.get(1)) : 0;
        if (n < 0) throw new PyException("ValueError", "negative buffersize in recvfrom");
        PosixSocketModule.Sock s = PosixSocketModule.sock(self);
        Object[] from = new Object[1];
        long[] got = new long[1];
        byte[] d = receive(s, n, flags, from, got);
        return NativeTypes.tuple(new PyBytes(truncated(d, got[0])), from[0]);
    }

    /**
     * {@code recv_into(buffer[, nbytes[, flags]])}: nbytes 0 means the buffer's length; only the bytes received are
     * written back; a length of 0 returns 0 without a system call (CPython).
     */
    public static Object recvInto(Object self, Object args, Object kwargs) {
        Object[] v = intoArgs("recv_into", items(args), kw(kwargs));
        try {
            long n = (Long) v[1];
            if (n < 0) throw new PyException("ValueError", "negative buffersize in recv_into");
            int size = IoUtil.bufferSize(v[0]);
            if (n == 0) n = size;
            if (size < n) throw new PyException("ValueError", "buffer too small for requested bytes");
            PosixSocketModule.Sock s = PosixSocketModule.sock(self);
            if (n == 0) return 0L;
            long[] got = new long[1];
            byte[] d = receive(s, n, (int) (long) (Long) v[2], null, got);
            IoUtil.fill(v[0], d, 0, d.length);
            return got[0];                                  // MSG_TRUNC: the full length, as CPython (t9r.py)
        } finally {
            giveBack(v);
        }
    }

    /** {@code recvfrom_into(buffer[, nbytes[, flags]])} -> {@code (nbytes, address)}. */
    public static Object recvfromInto(Object self, Object args, Object kwargs) {
        Object[] v = intoArgs("recvfrom_into", items(args), kw(kwargs));
        try {
            long n = (Long) v[1];
            if (n < 0) throw new PyException("ValueError", "negative buffersize in recvfrom_into");
            int size = IoUtil.bufferSize(v[0]);
            if (n == 0) n = size;
            else if (n > size) throw new PyException("ValueError", "nbytes is greater than the length of the buffer");
            PosixSocketModule.Sock s = PosixSocketModule.sock(self);
            Object[] from = new Object[1];
            long[] got = new long[1];
            byte[] d = receive(s, n, (int) (long) (Long) v[2], from, got);
            IoUtil.fill(v[0], d, 0, d.length);
            return NativeTypes.tuple(got[0], from[0]);
        } finally {
            giveBack(v);
        }
    }
}
