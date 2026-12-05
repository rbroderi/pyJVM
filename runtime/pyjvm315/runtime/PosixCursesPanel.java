// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_INT;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.MemorySegment;
import java.lang.foreign.SymbolLookup;
import java.lang.invoke.MethodHandle;
import java.lang.ref.Cleaner;
import java.lang.ref.Reference;
import java.lang.ref.WeakReference;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * The {@code _curses_panel} module (N6 curses plan 1.8, 3.2; ticket 7): {@code new_panel}, {@code top_panel},
 * {@code bottom_panel}, {@code update_panels}, the {@code panel} type with its twelve methods, {@code error},
 * {@code version} and {@code __version__} ({@code '2.1'}). The library is {@code libpanelw.so.6} (its own lookup and
 * linker: {@link PosixCursesNative#fn} searches ncursesw and tinfo only); every call runs under
 * {@link PosixCursesNative#LOCK} and no Python code runs under it. Importing it first imports {@code _curses} (the C
 * module's {@code import_curses()}), which also checks the host.
 *
 * <p>Lifetime (plan 1.8): a panel's {@link PanState} holds its window object strongly until {@code del_panel} has run,
 * so the window's own Cleaner cannot {@code delwin} a window that a panel still shows (del_panel before delwin). A map
 * from {@code PANEL*} to a weak reference of the panel object serves {@code above}, {@code below}, {@code top_panel}
 * and {@code bottom_panel}; a cleared entry met during such a walk is {@code del_panel}ed at once and skipped. The
 * Cleaner frees the panels nobody walked past. Accepted difference (plan Q6): a dropped panel stays in the stack until
 * a collection, where CPython removes it at once. The user object ({@code set_userptr}) is kept on the Java side, in the
 * panel object's own state, so a panel that is its own user object is collected like any cycle.
 */
final class PosixCursesPanel {
    private PosixCursesPanel() {}

    private static final String TYPE = "_curses_panel.panel";
    private static final String PANELW = "libpanelw.so.6";
    private static final int ERR = -1;
    private static final String[] SYMBOLS = {"new_panel", "del_panel", "top_panel", "bottom_panel", "show_panel", "hide_panel",
        "move_panel", "replace_panel", "panel_above", "panel_below", "panel_hidden", "update_panels"};
    private static final String ERROR_DOC = "Exception raised when a curses panel library function returns an error.";

    /**
     * Test hooks, read only from system properties that only {@code tests/test_posix_curses_panel.py} sets:
     * {@code pyjvm.test.curses.panellib} replaces the library name, and {@link PosixCursesWindow#TEST_FREE_PROPERTY}
     * makes each {@code del_panel} of the Cleaner or of a walk print {@code pyjvm: _curses_panel del_panel rc=<result>}.
     */
    static final String TEST_LIB_PROPERTY = "pyjvm.test.curses.panellib";
    private static final boolean TRACE_FREE = System.getProperty(PosixCursesWindow.TEST_FREE_PROPERTY) != null;

    private static final Linker LINKER = Linker.nativeLinker();
    private static volatile SymbolLookup lib;
    private static PyModule module;
    private static PyClass cls, errorClass;

    private static final Cleaner CLEANER = Cleaner.create(r -> {
        Thread t = new Thread(r, "pyjvm-curses-panel-cleaner");
        t.setDaemon(true);
        return t;
    });

    /** The native side of one panel; the Cleaner action. Changed only under the lock. */
    private static final class PanState {
        final long pan;
        /** The window object (strong, so the window outlives the panel); null once {@code del_panel} ran. */
        Object window;
        boolean freed;

        PanState(long pan, Object window) {
            this.pan = pan;
            this.window = window;
        }

        MemorySegment seg() { return MemorySegment.ofAddress(pan); }
    }

    /** The state of the Python object: the native state and the user object (null: unset, {@code Optional}-free). */
    private static final class Pan {
        final PanState st;
        Object user;
        boolean userSet;

        Pan(PanState st) { this.st = st; }
    }

    private record Entry(WeakReference<PyInstance> ref, PanState st) {}

    /** {@code PANEL*} to its live entry (under the lock). */
    private static final Map<Long, Entry> MAP = new HashMap<>();

    private static final class Reaper implements Runnable {
        private final PanState st;

        Reaper(PanState st) { this.st = st; }

        @Override
        public void run() {
            PosixCursesNative.LOCK.lock();
            try {
                free(st);
            } finally {
                PosixCursesNative.LOCK.unlock();
            }
        }
    }

    /** {@code del_panel} once, then forget the panel and let go of its window (caller holds the lock). */
    private static void free(PanState st) {
        if (st.freed) return;
        int rc;
        try {
            rc = (int) H.DEL_PANEL.invokeExact(MemorySegment.ofAddress(st.pan));
        } catch (Throwable t) {
            rc = ERR;   // nothing else to do on the Cleaner thread
        }
        st.freed = true;
        st.window = null;
        Entry e = MAP.get(st.pan);
        if (e != null && e.st == st) MAP.remove(st.pan);
        if (TRACE_FREE) {
            System.err.println("pyjvm: _curses_panel del_panel rc=" + rc);
            System.err.flush();
        }
    }

    /** The panel library's C functions; resolved when the first one is used (the module checked that all exist). */
    private static final class H {
        private static MethodHandle f(String name, FunctionDescriptor d) {
            return LINKER.downcallHandle(lib.find(name).orElseThrow(), d);
        }

        private static final FunctionDescriptor I_P = FunctionDescriptor.of(JAVA_INT, ADDRESS);
        private static final FunctionDescriptor P_P = FunctionDescriptor.of(ADDRESS, ADDRESS);

        static final MethodHandle NEW_PANEL = f("new_panel", P_P);
        static final MethodHandle DEL_PANEL = f("del_panel", I_P);
        static final MethodHandle TOP_PANEL = f("top_panel", I_P);
        static final MethodHandle BOTTOM_PANEL = f("bottom_panel", I_P);
        static final MethodHandle SHOW_PANEL = f("show_panel", I_P);
        static final MethodHandle HIDE_PANEL = f("hide_panel", I_P);
        static final MethodHandle MOVE_PANEL = f("move_panel", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT));
        static final MethodHandle REPLACE_PANEL = f("replace_panel", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS));
        static final MethodHandle PANEL_ABOVE = f("panel_above", P_P);
        static final MethodHandle PANEL_BELOW = f("panel_below", P_P);
        static final MethodHandle PANEL_HIDDEN = f("panel_hidden", I_P);
        static final MethodHandle UPDATE_PANELS = f("update_panels", FunctionDescriptor.ofVoid());
    }

    // ---- the module ------------------------------------------------------------------------------------------------

    static synchronized PyModule create() {
        if (module != null) return module;
        PyRuntime.importNative("_curses");
        loadLibrary();
        PyModule m = new PyModule("_curses_panel", PosixCursesPanel.class.getName());
        PyClass err = (PyClass) PyRuntime.classCreate("error", "_curses_panel");
        PyRuntime.classAddBase(err, PyRuntime.builtinType("Exception"));
        if (LangVersion.atLeast(3, 15)) err.attrs.put("__doc__", ERROR_DOC);
        NativeTypes.finish(err);
        errorClass = err;
        m.attrs.put("error", err);
        cls = defineType();
        m.attrs.put("panel", cls);
        m.attrs.put("version", "2.1");
        m.attrs.put("__version__", "2.1");
        function(m, "bottom_panel", PosixCursesPanel::bottomPanel);
        function(m, "new_panel", PosixCursesPanel::newPanel);
        function(m, "top_panel", PosixCursesPanel::topPanel);
        function(m, "update_panels", PosixCursesPanel::updatePanels);
        PosixCursesDocs.functions(m, "_curses_panel");
        module = m;
        return m;
    }

    /** Loads {@code libpanelw.so.6} and checks its twelve functions; every failure is an ImportError, retried at the next import. */
    private static void loadLibrary() {
        if (lib != null) return;
        String hook = System.getProperty(TEST_LIB_PROPERTY);
        String name = hook != null ? hook : PANELW;
        SymbolLookup l;
        try {
            l = SymbolLookup.libraryLookup(name, Arena.global());
        } catch (IllegalArgumentException e) {
            throw importError("_curses_panel: cannot load " + name + " (" + e.getMessage()
                + "); install the package that provides it (Debian/Ubuntu: libncursesw6)");
        }
        for (String s : SYMBOLS) {
            if (l.find(s).isEmpty()) throw importError("_curses_panel: " + name + " has no function " + s);
        }
        lib = l;
    }

    private static PyException importError(String message) {
        LinkedHashMap<String, Object> attrs = new LinkedHashMap<>();
        attrs.put("name", "_curses_panel");
        return new PyException("ImportError", new PyExcArgs(NativeTypes.tuple(message), null, attrs));
    }

    private static void function(PyModule m, String name, NativeFunction.Body body) {
        NativeFunction nf = new NativeFunction(name, body);
        nf.attrs.put("__module__", "_curses_panel");
        nf.attrs.put("__self__", m);
        m.attrs.put(name, nf);
    }

    private static PyClass defineType() {
        PyClass c = NativeTypes.define("_curses_panel", "panel", null);
        Class<?> o = PosixCursesPanel.class;
        PyRuntime.classAddMethodEx(c, "__new__", o, "panelNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(c, "__new__", c.methods.get("__new__").function);
        for (String n : new String[]{"above", "below", "bottom", "hidden", "hide", "move", "replace", "set_userptr", "show", "top", "userptr", "window"}) {
            NativeTypes.methodVarKw(c, o, n, n, "self", "args", "kwargs", new PyDict());
            PosixCursesDocs.method(c, "panel", n);
        }
        NativeTypes.finish(c);
        NativeTypes.seal(c);
        // 3.13 and 3.14: a heap type without IMMUTABLETYPE (attributes can be set and deleted); 3.15 has the flag
        if (!LangVersion.atLeast(3, 15)) c.mutableType = true;
        return c;
    }

    public static Object panelNew(Object c, Object args, Object kwargs) {
        throw new PyException("TypeError", "cannot create '" + TYPE + "' instances");
    }

    // ---- errors ----------------------------------------------------------------------------------------------------

    private static PyException error(String message) {
        return PyRuntime.userException(PyRuntime.instantiate(errorClass, new Object[]{message}));
    }

    /**
     * 3.15: {@code cFunc() returned R}, or {@code cFunc() (called by pyFunc()) returned R}; both null: {@code curses
     * function returned R}. 3.13 and 3.14 name {@code oldName} ({@code oldName() returned R}; null: the catch-all).
     */
    private static PyException failed(String cFunc, String pyFunc, String oldName, String result) {
        if (LangVersion.atLeast(3, 15)) {
            if (cFunc == null && pyFunc == null) return error("curses function returned " + result);
            return error(pyFunc == null ? cFunc + "() returned " + result : cFunc + "() (called by " + pyFunc + "()) returned " + result);
        }
        return error(oldName == null ? "curses function returned " + result : oldName + "() returned " + result);
    }

    /** A panel object could not be found for a {@code PANEL*} (cannot happen: every panel is made here). */
    private static PyException notFound(String called, String caller) {
        if (LangVersion.atLeast(3, 15)) {
            return new PyException("RuntimeError", caller == null ? called + "(): cannot find panel object"
                : called + "() (called by " + caller + "()): cannot find panel object");
        }
        return new PyException("RuntimeError", called + ": can't find Panel Object");
    }

    // ---- argument checks -------------------------------------------------------------------------------------------

    private static List<Object> items(Object args) { return ((PyTuple) args).items; }

    private static int kwCount(Object kwargs) { return kwargs instanceof Map<?, ?> m ? m.size() : 0; }

    /** METH_NOARGS (3.15 all, 3.13 and 3.14 {@code above}, {@code below}, {@code hidden}, {@code window}). */
    private static void noArgs(String name, Object args, Object kwargs) {
        if (kwCount(kwargs) != 0) throw new PyException("TypeError", "panel." + name + "() takes no keyword arguments");
        int n = items(args).size();
        if (n != 0) throw new PyException("TypeError", "panel." + name + "() takes no arguments (" + n + " given)");
    }

    /** What 3.13 and 3.14 raise for {@code top}, {@code bottom}, {@code hide}, {@code show}, {@code userptr}, and 3.15 for all METH_NOARGS. */
    private static void noArgsLane(String name, Object args, Object kwargs) {
        if (LangVersion.atLeast(3, 15)) {
            noArgs(name, args, kwargs);
        } else if (kwCount(kwargs) != 0 || !items(args).isEmpty()) {
            throw new PyException("TypeError", name + "() takes no arguments");
        }
    }

    /**
     * The one positional argument of {@code replace} and {@code set_userptr}. 3.15 (METH_O): {@code panel.NAME() takes no
     * keyword arguments}, {@code panel.NAME() takes exactly one argument (N given)}. 3.13 and 3.14 (clinic keyword
     * parser, no keyword accepted): {@code NAME() takes at most 1 argument (M given)} or {@code NAME() takes exactly 1
     * positional argument (K given)}.
     */
    private static Object one(String name, Object args, Object kwargs) {
        List<Object> a = items(args);
        int kw = kwCount(kwargs);
        if (LangVersion.atLeast(3, 15)) {
            if (kw != 0) throw new PyException("TypeError", "panel." + name + "() takes no keyword arguments");
            if (a.size() != 1) throw new PyException("TypeError", "panel." + name + "() takes exactly one argument (" + a.size() + " given)");
            return a.get(0);
        }
        oldArity(name, a.size(), kw, 1);
        return a.get(0);
    }

    /** The 3.13 and 3.14 keyword parser's arity texts for {@code max} positional-only parameters. */
    private static void oldArity(String name, int nargs, int nkw, int max) {
        if (nargs + nkw > max) {
            throw new PyException("TypeError", name + "() takes at most " + max + " argument" + (max == 1 ? "" : "s") + " (" + (nargs + nkw) + " given)");
        }
        if (nargs < max) {
            throw new PyException("TypeError", name + "() takes exactly " + max + " positional argument" + (max == 1 ? "" : "s") + " (" + nargs + " given)");
        }
    }

    /** The window state of {@code o}, or {@code TypeError: <text> must be _curses.window, not T}. */
    private static PosixCursesWindow.Win winArg(String text, Object o) {
        try {
            return PosixCursesWindow.win(o);
        } catch (PyException e) {
            String t = o == null ? "None" : o instanceof PyInstance i && i.cls.sealed ? NativeTypes.qualName(i.cls) : PyRuntime.typeName(o);
            throw new PyException("TypeError", text + " must be _curses.window, not " + t);
        }
    }

    private static Pan pan(Object self) { return NativeTypes.state(self, Pan.class, TYPE); }

    private static void lock() { PosixCursesNative.LOCK.lock(); }

    private static void unlock(Object self) {
        PosixCursesNative.LOCK.unlock();
        if (self != null) Reference.reachabilityFence(self);
    }

    // ---- the panel object and the stack walks ----------------------------------------------------------------------

    /**
     * The panel object at {@code ptr} and, past it, the first live one in direction {@code down} ({@code panel_below}
     * when true, {@code panel_above} when false); a dead entry on the way is {@code del_panel}ed first (caller holds the lock).
     */
    private static Object walk(long ptr, boolean down, String called, String caller) throws Throwable {
        while (ptr != 0) {
            Entry e = MAP.get(ptr);
            if (e == null) throw notFound(called, caller);
            PyInstance inst = e.ref().get();
            if (inst != null) return inst;
            MemorySegment at = MemorySegment.ofAddress(ptr);
            long next = (down ? (MemorySegment) H.PANEL_BELOW.invokeExact(at) : (MemorySegment) H.PANEL_ABOVE.invokeExact(at)).address();
            free(e.st());
            ptr = next;
        }
        return null;
    }

    // ---- module functions ------------------------------------------------------------------------------------------

    private static void moduleNoArgs(String name, List<Object> args, Map<Object, Object> kwargs) {
        PosixCursesArgs.noKwargs("_curses_panel." + name, kwargs);
        if (!args.isEmpty()) throw new PyException("TypeError", "_curses_panel." + name + "() takes no arguments (" + args.size() + " given)");
    }

    private static Object newPanel(List<Object> args, Map<Object, Object> kwargs) {
        Object arg = PosixCursesArgs.one("_curses_panel.new_panel", args, kwargs);
        PosixCursesWindow.Win w = winArg("new_panel() argument", arg);
        lock();
        try {
            MemorySegment p = (MemorySegment) H.NEW_PANEL.invokeExact(w.st.seg());
            if (p.address() == 0) throw failed("new_panel", null, null, "NULL");
            PanState st = new PanState(p.address(), arg);
            PyInstance inst = NativeTypes.newInstance(cls, new Pan(st));
            CLEANER.register(inst, new Reaper(st));
            MAP.put(st.pan, new Entry(new WeakReference<>(inst), st));
            return inst;
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(arg);
        }
    }

    private static Object topPanel(List<Object> args, Map<Object, Object> kwargs) {
        moduleNoArgs("top_panel", args, kwargs);
        PosixCursesModule.requireInitscr();
        lock();
        try {
            return walk(((MemorySegment) H.PANEL_BELOW.invokeExact(MemorySegment.NULL)).address(), true, "panel_below", "top_panel");
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(null);
        }
    }

    private static Object bottomPanel(List<Object> args, Map<Object, Object> kwargs) {
        moduleNoArgs("bottom_panel", args, kwargs);
        PosixCursesModule.requireInitscr();
        lock();
        try {
            return walk(((MemorySegment) H.PANEL_ABOVE.invokeExact(MemorySegment.NULL)).address(), false, "panel_above", "bottom_panel");
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(null);
        }
    }

    private static Object updatePanels(List<Object> args, Map<Object, Object> kwargs) {
        moduleNoArgs("update_panels", args, kwargs);
        PosixCursesModule.requireInitscr();
        lock();
        try {
            H.UPDATE_PANELS.invokeExact();
            return null;
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(null);
        }
    }

    // ---- panel methods ---------------------------------------------------------------------------------------------

    /** {@code above()}: the panel above, or None. */
    public static Object above(Object self, Object args, Object kwargs) { return neighbour(self, args, kwargs, "above", false); }

    /** {@code below()}: the panel below, or None. */
    public static Object below(Object self, Object args, Object kwargs) { return neighbour(self, args, kwargs, "below", true); }

    private static Object neighbour(Object self, Object args, Object kwargs, String name, boolean down) {
        noArgs(name, args, kwargs);
        Pan p = pan(self);
        lock();
        try {
            MemorySegment at = p.st.seg();
            long next = (down ? (MemorySegment) H.PANEL_BELOW.invokeExact(at) : (MemorySegment) H.PANEL_ABOVE.invokeExact(at)).address();
            return walk(next, down, down ? "panel_below" : "panel_above", name);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
    }

    /** {@code bottom()}. */
    public static Object bottom(Object self, Object args, Object kwargs) {
        noArgsLane("bottom", args, kwargs);
        return stackCall(self, 0, "bottom_panel", "bottom");
    }

    /** {@code top()}. */
    public static Object top(Object self, Object args, Object kwargs) {
        noArgsLane("top", args, kwargs);
        return stackCall(self, 1, "top_panel", "top");
    }

    /** {@code hide()}. */
    public static Object hide(Object self, Object args, Object kwargs) {
        noArgsLane("hide", args, kwargs);
        return stackCall(self, 2, "hide_panel", "hide");
    }

    /** {@code show()}. */
    public static Object show(Object self, Object args, Object kwargs) {
        noArgsLane("show", args, kwargs);
        return stackCall(self, 3, "show_panel", "show");
    }

    /** One of {@code bottom_panel}, {@code top_panel}, {@code hide_panel}, {@code show_panel}; ERR is {@code cFunc() (called by pyFunc()) returned ERR}. */
    private static Object stackCall(Object self, int which, String cFunc, String pyFunc) {
        Pan p = pan(self);
        int rc;
        lock();
        try {
            MemorySegment at = p.st.seg();
            rc = switch (which) {
                case 0 -> (int) H.BOTTOM_PANEL.invokeExact(at);
                case 1 -> (int) H.TOP_PANEL.invokeExact(at);
                case 2 -> (int) H.HIDE_PANEL.invokeExact(at);
                default -> (int) H.SHOW_PANEL.invokeExact(at);
            };
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        if (rc == ERR) throw failed(cFunc, pyFunc, pyFunc, "ERR");
        return null;
    }

    /** {@code hidden()}. */
    public static Object hidden(Object self, Object args, Object kwargs) {
        noArgs("hidden", args, kwargs);
        Pan p = pan(self);
        lock();
        try {
            return (int) H.PANEL_HIDDEN.invokeExact(p.st.seg()) != 0;
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
    }

    /** {@code move(y, x)}. */
    public static Object move(Object self, Object args, Object kwargs) {
        List<Object> a = items(args);
        int kw = kwCount(kwargs);
        if (LangVersion.atLeast(3, 15)) {
            if (kw != 0) throw new PyException("TypeError", "panel.move() takes no keyword arguments");
            if (a.size() != 2) throw new PyException("TypeError", "move expected 2 arguments, got " + a.size());
        } else {
            oldArity("move", a.size(), kw, 2);
        }
        int y = PosixCursesArgs.asInt(a.get(0));
        int x = PosixCursesArgs.asInt(a.get(1));
        Pan p = pan(self);
        int rc;
        lock();
        try {
            rc = (int) H.MOVE_PANEL.invokeExact(p.st.seg(), y, x);
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
        }
        if (rc == ERR) throw failed("move_panel", "move", "move_panel", "ERR");
        return null;
    }

    /** {@code window()}: the identical window object. */
    public static Object window(Object self, Object args, Object kwargs) {
        noArgs("window", args, kwargs);
        Pan p = pan(self);
        lock();
        try {
            return p.st.window;
        } finally {
            unlock(self);
        }
    }

    /** {@code replace(win)}. */
    public static Object replace(Object self, Object args, Object kwargs) {
        Object arg = one("replace", args, kwargs);
        PosixCursesWindow.Win w = winArg(LangVersion.atLeast(3, 15) ? "replace() argument" : "replace() argument 1", arg);
        Pan p = pan(self);
        int rc;
        lock();
        try {
            rc = (int) H.REPLACE_PANEL.invokeExact(p.st.seg(), w.st.seg());
            if (rc != ERR) p.st.window = arg;
        } catch (Throwable t) {
            throw PosixCursesNative.rethrow(t);
        } finally {
            unlock(self);
            Reference.reachabilityFence(arg);
        }
        if (rc == ERR) throw failed("replace_panel", "replace", "replace_panel", "ERR");
        return null;
    }

    /** {@code set_userptr(obj)}: any object, None included. */
    public static Object set_userptr(Object self, Object args, Object kwargs) {
        Object obj = one("set_userptr", args, kwargs);
        PosixCursesModule.requireInitscr();
        Pan p = pan(self);
        synchronized (p) {
            p.user = obj;
            p.userSet = true;
        }
        return null;
    }

    /** {@code userptr()}: the object {@code set_userptr} stored; an error while none was set. */
    public static Object userptr(Object self, Object args, Object kwargs) {
        noArgsLane("userptr", args, kwargs);
        PosixCursesModule.requireInitscr();
        Pan p = pan(self);
        synchronized (p) {
            if (!p.userSet) throw LangVersion.atLeast(3, 15) ? failed("panel_userptr", "userptr", null, "NULL") : error("no userptr set");
            return p.user;
        }
    }
}
