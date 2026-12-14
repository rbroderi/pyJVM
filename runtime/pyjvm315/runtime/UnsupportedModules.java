// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Tier E messages (Q2 G2-12): the {@code ModuleNotFoundError} for a module that pyJVM will not provide keeps CPython's type
 * and {@code name}, and its message says why: {@code No module named 'm' (not supported on pyJVM: <reason>)}.
 *
 * <p>The hook wraps the module global {@code _find_and_load} of importlib's {@code _bootstrap} (every import form reaches it).
 * It is not a meta-path finder: a finder that raises would make {@code importlib.util.find_spec} raise, and one that returns a
 * spec would make the module look present. The original call runs first; only an exception of exactly the type
 * {@code ModuleNotFoundError}, whose {@code name} is in the table and whose message is exactly {@code No module named '<name>'},
 * is touched, and only its message changes: it is the same exception object, re-raised.
 *
 * <p>A reason must not contain the audit's implementation-detail markers (the CPython name, "implementation detail", the
 * reference-count word): a skip text built from the message would leave the denominator and change the rates.
 */
final class UnsupportedModules {
    private UnsupportedModules() {}

    /** Module name to reason; the confirmed tier E import names, nothing else. */
    static final Map<String,String> TABLE = Map.of(
        "_testinternalcapi", "it exposes internals of the C interpreter that pyJVM does not have",
        "_tkinter", "pyJVM has no Tcl/Tk binding",
        "readline", "no line-editing library is bound yet; planned over JLine",
        "_testcapi", "the C API test module; C extensions are track C of the native-extensions plan");

    /** The message of the error for a table name: {@code No module named 'm' (not supported on pyJVM: <reason>)}. */
    static String message(String name) {
        return "No module named '" + name + "' (not supported on pyJVM: " + TABLE.get(name) + ")";
    }

    /** Replaces {@code _find_and_load} in importlib's bootstrap namespace with the wrapper. */
    static void install(PyModule boot) {
        Object original = PyRuntime.moduleGetattr(boot, "_find_and_load");
        boot.dict.put("_find_and_load", new NativeFunction("_find_and_load", (a, k) -> {
            try {
                return PyRuntime.callFunction(original, new ArrayList<Object>(a), new LinkedHashMap<Object,Object>(k));
            } catch (PyException e) {
                throw rewrite(e);
            }
        }));
    }

    /**
     * {@code e} itself unless it is the plain missing-module error of a table name. Then the message of the exception
     * object changes in place (its {@code args} tuple), and a throwable with the same state replaces {@code e}: the Java
     * message of a {@link PyException} is fixed when it is built, and {@code pyStr} of a thrown one reads it.
     */
    private static PyException rewrite(PyException e) {
        if (!e.typeName.equals("ModuleNotFoundError") || !(e.value instanceof PyExcArgs payload) || payload.attrs == null) return e;
        if (!(payload.attrs.get("name") instanceof String name) || !TABLE.containsKey(name)) return e;
        List<Object> items = payload.args.items;
        if (items.size() != 1 || !("No module named '" + name + "'").equals(items.get(0))) return e;
        items.set(0, message(name));
        PyException r = new PyException(e.typeName, e.value, e.cause, e.context, e.suppressContext, e.traceback);
        r.instance = e.instance; r.tracedFrame = e.tracedFrame; r.lastActive = e.lastActive; r.syntax = e.syntax;
        r.handledView = e.handledView; r.reraised = e.reraised;
        return r;
    }
}
