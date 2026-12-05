// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.math.BigInteger;
import java.util.List;
import java.util.Map;

/**
 * Colours, modes and the terminal functions of {@code _curses} (N6 curses plan 1.1, 3.1; ticket 6): the 55 module
 * functions that are neither screen functions ({@link PosixCursesScreen}), terminfo functions
 * ({@link PosixCursesModule}) nor input and mouse functions ({@link PosixCursesInput}); 54 on 3.13, which has no
 * {@code assume_default_colors}. Each is a port of its C function in {@code Modules/_cursesmodule.c}: the arguments are
 * converted first (so a {@code ValueError} of a colour converter appears even before {@code start_color}), then the
 * {@code initscr} / {@code start_color} checks, then the library call under {@link PosixCursesNative#LOCK}. No Python
 * code runs under the lock ({@code getwin} calls {@code file.read()} before taking it). The colour functions use the
 * extended entry points ({@code init_extended_pair} and friends), as CPython does when the library has them;
 * {@code has_extended_color_support()} is therefore the constant True.
 */
final class PosixCursesTerm {
    private PosixCursesTerm() {}

    private static final int ERR = -1;
    private static final BigInteger LONG_MIN = BigInteger.valueOf(Long.MIN_VALUE), LONG_MAX = BigInteger.valueOf(Long.MAX_VALUE);
    private static final String START_COLOR_DOC = "Initializes eight basic colors and global variables COLORS and COLOR_PAIRS.\n\n"
        + "Must be called if the programmer wants to use colors, and before any\n"
        + "other color manipulation routine is called.  It is good practice to call\n"
        + "this routine right after initscr().\n\n"
        + "It also restores the colors on the terminal to the values they had when\n"
        + "the terminal was just turned on.";

    private static PyModule module;

    /** The library functions of this ticket, resolved at their first call. */
    private static final class H {
        private static final FunctionDescriptor I0 = FunctionDescriptor.of(JAVA_INT);
        private static final FunctionDescriptor B0 = FunctionDescriptor.of(JAVA_BYTE);
        private static final FunctionDescriptor P0 = FunctionDescriptor.of(ADDRESS);
        private static final FunctionDescriptor V0 = FunctionDescriptor.ofVoid();
        private static final FunctionDescriptor I_I = FunctionDescriptor.of(JAVA_INT, JAVA_INT);
        private static final FunctionDescriptor I_II = FunctionDescriptor.of(JAVA_INT, JAVA_INT, JAVA_INT);
        private static final FunctionDescriptor I_III = FunctionDescriptor.of(JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT);
        private static final FunctionDescriptor I_IIII = FunctionDescriptor.of(JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT);

        private static PosixCursesNative.Fn f(String name, FunctionDescriptor d) { return new PosixCursesNative.Fn(name, d); }

