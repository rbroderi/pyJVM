// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.NativeTypes.finish;
import static pyjvm315.runtime.NativeTypes.method;
import static pyjvm315.runtime.NativeTypes.methodVarKw;

import java.math.BigInteger;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;

/**
 * The parts of the sys module beyond imports, streams and frames: structseq values (version_info, flags,
 * float_info, ...), the interpreter limits and hooks, audit hooks, sizeof and the CPython-version dependent stubs.
 */
final class SysExtras {
    private SysExtras() {}

    // ---------- structseq: a tuple subclass with named fields ----------

    private static final Map<String, PyClass> SEQ_CLASSES = new java.util.concurrent.ConcurrentHashMap<>();

    /**
     * The structseq types CPython refuses to instantiate from Python ({@code cannot create 'sys.flags' instances}, also
     * through {@code copy.copy}); the others are built by {@link #seqNew}. Measured on 3.13/3.14/3.15.
     */
    private static final java.util.Set<String> NOT_CREATABLE = java.util.Set.of("flags", "version_info", "getwindowsversion");

    /**
     * A structseq class: a tuple of the first {@code visible} names, the remaining names being attributes only. Like
     * CPython's static structseq types (measured on 3.13/3.14/3.15): sealed (no subclass, no instance {@code __dict__}),
     * read-only fields, {@code __reduce__} giving {@code (type, (visible tuple, {hidden fields}))}, CPython's
     * {@code tuple index out of range}. {@code asyncgen_hooks} is a builtins type in CPython; the others are in sys.
     */
    private static PyClass seqClass(String name, String[] names, int visible) {
        return SEQ_CLASSES.computeIfAbsent(name, n -> {
            PyClass cls = (PyClass) PyRuntime.classCreate(n, n.equals("asyncgen_hooks") ? "builtins" : "sys");
            PyRuntime.classAddBase(cls, PyRuntime.builtinType("tuple"));
            method(cls, SysExtras.class, "__repr__", "seqRepr", "self");
            method(cls, SysExtras.class, "__reduce__", "seqReduce", "self");
            method(cls, SysExtras.class, "__dir__", "seqDir", "self");
            method(cls, SysExtras.class, "__getitem__", "seqGetitem", "self,key");
            method(cls, SysExtras.class, "__setattr__", "seqSetattr", "self,name,value");
            method(cls, SysExtras.class, "__delattr__", "seqDelattr", "self,name");
            PyRuntime.classAddMethodEx(cls, "__new__", SysExtras.class, "seqNew", "static", "", "cls", "", "args", "kwargs",
                new PyDict(), "<native>", 0L);
            PyRuntime.classAddAttr(cls, "__new__", cls.methods.get("__new__").function);
            methodVarKw(cls, SysExtras.class, "__replace__", "seqReplace", "self", "args", "kwargs", new PyDict());
            PyTuple match = new PyTuple();
            for (int i = 0; i < visible; i++) match.items.add(names[i]);
            PyRuntime.classAddAttr(cls, "n_sequence_fields", (long) visible);
            PyRuntime.classAddAttr(cls, "n_fields", (long) names.length);
            PyRuntime.classAddAttr(cls, "n_unnamed_fields", 0L);
            PyRuntime.classAddAttr(cls, "__match_args__", match);
            finish(cls);
            NativeTypes.seal(cls);   // a static type: no subclasses, no __dict__, and the __setattr__ above is honoured
            return cls;
        });
    }

    /** CPython's tp_name: {@code sys.flags}, but {@code asyncgen_hooks} for the builtins type. */
    private static String seqTypeName(PyClass cls) {
        return cls.moduleName.equals("builtins") ? cls.name : cls.moduleName + "." + cls.name;
    }

    /** {@code (type, (visible tuple, {hidden field: value}))}, the shape CPython gives (measured). */
    static Object seqReduce(Object self) {
        PyInstance o = (PyInstance) self;
        PyTuple visible = new PyTuple();
        visible.items.addAll(((PyTuple) o.payload).items);
        PyDict hidden = new PyDict();
        int i = 0;
        for (Map.Entry<String, Object> e : o.fields.entrySet()) {
            if (i++ >= visible.items.size()) hidden.put(e.getKey(), e.getValue());
        }
        PyTuple args = new PyTuple();
        args.items.add(visible);
        args.items.add(hidden);
        PyTuple out = new PyTuple();
        out.items.add(o.cls);
        out.items.add(args);
        return out;
    }

    /**
     * {@code dir(instance)} as CPython 3.13/3.14/3.15 give it for every sys structseq (measured, the same on each lane): tuple's
     * names, the structseq names, then every field, hidden ones included.
     */
    private static final List<String> SEQ_DIR = List.of("__add__", "__class__", "__class_getitem__", "__contains__", "__delattr__",
        "__dir__", "__doc__", "__eq__", "__format__", "__ge__", "__getattribute__", "__getitem__", "__getnewargs__", "__getstate__",
        "__gt__", "__hash__", "__init__", "__init_subclass__", "__iter__", "__le__", "__len__", "__lt__", "__match_args__", "__mul__",
        "__ne__", "__new__", "__reduce__", "__reduce_ex__", "__replace__", "__repr__", "__rmul__", "__setattr__", "__sizeof__",
        "__str__", "__subclasshook__", "count", "index", "n_fields", "n_sequence_fields", "n_unnamed_fields");

