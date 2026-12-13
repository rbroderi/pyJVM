// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.io.File;
import java.io.IOException;
import java.net.URI;
import java.net.URL;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Enumeration;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.zip.ZipFile;

/**
 * An extension module's descriptor (design D3, R1-02), the rules D3 and D4 give it, and where it is found (D2).
 *
 * <p>{@code META-INF/pyjvm/extensions/<module>.json}. {@link #parse} reads the JSON strictly ({@link ExtJson}) and checks
 * every rule; it raises {@code ImportError: bad extension descriptor <origin>: <path>: <what>}. The Python twin
 * {@code pyjvm315/ext/descriptor.py: validate} gives the same {@code <path>: <what>} for the same document. The library
 * itself is not looked at here: {@link #find} only locates descriptors and nothing on the import path calls it yet.
 */
record ExtDescriptor(int schema, String module, String kind, String abi, String version, String doc, Map<String, String> libraries,
                     List<FunctionDef> functions, List<ExceptionDef> exceptions) {

    /** An {@code ImportError} whose {@code name} attribute is the module when it is known (as every import failure sets it). */
    private static PyException importError(String module, String message) {
        Map<String, Object> attrs = new LinkedHashMap<>();
        if (module != null) attrs.put("name", module);
        return new PyException("ImportError", new PyExcArgs(NativeTypes.tuple(message), null, attrs));
    }

    /** One function: {@code signature} is the text, {@code parsed} its D4 parse; {@code path} is {@code direct} or {@code handle}. */
    record FunctionDef(String name, String signature, String doc, String path, ExtSignature parsed) {}

    /** One exception class the module creates at import. */
    record ExceptionDef(String name, String base, String doc) {}

    static final String DIR = "META-INF/pyjvm/extensions";
    /** The platform tags of {@code NativeLoader}; the library of tag {@code T} lives under {@code META-INF/pyjvm/native/T/}. */
    static final List<String> TAGS = List.of("linux-x86_64", "linux-aarch64", "macos-aarch64", "windows-x86_64");
    /** The exception names ABI 0.1 can name as a base (design D5, kinds 1 to 31). */
    static final List<String> BASES = List.of("BaseException", "Exception", "TypeError", "ValueError", "OverflowError", "ZeroDivisionError",
        "ArithmeticError", "RuntimeError", "NotImplementedError", "KeyError", "IndexError", "LookupError", "AttributeError", "NameError",
        "AssertionError", "BufferError", "EOFError", "ImportError", "MemoryError", "StopIteration", "OSError", "FileNotFoundError",
        "FileExistsError", "PermissionError", "TimeoutError", "InterruptedError", "IsADirectoryError", "NotADirectoryError",
        "BrokenPipeError", "ConnectionError", "SystemError");

    private static final String NAME = "[A-Za-z_][A-Za-z0-9_]*";
    private static final String LIBRARY_FILE = "[A-Za-z0-9_+-][A-Za-z0-9._+-]*";
    private static final List<String> KEYS = List.of("schema", "module", "kind", "abi", "version", "doc", "libraries", "functions", "exceptions");
    private static final List<String> FUNCTION_KEYS = List.of("name", "signature", "doc", "path");
    private static final List<String> EXCEPTION_KEYS = List.of("name", "base", "doc");

    /** A rule broken: {@code path} and {@code what} are the two halves of the error text. */
    private static final class Rule extends RuntimeException {
        Rule(String path, String what) { super(path + ": " + what, null, false, false); }
    }

    static boolean validName(String name) { return name != null && name.matches(NAME); }

    static ExtDescriptor parse(String json, String origin) {
        String module = null;
        try {
            Object root;
            try {
                root = ExtJson.parse(json);
            } catch (ExtJson.Bad e) {
                throw new Rule("$", "invalid JSON: " + e.getMessage());
            }
            if (root instanceof Map<?, ?> m && m.get("module") instanceof String s && validName(s)) module = s;
            return build(root);
        } catch (Rule r) {
            throw importError(module, "bad extension descriptor " + origin + ": " + r.getMessage());
        }
    }

    // ---- the rules -------------------------------------------------------------------------------------------------

    private static String quote(String s) { return "'" + s + "'"; }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> object(Object value, String path, List<String> keys) {
        if (!(value instanceof Map)) throw new Rule(path, "must be a JSON object");
        Map<String, Object> map = (Map<String, Object>) value;
        for (String key : map.keySet()) if (!keys.contains(key)) throw new Rule(path, "unknown key " + quote(key));
        for (String key : keys) if (!map.containsKey(key)) throw new Rule(path, "missing key " + quote(key));
        return map;
    }

    private static String string(Object value, String path, String what) {
        if (!(value instanceof String s)) throw new Rule(path, what);
        return s;
    }

    private static String docOf(Object value, String path) {
        if (value != null && !(value instanceof String)) throw new Rule(path, "must be a string or null");
        return (String) value;
    }

    private static ExtDescriptor build(Object root) {
        Map<String, Object> top = object(root, "$", KEYS);
        if (!(top.get("schema") instanceof Long schema) || schema != 0L) throw new Rule("$.schema", "must be the integer 0");
        String module = string(top.get("module"), "$.module", "must be a module name (letters, digits and '_', not starting with a digit)");
        if (!validName(module)) throw new Rule("$.module", "must be a module name (letters, digits and '_', not starting with a digit)");
        if (!"pyjvm".equals(top.get("kind"))) throw new Rule("$.kind", "must be 'pyjvm'");
        String abi = string(top.get("abi"), "$.abi", "must be '<major>.<minor>' (decimal numbers)");
        if (!abi.matches("(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)")) throw new Rule("$.abi", "must be '<major>.<minor>' (decimal numbers)");
        String version = string(top.get("version"), "$.version", "must be a non-empty string");
        if (version.isEmpty()) throw new Rule("$.version", "must be a non-empty string");
        String doc = docOf(top.get("doc"), "$.doc");
        Map<String, String> libraries = libraries(top.get("libraries"));
        Set<String> names = new LinkedHashSet<>();
        List<FunctionDef> functions = functions(top.get("functions"), names);
        List<ExceptionDef> exceptions = exceptions(top.get("exceptions"), names);
        return new ExtDescriptor(0, module, "pyjvm", abi, version, doc, Collections.unmodifiableMap(libraries),
            Collections.unmodifiableList(functions), Collections.unmodifiableList(exceptions));
    }

    @SuppressWarnings("unchecked")
    private static Map<String, String> libraries(Object value) {
        if (!(value instanceof Map)) throw new Rule("$.libraries", "must be a JSON object");
        Map<String, Object> map = (Map<String, Object>) value;
        if (map.isEmpty()) throw new Rule("$.libraries", "must name at least one library");
        Map<String, String> out = new LinkedHashMap<>();
        for (Map.Entry<String, Object> e : map.entrySet()) {
            String tag = e.getKey();
            if (!TAGS.contains(tag)) throw new Rule("$.libraries", "unknown platform tag " + quote(tag) + " (use " + String.join(", ", TAGS) + ")");
            String path = "$.libraries[\"" + tag + "\"]";
            String what = "must be a path 'META-INF/pyjvm/native/" + tag + "/<file>'";
            String file = string(e.getValue(), path, what);
            String prefix = "META-INF/pyjvm/native/" + tag + "/";
            if (!file.startsWith(prefix) || !file.substring(prefix.length()).matches(LIBRARY_FILE)) throw new Rule(path, what);
            out.put(tag, file);
        }
        return out;
    }

    @SuppressWarnings("unchecked")
    private static List<FunctionDef> functions(Object value, Set<String> names) {
        if (!(value instanceof List)) throw new Rule("$.functions", "must be a JSON array");
        List<Object> list = (List<Object>) value;
        List<FunctionDef> out = new ArrayList<>();
        for (int i = 0; i < list.size(); i++) {
            String at = "$.functions[" + i + "]";
            Map<String, Object> f = object(list.get(i), at, FUNCTION_KEYS);
            String name = string(f.get("name"), at + ".name", "must be an identifier");
            if (!validName(name)) throw new Rule(at + ".name", "must be an identifier");
            if (!names.add(name)) throw new Rule(at + ".name", "duplicate name " + quote(name));
            String sig = string(f.get("signature"), at + ".signature", "must be a string");
            ExtSignature parsed;
            try {
                parsed = ExtSignature.parse(name, sig);
            } catch (ExtSignature.Bad b) {
                throw new Rule(at + ".signature", "bad signature: " + b.getMessage());
            }
            String doc = docOf(f.get("doc"), at + ".doc");
            Object path = f.get("path");
            if (!"direct".equals(path) && !"handle".equals(path)) throw new Rule(at + ".path", "must be 'direct' or 'handle'");
            if (path.equals("direct") && usesObj(parsed)) throw new Rule(at + ".signature", "a 'direct' function cannot use the type obj");
            out.add(new FunctionDef(name, sig, doc, (String) path, parsed));
        }
        return out;
    }

    private static boolean usesObj(ExtSignature sig) {
        for (ExtSignature.Param p : sig.params) if (p.type().scalar() == ExtSignature.Scalar.OBJ) return true;
        return sig.ret != null && sig.ret.scalar() == ExtSignature.Scalar.OBJ;
    }

    @SuppressWarnings("unchecked")
    private static List<ExceptionDef> exceptions(Object value, Set<String> names) {
        if (!(value instanceof List)) throw new Rule("$.exceptions", "must be a JSON array");
        List<Object> list = (List<Object>) value;
        List<ExceptionDef> out = new ArrayList<>();
        for (int i = 0; i < list.size(); i++) {
            String at = "$.exceptions[" + i + "]";
            Map<String, Object> x = object(list.get(i), at, EXCEPTION_KEYS);
            String name = string(x.get("name"), at + ".name", "must be an identifier");
            if (!validName(name)) throw new Rule(at + ".name", "must be an identifier");
            if (!names.add(name)) throw new Rule(at + ".name", "duplicate name " + quote(name));
            String base = string(x.get("base"), at + ".base", "must be one of " + String.join(", ", BASES));
            if (!BASES.contains(base)) throw new Rule(at + ".base", "must be one of " + String.join(", ", BASES));
            out.add(new ExceptionDef(name, base, docOf(x.get("doc"), at + ".doc")));
        }
        return out;
    }

    // ---- where descriptors are found (D2) ---------------------------------------------------------------------------

    /**
     * The URL of {@code META-INF/pyjvm/extensions/<module>.json}: the class path first, then each entry of the environment
     * variable {@code PYJVM_EXT_PATH} (read now, a {@code File.pathSeparator} list of jars and directories), the first hit
     * winning. A second hit at another location is ignored; with {@code PYJVM_NATIVE_TRACE=1} one line on stderr says so.
     * Entries of {@code PYJVM_EXT_PATH} that do not exist or are not jars are skipped (as CPython skips such
     * {@code sys.path} entries), with a trace line. Null when there is no such module (or the name is not a module name).
     * A name that is a built-in module's is an {@code ImportError}.
     */
    static URL find(String module) {
        if (!validName(module)) return null;
        String resource = DIR + "/" + module + ".json";
        List<String> hits = new ArrayList<>();
        URL first = null;
        try {
            ClassLoader loader = ExtDescriptor.class.getClassLoader();
            Enumeration<URL> found = (loader == null ? ClassLoader.getSystemClassLoader() : loader).getResources(resource);
            while (found.hasMoreElements()) {
                URL url = found.nextElement();
                if (first == null) first = url;
                hits.add(url.toString());
            }
        } catch (IOException e) {
            throw importError(module, "cannot search the class path for extension module '" + module + "': " + e);
        }
        String ext = System.getenv("PYJVM_EXT_PATH");
        if (ext != null) {
            for (String entry : ext.split(java.util.regex.Pattern.quote(File.pathSeparator))) {
                if (entry.isEmpty()) continue;
                URL url = inEntry(new File(entry), resource);
                if (url == null) continue;
                if (hits.contains(url.toString())) continue;
                if (first == null) first = url;
                hits.add(url.toString());
            }
        }
        if (first == null) return null;
        for (int i = 1; i < hits.size(); i++) {
            NativeLoader.traceLine("pyjvm: extension module " + module + " also found at " + hits.get(i) + "; ignored (using " + hits.get(0) + ")");
        }
        if (ExtensionRegistry.isBuiltin(module)) {
            throw importError(module, "extension module '" + module + "' at " + first + " has the name of a built-in module");
        }
        return first;
    }

    private static URL inEntry(File entry, String resource) {
        try {
            if (entry.isDirectory()) {
                File file = new File(entry, resource);
                return file.isFile() ? file.toURI().toURL() : null;
            }
            if (!entry.isFile()) {
                NativeLoader.traceLine("pyjvm: PYJVM_EXT_PATH entry " + entry + " does not exist; skipped");
                return null;
            }
            try (ZipFile zip = new ZipFile(entry)) {
                if (zip.getEntry(resource) == null) return null;
            }
            return URI.create("jar:" + entry.toURI() + "!/" + resource).toURL();
        } catch (IOException e) {
            NativeLoader.traceLine("pyjvm: PYJVM_EXT_PATH entry " + entry + " is not a jar or directory (" + e + "); skipped");
            return null;
        }
    }
}
