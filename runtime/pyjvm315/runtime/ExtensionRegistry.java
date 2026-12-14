// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.NativeTypes.*;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;
import java.util.function.Supplier;

/**
 * The table of modules the runtime creates itself (R1-01): every Java-implemented module, by name, with the code that
 * creates it. {@link PyRuntime#importNative} creates modules through it, {@code sys.builtin_module_names} and importlib's
 * {@code BuiltinImporter} (through {@code _imp}) list and find them through it.
 *
 * <p>As in CPython, each OS has its own set: the POSIX modules are registered only off Windows, {@code nt},
 * {@code winreg} and the other Windows modules only on Windows. Every entry is a lambda, never a method reference: a
 * lambda's body is linked when it first runs, so registering {@code posix} does not load {@code PosixModule} on Windows
 * (a method reference would resolve its class when the table is built).
 *
 * <p>This class must not read {@link ImportSupport}'s static fields while it initialises: {@code ImportSupport}'s own
 * initialiser asks this class for the names. It has its own copy of the OS test for that reason.
 */
final class ExtensionRegistry {
    private ExtensionRegistry() {}

    private static final boolean WINDOWS = System.getProperty("os.name", "").startsWith("Windows");
    private static final LinkedHashMap<String, Supplier<PyModule>> BUILTIN = new LinkedHashMap<>();
    private static final Set<String> NAMES = Collections.unmodifiableSet(BUILTIN.keySet());

    private static void reg(String name, Supplier<PyModule> create) {
        if (BUILTIN.putIfAbsent(name, create) != null) throw new IllegalStateException("built-in module registered twice: " + name);
    }

