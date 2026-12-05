// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;
import static java.lang.foreign.ValueLayout.JAVA_SHORT;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.lang.ref.Reference;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * The output half of the {@code _curses.window} methods (N6 curses plan 3.2, ticket 4): attributes and background
 * ({@code attroff attron attrset bkgd bkgdset getbkgd standend standout chgat}), drawing ({@code border box hline vline
 * echochar}), editing ({@code delch deleteln insch insdelln insertln insnstr insstr}), the window flags ({@code clearok
 * idcok idlok immedok leaveok scrollok syncok}), touch and redraw ({@code is_linetouched is_wintouched redrawln redrawwin
 * touchline touchwin untouchwin}), geometry and scrolling ({@code mvderwin mvwin resize scroll setscrreg}), the window
 * tree ({@code cursyncup syncdown syncup}) and copying ({@code overlay overwrite putwin}). Each method is a port of the C
 * function of each tag (3.13.18, 3.14.10, 3.15.2): the argument groups, the narrow and wide branches and the lane's error
 * names (3.15: {@code cFunc() (called by pyFunc()) returned ERR}; 3.13 / 3.14: the one name of the {@code PyCursesCheckERR}
 * call). Every native call runs under {@link PosixCursesNative#LOCK}; Python code ({@code putwin}'s {@code file.write})
 * runs outside it.
 */
final class PosixCursesWinOut {
    private PosixCursesWinOut() {}

    private static final int ERR = -1;
    /** {@code A_COLOR}, {@code A_ATTRIBUTES} and {@code A_CHARTEXT} of ncurses 6 (32-bit {@code chtype} / {@code attr_t}). */
    private static final int A_COLOR = 0xff00, A_ATTRIBUTES = 0xffffff00, A_CHARTEXT = 0xff;
    private static final int WEOF = 0xffffffff;
    /** glibc's {@code BUFSIZ}, the chunk size of {@code putwin}. */
    private static final int BUFSIZ = 8192;

    private static final String[] NAMES = {"attroff", "attron", "attrset", "bkgd", "bkgdset", "getbkgd", "standend", "standout", "chgat",
        "border", "box", "hline", "vline", "echochar", "delch", "deleteln", "insch", "insdelln", "insertln", "insnstr", "insstr",
        "clearok", "idcok", "idlok", "immedok", "leaveok", "scrollok", "syncok", "is_linetouched", "is_wintouched", "redrawln",
        "redrawwin", "touchline", "touchwin", "untouchwin", "mvderwin", "mvwin", "resize", "scroll", "setscrreg", "cursyncup",
        "syncdown", "syncup", "overlay", "overwrite", "putwin"};

    /** Adds the 46 methods to the window type (before {@link PosixCursesWindow#finish}). */
    static void install(PyModule module, PyClass window) {
        for (String n : NAMES) {
            NativeTypes.methodVarKw(window, PosixCursesWinOut.class, n, n, "self", "args", "kwargs", new PyDict());
            PosixCursesDocs.method(window, "window", n);
        }
    }

    /** The ncursesw functions of this file; resolved when the first method runs. */
    private static final class H {
        private static MethodHandle f(String name, FunctionDescriptor d) { return PosixCursesNative.fn(name, d); }

        private static final FunctionDescriptor I_W = FunctionDescriptor.of(JAVA_INT, ADDRESS);
        private static final FunctionDescriptor V_W = FunctionDescriptor.ofVoid(ADDRESS);
        private static final FunctionDescriptor B_W = FunctionDescriptor.of(JAVA_BYTE, ADDRESS);
        private static final FunctionDescriptor I_WI = FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT);
        private static final FunctionDescriptor I_WII = FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT);
        private static final FunctionDescriptor I_WIII = FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, JAVA_INT);
        private static final FunctionDescriptor I_WB = FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_BYTE);
        private static final FunctionDescriptor V_WB = FunctionDescriptor.ofVoid(ADDRESS, JAVA_BYTE);
        private static final FunctionDescriptor I_WA = FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS);
        private static final FunctionDescriptor I_WIIA = FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS);
        private static final FunctionDescriptor I_WAI = FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT);
        private static final FunctionDescriptor I_WIIAI = FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS, JAVA_INT);

        static final MethodHandle WATTROFF = f("wattroff", I_WI);
        static final MethodHandle WATTRON = f("wattron", I_WI);
        static final MethodHandle WATTRSET = f("wattrset", I_WI);
        static final MethodHandle GETATTRS = f("getattrs", I_W);
        static final MethodHandle WBKGD = f("wbkgd", I_WI);
        static final MethodHandle WBKGDSET = f("wbkgdset", FunctionDescriptor.ofVoid(ADDRESS, JAVA_INT));
        static final MethodHandle GETBKGD = f("getbkgd", I_W);
        static final MethodHandle WSTANDEND = f("wstandend", V_W);
        static final MethodHandle WSTANDOUT = f("wstandout", V_W);
        static final MethodHandle WBORDER = f("wborder", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT,
            JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT));
        static final MethodHandle BOX = f("box", I_WII);
        static final MethodHandle WCHGAT = f("wchgat", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, JAVA_SHORT, ADDRESS));
        static final MethodHandle MVWCHGAT = f("mvwchgat", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT,
            JAVA_SHORT, ADDRESS));
        static final MethodHandle GETCURY = f("getcury", I_W);
        static final MethodHandle GETCURX = f("getcurx", I_W);
        static final MethodHandle GETMAXX = f("getmaxx", I_W);
        static final MethodHandle WTOUCHLN = f("wtouchln", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, JAVA_INT));
        static final MethodHandle WMOVE = f("wmove", I_WII);
        static final MethodHandle WHLINE = f("whline", I_WII);
        static final MethodHandle WVLINE = f("wvline", I_WII);
        static final MethodHandle IS_PAD = f("is_pad", B_W);
        static final MethodHandle PECHOCHAR = f("pechochar", I_WI);
        static final MethodHandle WECHOCHAR = f("wechochar", I_WI);
        static final MethodHandle WDELCH = f("wdelch", I_W);
        static final MethodHandle MVWDELCH = f("mvwdelch", I_WII);
        static final MethodHandle WDELETELN = f("wdeleteln", I_W);
        static final MethodHandle WINSERTLN = f("winsertln", I_W);
        static final MethodHandle WINSDELLN = f("winsdelln", I_WI);
        static final MethodHandle SETCCHAR = f("setcchar", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT, JAVA_SHORT, ADDRESS));
        static final MethodHandle WINSCH = f("winsch", I_WI);
        static final MethodHandle MVWINSCH = f("mvwinsch", I_WIII);
        static final MethodHandle WINS_WCH = f("wins_wch", I_WA);
        static final MethodHandle MVWINS_WCH = f("mvwins_wch", I_WIIA);
        static final MethodHandle WINSSTR = f("winsstr", I_WA);
        static final MethodHandle MVWINSSTR = f("mvwinsstr", I_WIIA);
        static final MethodHandle WINS_WSTR = f("wins_wstr", I_WA);
        static final MethodHandle MVWINS_WSTR = f("mvwins_wstr", I_WIIA);
        static final MethodHandle WINSNSTR = f("winsnstr", I_WAI);
        static final MethodHandle MVWINSNSTR = f("mvwinsnstr", I_WIIAI);
        static final MethodHandle WINS_NWSTR = f("wins_nwstr", I_WAI);
        static final MethodHandle MVWINS_NWSTR = f("mvwins_nwstr", I_WIIAI);
        static final MethodHandle CLEAROK = f("clearok", I_WB);
        static final MethodHandle IDLOK = f("idlok", I_WB);
        static final MethodHandle LEAVEOK = f("leaveok", I_WB);
        static final MethodHandle SCROLLOK = f("scrollok", I_WB);
        static final MethodHandle SYNCOK = f("syncok", I_WB);
        static final MethodHandle IDCOK = f("idcok", V_WB);
        static final MethodHandle IMMEDOK = f("immedok", V_WB);
        static final MethodHandle GETMAXY = f("getmaxy", I_W);
        static final MethodHandle IS_LINETOUCHED = f("is_linetouched", FunctionDescriptor.of(JAVA_BYTE, ADDRESS, JAVA_INT));
        static final MethodHandle IS_WINTOUCHED = f("is_wintouched", B_W);
        static final MethodHandle WREDRAWLN = f("wredrawln", I_WII);
        static final MethodHandle REDRAWWIN = f("redrawwin", I_W);
        static final MethodHandle TOUCHWIN = f("touchwin", I_W);
        static final MethodHandle UNTOUCHWIN = f("untouchwin", I_W);
        static final MethodHandle MVDERWIN = f("mvderwin", I_WII);
        static final MethodHandle MVWIN = f("mvwin", I_WII);
        static final MethodHandle WRESIZE = f("wresize", I_WII);
        static final MethodHandle SCROLL = f("scroll", I_W);
        static final MethodHandle WSCRL = f("wscrl", I_WI);
        static final MethodHandle WSETSCRREG = f("wsetscrreg", I_WII);
        static final MethodHandle WCURSYNCUP = f("wcursyncup", V_W);
        static final MethodHandle WSYNCDOWN = f("wsyncdown", V_W);
        static final MethodHandle WSYNCUP = f("wsyncup", V_W);
        static final MethodHandle COPYWIN = f("copywin", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT, JAVA_INT, JAVA_INT,
            JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT));
        static final MethodHandle OVERLAY = f("overlay", I_WA);
        static final MethodHandle OVERWRITE = f("overwrite", I_WA);
        static final MethodHandle PUTWIN = f("putwin", I_WA);
    }

    /** libc functions of {@code insch} and {@code putwin}. */
    private static final class Libc {
        static final MethodHandle BTOWC = PosixNative.fnNoCapture("btowc", FunctionDescriptor.of(JAVA_INT, JAVA_INT));
        static final MethodHandle TMPFILE = PosixNative.fn("tmpfile", FunctionDescriptor.of(ADDRESS));
        static final MethodHandle FILENO = PosixNative.fnNoCapture("fileno", FunctionDescriptor.of(JAVA_INT, ADDRESS));
        static final MethodHandle FCNTL = PosixNative.fn("fcntl", FunctionDescriptor.of(JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT),
            Linker.Option.firstVariadicArg(2));
        static final MethodHandle FSEEK = PosixNative.fnNoCapture("fseek", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_LONG, JAVA_INT));
        static final MethodHandle FREAD = PosixNative.fnNoCapture("fread", FunctionDescriptor.of(JAVA_LONG, ADDRESS, JAVA_LONG, JAVA_LONG, ADDRESS));
        static final MethodHandle FCLOSE = PosixNative.fnNoCapture("fclose", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    }

    // ---- shared helpers ----------------------------------------------------------------------------------------------

    private static List<Object> items(Object args) { return PosixCursesWindow.items(args); }

    private static PosixCursesWindow.Win win(Object self) { return PosixCursesWindow.win(self); }

    private static int i(Object v) { return (int) (long) (Long) v; }

    private static long l(Object v) { return (Long) v; }

    private static void lock() { PosixCursesNative.LOCK.lock(); }

    private static void unlock(Object self) {
        PosixCursesNative.LOCK.unlock();
        Reference.reachabilityFence(self);
    }

    /** A native call on a window, in the arena and under the lock. */
    /** {@code n} clamped to [-height, height] (the window height read under the lock): the guard of scroll and insdelln. */
    private static int rows(MemorySegment win, int n) throws Throwable {
        int h = (int) H.GETMAXY.invokeExact(win);
        return Math.max(-h, Math.min(n, h));
    }

    private interface Op {
        int run(MemorySegment win, Arena a) throws Throwable;
    }

    private static int exec(Object self, PosixCursesWindow.Win w, Op op) {
        lock();
        try (Arena a = Arena.ofConfined()) {
            return op.run(w.st.seg(), a);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
    }

    /** {@code curses_window_check_err(self, rc, cFunc, pyFunc)} with the 3.13 / 3.14 name {@code old}. */
    private static Object check(int rc, String cFunc, String pyFunc, String old) {
        if (rc == ERR) throw PosixCursesModule.raiseErr(cFunc, pyFunc, old);
        return null;
    }

    /** The macro methods' check: {@code cFunc() returned ERR} on every lane. */
    private static Object check(int rc, String cFunc) {
        if (rc == ERR) throw PosixCursesModule.raiseErr(cFunc, null);
        return null;
    }

    /** {@code _PyArg_CheckPositional(name, n, min, max)}. */
    private static void positional(String name, int n, int min, int max) {
        if (n >= min && n <= max) return;
        String how = min == max ? "" : n < min ? "at least " : "at most ";
        int lim = n < min ? min : max;
        throw new PyException("TypeError", name + " expected " + how + lim + " argument" + (lim == 1 ? "" : "s") + ", got " + n);
    }

    /** A METH_O method's argument: {@code window.name() takes exactly one argument (N given)}, no keywords. */
    @SuppressWarnings("unchecked")
    private static Object one(String name, Object args, Object kwargs) {
        return PosixCursesArgs.one("window." + name, items(args), (Map<Object, Object>) kwargs);
    }

    private static boolean v15() { return LangVersion.atLeast(3, 15); }

    // ---- attributes and background ---------------------------------------------------------------------------------

    /** {@code attroff(attr)}: {@code wattroff(win, (attr_t)attr)}. */
    public static Object attroff(Object self, Object args, Object kwargs) { return attrCall("attroff", H.WATTROFF, "wattroff", self, args, kwargs); }

    /** {@code attron(attr)}. */
    public static Object attron(Object self, Object args, Object kwargs) { return attrCall("attron", H.WATTRON, "wattron", self, args, kwargs); }

    /** {@code attrset(attr)}. */
    public static Object attrset(Object self, Object args, Object kwargs) { return attrCall("attrset", H.WATTRSET, "wattrset", self, args, kwargs); }

    private static Object attrCall(String py, MethodHandle h, String c, Object self, Object args, Object kwargs) {
        PosixCursesWindow.Win w = win(self);
        int attr = PosixCursesArgs.attr(one(py, args, kwargs));
        int rc = exec(self, w, (win, a) -> (int) h.invokeExact(win, attr));
        return check(rc, c, py, py);
    }

    /** {@code standend()}, {@code standout()}: void in the C code. */
    public static Object standend(Object self, Object args, Object kwargs) { return voidCall("standend", H.WSTANDEND, self, args, kwargs); }

    public static Object standout(Object self, Object args, Object kwargs) { return voidCall("standout", H.WSTANDOUT, self, args, kwargs); }

    /** {@code syncup()}, {@code syncdown()}, {@code cursyncup()}: void in the C code. */
    public static Object syncup(Object self, Object args, Object kwargs) { return voidCall("syncup", H.WSYNCUP, self, args, kwargs); }

    public static Object syncdown(Object self, Object args, Object kwargs) { return voidCall("syncdown", H.WSYNCDOWN, self, args, kwargs); }

    public static Object cursyncup(Object self, Object args, Object kwargs) { return voidCall("cursyncup", H.WCURSYNCUP, self, args, kwargs); }

    private static Object voidCall(String py, MethodHandle h, Object self, Object args, Object kwargs) {
        PosixCursesWindow.noArgs(py, args, kwargs);
        PosixCursesWindow.Win w = win(self);
        exec(self, w, (win, a) -> {
            h.invokeExact(win);
            return 0;
        });
        return null;
    }

    /** {@code bkgd(ch, attr=0, /)}: {@code wbkgd(win, ch | attr)}. */
    public static Object bkgd(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("bkgd", kwargs);
        PosixCursesWindow.Win w = win(self);
        List<Object> it = items(args);
        positional("bkgd", it.size(), 1, 2);
        long attr = it.size() > 1 ? PosixCursesArgs.cLong(it.get(1)) : 0L;
        int ch = PosixCursesArgs.chtype(w.encoding, it.get(0));
        int rc = exec(self, w, (win, a) -> (int) H.WBKGD.invokeExact(win, (int) (ch | attr)));
        return check(rc, "wbkgd", "bkgd", "bkgd");
    }

    /** {@code bkgdset(ch, attr=0, /)}: {@code wbkgdset} is void, so there is no error to report. */
    public static Object bkgdset(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("bkgdset", kwargs);
        PosixCursesWindow.Win w = win(self);
        List<Object> it = items(args);
        positional("bkgdset", it.size(), 1, 2);
        long attr = it.size() > 1 ? PosixCursesArgs.cLong(it.get(1)) : 0L;
        int ch = PosixCursesArgs.chtype(w.encoding, it.get(0));
        exec(self, w, (win, a) -> {
            H.WBKGDSET.invokeExact(win, (int) (ch | attr));
            return 0;
        });
        return null;
    }

    /** {@code getbkgd()}: the chtype as a non-negative int; 3.15 raises on {@code (chtype)ERR}. */
    public static Object getbkgd(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noArgs("getbkgd", args, kwargs);
        PosixCursesWindow.Win w = win(self);
        int rtn = exec(self, w, (win, a) -> (int) H.GETBKGD.invokeExact(win));
        if (rtn == ERR && v15()) throw PosixCursesModule.raiseErr("getbkgd", null);
        return Integer.toUnsignedLong(rtn);
    }

    /**
     * {@code chgat([y, x,] [n=-1,] attr)}: {@code wchgat} / {@code mvwchgat}, then {@code touchline(win, y, 1)}. 3.13 and
     * 3.14 touch the line whatever the change returned and ignore the touch's result; 3.15 reports a failed change first
     * (without touching) and then a failed touch.
     */
    public static Object chgat(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("chgat", kwargs);
        PosixCursesWindow.Win w = win(self);
        List<Object> it = items(args);
        boolean v13 = !LangVersion.atLeast(3, 14);
        int y = 0, x = 0, num = -1;
        long lattr;
        boolean xy = false;
        Object[] v;
        switch (it.size()) {
            case 1:
                v = PosixCursesArgs.parseTuple(it, "l;attr");
                lattr = l(v[0]);
                break;
            case 2:
                v = PosixCursesArgs.parseTuple(it, "il;n,attr");
                num = i(v[0]);
                lattr = l(v[1]);
                break;
            case 3:
                v = PosixCursesArgs.parseTuple(it, v13 ? "iil;int,int,attr" : "iil;y,x,attr");
                y = i(v[0]);
                x = i(v[1]);
                lattr = l(v[2]);
                xy = true;
                break;
            case 4:
                v = PosixCursesArgs.parseTuple(it, v13 ? "iiil;int,int,n,attr" : "iiil;y,x,n,attr");
                y = i(v[0]);
                x = i(v[1]);
                num = i(v[2]);
                lattr = l(v[3]);
                xy = true;
                break;
            default:
                throw new PyException("TypeError", v13 ? "chgat requires 1 to 4 arguments" : "_curses.window.chgat requires 1 to 4 arguments");
        }
        int attr = (int) lattr;
        short color = (short) ((attr & A_COLOR) >>> 8);
        attr &= A_ATTRIBUTES;
        int[] r = new int[2];
        lock();
        try {
            MemorySegment win = w.st.seg();
            int ty = y;
            if (xy) {
                r[0] = (int) H.MVWCHGAT.invokeExact(win, y, x, num, attr, color, MemorySegment.NULL);
            } else {
                ty = (int) H.GETCURY.invokeExact(win);
                r[0] = (int) H.WCHGAT.invokeExact(win, num, attr, color, MemorySegment.NULL);
            }
            if (!v15() || r[0] != ERR) r[1] = (int) H.WTOUCHLN.invokeExact(win, ty, 1, 1);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        if (r[0] == ERR) throw PosixCursesModule.raiseErr(xy ? "mvwchgat" : "wchgat", "chgat", "chgat");
        if (v15() && r[1] == ERR) throw PosixCursesModule.raiseErr("touchline", "chgat", "chgat");
        return null;
    }

    // ---- drawing ---------------------------------------------------------------------------------------------------

    /** {@code border(ls, rs, ts, bs, tl, tr, bl, br)}, each optional (0: the default); 3.15 checks {@code wborder}. */
    public static Object border(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("border", kwargs);
        PosixCursesWindow.Win w = win(self);
        List<Object> it = items(args);
        positional("border", it.size(), 0, 8);
        int[] ch = new int[8];
        for (int k = 0; k < it.size(); k++) ch[k] = PosixCursesArgs.chtype(w.encoding, it.get(k));
        int rc = exec(self, w, (win, a) -> (int) H.WBORDER.invokeExact(win, ch[0], ch[1], ch[2], ch[3], ch[4], ch[5], ch[6], ch[7]));
        if (v15()) check(rc, "wborder", "border", "border");
        return null;
    }

    /** {@code box([verch, horch])}: both or none; 3.15 checks the result. */
    public static Object box(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("box", kwargs);
        PosixCursesWindow.Win w = win(self);
        PosixCursesArgs.Group g = PosixCursesArgs.group(items(args), "_curses.window.box requires 0 to 2 arguments", ":box", "OO:box");
        int ch1 = 0, ch2 = 0;
        if (g.form() == 1) {
            ch1 = PosixCursesArgs.chtype(w.encoding, g.values()[0]);
            ch2 = PosixCursesArgs.chtype(w.encoding, g.values()[1]);
        }
        int c1 = ch1, c2 = ch2;
        int rc = exec(self, w, (win, a) -> (int) H.BOX.invokeExact(win, c1, c2));
        if (v15()) check(rc, "box");
        return null;
    }

    /** {@code hline([y, x,] ch, n, [attr])}. */
    public static Object hline(Object self, Object args, Object kwargs) { return line("hline", H.WHLINE, "whline", self, args, kwargs); }

    /** {@code vline([y, x,] ch, n, [attr])}. */
    public static Object vline(Object self, Object args, Object kwargs) { return line("vline", H.WVLINE, "wvline", self, args, kwargs); }

    private static Object line(String py, MethodHandle h, String c, Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw(py, kwargs);
        PosixCursesWindow.Win w = win(self);
        PosixCursesArgs.Group g = PosixCursesArgs.group(items(args), "_curses.window." + py + " requires 2 to 5 arguments",
            "Oi:" + py, "Oil:" + py, "iiOi:" + py, "iiOil:" + py);
        Object[] v = g.values();
        boolean xy = g.form() >= 2;
        int base = xy ? 2 : 0, n = i(v[base + 1]);
        long attr = (g.form() & 1) == 1 ? l(v[base + 2]) : 0L;
        int ch = PosixCursesArgs.chtype(w.encoding, v[base]);
        int y = xy ? i(v[0]) : 0, x = xy ? i(v[1]) : 0;
        int[] r = {0, 0};
        lock();
        try {
            MemorySegment win = w.st.seg();
            if (xy) r[0] = (int) H.WMOVE.invokeExact(win, y, x);
            if (r[0] != ERR) {
                // ncurses' whline / wvline compute the last cell as (short) (position + n - 1) without a range test: n < 0 at
                // column 0 records a changed range that corrupts the heap, and a huge n crashes (SIGSEGV). The line stops at the
                // window edge and n <= 0 draws nothing, so clamping n to [0, cells to the edge] gives the same result.
                int room = h == H.WHLINE ? (int) H.GETMAXX.invokeExact(win) - (int) H.GETCURX.invokeExact(win)
                    : (int) H.GETMAXY.invokeExact(win) - (int) H.GETCURY.invokeExact(win);
                r[1] = (int) h.invokeExact(win, ch | (int) attr, Math.max(0, Math.min(n, room)));
            }
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        if (r[0] == ERR) throw PosixCursesModule.raiseErr("wmove", py, "wmove");
        return check(r[1], c, py, py);
    }

    /** {@code echochar(ch, attr=0, /)}: {@code pechochar} for a pad, else {@code wechochar}. */
    public static Object echochar(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("echochar", kwargs);
        PosixCursesWindow.Win w = win(self);
        List<Object> it = items(args);
        positional("echochar", it.size(), 1, 2);
        long attr = it.size() > 1 ? PosixCursesArgs.cLong(it.get(1)) : 0L;
        int ch = PosixCursesArgs.chtype(w.encoding, it.get(0)) | (int) attr;
        boolean[] pad = new boolean[1];
        int rc = exec(self, w, (win, a) -> {
            pad[0] = (byte) H.IS_PAD.invokeExact(win) != 0;
            return pad[0] ? (int) H.PECHOCHAR.invokeExact(win, ch) : (int) H.WECHOCHAR.invokeExact(win, ch);
        });
        return check(rc, pad[0] ? "pechochar" : "wechochar", "echochar", "echochar");
    }

    // ---- editing ---------------------------------------------------------------------------------------------------

    /** {@code delch([y, x])}. */
    public static Object delch(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("delch", kwargs);
        PosixCursesWindow.Win w = win(self);
        PosixCursesArgs.Group g = PosixCursesArgs.group(items(args), "_curses.window.delch requires 0 to 2 arguments", ":delch", "ii:delch");
        boolean xy = g.form() == 1;
        int y = xy ? i(g.values()[0]) : 0, x = xy ? i(g.values()[1]) : 0;
        int rc = exec(self, w, (win, a) -> xy ? (int) H.MVWDELCH.invokeExact(win, y, x) : (int) H.WDELCH.invokeExact(win));
        String c = xy ? "mvwdelch" : "wdelch";
        return check(rc, c, "delch", c);
    }

    /** {@code deleteln()}: {@code wdeleteln}. */
    public static Object deleteln(Object self, Object args, Object kwargs) { return noArgErr("deleteln", H.WDELETELN, "wdeleteln", self, args, kwargs); }

    /** {@code insertln()}: {@code winsertln}. */
    public static Object insertln(Object self, Object args, Object kwargs) { return noArgErr("insertln", H.WINSERTLN, "winsertln", self, args, kwargs); }

    /** {@code insdelln(nlines)}: {@code winsdelln}. */
    public static Object insdelln(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("insdelln", kwargs);
        PosixCursesWindow.Win w = win(self);
        // winsdelln negates n and loops n times: INT_MIN crashes (SIGSEGV). Moving a whole window height or more clears
        // the same cells, so n is clamped to [-height, height].
        int n = i(PosixCursesArgs.parseTuple(items(args), "i;nlines")[0]);
        return check(exec(self, w, (win, a) -> (int) H.WINSDELLN.invokeExact(win, rows(win, n))), "winsdelln");
    }

    /** {@code insch([y, x,] ch, [attr])}: a byte above 127 that the locale decodes goes in as a wide character. */
    public static Object insch(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("insch", kwargs);
        PosixCursesWindow.Win w = win(self);
        PosixCursesArgs.Group g = PosixCursesArgs.group(items(args), "_curses.window.insch requires 1 to 4 arguments",
            "O:insch", "Ol:insch", "iiO:insch", "iiOl:insch");
        Object[] v = g.values();
        boolean xy = g.form() >= 2;
        int base = xy ? 2 : 0, y = xy ? i(v[0]) : 0, x = xy ? i(v[1]) : 0;
        long attr = (g.form() & 1) == 1 ? l(v[base + 1]) : 0L;
        int ch = PosixCursesArgs.chtype(w.encoding, v[base]);
        int full = ch | (int) attr;
        boolean new15 = v15();
        int[] r = new int[1];
        String[] name = new String[1];
        lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment win = w.st.seg();
            int wc = WEOF;
            if ((ch & A_CHARTEXT) > 127) wc = (int) Libc.BTOWC.invokeExact(ch & A_CHARTEXT);
            if (wc != WEOF) {
                int cattr = full & ~A_CHARTEXT;
                MemorySegment cc = a.allocate(PosixCursesWindow.CCHAR_SIZE);
                MemorySegment ws = a.allocate(JAVA_INT, 2);
                ws.setAtIndex(JAVA_INT, 0, wc);
                int set = (int) H.SETCCHAR.invokeExact(cc, ws, cattr, (short) ((cattr & A_COLOR) >>> 8), MemorySegment.NULL);
                if (set == ERR && new15) {
                    r[0] = ERR;
                    name[0] = "setcchar";
                } else {
                    r[0] = xy ? (int) H.MVWINS_WCH.invokeExact(win, y, x, cc) : (int) H.WINS_WCH.invokeExact(win, cc);
                    name[0] = xy ? "mvwins_wch" : "wins_wch";
                }
            } else {
                r[0] = xy ? (int) H.MVWINSCH.invokeExact(win, y, x, full) : (int) H.WINSCH.invokeExact(win, full);
                name[0] = xy ? "mvwwinsch" : "winsch";
            }
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        return check(r[0], name[0], "insch", "insch");
    }

    /** {@code insstr([y, x,] str, [attr])}. */
    public static Object insstr(Object self, Object args, Object kwargs) { return insert("insstr", false, self, args, kwargs); }

    /** {@code insnstr([y, x,] str, n, [attr])}. */
    public static Object insnstr(Object self, Object args, Object kwargs) { return insert("insnstr", true, self, args, kwargs); }

    /**
     * The shared body of {@code insstr} and {@code insnstr}: the string conversion, the attribute swap through {@code
     * getattrs} / {@code wattrset} (3.15 checks both {@code wattrset} calls; 3.13 / 3.14 ignore them) and the lane's names.
     */
    private static Object insert(String py, boolean counted, Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw(py, kwargs);
        PosixCursesWindow.Win w = win(self);
        PosixCursesArgs.Group g = counted
            ? PosixCursesArgs.group(items(args), "_curses.window.insnstr requires 2 to 5 arguments", "Oi:insnstr", "Oil:insnstr", "iiOi:insnstr", "iiOil:insnstr")
            : PosixCursesArgs.group(items(args), "_curses.window.insstr requires 1 to 4 arguments", "O:insstr", "Ol:insstr", "iiO:insstr", "iiOl:insstr");
        Object[] v = g.values();
        boolean xy = g.form() >= 2, useAttr = (g.form() & 1) == 1;
        int base = xy ? 2 : 0, y = xy ? i(v[0]) : 0, x = xy ? i(v[1]) : 0;
        int n = counted ? i(v[base + 1]) : 0;
        int attr = useAttr ? (int) l(v[base + (counted ? 2 : 1)]) : 0;
        PosixCursesArgs.Str s = PosixCursesArgs.string(v[base]);
        boolean wide = s.wide() != null, new15 = v15();
        int[] r = new int[1];
        String[] name = new String[1];
        lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment win = w.st.seg();
            int old = 0;
            boolean failed = false;
            if (useAttr) {
                old = (int) H.GETATTRS.invokeExact(win);
                int pre = (int) H.WATTRSET.invokeExact(win, attr);
                failed = pre == ERR && new15;
            }
            if (failed) {
                r[0] = ERR;
                name[0] = "wattrset";
            } else {
                MemorySegment p = wide ? PosixCursesNative.wide(a, s.wide()) : PosixCursesWindow.cBytes(a, s.bytes());
                r[0] = counted ? insN(win, xy, y, x, p, n, wide) : insS(win, xy, y, x, p, wide);
                name[0] = (xy ? "mvw" : "w") + (wide ? (counted ? "ins_nwstr" : "ins_wstr") : (counted ? "insnstr" : "insstr"));
                if (useAttr) {
                    int post = (int) H.WATTRSET.invokeExact(win, old);
                    if (new15 && r[0] != ERR) {
                        r[0] = post;
                        name[0] = "wattrset";
                    }
                }
            }
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        return check(r[0], name[0], py, wide ? (counted ? "insn_wstr" : "inswstr") : py);
    }

    private static int insS(MemorySegment win, boolean xy, int y, int x, MemorySegment p, boolean wide) throws Throwable {
        if (wide) return xy ? (int) H.MVWINS_WSTR.invokeExact(win, y, x, p) : (int) H.WINS_WSTR.invokeExact(win, p);
        return xy ? (int) H.MVWINSSTR.invokeExact(win, y, x, p) : (int) H.WINSSTR.invokeExact(win, p);
    }

    private static int insN(MemorySegment win, boolean xy, int y, int x, MemorySegment p, int n, boolean wide) throws Throwable {
        if (wide) return xy ? (int) H.MVWINS_NWSTR.invokeExact(win, y, x, p, n) : (int) H.WINS_NWSTR.invokeExact(win, p, n);
        return xy ? (int) H.MVWINSNSTR.invokeExact(win, y, x, p, n) : (int) H.WINSNSTR.invokeExact(win, p, n);
    }

    // ---- window flags ----------------------------------------------------------------------------------------------

    public static Object clearok(Object self, Object args, Object kwargs) { return flag("clearok", H.CLEAROK, self, args, kwargs); }

    public static Object idlok(Object self, Object args, Object kwargs) { return flag("idlok", H.IDLOK, self, args, kwargs); }

    public static Object leaveok(Object self, Object args, Object kwargs) { return flag("leaveok", H.LEAVEOK, self, args, kwargs); }

    public static Object scrollok(Object self, Object args, Object kwargs) { return flag("scrollok", H.SCROLLOK, self, args, kwargs); }

    public static Object syncok(Object self, Object args, Object kwargs) { return flag("syncok", H.SYNCOK, self, args, kwargs); }

    /** {@code idcok(flag)} and {@code immedok(flag)}: void in the C code. */
    public static Object idcok(Object self, Object args, Object kwargs) { return voidFlag("idcok", H.IDCOK, self, args, kwargs); }

    public static Object immedok(Object self, Object args, Object kwargs) { return voidFlag("immedok", H.IMMEDOK, self, args, kwargs); }

    private static byte flagArg(String py, Object args, Object kwargs) {
        PosixCursesWindow.noKw(py, kwargs);
        return (byte) (i(PosixCursesArgs.parseTuple(items(args), "i;True(1) or False(0)")[0]) != 0 ? 1 : 0);
    }

    private static Object flag(String py, MethodHandle h, Object self, Object args, Object kwargs) {
        PosixCursesWindow.Win w = win(self);
        byte b = flagArg(py, args, kwargs);
        return check(exec(self, w, (win, a) -> (int) h.invokeExact(win, b)), py);
    }

    private static Object voidFlag(String py, MethodHandle h, Object self, Object args, Object kwargs) {
        PosixCursesWindow.Win w = win(self);
        byte b = flagArg(py, args, kwargs);
        exec(self, w, (win, a) -> {
            h.invokeExact(win, b);
            return 0;
        });
        return null;
    }

    // ---- touch and redraw ------------------------------------------------------------------------------------------

    public static Object touchwin(Object self, Object args, Object kwargs) { return noArgErr("touchwin", H.TOUCHWIN, "touchwin", self, args, kwargs); }

    public static Object untouchwin(Object self, Object args, Object kwargs) { return noArgErr("untouchwin", H.UNTOUCHWIN, "untouchwin", self, args, kwargs); }

    public static Object redrawwin(Object self, Object args, Object kwargs) { return noArgErr("redrawwin", H.REDRAWWIN, "redrawwin", self, args, kwargs); }

    /** A METH_NOARGS method whose C function returns {@code OK} / {@code ERR}: {@code cFunc() returned ERR} on every lane. */
    private static Object noArgErr(String py, MethodHandle h, String c, Object self, Object args, Object kwargs) {
        PosixCursesWindow.noArgs(py, args, kwargs);
        PosixCursesWindow.Win w = win(self);
        return check(exec(self, w, (win, a) -> (int) h.invokeExact(win)), c);
    }

    /** {@code is_wintouched()}: a bool. */
    public static Object is_wintouched(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noArgs("is_wintouched", args, kwargs);
        PosixCursesWindow.Win w = win(self);
        return exec(self, w, (win, a) -> (byte) H.IS_WINTOUCHED.invokeExact(win) != 0 ? 1 : 0) != 0;
    }

    /** {@code is_linetouched(line)}: a bool; 3.13 / 3.14 raise TypeError for a line outside the window, 3.15 {@code error}. */
    public static Object is_linetouched(Object self, Object args, Object kwargs) {
        PosixCursesWindow.Win w = win(self);
        int line = PosixCursesArgs.asInt(one("is_linetouched", args, kwargs));
        // ncurses 6 tests (line > _maxy + 1 || line < 0), so line == height is accepted and reads false (measured on 3.13 to
        // 3.15, windows of 1, 3, 5 and 8 lines); the system library's bool return loses that ERR, so the test is made here
        // (height == _maxy + 1)
        int erg = exec(self, w, (win, a) -> line < 0 || line > (int) H.GETMAXY.invokeExact(win)
            ? ERR : (int) (byte) H.IS_LINETOUCHED.invokeExact(win, line));
        if (erg == ERR) {
            if (v15()) throw PosixCursesModule.raiseErr("is_linetouched", null);
            throw new PyException("TypeError", "is_linetouched: line number outside of boundaries");
        }
        return erg != 0;
    }

    /** {@code touchline(start, count, [changed])}: {@code touchline} (as {@code wtouchln(.., 1)}) or {@code wtouchln}. */
    public static Object touchline(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("touchline", kwargs);
        PosixCursesWindow.Win w = win(self);
        PosixCursesArgs.Group g = PosixCursesArgs.group(items(args), "_curses.window.touchline requires 2 to 3 arguments", "ii:touchline", "iiO:touchline");
        int start = i(g.values()[0]), count = i(g.values()[1]);
        boolean three = g.form() == 1;
        int changed = three && PyRuntime.truth(g.values()[2]) ? 1 : 0;
        int rc = exec(self, w, (win, a) -> (int) H.WTOUCHLN.invokeExact(win, start, count, three ? changed : 1));
        return check(rc, three ? "wtouchln" : "touchline", "touchline", "touchline");
    }

    /** {@code redrawln(beg, num, /)}: {@code wredrawln}. */
    public static Object redrawln(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("redrawln", kwargs);
        PosixCursesWindow.Win w = win(self);
        List<Object> it = items(args);
        positional("redrawln", it.size(), 2, 2);
        int beg = PosixCursesArgs.asInt(it.get(0)), num = PosixCursesArgs.asInt(it.get(1));
        return check(exec(self, w, (win, a) -> (int) H.WREDRAWLN.invokeExact(win, beg, num)), "wredrawln", "redrawln", "redrawln");
    }

    // ---- geometry and scrolling ------------------------------------------------------------------------------------

    public static Object mvwin(Object self, Object args, Object kwargs) { return twoInts("mvwin", "ii;y,x", H.MVWIN, "mvwin", self, args, kwargs); }

    public static Object mvderwin(Object self, Object args, Object kwargs) { return twoInts("mvderwin", "ii;y,x", H.MVDERWIN, "mvderwin", self, args, kwargs); }

    public static Object resize(Object self, Object args, Object kwargs) { return twoInts("resize", "ii;lines,columns", H.WRESIZE, "wresize", self, args, kwargs); }

    private static Object twoInts(String py, String format, MethodHandle h, String c, Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw(py, kwargs);
        PosixCursesWindow.Win w = win(self);
        Object[] v = PosixCursesArgs.parseTuple(items(args), format);
        int p = i(v[0]), q = i(v[1]);
        return check(exec(self, w, (win, a) -> (int) h.invokeExact(win, p, q)), c);
    }

    /** {@code scroll([lines])}: {@code scroll} or {@code wscrl}. */
    public static Object scroll(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("scroll", kwargs);
        PosixCursesWindow.Win w = win(self);
        PosixCursesArgs.Group g = PosixCursesArgs.group(items(args), "_curses.window.scroll requires 0 to 1 arguments", ":scroll", "i:scroll");
        boolean lines = g.form() == 1;
        // wscrl negates n (INT_MIN crashes with SIGSEGV); scrolling a window height or more clears the same cells (the
        // scrollok-off ERR is kept), so n is clamped to [-height, height]
        int n = lines ? i(g.values()[0]) : 0;
        int rc = exec(self, w, (win, a) -> lines ? (int) H.WSCRL.invokeExact(win, rows(win, n)) : (int) H.SCROLL.invokeExact(win));
        return check(rc, lines ? "wscrl" : "scroll", "scroll", "scroll");
    }

    /** {@code setscrreg(top, bottom, /)}: {@code wsetscrreg}. */
    public static Object setscrreg(Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw("setscrreg", kwargs);
        PosixCursesWindow.Win w = win(self);
        List<Object> it = items(args);
        positional("setscrreg", it.size(), 2, 2);
        int top = PosixCursesArgs.asInt(it.get(0)), bottom = PosixCursesArgs.asInt(it.get(1));
        return check(exec(self, w, (win, a) -> (int) H.WSETSCRREG.invokeExact(win, top, bottom)), "wsetscrreg", "setscrreg", "wsetscrreg");
    }

    // ---- copying ---------------------------------------------------------------------------------------------------

    /** {@code overlay(destwin, [sminrow, smincol, dminrow, dmincol, dmaxrow, dmaxcol])}. */
    public static Object overlay(Object self, Object args, Object kwargs) { return copy("overlay", true, self, args, kwargs); }

    /** {@code overwrite(destwin, [sminrow, smincol, dminrow, dmincol, dmaxrow, dmaxcol])}. */
    public static Object overwrite(Object self, Object args, Object kwargs) { return copy("overwrite", false, self, args, kwargs); }

    /** The {@code O!} unit with the window type: {@code overlay() argument 1 must be _curses.window, not T}. */
    private static PosixCursesWindow.Win destWin(String py, Object o) {
        try {
            return win(o);
        } catch (PyException e) {
            throw new PyException("TypeError", py + "() argument 1 must be _curses.window, not " + (o == null ? "None" : PyRuntime.typeName(o)));
        }
    }

    private static Object copy(String py, boolean over, Object self, Object args, Object kwargs) {
        PosixCursesWindow.noKw(py, kwargs);
        PosixCursesWindow.Win w = win(self);
        List<Object> it = items(args);
        int n = it.size();
        if (n != 1 && n != 7) throw new PyException("TypeError", "_curses.window." + py + " requires 1 to 7 arguments");
        PosixCursesWindow.Win d = destWin(py, it.get(0));
        int[] q = new int[6];
        if (n == 7) {
            Object[] v = PosixCursesArgs.parseTuple(it.subList(1, 7), "iiiiii:" + py);
            for (int k = 0; k < 6; k++) q[k] = i(v[k]);
        }
        boolean region = n == 7;
        int rc = exec(self, w, (win, a) -> {
            MemorySegment dw = d.st.seg();
            if (region) return (int) H.COPYWIN.invokeExact(win, dw, q[0], q[1], q[2], q[3], q[4], q[5], over ? 1 : 0);
            return over ? (int) H.OVERLAY.invokeExact(win, dw) : (int) H.OVERWRITE.invokeExact(win, dw);
        });
        Reference.reachabilityFence(it.get(0));
        if (region) return check(rc, "copywin", py, "copywin");
        return check(rc, py);
    }

    /**
     * {@code putwin(file)}: {@code putwin} into a {@code tmpfile()}, read back in {@code BUFSIZ} chunks and passed to
     * {@code file.write(bytes)} after the lock is released. The result is the last {@code write} result (None for no data).
     */
    public static Object putwin(Object self, Object args, Object kwargs) {
        Object file = one("putwin", args, kwargs);
        PosixCursesWindow.Win w = win(self);
        List<byte[]> chunks = new ArrayList<>();
        boolean failed = false;
        lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment cs = PosixNative.callState(a);
            MemorySegment fp = (MemorySegment) Libc.TMPFILE.invokeExact(cs);
            if (fp.address() == 0) throw PosixNative.osError(PosixNative.errno(cs), null);
            try {
                int fd = (int) Libc.FILENO.invokeExact(fp);
                int flags = (int) Libc.FCNTL.invokeExact(cs, fd, 1, 0);   // F_GETFD
                if (flags < 0 || (int) Libc.FCNTL.invokeExact(cs, fd, 2, flags | 1) < 0) {   // F_SETFD with FD_CLOEXEC
                    throw PosixNative.osError(PosixNative.errno(cs), null);
                }
                if ((int) H.PUTWIN.invokeExact(w.st.seg(), fp) == ERR) {
                    failed = true;
                } else {
                    int seek = (int) Libc.FSEEK.invokeExact(fp, 0L, 0);
                    MemorySegment buf = a.allocate(BUFSIZ);
                    while (seek == 0) {
                        long got = (long) Libc.FREAD.invokeExact(buf, 1L, (long) BUFSIZ, fp);
                        if (got <= 0) break;
                        chunks.add(buf.asSlice(0, got).toArray(JAVA_BYTE));
                    }
                }
            } finally {
                int closed = (int) Libc.FCLOSE.invokeExact(fp);
            }
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        if (failed) throw PosixCursesModule.raiseErr("putwin", null);
        Object res = null;
        for (byte[] c : chunks) res = PyRuntime.callMethod(file, "write", new Object[]{new PyBytes(c)});
        return res;
    }
}
