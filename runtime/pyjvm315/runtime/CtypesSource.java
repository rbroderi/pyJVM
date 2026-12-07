// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Set;

/** The {@code _ctypes} package: PyPy's lib_pypy/_ctypes, vendored under {@code ctypes/} as resources and served as a builtin
 *  package. {@code _ctypes} is {@code ctypes/__init__.py}; {@code _ctypes.<sub>} is {@code ctypes/<sub>.py}. */
final class CtypesSource {
    private CtypesSource() {}

    static final String PACKAGE = "_ctypes";
    /** The submodules, in the order of their files; each is also a name in {@code sys.builtin_module_names}. */
    static final String[] SUBMODULES = {"_cfield", "_compat", "_lane", "_layout313", "_layout_pyjvm", "array", "basics", "builtin", "dll", "dummy", "function", "pointer", "primitive", "structure", "union"};
    private static final Set<String> SUBS = Set.of(SUBMODULES);

    static boolean handles(String name) {
        return name.equals(PACKAGE) || name.startsWith(PACKAGE + ".") && SUBS.contains(name.substring(PACKAGE.length() + 1));
    }

    /** Import entry used by PyRuntime.importNative. The module body is compiled in-process by the self-hosted compiler,
     *  which itself imports native modules on another thread, so this must not run under PyRuntime's NATIVE_LOCK. */
    static PyModule load(String name) {
        synchronized (CtypesSource.class) {
            PyModule cached = ImportSupport.cachedModule(name);
            if (cached != null) return cached;
            PyModule m;
            try {
                m = module(name);
            } catch (RuntimeException | Error e) {   // e.g. the helper library is missing: leave nothing half-initialized behind
                forget(name);
                throw e;
            }
            PyRuntime.MODULE_CACHE.put(name, m);
            ImportSupport.register(name, m);
            return m;
        }
    }

    /** Drops a module that failed in its body; the package takes every submodule with it, as they share its state. */
    private static void forget(String name) {
        forgetOne(name);
        if (name.equals(PACKAGE)) for (String sub : SUBMODULES) forgetOne(PACKAGE + "." + sub);
    }

    private static void forgetOne(String name) {
        PyModule m = ImportSupport.cachedModule(name);
        if (m != null) ImportSupport.unregister(name, m);
        PyRuntime.MODULE_CACHE.remove(name);
    }

    static PyModule module(String name) {
        boolean pkg = name.equals(PACKAGE);
        String file = "ctypes/" + (pkg ? "__init__" : name.substring(PACKAGE.length() + 1)) + ".py";
        String filename = "<" + name + ">";
        try (InputStream in = CtypesSource.class.getResourceAsStream(file)) {
            if (in == null) throw new IllegalStateException("missing module source " + file);
            String text = new String(in.readAllBytes(), StandardCharsets.UTF_8);
            // C3: the build compiled this text; a missing or stale entry only means the ordinary (slow) compile path
            try (InputStream cls = CtypesSource.class.getResourceAsStream(file + LangVersion.MAJOR + LangVersion.MINOR + ".cls")) {
                if (cls != null) ClassCache.bundle(filename, text, cls.readAllBytes());
            }
            return ImportSupport.execText(name, text, filename, m -> {
                if (pkg) m.dict.put("__path__", new ArrayList<Object>());   // a package, with no search path: submodules are builtin
                m.dict.put("__package__", pkg ? "" : PACKAGE);               // G1b: CPython's _ctypes.__package__ is ''
            });
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
    }
}
