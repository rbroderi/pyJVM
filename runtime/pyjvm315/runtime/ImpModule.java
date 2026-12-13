// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.NativeTypes.*;

import java.util.ArrayList;
import java.util.concurrent.locks.ReentrantLock;

/**
 * {@code _imp}: what importlib's bootstrap asks of the interpreter. Built-in modules are the Java-implemented
 * ones ({@link ExtensionRegistry}); there are no frozen modules and no C extension modules, so the
 * frozen and extension entry points report that honestly (is_frozen is False, extension_suffixes is empty and
 * create_dynamic is absent, so importlib registers no extension loader).
 */
public final class ImpModule {
    private ImpModule() {}

    private static final ReentrantLock IMPORT_LOCK = new ReentrantLock();

    static PyModule create() {
        PyModule m = new PyModule("_imp", "pyjvm315.runtime.ImpModule");
        fn(m, "lock_held", (a, k) -> IMPORT_LOCK.isLocked());
        fn(m, "acquire_lock", (a, k) -> { IMPORT_LOCK.lock(); return null; });
        fn(m, "release_lock", (a, k) -> {
            if (!IMPORT_LOCK.isHeldByCurrentThread()) throw new PyException("RuntimeError", "not holding the import lock");
            IMPORT_LOCK.unlock();
            return null;
        });
        fn(m, "is_builtin", (a, k) -> ExtensionRegistry.knows(name(a)) ? 1L : 0L);
        fn(m, "create_builtin", (a, k) -> {
            String name = (String) PyRuntime.getattr(a.get(0), "name");
            if (!ExtensionRegistry.knows(name)) throw new PyException("ImportError", "no built-in module named " + name);
            return PyRuntime.importNative(name);
        });
        fn(m, "exec_builtin", (a, k) -> 0L);
        fn(m, "is_frozen", (a, k) -> false);
        fn(m, "is_frozen_package", (a, k) -> { throw frozenMissing(name(a)); });
        fn(m, "find_frozen", (a, k) -> null);
        fn(m, "get_frozen_object", (a, k) -> { throw frozenMissing(name(a)); });
        fn(m, "init_frozen", (a, k) -> { throw frozenMissing(name(a)); });
        // What CPython's Python/import.c defines for the test support (import_helper.frozen_modules and
        // multi_interp_extensions_check). pyJVM has no frozen modules, so the frozen override is stored but changes nothing,
        // and the frozen table is empty.
        fn(m, "_override_frozen_modules_for_tests", (a, k) -> {
            frozenOverride = cInt(oneArg("_override_frozen_modules_for_tests", a, k));
            return null;
        });
        fn(m, "_frozen_module_names", (a, k) -> {
            if (!k.isEmpty()) throw new PyException("TypeError", "_imp._frozen_module_names() takes no keyword arguments");
            if (!a.isEmpty()) throw new PyException("TypeError", "_imp._frozen_module_names() takes no arguments (" + a.size() + " given)");
            return new ArrayList<Object>();
        });
        // pyJVM has only the main interpreter, and CPython refuses this function there (it exists to relax a
        // sub-interpreter's check_multi_interp_extensions setting).
        fn(m, "_override_multi_interp_extensions_check", (a, k) -> {
            cInt(oneArg("_override_multi_interp_extensions_check", a, k));
            throw new PyException("RuntimeError", "_imp._override_multi_interp_extensions_check() cannot be used in the main interpreter");
        });
        fn(m, "extension_suffixes", (a, k) -> new ArrayList<Object>());
        fn(m, "_set_lazy_attributes", (a, k) -> null);
        fn(m, "source_hash", (a, k) -> { throw new PyException("NotImplementedError", "_imp.source_hash: hash-based .pyc files are not supported"); });
        fn(m, "_fix_co_filename", (a, k) -> { throw new PyException("NotImplementedError", "_imp._fix_co_filename: pyJVM has no CPython code objects to patch"); });
        m.attrs.put("pyc_magic_number_token", 0x0a0d7079L);
        m.attrs.put("check_hash_based_pycs", "never");
        return m;
    }

    /** The last value given to {@code _override_frozen_modules_for_tests}: 0 no override, 1 on, -1 off. */
    private static volatile int frozenOverride;

    private static Object oneArg(String fname, java.util.List<Object> a, java.util.Map<Object, Object> k) {
        if (!k.isEmpty()) throw new PyException("TypeError", "_imp." + fname + "() takes no keyword arguments");
        if (a.size() != 1) throw new PyException("TypeError", "_imp." + fname + "() takes exactly one argument (" + a.size() + " given)");
        return a.get(0);
    }

    /** A Python int as a C {@code int}. */
    private static int cInt(Object o) {
        java.math.BigInteger b = BuiltinsExtra.rangeIndex(o);
        if (b.bitLength() > 31) throw new PyException("OverflowError", "Python int too large to convert to C int");
        return b.intValue();
    }

    private static String name(java.util.List<Object> a) {
        if (a.isEmpty() || !(a.get(0) instanceof String s)) throw new PyException("TypeError", "name must be str");
        return s;
    }

    private static PyException frozenMissing(String name) {
        return new PyException("ImportError", "No such frozen object named '" + name + "'");
    }
}
