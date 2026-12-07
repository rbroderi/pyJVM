// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.lang.ref.Reference;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;

/**
 * Foreign calls for {@code _ctypes} (N6 ticket 7, plan 1.5 "Calls"; PyPy's {@code _rawffi/alt/interp_funcptr.py},
 * {@code interp_ffitype.py} and {@code interp_rawffi.W_FuncPtr}). The machinery is in {@link CtypesCallArgs}.
 * <ul>
 * <li>{@code alt.types}: the FFIType objects {@code slong sint sshort sbyte slonglong ulong uint ushort ubyte ulonglong
 * char unichar double float void void_p char_p unichar_p}, {@code longdouble} (a pyJVM extension: CPython calls
 * {@code c_longdouble}), and the classmethod {@code Pointer(t)} (cached; {@code Pointer(char)} is {@code char_p}).
 * An FFIType has {@code name}, {@code sizeof()} and {@code deref_pointer()}; {@code Structure.get_ffi_type()} gives
 * one for a raw structure shape (name {@code '<unknown>'}).</li>
 * <li>{@code alt.FuncPtr}: {@code fromaddr(addr, name, argtypes, restype, flags=FUNCFLAG_CDECL, variadic_args=0)}
 * (classmethod) and {@code alt.CDLL.getfunc(name, argtypes, restype, variadic_args=0, flags=None)} make one; it is
 * called with Python values, and has {@code getaddr()} and {@code free_temp_buffers()}. A {@code bytes} argument of
 * {@code char_p} and a {@code str} argument of {@code unichar_p} are copied NUL-terminated into blocks that live until
 * {@code free_temp_buffers()} on the calling thread (the vendored package reads a returned pointer into them first).</li>
 * <li>{@code FuncPtr(addr, argshapes, resshape, flags=FUNCFLAG_CDECL)} and {@code CDLL.ptr(name, argtypes, restype,
 * flags=FUNCFLAG_CDECL, variadic_args=0)}: called with length-1 raw arrays and structure instances; the result is a new
 * autofree length-1 array (or structure instance), or None. {@code buffer} is the address; {@code byptr()}.</li>
 * </ul>
 * Flags: {@code FUNCFLAG_USE_ERRNO} and {@code FUNCFLAG_USE_LASTERROR} become the helper's flag bits (plan 1.10 C2);
 * a {@code FUNCFLAG_PYTHONAPI} function is refused when called. More than {@code CTYPES_MAX_ARGCOUNT} arguments is
 * CPython's text, raised when the function pointer is made.
 */
final class CtypesCall {
    private CtypesCall() {}

    private static final String MODULE = "_pyjvm_rawffi";
    private static final String ALT = MODULE + ".alt";
    private static final boolean WINDOWS = ImportSupport.WINDOWS;
    static final int CDECL = 1, STDCALL = 0, PYTHONAPI = 4, USE_ERRNO = 8, USE_LASTERROR = 16;

    static PyClass ffiTypeClass, typesClass, funcPtrClass, rawFuncPtrClass;
    private static PyInstance charType, unicharType, charP, unicharP;
    private static final Map<Object, PyInstance> POINTERS = Collections.synchronizedMap(new IdentityHashMap<>());

    /** An {@code alt.FuncPtr}: address, name, types, flags, cif. */
    static final class Fn {
        final long address;
        final String name;
        final CtypesCallArgs.FT[] args;
        final Object[] argObjs;
        final CtypesCallArgs.FT res;
        final int flags;
        final CtypesCallArgs.Cif cif;

        Fn(long address, String name, CtypesCallArgs.FT[] args, Object[] argObjs, CtypesCallArgs.FT res, int flags, CtypesCallArgs.Cif cif) {
            this.address = address;
            this.name = name;
            this.args = args;
            this.argObjs = argObjs;
            this.res = res;
            this.flags = flags;
            this.cif = cif;
        }
    }

