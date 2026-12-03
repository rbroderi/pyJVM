// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.MemorySegment;
import java.lang.foreign.SymbolLookup;
import java.lang.invoke.MethodHandle;
import java.net.URL;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.Locale;

/**
 * The SQLite library behind {@code _sqlite3} (N6 plan 1.2): finding and loading it, and the FFM helpers every
 * {@code Sqlite3*} class uses. Nothing here runs before {@code import _sqlite3}: {@link Sqlite3Module#create} calls
 * {@link #load}, which is retried on every import until it succeeds (a failure is an ImportError, never cached).
 *
 * <p>Lookup (owner answer Q2, 2026-12-03: the system library is opt-in only):
 * <ol>
 * <li>{@code PYJVM_SQLITE3} set: {@code system} loads the system library ({@code libsqlite3.so.0} on Linux,
 *     {@code winsqlite3} on Windows); any other value is a path (it contains a slash or backslash) or a bare library
 *     name, loaded as given. A failure is an ImportError, with no fall-through. With {@code PYJVM_SQLITE3_REQUIRE=vendored}
 *     a set {@code PYJVM_SQLITE3} is itself an ImportError.</li>
 * <li>The vendored library {@code native/<os>-<arch>/pyjvm_sqlite3.dll} or {@code libpyjvm_sqlite3.so} beside this
 *     class, used only when it is a plain file.</li>
 * <li>Otherwise an ImportError naming the vendored path and the {@code PYJVM_SQLITE3=system} switch.</li>
 * </ol>
 * Then the version floor (CPython's 3.15.2), serialized mode ({@code sqlite3_threadsafe() == 1}) and
 * {@code sqlite3_initialize()}. With {@code PYJVM_SQLITE3_TRACE=1} one line goes to stderr:
 * {@code pyjvm: _sqlite3 library <path-or-name> <version> <override|vendored|system>}.
 */
final class Sqlite3Native {
    private Sqlite3Native() {}

    /** {@code SQLITE_TRANSIENT}, the destructor value that makes SQLite copy a bound value at once. */
    static final MemorySegment TRANSIENT = MemorySegment.ofAddress(-1);

    private static final Linker LINKER = Linker.nativeLinker();
    /** Test hook: overrides the number {@code sqlite3_libversion_number()} reports (loader pytest only). */
    static final String TEST_VERSION_PROPERTY = "pyjvm.sqlite3.test.libversion";
    /** CPython's floor ({@code module.c}): SQLite 3.15.2. */
    private static final int MIN_VERSION = 3015002;

    private static volatile SymbolLookup lib;
    private static String libraryName, libraryKind, libraryVersion;
    private static int libraryVersionNumber;

    // ---- loading ---------------------------------------------------------------------------------------------------

    /** Finds, loads and checks the library once; every failure is an ImportError and the next import tries again. */
    static synchronized void load() {
        if (lib != null) return;
        String override = System.getenv("PYJVM_SQLITE3");
        String require = System.getenv("PYJVM_SQLITE3_REQUIRE");
        boolean overridden = override != null && !override.isEmpty();
        SymbolLookup found;
        String name, kind;
        if (overridden) {
            if ("vendored".equals(require)) throw importError("_sqlite3: PYJVM_SQLITE3 is set but PYJVM_SQLITE3_REQUIRE=vendored");
            boolean byPath;
            if (override.equals("system")) {
                name = ImportSupport.WINDOWS ? windowsSystemLibrary() : "libsqlite3.so.0";
                byPath = ImportSupport.WINDOWS;   // plan 1.2: the Windows system library only by its full path
                kind = "system";
            } else {
                name = override;
                byPath = name.contains("/") || name.contains("\\");
                kind = "override";
            }
            found = open(name, byPath);
        } else {
            String relative = "native/" + osName() + "-" + archName() + "/" + (ImportSupport.WINDOWS ? "pyjvm_sqlite3.dll" : "libpyjvm_sqlite3.so");
            Path vendored = vendoredFile(relative);
            if (vendored == null) {
                throw importError("_sqlite3: vendored SQLite library not found (looked for " + expectedPath(relative)
                    + "); build it with a C compiler, or set PYJVM_SQLITE3=system to use the system library");
            }
            name = vendored.toString();
            kind = "vendored";
            found = open(name, true);
        }
        check(found, name, kind);
    }

