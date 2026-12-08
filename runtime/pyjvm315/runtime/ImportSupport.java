// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.NativeTypes.*;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;

/**
 * The run-time import system. {@code sys.modules} is one {@link PyDict} shared by statically compiled modules
 * (registered when their class is first imported), Java-implemented modules and modules created at run time.
 * Imports that the compiler could not resolve statically go through {@code __import__}, which runs CPython's own
 * unmodified {@code importlib._bootstrap} and {@code importlib._bootstrap_external} (read from the directory named
 * by the PYJVM_STDLIB environment variable) on top of the native {@code _imp}, {@code _thread}, {@code _warnings},
 * {@code _weakref}, {@code posix}, {@code _io} and {@code marshal} modules. Source files are compiled by the
 * in-process compiler through {@code compile()}; there are no .pyc files (sys.implementation.cache_tag is None), but the compiled classes are cached on disk
 * ({@link ClassCache}) and {@code .jar}/.zip path entries of precompiled modules are served by {@link JarImport}.
 */
public final class ImportSupport {
    private ImportSupport() {}

    static final PyDict MODULES = new PyDict();
    static final boolean WINDOWS = System.getProperty("os.name", "").startsWith("Windows");
    /** As in CPython, each OS has its own set: the POSIX modules do not exist on Windows, nor {@code nt}/{@code winreg} elsewhere. */
    private static final Set<String> POSIX_ONLY = Set.of("posix", "_posixsubprocess", "fcntl", "pwd", "grp", "resource", "termios", "_curses", "_curses_panel");
    private static final Set<String> WINDOWS_ONLY = Set.of("nt", "winreg", "_winapi", "msvcrt", "_overlapped");
    /** Modules implemented in Java: importlib's BuiltinImporter serves exactly these. */
    static final Set<String> NATIVE_NAMES = platformNames("_string", "ast","_ast", "sys", "builtins", "jvm_io", "_imp", "_thread", "_warnings",
        "_weakref", "_io", "marshal", "itertools", "_collections", "errno", "math", "time", "_contextvars", "_codecs", "_locale", "gc", "atexit", "_sre", "_queue", "_struct", "binascii", "_random", "_md5", "_sha1", "_sha2", "_sha3", "_blake2", "_operator", "array", "zlib", "_signal", "select", "_opcode", "_tokenize", "_socket", "_typing", "_cjkcore", "_multibytecodec", "_codecs_cn", "_codecs_hk", "_codecs_iso2022", "_codecs_jp", "_codecs_kr", "_codecs_tw", "_sqlite3", "_pyjvm_rawffi",
        "_ctypes", "_ctypes._cfield", "_ctypes._compat", "_ctypes._lane", "_ctypes._layout313", "_ctypes._layout_pyjvm", "_ctypes.array", "_ctypes.basics", "_ctypes.builtin", "_ctypes.dll", "_ctypes.dummy", "_ctypes.function", "_ctypes.pointer", "_ctypes.primitive", "_ctypes.structure", "_ctypes.union");
    /** The OS module importlib and os.py are built on. */
    static final String OS_MODULE = WINDOWS ? "nt" : "posix";
    private static final String[] BOOT_ORDER = {"sys", "builtins", "_imp", "_thread", "_warnings", "_weakref", OS_MODULE, "_io", "marshal"};

    private static Set<String> platformNames(String... common) {
        java.util.HashSet<String> s = new java.util.HashSet<>(List.of(common));
        s.addAll(WINDOWS ? WINDOWS_ONLY : POSIX_ONLY);
        return Set.copyOf(s);
    }

    private static boolean bootstrapping, bootstrapped;
    private static PyModule bootstrapModule;

    // ---- sys.modules ---------------------------------------------------------------------------

    static PyModule cachedModule(String name) {
        synchronized (MODULES) { return MODULES.get(name) instanceof PyModule m ? m : null; }
    }

    static void register(String name, PyModule module) { synchronized (MODULES) { MODULES.put(name, module); } }

    static void unregister(String name, PyModule module) { synchronized (MODULES) { if (MODULES.get(name) == module) MODULES.remove(name); } }