    /** A raw {@code FuncPtr}: argument specs (a Code, or a Structure shape object), the result spec and its shape object. */
    static final class RawFn {
        final long address;
        final Object[] args;
        final Object res;
        final PyInstance resShape;
        final long resSize;
        final int flags;
        final CtypesCallArgs.Cif cif;

        RawFn(long address, Object[] args, Object res, PyInstance resShape, long resSize, int flags, CtypesCallArgs.Cif cif) {
            this.address = address;
            this.args = args;
            this.res = res;
            this.resShape = resShape;
            this.resSize = resSize;
            this.flags = flags;
            this.cif = cif;
        }
    }

    static synchronized void install(PyModule m) {
        if (ffiTypeClass == null) {
            defineClasses();
            Class<?> c = CtypesCall.class;
            NativeTypes.method(CtypesDl.altCdll, c, "getfunc", "getfunc", "self,name,argtypes,restype,variadic_args,flags",
                    NativeTypes.defaults("variadic_args", 0L, "flags", null));
            if (CtypesDl.altWindll != null) {
                NativeTypes.method(CtypesDl.altWindll, c, "getfunc", "getfunc", "self,name,argtypes,restype,variadic_args,flags",
                        NativeTypes.defaults("variadic_args", 0L, "flags", null));
            }
            NativeTypes.method(CtypesDl.rawCdll, c, "ptr", "ptr", "self,name,argtypes,restype,flags,variadic_args",
                    NativeTypes.defaults("flags", (long) CDECL, "variadic_args", 0L));
        }
        PyModule alt = CtypesDl.altModule(m);
        alt.attrs.put("types", typesClass);
        alt.attrs.put("FuncPtr", funcPtrClass);
        m.attrs.put("FuncPtr", rawFuncPtrClass);
        NativeTypes.fn(m, "_cif_cache_size", (a, k) -> {
            CtypesRawModule.args("_cif_cache_size", a, k, new String[0], new Object[0]);
            return CtypesCallArgs.cacheSize();
        });
    }

    private static void defineClasses() {
        Class<?> c = CtypesCall.class;
        PyClass f = NativeTypes.define(ALT, "FFIType", null);
        noNew(f);
        NativeTypes.method(f, c, "__repr__", "ftRepr", "self");
        NativeTypes.method(f, c, "deref_pointer", "ftDeref", "self");
        NativeTypes.method(f, c, "sizeof", "ftSizeof", "self");
        PyRuntime.classAddProperty(f, "name", c.getName(), "ftName", null);
        sealUp(f);
        ffiTypeClass = f;
        typesClass = typesClass();

        PyClass p = NativeTypes.define(ALT, "FuncPtr", null);
        noNew(p);
        NativeTypes.methodVar(p, c, "__call__", "call", "self", "args");
        NativeTypes.method(p, c, "getaddr", "getaddr", "self");
        NativeTypes.method(p, c, "free_temp_buffers", "freeTempBuffers", "self");
        PyRuntime.classAddMethodEx(p, "fromaddr", c, "fromaddr", "class", "", "cls,addr,name,argtypes,restype,flags,variadic_args", "", null, null,
                NativeTypes.defaults("flags", (long) CDECL, "variadic_args", 0L), "<native>", 0L);
        PyRuntime.classAddAttr(p, "fromaddr", PyRuntime.methodDescriptor(p.methods.get("fromaddr").function, "class"));
        sealUp(p);
        funcPtrClass = p;

        PyClass r = NativeTypes.define(MODULE, "FuncPtr", null);
        PyRuntime.classAddMethodEx(r, "__new__", c, "rawNew", "static", "", "cls,addr,argshapes,resshape,flags", "", null, null,
                NativeTypes.defaults("flags", (long) CDECL), "<native>", 0L);
        PyRuntime.classAddAttr(r, "__new__", r.methods.get("__new__").function);
        NativeTypes.methodVar(r, c, "__call__", "rawCall", "self", "args");
        NativeTypes.method(r, c, "byptr", "rawByptr", "self");
        PyRuntime.classAddProperty(r, "buffer", c.getName(), "rawBuffer", null);
        sealUp(r);
        rawFuncPtrClass = r;
    }

