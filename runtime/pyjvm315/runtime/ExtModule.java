// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;

import java.io.IOException;
import java.io.InputStream;
import java.lang.foreign.Linker;
import java.lang.foreign.MemorySegment;
import java.lang.foreign.SymbolLookup;
import java.lang.invoke.MethodHandle;
import java.net.MalformedURLException;
import java.net.URI;
import java.net.URL;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Loads an extension module (R2-02, design D2 and D5): its descriptor, its library for this host, the library's table,
 * the module object.
 *
 * <p>A library is opened and its init symbol called at most once per process (per library file): the outcome, the table
 * or the init failure, is kept. Everything else (reading and checking the descriptor, finding the library, comparing the
 * table with the descriptor) runs again on every load, so a failure there is not remembered (D2). Callers hold
 * {@code PyRuntime}'s native-module lock.
 */
final class ExtModule {
    private ExtModule() {}

    /** The longest C string read from a table (a name, a signature, a doc). */
    static final int MAX_STRING = 1 << 20;
    /** The most functions or exceptions one table may list. */
    static final long MAX_ENTRIES = 1 << 16;

    /** The outcome of one library's init: its table, or the failure (re-raised on every later load). */
    private record Opened(MemorySegment def, SymbolLookup lookup, PyException failure) {}

    /** The module built from one library (one per library file and process, as its exception ids are). */
    private record Built(PyModule module, String origin) {}

    private static final HashMap<Path, Opened> OPENED = new HashMap<>();
    private static final HashMap<Path, Built> BUILT = new HashMap<>();

    private static PyException importError(String module, String message, Object cause) {
        Map<String, Object> attrs = new LinkedHashMap<>();
        attrs.put("name", module);
        return new PyException("ImportError", new PyExcArgs(NativeTypes.tuple(message), null, attrs), cause, null, false);
    }

    private static PyException importError(String module, String message) { return importError(module, message, null); }

    /**
     * A failure of the runtime's own access to the library's memory while it reads the table or writes an id_slot (a bad
     * or misaligned pointer): the module's ImportError, caused by {@code SystemError: <java exception class>: <message>}.
     */
    private static PyException unreadable(String name, Path lib, RuntimeException e) {
        PyException cause = new PyException("SystemError", e.getClass().getName() + ": " + e.getMessage());
        return importError(name, "extension module '" + name + "': cannot read the module table of the library " + lib,
            PyRuntime.exceptionInstance(cause));
    }

    /** Thrown while the table is compared with the descriptor; its message is the {@code <what>} of the error text. */
    private static final class Mismatch extends RuntimeException {
        Mismatch(String what) { super(what, null, false, false); }
    }

    /** The library files opened so far (for the probe: their own counters). */
    static List<Path> openedLibraries() {
        synchronized (PyRuntime.NATIVE_LOCK) {
            return new ArrayList<>(OPENED.keySet());
        }
    }

    /**
     * The module of extension {@code name} from its descriptor. Holds the runtime's native-module lock (re-entrant; the
     * static route already holds it) for the whole load, so OPENED and BUILT see one loader at a time and a library's
     * init runs once even when a static and a dynamic import of it race.
     */
    static PyModule load(String name, URL descriptor) {
        synchronized (PyRuntime.NATIVE_LOCK) {
            return loadLocked(name, descriptor);
        }
    }

