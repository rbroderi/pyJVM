// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.TreeMap;

/**
 * {@code _missing_stdlib_info} (CPython 3.15): {@code _MISSING_STDLIB_MODULE_MESSAGES}, a dict from the name of a standard
 * library module that is missing to the text {@code traceback} prints for it instead of "Standard library module 'x' was
 * not found". The texts are those of {@link UnsupportedModules}, so the traceback shows the same line as {@code str(e)}.
 */
final class MissingStdlibInfoModule {
    private MissingStdlibInfoModule() {}

    static PyModule create() {
        PyModule m = new PyModule("_missing_stdlib_info", MissingStdlibInfoModule.class.getName());
        PyDict messages = new PyDict();
        for (String name : new TreeMap<>(UnsupportedModules.TABLE).keySet()) messages.put(name, UnsupportedModules.message(name));
        m.attrs.put("_MISSING_STDLIB_MODULE_MESSAGES", messages);
        return m;
    }
}