    /** {@code %SystemRoot%\System32\winsqlite3.dll} (or {@code %windir%}); an ImportError when neither is set. */
    private static String windowsSystemLibrary() {
        String root = System.getenv("SystemRoot");
        if (root == null || root.isEmpty()) root = System.getenv("windir");
        if (root == null || root.isEmpty()) throw importError("_sqlite3: PYJVM_SQLITE3=system, but SystemRoot is not set");
        return root + "\\System32\\winsqlite3.dll";
    }

    /** Loads {@code name} as a file path ({@code byPath}) or a bare library name; every failure is an ImportError. */
    private static SymbolLookup open(String name, boolean byPath) {
        try {
            return byPath ? SymbolLookup.libraryLookup(Path.of(name), Arena.global()) : SymbolLookup.libraryLookup(name, Arena.global());
        } catch (IllegalArgumentException e) {   // includes InvalidPathException from Path.of
            throw importError("_sqlite3: cannot load the SQLite library " + name + " (" + e.getMessage() + ")");
        }
    }

    /** Version, threading mode and initialisation; {@link #lib} is set only when all of them pass. */
    private static void check(SymbolLookup found, String name, String kind) {
        int number, mode, rc;
        String version;
        try {
            number = (int) handle(found, name, "sqlite3_libversion_number", FunctionDescriptor.of(JAVA_INT)).invokeExact();
            version = str((MemorySegment) handle(found, name, "sqlite3_libversion", FunctionDescriptor.of(ADDRESS)).invokeExact());
            Integer forced = Integer.getInteger(TEST_VERSION_PROPERTY);
            if (forced != null) {
                number = forced;
                version = (number / 1000000) + "." + (number / 1000 % 1000) + "." + (number % 1000);
            }
            if (number < MIN_VERSION) throw importError("_sqlite3: SQLite 3.15.2 or higher required (" + name + " is " + version + ")");
            mode = (int) handle(found, name, "sqlite3_threadsafe", FunctionDescriptor.of(JAVA_INT)).invokeExact();
            if (mode != 1) {
                throw importError("_sqlite3: SQLite must be built in serialized mode (" + name + ": sqlite3_threadsafe() is " + mode + ", not 1)");
            }
            rc = (int) handle(found, name, "sqlite3_initialize", FunctionDescriptor.of(JAVA_INT)).invokeExact();
            if (rc != 0) {
                MethodHandle errstr = handle(found, name, "sqlite3_errstr", FunctionDescriptor.of(ADDRESS, JAVA_INT));
                throw importError(str((MemorySegment) errstr.invokeExact(rc)));
            }
        } catch (PyException e) {
            throw e;
        } catch (Throwable t) {
            throw importError("_sqlite3: " + t.getMessage());
        }
        libraryName = name;
        libraryKind = kind;
        libraryVersion = version;
        libraryVersionNumber = number;
        if ("1".equals(System.getenv("PYJVM_SQLITE3_TRACE"))) {
            System.err.println("pyjvm: _sqlite3 library " + name + " " + version + " " + kind);
            System.err.flush();
        }
        lib = found;
    }

    private static MethodHandle handle(SymbolLookup in, String libName, String symbol, FunctionDescriptor d) {
        MemorySegment address = in.find(symbol).orElseThrow(() -> new UnsatisfiedLinkError(symbol + " not found in " + libName));
        return LINKER.downcallHandle(address, d);
    }

    private static Path vendoredFile(String relative) {
        URL url = Sqlite3Native.class.getResource(relative);
        if (url == null || !"file".equals(url.getProtocol())) return null;
        try {
            return Path.of(url.toURI());
        } catch (Exception e) {
            return null;
        }
    }

    /** Where the vendored library was looked for: beside this class file when that is a file, else the resource name. */
    private static String expectedPath(String relative) {
        URL self = Sqlite3Native.class.getResource("Sqlite3Native.class");
        if (self != null && "file".equals(self.getProtocol())) {
            try {
                return Path.of(self.toURI()).resolveSibling(relative).toString();
            } catch (Exception e) {
                // fall through to the resource name
            }
        }
        return "pyjvm315/runtime/" + relative;
    }

