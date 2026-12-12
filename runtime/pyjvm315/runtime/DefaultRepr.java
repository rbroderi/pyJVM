// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.Set;

/**
 * CPython's default reprs of objects that have no __repr__ of their own: functions, generators, coroutines, staticmethod and
 * classmethod objects, builtin functions and methods, plain objects and instances (C1 ticket 11). Called from
 * {@code PyRuntime.pyStr}/{@code pyRepr} once the object's own __repr__/__str__ has been ruled out. The address is
 * {@code id(obj)}, read only when a repr is actually produced (id() allocates an identity entry).
 */
final class DefaultRepr {
    private DefaultRepr() {}

    /** Builtin methods that CPython binds to the type (classmethods): they print as "built-in method ... of type object". */
    private static final Set<String> TYPE_BOUND = Set.of("fromkeys", "fromhex", "from_bytes", "maketrans");
    /** Static and class methods of every type that CPython also reports as built-in methods of the type object. */
    private static final Set<String> TYPE_BOUND_SLOTS = Set.of("__new__", "__subclasshook__", "__init_subclass__", "__class_getitem__");

    private static String address(Object value) { return "0x" + Long.toHexString((Long) PyRuntime.id(value)); }

    /** The default repr of {@code value}, or null when this class has none for it. */
    static String of(Object value) {
        if (value instanceof PyFunction f) return "<function " + functionName(f) + " at " + address(f) + ">";
        if (value instanceof PyGenerator g) return "<generator object " + g.pyQualname + " at " + address(g) + ">";
        if (value instanceof PyCoroutine c) return "<coroutine object " + c.pyQualname + " at " + address(c) + ">";
        if (value instanceof PyAsyncGenerator a) return "<async_generator object " + a.pyQualname + " at " + address(a) + ">";
        if (value instanceof PyMethodDescriptor d) return "<" + (d.kind.equals("class") ? "classmethod" : "staticmethod") + "(" + PyRuntime.pyRepr(d.function) + ")>";
        if (value instanceof PyBuiltinFunction b) {
            // a classmethod/staticmethod of a builtin type reached through the class (int.from_bytes, D.fromkeys, str.maketrans)
            // is a built-in method of a type object; the class is not kept on this object, so the address shown is its own
            if (TYPE_BOUND.contains(b.name)) return "<built-in method " + b.name + " of type object at " + address(b) + ">";
            return "<built-in function " + b.name + ">";
        }
        if (value instanceof NativeFunction n && (TYPE_BOUND.contains(n.name) || n.name.equals("__init_subclass__")))   // int.from_bytes reached through a class; object.__init_subclass__ bound to its class
            return "<built-in method " + n.name + " of type object at " + address(n.attrs.getOrDefault("__self__", n)) + ">";
        if (value instanceof BuiltinBoundMethod m) return builtinMethod(m);
        if (value instanceof PyLazyIterator || value instanceof PySetIterator) return iterator(value);
        if (value instanceof PyObject) return "<object object at " + address(value) + ">";
        if (value instanceof PyInstance i) return instance(i);
        return null;
    }

    static String functionName(PyFunction f) {
        return f.metadata.get("__qualname__") instanceof String q ? q : f.displayName;
    }

    /** {@code <module.QualName object at 0xN>}; no module prefix for builtins. */
    static String instance(PyInstance i) {
        String module = i.cls.attrs.get("__module__") instanceof String declared ? declared : i.cls.moduleName;   // as getattr(cls, '__module__')
        return "<" + (module.equals("builtins") ? "" : module + ".") + i.cls.qualname + " object at " + address(i) + ">";
    }

    /** A builtin iterator (Q1b T4): {@code <name object at 0xN>}, with the module for the array and deque iterators. */
    private static String iterator(Object it) {
        String name = PyRuntime.typeName(it), module = PyRuntime.builtinTypeModule(name);
        return "<" + (module.equals("builtins") ? "" : module + ".") + name + " object at " + address(it) + ">";
    }

    /** Whether an instance without a __repr__ of its own prints as the plain object repr (not an exception, group or native subclass). */
    static boolean usesObjectRepr(PyInstance i) {
        return i.payload == null && i.cls.exceptionBase == null && !ExceptionGroupSupport.isGroup(i);
    }

    private static String builtinMethod(BuiltinBoundMethod m) {
        Object self = m.self;
        String kind = PyRuntime.builtinMethodTypeName(m);   // C1 ticket 17: method-wrapper and slot wrapper forms
        if (kind.equals("method-wrapper"))
            return "<method-wrapper '" + m.name + "' of " + (self instanceof PyClass c && c.metaclass != null ? c.metaclass.name : PyRuntime.typeName(self)) + " object at " + address(self) + ">";
        if (kind.equals("wrapper_descriptor")) return "<slot wrapper '" + m.name + "'" + ofObjects(((PyBuiltinType) self).name) + ">";
        if (kind.equals("method_descriptor")) return "<method '" + m.name + "'" + ofObjects(((PyBuiltinType) self).name) + ">";
        if (self instanceof PyBuiltinType || self instanceof PyClass) {
            String type = self instanceof PyBuiltinType t ? t.name : ((PyClass) self).name;
            if (TYPE_BOUND.contains(m.name) || TYPE_BOUND_SLOTS.contains(m.name)) return "<built-in method " + m.name + " of type object at " + address(self) + ">";
            return "<method '" + m.name + "' of '" + type + "' objects>";
        }
        return "<built-in method " + m.name + " of " + PyRuntime.typeName(self) + " object at " + address(self) + ">";
    }

    /** {@code " of 'T' objects"} of a descriptor's repr; CPython 3.15 leaves it out for object's own descriptors. */
    private static String ofObjects(String type) {
        return type.equals("object") && LangVersion.atLeast(3, 15) ? "" : " of '" + type + "' objects";
    }
}
