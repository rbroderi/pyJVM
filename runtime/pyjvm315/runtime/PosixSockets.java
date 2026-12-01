// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;
import static java.lang.foreign.ValueLayout.JAVA_SHORT;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;

/**
 * Every FFM handle of the socket calls and one raw wrapper per call (n3_plan 1.2, 3.1, the rows {@code socket} through
 * {@code setsockopt}), the per-thread scratch {@link Tl} and the wait primitive {@link #waitFd} (1.5). POSIX only; never
 * loaded on Windows.
 *
 * <p>The raw wrappers make exactly one system call and return its result ({@code >= 0}) or {@code -errno}; they never
 * throw for an OS error, never retry {@code EINTR} and touch no Python object: the callers ({@link PosixSocketModule#call}
 * and the method classes) build the exceptions. Every pointer they pass is native memory owned by the caller, at least
 * as large as the length passed with it; a {@code socklen_t} cell is set by the caller before each call and read only
 * after the call succeeded. The send wrappers add {@code MSG_NOSIGNAL} (1.5: the JVM must never get {@code SIGPIPE},
 * even if a library re-enabled it).
 *
 * <p>The name-service and text functions ({@code getaddrinfo}, {@code inet_pton}, ...) are not here: they live in
 * {@link PosixSockAddr}, {@link PosixNetDb} and {@link PosixResolver}. {@code close} and {@code dup} are
 * {@link PosixFds#close}/{@link PosixFds#dup}; {@code poll} is {@link PosixSelect#poll}.
 */
final class PosixSockets {
    private PosixSockets() {}

    static final int EBADF = 9, EINTR = 4, EAGAIN = 11, ENOTSOCK = 88, ECONNRESET = 104;
    static final int SOL_SOCKET = 1, SO_TYPE = 3, SO_ERROR = 4, SO_PROTOCOL = 38;
    static final int SOCK_NONBLOCK = 2048, SOCK_CLOEXEC = 524288;
    static final int MSG_DONTWAIT = 64, MSG_WAITALL = 256, MSG_NOSIGNAL = 16384;
    static final short POLLIN = 1, POLLOUT = 4;
    /** {@code sizeof(struct sockaddr_storage)}: the size of {@link Tl#addr}, and what a length cell is set to before a call that writes an address. */
    static final int ADDR_SIZE = 128;
    /** The option buffer: {@code getsockopt}'s largest {@code buflen} (1024) plus 16 guard bytes. */
    static final int OPT_SIZE = 1024 + 16;
    /** {@link #waitFd}'s slice on the main thread while signal handling is active (N0's latency). */
    static final int SLICE_MS = 50;
    /** {@link #waitFd} without a deadline. */
    static final long NO_DEADLINE = Long.MIN_VALUE;
    /** Payload above this goes through {@code malloc} instead of the thread buffer (which grows up to this size). */
    static final long BUF_MAX = 1L << 20;

