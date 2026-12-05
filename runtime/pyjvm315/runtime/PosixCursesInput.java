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
import java.lang.ref.Reference;
import java.math.BigInteger;
import java.util.List;
import java.util.Map;
import java.util.concurrent.locks.LockSupport;

/**
 * Input, keys and the mouse of {@code _curses} (N6 curses plan 1.7, 3.1, 3.2; ticket 5): the window methods
 * {@code get_wch}, {@code getch}, {@code getkey}, {@code getstr}, {@code keypad}, {@code nodelay}, {@code notimeout},
 * {@code timeout}, {@code enclose}, and the module functions {@code ungetch}, {@code unget_wch}, {@code halfdelay},
 * {@code flushinp}, {@code typeahead}, {@code has_key}, {@code keyname}, {@code unctrl}, {@code getmouse},
 * {@code ungetmouse}, {@code mousemask}, {@code mouseinterval}, each a port of the C function of each tag.
 *
 * <p>Blocking reads ({@code getch}, {@code getkey}, {@code get_wch}) run the slice loop of plan 1.7 ({@link #sliced}):
 * the global lock is released between slices of at most 50 ms, so other threads can draw and Python signal handlers run
 * on the main thread; end of file on descriptor 0 ends the loop at once. {@code getstr} is one {@code wgetnstr} call
 * under the lock (plan 1.7, Q1).
 */
final class PosixCursesInput {
    private PosixCursesInput() {}

    private static final int ERR = -1;
    /** {@code KEY_CODE_YES}: {@code wget_wch} read a function key. */
    private static final int KEY_CODE_YES = 256;
    /** The longest slice of a blocking read, in ms (plan 1.7). */
    private static final int SLICE_MS = 50;
    /** {@code POLLIN} of {@code <poll.h>}. */
    private static final short POLLIN = 1;
    /** {@code sizeof(MEVENT)}: {@code {short id; int x, y, z; mmask_t bstate}} (ABI 6, LP64, 32-bit {@code mmask_t}). */
    private static final long MEVENT_SIZE = 20;
    private static final long MEVENT_X = 4, MEVENT_Y = 8, MEVENT_Z = 12, MEVENT_BSTATE = 16;

    /** The C functions of this file (all in ncursesw 6.1+); resolved when the first input method runs. */
    private static final class H {
        private static MethodHandle f(String name, FunctionDescriptor d) { return PosixCursesNative.fn(name, d); }

        private static final FunctionDescriptor I_W = FunctionDescriptor.of(JAVA_INT, ADDRESS);
        private static final FunctionDescriptor I_I = FunctionDescriptor.of(JAVA_INT, JAVA_INT);
        private static final FunctionDescriptor I_WB = FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_BYTE);