    private static String osName() {
        if (ImportSupport.WINDOWS) return "windows";
        String os = System.getProperty("os.name", "").toLowerCase(Locale.ROOT);
        return os.startsWith("linux") ? "linux" : os.replace(" ", "");
    }

    private static String archName() {
        String arch = System.getProperty("os.arch", "").toLowerCase(Locale.ROOT);
        return arch.equals("amd64") || arch.equals("x86_64") ? "x86_64" : arch;
    }

    private static PyException importError(String message) {
        LinkedHashMap<String, Object> attrs = new LinkedHashMap<>();
        attrs.put("name", "_sqlite3");
        return new PyException("ImportError", new PyExcArgs(NativeTypes.tuple(message), null, attrs));
    }

    private static SymbolLookup lib() {
        SymbolLookup l = lib;
        if (l == null) throw new IllegalStateException("_sqlite3: the SQLite library is not loaded");
        return l;
    }

    /** The loaded library: its path or name, as the trace line prints it. */
    static String libraryName() { return libraryName; }
    /** {@code override}, {@code vendored} or {@code system}. */
    static String libraryKind() { return libraryKind; }
    /** {@code sqlite3_libversion()}. */
    static String libraryVersion() { return libraryVersion; }
    /** {@code sqlite3_libversion_number()} (or the test hook's value). */
    static int libraryVersionNumber() { return libraryVersionNumber; }

    // ---- the API for the other Sqlite3* classes --------------------------------------------------------------------

    /** A downcall handle for {@code name}; a missing symbol is an {@link UnsatisfiedLinkError} naming it. */
    static MethodHandle fn(String name, FunctionDescriptor d, Linker.Option... o) {
        MemorySegment address = lib().find(name).orElseThrow(() -> new UnsatisfiedLinkError("_sqlite3: symbol " + name + " not found in " + libraryName));
        return LINKER.downcallHandle(address, d, o);
    }

    /** Whether the loaded library exports {@code name} (CPython's compile-time {@code #if}s become these probes). */
    static boolean has(String name) { return lib().find(name).isPresent(); }

    /** An upcall stub in the global arena (it lives as long as the process). */
    static MemorySegment stub(MethodHandle target, FunctionDescriptor d) { return LINKER.upcallStub(target, d, Arena.global()); }

    /**
     * {@code s} as a NUL-terminated UTF-8 string, encoded strictly (a lone surrogate raises UnicodeEncodeError);
     * the byte length without the terminator is {@code byteSize() - 1}. Embedded NULs are the caller's check.
     */
    static MemorySegment utf8(Arena a, String s) {
        byte[] b = CodecsCore.encodeUtf8(s, "strict");
        MemorySegment seg = a.allocate(b.length + 1L);
        MemorySegment.copy(b, 0, seg, JAVA_BYTE, 0, b.length);
        seg.set(JAVA_BYTE, b.length, (byte) 0);
        return seg;
    }

    /** A NUL-terminated C string decoded as UTF-8 with errors="replace"; NULL gives null. */
    static String str(MemorySegment cstr) {
        if (cstr == null || cstr.address() == 0) return null;
        MemorySegment all = cstr.reinterpret(Long.MAX_VALUE);
        long n = 0;
        while (all.get(JAVA_BYTE, n) != 0) n++;
        return CodecsCore.decodeUtf8(bytes(cstr, n), "replace", true, new int[1]);
    }

    /** {@code n} bytes at {@code p} (an empty array when {@code n} is 0, whatever {@code p} is). */
    static byte[] bytes(MemorySegment p, long n) {
        if (n <= 0) return new byte[0];
        return p.reinterpret(n).toArray(JAVA_BYTE);
    }

    /** For {@code catch (Throwable t) { throw rethrow(t); }} around {@code invokeExact}: unchecked throwables pass through. */
    static RuntimeException rethrow(Throwable t) {
        if (t instanceof RuntimeException r) return r;
        if (t instanceof Error e) throw e;
        return new IllegalStateException("_sqlite3: unexpected " + t, t);
    }
}
