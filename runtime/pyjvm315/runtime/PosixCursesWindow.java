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
import java.lang.ref.Cleaner;
import java.lang.ref.Reference;
import java.math.BigInteger;
import java.util.List;
import java.util.Map;

/**
 * The {@code _curses.window} type (N6 curses plan 1.3, 1.8, 3.2; ticket 3): the type itself, the Java state of a window
 * and its lifetime, {@code encoding}, and the 19 core methods ({@code addch}, {@code addnstr}, {@code addstr},
 * {@code clear}, {@code clrtobot}, {@code clrtoeol}, {@code derwin}, {@code erase}, {@code getbegyx}, {@code getmaxyx},
 * {@code getparyx}, {@code getyx}, {@code inch}, {@code instr}, {@code move}, {@code noutrefresh}, {@code refresh},
 * {@code subpad}, {@code subwin}), each a port of the C function of each tag. Tickets 4-6 add their methods to the same
 * type from their own classes before {@link #finish} runs.
 *
 * <p>Lifetime (1.8): a {@link WinState} never refers to a Python object. A sub-window's Python state holds its parent's
 * Python object, so a parent is never collected before its children; a shared daemon {@link Cleaner} frees a window's
 * {@code WINDOW*} under the lock once the Python object is unreachable, never for {@code stdscr}, never twice, and never
 * while sub-windows are alive (the parent is then marked and freed by its last child). Every method keeps its window
 * reachable to its end ({@link Reference#reachabilityFence}), so the Cleaner cannot free a window mid-call.
 */
final class PosixCursesWindow {
    private PosixCursesWindow() {}

    private static final String TYPE = "_curses.window";
    private static final int ERR = -1;
    /** {@code sizeof(cchar_t)}: {@code {attr_t attr; wchar_t chars[5]; int ext_color}} (ABI 6, LP64). */
    static final long CCHAR_SIZE = 28;
    /** {@code A_COLOR}: the colour-pair bits of an attribute. */
    private static final int A_COLOR = 0xff00;
    /** glibc's {@code CODESET} item of {@code nl_langinfo}. */
    private static final int CODESET = 14;

    static PyClass cls;

    /**
     * Test hook, read only from a system property that only {@code tests/test_posix_curses_core.py} sets: each
     * {@code delwin} of the Cleaner prints {@code pyjvm: _curses delwin <top|sub> rc=<result>} on stderr.
     */
    static final String TEST_FREE_PROPERTY = "pyjvm.test.curses.free";
    private static final boolean TRACE_FREE = System.getProperty(TEST_FREE_PROPERTY) != null;

    private static final Cleaner CLEANER = Cleaner.create(r -> {
        Thread t = new Thread(r, "pyjvm-curses-cleaner");
        t.setDaemon(true);
        return t;
    });

    /** The native side of one window object. Changed only under {@link PosixCursesNative#LOCK}. */
    static final class WinState {
        final long win;
        final boolean isStdscr;
        final WinState parent;
        int children;
        boolean pendingFree, freed;

        WinState(long win, boolean isStdscr, WinState parent) {
            this.win = win;
            this.isStdscr = isStdscr;
            this.parent = parent;
        }

        MemorySegment seg() { return MemorySegment.ofAddress(win); }
    }

    /** The state of the Python object: the native state, the parent window object (strong) and the encoding. */
    static final class Win {
        final WinState st;
        final Object parentObject;
        volatile String encoding;

        Win(WinState st, Object parentObject, String encoding) {
            this.st = st;
            this.parentObject = parentObject;
            this.encoding = encoding;
        }
    }

    /** The Cleaner action: holds the {@link WinState} only. */
    private static final class Reaper implements Runnable {
        private final WinState st;

        Reaper(WinState st) { this.st = st; }

        @Override
        public void run() {
            PosixCursesNative.LOCK.lock();
            try {
                release(st);
            } finally {
                PosixCursesNative.LOCK.unlock();
            }
        }
    }

    /** Frees {@code s} and then each pending parent it was the last child of (caller holds the lock). */
    private static void release(WinState s) {
        while (s != null) {
            if (s.isStdscr || s.freed) return;
            if (s.children > 0) {
                s.pendingFree = true;
                return;
            }
            int rc;
            try {
                rc = (int) H.DELWIN.invokeExact(s.seg());   // ERR ignored (1.8)
            } catch (Throwable t) {
                rc = ERR;   // the window stays allocated; nothing else to do on the Cleaner thread
            }
            s.freed = true;
            if (TRACE_FREE) {
                System.err.println("pyjvm: _curses delwin " + (s.parent == null ? "top" : "sub") + " rc=" + rc);
                System.err.flush();
            }
            WinState p = s.parent;
            if (p == null) return;
            p.children--;
            s = p.pendingFree && p.children == 0 ? p : null;
        }
    }