    static PyModule createNative(String name) {
        if (!NATIVE_NAMES.contains(name) && (POSIX_ONLY.contains(name) || WINDOWS_ONLY.contains(name))) throw notFound(name);   // another OS's module
        return switch (name) {
            case "_imp" -> ImpModule.create();
            case "_thread" -> ThreadModule.create();
            case "_warnings" -> WarningsModule.create();
            case "_weakref" -> WeakrefModule.create();
            case "gc" -> GcModule.create();
            case "atexit" -> AtexitModule.create();
            case "posix" -> PosixModule.create();
            case "_io" -> IoModule.create();
            case "marshal" -> MarshalModule.create();
            case "itertools" -> ItertoolsModule.create();
            case "_collections" -> CollectionsModule.create();
            case "errno" -> ErrnoModule.create();
            case "math" -> MathModule.create();
            case "time" -> TimeModule.create();
            case "_contextvars" -> ContextvarsModule.create();
            case "_queue" -> QueueModule.create();
            case "_codecs" -> CodecsModule.create();
            case "_locale" -> LocaleModule.create();
            case "_struct" -> StructModule.create();
            case "binascii" -> BinasciiModule.create(); case "_random" -> RandomModule.create(); case "array" -> ArrayModule.create(); case "zlib" -> ZlibModule.create(); case "_signal" -> SignalModule.create(); case "select" -> SelectModule.create(); case "_opcode" -> OpcodeModule.create(); case "_md5" -> HashModule.create("_md5", "md5"); case "_sha1" -> HashModule.create("_sha1", "sha1"); case "_sha3" -> Hash3Module.createSha3(); case "_blake2" -> Hash3Module.createBlake2(); case "_operator" -> OperatorModule.create(); case "_sha2" -> HashModule.create("_sha2", "sha224", "sha256", "sha384", "sha512");
            case "_sre" -> SreModule.create();
            case "_tokenize" -> TokenizeModule.create(); case "termios" -> PosixTermiosModule.create();
            case "_posixsubprocess" -> PosixSubprocessModule.create(); case "fcntl" -> PosixFcntlModule.create(); case "pwd" -> PosixAccounts.pwd(); case "grp" -> PosixAccounts.grp(); case "resource" -> PosixResourceModule.create(); case "_socket" -> WINDOWS ? WindowsSocketModule.create() : PosixSocketModule.create(); case "_typing" -> typingModule(); case "_cjkcore" -> CjkModule.create(); case "_multibytecodec", "_codecs_cn", "_codecs_hk", "_codecs_iso2022", "_codecs_jp", "_codecs_kr", "_codecs_tw" -> CjkSource.module(name);
            case "_sqlite3" -> Sqlite3Module.create();
            case "_pyjvm_rawffi" -> CtypesRawModule.create();
            case "_ctypes", "_ctypes._cfield", "_ctypes._compat", "_ctypes._lane", "_ctypes._layout313", "_ctypes._layout_pyjvm", "_ctypes.array", "_ctypes.basics", "_ctypes.builtin", "_ctypes.dll", "_ctypes.dummy", "_ctypes.function", "_ctypes.pointer", "_ctypes.primitive", "_ctypes.structure", "_ctypes.union" -> CtypesSource.module(name);
            case "_curses" -> PosixCursesModule.create();
            case "_curses_panel" -> PosixCursesPanel.create();
            case "nt" -> WindowsNtModule.create();
            case "winreg" -> WindowsRegModule.create(); case "_winapi" -> WindowsWinApiModule.create(); case "msvcrt" -> WindowsMsvcrtModule.create(); case "_overlapped" -> WindowsOverlappedModule.create();
            default -> throw notFound(name);
        };
    }

    private static PyException notFound(String name) {
        return new PyException("ModuleNotFoundError", new PyExcArgs(tuple("No module named '" + name + "'"), null, attrs("name", name)));
    }

    private static Map<String,Object> attrs(String k, Object v) { LinkedHashMap<String,Object> m = new LinkedHashMap<>(); m.put(k, v); return m; }

    // ---- module objects created at run time ------------------------------------------------------

