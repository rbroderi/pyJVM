// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.MemorySegment;
import java.util.List;
import java.util.Map;

/**
 * The {@code _curses} module (N6 curses plan 1.3, 1.4, 1.6; ticket 2): the constants, {@code error}, {@code version},
 * {@code __version__}, {@code ncurses_version}, the error helpers every {@code PosixCurses*} class raises through, and
 * the terminfo functions {@code setupterm}, {@code tigetflag}, {@code tigetnum}, {@code tigetstr}, {@code tparm},
 * {@code putp}. One module per process: a second import returns the same object. {@code _C_API} is absent (there is no
 * C API). {@link #create} also builds the {@code window} type ({@link PosixCursesWindow}) and runs each part's
 * {@code install}: the screen functions ({@link PosixCursesScreen}), then tickets 4-6's classes.
 */
final class PosixCursesModule {
    private PosixCursesModule() {}

    private static PyModule module;
    /** {@code _curses.error}: class {@code error}, module {@code _curses}, base {@code Exception}, one per process. */
    static PyClass errorClass;

    /** The C functions of this file, each resolved at its own first call (a missing one fails only its function). */
    private static final class H {
        static final PosixCursesNative.Fn SETUPTERM = new PosixCursesNative.Fn("setupterm", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, ADDRESS));
        static final PosixCursesNative.Fn TIGETFLAG = new PosixCursesNative.Fn("tigetflag", FunctionDescriptor.of(JAVA_INT, ADDRESS));
        static final PosixCursesNative.Fn TIGETNUM = new PosixCursesNative.Fn("tigetnum", FunctionDescriptor.of(JAVA_INT, ADDRESS));
        static final PosixCursesNative.Fn TIGETSTR = new PosixCursesNative.Fn("tigetstr", FunctionDescriptor.of(ADDRESS, ADDRESS));
        /** {@code char *tparm(const char *str, ...)}: always nine {@code long} arguments after the string (ABI 6). */
        static final PosixCursesNative.Fn TPARM = new PosixCursesNative.Fn("tparm", FunctionDescriptor.of(ADDRESS, ADDRESS,
            JAVA_LONG, JAVA_LONG, JAVA_LONG, JAVA_LONG, JAVA_LONG, JAVA_LONG, JAVA_LONG, JAVA_LONG, JAVA_LONG), Linker.Option.firstVariadicArg(1));
        static final PosixCursesNative.Fn PUTP = new PosixCursesNative.Fn("putp", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    }

    static synchronized PyModule create() {
        if (module != null) return module;
        PosixCursesNative.load();
        PyModule m = new PyModule("_curses", PosixCursesModule.class.getName());
        PyClass err = (PyClass) PyRuntime.classCreate("error", "_curses");
        PyRuntime.classAddBase(err, PyRuntime.builtinType("Exception"));
        NativeTypes.finish(err);
        errorClass = err;
        m.attrs.put("error", err);
        PyBytes version = new PyBytes("2.2".getBytes(java.nio.charset.StandardCharsets.US_ASCII));
        m.attrs.put("version", version);
        m.attrs.put("__version__", version);
        int[] v = PosixCursesNative.versionTriple();
        PyClass nv = PosixStructSeq.define("curses", "ncurses_version", new String[]{"major", "minor", "patch"});
        m.attrs.put("ncurses_version", PosixStructSeq.make(nv, (long) v[0], (long) v[1], (long) v[2]));
        function(m, "setupterm", PosixCursesModule::setupterm);
        function(m, "tigetflag", (a, k) -> tigetflag(a, k));
        function(m, "tigetnum", (a, k) -> tigetnum(a, k));
        function(m, "tigetstr", (a, k) -> tigetstr(a, k));
        function(m, "tparm", PosixCursesModule::tparm);
        function(m, "putp", PosixCursesModule::putp);
        PosixCursesConsts.installFixed(m);
        PosixCursesConsts.installKeys(m);
        PyClass window = PosixCursesWindow.define();
        PosixCursesScreen.install(m, window);
        PosixCursesWinOut.install(m, window);
        PosixCursesInput.install(m, window);
        PosixCursesTerm.install(m, window);
        PosixCursesWindow.finish(window);
        m.attrs.put("window", window);
        PosixCursesDocs.functions(m, "_curses");
        module = m;
        return m;
    }

    private static void function(PyModule m, String name, NativeFunction.Body body) {
        NativeFunction nf = new NativeFunction(name, body);
        nf.attrs.put("__module__", "_curses");
        nf.attrs.put("__self__", m);
        m.attrs.put(name, nf);
    }

