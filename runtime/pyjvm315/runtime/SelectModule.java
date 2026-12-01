// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.NativeTypes.*;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * The {@code select} module. On POSIX ({@link IoFd#KERNEL}) {@link #create} returns {@link PosixSelectModule}:
 * {@code select()}, {@code poll()} and {@code epoll} over real kernel descriptors (pipes, files, ttys), with the wait
 * sliced so signal handlers run. On Windows only {@code select()} exists, over real Winsock sockets
 * ({@link WindowsSockets#select}); anything that is not a socket fails with the system's error, as in CPython. The
 * argument helpers ({@link #fdOf}, {@link #seq}, {@link #timeoutType}) are shared by both.
 */
final class SelectModule {
    private SelectModule() {}

    private static final String ME = SelectModule.class.getName();
    /** Windows: whether WSAStartup has run, which in CPython means {@code _socket} was imported. */
    static volatile boolean wsaStarted;

    static synchronized PyModule create() {
        if (IoFd.KERNEL) return PosixSelectModule.create();
        PyModule m = new PyModule("select", ME);
        // CPython on Windows: only select() (sockets only) and its error alias; no poll, epoll, PIPE_BUF or POLL* constants
        m.attrs.put("error", PyRuntime.builtinType("OSError"));
        fn(m, "select", (a, k) -> select(a, k));
        return m;
    }

    static long fdOf(Object o) {
        long fd;
        if (o instanceof Long || o instanceof java.math.BigInteger || o instanceof Boolean) fd = IoUtil.asLong(o);
        else {
            Object r;
            try { r = PyRuntime.callMethod(o, "fileno", new Object[0]); }
            catch (PyException e) {
                if (e.typeName.equals("AttributeError")) throw new PyException("TypeError", "argument must be an int, or have a fileno() method.");
                throw e;
            }
            if (!(r instanceof Long || r instanceof java.math.BigInteger)) throw new PyException("TypeError", "fileno() returned a non-integer");
            fd = IoUtil.asLong(r);
        }
        if (fd < 0) throw new PyException("ValueError", "file descriptor cannot be a negative integer (" + fd + ")");
        return fd;
    }

    // ---------------------------------------------------------------- select()

    static List<Object> seq(Object o) {
        try {
            List<Object> out = new ArrayList<>();
            for (Object x : PyRuntime.iterable(o)) out.add(x);
            return out;
        } catch (PyException e) { throw new PyException("TypeError", "arguments 1-3 must be sequences"); }
    }

    private static Object select(List<Object> args, Map<Object, Object> kw) {
        if (!kw.isEmpty()) throw new PyException("TypeError", "select() takes no keyword arguments");
        if (args.size() < 3) throw new PyException("TypeError", "select expected at least 3 arguments, got " + args.size());
        if (args.size() > 4) throw new PyException("TypeError", "select expected at most 4 arguments, got " + args.size());
        List<Object> rl = seq(args.get(0)), wl = seq(args.get(1)), xl = seq(args.get(2));
        double timeout = -1;
        Object t = args.size() == 4 ? args.get(3) : null;
        if (t != null) {
            if (!(t instanceof Double || t instanceof Long || t instanceof java.math.BigInteger || t instanceof Boolean)) throw timeoutType(t, "a float or None");
            timeout = t instanceof Double d ? d : IoUtil.asLong(t);
            if (timeout < 0) throw new PyException("ValueError", "timeout must be non-negative");
        }
        // Winsock select() takes sockets only; anything else (and three empty sets) is the system's error, as in CPython
        long[][] fds = new long[3][];
        List<List<Object>> lists = List.of(rl, wl, xl);
        for (int i = 0; i < 3; i++) {
            fds[i] = new long[lists.get(i).size()];
            for (int j = 0; j < fds[i].length; j++) fds[i][j] = fdOf(lists.get(i).get(j));
        }
        if (rl.size() > WindowsSockets.FD_SETSIZE || wl.size() > WindowsSockets.FD_SETSIZE || xl.size() > WindowsSockets.FD_SETSIZE)
            throw new PyException("ValueError", "too many file descriptors in select()");
        if (!wsaStarted) throw WindowsNative.winError(10093, null);
        return selectSockets(lists, fds, timeout);
    }

    /**
     * Windows: Winsock select(). A long wait runs in slices so that Python signal handlers get their turn (a Winsock
     * select cannot be interrupted); {@code timeout} is in seconds, negative for none.
     */
    private static Object selectSockets(List<List<Object>> lists, long[][] fds, double timeout) {
        long end = timeout < 0 ? Long.MAX_VALUE : System.nanoTime() + (long) (timeout * 1e9);
        int[] err = new int[1];
        while (true) {
            long micros = 50_000;
            if (end != Long.MAX_VALUE) micros = Math.max(0, Math.min(micros, (end - System.nanoTime()) / 1000));
            long[][] ready = WindowsSockets.select(fds[0], fds[1], fds[2], micros, err);
            if (ready == null) throw WindowsNative.winError(err[0], null);
            boolean any = ready[0].length + ready[1].length + ready[2].length > 0;
            if (any || (end != Long.MAX_VALUE && System.nanoTime() >= end)) {
                List<Object> out0 = new ArrayList<>(), out1 = new ArrayList<>(), out2 = new ArrayList<>();
                List<List<Object>> outs = List.of(out0, out1, out2);
                for (int i = 0; i < 3; i++) {
                    java.util.Set<Long> hit = new java.util.HashSet<>();
                    for (long s : ready[i]) hit.add(s);
                    for (int j = 0; j < fds[i].length; j++) if (hit.contains(fds[i][j])) outs.get(i).add(lists.get(i).get(j));
                }
                return tuple(out0, out1, out2);
            }
            if (SignalModule.active) SignalModule.dispatchPending();
        }
    }

    /** 3.15 names the offending type and says "real number". */
    static PyException timeoutType(Object got, String old) {
        if (LangVersion.atLeast(3, 15)) return new PyException("TypeError", "timeout must be a real number or None, not " + PyRuntime.typeName(got));
        return new PyException("TypeError", "timeout must be " + old);
    }
}