    static Object seqDir(Object self) {
        java.util.LinkedHashSet<Object> names = new java.util.LinkedHashSet<>(SEQ_DIR);
        names.addAll(((PyInstance) self).fields.keySet());
        return new ArrayList<>(names);
    }

    /** {@code copy.replace(w, **changes)}: a new value with the named fields changed; CPython's texts (measured, every lane). */
    @SuppressWarnings("unchecked")
    public static Object seqReplace(Object self, Object argsObj, Object kwargsObj) {
        PyInstance o = (PyInstance) self;
        if (!((PyTuple) argsObj).items.isEmpty()) throw new PyException("TypeError", "__replace__() takes no positional arguments");
        Map<Object, Object> kw = new LinkedHashMap<>((Map<Object, Object>) kwargsObj);
        String[] names = o.fields.keySet().toArray(new String[0]);
        Object[] values = new Object[names.length];
        for (int i = 0; i < names.length; i++) values[i] = kw.containsKey(names[i]) ? kw.remove(names[i]) : o.fields.get(names[i]);
        if (!kw.isEmpty()) {
            List<Object> bad = new ArrayList<>(kw.keySet());
            throw new PyException("TypeError", "Got unexpected field name(s): " + PyRuntime.pyRepr(bad));
        }
        return seq(o.cls.name, names, ((PyTuple) o.payload).items.size(), values);
    }

    /** Item access on the tuple part; an int index out of range raises CPython's {@code tuple index out of range}. */
    static Object seqGetitem(Object self, Object key) {
        List<Object> items = ((PyTuple) ((PyInstance) self).payload).items;
        if (key instanceof Long || key instanceof Boolean) {
            long i = key instanceof Boolean b ? (b ? 1 : 0) : (Long) key;
            if (i < 0) i += items.size();
            if (i < 0 || i >= items.size()) throw new PyException("IndexError", "tuple index out of range");
            return items.get((int) i);
        }
        return PyRuntime.getitem(((PyInstance) self).payload, key);
    }

    /** Set and delete give CPython's texts (measured on 3.13/3.14/3.15), as {@code PosixStructSeq} does. */
    static Object seqSetattr(Object self, Object name, Object value) { throw seqReadonly(self, name); }

    static Object seqDelattr(Object self, Object name) { throw seqReadonly(self, name); }

    private static PyException seqReadonly(Object self, Object nameObj) {
        PyInstance o = (PyInstance) self;
        String name = (String) nameObj;
        if (o.fields.containsKey(name)) return new PyException("AttributeError", "readonly attribute");
        String full = seqTypeName(o.cls);
        if (o.cls.lookupAttr(name) != PyRuntime.MISSING) {
            return new PyException("AttributeError", "'" + full + "' object attribute '" + name + "' is read-only");
        }
        return new PyException("AttributeError", "'" + full + "' object has no attribute '" + name + "' and no __dict__ for setting new attributes");
    }

    /**
     * {@code type(sequence, dict=None)} for the creatable types, with CPython's texts (the same rules as
     * {@code PosixStructSeq.seqNew}; every creatable sys type has all its fields in the tuple part); the others raise
     * {@code cannot create '<type>' instances}.
     */
    @SuppressWarnings("unchecked")
    public static Object seqNew(Object clsObj, Object argsObj, Object kwargsObj) {
        PyClass cls = (PyClass) clsObj;
        String full = seqTypeName(cls);
        if (NOT_CREATABLE.contains(cls.name)) throw new PyException("TypeError", "cannot create '" + full + "' instances");
        List<Object> args = ((PyTuple) argsObj).items;
        Map<Object, Object> kw = (Map<Object, Object>) kwargsObj;
        Object seq = null, dict = null;
        boolean haveSeq = false, haveDict = false;
        int given = args.size() + kw.size();
        if (given > 2) throw new PyException("TypeError", "structseq() takes at most 2 arguments (" + given + " given)");
        if (!args.isEmpty()) { seq = args.get(0); haveSeq = true; }
        if (args.size() > 1) { dict = args.get(1); haveDict = true; }
        for (Map.Entry<Object, Object> e : kw.entrySet()) {
            if ("sequence".equals(e.getKey())) {
                if (haveSeq) throw new PyException("TypeError", "argument for structseq() given by name ('sequence') and position (1)");
                seq = e.getValue(); haveSeq = true;
            } else if ("dict".equals(e.getKey())) {
                if (haveDict) throw new PyException("TypeError", "argument for structseq() given by name ('dict') and position (2)");
                dict = e.getValue(); haveDict = true;
            } else throw new PyException("TypeError", "structseq() got an unexpected keyword argument '" + e.getKey() + "'");
        }
        if (!haveSeq) throw new PyException("TypeError", "structseq() missing required argument 'sequence' (pos 1)");
        java.util.Iterator<?> it;
        try {
            it = PyRuntime.iterable(seq).iterator();
        } catch (PyException e) {
            if (e.typeName.equals("TypeError")) throw new PyException("TypeError", "constructor requires a sequence");
            throw e;
        }
        List<Object> items = new ArrayList<>();
        while (it.hasNext()) items.add(it.next());
        if (haveDict && !(NativeSubclass.unwrap(dict) instanceof PyDict)) {
            throw new PyException("TypeError", full + "() takes a dict as second arg, if any");
        }
        PyTuple match = (PyTuple) cls.attrs.get("__match_args__");
        int n = match.items.size();
        if (items.size() != n) {
            throw new PyException("TypeError", full + "() takes a " + n + "-sequence (" + items.size() + "-sequence given)");
        }
        if (haveDict && !((PyDict) NativeSubclass.unwrap(dict)).isEmpty()) {
            throw new PyException("TypeError", full + "() got duplicate or unexpected field name(s)");
        }
        String[] names = new String[n];
        for (int i = 0; i < n; i++) names[i] = (String) match.items.get(i);
        return seq(cls.name, names, n, items.toArray());
    }

