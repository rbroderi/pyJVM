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
import java.util.LinkedHashMap;
import java.util.Optional;
import java.util.concurrent.locks.ReentrantLock;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * The system ncursesw behind {@code _curses} (N6 curses plan 1.2, 1.5, 1.7): loading it, the FFM helpers every
 * {@code PosixCurses*} class uses, the global lock and the module state flags. Nothing here runs before
 * {@code import _curses}: {@link PosixCursesModule#create} calls {@link #load}, which is retried on every import until it
 * succeeds (a failure is an ImportError with {@code name='_curses'}, never cached, so the class stays usable).
 *
 * <p>Lookup: {@code libncursesw.so.6}, then {@code libtinfo.so.6} (absent is not an error: some distributions build one
 * library); a symbol is searched in that order. Only the wide-character ABI-6 library is bound; there is no path override.
 * Checks, in order: the host (Linux x86-64 glibc), the library, the data symbol {@code LINES} (a reentrant build has
 * none), {@code curses_version()} at least 6.1. Then the locale step: when libc's {@code LC_CTYPE} is {@code C} or
 * {@code POSIX}, {@code LC_ALL} is unset or empty and {@code PYTHONCOERCECLOCALE} is not {@code 0}, {@code LC_CTYPE}
 * alone is set to the first of {@code C.UTF-8}, {@code C.utf8}, {@code UTF-8} that libc accepts (CPython's PEP 538
 * coercion; ncursesw draws non-ASCII text only in a UTF-8 {@code LC_CTYPE}). With {@code PYJVM_CURSES_TRACE=1} one line
 * goes to stderr: {@code pyjvm: _curses libraries <soname> <curses_version()> tinfo=<yes|no>}.
 *
 * <p>Test hooks, read only from system properties that only {@code tests/test_posix_curses_loader.py} sets:
 * {@code pyjvm.test.curses.lib} replaces the whole library set by one library (no tinfo), and
 * {@code pyjvm.test.curses.version} replaces the string {@code curses_version()} returns.
 */
final class PosixCursesNative {
    private PosixCursesNative() {}

    /** Held around every curses and panel call (ncurses is not thread-safe); no Python code runs under it. */
    static final ReentrantLock LOCK = new ReentrantLock();
    /** Module state of the C code: {@code setupterm}, {@code initscr} and {@code start_color} have succeeded. */
    static volatile boolean setuptermCalled, initscrCalled, startColorCalled;
    /** Half-delay mode in tenths of a second (0: off); set by {@code halfdelay}, cleared by {@code cbreak} and friends. */
    static volatile int halfdelayTenths;

    static final String TEST_LIB_PROPERTY = "pyjvm.test.curses.lib";
    static final String TEST_VERSION_PROPERTY = "pyjvm.test.curses.version";
    private static final String NCURSESW = "libncursesw.so.6", TINFO = "libtinfo.so.6";
    /** {@code LC_CTYPE} in glibc's {@code <locale.h>}. */
    private static final int LC_CTYPE = 0;
    private static final Pattern VERSION = Pattern.compile("(\\d+)\\.(\\d+)\\.(\\d+)");

    private static final Linker LINKER = Linker.nativeLinker();
    /** The libraries in search order; null until {@link #load} succeeded. */
    private static volatile SymbolLookup[] libs;
    private static String libraryName, versionText;
    private static int[] versionTriple;

    // ---- loading ---------------------------------------------------------------------------------------------------

    /** Loads and checks the libraries once; every failure is an ImportError and the next import tries again. */
    static synchronized void load() {
        if (libs != null) return;
        try {
            PosixNative.requireSupportedHost();
        } catch (PyException e) {
            throw importError(e.getMessage());
        }
        String hook = System.getProperty(TEST_LIB_PROPERTY);
        String name = hook != null ? hook : NCURSESW;
        SymbolLookup main;
        try {
            main = SymbolLookup.libraryLookup(name, Arena.global());
        } catch (IllegalArgumentException e) {
            throw importError("_curses: cannot load " + name + " (" + e.getMessage()
                + "); install the package that provides it (Debian/Ubuntu: libncursesw6)");
        }
        SymbolLookup tinfo = null;
        if (hook == null) {
            try {
                tinfo = SymbolLookup.libraryLookup(TINFO, Arena.global());
            } catch (IllegalArgumentException e) {
                tinfo = null;   // one-library builds: everything is in libncursesw (U7)
            }
        }
        SymbolLookup[] found = tinfo == null ? new SymbolLookup[]{main} : new SymbolLookup[]{main, tinfo};
        if (find(found, "LINES").isEmpty()) {
            throw importError("_curses: " + name + " has no data symbol LINES (a reentrant ncurses build, which pyJVM does not support)");
        }
        String version = cursesVersion(found, name);
        int[] triple = parseVersion(version);
        if (triple == null || triple[0] < 6 || triple[0] == 6 && triple[1] < 1) {
            throw importError("_curses: ncurses 6.1 or higher required (" + name + " is " + version + ")");
        }
        coerceLocale();
        libraryName = name;
        versionText = version;
        versionTriple = triple;
        if ("1".equals(System.getenv("PYJVM_CURSES_TRACE"))) {
            System.err.println("pyjvm: _curses libraries " + name + " " + version + " tinfo=" + (tinfo != null ? "yes" : "no"));
            System.err.flush();
        }
        libs = found;
    }

    private static Optional<MemorySegment> find(SymbolLookup[] in, String symbol) {
        for (SymbolLookup l : in) {
            Optional<MemorySegment> s = l.find(symbol);
            if (s.isPresent()) return s;
        }
        return Optional.empty();
    }

    /** {@code curses_version()}, or the test hook's string. */
    private static String cursesVersion(SymbolLookup[] in, String name) {
        String forced = System.getProperty(TEST_VERSION_PROPERTY);
        if (forced != null) return forced;
        MemorySegment address = find(in, "curses_version").orElse(null);
        if (address == null) throw importError("_curses: " + name + " has no function curses_version");
        try {
            return cstr((MemorySegment) LINKER.downcallHandle(address, FunctionDescriptor.of(ADDRESS)).invokeExact());
        } catch (Throwable t) {
            throw rethrow(t);
        }
    }

    /** {@code major.minor.patch} from a {@code curses_version()} string such as {@code ncurses 6.4.20240113}; null if absent. */
    private static int[] parseVersion(String version) {
        if (version == null) return null;
        Matcher m = VERSION.matcher(version);
        if (!m.find()) return null;
        try {
            return new int[]{Integer.parseInt(m.group(1)), Integer.parseInt(m.group(2)), Integer.parseInt(m.group(3))};
        } catch (NumberFormatException e) {
            return null;   // a component beyond an int is not a version this check can compare
        }
    }

    /** Plan 1.5 (owner answer Q2): CPython's start-up coercion of a C / POSIX {@code LC_CTYPE}, once, {@code LC_CTYPE} only. */
    private static void coerceLocale() {
        String all = System.getenv("LC_ALL");
        if (all != null && !all.isEmpty()) return;
        if ("0".equals(System.getenv("PYTHONCOERCECLOCALE"))) return;
        MethodHandle setlocale = PosixNative.fnNoCapture("setlocale", FunctionDescriptor.of(ADDRESS, JAVA_INT, ADDRESS));
        try (Arena a = Arena.ofConfined()) {
            String current = cstr((MemorySegment) setlocale.invokeExact(LC_CTYPE, MemorySegment.NULL));
            if (!"C".equals(current) && !"POSIX".equals(current)) return;
            for (String target : new String[]{"C.UTF-8", "C.utf8", "UTF-8"}) {
                MemorySegment r = (MemorySegment) setlocale.invokeExact(LC_CTYPE, a.allocateFrom(target));
                if (r.address() != 0) return;
            }
        } catch (Throwable t) {
            throw rethrow(t);
        }
    }

    private static PyException importError(String message) {
        LinkedHashMap<String, Object> attrs = new LinkedHashMap<>();
        attrs.put("name", "_curses");
        return new PyException("ImportError", new PyExcArgs(NativeTypes.tuple(message), null, attrs));
    }

    private static SymbolLookup[] libs() {
        SymbolLookup[] l = libs;
        if (l == null) throw new IllegalStateException("_curses: the ncurses library is not loaded");
        return l;
    }

    /** The library name the trace line prints. */
    static String libraryName() { return libraryName; }
    /** {@code curses_version()} (or the test hook's string). */
    static String versionText() { return versionText; }
    /** {@code major, minor, patch} of {@link #versionText}, for {@code ncurses_version}. */
    static int[] versionTriple() { return versionTriple.clone(); }

    // ---- the API for the other PosixCurses* classes ----------------------------------------------------------------

    /** A downcall handle for {@code name} (ncursesw first, then tinfo); a missing symbol is an error naming it. */
    static MethodHandle fn(String name, FunctionDescriptor d, Linker.Option... o) {
        MemorySegment address = find(libs(), name).orElseThrow(() -> new UnsatisfiedLinkError("_curses: symbol " + name + " not found in " + libraryName));
        return LINKER.downcallHandle(address, d, o);
    }

    /**
     * A C function resolved at its first call (then kept), so that a symbol the library lacks fails only the Python
     * functions that call it, each time with {@code _curses.error: _curses: symbol <name> not found in <library>}, and
     * never a class initialiser (one missing symbol would otherwise make the whole holder class unusable). Use as
     * {@code (int) H_FOO.get().invokeExact(...)}.
     */
    static final class Fn {
        private final String name;
        private final FunctionDescriptor descriptor;
        private final Linker.Option[] options;
        private volatile MethodHandle handle;

        Fn(String name, FunctionDescriptor descriptor, Linker.Option... options) {
            this.name = name;
            this.descriptor = descriptor;
            this.options = options;
        }

        MethodHandle get() {
            MethodHandle h = handle;
            if (h != null) return h;
            try {
                h = fn(name, descriptor, options);
            } catch (UnsatisfiedLinkError e) {
                String msg = e.getMessage();
                throw PosixCursesModule.errorClass == null ? new PyException("RuntimeError", msg) : PosixCursesModule.error(msg);
            }
            handle = h;
            return h;
        }
    }

    /** Whether the loaded libraries export {@code name}. */
    static boolean has(String name) { return find(libs(), name).isPresent(); }

    /** The data symbol {@code name}, {@code size} bytes long (read it at each use: ncurses updates its globals). */
    static MemorySegment data(String name, long size) {
        MemorySegment address = find(libs(), name).orElseThrow(() -> new UnsatisfiedLinkError("_curses: data symbol " + name + " not found in " + libraryName));
        return address.reinterpret(size);
    }

    /** The current value of the {@code int} data symbol {@code name} ({@code LINES}, {@code COLS}, {@code COLORS}, ...). */
    static int intGlobal(String name) { return data(name, 4).get(JAVA_INT, 0); }

    /** The bytes of a NUL-terminated C string, copied (ncurses' strings live in library memory); NULL gives null. */
    static byte[] cbytes(MemorySegment p) {
        if (p == null || p.address() == 0) return null;
        MemorySegment all = p.reinterpret(Long.MAX_VALUE);
        long n = 0;
        while (all.get(JAVA_BYTE, n) != 0) n++;
        return n == 0 ? new byte[0] : p.reinterpret(n).toArray(JAVA_BYTE);
    }

    /** A NUL-terminated C string decoded as UTF-8 with errors="replace"; NULL gives null. */
    static String cstr(MemorySegment p) {
        byte[] b = cbytes(p);
        return b == null ? null : CodecsCore.decodeUtf8(b, "replace", true, new int[1]);
    }

    /**
     * {@code s} as a NUL-terminated {@code wchar_t} array (32-bit code points, as {@code PyUnicode_AsWideCharString} makes
     * on Linux; a lone surrogate is passed as its code point). Embedded NULs are the caller's check.
     */
    static MemorySegment wide(Arena a, String s) {
        int[] cps = s.codePoints().toArray();
        MemorySegment seg = a.allocate(JAVA_INT, cps.length + 1L);
        for (int i = 0; i < cps.length; i++) seg.setAtIndex(JAVA_INT, i, cps[i]);
        seg.setAtIndex(JAVA_INT, cps.length, 0);
        return seg;
    }

    /** For {@code catch (Throwable t) { throw rethrow(t); }} around {@code invokeExact}: unchecked throwables pass through. */
    static RuntimeException rethrow(Throwable t) {
        if (t instanceof RuntimeException r) return r;
        if (t instanceof Error e) throw e;
        return new IllegalStateException("_curses: unexpected " + t, t);
    }
}
