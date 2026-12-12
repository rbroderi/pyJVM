// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.PyRuntime.*;
import java.util.ArrayList;
import java.util.LinkedHashMap;

/** Helpers of {@code bytes(obj)} and of bytes + buffer concatenation (C1 ticket 4). Off the hot paths. */
final class BytesSupport {
    private BytesSupport() {}

    /**
     * {@code bytes(value)} through {@code type(value).__bytes__}: the result's bytes, or null when the class has no
     * {@code __bytes__} (the instance dictionary is never consulted, as in CPython).
     */
    static Object dunderBytes(PyInstance inst) {
        PyMethod method = inst.cls.lookupMethod("__bytes__");
        Object result;
        if (method != null) result = invoke(inst, method, new Object[0]);
        else {
            Object attr = inst.cls.lookupAttr("__bytes__");
            if (attr == MISSING) return null;
            result = callFunction(descriptorGet(attr, inst, inst.cls), new ArrayList<>(), new LinkedHashMap<>());
        }
        if (result instanceof PyBytes) return result;
        if (result instanceof PyInstance r && r.payload instanceof PyBytes) return result;
        throw new PyException("TypeError", LangVersion.atLeast(3, 15)
            ? qualifiedName(inst.cls) + ".__bytes__() must return a bytes, not " + typeName(result)
            : "__bytes__ returned non-bytes (type " + typeName(result) + ")");
    }

    /** CPython's fully qualified type name (module omitted for builtins and __main__). */
    private static String qualifiedName(PyClass c) {
        String m = c.displayModule();
        return m == null || m.equals("builtins") || m.equals("__main__") ? c.qualname : m + "." + c.qualname;
    }

    /** The TypeError of {@code bytes(value)}/{@code bytearray(value)} for a value that is neither bytes-like, an int nor iterable; else nothing. */
    static void checkConvertible(Object value, String target) {
        boolean bad = value == null || value instanceof Double || value instanceof PyObject
            || value instanceof PyBuiltinFunction || value instanceof BuiltinBoundMethod || value instanceof NativeFunction
            || value instanceof PyInstance i && i.payload == null && !hasIterOrGetitem(i);
        if (value instanceof String) throw new PyException("TypeError", "string argument without an encoding");
        if (bad) throw new PyException("TypeError", "cannot convert '" + typeName(value) + "' object to " + target);
    }

    private static boolean hasIterOrGetitem(PyInstance i) {
        PyClass c = i.cls;
        return c.lookupMethod("__iter__") != null || c.lookupAttr("__iter__") != MISSING
            || c.lookupMethod("__getitem__") != null || c.lookupAttr("__getitem__") != MISSING
            || c.lookupMethod("__index__") != null || c.lookupAttr("__index__") != MISSING;
    }

    /**
     * {@code bytes + b} / {@code bytearray + b} when {@code b} is not a plain byte sequence: arrays and PEP 688 exporters
     * append, anything else is a TypeError. As CPython's bytes_concat, any error while getting {@code b}'s buffer (from
     * its {@code __buffer__} too) becomes "can't concat T to bytes" (measured on 3.13-3.15, C1 ticket 9).
     */
    static Object concatBuffer(Object a, Object b) {
        Object raw = NativeSubclass.unwrap(b);
        // PEP 688 first; a released memoryview is no buffer (C1 ticket 9)
        PyByteSequence seq = BufferProtocol.exports(b) || raw instanceof PyMemoryView v && (v.released() || !v.contiguous()) ? null : raw instanceof PyByteSequence s ? s : ArrayModule.asArray(raw);
        byte[] y = seq != null ? seq.toByteArray() : exportedBytes(b);
        if (y == null)
            throw new PyException("TypeError", "can't concat " + typeName(b) + " to " + (a instanceof PyByteArray ? "bytearray" : "bytes"));
        byte[] x = ((PyByteSequence) a).toByteArray(), out = new byte[x.length + y.length];
        System.arraycopy(x, 0, out, 0, x.length);
        System.arraycopy(y, 0, out, x.length, y.length);
        return a instanceof PyByteArray ? new PyByteArray(out) : new PyBytes(out);
    }

    /** {@code b}'s exported buffer (PyBUF_SIMPLE), or null when it has none or getting it failed (CPython clears that error). */
    private static byte[] exportedBytes(Object b) {
        if (!BufferProtocol.exports(b)) return null;
        try {
            return BufferProtocol.copy(b, BufferProtocol.SIMPLE, true);
        } catch (PyException e) {
            return null;
        }
    }
}