    static PyInstance seq(String name, String[] names, int visible, Object... values) {
        PyClass cls = seqClass(name, names, visible);
        PyInstance o = PyInstance.create(cls);
        PyTuple t = new PyTuple();
        for (int i = 0; i < visible; i++) t.items.add(values[i]);
        o.payload = t;
        for (int i = 0; i < names.length; i++) o.fields.put(names[i], values[i]);
        return o;
    }

    static Object seqRepr(Object self) {
        PyInstance o = (PyInstance) self;
        PyTuple t = (PyTuple) o.payload;
        PyTuple match = (PyTuple) o.cls.attrs.get("__match_args__");
        StringBuilder sb = new StringBuilder(seqTypeName(o.cls)).append('(');
        for (int i = 0; i < t.items.size(); i++) {
            if (i > 0) sb.append(", ");
            sb.append(match.items.get(i)).append('=').append(PyRuntime.pyRepr(t.items.get(i)));
        }
        return sb.append(')').toString();
    }

    private static final String[] VERSION_FIELDS = {"major", "minor", "micro", "releaselevel", "serial"};
    private static final String[] FLOAT_FIELDS = {"max", "max_exp", "max_10_exp", "min", "min_exp", "min_10_exp", "dig", "mant_dig", "epsilon", "radix", "rounds"};
    private static final String[] HASH_FIELDS = {"width", "modulus", "inf", "nan", "imag", "algorithm", "hash_bits", "seed_bits", "cutoff"};
    private static final String[] INT_FIELDS = {"bits_per_digit", "sizeof_digit", "default_max_str_digits", "str_digits_check_threshold"};
    private static final String[] THREAD_FIELDS = {"name", "lock", "version"};
    private static final String[] HOOK_FIELDS = {"firstiter", "finalizer"};

    static PyInstance versionInfo() {
        return seq("version_info", VERSION_FIELDS, 5, (long) LangVersion.MAJOR, (long) LangVersion.MINOR, 0L, "final", 0L);
    }

    static long hexversion() { return ((long) LangVersion.MAJOR << 24) | ((long) LangVersion.MINOR << 16) | 0xf0L; }

    static PyInstance flags(boolean noWrite) {
        List<String> names = new ArrayList<>(List.of("debug", "inspect", "interactive", "optimize", "dont_write_bytecode", "no_user_site", "no_site",
                "ignore_environment", "verbose", "bytes_warning", "quiet", "hash_randomization", "isolated", "dev_mode", "utf8_mode",
                "warn_default_encoding", "safe_path", "int_max_str_digits"));
        int visible = names.size();
        names.add("gil");
        if (LangVersion.atLeast(3, 14)) { names.add("thread_inherit_context"); names.add("context_aware_warnings"); }
        Object[] values = new Object[names.size()];
        for (int i = 0; i < values.length; i++) {
            String f = names.get(i);
            values[i] = switch (f) {
                case "dont_write_bytecode" -> noWrite ? 1L : 0L;
                case "hash_randomization", "gil" -> 1L;
                case "utf8_mode" -> LocaleModule.utf8Mode() ? 1L : 0L;
                case "int_max_str_digits" -> 4300L;
                case "dev_mode", "safe_path" -> (Object) false;
                default -> 0L;
            };
        }
        return seq("flags", names.toArray(new String[0]), visible, values);
    }

    // ---------- types.SimpleNamespace ----------

    private static PyClass nsClass;

    /** The class behind types.SimpleNamespace (types.py takes it from type(sys.implementation)). */
    static synchronized PyClass namespaceClass() {
        if (nsClass == null) {
            PyClass cls = NativeTypes.define("types", "SimpleNamespace", null);
            methodVarKw(cls, SysExtras.class, "__init__", "nsInit", "self", "args", "kwargs", new PyDict());
            method(cls, SysExtras.class, "__repr__", "nsRepr", "self");
            method(cls, SysExtras.class, "__eq__", "nsEq", "self,other");
            finish(cls);
            nsClass = cls;
        }
        return nsClass;
    }