    private static PyModule loadLocked(String name, URL descriptor) {
        ExtDescriptor d = readDescriptor(name, descriptor);
        if (!d.module().equals(name)) {
            throw importError(name, "extension module '" + name + "': the descriptor " + descriptor + " is for module '" + d.module() + "'");
        }
        checkAbi(name, d.abi());
        String tag;
        try {
            tag = NativeLoader.platform();
        } catch (NativeLoader.Failure e) {
            throw importError(name, "extension module '" + name + "': " + e.getMessage());
        }
        String file = d.libraries().get(tag);
        if (file == null) {
            throw importError(name, "extension module '" + name + "' has no library for " + tag + " (it has: "
                + String.join(", ", d.libraries().keySet()) + ")");
        }
        Path lib = library(name, descriptor, tag, file);
        Built known = BUILT.get(lib);
        Opened opened = open(name, lib);
        Table table;
        try {
            MemorySegment def = opened.def().reinterpret(ExtAbi.MODULE_DEF.byteSize());
            table = Table.read(def);
            compare(d, table);
        } catch (Mismatch m) {
            throw importError(name, "extension module '" + name + "': the library " + lib + " does not match its descriptor (" + m.getMessage() + ")");
        } catch (PyException e) {
            throw e;
        } catch (RuntimeException e) {
            throw unreadable(name, lib, e);
        }
        if (!table.name.equals(name)) {
            throw importError(name, "extension module '" + name + "': the library " + lib + " does not match its descriptor (its module is named '"
                + table.name + "')");
        }
        if (known != null) return known.module();
        PyModule m;
        try {
            m = build(name, d, table, opened.lookup());
        } catch (PyException e) {
            throw e;
        } catch (RuntimeException e) {
            throw unreadable(name, lib, e);
        }
        BUILT.put(lib, new Built(m, descriptor.toString()));
        return m;
    }

