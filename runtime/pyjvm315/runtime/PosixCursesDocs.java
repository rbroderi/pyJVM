// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;

/**
 * {@code __qualname__} and {@code __doc__} of the native methods and functions of {@code _curses} and {@code _curses_panel}
 * (N6 curses ticket 9). The texts are CPython's own, generated per language version by {@code tools/gen_curses_docs.py} into
 * {@code curses/docs_<major><minor>.bin} (records {@code key NUL doc SOH}; keys {@code window.x}, {@code panel.x},
 * {@code _curses.x}, {@code _curses_panel.x}); a lane without such a file has no docs (the attribute is None).
 * NativeTypes registers the methods as PyFunction, and PyRuntime serves a function's {@code metadata} entries, so the
 * values are put there at registration.
 */
final class PosixCursesDocs {
    private PosixCursesDocs() {}

    private static Map<String, String> table;

    private static synchronized Map<String, String> table() {
        if (table != null) return table;
        Map<String, String> t = new HashMap<>();
        String file = "curses/docs_" + LangVersion.MAJOR + LangVersion.MINOR + ".bin";
        try (InputStream in = PosixCursesDocs.class.getResourceAsStream(file)) {
            if (in != null) {
                String all = new String(in.readAllBytes(), StandardCharsets.UTF_8);
                int pos = 0;
                while (pos < all.length()) {
                    int end = all.indexOf('\u0001', pos);
                    if (end < 0) break;
                    int nul = all.indexOf('\0', pos);
                    if (nul >= 0 && nul < end) t.put(all.substring(pos, nul), all.substring(nul + 1, end));
                    pos = end + 1;
                }
            }
        } catch (IOException e) {
            // no docs: the attributes stay None
        }
        table = t;
        return t;
    }

    /** Sets {@code __qualname__} ({@code owner.name}) and {@code __doc__} on the method just registered on {@code c}. */
    static void method(PyClass c, String owner, String name) {
        PyFunction f = c.methods.get(name).function;
        f.metadata.put("__qualname__", owner + "." + name);
        f.metadata.put("__doc__", table().get(owner + "." + name));
    }

    /** Sets {@code __doc__} on the module-level native functions of {@code m} that have an entry for {@code module}. */
    static void functions(PyModule m, String module) {
        String prefix = module + ".";
        for (Map.Entry<String, String> e : table().entrySet()) {
            if (!e.getKey().startsWith(prefix)) continue;
            Object o = m.attrs.get(e.getKey().substring(prefix.length()));
            if (o instanceof NativeFunction nf) nf.attrs.put("__doc__", e.getValue());
        }
    }
}
