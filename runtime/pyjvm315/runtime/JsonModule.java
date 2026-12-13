// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.NativeTypes.*;

import java.math.BigInteger;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * {@code _json}, the accelerator of {@code json}: {@code scanstring}, {@code encode_basestring},
 * {@code encode_basestring_ascii}, {@code make_scanner} (the type {@code _json.Scanner}) and {@code make_encoder} (the type
 * {@code _json.Encoder}). A port of CPython's {@code Modules/_json.c}: {@link JsonScanner} is the decoder,
 * {@link JsonEncoder} the encoder, this class the module, the two types and the argument parsing with CPython's error
 * texts, which differ by lane (3.13 and 3.14 parse the arguments by hand, 3.15 uses Argument Clinic).
 */
final class JsonModule {
    private JsonModule() {}

    static final String ME = JsonModule.class.getName();
    private static final boolean CLINIC = LangVersion.atLeast(3, 15);
    private static PyClass scannerClass, encoderClass;
    /** The two string escapers of the running module: an encoder given one of them takes the fast path, as CPython's does. */
    static NativeFunction asciiFn, plainFn;

    static synchronized PyModule create() {
        PyModule m = new PyModule("_json", ME);
        asciiFn = new NativeFunction("encode_basestring_ascii", (a, k) -> encodeBasestring(a, k, "encode_basestring_ascii", true), m);
        plainFn = new NativeFunction("encode_basestring", (a, k) -> encodeBasestring(a, k, "encode_basestring", false), m);
        m.attrs.put("encode_basestring_ascii", asciiFn);
        m.attrs.put("encode_basestring", plainFn);
        fn(m, "scanstring", (a, k) -> scanstring(a, k));
        scannerClass = scannerType();
        encoderClass = encoderType();
        m.attrs.put("make_scanner", scannerClass);
        m.attrs.put("make_encoder", encoderClass);
        m.attrs.put("__doc__", "json speedups\n");
        return m;
    }

    // ---- argument parsing (PyArg_ParseTupleAndKeywords) ---------------------------------------------------------------

    /** Converts one argument; {@code pos} is its 1-based position. */
    interface Conv { Object apply(String fname, int pos, Object v); }

    static final Conv ANY = (f, p, v) -> v;
    static final Conv BOOL = (f, p, v) -> PyRuntime.truth(v);
    static final Conv SSIZE = (f, p, v) -> ssize(v);
    static final Conv STR = (f, p, v) -> {
        if (!(NativeSubclass.unwrap(v) instanceof String))
            throw new PyException("TypeError", f + "() argument " + p + " must be str, not " + (v == null ? "None" : PyRuntime.typeName(v)));
        return v;
    };

    static long ssize(Object o) {
        BigInteger b = BuiltinsExtra.rangeIndex(o);
        if (b.bitLength() > 63) throw new PyException("OverflowError", "Python int too large to convert to C ssize_t");
        return b.longValue();
    }

    /** CPython's vgetargskeywords for a signature of required parameters only: the same checks, in the same order. */
    static Object[] parse(String fname, String[] names, Conv[] convs, List<Object> args, Map<Object, Object> kw) {
        int len = names.length, nargs = args.size(), left = kw.size();
        if (nargs + left > len)
            throw new PyException("TypeError", fname + "() takes at most " + len + (nargs == 0 ? " keyword" : "") + " argument" + (len == 1 ? "" : "s") + " (" + (nargs + left) + " given)");
        Object[] out = new Object[len];
        for (int i = 0; i < len; i++) {
            boolean have = i < nargs;
            Object cur = have ? args.get(i) : null;
            if (left > 0 && kw.containsKey(names[i])) {
                if (have) throw new PyException("TypeError", "argument for " + fname + "() given by name ('" + names[i] + "') and position (" + (i + 1) + ")");
                cur = kw.get(names[i]);
                have = true;
                left--;
            }
            if (!have) throw new PyException("TypeError", fname + "() missing required argument '" + names[i] + "' (pos " + (i + 1) + ")");
            out[i] = convs[i].apply(fname, i + 1, cur);
        }
        if (left > 0) {
            for (Object key : kw.keySet())
                if (!java.util.Arrays.asList(names).contains(key)) throw new PyException("TypeError", "'" + key + "' is an invalid keyword argument for " + fname + "()");
        }
        return out;
    }