    /** The C functions of this file (all in ncursesw 6.1+); resolved when the first window method runs. */
    private static final class H {
        private static MethodHandle f(String name, FunctionDescriptor d) { return PosixCursesNative.fn(name, d); }

        private static final FunctionDescriptor I_W = FunctionDescriptor.of(JAVA_INT, ADDRESS);
        private static final FunctionDescriptor I_WII = FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT);
        private static final FunctionDescriptor W_WIIII = FunctionDescriptor.of(ADDRESS, ADDRESS, JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT);
        private static final FunctionDescriptor I_W6 = FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT);

        static final MethodHandle DELWIN = f("delwin", I_W);
        static final MethodHandle IS_PAD = f("is_pad", FunctionDescriptor.of(JAVA_BYTE, ADDRESS));
        static final MethodHandle WREFRESH = f("wrefresh", I_W);
        static final MethodHandle WNOUTREFRESH = f("wnoutrefresh", I_W);
        static final MethodHandle PREFRESH = f("prefresh", I_W6);
        static final MethodHandle PNOUTREFRESH = f("pnoutrefresh", I_W6);
        static final MethodHandle SUBWIN = f("subwin", W_WIIII);
        static final MethodHandle SUBPAD = f("subpad", W_WIIII);
        static final MethodHandle DERWIN = f("derwin", W_WIIII);
        static final MethodHandle WADDCH = f("waddch", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT));
        static final MethodHandle MVWADDCH = f("mvwaddch", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, JAVA_INT));
        static final MethodHandle WADD_WCH = f("wadd_wch", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS));
        static final MethodHandle MVWADD_WCH = f("mvwadd_wch", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS));
        static final MethodHandle SETCCHAR = f("setcchar", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT, JAVA_SHORT, ADDRESS));
        static final MethodHandle GETCCHAR = f("getcchar", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, ADDRESS, ADDRESS, ADDRESS));
        static final MethodHandle WADDSTR = f("waddstr", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS));
        static final MethodHandle MVWADDSTR = f("mvwaddstr", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS));
        static final MethodHandle WADDWSTR = f("waddwstr", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS));
        static final MethodHandle MVWADDWSTR = f("mvwaddwstr", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS));
        static final MethodHandle WADDNSTR = f("waddnstr", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT));
        static final MethodHandle MVWADDNSTR = f("mvwaddnstr", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS, JAVA_INT));
        static final MethodHandle WADDNWSTR = f("waddnwstr", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT));
        static final MethodHandle MVWADDNWSTR = f("mvwaddnwstr", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS, JAVA_INT));
        static final MethodHandle GETATTRS = f("getattrs", I_W);
        static final MethodHandle WATTRSET = f("wattrset", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT));
        static final MethodHandle WINCH = f("winch", I_W);
        static final MethodHandle MVWINCH = f("mvwinch", I_WII);
        static final MethodHandle WIN_WCH = f("win_wch", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS));
        static final MethodHandle MVWIN_WCH = f("mvwin_wch", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS));
        static final MethodHandle WINNSTR = f("winnstr", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT));
        static final MethodHandle MVWINNSTR = f("mvwinnstr", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS, JAVA_INT));
        static final MethodHandle WMOVE = f("wmove", I_WII);
        static final MethodHandle GETCURY = f("getcury", I_W);
        static final MethodHandle GETCURX = f("getcurx", I_W);
        static final MethodHandle GETBEGY = f("getbegy", I_W);
        static final MethodHandle GETBEGX = f("getbegx", I_W);
        static final MethodHandle GETMAXY = f("getmaxy", I_W);
        static final MethodHandle GETMAXX = f("getmaxx", I_W);
        static final MethodHandle GETPARY = f("getpary", I_W);
        static final MethodHandle GETPARX = f("getparx", I_W);
        static final MethodHandle WERASE = f("werase", I_W);
        static final MethodHandle WCLEAR = f("wclear", I_W);
        static final MethodHandle WCLRTOBOT = f("wclrtobot", I_W);
        static final MethodHandle WCLRTOEOL = f("wclrtoeol", I_W);
    }

    /** libc functions (no errno). */
    private static final class Libc {
        static final MethodHandle NL_LANGINFO = PosixNative.fnNoCapture("nl_langinfo", FunctionDescriptor.of(ADDRESS, JAVA_INT));
        static final MethodHandle WCTOB = PosixNative.fnNoCapture("wctob", FunctionDescriptor.of(JAVA_INT, JAVA_INT));
    }

    // ---- the type --------------------------------------------------------------------------------------------------

    /** Creates the type with the core methods; the other tickets' installs follow, then {@link #finish}. */
    static PyClass define() {
        PyClass c = NativeTypes.define("_curses", "window", null);
        Class<?> o = PosixCursesWindow.class;
        PyRuntime.classAddMethodEx(c, "__new__", o, "windowNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(c, "__new__", c.methods.get("__new__").function);
        for (String m : new String[]{"addch", "addnstr", "addstr", "clear", "clrtobot", "clrtoeol", "derwin", "erase", "getbegyx",
                "getmaxyx", "getparyx", "getyx", "inch", "instr", "move", "noutrefresh", "refresh", "subpad", "subwin"}) {
            method(c, m, m);
        }
        c.attrs.put("encoding", new PyManagedProperty(
            new NativeFunction("encoding", (a, k) -> win(a.get(0)).encoding),
            new NativeFunction("encoding", (a, k) -> { setEncoding(a.get(0), a.get(1)); return null; }),
            new NativeFunction("encoding", (a, k) -> { throw new PyException("TypeError", "encoding may not be deleted"); }),
            null));
        // 3.13: protocols 0 and 1 refuse with the short name as well; 3.14+ reach copyreg's _reconstructor form
        if (!LangVersion.atLeast(3, 14)) NativeTypes.noPickle(c, true);
        cls = c;
        return c;
    }

    /** {@code def name(self, *args, **kwargs)} bound to the public static method {@code javaName} of this class. */
    static void method(PyClass c, String name, String javaName) {
        NativeTypes.methodVarKw(c, PosixCursesWindow.class, name, javaName, "self", "args", "kwargs", new PyDict());
        PosixCursesDocs.method(c, "window", name);
    }

    /** Finalizes and seals the type (after every install); on 3.13 the type dict has no {@code __module__} entry (3.4). */
    static void finish(PyClass c) {
        NativeTypes.finish(c);
        NativeTypes.seal(c);
        if (!LangVersion.atLeast(3, 14)) c.attrs.remove("__module__");
    }

    public static Object windowNew(Object c, Object args, Object kwargs) {
        throw new PyException("TypeError", "cannot create '" + TYPE + "' instances");
    }

    // ---- window objects --------------------------------------------------------------------------------------------

    /** {@code nl_langinfo(CODESET)}, or {@code "utf-8"} when it is NULL or empty (PyCursesWindow_New). */
    static String defaultEncoding() {
        try {
            String s = PosixCursesNative.cstr((MemorySegment) Libc.NL_LANGINFO.invokeExact(CODESET));
            return s == null || s.isEmpty() ? "utf-8" : s;
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        }
    }

    /**
     * A new window object for {@code st}; {@code parentObject} is the parent window object of a sub-window (whose
     * {@code children} count the caller raised under the lock), null otherwise. Registers the Cleaner action.
     */
    static PyInstance wrap(WinState st, Object parentObject, String encoding) {
        PyInstance inst = NativeTypes.newInstance(cls, new Win(st, parentObject, encoding));
        if (!st.isStdscr) CLEANER.register(inst, new Reaper(st));
        return inst;
    }

    static Win win(Object self) { return NativeTypes.state(self, Win.class, TYPE); }

    /** {@code window.encoding = value}: a str, encoded to ASCII strictly, kept up to its first NUL (a C string). */
    private static void setEncoding(Object self, Object value) {
        Win w = win(self);
        if (!(NativeSubclass.unwrap(value) instanceof String s)) throw new PyException("TypeError", "setting encoding to a non-string");
        byte[] b = Codecs.encode(s, "ascii", "strict");
        int n = 0;
        while (n < b.length && b[n] != 0) n++;
        w.encoding = new String(b, 0, n, java.nio.charset.StandardCharsets.US_ASCII);
    }

    // ---- argument helpers ------------------------------------------------------------------------------------------

    static List<Object> items(Object args) { return ((PyTuple) args).items; }

    /** {@code window.name() takes no keyword arguments}. */
    static void noKw(String name, Object kwargs) {
        if (kwargs instanceof Map<?, ?> m && !m.isEmpty()) throw new PyException("TypeError", "window." + name + "() takes no keyword arguments");
    }

    /** A METH_NOARGS method: keywords, then {@code window.name() takes no arguments (N given)}. */
    static void noArgs(String name, Object args, Object kwargs) {
        noKw(name, kwargs);
        int n = items(args).size();
        if (n != 0) throw new PyException("TypeError", "window." + name + "() takes no arguments (" + n + " given)");
    }

    private static int i(Object v) { return (int) (long) (Long) v; }

    private static long l(Object v) { return (Long) v; }

    /** {@code s} with a NUL terminator, in {@code a}. */
    static MemorySegment cBytes(Arena a, byte[] s) {
        MemorySegment seg = a.allocate(s.length + 1L);
        MemorySegment.copy(s, 0, seg, JAVA_BYTE, 0, s.length);
        return seg;
    }

    private static void lock() { PosixCursesNative.LOCK.lock(); }

    private static void unlock(Object self) {
        PosixCursesNative.LOCK.unlock();
        Reference.reachabilityFence(self);
    }

    // ---- addch, addstr, addnstr ------------------------------------------------------------------------------------

    /** {@code addch([y, x,] ch, [attr=A_NORMAL])}. */
    public static Object addch(Object self, Object args, Object kwargs) {
        noKw("addch", kwargs);
        Win w = win(self);
        PosixCursesArgs.Group g = PosixCursesArgs.group(items(args), "_curses.window.addch requires 1 to 4 arguments",
            "O:addch", "Ol:addch", "iiO:addch", "iiOl:addch");
        Object[] v = g.values();
        boolean xy = g.form() >= 2;
        int y = xy ? i(v[0]) : 0, x = xy ? i(v[1]) : 0;
        Object ch = v[xy ? 2 : 0];
        long attr = g.form() == 1 ? l(v[1]) : g.form() == 3 ? l(v[3]) : 0L;
        PosixCursesArgs.Ch c = PosixCursesArgs.cchar(ch);
        boolean v15 = LangVersion.atLeast(3, 15);
        int rc;
        String fname;
        lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment win = w.st.seg();
            if (c.wide()) {
                MemorySegment cc = a.allocate(CCHAR_SIZE);
                MemorySegment ws = a.allocate(JAVA_INT, 2);
                ws.setAtIndex(JAVA_INT, 0, c.value());
                int set = (int) H.SETCCHAR.invokeExact(cc, ws, (int) attr, (short) ((attr & A_COLOR) >> 8), MemorySegment.NULL);
                if (set == ERR && v15) {
                    rc = ERR;
                    fname = "setcchar";
                } else if (xy) {
                    rc = (int) H.MVWADD_WCH.invokeExact(win, y, x, cc);
                    fname = "mvwadd_wch";
                } else {
                    rc = (int) H.WADD_WCH.invokeExact(win, cc);
                    fname = "wadd_wch";
                }
            } else {
                int cch = c.value() | (int) attr;
                if (xy) {
                    rc = (int) H.MVWADDCH.invokeExact(win, y, x, cch);
                    fname = "mvwaddch";
                } else {
                    rc = (int) H.WADDCH.invokeExact(win, cch);
                    fname = "waddch";
                }
            }
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        if (rc == ERR) throw PosixCursesModule.raiseErr(fname, "addch", c.wide() ? "add_wch" : "addch");
        return null;
    }

    /** {@code addstr([y, x,] str, [attr])}. */
    public static Object addstr(Object self, Object args, Object kwargs) {
        noKw("addstr", kwargs);
        PosixCursesArgs.Group g = PosixCursesArgs.group(items(args), "_curses.window.addstr requires 1 to 4 arguments",
            "O:addstr", "Ol:addstr", "iiO:addstr", "iiOl:addstr");
        Object[] v = g.values();
        boolean xy = g.form() >= 2, useAttr = g.form() == 1 || g.form() == 3;
        return putString(self, "addstr", xy, xy ? i(v[0]) : 0, xy ? i(v[1]) : 0, v[xy ? 2 : 0], false, 0,
            useAttr, useAttr ? l(v[xy ? 3 : 1]) : 0L);
    }

    /** {@code addnstr([y, x,] str, n, [attr])}. */
    public static Object addnstr(Object self, Object args, Object kwargs) {
        noKw("addnstr", kwargs);
        PosixCursesArgs.Group g = PosixCursesArgs.group(items(args), "_curses.window.addnstr requires 2 to 5 arguments",
            "Oi:addnstr", "Oil:addnstr", "iiOi:addnstr", "iiOil:addnstr");
        Object[] v = g.values();
        boolean xy = g.form() >= 2, useAttr = g.form() == 1 || g.form() == 3;
        int base = xy ? 2 : 0;
        return putString(self, "addnstr", xy, xy ? i(v[0]) : 0, xy ? i(v[1]) : 0, v[base], true, i(v[base + 1]),
            useAttr, useAttr ? l(v[base + 2]) : 0L);
    }

    /**
     * The shared body of {@code addstr} and {@code addnstr} (the C functions differ only in {@code n}): the string
     * conversion, the attribute swap through {@code getattrs} / {@code wattrset} and the lane's error names.
     */
    private static Object putString(Object self, String py, boolean xy, int y, int x, Object str, boolean counted, int n,
                                    boolean useAttr, long attr) {
        Win w = win(self);
        PosixCursesArgs.Str s = PosixCursesArgs.string(str);
        boolean v15 = LangVersion.atLeast(3, 15), wide = s.wide() != null;
        int rc;
        String fname;
        lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment win = w.st.seg();
            int old = 0;
            boolean attrFailed = false;
            if (useAttr) {
                old = (int) H.GETATTRS.invokeExact(win);
                int r = (int) H.WATTRSET.invokeExact(win, (int) attr);
                attrFailed = r == ERR && v15;
            }
            if (attrFailed) {
                rc = ERR;
                fname = "wattrset";
            } else {
                MemorySegment p = wide ? PosixCursesNative.wide(a, s.wide()) : cBytes(a, s.bytes());
                rc = counted ? addN(win, xy, y, x, p, n, wide) : add(win, xy, y, x, p, wide);
                fname = (xy ? "mvw" : "w") + (counted ? "addn" : "add") + (wide ? "wstr" : "str");
                if (useAttr) {
                    int r = (int) H.WATTRSET.invokeExact(win, old);
                    if (v15 && rc != ERR) {
                        rc = r;
                        fname = "wattrset";
                    }
                }
            }
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        if (rc == ERR) throw PosixCursesModule.raiseErr(fname, py, (counted ? "addn" : "add") + (wide ? "wstr" : "str"));
        return null;
    }

    private static int add(MemorySegment win, boolean xy, int y, int x, MemorySegment p, boolean wide) throws Throwable {
        if (wide) return xy ? (int) H.MVWADDWSTR.invokeExact(win, y, x, p) : (int) H.WADDWSTR.invokeExact(win, p);
        return xy ? (int) H.MVWADDSTR.invokeExact(win, y, x, p) : (int) H.WADDSTR.invokeExact(win, p);
    }

    private static int addN(MemorySegment win, boolean xy, int y, int x, MemorySegment p, int n, boolean wide) throws Throwable {
        if (wide) return xy ? (int) H.MVWADDNWSTR.invokeExact(win, y, x, p, n) : (int) H.WADDNWSTR.invokeExact(win, p, n);
        return xy ? (int) H.MVWADDNSTR.invokeExact(win, y, x, p, n) : (int) H.WADDNSTR.invokeExact(win, p, n);
    }

    // ---- inch, instr -----------------------------------------------------------------------------------------------

    /** {@code inch([y, x])}: the locale byte of the cell with its attributes and colour pair (an unsigned chtype). */
    public static Object inch(Object self, Object args, Object kwargs) {
        noKw("inch", kwargs);
        Win w = win(self);
        PosixCursesArgs.Group g = PosixCursesArgs.group(items(args), "_curses.window.inch requires 0 to 2 arguments", ":inch", "ii:inch");
        boolean xy = g.form() == 1;
        int y = xy ? i(g.values()[0]) : 0, x = xy ? i(g.values()[1]) : 0;
        boolean v15 = LangVersion.atLeast(3, 15);
        int rtn;
        String failed = null;
        lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment win = w.st.seg();
            MemorySegment cell = a.allocate(CCHAR_SIZE);
            if (v15) {
                int rc = xy ? (int) H.MVWIN_WCH.invokeExact(win, y, x, cell) : (int) H.WIN_WCH.invokeExact(win, cell);
                rtn = 0;
                if (rc == ERR) failed = xy ? "mvwin_wch" : "win_wch";
                else {
                    long r = cellByte(a, cell);
                    if (r < 0) failed = "getcchar";
                    else rtn = (int) r;
                }
            } else {
                rtn = xy ? (int) H.MVWINCH.invokeExact(win, y, x) : (int) H.WINCH.invokeExact(win);
                int rc = xy ? (int) H.MVWIN_WCH.invokeExact(win, y, x, cell) : (int) H.WIN_WCH.invokeExact(win, cell);
                if (rc != ERR) {
                    long r = cellByte(a, cell);
                    if (r >= 0) rtn = (int) r;
                }
            }
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        if (failed != null) throw PosixCursesModule.raiseErr(failed, "inch");
        return Integer.toUnsignedLong(rtn);
    }

    /**
     * {@code curses_cell_locale_byte}: {@code getcchar}, then {@code wctob} of a one-character cell (EOF gives 0) with the
     * cell's attributes and colour pair; -1 when {@code getcchar} returned {@code ERR}.
     */
    private static long cellByte(Arena a, MemorySegment cell) throws Throwable {
        MemorySegment ws = a.allocate(JAVA_INT, 6);   // CCHARW_MAX + 1; wstr[0] = 0 (zeroed)
        MemorySegment attrs = a.allocate(JAVA_INT);
        MemorySegment pair = a.allocate(JAVA_SHORT);
        int rc = (int) H.GETCCHAR.invokeExact(cell, ws, attrs, pair, MemorySegment.NULL);
        if (rc == ERR) return -1;
        int byt = 0;
        int c0 = ws.getAtIndex(JAVA_INT, 0);
        if (c0 != 0 && ws.getAtIndex(JAVA_INT, 1) == 0) {
            byt = (int) Libc.WCTOB.invokeExact(c0);
            if (byt == -1) byt = 0;
        }
        int at = attrs.get(JAVA_INT, 0);
        int p = pair.get(JAVA_SHORT, 0);
        return Integer.toUnsignedLong(byt | (at & ~A_COLOR) | ((p << 8) & A_COLOR));
    }

    /** {@code [y, x,] n} of {@code instr} and {@code getstr}: {@code use_xy}, {@code y}, {@code x}, {@code n} (null: absent). */
    record XyN(boolean xy, int y, int x, Long n) {}

    /**
     * 3.14 / 3.15 {@code curses_clinic_parse_optional_xy_n}: {@code "O&;n"}, {@code "ii;y,x"}, {@code "iiO&;y,x,n"} with
     * the unsigned int converter; else {@code qualname requires 0 to 3 arguments}.
     */
    static XyN parseXyN(List<Object> args, String qualname) {
        switch (args.size()) {
            case 0: return new XyN(false, 0, 0, null);
            case 1: return new XyN(false, 0, 0, unsignedInt(args.get(0)));
            case 2: {
                Object[] v = PosixCursesArgs.parseTuple(args, "ii;y,x");
                return new XyN(true, i(v[0]), i(v[1]), null);
            }
            case 3: {
                Object[] v = PosixCursesArgs.parseTuple(args.subList(0, 2), "ii;y,x,n");
                return new XyN(true, i(v[0]), i(v[1]), unsignedInt(args.get(2)));
            }
            default: throw new PyException("TypeError", qualname + " requires 0 to 3 arguments");
        }
    }

    /** {@code _PyLong_UnsignedInt_Converter}: {@code Cannot convert negative int}, {@code Python int too large for C unsigned int}. */
    private static long unsignedInt(Object o) {
        BigInteger v = BuiltinsExtra.rangeIndex(o);
        if (v.signum() < 0) throw new PyException("ValueError", "Cannot convert negative int");
        if (v.bitLength() > 32) throw new PyException("OverflowError", "Python int too large for C unsigned int");
        return v.longValue();
    }

    /** 3.13 {@code PyCursesWindow_InStr}: {@code "i;n"}, {@code "ii;y,x"}, {@code "iii;y,x,n"}; n must be nonnegative. */
    private static XyN parseXyN313(List<Object> args) {
        Object[] v;
        switch (args.size()) {
            case 0: return new XyN(false, 0, 0, null);
            case 1: v = PosixCursesArgs.parseTuple(args, "i;n"); return new XyN(false, 0, 0, nonNegative(v[0]));
            case 2: v = PosixCursesArgs.parseTuple(args, "ii;y,x"); return new XyN(true, i(v[0]), i(v[1]), null);
            case 3: v = PosixCursesArgs.parseTuple(args, "iii;y,x,n"); return new XyN(true, i(v[0]), i(v[1]), nonNegative(v[2]));
            default: throw new PyException("TypeError", "instr requires 0 or 3 arguments");
        }
    }

    private static long nonNegative(Object v) {
        long n = l(v);
        if (n < 0) throw new PyException("ValueError", "'n' must be nonnegative");
        return n;
    }

    /** {@code instr([y, x,] n=2047)} (3.13: at most 1023): the cells as bytes in the locale's encoding; {@code b''} on ERR. */
    public static Object instr(Object self, Object args, Object kwargs) {
        noKw("instr", kwargs);
        Win w = win(self);
        boolean v14 = LangVersion.atLeast(3, 14);
        XyN p = v14 ? parseXyN(items(args), "_curses.window.instr") : parseXyN313(items(args));
        int max = v14 ? 2047 : 1023;
        int n = p.n() == null ? max : (int) Math.min(p.n(), max);
        byte[] out;
        lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment win = w.st.seg();
            MemorySegment buf = a.allocate(n + 1L);
            int rc = p.xy() ? (int) H.MVWINNSTR.invokeExact(win, p.y(), p.x(), buf, n) : (int) H.WINNSTR.invokeExact(win, buf, n);
            out = rc == ERR ? new byte[0] : buf.asSlice(0, Math.min(rc, n)).toArray(JAVA_BYTE);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        return new PyBytes(out);
    }

    // ---- refresh, noutrefresh --------------------------------------------------------------------------------------

    public static Object refresh(Object self, Object args, Object kwargs) { return refreshOf(self, args, kwargs, false); }

    public static Object noutrefresh(Object self, Object args, Object kwargs) { return refreshOf(self, args, kwargs, true); }

    /**
     * {@code refresh([pminrow, pmincol, sminrow, smincol, smaxrow, smaxcol])} and {@code noutrefresh(...)}: a pad needs the
     * six arguments ({@code prefresh} / {@code pnoutrefresh}; 3.15 TypeError, earlier {@code _curses.error}), a window takes
     * none ({@code wrefresh} / {@code wnoutrefresh}).
     */
    private static Object refreshOf(Object self, Object args, Object kwargs, boolean nout) {
        String py = nout ? "noutrefresh" : "refresh";
        noKw(py, kwargs);
        Win w = win(self);
        PosixCursesArgs.Group g = PosixCursesArgs.group(items(args), "_curses.window." + py + " requires 0 to 6 arguments",
            ":" + py, "iiiiii:" + py);
        boolean six = g.form() == 1;
        int[] q = new int[6];
        if (six) for (int k = 0; k < 6; k++) q[k] = i(g.values()[k]);
        boolean pad;
        int rc = 0;
        lock();
        try {
            MemorySegment win = w.st.seg();
            pad = (byte) H.IS_PAD.invokeExact(win) != 0;
            if (pad && six) {
                rc = nout ? (int) H.PNOUTREFRESH.invokeExact(win, q[0], q[1], q[2], q[3], q[4], q[5])
                          : (int) H.PREFRESH.invokeExact(win, q[0], q[1], q[2], q[3], q[4], q[5]);
            } else if (!pad && !six) {
                rc = nout ? (int) H.WNOUTREFRESH.invokeExact(win) : (int) H.WREFRESH.invokeExact(win);
            }
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        if (pad && !six) {
            String text = nout ? "noutrefresh() called for a pad requires 6 arguments" : "refresh() for a pad requires 6 arguments";
            throw LangVersion.atLeast(3, 15) ? new PyException("TypeError", text) : PosixCursesModule.error(text);
        }
        if (!pad && six) throw new PyException("TypeError", py + "() takes no arguments (6 given)");
        if (rc == ERR) {
            String c = pad ? (nout ? "pnoutrefresh" : "prefresh") : (nout ? "wnoutrefresh" : "wrefresh");
            // 3.13 / 3.14 name prefresh for both refresh paths (their PyCursesCheckERR_ForWin call)
            throw PosixCursesModule.raiseErr(c, py, nout ? c : "prefresh");
        }
        return null;
    }

    // ---- subwin, subpad, derwin ------------------------------------------------------------------------------------

    /** {@code subwin([nlines=0, ncols=0,] begin_y, begin_x)} (also {@code subpad}): {@code subpad} for a pad, the parent's encoding. */
    public static Object subwin(Object self, Object args, Object kwargs) { return subwinAs("subwin", self, args, kwargs); }

    /** {@code subpad}: the same C function as {@code subwin} under its own method name. */
    public static Object subpad(Object self, Object args, Object kwargs) { return subwinAs("subpad", self, args, kwargs); }

    private static Object subwinAs(String name, Object self, Object args, Object kwargs) {
        noKw(name, kwargs);
        PosixCursesArgs.Group g = PosixCursesArgs.group(items(args), "_curses.window.subwin requires 2 to 4 arguments", "ii:subwin", "iiii:subwin");
        return child(self, g, false);
    }

    /** {@code derwin([nlines=0, ncols=0,] begin_y, begin_x)}: coordinates relative to the parent, the locale's encoding. */
    public static Object derwin(Object self, Object args, Object kwargs) {
        noKw("derwin", kwargs);
        PosixCursesArgs.Group g = PosixCursesArgs.group(items(args), "_curses.window.derwin requires 2 to 4 arguments", "ii:derwin", "iiii:derwin");
        return child(self, g, true);
    }

    private static Object child(Object self, PosixCursesArgs.Group g, boolean der) {
        Win w = win(self);
        Object[] v = g.values();
        boolean four = g.form() == 1;
        int nl = four ? i(v[0]) : 0, nc = four ? i(v[1]) : 0, by = i(v[four ? 2 : 0]), bx = i(v[four ? 3 : 1]);
        String encoding = der ? defaultEncoding() : w.encoding;
        String fname;
        WinState st = null;
        lock();
        try {
            MemorySegment win = w.st.seg();
            MemorySegment r;
            if (der) {
                fname = "derwin";
                r = (MemorySegment) H.DERWIN.invokeExact(win, nl, nc, by, bx);
            } else if ((byte) H.IS_PAD.invokeExact(win) != 0) {
                fname = "subpad";
                r = (MemorySegment) H.SUBPAD.invokeExact(win, nl, nc, by, bx);
            } else {
                fname = "subwin";
                r = (MemorySegment) H.SUBWIN.invokeExact(win, nl, nc, by, bx);
            }
            if (r.address() != 0) {
                st = new WinState(r.address(), false, w.st);
                w.st.children++;
            }
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        if (st == null) throw PosixCursesModule.nullErr(fname, der ? null : "subwin", null);
        return wrap(st, self, encoding);
    }

    // ---- move, the coordinate tuples, the erase family -------------------------------------------------------------

    /** {@code move(new_y, new_x)}: {@code PyArg_ParseTuple(args, "ii;y,x")}, {@code wmove() returned ERR}. */
    public static Object move(Object self, Object args, Object kwargs) {
        noKw("move", kwargs);
        Win w = win(self);
        Object[] v = PosixCursesArgs.parseTuple(items(args), "ii;y,x");
        int rc;
        lock();
        try {
            rc = (int) H.WMOVE.invokeExact(w.st.seg(), i(v[0]), i(v[1]));
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        if (rc == ERR) throw PosixCursesModule.raiseErr("wmove", null);
        return null;
    }

    public static Object getyx(Object self, Object args, Object kwargs) { return pair(self, args, kwargs, "getyx", H.GETCURY, H.GETCURX); }

    public static Object getbegyx(Object self, Object args, Object kwargs) { return pair(self, args, kwargs, "getbegyx", H.GETBEGY, H.GETBEGX); }

    public static Object getmaxyx(Object self, Object args, Object kwargs) { return pair(self, args, kwargs, "getmaxyx", H.GETMAXY, H.GETMAXX); }

    public static Object getparyx(Object self, Object args, Object kwargs) { return pair(self, args, kwargs, "getparyx", H.GETPARY, H.GETPARX); }

    private static Object pair(Object self, Object args, Object kwargs, String name, MethodHandle fy, MethodHandle fx) {
        noArgs(name, args, kwargs);
        Win w = win(self);
        int y, x;
        lock();
        try {
            MemorySegment win = w.st.seg();
            y = (int) fy.invokeExact(win);
            x = (int) fx.invokeExact(win);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        return NativeTypes.tuple((long) y, (long) x);
    }

    /** {@code erase()}: {@code werase() returned ERR} on failure. */
    public static Object erase(Object self, Object args, Object kwargs) {
        if (noArgCall(self, args, kwargs, "erase", H.WERASE) == ERR) throw PosixCursesModule.raiseErr("werase", null);
        return null;
    }

    /** {@code clear()}, {@code clrtobot()}, {@code clrtoeol()}: void in the C code (the result is not checked). */
    public static Object clear(Object self, Object args, Object kwargs) { noArgCall(self, args, kwargs, "clear", H.WCLEAR); return null; }

    public static Object clrtobot(Object self, Object args, Object kwargs) { noArgCall(self, args, kwargs, "clrtobot", H.WCLRTOBOT); return null; }

    public static Object clrtoeol(Object self, Object args, Object kwargs) { noArgCall(self, args, kwargs, "clrtoeol", H.WCLRTOEOL); return null; }

    private static int noArgCall(Object self, Object args, Object kwargs, String name, MethodHandle f) {
        noArgs(name, args, kwargs);
        Win w = win(self);
        lock();
        try {
            return (int) f.invokeExact(w.st.seg());
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
    }
}
