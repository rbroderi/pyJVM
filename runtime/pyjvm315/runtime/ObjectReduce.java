// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.PyRuntime.*;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * The default reduce protocol (C1 ticket 10): {@code object.__reduce_ex__}, {@code object.__reduce__} and
 * {@code object.__getstate__} as CPython's {@code Objects/typeobject.c} defines them, plus the reduce rules of the builtin
 * bases a class can inherit them from ({@code BaseException}, {@code OSError}, {@code set}, {@code frozenset},
 * {@code bytearray}). Protocols below 2 go to the stdlib's {@code copyreg._reduce_ex}, as CPython does.
 *
 * <p>Reached only on a class or instance attribute miss ({@link PyRuntime#classMiss}/{@link PyRuntime#instanceMiss})
 * and from {@code callBuiltinTypeMethod}: a class's own {@code __reduce__}, {@code __reduce_ex__}, {@code __getstate__}
 * and {@code __setstate__} are found before and always win. Builtin values are dispatched by {@code pickle.py} and never
 * come here unless a hook is called on them explicitly ({@code int.__reduce_ex__(5, 2)}).
 */
final class ObjectReduce {
    private ObjectReduce() {}

    static boolean isHook(String name) {
        return name.equals("__reduce_ex__") || name.equals("__reduce__") || name.equals("__getstate__");
    }

    private static PyBuiltinType type(String name) { return (PyBuiltinType) builtinType(name); }

    /** The builtin whose hook {@code name} a class inherits: interned, so {@code P.__getstate__ is object.__getstate__}. */
    static Object classSlot(PyClass cls, String name) {
        return builtinSlot(type(owner(builtinBase(cls), name)), name);
    }

    /** The builtin a class derives from: its builtin exception base, else its native kind (set, bytearray, ...), else null. */
    private static String builtinBase(PyClass cls) {
        return cls.exceptionBase != null ? cls.exceptionBase : cls.nativeKind;
    }

    /**
     * The hook bound to an instance, as every other inherited builtin slot is bound ({@code instanceMiss}): equal and
     * hash-equal per instance, {@code __self__} read-only. Keywords are refused in callFunction's BuiltinBoundMethod
     * keyword branch with CPython's {@code object.__reduce_ex__() takes no keyword arguments}.
     */
    static Object instanceSlot(PyInstance instance, String name) {
        return new BoundCallable(classSlot(instance.cls, name), instance);
    }

    /**
     * The builtin that defines hook {@code name} as reached through builtin type {@code type} (null for none): the
     * first class of CPython's {@code type.__mro__} whose {@code __dict__} holds the name, from {@link #OWNERS}, else
     * object. Its name is the one CPython's texts give.
     */
    static String owner(String type, String name) {
        if (type == null) return "object";
        Map<String, String> byType = OWNERS.get(name);
        String owner = byType == null ? null : byType.get(type);
        if (owner != null) return owner;
        // an exception class outside builtins (a module's native one, or a user's): the owner its builtin bases give
        if (byType != null && exceptionIsSubclass(type, "BaseException"))
            for (String base : EXCEPTION_OWNER_ORDER) if (byType.containsKey(base) && exceptionIsSubclass(type, base)) return byType.get(base);
        return "object";
    }

    /** The builtin exceptions with a hook of their own, most derived first (AttributeError, ImportError, OSError before BaseException). */
    private static final String[] EXCEPTION_OWNER_ORDER = {"AttributeError", "ImportError", "OSError", "BaseException"};

    /**
     * Hook owners other than object: for each hook name, builtin type name to the class that defines the hook.
     * Measured with {@code work/c1/t10} measure_owner.py on CPython 3.13, 3.14 and 3.15, Linux and Windows, over every
     * type in {@code vars(builtins)} (the builtin types and the whole builtin exception hierarchy); the put lines are
     * gen_owner_table.py's output. No lane disagrees on a type it has; ImportCycleError and sentinel exist on 3.15 only
     * (83 entries). An exception class not listed (a module's or a user's) resolves through its builtin bases in owner().
     */
    private static final Map<String, Map<String, String>> OWNERS = new java.util.HashMap<>();

    private static void own(String hook, String owner, String... types) {
        Map<String, String> byType = OWNERS.computeIfAbsent(hook, k -> new java.util.HashMap<>());
        for (String t : types) byType.put(t, owner);
    }

    static {
        own("__getstate__", "AttributeError",
            "AttributeError");
        own("__reduce__", "AttributeError",
            "AttributeError");
        own("__reduce__", "BaseException",
            "ArithmeticError", "AssertionError", "BaseException", "BaseExceptionGroup", "BufferError",
            "BytesWarning", "DeprecationWarning", "EOFError", "EncodingWarning", "Exception",
            "ExceptionGroup", "FloatingPointError", "FutureWarning", "GeneratorExit", "ImportWarning",
            "IndentationError", "IndexError", "KeyError", "KeyboardInterrupt", "LookupError", "MemoryError",
            "NameError", "NotImplementedError", "OverflowError", "PendingDeprecationWarning",
            "PythonFinalizationError", "RecursionError", "ReferenceError", "ResourceWarning", "RuntimeError",
            "RuntimeWarning", "StopAsyncIteration", "StopIteration", "SyntaxError", "SyntaxWarning",
            "SystemError", "SystemExit", "TabError", "TypeError", "UnboundLocalError", "UnicodeDecodeError",
            "UnicodeEncodeError", "UnicodeError", "UnicodeTranslateError", "UnicodeWarning", "UserWarning",
            "ValueError", "Warning", "ZeroDivisionError", "_IncompleteInputError");
        own("__reduce__", "ImportError",
            "ImportCycleError", "ImportError", "ModuleNotFoundError");
        own("__reduce__", "OSError",
            "BlockingIOError", "BrokenPipeError", "ChildProcessError", "ConnectionAbortedError",
            "ConnectionError", "ConnectionRefusedError", "ConnectionResetError", "FileExistsError",
            "FileNotFoundError", "InterruptedError", "IsADirectoryError", "NotADirectoryError", "OSError",
            "PermissionError", "ProcessLookupError", "TimeoutError");
        own("__reduce__", "bytearray",
            "bytearray");
        own("__reduce__", "enumerate",
            "enumerate");
        own("__reduce__", "filter",
            "filter");
        own("__reduce__", "frozenset",
            "frozenset");
        own("__reduce__", "map",
            "map");
        own("__reduce__", "range",
            "range");
        own("__reduce__", "reversed",
            "reversed");
        own("__reduce__", "sentinel",
            "sentinel");
        own("__reduce__", "set",
            "set");
        own("__reduce__", "slice",
            "slice");
        own("__reduce__", "zip",
            "zip");
        own("__reduce_ex__", "bytearray",
            "bytearray");
    }

    /** {@code T.__reduce_ex__(obj, protocol=2)} or {@code x.__reduce__(k=1)}: the hooks take no keywords. */
    static PyException keywordError(Object self, String name) {
        String type = self instanceof PyBuiltinType t ? t.name : self instanceof PyInstance i ? builtinBase(i.cls) : typeName(self);
        return new PyException("TypeError", owner(type, name) + "." + name + "() takes no keyword arguments");
    }

    /** {@code T.__reduce_ex__(obj, protocol)}, {@code T.__reduce__(obj)}, {@code T.__getstate__(obj)} for a builtin T. */
    static Object call(PyBuiltinType builtin, String name, Object[] args) {
        String owner = owner(builtin.name, name);
        if (name.equals("__getstate__")) {
            noArgs(owner, name, args);
            if (!owner.equals("object")) requireInstance(owner, name, args[0]);
            return getstate(args[0], false);
        }
        if (name.equals("__reduce_ex__")) {
            if (owner.equals("bytearray")) {
                if (args.length < 1) throw new PyException("TypeError", "unbound method bytearray.__reduce_ex__() needs an argument");
                if (args.length > 2) throw new PyException("TypeError", "__reduce_ex__ expected at most 1 argument, got " + (args.length - 1));
                requireInstance(owner, name, args[0]);
                return bytearrayReduce(args[0], args.length == 2 ? protocol(args[1]) : 0);
            }
            if (args.length < 1) throw new PyException("TypeError", "unbound method object.__reduce_ex__() needs an argument");
            if (args.length != 2) throw new PyException("TypeError", "object.__reduce_ex__() takes exactly one argument (" + (args.length - 1) + " given)");
            return reduceEx(args[0], protocol(args[1]));
        }
        // __reduce__
        noArgs(owner, name, args);
        if (owner.equals("object")) return copyregReduceEx(args[0], 0);
        requireInstance(owner, name, args[0]);
        // AttributeError and ImportError reduce as BaseException here (their extra state is not modelled)
        if (exceptionIsSubclass(owner, "BaseException")) return exceptionReduce(args[0], owner.equals("OSError"));
        if (owner.equals("bytearray")) return bytearrayReduce(args[0], 2);
        if (owner.equals("set") || owner.equals("frozenset")) return setReduce(args[0]);
        return copyregReduceEx(args[0], 0);   // range, slice, enumerate, ...: their own reduce is not modelled yet
    }

    private static void noArgs(String owner, String name, Object[] args) {
        if (args.length < 1) throw new PyException("TypeError", "unbound method " + owner + "." + name + "() needs an argument");
        if (args.length != 1) throw new PyException("TypeError", owner + "." + name + "() takes no arguments (" + (args.length - 1) + " given)");
    }

    private static void requireInstance(String owner, String name, Object self) {
        if (!truth(isInstance(self, builtinType(owner))))
            throw new PyException("TypeError", "descriptor '" + name + "' for '" + owner + "' objects doesn't apply to a '" + typeName(self) + "' object");
    }

    /** The protocol argument: an index in C-int range (CPython's {@code int} converter of {@code object.__reduce_ex__}). */
    private static int protocol(Object value) {
        BigInteger p = BuiltinsExtra.rangeIndex(value);
        if (p.bitLength() > 31) throw new PyException("OverflowError", "Python int too large to convert to C int");
        return p.intValue();
    }

    // ---------------------------------------------------------------- object.__reduce_ex__ / __reduce__

    /** {@code object___reduce_ex___impl}: a class's own {@code __reduce__} wins; else the common reduce. */
    static Object reduceEx(Object self, int protocol) {
        if (self instanceof PyExceptionValue v) return exceptionReduce(self, exceptionIsSubclass(v.typeName, "OSError"));
        // a builtin value (int.__reduce_ex__(5, 2)) has no reduce of its own in CPython; only instances can override
        if ((self instanceof PyInstance) && getattr(typeOf(self), "__reduce__") != objectSlot("__reduce__"))
            return callFunction(getattr(self, "__reduce__"), new ArrayList<>(), new LinkedHashMap<>());
        return protocol >= 2 ? reduceNewobj(self) : copyregReduceEx(self, protocol);
    }

    private static Object copyreg(String name) { return getattr(importModule("copyreg", null), name); }

    /**
     * The runtime-native classes at which {@code copyreg._reduce_ex} stops its MRO walk in CPython: a static type, or a
     * heap type whose {@code __new__} is a builtin bound to itself. Measured on CPython 3.13, 3.14 and 3.15, Linux and
     * Windows ({@code work/c1/t10} measure_static.py; identical on every lane). Keys are pyJVM's moduleName.name.
     * Left out: the types with their own {@code __reduce__} in CPython (deque, the struct sequences, SimpleNamespace,
     * templatelib, ExceptHookArgs, the operator getters), which never reach copyreg there; where pyJVM still lacks that
     * {@code __reduce__}, copyreg's own walk to object keeps them picklable as before this ticket. array stays: it has
     * only its own {@code __reduce_ex__}, so {@code array('i').__reduce__()} reaches copyreg and is refused.
     * builtins.lazy_import (types.LazyImportType) exists on 3.15 only and is static there (t10 probe6.py).
     */
    private static final java.util.Set<String> COPYREG_BASES = java.util.Set.of(
        "array.array", "builtins.lazy_import", "_contextvars.Token", "_contextvars.ContextVar", "_contextvars.Context",
        "_io.BytesIO", "_io.FileIO", "_io.StringIO", "select.epoll",
        "_socket.socket", "_queue.SimpleQueue", "_random.Random", "_struct.Struct", "_thread.lock", "_thread.RLock",
        "_thread._ThreadHandle", "_thread._local", "_tokenize.TokenizerIter",
        "weakref.ReferenceType", "weakref.ProxyType", "weakref.CallableProxyType", "zlib._ZlibDecompressor",
        "_sha3.sha3_224", "_sha3.sha3_256",
        "_sha3.sha3_384", "_sha3.sha3_512", "_sha3.shake_128", "_sha3.shake_256", "_blake2.blake2b", "_blake2.blake2s",
        "_overlapped.Overlapped");

    /** The first class of the MRO at which copyreg's walk stops (a runtime-defined one from COPYREG_BASES), else null. */
    private static PyClass copyregBase(PyClass cls) {
        for (PyClass c : cls.mro) if (copyregStops(c)) return c;
        return null;
    }

    /** Keyed by name only: {@code _thread._local} has no methods of its own, and a user module cannot be named like these. */
    private static boolean copyregStops(PyClass c) { return COPYREG_BASES.contains(c.moduleName + "." + c.excKey); }   // a key: the creation name (C1 ticket 19)

    /**
     * Protocols 0 and 1: the stdlib's {@code copyreg._reduce_ex} (its {@code __slots__} and base-type rules included).
     * pyJVM reports every class as a heap type in {@code __flags__}, so copyreg itself would walk past a runtime-native
     * base to {@code object}; when the MRO holds one, its walk is done here: the class itself is refused with its short
     * name, a subclass is reconstructed from {@code base(self)} as copyreg does (whose own error, such as StringIO's
     * {@code initial_value must be str or None}, is what CPython reports).
     */
    private static Object copyregReduceEx(Object self, int protocol) {
        if (self instanceof PyInstance inst) {
            PyClass base = copyregBase(inst.cls);
            if (base == inst.cls) throw new PyException("TypeError", "cannot pickle '" + inst.cls.name + "' object");
            if (base != null) return copyregReconstruct(inst, base);
        }
        ArrayList<Object> a = new ArrayList<>(2);
        a.add(self);
        a.add((long) protocol);
        return callFunction(copyreg("_reduce_ex"), a, new LinkedHashMap<>());
    }

    /** The rest of {@code copyreg._reduce_ex} once its walk stopped at a runtime-native {@code base} below the class. */
    private static Object copyregReconstruct(PyInstance self, PyClass base) {
        // CPython's _local.__new__ refuses any argument while _local.__init__ is object's, which it always is for base(self)
        if (base.threadLocalKind()) throw new PyException("TypeError", "Initialization arguments are not supported");
        ArrayList<Object> one = new ArrayList<>(1);
        one.add(self);
        Object state = callFunction(base, one, new LinkedHashMap<>());
        PyTuple args = new PyTuple();
        args.items.add(self.cls);
        args.items.add(base);
        args.items.add(state);
        Object getstate = getattr(self, "__getstate__");
        if (getattr(self.cls, "__getstate__") == objectSlot("__getstate__")) {
            Object slots = self.cls.lookupAttr("__slots__");
            if (slots != MISSING && truth(slots))
                throw new PyException("TypeError", "a class that defines __slots__ without defining __getstate__ cannot be pickled");
        }
        Object dict = callFunction(getstate, new ArrayList<>(), new LinkedHashMap<>());
        PyTuple r = new PyTuple();
        r.items.add(copyreg("_reconstructor"));
        r.items.add(args);
        if (truth(dict)) r.items.add(dict);
        return r;
    }

    /** {@code reduce_newobj}:{@code (copyreg.__newobj__, (cls, *args), state, listitems, dictitems)} or the {@code __newobj_ex__} form. */
    private static Object reduceNewobj(Object self) {
        Object cls = typeOf(self);
        String kind = nativeKind(self);
        if (!(self instanceof PyInstance) && !(self instanceof PyObject) && kind == null)
            throw new PyException("TypeError", "cannot pickle '" + typeName(self) + "' object");
        PyTuple args = null;
        Map<?, ?> kwargs = null;
        Object ex = special(self, "__getnewargs_ex__");
        if (ex != MISSING) {
            // PyTuple_Check / PyDict_Check: tuple and dict subclasses are accepted (their NativeSubclass payload)
            Object r = callFunction(ex, new ArrayList<>(), new LinkedHashMap<>());
            if (!(NativeSubclass.unwrap(r) instanceof PyTuple t)) throw new PyException("TypeError", "__getnewargs_ex__ should return a tuple, not '" + typeName(r) + "'");
            if (t.items.size() != 2) throw new PyException("ValueError", "__getnewargs_ex__ should return a tuple of length 2, not " + t.items.size());
            if (!(NativeSubclass.unwrap(t.items.get(0)) instanceof PyTuple a0))
                throw new PyException("TypeError", "first item of the tuple returned by __getnewargs_ex__ must be a tuple, not '" + typeName(t.items.get(0)) + "'");
            Object kw = NativeSubclass.unwrap(t.items.get(1));
            if (!(kw instanceof Map<?, ?> k1) || kw instanceof PyInstance)
                throw new PyException("TypeError", "second item of the tuple returned by __getnewargs_ex__ must be a dict, not '" + typeName(t.items.get(1)) + "'");
            args = a0;
            kwargs = k1;
        } else {
            Object na = special(self, "__getnewargs__");
            if (na != MISSING) {
                Object r = callFunction(na, new ArrayList<>(), new LinkedHashMap<>());
                if (!(NativeSubclass.unwrap(r) instanceof PyTuple t)) throw new PyException("TypeError", "__getnewargs__ should return a tuple, not '" + typeName(r) + "'");
                args = t;
            } else {
                args = builtinNewargs(self, kind);
            }
        }
        boolean hasArgs = args != null;
        PyTuple result = new PyTuple();
        PyTuple newArgs = new PyTuple();
        newArgs.items.add(cls);
        if (kwargs == null || kwargs.isEmpty()) {
            result.items.add(copyreg("__newobj__"));
            if (args != null) newArgs.items.addAll(args.items);
        } else {
            result.items.add(copyreg("__newobj_ex__"));
            newArgs.items.add(args);
            newArgs.items.add(kwargs);
        }
        result.items.add(newArgs);
        boolean isList = "list".equals(kind), isDict = "dict".equals(kind);
        result.items.add(getstateCall(self, !(hasArgs || isList || isDict)));
        result.items.add(isList ? PyRuntime.iter(self) : null);
        result.items.add(isDict ? PyRuntime.iter(callMethod(self, "items", new Object[0])) : null);
        return result;
    }

    /**
     * A special method found on the type only ({@code _PyObject_LookupSpecial}), bound to {@code self}; MISSING when the
     * type has none. An instance attribute of the same name is ignored, as in CPython.
     */
    private static Object special(Object self, String name) {
        if (!(self instanceof PyInstance inst)) return MISSING;
        PyClass cls = inst.cls;
        for (PyClass c : cls.mro) {
            PyMethod m = c.methods.get(name);
            if (m != null) {
                if (m.kind.equals("class")) return new BoundClassMethod(cls, name);
                if (m.kind.equals("static")) return new BoundStaticMethod(cls, name);
                return new BoundMethod(inst, name);
            }
            if (c.attrs.containsKey(name)) return descriptorGet(c.attrs.get(name), inst, cls);
        }
        return MISSING;
    }

    /** The builtin value kind behind {@code self} (a NativeSubclass payload or the value itself), else null. */
    private static String nativeKind(Object self) {
        if (self instanceof PyInstance inst) return inst.payload != null ? inst.cls.nativeKind : null;
        if (self instanceof PyObject) return null;
        String t = typeName(self);
        return t.equals("bool") || NativeSubclass.isKind(t) ? t : null;
    }

    /** The {@code __getnewargs__} of the immutable builtins: {@code (T(self),)}, complex {@code (real, imag)}. */
    private static PyTuple builtinNewargs(Object self, String kind) {
        if (kind == null) return null;
        Object value = NativeSubclass.unwrap(self);
        PyTuple t = new PyTuple();
        switch (kind) {
            case "int", "bool", "str", "float", "bytes", "tuple" -> t.items.add(value);
            case "complex" -> { PyComplex z = (PyComplex) value; t.items.add(z.real); t.items.add(z.imag); }
            default -> { return null; }
        }
        return t;
    }

    // ---------------------------------------------------------------- object.__getstate__

    /** {@code object_getstate}: a {@code __getstate__} other than object's is called; else the default state. */
    static Object getstateCall(Object self, boolean required) {
        if (!(self instanceof PyInstance inst)) return getstate(self, required);
        if (inst.fields.containsKey("__getstate__")
                || getattr(typeOf(self), "__getstate__") != objectSlot("__getstate__"))
            return callFunction(getattr(self, "__getstate__"), new ArrayList<>(), new LinkedHashMap<>());
        return getstate(self, required);
    }

    /** CPython's tp_name: module.Name for a runtime-native class (the bare name in builtins), the bare name for a user class. */
    private static String tpName(PyClass cls) {
        if (!(nativeDefined(cls) || copyregStops(cls)) || "builtins".equals(cls.moduleName)) return cls.name;
        return NativeTypes.qualName(cls);
    }

    /** A runtime-defined class (CPython's static type, tp_name {@code module.Name}): its own methods are native. */
    private static boolean nativeDefined(PyClass cls) {
        if (cls.sealed) return true;
        for (PyMethod m : cls.methods.values()) if (m.function != null && "<native>".equals(m.function.filename)) return true;
        return false;
    }

    /**
     * {@code object_getstate_default}: None, the instance dict itself (as CPython returns it, not a copy), or
     * {@code (dict or None, {slot: value})} for the slots that are set. {@code required} (no constructor arguments and
     * not a list or dict) refuses objects whose state lives in Java, as CPython refuses a larger basic size.
     * An exception's state is a filtered copy instead: pyJVM keeps args and the OSError fields in the same map.
     */
    private static Object getstate(Object self, boolean required) {
        if (!(self instanceof PyInstance inst)) {
            if (required && !(self instanceof PyObject)) throw new PyException("TypeError", "cannot pickle '" + typeName(self) + "' object");
            return null;
        }
        // CPython refuses a basic size larger than object's: Java-held state, _thread._local's per-thread dicts, or a
        // staticmethod/classmethod/property subclass (C1 ticket 12's descriptorKind).
        if (required && (inst.slotValues.containsKey(NativeTypes.STATE) || inst.cls.threadLocalKind() || inst.cls.descriptorKind != null))
            throw new PyException("TypeError", "cannot pickle '" + tpName(inst.cls) + "' object");
        Object state = instanceDict(inst);
        LinkedHashMap<Object, Object> slots = null;
        for (PyClass c : inst.cls.mro) {
            for (String s : c.ownSlots) {
                if (inst.slotValues.containsKey(s)) {
                    if (slots == null) slots = new LinkedHashMap<>();
                    slots.putIfAbsent(s, inst.slotValues.get(s));
                }
            }
        }
        if (slots == null) return state;
        PyTuple pair = new PyTuple();
        pair.items.add(state);
        pair.items.add(slots);
        return pair;
    }

    /** The instance {@code __dict__} or None when it is empty or absent; an exception's own fields (args, OSError's) are left out. */
    private static Object instanceDict(PyInstance inst) {
        if (!inst.cls.instanceDictAllowed || inst.fields.isEmpty()) return null;
        if (inst.cls.exceptionBase == null) return inst.fields;
        LinkedHashMap<Object, Object> d = new LinkedHashMap<>();
        boolean os = inst.cls.excOsBase != null, group = BuiltinsExtra.isGroupType(inst.cls.exceptionBase);
        for (Map.Entry<String, Object> e : inst.fields.entrySet()) {
            String k = e.getKey();
            if (k.equals("args") || os && isOsField(k) || group && (k.equals("message") || k.equals("exceptions"))) continue;
            d.put(k, e.getValue());
        }
        return d.isEmpty() ? null : d;
    }

    private static boolean isOsField(String k) {
        return k.equals("errno") || k.equals("strerror") || k.equals("filename") || k.equals("filename2") || k.equals("winerror");
    }

    // ---------------------------------------------------------------- builtin bases with their own reduce

    /** {@code BaseException.__reduce__}: {@code (type, args)} or {@code (type, args, __dict__)}; OSError puts its filenames in args. */
    private static Object exceptionReduce(Object self, boolean os) {
        Object args = getattr(self, "args");
        Object dict;
        if (self instanceof PyInstance inst) {
            dict = instanceDict(inst);
            if (os && inst.fields.get("filename") != null) {
                PyTuple a = new PyTuple();
                a.items.add(inst.fields.get("errno"));
                a.items.add(inst.fields.get("strerror"));
                a.items.add(inst.fields.get("filename"));
                if (inst.fields.get("filename2") != null) {
                    a.items.add(inst.fields.get("winerror"));
                    a.items.add(inst.fields.get("filename2"));
                }
                args = a;
            }
        } else {
            Map<Object, Object> d = ExceptionGroupSupport.dict(self, false);
            dict = d == null || d.isEmpty() ? null : d;
        }
        PyTuple r = new PyTuple();
        r.items.add(typeOf(self));
        r.items.add(args);
        if (dict != null) r.items.add(dict);
        return r;
    }

    /** {@code set_reduce}: {@code (type, (list(self),), state)}. */
    private static Object setReduce(Object self) {
        Object value = NativeSubclass.unwrap(self);
        PyTuple a = new PyTuple();
        a.items.add(new ArrayList<Object>((Collection<?>) value));
        PyTuple r = new PyTuple();
        r.items.add(typeOf(self));
        r.items.add(a);
        r.items.add(getstateCall(self, false));
        return r;
    }

    /** {@code bytearray}'s {@code _common_reduce}: {@code (type, (latin-1 str, 'latin-1'), state)} below protocol 3, else bytes. */
    private static Object bytearrayReduce(Object self, int protocol) {
        byte[] data = ((PyByteSequence) NativeSubclass.unwrap(self)).toByteArray();
        Object state = getstateCall(self, false);
        PyTuple a = new PyTuple();
        if (data.length > 0) {
            if (protocol < 3) {
                a.items.add(new String(data, StandardCharsets.ISO_8859_1));
                a.items.add("latin-1");
            } else {
                a.items.add(new PyBytes(data));
            }
        }
        PyTuple r = new PyTuple();
        r.items.add(typeOf(self));
        r.items.add(a);
        r.items.add(state);
        return r;
    }
}