    static String badName(Object v) { return CLINIC && v == null ? "None" : PyRuntime.typeName(v); }

    // ---- module functions -----------------------------------------------------------------------------------------------

    private static Object encodeBasestring(List<Object> a, Map<Object, Object> k, String name, boolean ascii) {
        if (!k.isEmpty()) throw new PyException("TypeError", "_json." + name + "() takes no keyword arguments");
        if (a.size() != 1) throw new PyException("TypeError", "_json." + name + "() takes exactly one argument (" + a.size() + " given)");
        Object v = NativeSubclass.unwrap(a.get(0));
        if (!(v instanceof String s)) {
            throw new PyException("TypeError", CLINIC ? name + "() argument must be str, not " + badName(a.get(0))
                : "first argument must be a string, not " + PyRuntime.typeName(a.get(0)));
        }
        JsonEncoder.Out w = new JsonEncoder.Out();
        if (ascii) JsonEncoder.escapeAscii(w, s); else JsonEncoder.escapePlain(w, s);
        return w.toString();
    }

    private static Object scanstring(List<Object> a, Map<Object, Object> k) {
        if (!k.isEmpty()) throw new PyException("TypeError", (CLINIC ? "_json.scanstring()" : "scanstring()") + " takes no keyword arguments");
        int n = a.size();
        if (n < 2) throw new PyException("TypeError", CLINIC ? "scanstring expected at least 2 arguments, got " + n : "scanstring() takes at least 2 arguments (" + n + " given)");
        if (n > 3) throw new PyException("TypeError", CLINIC ? "scanstring expected at most 3 arguments, got " + n : "scanstring() takes at most 3 arguments (" + n + " given)");
        Object doc = a.get(0);
        long end;
        if (CLINIC) {
            if (!(NativeSubclass.unwrap(doc) instanceof String)) throw new PyException("TypeError", "scanstring() argument 1 must be str, not " + badName(doc));
            end = ssize(a.get(1));
        } else {
            end = ssize(a.get(1));
            if (!(NativeSubclass.unwrap(doc) instanceof String)) throw new PyException("TypeError", "first argument must be a string, not " + PyRuntime.typeName(doc));
        }
        boolean strict = n < 3 || PyRuntime.truth(a.get(2));
        JsonScanner.Src src = new JsonScanner.Src(doc, (String) NativeSubclass.unwrap(doc));
        if (end < 0 || src.len < end) throw new PyException("ValueError", "end is out of bounds");
        int[] nx = new int[1];
        String s = JsonScanner.scanString(src, (int) end, strict, nx);
        return tuple(s, (long) nx[0]);
    }

    /** {@code raise_errmsg}: {@code json.decoder.JSONDecodeError(msg, doc, pos)}. */
    static PyException decodeError(String msg, Object doc, long pos) {
        Object mod = ImportSupport.cachedModule("json.decoder");
        if (mod == null) mod = ImportSupport.doImport("json.decoder", null, null, tuple("JSONDecodeError"), 0L);
        Object cls = PyRuntime.getattr(mod, "JSONDecodeError");
        ArrayList<Object> args = new ArrayList<>();
        args.add(msg);
        args.add(doc);
        args.add(pos);
        Object inst = PyRuntime.callFunction(cls, args, new LinkedHashMap<Object, Object>());
        return PyRuntime.userException(inst);
    }

    // ---- the Scanner type ----------------------------------------------------------------------------------------------------