    private static ExtDescriptor readDescriptor(String name, URL descriptor) {
        String json;
        try (InputStream in = descriptor.openStream()) {
            json = StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(in.readAllBytes())).toString();
        } catch (CharacterCodingException e) {
            throw importError(name, "bad extension descriptor " + descriptor + ": $: not UTF-8");
        } catch (IOException e) {
            throw importError(name, "cannot read extension descriptor " + descriptor + ": " + e);
        }
        try {
            return ExtDescriptor.parse(json, descriptor.toString());
        } catch (PyException e) {
            if (!"ImportError".equals(e.typeName)) throw e;
            String text = e.getMessage() == null ? "bad extension descriptor " + descriptor : e.getMessage();
            throw importError(name, text);
        }
    }

    private static void checkAbi(String name, String abi) {
        String[] parts = abi.split("\\.", -1);
        long major = -1, minor = -1;
        if (parts.length == 2) {
            try {
                major = Long.parseLong(parts[0]);
                minor = Long.parseLong(parts[1]);
            } catch (NumberFormatException e) {
                major = -1;
            }
        }
        checkAbi(name, major, minor, abi);
    }

    private static void checkAbi(String name, long major, long minor, String text) {
        if (major != ExtAbi.ABI_MAJOR || minor < 0 || minor > ExtAbi.ABI_MINOR) {
            throw importError(name, "extension module '" + name + "' was built for pyJVM extension ABI " + text + "; this runtime provides "
                + ExtAbi.ABI_MAJOR + "." + ExtAbi.ABI_MINOR);
        }
    }

    /**
     * The library file: {@code <root>/<file>} where the descriptor is {@code <root>/META-INF/pyjvm/extensions/<m>.json}
     * ({@code file} is {@code META-INF/pyjvm/native/<tag>/<name>}, checked by the descriptor's parse).
     */
    private static Path library(String name, URL descriptor, String tag, String file) {
        String text = descriptor.toString();
        String tail = ExtDescriptor.DIR + "/" + name + ".json";
        if (!text.endsWith(tail)) throw importError(name, "extension module '" + name + "': unexpected descriptor location " + text);
        URL url;
        try {
            url = URI.create(text.substring(0, text.length() - tail.length()) + file).toURL();
        } catch (IllegalArgumentException | MalformedURLException e) {
            throw importError(name, "extension module '" + name + "': cannot name its library " + file + " (" + e.getMessage() + ")");
        }
        Path path;
        try {
            path = NativeLoader.locateUrl(url, file.substring(file.lastIndexOf('/') + 1));
        } catch (NativeLoader.Failure e) {
            throw importError(name, "extension module '" + name + "': " + e.getMessage());
        } catch (PyException e) {
            throw importError(name, "extension module '" + name + "': cannot extract its library " + url + ": " + e.getMessage(), PyRuntime.exceptionInstance(e));
        }
        if (path == null) throw importError(name, "extension module '" + name + "': its library " + url + " is missing");
        return path.toAbsolutePath();
    }

    /** Opens the library and calls its init symbol, once per library file. */
    private static Opened open(String name, Path lib) {
        Opened known = OPENED.get(lib);
        if (known == null) {
            SymbolLookup lookup;
            try {
                lookup = NativeLoader.open(lib);
            } catch (NativeLoader.Failure e) {
                throw importError(name, "extension module '" + name + "': " + e.getMessage());
            }
            String symbol = "pyjvm_ext_init_" + name;
            MemorySegment init = lookup.find(symbol).orElse(null);
            if (init == null) {
                throw importError(name, "extension module '" + name + "': the library " + lib + " does not export " + symbol);
            }
            NativeLoader.traceLine("pyjvm: extension module " + name + ": library " + lib + " opened");
            PyException[] pending = new PyException[1];
            MemorySegment def = ExtAbi.callInit(init, pending);
            if (def.address() == 0) {
                PyException failure = pending[0] != null
                    ? importError(name, "initialisation of extension module '" + name + "' failed", PyRuntime.exceptionInstance(pending[0]))
                    : importError(name, "initialisation of extension module '" + name + "' failed (no error was set)");
                known = new Opened(null, lookup, failure);
            } else if (pending[0] != null) {
                // CPython: an init that returns a module with an error set fails the import
                known = new Opened(null, lookup, new PyException("SystemError", "initialization of " + name + " raised unreported exception",
                    PyRuntime.exceptionInstance(pending[0]), null, false));
            } else {
                known = new Opened(def, lookup, null);
            }
            OPENED.put(lib, known);
        }
        if (known.failure() != null) {
            PyException f = known.failure();
            throw new PyException(f.typeName, f.value, f.cause, null, false);
        }
        return known;
    }

    // ---- the table (PjModuleDef) ---------------------------------------------------------------------------------------

    record FnEntry(String name, String signature, String doc, int flags, MemorySegment ptr) {}

    record ExcEntry(String name, int base, String doc, MemorySegment idSlot) {}

    static final class Table {
        String name, doc, version;
        final List<FnEntry> functions = new ArrayList<>();
        final List<ExcEntry> exceptions = new ArrayList<>();
        MemorySegment freeBuf;

        static Table read(MemorySegment def) {
            Table t = new Table();
            int major = def.get(JAVA_INT, ExtAbi.offset(ExtAbi.MODULE_DEF, "abi_major"));
            int minor = def.get(JAVA_INT, ExtAbi.offset(ExtAbi.MODULE_DEF, "abi_minor"));
            if (major != ExtAbi.ABI_MAJOR || Integer.compareUnsigned(minor, ExtAbi.ABI_MINOR) > 0) {
                throw new Mismatch("its table is for ABI " + Integer.toUnsignedString(major) + "." + Integer.toUnsignedString(minor)
                    + "; this runtime provides " + ExtAbi.ABI_MAJOR + "." + ExtAbi.ABI_MINOR);
            }
            t.name = string(def, ExtAbi.MODULE_DEF, "name", "the module name", false);
            t.doc = string(def, ExtAbi.MODULE_DEF, "doc", "the module doc", true);
            t.version = string(def, ExtAbi.MODULE_DEF, "version", "the module version", false);
            long nf = def.get(JAVA_LONG, ExtAbi.offset(ExtAbi.MODULE_DEF, "n_functions"));
            long ne = def.get(JAVA_LONG, ExtAbi.offset(ExtAbi.MODULE_DEF, "n_exceptions"));
            MemorySegment fs = entries(def, "functions", nf, ExtAbi.FUNCTION_DEF.byteSize(), "functions");
            MemorySegment es = entries(def, "exceptions", ne, ExtAbi.EXCEPTION_DEF.byteSize(), "exceptions");
            for (long i = 0; i < nf; i++) {
                MemorySegment f = fs.asSlice(i * ExtAbi.FUNCTION_DEF.byteSize(), ExtAbi.FUNCTION_DEF.byteSize());
                String what = "function " + i;
                String fname = string(f, ExtAbi.FUNCTION_DEF, "name", what + " name", false);
                what = "function " + fname;
                MemorySegment ptr = f.get(ADDRESS, ExtAbi.offset(ExtAbi.FUNCTION_DEF, "ptr"));
                if (ptr.address() == 0) throw new Mismatch(what + " has a null pointer");
                t.functions.add(new FnEntry(fname, string(f, ExtAbi.FUNCTION_DEF, "signature", what + " signature", false),
                    string(f, ExtAbi.FUNCTION_DEF, "doc", what + " doc", true),
                    f.get(JAVA_INT, ExtAbi.offset(ExtAbi.FUNCTION_DEF, "flags")), ptr));
            }
            for (long i = 0; i < ne; i++) {
                MemorySegment e = es.asSlice(i * ExtAbi.EXCEPTION_DEF.byteSize(), ExtAbi.EXCEPTION_DEF.byteSize());
                String ename = string(e, ExtAbi.EXCEPTION_DEF, "name", "exception " + i + " name", false);
                MemorySegment slot = e.get(ADDRESS, ExtAbi.offset(ExtAbi.EXCEPTION_DEF, "id_slot"));
                if (slot.address() == 0) throw new Mismatch("exception " + ename + " has a null id_slot");
                t.exceptions.add(new ExcEntry(ename, e.get(JAVA_INT, ExtAbi.offset(ExtAbi.EXCEPTION_DEF, "base")),
                    string(e, ExtAbi.EXCEPTION_DEF, "doc", "exception " + ename + " doc", true), slot.reinterpret(4)));
            }
            t.freeBuf = def.get(ADDRESS, ExtAbi.offset(ExtAbi.MODULE_DEF, "free_buf"));
            if (t.freeBuf.address() == 0) throw new Mismatch("its free_buf is null");
            return t;
        }

        private static MemorySegment entries(MemorySegment def, String field, long n, long size, String what) {
            if (n < 0 || n > MAX_ENTRIES) throw new Mismatch("it lists " + Long.toUnsignedString(n) + " " + what);
            MemorySegment p = def.get(ADDRESS, ExtAbi.offset(ExtAbi.MODULE_DEF, field));
            if (n == 0) return MemorySegment.NULL;
            if (p.address() == 0) throw new Mismatch("its " + what + " pointer is null");
            return p.reinterpret(n * size);
        }
    }

    /** A NUL-terminated UTF-8 string of at most {@link #MAX_STRING} bytes; null only when {@code nullable} and the pointer is null. */
    static String string(MemorySegment struct, java.lang.foreign.StructLayout layout, String field, String what, boolean nullable) {
        MemorySegment p = struct.get(ADDRESS, ExtAbi.offset(layout, field));
        if (p.address() == 0) {
            if (nullable) return null;
            throw new Mismatch(what + " is null");
        }
        MemorySegment s = p.reinterpret(MAX_STRING + 1L);
        long n = 0;
        while (n <= MAX_STRING && s.get(JAVA_BYTE, n) != 0) n++;
        if (n > MAX_STRING) throw new Mismatch(what + " is longer than " + MAX_STRING + " bytes");
        try {
            return StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT)
                .decode(ByteBuffer.wrap(s.asSlice(0, n).toArray(JAVA_BYTE))).toString();
        } catch (CharacterCodingException e) {
            throw new Mismatch(what + " is not UTF-8");
        }
    }

    // ---- the comparison ------------------------------------------------------------------------------------------------

    private static String show(String s) { return s == null ? "null" : PyRuntime.pyRepr(s); }

    private static void same(String what, String descriptor, String library) {
        if (descriptor == null ? library != null : !descriptor.equals(library)) {
            throw new Mismatch(what + ": " + show(descriptor) + " in the descriptor, " + show(library) + " in the library");
        }
    }

    private static void compare(ExtDescriptor d, Table t) {
        same("version", d.version(), t.version);
        same("doc", d.doc(), t.doc);
        if (d.functions().size() != t.functions.size()) {
            throw new Mismatch(d.functions().size() + " functions in the descriptor, " + t.functions.size() + " in the library");
        }
        for (int i = 0; i < t.functions.size(); i++) {
            ExtDescriptor.FunctionDef fd = d.functions().get(i);
            FnEntry f = t.functions.get(i);
            same("function " + i + " name", fd.name(), f.name());
            same("function " + f.name() + " signature", fd.signature(), f.signature());
            same("function " + f.name() + " doc", fd.doc(), f.doc());
            if ((f.flags() & ~1) != 0) throw new Mismatch("function " + f.name() + " has unknown flags 0x" + Integer.toHexString(f.flags()));
            same("function " + f.name() + " path", fd.path(), (f.flags() & 1) != 0 ? "handle" : "direct");
        }
        if (d.exceptions().size() != t.exceptions.size()) {
            throw new Mismatch(d.exceptions().size() + " exceptions in the descriptor, " + t.exceptions.size() + " in the library");
        }
        for (int i = 0; i < t.exceptions.size(); i++) {
            ExtDescriptor.ExceptionDef ed = d.exceptions().get(i);
            ExcEntry e = t.exceptions.get(i);
            same("exception " + i + " name", ed.name(), e.name());
            String base = e.base() >= 1 && e.base() <= ExtDescriptor.BASES.size() ? ExtDescriptor.BASES.get(e.base() - 1)
                : "kind " + Integer.toUnsignedString(e.base());
            same("exception " + e.name() + " base", ed.base(), base);
            same("exception " + e.name() + " doc", ed.doc(), e.doc());
        }
    }

    // ---- the module ----------------------------------------------------------------------------------------------------

    private static PyModule build(String name, ExtDescriptor d, Table t, SymbolLookup lookup) {
        PyModule m = new PyModule(name, "pyjvm315.runtime.ExtModule");
        MethodHandle freeBuf = Linker.nativeLinker().downcallHandle(t.freeBuf, ExtDirect.FREE_BUF);
        // the direct-path call handles first: a function the runtime cannot call fails the import before any class exists
        List<NativeFunction.ArrayBody> bodies = new ArrayList<>();
        for (int i = 0; i < t.functions.size(); i++) {
            FnEntry f = t.functions.get(i);
            ExtSignature sig = d.functions().get(i).parsed();
            MemorySegment fn = f.ptr();
            if ((f.flags() & 1) != 0) {
                String qualname = name + "." + f.name();
                bodies.add(slots -> ExtAbi.callHandle(qualname, sig, fn, slots));
            } else {
                try {
                    bodies.add(ExtDirect.bind(name, f.name(), sig, fn, freeBuf));
                } catch (PyException e) {
                    throw importError(name, e.getMessage());
                }
            }
        }
        for (ExcEntry e : t.exceptions) {
            PyClass cls = (PyClass) PyRuntime.classCreate(e.name(), name);
            PyRuntime.classAddBase(cls, PyRuntime.builtinType(ExtDescriptor.BASES.get(e.base() - 1)));
            NativeTypes.finish(cls);
            if (e.doc() != null) cls.attrs.put("__doc__", e.doc());
            e.idSlot().set(JAVA_INT, 0, ExtAbi.registerException(cls));
            m.attrs.put(e.name(), cls);
        }
        for (int i = 0; i < t.functions.size(); i++) {
            FnEntry f = t.functions.get(i);
            m.attrs.put(f.name(), NativeFunction.ofArray(f.name(), d.functions().get(i).parsed(), bodies.get(i), m));
        }
        return m;
    }
}