    /** {@code types.ModuleType(name, doc=None)}. */
    static Object moduleCall(List<Object> args, Map<Object,Object> kwargs) {
        for (Object k : kwargs.keySet()) if (!k.equals("name") && !k.equals("doc"))
            throw new PyException("TypeError", "module() got an unexpected keyword argument '" + k + "'");
        Object name = args.size() > 0 ? args.get(0) : kwargs.get("name");
        Object doc = args.size() > 1 ? args.get(1) : kwargs.get("doc");
        if (args.size() > 2) throw new PyException("TypeError", "module() takes at most 2 arguments (" + args.size() + " given)");
        if (!(name instanceof String s)) {
            if (name == null && args.isEmpty() && !kwargs.containsKey("name")) throw new PyException("TypeError", "module() missing required argument 'name' (pos 1)");
            throw new PyException("TypeError", "module() argument 'name' must be str, not " + PyRuntime.typeName(name));
        }
        PyModule m = new PyModule(s, "pyjvm315.runtime.ImportSupport");
        m.dict = new PyDict();
        m.dict.put("__name__", s); m.dict.put("__doc__", doc); m.dict.put("__package__", null);
        m.dict.put("__loader__", null); m.dict.put("__spec__", null);
        return m;
    }

    static String moduleRepr(PyModule m) {
        try {
            Map<Object,Object> d = m.dict != null ? m.dict : null;
            Object spec = d != null ? d.get("__spec__") : m.attrs.get("__spec__");
            Object file = d != null ? d.get("__file__") : m.attrs.get("__file__");
            Object name = d != null && d.get("__name__") != null ? d.get("__name__") : m.name;
            if (spec instanceof PyInstance && m.dict != null || spec instanceof PyInstance && m.attrs.containsKey("__spec__") && !m.className.startsWith("pyjvm315.imports")) {
                Object origin = PyRuntime.getattr(spec, "origin");
                Object loc = PyRuntime.getattr(spec, "has_location");
                String sname = PyRuntime.pyStr(PyRuntime.getattr(spec, "name"));
                if (origin == null) {
                    Object loader = PyRuntime.getattr(spec, "loader");
                    return loader == null ? "<module " + PyRuntime.pyRepr(sname) + ">" : "<module " + PyRuntime.pyRepr(sname) + " (" + PyRuntime.pyRepr(loader) + ")>";
                }
                return PyRuntime.truth(loc) ? "<module " + PyRuntime.pyRepr(sname) + " from " + PyRuntime.pyRepr(origin) + ">"
                    : "<module " + PyRuntime.pyRepr(sname) + " (" + PyRuntime.pyStr(origin) + ")>";
            }
            if (file instanceof String f) return "<module " + PyRuntime.pyRepr(name) + " from " + PyRuntime.pyRepr(f) + ">";
            if (d == null && NATIVE_NAMES.contains(m.name)) return "<module " + PyRuntime.pyRepr(m.name) + " (built-in)>";
            return "<module " + PyRuntime.pyRepr(name) + ">";
        } catch (RuntimeException e) {
            return "<module '" + m.name + "'>";
        }
    }

    static Object dictGetattr(PyModule m, String name) {
        PyDict d = m.dict;
        if (name.equals("__dict__")) return d;
        if (d.containsKey(name)) return LazyImport.reifyNs(d.get(name), d, name);
        Object hook = d.get("__getattr__");
        if (hook != null) return PyRuntime.callFunction(hook, new ArrayList<Object>(List.of(name)), new LinkedHashMap<Object,Object>());
        Object modName = d.get("__name__") == null ? m.name : d.get("__name__");
        Object spec = d.get("__spec__");
        boolean initializing = false;
        if (spec != null) {
            try { initializing = PyRuntime.truth(PyRuntime.getattr(spec, "_initializing")); } catch (PyException e) { initializing = false; }
        }
        throw new PyException("AttributeError", initializing
            ? "partially initialized module '" + modName + "' has no attribute '" + name + "' (most likely due to a circular import)"
            : "module '" + modName + "' has no attribute '" + name + "'");
    }

    static void dictDelattr(PyModule m, String name) {
        if (!m.dict.containsKey(name)) throw new PyException("AttributeError", "module '" + m.name + "' has no attribute '" + name + "'");
        m.dict.remove(name);
    }

    // ---- ImportError / ModuleNotFoundError -------------------------------------------------------

    static boolean isImportErrorType(String type) { return type.equals("ImportError") || type.equals("ModuleNotFoundError"); }

