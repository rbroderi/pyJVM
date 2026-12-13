// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Helpers for defining Python classes whose methods are Java static methods (the native modules of the import
 * system: _thread locks, _weakref.ref, _io.FileIO, ...). The classes are ordinary {@link PyClass} objects, so
 * Python code can subclass them (importlib does: {@code class KeyedRef(_weakref.ref)}). Java state lives in
 * {@link PyInstance#slotValues} under a key that is not a legal identifier.
 */
final class NativeTypes {
    private NativeTypes() {}

    static final String STATE = "\u0000state";

    static PyClass define(String module, String name, PyClass base) {
        // Q1b T7: every native class owns its module-name and qualified-name string objects (as CPython's C types do), so a protocol 4 pickle
        // writes each of them in full; builtins keeps one shared constant
        PyClass cls = (PyClass) PyRuntime.classCreate(name, "builtins".equals(module) || module == null ? module : new String(module));
        cls.qualname = new String(name);
        PyRuntime.classAddBase(cls, base != null ? base : PyRuntime.builtinType("object"));
        return cls;
    }

    /** Defaults for trailing parameters: {@code defaults("blocking", true, "timeout", -1L)}. */
    static PyDict defaults(Object... pairs) {
        PyDict d = new PyDict();
        for (int i = 0; i < pairs.length; i += 2) d.put(pairs[i], pairs[i + 1]);
        return d;
    }

    /** Compiled classes register each method both as a method and as a class attribute (super() and getattr look at attributes). */
    private static void add(PyClass cls, String pyName, Class<?> owner, String javaName, String kind, String params, String vararg, PyDict defaults) {
        PyRuntime.classAddMethodEx(cls, pyName, owner, javaName, kind, "", params, "", vararg, null, defaults, "<native>", 0L);
        PyFunction f = cls.methods.get(pyName).function;
        PyRuntime.classAddAttr(cls, pyName, kind.equals("static") && !pyName.equals("__new__") ? PyRuntime.methodDescriptor(f, "static") : f);
    }

    /** {@code def pyName(params)}: a static Java method {@code javaName} of {@code owner} taking one Object per parameter. */
    static void method(PyClass cls, Class<?> owner, String pyName, String javaName, String params, PyDict defaults) {
        add(cls, pyName, owner, javaName, "instance", params, null, defaults);
    }

    static void method(PyClass cls, Class<?> owner, String pyName, String javaName, String params) {
        method(cls, owner, pyName, javaName, params, new PyDict());
    }

    /** {@code def pyName(self, *args)}: the Java method receives (self, PyTuple args). */
    static void methodVar(PyClass cls, Class<?> owner, String pyName, String javaName, String params, String vararg) {
        add(cls, pyName, owner, javaName, "instance", params, vararg, new PyDict());
    }

    /** {@code def pyName(params, *vararg, **kwarg)}: the Java method receives the fixed parameters, the PyTuple of extras and the PyDict of keywords. */
    static void methodVarKw(PyClass cls, Class<?> owner, String pyName, String javaName, String params, String vararg, String kwarg, PyDict defaults) {
        PyRuntime.classAddMethodEx(cls, pyName, owner, javaName, "instance", "", params, "", vararg, kwarg, defaults, "<native>", 0L);
        PyRuntime.classAddAttr(cls, pyName, cls.methods.get(pyName).function);
    }

    static void staticMethod(PyClass cls, Class<?> owner, String pyName, String javaName, String params, PyDict defaults) {
        add(cls, pyName, owner, javaName, "static", params, null, defaults);
    }

    /** {@code @staticmethod def pyName(params, *vararg)}: the Java method receives the fixed parameters then the PyTuple of extras. */
    static void staticMethodVar(PyClass cls, Class<?> owner, String pyName, String javaName, String params, String vararg) {
        add(cls, pyName, owner, javaName, "static", params, vararg, new PyDict());
    }

    static void finish(PyClass cls) { PyRuntime.classFinalizeWithKeywords(cls, new PyDict()); }

    /**
     * Makes {@code cls} behave like a CPython static type (no Py_TPFLAGS_HEAPTYPE, no BASETYPE): class attributes cannot be
     * set or deleted ("immutable type"), it cannot be subclassed, and instances have no __dict__. Call after {@link #finish}.
     */
    static void seal(PyClass cls) {
        cls.sealed = true;
        cls.instanceDictAllowed = false;
    }

    /**
     * C1 ticket 15: makes {@code cls}'s own class attributes immutable (set and delete raise "cannot set '...' attribute of
     * immutable type"), like a CPython static type, but leaves it subclassable and its instances alone. Python subclasses stay
     * mutable (the flag is not inherited). Call last, after {@link #finish} and every method is installed.
     */
    static void immutable(PyClass cls) { cls.immutable = true; }

    /** {@code module.Name} as CPython's tp_name prints it in these messages. */
    static String qualName(PyClass cls) { return cls.moduleName + "." + cls.name; }

    /**
     * CPython 3.15's {@code %T} / {@code _PyType_GetFullyQualifiedName}: {@code module.qualname}, where the module is the type's
     * own {@code __module__} entry, omitted when that is not a str or is {@code builtins} or {@code __main__}. A class with no
     * such entry (a native class) uses the module it was registered under.
     */
    static String fullTypeName(PyClass c) {
        Object m = c.attrs.containsKey("__module__") ? c.attrs.get("__module__") : c.moduleName;
        return !(m instanceof String s) || s.equals("builtins") || s.equals("__main__") ? c.qualname : s + "." + c.qualname;
    }

    /** {@link #fullTypeName} of a value's type: an instance's class, else the runtime's plain type name. */
    static String fullTypeName(Object value) {
        return value instanceof PyInstance p ? fullTypeName(p.cls) : PyRuntime.typeName(value);
    }

    /**
     * Makes instances unpicklable like CPython objects without a reduce support: {@code __reduce_ex__(protocol >= 2)} raises
     * {@code cannot pickle 'mod.Name' object} (so pickle and copy fail). With {@code shortLegacy} protocols 0/1 and
     * {@code __reduce__()} raise the short {@code cannot pickle 'Name' object} (objects whose type has no copyreg fallback).
     */
    static void noPickle(PyClass cls, boolean shortLegacy) {
        method(cls, NativeTypes.class, "__reduce_ex__", shortLegacy ? "reduceExShort" : "reduceExLong", "self,protocol");
        method(cls, NativeTypes.class, "__reduce__", shortLegacy ? "reduceShort" : "reduceLong", "self");
    }

    private static PyException cannotPickle(Object self, boolean qualified) {
        PyClass c = ((PyInstance) self).cls;
        return new PyException("TypeError", "cannot pickle '" + (qualified ? qualName(c) : c.name) + "' object");
    }

    private static boolean modern(Object protocol) { return !(protocol instanceof Long p) || p >= 2; }

    public static Object reduceExLong(Object self, Object protocol) { throw cannotPickle(self, true); }
    public static Object reduceExShort(Object self, Object protocol) { throw cannotPickle(self, modern(protocol)); }
    public static Object reduceLong(Object self) { throw cannotPickle(self, true); }
    public static Object reduceShort(Object self) { throw cannotPickle(self, false); }

    static PyInstance newInstance(PyClass cls, Object state) {
        PyInstance i = new PyInstance(cls);
        i.slotValues.put(STATE, state);
        return i;
    }

    static <T> T state(Object self, Class<T> type, String owner) {
        if (self instanceof PyInstance i && type.isInstance(i.slotValues.get(STATE))) return type.cast(i.slotValues.get(STATE));
        throw new PyException("TypeError", "descriptor requires a '" + owner + "' object but received '" + PyRuntime.typeName(self) + "'");
    }

    static void setState(Object self, Object state) { ((PyInstance) self).slotValues.put(STATE, state); }

    static NativeFunction fn(String name, NativeFunction.Body body) { return new NativeFunction(name, body); }

    static void fn(PyModule m, String name, NativeFunction.Body body) { m.attrs.put(name, new NativeFunction(name, body, m)); }

    static PyTuple tuple(Object... items) {
        PyTuple t = new PyTuple();
        for (Object o : items) t.items.add(o);
        return t;
    }

    static PyTuple tupleOf(List<?> items) { PyTuple t = new PyTuple(); t.items.addAll(items); return t; }

    static List<Object> list(Object... items) {
        ArrayList<Object> l = new ArrayList<>();
        for (Object o : items) l.add(o);
        return l;
    }

    static Object kw(Map<Object,Object> kwargs, String name, Object fallback) { return kwargs.containsKey(name) ? kwargs.get(name) : fallback; }

    static Map<Object,Object> noKwargs() { return new LinkedHashMap<>(); }
}
