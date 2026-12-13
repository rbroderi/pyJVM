// SPDX-License-Identifier: GPL-3.0-or-later
package pyjvm315.runtime;

import java.io.PrintStream;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationTargetException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.function.Supplier;

/**
 * Test-only probe for the Q2 E2 classes ({@code ExtJson}, {@code ExtSignature}, {@code ExtConvert}, {@code ExtDescriptor},
 * {@code NativeFunction.ofArray}). Compiled by tests/test_ext_descriptor.py against the built
 * runtime; prints UTF-8 lines on stdout and exits 0.
 *
 * <pre>
 * desc  file...        one line per descriptor file: "ok <summary>" or the ImportError text
 * sig   file           one line per line of the file (a signature string): "ok <canonical summary>" or "bad <offset> <what>"
 * json  file...        "ok" or "bad <offset> <what>" for each JSON text file
 * find  module         the URL of the module's descriptor, "none", or the ImportError text
 * py                   runs the compiled program ConformanceMain with a module "extprobe" it can import (see below)
 * </pre>
 * Module {@code extprobe}: {@code conv(type, value, fname, pname)} converts the value as the signature type says and gives
 * it back ("&lt;Java form&gt; -> &lt;Python repr&gt;"); {@code make(fname, signature)} is an extension function whose body
 * returns the bound slots as a list; {@code fromutf8(bytes)} is the UTF-8 result conversion.
 */
public final class ExtConvertProbe {
    private ExtConvertProbe() {}

    public static void main(String[] args) throws Exception {
        PrintStream out = new PrintStream(System.out, true, StandardCharsets.UTF_8);
        String mode = args.length == 0 ? "" : args[0];
        switch (mode) {
            case "desc": for (int i = 1; i < args.length; i++) out.println(desc(args[i])); break;
            case "json": for (int i = 1; i < args.length; i++) out.println(json(args[i])); break;
            case "sig":
                for (String line : Files.readAllLines(Path.of(args[1]), StandardCharsets.UTF_8)) out.println(sig(line));
                break;
            case "find": out.println(find(args[1])); break;
            case "py": py(); break;
            default:
                out.println("usage: desc|json|sig|find|py");
                System.exit(2);
        }
    }

    private static String desc(String file) throws Exception {
        String text = Files.readString(Path.of(file), StandardCharsets.UTF_8);
        try {
            ExtDescriptor d = ExtDescriptor.parse(text, file);
            StringBuilder sb = new StringBuilder("ok ").append(d.module()).append(' ').append(d.version()).append(' ').append(d.abi());
            sb.append(" libs=").append(String.join(",", d.libraries().keySet()));
            sb.append(" functions=");
            for (ExtDescriptor.FunctionDef f : d.functions()) sb.append(f.name()).append(':').append(f.path()).append(';');
            sb.append(" exceptions=");
            for (ExtDescriptor.ExceptionDef e : d.exceptions()) sb.append(e.name()).append('/').append(e.base()).append(';');
            return sb.toString();
        } catch (PyException e) {
            return e.typeName + ": " + PyRuntime.pyStr(e.value);
        }
    }

    private static String json(String file) throws Exception {
        try {
            ExtJson.parse(Files.readString(Path.of(file), StandardCharsets.UTF_8));
            return "ok";
        } catch (ExtJson.Bad e) {
            return "bad " + e.offset;
        }
    }

    private static String sig(String text) {
        try {
            ExtSignature s = ExtSignature.parse("f", text);
            StringBuilder sb = new StringBuilder("ok ");
            for (ExtSignature.Param p : s.params) {
                sb.append(p.positionalOnly() ? "P" : p.keywordOnly() ? "K" : "N").append(':').append(p.name()).append(':').append(p.type().text());
                if (p.hasDefault()) sb.append('=').append(PyRuntime.pyRepr(p.dflt()));
                sb.append(' ');
            }
            sb.append("-> ").append(s.ret == null ? "unit" : s.ret.text()).append(s.raises ? " !" : "");
            return sb.toString();
        } catch (ExtSignature.Bad e) {
            return "bad " + e.offset + " " + e.what;
        }
    }

    private static String find(String module) {
        try {
            java.net.URL url = ExtDescriptor.find(module);
            return url == null ? "none" : url.toString();
        } catch (PyException e) {
            return e.typeName + ": " + PyRuntime.pyStr(e.value);
        }
    }

    // ---- the Python side --------------------------------------------------------------------------------------------

    @SuppressWarnings("unchecked")
    private static void py() throws Exception {
        Field f = ExtensionRegistry.class.getDeclaredField("BUILTIN");
        f.setAccessible(true);
        ((Map<String, Supplier<PyModule>>) f.get(null)).put("extprobe", ExtConvertProbe::module);
        try {
            Class.forName("ConformanceMain").getMethod("main", String[].class).invoke(null, (Object) new String[0]);
        } catch (InvocationTargetException e) {
            Throwable t = e.getCause();
            if (t instanceof RuntimeException r) throw r;
            if (t instanceof Error err) throw err;
            throw e;
        }
    }

    private static PyModule module() {
        PyModule m = new PyModule("extprobe", "pyjvm315.runtime.ExtConvertProbe");
        NativeTypes.fn(m, "conv", (a, k) -> conv((String) a.get(0), a.get(1), (String) a.get(2), (String) a.get(3)));
        NativeTypes.fn(m, "make", (a, k) -> {
            String fname = (String) a.get(0);
            ExtSignature sig = parseOrRaise(fname, (String) a.get(1));
            return NativeFunction.ofArray(fname, sig, slots -> new ArrayList<Object>(Arrays.asList(slots)), m);
        });
        NativeTypes.fn(m, "fromutf8", (a, k) -> {
            byte[] raw = IoUtil.bytesLike(a.get(0));
            return ExtConvert.fromUtf8(raw, "extprobe.fromutf8");
        });
        return m;
    }

    private static ExtSignature parseOrRaise(String fname, String text) {
        try {
            return ExtSignature.parse(fname, text);
        } catch (ExtSignature.Bad e) {
            throw new PyException("ValueError", e.getMessage());
        }
    }

    private static String conv(String type, Object value, String fname, String pname) {
        ExtSignature.Type t = parseOrRaise("t", "(x:" + type + ")->unit").params[0].type();
        Object java = ExtConvert.arg(t, value, fname, pname);
        Object back = ExtConvert.result(t, java, "extprobe.conv");
        return describe(java) + " -> " + PyRuntime.pyRepr(back);
    }

    private static String describe(Object o) {
        if (o == null) return "absent";
        if (o instanceof byte[] b) return Arrays.toString(b);
        if (o instanceof short[] b) return Arrays.toString(b);
        if (o instanceof int[] b) return Arrays.toString(b);
        if (o instanceof long[] b) return Arrays.toString(b);
        if (o instanceof float[] b) return Arrays.toString(b);
        if (o instanceof double[] b) return Arrays.toString(b);
        return o.getClass().getSimpleName() + " " + o;
    }
}