    static Object newImportError(String type, List<Object> args, Map<Object,Object> kwargs) {
        LinkedHashMap<String,Object> a = new LinkedHashMap<>();
        for (Map.Entry<Object,Object> e : kwargs.entrySet()) {
            String k = String.valueOf(e.getKey());
            if (!k.equals("name") && !k.equals("path") && !k.equals("name_from"))
                throw new PyException("TypeError", "'" + k + "' is an invalid keyword argument for " + type + "()");
            a.put(k, e.getValue());
        }
        PyTuple all = new PyTuple(); all.items.addAll(args);
        return new PyExceptionValue(type, new PyExcArgs(all, null, a));
    }

    static final Set<String> OS_ERRORS = Set.of("OSError", "FileNotFoundError", "PermissionError", "FileExistsError",
        "IsADirectoryError", "NotADirectoryError", "BlockingIOError", "ChildProcessError", "ConnectionError", "BrokenPipeError",
        "ConnectionAbortedError", "ConnectionRefusedError", "ConnectionResetError", "InterruptedError", "ProcessLookupError", "TimeoutError");

    /** Attributes of ImportError and OSError values; {@code PyRuntime.MISSING} when {@code name} is not one of them. */
    static Object exceptionAttr(PyExceptionValue exc, String name) {
        PyExcArgs payload = exc.value instanceof PyExcArgs p ? p : null;
        if (payload != null && payload.attrs != null && payload.attrs.containsKey(name)) return payload.attrs.get(name);
        if (isImportErrorType(exc.typeName)) {
            if (name.equals("name") || name.equals("path") || name.equals("name_from")) return null;
            if (name.equals("msg")) {
                if (payload != null) return payload.args.items.size() == 1 ? payload.args.items.get(0) : null;
                return exc.value;
            }
        }
        if (OS_ERRORS.contains(exc.typeName)) {
            if (name.equals("characters_written")) throw new PyException("AttributeError", name);
            if (payload != null && payload.attrs != null && BuiltinsExtra.isOsSlot(exc, name)) return null;   // slot was deleted
            List<Object> items = payload != null && payload.args.items.size() <= 5 ? payload.args.items : null;
            switch (name) {
                case "errno": return items != null && items.size() >= 2 ? items.get(0) : null;
                case "strerror": return items != null && items.size() >= 2 ? items.get(1) : null;
                case "filename": return items != null && items.size() >= 3 ? items.get(2) : null;
                case "filename2": return items != null && items.size() >= 5 ? items.get(4) : null;
                case "winerror": if (WINDOWS) return items != null && items.size() >= 4 ? items.get(3) : null; break;
                default: break;
            }
        }
        return PyRuntime.MISSING;
    }

    // ---- __import__ ------------------------------------------------------------------------------

    static Object importBuiltin(List<Object> args, Map<Object,Object> kwargs) {
        String[] names = {"name", "globals", "locals", "fromlist", "level"};
        for (Object k : kwargs.keySet()) if (!List.of(names).contains(k))
            throw new PyException("TypeError", "__import__() got an unexpected keyword argument '" + k + "'");
        if (args.size() > 5) throw new PyException("TypeError", "__import__() takes at most 5 arguments (" + args.size() + " given)");
        Object[] v = new Object[5];
        for (int i = 0; i < 5; i++) {
            if (i < args.size()) {
                if (kwargs.containsKey(names[i])) throw new PyException("TypeError", "argument for __import__() given by name ('" + names[i] + "') and position (" + (i + 1) + ")");
                v[i] = args.get(i);
            } else v[i] = kwargs.get(names[i]);
        }
        if (v[0] == null && args.isEmpty() && !kwargs.containsKey("name")) throw new PyException("TypeError", "__import__() missing required argument 'name' (pos 1)");
        if (!(v[0] instanceof String name)) throw new PyException("TypeError", "module name must be a string");
        long level = v[4] == null ? 0 : v[4] instanceof Number n ? n.longValue() : -1;
        if (v[4] != null && !(v[4] instanceof Number)) throw new PyException("TypeError", "'" + PyRuntime.typeName(v[4]) + "' object cannot be interpreted as an integer");
        if (level < 0) throw new PyException("ValueError", "level must be >= 0");
        if (name.isEmpty() && level == 0) throw new PyException("ValueError", "Empty module name");
        return doImport(name, v[1], v[2], v[3], level);
    }