    static {
        reg("ast", () -> AstModule.module());
        reg("_ast", () -> AstModule.privateModule());
        reg("sys", () -> NativeModules.sys());
        reg("builtins", () -> Namespaces.builtinsModule());
        reg("jvm_io", () -> NativeModules.jvmIo());
        reg("_string", () -> NativeModules.stringHelpers());
        reg("_imp", () -> ImpModule.create());
        reg("_thread", () -> ThreadModule.create());
        reg("_warnings", () -> WarningsModule.create());
        reg("_weakref", () -> WeakrefModule.create());
        reg("gc", () -> GcModule.create());
        reg("atexit", () -> AtexitModule.create());
        reg("_io", () -> IoModule.create());
        reg("marshal", () -> MarshalModule.create());
        reg("itertools", () -> ItertoolsModule.create());
        reg("_collections", () -> CollectionsModule.create());
        reg("errno", () -> ErrnoModule.create());
        reg("math", () -> MathModule.create());
        reg("cmath", () -> CmathModule.create());
        if (LangVersion.atLeast(3, 15)) reg("_missing_stdlib_info", () -> MissingStdlibInfoModule.create());   // G2-12: traceback's texts for missing modules
        reg("time", () -> TimeModule.create());
        reg("_contextvars", () -> ContextvarsModule.create());
        reg("_queue", () -> QueueModule.create());
        reg("_codecs", () -> CodecsModule.create());
        reg("_locale", () -> LocaleModule.create());
        reg("_struct", () -> StructModule.create());
        reg("binascii", () -> BinasciiModule.create());
        reg("_random", () -> RandomModule.create());
        reg("array", () -> ArrayModule.create());
        reg("zlib", () -> ZlibModule.create());
        reg("_signal", () -> SignalModule.create());
        reg("select", () -> SelectModule.create());
        reg("_opcode", () -> OpcodeModule.create());
        reg("_md5", () -> HashModule.create("_md5", "md5"));
        reg("_sha1", () -> HashModule.create("_sha1", "sha1"));
        reg("_sha2", () -> HashModule.create("_sha2", "sha224", "sha256", "sha384", "sha512"));
        reg("_sha3", () -> Hash3Module.createSha3());
        reg("_blake2", () -> Hash3Module.createBlake2());
        reg("_hashlib", () -> HashlibModule.create());
        reg("_operator", () -> OperatorModule.create());
        reg("_sre", () -> SreModule.create());
        reg("_tokenize", () -> TokenizeModule.create());
        reg("_typing", () -> ImportSupport.typingModule());
        reg("_cjkcore", () -> CjkModule.create());
        for (String name : new String[]{"_multibytecodec", "_codecs_cn", "_codecs_hk", "_codecs_iso2022", "_codecs_jp", "_codecs_kr", "_codecs_tw"})
            reg(name, () -> CjkSource.module(name));
        reg("_json", () -> JsonModule.create());
        reg("_csv", () -> CsvModule.create());
        reg("_sqlite3", () -> Sqlite3Module.create());
        reg("mmap", () -> MmapModule.create());
        reg("unicodedata", () -> UnicodedataModule.create());
        reg("_bz2", () -> Bz2Module.create());
        reg("_lzma", () -> LzmaModule.create());
        reg("_pyjvm_rawffi", () -> CtypesRawModule.create());
        for (String name : new String[]{"_ctypes", "_ctypes._cfield", "_ctypes._compat", "_ctypes._lane", "_ctypes._layout313",
                "_ctypes._layout_pyjvm", "_ctypes.array", "_ctypes.basics", "_ctypes.builtin", "_ctypes.dll", "_ctypes.dummy",
                "_ctypes.function", "_ctypes.pointer", "_ctypes.primitive", "_ctypes.structure", "_ctypes.union"})
            reg(name, () -> CtypesSource.module(name));
        if (WINDOWS) {
            reg("_socket", () -> WindowsSocketModule.create());
            reg("nt", () -> WindowsNtModule.create());
            reg("winreg", () -> WindowsRegModule.create());
            reg("_winapi", () -> WindowsWinApiModule.create());
            reg("msvcrt", () -> WindowsMsvcrtModule.create());
            reg("_overlapped", () -> WindowsOverlappedModule.create());
        }
        if (!WINDOWS) {
            reg("_socket", () -> PosixSocketModule.create());
            reg("posix", () -> PosixModule.create());
            reg("_posixsubprocess", () -> PosixSubprocessModule.create());
            reg("fcntl", () -> PosixFcntlModule.create());
            reg("pwd", () -> PosixAccounts.pwd());
            reg("grp", () -> PosixAccounts.grp());
            reg("resource", () -> PosixResourceModule.create());
            reg("termios", () -> PosixTermiosModule.create());
            reg("_curses", () -> PosixCursesModule.create());
            reg("_curses_panel", () -> PosixCursesPanel.create());
        }
    }

    /** The names of the built-in (Java-implemented) modules of this OS, in registration order; unmodifiable. */
    static Set<String> builtinNames() { return NAMES; }

    static boolean isBuiltin(String name) { return BUILTIN.containsKey(name); }

    /**
     * Whether this is a built-in (Java) module ({@code _imp.is_builtin}). Extension modules are not: on the dynamic
     * route {@link ExtFinder} on {@code sys.meta_path} serves them; {@link #create} still makes them for the static route.
     */
    static boolean knows(String name) { return BUILTIN.containsKey(name); }

    /**
     * A new module object of this name: a built-in module, else an extension module ({@link ExtModule#load}, which
     * opens its library and runs its init once per process); {@code ModuleNotFoundError} (with {@code name} set) for
     * neither.
     */
    static PyModule create(String name) {
        Supplier<PyModule> create = BUILTIN.get(name);
        if (create != null) return create.get();
        java.net.URL descriptor = ExtDescriptor.find(name);
        if (descriptor == null) throw notFound(name);
        return ExtModule.load(name, descriptor);
    }

    static PyException notFound(String name) {
        Map<String,Object> attrs = new LinkedHashMap<>();
        attrs.put("name", name);
        return new PyException("ModuleNotFoundError", new PyExcArgs(tuple("No module named '" + name + "'"), null, attrs));
    }
}
