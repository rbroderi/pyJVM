// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_SHORT;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;

/**
 * The screen functions of {@code _curses} (N6 curses plan 1.4, 1.6, 1.8; ticket 3): {@code initscr} with its
 * {@code setupterm} pre-check, the publication of {@code LINES}, {@code COLS} and the 43 {@code ACS_*} values, the
 * {@code cchar_t} self-check and the shutdown step; {@code endwin}, {@code isendwin}, {@code doupdate},
 * {@code newwin}, {@code newpad} and {@code update_lines_cols}.
 *
 * <p>The shutdown step is registered with {@link AtexitModule#atShutdownLate} at the first successful {@code initscr}:
 * after the {@code atexit} callbacks, when the screen is not ended, it calls {@code endwin} (after waiting at most 500 ms
 * for the lock, and also when the lock was not obtained), so that {@code sys.exit}, an uncaught exception and
 * {@code SIGTERM}, {@code SIGINT} and {@code SIGHUP} leave the terminal in its saved mode. A lock it obtained is kept
 * until the halt, so no other thread can draw after the {@code endwin}. It never throws.
 */
final class PosixCursesScreen {
    private PosixCursesScreen() {}

    private static final int ERR = -1;
    /** {@code A_BOLD}, the attribute of the {@code cchar_t} self-check. */
    private static final int A_BOLD = 1 << 21;

    /** The encoding of the last window {@code initscr} returned ({@code curses_screen_encoding}); null before. */
    private static volatile String screenEncoding;
    private static PyModule module;
    private static boolean shutdownRegistered;

    private static final class H {
        private static MethodHandle f(String name, FunctionDescriptor d) { return PosixCursesNative.fn(name, d); }