    /** Entry point of compiled {@code import} statements that the compiler could not resolve statically. */
    public static Object importName(Object name, Object globals, Object moduleName, Object pkg, Object fromlist, Object level) {
        Object g = globals;
        if (g == null) {
            PyDict d = new PyDict();
            d.put("__name__", moduleName); d.put("__package__", pkg == null || "".equals(pkg) ? null : pkg);
            g = d;
        }
        Object from = null;
        if (fromlist != null) {
            PyTuple t = new PyTuple();
            for (String s : ((String) fromlist).split(",")) t.items.add(s);
            from = t;
        }
        return doImport((String) name, g, null, from, Long.parseLong((String) level));
    }

    private static boolean emptyFromlist(Object fromlist) {
        return fromlist == null || !PyRuntime.truth(fromlist);
    }

    static Object doImport(String name, Object globals, Object locals, Object fromlist, long level) {
        if (level == 0 && emptyFromlist(fromlist)) {
            Object cached = fastLookup(name);
            if (cached != null) return cached;
        }
        if (!bootstrapped) {
            if (bootstrapping) {
                if (level == 0 && NATIVE_NAMES.contains(name)) return PyRuntime.importNative(name);
                throw new PyException("ImportError", "import of '" + name + "' during the importlib bootstrap is not possible");
            }
            ensureBootstrap();
        }
        ArrayList<Object> a = new ArrayList<>();
        a.add(name); a.add(globals); a.add(locals); a.add(fromlist == null ? new PyTuple() : fromlist); a.add(level);
        return PyRuntime.callFunction(PyRuntime.moduleGetattr(bootstrapModule, "__import__"), a, new LinkedHashMap<Object,Object>());
    }

    /** {@code import a.b.c} with the whole chain already in sys.modules: the top-level package. */
    private static Object fastLookup(String name) {
        int dot = name.indexOf('.');
        Object found;
        synchronized (MODULES) {
            Object m = MODULES.get(name);
            if (!(m instanceof PyModule)) return null;
            if (dot < 0) found = m;
            else {
                Object top = MODULES.get(name.substring(0, dot));
                if (!(top instanceof PyModule)) return null;
                found = top;
            }
            if (!SyncSupport.MT) return found;
        }
        // threads: a module another thread is still executing must go through importlib, which waits on its module lock
        return initializing(MODULES.get(name)) || (dot > 0 && initializing(found)) ? null : found;
    }

    private static boolean initializing(Object module) {
        if (!(module instanceof PyModule)) return false;
        try {
            Object spec = PyRuntime.getattr(module, "__spec__");
            return spec != null && PyRuntime.truth(PyRuntime.getattr(spec, "_initializing"));
        } catch (PyException e) {
            if (e.typeName.equals("AttributeError")) return false;
            throw e;
        }
    }

    /** {@code __module__} of classes and functions defined by exec'd code: the {@code __name__} of the globals it runs in. */
    public static Object dynamicModuleName(Object globals, Object fallback) {
        if (globals instanceof Map<?,?> g && g.get("__name__") instanceof String n) return n;
        return fallback;
    }

    /** CPython's IMPORT_FROM: attribute first, then a submodule already present in sys.modules. */
    public static Object importFrom(Object module, Object nameObj) {
        String name = (String) nameObj;
        try {
            return PyRuntime.getattr(module, name);
        } catch (PyException e) {
            if (!e.typeName.equals("AttributeError")) throw e;
        }
        Object pkgName = null;
        try { pkgName = PyRuntime.getattr(module, "__name__"); } catch (PyException e) { if (!e.typeName.equals("AttributeError")) throw e; }
        if (pkgName instanceof String pn) {
            Object sub = MODULES.get(pn + "." + name);
            if (sub != null) return sub;
        }
        Object pkgPath = null; boolean initializing = false;
        if (pkgName instanceof String) {
            try { Object f = PyRuntime.getattr(module, "__file__"); if (f instanceof String) pkgPath = f; } catch (PyException e) { if (!e.typeName.equals("AttributeError")) throw e; }
            try {
                Object spec = PyRuntime.getattr(module, "__spec__");
                if (spec != null) initializing = PyRuntime.truth(PyRuntime.getattr(spec, "_initializing"));
            } catch (PyException e) { if (!e.typeName.equals("AttributeError")) throw e; }
        }
        String message;
        if (!(pkgName instanceof String)) message = "cannot import name " + PyRuntime.pyRepr(name);
        else if (initializing) message = "cannot import name " + PyRuntime.pyRepr(name) + " from partially initialized module " + PyRuntime.pyRepr(pkgName)
            + " (most likely due to a circular import) (" + (pkgPath == null ? "unknown location" : pkgPath) + ")";
        else message = "cannot import name " + PyRuntime.pyRepr(name) + " from " + PyRuntime.pyRepr(pkgName) + " (" + (pkgPath == null ? "unknown location" : pkgPath) + ")";
        LinkedHashMap<String,Object> a = new LinkedHashMap<>();
        a.put("name", pkgName); a.put("path", pkgPath); a.put("name_from", name);
        throw new PyException("ImportError", new PyExcArgs(tuple(message), null, a));
    }