    static PyInstance namespace(Map<String, Object> fields) {
        PyInstance o = PyInstance.create(namespaceClass());
        o.fields.putAll(fields);
        return o;
    }

    static Object nsInit(Object self, Object args, Object kwargs) {
        if (!((PyTuple) args).items.isEmpty()) throw new PyException("TypeError", "no positional arguments expected");
        for (Map.Entry<?, ?> e : ((PyDict) kwargs).entrySet()) {
            if (!(e.getKey() instanceof String key)) throw new PyException("TypeError", "keywords must be strings");
            ((PyInstance) self).fields.put(key, e.getValue());
        }
        return null;
    }

    static Object nsRepr(Object self) {
        StringBuilder sb = new StringBuilder("namespace(");
        boolean first = true;
        for (Map.Entry<String, Object> e : ((PyInstance) self).fields.entrySet()) {
            if (!first) sb.append(", ");
            first = false;
            sb.append(e.getKey()).append('=').append(PyRuntime.pyRepr(e.getValue()));
        }
        return sb.append(')').toString();
    }

    static Object nsEq(Object self, Object other) {
        if (!(other instanceof PyInstance o) || o.cls != ((PyInstance) self).cls) return PyRuntime.NOT_IMPLEMENTED;
        return ((PyInstance) self).fields.equals(o.fields);
    }

    // ---------- limits and settings ----------

    private static volatile long recursionLimit = 1000;
    /** sys.getrecursionlimit(): the most Python frames one thread may have active (module frame included). */
    static long recursionLimit() { return recursionLimit; }
    private static volatile long dlopenFlags = 2;
    private static volatile long originDepth = 0;
    /** sys.get_int_max_str_digits(); 0 disables the limit. */
    static volatile long intMaxStrDigits = 4300;
    private static volatile Object asyncFirstiter, asyncFinalizer;
    private static final CopyOnWriteArrayList<Object> AUDIT_HOOKS = new CopyOnWriteArrayList<>();

    /** Enforce sys.set_int_max_str_digits for a string to int conversion of {@code digits} decimal digits. */
    static void checkIntStrDigits(int digits) {
        long limit = intMaxStrDigits;
        if (limit > 0 && digits > limit)
            throw new PyException("ValueError", "Exceeds the limit (" + limit + " digits) for integer string conversion: value has " + digits
                + " digits; use sys.set_int_max_str_digits() to increase the limit");
    }

    /** Whether any audit hook is installed (callers skip building the event arguments when none is). */
    static boolean auditing() { return !AUDIT_HOOKS.isEmpty() && QUIET.get()[0] == 0; }

    /** Depth of runtime-internal work (compiling importlib's own sources, _typing) that CPython does not report as events. */
    private static final ThreadLocal<int[]> QUIET = ThreadLocal.withInitial(() -> new int[1]);

    /** Run {@code body} without raising audit events: the runtime's own bootstrap has no CPython counterpart. */
    static <T> T unaudited(java.util.function.Supplier<T> body) {
        int[] depth = QUIET.get();
        depth[0]++;
        try { return body.get(); } finally { depth[0]--; }
    }

    /** Raise an audit event (also usable from the runtime): calls every hook added with sys.addaudithook. */
    static void audit(String event, Object... args) {
        if (!auditing()) return;
        PyTuple t = new PyTuple();
        for (Object a : args) t.items.add(a);
        for (Object hook : AUDIT_HOOKS)
            PyRuntime.callFunction(hook, new ArrayList<Object>(List.of(event, t)), new LinkedHashMap<Object, Object>());
    }

    private static long intArg(Object v) {
        if (v instanceof Boolean b) return b ? 1 : 0;
        if (v instanceof Long l) return l;
        if (v instanceof BigInteger) throw new PyException("OverflowError", "Python int too large to convert to C int");
        throw new PyException("TypeError", "'" + PyRuntime.typeName(v) + "' object cannot be interpreted as an integer");
    }

    private static void fn(PyModule m, String name, NativeFunction.Body body) { m.attrs.put(name, new NativeFunction(name, body)); }

    private static void noArgs(String name, List<Object> a) {
        if (!a.isEmpty()) throw new PyException("TypeError", name + "() takes no arguments (" + a.size() + " given)");
    }

    static Object sizeof(Object o) {
        if (o == null) return 16L;
        if (o instanceof Boolean || o instanceof Long) return 28L;
        if (o instanceof BigInteger b) return 24L + 4L * ((b.abs().bitLength() + 29) / 30);
        if (o instanceof Double) return 24L;
        if (o instanceof String s) return 49L + s.length();
        if (o instanceof PyTuple t) return 40L + 8L * t.items.size();
        if (o instanceof List<?> l) return 56L + 8L * l.size();
        if (o instanceof PyDict d) return 64L + 32L * d.size();
        if (o instanceof PyBytes b) return 33L + b.data.length;
        if (o instanceof java.util.Set<?> s) return 216L + 16L * s.size();
        return 16L;
    }