    // ---- errors (plan 3.4, ticket 0's errnames tables) -------------------------------------------------------------

    /** {@code _curses.error(message)}, ready to throw. */
    static PyException error(String message) {
        return PyRuntime.userException(PyRuntime.instantiate(errorClass, new Object[]{message}));
    }

    private static PyException failed(String cFunc, String pyFunc, String oldName, String result) {
        if (LangVersion.atLeast(3, 15)) {
            if (cFunc == null && pyFunc == null) return error("curses function returned " + result);
            return error(pyFunc == null ? cFunc + "() returned " + result : cFunc + "() (called by " + pyFunc + "()) returned " + result);
        }
        return error(oldName == null ? "curses function returned " + result : oldName + "() returned " + result);
    }

    /**
     * A curses call returned {@code ERR}. 3.15: {@code cFunc() returned ERR}, or {@code cFunc() (called by pyFunc())
     * returned ERR} when {@code pyFunc} is given; both null: {@code curses function returned ERR}. 3.13 and 3.14 name
     * {@code cFunc} alone ({@code cFunc() returned ERR}).
     */
    static PyException raiseErr(String cFunc, String pyFunc) { return failed(cFunc, pyFunc, cFunc, "ERR"); }

    /** As {@link #raiseErr(String, String)} for a call site whose 3.13 / 3.14 text names {@code oldName} (null: the catch-all). */
    static PyException raiseErr(String cFunc, String pyFunc, String oldName) { return failed(cFunc, pyFunc, oldName, "ERR"); }

    /** A curses call returned {@code NULL}: the texts of {@link #raiseErr(String, String)} with {@code NULL}. */
    static PyException nullErr(String cFunc, String pyFunc) { return failed(cFunc, pyFunc, cFunc, "NULL"); }

    /** As {@link #nullErr(String, String)} with the 3.13 / 3.14 name {@code oldName} (null: {@code curses function returned NULL}). */
    static PyException nullErr(String cFunc, String pyFunc, String oldName) { return failed(cFunc, pyFunc, oldName, "NULL"); }

    /** {@code PyCursesSetupTermCalled}: 3.13 {@code must call (at least) setupterm() first}, 3.14+ {@code must call setupterm() first}. */
    static void requireSetupterm() {
        if (PosixCursesNative.setuptermCalled) return;
        throw error(LangVersion.atLeast(3, 14) ? "must call setupterm() first" : "must call (at least) setupterm() first");
    }

    /** {@code PyCursesInitialised}: {@code must call initscr() first} on every lane. */
    static void requireInitscr() {
        if (!PosixCursesNative.initscrCalled) throw error("must call initscr() first");
    }

    /** {@code PyCursesInitialisedColor}: {@code must call start_color() first} on every lane. */
    static void requireStartColor() {
        if (!PosixCursesNative.startColorCalled) throw error("must call start_color() first");
    }

    // ---- the terminfo functions (plan 1.6, 3.3) --------------------------------------------------------------------

    private static final String[] SETUPTERM_NAMES = {"term", "fd"};

    /**
     * {@code setupterm(term=None, fd=-1)}: {@code fd == -1} is {@code sys.stdout}'s descriptor ({@code lost sys.stdout}
     * when it is None or missing), looked up before the state check as in C; once a call succeeded, later calls return
     * without calling the library (every lane). The library always gets an {@code errret} pointer (with NULL it prints
     * and exits the process).
     */
    private static Object setupterm(List<Object> args, Map<Object, Object> kwargs) {
        Object[] p = NativeArgs.parse("setupterm", args, kwargs, SETUPTERM_NAMES, 0, 0);
        byte[] term = p[0] == NativeArgs.MISSING ? null : PosixCursesArgs.strArg("setupterm", "argument 'term'", p[0], true);
        int fd = p[1] == NativeArgs.MISSING ? -1 : PosixCursesArgs.asInt(p[1]);
        if (fd == -1) {
            PyModule sys = PyRuntime.MODULE_CACHE.get("sys");
            Object stdout = sys == null ? IoStd.stream("stdout") : sys.attrs.get("stdout");   // absent or None: lost
            if (stdout == null) throw error("lost sys.stdout");
            fd = PosixArgs.fd(stdout);
        }
        if (PosixCursesNative.setuptermCalled) return null;
        int rc, err;
        PosixCursesNative.LOCK.lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment errret = a.allocate(JAVA_INT);
            MemorySegment name = term == null ? MemorySegment.NULL : cString(a, term);
            rc = (int) H.SETUPTERM.get().invokeExact(name, fd, errret);
            err = errret.get(JAVA_INT, 0);
            if (rc != -1) PosixCursesNative.setuptermCalled = true;
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (rc == -1) {
            throw error(err == 0 ? "setupterm: could not find terminal" : err == -1 ? "setupterm: could not find terminfo database" : "setupterm: unknown error");
        }
        return null;
    }