    /** {@code from m import *} in code whose names are looked up dynamically (exec'd modules). */
    @SuppressWarnings("unchecked")
    public static Object importStar(Object module, Object namespace) {
        Map<Object,Object> ns = (Map<Object,Object>) namespace;
        Object all = null;
        try { all = PyRuntime.getattr(module, "__all__"); } catch (PyException e) { if (!e.typeName.equals("AttributeError")) throw e; }
        if (all != null) {
            for (Object n : PyRuntime.iterable(all)) ns.put(n, PyRuntime.getattr(module, n));
            return null;
        }
        Object dict = PyRuntime.getattr(module, "__dict__");
        for (Object k : new ArrayList<>(((Map<Object,Object>) dict).keySet()))
            if (k instanceof String s && !s.startsWith("_")) ns.put(s, ((Map<Object,Object>) dict).get(s));
        return null;
    }

    // ---- bootstrap -------------------------------------------------------------------------------

    static String stdlibDir() {
        String dir = System.getenv("PYJVM_STDLIB");
        if (dir == null || dir.isEmpty()) dir = System.getProperty("pyjvm.stdlib");
        return dir == null || dir.isEmpty() ? null : dir;
    }

    private static synchronized void ensureBootstrap() {
        if (bootstrapped || bootstrapping) return;
        String stdlib = stdlibDir();
        if (stdlib == null)
            throw new PyException("ImportError", "run-time imports run CPython's importlib: set PYJVM_STDLIB to a CPython 3.13+ Lib directory "
                + "(the directory containing importlib/_bootstrap.py); the sources are read, not copied");
        bootstrapping = true;
        try {
            for (String n : BOOT_ORDER) PyRuntime.importNative(n);
            PyModule sys = (PyModule) PyRuntime.importNative("sys");
            PyModule imp = (PyModule) PyRuntime.importNative("_imp");
            PyModule boot = execSource("_frozen_importlib", Path.of(stdlib, "importlib", "_bootstrap.py"), "<frozen importlib._bootstrap>");
            execSource("_frozen_importlib_external", Path.of(stdlib, "importlib", "_bootstrap_external.py"), "<frozen importlib._bootstrap_external>");
            call(boot, "_install", sys, imp);
            call(boot, "_install_external_importers");
            JarImport.install(sys);
            // CPython 3.15's importlib raises the event itself (sys.audit in _find_and_load); 3.13 raises it from C
            boolean bootstrapAudits;
            try { bootstrapAudits = Files.readString(Path.of(stdlib, "importlib", "_bootstrap.py"), StandardCharsets.UTF_8).contains("sys.audit("); }
            catch (IOException e) { bootstrapAudits = false; }
            if (!bootstrapAudits) installImportAudit(boot);
            bootstrapModule = boot;
            bootstrapped = true;
        } finally {
            bootstrapping = false;
            if (!bootstrapped) {
                MODULES.remove("_frozen_importlib"); MODULES.remove("_frozen_importlib_external");
            }
        }
    }

    /**
     * CPython raises the "import" audit event (name, None, sys.path, sys.meta_path, sys.path_hooks) from C, before importlib's
     * _find_and_load, for every module that is not in sys.modules yet (or is still initializing), parents and from-list
     * submodules included. importlib runs here from source, so the same call is intercepted in its namespace.
     */
    private static void installImportAudit(PyModule boot) {
        Object original = PyRuntime.moduleGetattr(boot, "_find_and_load");
        boot.dict.put("_find_and_load", new NativeFunction("_find_and_load", (a, k) -> {
            if (SysExtras.auditing() && !a.isEmpty() && a.get(0) instanceof String name) {
                Object loaded;
                synchronized (MODULES) { loaded = MODULES.get(name); }
                if (loaded == null || initializing(loaded)) {
                    PyModule sys = (PyModule) MODULES.get("sys");
                    SysExtras.audit("import", name, null, sys.attrs.get("path"), sys.attrs.get("meta_path"), sys.attrs.get("path_hooks"));
                }
            }
            return PyRuntime.callFunction(original, new ArrayList<Object>(a), new LinkedHashMap<Object,Object>(k));
        }));
    }