    private static PyClass scannerType() {
        PyClass cls = define("_json", "Scanner", null);
        Class<?> c = JsonModule.class;
        PyRuntime.classAddMethodEx(cls, "__new__", c, "scannerNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(cls, "__new__", cls.methods.get("__new__").function);
        methodVarKw(cls, c, "__call__", "scannerCall", "self", "args", "kwargs", new PyDict());
        String[] names = LangVersion.atLeast(3, 15)
            ? new String[]{"strict", "object_hook", "object_pairs_hook", "array_hook", "parse_float", "parse_int", "parse_constant"}
            : new String[]{"strict", "object_hook", "object_pairs_hook", "parse_float", "parse_int", "parse_constant"};
        for (String n : names) PyRuntime.classAddProperty(cls, n, ME, "sc_" + n, "readonly");
        PyRuntime.setattr(cls, "__doc__", "JSON scanner object");
        noPickle(cls, false);
        finish(cls);
        seal(cls);
        return cls;
    }

    private static JsonScanner.Cfg cfg(Object self) { return state(self, JsonScanner.Cfg.class, "_json.Scanner"); }

    @SuppressWarnings("unchecked")
    public static Object scannerNew(Object cls, Object args, Object kwargs) {
        Object[] a = parse("make_scanner", new String[]{"context"}, new Conv[]{ANY}, ((PyTuple) args).items, (Map<Object, Object>) kwargs);
        Object ctx = a[0];
        JsonScanner.Cfg s = new JsonScanner.Cfg();
        s.strict = PyRuntime.truth(PyRuntime.getattr(ctx, "strict"));
        s.objectHook = PyRuntime.getattr(ctx, "object_hook");
        s.pairsHook = PyRuntime.getattr(ctx, "object_pairs_hook");
        if (LangVersion.atLeast(3, 15)) s.arrayHook = PyRuntime.getattr(ctx, "array_hook");
        s.parseFloat = PyRuntime.getattr(ctx, "parse_float");
        s.parseInt = PyRuntime.getattr(ctx, "parse_int");
        s.parseConstant = PyRuntime.getattr(ctx, "parse_constant");
        s.floatFast = s.parseFloat == PyRuntime.builtinType("float");
        s.intFast = s.parseInt == PyRuntime.builtinType("int");
        return newInstance((PyClass) cls, s);
    }

    @SuppressWarnings("unchecked")
    public static Object scannerCall(Object self, Object args, Object kwargs) {
        JsonScanner.Cfg s = cfg(self);
        Object[] a = parse("scan_once", new String[]{"string", "idx"}, new Conv[]{ANY, SSIZE}, ((PyTuple) args).items, (Map<Object, Object>) kwargs);
        Object doc = a[0];
        if (!(NativeSubclass.unwrap(doc) instanceof String str))
            throw new PyException("TypeError", "first argument must be a string, not " + PyRuntime.typeName(doc));
        long idx = (Long) a[1];
        JsonScanner.Src src = new JsonScanner.Src(doc, str);
        if (idx < 0) throw new PyException("ValueError", "idx cannot be negative");
        if (idx >= src.len) throw new PyException("StopIteration", (Object) idx);
        int[] nx = new int[2];   // [0] the end index, [1] the nesting depth
        Object r = JsonScanner.scanOnce(s, src, new java.util.HashMap<>(), (int) idx, nx);
        return tuple(r, (long) nx[0]);
    }

    public static Object readonly(Object self, Object value) { throw new PyException("AttributeError", "readonly attribute"); }

    public static Object sc_strict(Object self) { return cfg(self).strict; }
    public static Object sc_object_hook(Object self) { return cfg(self).objectHook; }
    public static Object sc_object_pairs_hook(Object self) { return cfg(self).pairsHook; }
    public static Object sc_array_hook(Object self) { return cfg(self).arrayHook; }
    public static Object sc_parse_float(Object self) { return cfg(self).parseFloat; }
    public static Object sc_parse_int(Object self) { return cfg(self).parseInt; }
    public static Object sc_parse_constant(Object self) { return cfg(self).parseConstant; }

    // ---- the Encoder type ----------------------------------------------------------------------------------------------------

    private static final String[] ENCODER_NAMES = {"markers", "default", "encoder", "indent", "key_separator", "item_separator", "sort_keys", "skipkeys", "allow_nan"};

    private static PyClass encoderType() {
        PyClass cls = define("_json", "Encoder", null);
        Class<?> c = JsonModule.class;
        PyRuntime.classAddMethodEx(cls, "__new__", c, "encoderNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(cls, "__new__", cls.methods.get("__new__").function);
        methodVarKw(cls, c, "__call__", "encoderCall", "self", "args", "kwargs", new PyDict());
        for (int i = 0; i < 8; i++) PyRuntime.classAddProperty(cls, ENCODER_NAMES[i], ME, "en_" + ENCODER_NAMES[i], "readonly");
        PyRuntime.setattr(cls, "__doc__", "Encoder(markers, default, encoder, indent, key_separator, item_separator, sort_keys, skipkeys, allow_nan)");
        noPickle(cls, false);
        finish(cls);
        seal(cls);
        return cls;
    }

    private static JsonEncoder.Enc enc(Object self) { return state(self, JsonEncoder.Enc.class, "_json.Encoder"); }

    @SuppressWarnings("unchecked")
    public static Object encoderNew(Object cls, Object args, Object kwargs) {
        Conv markers = (f, p, v) -> {
            if (v != null && !(NativeSubclass.unwrap(v) instanceof PyDict d && !d.isFrozen())) {
                throw new PyException("TypeError", f + "() argument 1 must be dict or None, not " + PyRuntime.typeName(v));
            }
            return v;
        };
        Conv[] convs = {markers, ANY, ANY, ANY, STR, STR, BOOL, BOOL, BOOL};
        Object[] a = parse("make_encoder", ENCODER_NAMES, convs, ((PyTuple) args).items, (Map<Object, Object>) kwargs);
        JsonEncoder.Enc s = new JsonEncoder.Enc();
        s.markersObj = a[0];
        s.markers = a[0] == null ? null : (PyDict) NativeSubclass.unwrap(a[0]);
        s.defaultFn = a[1];
        s.encoder = a[2];
        s.indent = a[3];
        s.keySepObj = a[4];
        s.itemSepObj = a[5];
        s.keySep = (String) NativeSubclass.unwrap(a[4]);
        s.itemSep = (String) NativeSubclass.unwrap(a[5]);
        s.sortKeys = (Boolean) a[6];
        s.skipKeys = (Boolean) a[7];
        s.allowNan = (Boolean) a[8];
        s.fast = a[2] == asciiFn ? 1 : a[2] == plainFn ? 2 : 0;
        return newInstance((PyClass) cls, s);
    }

    @SuppressWarnings("unchecked")
    public static Object encoderCall(Object self, Object args, Object kwargs) {
        JsonEncoder.Enc s = enc(self);
        Object[] a = parse("_iterencode", new String[]{"obj", "_current_indent_level"}, new Conv[]{ANY, SSIZE}, ((PyTuple) args).items, (Map<Object, Object>) kwargs);
        return tuple(JsonEncoder.run(s, a[0], (Long) a[1]));
    }

    public static Object en_markers(Object self) { return enc(self).markersObj; }
    public static Object en_default(Object self) { return enc(self).defaultFn; }
    public static Object en_encoder(Object self) { return enc(self).encoder; }
    public static Object en_indent(Object self) { return enc(self).indent; }
    public static Object en_key_separator(Object self) { return enc(self).keySepObj; }
    public static Object en_item_separator(Object self) { return enc(self).itemSepObj; }
    public static Object en_sort_keys(Object self) { return enc(self).sortKeys; }
    public static Object en_skipkeys(Object self) { return enc(self).skipKeys; }
}