    /** {@code alt.types}: a class whose attributes are the FFIType objects; {@code Pointer} is a classmethod. */
    private static PyClass typesClass() {
        Class<?> c = CtypesCall.class;
        PyClass t = NativeTypes.define(ALT, "types", null);
        noNew(t);
        String[][] rows = {
            {"slong", "SIGNED", "l"}, {"sint", "SIGNED", "i"}, {"sshort", "SIGNED", "h"}, {"sbyte", "SIGNED", "b"}, {"slonglong", "SIGNED", "q"},
            {"ulong", "UNSIGNED", "L"}, {"uint", "UNSIGNED", "I"}, {"ushort", "UNSIGNED", "H"}, {"ubyte", "UNSIGNED", "B"}, {"ulonglong", "UNSIGNED", "Q"},
            {"char", "CHAR", "c"}, {"unichar", "UNICHAR", "u"}, {"double", "DOUBLE", "d"}, {"float", "FLOAT", "f"},
            {"longdouble", "LONGDOUBLE", "g"}, {"void", "VOID", null}, {"void_p", "POINTER", "P"},
        };
        for (String[] row : rows) PyRuntime.classAddAttr(t, row[0], newType(row[0], CtypesCallArgs.K.valueOf(row[1]), row[2], null));
        charType = (PyInstance) t.attrs.get("char");
        unicharType = (PyInstance) t.attrs.get("unichar");
        charP = newType("char_p", CtypesCallArgs.K.CHAR_P, "z", charType);
        unicharP = newType("unichar_p", CtypesCallArgs.K.UNICHAR_P, "Z", unicharType);
        PyRuntime.classAddAttr(t, "char_p", charP);
        PyRuntime.classAddAttr(t, "unichar_p", unicharP);
        PyRuntime.classAddMethodEx(t, "Pointer", c, "pointer", "class", "", "cls,pointer_to", "", null, null, new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(t, "Pointer", PyRuntime.methodDescriptor(t.methods.get("Pointer").function, "class"));
        sealUp(t);
        return t;
    }

    private static PyInstance newType(String name, CtypesCallArgs.K kind, String letter, PyInstance pointerTo) {
        CtypesCodes.Code code = letter == null ? null : CtypesCodes.find(letter);
        return NativeTypes.newInstance(ffiTypeClass, new CtypesCallArgs.FT(name, kind, code, null, null, pointerTo));
    }

    private static void noNew(PyClass k) {
        PyRuntime.classAddMethodEx(k, "__new__", CtypesCall.class, "refuseNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(k, "__new__", k.methods.get("__new__").function);
    }

    private static void sealUp(PyClass k) {
        NativeTypes.noPickle(k, false);
        NativeTypes.finish(k);
        NativeTypes.seal(k);
    }

    public static Object refuseNew(Object cls, Object args, Object kwargs) {
        throw new PyException("TypeError", "cannot create '" + NativeTypes.qualName((PyClass) cls) + "' instances");
    }

    // ---- FFIType --------------------------------------------------------------------------------------------------

    private static CtypesCallArgs.FT ft(Object o) {
        if (o instanceof PyInstance i && i.slotValues.get(NativeTypes.STATE) instanceof CtypesCallArgs.FT t) return t;
        throw new PyException("TypeError", "expected FFIType, got " + PyRuntime.typeName(o) + " object");
    }

    public static Object ftName(Object self) { return ft(self).name; }

    public static Object ftRepr(Object self) { return "<ffi type " + ft(self).name + ">"; }

    public static Object ftDeref(Object self) { return ft(self).pointerTo; }

    public static Object ftSizeof(Object self) { return ft(self).size(); }

    /** {@code types.Pointer(t)}: {@code char_p}, {@code unichar_p}, or one cached {@code '(pointer to t)'} per {@code t}. */
    public static Object pointer(Object cls, Object to) {
        CtypesCallArgs.FT target = ft(to);
        if (to == charType) return charP;
        if (to == unicharType) return unicharP;
        return POINTERS.computeIfAbsent(to, k -> NativeTypes.newInstance(ffiTypeClass,
                new CtypesCallArgs.FT("(pointer to " + target.name + ")", CtypesCallArgs.K.POINTER, CtypesCodes.find("P"), null, null, (PyInstance) to)));
    }

    /** {@code Structure.get_ffi_type()} (PyPy {@code interp_rawffi.py}: {@code W_FFIType('<unknown>', descr, shape)}), one per shape. */
    static Object structFfiType(PyInstance shapeObj, CtypesRawStruct.StructShape s) {
        synchronized (s) {
            if (s.ffiType == null) {
                s.ffiType = NativeTypes.newInstance(ffiTypeClass, new CtypesCallArgs.FT("<unknown>", CtypesCallArgs.K.STRUCT, null, s, shapeObj, null));
            }
            return s.ffiType;
        }
    }

    // ---- alt.FuncPtr ------------------------------------------------------------------------------------------------

    private static Object newFn(long address, String name, Object argtypes, Object restype, int flags, long variadic) {
        ArrayList<Object> objs = new ArrayList<>();
        for (Object o : PyRuntime.iterable(argtypes)) objs.add(o);
        int n = objs.size();
        CtypesCallArgs.checkCount(n);
        CtypesCallArgs.FT[] args = new CtypesCallArgs.FT[n];
        long[] atypes = new long[n];
        ArrayList<Object> keep = new ArrayList<>();
        for (int i = 0; i < n; i++) {
            args[i] = ft(objs.get(i));
            if (args[i].kind == CtypesCallArgs.K.VOID) throw new PyException("TypeError", "void is not a valid argument type");
            atypes[i] = args[i].ffi(keep);
        }
        CtypesCallArgs.FT res = ft(restype);
        long rtype = res.ffi(keep);
        CtypesCallArgs.Cif cif = CtypesCallArgs.cif(rtype, atypes, CtypesCallArgs.nfixed(n, variadic), keep);
        return NativeTypes.newInstance(funcPtrClass, new Fn(address, name, args, objs.toArray(), res, flags, cif));
    }

    /** {@code alt.FuncPtr.fromaddr(addr, name, argtypes, restype, flags=FUNCFLAG_CDECL, variadic_args=0)}. */
    public static Object fromaddr(Object cls, Object addr, Object name, Object argtypes, Object restype, Object flags, Object variadic) {
        if (!(name instanceof String s)) throw new PyException("TypeError", "fromaddr() argument 'name' must be str, not " + PyRuntime.typeName(name));
        return newFn(CtypesCodes.truncate(addr), s, argtypes, restype, (int) CtypesCodes.truncate(flags), CtypesRawArray.index(variadic));
    }

    /**
     * {@code alt.CDLL.getfunc(name, argtypes, restype, variadic_args=0, flags=None)}: a missing symbol is an
     * AttributeError with CPython's text. {@code flags} (a pyJVM extension) defaults to the library's
     * ({@code FUNCFLAG_STDCALL} for {@code WinDLL}, else {@code FUNCFLAG_CDECL}).
     */
    public static Object getfunc(Object self, Object name, Object argtypes, Object restype, Object variadic, Object flags) {
        CtypesDl.Lib lib = NativeTypes.state(self, CtypesDl.Lib.class, ALT + ".CDLL");
        int f = flags != null ? (int) CtypesCodes.truncate(flags) : ((PyInstance) self).cls == CtypesDl.altWindll ? STDCALL : CDECL;
        long address = find(lib, name);
        return newFn(address, name instanceof String s ? s : "#" + ordinal(name), argtypes, restype, f, CtypesRawArray.index(variadic));
    }

    private static long ordinal(Object name) { return BuiltinsExtra.rangeIndex(name).longValue() & 0xFFFFL; }

    /** The address of {@code name} in {@code lib}; CPython's AttributeError texts when it is missing. */
    private static long find(CtypesDl.Lib lib, Object name) {
        String[] err = new String[1];
        long at = CtypesDl.lookup(lib.handle(), name, err);
        if (at != 0) return at;
        if (!WINDOWS) throw new PyException("AttributeError", err[0] != null ? err[0] : "undefined symbol: " + name);
        if (name instanceof String s) throw new PyException("AttributeError", "function '" + s + "' not found");
        throw new PyException("AttributeError", "function ordinal " + ordinal(name) + " not found");
    }

    private static Fn fn(Object self) { return NativeTypes.state(self, Fn.class, ALT + ".FuncPtr"); }

    /** The {@code FUNCFLAG_PYTHONAPI} refusal (plan 1.5). */
    private static void refusePythonApi(int flags, String name, long address) {
        if ((flags & PYTHONAPI) == 0) return;
        String shown = name.isEmpty() ? "the function at 0x" + Long.toHexString(address) : name;
        throw new PyException("NotImplementedError", "pyJVM has no CPython C API: " + shown + " cannot be called through ctypes");
    }

    /** {@code funcptr(*args)}: Python values converted by the argument types, the result by the result type. */
    public static Object call(Object self, Object argsObj) {
        Fn f = fn(self);
        List<Object> a = ((PyTuple) argsObj).items;
        int n = f.args.length;
        if (a.size() != n) {
            throw new PyException("TypeError", f.name + "() takes exactly " + n + (n == 1 ? " argument" : " arguments") + " (" + a.size() + " given)");
        }
        refusePythonApi(f.flags, f.name, f.address);
        CtypesCallArgs.Args prep = new CtypesCallArgs.Args(n);
        try {
            for (int i = 0; i < n; i++) CtypesCallArgs.convert(prep, i, f.args[i], f.argObjs[i], a.get(i));
            CtypesCallArgs.FT res = f.res;
            return CtypesCallArgs.invoke(f.cif, f.address, prep, res.size(), CtypesCallArgs.callFlags(f.flags), rv -> CtypesCallArgs.result(res, rv));
        } finally {
            prep.freeTemps();                          // the str copies; a bytes copy lives as long as its bytes object
            Reference.reachabilityFence(argsObj);      // the bytes arguments, until the call has returned
        }
    }

    /**
     * {@code free_temp_buffers()}: nothing to free. A bytes argument's copy is tied to the bytes object and a str
     * argument's copy to its call (CPython), so the vendored package's call after every call has no work left.
     */
    public static Object freeTempBuffers(Object self) {
        fn(self);
        return null;
    }

    public static Object getaddr(Object self) { return CtypesCodes.unsigned64(fn(self).address); }

    // ---- raw FuncPtr ------------------------------------------------------------------------------------------------

    /** A raw shape: a letter (its Code) or {@code (structure_shape, n)} (the shape object; PyPy ignores {@code n}). */
    private static Object rawSpec(Object o) {
        if (o instanceof String letter) {
            CtypesCodes.Code code = CtypesCodes.find(letter);
            if (code == null) throw new PyException("ValueError", "Unknown type letter " + letter);
            return code;
        }
        if (o instanceof PyTuple t && t.items.size() == 2) o = t.items.get(0);
        if (o instanceof PyInstance p && p.slotValues.get(NativeTypes.STATE) instanceof CtypesRawStruct.StructShape) return p;
        throw new PyException("TypeError", "expected a type letter or a (Structure, 1) tuple, got " + PyRuntime.typeName(o));
    }

    private static long rawFfi(Object spec, List<Object> keep) {
        return spec instanceof CtypesCodes.Code c ? CtypesRawStruct.ffiType(c.ffi()) : CtypesRawStruct.ffiTypeOf(spec, keep);
    }

    private static Object newRaw(long address, Object argshapes, Object resshape, int flags, long variadic) {
        ArrayList<Object> specs = new ArrayList<>();
        for (Object o : PyRuntime.iterable(argshapes)) specs.add(rawSpec(o));
        int n = specs.size();
        CtypesCallArgs.checkCount(n);
        long[] atypes = new long[n];
        ArrayList<Object> keep = new ArrayList<>();
        for (int i = 0; i < n; i++) atypes[i] = rawFfi(specs.get(i), keep);
        Object res = resshape == null ? null : rawSpec(resshape);
        long rtype = res == null ? CtypesRawStruct.ffiType(CtypesCodes.FFI_VOID) : rawFfi(res, keep);
        PyInstance resShape = null;
        long resSize = 0;
        if (res instanceof CtypesCodes.Code code) {
            resShape = CtypesRawArray.letterShape(String.valueOf(code.letter()));
            resSize = code.size();
        } else if (res instanceof PyInstance p) {
            resShape = p;
            resSize = ((CtypesRawStruct.StructShape) p.slotValues.get(NativeTypes.STATE)).size;
        }
        CtypesCallArgs.Cif cif = CtypesCallArgs.cif(rtype, atypes, CtypesCallArgs.nfixed(n, variadic), keep);
        return NativeTypes.newInstance(rawFuncPtrClass, new RawFn(address, specs.toArray(), res, resShape, resSize, flags, cif));
    }

    /** {@code FuncPtr(addr, argshapes, resshape, flags=FUNCFLAG_CDECL)}. */
    public static Object rawNew(Object cls, Object addr, Object argshapes, Object resshape, Object flags) {
        return newRaw(CtypesCodes.truncate(addr), argshapes, resshape, (int) CtypesCodes.truncate(flags), 0);
    }

    /** {@code CDLL.ptr(name, argtypes, restype, flags=FUNCFLAG_CDECL, variadic_args=0)}. */
    public static Object ptr(Object self, Object name, Object argtypes, Object restype, Object flags, Object variadic) {
        CtypesDl.Lib lib = NativeTypes.state(self, CtypesDl.Lib.class, MODULE + ".CDLL");
        if (!(name instanceof String) && !(WINDOWS && (name instanceof Long || name instanceof BigInteger))) {
            throw new PyException("TypeError", "function name must be string or integer");
        }
        return newRaw(find(lib, name), argtypes, restype, (int) CtypesCodes.truncate(flags), CtypesRawArray.index(variadic));
    }

    private static RawFn raw(Object self) { return NativeTypes.state(self, RawFn.class, MODULE + ".FuncPtr"); }

    /** {@code funcptr(*args)} with length-1 arrays and structure instances. */
    public static Object rawCall(Object self, Object argsObj) {
        RawFn f = raw(self);
        List<Object> a = ((PyTuple) argsObj).items;
        if (a.size() != f.args.length) throw new PyException("TypeError", "Wrong number of arguments: expected " + f.args.length + ", got " + a.size());
        refusePythonApi(f.flags, "", f.address);
        CtypesCallArgs.Args prep = new CtypesCallArgs.Args(a.size());
        for (int i = 0; i < a.size(); i++) CtypesCallArgs.rawArg(prep, i, f.args[i], a.get(i));
        return CtypesCallArgs.invoke(f.cif, f.address, prep, f.resSize, CtypesCallArgs.callFlags(f.flags), rv -> CtypesCallArgs.rawResult(f.res, f.resShape, rv));
    }

    public static Object rawBuffer(Object self) { return CtypesCodes.unsigned64(raw(self).address); }

    /** {@code byptr()}: a new length-1 {@code 'P'} array holding the function's address. */
    public static Object rawByptr(Object self) {
        long address = raw(self).address;
        PyInstance p = CtypesRawArray.letterShape("P");
        PyInstance result = CtypesRawArray.allocate(p, (CtypesRawArray.Shape) p.slotValues.get(NativeTypes.STATE), 1, false);
        CtypesRawArray.Inst r = CtypesRawArray.inst(result);
        try { CtypesCodes.storeInt(8, r.mem.address(), address); }
        finally { Reference.reachabilityFence(r.mem); }
        return result;
    }
}