    private static Object call(PyModule m, String fn, Object... args) {
        ArrayList<Object> a = new ArrayList<>(List.of(args));
        return PyRuntime.callFunction(PyRuntime.moduleGetattr(m, fn), a, new LinkedHashMap<Object,Object>());
    }

    private static PyModule execSource(String name, Path file, String filename) {
        String text;
        try { text = Files.readString(file, StandardCharsets.UTF_8); }
        catch (IOException e) { throw new PyException("ImportError", "cannot read " + file + ": " + e.getMessage()); }
        return execText(name, text, filename);
    }

    /** {@code _typing}: Python source plus the runtime's own {@code Generic}, the implicit base of PEP 695 classes. */
    private static PyModule typingModule() {
        ClassCache.bundleResource(ImportSupport.class, "embedded/_typing.py", "<_typing>", TypingSource.TEXT);   // compiled by the build (10c)
        PyModule impl = execText("_typing", TypingSource.TEXT, "<_typing>");   // helpers stay in impl's private namespace
        for (String sealedName : new String[]{"TypeVar", "ParamSpec", "TypeVarTuple", "TypeAliasType", "ParamSpecArgs", "ParamSpecKwargs", "NoDefaultType"})
            ((PyClass) impl.dict.get(sealedName)).sealed = true;   // immutable, not subclassable, like CPython's static types
        PyModule m = (PyModule) moduleCall(new ArrayList<Object>(List.of("_typing")), new LinkedHashMap<Object,Object>());
        for (String n : new String[]{"NoDefault", "ParamSpec", "ParamSpecArgs", "ParamSpecKwargs", "TypeAliasType", "TypeVar", "TypeVarTuple", "Union", "_idfunc"})
            if (impl.dict.containsKey(n)) m.dict.put(n, impl.dict.get(n));
        m.dict.put("__doc__", "Primitives and accelerators for the typing module.\n");
        register("_typing", m);
        PyClass generic = TypeParamsGeneric.GENERIC;
        for (String[] hook : new String[][]{{"__class_getitem__", "_generic_class_getitem_hook"}, {"__init_subclass__", "_generic_init_subclass_hook"}}) {
            Object fn = impl.dict.get(hook[1]);
            Object classmethod = PyRuntime.callFunction(PyRuntime.builtinType("classmethod"), new ArrayList<Object>(List.of(fn)), new LinkedHashMap<Object,Object>());
            PyRuntime.classAddAttr(generic, hook[0], classmethod);
        }
        PyRuntime.classAddAttr(generic, "_is_protocol", false);
        m.dict.put("Generic", generic);
        return m;
    }

    /** A module whose source is built into the runtime ({@code _typing}); it runs in a fresh module namespace. */
    static PyModule execText(String name, String text, String filename) { return execText(name, text, filename, null); }

    /** As above; {@code before} (may be null) sets module attributes before the body runs (CtypesSource: __path__, __package__). */
    static PyModule execText(String name, String text, String filename, java.util.function.Consumer<PyModule> before) {
        PyModule m = (PyModule) moduleCall(new ArrayList<Object>(List.of(name)), new LinkedHashMap<Object,Object>());
        if (before != null) before.accept(m);
        register(name, m);
        SysExtras.unaudited(() -> {   // runtime-internal modules (importlib's sources, _typing) have no CPython audit events
            PyCode code = (PyCode) ExecSupport.compileBuiltin(new ArrayList<Object>(List.of(text, filename, "exec")), new LinkedHashMap<Object,Object>());
            return ExecSupport.run("exec", code, m.dict, m.dict, "exec");
        });
        return m;
    }

    // ---- sys -------------------------------------------------------------------------------------

    static PyInstance namespaceObject(String type, LinkedHashMap<String,Object> fields) {
        PyClass cls = define("sys", type, null);
        finish(cls);
        PyInstance o = new PyInstance(cls);
        o.fields.putAll(fields);
        return o;
    }