        // mode functions, saved modes, beeps
        static final PosixCursesNative.Fn BAUDRATE = f("baudrate", I0), BEEP = f("beep", I0), FLASH = f("flash", I0);
        static final PosixCursesNative.Fn CBREAK = f("cbreak", I0), NOCBREAK = f("nocbreak", I0), RAW = f("raw", I0), NORAW = f("noraw", I0);
        static final PosixCursesNative.Fn ECHO = f("echo", I0), NOECHO = f("noecho", I0), NL = f("nl", I0), NONL = f("nonl", I0);
        static final PosixCursesNative.Fn DEF_PROG = f("def_prog_mode", I0), DEF_SHELL = f("def_shell_mode", I0);
        static final PosixCursesNative.Fn RESET_PROG = f("reset_prog_mode", I0), RESET_SHELL = f("reset_shell_mode", I0);
        static final PosixCursesNative.Fn SAVETTY = f("savetty", I0), RESETTY = f("resetty", I0), TERMATTRS = f("termattrs", I0);
        static final PosixCursesNative.Fn QIFLUSH = f("qiflush", V0), NOQIFLUSH = f("noqiflush", V0), FILTER = f("filter", V0);
        static final PosixCursesNative.Fn HAS_COLORS = f("has_colors", B0), CAN_CHANGE = f("can_change_color", B0);
        static final PosixCursesNative.Fn HAS_IC = f("has_ic", B0), HAS_IL = f("has_il", B0);
        static final PosixCursesNative.Fn ERASECHAR = f("erasechar", B0), KILLCHAR = f("killchar", B0);
        static final PosixCursesNative.Fn LONGNAME = f("longname", P0), TERMNAME = f("termname", P0);
        static final PosixCursesNative.Fn CURS_SET = f("curs_set", I_I), DELAY_OUTPUT = f("delay_output", I_I);
        static final PosixCursesNative.Fn SET_ESCDELAY = f("set_escdelay", I_I), SET_TABSIZE = f("set_tabsize", I_I);
        static final PosixCursesNative.Fn RESIZE_TERM = f("resize_term", I_II), RESIZETERM = f("resizeterm", I_II);
        static final PosixCursesNative.Fn IS_TERM_RESIZED = f("is_term_resized", FunctionDescriptor.of(JAVA_BYTE, JAVA_INT, JAVA_INT));
        static final PosixCursesNative.Fn USE_ENV = f("use_env", FunctionDescriptor.ofVoid(JAVA_BYTE));
        static final PosixCursesNative.Fn INTRFLUSH = f("intrflush", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_BYTE));
        static final PosixCursesNative.Fn META = f("meta", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_BYTE));
        // colours
        static final PosixCursesNative.Fn START_COLOR = f("start_color", I0), USE_DEFAULT = f("use_default_colors", I0);
        static final PosixCursesNative.Fn ASSUME_DEFAULT = f("assume_default_colors", I_II);
        static final PosixCursesNative.Fn INIT_EXT_COLOR = f("init_extended_color", I_IIII), INIT_EXT_PAIR = f("init_extended_pair", I_III);
        static final PosixCursesNative.Fn EXT_COLOR_CONTENT = f("extended_color_content",
            FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, ADDRESS, ADDRESS));
        static final PosixCursesNative.Fn EXT_PAIR_CONTENT = f("extended_pair_content",
            FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, ADDRESS));
        // the virtual screen cursor (getsyx / setsyx are macros over newscr)
        static final PosixCursesNative.Fn IS_LEAVEOK = f("is_leaveok", FunctionDescriptor.of(JAVA_BYTE, ADDRESS));
        static final PosixCursesNative.Fn LEAVEOK = f("leaveok", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_BYTE));
        static final PosixCursesNative.Fn WMOVE = f("wmove", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT));
        static final PosixCursesNative.Fn GETCURY = f("getcury", FunctionDescriptor.of(JAVA_INT, ADDRESS));
        static final PosixCursesNative.Fn GETCURX = f("getcurx", FunctionDescriptor.of(JAVA_INT, ADDRESS));
        static final PosixCursesNative.Fn GETWIN = f("getwin", FunctionDescriptor.of(ADDRESS, ADDRESS));
    }

    /** libc functions of {@code getwin}. */
    private static final class Libc {
        static final MethodHandle TMPFILE = PosixNative.fn("tmpfile", FunctionDescriptor.of(ADDRESS));
        static final MethodHandle FILENO = PosixNative.fnNoCapture("fileno", FunctionDescriptor.of(JAVA_INT, ADDRESS));
        static final MethodHandle FCNTL = PosixNative.fn("fcntl", FunctionDescriptor.of(JAVA_INT, JAVA_INT, JAVA_INT, JAVA_INT),
            Linker.Option.firstVariadicArg(2));
        static final MethodHandle FWRITE = PosixNative.fn("fwrite", FunctionDescriptor.of(JAVA_LONG, ADDRESS, JAVA_LONG, JAVA_LONG, ADDRESS));
        static final MethodHandle FSEEK = PosixNative.fnNoCapture("fseek", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_LONG, JAVA_INT));
        static final MethodHandle FCLOSE = PosixNative.fnNoCapture("fclose", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    }

    // ---- registration -----------------------------------------------------------------------------------------------

    /** Adds this ticket's functions to {@code m}; the window type has no method of this ticket. */
    static void install(PyModule m, PyClass window) {
        module = m;
        installModes(m);
        installQueries(m);
        installColors(m);
        installTerminal(m);
    }

    private static NativeFunction function(PyModule m, String name, NativeFunction.Body body) {
        NativeFunction nf = new NativeFunction(name, body);
        nf.attrs.put("__module__", "_curses");
        nf.attrs.put("__self__", m);
        m.attrs.put(name, nf);
        return nf;
    }

    private static void installModes(PyModule m) {
        flagFunction(m, "cbreak", H.CBREAK, H.NOCBREAK, true);
        flagFunction(m, "raw", H.RAW, H.NORAW, true);
        flagFunction(m, "echo", H.ECHO, H.NOECHO, false);
        flagFunction(m, "nl", H.NL, H.NONL, false);
        checked(m, "nocbreak", H.NOCBREAK, true);
        checked(m, "noraw", H.NORAW, true);
        checked(m, "noecho", H.NOECHO, false);
        checked(m, "nonl", H.NONL, false);
        checked(m, "beep", H.BEEP, false);
        checked(m, "flash", H.FLASH, false);
        checked(m, "def_prog_mode", H.DEF_PROG, false);
        checked(m, "def_shell_mode", H.DEF_SHELL, false);
        checked(m, "reset_prog_mode", H.RESET_PROG, false);
        checked(m, "reset_shell_mode", H.RESET_SHELL, false);
        checked(m, "savetty", H.SAVETTY, false);
        checked(m, "resetty", H.RESETTY, false);
        function(m, "qiflush", PosixCursesTerm::qiflush);
        function(m, "noqiflush", (a, k) -> voidCall("noqiflush", a, k, H.NOQIFLUSH));
        function(m, "filter", (a, k) -> {
            noArgs("filter", a, k);
            callVoid(H.FILTER);
            return null;
        });
        function(m, "intrflush", PosixCursesTerm::intrflush);
        function(m, "meta", PosixCursesTerm::meta);
        function(m, "curs_set", PosixCursesTerm::cursSet);
        function(m, "use_env", PosixCursesTerm::useEnv);
    }

    private static void installQueries(PyModule m) {
        boolFunction(m, "has_colors", H.HAS_COLORS);
        boolFunction(m, "can_change_color", H.CAN_CHANGE);
        boolFunction(m, "has_ic", H.HAS_IC);
        boolFunction(m, "has_il", H.HAS_IL);
        stringFunction(m, "longname", H.LONGNAME);
        stringFunction(m, "termname", H.TERMNAME);
        function(m, "baudrate", PosixCursesTerm::baudrate);
        function(m, "termattrs", PosixCursesTerm::termattrs);
        function(m, "erasechar", (a, k) -> charOf("erasechar", a, k, H.ERASECHAR, true));
        function(m, "killchar", (a, k) -> charOf("killchar", a, k, H.KILLCHAR, false));
        function(m, "has_extended_color_support", (a, k) -> {
            noArgs("has_extended_color_support", a, k);
            return Boolean.TRUE;
        });
    }

    private static void installColors(PyModule m) {
        function(m, "start_color", PosixCursesTerm::startColor).attrs.put("__doc__", START_COLOR_DOC);
        function(m, "color_pair", PosixCursesTerm::colorPair);
        function(m, "pair_number", PosixCursesTerm::pairNumber);
        function(m, "color_content", PosixCursesTerm::colorContent);
        function(m, "pair_content", PosixCursesTerm::pairContent);
        function(m, "init_color", PosixCursesTerm::initColor);
        function(m, "init_pair", PosixCursesTerm::initPair);
        function(m, "use_default_colors", PosixCursesTerm::useDefaultColors);
        if (LangVersion.atLeast(3, 14)) function(m, "assume_default_colors", PosixCursesTerm::assumeDefaultColors);
    }

    private static void installTerminal(PyModule m) {
        function(m, "napms", PosixCursesTerm::napms);
        function(m, "delay_output", PosixCursesTerm::delayOutput);
        function(m, "getsyx", PosixCursesTerm::getsyx);
        function(m, "setsyx", PosixCursesTerm::setsyx);
        function(m, "get_escdelay", (a, k) -> {
            noArgs("get_escdelay", a, k);
            return (long) PosixCursesNative.intGlobal("ESCDELAY");
        });
        function(m, "set_escdelay", (a, k) -> positive("set_escdelay", "ms", a, k, H.SET_ESCDELAY));
        function(m, "get_tabsize", PosixCursesTerm::getTabsize);
        function(m, "set_tabsize", PosixCursesTerm::setTabsize);
        function(m, "is_term_resized", PosixCursesTerm::isTermResized);
        function(m, "resize_term", (a, k) -> resize("resize_term", a, k, H.RESIZE_TERM));
        function(m, "resizeterm", (a, k) -> resize("resizeterm", a, k, H.RESIZETERM));
        function(m, "getwin", PosixCursesTerm::getwin);
    }

    // ---- argument helpers -------------------------------------------------------------------------------------------

    /** A METH_NOARGS module function: {@code _curses.name() takes no keyword arguments} / {@code takes no arguments (N given)}. */
    private static void noArgs(String name, List<Object> args, Map<Object, Object> kwargs) {
        PosixCursesArgs.noKwargs("_curses." + name, kwargs);
        if (!args.isEmpty()) throw new PyException("TypeError", "_curses." + name + "() takes no arguments (" + args.size() + " given)");
    }

    /** {@code _PyArg_CheckPositional(name, nargs, n, n)} of a METH_FASTCALL function, after the keyword check. */
    private static void exactly(String name, List<Object> args, Map<Object, Object> kwargs, int n) {
        PosixCursesArgs.noKwargs("_curses." + name, kwargs);
        if (args.size() != n) {
            throw new PyException("TypeError", name + " expected " + n + " argument" + (n == 1 ? "" : "s") + ", got " + args.size());
        }
    }

    /** The optional {@code flag: bool = True} of {@code cbreak}, {@code echo}, {@code nl}, {@code raw}, {@code qiflush}. */
    private static boolean optionalFlag(String name, List<Object> args, Map<Object, Object> kwargs) {
        PosixCursesArgs.noKwargs("_curses." + name, kwargs);
        if (args.size() > 1) throw new PyException("TypeError", name + " expected at most 1 argument, got " + args.size());
        return args.isEmpty() || PyRuntime.truth(args.get(0));
    }

    /** {@code PyLong_AsLongAndOverflow}: {overflow sign, value}; the value is -1 when it overflowed. */
    private static long[] asLong(Object o) {
        BigInteger v = BuiltinsExtra.rangeIndex(o);
        if (v.compareTo(LONG_MAX) > 0) return new long[]{1, -1};
        if (v.compareTo(LONG_MIN) < 0) return new long[]{-1, -1};
        return new long[]{0, v.longValue()};
    }

    /** {@code color_allow_default_converter}: -1 is a colour number; above {@code COLORS - 1} is a ValueError. */
    private static int colorAllowDefault(Object o) {
        long[] v = asLong(o);
        int colors = PosixCursesNative.intGlobal("COLORS");
        if (v[0] > 0 || v[1] >= colors) {
            throw new PyException("ValueError", "Color number is greater than COLORS-1 (" + (colors - 1) + ").");
        }
        return v[0] < 0 || v[1] < 0 ? -1 : (int) v[1];
    }

    /** {@code color_converter}: as above, and -1 is refused. */
    private static int color(Object o) {
        int c = colorAllowDefault(o);
        if (c < 0) throw new PyException("ValueError", "Color number is less than 0.");
        return c;
    }

    /** {@code pair_converter} (the extended-colour branch): up to {@code INT_MAX}. */
    private static int pair(Object o) {
        long[] v = asLong(o);
        if (v[0] > 0 || v[1] > Integer.MAX_VALUE) {
            throw new PyException("ValueError", "Color pair is greater than maximum (" + Integer.MAX_VALUE + ").");
        }
        if (v[0] < 0 || v[1] < 0) throw new PyException("ValueError", "Color pair is less than 0.");
        return (int) v[1];
    }

    /** {@code component_converter}: 0 to 1000. */
    private static int component(Object o) {
        long[] v = asLong(o);
        if (v[0] > 0 || v[1] > 1000) throw new PyException("ValueError", "Color component is greater than 1000");
        if (v[0] < 0 || v[1] < 0) throw new PyException("ValueError", "Color component is less than 0");
        return (int) v[1];
    }

    // ---- calls under the lock ---------------------------------------------------------------------------------------

    private static int callInt(PosixCursesNative.Fn f) {
        PosixCursesNative.LOCK.lock();
        try {
            return (int) f.get().invokeExact();
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    private static byte callByte(PosixCursesNative.Fn f) {
        PosixCursesNative.LOCK.lock();
        try {
            return (byte) f.get().invokeExact();
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    private static MemorySegment callPtr(PosixCursesNative.Fn f) {
        PosixCursesNative.LOCK.lock();
        try {
            return (MemorySegment) f.get().invokeExact();
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    private static void callVoid(PosixCursesNative.Fn f) {
        PosixCursesNative.LOCK.lock();
        try {
            f.get().invokeExact();
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    private static int callInt1(PosixCursesNative.Fn f, int a) {
        PosixCursesNative.LOCK.lock();
        try {
            return (int) f.get().invokeExact(a);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    private static int callInt2(PosixCursesNative.Fn f, int a, int b) {
        PosixCursesNative.LOCK.lock();
        try {
            return (int) f.get().invokeExact(a, b);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    /** {@code f(WINDOW *, bool)}: {@code intrflush(NULL, flag)} or {@code meta(stdscr, flag)}. */
    private static int callWinFlag(PosixCursesNative.Fn f, MemorySegment win, boolean flag) {
        PosixCursesNative.LOCK.lock();
        try {
            return (int) f.get().invokeExact(win, (byte) (flag ? 1 : 0));
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    // ---- families of functions --------------------------------------------------------------------------------------

    /** {@code NoArgNoReturnFunctionBody(X)}: {@code initscr} check, {@code X()}, {@code X() returned ERR}. */
    private static void checked(PyModule m, String name, PosixCursesNative.Fn f, boolean leavesHalfdelay) {
        function(m, name, (a, k) -> {
            noArgs(name, a, k);
            PosixCursesModule.requireInitscr();
            if (callInt(f) == ERR) throw PosixCursesModule.raiseErr(name, null);
            if (leavesHalfdelay) PosixCursesNative.halfdelayTenths = 0;
            return null;
        });
    }

    /**
     * {@code NoArgOrFlagNoReturnFunctionBody(X, flag)}: {@code X()} or {@code noX()}. 3.15 words an error as
     * {@code noX() (called by X()) returned ERR}; 3.13 and 3.14 name {@code X} whichever was called.
     */
    private static void flagFunction(PyModule m, String name, PosixCursesNative.Fn on, PosixCursesNative.Fn off, boolean leavesHalfdelay) {
        function(m, name, (a, k) -> {
            boolean flag = optionalFlag(name, a, k);
            PosixCursesModule.requireInitscr();
            if (callInt(flag ? on : off) == ERR) throw PosixCursesModule.raiseErr(flag ? name : "no" + name, name, name);
            if (leavesHalfdelay) PosixCursesNative.halfdelayTenths = 0;
            return null;
        });
    }

    /** {@code NoArgTrueFalseFunctionBody(X)}. */
    private static void boolFunction(PyModule m, String name, PosixCursesNative.Fn f) {
        function(m, name, (a, k) -> {
            noArgs(name, a, k);
            PosixCursesModule.requireInitscr();
            return callByte(f) != 0;
        });
    }

    /** {@code NoArgReturnStringFunctionBody(X)}: bytes, or {@code X() returned NULL}. */
    private static void stringFunction(PyModule m, String name, PosixCursesNative.Fn f) {
        function(m, name, (a, k) -> {
            noArgs(name, a, k);
            PosixCursesModule.requireInitscr();
            byte[] s = PosixCursesNative.cbytes(callPtr(f));
            if (s == null) throw PosixCursesModule.nullErr(name, null);
            return new PyBytes(s);
        });
    }

    /** {@code NoArgNoReturnVoidFunctionBody(X)}. */
    private static Object voidCall(String name, List<Object> args, Map<Object, Object> kwargs, PosixCursesNative.Fn f) {
        noArgs(name, args, kwargs);
        PosixCursesModule.requireInitscr();
        callVoid(f);
        return null;
    }

    /** {@code erasechar()} (initscr first) and {@code killchar()} (no check, as in C): one byte. */
    private static Object charOf(String name, List<Object> args, Map<Object, Object> kwargs, PosixCursesNative.Fn f, boolean needsInit) {
        noArgs(name, args, kwargs);
        if (needsInit) PosixCursesModule.requireInitscr();
        return new PyBytes(new byte[]{callByte(f)});
    }

    /** {@code set_escdelay(ms)} / {@code set_tabsize(size)}: an int that must be above zero, no other precondition. */
    private static Object positive(String name, String what, List<Object> args, Map<Object, Object> kwargs, PosixCursesNative.Fn f) {
        int v = PosixCursesArgs.asInt(PosixCursesArgs.one("_curses." + name, args, kwargs));
        if (v <= 0) throw new PyException("ValueError", what + " must be > 0");
        if (callInt1(f, v) == ERR) throw PosixCursesModule.raiseErr(name, null);
        return null;
    }

    /** What a tab size is replaced by when ncurses would crash on it. ncurses' tab expansion keeps the column in a short
     *  ({@code (short) size}); a negative short (bit 15 of the size set) makes the column negative, and a tab output, then
     *  a refresh, gives SIGSEGV in {@code wnoutrefresh} (CPython dies the same way). Every other size reaches ncurses
     *  unchanged: 65536 casts to 0 and behaves as ncurses does. */
    private static final int TABSIZE_LIMIT = 32767;
    private static volatile int tabsizeRequested = -1;

    /** {@code set_tabsize(size)}: a size with bit 15 set acts as {@link #TABSIZE_LIMIT} (a tab stop beyond every window
     *  column) and {@code get_tabsize()} still returns the size asked for. */
    private static Object setTabsize(List<Object> args, Map<Object, Object> kwargs) {
        int v = PosixCursesArgs.asInt(PosixCursesArgs.one("_curses.set_tabsize", args, kwargs));
        if (v <= 0) throw new PyException("ValueError", "size must be > 0");
        if (callInt1(H.SET_TABSIZE, (v & 0x8000) != 0 ? TABSIZE_LIMIT : v) == ERR) throw PosixCursesModule.raiseErr("set_tabsize", null);
        tabsizeRequested = v;
        return null;
    }

    private static Object getTabsize(List<Object> args, Map<Object, Object> kwargs) {
        noArgs("get_tabsize", args, kwargs);
        long lib = PosixCursesNative.intGlobal("TABSIZE");
        int asked = tabsizeRequested;
        return (asked & 0x8000) != 0 && lib == TABSIZE_LIMIT ? (long) asked : lib;
    }

    // ---- modes ------------------------------------------------------------------------------------------------------

    private static Object qiflush(List<Object> args, Map<Object, Object> kwargs) {
        boolean flag = optionalFlag("qiflush", args, kwargs);
        PosixCursesModule.requireInitscr();
        callVoid(flag ? H.QIFLUSH : H.NOQIFLUSH);
        return null;
    }

    private static MemorySegment stdscr() { return PosixCursesNative.data("stdscr", ADDRESS.byteSize()).get(ADDRESS, 0); }

    private static Object intrflush(List<Object> args, Map<Object, Object> kwargs) {
        boolean flag = PyRuntime.truth(PosixCursesArgs.one("_curses.intrflush", args, kwargs));
        PosixCursesModule.requireInitscr();
        if (callWinFlag(H.INTRFLUSH, MemorySegment.NULL, flag) == ERR) throw PosixCursesModule.raiseErr("intrflush", null);
        return null;
    }

    private static Object meta(List<Object> args, Map<Object, Object> kwargs) {
        boolean flag = PyRuntime.truth(PosixCursesArgs.one("_curses.meta", args, kwargs));
        PosixCursesModule.requireInitscr();
        if (callWinFlag(H.META, stdscr(), flag) == ERR) throw PosixCursesModule.raiseErr("meta", null);
        return null;
    }

    private static Object cursSet(List<Object> args, Map<Object, Object> kwargs) {
        int visibility = PosixCursesArgs.asInt(PosixCursesArgs.one("_curses.curs_set", args, kwargs));
        PosixCursesModule.requireInitscr();
        int erg = callInt1(H.CURS_SET, visibility);
        if (erg == ERR) throw PosixCursesModule.raiseErr("curs_set", null);
        return (long) erg;
    }

    private static Object useEnv(List<Object> args, Map<Object, Object> kwargs) {
        boolean flag = PyRuntime.truth(PosixCursesArgs.one("_curses.use_env", args, kwargs));
        PosixCursesNative.LOCK.lock();
        try {
            H.USE_ENV.get().invokeExact((byte) (flag ? 1 : 0));
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        return null;
    }

    // ---- queries ----------------------------------------------------------------------------------------------------

    /** {@code baudrate()}: 3.15 raises on {@code ERR}; 3.13 and 3.14 return the value as is. */
    private static Object baudrate(List<Object> args, Map<Object, Object> kwargs) {
        noArgs("baudrate", args, kwargs);
        PosixCursesModule.requireInitscr();
        int rtn = callInt(H.BAUDRATE);
        if (rtn == ERR && LangVersion.atLeast(3, 15)) throw PosixCursesModule.raiseErr("baudrate", null);
        return (long) rtn;
    }

    /** {@code termattrs()}: a signed {@code int} with an {@code ERR} check on 3.15, the unsigned {@code chtype} before. */
    private static Object termattrs(List<Object> args, Map<Object, Object> kwargs) {
        noArgs("termattrs", args, kwargs);
        PosixCursesModule.requireInitscr();
        int rtn = callInt(H.TERMATTRS);
        if (LangVersion.atLeast(3, 15)) {
            if (rtn == ERR) throw PosixCursesModule.raiseErr("termattrs", null);
            return (long) rtn;
        }
        return Integer.toUnsignedLong(rtn);
    }

    // ---- colours ----------------------------------------------------------------------------------------------------

    private static Object startColor(List<Object> args, Map<Object, Object> kwargs) {
        noArgs("start_color", args, kwargs);
        PosixCursesModule.requireInitscr();
        if (callInt(H.START_COLOR) == ERR) throw PosixCursesModule.raiseErr("start_color", null);
        PosixCursesNative.startColorCalled = true;
        module.attrs.put("COLORS", (long) PosixCursesNative.intGlobal("COLORS"));
        module.attrs.put("COLOR_PAIRS", (long) PosixCursesNative.intGlobal("COLOR_PAIRS"));
        return null;
    }

    /** {@code color_pair(pair_number)}: {@code COLOR_PAIR(n)}, {@code (n << 8) & A_COLOR}. */
    private static Object colorPair(List<Object> args, Map<Object, Object> kwargs) {
        int n = PosixCursesArgs.asInt(PosixCursesArgs.one("_curses.color_pair", args, kwargs));
        PosixCursesModule.requireInitscr();
        PosixCursesModule.requireStartColor();
        return (long) ((n << 8) & 0xff00);
    }

    /** {@code pair_number(attr)}: {@code PAIR_NUMBER(a)}, {@code (a & A_COLOR) >> 8}. */
    private static Object pairNumber(List<Object> args, Map<Object, Object> kwargs) {
        int attr = PosixCursesArgs.asInt(PosixCursesArgs.one("_curses.pair_number", args, kwargs));
        PosixCursesModule.requireInitscr();
        PosixCursesModule.requireStartColor();
        return (long) ((attr & 0xff00) >> 8);
    }

    private static Object colorContent(List<Object> args, Map<Object, Object> kwargs) {
        int color = color(PosixCursesArgs.one("_curses.color_content", args, kwargs));
        PosixCursesModule.requireInitscr();
        PosixCursesModule.requireStartColor();
        int rc;
        long r, g, b;
        PosixCursesNative.LOCK.lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment out = a.allocate(JAVA_INT, 3);
            rc = (int) H.EXT_COLOR_CONTENT.get().invokeExact(color, out, out.asSlice(4), out.asSlice(8));
            r = out.getAtIndex(JAVA_INT, 0);
            g = out.getAtIndex(JAVA_INT, 1);
            b = out.getAtIndex(JAVA_INT, 2);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (rc == ERR) throw PosixCursesModule.raiseErr("extended_color_content", "color_content", "extended_color_content");
        return NativeTypes.tuple(r, g, b);
    }

    private static Object pairContent(List<Object> args, Map<Object, Object> kwargs) {
        int pair = pair(PosixCursesArgs.one("_curses.pair_content", args, kwargs));
        PosixCursesModule.requireInitscr();
        PosixCursesModule.requireStartColor();
        int rc;
        long f, b;
        PosixCursesNative.LOCK.lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment out = a.allocate(JAVA_INT, 2);
            rc = (int) H.EXT_PAIR_CONTENT.get().invokeExact(pair, out, out.asSlice(4));
            f = out.getAtIndex(JAVA_INT, 0);
            b = out.getAtIndex(JAVA_INT, 1);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (rc == ERR) throw pairError(pair, "extended_pair_content", "pair_content");
        return NativeTypes.tuple(f, b);
    }

    /** The error of {@code init_pair} and {@code pair_content}: past {@code COLOR_PAIRS} a ValueError, else the library's ERR. */
    private static PyException pairError(int pair, String cFunc, String pyFunc) {
        int pairs = PosixCursesNative.intGlobal("COLOR_PAIRS");
        if (pair >= pairs) return new PyException("ValueError", "Color pair is greater than COLOR_PAIRS-1 (" + (pairs - 1) + ").");
        return PosixCursesModule.raiseErr(cFunc, pyFunc, cFunc);
    }

    private static Object initColor(List<Object> args, Map<Object, Object> kwargs) {
        exactly("init_color", args, kwargs, 4);
        int color = color(args.get(0)), r = component(args.get(1)), g = component(args.get(2)), b = component(args.get(3));
        PosixCursesModule.requireInitscr();
        PosixCursesModule.requireStartColor();
        int rc;
        PosixCursesNative.LOCK.lock();
        try {
            rc = (int) H.INIT_EXT_COLOR.get().invokeExact(color, r, g, b);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (rc == ERR) throw PosixCursesModule.raiseErr("init_extended_color", null);
        return null;
    }

    private static Object initPair(List<Object> args, Map<Object, Object> kwargs) {
        exactly("init_pair", args, kwargs, 3);
        int pair = pair(args.get(0)), fg = colorAllowDefault(args.get(1)), bg = colorAllowDefault(args.get(2));
        PosixCursesModule.requireInitscr();
        PosixCursesModule.requireStartColor();
        int rc;
        PosixCursesNative.LOCK.lock();
        try {
            rc = (int) H.INIT_EXT_PAIR.get().invokeExact(pair, fg, bg);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (rc == ERR) throw pairError(pair, "init_extended_pair", "init_pair");
        return null;
    }

    private static Object useDefaultColors(List<Object> args, Map<Object, Object> kwargs) {
        noArgs("use_default_colors", args, kwargs);
        PosixCursesModule.requireInitscr();
        PosixCursesModule.requireStartColor();
        if (callInt(H.USE_DEFAULT) == ERR) throw PosixCursesModule.raiseErr("use_default_colors", null);
        return null;
    }

    private static Object assumeDefaultColors(List<Object> args, Map<Object, Object> kwargs) {
        exactly("assume_default_colors", args, kwargs, 2);
        int fg = PosixCursesArgs.asInt(args.get(0)), bg = PosixCursesArgs.asInt(args.get(1));
        PosixCursesModule.requireInitscr();
        PosixCursesModule.requireStartColor();
        if (callInt2(H.ASSUME_DEFAULT, fg, bg) == ERR) throw PosixCursesModule.raiseErr("assume_default_colors", null);
        return null;
    }

    // ---- delays, the virtual cursor, sizes --------------------------------------------------------------------------

    /**
     * {@code napms(ms)}: the sleep runs outside the lock, through the signal module's interruptible sleep, so a signal
     * handler runs during it and a handler that raises propagates. {@code ms <= 0} returns at once, as the library does.
     */
    private static Object napms(List<Object> args, Map<Object, Object> kwargs) {
        int ms = PosixCursesArgs.asInt(PosixCursesArgs.one("_curses.napms", args, kwargs));
        PosixCursesModule.requireInitscr();
        if (ms > 0) SignalModule.sleep(ms * 1_000_000L);
        return 0L;
    }

    private static Object delayOutput(List<Object> args, Map<Object, Object> kwargs) {
        int ms = PosixCursesArgs.asInt(PosixCursesArgs.one("_curses.delay_output", args, kwargs));
        PosixCursesModule.requireInitscr();
        if (callInt1(H.DELAY_OUTPUT, ms) == ERR) throw PosixCursesModule.raiseErr("delay_output", null);
        return null;
    }

    private static MemorySegment newscr() { return PosixCursesNative.data("newscr", ADDRESS.byteSize()).get(ADDRESS, 0); }

    /** {@code getsyx()}: the {@code getsyx(y, x)} macro: (0, 0) without {@code newscr}, (-1, -1) with leaveok, else its cursor. */
    private static Object getsyx(List<Object> args, Map<Object, Object> kwargs) {
        noArgs("getsyx", args, kwargs);
        PosixCursesModule.requireInitscr();
        int y = 0, x = 0;
        PosixCursesNative.LOCK.lock();
        try {
            MemorySegment ns = newscr();
            if (ns.address() != 0) {
                if ((byte) H.IS_LEAVEOK.get().invokeExact(ns) != 0) {
                    y = -1;
                    x = -1;
                } else {
                    y = (int) H.GETCURY.get().invokeExact(ns);
                    x = (int) H.GETCURX.get().invokeExact(ns);
                }
            }
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        return NativeTypes.tuple((long) y, (long) x);
    }

    /** {@code setsyx(y, x)}: the macro: (-1, -1) sets leaveok, anything else clears it and moves {@code newscr}'s cursor. */
    private static Object setsyx(List<Object> args, Map<Object, Object> kwargs) {
        exactly("setsyx", args, kwargs, 2);
        int y = PosixCursesArgs.asInt(args.get(0)), x = PosixCursesArgs.asInt(args.get(1));
        PosixCursesModule.requireInitscr();
        PosixCursesNative.LOCK.lock();
        try {
            MemorySegment ns = newscr();
            if (ns.address() != 0) {
                if (y == -1 && x == -1) {
                    int rc = (int) H.LEAVEOK.get().invokeExact(ns, (byte) 1);
                } else {
                    int rc = (int) H.LEAVEOK.get().invokeExact(ns, (byte) 0);
                    int moved = (int) H.WMOVE.get().invokeExact(ns, y, x);
                }
            }
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        return null;
    }

    private static Object isTermResized(List<Object> args, Map<Object, Object> kwargs) {
        exactly("is_term_resized", args, kwargs, 2);
        int lines = PosixCursesArgs.asInt(args.get(0)), cols = PosixCursesArgs.asInt(args.get(1));
        PosixCursesModule.requireInitscr();
        PosixCursesNative.LOCK.lock();
        try {
            return (byte) H.IS_TERM_RESIZED.get().invokeExact(lines, cols) != 0;
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    /** {@code resize_term(nlines, ncols)} and {@code resizeterm(...)} (clinic {@code short}s), then {@code LINES} / {@code COLS}. */
    private static Object resize(String name, List<Object> args, Map<Object, Object> kwargs, PosixCursesNative.Fn f) {
        exactly(name, args, kwargs, 2);
        int lines = PosixCursesArgs.cShort(args.get(0)), cols = PosixCursesArgs.cShort(args.get(1));
        PosixCursesModule.requireInitscr();
        if (callInt2(f, lines, cols) == ERR) throw PosixCursesModule.raiseErr(name, null);
        updateLinesCols();
        return null;
    }

    /** {@code update_lines_cols}: the library's {@code LINES} and {@code COLS} into {@code curses} and {@code _curses}. */
    private static void updateLinesCols() {
        Object curses = ImportSupport.importName("curses", null, "_curses", null, null, "0");
        for (String name : new String[]{"LINES", "COLS"}) {
            Long value = (long) PosixCursesNative.intGlobal(name);
            PyRuntime.setattr(curses, name, value);
            module.attrs.put(name, value);
        }
    }

    // ---- getwin -----------------------------------------------------------------------------------------------------

    /**
     * {@code getwin(file)}: a {@code tmpfile()} (close-on-exec), {@code file.read()} (Python code, so before the lock),
     * its bytes written to the temporary file, then the library's {@code getwin} on it. A non-bytes result is a
     * TypeError, a short write an OSError, a NULL window {@code getwin() returned NULL}.
     */
    private static Object getwin(List<Object> args, Map<Object, Object> kwargs) {
        Object file = PosixCursesArgs.one("_curses.getwin", args, kwargs);
        PosixCursesModule.requireInitscr();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment cs = PosixNative.callState(a);
            MemorySegment fp = (MemorySegment) Libc.TMPFILE.invokeExact(cs);
            if (fp.address() == 0) throw PosixNative.osError(PosixNative.errno(cs), null);
            try {
                return getwinFrom(a, cs, fp, file);
            } finally {
                int closed = (int) Libc.FCLOSE.invokeExact(fp);
            }
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        }
    }

    private static Object getwinFrom(Arena a, MemorySegment cs, MemorySegment fp, Object file) throws Throwable {
        int fd = (int) Libc.FILENO.invokeExact(fp);
        int flags = (int) Libc.FCNTL.invokeExact(cs, fd, 1, 0);   // F_GETFD
        if (flags < 0 || (int) Libc.FCNTL.invokeExact(cs, fd, 2, flags | 1) < 0) {   // F_SETFD with FD_CLOEXEC
            throw PosixNative.osError(PosixNative.errno(cs), null);
        }
        Object data = PyRuntime.callMethod(file, "read", new Object[0]);
        if (!(NativeSubclass.unwrap(data) instanceof PyBytes bytes)) {
            String type = PyRuntime.typeName(data);
            throw new PyException("TypeError", "f.read() returned " + (type.length() > 100 ? type.substring(0, 100) : type) + " instead of bytes");
        }
        long n = bytes.data.length;
        MemorySegment buf = a.allocate(Math.max(n, 1));
        MemorySegment.copy(bytes.data, 0, buf, JAVA_BYTE, 0, bytes.data.length);
        if ((long) Libc.FWRITE.invokeExact(cs, buf, 1L, n, fp) != n) throw PosixNative.osError(PosixNative.errno(cs), null);
        int sought = (int) Libc.FSEEK.invokeExact(fp, 0L, 0);
        long win;
        PosixCursesNative.LOCK.lock();
        try {
            win = ((MemorySegment) H.GETWIN.get().invokeExact(fp)).address();
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (win == 0) throw PosixCursesModule.nullErr("getwin", null, null);
        return PosixCursesWindow.wrap(new PosixCursesWindow.WinState(win, false, null), null, PosixCursesWindow.defaultEncoding());
    }
}