    private static final String STDLIB_NAMES =
        "__future__ _abc _aix_support _android_support _apple_support _ast _ast_unparse _asyncio _bisect _blake2 _bz2 " +
        "_codecs _codecs_cn _codecs_hk _codecs_iso2022 _codecs_jp _codecs_kr _codecs_tw _collections _collections_abc " +
        "_colorize _compat_pickle _contextvars _csv _ctypes _curses _curses_panel _datetime _dbm _decimal _elementtree " +
        "_frozen_importlib _frozen_importlib_external _functools _gdbm _hashlib _heapq _hmac _imp _interpchannels " +
        "_interpqueues _interpreters _io _ios_support _json _locale _lsprof _lzma _markupbase _math_integer _md5 " +
        "_multibytecodec _multiprocessing _opcode _opcode_metadata _operator _osx_support _overlapped _pickle " +
        "_posixshmem _posixsubprocess _py_abc _py_warnings _pydatetime _pydecimal _pyio _pylong _pyrepl _queue _random " +
        "_remote_debugging _scproxy _sha1 _sha2 _sha3 _signal _sitebuiltins _socket _sqlite3 _sre _ssl _stat " +
        "_statistics _string _strptime _struct _suggestions _symtable _sysconfig _thread _threading_local _tkinter " +
        "_tokenize _tracemalloc _types _typing _uuid _warnings _weakref _weakrefset _winapi _wmi _zoneinfo _zstd abc " +
        "annotationlib antigravity argparse array ast asyncio atexit base64 bdb binascii bisect builtins bz2 cProfile " +
        "calendar cmath cmd code codecs codeop collections colorsys compileall compression concurrent configparser " +
        "contextlib contextvars copy copyreg csv ctypes curses dataclasses datetime dbm decimal difflib dis doctest " +
        "email encodings ensurepip enum errno faulthandler fcntl filecmp fileinput fnmatch fractions ftplib functools " +
        "gc genericpath getopt getpass gettext glob graphlib grp gzip hashlib heapq hmac html http idlelib imaplib " +
        "importlib inspect io ipaddress itertools json keyword linecache locale logging lzma mailbox marshal math " +
        "mimetypes mmap modulefinder msvcrt multiprocessing netrc nt ntpath nturl2path numbers opcode operator optparse " +
        "os pathlib pdb pickle pickletools pkgutil platform plistlib poplib posix posixpath pprint profile profiling " +
        "pstats pty pwd py_compile pyclbr pydoc pydoc_data pyexpat queue quopri random re readline reprlib resource " +
        "rlcompleter runpy sched secrets select selectors shelve shlex shutil signal site smtplib socket socketserver " +
        "sqlite3 ssl stat statistics string stringprep struct subprocess symtable sys sysconfig syslog tabnanny tarfile " +
        "tempfile termios textwrap this threading time timeit tkinter token tokenize tomllib trace traceback " +
        "tracemalloc tty turtle turtledemo types typing unicodedata unittest urllib uuid venv warnings wave weakref " +
        "webbrowser winreg winsound wsgiref xml xmlrpc zipapp zipfile zipimport zlib zoneinfo ";