        static final MethodHandle WGETCH = f("wgetch", I_W);
        static final MethodHandle WGET_WCH = f("wget_wch", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS));
        static final MethodHandle WGETNSTR = f("wgetnstr", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT));
        static final MethodHandle MVWGETNSTR = f("mvwgetnstr", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS, JAVA_INT));
        static final MethodHandle WGETDELAY = f("wgetdelay", I_W);
        static final MethodHandle WTIMEOUT = f("wtimeout", FunctionDescriptor.ofVoid(ADDRESS, JAVA_INT));
        static final MethodHandle WMOVE = f("wmove", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT));
        static final MethodHandle KEYPAD = f("keypad", I_WB);
        static final MethodHandle NODELAY = f("nodelay", I_WB);
        static final MethodHandle NOTIMEOUT = f("notimeout", I_WB);
        static final MethodHandle WENCLOSE = f("wenclose", FunctionDescriptor.of(JAVA_BYTE, ADDRESS, JAVA_INT, JAVA_INT));
        static final MethodHandle KEYNAME = f("keyname", FunctionDescriptor.of(ADDRESS, JAVA_INT));
        static final MethodHandle UNGETCH = f("ungetch", I_I);
        static final MethodHandle UNGET_WCH = f("unget_wch", I_I);
        static final MethodHandle HALFDELAY = f("halfdelay", I_I);
        static final MethodHandle FLUSHINP = f("flushinp", FunctionDescriptor.of(JAVA_INT));
        static final MethodHandle TYPEAHEAD = f("typeahead", I_I);
        static final MethodHandle HAS_KEY = f("has_key", I_I);
        static final MethodHandle UNCTRL = f("unctrl", FunctionDescriptor.of(ADDRESS, JAVA_INT));
        static final MethodHandle GETMOUSE = f("getmouse", FunctionDescriptor.of(JAVA_INT, ADDRESS));
        static final MethodHandle UNGETMOUSE = f("ungetmouse", FunctionDescriptor.of(JAVA_INT, ADDRESS));
        static final MethodHandle MOUSEMASK = f("mousemask", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS));
        static final MethodHandle MOUSEINTERVAL = f("mouseinterval", I_I);
    }

    /** libc functions (no errno). */
    private static final class Libc {
        /** {@code int poll(struct pollfd *fds, nfds_t nfds, int timeout)}; {@code struct pollfd} is {@code {int fd; short events, revents}}. */
        static final MethodHandle POLL = PosixNative.fnNoCapture("poll", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_LONG, JAVA_INT));
    }

    /** Adds this ticket's methods to {@code window} and functions to {@code module}. */
    static void install(PyModule module, PyClass window) {
        for (String m : new String[]{"get_wch", "getch", "getkey", "getstr", "keypad", "nodelay", "notimeout", "timeout", "enclose"}) {
            NativeTypes.methodVarKw(window, PosixCursesInput.class, m, m, "self", "args", "kwargs", new PyDict());
            PosixCursesDocs.method(window, "window", m);
        }
        function(module, "ungetch", PosixCursesInput::ungetch);
        function(module, "unget_wch", PosixCursesInput::ungetWch);
        function(module, "halfdelay", PosixCursesInput::halfdelay);
        function(module, "flushinp", PosixCursesInput::flushinp);
        function(module, "typeahead", PosixCursesInput::typeahead);
        function(module, "has_key", PosixCursesInput::hasKey);
        function(module, "keyname", PosixCursesInput::keyname);
        function(module, "unctrl", PosixCursesInput::unctrl);
        function(module, "getmouse", PosixCursesInput::getmouse);
        function(module, "ungetmouse", PosixCursesInput::ungetmouse);
        function(module, "mousemask", PosixCursesInput::mousemask);
        function(module, "mouseinterval", PosixCursesInput::mouseinterval);
    }

    private static void function(PyModule m, String name, NativeFunction.Body body) {
        NativeFunction nf = new NativeFunction(name, body);
        nf.attrs.put("__module__", "_curses");
        nf.attrs.put("__self__", m);
        m.attrs.put(name, nf);
    }

    // ---- helpers ---------------------------------------------------------------------------------------------------

    private static int i(Object v) { return (int) (long) (Long) v; }

    private static void lock() { PosixCursesNative.LOCK.lock(); }

    private static void unlock(Object self) {
        PosixCursesNative.LOCK.unlock();
        Reference.reachabilityFence(self);
    }

    /** A METH_NOARGS module function: {@code _curses.name() takes no keyword arguments} / {@code takes no arguments (N given)}. */
    private static void noArgs(String name, List<Object> args, Map<Object, Object> kwargs) {
        PosixCursesArgs.noKwargs("_curses." + name, kwargs);
        if (!args.isEmpty()) throw new PyException("TypeError", "_curses." + name + "() takes no arguments (" + args.size() + " given)");
    }

    /** The clinic group {@code [y, x]} of {@code getch}, {@code getkey}, {@code get_wch}: null, or {@code {y, x}}. */
    private static int[] optionalYx(Object args, String name) {
        PosixCursesArgs.Group g = PosixCursesArgs.group(PosixCursesWindow.items(args), "_curses.window." + name + " requires 0 to 2 arguments",
            ":" + name, "ii:" + name);
        return g.form() == 0 ? null : new int[]{i(g.values()[0]), i(g.values()[1])};
    }

    /** {@code PyErr_CheckSignals()} after an input {@code ERR}: the Python handlers of pending signals (main thread only). */
    private static void checkSignals() {
        if (SignalModule.active && SignalModule.isMain()) SignalModule.dispatchPending();
    }

    /**
     * {@code getkey} / {@code get_wch} read nothing: pending signals first, then {@code _curses.error}: 3.15
     * {@code cFunc() (called by pyFunc()): no input}, 3.13 / 3.14 {@code no input}.
     */
    private static PyException noInput(String cFunc, String pyFunc) {
        checkSignals();
        return PosixCursesModule.error(LangVersion.atLeast(3, 15) ? cFunc + "() (called by " + pyFunc + "()): no input" : "no input");
    }

    // ---- the slice loop (plan 1.7) ---------------------------------------------------------------------------------

    /**
     * One blocking read of {@code getch} / {@code getkey} ({@code wgetch}) or {@code get_wch} ({@code wget_wch} into
     * {@code wch}), with the optional move first ({@code mvwgetch}: a failed move is {@code ERR} without a read). Under the
     * lock: {@code d = wgetdelay(win)}; {@code d == 0} (nodelay) is one call, else the slice loop ({@link #sliced}).
     *
     * <p>Cooked mode (no {@code cbreak} or {@code raw}) needs nothing else: {@code initscr} leaves the tty non-canonical
     * ({@code ICANON} off, measured with ncurses 6.4), and {@code wgetch} returns each character as it arrives, without
     * line editing (an erase character is returned as 127), in CPython as here; so a slice ending between characters loses
     * nothing.
     */
    private static int read(Object self, PosixCursesWindow.Win w, int[] yx, boolean wide, MemorySegment wch) {
        int d;
        lock();
        try {
            MemorySegment win = w.st.seg();
            if (yx != null && (int) H.WMOVE.invokeExact(win, yx[0], yx[1]) == ERR) return ERR;
            d = (int) H.WGETDELAY.invokeExact(win);
            if (d == 0) return call(win, wide, wch);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        return sliced(self, w, d, wide, wch);
    }

    /**
     * The budget of a wait in ms, or -1 for none: {@code d} when {@code d > 0}, {@code halfdelayTenths * 100} in
     * half-delay mode, the smaller when both.
     */
    private static long budgetMs(int d) {
        long budget = d > 0 ? d : -1;
        int tenths = PosixCursesNative.halfdelayTenths;
        if (tenths > 0) budget = budget < 0 ? tenths * 100L : Math.min(budget, tenths * 100L);
        return budget;
    }

    /** What is left of a budget started at {@code start} (nanoTime), in ns. */
    private static long left(long budget, long start) {
        return budget * 1_000_000L - (System.nanoTime() - start);
    }

    /**
     * The slice loop of plan 1.7:
     * <ol>
     * <li>Each slice takes the lock, sets {@code wtimeout(win, min(50, remaining))}, calls, restores the delay in a
     * {@code finally} and releases the lock. A result other than {@code ERR} returns. Then the main thread runs pending
     * Python signal handlers (an exception propagates; the delay is already restored).</li>
     * <li>A delay changed by another thread during the wait ({@code timeout}, {@code nodelay}): as in CPython, where
     * ncurses read the delay when the read started, the running read keeps its own delay and budget (a blocking read stays
     * blocking, a timed read keeps its deadline: the budget comes from the delay read at the start), and the change
     * applies from the next read: each slice reads {@code wgetdelay} first and restores that value, so a value the other
     * thread set between slices is kept.</li>
     * <li>End of file or error: after an {@code ERR}, {@code poll(0, POLLIN, 0)}; when it reports anything, one more call
     * (timeout 0) gives the result, a second {@code ERR} included.</li>
     * <li>Budget used up: {@code ERR}.</li>
     * </ol>
     * Between slices the lock is handed to waiting threads ({@link #handOver}).
     *
     * <p>Half-delay mode: ncurses ignores the window's delay there ({@code wtimeout} and {@code nodelay} have no effect),
     * so each slice is one whole {@code tenths * 100} ms read, and the lock is held for that long instead of 50 ms; other
     * threads cannot draw meanwhile. A Python signal handler waits as long, as it does in CPython, which blocks in C for
     * the same time.
     */
    private static int sliced(Object self, PosixCursesWindow.Win w, int d, boolean wide, MemorySegment wch) {
        long budget = budgetMs(d), start = System.nanoTime();
        boolean last = false;
        while (true) {
            int ms = SLICE_MS;
            if (last) {
                ms = 0;
            } else if (budget >= 0) {
                long left = left(budget, start);
                if (left <= 0) return ERR;
                ms = (int) Math.min(SLICE_MS, (left + 999_999L) / 1_000_000L);
            }
            int rc = slice(self, w, ms, wide, wch);
            if (rc != ERR || last) return rc;
            checkSignals();
            if (inputPending()) last = true;
            else handOver();
        }
    }

    /**
     * Between slices: when another thread waits for the lock, park in 1 ms steps while the lock is held or waited for
     * (at most 20 ms), so the waiting thread gets it and can make its next calls (a draw is usually several, such as
     * {@code addstr} then {@code refresh}) before the next slice. Without this the non-fair lock goes back to the reader
     * at once, and each call of a drawing thread waits a whole slice.
     */
    private static void handOver() {
        java.util.concurrent.locks.ReentrantLock lock = PosixCursesNative.LOCK;
        if (!lock.hasQueuedThreads()) return;
        long end = System.nanoTime() + 20_000_000L;
        do {
            LockSupport.parkNanos(1_000_000L);
        } while ((lock.isLocked() || lock.hasQueuedThreads()) && System.nanoTime() - end < 0);
    }

    /**
     * One slice, all under the lock: {@code d = wgetdelay(win)} (the value the last slice restored, or another thread's
     * since), {@code wtimeout(win, ms)}, the read, and {@code wtimeout(win, d)} on every path.
     */
    private static int slice(Object self, PosixCursesWindow.Win w, int ms, boolean wide, MemorySegment wch) {
        lock();
        try {
            MemorySegment win = w.st.seg();
            int d = (int) H.WGETDELAY.invokeExact(win);
            H.WTIMEOUT.invokeExact(win, ms);
            try {
                return call(win, wide, wch);
            } finally {
                H.WTIMEOUT.invokeExact(win, d);
            }
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
    }

    private static int call(MemorySegment win, boolean wide, MemorySegment wch) throws Throwable {
        return wide ? (int) H.WGET_WCH.invokeExact(win, wch) : (int) H.WGETCH.invokeExact(win);
    }

    /** The end-of-file rule: {@code poll} on descriptor 0 with no wait reports anything (data, hang-up, an invalid descriptor). */
    private static boolean inputPending() {
        try (Arena a = Arena.ofConfined()) {
            MemorySegment pfd = a.allocate(8, 4);
            pfd.set(JAVA_INT, 0, 0);
            pfd.set(JAVA_SHORT, 4, POLLIN);
            pfd.set(JAVA_SHORT, 6, (short) 0);
            return (int) Libc.POLL.invokeExact(pfd, 1L, 0) > 0;
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        }
    }

    // ---- getch, getkey, get_wch ------------------------------------------------------------------------------------

    /** {@code getch([y, x])}: the key as an int; on {@code ERR} pending signals run, then -1. */
    public static Object getch(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("getch", kwargs);
        PosixCursesWindow.Win w = PosixCursesWindow.win(self);
        int[] yx = optionalYx(args, "getch");
        int rc = read(self, w, yx, false, null);
        if (rc == ERR) {
            checkSignals();
            return -1L;
        }
        return (long) rc;
    }

    /** {@code getkey([y, x])}: a key up to 255 as {@code chr(key)}, a function key as its {@code keyname} ("" for NULL). */
    public static Object getkey(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("getkey", kwargs);
        PosixCursesWindow.Win w = PosixCursesWindow.win(self);
        int[] yx = optionalYx(args, "getkey");
        int rc = read(self, w, yx, false, null);
        if (rc == ERR) throw noInput(yx == null ? "wgetch" : "mvwgetch", "getkey");
        if (rc <= 255) return new String(Character.toChars(rc));
        lock();
        try {
            MemorySegment p = (MemorySegment) H.KEYNAME.invokeExact(rc);
            return p.address() == 0 ? "" : Codecs.decode(PosixCursesNative.cbytes(p), "utf-8", "strict");
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
    }

    /** {@code get_wch([y, x])}: a function key as an int ({@code KEY_CODE_YES}), else the character as a str. */
    public static Object get_wch(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("get_wch", kwargs);
        PosixCursesWindow.Win w = PosixCursesWindow.win(self);
        int[] yx = optionalYx(args, "get_wch");
        int ct, v;
        try (Arena a = Arena.ofConfined()) {
            MemorySegment wch = a.allocate(JAVA_INT);
            ct = read(self, w, yx, true, wch);
            v = wch.get(JAVA_INT, 0);
        }
        if (ct == ERR) throw noInput(yx == null ? "wget_wch" : "mvwget_wch", "get_wch");
        if (ct == KEY_CODE_YES) return Integer.toUnsignedLong(v);
        if (v < 0 || v > 0x10ffff) throw new PyException("ValueError", "chr() arg not in range(0x110000)");
        return new String(Character.toChars(v));
    }

    // ---- getstr ----------------------------------------------------------------------------------------------------

    /**
     * {@code getstr([[y, x,] n])}: one {@code wgetnstr} / {@code mvwgetnstr} call under the lock (not sliced, plan 1.7);
     * {@code n} at most 2047 (3.13: 1023), the buffer {@code n + 1} bytes; the bytes up to the NUL, {@code b''} on
     * {@code ERR}. 3.14+ parse with the shared helper, whose arity text names {@code instr} (as in C).
     */
    public static Object getstr(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("getstr", kwargs);
        PosixCursesWindow.Win w = PosixCursesWindow.win(self);
        boolean v14 = LangVersion.atLeast(3, 14);
        PosixCursesWindow.XyN p = v14 ? PosixCursesWindow.parseXyN(PosixCursesWindow.items(args), "_curses.window.instr")
                                      : parseGetstr313(PosixCursesWindow.items(args));
        int max = v14 ? 2047 : 1023;
        int n = p.n() == null ? max : (int) Math.min(p.n(), max);
        byte[] out;
        lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment win = w.st.seg();
            MemorySegment buf = a.allocate(n + 1L);
            int rc = p.xy() ? (int) H.MVWGETNSTR.invokeExact(win, p.y(), p.x(), buf, n) : (int) H.WGETNSTR.invokeExact(win, buf, n);
            out = rc == ERR ? new byte[0] : PosixCursesNative.cbytes(buf);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        return new PyBytes(out);
    }

    /** 3.13 {@code PyCursesWindow_GetStr}: {@code "i;n"}, {@code "ii;y,x"}, {@code "iii;y,x,n"}; n must be nonnegative. */
    private static PosixCursesWindow.XyN parseGetstr313(List<Object> args) {
        Object[] v;
        switch (args.size()) {
            case 0: return new PosixCursesWindow.XyN(false, 0, 0, null);
            case 1: v = PosixCursesArgs.parseTuple(args, "i;n"); return new PosixCursesWindow.XyN(false, 0, 0, nonNegative(v[0]));
            case 2: v = PosixCursesArgs.parseTuple(args, "ii;y,x"); return new PosixCursesWindow.XyN(true, i(v[0]), i(v[1]), null);
            case 3: v = PosixCursesArgs.parseTuple(args, "iii;y,x,n"); return new PosixCursesWindow.XyN(true, i(v[0]), i(v[1]), nonNegative(v[2]));
            default: throw new PyException("TypeError", "getstr requires 0 to 3 arguments");
        }
    }

    private static long nonNegative(Object v) {
        long n = (Long) v;
        if (n < 0) throw new PyException("ValueError", "'n' must be nonnegative");
        return n;
    }

    // ---- keypad, nodelay, notimeout, timeout, enclose --------------------------------------------------------------

    public static Object keypad(Object self, Object args, Object kwargs) { return flag(self, args, kwargs, "keypad", H.KEYPAD); }

    public static Object nodelay(Object self, Object args, Object kwargs) { return flag(self, args, kwargs, "nodelay", H.NODELAY); }

    public static Object notimeout(Object self, Object args, Object kwargs) { return flag(self, args, kwargs, "notimeout", H.NOTIMEOUT); }

    /** {@code Window_OneArgNoReturnFunction(X, int, "i;True(1) or False(0)")}: the int cast to {@code bool}; {@code X() returned ERR}. */
    private static Object flag(Object self, Object args, Object kwargs, String name, MethodHandle fn) {
        PosixCursesWindow.noKw(name, kwargs);
        PosixCursesWindow.Win w = PosixCursesWindow.win(self);
        int v = i(PosixCursesArgs.parseTuple(PosixCursesWindow.items(args), "i;True(1) or False(0)")[0]);
        int rc;
        lock();
        try {
            rc = (int) fn.invokeExact(w.st.seg(), (byte) v);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        if (rc == ERR) throw PosixCursesModule.raiseErr(name, null);
        return null;
    }

    /** {@code timeout(delay)}: {@code Window_OneArgNoReturnVoidFunction(wtimeout, int, "i;delay")}. */
    public static Object timeout(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("timeout", kwargs);
        PosixCursesWindow.Win w = PosixCursesWindow.win(self);
        int v = i(PosixCursesArgs.parseTuple(PosixCursesWindow.items(args), "i;delay")[0]);
        lock();
        try {
            H.WTIMEOUT.invokeExact(w.st.seg(), v);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        return null;
    }

    /** {@code enclose(y, x)}: clinic positional {@code int, int}; {@code bool(wenclose(win, y, x))}. */
    public static Object enclose(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("enclose", kwargs);
        PosixCursesWindow.Win w = PosixCursesWindow.win(self);
        List<Object> a = PosixCursesWindow.items(args);
        if (a.size() != 2) throw new PyException("TypeError", "enclose expected 2 arguments, got " + a.size());
        int y = PosixCursesArgs.asInt(a.get(0)), x = PosixCursesArgs.asInt(a.get(1));
        lock();
        try {
            return (byte) H.WENCLOSE.invokeExact(w.st.seg(), y, x) != 0;
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
    }

    // ---- module functions ------------------------------------------------------------------------------------------

    /** A library call {@code int f(int)} under the lock. */
    private static int intCall(MethodHandle fn, int arg) {
        PosixCursesNative.LOCK.lock();
        try {
            return (int) fn.invokeExact(arg);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    /** A library call {@code char *f(int)} under the lock: the bytes, or null for NULL. */
    private static byte[] strCall(MethodHandle fn, int arg) {
        PosixCursesNative.LOCK.lock();
        try {
            MemorySegment p = (MemorySegment) fn.invokeExact(arg);
            return p.address() == 0 ? null : PosixCursesNative.cbytes(p);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    /** {@code ungetch(ch)}: the initscr check, then {@code PyCurses_ConvertToChtype} with the screen's encoding. */
    private static Object ungetch(List<Object> args, Map<Object, Object> kwargs) {
        Object ch = PosixCursesArgs.one("_curses.ungetch", args, kwargs);
        PosixCursesModule.requireInitscr();
        int c = PosixCursesArgs.chtype(PosixCursesScreen.screenEncoding(), ch);
        if (intCall(H.UNGETCH, c) == ERR) throw PosixCursesModule.raiseErr("ungetch", null);
        return null;
    }

    /** {@code unget_wch(ch)}: the initscr check, then {@code PyCurses_ConvertToWchar_t} (a 32-bit signed {@code wchar_t}). */
    private static Object ungetWch(List<Object> args, Map<Object, Object> kwargs) {
        Object ch = PosixCursesArgs.one("_curses.unget_wch", args, kwargs);
        PosixCursesModule.requireInitscr();
        String expect = LangVersion.atLeast(3, 14) ? "expect int or str of length 1, " : "expect str of length 1 or int, ";
        int wch;
        if (NativeSubclass.unwrap(ch) instanceof String s) {
            int len = s.codePointCount(0, s.length());
            if (len != 1) throw new PyException("TypeError", expect + "got a str of length " + len);
            wch = s.codePointAt(0);
        } else if (ch instanceof Long || ch instanceof BigInteger) {
            BigInteger v = ch instanceof Long l ? BigInteger.valueOf(l) : (BigInteger) ch;
            if (v.bitLength() > 63) throw new PyException("OverflowError", "int doesn't fit in long");
            long value = v.longValue();
            if (value != (int) value) throw new PyException("OverflowError", "character doesn't fit in wchar_t");
            wch = (int) value;
        } else {
            throw new PyException("TypeError", expect + "got " + PyRuntime.typeName(ch));
        }
        if (intCall(H.UNGET_WCH, wch) == ERR) throw PosixCursesModule.raiseErr("unget_wch", null);
        return null;
    }

    /** {@code halfdelay(tenths)}: clinic {@code unsigned char}; on success half-delay mode is recorded for the slice loop. */
    private static Object halfdelay(List<Object> args, Map<Object, Object> kwargs) {
        long v = PosixCursesArgs.cLong(PosixCursesArgs.one("_curses.halfdelay", args, kwargs));
        if (v < 0) throw new PyException("OverflowError", "unsigned byte integer is less than minimum");
        if (v > 255) throw new PyException("OverflowError", "unsigned byte integer is greater than maximum");
        PosixCursesModule.requireInitscr();
        int rc;
        PosixCursesNative.LOCK.lock();
        try {
            rc = (int) H.HALFDELAY.invokeExact((int) v);
            if (rc != ERR) PosixCursesNative.halfdelayTenths = (int) v;
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (rc == ERR) throw PosixCursesModule.raiseErr("halfdelay", null);
        return null;
    }

    /** {@code flushinp()}: METH_NOARGS, the initscr check, the call (its result is ignored, as in C). */
    private static Object flushinp(List<Object> args, Map<Object, Object> kwargs) {
        noArgs("flushinp", args, kwargs);
        PosixCursesModule.requireInitscr();
        PosixCursesNative.LOCK.lock();
        try {
            int ignored = (int) H.FLUSHINP.invokeExact();
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        return null;
    }

    /** {@code typeahead(fd)}: clinic {@code int}; {@code typeahead() returned ERR}. */
    private static Object typeahead(List<Object> args, Map<Object, Object> kwargs) {
        int fd = PosixCursesArgs.asInt(PosixCursesArgs.one("_curses.typeahead", args, kwargs));
        PosixCursesModule.requireInitscr();
        if (intCall(H.TYPEAHEAD, fd) == ERR) throw PosixCursesModule.raiseErr("typeahead", null);
        return null;
    }

    /** {@code has_key(key)}: clinic {@code int}; {@code bool(has_key(key))}. */
    private static Object hasKey(List<Object> args, Map<Object, Object> kwargs) {
        int key = PosixCursesArgs.asInt(PosixCursesArgs.one("_curses.has_key", args, kwargs));
        PosixCursesModule.requireInitscr();
        return intCall(H.HAS_KEY, key) != 0;
    }

    /** {@code keyname(key)}: clinic {@code int}; a negative key is {@code ValueError: invalid key number}; NULL gives {@code b''}. */
    private static Object keyname(List<Object> args, Map<Object, Object> kwargs) {
        int key = PosixCursesArgs.asInt(PosixCursesArgs.one("_curses.keyname", args, kwargs));
        PosixCursesModule.requireInitscr();
        if (key < 0) throw new PyException("ValueError", "invalid key number");
        byte[] b = strCall(H.KEYNAME, key);
        return new PyBytes(b == null ? new byte[0] : b);
    }

    /** {@code unctrl(ch)}: the initscr check, {@code PyCurses_ConvertToChtype}, the printable form as bytes. */
    private static Object unctrl(List<Object> args, Map<Object, Object> kwargs) {
        Object ch = PosixCursesArgs.one("_curses.unctrl", args, kwargs);
        PosixCursesModule.requireInitscr();
        int c = PosixCursesArgs.chtype(PosixCursesScreen.screenEncoding(), ch);
        byte[] b = strCall(H.UNCTRL, c);
        if (b == null) throw PosixCursesModule.nullErr("unctrl", null);
        return new PyBytes(b);
    }

    /** {@code getmouse()}: {@code (id, x, y, z, bstate)} from the 20-byte {@code MEVENT}; {@code getmouse() returned ERR}. */
    private static Object getmouse(List<Object> args, Map<Object, Object> kwargs) {
        noArgs("getmouse", args, kwargs);
        PosixCursesModule.requireInitscr();
        int rc;
        short id;
        int x, y, z, bstate;
        PosixCursesNative.LOCK.lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment ev = a.allocate(MEVENT_SIZE, 4);
            rc = (int) H.GETMOUSE.invokeExact(ev);
            id = ev.get(JAVA_SHORT, 0);
            x = ev.get(JAVA_INT, MEVENT_X);
            y = ev.get(JAVA_INT, MEVENT_Y);
            z = ev.get(JAVA_INT, MEVENT_Z);
            bstate = ev.get(JAVA_INT, MEVENT_BSTATE);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (rc == ERR) throw PosixCursesModule.raiseErr("getmouse", null);
        return NativeTypes.tuple((long) id, (long) x, (long) y, (long) z, Integer.toUnsignedLong(bstate));
    }

    private static final BigInteger ULONG_MAX = BigInteger.ONE.shiftLeft(64).subtract(BigInteger.ONE);
    private static final BigInteger LONG_MIN = BigInteger.valueOf(Long.MIN_VALUE);

    /**
     * The clinic {@code unsigned_long(bitwise=True)} converter cast to the 32-bit {@code mmask_t}: 3.13 an int (bool and
     * subclasses included), 3.14+ any index; else {@code fname() arg must be int, not T} (None is named {@code None} on
     * every lane, measured).
     * 3.15 warns {@code integer value out of range} for a value that does not fit 64 bits.
     */
    private static int mmask(Object o, String fname, String arg) {
        boolean ok = LangVersion.atLeast(3, 14) ? PosixArgs.isIndex(o) : isPyLong(o);
        if (!ok) {
            throw new PyException("TypeError", fname + "() " + arg + " must be int, not "
                + (o == null ? "None" : PyRuntime.typeName(o)));
        }
        BigInteger v = BuiltinsExtra.rangeIndex(o);
        if (LangVersion.atLeast(3, 15) && (v.compareTo(ULONG_MAX) > 0 || v.compareTo(LONG_MIN) < 0)) PosixArgs.warnOutOfRange();
        return v.intValue();
    }

    /** {@code PyLong_Check}: an int, a bool or an int subclass. */
    private static boolean isPyLong(Object o) {
        Object u = NativeSubclass.unwrap(o);
        return u instanceof Long || u instanceof BigInteger || u instanceof Boolean;
    }

    /** {@code ungetmouse(id, x, y, z, bstate)}: {@code short}, three {@code int}s and the mask into an {@code MEVENT}. */
    private static Object ungetmouse(List<Object> args, Map<Object, Object> kwargs) {
        PosixCursesArgs.noKwargs("_curses.ungetmouse", kwargs);
        if (args.size() != 5) throw new PyException("TypeError", "ungetmouse expected 5 arguments, got " + args.size());
        short id = PosixCursesArgs.cShort(args.get(0));
        int x = PosixCursesArgs.asInt(args.get(1)), y = PosixCursesArgs.asInt(args.get(2)), z = PosixCursesArgs.asInt(args.get(3));
        int bstate = mmask(args.get(4), "ungetmouse", "argument 5");
        PosixCursesModule.requireInitscr();
        int rc;
        PosixCursesNative.LOCK.lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment ev = a.allocate(MEVENT_SIZE, 4);
            ev.set(JAVA_SHORT, 0, id);
            ev.set(JAVA_INT, MEVENT_X, x);
            ev.set(JAVA_INT, MEVENT_Y, y);
            ev.set(JAVA_INT, MEVENT_Z, z);
            ev.set(JAVA_INT, MEVENT_BSTATE, bstate);
            rc = (int) H.UNGETMOUSE.invokeExact(ev);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (rc == ERR) throw PosixCursesModule.raiseErr("ungetmouse", null);
        return null;
    }

    /** {@code mousemask(newmask)}: {@code (availmask, oldmask)}, both unsigned. */
    private static Object mousemask(List<Object> args, Map<Object, Object> kwargs) {
        int mask = mmask(PosixCursesArgs.one("_curses.mousemask", args, kwargs), "mousemask", "argument");
        PosixCursesModule.requireInitscr();
        int avail, old;
        PosixCursesNative.LOCK.lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment oldmask = a.allocate(JAVA_INT);
            avail = (int) H.MOUSEMASK.invokeExact(mask, oldmask);
            old = oldmask.get(JAVA_INT, 0);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        return NativeTypes.tuple(Integer.toUnsignedLong(avail), Integer.toUnsignedLong(old));
    }

    /** {@code mouseinterval(interval)}: 3.15 returns the previous interval, 3.13 / 3.14 None; {@code mouseinterval() returned ERR}. */
    private static Object mouseinterval(List<Object> args, Map<Object, Object> kwargs) {
        int interval = PosixCursesArgs.asInt(PosixCursesArgs.one("_curses.mouseinterval", args, kwargs));
        PosixCursesModule.requireInitscr();
        int rc = intCall(H.MOUSEINTERVAL, interval);
        if (rc == ERR) throw PosixCursesModule.raiseErr("mouseinterval", null);
        return LangVersion.atLeast(3, 15) ? (Object) (long) rc : null;
    }
}