    /** A clinic {@code capname: str} positional-only METH_O argument, then the setupterm check. */
    private static byte[] capname(String name, List<Object> args, Map<Object, Object> kwargs) {
        byte[] cap = PosixCursesArgs.strArg(name, "argument", PosixCursesArgs.one("_curses." + name, args, kwargs), false);
        requireSetupterm();
        return cap;
    }

    private static Object tigetflag(List<Object> args, Map<Object, Object> kwargs) {
        byte[] cap = capname("tigetflag", args, kwargs);
        PosixCursesNative.LOCK.lock();
        try (Arena a = Arena.ofConfined()) {
            return (long) (int) H.TIGETFLAG.get().invokeExact(cString(a, cap));
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    private static Object tigetnum(List<Object> args, Map<Object, Object> kwargs) {
        byte[] cap = capname("tigetnum", args, kwargs);
        PosixCursesNative.LOCK.lock();
        try (Arena a = Arena.ofConfined()) {
            return (long) (int) H.TIGETNUM.get().invokeExact(cString(a, cap));
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    /** {@code tigetstr(capname)}: bytes, or None for both of the library's "no such string" results, NULL and {@code (char *) -1}. */
    private static Object tigetstr(List<Object> args, Map<Object, Object> kwargs) {
        byte[] cap = capname("tigetstr", args, kwargs);
        PosixCursesNative.LOCK.lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment r = (MemorySegment) H.TIGETSTR.get().invokeExact(cString(a, cap));
            if (r.address() == 0 || r.address() == -1L) return null;
            return new PyBytes(PosixCursesNative.cbytes(r));
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    /** {@code tparm(str[, i1, ..., i9])}: {@code PyArg_ParseTuple(args, "y|iiiiiiiii:tparm")}, then the setupterm check. */
    private static Object tparm(List<Object> args, Map<Object, Object> kwargs) {
        PosixCursesArgs.noKwargs("_curses.tparm", kwargs);
        Object[] p = PosixCursesArgs.parseTuple(args, "y|iiiiiiiii:tparm");
        requireSetupterm();
        long[] i = new long[9];
        for (int k = 0; k < 9; k++) i[k] = p[k + 1] == null ? 0L : (Long) p[k + 1];
        PosixCursesNative.LOCK.lock();
        try (Arena a = Arena.ofConfined()) {
            MemorySegment r = (MemorySegment) H.TPARM.get().invokeExact(cString(a, (byte[]) p[0]), i[0], i[1], i[2], i[3], i[4], i[5], i[6], i[7], i[8]);
            if (r.address() == 0) throw nullErr("tparm", null);
            return new PyBytes(PosixCursesNative.cbytes(r));
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
    }

    /** {@code putp(string)}: {@code PyArg_Parse(arg, "y:putp")}; no precondition (as in C); {@code putp() returned ERR}. */
    private static Object putp(List<Object> args, Map<Object, Object> kwargs) {
        byte[] s = PosixCursesArgs.roBytes("putp", 0, PosixCursesArgs.one("_curses.putp", args, kwargs));
        int rc;
        PosixCursesNative.LOCK.lock();
        try (Arena a = Arena.ofConfined()) {
            rc = (int) H.PUTP.get().invokeExact(cString(a, s));
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            PosixCursesNative.LOCK.unlock();
        }
        if (rc == -1) throw raiseErr("putp", null);
        return null;
    }

    /** {@code b} with a NUL terminator, in {@code a} (the caller has checked that {@code b} holds no NUL). */
    private static MemorySegment cString(Arena a, byte[] b) {
        MemorySegment seg = a.allocate(b.length + 1L);
        MemorySegment.copy(b, 0, seg, java.lang.foreign.ValueLayout.JAVA_BYTE, 0, b.length);
        seg.set(java.lang.foreign.ValueLayout.JAVA_BYTE, b.length, (byte) 0);
        return seg;
    }
}