    /** The import-related parts of the sys module. Called once when sys is created. */
    static void installSys(PyModule sys) {
        sys.attrs.put("modules", MODULES);
        ArrayList<Object> path = new ArrayList<>();
        String script = NativeModules.argv.length > 0 ? NativeModules.argv[0] : "";
        boolean hasDir = script.contains("/") || WINDOWS && script.contains("\\");
        Path dir = hasDir ? Path.of(script).toAbsolutePath().getParent() : Path.of("").toAbsolutePath();
        path.add(dir == null ? Path.of("").toAbsolutePath().toString() : dir.toString());
        String pp = System.getenv("PYTHONPATH");
        if (pp != null) for (String p : pp.split(java.io.File.pathSeparator)) if (!p.isEmpty()) path.add(p);
        // PYJVM_STDLIB_JAR: precompiled stdlib archives (tools/stdlib_status.py), searched after PYTHONPATH and before the stdlib
        // sources; an archive built by another compiler/runtime or language version is reported and ignored (JarImport)
        String jars = System.getenv("PYJVM_STDLIB_JAR");
        if (jars != null) for (String p : jars.split(java.io.File.pathSeparator)) if (!p.isEmpty()) path.add(p);
        String stdlib = stdlibDir();
        if (stdlib != null) path.add(stdlib);
        sys.attrs.put("path", path);
        sys.attrs.put("meta_path", new ArrayList<Object>());
        sys.attrs.put("path_hooks", new ArrayList<Object>());
        sys.attrs.put("path_importer_cache", new PyDict());
        boolean noWrite = System.getenv("PYTHONDONTWRITEBYTECODE") != null && !System.getenv("PYTHONDONTWRITEBYTECODE").isEmpty();
        sys.attrs.put("dont_write_bytecode", noWrite);
        sys.attrs.put("pycache_prefix", null);
        sys.attrs.put("warnoptions", new ArrayList<Object>());
        sys.attrs.put("_xoptions", new PyDict());
        sys.attrs.put("executable", System.getProperty("pyjvm.executable", "pyjvm"));
        if (stdlib != null) sys.attrs.put("_stdlib_dir", stdlib);
        String os = System.getProperty("os.name", "").toLowerCase();
        sys.attrs.put("platform", WINDOWS ? "win32" : os.contains("mac") ? "darwin" : "linux");
        TreeSet<String> builtin = new TreeSet<>(NATIVE_NAMES);
        sys.attrs.put("builtin_module_names", tupleOf(new ArrayList<Object>(builtin)));
        LinkedHashMap<String,Object> flags = new LinkedHashMap<>();
        for (String f : new String[]{"debug", "inspect", "interactive", "optimize", "dont_write_bytecode", "no_user_site", "no_site",
                "ignore_environment", "verbose", "bytes_warning", "quiet", "hash_randomization", "isolated", "dev_mode", "safe_path", "int_max_str_digits", "warn_default_encoding", "gil", "thread_inherit_context", "context_aware_warnings"})
            flags.put(f, f.equals("dont_write_bytecode") ? (noWrite ? 1L : 0L) : f.equals("int_max_str_digits") ? 4300L : 0L);
        sys.attrs.put("flags", namespaceObject("flags", flags));
        LinkedHashMap<String,Object> impl = new LinkedHashMap<>();
        impl.put("name", "pyjvm"); impl.put("cache_tag", null);
        impl.put("version", sys.attrs.get("version_info"));
        impl.put("hexversion", ((long) LangVersion.MAJOR << 24) | ((long) LangVersion.MINOR << 16) | 0xf0L);
        sys.attrs.put("implementation", namespaceObject("SimpleNamespace", impl));
        fn(sys, "audit", (a, k) -> null);
        fn(sys, "getfilesystemencoding", (a, k) -> "utf-8");
        fn(sys, "getfilesystemencodeerrors", (a, k) -> "surrogateescape");
        if (!sys.attrs.containsKey("getdefaultencoding")) fn(sys, "getdefaultencoding", (a, k) -> "utf-8");
        fn(sys, "intern", (a, k) -> a.get(0));
        sys.lazyAttrs = attr -> {
            if (!bootstrapped && !bootstrapping && stdlibDir() != null && (attr.equals("meta_path") || attr.equals("path_hooks") || attr.equals("path_importer_cache"))) {
                sys.lazyAttrs = null;
                ensureBootstrap();
            }
        };
    }
}