    static void install(PyModule m) {
        PyRuntime.importNative("builtins");
        Object stdlibDir = m.attrs.get("_stdlib_dir");
        String prefix = System.getProperty("pyjvm.prefix");
        if (prefix == null && stdlibDir instanceof String s && java.nio.file.Path.of(s).getParent() != null) prefix = java.nio.file.Path.of(s).getParent().toString();
        if (prefix == null) prefix = "/usr";
        for (String n : new String[]{"prefix", "exec_prefix", "base_prefix", "base_exec_prefix"}) m.attrs.put(n, prefix);
        // CPython on Windows: platlibdir is "DLLs" and there is no abiflags
        m.attrs.put("platlibdir", ImportSupport.WINDOWS ? "DLLs" : "lib");
        if (!ImportSupport.WINDOWS) m.attrs.put("abiflags", "");
        // CPython on Windows: the module handle of its own DLL; here the JVM's (plan 1.7). Not set elsewhere, and
        // WindowsNative is named only behind the Windows check, so sys on Linux is unchanged.
        if (ImportSupport.WINDOWS) m.attrs.put("dllhandle", WindowsNative.jvmModuleHandle());
        // CPython on Windows only: sys.getwindowsversion(), cached in sys._cached_windows_version as sysmodule.c does.
        // WindowsVersion is named only in this lambda body, so sys on Linux neither loads it nor has the function.
        // __module__ 'sys' (the module is the function's __self__) and __text_signature__ '($module, /)', measured on every lane.
        if (ImportSupport.WINDOWS) {
            NativeFunction gwv = new NativeFunction("getwindowsversion", (a, k) -> {
                // METH_NOARGS: keywords are refused before positional arguments
                if (k != null && !k.isEmpty()) throw new PyException("TypeError", "sys.getwindowsversion() takes no keyword arguments");
                if (!a.isEmpty()) throw new PyException("TypeError", "sys.getwindowsversion() takes no arguments (" + a.size() + " given)");
                String[] names = {"major", "minor", "build", "platform", "service_pack", "service_pack_major",
                    "service_pack_minor", "suite_mask", "product_type", "platform_version"};
                if (m.attrs.get("_cached_windows_version") instanceof PyInstance c && c.cls == seqClass("getwindowsversion", names, 5)) return c;
                WindowsVersion.Result r = WindowsVersion.query();
                if (r.status() != 0) throw new PyException("OSError", String.format("sys.getwindowsversion: RtlGetVersion failed with NTSTATUS 0x%08X", r.status()));
                Object[] v = r.values();
                long[] pv = (long[]) v[9];
                v[9] = tuple(pv[0], pv[1], pv[2]);
                PyInstance w = seq("getwindowsversion", names, 5, v);
                m.attrs.put("_cached_windows_version", w);
                return w;
            }, m);
            gwv.attrs.put("__text_signature__", "($module, /)");
            m.attrs.put("getwindowsversion", gwv);
        }
        m.attrs.put("float_repr_style", "short");
        m.attrs.put("api_version", 1013L);
        m.attrs.put("hexversion", hexversion());
        m.attrs.put("copyright", "Copyright (c) 2001 Python Software Foundation.\nAll Rights Reserved.\n\nCopyright (c) pyJVM contributors.");
        m.attrs.put("version", LangVersion.MAJOR + "." + LangVersion.MINOR + ".0 (main, Jan  1 2026, 00:00:00) [pyJVM]");
        PyInstance vi = versionInfo();
        m.attrs.put("version_info", vi);
        Object base = m.attrs.get("executable");
        m.attrs.put("_base_executable", base == null ? "pyjvm" : base);
        m.attrs.put("_framework", "");
        m.attrs.put("_home", null);
        m.attrs.put("_git", tuple("pyJVM", "", ""));
        m.attrs.put("__name__", "sys");
        m.attrs.put("__package__", "");
        m.attrs.put("__doc__", "This module provides access to some objects used or maintained by the\ninterpreter and to functions that interact strongly with the interpreter.");
        m.attrs.put("__loader__", null);
        m.attrs.put("__spec__", null);
        ArrayList<Object> orig = new ArrayList<>();
        orig.add(System.getProperty("pyjvm.executable", "pyjvm"));
        for (String a : NativeModules.argv) orig.add(a);
        m.attrs.put("orig_argv", orig);
        boolean noWrite = Boolean.TRUE.equals(m.attrs.get("dont_write_bytecode"));
        m.attrs.put("flags", flags(noWrite));
        ArrayList<Object> names = new ArrayList<>(List.of(STDLIB_NAMES.trim().split(" ")));
        if (!LangVersion.atLeast(3, 15)) names.addAll(List.of("_compression", "sre_compile", "sre_constants", "sre_parse"));
        m.attrs.put("stdlib_module_names", new PyFrozenSet(names));

        m.attrs.put("float_info", seq("float_info", FLOAT_FIELDS, 11, Double.MAX_VALUE, 1024L, 308L, Double.MIN_NORMAL, -1021L, -307L, 15L, 53L, Math.ulp(1.0), 2L, 1L));
        m.attrs.put("hash_info", seq("hash_info", HASH_FIELDS, 9, 64L, 2305843009213693951L, 314159L, 0L, 1000003L, "siphash13", 64L, 128L, 0L));
        m.attrs.put("int_info", seq("int_info", INT_FIELDS, 4, 30L, 4L, 4300L, 640L));
        m.attrs.put("thread_info", seq("thread_info", THREAD_FIELDS, 3, "pthread", LangVersion.atLeast(3, 14) ? "pymutex" : "semaphore", "NPTL 2.39"));

        // implementation: version and hexversion follow the interpreter
        if (m.attrs.get("implementation") instanceof PyInstance old) {
            LinkedHashMap<String, Object> f = new LinkedHashMap<>(old.fields);
            PyInstance pi = namespace(f);
            m.attrs.put("implementation", pi);
            pi.fields.put("version", vi);
            pi.fields.put("hexversion", hexversion());
            String osName = System.getProperty("os.name", "").toLowerCase(), arch = System.getProperty("os.arch", "");
            if (osName.contains("linux")) pi.fields.put("_multiarch", (arch.equals("aarch64") ? "aarch64" : arch.equals("amd64") || arch.equals("x86_64") ? "x86_64" : arch) + "-linux-gnu");
            if (LangVersion.atLeast(3, 14)) pi.fields.put("supports_isolated_interpreters", false);
        }

        fn(m, "getrecursionlimit", (a, k) -> { noArgs("getrecursionlimit", a); return recursionLimit; });
        fn(m, "setrecursionlimit", (a, k) -> {
            if (a.size() != 1) throw new PyException("TypeError", "setrecursionlimit() takes exactly one argument (" + a.size() + " given)");
            long n = intArg(a.get(0));
            if (n < 1) throw new PyException("ValueError", "recursion limit must be greater or equal than 1");
            long depth = PyRuntime.logicalFrameDepth();
            if (depth >= n) throw new PyException("RecursionError", "cannot set the recursion limit to " + n + " at the recursion depth " + depth + ": the limit is too low");
            recursionLimit = n;
            return null;
        });
        fn(m, "getrefcount", (a, k) -> {
            if (a.size() != 1) throw new PyException("TypeError", "getrefcount() takes exactly one argument (" + a.size() + " given)");
            return 2L;
        });
        fn(m, "is_finalizing", (a, k) -> false);
        fn(m, "getallocatedblocks", (a, k) -> Math.max(1L, (Runtime.getRuntime().totalMemory() - Runtime.getRuntime().freeMemory()) / 64));
        fn(m, "getunicodeinternedsize", (a, k) -> 0L);
        fn(m, "_is_interned", (a, k) -> {
            if (a.size() != 1 || !(a.get(0) instanceof String s)) throw new PyException("TypeError", "_is_interned() argument must be str");
            return s == s.intern();
        });
        fn(m, "intern", (a, k) -> {
            if (a.size() != 1) throw new PyException("TypeError", "intern() takes exactly one argument (" + a.size() + " given)");
            if (!(a.get(0) instanceof String s)) throw new PyException("TypeError", "intern() argument must be str, not " + PyRuntime.typeName(a.get(0)));
            return s.intern();
        });
        fn(m, "getsizeof", (a, k) -> {
            Object dflt = k.get("default");
            boolean hasDefault = k.containsKey("default");
            if (a.size() > 2 || a.isEmpty() && !k.containsKey("object")) throw new PyException("TypeError", "getsizeof expected at most 2 arguments, got " + a.size());
            if (a.size() == 2) { dflt = a.get(1); hasDefault = true; }
            Object o = a.isEmpty() ? k.get("object") : a.get(0);
            Object sz;
            try {
                // __sizeof__ is looked up on type(o): a class's own attribute lookup finds object.__sizeof__ unbound (C1 ticket 8)
                if (o instanceof PyClass c && c.metaclass == null) return sizeof(o);
                Object meth = PyRuntime.getattr(o instanceof PyClass c ? c.metaclass : o, "__sizeof__");
                ArrayList<Object> margs = new ArrayList<Object>();
                if (o instanceof PyClass) margs.add(o);
                sz = PyRuntime.callFunction(meth, margs, new LinkedHashMap<Object, Object>());
                if (!(sz instanceof Long) && !(sz instanceof BigInteger) && !(sz instanceof Boolean))
                    throw new PyException("TypeError", "'" + PyRuntime.typeName(sz) + "' object cannot be interpreted as an integer");
                if (PyRuntime.bigInt(sz).signum() < 0) throw new PyException("ValueError", "__sizeof__() should return >= 0");
                if (o instanceof PyInstance || o instanceof PyClass) sz =PyRuntime.bigInt(sz).longValue() + 16L;
            } catch (PyException e) {
                if (e.typeName.equals("AttributeError")) sz = sizeof(o);
                else if (hasDefault && e.typeName.equals("TypeError")) return dflt;
                else throw e;
            }
            return sz;
        });
        fn(m, "call_tracing", (a, k) -> {
            if (a.size() != 2) throw new PyException("TypeError", "call_tracing expected 2 arguments, got " + a.size());
            if (!(a.get(1) instanceof PyTuple t)) throw new PyException("TypeError", "call_tracing(): argument 'args' must be tuple, not " + PyRuntime.typeName(a.get(1)));
            return PyRuntime.callFunction(a.get(0), new ArrayList<Object>(t.items), new LinkedHashMap<Object, Object>());
        });
        fn(m, "getdlopenflags", (a, k) -> dlopenFlags);
        fn(m, "setdlopenflags", (a, k) -> { dlopenFlags = intArg(a.get(0)); return null; });
        fn(m, "get_coroutine_origin_tracking_depth", (a, k) -> originDepth);
        fn(m, "set_coroutine_origin_tracking_depth", (a, k) -> {
            long d = intArg(a.isEmpty() ? k.get("depth") : a.get(0));
            if (d < 0) throw new PyException("ValueError", "depth must be >= 0");
            originDepth = d;
            return null;
        });
        fn(m, "get_int_max_str_digits", (a, k) -> intMaxStrDigits);
        fn(m, "set_int_max_str_digits", (a, k) -> {
            long d = intArg(a.isEmpty() ? k.get("maxdigits") : a.get(0));
            if (d != 0 && d < 640) throw new PyException("ValueError", "maxdigits must be >= 640 or 0 for unlimited");
            intMaxStrDigits = d;
            return null;
        });
        fn(m, "get_asyncgen_hooks", (a, k) -> seq("asyncgen_hooks", HOOK_FIELDS, 2, asyncFirstiter, asyncFinalizer));
        fn(m, "set_asyncgen_hooks", (a, k) -> {
            Object first = a.size() > 0 ? a.get(0) : k.containsKey("firstiter") ? k.get("firstiter") : asyncFirstiter;
            Object fin = a.size() > 1 ? a.get(1) : k.containsKey("finalizer") ? k.get("finalizer") : asyncFinalizer;
            if (first != null && !Boolean.TRUE.equals(PyRuntime.callable_(first))) throw new PyException("TypeError", "callable firstiter expected, got " + PyRuntime.typeName(first));
            if (fin != null && !Boolean.TRUE.equals(PyRuntime.callable_(fin))) throw new PyException("TypeError", "callable finalizer expected, got " + PyRuntime.typeName(fin));
            asyncFirstiter = first;
            asyncFinalizer = fin;
            return null;
        });
        fn(m, "audit", (a, k) -> {
            if (a.isEmpty()) throw new PyException("TypeError", "audit() missing 1 required positional argument: 'event'");
            if (!(a.get(0) instanceof String ev)) throw new PyException("TypeError", "audit() argument 'event' must be str, not " + PyRuntime.typeName(a.get(0)));
            audit(ev, a.subList(1, a.size()).toArray());
            return null;
        });
        fn(m, "addaudithook", (a, k) -> {
            if (a.size() != 1) throw new PyException("TypeError", "addaudithook() takes exactly one argument (" + a.size() + " given)");
            audit("sys.addaudithook");   // reported to the hooks already installed; a hook that raises Exception vetoes the new one
            AUDIT_HOOKS.add(a.get(0));
            return null;
        });
        fn(m, "_clear_type_cache", (a, k) -> null);
        fn(m, "_clear_internal_caches", (a, k) -> null);
        fn(m, "_debugmallocstats", (a, k) -> null);
        fn(m, "_baserepl", (a, k) -> { throw new PyException("RuntimeError", "the interactive REPL is not available"); });
        fn(m, "_get_cpu_count_config", (a, k) -> -1L);
        fn(m, "_getframemodulename", (a, k) -> {
            Object depth = a.isEmpty() ? k.get("depth") : a.get(0);
            audit("sys._getframemodulename", depth == null ? (Object) 0L : depth);
            Object frame;
            try { frame = PyFrameSupport.getFrame(depth == null ? 0L : depth); } catch (PyException e) { return null; }
            Object globals = PyRuntime.getattr(frame, "f_globals");
            Object name = globals instanceof Map<?, ?> g ? g.get("__name__") : null;
            return name instanceof String ? name : null;
        });
        fn(m, "_current_exceptions", (a, k) -> {
            audit("sys._current_exceptions");
            PyDict out = new PyDict();
            Object t = BuiltinsExtra.currentHandled();
            out.put(Thread.currentThread().threadId(), t == null ? null : PyRuntime.exceptionInstance(t));
            return out;
        });
        fn(m, "activate_stack_trampoline", (a, k) -> { throw new PyException("ValueError", "perf trampoline is not supported on this platform"); });
        fn(m, "deactivate_stack_trampoline", (a, k) -> null);
        fn(m, "is_stack_trampoline_active", (a, k) -> false);
        WeakrefDelivery.installHook(m);
        if (LangVersion.atLeast(3, 14)) {
            fn(m, "is_remote_debug_enabled", (a, k) -> false);
            fn(m, "remote_exec", (a, k) -> { throw new PyException("RuntimeError", "Remote debugging is not supported by pyJVM"); });
            fn(m, "_is_immortal", (a, k) -> a.get(0) == null || a.get(0) instanceof Boolean);
            if (!LangVersion.atLeast(3, 15))   // 3.14 only: dataclasses(slots=True) drops the old class's __dict__/__weakref__ descriptors
                fn(m, "_clear_type_descriptors", (a, k) -> {
                    if (a.size() != 1 || !k.isEmpty()) throw new PyException("TypeError", "_clear_type_descriptors() takes exactly one argument (" + (a.size() + k.size()) + " given)");
                    Object t = a.get(0);
                    if (t instanceof PyClass cls) { cls.attrs.remove("__dict__"); cls.attrs.remove("__weakref__"); return null; }
                    if (t instanceof PyBuiltinType) throw new PyException("TypeError", "argument is immutable");
                    throw new PyException("TypeError", "_clear_type_descriptors() argument must be type, not " + PyRuntime.typeName(t));
                });
            PyModule jit = new PyModule("sys._jit", "pyjvm315.runtime.SysExtras");
            fn(jit, "is_available", (a, k) -> false);
            fn(jit, "is_enabled", (a, k) -> false);
            fn(jit, "is_active", (a, k) -> false);
            m.attrs.put("_jit", jit);
        }
        if (LangVersion.atLeast(3, 15)) {
            LinkedHashMap<String, Object> abi = new LinkedHashMap<>();
            abi.put("pointer_bits", 64L); abi.put("free_threaded", false); abi.put("debug", false); abi.put("byteorder", "little");
            m.attrs.put("abi_info", namespace(abi));
            fn(m, "_dump_tracelets", (a, k) -> null);
        }
    }

    private static PyTuple tuple(Object... items) {
        PyTuple t = new PyTuple();
        for (Object o : items) t.items.add(o);
        return t;
    }
}
