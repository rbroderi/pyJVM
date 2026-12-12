// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.List;
import java.util.Map;

/** A function implemented in Java and exposed to Python code (native modules). */
final class NativeFunction {
    interface Body { Object call(List<Object> args, Map<Object,Object> kwargs); }
    /** R1-02: the array calling convention: the arguments already bound to the signature's parameters, in signature order. */
    interface ArrayBody { Object call(Object[] slots); }
    /**
     * An extension function: an ordinary {@code NativeFunction} whose {@code (List, Map)} body binds the arguments with
     * {@code sig} (CPython's wording for a Python function of the same shape, defaults filled in) and calls {@code body}.
     */
    static NativeFunction ofArray(String name, ExtSignature sig, ArrayBody body, PyModule module) {
        return new NativeFunction(name, (args, kwargs) -> body.call(sig.bind(args, kwargs)), module);
    }
    final String name; final Body body;
    /** Attributes of the function object (for example itertools.chain.from_iterable). */
    final Map<String,Object> attrs = new java.util.LinkedHashMap<>();
    /** Q1b T7: the owning module (its name object, one per module); null when unset. */
    PyModule module;
    NativeFunction(String name, Body body) { this.name = name; this.body = body; }
    NativeFunction(String name, Body body, PyModule module) { this.name = name; this.body = body; this.module = module; }
    @Override public String toString() { return "<built-in function " + name + ">"; }
}
