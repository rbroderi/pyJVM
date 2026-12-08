// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.lang.constant.ConstantDescs;
import java.lang.invoke.MethodHandles;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Constants of compiled code (N6 ctypes ticket 14c). CPython makes one object per constant of a compilation unit (equal
 * constants of all code objects of one compile() are merged into one), so {@code def f(): return b"x"} gives the same
 * object on every call. The compiler loads each constant with {@code ldc} of a CONSTANT_Dynamic whose bootstrap method
 * is {@link #constant}; the JVM resolves that entry once per class and every later {@code ldc} pushes the same value.
 *
 * <p>The objects live in a store per compilation unit, keyed by the payload: tuple elements are looked up in the same
 * store, so {@code (b"x",)[0] is b"x"} holds as in CPython. Code run by exec()/eval() is a hidden class defined anew for
 * each run; its store is the code object's ({@link PyCode#constants}, passed as the class data), so every run of one
 * code object sees the same constants, as CPython's co_consts. Other classes use a store kept for the class itself.
 *
 * <p>Thread safety: the store is a ConcurrentHashMap and an object is published with putIfAbsent, so threads racing to
 * create one constant all get the first object stored; the JVM likewise installs one value per constant-pool entry.
 * Only immutable objects are made here (str, bytes, int, float, complex, tuple of these, frozenset).
 *
 * <p>Payload: the first character is the type: N None, T True, F False, E Ellipsis, s str (interned, as {@code ldc}
 * strings are), b bytes (one char per byte), i int (decimal), f float (Java text), j complex ("real,imag"), t tuple and
 * k frozenset (then per element: the length of its payload, a comma, the payload).
 */
public final class PyConstants {
    private PyConstants() {}

    /** CPython has one empty tuple and one empty bytes object. */
    static final PyTuple EMPTY_TUPLE = new PyTuple();
    static final PyBytes EMPTY_BYTES = new PyBytes(new byte[0]);

    private static final ClassValue<ConcurrentHashMap<String, Object>> STORES = new ClassValue<>() {
        @Override protected ConcurrentHashMap<String, Object> computeValue(Class<?> type) { return new ConcurrentHashMap<>(); }
    };

    /** Bootstrap method of the constants: the object for {@code payload} in the store of the calling class. */
    public static Object constant(MethodHandles.Lookup lookup, String name, Class<?> type, String payload) {
        ConcurrentHashMap<String, Object> store;
        try {
            @SuppressWarnings("unchecked")
            ConcurrentHashMap<String, Object> data = MethodHandles.classData(lookup, ConstantDescs.DEFAULT_NAME, ConcurrentHashMap.class);
            store = data;
        } catch (IllegalAccessException e) {
            throw new IllegalStateException("constant bootstrap without full access to " + lookup.lookupClass().getName(), e);
        }
        if (store == null) store = STORES.get(lookup.lookupClass());
        return intern(store, payload);
    }

    /**
     * Bootstrap method of a constant whose payload is longer than one constant-pool string: the compiler passes it in
     * pieces (CodeBuilder.ldc_dynamic), joined here in order.
     */
    public static Object constantParts(MethodHandles.Lookup lookup, String name, Class<?> type, String... parts) {
        return constant(lookup, name, type, String.join("", parts));
    }

    /** Bootstrap method of a String condy joining a group of payload pieces (more pieces than one bootstrap entry takes). */
    public static Object join(MethodHandles.Lookup lookup, String name, Class<?> type, String... parts) {
        return String.join("", parts);
    }

    static Object intern(ConcurrentHashMap<String, Object> store, String payload) {
        switch (payload.charAt(0)) {
            case 'N': return null;
            case 'T': return Boolean.TRUE;
            case 'F': return Boolean.FALSE;
            case 'E': return PyRuntime.ellipsis();
            case 's': return payload.substring(1).intern();
            default: break;
        }
        if (payload.length() == 1) {
            if (payload.charAt(0) == 't') return EMPTY_TUPLE;
            if (payload.charAt(0) == 'b') return EMPTY_BYTES;
        }
        Object value = store.get(payload);
        if (value != null) return value;
        value = decode(store, payload);
        Object first = store.putIfAbsent(payload, value);
        return first != null ? first : value;
    }

    private static Object decode(ConcurrentHashMap<String, Object> store, String payload) {
        String body = payload.substring(1);
        switch (payload.charAt(0)) {
            case 'b': return new PyBytes(body.getBytes(StandardCharsets.ISO_8859_1));
            case 'i': return PyRuntime.pyInt(body);
            case 'f': return Double.valueOf(body);
            case 'j': {
                int comma = body.indexOf(',');
                return PyRuntime.complexLiteral(Double.valueOf(body.substring(0, comma)), Double.valueOf(body.substring(comma + 1)));
            }
            case 't': {
                PyTuple tuple = new PyTuple();
                elements(store, payload, tuple.items);
                return tuple;
            }
            case 'k': {
                PyTuple items = new PyTuple();
                elements(store, payload, items.items);
                return new PyFrozenSet(items);
            }
            default: throw new IllegalArgumentException("bad constant payload type '" + payload.charAt(0) + "'");
        }
    }

    private static void elements(ConcurrentHashMap<String, Object> store, String payload, java.util.List<Object> out) {
        int pos = 1;
        while (pos < payload.length()) {
            int comma = payload.indexOf(',', pos);
            int length = Integer.parseInt(payload, pos, comma, 10);
            out.add(intern(store, payload.substring(comma + 1, comma + 1 + length)));
            pos = comma + 1 + length;
        }
    }
}