        static final MethodHandle INITSCR = f("initscr", FunctionDescriptor.of(ADDRESS));
        static final MethodHandle ENDWIN = f("endwin", FunctionDescriptor.of(JAVA_INT));
        static final MethodHandle ISENDWIN = f("isendwin", FunctionDescriptor.of(JAVA_BYTE));
        static final MethodHandle DOUPDATE = f("doupdate", FunctionDescriptor.of(JAVA_INT));
        static final MethodHandle NEWWIN = f("newwin", FunctionDescriptor.of(ADDRESS, JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT));
        static final MethodHandle NEWPAD = f("newpad", FunctionDescriptor.of(ADDRESS, JAVA_INT, JAVA_INT));
        static final MethodHandle WREFRESH = f("wrefresh", FunctionDescriptor.of(JAVA_INT, ADDRESS));
        static final MethodHandle SETUPTERM = f("setupterm", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, ADDRESS));
        static final MethodHandle SETCCHAR = f("setcchar", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT, JAVA_SHORT, ADDRESS));
    }

    private static final class Libc {
        static final MethodHandle GETENV = PosixNative.fnNoCapture("getenv", FunctionDescriptor.of(ADDRESS, ADDRESS));
        static final MethodHandle ISATTY = PosixNative.fnNoCapture("isatty", FunctionDescriptor.of(JAVA_INT, JAVA_INT));
    }

    /** Registers the screen functions in {@code m} (the window type is {@code window}). */
    static void install(PyModule m, PyClass window) {
        module = m;
        NativeFunction init = function(m, "initscr", PosixCursesScreen::initscr);
        init.attrs.put("__doc__", LangVersion.atLeast(3, 15)
            ? "Initialize the library.\n\nReturn a window object which represents the whole screen."
            : "Initialize the library.\n\nReturn a WindowObject which represents the whole screen.");
        function(m, "endwin", PosixCursesScreen::endwin);
        function(m, "isendwin", PosixCursesScreen::isendwin);
        function(m, "doupdate", PosixCursesScreen::doupdate);
        function(m, "newwin", PosixCursesScreen::newwin);
        function(m, "newpad", PosixCursesScreen::newpad);
        function(m, "update_lines_cols", PosixCursesScreen::updateLinesCols);
    }

    private static NativeFunction function(PyModule m, String name, NativeFunction.Body body) {
        NativeFunction nf = new NativeFunction(name, body);
        nf.attrs.put("__module__", "_curses");
        nf.attrs.put("__self__", m);
        m.attrs.put(name, nf);
        return nf;
    }

    /** The encoding {@code initscr} last recorded, for the module functions that convert characters (null before it). */
    static String screenEncoding() { return screenEncoding; }

    /** A METH_NOARGS module function: {@code _curses.name() takes no keyword arguments} / {@code takes no arguments (N given)}. */
    private static void noArgs(String name, List<Object> args, Map<Object, Object> kwargs) {
        PosixCursesArgs.noKwargs("_curses." + name, kwargs);
        if (!args.isEmpty()) throw new PyException("TypeError", "_curses." + name + "() takes no arguments (" + args.size() + " given)");
    }

    private static int i(Object v) { return (int) (long) (Long) v; }

    // ---- initscr ---------------------------------------------------------------------------------------------------

    private static Object initscr(List<Object> args, Map<Object, Object> kwargs) {
        noArgs("initscr", args, kwargs);
        if (PosixCursesNative.initscrCalled) return initscrAgain();
        precheck();
        long win;
        PosixCursesNative.LOCK.lock();
        try {
            win = ((MemorySegment) H.INITSCR.invokeExact()).address();
            if (win != 0) {
                PosixCursesNative.initscrCalled = true;
                PosixCursesNative.setuptermCalled = true;
            }
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (win == 0) throw PosixCursesModule.nullErr("initscr", null, null);
        registerShutdown();
        publish();
        checkCchar();
        return stdscrObject();
    }

    /** A second {@code initscr}: {@code wrefresh(stdscr)} (3.15 checks it) and a new object for the same window. */
    private static Object initscrAgain() {
        int rc;
        PosixCursesNative.LOCK.lock();
        try {
            rc = (int) H.WREFRESH.invokeExact(stdscr());
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (rc == ERR && LangVersion.atLeast(3, 15)) throw PosixCursesModule.nullErr("wrefresh", "initscr");
        return stdscrObject();
    }

    private static MemorySegment stdscr() { return PosixCursesNative.data("stdscr", ADDRESS.byteSize()).get(ADDRESS, 0); }

    private static Object stdscrObject() {
        String encoding = PosixCursesWindow.defaultEncoding();
        PosixCursesWindow.WinState st = new PosixCursesWindow.WinState(stdscr().address(), true, null);
        Object w = PosixCursesWindow.wrap(st, null, encoding);
        screenEncoding = encoding;
        return w;
    }

    /**
     * Plan 1.6: ncurses' {@code initscr} exits the process when the terminal cannot be set up, so the terminal is checked
     * first with {@code setupterm(getenv("TERM") or "unknown", 1, &err)}, as {@code curses.initscr()} of the stdlib does;
     * a failure raises {@code setupterm}'s texts and {@code initscr} is not called.
     */
    private static void precheck() {
        int rc, err;
        PosixCursesNative.LOCK.lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment env = (MemorySegment) Libc.GETENV.invokeExact(a.allocateFrom("TERM"));
            byte[] term = PosixCursesNative.cbytes(env);
            MemorySegment name = term == null ? a.allocateFrom("unknown") : PosixCursesWindow.cBytes(a, term);
            MemorySegment errret = a.allocate(JAVA_INT);
            rc = (int) H.SETUPTERM.invokeExact(name, 1, errret);
            err = errret.get(JAVA_INT, 0);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (rc == ERR) {
            throw PosixCursesModule.error(err == 0 ? "setupterm: could not find terminal"
                : err == -1 ? "setupterm: could not find terminfo database" : "setupterm: unknown error");
        }
    }

    /** {@code LINES}, {@code COLS} and the {@code ACS_*} values into the module dict (1.4). */
    private static void publish() {
        MemorySegment acs = PosixCursesNative.data("acs_map", 128 * 4);
        for (String[] e : PosixCursesConsts.ACS) {
            module.attrs.put(e[0], Integer.toUnsignedLong(acs.getAtIndex(JAVA_INT, e[1].charAt(0))));
        }
        module.attrs.put("LINES", (long) PosixCursesNative.intGlobal("LINES"));
        module.attrs.put("COLS", (long) PosixCursesNative.intGlobal("COLS"));
    }

    /**
     * Plan 1.2: one {@code setcchar} into a 28-byte {@code cchar_t} followed by guard bytes; {@code attr} must be at offset
     * 0, the characters at offset 4, and nothing past 28 bytes written.
     */
    private static void checkCchar() {
        boolean ok;
        PosixCursesNative.LOCK.lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment buf = a.allocate(64);
            buf.fill((byte) 0xA5);
            MemorySegment ws = a.allocate(JAVA_INT, 2);
            ws.setAtIndex(JAVA_INT, 0, 'A');
            int rc = (int) H.SETCCHAR.invokeExact(buf, ws, A_BOLD, (short) 0, MemorySegment.NULL);
            ok = rc != ERR && buf.get(JAVA_INT, 0) == A_BOLD && buf.get(JAVA_INT, 4) == 'A' && buf.get(JAVA_INT, 8) == 0;
            for (long k = PosixCursesWindow.CCHAR_SIZE; k < 64; k++) ok &= buf.get(JAVA_BYTE, k) == (byte) 0xA5;
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (!ok) {
            throw PosixCursesModule.error("_curses: the cchar_t layout of " + PosixCursesNative.libraryName()
                + " is not {attr_t attr; wchar_t chars[5]; int ext_color} (28 bytes)");
        }
    }

    // ---- the shutdown step (1.8) -----------------------------------------------------------------------------------

    private static synchronized void registerShutdown() {
        if (shutdownRegistered) return;
        shutdownRegistered = true;
        AtexitModule.atShutdownLate(PosixCursesScreen::shutdownStep);
    }

    /**
     * Runs endwin once the atexit callbacks ran. The lock is waited for at most 500 ms; without it (timeout or an
     * interrupt, whose flag is restored) endwin is still called, as 1.8 asks. When the lock was obtained it is never
     * released: a thread that is still running (a daemon thread, or any thread after SIGTERM, SIGINT or SIGHUP, which skip
     * the join of non-daemon threads) would otherwise draw again after endwin, and its refresh would put the terminal
     * back into program mode before the halt (ticket 8). Such a thread then blocks in its next curses call until the
     * halt, which waits for shutdown hooks only. Nothing later in the shutdown takes the lock: this is the only late step,
     * the stream flush does not use it, and the Cleaner threads are daemons.
     */
    private static void shutdownStep() {
        try {
            if (!PosixCursesNative.initscrCalled) return;
            try {
                PosixCursesNative.LOCK.tryLock(500, TimeUnit.MILLISECONDS);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
            // ticket 9: ncurses restores termios through fd 0/2 when fd 1 is no terminal, and writes the restore bytes to fd 1;
            // endwin is skipped only when none of fds 0, 1 and 2 is a tty (nothing to restore, the bytes would only corrupt a pipe)
            boolean anyTty = (int) Libc.ISATTY.invokeExact(0) != 0 || (int) Libc.ISATTY.invokeExact(1) != 0
                || (int) Libc.ISATTY.invokeExact(2) != 0;
            if (anyTty && (byte) H.ISENDWIN.invokeExact() == 0) {
                int rc = (int) H.ENDWIN.invokeExact();
            }
        } catch (Throwable t) {
            // the process is leaving; nothing can be reported reliably here
        }
    }

    // ---- endwin, isendwin, doupdate --------------------------------------------------------------------------------

    private static int call(MethodHandle f) {
        PosixCursesNative.LOCK.lock();
        try {
            return (int) f.invokeExact();
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    private static Object endwin(List<Object> args, Map<Object, Object> kwargs) {
        noArgs("endwin", args, kwargs);
        PosixCursesModule.requireInitscr();
        if (call(H.ENDWIN) == ERR) throw PosixCursesModule.raiseErr("endwin", null);
        return null;
    }

    private static Object doupdate(List<Object> args, Map<Object, Object> kwargs) {
        noArgs("doupdate", args, kwargs);
        PosixCursesModule.requireInitscr();
        if (call(H.DOUPDATE) == ERR) throw PosixCursesModule.raiseErr("doupdate", null);
        return null;
    }

    private static Object isendwin(List<Object> args, Map<Object, Object> kwargs) {
        noArgs("isendwin", args, kwargs);
        PosixCursesModule.requireInitscr();
        PosixCursesNative.LOCK.lock();
        try {
            return (byte) H.ISENDWIN.invokeExact() != 0;
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    // ---- newwin, newpad --------------------------------------------------------------------------------------------

    /** {@code newwin(nlines, ncols, [begin_y, begin_x])}: arguments parsed before the initscr check, as in C. */
    private static Object newwin(List<Object> args, Map<Object, Object> kwargs) {
        PosixCursesArgs.noKwargs("newwin", kwargs);
        PosixCursesArgs.Group g = PosixCursesArgs.group(args, "_curses.newwin requires 2 to 4 arguments", "ii:newwin", "iiii:newwin");
        Object[] v = g.values();
        int nl = i(v[0]), nc = i(v[1]), by = g.form() == 1 ? i(v[2]) : 0, bx = g.form() == 1 ? i(v[3]) : 0;
        PosixCursesModule.requireInitscr();
        long win;
        PosixCursesNative.LOCK.lock();
        try {
            win = ((MemorySegment) H.NEWWIN.invokeExact(nl, nc, by, bx)).address();
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (win == 0) throw PosixCursesModule.nullErr("newwin", null, null);
        return PosixCursesWindow.wrap(new PosixCursesWindow.WinState(win, false, null), null, PosixCursesWindow.defaultEncoding());
    }

    /** {@code newpad(nlines, ncols)}: {@code _PyArg_CheckPositional}, the clinic int converter, then the initscr check. */
    private static Object newpad(List<Object> args, Map<Object, Object> kwargs) {
        PosixCursesArgs.noKwargs("_curses.newpad", kwargs);
        if (args.size() != 2) throw new PyException("TypeError", "newpad expected 2 arguments, got " + args.size());
        int nl = PosixCursesArgs.asInt(args.get(0)), nc = PosixCursesArgs.asInt(args.get(1));
        PosixCursesModule.requireInitscr();
        long win;
        PosixCursesNative.LOCK.lock();
        try {
            win = ((MemorySegment) H.NEWPAD.invokeExact(nl, nc)).address();
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (win == 0) throw PosixCursesModule.nullErr("newpad", null, null);
        return PosixCursesWindow.wrap(new PosixCursesWindow.WinState(win, false, null), null, PosixCursesWindow.defaultEncoding());
    }

    // ---- update_lines_cols -----------------------------------------------------------------------------------------

    /**
     * {@code update_lines_cols()}: imports {@code curses} and stores the library's {@code LINES} and {@code COLS} there
     * (through setattr on every lane: compiled code reads the module's static global, which only setattr refreshes) and
     * in {@code _curses}. No precondition, as in C.
     */
    private static Object updateLinesCols(List<Object> args, Map<Object, Object> kwargs) {
        noArgs("update_lines_cols", args, kwargs);
        Object curses = ImportSupport.importName("curses", null, "_curses", null, null, "0");
        for (String name : new String[]{"LINES", "COLS"}) {
            Long value = (long) PosixCursesNative.intGlobal(name);
            PyRuntime.setattr(curses, name, value);
            module.attrs.put(name, value);
        }
        return null;
    }
}