    private static final MethodHandle SOCKET = PosixNative.fn("socket", FunctionDescriptor.of(JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT));
    private static final MethodHandle SOCKETPAIR = PosixNative.fn("socketpair", FunctionDescriptor.of(JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT, ADDRESS));
    private static final MethodHandle BIND = PosixNative.fn("bind", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, JAVA_INT));
    private static final MethodHandle CONNECT = PosixNative.fn("connect", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, JAVA_INT));
    private static final MethodHandle LISTEN = PosixNative.fn("listen", FunctionDescriptor.of(JAVA_INT, JAVA_INT, JAVA_INT));
    private static final MethodHandle SHUTDOWN = PosixNative.fn("shutdown", FunctionDescriptor.of(JAVA_INT, JAVA_INT, JAVA_INT));
    private static final MethodHandle ACCEPT4 = PosixNative.fn("accept4", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, ADDRESS, JAVA_INT));
    private static final MethodHandle SEND = PosixNative.fn("send", FunctionDescriptor.of(JAVA_LONG, JAVA_INT, ADDRESS, JAVA_LONG, JAVA_INT));
    private static final MethodHandle RECV = PosixNative.fn("recv", FunctionDescriptor.of(JAVA_LONG, JAVA_INT, ADDRESS, JAVA_LONG, JAVA_INT));
    private static final MethodHandle SENDTO = PosixNative.fn("sendto", FunctionDescriptor.of(JAVA_LONG, JAVA_INT, ADDRESS, JAVA_LONG, JAVA_INT, ADDRESS, JAVA_INT));
    private static final MethodHandle RECVFROM = PosixNative.fn("recvfrom", FunctionDescriptor.of(JAVA_LONG, JAVA_INT, ADDRESS, JAVA_LONG, JAVA_INT, ADDRESS, ADDRESS));
    private static final MethodHandle SENDMSG = PosixNative.fn("sendmsg", FunctionDescriptor.of(JAVA_LONG, JAVA_INT, ADDRESS, JAVA_INT));
    private static final MethodHandle RECVMSG = PosixNative.fn("recvmsg", FunctionDescriptor.of(JAVA_LONG, JAVA_INT, ADDRESS, JAVA_INT));
    private static final MethodHandle GETSOCKNAME = PosixNative.fn("getsockname", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, ADDRESS));
    private static final MethodHandle GETPEERNAME = PosixNative.fn("getpeername", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, ADDRESS));
    private static final MethodHandle GETSOCKOPT = PosixNative.fn("getsockopt", FunctionDescriptor.of(JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT, ADDRESS, ADDRESS));
    private static final MethodHandle SETSOCKOPT = PosixNative.fn("setsockopt", FunctionDescriptor.of(JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT, ADDRESS, JAVA_INT));

    // ---- per-thread scratch (1.2) ---------------------------------------------------------------------------

    /**
     * Native scratch of one thread ({@code Arena.ofAuto()}, freed by the GC after the thread): {@code addr} a
     * {@code sockaddr_storage}, {@code len} a length cell (8 bytes; a {@code socklen_t} is the first 4), {@code opt}
     * option and small result buffers (also the {@code int[2]} of {@code socketpair}), {@code pfd} the one
     * {@code pollfd} of {@link #waitFd}. A Python signal handler may make socket calls on this thread and reuse all of
     * them, so nothing written before {@link SignalModule#dispatchPending()} is read after it.
     */
    static final class Tl {
        final MemorySegment addr, len, opt, pfd;
        Tl() {
            Arena a = Arena.ofAuto();
            addr = a.allocate(ADDR_SIZE, 8);
            len = a.allocate(8, 8);
            opt = a.allocate(OPT_SIZE, 8);
            pfd = a.allocate(8, 8);
        }
    }

    private static final ThreadLocal<Tl> TL = ThreadLocal.withInitial(Tl::new);

    static Tl tl() { return TL.get(); }

    /**
     * The payload buffer for {@code n <= BUF_MAX} bytes: {@link PosixNative#tl()}'s I/O buffer, grown as
     * {@code PosixFds} grows it (a new segment replaces the old one, so re-read it after handlers ran). Larger payloads
     * use {@link PosixNative#nativeAlloc} and {@link PosixNative#nativeFree} in {@code finally}; asking for more is a
     * programming error ({@link IllegalArgumentException}), never a smaller buffer.
     *
     * <p>Shared with {@link PosixFds#awaitReady}, which writes its {@code pollfd} into this same buffer: a caller of
     * {@link PosixSocketModule#call} copies payload into (send) and out of (receive) the buffer inside {@code Op.run},
     * after the wait, never before {@code call} or after it returns.
     */
    static MemorySegment ioBuf(long n) {
        if (n < 0 || n > BUF_MAX) throw new IllegalArgumentException("ioBuf(" + n + "): above BUF_MAX, use nativeAlloc");
        PosixNative.Tl t = PosixNative.tl();
        if (n > t.cap) {
            long c = Math.min(BUF_MAX, Math.max(n, Long.highestOneBit(n - 1) << 1));
            t.buf = Arena.ofAuto().allocate(c);
            t.cap = c;
        }
        return t.buf;
    }

    // ---- raw wrappers: result or -errno, one call each ----------------------------------------------------------

    private static long ret(long r, MemorySegment cs) { return r >= 0 ? r : -PosixNative.errno(cs); }

    /** {@code socket(2)}; the caller adds {@code SOCK_CLOEXEC}. Returns the descriptor (not yet adopted) or -errno. */
    static long socket(int family, int type, int proto) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((int) SOCKET.invokeExact(cs, family, type, proto), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    /** {@code socketpair(2)} into the 8-byte native {@code sv}; the caller adds {@code SOCK_CLOEXEC}. 0 or -errno. */
    static long socketpair(int family, int type, int proto, MemorySegment sv) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((int) SOCKETPAIR.invokeExact(cs, family, type, proto, sv), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    static long bind(int fd, MemorySegment addr, int len) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((int) BIND.invokeExact(cs, fd, addr, len), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    static long connect(int fd, MemorySegment addr, int len) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((int) CONNECT.invokeExact(cs, fd, addr, len), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    static long listen(int fd, int backlog) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((int) LISTEN.invokeExact(cs, fd, backlog), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    static long shutdown(int fd, int how) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((int) SHUTDOWN.invokeExact(cs, fd, how), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    /** {@code accept4(2)}; {@code addr} and {@code lenCell} may both be NULL. Returns the descriptor (not yet adopted) or -errno. */
    static long accept4(int fd, MemorySegment addr, MemorySegment lenCell, int flags) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((int) ACCEPT4.invokeExact(cs, fd, addr, lenCell, flags), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    /** {@code send(2)} with {@code MSG_NOSIGNAL} added. */
    static long send(int fd, MemorySegment buf, long n, int flags) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((long) SEND.invokeExact(cs, fd, buf, n, flags | MSG_NOSIGNAL), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    static long recv(int fd, MemorySegment buf, long n, int flags) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((long) RECV.invokeExact(cs, fd, buf, n, flags), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    /** {@code sendto(2)} with {@code MSG_NOSIGNAL} added. */
    static long sendto(int fd, MemorySegment buf, long n, int flags, MemorySegment addr, int len) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((long) SENDTO.invokeExact(cs, fd, buf, n, flags | MSG_NOSIGNAL, addr, len), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    /** {@code recvfrom(2)}; the caller sets {@code *lenCell = ADDR_SIZE} before each call. */
    static long recvfrom(int fd, MemorySegment buf, long n, int flags, MemorySegment addr, MemorySegment lenCell) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((long) RECVFROM.invokeExact(cs, fd, buf, n, flags, addr, lenCell), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    /** {@code sendmsg(2)} with {@code MSG_NOSIGNAL} added. */
    static long sendmsg(int fd, MemorySegment msg, int flags) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((long) SENDMSG.invokeExact(cs, fd, msg, flags | MSG_NOSIGNAL), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    static long recvmsg(int fd, MemorySegment msg, int flags) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((long) RECVMSG.invokeExact(cs, fd, msg, flags), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    /** {@code getsockname(2)}; the caller sets {@code *lenCell}. */
    static long getsockname(int fd, MemorySegment addr, MemorySegment lenCell) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((int) GETSOCKNAME.invokeExact(cs, fd, addr, lenCell), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    /** {@code getpeername(2)}; the caller sets {@code *lenCell}. */
    static long getpeername(int fd, MemorySegment addr, MemorySegment lenCell) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((int) GETPEERNAME.invokeExact(cs, fd, addr, lenCell), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    /** {@code getsockopt(2)}; the caller sets {@code *lenCell} to at most the size of {@code val}. */
    static long getsockopt(int fd, int level, int option, MemorySegment val, MemorySegment lenCell) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((int) GETSOCKOPT.invokeExact(cs, fd, level, option, val, lenCell), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    /** {@code setsockopt(2)}; {@code val} may be NULL (the {@code None} form). */
    static long setsockopt(int fd, int level, int option, MemorySegment val, int len) {
        MemorySegment cs = PosixNative.tl().cs;
        try { return ret((int) SETSOCKOPT.invokeExact(cs, fd, level, option, val, len), cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    /**
     * An int-valued option ({@code SO_TYPE}, {@code SO_PROTOCOL}, {@code SO_ERROR}) through {@link Tl#opt}: 0 with the
     * value in {@code out[0]}, or {@code -errno} (then {@code out} is untouched).
     */
    static long intOption(int fd, int level, int option, int[] out) {
        Tl t = tl();
        t.len.set(JAVA_INT, 0, 4);
        long r = getsockopt(fd, level, option, t.opt, t.len);
        if (r < 0) return r;
        out[0] = t.opt.get(JAVA_INT, 0);
        return 0;
    }

    // ---- waiting (1.5) --------------------------------------------------------------------------------------------

    /**
     * Waits until {@code fd} reports one of {@code events} (or {@code POLLERR}/{@code POLLHUP}/{@code POLLNVAL}: the call
     * that follows reports the error). {@code poll} in a loop: the timeout is the time left until {@code deadline}
     * ({@link System#nanoTime()} scale, or {@link #NO_DEADLINE}: wait for ever) rounded up to a millisecond, capped at
     * {@link #SLICE_MS} when {@code sliced}; an empty poll runs pending Python handlers when {@code sliced}, then reports
     * a timeout if the deadline has passed; {@code EINTR} runs pending handlers and polls again. Returns 1 when ready, 0
     * on timeout, {@code -errno} when {@code poll} fails, and {@code -EBADF} for {@code fd < 0} before any {@code poll}
     * ({@code poll} ignores negative descriptors and would wait for ever). An exception raised by a handler propagates.
     */
    static int waitFd(int fd, short events, long deadline, boolean sliced) {
        if (fd < 0) return -EBADF;
        Tl t = tl();
        while (true) {
            int ms;
            if (deadline == NO_DEADLINE) ms = -1;
            else {
                long left = deadline - System.nanoTime();
                ms = left <= 0 ? 0 : (int) Math.min(Integer.MAX_VALUE, (left + 999_999) / 1_000_000);
            }
            if (sliced && (ms < 0 || ms > SLICE_MS)) ms = SLICE_MS;
            t.pfd.set(JAVA_INT, 0, fd);                  // written each time: a handler may have used pfd
            t.pfd.set(JAVA_SHORT, 4, events);
            t.pfd.set(JAVA_SHORT, 6, (short) 0);
            int n = PosixSelect.poll(t.pfd, 1, ms);
            if (n > 0) return 1;
            if (n == 0) {
                if (sliced) SignalModule.dispatchPending();
                if (deadline != NO_DEADLINE && System.nanoTime() - deadline >= 0) return 0;
            } else if (n == -EINTR) SignalModule.dispatchPending();
            else return n;
        }
    }
}
